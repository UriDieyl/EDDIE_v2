"""Xử lý giọng nói siêu tốc v6:
1. TTS Cache trên đĩa + Vòng lặp asyncio duy nhất + Nạp trước (pre-warm) mẫu phản hồi:
   - Nghe thử giọng đọc & các câu phản hồi lặp lại phát gần như TỨC THÌ (< 50ms).
   - Phản hồi xác nhận ngay lập tức (tiếng chime + giọng 'Đã nhận' đã cache sẵn) ngay khi ghi nhận yêu cầu.
2. Nhận diện song ngữ song song (vi-VN + en-US) + khớp mờ danh sách phần mềm cài đặt.
3. Gọi rảnh tay chạy ngầm ('EDDIE, mở YouTube') dùng VAD + thu âm chủ động dừng/hủy tức thì.
"""

import array
import asyncio
from concurrent.futures import ThreadPoolExecutor
import ctypes
import hashlib
import math
import os
from pathlib import Path
import queue
import re
import threading
import time
from typing import Callable, List, Optional, Tuple

try:
    import speech_recognition as sr
except ImportError:
    sr = None

try:
    import pyttsx3
except ImportError:
    pyttsx3 = None

try:
    import edge_tts
except ImportError:
    edge_tts = None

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


def play_beep(freq: int = 880, duration_ms: int = 90) -> None:
    if winsound is not None:
        try:
            winsound.Beep(freq, duration_ms)
        except Exception:
            pass


def play_ack_chime() -> None:
    """Phát âm thanh xác nhận ngắn 2 nốt tăng dần cực nhanh (~90ms) ngay khi nhận lệnh."""
    if winsound is not None:
        try:
            winsound.Beep(740, 45)
            winsound.Beep(1046, 55)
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
    return None


