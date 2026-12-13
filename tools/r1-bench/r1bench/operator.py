"""Requests to the person at the bench. With a terminal the answer is typed; without one
(run by a program) the request is written to OPERATOR_REQUEST.txt in the result folder
and the tool waits for OPERATOR_ANSWER.txt there, then aborts."""

from __future__ import annotations

import sys
import time
from pathlib import Path

TIMEOUT_S = 900.0


class OperatorAbort(Exception):
    pass


class Operator:
    def __init__(self, out: Path, tty: bool | None = None, timeout: float = TIMEOUT_S):
        self.out = out
        self.tty = sys.stdin.isatty() if tty is None else tty
        self.timeout = timeout
        self.answers: list[dict] = []

    def notify(self, text: str) -> None:
        """A request that needs no typed answer (the tool detects the result itself)."""
        print(f"OPERATOR: {text}", flush=True)
        self.answers.append({"request": text, "time": time.strftime("%H:%M:%S")})

    def ask(self, text: str) -> str:
        print(f"OPERATOR: {text}", flush=True)
        if self.tty:
            answer = input("> ").strip()
        else:
            answer = self._wait_file(text)
        self.answers.append({"request": text, "answer": answer, "time": time.strftime("%H:%M:%S")})
        if answer.lower() in ("q", "quit", "abort"):
            raise OperatorAbort(text)
        return answer

    def confirm(self, text: str) -> None:
        """Continues only on 'y'."""
        if self.ask(f"{text} [y / q]").lower() != "y":
            raise OperatorAbort(f"not confirmed: {text}")

    def number(self, text: str, optional: bool = False) -> float | None:
        while True:
            a = self.ask(text + (" (Enter: skip)" if optional else ""))
            if not a and optional:
                return None
            try:
                return float(a)
            except ValueError:
                if not self.tty:
                    raise OperatorAbort(f"not a number: {a!r}") from None
                print("not a number")

    def _wait_file(self, text: str) -> str:
        request, answer = self.out / "OPERATOR_REQUEST.txt", self.out / "OPERATOR_ANSWER.txt"
        answer.unlink(missing_ok=True)
        request.write_text(text + "\n")
        print(f"(no terminal: write the answer to {answer})", flush=True)
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if answer.exists():
                value = answer.read_text().strip()
                answer.unlink()
                request.unlink(missing_ok=True)
                return value
            time.sleep(0.5)
        raise OperatorAbort(f"no answer within {self.timeout:.0f} s: {text}")
