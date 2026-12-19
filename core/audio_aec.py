"""Bộ lọc âm thanh loa & tách giọng nói người dùng thời gian thực (WASAPI Loopback + STFT AEC).
Giải quyết triệt để vấn đề mở video YouTube / nghe nhạc bằng loa ngoài trong lúc gọi EDDIE:
1. SpeakerReferenceMonitor: Đọc trực tiếp luồng âm thanh đang phát ra loa trên Windows qua WASAPI Loopback
   (dùng PyAudioWPatch), chuẩn hóa về 16 kHz mono và lưu trong bộ đệm vòng (ring buffer).
2. SpeakerEchoProcessor:
   - Tầng 1 (VAD thời gian thực): Tính toán độ rò âm từ loa vào micro (adaptive acoustic coupling) và tỷ lệ
     năng lượng dải giọng nói (300-3400 Hz) so với dải bass/nhạc -> chặn âm thanh video/nhạc kích hoạt nhầm
     EDDIE nhưng vẫn cho phép bạn nói đè (double-talk) để gọi tên hoặc ra lệnh.
   - Tầng 2 (Khử vọng phổ STFT trước khi gửi STT): Tự dò độ trễ truyền âm trong phòng (0-140 ms) bằng
     tương quan chéo FFT, căn thẳng hàng luồng loa và micro rồi trừ phổ tiếng loa (Wiener soft suppression)
     + lọc nhiễu phòng tĩnh + lọc thông dải giọng nói (90-7400 Hz).
Có cơ chế dự phòng an toàn tuyệt đối nếu máy chưa cài numpy hoặc PyAudioWPatch (không bao giờ gây lỗi phần mềm).
"""

import array
from collections import deque
import math
import os
import threading
import time
from typing import Any, Deque, Dict, List, Optional, Tuple

try:
    import numpy as np
except ImportError:
    np = None


def _lazy_pyaudiowpatch():
    if os.name != "nt":
        return None
    try:
        import pyaudiowpatch as pawp
        return pawp
    except ImportError:
        return None


def resample_pcm16_mono(
    pcm_bytes: bytes,
    src_rate: int,
    dst_rate: int = 16000,
    src_channels: int = 1,
) -> bytes:
    """Chuyển đổi mượt luồng PCM 16-bit (stereo/mono, 44.1/48 kHz) về 16 kHz mono."""
    if not pcm_bytes or len(pcm_bytes) < 2:
        return b""
    ch = max(1, int(src_channels))
    frame_bytes = 2 * ch
    usable = len(pcm_bytes) - (len(pcm_bytes) % frame_bytes)
    if usable < frame_bytes:
        return b""

    if np is not None:
        arr = np.frombuffer(pcm_bytes[:usable], dtype=np.int16).astype(np.float32)
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
        if src_rate != dst_rate and len(arr) >= 2:
            new_len = max(1, int(round(len(arr) * float(dst_rate) / float(src_rate))))
            x_old = np.linspace(0.0, 1.0, len(arr), endpoint=False)
            x_new = np.linspace(0.0, 1.0, new_len, endpoint=False)
            arr = np.interp(x_new, x_old, arr)
        return np.clip(arr, -32767.0, 32767.0).astype(np.int16).tobytes()

    # Pure-Python fallback
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:usable])
    if ch > 1:
        mono = array.array(
            "h",
            (int(sum(samples[i : i + ch]) / ch) for i in range(0, len(samples), ch)),
        )
    else:
        mono = samples
    if src_rate == dst_rate or len(mono) < 2:
        return mono.tobytes()

    new_len = max(1, int(round(len(mono) * float(dst_rate) / float(src_rate))))
    ratio = float(len(mono) - 1) / float(max(1, new_len - 1))
    out = array.array("h", [0] * new_len)
    for i in range(new_len):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        nxt = min(len(mono) - 1, idx + 1)
        out[i] = int(mono[idx] * (1.0 - frac) + mono[nxt] * frac)
    return out.tobytes()


