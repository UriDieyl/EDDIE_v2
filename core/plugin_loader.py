"""Bộ nạp plugin mở rộng động từ thư mục plugins/ (hỗ trợ cả thư mục cài đặt lẫn AppData)."""

import importlib.util
from typing import Any, Dict, List, Optional

from core.config_manager import get_app_dir, get_user_data_dir


class PluginLoader:
    def __init__(self) -> None:
        self.user_plugins_dir = get_user_data_dir() / "plugins"
        self.bundled_plugins_dir = get_app_dir() / "plugins"
        self.commands: List[Dict[str, Any]] = []
        self.load_errors: List[str] = []
        self.reload()

    def reload(self) -> None:
        self.commands.clear()
        self.load_errors.clear()
        self.user_plugins_dir.mkdir(parents=True, exist_ok=True)

        seen_names = set()
        for folder in (self.user_plugins_dir, self.bundled_plugins_dir):
            if not folder.exists():
                continue
            for py_file in sorted(folder.glob("*.py")):
                if py_file.name.startswith("_") or py_file.name in seen_names:
                    continue
                seen_names.add(py_file.name)
                try:
                    spec = importlib.util.spec_from_file_location(f"plugin_{py_file.stem}", py_file)
                    if spec is None or spec.loader is None:
                        continue
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    if hasattr(module, "register") and callable(module.register):
                        registered = module.register()
                        if isinstance(registered, list):
                            self.commands.extend(registered)
                except Exception as exc:
                    self.load_errors.append(f"Lỗi nạp plugin '{py_file.name}': {exc}")

    def try_handle(self, text: str, context: Dict[str, Any]) -> Optional[str]:
        low = text.strip().lower()
        for item in self.commands:
            keywords = item.get("keywords", [])
            handler = item.get("handler")
            if callable(handler) and any(kw.lower() in low for kw in keywords):
                try:
                    return str(handler(text, context))
                except Exception as exc:
                    return f"Lỗi khi chạy plugin '{item.get('name', 'unknown')}': {exc}"
        return None
