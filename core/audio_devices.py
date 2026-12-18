"""Quản lý thiết bị âm thanh đầu vào (Micro) và đầu ra (Loa / Tai nghe) giống Discord.
- Liệt kê thiết bị sạch (lọc trùng lặp host API ảo trên Windows).
- Định tuyến âm thanh thông báo ('tiếng tít') ra đúng loa/tai nghe người dùng chọn (PyAudio + fallback WAV file / Beep).
- Hỗ trợ tính năng Kiểm tra Mic (Test Mic) thời gian thực kèm tùy chọn nghe lại giọng (Loopback).
"""

import io
import os
import threading
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import winsound
except ImportError:
    winsound = None

PREFERRED_HOST_APIS = ("windows wasapi", "windows directsound", "mme")
SKIP_DEVICE_KEYWORDS = (
    "microsoft sound mapper",
    "primary sound driver",
    "primary sound capture driver",
    "pc speaker",
)


def _lazy_pyaudio():
    try:
        import pyaudio
        return pyaudio
    except ImportError:
        return None


def _clean_device_name(raw_name: str) -> str:
    name = (raw_name or "").strip()
    # Sửa lỗi mã hóa tên thiết bị tiếng Việt/Unicode trên một số bản PyAudio Windows
    try:
        if any(ord(c) > 127 for c in name):
            repaired = name.encode("latin-1", errors="ignore").decode("utf-8", errors="ignore").strip()
            if repaired and len(repaired) >= len(name) // 2:
                name = repaired
    except Exception:
        pass
    return name


def list_audio_devices() -> Dict[str, List[Dict[str, Any]]]:
    """Liệt kê danh sách Micro đầu vào và Loa/Tai nghe đầu ra sạch, không trùng lặp."""
    inputs: List[Dict[str, Any]] = [
        {"index": None, "name": "Mặc định hệ thống (Default)", "value": "", "is_default": True}
    ]
    outputs: List[Dict[str, Any]] = [
        {"index": None, "name": "Mặc định hệ thống (Default)", "value": "", "is_default": True}
    ]

    pa_mod = _lazy_pyaudio()
    if pa_mod is None:
        return {"inputs": inputs, "outputs": outputs}

    pa = None
    try:
        pa = pa_mod.PyAudio()
        host_names: Dict[int, str] = {}
        for h_idx in range(pa.get_host_api_count()):
            try:
                h_info = pa.get_host_api_info_by_index(h_idx)
                host_names[h_idx] = str(h_info.get("name", "")).lower()
            except Exception:
                host_names[h_idx] = ""

        # Gom theo tên thiết bị để chọn bản thuộc host API ưu tiên nhất (MME/DirectSound hoạt động ổn định nhất với SpeechRecognition & PyAudio)
        host_rank_map = {"mme": 0, "windows directsound": 1, "windows wasapi": 2}
        best_in: Dict[str, Tuple[int, int, str]] = {}
        best_out: Dict[str, Tuple[int, int, str]] = {}

        for dev_idx in range(pa.get_device_count()):
            try:
                info = pa.get_device_info_by_index(dev_idx)
            except Exception:
                continue
            raw_name = _clean_device_name(str(info.get("name", "")))
            low_name = raw_name.lower()
            if not raw_name or any(skip in low_name for skip in SKIP_DEVICE_KEYWORDS):
                continue

            h_name = host_names.get(int(info.get("hostApi", -1)), "")
            if h_name and not any(pref in h_name for pref in PREFERRED_HOST_APIS):
                continue
            rank = 3
            for k, r in host_rank_map.items():
                if k in h_name:
                    rank = r
                    break

            max_in = int(info.get("maxInputChannels", 0) or 0)
            max_out = int(info.get("maxOutputChannels", 0) or 0)

            if max_in > 0:
                prev = best_in.get(low_name)
                if prev is None or rank < prev[0]:
                    best_in[low_name] = (rank, dev_idx, raw_name)
            if max_out > 0:
                prev = best_out.get(low_name)
                if prev is None or rank < prev[0]:
                    best_out[low_name] = (rank, dev_idx, raw_name)

        for _k, (_rank, idx, disp) in sorted(best_in.items(), key=lambda kv: kv[1][2].lower()):
            inputs.append({"index": idx, "name": disp, "value": disp, "is_default": False})
        for _k, (_rank, idx, disp) in sorted(best_out.items(), key=lambda kv: kv[1][2].lower()):
            outputs.append({"index": idx, "name": disp, "value": disp, "is_default": False})
    except Exception:
        pass
    finally:
        if pa is not None:
            try:
                pa.terminate()
            except Exception:
                pass

    return {"inputs": inputs, "outputs": outputs}


def resolve_device_index(device_name: str, is_input: bool = True) -> Optional[int]:
    """Ánh xạ tên thiết bị đã lưu trong config.json sang chỉ số PyAudio hiện tại."""
    clean = (device_name or "").strip().lower()
    if not clean or clean in {"default", "mặc định hệ thống (default)"}:
        return None
    devices = list_audio_devices()["inputs" if is_input else "outputs"]
    for d in devices:
        if d["index"] is not None and d["name"].lower() == clean:
            return int(d["index"])
    for d in devices:
        if d["index"] is not None and (clean in d["name"].lower() or d["name"].lower() in clean):
            return int(d["index"])
    return None


def play_wav_to_output_device(
    wav_bytes: bytes,
    output_device_index: Optional[int] = None,
    fallback_wav_path: Optional[Path] = None,
    fallback_beep_freq: int = 940,
) -> bool:
    """Phát âm thanh thông báo ('tiếng tít') ổn định tuyệt đối:
    1. Nếu chọn thiết bị đầu ra cụ thể (hoặc có PyAudio): phát thẳng WAV qua PyAudio tới đúng thiết bị đó.
    2. Nếu dùng mặc định hoặc PyAudio bận: phát bằng file WAV trên đĩa qua winsound.PlaySound(SND_FILENAME | SND_ASYNC)
       (khắc phục lỗi SND_MEMORY | SND_ASYNC bị im tiếng trên Windows!).
    3. Dự phòng cuối cùng: winsound.Beep.
    """
    # 1. Nếu người dùng chỉ định loa/tai nghe cụ thể -> dùng PyAudio output stream để đi đúng thiết bị
    if output_device_index is not None:
        pa_mod = _lazy_pyaudio()
        if pa_mod is not None:
            pa = None
            stream = None
            try:
                with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                    channels = wf.getnchannels()
                    rate = wf.getframerate()
                    sampwidth = wf.getsampwidth()
                    frames = wf.readframes(wf.getnframes())
                pa = pa_mod.PyAudio()
                stream = pa.open(
                    format=pa.get_format_from_width(sampwidth),
                    channels=channels,
                    rate=rate,
                    output=True,
                    output_device_index=int(output_device_index),
                )
                stream.write(frames)
                stream.stop_stream()
                return True
            except Exception:
                pass
            finally:
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass

    # 2. Phát file WAV đã lưu sẵn bằng SND_FILENAME | SND_ASYNC (100% ổn định trên Windows, độ trễ ~0ms)
    if winsound is not None and fallback_wav_path is not None and fallback_wav_path.exists():
        try:
            winsound.PlaySound(str(fallback_wav_path), winsound.SND_FILENAME | winsound.SND_ASYNC)
            return True
        except Exception:
            pass

    # 3. Dự phòng cuối: tiếng Beep chuẩn của Windows trên luồng nền
    if winsound is not None:
        try:
            winsound.Beep(int(fallback_beep_freq), 95)
            return True
        except Exception:
            pass

    return False
