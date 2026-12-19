"""Bộ xử lý giọng nói v26.12.19.11.01:
1. Lọc âm thanh loa / video (WASAPI Loopback + STFT Spectral Echo Cancellation):
   - Phân biệt giọng người nói với âm thanh YouTube / nhạc phát từ loa ngoài.
   - Chặn tiếng loa kích hoạt nhầm EDDIE và khử tiếng loa trước khi gửi nhận diện giọng nói.
2. Nâng cấp mạnh khả năng nhận diện Tiếng Anh & Song ngữ Anh-Việt:
   - Chấm điểm cân bằng dựa trên từ vựng thực tế (bỏ thiên lệch dấu tiếng Việt khi nói tiếng Anh).
   - Phục hồi chính xác tên ứng dụng, trình duyệt và tiêu đề video tiếng Anh trong câu pha trộn.
3. Cải thiện khả năng nghe tổng thể:
   - Lọc thông cao (<100 Hz) TRƯỚC khi xét VAD + bộ theo dõi độ ồn bất đối xứng (nhạy ổn định dù có tiếng ồn đột ngột).
   - Chuẩn hóa độ lớn giọng nói theo RMS thực tế có chống méo mềm (soft-limiter), không bị vô hiệu hóa bởi tiếng click chuột.
   - Thu mẫu chuẩn 16 kHz (dự phòng tự lấy mẫu lại) + tự thử lại 1 lần nếu kết nối STT bị lỗi thoáng qua.
"""

import array
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import ctypes
import difflib
import hashlib
import io
import math
import os
from pathlib import Path
import queue
import re
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import wave

try:
    import speech_recognition as sr
except ImportError:
    sr = None

try:
    import winsound
except ImportError:
    winsound = None

try:
    import numpy as np
except ImportError:
    np = None

from core.app_index import InstalledAppIndex
from core.audio_aec import (
    SpeakerEchoProcessor,
    SpeakerReferenceMonitor,
    compute_speech_band_metrics,
    resample_pcm16_mono,
)
from core.audio_devices import play_wav_to_output_device, resolve_device_index
from core.config_manager import get_user_data_dir

AVAILABLE_TTS_VOICES: List[Tuple[str, str]] = [
    ("vi-VN-HoaiMyNeural", "Tiếng Việt - Hoài My (Nữ, tự nhiên)"),
    ("vi-VN-NamMinhNeural", "Tiếng Việt - Nam Minh (Nam, tự nhiên)"),
    ("en-US-AriaNeural", "English (US) - Aria (Female, natural)"),
    ("en-US-GuyNeural", "English (US) - Guy (Male, natural)"),
    ("en-GB-SoniaNeural", "English (UK) - Sonia (Female, natural)"),
    ("sapi5:default", "Windows Offline Siêu Nhanh (SAPI5 trên máy)"),
]

SENSITIVITY_PRESETS = {
    "ultra": {"mult": 1.16, "min_floor": 18.0, "max_floor": 220.0},
    "high": {"mult": 1.22, "min_floor": 26.0, "max_floor": 280.0},
    "normal": {"mult": 1.38, "min_floor": 60.0, "max_floor": 450.0},
    "low": {"mult": 1.62, "min_floor": 130.0, "max_floor": 720.0},
}

COMMON_ENGLISH_TECH_TERMS = (
    "AutoCAD", "Revit", "Edge", "Chrome", "Firefox", "Brave", "Notion", "YouTube",
    "Facebook", "Discord", "Spotify", "Excel", "Word", "PowerPoint", "Photoshop",
    "GitHub", "Python", "VS Code", "Visual Studio", "Teamfight Tactics", "TFT",
    "PDF", "Google", "Gmail", "ChatGPT", "Gemini", "Ollama", "Windows", "Task Manager",
    "Explorer", "Notepad", "Calculator", "Settings", "Steam", "VLC", "Telegram", "Zalo",
    "Sleep", "Shutdown", "Restart", "Reboot", "Fullscreen", "Volume", "Brightness",
)

VI_COMMAND_KEYWORDS = (
    "mở", "đóng", "tắt", "bật", "tìm", "kiếm", "xem", "nghe", "phát", "lưu", "hoàn tác",
    "ngủ", "máy", "tính", "phần mềm", "ứng dụng", "công trình", "âm lượng", "độ sáng",
    "tăng", "giảm", "trên", "bằng", "trong", "của", "với", "cho", "tôi", "giúp", "hãy",
    "là gì", "như thế nào", "tại sao", "so sánh", "giải thích", "tư vấn", "hướng dẫn",
    "nhạc", "bài", "khóa", "khởi động", "hủy", "dừng", "tiếp theo", "toàn màn hình",
    "cửa sổ", "thư mục", "màn hình", "trình duyệt", "lịch sử", "thời tiết", "mấy giờ",
)

# Từ vựng Tiếng Việt thông dụng (để phân biệt câu Việt thật với câu phiên âm rác của tiếng Anh)
COMMON_VI_WORDS = set(
    "tôi bạn anh chị em mình nó họ chúng ta của và hoặc nhưng vì nên nếu thì khi đang đã sẽ "
    "không có là ở tại trên dưới trong ngoài về cho với từ bằng qua đến tới để làm gì sao thế nào "
    "bao nhiêu mấy giờ ngày hôm nay mai này kia đó đây một hai ba bốn năm sáu bảy tám chín mười "
    "mở đóng tắt bật xem nghe phát tìm kiếm tra cứu giúp hãy cho biết giải thích so sánh tóm tắt "
    "phần mềm ứng dụng máy tính màn hình âm lượng độ sáng cửa sổ thư mục bài hát video nhạc phim "
    "khóa ngủ khởi động lại hủy dừng tiếp theo trước cuộn lên xuống toàn bộ lịch sử cài đặt".split()
)

EN_COMMAND_STARTERS = {
    "open", "close", "launch", "start", "run", "exit", "quit", "kill", "play", "watch",
    "listen", "search", "find", "google", "volume", "turn", "set", "increase", "decrease",
    "lower", "raise", "brightness", "lock", "shutdown", "shut", "sleep", "put", "restart",
    "reboot", "cancel", "abort", "pause", "resume", "unpause", "skip", "next", "previous",
    "go", "back", "scroll", "fullscreen", "mute", "unmute", "what", "what's", "who", "who's",
    "why", "how", "when", "where", "which", "explain", "compare", "summarize", "define",
    "translate", "write", "create", "make", "tell", "show", "hide", "minimize", "maximize",
    "switch", "focus", "type", "press", "save", "undo", "redo", "help", "can", "could",
    "would", "please", "hey", "ok", "hello", "hi", "check", "list", "recommend", "suggest",
}

COMMON_ENGLISH_WORDS = EN_COMMAND_STARTERS | {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "will", "should", "may", "might", "must", "to", "of", "in", "for",
    "on", "with", "at", "by", "from", "up", "down", "about", "into", "over", "after", "and",
    "or", "but", "not", "no", "yes", "it", "its", "this", "that", "these", "those", "me", "my",
    "i", "you", "your", "we", "our", "they", "their", "he", "she", "him", "her", "computer",
    "pc", "laptop", "screen", "window", "windows", "tab", "app", "application", "software",
    "program", "file", "folder", "video", "song", "music", "track", "movie", "clip", "channel",
    "youtube", "chrome", "edge", "browser", "website", "web", "page", "link", "time", "date",
    "today", "now", "weather", "news", "mic", "microphone", "speaker", "audio", "sound", "voice",
    "louder", "quieter", "off", "out", "all", "new", "first", "last", "best", "top", "good",
    "thanks", "thank", "stop", "mode", "dark", "light", "settings", "history", "system", "cpu",
    "ram", "gpu", "game", "come", "way", "love", "night", "day", "world", "life", "home",
    "work", "code", "fix", "error", "update", "install", "download", "delete", "rename",
    "copy", "paste", "click", "move", "refresh", "reload", "current", "active", "running",
}


def _lazy_edge_tts():
    try:
        import edge_tts
        return edge_tts
    except ImportError:
        return None


def _lazy_pyttsx3():
    try:
        import pyttsx3
        return pyttsx3
    except ImportError:
        return None


