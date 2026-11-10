"""ui/core/ra_soat.py (điều hướng theo ID, nhãn mức cảnh báo, thay đổi, khóa widget) và phần đọc JSON hồ sơ của ui/core/images.py."""

import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import images, ra_soat  # noqa: E402
from ocr import review  # noqa: E402


def _row(_id, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': _id.split('#')[0], '_trang_thai': review.STATUS_CHUA, '_ghi_chu_kiem': '',
              '_file_gcn': 'A-GCN.pdf', '_file_gt': 'A-GT.pdf', '_rel': 'Chủ trên GCN', '_phan_loai': 'Đủ C, D, I, J', '_issues': '',
              'C': 'AB 1', 'D': date(2003, 1, 1), 'H': 'A', 'I': '012345678901', 'J': date(1970, 1, 1), 'T': '1', 'U': '2', 'AA': 10.0})
    r.update(kw)
    return r


def test_chi_so_dong_va_dong_ke():
    view = [_row('A#1'), _row('A#2'), _row('B#1')]
    assert ra_soat.chi_so_dong(view, 'A#2') == 1
    assert ra_soat.chi_so_dong(view, 'KHONG', vi_tri_cu=1) == 1        # dòng vừa rời bộ lọc: giữ chỗ → dòng kế trượt vào
    assert ra_soat.chi_so_dong(view, 'KHONG', vi_tri_cu=9) == 2        # kẹp biên
    assert ra_soat.chi_so_dong([], 'A#1') == 0
    assert ra_soat.dong_ke_id(view, 0) == 'A#2' and ra_soat.dong_ke_id(view, 2) is None


def test_nhan_ho_so():
    rows = [_row('A#1'), _row('A#2', _file_gt='', _trang_thai=review.STATUS_DA)]
    assert ra_soat.nhan_ho_so('A', rows) == '🔴 A — 2 dòng · 1/2 đã kiểm'      # chấm = dòng nặng nhất (thiếu GT)
    assert ra_soat.nhan_ho_so('B', [_row('B#1')]).startswith('⚪ B — 1 dòng · 0/1')
    assert ra_soat.nhan_ho_so('A', rows, dang_xem=True) == '👉 🔴 A — 2 dòng · 1/2 đã kiểm'      # hồ sơ đang chọn


def test_tinh_thay_doi():
    row = _row('A#1', E='')
    vals = {'C': 'AB 1', 'E': None, 'H': 'A', 'AA': 10.0, 'D': date(2003, 1, 1)}
    assert ra_soat.tinh_thay_doi(row, vals, review.STATUS_CHUA, '') == {}           # None ≡ '' → không đổi
    vals['C'] = 'AB 2'
    ch = ra_soat.tinh_thay_doi(row, vals, review.STATUS_DA, 'xem ảnh')
    assert ch == {'C': 'AB 2', '_trang_thai': review.STATUS_DA, '_ghi_chu': 'xem ảnh'}


def test_nhan_dong_mau_canh_bao():
    assert ra_soat.nhan_dong(_row('A#1')).startswith('⚪ A#1 — A — Chưa kiểm')
    assert ra_soat.nhan_dong(_row('A#1', _file_gt='')).startswith('🔴')                     # thiếu GT
    assert ra_soat.nhan_dong(_row('A#1', _issues='Cột C đọc mờ | khác')).startswith('🟡')   # chuỗi ' | ' được tách
    assert ra_soat.nhan_dong(_row('A#1', _rel='Chỉ có GT, chưa thấy tên trên GCN')).startswith('🟢')
    assert ra_soat.nhan_dong(_row('A#1', H='')).startswith('🟡 A#1 — (chưa có tên)')


def test_widget_key_va_gia_tri():
    assert ra_soat.widget_key('C', 'A#1', 1700000000.7) == 'C_A#1_1700000000'
    assert ra_soat.gia_tri_widget('D', '') == '' and ra_soat.gia_tri_widget('D', date(2003, 1, 1)) == '01/01/2003'    # ô chữ
    assert ra_soat.gia_tri_widget('AA', '') == '' and ra_soat.gia_tri_widget('AA', 86.3) == '86.3'      # ô chữ dấu chấm (03/11/2026)
    assert ra_soat.gia_tri_widget('C', None) == '' and ra_soat.gia_tri_widget('C', 5) == '5'


def test_lua_chon_loai_dat():
    """Ô Z / AE chọn mã loại đất (phổ biến ODT, ONT, LUK, LUC, RSX trước, rồi mã khác A–Z) (02/11/2026); giá trị
    đang có ngoài danh sách vẫn hiện để Lưu ô khác không xóa nó."""
    ma = ra_soat.ma_loai_dat_mau()
    assert {'ODT', 'LUC', 'TMD'} <= set(ma)                                       # đọc từ land-classification-codes.json
    ds = ra_soat.lua_chon_loai_dat('', ma)
    assert ds[:6] == ['', 'ODT', 'ONT', 'LUK', 'LUC', 'RSX'] and len(ds) == len(set(ds)) and ds.index('BCS') > ds.index('DGT')
    assert ra_soat.lua_chon_loai_dat('ONT+CLN', ma)[:3] == ['', 'ONT+CLN', 'ODT'] and ra_soat.lua_chon_loai_dat('LUC', ma) == ds
    assert ra_soat.lua_chon_loai_dat('', ())[:6] == ds[:6]                         # file mã hỏng: còn mã phổ biến
    assert ra_soat.COT_LOAI_DAT == ('Z', 'AE', 'AJ') and set(ra_soat.COT_LOAI_DAT) <= {c for c, _ in review.DATA_COLUMNS}


