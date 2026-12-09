from dataclasses import dataclass
from typing import Any
from nvitop.api import Device, GpuProcess, NaType, PhysicalDevice

from LibreHardwareMonitor.Hardware import SensorType


@dataclass
class GpuData():
    gpu_power_total: float
    gpu_utilization_total: int
    process_utilization_total: float
    process_power_total: float

    def __init__(self, gpu_power_total: float, gpu_utilization_total: int, process_utilization_total: float, process_power_total: float) -> None:
        self.gpu_power_total = gpu_power_total
        self.gpu_utilization_total = gpu_utilization_total
        self.process_utilization_total = process_utilization_total
        self.process_power_total = process_power_total

    def to_csv(self) -> str:
        return f"{self.gpu_power_total};{self.gpu_utilization_total};{self.process_utilization_total};{self.process_power_total}"


class Gpu():
    _gpu_hardware: Any # TODO type
    _power_sensor_total: Any # TODO type
    _gpu_device: PhysicalDevice
    _process: GpuProcess

    def __init__(self, gpu_hardware: Any) -> None: # TODO type
        self._gpu_hardware = gpu_hardware
        self._gpu_hardware.Update()
        self._power_sensor_total = next((sensor for sensor in self._gpu_hardware.Sensors if sensor.SensorType == SensorType.Power and sensor.Name.startswith("GPU Package")))
        self._gpu_device = Device.all()[0]

    def open(self, process_id: int) -> None:
        self._process = self._gpu_device.processes().get(process_id) # type: ignore # TODO

    def get_data(self) -> GpuData:
        self._gpu_hardware.Update()
        gpu_power_total: float = self._power_sensor_total.Value
        gpu_utilization_total: int | NaType = self._gpu_device.gpu_utilization()
        if type(gpu_utilization_total) == NaType:
            gpu_utilization_total = 0
        self._process.update_gpu_status()
        process_utilization_total: int | NaType = self._process.gpu_sm_utilization()
        if type(process_utilization_total) == NaType:
            process_utilization_total = 0
        process_power_total: float = gpu_power_total if gpu_utilization_total <= process_utilization_total else gpu_power_total * ((process_utilization_total * 0.01) / (gpu_utilization_total * 0.01))
        gpu_data: GpuData = GpuData(gpu_power_total, gpu_utilization_total, process_utilization_total, process_power_total)
        return gpu_data

    def close(self) -> None:
        pass # TODO
