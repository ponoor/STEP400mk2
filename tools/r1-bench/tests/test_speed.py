import csv
import json

import numpy as np
import pytest

from r1bench import config, runlog, speedcalc, summaries
from r1bench.current import GuardedLink, MotorLimit

PKP246 = MotorLimit(vs=24.0, r_phase=1.4, rated_a=2.3, r_shunt=0.1)
LINE = {"a_per_kval": 0.0505, "offset_a": -0.156}


def wave(amps, hz, rate, seconds, ripple=0.05, clamp=True, seed=1):
    """A sine with a triangular PWM ripple and noise; REF = GND cannot read below 0."""
    t = np.arange(int(seconds * rate)) / rate
    tri = 2 * np.abs(2 * ((t * 23400.0) % 1.0) - 1) - 1
    v = amps * np.sin(2 * np.pi * hz * t + 0.7) + ripple * tri + np.random.default_rng(seed).normal(0, 0.003, t.size)
    return np.maximum(v, 0.0) if clamp else v


@pytest.mark.parametrize("speed", [50, 200, 800, 1600])
@pytest.mark.parametrize("clamp", [True, False])
def test_amplitude_of_a_rippled_sine(speed, clamp):
    seconds, rate = speedcalc.record_plan(speed)
    hz = speedcalc.electrical_hz(speed)
    m = speedcalc.amplitude(wave(1.0, hz, rate, seconds, clamp=clamp), rate)
    assert m["amplitude_a"] == pytest.approx(1.0, rel=0.02)
    assert m["half_cycles"] >= 20 and m["measured_hz"] == pytest.approx(hz, rel=0.01)


def test_amplitude_of_a_small_and_of_no_current():
    m = speedcalc.amplitude(wave(0.08, 400, 1e6, 0.2, ripple=0.01), 1e6)
    assert m["amplitude_a"] == pytest.approx(0.08, rel=0.08) and m["half_cycles"] >= 20
    m = speedcalc.amplitude(wave(0.0, 400, 1e6, 0.2, ripple=0.0), 1e6)
    assert m["amplitude_a"] < 0.02 and m["half_cycles"] == 0 and m["measured_hz"] is None


def test_record_plan_holds_20_cycles():
    for speed in (50, 100, 200, 400, 800, 1600):
        seconds, rate = speedcalc.record_plan(speed)
        assert seconds * speedcalc.electrical_hz(speed) >= 20 and rate <= 1e6 and seconds * rate <= 1e6 + 1


def test_kval_from_the_t1_line():
    k = speedcalc.kval_from_line(1.0, LINE, PKP246)
    assert k["kval"] == 22 and k["source"] == "T1 line" and not k["clamped"]
    assert k["expected_a"] == pytest.approx(0.955)
    # 1.9 A needs KVAL 40, above the limit of the formula (2.3 A): held there
    k = speedcalc.kval_from_line(1.9, LINE, PKP246)
    assert k["wanted_kval"] == 40 and k["kval"] == 36 and k["clamped"]
    assert k["expected_a"] == pytest.approx(1.662) and PKP246.check_kval([k["kval"]]) <= 2.3
    k = speedcalc.kval_from_line(1.0, None, PKP246)
    assert k["source"] == "formula" and k["kval"] == PKP246.kval_for(1.0)


def test_newest_t1_line_of_this_motor(tmp_path):
    def add(name, motor, linear):
        d = tmp_path / name
        d.mkdir()
        body = {"config": {"motor": {"name": motor}, "supply": {"voltage": 24}}}
        if linear:
            body["linear"] = linear
        (d / "summary.json").write_text(json.dumps(body))

    assert speedcalc.latest_t1_line(tmp_path, "M", 24.0) is None
    add("20260101-000000_torque_t1", "M", {"a_per_kval": 0.05, "offset_a": -0.1})
    add("20260102-000000_torque_t1", "M", {"a_per_kval": 0.06, "offset_a": -0.2})
    add("20260103-000000_torque_t1", "M", None)  # stopped before the fit
    add("20260104-000000_torque_t1", "other", {"a_per_kval": 0.07, "offset_a": 0})
    assert speedcalc.latest_t1_line(tmp_path, "M", 24.0)["a_per_kval"] == 0.06
    assert speedcalc.latest_t1_line(tmp_path, "M", 12.0) is None


def test_stall_threshold():
    assert speedcalc.stalled(0.09, 1.0) and not speedcalc.stalled(0.11, 1.0)


# --- the script with a simulated board ------------------------------------------------------

def make_cfg(tmp_path):
    (tmp_path / "r1bench.toml").write_text(
        '[supply]\nvoltage = 24\n[ina240]\nr_shunt = 0.1\ncal = "ina.json"\nscope_channel = 1\nref = "gnd"\n'
        '[torque]\naxis = 1\n[motor]\nname = "M"\nr_phase = 1.4\nrated_current = 2.3\nbemf_param = [1032, 9, 9, 9]\n')
    (tmp_path / "peak_A.json").write_text('{"el": 384}')
    return tmp_path / "r1bench.toml"


