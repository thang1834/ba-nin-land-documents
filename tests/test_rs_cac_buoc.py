"""Rà soát — các bước xử lý: Bước 2 (dòng thiếu Mã tờ-thửa), đơn Word Bước 3, Bước 0 / Bước 4 OCR và pool tiến trình, Bước 5, giờ hiển thị và trang Báo cáo ngày.

Gộp ngày 02/11/2026 từ 6 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c1b_buoc2_nan.py
- test_rs_c1b_don_word.py
- test_rs_c2c_buoc4_ocr.py
- test_rs_c2rv_buoc4_pool.py
- test_rs_c2c_buoc5.py
- test_rs_c4a_bao_cao_gio.py"""

import calendar
import concurrent.futures
import io
import json
import re
import sys
import time
import warnings
from concurrent.futures.process import BrokenProcessPool
from datetime import date

import config
import kho
import openpyxl
import pandas as pd
import pytest
from docx import Document
from kho import khoa
from kho.loi import KhoLoi
from ocr import ingest, review
from PIL import Image

from conftest import load_script, ROOT
from test_bao_cao_ngay import _mau_gia, _phan_loai_gia, THUA
from test_buoc3 import _chay, _don, _so
from test_giao_dien_kho import _RunnerGia, DB, THANH_BEN
from test_ocr_dot import _pdf_trang
import test_giao_dien_kho

sys.path.insert(0, str(ROOT / 'ui'))

