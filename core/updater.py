"""Hệ thống kiểm tra và cập nhật trực tiếp từ GitHub Releases ổn định (không xung đột khóa file)."""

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

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0)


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


def build_windows_update_batch(
    dest_file: Path,
    is_installer: bool,
    current_exe: Optional[Path],
    log_file: Path,
) -> str:
    """Tạo script .bat cập nhật an toàn:
    1. Chờ EDDIEAssistant.exe thoát hoàn toàn (tránh lỗi khóa file khi ghi đè).
    2. Chạy bộ cài đặt (hiện thanh tiến trình /SILENT) hoặc chép đè file .exe có thử lại.
    3. Tự khởi động lại phiên bản EDDIE mới sau khi cài xong.
    """
    exe_name = current_exe.name if current_exe else "EDDIEAssistant.exe"
    cur_dir = str(current_exe.parent) if current_exe else ""
    is_installed_dir = bool(
        current_exe and any((current_exe.parent / u).exists() for u in ("unins000.exe", "unins001.exe"))
    )

    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "setlocal enabledelayedexpansion",
        # Chờ tiến trình EDDIE hiện tại thoát hoàn toàn (tối đa 5 giây, sau đó đóng cưỡng bức)
        "set /a tries=0",
        ":wait_exit",
        f'tasklist /FI "IMAGENAME eq {exe_name}" 2>nul | find /I "{exe_name}" >nul',
        "if errorlevel 1 goto exited",
        "set /a tries+=1",
        "if !tries! GEQ 5 (",
        f'  taskkill /F /IM "{exe_name}" >nul 2>nul',
        "  timeout /t 1 /nobreak >nul",
        "  goto exited",
        ")",
        "timeout /t 1 /nobreak >nul",
        "goto wait_exit",
        ":exited",
        "timeout /t 1 /nobreak >nul",
    ]

    if is_installer:
        dir_arg = f' /DIR="{cur_dir}"' if is_installed_dir and cur_dir else ""
        lines.extend(
            [
                f'start "" /wait "{dest_file}" /SILENT /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS /NORESTART /LOG="{log_file}"{dir_arg}',
                "timeout /t 1 /nobreak >nul",
                # Nếu bộ cài đặt chưa tự mở lại EDDIE thì tự tìm bản mới nhất để mở
                f'tasklist /FI "IMAGENAME eq {exe_name}" 2>nul | find /I "{exe_name}" >nul',
                "if not errorlevel 1 goto cleanup",
            ]
        )
        candidates = []
        if is_installed_dir and current_exe:
            candidates.append(str(current_exe))
        candidates.extend(
            [
                r"%LOCALAPPDATA%\Programs\EDDIE\EDDIEAssistant.exe",
                r"%LOCALAPPDATA%\Programs\EDDIEAssistant\EDDIEAssistant.exe",
                r"%ProgramFiles%\EDDIE\EDDIEAssistant.exe",
                r"%ProgramFiles%\EDDIEAssistant\EDDIEAssistant.exe",
            ]
        )
        for cand in candidates:
            lines.append(f'if exist "{cand}" ( start "" "{cand}" & goto cleanup )')
    else:
        target_exe = str(current_exe) if current_exe else ""
        lines.extend(
            [
                "set /a copy_tries=0",
                ":retry_copy",
                f'copy /Y "{dest_file}" "{target_exe}" >nul 2>nul',
                "if not errorlevel 1 goto launch_direct",
                "set /a copy_tries+=1",
                "if !copy_tries! LSS 6 (",
                "  timeout /t 1 /nobreak >nul",
                "  goto retry_copy",
                ")",
                ":launch_direct",
                f'if exist "{target_exe}" start "" "{target_exe}"',
            ]
        )

    lines.extend(
        [
            ":cleanup",
            'del "%~f0" >nul 2>nul',
            "exit /b 0",
        ]
    )
    return "\r\n".join(lines) + "\r\n"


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

        # Nếu đang chạy bản portable (không có unins000.exe cạnh file .exe) và Release có file EDDIEAssistant.exe rời,
        # ưu tiên chép đè trực tiếp file .exe đó để tránh cài ra thư mục khác!
        prefer_direct_exe = False
        if getattr(sys, "frozen", False):
            cur_dir = Path(sys.executable).resolve().parent
            has_uninstaller = any((cur_dir / u).exists() for u in ("unins000.exe", "unins001.exe"))
            if not has_uninstaller and exe_url:
                prefer_direct_exe = True

        if prefer_direct_exe:
            chosen_url, chosen_name, is_installer = exe_url, exe_name, False
        elif installer_url:
            chosen_url, chosen_name, is_installer = installer_url, installer_name, True
        else:
            chosen_url, chosen_name, is_installer = exe_url, exe_name, False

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
        dest_file = temp_dir / (asset_name or "EDDIE_Setup.exe")
        log_file = temp_dir / "install_update.log"

        if on_progress:
            on_progress(f"Đang tải bản cập nhật {dest_file.name}...")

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
            return False, f"Lỗi khi tải bản cập nhật: {exc}"

        if os.name != "nt":
            return False, "Tự động cài đặt bản cập nhật chỉ chạy trên Windows."

        if not is_installer and not getattr(sys, "frozen", False):
            return False, (
                f"Bạn đang chạy từ mã nguồn Python (không phải file .exe đã cài). "
                f"File cập nhật đã được tải về tại: {dest_file}"
            )

        try:
            current_exe = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else None
            bat_path = temp_dir / "apply_eddie_update.bat"
            bat_content = build_windows_update_batch(
                dest_file=dest_file,
                is_installer=is_installer,
                current_exe=current_exe,
                log_file=log_file,
            )
            bat_path.write_text(bat_content, encoding="utf-8")

            subprocess.Popen(
                ["cmd.exe", "/c", str(bat_path)],
                creationflags=CREATE_NO_WINDOW | DETACHED_PROCESS,
                close_fds=True,
            )
            return True, "Đã tải xong bản mới! EDDIE sẽ đóng, cài đè và tự động mở lại ngay sau khi hoàn tất..."
        except Exception as exc:
            return False, f"Không thể khởi chạy trình cập nhật: {exc}"
