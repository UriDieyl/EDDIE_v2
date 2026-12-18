"""Nhận diện chính xác trình duyệt và hồ sơ đã đăng nhập (Profile) của phần mềm/PWA trên Windows.
Giải quyết triệt để lỗi: mở YouTube bằng phần mềm có sẵn (đã đăng nhập tài khoản) nhưng khi mở video
lại bật sang trình duyệt khác hoặc hồ sơ chưa đăng nhập.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import psutil

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PROXY_TO_MAIN_EXE: Dict[str, str] = {
    "msedge_proxy.exe": "msedge.exe",
    "chrome_proxy.exe": "chrome.exe",
    "brave_proxy.exe": "brave.exe",
    "browser_proxy.exe": "browser.exe",
    "opera_proxy.exe": "opera.exe",
    "vivaldi_proxy.exe": "vivaldi.exe",
}

CHROMIUM_MAIN_EXES = {
    "msedge.exe",
    "chrome.exe",
    "brave.exe",
    "browser.exe",
    "opera.exe",
    "vivaldi.exe",
}

CHROMIUM_ALL_EXES = CHROMIUM_MAIN_EXES | set(PROXY_TO_MAIN_EXE.keys())

_SHORTCUT_CACHE: Dict[str, Dict[str, str]] = {}


def normalize_browser_exe_name(exe_path_or_name: str) -> str:
    """Chuẩn hóa tên file thực thi trình duyệt (đổi *_proxy.exe sang tên chính như msedge.exe / chrome.exe)."""
    if not exe_path_or_name:
        return ""
    name = Path(exe_path_or_name.replace("\\", "/")).name.lower()
    return PROXY_TO_MAIN_EXE.get(name, name)


def is_chromium_exe(exe_path_or_name: str) -> bool:
    if not exe_path_or_name:
        return False
    name = Path(exe_path_or_name.replace("\\", "/")).name.lower()
    return name in CHROMIUM_ALL_EXES


def find_browser_exe_by_key(browser_key: str) -> Optional[str]:
    """Tìm đường dẫn file .exe cài đặt trên Windows theo loại trình duyệt Chromium."""
    key = (browser_key or "").strip().lower()
    local_app = os.environ.get("LOCALAPPDATA", "")

    if key in {"edge", "msedge", "msedge.exe", "msedge_proxy.exe"}:
        candidates = [
            shutil.which("msedge"),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            str(Path(local_app) / "Microsoft" / "Edge" / "Application" / "msedge.exe") if local_app else None,
        ]
    elif key in {"chrome", "chrome.exe", "chrome_proxy.exe"}:
        candidates = [
            shutil.which("chrome"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            str(Path(local_app) / "Google" / "Chrome" / "Application" / "chrome.exe") if local_app else None,
        ]
    elif key in {"brave", "brave.exe", "brave_proxy.exe"}:
        candidates = [
            shutil.which("brave"),
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            str(Path(local_app) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe") if local_app else None,
        ]
    elif key in {"coccoc", "browser.exe", "browser_proxy.exe"}:
        candidates = [
            str(Path(local_app) / "CocCoc" / "Browser" / "Application" / "browser.exe") if local_app else None,
            r"C:\Program Files\CocCoc\Browser\Application\browser.exe",
            r"C:\Program Files (x86)\CocCoc\Browser\Application\browser.exe",
        ]
    elif key in {"vivaldi", "vivaldi.exe", "vivaldi_proxy.exe"}:
        candidates = [
            str(Path(local_app) / "Vivaldi" / "Application" / "vivaldi.exe") if local_app else None,
            r"C:\Program Files\Vivaldi\Application\vivaldi.exe",
        ]
    elif key in {"opera", "opera.exe", "opera_proxy.exe"}:
        candidates = [
            str(Path(local_app) / "Programs" / "Opera" / "opera.exe") if local_app else None,
            str(Path(local_app) / "Programs" / "Opera GX" / "opera.exe") if local_app else None,
        ]
    else:
        return None

    for cand in candidates:
        if cand and Path(cand).exists():
            return str(cand)
    return None


def resolve_proxy_to_browser_exe(exe_path: str) -> str:
    """Chuyển đường dẫn proxy (vd msedge_proxy.exe) sang file trình duyệt chính (msedge.exe) cùng thư mục."""
    if not exe_path:
        return ""
    norm_name = normalize_browser_exe_name(exe_path)
    orig_name = Path(exe_path.replace("\\", "/")).name.lower()
    if orig_name in PROXY_TO_MAIN_EXE:
        sibling = str(Path(exe_path).with_name(norm_name))
        if Path(sibling).exists():
            return sibling
        located = find_browser_exe_by_key(norm_name)
        return located or sibling
    return exe_path


def extract_profile_flags_from_args(args: Any) -> Dict[str, str]:
    """Trích xuất --profile-directory, --user-data-dir và --app-id từ chuỗi tham số Windows hoặc danh sách cmdline."""
    result = {"profile_directory": "", "user_data_dir": "", "app_id": ""}

    if isinstance(args, str) and args.strip():
        patterns = {
            "profile_directory": r'--profile-directory(?:=|\s+)(?:"([^"]+)"|\'([^\']+)\'|([^\s]+))',
            "user_data_dir": r'--user-data-dir(?:=|\s+)(?:"([^"]+)"|\'([^\']+)\'|([^\s]+))',
            "app_id": r'--app-id(?:=|\s+)(?:"([^"]+)"|\'([^\']+)\'|([^\s]+))',
        }
        for key, pat in patterns.items():
            m = re.search(pat, args, flags=re.I)
            if m:
                result[key] = (m.group(1) or m.group(2) or m.group(3) or "").strip()
        return result

    if isinstance(args, (list, tuple)):
        tokens = [str(x) for x in args if x is not None]
        i = 0
        while i < len(tokens):
            tok = tokens[i].strip().strip('"').strip("'")
            low = tok.lower()
            if low.startswith("--profile-directory="):
                result["profile_directory"] = tok.split("=", 1)[1].strip().strip('"').strip("'")
            elif low == "--profile-directory" and i + 1 < len(tokens):
                result["profile_directory"] = tokens[i + 1].strip().strip('"').strip("'")
                i += 1
            elif low.startswith("--user-data-dir="):
                result["user_data_dir"] = tok.split("=", 1)[1].strip().strip('"').strip("'")
            elif low == "--user-data-dir" and i + 1 < len(tokens):
                result["user_data_dir"] = tokens[i + 1].strip().strip('"').strip("'")
                i += 1
            elif low.startswith("--app-id="):
                result["app_id"] = tok.split("=", 1)[1].strip().strip('"').strip("'")
            elif low == "--app-id" and i + 1 < len(tokens):
                result["app_id"] = tokens[i + 1].strip().strip('"').strip("'")
                i += 1
            i += 1

    return result


def parse_lnk_binary_fallback(lnk_bytes: bytes) -> Dict[str, str]:
    """Đọc nhanh TargetPath & Arguments trực tiếp từ nội dung nhị phân của file .lnk (không cần subprocess)."""
    if not lnk_bytes:
        return {"target": "", "args": ""}

    decoded_chunks: List[str] = []
    try:
        decoded_chunks.append(lnk_bytes.decode("utf-16le", errors="ignore"))
    except Exception:
        pass
    try:
        decoded_chunks.append(lnk_bytes.decode("latin-1", errors="ignore"))
    except Exception:
        pass

    combined = "\n".join(decoded_chunks)

    target = ""
    exe_match = re.search(
        r'([A-Za-z]:\\[^\x00-\x1f"<>|*?\r\n]+?(?:msedge_proxy|msedge|chrome_proxy|chrome|brave_proxy|brave|browser|opera|vivaldi)\.exe)',
        combined,
        flags=re.I,
    )
    if exe_match:
        target = exe_match.group(1).strip()

    arg_parts: List[str] = []
    for pat in (
        r'--profile-directory=(?:"[^"\x00-\x1f]+"|[^\s\x00-\x1f]+)',
        r'--user-data-dir=(?:"[^"\x00-\x1f]+"|[^\s\x00-\x1f]+)',
        r'--app-id=[A-Za-z0-9_-]+',
    ):
        m = re.search(pat, combined, flags=re.I)
        if m:
            arg_parts.append(m.group(0).strip())

    return {"target": target, "args": " ".join(arg_parts)}


def inspect_windows_shortcut(lnk_path: str) -> Dict[str, str]:
    """Đọc TargetPath & Arguments của file .lnk (dùng WScript.Shell trên Windows, dự phòng đọc nhị phân thuần Python)."""
    if not lnk_path:
        return {"target": "", "args": ""}
    key = str(lnk_path)
    if key in _SHORTCUT_CACHE:
        return _SHORTCUT_CACHE[key]

    p = Path(lnk_path)
    if not p.exists() or p.suffix.lower() != ".lnk":
        return {"target": "", "args": ""}

    info = {"target": "", "args": ""}

    if os.name == "nt":
        escaped = key.replace("'", "''")
        ps_cmd = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{escaped}'); "
            "@{target=$s.TargetPath; args=$s.Arguments} | ConvertTo-Json -Compress"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=3.5,
                creationflags=CREATE_NO_WINDOW,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                raw = json.loads(proc.stdout.strip())
                if isinstance(raw, dict):
                    info["target"] = str(raw.get("target", "") or "").strip()
                    info["args"] = str(raw.get("args", "") or "").strip()
        except Exception:
            pass

    if not info["target"] and not info["args"]:
        try:
            info = parse_lnk_binary_fallback(p.read_bytes())
        except OSError:
            pass

    _SHORTCUT_CACHE[key] = info
    return info


def get_user_data_dir_for_browser(browser_exe_or_name: str) -> Optional[Path]:
    """Trả về thư mục User Data chuẩn của trình duyệt Chromium trên Windows."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    norm = normalize_browser_exe_name(browser_exe_or_name)
    local_path = Path(local)
    mapping = {
        "msedge.exe": local_path / "Microsoft" / "Edge" / "User Data",
        "chrome.exe": local_path / "Google" / "Chrome" / "User Data",
        "brave.exe": local_path / "BraveSoftware" / "Brave-Browser" / "User Data",
        "browser.exe": local_path / "CocCoc" / "Browser" / "User Data",
        "vivaldi.exe": local_path / "Vivaldi" / "User Data",
    }
    ud = mapping.get(norm)
    return ud if ud and ud.exists() else None


