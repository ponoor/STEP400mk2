# r1-bench: STEP400_R1 bench measurements

Scripts for two investigations on the STEP400 r1:

1. the HardFault when the USB cable is unplugged while Ethernet is connected;
2. the phase current of a motor, at standstill and while turning, in the voltage and current modes.

The scripts are public; configuration, raw data, record sheets and firmware images are
written under `work/r1_measurement/` (not in the repository). Nothing is written inside
this folder.

| Script | Plan | Contents |
|---|---|---|
| `usb_matrix.py` | U0, U1, X4 | the unplug conditions of `conditions.example.toml`, resumable |
| `ad2_check.py` | - | AD2 channel check: range gain or common mode (step by step, with a multimeter) |
| `usb_scope.py` | U2 | AD2 waveforms of two points, slow (10 s) or fast (triggered) |
| `torque.py` | T1-0, T1 | INA240 check (`cal`, optional), peak position, standstill current against KVAL |
| `speed.py` | T3 | phase current amplitude against speed (unloaded shaft) |
| `pwm_duty.py` | T1-4, T2 | actual duty of OUT1A / OUT2A, motor supply voltage |
| `summarize.py` | | tables and graphs from the record sheets |

## Setup

The venv is the one of the firmware bench (outside Dropbox):

```bash
cd tools/r1-bench
ln -s ~/.venvs/step-hil .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p ../../work/r1_measurement
cp r1bench.example.toml ../../work/r1_measurement/r1bench.toml
```

Edit the copy (`--config` defaults to it): supply voltage, motor, serial ports, ELF. Other
`/dev/cu.usbmodem*` devices left plugged in go into `[serial] ignore_ports`.
WaveForms must be installed with `/Library/Frameworks/dwf.framework` in place, and the
WaveForms app closed while a script runs.

Network: board at `10.0.0.100 + id`, Mac wired adapter `10.0.0.10` (`en9`) at a switch
without uplink.

Tests (no hardware): `.venv/bin/python -m pytest -p no:cacheprovider tests`

## Safety rules (enforced in the code where possible)

- The AD2 is used as inputs only: no waveform generator, supply, pattern or digital output.
- Phase current never above the motor's rating. Every OSC message goes through
  `r1bench/current.py`: KVAL / TVAL above the limit are not sent, energizing commands are
  refused if the settings on the board are above it, and unlisted addresses (`/free`,
  `/resetDevice`, `/saveConfig`, ...) cannot be sent.
  Voltage mode: `VS * KVAL / 256 / (R_phase + R_shunt + R_wire)`; current mode:
  `(TVAL + 1) * 78.125 mA`.
- **The limit is only as good as the config.** Check `[supply]` and `[motor]` whenever the
  motor or the supply changes.
- The USB tests (`usb_scope.py`, `usb_matrix.py`) use no motor and no brake: they send
  `/hardHiZ 255`, read `/getHiZ` of all axes and stop if one is not in HiZ, at the start and
  at the end of each run (`hiz_start`, `hiz_end` in `summary.json`; the end check needs the
  LAN on the Mac). The brake settings are never sent; J7 is not recorded.
- Only the USB serial commands `s`, `c`, `T`, `H` are sent.
- Brake wiring, supply, fuses, bootloader and NVM user row are not touched.
- Scope inputs within +-25 V; OUT1A / VS measurements only up to 24 V.
- Changing between the voltage and current modes needs HiZ. `speed.py` (unloaded shaft)
  sends `/hardHiZ` by itself; after an error or Ctrl-C it sends it at once, without a ramp.

## Requests to the operator

Lines starting with `OPERATOR:` ask for an action. Unplugging and plugging in are
detected from the board's serial port. Other requests are answered in the terminal
(`q` aborts). Without a terminal the request is written to `OPERATOR_REQUEST.txt` in the
result folder and the script waits for `OPERATOR_ANSWER.txt`.

## Wiring

USB measurements (plan 3.3). One AD2 GND wire to J8-1; both ends of each channel on the
board. The board prints the Arduino pin names, not the connector pin numbers, so both
are given (J7 and J8 labels are on the bottom side).

| Point | Scope + | Scope - |
|---|---|---|
| A | 3.3 V (J8-2, silk 3.3V) | J8-1, silk GND |
| B | 5 V (J8-6, silk 5V) | J8-1, silk GND |
| C | VDDCORE decoupling capacitor (position to be confirmed on the board) | its GND |
| D | USB-C shell | J8-1, silk GND |
| E | RJ45 shield | J8-1, silk GND |
| F | power input GND (terminal block / DC jack) | J8-1, silk GND |

