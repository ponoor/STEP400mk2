import pytest

from r1bench import config, runlog, scope, summaries, torquecalc


def test_ina240_fit():
    points = [(a, 0.012 + 2.02 * a) for a in (0.0, 0.5, 1.0, 1.5, 2.0)]
    fit = torquecalc.fit_ina240(points)
    assert fit["zero_v"] == pytest.approx(0.012) and fit["v_per_a"] == pytest.approx(2.02)
    assert fit["gain_error"] == pytest.approx(0.01)
    assert torquecalc.amps(0.012 + 2.02, fit) == pytest.approx(1.0)
    with pytest.raises(torquecalc.CalibrationError):
        torquecalc.fit_ina240([(1.0, 2.0), (1.0, 2.0)])


def test_positions_and_points():
    assert torquecalc.el_delta(10, 500) == 22
    assert torquecalc.el_delta(500, 10) == -22
    k = torquecalc.kval_points(8, 36)
    assert k[0] == 8 and k[-1] == 36 and 10 <= len(k) <= 12
    d = torquecalc.linear_deviation([(k, 0.05 * k - (0.1 if k < 12 else 0)) for k in (8, 16, 24, 32)])
    assert d["deviation_a"][8] == pytest.approx(-0.1) and d["deviation_a"][32] == pytest.approx(0)


def test_summary_tables(tmp_path):
    usb = tmp_path / "log_usb.csv"
    for cond, result in [("E1", "hardfault"), ("E2", "none"), ("V1", "none")]:
        runlog.append_row(usb, runlog.USB_COLUMNS, {"run_id": "x", "condition": cond, "result": result,
                                                    "gap_s": 3.5 if result != "none" else None})
    text = summaries.usb_markdown(runlog.read_rows(usb))
    assert "| E1 |  | 1 / 1 | hardfault 1 | 3.50 |" in text and "H2" in text
    torque = tmp_path / "log_torque.csv"
    runlog.append_row(torque, runlog.TORQUE_COLUMNS, {"test": "t3", "mode": "voltage", "torque_max_nm": 0.2})
    for kval, amps in ((8, 0.22), (36, 1.66)):
        runlog.append_row(torque, runlog.TORQUE_COLUMNS, {"run_id": "r", "test": "t1", "kval": kval, "delay_s": 0.5,
                                                          "current_a": amps, "expected_a": kval / 16})
    text = summaries.torque_markdown(runlog.read_rows(torque))
    assert "## T1" in text and "torque" not in text  # an old t3 row is left out
    assert "| r |  | 0.05143 | -0.191 | 44% (KVAL 8) | 74% (KVAL 36) |" in text
    with pytest.raises(ValueError):
        runlog.append_row(torque, runlog.TORQUE_COLUMNS, {"nope": 1})