def detect_logged_in_profile_from_local_state(
    browser_exe_or_name: str,
    user_data_dir_override: Optional[Path] = None,
) -> str:
    """Đọc tệp Local State của trình duyệt Chromium để lấy đúng thư mục Profile đang đăng nhập tài khoản."""
    ud = user_data_dir_override or get_user_data_dir_for_browser(browser_exe_or_name)
    if not ud:
        return ""
    ls_path = ud / "Local State"
    if not ls_path.exists():
        return ""

    try:
        data = json.loads(ls_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return ""

    prof_obj = data.get("profile") or {}
    if not isinstance(prof_obj, dict):
        return ""

    info_cache = prof_obj.get("info_cache") or {}
    last_used = str(prof_obj.get("last_used", "") or "").strip()
    last_active = prof_obj.get("last_active_profiles") or []

    def _is_signed_in(p_name: str) -> bool:
        meta = info_cache.get(p_name)
        if not isinstance(meta, dict):
            return False
        return bool(
            str(meta.get("user_name", "") or "").strip()
            or str(meta.get("gaia_id", "") or "").strip()
            or str(meta.get("gaia_name", "") or "").strip()
        )

    if last_used and _is_signed_in(last_used):
        return last_used

    if isinstance(last_active, list):
        for pname in last_active:
            pstr = str(pname).strip()
            if pstr and _is_signed_in(pstr):
                return pstr

    signed_candidates: List[Tuple[float, str]] = []
    if isinstance(info_cache, dict):
        for pname, meta in info_cache.items():
            if _is_signed_in(pname):
                act_time = 0.0
                try:
                    act_time = float(meta.get("active_time", 0.0) or 0.0)
                except (TypeError, ValueError):
                    pass
                signed_candidates.append((act_time, str(pname)))
    if signed_candidates:
        signed_candidates.sort(reverse=True)
        return signed_candidates[0][1]

    return last_used


def infer_browser_and_profile_from_profile_dir(profile_dir: Optional[str]) -> Tuple[str, str]:
    """Suy ra (browser_main_exe_name, profile_directory) từ đường dẫn thư mục hồ sơ (vd ...\\Edge\\User Data\\Profile 1)."""
    if not profile_dir:
        return "", ""
    p = Path(profile_dir.replace("\\", "/"))
    prof_name = p.name
    low_full = str(profile_dir).lower().replace("\\", "/")
    if "/microsoft/edge/" in low_full:
        return "msedge.exe", prof_name
    if "/google/chrome/" in low_full:
        return "chrome.exe", prof_name
    if "/bravesoftware/" in low_full:
        return "brave.exe", prof_name
    if "/coccoc/" in low_full:
        return "browser.exe", prof_name
    if "/vivaldi/" in low_full:
        return "vivaldi.exe", prof_name
    return "", ""


def detect_windows_default_chromium_exe() -> Optional[str]:
    """Đọc trình duyệt mặc định của Windows từ Registry (UserChoice) thay vì mặc định cứng Chrome."""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
            ) as key:
                prog_id, _ = winreg.QueryValueEx(key, "ProgId")
                pid_low = str(prog_id or "").lower()
                if "edge" in pid_low:
                    exe = find_browser_exe_by_key("msedge")
                    if exe:
                        return exe
                elif "chrome" in pid_low:
                    exe = find_browser_exe_by_key("chrome")
                    if exe:
                        return exe
                elif "brave" in pid_low:
                    exe = find_browser_exe_by_key("brave")
                    if exe:
                        return exe
                elif "coccoc" in pid_low:
                    exe = find_browser_exe_by_key("coccoc")
                    if exe:
                        return exe
                elif "vivaldi" in pid_low:
                    exe = find_browser_exe_by_key("vivaldi")
                    if exe:
                        return exe
        except Exception:
            pass

    for bkey in ("msedge", "chrome", "brave", "coccoc"):
        exe = find_browser_exe_by_key(bkey)
        if exe:
            return exe
    return None


