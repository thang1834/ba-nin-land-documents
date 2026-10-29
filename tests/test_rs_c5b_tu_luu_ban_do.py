"""Rà soát C5b (T7-201, chép từ hunter T7b): trang Bản đồ chế độ kho tự lưu mỗi lần đổi MỘT ô (người dùng chốt 24/10/2026, giữ nguyên).
Đếm lời gọi Drive / Sheets ở lớp DriveGia / SheetsGia (mỗi phương thức công khai = một yêu cầu HTTP của DriveRest / SheetsRest thật,
chỉ tính lời gọi ngoài cùng). Hạn mức Sheets: 60 đọc/phút/người, 300/phút cả dự án (một OAuth client chung)."""

import functools
import inspect
import json
import threading
from collections import Counter
from types import SimpleNamespace

import pytest
import streamlit as st

from kho.bang_gia import SheetsGia
from kho.kho_gia import DriveGia
from conftest import ROOT
from test_giao_dien_kho import DB, kg  # noqa: F401 — fixture kg
from test_ui_pages import _thua, _to_json

from core import ban_do as BD, kho_ui  # noqa: E402  (test_giao_dien_kho đã thêm ui/ vào sys.path)

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

DOC_SHEETS = {'sheets_lay', 'sheets_doc'}


class Dem:
    def __init__(self):
        self.nk, self._sau = [], threading.local()

    def moc(self):
        return len(self.nk)

    def tu(self, moc):
        ds = self.nk[moc:]
        drive = [t for l, t, _ in ds if l == 'drive']
        sh = [t for l, t, _ in ds if l == 'sheets']
        return SimpleNamespace(drive=len(drive), sh_doc=sum(t in DOC_SHEETS for t in sh), sh_ghi=sum(t not in DOC_SHEETS for t in sh),
                               chi_tiet=Counter(f'{l}.{t}' for l, t, _ in ds))


@pytest.fixture
def dem(monkeypatch):
    d = Dem()
    for lop, loai in ((DriveGia, 'drive'), (SheetsGia, 'sheets')):
        for ten, ham in list(vars(lop).items()):
            if ten.startswith('_') or not inspect.isfunction(ham):
                continue

            def boc(self, *a, _h=ham, _t=ten, _l=loai, **kw):
                sau = getattr(d._sau, 'n', 0)
                if sau == 0:
                    d.nk.append((_l, _t, threading.current_thread().name))
                d._sau.n = sau + 1
                try:
                    return _h(self, *a, **kw)
                finally:
                    d._sau.n = sau
            monkeypatch.setattr(lop, ten, functools.wraps(ham)(boc))
    return d


GT0 = {'Chủ sử dụng xác minh': '', 'Xác minh chủ': '', 'Tình trạng cấp GCN': '', 'Số điện thoại': '', 'Ghi chú': 'a'}
DOI = [('Số điện thoại', '0900000000'), ('Chủ sử dụng xác minh', 'NGUYEN VAN GIA'), ('Ghi chú', 'b'), ('Ghi chú', 'c')]


# ---------------------------------------------------------------- trang thật (AppTest): tự lưu không đọc lại cả bảng
@pytest.fixture
def trang(kg, monkeypatch):
    """Trang Bản đồ chế độ kho, tờ 81 (2 thửa) của bộ chính trên kho, thửa 81_1 đã có một dòng trong bảng cập nhật; thẻ thửa mở."""
    k, b = kg.k, kg.b
    k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/81.json', json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])).encode())
    k.ghi_bytes(f'{DB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
    BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, GT0, {})
    monkeypatch.setattr(BD, 'ket_noi_kho', lambda: kg.mo())
    kho_ui.lam_moi()
    st.cache_resource.clear()
    st.cache_data.clear()
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.session_state['to_truoc'] = '81'
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_1'}
    at.run()
    assert not at.exception, at.exception
    yield at
    st.cache_resource.clear()
    st.cache_data.clear()


def _o(at, nhan):
    return next(o for o in [*at.text_input, *at.text_area] if o.label == nhan)


