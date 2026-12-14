// MCU side of the brake interlock (docs/architecture/safety_interlock.md).
// The hardware (74HC on the breadboard) decides; these are only its inputs.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define T_D_MS 100u  // brake engage wait before STBY in the fault handler (T_d upper end)

void interlock_init(void);
void interlock_set_em(uint8_t mask);  // bit n = release brake n
uint8_t interlock_em(void);
void interlock_set_stby(bool run);    // STBY_MCU: true = drivers out of standby
void interlock_flt_clr(void);         // rising edge on FLT_CLR
void interlock_heartbeat(void);       // toggle HEARTBEAT (call once per control period)
bool interlock_mon(void);             // MON input (HB_OK read-back by default)
// FLAG falling edges seen since boot, and the time of the last one.
uint32_t interlock_flag_events(unsigned axis, uint32_t *last_us);
void dbg0(bool v);
void dbg1(bool v);