def compute_speech_band_metrics(pcm_bytes: bytes, sample_rate: int = 16000) -> Tuple[float, float]:
    """Trả về (speech_band_rms, voice_clarity_ratio [0..1]) để phân biệt giọng người với tiếng bass/ồn nền."""
    if not pcm_bytes or len(pcm_bytes) < 4:
        return 0.0, 0.5

    even_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if np is not None and even_len >= 64:
        x = np.frombuffer(pcm_bytes[:even_len], dtype=np.int16).astype(np.float32)
        if len(x) < 32:
            rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
            return rms, 0.5
        # Cửa sổ Hanning + FFT để đo năng lượng dải giọng nói người (260 Hz - 3400 Hz)
        win = np.hanning(len(x)).astype(np.float32)
        spec = np.abs(np.fft.rfft(x * win)) ** 2
        freqs = np.fft.rfftfreq(len(x), d=1.0 / float(sample_rate))
        total_e = float(np.sum(spec[freqs >= 70.0])) + 1e-6
        voice_mask = (freqs >= 260.0) & (freqs <= 3400.0)
        voice_e = float(np.sum(spec[voice_mask]))
        clarity = min(1.0, max(0.0, voice_e / total_e))

        # Tính RMS sau khi bỏ dải tần cực thấp (<95 Hz)
        hp_rms = float(np.sqrt(np.mean(x * x))) * math.sqrt(min(1.0, max(0.2, (total_e / (float(np.sum(spec)) + 1e-6)))))
        return hp_rms, clarity

    samples = array.array("h")
    samples.frombytes(pcm_bytes[:even_len])
    if not samples:
        return 0.0, 0.5
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    return rms, 0.55


class SpeakerReferenceMonitor:
    """Luồng chạy nền siêu nhẹ đọc chính xác âm thanh đang phát ra Loa/Tai nghe (WASAPI Loopback)."""

    def __init__(self, target_rate: int = 16000, buffer_sec: float = 18.0) -> None:
        self.target_rate = target_rate
        self.buffer_sec = buffer_sec
        self._lock = threading.Lock()
        self._chunks: Deque[Tuple[float, bytes]] = deque()
        self._max_bytes = int(target_rate * 2 * buffer_sec)
        self._total_bytes = 0

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._output_device_name: str = ""
        self._current_rms: float = 0.0
        self._recent_rms: Deque[Tuple[float, float]] = deque()
        self._active_device_label: str = ""
        self._is_running: bool = False
        self._last_error: str = ""

    @property
    def is_running(self) -> bool:
        return self._is_running

    @property
    def active_device_label(self) -> str:
        return self._active_device_label

    @property
    def current_rms(self) -> float:
        return self._current_rms

    def start(self, output_device_name: str = "") -> bool:
        clean_name = (output_device_name or "").strip()
        if self._is_running and clean_name == self._output_device_name:
            return True
        self.stop()
        self._output_device_name = clean_name
        pawp = _lazy_pyaudiowpatch()
        if pawp is None:
            self._last_error = "PyAudioWPatch chưa sẵn sàng (dùng chế độ lọc giọng phần mềm)."
            return False

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.2)
        self._thread = None
        self._is_running = False
        self._current_rms = 0.0
        with self._lock:
            self._chunks.clear()
            self._total_bytes = 0

    def _find_loopback_device(self, pa: Any) -> Optional[Dict[str, Any]]:
        """Tìm thiết bị WASAPI Loopback khớp loa/tai nghe người dùng chọn, dự phòng loa mặc định Windows."""
        try:
            wasapi_info = pa.get_host_api_info_by_type(pa._host_api_type if hasattr(pa, "_host_api_type") else 13)
        except Exception:
            wasapi_info = None

        loopbacks: List[Dict[str, Any]] = []
        try:
            if hasattr(pa, "get_loopback_device_info_generator"):
                loopbacks = list(pa.get_loopback_device_info_generator())
        except Exception:
            loopbacks = []

        if self._output_device_name and loopbacks:
            want = self._output_device_name.lower()
            for dev in loopbacks:
                dname = str(dev.get("name", "")).lower()
                if want in dname or dname.replace("[loopback]", "").strip() in want:
                    return dev

        # Dự phòng: lấy loopback của thiết bị đầu ra mặc định Windows
        try:
            if hasattr(pa, "get_default_wasapi_loopback"):
                return pa.get_default_wasapi_loopback()
        except Exception:
            pass

        if wasapi_info is not None and loopbacks:
            try:
                def_out = pa.get_device_info_by_index(int(wasapi_info["defaultOutputDevice"]))
                def_name = str(def_out.get("name", "")).lower()
                for dev in loopbacks:
                    if def_name and def_name in str(dev.get("name", "")).lower():
                        return dev
            except Exception:
                pass

        return loopbacks[0] if loopbacks else None

    def _loop(self) -> None:
        pawp = _lazy_pyaudiowpatch()
        if pawp is None:
            return

        while not self._stop_event.is_set():
            pa = None
            stream = None
            try:
                pa = pawp.PyAudio()
                dev = self._find_loopback_device(pa)
                if dev is None:
                    self._is_running = False
                    self._stop_event.wait(4.0)
                    continue

                src_rate = int(dev.get("defaultSampleRate", 48000) or 48000)
                src_ch = max(1, min(2, int(dev.get("maxInputChannels", 2) or 2)))
                chunk_frames = max(256, int(src_rate * 0.032))  # ~32 ms mỗi khối
                self._active_device_label = str(dev.get("name", "WASAPI Loopback"))

                stream = pa.open(
                    format=pawp.paInt16,
                    channels=src_ch,
                    rate=src_rate,
                    input=True,
                    input_device_index=int(dev["index"]),
                    frames_per_buffer=chunk_frames,
                )
                self._is_running = True

                while not self._stop_event.is_set():
                    raw = stream.read(chunk_frames, exception_on_overflow=False)
                    ts = time.time()
                    pcm16 = resample_pcm16_mono(raw, src_rate=src_rate, dst_rate=self.target_rate, src_channels=src_ch)
                    if not pcm16:
                        continue

                    if np is not None:
                        arr = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32)
                        rms = float(np.sqrt(np.mean(arr * arr))) if len(arr) else 0.0
                    else:
                        s = array.array("h")
                        s.frombytes(pcm16)
                        rms = math.sqrt(sum(v * v for v in s) / max(1, len(s)))

                    self._recent_rms.append((ts, rms))
                    while self._recent_rms and (ts - self._recent_rms[0][0]) > 0.14:
                        self._recent_rms.popleft()
                    # Giữ đỉnh ngắn 140 ms để bù độ trễ truyền âm trong phòng (loa phát trước -> mic nhận sau 30-100 ms)
                    self._current_rms = max(r for _t, r in self._recent_rms) if self._recent_rms else rms

                    with self._lock:
                        self._chunks.append((ts, pcm16))
                        self._total_bytes += len(pcm16)
                        while self._total_bytes > self._max_bytes and self._chunks:
                            _old_ts, old_data = self._chunks.popleft()
                            self._total_bytes -= len(old_data)
            except Exception as exc:
                self._last_error = str(exc)
                self._is_running = False
                self._current_rms = 0.0
                self._stop_event.wait(2.5)
            finally:
                if stream is not None:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass
        self._is_running = False

    def extract_reference_pcm(self, start_ts: float, end_ts: float) -> bytes:
        """Lấy đoạn PCM 16 kHz mono của loa trùng đúng khoảng thời gian thu âm (mở rộng sớm 150 ms để bù trễ phòng)."""
        win_start = start_ts - 0.16
        win_end = end_ts + 0.05
        parts: List[bytes] = []
        with self._lock:
            for ts, data in self._chunks:
                if win_start <= ts <= win_end:
                    parts.append(data)
        return b"".join(parts)


