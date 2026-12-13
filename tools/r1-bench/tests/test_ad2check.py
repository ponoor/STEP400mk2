import json

import pytest

from r1bench import ad2check, config, runlog


def points(ratio_2v5=1.0, ratio_25v=1.0, offset=0.001):
    def reading(v, ratio):
        return {"median_v": v * ratio + offset, "mean_v": v * ratio + offset}
    out = []
    for tester in (1.5, 0.1, 0.0):
        r = {}
        for ch in (1, 2):
            r[(ch, 5.0)] = reading(tester, ratio_2v5 if ch == 2 else 1.0)
            r[(ch, 50.0)] = reading(tester, ratio_25v)
        out.append({"tester_v": tester, "readings": r})
    return out


COMMON_OK = {"median_v": 0.0005, "mean_v": 0.0006, "max_v": 0.004}
COMMON_BAD = {"median_v": 0.0396, "mean_v": 0.04, "max_v": 0.2}


def test_gain_ratio_removes_the_offset():
    rows = ad2check.gain_rows(points())
    ratios = [r["ratio_offset_removed"] for r in rows if "ratio_offset_removed" in r]
    assert ratios and all(x == pytest.approx(1.0) for x in ratios)
    raw = [r["ratio_median"] for r in rows if r["tester_v"] == 0.1 and r["channel"] == 1 and r["range"] == "+-2.5 V"]
    assert raw[0] == pytest.approx(1.01)  # 1 mV offset on 0.1 V: raw is 1 % high, judged without it
    assert not ad2check.gain_bad(rows)


def test_gain_error_beyond_1_percent_is_b():
    rows = ad2check.gain_rows(points(ratio_2v5=1.03))
    v = ad2check.judge(2, rows, COMMON_BAD)  # even with a common-mode offset the gain comes first
    assert v["verdict"] == "b" and v["gain_deviation"] == pytest.approx(0.03)
    assert ad2check.judge(1, rows, COMMON_OK)["verdict"] == "unresolved"
    assert any("ch 2" in w and "+-2.5 V" in w and "gain" in w for w in ad2check.warnings(rows, {2: COMMON_OK}))


def test_good_gain_and_10_mv_common_mode_is_a():
    rows = ad2check.gain_rows(points())
    assert ad2check.judge(2, rows, COMMON_BAD)["verdict"] == "a"
    assert ad2check.judge(2, rows, {"median_v": 0.0100, "mean_v": 0, "max_v": 0})["verdict"] == "a"
    assert ad2check.judge(2, rows, {"median_v": 0.0099, "mean_v": 0, "max_v": 0})["verdict"] == "unresolved"


def test_neither_is_unresolved_with_both_numbers():
    rows = ad2check.gain_rows(points())
    v = ad2check.judge(2, rows, COMMON_OK)
    assert v["verdict"] == "unresolved" and v["gain_deviation"] is None and v["common_median_v"] == 0.0005
    assert "unresolved" in v["text"]


def test_offset_beyond_5_mv_is_a_caution_and_goes_to_later_summaries(tmp_path):
    rows = ad2check.gain_rows(points())
    warns = ad2check.warnings(rows, {1: COMMON_OK, 2: {"median_v": 0.0061, "mean_v": 0, "max_v": 0}})
    assert warns == ["AD2 ch 2 +-2.5 V: +6.1 mV offset with both inputs on one point at about 1 A (common mode)"]
    (tmp_path / "r1bench.toml").write_text("[supply]\nvoltage = 24\n")
    cfg = config.load(tmp_path / "r1bench.toml")
    assert "ad2_warnings" not in runlog.Run(cfg, "x").summary
    runlog.ad2_check_path(cfg).write_text(json.dumps({"date": "d", "warnings": warns}))
    assert "ch 2" in runlog.Run(cfg, "y").summary["ad2_warnings"][0]


def test_the_script_runs_end_to_end(monkeypatch, tmp_path):
    import ad2_check
    import numpy as np

    class Cap:
        ok = True

        def __init__(self, channels, level):
            self.analog = {c: np.full(100, level) for c in channels}

    state = {"level": 0.0}

    class FakeAD2:
        def __init__(self, ranges): pass
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def record(self, seconds, analog_channels, analog_rate): return Cap(analog_channels, state["level"])

    monkeypatch.setattr(ad2_check, "AD2", FakeAD2)
    answers = iter(["1.5", "0.1"])

    class Op:
        answers = []
        def __init__(self, out): pass
        def confirm(self, text):
            state["level"] = 1.5 if "'battery'" in text else 0.1 if "'divided'" in text else 0.0 if "'zero'" in text or "STEP 2" in text else state["level"]
            if "STEP 2" in text:
                state["level"] = 0.0396
        def number(self, text, optional=False): return float(next(answers))

    monkeypatch.setattr(ad2_check, "Operator", Op)
    (tmp_path / "r1bench.toml").write_text("[supply]\nvoltage = 24\n")
    assert ad2_check.main(["--config", str(tmp_path / "r1bench.toml")]) == 0
    saved = json.loads((tmp_path / "ad2_check.json").read_text())
    assert {v["channel"]: v["verdict"] for v in saved["verdicts"]} == {1: "a", 2: "a"}
    assert len(saved["warnings"]) == 2
