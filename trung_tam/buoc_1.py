"""Bước 1 trên máy chủ trung tâm (18/11/2026 — người dùng: "chạy bước 1 này giữ nguyên như đang có local đi chứ không có máy thợ gì hết"):
việc `buoc_1` mà trang Chạy bước Excel của bản web xếp (POST /api/v1/dia-ban/{id}/buoc-1) do máy làm việc của máy chủ
(`python -m trung_tam.lam_viec`) nhận và chạy ngay — không qua máy thợ. Bước 1 chỉ đọc / ghi Excel (openpyxl, LibreOffice tính lại công
thức), không OCR, nên chạy được trên máy chủ.

Cùng kế hoạch với lúc còn chạy ở máy thợ (may_tho.ke_hoach / dung_goi_buoc): vùng tạm <gốc>/data/<tỉnh>/<xã>/ có dia_ban.json, thon.json,
Biểu 1 dựng lại từ bảng da_lam (bo_chay.dung_dia_ban) + các file của kế hoạch chép từ kho tệp (file TDP mới / cũ / đã xử lý, kết quả cũ
của phiên, nhật ký quy chủ của bản đồ); chạy scripts/1_process_land_data.py KHÔNG ĐỔI (GTDD_DATA_ROOT trỏ vào vùng tạm); file mới / đổi
trong dot/<phiên>/phan_loai/ vào kho tệp + cây tệp của địa bàn bằng may_tho.ap_ket_qua_tep (file trên máy chủ bị thay trong lúc chạy thì
kết quả sang tên xung đột) — Bước 1 phân loại thì ghi bảng phan_loai_thua (trang Tiến độ, Bản đồ) và xếp Bước 2, như trước.

Nhật ký của script gửi dần vào viec.nhat_ky_truc_tiep mỗi NHIP_NHAT_KY giây (may_tho.ghi_nhat_ky_truc_tiep, kiêm gia hạn) — trang xem
bằng LogView như khối Log của trang trên máy. Việc bị hủy (gia hạn nhận 409 mat_viec) → dừng script cả nhóm tiến trình (LibreOffice con),
không ghi gì. Vùng tạm xóa khi việc kết thúc."""

import fnmatch
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from trung_tam import bo_chay, lich_su
from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam import viec as V
from trung_tam.bo_chay import KhongChayDuoc
from trung_tam.kho_tep import KhongCoTep, bam_file
from trung_tam.loi import LoiApi

LOAI_VIEC = MT.LOAI_BUOC_1
HAN_SCRIPT = 1800                       # giây — Bước 1 một TDP thường dưới vài phút (tính lại công thức bằng LibreOffice)
NHIP_NHAT_KY = 3                        # giây giữa hai lần gửi nhật ký / gia hạn
GIAY_THUE = 600
GIU_NHAT_KY = 6000                      # ký tự nhật ký cuối giữ trong ket_qua (= trung_tam/tho.GIU_NHAT_KY của máy thợ)
CAU_DANG_CHAY = 'Máy chủ đang chạy Bước 1'
nhat_ky_may = logging.getLogger('trung_tam.buoc_1')


def dung_vung_tam(phien, kho, goc, v):
    """Vùng tạm của việc `v` dưới `goc`: gói như máy thợ nhận (may_tho.dung_goi_buoc) rồi chép các file của kế hoạch từ kho tệp vào
    đúng chỗ → nội dung _tho.json (script, doi_so, day, bo_qua, thu_muc_dia_ban, truoc…)."""
    tho = MT.dung_goi_buoc(phien, v, goc)
    for t in tho['tep']:
        dich = goc / t['duong']
        dich.parent.mkdir(parents=True, exist_ok=True)
        try:
            nguon = kho.mo(t['sha256'])
        except KhongCoTep:
            raise KhongChayDuoc(f'Máy chủ thiếu tệp {dich.name} của địa bàn — đưa file đó lên lại rồi chạy lại Bước 1.') from None
        shutil.copyfile(nguon, dich)          # chép, không liên kết: script ghi đè kết quả cũ của phiên, kho tệp không được đổi
    return tho


def _dung(proc):
    """Dừng script và mọi tiến trình con (LibreOffice) của nó."""
    if proc.poll() is not None:
        return
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()


def chay_buoc_1(goc, tho, gui):
    """Chạy scripts/<tho.script> + đối số của kế hoạch (DAT → thư mục địa bàn trong vùng tạm) → (mã thoát, toàn bộ chữ script in ra).
    gui(dòng mới, số thứ tự dòng đầu) mỗi NHIP_NHAT_KY giây (không có dòng mới thì gui([], …) — chỉ gia hạn); gui ném (việc bị hủy) →
    dừng script rồi ném tiếp."""
    cfg, _, _ = SS.loi()
    thu_muc = str(goc / tho['thu_muc_dia_ban'])
    import lenh_rust                       # BANIN_LENH_RUST có buoc-1: lệnh Rust `banin buoc-1` (mặc định Python)
    lenh = lenh_rust.lenh(bo_chay.GOC_DU_AN / 'scripts' / tho['script'], [a.replace(MT.DAT, thu_muc) for a in tho['doi_so']])
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(goc), 'GTDD_DIA_BAN': tho['ma_dia_ban'], 'PYTHONIOENCODING': 'utf-8',
           cfg.KHO_BACKEND_ENV: 'local', 'PYTHONUNBUFFERED': '1'}
    rieng = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == 'win32' else {'start_new_session': True}
    proc = subprocess.Popen(lenh, env=env, cwd=str(bo_chay.GOC_DU_AN), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding='utf-8', errors='replace', **rieng)
    dong = []

    def doc():
        for d in proc.stdout:
            dong.append(d)
    luong = threading.Thread(target=doc, daemon=True)
    luong.start()
    bat_dau, da_gui = time.monotonic(), 0
    try:
        while True:
            try:
                proc.wait(timeout=NHIP_NHAT_KY)
                luong.join(timeout=30)
                xong = True
            except subprocess.TimeoutExpired:
                xong = False
                if time.monotonic() - bat_dau > HAN_SCRIPT:
                    _dung(proc)
                    proc.wait()
                    luong.join(timeout=30)
                    dong.append(f'\n✗ Bước 1 chạy quá {HAN_SCRIPT // 60} phút — đã dừng.\n')
                    return 124, ''.join(dong)
            n = len(dong)
            gui(dong[da_gui:n], da_gui + 1)
            da_gui = n
            if xong:
                return proc.returncode, ''.join(dong)
    except BaseException:
        _dung(proc)
        raise


