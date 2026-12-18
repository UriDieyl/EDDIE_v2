"""Bộ thực thi tác vụ Windows v6.1:
- Ưu tiên mở phần mềm/shortcut cài sẵn trên máy (kể cả khi mở video YouTube).
- Tương tác trực tiếp trên cửa sổ phần mềm đang mở (không bật cửa sổ trùng lặp).
- Quét lịch sử xem & danh sách phát YouTube, UI Automation, quản lý & sửa file có backup .bak.
"""

import ctypes
import json
import os
import shutil
import subprocess
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

import psutil

SW_SHOWNOACTIVATE = 4

from core.app_index import InstalledAppIndex
from core.browser_profile import (
    build_chromium_app_launch_args,
    detect_windows_default_chromium_exe,
    resolve_app_browser_profile,
)
from core.config_manager import ConfigManager
from core.context_scanner import BrowserYouTubeScanner
from core.window_controller import (
    WindowController,
    allow_foreground_for_children,
    ensure_not_topmost,
    get_foreground_hwnd,
)

PROTECTED_PROCESSES = {
    "system",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "winlogon.exe",
    "explorer.exe",
    "svchost.exe",
}

FILE_CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv"},
    "Audio_Video": {".mp3", ".wav", ".flac", ".mp4", ".mkv", ".avi", ".mov"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".yaml", ".yml", ".ini", ".xml", ".cpp", ".cs"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Executables": {".exe", ".msi", ".bat", ".ps1"},
}

WEB_TLDS = (".com", ".vn", ".org", ".net", ".io", ".edu", ".gov", ".ai", ".app", ".me", ".tv")

VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF


