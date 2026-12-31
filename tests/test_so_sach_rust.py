"""Sổ sách xlsx bản Rust (rust/crates/so_sach qua module banin_loi) trùng bản Python: bảng rà soát (ocr/review.py — đọc, tạo, sửa ô, thêm
dòng tay, xóa dòng, nối dòng Bước 4), nhật ký quy chủ và áp vào file phân loại (quy_chu.py), sổ bàn giao (ban_giao.py), chia bảng rà soát
(ui/core/chia_gop_ra_soat.py); và công tắc loi_rust.choose_edit. Đọc so từng dòng, ghi so từng ô (trung_tam/so_xlsx.py). Bỏ qua khi chưa
dựng module. Dữ liệu giả."""

import logging
import os
import random
import shutil
import sys
import zipfile
from datetime import date, datetime
from pathlib import Path

import openpyxl
import pytest
from openpyxl.styles import PatternFill

import ban_giao
import loi_rust
import quy_chu
from core import chia_gop_ra_soat as cg
from ocr import review

so_xlsx = pytest.importorskip('trung_tam.so_xlsx')           # bản đóng gói không có trung_tam

GOC = Path(__file__).resolve().parents[1]
HO, TEN = ['Nguyễn Văn', 'Trần Thị', 'Đỗ Thị Ánh', 'Giáp Văn'], ['Giả', 'Thử', 'Mẫu', 'Ví Dụ', 'Nháp']


@pytest.fixture(scope='module')
def m():
    ten = 'banin_loi.dll' if os.name == 'nt' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)]
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    tep = next((str(u) for u in ung if u and os.path.isfile(u)), None)
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'doc_ra_soat'):
        pytest.skip('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)')
    return mod


