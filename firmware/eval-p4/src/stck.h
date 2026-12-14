#pragma once
#include <stdbool.h>
#include <stdint.h>

void stck_init(void);
// Set the step frequency of one axis. 0 stops the output after the current pulse.
// Returns the frequency actually programmed (rounded to whole PIO cycles).
float stck_set_hz(unsigned axis, float hz);
// Pulses emitted since the last call (read from the edge counter state machine).
uint32_t stck_take_count(unsigned axis);
// Stop all step outputs immediately (safe to call from a fault handler).
void stck_kill_all(void);
