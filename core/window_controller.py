"""Điều khiển và tương tác trực tiếp với cửa sổ phần mềm đang mở trên Windows (Win32 API).
Tối ưu bản 26.12.17.22.01:
- Dùng thuần Win32 ctypes (core/win32_input.py) tiết kiệm tối đa dung lượng cài đặt & RAM.
- Bảo vệ con trỏ chuột (lưu & khôi phục vị trí chuột) và LOẠI BỎ hoàn toàn thao tác nhảy chuột sang YouTube.
- Hỗ trợ đóng gọn cửa sổ YouTube độc lập cũ bằng WM_CLOSE (không cướp chuột, không cướp phím).
"""

import ctypes
from ctypes import wintypes
import os
import time
from typing import Dict, List, Optional, Tuple

import psutil

SW_RESTORE = 9
SW_SHOW = 5
WM_CLOSE = 0x0010

BROWSER_TITLE_MARKERS = (
    "microsoft edge",
    "google chrome",
    "brave",
    "cốc cốc",
    "coc coc",
    "mozilla firefox",
    "opera",
)

APP_SEARCH_SHORTCUTS: Dict[str, List[str]] = {
    "youtube": ["/"],
    "notion": ["ctrl", "p"],
    "discord": ["ctrl", "k"],
    "vscode": ["ctrl", "p"],
    "visual studio code": ["ctrl", "p"],
    "explorer": ["ctrl", "e"],
    "file explorer": ["ctrl", "e"],
    "spotify": ["ctrl", "k"],
    "zalo": ["ctrl", "f"],
    "telegram": ["ctrl", "f"],
    "chrome": ["ctrl", "f"],
    "edge": ["ctrl", "f"],
    "word": ["ctrl", "f"],
    "excel": ["ctrl", "f"],
    "notepad": ["ctrl", "f"],
}


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


from core.win32_input import (
    clipboard_get_text,
    clipboard_set_text,
    mouse_scroll,
    press_hotkey,
    press_key,
)


def get_cursor_pos() -> Optional[Tuple[int, int]]:
    if os.name != "nt":
        return None
    try:
        pt = POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return (int(pt.x), int(pt.y))
    except Exception:
        pass
    return None


def set_cursor_pos(pos: Optional[Tuple[int, int]]) -> None:
    if os.name != "nt" or pos is None:
        return
    try:
        ctypes.windll.user32.SetCursorPos(int(pos[0]), int(pos[1]))
    except Exception:
        pass


def get_foreground_hwnd() -> int:
    if os.name != "nt":
        return 0
    try:
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


