import _ctypes
import ctypes
from threading import Lock, Thread
import time
from typing import Any
import uuid


class CpuProcessTracer():
    _PROVIDER_GUID: bytes = uuid.UUID("3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c").bytes_le
    _SESSION_NAME: str = "PowerProfilerProcessTracer"
    _SESSION_GUID: bytes = uuid.UUID("3ef3370a-1d7a-40db-8707-4a4ac4a19a5f").bytes_le

    _advapi32_dll: ctypes.WinDLL
    _callback: ctypes._CFunctionType
    _events: list[tuple[int, int, int, int]]
    _events_lock: Lock
    _kernel32_dll: ctypes.WinDLL
    _kinds: list[int | None]
    _latest_timestamp: int
    _log_file: _EVENT_TRACE_LOGFILEW
    _process_id: int
    _processor_count: int
    _session_handle: int
    _since: list[int]
    _thread_ids: set[int]
    _trace_handle: ctypes.c_uint64
    _trace_thread: Thread
    _window_start: int

    def __init__(self) -> None:
        self._events = []
        self._events_lock = Lock()
        self._advapi32_dll = ctypes.WinDLL("advapi32")
        self._advapi32_dll.ControlTraceW.argtypes = [ctypes.c_uint64, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32]
        self._advapi32_dll.ControlTraceW.restype = ctypes.c_uint32
        self._advapi32_dll.OpenTraceW.argtypes = [ctypes.c_void_p]
        self._advapi32_dll.OpenTraceW.restype = ctypes.c_uint64
        self._advapi32_dll.ProcessTrace.argtypes = [ctypes.POINTER(ctypes.c_uint64), ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
        self._advapi32_dll.ProcessTrace.restype = ctypes.c_uint32
        self._advapi32_dll.StartTraceW.argtypes = [ctypes.POINTER(ctypes.c_uint64), ctypes.c_wchar_p, ctypes.c_void_p]
        self._advapi32_dll.StartTraceW.restype = ctypes.c_uint32
        self._callback = ctypes.WINFUNCTYPE(None, ctypes.POINTER(_EVENT_RECORD))(self._on_event)
        self._kernel32_dll = ctypes.WinDLL("kernel32")
        self._kernel32_dll.CloseHandle.argtypes = [ctypes.c_void_p]
        self._kernel32_dll.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        self._kernel32_dll.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        self._kernel32_dll.GetActiveProcessorCount.argtypes = [ctypes.c_uint16]
        self._kernel32_dll.GetActiveProcessorCount.restype = ctypes.c_uint32
        self._kernel32_dll.QueryPerformanceCounter.argtypes = [ctypes.POINTER(ctypes.c_int64)]
        self._kernel32_dll.Thread32First.argtypes = [ctypes.c_void_p, ctypes.POINTER(_THREADENTRY32)]
        self._kernel32_dll.Thread32Next.argtypes = [ctypes.c_void_p, ctypes.POINTER(_THREADENTRY32)]
        self._kinds = []
        self._latest_timestamp = 0
        self._log_file = _EVENT_TRACE_LOGFILEW()
        self._process_id = 0
        self._processor_count = self._kernel32_dll.GetActiveProcessorCount(0xFFFF)
        self._session_handle = 0
        self._since = []
        self._thread_ids = set()
        self._trace_handle = ctypes.c_uint64(0)
        self._trace_thread = Thread()
        self._window_start = 0

    def open(self, process_id: int) -> None:
        self._events = []
        self._process_id = process_id
        self._kinds = [None] * self._processor_count
        self._thread_ids = set()
        error: int = self._start_session()
        if error == 183:
            self._advapi32_dll.ControlTraceW(0, self._SESSION_NAME, ctypes.byref(self._get_properties()), 1)
            error = self._start_session()
        self._log_file = _EVENT_TRACE_LOGFILEW()
        self._log_file.LoggerName = self._SESSION_NAME
        self._log_file.ProcessTraceMode = 0x00000100 | 0x10000000 | 0x00001000
        self._log_file.EventRecordCallback = ctypes.cast(self._callback, ctypes.c_void_p).value
        self._trace_handle = ctypes.c_uint64(self._advapi32_dll.OpenTraceW(ctypes.byref(self._log_file)))
        self._trace_thread = Thread(target=self._trace_process, args=(self._trace_handle, ), daemon=True)
        self._trace_thread.start()
        snapshot: Any = self._kernel32_dll.CreateToolhelp32Snapshot(0x00000004, 0) # TODO type
        entry: _THREADENTRY32 = _THREADENTRY32()
        entry.dwSize = ctypes.sizeof(entry)
        found: bool = self._kernel32_dll.Thread32First(snapshot, ctypes.byref(entry))
        while(found):
            if entry.th32OwnerProcessID == self._process_id:
                self._thread_ids.add(entry.th32ThreadID)
            found = self._kernel32_dll.Thread32Next(snapshot, ctypes.byref(entry))
        self._kernel32_dll.CloseHandle(snapshot)
        self._window_start = self._query_performance_counter()
        self._since = [self._window_start] * self._processor_count

    def _get_properties(self) -> _EVENT_TRACE_PROPERTIES_WITH_NAME:
        properties: _EVENT_TRACE_PROPERTIES_WITH_NAME = _EVENT_TRACE_PROPERTIES_WITH_NAME()
        properties.Properties.Wnode.BufferSize = ctypes.sizeof(properties)
        properties.Properties.Wnode.Flags = 0x00020000
        properties.Properties.Wnode.ClientContext = 1
        properties.Properties.Wnode.Guid = _GUID.from_buffer_copy(self._SESSION_GUID)
        properties.Properties.LoggerNameOffset = _EVENT_TRACE_PROPERTIES_WITH_NAME.LoggerName.offset
        return properties

    def _start_session(self) -> int:
        properties: _EVENT_TRACE_PROPERTIES_WITH_NAME = self._get_properties()
        properties.Properties.BufferSize = 256
        properties.Properties.LogFileMode = 0x00000100 | 0x02000000
        properties.Properties.FlushTimer = 1
        properties.Properties.EnableFlags = 0x00000002 | 0x00000010
        session_handle: ctypes.c_uint64 = ctypes.c_uint64()
        error: int = self._advapi32_dll.StartTraceW(ctypes.byref(session_handle), self._SESSION_NAME, ctypes.byref(properties))
        self._session_handle = session_handle.value
        return error

    def _trace_process(self, trace_handle: ctypes.c_uint64) -> None:
        self._advapi32_dll.ProcessTrace(ctypes.byref(trace_handle), 1, None, None)

    def _query_performance_counter(self) -> int:
        counter: ctypes.c_int64 = ctypes.c_int64()
        self._kernel32_dll.QueryPerformanceCounter(ctypes.byref(counter))
        return counter.value

    def _on_event(self, record_pointer: _ctypes._Pointer[_EVENT_RECORD]) -> None:
        record: _EVENT_RECORD = record_pointer.contents
        header: _EVENT_HEADER = record.EventHeader
        if bytes(header.ProviderId) != self._PROVIDER_GUID:
            return
        opcode: int = header.EventDescriptor.Opcode
        data: _ctypes._Pointer[ctypes.c_uint32] = ctypes.cast(record.UserData, ctypes.POINTER(ctypes.c_uint32))
        if opcode == 36:
            processor: int = record.BufferContext.ProcessorIndex
            if not header.Flags & 0x0200:
                processor &= 0xFF
            timestamp: int = header.TimeStamp
            if timestamp > self._latest_timestamp:
                self._latest_timestamp = timestamp
            new_thread_id: int = data[0]
            old_thread_id: int = data[1]
            new_kind: int = 2 if new_thread_id in self._thread_ids else 0 if new_thread_id == 0 else 1
            old_kind: int = 2 if old_thread_id in self._thread_ids else 0 if old_thread_id == 0 else 1
            if new_kind != 1 or old_kind != 1:
                with self._events_lock:
                    self._events.append((timestamp, processor, old_kind, new_kind))
        elif opcode == 1 or opcode == 3:
            if data[0] == self._process_id:
                self._thread_ids.add(data[1])
            else:
                self._thread_ids.discard(data[1])

    def get_cpu_utilization_cores(self) -> tuple[list[float], list[float]]:
        window_end: int = self._query_performance_counter()
        self._advapi32_dll.ControlTraceW(self._session_handle, None, ctypes.byref(self._get_properties()), 3)
        flush_end: int = self._query_performance_counter()
        deadline: float = time.perf_counter() + 1
        while self._latest_timestamp <= flush_end and time.perf_counter() < deadline:
            time.sleep(0.002)
            self._advapi32_dll.ControlTraceW(self._session_handle, None, ctypes.byref(self._get_properties()), 3)
        with self._events_lock:
            events: list[tuple[int, int, int, int]] = self._events
            self._events = []
        events.sort()
        later_events: list[tuple[int, int, int, int]] = []
        busy_times: list[int] = [0] * self._processor_count
        process_times: list[int] = [0] * self._processor_count
        for event in events:
            timestamp, processor, old_kind, new_kind = event
            if timestamp > window_end:
                later_events.append(event)
                continue
            if processor >= self._processor_count:
                continue
            segment: int = max(0, timestamp - self._since[processor])
            if old_kind != 0:
                busy_times[processor] += segment
            if old_kind == 2:
                process_times[processor] += segment
            self._kinds[processor] = new_kind
            self._since[processor] = max(self._since[processor], timestamp)
        for processor in range(0, self._processor_count):
            segment = max(0, window_end - self._since[processor])
            kind: int | None = self._kinds[processor]
            if kind is not None and kind != 0:
                busy_times[processor] += segment
            if kind == 2:
                process_times[processor] += segment
            self._since[processor] = max(self._since[processor], window_end)
        with self._events_lock:
            self._events = later_events + self._events
        duration: int = window_end - self._window_start
        self._window_start = window_end
        cpu_utilization_logical_cores: list[float] = [max(0, min(1, busy_time / duration)) if duration > 0 else 0 for busy_time in busy_times]
        process_utilization_logical_cores: list[float] = [max(0, min(1, process_time / duration)) if duration > 0 else 0 for process_time in process_times]
        cpu_utilization_cores: list[float] = [sum(cpu_utilization_logical_cores[index:index + 2]) / len(cpu_utilization_logical_cores[index:index + 2]) for index in range(0, len(cpu_utilization_logical_cores), 2)]
        process_utilization_cores: list[float] = [sum(process_utilization_logical_cores[index:index + 2]) / len(process_utilization_logical_cores[index:index + 2]) for index in range(0, len(process_utilization_logical_cores), 2)]
        return (cpu_utilization_cores, process_utilization_cores)

    def close(self) -> None:
        self._advapi32_dll.ControlTraceW(self._session_handle, None, ctypes.byref(self._get_properties()), 1)
        self._advapi32_dll.CloseTrace(self._trace_handle)
        self._trace_thread.join()


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_uint8 * 8),
    ]


