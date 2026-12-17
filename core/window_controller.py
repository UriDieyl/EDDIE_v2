"""Điều khiển và tương tác trực tiếp với các cửa sổ phần mềm đang mở trên Windows (Win32 API + PyAutoGUI)."""

import ctypes
from ctypes import wintypes
import os
import time
from typing import Dict, List, Optional, Tuple

import psutil
import pyautogui
import pyperclip

SW_RESTORE = 9
SW_SHOW = 5

BROWSER_TITLE_MARKERS = (
    "microsoft edge",
    "google chrome",
    "brave",
    "cốc cốc",
    "coc coc",
    "mozilla firefox",
    "opera",
)

# Phím tắt tìm kiếm mặc định trong từng phần mềm quen thuộc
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


class WindowController:
    """Tìm, đưa lên phía trước (focus) và thao tác trực tiếp trên cửa sổ phần mềm đang mở."""

    def __init__(self) -> None:
        self._own_pid = os.getpid()

    def list_open_windows(self) -> List[Dict[str, object]]:
        """Liệt kê tất cả cửa sổ đang mở và hiển thị trên màn hình Windows (loại trừ chính EDDIE)."""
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
            if "eddie assistant" in title.lower():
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
        """Tìm cửa sổ đang mở khớp với tên phần mềm (ưu tiên cửa sổ app độc lập trước tab trình duyệt)."""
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

    def focus_window(self, hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        """Khôi phục (nếu đang thu nhỏ) và đưa cửa sổ lên phía trước để nhận thao tác bàn phím/chuột."""
        if os.name != "nt" or not hwnd:
            return None
        try:
            user32 = ctypes.windll.user32
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            else:
                user32.ShowWindow(hwnd, SW_SHOW)

            # Gửi phím Alt ảo nhẹ giúp Windows cho phép tiến trình nền chuyển focus ổn định
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.28)

            rect = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            return None

    def wait_for_window(self, query: str, timeout_sec: float = 5.5) -> Optional[Dict[str, object]]:
        """Chờ cửa sổ phần mềm vừa mở xuất hiện rồi trả về thông tin cửa sổ đó."""
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            win = self.find_window(query)
            if win is not None:
                return win
            time.sleep(0.35)
        return None

    @staticmethod
    def paste_utf8_text(text: str, press_enter: bool = False) -> None:
        """Dán văn bản UTF-8 (có dấu tiếng Việt) vào ô đang chọn và khôi phục clipboard cũ."""
        old_clip = ""
        try:
            old_clip = pyperclip.paste()
        except Exception:
            pass
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.12)
        if press_enter:
            pyautogui.press("enter")
            time.sleep(0.1)
        if old_clip:
            try:
                pyperclip.copy(old_clip)
            except Exception:
                pass

    def interact_youtube_window(
        self,
        win: Dict[str, object],
        search_text: str,
        exact_url: Optional[str] = None,
        auto_play_first: bool = True,
    ) -> str:
        """Thao tác trực tiếp trên cửa sổ YouTube ĐANG MỞ (không mở cửa sổ mới):
        - Nếu YouTube đang mở trong tab trình duyệt (Edge/Chrome) và có exact_url:
          dùng Ctrl+L dán thẳng link video ngay trong tab hiện tại!
        - Nếu YouTube đang mở bằng phần mềm / PWA độc lập (không có thanh địa chỉ):
          dùng phím tắt '/' của YouTube -> dán tiêu đề video -> Enter -> tự click video đầu tiên!
        """
        hwnd = int(win["hwnd"])
        title = str(win.get("title", "YouTube"))
        rect = self.focus_window(hwnd)
        if rect is None:
            rect = win.get("rect")  # type: ignore[assignment]

        # Trường hợp 1: Đang mở trên trình duyệt có thanh địa chỉ + có link video chính xác
        if exact_url and self.is_browser_window_title(title):
            pyautogui.hotkey("ctrl", "l")
            time.sleep(0.18)
            self.paste_utf8_text(exact_url, press_enter=True)
            return f'Đã mở thẳng video "{search_text}" ngay trên cửa sổ YouTube đang mở ({title}).'

        # Trường hợp 2: Phần mềm YouTube / YouTube PWA cài trên máy (tách biệt khỏi Edge)
        # Nhấn Esc để đóng menu nổi (nếu có), sau đó nhấn '/' để nhảy vào ô Tìm kiếm của YouTube
        pyautogui.press("esc")
        time.sleep(0.15)
        pyautogui.press("/")
        time.sleep(0.25)
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.08)
        pyautogui.press("backspace")
        time.sleep(0.08)
        self.paste_utf8_text(search_text, press_enter=True)

        if auto_play_first and rect is not None:
            left, top, right, bottom = rect
            width = max(1, right - left)
            height = max(1, bottom - top)
            # Chờ trang kết quả YouTube tải xong rồi tự mở video đầu tiên ngay trong cửa sổ phần mềm đó
            time.sleep(1.9)
            click_x = left + int(width * 0.36)
            click_y = top + min(285, max(210, int(height * 0.30)))
            pyautogui.click(click_x, click_y)
            return f'Đã tìm và phát video "{search_text}" ngay trong phần mềm YouTube đang mở.'

        return f'Đã tìm kiếm "{search_text}" ngay trong phần mềm YouTube đang mở.'

    def search_inside_window(self, win: Dict[str, object], app_hint: str, query: str) -> str:
        """Tìm kiếm nội dung trực tiếp bên trong bất kỳ phần mềm nào đang mở."""
        hwnd = int(win["hwnd"])
        title = str(win.get("title", app_hint))
        self.focus_window(hwnd)

        hint_low = app_hint.strip().lower()
        shortcut = ["ctrl", "f"]
        for key, keys in APP_SEARCH_SHORTCUTS.items():
            if key in hint_low or key in title.lower():
                shortcut = keys
                break

        if len(shortcut) == 1:
            pyautogui.press(shortcut[0])
        else:
            pyautogui.hotkey(*shortcut)
        time.sleep(0.22)
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.06)
        self.paste_utf8_text(query, press_enter=True)
        return f'Đã tìm "{query}" ngay trong cửa sổ "{title}".'

    def type_inside_window(self, win: Dict[str, object], text: str) -> str:
        hwnd = int(win["hwnd"])
        title = str(win.get("title", ""))
        self.focus_window(hwnd)
        self.paste_utf8_text(text, press_enter=False)
        return f'Đã nhập "{text}" vào cửa sổ "{title}".'

    def hotkey_inside_window(self, win: Dict[str, object], keys: List[str]) -> str:
        hwnd = int(win["hwnd"])
        title = str(win.get("title", ""))
        cleaned = [k.strip().lower() for k in keys if k.strip()]
        if not cleaned:
            return "Lỗi: Chưa có tổ hợp phím cần bấm."
        self.focus_window(hwnd)
        if len(cleaned) == 1:
            pyautogui.press(cleaned[0])
        else:
            pyautogui.hotkey(*cleaned)
        return f'Đã bấm phím {" + ".join(cleaned)} trong cửa sổ "{title}".'

    def control_media_in_window(self, action: str, target_win: Optional[Dict[str, object]] = None) -> str:
        """Điều khiển phát/dừng, chuyển bài, phóng to, cuộn trang trực tiếp trên cửa sổ đang mở."""
        act = action.strip().lower()
        is_yt = False
        title = "cửa sổ hiện tại"
        if target_win is not None:
            title = str(target_win.get("title", "cửa sổ hiện tại"))
            is_yt = "youtube" in title.lower()
            self.focus_window(int(target_win["hwnd"]))

        if act in {"pause", "play", "toggle"}:
            if is_yt:
                pyautogui.press("k")
            else:
                pyautogui.press("playpause")
            return f"Đã tạm dừng / tiếp tục phát trên {title}."
        if act == "next":
            if is_yt:
                pyautogui.hotkey("shift", "n")
            else:
                pyautogui.press("nexttrack")
            return f"Đã chuyển sang video/bài tiếp theo trên {title}."
        if act == "prev":
            if is_yt:
                pyautogui.hotkey("alt", "left")
            else:
                pyautogui.press("prevtrack")
            return f"Đã quay lại video/trang trước trên {title}."
        if act == "fullscreen":
            pyautogui.press("f" if is_yt else "f11")
            return f"Đã bật/tắt chế độ toàn màn hình trên {title}."
        if act == "mute_video":
            pyautogui.press("m")
            return f"Đã bật/tắt tiếng video trên {title}."
        if act == "scroll_down":
            pyautogui.scroll(-550)
            return f"Đã cuộn xuống trên {title}."
        if act == "scroll_up":
            pyautogui.scroll(550)
            return f"Đã cuộn lên trên {title}."
        if act == "back":
            pyautogui.hotkey("alt", "left")
            return f"Đã quay lại trang trước trên {title}."

        return f"Không hỗ trợ thao tác '{action}'."