def test_o_dien_tich_dau_cham():
    """Ô diện tích AA / AF là ô chữ (03/11/2026, người dùng yêu cầu phần thập phân bắt buộc dấu chấm — number_input hiện "3,8" theo ngôn
    ngữ trình duyệt): hiện số với dấu chấm, bỏ số 0 thừa; Lưu: chữ không đổi giữ nguyên giá trị cũ (kể cả chữ OCR lạ), gõ dấu phẩy / chữ /
    số âm → ValueError có câu báo, trống → None."""
    import pytest
    c = ra_soat.chuoi_dien_tich
    assert (c(3.8), c(95.0), c(3.7606), c(1436.3), c(123456.5), c(''), c(None), c('3,8')) == \
        ('3.8', '95', '3.7606', '1436.3', '123456.5', '', '', '3,8')
    t = ra_soat.dien_tich_tu_o
    assert t('12.5', 3.8) == 12.5 and t(' 7 ', None) == 7.0 and t('', 3.8) is None and t('0', '') == 0.0
    assert t('3.8', 3.8) == 3.8 and t('3,8', '3,8') == '3,8'                     # không sửa: giữ nguyên (kể cả chữ lạ)
    for sai, cau in (('12,5', 'dấu chấm'), ('1.234,5', 'dấu chấm'), ('abc', 'không phải số'), ('-2', 'số từ 0'), ('nan', 'số từ 0')):
        with pytest.raises(ValueError, match=cau):
            t(sai, 3.8)


def test_nhan_trang_thai_co_bieu_tuong():
    """Thanh chọn trạng thái (03/11/2026): mỗi trạng thái một biểu tượng Material trước chữ; giá trị lạ giữ nguyên chữ."""
    assert [ra_soat.nhan_trang_thai(s) for s in review.STATUSES] == [
        ':material/schedule: Chưa kiểm', ':material/check_circle: Đã kiểm', ':material/block: Loại bỏ']
    assert ra_soat.nhan_trang_thai('đã kiểm') == 'đã kiểm'


def test_lua_chon_loai_dat_ma_hay_chon_len_dau():
    """03/11/2026 (người dùng yêu cầu): mã hay dùng ở ô Z + AE của bảng lên đầu danh sách (sau ô trống), nhiều trước; bằng nhau theo thứ
    tự mã phổ biến; mã chưa dùng giữ thứ tự cũ; mã gõ tay viết thường đếm chung với chữ hoa; giá trị ghép đã dùng cũng được đưa lên."""
    ma = ra_soat.ma_loai_dat_mau()
    rows = [_row('A#1', Z='ONT', AE='cln'), _row('A#2', Z='ONT', AE=''), _row('A#3', Z='LUC', AE='CLN'), _row('A#4', Z='ONT+CLN', AE='ONT')]
    dem = ra_soat.dem_loai_dat(rows)
    assert dem == {'ONT': 3, 'CLN': 2, 'LUC': 1, 'ONT+CLN': 1}
    ds = ra_soat.lua_chon_loai_dat('', ma, dem)
    assert ds[:7] == ['', 'ONT', 'CLN', 'LUC', 'ONT+CLN', 'ODT', 'LUK'] and len(ds) == len(set(ds)), ds[:8]
    assert ra_soat.lua_chon_loai_dat('ONT+CLN', ma, dem) == ds                                   # đã có trong danh sách: không chèn lại
    assert ra_soat.lua_chon_loai_dat('', ma, {}) == ra_soat.lua_chon_loai_dat('', ma)             # bảng chưa có loại đất: như cũ

def test_hang_form_phan_dat_ba_o_mot_hang():
    """Bố cục form (03/11/2026): mỗi ô dữ liệu đúng một lần; ô ngắn ba ô một hàng, ô dài 2/3 hàng cạnh một ô ngắn, số tờ / số thửa
    hai ô một hàng T U · V W (04/11/2026; trước bốn ô một hàng) — 11 hàng (trước hai ô một hàng — 13 hàng); phần đất cuối form — X cạnh
    AY, rồi Loại đất – Diện tích – Nguồn gốc mỗi loại một hàng ba ô."""
    hang = ra_soat.hang_form()
    cot = [c for h, _ in hang for c in h]
    form = [c for c, _ in review.DATA_COLUMNS if not c.startswith('_')]
    assert sorted(cot) == sorted(form) and len(cot) == len(set(cot))
    assert all(len(h) == len(tl) for h, tl in hang)
    assert hang[-4:] == [(('X', 'AY'), (2, 1)), (('Z', 'AA', 'AB'), (100, 116, 'stretch')), (('AE', 'AF', 'AG'), (100, 116, 'stretch')),
                         (('AJ', 'AK', 'AL'), (100, 116, 'stretch'))]          # loại đất 3 (cachnhap 05/11/2026)
    assert len(hang) == 12 and hang[0] == (('C', 'D', 'E'), (1, 1, 1)) and (('H', 'K'), (2, 1)) in hang
    assert (('I', 'J', 'AZ'), (1, 1, 1)) in hang and (('L', 'M', 'N'), (2, 1, 1)) in hang
    assert hang[6:8] == [(('T', 'U'), (1, 1)), (('V', 'W'), (1, 1))] and cot.index('I') + 1 == cot.index('J')     # C D I J cạnh nhau theo cặp


