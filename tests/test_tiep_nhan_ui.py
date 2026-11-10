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
    that = TN.may_chu_tat_han
    monkeypatch.setattr(TN, 'may_chu_tat_han', lambda *a, **k: True)          # cổng từ chối kết nối: ghi thẳng (không dò cổng thật)
    import streamlit.env_util
    # Streamlit gọi env_util.is_repl() → inspect.stack() khi thiếu ScriptRunContext; sau bộ test API (fastapi, pydantic → hàng nghìn module
    # trong sys.modules) inspect.getmodule duyệt lại sys.modules mỗi khung → trang quá 60 s time-out. Chỉ ảnh hưởng test.
    monkeypatch.setattr(streamlit.env_util, 'is_repl', lambda: False)
    monkeypatch.setattr(TN, 'luat_tuong_lua_co', lambda: True)                  # không gọi powershell / không khởi động máy chủ thật
    monkeypatch.setattr(TN, 'khoi_dong_may_chu', lambda cho_giay=20: (False, 'test'))
    return SimpleNamespace(cfg=cfg, TN=TN, KT=KT, ANH=ANH, kho=KT.KhoTam(cfg.TIEP_NHAN_DIR), may_chu_tat_han=that)


def _ho_so(m, ma, can_kiem, hoan_tat=True, luc=None, gcn=1, gt=0):
    hs = m.kho.tao_ho_so('An Đức', {'id': 'tb1', 'ten': 'Máy A'}, 't/p', luc=luc)
    jpeg, w, h = m.ANH.chuan_hoa_anh(_jpeg())
    for loai, so in (('GCN', gcn), ('GT', gt)):
        for i in range(so):
            m.kho.them_trang(hs['id'], loai, jpeg, w, h, f'op-{hs["id"]}-{loai}-{i}')
    if gcn:                                                             # máy chủ chỉ đọc mã sau khi có trang GCN đầu
        m.kho.ghi_goi_y(hs['id'], ma, can_kiem, [ma] if ma else [])
    return m.kho.hoan_tat(hs['id']) if hoan_tat else m.kho.doc(hs['id'])


def _nhan(at, key):
    return at.button(key=key).label


