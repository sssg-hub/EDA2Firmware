import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.eda_probe import EdaProbeError, probe_eprj2


def line_records(*records):
    return "\n".join(json.dumps(row, ensure_ascii=False) for row in records)


class EdaProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "sample.eprj2"
        db = sqlite3.connect(self.project)
        db.executescript("""
            CREATE TABLE documents (docType INTEGER, dataStr TEXT);
            CREATE TABLE devices (uuid TEXT);
            CREATE TABLE attributes (device_uuid TEXT, key TEXT, value TEXT);
            CREATE TABLE components (uuid TEXT, docType INTEGER, dataStr TEXT);
        """)
        sch = line_records(
            ["DOCTYPE", "SCH", "1.1"],
            ["COMPONENT", "s1", "SENSOR.1", 10, 20, 0, 0, {}, 0],
            ["ATTR", "a1", "s1", "Designator", "U1"],
            ["ATTR", "a2", "s1", "Device", "dev1"],
            ["ATTR", "a3", "s1", "Symbol", "sym1"],
            ["ATTR", "a4", "s1", "Value", "BME280"],
            ["ATTR", "a5", "s1", "NET", "I2C_SDA"],
            ["WIRE", "w1", [[1, 2, 3, 4]], "style", 0],
        )
        pcb = line_records(
            ["DOCTYPE", "PCB", "1.7"],
            ["COMPONENT", "p1", 0, 1, 10, 20, 0, {}, 0],
            ["ATTR", "pa1", 0, "p1", 3, 0, 0, "Designator", "U1"],
            ["ATTR", "pa2", 0, "p1", 3, 0, 0, "Device", "dev1"],
            ["PAD_NET", "p1", "1", "I2C_SDA", "n1"],
            ["NET", "I2C_SDA", None, None, 1, None, 0, None],
        )
        symbol = line_records(
            ["DOCTYPE", "SYMBOL", "1.0"],
            ["PART", "SENSOR.1", {"BBOX": [0, 0, 1, 1]}],
            ["PIN", "pin1", 1, 0, 1, 2, 1, 0, None, 0, 0, 1],
            ["ATTR", "pa", "pin1", "NAME", "SDA", False, False],
            ["ATTR", "pn", "pin1", "NUMBER", "1", False, True],
        )
        db.executemany("INSERT INTO documents VALUES (?,?)", [(1, sch), (3, pcb)])
        db.execute("INSERT INTO devices VALUES (?)", ("dev1",))
        db.executemany("INSERT INTO attributes VALUES (?,?,?)", [
            ("dev1", "Manufacturer Part", "BME280"),
            ("dev1", "Supplier Part", "C12345"),
        ])
        db.execute("INSERT INTO components VALUES (?,?,?)", ("sym1", 2, symbol))
        db.commit()
        db.close()

    def test_reads_and_summarizes_both_document_types_without_private_paths(self):
        before = self.project.read_bytes()
        result = probe_eprj2(self.project)
        self.assertEqual(result["document_types"], [1, 3])
        self.assertEqual(result["schematic"]["net_labels"], ["I2C_SDA"])
        self.assertEqual(result["schematic"]["components"][0]["ref"], "U1")
        self.assertEqual(result["schematic"]["components"][0]["catalog"]["Supplier Part"], "C12345")
        self.assertEqual(result["pcb"]["pad_nets"]["U1"], [{"pad": "1", "net": "I2C_SDA"}])
        self.assertEqual(self.project.read_bytes(), before)
        self.assertNotIn(str(self.temp.name), json.dumps(result))
        self.assertIn(".eprj3", " ".join(result["limitations"]))

    def test_rejects_eprj3_instead_of_guessing_its_layout(self):
        other = self.project.with_suffix(".eprj3")
        other.write_text("placeholder", encoding="utf-8")
        with self.assertRaisesRegex(EdaProbeError, r"\.eprj3"):
            probe_eprj2(other)

    def test_rejects_non_sqlite_eprj2(self):
        other = Path(self.temp.name) / "bad.eprj2"
        other.write_bytes(b"not a project database")
        with self.assertRaisesRegex(EdaProbeError, "SQLite"):
            probe_eprj2(other)


if __name__ == "__main__":
    unittest.main()