def test_thanh_trang_thai():
    """Thanh trạng thái đầu trang (03/11/2026): tiến độ trên mọi dòng của bảng (Đã kiểm + Loại bỏ), số từng trạng thái (trạng thái lạ
    tính Chưa kiểm); bảng xong hết tô xanh chữ Đã xong. Từ 04/11/2026 không còn số dòng đang lọc và dòng đang xem (người dùng yêu cầu)."""
    rows = [_row('A#1', _trang_thai=review.STATUS_DA), _row('A#2', _trang_thai=review.STATUS_LOAI), _row('B#1'),
            _row('B#2', _trang_thai='Đã kiêm'), _row('C#1', _rel='<b>x</b>', _phan_loai='Thiếu I')]
    h = ra_soat.thanh_trang_thai(rows)
    assert 'Đã xong 2/5</b><span class="rs-tt-pt">40 %' in h and 'style="width:20.0%"' in h
    assert '✔ 1</em> đã kiểm' in h and '✖ 1</em> loại bỏ' in h and '○ 3</em> chưa kiểm' in h
    assert 'lọc:' not in h and 'rs-tt-dong' not in h and 'C#1' not in h
    xong = [_row('A#1', _trang_thai=review.STATUS_DA)]
    h2 = ra_soat.thanh_trang_thai(xong)
    assert 'rs-tt-xong' in h2 and '100 %' in h2
    assert 'Đã xong 0/0' in ra_soat.thanh_trang_thai([])


def test_gioi_tinh_radio():
    """Ô K · Giới tính (03/11/2026): radio Nam / Nữ — nhận giá trị viết khác kiểu; trống hay giá trị lạ → chưa chọn (trang giữ nguyên)."""
    assert ra_soat.GIOI_TINH == ('Nam', 'Nữ') and ra_soat.COT_GIOI_TINH == 'K'
    for v, vt in (('Nam', 0), (' nam ', 0), ('NAM', 0), ('Nữ', 1), ('NỮ', 1), ('Nu', 1), ('nữ', 1), ('', None), (None, None),
                  ('Khác', None), ('Nam/Nữ', None)):
        assert ra_soat.vi_tri_gioi_tinh(v) == vt, v
    import unicodedata
    assert ra_soat.vi_tri_gioi_tinh(unicodedata.normalize('NFD', 'Nữ')) == 1          # gõ dấu tổ hợp trong Excel


def test_chuan_loai_dat():
    """Giá trị ô chọn Loại đất → chuỗi ghi bảng (03/11/2026): chưa chọn → ''; gõ tay mã thường → chữ hoa; chữ khác giữ nguyên."""
    assert ra_soat.chuan_loai_dat(None) == '' and ra_soat.chuan_loai_dat('odt') == 'ODT' and ra_soat.chuan_loai_dat(' LUC ') == 'LUC'
    assert ra_soat.chuan_loai_dat('Đất ở') == 'Đất ở'
    assert ra_soat.tinh_thay_doi(_row('A#1', Z=''), {'Z': ra_soat.chuan_loai_dat('')}, review.STATUS_CHUA, '') == {}


def test_doc_ngay_o_chu_dan_duoc_moi_nam():
    """Ô D / J là ô chữ (02/11/2026): dán / gõ nhiều dạng, mọi năm 1800–2100; sai thì ValueError có câu báo, không đoán."""
    import pytest
    for s in ('02/11/1935', '2/11/1935', '02-11-1935', '02.11.1935', '02 11 1935', '02111935', '1935-11-02', ' 02/11/1935 ',
              '1935/11/02', '1935-11-02 00:00:00', '1935-11-02T00:00', 'ngày 2 tháng 11 năm 1935', 'Ngày 02 tháng 11 năm 1935'):
        assert ra_soat.doc_ngay(s) == date(1935, 11, 2), s
    assert ra_soat.doc_ngay('') is None and ra_soat.doc_ngay(None) is None
    assert ra_soat.doc_ngay('01/01/1900') == date(1900, 1, 1)                 # date_input cũ không chọn được năm xa
    for s in ('1935', '31/02/1980', '02/11/35', 'abc', '01/01/1700'):
        with pytest.raises(ValueError):
            ra_soat.doc_ngay(s)


def test_doc_ngay_j_nhan_nam_sinh():
    """Ô J nhận cả năm sinh yyyy (GCN chỉ ghi năm, 03/11/2026); ô D vẫn phải đủ ngày."""
    import pytest
    assert ra_soat.doc_ngay('1974', nam=True) == '1974' and ra_soat.doc_ngay('02/11/1974', nam=True) == date(1974, 11, 2)
    with pytest.raises(ValueError, match='năm sinh'):
        ra_soat.doc_ngay('19', nam=True)
    assert ra_soat.gia_tri_widget('J', '1974') == '1974' and ra_soat.gia_tri_widget('J', date(1974, 11, 2)) == '02/11/1974'
    assert ra_soat.gia_tri_widget('J', 'abc') == 'abc' and ra_soat.gia_tri_widget('D', 'abc') == ''      # J giữ chữ gõ tự do (10/11/2026)