class _WNODE_HEADER(ctypes.Structure):
    _fields_ = [
        ("BufferSize", ctypes.c_uint32),
        ("ProviderId", ctypes.c_uint32),
        ("HistoricalContext", ctypes.c_uint64),
        ("TimeStamp", ctypes.c_int64),
        ("Guid", _GUID),
        ("ClientContext", ctypes.c_uint32),
        ("Flags", ctypes.c_uint32),
    ]


class _EVENT_TRACE_PROPERTIES(ctypes.Structure):
    _fields_ = [
        ("Wnode", _WNODE_HEADER),
        ("BufferSize", ctypes.c_uint32),
        ("MinimumBuffers", ctypes.c_uint32),
        ("MaximumBuffers", ctypes.c_uint32),
        ("MaximumFileSize", ctypes.c_uint32),
        ("LogFileMode", ctypes.c_uint32),
        ("FlushTimer", ctypes.c_uint32),
        ("EnableFlags", ctypes.c_uint32),
        ("AgeLimit", ctypes.c_int32),
        ("NumberOfBuffers", ctypes.c_uint32),
        ("FreeBuffers", ctypes.c_uint32),
        ("EventsLost", ctypes.c_uint32),
        ("BuffersWritten", ctypes.c_uint32),
        ("LogBuffersLost", ctypes.c_uint32),
        ("RealTimeBuffersLost", ctypes.c_uint32),
        ("LoggerThreadId", ctypes.c_void_p),
        ("LogFileNameOffset", ctypes.c_uint32),
        ("LoggerNameOffset", ctypes.c_uint32),
    ]


