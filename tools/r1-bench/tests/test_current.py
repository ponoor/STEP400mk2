import pytest

from r1bench.current import CurrentLimitError, GuardedLink, MotorLimit, tval_current

PKP246 = MotorLimit(vs=24.0, r_phase=1.4, rated_a=2.3, r_shunt=0.1)


def test_expected_current_and_kval():
    assert PKP246.voltage_current(32) == pytest.approx(24 * 32 / 256 / 1.5)
    k = PKP246.kval_for(1.9)
    assert PKP246.voltage_current(k) <= 1.9 < PKP246.voltage_current(k + 1)
    assert PKP246.voltage_current(PKP246.kval_for(10)) <= 2.3
    assert tval_current(0) == pytest.approx(0.078125)


def test_tval_never_above_rating():
    for target in (0.5, 1.0, 1.5, 1.9, 2.2, 2.3, 9.0):
        assert tval_current(PKP246.tval_for(target)) <= 2.3
    assert PKP246.tval_for(2.2) == 27


def test_over_limit_raises():
    with pytest.raises(CurrentLimitError):
        PKP246.check_kval([16, 16, 16, 37])
    with pytest.raises(CurrentLimitError):
        PKP246.check_tval([29])
    with pytest.raises(CurrentLimitError):
        PKP246.check_tval([65])


class FakeLink:
    def __init__(self, kval=16, tval=6):
        self.sent, self.kval, self.tval = [], kval, tval

    def send(self, *m):
        self.sent.append(m)

    def request(self, address, motor, reply):
        value = self.kval if address == "/getKval" else self.tval
        return type("E", (), {"args": (motor, value, value, value, value)})


def guard(**kwargs):
    link = FakeLink(**kwargs)
    return link, GuardedLink(link, PKP246, log=lambda s: None)


@pytest.mark.parametrize("message", [("/setKval", 1, 40, 40, 40, 40), ("/setTval", 1, 40, 40, 40, 40),
                                     ("/free", 1), ("/resetDevice",), ("/setHoldKval", 1, 200),
                                     ("/saveConfig",), ("/move", 255, 8)])
def test_guard_does_not_send(message):
    link, g = guard()
    with pytest.raises(CurrentLimitError):
        g.send(*message)
    assert link.sent == []


@pytest.mark.parametrize("message", [("/move", 1, 8), ("/run", 1, 5.0), ("/activate", 1, 1), ("/hardStop", 1),
                                     ("/setCurrentMode", 1), ("/setVoltageMode", 1)])
def test_guard_checks_the_stored_settings(message):
    link, g = guard(kval=100)
    with pytest.raises(CurrentLimitError):
        g.send(*message)
    assert link.sent == []
    link, g = guard()
    g.send(*message)
    assert link.sent == [message]