def test_ngay_sinh_go_tu_do_khong_bao_gio_bao_loi():
    """Ô J gõ / dán tự do (10/11/2026, người dùng yêu cầu): ngày viết kiểu nào cũng thành date, năm trơn giữ năm, chữ khác giữ nguyên như
    gõ (NFC) — không ValueError; chữ như lúc hiện thì trả đúng giá trị cũ (không thành "sửa")."""
    import unicodedata
    f = ra_soat.ngay_sinh_tu_o
    for s in ('15/3/1965', '15-03-1965', '15.3.1965', '15 03 1965', '15031965', '1965-03-15', 'ngày 15 tháng 3 năm 1965', ' 15/03/1965 '):
        assert f(s, None) == date(1965, 3, 15), s
    assert f('1965', None) == '1965' and f('', date(1965, 3, 15)) is None and f(None, '1965') is None
    for s in ('khoảng 1960', '03/1965', '31/02/1980', '15/3/65'):
        assert f(s, None) == s, s
    assert f(unicodedata.normalize('NFD', 'khoảng 1960'), None) == 'khoảng 1960'
    cu = date(1974, 11, 2)
    assert f('02/11/1974', cu) is cu and f('1965', '1965') == '1965' and f('abc', 'abc') == 'abc'
    # → không có thay đổi khi người kiểm không động vào ô
    assert ra_soat.tinh_thay_doi(_row('A#1', J='abc'), {'J': f(ra_soat.gia_tri_widget('J', 'abc'), 'abc')}, review.STATUS_CHUA, '') == {}


NODE = shutil.which('node')
# Khung chạy DAN_NGAY_JS dưới node với DOM giả. eval ở đây chỉ chạy hằng số tĩnh của chính kho mã (ra_soat.DAN_NGAY_JS — đúng đoạn
# script trang chèn vào trình duyệt), không có dữ liệu ngoài.
KHUNG_NODE = r"""
const {src, vao} = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
let nghe = null;
global.window = {};
global.document = {addEventListener(t, f) { if (t === 'paste') nghe = f; }};
class HTMLInputElement { get value() { return this._v; } set value(v) { this._v = v; } }
global.HTMLInputElement = HTMLInputElement;
eval(src);
const dan = (nhan, cu, a, b, chu) => {
  const t = new HTMLInputElement(); t._v = cu; t.tagName = 'INPUT'; t.selectionStart = a; t.selectionEnd = b; let su_kien = 0, chan = false;
  t.closest = s => s.includes('st-key-rs_khung_form') ? {} : {querySelector() { return {textContent: nhan}; }};
  t.dispatchEvent = e => { su_kien += e.type === 'input' && e.bubbles ? 1 : 0; };
  nghe({target: t, clipboardData: {getData() { return chu; }}, preventDefault() { chan = true; }});
  return [t._v, chan, su_kien];
};
console.log(JSON.stringify({chuan: vao.chuan.map(s => window.__gtddChuanNgay(s)), dan: vao.dan.map(x => dan(...x))}));
"""


def test_dan_ngay_js_khop_doc_ngay_va_chi_doi_o_j(tmp_path):
    """DAN_NGAY_JS (dán vào ô J → tự định dạng ngay trên trình duyệt): hàm chuan nhận đúng các cách viết của doc_ngay (ngày không có thật,
    năm trơn, chữ khác → để nguyên, trình duyệt dán như thường); chỉ ô có nhãn "J · …" trong khung form; chữ dán ghép vào vùng chọn rồi
    mới xét cả ô; đổi giá trị bằng setter gốc + sự kiện input (React của Streamlit mới nhận). Không có node thì bỏ qua."""
    import subprocess

    import pytest
    js = ra_soat.DAN_NGAY_JS
    assert js.startswith('<script>') and js.endswith('</script>') and 'window.__gtddDanNgay' in js and "'paste'" in js
    assert 'st-key-rs_khung_form' in js and '/^J ·/' in js and "new Event('input',{bubbles:true})" in js
    assert not re.search(r'<[/\w!]', js[len('<script>'):-len('</script>')])            # luật DOMPurify: dấu nhỏ hơn liền chữ là mất cả thẻ
    if not NODE:
        pytest.skip('không có node')
    mau = ['15/3/1965', '15-03-1965', '15.3.1965', '15 03 1965', '15031965', '1965-03-15', '1965/3/15', '1965-03-15 00:00:00',
           'ngày 15 tháng 3 năm 1965', 'Ngày 15 Tháng 03 Năm 1965', '  15/03/1965\t', '31/02/1980', '29/02/2023', '29/02/2024', '1965',
           '15/3/65', 'abc', '', '01/01/1799', '31/12/2100', '01/01/2101', '00/01/1990', '15/13/1990']
    dan = [['J · Ngày sinh 🟨', '', 0, 0, '1965-03-15'],          # ô trống: dán ngày ISO → đổi
           ['J · Ngày sinh', '99/99/9999', 0, 10, '15.3.1965'],   # dán đè cả ô đang chọn
           ['J · Ngày sinh', '15/03/', 6, 6, '1965'],             # dán nốt phần năm vào cuối
           ['J · Ngày sinh', '', 0, 0, 'khoảng 1960'],            # không phải ngày: để trình duyệt dán như thường
           ['J · Ngày sinh', '', 0, 0, '1965'],                   # năm trơn: để nguyên
           ['D · Ngày cấp GCN', '', 0, 0, '1965-03-15'],          # ô khác: không đụng
           ['AJ · Loại đất 3', '', 0, 0, '1965-03-15']]
    (tmp_path / 'khung.js').write_text(KHUNG_NODE, encoding='utf-8')         # qua file: tham số dòng lệnh Windows làm hỏng dấu " và chữ có dấu
    (tmp_path / 'vao.json').write_text(json.dumps({'src': js[len('<script>'):-len('</script>')], 'vao': {'chuan': mau, 'dan': dan}}),
                                       encoding='utf-8')
    chay = subprocess.run([NODE, str(tmp_path / 'khung.js'), str(tmp_path / 'vao.json')], capture_output=True, text=True, encoding='utf-8')
    assert chay.returncode == 0, chay.stderr
    kq = json.loads(chay.stdout)

    def py(s):
        try:
            d = ra_soat.doc_ngay(s)
        except ValueError:
            return None
        return d.strftime('%d/%m/%Y') if d else None
    assert kq['chuan'] == [py(s) for s in mau], list(zip(mau, kq['chuan'], [py(s) for s in mau]))
    assert kq['chuan'][:4] == ['15/03/1965'] * 4 and kq['chuan'][mau.index('29/02/2024')] == '29/02/2024'
    assert kq['dan'] == [['15/03/1965', True, 1], ['15/03/1965', True, 1], ['15/03/1965', True, 1], ['', False, 0], ['', False, 0],
                         ['', False, 0], ['', False, 0]]