def test_trang_trong_va_may_chu_tat(m, monkeypatch):
    at = _run()
    assert any('Máy chủ tiếp nhận chưa chạy' in x.value for x in at.markdown)             # khung Nhận từ điện thoại: chấm xám + câu trạng thái
    assert not at.button(key='tn_mo_phien').disabled and not any(b.key == 'tn_dong_phien' for b in at.button)
    assert any('Chưa có hồ sơ nào hôm nay' in x.value for x in at.markdown)
    # ba cột kiểu SmartDoc, không có thanh tiêu đề trên cùng: cột Theo ngày luôn có hôm nay (0 hồ sơ, ngày dạng dd.mm.yy), khung chi tiết
    # trống; ngày chưa có hồ sơ chờ chuyển / đang chụp thì không vẽ nút Chuyển
    hom_nay = date.today()
    assert _nhan(at, f'tn_ngay_{hom_nay:%Y%m%d}') == f':material/calendar_month: **{hom_nay:%d.%m.%y}** *0*'
    assert not any('tn-tieu-de' in x.value for x in at.markdown)
    assert any(x.value == 'Chọn một hồ sơ để xem' for x in at.markdown)
    assert not any(b.key == 'tn_chuyen' for b in at.button)
    # kéo khe giữa các cột để đổi độ rộng: một st.html có JavaScript = TN.KEO_COT_JS (mã tĩnh), CSS của trang dùng hai biến --tn-ngay / --tn-giua;
    # script qua DOMPurify nên không được có dấu nhỏ hơn dính liền chữ / số / "/" / "!" (cả thẻ script sẽ bị xóa, không báo lỗi)
    import re
    js = [h for h in at.get('html') if h.proto.unsafe_allow_javascript]
    assert len(js) == 1 and js[0].proto.body == m.TN.KEO_COT_JS
    than = m.TN.KEO_COT_JS.replace('<script>', '').replace('</script>', '')
    assert not re.findall(r'<[/\w!]', than) and "'gtdd_tn_ngay','gtdd_tn_giua'" in than and "addEventListener('dblclick'" in than
    css = [h.proto.body for h in at.get('html') if not h.proto.unsafe_allow_javascript]
    assert any('var(--tn-giua, calc(34.3% - .5rem))' in c and 'var(--tn-ngay, calc(16.4% - .5rem))' in c and 'html.tn-keo' in c
               and ':is(.st-key-thanh_ben_js, .st-key-tn_keo_js)) { display: none; }' in c for c in css)
    # bấm Mở nhận hồ sơ: ba bước (tường lửa, máy chủ, phiên) giả — hiện kết quả từng bước sau rerun
    monkeypatch.setattr(m.TN, 'bat_dau_nhan', lambda: [('Tường lửa', True, 'đã mở'), ('Máy chủ', False, 'không lên')])
    at.button(key='tn_mo_phien').click().run()
    assert not at.exception, at.exception
    # chỉ bước hỏng được báo; bước xong (tường lửa đã mở) không hiện hộp xanh nào
    assert not at.success and [e.value for e in at.error] == ['Máy chủ: không lên']
    # máy chủ sống và phiên đang mở: nút biểu tượng mã QR ở góc hàng trạng thái (chấm số = số điện thoại), bấm mới mở bảng — mã QR, liên kết
    # kèm PIN (ô mã có nút chép), PIN 6 ô, một câu hướng dẫn, điện thoại đang ghép nối, Đóng nhận hồ sơ; không còn nút Mở. Mã QR KHÔNG vẽ sẵn
    # giữa danh sách (chỉ một bảng trong cả trang).
    monkeypatch.setattr(m.TN, 'suc_khoe', lambda: {'ok': True, 'url': 'http://10.0.0.2:8510/', 'ten': 'p', 'goi_y_ma': True,
                                                   'phien': {'mo': True, 'mo_luc': '2026-11-09T08:00:00', 'so_thiet_bi': 2}})
    monkeypatch.setattr(m.TN, 'phien', lambda: {'mo': True, 'pin': '123456', 'mo_luc': '2026-11-09T08:00:00', 'so_thiet_bi': 2})
    monkeypatch.setattr(m.TN, 'thiet_bi', lambda: [{'id': 'a1', 'ten': 'Máy A', 'ip': '10.0.0.5', 'lan_cuoi': '2026-11-09T08:30:00', 'con_han': True, 'thu_hoi': False}])
    at = _run()
    assert any('Đang nhận hồ sơ' in x.value and 'tn-dot' in x.value and '2 điện thoại' in x.value for x in at.markdown)
    assert any('.st-key-tn_qr [data-testid="stPopoverButton"]::after { content: "2"; }' in h.proto.body for h in at.get('html'))
    assert sum('tn-pin' in x.value and ''.join(f'<span>{c}</span>' for c in '123456') in x.value and 'tn-chu' in x.value
               for x in at.markdown) == 1
    assert [c.value for c in at.code] == ['http://10.0.0.2:8510/?pin=123456'] and m.TN.url_dien_thoai('123456') == 'http://10.0.0.2:8510/?pin=123456'
    assert any('Bấm nút mã QR ở góc trên' in x.value for x in at.markdown)
    assert not any(b.key == 'tn_mo_phien' for b in at.button)
    assert any('tn-ten-may' in x.value and 'Máy A' in x.value and '10.0.0.5 · dùng lần cuối 08:30' in x.value for x in at.markdown)
    assert any(b.key == 'tn_thu_hoi_a1' for b in at.button)
    # Đóng nhận hồ sơ: nút thường cuối bảng; bấm → hỏi lại ngay trong bảng (Hủy / Xác nhận đóng), Xác nhận đóng mới gọi dong_phien
    dong = at.button(key='tn_dong')
    assert dong.label == 'Đóng nhận hồ sơ' and dong.proto.icon == ':material/stop_circle:'
    assert not any(b.key in ('tn_dong_phien', 'tn_dong_huy') for b in at.button)
    da_dong = []
    monkeypatch.setattr(m.TN, 'dong_phien', lambda: da_dong.append(1) or {'da_thu_hoi': 1})
    at.button(key='tn_dong').click().run()
    assert not at.exception, at.exception
    assert not da_dong and not any(b.key == 'tn_dong' for b in at.button) and any('Đóng sẽ thu hồi mọi điện thoại' in c.value for c in at.caption)
    at.button(key='tn_dong_huy').click().run()                       # Hủy: về lại nút Đóng, chưa đóng gì
    assert not da_dong and any(b.key == 'tn_dong' for b in at.button) and not any(b.key == 'tn_dong_phien' for b in at.button)
    at.button(key='tn_dong').click().run()
    at.button(key='tn_dong_phien').click().run()
    assert not at.exception, at.exception
    assert da_dong == [1] and not at.session_state['tn_hoi_dong']


