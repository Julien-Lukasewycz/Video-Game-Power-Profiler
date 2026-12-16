import ctypes
from dataclasses import dataclass
from threading import Lock, Thread
from time import perf_counter, sleep


@dataclass
class VideoGameData():
    frame_time: float
    frames_per_second: int

    def __init__(self, frame_time: float, frames_per_second: int) -> None:
        self.frame_time = frame_time
        self.frames_per_second = frames_per_second

    def to_csv_header(self) -> str:
        return "Frame Time;Frames per Second"

    def to_csv(self) -> str:
        return f"{self.frame_time:.5f};{self.frames_per_second:.2f}"


class VideoGame():
    _presentmon_dll: ctypes.WinDLL
    _presentmon_query_elements: ctypes.Array[_PM_QUERY_ELEMENT]
    _presentmon_query: ctypes.c_void_p
    _presentmon_session: ctypes.c_void_p
    _presentmon_update_thread: Thread
    _presentmon_update_thread_kill_flag: bool
    _process_id: ctypes.c_uint32
    _video_game_data: VideoGameData
    _video_game_data_lock: Lock

    def __init__(self) -> None:
        self._presentmon_dll = ctypes.WinDLL("C:/Program Files/Intel/PresentMonSharedService/PresentMonAPI2.dll")
        self._presentmon_dll.pmOpenSession.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        self._presentmon_dll.pmOpenSession.restype = ctypes.c_int
        self._presentmon_dll.pmCloseSession.argtypes = [ctypes.c_void_p]
        self._presentmon_dll.pmCloseSession.restype = ctypes.c_int
        self._presentmon_dll.pmStartTrackingProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self._presentmon_dll.pmStartTrackingProcess.restype = ctypes.c_int
        self._presentmon_dll.pmStopTrackingProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self._presentmon_dll.pmStopTrackingProcess.restype = ctypes.c_int
        self._presentmon_dll.pmSetEtwFlushPeriod.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self._presentmon_dll.pmSetEtwFlushPeriod.restype = ctypes.c_int
        self._presentmon_dll.pmRegisterDynamicQuery.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(_PM_QUERY_ELEMENT), ctypes.c_uint64, ctypes.c_double, ctypes.c_double]
        self._presentmon_dll.pmRegisterDynamicQuery.restype = ctypes.c_int
        self._presentmon_dll.pmPollDynamicQuery.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint32)]
        self._presentmon_dll.pmPollDynamicQuery.restype = ctypes.c_int
        self._presentmon_dll.pmFreeDynamicQuery.argtypes = [ctypes.c_void_p]
        self._presentmon_dll.pmFreeDynamicQuery.restype = ctypes.c_int
        self._presentmon_query_elements = (_PM_QUERY_ELEMENT * 2)(
            _PM_QUERY_ELEMENT(
                metric=87,
                stat=12,
                deviceId=0,
                arrayIndex=0,
                dataOffset=0,
                dataSize=ctypes.sizeof(ctypes.c_double),
            ),
            _PM_QUERY_ELEMENT(
                metric=62,
                stat=12,
                deviceId=0,
                arrayIndex=0,
                dataOffset=ctypes.sizeof(ctypes.c_double),
                dataSize=ctypes.sizeof(ctypes.c_double),
            ),
        )
        self._presentmon_query = ctypes.c_void_p(None)
        self._presentmon_session = ctypes.c_void_p(None)
        self._presentmon_update_thread = Thread()
        self._presentmon_update_thread_kill_flag = True
        self._process_id = ctypes.c_uint32(0)
        self._video_game_data = VideoGameData(0, 0)
        self._video_game_data_lock = Lock()

    def open(self, process_id: int) -> None:
        self._process_id = ctypes.c_uint32(process_id)
        self._presentmon_dll.pmOpenSession(ctypes.byref(self._presentmon_session))
        self._presentmon_dll.pmSetEtwFlushPeriod(self._presentmon_session, ctypes.c_uint32(10)) # TODO check numbers
        self._presentmon_dll.pmStartTrackingProcess(self._presentmon_session, self._process_id)
        self._presentmon_dll.pmRegisterDynamicQuery(self._presentmon_session, ctypes.byref(self._presentmon_query), self._presentmon_query_elements, ctypes.c_uint64(2), ctypes.c_double(100), ctypes.c_double(0)) # TODO check numbers
        self._presentmon_update_thread_kill_flag = False
        self._presentmon_update_thread = Thread(target=self._update_presentmon_data, daemon=True)
        self._presentmon_update_thread.start()

    def _update_presentmon_data(self) -> None:
        next_poll_time: float = perf_counter()
        while(not(self._presentmon_update_thread_kill_flag)):
            number_swaped_chains = ctypes.c_uint32(1)
            data: ctypes.Array[ctypes.c_uint8] = (ctypes.c_uint8 * (ctypes.sizeof(ctypes.c_double) * 2))()
            error: int = self._presentmon_dll.pmPollDynamicQuery(self._presentmon_query, self._process_id, ctypes.cast(data, ctypes.POINTER(ctypes.c_uint8)), ctypes.byref(number_swaped_chains))
            if error == 0 and number_swaped_chains.value != 0:
                frame_time: float = ctypes.c_double.from_buffer(data, 0).value * 0.001
                frames_per_second: int = round(ctypes.c_double.from_buffer(data, ctypes.sizeof(ctypes.c_double)).value)
                with self._video_game_data_lock:
                    self._video_game_data = VideoGameData(frame_time, frames_per_second)
            next_poll_time += 0.002
            sleep_time: float = next_poll_time - perf_counter()
            if(sleep_time > 0):
                sleep(sleep_time)
            else:
                next_poll_time = perf_counter()

    def get_data(self) -> VideoGameData:
        with self._video_game_data_lock:
            return self._video_game_data

    def close(self) -> None:
        self._presentmon_update_thread_kill_flag = True
        self._presentmon_update_thread.join()
        self._presentmon_dll.pmFreeDynamicQuery(self._presentmon_query)
        self._presentmon_dll.pmStopTrackingProcess(self._presentmon_session, self._process_id)
        self._presentmon_dll.pmCloseSession(self._presentmon_session)


class _PM_QUERY_ELEMENT(ctypes.Structure):
    _fields_ = [
        ("metric", ctypes.c_int),
        ("stat", ctypes.c_int),
        ("deviceId", ctypes.c_uint32),
        ("arrayIndex", ctypes.c_uint32),
        ("dataOffset", ctypes.c_uint64),
        ("dataSize", ctypes.c_uint64),
    ]
