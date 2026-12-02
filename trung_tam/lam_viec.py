"""python -m trung_tam.lam_viec [--mot-lan] [--nghi 5] — máy làm việc CỦA MÁY CHỦ: nhận việc trong hàng đợi (trung_tam/viec.py) mà máy
chủ tự làm được rồi thực hiện: `bao_cao` (Bước 5 — trung_tam/bo_chay.py), `buoc_1` (Bước 1 phân loại / tách theo thôn mà trang Chạy
bước Excel của bản web xếp — trung_tam/buoc_1.py, 18/11/2026: không qua máy thợ nữa), `buoc_2` (Bước 2: thêm thửa vào sổ theo dõi —
trung_tam/buoc_2.py — tự xếp khi Bước 1 phân loại xong), `cap_nhat_so` (ghi sổ theo dõi nền sau khi lưu ở Rà soát — trung_tam/so_nen.py),
`doc_bia` (đọc mã từ bìa hồ sơ Tiếp nhận bằng RapidOCR — trung_tam/tiep_nhan.lam_doc_bia, KT-5 28/11/2026: trước đó chạy trong tiến
trình API), `do_gt` (dò thẻ trang GT — tiep_nhan.lam_do_gt) và `sheet_bcn` (đưa file Báo cáo ngày lên Google Sheet —
routers/tien_do_bao_cao_ngay.lam_dong_bo), `xoa_anh` (xóa khỏi đĩa ảnh Dọn ảnh cũ vừa bỏ — tiep_nhan.lam_xoa_anh) — ba loại sau chỉ có khi TRUNG_TAM_NEN_HANG_VIEC=1 (viec.nen_qua_hang, KT-5 phần 2). Việc cần
máy quản trị (OCR, đọc DGN) do máy "thợ" nhận qua API, không qua tiến trình này.

HAI LÀN (KT-4, 28/11/2026): làn dài (LAN_DAI: Bước 5, Bước 1) chạy trong tiến trình này, làn ngắn (LAN_NGAN: Bước 2, ghi sổ nền, đọc bìa,
dò thẻ GT, Sheet Báo cáo ngày) trong
một tiến trình con (`--chi-viec-ngan`, tự chạy lại khi chết) — ghi sổ nền không phải chờ một báo cáo Bước 5 dài. Mỗi làn làm lần lượt
từng việc của nó; Bước 5 và Bước 2 / ghi sổ nền của cùng một sổ có thể chạy cùng lúc: mỗi bên chỉ ghi ô nó đổi khi ô đó còn giá trị lúc
nó đọc (theo_doi.ap_tu_file / ap_so, như người đang sửa sổ), giao dịch cuối ghi sổ đi lần lượt theo địa bàn (theo_doi.khoa_ghi_so).
Tiến trình riêng chứ không luồng: ghi sổ nền đổi hằng của scripts/config trong tiến trình (so_nen._config_dia_ban).

Mỗi làn quét hàng đợi mỗi QUET_GIAY giây (viec.tra_qua_han): việc quá hạn thuê lâu về lại hàng chờ dù không máy nào hỏi việc.
Nhận SIGTERM (systemd dừng / khởi động lại banin-tho, gửi cho mọi tiến trình của dịch vụ) hay Ctrl+C: dừng việc đang làm (script của
bước bị giết), trả nó về hàng (viec.tra_lai) rồi thoát — lần chạy sau nhận lại ngay, không chờ hết hạn thuê.

Chạy như một dịch vụ riêng cạnh máy chủ API (cùng TRUNG_TAM_DB_URL, TRUNG_TAM_KHO_TEP): Bước 5 mất vài chục giây và gọi LibreOffice —
không làm trong tiến trình phục vụ yêu cầu. Chạy nhiều bản cũng được: mỗi việc chỉ một bản nhận (SKIP LOCKED). Bản đang làm mà chết
đột ngột thì việc hết hạn thuê rồi được nhận lại (tối đa 3 lần).
  --mot-lan   làm hết việc đang chờ (mọi loại, lần lượt, một tiến trình) rồi thoát (thử, hoặc chạy theo lịch)
  --nghi N    số giây nghỉ khi hàng đợi trống (mặc định 5)
  --chi-viec-ngan   chỉ làm làn ngắn (tiến trình con mà bản chạy thường tự mở)
  --viec ID --lan N   chỉ làm một việc mà vòng nhận việc bản Rust (`banin-may-chu lam-viec`, rust/README.md mục Việc nền) đã nhận đúng
              lần nhận N, rồi thoát — không nhận việc nào khác; máy không còn giữ việc đó (hủy, hết hạn thuê…) thì không làm gì"""