# ---------------------------------------------------------------- dữ liệu giả
def _dong(r, i, ma=None):
    ma = ma or f'{r.choice("ABCĐ")}{r.choice("ABCD")} {i:06d}'
    d = {'_id': f'{ma}#{r.randint(1, 3)}', '_ma_ho_so': ma, '_phan_loai': r.choice(['Đủ C, D, I, J', 'Thiếu D', 'Chưa OCR xong']),
         '_rel': r.choice(['Chủ trên GCN', 'Chủ trên GCN (đính chính)', 'Trên GCN, thiếu GT', 'Chỉ có GT, chưa thấy tên trên GCN', '']),
         '_issues': r.choice([[], ['Ngày sinh chỉ đọc được "1960"', 'chữ viết tay không chắc'], ['Số giấy tờ trên GCN (123456789) khác GT (987654321)'],
                              ['Biến động: chuyển nhượng cho người khác', 'Biến động: chuyển nhượng cho người khác']]),
         '_file_gcn': r.choice([f'{ma} - GCN.pdf', '']), '_file_gt': f'{ma} - GT.pdf', '_so_trang': r.choice(['2 / 1', 3, '']),
         '_fields_src': {c: {'conf': r.choice([95, 50.5, None])} for c in r.sample(['C', 'H', 'I', 'AA'], 2)},
         'C': ma, 'D': r.choice([date(r.randint(1995, 2026), r.randint(1, 12), r.randint(1, 28)), '', '2019']),
         'E': f'CN {i:05d}', 'H': f'{r.choice(HO)} {r.choice(TEN)}', 'I': r.choice([''.join(r.choice('0123456789') for _ in range(12)), '', 'Chết']),
         'J': r.choice([date(r.randint(1930, 2005), r.randint(1, 12), r.randint(1, 28)), 1965, '1970', 'khoảng 1950', '']),
         'K': r.choice(['Nam', 'Nữ', '']), 'L': f'Thôn {r.choice("CDE")}, xã Giả', 'T': str(r.randint(1, 99)), 'U': f'{r.randint(1, 900)}',
         'V': r.choice(['', '12']), 'W': '', 'X': f'Thôn {r.choice("CDE")}', 'Z': r.choice(['ONT', 'CLN', '']), 'AA': r.choice([round(r.uniform(5, 900), 1), '', '12,5', 0]),
         'AB': r.choice(['Nhận chuyển nhượng đất', 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', '']), 'AZ': r.choice(['', '123456789']),
         '_thoi_han': r.choice(['Lâu dài', '', None])}
    if r.random() < .1:
        d.update(C='CHUACOGIAY_07519_1_2', D='', _loai_ho_so='DDK')
    return d


def _bo(n, hat=1):
    r = random.Random(hat)
    rows = [_dong(r, i) for i in range(n)]
    seen, ra = set(), []
    for d in rows:
        if d['_id'] not in seen:
            seen.add(d['_id'])
            ra.append(d)
    ra[0].update(H='  Trần & <Thị> "Giả"  ', L='A\x0bB\x00C điều khiển', I='=SUM(1)', X='#N/A', _rel='Đơn ĐKĐĐ và thẻ CCCD lệch tên / số')
    skipped = [{'ma_ho_so': 'AB 000001', 'ten_file': 'x.pdf', 'trang_thai': 'bỏ qua', 'ly_do': 'trùng\x01', 'canh_bao': ''}, {'ma_ho_so': 'AC 000002'}]
    counts = {d['_ma_ho_so']: (r.randint(0, 2), r.randint(0, 3)) for d in ra}
    return ra, skipped, counts


def _hai(tmp_path, ten='ra_soat.xlsx', thu='ocr_thu'):
    """Hai đường dẫn cùng tên file, cùng tên thư mục cha (câu lỗi, tên sao lưu như nhau)."""
    a, b = tmp_path / 'py' / thu / ten, tmp_path / 'rs' / thu / ten
    a.parent.mkdir(parents=True)
    b.parent.mkdir(parents=True)
    return a, b


def _loi(f, *a):
    try:
        return 'kq', f(*a)
    except (ValueError, KeyError, SystemExit, RuntimeError) as e:
        return type(e).__name__, str(e)


def _bang(tmp_path, n=60, hat=1):
    rows, sk, ct = _bo(n, hat)
    f = tmp_path / 'goc' / 'ra_soat.xlsx'
    f.parent.mkdir(parents=True, exist_ok=True)
    review.write_review(f, rows, sk, ct)
    return f, rows


def _bang_kho(tmp_path):
    """Bảng đã qua tay người kiểm trong Excel: công thức, ô vàng màu theme, số ở cột chữ, ngày dạng chữ, NFD, dòng trống giữa chừng."""
    f, rows = _bang(tmp_path, 40, 3)
    wb = openpyxl.load_workbook(f)
    ws = wb[review.SHEET]
    hm = review._header_map(ws)
    ws.cell(2, hm['Trạng thái rà soát']).value = 'Đã kiểm'
    ws.cell(3, hm['Trạng thái rà soát']).value = 'Đã kiểm'
    ws.cell(4, hm['Ghi chú người kiểm']).value = '=B4'
    ws.cell(5, hm['C · Số phát hành GCN']).value = 123456.0
    ws.cell(6, hm['T · Số tờ ghi trên GCN']).value = 12
    ws.cell(7, hm['D · Ngày cấp GCN']).value = '05/07/2001'
    ws.cell(8, hm['J · Ngày sinh']).value = '2001-02-30'
    ws.cell(9, hm['J · Ngày sinh']).value = '05/07/1971'
    ws.cell(10, hm['AA · Diện tích 1']).value = 'nhiều'
    ws.cell(11, hm['H · Họ và tên']).fill = PatternFill('solid', fgColor='FFFF00')
    ws.cell(12, hm['H · Họ và tên']).value = '=A12&"x"'
    ws.cell(13, hm['J · Ngày sinh']).value = datetime(1960, 1, 2, 3, 4)
    ws.cell(14, hm['AA · Diện tích 1']).value = True
    ws.insert_rows(16, 2)
    ws.cell(20, hm['ID dòng']).value = None
    ws.cell(21, hm['ID dòng']).value = ws.cell(22, hm['ID dòng']).value               # ID trùng
    ws.cell(ws.max_row + 1, hm['Mã hồ sơ']).value = 'AB 000009'                     # dòng gõ tay không ID
    wb.save(f)
    return f, rows


def _so_tep(a, b):
    assert so_xlsx.number_of(a, b) == []


# ---------------------------------------------------------------- đọc
def test_doc_trung(m, tmp_path):
    for f in (_bang(tmp_path)[0], _bang_kho(tmp_path / 'k')[0]):
        for full in (False, True):
            assert m.doc_ra_soat(f, full) == review.read_review(f, full)
        assert m.cac_id_ra_soat(f) == review.review_ids(f)


def test_doc_bang_hong(m, tmp_path):
    hong = tmp_path / 'hong.xlsx'
    hong.write_bytes(b'khong phai xlsx')
    cut = tmp_path / 'cut.xlsx'
    with zipfile.ZipFile(cut, 'w') as z:
        z.writestr('a.txt', 'x')
    thieu = tmp_path / 'thieu.xlsx'
    wb = openpyxl.Workbook()
    wb.active.title = 'Khác'
    wb.save(thieu)
    thieu_cot = tmp_path / 'thieu_cot.xlsx'
    wb = openpyxl.Workbook()
    wb.active.title = review.SHEET
    wb.active.append(['ID dòng', 'Mã hồ sơ'])
    wb.save(thieu_cot)
    for f in (hong, cut, thieu, thieu_cot, tmp_path / 'khong_co.xlsx'):
        try:
            py = 'kq', review.read_review(f)
        except (SystemExit, OSError) as e:
            py = type(e).__name__, str(e)
        try:
            rs = 'kq', m.doc_ra_soat(f)
        except (SystemExit, OSError) as e:
            rs = type(e).__name__, str(e)
        assert py == rs, f.name


# ---------------------------------------------------------------- ghi
def test_tao_trung(m, tmp_path):
    rows, sk, ct = _bo(80)
    a, b = _hai(tmp_path)
    review.write_review(a, rows, sk, ct)
    m.tao_ra_soat(b, rows, sk, ct)
    _so_tep(a, b)


def _sua_ca(rows):
    r0, r1, r2 = rows[0]['_id'], rows[1]['_id'], rows[2]['_id']
    return [
        ({r0: {'_trang_thai': 'Đã kiểm', '_ghi_chu': '=> sửa tay', 'H': 'Lê Văn Mới', 'D': date(2001, 2, 3), 'J': '1960', 'AA': '12.5'},
          r1: {'I': '012345678901', 'C': '', 'AA': 'abc', '_thoi_han': 15, 'AZ': 99, 'J': 'khoảng 1950', 'K': None}}, []),
        ({}, [{'_ma_ho_so': rows[3]['_ma_ho_so'], 'H': 'Thêm Tay', 'D': date(2020, 1, 1), '_file_gcn': 'a.pdf'},
              {'_ma_ho_so': ' AB 1 ', '_trang_thai': 'Loại bỏ', 'AA': 3}]),
        ({r2: {'X': '#N/A', 'L': 'x\x02y'}}, [{'_ma_ho_so': rows[3]['_ma_ho_so']}]),
        ({'khong co': {'H': 'x'}}, []),
        ({}, [{'H': 'không mã'}]),
    ]


@pytest.mark.parametrize('kho', [False, True])
def test_sua_trung(m, tmp_path, kho):
    goc, rows = (_bang_kho if kho else _bang)(tmp_path)
    for i, (doi, moi) in enumerate(_sua_ca(rows)):
        a, b = _hai(tmp_path / str(i))
        shutil.copy2(goc, a)
        shutil.copy2(goc, b)
        sl = (tmp_path / str(i) / 'sl_py', tmp_path / str(i) / 'sl_rs')
        py = _loi(review._write_review, a, doi, moi, sl[0])
        rs = _loi(m.sua_ra_soat, b, doi, moi, sl[1])
        assert py == rs, i
        _so_tep(a, b)
        assert len(list(sl[0].glob('*.xlsx'))) == len(list(sl[1].glob('*.xlsx')))


def test_sua_bang_doi_cu_thieu_cot(m, tmp_path):
    goc, rows = _bang(tmp_path, 10)
    wb = openpyxl.load_workbook(goc)
    ws = wb[review.SHEET]
    hm = review._header_map(ws)
    for t in ('AZ · Số CMND trên GCN', 'AL · Nguồn gốc 3', 'Thời hạn trên GCN (ghi chú, không vào báo cáo)'):
        ws.delete_cols(hm[t])
        hm = review._header_map(ws)
    wb.save(goc)
    a, b = _hai(tmp_path)
    shutil.copy2(goc, a)
    shutil.copy2(goc, b)
    doi = {rows[0]['_id']: {'AZ': '123', 'AL': 'x', '_thoi_han': 'y'}}
    assert review._write_review(a, doi, [{'_ma_ho_so': 'Q', 'AZ': 5}], None) == m.sua_ra_soat(b, doi, [{'_ma_ho_so': 'Q', 'AZ': 5}], None)
    _so_tep(a, b)


def test_xoa_trung(m, tmp_path):
    goc, rows = _bang_kho(tmp_path)
    ids = review.read_review(goc)
    dup = review._text(openpyxl.load_workbook(goc)[review.SHEET].cell(21, 1).value)
    for i, x in enumerate([ids[5]['_id'], dup, 'khong co', ids[-2]['_id']]):
        a, b = _hai(tmp_path / str(i))
        shutil.copy2(goc, a)
        shutil.copy2(goc, b)
        assert _loi(review._delete_row, a, x, None) == _loi(m.xoa_dong_ra_soat, b, x, None), i
        _so_tep(a, b)


def test_noi_trung(m, tmp_path):
    goc, rows = _bang_kho(tmp_path)
    moi, sk, ct = _bo(30, 9)
    ma0 = rows[0]['_ma_ho_so']
    cho = [rows[1]['_ma_ho_so'], 'khong co']
    wb = openpyxl.load_workbook(goc)
    ws = wb[review.SHEET]
    ws.cell(ws.max_row + 1, 1).value = review.id_for_error(cho[0])
    wb.save(goc)
    may = {k: v for k, v in rows[4].items() if not k.startswith('_')}
    dong_cu = {rows[2]['_id']: dict(rows[2]), rows[3]['_id']: None, rows[4]['_id']: may, 'khong co': None, rows[0]['_id']: dict(rows[0])}
    for i, (r, s, c, ch, dc) in enumerate([(moi, sk, ct, cho, dong_cu), (rows[:3] + moi[:2], sk, ct, (), None), ([], [], {}, (), None),
                                           (moi[:1], [], {ma0: (1, 1)}, (), None)]):
        a, b = _hai(tmp_path / str(i))
        shutil.copy2(goc, a)
        shutil.copy2(goc, b)
        py = review._append(a, r, s, c, ch, 'OCR lại', None, 5, dc)
        rs = m.noi_ra_soat(b, r, s, c, ch, 'OCR lại', None, 5, dc)
        assert py == rs, i
        _so_tep(a, b)
    # lần hai: tab phụ đã đúng, dòng đã có → không ghi
    a, b = _hai(tmp_path / 'lai')
    shutil.copy2(goc, a)
    review._append(a, moi, sk, ct, (), '', None, 5, None)
    shutil.copy2(a, b)
    t = b.stat().st_mtime_ns
    assert m.noi_ra_soat(b, moi, sk, ct, (), '', None, 5, None) == review._append(a, moi, sk, ct, (), '', None, 5, None) == (0, 0, [])
    assert b.stat().st_mtime_ns == t


DAU = ['=1+1', '+84 912 345 678', '-x', '@SUM(A1)', "=cmd|' /C calc'!A0", '=HYPERLINK("http://vi-du.invalid","y")']


def _khong_cong_thuc(*tep):
    for f in tep:
        la = [f'{ws.title}!{o.coordinate}' for ws in openpyxl.load_workbook(f).worksheets for hang in ws.iter_rows() for o in hang if o.data_type == 'f']
        assert la == [], f


def test_chu_dau_cong_thuc_la_o_chu(m, tmp_path):
    """BM-9: chữ tự do bắt đầu bằng = + - @ — tạo bảng, sửa ô, thêm dòng tay, nối dòng, chia bảng, sổ bàn giao: hai bản cùng ghi Ô CHỮ
    nguyên văn (không ô nào thành công thức), đọc lại đúng từng ký tự ở cả hai bản."""
    r = random.Random(11)
    cot = ['C', 'E', 'H', 'I', 'J', 'K', 'L', 'T', 'U', 'V', 'W', 'X', 'Z', 'AA', 'AB', 'AZ', '_thoi_han', '_rel', '_phan_loai', '_file_gcn',
           '_file_gt', '_so_trang']
    rows = [_dong(r, i, ma=f'{s} HS{i}') | dict.fromkeys(cot, s) | {'_issues': [s, 'x']} for i, s in enumerate(DAU)]
    sk = [dict.fromkeys(review.SKIP_KEY, s) for s in DAU]
    ct = {d['_ma_ho_so']: (1, 2) for d in rows}
    a, b = _hai(tmp_path / 'tao')
    review.write_review(a, rows, sk, ct)
    m.tao_ra_soat(b, rows, sk, ct)
    _so_tep(a, b)
    _khong_cong_thuc(a, b)
    doc = review.read_review(a, True)
    assert doc == m.doc_ra_soat(a, True) == m.doc_ra_soat(b, True) == review.read_review(b, True)
    for d, s in zip(doc, DAU):
        assert [d[c] for c in ('H', 'L', 'X', 'AB', 'J', '_rel', '_file_gcn')] == [s] * 7 and d['_ma_ho_so'].startswith(s)
        assert d['_issues'] == f'{s} | x' and d['AA'] == ''
    goc = a

    # sửa ô + thêm dòng tay
    doi = {rows[0]['_id']: {'_ghi_chu': DAU[5], 'H': DAU[4], 'AA': DAU[0], 'J': DAU[1], 'L': DAU[2]}, rows[1]['_id']: {'_ghi_chu': DAU[3], 'X': DAU[0]}}
    moi = [{'_ma_ho_so': rows[2]['_ma_ho_so'], 'H': DAU[3], '_file_gcn': DAU[0], '_file_gt': DAU[1], '_ghi_chu': DAU[2]}]
    a, b = _hai(tmp_path / 'sua')
    shutil.copy2(goc, a)
    shutil.copy2(goc, b)
    assert review._write_review(a, doi, moi, None) == m.sua_ra_soat(b, doi, moi, None) == (2, 1)
    _so_tep(a, b)
    _khong_cong_thuc(a, b)
    doc = {d['_id']: d for d in review.read_review(a, True)}
    assert review.read_review(a, True) == m.doc_ra_soat(b, True)
    assert (doc[rows[0]['_id']]['_ghi_chu_kiem'], doc[rows[0]['_id']]['H'], doc[rows[1]['_id']]['X']) == (DAU[5], DAU[4], DAU[0])
    assert doc[f'{rows[2]["_ma_ho_so"]}#tay1']['_file_gcn'] == DAU[0]
    sua = a

    # nối dòng Bước 4: dòng mới, tab phụ, ghi chú Loại bỏ
    them = [_dong(r, 50 + i, ma=f'{s} MOI{i}') | dict.fromkeys(cot, s) for i, s in enumerate(DAU[:3])]
    wb = openpyxl.load_workbook(sua)
    wb[review.SHEET].cell(wb[review.SHEET].max_row + 1, 1).value = review.id_for_error('=cho')
    wb[review.SHEET].cell(wb[review.SHEET].max_row, 1).data_type = 's'
    wb.save(sua)
    a, b = _hai(tmp_path / 'noi')
    shutil.copy2(sua, a)
    shutil.copy2(sua, b)
    ct2 = {d['_ma_ho_so']: (2, 1) for d in them}
    py = review._append(a, them, sk[:2], ct2, ['=cho'], DAU[0], None, 5, {rows[3]['_id']: dict(rows[3])})
    assert py == m.noi_ra_soat(b, them, sk[:2], ct2, ['=cho'], DAU[0], None, 5, {rows[3]['_id']: dict(rows[3])}) and py[:2] == (3, 2)
    _so_tep(a, b)
    _khong_cong_thuc(a, b)
    doc = {d['_id']: d for d in review.read_review(a, True)}
    assert review.read_review(a, True) == m.doc_ra_soat(b, True)
    assert doc[review.id_for_error('=cho')]['_ghi_chu_kiem'] == DAU[0] and doc[rows[3]['_id']]['_ghi_chu_kiem'] == DAU[0]
    assert doc[rows[0]['_id']]['H'] == DAU[4] and doc[them[0]['_id']]['H'] == DAU[0]

    # chia bảng: mã hồ sơ '=…' ở tab ẩn _CHIA
    mas = sorted({d['_ma_ho_so'] for d in rows})[:4]
    c1, c2 = tmp_path / 'c1.xlsx', tmp_path / 'c2.xlsx'
    dau = {'id': '20261128_101010', 'phien': 'p', 'nguoi': '=Phần 1', 'luc': '2026-11-28T10:10:10', 'bang': 'ra_soat.xlsx'}
    assert cg.filter_table(a, c1, mas, dau) == m.loc_bang_ra_soat(a, c2, mas, dau) == 5        # 4 dòng máy đọc + dòng thêm tay
    _so_tep(c1, c2)
    _khong_cong_thuc(c1, c2)
    assert cg.read_split_header(c1) == m.doc_dau_chia(c2) and cg.read_split_header(c1)['ma'] == mas

    # sổ bàn giao
    dong = [{'ma': s, 'phien': s, 'thon': s, 'bao_cao': s, 'ngay': '2026-11-20', 'ghi_chu': s, 'dong': 3, 'dau': s, 'luc': '2026-11-20T10:00:00',
             'may': s} for s in DAU]
    (tmp_path / 'x.xlsx').write_bytes(ban_giao.ledger_bytes(dong))
    (tmp_path / 'y.xlsx').write_bytes(m.noi_dung_ban_giao(dong))
    _so_tep(tmp_path / 'x.xlsx', tmp_path / 'y.xlsx')
    _khong_cong_thuc(tmp_path / 'x.xlsx', tmp_path / 'y.xlsx')
    assert ban_giao.read_entries(tmp_path / 'y.xlsx') == ban_giao.read_entries(tmp_path / 'x.xlsx') == [{**d, 'dong': '3'} for d in dong]


def test_dang_mo_trong_excel(m, tmp_path):
    """File bị chương trình khác giữ (Excel): PermissionError như bản Python, file không đổi, không sót file tạm."""
    if os.name != 'nt':
        pytest.skip('khóa file của Windows')
    goc, rows = _bang(tmp_path, 5)
    with open(goc, 'rb'):
        for f in (review._write_review, m.sua_ra_soat):
            with pytest.raises(PermissionError):
                f(goc, {rows[0]['_id']: {'H': 'x'}}, [], None)
    assert [p.name for p in goc.parent.iterdir()] == ['ra_soat.xlsx']


# ---------------------------------------------------------------- chia bảng
def test_chia_trung(m, tmp_path):
    goc, rows = _bang_kho(tmp_path)
    mas = sorted({r['_ma_ho_so'] for r in rows})[::2]
    a, b = tmp_path / 'a.xlsx', tmp_path / 'b.xlsx'
    dau = {'id': '20261123_101010', 'phien': 'p', 'nguoi': 'Phần 1', 'luc': '2026-11-23T10:10:10', 'bang': 'ra_soat.xlsx'}
    assert cg.filter_table(goc, a, mas, dau) == m.loc_bang_ra_soat(goc, b, mas, dau)
    _so_tep(a, b)
    assert cg.read_split_header(a) == m.doc_dau_chia(b) == m.doc_dau_chia(a)
    for f in (goc, tmp_path / 'khong.xlsx', tmp_path / 'k.txt'):
        assert cg.read_split_header(f) == m.doc_dau_chia(f)


def test_chia_o_xa_o_dong_bi_bo(m, tmp_path):
    """Ô có kiểu xa nhất (cột AZ) nằm ở dòng bị lọc bỏ: vùng lọc của bảng chia vẫn tới cột đó như bản Python (iter_rows của _mo_ghi tạo ô
    tới cột cuối ở mọi dòng, _header_map ở dòng tiêu đề), cả khi lọc bỏ hết dòng."""
    goc, rows = _bang(tmp_path, 12)
    wb = openpyxl.load_workbook(goc)
    ws = wb[review.SHEET]
    ws.cell(ws.max_row + 3, 52).fill = PatternFill('solid', fgColor='FFC6EFCE')
    wb.save(goc)
    for i, mas in enumerate([[rows[0]['_ma_ho_so']], []]):
        a, b = tmp_path / f'a{i}.xlsx', tmp_path / f'b{i}.xlsx'
        assert cg.filter_table(goc, a, mas, {'id': 'x'}) == m.loc_bang_ra_soat(goc, b, mas, {'id': 'x'})
        _so_tep(a, b)


def _td(d):
    td = {'BATCH': d, 'DOSSIER': d / 'ho_so', 'MANIFEST': d / 'manifest.json', 'SUMMARY': d / 'tong_ket.json', 'LOG': d / 'log'}
    return td


def test_chia_phien_trung(m, tmp_path):
    goc, rows = _bang(tmp_path, 30)
    mas = sorted({r['_ma_ho_so'] for r in rows})
    giao = [('Phần 1', mas[:5] + mas[:1]), (' Phần  2 ', mas[5:9] + ['ZZ 999999'][:0])]
    luc = datetime(2026, 11, 23, 10, 11, 12)
    kq = {}
    for ban in ('py', 'rs'):
        d = tmp_path / ban / 'dot' / 'p'
        (d / 'ho_so' / mas[0]).mkdir(parents=True)
        (d / 'ho_so' / mas[0] / 'a - GCN.pdf').write_bytes(b'%PDF gia')
        (d / 'ho_so' / mas[0] / 'con').mkdir()
        (d / 'ho_so' / mas[0] / 'con' / 'B.json').write_text('{}', encoding='utf-8')
        (d / 'manifest.json').write_text('{}', encoding='utf-8')
        for f in [d / 'manifest.json', *(d / 'ho_so').rglob('*')]:      # giờ trong ZIP: hai bản tạo cách nhau vài giây (chế độ so chậm hơn)
            os.utime(f, (1_700_000_000, 1_700_000_000))
        bang = d / 'ra_soat.xlsx'
        shutil.copy2(goc, bang)
        td = _td(d)
        if ban == 'py':
            j = cg.split_session(td, bang, 'p', giao, 'data/x/y/dot/p', luc)
            j['thu_muc'] = Path(j['thu_muc']).name
        else:
            j, t = m.chia_phien_ra_soat((td['BATCH'], td['DOSSIER'], td['MANIFEST'], td['SUMMARY']), bang, 'p', giao, 'data/x/y/dot/p',
                                        luc.isoformat())
            j['thu_muc'] = Path(t).name
        kq[ban] = j, d / 'chia' / j['id']
    assert kq['py'][0] == kq['rs'][0]
    pa, pb = kq['py'][1], kq['rs'][1]
    assert (pa / 'chia.json').read_bytes() == (pb / 'chia.json').read_bytes()
    assert sorted(p.name for p in pa.iterdir()) == sorted(p.name for p in pb.iterdir())
    for z in pa.glob('*.zip'):
        with zipfile.ZipFile(z) as za, zipfile.ZipFile(pb / z.name) as zb:
            def muc(z):                     # bảng lọc ghi lúc chạy: giờ hai bản khác nhau
                return [(i.filename, None if i.filename.endswith('.xlsx') else i.date_time, i.compress_type) for i in z.infolist()]
            assert muc(za) == muc(zb)
            for i in za.infolist():
                if i.filename.endswith('.xlsx'):
                    (tmp_path / 'za.xlsx').write_bytes(za.read(i.filename))
                    (tmp_path / 'zb.xlsx').write_bytes(zb.read(i.filename))
                    _so_tep(tmp_path / 'za.xlsx', tmp_path / 'zb.xlsx')
                else:
                    assert za.read(i.filename) == zb.read(i.filename)
    with pytest.raises(ValueError) as a:
        cg._validate_assignments([('x', ['khong co'])], set(mas))
    with pytest.raises(ValueError) as b:
        m.chia_phien_ra_soat((pa, pa / 'ho_so', pa / 'm', pa / 't'), goc, 'p', [('x', ['khong co'])], '', luc.isoformat())
    assert str(a.value) == str(b.value)


# ---------------------------------------------------------------- sổ bàn giao
def test_ban_giao_trung(m, tmp_path):
    dong = [{'ma': 'AB 000001', 'phien': 'p', 'thon': 'Thôn C', 'bao_cao': 'bao_cao_ocr/a.xlsx', 'ngay': '2026-11-20', 'ghi_chu': '=x', 'dong': 3,
             'dau': 'abc', 'luc': '2026-11-20T10:00:00', 'may': 'MAY'}, {'ma': 'AC 2', 'bao_cao': 'b', 'dong': ''}]
    a, b = _hai(tmp_path, ban_giao.FILE_NAME, 'ban_giao')
    (tmp_path / 'x.xlsx').write_bytes(ban_giao.ledger_bytes(dong))
    (tmp_path / 'y.xlsx').write_bytes(m.noi_dung_ban_giao(dong))
    _so_tep(tmp_path / 'x.xlsx', tmp_path / 'y.xlsx')
    for lan in range(2):
        ban_giao._write_entries(a, dong[lan:])
        m.ghi_so_ban_giao(b, dong[lan:])
        _so_tep(a, b)
    assert sorted(p.name for p in a.parent.rglob('*')) == sorted(p.name for p in b.parent.rglob('*'))
    assert ban_giao.read_entries(a) == ban_giao.read_entries(b)


# ---------------------------------------------------------------- quy chủ
def _nk_dong(r, i):
    return {'Thời điểm': r.choice(['', f'2026-11-{r.randint(10, 20)} {r.randint(0, 23):02d}:{r.randint(0, 59):02d}:00', '2026-11-15', 'hôm qua',
                                   '2026-11-15T08:00', '20261116']),
            'Máy': r.choice(['', 'MAY-1']), 'TDP': r.choice(['', 'Tổ 1', 'TỔ  1', 'Tổ 2']), 'Phiên': 'p1',
            'Sheet': r.choice(['TỔNG HỢP', quy_chu.OUTSIDE_LIST]), 'Mã tờ-thửa': f'{r.randint(1, 3)}-{r.randint(1, 30)}',
            'Cột': r.choice(quy_chu.COLUMN_EDIT + ('Khác',)), 'Cũ': '', 'Mới': r.choice(['Nguyễn Văn Giả', '', '=> ghi chú', '#N/A', 'Trần Thị Thử'])}


def test_nhat_ky_trung(m, tmp_path):
    r = random.Random(4)
    a, b = _hai(tmp_path, 'nhat_ky_quy_chu.xlsx', 'ban_do')
    for lan in range(3):
        dong = [_nk_dong(r, i) for i in range(r.randint(1, 6))]
        quy_chu._write_journal(a, dong, '2026-11-23 10:00:00', 'MAY')
        m.ghi_nhat_ky_quy_chu(b, dong, '2026-11-23 10:00:00', 'MAY')
        _so_tep(a, b)
    assert quy_chu.read_journal(a) == m.doc_nhat_ky_quy_chu(a) == m.doc_nhat_ky_quy_chu(b)
    assert sorted(p.name for p in a.parent.rglob('*')) == sorted(p.name for p in b.parent.rglob('*'))     # sao lưu đầu ngày
    nk = [_nk_dong(r, i) for i in range(300)]
    for tdp in (None, '', 'tổ 1'):
        assert quy_chu.latest(nk, tdp) == m.moi_nhat_quy_chu(nk, tdp)
    wb = openpyxl.Workbook()
    wb.active.title = 'Khác'
    wb.save(tmp_path / 'sai.xlsx')
    (tmp_path / 'hong.xlsx').write_bytes(b'x')
    for f in ('sai.xlsx', 'hong.xlsx'):
        assert _loi(quy_chu.read_journal, tmp_path / f) == _loi(m.doc_nhat_ky_quy_chu, tmp_path / f)


def _phan_loai(f, r):
    wb = openpyxl.Workbook()
    for k, ten in enumerate(['TỔNG HỢP', 'Cần quy chủ', 'Khác']):
        ws = wb.active if k == 0 else wb.create_sheet(ten)
        ws.title = ten
        ws.append(['DANH SÁCH'])
        ws.append(['STT', 'Mã tờ-thửa', 'Tên chủ', 'Ghi chú', 'Thông tin chủ'] if k < 2 else ['STT', 'Tên'])
        for i in range(200):
            ws.append([i, f'{r.randint(1, 3)}-{i % 30 + 1}', r.choice(['', 'Cũ Văn A', None]), r.choice(['', 'gc']), ''])
    wb.save(f)


def test_ap_quy_chu_trung(m, tmp_path):
    r = random.Random(5)
    nk = [_nk_dong(r, i) for i in range(200)]
    can = quy_chu.latest(nk, None)
    a, b = _hai(tmp_path, 'PHAN_LOAI_DAT.xlsx', 'phan_loai')
    _phan_loai(a, r)
    shutil.copy2(a, b)
    da, db = (lambda s: (s.st_mtime_ns, s.st_size))(a.stat()), (lambda s: (s.st_mtime_ns, s.st_size))(b.stat())
    assert quy_chu._apply_file(a, can, da) == m.ap_quy_chu(b, can, db)
    _so_tep(a, b)
    assert sorted(p.name for p in a.parent.rglob('*')) == sorted(p.name for p in b.parent.rglob('*'))
    # lần hai không đổi gì; file bị ghi lại giữa chừng → RuntimeError
    assert quy_chu._apply_file(a, can, (a.stat().st_mtime_ns, a.stat().st_size))['o'] == 0 == m.ap_quy_chu(b, can, (1, 1))['o']
    can2 = quy_chu.latest(nk + [dict(nk[0], **{'Thời điểm': '2027-01-01 00:00:00', 'Sheet': 'x', 'Cột': 'Tên chủ', 'Mới': 'Mới Hơn'})])
    assert _loi(quy_chu._apply_file, a, can2, (1, 1)) == _loi(m.ap_quy_chu, b, can2, (1, 1))


# ---------------------------------------------------------------- công tắc
def test_chon_sua(m, tmp_path, monkeypatch, caplog):
    """Chế độ so: bản Python ghi thật, bản Rust ghi file tạm trên bản chép, không lệch; chế độ 1: chạy bản Rust."""
    monkeypatch.setattr(loi_rust, 'DIFFS', type(loi_rust.DIFFS)())
    goc, rows = _bang_kho(tmp_path)
    doi, moi = _sua_ca(rows)[0]
    so = loi_rust.choose_edit('sua_ra_soat', m=m, mode='so')(review._write_review)
    a, b = _hai(tmp_path / 's')
    shutil.copy2(goc, a)
    shutil.copy2(goc, b)
    with caplog.at_level(logging.WARNING, logger='loi_rust'):
        assert so(a, doi, moi, None) == review._write_review(b, doi, moi, None)
        so_noi = loi_rust.choose_edit('noi_ra_soat', m=m, mode='so')(review._append)
        assert so_noi(a, rows[:3], [], {}, (), '', None, 5, None) == (0, 0, [])
        so_doc = loi_rust.choose_read('doc_ra_soat', m=m, mode='so')(review.read_review)
        assert so_doc(a, True) == review.read_review(b, True)
        so_tao = loi_rust.choose_edit('tao_ra_soat', m=m, mode='so')(review.write_review)
        (tmp_path / 'moi').mkdir()
        so_tao(tmp_path / 'moi' / 'ra_soat.xlsx', *_bo(10))
        so_loc = loi_rust.choose_edit('loc_bang_ra_soat', lambda g, ra, n, d, mas, dau: g(n, ra or d, mas, dau), file_index=1, m=m, mode='so')(cg.filter_table)
        so_loc(goc, tmp_path / 'loc.xlsx', {rows[0]['_ma_ho_so']}, {'id': 'x'})
    assert not loi_rust.DIFFS and not [x for x in caplog.records if 'lệch' in x.getMessage() or 'không so' in x.getMessage()]
    review._append(b, rows[:3], [], {}, (), '', None, 5, None)
    _so_tep(a, b)
    chay = loi_rust.choose_edit('sua_ra_soat', m=m, mode='1')(review._write_review)
    with pytest.raises(KeyError):
        chay(a, {'khong co': {}}, [], None)
    assert loi_rust.choose_edit('sua_ra_soat', m=m, mode='0')(review._write_review) is review._write_review


def test_chon_sua_so_nhan_ra_ghi_khi_gio_sua_khong_doi(tmp_path, monkeypatch):
    """Chế độ so: bản Python ghi lại file trong cùng nhịp đồng hồ (giờ sửa không đổi) vẫn tính là có ghi — trước đây chỉ xét giờ sửa
    nên tính nhầm một chỗ lệch (CI đỏ chập chờn 23–24/11/2026)."""
    class Gia:
        class KhongChac(Exception):
            pass

        class PanicException(BaseException):
            pass

        @staticmethod
        def sua(path, x, ra=None):
            Path(ra).write_bytes(b'rust')
            return x

    def sua(path, x):
        gio = path.stat().st_mtime_ns
        path.write_text(f'py {x} dài hơn', encoding='utf-8')
        os.utime(path, ns=(gio, gio))
        return x
    monkeypatch.setattr(loi_rust, 'DIFFS', type(loi_rust.DIFFS)())
    monkeypatch.setattr(loi_rust, '_xlsx_compare', lambda: type('M', (), {'so': staticmethod(lambda x, y: [])}))
    p = tmp_path / 'x' / 'ra_soat.xlsx'
    p.parent.mkdir()
    p.write_text('cũ', encoding='utf-8')
    assert loi_rust.choose_edit('sua', m=Gia, mode='so')(sua)(p, 'a') == 'a'
    assert not loi_rust.DIFFS and p.read_text(encoding='utf-8') == 'py a dài hơn'


def test_chon_sua_so_ben_vung(tmp_path, monkeypatch, caplog):
    """Chế độ so: bản Rust ném lỗi khi bản Python chạy được → tính lệch, trả kết quả bản Python; không tạo được thư mục tạm → vẫn chạy
    bản Python; bản Rust chỉ ghi trong thư mục tạm, không đụng file thật."""
    class Gia:
        class KhongChac(Exception):
            pass

        class PanicException(BaseException):
            pass

        @staticmethod
        def sua(path, x, ra=None):
            assert ra is not None and Path(ra).parent != Path(path).parent
            if x == 'loi':
                raise KeyError('khác bản Python')
            if x == 'dung':
                raise SystemExit('dừng')
            if x == 'nhuong':
                raise Gia.KhongChac
            Path(ra).write_bytes(b'rust')
            return x

    def sua(path, x):
        Path(path).write_text(f'py {x}', encoding='utf-8')
        return x
    monkeypatch.setattr(loi_rust, 'DIFFS', type(loi_rust.DIFFS)())
    f = loi_rust.choose_edit('sua', m=Gia, mode='so')(sua)
    p = tmp_path / 'x' / 'ra_soat.xlsx'
    p.parent.mkdir()
    with caplog.at_level(logging.INFO, logger='loi_rust'):
        assert [f(p, x) for x in ('loi', 'dung', 'nhuong', 'a')] == ['loi', 'dung', 'nhuong', 'a']
    assert loi_rust.DIFFS == {'sua': 2}
    assert [q.name for q in p.parent.iterdir()] == ['ra_soat.xlsx'] and p.read_text(encoding='utf-8') == 'py a'
    assert 'khác bản Python' not in caplog.text

    def hong(*a, **k):
        raise OSError('đầy')
    monkeypatch.setattr(loi_rust.tempfile, 'TemporaryDirectory', hong)
    assert f(p, 'b') == 'b' and p.read_text(encoding='utf-8') == 'py b' and loi_rust.DIFFS == {'sua': 2}
