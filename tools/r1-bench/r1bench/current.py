"""Phase current limit. Every OSC message of these tools goes through GuardedLink: only
listed addresses can be sent, and nothing that raises or applies a phase current above
the motor's rating reaches the board."""

from __future__ import annotations

from dataclasses import dataclass

TVAL_STEP_A = 0.078125  # STEP400: (TVAL + 1) * 78.125 mA (NOTES_v2.2.0.md)
TVAL_MAX = 64  # firmware TVAL_LIMIT_VAL


class CurrentLimitError(Exception):
    pass


@dataclass(frozen=True)
class MotorLimit:
    vs: float  # motor supply, V
    r_phase: float  # ohm
    rated_a: float  # A per phase
    r_shunt: float = 0.0  # shunt in series with the phase (0 when not inserted)
    r_wire: float = 0.0

    def __post_init__(self):
        if not (self.vs > 0 and self.r_phase > 0 and self.rated_a > 0 and self.r_shunt >= 0 and self.r_wire >= 0):
            raise CurrentLimitError(f"invalid motor values: {self}")

    @property
    def r_total(self) -> float:
        return self.r_phase + self.r_shunt + self.r_wire

    def voltage_current(self, kval: int) -> float:
        """Expected current in the voltage mode: VS * KVAL / 256 / R."""
        return self.vs * kval / 256.0 / self.r_total

    def kval_for(self, amps: float) -> int:
        """Largest KVAL whose expected current is not above amps (and the rating)."""
        return max(0, min(255, int(min(amps, self.rated_a) * 256.0 * self.r_total / self.vs)))

    def tval_for(self, amps: float) -> int:
        """TVAL nearest to amps whose current is not above the rating."""
        tval = max(0, min(TVAL_MAX, round(amps / TVAL_STEP_A) - 1))
        while tval > 0 and tval_current(tval) > self.rated_a:
            tval -= 1
        return tval

    def check_kval(self, values) -> float:
        return self._check("KVAL", values, 255, self.voltage_current)

    def check_tval(self, values) -> float:
        return self._check("TVAL", values, TVAL_MAX, tval_current)

    def _check(self, name, values, top, amps_of) -> float:
        values = [int(v) for v in values]
        if not values or any(not 0 <= v <= top for v in values):
            raise CurrentLimitError(f"{name} {values} outside 0-{top}")
        amps = amps_of(max(values))
        if amps > self.rated_a:
            raise CurrentLimitError(f"{name} {max(values)} gives {amps:.2f} A, above the rating "
                                    f"{self.rated_a} A: not sent")
        return amps


def tval_current(tval: int) -> float:
    return (tval + 1) * TVAL_STEP_A


# Addresses without any effect on the phase current.
PASSIVE = {
    "/getVersion", "/setDestIp", "/getKval", "/getTval", "/getTval_mA", "/getElPos", "/getPosition",
    "/getConfigRegister", "/getAdcVal", "/getBusy", "/getMicrostepMode",
    "/getStatus", "/getHiZ", "/getSpeed", "/getSpeedProfile", "/getFullstepSpeed", "/setSpeedProfile", "/setBemfParam", "/setMicrostepMode",
    "/enableHizReport",
    "/enableOverCurrentReport", "/enableStallReport", "/enableUvloReport", "/reportError",
    "/setPositionReportInterval", "/hardHiZ", "/softHiZ",
}
# These energize the motor with the stored settings.
ENERGIZING = {"/move", "/run", "/activate", "/hardStop", "/setVoltageMode", "/setCurrentMode"}


class GuardedLink:
    """Wraps an OscLink. log: called with one line for every current setting."""

    def __init__(self, link, limit: MotorLimit, log=print):
        self._link, self.limit, self._log = link, limit, log

    def __getattr__(self, name):  # wait_for, entries, save_log, set_dest_ip, ...
        if name in ("send", "request"):
            raise AttributeError(name)
        return getattr(self._link, name)

    def send(self, address: str, *args):
        self.check(address, args)
        return self._link.send(address, *args)

    def request(self, address: str, *args, **kwargs):
        if address not in PASSIVE or not address.startswith("/get") and address != "/setDestIp":
            raise CurrentLimitError(f"{address} is not a query")
        return self._link.request(address, *args, **kwargs)

    def check(self, address: str, args) -> None:
        if address == "/setKval":
            amps = self.limit.check_kval(args[1:])
            self._log(f"KVAL {list(args[1:])}: expected {amps:.2f} A (limit {self.limit.rated_a} A)")
        elif address == "/setTval":
            amps = self.limit.check_tval(args[1:])
            self._log(f"TVAL {list(args[1:])}: expected {amps:.2f} A (limit {self.limit.rated_a} A)")
        elif address in ENERGIZING:
            if not (address == "/activate" and args[1] == 0):
                self._check_stored(int(args[0]))
        elif address not in PASSIVE:
            # /free, /resetDevice, /saveConfig, ... are never sent by these tools.
            raise CurrentLimitError(f"{address} is not allowed in these tools")

    def _check_stored(self, motor: int) -> None:
        """The KVAL and TVAL settings on the board (either mode may apply)."""
        if not 1 <= motor <= 4:
            raise CurrentLimitError("energizing commands take one motor (1-4)")
        kval = self._link.request("/getKval", motor, reply="/kval").args[1:]
        tval = self._link.request("/getTval", motor, reply="/tval").args[1:]
        self.limit.check_kval(kval)
        self.limit.check_tval(tval)
