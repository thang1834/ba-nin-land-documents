@echo off
rem Xuất bản đồ (mọi .dgn của bộ chính trong data\<địa bàn>\dau_vao\ban_do\<bộ>; bộ khác: thêm --bo <bộ>) như tiến trình ngầm tách rời: đóng cửa sổ này hay giao diện vẫn chạy tiếp.
rem Chế độ kho Drive (KHO_BACKEND=drive): đọc các .dgn cần đọc (chưa đọc / cần đọc lại / lỗi, kể cả file chép thẳng lên Drive) của bộ chính trên kho qua bộ chạy kho; đọc xong mới đẩy tờ lên kho.
rem Tham số thêm (nếu có) chuyển cho scripts\xuat_ban_do.py, ví dụ:  xuat_ban_do_ngam.bat --ghi-de
rem Xem tiến độ:  python -X utf8 scripts\xuat_ban_do_ngam.py --trang-thai     Dừng:  ... --dung
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
rem Ban dong goi co Python rieng trong python\ (nhu chay_giao_dien.bat)
set "PY=python"
if exist "%~dp0python\python.exe" (
  set "PY=%~dp0python\python.exe"
  set PYTHONNOUSERSITE=1
  set PYTHONHOME=
  set PYTHONPATH=
)
"%PY%" -X utf8 scripts\xuat_ban_do_ngam.py %*
pause
