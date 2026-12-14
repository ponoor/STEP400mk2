#include "interlock.h"

#include "config.h"
#include "hardware/gpio.h"
#include "hardware/sync.h"
#include "pico/time.h"
#include "stck.h"

static const uint em_pins[NUM_AXES] = {PIN_EM1, PIN_EM2};
static const uint flag_pins[NUM_AXES] = {PIN_FLAG1, PIN_FLAG2};
static uint8_t em_mask;
static volatile uint32_t flag_count[NUM_AXES];
static volatile uint32_t flag_last_us[NUM_AXES];

static void out_low(uint pin) {
    gpio_init(pin);
    gpio_put(pin, 0);
    gpio_set_dir(pin, GPIO_OUT);
}

static void flag_irq(uint gpio, uint32_t events) {
    for (unsigned a = 0; a < NUM_AXES; a++) {
        if (gpio == flag_pins[a] && (events & GPIO_IRQ_EDGE_FALL)) {
            flag_count[a]++;
            flag_last_us[a] = time_us_32();
            // Firmware reaction on a fault: drop the brake release of this axis.
            // The latch already did it in hardware; this keeps EM consistent.
            em_mask &= (uint8_t)~(1u << a);
            gpio_put(em_pins[a], 0);
        }
    }
}

void interlock_init(void) {
    // Everything starts on the safe side (also held by external pull-downs).
    out_low(PIN_STBY_MCU);
    out_low(PIN_HEARTBEAT);
    out_low(PIN_FLT_CLR);
    out_low(PIN_DBG0);
    out_low(PIN_DBG1);
    for (unsigned a = 0; a < NUM_AXES; a++) out_low(em_pins[a]);
    em_mask = 0;

    gpio_init(PIN_MON);
    gpio_set_dir(PIN_MON, GPIO_IN);

    for (unsigned a = 0; a < NUM_AXES; a++) {
        gpio_init(flag_pins[a]);
        gpio_set_dir(flag_pins[a], GPIO_IN);
        gpio_pull_up(flag_pins[a]);  // weak; add 10k if the board has none (要確認)
        gpio_init(PIN_BUSY1 + a);
        gpio_set_dir(PIN_BUSY1 + a, GPIO_IN);
        gpio_pull_up(PIN_BUSY1 + a);
    }
    gpio_set_irq_enabled_with_callback(flag_pins[0], GPIO_IRQ_EDGE_FALL, true, flag_irq);
    for (unsigned a = 1; a < NUM_AXES; a++)
        gpio_set_irq_enabled(flag_pins[a], GPIO_IRQ_EDGE_FALL, true);
}

void interlock_set_em(uint8_t mask) {
    em_mask = mask;
    for (unsigned a = 0; a < NUM_AXES; a++) gpio_put(em_pins[a], (mask >> a) & 1u);
}

uint8_t interlock_em(void) { return em_mask; }

void interlock_set_stby(bool run) { gpio_put(PIN_STBY_MCU, run); }

void interlock_flt_clr(void) {
    gpio_put(PIN_FLT_CLR, 1);
    busy_wait_us_32(5);
    gpio_put(PIN_FLT_CLR, 0);
}

void interlock_heartbeat(void) { gpio_xor_mask(1u << PIN_HEARTBEAT); }

bool interlock_mon(void) { return gpio_get(PIN_MON); }

uint32_t interlock_flag_events(unsigned axis, uint32_t *last_us) {
    if (axis >= NUM_AXES) return 0;
    if (last_us) *last_us = flag_last_us[axis];
    return flag_count[axis];
}

void dbg0(bool v) { gpio_put(PIN_DBG0, v); }
void dbg1(bool v) { gpio_put(PIN_DBG1, v); }

// HardFault on either core: brake first, stop step clocks, wait T_d, then standby.
// Runs from RAM so a broken flash/XIP state does not stop it. HEARTBEAT stops
// here as well, so the hardware path (HB_OK) takes over if this handler hangs.
void __not_in_flash_func(isr_hardfault)(void) {
    sio_hw->gpio_clr = (1u << PIN_EM1) | (1u << PIN_EM2);
    stck_kill_all();
    sio_hw->gpio_set = 1u << PIN_DBG0;  // marker: handler entered
    uint32_t t0 = timer_hw->timerawl;
    while (timer_hw->timerawl - t0 < T_D_MS * 1000u) {
    }
    sio_hw->gpio_clr = 1u << PIN_STBY_MCU;
    while (true) __wfi();
}
