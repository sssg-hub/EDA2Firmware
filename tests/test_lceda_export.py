import json
import sys
import unittest

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.adapters.lceda_export import LcedaExportError, adapt_lceda_exports


def exports():
    netlist = {"version": "2.0.0", "projectId": "opaque",
               "components": {
                   "g1": {"props": {"Designator": "U1", "Manufacturer Part": "MCU-X",
                                    "FootprintName": "QFN-32", "Device": "dev-1", "Symbol": "sym-1"},
                          "pinInfoMap": {
                              "1": {"name": "SDA", "number": "1", "net": "I2C_SDA"},
                              "2": {"name": "SCL", "number": "2", "net": "I2C_SCL"},
                              "3": {"name": "NC", "number": "3", "net": ""}}},
                   "g2": {"props": {"Designator": "U2", "DeviceName": "BME280"},
                          "pinInfoMap": {"A": {"name": "SDA", "number": "A", "net": "I2C_SDA"}}}}}
    bom = ("No.\tQuantity\tComment\tDesignator\tFootprint\tValue\tManufacturer Part\t"
           "Manufacturer\tSupplier Part\tSupplier\n"
           "1\t1\tMCU\tU1\tQFN-32\t\tMCU-X\tACME\tC100\tLCSC\n"
           "2\t1\tSensor\tU2\tLGA\t\tBME280\tACME\tC200\tLCSC\n")
    return json.dumps(netlist), bom.encode("utf-16")


class LcedaExportTests(unittest.TestCase):
    def test_converts_netlist_and_utf16_grouped_bom(self):
        netlist, bom = exports()
        result = adapt_lceda_exports(netlist, bom)
        self.assertEqual(result["source"], "lceda-pro-schematic-netlist+tab-bom")
        self.assertEqual(result["diagnostics"]["component_count"], 2)
        self.assertEqual(result["nets"]["I2C_SDA"], [
            {"ref": "U1", "pin": "1", "name": "SDA"},
            {"ref": "U2", "pin": "A", "name": "SDA"},
        ])
        self.assertEqual(result["components"]["U1"]["bom"]["Supplier Part"], "C100")
        self.assertEqual(result["components"]["U1"]["footprint"], "QFN-32")
        self.assertEqual(result["unconnected_pins"], [{"ref": "U1", "pin": "3", "name": "NC"}])

    def test_rejects_bom_reference_missing_from_netlist(self):
        netlist, bom = exports()
        bad = bom.decode("utf-16").replace("U2", "U9")
        with self.assertRaisesRegex(LcedaExportError, "missing from netlist"):
            adapt_lceda_exports(netlist, bad)

    def test_rejects_duplicate_netlist_designators(self):
        netlist, bom = exports()
        obj = json.loads(netlist)
        obj["components"]["g3"] = obj["components"]["g2"]
        with self.assertRaisesRegex(LcedaExportError, "duplicate designator"):
            adapt_lceda_exports(json.dumps(obj), bom)


if __name__ == "__main__":
    unittest.main()