| Digital | Board |
|---|---|
| DIO 8 | P0, loop toggle (J8-5, silk D38) |

Phase current measurements (plan 3.5):

| Signal | Connection |
|---|---|
| Scope 1+ / 1- | INA240 module output / GND |
| Scope 2+ / 2- | OUT1A, OUT2A or VS / GND (`pwm_duty.py` only) |
| Scope 2+ / 2- | `torque.py cal --reference shunt` only: on the **INA240's IN+ / IN- pins** (the module's IN+ / IN- pins; 2+ on IN+, where the current comes in). **Not** the shunt's terminals: contact drops made it read 10 % low on 2026-12-12 |
| Scope 2+ / 2- | `torque.py t1`: across the motor's phase A winding (differential, +-25 V; the INA240 shunt is outside it). The mean of the 1 MS/s record (0.2 s) is the terminal voltage, R = V / I |
| INA240 module | in series with the measured phase; 5 V and GND common with the board (J8-1, silk GND); **REF to GND** (0 to about 2.4 A, 2 V/A with the 0.1 ohm shunt) |

## INA240 without a multimeter

`find-peak`, `t1`, `speed.py` and `pwm_duty.py --ch2 out1a|out2a` use the **nominal gain**
(20 x `r_shunt` V/A, 2 V/A for 0.1 ohm) and a **zero taken automatically**: before each
measurement (`find-peak`, `t1`: once before energizing; `speed.py`: before each sweep; no zero
during a sweep) the axis is put in HiZ and the output is averaged
for 0.5 s.

- The zero must be near 0 V (REF = GND, +-50 mV) or near 2.5 V (REF = midpoint, +-0.25 V);
  otherwise the script stops (check REF, the 5 V supply, the wiring).
- With the zero at 2.5 V the output saturates above about 1.2 A (`out_max_v` 4.9 V):
  a condition above that stops before the motor is energized. Set REF to GND for 1.9-2.2 A.
- `r_shunt` is in `[ina240]` (default 0.1 ohm). With any other shunt (e.g. 0.05 ohm, not
  recommended: solder resistance) a measurement is allowed only when `ina240_cal.json`
  exists (`torque.py cal` with 4 points or more), and its gain is used.
- `[ina240] ref = "gnd"` (the module is modified: REF1 and REF2 to GND, 0 to about 2.4 A):
  the script stops if the zero says otherwise.
- `torque.py cal --reference shunt` checks the gain without a multimeter (default points `0,1.0`):

  ```bash
  .venv/bin/python torque.py cal --reference shunt --psu-amps 0,1.02
  ```

  `--psu-amps` is the bench supply's current display for each point (asked at each point if
  omitted; write every digit shown, the digits are recorded). Per point the table gives the
  INA240 current (nominal gain), the IN+/IN- voltage / `r_shunt`, the supply's display, and
  the difference [%] from the shunt value; `summary.json` has the same. The gain from the
  shunt voltage within +-5 % of the nominal: the nominal gain is used (`ina240_cal_check.json`).
  Outside: the shunt gain is saved as `ina240_cal.json` with `use_by_default: false`, **as a
  record only**. `find-peak`, `t1`, `speed.py` always use the nominal gain unless `--use-cal` is given.
  With the supply's display (`--psu-amps`), if two of the three currents (INA240 nominal, shunt
  voltage, supply display) agree within +-3 % and one does not, the table is followed by a line
  naming the one that is off (also in `summary.json` `odd_one_out`). The multimeter reference
  (default) with fewer than 4 points writes only `ina240_cal_check.json`.
- `ad2_check.py` separates a range gain error from a common-mode disturbance of the AD2 inputs:
  step 1 (no current, no supply/R1/motor) reads ch 1 and ch 2 at a battery (~1.5 V), a divided
  ~0.1 V and 0 V on both ranges, against the new multimeter; step 2 (~1 A, the current-check
  circuit) puts both inputs of a channel on the INA240 IN- (+-2.5 V). Result: `ad2_check.json`
  with the verdict (gain beyond 1 % -> range gain; else median >= +10 mV -> common mode; else
  unresolved). Channels / ranges with a gain error beyond 1 % or an offset beyond 5 mV are
  listed as `ad2_warnings` in the `summary.json` of later runs. Run it with
  `.venv/bin/python ad2_check.py`.
- `summary.json` has `ina240`: gain source (`nominal` / `calibrated`), gain, REF, every zero,
  and the contents of `ina240_cal_check.json` (and of `ina240_cal.json` when used).
