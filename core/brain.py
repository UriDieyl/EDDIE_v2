"""Bộ não lai thông minh v6:
1. Tách nhiều lệnh ghép trong 1 câu ('mở youtube và facebook').
2. Quét lịch sử & playlist YouTube cục bộ cho video hay bật nhất.
3. Trợ lý Game / Ứng dụng đang mở:
   - Tra cứu Meta TFT mới nhất qua Gemini Google Search Grounding (fallback mở MetaTFT).
   - Nhìn màn hình trận đấu / phần mềm đang dùng theo yêu cầu và đưa gợi ý ngắn gọn dễ nghe qua TTS.
4. Định tuyến 3 tầng tiết kiệm API: Offline -> Ollama cục bộ -> Gemini API.
"""

import json
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from core.actions import ActionExecutor
from core.app_index import InstalledAppIndex
from core.config_manager import ConfigManager
from core.app_context_engine import AppContextEngine
from core.intent_classifier import IntentClassifier
import urllib.parse
from core.context_scanner import capture_screen_jpeg_b64, get_active_window_info
from core.plugin_loader import PluginLoader

GEMINI_FALLBACK_MODELS: List[str] = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
]

LEADING_ACTION_VERBS_RE = re.compile(
    r"^(mở|vào|khởi động|chạy|bật|đóng|tắt|thoát|xem|nghe|phát|tìm kiếm|tìm|gõ|nhập|bấm phím|"
    r"open|launch|start|close|kill|play|watch|search|type|press)\b",
    flags=re.I,
)

INHERITABLE_VERB_RE = re.compile(
    r"^(mở|vào|khởi động|chạy|bật|đóng|tắt|thoát|open|launch|close|kill)\s+",
    flags=re.I,
)

SCREEN_ADVISOR_RE = re.compile(
    r"(nhìn màn hình|xem màn hình|phân tích màn hình|tư vấn phần mềm đang chạy|tư vấn ứng dụng đang mở|"
    r"phân tích phần mềm đang chạy|hướng dẫn phần mềm đang mở|gợi ý phần mềm đang dùng|"
    r"tư vấn bàn|gợi ý bàn|gợi ý đội hình|nên chơi bài gì|nên xoay bài|nên lắp đồ|lắp đồ gì|"
    r"gợi ý game.*đang chơi|tư vấn game.*đang chơi|đang chơi game này|"
    r"advise my game|analyze screen|look at my screen|what comp should i play|help with this app)",
    flags=re.I,
)

TFT_META_RE = re.compile(
    r"(meta\s+(?:tft|teamfight tactics|đấu trường chân lý)|"
    r"(?:tft|teamfight tactics|đấu trường chân lý)\s+meta|"
    r"đội hình mạnh\s+(?:tft|teamfight tactics|đấu trường chân lý)|"
    r"tìm hiểu.*meta.*(?:tft|teamfight tactics))",
    flags=re.I,
)

AI_SYSTEM_PROMPT = """Bạn là bộ điều phối lệnh cho trợ lý Windows tên EDDIE.
Nhiệm vụ: chuyển yêu cầu tự nhiên của người dùng thành JSON thuần túy (KHÔNG giải thích ngoài JSON).

Định dạng trả về bắt buộc:
{
  "reply": "Câu phản hồi ngắn gọn bằng ngôn ngữ của người dùng",
  "actions": [
    {"name": "<tên_hàm>", "params": { ... }}
  ]
}

QUY TẮC QUAN TRỌNG:
- Nếu người dùng muốn mở phần mềm/ứng dụng (kể cả YouTube app, Notion, Discord, AutoCAD, Word, Excel, Chrome, Zalo...), dùng "open_app".
- Nếu người dùng muốn mở video/bài hát cụ thể trên YouTube, dùng "open_youtube_search" (hệ thống sẽ tự tìm video hay xem nhất trong lịch sử trước).
- Nếu câu có nhiều hành động, trả về nhiều phần tử trong mảng "actions".

Danh sách hàm hợp lệ trong "actions":
1. open_app: {"app_name": "YouTube"}
2. close_app: {"app_name": "chrome"}
3. open_web: {"query_or_url": "https://example.com hoặc từ khóa tìm Google", "browser": "default|edge|chrome|firefox|coccoc"}
4. open_youtube_search: {"query": "come my way"}
5. set_volume: {"mode": "up|down|mute", "steps": 10}
6. set_brightness: {"level": 70}
7. toggle_wifi: {"enable": true}
8. lock_screen: {}
9. ui_type: {"text": "nội dung cần gõ"}
10. ui_hotkey: {"keys": ["ctrl", "s"]}
11. ui_click: {"x": 500, "y": 300, "clicks": 1}
12. edit_text_file: {"file_path": "C:\\path\\file.txt", "find_text": "cũ", "replace_text": "mới"}
13. edit_json_config: {"file_path": "C:\\path\\config.json", "key_path": "a.b", "new_value": "giá trị"}
14. find_files: {"directory": "C:\\Users", "keyword": "bao_cao"}
15. create_folder: {"folder_path": "C:\\DuAnMoi"}
16. rename_path: {"old_path": "C:\\a.txt", "new_name": "b.txt"}
17. organize_folder: {"directory": "C:\\Users\\Ten\\Downloads"}
18. focus_app: {"app_name": "YouTube hoặc Notion"}
19. search_in_app: {"app_name": "Notion hoặc YouTube", "query": "từ khóa cần tìm"}
20. type_in_app: {"app_name": "Notepad", "text": "nội dung cần gõ"}
21. hotkey_in_app: {"app_name": "Chrome", "keys": ["ctrl", "t"]}
22. control_media: {"action": "pause|play|next|prev|fullscreen|mute_video|scroll_down|scroll_up|back", "app_name": "youtube"}
23. list_open_windows: {}
24. shutdown_pc: {"delay_sec": 5}
25. sleep_pc: {}
26. restart_pc: {"delay_sec": 5}
27. cancel_shutdown: {}

Nếu người dùng chỉ hỏi đáp thông thường, để "actions": [] và trả lời trong "reply".
"""

SCREEN_COACH_PROMPT = """Bạn là EDDIE — trợ lý phân tích trực tiếp MỌI phần mềm đang chạy trên Windows.
Người dùng vừa gửi thông tin phần mềm đang mở và ảnh chụp màn hình hiện tại cùng yêu cầu của họ.
- Hãy đối chiếu chính xác với phần mềm đang chạy trên màn hình (AutoCAD, Revit, Excel, Word, VS Code, Notion, trình duyệt, YouTube, Spotify, Teamfight Tactics hay bất kỳ ứng dụng nào khác).
- Nếu người dùng cần thao tác/hướng dẫn trong phần mềm đó: chỉ ra đúng công cụ, phím tắt, lệnh hoặc bước sửa lỗi cụ thể ngay tại vị trí trên màn hình.
- Nếu màn hình là game (vd: Teamfight Tactics): đọc tướng, trang bị, vàng, cấp độ và gợi ý đội hình/ghép đồ ngay.
- Trả lời bằng tiếng Việt ngắn gọn, rõ ràng (tối đa 4 gạch đầu dòng, ~70-100 từ) để dễ đọc và nghe ngay.
"""

TFT_META_PROMPT = """Bạn là huấn luyện viên Teamfight Tactics (Đấu Trường Chân Lý).
Hãy tóm tắt ngắn gọn Meta TFT MỚI NHẤT hiện nay bằng tiếng Việt (3–4 đội hình mạnh nhất S-tier, tướng chủ lực chính và 1–2 món trang bị cốt lõi cho mỗi bài).
Viết gọn gàng dưới 110 từ để người dùng nghe nhanh qua giọng nói.
"""

