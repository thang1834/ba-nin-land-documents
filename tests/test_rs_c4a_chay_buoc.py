"""Rà soát C4a — trang Chạy bước (ui/trang/chay_buoc.py), thanh bên / app.py và lệnh hiển thị (ui/core/commands.py): dải biểu tượng thanh
bên thu gọn bị DOMPurify gỡ vì chú thích CSS có '<header…>' (T6-101); vừa chạy xong với '＋ Phiên mới…' thì cảnh báo 'sẽ bị ghi đè' về
chính phiên vừa tạo (T6-202); việc xong vẽ lại cả trang hai lần (T5-106); thiếu help ở hai ô Excel (T6-106); cảnh báo Bước 1 nhắc
'--cu' / '--da-xu-ly' (T6-107); đầu trang / tiêu đề tab hiện mã địa bàn không dấu (T6-111); ô bắt buộc rỗng hiện chữ Anh 'No options to
select' (T6-203); nút dừng và nút tải lệch nhãn (T6-102, T6-104); câu không nói bước tiếp (T2-310); lệnh 'chép chạy tay trong PowerShell'
không bọc nháy ký tự PowerShell hiểu khác (T4-206). Chép / viết lại từ bộ test tái lập của đợt rà soát (test_rs_t6_giao_dien_mat.py,
test_rs_t6_tham_dinh_anh.py, test_rs_t5_hai_tab_cache.py, test_rs_t4b_tien_trinh_ngoai.py), giữ ID trong tên hàm. Chỉ dữ liệu giả."""

import ast
import re
import sys
from datetime import datetime

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / 'ui'))
from core import commands  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
VIEWS = ROOT / 'ui' / 'views'
MOI = '＋ Phiên mới…'
NHAN_B1 = 'Bước 1 — Gộp, lọc, phân loại'


def _run(page):
    at = AppTest.from_file(str(VIEWS / page), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _khoi(node, loai):
    """Mọi khối (popover, expander…) loại `loai` dưới node."""
    out = []
    for c in getattr(node, 'children', {}).values():
        p = getattr(c, 'proto', None)
        if p is not None and type(p).__name__ == 'Block' and p.WhichOneof('type') == loai:
            out.append(c)
        out += _khoi(c, loai)
    return out


def _excel(cfg, *ten):
    cfg.INPUT_EXCEL.mkdir(parents=True, exist_ok=True)
    for t in ten:
        (cfg.INPUT_EXCEL / t).write_bytes(b'')


# ---------------------------------------------------------------- T6-101: CSS trong st.html không có chuỗi giống thẻ HTML
QUY_TAC_DOMPURIFY = re.compile(r'<[/\w!]')          # DOMPurify 3.4.16 (SAFE_FOR_XML): phần tử có text khớp mẫu này bị gỡ cả thẻ


def _than_st_html(file):
    cay = ast.parse(file.read_text(encoding='utf-8'))
    return [n.args[0].value for n in ast.walk(cay)
            if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'html' and n.args
            and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)]


@pytest.mark.ma_nguon
def test_t6_101_css_st_html_khong_co_chuoi_giong_the():
    """T6-101: st.html chỉ có <style> đi qua DOMPurify của frontend Streamlit (không bật JS); nội dung <style> — kể cả chú thích — có
    '<' theo sau chữ, '/' hay '!' thì cả thẻ style bị gỡ, CSS không vào trang (dải biểu tượng 60 px của thanh bên thu gọn không bao giờ
    hiện). ĐÚNG: không file giao diện nào truyền CSS như vậy vào st.html."""
    loi = []
    for f in sorted((ROOT / 'ui').rglob('*.py')):
        for than in _than_st_html(f):
            for css in re.findall(r'<style[^>]*>(.*?)</style>', than, flags=re.S | re.I):
                m = QUY_TAC_DOMPURIFY.search(css)
                if m:
                    loi.append(f'{f.relative_to(ROOT)}: …{css[max(0, m.start() - 30): m.start() + 40]}…')
    assert _than_st_html(ROOT / 'ui' / 'app.py'), 'không thấy st.html trong ui/app.py'
    assert not loi, f'CSS trong st.html chứa chuỗi giống thẻ → DOMPurify gỡ cả <style>: {loi}'


