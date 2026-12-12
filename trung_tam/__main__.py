"""python -m trung_tam [--dia-chi 127.0.0.1] [--cong 8600] — chạy máy chủ trung tâm bằng uvicorn.

Trên máy chủ thật đặt sau Caddy (HTTPS) và nghe 127.0.0.1; trước khi chạy bản mới: `banin-csdl len` (chuỗi kết nối từ TRUNG_TAM_DB_URL)."""

import argparse
import logging

import uvicorn

from trung_tam import lich_bao_cao_ngay, phan_loai_sheet, so_theo_doi_sheet
from trung_tam.quan_sat import AnTruyVanTrongNhatKy
from trung_tam.ung_dung import tao_ung_dung
from trung_tam.ve_tai import AnVeTrongNhatKy


HAN_DUNG_GIAY = 5


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam', description='Máy chủ trung tâm Bá Nin (API + PostgreSQL)')
    p.add_argument('--dia-chi', default='127.0.0.1', help='địa chỉ nghe (mặc định 127.0.0.1 — ra mạng qua Caddy)')
    p.add_argument('--cong', type=int, default=8600, help='cổng (mặc định 8600)')
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    logging.getLogger('uvicorn.access').addFilter(AnVeTrongNhatKy())   # vé tải 12 giờ trong đường dẫn: không ghi ra nhật ký dịch vụ
    logging.getLogger('uvicorn.access').addFilter(AnTruyVanTrongNhatKy())   # chuỗi truy vấn (?q=<tên chủ>, ?token=…): cũng không
    # timeout_graceful_shutdown: app đang nghe sự kiện (SSE) giữ kết nối mở mãi — không đặt thì lúc dừng / cập nhật bản, uvicorn chờ các
    # kết nối đó tới khi systemd hết kiên nhẫn (90 giây máy chủ không nhận yêu cầu mới; đo trên máy Oracle 15/11/2026)
    app = tao_ung_dung()
    # ba luồng nền dưới tự thôi khi timer cùng việc đã bật (python -m trung_tam.lich_nen — KT-5, docs/quan-tri-may-chu.md)
    lich_bao_cao_ngay.bat_dau(app)                 # 23:00 giờ Việt Nam tự ▶ Cập nhật hôm nay của mọi địa bàn
    so_theo_doi_sheet.bat_dau(app)                  # mỗi 5 phút đưa sổ đổi lên Google Sheet "Sổ theo dõi theo thôn" đã có
    phan_loai_sheet.bat_dau(app)                    # mỗi 5 phút đưa danh sách phân loại phủ quy chủ lên Google Sheet của phiên
    uvicorn.run(app, host=a.dia_chi, port=a.cong, workers=1, log_level='info', timeout_graceful_shutdown=HAN_DUNG_GIAY)


if __name__ == '__main__':
    main()