def _build_chime_wav_bytes(notes: List[Tuple[int, float]], sample_rate: int = 22050, volume: float = 0.58) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for freq, dur_sec in notes:
            n_samples = max(1, int(sample_rate * dur_sec))
            for i in range(n_samples):
                t = i / float(sample_rate)
                env = min(1.0, i / (n_samples * 0.08 + 1.0)) * min(1.0, (n_samples - i) / (n_samples * 0.22 + 1.0))
                wave_val = 0.82 * math.sin(2.0 * math.pi * freq * t) + 0.18 * math.sin(4.0 * math.pi * freq * t)
                val = int(32767 * volume * env * wave_val)
                frames.extend(struct.pack("<h", max(-32767, min(32767, val))))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


_CHIME_LISTEN_WAV = _build_chime_wav_bytes([(988, 0.095), (1318, 0.085)])
_CHIME_STOP_WAV = _build_chime_wav_bytes([(659, 0.085)])
_CHIME_ACK_WAV = _build_chime_wav_bytes([(784, 0.065), (1046, 0.085)])


def compute_rms_16bit(pcm_bytes: bytes) -> float:
    if not pcm_bytes or len(pcm_bytes) < 2:
        return 0.0
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if np is not None and even_len >= 16:
        arr = np.frombuffer(pcm_bytes[:even_len], dtype=np.int16).astype(np.float32)
        return float(np.sqrt(np.mean(arr * arr))) if len(arr) else 0.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def apply_gain_16bit(pcm_bytes: bytes, gain_factor: float = 1.0) -> bytes:
    """Khuếch đại tín hiệu micro (1.0x - 4.0x) có giới hạn mềm (soft-clip) chống vỡ tiếng."""
    if not pcm_bytes or len(pcm_bytes) < 2 or abs(gain_factor - 1.0) < 0.05:
        return pcm_bytes
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    g = max(0.25, min(6.0, float(gain_factor)))
    if np is not None and even_len >= 16:
        x = np.frombuffer(pcm_bytes[:even_len], dtype=np.int16).astype(np.float32) * g
        # Soft-clip nhẹ khi vượt 28000 để giữ âm thanh trong trẻo
        x = 32767.0 * np.tanh(x / 32767.0)
        return x.astype(np.int16).tobytes()
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if not samples:
        return pcm_bytes
    boosted = array.array("h", (max(-32767, min(32767, int(s * g))) for s in samples))
    return boosted.tobytes()


def highpass_filter_16bit(pcm_bytes: bytes, alpha: float = 0.96) -> bytes:
    """Loại bỏ DC offset và tiếng ù quạt/điện/trầm nền (<100 Hz) TRƯỚC cả bước VAD lẫn STT."""
    if not pcm_bytes or len(pcm_bytes) < 4:
        return pcm_bytes
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if np is not None and even_len >= 32:
        x = np.frombuffer(pcm_bytes[:even_len], dtype=np.int16).astype(np.float32)
        # Bỏ nhanh thành phần DC & lọc thông cao bậc 1
        x = x - float(np.mean(x))
        diff = np.empty_like(x)
        diff[0] = 0.0
        diff[1:] = x[1:] - x[:-1]
        # Bộ lọc IIR nhanh bằng tích chập cửa sổ ngắn cho khung ~32ms hoặc đệ quy nhẹ
        if len(x) <= 2048:
            y = np.empty_like(x)
            prev_y = 0.0
            for i in range(len(x)):
                prev_y = alpha * (prev_y + float(diff[i]))
                y[i] = prev_y
            return np.clip(y, -32767.0, 32767.0).astype(np.int16).tobytes()
        # Cho đoạn dài (>2048 mẫu): lọc thông cao chính xác trong miền tần số FFT (siêu nhanh!)
        spec = np.fft.rfft(x)
        freqs = np.fft.rfftfreq(len(x), d=1.0 / 16000.0)
        # Đường cong mượt cắt dưới 90 Hz & giữ trọn dải giọng nói
        hp_curve = 1.0 / np.sqrt(1.0 + (90.0 / np.maximum(freqs, 1.0)) ** 4)
        hp_curve[0] = 0.0
        y = np.fft.irfft(spec * hp_curve, n=len(x))
        return np.clip(y, -32767.0, 32767.0).astype(np.int16).tobytes()

    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if len(samples) < 2:
        return pcm_bytes
    out = array.array("h", [0] * len(samples))
    prev_x = float(samples[0])
    prev_y = 0.0
    for i in range(1, len(samples)):
        x_val = float(samples[i])
        y_val = alpha * (prev_y + x_val - prev_x)
        prev_x = x_val
        prev_y = y_val
        out[i] = max(-32767, min(32767, int(y_val)))
    return out.tobytes()


def pad_silence_16bit(pcm_bytes: bytes, sample_rate: int = 16000, pad_sec: float = 0.12) -> bytes:
    if not pcm_bytes:
        return pcm_bytes
    pad_samples = max(0, int(sample_rate * pad_sec))
    silence = b"\x00\x00" * pad_samples
    return silence + pcm_bytes + silence


def trim_excess_silence_16bit(pcm_bytes: bytes, sample_rate: int = 16000, keep_margin_sec: float = 0.10) -> bytes:
    """Cắt bỏ phần khoảng lặng thừa quá dài ở đầu/cuối để Google STT tập trung đúng vào giọng nói."""
    if not pcm_bytes or len(pcm_bytes) < 640 or np is None:
        return pcm_bytes
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    x = np.frombuffer(pcm_bytes[:even_len], dtype=np.int16).astype(np.float32)
    win = max(160, int(sample_rate * 0.02))  # 20 ms
    n_win = len(x) // win
    if n_win < 6:
        return pcm_bytes
    blocks = x[: n_win * win].reshape(n_win, win)
    rms_per_win = np.sqrt(np.mean(blocks * blocks, axis=1))
    peak_rms = float(np.max(rms_per_win))
    if peak_rms < 40.0:
        return pcm_bytes
    thresh = max(30.0, peak_rms * 0.12)
    active = np.where(rms_per_win >= thresh)[0]
    if len(active) == 0:
        return pcm_bytes
    margin_w = max(1, int(keep_margin_sec / 0.02))
    start_s = max(0, (int(active[0]) - margin_w) * win)
    end_s = min(len(x), (int(active[-1]) + 1 + margin_w) * win)
    return x[start_s:end_s].astype(np.int16).tobytes()


def normalize_pcm_16bit(pcm_bytes: bytes, target_rms: float = 4800.0, max_gain: float = 12.0) -> bytes:
    """AGC chuẩn hóa theo độ lớn RMS thực tế của giọng nói kèm soft-limiter (khắc phục lỗi tiếng click làm mất AGC!)."""
    if not pcm_bytes or len(pcm_bytes) < 4:
        return pcm_bytes
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)

    if np is not None and even_len >= 640:
        x = np.frombuffer(pcm_bytes[:even_len], dtype=np.int16).astype(np.float32)
        win = 320  # 20 ms at 16 kHz
        n_win = len(x) // win
        if n_win >= 2:
            blocks = x[: n_win * win].reshape(n_win, win)
            win_rms = np.sqrt(np.mean(blocks * blocks, axis=1))
            # Lấy trung bình top 40% khung mạnh nhất (= đúng phần giọng nói thực tế, bỏ qua khoảng lặng & đỉnh click đơn lẻ)
            top_k = max(1, int(math.ceil(n_win * 0.40)))
            active_rms = float(np.median(np.sort(win_rms)[-top_k:]))
        else:
            active_rms = float(np.sqrt(np.mean(x * x)))

        if active_rms < 25.0:
            return pcm_bytes

        gain = min(max_gain, max(0.65, float(target_rms) / active_rms))
        if 0.92 <= gain <= 1.08:
            return pcm_bytes

        scaled = x * gain
        # Soft-limiter (tanh) giữ giọng to, rõ và hoàn toàn không bị rè/vỡ đỉnh dù có tiếng gõ phím hay click chuột
        limited = 31500.0 * np.tanh(scaled / 31500.0)
        return limited.astype(np.int16).tobytes()

    # Pure-Python fallback
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if not samples:
        return pcm_bytes
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    if rms < 25.0:
        return pcm_bytes
    gain = min(max_gain, max(0.65, target_rms / rms))
    boosted = array.array("h", (max(-32767, min(32767, int(31500.0 * math.tanh((s * gain) / 31500.0)))) for s in samples))
    return boosted.tobytes()


def has_vietnamese_diacritics(text: str) -> bool:
    return bool(
        re.search(
            r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
            text,
            flags=re.I,
        )
    )


