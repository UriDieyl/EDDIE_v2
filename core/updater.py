"""Hệ thống cập nhật trực tiếp từ GitHub Releases — khởi chạy thẳng EDDIE_Setup.exe không qua script trung gian."""

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.version import APP_VERSION

PYI_ENV_KEYS_TO_STRIP = (
    "_PYI_APPLICATION_HOME_DIR",
    "_PYI_ARCHIVE_FILE",
    "_PYI_PARENT_PROCESS_LEVEL",
    "_PYI_SPLASH_IPC",
    "_MEIPASS2",
    "TCL_LIBRARY",
    "TK_LIBRARY",
    "PYTHONHOME",
    "PYTHONPATH",
)


def make_clean_subprocess_env(base_env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Tạo bản sao biến môi trường sạch (loại bỏ biến tạm _PYI_* / _MEI* của PyInstaller)."""
    env = dict(os.environ if base_env is None else base_env)
    for key in list(env.keys()):
        ku = key.upper()
        if ku in PYI_ENV_KEYS_TO_STRIP or ku.startswith("_PYI_") or ku.startswith("_MEI"):
            env.pop(key, None)

    for path_key in ("PATH", "Path"):
        if path_key in env and env[path_key]:
            parts = [p for p in env[path_key].split(os.pathsep) if "_mei" not in p.lower()]
            env[path_key] = os.pathsep.join(parts)
    return env


def parse_version_tuple(ver_str: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", ver_str or "")
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums)


def is_newer_version(remote_ver: str, local_ver: str = APP_VERSION) -> bool:
    r_tup = parse_version_tuple(remote_ver)
    l_tup = parse_version_tuple(local_ver)
    max_len = max(len(r_tup), len(l_tup))
    r_pad = r_tup + (0,) * (max_len - len(r_tup))
    l_pad = l_tup + (0,) * (max_len - len(l_tup))
    return r_pad > l_pad


def build_direct_installer_cmd(
    installer_path: Path,
    log_file: Path,
    current_exe: Optional[Path] = None,
) -> List[str]:
    """Tạo lệnh khởi chạy trực tiếp bộ cài đặt Inno Setup (EDDIE_Setup.exe) không qua script trung gian."""
    cmd = [
        str(installer_path),
        "/SILENT",
        "/CLOSEAPPLICATIONS",
        "/FORCECLOSEAPPLICATIONS",
        "/NORESTART",
        f"/LOG={log_file}",
    ]
    if current_exe is not None:
        cur_dir = current_exe.parent
        is_installed_dir = any((cur_dir / u).exists() for u in ("unins000.exe", "unins001.exe"))
        if is_installed_dir:
            cmd.append(f"/DIR={cur_dir}")
    return cmd


def cleanup_legacy_temp_scripts(temp_dir: Path) -> None:
    """Dọn bỏ các file script cập nhật cũ còn sót trong thư mục tạm."""
    for old_name in ("apply_eddie_update.bat", "apply_update.bat", "apply_eddie_update.ps1"):
        p = temp_dir / old_name
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


class GitHubUpdater:
    """Kiểm tra và cài đặt trực tiếp EDDIE_Setup.exe từ GitHub Releases."""

    def __init__(self, repo: str, current_version: str = APP_VERSION) -> None:
        self.repo = (repo or "").strip().strip("/")
        self.current_version = current_version

    def check_latest(self) -> Dict[str, Any]:
        if not self.repo or "/" not in self.repo:
            return {
                "ok": False,
                "error": (
                    "Chưa cấu hình kho GitHub (dạng 'ten-tai-khoan/ten-repo'). "
                    "Hãy nhập trong phần Cài đặt trước khi kiểm tra cập nhật."
                ),
            }

        url = f"https://api.github.com/repos/{self.repo}/releases/latest"
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"EDDIEAssistant/{self.current_version}",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {
                    "ok": False,
                    "error": (
                        f"Không tìm thấy bản Release nào tại '{self.repo}' (HTTP 404). "
                        "Hãy đảm bảo kho GitHub ở chế độ Public và đã tạo ít nhất 1 Release."
                    ),
                }
            return {"ok": False, "error": f"Lỗi máy chủ GitHub (HTTP {exc.code})."}
        except urllib.error.URLError as exc:
            return {"ok": False, "error": f"Không thể kết nối GitHub ({exc.reason}). Kiểm tra mạng Internet."}

        tag_name = str(data.get("tag_name", "")).strip()
        notes = str(data.get("body", "")).strip()
        assets = data.get("assets", []) or []

        installer_url = ""
        installer_name = ""

        for asset in assets:
            name = str(asset.get("name", ""))
            dl = str(asset.get("browser_download_url", ""))
            low = name.lower()
            if low.endswith(".exe") and ("setup" in low or "installer" in low):
                installer_url = dl
                installer_name = name
                break

        return {
            "ok": True,
            "has_update": is_newer_version(tag_name, self.current_version),
            "current_version": self.current_version,
            "latest_version": tag_name,
            "release_notes": notes,
            "download_url": installer_url,
            "asset_name": installer_name,
            "is_installer": bool(installer_url),
            "html_url": str(data.get("html_url", "")),
        }

    def download_and_apply(
        self,
        download_url: str,
        asset_name: str,
        is_installer: bool = True,
        on_progress: Optional[Callable[[str], None]] = None,
    ) -> Tuple[bool, str]:
        if not download_url or not is_installer:
            return False, "Bản Release trên GitHub chưa đính kèm file cài đặt EDDIE_Setup.exe."

        temp_dir = Path(tempfile.gettempdir()) / "EDDIEAssistant_Update"
        temp_dir.mkdir(parents=True, exist_ok=True)
        cleanup_legacy_temp_scripts(temp_dir)

        dest_file = temp_dir / (asset_name or "EDDIE_Setup.exe")
        log_file = temp_dir / "install_update.log"

        if on_progress:
            on_progress(f"Đang tải bộ cài đặt {dest_file.name} từ GitHub...")

        try:
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": f"EDDIEAssistant/{self.current_version}"},
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                total = int(resp.headers.get("Content-Length", "0") or 0)
                downloaded = 0
                with dest_file.open("wb") as fp:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        fp.write(chunk)
                        downloaded += len(chunk)
                        if on_progress and total > 0:
                            pct = int(downloaded * 100 / total)
                            on_progress(f"Đang tải bản cập nhật: {pct}% ({downloaded // 1024} KB)...")
        except Exception as exc:
            return False, f"Lỗi khi tải bản cập nhật từ GitHub: {exc}"

        if os.name != "nt":
            return False, "Tự động cài đặt bản cập nhật chỉ hỗ trợ trên Windows."

        try:
            current_exe = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else None
            cmd = build_direct_installer_cmd(dest_file, log_file, current_exe=current_exe)
            subprocess.Popen(
                cmd,
                env=make_clean_subprocess_env(),
                close_fds=True,
            )
            return True, "Đã tải xong EDDIE_Setup.exe! Đang đóng EDDIE để tự động cài đặt bản mới..."
        except Exception as exc:
            return False, f"Không thể khởi chạy bộ cài đặt {dest_file.name}: {exc}"
