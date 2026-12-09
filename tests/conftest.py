"""Shared pytest fixtures for the json-heal test suite."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def run_cli(args, stdin_text=None):
    """Run ``python -m json_heal`` in a child process."""
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + existing if existing else "")
    return subprocess.run(
        [sys.executable, "-m", "json_heal", *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )


@pytest.fixture
def cli():
    return run_cli
