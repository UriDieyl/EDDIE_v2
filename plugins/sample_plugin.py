"""Plugin mẫu: Kiểm tra giờ hiện tại và hiệu năng CPU/RAM."""

from datetime import datetime
from typing import Any, Dict

import psutil


def _handle_time(_text: str, _ctx: Dict[str, Any]) -> str:
    now = datetime.now()
    return f"Bây giờ là {now.strftime('%H:%M:%S')} ngày {now.strftime('%d/%m/%Y')}."


def _handle_system_status(_text: str, _ctx: Dict[str, Any]) -> str:
    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return (
        f"Tình trạng máy tính:\n"
        f"- CPU đang dùng: {cpu}%\n"
        f"- RAM: {mem.used / (1024**3):.1f} GB / {mem.total / (1024**3):.1f} GB ({mem.percent}%)\n"
        f"- Ổ đĩa chính: còn trống {disk.free / (1024**3):.1f} GB ({100 - disk.percent:.1f}%)"
    )


def register():
    return [
        {
            "name": "Xem giờ",
            "keywords": ["mấy giờ", "giờ hiện tại", "what time"],
            "description": "Trả về ngày giờ hệ thống hiện tại",
            "handler": _handle_time,
        },
        {
            "name": "Kiểm tra hệ thống",
            "keywords": ["kiểm tra hệ thống", "kiểm tra ram", "kiểm tra cpu", "system status"],
            "description": "Đo mức sử dụng CPU, RAM và dung lượng ổ đĩa",
            "handler": _handle_system_status,
        },
    ]
