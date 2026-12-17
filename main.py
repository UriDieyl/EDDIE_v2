"""Điểm khởi chạy chính cho EDDIE AI Assistant v7.0.0.
Ưu tiên khởi chạy giao diện Futuristic Dashboard (PyWebView / Edge WebView2),
tự động dự phòng sang giao diện CustomTkinter nếu máy chưa cài pywebview.
"""

import argparse
import sys

from core.actions import ActionExecutor
from core.app_index import InstalledAppIndex
from core.brain import AssistantBrain
from core.config_manager import ConfigManager
from core.history_manager import HistoryManager
from core.plugin_loader import PluginLoader
from core.voice import VoiceEngine


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="EDDIE AI Assistant v7 - Trợ lý ảo cá nhân trên Windows")
    parser.add_argument("--cmd", type=str, help="Chạy nhanh một câu lệnh từ dòng lệnh rồi thoát")
    parser.add_argument("--cli", action="store_true", help="Mở chế độ tương tác dòng lệnh (CLI)")
    parser.add_argument("--legacy-ui", action="store_true", help="Dùng giao diện CustomTkinter cổ điển")
    parser.add_argument("--minimized", action="store_true", help="Khởi động ẩn xuống khay hệ thống")
    parser.add_argument("--dry-run", action="store_true", help="Chế độ chạy thử không ghi đè file/hệ thống")
    parser.add_argument("--lang", choices=["vi", "en"], help="Ghi đè ngôn ngữ khi khởi chạy")
    return parser.parse_args()


def run_cli_loop(brain: AssistantBrain, dry_run: bool) -> None:
    print("=== EDDIE CLI (gõ 'exit' hoặc 'thoát' để dừng) ===")
    if dry_run:
        print("[Đang bật chế độ chạy thử --dry-run]")
    while True:
        try:
            user_input = input("\nBạn > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nTạm biệt!")
            break
        if user_input.lower() in {"exit", "quit", "thoát"}:
            print("Tạm biệt!")
            break
        if not user_input:
            continue
        print(f"EDDIE > {brain.process(user_input, dry_run=dry_run)}")


def main() -> None:
    args = parse_args()
    config = ConfigManager()
    if args.lang:
        config.set("language", args.lang)

    app_index = InstalledAppIndex()
    executor = ActionExecutor(config, app_index=app_index)
    plugins = PluginLoader()
    brain = AssistantBrain(config, executor, plugins, app_index=app_index)
    history = HistoryManager()

    if args.cmd:
        out = brain.process(args.cmd, dry_run=args.dry_run)
        history.add(args.cmd, out, source="cli")
        print(out)
        sys.exit(0)

    if args.cli:
        run_cli_loop(brain, dry_run=args.dry_run)
        sys.exit(0)

    voice = VoiceEngine(app_index=app_index)

    if not args.legacy_ui:
        try:
            from ui.web_window import run_web_app

            launched = run_web_app(
                config=config,
                brain=brain,
                voice=voice,
                history=history,
                start_minimized=args.minimized,
            )
            if launched:
                return
        except Exception as exc:
            print(f"[Thông báo] Chuyển sang giao diện dự phòng CustomTkinter ({exc}).")

    from ui.app_window import AssistantApp

    app = AssistantApp(config=config, brain=brain, voice=voice, start_minimized=args.minimized)
    app.mainloop()


if __name__ == "__main__":
    main()