import argparse
import logging
import signal
import subprocess
import sys
import threading
import time

from trung_tam import bo_chay, buoc_1, buoc_2, so_nen, viec_tam
from trung_tam import tiep_nhan as TN
from trung_tam import mo_hinh as M
from trung_tam import viec as V
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine, tao_nha_may
from trung_tam import kho_drive
from trung_tam.loi import LoiApi
from trung_tam.routers import tien_do_bao_cao_ngay as BCN_R

CAC_LOAI = (bo_chay.LOAI_VIEC, buoc_1.LOAI_VIEC, buoc_2.LOAI_VIEC, so_nen.LOAI_VIEC, TN.LOAI_VIEC_BIA, TN.LOAI_VIEC_GT, BCN_R.LOAI_VIEC_SHEET,
            TN.LOAI_VIEC_XOA_ANH)
LAN_DAI = (bo_chay.LOAI_VIEC, buoc_1.LOAI_VIEC)
LAN_NGAN = (buoc_2.LOAI_VIEC, so_nen.LOAI_VIEC, TN.LOAI_VIEC_BIA, TN.LOAI_VIEC_GT, BCN_R.LOAI_VIEC_SHEET, TN.LOAI_VIEC_XOA_ANH)
QUET_GIAY = 60
nhat_ky = logging.getLogger('trung_tam.lam_viec')


class Dung(BaseException):
    """SIGTERM tới giữa chừng: thoát khỏi việc đang làm. BaseException để `except Exception` trong thân việc (báo lỗi việc) không bắt."""


def _nhan_dung(so, _khung):
    signal.signal(so, signal.SIG_IGN)            # tín hiệu thứ hai (systemd gửi lại, Ctrl+C lần nữa) không cắt ngang lúc đang trả việc
    raise Dung()


def dat_tin_hieu():
    """SIGTERM (và SIGBREAK của Windows — Ctrl+Break, để thử trên máy) → ném Dung ở luồng chính."""
    for ten in ('SIGTERM', 'SIGBREAK'):
        if hasattr(signal, ten):
            signal.signal(getattr(signal, ten), _nhan_dung)


def _tra_ve(nha_may, viec_id, lan_nhan):
    """Trả việc đang giữ về hàng (viec.tra_lai). Hỏng thì chỉ ghi nhật ký: việc sẽ về hàng khi hết hạn thuê."""
    try:
        with nha_may.begin() as p:
            if V.tra_lai(p, None, viec_id, lan_nhan):
                nhat_ky.warning('việc %s: dừng giữa chừng — đã trả về hàng đợi', viec_id)
    except Exception:                                   # noqa: BLE001 — đang thoát: không được che lỗi gốc
        nhat_ky.exception('việc %s: không trả được về hàng đợi', viec_id)


