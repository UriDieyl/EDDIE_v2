"""Tối ưu hóa tài nguyên RAM, CPU và GPU toàn diện cho EDDIE trên Windows:
1. Giới hạn tối đa bộ nhớ cache & JS heap của nhân Edge WebView2 trước khi khởi tạo.
2. Thu gọn Working Set RAM của CẢ tiến trình Python LẪN toàn bộ tiến trình con Edge WebView2 (msedgewebview2.exe).
3. Hỗ trợ bật/tắt chế độ Efficiency Mode (EcoQoS) khi EDDIE chạy ngầm dưới khay hệ thống để CPU gần như bằng 0%.
"""

import ctypes
from ctypes import wintypes
import gc
import os
from typing import List

import psutil

PROCESS_SET_QUOTA = 0x0100
PROCESS_QUERY_INFORMATION = 0x0400
ProcessPowerThrottling = 4
PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1

WEBVIEW2_LOW_RAM_FLAGS = (
    "--js-flags=--max-old-space-size=64 "
    "--renderer-process-limit=1 "
    "--disk-cache-size=4194304 "
    "--media-cache-size=2097152 "
    "--disable-gpu-shader-disk-cache "
    "--disable-background-networking "
    "--disable-extensions "
    "--disable-component-update "
    "--disable-sync "
    "--disable-default-apps "
    "--disable-breakpad "
    "--disable-domain-reliability "
    "--disable-client-side-phishing-detection "
    "--no-first-run "
    "--no-pings "
    "--disable-speech-api "
    "--disable-features=msWebOOUI,msPdfOOUI,TranslateUI,OptimizationHints,MediaRouter,BackForwardCache"
)


class _PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.ULONG),
        ("ControlMask", wintypes.ULONG),
        ("StateMask", wintypes.ULONG),
    ]


def tune_python_gc() -> None:
    """Tinh chỉnh ngưỡng gom rác Python để thu hồi bộ nhớ sớm hơn khi chạy dài."""
    try:
        gc.set_threshold(700, 10, 5)
    except Exception:
        pass


def apply_webview2_memory_flags() -> None:
    tune_python_gc()
    if os.name != "nt":
        return
    existing = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "").strip()
    if "--renderer-process-limit" not in existing:
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
            f"{existing} {WEBVIEW2_LOW_RAM_FLAGS}".strip()
        )


def _trim_handle(handle: int) -> None:
    if not handle:
        return
    try:
        ctypes.windll.psapi.EmptyWorkingSet(handle)
    except Exception:
        pass
    try:
        ctypes.windll.kernel32.SetProcessWorkingSetSize(handle, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
    except Exception:
        pass


def set_efficiency_mode(enable: bool) -> bool:
    if os.name != "nt":
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        state = _PROCESS_POWER_THROTTLING_STATE()
        state.Version = PROCESS_POWER_THROTTLING_CURRENT_VERSION
        state.ControlMask = PROCESS_POWER_THROTTLING_EXECUTION_SPEED
        state.StateMask = PROCESS_POWER_THROTTLING_EXECUTION_SPEED if enable else 0
        handle = kernel32.GetCurrentProcess()
        kernel32.SetProcessInformation(
            handle,
            ProcessPowerThrottling,
            ctypes.byref(state),
            ctypes.sizeof(state),
        )
        return True
    except Exception:
        return False


def trim_process_memory(include_gc: bool = True, include_children: bool = True) -> int:
    if include_gc:
        try:
            gc.collect()
        except Exception:
            pass

    if os.name != "nt":
        return 0

    trimmed = 0
    kernel32 = ctypes.windll.kernel32
    try:
        _trim_handle(kernel32.GetCurrentProcess())
        trimmed += 1
    except Exception:
        pass

    if include_children:
        pids: List[int] = []
        try:
            me = psutil.Process(os.getpid())
            for child in me.children(recursive=True):
                pids.append(int(child.pid))
        except Exception:
            pass

        for pid in pids:
            hproc = 0
            try:
                hproc = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, int(pid))
                if hproc:
                    _trim_handle(hproc)
                    trimmed += 1
            except Exception:
                pass
            finally:
                if hproc:
                    try:
                        kernel32.CloseHandle(hproc)
                    except Exception:
                        pass

    return trimmed