from core import kho_ui, tien_trinh  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c1b_buoc2_nan.py
T = load_script('2_gcn_tracker.py')
COT = [c for c in T.SOURCE_COLUMNS if c not in ('Loại đất', 'Sheet nguồn')]      # hai cột này read_source tự thêm theo sheet
DU = {'Mã loại đất': 'ODT', 'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 100, 'Địa chỉ thửa đất chi tiết': 'TDP X', 'TDP': 'X'}
DONG = [
    {**DU, 'Mã tờ-thửa': '1_1', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1, 'Tên chủ': 'Nguyễn Văn Giả', 'Thông tin chủ': 'Nguyễn Văn Giả'},
    {**DU, 'Mã tờ-thửa': '', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': None, 'Tên chủ': 'Trần Thị Giả', 'Thông tin chủ': 'Trần Thị Giả'},
    {**DU, 'Mã tờ-thửa': None, 'Số tờ bản đồ': None, 'Số thứ tự thửa đất': 5, 'Tên chủ': 'Lê Văn Giả', 'Thông tin chủ': 'Lê Văn Giả'},
]


def _nguon(path, rows=DONG):
    """PHAN_LOAI_DAT.xlsx giả: sheet 'Đất ở - Có chủ' tiêu đề 2 dòng (Bước 1 ghi dòng tên sheet rồi dòng cột; read_source header=1).
    Dòng 2 và 3 thiếu tờ hoặc thửa nên Mã tờ-thửa trống đúng như get_plot_key của Bước 1."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đất ở - Có chủ'
    ws.append(['ĐẤT Ở - CÓ CHỦ'] + [None] * (len(COT) - 1))
    ws.append(COT)
    for r in rows:
        ws.append([r.get(c) for c in COT])
    wb.save(path)
    return path


class TestC1bBuoc2Nan:
    """Rà soát C1b — T8-101 / T1-104: Bước 2 (scripts/2_gcn_tracker.read_source) lọc dòng thiếu Mã tờ-thửa bằng chuỗi 'nan' — pandas 3
    astype(str) giữ NaN nên dòng không khóa (Bước 1 "Thiếu khóa (giữ để rà soát)", dòng Tổng gõ tay) lọt vào sổ theo dõi và bị báo "khóa
    lặp" giả. Chép từ bộ test tái lập của đợt rà soát (test_rs_t8a_tracker_nan.py, test_rs_t1a_so_theo_doi.py), giữ ID trong tên hàm;
    `test_control_*` xanh trước và sau khi sửa. Chỉ dữ liệu giả."""

    def test_read_source_bo_dong_thieu_ma_to_thua(self, tmp_path, capsys):
        """T8-101: hành vi đúng (như pandas 2): read_source chỉ trả dòng có khóa ('1_1'), không in '⚠ … khóa lặp'; báo số dòng bị bỏ.
        pandas 3: hai dòng khóa NaN đi qua bộ lọc, duplicated() coi NaN == NaN → báo 'khóa lặp', giữ dòng NaN đầu."""
        src = T.read_source(_nguon(tmp_path / 'PHAN_LOAI_DAT.xlsx'))
        out = capsys.readouterr().out
        khoa = [None if pd.isna(k) else k for k in src['Mã tờ-thửa']]
        assert khoa == ['1_1'] and 'khóa lặp' not in out, f'khóa trong nguồn sau lọc: {khoa}; log: {out.strip()!r}'
        assert 'Bỏ 2 dòng thiếu Mã tờ-thửa' in out, out

    def test_so_theo_doi_khong_co_dong_trong_khoa(self, tmp_path, monkeypatch, capsys):
        """T8-101 (đầu-cuối): chạy Bước 2 trên máy với nguồn trên → sổ THEO_DOI_GCN.xlsx không được có dòng trống Mã tờ-thửa."""
        import kho
        monkeypatch.delenv(kho.VIEC_ENV, raising=False)
        nguon, so = _nguon(tmp_path / 'PHAN_LOAI_DAT.xlsx'), tmp_path / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
        monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(nguon), '--tracker', str(so)])
        T.main()
        ws = openpyxl.load_workbook(so, read_only=True)[T.TRACKER_SHEET]
        rows = list(ws.iter_rows(values_only=True))
        c = rows[0].index('Mã tờ-thửa')
        khoa = [r[c] for r in rows[1:] if any(v not in (None, '') for v in r)]
        assert all(k not in (None, '') for k in khoa), f'sổ có dòng không khóa: {khoa}'
        assert khoa == ['1_1']

    def test_control_gia_dinh_pandas2_infer_string_tat(self, tmp_path, capsys):
        """CONTROL: cùng mã, tắt future.infer_string (ngữ nghĩa pandas 2: astype(str) → 'nan') thì bộ lọc loại đúng hai dòng thiếu khóa
        và không báo khóa lặp."""
        p = _nguon(tmp_path / 'PHAN_LOAI_DAT.xlsx')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            with pd.option_context('future.infer_string', False):
                src = T.read_source(p)
        assert list(src['Mã tờ-thửa']) == ['1_1'] and 'khóa lặp' not in capsys.readouterr().out

    def test_t1_104_nguon_thieu_ma_to_thua_lot_vao_so(self, tmp_path):
        """T1-104: dòng không có Mã tờ-thửa (dòng Tổng cuối sheet, dòng gõ tay thiếu mã) lọt qua bộ lọc `.ne('nan')` trên pandas 3.
        ĐÚNG mong đợi: chỉ còn các dòng có mã."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Đất ở - Có chủ'
        ws.append(['ĐẤT Ở - CÓ CHỦ'])
        ws.append(['Mã tờ-thửa', 'TDP', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Mã loại đất', 'Tên loại đất', 'Diện tích', 'Tên chủ',
                   'Thông tin chủ', 'Địa chỉ thửa đất chi tiết'])
        ws.append(['1_1', 'X', 1, 1, 'ODT', 'Đất ở tại đô thị', 100.0, 'Nguyễn Văn A', 'Nguyễn Văn A', 'TDP X'])
        ws.append([None, 'X', None, None, None, None, 100.0, 'Tổng', None, None])
        wb.save(tmp_path / 'PHAN_LOAI_DAT.xlsx')
        src = T.read_source(tmp_path / 'PHAN_LOAI_DAT.xlsx')
        assert list(src['Mã tờ-thửa']) == ['1_1'], f'khóa trống lọt vào nguồn: {list(src["Mã tờ-thửa"])}'


# ======================================================================== từ test_rs_c1b_don_word.py
class TestC1bDonWord:
    """Rà soát C1b — đơn Word Bước 3 (scripts/3_generate_forms.py): tên file đơn trùng nhau giữa hai chủ cùng tên khác CCCD (T1-305, T8-104)
    và đơn người dùng đã sửa tay trong Word bị sinh lại đè lên (T1-306 — chốt 29/10/2026: dời đơn cũ khác nội dung sang
    bieu_mau/_cu_<giờ>/ trước khi ghi). Chép từ bộ test tái lập của đợt rà soát (test_rs_t1_don_word.py, test_rs_t8a_buoc3.py), giữ ID
    trong tên hàm; control là tests/test_buoc3.py::test_don_khong_tao_lai_doi_sang_cu. Dữ liệu toàn bịa."""

    def test_hai_chu_cung_ten_khac_cccd_cung_so_thua_don_sau_de_don_truoc(self, tmp_path, monkeypatch, capsys):
        """T1-305: tên đơn NN nhiều thửa `Don_<tên>_<n>_thua.docx` không chứa CCCD hay tờ-thửa → hai chủ CÙNG TÊN, cùng số thửa ghi cùng
        một tên file; doc.save đè lặng lẽ, `created` đếm 2, LY_DO_CHUA_TAO không ghi gì.
        ĐÚNG mong đợi: mỗi chủ một đơn (tên file phân biệt). Từ 06/11/2026 sổ không còn Số CCCD: NN gộp theo tên chủ xác minh + xã cũ (Xã 3 cấp
        — sổ bỏ cột TDP cùng ngày), hai chủ cùng tên ở hai xã cũ ra hai đơn, đơn sau thêm _<Xã 3 cấp>."""
        monkeypatch.delenv(kho.VIEC_ENV, raising=False)
        so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
        nn = {'Loại đất': 'Đất nông nghiệp', 'Mã loại đất': 'LUC', 'Chủ sử dụng xác minh': 'Nguyễn Văn Hùng'}
        _so(so, {**nn, 'Xã 3 cấp': 'Xã X'}, {**nn, 'Xã 3 cấp': 'Xã X'},
            {**nn, 'Xã 3 cấp': 'Xã Y', 'Địa chỉ thửa đất chi tiết': 'TDP Y'}, {**nn, 'Xã 3 cấp': 'Xã Y', 'Địa chỉ thửa đất chi tiết': 'TDP Y'})
        _chay(monkeypatch, so, out)
        ra = capsys.readouterr().out
        don = _don(out / 'nong_nghiep_1chunhieuthua')
        ly_do = pd.read_excel(out / 'LY_DO_CHUA_TAO_p1.xlsx', sheet_name=None)
        so_dong_ly_do = sum(len(df) for df in ly_do.values())
        assert 'NN 1 chủ nhiều thửa' in ra and '(2 đơn)' in ra, ra            # script báo đã tạo 2 đơn
        assert len(don) == 2, f'thư mục chỉ còn {don} (script báo 2 đơn, LY_DO có {so_dong_ly_do} dòng) — đơn của một chủ bị đè lặng lẽ'
        assert don == ['Don_Nguyễn_Văn_Hùng_2_thua.docx', 'Don_Nguyễn_Văn_Hùng_2_thua_Xã_Y.docx']
        assert 'TDP Y' in '\n'.join(c.text for t in Document(out / 'nong_nghiep_1chunhieuthua' / don[1]).tables
                                    for r in t.rows for c in r.cells) + '\n'.join(
            p.text for p in Document(out / 'nong_nghiep_1chunhieuthua' / don[1]).paragraphs)
        assert 'trùng tên' in ra
        _chay(monkeypatch, so, out)                                            # chạy lại, sổ không đổi: tên giữ nguyên, không dời gì
        assert _don(out / 'nong_nghiep_1chunhieuthua') == don and not list(out.glob('_cu_*'))

    def test_hai_chu_cung_ten_khac_cccd_cung_so_thua_de_don(self, tmp_path, monkeypatch, capsys):
        """T8-104: hai chủ nông nghiệp cùng tên 'Nguyễn Văn Giả', mỗi người 2 thửa → cùng tên file Don_Nguyễn_Văn_Giả_2_thua.docx.
        Hành vi đúng: 2 đơn (tên file phân biệt) khớp số đếm. Từ 06/11/2026 (sổ không còn Số CCCD) phân biệt theo xã cũ (Xã 3 cấp); cùng tên cùng xã cũ
        thì gộp một đơn nhiều thửa (người dùng chốt: gộp theo tên chủ xác minh + thôn)."""
        monkeypatch.delenv(kho.VIEC_ENV, raising=False)
        so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
        nn = {'Loại đất': 'Đất nông nghiệp', 'Mã loại đất': 'LUC', 'Chủ sử dụng xác minh': 'Nguyễn Văn Giả'}
        _so(so, {**nn, 'Xã 3 cấp': 'Xã X'}, {**nn, 'Xã 3 cấp': 'Xã X'}, {**nn, 'Xã 3 cấp': 'Xã Y'}, {**nn, 'Xã 3 cấp': 'Xã Y'})
        _chay(monkeypatch, so, out)
        log = capsys.readouterr().out
        don = _don(out / 'nong_nghiep_1chunhieuthua')
        assert '(2 đơn)' in log
        assert len(don) == 2, f'log đếm 2 đơn nhưng trên đĩa chỉ có {don}'
        so2, out2 = tmp_path / 'so2.xlsx', tmp_path / 'bm2'
        _so(so2, {**nn, 'Xã 3 cấp': 'Xã X'}, {**nn, 'Xã 3 cấp': 'Xã X', 'Chủ sử dụng xác minh': ' nguyễn  văn giả '}, {**nn, 'Xã 3 cấp': 'Xã X'})
        _chay(monkeypatch, so2, out2)
        assert _don(out2 / 'nong_nghiep_1chunhieuthua') == ['Don_Nguyễn_Văn_Giả_3_thua.docx']

    def test_don_sua_tay_trong_word_bi_sinh_lai_de_len_khong_co_ban_o_cu(self, tmp_path, monkeypatch, capsys):
        """T1-306: generate() → doc.save(out_path) đè đơn CÙNG TÊN đang có; doi_don_cu chỉ dời đơn KHÔNG tạo lại. Sổ không đổi nên tên đơn
        giữ nguyên → đơn người dùng đã sửa tay trong Word bị thay bằng bản sinh lại, không có bản ở `_cu_`.
        ĐÚNG mong đợi (chốt): đơn đang có khác nội dung bản sinh lại thì dời vào `_cu_<giờ>/<thư mục>/` trước khi ghi; đơn không đổi thì
        để nguyên (không dời)."""
        monkeypatch.delenv(kho.VIEC_ENV, raising=False)
        so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
        _so(so, {'Chủ sử dụng xác minh': 'A'}, {'Chủ sử dụng xác minh': 'B'})
        _chay(monkeypatch, so, out)
        don = out / 'dat_o' / 'Don_A_To1_Thua1.docx'
        assert don.exists()
        d = Document(don)
        d.add_paragraph('GHI CHÚ SỬA TAY TRONG WORD')
        d.save(don)
        capsys.readouterr()

        _chay(monkeypatch, so, out)                                             # chạy lại Bước 3, sổ không đổi

        van_ban = '\n'.join(p.text for p in Document(don).paragraphs)
        ban_cu = sorted(f for f in out.rglob('*.docx') if '_cu_' in f.as_posix())
        assert 'GHI CHÚ SỬA TAY TRONG WORD' in van_ban or ban_cu, 'đơn sửa tay bị ghi đè lặng lẽ, không có bản cũ ở _cu_'
        assert [f.relative_to(out).parts[1:] for f in ban_cu] == [('dat_o', 'Don_A_To1_Thua1.docx')]     # chỉ đơn đã sửa, không dời đơn B
        assert 'GHI CHÚ SỬA TAY TRONG WORD' in '\n'.join(p.text for p in Document(ban_cu[0]).paragraphs)
        assert 'GHI CHÚ SỬA TAY TRONG WORD' not in van_ban                       # đơn hiện hành là bản sinh từ sổ
        assert '1 đơn đang có khác bản vừa tạo' in capsys.readouterr().out

    def test_t1_306_chi_khac_ngay_lap_thi_khong_doi(self, tmp_path, monkeypatch):
        """T1-306 (bổ sung): đơn đang có chỉ khác bản sinh lại ở ngày lập (chạy lại Bước 3 hôm khác) → không dời sang _cu_, ghi đơn mới."""
        import re
        monkeypatch.delenv(kho.VIEC_ENV, raising=False)
        so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
        _so(so, {'Chủ sử dụng xác minh': 'A'})
        _chay(monkeypatch, so, out)
        don = out / 'dat_o' / 'Don_A_To1_Thua1.docx'
        d, ngay = Document(don), re.compile(r'ngày\s*\d{1,2}\s*tháng\s*\d{1,2}\s*năm\s*\d{4}')
        doi = 0
        for p in [p for t in d.tables for r in t.rows for c in r.cells for p in c.paragraphs] + list(d.paragraphs):
            if ngay.search(p.text) and p.runs:
                p.runs[0].text, doi = ngay.sub('ngày 1 tháng 1 năm 2020', p.text), doi + 1
                for r in p.runs[1:]:
                    r.text = ''
        assert doi
        d.save(don)
        _chay(monkeypatch, so, out)
        assert not list(out.glob('_cu_*'))
        assert '2020' not in '\n'.join(c.text for t in Document(don).tables for r in t.rows for c in r.cells)


# ======================================================================== từ test_rs_c2c_buoc4_ocr.py
# ---------------------------------------------------------------- T8-901: Bước 0 nêu tên PDF hỏng
def _pdf_hop_le():
    buf = io.BytesIO()
    Image.new('RGB', (200, 300), 'white').save(buf, format='PDF', resolution=72)
    return buf.getvalue()


HONG = {
    'rac': lambda: bytes(range(256)) * 16,             # bytes rác: pypdf không đọc được
    'pdx': lambda: b'%PDX' + _pdf_hop_le()[4:],        # 4 byte đầu hỏng: pypdf đọc được 1 trang, pdfium không mở
}


def _bo(tmp_path, loai):
    src = tmp_path / 'bo'
    src.mkdir()
    (src / 'HS 1-GCN.pdf').write_bytes(_pdf_hop_le())
    (src / 'HS 2-GCN.pdf').write_bytes(HONG[loai]())
    return src


# ---------------------------------------------------------------- T3-206 / T8-201: một hồ sơ lỗi không dừng cả phiên
def _dong(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    return r


def _ocr_gia(b4, hong=()):
    """Như process_ho_so: ghi <Mã>.json vào ho_so/<Mã>/, trả (dòng, số vấn đề, thống kê); hồ sơ trong `hong` ném lỗi (pdfium / ảnh
    hỏng / lỗi lập trình)."""
    def ocr(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract'):
        if ma in hong:
            raise RuntimeError(f'pdfium: không đọc được {ma}-GCN.pdf (lỗi giả)')
        d = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
        d.mkdir(parents=True, exist_ok=True)
        r = _dong(ma)
        (d / f'{ingest.safe_stem(ma)}.json').write_text(
            json.dumps({'ma_ho_so': ma, 'documents': [], 'rows': [r], 'issues': []}, ensure_ascii=False), encoding='utf-8')
        st = {k: 0 for k in b4.TRANG_KEYS}
        st.update({'trang_ok': 1, 'trang_llm': 1, 'giay': 0.1})
        return [r], len(r['_issues']), st
    return ocr


def _chuan_bi(b4, monkeypatch, hong=(), workers=1):
    monkeypatch.setattr(b4, 'process_ho_so', _ocr_gia(b4, hong))
    if workers > 1:
        monkeypatch.setattr(b4, 'ProcessPoolExecutor', concurrent.futures.ThreadPoolExecutor)   # hàm giả chạy trong luồng, vẫn qua fut.result()
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng


def _nguon_c2c_buoc4_ocr(tmp_path, mas):
    src = tmp_path / 'nguon'
    for ma in mas:
        (src / ma).mkdir(parents=True, exist_ok=True)
        _pdf_trang(src / ma / f'{ma}-GCN.pdf')
    return src


def _chay_c2c_buoc4_ocr(b4, monkeypatch, *tham_so, dot='p1'):
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', dot, '--dia-ban', 't/p', '--engine', 'llm', *tham_so])
    b4.main()


def _dong_bang(p):
    ws = openpyxl.load_workbook(p)[review.SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1]) if c.value}
    return [{k: r[i] for k, i in hm.items()} for r in ws.iter_rows(min_row=2, values_only=True) if any(v not in (None, '') for v in r)]


class TestC2cBuoc4Ocr:
    """Rà soát C2c — Bước 0 / Bước 4 luồng OCR (không gọi 9router, OCR từng hồ sơ thay bằng hàm giả; dữ liệu đều bịa).

    T8-901  Bước 0 --luong ocr nêu tên PDF hỏng: PDF pypdf không đọc được, và PDF pypdf đọc được mà pdfium (Bước 4 dựng ảnh trang) không
            mở được — trước 29/10/2026 cả hai kết thúc '✅ Không có lỗi chặn'. Tiếp nhận Bước 4 (ingest.inspect_pdf) dùng cùng phép kiểm nên
            PDF pdfium không mở được thành 'loi', không làm dừng phiên.
    T3-206 / T8-201  Bước 4 tat-ca: một hồ sơ ném lỗi không dừng cả phiên — dòng ✗, OCR tiếp hồ sơ khác, vẫn ghi ra_soat.xlsx +
            tong_ket.json (khóa ho_so_loi, một dòng "Chưa OCR xong" cho hồ sơ lỗi), thoát mã 1.
    T8-902  Bước 4 --skip-ocr không in 'ảnh giấy tờ được gửi ra ngoài máy'.
    """

    @pytest.fixture
    def b4(self):
        return load_script('4_ocr_processor.py')

    @pytest.fixture
    def kt(self, dia_ban_tam, monkeypatch):
        """0_kiem_tra trên địa bàn tạm t/p; máy giả không khóa OCR, Tesseract tắt, không LibreOffice (như tests/test_kiem_tra.py)."""
        from ocr import llm_ocr
        monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
        monkeypatch.setattr(dia_ban_tam, 'TESSERACT_ENABLED', False)
        monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
        monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
        return load_script('0_kiem_tra.py')

    @pytest.mark.parametrize('loai', ['rac', 'pdx'])
    def test_t8_901_buoc0_neu_ten_pdf_hong(self, kt, tmp_path, capsys, loai):
        """Bước 0 (trả lời 'đầu vào đúng chưa' trước khi tốn thời gian OCR) nêu tên PDF mà Bước 4 sẽ ghi lỗi, không tính mã hồ sơ của nó."""
        kt.main(['--luong', 'ocr', '--incoming', str(_bo(tmp_path, loai)), '--dot', 'd1', '--dia-ban', 't/p'])
        out = capsys.readouterr().out
        assert 'HS 2-GCN.pdf' in out, out
        assert '1 PDF không mở được' in out and '1 mã hồ sơ' in out, out

    def test_t8_901_tiep_nhan_buoc4_pdf_pdfium_khong_mo_la_loi(self, tmp_path):
        """Ca 'pdx': extract.render_pdf (pdfium) vẫn ném lỗi như lần chạy sống, nhưng tiếp nhận (ingest.inspect_pdf, pypdf + pdfium) đánh
        'loi' ngay — Bước 4 ghi lý do vào manifest / tab file bỏ qua và OCR tiếp hồ sơ khác (trước đây inspect_pdf trả (1, ''))."""
        from ocr import extract
        src = _bo(tmp_path, 'pdx')
        with pytest.raises(Exception, match='Failed to load document'):
            extract.render_pdf(src / 'HS 2-GCN.pdf', tmp_path / 'anh')
        so_trang, loi = ingest.inspect_pdf(src / 'HS 2-GCN.pdf')
        assert so_trang == 0 and loi.startswith('PDF lỗi'), (so_trang, loi)
        assert ingest.inspect_pdf(src / 'HS 1-GCN.pdf') == (1, '')

    @pytest.mark.parametrize('workers', [1, 2])
    def test_t3_206_mot_ho_so_loi_dung_ca_buoc_4_va_chan_lan_chay_sau(self, b4, dia_ban_tam, tmp_path, monkeypatch, capsys, workers):
        """T3-206 (4_ocr_processor.py vòng tat-ca): 3 hồ sơ, HS02 ném lỗi. ĐÚNG mong đợi (như vong_nhan_viec của phiên nhiều máy — 'một hồ sơ
        lỗi không dừng cả vòng'): dòng ✗ nêu HS02, hai hồ sơ kia vẫn có ra_soat.xlsx + tong_ket.json; tong_ket ghi hồ sơ lỗi; thoát mã 1 (như
        --tham-gia khi có hồ sơ lỗi). Test của hunter đòi main() không ném gì — sửa thành: chỉ được ném SystemExit mã 1 SAU khi đã ghi đủ."""
        _chuan_bi(b4, monkeypatch, {'HS02'}, workers)
        src = _nguon_c2c_buoc4_ocr(tmp_path, ['HS01', 'HS02', 'HS03'])
        td = dia_ban_tam.thu_muc_dot('p1')
        loi = None
        try:
            _chay_c2c_buoc4_ocr(b4, monkeypatch, '--source', str(src), '--khong-sap-xep', '--workers', str(workers))
        except BaseException as e:  # noqa: BLE001 — ghi lại để báo trong assert
            loi = e
        out = capsys.readouterr().out
        assert isinstance(loi, SystemExit) and loi.code not in (0, None), f'phải thoát mã 1 sau khi ghi đủ; lỗi lọt khỏi main(): {loi!r}'
        assert 'HS02' in str(loi.code), loi.code
        assert td['RA_SOAT'].exists() and td['TONG_KET'].exists(), (td['RA_SOAT'].exists(), td['TONG_KET'].exists())
        tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
        assert list(tk['ho_so_loi']) == ['HS02'] and 'pdfium' in tk['ho_so_loi']['HS02'], tk.get('ho_so_loi')
        assert '✗' in out and 'HS02' in out

    @pytest.mark.parametrize('workers', [1, 2])
    def test_t8_201_mot_ho_so_nem_loi_khong_lam_mat_ca_phien(self, b4, dia_ban_tam, tmp_path, monkeypatch, capsys, workers):
        """T8-201: hồ sơ thứ 2/3 ném lỗi ở chế độ tat-ca. ĐÚNG mong đợi: ✗ cho hồ sơ đó, OCR tiếp hồ sơ còn lại, vẫn ghi ra_soat.xlsx +
        tong_ket.json, hồ sơ lỗi có một dòng 'Chưa OCR xong' trong bảng rà soát (như trang chưa OCR) để Bước 5 không lặng lẽ bỏ nó."""
        _chuan_bi(b4, monkeypatch, {'HS2'}, workers)
        src = _nguon_c2c_buoc4_ocr(tmp_path, ['HS1', 'HS2', 'HS3'])
        td = dia_ban_tam.thu_muc_dot('p1')
        loi = None
        try:
            _chay_c2c_buoc4_ocr(b4, monkeypatch, '--source', str(src), '--workers', str(workers))
        except BaseException as e:  # noqa: BLE001
            loi = e
        out = capsys.readouterr().out
        assert td['TONG_KET'].exists() and td['RA_SOAT'].exists(), f'phiên không có tong_ket.json / ra_soat.xlsx; lỗi lọt khỏi main(): {loi!r}'
        assert (td['HO_SO'] / 'HS3' / 'HS3.json').exists(), 'hồ sơ sau hồ sơ lỗi không được OCR'
        assert '✗' in out and 'HS2' in out
        dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
        assert set(dong) == {'HS1#1', 'HS2#1', 'HS3#1'}, list(dong)
        assert dong['HS2#1']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong' and 'pdfium' in dong['HS2#1']['Vấn đề tự phát hiện']
        assert '1 HỒ SƠ LỖI' in out

    def test_t8_201_sau_ho_so_loi_chi_tao_lai_bang_giu_dong_va_chay_lai_ho_so_bang_ma_moi(self, b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
        """Trước 29/10/2026 (chứng cứ của hunter): sau khi vỡ giữa chừng chỉ còn --ghi-de OCR lại TẤT CẢ. Nay: phiên có đủ bảng + tổng kết nên
        chạy lại cùng mã vẫn bị chặn đúng ('Đã có kết quả OCR'); 'Chỉ tạo lại bảng rà soát' giữ dòng 'Chưa OCR xong' của hồ sơ lỗi (đọc từ
        tong_ket.ho_so_loi); hồ sơ lỗi chạy lại riêng bằng mã phiên mới mà không OCR lại hồ sơ đã xong."""
        _chuan_bi(b4, monkeypatch, {'HS2'})
        src = _nguon_c2c_buoc4_ocr(tmp_path, ['HS1', 'HS2', 'HS3'])
        td = dia_ban_tam.thu_muc_dot('p1')
        with pytest.raises(SystemExit):
            _chay_c2c_buoc4_ocr(b4, monkeypatch, '--source', str(src))
        with pytest.raises(SystemExit, match=r'Đã có kết quả OCR cho phiên p1'):
            _chay_c2c_buoc4_ocr(b4, monkeypatch, '--source', str(src))
        capsys.readouterr()
        _chay_c2c_buoc4_ocr(b4, monkeypatch, '--chi-tao-ra-soat')
        moi = next(td['DOT'].glob('ra_soat_moi_*.xlsx'))
        dong = {d['ID dòng']: d for d in _dong_bang(moi)}
        assert set(dong) == {'HS1#1', 'HS2#1', 'HS3#1'} and dong['HS2#1']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong', list(dong)
        _chuan_bi(b4, monkeypatch)                                           # lần sau HS2 đọc được
        goi, goc = [], b4.process_ho_so
        monkeypatch.setattr(b4, 'process_ho_so', lambda ma, *a, **k: goi.append(ma) or goc(ma, *a, **k))
        _chay_c2c_buoc4_ocr(b4, monkeypatch, '--source', str(_nguon_c2c_buoc4_ocr(tmp_path / 'lai', ['HS2'])), dot='p1_lai')
        assert goi == ['HS2'] and dia_ban_tam.thu_muc_dot('p1_lai')['TONG_KET'].exists()

    # ---------------------------------------------------------------- T8-902: --skip-ocr không báo gửi ảnh ra ngoài
    def test_t8_902_skip_ocr_khong_bao_gui_anh_ra_ngoai(self, dia_ban_tam, monkeypatch, capsys):
        """main() gọi chon_engine(args.engine, env, kiem_mang=not args.skip_ocr): với --skip-ocr không trang nào được gửi đi."""
        b4 = load_script('4_ocr_processor.py')
        monkeypatch.setattr(b4.config, 'TESSERACT_ENABLED', False)
        monkeypatch.setattr(b4.llm_ocr, 'available_providers',
                            lambda: [{'name': 'combo-9router', 'model': 'bat-lin', 'base_url': 'http://localhost:20128/v1'}])
        monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (False, 'không kết nối được'))
        assert b4.chon_engine('llm', {'tesseract': None, 'tessdata': False}, kiem_mang=False) == 'llm'
        out = capsys.readouterr().out
        assert 'gửi ra ngoài máy' not in out and '--skip-ocr' in out, out


# ======================================================================== từ test_rs_c2rv_buoc4_pool.py
VO = 'A process in the process pool was terminated abruptly while the future was running or pending.'


def _ocr_vo_pool(b4, vo=(), hong=()):
    """Như _ocr_gia; hồ sơ trong `vo` ném BrokenProcessPool như future của pool đã vỡ."""
    goc = _ocr_gia(b4, hong)

    def ocr(ma, *a, **k):
        if ma in vo:
            raise BrokenProcessPool(VO)
        return goc(ma, *a, **k)
    return ocr


def _chay_bat(b4, monkeypatch, src):
    try:
        _chay_c2c_buoc4_ocr(b4, monkeypatch, '--source', str(src), '--khong-sap-xep', '--workers', '2')
    except SystemExit as e:
        return e
    return None


class TestC2rvBuoc4Pool:
    """Rà soát C2 (sửa sau review, RV-2 của T3-206 / T8-201): Bước 4 tat-ca --workers > 1, một tiến trình con bị ngắt (Windows ngắt vì
    thiếu RAM, pdfium sập bản địa) → pool vỡ, MỌI hồ sơ còn chờ / đang chạy cùng ném BrokenProcessPool. Đó không phải lỗi file của các hồ
    sơ đó: dòng 'Chưa OCR xong' và câu ✗ cuối không được bảo "sửa / xin lại file PDF" cho chúng mà khuyên giảm "Hồ sơ xử lý song song"
    rồi chạy lại với mã phiên mới. Hàm OCR giả chạy trong luồng (không gọi 9router), dữ liệu bịa."""

    b4 = TestC2cBuoc4Ocr.b4

    def test_rv2_pool_vo_khong_bao_sua_file_pdf(self, b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
        """HS1 xong; HS2, HS3 rơi vì pool vỡ. ĐÚNG: ✗ nêu tiến trình con bị ngắt; dòng Chưa OCR xong và câu cuối khuyên giảm "Hồ sơ xử lý
        song song" rồi chạy lại với mã phiên mới, không bảo sửa / xin lại file PDF; tong_ket.ho_so_loi vẫn ghi hai hồ sơ (để dựng lại bảng)."""
        _chuan_bi(b4, monkeypatch, workers=2)
        monkeypatch.setattr(b4, 'process_ho_so', _ocr_vo_pool(b4, vo={'HS2', 'HS3'}))
        td = dia_ban_tam.thu_muc_dot('p1')
        loi = _chay_bat(b4, monkeypatch, _nguon_c2c_buoc4_ocr(tmp_path, ['HS1', 'HS2', 'HS3']))
        out = capsys.readouterr().out
        assert loi is not None and loi.code not in (0, None), 'phải thoát mã 1 sau khi ghi đủ'
        assert 'tiến trình con bị ngắt' in out, out
        assert 'xin lại file PDF' not in str(loi.code) and 'Hồ sơ xử lý song song' in str(loi.code), loi.code
        dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
        for ma in ('HS2', 'HS3'):
            van_de = dong[f'{ma}#1']['Vấn đề tự phát hiện']
            assert dong[f'{ma}#1']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong' and 'xin lại file PDF' not in van_de, van_de
            assert 'tiến trình con bị ngắt' in van_de and 'song song' in van_de, van_de
        tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
        assert sorted(tk['ho_so_loi']) == ['HS2', 'HS3'], tk.get('ho_so_loi')
        capsys.readouterr()
        _chay_c2c_buoc4_ocr(b4, monkeypatch, '--chi-tao-ra-soat')                     # dựng lại bảng từ tong_ket: câu khuyên vẫn đúng nguyên nhân
        moi = next(td['DOT'].glob('ra_soat_moi_*.xlsx'))
        van_de = {d['ID dòng']: d for d in _dong_bang(moi)}['HS2#1']['Vấn đề tự phát hiện']
        assert 'xin lại file PDF' not in van_de and 'song song' in van_de, van_de

    def test_rv2_pool_vo_cung_ho_so_loi_file(self, b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
        """HS2 lỗi file thật (RuntimeError), HS3 rơi vì pool vỡ: câu cuối nêu cả hai cách — giảm song song cho hồ sơ rơi, sửa / xin lại PDF
        cho hồ sơ lỗi file; dòng của HS2 vẫn bảo sửa / xin lại file PDF."""
        _chuan_bi(b4, monkeypatch, workers=2)
        monkeypatch.setattr(b4, 'process_ho_so', _ocr_vo_pool(b4, vo={'HS3'}, hong={'HS2'}))
        td = dia_ban_tam.thu_muc_dot('p1')
        loi = _chay_bat(b4, monkeypatch, _nguon_c2c_buoc4_ocr(tmp_path, ['HS1', 'HS2', 'HS3']))
        assert loi is not None
        cau = str(loi.code)
        assert 'Hồ sơ xử lý song song' in cau and 'xin lại file PDF' in cau and 'HS3' in cau, cau
        dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
        assert 'xin lại file PDF' in dong['HS2#1']['Vấn đề tự phát hiện'] and 'pdfium' in dong['HS2#1']['Vấn đề tự phát hiện']
        assert 'xin lại file PDF' not in dong['HS3#1']['Vấn đề tự phát hiện']

    @pytest.mark.parametrize('workers', [1, 2])
    def test_control_rv2_loi_file_van_bao_sua_pdf(self, b4, dia_ban_tam, tmp_path, monkeypatch, capsys, workers):
        """Đối chứng: chỉ có lỗi file (không pool vỡ) → câu cuối và dòng Chưa OCR xong giữ nguyên lời khuyên sửa / xin lại file PDF."""
        _chuan_bi(b4, monkeypatch, {'HS2'}, workers)
        td = dia_ban_tam.thu_muc_dot('p1')
        try:
            _chay_c2c_buoc4_ocr(b4, monkeypatch, '--source', str(_nguon_c2c_buoc4_ocr(tmp_path, ['HS1', 'HS2'])), '--khong-sap-xep', '--workers', str(workers))
        except SystemExit as e:
            loi = e
        assert 'Sửa / xin lại file PDF rồi chạy Bước 4 riêng các hồ sơ đó' in str(loi.code) and 'song song' not in str(loi.code)
        dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
        assert 'xin lại file PDF' in dong['HS2#1']['Vấn đề tự phát hiện']


# ======================================================================== từ test_rs_c2c_buoc5.py
DU_C2C_BUOC5 = dict(C='AB 000001', D=date(2020, 1, 1), E='CN 1', H='NGUYEN VAN GIA', I='012345678901', J=date(1980, 2, 2), K='Nam', T='5', U='12',
          AA=86.3, AY='Loại 4')


def _dong_c2c_buoc5(ma, n=1, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update(DU_C2C_BUOC5)
    r.update({'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf', '_rel': 'Chủ trên GCN',
              '_so_trang': '2 / 2', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {}})
    r.update(kw)
    return r


def _rec(ma, n=1, trang_thai=review.STATUS_DA, **kw):
    """Dòng như review.read_review trả về."""
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update(DU_C2C_BUOC5)
    r.update({'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_trang_thai': trang_thai, '_ghi_chu_kiem': ''})
    r.update(kw)
    return r


def _phien(cfg, rows, ma_phien='p1', trang_thai=None, them_xlsx=()):
    """Phiên Bước 4 trên máy: ho_so/<Mã>/<Mã>.json, manifest.json, tong_ket.json, ra_soat.xlsx (trạng thái theo `trang_thai`[id],
    mặc định Đã kiểm); `them_xlsx` = dòng ghi thêm vào bảng (trùng ID…)."""
    td = cfg.thu_muc_dot(ma_phien)
    for r in rows:
        d = td['HO_SO'] / r['_ma_ho_so']
        d.mkdir(parents=True, exist_ok=True)
        (d / f'{r["_ma_ho_so"]}.json').write_text(json.dumps({'ma_ho_so': r['_ma_ho_so'], 'documents': [], 'rows': [r], 'issues': []},
                                                             ensure_ascii=False, default=str), encoding='utf-8')
    td['MANIFEST'].write_text(json.dumps({'files': [{'ten_file': f'{r["_ma_ho_so"]}-GCN.pdf', 'ma_ho_so': r['_ma_ho_so'], 'loai': 'GCN',
                                                     'trang_thai': 'ok', 'so_trang': 1} for r in rows]}), encoding='utf-8')
    td['TONG_KET'].write_text(json.dumps({'ho_so': len(rows), 'pdf_hop_le': len(rows), 'pdf_bo_qua': 0, 'pdf_loi': 0}), encoding='utf-8')
    review.write_review(td['RA_SOAT'], list(rows) + list(them_xlsx), [], {r['_ma_ho_so']: (1, 1) for r in rows})
    wb = openpyxl.load_workbook(td['RA_SOAT'])
    ws = wb[review.SHEET]
    for r in range(2, ws.max_row + 1):
        ws.cell(r, 3).value = (trang_thai or {}).get(ws.cell(r, 1).value, review.STATUS_DA)
    wb.save(td['RA_SOAT'])
    return td


def _chay_b5(monkeypatch, *tham_so):
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)             # không gọi LibreOffice thật
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', 'p1', '--dia-ban', 't/p', *tham_so])
    b5.main()


class TestC2cBuoc5:
    """Rà soát C2c — Bước 5 (scripts/5_export_ocr_report.py) với dữ liệu phiên lệch. Dữ liệu đều bịa, không gọi LibreOffice thật.

    T8-204  tong_ket.json cụt / thiếu manifest.json → ✗ nêu file + cách xử lý (trước: traceback JSONDecodeError / FileNotFoundError).
    T8-205  bảng rà soát có ID dòng trùng (sao chép dòng trong Excel quên xóa ID) → ⚠ nêu ID; dòng sau coi là thêm tay (không ghi
            'Người kiểm sửa: cũ → mới' so với dòng máy đọc của dòng gốc).
    T8-206  dòng có ID máy (<Mã>#<n>) mà không còn JSON hồ sơ → không gắn nhãn 'thêm tay', ⚠ nêu ID (ho_so/ bị xóa / dời?).
    T8-207  ô 'Trạng thái rà soát' có giá trị lạ (dán đè qua dropdown) → câu dừng nêu giá trị và ID.
    """

    # ---------------------------------------------------------------- T8-204: JSON phiên hỏng / thiếu
    def test_t8_204_tong_ket_cut_bao_ro(self, dia_ban_tam, monkeypatch):
        """T8-204a: tong_ket.json cụt. ĐÚNG mong đợi: SystemExit '✗ … tong_ket.json … --chi-tao-ra-soat' (trước: traceback JSONDecodeError
        sau khi đã kiểm mẫu và ghép bảng)."""
        td = _phien(dia_ban_tam, [_dong_c2c_buoc5('HS1')])
        td['TONG_KET'].write_text('{"ho_so": 1, "pdf_hop_le"', encoding='utf-8')
        with pytest.raises(SystemExit, match=r'tong_ket\.json.*Chỉ tạo lại bảng rà soát'):
            _chay_b5(monkeypatch)

    def test_t8_204_thieu_manifest_bao_ro(self, dia_ban_tam, monkeypatch):
        """T8-204b: manifest.json không còn (xóa tay / dời dở). ĐÚNG mong đợi: SystemExit nêu manifest.json (trước: FileNotFoundError)."""
        td = _phien(dia_ban_tam, [_dong_c2c_buoc5('HS1')])
        td['MANIFEST'].unlink()
        with pytest.raises(SystemExit, match='manifest'):
            _chay_b5(monkeypatch)

    def test_t8_204_control_thieu_tong_ket_va_thieu_bang_bao_ro(self, dia_ban_tam, monkeypatch):
        """Control (xanh trước và sau): thiếu tong_ket → '✗ Chưa có kết quả Bước 4 …'; thiếu bảng → '✗ Không thấy bảng rà soát …'."""
        td = _phien(dia_ban_tam, [_dong_c2c_buoc5('HS1')])
        td['TONG_KET'].unlink()
        with pytest.raises(SystemExit, match='Chưa có kết quả Bước 4 cho batch p1'):
            _chay_b5(monkeypatch)
        td['TONG_KET'].write_text('{}', encoding='utf-8')
        td['RA_SOAT'].unlink()
        with pytest.raises(SystemExit, match='Không thấy bảng rà soát .*--chi-tao-ra-soat'):
            _chay_b5(monkeypatch)

    # ---------------------------------------------------------------- T8-205: ID dòng trùng
    def test_t8_205_merge_review_id_trung_dong_sau_la_them_tay(self):
        """T8-205: người kiểm sao chép dòng để thêm đồng chủ mà quên xóa ID. Test hunter đòi ID đầu ra duy nhất — quá chặt (phản bác: hai dòng
        đều hợp lệ). ĐÚNG mong đợi: cả hai dòng xuất; dòng sau không ghi 'Người kiểm sửa' so với dòng máy đọc của dòng gốc, ID được ghi nhận."""
        b5 = load_script('5_export_ocr_report.py')
        lech = {}
        rows, _, _ = b5.merge_review([_dong_c2c_buoc5('HS1')], [_rec('HS1'), _rec('HS1', H='TRAN THI GIA')], lech)
        assert [r['H'] for r in rows] == ['NGUYEN VAN GIA', 'TRAN THI GIA']
        assert rows[1]['_rel'] == 'Dòng người kiểm thêm tay' and not any('Người kiểm sửa: H:' in i for i in rows[1]['_issues']), rows[1]['_issues']
        assert lech['trung_id'] == ['HS1#1']

    def test_t8_205_buoc5_id_trung_phai_canh_bao(self, dia_ban_tam, monkeypatch, capsys):
        """T8-205 đầu-cuối: bảng rà soát có hai dòng HS1#1 (Đã kiểm) → dòng ⚠ nêu 'ID dòng trùng (HS1#1)'."""
        _phien(dia_ban_tam, [_dong_c2c_buoc5('HS1')], them_xlsx=[_dong_c2c_buoc5('HS1', H='TRAN THI GIA')])
        _chay_b5(monkeypatch)
        out = capsys.readouterr().out
        assert 'trùng' in out and 'HS1#1' in out, out[-600:]

    # ---------------------------------------------------------------- T8-206: ID máy nhưng không còn JSON hồ sơ
    def test_t8_206_merge_review_id_may_thieu_json_khong_thanh_dong_them_tay(self):
        """T8-206: ho_so/ bị xóa / dời nhưng vẫn xuất với bảng đã kiểm. ĐÚNG mong đợi: dòng ID <Mã>#<n> không có JSON được đếm và báo, không
        coi là thêm tay (không ghi 'C: (trống) → …' như người kiểm sửa)."""
        b5 = load_script('5_export_ocr_report.py')
        lech = {}
        rows, _, _ = b5.merge_review([], [_rec('HS1'), _rec('HS2', 'tay1')], lech)
        assert rows and rows[0]['_rel'] != 'Dòng người kiểm thêm tay', rows[0]['_rel']
        assert not any(i.startswith('Người kiểm sửa') for i in rows[0]['_issues']), rows[0]['_issues']
        assert rows[1]['_rel'] == 'Dòng người kiểm thêm tay'                        # ID '#tay1' vẫn là dòng thêm tay
        assert lech['mat_json'] == ['HS1#1']

    def test_t8_206_buoc5_canh_bao_mat_json(self, dia_ban_tam, monkeypatch, capsys):
        td = _phien(dia_ban_tam, [_dong_c2c_buoc5('HS1')])
        (td['HO_SO'] / 'HS1' / 'HS1.json').unlink()
        _chay_b5(monkeypatch)
        out = capsys.readouterr().out
        assert 'không thấy JSON hồ sơ' in out and 'HS1#1' in out, out[-600:]

    # ---------------------------------------------------------------- T8-207: trạng thái lạ
    def test_t8_207_trang_thai_la_duoc_neu_ten(self, dia_ban_tam, monkeypatch):
        """T8-207: ô trạng thái dán đè qua dropdown thành 'Da kiem'. ĐÚNG mong đợi: câu dừng nêu giá trị lạ và dòng."""
        _phien(dia_ban_tam, [_dong_c2c_buoc5('HS1')], trang_thai={'HS1#1': 'Da kiem'})
        with pytest.raises(SystemExit) as e:
            _chay_b5(monkeypatch)
        assert 'Da kiem' in str(e.value) and 'HS1#1' in str(e.value), str(e.value)


# ======================================================================== từ test_rs_c4a_bao_cao_gio.py
TRANG_BCN = str(ROOT / 'ui' / 'views' / '7_bao_cao_ngay.py')


def _gio(y, mo, d, h, mi, s=0, dang='%d/%m/%Y %H:%M'):
    """Giờ máy (dạng `dang`) của một mốc UTC."""
    return time.strftime(dang, time.localtime(calendar.timegm((y, mo, d, h, mi, s))))


def _khoi(node, loai):
    out = []
    for c in getattr(node, 'children', {}).values():
        p = getattr(c, 'proto', None)
        if p is not None and type(p).__name__ == 'Block' and p.WhichOneof('type') == loai:
            out.append(c)
        out += _khoi(c, loai)
    return out


# ---------------------------------------------------------------- T6-201: Báo cáo ngày một kiểu ngày
def _bao_cao_may(cfg, monkeypatch):
    import bao_cao_ngay as BCN
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Giả A', THUA)
    cfg.BAO_CAO_NGAY_DIR.mkdir(parents=True)
    _mau_gia(cfg.BAO_CAO_NGAY_PATH, ['Giả A'])
    monkeypatch.setattr(cfg, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', 't/p', '--khong-tinh-lai']) == 0


# ---------------------------------------------------------------- T6-102: nút dừng có xác nhận
class _RunnerBcn(_RunnerGia):
    def __init__(self, nhan):
        super().__init__()
        self.label, self.chay = nhan, True


# ---------------------------------------------------------------- chế độ kho: Báo cáo ngày
def _bao_cao_kho(kg, tmp_path):
    from kho import dinh_danh as dd
    import config
    f = _phan_loai_gia(tmp_path / 'p1' / 'phan_loai', 'Bích Động', THUA)
    kg.k.tai_len(f, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
    mau = tmp_path / 'mau.xlsx'
    _mau_gia(mau, ['Bích Động'])
    assert kho_ui.tai_len_bao_cao_ngay(mau.read_bytes()) == ''
    return kg.k.thong_tin(f'{DB}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}')


@CAN_APPTEST
class TestC4aBaoCaoGio:
    """Rà soát C4a — giờ hiển thị và trang Báo cáo ngày / Quản trị kho / thanh bên kho: giờ Drive (UTC) in thẳng không đổi múi (T6-105),
    cùng một mốc giờ hai kiểu ngày trên trang Báo cáo ngày (T6-201), nút dừng bấm là dừng không hỏi (T6-102), nhãn link 'Bản xem (Sheet)'
    thiếu động từ 'Mở' (T6-104), nút 'Tính lại' khác họ nút đọc lại (T6-103), lỗi kho của Báo cáo ngày không nói cách xử lý và 'Đang chạy' ở
    Quản trị kho khác kiểu hộp với thanh bên (T2-310). Chép / viết lại từ bộ test tái lập của đợt rà soát (test_rs_t6_tham_dinh_anh.py) và
    CHECKLIST_MAT, giữ ID trong tên hàm. Chỉ dữ liệu giả, Drive + Sheets giả, không mạng."""

    kg = staticmethod(test_giao_dien_kho.kg)

    # ---------------------------------------------------------------- T6-105: một hàm đổi giờ dùng chung
    def test_t6_105_gio_may_doi_gio_drive_utc_sang_gio_may(self):
        """T6-105: giờ Drive (ISO UTC đuôi Z) phải hiện theo giờ máy, một định dạng dd/mm/yyyy HH:MM; giờ không múi (ghi bằng
        datetime.now() trên máy) giữ nguyên; trống / sai dạng → ''."""
        assert tien_trinh.gio_may('2026-10-28T17:29:00.000Z') == _gio(2026, 10, 28, 17, 29)
        assert tien_trinh.gio_may('2026-10-28T17:29:00Z', '%H:%M') == _gio(2026, 10, 28, 17, 29, dang='%H:%M')
        assert tien_trinh.gio_may('2026-10-29T00:29:05') == '29/10/2026 00:29'
        assert tien_trinh.gio_may('2026-10-29', '%d/%m/%Y') == '29/10/2026'
        assert tien_trinh.gio_may('') == tien_trinh.gio_may(None) == tien_trinh.gio_may('sai') == ''

    def test_t6_201_bao_cao_ngay_mot_kieu_ngay_tren_trang(self, dia_ban_tam, monkeypatch):
        """T6-201: 'File báo cáo: … — sửa 29/10/2026 00:29' ngay trên 'Lần cập nhật gần nhất: 2026-10-29 00:29 — ngày 2026-10-29'. ĐÚNG:
        cùng kiểu dd/mm/yyyy."""
        _bao_cao_may(dia_ban_tam, monkeypatch)
        at = AppTest.from_file(TRANG_BCN, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        sua = next(c.value for c in at.caption if c.value.startswith('File báo cáo: `'))
        assert re.search(r'sửa \d{2}/\d{2}/\d{4} \d{2}:\d{2}$', sua), sua
        lan = next(m.value for m in at.markdown if m.value.startswith('**Lần cập nhật gần nhất:**'))
        assert re.match(r'\*\*Lần cập nhật gần nhất:\*\* \d{2}/\d{2}/\d{4} \d{2}:\d{2} — ngày \d{2}/\d{2}/\d{4} — máy ', lan), lan
        assert not re.search(r'\d{4}-\d{2}-\d{2}', lan), lan

    def test_t6_102_bao_cao_ngay_dung_co_xac_nhan(self, dia_ban_tam, monkeypatch):
        """T6-102: '■ Dừng' của Báo cáo ngày bấm là dừng ngay, không hỏi (Chạy bước có hộp xác nhận). ĐÚNG: nút chung '⏹ Dừng' mở hộp,
        bấm 'Xác nhận dừng' mới dừng; nút tính thử là '↻ Tính lại' (T6-103)."""
        from core import runner as R
        _bao_cao_may(dia_ban_tam, monkeypatch)
        r = _RunnerBcn('Báo cáo ngày')
        monkeypatch.setattr(R, 'get_runner', lambda: r)
        at = AppTest.from_file(TRANG_BCN, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert [p.proto.popover.label for p in _khoi(at.main, 'popover')] == ['⏹ Dừng']
        assert '■ Dừng' not in [b.label for b in at.button]
        assert any(b.label == '↻ Tính lại' and b.help for b in at.button)
        at.button(key='bcn_dung').click().run()
        assert not at.exception, at.exception
        assert r.goi == ['stop']

    def test_t6_105_bao_cao_ngay_kho_gio_sua_theo_gio_may(self, kg, tmp_path, monkeypatch):
        """T6-105: chế độ kho in 'sửa {sua_luc[:16]}' — modifiedTime của Drive (UTC) cắt chuỗi, lệch 7 giờ, khác định dạng chế độ máy.
        ĐÚNG: 'sửa dd/mm/yyyy HH:MM' giờ máy; link bản xem tên 'Mở bản xem (Sheet)' (T6-104)."""
        t = _bao_cao_kho(kg, tmp_path)
        assert t.sua_luc.endswith('Z')
        monkeypatch.setattr(kho_ui, 'link', lambda p: 'https://drive.google.com/x')
        at = AppTest.from_file(TRANG_BCN, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        cap = next(c.value for c in at.caption if c.value.startswith('File báo cáo trên kho: `'))
        assert cap.endswith(f'sửa {tien_trinh.gio_may(t.sua_luc)}') and re.search(r'sửa \d{2}/\d{2}/\d{4} \d{2}:\d{2}$', cap), cap
        assert [b.proto.label for b in at.get('link_button')] == ['Mở trên Drive', 'Mở bản xem (Sheet)']

    def test_t2_310_bao_cao_ngay_loi_kho_noi_cach_xu_ly(self, kg, monkeypatch):
        """T2-310: lỗi kho lúc mở trang Báo cáo ngày chỉ in 'Không đọc được kho Drive: {e}'. ĐÚNG: kèm cách xử lý như các trang khác."""
        import bao_cao_ngay as BCN

        def hong(*a, **kw):
            raise KhoLoi('Drive không phản hồi sau 8 lần thử')
        monkeypatch.setattr(BCN, 'NguonKho', hong)
        at = AppTest.from_file(TRANG_BCN, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert any(e.value.startswith('Không đọc được kho Drive: Drive không phản hồi') and 'tải lại trang (F5)' in e.value
                   and 'Đăng nhập lại' in e.value for e in at.error), [e.value for e in at.error]

    # ---------------------------------------------------------------- chế độ kho: thanh bên, Quản trị kho
    def test_t6_105_thanh_ben_khoa_het_han_theo_gio_may(self, kg):
        """T6-105: khối 'Khóa máy này đang giữ' in 'hết hạn 2026-…Z' thô. ĐÚNG: giờ máy dd/mm/yyyy HH:MM."""
        k = khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0)
        assert k is not None
        kho_ui.lam_moi()
        het_han = khoa.xem_khoa(kg.k, f'{DB}:theo_doi')[0].het_han
        at = AppTest.from_string(THANH_BEN, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert any(c.value == f'`{DB}:theo_doi` — hết hạn {tien_trinh.gio_may(het_han)}' for c in at.caption), [c.value for c in at.caption]

    @pytest.mark.ngoai_goi
    def test_t6_105_quan_tri_gio_may_va_dung_co_xac_nhan(self, kg, monkeypatch):
        """T6-105: Quản trị kho cột 'Tạo lúc' cắt ISO UTC, bảng khóa 'Hết hạn (UTC)', dung lượng 'ghi lần cuối … (giờ UTC)'. ĐÚNG: giờ máy
        dd/mm/yyyy HH:MM, không chữ UTC. T6-102: khi lệnh đang chạy, '■ Dừng' bấm là dừng → '⏹ Dừng' + 'Xác nhận dừng'. T2-310: 'Đang
        chạy: …' cùng kiểu hộp vàng như thanh bên."""
        from kho import dung_luong
        from test_quan_tri_kho import _mo_trang as _mo_quan_tri, _quan_tri    # gói phát hành không có phần quản trị
        _quan_tri(kg, monkeypatch)
        kg.k.ghi_bytes(f'{DB}/x.json', b'{}')                                     # file của An chưa thuộc kho
        khoa.gianh_khoa(kg.kk, f'{DB}:cua_kho', cho=0)
        dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email='kho', gioi_han=100, da_dung=50, trong_drive=40, thung_rac=0))
        kho_ui.lam_moi()
        at, r = _mo_quan_tri(monkeypatch)
        tt = kho_ui.quan_tri_tom_tat()
        cap = next(c.value for c in at.caption if c.value.startswith('Dung lượng kho ghi lần cuối'))
        assert 'UTC' not in cap and tien_trinh.gio_may(tt['ban_ghi'].luc) in cap, cap
        cho = next(d.value for d in at.dataframe if 'Tạo lúc' in d.value.columns)
        assert list(cho['Tạo lúc']) == [tien_trinh.gio_may(f['tao_luc']) for f in tt['cho_chuyen']]
        bang_khoa = next(d.value for d in at.dataframe if 'Khóa' in d.value.columns)
        assert 'Hết hạn' in bang_khoa.columns and not any('UTC' in c for c in bang_khoa.columns)
        assert list(bang_khoa['Hết hạn']) == [tien_trinh.gio_may(k.het_han) for k, _ in tt['khoa']]
        at.button(key='qt_chay_xac_nhan').click().run()                           # lệnh đang chạy: khối đầu trang
        assert not at.exception, at.exception
        assert any(w.value.startswith('Đang chạy: ') for w in at.warning), [w.value for w in at.warning]
        assert '■ Dừng' not in [b.label for b in at.button]
        assert '⏹ Dừng' in [p.proto.popover.label for p in _khoi(at.main, 'popover')]
        at.button(key='qt_dung').click().run()
        assert not at.exception, at.exception
        assert r.goi[-1] == 'stop'
