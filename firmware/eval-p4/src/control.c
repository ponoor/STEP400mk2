#include "control.h"

#include <string.h>

#include "hardware/sync.h"
#include "interlock.h"
#include "pico/multicore.h"
#include "pico/time.h"
#include "pico/util/queue.h"
#include "powerstep01.h"
#include "stck.h"

#define CORE0_TIMEOUT_US 3000u  // HEARTBEAT stops if core 0 has not looped for this long

static queue_t req_q, resp_q;
static volatile uint32_t core0_seen_us;
static uint8_t dir_now[NUM_AXES] = {1, 1};
static float hz_now[NUM_AXES];
static int32_t pos[NUM_AXES];

void control_core0_alive(void) { core0_seen_us = time_us_32(); }

response_t control_request(const request_t *r) {
    response_t resp;
    queue_add_blocking(&req_q, r);
    queue_remove_blocking(&resp_q, &resp);
    return resp;
}

static void account_pulses(void) {
    for (unsigned a = 0; a < NUM_AXES; a++) {
        uint32_t n = stck_take_count(a);
        pos[a] += dir_now[a] ? (int32_t)n : -(int32_t)n;
    }
}

// Reverse the axes in mask: wait for a running SPI frame (none here, core 1 owns
// the bus), stop the PIO after its current pulse, send StepClock(new dir) in one
// frame, restart. Returns the time from the marker to the restart.
static uint32_t reverse(uint8_t mask) {
    uint32_t t0 = time_us_32();
    dbg0(1);
    float max_period_us = 0;
    for (unsigned a = 0; a < NUM_AXES; a++)
        if ((mask >> a) & 1u) {
            if (hz_now[a] > 0 && 1e6f / hz_now[a] > max_period_us) max_period_us = 1e6f / hz_now[a];
            stck_set_hz(a, 0);
        }
    busy_wait_us_32((uint32_t)max_period_us + 2u);  // last pulse finishes
    account_pulses();
    uint8_t d[NUM_AXES];
    for (unsigned a = 0; a < NUM_AXES; a++) {
        d[a] = ((mask >> a) & 1u) ? !dir_now[a] : dir_now[a];
        dir_now[a] = d[a];
    }
    ps_step_clock(mask, d);
    for (unsigned a = 0; a < NUM_AXES; a++)
        if ((mask >> a) & 1u) stck_set_hz(a, hz_now[a]);
    dbg0(0);
    return time_us_32() - t0;
}

static void serve(const request_t *r, response_t *o) {
    memset(o, 0, sizeof *o);
    o->ok = 1;
    switch (r->type) {
    case REQ_SET_HZ:
        hz_now[r->axis] = r->f;
        o->v[0] = (uint32_t)stck_set_hz(r->axis, r->f);
        break;
    case REQ_GET_PARAM:
        if (!ps_reg_len(r->reg)) { o->ok = 0; break; }
        ps_get_param(r->reg, o->v);
        break;
    case REQ_SET_PARAM:
        if (!ps_reg_len(r->reg)) { o->ok = 0; break; }
        ps_set_param(r->reg, r->v);
        break;
    case REQ_GET_STATUS: {
        uint16_t s[NUM_AXES];
        ps_get_status(s);
        for (unsigned a = 0; a < NUM_AXES; a++) o->v[a] = s[a];
        break;
    }
    case REQ_CMD: {
        uint8_t c[NUM_AXES];
        for (unsigned a = 0; a < NUM_AXES; a++) c[a] = (uint8_t)r->v[a];
        ps_cmd(c);
        break;
    }
    case REQ_DIR: {
        uint8_t d[NUM_AXES];
        for (unsigned a = 0; a < NUM_AXES; a++) {
            d[a] = (uint8_t)r->v[a];
            if ((r->mask >> a) & 1u) dir_now[a] = d[a];
        }
        ps_step_clock(r->mask, d);
        break;
    }
    case REQ_REVERSE:
        o->t_us[0] = reverse(r->mask);
        break;
    case REQ_REV_TEST: {
        uint32_t worst = 0, sum = 0;
        for (unsigned a = 0; a < NUM_AXES; a++)
            if ((r->mask >> a) & 1u) {
                hz_now[a] = r->f;
                stck_set_hz(a, r->f);
            }
        for (uint32_t i = 0; i < r->n; i++) {
            busy_wait_us_32(r->period_ms * 1000u);
            uint32_t t = reverse(r->mask);
            sum += t;
            if (t > worst) worst = t;
            interlock_heartbeat();  // the test blocks the loop; keep HB_OK alive
        }
        o->t_us[0] = worst;
        o->t_us[1] = r->n ? sum / r->n : 0;
        break;
    }
    case REQ_POS:
        account_pulses();
        ps_get_param(PS_ABS_POS, o->v);  // 22-bit two's complement
        for (unsigned a = 0; a < NUM_AXES; a++) o->pos[a] = pos[a];
        break;
    case REQ_SPI_TEST: {
        uint32_t errors = 0, worst = 0;
        for (uint32_t i = 0; i < r->n; i++) {
            uint32_t w[NUM_AXES], rd[NUM_AXES];
            for (unsigned a = 0; a < NUM_AXES; a++) w[a] = (i * 7u + a * 131u) & 0x3FFu;
            ps_set_param(PS_MAX_SPEED, w);
            uint32_t t0 = time_us_32();
            ps_get_param(PS_MAX_SPEED, rd);
            uint32_t t = time_us_32() - t0;
            if (t > worst) worst = t;
            for (unsigned a = 0; a < NUM_AXES; a++)
                if ((rd[a] & 0x3FFu) != w[a]) errors++;
            if ((i & 63u) == 0) interlock_heartbeat();
        }
        o->v[0] = errors;
        o->t_us[0] = worst;
        break;
    }
    case REQ_HANG:
        queue_add_blocking(&resp_q, o);
        (void)save_and_disable_interrupts();
        while (true) tight_loop_contents();
    default:
        o->ok = 0;
    }
}

void control_core1_entry(void) {
    interlock_init();  // FLAG interrupts are serviced on this core
    ps_init();
    stck_init();
    uint32_t next = time_us_32();
    while (true) {
        dbg1(1);
        if (time_us_32() - core0_seen_us < CORE0_TIMEOUT_US) interlock_heartbeat();
        request_t r;
        if (queue_try_remove(&req_q, &r)) {
            response_t o;
            serve(&r, &o);
            queue_add_blocking(&resp_q, &o);
        }
        dbg1(0);
        next += CONTROL_PERIOD_US;
        while ((int32_t)(time_us_32() - next) < 0) tight_loop_contents();
    }
}

void control_queues_init(void) {
    queue_init(&req_q, sizeof(request_t), 2);
    queue_init(&resp_q, sizeof(response_t), 2);
}
