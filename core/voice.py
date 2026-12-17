"""Xử lý giọng nói siêu nhạy & siêu tốc (v26.12.17.15.01):
1. Tự động khuếch đại tín hiệu giọng nói từ xa (Software AGC / Normalization) giúp gọi 'EDDIE' nhạy
   ngay cả khi ngồi cách xa micro, không cần ghé sát miệng.
2. Ngưỡng VAD thích nghi theo độ ồn nền với 3 mức độ nhạy (high / normal / low) + bộ đệm tiền âm 0.65s.
3. Khớp từ khóa gọi mờ (Fuzzy Wake Word) nhận diện tốt cả tiếng Anh lẫn giọng Anh-Việt.
4. TTS Cache trên đĩa + Phản hồi tức thì ('Đã nhận.') ngay khi ghi nhận yêu cầu.
"""

import array
import asyncio
from concurrent.futures import ThreadPoolExecutor
import ctypes
import difflib
import hashlib
import math
import os
from pathlib import Path
import queue
import re
import threading
import time
from typing import Any, Callable, List, Optional, Tuple

try:
    import speech_recognition as sr
except ImportError:
    sr = None

import io
import struct
import wave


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


def _build_chime_wav_bytes(notes: List[Tuple[int, float]], sample_rate: int = 22050, volume: float = 0.28) -> bytes:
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
                env = min(1.0, i / (n_samples * 0.15 + 1.0)) * min(1.0, (n_samples - i) / (n_samples * 0.25 + 1.0))
                val = int(32767 * volume * env * math.sin(2.0 * math.pi * freq * t))
                frames.extend(struct.pack("<h", max(-32767, min(32767, val))))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


_CHIME_LISTEN_WAV = _build_chime_wav_bytes([(880, 0.065)])
_CHIME_STOP_WAV = _build_chime_wav_bytes([(587, 0.060)])
_CHIME_ACK_WAV = _build_chime_wav_bytes([(740, 0.045), (1046, 0.065)])

try:
    import winsound
except ImportError:
    winsound = None

from core.app_index import InstalledAppIndex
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
    "high": {"mult": 1.32, "min_floor": 65.0, "max_floor": 420.0},
    "normal": {"mult": 1.48, "min_floor": 110.0, "max_floor": 600.0},
    "low": {"mult": 1.75, "min_floor": 180.0, "max_floor": 850.0},
}


def play_beep(freq: int = 880, duration_ms: int = 85) -> None:
    if winsound is not None:
        try:
            wav_data = _CHIME_LISTEN_WAV if freq >= 700 else _CHIME_STOP_WAV
            winsound.PlaySound(wav_data, winsound.SND_MEMORY | winsound.SND_ASYNC)
        except Exception:
            pass


def play_ack_chime() -> None:
    if winsound is not None:
        try:
            winsound.PlaySound(_CHIME_ACK_WAV, winsound.SND_MEMORY | winsound.SND_ASYNC)
        except Exception:
            pass


def compute_rms_16bit(pcm_bytes: bytes) -> float:
    if not pcm_bytes or len(pcm_bytes) < 2:
        return 0.0
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if not samples:
        return 0.0
    total = sum(s * s for s in samples)
    return math.sqrt(total / len(samples))


def highpass_filter_16bit(pcm_bytes: bytes, alpha: float = 0.96) -> bytes:
    """Bộ lọc thông cao bậc 1 loại bỏ DC offset, tiếng ù quạt/điện nền trước khi khuếch đại AGC."""
    if not pcm_bytes or len(pcm_bytes) < 4:
        return pcm_bytes
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if len(samples) < 2:
        return pcm_bytes

    out = array.array("h", [0] * len(samples))
    prev_x = float(samples[0])
    prev_y = 0.0
    for i in range(1, len(samples)):
        x = float(samples[i])
        y = alpha * (prev_y + x - prev_x)
        prev_x = x
        prev_y = y
        if y > 32767.0:
            out[i] = 32767
        elif y < -32767.0:
            out[i] = -32767
        else:
            out[i] = int(y)
    return out.tobytes()


