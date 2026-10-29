"""Rà soát C4 — các phát hiện của reviewer độc lập trên nhánh gộp C4 (RV-1…RV-3), giữ ID trong tên hàm:
RV-1 cờ T6-202 bỏ cảnh báo 'sẽ bị ghi đè' cả khi lệnh Bước 1 sắp chạy KHÁC lệnh vừa xong (đổi File TDP mới, chọn lại '＋ Phiên mới…'
với mã mặc định trùng phiên vừa chạy); RV-2 ô 'Số tờ (tùy chọn)' trang Bản đồ giữ số cũ rồi âm thầm áp vào 'Đọc lại 1 file đã chọn'
của file khác / file tổng (T10-109); RV-3 trang Bản đồ còn nút 'Hủy' dừng ngay không hỏi và nút tải không có ⬇ (T6-102 / T6-104).
Chỉ dữ liệu giả."""

import json
import sys
from datetime import datetime

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / 'ui'))
from core import huong_dan  # noqa: E402
from test_rs_c4a_chay_buoc import MOI, _excel, _khoi, _run, _RunnerXong  # noqa: E402
from test_rs_c4b_ban_do import _bo_co_hai_file, _chon_dong, _ghi_to, _trang  # noqa: E402
from test_ui_pages import _thua  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
GHI_DE = 'sẽ bị ghi đè'


def _ghi_de(at):
    return [w.value for w in at.warning if GHI_DE in w.value]


def _buoc1_xong_phien_mac_dinh(cfg, monkeypatch):
    """Trang Excel, Bước 1, '＋ Phiên mới…' với mã mặc định phien_<hôm nay>, File TDP mới = TDP A, bấm ▶ Chạy, việc xong (runner giả
    ghi PHAN_LOAI_DAT.xlsx của phiên). → (AppTest, mã phiên, file A, file B)."""
    from trang import chay_buoc
    _excel(cfg, 'TDP Gia A_1.xlsx', 'TDP Gia B_1.xlsx')
    a, b = cfg.INPUT_EXCEL / 'TDP Gia A_1.xlsx', cfg.INPUT_EXCEL / 'TDP Gia B_1.xlsx'
    r = _RunnerXong(cfg)
    monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
    at = _run('1_luong_excel.py')
    at.segmented_control(key='excel_stage_sel').set_value(1).run()
    ma = f'phien_{datetime.now().strftime("%Y-%m-%d")}'
    assert at.text_input(key='excel_ma_dot_moi').value == ma and at.selectbox(key='excel_moi').value == a
    at.button(key='excel_chay').click().run()
    assert not at.exception, at.exception
    assert r.goi and r.goi[0][2][r.goi[0][2].index('--moi') + 1] == str(a)
    assert at.selectbox(key='excel_chon_dot').value == ma and not _ghi_de(at)       # T6-202: không cảnh báo về chính lệnh vừa chạy
    return at, ma, a, b


# ---------------------------------------------------------------- RV-1: chỉ bỏ cảnh báo ghi đè khi chạy lại ĐÚNG lệnh vừa xong
def test_rv1_xong_giu_phien_doi_file_tdp_moi_van_canh_bao_ghi_de(dia_ban_tam, monkeypatch):
    """RV-1 cách (2): Bước 1 TDP A xong, ô Mã phiên chuyển sang phiên vừa chạy; giữ phiên đó, đổi File TDP mới sang TDP B. Trước khi sửa
    cờ vua_chay_xong chỉ xét runner (Bước 1 xong, mã 0, cùng --dot) nên không cảnh báo — bấm ▶ Chạy là kết quả TDP A bị TDP B ghi đè
    không một lời. ĐÚNG: lệnh sắp chạy khác lệnh vừa xong → vẫn có câu 'sẽ bị ghi đè'."""
    at, ma, _, b = _buoc1_xong_phien_mac_dinh(dia_ban_tam, monkeypatch)
    at.selectbox(key='excel_moi').set_value(b).run()
    assert not at.exception, at.exception
    assert f'Mã phiên "{ma}" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' in [w.value for w in at.warning]