# ---------------------------------------------------------------- T6-202: vừa chạy xong với '＋ Phiên mới…'
class _RunnerXong:
    """JobRunner giả: start() 'chạy' Bước 1 xong ngay (ghi PHAN_LOAI_DAT.xlsx của phiên như script thật), mã thoát 0."""

    def __init__(self, cfg):
        self.cfg, self.goi, self.chay, self.argv, self.label = cfg, [], False, [], None
        self.started_at = self.ended_at = None

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': list(self.argv), 'elapsed': '0 phút 5 giây',
                'returncode': None if self.chay or not self.label else 0, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return len(self.goi)

    def tail(self, n=400):
        return '✅ xong\n--- kết thúc, mã thoát 0 ---' if self.label else ''

    def start(self, label, script, args, extra_env=None):
        self.goi.append((label, script, list(args)))
        self.label, self.argv = label, [script, *args]
        ma = args[args.index('--dot') + 1]
        td = self.cfg.thu_muc_dot(ma)
        td['PHAN_LOAI'].mkdir(parents=True, exist_ok=True)
        (td['PHAN_LOAI'] / self.cfg.PHAN_LOAI_FILE).write_bytes(b'')
        self.started_at = self.ended_at = datetime.now()

    def stop(self):
        self.chay = False


def test_t6_202_chay_xong_voi_phien_moi_o_ma_phien_chuyen_sang_ma_vua_chay(dia_ban_tam, monkeypatch):
    """T6-202: Bước 1 với '＋ Phiên mới…' + mã 'phien_x', bấm ▶ Chạy, việc xong: ô 'Mã phiên đang làm' vẫn ở '＋ Phiên mới…' nên ngay
    trên khung xanh 'xong' hiện cảnh báo 'Mã phiên "phien_x" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' về chính phiên vừa
    tạo. ĐÚNG: ô chuyển sang 'phien_x' (gán session_state trước khi vẽ ô — docs/bao-tri.md mục 4), và trong lúc trang còn hiện khung
    'xong' của chính Bước 1 phiên đó thì không cảnh báo ghi đè; chọn lại '＋ Phiên mới…' sau đó thì ô ở yên đó."""
    from trang import chay_buoc
    cfg = dia_ban_tam
    _excel(cfg, 'TDP Gia A_1.xlsx')
    r = _RunnerXong(cfg)
    monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
    at = _run('1_luong_excel.py')
    at.segmented_control(key='excel_stage_sel').set_value(1).run()
    at.text_input(key='excel_ma_dot_moi').set_value('phien_x').run()
    assert not at.exception, at.exception
    assert at.selectbox(key='excel_chon_dot').value == MOI and not any('sẽ bị ghi đè' in w.value for w in at.warning)
    at.button(key='excel_chay').click().run()
    assert not at.exception, at.exception
    assert r.goi and r.goi[0][1] == '1_process_land_data.py'
    assert any(s.value.startswith(f'{NHAN_B1} — xong') for s in at.success), [s.value for s in at.success]
    ghi_de = [w.value for w in at.warning if 'sẽ bị ghi đè' in w.value]
    assert not ghi_de, f'vừa chạy xong đã cảnh báo ghi đè chính phiên vừa tạo: {ghi_de}'
    assert at.selectbox(key='excel_chon_dot').value == 'phien_x'
    at.run()                                                     # lượt sau: ô vẫn ở phiên vừa chạy
    assert at.selectbox(key='excel_chon_dot').value == 'phien_x'
    at.selectbox(key='excel_chon_dot').set_value(MOI).run()      # người dùng chọn lại Phiên mới: không bị kéo về
    assert not at.exception, at.exception
    assert at.selectbox(key='excel_chon_dot').value == MOI


