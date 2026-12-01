import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = ROOT / "tools" / "port_preflight.py"
NO_GPU_ENV = os.environ.get("SCARLETT_CI_NO_GPU") == "1"


class TestPortPreflight(unittest.TestCase):
    def test_help_runs_cleanly_in_isolated_mode(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-I", str(PREFLIGHT), "--help"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("--doctor", proc.stdout)

    @unittest.skipIf(sys.platform != "win32" or NO_GPU_ENV, "Requires Windows + Vulkan GPU")
    def test_runs_in_isolated_stdlib_mode_json(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-I", str(PREFLIGHT), "--json"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("gpu_name", data)
        self.assertIn("vram_gib", data)
        self.assertIn("pagefile_gib", data["memory"])
        self.assertIn("doctor_actions", data)
        self.assertGreater(data["vram_gib"], 0.0)

    @unittest.skipIf(sys.platform != "win32" or NO_GPU_ENV, "Requires Windows + Vulkan GPU")
    def test_writes_deterministic_lf_markdown_with_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preflight.md"
            proc = subprocess.run(
                [sys.executable, "-I", str(PREFLIGHT), "--doctor", "--out", str(out)],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            raw = out.read_bytes()
            self.assertNotIn(b"\r\n", raw)
            text = raw.decode("utf-8")
            self.assertIn("Port Preflight Diagnostic Card", text)
            self.assertIn("Preflight Doctor Actions", text)
            self.assertIn("Community Table Row", text)


if __name__ == "__main__":
    unittest.main()