def test_rv1_xong_chon_lai_phien_moi_ma_mac_dinh_van_canh_bao_ghi_de(dia_ban_tam, monkeypatch):
    """RV-1 cách (1): Bước 1 TDP A xong; sang TDP B chọn lại '＋ Phiên mới…' — ô Mã phiên mới không vẽ ở lượt trước nên về mặc định
    phien_<hôm nay>, đúng mã vừa chạy. Chọn file TDP B → phải cảnh báo ghi đè. Chưa đổi file (lệnh trùng hẳn lệnh vừa xong: chạy lại
    y hệt, kết quả như cũ) thì không cảnh báo."""
    at, ma, a, b = _buoc1_xong_phien_mac_dinh(dia_ban_tam, monkeypatch)
    at.selectbox(key='excel_chon_dot').set_value(MOI).run()
    assert not at.exception, at.exception
    assert at.text_input(key='excel_ma_dot_moi').value == ma and at.selectbox(key='excel_moi').value == a
    assert not _ghi_de(at), 'lệnh trùng hẳn lệnh vừa xong mà vẫn cảnh báo'
    at.selectbox(key='excel_moi').set_value(b).run()
    assert not at.exception, at.exception
    assert f'Mã phiên "{ma}" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới' in [w.value for w in at.warning]


def test_rv1_build_argv_so_ca_lenh_khong_chi_ma_phien(dia_ban_tam):
    """build_argv nhận lenh_vua_xong (argv của việc vừa xong trong runner): chỉ bỏ cảnh báo khi [script, *args] dựng ra trùng hẳn;
    khác --moi, --tdp hay --cu là cảnh báo như thường."""
    from core import commands
    cfg = dia_ban_tam
    td = cfg.thu_muc_dot('p1')
    td['PHAN_LOAI'].mkdir(parents=True)
    (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    p = {'moi': 'a.xlsx', 'run_id': 'p1', 'tdp': 'A'}
    script, args, w = commands.build_argv(1, p)
    assert any(GHI_DE in x for x in w)
    lenh = [script, *args]
    assert not any(GHI_DE in x for x in commands.build_argv(1, {**p, 'lenh_vua_xong': lenh})[2])
    for doi in ({'moi': 'b.xlsx'}, {'tdp': 'B'}, {'cu': 'c.xlsx'}):
        assert any(GHI_DE in x for x in commands.build_argv(1, {**p, **doi, 'lenh_vua_xong': lenh})[2]), doi


# ---------------------------------------------------------------- RV-2: ô Số tờ không mang số cũ sang lần đọc khác
def _spy_start(monkeypatch):
    from core.runner import get_runner
    goi = []
    monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append(args))
    return goi


def test_rv2_doc_lai_mot_file_dung_so_to_xong_o_tu_xoa(dia_ban_tam, monkeypatch):
    """RV-2: gõ 99, chọn DC85-4.dgn, 'Đọc lại 1 file đã chọn' → --to 99 (T10-109). Trước khi sửa ô vẫn giữ '99': chọn DC81.dgn rồi bấm
    'Đọc lại 1 file đã chọn' (nhãn không nói gì về số tờ) → lệnh lại có --to 99, 99.json bị ghi đè bằng ranh của DC81, tờ 81 không cập
    nhật. ĐÚNG: nhãn nút ghi số tờ sẽ áp; đọc xong ô tự xóa; lần đọc sau theo số trong tên file."""
    _bo_co_hai_file(dia_ban_tam)
    goi = _spy_start(monkeypatch)
    at = _trang()
    at.text_input(key='so_to_nhap').set_value('99')
    _chon_dong(at, 'DC85-4.dgn')
    assert at.button(key='btn_doc_chon').label == 'Đọc lại 1 file đã chọn thành tờ 99'
    at.button(key='btn_doc_chon').click().run()
    assert not at.exception, at.exception
    assert goi[-1][-2:] == ['--to', '99'], goi[-1]
    assert at.text_input(key='so_to_nhap').value == '', 'đọc xong mà ô Số tờ vẫn giữ số vừa dùng'
    _chon_dong(at, 'DC81.dgn')
    assert at.button(key='btn_doc_chon').label == 'Đọc lại 1 file đã chọn'
    at.button(key='btn_doc_chon').click().run()
    assert not at.exception, at.exception
    assert len(goi) == 2 and '--to' not in goi[-1] and goi[-1][goi[-1].index('--dgn') + 1].endswith('DC81.dgn'), goi


