"""Public regression tests; no proprietary lab files required."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class CLITests(unittest.TestCase):
    def invoke(self, name, *args):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / name), *map(str, args)],
            capture_output=True, text=True, check=False,
        )

    def test_codec_protects_outputs_and_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src, out, decoded = (root / n for n in ("in.xml", "out.ms14", "out.xml"))
            src.write_bytes(b"<synthetic>123</synthetic>")
            out.write_bytes(b"before")
            self.assertNotEqual(self.invoke("ms14.py", "typo", src, out).returncode, 0)
            self.assertEqual(out.read_bytes(), b"before")
            self.assertNotEqual(self.invoke("ms14.py", "c", src, src).returncode, 0)
            self.assertNotEqual(self.invoke("ms14.py", "d", src, out).returncode, 0)
            self.assertEqual(out.read_bytes(), b"before")
            self.assertEqual(self.invoke("ms14.py", "c", src, out).returncode, 0)
            self.assertEqual(self.invoke("ms14.py", "d", out, decoded).returncode, 0)
            self.assertEqual(src.read_bytes(), decoded.read_bytes())

    def test_validator_fails_and_baseline_is_exact(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before, after = root / "before.xml", root / "after.xml"
            template = '<root><Item CiID="1" Class="CiCircuit"><CiCircuit/></Item><Item ID="{}"/></root>'
            before.write_text(template.format(21), encoding="utf-8")
            after.write_text(template.format(22), encoding="utf-8")
            self.assertNotEqual(self.invoke("validate.py", before).returncode, 0)
            same = self.invoke("validate.py", "--baseline", before, before)
            self.assertEqual(same.returncode, 0, same.stderr + same.stdout)
            changed = self.invoke("validate.py", "--baseline", before, after)
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn("ERROR:", changed.stdout)
