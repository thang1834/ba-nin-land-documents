@echo off
rem Khởi động giao diện web cục bộ (chỉ máy này truy cập được: http://127.0.0.1:8501)
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
rem Ban dong goi (dong_goi\dong_goi.py) co Python rieng trong python\: dung no, khong lan thu vien cai tren may
set "PY=python"
if exist "%~dp0python\python.exe" (
  set "PY=%~dp0python\python.exe"
  set PYTHONNOUSERSITE=1
  set PYTHONHOME=
  set PYTHONPATH=
)
"%PY%" -c "import streamlit" 2>nul
if errorlevel 1 (
  echo Chua cai streamlit. Chay:  pip install -r requirements.txt
  pause
  exit /b 1
)
rem Ban streamlit cu hon muc requirements.txt doi (pip khong tu nang khi da co ban cu) thi trang vo TypeError
"%PY%" -c "import sys, streamlit; sys.exit(tuple(int(x) for x in streamlit.__version__.split('.')[:2]) < (1, 52))" 2>nul
if errorlevel 1 (
  echo Streamlit qua cu, can ban 1.52 tro len. Chay:  pip install -r requirements.txt --upgrade
  pause
  exit /b 1
)
echo Mo trinh duyet tai http://127.0.0.1:8501  (dong cua so nay de tat giao dien)
"%PY%" -X utf8 -m streamlit run ui\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
pause
