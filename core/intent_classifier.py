"""Bộ phân loại ý định tự động cho EDDIE:
Phân biệt chính xác giữa:
1. 'action'        : Lệnh điều khiển máy / mở ứng dụng / tìm kiếm trên trình duyệt cụ thể
                     (vd: "tìm kiếm phần mềm autocad bằng Edge", "mở youtube và facebook", "tăng âm lượng").
2. 'info_query'    : Câu hỏi hoặc yêu cầu tìm kiếm / tra cứu / tổng hợp thông tin
                     (vd: "tìm thông tin về các công trình kiến trúc đường cong", "tìm phần mềm có chức năng nén PDF").
3. 'screen_assist' : Yêu cầu nhìn màn hình để tư vấn game (TFT) hoặc phần mềm đang chạy.
4. 'tft_meta'      : Yêu cầu tra cứu Meta Teamfight Tactics mới nhất.
"""

import re
from typing import Any, Dict, Optional

BROWSER_ALIASES: Dict[str, str] = {
    "edge": "edge",
    "microsoft edge": "edge",
    "msedge": "edge",
    "chrome": "chrome",
    "google chrome": "chrome",
    "firefox": "firefox",
    "mozilla firefox": "firefox",
    "cốc cốc": "coccoc",
    "coc coc": "coccoc",
    "coccoc": "coccoc",
    "brave": "brave",
    "trình duyệt": "default",
    "browser": "default",
    "google": "default",
}

BROWSER_PATTERN = r"(?:microsoft\s+edge|google\s+chrome|mozilla\s+firefox|cốc\s+cốc|coc\s+coc|trình\s+duyệt|edge|chrome|firefox|brave|coccoc|browser)"

# 1. Tìm kiếm hoặc mở web bằng trình duyệt cụ thể:
#    "tìm kiếm phần mềm autocad bằng Edge", "tìm autocad trên Chrome", "dùng Edge tìm ..."
EXPLICIT_BROWSER_SEARCH_RE_1 = re.compile(
    rf"^(?:tìm kiếm|tìm|tra cứu|tra|search|google)\s+(.+?)\s+(?:bằng|qua|trên|trong|với|using|on|with|in)\s+(?:trình\s+duyệt\s+)?({BROWSER_PATTERN})$",
    flags=re.I,
)
EXPLICIT_BROWSER_SEARCH_RE_2 = re.compile(
    rf"^(?:dùng|mở|sử dụng|use|open)\s+(?:trình\s+duyệt\s+)?({BROWSER_PATTERN})\s+(?:để\s+|rồi\s+)?(?:tìm kiếm|tìm|tra cứu|tra|search)\s+(.+)$",
    flags=re.I,
)
EXPLICIT_BROWSER_OPEN_RE = re.compile(
    rf"^(?:mở|vào|truy cập|open)\s+(?:web\s+|trang\s+)?(.+?)\s+(?:bằng|qua|trên|using|on|with|in)\s+(?:trình\s+duyệt\s+)?({BROWSER_PATTERN})$",
    flags=re.I,
)

# 2. Nhận diện yêu cầu nhìn màn hình / tư vấn phần mềm đang chạy
SCREEN_ADVISOR_RE = re.compile(
    r"(nhìn màn hình|xem màn hình|phân tích màn hình|tư vấn phần mềm đang chạy|tư vấn ứng dụng đang mở|"
    r"phân tích phần mềm đang chạy|hướng dẫn phần mềm đang mở|gợi ý phần mềm đang dùng|"
    r"tư vấn bàn|gợi ý bàn|gợi ý đội hình|nên chơi bài gì|nên xoay bài|nên lắp đồ|lắp đồ gì|"
    r"gợi ý game.*đang chơi|tư vấn game.*đang chơi|đang chơi game này|"
    r"advise my game|analyze screen|look at my screen|what comp should i play|help with this app)",
    flags=re.I,
)

# 3. Nhận diện câu hỏi Meta TFT
TFT_META_RE = re.compile(
    r"(meta\s+(?:tft|teamfight tactics|đấu trường chân lý)|"
    r"(?:tft|teamfight tactics|đấu trường chân lý)\s+meta|"
    r"đội hình mạnh\s+(?:tft|teamfight tactics|đấu trường chân lý)|"
    r"tìm hiểu.*meta.*(?:tft|teamfight tactics))",
    flags=re.I,
)

