"""Generate a checked ESP-IDF project from one Board IR JSON file."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.espidf_generator import generate_project


def build_firmware(board: dict, output: Path) -> None:
    """Build only our fixed templates, isolated from user files and stale CMake caches."""
    idf = Path(os.environ.get("IDF_PATH", "")) / "tools" / "idf.py"
    if not os.environ.get("IDF_PATH") or not idf.is_file():
        raise ValueError("请先激活 ESP-IDF 5.4 环境")
    log = output / "compile.log"
    with tempfile.TemporaryDirectory(prefix="eda2fw-") as tmp:
        stage = Path(tmp)
        if os.name == "nt" and not str(stage).isascii():
            raise ValueError("请在当前终端将 TEMP 设为纯英文路径，避免 Windows 编译工具编码错误")
        generate_project(board, stage)
        print(f"正在编译 esp32，日志 {log}", flush=True)
        with log.open("xb") as stream:
            result = subprocess.run(
                [sys.executable, str(idf.resolve()), "build"], cwd=stage,
                env={**os.environ, "IDF_TARGET": "esp32", "PYTHONUTF8": "1"},
                stdout=stream, stderr=subprocess.STDOUT, timeout=600,
            )
        if result.returncode:
            raise RuntimeError(f"idf.py 退出码 {result.returncode}，请查看 {log}")
        binaries = [stage / "build" / path for path in (
            "bootloader/bootloader.bin", "partition_table/partition-table.bin",
            "eda2firmware_board.elf", "eda2firmware_board.bin",
        )]
        if any(not item.is_file() or not item.stat().st_size for item in binaries):
            raise RuntimeError(f"构建产物不完整，请查看 {log}")
        artifacts = output / "artifacts"
        artifacts.mkdir()
        for item in binaries:
            shutil.copyfile(item, artifacts / item.name)
        print(f"编译通过，应用固件 {binaries[-1].stat().st_size} 字节，产物目录 {artifacts}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path, help="Board IR JSON input")
    parser.add_argument("output", type=Path, help="new or empty output directory")
    parser.add_argument("--build", action="store_true", help="使用当前 ESP-IDF 环境编译，不烧录")
    args = parser.parse_args()
    try:
        board = json.loads(args.board.read_text(encoding="utf-8-sig"))
        paths = generate_project(board, args.output)
        if args.build:
            build_firmware(board, args.output)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"任务失败，{exc}", file=sys.stderr)
        return 1
    print(f"已生成 {len(paths)} 个文件到 {args.output.resolve()}")
    for path in paths:
        print(path.relative_to(args.output.resolve()))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
