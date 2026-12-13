"""The test axis in the phase current tests: setup, moves in 1/128 microsteps, INA240."""

from __future__ import annotations

import json
import time

import numpy as np

from . import bench, scope, torquecalc
from .current import GuardedLink
from .operator import Operator

STEP_SEL = {"voltage": 7, "current": 4}  # 1/128, 1/16 (the finest of the current mode)
REST_KVAL = 16  # left on the board at the end (bench.step400.toml)


class MotorError(Exception):
    pass


class Axis:
    def __init__(self, cfg, link, osc: GuardedLink):
        self.cfg, self.link, self.osc = cfg, link, osc
        self.axis = int(cfg.section("torque")["axis"])
        self.mode: str | None = None

    def ask(self, address: str, reply: str) -> list:
        return list(self.osc.request(address, self.axis, reply=reply).args)

    def _send(self, *message) -> None:
        t = time.monotonic_ns()
        self.osc.send(*message)
        time.sleep(0.1)
        errors = bench.command_errors(self.link, t)
        if errors:
            raise MotorError(f"{message}: {errors}")

    def hiz(self) -> None:
        """Current 0: the zero of the INA240 is read in this state."""
        self._send("/hardHiZ", self.axis)
        time.sleep(0.3)

    def configure(self, mode: str) -> None:
        """HiZ (required to change the mode), mode, microsteps. The firmware's brake is
        not touched (it stays disabled)."""
        a = self.axis
        self.hiz()
        self._send("/reportError", 1)
        # Safe settings first: the mode change applies the stored KVAL / TVAL.
        self._send("/setKval", a, *[REST_KVAL] * 4)
        self._send("/setTval", a, *[self.osc.limit.tval_for(0.5)] * 4)
        self._send("/setVoltageMode" if mode == "voltage" else "/setCurrentMode", a)
        self._send("/setMicrostepMode", a, STEP_SEL[mode])
        if mode == "voltage":
            self._send("/setBemfParam", a, *[int(v) for v in self.cfg.section("motor")["bemf_param"]])
        self._send("/setSpeedProfile", a, 100.0, 100.0, 30.0)
        self.mode = mode

    def set_current(self, target_a: float) -> dict:
        """KVAL or TVAL (all four) for the target, never above the rating."""
        limit = self.osc.limit
        if self.mode == "voltage":
            k = limit.kval_for(target_a)
            return self.set_kval(k)
        t = limit.tval_for(target_a)
        self._send("/setTval", self.axis, t, t, t, t)
        return {"tval": t, "expected_a": limit.check_tval([t])}

    def set_kval(self, kval: int) -> dict:
        self._send("/setKval", self.axis, kval, kval, kval, kval)
        return {"kval": kval, "expected_a": self.osc.limit.voltage_current(kval)}

    def energize(self) -> None:
        self._send("/hardStop", self.axis)
        time.sleep(0.5)

    def el_pos(self) -> int:
        _, full, micro = self.ask("/getElPos", "/elPos")[:3]
        return int(full) * 128 + int(micro)

    def move(self, ustep128: int) -> None:
        unit = 128 // (1 << STEP_SEL[self.mode])
        if ustep128 % unit:
            raise MotorError(f"{ustep128} is not a multiple of {unit} (1/128 microsteps)")
        if not ustep128:
            return
        self._send("/move", self.axis, ustep128 // unit)
        deadline = time.monotonic() + 20.0
        while int(self.ask("/getBusy", "/busy")[1]):
            if time.monotonic() > deadline:
                raise MotorError("move did not finish")
            time.sleep(0.05)

    def goto_el(self, target: int) -> None:
        """EL_POS is the driver's electrical angle: it sets the phase currents whatever happened
        before (reset included). The current mode moves in steps of 8 / 128."""
        unit = 128 // (1 << STEP_SEL[self.mode])
        self.move(round(torquecalc.el_delta(target, self.el_pos()) / unit) * unit)

    def registers(self, diag) -> dict:
        return {"kval": self.ask("/getKval", "/kval"), "tval": self.ask("/getTval", "/tval"),
                "config_register": self.ask("/getConfigRegister", "/configRegister"),
                "c": diag.configuration(), "s": diag.status()}


class Ina240:
    """INA240 module output read by the AD2. The default is the nominal gain
    (20 * r_shunt V/A) and a zero taken automatically with the motor in HiZ. The gain of
    `torque.py cal` is used only with use_cal (or with a shunt other than 0.1 ohm, which
    needs it)."""

    def __init__(self, cfg, ad2, use_cal: bool | None = None, gain_free: bool = False):
        c = cfg.section("ina240")
        self.ad2 = ad2
        self.channel = int(c["scope_channel"])
        self.r_shunt = float(c["r_shunt"])
        self.nominal = float(c.get("gain_v_per_a") or torquecalc.nominal_gain(self.r_shunt))
        self.tol = (float(c.get("zero_gnd_tol_v", 0.05)), float(c.get("zero_mid_v", 2.5)),
                    float(c.get("zero_mid_tol_v", 0.25)))
        self.zero_seconds = float(c.get("zero_seconds", 0.5))
        self.want_ref = c.get("ref")  # "gnd" / "mid": stop if the zero says otherwise
        self.out_max_v = float(c.get("out_max_v", 4.9))
        self.cal_path = cfg.file(c["cal"])
        self.cal_check_path = cfg.file(c["cal"].replace(".json", "_check.json"))
        self.source, self.gain = "nominal", self.nominal
        if not gain_free:
            # the calibration is used only on request (a cal result is a record, never a default)
            if bool(use_cal) or not torquecalc.uses_nominal_gain(self.r_shunt):
                if not self.cal_path.exists():
                    why = "--use-cal" if use_cal else f"r_shunt = {self.r_shunt} ohm (not 0.1)"
                    raise MotorError(f"{self.cal_path} not found: {why} needs 'torque.py cal' (4 points or more) first")
                self.source = "calibrated"
                self.gain = float(json.loads(self.cal_path.read_text())["fit"]["v_per_a"])
        self.zero_v: float | None = None
        self.noise_a = 0.0  # standard deviation of the last zero record
        self.ref: str | None = None
        self.zeros: list[dict] = []

    def volts(self, seconds: float = 1.0, rate: float = 1e6):
        for _ in range(3):
            cap = self.ad2.record(seconds, analog_channels=(self.channel,), analog_rate=rate)
            if cap.ok:
                return cap.analog[self.channel]
        raise MotorError(f"AD2: {cap.problems()}")

    def volts_with(self, other: int, seconds: float = 0.2, rate: float = 1e6):
        """The output and a second channel (e.g. a terminal voltage) recorded together."""
        for _ in range(3):
            cap = self.ad2.record(seconds, analog_channels=(self.channel, other), analog_rate=rate)
            if cap.ok:
                return cap.analog[self.channel], cap.analog[other]
        raise MotorError(f"AD2: {cap.problems()}")

    def take_zero(self, need_a: float, note: str = "") -> float:
        """The output at 0 A. The motor must be in HiZ (Axis.hiz()). Stops if the zero is
        neither 0 V nor about 2.5 V, or if need_a does not fit the range of that zero."""
        v = self.volts(self.zero_seconds, 100e3)
        zero, zero_mean = float(np.median(v)), float(np.mean(v))
        try:
            ref = torquecalc.classify_zero(zero, *self.tol)
            limit = torquecalc.check_range(zero, self.gain, self.out_max_v, need_a)
        except torquecalc.CalibrationError as ex:
            raise MotorError(str(ex)) from ex
        if self.want_ref and ref != self.want_ref:
            raise MotorError(f"INA240 zero {zero:.3f} V means REF = {ref}, but [ina240] ref = {self.want_ref!r}")
        self.zero_v, self.ref = zero, ref
        self.noise_a = float(np.std(v)) / self.gain
        self.zeros.append({"zero_v": round(zero, 5), "zero_mean_v": round(zero_mean, 5),
                           "mean_minus_median_v": round(zero_mean - zero, 5), "ref": ref, "max_a": round(limit, 3), "need_a": need_a,
                           "noise_a": round(self.noise_a, 5), "note": note})
        print(f"  INA240 zero {zero * 1e3:.1f} mV (REF {ref}), range up to {limit:.2f} A")
        return zero

    @property
    def cal(self) -> dict:
        if self.zero_v is None:
            raise MotorError("INA240 zero not taken: the motor must be in HiZ first")
        return {"zero_v": self.zero_v, "gain_a_per_v": 1.0 / self.gain}

    def current(self, seconds: float = 1.0, other: int | None = None) -> dict:
        """Median current (the mean and the difference are kept) and ripple. With `other`, that
        channel is recorded at the same time and its mean, with the spikes taken out, is returned
        as `other_v` (1 MS/s, far faster than the 23 kHz PWM; a PWM voltage has no median)."""
        if other is None:
            out, second = self.volts(seconds), None
        else:
            out, second = self.volts_with(other, seconds)
        s = scope.level_stats(torquecalc.amps(out, self.cal))
        m = {"current_a": round(s["median"], 4), "current_mean_a": round(s["mean"], 4),
             "mean_minus_median_a": round(s["mean_minus_median"], 5), "ripple_a": round(s["p99"] - s["p1"], 4)}
        if second is not None:
            pm = scope.pwm_mean(second, 1e6)
            m["other_v"] = round(pm["mean_v"], 5)
            m["other_raw_mean_v"] = round(pm["raw_mean_v"], 5)
            m["other_spike_effect_v"] = round(pm["spike_effect_v"], 5)
        return m

    @property
    def method(self) -> str:
        return f"INA240 ({self.source} gain {self.gain:.3f} V/A, auto zero)"

    def record(self) -> dict:
        """For summary.json: where the gain comes from, and the cal / check files."""
        def read(p):
            return json.loads(p.read_text()) if p.exists() else None
        return {"gain_source": self.source, "gain_v_per_a": self.gain, "nominal_gain_v_per_a": self.nominal,
                "r_shunt_ohm": self.r_shunt, "ref": self.ref, "zeros": self.zeros,
                "ina240_cal_check": read(self.cal_check_path),
                "ina240_cal": read(self.cal_path) if self.source == "calibrated" else None}


def confirm_motor(cfg, op: Operator, extra: str = "") -> None:
    m = cfg.section("motor")
    op.confirm(f"Motor {m['name']} ({m['r_phase']} ohm, rated {m['rated_current']} A) on axis "
               f"{cfg.section('torque')['axis']}, supply {cfg.supply_v:g} V? {extra}")
