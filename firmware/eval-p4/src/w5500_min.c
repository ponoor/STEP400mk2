#include "w5500_min.h"

#include "config.h"
#include "hardware/gpio.h"
#include "hardware/spi.h"
#include "pico/time.h"

static volatile uint32_t int_count;

static void int_irq(void) {
    if (gpio_get_irq_event_mask(PIN_W5500_INT) & GPIO_IRQ_EDGE_FALL) {
        gpio_acknowledge_irq(PIN_W5500_INT, GPIO_IRQ_EDGE_FALL);
        int_count++;
    }
}

static uint8_t read_common(uint16_t addr) {
    // Frame: address (16 bit), control (BSB = 0 common, RWB = 0 read, OM = 00 VDM), data
    uint8_t hdr[3] = {(uint8_t)(addr >> 8), (uint8_t)addr, 0x00};
    uint8_t v = 0;
    gpio_put(PIN_W5500_CS, 0);
    spi_write_blocking(W5500_SPI, hdr, 3);
    spi_read_blocking(W5500_SPI, 0x00, &v, 1);
    gpio_put(PIN_W5500_CS, 1);
    return v;
}

void w5500_init(void) {
    spi_init(W5500_SPI, W5500_SPI_HZ);
    spi_set_format(W5500_SPI, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(PIN_W5500_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_W5500_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_W5500_MISO, GPIO_FUNC_SPI);
    gpio_init(PIN_W5500_CS);
    gpio_put(PIN_W5500_CS, 1);
    gpio_set_dir(PIN_W5500_CS, GPIO_OUT);

    gpio_init(PIN_W5500_RST);
    gpio_set_dir(PIN_W5500_RST, GPIO_OUT);
    gpio_put(PIN_W5500_RST, 0);
    sleep_ms(1);  // RSTn low >= 500 us
    gpio_put(PIN_W5500_RST, 1);
    sleep_ms(2);  // PLL lock time (要確認)

    gpio_init(PIN_W5500_INT);
    gpio_set_dir(PIN_W5500_INT, GPIO_IN);
    gpio_pull_up(PIN_W5500_INT);
    gpio_add_raw_irq_handler(PIN_W5500_INT, int_irq);
    gpio_set_irq_enabled(PIN_W5500_INT, GPIO_IRQ_EDGE_FALL, true);
}

uint8_t w5500_version(void) { return read_common(0x0039); }

uint32_t w5500_int_count(void) { return int_count; }
