"""Bộ não lai thông minh v5."""

import json
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from core.actions import ActionExecutor
from core.app_index import InstalledAppIndex
from core.config_manager import ConfigManager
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
- Nếu người dùng muốn mở phần mềm/ứng dụng (kể cả YouTube app, Notion, Discord, AutoCAD, Word, Excel, Chrome, Zalo...), dùng "open_app" (KHÔNG dùng "open_web" trừ khi người dùng yêu cầu tìm kiếm Google hoặc mở URL web cụ thể).
- Nếu câu có nhiều hành động (vd: mở 2 phần mềm), trả về nhiều phần tử trong mảng "actions".

Danh sách hàm hợp lệ trong "actions":
1. open_app: {"app_name": "YouTube"}
2. close_app: {"app_name": "chrome"}
3. open_web: {"query_or_url": "https://example.com hoặc từ khóa tìm Google"}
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

Ví dụ 1:
User: "mở notion và tăng âm lượng"
Output: {"reply": "Đang mở Notion và tăng âm lượng.", "actions": [{"name": "open_app", "params": {"app_name": "Notion"}}, {"name": "set_volume", "params": {"mode": "up", "steps": 10}}]}

Ví dụ 2:
User: "mở youtube và facebook"
Output: {"reply": "Đang mở YouTube và Facebook.", "actions": [{"name": "open_app", "params": {"app_name": "YouTube"}}, {"name": "open_app", "params": {"app_name": "Facebook"}}]}

Nếu người dùng chỉ hỏi đáp thông thường, để "actions": [] và trả lời trong "reply".
"""


def split_compound_commands(text: str) -> List[str]:
    """Tách câu lệnh ghép thành danh sách các lệnh độc lập và tự kế thừa động từ khi cần."""
    clean = text.strip()
    if not clean or '"' in clean:
        return [clean] if clean else []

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

    def process(self, raw_text: str, dry_run: bool = False) -> str:
        text = self.apply_voice_corrections(self.strip_wake_prefix(raw_text))
        if not text:
            return "Tôi đang nghe, bạn muốn thực hiện lệnh gì?"

        commands = split_compound_commands(text)
        if len(commands) > 1:
            results: List[str] = []
            for idx, part in enumerate(commands, start=1):
                res = self._process_single(part, dry_run=dry_run)
                results.append(f"[{idx}] {res}")
            return "\n".join(results)

        return self._process_single(commands[0], dry_run=dry_run)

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

    def _match_offline_rules(self, text: str, dry_run: bool, allow_ai_fallthrough: bool) -> Optional[str]:
        low = text.lower().strip()

        m_yt_on = re.match(
            r"^(?:mở|vào|xem|nghe|phát|tìm kiếm|tìm|bật|open|play|watch|search)\s+"
            r"(?:(?:một|1)\s+)?(?:video|clip|bài hát|bài|nhạc)?\s*(.*?)\s*"
            r"(?:ở trên|trên|ở|trong|tại|on|in)\s+(?:youtube|du túp)$",
            text,
            flags=re.I,
        )
        if m_yt_on:
            return self.executor.open_youtube_search(m_yt_on.group(1).strip())

        m_yt_after = re.match(
            r"^(?:mở|vào|bật|open)\s+(?:youtube|du túp)\s+(?:(?:tìm kiếm|tìm|nghe|xem|phát|video|search|play)\s+)?(.+)$",
            text,
            flags=re.I,
        )
        if m_yt_after:
            return self.executor.open_youtube_search(m_yt_after.group(1))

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

        m_web = re.match(
            r"^(?:mở web|mở trang|truy cập|tìm kiếm|tìm trên google|google|open web|search)\s+(.+)$",
            text,
            flags=re.I,
        )
        if m_web:
            return self.executor.open_web(m_web.group(1))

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

        m_close = re.match(r"^(?:đóng|tắt ứng dụng|tắt phần mềm|thoát|close|kill)\s+(.+)$", text, flags=re.I)
        if m_close:
            return self.executor.close_app(m_close.group(1), dry_run=dry_run)

        m_vol_up = re.match(r"^(?:tăng âm lượng|to lên|volume up)(?:\s+(\d+))?$", low)
        if m_vol_up:
            return self.executor.set_volume("up", int(m_vol_up.group(1) or 10))

        m_vol_down = re.match(r"^(?:giảm âm lượng|nhỏ lại|volume down)(?:\s+(\d+))?$", low)
        if m_vol_down:
            return self.executor.set_volume("down", int(m_vol_down.group(1) or 10))

        if low in {"tắt tiếng", "tắt âm lượng", "mute", "im lặng"}:
            return self.executor.set_volume("mute")

        m_bright = re.match(r"^(?:đặt độ sáng|độ sáng|brightness)\s+(\d+)%?$", low)
        if m_bright:
            return self.executor.set_brightness(int(m_bright.group(1)))

        if low in {"bật wifi", "bật wi-fi", "wifi on", "enable wifi"}:
            return self.executor.toggle_wifi(True, dry_run=dry_run)
        if low in {"tắt wifi", "tắt wi-fi", "wifi off", "disable wifi"}:
            return self.executor.toggle_wifi(False, dry_run=dry_run)

        if low in {"khóa máy", "khóa màn hình", "lock", "lock screen"}:
            return self.executor.lock_screen(dry_run=dry_run)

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
            "open_web": lambda p: self.executor.open_web(p.get("query_or_url", "")),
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
        }
        fn = mapping.get(name)
        if not fn:
            return f"Hành động '{name}' không nằm trong danh sách cho phép."
        try:
            return fn(params)
        except Exception as exc:
            return f"Lỗi thực thi '{name}': {exc}"

    @staticmethod
    def _post_json(url: str, body: Dict[str, Any], headers: Dict[str, str], timeout: int = 30) -> Dict[str, Any]:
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
        enriched_system = (
            f"{AI_SYSTEM_PROMPT}\n"
            f"Danh sách một số phần mềm đã cài trên máy người dùng: [{installed_sample}]."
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
