"""Lõi nghiệp vụ Rust (rust/crates/loi, module `banin_loi`) trùng bản Python, và cách chọn bản ở scripts/loi_rust.py. Dữ liệu giả.

Phần cần module bỏ qua khi máy chưa dựng (`cargo build --release -p banin_loi_py` trong rust/). Ca Python lệch ca đã lưu nghĩa là hàm đã
chuyển vừa bị sửa: sửa cả bản Rust rồi sinh lại ca (rust/README.md)."""

import os
import sys
import unicodedata
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]
CA = GOC / 'rust' / 'crates' / 'loi' / 'ca'
pytestmark = pytest.mark.skipif(not CA.is_dir(), reason='bản đóng gói không có rust/')
if CA.is_dir():
    sys.path.insert(0, str(CA))
    import ca as C

import loi_rust  # noqa: E402


def _tep():
    """Module đã dựng cho máy này: BANIN_LOI_RUST_TEP, rồi thư mục dựng của cargo."""
    ten = 'banin_loi.dll' if os.name == 'nt' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)]
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture(scope='module')
def m():
    tep = _tep()
    mod = loi_rust.load(tep) if tep else None
    if mod is None:
        pytest.skip('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)')
    return mod


def test_ca_con_dung_voi_ban_python():
    C._nap_duong()
    lech = []
    for ten, vao, ra in C.doc_ca():
        try:
            kq = C.ket_qua(C.goi_goc, ten, C.giai_ma(vao))
        except Exception as e:  # noqa: BLE001
            kq = repr(e)
        if kq != ra:
            lech.append((ten, vao, ra, kq))
    assert not lech, f'{len(lech)} ca lệch: {lech[:3]}'


def test_moi_ca_qua_module_rust(m):
    dem, lech = C.so_moi_ca(m)
    assert not lech, lech[:3]
    assert set(dem) == set(C.HAM)
    nhuong = sum(d[1] for d in dem.values())
    assert nhuong * 50 < sum(d[0] for d in dem.values()), dem


def test_tung_ma_ky_tu(m):
    """Khoảng trắng, chữ số, \\w, dấu rời, casefold, upper, NFC… của mọi mã ký tự (trừ mã chưa có trong bảng Unicode của Python này)."""
    cap = [(C.lay_ham(t), getattr(m, t)) for t in ('khong_dau', 'chuan_tdp', 'chuan_hoa_ten', 'ten_don_vi', 'fold', 'norm_name', 'chuan_to', 'nfc')]
    cap.append((C.lay_ham('phan_loai_nhan'), m.phan_loai_nhan))
    lech = []
    for i in range(0x110000):
        c = chr(i)
        if unicodedata.category(c) in ('Cn', 'Cs', 'Co'):
            continue
        for k, (f, g) in enumerate(cap):
            a = (f'a{c}1', set()) if k == 8 else (f'{c}a{c}',)
            if f(*a) != g(*a):
                lech.append((hex(i), f.__name__))
    # Unicode 16+ của Rust đổi chữ hoa / loại của vài ký tự đã có ở 15.1 (Python 3.13): IPA và chữ Ahom, không có trong tiếng Việt
    moi = {'0x19b', '0x264', '0x277', '0x27c', '0xa7d3', '0xa7d5', '0xab4b', '0xab4c', '0x1171e'}
    lech = [x for x in lech if x[0] not in moi]
    assert not lech, f'{len(lech)}: {lech[:20]}'


