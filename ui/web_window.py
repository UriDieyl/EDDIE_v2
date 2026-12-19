"""Cửa sổ Desktop hiện đại bằng PyWebView (Edge WebView2) kết nối trực tiếp tới toàn bộ lõi Python của EDDIE.
Hỗ trợ:
- Giao diện Dark Navy + Electric Blue + Gradient Tím + Glassmorphism + 3D Holographic AI Orb.
- Thu gọn/mở rộng thanh bên mượt mà, thu gọn xuống System Tray, Phím tắt toàn cục, Gọi rảnh tay EDDIE.
- Tất cả thuộc tính nội bộ đều có tiền tố '_' để pywebview chỉ serialize các hàm API công khai.
"""

from datetime import datetime
import ctypes
from ctypes import wintypes
import json
import os
import threading
import webbrowser
import time
from typing import Any, Dict, List, Optional

from PIL import Image, ImageDraw
import psutil

try:
    import webview
except ImportError:
    webview = None

try:
    import pystray
except ImportError:
    pystray = None

try:
    import keyboard
except ImportError:
    keyboard = None

from core.audio_devices import list_audio_devices
from core.brain import AssistantBrain
from core.config_manager import ConfigManager, get_resource_path
from core.history_manager import HistoryManager
from core.startup_manager import is_startup_enabled, set_startup_enabled
from core.memory_optimizer import apply_webview2_memory_flags, trim_process_memory
from core.system_monitor import SystemHardwareMonitor
from core.window_controller import enable_taskbar_minimize_style, ensure_not_topmost, get_monitor_info_for_hwnd, get_window_placement_info, rect_center_in_rect
from core.updater import GitHubUpdater
from core.version import APP_VERSION
from core.voice import AVAILABLE_TTS_VOICES, VoiceEngine
from locales import tr



class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def get_monitor_work_area_for_hwnd(hwnd: int) -> Optional[tuple[int, int, int, int]]:
    if os.name != "nt":
        return None
    try:
        user32 = ctypes.windll.user32
        MONITOR_DEFAULTTONEAREST = 2
        if hwnd:
            hmon = user32.MonitorFromWindow(int(hwnd), MONITOR_DEFAULTTONEAREST)
            if hmon:
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    r = mi.rcWork
                    return (int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top))
        SPI_GETWORKAREA = 0x0030
        rect = _RECT()
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            return (int(rect.left), int(rect.top), int(rect.right - rect.left), int(rect.bottom - rect.top))
    except Exception:
        pass
    return None


def create_tray_icon_image() -> Image.Image:
    icon_png = get_resource_path("assets/icons/eddie.png")
    if icon_png.exists():
        try:
            return Image.open(icon_png).convert("RGBA").resize((64, 64))
        except Exception:
            pass
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.polygon([(32, 3), (58, 18), (58, 46), (32, 61), (6, 46), (6, 18)], fill=(12, 22, 54, 255), outline=(34, 211, 238, 255))
    draw.rectangle([20, 18, 26, 46], fill=(165, 243, 252, 255))
    draw.rectangle([20, 18, 44, 24], fill=(165, 243, 252, 255))
    draw.rectangle([20, 29, 40, 35], fill=(165, 243, 252, 255))
    draw.rectangle([20, 40, 44, 46], fill=(165, 243, 252, 255))
    return img


