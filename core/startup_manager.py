"""Quản lý tính năng Khởi động cùng Windows qua Registry (HKCU - không cần quyền Admin)."""

import os
import sys
from pathlib import Path
from typing import Tuple

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "EDDIEAssistant"


def get_startup_command() -> str:
    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        return f'"{exe_path}" --minimized'
    python_exe = Path(sys.executable).resolve()
    pythonw = python_exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else python_exe
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{runner}" "{main_py}" --minimized'


def is_startup_enabled() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            return bool(str(val).strip())
    except OSError:
        return False


def set_startup_enabled(enable: bool) -> Tuple[bool, str]:
    if os.name != "nt":
        return False, "Tính năng khởi động cùng hệ thống chỉ hỗ trợ trên Windows."
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                cmd = get_startup_command()
                winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, cmd)
                return True, "Đã bật khởi động EDDIE cùng Windows (chạy ngầm sẵn sàng ở khay hệ thống)."
            try:
                winreg.DeleteValue(key, APP_REG_NAME)
            except FileNotFoundError:
                pass
            return True, "Đã tắt khởi động EDDIE cùng Windows."
    except OSError as exc:
        return False, f"Không thể cập nhật thiết lập khởi động Windows: {exc}"
