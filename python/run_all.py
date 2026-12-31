"""Run the forecast, staffing plan, and stress test in order. Author: Peter Thompson

The two pulls from NYC Open Data and NOAA (steps 1 to 3 and 6) and the SQL in the sql folder come first.
Usage: python python/run_all.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for name in ("04_test_forecasts.py", "05_make_forecast.py", "07_plan_staffing.py", "08_stress_test.py", "09_tableau_files.py"):
    print(f"\n===== {name} =====", flush=True)
    subprocess.run([sys.executable, str(HERE / name)], check=True)