def pad_silence_16bit(pcm_bytes: bytes, sample_rate: int = 16000, pad_sec: float = 0.25) -> bytes:
    """Thêm khoảng lặng sạch ở đầu & cuối đoạn thu âm để Google STT không cắt mất âm đầu/cuối."""
    if not pcm_bytes:
        return pcm_bytes
    pad_samples = max(0, int(sample_rate * pad_sec))
    silence = b"\x00\x00" * pad_samples
    return silence + pcm_bytes + silence


COMMON_ENGLISH_TECH_TERMS = (
    "AutoCAD",
    "Revit",
    "Edge",
    "Chrome",
    "Firefox",
    "Brave",
    "Notion",
    "YouTube",
    "Facebook",
    "Discord",
    "Spotify",
    "Excel",
    "Word",
    "PowerPoint",
    "Photoshop",
    "GitHub",
    "Python",
    "VS Code",
    "Teamfight Tactics",
    "PDF",
    "Google",
    "Gmail",
    "ChatGPT",
    "Gemini",
    "Ollama",
    "Windows",
)


def parse_google_alternatives(raw_result: object) -> List[Tuple[str, float]]:
    """Trích xuất danh sách (transcript, confidence) từ phản hồi show_all=True của Google STT."""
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
        conf = float(item.get("confidence", max(0.45, 0.82 - idx * 0.08)))
        out.append((txt, conf))
    return out


def repair_mixed_viet_eng_transcript(
    vi_text: str,
    en_alts: List[Tuple[str, float]],
    app_index: Optional[InstalledAppIndex] = None,
) -> str:
    """Cải thiện nhận diện câu pha trộn Việt–Anh (vd: 'tìm kiếm phần mềm AutoCAD bằng Edge'):
    nếu nhánh en-US nhận ra tên phần mềm/thuật ngữ tiếng Anh chuẩn có âm gần với một cụm bị nghe nhầm trong vi-VN,
    tự động phục hồi chính tả tiếng Anh chuẩn.
    """
    vi = (vi_text or "").strip()
    if not vi or not en_alts:
        return vi

    # Thu thập danh sách thuật ngữ tiếng Anh chuẩn xuất hiện trong các phương án en-US
    vocab = list(COMMON_ENGLISH_TECH_TERMS)
    if app_index is not None:
        vocab.extend(app_index.get_all_names())

    en_joined = " | ".join(t for t, _ in en_alts[:3]).lower()
    detected_en_terms: List[str] = []
    seen_low = set()
    for term in vocab:
        tl = term.strip().lower()
        if len(tl) < 3 or tl in seen_low:
            continue
        if re.search(rf"(?:^|\W){re.escape(tl)}(?:$|\W)", en_joined):
            seen_low.add(tl)
            detected_en_terms.append(term.strip())

    if not detected_en_terms:
        return vi

    # Nếu câu tiếng Việt có dạng "... bằng <từ nghe nhầm>" mà en-US bắt được "Edge"/"Chrome"/"Firefox"
    for b_term in ("Edge", "Chrome", "Firefox", "Brave"):
        if b_term in detected_en_terms and b_term.lower() not in vi.lower():
            m_b = re.search(r"(\b(?:bằng|trên|qua|dùng)\s+)([^\s,.;!?]+)$", vi, flags=re.I)
            if m_b and m_b.group(2).lower() not in {"google", "youtube", "web", "máy"}:
                vi = vi[: m_b.start(2)] + b_term

    # Nếu câu mở app ngắn ("mở <từ nghe nhầm>") mà en-US bắt được tên app cài sẵn trong máy
    m_open = re.match(r"^(mở|vào|khởi động|chạy|bật|đóng|tắt)\s+(.+)$", vi, flags=re.I)
    if m_open and app_index is not None:
        vi_target = m_open.group(2).strip()
        if app_index.find_best_match(vi_target, fuzzy_cutoff=0.80) is None:
            for term in detected_en_terms:
                if app_index.find_best_match(term, fuzzy_cutoff=0.80) is not None:
                    return f"{m_open.group(1)} {term}"

    return vi