class Board:
    """Motor state from the commands; the current falls with the speed."""

    def __init__(self):
        self.sent, self.hiz, self.speed, self.kval, self.tval, self.el, self.max = [], 1, 0.0, 16, 6, 0, 100.0

    def send(self, address, *args):
        self.sent.append((address, *args))
        if address == "/hardHiZ":
            self.hiz, self.speed = 1, 0.0
        elif address == "/hardStop":
            self.hiz = 0
        elif address == "/run":
            self.hiz, self.speed = 0, args[1]
        elif address == "/move":
            self.hiz = 0
        elif address == "/setKval":
            self.kval = args[1]
        elif address == "/setTval":
            self.tval = args[1]
        elif address == "/setSpeedProfile":
            self.max = args[3]

    def request(self, address, *args, reply=None):
        values = {"/getVersion": ("fw",), "/getKval": (1, *[self.kval] * 4), "/getTval": (1, *[self.tval] * 4),
                  "/getElPos": (1, 3, 0), "/getBusy": (1, 0), "/getHiZ": (1, self.hiz), "/getSpeed": (1, self.speed),
                  "/getSpeedProfile": (1, 200.0, 200.0, self.max), "/getFullstepSpeed": (1, 15625.0),
                  "/getConfigRegister": (1, 0)}[address]
        return type("E", (), {"args": values})

    def set_dest_ip(self):
        pass

    def entries(self, *a):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def run_speed(monkeypatch, tmp_path, amps_at, argv, answers=("y",)):
    import speed
    import torque

    board = Board()

    class Scope:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *exc): return False

        def record(self, seconds, analog_channels, analog_rate):
            if board.hiz:
                v = np.zeros(int(seconds * analog_rate))
            elif not board.speed:
                v = np.full(int(seconds * analog_rate), 2.0 * 1.0)
            else:
                v = 2.0 * wave(amps_at(board.speed), board.speed / 4, analog_rate, seconds, ripple=0.01)

            class Cap:
                ok = True
                analog = {1: v}

            Cap.analog_rate = analog_rate
            return Cap()

    class Diag:
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def status(self): return "Firmware name : STEP400_R1_UNIVERSAL"
        def configuration(self): return ""

    replies = list(answers)

    class Op:
        tty = True
        def __init__(self, out): self.answers = []
        def confirm(self, text): pass
        def ask(self, text): return replies.pop(0)

    monkeypatch.setattr(speed, "AD2", Scope)
    monkeypatch.setattr(speed, "Operator", Op)
    monkeypatch.setattr(speed.bench, "open_link", lambda cfg: board)
    monkeypatch.setattr(speed.bench, "serial_diag", lambda cfg: Diag())
    monkeypatch.setattr(speed.speedcalc, "plot_wave", lambda *a, **k: None)
    monkeypatch.setattr(speed.time, "sleep", lambda s: None)
    monkeypatch.setattr(torque.time, "sleep", lambda s: None)
    code = speed.main(["--config", str(make_cfg(tmp_path)), *argv])
    rows = []
    if (tmp_path / "results" / "log_speed.csv").exists():
        with open(tmp_path / "results" / "log_speed.csv", newline="") as f:
            rows = list(csv.DictReader(f))
    return code, board, rows


def test_sweeps_of_all_conditions(monkeypatch, tmp_path):
    code, board, rows = run_speed(monkeypatch, tmp_path, lambda s: 1.0 if s < 400 else 0.5,
                                  ["--currents", "1.0", "--speeds", "100,800"], answers=("y", "800", "n"))
    assert code == 0 and [r["condition"] for r in rows] == ["bemf"] * 3 + ["nobemf"] * 3 + ["current"] * 3
    assert [r["kept_turning"] for r in rows] == ["y"] * 3 + ["800"] * 3 + ["n"] * 3
    assert float(rows[2]["ratio"]) == pytest.approx(0.5, abs=0.02)
    assert float(rows[2]["elec_hz_meas"]) == pytest.approx(200, rel=0.01)
    bemf = [m[3:] for m in board.sent if m[0] == "/setBemfParam"]
    assert (0, 0, 0) in bemf and bemf[-1] == (9, 9, 9)  # restored at the end
    assert board.hiz == 1
    assert (tmp_path / "results").glob("*_speed/speed_all.png")
    text = summaries.speed_markdown(runlog.read_rows(tmp_path / "results" / "log_speed.csv"))
    assert "| nobemf | 1 | 1.000 | 1.00 | 0.50 | 800 |" in text


def test_faster_speeds_are_skipped_below_10_percent(monkeypatch, tmp_path):
    code, board, rows = run_speed(monkeypatch, tmp_path, lambda s: 1.0 if s < 200 else 0.05,
                                  ["--conditions", "bemf", "--currents", "1.0", "--speeds", "100,200,400"])
    assert code == 0 and [float(r["speed"]) for r in rows] == [0, 100, 200]
    assert ("/run", 1, 400.0) not in board.sent and board.hiz == 1


def test_an_error_stops_the_motor_and_keeps_the_points(monkeypatch, tmp_path):
    code, board, rows = run_speed(monkeypatch, tmp_path, lambda s: 2.4,
                                  ["--conditions", "bemf", "--currents", "1.0", "--speeds", "100,200"])
    assert code == 1 and board.hiz == 1 and len(rows) == 2 and rows[0]["kept_turning"] == ""
    assert ("/run", 1, 200.0) not in board.sent


def test_the_new_queries_pass_the_guard(tmp_path):
    guard = GuardedLink(Board(), PKP246, log=lambda s: None)
    for address in ("/getSpeed", "/getSpeedProfile", "/getFullstepSpeed"):
        guard.request(address, 1, reply="")
