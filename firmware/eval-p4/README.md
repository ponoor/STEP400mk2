# eval-p4 — Phase 4 evaluation firmware

pico-sdk firmware for the Phase 4 evaluation set: W5500-EVB-Pico2 + X-NUCLEO-IHM03A1 ×2 + the interlock breadboard.
The wiring, the tests (T1–T10) and the pass criteria are in [`docs/findings/phase4_test_plan.md`](../../docs/findings/phase4_test_plan.md). The pin map in `src/config.h` must match section 1.1 of that document.

Status: builds with pico-sdk 2.3.1 (arm-none-eabi-gcc 13.2). **Not yet run on hardware.**

## What is in it

| File | Role | Test |
|---|---|---|
| `src/stck.pio`, `src/stck.c` | STCK generator (one PIO state machine per axis, high time 427 ns) and an edge counter on the same pin | T1, T3 |
| `src/powerstep01.c` | Daisy-chain SPI driver (SPI1, 4 MHz, mode 3), GetParam / SetParam / GetStatus / StepClock | T2, T3 |
| `src/control.c` | Core 1: 1 ms control loop, HEARTBEAT, owns the driver SPI and STCK; reversal and SPI tests | T2, T3, T7 |
| `src/interlock.c` | MCU side of the brake interlock (EM, STBY_MCU, FLT_CLR, FLAG interrupts), RAM HardFault handler | T7 |
| `src/w5500_min.c` | W5500 reset, VERSIONR, INTn counter (network stack not yet) | T8 (bring-up only) |
| `src/console.c` | Line console on UART0 (Debug Probe, 115200 bps). Type `help` | — |

HEARTBEAT toggles on core 1 every control period, and only while core 0 has looped within the last 3 ms, so a hang on either core stops it.

## Build

```sh
cd ~/Library/CloudStorage/Dropbox/data/StepperProject/STEP400/STEP400mk2/firmware/eval-p4
PICO_SDK_PATH=~/pico-sdk cmake -S . -B build -G Ninja
ninja -C build
```

One-time setup (macOS, Homebrew):

```sh
brew install cmake ninja
brew install --cask gcc-arm-embedded
git clone -b 2.3.1 https://github.com/raspberrypi/pico-sdk.git ~/pico-sdk
git -C ~/pico-sdk submodule update --init
```

Flash: hold BOOTSEL while plugging in USB, then copy `build/eval_p4.uf2` to the `RP2350` drive.

## Not done yet

- W5500 network stack (WIZnet ioLibrary), interrupt receive and asynchronous send (T8).
- Watchdog with early warning (T7 #5), flash write while keeping HEARTBEAT (T7 #10), EM read-back check (T7 #12).
- Acceleration profiles for T1 (only fixed frequencies now).
- Which parts move to the product firmware and are shared with STEP800 is decided after the Phase 4 results. The PowerSTEP01 register map differs from the L6470 used on STEP800, so only the daisy-chain framing and the STCK generator are candidates.
