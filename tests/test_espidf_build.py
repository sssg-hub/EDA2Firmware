import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.generate_espidf import build_firmware


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.board = json.loads(
            (ROOT / "examples/board_ir/minimal_esp32_i2c_uart.json").read_text(encoding="utf-8")
        )
        (self.root / "tools").mkdir()
        (self.root / "tools/idf.py").touch()
        self.enterContext(patch.dict(os.environ, IDF_PATH=str(self.root)))

    @patch("tools.generate_espidf.subprocess.run")
    def test_process_success_without_firmware_is_failure(self, run):
        run.return_value.returncode = 0
        with self.assertRaisesRegex(RuntimeError, "构建产物不完整"):
            build_firmware(self.board, self.root)
        self.assertEqual(run.call_args.args[0][-1], "build")
        self.assertEqual(run.call_args.kwargs["env"]["IDF_TARGET"], "esp32")
        self.assertFalse(run.call_args.kwargs["cwd"].exists())
        self.assertFalse((self.root / "artifacts").exists())

    @patch("tools.generate_espidf.subprocess.run")
    def test_failed_build_keeps_log_and_no_binaries(self, run):
        run.return_value.returncode = 2
        with self.assertRaisesRegex(RuntimeError, "退出码 2"):
            build_firmware(self.board, self.root)
        self.assertTrue((self.root / "compile.log").exists())
        self.assertFalse((self.root / "artifacts").exists())