def cac_tep_ket_qua(goc, tho):
    """File mới / đổi (so với sha256 lúc kéo) trong phạm vi đẩy của kế hoạch → [(đường dẫn trong địa bàn, file trong vùng tạm)] — cùng
    cách chọn với máy thợ (trung_tam/tho.lam_buoc): bỏ file tạm, file ẩn, ~$ của Excel và mẫu bo_qua."""
    thu_muc = goc / tho['thu_muc_dia_ban']
    out = []
    for tien_to in tho['day']:
        goc_day = thu_muc / tien_to
        for f in sorted(goc_day.rglob('*')) if goc_day.is_dir() else ():
            if not f.is_file() or f.suffix.lower() in ('.tmp', '.tam') or f.name.startswith(('~$', '.')):
                continue
            duong = f.relative_to(thu_muc).as_posix()
            if any(fnmatch.fnmatch(duong, m) for m in tho.get('bo_qua') or ()):
                continue
            if tho['truoc'].get(duong) != bam_file(f)[0]:
                out.append((duong, f))
    return out


def lam(nha_may, kho, viec_id, lan_nhan, chay=None):
    """Thực hiện việc `buoc_1` đã nhận (đúng lần nhận `lan_nhan`): dựng vùng tạm → chạy Bước 1 (nhật ký gửi dần) → file kết quả vào kho
    tệp + cây tệp, bảng phan_loai_thua, xếp Bước 2 → báo xong; script lỗi mà không ra file nào thì báo lỗi kèm câu cho người dùng (script
    lỗi mà vẫn ra file: xong kèm `canh_bao`, như máy thợ). → 'xong' | 'loi'."""
    chay = chay or chay_buoc_1
    with tempfile.TemporaryDirectory(prefix='banin_buoc1_') as tam:
        goc = Path(tam)
        bo = []                                                  # đường dẫn trong vùng tạm → tính từ thư mục địa bàn ("dau_vao/excel/…")

        def sach(d):
            for x in bo:
                d = d.replace(x, '')
            return d

        def gui(moi, dau):
            with nha_may.begin() as p:
                MT.ghi_nhat_ky_truc_tiep(p, None, viec_id, lan_nhan, dau, [sach(d.rstrip('\r\n')) for d in moi], GIAY_THUE,
                                         thong_bao=CAU_DANG_CHAY)
        try:
            bat_dau = time.monotonic()
            with nha_may() as p:
                v = p.get(M.Viec, viec_id)
                nguoi_xep = v.nguoi_tao_id
                tho = dung_vung_tam(p, kho, goc, v)
                p.rollback()                                     # nhả kết nối CSDL trong lúc script chạy
            for duong in (goc / tho['thu_muc_dia_ban'], goc):
                for x in dict.fromkeys((str(duong), duong.as_posix())):
                    bo.extend((x + '\\', x + '/', x))
            gui([], 1)
            ma, log = chay(goc, tho, gui)
            log_gon = sach(log or '')[-GIU_NHAT_KY:]
            ket_qua = cac_tep_ket_qua(goc, tho)
            if ma != 0 and not ket_qua:
                with nha_may.begin() as p:
                    V.bao_loi(p, None, viec_id, lan_nhan, bo_chay.cau_loi(log, goc, 'Bước 1'),
                              ket_qua={'nhat_ky': log_gon, 'ma_thoat': ma, 'dong_loi': MT.tom_tat_nhat_ky(log_gon)['dong_loi']})
                return 'loi'
            cac_tep = []
            for duong, f in ket_qua:
                sha256, co, _ = kho.nhap(f)
                cac_tep.append((duong, sha256, co, tho['truoc'].get(duong)))
            with nha_may.begin() as p:
                lich_su.dat_viec(p, nguoi_xep)
                MT.ap_ket_qua_tep(p, None, viec_id, lan_nhan, cac_tep, {
                    'ma_thoat': ma, 'canh_bao': bo_chay.cau_loi(log, goc, 'Bước 1') if ma else '', 'nhat_ky': log_gon,
                    'giay': round(time.monotonic() - bat_dau)}, kho)
            return 'xong'
        except KhongChayDuoc as e:
            cau, log_loi = str(e), e.nhat_ky
        except LoiApi:
            raise                                                 # mất việc (đã hủy / hết hạn thuê): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            nhat_ky_may.exception('lỗi khi làm việc buoc_1 %s', viec_id)
            cau, log_loi = 'Máy chủ gặp lỗi khi chạy Bước 1 — báo quản trị viên.', ''
        with nha_may.begin() as p:
            V.bao_loi(p, None, viec_id, lan_nhan, cau, ket_qua={'nhat_ky': log_loi} if log_loi else None)
        return 'loi'
