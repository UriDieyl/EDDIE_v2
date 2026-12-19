"""Điều khiển và tương tác trực tiếp với cửa sổ phần mềm đang mở trên Windows (Win32 API).
Cập nhật v26.12.18.23.01:
- Giữ nguyên vị trí, kích thước và màn hình hiện tại (vd màn hình 2) khi thao tác hoặc mở lại cửa sổ.
- Chỉ gọi SW_RESTORE khi cửa sổ thực sự đang thu nhỏ (IsIconic), không làm mất trạng thái Maximize.
- Hỗ trợ AllowSetForegroundWindow(-1) & HWND_NOTOPMOST để cửa sổ phần mềm mới mở hiển thị lên trên EDDIE.
- Bảo vệ con trỏ chuột (GetCursorPos / SetCursorPos) và lazy-import pyautogui & pyperclip để giảm RAM.
"""

import ctypes
from ctypes import wintypes
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import psutil

SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9

WM_CLOSE = 0x0010
HWND_NOTOPMOST = -2
HWND_TOP = 0
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_FRAMECHANGED = 0x0020
GWL_STYLE = -16
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000
MONITOR_DEFAULTTONEAREST = 2
ASFW_ANY = -1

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


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", POINT),
        ("ptMaxPosition", POINT),
        ("rcNormalPosition", RECT),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _get_pyautogui():
    import pyautogui
    pyautogui.FAILSAFE = True
    return pyautogui


def _get_pyperclip():
    import pyperclip
    return pyperclip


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


