from dataclasses import dataclass


@dataclass
class RamData():
    pass # TODO

    def to_csv_header(self) -> str:
        return "" # TODO

    def to_csv(self) -> str:
        return "" # TODO


class Ram():
    def open(self, process_id: int) -> None:
        pass # TODO

    def get_data(self) -> RamData:
        return RamData() # TODO

    def close(self) -> None:
        pass # TODO
