"""
Máy chủ giao diện (FastAPI + SPA Vue ở ui/web/dist). chay_giao_dien.bat chạy
file này ở cổng config.GIAO_DIEN_CONG (8501).

Một tiến trình uvicorn, một worker, chỉ nghe 127.0.0.1, không --reload (trạng thái chạy việc, địa bàn đang làm là biến của một tiến
trình). Sửa .py dưới ui/ hoặc scripts/ → tải lại trang (F5) là chạy bản mới (api/vo_nap_lai; trừ file trong core/nap_lai.BO_QUA).
Trước khi nhận yêu cầu: từ chối khi GTDD_DIA_BAN / GTDD_TDP đặt cho tiến trình, khi đã có máy chủ giao diện khác trên cùng data/,
khi chưa dựng ui/web/dist. Lúc khởi động dọn thư mục tạm sót của dự án trong thư mục tạm hệ thống (ảnh trang Bước 4 gtdd_anh_*, đơn
đăng ký gtdd_don_* cũ hơn 1 giờ — config.don_thu_muc_tam_sot, 12/11/2026).

Cách chạy: chay_giao_dien.bat (cổng 8501, data/ của thư mục dự án). Thử khi sửa code — cổng 8502, dữ liệu là BẢN SAO tạm, không phải
data/ thật:
  python -X utf8 scripts/may_chu_giao_dien.py --cong 8502 --data-root C:\\GTDD_THU\\goc
  (--data-root: thư mục CHỨA data/, như biến GTDD_DATA_ROOT; bỏ trống = thư mục dự án)
  (--data-root khác thư mục dự án mà chưa đặt GTDD_MAY_CHU_CONG → trang Tiếp nhận dùng máy chủ tiếp nhận ở cổng 8530, không phải 8510)
Dựng bản web trước: cd ui\\web ; npm ci ; npm run build
"""

import argparse
import os
import sys
import threading
from pathlib import Path

GOC =Path(__file__).resolve().parent.parent


def tham_so(argv=None):
    p = argparse.ArgumentParser(description='Máy chủ giao diện (FastAPI + Vue) — một tiến trình, chỉ 127.0.0.1')
    p.add_argument('--cong', type=int, default=None,
                   help='Cổng nghe (mặc định config.GIAO_DIEN_CONG = 8501, như chay_giao_dien.bat; thử trên bản sao: 8502)')
    p.add_argument('--data-root', default=None, metavar='THU_MUC',
                   help='Thư mục chứa data/ (như biến GTDD_DATA_ROOT) — trỏ BẢN SAO tạm khi thử; bỏ trống = thư mục dự án')
    p.add_argument('--dev', action='store_true',
                   help='Nhận thêm yêu cầu từ máy chủ dev của Vite (http://127.0.0.1:5173) — chỉ dùng khi sửa giao diện')
    return p.parse_args(argv)


CONG_TIEP_NHAN_THU = 8530


def dat_cong_tiep_nhan(data_root, env=os.environ):
    """Máy chủ thử trên BẢN SAO dữ liệu (--data-root khác thư mục dự án) mà chưa đặt GTDD_MAY_CHU_CONG → đặt cổng tiếp nhận 8530: trang
    Tiếp nhận không bao giờ gọi / khởi động máy chủ tiếp nhận ở 8510 của data/ thật (cầu còn so dấu gốc dữ liệu — api/cau_tiep_nhan.py).
    → cổng đã đặt (None khi giữ mặc định)."""
    if data_root and Path(data_root).resolve() != GOC and not env.get('GTDD_MAY_CHU_CONG'):
        env['GTDD_MAY_CHU_CONG'] = str(CONG_TIEP_NHAN_THU)
    return env.get('GTDD_MAY_CHU_CONG')


def dung_app(kw, nap_lai=True):
    """App cho uvicorn. Chạy từ mã nguồn: vỏ nạp lại (api/vo_nap_lai) — sửa .py dưới ui/ hoặc scripts/ rồi tải lại trang (F5) là chạy bản
    mới, việc đang chạy không mất. Bản đóng gói (mã đã biên dịch, file không đổi): app thường."""
    if nap_lai:
        from api.vo_nap_lai import VoNapLai
        return VoNapLai('api.ung_dung', 'tao_ung_dung', kw)
    from api.ung_dung import tao_ung_dung
    return tao_ung_dung(**kw)


def main(argv=None):
    a = tham_so(argv)
    if a.data_root:
        os.environ['GTDD_DATA_ROOT'] = str(Path(a.data_root).resolve())    # trước khi import config (DATA_ROOT tính lúc import)
    dat_cong_tiep_nhan(a.data_root)
    sys.path.insert(0, str(GOC / 'ui'))
    from core import paths  # noqa: F401  (đưa scripts/ vào sys.path, nạp config)
    import config
    from api import khoi_dong
    from api.ung_dung import WEB_DIST

    loi = khoi_dong.kiem_bien_moi_truong() + khoi_dong.kiem_mot_tien_trinh() + khoi_dong.kiem_web(WEB_DIST)
    khoa = khoi_dong.KhoaMotBan(config.DATA_ROOT)
    if not loi:
        loi += khoa.giu()
    if loi:
        for c in loi:
            print(f'✗ {c}', file=sys.stderr)
        raise SystemExit(2)
    # ảnh trang Bước 4 / đơn đăng ký sót trong thư mục tạm của lần bị Dừng giữa chừng (cũ hơn 1 giờ); luồng nền: không làm chậm khởi động
    threading.Thread(target=config.don_thu_muc_tam_sot, name='gtdd_don_tam', daemon=True).start()
    if a.cong is None:
        a.cong = config.GIAO_DIEN_CONG
    if config.BAN_PHAT_HANH and not config.CHI_DOI_TEN:      # bản đóng gói: cấu hình địa bàn đi kèm gói (không có trang Quản trị địa bàn)
        for ten_db, ghi in config.nap_cau_hinh_goi():
            if ghi:
                print(f'Cấu hình địa bàn {ten_db} theo bản cài: {", ".join(ghi)}')
    db = config.chon_dia_ban(config.DATA_ROOT)
    if db:
        config.dat_dia_ban(db, root=config.DATA_ROOT, root_mau=config.MAU_ROOT)
    import uvicorn
    nguon = ('http://127.0.0.1:5173', 'http://localhost:5173') if a.dev else ()
    app = dung_app(dict(cong=a.cong, nguon_them=nguon), nap_lai=not config.BAN_PHAT_HANH)
    print(f'Giao diện mới: http://127.0.0.1:{a.cong}/  (dữ liệu: {config.DATA_ROOT / "data"})')
    if os.environ.get('GTDD_MAY_CHU_CONG'):
        print(f'Trang Tiếp nhận dùng máy chủ tiếp nhận ở cổng {os.environ["GTDD_MAY_CHU_CONG"]} (không phải 8510 của data/ thật)')
    cfg = uvicorn.Config(app, host='127.0.0.1', port=a.cong, workers=1, reload=False, http='h11', ws='none', loop='asyncio',
                         lifespan='on', access_log=False, log_level='warning', timeout_graceful_shutdown=3, use_colors=False)
    try:
        uvicorn.Server(cfg).run()
    finally:
        khoa.nha()


if __name__ == '__main__':
    main()
