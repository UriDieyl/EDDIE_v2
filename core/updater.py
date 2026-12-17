"""Hệ thống kiểm tra và cập nhật trực tiếp từ GitHub Releases ổn định (không treo cửa sổ find/cmd)."""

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
    """Tạo bản sao biến môi trường sạch (bỏ các biến tạm _PYI_* / _MEI* của PyInstaller)."""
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


def _ps_quote(value: str) -> str:
    """Escape chuỗi an toàn cho chuỗi nháy đơn của PowerShell."""
    return "'" + str(value).replace("'", "''") + "'"


def build_windows_update_ps1(
    dest_file: Path,
    is_installer: bool,
    current_exe: Optional[Path],
    log_file: Path,
    helper_log: Path,
) -> str:
    """Tạo script PowerShell cập nhật không bao giờ treo (thay thế hoàn toàn cmd + `tasklist | find`):
    1. Xóa sạch biến môi trường PyInstaller cũ.
    2. Chờ tiến trình EDDIE hiện tại thoát bằng Get-Process (tối đa 4 giây), sau đó Stop-Process -Force nếu còn kẹt.
    3. Chạy bộ cài đặt EDDIE_Setup.exe (hoặc chép đè .exe) và tự mở lại EDDIE qua explorer.exe.
    """
    proc_name = current_exe.stem if current_exe else "EDDIEAssistant"
    cur_dir = str(current_exe.parent) if current_exe else ""
    is_installed_dir = bool(
        current_exe and any((current_exe.parent / u).exists() for u in ("unins000.exe", "unins001.exe"))
    )

    lines = [
        "$ErrorActionPreference = 'SilentlyContinue'",
        f"$helperLog = {_ps_quote(str(helper_log))}",
        "function Write-Log([string]$msg) {",
        "  $ts = (Get-Date).ToString('HH:mm:ss')",
        "  Add-Content -Path $helperLog -Value \"[$ts] $msg\" -Encoding UTF8",
        "}",
        "Write-Log 'Bat dau trinh cap nhat EDDIE...'",
        # Xóa sạch biến môi trường tạm của PyInstaller
        "foreach ($k in @('_PYI_APPLICATION_HOME_DIR','_PYI_ARCHIVE_FILE','_PYI_PARENT_PROCESS_LEVEL','_PYI_SPLASH_IPC','_MEIPASS2','TCL_LIBRARY','TK_LIBRARY','PYTHONHOME','PYTHONPATH')) {",
        "  [Environment]::SetEnvironmentVariable($k, $null, 'Process')",
        "}",
        # Chờ EDDIEAssistant.exe thoát hoàn toàn bằng API .NET (không bao giờ treo pipe!)
        f"$procName = {_ps_quote(proc_name)}",
        "for ($i = 0; $i -lt 8; $i++) {",
        "  $procs = Get-Process -Name $procName -ErrorAction SilentlyContinue",
        "  if (-not $procs) { break }",
        "  Start-Sleep -Milliseconds 500",
        "}",
        "$still = Get-Process -Name $procName -ErrorAction SilentlyContinue",
        "if ($still) {",
        "  Write-Log 'Dong cuong buc tien trinh EDDIE cu...'",
        "  $still | Stop-Process -Force -ErrorAction SilentlyContinue",
        "  Start-Sleep -Milliseconds 800",
        "}",
    ]

    if is_installer:
        args_list = [
            "/SILENT",
            "/CLOSEAPPLICATIONS",
            "/FORCECLOSEAPPLICATIONS",
            "/NORESTART",
            f"/LOG={log_file}",
        ]
        if is_installed_dir and cur_dir:
            args_list.append(f"/DIR={cur_dir}")
        ps_args = ", ".join(_ps_quote(a) for a in args_list)

        candidate_paths = []
        if is_installed_dir and current_exe:
            candidate_paths.append(str(current_exe))
        candidate_paths.extend(
            [
                "$env:LOCALAPPDATA\\Programs\\EDDIE\\EDDIEAssistant.exe",
                "$env:LOCALAPPDATA\\Programs\\EDDIEAssistant\\EDDIEAssistant.exe",
                "$env:ProgramFiles\\EDDIE\\EDDIEAssistant.exe",
                "$env:ProgramFiles\\EDDIEAssistant\\EDDIEAssistant.exe",
            ]
        )

        lines.extend(
            [
                f"$setupExe = {_ps_quote(str(dest_file))}",
                f"$setupArgs = @({ps_args})",
                "Write-Log ('Chay bo cai dat: ' + $setupExe)",
                "$p = Start-Process -FilePath $setupExe -ArgumentList $setupArgs -Wait -PassThru",
                "Write-Log ('Bo cai dat ket thuc voi ma: ' + $p.ExitCode)",
                "Start-Sleep -Milliseconds 700",
                "$running = Get-Process -Name $procName -ErrorAction SilentlyContinue",
                "if (-not $running) {",
            ]
        )
        for cand in candidate_paths:
            expr = _ps_quote(cand) if not cand.startswith("$env:") else f'"{cand}"'
            lines.extend(
                [
                    f"  if (Test-Path {expr}) {{",
                    f"    Write-Log ('Khoi dong lai EDDIE tu: ' + {expr})",
                    f"    Start-Process 'explorer.exe' -ArgumentList {expr}",
                    "    break",
                    "  }",
                ]
            )
        lines.append("}")
    else:
        target_exe = str(current_exe) if current_exe else ""
        lines.extend(
            [
                f"$srcExe = {_ps_quote(str(dest_file))}",
                f"$dstExe = {_ps_quote(target_exe)}",
                "$copied = $false",
                "for ($j = 0; $j -lt 8; $j++) {",
                "  try {",
                "    Copy-Item -Path $srcExe -Destination $dstExe -Force -ErrorAction Stop",
                "    $copied = $true",
                "    break",
                "  } catch {",
                "    Start-Sleep -Milliseconds 600",
                "  }",
                "}",
                "Write-Log ('Ket qua chep de EXE: ' + $copied)",
                "if (Test-Path $dstExe) {",
                "  Start-Process 'explorer.exe' -ArgumentList $dstExe",
                "}",
            ]
        )

    lines.extend(
        [
            "Write-Log 'Hoan tat trinh cap nhat.'",
            "Remove-Item -Path $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue",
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

        if installer_url:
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
        helper_log = temp_dir / "updater_helper.log"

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
            ps1_path = temp_dir / "apply_eddie_update.ps1"
            ps1_content = build_windows_update_ps1(
                dest_file=dest_file,
                is_installer=is_installer,
                current_exe=current_exe,
                log_file=log_file,
                helper_log=helper_log,
            )
            ps1_path.write_text(ps1_content, encoding="utf-8-sig")

            # Chỉ dùng CREATE_NO_WINDOW (KHÔNG ghép với DETACHED_PROCESS) + DEVNULL để không bao giờ mở cửa sổ đen treo!
            subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-WindowStyle",
                    "Hidden",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(ps1_path),
                ],
                env=make_clean_subprocess_env(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                close_fds=True,
            )
            return True, "Đã tải xong bản mới! EDDIE sẽ đóng, cài đè gọn gàng và tự động mở lại ngay sau vài giây..."
        except Exception as exc:
            return False, f"Không thể khởi chạy trình cập nhật: {exc}"
