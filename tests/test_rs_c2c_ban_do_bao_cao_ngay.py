"""Rà soát C2c — trang Bản đồ và Báo cáo ngày với file hỏng (chế độ máy, thư mục tạm dia_ban_tam).

T2-204  ban_do/<bộ>/<tờ>.json hỏng → st.error 'Tờ N (…): không đọc được …' thay traceback JSONDecodeError.
T2-205  CAP_NHAT_THUA.xlsx thiếu / đổi tên sheet 'CAP NHAT' → câu nêu tên file + sheet ở trang Bản đồ và khối 'Số liệu hiện tại' của
        Báo cáo ngày (trước: KeyError của openpyxl).
T2-207 / T2-302  bao_cao_ngay.json hỏng → st.warning nêu file, không nói 'Chưa cập nhật lần nào'.
"""

import json
import sys

import openpyxl
import pytest

from conftest import ROOT
from test_ui_pages import _thua, _to_json

sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
PAGES = ROOT / 'ui' / 'views'


def _mo(page, **session):
    at = AppTest.from_file(str(PAGES / page), default_timeout=60)
    for k, v in session.items():
        at.session_state[k] = v
    at.run()
    return at


def _loi(at):
    return ' | '.join(f'{getattr(e, "type", "")}: {e.value}' for e in at.exception)


def _cap_nhat_xlsx(cfg, ten_sheet, dong=()):
    """Ghi CAP_NHAT_THUA.xlsx bằng openpyxl thẳng (không qua luu_cap_nhat để đặt được tên sheet / giá trị ngoài danh mục)."""
    cfg.BAN_DO_CAP_NHAT.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = ten_sheet
    ws.append(BD.CAP_NHAT_COT)
    for d in dong:
        ws.append(list(d))
    wb.save(cfg.BAN_DO_CAP_NHAT)


def _to_81(cfg):
    tm = cfg.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0)])), encoding='utf-8')
    return tm


def _bao_cao_gia(cfg, tdp='Bích Động'):
    """Trang Báo cáo ngày chế độ máy có dữ liệu: Bước 1 giả cho một TDP + file mẫu (helper của tests/test_bao_cao_ngay.py)."""
    from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], tdp, THUA)
    cfg.BAO_CAO_NGAY_DIR.mkdir(parents=True, exist_ok=True)
    _mau_gia(cfg.BAO_CAO_NGAY_PATH, [tdp, 'Tự'])


# ---------------------------------------------------------------- Bản đồ
def test_t2_204_ban_do_json_to_hong_traceback(dia_ban_tam):
    """T2-204: 81.json hỏng (chép dở, sửa tay) → st.error nêu tờ + cách đọc lại; trang không traceback."""
    tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text('{"to": 81, "thua": [', encoding='utf-8')
    at = _mo('5_ban_do.py')
    assert not at.exception, _loi(at)
    assert any('81' in e.value and 'không đọc được' in e.value and 'Đọc lại' in e.value for e in at.error), [e.value for e in at.error]


def test_t2_205_ban_do_cap_nhat_thieu_sheet_traceback(dia_ban_tam):
    """T2-205: CAP_NHAT_THUA.xlsx bị đổi tên sheet 'CAP NHAT' → st.error nêu file và sheet bắt buộc, không traceback KeyError."""
    _to_81(dia_ban_tam)
    _cap_nhat_xlsx(dia_ban_tam, 'Sheet1')
    at = _mo('5_ban_do.py')
    assert not at.exception, _loi(at)
    assert any('CAP NHAT' in e.value and 'CAP_NHAT_THUA.xlsx' in e.value for e in at.error), [e.value for e in at.error]


def test_t2_205_control_dropdown_ngoai_danh_muc_khong_vo_trang(dia_ban_tam):
    """Control (xanh trước và sau): file đúng tên sheet nhưng giá trị gõ tay ngoài danh mục → thẻ thửa mở, ô trống + ⚠ 'ngoài danh mục'."""
    _to_81(dia_ban_tam)
    _cap_nhat_xlsx(dia_ban_tam, BD.CAP_NHAT_SHEET, [['81_1', '81', '1', 'Anh A', 'Đã XM', 'Chưa cấp', '', '', '2026-10-28 08:00:00']])
    at = _mo('5_ban_do.py', to_truoc='81', thua_truoc={'to': 81, 'ma_to_thua': '81_1'})
    assert not at.exception, _loi(at)
    assert any('ngoài danh mục' in w.value and 'Đã XM' in w.value for w in at.warning), [w.value for w in at.warning]
    assert next(s for s in at.selectbox if s.label == 'Xác minh chủ').value == ''


