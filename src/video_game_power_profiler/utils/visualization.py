import os
from pathlib import Path
from pandas import DataFrame, read_csv


def create_visualizations(working_directory_path: str, csv_file_path: str) -> None:
    directory_path: str = f"{working_directory_path}Visualization/{Path(csv_file_path).stem}/"
    os.makedirs(directory_path, exist_ok=True)
    data_frame: DataFrame = read_csv(csv_file_path, sep=";")
    _create_visualization_cpu_power(directory_path, data_frame)
    _create_visualization_gpu_power(directory_path, data_frame)
    _create_visualization_frame_time(directory_path, data_frame)
    _create_visualization_frames_per_watt(directory_path, data_frame)

def _create_visualization_cpu_power(directory_path: str, data_frame: DataFrame) -> None:
    pass # TODO

def _create_visualization_gpu_power(directory_path: str, data_frame: DataFrame) -> None:
    pass # TODO

def _create_visualization_frame_time(directory_path: str, data_frame: DataFrame) -> None:
    pass # TODO

def _create_visualization_frames_per_watt(directory_path: str, data_frame: DataFrame) -> None:
    pass # TODO
