"""
Máy chủ tiếp nhận hồ sơ từ điện thoại trong mạng LAN (scripts/may_chu/, 09/11/2026).

Chạy:  python -X utf8 scripts/may_chu_tiep_nhan.py [--cong 8510] [--dia-chi 0.0.0.0] [--ip <IP máy>] [--dia-ban TINH/PHUONG]
                                                   [--khong-goi-y-ma] [--in-qr]
chay_giao_dien.bat tự khởi động script này cùng máy chủ giao diện (nhật ký data/_he_thong/log_giao_dien/tiep_nhan.log). Mở cổng trong
tường lửa Windows một lần: mo_cong_tiep_nhan.ps1 (chỉ dải LAN).

Điện thoại mở http://<IP máy>:8510 (mã QR + PIN ở trang Tiếp nhận của giao diện), chụp GCN/GT; hồ sơ vào vùng chờ
data/<địa bàn>/tiep_nhan/<ngày>/; trang Tiếp nhận chuyển vào dau_vao/ho_so_quet/<thôn>/<Mã>/ và chạy Bước 4. Mã QR của trang Nhập đơn
đăng ký (?don=1) mở màn chụp CCCD hai mặt + ký cho đơn đang mở trên máy (data/_he_thong/tiep_nhan/_don/, 10/11/2026).

--dia-ban: cố định địa bàn; mặc định theo địa bàn đang chọn ở giao diện (data/cau_hinh.json), đổi là theo ngay.
--ip: IP in ra / vào mã QR khi máy nhiều card mạng (mặc định tự dò lại mỗi lần — máy đổi mạng Wi-Fi thì mã QR theo IP mới). --dia-chi: địa chỉ lắng nghe (0.0.0.0 = mọi card mạng;
127.0.0.1 để thử trên máy). --khong-goi-y-ma: không chạy RapidOCR đọc mã (máy yếu) — mã sẽ là CHUARO_… chờ sửa tay.
--in-qr: in URL và mã QR dạng chữ ra cửa sổ lệnh rồi tiếp tục chạy.

Chỉ chạy ở chế độ máy (KHO_BACKEND=local): ảnh chụp trên kho Drive không ghép được thành PDF. Bản chỉ Rà soát OCR không có máy chủ.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402


def tham_so(argv=None):
    p = argparse.ArgumentParser(description='Máy chủ tiếp nhận hồ sơ chụp từ điện thoại trong mạng LAN (cổng mặc định %d).' % config.MAY_CHU_CONG)
    p.add_argument('--cong', type=int, default=config.MAY_CHU_CONG, help='cổng lắng nghe (mặc định %(default)s)')
    p.add_argument('--dia-chi', default='0.0.0.0', help='địa chỉ lắng nghe: 0.0.0.0 mọi card mạng (mặc định), 127.0.0.1 chỉ máy này')
    p.add_argument('--ip', default=None, help='IP của máy in ra và đưa vào mã QR (mặc định tự dò; máy nhiều card mạng thì chỉ định)')
    config.them_tham_so_dia_ban(p)
    p.add_argument('--khong-goi-y-ma', action='store_true', help='không dùng RapidOCR đọc mã hồ sơ từ ảnh (mã sẽ chờ sửa tay)')
    p.add_argument('--in-qr', action='store_true', help='in URL và mã QR dạng chữ ra cửa sổ lệnh khi khởi động')
    return p.parse_args(argv)


def kiem_moi_truong():
    from kho import che_do
    if config.CHI_RA_SOAT:
        raise SystemExit('✗ Bản chỉ Rà soát OCR không có máy chủ tiếp nhận hồ sơ')
    if config.CHI_DOI_TEN:
        raise SystemExit('✗ Bản chỉ Đổi tên theo mã GCN không có máy chủ tiếp nhận hồ sơ')
    if che_do() == 'drive':
        raise SystemExit('✗ Máy chủ tiếp nhận chỉ chạy ở chế độ máy (KHO_BACKEND=local) — ảnh chụp lưu trên kho Drive không ghép được thành PDF')


def main(argv=None):
    args = tham_so(argv)
    kiem_moi_truong()
    if args.dia_ban:
        config.dat_dia_ban(args.dia_ban, root=config.DATA_ROOT, root_mau=config.MAU_ROOT)   # giữ gốc data/ (GTDD_DATA_ROOT)
    from may_chu import mang
    from may_chu.ung_dung import tao_ung_dung
    import uvicorn
    # IP chỉ cố định khi có --ip; không thì máy chủ dò lại mỗi lần dựng liên kết / mã QR (CauHinh.url → mang.ip_lan) — dò một lần lúc
    # khởi động thì máy đổi mạng Wi-Fi (laptop mang đi chỗ khác) vẫn phát mã QR trỏ IP cũ, điện thoại quét không vào được (11/11/2026).
    ip = args.ip or mang.ip_lan()
    app = tao_ung_dung(dia_ban=args.dia_ban or None, goi_y=not args.khong_goi_y_ma, ip=args.ip or None, cong=args.cong)
    db = app.state.cau_hinh.dia_ban()
    url = mang.url_dien_thoai(ip, args.cong)
    print(f'Máy chủ tiếp nhận hồ sơ — địa bàn: {db or "(chưa chọn — chọn ở trang Địa bàn làm việc của giao diện)"}')
    print(f'Điện thoại mở: {url}   (lấy PIN ở trang Tiếp nhận của giao diện; lắng nghe {args.dia_chi}:{args.cong})')
    if args.in_qr:
        print(mang.qr_chu(url))
    sys.stdout.flush()
    uvicorn.run(app, host=args.dia_chi, port=args.cong, log_level='warning', access_log=False)


if __name__ == '__main__':
    main()
