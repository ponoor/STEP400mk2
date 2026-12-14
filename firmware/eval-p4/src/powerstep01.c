#include "powerstep01.h"

#include "hardware/gpio.h"
#include "hardware/spi.h"
#include "pico/time.h"

static volatile bool bus_busy;

static const uint8_t reg_len[0x1C] = {
    [PS_ABS_POS] = 3, [PS_EL_POS] = 2, [PS_MARK] = 3, [PS_SPEED] = 3,
    [PS_ACC] = 2, [PS_DEC] = 2, [PS_MAX_SPEED] = 2, [PS_MIN_SPEED] = 2,
    [PS_KVAL_HOLD] = 1, [PS_KVAL_RUN] = 1, [PS_KVAL_ACC] = 1, [PS_KVAL_DEC] = 1,
    [PS_INT_SPEED] = 2, [PS_ST_SLP] = 1, [PS_FN_SLP_ACC] = 1, [PS_FN_SLP_DEC] = 1,
    [PS_K_THERM] = 1, [PS_ADC_OUT] = 1, [PS_OCD_TH] = 1, [PS_STALL_TH] = 1,
    [PS_FS_SPD] = 2, [PS_STEP_MODE] = 1, [PS_ALARM_EN] = 1, [PS_GATECFG1] = 2,
    [PS_GATECFG2] = 1, [PS_CONFIG] = 2, [PS_STATUS] = 2,
};

unsigned ps_reg_len(uint8_t reg) { return reg < sizeof reg_len ? reg_len[reg] : 0; }

void ps_init(void) {
    spi_init(DRV_SPI, DRV_SPI_HZ);
    // PowerSTEP01: CPOL = 1, CPHA = 1 (data captured on the rising edge, clock idles high)
    spi_set_format(DRV_SPI, 8, SPI_CPOL_1, SPI_CPHA_1, SPI_MSB_FIRST);
    gpio_set_function(PIN_DRV_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_DRV_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_DRV_MISO, GPIO_FUNC_SPI);
    gpio_init(PIN_DRV_CS);
    gpio_put(PIN_DRV_CS, 1);
    gpio_set_dir(PIN_DRV_CS, GPIO_OUT);
}

// One CS frame: one byte per device. tx/rx are indexed by axis.
static void frame(const uint8_t tx[NUM_AXES], uint8_t rx[NUM_AXES]) {
    uint8_t t[NUM_AXES], r[NUM_AXES];
    // The first byte on the wire ends up in the last device of the chain.
    for (unsigned k = 0; k < NUM_AXES; k++) t[k] = tx[NUM_AXES - 1 - k];
    gpio_put(PIN_DRV_CS, 0);
    spi_write_read_blocking(DRV_SPI, t, r, NUM_AXES);
    gpio_put(PIN_DRV_CS, 1);
    busy_wait_us_32(1);  // CS high time tdisCS (625 ns min, DS9836 Table 5)
    if (rx)
        for (unsigned k = 0; k < NUM_AXES; k++) rx[NUM_AXES - 1 - k] = r[k];
}

// Command byte + n argument bytes (MSB first) on every axis.
static void xfer(const uint8_t cmd[NUM_AXES], const uint32_t arg[NUM_AXES], unsigned n,
                 uint32_t out[NUM_AXES]) {
    uint8_t tx[NUM_AXES], rx[NUM_AXES];
    uint32_t acc[NUM_AXES] = {0};
    bus_busy = true;
    frame(cmd, NULL);
    for (unsigned i = 0; i < n; i++) {
        unsigned shift = 8u * (n - 1u - i);
        for (unsigned a = 0; a < NUM_AXES; a++) tx[a] = arg ? (uint8_t)(arg[a] >> shift) : 0;
        frame(tx, rx);
        for (unsigned a = 0; a < NUM_AXES; a++) acc[a] = (acc[a] << 8) | rx[a];
    }
    bus_busy = false;
    if (out)
        for (unsigned a = 0; a < NUM_AXES; a++) out[a] = acc[a];
}

void ps_get_param(uint8_t reg, uint32_t out[NUM_AXES]) {
    uint8_t c[NUM_AXES];
    for (unsigned a = 0; a < NUM_AXES; a++) c[a] = PS_GET_PARAM | reg;
    xfer(c, NULL, ps_reg_len(reg), out);
}

void ps_set_param(uint8_t reg, const uint32_t val[NUM_AXES]) {
    uint8_t c[NUM_AXES];
    for (unsigned a = 0; a < NUM_AXES; a++) c[a] = PS_SET_PARAM | reg;
    xfer(c, val, ps_reg_len(reg), NULL);
}

void ps_get_status(uint16_t out[NUM_AXES]) {
    uint8_t c[NUM_AXES];
    uint32_t v[NUM_AXES];
    for (unsigned a = 0; a < NUM_AXES; a++) c[a] = PS_GET_STATUS;
    xfer(c, NULL, 2, v);
    for (unsigned a = 0; a < NUM_AXES; a++) out[a] = (uint16_t)v[a];
}

void ps_cmd(const uint8_t cmd[NUM_AXES]) { xfer(cmd, NULL, 0, NULL); }

void ps_step_clock(uint8_t mask, const uint8_t dir[NUM_AXES]) {
    uint8_t c[NUM_AXES];
    for (unsigned a = 0; a < NUM_AXES; a++)
        c[a] = (mask & (1u << a)) ? (uint8_t)(PS_STEP_CLOCK | (dir[a] ? 1u : 0u)) : PS_NOP;
    ps_cmd(c);
}

bool ps_busy(void) { return bus_busy; }
