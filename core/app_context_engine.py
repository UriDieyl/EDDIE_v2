"""Bộ nhận diện & đối chiếu câu lệnh với MỌI phần mềm đang chạy trên Windows."""

import re
from typing import Any, Dict, List, Optional

from core.context_scanner import get_active_window_info
from core.window_controller import WindowController


APP_PROFILES: Dict[str, Dict[str, Any]] = {
    "autocad": {
        "display": "AutoCAD",
        "match": ["autocad", "acad.exe", "dwg"],
        "shortcuts": {
            "save": ["ctrl", "s"],
            "undo": ["ctrl", "z"],
            "redo": ["ctrl", "y"],
            "search": ["ctrl", "f"],
            "new": ["ctrl", "n"],
            "print": ["ctrl", "p"],
            "copy": ["ctrl", "c"],
            "paste": ["ctrl", "v"],
            "properties": ["ctrl", "1"],
        },
        "suggested_tasks": [
            {"label": "Lưu bản vẽ (Ctrl+S)", "cmd": "lưu"},
            {"label": "Mở bảng Properties (Ctrl+1)", "cmd": "mở bảng thuộc tính"},
            {"label": "Hoàn tác (Ctrl+Z)", "cmd": "hoàn tác"},
            {"label": "Phân tích / hỏi lỗi trên màn hình AutoCAD", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
    "revit": {
        "display": "Autodesk Revit",
        "match": ["revit", "revit.exe"],
        "shortcuts": {
            "save": ["ctrl", "s"],
            "undo": ["ctrl", "z"],
            "redo": ["ctrl", "y"],
            "search": ["ctrl", "f"],
            "print": ["ctrl", "p"],
        },
        "suggested_tasks": [
            {"label": "Lưu dự án Revit (Ctrl+S)", "cmd": "lưu"},
            {"label": "Hoàn tác (Ctrl+Z)", "cmd": "hoàn tác"},
            {"label": "Hỏi / phân tích màn hình Revit", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
    "excel": {
        "display": "Microsoft Excel",
        "match": ["excel", "excel.exe"],
        "shortcuts": {
            "save": ["ctrl", "s"],
            "undo": ["ctrl", "z"],
            "redo": ["ctrl", "y"],
            "search": ["ctrl", "f"],
            "replace": ["ctrl", "h"],
            "new": ["ctrl", "n"],
            "print": ["ctrl", "p"],
            "filter": ["ctrl", "shift", "l"],
        },
        "suggested_tasks": [
            {"label": "Lưu bảng tính (Ctrl+S)", "cmd": "lưu"},
            {"label": "Bật/tắt bộ lọc Filter", "cmd": "bật lọc"},
            {"label": "Tìm & thay thế (Ctrl+H)", "cmd": "tìm và thay thế"},
            {"label": "Hỏi công thức / phân tích bảng Excel", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
    "word": {
        "display": "Microsoft Word",
        "match": ["word", "winword.exe"],
        "shortcuts": {
            "save": ["ctrl", "s"],
            "undo": ["ctrl", "z"],
            "redo": ["ctrl", "y"],
            "search": ["ctrl", "f"],
            "replace": ["ctrl", "h"],
            "new": ["ctrl", "n"],
            "print": ["ctrl", "p"],
        },
        "suggested_tasks": [
            {"label": "Lưu tài liệu (Ctrl+S)", "cmd": "lưu"},
            {"label": "Tìm & thay thế (Ctrl+H)", "cmd": "tìm và thay thế"},
            {"label": "Kiểm tra & góp ý văn bản trên màn hình", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
    "vscode": {
        "display": "Visual Studio Code",
        "match": ["visual studio code", "code.exe"],
        "shortcuts": {
            "save": ["ctrl", "s"],
            "undo": ["ctrl", "z"],
            "redo": ["ctrl", "y"],
            "search": ["ctrl", "p"],
            "find_in_files": ["ctrl", "shift", "f"],
            "command_palette": ["ctrl", "shift", "p"],
            "terminal": ["ctrl", "`"],
            "close_tab": ["ctrl", "w"],
        },
        "suggested_tasks": [
            {"label": "Lưu file code (Ctrl+S)", "cmd": "lưu"},
            {"label": "Mở Terminal (Ctrl+`)", "cmd": "mở terminal"},
            {"label": "Tìm trong toàn dự án", "cmd": "tìm trong toàn dự án"},
            {"label": "Đọc lỗi & sửa code trên màn hình", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
    "notion": {
        "display": "Notion",
        "match": ["notion", "notion.exe"],
        "shortcuts": {
            "search": ["ctrl", "p"],
            "new": ["ctrl", "n"],
            "undo": ["ctrl", "z"],
            "back": ["ctrl", "["],
        },
        "suggested_tasks": [
            {"label": "Tìm trang trong Notion (Ctrl+P)", "cmd": "mở tìm kiếm"},
            {"label": "Tạo trang mới (Ctrl+N)", "cmd": "tạo mới"},
            {"label": "Tóm tắt / tư vấn nội dung trang Notion", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
    "browser": {
        "display": "Trình duyệt Web",
        "match": ["microsoft edge", "msedge.exe", "google chrome", "chrome.exe", "brave", "firefox", "cốc cốc"],
        "shortcuts": {
            "new_tab": ["ctrl", "t"],
            "close_tab": ["ctrl", "w"],
            "reopen_tab": ["ctrl", "shift", "t"],
            "refresh": ["f5"],
            "back": ["alt", "left"],
            "forward": ["alt", "right"],
            "search": ["ctrl", "f"],
            "address": ["ctrl", "l"],
        },
        "suggested_tasks": [
            {"label": "Mở tab mới (Ctrl+T)", "cmd": "mở tab mới"},
            {"label": "Đóng tab hiện tại (Ctrl+W)", "cmd": "đóng tab"},
            {"label": "Tải lại trang (F5)", "cmd": "tải lại trang"},
            {"label": "Tóm tắt nội dung trang đang xem", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
    "youtube": {
        "display": "YouTube",
        "match": ["youtube"],
        "shortcuts": {
            "search": ["/"],
            "toggle": ["k"],
            "next": ["shift", "n"],
            "fullscreen": ["f"],
            "mute_video": ["m"],
            "back": ["alt", "left"],
        },
        "suggested_tasks": [
            {"label": "Dừng / Phát tiếp (K)", "cmd": "dừng video"},
            {"label": "Video tiếp theo (Shift+N)", "cmd": "video tiếp theo"},
            {"label": "Toàn màn hình (F)", "cmd": "toàn màn hình"},
            {"label": "Top video hay xem nhất", "cmd": "những video tôi hay xem trên youtube"},
        ],
    },
    "tft": {
        "display": "Teamfight Tactics / Liên Minh",
        "match": ["league of legends", "leagueclient", "teamfight tactics"],
        "shortcuts": {},
        "suggested_tasks": [
            {"label": "Tư vấn bàn đấu TFT hiện tại", "cmd": "tư vấn bàn đấu này"},
            {"label": "Tra Meta TFT mới nhất", "cmd": "meta TFT hiện tại"},
        ],
    },
    "spotify": {
        "display": "Spotify",
        "match": ["spotify", "spotify.exe"],
        "shortcuts": {
            "search": ["ctrl", "k"],
            "toggle": ["space"],
            "next": ["ctrl", "right"],
            "prev": ["ctrl", "left"],
        },
        "suggested_tasks": [
            {"label": "Phát / Tạm dừng nhạc", "cmd": "tạm dừng"},
            {"label": "Chuyển bài tiếp theo", "cmd": "bài tiếp theo"},
            {"label": "Mở tìm kiếm Spotify (Ctrl+K)", "cmd": "mở tìm kiếm"},
        ],
    },
    "explorer": {
        "display": "File Explorer",
        "match": ["explorer.exe", "file explorer"],
        "shortcuts": {
            "search": ["ctrl", "e"],
            "new_folder": ["ctrl", "shift", "n"],
            "refresh": ["f5"],
            "back": ["alt", "left"],
            "rename": ["f2"],
        },
        "suggested_tasks": [
            {"label": "Tạo thư mục mới (Ctrl+Shift+N)", "cmd": "tạo mới"},
            {"label": "Tìm file trong thư mục (Ctrl+E)", "cmd": "mở tìm kiếm"},
            {"label": "Quay lại thư mục trước", "cmd": "quay lại trang trước"},
        ],
    },
    "generic": {
        "display": "Phần mềm đang mở",
        "match": [],
        "shortcuts": {
            "save": ["ctrl", "s"],
            "undo": ["ctrl", "z"],
            "redo": ["ctrl", "y"],
            "search": ["ctrl", "f"],
            "new": ["ctrl", "n"],
            "print": ["ctrl", "p"],
            "refresh": ["f5"],
            "close_tab": ["ctrl", "w"],
            "copy": ["ctrl", "c"],
            "paste": ["ctrl", "v"],
            "select_all": ["ctrl", "a"],
        },
        "suggested_tasks": [
            {"label": "Lưu (Ctrl+S)", "cmd": "lưu"},
            {"label": "Hoàn tác (Ctrl+Z)", "cmd": "hoàn tác"},
            {"label": "Tìm kiếm (Ctrl+F)", "cmd": "mở tìm kiếm"},
            {"label": "Phân tích & hướng dẫn phần mềm đang mở", "cmd": "tư vấn phần mềm đang chạy"},
        ],
    },
}


class AppContextEngine:
    """Nhận diện phần mềm đang chạy và đối chiếu câu lệnh người dùng với ngữ cảnh phần mềm đó."""

    def __init__(self, window_ctrl: WindowController) -> None:
        self.window_ctrl = window_ctrl

    def classify_window(self, title: str, process: str) -> str:
        t = (title or "").lower()
        p = (process or "").lower()
        priority_order = [
            "youtube",
            "tft",
            "autocad",
            "revit",
            "excel",
            "word",
            "vscode",
            "notion",
            "spotify",
            "explorer",
            "browser",
        ]
        for key in priority_order:
            markers = APP_PROFILES[key]["match"]
            if any(m in t or m in p for m in markers):
                return key
        return "generic"

    def get_running_context(self, preferred_hwnd: Optional[int] = None, last_app_hint: str = "") -> Dict[str, Any]:
        windows = self.window_ctrl.list_open_windows()
        target_win: Optional[Dict[str, Any]] = None

        if preferred_hwnd:
            for w in windows:
                if int(w.get("hwnd", 0)) == int(preferred_hwnd):
                    target_win = w
                    break

        if target_win is None:
            fg = get_active_window_info()
            fg_title = fg.get("window_title", "")
            fg_proc = fg.get("process_name", "")
            if fg_title and "eddie" not in fg_title.lower():
                for w in windows:
                    if w.get("title") == fg_title:
                        target_win = w
                        break
                if target_win is None:
                    target_win = {"hwnd": 0, "title": fg_title, "process": fg_proc}

        if target_win is None and last_app_hint:
            target_win = self.window_ctrl.find_window(last_app_hint)

        if target_win is None and windows:
            target_win = windows[0]

        if target_win is None:
            return {
                "found": False,
                "profile_key": "generic",
                "app_display": "Windows Desktop",
                "window": None,
                "suggested_tasks": APP_PROFILES["generic"]["suggested_tasks"],
                "open_windows": [],
            }

        title = str(target_win.get("title", ""))
        proc = str(target_win.get("process", ""))
        pkey = self.classify_window(title, proc)
        prof = APP_PROFILES.get(pkey, APP_PROFILES["generic"])
        return {
            "found": True,
            "profile_key": pkey,
            "app_display": prof["display"] if pkey != "generic" else (title or proc or "Phần mềm đang mở"),
            "window": target_win,
            "suggested_tasks": prof["suggested_tasks"],
            "open_windows": windows[:15],
        }

    def match_contextual_action(self, text: str, ctx: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        low = text.strip().lower()
        pkey = ctx.get("profile_key", "generic")
        shortcuts: Dict[str, List[str]] = {}
        shortcuts.update(APP_PROFILES["generic"]["shortcuts"])
        shortcuts.update(APP_PROFILES.get(pkey, {}).get("shortcuts", {}))

        intent_patterns = [
            (r"^(?:lưu|lưu file|lưu lại|lưu bản vẽ|lưu tài liệu|save|save file)$", "save", "lưu dữ liệu"),
            (r"^(?:hoàn tác|quay lại bước trước|lùi lại|undo)$", "undo", "hoàn tác"),
            (r"^(?:làm lại|tiến tới|redo)$", "redo", "làm lại"),
            (r"^(?:mở tab mới|tab mới|new tab)$", "new_tab", "mở tab mới"),
            (r"^(?:đóng tab|đóng tab này|close tab)$", "close_tab", "đóng tab hiện tại"),
            (r"^(?:mở lại tab vừa đóng|reopen tab)$", "reopen_tab", "mở lại tab vừa đóng"),
            (r"^(?:tải lại trang|làm mới trang|refresh|reload)$", "refresh", "tải lại"),
            (r"^(?:tạo mới|tạo trang mới|tạo file mới|tạo thư mục mới|new file|new page)$", "new_folder" if pkey == "explorer" else "new", "tạo mới"),
            (r"^(?:mở tìm kiếm|tìm kiếm trong này|open search)$", "search", "mở ô tìm kiếm"),
            (r"^(?:tìm và thay thế|find and replace)$", "replace", "mở Tìm & Thay thế"),
            (r"^(?:tìm trong toàn dự án|find in files)$", "find_in_files", "tìm trong toàn dự án"),
            (r"^(?:mở terminal|bật terminal|open terminal)$", "terminal", "mở Terminal"),
            (r"^(?:mở bảng thuộc tính|properties)$", "properties", "mở bảng Properties"),
            (r"^(?:bật lọc|tắt lọc|toggle filter)$", "filter", "bật/tắt bộ lọc Filter"),
            (r"^(?:in file|in tài liệu|in trang|print)$", "print", "mở hộp thoại In"),
            (r"^(?:chọn tất cả|select all)$", "select_all", "chọn tất cả"),
            (r"^(?:sao chép|copy)$", "copy", "sao chép"),
            (r"^(?:dán|paste)$", "paste", "dán"),
        ]

        for pat, key_name, desc in intent_patterns:
            if re.match(pat, low):
                keys = shortcuts.get(key_name)
                if keys:
                    return {"type": "hotkey", "keys": keys, "desc": desc}

        m_search_here = re.match(r"^(?:tìm trong đây|tìm ở đây|search here)\s+(.+)$", text, flags=re.I)
        if m_search_here:
            return {"type": "search", "query": m_search_here.group(1).strip()}

        return None
