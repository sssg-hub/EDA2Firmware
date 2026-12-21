"""Inspect local tooling and candidate EDA files without assuming vendor APIs."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_COMMANDS = ["git", "python", "idf.py", "cmake", "ninja", "gh"]
DEFAULT_EXTENSIONS = [".eprj3", ".json", ".csv", ".bom", ".net", ".netlist", ".sch", ".pcb"]


def command_report(commands: list[str]) -> dict[str, dict[str, str | bool]]:
    result: dict[str, dict[str, str | bool]] = {}
    for name in commands:
        path = shutil.which(name)
        result[name] = {"found": path is not None, "path": path or ""}
    return result


def discover_candidates(root: Path, extensions: list[str]) -> list[str]:
    if not root.exists():
        return []
    candidates = []
    excluded = {".git", ".venv", "node_modules", "__pycache__", "build", "dist", "work", "experiments"}
    for directory, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in excluded]
        for name in files:
            path = Path(directory) / name
            if path.suffix.lower() in extensions:
                candidates.append(str(path.relative_to(root)))
    return sorted(candidates)


def build_report(root: Path, commands: list[str] = DEFAULT_COMMANDS) -> dict:
    return {
        "probe_version": "0.1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "root": str(root.resolve()),
        "commands": command_report(commands),
        "candidate_files": discover_candidates(root, DEFAULT_EXTENSIONS),
        "notes": [
            "This probe does not parse vendor project formats.",
            "A file extension is evidence of a file candidate only, not API support.",
            "No network access is performed.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="directory to inspect")
    parser.add_argument("--output", type=Path, help="write JSON report to this path")
    args = parser.parse_args()
    report = build_report(args.root)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