def select_best_bilingual_hypothesis(
    vi_alts: List[Tuple[str, float]],
    en_alts: List[Tuple[str, float]],
    app_index: Optional[InstalledAppIndex] = None,
    wake_words: Optional[List[str]] = None,
) -> str:
    """Chấm điểm đa giả thuyết giữa các phương án vi-VN và en-US dựa trên:
    độ tin cậy âm học (confidence), từ khóa gọi EDDIE, dấu thanh tiếng Việt, và tên phần mềm tiếng Anh.
    """
    if not vi_alts and not en_alts:
        return ""
    if not vi_alts:
        return en_alts[0][0]
    if not en_alts:
        return vi_alts[0][0]

    # Chọn phương án tốt nhất trong nhóm vi-VN (ưu tiên phương án khớp wake_word nếu có)
    best_vi, vi_conf = vi_alts[0]
    if wake_words:
        for txt, c in vi_alts[:3]:
            if extract_wake_command(txt, wake_words) is not None and c >= vi_conf - 0.12:
                best_vi, vi_conf = txt, c
                break

    best_en, en_conf = en_alts[0]
    if wake_words:
        for txt, c in en_alts[:3]:
            if extract_wake_command(txt, wake_words) is not None and c >= en_conf - 0.12:
                best_en, en_conf = txt, c
                break

    # Nếu bản vi-VN KHÔNG có dấu tiếng Việt -> gần như chắc chắn người dùng đang nói tiếng Anh
    if not has_vietnamese_diacritics(best_vi):
        if en_conf >= vi_conf - 0.08:
            return best_en

    # Nếu bản en-US có độ tin cậy rất cao và bắt đầu bằng câu lệnh/câu hỏi tiếng Anh chuẩn
    if (
        en_conf >= 0.85
        and en_conf > vi_conf + 0.10
        and re.match(r"^(?:eddie|hey eddie|open|play|search|what|how|find|close|volume|lock|compare|explain)\b", best_en, flags=re.I)
    ):
        return best_en

    merged = resolve_bilingual_transcript(best_vi, best_en, app_index=app_index, wake_words=wake_words)
    if has_vietnamese_diacritics(merged):
        merged = repair_mixed_viet_eng_transcript(merged, en_alts, app_index=app_index)
    return merged


def normalize_pcm_16bit(pcm_bytes: bytes, target_peak: int = 18000, max_gain: float = 6.0) -> bytes:
    """Tự động khuếch đại (AGC) đoạn ghi âm nhỏ khi người dùng nói từ xa micro mà không gây vỡ tiếng."""
    if not pcm_bytes or len(pcm_bytes) < 4:
        return pcm_bytes
    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if not samples:
        return pcm_bytes

    peak = max(abs(min(samples)), abs(max(samples)))
    if peak < 80 or peak >= target_peak:
        return pcm_bytes

    gain = min(max_gain, float(target_peak) / float(peak))
    if gain <= 1.12:
        return pcm_bytes

    boosted = array.array(
        "h",
        (max(-32767, min(32767, int(s * gain))) for s in samples),
    )
    return boosted.tobytes()


def has_vietnamese_diacritics(text: str) -> bool:
    return bool(
        re.search(
            r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
            text,
            flags=re.I,
        )
    )