def test_cal_with_the_shunt_as_reference(monkeypatch, tmp_path, capsys):
    """--reference shunt: currents come from the ch2 voltage over the shunt, minus its 0 A value."""
    import types

    import numpy as np

    import torque

    state = {"amps": 0.0, "gain": 2.02}

    class Cap:
        ok = True

        @property
        def analog(self):
            n = 1000
            return {1: np.full(n, 0.012 + state["gain"] * state["amps"]), 2: np.full(n, 0.004 + 0.1 * state["amps"])}

    class FakeAD2:
        def __init__(self, ranges): self.ranges = ranges
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def record(self, seconds, **kwargs): return Cap()

    class Op:
        def confirm(self, text): pass
        def ask(self, text):
            state["amps"] = float(text.split("about ")[1].split(" A")[0]) if "about" in text else 0.0
            return ""

    monkeypatch.setattr(torque, "AD2", FakeAD2)
    (tmp_path / "r1bench.toml").write_text(
        '[supply]\nvoltage = 24\n[ina240]\nr_shunt = 0.1\nnominal_v_per_a = 2.0\nscope_channel = 1\ncal = "ina.json"\n')
    cfg = config.load(tmp_path / "r1bench.toml")
    run = types.SimpleNamespace(summary={"date": "x"})
    torque.cmd_cal(cfg, types.SimpleNamespace(points="0,1,2", reference="shunt", psu_amps="0,1.0,2.01"), run, Op())
    fit = run.summary["fit"]
    assert fit["v_per_a"] == pytest.approx(2.02, rel=1e-3) and fit["zero_v"] == pytest.approx(0.012, abs=1e-4)
    assert "shunt" in run.summary["reference"]
    assert (tmp_path / "ina_check.json").exists()
    with pytest.raises(torque.MotorError):
        torque.cmd_cal(cfg, types.SimpleNamespace(points="1,2", reference="shunt", psu_amps=""), run, Op())
    assert run.summary["decision"] == "nominal" and not (tmp_path / "ina.json").exists()
    table = run.summary["table"]
    assert table[2]["i_psu_a"] == 2.01 and table[2]["diff_psu_pct"] == pytest.approx(0.5, abs=0.1)
    assert table[1]["diff_ina240_pct"] == pytest.approx(1.0, abs=0.1)
    out = capsys.readouterr().out
    assert "supply display" in out and "nominal gain is used" in out
    state["gain"] = 2.2  # the INA240 reads 10 % high: the shunt gain is saved and becomes the default
    torque.cmd_cal(cfg, types.SimpleNamespace(points="0,1", reference="shunt", psu_amps="0,1.0"), run, Op())
    saved = json.loads((tmp_path / "ina.json").read_text())
    assert saved["use_by_default"] is False and saved["fit"]["v_per_a"] == pytest.approx(2.2, rel=1e-3)
    assert run.summary["decision"] == "calibrated" and len(saved["points"]) == 2
    ina = Ina240(cfg, FakeAD2(0.0))  # a cal result is a record: the nominal gain stays the default
    assert ina.source == "nominal" and ina.gain == pytest.approx(2.0)
    assert Ina240(cfg, FakeAD2(0.0), use_cal=True).source == "calibrated"
    state["gain"] = 2.0
    torque.cmd_cal(cfg, types.SimpleNamespace(points="0,1", reference="shunt", psu_amps="0,1.0"), run, Op())
    assert Ina240(cfg, FakeAD2(0.0)).source == "nominal"
    assert json.loads((tmp_path / "ina.json").read_text())["use_by_default"] is False


# --- INA240 without the multimeter: nominal gain and the automatic zero ----------------------

import json  # noqa: E402

import numpy as np  # noqa: E402

from r1bench.motorctl import Ina240, MotorError  # noqa: E402


class FakeAD2:
    def __init__(self, zero_v):
        self.zero_v = zero_v

    def record(self, seconds, analog_channels, analog_rate):
        zero = self.zero_v

        class Cap:
            ok = True
            analog = {analog_channels[0]: np.full(100, zero)}

        return Cap()


def ina_cfg(tmp_path, r_shunt=0.1, extra=""):
    (tmp_path / "r1bench.toml").write_text(
        f'[supply]\nvoltage = 24\n[ina240]\nr_shunt = {r_shunt}\ncal = "ina.json"\nscope_channel = 1\n{extra}')
    return config.load(tmp_path / "r1bench.toml")


def test_gain_follows_the_shunt_and_zero_classes():
    assert torquecalc.nominal_gain(0.1) == pytest.approx(2.0)
    assert torquecalc.nominal_gain(0.05) == pytest.approx(1.0)
    assert torquecalc.uses_nominal_gain(0.1) and not torquecalc.uses_nominal_gain(0.05)
    assert torquecalc.classify_zero(0.012) == "gnd" and torquecalc.classify_zero(-0.04) == "gnd"
    assert torquecalc.classify_zero(2.52) == "mid"
    for bad in (0.08, 1.0, 3.2, 3.0):
        with pytest.raises(torquecalc.CalibrationError):
            torquecalc.classify_zero(bad)


@pytest.mark.parametrize("zero", [0.08, -0.06, 1.2, 3.0, 4.9])
def test_zero_away_from_0_and_2_5_v_stops(tmp_path, zero):
    ina = Ina240(ina_cfg(tmp_path), FakeAD2(zero))
    with pytest.raises(MotorError):
        ina.take_zero(0.5)
    with pytest.raises(MotorError):  # no zero, no reading
        ina.current()


