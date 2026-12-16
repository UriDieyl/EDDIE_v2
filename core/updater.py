"""Hệ thống kiểm tra và cập nhật trực tiếp từ GitHub Releases mà không mất dữ liệu cài đặt."""

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from core.version import APP_VERSION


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


class GitHubUpdater:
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
                        "Hãy đảm bảo kho GitHub ở chế độ Public và đã tạo ít nhất 1 Release (tag v...)."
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
        exe_url = ""
        exe_name = ""

        for asset in assets:
            name = str(asset.get("name", ""))
            dl = str(asset.get("browser_download_url", ""))
            low = name.lower()
            if low.endswith(".exe") and ("setup" in low or "installer" in low):
                installer_url = dl
                installer_name = name
            elif low.endswith(".exe"):
                exe_url = dl
                exe_name = name

        chosen_url = installer_url or exe_url
        chosen_name = installer_name or exe_name
        is_installer = bool(installer_url)

        return {
            "ok": True,
            "has_update": is_newer_version(tag_name, self.current_version),
            "current_version": self.current_version,
            "latest_version": tag_name,
            "release_notes": notes,
            "download_url": chosen_url,
            "asset_name": chosen_name,
            "is_installer": is_installer,
            "html_url": str(data.get("html_url", "")),
        }

    def download_and_apply(
        self,
        download_url: str,
        asset_name: str,
        is_installer: bool,
        on_progress: Optional[Callable[[str], None]] = None,
    ) -> Tuple[bool, str]:
        if not download_url:
            return False, "Bản phát hành trên GitHub chưa đính kèm file cài đặt .exe."

        temp_dir = Path(tempfile.gettempdir()) / "EDDIEAssistant_Update"
        temp_dir.mkdir(parents=True, exist_ok=True)
        dest_file = temp_dir / (asset_name or "EDDIEAssistant_Update.exe")

        if on_progress:
            on_progress(f"Đang tải bản cập nhật {dest_file.name}...")

        try:
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": f"EDDIEAssistant/{self.current_version}"},
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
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
            return False, f"Lỗi khi tải bản cập nhật: {exc}"

        if os.name != "nt":
            return False, "Tự động cài đặt bản cập nhật chỉ chạy trên Windows."

        try:
            if is_installer:
                subprocess.Popen(
                    [
                        str(dest_file),
                        "/VERYSILENT",
                        "/SUPPRESSMSGBOXES",
                        "/CLOSEAPPLICATIONS",
                        "/NORESTART",
                    ],
                    close_fds=True,
                )
                return True, "Đã tải xong bộ cài đặt! Phần mềm sẽ tự động nâng cấp và mở lại sau vài giây..."

            if getattr(sys, "frozen", False):
                current_exe = Path(sys.executable).resolve()
                bat_path = temp_dir / "apply_update.bat"
                bat_content = (
                    "@echo off\r\n"
                    "timeout /t 2 /nobreak >nul\r\n"
                    f'copy /Y "{dest_file}" "{current_exe}" >nul\r\n'
                    f'start "" "{current_exe}"\r\n'
                    'del "%~f0"\r\n'
                )
                bat_path.write_text(bat_content, encoding="utf-8")
                subprocess.Popen(["cmd.exe", "/c", str(bat_path)], close_fds=True)
                return True, "Đã tải xong bản mới! Phần mềm sẽ tự khởi động lại để hoàn tất cập nhật..."

            return False, (
                f"Bạn đang chạy trực tiếp từ mã nguồn Python (không phải bản .exe đã cài). "
                f"File cập nhật đã được tải về tại: {dest_file}"
            )
        except Exception as exc:
            return False, f"Không thể khởi chạy trình cập nhật: {exc}"
