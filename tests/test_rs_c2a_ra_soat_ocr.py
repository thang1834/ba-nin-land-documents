"""Rà soát C2a — trang Rà soát OCR (ui/views/3_ra_soat_ocr.py, scripts/ocr/review.py) và khung Sẵn sàng? Bước 5 (ui/core/commands.py)
không traceback, báo một câu có nguyên nhân + cách xử lý: form Thêm dòng tay chỉ bắt PermissionError (T1-205, T2-203, T2-307) và không có
rào runner như nút Lưu (T1-207); kết nối kho cũ sau nạp lại code làm _phien_kho không pickle được TepKho (T2-202); lỗi kho lúc đọc bảng /
ảnh nằm ngoài try (T2-209); bảng rà soát cụt (T8-203); cảnh báo 'ghi nhầm' của lớp bảng bị bỏ qua khi Thêm dòng (T1-202 — nút Lưu ở
test_rs_c5a_bang_ra_soat.py); Sẵn sàng? Bước 5 đếm trạng thái gõ tay ngoài danh mục là đạt chuẩn (T2-206).
Chép từ bộ test tái lập của đợt rà soát (test_rs_t1b_ra_soat_ocr.py, test_rs_t2b_trang_vo.py, test_rs_t2_thong_bao.py,
test_rs_t8b_buoc4.py), giữ ID trong tên hàm. Chỉ dữ liệu giả, Drive giả + Sheets giả, không mạng."""

import importlib
import json
import sys
from datetime import date
from types import SimpleNamespace

import openpyxl
import pytest
from PIL import Image

from conftest import ROOT, load_script
from kho.loi import KhoLoi, KhoMatKetNoi
from ocr import review
from test_review_roundtrip import _row as _row_rt
from test_rs_c2b_khoi_dong_lai import _nap_lai_nhu_app, giu_module_kho  # noqa: F401 — fixture trả lại module kho sau test
from test_rs_c5a_bang_ra_soat import AN, BO_QUA, COT_H, KHO, SO_HS, _bang, _dong, _nut, _o, _run, _thong_bao, kg  # noqa: F401

sys.path.insert(0, str(ROOT / 'ui'))
from core import commands, ra_soat  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
TRANG = ROOT / 'ui' / 'views' / '3_ra_soat_ocr.py'


@pytest.fixture
def may(dia_ban_tam):
    """Chế độ máy: phiên p1 có ra_soat.xlsx (HS1#1, HS1#2, HS2#1)."""
    td = dia_ban_tam.thu_muc_dot('p1')
    td['DOT'].mkdir(parents=True, exist_ok=True)
    td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    p = td['DOT'] / 'ra_soat.xlsx'
    review.write_review(p, _dong(), BO_QUA, SO_HS)
    return SimpleNamespace(cfg=dia_ban_tam, p=p, dot=td['DOT'])


