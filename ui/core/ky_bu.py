"""
Ký bù đơn đã lưu (12/11/2026, người dùng: "tạo chức năng ký bù" — đơn Lưu vào hồ sơ lúc chưa có chữ ký, người dân ký sau).

Chỉ THÊM chữ ký vào đơn đã lưu, không lưu lại cả hồ sơ: dựng lại "<Mã> - GCN.pdf" từ đúng dữ liệu đã lưu trong sổ đơn (core/so_don —
không lấy ô đang sửa dở trên form) kèm chữ ký, GIỮ NGÀY TRÊN ĐƠN là ngày lưu đơn (người dùng chốt: đơn lưu 11/11 ký bù hôm sau vẫn ghi
ngày 11 tháng 11; đơn đã sửa thì theo ngày Lưu thay đổi gần nhất — ngày in trên đơn hiện có), thay file trong
dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (bản chưa ký dời vào _cu_<giờ>/ của bản ghi sổ đơn — không xóa byte nào), thay bản sao trong
dot/ddk_<thôn>/ho_so/<Mã>/ + sha trong manifest và JSON hồ sơ (don_phien.thay_don). Dòng báo cáo, bảng rà soát, sổ theo dõi, Thông tin
chủ KHÔNG đổi (nội dung đơn không đổi) — khác Lưu thay đổi (gỡ dòng cũ, ghi dòng mới, đơn mang ngày hôm nay). "<Mã> - GT.pdf" không đụng.

Hai nơi gọi: máy chủ giao diện (POST /api/nhap-don/da-luu/ky-bu — chữ ký của phiên đơn: ký trên điện thoại hoặc chọn file ảnh) và máy
chủ tiếp nhận (POST /api/ky-bu/<id> — mục "Ký bù đơn đã lưu" trên điện thoại: chọn đơn trong danh sách chưa ký rồi ký, không cần bấm gì
trên máy tính). Hai tiến trình khác nhau nên khóa bằng FILE trong thư mục bản ghi (một đơn không bị ký bù hai lần cùng lúc).
Bên gọi phải để config đúng địa bàn của `dd` (create_form lấy Kính gửi / địa danh theo config.DIA_BAN): máy chủ giao diện luôn vậy, máy chủ
tiếp nhận gọi config.dat_dia_ban trước. Chỉ chế độ máy. Lỗi: LoiKyBu (mã, câu tiếng Việt, mã HTTP gợi ý); OSError ném nguyên.
"""

import os
import time
from contextlib import contextmanager
from datetime import date, datetime

import config
from core import don_dang_ky as DD
from core import so_don as SD
from ocr import ingest

EVENT = 'ky_bu'
LOCK_FILE = '.ky_bu.khoa'
STALE_LOCK_SECONDS = 300                  # file khóa cũ hơn mức này là của tiến trình đã chết giữa chừng (dựng PDF tối đa ~90 giây)


class LoiKyBu(Exception):
    def __init__(self, ma, cau, http=422):
        super().__init__(cau)
        self.ma, self.cau, self.http = ma, cau, http


def chua_ky(so):
    """Đơn đã lưu còn hiệu lực chưa có chữ ký, ngày mới trước (trong ngày: lưu sau trước) → [(ngày ISO, bản ghi)]."""
    return [(n, r) for n in so.cac_ngay() for r in so.liet_ke_ngay(n) if 'chu_ky' not in (r.get('anh') or [])]


def ngay_don(r):
    """Ngày in trên đơn đã lưu: ngày của lần Lưu / Lưu thay đổi gần nhất (create_form lấy hôm đó làm ngày đơn); không đọc được → hôm nay."""
    luc = [s.get('luc') for s in r.get('su_kien') or [] if s.get('loai') in ('luu', 'sua')]
    for s in (*reversed(luc), r.get('tao_luc')):
        try:
            return date.fromisoformat(str(s)[:10])
        except ValueError:
            continue
    return DD.today()


def _form_data(mau, dl):
    """'du_lieu' của bản ghi (thân trang gửi lúc lưu) → dict create_form nhận — như routers/nhap_don.chuan_bi."""
    d = dict(dl or {})
    form_date = d.pop('thoi_diem_ngay', '')
    if form_date:
        d['thoi_diem'] = date.fromisoformat(form_date)
    for k in (('thua', 'to', 'dia_chi_thua', 'dien_tich', 'loai_dat', 'thoi_diem', 'thoi_han', 'nguon_goc') if mau == 'nnN' else ('cac_thua',)):
        d.pop(k, None)
    return d


