from dataclasses import dataclass
from typing import Any

from LibreHardwareMonitor.Hardware import SensorType


@dataclass
class CpuData():
    cpu_power_total: float
    cpu_power_cores: list[float]
    cpu_power_misc: float
    process_utilization_total: float
    process_utilization_cores: list[float]
    process_utilization_misc: float
    process_power_total: float
    process_power_cores: list[float]
    process_power_misc: float

    def __init__(self, cpu_power_total: float, cpu_power_cores: list[float], cpu_power_misc: float, process_utilization_total: float, process_utilization_cores: list[float], process_utilization_misc: float, process_power_total: float, process_power_cores: list[float], process_power_misc: float) -> None:
        self.cpu_power_total = cpu_power_total
        self.cpu_power_cores = cpu_power_cores
        self.cpu_power_misc = cpu_power_misc
        self.process_utilization_total = process_utilization_total
        self.process_utilization_cores = process_utilization_cores
        self.process_utilization_misc = process_utilization_misc
        self.process_power_total = process_power_total
        self.process_power_cores = process_power_cores
        self.process_power_misc = process_power_misc

    def to_csv(self) -> str:
        return f"{self.cpu_power_total};{";".join(list(map(str, self.cpu_power_cores)))};{self.cpu_power_misc};{self.process_utilization_total};{";".join(list(map(str, self.process_utilization_cores)))};{self.process_utilization_misc};{self.process_power_total};{";".join(list(map(str, self.process_power_cores)))};{self.process_power_misc}"


class Cpu():
    __cpu_hardware: Any # TODO type
    __power_sensor_total: Any # TODO type
    __power_sensors_cores: list[Any] # TODO type

    def __init__(self, process_id: int, cpu_hardware: Any) -> None: # TODO type
        self.__cpu_hardware = cpu_hardware
        self.__cpu_hardware.Update()
        self.__power_sensor_total = next((sensor for sensor in self.__cpu_hardware.Sensors if sensor.SensorType == SensorType.Power and sensor.Name.startswith("Package")))
        self.__power_sensors_cores = [sensor for sensor in self.__cpu_hardware.Sensors if sensor.SensorType == SensorType.Power and sensor.Name.startswith("Core")]

    def get_data(self) -> CpuData:
        self.__cpu_hardware.Update()
        cpu_power_total: float = self.__power_sensor_total.Value
        cpu_power_cores: list[float] = [sensor.Value for sensor in self.__power_sensors_cores]
        cpu_power_misc: float = cpu_power_total - sum(cpu_power_cores)
        cpu_data: CpuData = CpuData(cpu_power_total, cpu_power_cores, cpu_power_misc)
        return cpu_data
