"""Lập chỉ mục Shortcut (.lnk) trên máy tính và khớp mờ (Fuzzy Matching) tên phần mềm tiếng Anh."""

import difflib
import json
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class InstalledAppIndex:
    def __init__(self) -> None:
        self.entries: Dict[str, Tuple[str, str, str]] = {}
        self.refresh()

    def refresh(self) -> None:
        self.entries.clear()
        self._scan_shortcuts()
        self._scan_uwp_apps()

    def _register(self, display_name: str, target: str, kind: str, overwrite: bool = False) -> None:
        clean = display_name.strip()
        if not clean:
            return
        key = clean.lower()
        if any(bad in key for bad in ("uninstall", "gỡ cài đặt", "readme", "help", "documentation")):
            return
        if overwrite or key not in self.entries:
            self.entries[key] = (clean, target, kind)

    def _scan_shortcuts(self) -> None:
        shortcut_dirs: List[Path] = []
        user_profile = os.environ.get("USERPROFILE")
        public_dir = os.environ.get("PUBLIC")
        appdata = os.environ.get("APPDATA")
        programdata = os.environ.get("PROGRAMDATA")

        if user_profile:
            shortcut_dirs.append(Path(user_profile) / "Desktop")
            shortcut_dirs.append(Path(user_profile) / "OneDrive" / "Desktop")
        if public_dir:
            shortcut_dirs.append(Path(public_dir) / "Desktop")
        if appdata:
            shortcut_dirs.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
            shortcut_dirs.append(
                Path(appdata) / "Microsoft" / "Internet Explorer" / "Quick Launch" / "User Pinned" / "TaskBar"
            )
        if programdata:
            shortcut_dirs.append(Path(programdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")

        for folder in shortcut_dirs:
            if not folder.exists():
                continue
            try:
                for item in folder.rglob("*"):
                    if item.suffix.lower() in {".lnk", ".url", ".appref-ms"}:
                        self._register(item.stem, str(item), "shortcut", overwrite=False)
            except OSError:
                continue

    def _scan_uwp_apps(self) -> None:
        if os.name != "nt":
            return
        try:
            ps_cmd = (
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=6,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return
            raw = json.loads(proc.stdout.strip())
            if isinstance(raw, dict):
                raw = [raw]
            if isinstance(raw, list):
                for row in raw:
                    name = str(row.get("Name", "")).strip()
                    appid = str(row.get("AppID", "")).strip()
                    if name and appid:
                        self._register(name, appid, "uwp", overwrite=False)
        except Exception:
            pass

    def get_all_names(self) -> List[str]:
        return [disp for disp, _, _ in self.entries.values()]

    def find_best_match(self, query: str, fuzzy_cutoff: float = 0.74) -> Optional[Tuple[str, str, str]]:
        q = query.strip().strip(".,!?\"'").lower()
        if not q:
            return None

        if q in self.entries:
            return self.entries[q]

        starts = [val for k, val in self.entries.items() if k.startswith(q)]
        if starts:
            starts.sort(key=lambda item: len(item[0]))
            return starts[0]

        if len(q) >= 3:
            contains = [val for k, val in self.entries.items() if q in k]
            if contains:
                contains.sort(key=lambda item: len(item[0]))
                return contains[0]

        if len(q) >= 4 and self.entries:
            keys = list(self.entries.keys())
            close = difflib.get_close_matches(q, keys, n=1, cutoff=fuzzy_cutoff)
            if close:
                return self.entries[close[0]]

        return None

    def normalize_spoken_app_name(self, spoken_target: str, extra_vocab: Optional[List[str]] = None) -> str:
        clean = spoken_target.strip().strip(".,!?\"'")
        if not clean:
            return clean

        matched = self.find_best_match(clean, fuzzy_cutoff=0.72)
        if matched is not None:
            return matched[0]

        if extra_vocab and len(clean) >= 4:
            lower_map = {v.lower(): v for v in extra_vocab if v.strip()}
            close = difflib.get_close_matches(clean.lower(), list(lower_map.keys()), n=1, cutoff=0.75)
            if close:
                return lower_map[close[0]]

        return clean