# 4. Các mẫu câu hỏi / yêu cầu tìm kiếm thông tin rõ ràng (KHÔNG mở web thô, mà trả lời trực tiếp vào Bảng Câu Trả Lời)
INFO_QUERY_PATTERNS = [
    # "tìm thông tin về...", "tìm hiểu về...", "tra cứu thông tin..."
    re.compile(r"^(?:tìm kiếm|tìm|tra cứu|tra|tìm hiểu|cho tôi biết|kể cho tôi|giới thiệu)\s+(?:thông tin|tài liệu|kiến thức|dữ liệu|bài viết|chi tiết|về)\b", flags=re.I),
    # "tìm phần mềm có chức năng...", "tìm phần mềm với chức năng...", "tìm ứng dụng giúp..."
    re.compile(r"^(?:tìm kiếm|tìm|gợi ý|đề xuất|tư vấn|kể tên|liệt kê|recommend|suggest|find)\s+(?:các\s+|những\s+|một\s+số\s+|top\s+\d*\s*)?(?:phần mềm|ứng dụng|công cụ|app|software|tool|website|trang web|công trình|dự án|tòa nhà|kiến trúc|sách|khóa học|phim|bài hát|cách|giải pháp)\s+(?:có|với|để|giúp|dùng để|hỗ trợ|về|chủ đề|theo chủ đề|tốt nhất|miễn phí|hay nhất|for|with|that|to)\b", flags=re.I),
    # "phần mềm nào...", "công trình nào...", "ứng dụng nào..."
    re.compile(r"\b(?:phần mềm nào|ứng dụng nào|công cụ nào|công trình nào|cách nào|loại nào|nên dùng phần mềm|nên chọn)\b", flags=re.I),
    # Câu hỏi kiến thức phổ thông Tiếng Việt
    re.compile(r"^(?:giải thích|so sánh|phân biệt|tóm tắt|định nghĩa|hướng dẫn cách|làm thế nào|làm sao để|tại sao|vì sao|khi nào|ở đâu|ai là|cái gì là|có những|cho hỏi|hỏi về|tư vấn về|gợi ý về)\b", flags=re.I),
    re.compile(r"(?:\blà gì\b|\bnhư thế nào\b|\bkhác nhau thế nào\b|\bkhác gì nhau\b|\bcó tác dụng gì\b|\bcó nghĩa là gì\b|\bbao nhiêu\b|\bở đâu\b|\bnguyên nhân\b|\bcách khắc phục\b|\?$)", flags=re.I),
    # Câu hỏi kiến thức Tiếng Anh
    re.compile(r"^(?:what is|what are|what's|who is|who's|why does|why is|why do|how to|how does|how do|how can|when is|where is|explain|compare|summarize|define|translate|tell me about|find info about|find information|recommend|suggest|list|can you explain|could you explain)\b", flags=re.I),
]

# 5. Các tiền tố lệnh hành động rõ ràng (không bị hiểu nhầm là info_query)
STRONG_ACTION_PREFIX_RE = re.compile(
    r"^(?:mở|vào|khởi động|chạy|đóng|tắt|thoát|bật|tăng âm lượng|giảm âm lượng|đặt độ sáng|độ sáng|"
    r"khóa máy|khóa màn hình|tắt máy|ngủ máy|sleep|cho máy ngủ|chế độ ngủ|đưa máy.*ngủ|khởi động lại máy|restart|hủy tắt máy|dừng tắt máy|shutdown|gõ|nhập|bấm phím|phím tắt|click|sửa file|chỉnh file|sửa json|sửa config|"
    r"sắp xếp thư mục|dọn dẹp thư mục|tạo thư mục|đổi tên|tìm file|chuyển sang|quay lại cửa sổ|"
    r"dừng video|tạm dừng|tiếp tục phát|video tiếp theo|toàn màn hình|cuộn xuống|cuộn lên|"
    r"lưu|hoàn tác|mở tab mới|đóng tab|mở web|truy cập|nạp lại plugin|cập nhật danh sách ứng dụng|"
    r"open|launch|start|run|close|exit|quit|kill|play|watch|pause|resume|skip|next|previous|volume|turn up|turn down|increase|decrease|mute|unmute|brightness|lock|shut down|shutdown|sleep|put .* to sleep|restart|reboot|cancel|type|press|hotkey|edit file|organize folder|create folder|find file|switch to|please |can you |could you )\b",
    flags=re.I,
)


