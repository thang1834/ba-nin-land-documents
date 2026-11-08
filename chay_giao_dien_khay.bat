@echo off
rem Khởi động giao diện như chay_giao_dien.bat nhưng không có cửa sổ đen: Streamlit chạy ngầm, biểu tượng ở khay hệ thống
rem (góc phải thanh tác vụ) — chuột phải: Mở giao diện / Mở nhật ký / Thoát. Việc kiểm tra và tắt nằm ở chay_giao_dien_khay.ps1.
cd /d "%~dp0"
start "" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0chay_giao_dien_khay.ps1"
