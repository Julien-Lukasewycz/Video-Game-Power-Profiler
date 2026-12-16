from dataclasses import dataclass
from datetime import datetime
from io import TextIOWrapper
import os
from subprocess import Popen
from threading import Thread
from time import perf_counter, sleep
from typing import Any

from video_game_power_profiler.sensors.cpu import Cpu, CpuData
from video_game_power_profiler.sensors.disk import Disk, DiskData
from video_game_power_profiler.sensors.gpu import Gpu, GpuData
from video_game_power_profiler.sensors.ram import Ram, RamData
from video_game_power_profiler.sensors.video_game import VideoGame, VideoGameData
from video_game_power_profiler.utils.visualization import create_visualizations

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
    timestamp: datetime
    cpu_data: CpuData
    disk_data: DiskData
    gpu_data: GpuData
    ram_data: RamData
    video_game_data: VideoGameData
    misc_data: MiscData

    def __init__(self, cpu_data: CpuData, disk_data: DiskData, gpu_data: GpuData, ram_data: RamData, video_game_data: VideoGameData, misc_data: MiscData) -> None:
        self.timestamp = datetime.now()
        self.cpu_data = cpu_data
        self.disk_data = disk_data
        self.gpu_data = gpu_data
        self.ram_data = ram_data
        self.video_game_data = video_game_data
        self.misc_data = misc_data

    def to_csv_header(self) -> str:
        return f"Timestamp;{self.cpu_data.to_csv_header()};{self.disk_data.to_csv_header()};{self.gpu_data.to_csv_header()};{self.ram_data.to_csv_header()};{self.video_game_data.to_csv_header()};{self.misc_data.to_csv_header()}"

    def to_csv(self) -> str:
        return f"{self.timestamp.strftime("%Y-%m-%d %H:%M:%S:%f")};{self.cpu_data.to_csv()};{self.disk_data.to_csv()};{self.gpu_data.to_csv()};{self.ram_data.to_csv()};{self.video_game_data.to_csv()};{self.misc_data.to_csv()}"


@dataclass
class MiscData():
    frames_per_watt_total: float
    frames_per_watt_cpu: float
    frames_per_watt_gpu: float

    def __init__(self, frames_per_watt_total: float, frames_per_watt_cpu: float, frames_per_watt_gpu: float) -> None:
        self.frames_per_watt_total = frames_per_watt_total
        self.frames_per_watt_cpu = frames_per_watt_cpu
        self.frames_per_watt_gpu = frames_per_watt_gpu

    def to_csv_header(self) -> str:
        return "Frames per Watt Total;Frames per Watt CPU;Frames per Watt GPU"

    def to_csv(self) -> str:
        return f"{self.frames_per_watt_total:.2f};{self.frames_per_watt_cpu:.2f};{self.frames_per_watt_gpu:.2f}"


class PowerProfiler():
    _computer: Any # TODO type
    _configuration: PowerProfilerConfiguration
    _cpu: Cpu
    _disk: Disk
    _gpu: Gpu
    _output_file: TextIOWrapper
    _presentmon_service: Popen[bytes]
    _profiling_thread: Thread
    _profiling_thread_kill_flag: bool
    _ram: Ram
    _video_game: VideoGame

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
        self._presentmon_service = Popen(["C:/Program Files/Intel/PresentMonSharedService/PresentMonService.exe"])
        os.makedirs(f"{self._configuration.working_directory_path}Data/", exist_ok=True)
        self._output_file = open(f"{self._configuration.working_directory_path}Data/{output_file_name}.csv", "w")
        cpu_hardware: Any = next((hardware for hardware in self._computer.Hardware if hardware.HardwareType == HardwareType.Cpu)) # TODO type
        self._cpu = Cpu(cpu_hardware)
        self._cpu.open(process_id)
        self._disk = Disk()
        self._disk.open(process_id)
        gpu_hardware: Any = next((hardware for hardware in self._computer.Hardware if hardware.HardwareType == HardwareType.GpuNvidia)) # TODO type
        self._gpu = Gpu(gpu_hardware)
        self._gpu.open(process_id)
        self._ram = Ram()
        self._ram.open(process_id)
        self._video_game = VideoGame()
        self._video_game.open(process_id)
        self._profiling_thread_kill_flag = False
        # TODO add delay to allow sensors to start working
        self._profiling_thread = Thread(target=self._profile, daemon=True)
        self._profiling_thread.start()

    def _profile(self) -> None:
        csv_header_written: bool = False
        next_poll_time: float = perf_counter()
        while(not(self._profiling_thread_kill_flag)):
            cpu_data: CpuData = self._cpu.get_data()
            disk_data: DiskData = self._disk.get_data()
            gpu_data: GpuData = self._gpu.get_data()
            ram_data: RamData = self._ram.get_data()
            video_game_data: VideoGameData = self._video_game.get_data()
            frames_per_watt_total: float = video_game_data.frames_per_second / (cpu_data.cpu_process_power_total + gpu_data.gpu_process_power_total) if (cpu_data.cpu_process_power_total + gpu_data.gpu_process_power_total) != 0 else 0 # TODO add other components
            frames_per_watt_cpu: float = video_game_data.frames_per_second / cpu_data.cpu_process_power_total if cpu_data.cpu_process_power_total != 0 else 0
            frames_per_watt_gpu: float = video_game_data.frames_per_second / gpu_data.gpu_process_power_total if gpu_data.gpu_process_power_total != 0 else 0
            misc_data: MiscData = MiscData(frames_per_watt_total, frames_per_watt_cpu, frames_per_watt_gpu)
            profiler_data: _ProfilerData = _ProfilerData(cpu_data, disk_data, gpu_data, ram_data, video_game_data, misc_data)
            if(not(csv_header_written)):
                self._output_file.write(f"{profiler_data.to_csv_header()}\n")
                csv_header_written = True
            self._output_file.write(f"{profiler_data.to_csv()}\n")
            next_poll_time += 1 / self._configuration.polling_rate # TODO divide by zero check
            sleep_time: float = next_poll_time - perf_counter()
            if(sleep_time > 0):
                sleep(sleep_time)
            else:
                next_poll_time = perf_counter()

    def stop_profiling(self) -> None:
        self._profiling_thread_kill_flag = True
        self._profiling_thread.join()
        self._cpu.close()
        self._disk.close()
        self._gpu.close()
        self._ram.close()
        self._video_game.close()
        self._output_file.close()
        self._presentmon_service.terminate()
        self._presentmon_service.wait()
        self._computer.Close()

    def visualize_data(self) -> None:
        create_visualizations(self._configuration.working_directory_path, self._output_file.name)
