from pathlib import Path

import pytest

from r1bench import serialdiag

BENCH = Path(__file__).resolve().parent.parent


def test_ad2_module_has_no_outputs():
    text = (BENCH / "r1bench" / "ad2.py").read_text()
    for name in ("dwf_analog_out", "dwf_analog_io_enable_set", "dwf_analog_io_channel_node_set",
                 "dwf_digital_out_enable_set", "dwf_digital_io_output_set"):
        assert name not in text
    # The only digital output calls disable them.
    assert "dwf_digital_out_configure(h, 0)" in text and "dwf_digital_out_configure(h, 1)" not in text
    assert "dwf_digital_io_output_enable_set(h, 0)" in text
    assert text.count("dwf_digital_io_output_enable_set") == 1


@pytest.mark.parametrize("ch", ["t", "R", "{", "F", "X", "Z", "b", "W"])
def test_serial_refuses_other_commands(ch):
    with pytest.raises(serialdiag.DiagError):
        serialdiag.SerialDiag("/dev/null").command(ch)
