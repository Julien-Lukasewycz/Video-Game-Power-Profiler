from pathlib import Path
import sys
import clr


sys.path.append(f"{Path(__file__).resolve().parent}\\libs\\LibreHardwareMonitor")
clr.AddReference("LibreHardwareMonitorLib")
