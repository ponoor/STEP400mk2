// Requests from core 0 (console) to core 1 (control loop). Core 1 owns the driver SPI,
// the step clocks and HEARTBEAT, like the planned mk2 split (block_diagram.md 1 章).
#pragma once
#include <stdint.h>

#include "config.h"

enum req_type {
    REQ_SET_HZ,       // axis, f (Hz)
    REQ_GET_PARAM,    // reg
    REQ_SET_PARAM,    // reg, v[]
    REQ_GET_STATUS,
    REQ_CMD,          // v[] = command byte per axis
    REQ_DIR,          // mask, v[] = dir per axis
    REQ_REVERSE,      // mask: reverse now (T3), with DBG0 marker
    REQ_REV_TEST,     // n reversals at f Hz, period_ms between them
    REQ_POS,          // pulse count vs ABS_POS
    REQ_SPI_TEST,     // n SetParam/GetParam round trips
    REQ_HANG,         // core 1 hangs with interrupts off (T7 #4)
};

typedef struct {
    uint8_t type;
    uint8_t axis;
    uint8_t reg;
    uint8_t mask;
    uint32_t n;
    uint32_t period_ms;
    float f;
    uint32_t v[NUM_AXES];
} request_t;

typedef struct {
    int32_t ok;
    uint32_t v[NUM_AXES];
    int32_t pos[NUM_AXES];      // signed pulse count kept by firmware
    uint32_t t_us[3];           // timing results (meaning depends on the request)
} response_t;

void control_core1_entry(void);
// Called by core 0 once per loop so core 1 can tell core 0 is alive.
void control_core0_alive(void);
response_t control_request(const request_t *r);
void control_queues_init(void);