def test_gnd_reference_reads_up_to_the_rating(tmp_path):
    ina = Ina240(ina_cfg(tmp_path), FakeAD2(0.01))
    ina.take_zero(2.3)
    assert ina.ref == "gnd" and ina.source == "nominal" and ina.gain == pytest.approx(2.0)
    assert ina.cal["zero_v"] == pytest.approx(0.01)
    with pytest.raises(MotorError):
        ina.take_zero(2.6)  # 5.2 V would be needed


def test_midpoint_reference_stops_above_1_2_a(tmp_path):
    ina = Ina240(ina_cfg(tmp_path), FakeAD2(2.5))
    ina.take_zero(1.2)
    assert ina.ref == "mid"
    with pytest.raises(MotorError, match="out of range"):
        ina.take_zero(1.3)
    with pytest.raises(MotorError):
        ina.take_zero(1.9)


def test_the_gain_source_is_recorded(tmp_path):
    cfg = ina_cfg(tmp_path)
    cal = {"fit": {"v_per_a": 2.045}, "reference": "multimeter"}
    (tmp_path / "ina_check.json").write_text(json.dumps(cal))
    ina = Ina240(cfg, FakeAD2(0.0))
    ina.take_zero(1.0)
    rec = ina.record()
    assert rec["gain_source"] == "nominal" and rec["gain_v_per_a"] == 2.0 and rec["ina240_cal_check"] == cal
    assert rec["ina240_cal"] is None and "nominal gain" in ina.method
    (tmp_path / "ina.json").write_text(json.dumps(cal))
    ina = Ina240(cfg, FakeAD2(0.0), use_cal=True)
    assert ina.source == "calibrated" and ina.gain == pytest.approx(2.045)
    assert ina.record()["ina240_cal"] == cal


def test_half_the_shunt_needs_a_calibration(tmp_path):
    cfg = ina_cfg(tmp_path, r_shunt=0.05)
    with pytest.raises(MotorError, match="needs 'torque.py cal'"):
        Ina240(cfg, FakeAD2(0.0))
    (tmp_path / "ina.json").write_text(json.dumps({"fit": {"v_per_a": 1.03}}))
    ina = Ina240(cfg, FakeAD2(0.0))
    assert ina.source == "calibrated" and ina.gain == pytest.approx(1.03)
    Ina240(cfg, FakeAD2(0.0), gain_free=True)  # torque.py cal itself


def test_ina240_ref_in_the_config_must_agree(tmp_path):
    cfg = ina_cfg(tmp_path, extra='ref = "gnd"\n')
    Ina240(cfg, FakeAD2(0.01)).take_zero(1.0)
    with pytest.raises(MotorError, match="REF"):
        Ina240(cfg, FakeAD2(2.5)).take_zero(1.0)


def test_current_with_a_second_channel(tmp_path):
    class Two:
        def record(self, seconds, analog_channels, analog_rate):
            assert analog_channels == (1, 2) and analog_rate >= 1e6 and seconds >= 0.2

            class Cap:
                ok = True
                analog = {1: np.full(100, 0.01 + 2.0 * 1.5), 2: np.full(100, 0.1 * 1.5 * 9.3 / 0.1 * 0.1)}

            return Cap()

    ina = Ina240(ina_cfg(tmp_path), Two())
    ina.zero_v = 0.01
    m = ina.current(0.2, other=2)
    assert m["current_a"] == pytest.approx(1.5, abs=1e-3) and m["other_v"] == pytest.approx(1.395, abs=1e-3)


def test_terminal_resistance():
    assert torquecalc.resistance(2.8, 2.0) == 1.4 and torquecalc.resistance(0.1, 0.02) is None
    d = torquecalc.resistance_deviation([(8, 1.5), (16, 1.4), (32, 1.4), (40, None)], 1.4)
    assert d["per_kval"][8]["from_mean_pct"] > 0 and 40 not in d["per_kval"]
    line = torquecalc.terminal_line([(0.5, 0.75), (1.0, 1.45), (2.0, 2.85)])
    assert line["r_slope_ohm"] == pytest.approx(1.4, abs=0.02) and len(line["residual_v"]) == 3


def _spiky(level, n=1_000_000, rate=1e6, height=0.2, width_us=3, period_us=20, noise=0.002, seed=1):
    """A DC level with positive-only spikes (0.2 V, 3 us, every 20 us) and a little noise."""
    v = level + np.random.default_rng(seed).normal(0, noise, n)
    step, w = int(period_us * rate / 1e6), int(width_us * rate / 1e6)
    for k in range(0, n, step):
        v[k:k + w] += height
    return v