@contextmanager
def _lock(folder):
    f = folder / LOCK_FILE
    try:
        fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            cu = time.time() - f.stat().st_mtime
        except OSError:
            cu = 0
        if cu < STALE_LOCK_SECONDS:
            raise LoiKyBu('dang_khoa', 'Đơn này đang được ký bù ở nơi khác — chờ một lát rồi xem lại.', 423) from None
        f.unlink(missing_ok=True)
        fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    try:
        yield
    finally:
        f.unlink(missing_ok=True)


def ky_bu(so, id_, chu_ky, dd, nguon=''):
    """Thêm chữ ký `chu_ky` (bytes PNG nét đen nền trong suốt — may_chu/cccd.chuan_chu_ky) vào đơn đã lưu `id_` của sổ `so`
    (SoDon của địa bàn dd). nguon: ghi vào sự kiện của bản ghi ('máy tính' / tên điện thoại). → {'ma', 'thon', 'ho_ten', 'ngay_don'
    (ISO), 'duong_dan', 'phien' (mã phiên có bản sao đã thay | ''), 'loi_phien' (câu khi chưa thay được bản sao trong phiên — đơn đã ký
    vẫn nằm đúng thư mục hồ sơ)}."""
    from core import don_phien
    try:
        record_dir = so.thu_muc(id_)
        r = so.doc(id_)
    except SD.KhongCo:
        r = None
    if not r or r.get('trang_thai') != SD.DA_LUU:
        raise LoiKyBu('khong_co', 'Không còn đơn đã lưu này — tải lại danh sách.', 404)
    ma, thon, mau = r.get('ma') or '', r.get('thon') or '', r.get('mau') or ''
    with _lock(record_dir):
        r = so.doc(id_)                                        # đọc lại trong khóa: nơi khác vừa ký bù xong
        if 'chu_ky' in (r.get('anh') or []):
            raise LoiKyBu('da_ky', f'Đơn {ma} đã có chữ ký — muốn ký lại thì mở đơn ở trang Nhập đơn đăng ký, ký lại rồi bấm Lưu vào hồ sơ.', 409)
        folder_name = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        try:
            folder = config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY']) / folder_name
        except ValueError as e:
            raise LoiKyBu('khong_co_ho_so', str(e)) from None
        cert_pdf = folder / f'{folder_name} - GCN.pdf'
        if not cert_pdf.is_file():
            raise LoiKyBu('khong_co_ho_so', f'Hồ sơ {folder_name} không còn file đơn trong thư mục đơn đã ký của thôn {thon} — mở đơn ở trang Nhập đơn '
                          'đăng ký rồi bấm Lưu vào hồ sơ.', 409)
        form_date = ngay_don(r)
        try:
            d = {**_form_data(mau, r.get('du_lieu')), 'ngay': form_date, 'chu_ky': chu_ky}
            doc = DD.create_form(mau, d)
        except Exception as e:  # noqa: BLE001 — mẫu Word do người dùng thay: mọi lỗi đọc / điền là "mẫu hỏng" (như routers/nhap_don.dien)
            raise LoiKyBu('mau_loi', f'Không điền được mẫu đơn: {e}') from None
        try:
            pdf = DD.pdf_from_html(DD.form_html(doc, ma))
        except DD.PdfError as e:
            raise LoiKyBu('loi_pdf', str(e)) from None
        temp = cert_pdf.with_name(f'.{cert_pdf.name}.part')
        temp.write_bytes(pdf)
        cu = so.thu_muc_cu(id_)
        try:
            (cu / folder_name).mkdir(parents=True)
            os.replace(cert_pdf, cu / folder_name / cert_pdf.name)               # bản chưa ký (đang mở trong trình xem PDF → lỗi, chưa đổi gì)
        except OSError:
            temp.unlink(missing_ok=True)
            for p in (cu / folder_name, cu):
                try:
                    p.rmdir()
                except OSError:
                    pass
            raise
        os.replace(temp, cert_pdf)
        try:
            phien, loi_phien = don_phien.thay_don(ma, thon, dd), ''
        except don_phien.LoiGhiPhien as e:
            phien, loi_phien = '', f'Đã ký bù nhưng chưa thay được bản sao đơn trong phiên đơn ĐKĐĐ: {e}'
        images = {loai: so.anh(id_, loai) for loai in r.get('anh') or []}
        so.cap_nhat(id_, {}, EVENT, {'ma': ma, 'thon': thon, 'cu': cu.name, 'ngay_don': form_date.isoformat(), 'nguon': nguon},
                    anh={**images, 'chu_ky': chu_ky})
    root = dd.get('DIA_BAN_DIR')
    return {'ma': ma, 'thon': thon, 'ho_ten': r.get('ho_ten') or '', 'ngay_don': form_date.isoformat(), 'phien': phien, 'loi_phien': loi_phien,
            'duong_dan': str(folder.relative_to(root)).replace('\\', '/') if root else str(folder),
            'luc': datetime.now().isoformat(timespec='seconds')}
