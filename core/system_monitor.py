"""Thu thập chỉ số sử dụng và nhiệt độ phần cứng (CPU, RAM, GPU) trên Windows không chặn giao diện.
Hỗ trợ đa nguồn:
- CPU usage & RAM usage/GB: psutil (tức thì).
- GPU usage, VRAM & nhiệt độ GPU: nvidia-smi (tích hợp sẵn trên driver NVIDIA), dự phòng LibreHardwareMonitor/OpenHardwareMonitor WMI.
- Nhiệt độ CPU & RAM: psutil.sensors_temperatures(), LibreHardwareMonitor/OpenHardwareMonitor WMI, dự phòng Windows ACPI Thermal Zone.
"""

import json
import os
import shutil
import subprocess
import time
from typing import Any, Dict, Optional, Tuple

import psutil

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def parse_nvidia_smi_csv(stdout: str) -> Optional[Dict[str, Any]]:
    """Phân tích đầu ra CSV của nvidia-smi: name, util%, tempC, memUsedMB, memTotalMB."""
    line = (stdout or "").strip().splitlines()
    if not line:
        return None
    parts = [p.strip() for p in line[0].split(",")]
    if len(parts) < 5:
        return None

    def _to_float(val: str) -> Optional[float]:
        try:
            cleaned = val.strip()
            if not cleaned or cleaned.lower() in {"n/a", "[n/a]", "[not supported]"}:
                return None
            return float(cleaned)
        except ValueError:
            return None

    name = parts[0]
    util = _to_float(parts[1])
    temp = _to_float(parts[2])
    mem_used = _to_float(parts[3])
    mem_total = _to_float(parts[4])
    return {
        "name": name,
        "usage": int(round(util)) if util is not None else None,
        "temp": int(round(temp)) if temp is not None else None,
        "vram_used_gb": round(mem_used / 1024.0, 1) if mem_used is not None else None,
        "vram_total_gb": round(mem_total / 1024.0, 1) if mem_total is not None else None,
    }


def kelvin_tenths_to_celsius(raw_val: float) -> Optional[int]:
    """Chuyển đổi giá trị MSAcpi_ThermalZoneTemperature (1/10 độ Kelvin) sang độ C."""
    try:
        c = (float(raw_val) / 10.0) - 273.15
        if 10.0 <= c <= 125.0:
            return int(round(c))
    except (TypeError, ValueError):
        pass
    return None


def parse_lhm_sensors_json(raw_json: str) -> Dict[str, Optional[int]]:
    """Trích xuất nhiệt độ CPU/RAM/GPU và tải GPU từ WMI LibreHardwareMonitor / OpenHardwareMonitor."""
    result: Dict[str, Optional[int]] = {
        "cpu_temp": None,
        "ram_temp": None,
        "gpu_temp": None,
        "gpu_usage": None,
    }
    if not raw_json or not raw_json.strip():
        return result
    try:
        rows = json.loads(raw_json.strip())
    except json.JSONDecodeError:
        return result
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return result

    for row in rows:
        if not isinstance(row, dict):
            continue
        stype = str(row.get("SensorType", "")).lower()
        name = str(row.get("Name", "")).lower()
        parent = str(row.get("Parent", "")).lower()
        try:
            val = float(row.get("Value"))
        except (TypeError, ValueError):
            continue

        if stype == "temperature" and 10.0 <= val <= 125.0:
            ival = int(round(val))
            if ("cpu" in parent or "cpu" in name or "package" in name or "tctl" in name) and result["cpu_temp"] is None:
                result["cpu_temp"] = ival
            elif ("ram" in parent or "memory" in parent or "dimm" in name or "memory" in name) and result["ram_temp"] is None:
                result["ram_temp"] = ival
            elif ("gpu" in parent or "gpu" in name) and result["gpu_temp"] is None:
                result["gpu_temp"] = ival
        elif stype == "load" and 0.0 <= val <= 100.0:
            if ("gpu" in parent or "gpu core" in name) and result["gpu_usage"] is None:
                result["gpu_usage"] = int(round(val))
    return result