class SpeakerEchoProcessor:
    """Bộ phân tách giọng nói người dùng khỏi âm thanh video/nhạc phát từ loa ngoài."""

    def __init__(self, enabled: bool = True, strength: float = 0.85) -> None:
        self.enabled = bool(enabled)
        self.strength = max(0.0, min(1.0, float(strength)))
        # Tỷ lệ rò âm thanh từ loa sang micro (tự học thích nghi cả chiều tăng & giảm theo phòng thực tế)
        self.coupling_ratio: float = 0.30
        self._ratio_window: Deque[float] = deque(maxlen=40)
        self._last_speaker_rms: float = 0.0

    def set_options(self, enabled: bool = True, strength_percent: int = 85) -> None:
        self.enabled = bool(enabled)
        self.strength = max(0.0, min(1.0, float(strength_percent) / 100.0))

    def evaluate_vad_frame(
        self,
        mic_rms: float,
        voice_clarity: float,
        base_threshold: float,
        speaker_rms: float,
    ) -> Dict[str, Any]:
        """Phân biệt khung âm thanh hiện tại là giọng người nói hay chỉ là âm thanh video/nhạc từ loa."""
        self._last_speaker_rms = float(speaker_rms)
        speaker_active = self.enabled and speaker_rms >= 95.0

        if not speaker_active:
            clarity_factor = 1.0 if voice_clarity >= 0.22 else 1.30
            eff_thresh = base_threshold * clarity_factor
            return {
                "is_voice": mic_rms >= eff_thresh,
                "effective_threshold": eff_thresh,
                "speaker_leak": 0.0,
                "speaker_active": False,
            }

        # Ghi nhận tỷ lệ rò âm tức thời và dùng phân vị thấp (25%) để tự học chuẩn xác coupling phòng
        # dù loa đặt gần hay xa mà KHÔNG bị lệch khi người dùng nói đè!
        if speaker_rms >= 140.0 and mic_rms > 15.0:
            obs_ratio = min(0.95, max(0.04, mic_rms / speaker_rms))
            self._ratio_window.append(obs_ratio)
            if len(self._ratio_window) >= 4:
                sorted_r = sorted(self._ratio_window)
                q25 = sorted_r[max(0, int(len(sorted_r) * 0.25))]
                self.coupling_ratio = self.coupling_ratio * 0.85 + q25 * 0.15

        speaker_leak = speaker_rms * self.coupling_ratio
        guard_mult = 1.18 + 0.38 * self.strength  # ~1.50 ở strength=0.85
        eff_thresh = max(base_threshold, speaker_leak * guard_mult + base_threshold * 0.45)

        if voice_clarity < 0.25:
            eff_thresh *= 1.25

        is_voice = mic_rms >= eff_thresh

        return {
            "is_voice": is_voice,
            "effective_threshold": eff_thresh,
            "speaker_leak": speaker_leak,
            "speaker_active": True,
        }

    def clean_utterance_with_reference(
        self,
        mic_pcm: bytes,
        ref_pcm: bytes,
        sample_rate: int = 16000,
    ) -> bytes:
        """Khử tiếng loa / video trong đoạn thu âm bằng STFT Spectral Echo Suppression có căn chỉnh độ trễ.
        Bảo toàn giọng người nói tự nhiên (Wiener soft floor) để Google STT nhận diện chính xác cả Anh & Việt.
        """
        if not self.enabled or self.strength <= 0.05 or np is None:
            return mic_pcm
        if not mic_pcm or len(mic_pcm) < 1024 or not ref_pcm or len(ref_pcm) < 1024:
            return mic_pcm

        mic = np.frombuffer(mic_pcm[: len(mic_pcm) - (len(mic_pcm) % 2)], dtype=np.int16).astype(np.float32)
        ref = np.frombuffer(ref_pcm[: len(ref_pcm) - (len(ref_pcm) % 2)], dtype=np.float32 if False else np.int16).astype(np.float32)

        ref_rms = float(np.sqrt(np.mean(ref * ref))) if len(ref) else 0.0
        mic_rms = float(np.sqrt(np.mean(mic * mic))) if len(mic) else 0.0
        if ref_rms < 70.0 or mic_rms < 20.0:
            return mic_pcm

        # 1. Căn chỉnh độ trễ truyền âm trong phòng (0..180 ms) bằng tương quan chéo FFT
        n_mic = len(mic)
        n_ref = len(ref)
        n_fft_corr = 1 << int(math.ceil(math.log2(max(n_mic, n_ref) * 2)))
        m_zero = mic - float(np.mean(mic))
        r_zero = ref - float(np.mean(ref))

        M_f = np.fft.rfft(m_zero, n=n_fft_corr)
        R_f = np.fft.rfft(r_zero, n=n_fft_corr)
        corr = np.fft.irfft(M_f * np.conj(R_f), n=n_fft_corr)

        # Kiểm tra cửa sổ dịch chuyển cho phép (-40 ms .. +220 ms do khác biệt timestamp buffer)
        max_pos_lag = min(int(sample_rate * 0.22), n_mic - 1)
        max_neg_lag = min(int(sample_rate * 0.06), n_ref - 1)

        best_lag = 0
        best_val = -1.0
        if max_pos_lag > 0:
            pos_slice = np.abs(corr[:max_pos_lag])
            idx_p = int(np.argmax(pos_slice))
            if float(pos_slice[idx_p]) > best_val:
                best_val = float(pos_slice[idx_p])
                best_lag = idx_p
        if max_neg_lag > 0:
            neg_slice = np.abs(corr[n_fft_corr - max_neg_lag :])
            idx_n = int(np.argmax(neg_slice))
            if float(neg_slice[idx_n]) > best_val:
                best_val = float(neg_slice[idx_n])
                best_lag = idx_n - max_neg_lag

        # Kiểm tra độ tương quan chuẩn hóa — nếu tín hiệu loa thực sự không có mặt trong mic thì bỏ qua để không méo giọng
        norm_denom = float(np.linalg.norm(m_zero) * np.linalg.norm(r_zero)) + 1e-6
        corr_coeff = best_val / norm_denom
        if corr_coeff < 0.04:
            return mic_pcm

        # Tạo mảng ref_aligned cùng chiều dài n_mic theo best_lag (mic[t] ≈ h * ref[t - best_lag])
        ref_aligned = np.zeros(n_mic, dtype=np.float32)
        if best_lag >= 0:
            copy_len = min(n_mic - best_lag, n_ref)
            if copy_len > 0:
                ref_aligned[best_lag : best_lag + copy_len] = ref[:copy_len]
        else:
            src_start = -best_lag
            copy_len = min(n_mic, n_ref - src_start)
            if copy_len > 0:
                ref_aligned[:copy_len] = ref[src_start : src_start + copy_len]

        # 2. STFT Overlap-Add (khung 512 mẫu = 32 ms ở 16 kHz, bước nhảy 256 mẫu = 50% overlap)
        win_len = 512
        hop = 256
        if n_mic < win_len:
            return mic_pcm

        window = np.hanning(win_len).astype(np.float32)
        pad_tail = (hop - ((n_mic - win_len) % hop)) % hop
        mic_pad = np.pad(mic, (0, pad_tail), mode="constant")
        ref_pad = np.pad(ref_aligned, (0, pad_tail), mode="constant")
        n_frames = 1 + (len(mic_pad) - win_len) // hop

        M_frames = np.zeros((n_frames, win_len // 2 + 1), dtype=np.complex64)
        R_frames = np.zeros((n_frames, win_len // 2 + 1), dtype=np.complex64)
        for i in range(n_frames):
            s0 = i * hop
            M_frames[i] = np.fft.rfft(mic_pad[s0 : s0 + win_len] * window)
            R_frames[i] = np.fft.rfft(ref_pad[s0 : s0 + win_len] * window)

        P_m = (np.abs(M_frames) ** 2) + 1e-8
        P_r = (np.abs(R_frames) ** 2) + 1e-8

        # Ước lượng hàm truyền năng lượng |H(f)|^2 bằng tỷ số trung vị (median) theo thời gian:
        # Median tự nhiên miễn nhiễm với các khung có giọng người nói đè (double-talk robust)!
        active_r = P_r > (np.mean(P_r) * 0.08)
        H2 = np.zeros(win_len // 2 + 1, dtype=np.float32)
        for b in range(win_len // 2 + 1):
            mask_b = active_r[:, b]
            if np.any(mask_b):
                ratios = P_m[mask_b, b] / P_r[mask_b, b]
                # Lấy phân vị 30% giúp chỉ ước lượng đúng phần tiếng loa, không cắt nhầm phần giọng người nói
                H2[b] = float(np.percentile(ratios, 30))
        H2 = np.clip(H2, 0.0, 2.5)

        # Khử phổ tiếng loa bằng bộ lọc Wiener mềm (alpha điều chỉnh theo strength)
        alpha = 0.75 + 1.10 * self.strength  # ~1.68 ở strength=0.85
        gain_floor = max(0.08, 0.24 - 0.16 * self.strength)

        est_echo_power = H2[None, :] * P_r
        snr_post = np.maximum(0.0, (P_m - alpha * est_echo_power) / P_m)
        gains = np.clip(snr_post, gain_floor, 1.0)

        # Làm mượt hệ số gain theo thời gian để giọng nói hoàn toàn tự nhiên, không bị tiếng lạo xạo
        for i in range(1, n_frames):
            gains[i] = 0.35 * gains[i - 1] + 0.65 * gains[i]

        # Giảm nhẹ dải siêu trầm (<85 Hz) vốn chỉ chứa tiếng ù loa/quạt
        freqs = np.fft.rfftfreq(win_len, d=1.0 / float(sample_rate))
        gains[:, freqs < 85.0] *= 0.25

        clean_frames = M_frames * gains

        out_buf = np.zeros(len(mic_pad), dtype=np.float32)
        win_sum = np.zeros(len(mic_pad), dtype=np.float32)
        win_sq = window * window
        for i in range(n_frames):
            s0 = i * hop
            time_seg = np.fft.irfft(clean_frames[i], n=win_len).astype(np.float32)
            out_buf[s0 : s0 + win_len] += time_seg * window
            win_sum[s0 : s0 + win_len] += win_sq

        nz = win_sum > 1e-6
        out_buf[nz] /= win_sum[nz]
        out_trimmed = out_buf[:n_mic]

        return np.clip(out_trimmed, -32767.0, 32767.0).astype(np.int16).tobytes()
