// W5500 bring-up only: reset, VERSIONR, INTn counter.
// The network stack (WIZnet ioLibrary, interrupt receive, async send) is the next step.
#pragma once
#include <stdint.h>

void w5500_init(void);
uint8_t w5500_version(void);  // 0x04 on a working W5500
uint32_t w5500_int_count(void);
