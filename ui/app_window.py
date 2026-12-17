"""Giao diện Desktop CustomTkinter v6 (Midnight Slate + Indigo/Cyan, Montserrat, Phản hồi âm thanh tức thì)."""

import threading
import time
from datetime import datetime
from typing import Dict, List, Optional

import customtkinter as ctk
from PIL import Image, ImageDraw

try:
    import pystray
except ImportError:
    pystray = None

try:
    import keyboard
except ImportError:
    keyboard = None

from core.brain import AssistantBrain, GEMINI_FALLBACK_MODELS
from core.config_manager import ConfigManager
from core.startup_manager import is_startup_enabled, set_startup_enabled
from core.updater import GitHubUpdater
from core.version import APP_VERSION
from core.voice import AVAILABLE_TTS_VOICES, VoiceEngine
from locales import tr
from ui.font_loader import ensure_montserrat_loaded, ui_font

PALETTE = {
    "bg_root": "#0B0F19",
    "surface": "#111827",
    "surface_alt": "#1E293B",
    "border": "#263244",
    "primary": "#6366F1",
    "primary_hover": "#4F46E5",
    "cyan": "#0EA5E9",
    "cyan_hover": "#0284C7",
    "emerald": "#10B981",
    "emerald_hover": "#059669",
    "rose": "#F43F5E",
    "rose_hover": "#E11D48",
    "amber": "#D97706",
    "amber_hover": "#B45309",
    "text_main": "#F8FAFC",
    "text_muted": "#94A3B8",
}

STT_DISPLAY_TO_CODE: Dict[str, str] = {
    "Song ngữ (Việt + Anh)": "bilingual",
    "Tiếng Việt (vi-VN)": "vi-VN",
    "English (en-US)": "en-US",
}
STT_CODE_TO_DISPLAY: Dict[str, str] = {v: k for k, v in STT_DISPLAY_TO_CODE.items()}

BRAIN_DISPLAY_TO_CODE: Dict[str, str] = {
    "Tự động tiết kiệm API (Offline -> Ollama -> Gemini)": "auto_smart",
    "Chỉ chạy Offline (0 API Key)": "offline_only",
    "Ưu tiên Ollama cục bộ": "ollama_first",
    "Ưu tiên Gemini API": "gemini",
    "OpenAI API": "openai",
}
BRAIN_CODE_TO_DISPLAY: Dict[str, str] = {v: k for k, v in BRAIN_DISPLAY_TO_CODE.items()}

TTS_VOICE_LABEL_TO_ID: Dict[str, str] = {label: vid for vid, label in AVAILABLE_TTS_VOICES}
TTS_VOICE_ID_TO_LABEL: Dict[str, str] = {vid: label for vid, label in AVAILABLE_TTS_VOICES}


def _t(lang: str, key: str, fallback: str = "", **kwargs) -> str:
    try:
        text = tr(lang, key, **kwargs)
    except Exception:
        try:
            text = tr(lang, key)
        except Exception:
            text = ""
    if not text or text == key:
        text = fallback or key
        if kwargs:
            try:
                text = text.format(**kwargs)
            except Exception:
                pass
    return text