def test_median_ignores_positive_spikes():
    for level in (0.0, 0.104, 2.0):
        v = _spiky(level)
        s = scope.level_stats(v)
        assert abs(s["median"] - level) <= 0.01 * max(level, 0.1)  # within 1 % (0.1 V floor for 0 V)
        assert s["mean"] - level > 0.02  # the mean is pulled up
        assert s["mean_minus_median"] == pytest.approx(s["mean"] - s["median"])


def test_ina240_zero_and_current_use_the_median(tmp_path):
    spiky = _spiky(1.0 + 0.01, n=100_000, rate=1e5, height=0.3, width_us=10, period_us=40)

    class Rec:
        def record(self, seconds, analog_channels, analog_rate):
            class Cap:
                ok = True
                analog = {1: spiky, 2: spiky}
            return Cap()

    ina = Ina240(ina_cfg(tmp_path), Rec())
    ina.zero_v = 0.01
    assert ina.current(0.2)["current_a"] == pytest.approx(0.5, rel=0.01)
    assert ina.current(0.2)["mean_minus_median_a"] > 0.01


def test_despike_keeps_pwm_and_removes_spikes():
    rate = 1e6
    pwm = np.tile(np.r_[np.full(12, 24.0), np.zeros(31)], 2000)  # 43 us period, duty 0.28
    truth = pwm.mean()
    spiky = pwm.copy()
    spiky[5::20] += 0.2
    spiky[6::20] += 0.2
    clean = scope.despike(spiky, rate)
    assert abs(clean.mean() - truth) < 0.01 * truth
    assert abs(spiky.mean() - truth) > abs(clean.mean() - truth)
    narrow = np.tile(np.r_[np.full(2, 24.0), np.zeros(41)], 2000)  # a 2 us real pulse is kept
    assert scope.despike(narrow, rate).mean() == pytest.approx(narrow.mean(), rel=1e-3)
    assert scope.pwm_mean(spiky, rate)["spike_effect_v"] > 0


# --- which of the three currents is off -----------------------------------------------------

def test_odd_one_out_names_the_reading_that_disagrees():
    odd = torquecalc.odd_one_out(1.012, 1.198, 1.00)  # 2026-12-12: INA240 and supply agree, AD2 ch 2 is 17 % up
    assert odd["odd"] == "shunt" and odd["off_pct"] == pytest.approx(19.1, abs=0.2)
    assert torquecalc.odd_one_out(1.198, 1.03, 1.02)["odd"] == "ina240"
    assert torquecalc.odd_one_out(1.01, 1.03, 1.30)["odd"] == "psu"
    assert torquecalc.odd_one_out(1.0, 1.0, 1.01) is None  # all three agree
    assert torquecalc.odd_one_out(1.0, 1.0, None) is None  # no supply display


def test_cal_names_the_ch2_reading_that_is_off(monkeypatch, tmp_path, capsys):
    import types

    import torque

    class Cap:
        ok = True

        def __init__(self, amps):
            self.analog = {1: np.full(100, 0.01 + 2.0 * amps), 2: np.full(100, 0.002 + 0.1 * amps * 1.17)}

    state = {"amps": 0.0}

    class FakeScope:
        def __init__(self, ranges): pass
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def record(self, seconds, **kwargs): return Cap(state["amps"])

    class Op:
        def confirm(self, text): pass
        def ask(self, text):
            state["amps"] = 1.0 if "about 1" in text else 0.0
            return ""

    monkeypatch.setattr(torque, "AD2", FakeScope)
    cfg = ina_cfg(tmp_path)
    run = types.SimpleNamespace(summary={"date": "x"})
    torque.cmd_cal(cfg, types.SimpleNamespace(points="0,1.0", reference="shunt", psu_amps="0,1.0"), run, Op())
    assert [o["odd"] for o in run.summary["odd_one_out"]] == ["shunt"]
    assert "the shunt voltage (AD2 ch 2) is off" in capsys.readouterr().out
    assert json.loads((tmp_path / "ina.json").read_text())["use_by_default"] is False


# --- find-peak -----------------------------------------------------------------------------