def lam_mot_viec(nha_may, kho, chay=None, cac_loai=CAC_LOAI):
    """Nhận một việc thuộc `cac_loai` và làm xong nó → 'xong' | 'loi' | 'mat_viec', hoặc None khi hàng đợi không có gì cho máy chủ.
    chay: hàm chạy script thay cho bản thật của loại việc nhận được (test)."""
    da_nhan = None
    try:
        with nha_may.begin() as p:
            v = V.nhan(p, None, cac_loai, giay_thue=bo_chay.GIAY_THUE)
            if v is None:
                return None
            da_nhan = v.id, v.so_lan_nhan, v.loai
        nhat_ky.info('nhận việc %s loại %s (lần %s)', *da_nhan)
        return lam_da_nhan(nha_may, kho, *da_nhan, chay)
    except (Dung, KeyboardInterrupt):
        if da_nhan:
            _tra_ve(nha_may, *da_nhan[:2])
        raise


def lam_da_nhan(nha_may, kho, viec_id, lan_nhan, loai, chay=None):
    """Làm việc `viec_id` mà máy làm việc của máy chủ đã nhận (lần nhận `lan_nhan`) → 'xong' | 'loi' | 'mat_viec'. Dừng giữa chừng
    (Dung / Ctrl+C) → trả việc về hàng rồi ném tiếp."""
    try:
        if loai == buoc_1.LOAI_VIEC:
            kq = buoc_1.lam(nha_may, kho, viec_id, lan_nhan, chay)
        elif loai == buoc_2.LOAI_VIEC:
            kq = buoc_2.lam(nha_may, kho, viec_id, lan_nhan, chay)
        elif loai == so_nen.LOAI_VIEC:
            kq = so_nen.lam(nha_may, kho, viec_id, lan_nhan, chay)
        elif loai == TN.LOAI_VIEC_BIA:
            kq = TN.lam_doc_bia(nha_may, kho, viec_id, lan_nhan)
        elif loai == TN.LOAI_VIEC_GT:
            kq = TN.lam_do_gt(nha_may, kho, viec_id, lan_nhan)
        elif loai == TN.LOAI_VIEC_XOA_ANH:
            kq = TN.lam_xoa_anh(nha_may, kho, viec_id, lan_nhan)
        elif loai == BCN_R.LOAI_VIEC_SHEET:
            kq = BCN_R.lam_dong_bo(nha_may, kho, viec_id, lan_nhan)
        else:
            kq = bo_chay.lam_bao_cao(nha_may, kho, viec_id, lan_nhan, chay or bo_chay.chay_buoc_5)
    except LoiApi as e:                         # việc bị hủy / máy khác đã nhận trong lúc làm: bỏ kết quả
        nhat_ky.warning('việc %s: %s', viec_id, e.loi)
        return 'mat_viec'
    except (Dung, KeyboardInterrupt):
        _tra_ve(nha_may, viec_id, lan_nhan)
        raise
    nhat_ky.info('việc %s: %s', viec_id, kq)
    return kq


def quet(nha_may, kho=None):
    """Một lượt quét hàng đợi (viec.tra_qua_han) rồi dọn thư mục tạm của việc máy thợ (viec_tam.don: việc đọc phiếu chờ quá giờ → lỗi,
    tệp <kho>/.viec_tam/ không còn việc nào giữ thì xóa) → số việc đã đổi; hỏng (CSDL bận…) thì ghi nhật ký, lượt sau quét lại."""
    try:
        with nha_may.begin() as p:
            n = V.tra_qua_han(p)
        n += viec_tam.don(nha_may, getattr(kho, 'goc', None))
    except Exception:                                   # noqa: BLE001 — quét hỏng không được làm chết vòng nhận việc
        nhat_ky.exception('quét hàng đợi hỏng')
        return 0
    if n:
        nhat_ky.warning('quét hàng đợi: %s việc quá hạn thuê đã về hàng / thôi giao', n)
    return n


def vong(nha_may, kho, cac_loai, mot_lan=False, nghi=5):
    """Vòng nhận việc của một làn: quét mỗi QUET_GIAY giây (lượt đầu quét ngay), nhận – làm lần lượt; hàng đợi trống → mot_lan thì
    thôi, không thì nghỉ `nghi` giây."""
    lan_quet = None
    while True:
        if lan_quet is None or time.monotonic() - lan_quet >= QUET_GIAY:
            quet(nha_may, kho)
            lan_quet = time.monotonic()
        if lam_mot_viec(nha_may, kho, cac_loai=cac_loai) is None:
            if mot_lan:
                return
            time.sleep(nghi)


