import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.ir import validate_board_ir


class BoardIRTests(unittest.TestCase):
    def load_fixture(self, name):
        return json.loads((ROOT / "examples" / "board_ir" / name).read_text(encoding="utf-8"))

    def test_minimal_board_is_valid(self):
        self.assertEqual(validate_board_ir(self.load_fixture("minimal_esp32_i2c_uart.json")), [])

    def test_pin_conflict_is_reported(self):
        board = self.load_fixture("minimal_esp32_i2c_uart.json")
        board["nets"].append({"name": "BAD_NET", "endpoints": [{"ref": "U1", "pin": "GPIO21"}, {"ref": "R1", "pin": "1"}]})
        errors = validate_board_ir(board)
        self.assertTrue(any("pin conflict at U1:GPIO21" in error for error in errors))

