"""python -m trung_tam.lam_viec [--mot-lan] [--nghi 5] — máy làm việc CỦA MÁY CHỦ: nhận việc trong hàng đợi (trung_tam/viec.py) mà máy
chủ tự làm được rồi thực hiện: `bao_cao` (Bước 5 — trung_tam/bo_chay.py), `buoc_1` (Bước 1 phân loại / tách theo thôn mà trang Chạy
bước Excel của bản web xếp — trung_tam/buoc_1.py, 18/11/2026: không qua máy thợ nữa), `buoc_2` (Bước 2: thêm thửa vào sổ theo dõi —
trung_tam/buoc_2.py — tự xếp khi Bước 1 phân loại xong), `update_number` (ghi sổ theo dõi nền sau khi lưu ở Rà soát — trung_tam/so_nen.py),
`doc_bia` (đọc mã từ bìa hồ sơ Tiếp nhận bằng RapidOCR — trung_tam/tiep_nhan.lam_doc_bia, KT-5 28/11/2026: trước đó chạy trong tiến
trình API), `do_gt` (dò thẻ trang GT — tiep_nhan.lam_do_gt) và `sheet_bcn` (đưa file Báo cáo ngày lên Google Sheet —
routers/tien_do_bao_cao_ngay.lam_dong_bo), `delete_image` (xóa khỏi đĩa ảnh Dọn ảnh cũ vừa bỏ — tiep_nhan.lam_xoa_anh) — ba loại sau chỉ có khi TRUNG_TAM_NEN_HANG_VIEC=1 (viec.nen_qua_hang, KT-5 phần 2). Việc cần
máy quản trị (OCR, đọc DGN) do máy "thợ" nhận qua API, không qua tiến trình này.

HAI LÀN (KT-4, 28/11/2026): làn dài (LAN_DAI: Bước 5, Bước 1) chạy trong tiến trình này, làn ngắn (LAN_NGAN: Bước 2, ghi sổ nền, đọc bìa,
dò thẻ GT, Sheet Báo cáo ngày) trong
một tiến trình con (`--chi-viec-ngan`, tự chạy lại khi chết) — ghi sổ nền không phải chờ một báo cáo Bước 5 dài. Mỗi làn làm lần lượt
từng việc của nó; Bước 5 và Bước 2 / ghi sổ nền của cùng một sổ có thể chạy cùng lúc: mỗi bên chỉ ghi ô nó đổi khi ô đó còn giá trị lúc
nó đọc (theo_doi.ap_tu_file / ap_so, như người đang sửa sổ), giao dịch cuối ghi sổ đi lần lượt theo địa bàn (theo_doi.khoa_ghi_so).
Tiến trình riêng chứ không luồng: ghi sổ nền đổi hằng của scripts/config trong tiến trình (so_nen._config_dia_ban).

Mỗi làn quét hàng đợi mỗi SCAN_SECONDS giây (viec.tra_qua_han): việc quá hạn thuê lâu về lại hàng chờ dù không máy nào hỏi việc.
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
from trung_tam import tiep_nhan as INTAKE
from trung_tam import mo_hinh as MODELS
from trung_tam import viec as V
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine, tao_nha_may
from trung_tam import kho_drive
from trung_tam.loi import LoiApi
from trung_tam.routers import tien_do_bao_cao_ngay as DAILY_REPORT

CAC_LOAI = (bo_chay.LOAI_VIEC, buoc_1.LOAI_VIEC, buoc_2.LOAI_VIEC, so_nen.LOAI_VIEC, INTAKE.LOAI_VIEC_BIA, INTAKE.LOAI_VIEC_GT, DAILY_REPORT.LOAI_VIEC_SHEET,
            INTAKE.LOAI_VIEC_XOA_ANH)
LAN_DAI = (bo_chay.LOAI_VIEC, buoc_1.LOAI_VIEC)
LAN_NGAN = (buoc_2.LOAI_VIEC, so_nen.LOAI_VIEC, INTAKE.LOAI_VIEC_BIA, INTAKE.LOAI_VIEC_GT, DAILY_REPORT.LOAI_VIEC_SHEET, INTAKE.LOAI_VIEC_XOA_ANH)
SCAN_SECONDS = 60
logger = logging.getLogger('trung_tam.lam_viec')


class Dung(BaseException):
    """SIGTERM tới giữa chừng: thoát khỏi việc đang làm. BaseException để `except Exception` trong thân việc (báo lỗi việc) không bắt."""


def _raise_stop(signum, _frame):
    signal.signal(signum, signal.SIG_IGN)            # tín hiệu thứ hai (systemd gửi lại, Ctrl+C lần nữa) không cắt ngang lúc đang trả việc
    raise Dung()


def dat_tin_hieu():
    """SIGTERM (và SIGBREAK của Windows — Ctrl+Break, để thử trên máy) → ném Dung ở luồng chính."""
    for name in ('SIGTERM', 'SIGBREAK'):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _raise_stop)


def _return_to_queue(session_factory, job_id, claim):
    """Trả việc đang giữ về hàng (viec.tra_lai). Hỏng thì chỉ ghi nhật ký: việc sẽ về hàng khi hết hạn thuê."""
    try:
        with session_factory.begin() as session:
            if V.tra_lai(session, None, job_id, claim):
                logger.warning('việc %s: dừng giữa chừng — đã trả về hàng đợi', job_id)
    except Exception:                                   # noqa: BLE001 — đang thoát: không được che lỗi gốc
        logger.exception('việc %s: không trả được về hàng đợi', job_id)


def lam_mot_viec(session_factory, store, run_step=None, cac_loai=CAC_LOAI):
    """Nhận một việc thuộc `cac_loai` và làm xong nó → 'xong' | 'loi' | 'mat_viec', hoặc None khi hàng đợi không có gì cho máy chủ.
    run_step: hàm chạy script thay cho bản thật của loại việc nhận được (test)."""
    claimed = None
    try:
        with session_factory.begin() as session:
            job = V.nhan(session, None, cac_loai, giay_thue=bo_chay.GIAY_THUE)
            if job is None:
                return None
            claimed = job.id, job.so_lan_nhan, job.loai
        logger.info('nhận việc %s loại %s (lần %s)', *claimed)
        return lam_da_nhan(session_factory, store, *claimed, run_step)
    except (Dung, KeyboardInterrupt):
        if claimed:
            _return_to_queue(session_factory, *claimed[:2])
        raise


def lam_da_nhan(session_factory, store, job_id, claim, kind, run_step=None):
    """Làm việc `job_id` mà máy làm việc của máy chủ đã nhận (lần nhận `claim`) → 'xong' | 'loi' | 'mat_viec'. Dừng giữa chừng
    (Dung / Ctrl+C) → trả việc về hàng rồi ném tiếp."""
    try:
        if kind == buoc_1.LOAI_VIEC:
            result = buoc_1.lam(session_factory, store, job_id, claim, run_step)
        elif kind == buoc_2.LOAI_VIEC:
            result = buoc_2.lam(session_factory, store, job_id, claim, run_step)
        elif kind == so_nen.LOAI_VIEC:
            result = so_nen.lam(session_factory, store, job_id, claim, run_step)
        elif kind == INTAKE.LOAI_VIEC_BIA:
            result = INTAKE.lam_doc_bia(session_factory, store, job_id, claim)
        elif kind == INTAKE.LOAI_VIEC_GT:
            result = INTAKE.lam_do_gt(session_factory, store, job_id, claim)
        elif kind == INTAKE.LOAI_VIEC_XOA_ANH:
            result = INTAKE.lam_xoa_anh(session_factory, store, job_id, claim)
        elif kind == DAILY_REPORT.LOAI_VIEC_SHEET:
            result = DAILY_REPORT.lam_dong_bo(session_factory, store, job_id, claim)
        else:
            result = bo_chay.lam_bao_cao(session_factory, store, job_id, claim, run_step or bo_chay.chay_buoc_5)
    except LoiApi as error:                         # việc bị hủy / máy khác đã nhận trong lúc làm: bỏ kết quả
        logger.warning('việc %s: %s', job_id, error.loi)
        return 'mat_viec'
    except (Dung, KeyboardInterrupt):
        _return_to_queue(session_factory, job_id, claim)
        raise
    logger.info('việc %s: %s', job_id, result)
    return result


def quet(session_factory, store=None):
    """Một lượt quét hàng đợi (viec.tra_qua_han) rồi dọn thư mục tạm của việc máy thợ (viec_tam.don: việc đọc phiếu chờ quá giờ → lỗi,
    tệp <kho>/.viec_tam/ không còn việc nào giữ thì xóa) → số việc đã đổi; hỏng (CSDL bận…) thì ghi nhật ký, lượt sau quét lại."""
    try:
        with session_factory.begin() as session:
            changed = V.tra_qua_han(session)
        changed += viec_tam.don(session_factory, getattr(store, 'goc', None))
    except Exception:                                   # noqa: BLE001 — quét hỏng không được làm chết vòng nhận việc
        logger.exception('quét hàng đợi hỏng')
        return 0
    if changed:
        logger.warning('quét hàng đợi: %s việc quá hạn thuê đã về hàng / thôi giao', changed)
    return changed


def vong(session_factory, store, cac_loai, mot_lan=False, idle_seconds=5):
    """Vòng nhận việc của một làn: quét mỗi SCAN_SECONDS giây (lượt đầu quét ngay), nhận – làm lần lượt; hàng đợi trống → mot_lan thì
    thôi, không thì nghỉ `idle_seconds` giây."""
    last_scan = None
    while True:
        if last_scan is None or time.monotonic() - last_scan >= SCAN_SECONDS:
            quet(session_factory, store)
            last_scan = time.monotonic()
        if lam_mot_viec(session_factory, store, cac_loai=cac_loai) is None:
            if mot_lan:
                return
            time.sleep(idle_seconds)


class LanNgan:
    """Tiến trình con làm làn ngắn (`--chi-viec-ngan`); một luồng trông nó: chết (CSDL vừa khởi động lại…) thì mở lại sau NGHI_MO_LAI
    giây — kể cả lúc làn dài đang bận một báo cáo Bước 5 dài."""
    NGHI_MO_LAI = 5

    def __init__(self, idle_seconds, lenh=None):
        self._command = lenh or [sys.executable, '-m', 'trung_tam.lam_viec', '--chi-viec-ngan', '--nghi', str(idle_seconds)]
        self._stop_event, self._lock = threading.Event(), threading.Lock()
        self.con = subprocess.Popen(self._command)
        threading.Thread(target=self._watch, name='lan_ngan', daemon=True).start()

    def _watch(self):
        while True:
            exit_code = self.con.wait()
            if self._stop_event.wait(self.NGHI_MO_LAI):
                return
            with self._lock:
                if self._stop_event.is_set():
                    return
                logger.warning('làn việc ngắn thoát (mã %s) — mở lại', exit_code)
                self.con = subprocess.Popen(self._command)

    def thoi(self, cho_giay=60):
        """Dừng tiến trình con (SIGTERM: nó tự trả việc đang làm về hàng), chờ nó thoát."""
        with self._lock:
            self._stop_event.set()
        if self.con.poll() is None:             # systemd đã gửi SIGTERM cho cả tiến trình con; chạy tay thì gửi giúp
            self.con.terminate()
        try:
            self.con.wait(timeout=cho_giay)
        except subprocess.TimeoutExpired:
            self.con.kill()


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trung_tam.lam_viec', description='Máy làm việc của máy chủ trung tâm (Bước 1, Bước 2, Bước 5, ghi sổ theo dõi nền, đọc mã bìa)')
    parser.add_argument('--mot-lan', action='store_true', help='làm hết việc đang chờ (mọi loại, lần lượt) rồi thoát')
    parser.add_argument('--nghi', type=float, default=5, help='số giây nghỉ khi hàng đợi trống (mặc định 5)')
    parser.add_argument('--chi-viec-ngan', action='store_true', help='chỉ làm làn ngắn: Bước 2, ghi sổ nền, đọc mã bìa (tiến trình con của bản chạy thường)')
    parser.add_argument('--viec', type=int, help='chỉ làm việc số này (vòng nhận việc bản Rust đã nhận), đi cùng --lan')
    parser.add_argument('--lan', type=int, help='lần nhận của việc --viec')
    args = parser.parse_args(argv)
    if (args.viec is None) != (args.lan is None):
        parser.error('--viec và --lan đi cùng nhau')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    config = CauHinh.tu_moi_truong()
    if not config.kho_tep:
        raise SystemExit('Chưa đặt thư mục kho tệp (TRUNG_TAM_KHO_TEP) — báo cáo xuất ra không có chỗ cất, Bước 1 / Bước 2 không có file.')
    dat_tin_hieu()
    engine = tao_engine(config.db_url)
    session_factory, store = tao_nha_may(engine), kho_drive.tao_kho(config)
    if args.viec is not None:
        try:
            with session_factory() as session:
                job = session.get(MODELS.Viec, args.viec)
                held = (job is not None and job.loai in CAC_LOAI and job.trang_thai == 'dang_lam' and job.thiet_bi_nhan_id is None
                       and job.so_lan_nhan == args.lan)
                kind = job.loai if job is not None else None
            if not held:
                logger.warning('việc %s: máy làm việc không còn giữ lần nhận %s — không làm', args.viec, args.lan)
                return 0
            lam_da_nhan(session_factory, store, args.viec, args.lan, kind)
            return 0
        except (Dung, KeyboardInterrupt):
            return 0
        finally:
            engine.dispose()
    short_lane = None
    try:
        if args.mot_lan:
            vong(session_factory, store, CAC_LOAI, mot_lan=True)
        elif args.chi_viec_ngan:
            vong(session_factory, store, LAN_NGAN, idle_seconds=args.nghi)
        else:
            short_lane = LanNgan(args.nghi)
            vong(session_factory, store, LAN_DAI, idle_seconds=args.nghi)
        return 0
    except (Dung, KeyboardInterrupt):
        return 0
    finally:
        if short_lane is not None:
            short_lane.thoi()
        engine.dispose()


if __name__ == '__main__':
    sys.exit(main())
