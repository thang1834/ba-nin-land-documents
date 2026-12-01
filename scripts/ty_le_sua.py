"""
Tỷ lệ người sửa theo từng trường của bảng Rà soát OCR (CN-8 kế hoạch cải thiện, 01/12/2026) — số đo để đặt ngưỡng "cần xem" theo trường.

Đọc bảng `lich_su` của máy chủ trung tâm (trước / sau từng ô của ra_soat_dong, trigger CSDL ghi): giá trị máy đọc là lần ghi nguồn `ocr`
(máy thợ), lần sửa của người là nguồn `tay` (trang / app), `gop` (gộp bảng chia) và `khoi_phuc` (khôi phục từ Lịch sử); nguồn khác
(Nhập đơn, đẩy dữ liệu, việc nền, sửa thẳng CSDL) không tính. Chỉ dòng đang "Đã kiểm" mới vào số (dòng chưa kiểm chưa ai xem nên chưa
biết ô đúng hay sai); dòng không có lần máy đọc nào trong lich_su (dòng thêm tay, dòng nạp trước 23/11/2026) và dòng bị xóa (người xóa, gộp bảng chia xóa
dòng trùng) chỉ được đếm riêng.

Mỗi trường: số ô máy điền, số ô người sửa (giá trị cuối khác giá trị máy sau khi bỏ khoảng trắng thừa, chuẩn NFC; xóa ô cũng là sửa; đổi chỉ hoa / thường đếm riêng,
không vào số sửa),
tỷ lệ, số ô máy để trống mà người điền thêm. Trường chia ba nhóm: định danh (số phát hành, số vào sổ, ngày cấp, số giấy tờ, ngày sinh),
số (tờ, thửa, diện tích), chữ (còn lại). Máy đọc ghi đè một dòng (thêm lại cùng ID dòng) thì lần trước được chốt rồi tính lại từ đầu.

CHỈ IN SỐ TỔNG HỢP — không bao giờ in giá trị ô, họ tên, số giấy tờ, mã hồ sơ.

Chuỗi kết nối lấy từ biến môi trường TRUNG_TAM_DB_URL (dạng `postgresql+psycopg://…`); kết nối mở ở chế độ chỉ đọc
(default_transaction_read_only), chỉ chạy SELECT. Nên chạy trên bản sao CSDL thật.

Ví dụ (Git Bash, nạp biến trong cùng lệnh, không in giá trị):
  export TRUNG_TAM_DB_URL="$(grep '^TRUNG_TAM_DB_URL=' .secrets/trung_tam.env | tr -d '\\r' | cut -d= -f2-)"; python -X utf8 scripts/ty_le_sua.py
"""
import argparse
import json
import os
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

NGUON_MAY = 'ocr'
NGUON_NGUOI = ('tay', 'gop', 'khoi_phuc')
DA_KIEM = 'Đã kiểm'
NHOM_DINH_DANH = ('C', 'D', 'E', 'I', 'J', 'P', 'AZ')
NHOM_SO = ('T', 'U', 'V', 'W', 'AA', 'AF', 'AK')
TEN_NHOM = {'dinh_danh': 'định danh', 'so': 'số', 'chu': 'chữ'}

CAU_DOC = """
SELECT phien_ocr_id, nhom, ma, viec, nguon, truoc, sau FROM lich_su
WHERE bang = 'ra_soat_dong' AND ma IS NOT NULL
ORDER BY phien_ocr_id, nhom, ma, id"""


def nhom_cua(cot):
    """'dinh_danh' / 'so' / 'chu' của một cột rà soát."""
    return 'dinh_danh' if cot in NHOM_DINH_DANH else 'so' if cot in NHOM_SO else 'chu'


def cot_du_lieu():
    """[(cột, tên)] cột dữ liệu người sửa được của bảng rà soát — đúng DATA_COLUMNS của Bước 4, bỏ cột '_…' của máy."""
    from ocr import review
    return [(c, t) for c, t in review.DATA_COLUMNS if not c.startswith('_')]