class LanNgan:
    """Tiến trình con làm làn ngắn (`--chi-viec-ngan`); một luồng trông nó: chết (CSDL vừa khởi động lại…) thì mở lại sau NGHI_MO_LAI
    giây — kể cả lúc làn dài đang bận một báo cáo Bước 5 dài."""
    NGHI_MO_LAI = 5

    def __init__(self, nghi, lenh=None):
        self._lenh = lenh or [sys.executable, '-m', 'trung_tam.lam_viec', '--chi-viec-ngan', '--nghi', str(nghi)]
        self._thoi, self._khoa = threading.Event(), threading.Lock()
        self.con = subprocess.Popen(self._lenh)
        threading.Thread(target=self._trong, name='lan_ngan', daemon=True).start()

    def _trong(self):
        while True:
            ma = self.con.wait()
            if self._thoi.wait(self.NGHI_MO_LAI):
                return
            with self._khoa:
                if self._thoi.is_set():
                    return
                nhat_ky.warning('làn việc ngắn thoát (mã %s) — mở lại', ma)
                self.con = subprocess.Popen(self._lenh)

    def thoi(self, cho_giay=60):
        """Dừng tiến trình con (SIGTERM: nó tự trả việc đang làm về hàng), chờ nó thoát."""
        with self._khoa:
            self._thoi.set()
        if self.con.poll() is None:             # systemd đã gửi SIGTERM cho cả tiến trình con; chạy tay thì gửi giúp
            self.con.terminate()
        try:
            self.con.wait(timeout=cho_giay)
        except subprocess.TimeoutExpired:
            self.con.kill()


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.lam_viec', description='Máy làm việc của máy chủ trung tâm (Bước 1, Bước 2, Bước 5, ghi sổ theo dõi nền, đọc mã bìa)')
    p.add_argument('--mot-lan', action='store_true', help='làm hết việc đang chờ (mọi loại, lần lượt) rồi thoát')
    p.add_argument('--nghi', type=float, default=5, help='số giây nghỉ khi hàng đợi trống (mặc định 5)')
    p.add_argument('--chi-viec-ngan', action='store_true', help='chỉ làm làn ngắn: Bước 2, ghi sổ nền, đọc mã bìa (tiến trình con của bản chạy thường)')
    p.add_argument('--viec', type=int, help='chỉ làm việc số này (vòng nhận việc bản Rust đã nhận), đi cùng --lan')
    p.add_argument('--lan', type=int, help='lần nhận của việc --viec')
    a = p.parse_args(argv)
    if (a.viec is None) != (a.lan is None):
        p.error('--viec và --lan đi cùng nhau')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    cau_hinh = CauHinh.tu_moi_truong()
    if not cau_hinh.kho_tep:
        raise SystemExit('Chưa đặt thư mục kho tệp (TRUNG_TAM_KHO_TEP) — báo cáo xuất ra không có chỗ cất, Bước 1 / Bước 2 không có file.')
    dat_tin_hieu()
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
        except (Dung, KeyboardInterrupt):
            return 0
        finally:
            engine.dispose()
    ngan = None
    try:
        if a.mot_lan:
            vong(nha_may, kho, CAC_LOAI, mot_lan=True)
        elif a.chi_viec_ngan:
            vong(nha_may, kho, LAN_NGAN, nghi=a.nghi)
        else:
            ngan = LanNgan(a.nghi)
            vong(nha_may, kho, LAN_DAI, nghi=a.nghi)
        return 0
    except (Dung, KeyboardInterrupt):
        return 0
    finally:
        if ngan is not None:
            ngan.thoi()
        engine.dispose()


if __name__ == '__main__':
    sys.exit(main())