class IntentClassifier:
    """Phân loại ý định câu nói / câu nhập của người dùng."""

    def classify(self, text: str) -> Dict[str, Any]:
        clean = (text or "").strip()
        if not clean:
            return {"intent": "empty"}

        # Ưu tiên 1: Lệnh tìm kiếm / mở web chỉ định rõ trình duyệt ("tìm kiếm phần mềm autocad bằng Edge")
        m_bs1 = EXPLICIT_BROWSER_SEARCH_RE_1.match(clean)
        if m_bs1:
            query = m_bs1.group(1).strip()
            browser = BROWSER_ALIASES.get(m_bs1.group(2).strip().lower(), "default")
            return {
                "intent": "browser_search",
                "query": query,
                "browser": browser,
                "browser_label": m_bs1.group(2).strip(),
            }

        m_bs2 = EXPLICIT_BROWSER_SEARCH_RE_2.match(clean)
        if m_bs2:
            browser = BROWSER_ALIASES.get(m_bs2.group(1).strip().lower(), "default")
            query = m_bs2.group(2).strip()
            return {
                "intent": "browser_search",
                "query": query,
                "browser": browser,
                "browser_label": m_bs2.group(1).strip(),
            }

        m_bo = EXPLICIT_BROWSER_OPEN_RE.match(clean)
        if m_bo:
            target = m_bo.group(1).strip()
            browser = BROWSER_ALIASES.get(m_bo.group(2).strip().lower(), "default")
            return {
                "intent": "browser_open",
                "target": target,
                "browser": browser,
                "browser_label": m_bo.group(2).strip(),
            }

        # Ưu tiên 2: Nhìn màn hình / tư vấn game & phần mềm đang chạy
        if SCREEN_ADVISOR_RE.search(clean):
            return {"intent": "screen_assist", "query": clean}

        # Ưu tiên 3: Tra cứu Meta TFT
        if TFT_META_RE.search(clean):
            return {"intent": "tft_meta", "query": clean}

        # Ưu tiên 4: Lệnh hành động cục bộ rõ ràng (mở app, tìm file, chỉnh âm lượng, thao tác cửa sổ...)
        # Ngoại lệ: nếu câu là "tìm file ..." thì chắc chắn là action, không phải info_query
        if re.match(r"^(?:tìm|find)\s+file\b", clean, flags=re.I):
            return {"intent": "action"}

        # Nếu câu bắt đầu bằng "trong <app> tìm ..." -> action
        if re.match(r"^(?:trong|ở|trên|in)\s+.+?\s+(?:tìm kiếm|tìm|gõ|nhập|bấm|search|type|press)\b", clean, flags=re.I):
            return {"intent": "action"}

        # Nếu câu có dấu hiệu câu hỏi / yêu cầu tìm thông tin -> info_query
        if not STRONG_ACTION_PREFIX_RE.match(clean):
            for pat in INFO_QUERY_PATTERNS:
                if pat.search(clean):
                    return {"intent": "info_query", "query": clean}

            # Câu bắt đầu bằng "tìm / tìm kiếm / tra cứu ..." KHÔNG chỉ định trình duyệt & không phải "tìm file"
            # và có độ dài từ 3 từ trở lên mang tính hỏi thông tin (vd: "tìm công trình kiến trúc xanh ở Việt Nam")
            if re.match(r"^(?:tìm kiếm|tìm|tra cứu|tra)\s+(?!file\b).+", clean, flags=re.I):
                if not re.search(r"\b(?:trên google|google|trên youtube|youtube|du túp)\b", clean, flags=re.I):
                    return {"intent": "info_query", "query": clean}

        return {"intent": "action"}