INFO_ANSWER_PROMPT = """Bạn là EDDIE — trợ lý AI thông minh hiển thị trực tiếp trên bảng câu trả lời của phần mềm Desktop.
Người dùng vừa đặt một câu hỏi hoặc yêu cầu tìm kiếm thông tin (ví dụ: công trình kiến trúc theo chủ đề, gợi ý phần mềm theo chức năng, giải thích khái niệm, so sánh...).
Quy tắc trả lời:
- Trả lời thẳng vào trọng tâm bằng tiếng Việt (hoặc theo ngôn ngữ câu hỏi của người dùng).
- Trình bày sạch đẹp bằng Markdown ngắn gọn: đoạn mở đầu 1-2 câu tóm tắt trực tiếp, tiếp theo là 3-6 gạch đầu dòng cụ thể (in đậm tên công trình / tên phần mềm / ý chính kèm lý do hoặc tính năng nổi bật).
- Không dùng bảng Markdown rườm rà; giữ độ dài súc tích khoảng 120-240 từ để đọc rõ ràng trên bảng bên phải.
"""


def split_compound_commands(text: str) -> List[str]:
    clean = text.strip()
    if not clean or '"' in clean:
        return [clean] if clean else []

    # Không tách câu hỏi phân tích màn hình / meta TFT dài
    if SCREEN_ADVISOR_RE.search(clean) or TFT_META_RE.search(clean):
        return [clean]

    if re.match(r"^(?:gõ|nhập|type|tìm kiếm|google|search)\s+", clean, flags=re.I):
        seq_parts = [p.strip() for p in re.split(r"\s+(?:rồi|sau đó|tiếp theo|then|&&)\s+", clean, flags=re.I) if p.strip()]
        return seq_parts or [clean]

    raw_parts = re.split(
        r"(?:\s*,\s*|\s+(?:rồi|sau đó|tiếp theo|đồng thời|kèm theo|cùng với|và|với|then|and|&&)\s+)",
        clean,
        flags=re.I,
    )
    parts = [p.strip(" ,.;") for p in raw_parts if p and p.strip(" ,.;")]
    if len(parts) <= 1:
        return [clean]

    first_verb_match = INHERITABLE_VERB_RE.match(parts[0])
    inherited_verb = first_verb_match.group(1) if first_verb_match else ""

    normalized: List[str] = [parts[0]]
    for part in parts[1:]:
        if LEADING_ACTION_VERBS_RE.match(part) or re.match(
            r"^(?:tăng|giảm|tắt tiếng|khóa|sắp xếp|tạo|đổi tên|kiểm tra|xem giờ|volume|brightness|lock)\b",
            part,
            flags=re.I,
        ):
            normalized.append(part)
        elif inherited_verb and len(part.split()) <= 5:
            normalized.append(f"{inherited_verb} {part}")
        else:
            normalized.append(part)

    return normalized