def _cycle(current_of_el):
    return [(el, current_of_el(el)) for el in range(0, 512, 16)]


def test_peak_is_the_middle_of_a_flat_top_and_low_current_is_accepted():
    # 2026-12-12, KVAL 8: 44 % of the expected current, flat from 352 to 416
    values = {304: 0.0864, 320: 0.1324, 336: 0.1857, 352: 0.2188, 368: 0.2188, 384: 0.2188,
              400: 0.2188, 416: 0.2188, 432: 0.1857, 448: 0.1324, 464: 0.0864}
    found = torquecalc.find_peak(_cycle(lambda el: values.get(el, 0.0018)), 0.5, 0.0015)
    assert found["el"] == 384 and found["flat_top_el"] == [352, 416]
    assert found["ratio"] == pytest.approx(0.4376) and found["span_fraction"] == pytest.approx(11 / 32, abs=1e-3)


def test_peak_across_the_end_of_the_cycle():
    values = {448: 0.1, 464: 0.3, 480: 0.4, 496: 0.4, 0: 0.4, 16: 0.4, 32: 0.3, 48: 0.2, 64: 0.1, 80: 0.05}
    found = torquecalc.find_peak(_cycle(lambda el: values.get(el, 0.0)), 0.5, 0.001)
    assert found["flat_top_el"] == [480, 16] and found["el"] == 504


@pytest.mark.parametrize("width, level", [(12, 0.04), (5, 0.4), (25, 0.4), (32, 0.4)])
def test_peak_stops_on_what_looks_like_wiring(width, level):
    samples = _cycle(lambda el: level if el < 16 * width else 0.0)
    with pytest.raises(torquecalc.CalibrationError):
        torquecalc.find_peak(samples, 0.5, 0.001)


def test_pwm_leg_from_el():
    assert torquecalc.pwm_leg("A", 384) == "OUT2A" and torquecalc.pwm_leg("A", 128) == "OUT1A"
    assert torquecalc.pwm_leg("A", 8) is None and torquecalc.pwm_leg("B", 384) is None


# --- ch 2 wiring and the leg that does not switch ------------------------------------------

def test_wiring_of_ch2_names_the_shunt():
    with pytest.raises(torquecalc.CalibrationError, match="on the shunt"):
        torquecalc.check_terminal_wiring([(0.2207, -0.0126), (0.3696, 0.0023)], 1.4, 0.1)  # 2026-12-12 14:59
    with pytest.raises(torquecalc.CalibrationError, match="on the shunt"):
        torquecalc.check_terminal_wiring([(0.5, 0.05), (1.0, 0.1)], 1.4, 0.1)
    with pytest.raises(torquecalc.CalibrationError, match="not across the winding"):
        torquecalc.check_terminal_wiring([(0.5, 0.2), (1.0, 0.4)], 1.4, 0.1)
    with pytest.raises(torquecalc.CalibrationError, match="swapped"):
        torquecalc.check_terminal_wiring([(0.2152, -0.451), (0.3605, -0.690)], 1.4, 0.1)  # 16:17
    torquecalc.check_terminal_wiring([(0.22, 0.36), (0.37, 0.60)], 1.4, 0.1)


def test_stuck_output():
    assert torquecalc.stuck_leg(0.0, 0.026, 24) and torquecalc.stuck_leg(1.0, 23.8, 24)
    assert not torquecalc.stuck_leg(0.046, 1.08, 24) and not torquecalc.stuck_leg(0.0, 3.0, 24)


def test_t1_asks_about_ch2_after_a_shunt_check(tmp_path):
    import torque

    cfg = ina_cfg(tmp_path)

    def add(name, body):
        d = tmp_path / "results" / name
        d.mkdir(parents=True)
        (d / "summary.json").write_text(json.dumps(body))

    assert not torque.ch2_may_be_on_shunt(cfg)
    add("20260101-000000_torque_cal", {"reference": "AD2 ch2 across the INA240 IN+ / IN- pins"})
    assert torque.ch2_may_be_on_shunt(cfg)
    add("20260101-000100_torque_t1", {"error": "stopped"})
    assert torque.ch2_may_be_on_shunt(cfg)
    add("20260101-000200_torque_t1", {"wiring_ok": True})
    assert not torque.ch2_may_be_on_shunt(cfg)