class ActionExecutor:
    def __init__(
        self,
        config: ConfigManager,
        app_index: Optional[InstalledAppIndex] = None,
        yt_scanner: Optional[BrowserYouTubeScanner] = None,
        window_ctrl: Optional[WindowController] = None,
    ) -> None:
        self.config = config
        self.app_index = app_index or InstalledAppIndex()
        self.yt_scanner = yt_scanner or BrowserYouTubeScanner()
        self.window_ctrl = window_ctrl or WindowController()
        self.last_active_app: str = ""
        self._managed_yt_hwnd: int = 0
        self._last_launched_targets: Dict[str, Tuple[str, str, str]] = {}
        self._get_eddie_hwnd = None

    def set_eddie_hwnd_getter(self, getter) -> None:
        self._get_eddie_hwnd = getter

    def _current_eddie_hwnd(self) -> int:
        if callable(self._get_eddie_hwnd):
            try:
                return int(self._get_eddie_hwnd() or 0)
            except Exception:
                return 0
        return 0

    def _prepare_foreground_launch(self) -> int:
        """Cho phép cửa sổ phần mềm mới mở hiện lên TRÊN CÙNG (không bị EDDIE che mất)."""
        eddie_hwnd = self._current_eddie_hwnd()
        ensure_not_topmost(eddie_hwnd)
        allow_foreground_for_children()
        return eddie_hwnd

    @staticmethod
    def _launch_index_entry(entry: Tuple[str, str, str]) -> str:
        disp_name, target, kind = entry
        if kind == "uwp":
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{target}"])
            return f"Đã mở ứng dụng cài đặt trên máy: {disp_name}."
        os.startfile(target)
        return f"Đã mở ứng dụng (Shortcut): {disp_name}."

    @staticmethod
    def _find_chromium_exe() -> Optional[str]:
        return detect_windows_default_chromium_exe()

    def _open_url_smart(
        self,
        url: str,
        prefer_app_window: bool = False,
        background: bool = False,
        browser_exe: str = "",
        profile_directory: str = "",
        user_data_dir: str = "",
        window_pos: Optional[Tuple[int, int]] = None,
        window_size: Optional[Tuple[int, int]] = None,
        start_maximized: bool = False,
    ) -> bool:
        """Mở URL bằng ĐÚNG trình duyệt, hồ sơ đã đăng nhập và đúng màn hình/kích thước cũ."""
        if not background:
            self._prepare_foreground_launch()
        exe = browser_exe or (self._find_chromium_exe() if prefer_app_window else "")
        if exe and os.name == "nt":
            try:
                si = None
                if background and hasattr(subprocess, "STARTUPINFO"):
                    si = subprocess.STARTUPINFO()
                    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    si.wShowWindow = SW_SHOWNOACTIVATE
                cmd = build_chromium_app_launch_args(
                    browser_exe=exe,
                    url=url,
                    profile_directory=profile_directory,
                    user_data_dir=user_data_dir,
                    app_mode=prefer_app_window,
                    window_pos=window_pos,
                    window_size=window_size,
                    start_maximized=start_maximized,
                )
                subprocess.Popen(cmd, startupinfo=si)
                return True
            except OSError:
                pass
        webbrowser.open(url, new=2, autoraise=not background)
        return False

    @staticmethod
    def _find_local_program_exe(query: str) -> Optional[Path]:
        q = query.strip().lower()
        if not q:
            return None
        local_app = os.environ.get("LOCALAPPDATA")
        program_roots: List[Path] = []
        if local_app:
            prog = Path(local_app) / "Programs"
            if prog.exists():
                program_roots.append(prog)
        riot_dir = Path("C:/Riot Games")
        if riot_dir.exists():
            program_roots.append(riot_dir)

        for proot in program_roots:
            try:
                for sub in proot.iterdir():
                    if sub.is_dir() and q in sub.name.lower():
                        exact_exe = sub / f"{sub.name}.exe"
                        if exact_exe.exists():
                            return exact_exe
                        for exe in sub.glob("*.exe"):
                            if "unins" not in exe.name.lower() and "update" not in exe.name.lower():
                                return exe
            except OSError:
                continue
        return None

    # ------------------------------------------------------------------
    # 1. Mở / Chuyển cửa sổ phần mềm (Ưu tiên dùng lại cửa sổ đang mở + Shortcut cài sẵn)
    # ------------------------------------------------------------------
    def try_open_known_target(self, app_name: str, force_new: bool = False) -> Optional[str]:
        raw = app_name.strip().strip(".,!?\"'")
        key = raw.lower()
        if not key:
            return None

        # 0. Nếu phần mềm này ĐÃ ĐANG MỞ và bật tùy chọn tái sử dụng cửa sổ -> đưa cửa sổ đó lên luôn!
        if not force_new and self.config.get("reuse_open_app_windows", True):
            existing = self.window_ctrl.find_window(raw)
            if existing is not None:
                self.window_ctrl.focus_window(int(existing["hwnd"]))
                self.last_active_app = key
                return f'Phần mềm "{existing["title"]}" đang mở sẵn — đã chuyển sang cửa sổ đó.'

        # 1. Đường dẫn file/thư mục trực tiếp
        direct_path = Path(raw).expanduser()
        if direct_path.exists():
            try:
                os.startfile(str(direct_path))
                self.last_active_app = key
                return f"Đã mở: {direct_path}"
            except OSError as exc:
                return f"Lỗi khi mở '{direct_path}': {exc}"

        # 2. Cấu hình ứng dụng người dùng khai báo trong config['apps']
        apps_map: Dict[str, str] = self.config.get("apps", {})
        mapped = apps_map.get(key)
        if mapped:
            if mapped.startswith(("http://", "https://")):
                self.last_active_app = key
                return self.open_web(mapped)
            mapped_path = Path(mapped)
            if mapped_path.exists():
                try:
                    os.startfile(str(mapped_path))
                    self.last_active_app = key
                    return f"Đã mở ứng dụng: {raw}."
                except OSError as exc:
                    return f"Lỗi khi mở '{raw}': {exc}"
            which_mapped = shutil.which(mapped) or shutil.which(f"{mapped}.exe")
            if which_mapped:
                try:
                    subprocess.Popen([which_mapped])
                    self.last_active_app = key
                    return f"Đã mở ứng dụng: {raw}."
                except OSError as exc:
                    return f"Lỗi khi mở '{raw}': {exc}"

        prefer_installed = bool(self.config.get("prefer_installed_apps", True))

        # 3. ƯU TIÊN SHORTCUT / APP CÀI SẴN TRÊN MÁY (áp dụng cho MỌI ứng dụng)
        if prefer_installed:
            shortcut_entry = self.app_index.find_best_match(raw, fuzzy_cutoff=0.78)
            if shortcut_entry is not None:
                try:
                    eddie_hwnd = self._prepare_foreground_launch()
                    self.last_active_app = key
                    self._last_launched_targets[key] = shortcut_entry
                    msg = self._launch_index_entry(shortcut_entry)
                    self.window_ctrl.bring_new_app_to_front_async(shortcut_entry[0], eddie_hwnd=eddie_hwnd)
                    return msg
                except OSError as exc:
                    return f"Lỗi khi mở shortcut '{shortcut_entry[0]}': {exc}"

            which_exe = shutil.which(raw) or shutil.which(f"{raw}.exe")
            if which_exe:
                try:
                    eddie_hwnd = self._prepare_foreground_launch()
                    subprocess.Popen([which_exe])
                    self.last_active_app = key
                    self.window_ctrl.bring_new_app_to_front_async(raw, eddie_hwnd=eddie_hwnd)
                    return f"Đã mở ứng dụng: {raw}."
                except OSError as exc:
                    return f"Lỗi khi mở '{raw}': {exc}"

            local_exe = self._find_local_program_exe(raw)
            if local_exe is not None:
                try:
                    eddie_hwnd = self._prepare_foreground_launch()
                    os.startfile(str(local_exe))
                    self.last_active_app = key
                    self.window_ctrl.bring_new_app_to_front_async(local_exe.stem, eddie_hwnd=eddie_hwnd)
                    return f"Đã mở ứng dụng: {local_exe.stem}."
                except OSError as exc:
                    return f"Lỗi khi mở '{local_exe.stem}': {exc}"

        websites_map: Dict[str, str] = self.config.get("websites", {})
        if key in websites_map:
            self.last_active_app = key
            return self.open_web(websites_map[key])

        if key.startswith(("http://", "https://")) or (
            " " not in key and any(key.endswith(tld) or f"{tld}/" in key for tld in WEB_TLDS)
        ):
            self.last_active_app = key
            return self.open_web(raw)

        return None

    def open_app(self, app_name: str, force_new: bool = False) -> str:
        raw = app_name.strip().strip(".,!?\"'")
        if not raw:
            return "Lỗi: Bạn chưa nhập tên ứng dụng hoặc trang web cần mở."
        res = self.try_open_known_target(raw, force_new=force_new)
        if res is not None:
            return res
        return (
            f"Không tìm thấy phần mềm hay shortcut nào tên '{raw}' trên máy.\n"
            f"Mẹo: Nói 'cập nhật danh sách ứng dụng' nếu mới cài, hoặc nói 'mở web {raw}'."
        )

    # ------------------------------------------------------------------
    # 2. YouTube thông minh v6.1:
    #    (A) Tương tác ngay trên cửa sổ YouTube ĐANG MỞ (không mở thêm cửa sổ)
    #    (B) Nếu chưa mở -> ưu tiên mở bằng phần mềm/shortcut YouTube cài trên máy rồi tìm & phát bên trong!
    #    (C) Nếu máy chưa cài app YouTube -> dự phòng mở bằng cửa sổ ứng dụng riêng (--app=) hoặc trình duyệt.
    # ------------------------------------------------------------------
    def open_youtube_search(self, query: str, auto_play: bool = True) -> str:
        """Mở video YouTube giữ ĐÚNG phần mềm/tài khoản đã đăng nhập (không mở sang trình duyệt/hồ sơ khác)
        và không làm nhảy con trỏ chuột của người dùng.
        """
        clean = query.strip().strip(".,!?\"'")
        prefer_installed = bool(self.config.get("prefer_installed_apps", self.config.get("youtube_prefer_installed_app", True)))
        reuse_open = bool(self.config.get("reuse_open_app_windows", True))
        prefer_app_win = bool(self.config.get("youtube_open_in_app_window", True))
        non_intrusive = bool(self.config.get("non_intrusive_background_actions", True))

        if not clean or clean.lower() in {"video", "clip", "1 video", "một video"}:
            return self.open_app("youtube")

        matched_title = clean
        matched_url: Optional[str] = None
        matched_profile_dir: Optional[str] = None
        history_note = ""
        if self.config.get("allow_browser_history_scan", True):
            best = self.yt_scanner.find_best_watched_video(clean)
            if best is not None:
                matched_title = best["title"]
                matched_url = best["url"]
                matched_profile_dir = best.get("profile_dir") or None
                visits = best.get("visit_count", 1)
                history_note = (
                    f" (khớp lịch sử hay xem: {visits} lần)"
                    if not best.get("bookmarked")
                    else " (khớp danh sách đã lưu)"
                )

        if not matched_url and auto_play:
            top_online = self.yt_scanner.resolve_top_youtube_online(clean)
            if top_online is not None:
                matched_url, matched_title = top_online

        target_url = matched_url or f"https://www.youtube.com/results?search_query={quote_plus(clean)}"
        self.last_active_app = "youtube"

        open_yt = self.window_ctrl.find_window("youtube") if reuse_open else None
        profile_info = resolve_app_browser_profile(
            app_name="youtube",
            app_index=self.app_index,
            open_win=open_yt,
            last_launched_entry=self._last_launched_targets.get("youtube"),
            matched_history_profile_dir=matched_profile_dir,
        )
        mode = profile_info.get("mode", "default_browser")
        b_exe = str(profile_info.get("browser_exe", "") or "")
        prof_dir = str(profile_info.get("profile_directory", "") or "")
        user_data_dir = str(profile_info.get("user_data_dir", "") or "")

        # Trường hợp A: Phần mềm YouTube đang mở là ứng dụng native độc lập (không phải Edge/Chrome/Brave)
        if mode == "native_open_window" and open_yt is not None:
            msg = self.window_ctrl.interact_youtube_window(
                open_yt,
                search_text=matched_title,
                exact_url=None,
                auto_play_first=False,
                restore_user_focus=non_intrusive,
            )
            return f"{msg}{history_note}"

        # Trường hợp B: Shortcut YouTube cài sẵn là phần mềm native độc lập và chưa mở
        if mode == "native_shortcut" and profile_info.get("shortcut_entry") is not None:
            try:
                ent = profile_info["shortcut_entry"]
                self._launch_index_entry(ent)
                self._last_launched_targets["youtube"] = ent
                yt_win = self.window_ctrl.wait_for_window("youtube", timeout_sec=5.5)
                if yt_win is not None:
                    time.sleep(1.0)
                    msg = self.window_ctrl.interact_youtube_window(
                        yt_win,
                        search_text=matched_title,
                        exact_url=None,
                        auto_play_first=False,
                        restore_user_focus=non_intrusive,
                    )
                    return f"Đã mở phần mềm {ent[0]}. {msg}{history_note}"
            except OSError:
                pass

        eddie_hwnd = self._current_eddie_hwnd()
        fg_hwnd = get_foreground_hwnd()
        eddie_is_fg = bool(eddie_hwnd and fg_hwnd == eddie_hwnd)
        open_in_bg = bool(non_intrusive and not eddie_is_fg)

        # Trường hợp C: YouTube là ứng dụng web (Edge / Chrome / Brave / Cốc Cốc PWA) ĐANG MỞ
        if open_yt is not None:
            yt_hwnd = int(open_yt["hwnd"])
            yt_title = str(open_yt.get("title", ""))
            is_standalone_yt = not self.window_ctrl.is_browser_window_title(yt_title)
            if is_standalone_yt and (prefer_installed or prefer_app_win):
                saved_placement = self.window_ctrl.get_window_placement_info(yt_hwnd)
                win_pos = None
                win_size = None
                start_max = False
                if saved_placement:
                    start_max = bool(saved_placement.get("is_maximized", False))
                    mon_info = saved_placement.get("monitor")
                    if start_max and mon_info and mon_info.get("work"):
                        wx, wy, _ww, _wh = mon_info["work"]
                        win_pos = (int(wx), int(wy))
                    else:
                        win_pos = (int(saved_placement.get("x", 0)), int(saved_placement.get("y", 0)))
                        win_size = (int(saved_placement.get("w", 1100)), int(saved_placement.get("h", 700)))

                self.window_ctrl.close_window_gracefully(yt_hwnd)
                time.sleep(0.12)
                self._open_url_smart(
                    target_url,
                    prefer_app_window=True,
                    background=open_in_bg,
                    browser_exe=b_exe,
                    profile_directory=prof_dir,
                    user_data_dir=user_data_dir,
                    window_pos=win_pos,
                    window_size=win_size,
                    start_maximized=start_max,
                )
                if saved_placement:
                    self.window_ctrl.reapply_placement_async(
                        "youtube",
                        saved_placement=saved_placement,
                        exclude_hwnd=yt_hwnd,
                        activate=not open_in_bg,
                    )
                return f'Đã phát ngay video "{matched_title}" trên đúng phần mềm YouTube & đúng màn hình cũ (giữ nguyên chuột){history_note}.'

            if self.window_ctrl.is_browser_window_title(yt_title):
                self._open_url_smart(
                    target_url,
                    prefer_app_window=False,
                    background=open_in_bg,
                    browser_exe=b_exe,
                    profile_directory=prof_dir,
                    user_data_dir=user_data_dir,
                )
                return f'Đã phát ngay video "{matched_title}" ngay trên trình duyệt YouTube đang mở (giữ nguyên tài khoản & chuột){history_note}.'

        # Trường hợp D: YouTube chưa mở -> mở trực tiếp bằng ĐÚNG trình duyệt & ĐÚNG hồ sơ đã đăng nhập
        self._open_url_smart(
            target_url,
            prefer_app_window=(prefer_installed or prefer_app_win),
            background=open_in_bg,
            browser_exe=b_exe,
            profile_directory=prof_dir,
            user_data_dir=user_data_dir,
        )
        if not open_in_bg:
            self.window_ctrl.bring_new_app_to_front_async("youtube", eddie_hwnd=eddie_hwnd)
        if matched_url:
            return f'Đã phát ngay video "{matched_title}" trên phần mềm YouTube đã đăng nhập (giữ nguyên chuột){history_note}.'
        return f'Đã mở tìm kiếm YouTube cho "{clean}" trên đúng tài khoản của bạn.'

    # ------------------------------------------------------------------
    # 3. Tương tác với các phần mềm đang mở trên máy tính
    # ------------------------------------------------------------------
    def list_open_windows(self) -> str:
        wins = self.window_ctrl.list_open_windows()
        if not wins:
            return "Hiện không thấy cửa sổ phần mềm nào khác đang mở."
        lines = ["Các phần mềm đang mở trên máy:"]
        for idx, w in enumerate(wins[:15], start=1):
            proc = w.get("process") or ""
            proc_tag = f" ({proc})" if proc else ""
            lines.append(f"  {idx}. {w['title']}{proc_tag}")
        return "\n".join(lines)

    def focus_app(self, app_name: str) -> str:
        raw = app_name.strip().strip(".,!?\"'")
        if not raw:
            return "Lỗi: Bạn chưa nêu tên phần mềm cần chuyển sang."
        win = self.window_ctrl.find_window(raw)
        if win is None:
            return f"Hiện không thấy cửa sổ '{raw}' đang mở. Bạn có muốn nói 'mở {raw}' để khởi chạy không?"
        self.window_ctrl.focus_window(int(win["hwnd"]))
        self.last_active_app = raw.lower()
        return f'Đã chuyển sang cửa sổ đang mở: "{win["title"]}".'

    def _ensure_app_window(self, target: str) -> Optional[Dict[str, object]]:
        win = self.window_ctrl.find_window(target)
        if win is not None:
            return win
        if self.config.get("prefer_installed_apps", True):
            opened = self.try_open_known_target(target)
            if opened is not None:
                return self.window_ctrl.wait_for_window(target, timeout_sec=5.5)
        return None

    def search_in_app(self, app_name: str, query: str) -> str:
        target = app_name.strip() or self.last_active_app
        if not target:
            return "Lỗi: Chưa xác định được phần mềm cần tìm kiếm."
        if "youtube" in target.lower():
            return self.open_youtube_search(query, auto_play=False)

        win = self._ensure_app_window(target)
        if win is None:
            return f"Không tìm thấy cửa sổ hoặc phần mềm cài sẵn '{target}' trên máy."
        self.last_active_app = target.lower()
        return self.window_ctrl.search_inside_window(win, target, query)

    def type_in_app(self, app_name: str, text: str) -> str:
        target = app_name.strip() or self.last_active_app
        if not target:
            return self.ui_type(text)
        win = self._ensure_app_window(target)
        if win is None:
            return f"Không tìm thấy cửa sổ hoặc phần mềm cài sẵn '{target}' trên máy."
        self.last_active_app = target.lower()
        return self.window_ctrl.type_inside_window(win, text)

    def hotkey_in_app(self, app_name: str, keys: List[str]) -> str:
        target = app_name.strip() or self.last_active_app
        if not target:
            return self.ui_hotkey(keys)
        win = self.window_ctrl.find_window(target)
        if win is None:
            return f"Phần mềm '{target}' hiện chưa mở trên máy."
        self.last_active_app = target.lower()
        return self.window_ctrl.hotkey_inside_window(win, keys)

    def control_media(self, action: str, app_name: str = "") -> str:
        target_win = None
        if app_name.strip():
            target_win = self.window_ctrl.find_window(app_name.strip())
        elif self.last_active_app:
            target_win = self.window_ctrl.find_window(self.last_active_app)
        if target_win is None:
            target_win = self.window_ctrl.find_window("youtube") or self.window_ctrl.find_window("spotify")
        return self.window_ctrl.control_media_in_window(action, target_win=target_win)

    def list_top_youtube_history(self, limit: int = 8) -> str:
        if not self.config.get("allow_browser_history_scan", True):
            return "Tính năng quét lịch sử YouTube đang tắt trong Cài đặt."
        items = self.yt_scanner.collect_youtube_items()[:limit]
        if not items:
            return "Không tìm thấy lịch sử xem YouTube nào trên Edge/Chrome/Brave ở máy này."
        lines = ["Các video YouTube bạn hay xem nhất:"]
        for idx, it in enumerate(items, start=1):
            star = " ★" if it.get("bookmarked") else ""
            lines.append(f"  {idx}. {it['title']} ({it['visit_count']} lần){star}")
        return "\n".join(lines)

    def close_app(self, app_name: str, dry_run: bool = False) -> str:
        raw = app_name.strip().lower()
        if not raw:
            return "Lỗi: Bạn chưa nhập tên ứng dụng cần đóng."

        apps_map: Dict[str, str] = self.config.get("apps", {})
        mapped = apps_map.get(raw, raw)
        exe_hint = Path(mapped).name.lower()
        exe_hint_exe = exe_hint if exe_hint.endswith(".exe") else f"{exe_hint}.exe"

        if exe_hint_exe in PROTECTED_PROCESSES:
            return f"Từ chối đóng '{exe_hint_exe}' vì đây là tiến trình hệ thống quan trọng của Windows."

        matched: List[Any] = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info["name"] or "").lower()
                if pname == exe_hint_exe or raw in pname:
                    if pname not in PROTECTED_PROCESSES:
                        matched.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if not matched:
            return f"Không tìm thấy ứng dụng '{app_name}' đang chạy."

        if dry_run:
            names = ", ".join(sorted({p.info["name"] for p in matched}))
            return f"[Chạy thử] Sẽ đóng {len(matched)} tiến trình khớp với '{app_name}': {names}."

        closed = 0
        denied = 0
        for proc in matched:
            try:
                proc.terminate()
                closed += 1
            except psutil.AccessDenied:
                denied += 1
            except psutil.NoSuchProcess:
                continue

        msg = f"Đã gửi lệnh đóng {closed} tiến trình của '{app_name}'."
        if denied:
            msg += f" ({denied} tiến trình yêu cầu quyền Administrator)."
        return msg

    @staticmethod
    def _find_specific_browser_exe(browser_key: str) -> Optional[str]:
        b = (browser_key or "").strip().lower()
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates_map: Dict[str, List[Optional[str]]] = {
            "edge": [
                shutil.which("msedge"),
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ],
            "chrome": [
                shutil.which("chrome"),
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                str(Path(local_app) / "Google" / "Chrome" / "Application" / "chrome.exe") if local_app else None,
            ],
            "firefox": [
                shutil.which("firefox"),
                r"C:\Program Files\Mozilla Firefox\firefox.exe",
                r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            ],
            "brave": [
                shutil.which("brave"),
                r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
                str(Path(local_app) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe") if local_app else None,
            ],
            "coccoc": [
                str(Path(local_app) / "CocCoc" / "Browser" / "Application" / "browser.exe") if local_app else None,
                r"C:\Program Files\CocCoc\Browser\Application\browser.exe",
            ],
        }
        for cand in candidates_map.get(b, []):
            if cand and Path(cand).exists():
                return cand
        return None

    def open_web(self, query_or_url: str, browser: str = "default") -> str:
        text = query_or_url.strip()
        if not text:
            return "Lỗi: Chưa có địa chỉ web hoặc từ khóa tìm kiếm."

        websites_map: Dict[str, str] = self.config.get("websites", {})
        if text.lower() in websites_map:
            url = websites_map[text.lower()]
            action_desc = f"mở {text}"
        elif text.startswith(("http://", "https://")):
            url = text
            action_desc = f"mở {url}"
        elif "." in text and " " not in text:
            url = f"https://{text}"
            action_desc = f"mở {url}"
        else:
            url = f"https://www.google.com/search?q={quote_plus(text)}"
            action_desc = f'tìm kiếm "{text}"'

        b_key = (browser or "default").strip().lower()
        browser_names = {
            "edge": "Microsoft Edge",
            "chrome": "Google Chrome",
            "firefox": "Mozilla Firefox",
            "brave": "Brave",
            "coccoc": "Cốc Cốc",
        }
        try:
            if b_key in browser_names:
                exe = self._find_specific_browser_exe(b_key)
                if exe:
                    subprocess.Popen([exe, url])
                    return f"Đã {action_desc} bằng {browser_names[b_key]}."
                if os.name == "nt" and b_key == "edge":
                    subprocess.Popen(f'start "" "microsoft-edge:{url}"', shell=True)
                    return f"Đã {action_desc} bằng Microsoft Edge."
            webbrowser.open(url)
            return f"Đã {action_desc} trên trình duyệt: {url}"
        except Exception as exc:
            return f"Lỗi khi mở trình duyệt: {exc}"

    def set_volume(self, mode: str, steps: int = 5) -> str:
        try:
            user32 = ctypes.windll.user32
            mode_low = mode.lower()
            if mode_low == "mute":
                user32.keybd_event(VK_VOLUME_MUTE, 0, 0, 0)
                user32.keybd_event(VK_VOLUME_MUTE, 0, 2, 0)
                return "Đã bật/tắt tiếng (Mute) hệ thống."

            vk = VK_VOLUME_UP if mode_low == "up" else VK_VOLUME_DOWN
            presses = max(1, min(50, int(steps) // 2 or 1))
            for _ in range(presses):
                user32.keybd_event(vk, 0, 0, 0)
                user32.keybd_event(vk, 0, 2, 0)
                time.sleep(0.02)
            label = "tăng" if mode_low == "up" else "giảm"
            return f"Đã {label} âm lượng khoảng {presses * 2}%."
        except Exception as exc:
            return f"Lỗi khi điều chỉnh âm lượng: {exc}"

    def set_brightness(self, level: int) -> str:
        try:
            import screen_brightness_control as sbc
        except ImportError:
            return "Lỗi: Chưa cài thư viện 'screen-brightness-control'."
        try:
            clamped = max(0, min(100, int(level)))
            sbc.set_brightness(clamped)
            return f"Đã đặt độ sáng màn hình ở mức {clamped}%."
        except Exception as exc:
            return (
                f"Không thể chỉnh độ sáng màn hình ({exc}). "
                "Lưu ý: Một số màn hình rời không bật DDC/CI có thể không hỗ trợ chỉnh bằng phần mềm."
            )

    def toggle_wifi(self, enable: bool, interface_name: str = "Wi-Fi", dry_run: bool = False) -> str:
        state = "enabled" if enable else "disabled"
        action_vn = "bật" if enable else "tắt"
        if dry_run:
            return f"[Chạy thử] Sẽ chạy lệnh {action_vn} card mạng '{interface_name}'."

        try:
            proc = subprocess.run(
                ["netsh", "interface", "set", "interface", interface_name, f"admin={state}"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0:
                return f"Đã {action_vn} {interface_name} thành công."
            err = (proc.stderr or proc.stdout).strip()
            return (
                f"Không thể {action_vn} {interface_name}. "
                f"Windows yêu cầu chạy bằng quyền Administrator (Run as administrator). Chi tiết: {err}"
            )
        except Exception as exc:
            return f"Lỗi khi thay đổi trạng thái Wi-Fi: {exc}"

    def lock_screen(self, dry_run: bool = False) -> str:
        if dry_run:
            return "[Chạy thử] Sẽ khóa màn hình Windows ngay lập tức."
        try:
            ctypes.windll.user32.LockWorkStation()
            return "Đã khóa màn hình Windows."
        except Exception as exc:
            return f"Lỗi khi khóa màn hình: {exc}"

    def shutdown_pc(self, delay_sec: int = 5, dry_run: bool = False) -> str:
        sec = max(0, min(86400, int(delay_sec)))
        if dry_run:
            return f"[Chạy thử] Sẽ tắt máy tính Windows sau {sec} giây."
        if os.name != "nt":
            return "Tính năng tắt máy tính chỉ hỗ trợ trên Windows."
        try:
            subprocess.run(
                ["shutdown", "/s", "/t", str(sec)],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if sec == 0:
                return "Đang tắt máy tính ngay lập tức."
            return f"Sẽ tắt máy tính sau {sec} giây. Nói 'hủy tắt máy' nếu bạn đổi ý."
        except Exception as exc:
            return f"Lỗi khi thực hiện tắt máy tính: {exc}"

    def sleep_pc(self, dry_run: bool = False) -> str:
        if dry_run:
            return "[Chạy thử] Sẽ đưa máy tính vào chế độ ngủ (Sleep)."
        if os.name != "nt":
            return "Tính năng ngủ máy tính chỉ hỗ trợ trên Windows."
        try:
            ok = ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
            if ok:
                return "Đã đưa máy tính vào chế độ ngủ (Sleep)."
        except Exception:
            pass
        try:
            subprocess.Popen(
                ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return "Đã gửi lệnh đưa máy tính vào chế độ ngủ (Sleep)."
        except Exception as exc:
            return f"Lỗi khi đưa máy tính vào chế độ ngủ: {exc}"

    def restart_pc(self, delay_sec: int = 5, dry_run: bool = False) -> str:
        sec = max(0, min(86400, int(delay_sec)))
        if dry_run:
            return f"[Chạy thử] Sẽ khởi động lại máy tính sau {sec} giây."
        if os.name != "nt":
            return "Tính năng khởi động lại chỉ hỗ trợ trên Windows."
        try:
            subprocess.run(
                ["shutdown", "/r", "/t", str(sec)],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return f"Sẽ khởi động lại máy tính sau {sec} giây. Nói 'hủy tắt máy' để dừng."
        except Exception as exc:
            return f"Lỗi khi khởi động lại máy tính: {exc}"

    def cancel_shutdown(self, dry_run: bool = False) -> str:
        if dry_run:
            return "[Chạy thử] Sẽ hủy lệnh tắt máy đang chờ."
        if os.name != "nt":
            return "Chỉ hỗ trợ trên Windows."
        try:
            proc = subprocess.run(
                ["shutdown", "/a"],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0:
                return "Đã hủy lệnh tắt máy / khởi động lại thành công."
            return "Hiện không có lệnh tắt máy nào đang đếm ngược."
        except Exception as exc:
            return f"Lỗi khi hủy lệnh tắt máy: {exc}"

    def ui_type(self, text: str, delay_sec: float = 0.6) -> str:
        try:
            time.sleep(delay_sec)
            self.window_ctrl.paste_utf8_text(text, press_enter=False)
            return f'Đã nhập văn bản: "{text}"'
        except Exception as exc:
            return f"Lỗi khi nhập văn bản tự động: {exc}"

    def ui_hotkey(self, keys: List[str], delay_sec: float = 0.4) -> str:
        cleaned = [k.strip().lower() for k in keys if k.strip()]
        if not cleaned:
            return "Lỗi: Chưa chỉ định tổ hợp phím."
        try:
            import pyautogui
            time.sleep(delay_sec)
            pyautogui.hotkey(*cleaned)
            return f"Đã bấm tổ hợp phím: {' + '.join(cleaned)}"
        except Exception as exc:
            return f"Lỗi khi bấm phím tắt ({cleaned}): {exc}"

    def ui_click(self, x: int, y: int, clicks: int = 1) -> str:
        try:
            import pyautogui
            pyautogui.click(x=int(x), y=int(y), clicks=int(clicks))
            return f"Đã click ({clicks} lần) tại tọa độ ({x}, {y})."
        except Exception as exc:
            return f"Lỗi khi click chuột tại ({x}, {y}): {exc}"

    @staticmethod
    def _create_backup(path: Path) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = path.with_name(f"{path.name}.{stamp}.bak")
        shutil.copy2(path, backup_path)
        return backup_path

    def edit_text_file(
        self, file_path: str, find_text: str, replace_text: str, dry_run: bool = False
    ) -> str:
        target = Path(file_path).expanduser()
        if not target.exists() or not target.is_file():
            return f"Lỗi: Không tìm thấy file tại '{target}'."

        try:
            content = target.read_text(encoding="utf-8")
        except PermissionError:
            return f"Lỗi quyền truy cập: Không thể đọc '{target}'. Hãy thử chạy với quyền Administrator."
        except UnicodeDecodeError:
            return f"Lỗi định dạng: File '{target}' không phải file văn bản UTF-8."

        count = content.count(find_text)
        if count == 0:
            return f"Không tìm thấy đoạn văn bản \"{find_text}\" trong file '{target.name}'."

        if dry_run:
            return (
                f"[Chạy thử] Tìm thấy {count} vị trí chứa \"{find_text}\" trong '{target}'. "
                f"Nếu chạy thật sẽ sao lưu .bak và đổi thành \"{replace_text}\"."
            )

        try:
            backup = self._create_backup(target)
            updated = content.replace(find_text, replace_text)
            target.write_text(updated, encoding="utf-8")
            return (
                f"Đã cập nhật {count} vị trí trong '{target.name}'.\n"
                f"Bản sao lưu an toàn: {backup}"
            )
        except PermissionError:
            return f"Lỗi quyền ghi: Không thể sửa '{target}'. Hãy đóng phần mềm đang khóa file này."
        except OSError as exc:
            return f"Lỗi khi ghi file '{target}': {exc}"

    def edit_json_config(
        self, file_path: str, key_path: str, new_value: Any, dry_run: bool = False
    ) -> str:
        target = Path(file_path).expanduser()
        if not target.exists():
            return f"Lỗi: Không tìm thấy file JSON '{target}'."

        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return f"Lỗi cú pháp JSON trong '{target.name}': {exc}"
        except OSError as exc:
            return f"Lỗi đọc file '{target}': {exc}"

        keys = [k.strip() for k in key_path.split(".") if k.strip()]
        if not keys:
            return "Lỗi: Đường dẫn khóa JSON không hợp lệ."

        parsed_val = new_value
        if isinstance(new_value, str):
            low = new_value.strip().lower()
            if low == "true":
                parsed_val = True
            elif low == "false":
                parsed_val = False
            else:
                try:
                    parsed_val = int(new_value) if "." not in new_value else float(new_value)
                except ValueError:
                    parsed_val = new_value

        if dry_run:
            return f"[Chạy thử] Sẽ sao lưu '{target.name}' và đặt khóa '{key_path}' = {parsed_val!r}."

        cursor = data
        for k in keys[:-1]:
            if not isinstance(cursor, dict):
                return f"Lỗi cấu trúc: Không thể đi sâu vào khóa '{k}' vì phần tử cha không phải đối tượng JSON."
            cursor = cursor.setdefault(k, {})

        old_val = cursor.get(keys[-1], "<chưa tồn tại>")
        cursor[keys[-1]] = parsed_val

        try:
            backup = self._create_backup(target)
            target.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            return (
                f"Đã sửa '{key_path}' trong '{target.name}' từ {old_val!r} -> {parsed_val!r}.\n"
                f"Bản sao lưu: {backup}"
            )
        except OSError as exc:
            return f"Lỗi khi lưu file JSON '{target}': {exc}"

    def find_files(self, directory: str, keyword: str, limit: int = 20) -> str:
        root = Path(directory).expanduser()
        if not root.exists() or not root.is_dir():
            return f"Lỗi: Thư mục '{root}' không tồn tại."

        matches: List[str] = []
        kw = keyword.lower()
        try:
            for item in root.rglob("*"):
                if kw in item.name.lower():
                    matches.append(str(item))
                    if len(matches) >= limit:
                        break
        except PermissionError:
            pass

        if not matches:
            return f"Không tìm thấy file nào khớp '{keyword}' trong '{root}'."
        joined = "\n".join(f"- {p}" for p in matches)
        return f"Tìm thấy {len(matches)} kết quả (tối đa {limit}):\n{joined}"

    def create_folder(self, folder_path: str, dry_run: bool = False) -> str:
        target = Path(folder_path).expanduser()
        if dry_run:
            return f"[Chạy thử] Sẽ tạo thư mục: {target}"
        try:
            target.mkdir(parents=True, exist_ok=True)
            return f"Đã tạo thư mục: {target}"
        except PermissionError:
            return f"Lỗi quyền truy cập: Không thể tạo thư mục tại '{target}'."
        except OSError as exc:
            return f"Lỗi tạo thư mục '{target}': {exc}"

    def rename_path(self, old_path: str, new_name: str, dry_run: bool = False) -> str:
        src = Path(old_path).expanduser()
        if not src.exists():
            return f"Lỗi: Không tìm thấy '{src}'."
        dst = src.with_name(new_name)
        if dst.exists():
            return f"Lỗi: Đích '{dst}' đã tồn tại, hủy đổi tên để tránh mất dữ liệu."
        if dry_run:
            return f"[Chạy thử] Sẽ đổi tên '{src.name}' -> '{dst.name}'."
        try:
            src.rename(dst)
            return f"Đã đổi tên thành công: '{src.name}' -> '{dst.name}'."
        except OSError as exc:
            return f"Lỗi khi đổi tên: {exc}"

    def organize_folder(self, directory: str, dry_run: bool = False) -> str:
        root = Path(directory).expanduser()
        if not root.exists() or not root.is_dir():
            return f"Lỗi: Thư mục '{root}' không tồn tại."

        files = [f for f in root.iterdir() if f.is_file() and not f.name.endswith(".bak")]
        if not files:
            return f"Thư mục '{root}' không có file rời nào để sắp xếp."

        plan: List[Tuple[Path, Path]] = []
        for f in files:
            ext = f.suffix.lower()
            category = "Others"
            for cat_name, exts in FILE_CATEGORIES.items():
                if ext in exts:
                    category = cat_name
                    break
            dest_dir = root / category
            dest_file = dest_dir / f.name
            if dest_file.exists():
                stamp = datetime.now().strftime("%H%M%S")
                dest_file = dest_dir / f"{f.stem}_{stamp}{f.suffix}"
            plan.append((f, dest_file))

        if dry_run:
            preview = "\n".join(f"- {s.name} -> {d.parent.name}/{d.name}" for s, d in plan[:15])
            extra = f"\n... và {len(plan) - 15} file khác." if len(plan) > 15 else ""
            return f"[Chạy thử] Sẽ phân loại {len(plan)} file trong '{root}':\n{preview}{extra}"

        moved = 0
        errors = 0
        undo_log: List[Dict[str, str]] = []
        for src, dst in plan:
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                undo_log.append({"from": str(src), "to": str(dst)})
                moved += 1
            except OSError:
                errors += 1

        log_path = root / f"_organize_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        try:
            log_path.write_text(json.dumps(undo_log, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

        return (
            f"Đã sắp xếp xong {moved}/{len(plan)} file (lỗi: {errors}).\n"
            f"Nhật ký đối chiếu vị trí cũ: {log_path.name}"
        )

    def run_macro(
        self, macro_name: str, execute_fn: Callable[[str, bool], str], dry_run: bool = False
    ) -> str:
        macros: Dict[str, List[str]] = self.config.get("macros", {})
        key = macro_name.strip().lower()
        steps = macros.get(key)
        if not steps:
            available = ", ".join(macros.keys()) if macros else "(chưa có)"
            return f"Không tìm thấy macro '{macro_name}'. Các macro hiện có: {available}."

        outputs = [f"Bắt đầu chạy macro '{key}' ({len(steps)} bước):"]
        for idx, cmd in enumerate(steps, start=1):
            res = execute_fn(cmd, dry_run)
            outputs.append(f"  [{idx}/{len(steps)}] {cmd} -> {res}")
            if not dry_run:
                time.sleep(0.5)
        return "\n".join(outputs)
