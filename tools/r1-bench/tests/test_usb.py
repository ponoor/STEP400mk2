import json
from pathlib import Path

import numpy as np
import pytest

from r1bench import conditions, faultinfo, heartbeat, scope

DATA = Path(__file__).parent / "data"


class Entry:
    def __init__(self, t, address, args=()):
        self.t_ns, self.address, self.args = int(t * 1e9), address, args


def replies(name):
    d = json.loads((DATA / name).read_text())
    rx = [Entry(t, "/version") for s in d["replies"] for t in np.arange(s["from"], s["to"], 0.1)]
    rx += [Entry(b["t"], "/booted", (0, b["resetCause"])) for b in d["booted"]]
    return heartbeat.host_gaps(sorted(rx, key=lambda e: e.t_ns), 0, 7.0)


def test_heartbeat_judgement():
    assert heartbeat.judge(replies("replies_hardfault.json"), None) == heartbeat.HARDFAULT
    assert heartbeat.judge(replies("replies_none.json"), None) == heartbeat.NONE


@pytest.mark.parametrize("cause, gap, expected", [(4, 8.0, "hardfault"), (6, 3.5, "hardfault"), (6, 1.0, "hardfault"), (2, 3.5, "bod"), (3, 3.5, "external"),
                                                  (4, 1.0, "other_reset"), (None, 3.5, "other_reset")])
def test_reset_causes(cause, gap, expected):
    g = {"gap_s": gap, "resetCause": cause, "booted_after_last_reply_s": gap - 0.2, "open": False}
    assert heartbeat.judge([g], None) == expected


def test_no_booted():
    g = {"gap_s": 9.0, "resetCause": None, "booted_after_last_reply_s": None, "open": True}
    assert heartbeat.judge([g], None) == heartbeat.STOPPED


def test_record_judgement():
    fault = heartbeat.parse_fault_record((DATA / "fault_record.txt").read_text())
    assert fault["boot"] == 3 and fault["flags"] == 1 and fault["hardfault"]["pc"] == "0x00002A10"
    assert fault["registers"]["r2"] == "0x200003A6"
    assert heartbeat.judge(None, fault, boot_before=2, reset_cause=6) == heartbeat.HARDFAULT
    quiet = {"boot": 2, "flags": 0}
    assert heartbeat.judge(None, quiet, boot_before=2, reset_cause=6) == heartbeat.NONE
    assert heartbeat.judge(None, {"boot": 1, "flags": 0}, boot_before=2, reset_cause=2) == heartbeat.BOD
    with pytest.raises(ValueError):
        heartbeat.judge(None, None, boot_before=2)


def test_flip_candidates():
    image = (0x200003A4).to_bytes(4, "little") + (0x12345678).to_bytes(4, "little")
    out = faultinfo.flip_candidates({"r2": "0x200003A6", "r0": "0x00000001"}, image)
    assert out == ["r2 0x200003A6 = 0x200003A4 + bit 1"]


def test_conditions_and_resume():
    _, conds = conditions.load(DATA.parent.parent / "conditions.example.toml")
    byid = {c["id"]: c for c in conds}
    assert list(byid) == ["U0", "U0h", "V0", "M0", "E1", "E2", "V1", "V3", "W1", "X4"]
    assert byid["E1"]["judge"] == "record" and byid["E1"]["record"]["cable"] == "UTP"
    u0 = byid["U0"]
    assert conditions.remaining(u0, []) == 5
    assert conditions.remaining(u0, ["none"] * 3) == 2
    assert conditions.remaining(u0, ["none"] * 5) == 5
    assert conditions.remaining(u0, ["none"] * 7) == 3
    assert conditions.remaining(u0, ["none"] * 4 + ["hardfault"]) == 0
    assert conditions.remaining(u0, ["none"] * 10) == 0
    assert conditions.remaining(byid["V0"], []) == 1
    rows = [{"condition": "U0", "result": "none", "points": ""},
            {"condition": "U0", "result": "hardfault", "points": "A+D"},
            {"condition": "U0", "result": "", "points": ""}]
    assert conditions.results_of(rows, "U0") == ["none"]