class EddieWebBridge:
    """Cầu nối JS <-> Python an toàn luồng cho giao diện EDDIE v7."""

    def __init__(
        self,
        config: ConfigManager,
        brain: AssistantBrain,
        voice: VoiceEngine,
        history: HistoryManager,
        start_minimized: bool = False,
    ) -> None:
        self._config = config
        self._brain = brain
        self._voice = voice
        self._history = history
        self._start_minimized = start_minimized

        self._window = None
        self._tray_icon = None
        self._voice_hk_handle = None
        self._toggle_hk_handle = None
        self._last_hk_time = 0.0
        self._busy = False
        self._is_hidden = False
        self._is_maximized = False
        self._normal_rect: Optional[tuple[int, int, int, int]] = None
        self._normal_monitor: Optional[int] = None
        self._saved_min_placement: Optional[Dict[str, Any]] = None
        self._hwnd: int = 0
        self._index_uri: str = ""
        self._is_hibernated: bool = False
        self._hibernate_timer: Optional[threading.Timer] = None
        self._cached_chat_messages: List[Dict[str, Any]] = []
        self._stop_metrics = threading.Event()
        self._hw_monitor = SystemHardwareMonitor()
        self._mic_calibrated_label = "Mic: Siêu nhạy"
        self._apply_voice_config_to_engine()
        self._voice.set_web_audio_player(self._play_tts_in_webview)
        if hasattr(self._brain.executor, 'set_eddie_hwnd_getter'):
            self._brain.executor.set_eddie_hwnd_getter(self._resolve_own_hwnd)

        # Đồng bộ trạng thái Startup thực tế với Windows Registry
        actual_startup = is_startup_enabled()
        if config.get("run_at_startup") != actual_startup:
            config.set("run_at_startup", actual_startup, auto_save=True)

    # ------------------------------------------------------------------
    # Internal helpers (prefixed with _ so pywebview ignores them)
    # ------------------------------------------------------------------
    def _attach_window(self, window: Any, index_uri: str = '') -> None:
        self._window = window
        if index_uri:
            self._index_uri = index_uri

    def _resolve_own_hwnd(self) -> int:
        if os.name != "nt":
            return 0
        user32 = ctypes.windll.user32
        if self._hwnd and user32.IsWindow(self._hwnd):
            return self._hwnd
        title = f"EDDIE — v{APP_VERSION}"
        hwnd = int(user32.FindWindowW(None, title) or 0)
        if not hwnd:
            own_pid = os.getpid()
            found = [0]
            WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

            def _cb(h: int, _lp: int) -> bool:
                if not user32.IsWindowVisible(h):
                    return True
                pid = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                if pid.value == own_pid and user32.GetWindowTextLengthW(h) > 0:
                    found[0] = int(h)
                    return False
                return True

            try:
                user32.EnumWindows(WNDENUMPROC(_cb), 0)
            except Exception:
                pass
            hwnd = found[0]
        self._hwnd = hwnd
        return hwnd

    def _eval_js(self, js_code: str) -> None:
        if self._window is None:
            return
        try:
            self._window.evaluate_js(js_code)
        except Exception:
            pass

    def _apply_voice_config_to_engine(self) -> None:
        self._voice.set_audio_devices(
            input_device_name=str(self._config.get("audio_input_device", "")),
            output_device_name=str(self._config.get("audio_output_device", "")),
        )
        self._voice.set_mic_options(
            sensitivity=str(self._config.get("mic_sensitivity", "high")),
            auto_gain=bool(self._config.get("mic_auto_gain", True)),
            gain_percent=int(self._config.get("mic_gain_percent", 180)),
            auto_sensitivity=bool(self._config.get("mic_auto_sensitivity", True)),
            manual_threshold=float(self._config.get("mic_manual_threshold", 42)),
            sound_chime_enabled=bool(self._config.get("sound_chime_enabled", True)),
            speaker_aec_enabled=bool(self._config.get("speaker_aec_enabled", True)),
            speaker_aec_strength=int(self._config.get("speaker_aec_strength", 85)),
        )

    def _play_tts_in_webview(self, mp3_b64: str, output_device_name: str) -> bool:
        if self._window is None or self._is_hidden:
            return False
        try:
            payload = json.dumps({"b64": mp3_b64, "device_name": output_device_name}, ensure_ascii=False)
            self._eval_js(f"window.eddiePlayTtsAudio && window.eddiePlayTtsAudio({payload})")
            return True
        except Exception:
            return False

    def _push_audio_level(self, level: float) -> None:
        val = round(max(0.0, min(1.0, float(level))), 3)
        self._eval_js(f"window.eddieOnAudioLevel && window.eddieOnAudioLevel({val})")

    def _push_mic_test_level(self, data: Dict[str, Any]) -> None:
        encoded = json.dumps(data, ensure_ascii=False)
        self._eval_js(f"window.eddieOnMicTestLevel && window.eddieOnMicTestLevel({encoded})")

    def _push_status(self, mode: str, voice_text: str, sys_text: str) -> None:
        payload = json.dumps({"mode": mode, "voice_text": voice_text, "sys_text": sys_text}, ensure_ascii=False)
        self._eval_js(f"window.eddieOnStatus && window.eddieOnStatus({payload})")

    def _push_message(
        self,
        sender: str,
        label: str,
        text: str,
        include_recent: bool = False,
        intent: str = "action",
        sources: Optional[List[Dict[str, str]]] = None,
        query: str = "",
    ) -> None:
        payload: Dict[str, Any] = {
            "sender": sender,
            "label": label,
            "text": text,
            "intent": intent,
            "sources": sources or [],
            "query": query,
            "time": datetime.now().strftime("%H:%M:%S"),
        }
        if include_recent:
            payload["history_recent"] = self._history.get_recent(3)
        self._cached_chat_messages.append(dict(payload))
        if len(self._cached_chat_messages) > 40:
            self._cached_chat_messages = self._cached_chat_messages[-40:]
        if not self._is_hibernated:
            encoded = json.dumps(payload, ensure_ascii=False)
            self._eval_js(f"window.eddieOnMessage && window.eddieOnMessage({encoded})")

    def _push_metrics(self, snapshot: Dict[str, Any]) -> None:
        if self._is_hibernated:
            return
        data = dict(snapshot)
        data["mic_text"] = self._mic_calibrated_label
        payload = json.dumps(data, ensure_ascii=False)
        self._eval_js(f"window.eddieOnMetrics && window.eddieOnMetrics({payload})")

    def _notify_tray(self, title: str, message: str) -> None:
        if self._tray_icon is not None and self._is_hidden:
            try:
                short = message.replace("\n", " ")[:180]
                self._tray_icon.notify(short, title)
            except Exception:
                pass

    def _effective_voice_and_rate(self) -> tuple[str, str]:
        voice_id = self._config.get("tts_voice", "vi-VN-HoaiMyNeural")
        tts_lang = self._config.get("tts_language", "vi-VN")
        if tts_lang == "en-US" and voice_id.startswith("vi-"):
            voice_id = "en-US-AriaNeural"
        elif tts_lang == "vi-VN" and voice_id.startswith("en-"):
            voice_id = "vi-VN-HoaiMyNeural"
        rate = self._config.get("tts_rate", "+15%")
        return voice_id, rate

    def _speak_reply(self, text: str) -> None:
        if not self._config.get("tts_enabled", True):
            return
        voice_id, rate = self._effective_voice_and_rate()
        self._voice.speak(text, voice=voice_id, rate=rate, interrupt=True)

    def _play_instant_ack(self) -> None:
        if not self._config.get("tts_instant_ack", True):
            return
        voice_id, rate = self._effective_voice_and_rate()
        lang = self._config.get("language", "vi")
        phrase = tr(lang, "ack_phrase_en", "Got it.") if voice_id.startswith("en-") else tr(lang, "ack_phrase_vi", "Đã nhận.")
        if not self._config.get("tts_enabled", True):
            phrase = ""
        self._voice.play_instant_ack(phrase=phrase, voice=voice_id, rate=rate)

    def _prewarm_tts_cache(self) -> None:
        voice_id, rate = self._effective_voice_and_rate()
        phrases = [
            "Đã nhận.",
            "Got it.",
            "Tôi đang nghe.",
            tr("vi", "test_voice_sample_vi"),
            tr("en", "test_voice_sample_en"),
        ]
        self._voice.prewarm_phrases(phrases, voice=voice_id, rate=rate)

    def _idle_status(self) -> None:
        hk = self._config.get("voice_hotkey", "ctrl+alt+space")
        if self._config.get("wake_word_enabled", True):
            self._push_status("idle", f"Hãy nói 'EDDIE, <lệnh>' hoặc bấm {hk}...", "Hệ thống: Sẵn sàng")
        else:
            self._push_status("idle", f"Hãy nói một câu lệnh ({hk})...", "Hệ thống: Sẵn sàng")

    def _on_started(self) -> None:
        own_h = self._resolve_own_hwnd()
        ensure_not_topmost(own_h)
        enable_taskbar_minimize_style(own_h)
        threading.Timer(0.35, lambda: enable_taskbar_minimize_style(self._resolve_own_hwnd())).start()
        """Khởi động các dịch vụ chạy nền sau khi cửa sổ WebView2 mở lên."""
        self._setup_tray()
        self._register_global_hotkeys()
        if self._config.get("wake_word_enabled", True):
            self._start_wake_word()
        threading.Thread(target=self._background_startup_worker, daemon=True).start()
        threading.Thread(target=self._metrics_loop, daemon=True).start()
        if self._start_minimized:
            time.sleep(0.25)
            self.window_hide_to_tray()

    def _background_startup_worker(self) -> None:
        self._prewarm_tts_cache()
        ok, _ = self._voice.calibrate_noise(duration=0.4)
        self._mic_calibrated_label = "Mic: Đã lọc ồn" if ok else "Mic: Chưa mở"
        trim_process_memory(include_gc=True)
        if self._config.get("auto_check_update", True) and self._config.get("github_repo", "").strip():
            time.sleep(1.5)
            updater = GitHubUpdater(self._config.get("github_repo", ""), APP_VERSION)
            info = updater.check_latest()
            if info.get("ok") and info.get("has_update"):
                self._eval_js("window.eddieOnUpdateBadge && window.eddieOnUpdateBadge(true)")
                self._notify_tray("EDDIE — Có bản cập nhật mới", f"Phiên bản {info.get('latest_version')} đã sẵn sàng!")

    def _metrics_loop(self) -> None:
        tick = 0
        while not self._stop_metrics.is_set():
            if self._is_hidden:
                if tick % 12 == 0:
                    trim_process_memory(include_gc=True)
                tick += 1
                self._stop_metrics.wait(5.0)
                continue
            try:
                snap = self._hw_monitor.get_snapshot(quick=False)
                self._push_metrics(snap)
            except Exception:
                pass
            tick += 1
            if tick % 20 == 0:
                trim_process_memory(include_gc=False)
            self._stop_metrics.wait(3.0)

    def _start_wake_word(self) -> None:
        two_step = str(self._config.get("wake_activation_mode", "two_step")) != "direct"
        pause_sec = float(self._config.get("speech_pause_threshold", 0.85))
        self._voice.start_wake_word(
            wake_words=self._config.get("wake_words", ["eddie"]),
            stt_mode=self._config.get("stt_language", "bilingual"),
            on_detected=lambda cmd: self._execute_command_async(cmd, source="voice", from_bg=self._is_hidden),
            on_prompt_command=self._on_wake_listening_start,
            on_error=lambda err: self._push_message("system", "Hệ thống", err),
            on_listening_start=self._on_wake_listening_start,
            on_listening_end=self._on_wake_listening_end,
            on_audio_level=self._push_audio_level,
            two_step_only=two_step,
            command_pause_sec=pause_sec,
        )

    def _on_wake_listening_start(self) -> None:
        """Bật ngay hiệu ứng giao diện Micro + Sóng âm + AI Orb khi người dùng gọi tên 'EDDIE' bằng giọng nói."""
        if self._is_hidden and not self._config.get("wake_silent_background", True):
            self._show_window()
        lang = self._config.get("language", "vi")
        v_txt = "Đang nghe... (bấm lại nút mic để hủy)" if lang == "vi" else "Listening... (click mic to cancel)"
        s_txt = "Hệ thống: Đang nghe" if lang == "vi" else "System: Listening"
        self._push_status("listening", v_txt, s_txt)
        if self._is_hidden:
            self._notify_tray("EDDIE", v_txt)

    def _on_wake_listening_end(self, got_command: bool) -> None:
        if not got_command and not self._busy:
            self._idle_status()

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

        voice_hk = self._config.get("voice_hotkey", "ctrl+alt+space")
        toggle_hk = self._config.get("toggle_hotkey", "ctrl+alt+e")

        try:
            self._voice_hk_handle = keyboard.add_hotkey(voice_hk, self._on_voice_hotkey)
        except Exception:
            pass
        if toggle_hk and toggle_hk.lower() != voice_hk.lower():
            try:
                self._toggle_hk_handle = keyboard.add_hotkey(toggle_hk, self._toggle_window_visibility)
            except Exception:
                pass

    def _on_voice_hotkey(self) -> None:
        now = time.time()
        if now - self._last_hk_time < 0.45:
            return
        self._last_hk_time = now
        if self._voice.is_listening:
            self._voice.stop_listening_and_process()
        else:
            self._start_listening_async(from_hotkey=True)

    def _toggle_window_visibility(self) -> None:
        if self._is_hidden:
            self._show_window()
        else:
            self.window_hide_to_tray()

    def _cancel_hibernate_timer(self) -> None:
        if self._hibernate_timer is not None:
            try:
                self._hibernate_timer.cancel()
            except Exception:
                pass
            self._hibernate_timer = None

    def _enter_ui_hibernation(self) -> None:
        """Ngủ đông WebView2 sau 20 giây ẩn khay hệ thống để giải phóng phần lớn RAM trình duyệt."""
        if not self._is_hidden or self._is_hibernated or self._window is None:
            return
        if self._busy or self._voice.is_listening or self._voice.is_testing_mic:
            return
        try:
            self._window.load_url("about:blank")
            self._is_hibernated = True
            trim_process_memory(include_gc=True)
        except Exception:
            pass

    def _show_window(self) -> None:
        if self._window is None:
            return
        self._cancel_hibernate_timer()
        try:
            hwnd = self._resolve_own_hwnd()
            if os.name == "nt" and hwnd:
                user32 = ctypes.windll.user32
                SW_RESTORE = 9
                SW_SHOW = 5
                SWP_NOZORDER = 0x0004
                SWP_SHOWWINDOW = 0x0040
                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, SW_RESTORE)
                else:
                    user32.ShowWindow(hwnd, SW_SHOW)
                if self._saved_min_placement:
                    mon = self._saved_min_placement.get("monitor")
                    if self._saved_min_placement.get("is_maximized") and mon and mon.get("work"):
                        wx, wy, ww, wh = mon["work"]
                        user32.SetWindowPos(hwnd, 0, int(wx), int(wy), int(ww), int(wh), SWP_NOZORDER | SWP_SHOWWINDOW)
                        self._is_maximized = True
                    elif mon and mon.get("monitor_rect"):
                        x = int(self._saved_min_placement.get("x", 80))
                        y = int(self._saved_min_placement.get("y", 80))
                        w = max(960, int(self._saved_min_placement.get("w", 1260)))
                        h = max(620, int(self._saved_min_placement.get("h", 760)))
                        user32.SetWindowPos(hwnd, 0, x, y, w, h, SWP_NOZORDER | SWP_SHOWWINDOW)
                ensure_not_topmost(hwnd)
                enable_taskbar_minimize_style(hwnd)
            else:
                self._window.show()
                self._window.restore()

            self._is_hidden = False
            if self._is_hibernated and self._index_uri:
                self._is_hibernated = False
                self._window.load_url(self._index_uri)
            else:
                self._eval_js("window.eddieOnVisibility && window.eddieOnVisibility(true)")
        except Exception:
            pass

    def _setup_tray(self) -> None:
        if pystray is None:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Ra lệnh giọng nói ngay", lambda _i, _it: self._start_listening_async(True)),
            pystray.MenuItem("Mở trợ lý EDDIE", lambda _i, _it: self._show_window()),
            pystray.MenuItem("Kiểm tra cập nhật", lambda _i, _it: self.check_updates(True)),
            pystray.MenuItem("Thoát hoàn toàn", lambda _i, _it: self._quit_app()),
        )
        self._tray_icon = pystray.Icon("EDDIE", create_tray_icon_image(), f"EDDIE Assistant v{APP_VERSION}", menu)
        threading.Thread(target=self._tray_icon.run, daemon=True).start()

    def _quit_app(self) -> None:
        self._stop_metrics.set()
        self._cancel_hibernate_timer()
        self._voice.shutdown_audio()
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass
        os._exit(0)

    def _execute_command_async(self, cmd: str, source: str = "text", from_bg: bool = False) -> None:
        clean = (cmd or "").strip()
        if not clean or self._busy:
            return
        self._busy = True
        if from_bg and self._is_hidden and not self._config.get("wake_silent_background", True):
            self._show_window()

        self._play_instant_ack()
        sender_lbl = "Bạn (giọng nói)" if source == "voice" else "Bạn"
        self._push_message("user", sender_lbl, clean)
        self._push_status("processing", "Đang xử lý yêu cầu...", "Hệ thống: Đang xử lý")

        dry_run = bool(self._config.get("dry_run_default", False))

        def worker() -> None:
            intent = "action"
            sources: List[Dict[str, str]] = []
            spoken = ""
            try:
                detailed = self._brain.process_detailed(clean, dry_run=dry_run)
                result = str(detailed.get("reply", ""))
                spoken = str(detailed.get("spoken", result))
                intent = str(detailed.get("intent", "action"))
                sources = list(detailed.get("sources", []) or [])
            except Exception as exc:
                result = f"Đã xảy ra lỗi không mong muốn: {exc}"
                spoken = result
                intent = "error"
            finally:
                self._busy = False

            self._history.add(clean, result, source=f"{source}:{intent}")
            self._push_message(
                "bot",
                "EDDIE",
                result,
                include_recent=True,
                intent=intent,
                sources=sources,
                query=clean,
            )
            if from_bg:
                self._notify_tray("EDDIE", spoken or result)
            self._speak_reply(spoken or result)
            self._idle_status()

        threading.Thread(target=worker, daemon=True).start()

    def _start_listening_async(self, from_hotkey: bool = False) -> None:
        if self._busy or self._voice.is_listening:
            return
        self._voice.stop_speaking()
        if from_hotkey and self._is_hidden and not self._config.get("wake_silent_background", True):
            self._show_window()

        hk = self._config.get("voice_hotkey", "ctrl+alt+space")
        self._push_status("listening", "Đang nghe... (bấm lại nút mic để hủy)", "Hệ thống: Đang nghe")
        if self._is_hidden:
            self._notify_tray("EDDIE", "Đang nghe lệnh giọng nói...")

        stt_mode = self._config.get("stt_language", "bilingual")
        pause_sec = float(self._config.get("speech_pause_threshold", 0.85))
        phrase_lim = float(self._config.get("speech_phrase_limit", 25))

        def worker() -> None:
            try:
                ok, text = self._voice.listen_once(
                    stt_mode=stt_mode,
                    timeout=7.0,
                    phrase_limit=phrase_lim,
                    pause_threshold=pause_sec,
                    beep=True,
                    wake_words=self._config.get("wake_words", ["eddie"]),
                    on_audio_level=self._push_audio_level,
                )
            except Exception as exc:
                ok, text = False, f"Lỗi thu âm: {exc}"

            if ok:
                self._execute_command_async(text, source="voice", from_bg=self._is_hidden)
            elif text == "CANCELLED":
                self._push_message("system", "Hệ thống", "Đã hủy thu âm giọng nói.")
                self._idle_status()
            else:
                self._push_message("system", "Hệ thống", text)
                if self._is_hidden:
                    self._notify_tray("EDDIE", text)
                self._idle_status()

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Public JS API Methods (invoked via window.pywebview.api.*)
    # ------------------------------------------------------------------
    def get_initial_state(self) -> Dict[str, Any]:
        snap = self._hw_monitor.get_snapshot(quick=True)
        snap["mic_text"] = self._mic_calibrated_label
        welcome_text = tr(
            self._config.get("language", "vi"),
            "welcome_msg",
            "Xin chào! EDDIE đã sẵn sàng.",
            version=APP_VERSION,
            voice_hk=self._config.get("voice_hotkey", "ctrl+alt+space"),
            toggle_hk=self._config.get("toggle_hotkey", "ctrl+alt+e"),
        )
        return {
            "version": APP_VERSION,
            "config": dict(self._config.data),
            "voices": AVAILABLE_TTS_VOICES,
            "audio_devices": {"inputs": [{"index": None, "name": "Mặc định hệ thống (Default)", "value": "", "is_default": True}], "outputs": [{"index": None, "name": "Mặc định hệ thống (Default)", "value": "", "is_default": True}]},
            "recent_history": self._history.get_recent(3),
            "metrics": snap,
            "cached_messages": list(self._cached_chat_messages),
            "welcome_messages": [
                {
                    "sender": "system",
                    "label": "Hệ thống",
                    "text": welcome_text,
                    "time": datetime.now().strftime("%H:%M:%S"),
                }
            ],
        }

    def get_config(self) -> Dict[str, Any]:
        """Trả về bản sao cấu hình mới nhất để giao diện Cài đặt luôn đồng bộ 100%, không bị trống."""
        return dict(self._config.data)

    def set_sidebar_collapsed(self, collapsed: bool) -> bool:
        self._config.set("sidebar_collapsed", bool(collapsed), auto_save=True)
        return True

    def save_dashboard_layout(self, layout_payload: Dict[str, Any]) -> Dict[str, Any]:
        """Lưu ngay kích thước cột & từng bảng khi người dùng kéo thả trực tiếp trên Dashboard."""
        if not isinstance(layout_payload, dict):
            return dict(self._config.get("dashboard_layout", {}))
        cur = dict(self._config.get("dashboard_layout", {}))
        bounds = {
            "right_column_width": (240, 680),
            "answer_width": (240, 680),
            "answer_height": (130, 560),
            "system_width": (240, 680),
            "system_height": (115, 340),
            "quick_actions_width": (220, 680),
            "quick_actions_height": (90, 280),
            "recent_width": (220, 680),
            "recent_height": (90, 280),
        }
        for key, (lo, hi) in bounds.items():
            if key in layout_payload:
                try:
                    cur[key] = max(lo, min(hi, int(round(float(layout_payload[key])))))
                except (TypeError, ValueError):
                    pass
        # Đồng bộ chiều ngang chung cho toàn bộ bảng thông tin bên phải
        if "right_column_width" in layout_payload:
            sync_w = cur["right_column_width"]
            for wk in ("answer_width", "system_width", "quick_actions_width", "recent_width"):
                cur[wk] = sync_w
        self._config.set("dashboard_layout", cur, auto_save=True)
        return cur

    def window_minimize(self) -> None:
        """Thu nhỏ cửa sổ xuống Taskbar nhưng ghi nhớ chính xác màn hình hiện tại để tránh nhảy về màn 1."""
        if self._window is None:
            return
        try:
            hwnd = self._resolve_own_hwnd()
            if os.name == "nt" and hwnd:
                placement = get_window_placement_info(hwnd)
                if placement:
                    placement["is_maximized"] = bool(self._is_maximized)
                    self._saved_min_placement = placement
                SW_MINIMIZE = 6
                ctypes.windll.user32.ShowWindow(hwnd, SW_MINIMIZE)
                return
            self._window.minimize()
        except Exception:
            pass

    def window_toggle_maximize(self) -> None:
        """Phóng to vừa khít vùng làm việc (rcWork) trên đúng màn hình hiện tại (không che Taskbar, không nhảy về màn 1)."""
        if self._window is None:
            return
        try:
            hwnd = self._resolve_own_hwnd()
            SWP_NOZORDER = 0x0004
            SWP_SHOWWINDOW = 0x0040

            if os.name == "nt" and hwnd:
                cur_mon = get_monitor_info_for_hwnd(hwnd)
                cur_hmon = cur_mon["hmonitor"] if cur_mon else None

                if self._is_maximized:
                    if self._normal_rect and cur_mon:
                        x, y, w, h = self._normal_rect
                        norm_bounds = (x, y, x + w, y + h)
                        if not rect_center_in_rect(norm_bounds, cur_mon["monitor_rect"]):
                            wx, wy, ww, wh = cur_mon["work"]
                            w = min(w, ww)
                            h = min(h, wh)
                            x = wx + (ww - w) // 2
                            y = wy + (wh - h) // 2
                        ctypes.windll.user32.SetWindowPos(hwnd, 0, int(x), int(y), int(w), int(h), SWP_NOZORDER | SWP_SHOWWINDOW)
                    else:
                        self._window.restore()
                    self._is_maximized = False
                    return

                rect = _RECT()
                if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    self._normal_rect = (
                        int(rect.left),
                        int(rect.top),
                        max(960, int(rect.right - rect.left)),
                        max(620, int(rect.bottom - rect.top)),
                    )
                    self._normal_monitor = cur_hmon
                if cur_mon and cur_mon.get("work"):
                    wx, wy, ww, wh = cur_mon["work"]
                    ctypes.windll.user32.SetWindowPos(hwnd, 0, int(wx), int(wy), int(ww), int(wh), SWP_NOZORDER | SWP_SHOWWINDOW)
                    self._is_maximized = True
                    return

            if self._is_maximized:
                self._window.restore()
                self._is_maximized = False
            else:
                self._window.maximize()
                self._is_maximized = True
        except Exception:
            pass

    def window_hide_to_tray(self) -> None:
        if self._tray_icon is not None and self._window is not None:
            try:
                hwnd = self._resolve_own_hwnd()
                if os.name == "nt" and hwnd:
                    placement = get_window_placement_info(hwnd)
                    if placement:
                        placement["is_maximized"] = bool(self._is_maximized)
                        self._saved_min_placement = placement
                self._eval_js("window.eddieOnVisibility && window.eddieOnVisibility(false)")
                self._window.hide()
                self._is_hidden = True
                threading.Timer(0.4, trim_process_memory).start()
                self._cancel_hibernate_timer()
                self._hibernate_timer = threading.Timer(20.0, self._enter_ui_hibernation)
                self._hibernate_timer.daemon = True
                self._hibernate_timer.start()
                hk = self._config.get("voice_hotkey", "ctrl+alt+space")
                self._notify_tray("EDDIE", f"Đang chạy ngầm. Nói 'EDDIE' hoặc bấm {hk}.")
                return
            except Exception:
                pass
        self._quit_app()

    def open_external_url(self, url: str) -> bool:
        if url and str(url).startswith(("http://", "https://")):
            webbrowser.open(str(url))
            return True
        return False

    def submit_command(self, text: str) -> bool:
        self._execute_command_async(text, source="text", from_bg=False)
        return True

    def toggle_mic(self) -> bool:
        if self._voice.is_listening:
            self._voice.cancel_listening()
            if not self._busy:
                self._idle_status()
        else:
            self._start_listening_async(from_hotkey=False)
        return True

    def cancel_mic(self) -> bool:
        self._voice.cancel_listening()
        return True

    def stop_speaking(self) -> bool:
        self._voice.stop_speaking()
        self._eval_js("window.eddieStopTtsAudio && window.eddieStopTtsAudio()")
        return True

    def calibrate_mic(self) -> bool:
        def worker() -> None:
            self._push_status("processing", "Đang đo tiếng ồn phòng (giữ yên 1 giây)...", "Hệ thống: Đang lọc ồn Mic")
            ok, val = self._voice.calibrate_noise(duration=0.8)
            self._mic_calibrated_label = "Mic: Đã lọc ồn" if ok else "Mic: Chưa mở"
            msg = (
                f"Đã lọc ồn Mic thành công (ngưỡng: {val})."
                if ok
                else "Không mở được micro để lọc ồn. Hãy kiểm tra micro hoặc PyAudio."
            )
            self._push_message("system", "Hệ thống", msg)
            self._idle_status()

        threading.Thread(target=worker, daemon=True).start()
        return True

    def get_audio_devices(self) -> Dict[str, Any]:
        return list_audio_devices()

    def live_update_audio_preview(self, payload: Dict[str, Any]) -> bool:
        """Áp dụng tức thì thiết bị đầu vào/đầu ra, độ nhạy và mức Gain ngay khi người dùng chỉnh trong bảng Đàm thoại."""
        if not isinstance(payload, dict):
            return False
        for k in (
            "audio_input_device",
            "audio_output_device",
            "mic_sensitivity",
            "mic_auto_gain",
            "mic_gain_percent",
            "mic_auto_sensitivity",
            "mic_manual_threshold",
            "sound_chime_enabled",
            "speaker_aec_enabled",
            "speaker_aec_strength",
        ):
            if k in payload:
                self._config.set(k, payload[k], auto_save=False)
        self._apply_voice_config_to_engine()
        return True

    def start_mic_test(self, loopback: bool = True) -> bool:
        return self._voice.start_mic_test(
            loopback=bool(loopback),
            on_level=self._push_mic_test_level,
            on_error=lambda err: self._push_mic_test_level({"error": err, "stopped": True}),
        )

    def stop_mic_test(self) -> bool:
        self._voice.stop_mic_test()
        return True

    def test_chime(self) -> bool:
        self._voice.play_chime("listen", force=True)
        return True

    def test_voice(self, voice_id: str, rate: str) -> bool:
        lang = self._config.get("language", "vi")
        sample = (
            tr(lang, "test_voice_sample_en")
            if str(voice_id).startswith("en-")
            else tr(lang, "test_voice_sample_vi")
        )
        self._voice.speak(sample, voice=voice_id, rate=rate, interrupt=True)
        return True

    def quick_update_setting(self, key: str, value: Any) -> Dict[str, Any]:
        self._config.set(key, value, auto_save=True)
        if key == "wake_word_enabled":
            if value:
                self._start_wake_word()
            else:
                self._voice.stop_wake_word()
            self._idle_status()
        elif key == "stt_language" and self._config.get("wake_word_enabled", True):
            self._start_wake_word()
        return dict(self._config.data)

    def save_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            return {"ok": False, "message": "Dữ liệu cài đặt không hợp lệ.", "config": dict(self._config.data)}
        startup_want = payload.pop("run_at_startup", None)

        # Không bao giờ để trống từ khóa gọi tên
        if "wake_words" in payload:
            cleaned_wakes = [str(w).strip() for w in (payload.get("wake_words") or []) if str(w).strip()]
            if not cleaned_wakes:
                payload.pop("wake_words", None)
            else:
                payload["wake_words"] = cleaned_wakes

        # Nếu người dùng không chủ động xóa mà payload gửi rỗng do lỗi form chưa nạp -> bảo vệ API key cũ
        explicit_clear_gemini = bool(payload.pop("_explicit_clear_gemini_key", False))
        explicit_clear_openai = bool(payload.pop("_explicit_clear_openai_key", False))
        if (
            "gemini_api_key" in payload
            and not str(payload["gemini_api_key"] or "").strip()
            and str(self._config.get("gemini_api_key", "") or "").strip()
            and not explicit_clear_gemini
        ):
            payload.pop("gemini_api_key", None)
        if (
            "openai_api_key" in payload
            and not str(payload["openai_api_key"] or "").strip()
            and str(self._config.get("openai_api_key", "") or "").strip()
            and not explicit_clear_openai
        ):
            payload.pop("openai_api_key", None)

        for k, v in payload.items():
            self._config.set(k, v, auto_save=False)

        startup_msg = ""
        if startup_want is not None and bool(startup_want) != is_startup_enabled():
            ok, msg = set_startup_enabled(bool(startup_want))
            self._config.set("run_at_startup", is_startup_enabled(), auto_save=False)
            startup_msg = f" {msg}"

        self._config.save()
        self._register_global_hotkeys()
        self._apply_voice_config_to_engine()
        self._prewarm_tts_cache()
        if self._config.get("wake_word_enabled", True):
            self._start_wake_word()
        else:
            self._voice.stop_wake_word()
        self._idle_status()
        return {
            "ok": True,
            "message": f"Đã lưu cài đặt thành công.{startup_msg}",
            "config": dict(self._config.data),
        }

    def get_history(self) -> List[Dict[str, Any]]:
        return self._history.get_all()

    def clear_history(self) -> bool:
        self._history.clear()
        return True

    def get_apps_overview(self) -> Dict[str, Any]:
        wins = self._brain.executor.window_ctrl.list_open_windows()
        installed = [
            {"name": disp, "kind": kind}
            for disp, _target, kind in sorted(
                self._brain.app_index.entries.values(), key=lambda x: x[0].lower()
            )
        ]
        return {"open_windows": wins, "installed_apps": installed}

    def focus_window_by_hwnd(self, hwnd: int) -> bool:
        self._brain.executor.window_ctrl.focus_window(int(hwnd))
        return True

    def refresh_app_index(self) -> int:
        self._brain.app_index.refresh()
        return len(self._brain.app_index.entries)

    def get_tasks_overview(self, target_hwnd: Optional[int] = None) -> Dict[str, Any]:
        plugins = [
            {"name": item.get("name", ""), "keywords": item.get("keywords", [])}
            for item in self._brain.plugins.commands
        ]
        ctx = self._brain.context_engine.get_running_context(
            preferred_hwnd=target_hwnd,
            last_app_hint=self._brain.executor.last_active_app,
        )
        return {
            "plugins": plugins,
            "macros": dict(self._config.get("macros", {})),
            "running_context": ctx,
        }

    def run_contextual_task(self, command: str, target_hwnd: Optional[int] = None) -> bool:
        clean = (command or "").strip()
        if not clean or self._busy:
            return False
        self._busy = True
        self._play_instant_ack()
        self._push_message("user", "Bạn (Tác vụ theo phần mềm)", clean)
        self._push_status("processing", "Đang đối chiếu với phần mềm đang chạy...", "Hệ thống: Đang xử lý")
        dry_run = bool(self._config.get("dry_run_default", False))

        def worker() -> None:
            try:
                result = self._brain.process_for_running_app(clean, target_hwnd=target_hwnd, dry_run=dry_run)
            except Exception as exc:
                result = f"Lỗi khi đối chiếu tác vụ: {exc}"
            finally:
                self._busy = False
            self._history.add(clean, result, source="task_context")
            self._push_message("bot", "EDDIE", result, include_recent=True)
            self._speak_reply(result)
            self._idle_status()

        threading.Thread(target=worker, daemon=True).start()
        return True

    def save_macro(self, name: str, steps: List[str]) -> bool:
        macros = dict(self._config.get("macros", {}))
        macros[name.strip().lower()] = [s.strip() for s in steps if s.strip()]
        self._config.set("macros", macros, auto_save=True)
        return True

    def delete_macro(self, name: str) -> bool:
        macros = dict(self._config.get("macros", {}))
        macros.pop(name.strip().lower(), None)
        self._config.set("macros", macros, auto_save=True)
        return True

    def check_updates(self, auto_install: bool = False) -> Dict[str, Any]:
        repo = self._config.get("github_repo", "").strip()
        updater = GitHubUpdater(repo=repo, current_version=APP_VERSION)
        info = updater.check_latest()
        if not info.get("ok"):
            return {"ok": False, "message": info.get("error", "Không kiểm tra được cập nhật.")}
        if not info.get("has_update"):
            return {"ok": True, "message": f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION})."}

        latest = info.get("latest_version", "")
        self._eval_js("window.eddieOnUpdateBadge && window.eddieOnUpdateBadge(true)")
        if auto_install and info.get("download_url"):
            ok, msg = updater.download_and_apply(
                info["download_url"],
                info.get("asset_name", ""),
                bool(info.get("is_installer", False)),
            )
            if ok:
                threading.Timer(0.2, self._quit_app).start()
            return {"ok": ok, "message": msg}

        return {
            "ok": True,
            "message": f"Có phiên bản mới {latest} trên GitHub! Vào Cài đặt → 'Kiểm tra & Cập nhật ngay' để tự nâng cấp.",
        }


def run_web_app(
    config: ConfigManager,
    brain: AssistantBrain,
    voice: VoiceEngine,
    history: HistoryManager,
    start_minimized: bool = False,
) -> bool:
    """Khởi chạy cửa sổ Desktop hiện đại bằng PyWebView. Trả về False nếu máy chưa cài pywebview."""
    if webview is None:
        return False

    apply_webview2_memory_flags()

    index_html = get_resource_path("ui/web/index.html")
    if not index_html.exists():
        return False

    bridge = EddieWebBridge(
        config=config,
        brain=brain,
        voice=voice,
        history=history,
        start_minimized=start_minimized,
    )

    index_uri = index_html.resolve().as_uri()
    win = webview.create_window(
        title=f"EDDIE — v{APP_VERSION}",
        url=index_uri,
        js_api=bridge,
        width=1260,
        height=760,
        min_size=(960, 620),
        frameless=True,
        easy_drag=False,
        on_top=False,
        background_color="#01030a",
    )
    bridge._attach_window(win, index_uri=index_uri)

    def on_closing() -> bool:
        bridge.window_hide_to_tray()
        return False

    win.events.closing += on_closing
    webview.start(func=bridge._on_started, debug=False)
    return True