def extract_wake_command(heard_text: str, wake_words: List[str]) -> Optional[str]:
    text = heard_text.strip()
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
            for tgt in ("eddie", "eddy", "edie"):
                if difflib.SequenceMatcher(None, first_word, tgt).ratio() >= 0.75:
                    return text[len(tokens[0]):].strip().lstrip(",.:;!?- ")
        if len(tokens) >= 2:
            two_words = f"{tokens[0]} {tokens[1]}".lower()
            for tgt in ("ê đi", "ét đi", "e đi", "hey eddie", "hey eddy"):
                if difflib.SequenceMatcher(None, two_words, tgt).ratio() >= 0.78:
                    idx_end = text.lower().find(tokens[1].lower(), len(tokens[0])) + len(tokens[1])
                    return text[idx_end:].strip().lstrip(",.:;!?- ")

    return None


def resolve_bilingual_transcript(
    vi_text: str,
    en_text: str,
    app_index: Optional[InstalledAppIndex] = None,
    wake_words: Optional[List[str]] = None,
) -> str:
    vi = (vi_text or "").strip()
    en = (en_text or "").strip()
    if not vi:
        return en
    if not en:
        return vi

    if wake_words:
        vi_wake = extract_wake_command(vi, wake_words)
        en_wake = extract_wake_command(en, wake_words)
        if en_wake is not None and vi_wake is None:
            if has_vietnamese_diacritics(vi) and len(vi.split()) >= 2:
                vi_after = " ".join(vi.split()[1:])
                if len(vi_after) >= len(en_wake):
                    return f"EDDIE {vi_after}"
            return en

    if not has_vietnamese_diacritics(vi):
        return en

    m_vi = re.match(r"^(mở|vào|khởi động|chạy|bật|đóng|tắt|open|close|launch)\s+(.+)$", vi, flags=re.I)
    m_en = re.match(r"^(open|launch|start|close|kill|more|mo|ma)\s+(.+)$", en, flags=re.I)

    if m_vi and app_index is not None:
        vi_verb = m_vi.group(1)
        vi_target = m_vi.group(2).strip()
        en_target = m_en.group(2).strip() if m_en else en

        en_match = app_index.find_best_match(en_target, fuzzy_cutoff=0.72)
        vi_match = app_index.find_best_match(vi_target, fuzzy_cutoff=0.80)

        if en_match is not None and vi_match is None:
            return f"{vi_verb} {en_match[0]}"

        if re.match(r"^(open|launch|start|close|kill)\s+", en, flags=re.I):
            if en_match is not None:
                return f"open {en_match[0]}"
            return en

    return vi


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

        self._noise_floor: float = 95.0
        self._energy_threshold: float = 125.0
        self._calibrated: bool = False

    def set_mic_options(self, sensitivity: str = "high", auto_gain: bool = True) -> None:
        self.sensitivity = sensitivity if sensitivity in SENSITIVITY_PRESETS else "high"
        self.auto_gain = bool(auto_gain)
        preset = SENSITIVITY_PRESETS[self.sensitivity]
        self._energy_threshold = max(
            preset["min_floor"],
            min(preset["max_floor"], self._noise_floor * preset["mult"]),
        )

    @property
    def is_listening(self) -> bool:
        return self._is_listening.is_set()

    def stop_listening_and_process(self) -> None:
        self._listen_stop_event.set()

    def cancel_listening(self) -> None:
        self._listen_cancel_event.set()
        self._listen_stop_event.set()

    def calibrate_noise(self, duration: float = 0.8) -> Tuple[bool, int]:
        if sr is None:
            return False, int(self._energy_threshold)
        self._wake_paused.set()
        try:
            with self._mic_lock:
                with sr.Microphone() as source:
                    chunks = max(1, int(duration * source.SAMPLE_RATE / source.CHUNK))
                    rms_vals = [compute_rms_16bit(source.stream.read(source.CHUNK)) for _ in range(chunks)]
            if rms_vals:
                rms_vals.sort()
                median_rms = rms_vals[len(rms_vals) // 2]
            else:
                median_rms = 90.0
            self._noise_floor = max(35.0, median_rms)
            preset = SENSITIVITY_PRESETS[self.sensitivity]
            self._energy_threshold = max(
                preset["min_floor"],
                min(preset["max_floor"], self._noise_floor * preset["mult"]),
            )
            self._calibrated = True
            return True, int(self._energy_threshold)
        except OSError:
            return False, int(self._energy_threshold)
        finally:
            self._wake_paused.clear()

    def _build_audio_data(self, frames: List[bytes], sample_rate: int, sample_width: int) -> "sr.AudioData":
        raw_pcm = b"".join(frames)
        if sample_width == 2:
            raw_pcm = highpass_filter_16bit(raw_pcm, alpha=0.96)
            if self.auto_gain:
                raw_pcm = normalize_pcm_16bit(raw_pcm, target_peak=18000, max_gain=6.0)
            raw_pcm = pad_silence_16bit(raw_pcm, sample_rate=sample_rate, pad_sec=0.12)
        return sr.AudioData(raw_pcm, sample_rate, sample_width)

    def listen_once(
        self,
        stt_mode: str = "bilingual",
        timeout: float = 7.0,
        phrase_limit: float = 25.0,
        pause_threshold: float = 0.85,
        beep: bool = True,
        wake_words: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        if sr is None:
            return False, "Lỗi: Chưa cài thư viện SpeechRecognition / PyAudio."

        self._wake_paused.set()
        self._listen_stop_event.clear()
        self._listen_cancel_event.clear()
        self._is_listening.set()

        frames: List[bytes] = []
        sample_rate = 16000
        sample_width = 2

        try:
            with self._mic_lock:
                with sr.Microphone() as source:
                    sample_rate = source.SAMPLE_RATE
                    sample_width = source.SAMPLE_WIDTH
                    chunk_sec = float(source.CHUNK) / float(sample_rate)

                    if not self._calibrated:
                        cal_chunks = max(1, int(0.35 / chunk_sec))
                        cal_rms = sorted(compute_rms_16bit(source.stream.read(source.CHUNK)) for _ in range(cal_chunks))
                        self._noise_floor = max(35.0, cal_rms[len(cal_rms) // 2])
                        preset = SENSITIVITY_PRESETS[self.sensitivity]
                        self._energy_threshold = max(
                            preset["min_floor"],
                            min(preset["max_floor"], self._noise_floor * preset["mult"]),
                        )
                        self._calibrated = True

                    if beep:
                        play_beep(920, 85)

                    start_time = time.time()
                    speech_started = False
                    last_speech_time = start_time
                    pre_roll_max = max(4, int(0.65 / chunk_sec))
                    pre_roll: List[bytes] = []
                    onset_thresh = self._energy_threshold
                    sustain_thresh = max(55.0, self._energy_threshold * 0.84)

                    while not self._listen_stop_event.is_set():
                        now = time.time()
                        elapsed = now - start_time

                        if not speech_started and elapsed >= timeout:
                            break
                        if speech_started and (now - last_speech_time) >= pause_threshold:
                            break
                        if elapsed >= phrase_limit:
                            break

                        buf = source.stream.read(source.CHUNK)
                        rms = compute_rms_16bit(buf)

                        if not speech_started:
                            if rms >= onset_thresh:
                                speech_started = True
                                frames.extend(pre_roll)
                                frames.append(buf)
                                last_speech_time = now
                            else:
                                pre_roll.append(buf)
                                if len(pre_roll) > pre_roll_max:
                                    pre_roll.pop(0)
                        else:
                            frames.append(buf)
                            if rms >= sustain_thresh:
                                last_speech_time = now

            if beep:
                play_beep(580, 75)

            if self._listen_cancel_event.is_set():
                return False, "CANCELLED"

            if not frames:
                return False, "Không thu được giọng nói nào (hoặc bạn đã dừng trước khi nói)."

            audio_data = self._build_audio_data(frames, sample_rate, sample_width)
            return self._transcribe_audio(audio_data, stt_mode=stt_mode, wake_words=wake_words)

        except sr.RequestError as exc:
            return False, f"Lỗi kết nối dịch vụ nhận diện giọng nói Google: {exc}"
        except OSError as exc:
            return False, f"Không tìm thấy micro hoặc chưa cài PyAudio hợp lệ trên máy: {exc}"
        finally:
            self._is_listening.clear()
            self._wake_paused.clear()

    def _transcribe_audio(
        self,
        audio_data: "sr.AudioData",
        stt_mode: str,
        wake_words: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        mode = (stt_mode or "bilingual").strip()

        def _recognize_alts(lang_code: str) -> List[Tuple[str, float]]:
            rec = sr.Recognizer()
            try:
                raw = rec.recognize_google(audio_data, language=lang_code, show_all=True)
                return parse_google_alternatives(raw)
            except Exception:
                return []

        if mode in {"vi-VN", "en-US", "en-GB"}:
            alts = _recognize_alts(mode)
            if alts:
                # Nếu đang nghe wake word, ưu tiên phương án có tên EDDIE trong top 3
                if wake_words:
                    for txt, _c in alts[:3]:
                        if extract_wake_command(txt, wake_words) is not None:
                            return True, txt
                return True, alts[0][0]
            return False, "Không nhận diện rõ giọng nói. Hãy thử nói chậm và rõ hơn."

        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_vi = pool.submit(_recognize_alts, "vi-VN")
            fut_en = pool.submit(_recognize_alts, "en-US")
            vi_alts = fut_vi.result()
            en_alts = fut_en.result()

        best = select_best_bilingual_hypothesis(
            vi_alts, en_alts, app_index=self.app_index, wake_words=wake_words
        )
        if best:
            return True, best
        return False, "Không nghe rõ câu lệnh. Bạn vui lòng nói lại rõ chữ hơn."

    def start_wake_word(
        self,
        wake_words: List[str],
        stt_mode: str,
        on_detected: Callable[[str], None],
        on_prompt_command: Callable[[], None],
        on_error: Callable[[str], None],
    ) -> None:
        self.stop_wake_word()
        if sr is None:
            on_error("Chưa cài SpeechRecognition/PyAudio để bật chế độ gọi rảnh tay.")
            return

        self._wake_stop_event.clear()
        self._wake_paused.clear()
        self._wake_thread = threading.Thread(
            target=self._wake_loop,
            args=(wake_words, stt_mode, on_detected, on_prompt_command, on_error),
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
        max_wait_sec: float = 2.5,
        short_pause_sec: float = 0.42,
        long_pause_sec: float = 0.80,
        max_phrase_sec: float = 10.0,
    ) -> Optional["sr.AudioData"]:
        sample_rate = source.SAMPLE_RATE
        sample_width = source.SAMPLE_WIDTH
        chunk_sec = float(source.CHUNK) / float(sample_rate)
        preset = SENSITIVITY_PRESETS[self.sensitivity]

        if not self._calibrated:
            cal_chunks = max(1, int(0.30 / chunk_sec))
            cal_rms = sorted(compute_rms_16bit(source.stream.read(source.CHUNK)) for _ in range(cal_chunks))
            self._noise_floor = max(35.0, cal_rms[len(cal_rms) // 2])
            self._energy_threshold = max(
                preset["min_floor"],
                min(preset["max_floor"], self._noise_floor * preset["mult"]),
            )
            self._calibrated = True

        start_t = time.time()
        started = False
        speech_start_t = start_t
        last_voice_t = start_t
        frames: List[bytes] = []
        pre_roll: List[bytes] = []
        pre_max = max(3, int(0.45 / chunk_sec))

        while not self._wake_stop_event.is_set() and not self._wake_paused.is_set():
            now = time.time()
            if not started and (now - start_t) >= max_wait_sec:
                return None
            if started:
                speech_dur = now - speech_start_t
                dynamic_pause = short_pause_sec if speech_dur <= 1.25 else long_pause_sec
                if (now - last_voice_t) >= dynamic_pause:
                    break
                if speech_dur >= max_phrase_sec:
                    break

            buf = source.stream.read(source.CHUNK)
            rms = compute_rms_16bit(buf)
            onset_thresh = self._energy_threshold
            sustain_thresh = max(55.0, self._energy_threshold * 0.82)

            if not started:
                if rms >= onset_thresh:
                    started = True
                    speech_start_t = now
                    frames.extend(pre_roll)
                    frames.append(buf)
                    last_voice_t = now
                else:
                    self._noise_floor = self._noise_floor * 0.96 + rms * 0.04
                    self._energy_threshold = max(
                        preset["min_floor"],
                        min(preset["max_floor"], self._noise_floor * preset["mult"]),
                    )
                    pre_roll.append(buf)
                    if len(pre_roll) > pre_max:
                        pre_roll.pop(0)
            else:
                frames.append(buf)
                if rms >= sustain_thresh:
                    last_voice_t = now

        if not started or len(frames) < 3:
            return None
        return self._build_audio_data(frames, sample_rate, sample_width)

    def _wake_loop(
        self,
        wake_words: List[str],
        stt_mode: str,
        on_detected: Callable[[str], None],
        on_prompt_command: Callable[[], None],
        on_error: Callable[[str], None],
    ) -> None:
        targets = [w.strip() for w in wake_words if w.strip()]

        while not self._wake_stop_event.is_set():
            if self._wake_paused.is_set() or self._is_speaking.is_set() or self._is_listening.is_set():
                time.sleep(0.08)
                continue

            try:
                with self._mic_lock:
                    with sr.Microphone() as source:
                        while (
                            not self._wake_stop_event.is_set()
                            and not self._wake_paused.is_set()
                            and not self._is_speaking.is_set()
                            and not self._is_listening.is_set()
                        ):
                            audio = self._read_vad_from_open_source(
                                source,
                                max_wait_sec=2.0,
                                short_pause_sec=0.40,
                                long_pause_sec=0.78,
                                max_phrase_sec=11.0,
                            )
                            if audio is None or self._wake_stop_event.is_set() or self._wake_paused.is_set():
                                continue

                            ok, heard = self._transcribe_audio(audio, stt_mode=stt_mode, wake_words=targets)
                            if not ok or not heard:
                                continue

                            trailing_cmd = extract_wake_command(heard, targets)
                            if trailing_cmd is None:
                                continue

                            if trailing_cmd:
                                play_ack_chime()
                                on_detected(trailing_cmd)
                                break

                            play_beep(920, 75)
                            on_prompt_command()
                            follow_audio = self._read_vad_from_open_source(
                                source,
                                max_wait_sec=5.0,
                                short_pause_sec=0.55,
                                long_pause_sec=0.95,
                                max_phrase_sec=14.0,
                            )
                            if follow_audio is not None:
                                f_ok, f_text = self._transcribe_audio(follow_audio, stt_mode=stt_mode, wake_words=targets)
                                if f_ok and f_text:
                                    play_ack_chime()
                                    on_detected(f_text)
                                    break
            except OSError as exc:
                on_error(f"Lỗi micro khi nghe rảnh tay: {exc}")
                time.sleep(2.0)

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
            play_ack_chime()
            if not phrase.strip():
                return
            cfile = self._cache_file_for(phrase.strip(), voice, rate)
            if cfile.exists() and cfile.stat().st_size > 100:
                self._tts_stop_event.clear()
                self._is_speaking.set()
                try:
                    self._play_mp3_windows(str(cfile))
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
                            played = self._play_mp3_windows(str(cfile))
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
                time.sleep(0.1)
                self._is_speaking.clear()

    @staticmethod
    async def _synthesize_edge_tts(text: str, out_path: str, voice: str, rate: str) -> None:
        edge_mod = _lazy_edge_tts()
        if edge_mod is None:
            return
        communicate = edge_mod.Communicate(text=text, voice=voice, rate=rate)
        await communicate.save(out_path)
