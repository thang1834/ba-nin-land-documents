"""Trang Tiếp nhận hồ sơ (ui/views/10_tiep_nhan.py + ui/core/tiep_nhan.py) bằng AppTest với vùng chờ giả; máy chủ tắt (gọi thẳng file).

Module core/may_chu lấy bằng importlib trong fixture (không import ở đầu file): test chạy sau trang khác có thể đã bị core.nap_lai gỡ
module cục bộ khỏi sys.modules — bản import ở đầu file sẽ trỏ config cũ, khác config của dia_ban_tam."""

import importlib
import io
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas  # noqa: F401  # nạp trước: lần import pandas đầu tiên của tiến trình (trang dùng) có thể quá 60 s time-out của AppTest trên máy quét virus
import pytest
from PIL import Image

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

TRANG = ROOT / 'ui' / 'views' / '10_tiep_nhan.py'


def _run():
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _jpeg():
    ra = io.BytesIO()
    Image.new('RGB', (800, 600), 'white').save(ra, 'JPEG')
    return ra.getvalue()


@pytest.fixture
def m(dia_ban_tam, monkeypatch):
    """Module hiện hành + vùng chờ của địa bàn tạm; máy chủ tắt → trang ghi thẳng file."""
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức'])
    TN = importlib.import_module('core.tiep_nhan')
    KT = importlib.import_module('may_chu.kho_tam')
    ANH = importlib.import_module('may_chu.anh')
    monkeypatch.setattr(TN, 'suc_khoe', lambda: None)
    monkeypatch.setattr(TN, 'thiet_bi', lambda: [])
    # máy dev có thể đang chạy máy chủ thật ở cổng 8510 (chay_giao_dien.bat): test không được gọi tới đó
    monkeypatch.setattr(TN, 'goi_may_chu', lambda *a, **k: (_ for _ in ()).throw(TN.MayChuTat('test: máy chủ tắt')))
    import streamlit.env_util
    # Streamlit gọi env_util.is_repl() → inspect.stack() khi thiếu ScriptRunContext; sau bộ test API (fastapi, pydantic → hàng nghìn module
    # trong sys.modules) inspect.getmodule duyệt lại sys.modules mỗi khung → trang quá 60 s time-out. Chỉ ảnh hưởng test.
    monkeypatch.setattr(streamlit.env_util, 'is_repl', lambda: False)
    monkeypatch.setattr(TN, 'luat_tuong_lua_co', lambda: True)                  # không gọi powershell / không khởi động máy chủ thật
    monkeypatch.setattr(TN, 'khoi_dong_may_chu', lambda cho_giay=20: (False, 'test'))
    return SimpleNamespace(cfg=cfg, TN=TN, KT=KT, ANH=ANH, kho=KT.KhoTam(cfg.TIEP_NHAN_DIR))


def _ho_so(m, ma, can_kiem, hoan_tat=True):
    hs = m.kho.tao_ho_so('An Đức', {'id': 'tb1', 'ten': 'Máy A'}, 't/p')
    jpeg, w, h = m.ANH.chuan_hoa_anh(_jpeg())
    m.kho.them_trang(hs['id'], 'GCN', jpeg, w, h, f'op-{hs["id"]}-1')
    m.kho.ghi_goi_y(hs['id'], ma, can_kiem, [ma] if ma else [])
    return m.kho.hoan_tat(hs['id']) if hoan_tat else m.kho.doc(hs['id'])


def test_trang_trong_va_may_chu_tat(m, monkeypatch):
    at = _run()
    assert any('Máy chủ tiếp nhận chưa chạy' in x.value for x in at.markdown)             # thẻ kết nối: chấm xám + câu trạng thái
    assert not at.button(key='tn_mo_phien').disabled and not any(b.key == 'tn_dong_phien' for b in at.button)
    assert any('Chưa có hồ sơ nào hôm nay' in x.value for x in at.markdown)
    # bấm Mở nhận hồ sơ: ba bước (tường lửa, máy chủ, phiên) giả — hiện kết quả từng bước sau rerun
    monkeypatch.setattr(m.TN, 'bat_dau_nhan', lambda: [('Tường lửa', True, 'đã mở'), ('Máy chủ', False, 'không lên')])
    at.button(key='tn_mo_phien').click().run()
    assert not at.exception, at.exception
    assert any(s.value == 'Tường lửa: đã mở' for s in at.success) and any(e.value == 'Máy chủ: không lên' for e in at.error)
    # máy chủ sống và phiên đang mở: QR + PIN dùng chung + nút Đóng, không còn nút Mở
    monkeypatch.setattr(m.TN, 'suc_khoe', lambda: {'ok': True, 'url': 'http://10.0.0.2:8510/', 'ten': 'p', 'goi_y_ma': True,
                                                   'phien': {'mo': True, 'mo_luc': '2026-11-09T08:00:00', 'so_thiet_bi': 2}})
    monkeypatch.setattr(m.TN, 'phien', lambda: {'mo': True, 'pin': '123456', 'mo_luc': '2026-11-09T08:00:00', 'so_thiet_bi': 2})
    monkeypatch.setattr(m.TN, 'thiet_bi', lambda: [{'id': 'a1', 'ten': 'Máy A', 'ip': '10.0.0.5', 'lan_cuoi': '2026-11-09T08:30:00', 'con_han': True, 'thu_hoi': False}])
    at = _run()
    assert any('Đang nhận hồ sơ' in x.value and 'tn-dot' in x.value for x in at.markdown)
    assert any('tn-pin' in x.value and ''.join(f'<span>{c}</span>' for c in '123456') in x.value and 'tn-buoc' in x.value
               for x in at.markdown)                                                       # PIN 6 ô số + 3 bước đánh số
    assert not any(b.key == 'tn_mo_phien' for b in at.button) and any('Điện thoại đang ghép nối (1)' in x.value for x in at.markdown)
    assert any(b.key == 'tn_thu_hoi_a1' for b in at.button)