def test_kieu_tra_ve_va_nhuong(m):
    import config
    assert m.nfc(' á ') == 'á' and m.nfc(None) == '' and m.normalize_sheet(47.0) == '47'
    with pytest.raises(TypeError):
        m.normalize_tdp([])
    with pytest.raises(UnicodeEncodeError):
        m.normalize_tdp('a\udc80')
    with pytest.raises(m.KhongChac):
        m.tdp_from_filename('a/b.xlsx')
    with pytest.raises(ValueError, match='không hợp lệ'):
        m.read_sheet_range('5-3')
    # bản Python ném TypeError / AttributeError với None: bản Rust nhường chứ không trả '' (kiểm chéo 23/11/2026)
    for ten in ('strip_accents', 'fold', 'ten_thu_muc_ho_so'):
        with pytest.raises(TypeError):
            getattr(m, ten)(None)
    with pytest.raises(TypeError):
        m.tcvn3_to_unicode(None, 'tcvn3')
    assert m.tcvn3_to_unicode(None) is None and m.tcvn3_to_unicode(None, 'unicode') is None
    # iterator không bị đọc dở rồi mới nhường
    with pytest.raises(TypeError):
        m.build_polygons(iter([]))
    boc = loi_rust.choose('chuan_tdp', m, '1')(C.lay_ham('chuan_tdp'))
    assert boc('a\udc80  B') == 'a\udc80 b' and boc.__wrapped__ is C.lay_ham('chuan_tdp')
    boc = loi_rust.choose('tdp_tu_ten_file', m, '1')(C.lay_ham('tdp_tu_ten_file'))
    assert boc('C:/x/TDP Trung.xlsx') == 'Trung'
    boc = loi_rust.choose('doc_day_to', m, '1')(config.read_sheet_range)
    with pytest.raises(ValueError, match='không hợp lệ'):
        boc('5-3')


def test_doc_giay_to_nhu_ban_python(m):
    """Thứ tự khóa, kiểu số, đối tượng dùng chung; trang có tọa độ từ (cần Tesseract đọc lại dòng tên) thì nhường bản Python."""
    from ocr import extract
    bang = ('Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng\n9 | 108 | 300 | T | Lâu dài\n9 | 108 | 50 | Vườn | Lâu dài\n'
            'Ngày 02 tháng 11 năm 2003')
    trang = [extract.PageRead(file='a.pdf', page=1, status='ok', text=bang), extract.PageRead(file='a.pdf', page=2, status='loi', error='x')]
    kq = m.parse_gcn_pages(trang, 'CV 1')
    assert repr(kq) == repr(C.lay_ham('parse_gcn_pages')(trang, 'CV 1'))
    assert kq['thua'][0]['muc_dich_ds'][0] is kq['muc_dich'][0] and kq['thua'][0]['dien_tich']['value'] == 350.0
    the = extract.PageRead(file='b.pdf', page=1, status='ok', text='CĂN CƯỚC CÔNG DÂN\nSố: 012345678901\nHọ và tên:\nNGUYỄN VĂN A')
    the.words, the.offsets = [extract.Word('', 90.0, 1, 2, 3, 4, 0)], [(0, len(the.text), 0)]
    assert repr(m.parse_id_doc_page(the)) == repr(C.lay_ham('parse_gt_page')(the))
    # độ tin cậy số nguyên (≥ 0): sum() của Python cộng khác số thực → nhường; -1 (không đọc được) không vào tổng nên vẫn nhận
    the.words = [extract.Word('', 90, 1, 2, 3, 4, 0)]
    with pytest.raises(m.KhongChac):
        m.parse_id_doc_page(the)
    the.words = [extract.Word('', -1, 1, 2, 3, 4, 0)]
    assert repr(m.parse_id_doc_page(the)) == repr(C.lay_ham('parse_gt_page')(the))
    the.image = 'b.png'
    with pytest.raises(m.KhongChac):
        m.parse_id_doc_page(the)
    with pytest.raises(TypeError):
        m.parse_gcn_pages(iter(trang))