def create_tray_icon_image() -> Image.Image:
    img = Image.new("RGBA", (64, 64), (11, 15, 25, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((6, 6, 58, 58), fill=(99, 102, 241, 255), outline=(56, 189, 248, 255), width=3)
    draw.ellipse((21, 21, 43, 43), fill=(248, 250, 252, 255))
    return img


class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, parent: "AssistantApp") -> None:
        super().__init__(parent)
        self.parent = parent
        self.lang = parent.lang
        self.title(_t(self.lang, "settings_title", "Cài đặt EDDIE Assistant"))
        self.geometry("600x760")
        self.configure(fg_color=PALETTE["bg_root"])
        self.grab_set()

        cfg = parent.config
        frame = ctk.CTkScrollableFrame(
            self,
            fg_color=PALETTE["surface"],
            border_width=1,
            border_color=PALETTE["border"],
            corner_radius=12,
        )
        frame.pack(fill="both", expand=True, padx=16, pady=16)

        self.var_lang = ctk.StringVar(value=cfg.get("language", "vi"))
        self.var_stt_label = ctk.StringVar(
            value=STT_CODE_TO_DISPLAY.get(cfg.get("stt_language", "bilingual"), "Song ngữ (Việt + Anh)")
        )
        self.var_tts_lang = ctk.StringVar(value=cfg.get("tts_language", "vi-VN"))
        self.var_tts_voice_label = ctk.StringVar(
            value=TTS_VOICE_ID_TO_LABEL.get(cfg.get("tts_voice", "vi-VN-HoaiMyNeural"), AVAILABLE_TTS_VOICES[0][1])
        )
        self.var_tts_rate = ctk.StringVar(value=cfg.get("tts_rate", "+15%"))
        self.var_instant_ack = ctk.BooleanVar(value=bool(cfg.get("tts_instant_ack", True)))
        self.var_yt_prefer_app = ctk.BooleanVar(value=bool(cfg.get("youtube_prefer_installed_app", True)))
        self.var_reuse_open_win = ctk.BooleanVar(value=bool(cfg.get("reuse_open_app_windows", True)))
        self.var_yt_history = ctk.BooleanVar(value=bool(cfg.get("allow_browser_history_scan", True)))
        self.var_yt_app_win = ctk.BooleanVar(value=bool(cfg.get("youtube_open_in_app_window", True)))
        self.var_screen_assist = ctk.BooleanVar(value=bool(cfg.get("allow_screen_analysis", True)))

        cur_brain = cfg.get("ai_provider", "auto_smart")
        self.var_brain_label = ctk.StringVar(
            value=BRAIN_CODE_TO_DISPLAY.get(
                cur_brain, "Tự động tiết kiệm API (Offline -> Ollama -> Gemini)"
            )
        )
        self.var_gemini_key = ctk.StringVar(value=cfg.get("gemini_api_key", ""))
        self.var_gemini_model = ctk.StringVar(value=cfg.get("gemini_model", "gemini-3.5-flash-lite"))
        self.var_openai_key = ctk.StringVar(value=cfg.get("openai_api_key", ""))
        self.var_openai_model = ctk.StringVar(value=cfg.get("openai_model", "gpt-4o-mini"))
        self.var_ollama_url = ctk.StringVar(value=cfg.get("ollama_url", "http://localhost:11434"))
        self.var_ollama_model = ctk.StringVar(value=cfg.get("ollama_model", "qwen2.5:7b"))

        self.var_github_repo = ctk.StringVar(value=cfg.get("github_repo", ""))
        self.var_auto_update = ctk.BooleanVar(value=bool(cfg.get("auto_check_update", True)))
        self.var_voice_hk = ctk.StringVar(value=cfg.get("voice_hotkey", "ctrl+alt+space"))
        self.var_toggle_hk = ctk.StringVar(value=cfg.get("toggle_hotkey", "ctrl+alt+e"))
        self.var_wake_words = ctk.StringVar(value=", ".join(cfg.get("wake_words", [])))
        self.var_pause = ctk.StringVar(value=str(cfg.get("speech_pause_threshold", 1.3)))

        gemini_choices = list(dict.fromkeys([self.var_gemini_model.get()] + GEMINI_FALLBACK_MODELS))

        self._section_header(frame, "1. Giọng đọc siêu tốc & Nhận diện song ngữ")
        self._add_option(
            frame, "lbl_stt_lang", "Chế độ nhận diện:", self.var_stt_label, list(STT_DISPLAY_TO_CODE.keys())
        )
        self._add_option(frame, "lbl_tts_lang", "Ngôn ngữ đọc phản hồi:", self.var_tts_lang, ["vi-VN", "en-US", "auto"])
        self._add_option(
            frame,
            "lbl_tts_voice",
            "Giọng đọc phản hồi:",
            self.var_tts_voice_label,
            list(TTS_VOICE_LABEL_TO_ID.keys()),
        )
        self._add_option(frame, "lbl_tts_rate", "Tốc độ đọc:", self.var_tts_rate, ["+0%", "+10%", "+15%", "+25%", "+35%"])

        ctk.CTkCheckBox(
            frame,
            text=_t(self.lang, "lbl_tts_instant_ack", "Phát phản hồi âm thanh tức thì ngay khi nhận yêu cầu"),
            variable=self.var_instant_ack,
            font=ui_font(12),
            fg_color=PALETTE["emerald"],
        ).pack(anchor="w", pady=(8, 4))

        ctk.CTkButton(
            frame,
            text=_t(self.lang, "btn_test_voice", "Nghe thử giọng đọc (tức thì)"),
            font=ui_font(12, "bold"),
            fg_color=PALETTE["cyan"],
            hover_color=PALETTE["cyan_hover"],
            corner_radius=8,
            command=self._test_voice,
        ).pack(fill="x", pady=(6, 6))

        self._section_header(frame, "2. Tương tác cửa sổ đang mở, YouTube & Game TFT")
        ctk.CTkCheckBox(
            frame,
            text=_t(self.lang, "lbl_yt_prefer_app", "Ưu tiên mở YouTube bằng phần mềm/shortcut đã cài trên máy"),
            variable=self.var_yt_prefer_app,
            font=ui_font(12, "bold"),
            fg_color=PALETTE["emerald"],
        ).pack(anchor="w", pady=(6, 4))
        ctk.CTkCheckBox(
            frame,
            text=_t(self.lang, "lbl_reuse_open_win", "Tương tác trực tiếp trên phần mềm đang mở (không mở thêm cửa sổ trùng)"),
            variable=self.var_reuse_open_win,
            font=ui_font(12),
            fg_color=PALETTE["primary"],
        ).pack(anchor="w", pady=4)
        ctk.CTkCheckBox(
            frame,
            text=_t(self.lang, "lbl_yt_history", "Tự quét lịch sử xem & danh sách phát YouTube trên trình duyệt"),
            variable=self.var_yt_history,
            font=ui_font(12),
            fg_color=PALETTE["primary"],
        ).pack(anchor="w", pady=4)
        ctk.CTkCheckBox(
            frame,
            text=_t(self.lang, "lbl_yt_app_win", "Nếu chưa cài app YouTube, mở trong cửa sổ ứng dụng riêng (tách khỏi Edge)"),
            variable=self.var_yt_app_win,
            font=ui_font(12),
            fg_color=PALETTE["primary"],
        ).pack(anchor="w", pady=4)
        ctk.CTkCheckBox(
            frame,
            text=_t(self.lang, "lbl_screen_assist", "Cho phép nhìn màn hình khi bạn hỏi gợi ý game / phần mềm (TFT...)"),
            variable=self.var_screen_assist,
            font=ui_font(12),
            fg_color=PALETTE["primary"],
        ).pack(anchor="w", pady=(4, 6))

        self._section_header(frame, "3. Bộ não xử lý & Tiết kiệm API")
        self._add_option(
            frame,
            "lbl_ai_provider",
            "Chế độ bộ não:",
            self.var_brain_label,
            list(BRAIN_DISPLAY_TO_CODE.keys()),
        )
        self._add_entry(frame, "lbl_gemini_key", "Gemini API Key:", self.var_gemini_key, show="*")
        self._add_option(frame, "lbl_gemini_model", "Model Gemini:", self.var_gemini_model, gemini_choices)
        self._add_entry(frame, "lbl_ollama_url", "Địa chỉ Ollama:", self.var_ollama_url)
        self._add_entry(frame, "lbl_ollama_model", "Model Ollama:", self.var_ollama_model)
        self._add_entry(frame, "lbl_openai_key", "OpenAI API Key:", self.var_openai_key, show="*")
        self._add_entry(frame, "lbl_openai_model", "Model OpenAI:", self.var_openai_model)

        self._section_header(frame, "4. Phím tắt, Gọi rảnh tay & Cập nhật GitHub")
        self._add_entry(frame, "lbl_wake_words", "Từ khóa gọi rảnh tay:", self.var_wake_words)
        self._add_entry(frame, "lbl_voice_hotkey", "Phím tắt gọi giọng nói:", self.var_voice_hk)
        self._add_entry(frame, "lbl_toggle_hotkey", "Phím tắt ẩn/hiện cửa sổ:", self.var_toggle_hk)
        self._add_entry(frame, "lbl_pause_sec", "Thời gian ngắt câu (giây):", self.var_pause)
        self._add_entry(frame, "lbl_github_repo", "Kho GitHub cập nhật (owner/repo):", self.var_github_repo)

        ctk.CTkCheckBox(
            frame,
            text=_t(self.lang, "lbl_auto_check_update", "Tự kiểm tra bản cập nhật mới khi mở app"),
            variable=self.var_auto_update,
            font=ui_font(12),
            fg_color=PALETTE["primary"],
        ).pack(anchor="w", pady=(8, 6))

        self._add_option(frame, "lbl_lang", "Ngôn ngữ giao diện:", self.var_lang, ["vi", "en"])

        btn_bar = ctk.CTkFrame(self, fg_color="transparent")
        btn_bar.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(
            btn_bar,
            text=_t(self.lang, "btn_check_update_now", "Kiểm tra & Cập nhật ngay"),
            font=ui_font(12, "bold"),
            fg_color=PALETTE["surface_alt"],
            hover_color="#334155",
            height=38,
            corner_radius=8,
            command=self._save_and_check_update,
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))

        ctk.CTkButton(
            btn_bar,
            text=_t(self.lang, "btn_save", "Lưu cài đặt"),
            font=ui_font(12, "bold"),
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            height=38,
            corner_radius=8,
            command=self._save,
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))

    def _section_header(self, parent, title: str) -> None:
        ctk.CTkLabel(
            parent,
            text=title,
            font=ui_font(13, "bold"),
            text_color="#818CF8",
            anchor="w",
        ).pack(fill="x", pady=(14, 4))

    def _add_entry(self, parent, label_key: str, fallback: str, var: ctk.StringVar, show: str = "") -> None:
        ctk.CTkLabel(
            parent, text=_t(self.lang, label_key, fallback), font=ui_font(12), text_color=PALETTE["text_muted"], anchor="w"
        ).pack(fill="x", pady=(6, 2))
        ctk.CTkEntry(
            parent,
            textvariable=var,
            show=show,
            font=ui_font(12),
            fg_color=PALETTE["bg_root"],
            border_color=PALETTE["border"],
            height=34,
        ).pack(fill="x")

    def _add_option(
        self, parent, label_key: str, fallback: str, var: ctk.StringVar, values: List[str]
    ) -> None:
        ctk.CTkLabel(
            parent, text=_t(self.lang, label_key, fallback), font=ui_font(12), text_color=PALETTE["text_muted"], anchor="w"
        ).pack(fill="x", pady=(6, 2))
        ctk.CTkOptionMenu(
            parent,
            variable=var,
            values=values,
            font=ui_font(12),
            fg_color=PALETTE["bg_root"],
            button_color=PALETTE["primary"],
            button_hover_color=PALETTE["primary_hover"],
            height=34,
        ).pack(fill="x")

    def _test_voice(self) -> None:
        voice_id = TTS_VOICE_LABEL_TO_ID.get(self.var_tts_voice_label.get(), "vi-VN-HoaiMyNeural")
        rate = self.var_tts_rate.get()
        sample_key = "test_voice_sample_en" if voice_id.startswith("en-") else "test_voice_sample_vi"
        self.parent.voice.speak(_t(self.lang, sample_key), voice=voice_id, rate=rate, interrupt=True)

    def _commit_to_config(self) -> None:
        cfg = self.parent.config
        cfg.set("language", self.var_lang.get(), auto_save=False)
        cfg.set("stt_language", STT_DISPLAY_TO_CODE.get(self.var_stt_label.get(), "bilingual"), auto_save=False)
        cfg.set("tts_language", self.var_tts_lang.get(), auto_save=False)
        cfg.set(
            "tts_voice",
            TTS_VOICE_LABEL_TO_ID.get(self.var_tts_voice_label.get(), "vi-VN-HoaiMyNeural"),
            auto_save=False,
        )
        cfg.set("tts_rate", self.var_tts_rate.get(), auto_save=False)
        cfg.set("tts_instant_ack", self.var_instant_ack.get(), auto_save=False)
        cfg.set("youtube_prefer_installed_app", self.var_yt_prefer_app.get(), auto_save=False)
        cfg.set("reuse_open_app_windows", self.var_reuse_open_win.get(), auto_save=False)
        cfg.set("allow_browser_history_scan", self.var_yt_history.get(), auto_save=False)
        cfg.set("youtube_open_in_app_window", self.var_yt_app_win.get(), auto_save=False)
        cfg.set("allow_screen_analysis", self.var_screen_assist.get(), auto_save=False)
        cfg.set("ai_provider", BRAIN_DISPLAY_TO_CODE.get(self.var_brain_label.get(), "auto_smart"), auto_save=False)
        cfg.set("gemini_api_key", self.var_gemini_key.get().strip(), auto_save=False)
        cfg.set("gemini_model", self.var_gemini_model.get().strip(), auto_save=False)
        cfg.set("openai_api_key", self.var_openai_key.get().strip(), auto_save=False)
        cfg.set("openai_model", self.var_openai_model.get().strip(), auto_save=False)
        cfg.set("ollama_url", self.var_ollama_url.get().strip(), auto_save=False)
        cfg.set("ollama_model", self.var_ollama_model.get().strip(), auto_save=False)
        cfg.set("github_repo", self.var_github_repo.get().strip(), auto_save=False)
        cfg.set("auto_check_update", self.var_auto_update.get(), auto_save=False)
        cfg.set("voice_hotkey", self.var_voice_hk.get().strip() or "ctrl+alt+space", auto_save=False)
        cfg.set("toggle_hotkey", self.var_toggle_hk.get().strip() or "ctrl+alt+e", auto_save=False)
        wake_list = [w.strip() for w in self.var_wake_words.get().split(",") if w.strip()]
        cfg.set("wake_words", wake_list or ["eddie"], auto_save=False)
        try:
            pause_val = max(0.8, min(3.5, float(self.var_pause.get().strip())))
        except ValueError:
            pause_val = 1.3
        cfg.set("speech_pause_threshold", pause_val, auto_save=False)
        cfg.save()

    def _save(self) -> None:
        self._commit_to_config()
        self.parent.apply_settings_change()
        self.destroy()

    def _save_and_check_update(self) -> None:
        self._commit_to_config()
        self.parent.apply_settings_change()
        self.destroy()
        self.parent.check_for_updates_interactive(silent_if_latest=False)


