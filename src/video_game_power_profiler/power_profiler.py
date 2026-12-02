from dataclasses import dataclass
from io import TextIOWrapper
import os
from threading import Thread
import time
from typing import Any
import clr

from video_game_power_profiler.sensors.cpu import Cpu, CpuData
from video_game_power_profiler.sensors.gpu import Gpu, GpuData
from video_game_power_profiler.sensors.video_game import VideoGame, VideoGameData

clr.AddReference("LibreHardwareMonitorLib")
from LibreHardwareMonitor.Hardware import Computer, HardwareType


@dataclass
class PowerProfilerConfiguration():
    working_directory_path: str
    presentmon_service_path: str
    presentmon_service_dll_path: str
    polling_rate: int

    def __init__(self, working_directory_path: str, presentmon_service_path: str, presentmon_service_dll_path: str, polling_rate: int) -> None:
        self.working_directory_path = working_directory_path
        self.presentmon_service_path = presentmon_service_path
        self.presentmon_service_dll_path = presentmon_service_dll_path
        self.polling_rate = polling_rate


@dataclass
class ProfilerData():
    cpu_data: CpuData
    gpu_data: GpuData
    video_game_data: VideoGameData

    def __init__(self, cpu_data: CpuData, gpu_data: GpuData, video_game_data: VideoGameData) -> None:
        self.cpu_data = cpu_data
        self.gpu_data = gpu_data
        self.video_game_data = video_game_data

    def to_csv(self) -> str:
        return f"{self.cpu_data.to_csv()};{self.gpu_data.to_csv()};{self.video_game_data.to_csv()}"


class PowerProfiler():
    __computer: Any = Computer() # TODO type
    __computer.IsCpuEnabled = True
    __computer.IsGpuEnabled = True
    __computer.IsMemoryEnabled = True
    __computer.IsStorageEnabled = True
    __configuration: PowerProfilerConfiguration
    __output_file: TextIOWrapper
    __profiling_thread: Thread
    __profiling_thread_kill_flag: bool = True

    def __init__(self, configuration: PowerProfilerConfiguration) -> None:
        self.__configuration = configuration

    def start_profiling(self, process_id: int, file_name: str) -> None:
        self.__computer.Open()
        os.makedirs(f"{self.__configuration.working_directory_path}Data/", exist_ok=True)
        self.__output_file = open(f"{self.__configuration.working_directory_path}Data/{file_name}.csv", "w")
        cpu_hardware: Any = next((hardware for hardware in self.__computer.Hardware if hardware.HardwareType == HardwareType.Cpu)) # TODO type
        cpu = Cpu(process_id, cpu_hardware)
        gpu_hardware: Any = next((hardware for hardware in self.__computer.Hardware if hardware.HardwareType == HardwareType.GpuNvidia)) # TODO type
        gpu = Gpu(process_id, gpu_hardware)
        video_game = VideoGame(process_id, self.__configuration.presentmon_service_path, self.__configuration.presentmon_service_dll_path)
        self.__profiling_thread_kill_flag = False
        self.__profiling_thread = Thread(target=self.__profile, args=(cpu, gpu, video_game))
        self.__profiling_thread.start()

    def __profile(self, cpu: Cpu, gpu: Gpu, video_game: VideoGame) -> None:
        while(not(self.__profiling_thread_kill_flag)):
            profiler_data: ProfilerData = ProfilerData(cpu.get_data(), gpu.get_data(), video_game.get_data())
            self.__output_file.write(f"{profiler_data.to_csv()}\n")
            time.sleep(1 / self.__configuration.polling_rate) # TODO optimize timing

    def stop_profiling(self) -> None:
        self.__profiling_thread_kill_flag = True
        self.__profiling_thread.join()
        self.__output_file.close()
        self.__computer.Close()