def test_t7_201_ban_do_tu_luu_moi_o_khong_doc_lai_ca_bang(kg, dem, trang):
    """T7-201 (phần trong phạm vi trang). Mỗi lần rời một ô: luu_cap_nhat_kho (upsert) rồi st.rerun. Trước khi sửa trang clear
    _tep_cap_nhat + _nap_cap_nhat_kho nên lượt vẽ lại đọc lại cả bảng (thêm 1 đọc Sheets + 1 files_get mỗi ô: 3 đọc + 2 ghi).
    MONG ĐỢI: bản ghi vừa lưu đè lên bảng đã nạp (tới khi phiên bản bảng trên kho đổi) → mỗi ô ≤ 2 đọc + 2 ghi (chỉ phần upsert),
    ô giữ giá trị vừa gõ, lần lưu sau không báo xung đột giả, không tự lưu lặp."""
    at = trang
    bang = []
    for c, v in DOI:
        m = dem.moc()
        _o(at, c).input(v).run()
        assert not at.exception, at.exception
        r = dem.tu(m)
        bang.append((c, v, r.sh_doc, r.sh_ghi, r.drive, dict(r.chi_tiet)))
        assert not [w.value for w in at.warning if 'Không lưu' in w.value], [w.value for w in at.warning]
        assert _o(at, c).value == v
    print('\nô | giá trị | Sheets đọc | Sheets ghi | Drive | chi tiết')
    for x in bang:
        print(' | '.join(str(y) for y in x))
    for c, v, doc, ghi, _, ct in bang:
        assert ghi == 2, f'ô {c}: {ghi} ghi (tự lưu lặp?) {ct}'
        assert doc <= 2, f'ô {c}: {doc} đọc Sheets mỗi lần đổi ô — lượt vẽ lại đọc lại cả bảng cập nhật: {ct}'
    tren_kho = BD.nap_cap_nhat_kho(kg.b, kg.k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['81_1']
    assert (tren_kho['Số điện thoại'], tren_kho['Chủ sử dụng xác minh'], tren_kho['Ghi chú']) == ('0900000000', 'NGUYEN VAN GIA', 'c')


def test_control_t7_201_nguoi_khac_luu_xen_giua_van_bao_xung_dot(kg, trang):
    """CONTROL: người khác sửa đúng ô này trên kho giữa hai lần lưu → lần lưu sau vẫn không đè (kỳ vọng = bản đã nạp / vừa lưu), báo
    'Không lưu …', thẻ nạp lại giá trị trên kho. Sheets giả không tăng version Drive khi sửa ô; Drive thật có — test tăng tay để
    khóa ô (theo phiên bản) đổi như trên máy thật."""
    at = trang
    _o(at, 'Ghi chú').input('An ghi').run()
    assert not at.exception, at.exception
    k2, b2 = kg.mo(may='MAY_B', email='binh@gmail.com')
    t = k2.thong_tin(BD.cap_nhat_tren_kho(DB))
    goc = BD.nap_cap_nhat_kho(b2, t.id)['81_1']
    BD.luu_cap_nhat_kho(k2, b2, DB, '81_1', 81, 1, {**{c: goc[c] for c in BD.CAP_NHAT_SUA}, 'Ghi chú': 'Bình ghi'}, goc)
    kg.mc.files[t.id]['version'] += 1
    _o(at, 'Ghi chú').input('An ghi lại').run()
    assert not at.exception, at.exception
    assert any('Không lưu "Ghi chú"' in w.value for w in at.warning), [w.value for w in at.warning]
    tren_kho = BD.nap_cap_nhat_kho(kg.b, kg.k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['81_1']
    assert tren_kho['Ghi chú'] == 'Bình ghi'


# ---------------------------------------------------------------- lớp bảng (ngoài phạm vi C5b): ≤ 1 đọc + 1 ghi mỗi lần lưu
def test_t7_do_ban_do_tu_luu(kg, dem):
    """Đo (không khẳng định): BD.luu_cap_nhat_kho mỗi lần đổi một ô — thửa mới, rồi đổi lần lượt 4 ô của thửa đó. Sau bản sửa trang
    không còn lượt đọc lại cả bảng, nên chỉ còn chi phí của một lần upsert."""
    k, b = kg.k, kg.b
    bang, goc = [], {}
    gt = {**GT0, 'Ghi chú': ''}
    for i, (c, v) in enumerate([('Ghi chú', 'a'), *DOI]):
        gt = {**gt, c: v}
        m = dem.moc()
        goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, goc)
        r = dem.tu(m)
        bang.append((f'ban_do_luu_o_{i}_{c}', r.drive, r.sh_doc, r.sh_ghi, dict(r.chi_tiet)))
    print('\nlượt | Drive | Sheets đọc | Sheets ghi | chi tiết')
    for x in bang:
        print(' | '.join(str(y) for y in x))


def test_t7_201b_ban_do_tu_luu_moi_o_giu_2_doc_2_ghi_co_kiem_lai(kg, dem, monkeypatch):
    """T7-201 (người dùng chốt 29/10/2026 "giữ an toàn 2+2, không gộp"): mỗi lần đổi một ô = luu_cap_nhat_kho (upsert) đúng 2 đọc + 2
    ghi Sheets — đọc bảng, ghi ô (values.batchUpdate), đọc lại cột khóa (_kiem_lai: dòng bị dời vì người khác chèn / xóa / sắp xếp thì
    ghi lại đúng dòng, trả giá trị cũ cho ô ghi nhầm), ghi _NHAT_KY (values.append). Phương án gộp ghi ô + _NHAT_KY một batchUpdate và
    bỏ _kiem_lai (bản xfail trước: ≤ 1 đọc + 1 ghi mỗi ô) KHÔNG được chọn — test giữ đúng chi phí hiện tại, đổi là phải hỏi lại."""
    from kho import bang as B
    k, b = kg.k, kg.b
    kiem, goc_kiem = [], B.Bang._kiem_lai
    monkeypatch.setattr(B.Bang, '_kiem_lai', lambda self, *a, **kw: kiem.append(1) or goc_kiem(self, *a, **kw))
    gt = dict(GT0)
    goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, {})                # thửa đã có dòng trong bảng cập nhật
    for c, v in DOI:
        gt = {**gt, c: v}
        m, n = dem.moc(), len(kiem)
        goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, goc)           # tự lưu khi rời ô (trang giữ bản vừa lưu)
        r = dem.tu(m)
        assert (r.sh_doc, r.sh_ghi) == (2, 2), f'ô {c}: {r.sh_doc} đọc + {r.sh_ghi} ghi Sheets: {dict(r.chi_tiet)}'
        assert (r.chi_tiet['sheets.sheets_doc'], r.chi_tiet['sheets.sheets_ghi_nhieu'], r.chi_tiet['sheets.sheets_noi_dong']) == (2, 1, 1), \
            dict(r.chi_tiet)
        assert len(kiem) - n == 1, f'ô {c}: không đọc lại cột khóa sau khi ghi (_kiem_lai)'
    tren_kho = BD.nap_cap_nhat_kho(b, k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['1_1']
    assert (tren_kho['Số điện thoại'], tren_kho['Chủ sử dụng xác minh'], tren_kho['Ghi chú']) == ('0900000000', 'NGUYEN VAN GIA', 'c')


class _Resp429:
    status_code = 429
    headers = {}
    text = '{"error": {"code": 429, "message": "Quota exceeded for quota metric \'Read requests\'", "status": "RESOURCE_EXHAUSTED"}}'

    def json(self):
        return json.loads(self.text)


def test_t7_201c_het_lan_thu_vi_429_bao_vuot_han_muc():
    """T7-201: Google trả 429 hết 8 lần thử → câu nêu Google Sheets (theo URL) quá hạn mức 429, chờ khoảng một phút rồi sửa lại ô —
    trước đây 'Drive không phản hồi sau 8 lần thử (…)' cả khi là Sheets."""
    from kho.drive_rest import DriveRest
    from kho.loi import KhoMatKetNoi

    class Phien:
        def request(self, *a, **kw):
            return _Resp429()
    with pytest.raises(KhoMatKetNoi) as e:
        DriveRest(Phien(), ngu=lambda s: None)._goi('GET', 'https://sheets.googleapis.com/v4/spreadsheets/x/values:batchGet')
    cau = str(e.value)
    assert 'hạn mức' in cau, cau
    assert cau.startswith('Google Sheets quá hạn mức (429') and 'chờ khoảng một phút rồi sửa lại ô' in cau and 'không phản hồi' not in cau, cau


def test_control_t7_201c_het_lan_thu_vi_5xx_van_la_khong_phan_hoi():
    """CONTROL: hết lần thử vì 503 (máy chủ quá tải, không phải hạn mức) → vẫn 'Drive không phản hồi sau 8 lần thử'; 429 của Drive
    (URL googleapis.com/drive) nêu Google Drive."""
    from kho.drive_rest import DriveRest
    from kho.loi import KhoMatKetNoi

    class Resp503(_Resp429):
        status_code = 503
        text = '{"error": {"code": 503, "message": "Backend Error", "status": "UNAVAILABLE"}}'

    class Phien:
        def __init__(self, resp):
            self.resp = resp

        def request(self, *a, **kw):
            return self.resp
    with pytest.raises(KhoMatKetNoi, match='^Drive không phản hồi sau 8 lần thử'):
        DriveRest(Phien(Resp503()), ngu=lambda s: None)._goi('GET', 'https://sheets.googleapis.com/v4/spreadsheets/x/values:batchGet')
    with pytest.raises(KhoMatKetNoi, match=r'^Google Drive quá hạn mức \(429'):
        DriveRest(Phien(_Resp429()), ngu=lambda s: None)._goi('GET', 'https://www.googleapis.com/drive/v3/files')