class AssistantApp(ctk.CTk):
    """Cửa sổ chính EDDIE Assistant v6."""

    def __init__(
        self,
        config: ConfigManager,
        brain: AssistantBrain,
        voice: VoiceEngine,
        start_minimized: bool = False,
    ) -> None:
        super().__init__()
        ensure_montserrat_loaded()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.config = config
        self.brain = brain
        self.voice = voice
        self.lang = config.get("language", "vi")
        self._busy = False
        self._tray_icon = None
        self._voice_hk_handle = None
        self._toggle_hk_handle = None
        self._last_hk_time = 0.0

        self.configure(fg_color=PALETTE["bg_root"])
        self.title(f"{_t(self.lang, 'app_title', 'EDDIE Assistant')}  •  v{APP_VERSION}")
        self.geometry("920x640")
        self.minsize(780, 540)
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        self.bind("<Escape>", lambda _e: self._on_escape_pressed())

        actual_startup = is_startup_enabled()
        if config.get("run_at_startup") != actual_startup:
            config.set("run_at_startup", actual_startup, auto_save=True)

        self._build_ui()
        self._log_system(
            _t(
                self.lang,
                "welcome_msg",
                "Xin chào! EDDIE v{version} đã sẵn sàng.",
                version=APP_VERSION,
                voice_hk=self.config.get("voice_hotkey", "ctrl+alt+space"),
                toggle_hk=self.config.get("toggle_hotkey", "ctrl+alt+e"),
            )
        )
        self._register_global_hotkeys()
        self._setup_tray()

        if self.config.get("wake_word_enabled", True):
            self.var_wake.set(True)
            self._toggle_wake_word()

        threading.Thread(target=self._startup_background_tasks, daemon=True).start()

        if start_minimized:
            self.after(150, self.hide_to_tray)

    def _effective_voice_and_rate(self) -> tuple[str, str]:
        voice_id = self.config.get("tts_voice", "vi-VN-HoaiMyNeural")
        tts_lang = self.config.get("tts_language", "vi-VN")
        if tts_lang == "en-US" and voice_id.startswith("vi-"):
            voice_id = "en-US-AriaNeural"
        elif tts_lang == "vi-VN" and voice_id.startswith("en-"):
            voice_id = "vi-VN-HoaiMyNeural"
        rate = self.config.get("tts_rate", "+15%")
        return voice_id, rate

    def _prewarm_tts_cache(self) -> None:
        voice_id, rate = self._effective_voice_and_rate()
        phrases = [
            _t("vi", "ack_phrase_vi", "Đã nhận."),
            _t("en", "ack_phrase_en", "Got it."),
            "Tôi đang nghe.",
            _t("vi", "test_voice_sample_vi"),
            _t("en", "test_voice_sample_en"),
        ]
        self.voice.prewarm_phrases(phrases, voice=voice_id, rate=rate)

    def _startup_background_tasks(self) -> None:
        self._prewarm_tts_cache()
        self.voice.calibrate_noise(duration=0.4)
        if self.config.get("auto_check_update", True) and self.config.get("github_repo", "").strip():
            self.after(1500, lambda: self.check_for_updates_interactive(silent_if_latest=True))

    def _build_ui(self) -> None:
        top = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_width=1,
            border_color=PALETTE["border"],
            corner_radius=12,
        )
        top.pack(fill="x", padx=14, pady=(14, 8))

        self.lbl_brand = ctk.CTkLabel(
            top,
            text="EDDIE",
            font=ui_font(16, "bold"),
            text_color="#818CF8",
        )
        self.lbl_brand.pack(side="left", padx=(14, 8), pady=10)

        self.lbl_status = ctk.CTkLabel(
            top,
            text=self._status_text("status_ready"),
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_main"],
        )
        self.lbl_status.pack(side="left", padx=6, pady=10)

        self.btn_tray = ctk.CTkButton(
            top,
            text=_t(self.lang, "btn_tray", "Chạy ngầm"),
            font=ui_font(12, "bold"),
            width=96,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["surface_alt"],
            hover_color="#334155",
            command=self.hide_to_tray,
        )
        self.btn_tray.pack(side="right", padx=(4, 12), pady=8)

        self.btn_settings = ctk.CTkButton(
            top,
            text=_t(self.lang, "btn_settings", "Cài đặt"),
            font=ui_font(12, "bold"),
            width=82,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["surface_alt"],
            hover_color="#334155",
            command=self._open_settings,
        )
        self.btn_settings.pack(side="right", padx=4, pady=8)

        self.btn_update = ctk.CTkButton(
            top,
            text=_t(self.lang, "btn_update", "Cập nhật"),
            font=ui_font(12, "bold"),
            width=86,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["surface_alt"],
            hover_color="#334155",
            command=lambda: self.check_for_updates_interactive(silent_if_latest=False),
        )
        self.btn_update.pack(side="right", padx=4, pady=8)

        self.btn_calibrate = ctk.CTkButton(
            top,
            text=_t(self.lang, "btn_calibrate", "Lọc ồn Mic"),
            font=ui_font(12, "bold"),
            width=95,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["surface_alt"],
            hover_color="#334155",
            command=self._on_calibrate_mic,
        )
        self.btn_calibrate.pack(side="right", padx=4, pady=8)

        self.btn_stop_tts = ctk.CTkButton(
            top,
            text=_t(self.lang, "btn_stop_tts", "Dừng đọc"),
            font=ui_font(12, "bold"),
            width=82,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["amber"],
            hover_color=PALETTE["amber_hover"],
            command=self.voice.stop_speaking,
        )
        self.btn_stop_tts.pack(side="right", padx=4, pady=8)

        self.btn_clear = ctk.CTkButton(
            top,
            text=_t(self.lang, "btn_clear", "Xóa log"),
            font=ui_font(12),
            width=72,
            height=32,
            corner_radius=8,
            fg_color="#1E293B",
            hover_color="#334155",
            text_color=PALETTE["text_muted"],
            command=self._clear_log,
        )
        self.btn_clear.pack(side="right", padx=4, pady=8)

        self.chat_box = ctk.CTkTextbox(
            self,
            font=ui_font(13),
            fg_color="#0F172A",
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            corner_radius=12,
            wrap="word",
        )
        self.chat_box.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.chat_box.configure(state="disabled")

        ctrl_card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_width=1,
            border_color=PALETTE["border"],
            corner_radius=12,
        )
        ctrl_card.pack(fill="x", padx=14, pady=(0, 8))

        row1 = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        row1.pack(fill="x", padx=12, pady=(8, 4))

        self.var_wake = ctk.BooleanVar(value=bool(self.config.get("wake_word_enabled", True)))
        self.var_startup = ctk.BooleanVar(value=bool(self.config.get("run_at_startup", False)))
        self.var_tts = ctk.BooleanVar(value=bool(self.config.get("tts_enabled", True)))
        self.var_silent_bg = ctk.BooleanVar(value=bool(self.config.get("wake_silent_background", True)))
        self.var_dry_run = ctk.BooleanVar(value=bool(self.config.get("dry_run_default", False)))

        self.chk_wake = ctk.CTkCheckBox(
            row1,
            text=_t(self.lang, "chk_wake", "Gọi rảnh tay (EDDIE)"),
            font=ui_font(12, "bold"),
            fg_color=PALETTE["emerald"],
            hover_color=PALETTE["emerald_hover"],
            variable=self.var_wake,
            command=self._toggle_wake_word,
        )
        self.chk_wake.pack(side="left", padx=(0, 14))

        self.chk_startup = ctk.CTkCheckBox(
            row1,
            text=_t(self.lang, "chk_startup", "Khởi động cùng Windows"),
            font=ui_font(12),
            fg_color=PALETTE["primary"],
            variable=self.var_startup,
            command=self._toggle_startup,
        )
        self.chk_startup.pack(side="left", padx=(0, 14))

        self.chk_tts = ctk.CTkCheckBox(
            row1,
            text=_t(self.lang, "chk_tts", "Đọc phản hồi"),
            font=ui_font(12),
            fg_color=PALETTE["primary"],
            variable=self.var_tts,
            command=self._save_quick_toggles,
        )
        self.chk_tts.pack(side="left", padx=(0, 14))

        self.chk_silent_bg = ctk.CTkCheckBox(
            row1,
            text=_t(self.lang, "chk_silent_bg", "Ẩn cửa sổ khi gọi ngầm"),
            font=ui_font(12),
            fg_color=PALETTE["primary"],
            variable=self.var_silent_bg,
            command=self._save_quick_toggles,
        )
        self.chk_silent_bg.pack(side="left", padx=(0, 14))

        self.chk_dry_run = ctk.CTkCheckBox(
            row1,
            text=_t(self.lang, "chk_dry_run", "Chạy thử"),
            font=ui_font(12),
            fg_color=PALETTE["primary"],
            variable=self.var_dry_run,
            command=self._save_quick_toggles,
        )
        self.chk_dry_run.pack(side="left")

        row2 = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        row2.pack(fill="x", padx=12, pady=(2, 8))

        cur_brain = self.config.get("ai_provider", "auto_smart")
        self.var_quick_brain = ctk.StringVar(
            value=BRAIN_CODE_TO_DISPLAY.get(
                cur_brain, "Tự động tiết kiệm API (Offline -> Ollama -> Gemini)"
            )
        )
        self.opt_quick_brain = ctk.CTkOptionMenu(
            row2,
            variable=self.var_quick_brain,
            values=list(BRAIN_DISPLAY_TO_CODE.keys()),
            font=ui_font(12),
            fg_color=PALETTE["bg_root"],
            button_color=PALETTE["primary"],
            button_hover_color=PALETTE["primary_hover"],
            width=360,
            height=30,
            command=self._on_quick_brain_changed,
        )
        self.opt_quick_brain.pack(side="left")

        cur_stt = self.config.get("stt_language", "bilingual")
        self.var_quick_stt = ctk.StringVar(
            value=STT_CODE_TO_DISPLAY.get(cur_stt, "Song ngữ (Việt + Anh)")
        )
        self.opt_quick_stt = ctk.CTkOptionMenu(
            row2,
            variable=self.var_quick_stt,
            values=list(STT_DISPLAY_TO_CODE.keys()),
            font=ui_font(12),
            fg_color=PALETTE["bg_root"],
            button_color=PALETTE["cyan"],
            button_hover_color=PALETTE["cyan_hover"],
            width=190,
            height=30,
            command=self._on_quick_stt_changed,
        )
        self.opt_quick_stt.pack(side="right")

        self.lbl_stt_mode = ctk.CTkLabel(
            row2,
            text=_t(self.lang, "lbl_stt_mode", "Ngôn ngữ nghe:"),
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
        )
        self.lbl_stt_mode.pack(side="right", padx=(0, 8))

        self.progress = ctk.CTkProgressBar(
            self,
            mode="indeterminate",
            height=3,
            progress_color=PALETTE["primary"],
            fg_color=PALETTE["surface"],
        )
        self.progress.pack(fill="x", padx=14, pady=(0, 8))
        self.progress.set(0)

        bottom = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_width=1,
            border_color=PALETTE["border"],
            corner_radius=12,
        )
        bottom.pack(fill="x", padx=14, pady=(0, 14))

        self.entry_cmd = ctk.CTkEntry(
            bottom,
            placeholder_text=_t(self.lang, "input_placeholder"),
            height=42,
            font=ui_font(13),
            fg_color=PALETTE["bg_root"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            corner_radius=8,
        )
        self.entry_cmd.pack(side="left", fill="x", expand=True, padx=(10, 8), pady=10)
        self.entry_cmd.bind("<Return>", lambda _e: self._on_submit())

        self.btn_mic = ctk.CTkButton(
            bottom,
            text=_t(self.lang, "btn_mic", "Nói"),
            font=ui_font(13, "bold"),
            width=110,
            height=42,
            corner_radius=8,
            fg_color=PALETTE["cyan"],
            hover_color=PALETTE["cyan_hover"],
            command=self._on_mic_or_stop_clicked,
        )
        self.btn_mic.pack(side="left", padx=4, pady=10)

        self.btn_cancel_mic = ctk.CTkButton(
            bottom,
            text=_t(self.lang, "btn_cancel_mic", "Hủy"),
            font=ui_font(13, "bold"),
            width=76,
            height=42,
            corner_radius=8,
            fg_color=PALETTE["rose"],
            hover_color=PALETTE["rose_hover"],
            command=self._on_cancel_mic_clicked,
        )

        self.btn_send = ctk.CTkButton(
            bottom,
            text=_t(self.lang, "btn_send", "Thực thi"),
            font=ui_font(13, "bold"),
            width=105,
            height=42,
            corner_radius=8,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            command=self._on_submit,
        )
        self.btn_send.pack(side="left", padx=(4, 10), pady=10)

    def _default_idle_status_key(self) -> str:
        return "status_wake_ready" if self.var_wake.get() else "status_ready"

    def _status_text(self, status_key: str) -> str:
        hk = self.config.get("voice_hotkey", "ctrl+alt+space")
        fallbacks = {
            "status_ready": f"Sẵn sàng • {hk}",
            "status_wake_ready": f"Đang nghe gọi rảnh tay (EDDIE) • {hk}",
            "status_listening": f"Đang nghe lệnh... (bấm 'Dừng & Gửi' hoặc {hk})",
            "status_processing": "Đang xử lý yêu cầu...",
            "status_calibrating": "Đang đo tiếng ồn phòng (giữ yên 1 giây)...",
        }
        return f"●  {_t(self.lang, status_key, fallbacks.get(status_key, status_key), voice_hk=hk)}"

    def _set_listening_ui(self, active: bool) -> None:
        if active:
            self.btn_mic.configure(
                text=_t(self.lang, "btn_stop_mic", "Dừng & Gửi"),
                fg_color=PALETTE["emerald"],
                hover_color=PALETTE["emerald_hover"],
                state="normal",
            )
            self.btn_cancel_mic.pack(side="left", padx=4, pady=10, before=self.btn_send)
            self.btn_send.configure(state="disabled")
            self.btn_calibrate.configure(state="disabled")
            self.lbl_status.configure(text=self._status_text("status_listening"), text_color="#34D399")
            self.progress.start()
        else:
            self.btn_mic.configure(
                text=_t(self.lang, "btn_mic", "Nói"),
                fg_color=PALETTE["cyan"],
                hover_color=PALETTE["cyan_hover"],
                state="normal",
            )
            self.btn_cancel_mic.pack_forget()
            self.btn_send.configure(state="normal")
            self.btn_calibrate.configure(state="normal")
            self.lbl_status.configure(
                text=self._status_text(self._default_idle_status_key()), text_color=PALETTE["text_main"]
            )
            self.progress.stop()
            self.progress.set(0)

    def _set_busy(self, busy: bool, status_key: Optional[str] = None) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        key = status_key or ("status_processing" if busy else self._default_idle_status_key())
        try:
            self.btn_send.configure(state=state)
            self.btn_mic.configure(state=state)
            self.btn_calibrate.configure(state=state)
            self.lbl_status.configure(
                text=self._status_text(key),
                text_color="#38BDF8" if busy else PALETTE["text_main"],
            )
            if busy:
                self.progress.start()
            else:
                self.progress.stop()
                self.progress.set(0)
        except Exception:
            pass

    def _append_log(self, sender: str, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", f"[{stamp}] {sender}\n{text}\n\n")
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

    def _log_system(self, text: str) -> None:
        self._append_log("Hệ thống" if self.lang == "vi" else "System", text)

    def _clear_log(self) -> None:
        self.chat_box.configure(state="normal")
        self.chat_box.delete("1.0", "end")
        self.chat_box.configure(state="disabled")

    def _notify_tray(self, title: str, message: str) -> None:
        if self._tray_icon is not None and self.state() == "withdrawn":
            try:
                short = message.replace("\n", " ")[:180]
                self._tray_icon.notify(short, title)
            except Exception:
                pass

    def _speak_reply(self, result: str) -> None:
        if not self.var_tts.get():
            return
        voice_id, rate = self._effective_voice_and_rate()
        self.voice.speak(result, voice=voice_id, rate=rate, interrupt=True)

    def _play_instant_ack(self) -> None:
        if not self.config.get("tts_instant_ack", True):
            return
        voice_id, rate = self._effective_voice_and_rate()
        ack_phrase = _t(self.lang, "ack_phrase_en", "Got it.") if voice_id.startswith("en-") else _t(self.lang, "ack_phrase_vi", "Đã nhận.")
        if not self.var_tts.get():
            ack_phrase = ""
        self.voice.play_instant_ack(phrase=ack_phrase, voice=voice_id, rate=rate)

    def _on_submit(
        self,
        command_override: Optional[str] = None,
        from_voice: bool = False,
        from_bg_trigger: bool = False,
    ) -> None:
        if self._busy:
            return
        cmd = (command_override if command_override is not None else self.entry_cmd.get()).strip()
        if not cmd:
            return
        if command_override is None:
            self.entry_cmd.delete(0, "end")

        # Phản hồi âm thanh NGAY LẬP TỨC khi ghi nhận yêu cầu!
        self._play_instant_ack()

        sender_key = "user_voice_prefix" if from_voice else "user_prefix"
        sender_fb = "Bạn (giọng nói)" if from_voice else "Bạn"
        self._append_log(_t(self.lang, sender_key, sender_fb), cmd)
        self._set_busy(True, "status_processing")
        dry_run = self.var_dry_run.get()

        def worker() -> None:
            try:
                result = self.brain.process(cmd, dry_run=dry_run)
            except Exception as exc:
                result = f"Đã xảy ra lỗi không mong muốn: {exc}"
            self.after(0, lambda: self._finish_command(result, from_bg_trigger=from_bg_trigger))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_command(self, result: str, from_bg_trigger: bool = False) -> None:
        try:
            self._append_log(_t(self.lang, "bot_prefix", "EDDIE"), result)
            if from_bg_trigger:
                self._notify_tray("EDDIE", result)
            self._speak_reply(result)
        finally:
            self._set_busy(False)

    def _on_mic_or_stop_clicked(self) -> None:
        if self.voice.is_listening:
            self.voice.stop_listening_and_process()
            return
        self._start_listening(triggered_by_hotkey=False)

    def _on_cancel_mic_clicked(self) -> None:
        if self.voice.is_listening:
            self.voice.cancel_listening()

    def _on_escape_pressed(self) -> None:
        if self.voice.is_listening:
            self.voice.cancel_listening()

    def _start_listening(self, triggered_by_hotkey: bool = False) -> None:
        if self._busy or self.voice.is_listening:
            return

        self.voice.stop_speaking()
        is_hidden = self.state() == "withdrawn"
        if triggered_by_hotkey and is_hidden and not self.var_silent_bg.get():
            self.show_window()

        self._set_listening_ui(True)
        if is_hidden:
            self._notify_tray("EDDIE", self._status_text("status_listening"))

        stt_mode = self.config.get("stt_language", "bilingual")
        pause_sec = float(self.config.get("speech_pause_threshold", 1.3))
        phrase_lim = float(self.config.get("speech_phrase_limit", 25))

        def worker() -> None:
            try:
                ok, text = self.voice.listen_once(
                    stt_mode=stt_mode,
                    timeout=7.0,
                    phrase_limit=phrase_lim,
                    pause_threshold=pause_sec,
                    beep=True,
                )
            except Exception as exc:
                ok, text = False, f"Lỗi khi thu âm: {exc}"
            self.after(0, lambda: self._after_listen(ok, text, from_bg_trigger=is_hidden))

        threading.Thread(target=worker, daemon=True).start()

    def _after_listen(self, ok: bool, text: str, from_bg_trigger: bool = False) -> None:
        self._set_listening_ui(False)
        if ok:
            self._on_submit(command_override=text, from_voice=True, from_bg_trigger=from_bg_trigger)
        elif text == "CANCELLED":
            self._log_system(_t(self.lang, "listen_cancelled", "Đã hủy thu âm."))
        else:
            self._log_system(text)
            if from_bg_trigger:
                self._notify_tray("EDDIE", text)

    def _toggle_wake_word(self) -> None:
        enabled = self.var_wake.get()
        self.config.set("wake_word_enabled", enabled, auto_save=True)
        if enabled:
            self.lbl_status.configure(text=self._status_text("status_wake_ready"))
            self.voice.start_wake_word(
                wake_words=self.config.get("wake_words", ["eddie"]),
                stt_mode=self.config.get("stt_language", "bilingual"),
                on_detected=lambda cmd: self.after(0, lambda: self._on_wake_detected(cmd)),
                on_prompt_command=lambda: self.after(0, self._on_wake_prompt_only),
                on_error=lambda err: self.after(0, lambda: self._log_system(err)),
            )
        else:
            self.voice.stop_wake_word()
            self.lbl_status.configure(text=self._status_text("status_ready"))

    def _on_wake_prompt_only(self) -> None:
        msg = "Tôi đang nghe." if self.lang == "vi" else "Listening."
        self._notify_tray("EDDIE", msg)
        self._speak_reply(msg)

    def _on_wake_detected(self, cmd: str) -> None:
        is_hidden = self.state() == "withdrawn"
        if is_hidden and not self.var_silent_bg.get():
            self.show_window()
        self._on_submit(command_override=cmd, from_voice=True, from_bg_trigger=is_hidden)

    def _toggle_startup(self) -> None:
        want_enable = self.var_startup.get()
        ok, msg = set_startup_enabled(want_enable)
        if not ok:
            self.var_startup.set(is_startup_enabled())
        self.config.set("run_at_startup", self.var_startup.get(), auto_save=True)
        self._log_system(msg)

    def check_for_updates_interactive(self, silent_if_latest: bool = False) -> None:
        repo = self.config.get("github_repo", "").strip()
        updater = GitHubUpdater(repo=repo, current_version=APP_VERSION)
        if not silent_if_latest:
            self._log_system(f"Đang kiểm tra bản cập nhật mới từ GitHub ({repo or 'chưa nhập repo'})...")

        def worker() -> None:
            info = updater.check_latest()
            self.after(0, lambda: self._handle_update_check_result(updater, info, silent_if_latest))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_update_check_result(
        self, updater: GitHubUpdater, info: Dict, silent_if_latest: bool
    ) -> None:
        if not info.get("ok"):
            if not silent_if_latest:
                self._log_system(str(info.get("error", "Không kiểm tra được cập nhật.")))
            return

        if not info.get("has_update"):
            if not silent_if_latest:
                self._log_system(f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION}).")
            return

        latest = info.get("latest_version", "")
        notes = info.get("release_notes", "") or "Cải tiến hiệu năng và tính năng mới."
        dl_url = info.get("download_url", "")
        asset_name = info.get("asset_name", "")
        is_installer = bool(info.get("is_installer", False))

        self._log_system(f"Phát hiện phiên bản mới {latest} (hiện tại: v{APP_VERSION})!\nGhi chú: {notes[:300]}")
        self._notify_tray("EDDIE — Có bản cập nhật mới", f"Phiên bản {latest} đã sẵn sàng!")

        if not dl_url:
            self._log_system(
                f"Bản phát hành {latest} chưa đính kèm file cài đặt .exe. "
                f"Bạn có thể tải thủ công tại: {info.get('html_url', '')}"
            )
            return

        self._show_update_dialog(updater, latest, notes, dl_url, asset_name, is_installer)

    def _show_update_dialog(
        self,
        updater: GitHubUpdater,
        latest: str,
        notes: str,
        dl_url: str,
        asset_name: str,
        is_installer: bool,
    ) -> None:
        dlg = ctk.CTkToplevel(self)
        dlg.title("Cập nhật phần mềm EDDIE")
        dlg.geometry("460x300")
        dlg.configure(fg_color=PALETTE["bg_root"])
        dlg.grab_set()

        ctk.CTkLabel(
            dlg,
            text=f"Phiên bản mới {latest} đã sẵn sàng!",
            font=ui_font(15, "bold"),
            text_color="#818CF8",
        ).pack(pady=(16, 6))

        box = ctk.CTkTextbox(
            dlg,
            height=130,
            font=ui_font(12),
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
        )
        box.pack(fill="x", padx=16, pady=6)
        box.insert("1.0", notes)
        box.configure(state="disabled")

        lbl_prog = ctk.CTkLabel(
            dlg, text="Mọi cài đặt, API Key và Plugin sẽ được giữ nguyên.", font=ui_font(11), text_color=PALETTE["text_muted"]
        )
        lbl_prog.pack(pady=4)

        btn_now = ctk.CTkButton(
            dlg,
            text="Cài đặt bản cập nhật ngay",
            font=ui_font(13, "bold"),
            fg_color=PALETTE["emerald"],
            hover_color=PALETTE["emerald_hover"],
            height=38,
        )
        btn_now.pack(pady=(6, 14), padx=16, fill="x")

        def start_dl() -> None:
            btn_now.configure(state="disabled", text="Đang tải & cập nhật...")

            def dl_worker() -> None:
                ok, msg = updater.download_and_apply(
                    dl_url,
                    asset_name,
                    is_installer,
                    on_progress=lambda st: self.after(0, lambda: lbl_prog.configure(text=st)),
                )
                self.after(0, lambda: finish_dl(ok, msg))

            def finish_dl(ok: bool, msg: str) -> None:
                lbl_prog.configure(text=msg)
                self._log_system(msg)
                if ok:
                    self.after(1200, self.quit_app)
                else:
                    btn_now.configure(state="normal", text="Thử lại")

            threading.Thread(target=dl_worker, daemon=True).start()

        btn_now.configure(command=start_dl)

    def _on_calibrate_mic(self) -> None:
        if self._busy or self.voice.is_listening:
            return
        self._set_busy(True, "status_calibrating")

        def worker() -> None:
            ok, val = self.voice.calibrate_noise(duration=0.8)
            msg = (
                _t(self.lang, "calibrated_ok", f"Đã lọc ồn Mic (ngưỡng: {val}).", threshold=val)
                if ok
                else "Không mở được micro để lọc ồn. Kiểm tra micro hoặc PyAudio."
            )
            self.after(0, lambda: self._after_calibrate(msg))

        threading.Thread(target=worker, daemon=True).start()

    def _after_calibrate(self, msg: str) -> None:
        try:
            self._log_system(msg)
        finally:
            self._set_busy(False)

    def _on_quick_stt_changed(self, chosen_label: str) -> None:
        code = STT_DISPLAY_TO_CODE.get(chosen_label, "bilingual")
        self.config.set("stt_language", code, auto_save=True)
        if self.var_wake.get():
            self._toggle_wake_word()

    def _on_quick_brain_changed(self, chosen_label: str) -> None:
        code = BRAIN_DISPLAY_TO_CODE.get(chosen_label, "auto_smart")
        self.config.set("ai_provider", code, auto_save=True)

    def _save_quick_toggles(self) -> None:
        self.config.set("dry_run_default", self.var_dry_run.get(), auto_save=False)
        self.config.set("tts_enabled", self.var_tts.get(), auto_save=False)
        self.config.set("wake_silent_background", self.var_silent_bg.get(), auto_save=True)

    def _open_settings(self) -> None:
        SettingsDialog(self)

    def apply_settings_change(self) -> None:
        self.lang = self.config.get("language", "vi")
        self.title(f"{_t(self.lang, 'app_title', 'EDDIE Assistant')}  •  v{APP_VERSION}")
        self.btn_send.configure(text=_t(self.lang, "btn_send", "Thực thi"))
        self.btn_mic.configure(text=_t(self.lang, "btn_mic", "Nói"))
        self.btn_cancel_mic.configure(text=_t(self.lang, "btn_cancel_mic", "Hủy"))
        self.btn_stop_tts.configure(text=_t(self.lang, "btn_stop_tts", "Dừng đọc"))
        self.btn_calibrate.configure(text=_t(self.lang, "btn_calibrate", "Lọc ồn Mic"))
        self.btn_update.configure(text=_t(self.lang, "btn_update", "Cập nhật"))
        self.btn_settings.configure(text=_t(self.lang, "btn_settings", "Cài đặt"))
        self.btn_tray.configure(text=_t(self.lang, "btn_tray", "Chạy ngầm"))
        self.btn_clear.configure(text=_t(self.lang, "btn_clear", "Xóa log"))
        self.chk_wake.configure(text=_t(self.lang, "chk_wake", "Gọi rảnh tay (EDDIE)"))
        self.chk_startup.configure(text=_t(self.lang, "chk_startup", "Khởi động cùng Windows"))
        self.chk_dry_run.configure(text=_t(self.lang, "chk_dry_run", "Chạy thử"))
        self.chk_tts.configure(text=_t(self.lang, "chk_tts", "Đọc phản hồi"))
        self.chk_silent_bg.configure(text=_t(self.lang, "chk_silent_bg", "Ẩn cửa sổ khi gọi ngầm"))
        self.lbl_stt_mode.configure(text=_t(self.lang, "lbl_stt_mode", "Ngôn ngữ nghe:"))

        self.var_quick_stt.set(STT_CODE_TO_DISPLAY.get(self.config.get("stt_language", "bilingual"), "Song ngữ (Việt + Anh)"))
        self.var_quick_brain.set(
            BRAIN_CODE_TO_DISPLAY.get(
                self.config.get("ai_provider", "auto_smart"),
                "Tự động tiết kiệm API (Offline -> Ollama -> Gemini)",
            )
        )
        self.entry_cmd.configure(placeholder_text=_t(self.lang, "input_placeholder"))
        self._register_global_hotkeys()
        self._prewarm_tts_cache()
        if self.var_wake.get():
            self._toggle_wake_word()
        else:
            self.lbl_status.configure(text=self._status_text("status_ready"))
        self._log_system(_t(self.lang, "saved_ok", "Đã lưu cài đặt thành công."))

    def _on_voice_hotkey_pressed(self) -> None:
        now = time.time()
        if now - self._last_hk_time < 0.45:
            return
        self._last_hk_time = now
        if self.voice.is_listening:
            self.voice.stop_listening_and_process()
        else:
            self.after(0, lambda: self._start_listening(triggered_by_hotkey=True))

    def _register_global_hotkeys(self) -> None:
        if keyboard is None:
            return

        for handle in (self._voice_hk_handle, self._toggle_hk_handle):
            if handle is not None:
                try:
                    keyboard.remove_hotkey(handle)
                except Exception:
                    pass
        self._voice_hk_handle = None
        self._toggle_hk_handle = None

        voice_hk = self.config.get("voice_hotkey", "ctrl+alt+space")
        toggle_hk = self.config.get("toggle_hotkey", "ctrl+alt+e")

        try:
            self._voice_hk_handle = keyboard.add_hotkey(voice_hk, self._on_voice_hotkey_pressed)
            self._log_system(_t(self.lang, "hotkey_voice_active", f"Phím tắt giọng nói: {voice_hk}", hotkey=voice_hk))
        except Exception:
            self._log_system(_t(self.lang, "hotkey_error", f"Lỗi phím tắt: {voice_hk}", hotkey=voice_hk))

        if toggle_hk and toggle_hk.lower() != voice_hk.lower():
            try:
                self._toggle_hk_handle = keyboard.add_hotkey(toggle_hk, lambda: self.after(0, self.toggle_window))
                self._log_system(_t(self.lang, "hotkey_toggle_active", f"Phím tắt cửa sổ: {toggle_hk}", hotkey=toggle_hk))
            except Exception:
                self._log_system(_t(self.lang, "hotkey_error", f"Lỗi phím tắt: {toggle_hk}", hotkey=toggle_hk))

    def _setup_tray(self) -> None:
        if pystray is None:
            return
        menu = pystray.Menu(
            pystray.MenuItem(
                _t(self.lang, "tray_listen", "Ra lệnh giọng nói ngay"),
                lambda _i, _it: self.after(0, lambda: self._start_listening(True)),
            ),
            pystray.MenuItem(_t(self.lang, "tray_show", "Mở trợ lý EDDIE"), lambda _i, _it: self.after(0, self.show_window)),
            pystray.MenuItem(
                _t(self.lang, "tray_update", "Kiểm tra cập nhật"),
                lambda _i, _it: self.after(0, lambda: self.check_for_updates_interactive(False)),
            ),
            pystray.MenuItem(_t(self.lang, "tray_quit", "Thoát hoàn toàn"), lambda _i, _it: self.after(0, self.quit_app)),
        )
        self._tray_icon = pystray.Icon("EDDIE", create_tray_icon_image(), f"EDDIE Assistant v{APP_VERSION}", menu)
        threading.Thread(target=self._tray_icon.run, daemon=True).start()

    def toggle_window(self) -> None:
        if self.state() == "withdrawn":
            self.show_window()
        else:
            self.hide_to_tray()

    def show_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()
        self.entry_cmd.focus_set()

    def hide_to_tray(self) -> None:
        if self._tray_icon is not None:
            self.withdraw()
            hk = self.config.get("voice_hotkey", "ctrl+alt+space")
            self._notify_tray(
                "EDDIE",
                _t(self.lang, "tray_hidden", f"EDDIE đang chạy ngầm. Nói 'EDDIE, <lệnh>' hoặc bấm {hk}.", voice_hk=hk),
            )
        else:
            self.quit_app()

    def quit_app(self) -> None:
        self.voice.stop_wake_word()
        self.voice.cancel_listening()
        self.voice.stop_speaking()
        self._save_quick_toggles()
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        self.destroy()