def test_o_lich_ngay_giu_nam_va_chu_cu():
    """Ô D / J là ô lịch (03/11/2026): ngay_cho_lich tách giá trị trong bảng thành (ngày, năm sinh trơn, chữ cũ không đọc được);
    ngay_tu_lich khi Lưu — chọn ngày thì ghi ngày; lịch trống mà giá trị cũ là năm trơn / chữ không đọc được (lịch không hiện được) thì
    giữ nguyên, giá trị cũ là ngày thì xóa ô. Ô "Chỉ năm" cạnh J bỏ cùng ngày theo yêu cầu người dùng."""
    from datetime import datetime
    d = date(1974, 11, 2)
    assert ra_soat.ngay_cho_lich(d) == (d, '', '') and ra_soat.ngay_cho_lich(datetime(1974, 11, 2, 0, 0)) == (d, '', '')
    assert ra_soat.ngay_cho_lich('1965') == (None, '1965', '') and ra_soat.ngay_cho_lich(1965) == (None, '1965', '')
    assert ra_soat.ngay_cho_lich('2/11/1974') == (d, '', '') and ra_soat.ngay_cho_lich('') == (None, '', '')
    assert ra_soat.ngay_cho_lich('29/10/20l9') == (None, '', '29/10/20l9')                    # chữ OCR sai
    assert ra_soat.ngay_cho_lich(date(1700, 1, 1)) == (None, '', '1700-01-01')                # ngoài NGAY_MIN..NGAY_MAX
    ngay, nam, sai = ra_soat.ngay_cho_lich(d), ra_soat.ngay_cho_lich('1965'), ra_soat.ngay_cho_lich('29/10/20l9')
    assert ra_soat.ngay_tu_lich(d, ngay) == d and ra_soat.ngay_tu_lich(date(1975, 1, 1), ngay) == date(1975, 1, 1)
    assert ra_soat.ngay_tu_lich(None, ngay) is None                                            # xóa ngày
    assert ra_soat.ngay_tu_lich(None, nam) == '1965' and ra_soat.ngay_tu_lich(d, nam) == d     # năm trơn giữ, chọn ngày thì thay
    assert ra_soat.ngay_tu_lich(None, sai) == '29/10/20l9' and ra_soat.ngay_tu_lich(d, sai) == d
    assert ra_soat.ngay_tu_lich(None, ra_soat.ngay_cho_lich('')) is None


def test_dong_chep_va_id_tay_ke():
    """Nút ➕ (02/11/2026): dòng mới chép mọi ô dữ liệu, cùng mã hồ sơ và ảnh (File GCN / GT), Chưa kiểm; ID = số tay lớn nhất + 1."""
    r = _row('A#1', W='12')
    moi = ra_soat.dong_chep(r)
    assert {c: moi[c] for c, _ in review.DATA_COLUMNS} == {c: r[c] for c, _ in review.DATA_COLUMNS}
    assert (moi['_ma_ho_so'], moi['_trang_thai'], moi['_ghi_chu']) == ('A', review.STATUS_CHUA, 'Chép từ dòng A#1')
    assert (moi['_file_gcn'], moi['_file_gt']) == ('A-GCN.pdf', 'A-GT.pdf')
    tay = _row('A#tay1', _file_gcn='', _file_gt='')                      # chép từ dòng tay cũ (chưa ghi ảnh): lấy ảnh của hồ sơ
    assert ra_soat.dong_chep(tay, [_row('B#1', _file_gcn='B.pdf'), r, tay])['_file_gcn'] == 'A-GCN.pdf'
    assert ra_soat.id_tay_ke([_row('A#1')], 'A') == 'A#tay1'
    assert ra_soat.id_tay_ke([_row('A#1'), _row('A#tay2'), _row('AB#tay7')], 'A') == 'A#tay3'