def test_bang_can_kiem_khoa_nut_roi_chuyen_va_chay_buoc_4(m, monkeypatch):
    _ho_so(m, None, True)                                               # không đọc được mã → CHUARO, cần kiểm
    at = _run()
    # thanh đáy danh sách: tổng hồ sơ / trang, số liệu theo thôn và theo điện thoại nằm ở tooltip
    assert any(x.value == '1 hồ sơ, 1 trang' and x.proto.help == 'Theo thôn: An Đức 1\n\nTheo điện thoại: Máy A 1' for x in at.markdown)
    assert _nhan(at, 'tn_toi_can_kiem') == ':orange[:material/error: Cần kiểm mã: 1]'
    assert at.button(key='tn_chuyen').disabled
    assert any('cần kiểm mã' in c.value for c in at.caption)
    # danh sách + khung chi tiết: hồ sơ cần kiểm mở sẵn, câu trạng thái nêu lý do, ô mã trống (CHUARO không điền sẵn), nút Lưu mã
    hs1 = m.kho.liet_ke_ngay(date.today())[0]
    assert at.session_state['tn_chon'] == hs1['id']
    # hàng: dấu đỏ + chữ "Chưa có mã" thay mã tạm CHUARO, thôn, GCN 1 (lạ → cam), GT – (chưa có → cam)
    assert _nhan(at, f'tn_chon_{hs1["id"]}') == ':red[:material/warning:] **Chưa có mã** ~~An Đức~~ *:orange[GCN 1]* *:orange[GT –]*'
    assert any('tn-cau' in x.value and 'Không đọc được mã trên ảnh bìa. Hãy nhập tay theo ảnh bìa.' in x.value for x in at.markdown)
    assert at.text_input(key=f'tn_ma_{hs1["id"]}').value == '' and _nhan(at, 'tn_luu_ma') == 'Lưu mã'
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
    # hồ sơ đã chuyển ở lại danh sách với dấu xám; mở ra: câu trạng thái ghi thư mục đích, không còn ô sửa mã
    assert _nhan(at, f'tn_chon_{hs2["id"]}').startswith(':gray[:material/done_all:] `AA 00118474` ~~An Đức~~')
    at.button(key=f'tn_chon_{hs2["id"]}').click().run()
    assert not at.exception, at.exception
    assert any('tn-cau' in x.value and 'Đã chuyển vào' in x.value and 'AA 00118474' in x.value for x in at.markdown)
    assert not any(str(t.key).startswith('tn_ma_') for t in at.text_input)
    # ngày chỉ còn hồ sơ đã chuyển: khối nút Chuyển cuối cột hồ sơ ẩn, thanh đáy báo đã có đủ mã
    m.kho.huy(hs1['id'])
    at = _run()
    assert not any(b.key == 'tn_chuyen' for b in at.button) and not any(b.key == 'tn_ca_chua_kiem' for b in at.checkbox)
    assert any(x.value == ':green[:material/check_circle: Đã có đủ mã]' for x in at.markdown)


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


def _cong_trong():
    import socket
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    cong = s.getsockname()[1]
    s.close()
    return cong


def test_het_gio_ma_may_chu_van_chay_thi_khong_ghi_thang(m, monkeypatch):
    """Lỗi 10/11/2026: API 8510 hết giờ (máy chủ đang bận dựng gói chuyển / đọc mã) bị coi như máy chủ tắt → trang ghi thẳng
    ho_so.json / dựng gói chuyển song song với máy chủ. Nay chỉ ghi thẳng khi cổng TỪ CHỐI kết nối; còn lại báo bận, không ghi gì."""
    import socket
    TN = m.TN
    monkeypatch.setattr(TN, 'may_chu_tat_han', m.may_chu_tat_han)       # hàm thật: dò cổng (cổng tạm của test, không phải 8510)
    monkeypatch.setattr(TN, 'goi_may_chu', lambda *a, **k: (_ for _ in ()).throw(TN.MayChuTat('timed out')))
    hs = _ho_so(m, None, True)
    truoc = m.kho.doc(hs['id'])
    nghe = socket.socket()                                # máy chủ "bận": cổng nhận kết nối nhưng không trả lời
    nghe.bind(('127.0.0.1', 0))
    nghe.listen(5)
    monkeypatch.setattr(m.cfg, 'MAY_CHU_CONG', nghe.getsockname()[1])
    try:
        assert TN.may_chu_tat_han() is False
        assert TN.sua_ma(hs['id'], 'AB 123456') == (TN.CAU_BAN, {})
        assert TN.chuyen(hs['id']) == (TN.CAU_BAN, '', '')
        assert m.kho.doc(hs['id']) == truoc
    finally:
        nghe.close()
    monkeypatch.setattr(m.cfg, 'MAY_CHU_CONG', _cong_trong())      # cổng không ai nghe: từ chối → ghi thẳng như trước
    assert TN.may_chu_tat_han() is True
    cau, kq = TN.sua_ma(hs['id'], 'AB 123456')
    assert cau == '' and kq['ma'] == 'AB 123456' and m.kho.doc(hs['id'])['ma'] == 'AB 123456'


