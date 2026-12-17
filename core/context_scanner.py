"""Quét dữ liệu cục bộ của phần mềm đang dùng:
1. Lịch sử xem & danh sách phát/dấu trang YouTube từ Edge, Chrome, Brave, Cốc Cốc (SQLite read-only copy).
2. Nhận diện cửa sổ & phần mềm/game đang mở (Win32 API + psutil).
3. Chụp màn hình tức thì trong bộ nhớ (chỉ khi người dùng chủ động yêu cầu tư vấn game/ứng dụng).
"""

import base64
import ctypes
import difflib
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import psutil

try:
    from PIL import Image, ImageGrab
except ImportError:
    Image = None
    ImageGrab = None


def normalize_search_text(text: str) -> str:
    """Chuẩn hóa chữ thường và bỏ dấu tiếng Việt để so khớp tên video linh hoạt."""
    s = (text or "").lower().replace("đ", "d")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_youtube_video_id(url: str) -> str:
    """Trích xuất mã video 11 ký tự từ link YouTube."""
    if not url:
        return ""
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


class BrowserYouTubeScanner:
    """Đọc an toàn lịch sử xem và dấu trang/danh sách phát YouTube từ các trình duyệt Chromium trên Windows."""

    def __init__(self, extra_profile_dirs: Optional[List[Path]] = None) -> None:
        self.extra_profile_dirs = extra_profile_dirs or []

    def _discover_profile_dirs(self) -> List[Path]:
        if self.extra_profile_dirs:
            return [p for p in self.extra_profile_dirs if p.exists()]

        dirs: List[Path] = []
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            return dirs

        local_path = Path(local)
        browser_roots = [
            local_path / "Microsoft" / "Edge" / "User Data",
            local_path / "Google" / "Chrome" / "User Data",
            local_path / "BraveSoftware" / "Brave-Browser" / "User Data",
            local_path / "CocCoc" / "Browser" / "User Data",
        ]
        for root in browser_roots:
            if not root.exists():
                continue
            for sub in root.iterdir():
                if not sub.is_dir():
                    continue
                if sub.name == "Default" or sub.name.startswith("Profile"):
                    if (sub / "History").exists() or (sub / "Bookmarks").exists():
                        dirs.append(sub)
        return dirs

    def _scan_bookmarks_file(self, bm_path: Path, out: Dict[str, Dict[str, Any]], profile_dir: str = "") -> None:
        if not bm_path.exists():
            return
        try:
            data = json.loads(bm_path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            return

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                if node.get("type") == "url":
                    url = str(node.get("url", ""))
                    title = str(node.get("name", "")).strip()
                    if "youtube.com/watch" in url or "youtube.com/playlist" in url or "youtu.be/" in url:
                        vid = extract_youtube_video_id(url) or url
                        entry = out.setdefault(
                            vid,
                            {
                                "url": url,
                                "title": title,
                                "visit_count": 0,
                                "last_visit_time": 0,
                                "bookmarked": False,
                            },
                        )
                        entry["bookmarked"] = True
                        if title and (not entry["title"] or len(title) > len(entry["title"])):
                            entry["title"] = title
                for child in node.get("children", []) or []:
                    walk(child)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        roots = data.get("roots", {})
        if isinstance(roots, dict):
            for root_node in roots.values():
                walk(root_node)

    def _scan_history_db(self, hist_path: Path, out: Dict[str, Dict[str, Any]], profile_dir: str = "") -> None:
        if not hist_path.exists():
            return
        tmp_path = ""
        try:
            fd, tmp_path = tempfile.mkstemp(suffix=".sqlite", prefix="eddie_hist_")
            os.close(fd)
            shutil.copy2(hist_path, tmp_path)
            conn = sqlite3.connect(f"file:{tmp_path}?mode=ro", uri=True, timeout=2.0)
            try:
                cur = conn.cursor()
                cur.execute(
                    """
                    SELECT url, title, visit_count, last_visit_time
                    FROM urls
                    WHERE url LIKE '%youtube.com/watch%'
                       OR url LIKE '%youtube.com/playlist%'
                       OR url LIKE '%youtube.com/shorts/%'
                       OR url LIKE '%youtu.be/%'
                    ORDER BY visit_count DESC, last_visit_time DESC
                    LIMIT 1500
                    """
                )
                for url, title, visit_count, last_visit in cur.fetchall():
                    clean_title = re.sub(r"\s*-\s*YouTube\s*$", "", str(title or "").strip(), flags=re.I)
                    if not clean_title:
                        continue
                    vid = extract_youtube_video_id(url) or str(url)
                    # Chuẩn hóa link gọn nếu là video lẻ để tránh mở nhầm vị trí dở dang
                    clean_url = f"https://www.youtube.com/watch?v={vid}" if len(vid) == 11 and "playlist" not in url else str(url)
                    prev = out.get(vid)
                    if prev is None:
                        out[vid] = {
                            "url": clean_url,
                            "title": clean_title,
                            "visit_count": int(visit_count or 1),
                            "last_visit_time": int(last_visit or 0),
                            "bookmarked": False,
                            "profile_dir": profile_dir,
                        }
                    else:
                        prev["visit_count"] += int(visit_count or 0)
                        prev["last_visit_time"] = max(prev["last_visit_time"], int(last_visit or 0))
                        if len(clean_title) > len(prev["title"]):
                            prev["title"] = clean_title
            finally:
                conn.close()
        except Exception:
            pass
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def collect_youtube_items(self) -> List[Dict[str, Any]]:
        """Thu thập toàn bộ video & playlist YouTube đã xem hoặc đã lưu trên trình duyệt của người dùng."""
        merged: Dict[str, Dict[str, Any]] = {}
        for prof in self._discover_profile_dirs():
            self._scan_bookmarks_file(prof / "Bookmarks", merged)
            self._scan_history_db(prof / "History", merged)
        items = list(merged.values())
        items.sort(key=lambda x: (x["visit_count"], 1 if x["bookmarked"] else 0, x["last_visit_time"]), reverse=True)
        return items

    def find_best_watched_video(self, query: str) -> Optional[Dict[str, Any]]:
        """Tìm video khớp nhất với yêu cầu, ưu tiên video có số lần xem cao nhất (visit_count)."""
        q_norm = normalize_search_text(query)
        if not q_norm:
            return None
        q_tokens = [t for t in q_norm.split() if len(t) >= 2]
        if not q_tokens:
            q_tokens = q_norm.split()

        items = self.collect_youtube_items()
        scored: List[Tuple[float, Dict[str, Any]]] = []

        for item in items:
            t_norm = normalize_search_text(item["title"])
            if not t_norm:
                continue

            # 1. Điểm khớp văn bản (0..100)
            if q_norm in t_norm:
                text_score = 100.0
            else:
                hits = sum(1 for tok in q_tokens if tok in t_norm)
                token_ratio = hits / max(1, len(q_tokens))
                fuzzy_ratio = difflib.SequenceMatcher(None, q_norm, t_norm).ratio()
                if token_ratio < 0.6 and fuzzy_ratio < 0.55:
                    continue
                text_score = max(token_ratio * 85.0, fuzzy_ratio * 80.0)

            # 2. Điểm ưu tiên theo số lần phát nhiều nhất + có lưu trong playlist/bookmark
            visits = max(1, int(item.get("visit_count", 1)))
            visit_bonus = min(60.0, visits * 3.5)
            bookmark_bonus = 12.0 if item.get("bookmarked") else 0.0
            total_score = text_score + visit_bonus + bookmark_bonus
            scored.append((total_score, item))

        if not scored:
            return None
        scored.sort(key=lambda pair: (pair[0], pair[1]["visit_count"], pair[1]["last_visit_time"]), reverse=True)
        return scored[0][1]

    @staticmethod
    def resolve_top_youtube_online(query: str, timeout: float = 4.5) -> Optional[Tuple[str, str]]:
        """Nếu chưa có trong lịch sử cục bộ, tìm nhanh mã video đầu tiên trên YouTube để phát thẳng."""
        try:
            url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}"
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            m = re.search(r'"videoId":"([A-Za-z0-9_-]{11})".*?"title":\{"runs":\[\{"text":"([^"]+)"', html)
            if m:
                vid, title = m.group(1), m.group(2)
                return f"https://www.youtube.com/watch?v={vid}", title
            m2 = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
            if m2:
                return f"https://www.youtube.com/watch?v={m2.group(1)}", query
        except Exception:
            pass
        return None