def chuan(v):
    """Giá trị ô để so: mọi dạng trống → None (None, '', chữ chỉ có khoảng trắng, {}, [], ngày {"ngay": ''/None}); chữ → NFC, bỏ khoảng
    trắng thừa; còn lại (ngày {"ngay": "yyyy-mm-dd"}, số) → JSON xếp khóa. Máy chủ lưu ô xóa trắng bằng cách bỏ khóa (RS.ma_hoa: '' / None
    → không lưu) nên lịch sử ghi None; các dạng khác chỉ để phòng."""
    if isinstance(v, dict) and set(v) == {'ngay'}:
        v = v['ngay']
    if v is None or v == '' or v == {} or v == []:
        return None
    if isinstance(v, str):
        s = ' '.join(unicodedata.normalize('NFC', v).split())
        return s or None
    return json.dumps(v, sort_keys=True, ensure_ascii=False)


class Dem:
    """Bộ đếm: đọc lần lượt các lần ghi lich_su của ra_soat_dong theo (phiên, bảng, ID dòng, id) — các lần ghi của một dòng đứng liền
    nhau nên chỉ giữ MỘT dòng trong bộ nhớ, chốt khi sang dòng khác, khi máy đọc ghi đè hoặc khi hết (ket_qua). Dòng bị người xóa
    (nguồn không phải máy; kể cả gộp bảng chia xóa dòng trùng) không vào số — ô máy điền ở đó không còn lần sửa nào để so — mà đếm riêng."""

    def __init__(self, cac_cot):
        self.cac_cot = list(cac_cot)
        self.khoa = self.dong = None      # dòng đang đọc: khóa (phiên, bảng, ID dòng) và {'tt', 'xoa', 'o': {cột: [giá trị máy, giá trị hiện tại]}}
        self.so = {c: {'dien': 0, 'sua': 0, 'them': 0, 'hoa': 0} for c in self.cac_cot}
        self.dong_tinh = self.dong_chua_kiem = self.dong_loai = self.dong_khong_may = self.dong_bi_xoa = 0

    def _chot(self, d):
        if not d['o']:
            self.dong_khong_may += 1
            return
        if d['xoa']:
            self.dong_bi_xoa += 1
            return
        if d['tt'] != DA_KIEM:
            if d['tt'] == 'Loại bỏ':
                self.dong_loai += 1
            else:
                self.dong_chua_kiem += 1
            return
        self.dong_tinh += 1
        for c, (may, nay) in d['o'].items():
            if may is not None:
                self.so[c]['dien'] += 1
                if nay != may:
                    chi_hoa = nay is not None and nay.casefold() == may.casefold()
                    self.so[c]['hoa' if chi_hoa else 'sua'] += 1
            elif nay is not None:
                self.so[c]['them'] += 1

    def _dong_moi(self, khoa):
        if self.dong is not None:
            self._chot(self.dong)
        self.khoa, self.dong = khoa, {'tt': '', 'xoa': False, 'o': {}}
        return self.dong

    def them(self, phien_ocr_id, nhom, ma, viec, nguon, truoc, sau):
        khoa = (phien_ocr_id, nhom, ma)
        sau = sau or {}
        d = self.dong if khoa == self.khoa else self._dong_moi(khoa)
        if viec == 'them' and nguon == NGUON_MAY and d['o']:
            d = self._dong_moi(khoa)                # máy đọc ghi đè dòng: chốt lần trước, tính lại từ đầu
        if viec == 'xoa':
            d['xoa'] = nguon != NGUON_MAY           # máy đọc xóa để thêm lại (ghi đè) thì không tính là bị xóa
            return
        if viec == 'them':
            d['xoa'] = False                        # khôi phục dòng đã xóa
        if 'trang_thai' in sau or 'trang_thai' in (truoc or {}):
            d['tt'] = sau.get('trang_thai') or ''
        if nguon == NGUON_MAY:
            doi = self.cac_cot if viec == 'them' else [c for c in self.cac_cot if c in sau or c in (truoc or {})]
            for c in doi:
                v = chuan(sau.get(c))
                d['o'][c] = [v, v]
        elif nguon in NGUON_NGUOI and viec in ('sua', 'them'):
            for c in self.cac_cot:
                if c in d['o'] and (viec == 'them' or c in sau or c in (truoc or {})):
                    d['o'][c][1] = chuan(sau.get(c))

    def ket_qua(self):
        if self.dong is not None:
            self._chot(self.dong)
        self.khoa = self.dong = None
        return self