def test_file_anh_dong_tay_lay_anh_ho_so():
    """Dòng tay không ghi File GCN / GT (thêm trước 02/11/2026) → ảnh của dòng đầu cùng hồ sơ có ghi; hồ sơ không dòng nào có → trống."""
    rows = [_row('B#1', _file_gcn='B-GCN.pdf', _file_gt=''), _row('A#1'), _row('A#tay1', _file_gcn='', _file_gt='')]
    assert ra_soat.file_anh(rows[2], rows) == ('A-GCN.pdf', 'A-GT.pdf')
    assert ra_soat.file_anh(rows[0], rows) == ('B-GCN.pdf', '')
    assert ra_soat.file_anh(_row('C#tay1', _file_gcn='', _file_gt=''), rows) == ('', '')


def test_update_review_dong_tay_ghi_anh_va_giu_o_cong_thuc(tmp_path):
    """Dòng thêm tay ghi File GCN / File GT; ô công thức người kiểm gõ bằng Excel / LibreOffice ('=B2' ở cột C — bảng ocr_an_duc
    02/11/2026) giữ giá trị sau khi trang ghi bảng (openpyxl ghi lại công thức không kèm giá trị tính sẵn → đọc lại thành trống)."""
    import openpyxl
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, [_row('A#1', C='')], [], {'A': (1, 1)})
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    hm = review._header_map(ws)
    ws.cell(2, hm[review.data_header('C', 'Số phát hành GCN')]).value = '=B2'
    wb.save(p)
    review.update_review(p, {}, new_rows=[{'_ma_ho_so': 'A', 'H': 'X', '_file_gcn': 'A-GCN.pdf', '_file_gt': 'A-GT.pdf'}])
    rows = review.read_review(p, full=True)
    assert [(r['_id'], r['C'], r['_file_gcn'], r['_file_gt']) for r in rows] == [('A#1', 'A', 'A-GCN.pdf', 'A-GT.pdf'),
                                                                               ('A#tay1', '', 'A-GCN.pdf', 'A-GT.pdf')]


def test_update_review_id_tay_sau_khi_xoa_khong_trung(tmp_path):
    """Xóa A#tay1 (nút 🗑) rồi thêm dòng: ID là tay3 (lớn nhất + 1), không trùng tay2 còn lại như cách đếm cũ."""
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, [_row('A#1')], [], {'A': (1, 1)})
    review.update_review(p, {}, new_rows=[{'_ma_ho_so': 'A', 'H': 'X'}, {'_ma_ho_so': 'A', 'H': 'Y'}])
    review.xoa_dong_review(p, 'A#tay1')
    review.update_review(p, {}, new_rows=[ra_soat.dong_chep(next(r for r in review.read_review(p) if r['_id'] == 'A#1'))])
    rows = review.read_review(p)
    assert [r['_id'] for r in rows] == ['A#1', 'A#tay2', 'A#tay3']
    assert rows[2]['_trang_thai'] == review.STATUS_CHUA and rows[2]['J'] == date(1970, 1, 1) and rows[2]['C'] == 'AB 1'