def resolve_bilingual_transcript(
    vi_text: str,
    en_text: str,
    app_index: Optional[InstalledAppIndex] = None,
) -> str:
    vi = (vi_text or "").strip()
    en = (en_text or "").strip()
    if not vi:
        return en
    if not en:
        return vi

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
    """Quản lý STT song ngữ, Wake Word nền và TTS tốc độ cao có Cache đĩa + phản hồi tức thì."""

    def __init__(self, app_index: Optional[InstalledAppIndex] = None, cache_dir: Optional[Path] = None) -> None:
        self.app_index = app_index
        self.cache_dir = cache_dir or (get_user_data_dir() / "tts_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)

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

        self._energy_threshold: float = 300.0
        self._calibrated: bool = False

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
            avg_rms = (sum(rms_vals) / len(rms_vals)) if rms_vals else 180.0
            threshold = max(170.0, min(850.0, avg_rms * 1.55))
            self._energy_threshold = threshold
            self._calibrated = True
            return True, int(threshold)
        except OSError:
            return False, int(self._energy_threshold)
        finally:
            self._wake_paused.clear()

    def listen_once(
        self,
        stt_mode: str = "bilingual",
        timeout: float = 7.0,
        phrase_limit: float = 25.0,
        pause_threshold: float = 1.3,
        beep: bool = True,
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
                        cal_rms = [compute_rms_16bit(source.stream.read(source.CHUNK)) for _ in range(cal_chunks)]
                        avg_bg = sum(cal_rms) / len(cal_rms)
                        self._energy_threshold = max(170.0, min(850.0, avg_bg * 1.55))
                        self._calibrated = True

                    if beep:
                        play_beep(920, 85)

                    start_time = time.time()
                    speech_started = False
                    last_speech_time = start_time
                    pre_roll_max = max(2, int(0.35 / chunk_sec))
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

                        buf = source.stream.read(source.CHUNK)
                        rms = compute_rms_16bit(buf)

                        if rms >= self._energy_threshold:
                            if not speech_started:
                                speech_started = True
                                frames.extend(pre_roll)
                            last_speech_time = now
                            frames.append(buf)
                        else:
                            if speech_started:
                                frames.append(buf)
                            else:
                                pre_roll.append(buf)
                                if len(pre_roll) > pre_roll_max:
                                    pre_roll.pop(0)

            if beep:
                play_beep(580, 75)

            if self._listen_cancel_event.is_set():
                return False, "CANCELLED"

            if not frames:
                return False, "Không thu được giọng nói nào (hoặc bạn đã dừng trước khi nói)."

            audio_data = sr.AudioData(b"".join(frames), sample_rate, sample_width)
            return self._transcribe_audio(audio_data, stt_mode=stt_mode)

        except sr.RequestError as exc:
            return False, f"Lỗi kết nối dịch vụ nhận diện giọng nói Google: {exc}"
        except OSError as exc:
            return False, f"Không tìm thấy micro hoặc chưa cài PyAudio hợp lệ trên máy: {exc}"
        finally:
            self._is_listening.clear()
            self._wake_paused.clear()

    def _transcribe_audio(self, audio_data: "sr.AudioData", stt_mode: str) -> Tuple[bool, str]:
        mode = (stt_mode or "bilingual").strip()

        def _recognize_lang(lang_code: str) -> str:
            rec = sr.Recognizer()
            try:
                return rec.recognize_google(audio_data, language=lang_code).strip()
            except Exception:
                return ""

        if mode in {"vi-VN", "en-US", "en-GB"}:
            res = _recognize_lang(mode)
            if res:
                return True, res
            return False, "Không nhận diện rõ giọng nói. Hãy thử nói chậm và rõ hơn."

        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_vi = pool.submit(_recognize_lang, "vi-VN")
            fut_en = pool.submit(_recognize_lang, "en-US")
            vi_text = fut_vi.result()
            en_text = fut_en.result()

        best = resolve_bilingual_transcript(vi_text, en_text, app_index=self.app_index)
        if best:
            return True, best
        return False, "Không nghe rõ câu lệnh. Bạn vui lòng nói lại gần micro hơn."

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

    def _capture_vad_phrase(
        self,
        max_wait_sec: float = 2.5,
        pause_sec: float = 1.0,
        max_phrase_sec: float = 12.0,
    ) -> Optional["sr.AudioData"]:
        with self._mic_lock:
            with sr.Microphone() as source:
                sample_rate = source.SAMPLE_RATE
                sample_width = source.SAMPLE_WIDTH
                chunk_sec = float(source.CHUNK) / float(sample_rate)

                if not self._calibrated:
                    cal_chunks = max(1, int(0.35 / chunk_sec))
                    cal_rms = [compute_rms_16bit(source.stream.read(source.CHUNK)) for _ in range(cal_chunks)]
                    self._energy_threshold = max(170.0, min(850.0, (sum(cal_rms) / len(cal_rms)) * 1.55))
                    self._calibrated = True

                start_t = time.time()
                started = False
                last_voice_t = start_t
                frames: List[bytes] = []
                pre_roll: List[bytes] = []
                pre_max = max(2, int(0.35 / chunk_sec))

                while not self._wake_stop_event.is_set() and not self._wake_paused.is_set():
                    now = time.time()
                    if not started and (now - start_t) >= max_wait_sec:
                        return None
                    if started and (now - last_voice_t) >= pause_sec:
                        break
                    if (now - start_t) >= max_phrase_sec:
                        break

                    buf = source.stream.read(source.CHUNK)
                    rms = compute_rms_16bit(buf)
                    if rms >= self._energy_threshold:
                        if not started:
                            started = True
                            frames.extend(pre_roll)
                        last_voice_t = now
                        frames.append(buf)
                    else:
                        if started:
                            frames.append(buf)
                        else:
                            pre_roll.append(buf)
                            if len(pre_roll) > pre_max:
                                pre_roll.pop(0)

                if not started or len(frames) < 4:
                    return None
                return sr.AudioData(b"".join(frames), sample_rate, sample_width)

    def _wake_loop(
        self,
        wake_words: List[str],
        stt_mode: str,
        on_detected: Callable[[str], None],
        on_prompt_command: Callable[[], None],
        on_error: Callable[[str], None],
    ) -> None:
        targets = [w.strip() for w in wake_words if w.strip()]
        try:
            with self._mic_lock:
                with sr.Microphone():
                    pass
        except OSError as exc:
            on_error(f"Không mở được micro cho chế độ gọi rảnh tay: {exc}")
            return

        while not self._wake_stop_event.is_set():
            if self._wake_paused.is_set() or self._is_speaking.is_set() or self._is_listening.is_set():
                time.sleep(0.15)
                continue

            try:
                audio = self._capture_vad_phrase(max_wait_sec=2.5, pause_sec=1.0, max_phrase_sec=12.0)
            except OSError as exc:
                on_error(f"Lỗi micro khi nghe rảnh tay: {exc}")
                time.sleep(2.0)
                continue

            if audio is None or self._wake_stop_event.is_set() or self._wake_paused.is_set():
                continue

            ok, heard = self._transcribe_audio(audio, stt_mode=stt_mode)
            if not ok or not heard:
                continue

            trailing_cmd = extract_wake_command(heard, targets)
            if trailing_cmd is None:
                continue

            if trailing_cmd:
                on_detected(trailing_cmd)
                continue

            play_beep(920, 85)
            on_prompt_command()
            wait_s = time.time()
            while self._is_speaking.is_set() and (time.time() - wait_s < 1.5):
                time.sleep(0.08)

            try:
                follow_audio = self._capture_vad_phrase(max_wait_sec=5.0, pause_sec=1.3, max_phrase_sec=15.0)
                if follow_audio is not None:
                    f_ok, f_text = self._transcribe_audio(follow_audio, stt_mode=stt_mode)
                    if f_ok and f_text:
                        on_detected(f_text)
            except OSError:
                continue

    # ------------------------------------------------------------------
    # TTS SIÊU TỐC: Cache đĩa + Nạp trước (pre-warm) + Phản hồi tức thì
    # ------------------------------------------------------------------
    def _cache_file_for(self, text: str, voice: str, rate: str) -> Path:
        return self.cache_dir / f"{tts_cache_key(text, voice, rate)}.mp3"

    def prewarm_phrases(self, phrases: List[str], voice: str, rate: str) -> None:
        """Tải sẵn file âm thanh của các câu ngắn hay dùng vào cache ngay khi mở app."""
        if edge_tts is None or str(voice).startswith("sapi5:"):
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
        """Phát ngay tiếng xác nhận (< 50ms) và đọc 'Đã nhận' nếu đã có sẵn trong cache."""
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
        if pyttsx3 is not None:
            try:
                sapi_engine = pyttsx3.init()
                sapi_engine.setProperty("rate", 190)
            except Exception:
                sapi_engine = None

        # Giữ 1 event loop cố định cho toàn bộ vòng đời app giúp giảm độ trễ khởi tạo Edge TTS
        tts_loop = asyncio.new_event_loop()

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
                if edge_tts is not None and not str(voice).startswith("sapi5:"):
                    cfile = self._cache_file_for(spoken, voice, rate)
                    try:
                        if not (cfile.exists() and cfile.stat().st_size > 100):
                            tts_loop.run_until_complete(
                                self._synthesize_edge_tts(spoken, str(cfile), voice=voice, rate=rate)
                            )
                            self._prune_cache_if_needed()
                        if not self._tts_stop_event.is_set() and cfile.exists() and cfile.stat().st_size > 100:
                            played = self._play_mp3_windows(str(cfile))
                    except Exception:
                        played = False

                if not played and sapi_engine is not None and not self._tts_stop_event.is_set():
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
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        await communicate.save(out_path)