# ----------------------------------------------------------------------
# Nhận diện cửa sổ/game đang mở & Chụp màn hình theo yêu cầu
# ----------------------------------------------------------------------
def get_active_window_info() -> Dict[str, str]:
    """Lấy tiêu đề cửa sổ và tên tiến trình đang hiển thị trên màn hình (hoặc đang chạy game)."""
    info = {"window_title": "", "process_name": "", "detected_game": ""}

    # Kiểm tra nhanh các game quen thuộc đang chạy nền/toàn màn hình
    try:
        running = {((p.info["name"] or "").lower()) for p in psutil.process_iter(["name"])}
        if "league of legends.exe" in running or "leagueclientux.exe" in running or "leagueclient.exe" in running:
            info["detected_game"] = "Teamfight Tactics / League of Legends"
    except Exception:
        pass

    if os.name != "nt":
        return info

    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if hwnd:
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            info["window_title"] = buf.value.strip()

            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value:
                try:
                    info["process_name"] = psutil.Process(pid.value).name()
                except Exception:
                    pass
    except Exception:
        pass

    return info


def capture_screen_jpeg_b64(max_width: int = 1280, quality: int = 75) -> Optional[str]:
    """Chụp màn hình hiện tại trong bộ nhớ (không lưu file ra đĩa) để AI phân tích game/app."""
    if ImageGrab is None or Image is None:
        return None
    try:
        img = ImageGrab.grab(all_screens=False)
        if img.mode != "RGB":
            img = img.convert("RGB")
        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_h = max(1, int(img.height * ratio))
            resample = getattr(Image, "Resampling", Image).LANCZOS
            img = img.resize((max_width, new_h), resample)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return None
