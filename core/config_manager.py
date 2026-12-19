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
    "speaker_aec_enabled": True,
    "speaker_aec_strength": 85,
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
    "wake_words": ["eddie", "eddy", "edi", "edie", "addy", "eddi", "ok eddie", "hey eddie", "hey eddy", "ê đi", "ét đi", "e đi", "ế đi", "ít đi", "y đi", "ây đi", "hey trợ lý"],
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


ALWAYS_ON_CORE_FEATURES = (
    "prefer_installed_apps",
    "youtube_prefer_installed_app",
    "reuse_open_app_windows",
    "non_intrusive_background_actions",
    "allow_browser_history_scan",
    "youtube_open_in_app_window",
    "allow_screen_analysis",
)

PROTECTED_PERSIST_KEYS = (
    "gemini_api_key",
    "openai_api_key",
    "github_repo",
)


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp_path.replace(path)


class ConfigManager:
    def __init__(self) -> None:
        self.data_dir = get_user_data_dir()
        self.config_path = self.data_dir / "config.json"
        self.secrets_backup_path = self.data_dir / "secrets_backup.json"
        self.data: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def _find_legacy_config_candidates(self) -> list[Path]:
        """Tìm config.json ở các thư mục cài đặt cũ (vd %LOCALAPPDATA%\Programs\EDDIEAssistant) để khôi phục API key nếu cần."""
        cands: list[Path] = []
        if os.name == "nt":
            appdata = os.environ.get("APPDATA")
            localapp = os.environ.get("LOCALAPPDATA")
            if appdata:
                cands.append(Path(appdata) / "EDDIEAssistant" / "config.json")
            if localapp:
                cands.append(Path(localapp) / "Programs" / "EDDIEAssistant" / "config.json")
                cands.append(Path(localapp) / "Programs" / "EDDIE" / "config.json")
        return [p for p in cands if p.exists() and p.resolve() != self.config_path.resolve()]

    def _load_secrets_backup(self) -> Dict[str, str]:
        if not self.secrets_backup_path.exists():
            return {}
        try:
            raw = json.loads(self.secrets_backup_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {k: str(v).strip() for k, v in raw.items() if isinstance(v, str) and v.strip()}
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def _save_secrets_backup(self) -> None:
        existing = self._load_secrets_backup()
        changed = False
        for k in PROTECTED_PERSIST_KEYS:
            val = str(self.data.get(k, "") or "").strip()
            if val and existing.get(k) != val:
                existing[k] = val
                changed = True
        if changed and existing:
            try:
                _atomic_write_json(self.secrets_backup_path, existing)
            except OSError:
                pass

    def _enforce_builtin_invariants(self, merged: Dict[str, Any]) -> bool:
        """Đảm bảo các tính năng cốt lõi luôn bật mặc định và từ khóa gọi tên không bao giờ bị rỗng."""
        dirty = False

        # 1. Tích hợp mặc định 6 tính năng ưu tiên phần mềm, tương tác cửa sổ & bảo vệ thao tác
        for feat_key in ALWAYS_ON_CORE_FEATURES:
            if merged.get(feat_key) is not True:
                merged[feat_key] = True
                dirty = True

        # 2. Nếu từ khóa gọi tên bị rỗng (do lỗi trước đó) -> khôi phục ngay bộ từ khóa chuẩn EDDIE
        wakes = merged.get("wake_words")
        if not isinstance(wakes, list) or not [str(w).strip() for w in wakes if str(w).strip()]:
            merged["wake_words"] = list(DEFAULT_CONFIG["wake_words"])
            dirty = True

        # 3. Khôi phục API key / GitHub repo nếu bị trống nhưng có trong secrets_backup.json hoặc config.json cũ
        backup = self._load_secrets_backup()
        for sec_key in PROTECTED_PERSIST_KEYS:
            cur_val = str(merged.get(sec_key, "") or "").strip()
            if not cur_val and backup.get(sec_key):
                merged[sec_key] = backup[sec_key]
                dirty = True

        if any(not str(merged.get(k, "") or "").strip() for k in PROTECTED_PERSIST_KEYS):
            for legacy_path in self._find_legacy_config_candidates():
                try:
                    leg = json.loads(legacy_path.read_text(encoding="utf-8"))
                    if isinstance(leg, dict):
                        for sec_key in PROTECTED_PERSIST_KEYS:
                            if not str(merged.get(sec_key, "") or "").strip():
                                leg_val = str(leg.get(sec_key, "") or "").strip()
                                if leg_val:
                                    merged[sec_key] = leg_val
                                    dirty = True
                except Exception:
                    continue

        return dirty

    def load(self) -> Dict[str, Any]:
        if not self.config_path.exists():
            self._enforce_builtin_invariants(self.data)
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
                repaired = self._enforce_builtin_invariants(merged)
                self.data = merged
                if repaired:
                    self.save()
                else:
                    self._save_secrets_backup()
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[Cảnh báo] Không đọc được config.json ({exc}). Dùng cấu hình mặc định.")
            self.data = copy.deepcopy(DEFAULT_CONFIG)
            self._enforce_builtin_invariants(self.data)
        return self.data

    def save(self) -> None:
        for feat_key in ALWAYS_ON_CORE_FEATURES:
            self.data[feat_key] = True
        wakes = self.data.get("wake_words")
        if not isinstance(wakes, list) or not [str(w).strip() for w in wakes if str(w).strip()]:
            self.data["wake_words"] = list(DEFAULT_CONFIG["wake_words"])
        try:
            _atomic_write_json(self.config_path, self.data)
            self._save_secrets_backup()
        except OSError as exc:
            raise RuntimeError(
                f"Không thể lưu file cấu hình tại '{self.config_path}'. "
                f"Hãy kiểm tra quyền ghi thư mục. Chi tiết: {exc}"
            ) from exc

    def get(self, key: str, default: Any = None) -> Any:
        if key in ALWAYS_ON_CORE_FEATURES:
            return True
        return self.data.get(key, default)

    def set(self, key: str, value: Any, auto_save: bool = True) -> None:
        if key in ALWAYS_ON_CORE_FEATURES:
            value = True
        self.data[key] = value
        if auto_save:
            self.save()