def test_kho_tam_cung_thu_muc_chung_khoa(m):
    """Lỗi 10/11/2026: mỗi TN.kho() tạo KhoTam với khóa riêng — hai luồng ghi thẳng cùng ho_so.json không chặn nhau."""
    a, b = m.TN.kho(), m.TN.kho()
    assert a is not b and a._khoa is b._khoa and a._khoa is m.kho._khoa
    assert m.KT.KhoTam(m.cfg.TIEP_NHAN_DIR.parent / 'khac')._khoa is not a._khoa


def test_sua_ma_trong_khung_chi_tiet_roi_sang_ho_so_can_kiem_ke(m):
    """Lưu mã ở form khung chi tiết (Enter / Xác nhận / Lưu mã): ghi mã tay, hết cần kiểm, tự chọn hồ sơ cần kiểm kế tiếp."""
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
    # hồ sơ vừa lưu: dấu xanh + mã chữ đơn cách; thanh đáy còn 1 cần kiểm, bấm vào là mở đúng hồ sơ đó
    assert _nhan(at, f'tn_chon_{dau}').startswith(':green[:material/check_circle:] `AB 123456`')
    assert _nhan(at, 'tn_toi_can_kiem') == ':orange[:material/error: Cần kiểm mã: 1]'
    at.button(key=f'tn_chon_{dau}').click().run()
    assert at.session_state['tn_chon'] == dau and any('Đã xác nhận.' in x.value for x in at.markdown)
    at.button(key='tn_toi_can_kiem').click().run()
    assert not at.exception, at.exception
    assert at.session_state['tn_chon'] == con_lai
    at.text_input(key=f'tn_ma_{con_lai}').input('khong co so')
    at.button(key='tn_luu_ma').click().run()
    assert any('chữ số' in e.value for e in at.error) and m.kho.doc(con_lai)['can_kiem'] is True


def test_cot_theo_ngay_va_tim_theo_ma_moi_ngay(m):
    """Cột Theo ngày: mỗi ngày một hàng + số hồ sơ, bấm là đổi ngày; ô Tìm theo mã lọc trên mọi ngày, bấm kết quả mở đúng ngày + hồ sơ."""
    from datetime import datetime, timedelta
    hom_qua = datetime.now() - timedelta(days=1)
    cu = _ho_so(m, 'BR 420289', False, luc=hom_qua)
    moi = _ho_so(m, 'AA 00118474', False)
    assert m.TN.nhan_ngay(hom_qua.date()) == f'{hom_qua:%d.%m.%y}'
    assert m.TN.dem_theo_ngay() == [(date.today().isoformat(), 1), (hom_qua.date().isoformat(), 1)]
    assert [(n, h['id']) for n, h in m.TN.tim_ho_so('br42')] == [(hom_qua.date().isoformat(), cu['id'])] and m.TN.tim_ho_so('  ') == []
    at = _run()
    assert at.session_state['tn_ngay'] == date.today().isoformat() and at.session_state['tn_chon'] == moi['id']
    assert _nhan(at, f'tn_ngay_{hom_qua:%Y%m%d}') == f':material/calendar_month: **{hom_qua:%d.%m.%y}** *1*'
    at.button(key=f'tn_ngay_{hom_qua:%Y%m%d}').click().run()
    assert not at.exception, at.exception
    assert at.session_state['tn_ngay'] == hom_qua.date().isoformat() and at.session_state['tn_chon'] == cu['id']
    assert [b.key for b in at.button if str(b.key).startswith('tn_chon_')] == [f'tn_chon_{cu["id"]}']
    # tìm: danh sách thành kết quả mọi ngày (nhãn kèm ngày), nút Chuyển ẩn, khung chi tiết trống
    at.text_input(key='tn_tim').set_value('0011 8474').run()
    assert not at.exception, at.exception
    assert [b.key for b in at.button if str(b.key).startswith('tn_chon_')] == [f'tn_chon_{moi["id"]}']
    assert f'~~{date.today():%d.%m.%y} · An Đức~~' in _nhan(at, f'tn_chon_{moi["id"]}')
    assert not any(b.key == 'tn_chuyen' for b in at.button) and any(x.value == 'Chọn một hồ sơ để xem' for x in at.markdown)
    at.button(key=f'tn_chon_{moi["id"]}').click().run()
    assert not at.exception, at.exception
    assert at.session_state['tn_ngay'] == date.today().isoformat() and at.session_state['tn_chon'] == moi['id']
    assert at.text_input(key='tn_tim').value == '' and any(b.key == 'tn_chuyen' for b in at.button)