def parse_google_alternatives(raw_result: object) -> List[Tuple[str, float]]:
    if isinstance(raw_result, str):
        t = raw_result.strip()
        return [(t, 0.75)] if t else []
    if not isinstance(raw_result, dict):
        return []
    alts = raw_result.get("alternative") or []
    out: List[Tuple[str, float]] = []
    for idx, item in enumerate(alts):
        if not isinstance(item, dict):
            continue
        txt = str(item.get("transcript", "")).strip()
        if not txt:
            continue
        conf = float(item.get("confidence", max(0.45, 0.84 - idx * 0.08)))
        out.append((txt, conf))
    return out


def extract_wake_command(heard_text: str, wake_words: List[str]) -> Optional[str]:
    text = (heard_text or "").strip()
    if not text:
        return None

    ordered = sorted([w.strip() for w in wake_words if w.strip()], key=len, reverse=True)
    for w in ordered:
        pattern = rf"(?:^|[\s,.:;!?-]){re.escape(w)}(?:$|[\s,.:;!?-]+)"
        m = re.search(pattern, text, flags=re.I)
        if m:
            return text[m.end():].strip().lstrip(",.:;!?- ")

    tokens = re.findall(r"[^\s,.:;!?-]+", text)
    if tokens:
        first_word = tokens[0].lower()
        if len(first_word) >= 3:
            for tgt in ("eddie", "eddy", "edie", "eddi"):
                if difflib.SequenceMatcher(None, first_word, tgt).ratio() >= 0.72:
                    return text[len(tokens[0]):].strip().lstrip(",.:;!?- ")
        if len(tokens) >= 2:
            two_words = f"{tokens[0]} {tokens[1]}".lower()
            for tgt in ("ê đi", "ét đi", "e đi", "y đi", "hey eddie", "hey eddy", "ok eddie"):
                if difflib.SequenceMatcher(None, two_words, tgt).ratio() >= 0.75:
                    idx_end = text.lower().find(tokens[1].lower(), len(tokens[0])) + len(tokens[1])
                    return text[idx_end:].strip().lstrip(",.:;!?- ")

    return None


def _english_word_ratio(text: str, app_index: Optional[InstalledAppIndex] = None) -> float:
    words = re.findall(r"[a-zA-Z']+", (text or "").lower())
    if not words:
        return 0.0
    tech_tokens = set()
    for term in COMMON_ENGLISH_TECH_TERMS:
        for tok in term.lower().split():
            if len(tok) >= 2:
                tech_tokens.add(tok)
    if app_index is not None:
        for nm in app_index.get_all_names():
            for tok in re.findall(r"[a-zA-Z]+", nm.lower()):
                if len(tok) >= 3:
                    tech_tokens.add(tok)

    valid = sum(1 for w in words if w in COMMON_ENGLISH_WORDS or w in tech_tokens)
    return float(valid) / float(len(words))


def _vietnamese_word_ratio(text: str) -> float:
    words = re.findall(r"[^\s,.:;!?-]+", (text or "").lower())
    if not words:
        return 0.0
    valid = sum(1 for w in words if w in COMMON_VI_WORDS)
    return float(valid) / float(len(words))


def repair_mixed_viet_eng_transcript(
    vi_text: str,
    en_alts: List[Tuple[str, float]],
    app_index: Optional[InstalledAppIndex] = None,
) -> str:
    """Phục hồi chính xác từ khóa tiếng Anh (tên phần mềm, trình duyệt, bài hát/video) trong câu Tiếng Việt pha trộn."""
    vi = (vi_text or "").strip()
    if not vi or not en_alts:
        return vi

    vocab = list(COMMON_ENGLISH_TECH_TERMS)
    if app_index is not None:
        vocab.extend(app_index.get_all_names())

    en_joined = " | ".join(t for t, _ in en_alts[:4])
    en_joined_low = en_joined.lower()

    detected_en_terms: List[str] = []
    seen_low = set()
    for term in sorted(vocab, key=len, reverse=True):
        tl = term.strip().lower()
        if len(tl) < 3 or tl in seen_low:
            continue
        if re.search(rf"(?:^|\W){re.escape(tl)}(?:$|\W)", en_joined_low):
            seen_low.add(tl)
            detected_en_terms.append(term.strip())

    # 1. Phục hồi tên trình duyệt ở cuối câu ("... bằng ét" -> "... bằng Edge")
    for b_term in ("Edge", "Chrome", "Firefox", "Brave"):
        if b_term in detected_en_terms and b_term.lower() not in vi.lower():
            m_b = re.search(r"(\b(?:bằng|trên|qua|dùng)\s+)([^\s,.;!?]+)$", vi, flags=re.I)
            if m_b and m_b.group(2).lower() not in {"google", "youtube", "web", "máy"}:
                vi = vi[: m_b.start(2)] + b_term

    # 2. Phục hồi tên ứng dụng cài sẵn sau động từ mở/đóng/tìm ("mở nô sần" -> "mở Notion")
    m_open = re.match(r"^(mở|vào|khởi động|chạy|bật|đóng|tắt|chuyển sang)\s+(.+)$", vi, flags=re.I)
    if m_open and app_index is not None:
        vi_target = m_open.group(2).strip()
        if app_index.find_best_match(vi_target, fuzzy_cutoff=0.82) is None:
            for term in detected_en_terms:
                if app_index.find_best_match(term, fuzzy_cutoff=0.80) is not None:
                    return f"{m_open.group(1)} {term}"

    # 3. Phục hồi tên video/bài hát tiếng Anh sau "mở video / phát bài / nghe bài ..."
    m_media = re.match(
        r"^(mở|xem|nghe|phát|bật)\s+(video|clip|bài hát|bài nhạc|bài|nhạc)\s+(.+?)(?:\s+(trên|ở)\s+youtube)?$",
        vi,
        flags=re.I,
    )
    if m_media:
        vi_song = m_media.group(3).strip()
        vi_song_valid_ratio = _vietnamese_word_ratio(vi_song)
        for en_cand, en_c in en_alts[:3]:
            m_en_vid = re.search(
                r"\b(?:play|watch|open|listen(?:\s+to)?)?\s*(?:the\s+)?(?:video|clip|song|music|track)\s+(.+?)(?:\s+(?:on|in)\s+youtube)?$",
                en_cand,
                flags=re.I,
            )
            if m_en_vid and en_c >= 0.66:
                en_song = m_en_vid.group(1).strip()
                if en_song and len(en_song) >= 3 and not has_vietnamese_diacritics(en_song):
                    en_ratio = _english_word_ratio(en_song, app_index=app_index)
                    if en_ratio >= 0.40 or not has_vietnamese_diacritics(vi_song) or vi_song_valid_ratio < 0.35:
                        suffix = " trên YouTube" if m_media.group(4) else ""
                        return f"{m_media.group(1)} {m_media.group(2)} {en_song}{suffix}"

    return vi


def _score_candidate(
    text: str,
    conf: float,
    lang: str,
    app_index: Optional[InstalledAppIndex] = None,
    wake_words: Optional[List[str]] = None,
    prefer_vi: bool = False,
    prefer_en: bool = False,
) -> float:
    """Chấm điểm cân bằng Anh - Việt dựa trên ngữ nghĩa & từ vựng thực tế (bỏ thiên lệch dấu khi nói tiếng Anh!)."""
    s = (text or "").strip()
    if not s:
        return -10.0

    low = s.lower()
    words = re.findall(r"[^\s,.:;!?-]+", low)
    score = float(conf) * 1.0

    if wake_words and extract_wake_command(s, wake_words) is not None:
        score += 0.55

    if lang == "vi":
        vi_ratio = _vietnamese_word_ratio(s)
        vi_hits = sum(1 for kw in VI_COMMAND_KEYWORDS if re.search(rf"(?:^|\W){re.escape(kw)}(?:$|\W)", low))
        # Chỉ thưởng điểm dấu tiếng Việt nếu thực sự có từ khóa/từ vựng Tiếng Việt hợp lệ (chống điểm ảo cho phiên âm rác!)
        if has_vietnamese_diacritics(s):
            if vi_hits > 0 or vi_ratio >= 0.35:
                score += 0.24
            else:
                # Có dấu tiếng Việt nhưng KHÔNG chứa từ Việt thông dụng (vd "ô pần du túp", "sắt đao") -> phạt nhẹ!
                score -= 0.16
        score += min(0.45, vi_hits * 0.16)
        score += vi_ratio * 0.22
        if prefer_vi:
            score += 0.16
    else:
        en_ratio = _english_word_ratio(s, app_index=app_index)
        if words and words[0] in EN_COMMAND_STARTERS:
            score += 0.36
        # Thưởng điểm dựa trên tỷ lệ từ tiếng Anh chuẩn thật sự trong câu (giúp câu tiếng Anh tự nhiên thắng chắc!)
        score += en_ratio * 0.42
        en_tech_hits = sum(1 for t in COMMON_ENGLISH_TECH_TERMS if re.search(rf"(?:^|\W){re.escape(t.lower())}(?:$|\W)", low))
        score += min(0.36, en_tech_hits * 0.15)
        # Phạt nếu là tiếng Việt bị en-US phiên âm sai thành từ tiếng Anh rời rạc vô nghĩa
        if re.match(r"^(?:more|ma|mo|tat|bat|tim|dong)\s+", low) and en_ratio < 0.5:
            score -= 0.48
        if prefer_en:
            score += 0.18

    if app_index is not None and len(words) >= 2:
        tail = " ".join(words[1:])
        if app_index.find_best_match(tail, fuzzy_cutoff=0.82) is not None:
            score += 0.28

    return score


