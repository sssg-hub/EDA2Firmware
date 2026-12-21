"""One-shot Windows-friendly key entry for the three official DeepSeek tests."""

import json
import argparse
import queue
import sys
import threading
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import ttk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedded_ai_assistant.evaluation import evaluate, resume_conflict_evaluation
from embedded_ai_assistant.providers import DeepSeekClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", type=Path, help="只续跑指定 work/evaluations/<id> 中断的冲突样例")
    args = parser.parse_args()
    remaining = 15
    if args.resume:
        previous = json.loads((args.resume / "summary.json").read_text(encoding="utf-8"))
        remaining = max(0, 15 - int(previous.get("requests", 15)))
    window = tk.Tk()
    window.title("EDA2Firmware  |  DeepSeek 续跑" if args.resume else
                 "EDA2Firmware  |  DeepSeek 公开样例实测")
    window.resizable(False, False)
    window.call("tk", "scaling", max(1.35, window.winfo_fpixels("1i") / 72))
    frame = ttk.Frame(window, padding=24)
    frame.grid()
    ttk.Label(frame, text="验证 ESP32 智能体的工具调用", font=("Microsoft YaHei UI", 15, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w")
    ttk.Label(frame, text=(
        (f"仅续跑记录 {args.resume.name} 中断的冲突样例。\n"
         f"最多再发 {remaining} 次请求，每次最多输出 512 tokens。\n"
         if args.resume else
         "仅向 https://api.deepseek.com 发送三个公开样例的提示和工具结果。\n"
         "使用 deepseek-flash，最多 15 次请求，每次最多输出 512 tokens。\n")
        + "仅向 https://api.deepseek.com 发送任务和工具结果。\n"
        "按 DeepSeek 账户计费。密钥只在本次运行中使用，不保存到文件。"
    ), justify="left", padding=(0, 12)).grid(row=1, column=0, columnspan=2, sticky="w")
    ttk.Label(frame, text="DeepSeek API Key").grid(row=2, column=0, sticky="w")
    entry = ttk.Entry(frame, show="●", width=57, exportselection=False)
    entry.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 12))
    progress = tk.StringVar(value="输入密钥后，点击「开始实测」。请勿发送密钥到聊天。")
    ttk.Label(frame, textvariable=progress, justify="left", wraplength=480).grid(
        row=4, column=0, columnspan=2, sticky="w", pady=6)
    events = queue.Queue()
    output = args.resume or ROOT / "work" / "evaluations" / uuid.uuid4().hex

    def execute(client):
        try:
            run = resume_conflict_evaluation if args.resume else evaluate
            report = (run(client, output, lambda msg: events.put(("progress", msg)))
                      if args.resume else
                      run(client, ROOT / "examples" / "board_ir", output,
                          lambda msg: events.put(("progress", msg))))
            count = sum(row["passed"] for row in report["cases"])
            errors = ", ".join(sorted({i for c in report["cases"] for i in c["issues"]}))
            label = f"完成。通过 {count}/3，共 {report['requests']} 次请求。"
            events.put(("done", label + ("\n" + errors if errors else "")))
        except Exception as exc:
            events.put(("done", "运行中断，请检查本地记录。" + type(exc).__name__))

    def monitor():
        while not events.empty():
            kind, message = events.get()
            progress.set(message)
            if kind == "done":
                exit_button.configure(text="关闭")
                window.protocol("WM_DELETE_WINDOW", window.destroy)
                return
        window.after(200, monitor)

    def start():
        try:
            client = DeepSeekClient(entry.get())
        except ValueError:
            progress.set("请输入有效的 DeepSeek 密钥。")
            return
        entry.delete(0, tk.END)
        entry.configure(state="disabled")
        start_button.configure(state="disabled")
        exit_button.configure(text="停止并关闭")
        progress.set("正在连接官方 API…")
        threading.Thread(target=execute, args=(client,), daemon=True).start()
        monitor()

    exit_button = ttk.Button(frame, text="取消", command=window.destroy)
    exit_button.grid(row=5, column=0, sticky="w", pady=(12, 0))
    start_button = ttk.Button(frame, text="继续冲突案例" if args.resume else "开始实测", command=start)
    start_button.grid(row=5, column=1, sticky="e", pady=(12, 0))
    entry.focus_set()
    window.update_idletasks()
    window.geometry(f"+{max(0, (window.winfo_screenwidth()-window.winfo_width())//2)}"
                    f"+{max(0, (window.winfo_screenheight()-window.winfo_height())//2)}")
    window.attributes("-topmost", True)
    window.after(1300, lambda: window.attributes("-topmost", False))
    window.mainloop()


if __name__ == "__main__":
    main()