def get_window_process_browser_info(win: Optional[Dict[str, object]]) -> Dict[str, Any]:
    """Kiểm tra tiến trình thực tế của cửa sổ đang mở (phân biệt Chromium PWA/Browser vs phần mềm native)."""
    if not win:
        return {"found": False, "is_chromium": False, "browser_exe": "", "profile_directory": "", "user_data_dir": ""}

    pid = int(win.get("pid", 0) or 0)
    proc_name = str(win.get("process", "") or "")
    exe_path = ""
    cmdline: List[str] = []

    if pid > 0:
        try:
            proc = psutil.Process(pid)
            exe_path = proc.exe() or ""
            cmdline = proc.cmdline() or []
            if not proc_name:
                proc_name = proc.name() or ""
        except Exception:
            pass

    if not exe_path and proc_name:
        if is_chromium_exe(proc_name):
            exe_path = find_browser_exe_by_key(normalize_browser_exe_name(proc_name)) or proc_name

    is_chrom = is_chromium_exe(exe_path or proc_name)
    flags = extract_profile_flags_from_args(cmdline)
    resolved_exe = resolve_proxy_to_browser_exe(exe_path) if is_chrom else exe_path

    return {
        "found": True,
        "is_chromium": is_chrom,
        "browser_exe": resolved_exe,
        "browser_name": normalize_browser_exe_name(resolved_exe or proc_name),
        "profile_directory": flags["profile_directory"],
        "user_data_dir": flags["user_data_dir"],
        "app_id": flags["app_id"],
    }