def select_best_bilingual_hypothesis(
    vi_alts: List[Tuple[str, float]],
    en_alts: List[Tuple[str, float]],
    app_index: Optional[InstalledAppIndex] = None,
    wake_words: Optional[List[str]] = None,
    prefer_vi: bool = False,
    prefer_en: bool = False,
) -> str:
    """Hợp nhất và chấm điểm đa giả thuyết giữa vi-VN và en-US cân bằng, chính xác cả Tiếng Anh lẫn Tiếng Việt."""
    if not vi_alts and not en_alts:
        return ""
    if not vi_alts:
        return en_alts[0][0]
    if not en_alts:
        return vi_alts[0][0]

    best_vi, best_vi_score, best_vi_conf = "", -99.0, 0.0
    for txt, c in vi_alts[:4]:
        sc = _score_candidate(
            txt, c, "vi", app_index=app_index, wake_words=wake_words, prefer_vi=prefer_vi, prefer_en=prefer_en
        )
        if sc > best_vi_score:
            best_vi, best_vi_score, best_vi_conf = txt, sc, c

    best_en, best_en_score, best_en_conf = "", -99.0, 0.0
    for txt, c in en_alts[:4]:
        sc = _score_candidate(
            txt, c, "en", app_index=app_index, wake_words=wake_words, prefer_vi=prefer_vi, prefer_en=prefer_en
        )
        if sc > best_en_score:
            best_en, best_en_score, best_en_conf = txt, sc, c

    # Nếu đang dò wake word và 1 trong 2 nhánh bắt được từ khóa EDDIE rõ ràng
    if wake_words:
        vi_w = extract_wake_command(best_vi, wake_words)
        en_w = extract_wake_command(best_en, wake_words)
        if en_w is not None and vi_w is None:
            if has_vietnamese_diacritics(best_vi) and _vietnamese_word_ratio(best_vi) >= 0.4 and len(best_vi.split()) >= 2:
                vi_after = " ".join(best_vi.split()[1:])
                if len(vi_after) >= len(en_w):
                    return repair_mixed_viet_eng_transcript(f"EDDIE {vi_after}", en_alts, app_index=app_index)
            return best_en
        if vi_w is not None and en_w is None:
            return repair_mixed_viet_eng_transcript(best_vi, en_alts, app_index=app_index)

    # Quy tắc bảo vệ câu Tiếng Anh tự nhiên:
    # Nếu nhánh Tiếng Anh có tỷ lệ từ chuẩn >= 75% và độ tin cậy cao (>= 0.82), trong khi nhánh Việt
    # KHÔNG có từ khóa lệnh Việt rõ ràng và tỷ lệ từ Việt < 35% -> chắc chắn người dùng đang nói Tiếng Anh!
    if (
        not prefer_vi
        and _english_word_ratio(best_en, app_index=app_index) >= 0.72
        and best_en_conf >= 0.80
        and _vietnamese_word_ratio(best_vi) < 0.35
    ):
        return best_en

    if best_en_score > best_vi_score:
        return best_en

    return repair_mixed_viet_eng_transcript(best_vi, en_alts, app_index=app_index)


def tts_cache_key(text: str, voice: str, rate: str) -> str:
    raw = f"{voice}|{rate}|{text.strip()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


