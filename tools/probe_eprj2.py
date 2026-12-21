"""对已观察的嘉立创 EDA Pro .eprj2 做只读、脱敏结构探针。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.eda_probe import EdaProbeError, probe_eprj2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="已观察的 .eprj2 文件")
    parser.add_argument("--output", type=Path, help="写入 JSON 摘要，默认输出到标准输出")
    args = parser.parse_args()
    try:
        result = probe_eprj2(args.project)
    except (OSError, EdaProbeError) as exc:
        print(f"探针停止，{exc}", file=sys.stderr)
        return 2
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"已写入 {args.output}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
