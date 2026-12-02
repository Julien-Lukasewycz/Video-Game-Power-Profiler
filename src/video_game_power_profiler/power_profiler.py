from dataclasses import dataclass
from io import TextIOWrapper
import os
from subprocess import Popen
from threading import Thread
import time
from typing import Any

from video_game_power_profiler.sensors.cpu import Cpu, CpuData
from video_game_power_profiler.sensors.gpu import Gpu, GpuData
from video_game_power_profiler.sensors.video_game import VideoGame, VideoGameData

from LibreHardwareMonitor.Hardware import Computer, HardwareType


@dataclass
class PowerProfilerConfiguration():
    polling_rate: int
    working_directory_path: str

    def __init__(self, polling_rate: int, working_directory_path: str) -> None:
        self.polling_rate = polling_rate
        self.working_directory_path = working_directory_path


@dataclass
class _ProfilerData():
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
    _computer: Any # TODO type
    _configuration: PowerProfilerConfiguration
    _output_file: TextIOWrapper
    _presentmon_service: Popen[bytes]
    _profiling_thread: Thread
    _profiling_thread_kill_flag: bool

    def __init__(self, configuration: PowerProfilerConfiguration) -> None:
        self._computer = Computer()
        self._computer.IsCpuEnabled = True
        self._computer.IsGpuEnabled = True
        self._computer.IsMemoryEnabled = True
        self._computer.IsStorageEnabled = True
        self._configuration = configuration
        self._profiling_thread_kill_flag = True

    def start_profiling(self, process_id: int, output_file_name: str) -> None:
        self._computer.Open()
        os.makedirs(f"{self._configuration.working_directory_path}Data/", exist_ok=True)
        self._output_file = open(f"{self._configuration.working_directory_path}Data/{output_file_name}.csv", "w")
        cpu_hardware: Any = next((hardware for hardware in self._computer.Hardware if hardware.HardwareType == HardwareType.Cpu)) # TODO type
        cpu = Cpu(process_id, cpu_hardware)
        gpu_hardware: Any = next((hardware for hardware in self._computer.Hardware if hardware.HardwareType == HardwareType.GpuNvidia)) # TODO type
        gpu = Gpu(process_id, gpu_hardware)
        video_game = VideoGame(process_id)
        self._presentmon_service = Popen(["C:/Program Files/Intel/PresentMonSharedService/PresentMonService.exe"])
        self._profiling_thread_kill_flag = False
        self._profiling_thread = Thread(target=self._profile, args=(cpu, gpu, video_game))
        self._profiling_thread.start()

    def _profile(self, cpu: Cpu, gpu: Gpu, video_game: VideoGame) -> None:
        while(not(self._profiling_thread_kill_flag)):
            profiler_data: _ProfilerData = _ProfilerData(cpu.get_data(), gpu.get_data(), video_game.get_data())
            self._output_file.write(f"{profiler_data.to_csv()}\n")
            time.sleep(1 / self._configuration.polling_rate) # TODO optimize timing

    def stop_profiling(self) -> None:
        self._profiling_thread_kill_flag = True
        self._profiling_thread.join()
        self._presentmon_service.terminate()
        self._presentmon_service.wait()
        self._output_file.close()
        self._computer.Close()