class VoiceEngine:
    def __init__(
        self,
        app_index: Optional[InstalledAppIndex] = None,
        cache_dir: Optional[Path] = None,
        sensitivity: str = "high",
        auto_gain: bool = True,
    ) -> None:
        self.app_index = app_index
        self.cache_dir = cache_dir or (get_user_data_dir() / "tts_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.sensitivity = sensitivity if sensitivity in SENSITIVITY_PRESETS else "high"
        self.auto_gain = auto_gain
        self.mic_gain_percent: int = 180
        self.mic_auto_sensitivity: bool = True
        self.mic_manual_threshold: float = 42.0
        self.sound_chime_enabled: bool = True
        self.speaker_aec_enabled: bool = True
        self.speaker_aec_strength: int = 85
        self.input_device_name: str = ""
        self.output_device_name: str = ""
        self._input_device_index: Optional[int] = None
        self._output_device_index: Optional[int] = None

        # Bộ lọc âm thanh loa thời gian thực (WASAPI Loopback + STFT AEC)
        self.speaker_monitor = SpeakerReferenceMonitor(target_rate=16000)
        self.echo_processor = SpeakerEchoProcessor(enabled=True, strength=0.85)

        self._chime_files: Dict[str, Path] = {}
        self._ensure_chime_files()
        self._web_audio_player: Optional[Callable[[str, str], bool]] = None

        self._tts_queue: queue.Queue = queue.Queue()
        self._tts_stop_event = threading.Event()
        self._is_speaking = threading.Event()
        self._tts_play_lock = threading.Lock()
        self._tts_thread = threading.Thread(target=self._tts_worker, daemon=True)
        self._tts_thread.start()

        self._mic_lock = threading.Lock()
        self._listen_stop_event = threading.Event()
        self._listen_cancel_event = threading.Event()
        self._is_listening = threading.Event()

        self._wake_stop_event = threading.Event()
        self._wake_paused = threading.Event()
        self._wake_thread: Optional[threading.Thread] = None

        self._mic_test_stop = threading.Event()
        self._mic_test_thread: Optional[threading.Thread] = None

        self._noise_floor: float = 26.0
        self._energy_threshold: float = 34.0
        self._calibrated: bool = False

    def _ensure_chime_files(self) -> None:
        mapping = {
            "listen": ("_eddie_chime_listen.wav", _CHIME_LISTEN_WAV),
            "stop": ("_eddie_chime_stop.wav", _CHIME_STOP_WAV),
            "ack": ("_eddie_chime_ack.wav", _CHIME_ACK_WAV),
        }
        for key, (fname, raw_bytes) in mapping.items():
            fpath = self.cache_dir / fname
            try:
                if not fpath.exists() or fpath.stat().st_size != len(raw_bytes):
                    fpath.write_bytes(raw_bytes)
            except OSError:
                pass
            self._chime_files[key] = fpath

    def set_web_audio_player(self, fn: Optional[Callable[[str, str], bool]]) -> None:
        self._web_audio_player = fn

    def set_audio_devices(self, input_device_name: str = "", output_device_name: str = "") -> None:
        self.input_device_name = (input_device_name or "").strip()
        self.output_device_name = (output_device_name or "").strip()
        self._input_device_index = resolve_device_index(self.input_device_name, is_input=True)
        self._output_device_index = resolve_device_index(self.output_device_name, is_input=False)
        self._calibrated = False
        if self.speaker_aec_enabled:
            self.speaker_monitor.start(self.output_device_name)

    def set_mic_options(
        self,
        sensitivity: str = "high",
        auto_gain: bool = True,
        gain_percent: int = 180,
        auto_sensitivity: bool = True,
        manual_threshold: float = 42.0,
        sound_chime_enabled: bool = True,
        speaker_aec_enabled: bool = True,
        speaker_aec_strength: int = 85,
    ) -> None:
        self.sensitivity = sensitivity if sensitivity in SENSITIVITY_PRESETS else "high"
        self.auto_gain = bool(auto_gain)
        self.mic_gain_percent = max(50, min(400, int(gain_percent)))
        self.mic_auto_sensitivity = bool(auto_sensitivity)
        self.mic_manual_threshold = max(12.0, min(600.0, float(manual_threshold)))
        self.sound_chime_enabled = bool(sound_chime_enabled)
        self.speaker_aec_enabled = bool(speaker_aec_enabled)
        self.speaker_aec_strength = max(0, min(100, int(speaker_aec_strength)))
        self.echo_processor.set_options(enabled=self.speaker_aec_enabled, strength_percent=self.speaker_aec_strength)
        if self.speaker_aec_enabled:
            self.speaker_monitor.start(self.output_device_name)
        else:
            self.speaker_monitor.stop()
        self._recompute_threshold()

    def _recompute_threshold(self) -> None:
        if not self.mic_auto_sensitivity:
            self._energy_threshold = self.mic_manual_threshold
            return
        preset = SENSITIVITY_PRESETS.get(self.sensitivity, SENSITIVITY_PRESETS["high"])
        self._energy_threshold = max(
            preset["min_floor"],
            min(preset["max_floor"], self._noise_floor * preset["mult"]),
        )

    def _gain_factor(self) -> float:
        return max(0.5, min(4.0, float(self.mic_gain_percent) / 100.0))

    def play_chime(self, kind: str = "listen", force: bool = False) -> None:
        if not force and not self.sound_chime_enabled:
            return
        wav_bytes = (
            _CHIME_LISTEN_WAV
            if kind == "listen"
            else (_CHIME_ACK_WAV if kind == "ack" else _CHIME_STOP_WAV)
        )
        wav_path = self._chime_files.get(kind)
        freq = 980 if kind == "listen" else (1046 if kind == "ack" else 660)
        out_idx = self._output_device_index

        def _play() -> None:
            play_wav_to_output_device(
                wav_bytes=wav_bytes,
                output_device_index=out_idx,
                fallback_wav_path=wav_path,
                fallback_beep_freq=freq,
            )

        threading.Thread(target=_play, daemon=True).start()

    @property
    def is_listening(self) -> bool:
        return self._is_listening.is_set()

    @property
    def is_testing_mic(self) -> bool:
        return self._mic_test_thread is not None and self._mic_test_thread.is_alive()

    def stop_listening_and_process(self) -> None:
        self._listen_stop_event.set()

    def cancel_listening(self) -> None:
        self._listen_cancel_event.set()
        self._listen_stop_event.set()

    def shutdown_audio(self) -> None:
        self.stop_mic_test()
        self.stop_wake_word()
        self.cancel_listening()
        self.stop_speaking()
        self.speaker_monitor.stop()

    def _open_microphone(self):
        """Ưu tiên mở micro ở tần số chuẩn giọng nói 16 kHz (chunk 512 = 32ms) để nghe rõ và gửi STT nhanh gấp 3 lần."""
        idx = self._input_device_index
        for attempt_kwargs in (
            {"device_index": idx, "sample_rate": 16000, "chunk_size": 512},
            {"device_index": idx},
            {"sample_rate": 16000, "chunk_size": 512},
            {},
        ):
            clean_kw = {k: v for k, v in attempt_kwargs.items() if v is not None}
            try:
                return sr.Microphone(**clean_kw)
            except Exception:
                continue
        return sr.Microphone()

    def calibrate_noise(self, duration: float = 0.6) -> Tuple[bool, int]:
        if sr is None:
            return False, int(self._energy_threshold)
        self._wake_paused.set()
        try:
            g = self._gain_factor()
            with self._mic_lock:
                with self._open_microphone() as source:
                    chunks = max(1, int(duration * source.SAMPLE_RATE / source.CHUNK))
                    rms_vals = []
                    for _ in range(chunks):
                        raw = source.stream.read(source.CHUNK)
                        hp = highpass_filter_16bit(apply_gain_16bit(raw, g))
                        rms_vals.append(compute_rms_16bit(hp))
            if rms_vals:
                rms_vals.sort()
                median_rms = rms_vals[int(len(rms_vals) * 0.35)]
            else:
                median_rms = 24.0
            self._noise_floor = max(12.0, median_rms)
            self._recompute_threshold()
            self._calibrated = True
            return True, int(self._energy_threshold)
        except OSError:
            return False, int(self._energy_threshold)
        finally:
            self._wake_paused.clear()

    # ------------------------------------------------------------------
    # DISCORD-STYLE LIVE MIC TEST (Level Meter + AEC Speaker Status + Loopback)
    # ------------------------------------------------------------------
    def start_mic_test(
        self,
        loopback: bool = True,
        on_level: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> bool:
        self.stop_mic_test()
        try:
            import pyaudio
        except ImportError:
            if on_error:
                on_error("Chưa cài PyAudio để kiểm tra Micro trực tiếp.")
            return False

        self._mic_test_stop.clear()
        self._wake_paused.set()
        if self.speaker_aec_enabled and not self.speaker_monitor.is_running:
            self.speaker_monitor.start(self.output_device_name)

        def _worker() -> None:
            pa = None
            in_stream = None
            out_stream = None
            try:
                pa = pyaudio.PyAudio()
                in_idx = self._input_device_index
                out_idx = self._output_device_index
                rate = 16000
                chunk = 512

                in_kwargs: Dict[str, Any] = {
                    "format": pyaudio.paInt16,
                    "channels": 1,
                    "rate": rate,
                    "input": True,
                    "frames_per_buffer": chunk,
                }
                if in_idx is not None:
                    in_kwargs["input_device_index"] = in_idx
                in_stream = pa.open(**in_kwargs)

                if loopback:
                    out_kwargs: Dict[str, Any] = {
                        "format": pyaudio.paInt16,
                        "channels": 1,
                        "rate": rate,
                        "output": True,
                        "frames_per_buffer": chunk,
                    }
                    if out_idx is not None:
                        out_kwargs["output_device_index"] = out_idx
                    try:
                        out_stream = pa.open(**out_kwargs)
                    except Exception:
                        out_stream = None

                last_emit = 0.0
                while not self._mic_test_stop.is_set():
                    raw = in_stream.read(chunk, exception_on_overflow=False)
                    boosted = apply_gain_16bit(raw, self._gain_factor())
                    if out_stream is not None:
                        try:
                            out_stream.write(boosted)
                        except Exception:
                            pass
                    hp = highpass_filter_16bit(boosted)
                    rms, clarity = compute_speech_band_metrics(hp, sample_rate=rate)
                    spk_rms = self.speaker_monitor.current_rms if self.speaker_aec_enabled else 0.0
                    vad_info = self.echo_processor.evaluate_vad_frame(
                        mic_rms=rms,
                        voice_clarity=clarity,
                        base_threshold=self._energy_threshold,
                        speaker_rms=spk_rms,
                    )
                    now = time.time()
                    if on_level and (now - last_emit) >= 0.05:
                        last_emit = now
                        eff_t = vad_info["effective_threshold"]
                        pct = min(100, int(max(0.0, (math.log10(rms + 1.0) / 4.1) * 100.0)))
                        thresh_pct = min(100, int(max(0.0, (math.log10(eff_t + 1.0) / 4.1) * 100.0)))
                        on_level(
                            {
                                "rms": int(rms),
                                "level": pct,
                                "threshold_level": thresh_pct,
                                "triggered": bool(vad_info["is_voice"]),
                                "speaker_active": bool(vad_info["speaker_active"]),
                                "speaker_rms": int(spk_rms),
                                "aec_running": bool(self.speaker_monitor.is_running and self.speaker_aec_enabled),
                            }
                        )
            except Exception as exc:
                if on_error:
                    on_error(f"Không mở được thiết bị âm thanh để kiểm tra Mic: {exc}")
            finally:
                for st in (in_stream, out_stream):
                    if st is not None:
                        try:
                            st.stop_stream()
                            st.close()
                        except Exception:
                            pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass
                self._wake_paused.clear()
                if on_level:
                    on_level({"rms": 0, "level": 0, "threshold_level": 0, "triggered": False, "stopped": True})

        self._mic_test_thread = threading.Thread(target=_worker, daemon=True)
        self._mic_test_thread.start()
        return True

    def stop_mic_test(self) -> None:
        self._mic_test_stop.set()
        if self._mic_test_thread is not None and self._mic_test_thread.is_alive():
            self._mic_test_thread.join(timeout=1.5)
        self._mic_test_thread = None

    def _build_audio_data(
        self,
        frames: List[bytes],
        sample_rate: int,
        sample_width: int,
        pad_sec: float = 0.10,
        capture_start_ts: float = 0.0,
        capture_end_ts: float = 0.0,
    ) -> "sr.AudioData":
        raw_pcm = b"".join(frames)
        out_rate = sample_rate
        if sample_width == 2 and raw_pcm:
            # 1. Chuẩn hóa về 16 kHz mono nếu micro máy chạy 44.1/48 kHz -> tối ưu cho AEC & tăng tốc gửi Google STT
            if sample_rate != 16000:
                raw_pcm = resample_pcm16_mono(raw_pcm, src_rate=sample_rate, dst_rate=16000, src_channels=1)
                out_rate = 16000

            # 2. Lọc thông cao cắt tiếng ù nền / trầm loa (<90 Hz)
            raw_pcm = highpass_filter_16bit(raw_pcm, alpha=0.96)

            # 3. Khử âm thanh video / nhạc phát từ loa bằng WASAPI Loopback STFT AEC (nếu đang bật & có tín hiệu loa)
            if self.speaker_aec_enabled and self.speaker_monitor.is_running and capture_start_ts > 0:
                ref_pcm = self.speaker_monitor.extract_reference_pcm(capture_start_ts, capture_end_ts)
                if ref_pcm:
                    raw_pcm = self.echo_processor.clean_utterance_with_reference(
                        mic_pcm=raw_pcm,
                        ref_pcm=ref_pcm,
                        sample_rate=out_rate,
                    )

            # 4. Cắt khoảng lặng thừa ở 2 đầu + chuẩn hóa độ lớn RMS thực tế (AGC có soft-limiter)
            raw_pcm = trim_excess_silence_16bit(raw_pcm, sample_rate=out_rate, keep_margin_sec=0.10)
            if self.auto_gain:
                raw_pcm = normalize_pcm_16bit(raw_pcm, target_rms=4800.0, max_gain=12.0)
            raw_pcm = pad_silence_16bit(raw_pcm, sample_rate=out_rate, pad_sec=pad_sec)
        return sr.AudioData(raw_pcm, out_rate, sample_width)

    def _update_asymmetric_noise_floor(self, rms: float, speaker_active: bool) -> None:
        """Cập nhật độ ồn nền bất đối xứng: hạ nhanh khi phòng yên, tăng cực chậm khi có tiếng động lạ."""
        if not self.mic_auto_sensitivity or speaker_active:
            return
        if rms < self._noise_floor:
            self._noise_floor = self._noise_floor * 0.88 + rms * 0.12
        else:
            self._noise_floor = self._noise_floor * 0.992 + rms * 0.008
        self._noise_floor = max(12.0, self._noise_floor)
        self._recompute_threshold()

    def listen_once(
        self,
        stt_mode: str = "bilingual",
        timeout: float = 7.0,
        phrase_limit: float = 25.0,
        pause_threshold: float = 0.85,
        beep: bool = True,
        wake_words: Optional[List[str]] = None,
        on_audio_level: Optional[Callable[[float], None]] = None,
    ) -> Tuple[bool, str]:
        if sr is None:
            return False, "Lỗi: Chưa cài thư viện SpeechRecognition / PyAudio."

        self.stop_mic_test()
        self._wake_paused.set()
        self._listen_stop_event.clear()
        self._listen_cancel_event.clear()
        self._is_listening.set()

        frames: List[bytes] = []
        sample_rate = 16000
        sample_width = 2
        speech_start_ts = 0.0
        speech_end_ts = 0.0

        try:
            with self._mic_lock:
                with self._open_microphone() as source:
                    sample_rate = source.SAMPLE_RATE
                    sample_width = source.SAMPLE_WIDTH
                    chunk_sec = float(source.CHUNK) / float(sample_rate)
                    g = self._gain_factor()

                    if not self._calibrated:
                        cal_chunks = max(1, int(0.28 / chunk_sec))
                        cal_rms = sorted(
                            compute_rms_16bit(highpass_filter_16bit(apply_gain_16bit(source.stream.read(source.CHUNK), g)))
                            for _ in range(cal_chunks)
                        )
                        self._noise_floor = max(12.0, cal_rms[int(len(cal_rms) * 0.35)])
                        self._recompute_threshold()
                        self._calibrated = True

                    if beep:
                        self.play_chime("listen")

                    start_time = time.time()
                    speech_started = False
                    last_speech_time = start_time
                    last_lvl_emit = 0.0
                    pre_roll_max = max(4, int(0.48 / chunk_sec))
                    pre_roll: List[bytes] = []

                    while not self._listen_stop_event.is_set():
                        now = time.time()
                        elapsed = now - start_time

                        if not speech_started and elapsed >= timeout:
                            break
                        if speech_started and (now - last_speech_time) >= pause_threshold:
                            break
                        if elapsed >= phrase_limit:
                            break

                        raw_buf = source.stream.read(source.CHUNK)
                        buf = apply_gain_16bit(raw_buf, g)
                        hp_buf = highpass_filter_16bit(buf)
                        rms, clarity = compute_speech_band_metrics(hp_buf, sample_rate=sample_rate)

                        spk_rms = self.speaker_monitor.current_rms if self.speaker_aec_enabled else 0.0
                        base_t = self._energy_threshold if not speech_started else max(16.0, self._energy_threshold * 0.78)
                        vad_info = self.echo_processor.evaluate_vad_frame(
                            mic_rms=rms,
                            voice_clarity=clarity,
                            base_threshold=base_t,
                            speaker_rms=spk_rms,
                        )

                        if on_audio_level and (now - last_lvl_emit) >= 0.065:
                            last_lvl_emit = now
                            net_rms = max(0.0, rms - vad_info["speaker_leak"] * 0.75)
                            on_audio_level(min(1.0, net_rms / 1800.0))

                        if not speech_started:
                            if vad_info["is_voice"]:
                                speech_started = True
                                speech_start_ts = now - len(pre_roll) * chunk_sec
                                frames.extend(pre_roll)
                                frames.append(buf)
                                last_speech_time = now
                            else:
                                self._update_asymmetric_noise_floor(rms, vad_info["speaker_active"])
                                pre_roll.append(buf)
                                if len(pre_roll) > pre_roll_max:
                                    pre_roll.pop(0)
                        else:
                            frames.append(buf)
                            if vad_info["is_voice"]:
                                last_speech_time = now
                    speech_end_ts = time.time()

            if beep and not self._listen_cancel_event.is_set():
                self.play_chime("stop")

            if self._listen_cancel_event.is_set():
                return False, "CANCELLED"

            if not frames:
                return False, "Không thu được giọng nói nào (hoặc bạn đã dừng trước khi nói)."

            audio_data = self._build_audio_data(
                frames,
                sample_rate,
                sample_width,
                pad_sec=0.10,
                capture_start_ts=speech_start_ts,
                capture_end_ts=speech_end_ts,
            )
            return self._transcribe_audio(audio_data, stt_mode=stt_mode, wake_words=wake_words)

        except sr.RequestError as exc:
            return False, f"Lỗi kết nối dịch vụ nhận diện giọng nói Google: {exc}"
        except OSError as exc:
            return False, f"Không mở được micro đã chọn ({self.input_device_name or 'Mặc định'}): {exc}"
        finally:
            if on_audio_level:
                on_audio_level(0.0)
            self._is_listening.clear()
            self._wake_paused.clear()

    def _transcribe_audio(
        self,
        audio_data: "sr.AudioData",
        stt_mode: str,
        wake_words: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        mode = (stt_mode or "bilingual").strip()

        def _recognize_alts(lang_code: str, allow_retry: bool = True) -> List[Tuple[str, float]]:
            rec = sr.Recognizer()
            for attempt in range(2 if allow_retry else 1):
                try:
                    raw = rec.recognize_google(audio_data, language=lang_code, show_all=True)
                    alts = parse_google_alternatives(raw)
                    if alts:
                        return alts
                    return []
                except sr.RequestError:
                    if attempt == 0 and allow_retry:
                        time.sleep(0.12)
                        continue
                    return []
                except Exception:
                    return []
            return []

        if mode in {"vi-VN", "en-US", "en-GB"}:
            alts = _recognize_alts(mode, allow_retry=(wake_words is None))
            if alts:
                if wake_words:
                    for txt, _c in alts[:4]:
                        if extract_wake_command(txt, wake_words) is not None:
                            return True, txt
                return True, alts[0][0]
            return False, "Không nhận diện rõ giọng nói. Hãy thử tăng Độ nhạy / Gain Mic trong Cài đặt → Đàm thoại & Mic."

        # Song ngữ Anh - Việt song song: ưu tiên phản hồi siêu tốc khi dò wake word
        pool = ThreadPoolExecutor(max_workers=2)
        try:
            fut_en = pool.submit(_recognize_alts, "en-US", wake_words is None)
            fut_vi = pool.submit(_recognize_alts, "vi-VN", wake_words is None)
            if wake_words:
                results_map: Dict[str, List[Tuple[str, float]]] = {}
                for fut in as_completed([fut_en, fut_vi]):
                    lang_tag = "en" if fut is fut_en else "vi"
                    alts = fut.result()
                    results_map[lang_tag] = alts
                    for txt, _c in alts[:3]:
                        if extract_wake_command(txt, wake_words) is not None:
                            pool.shutdown(wait=False, cancel_futures=True)
                            return True, txt
                vi_alts = results_map.get("vi", [])
                en_alts = results_map.get("en", [])
            else:
                en_alts = fut_en.result()
                vi_alts = fut_vi.result()
        finally:
            pool.shutdown(wait=False)

        best = select_best_bilingual_hypothesis(
            vi_alts,
            en_alts,
            app_index=self.app_index,
            wake_words=wake_words,
            prefer_vi=(mode == "bilingual_vi"),
            prefer_en=(mode == "bilingual_en"),
        )
        if best:
            return True, best
        return False, "Không nghe rõ câu lệnh. Bạn thử kiểm tra Micro trong Cài đặt → Đàm thoại & Mic."

    # ------------------------------------------------------------------
    # WAKE WORD ENGINE: 2-STEP FLOW + SPEAKER-AWARE VAD + INSTANT CANCEL
    # ------------------------------------------------------------------
    def start_wake_word(
        self,
        wake_words: List[str],
        stt_mode: str,
        on_detected: Callable[[str], None],
        on_prompt_command: Optional[Callable[[], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        on_listening_start: Optional[Callable[[], None]] = None,
        on_listening_end: Optional[Callable[[bool], None]] = None,
        on_audio_level: Optional[Callable[[float], None]] = None,
        two_step_only: bool = True,
        command_pause_sec: float = 0.85,
    ) -> None:
        self.stop_wake_word()
        if sr is None:
            if on_error:
                on_error("Chưa cài SpeechRecognition/PyAudio để bật chế độ gọi rảnh tay.")
            return

        if self.speaker_aec_enabled and not self.speaker_monitor.is_running:
            self.speaker_monitor.start(self.output_device_name)

        self._wake_stop_event.clear()
        self._wake_paused.clear()
        self._wake_thread = threading.Thread(
            target=self._wake_loop,
            args=(
                wake_words,
                stt_mode,
                on_detected,
                on_prompt_command,
                on_error,
                on_listening_start,
                on_listening_end,
                on_audio_level,
                two_step_only,
                command_pause_sec,
            ),
            daemon=True,
        )
        self._wake_thread.start()

    def stop_wake_word(self) -> None:
        self._wake_stop_event.set()
        if self._wake_thread is not None and self._wake_thread.is_alive():
            self._wake_thread.join(timeout=1.5)

    def _read_vad_from_open_source(
        self,
        source: Any,
        max_wait_sec: float = 2.0,
        short_pause_sec: float = 0.22,
        long_pause_sec: float = 0.48,
        max_phrase_sec: float = 12.0,
        on_audio_level: Optional[Callable[[float], None]] = None,
        check_cancel: bool = False,
        pre_roll_sec: float = 0.36,
        pad_sec: float = 0.10,
    ) -> Optional["sr.AudioData"]:
        sample_rate = source.SAMPLE_RATE
        sample_width = source.SAMPLE_WIDTH
        chunk_sec = float(source.CHUNK) / float(sample_rate)
        g = self._gain_factor()

        if not self._calibrated:
            cal_chunks = max(1, int(0.26 / chunk_sec))
            cal_rms = sorted(
                compute_rms_16bit(highpass_filter_16bit(apply_gain_16bit(source.stream.read(source.CHUNK), g)))
                for _ in range(cal_chunks)
            )
            self._noise_floor = max(12.0, cal_rms[int(len(cal_rms) * 0.35)])
            self._recompute_threshold()
            self._calibrated = True

        start_t = time.time()
        started = False
        speech_start_t = start_t
        last_voice_t = start_t
        last_lvl_emit = 0.0
        frames: List[bytes] = []
        pre_roll: List[bytes] = []
        pre_max = max(3, int(pre_roll_sec / chunk_sec))

        while not self._wake_stop_event.is_set() and not self._wake_paused.is_set():
            if check_cancel and self._listen_cancel_event.is_set():
                return None
            now = time.time()
            if not started and (now - start_t) >= max_wait_sec:
                return None
            if started:
                speech_dur = now - speech_start_t
                dynamic_pause = short_pause_sec if speech_dur <= 1.15 else long_pause_sec
                if (now - last_voice_t) >= dynamic_pause:
                    break
                if speech_dur >= max_phrase_sec:
                    break

            raw_buf = source.stream.read(source.CHUNK)
            buf = apply_gain_16bit(raw_buf, g)
            hp_buf = highpass_filter_16bit(buf)
            rms, clarity = compute_speech_band_metrics(hp_buf, sample_rate=sample_rate)

            spk_rms = self.speaker_monitor.current_rms if self.speaker_aec_enabled else 0.0
            base_t = self._energy_threshold if not started else max(16.0, self._energy_threshold * 0.78)
            vad_info = self.echo_processor.evaluate_vad_frame(
                mic_rms=rms,
                voice_clarity=clarity,
                base_threshold=base_t,
                speaker_rms=spk_rms,
            )

            if on_audio_level and (now - last_lvl_emit) >= 0.06:
                last_lvl_emit = now
                net_rms = max(0.0, rms - vad_info["speaker_leak"] * 0.75)
                on_audio_level(min(1.0, net_rms / 1800.0))

            if not started:
                if vad_info["is_voice"]:
                    started = True
                    speech_start_t = now - len(pre_roll) * chunk_sec
                    frames.extend(pre_roll)
                    frames.append(buf)
                    last_voice_t = now
                else:
                    self._update_asymmetric_noise_floor(rms, vad_info["speaker_active"])
                    pre_roll.append(buf)
                    if len(pre_roll) > pre_max:
                        pre_roll.pop(0)
            else:
                frames.append(buf)
                if vad_info["is_voice"]:
                    last_voice_t = now

        if check_cancel and self._listen_cancel_event.is_set():
            return None
        if not started or len(frames) < 2:
            return None
        return self._build_audio_data(
            frames,
            sample_rate,
            sample_width,
            pad_sec=pad_sec,
            capture_start_ts=speech_start_t,
            capture_end_ts=time.time(),
        )

    def _wake_loop(
        self,
        wake_words: List[str],
        stt_mode: str,
        on_detected: Callable[[str], None],
        on_prompt_command: Optional[Callable[[], None]],
        on_error: Optional[Callable[[str], None]],
        on_listening_start: Optional[Callable[[], None]],
        on_listening_end: Optional[Callable[[bool], None]],
        on_audio_level: Optional[Callable[[float], None]],
        two_step_only: bool,
        command_pause_sec: float,
    ) -> None:
        targets = [w.strip() for w in wake_words if w.strip()]

        while not self._wake_stop_event.is_set():
            if self._wake_paused.is_set() or self._is_speaking.is_set() or self._is_listening.is_set():
                time.sleep(0.06)
                continue

            try:
                with self._mic_lock:
                    with self._open_microphone() as source:
                        while (
                            not self._wake_stop_event.is_set()
                            and not self._wake_paused.is_set()
                            and not self._is_speaking.is_set()
                            and not self._is_listening.is_set()
                        ):
                            audio = self._read_vad_from_open_source(
                                source,
                                max_wait_sec=1.6,
                                short_pause_sec=0.22,
                                long_pause_sec=0.45,
                                max_phrase_sec=2.8,
                                on_audio_level=None,
                                pre_roll_sec=0.32,
                                pad_sec=0.06,
                            )
                            if audio is None or self._wake_stop_event.is_set() or self._wake_paused.is_set():
                                continue

                            ok, heard = self._transcribe_audio(audio, stt_mode=stt_mode, wake_words=targets)
                            if not ok or not heard:
                                continue

                            trailing_cmd = extract_wake_command(heard, targets)
                            if trailing_cmd is None:
                                continue

                            if not two_step_only and trailing_cmd and len(trailing_cmd.split()) >= 2:
                                self.play_chime("ack")
                                on_detected(trailing_cmd)
                                break

                            self._listen_cancel_event.clear()
                            self._listen_stop_event.clear()
                            self._is_listening.set()
                            self.play_chime("listen")
                            if on_listening_start:
                                on_listening_start()
                            elif on_prompt_command:
                                on_prompt_command()

                            got_command = False
                            try:
                                follow_audio = self._read_vad_from_open_source(
                                    source,
                                    max_wait_sec=6.5,
                                    short_pause_sec=max(0.50, command_pause_sec * 0.70),
                                    long_pause_sec=max(0.75, command_pause_sec),
                                    max_phrase_sec=16.0,
                                    on_audio_level=on_audio_level,
                                    check_cancel=True,
                                    pre_roll_sec=0.45,
                                    pad_sec=0.10,
                                )
                                if (
                                    follow_audio is not None
                                    and not self._wake_stop_event.is_set()
                                    and not self._listen_cancel_event.is_set()
                                ):
                                    self.play_chime("stop")
                                    f_ok, f_text = self._transcribe_audio(follow_audio, stt_mode=stt_mode, wake_words=None)
                                    if f_ok and f_text:
                                        got_command = True
                                        on_detected(f_text)
                                        break
                                else:
                                    if not self._listen_cancel_event.is_set():
                                        self.play_chime("stop")
                            finally:
                                if on_audio_level:
                                    on_audio_level(0.0)
                                self._is_listening.clear()
                                if on_listening_end:
                                    on_listening_end(got_command)
            except OSError as exc:
                if on_error:
                    on_error(f"Lỗi micro khi nghe rảnh tay ({self.input_device_name or 'Mặc định'}): {exc}")
                time.sleep(2.0)

    # ------------------------------------------------------------------
    # TTS SIÊU TỐC: Cache đĩa + Định tuyến đúng Loa/Tai nghe đã chọn
    # ------------------------------------------------------------------
    def _cache_file_for(self, text: str, voice: str, rate: str) -> Path:
        return self.cache_dir / f"{tts_cache_key(text, voice, rate)}.mp3"

    def prewarm_phrases(self, phrases: List[str], voice: str, rate: str) -> None:
        edge_tts_mod = _lazy_edge_tts()
        if edge_tts_mod is None or str(voice).startswith("sapi5:"):
            return

        def _bg_warm() -> None:
            loop = asyncio.new_event_loop()
            try:
                for p in phrases:
                    clean = p.strip()
                    if not clean:
                        continue
                    cfile = self._cache_file_for(clean, voice, rate)
                    if cfile.exists() and cfile.stat().st_size > 100:
                        continue
                    try:
                        loop.run_until_complete(self._synthesize_edge_tts(clean, str(cfile), voice=voice, rate=rate))
                    except Exception:
                        pass
            finally:
                loop.close()

        threading.Thread(target=_bg_warm, daemon=True).start()

    def play_instant_ack(self, phrase: str = "Đã nhận.", voice: str = "vi-VN-HoaiMyNeural", rate: str = "+15%") -> None:
        def _ack_worker() -> None:
            self.play_chime("ack")
            if not phrase.strip():
                return
            cfile = self._cache_file_for(phrase.strip(), voice, rate)
            if cfile.exists() and cfile.stat().st_size > 100:
                self._tts_stop_event.clear()
                self._is_speaking.set()
                try:
                    self._play_mp3_smart(cfile)
                finally:
                    self._is_speaking.clear()

        threading.Thread(target=_ack_worker, daemon=True).start()

    def speak(
        self,
        text: str,
        voice: str = "vi-VN-HoaiMyNeural",
        rate: str = "+15%",
        interrupt: bool = True,
    ) -> None:
        clean = text.strip()
        if not clean:
            return
        if interrupt:
            self.stop_speaking()
        self._tts_stop_event.clear()
        self._tts_queue.put((clean, voice, rate))

    def stop_speaking(self) -> None:
        self._tts_stop_event.set()
        while not self._tts_queue.empty():
            try:
                self._tts_queue.get_nowait()
            except queue.Empty:
                break
        self._stop_mci_audio()

    @staticmethod
    def _stop_mci_audio() -> None:
        if os.name != "nt":
            return
        try:
            winmm = ctypes.windll.winmm
            winmm.mciSendStringW("stop eddie_tts", None, 0, 0)
            winmm.mciSendStringW("close eddie_tts", None, 0, 0)
        except Exception:
            pass

    def _play_mp3_smart(self, mp3_path: Path) -> bool:
        if self.output_device_name and self._web_audio_player is not None:
            try:
                b64 = base64.b64encode(mp3_path.read_bytes()).decode("ascii")
                if self._web_audio_player(b64, self.output_device_name):
                    est_sec = max(0.7, min(6.0, mp3_path.stat().st_size / 6500.0))
                    end_t = time.time() + est_sec
                    while time.time() < end_t and not self._tts_stop_event.is_set():
                        time.sleep(0.08)
                    return True
            except Exception:
                pass
        return self._play_mp3_windows(str(mp3_path))

    def _play_mp3_windows(self, mp3_path: str) -> bool:
        if os.name != "nt":
            return False
        with self._tts_play_lock:
            try:
                winmm = ctypes.windll.winmm
                self._stop_mci_audio()
                rc_open = winmm.mciSendStringW(f'open "{mp3_path}" type mpegvideo alias eddie_tts', None, 0, 0)
                if rc_open != 0:
                    return False
                winmm.mciSendStringW("play eddie_tts", None, 0, 0)

                status_buf = ctypes.create_unicode_buffer(64)
                while not self._tts_stop_event.is_set():
                    winmm.mciSendStringW("status eddie_tts mode", status_buf, 64, 0)
                    if status_buf.value.lower() != "playing":
                        break
                    time.sleep(0.05)

                self._stop_mci_audio()
                return True
            except Exception:
                return False

    def _prune_cache_if_needed(self, max_files: int = 80) -> None:
        try:
            mp3s = sorted(self.cache_dir.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in mp3s[max_files:]:
                try:
                    old.unlink()
                except OSError:
                    pass
        except OSError:
            pass

    def _tts_worker(self) -> None:
        sapi_engine = None
        tts_loop = None

        while True:
            item = self._tts_queue.get()
            if item is None:
                break
            raw_text, voice, rate = item
            if self._tts_stop_event.is_set():
                continue

            spoken = re.sub(r"https?://\S+", "trang web", raw_text)
            spoken = spoken.replace("->", ". ").replace("\n", ". ").strip()
            spoken = re.sub(r"\s+", " ", spoken)
            if len(spoken) > 260:
                spoken = spoken[:260] + "..."

            self._is_speaking.set()
            played = False
            try:
                edge_mod = _lazy_edge_tts() if not str(voice).startswith("sapi5:") else None
                if edge_mod is not None:
                    cfile = self._cache_file_for(spoken, voice, rate)
                    try:
                        if not (cfile.exists() and cfile.stat().st_size > 100):
                            if tts_loop is None:
                                tts_loop = asyncio.new_event_loop()
                            tts_loop.run_until_complete(
                                self._synthesize_edge_tts(spoken, str(cfile), voice=voice, rate=rate)
                            )
                            self._prune_cache_if_needed()
                        if not self._tts_stop_event.is_set() and cfile.exists() and cfile.stat().st_size > 100:
                            played = self._play_mp3_smart(cfile)
                    except Exception:
                        played = False

                if not played and not self._tts_stop_event.is_set():
                    if sapi_engine is None:
                        p_mod = _lazy_pyttsx3()
                        if p_mod is not None:
                            try:
                                sapi_engine = p_mod.init()
                                sapi_engine.setProperty("rate", 190)
                            except Exception:
                                sapi_engine = None
                    if sapi_engine is not None:
                        try:
                            sapi_engine.say(spoken)
                            sapi_engine.runAndWait()
                        except Exception:
                            pass
            finally:
                time.sleep(0.08)
                self._is_speaking.clear()

    @staticmethod
    async def _synthesize_edge_tts(text: str, out_path: str, voice: str, rate: str) -> None:
        edge_mod = _lazy_edge_tts()
        if edge_mod is None:
            return
        communicate = edge_mod.Communicate(text=text, voice=voice, rate=rate)
        await communicate.save(out_path)
