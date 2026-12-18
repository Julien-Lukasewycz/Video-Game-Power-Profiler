import ctypes
from ctypes import Array, wintypes
from dataclasses import dataclass
from typing import Any

from LibreHardwareMonitor.Hardware import SensorType
from video_game_power_profiler.utils.process_tracer import ProcessTracer


@dataclass
class CpuData():
    cpu_power_total: float
    cpu_power_cores: list[float]
    cpu_power_misc: float
    cpu_utilization_total: float
    cpu_utilization_cores: list[float]
    cpu_utilization_misc: float
    cpu_process_utilization_total: float
    cpu_process_utilization_cores: list[float]
    cpu_process_utilization_misc: float
    cpu_process_power_total: float
    cpu_process_power_cores: list[float]
    cpu_process_power_misc: float
    cpu_temperature_total: float

    def __init__(self, cpu_power_total: float, cpu_power_cores: list[float], cpu_power_misc: float, cpu_utilization_total: float, cpu_utilization_cores: list[float], cpu_utilization_misc: float, cpu_process_utilization_total: float, cpu_process_utilization_cores: list[float], cpu_process_utilization_misc: float, cpu_process_power_total: float, cpu_process_power_cores: list[float], cpu_process_power_misc: float, cpu_temperature_total: float) -> None:
        self.cpu_power_total = cpu_power_total
        self.cpu_power_cores = cpu_power_cores
        self.cpu_power_misc = cpu_power_misc
        self.cpu_utilization_total = cpu_utilization_total
        self.cpu_utilization_cores = cpu_utilization_cores
        self.cpu_utilization_misc = cpu_utilization_misc
        self.cpu_process_utilization_total = cpu_process_utilization_total
        self.cpu_process_utilization_cores = cpu_process_utilization_cores
        self.cpu_process_utilization_misc = cpu_process_utilization_misc
        self.cpu_process_power_total = cpu_process_power_total
        self.cpu_process_power_cores = cpu_process_power_cores
        self.cpu_process_power_misc = cpu_process_power_misc
        self.cpu_temperature_total = cpu_temperature_total

    def to_csv_header(self) -> str:
        return f"CPU Power Total;{";".join([f"CPU Power Core #{index}" for index in range(1, len(self.cpu_power_cores) + 1)])};CPU Power Misc;CPU Utilization Total;{";".join([f"CPU Utilization Core #{index}" for index in range(1, len(self.cpu_utilization_cores) + 1)])};CPU Utilization Misc;CPU Process Utilization Total;{";".join([f"CPU Process Utilization Core #{index}" for index in range(1, len(self.cpu_process_utilization_cores) + 1)])};CPU Process Utilization Misc;CPU Process Power Total;{";".join([f"CPU Process Power Core #{index}" for index in range(1, len(self.cpu_process_power_cores) + 1)])};CPU Process Power Misc;CPU Temperature Total"

    def to_csv(self) -> str:
        return f"{self.cpu_power_total:.3f};{";".join(f"{value:.3f}" for value in self.cpu_power_cores)};{self.cpu_power_misc:.3f};{self.cpu_utilization_total:.4f};{";".join(f"{value:.4f}" for value in self.cpu_utilization_cores)};{self.cpu_utilization_misc:.4f};{self.cpu_process_utilization_total:.4f};{";".join(f"{value:.4f}" for value in self.cpu_process_utilization_cores)};{self.cpu_process_utilization_misc:.4f};{self.cpu_process_power_total:.3f};{";".join(f"{value:.3f}" for value in self.cpu_process_power_cores)};{self.cpu_process_power_misc:.3f};{self.cpu_temperature_total:.2f}"


