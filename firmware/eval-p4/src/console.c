#include "console.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "control.h"
#include "interlock.h"
#include "hardware/sync.h"
#include "pico/stdlib.h"
#include "w5500_min.h"

static char line[96];
static unsigned len;

static int32_t sext22(uint32_t v) { return (int32_t)(v << 10) >> 10; }

static void help(void) {
    puts("commands (axis = 0 or 1, mask: bit0 = axis 0, bit1 = axis 1):\n"
         "  hz <axis> <Hz>            STCK frequency, 0 = stop            (T1)\n"
         "  spitest <n>               SetParam/GetParam round trips       (T2)\n"
         "  get <reg> | set <reg> <v0> <v1>   register access (hex ok)\n"
         "  status                    GetStatus\n"
         "  cmd <c0> <c1>             raw command byte per axis (hex ok)\n"
         "  dir <mask> <d0> <d1>      StepClock(dir), enter step-clock mode\n"
         "  rev <mask>                reverse now, DBG0 marks it          (T3)\n"
         "  revtest <mask> <n> <Hz> <ms>  n reversals, ms apart           (T3)\n"
         "  pos                       pulse count vs ABS_POS              (T3)\n"
         "  stby <0|1>  em <mask>  clr  mon   interlock inputs            (T7)\n"
         "  flags                     FLAG events\n"
         "  hang0 | hang1 | fault     fault injection                     (T7)\n"
         "  w5500                     VERSIONR and INTn count             (T8)");
}

static void print_resp(const char *what, const response_t *o) {
    printf("%s ok=%ld v=[0x%lx 0x%lx] t=[%lu %lu] us\n", what, (long)o->ok, (unsigned long)o->v[0],
           (unsigned long)o->v[1], (unsigned long)o->t_us[0], (unsigned long)o->t_us[1]);
}

static void run(char *s) {
    char *argv[8];
    int argc = 0;
    for (char *t = strtok(s, " \t"); t && argc < 8; t = strtok(NULL, " \t")) argv[argc++] = t;
    if (argc == 0) return;
#define ARG(i) (argc > (i) ? strtoul(argv[i], NULL, 0) : 0)
    request_t r = {0};
    response_t o;
    const char *c = argv[0];

    if (!strcmp(c, "help")) {
        help();
    } else if (!strcmp(c, "hz")) {
        r.type = REQ_SET_HZ;
        r.axis = (uint8_t)ARG(1) % NUM_AXES;
        r.f = argc > 2 ? strtof(argv[2], NULL) : 0.0f;
        o = control_request(&r);
        printf("axis %u: %lu Hz (programmed)\n", r.axis, (unsigned long)o.v[0]);
    } else if (!strcmp(c, "spitest")) {
        r.type = REQ_SPI_TEST;
        r.n = ARG(1) ? ARG(1) : 1000;
        o = control_request(&r);
        printf("spitest n=%lu errors=%lu worst GetParam=%lu us\n", (unsigned long)r.n,
               (unsigned long)o.v[0], (unsigned long)o.t_us[0]);
    } else if (!strcmp(c, "get")) {
        r.type = REQ_GET_PARAM;
        r.reg = (uint8_t)ARG(1);
        o = control_request(&r);
        print_resp("get", &o);
    } else if (!strcmp(c, "set")) {
        r.type = REQ_SET_PARAM;
        r.reg = (uint8_t)ARG(1);
        r.v[0] = ARG(2);
        r.v[1] = ARG(3);
        o = control_request(&r);
        print_resp("set", &o);
    } else if (!strcmp(c, "status")) {
        r.type = REQ_GET_STATUS;
        o = control_request(&r);
        print_resp("status", &o);
    } else if (!strcmp(c, "cmd")) {
        r.type = REQ_CMD;
        r.v[0] = ARG(1);
        r.v[1] = ARG(2);
        o = control_request(&r);
        print_resp("cmd", &o);
    } else if (!strcmp(c, "dir")) {
        r.type = REQ_DIR;
        r.mask = (uint8_t)ARG(1);
        r.v[0] = ARG(2);
        r.v[1] = ARG(3);
        o = control_request(&r);
        print_resp("dir", &o);
    } else if (!strcmp(c, "rev")) {
        r.type = REQ_REVERSE;
        r.mask = (uint8_t)ARG(1);
        o = control_request(&r);
        print_resp("rev", &o);
    } else if (!strcmp(c, "revtest")) {
        r.type = REQ_REV_TEST;
        r.mask = (uint8_t)ARG(1);
        r.n = ARG(2);
        r.f = argc > 3 ? strtof(argv[3], NULL) : 100000.0f;
        r.period_ms = ARG(4) ? ARG(4) : 10;
        o = control_request(&r);
        printf("revtest n=%lu worst=%lu us mean=%lu us (marker to restart)\n", (unsigned long)r.n,
               (unsigned long)o.t_us[0], (unsigned long)o.t_us[1]);
    } else if (!strcmp(c, "pos")) {
        r.type = REQ_POS;
        o = control_request(&r);
        for (unsigned a = 0; a < NUM_AXES; a++) {
            int32_t abs_pos = sext22(o.v[a]);
            int32_t cnt = (int32_t)((uint32_t)o.pos[a] << 10) >> 10;  // compare mod 2^22
            printf("axis %u: pulses=%ld ABS_POS=%ld %s\n", a, (long)o.pos[a], (long)abs_pos,
                   cnt == abs_pos ? "MATCH" : "MISMATCH");
        }
    } else if (!strcmp(c, "stby")) {
        interlock_set_stby(ARG(1) != 0);
    } else if (!strcmp(c, "em")) {
        interlock_set_em((uint8_t)ARG(1));
    } else if (!strcmp(c, "clr")) {
        interlock_flt_clr();
    } else if (!strcmp(c, "mon")) {
        printf("MON=%d EM=0x%x\n", interlock_mon(), interlock_em());
    } else if (!strcmp(c, "flags")) {
        for (unsigned a = 0; a < NUM_AXES; a++) {
            uint32_t t;
            uint32_t n = interlock_flag_events(a, &t);
            printf("FLAG%u: %lu events, last at %lu us\n", a + 1, (unsigned long)n, (unsigned long)t);
        }
    } else if (!strcmp(c, "hang1")) {
        r.type = REQ_HANG;
        dbg0(1);
        control_request(&r);
        puts("core 1 hung (interrupts off)");
    } else if (!strcmp(c, "hang0")) {
        puts("core 0 hangs now (interrupts off)");
        sleep_ms(5);
        dbg0(1);
        (void)save_and_disable_interrupts();
        while (true) tight_loop_contents();
    } else if (!strcmp(c, "fault")) {
        puts("HardFault now");
        sleep_ms(5);
        dbg0(1);
        volatile uint32_t *bad = (volatile uint32_t *)0xF0000000u;
        (void)*bad;
    } else if (!strcmp(c, "w5500")) {
        printf("W5500 VERSIONR=0x%02x (expect 0x04) INTn events=%lu\n", w5500_version(),
               (unsigned long)w5500_int_count());
    } else {
        puts("? (help)");
    }
#undef ARG
}

void console_poll(void) {
    int ch;
    while ((ch = getchar_timeout_us(0)) != PICO_ERROR_TIMEOUT) {
        if (ch == '\r' || ch == '\n') {
            if (len) {
                line[len] = 0;
                len = 0;
                run(line);
            }
            printf("> ");
        } else if (len + 1 < sizeof line) {
            line[len++] = (char)ch;
        }
    }
}