def allow_foreground_for_children() -> None:
    """Cấp quyền chuyển tiêu điểm lên trên cùng cho tiến trình con vừa khởi chạy (như mở bằng chuột/phím)."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(ASFW_ANY)
    except Exception:
        pass


def ensure_not_topmost(hwnd: int) -> None:
    """Đảm bảo cửa sổ EDDIE không ở trạng thái TopMost che khuất cửa sổ phần mềm mới mở."""
    if os.name != "nt" or not hwnd:
        return
    try:
        ctypes.windll.user32.SetWindowPos(
            int(hwnd),
            HWND_NOTOPMOST,
            0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass


def enable_taskbar_minimize_style(hwnd: int) -> bool:
    """Bật cờ WS_MINIMIZEBOX | WS_SYSMENU cho cửa sổ frameless (KHÔNG thêm WS_CAPTION)
    để người dùng nhấp trực tiếp vào biểu tượng EDDIE trên thanh Windows Taskbar là thu gọn / khôi phục ngay!
    """
    if os.name != "nt" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        h = int(hwnd)
        if not user32.IsWindow(h):
            return False

        # Dùng GetWindowLongPtrW / SetWindowLongPtrW an toàn trên Windows 64-bit, dự phòng GetWindowLongW trên 32-bit
        get_wl = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_wl = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        get_wl.argtypes = [wintypes.HWND, ctypes.c_int]
        get_wl.restype = ctypes.c_ssize_t
        set_wl.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_wl.restype = ctypes.c_ssize_t

        cur_style = int(get_wl(h, GWL_STYLE))
        want_flags = WS_MINIMIZEBOX | WS_SYSMENU
        if (cur_style & want_flags) != want_flags:
            set_wl(h, GWL_STYLE, cur_style | want_flags)
            user32.SetWindowPos(
                h, 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
            )
        return True
    except Exception:
        return False


def get_monitor_info_for_hwnd(hwnd: int) -> Optional[Dict[str, Any]]:
    """Trả về thông tin vùng hiển thị (rcMonitor, rcWork) và handle của đúng màn hình chứa cửa sổ hwnd."""
    if os.name != "nt" or not hwnd:
        return None
    try:
        user32 = ctypes.windll.user32
        hmon = user32.MonitorFromWindow(int(hwnd), MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return None
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return None
        w = mi.rcWork
        m = mi.rcMonitor
        return {
            "hmonitor": int(hmon),
            "work": (int(w.left), int(w.top), int(w.right - w.left), int(w.bottom - w.top)),
            "work_rect": (int(w.left), int(w.top), int(w.right), int(w.bottom)),
            "monitor_rect": (int(m.left), int(m.top), int(m.right), int(m.bottom)),
        }
    except Exception:
        return None


def rect_center_in_rect(inner: Tuple[int, int, int, int], outer: Tuple[int, int, int, int]) -> bool:
    """Kiểm tra tâm hình chữ nhật inner (left, top, right, bottom) có nằm trong outer hay không."""
    cx = (inner[0] + inner[2]) / 2.0
    cy = (inner[1] + inner[3]) / 2.0
    return outer[0] <= cx <= outer[2] and outer[1] <= cy <= outer[3]


def get_window_placement_info(hwnd: int) -> Optional[Dict[str, Any]]:
    """Lưu lại toàn bộ trạng thái cửa sổ (màn hình, phóng to/thu nhỏ, tọa độ bình thường & hiện tại)."""
    if os.name != "nt" or not hwnd:
        return None
    try:
        user32 = ctypes.windll.user32
        if not user32.IsWindow(int(hwnd)):
            return None
        wp = WINDOWPLACEMENT()
        wp.length = ctypes.sizeof(WINDOWPLACEMENT)
        has_wp = bool(user32.GetWindowPlacement(int(hwnd), ctypes.byref(wp)))

        rect = RECT()
        user32.GetWindowRect(int(hwnd), ctypes.byref(rect))
        vis_rect = (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        is_min = bool(user32.IsIconic(int(hwnd)))
        is_max = bool(user32.IsZoomed(int(hwnd)))

        mon = get_monitor_info_for_hwnd(int(hwnd))
        nr = wp.rcNormalPosition if has_wp else rect
        normal_rect = (int(nr.left), int(nr.top), int(nr.right), int(nr.bottom))

        target_rect = normal_rect if is_min else vis_rect
        x, y = target_rect[0], target_rect[1]
        w = max(320, target_rect[2] - target_rect[0])
        h = max(240, target_rect[3] - target_rect[1])

        return {
            "hwnd": int(hwnd),
            "show_cmd": int(wp.showCmd) if has_wp else (SW_SHOWMAXIMIZED if is_max else SW_SHOWNORMAL),
            "normal_rect": normal_rect,
            "visible_rect": vis_rect,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "is_minimized": is_min,
            "is_maximized": is_max,
            "monitor": mon,
        }
    except Exception:
        return None


def apply_window_placement_info(hwnd: int, info: Optional[Dict[str, Any]], activate: bool = False) -> bool:
    """Khôi phục chính xác màn hình, tọa độ, kích thước và trạng thái phóng to/thường của cửa sổ."""
    if os.name != "nt" or not hwnd or not info:
        return False
    try:
        user32 = ctypes.windll.user32
        h = int(hwnd)
        if not user32.IsWindow(h):
            return False

        is_max = bool(info.get("is_maximized", False))
        mon = info.get("monitor")
        swp_flags = SWP_NOZORDER | (0 if activate else SWP_NOACTIVATE) | SWP_SHOWWINDOW

        if is_max and mon and mon.get("work"):
            wx, wy, ww, wh = mon["work"]
            # Đưa khung cửa sổ sang đúng tọa độ màn hình đích trước khi phóng to để tránh nhảy về màn hình 1
            if user32.IsZoomed(h) or user32.IsIconic(h):
                user32.ShowWindow(h, SW_SHOWNORMAL if activate else SW_SHOWNOACTIVATE)
            user32.SetWindowPos(h, HWND_TOP, int(wx), int(wy), int(ww), int(wh), swp_flags)
            user32.ShowWindow(h, SW_SHOWMAXIMIZED)
            if not activate:
                # Re-sync bounds without stealing focus
                user32.SetWindowPos(h, HWND_TOP, int(wx), int(wy), int(ww), int(wh), swp_flags)
        else:
            x = int(info.get("x", 80))
            y = int(info.get("y", 80))
            w = max(320, int(info.get("w", 1100)))
            h_px = max(240, int(info.get("h", 700)))
            if user32.IsZoomed(h) or user32.IsIconic(h):
                user32.ShowWindow(h, SW_RESTORE if activate else SW_SHOWNOACTIVATE)
            user32.SetWindowPos(h, HWND_TOP, x, y, w, h_px, swp_flags)

        if activate:
            user32.BringWindowToTop(h)
            user32.SetForegroundWindow(h)
        return True
    except Exception:
        return False


class WindowController:
    """Tìm, quản lý và thao tác trực tiếp trên cửa sổ đang mở mà không nhảy màn hình hay mất vị trí chuột."""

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

    def find_window(self, query: str, exclude_hwnd: int = 0) -> Optional[Dict[str, object]]:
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
            if exclude_hwnd and int(win.get("hwnd", 0)) == int(exclude_hwnd):
                continue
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

    def get_window_placement_info(self, hwnd: int) -> Optional[Dict[str, Any]]:
        return get_window_placement_info(hwnd)

    def apply_window_placement_info(self, hwnd: int, info: Optional[Dict[str, Any]], activate: bool = False) -> bool:
        return apply_window_placement_info(hwnd, info, activate=activate)

    def close_window_gracefully(self, hwnd: int) -> bool:
        if os.name != "nt" or not hwnd:
            return False
        try:
            ctypes.windll.user32.PostMessageW(int(hwnd), WM_CLOSE, 0, 0)
            return True
        except Exception:
            return False

    def focus_window(self, hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        """Đưa cửa sổ lên trên cùng nhưng GIỮ NGUYÊN màn hình, vị trí và trạng thái phóng to/thường."""
        if os.name != "nt" or not hwnd:
            return None
        try:
            user32 = ctypes.windll.user32
            h = int(hwnd)
            if user32.IsIconic(h):
                user32.ShowWindow(h, SW_RESTORE)
            elif not user32.IsWindowVisible(h):
                user32.ShowWindow(h, SW_SHOW)

            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.BringWindowToTop(h)
            user32.SetForegroundWindow(h)
            time.sleep(0.18)

            rect = RECT()
            user32.GetWindowRect(h, ctypes.byref(rect))
            return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            return None

    def wait_for_window(
        self,
        query: str,
        timeout_sec: float = 5.0,
        exclude_hwnd: int = 0,
    ) -> Optional[Dict[str, object]]:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            win = self.find_window(query, exclude_hwnd=exclude_hwnd)
            if win is not None:
                return win
            time.sleep(0.22)
        return None

    def bring_new_app_to_front_async(
        self,
        query: str,
        eddie_hwnd: int = 0,
        timeout_sec: float = 4.5,
        exclude_hwnd: int = 0,
    ) -> None:
        """Đợi cửa sổ ứng dụng mới vừa khởi chạy xuất hiện rồi đưa lên trên cùng (không bị EDDIE che)."""
        if os.name != "nt":
            return

        def _worker() -> None:
            ensure_not_topmost(eddie_hwnd)
            win = self.wait_for_window(query, timeout_sec=timeout_sec, exclude_hwnd=exclude_hwnd)
            if win is not None:
                ensure_not_topmost(eddie_hwnd)
                self.focus_window(int(win["hwnd"]))

        threading.Thread(target=_worker, daemon=True).start()

    def reapply_placement_async(
        self,
        query: str,
        saved_placement: Dict[str, Any],
        exclude_hwnd: int = 0,
        activate: bool = False,
        timeout_sec: float = 6.0,
    ) -> None:
        """Đợi cửa sổ mới thay thế (vd YouTube PWA) mở ra và khóa lại đúng màn hình & kích thước cũ."""
        if os.name != "nt" or not saved_placement:
            return

        def _worker() -> None:
            win = self.wait_for_window(query, timeout_sec=timeout_sec, exclude_hwnd=exclude_hwnd)
            if win is not None:
                new_hwnd = int(win["hwnd"])
                self.apply_window_placement_info(new_hwnd, saved_placement, activate=activate)
                time.sleep(0.35)
                self.apply_window_placement_info(new_hwnd, saved_placement, activate=activate)

        threading.Thread(target=_worker, daemon=True).start()

    @staticmethod
    def paste_utf8_text(text: str, press_enter: bool = False) -> None:
        pyautogui = _get_pyautogui()
        pyperclip = _get_pyperclip()
        old_clip = ""
        try:
            old_clip = pyperclip.paste()
        except Exception:
            pass
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.10)
        if press_enter:
            pyautogui.press("enter")
            time.sleep(0.08)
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
        restore_user_focus: bool = True,
    ) -> str:
        pyautogui = _get_pyautogui()
        prev_cursor = get_cursor_pos()
        prev_hwnd = get_foreground_hwnd()

        hwnd = int(win["hwnd"])
        title = str(win.get("title", "YouTube"))
        self.focus_window(hwnd)

        try:
            if exact_url and self.is_browser_window_title(title):
                pyautogui.hotkey("ctrl", "l")
                time.sleep(0.14)
                self.paste_utf8_text(exact_url, press_enter=True)
                return f'Đã mở thẳng video "{search_text}" ngay trên cửa sổ YouTube đang mở (giữ nguyên vị trí & chuột).'

            pyautogui.press("esc")
            time.sleep(0.10)
            pyautogui.press("/")
            time.sleep(0.20)
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.05)
            pyautogui.press("backspace")
            time.sleep(0.05)
            self.paste_utf8_text(search_text, press_enter=True)
            return f'Đã tìm kiếm "{search_text}" trong phần mềm YouTube đang mở (giữ nguyên màn hình & vị trí chuột).'
        finally:
            if restore_user_focus and prev_hwnd and prev_hwnd != hwnd:
                time.sleep(0.15)
                self.focus_window(prev_hwnd)
            set_cursor_pos(prev_cursor)

    def search_inside_window(self, win: Dict[str, object], app_hint: str, query: str) -> str:
        pyautogui = _get_pyautogui()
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
                pyautogui.press(shortcut[0])
            else:
                pyautogui.hotkey(*shortcut)
            time.sleep(0.18)
            pyautogui.hotkey("ctrl", "a")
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
        pyautogui = _get_pyautogui()
        prev_cursor = get_cursor_pos()
        hwnd = int(win["hwnd"])
        title = str(win.get("title", ""))
        cleaned = [k.strip().lower() for k in keys if k.strip()]
        if not cleaned:
            return "Lỗi: Chưa có tổ hợp phím cần bấm."
        self.focus_window(hwnd)
        try:
            if len(cleaned) == 1:
                pyautogui.press(cleaned[0])
            else:
                pyautogui.hotkey(*cleaned)
            return f'Đã bấm phím {" + ".join(cleaned)} trong cửa sổ "{title}".'
        finally:
            set_cursor_pos(prev_cursor)

    def control_media_in_window(self, action: str, target_win: Optional[Dict[str, object]] = None) -> str:
        pyautogui = _get_pyautogui()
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
        finally:
            if prev_hwnd and target_hwnd and prev_hwnd != target_hwnd and act in {"pause", "play", "toggle", "next", "mute_video"}:
                time.sleep(0.1)
                self.focus_window(prev_hwnd)
            set_cursor_pos(prev_cursor)