def resolve_app_browser_profile(
    app_name: str,
    app_index: Any,
    open_win: Optional[Dict[str, object]] = None,
    last_launched_entry: Optional[Tuple[str, str, str]] = None,
    matched_history_profile_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Xác định CHÍNH XÁC trình duyệt & hồ sơ đã đăng nhập tương ứng với phần mềm đang mở hoặc đã cài sẵn."""
    candidate_entries: List[Tuple[str, str, str]] = []
    if last_launched_entry is not None:
        candidate_entries.append(last_launched_entry)
    if app_index is not None:
        if hasattr(app_index, "find_all_matches"):
            for ent in app_index.find_all_matches(app_name):
                if ent not in candidate_entries:
                    candidate_entries.append(ent)
        else:
            best = app_index.find_best_match(app_name, fuzzy_cutoff=0.88)
            if best is not None and best not in candidate_entries:
                candidate_entries.append(best)

    parsed_shortcuts: List[Dict[str, Any]] = []
    for ent in candidate_entries:
        disp, target, kind = ent
        if kind == "shortcut" and str(target).lower().endswith(".lnk"):
            sc = inspect_windows_shortcut(str(target))
            t_exe = sc.get("target", "")
            flags = extract_profile_flags_from_args(sc.get("args", ""))
            is_chrom = is_chromium_exe(t_exe)
            parsed_shortcuts.append(
                {
                    "entry": ent,
                    "is_chromium": is_chrom,
                    "browser_exe": resolve_proxy_to_browser_exe(t_exe) if is_chrom else t_exe,
                    "browser_name": normalize_browser_exe_name(t_exe),
                    "profile_directory": flags["profile_directory"],
                    "user_data_dir": flags["user_data_dir"],
                    "app_id": flags["app_id"],
                }
            )
        elif kind == "uwp":
            t_low = str(target).lower()
            bkey = ""
            if "msedge" in t_low or "microsoftedge" in t_low:
                bkey = "msedge"
            elif "chrome" in t_low:
                bkey = "chrome"
            elif "brave" in t_low:
                bkey = "brave"
            if bkey:
                bexe = find_browser_exe_by_key(bkey) or ""
                parsed_shortcuts.append(
                    {
                        "entry": ent,
                        "is_chromium": True,
                        "browser_exe": bexe,
                        "browser_name": normalize_browser_exe_name(bexe or f"{bkey}.exe"),
                        "profile_directory": "",
                        "user_data_dir": "",
                        "app_id": str(target),
                    }
                )

    hist_bname, hist_prof = infer_browser_and_profile_from_profile_dir(matched_history_profile_dir)

    # 1. Cửa sổ đang mở -> khóa chặt theo ĐÚNG tiến trình của cửa sổ đang mở
    if open_win is not None:
        win_info = get_window_process_browser_info(open_win)
        if win_info["found"] and not win_info["is_chromium"]:
            return {
                "mode": "native_open_window",
                "browser_exe": win_info["browser_exe"],
                "profile_directory": "",
                "user_data_dir": "",
                "shortcut_entry": candidate_entries[0] if candidate_entries else None,
            }

        if win_info["found"] and win_info["is_chromium"]:
            b_exe = win_info["browser_exe"]
            b_name = win_info["browser_name"]
            prof_dir = win_info["profile_directory"]
            user_data_dir = win_info["user_data_dir"]

            for sc in parsed_shortcuts:
                if sc["is_chromium"] and sc["browser_name"] == b_name:
                    if not prof_dir and sc["profile_directory"]:
                        prof_dir = sc["profile_directory"]
                    if not user_data_dir and sc["user_data_dir"]:
                        user_data_dir = sc["user_data_dir"]
                    if not b_exe and sc["browser_exe"]:
                        b_exe = sc["browser_exe"]
                    break

            if not prof_dir and hist_bname == b_name and hist_prof:
                prof_dir = hist_prof

            if not prof_dir:
                ud_override = Path(user_data_dir) if user_data_dir else None
                prof_dir = detect_logged_in_profile_from_local_state(b_exe or b_name, user_data_dir_override=ud_override)

            return {
                "mode": "chromium_app",
                "browser_exe": b_exe or find_browser_exe_by_key(b_name) or "",
                "profile_directory": prof_dir,
                "user_data_dir": user_data_dir,
                "shortcut_entry": candidate_entries[0] if candidate_entries else None,
            }

    # 2. Cửa sổ chưa mở -> ưu tiên shortcut cài sẵn trên máy
    for sc in parsed_shortcuts:
        if sc["is_chromium"] and sc["browser_exe"]:
            prof_dir = sc["profile_directory"]
            user_data_dir = sc["user_data_dir"]
            if not prof_dir and hist_bname == sc["browser_name"] and hist_prof:
                prof_dir = hist_prof
            if not prof_dir:
                ud_override = Path(user_data_dir) if user_data_dir else None
                prof_dir = detect_logged_in_profile_from_local_state(sc["browser_exe"], user_data_dir_override=ud_override)
            return {
                "mode": "chromium_app",
                "browser_exe": sc["browser_exe"],
                "profile_directory": prof_dir,
                "user_data_dir": user_data_dir,
                "shortcut_entry": sc["entry"],
            }
        elif not sc["is_chromium"] and sc["entry"]:
            return {
                "mode": "native_shortcut",
                "browser_exe": sc["browser_exe"],
                "profile_directory": "",
                "user_data_dir": "",
                "shortcut_entry": sc["entry"],
            }

    # 3. Dự phòng theo trình duyệt/hồ sơ có lịch sử YouTube trên máy
    if hist_bname:
        hist_exe = find_browser_exe_by_key(hist_bname)
        if hist_exe:
            return {
                "mode": "chromium_app",
                "browser_exe": hist_exe,
                "profile_directory": hist_prof or detect_logged_in_profile_from_local_state(hist_exe),
                "user_data_dir": "",
                "shortcut_entry": None,
            }

    # 4. Dự phòng cuối cùng: trình duyệt mặc định của Windows + hồ sơ đã đăng nhập trong Local State
    default_exe = detect_windows_default_chromium_exe() or ""
    default_prof = detect_logged_in_profile_from_local_state(default_exe) if default_exe else ""
    return {
        "mode": "default_browser",
        "browser_exe": default_exe,
        "profile_directory": default_prof,
        "user_data_dir": "",
        "shortcut_entry": None,
    }


def build_chromium_app_launch_args(
    browser_exe: str,
    url: str,
    profile_directory: str = "",
    user_data_dir: str = "",
    app_mode: bool = True,
    window_pos: Optional[Tuple[int, int]] = None,
    window_size: Optional[Tuple[int, int]] = None,
    start_maximized: bool = False,
) -> List[str]:
    """Tạo danh sách tham số khởi chạy Chromium với đúng hồ sơ đã đăng nhập và đúng vị trí/màn hình cũ."""
    cmd = [browser_exe]
    if user_data_dir:
        cmd.append(f"--user-data-dir={user_data_dir}")
    if profile_directory:
        cmd.append(f"--profile-directory={profile_directory}")
    if window_pos is not None:
        cmd.append(f"--window-position={int(window_pos[0])},{int(window_pos[1])}")
    if window_size is not None and not start_maximized:
        w = max(320, int(window_size[0]))
        h = max(240, int(window_size[1]))
        cmd.append(f"--window-size={w},{h}")
    if start_maximized:
        cmd.append("--start-maximized")
    if app_mode:
        cmd.append(f"--app={url}")
    else:
        cmd.append(url)
    return cmd
