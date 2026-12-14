// STEP400mk2 Phase 4 evaluation firmware (pico-sdk).
// Test plan: docs/findings/phase4_test_plan.md. Core 1 = control (driver SPI, STCK,
// HEARTBEAT), core 0 = console and W5500.
#include <stdio.h>

#include "console.h"
#include "control.h"
#include "pico/multicore.h"
#include "pico/stdlib.h"
#include "w5500_min.h"

int main(void) {
    stdio_init_all();
    control_queues_init();
    control_core0_alive();
    multicore_launch_core1(control_core1_entry);
    w5500_init();
    printf("\nSTEP400mk2 eval-p4. Brakes engaged, drivers in standby. Type help.\n> ");
    while (true) {
        control_core0_alive();
        console_poll();
    }
}
