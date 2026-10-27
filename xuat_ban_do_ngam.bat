@echo off
rem Xuất bản đồ (mọi .dgn của bộ chính trong data\<địa bàn>\dau_vao\ban_do\<bộ>; bộ khác: thêm --bo <bộ>) như tiến trình ngầm tách rời: đóng cửa sổ này hay giao diện vẫn chạy tiếp.
rem Tham số thêm (nếu có) chuyển cho scripts\xuat_ban_do.py, ví dụ:  xuat_ban_do_ngam.bat --ghi-de
rem Xem tiến độ:  python -X utf8 scripts\xuat_ban_do_ngam.py --trang-thai     Dừng:  ... --dung
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
python -X utf8 scripts\xuat_ban_do_ngam.py %*
pause