class SystemHardwareMonitor:
    """Bộ đo hiệu năng & nhiệt độ phần cứng tối ưu cho Windows Desktop."""

    def __init__(self) -> None:
        self._nvidia_smi_path: Optional[str] = self._locate_nvidia_smi()
        self._lhm_available: Optional[bool] = None  # None = chưa dò, False = không cài
        self._acpi_available: Optional[bool] = None
        self._last_wmi_poll: float = 0.0
        self._last_gpu_poll: float = 0.0
        self._cached_nv: Optional[Dict[str, Any]] = None
        self._cached_wmi: Dict[str, Optional[int]] = {
            "cpu_temp": None,
            "ram_temp": None,
            "gpu_temp": None,
            "gpu_usage": None,
        }
        self._cached_gpu_name: str = ""

    @staticmethod
    def _locate_nvidia_smi() -> Optional[str]:
        found = shutil.which("nvidia-smi")
        if found:
            return found
        if os.name == "nt":
            for cand in (
                r"C:\Windows\System32\nvidia-smi.exe",
                r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
            ):
                if os.path.exists(cand):
                    return cand
        return None

    def _query_nvidia_smi(self) -> Optional[Dict[str, Any]]:
        if not self._nvidia_smi_path:
            return None
        try:
            proc = subprocess.run(
                [
                    self._nvidia_smi_path,
                    "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
                creationflags=CREATE_NO_WINDOW,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parsed = parse_nvidia_smi_csv(proc.stdout)
                if parsed and parsed.get("name"):
                    self._cached_gpu_name = parsed["name"]
                return parsed
        except Exception:
            pass
        return None

    def _query_psutil_temps(self) -> Tuple[Optional[int], Optional[int]]:
        cpu_temp: Optional[int] = None
        gpu_temp: Optional[int] = None
        if not hasattr(psutil, "sensors_temperatures"):
            return cpu_temp, gpu_temp
        try:
            temps = psutil.sensors_temperatures() or {}
            for chip, entries in temps.items():
                clow = chip.lower()
                for e in entries:
                    cur = getattr(e, "current", None)
                    if cur is None or not (10.0 <= cur <= 125.0):
                        continue
                    label = (getattr(e, "label", "") or "").lower()
                    if cpu_temp is None and any(k in clow or k in label for k in ("core", "cpu", "package", "k10temp", "tctl", "acpi")):
                        cpu_temp = int(round(cur))
                    elif gpu_temp is None and any(k in clow or k in label for k in ("gpu", "nvidia", "amdgpu", "radeon")):
                        gpu_temp = int(round(cur))
        except Exception:
            pass
        return cpu_temp, gpu_temp

    def _poll_windows_wmi_sensors(self) -> Dict[str, Optional[int]]:
        """Thăm dò nhiệt độ qua LibreHardwareMonitor / OpenHardwareMonitor hoặc ACPI ThermalZone (cập nhật mỗi 6 giây)."""
        now = time.time()
        if now - self._last_wmi_poll < 18.0:
            return self._cached_wmi
        self._last_wmi_poll = now

        if os.name != "nt":
            return self._cached_wmi

        # 1. Thử LibreHardwareMonitor / OpenHardwareMonitor WMI (cung cấp CPU, RAM, GPU temp chính xác nhất trên PC Windows)
        if self._lhm_available is not False:
            ps_lhm = (
                "$ns = $null; "
                "foreach ($n in @('root/LibreHardwareMonitor','root/OpenHardwareMonitor')) { "
                "  try { $s = Get-CimInstance -Namespace $n -ClassName Sensor -ErrorAction Stop | "
                "    Where-Object { $_.SensorType -eq 'Temperature' -or $_.SensorType -eq 'Load' } | "
                "    Select-Object Name, SensorType, Value, Parent; "
                "    if ($s) { $s | ConvertTo-Json -Compress; exit 0 } "
                "  } catch {} "
                "}"
            )
            try:
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps_lhm],
                    capture_output=True,
                    text=True,
                    timeout=3.5,
                    creationflags=CREATE_NO_WINDOW,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    self._lhm_available = True
                    self._cached_wmi = parse_lhm_sensors_json(proc.stdout)
                    return self._cached_wmi
                elif self._lhm_available is None:
                    self._lhm_available = False
            except Exception:
                if self._lhm_available is None:
                    self._lhm_available = False

        # 2. Dự phòng Windows ACPI Thermal Zone cho nhiệt độ CPU nếu không chạy LHM/OHM
        if self._acpi_available is not False and self._cached_wmi.get("cpu_temp") is None:
            ps_acpi = (
                "try { "
                "$t = (Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction Stop | "
                "Select-Object -First 1 -ExpandProperty CurrentTemperature); "
                "if ($t) { Write-Output $t } "
                "} catch {}"
            )
            try:
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps_acpi],
                    capture_output=True,
                    text=True,
                    timeout=2.5,
                    creationflags=CREATE_NO_WINDOW,
                )
                out = (proc.stdout or "").strip()
                if out:
                    val = kelvin_tenths_to_celsius(float(out.splitlines()[0]))
                    if val is not None:
                        self._acpi_available = True
                        self._cached_wmi["cpu_temp"] = val
                elif self._acpi_available is None:
                    self._acpi_available = False
            except Exception:
                if self._acpi_available is None:
                    self._acpi_available = False

        return self._cached_wmi

    def get_snapshot(self, quick: bool = False, include_gpu_temp: bool = True) -> Dict[str, Any]:
        """Lấy ảnh chụp thông số CPU, RAM, GPU không chặn luồng và tối ưu tần suất gọi cảm biến."""
        cpu_pct = int(round(psutil.cpu_percent(interval=None)))
        vm = psutil.virtual_memory()
        ram_pct = int(round(vm.percent))
        ram_used_gb = round(getattr(vm, "used", 0) / (1024 ** 3), 1) if hasattr(vm, "used") else 0.0
        ram_total_gb = round(getattr(vm, "total", 0) / (1024 ** 3), 1) if hasattr(vm, "total") else 0.0

        cpu_temp, gpu_temp = self._query_psutil_temps()
        ram_temp: Optional[int] = None
        gpu_pct: Optional[int] = None
        gpu_name = self._cached_gpu_name
        vram_used_gb: Optional[float] = None
        vram_total_gb: Optional[float] = None

        if not quick and include_gpu_temp:
            now = time.time()
            if now - self._last_gpu_poll >= 6.0:
                self._last_gpu_poll = now
                self._cached_nv = self._query_nvidia_smi()
            nv = self._cached_nv
            if nv:
                gpu_name = nv.get("name") or gpu_name
                gpu_pct = nv.get("usage")
                if nv.get("temp") is not None:
                    gpu_temp = nv.get("temp")
                vram_used_gb = nv.get("vram_used_gb")
                vram_total_gb = nv.get("vram_total_gb")

            wmi_vals = self._poll_windows_wmi_sensors()
            if cpu_temp is None and wmi_vals.get("cpu_temp") is not None:
                cpu_temp = wmi_vals["cpu_temp"]
            if ram_temp is None and wmi_vals.get("ram_temp") is not None:
                ram_temp = wmi_vals["ram_temp"]
            if gpu_temp is None and wmi_vals.get("gpu_temp") is not None:
                gpu_temp = wmi_vals["gpu_temp"]
            if gpu_pct is None and wmi_vals.get("gpu_usage") is not None:
                gpu_pct = wmi_vals["gpu_usage"]

        # Rút gọn tên GPU hiển thị cho gọn gàng (vd: "NVIDIA GeForce RTX 5060" -> "RTX 5060")
        short_gpu = gpu_name.replace("NVIDIA GeForce ", "").replace("AMD Radeon ", "").strip() if gpu_name else "GPU"

        return {
            "cpu": cpu_pct,
            "cpu_temp": cpu_temp,
            "ram": ram_pct,
            "ram_used_gb": ram_used_gb,
            "ram_total_gb": ram_total_gb,
            "ram_temp": ram_temp,
            "gpu": gpu_pct,
            "gpu_temp": gpu_temp,
            "gpu_name": short_gpu,
            "vram_used_gb": vram_used_gb,
            "vram_total_gb": vram_total_gb,
        }