class Cpu():
    _cpu_hardware: Any # TODO type
    _cpu_times_cores: list[tuple[int, int, int]]
    _kernel32_dll: ctypes.WinDLL
    _nt_dll: ctypes.WinDLL
    _power_sensor_total: Any # TODO type
    _power_sensors_cores: list[Any] # TODO type
    _process_tracer: ProcessTracer
    _temperature_sensor_total: Any # TODO type

    def __init__(self, cpu_hardware: Any) -> None: # TODO type
        self._cpu_hardware = cpu_hardware
        self._cpu_hardware.Update()
        self._cpu_times_cores = []
        self._kernel32_dll = ctypes.WinDLL("kernel32")
        self._kernel32_dll.GetActiveProcessorCount.restype = wintypes.DWORD
        self._kernel32_dll.GetActiveProcessorCount.argtypes = [wintypes.WORD]
        self._kernel32_dll.GetActiveProcessorGroupCount.restype = wintypes.WORD
        self._nt_dll = ctypes.WinDLL("ntdll")
        self._nt_dll.NtQuerySystemInformationEx.argtypes = [ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
        self._nt_dll.NtQuerySystemInformationEx.restype = ctypes.c_long
        self._power_sensor_total = next((sensor for sensor in self._cpu_hardware.Sensors if sensor.SensorType == SensorType.Power and sensor.Name.startswith("Package")))
        self._power_sensors_cores = [sensor for sensor in self._cpu_hardware.Sensors if sensor.SensorType == SensorType.Power and sensor.Name.startswith("Core")]
        self._process_tracer = ProcessTracer()
        self._temperature_sensor_total = next((sensor for sensor in self._cpu_hardware.Sensors if sensor.SensorType == SensorType.Temperature and sensor.Name.startswith("Core (Tctl/Tdie)")))

    def open(self, process_id: int) -> None:
        self._process_tracer.open(process_id)
        self._cpu_times_cores = self._get_cpu_times_cores()

    def get_data(self) -> CpuData:
        self._cpu_hardware.Update()
        cpu_power_total: float = self._power_sensor_total.Value
        cpu_power_cores: list[float] = [sensor.Value for sensor in self._power_sensors_cores]
        cpu_power_misc: float = cpu_power_total - sum(cpu_power_cores)
        cpu_times_cores: list[tuple[int, int, int]] = self._get_cpu_times_cores()
        cpu_utilization_cores: list[float] = []
        for index in range(0, len(cpu_times_cores), 2):
            total_time: int = 0
            idle_time: int = 0
            for (idle_time_old, kernel_time_old, user_time_old), (idle_time_new, kernel_time_new, user_time_new) in zip(self._cpu_times_cores[index:index + 2], cpu_times_cores[index:index + 2]):
                total_time += (kernel_time_new - kernel_time_old) + (user_time_new - user_time_old)
                idle_time += idle_time_new - idle_time_old
            cpu_utilization_cores.append(max(0, min(1, (total_time - idle_time) / total_time)) if total_time > 0 else 0)
        self._cpu_times_cores = cpu_times_cores
        cpu_utilization_total: float = sum(cpu_utilization_cores) / len(cpu_utilization_cores)
        cpu_utilization_misc: float = cpu_utilization_total
        cpu_process_utilization_cores: list[float] = list(map(min, self._process_tracer.get_cpu_process_utilization_cores(), cpu_utilization_cores))
        cpu_process_utilization_total: float = sum(cpu_process_utilization_cores) / len(cpu_process_utilization_cores)
        cpu_process_utilization_misc: float = cpu_process_utilization_total
        cpu_process_power_cores: list[float] = [cpu_power_cores[index] * (cpu_process_utilization_cores[index] / cpu_utilization_cores[index]) if cpu_utilization_cores[index] != 0 else 0 for index in range(0, len(cpu_power_cores))]
        cpu_process_power_misc: float = cpu_power_misc * (cpu_process_utilization_misc / cpu_utilization_misc) if cpu_utilization_misc != 0 else 0
        cpu_process_power_total: float = sum(cpu_process_power_cores) + cpu_process_power_misc
        cpu_temperature_total: float = self._temperature_sensor_total.Value
        cpu_data: CpuData = CpuData(cpu_power_total, cpu_power_cores, cpu_power_misc, cpu_utilization_total, cpu_utilization_cores, cpu_utilization_misc, cpu_process_utilization_total, cpu_process_utilization_cores, cpu_process_utilization_misc, cpu_process_power_total, cpu_process_power_cores, cpu_process_power_misc, cpu_temperature_total)
        return cpu_data

    def close(self) -> None:
        self._process_tracer.close()

    def _get_cpu_times_cores(self) -> list[tuple[int, int, int]]:
        cpu_times_cores: list[tuple[int, int, int]] = []
        for group in range(0, self._kernel32_dll.GetActiveProcessorGroupCount()):
            processor_count: int = self._kernel32_dll.GetActiveProcessorCount(group)
            data: Array[_SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION] = (_SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION * processor_count)()
            group_number: ctypes.c_ushort = wintypes.USHORT(group)
            return_length: ctypes.c_ulong = wintypes.ULONG()
            self._nt_dll.NtQuerySystemInformationEx(8, ctypes.byref(group_number), ctypes.sizeof(group_number), data, ctypes.sizeof(data), ctypes.byref(return_length))
            cpu_times_cores.extend((entry.IdleTime, entry.KernelTime, entry.UserTime) for entry in data)
        return cpu_times_cores


class _SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("IdleTime", ctypes.c_longlong),
        ("KernelTime", ctypes.c_longlong),
        ("UserTime", ctypes.c_longlong),
        ("DpcTime", ctypes.c_longlong),
        ("InterruptTime", ctypes.c_longlong),
        ("InterruptCount", wintypes.ULONG),
    ]