class _EVENT_TRACE_PROPERTIES_WITH_NAME(ctypes.Structure):
    _fields_ = [
        ("Properties", _EVENT_TRACE_PROPERTIES),
        ("LoggerName", ctypes.c_uint16 * 256),
    ]


class _EVENT_TRACE_HEADER(ctypes.Structure):
    _fields_ = [
        ("Size", ctypes.c_uint16),
        ("FieldTypeFlags", ctypes.c_uint16),
        ("Version", ctypes.c_uint32),
        ("ThreadId", ctypes.c_uint32),
        ("ProcessId", ctypes.c_uint32),
        ("TimeStamp", ctypes.c_int64),
        ("Guid", _GUID),
        ("ProcessorTime", ctypes.c_uint64),
    ]


class _EVENT_TRACE(ctypes.Structure):
    _fields_ = [
        ("Header", _EVENT_TRACE_HEADER),
        ("InstanceId", ctypes.c_uint32),
        ("ParentInstanceId", ctypes.c_uint32),
        ("ParentGuid", _GUID),
        ("MofData", ctypes.c_void_p),
        ("MofLength", ctypes.c_uint32),
        ("ClientContext", ctypes.c_uint32),
    ]


class _SYSTEMTIME(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint16) for name in ("wYear", "wMonth", "wDayOfWeek", "wDay", "wHour", "wMinute", "wSecond", "wMilliseconds")]