# ---------------------------------------------------------------- Báo cáo ngày
def test_t2_205b_bao_cao_ngay_cap_nhat_thieu_sheet_traceback(dia_ban_tam):
    """T2-205b: khối 'Số liệu hiện tại' đi qua ban_do.nap_cap_nhat; LOI ở chế độ máy là (ValueError,) → nay bắt được, st.error
    'Không tính được: …' nêu sheet thiếu."""
    _bao_cao_gia(dia_ban_tam)
    _cap_nhat_xlsx(dia_ban_tam, 'Sheet1')
    at = _mo('7_bao_cao_ngay.py')
    assert not at.exception, _loi(at)
    assert any(e.value.startswith('Không tính được') and 'CAP NHAT' in e.value for e in at.error), [e.value for e in at.error]


def test_t2_207_bao_cao_ngay_json_hong_bao_sai_nguyen_nhan(dia_ban_tam):
    """T2-207: bao_cao_ngay.json hỏng → st.warning nêu file, không nói 'Chưa cập nhật lần nào' (file báo cáo đã có dòng hôm nay)."""
    import bao_cao_ngay as BCN
    _bao_cao_gia(dia_ban_tam)
    (dia_ban_tam.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT).write_text('{"phien_ban": 1, "luc": "2026-10-29T08:0', encoding='utf-8')
    at = _mo('7_bao_cao_ngay.py')
    assert not at.exception, _loi(at)
    assert any(BCN.TEN_TOM_TAT in w.value and 'Cập nhật hôm nay' in w.value for w in at.warning), \
        {'info': [i.value for i in at.info], 'warning': [w.value for w in at.warning]}
    assert not any('Chưa cập nhật lần nào' in i.value for i in at.info)


def test_t2_302_bao_cao_ngay_json_hong_bao_chua_cap_nhat_lan_nao(dia_ban_tam):
    """T2-302: file báo cáo mẫu trắng + bao_cao_ngay.json cụt → có câu nêu 'bao_cao_ngay.json', không 'Chưa cập nhật lần nào'."""
    from core import paths
    BC = paths.load_script('bao_cao_ngay.py')
    ng = BC.NguonMay(dia_ban_tam.DIA_BAN)
    ng.tep.parent.mkdir(parents=True, exist_ok=True)
    openpyxl.Workbook().save(ng.tep)
    (ng.tep.parent / BC.TEN_TOM_TAT).write_text('{"luc": "2026-10-29T08:00", "ngay": ', encoding='utf-8')
    at = _mo('7_bao_cao_ngay.py')
    assert not at.exception, _loi(at)
    bao = [x.value for x in list(at.error) + list(at.warning)]
    assert any(BC.TEN_TOM_TAT in v for v in bao), bao
    assert not any('Chưa cập nhật lần nào' in i.value for i in at.info), [i.value for i in at.info]


def test_t2_207_chua_co_json_van_bao_chua_cap_nhat(dia_ban_tam):
    """Chưa có bao_cao_ngay.json (chưa cập nhật lần nào) → vẫn câu cũ, không cảnh báo file hỏng."""
    import bao_cao_ngay as BCN
    _bao_cao_gia(dia_ban_tam)
    at = _mo('7_bao_cao_ngay.py')
    assert not at.exception, _loi(at)
    assert any('Chưa cập nhật lần nào' in i.value for i in at.info)
    assert not any(BCN.TEN_TOM_TAT in w.value for w in at.warning)


def test_t2_207_control_bao_cao_ngay_ma_thoat_loi_cong_thuc_va_dung(dia_ban_tam, monkeypatch):
    """Control (xanh trước và sau): json hợp lệ có 'tinh_lai.loi' → st.error 'Công thức lỗi…'; mã thoát ≠ 0 → ⚠ 'dừng / có lỗi'."""
    import bao_cao_ngay as BCN
    from core.runner import get_runner
    _bao_cao_gia(dia_ban_tam)
    tt = {'phien_ban': 1, 'luc': '2026-10-29T08:00:00', 'ngay': '2026-10-29', 'may': 'MAY_T2', 'email': '', 'tdp': {}, 'bo_qua': [],
          'canh_bao': [], 'tinh_lai': {'engine': 'soffice', 'loi': ['#REF! ở B4'], 'tong': {}}}
    (dia_ban_tam.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT).write_text(json.dumps(tt, ensure_ascii=False), encoding='utf-8')
    r = get_runner()
    s = {'running': False, 'label': 'Báo cáo ngày', 'argv': ['bao_cao_ngay.py'], 'elapsed': '0 phút 3 giây', 'returncode': 1, 'log_file': ''}
    monkeypatch.setattr(r, 'status', lambda: dict(s))
    monkeypatch.setattr(r, 'tail', lambda n=400: '✗ lỗi')
    monkeypatch.setattr(r, 'finished_count', lambda: 0)
    at = _mo('7_bao_cao_ngay.py')
    assert not at.exception, _loi(at)
    assert any('dừng / có lỗi' in w.value and 'mã thoát 1' in w.value for w in at.warning), [w.value for w in at.warning]
    assert any(e.value.startswith('Công thức lỗi sau khi điền: #REF! ở B4') for e in at.error), [e.value for e in at.error]
