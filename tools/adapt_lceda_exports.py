"""Convert official JLCEDA Pro schematic netlist JSON and BOM CSV exports."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.adapters.lceda_export import LcedaExportError, adapt_lceda_exports


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path, help="official schematic .enet export")
    parser.add_argument("bom", type=Path, help="official tab-delimited BOM export")
    parser.add_argument("--output", type=Path, required=True, help="destination JSON file")
    args = parser.parse_args()
    try:
        result = adapt_lceda_exports(args.netlist.read_bytes(), args.bom.read_bytes())
    except (OSError, LcedaExportError) as exc:
        print(f"转换失败，{exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["diagnostics"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
