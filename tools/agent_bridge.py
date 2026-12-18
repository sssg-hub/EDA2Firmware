"""Bridge deterministic repository tools to an Agent runtime."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.ir import validate_board_ir
from run_probe import build_report


def validate_ir(path: str) -> dict:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "path": str(candidate), "errors": [str(exc)]}
    errors = validate_board_ir(data)
    return {"ok": not errors, "path": str(candidate), "errors": errors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate-ir")
    validate_parser.add_argument("path")

    probe_parser = subparsers.add_parser("probe")
    probe_parser.add_argument("--root", type=Path, default=ROOT)

    args = parser.parse_args()
    if args.command == "validate-ir":
        result = validate_ir(args.path)
    else:
        result = build_report(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # A failed IR check is a valid domain result for the Agent tool. The
    # structured `ok` field carries that state without turning it into a
    # subprocess failure.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

