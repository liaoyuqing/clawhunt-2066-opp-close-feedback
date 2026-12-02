"""Regenerate the machine readable evidence files under docs/checks.

Each step writes one log with the command it ran, the exit code and the real
output, so a reviewer can rerun a single step with its selector.  The steps
cover the schema migration, the whole test suite, the coverage of the four
acceptance criteria and the reverse controls.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"

STEPS = (
    ("alembic", "schema migration to the head revision"),
    ("pytest", "the full test suite"),
    ("ac-states", "one readable state log per acceptance criterion"),
    ("reverse", "the reverse control suite"),
)


def run(command: list[str]) -> tuple[int, str]:
    """Run one command and return its exit code and combined output."""
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        env={**os.environ},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return completed.returncode, (completed.stdout or "") + (completed.stderr or "")


def write_log(name: str, header: str, code: int, output: str) -> Path:
    """Write one log file with a fixed header and the real output."""
    CHECKS.mkdir(parents=True, exist_ok=True)
    target = CHECKS / (name + ".log")
    body = [
        "command: " + header,
        "exit code: " + str(code),
        "",
        output.rstrip(),
        "",
    ]
    target.write_text("\n".join(body), encoding="utf-8")
    return target


def step_alembic() -> tuple[int, str]:
    """Run the migration step and report the revision that is now active."""
    code, output = run([sys.executable, "-m", "alembic", "upgrade", "head"])
    current_code, current_output = run([sys.executable, "-m", "alembic", "current"])
    combined = output + current_output
    return (code if code != 0 else current_code), combined


def step_pytest() -> tuple[int, str]:
    """Run the whole test suite."""
    return run([sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-p", "no:cacheprovider"])


def step_reverse() -> tuple[int, str]:
    """Run the reverse control module on its own."""
    return run([sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-p", "no:cacheprovider", "tests/test_reverse_control.py"])


def step_ac_states() -> tuple[int, str]:
    """Build the state log of the four acceptance criteria."""
    code, output = run([sys.executable, "tools/ac_states.py"])
    return code, output


RUNNERS = {
    "alembic": step_alembic,
    "pytest": step_pytest,
    "ac-states": step_ac_states,
    "reverse": step_reverse,
}


def main() -> int:
    """Run the selected evidence steps."""
    parser = argparse.ArgumentParser(description="Regenerate the evidence logs")
    parser.add_argument("--all", action="store_true", help="run every step in order")
    parser.add_argument("--only", nargs="+", choices=[name for name, _ in STEPS], help="run these steps")
    arguments = parser.parse_args()

    if arguments.only:
        selected = [step for step in STEPS if step[0] in arguments.only]
    elif arguments.all:
        selected = list(STEPS)
    else:
        selected = list(STEPS)

    print("step -> log mapping:")
    for name, description in selected:
        print("  " + name + " -> docs/checks/" + name + ".log  (" + description + ")")

    failures = 0
    for name, _ in selected:
        code, output = RUNNERS[name]()
        target = write_log(name, name, code, output)
        print(name + ": exit " + str(code) + " -> " + str(target.relative_to(ROOT)))
        if code != 0:
            failures += 1
    print("done: " + str(len(selected)) + " logs regenerated in docs/checks" + (" (" + str(failures) + " failing steps)" if failures else ""))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