def test_bang_can_kiem_khoa_nut_roi_chuyen_va_chay_buoc_4(m, monkeypatch):
    _ho_so(m, None, True)                                               # không đọc được mã → CHUARO, cần kiểm
    at = _run()
    assert [x.value for x in at.metric][:4] == ['1', '1', '0', '1']
    assert at.button(key='tn_chuyen').disabled
    assert any('cần kiểm mã' in c.value for c in at.caption)
    # danh sách + khung chi tiết: hồ sơ cần kiểm mở sẵn, lý do cần kiểm, ô Mã hồ sơ trống (CHUARO không điền sẵn)
    hs1 = m.kho.liet_ke_ngay(date.today())[0]
    assert at.session_state['tn_chon'] == hs1['id'] and any(b.key == f'tn_chon_{hs1["id"]}' for b in at.button)
    assert any('tn-ly-do' in x.value for x in at.markdown) and at.text_input(key=f'tn_ma_{hs1["id"]}').value == ''
    # thêm hồ sơ mã chắc → chuyển được (hồ sơ cần kiểm để lại)
    hs2 = _ho_so(m, 'AA 00118474', False)
    RUNNER = importlib.import_module('core.runner')
    commands = importlib.import_module('core.commands')
    lenh = []
    # vá trên chính đối tượng runner trang dùng (get_runner()): sau test_ui_pages lớp JobRunner của đối tượng đó có thể là bản khác
    monkeypatch.setattr(RUNNER.get_runner(), 'start', lambda label, script, args, extra_env=None: lenh.append([script, *args]))
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    at = _run()
    assert not at.button(key='tn_chuyen').disabled
    assert any(c.value.startswith('Chuyển 1 hồ sơ; 1 hồ sơ cần kiểm mã để lại') for c in at.caption)
    at.button(key='tn_chuyen').click().run()
    assert not at.exception, at.exception
    nguon = m.cfg.thu_muc_nguon_ocr('An Đức')
    assert sorted(p.name for p in (nguon / 'AA 00118474').iterdir()) == ['AA 00118474 - GCN.pdf']
    assert m.kho.doc(hs2['id'])['trang_thai'] == m.KT.DA_CHUYEN
    assert lenh and lenh[0][:3] == ['4_ocr_processor.py', '--don-vi', 'An Đức'] and '--engine' in lenh[0], (
        lenh, [e.value for e in at.error], [w.value for w in at.warning], [i.value for i in at.info], RUNNER.get_runner().status())
    assert at.session_state['tn_hang_doi'] == []
    assert any(e.label.startswith('Hồ sơ đã chuyển trong ngày (1)') for e in at.expander)


def test_sua_ma_thang_file_khi_may_chu_tat(m):
    TN = m.TN
    hs = _ho_so(m, None, True)
    cau, kq = TN.sua_ma(hs['id'], 'AB 123456')
    assert cau == '' and kq['ma'] == 'AB 123456' and kq['canh_bao'] == ''
    assert m.kho.doc(hs['id'])['ma_nguon'] == 'tay_giao_dien' and m.kho.doc(hs['id'])['can_kiem'] is False
    cau, _ = TN.sua_ma(hs['id'], 'khong')
    assert 'chữ số' in cau
    rows = TN.bang(TN.ho_so_ngay(date.today()))
    assert rows[0]['ma'] == 'AB 123456' and rows[0]['trang_thai'] == 'Chờ chuyển' and rows[0]['can_kiem'] is False
    assert TN.dau_vet(date.today())[1] > 0 and TN.cac_ngay() == [date.today().isoformat()]


def test_sua_ma_trong_khung_chi_tiet_roi_sang_ho_so_can_kiem_ke(m):
    """Lưu mã ở form khung chi tiết (Enter / Lưu mã): ghi mã tay, hết cần kiểm, tự chọn hồ sơ cần kiểm kế tiếp; lọc Cần kiểm mã."""
    a = _ho_so(m, None, True)
    b = _ho_so(m, 'AA 00118474', True)
    at = _run()
    dau = at.session_state['tn_chon']
    con_lai = b['id'] if dau == a['id'] else a['id']
    at.text_input(key=f'tn_ma_{dau}').input('AB 123456')
    at.button(key='tn_luu_ma').click().run()
    assert not at.exception, at.exception
    hs = m.kho.doc(dau)
    assert hs['ma'] == 'AB 123456' and hs['can_kiem'] is False and hs['ma_nguon'] == 'tay_giao_dien'
    assert at.session_state['tn_chon'] == con_lai
    at.segmented_control(key='tn_loc').set_value('can_kiem').run()
    assert not at.exception, at.exception
    assert [x.key for x in at.button if str(x.key).startswith('tn_chon_')] == [f'tn_chon_{con_lai}']
    at.text_input(key=f'tn_ma_{con_lai}').input('khong co so')
    at.button(key='tn_luu_ma').click().run()
    assert any('chữ số' in e.value for e in at.error) and m.kho.doc(con_lai)['can_kiem'] is True
