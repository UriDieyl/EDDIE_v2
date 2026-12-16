"""Điểm khởi chạy chính cho EDDIE Assistant v5 (Hỗ trợ --minimized khi khởi động cùng Windows)."""

import argparse
import sys

from core.actions import ActionExecutor
from core.app_index import InstalledAppIndex
from core.brain import AssistantBrain
from core.config_manager import ConfigManager
from core.plugin_loader import PluginLoader
from core.voice import VoiceEngine


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="EDDIE Assistant v5 - Trợ lý ảo cá nhân trên Windows")
    parser.add_argument("--cmd", type=str, help="Chạy nhanh một câu lệnh từ dòng lệnh rồi thoát")
    parser.add_argument("--cli", action="store_true", help="Mở chế độ tương tác dòng lệnh (CLI)")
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

    if args.cmd:
        print(brain.process(args.cmd, dry_run=args.dry_run))
        sys.exit(0)

    if args.cli:
        run_cli_loop(brain, dry_run=args.dry_run)
        sys.exit(0)

    from ui.app_window import AssistantApp

    voice = VoiceEngine(app_index=app_index)
    app = AssistantApp(config=config, brain=brain, voice=voice, start_minimized=args.minimized)
    app.mainloop()


if __name__ == "__main__":
    main()
