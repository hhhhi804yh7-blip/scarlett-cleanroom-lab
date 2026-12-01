import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = ROOT / "tools" / "port_preflight.py"


class TestPortPreflight(unittest.TestCase):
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
        self.assertIn("subgroup_range", data)
        self.assertGreater(data["vram_gib"], 0.0)

    def test_writes_deterministic_lf_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preflight.md"
            proc = subprocess.run(
                [sys.executable, "-I", str(PREFLIGHT), "--out", str(out)],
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
            self.assertIn("Subgroup Range", text)


if __name__ == "__main__":
    unittest.main()
