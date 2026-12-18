"""Quản lý đường dẫn lưu dữ liệu bền vững (%APPDATA%\\EDDIEAssistant) và config.json."""

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

from core.version import DEFAULT_GITHUB_REPO

DEFAULT_CONFIG: Dict[str, Any] = {
    "language": "vi",
    "user_name": "Huy Hà",
    "user_plan": "Premium",
    "sidebar_collapsed": False,
    "dashboard_panels": {
        "answer": True,
        "system": True,
        "quick_actions": True,
        "recent": True,
    },
    "dashboard_layout": {
        "right_column_width": 360,
        "answer_width": 360,
        "answer_height": 235,
        "system_width": 360,
        "system_height": 148,
        "quick_actions_width": 360,
        "quick_actions_height": 124,
        "recent_width": 360,
        "recent_height": 124,
    },
    "non_intrusive_background_actions": True,
    "quick_actions": [
        {"label": "Mở YouTube", "cmd": "mở youtube"},
        {"label": "Mở Notion", "cmd": "mở notion"},
        {"label": "Mở AutoCAD", "cmd": "mở autocad"},
        {"label": "Tư vấn màn hình", "cmd": "tư vấn phần mềm đang chạy"},
        {"label": "Meta TFT", "cmd": "meta TFT hiện tại"},
        {"label": "Top YouTube", "cmd": "những video tôi hay xem trên youtube"},
    ],
    "stt_language": "bilingual",
    "tts_enabled": True,
    "tts_instant_ack": True,
    "tts_language": "vi-VN",
    "tts_voice": "vi-VN-HoaiMyNeural",
    "tts_rate": "+15%",
    "allow_browser_history_scan": True,
    "prefer_installed_apps": True,
    "youtube_prefer_installed_app": True,
    "mic_sensitivity": "high",
    "mic_auto_gain": True,
    "mic_gain_percent": 180,
    "mic_auto_sensitivity": True,
    "mic_manual_threshold": 42,
    "audio_input_device": "",
    "audio_output_device": "",
    "wake_activation_mode": "two_step",
    "sound_chime_enabled": True,
    "reuse_open_app_windows": True,
    "youtube_open_in_app_window": True,
    "allow_screen_analysis": True,
    "ai_provider": "auto_smart",
    "gemini_api_key": "",
    "gemini_model": "gemini-3.5-flash-lite",
    "openai_api_key": "",
    "openai_model": "gpt-4o-mini",
    "ollama_url": "http://localhost:11434",
    "ollama_model": "qwen2.5:7b",
    "github_repo": DEFAULT_GITHUB_REPO,
    "auto_check_update": True,
    "run_at_startup": False,
    "wake_word_enabled": True,
    "wake_silent_background": True,
    "voice_hotkey": "ctrl+alt+space",
    "toggle_hotkey": "ctrl+alt+e",
    "speech_pause_threshold": 0.85,
    "speech_phrase_limit": 25,
    "dry_run_default": False,
    "wake_words": ["eddie", "eddy", "edi", "edie", "addy", "eddi", "ê đi", "ét đi", "e đi", "ế đi", "ít đi", "y đi", "ây đi", "hey eddie", "hey eddy", "hey trợ lý"],
    "voice_corrections": {
        "tên file": "Teamfight Tactics",
        "tên phai": "Teamfight Tactics",
        "team fight tatic": "Teamfight Tactics",
        "team fight tactics": "Teamfight Tactics",
        "teams fight tatic": "Teamfight Tactics",
        "camera quay": "come my way",
        "nô sần": "Notion",
        "no sần": "Notion",
        "nâu sần": "Notion",
        "đi sờ cốt": "Discord",
        "đít cốt": "Discord",
        "ô tô két": "AutoCAD",
        "auto két": "AutoCAD",
        "ô tô cát": "AutoCAD",
        "rê vít": "Revit",
        "re vít": "Revit",
        "bằng ét": "bằng Edge",
        "trên ét": "trên Edge",
        "bằng ếch": "bằng Edge",
        "trình duyệt ét": "trình duyệt Edge",
        "bằng cờ rôm": "bằng Chrome",
        "bằng chờ rôm": "bằng Chrome",
        "mở cờ rôm": "mở Chrome",
        "ếch seo": "Excel",
        "ích seo": "Excel",
        "phô tô sốp": "Photoshop",
        "du túp": "YouTube",
        "phây búc": "Facebook",
        "gít hắp": "GitHub",
        "pai thần": "Python",
        "bê đê ép": "PDF",
        "mở music": "mở Notion",
    },
    "websites": {
        "youtube": "https://www.youtube.com",
        "facebook": "https://www.facebook.com",
        "fb": "https://www.facebook.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "mail": "https://mail.google.com",
        "chatgpt": "https://chatgpt.com",
        "gemini": "https://gemini.google.com",
        "tiktok": "https://www.tiktok.com",
        "shopee": "https://shopee.vn",
        "github": "https://github.com",
        "zalo web": "https://chat.zalo.me",
        "netflix": "https://www.netflix.com",
        "spotify web": "https://open.spotify.com",
        "google maps": "https://maps.google.com",
        "bản đồ": "https://maps.google.com",
        "google dịch": "https://translate.google.com",
        "dịch": "https://translate.google.com",
        "messenger": "https://www.messenger.com",
        "drive": "https://drive.google.com",
        "google drive": "https://drive.google.com",
        "notion web": "https://www.notion.so",
        "tft meta": "https://www.metatft.com/comps",
    },
    "apps": {
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "máy tính": "calc.exe",
        "paint": "mspaint.exe",
        "cmd": "cmd.exe",
        "powershell": "powershell.exe",
        "explorer": "explorer.exe",
        "chrome": "chrome",
        "edge": "msedge",
        "vscode": "code",
        "word": "winword",
        "excel": "excel",
        "powerpoint": "powerpnt",
    },
    "macros": {
        "làm việc": [
            "mở chrome",
            "mở notepad",
            "độ sáng 75",
        ],
        "giải trí": [
            "mở youtube",
            "tăng âm lượng 10",
        ],
    },
}


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_user_data_dir() -> Path:
    app_dir = get_app_dir()
    if (app_dir / "config.json").exists():
        return app_dir

    if getattr(sys, "frozen", False) and os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            data_dir = Path(appdata) / "EDDIEAssistant"
            data_dir.mkdir(parents=True, exist_ok=True)
            return data_dir

    return app_dir


