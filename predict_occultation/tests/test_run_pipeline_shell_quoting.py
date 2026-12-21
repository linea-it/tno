import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if "parsl" not in sys.modules:
    _parsl = types.ModuleType("parsl")
    _parsl.bash_app = lambda fn: fn
    sys.modules["parsl"] = _parsl

from app import run_pipeline

START = "2026-12-19"
END = "2028-03-01"
STEP = "60"
LEAP = "naif0012.tls"
BSP = "de440.bsp"
SHELL_NAMES = (
    "D'Amore",
    "Hokule`a",
    "'Aylo'chaxnim",
    "Xi'an",
    "Petererwin",
)


def _write_argv_stub(workdir):
    stub = workdir / "run.sh"
    stub.write_text("#!/bin/bash\n" 'printf "%s\\n" "$@" > argv.txt\n')
    stub.chmod(0o755)
    return stub


class TestRunPipelineShellQuoting(unittest.TestCase):
    def test_shell_metacharacters_reach_run_sh(self):
        for name in SHELL_NAMES:
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as tmp:
                    workdir = Path(tmp) / "pipeline"
                    asteroid_dir = Path(tmp) / "asteroids" / name
                    workdir.mkdir()
                    asteroid_dir.mkdir(parents=True)
                    _write_argv_stub(workdir)
                    argv_file = workdir / "argv.txt"
                    command = run_pipeline(
                        (
                            str(workdir),
                            name,
                            START,
                            END,
                            str(asteroid_dir),
                            STEP,
                            LEAP,
                            BSP,
                        )
                    )
                    completed = subprocess.run(
                        command,
                        shell=True,
                        cwd=str(workdir),
                        env=os.environ.copy(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertTrue(
                        argv_file.is_file(),
                        "run.sh did not write argv. rc=%s stderr=%r"
                        % (completed.returncode, completed.stderr),
                    )
                    received = argv_file.read_text().splitlines()
                    self.assertEqual(
                        received,
                        [
                            name,
                            START,
                            END,
                            str(asteroid_dir),
                            STEP,
                            LEAP,
                            BSP,
                        ],
                    )
