@echo off
rem Khởi động giao diện web cục bộ (chỉ máy này truy cập được: http://127.0.0.1:8501)
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
python -c "import streamlit" 2>nul
if errorlevel 1 (
  echo Chua cai streamlit. Chay:  pip install -r requirements.txt
  pause
  exit /b 1
)
echo Mo trinh duyet tai http://127.0.0.1:8501  (dong cua so nay de tat giao dien)
python -X utf8 -m streamlit run ui\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
pause