def test_rv2_tai_len_mot_file_dung_so_to_xong_o_tu_xoa(dia_ban_tam, monkeypatch):
    """RV-2 lối tải lên: gõ 85, tải lên dc_x.dgn → đọc thành tờ 85 (đúng ý). Trước khi sửa ô vẫn giữ '85' cho lần đọc sau. ĐÚNG: ô tự
    xóa sau lần đọc đã dùng nó; 'Đọc lại 1 file đã chọn' của file khác không có --to."""
    _bo_co_hai_file(dia_ban_tam)
    goi = _spy_start(monkeypatch)
    at = _trang()
    at.text_input(key='so_to_nhap').set_value('85')
    next(f for f in at.get('file_uploader') if f.key == 'up_dgn').set_value(('dc_x.dgn', b'dgn', 'application/octet-stream')).run()
    assert not at.exception, at.exception
    assert goi and goi[0][goi[0].index('--dgn') + 1].endswith('dc_x.dgn') and goi[0][-2:] == ['--to', '85'], goi
    assert at.text_input(key='so_to_nhap').value == '', 'tải lên đọc xong mà ô Số tờ vẫn giữ số vừa dùng'
    _chon_dong(at, 'DC85-4.dgn')
    at.button(key='btn_doc_chon').click().run()
    assert not at.exception, at.exception
    assert len(goi) == 2 and '--to' not in goi[-1], goi


def test_rv2_file_tong_nhieu_to_khong_nhan_so_to(dia_ban_tam, monkeypatch):
    """RV-2: --to tắt việc tách khung tờ (xuat_ban_do.py: khung = [] khi có --to) nên đọc lại file tổng 26 tờ với số ở ô thì cả file
    thành một tờ. ĐÚNG: file đã đọc ra nhiều tờ thì không thêm --to, nhãn nút không ghi số tờ, ô giữ số (chưa dùng)."""
    tm = _ghi_to(dia_ban_tam, 'sau_quy_hoach', 1, [_thua(1, 0)])
    for so in (1, 2):
        tj = json.loads((tm['JSON'] / '1.json').read_text(encoding='utf-8'))
        (tm['JSON'] / f'{so}.json').write_text(json.dumps({**tj, 'to': so, 'nguon': 'BanDoTong.dgn'}), encoding='utf-8')
    tm['DGN'].mkdir(parents=True, exist_ok=True)
    (tm['DGN'] / 'BanDoTong.dgn').write_bytes(b'gia')
    goi = _spy_start(monkeypatch)
    at = _trang()
    at.text_input(key='so_to_nhap').set_value('85')
    _chon_dong(at, 'BanDoTong.dgn')
    assert at.button(key='btn_doc_chon').label == 'Đọc lại 1 file đã chọn'
    at.button(key='btn_doc_chon').click().run()
    assert not at.exception, at.exception
    assert goi and '--to' not in goi[-1], goi
    assert at.text_input(key='so_to_nhap').value == '85'


# ---------------------------------------------------------------- RV-3: trang Bản đồ theo quy ước nhãn nút chung
class _RunnerDoc:
    """JobRunner giả: việc 'Đọc bản đồ' đang chạy."""

    def __init__(self):
        self.chay, self.dung, self.started_at, self.ended_at = True, 0, datetime.now(), None
        self.label, self.argv = 'Đọc bản đồ', ['xuat_ban_do.py', '--bo', 'sau_quy_hoach']

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': list(self.argv), 'elapsed': '0 phút 5 giây',
                'returncode': None if self.chay else 1, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return 0

    def tail(self, n=400):
        return ''

    def stop(self):
        self.dung += 1
        self.chay = False
        return True