def _phien_gia(cfg, tt=None, ma_dot='dot1'):
    """Phiên Bước 4 giả: hai hồ sơ, ảnh trang PNG, tong_ket.json, ra_soat.xlsx với HS1#1 và HS2#1 đủ C/D/I/J. tt = {ID dòng: chuỗi ghi vào
    ô 'Trạng thái rà soát'} — gõ tay ngoài danh mục để thử."""
    b = cfg.thu_muc_dot(ma_dot)['DOT']
    for ma in ('HS1', 'HS2'):
        (b / 'ho_so' / ma).mkdir(parents=True)
    for name in ('HS1-GCN_p1.png', 'HS1-GT_p1.png', 'HS2-GCN_p1.png', 'HS2-GT_p1.png'):
        Image.new('RGB', (60, 40), 'white').save(b / 'ho_so' / name.split('-')[0] / name)
    (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
    p = b / 'ra_soat.xlsx'
    review.write_review(p, [_row_rt('HS1#1', 'HS1', C='AB 1', D=date(2020, 1, 1), H='A', I='012345678901', J=date(1970, 1, 1), AA=10.0),
                            _row_rt('HS2#1', 'HS2', C='AB 2', D=date(2020, 1, 2), H='B', I='012345678902', J=date(1971, 1, 1), AA=20.0)],
                        [], {'HS1': (1, 1), 'HS2': (1, 1)})
    if tt:
        wb = openpyxl.load_workbook(p)
        ws = wb[review.SHEET]
        hm = {str(c.value): i for i, c in enumerate(ws[1], 1) if c.value}
        for r in range(2, ws.max_row + 1):
            _id = ws.cell(r, hm['ID dòng']).value
            if _id in tt:
                ws.cell(r, hm['Trạng thái rà soát']).value = tt[_id]
        wb.save(p)
    return p


def _loi(at):
    return ' | '.join(f'{getattr(e, "type", "")}: {e.value}' for e in at.exception)


# ---------------------------------------------------------------- T1-205 / T2-203 / T2-307: Thêm dòng tay chỉ bắt PermissionError
def test_t1_205_them_dong_tay_thieu_ma_ho_so_vo_trang_che_do_may(may):
    """T1-205: xóa ô 'Mã hồ sơ' rồi bấm 'Thêm dòng' → update_review ném ValueError('Dòng thêm tay phải có Mã hồ sơ'); form chỉ bắt
    PermissionError → traceback thô trên trang. ĐÚNG: st.error nêu thiếu Mã hồ sơ, không traceback, không ghi gì."""
    at = _run()
    n0 = len(review.read_review(may.p))
    _o(at, 'Mã hồ sơ', 'them_dong').set_value('')
    _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
    _nut(at, 'Thêm dòng').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert any('Mã hồ sơ' in e.value for e in at.error)
    assert len(review.read_review(may.p)) == n0


def test_t1_205b_them_dong_tay_loi_kho_vo_trang_che_do_kho(kg, monkeypatch):
    """T1-205b: chế độ kho, 'Thêm dòng' gặp KhoLoi (mất mạng, hết hạn đăng nhập) → không được bắt như nút Lưu → traceback.
    ĐÚNG: st.error 'Không lưu được lên kho: …', giữ form."""
    _bang(kg)
    at = _run()

    def hong(*a, **k):
        raise KhoLoi('Drive không phản hồi sau 8 lần thử')
    monkeypatch.setattr(review, 'sua_ra_soat_sheets', hong)
    _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
    _nut(at, 'Thêm dòng').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert any('Không lưu được lên kho' in e.value for e in at.error)
    assert _o(at, COT_H, 'them_dong').value == 'Lê Văn Giả'


def test_t2_203_ra_soat_them_dong_tay_ma_trong_traceback(dia_ban_tam):
    """T2-203: form 'Thêm dòng tay' chỉ bắt PermissionError. Người kiểm xóa ô 'Mã hồ sơ' rồi bấm Thêm dòng (hay Enter trong ô) →
    ValueError → traceback. ĐÚNG: st.error báo thiếu Mã hồ sơ, form giữ nguyên."""
    _phien_gia(dia_ban_tam)
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    next(t for t in at.text_input if t.label == 'Mã hồ sơ').set_value('')
    next(b for b in at.button if b.label == 'Thêm dòng').click().run()
    assert not at.exception, _loi(at)
    assert any('Mã hồ sơ' in e.value for e in at.error), [e.value for e in at.error]


def test_t2_203b_ra_soat_kho_them_dong_tay_loi_kho_traceback(kg, monkeypatch):
    """T2-203 (kho): cùng form 'Thêm dòng tay', lỗi kho khi ghi Sheet → KhoLoi không được bắt (form Lưu chính bắt) → traceback.
    ĐÚNG: st.error 'Không lưu được lên kho: …'."""
    _bang(kg)
    at = _run()

    def mat_mang(*a, **kw):
        raise KhoMatKetNoi('Mất mạng khi ghi Sheet')
    monkeypatch.setattr(review, 'sua_ra_soat_sheets', mat_mang)
    _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')       # dòng không tên / CCCD / ngày sinh bị từ chối trước khi ghi (T1-206)
    next(b for b in at.button if b.label == 'Thêm dòng').click().run()
    assert not at.exception, _loi(at)
    assert any('Không lưu được lên kho' in e.value for e in at.error), [e.value for e in at.error]


def test_t2_307_them_dong_tay_thieu_ma_ho_so_vo_trang(dia_ban_tam):
    """T2-307: để trống 'Mã hồ sơ' thì review.update_review ném ValueError → traceback đỏ thay cho một câu báo. ĐÚNG: st.error về Mã hồ
    sơ, không có ngoại lệ chưa bắt."""
    td = dia_ban_tam.thu_muc_dot('dot1')
    b = td['DOT']
    (b / 'ho_so' / 'HS1').mkdir(parents=True)
    for name in ('HS1-GCN_p1.png', 'HS1-GT_p1.png'):
        Image.new('RGB', (60, 40), 'white').save(b / 'ho_so' / 'HS1' / name)
    (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
    (b / 'ho_so' / 'HS1' / 'HS1.json').write_text(json.dumps({'documents': [
        {'file': 'HS1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'GCN trang 1'}]},
        {'file': 'HS1-GT.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'thẻ'}]}]}), encoding='utf-8')
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': 'HS1#1', '_ma_ho_so': 'HS1', '_file_gcn': 'HS1-GCN.pdf', '_file_gt': 'HS1-GT.pdf', '_rel': 'Chủ trên GCN',
              '_so_trang': '1 / 1', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {},
              'C': 'AB 1', 'H': 'A', 'I': '012345678901', 'J': date(1970, 1, 1), 'AA': 10.0})
    review.write_review(b / 'ra_soat.xlsx', [r], [], {'HS1': (1, 1)})
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    next(t for t in at.text_input if t.label == 'Mã hồ sơ').set_value('')       # người kiểm xóa mã rồi bấm Thêm dòng
    next(bt for bt in at.button if bt.label == 'Thêm dòng').click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any('Mã hồ sơ' in e.value for e in at.error), [e.value for e in at.error]


# ---------------------------------------------------------------- T1-207: Thêm dòng không có rào runner như nút Lưu
def test_t1_207_them_dong_tay_khong_chan_khi_runner_dang_chay_phien(may, monkeypatch):
    """T1-207: nút Lưu từ chối khi runner đang chạy Bước 4/5 trên phiên này ('Đang có việc chạy trên phiên này'), nút 'Thêm dòng' thì
    ghi luôn. ĐÚNG: cùng một rào cho hai nút."""
    from core.runner import get_runner       # đúng đối tượng trang dùng (sys.modules['core.runner']), như test_kiem_soat_rao_runner_*
    r = get_runner()
    monkeypatch.setattr(r, 'is_running', lambda: True)
    monkeypatch.setattr(r, 'status', lambda: {'running': True, 'label': 'Bước 5', 'argv': ['5_export_ocr_report.py', '--dot', 'p1'],
                                              'elapsed': '', 'returncode': None, 'log_file': ''})
    at = _run()
    _o(at, COT_H, 'form_HS1#1').set_value('SUA')
    _nut(at, 'Lưu').click()
    at.run()
    assert any('Đang có việc chạy trên phiên này' in e.value for e in at.error)          # rào của nút Lưu (có sẵn)
    n0 = len(review.read_review(may.p))
    _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
    _nut(at, 'Thêm dòng').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert len(review.read_review(may.p)) == n0 and any('Đang có việc chạy' in e.value for e in at.error), \
        f'Thêm dòng tay ghi {len(review.read_review(may.p)) - n0} dòng trong lúc Bước 5 đang chạy phiên p1; thông báo: {_thong_bao(at)}'


# ---------------------------------------------------------------- T1-202 (phần trang, nhánh Thêm dòng): cảnh báo lớp bảng
def test_t1_202_them_dong_tay_kho_hien_canh_bao_lop_bang_ben_qua_rerun(kg, monkeypatch):
    """T1-202 / RV-2 (nhánh Thêm dòng tay): kq.canh_bao của lớp bảng (dòng bị ghi nhầm vì có người dời dòng trên web lúc ghi…) phải hiện
    bằng st.warning sau st.rerun và còn ở lượt chạy lại kế tiếp — không chỉ toast 'Đã thêm dòng'."""
    _bang(kg)
    at = _run()
    goc = review.sua_ra_soat_sheets

    def co_canh_bao(*a, **kw):
        kq, n = goc(*a, **kw)
        kq.canh_bao.append('Dòng 3 của "Rà soát" đổi chỗ trong lúc ghi nên bị ghi nhầm — xem lịch sử phiên bản của Sheet')
        return kq, n
    monkeypatch.setattr(review, 'sua_ra_soat_sheets', co_canh_bao)
    _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
    _nut(at, 'Thêm dòng').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert any('ghi nhầm' in w.value for w in at.warning), _thong_bao(at)
    at.run()                                                     # lượt bất kỳ sau đó: cảnh báo vẫn còn
    assert any('ghi nhầm' in w.value for w in at.warning), _thong_bao(at)


# ---------------------------------------------------------------- T2-202: kết nối kho cũ sau nạp lại code + F5
@pytest.mark.ma_nguon
def test_t2_202_ra_soat_kho_ket_noi_cu_sau_nap_lai_lam_vo_trang(kg, monkeypatch, giu_module_kho):
    """T2-202: _ket_noi là st.cache_resource (ttl 1800) KHÔNG khóa theo lớp Kho đang nạp như 5_ban_do.py. Đã mở trang ở chế độ kho →
    sửa bất kỳ file .py cục bộ → F5: core/nap_lai gỡ gói kho khỏi sys.modules, app.py xóa cache_data (không xóa cache_resource) →
    _phien_kho chạy lại với Kho CŨ, trả TepKho của lớp cũ → st.cache_data pickle → PicklingError → trang vỡ. ĐÚNG: trang vẽ lại bình
    thường. (Khác bản hunter: kết nối giả dựng bằng lớp Kho / Bang đang nạp lúc gọi — như kho.mo_kho_bang thật sau khi nạp lại — và
    nạp lại bằng nap_lai.kiem_tra thật trên scripts/kho; bản hunter dựng bằng lớp cũ nên đỏ cả khi đã sửa.)"""
    _bang(kg)

    def mo_theo_lop_dang_nap():
        kk, bb = importlib.import_module('kho.kho'), importlib.import_module('kho.bang')
        k = kk.Kho(kg.mc.ket_noi(AN), kg.mc.goc, KHO, kk.NguoiLam(may='MAY01', email=AN, viec='ra_soat'), cho_chi_muc=0)
        return k, bb.Bang(kg.ms.ket_noi(AN), k.ai, KHO)
    monkeypatch.setattr(ra_soat, 'ket_noi_kho', mo_theo_lop_dang_nap)
    at = _run()
    _nap_lai_nhu_app(monkeypatch)
    at.run()
    assert not at.exception, _loi(at)
    assert any(b.label == 'Lưu' for b in at.button)


# ---------------------------------------------------------------- T2-209: lỗi kho lúc đọc bảng / ảnh nằm ngoài try
def test_t2_209b_ra_soat_kho_loi_doc_bang_traceback(kg, monkeypatch):
    """T2-209: try/except KhoLoi chỉ bọc kết nối + liệt kê phiên; _rows_kho và _trang_kho đọc kho ngoài try → lỗi kho lúc đó (mất mạng,
    hết hạn đăng nhập) thành traceback. ĐÚNG: st.error 'Không đọc được kho Drive: …'."""
    _bang(kg)

    def mat_mang(*a, **kw):
        raise KhoMatKetNoi('Mất mạng khi đọc Sheet')
    monkeypatch.setattr(review, 'doc_ra_soat_sheets', mat_mang)
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    assert any(e.value.startswith('Không đọc được kho Drive') for e in at.error), [e.value for e in at.error]


def test_t2_209c_ra_soat_kho_loi_doc_anh_trang_traceback(kg, monkeypatch):
    """T2-209 (khối ảnh): _trang_kho (tìm ảnh trang trên kho) lỗi mạng khi chuyển dòng → traceback. ĐÚNG: st.error 'Không đọc được
    ảnh trang trên kho Drive: …'."""
    _bang(kg)

    def mat_mang(*a, **kw):
        raise KhoMatKetNoi('Mất mạng khi tìm ảnh trang')
    monkeypatch.setattr(ra_soat, 'trang_kho', mat_mang)
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    assert any(e.value.startswith('Không đọc được ảnh trang trên kho Drive') for e in at.error), [e.value for e in at.error]


# ---------------------------------------------------------------- T8-203: ra_soat.xlsx cụt (write_review ghi thẳng)
def _dong_b4(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    return r


def _phien_bang_cut(cfg, ma='dot1'):
    """Phiên có ho_so/HS1/HS1.json, manifest và ra_soat.xlsx bị cụt — như Bước 4 bị giết giữa wb.save."""
    td = cfg.thu_muc_dot(ma)
    (td['HO_SO'] / 'HS1').mkdir(parents=True)
    (td['HO_SO'] / 'HS1' / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'documents': [], 'rows': [_dong_b4('HS1')], 'issues': []}),
                                                   encoding='utf-8')
    td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
    review.write_review(td['RA_SOAT'], [_dong_b4('HS1')], [], {'HS1': (1, 0)})
    nd = td['RA_SOAT'].read_bytes()
    td['RA_SOAT'].write_bytes(nd[: len(nd) // 2])
    return td


def test_trang_ra_soat_bang_cut_khong_vo_trang(dia_ban_tam):
    """T8-203a: trang Rà soát OCR mở phiên có ra_soat.xlsx cụt. ĐÚNG: st.error 'Không đọc được bảng rà soát … chạy Bước 4
    --chi-tao-ra-soat' rồi dừng. Hiện: traceback zipfile.BadZipFile từ openpyxl (_rows → review.read_review)."""
    _phien_bang_cut(dia_ban_tam)
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any('bảng rà soát' in e.value and 'chi-tao-ra-soat' in e.value for e in at.error), [e.value for e in at.error]


def test_buoc5_bang_cut_bao_ro_khong_traceback(dia_ban_tam, monkeypatch):
    """T8-203b: Bước 5 đọc ra_soat.xlsx cụt. ĐÚNG: SystemExit '✗ Không đọc được bảng rà soát …'. Hiện: traceback BadZipFile."""
    td = _phien_bang_cut(dia_ban_tam)
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', 'dot1', '--dia-ban', 't/p'])
    with pytest.raises(SystemExit, match='bảng rà soát'):
        b5.main()


def test_t8_203_write_review_ghi_qua_file_tam(tmp_path, monkeypatch):
    """T8-203 (gốc): write_review ghi file tạm rồi os.replace như update_review — bị ngắt giữa lúc lưu thì ra_soat.xlsx cũ còn nguyên
    (hoặc chưa có), không có file đích cụt; file tạm không trùng mẫu 'ra_soat*.xlsx' của list_ra_soat."""
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, [_dong_b4('HS1')], [], {'HS1': (1, 0)})
    truoc = p.read_bytes()

    def ngat(self, ten):
        open(ten, 'wb').write(b'PK\x03\x04 cut')
        raise OSError('mất điện giữa lúc lưu (giả)')
    monkeypatch.setattr(openpyxl.Workbook, 'save', ngat)
    with pytest.raises(OSError):
        review.write_review(p, [_dong_b4('HS2')], [], {'HS2': (1, 0)})
    assert p.read_bytes() == truoc and sorted(x.name for x in tmp_path.iterdir()) == ['ra_soat.xlsx']


# ---------------------------------------------------------------- T2-206: Sẵn sàng? Bước 5 đếm trạng thái lạ là đạt chuẩn
def test_t2_206_readiness_buoc5_dem_trang_thai_la_la_dat_chuan(dia_ban_tam):
    """T2-206: dòng có 'Trạng thái rà soát' gõ tay 'đã kiểm' (ngoài danh mục), đủ C/D/I/J. ĐÚNG: dòng "Sẵn sàng?" Bước 5 đếm dòng đó là
    CHƯA đạt — Bước 5 coi mọi dòng != 'Đã kiểm' là chưa đạt và trang Rà soát coi trạng thái lạ là Chưa kiểm."""
    _phien_gia(dia_ban_tam, tt={'HS1#1': 'đã kiểm', 'HS2#1': review.STATUS_DA})
    ds = commands.readiness(5)
    dong = [(dat, m) for dat, m in ds if 'đạt chuẩn' in m]
    assert dong, ds
    dat, m = dong[0]
    assert not dat and '1 chưa đạt' in m, m


def test_an_toan_t2_201_ra_soat_trang_thai_ngoai_danh_muc_khong_vo_trang(dia_ban_tam):
    """Control T2-201 (trang Rà soát coi trạng thái lạ là Chưa kiểm — cùng quy tắc T2-206 đòi ở Sẵn sàng?): ô gõ tay 'đã kiểm' → trang
    vẫn vẽ, radio là Chưa kiểm."""
    _phien_gia(dia_ban_tam, tt={'HS1#1': 'đã kiểm'})
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    at.multiselect(key='ra_soat_f_status').set_value([]).run()
    assert not at.exception, _loi(at)
    next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').select_index(0).run()
    assert not at.exception, _loi(at)
    assert next(r for r in at.radio if r.label == 'Trạng thái rà soát').value == review.STATUS_CHUA