def get_resource_path(relative_path: str) -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        p = Path(meipass) / relative_path
        if p.exists():
            return p
    app_dir = get_app_dir()
    internal_p = app_dir / "_internal" / relative_path
    if internal_p.exists():
        return internal_p
    return app_dir / relative_path


class ConfigManager:
    def __init__(self) -> None:
        self.data_dir = get_user_data_dir()
        self.config_path = self.data_dir / "config.json"
        self.data: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> Dict[str, Any]:
        if not self.config_path.exists():
            self.save()
            return self.data

        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = copy.deepcopy(DEFAULT_CONFIG)
                for k, v in raw.items():
                    if isinstance(v, dict) and isinstance(merged.get(k), dict):
                        merged[k].update(v)
                    else:
                        merged[k] = v
                if merged.get("gemini_model") == "gemini-2.5-flash":
                    merged["gemini_model"] = "gemini-3.5-flash-lite"
                if merged.get("ai_provider") == "hybrid_offline":
                    merged["ai_provider"] = "auto_smart"
                if "prefer_installed_apps" not in raw and "youtube_prefer_installed_app" in raw:
                    merged["prefer_installed_apps"] = bool(raw["youtube_prefer_installed_app"])
                self.data = merged
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[Cảnh báo] Không đọc được config.json ({exc}). Dùng cấu hình mặc định.")
            self.data = copy.deepcopy(DEFAULT_CONFIG)
        return self.data

    def save(self) -> None:
        try:
            self.config_path.write_text(
                json.dumps(self.data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            raise RuntimeError(
                f"Không thể lưu file cấu hình tại '{self.config_path}'. "
                f"Hãy kiểm tra quyền ghi thư mục. Chi tiết: {exc}"
            ) from exc

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any, auto_save: bool = True) -> None:
        self.data[key] = value
        if auto_save:
            self.save()