def test_rv3_ban_do_dang_doc_dung_qua_xac_nhan(dia_ban_tam, monkeypatch):
    """RV-3 (T6-102 trang Bản đồ): đang đọc .dgn, nút 'Hủy' dừng ngay tiến trình đọc và MicroStation, không hỏi — khác '⏹ Dừng' →
    'Xác nhận dừng' ở Chạy bước, Báo cáo ngày, Quản trị kho, và trái quy ước '"Hủy" chỉ để đóng hộp thoại / bỏ thao tác'.
    ĐÚNG: popover '⏹ Dừng', không còn nút 'Hủy'; chỉ bấm 'Xác nhận dừng' (key btn_huy) mới dừng."""
    from core import runner as R
    _bo_co_hai_file(dia_ban_tam)
    r = _RunnerDoc()
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert '⏹ Dừng' in [p.proto.popover.label for p in _khoi(at.main, 'popover')]
    assert not [b for b in at.button if b.label == 'Hủy'], 'trang Bản đồ còn nút Hủy dừng ngay'
    assert at.button(key='btn_huy').label == 'Xác nhận dừng' and r.dung == 0
    at.button(key='btn_huy').click().run()
    assert not at.exception, at.exception
    assert r.dung == 1


@pytest.mark.ma_nguon
def test_rv3_ban_do_nut_tai_co_mui_ten_xuong():
    """RV-3 (T6-104 trang Bản đồ): bốn nút tải (KML, bảng đối chiếu, bảng so sánh, file log) không có ⬇ như các trang khác.
    ĐÚNG: mọi st.download_button của trang có nhãn bắt đầu '⬇ Tải'."""
    import ast
    cay = ast.parse((ROOT / 'ui' / 'views' / '5_ban_do.py').read_text(encoding='utf-8'))
    nhan = [n.args[0] for n in ast.walk(cay)
            if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'download_button' and n.args]
    chu = [a.value if isinstance(a, ast.Constant) else ''.join(v.value for v in a.values if isinstance(v, ast.Constant)) for a in nhan]
    assert len(chu) == 4 and all(c.startswith('⬇ Tải') for c in chu), chu


@pytest.mark.ma_nguon
def test_rv3_tai_lieu_va_cau_bao_goi_nut_dung_ban_do():
    """Tài liệu và câu báo gọi đúng nhãn mới: không còn 'bấm Hủy ở trang Bản đồ' / 'nút **Hủy**' (dừng đọc); docs/bao-tri.md bỏ câu
    ngoại lệ 'Trang Bản đồ … chưa đổi'."""
    from ban_do import doc_dgn
    import inspect
    hd = (ROOT / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    app = huong_dan.noi_dung('t/p')
    gd = (ROOT / 'docs' / 'giao-dien.md').read_text(encoding='utf-8')
    bt = (ROOT / 'docs' / 'bao-tri.md').read_text(encoding='utf-8')
    for ten, s in (('HUONG_DAN', hd), ('huong_dan.py', app), ('doc_dgn.py', inspect.getsource(doc_dgn.PhienMicroStation))):
        assert 'Hủy ở trang Bản đồ' not in s and 'nút **Hủy**' not in s and '**Hủy** dừng đọc' not in s, ten
    assert 'bấm **⏹ Dừng** ở trang Bản đồ' in hd and 'bấm **⏹ Dừng** ở trang Bản đồ' in app
    assert 'Trang Bản đồ còn nút **Hủy**' not in bt and 'chưa đổi.' not in bt.split('Nhãn nút một họ')[1].split('\n')[0]
    assert 'nút Hủy (tắt MicroStation' not in gd and '**Hủy** tắt riêng script' not in gd
