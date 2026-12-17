"""Lưu trữ bền vững lịch sử hoạt động và hội thoại của EDDIE Assistant (history.json)."""

import json
from datetime import datetime
from typing import Any, Dict, List

from core.config_manager import get_user_data_dir


class HistoryManager:
    """Quản lý lịch sử lệnh & phản hồi để đồng bộ giữa Trang chủ (rút gọn) và trang Lịch sử đầy đủ."""

    def __init__(self, max_items: int = 200) -> None:
        self.max_items = max_items
        self.path = get_user_data_dir() / "history.json"
        self.items: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            self.items = []
            return self.items
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                self.items = raw[: self.max_items]
        except (OSError, json.JSONDecodeError):
            self.items = []
        return self.items

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps(self.items[: self.max_items], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    def add(self, command: str, reply: str, source: str = "text") -> Dict[str, Any]:
        now = datetime.now()
        entry = {
            "id": now.strftime("%Y%m%d%H%M%S%f"),
            "timestamp": now.isoformat(timespec="seconds"),
            "time_str": now.strftime("%H:%M"),
            "date_str": now.strftime("%d/%m/%Y"),
            "command": command.strip(),
            "reply": reply.strip(),
            "source": source,
        }
        self.items.insert(0, entry)
        self.items = self.items[: self.max_items]
        self.save()
        return entry

    def get_recent(self, limit: int = 2) -> List[Dict[str, Any]]:
        return self.items[:limit]

    def get_all(self) -> List[Dict[str, Any]]:
        return list(self.items)

    def clear(self) -> None:
        self.items.clear()
        self.save()
