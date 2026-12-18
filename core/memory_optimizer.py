"""Tối ưu hóa tài nguyên RAM và CPU cho EDDIE trên Windows (Phương án 1: Giữ & Tối ưu WebView2):
- Cấu hình tham số tiết kiệm RAM và giới hạn bộ đệm cho nhân Edge WebView2 trước khi tạo cửa sổ.
- Giữ tăng tốc GPU để đảm bảo hoạt ảnh 60 FPS mượt mà sau khi đã Pre-render OffscreenCanvas.
- Thu gọn Working Set RAM Windows (EmptyWorkingSet / SetProcessWorkingSetSize) + gom rác Python.
"""

import ctypes
import gc
import os

WEBVIEW2_LOW_RAM_FLAGS = (
    "--js-flags=--max-old-space-size=96 "
    "--renderer-process-limit=1 "
    "--disk-cache-size=10485760 "
    "--media-cache-size=10485760 "
    "--disable-background-networking "
    "--disable-extensions "
    "--disable-component-update "
    "--disable-sync "
    "--disable-default-apps "
    "--disable-features=msWebOOUI,msPdfOOUI,TranslateUI,OptimizationHints,MediaRouter"
)


def apply_webview2_memory_flags() -> None:
    """Thiết lập cờ giảm RAM cho Edge WebView2 (phải gọi trước khi gọi webview.create_window)."""
    if os.name != "nt":
        return
    existing = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "").strip()
    if "--renderer-process-limit" not in existing:
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
            f"{existing} {WEBVIEW2_LOW_RAM_FLAGS}".strip()
        )


def trim_process_memory(include_gc: bool = True) -> bool:
    """Giải phóng bộ nhớ Python không dùng và yêu cầu Windows thu gọn Working Set RAM."""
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
