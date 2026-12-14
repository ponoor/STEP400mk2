#include "stck.h"

#include "config.h"
#include "hardware/clocks.h"
#include "hardware/pio.h"
#include "stck.pio.h"

#define STCK_OVERHEAD_CYCLES 70u  // see stck.pio

static const uint stck_pins[NUM_AXES] = {PIN_STCK1, PIN_STCK2};
static PIO const pio = pio0;
// SM 0..1: step generators, SM 2..3: edge counters
static uint32_t last_x[NUM_AXES];

void stck_init(void) {
    uint off_gen = pio_add_program(pio, &stck_program);
    uint off_cnt = pio_add_program(pio, &edgecount_program);
    for (unsigned a = 0; a < NUM_AXES; a++) {
        uint pin = stck_pins[a];
        uint sm_gen = a;
        uint sm_cnt = a + 2;

        pio_gpio_init(pio, pin);
        gpio_pull_down(pin);
        pio_sm_set_consecutive_pindirs(pio, sm_gen, pin, 1, true);
        pio_sm_config c = stck_program_get_default_config(off_gen);
        sm_config_set_set_pins(&c, pin, 1);
        sm_config_set_clkdiv_int_frac(&c, 1, 0);
        pio_sm_init(pio, sm_gen, off_gen, &c);
        pio_sm_exec(pio, sm_gen, pio_encode_set(pio_pins, 0));
        pio_sm_put(pio, sm_gen, 0);  // start stopped

        pio_sm_config cc = edgecount_program_get_default_config(off_cnt);
        sm_config_set_in_pins(&cc, pin);
        sm_config_set_clkdiv_int_frac(&cc, 1, 0);
        pio_sm_init(pio, sm_cnt, off_cnt, &cc);
        pio_sm_exec(pio, sm_cnt, pio_encode_set(pio_x, 0));
        last_x[a] = 0;
    }
    pio_set_sm_mask_enabled(pio, 0xF, true);
}

float stck_set_hz(unsigned axis, float hz) {
    if (axis >= NUM_AXES) return 0.0f;
    uint sm = axis;
    if (hz <= 0.0f) {
        pio_sm_put_blocking(pio, sm, 0);
        return 0.0f;
    }
    float sys = (float)clock_get_hz(clk_sys);
    float cycles = sys / hz;
    if (cycles < (float)(STCK_OVERHEAD_CYCLES + 1u)) cycles = (float)(STCK_OVERHEAD_CYCLES + 1u);
    uint32_t x = (uint32_t)(cycles + 0.5f) - STCK_OVERHEAD_CYCLES;
    pio_sm_put_blocking(pio, sm, x);
    return sys / (float)(x + STCK_OVERHEAD_CYCLES);
}

uint32_t stck_take_count(unsigned axis) {
    if (axis >= NUM_AXES) return 0;
    uint sm = axis + 2;
    // X counts down from 0 (wraps), so pulses = previous X - current X.
    pio_sm_exec(pio, sm, pio_encode_mov(pio_isr, pio_x));
    pio_sm_exec(pio, sm, pio_encode_push(false, false));
    uint32_t x = pio_sm_get_blocking(pio, sm);
    uint32_t n = last_x[axis] - x;
    last_x[axis] = x;
    return n;
}

void __not_in_flash_func(stck_kill_all)(void) {
    // Disable generators and force the pins low. No blocking calls.
    pio_set_sm_mask_enabled(pio, 0x3, false);
    for (unsigned a = 0; a < NUM_AXES; a++) {
        pio_sm_exec(pio, a, pio_encode_set(pio_pins, 0));
    }
}
