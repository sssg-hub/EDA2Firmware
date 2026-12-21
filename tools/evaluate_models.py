"""三个公开板卡案例的统一工具调用验收。默认离线，无外部请求。"""

import argparse
import getpass
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.evaluation import evaluate
from embedded_ai_assistant.providers import DeepSeekClient, OfflinePolicy, OpenAICompatibleClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("offline", "deepseek", "compatible"), default="offline")
    parser.add_argument("--ask-key", action="store_true", help="仅在交互终端临时输入 DeepSeek 密钥")
    args = parser.parse_args()
    if args.ask_key and (args.provider != "deepseek" or not sys.stdin.isatty()):
        parser.error("--ask-key 仅支持在交互终端使用 --provider deepseek")
    try:
        if args.provider == "deepseek":
            client = (DeepSeekClient(getpass.getpass("DeepSeek API Key（输入隐藏） "))
                      if args.ask_key else DeepSeekClient.from_environment())
        elif args.provider == "compatible":
            client = OpenAICompatibleClient.from_environment()
        else:
            client = OfflinePolicy()
        output = ROOT / "work" / "evaluations" / uuid.uuid4().hex
        print(f"模式 {args.provider} | 结果目录 {output.relative_to(ROOT)}", flush=True)
        result = evaluate(client, ROOT / "examples" / "board_ir", output)
        print(json.dumps({k: result[k] for k in ("passed", "requests", "tokens")}, ensure_ascii=False))
        return 0 if result["passed"] else 1
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"无法运行验收，{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