def test_ui_core_qua_module(m):
    """Hàm ui/core: lỗi gắn với ô (FormSai / LoiForm) ra LoiO có `truong`, datetime và set đi hai chiều, tham số theo tên."""
    from datetime import date, datetime
    from core import nhap_don_form, ra_soat
    with pytest.raises(m.LoiO, match='Giới tính') as e:
        m.gia_tri_form({'K': 'x'}, {}, False, '')
    assert isinstance(e.value, ValueError) and e.value.field == 'form.K'
    with pytest.raises(ra_soat.FormValueError) as e2:
        ra_soat.form_values({'K': 'x'}, {}, False, '')
    assert (str(e.value), e.value.field) == (e2.value.message, e2.value.field)
    dau = datetime(2026, 11, 2, 10, 0, 5, 7)
    assert m.gio_tu_chu('2026-11-02T10:00:05.000007') == C.lay_ham('gio_tu_chu')('2026-11-02T10:00:05.000007') == dau.replace(microsecond=0)
    assert m.gio_tu_chu(dau) == dau and m.dau_ky(dau, 'tuan') == date(2026, 11, 2)
    assert m.to_doi_thua({'xa_cu': [{'to_doi_thua': [5, '6']}]}) == {'5', '6'}
    assert m.phien_trong('ocr_a')['ma_da_kiem'] == set()
    assert m.rut_gon(ds=['a', 'b', 'a'], n=1) == 'a … (+1)'
    with pytest.raises(TypeError):
        m.rut_gon(['a'], 1, 2)
    with pytest.raises(TypeError):
        m.gio_tu_chu(datetime(2026, 1, 1, tzinfo=__import__('datetime').timezone.utc))
    gd1 = {'5_1': {'Tên chủ': 'Nguyễn Văn A', 'TDP': 'An Đức'}, '5_2': {'Thông tin chủ': 'Lê Văn A'}}
    assert m.tim_theo_chu(gd1, chuoi='van a') == C.lay_ham('tim_theo_chu')(gd1, None, 'van a')
    assert m.loai_dien_thoai('odt + cln') == nhap_don_form._land_codes('odt + cln') == ['ODT', 'CLN']


def test_che_do_0_khong_boc_gi():
    def f(x):
        return x
    assert loi_rust.choose('nfc', object(), '0')(f) is f
    assert loi_rust.choose('khong_co_ham_nay', object(), '1')(f) is f


class _Gia:
    """Module Rust giả trả sai để thử chế độ so."""
    class KhongChac(Exception):
        pass

    class PanicException(BaseException):
        pass

    @staticmethod
    def ham(x):
        if x == 'nhuong':
            raise _Gia.KhongChac
        if x == 'hong':
            raise _Gia.PanicException
        if x == 'loi':
            raise ValueError('khác câu')
        return x


def test_che_do_so_ghi_lech_khong_ghi_gia_tri(caplog, monkeypatch):
    monkeypatch.setattr(loi_rust, 'DIFFS', loi_rust.Counter())

    def ham(x):
        if x in ('loi', 'loi2'):
            raise ValueError('câu đúng')
        return x if x != 'bí mật' else 'khác'
    f = loi_rust.choose('ham', _Gia, 'so')(ham)
    assert [f(x) for x in ('a', 'nhuong', 'hong', 'bí mật', 'bí mật')] == ['a', 'nhuong', 'hong', 'khác', 'khác']
    assert loi_rust.DIFFS == {'ham': 2}
    for x in ('loi', 'loi2'):
        with pytest.raises(ValueError, match='câu đúng'):
            f(x)
    assert loi_rust.DIFFS == {'ham': 4}
    assert 'ham' in caplog.text and 'mật' not in caplog.text
    g = loi_rust.choose('ham', _Gia, '1')(ham)
    assert g('hong') == 'hong' and g('bí mật') == 'bí mật'


def test_cac_ham_dang_noi_deu_co_ca_va_ban_rust():
    """Tên ở @loi_rust.choose('…') phải là hàm có ca, đặt đúng trên hàm Python của ca đó."""
    import re
    thay = {}
    for goc in ('scripts', 'ui/core'):
        for p in (GOC / goc).rglob('*.py'):
            for ten, ham in re.findall(r"@loi_rust\.choose\('(\w+)'\)\ndef (\w+)\(", p.read_text(encoding='utf-8')):
                thay[ten] = (p.stem, ham)
    assert len(thay) > 30
    for ten, (tep, ham) in thay.items():
        mod, f = C.HAM[ten]
        assert (mod.split('.')[-1], f) == (tep, ham), ten