class AssistantBrain:
    def __init__(
        self,
        config: ConfigManager,
        executor: ActionExecutor,
        plugins: PluginLoader,
        app_index: Optional[InstalledAppIndex] = None,
    ) -> None:
        self.config = config
        self.executor = executor
        self.plugins = plugins
        self.app_index = app_index or executor.app_index
        self.context_engine = AppContextEngine(executor.window_ctrl)
        self.intent_classifier = IntentClassifier()

    def apply_voice_corrections(self, text: str) -> str:
        result = text.strip()
        corrections: Dict[str, str] = self.config.get("voice_corrections", {})
        for wrong, right in sorted(corrections.items(), key=lambda kv: len(kv[0]), reverse=True):
            if not wrong.strip():
                continue
            pattern = re.compile(re.escape(wrong.strip()), flags=re.I)
            if pattern.search(result):
                result = pattern.sub(right, result)
        return result

    def strip_wake_prefix(self, text: str) -> str:
        cleaned = text.strip()
        wake_words = sorted(
            [w.strip() for w in self.config.get("wake_words", []) if w.strip()],
            key=len,
            reverse=True,
        )
        for w in wake_words:
            pattern = rf"^(?:(?:hey|hi|ok|này|ơi)\s+)?{re.escape(w)}(?:[\s,.:;!?-]+|$)"
            m = re.match(pattern, cleaned, flags=re.I)
            if m:
                cleaned = cleaned[m.end():].strip()
                break
        return cleaned.lstrip(",.:;!?- ")

    def process_for_running_app(
        self, raw_text: str, target_hwnd: Optional[int] = None, dry_run: bool = False
    ) -> str:
        text = self.apply_voice_corrections(self.strip_wake_prefix(raw_text))
        if not text:
            return "Vui lòng nhập hoặc nói yêu cầu cần đối chiếu với phần mềm đang chạy."

        ctx = self.context_engine.get_running_context(
            preferred_hwnd=target_hwnd,
            last_app_hint=self.executor.last_active_app,
        )
        win = ctx.get("window")
        app_display = ctx.get("app_display", "phần mềm đang mở")

        matched_act = self.context_engine.match_contextual_action(text, ctx)
        if matched_act is not None and win is not None and int(win.get("hwnd", 0)):
            if matched_act["type"] == "hotkey":
                res = self.executor.window_ctrl.hotkey_inside_window(win, matched_act["keys"])
                return f"[{app_display}] Đã thực hiện {matched_act['desc']}: {res}"
            if matched_act["type"] == "search":
                res = self.executor.window_ctrl.search_inside_window(win, app_display, matched_act["query"])
                return f"[{app_display}] {res}"

        if win is not None and int(win.get("hwnd", 0)) and SCREEN_ADVISOR_RE.search(text):
            self.executor.window_ctrl.focus_window(int(win["hwnd"]))
            return self._handle_screen_advisor(text, focused_ctx=ctx)

        std_rule = self._match_offline_rules(text, dry_run=dry_run, allow_ai_fallthrough=False)
        if std_rule is not None and "Không tìm thấy" not in std_rule:
            return std_rule

        if win is not None and int(win.get("hwnd", 0)):
            self.executor.window_ctrl.focus_window(int(win["hwnd"]))
        return self._handle_screen_advisor(text, focused_ctx=ctx)

    @staticmethod
    def build_spoken_summary(reply_text: str, intent: str = "action") -> str:
        """Tạo bản đọc giọng nói gọn gàng, bỏ ký tự Markdown và rút gọn khi câu trả lời thông tin dài."""
        clean = re.sub(r"```[\s\S]*?```", "", reply_text or "")
        clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
        clean = re.sub(r"[#*_`>]", "", clean)
        clean = re.sub(r"https?://\S+", "trang web", clean)
        clean = re.sub(r"\s+", " ", clean).strip()
        if intent in {"info_query", "tft_meta", "screen_assist"} and len(clean) > 220:
            # Lấy 2 câu đầu tiên cho giọng đọc tự nhiên, phần chi tiết hiển thị đầy đủ trên bảng
            sentences = re.split(r"(?<=[.!?])\s+", clean)
            short = " ".join(sentences[:2]).strip()
            if len(short) > 220:
                short = short[:215].rsplit(" ", 1)[0] + "..."
            return f"{short} Chi tiết đã hiển thị trên bảng câu trả lời."
        return clean

    def process_detailed(self, raw_text: str, dry_run: bool = False) -> Dict[str, Any]:
        """Xử lý yêu cầu và trả về kết quả có phân loại ý định (info_query / action / screen_assist) + nguồn tham khảo."""
        text = self.apply_voice_corrections(self.strip_wake_prefix(raw_text))
        if not text:
            msg = "Tôi đang nghe, bạn muốn thực hiện lệnh gì?"
            return {"intent": "action", "reply": msg, "spoken": msg, "sources": [], "query": ""}

        cls = self.intent_classifier.classify(text)
        intent = cls.get("intent", "action")

        # 1. Lệnh tìm kiếm / mở web chỉ định trình duyệt cụ thể (vd: "tìm kiếm phần mềm autocad bằng Edge")
        if intent == "browser_search":
            reply = self.executor.open_web(cls["query"], browser=cls["browser"])
            return {"intent": "action", "reply": reply, "spoken": self.build_spoken_summary(reply, "action"), "sources": [], "query": text}

        if intent == "browser_open":
            reply = self.executor.open_web(cls["target"], browser=cls["browser"])
            return {"intent": "action", "reply": reply, "spoken": self.build_spoken_summary(reply, "action"), "sources": [], "query": text}

        # 2. Tư vấn màn hình / phần mềm đang chạy
        if intent == "screen_assist":
            reply = self._handle_screen_advisor(text)
            return {"intent": "screen_assist", "reply": reply, "spoken": self.build_spoken_summary(reply, "screen_assist"), "sources": [], "query": text}

        # 3. Tra cứu Meta TFT
        if intent == "tft_meta":
            reply, sources = self._handle_tft_meta_query_detailed(text)
            return {"intent": "info_query", "reply": reply, "spoken": self.build_spoken_summary(reply, "tft_meta"), "sources": sources, "query": text}

        # 4. Câu hỏi / yêu cầu tìm kiếm thông tin -> trả lời trực tiếp vào Bảng Câu Trả Lời!
        if intent == "info_query":
            reply, sources = self._handle_info_query(text)
            return {"intent": "info_query", "reply": reply, "spoken": self.build_spoken_summary(reply, "info_query"), "sources": sources, "query": text}

        # 5. Lệnh hành động (có thể chứa nhiều vế ghép như "mở youtube và facebook")
        commands = split_compound_commands(text)
        if len(commands) > 1:
            results: List[str] = []
            for idx, part in enumerate(commands, start=1):
                # Kiểm tra từng vế nhỏ xem có vế nào là browser_search không
                sub_cls = self.intent_classifier.classify(part)
                if sub_cls.get("intent") == "browser_search":
                    res = self.executor.open_web(sub_cls["query"], browser=sub_cls["browser"])
                elif sub_cls.get("intent") == "browser_open":
                    res = self.executor.open_web(sub_cls["target"], browser=sub_cls["browser"])
                else:
                    res = self._process_single(part, dry_run=dry_run)
                results.append(f"[{idx}] {res}")
            joined = "\n".join(results)
            return {"intent": "action", "reply": joined, "spoken": self.build_spoken_summary(joined, "action"), "sources": [], "query": text}

        reply = self._process_single(commands[0], dry_run=dry_run)
        return {"intent": "action", "reply": reply, "spoken": self.build_spoken_summary(reply, "action"), "sources": [], "query": text}

    def process(self, raw_text: str, dry_run: bool = False) -> str:
        return str(self.process_detailed(raw_text, dry_run=dry_run)["reply"])

    def _is_ollama_available(self) -> bool:
        base_url = self.config.get("ollama_url", "http://localhost:11434").rstrip("/")
        try:
            req = urllib.request.Request(f"{base_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=0.4) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _process_single(self, text: str, dry_run: bool = False) -> str:
        low = text.lower().strip()

        if low in {"nạp lại plugin", "reload plugin", "reload plugins"}:
            self.plugins.reload()
            return f"Đã nạp lại {len(self.plugins.commands)} lệnh từ thư mục plugins/."

        if low in {"cập nhật danh sách ứng dụng", "quét lại ứng dụng", "refresh apps", "reload apps"}:
            self.app_index.refresh()
            return f"Đã quét lại danh sách phần mềm trên máy ({len(self.app_index.entries)} shortcut/ứng dụng)."

        # Xem danh sách video YouTube hay bật nhất từ lịch sử cục bộ
        if re.search(r"(video.*hay xem|lịch sử.*youtube|youtube.*hay bật|top youtube)", low):
            return self.executor.list_top_youtube_history()

        # Trợ lý phân tích màn hình game / phần mềm đang sử dụng (TFT, AutoCAD, v.v.)
        if SCREEN_ADVISOR_RE.search(text):
            return self._handle_screen_advisor(text)

        # Tra cứu Meta Teamfight Tactics (TFT) mới nhất
        if TFT_META_RE.search(text):
            return self._handle_tft_meta_query(text)

        m_macro = re.match(r"^(?:chạy|kích hoạt|run)\s+macro\s+(.+)$", text, flags=re.I)
        if m_macro:
            return self.executor.run_macro(m_macro.group(1), self._process_single, dry_run=dry_run)

        plugin_res = self.plugins.try_handle(
            text, {"config": self.config, "executor": self.executor, "dry_run": dry_run}
        )
        if plugin_res is not None:
            return plugin_res

        provider = self.config.get("ai_provider", "auto_smart")
        can_use_ai = provider in {"auto_smart", "ollama_first", "gemini", "openai"}

        rule_res = self._match_offline_rules(text, dry_run=dry_run, allow_ai_fallthrough=can_use_ai)
        if rule_res is not None:
            return rule_res

        if provider == "auto_smart":
            if self._is_ollama_available():
                return self._ask_ai_and_execute(text, provider="ollama", dry_run=dry_run)
            if self.config.get("gemini_api_key", "").strip():
                return self._ask_ai_and_execute(text, provider="gemini", dry_run=dry_run)
            if self.config.get("openai_api_key", "").strip():
                return self._ask_ai_and_execute(text, provider="openai", dry_run=dry_run)
            return (
                f'Chưa nhận diện được lệnh offline cho: "{text}".\n'
                "Mẹo: Câu lệnh này cần bộ não AI. Hãy bật Ollama (miễn phí offline) hoặc nhập Gemini API Key trong Cài đặt."
            )

        if provider == "ollama_first":
            return self._ask_ai_and_execute(text, provider="ollama", dry_run=dry_run)

        if provider in {"gemini", "openai"}:
            return self._ask_ai_and_execute(text, provider=provider, dry_run=dry_run)

        return (
            f'Chưa nhận diện được lệnh offline cho: "{text}".\n'
            "Đang ở chế độ 'offline_only'. Bạn có thể chuyển sang 'auto_smart' trong Cài đặt để xử lý câu tự nhiên."
        )

    # ------------------------------------------------------------------
    # Trợ lý nhìn màn hình & Tra cứu Meta TFT trực tiếp
    # ------------------------------------------------------------------
    def _handle_screen_advisor(self, user_question: str, focused_ctx: Optional[Dict[str, Any]] = None) -> str:
        win_info = get_active_window_info()
        ctx = focused_ctx or self.context_engine.get_running_context(last_app_hint=self.executor.last_active_app)
        win = ctx.get("window") or {}
        app_display = ctx.get("app_display") or win_info.get("window_title") or "Không rõ"
        open_titles = ", ".join(str(w.get("title", "")) for w in ctx.get("open_windows", [])[:8])

        img_b64 = None
        if self.config.get("allow_screen_analysis", True):
            img_b64 = capture_screen_jpeg_b64(max_width=1280, quality=75)

        ctx_line = (
            f"Phần mềm mục tiêu đang chạy: {app_display} "
            f"(cửa sổ: '{win.get('title') or win_info.get('window_title') or 'Không rõ'}', "
            f"tiến trình: {win.get('process') or win_info.get('process_name') or 'Không rõ'}).\n"
            f"Các cửa sổ đang mở khác: [{open_titles}].\n"
            f"Yêu cầu người dùng: {user_question}"
        )

        # Ưu tiên Gemini Multimodal (nhận diện tướng & đồ TFT rất tốt, hỗ trợ cả Google Search meta)
        if self.config.get("gemini_api_key", "").strip():
            try:
                return self._call_gemini_vision_or_search(
                    prompt=ctx_line,
                    system_text=SCREEN_COACH_PROMPT,
                    image_b64=img_b64,
                    use_google_search=True,
                )
            except Exception as exc:
                return f"Lỗi khi phân tích màn hình bằng Gemini: {exc}"

        # Thử Ollama Vision (nếu người dùng chạy model hỗ trợ ảnh như qwen2.5vl / llava)
        if self._is_ollama_available():
            try:
                return self._call_ollama_vision(ctx_line, img_b64)
            except Exception as exc:
                return (
                    f"Không phân tích được ảnh qua Ollama ({exc}). "
                    "Mẹo: Hãy nhập Gemini API Key miễn phí trong Cài đặt để EDDIE nhìn màn hình TFT chuẩn xác nhất."
                )

        return (
            "Để EDDIE nhìn màn hình và gợi ý bàn đấu TFT / phần mềm đang dùng, "
            "hãy dán Gemini API Key (miễn phí tại aistudio.google.com) vào phần Cài đặt."
        )

    def _handle_tft_meta_query_detailed(self, user_question: str) -> tuple[str, List[Dict[str, str]]]:
        if self.config.get("gemini_api_key", "").strip():
            try:
                return self._call_gemini_grounded_detailed(
                    prompt=f"Câu hỏi người dùng: {user_question}. Tìm meta Teamfight Tactics (TFT) mới nhất hiện nay.",
                    system_text=TFT_META_PROMPT,
                    image_b64=None,
                    use_google_search=True,
                )
            except Exception:
                pass

        self.executor.open_web("https://www.metatft.com/comps")
        return (
            "Chưa có Gemini API Key để tóm tắt meta trực tiếp, "
            "tôi đã mở sẵn bảng xếp hạng MetaTFT mới nhất trên trình duyệt cho bạn.",
            [{"title": "MetaTFT Comps", "url": "https://www.metatft.com/comps"}],
        )

    def _handle_tft_meta_query(self, user_question: str) -> str:
        ans, _ = self._handle_tft_meta_query_detailed(user_question)
        return ans

    def _handle_info_query(self, user_question: str) -> tuple[str, List[Dict[str, str]]]:
        """Tìm kiếm & trả lời trực tiếp câu hỏi thông tin vào Bảng Câu Trả Lời."""
        provider = self.config.get("ai_provider", "auto_smart")
        has_gemini = bool(self.config.get("gemini_api_key", "").strip())
        has_openai = bool(self.config.get("openai_api_key", "").strip())
        has_ollama = self._is_ollama_available()

        # Ưu tiên Gemini kèm Google Search Grounding (có thông tin thực tế cập nhật + nguồn tham khảo)
        if has_gemini and provider in {"auto_smart", "gemini"}:
            try:
                return self._call_gemini_grounded_detailed(
                    prompt=user_question,
                    system_text=INFO_ANSWER_PROMPT,
                    image_b64=None,
                    use_google_search=True,
                )
            except Exception as exc:
                if has_ollama:
                    try:
                        return self._call_ollama_chat_text(user_question, INFO_ANSWER_PROMPT), []
                    except Exception:
                        pass
                fallback_txt, fallback_src = self._fallback_web_knowledge_lookup(user_question)
                if fallback_txt:
                    return fallback_txt, fallback_src
                return f"Không gọi được Gemini ({exc}). Bạn thử lại sau vài giây hoặc bật Ollama.", []

        # Nếu người dùng chọn ưu tiên Ollama hoặc không có Gemini Key
        if has_ollama and provider in {"auto_smart", "ollama_first", "offline_only"}:
            try:
                return self._call_ollama_chat_text(user_question, INFO_ANSWER_PROMPT), []
            except Exception:
                pass

        if has_openai and provider in {"auto_smart", "openai"}:
            try:
                return self._call_openai_chat_text(user_question, INFO_ANSWER_PROMPT), []
            except Exception:
                pass

        if has_gemini:
            try:
                return self._call_gemini_grounded_detailed(
                    prompt=user_question,
                    system_text=INFO_ANSWER_PROMPT,
                    image_b64=None,
                    use_google_search=True,
                )
            except Exception:
                pass

        # Dự phòng miễn phí không cần API key: tra nhanh Wikipedia / DuckDuckGo để hiển thị ngay trên bảng
        fallback_txt, fallback_src = self._fallback_web_knowledge_lookup(user_question)
        if fallback_txt:
            return (
                f"{fallback_txt}\n\n*Mẹo: Nhập Gemini API Key (miễn phí tại aistudio.google.com) hoặc bật Ollama trong Cài đặt để EDDIE phân tích sâu hơn.*",
                fallback_src,
            )

        return (
            f'EDDIE nhận diện đây là câu hỏi tìm hiểu thông tin: **"{user_question}"**.\n\n'
            "Để EDDIE tự tìm kiếm và trả lời chi tiết ngay trên bảng này, hãy nhập **Gemini API Key** (miễn phí tại `aistudio.google.com`) "
            "hoặc mở **Ollama** trong mục **Cài đặt**.",
            [],
        )

    @staticmethod
    def _fallback_web_knowledge_lookup(query: str) -> tuple[str, List[Dict[str, str]]]:
        """Tra cứu tóm tắt nhanh từ Wikipedia (VI/EN) hoặc DuckDuckGo khi máy chưa cài AI Key / Ollama."""
        clean_q = re.sub(
            r"^(?:tìm kiếm|tìm|tra cứu|tìm hiểu|cho tôi biết|giải thích|giới thiệu)\s+(?:thông tin\s+)?(?:về\s+)?",
            "",
            query.strip(),
            flags=re.I,
        ).strip(" ?.")
        if not clean_q:
            return "", []

        headers = {"User-Agent": "EDDIEAssistant/26.12 (Windows Desktop)"}

        # 1. Thử Wikipedia Tiếng Việt -> Tiếng Anh (OpenSearch + Extract)
        for wiki_lang in ("vi", "en"):
            try:
                q_enc = urllib.parse.quote(clean_q)
                search_url = (
                    f"https://{wiki_lang}.wikipedia.org/w/api.php?"
                    f"action=query&list=search&srsearch={q_enc}&srlimit=3&utf8=1&format=json"
                )
                req = urllib.request.Request(search_url, headers=headers)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    sdata = json.loads(resp.read().decode("utf-8"))
                hits = sdata.get("query", {}).get("search", [])
                if not hits:
                    continue
                top_title = hits[0]["title"]
                summary_url = (
                    f"https://{wiki_lang}.wikipedia.org/api/rest_v1/page/summary/"
                    f"{urllib.parse.quote(top_title.replace(' ', '_'))}"
                )
                req2 = urllib.request.Request(summary_url, headers=headers)
                with urllib.request.urlopen(req2, timeout=5) as resp2:
                    page = json.loads(resp2.read().decode("utf-8"))
                extract = str(page.get("extract", "")).strip()
                page_url = str(page.get("content_urls", {}).get("desktop", {}).get("page", ""))
                if extract:
                    lines = [f"**{top_title}**", "", extract]
                    sources = [{"title": f"Wikipedia: {top_title}", "url": page_url}] if page_url else []
                    if len(hits) > 1:
                        lines.append("")
                        lines.append("**Chủ đề liên quan:**")
                        for h in hits[1:3]:
                            t = h["title"]
                            lines.append(f"- **{t}**")
                    return "\n".join(lines), sources
            except Exception:
                continue

        # 2. Thử DuckDuckGo Instant Answer API
        try:
            ddg_url = f"https://api.duckduckgo.com/?q={urllib.parse.quote_plus(clean_q)}&format=json&no_html=1&skip_disambig=1"
            req = urllib.request.Request(ddg_url, headers=headers)
            with urllib.request.urlopen(req, timeout=5) as resp:
                d = json.loads(resp.read().decode("utf-8"))
            abstract = str(d.get("AbstractText", "")).strip()
            heading = str(d.get("Heading", "")).strip() or clean_q
            abs_url = str(d.get("AbstractURL", "")).strip()
            if abstract:
                sources = [{"title": heading, "url": abs_url}] if abs_url else []
                return f"**{heading}**\n\n{abstract}", sources
        except Exception:
            pass

        return "", []

    def _call_ollama_chat_text(self, prompt: str, system_text: str) -> str:
        base_url = self.config.get("ollama_url", "http://localhost:11434").rstrip("/")
        model = self.config.get("ollama_model", "qwen2.5:7b").strip()
        data = self._post_json(
            f"{base_url}/api/chat",
            {
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_text},
                    {"role": "user", "content": prompt},
                ],
            },
            headers={},
            timeout=60,
        )
        return str(data["message"]["content"]).strip()

    def _call_openai_chat_text(self, prompt: str, system_text: str) -> str:
        api_key = self.config.get("openai_api_key", "").strip()
        model = self.config.get("openai_model", "gpt-4o-mini").strip()
        data = self._post_json(
            "https://api.openai.com/v1/chat/completions",
            {
                "model": model,
                "temperature": 0.35,
                "messages": [
                    {"role": "system", "content": system_text},
                    {"role": "user", "content": prompt},
                ],
            },
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=40,
        )
        return str(data["choices"][0]["message"]["content"]).strip()

    def _match_offline_rules(self, text: str, dry_run: bool, allow_ai_fallthrough: bool) -> Optional[str]:
        # Chuẩn hóa nhẹ tiền tố lịch sự tiếng Anh/Việt ("please open youtube", "can you pause video" -> "open youtube")
        stripped_text = re.sub(
            r"^(?:please|can you please|could you please|can you|could you|would you|hey eddie|ok eddie|hãy|giúp tôi|làm ơn)\s+",
            "",
            text.strip(),
            flags=re.I,
        ).strip()
        if stripped_text:
            text = stripped_text
        low = text.lower().strip()

        # --- ĐỐI CHIẾU CÂU LỆNH NGẮN VỚI PHẦN MỀM ĐANG CHẠY (MỌI ỨNG DỤNG) ---
        running_ctx = self.context_engine.get_running_context(last_app_hint=self.executor.last_active_app)
        ctx_action = self.context_engine.match_contextual_action(text, running_ctx)
        if ctx_action is not None and running_ctx.get("window") and int(running_ctx["window"].get("hwnd", 0)):
            target_w = running_ctx["window"]
            disp = running_ctx.get("app_display", "phần mềm đang chạy")
            if ctx_action["type"] == "hotkey":
                return f"[{disp}] " + self.executor.window_ctrl.hotkey_inside_window(target_w, ctx_action["keys"])
            if ctx_action["type"] == "search":
                return f"[{disp}] " + self.executor.window_ctrl.search_inside_window(target_w, disp, ctx_action["query"])

        # --- NHÓM TƯƠNG TÁC TRỰC TIẾP VỚI PHẦN MỀM ĐANG MỞ ---
        if re.search(r"(đang mở những|cửa sổ đang mở|phần mềm đang mở|list open windows)", low):
            return self.executor.list_open_windows()

        # Chuyển sang cửa sổ đang mở: "chuyển sang Notion", "quay lại cửa sổ YouTube"
        m_focus = re.match(
            r"^(?:chuyển sang|chuyển qua|hiển thị|quay lại cửa sổ|switch to|focus)\s+(?:cửa sổ\s+|phần mềm\s+|ứng dụng\s+)?(.+)$",
            text,
            flags=re.I,
        )
        if m_focus:
            return self.executor.focus_app(m_focus.group(1))

        # Mở cửa sổ mới rõ ràng: "mở cửa sổ mới chrome"
        m_open_new = re.match(r"^(?:mở cửa sổ mới|open new window)\s+(.+)$", text, flags=re.I)
        if m_open_new:
            return self.executor.open_app(m_open_new.group(1), force_new=True)

        # Điều khiển phát/dừng, chuyển bài, phóng to, cuộn trang trên cửa sổ đang mở
        if low in {"dừng video", "tạm dừng", "dừng nhạc", "phát tiếp", "tiếp tục phát", "pause", "pause video", "pause the video", "pause music", "resume", "resume video", "play video", "unpause"}:
            return self.executor.control_media("toggle")
        if low in {"video tiếp theo", "bài tiếp theo", "chuyển bài", "next video", "next song", "skip video", "skip song", "next"}:
            return self.executor.control_media("next")
        if low in {"video trước", "bài trước", "previous video", "previous song", "go back", "back", "quay lại trang trước"}:
            return self.executor.control_media("prev")
        if low in {"toàn màn hình", "phóng to video", "thoát toàn màn hình", "fullscreen", "full screen", "toggle fullscreen", "exit fullscreen"}:
            return self.executor.control_media("fullscreen")
        if low in {"tắt tiếng video", "bật tiếng video", "mute video", "mute the video", "unmute video"}:
            return self.executor.control_media("mute_video")
        if low in {"cuộn xuống", "lướt xuống", "scroll down"}:
            return self.executor.control_media("scroll_down")
        if low in {"cuộn lên", "lướt lên", "scroll up"}:
            return self.executor.control_media("scroll_up")

        # Tìm kiếm bên trong 1 phần mềm đang mở: "trong Notion tìm kế hoạch" hoặc "tìm kế hoạch trong Notion"
        m_search_in_1 = re.match(
            r"^(?:trong|ở|trên|in)\s+(.+?)\s+(?:tìm kiếm|tìm|search)\s+(.+)$",
            text,
            flags=re.I,
        )
        if m_search_in_1 and "file" not in m_search_in_1.group(2).lower():
            return self.executor.search_in_app(m_search_in_1.group(1), m_search_in_1.group(2))

        m_search_in_2 = re.match(
            r"^(?:tìm kiếm|tìm|search)\s+(?!file\b)(.+?)\s+(?:trong|ở|trên|in)\s+(?!youtube\b|du túp\b|google\b)(.+)$",
            text,
            flags=re.I,
        )
        if m_search_in_2:
            return self.executor.search_in_app(m_search_in_2.group(2), m_search_in_2.group(1))

        # Gõ văn bản trực tiếp vào phần mềm đang mở: "gõ xin chào vào Notepad" / "trong Notepad gõ xin chào"
        m_type_in_1 = re.match(r"^(?:gõ|nhập|type)\s+(.+?)\s+(?:vào|trong|in|into)\s+(.+)$", text, flags=re.I)
        if m_type_in_1:
            return self.executor.type_in_app(m_type_in_1.group(2), m_type_in_1.group(1))

        m_type_in_2 = re.match(r"^(?:trong|ở|in)\s+(.+?)\s+(?:gõ|nhập|type)\s+(.+)$", text, flags=re.I)
        if m_type_in_2:
            return self.executor.type_in_app(m_type_in_2.group(1), m_type_in_2.group(2))

        # Bấm phím tắt trực tiếp trong phần mềm đang mở: "trong Chrome bấm ctrl t"
        m_hk_in = re.match(r"^(?:trong|ở|in)\s+(.+?)\s+(?:bấm phím|bấm|phím tắt|press|hotkey)\s+(.+)$", text, flags=re.I)
        if m_hk_in:
            keys = re.split(r"[+\s,]+", m_hk_in.group(2).strip())
            return self.executor.hotkey_in_app(m_hk_in.group(1), keys)

        # --- NHÓM LỆNH YOUTUBE TỰ NHIÊN (kể cả câu nối tiếp không nhắc lại chữ 'youtube': "mở video come my way") ---
        m_yt_on = re.match(
            r"^(?:mở|vào|xem|nghe|phát|tìm kiếm|tìm|bật|bật lại|mở lại|open|play|watch|search)\s+"
            r"(?:(?:một|1|the|a)\s+)?(?:video|clip|song|music|track|bài hát|bài|nhạc)?\s*(.*?)\s*"
            r"(?:ở trên|trên|ở|trong|tại|on|in)\s+(?:youtube|du túp)$",
            text,
            flags=re.I,
        )
        if m_yt_on:
            return self.executor.open_youtube_search(m_yt_on.group(1).strip())

        m_yt_after = re.match(
            r"^(?:mở|vào|bật|open)\s+(?:youtube|du túp)\s+(?:(?:tìm kiếm|tìm|nghe|xem|phát|video|bài|search|play)\s+)?(.+)$",
            text,
            flags=re.I,
        )
        if m_yt_after:
            return self.executor.open_youtube_search(m_yt_after.group(1))

        # Câu nối tiếp khi đang mở (hoặc muốn mở) YouTube mà không cần lặp lại chữ "trên youtube":
        # vd: "mở video come my way", "phát bài come my way", "xem clip ..."
        m_yt_direct_video = re.match(
            r"^(?:mở|xem|nghe|phát|bật|mở lại|bật lại|open|play|watch)\s+"
            r"(?:(?:một|1|the|a)\s+)?(?:video|clip|song|music|track|bài hát|bài nhạc|bài|nhạc)\s+(.+)$",
            text,
            flags=re.I,
        )
        if m_yt_direct_video:
            return self.executor.open_youtube_search(m_yt_direct_video.group(1).strip())

        # --- NHÓM SỬA FILE / CONFIG / QUẢN LÝ FILE ---
        m_edit = re.match(
            r'^(?:sửa|chỉnh)\s+file\s+(.+?)\s+(?:thay|đổi)\s+"([^"]+)"\s+(?:thành|bằng)\s+"([^"]*)"$',
            text,
            flags=re.I,
        ) or re.match(
            r'^edit\s+file\s+(.+?)\s+replace\s+"([^"]+)"\s+with\s+"([^"]*)"$',
            text,
            flags=re.I,
        )
        if m_edit:
            return self.executor.edit_text_file(
                m_edit.group(1).strip('"'), m_edit.group(2), m_edit.group(3), dry_run=dry_run
            )

        m_json = re.match(
            r"^(?:sửa|chỉnh)\s+(?:json|config)\s+(.+?)\s+(?:khóa|key)\s+(\S+)\s+(?:thành|=)\s+(.+)$",
            text,
            flags=re.I,
        )
        if m_json:
            return self.executor.edit_json_config(
                m_json.group(1).strip('"'), m_json.group(2), m_json.group(3).strip('"'), dry_run=dry_run
            )

        m_org = re.match(r"^(?:sắp xếp|dọn dẹp|organize)\s+(?:thư mục|folder)\s+(.+)$", text, flags=re.I)
        if m_org:
            return self.executor.organize_folder(m_org.group(1).strip('"'), dry_run=dry_run)

        m_mkdir = re.match(r"^(?:tạo|create)\s+(?:thư mục|folder)\s+(.+)$", text, flags=re.I)
        if m_mkdir:
            return self.executor.create_folder(m_mkdir.group(1).strip('"'), dry_run=dry_run)

        m_find = re.match(r"^(?:tìm|find)\s+file\s+(.+?)\s+(?:trong|in)\s+(.+)$", text, flags=re.I)
        if m_find:
            return self.executor.find_files(m_find.group(2).strip('"'), m_find.group(1).strip('"'))

        m_ren = re.match(r"^(?:đổi tên|rename)\s+(.+?)\s+(?:thành|to)\s+(.+)$", text, flags=re.I)
        if m_ren:
            return self.executor.rename_path(m_ren.group(1).strip('"'), m_ren.group(2).strip('"'), dry_run=dry_run)

        # --- NHÓM MỞ WEB / TÌM GOOGLE ---
        m_web = re.match(
            r"^(?:mở web|mở trang|truy cập|tìm trên google|google|open web)\s+(.+)$",
            text,
            flags=re.I,
        )
        if m_web:
            return self.executor.open_web(m_web.group(1))

        # --- NHÓM MỞ PHẦN MỀM / SHORTCUT (ƯU TIÊN SHORTCUT TRÊN MÁY) ---
        m_open = re.match(
            r"^(?:mở|vào|khởi động|chạy|bật ứng dụng|mở ứng dụng|mở phần mềm|open|launch|start)\s+(.+)$",
            text,
            flags=re.I,
        )
        if m_open:
            raw_target = m_open.group(1).strip()
            known_res = self.executor.try_open_known_target(raw_target)
            if known_res is not None:
                return known_res
            normalized = self.app_index.normalize_spoken_app_name(raw_target)
            if normalized.lower() != raw_target.lower():
                retry_res = self.executor.try_open_known_target(normalized)
                if retry_res is not None:
                    return retry_res
            if allow_ai_fallthrough:
                return None
            return self.executor.open_app(raw_target)

        # --- NHÓM NGUỒN MÁY TÍNH (TẮT MÁY, SLEEP, KHỞI ĐỘNG LẠI, HỦY TẮT MÁY) ---
        if re.match(r"^(?:hủy tắt máy|dừng tắt máy|không tắt máy nữa|hủy khởi động lại|cancel shutdown|cancel shut down|abort shutdown|stop shutdown)$", low):
            return self.executor.cancel_shutdown(dry_run=dry_run)

        if re.match(
            r"^(?:ngủ máy|sleep máy|sleep máy tính|cho máy ngủ|đưa máy vào chế độ ngủ|đưa máy về chế độ ngủ|bật chế độ ngủ|chế độ ngủ|sleep|sleep pc|sleep computer|put computer to sleep|put pc to sleep|put my pc to sleep|go to sleep)$",
            low,
        ):
            return self.executor.sleep_pc(dry_run=dry_run)

        m_shut_delay = re.match(
            r"^(?:tắt máy|tắt máy tính|shutdown|shut down|shutdown pc|shut down pc|shut down computer|shut down the computer|shutdown computer|turn off computer|turn off my computer|turn off pc)(?:\s+(?:ngay lập tức|ngay|now)|(?:\s+(?:sau|in)\s+(\d+)\s*(giây|phút|s|sec|second|min|minute)?s?))?$",
            low,
        )
        if m_shut_delay:
            if any(w in low for w in ("ngay", "now")):
                delay = 0
            elif m_shut_delay.group(1):
                num = int(m_shut_delay.group(1))
                unit = (m_shut_delay.group(2) or "giây").lower()
                delay = num * 60 if unit in {"phút", "min", "minute"} else num
            else:
                delay = 5
            return self.executor.shutdown_pc(delay_sec=delay, dry_run=dry_run)

        m_restart = re.match(
            r"^(?:khởi động lại máy|khởi động lại máy tính|restart máy|restart pc|restart computer|restart the computer|reboot|reboot pc|reboot computer|restart)(?:\s+(?:ngay|now))?$",
            low,
        )
        if m_restart:
            delay = 0 if any(w in low for w in ("ngay", "now")) else 5
            return self.executor.restart_pc(delay_sec=delay, dry_run=dry_run)

        # --- NHÓM ĐÓNG ỨNG DỤNG ---
        m_close = re.match(r"^(?:đóng|tắt ứng dụng|tắt phần mềm|thoát|close|exit|quit|kill)\s+(.+)$", text, flags=re.I)
        if m_close:
            return self.executor.close_app(m_close.group(1), dry_run=dry_run)

        # --- NHÓM ĐIỀU KHIỂN HỆ THỐNG ---
        m_vol_up = re.match(r"^(?:tăng âm lượng|to lên|volume up|turn up volume|turn up the volume|increase volume|louder)(?:\s+(?:by\s+)?(\d+))?$", low)
        if m_vol_up:
            return self.executor.set_volume("up", int(m_vol_up.group(1) or 10))

        m_vol_down = re.match(r"^(?:giảm âm lượng|nhỏ lại|volume down)(?:\s+(\d+))?$", low)
        if m_vol_down:
            return self.executor.set_volume("down", int(m_vol_down.group(1) or 10))

        if low in {"tắt tiếng", "tắt âm lượng", "mute", "im lặng"}:
            return self.executor.set_volume("mute")

        m_bright = re.match(r"^(?:đặt độ sáng|độ sáng|set brightness to|set brightness|brightness)\s+(\d+)%?$", low)
        if m_bright:
            return self.executor.set_brightness(int(m_bright.group(1)))

        if low in {"bật wifi", "bật wi-fi", "wifi on", "enable wifi"}:
            return self.executor.toggle_wifi(True, dry_run=dry_run)
        if low in {"tắt wifi", "tắt wi-fi", "wifi off", "disable wifi"}:
            return self.executor.toggle_wifi(False, dry_run=dry_run)

        if low in {"khóa máy", "khóa màn hình", "lock", "lock screen"}:
            return self.executor.lock_screen(dry_run=dry_run)

        # --- UI AUTOMATION ---
        m_type = re.match(r"^(?:gõ|nhập|type)\s+(.+)$", text, flags=re.I)
        if m_type:
            return self.executor.ui_type(m_type.group(1))

        m_hk = re.match(r"^(?:bấm phím|phím tắt|hotkey|press)\s+(.+)$", text, flags=re.I)
        if m_hk:
            keys = re.split(r"[+\s,]+", m_hk.group(1).strip())
            return self.executor.ui_hotkey(keys)

        m_click = re.match(r"^click\s+(\d+)\s*[, ]\s*(\d+)$", low)
        if m_click:
            return self.executor.ui_click(int(m_click.group(1)), int(m_click.group(2)))

        return None

    # ------------------------------------------------------------------
    # Bộ não AI (Ollama / Gemini JSON + Multimodal Vision + Google Search Grounding)
    # ------------------------------------------------------------------
    def _ask_ai_and_execute(self, user_text: str, provider: str, dry_run: bool) -> str:
        try:
            if provider == "gemini":
                raw_json = self._call_gemini_with_fallback(user_text)
            elif provider == "openai":
                raw_json = self._call_openai(user_text)
            elif provider == "ollama":
                raw_json = self._call_ollama(user_text)
            else:
                return f"Lỗi: Chế độ AI '{provider}' không được hỗ trợ."
        except Exception as exc:
            return f"Lỗi kết nối AI ({provider}): {exc}"

        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_json.strip(), flags=re.I)
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError:
            return raw_json.strip()

        reply = str(payload.get("reply", "")).strip()
        actions = payload.get("actions", [])
        if not isinstance(actions, list) or not actions:
            return reply or "AI không trả về hành động nào."

        logs = [reply] if reply else []
        for act in actions:
            if not isinstance(act, dict):
                continue
            name = str(act.get("name", ""))
            params = act.get("params", {}) or {}
            res = self._dispatch_action(name, params, dry_run=dry_run)
            logs.append(f"-> [{name}] {res}")
        return "\n".join(logs)

    def _dispatch_action(self, name: str, params: Dict[str, Any], dry_run: bool) -> str:
        mapping = {
            "open_app": lambda p: self.executor.open_app(p.get("app_name", "")),
            "close_app": lambda p: self.executor.close_app(p.get("app_name", ""), dry_run=dry_run),
            "open_web": lambda p: self.executor.open_web(p.get("query_or_url", ""), browser=str(p.get("browser", "default"))),
            "open_youtube_search": lambda p: self.executor.open_youtube_search(p.get("query", "")),
            "set_volume": lambda p: self.executor.set_volume(p.get("mode", "up"), int(p.get("steps", 10))),
            "set_brightness": lambda p: self.executor.set_brightness(int(p.get("level", 70))),
            "toggle_wifi": lambda p: self.executor.toggle_wifi(bool(p.get("enable", True)), dry_run=dry_run),
            "lock_screen": lambda p: self.executor.lock_screen(dry_run=dry_run),
            "ui_type": lambda p: self.executor.ui_type(str(p.get("text", ""))),
            "ui_hotkey": lambda p: self.executor.ui_hotkey(list(p.get("keys", []))),
            "ui_click": lambda p: self.executor.ui_click(
                int(p.get("x", 0)), int(p.get("y", 0)), int(p.get("clicks", 1))
            ),
            "edit_text_file": lambda p: self.executor.edit_text_file(
                str(p.get("file_path", "")),
                str(p.get("find_text", "")),
                str(p.get("replace_text", "")),
                dry_run=dry_run,
            ),
            "edit_json_config": lambda p: self.executor.edit_json_config(
                str(p.get("file_path", "")),
                str(p.get("key_path", "")),
                p.get("new_value", ""),
                dry_run=dry_run,
            ),
            "find_files": lambda p: self.executor.find_files(
                str(p.get("directory", ".")), str(p.get("keyword", ""))
            ),
            "create_folder": lambda p: self.executor.create_folder(
                str(p.get("folder_path", "")), dry_run=dry_run
            ),
            "rename_path": lambda p: self.executor.rename_path(
                str(p.get("old_path", "")), str(p.get("new_name", "")), dry_run=dry_run
            ),
            "organize_folder": lambda p: self.executor.organize_folder(
                str(p.get("directory", "")), dry_run=dry_run
            ),
            "focus_app": lambda p: self.executor.focus_app(str(p.get("app_name", ""))),
            "search_in_app": lambda p: self.executor.search_in_app(
                str(p.get("app_name", "")), str(p.get("query", ""))
            ),
            "type_in_app": lambda p: self.executor.type_in_app(
                str(p.get("app_name", "")), str(p.get("text", ""))
            ),
            "hotkey_in_app": lambda p: self.executor.hotkey_in_app(
                str(p.get("app_name", "")), list(p.get("keys", []))
            ),
            "control_media": lambda p: self.executor.control_media(
                str(p.get("action", "toggle")), str(p.get("app_name", ""))
            ),
            "list_open_windows": lambda _p: self.executor.list_open_windows(),
            "shutdown_pc": lambda p: self.executor.shutdown_pc(int(p.get("delay_sec", 5)), dry_run=dry_run),
            "sleep_pc": lambda _p: self.executor.sleep_pc(dry_run=dry_run),
            "restart_pc": lambda p: self.executor.restart_pc(int(p.get("delay_sec", 5)), dry_run=dry_run),
            "cancel_shutdown": lambda _p: self.executor.cancel_shutdown(dry_run=dry_run),
        }
        fn = mapping.get(name)
        if not fn:
            return f"Hành động '{name}' không nằm trong danh sách cho phép."
        try:
            return fn(params)
        except Exception as exc:
            return f"Lỗi thực thi '{name}': {exc}"

    @staticmethod
    def _post_json(url: str, body: Dict[str, Any], headers: Dict[str, str], timeout: int = 35) -> Dict[str, Any]:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _call_gemini_single_model(self, prompt: str, api_key: str, model: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        data = self._post_json(
            url,
            {
                "system_instruction": {"parts": [{"text": AI_SYSTEM_PROMPT}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
            },
            headers={},
        )
        return data["candidates"][0]["content"]["parts"][0]["text"]

    def _call_gemini_with_fallback(self, prompt: str) -> str:
        api_key = self.config.get("gemini_api_key", "").strip()
        if not api_key:
            raise RuntimeError("Chưa nhập Gemini API Key trong phần Cài đặt (lấy miễn phí tại aistudio.google.com).")

        primary = self.config.get("gemini_model", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        candidates = [primary] + [m for m in GEMINI_FALLBACK_MODELS if m != primary]

        last_code = 0
        last_detail = ""
        for model in candidates:
            try:
                return self._call_gemini_single_model(prompt, api_key, model)
            except urllib.error.HTTPError as exc:
                last_code = exc.code
                last_detail = exc.read().decode("utf-8", errors="ignore")[:220]
                if exc.code in {400, 401} or "API_KEY_INVALID" in last_detail:
                    raise RuntimeError(
                        "Gemini API Key không hợp lệ hoặc đã bị thu hồi. Hãy kiểm tra lại key tại aistudio.google.com."
                    ) from exc
                if exc.code in {429, 404, 503}:
                    continue
                raise RuntimeError(f"HTTP {exc.code}: {last_detail}") from exc
            except urllib.error.URLError as exc:
                raise RuntimeError(f"Không thể kết nối máy chủ Google ({exc.reason}). Kiểm tra mạng Internet.") from exc

        if last_code == 429:
            raise RuntimeError(
                "Tài khoản Gemini Free Tier vừa chạm giới hạn số lệnh mỗi phút (HTTP 429). "
                "Key của bạn KHÔNG bị hỏng — chỉ cần chờ 30–60 giây rồi thử lại."
            )
        raise RuntimeError(f"Không gọi được các model Gemini (HTTP {last_code}): {last_detail}")

    def _call_gemini_grounded_detailed(
        self,
        prompt: str,
        system_text: str,
        image_b64: Optional[str] = None,
        use_google_search: bool = False,
    ) -> tuple[str, List[Dict[str, str]]]:
        """Gọi Gemini đa phương thức / Google Search Grounding và trích xuất cả nguồn tham khảo."""
        api_key = self.config.get("gemini_api_key", "").strip()
        primary = self.config.get("gemini_model", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        candidates = [primary] + [m for m in GEMINI_FALLBACK_MODELS if m != primary]

        parts: List[Dict[str, Any]] = [{"text": prompt}]
        if image_b64:
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": image_b64}})

        def _extract_sources(cand_obj: Dict[str, Any]) -> List[Dict[str, str]]:
            out: List[Dict[str, str]] = []
            seen = set()
            gm = cand_obj.get("groundingMetadata") or {}
            for chunk in gm.get("groundingChunks", []) or []:
                web = chunk.get("web") or {}
                uri = str(web.get("uri", "")).strip()
                title = str(web.get("title", "")).strip() or uri
                if uri and uri not in seen:
                    seen.add(uri)
                    out.append({"title": title, "url": uri})
            return out[:4]

        last_err = ""
        for model in candidates:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            body: Dict[str, Any] = {
                "system_instruction": {"parts": [{"text": system_text}]},
                "contents": [{"parts": parts}],
                "generationConfig": {"temperature": 0.35},
            }
            if use_google_search:
                body["tools"] = [{"google_search": {}}]

            try:
                data = self._post_json(url, body, headers={}, timeout=40)
                cand = data["candidates"][0]
                text_parts = [p.get("text", "") for p in cand["content"].get("parts", []) if "text" in p]
                ans = "\n".join(t for t in text_parts if t).strip() or "Không nhận được phản hồi văn bản từ Gemini."
                return ans, _extract_sources(cand)
            except urllib.error.HTTPError as exc:
                last_err = exc.read().decode("utf-8", errors="ignore")[:220]
                if exc.code == 400 and use_google_search:
                    body.pop("tools", None)
                    try:
                        data = self._post_json(url, body, headers={}, timeout=40)
                        return data["candidates"][0]["content"]["parts"][0]["text"].strip(), []
                    except Exception:
                        continue
                if exc.code in {429, 404, 503}:
                    continue
                raise RuntimeError(f"HTTP {exc.code}: {last_err}") from exc
            except urllib.error.URLError as exc:
                raise RuntimeError(f"Lỗi mạng khi kết nối Gemini: {exc.reason}") from exc

        raise RuntimeError(f"Không gọi được Gemini ({last_err}).")

    def _call_gemini_vision_or_search(
        self,
        prompt: str,
        system_text: str,
        image_b64: Optional[str] = None,
        use_google_search: bool = False,
    ) -> str:
        ans, _ = self._call_gemini_grounded_detailed(
            prompt=prompt,
            system_text=system_text,
            image_b64=image_b64,
            use_google_search=use_google_search,
        )
        return ans

    def _call_openai(self, prompt: str) -> str:
        api_key = self.config.get("openai_api_key", "").strip()
        if not api_key:
            raise RuntimeError("Chưa nhập OpenAI API Key trong phần Cài đặt.")
        model = self.config.get("openai_model", "gpt-4o-mini").strip()
        try:
            data = self._post_json(
                "https://api.openai.com/v1/chat/completions",
                {
                    "model": model,
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": AI_SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                },
                headers={"Authorization": f"Bearer {api_key}"},
            )
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:220]
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Không kết nối được OpenAI ({exc.reason}).") from exc

    def _call_ollama(self, prompt: str) -> str:
        base_url = self.config.get("ollama_url", "http://localhost:11434").rstrip("/")
        model = self.config.get("ollama_model", "qwen2.5:7b").strip()
        installed_sample = ", ".join(self.app_index.get_all_names()[:35])
        open_sample = ", ".join(str(w.get("title", "")) for w in self.executor.window_ctrl.list_open_windows()[:10])
        enriched_system = (
            f"{AI_SYSTEM_PROMPT}\n"
            f"Phần mềm đang mở trên máy: [{open_sample}]. Phần mềm đã cài: [{installed_sample}]."
        )
        try:
            data = self._post_json(
                f"{base_url}/api/chat",
                {
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": enriched_system},
                        {"role": "user", "content": prompt},
                    ],
                },
                headers={},
                timeout=60,
            )
            return data["message"]["content"]
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:220]
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Không kết nối được Ollama tại {base_url} ({exc.reason}). Hãy đảm bảo bạn đã mở ứng dụng Ollama trên máy."
            ) from exc

    def _call_ollama_vision(self, prompt: str, image_b64: str) -> str:
        base_url = self.config.get("ollama_url", "http://localhost:11434").rstrip("/")
        model = self.config.get("ollama_model", "qwen2.5:7b").strip()
        data = self._post_json(
            f"{base_url}/api/chat",
            {
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": SCREEN_COACH_PROMPT},
                    {"role": "user", "content": prompt, "images": [image_b64]},
                ],
            },
            headers={},
            timeout=60,
        )
        return str(data["message"]["content"]).strip()