- `t1` records the INA240 output (ch 1) and the phase A terminals (ch 2) together for 0.2 s
  at 1 MS/s at every point; R = mean terminal V / current, and the R of each KVAL, its distance
  from the mean and the straight line V = R I + offset are in `summary.json`
  (`r_deviation`, `terminal_line`; with `linear` for current against KVAL).
  `t1 --tester` also asks for the multimeter readings (cold resistance, terminal voltage;
  the latter goes to the `note` column).

## Order of a phase current session

```bash
.venv/bin/python torque.py find-peak --phase A
```

```bash
.venv/bin/python torque.py t1 --phase A
```

```bash
.venv/bin/python speed.py
```

```bash
.venv/bin/python summarize.py
```

### find-peak

One electrical cycle in steps of 16 (1/128 microsteps). It stops only on what a wiring error
looks like: the largest current below 10 % of the expected one, or current over less than 25 %
or more than 60 % of the cycle. A low current is normal at a low duty; the ratio is printed
and saved. The peak is the middle of the flat top (>= 98 % of the maximum). `peak_A.json` also
has `pwm_leg`, the output that switches at that EL_POS. It stays valid while the wiring
direction and the microstep setting are the same.

### t1 and pwm_duty

- `t1` measures the two lowest KVALs first. If terminal V / current is below half of
  `r_phase`, ch 2 is not across the winding and it stops (it names the shunt, or swapped
  leads). After a shunt check of the INA240 it also asks whether ch 2 was moved.
- `pwm_duty.py --ch2 out1a|out2a --kval 16` stops if the probed output does not switch
  (duty 0 or 1, at 0 V or at the supply): move ch 2 to the other output of phase A.

### speed.py

Unloaded shaft: **nothing attached**, the motor spins up to 8 rev/s (1600 full steps/s).
Needs `find-peak`; the KVAL of the voltage mode comes from the line of the newest `t1` of the
same motor and supply (else from the formula, and it says so).

- `--conditions bemf,nobemf,current`: voltage mode with the BEMF compensation of
  `[motor] bemf_param`; the same with ST_SLP and FN_SLP 0; current mode with TVAL.
- `--currents 1.0,1.9`, `--speeds 50,100,200,400,800,1600`, `--acc 200`.
- The KVAL never exceeds the current limit (formula, rated current). With PKP246 at 24 V
  that holds the voltage mode at KVAL 36, about 1.65 A on the T1 line, when 1.9 A is asked.
- Per speed: at least 20 electrical cycles, the median of every PWM period, then the median
  of the top 5 % of each positive half cycle, averaged. Faster speeds are skipped below
  10 % of the standstill amplitude; an amplitude above the rating stops the run.
- Questions: one before the sweeps, one after each condition (did it keep turning).
- Results: `summary.json`, `wave_*.png`, `speed_<condition>.png`, `speed_all.png`, and the
  rows of `results/log_speed.csv`.

## Firmware

Built from `step-series-unified-firmware` (its sources unchanged) with `-g` and a fixed
`SOURCE_DATE_EPOCH`, outside its `.pio` folder:

```bash
cd <step-series-unified-firmware>
SOURCE_DATE_EPOCH=<unix time> PLATFORMIO_BUILD_DIR=<scratch dir> PLATFORMIO_BUILD_FLAGS=-g \
  pio run -e step400_devlib_probe
```

Copy `firmware.elf` / `firmware.bin` to `work/r1_measurement/results/elf/` with the
commit hash and the time in the name. Environments: `step400_devlib_probe` (test build
with the fault record), `step400_devlib` (product build),
`step400_proto_r4_devlib` (STEP400 proto_4).

## Flashing

Flash the saved `.bin` with `bossac` and name the port. **Do not pick the AD2's port**
(`/dev/cu.usbserial-*`); the board is a `/dev/cu.usbmodem*`, as are other Teensy boards
on the Mac, so unplug those first.

```bash
ls /dev/cu.usbmodem*
```

Open the port at 1200 baud to enter the bootloader (use the port from above):

```bash
~/.venvs/step-hil/bin/python -c "import serial,sys,time; s=serial.Serial(sys.argv[1],1200); s.dtr=False; time.sleep(0.1); s.close()" /dev/cu.usbmodemXXXX
```

The bootloader appears as a `usbmodem` port, possibly with another number:

```bash
ls /dev/cu.usbmodem*
```

```bash
~/.platformio/packages/tool-bossac/bossac --port=cu.usbmodemYYYY --write --verify --reset --erase -U true <firmware>.bin
```

Then check the build time with `/getVersion` or `s` (`Compile date`, UTC of
`SOURCE_DATE_EPOCH`).
