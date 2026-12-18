from dataclasses import dataclass
from typing import Any

from LibreHardwareMonitor.Hardware import SensorType
from video_game_power_profiler.utils.gpu_process_tracer import GpuProcessTracer


@dataclass
class GpuData():
    gpu_power_total: float
    gpu_utilization_total: float
    gpu_process_utilization_total: float
    gpu_process_power_total: float
    gpu_temperature_total: float

    def __init__(self, gpu_power_total: float, gpu_utilization_total: float, gpu_process_utilization_total: float, gpu_process_power_total: float, gpu_temperature_total: float) -> None:
        self.gpu_power_total = gpu_power_total
        self.gpu_utilization_total = gpu_utilization_total
        self.gpu_process_utilization_total = gpu_process_utilization_total
        self.gpu_process_power_total = gpu_process_power_total
        self.gpu_temperature_total = gpu_temperature_total

    def to_csv_header(self) -> str:
        return "GPU Power Total;GPU Utilization Total;GPU Process Utilization Total;GPU Process Power Total;GPU Temperature Total"

    def to_csv(self) -> str:
        return f"{self.gpu_power_total:.3f};{self.gpu_utilization_total:.4f};{self.gpu_process_utilization_total:.4f};{self.gpu_process_power_total:.3f};{self.gpu_temperature_total:.2f}"


class Gpu():
    _gpu_hardware: Any # TODO type
    _gpu_process_tracer: GpuProcessTracer
    _power_sensor_total: Any # TODO type
    _temperature_sensor_total: Any # TODO type

    def __init__(self, gpu_hardware: Any) -> None: # TODO type
        self._gpu_hardware = gpu_hardware
        self._gpu_hardware.Update()
        self._gpu_process_tracer = GpuProcessTracer()
        self._power_sensor_total = next((sensor for sensor in self._gpu_hardware.Sensors if sensor.SensorType == SensorType.Power and sensor.Name.startswith("GPU Package")))
        self._temperature_sensor_total = next((sensor for sensor in self._gpu_hardware.Sensors if sensor.SensorType == SensorType.Temperature and sensor.Name.startswith("GPU Core")))

    def open(self, process_id: int) -> None:
        self._gpu_process_tracer.open(process_id)

    def get_data(self) -> GpuData:
        self._gpu_hardware.Update()
        gpu_power_total: float = self._power_sensor_total.Value
        gpu_utilization_total, gpu_process_utilization_total = self._gpu_process_tracer.get_gpu_utilization()
        gpu_process_power_total: float = gpu_power_total * (gpu_process_utilization_total / gpu_utilization_total) if gpu_utilization_total != 0 else 0
        gpu_temperature_total: float = self._temperature_sensor_total.Value
        gpu_data: GpuData = GpuData(gpu_power_total, gpu_utilization_total, gpu_process_utilization_total, gpu_process_power_total, gpu_temperature_total)
        return gpu_data

    def close(self) -> None:
        self._gpu_process_tracer.close()