class _TIME_ZONE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Bias", ctypes.c_int32),
        ("StandardName", ctypes.c_uint16 * 32),
        ("StandardDate", _SYSTEMTIME),
        ("StandardBias", ctypes.c_int32),
        ("DaylightName", ctypes.c_uint16 * 32),
        ("DaylightDate", _SYSTEMTIME),
        ("DaylightBias", ctypes.c_int32),
    ]


class _TRACE_LOGFILE_HEADER(ctypes.Structure):
    _fields_ = [
        ("BufferSize", ctypes.c_uint32),
        ("Version", ctypes.c_uint32),
        ("ProviderVersion", ctypes.c_uint32),
        ("NumberOfProcessors", ctypes.c_uint32),
        ("EndTime", ctypes.c_int64),
        ("TimerResolution", ctypes.c_uint32),
        ("MaximumFileSize", ctypes.c_uint32),
        ("LogFileMode", ctypes.c_uint32),
        ("BuffersWritten", ctypes.c_uint32),
        ("LogInstanceGuid", _GUID),
        ("LoggerName", ctypes.c_void_p),
        ("LogFileName", ctypes.c_void_p),
        ("TimeZone", _TIME_ZONE_INFORMATION),
        ("BootTime", ctypes.c_int64),
        ("PerfFreq", ctypes.c_int64),
        ("StartTime", ctypes.c_int64),
        ("ReservedFlags", ctypes.c_uint32),
        ("BuffersLost", ctypes.c_uint32),
    ]


class _EVENT_TRACE_LOGFILEW(ctypes.Structure):
    _fields_ = [
        ("LogFileName", ctypes.c_wchar_p),
        ("LoggerName", ctypes.c_wchar_p),
        ("CurrentTime", ctypes.c_int64),
        ("BuffersRead", ctypes.c_uint32),
        ("ProcessTraceMode", ctypes.c_uint32),
        ("CurrentEvent", _EVENT_TRACE),
        ("LogfileHeader", _TRACE_LOGFILE_HEADER),
        ("BufferCallback", ctypes.c_void_p),
        ("BufferSize", ctypes.c_uint32),
        ("Filled", ctypes.c_uint32),
        ("EventsLost", ctypes.c_uint32),
        ("EventRecordCallback", ctypes.c_void_p),
        ("IsKernelTrace", ctypes.c_uint32),
        ("Context", ctypes.c_void_p),
    ]


class _EVENT_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("Id", ctypes.c_uint16),
        ("Version", ctypes.c_uint8),
        ("Channel", ctypes.c_uint8),
        ("Level", ctypes.c_uint8),
        ("Opcode", ctypes.c_uint8),
        ("Task", ctypes.c_uint16),
        ("Keyword", ctypes.c_uint64),
    ]


class _EVENT_HEADER(ctypes.Structure):
    _fields_ = [
        ("Size", ctypes.c_uint16),
        ("HeaderType", ctypes.c_uint16),
        ("Flags", ctypes.c_uint16),
        ("EventProperty", ctypes.c_uint16),
        ("ThreadId", ctypes.c_uint32),
        ("ProcessId", ctypes.c_uint32),
        ("TimeStamp", ctypes.c_int64),
        ("ProviderId", _GUID),
        ("EventDescriptor", _EVENT_DESCRIPTOR),
        ("ProcessorTime", ctypes.c_uint64),
        ("ActivityId", _GUID),
    ]


class _ETW_BUFFER_CONTEXT(ctypes.Structure):
    _fields_ = [
        ("ProcessorIndex", ctypes.c_uint16),
        ("LoggerId", ctypes.c_uint16),
    ]


class _EVENT_RECORD(ctypes.Structure):
    _fields_ = [
        ("EventHeader", _EVENT_HEADER),
        ("BufferContext", _ETW_BUFFER_CONTEXT),
        ("ExtendedDataCount", ctypes.c_uint16),
        ("UserDataLength", ctypes.c_uint16),
        ("ExtendedData", ctypes.c_void_p),
        ("UserData", ctypes.c_void_p),
        ("UserContext", ctypes.c_void_p),
    ]


class _THREADENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("cntUsage", ctypes.c_uint32),
        ("th32ThreadID", ctypes.c_uint32),
        ("th32OwnerProcessID", ctypes.c_uint32),
        ("tpBasePri", ctypes.c_int32),
        ("tpDeltaPri", ctypes.c_int32),
        ("dwFlags", ctypes.c_uint32),
    ]