def test_waveform_numbers():
    v = np.full(1000, 3.3)
    v[500:512] = 2.5
    e = scope.excursions(v, 1e6, 3.0, 3.6, baseline_s=1e-4)
    assert e["min_v"] == 2.5 and e["outside_us"] == 12 and e["first_outside_s"] == pytest.approx(5e-4)
    loop = np.arange(0, 1.0, 50e-6)
    assert scope.mcu_stop(loop, 4.0) == pytest.approx(loop[-1])
    marker = np.append(loop, loop[-1] + 0.1)  # the handler's edge before the reset
    assert scope.mcu_stop(marker, 4.0) == pytest.approx(loop[-1])
    assert scope.mcu_stop(loop, 1.0) is None
    pwm = np.tile(np.r_[np.full(10, 24.0), np.zeros(90)], 20)
    s = scope.pwm_stats(pwm, 10e6, 12.0)
    assert s["duty"] == pytest.approx(0.1) and s["frequency_hz"] == pytest.approx(1e5)


def test_downtime_of_an_open_gap_is_the_time_to_booted():
    g = {"gap_s": 6.4, "booted_after_last_reply_s": 3.4, "open": True}
    assert heartbeat.downtime(g) == 3.4
    assert heartbeat.downtime({**g, "open": False}) == 6.4
    assert heartbeat.downtime({**g, "booted_after_last_reply_s": None}) is None
    assert heartbeat.downtime(None) is None


def test_digital_envelope_shows_a_fast_signal_as_a_band():
    edges = np.arange(1, 100000) * 1e-5  # toggles for 1 s, then stays high
    _, lo, hi = scope.digital_envelope(edges, 0, 2.0, points=100)
    assert (lo[:49] == 0).all() and (hi[:49] == 1).all()
    assert (lo[51:] == 1).all() and (hi[51:] == 1).all()


# --- USB tests: no motor, no brake; all axes stay in HiZ -------------------------------------

from r1bench import usbrun  # noqa: E402
from r1bench.current import GuardedLink, MotorLimit  # noqa: E402
from r1bench.operator import OperatorAbort  # noqa: E402


class HizLink:
    def __init__(self, states=(1, 1, 1, 1)):
        self.sent, self.states = [], states

    def send(self, *m):
        self.sent.append(m)

    def request(self, address, motor, reply, predicate=None):
        assert address == "/getHiZ" and reply == "/HiZ"
        return type("E", (), {"args": (motor, self.states[motor - 1])})


def hiz_guard(states=(1, 1, 1, 1)):
    link = HizLink(states)
    return link, GuardedLink(link, MotorLimit(vs=24, r_phase=1.4, rated_a=2.3), log=lambda s: None)


def test_usb_setup_only_confirms_hiz():
    link, g = hiz_guard()
    out = {}
    usbrun.check_hiz(g, out, "hiz_start")
    assert link.sent == [("/hardHiZ", 255)] and out["hiz_start"] == {1: 1, 2: 1, 3: 1, 4: 1}
    assert not hasattr(usbrun, "setup_messages")


def test_usb_stops_if_an_axis_is_not_in_hiz():
    link, g = hiz_guard((1, 1, 0, 1))
    out = {}
    with pytest.raises(OperatorAbort):
        usbrun.check_hiz(g, out, "hiz_start")
    assert out["hiz_start"][3] == 0
    assert all(m[0] in ("/hardHiZ",) for m in link.sent)  # nothing else was sent


def test_conditions_have_no_brake_or_motor_instructions():
    text = (DATA.parent.parent / "conditions.example.toml").read_text()
    for word in ("Brake", "ブレーキ", "錘", "RWS", "X3"):
        assert word not in text.replace("ブレーキの設定は送らない", "")