def test_lat_trang_lien_gcn_sang_gt_va_dau_trang_thai(m):
    """Thanh đáy khung chi tiết lật liền cả hồ sơ (hết GCN sang GT, tab đổi theo); dau_hieu / buoc_trang / cau_trang_thai của phần thuần."""
    TN = m.TN
    hs = _ho_so(m, 'AA 00118474', True, gcn=2, gt=1)
    dang = _ho_so(m, None, False, hoan_tat=False, gcn=0, gt=1)                  # điện thoại chụp GT trước: chờ GCN
    assert TN.dau_hieu(m.kho.doc(hs['id'])) == 'cho_xac_nhan' and TN.dau_hieu(m.kho.doc(dang['id'])) == 'cho_gcn'
    assert TN.cau_trang_thai(m.kho.doc(dang['id'])) == 'Chờ GCN. Mã hồ sơ sẽ đọc từ trang bìa GCN.'
    assert TN.buoc_trang('GCN', 1, 2, 1, 1) == ('GT', 0) and TN.buoc_trang('GT', 0, 2, 1, -1) == ('GCN', 1)
    assert TN.buoc_trang('GCN', 0, 2, 1, -1) is None and TN.buoc_trang('GT', 0, 2, 1, 1) is None
    assert TN.tong_ket(TN.ho_so_ngay(date.today())) == {'ho_so': 2, 'trang': 4, 'can_kiem': 1, 'dang_chup': 1, 'da_chuyen': 0, 'cho_chuyen': 1}
    at = _run()
    assert at.session_state['tn_chon'] == hs['id'] and _nhan(at, 'tn_luu_ma') == 'Xác nhận'       # máy đọc chưa chắc: mã điền sẵn chờ xác nhận
    assert at.text_input(key=f'tn_ma_{hs["id"]}').value == 'AA 00118474'
    assert _nhan(at, f'tn_chon_{hs["id"]}') == ':orange[:material/help:] `AA 00118474` ~~An Đức~~ *GCN 2* *:orange[GT 1]*'
    assert _nhan(at, f'tn_chon_{dang["id"]}') == ':gray[:material/schedule:] **Chờ GCN** ~~An Đức~~ *GCN –* *GT 1*'
    assert at.segmented_control(key='tn_loai').value == 'GCN' and any(x.value == 'Trang 1/2' for x in at.markdown)
    assert at.button(key='tn_trang_truoc').disabled and not at.button(key='tn_trang_sau').disabled
    at.button(key='tn_trang_sau').click().run()
    assert any(x.value == 'Trang 2/2' for x in at.markdown) and at.segmented_control(key='tn_loai').value == 'GCN'
    at.button(key='tn_trang_sau').click().run()
    assert not at.exception, at.exception
    assert at.segmented_control(key='tn_loai').value == 'GT' and any(x.value == 'Trang 1/1' for x in at.markdown)
    assert at.button(key='tn_trang_sau').disabled
    at.segmented_control(key='tn_loai').set_value('GCN').run()                 # bấm tab: về trang đầu của loại đó
    assert at.session_state['tn_vt'] == {'id': hs['id'], 'loai': 'GCN', 'i': 0} and any(x.value == 'Trang 1/2' for x in at.markdown)
