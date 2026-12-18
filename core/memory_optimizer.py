"""Tối ưu hóa tài nguyên RAM và CPU cho EDDIE trên Windows:
- Cấu hình tham số tiết kiệm RAM cho nhân Edge WebView2 trước khi khởi tạo giao diện.
- Thu gọn bộ nhớ Working Set (EmptyWorkingSet / SetProcessWorkingSetSize) + gom rác Python
  khi ứng dụng khởi động xong hoặc ẩn xuống khay hệ thống.
"""

import ctypes
import gc
import os

WEBVIEW2_LOW_RAM_FLAGS = (
    "--js-flags=--max-old-space-size=96 "
    "--renderer-process-limit=1 "
    "--disable-background-networking "
    "--disable-extensions "
    "--disable-component-update "
    "--disable-sync "
    "--disable-default-apps "
    "--disable-features=msWebOOUI,msPdfOOUI,TranslateUI,OptimizationHints"
)


def apply_webview2_memory_flags() -> None:
    if os.name != "nt":
        return
    existing = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "").strip()
    if "--renderer-process-limit" not in existing:
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
            f"{existing} {WEBVIEW2_LOW_RAM_FLAGS}".strip()
        )


def trim_process_memory(include_gc: bool = True) -> bool:
    if include_gc:
        try:
            gc.collect()
        except Exception:
            pass

    if os.name != "nt":
        return False

    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetCurrentProcess()
        try:
            psapi = ctypes.windll.psapi
            psapi.EmptyWorkingSet(handle)
        except Exception:
            pass
        try:
            kernel32.SetProcessWorkingSetSize(handle, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
        except Exception:
            pass
        return True
    except Exception:
        return False
