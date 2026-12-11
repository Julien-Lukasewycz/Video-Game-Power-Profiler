from dataclasses import dataclass


@dataclass
class DiskData():
    pass # TODO

    def to_csv_header(self) -> str:
        return "" # TODO

    def to_csv(self) -> str:
        return "" # TODO


class Disk():
    def open(self, process_id: int) -> None:
        pass # TODO
    
    def get_data(self) -> DiskData:
        return DiskData() # TODO

    def close(self) -> None:
        pass # TODO