class WindowController:
    def __init__(self) -> None:
        self._own_pid = os.getpid()

    def list_open_windows(self) -> List[Dict[str, object]]:
        if os.name != "nt":
            return []

        user32 = ctypes.windll.user32
        results: List[Dict[str, object]] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if not title or title in {"Program Manager", "Settings", "Windows Input Experience"}:
                return True

            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == self._own_pid:
                return True
            if title.lower().startswith("eddie"):
                return True

            proc_name = ""
            try:
                proc_name = psutil.Process(pid.value).name()
            except Exception:
                pass

            rect = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            results.append(
                {
                    "hwnd": int(hwnd),
                    "title": title,
                    "process": proc_name,
                    "pid": int(pid.value),
                    "rect": (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)),
                }
            )
            return True

        try:
            user32.EnumWindows(WNDENUMPROC(callback), 0)
        except Exception:
            pass
        return results

    def find_window(self, query: str) -> Optional[Dict[str, object]]:
        q = query.strip().lower()
        if not q:
            return None

        aliases = {
            "youtube": ["youtube"],
            "notion": ["notion"],
            "discord": ["discord"],
            "spotify": ["spotify"],
            "zalo": ["zalo"],
            "telegram": ["telegram"],
            "chrome": ["google chrome", "chrome"],
            "edge": ["microsoft edge", "msedge"],
            "notepad": ["notepad"],
            "word": ["word", "winword"],
            "excel": ["excel"],
            "vscode": ["visual studio code", "code.exe"],
            "autocad": ["autocad", "acad.exe"],
            "revit": ["revit"],
            "facebook": ["facebook"],
        }
        keywords = aliases.get(q, [q])

        windows = self.list_open_windows()
        standalone_matches: List[Dict[str, object]] = []
        browser_matches: List[Dict[str, object]] = []

        for win in windows:
            title_low = str(win.get("title", "")).lower()
            proc_low = str(win.get("process", "")).lower()
            if any(kw in title_low or kw in proc_low for kw in keywords):
                is_browser_tab = any(m in title_low for m in BROWSER_TITLE_MARKERS) and q not in {"chrome", "edge", "brave"}
                if is_browser_tab:
                    browser_matches.append(win)
                else:
                    standalone_matches.append(win)

        if standalone_matches:
            return standalone_matches[0]
        if browser_matches:
            return browser_matches[0]
        return None

    @staticmethod
    def is_browser_window_title(title: str) -> bool:
        low = (title or "").lower()
        return any(m in low for m in BROWSER_TITLE_MARKERS)

    def close_window_gracefully(self, hwnd: int) -> bool:
        if os.name != "nt" or not hwnd:
            return False
        try:
            ctypes.windll.user32.PostMessageW(int(hwnd), WM_CLOSE, 0, 0)
            return True
        except Exception:
            return False

    def focus_window(self, hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        if os.name != "nt" or not hwnd:
            return None
        try:
            user32 = ctypes.windll.user32
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            else:
                user32.ShowWindow(hwnd, SW_SHOW)

            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.22)

            rect = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            return None

    def wait_for_window(self, query: str, timeout_sec: float = 5.0) -> Optional[Dict[str, object]]:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            win = self.find_window(query)
            if win is not None:
                return win
            time.sleep(0.3)
        return None

    @staticmethod
    def paste_utf8_text(text: str, press_enter: bool = False) -> None:
        old_clip = clipboard_get_text()
        clipboard_set_text(text)
        press_hotkey(["ctrl", "v"])
        time.sleep(0.09)
        if press_enter:
            press_key("enter")
            time.sleep(0.07)
        if old_clip:
            clipboard_set_text(old_clip)

    def interact_youtube_window(
        self,
        win: Dict[str, object],
        search_text: str,
        exact_url: Optional[str] = None,
        auto_play_first: bool = True,
        restore_user_focus: bool = True,
    ) -> str:
        prev_cursor = get_cursor_pos()
        prev_hwnd = get_foreground_hwnd()

        hwnd = int(win["hwnd"])
        title = str(win.get("title", "YouTube"))
        self.focus_window(hwnd)

        try:
            if exact_url and self.is_browser_window_title(title):
                press_hotkey(["ctrl", "l"])
                time.sleep(0.14)
                self.paste_utf8_text(exact_url, press_enter=True)
                return f'Đã mở thẳng video "{search_text}" ngay trên cửa sổ YouTube đang mở (không di chuyển chuột).'

            press_key("esc")
            time.sleep(0.10)
            press_key("/")
            time.sleep(0.20)
            press_hotkey(["ctrl", "a"])
            time.sleep(0.05)
            press_key("backspace")
            time.sleep(0.05)
            self.paste_utf8_text(search_text, press_enter=True)
            return f'Đã tìm kiếm "{search_text}" trong phần mềm YouTube đang mở (giữ nguyên vị trí chuột).'
        finally:
            if restore_user_focus and prev_hwnd and prev_hwnd != hwnd:
                time.sleep(0.15)
                self.focus_window(prev_hwnd)
            set_cursor_pos(prev_cursor)

    def search_inside_window(self, win: Dict[str, object], app_hint: str, query: str) -> str:
        prev_cursor = get_cursor_pos()
        hwnd = int(win["hwnd"])
        title = str(win.get("title", app_hint))
        self.focus_window(hwnd)
        try:
            hint_low = app_hint.strip().lower()
            shortcut = ["ctrl", "f"]
            for key, keys in APP_SEARCH_SHORTCUTS.items():
                if key in hint_low or key in title.lower():
                    shortcut = keys
                    break

            if len(shortcut) == 1:
                press_key(shortcut[0])
            else:
                press_hotkey(shortcut)
            time.sleep(0.18)
            press_hotkey(["ctrl", "a"])
            time.sleep(0.05)
            self.paste_utf8_text(query, press_enter=True)
            return f'Đã tìm "{query}" ngay trong cửa sổ "{title}".'
        finally:
            set_cursor_pos(prev_cursor)

    def type_inside_window(self, win: Dict[str, object], text: str) -> str:
        prev_cursor = get_cursor_pos()
        hwnd = int(win["hwnd"])
        title = str(win.get("title", ""))
        self.focus_window(hwnd)
        try:
            self.paste_utf8_text(text, press_enter=False)
            return f'Đã nhập "{text}" vào cửa sổ "{title}".'
        finally:
            set_cursor_pos(prev_cursor)

    def hotkey_inside_window(self, win: Dict[str, object], keys: List[str]) -> str:
        prev_cursor = get_cursor_pos()
        hwnd = int(win["hwnd"])
        title = str(win.get("title", ""))
        cleaned = [k.strip().lower() for k in keys if k.strip()]
        if not cleaned:
            return "Lỗi: Chưa có tổ hợp phím cần bấm."
        self.focus_window(hwnd)
        try:
            if len(cleaned) == 1:
                press_key(cleaned[0])
            else:
                press_hotkey(cleaned)
            return f'Đã bấm phím {" + ".join(cleaned)} trong cửa sổ "{title}".'
        finally:
            set_cursor_pos(prev_cursor)

    def control_media_in_window(self, action: str, target_win: Optional[Dict[str, object]] = None) -> str:
        prev_cursor = get_cursor_pos()
        prev_hwnd = get_foreground_hwnd()
        act = action.strip().lower()
        is_yt = False
        title = "cửa sổ hiện tại"
        target_hwnd = 0
        if target_win is not None:
            target_hwnd = int(target_win["hwnd"])
            title = str(target_win.get("title", "cửa sổ hiện tại"))
            is_yt = "youtube" in title.lower()
            self.focus_window(target_hwnd)

        try:
            if act in {"pause", "play", "toggle"}:
                if is_yt:
                    press_key("k")
                else:
                    press_key("playpause")
                return f"Đã tạm dừng / tiếp tục phát trên {title}."
            if act == "next":
                if is_yt:
                    press_hotkey(["shift", "n"])
                else:
                    press_key("nexttrack")
                return f"Đã chuyển sang video/bài tiếp theo trên {title}."
            if act == "prev":
                if is_yt:
                    press_hotkey(["alt", "left"])
                else:
                    press_key("prevtrack")
                return f"Đã quay lại video/trang trước trên {title}."
            if act == "fullscreen":
                press_key("f" if is_yt else "f11")
                return f"Đã bật/tắt chế độ toàn màn hình trên {title}."
            if act == "mute_video":
                press_key("m")
                return f"Đã bật/tắt tiếng video trên {title}."
            if act == "scroll_down":
                mouse_scroll(-550)
                return f"Đã cuộn xuống trên {title}."
            if act == "scroll_up":
                mouse_scroll(550)
                return f"Đã cuộn lên trên {title}."
            if act == "back":
                press_hotkey(["alt", "left"])
                return f"Đã quay lại trang trước trên {title}."
            return f"Không hỗ trợ thao tác '{action}'."
        finally:
            if prev_hwnd and target_hwnd and prev_hwnd != target_hwnd and act in {"pause", "play", "toggle", "next", "mute_video"}:
                time.sleep(0.1)
                self.focus_window(prev_hwnd)
            set_cursor_pos(prev_cursor)
