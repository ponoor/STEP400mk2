// Pin map for the Phase 4 evaluation set.
// Source: docs/findings/phase4_test_plan.md section 1.1 (keep both in sync).
// Board: W5500-EVB-Pico2 (Pico 2 pinout) + X-NUCLEO-IHM03A1 x2 wired individually.
#pragma once

#define NUM_AXES 2

// Debug UART (Debug Probe)
#define PIN_UART_TX 0
#define PIN_UART_RX 1

// Step clocks (PIO0, one state machine per axis)
#define PIN_STCK1 2
#define PIN_STCK2 3

// Timing markers for the logic analyser
#define PIN_DBG0 4  // event marker (command issued, fault injected)
#define PIN_DBG1 5  // core 1 control period

// Driver status (open drain from PowerSTEP01)
#define PIN_FLAG1 6
#define PIN_FLAG2 7
#define PIN_BUSY1 8
#define PIN_BUSY2 9

// Driver SPI (daisy chain, MCU MOSI -> #1 SDI, #1 SDO -> #2 SDI, #2 SDO -> MCU MISO)
#define DRV_SPI spi1
#define PIN_DRV_SCK 10
#define PIN_DRV_MOSI 11
#define PIN_DRV_MISO 12
#define PIN_DRV_CS 13
#define DRV_SPI_HZ (4u * 1000u * 1000u)

// Interlock inputs driven by the MCU
#define PIN_STBY_MCU 14
#define PIN_HEARTBEAT 15
#define PIN_FLT_CLR 22
#define PIN_EM1 26
#define PIN_EM2 27
#define PIN_MON 28  // default: HB_OK read-back

// W5500 (fixed on the EVB)
#define W5500_SPI spi0
#define PIN_W5500_MISO 16
#define PIN_W5500_CS 17
#define PIN_W5500_SCK 18
#define PIN_W5500_MOSI 19
#define PIN_W5500_RST 20
#define PIN_W5500_INT 21
#define W5500_SPI_HZ (25u * 1000u * 1000u)

// Control loop on core 1
#define CONTROL_PERIOD_US 1000u
