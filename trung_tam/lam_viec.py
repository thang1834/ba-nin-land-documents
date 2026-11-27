"""python -m trung_tam.lam_viec [--mot-lan] [--nghi 5] — máy làm việc CỦA MÁY CHỦ: nhận việc trong hàng đợi (trung_tam/viec.py) mà máy
chủ tự làm được rồi thực hiện: `bao_cao` (Bước 5 — trung_tam/bo_chay.py), `buoc_1` (Bước 1 phân loại / tách theo thôn mà trang Chạy
bước Excel của bản web xếp — trung_tam/buoc_1.py, 18/11/2026: không qua máy thợ nữa), `buoc_2` (Bước 2: thêm thửa vào sổ theo dõi —
trung_tam/buoc_2.py — tự xếp khi Bước 1 phân loại xong), `cap_nhat_so` (ghi sổ theo dõi nền sau khi lưu ở Rà soát — trung_tam/so_nen.py). Việc cần máy quản trị (OCR, đọc DGN) do máy "thợ" nhận qua API, không qua tiến trình này. Một tiến trình làm lần
lượt từng việc, nên Bước 2 và Bước 5 của cùng một sổ không chạy chồng nhau (Bước 1 đang chạy thì việc khác chờ nó xong).

Chạy như một dịch vụ riêng cạnh máy chủ API (cùng TRUNG_TAM_DB_URL, TRUNG_TAM_KHO_TEP): Bước 5 mất vài chục giây và gọi LibreOffice —
không làm trong tiến trình phục vụ yêu cầu. Chạy nhiều bản cũng được: mỗi việc chỉ một bản nhận (SKIP LOCKED). Bản đang làm mà chết
thì việc hết hạn thuê rồi được nhận lại (tối đa 3 lần).
  --mot-lan   làm hết việc đang chờ rồi thoát (thử, hoặc chạy theo lịch)
  --nghi N    số giây nghỉ khi hàng đợi trống (mặc định 5)
  --viec ID --lan N   chỉ làm một việc mà vòng nhận việc bản Rust (`banin-may-chu lam-viec`, rust/README.md mục Việc nền) đã nhận đúng
              lần nhận N, rồi thoát — không nhận việc nào khác; máy không còn giữ việc đó (hủy, hết hạn thuê…) thì không làm gì"""

import argparse
import logging
import sys
import time

from trung_tam import bo_chay, buoc_1, buoc_2, so_nen
from trung_tam import mo_hinh as M
from trung_tam import viec as V
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine, tao_nha_may
from trung_tam import kho_drive
from trung_tam.loi import LoiApi

CAC_LOAI = (bo_chay.LOAI_VIEC, buoc_1.LOAI_VIEC, buoc_2.LOAI_VIEC, so_nen.LOAI_VIEC)
nhat_ky = logging.getLogger('trung_tam.lam_viec')


def lam_mot_viec(nha_may, kho, chay=None):
    """Nhận một việc và làm xong nó → 'xong' | 'loi' | 'mat_viec', hoặc None khi hàng đợi không có gì cho máy chủ. chay: hàm chạy script
    thay cho bản thật của loại việc nhận được (test)."""
    with nha_may.begin() as p:
        v = V.nhan(p, None, CAC_LOAI, giay_thue=bo_chay.GIAY_THUE)
        if v is None:
            return None
        viec_id, lan_nhan, loai = v.id, v.so_lan_nhan, v.loai
    nhat_ky.info('nhận việc %s loại %s (lần %s)', viec_id, loai, lan_nhan)
    return lam_da_nhan(nha_may, kho, viec_id, lan_nhan, loai, chay)


def lam_da_nhan(nha_may, kho, viec_id, lan_nhan, loai, chay=None):
    """Làm việc `viec_id` mà máy làm việc của máy chủ đã nhận (lần nhận `lan_nhan`) → 'xong' | 'loi' | 'mat_viec'."""
    try:
        if loai == buoc_1.LOAI_VIEC:
            kq = buoc_1.lam(nha_may, kho, viec_id, lan_nhan, chay)
        elif loai == buoc_2.LOAI_VIEC:
            kq = buoc_2.lam(nha_may, kho, viec_id, lan_nhan, chay)
        elif loai == so_nen.LOAI_VIEC:
            kq = so_nen.lam(nha_may, kho, viec_id, lan_nhan, chay)
        else:
            kq = bo_chay.lam_bao_cao(nha_may, kho, viec_id, lan_nhan, chay or bo_chay.chay_buoc_5)
    except LoiApi as e:                         # việc bị hủy / máy khác đã nhận trong lúc làm: bỏ kết quả
        nhat_ky.warning('việc %s: %s', viec_id, e.loi)
        return 'mat_viec'
    nhat_ky.info('việc %s: %s', viec_id, kq)
    return kq


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.lam_viec', description='Máy làm việc của máy chủ trung tâm (Bước 1, Bước 2, Bước 5, ghi sổ theo dõi nền)')
    p.add_argument('--mot-lan', action='store_true', help='làm hết việc đang chờ rồi thoát')
    p.add_argument('--nghi', type=float, default=5, help='số giây nghỉ khi hàng đợi trống (mặc định 5)')
    p.add_argument('--viec', type=int, help='chỉ làm việc số này (vòng nhận việc bản Rust đã nhận), đi cùng --lan')
    p.add_argument('--lan', type=int, help='lần nhận của việc --viec')
    a = p.parse_args(argv)
    if (a.viec is None) != (a.lan is None):
        p.error('--viec và --lan đi cùng nhau')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    cau_hinh = CauHinh.tu_moi_truong()
    if not cau_hinh.kho_tep:
        raise SystemExit('Chưa đặt thư mục kho tệp (TRUNG_TAM_KHO_TEP) — báo cáo xuất ra không có chỗ cất, Bước 1 / Bước 2 không có file.')
    engine = tao_engine(cau_hinh.db_url)
    nha_may, kho = tao_nha_may(engine), kho_drive.tao_kho(cau_hinh)
    if a.viec is not None:
        try:
            with nha_may() as p:
                v = p.get(M.Viec, a.viec)
                giu = (v is not None and v.loai in CAC_LOAI and v.trang_thai == 'dang_lam' and v.thiet_bi_nhan_id is None
                       and v.so_lan_nhan == a.lan)
                loai = v.loai if v is not None else None
            if not giu:
                nhat_ky.warning('việc %s: máy làm việc không còn giữ lần nhận %s — không làm', a.viec, a.lan)
                return 0
            lam_da_nhan(nha_may, kho, a.viec, a.lan, loai)
            return 0
        finally:
            engine.dispose()
    try:
        while True:
            if lam_mot_viec(nha_may, kho) is None:
                if a.mot_lan:
                    return 0
                time.sleep(a.nghi)
    except KeyboardInterrupt:
        return 0
    finally:
        engine.dispose()


if __name__ == '__main__':
    sys.exit(main())