def test_t6_202_control_phien_da_co_buoc1_van_canh_bao_ghi_de(dia_ban_tam):
    """Rào chắn: chọn một phiên đã có kết quả Bước 1 (không phải việc vừa xong trên trang) ở Bước 1 thì vẫn cảnh báo 'sẽ bị ghi đè'."""
    cfg = dia_ban_tam
    _excel(cfg, 'TDP Gia A_1.xlsx')
    td = cfg.thu_muc_dot('phien_y')
    td['PHAN_LOAI'].mkdir(parents=True)
    (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    at = _run('1_luong_excel.py')
    at.selectbox(key='excel_chon_dot').set_value('phien_y').run()
    at.segmented_control(key='excel_stage_sel').set_value(1).run()
    assert not at.exception, at.exception
    assert 'Mã phiên "phien_y" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' in [w.value for w in at.warning]


# ---------------------------------------------------------------- T5-106: việc xong vẽ lại cả trang hai lần
class _RunnerBuoc1:
    """JobRunner giả: Bước 1 của luồng Excel đang chạy, rồi xong."""

    def __init__(self):
        self.chay, self.started_at, self.ended_at = True, datetime.now(), None
        self.label, self.argv = 'Bước 1', ['1_process_land_data.py', '--dot', 'p1']

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': list(self.argv), 'elapsed': '0 phút 5 giây',
                'returncode': None if self.chay else 0, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return 0 if self.chay else 1

    def tail(self, n=400):
        return '== Bước 1 ==\n✓ xong'

    def stop(self):
        self.chay = False


def test_t5_106_viec_xong_chi_ve_lai_ca_trang_mot_lan(dia_ban_tam, monkeypatch):
    """T5-106: lượt chạy lại cả trang sau khi việc xong (fragment _tien_do gọi st.rerun) gặp fragment _log còn cờ was_running →
    st.rerun() lần nữa: hai lượt vẽ lại cả trang liền nhau. ĐÚNG: một lượt (_tien_do hạ cờ trước khi chạy lại)."""
    from core import tien_trinh
    from trang import chay_buoc
    r = _RunnerBuoc1()
    monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
    dem = []
    goc = tien_trinh.trang_thai_dot
    monkeypatch.setattr(tien_trinh, 'trang_thai_dot', lambda *a, **kw: dem.append(1) or goc(*a, **kw))
    at = _run('1_luong_excel.py')
    assert at.session_state['excel_was_running'] is True
    r.chay = False                                              # việc vừa xong
    dem.clear()
    at.run()                                                    # = lượt chạy lại cả trang do _tien_do gọi st.rerun()
    assert not at.exception, at.exception
    assert len(dem) == 1, f'{len(dem)} lượt vẽ lại cả trang cho một lần việc xong'


# ---------------------------------------------------------------- T6-102: nút dừng '⏹ Dừng' có xác nhận
def test_t6_102_chay_buoc_nut_dung_nhan_chung_co_xac_nhan(dia_ban_tam, monkeypatch):
    """T6-102: nút dừng mỗi trang một kiểu ('⏹ Dừng việc đang chạy' / '■ Dừng' / 'Hủy'). ĐÚNG: nhãn chung '⏹ Dừng', bấm mở hộp, phải
    bấm 'Xác nhận dừng' mới dừng."""
    from trang import chay_buoc
    r = _RunnerBuoc1()
    monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
    at = _run('1_luong_excel.py')
    assert [p.proto.popover.label for p in _khoi(at.main, 'popover')] == ['⏹ Dừng']
    at.button(key='excel_xac_nhan_dung').click().run()
    assert not at.exception, at.exception
    assert not r.chay


# ---------------------------------------------------------------- T6-106 / T6-107 / T6-203: ô Excel Bước 0–1
def test_t6_106_o_file_cu_va_tong_hop_co_help(dia_ban_tam):
    """T6-106: 'File TDP mới' có help, 'File TDP cũ để gộp' và 'Tổng hợp thửa đã xử lý' (quyết định Bước 1 có gộp / lọc) không có.
    ĐÚNG: cả ba có help nói khi nào chọn, khi nào để trống."""
    _excel(dia_ban_tam, 'TDP Gia A_1.xlsx', 'TDP Gia A_2.xlsx')
    at = _run('1_luong_excel.py')
    for key, chu in (('excel_moi', 'file cũ'), ('excel_cu', 'để trống'), ('excel_dxl', 'để trống')):
        h = at.selectbox(key=key).help
        assert h and chu in h, (key, h)


def test_t6_107_canh_bao_buoc1_noi_ten_o_tren_trang(dia_ban_tam):
    """T6-107: cảnh báo Bước 1 'Không có --cu: …' / 'Không có --da-xu-ly: …' nhắc tham số dòng lệnh. ĐÚNG: nói tên ô trên trang."""
    _, _, w = commands.build_argv(1, {'moi': 'a.xlsx', 'run_id': 'dot1', 'tdp': 'A'})
    assert 'Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp' in w
    assert 'Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý' in w
    assert not any('--' in x for x in w), w


def test_t6_203_o_file_tdp_moi_rong_co_chu_viet(dia_ban_tam):
    """T6-203: địa bàn chưa có Excel → ô bắt buộc 'File TDP mới' không có lựa chọn; selectbox không đặt placeholder nên frontend hiện
    chữ Anh 'No options to select'. ĐÚNG: placeholder tiếng Việt."""
    at = _run('1_luong_excel.py')
    sb = at.selectbox(key='excel_moi')
    assert list(sb.options) == [] and sb.proto.placeholder == '(chưa có file)'


# ---------------------------------------------------------------- T6-111: tên địa bàn có dấu ở đầu trang và tiêu đề tab
def test_t6_111_dau_trang_chay_buoc_hien_ten_dia_ban_co_dau(dia_ban_tam):
    """T6-111: thanh bên hiện 'Tỉnh Giả › Phường Giả' nhưng đầu trang Chạy bước hiện mã thư mục 't/p'. ĐÚNG: cùng tên có dấu."""
    dia_ban_tam.luu_ten_dia_ban('t/p', 'Tỉnh Giả', 'Phường Giả', root=dia_ban_tam.DATA_ROOT)
    at = _run('1_luong_excel.py')
    assert any(m.value.startswith('**Địa bàn** Tỉnh Giả › Phường Giả') for m in at.markdown), [m.value for m in at.markdown][:3]


def test_t6_111_tieu_de_tab_ten_dia_ban_co_dau(dia_ban_tam, monkeypatch):
    """T6-111: tiêu đề tab 'GTDD — t/p'. ĐÚNG: 'GTDD — Tỉnh Giả › Phường Giả'; địa bàn chưa nhớ tên có dấu thì mã thư mục."""
    import streamlit as st
    goi, goc = [], st.set_page_config
    monkeypatch.setattr(st, 'set_page_config', lambda **kw: (goi.append(kw), goc(**kw)))
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert goi[-1]['page_title'] == 'GTDD — t/p'
    dia_ban_tam.luu_ten_dia_ban('t/p', 'Tỉnh Giả', 'Phường Giả', root=dia_ban_tam.DATA_ROOT)
    at.run()
    assert not at.exception, at.exception
    assert goi[-1]['page_title'] == 'GTDD — Tỉnh Giả › Phường Giả'


# ---------------------------------------------------------------- T6-104: nút tải '⬇ Tải …'
def test_t6_104_lich_su_chay_nut_tai_co_mui_ten(dia_ban_tam):
    """T6-104: nút tải log ở Lịch sử chạy là 'Tải' trơn (khối Log là '⬇ Tải .log'). ĐÚNG: mọi nút tải bắt đầu '⬇ Tải'."""
    d = dia_ban_tam.HE_THONG_LOG_UI
    d.mkdir(parents=True, exist_ok=True)
    (d / '20261029_080000_1_process_land_data.log').write_text('✓ xong\n--- kết thúc, mã thoát 0 ---\n', encoding='utf-8')
    at = _run('1_luong_excel.py')
    nhan = [b.proto.label for b in at.get('download_button')]
    assert nhan and all(n.startswith('⬇ Tải') for n in nhan), nhan


# ---------------------------------------------------------------- T2-310 (c): câu báo nói bước tiếp
def test_t2_310_chay_buoc_canh_bao_trong_noi_buoc_tiep(dia_ban_tam):
    """T2-310: 'Chưa có phiên nào chạy Bước 1.' / 'Chưa có phiên OCR (Bước 4) nào xong.' không nói làm gì tiếp. ĐÚNG: kèm việc cần làm."""
    at = _run('1_luong_excel.py')
    at.segmented_control(key='excel_stage_sel').set_value(2).run()
    assert any(w.value.startswith('Chưa có phiên nào chạy Bước 1 — chạy Bước 1') for w in at.warning), [w.value for w in at.warning]
    at = _run('2_luong_ocr.py')
    at.segmented_control(key='ocr_stage_sel').set_value(5).run()
    assert any(w.value.startswith('Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4') for w in at.warning), [w.value for w in at.warning]


# ---------------------------------------------------------------- T4-206: lệnh hiển thị bọc nháy đúng cho PowerShell
KY_TU_VO = ['A&B(1).xlsx', "A'B.xlsx", 'A|B.xlsx', 'A;B.xlsx', 'TDP_A(1).xlsx', 'A$B.xlsx', 'A{B}.xlsx', 'A`B.xlsx', 'A,B.xlsx',
            'TDP Bích Động (1).xlsx']


@pytest.mark.parametrize('ten', KY_TU_VO)
def test_t4_206_display_command_boc_nhay_don_powershell(ten):
    """T4-206: lệnh 'chép chạy tay trong PowerShell' chỉ bọc nháy kép khi có dấu cách; & ' | ; ( ) $ { } ` , làm PowerShell lỗi cú pháp,
    tách lệnh, cắt tên hay mở rộng biến. ĐÚNG: tham số có ký tự ngoài chữ / số / _ . / : \\ = + - bọc nháy đơn (PowerShell không mở rộng gì
    trong nháy đơn), nháy đơn trong tên nhân đôi. (Bản hunter còn dán lệnh vào PowerShell thật — test_t4_206b — không chép vào bộ
    test: bộ test không chạy PowerShell.)"""
    lenh = commands.display_command('1_process_land_data.py', ['--moi', f'data/x/{ten}'])
    assert lenh.endswith(" --moi '" + 'data/x/' + ten.replace("'", "''") + "'"), lenh


def test_t4_206_control_tham_so_thuong_khong_boc():
    """Tham số chỉ có chữ (cả chữ có dấu), số, _ . / : \\ = + - giữ nguyên, lệnh dễ đọc."""
    lenh = commands.display_command('1_process_land_data.py', ['--moi', 'dau_vao/excel/TDP_BíchĐộng_1.xlsx', '--dot', 'phien_2026-10-29'])
    assert lenh == 'python -X utf8 scripts/1_process_land_data.py --moi dau_vao/excel/TDP_BíchĐộng_1.xlsx --dot phien_2026-10-29'

