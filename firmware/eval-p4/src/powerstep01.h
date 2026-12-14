// Minimal PowerSTEP01 daisy-chain driver for the Phase 4 evaluation.
// Register addresses and command codes are the same as the R1 firmware
// (PowerSTEP01 DS9836 section 11). Axis 0 is the first device in the chain
// (nearest to MCU MOSI).
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "config.h"

enum ps_reg {
    PS_ABS_POS = 0x01,
    PS_EL_POS = 0x02,
    PS_MARK = 0x03,
    PS_SPEED = 0x04,
    PS_ACC = 0x05,
    PS_DEC = 0x06,
    PS_MAX_SPEED = 0x07,
    PS_MIN_SPEED = 0x08,
    PS_KVAL_HOLD = 0x09,
    PS_KVAL_RUN = 0x0A,
    PS_KVAL_ACC = 0x0B,
    PS_KVAL_DEC = 0x0C,
    PS_INT_SPEED = 0x0D,
    PS_ST_SLP = 0x0E,
    PS_FN_SLP_ACC = 0x0F,
    PS_FN_SLP_DEC = 0x10,
    PS_K_THERM = 0x11,
    PS_ADC_OUT = 0x12,
    PS_OCD_TH = 0x13,
    PS_STALL_TH = 0x14,
    PS_FS_SPD = 0x15,
    PS_STEP_MODE = 0x16,
    PS_ALARM_EN = 0x17,
    PS_GATECFG1 = 0x18,
    PS_GATECFG2 = 0x19,
    PS_CONFIG = 0x1A,
    PS_STATUS = 0x1B,
};

enum ps_cmd {
    PS_NOP = 0x00,
    PS_SET_PARAM = 0x00,
    PS_GET_PARAM = 0x20,
    PS_RUN = 0x50,
    PS_STEP_CLOCK = 0x58,
    PS_MOVE = 0x40,
    PS_RESET_POS = 0xD8,
    PS_RESET_DEVICE = 0xC0,
    PS_SOFT_STOP = 0xB0,
    PS_HARD_STOP = 0xB8,
    PS_SOFT_HIZ = 0xA0,
    PS_HARD_HIZ = 0xA8,
    PS_GET_STATUS = 0xD0,
};

void ps_init(void);
// Byte length of a register's value (0 for an unknown register).
unsigned ps_reg_len(uint8_t reg);
// Same register on every axis.
void ps_get_param(uint8_t reg, uint32_t out[NUM_AXES]);
void ps_set_param(uint8_t reg, const uint32_t val[NUM_AXES]);
void ps_get_status(uint16_t out[NUM_AXES]);
// One command byte per axis, no argument (PS_NOP for axes left alone).
void ps_cmd(const uint8_t cmd[NUM_AXES]);
// StepClock with direction per axis (dir: 1 = forward). mask selects the axes.
void ps_step_clock(uint8_t mask, const uint8_t dir[NUM_AXES]);
// True while a frame is on the bus (read by the reversal test).
bool ps_busy(void);