def doc(ket_noi):
    """Các lần ghi lich_su của ra_soat_dong (phien_ocr_id, nhom, ma, viec, nguon, truoc, sau) theo thứ tự — chỉ SELECT."""
    from sqlalchemy import text
    yield from ket_noi.execute(text(CAU_DOC).execution_options(stream_results=True, yield_per=2000))


def engine_chi_doc(url):
    """Engine mà mọi giao dịch đều chỉ đọc (PostgreSQL default_transaction_read_only) — lỡ có câu ghi cũng bị CSDL từ chối."""
    from sqlalchemy import create_engine
    return create_engine(url, connect_args={'options': '-c default_transaction_read_only=on'})


def tinh(cac_lan, cac_cot):
    dem = Dem([c for c, _ in cac_cot])
    for r in cac_lan:
        dem.them(*r)
    return dem.ket_qua()


def _ty_le(sua, dien):
    return f'{100 * sua / dien:.1f} %' if dien else '—'


def bang(dem, cac_cot):
    """Các dòng chữ của bảng tổng hợp (chỉ số đếm)."""
    ra = [f'Dòng Đã kiểm được tính: {dem.dong_tinh}; bỏ qua: chưa kiểm {dem.dong_chua_kiem}, loại bỏ {dem.dong_loai}, '
          f'đã xóa {dem.dong_bi_xoa}, không có lần máy đọc {dem.dong_khong_may}', '',
          f'{"Cột":<4} {"Trường":<36} {"Nhóm":<10} {"Máy điền":>9} {"Người sửa":>10} {"Tỷ lệ":>8} {"Người thêm":>11} {"Chỉ hoa/thường":>15}']
    tong = {n: {'dien': 0, 'sua': 0, 'them': 0, 'hoa': 0} for n in (*TEN_NHOM, 'tat_ca')}
    for c, ten in cac_cot:
        s = dem.so[c]
        for n in (nhom_cua(c), 'tat_ca'):
            for k in s:
                tong[n][k] += s[k]
        ra.append(f'{c:<4} {ten[:36]:<36} {TEN_NHOM[nhom_cua(c)]:<10} {s["dien"]:>9} {s["sua"]:>10} {_ty_le(s["sua"], s["dien"]):>8} '
                  f'{s["them"]:>11} {s["hoa"]:>15}')
    ra.append('')
    for n, s in tong.items():
        ten = 'Tất cả' if n == 'tat_ca' else 'Nhóm ' + TEN_NHOM[n]
        ra.append(f'{"":<4} {ten:<36} {"":<10} {s["dien"]:>9} {s["sua"]:>10} {_ty_le(s["sua"], s["dien"]):>8} {s["them"]:>11} {s["hoa"]:>15}')
    return ra


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    url = os.environ.get('TRUNG_TAM_DB_URL', '').strip()
    if not url:
        print('Chưa đặt biến môi trường TRUNG_TAM_DB_URL (chuỗi kết nối CSDL, nên là bản sao CSDL thật).', file=sys.stderr)
        return 2
    engine = None
    try:
        engine = engine_chi_doc(url)
        cac_cot = cot_du_lieu()
        with engine.connect() as kn:
            dem = tinh(doc(kn), cac_cot)
    except Exception as e:      # mọi lỗi (URL sai cú pháp, thiếu driver, mất kết nối…): chỉ in TÊN lớp lỗi — thông điệp có thể chứa chuỗi kết nối
        loai = type(getattr(e, 'orig', None) or e).__name__
        print(f'Không đọc được CSDL ({loai}) — kiểm tra TRUNG_TAM_DB_URL (đúng cú pháp, đủ driver) và quyền đọc bảng lich_su.', file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    print('\n'.join(bang(dem, cac_cot)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