def test_ho_so_pages_va_jpeg_size(tmp_path):
    from PIL import Image
    (tmp_path / 'ho_so').mkdir()
    (tmp_path / 'ho_so' / 'A_1.json').write_text(json.dumps({'documents': [
        {'file': 'A 1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': 'x', 'text_focus': None}, {'page': 2, 'text': 'y'}]},
        {'file': 'A 1-GT.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'z', 'text_focus': 'ngày 1'}]}]}), encoding='utf-8')
    pg = images.ho_so_pages(images.ho_so_json(tmp_path, 'A 1'))
    assert pg[('A 1-GCN.pdf', 1)] == {'rotation': 90, 'text': 'x', 'text_focus': ''}
    assert pg[('A 1-GCN.pdf', 2)]['rotation'] == 0 and pg[('A 1-GT.pdf', 1)]['text_focus'] == 'ngày 1'
    assert images.page_rotation(tmp_path, 'A 1', 'A 1-GCN.pdf', 1) == 90 and images.page_text(tmp_path, 'A 1', 'A 1-GT.pdf', 1) == 'z'
    assert images.page_rotation(tmp_path, 'KHONG', 'x.pdf', 1) == 0 and images.ho_so_pages(tmp_path / 'khong.json') == {}
    p = tmp_path / 'a.png'
    Image.new('RGB', (60, 40), 'white').save(p)
    data = images.thumb_bytes(p, max_side=30, rotate=90)
    assert images.jpeg_size(data) == (20, 30)        # xoay 90° rồi thu về cạnh dài 30


def test_xep_dong_theo_ma_va_so_thu_tu():
    """Bảng trên kho của phiên nhiều máy: dòng nằm theo thứ tự hồ sơ xong → trang xếp lại theo (Mã, n), dòng tay sau dòng máy."""
    ids = ['HS2#1', 'HS10#1', 'HS1#2', 'HS2#tay1', 'HS1#10', 'HS1#1', 'HS2#2']
    assert [r['_id'] for r in ra_soat.xep_dong([_row(i) for i in ids])] == [
        'HS1#1', 'HS1#2', 'HS1#10', 'HS10#1', 'HS2#1', 'HS2#2', 'HS2#tay1']


def test_ly_do_khong_xoa_giu_dong_may_cuoi_va_dong_cho():
    """Nút 🗑 (02/11/2026): không xóa dòng máy đọc cuối cùng của hồ sơ (Bước 4 OCR lại sẽ thêm lại cả hồ sơ), dòng chờ <Mã>#0, dòng
    không ID; dòng máy đọc còn dòng khác của hồ sơ và dòng thêm tay xóa được."""
    rows = [_row('HS1#1'), _row('HS1#2'), _row('HS1#tay1'), _row('HS2#1'), _row('HS2#tay1'), _row('HS3#0')]
    assert ra_soat.ly_do_khong_xoa(rows, rows[0]) is None and ra_soat.ly_do_khong_xoa(rows, rows[2]) is None
    assert 'dòng máy đọc cuối cùng' in ra_soat.ly_do_khong_xoa(rows, rows[3])     # HS2#tay1 không tính là dòng máy đọc
    assert ra_soat.ly_do_khong_xoa(rows, rows[4]) is None
    assert 'dòng chờ' in ra_soat.ly_do_khong_xoa(rows, rows[5])
    assert 'không có ID' in ra_soat.ly_do_khong_xoa(rows, _row('', _ma_ho_so='HS9'))
    assert 'dòng máy đọc cuối cùng' in ra_soat.ly_do_khong_xoa(rows[1:], rows[1])


def test_lua_chon_o_chon_x_r_m_n(dia_ban_tam, monkeypatch):
    """07/11/2026, người dùng yêu cầu: X chọn địa chỉ theo thôn của địa bàn (2 cấp theo config.DIA_CHI_2_CAP) hoặc địa chỉ đã có trong
    bảng (nhiều trước); R / M / N danh mục cố định; giá trị đang có ngoài danh mục (máy đọc "Tặng cho") đứng sau ô trống, không mất."""
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức', 'Chợ Sa'])
    monkeypatch.setattr(cfg, 'DIA_CHI_2_CAP', {'t/p': {'xa_moi': 'Xã Mới', 'tinh_moi': 'Tỉnh T'}})
    assert ra_soat.dia_chi_thon() == ['Thôn An Đức, Xã Mới, Tỉnh T', 'Thôn Chợ Sa, Xã Mới, Tỉnh T']
    rows = [{'X': 'Thôn A, Xã Mới, Tỉnh T'}, {'X': 'Thôn Chợ Sa, Xã Mới, Tỉnh T'}, {'X': 'Thôn Chợ Sa, Xã Mới, Tỉnh T'}, {'X': ''}, {}]
    goi_y = ra_soat.lua_chon_dia_chi(rows)
    assert goi_y == ['Thôn Chợ Sa, Xã Mới, Tỉnh T', 'Thôn A, Xã Mới, Tỉnh T', 'Thôn An Đức, Xã Mới, Tỉnh T']
    assert ra_soat.lua_chon('X', '', goi_y) == ['', *goi_y]
    assert ra_soat.lua_chon('X', 'Khác', goi_y) == ['', 'Khác', *goi_y]
    assert ra_soat.lua_chon('X', goi_y[1], goi_y) == ['', *goi_y]
    monkeypatch.setattr(cfg, 'DIA_CHI_2_CAP', {})                                   # địa bàn không có cấu hình 2 cấp: tên địa bàn
    assert ra_soat.dia_chi_thon() == ['Thôn An Đức, p, t', 'Thôn Chợ Sa, p, t']
    assert ra_soat.lua_chon('R', '') == ['', 'Cho/ Tặng', 'Chuyển Nhượng', 'Thừa Kế']
    assert ra_soat.lua_chon('R', 'Tặng cho') == ['', 'Tặng cho', 'Cho/ Tặng', 'Chuyển Nhượng', 'Thừa Kế']
    assert ra_soat.lua_chon('M', 'Vợ chồng') == ['', 'Hộ gia đình', 'Vợ chồng', 'Đồng sử dụng', 'Cộng đồng dân cư', 'Tổ chức', 'Cá nhân']
    assert ra_soat.lua_chon('N', '') == ['', 'Cá nhân', 'Chủ hộ', 'Chồng', 'Vợ', 'Người đại diện', 'Thành viên']
    ng = ra_soat.lua_chon('AB', '')
    assert ng[1:3] == ['Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất']
    assert len(ng) == 5 and ng[3].startswith('Nhà nước công nhận') and ra_soat.lua_chon('AG', '') == ng == ra_soat.lua_chon('AL', '')
    assert set(ra_soat.COT_CHON) == {'X', 'R', 'M', 'N', 'AB', 'AG', 'AL'} and not set(ra_soat.COT_CHON) & set(ra_soat.COT_LOAI_DAT)


def test_vi_tri_o_theo_van_ban_ocr():
    """08/11/2026: bấm ô form → ảnh tới vị trí. OCR LLM không có tọa độ: vị trí dọc ước lượng theo thứ tự dòng văn bản trang (tâm dòng
    thứ i trong n dòng), trang ưu tiên theo _fields_src rồi GCN trước GT (K: GT trước). Giá trị khớp theo loại cột: số giấy tờ bỏ
    khoảng cách, tờ/thửa là từ riêng + từ khóa, ngày đủ ngày-tháng-năm hay chỉ năm, diện tích dấu , / ., mã loại đất theo tên."""
    gcn1 = ('1. Người sử dụng đất:\nÔng Trần Văn Giả, CCCD: 0123 4567 8901\n2. Thông tin thửa đất:\n'
            'a. Thửa đất số: 12; tờ bản đồ số: 5, b. Diện tích: 3573,2m²,\nc. Loại đất: Đất ở tại nông thôn 400,0m²\n'
            'e. Địa chỉ: thôn A, xã B\nLục Nam, ngày 13 tháng 03 năm 2025\nAA 000001')
    gcn2 = 'Số vào sổ cấp Giấy chứng nhận: CN 1959\n12\nONT 12 / 3573.2'
    gt = 'Số / No.: 012345678901\nHọ và tên / Full name:\nTRẦN VĂN GIẢ\nNgày sinh / Date of birth: 12/05/1970\nGiới tính / Sex: Nam Quốc tịch: Việt Nam'
    trang = [('g.pdf#1', 'gcn', gcn1), ('g.pdf#2', 'gcn', gcn2), ('t.pdf#1', 'gt', gt)]
    row = {'C': 'AA 000001', 'D': date(2025, 3, 13), 'E': 'CN 1959', 'H': 'Trần Văn Giả', 'I': '012345678901', 'J': '1970', 'K': 'Nam',
           'T': '5', 'U': '12', 'X': 'thôn A, xã B', 'Z': 'ONT', 'AA': 400.0, 'AF': 3573.2, 'AB': '', 'AE': None, 'O': 'Lê Thị Không Có'}
    vt = ra_soat.vi_tri_o(row, trang, {'H': 'g.pdf#1', 'O': 'g.pdf#2', 'AB': 'g.pdf#1'})
    assert vt['H'] == {'k': 'g.pdf#1', 'y': 0.188, 'dong': 'Ông Trần Văn Giả, CCCD: 0123 4567 8901'}       # dòng 2/8 → (1+.5)/8
    assert vt['I']['k'] == 'g.pdf#1' and vt['I']['y'] == 0.188              # GCN trước GT, chữ số bỏ khoảng cách
    assert vt['T']['dong'].startswith('a. Thửa đất số') and vt['U']['dong'] == vt['T']['dong']    # '12' có ở trang 2 nhưng không có từ khóa
    assert vt['D']['dong'] == 'Lục Nam, ngày 13 tháng 03 năm 2025' and vt['E']['k'] == 'g.pdf#2' and vt['E']['y'] == 0.167
    assert vt['J'] == {'k': 't.pdf#1', 'y': 0.7, 'dong': 'Ngày sinh / Date of birth: 12/05/1970'}          # chỉ năm
    assert vt['K']['k'] == 't.pdf#1' and 'Giới tính' in vt['K']['dong']     # 'nam' cũng có trong 'Việt Nam' / 'Lục Nam': từ khóa quyết
    assert vt['Z']['dong'].startswith('c. Loại đất') and vt['AA']['dong'] == vt['Z']['dong'] and vt['AF']['dong'].startswith('a. Thửa')
    assert vt['X']['dong'].startswith('e. Địa chỉ') and vt['C']['y'] == 0.938
    assert vt['O'] == {'k': 'g.pdf#2'} and vt['AB'] == {'k': 'g.pdf#1'}       # không tìm được dòng → chỉ sang trang đã đọc
    assert 'AE' not in vt and 'AK' not in vt
    # không có _fields_src (dòng tay / chép), không có văn bản: ô khớp vẫn tìm, ô không khớp bỏ
    assert ra_soat.vi_tri_o({'H': 'Trần Văn Giả', 'O': 'x'}, trang) == {'H': vt['H']}
    assert ra_soat.vi_tri_o(row, []) == {} and ra_soat.vi_tri_o(row, [('g.pdf#1', 'gcn', '')]) == {}
    g = ra_soat._gon
    assert ra_soat.khop_gia_tri('AA', 3573, g('3573,2m²')) is False and ra_soat.khop_gia_tri('AA', '400', g('400,0m²'))
    assert ra_soat.khop_gia_tri('D', '2025-03-13', g('13/3/2025')) and not ra_soat.khop_gia_tri('D', 'xx', g('2025'))
    assert ra_soat.khop_gia_tri('L', 'Thôn Bưởi, Đan Hội, Lục Nam', g('Nơi thường trú: Thôn Bưởi Đan Hội Lục Nam Bắc Giang'))
    # Trang GCN (quốc hiệu + mục "1."): phần đầu chiếm ~0,3 trang, chữ dày sau đó (0,025/dòng), phần dưới thưa → max với tỉ lệ dòng
    ds = [(d, g(d)) for d in ('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'Độc lập', 'GIẤY CHỨNG NHẬN', 'QUYỀN SỬ DỤNG ĐẤT',
                               '1. Người sử dụng đất:', 'Ông A', '2. Thửa đất:', 'a. Thửa đất số: 1', 'b', 'c', 'd', 'e', 'f', 'g',
                               'h', 'i', 'k', 'Lục Nam, ngày 1 tháng 2 năm 2025', 'AA 1', 'x')]
    assert ra_soat._y_uoc_luong(ds, 5) == 0.325 and ra_soat._y_uoc_luong(ds, 7) == 0.375 and ra_soat._y_uoc_luong(ds, 2) == 0.125
    assert ra_soat._y_uoc_luong(ds, 17) == 0.875 and ra_soat._y_uoc_luong(ds, 19) == 0.97       # tỉ lệ dòng lớn hơn; chặn 0,97
    the = [(d, g(d)) for d in ('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'CĂN CƯỚC', 'Số: 1', 'Họ tên', 'Ngày sinh')]
    assert ra_soat._y_uoc_luong(the, 4) == 0.9 and ra_soat._y_uoc_luong([('a', 'a'), ('b', 'b')], 0) == 0.25     # thẻ: tỉ lệ dòng
