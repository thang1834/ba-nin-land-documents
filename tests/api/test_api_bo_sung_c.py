"""Bổ sung tầng API thay các test AppTest/Streamlit nhóm C (đối chiếu "d_doi_chieu_apptest_C", mục CAN_TEST_API_MOI N1–N10): trang Bản đồ
(gợi ý bộ, lỗi ghi nhật ký quy chủ, nhật ký hỏng, câu MicroStation đang mở), Báo cáo ngày (kiểu ngày giờ). Dữ liệu giả, không PII; không chạy MicroStation /
script đọc bản đồ thật (việc là script giả của kich_ban, COM giả)."""

import re
import sys
import time
from datetime import date
from types import ModuleType

import pytest

import config
import quy_chu as QC
from test_api_ban_do import hai_bo, xep  # noqa: F401 — fixture hai_bo, xep

URL = '/api/ban-do'
QL = '/api/quan-tri-ban-do'        # quản lý bản đồ (bộ, .dgn, đọc): mục Bộ bản đồ của trang Quản trị từ 13/11/2026


def _cho_xong(dv, giay=10):
    for _ in range(int(giay * 10)):
        if not dv.viec.dang_chay():
            return True
        time.sleep(0.1)
    return not dv.viec.dang_chay()


# ================================================================================================ N1 — gợi ý bộ kế tiếp
@pytest.mark.ngoai_goi
def test_goi_y_bo_ke_tiep_tao_hai_bo_lien_tiep(dia_ban_tam, may):
    """Thay test_rs_ban_do.py::TestC4bBanDo::test_t6_302_t6_303_tao_hai_bo_lien_tiep_mot_tab: địa bàn mới tạo bộ theo gợi ý hai lần —
    lần hai gợi ý màu thứ hai, hai bộ khác màu. 13/11/2026 (người dùng: "chúng ta không có bộ trước quy hoạch, sau quy hoạch"): địa bàn
    không khai xã cũ thì KHÔNG gợi ý tên; bộ tạo đầu tiên là bộ chính, bộ tạo sau không giành. Không truyền màu → màu theo số bộ đã có."""
    for i, ten in enumerate(('Cẩm Lý', 'Vũ Xá')):
        g = may.get(f'{URL}/tong-quan').json()['goi_y_bo']
        assert g == {'ten': '', 'mau': config.BAN_DO_BO_MAU[i]}, (i, g)
        r = may.post(f'{QL}/bo', json={**g, 'ten': ten})
        assert r.status_code == 200 and not r.json().get('loi'), r.text
    bo = config.doc_bo_ban_do()
    assert list(bo['bo']) == ['cam_ly', 'vu_xa'] and bo['chinh'] == 'cam_ly'
    assert bo['bo']['vu_xa']['mau'] == config.BAN_DO_BO_MAU[1] != bo['bo']['cam_ly']['mau']
    assert may.get(f'{URL}/tong-quan').json()['bo']['chinh'] == 'cam_ly'
    r = may.post(f'{QL}/bo', json={'ten': 'Bộ ba'})
    assert r.status_code == 200 and not r.json().get('loi')
    n = len(config.BAN_DO_BO_MAU)
    assert config.doc_bo_ban_do()['bo'][r.json()['ma']]['mau'] == config.BAN_DO_BO_MAU[2 % n]


# ================================================================================================ N2 — lỗi ghi nhật ký quy chủ
def _nem(loi):
    def nem(*a, **k):
        raise loi
    return nem


def test_quy_chu_may_loi_ghi_nhat_ky_bao_ro_khong_traceback(hai_bo, may, xep, monkeypatch):
    """Thay test_rs_ban_do.py::TestC1bCapNhatThua::test_t1_302_trang_ban_do_bat_loi_ghi_khac (T1-302 / T4-104): tự lưu ô chủ mà ghi
    nhật ký quy chủ lỗi khác PermissionError (FileNotFoundError của file tạm) → 422 khong_ghi_duoc, câu tiếng Việt "giá trị vẫn còn trong
    ô", không tên lớp lỗi / traceback, không xếp ghi nền. Control: PermissionError → 423 file_dang_mo "đang mở trong Excel"."""
    goc = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_2'}).json()['o']
    than = {'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'Chủ Giả'}, 'goc': goc}
    monkeypatch.setattr(QC, 'ghi_nhat_ky', _nem(FileNotFoundError(2, 'không thấy file tạm')))
    r = may.put(f'{URL}/quy-chu', json=than)
    d = r.json()
    assert r.status_code == 422 and d['ma'] == 'khong_ghi_duoc', r.text
    assert d['loi'].startswith('Không ghi được nhật ký quy chủ') and 'giá trị vẫn còn trong ô' in d['loi']
    assert 'FileNotFoundError' not in d['loi'] and 'Traceback' not in d['loi'] and 'Errno' not in d['loi'], d['loi']
    assert xep == [] and not hai_bo.BAN_DO_NHAT_KY.exists()
    monkeypatch.setattr(QC, 'ghi_nhat_ky', _nem(PermissionError(13, 'đang dùng')))
    r = may.put(f'{URL}/quy-chu', json=than)
    assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo' and 'đang mở trong Excel' in r.json()['loi']
    assert xep == [] and not hai_bo.BAN_DO_NHAT_KY.exists()


# ================================================================================================ N6 — nhật ký quy chủ không phải Excel
@pytest.mark.ngoai_goi
def test_nhat_ky_khong_phai_excel_bao_ro_tab_quan_ly_van_dung(hai_bo, may):
    """Thay phần "file hỏng" của test_rs_ban_do.py::TestC2cBanDoBaoCaoNgay::test_t2_205_ban_do_nhat_ky_quy_chu_hong_traceback (T2-205):
    nhat_ky_quy_chu.xlsx không phải Excel → tab Bản đồ báo câu nêu file (không BadZipFile / traceback), tab Quản lý bản đồ vẫn dùng."""
    hai_bo.BAN_DO_NHAT_KY.parent.mkdir(parents=True, exist_ok=True)
    hai_bo.BAN_DO_NHAT_KY.write_bytes(b'khong phai excel')
    r = may.get(f'{URL}/to', params={'so_to': '81'})
    assert r.status_code == 422, r.text
    loi = r.json()['loi']
    assert loi.startswith('Không đọc được nhật ký quy chủ') and 'nhat_ky_quy_chu.xlsx hỏng' in loi, loi
    assert 'Traceback' not in loi and 'zipfile' not in loi and 'BadZipFile:' not in loi, loi     # câu lõi (quy_chu.doc_nhat_ky), không traceback
    assert may.get(f'{QL}/bo/file', params={'ma': 'sau_quy_hoach'}).status_code == 200


# ================================================================================================ N8 — câu MicroStation đang mở
def _cau_microstation_dang_mo(monkeypatch):
    """Câu thật của doc_dgn.MicroStationDangMo: COM giả bám vào ustation.exe đang chạy (không sinh tiến trình mới)."""
    from ban_do import doc_dgn
    goi = ModuleType('win32com')
    goi.client = ModuleType('win32com.client')
    goi.client.DispatchEx = lambda ten: object()
    monkeypatch.setitem(sys.modules, 'win32com', goi)
    monkeypatch.setitem(sys.modules, 'win32com.client', goi.client)
    monkeypatch.setattr(doc_dgn, 'co_the_doc', lambda: (True, ''))
    monkeypatch.setattr(doc_dgn, '_pid_ustation', lambda: {7004})
    with pytest.raises(doc_dgn.MicroStationDangMo) as e:
        with doc_dgn.PhienMicroStation(log=lambda *a: None):
            pass
    return str(e.value)


def _doc_xong_voi_loi(dv, kich_ban, may, dong_loi):
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    ma = (f'print("GIAI ĐOẠN 1: đọc 1 file")\nprint("[1/1] [DC82.dgn] tờ 82")\nprint({dong_loi!r})\n'
          'print("XONG: 0 tờ, 1 lỗi")\nraise SystemExit(1)\n')
    dv.viec.chay(LOAI_DOC, NHAN_DOC, kich_ban('doc.py', ma), [], dia_ban='t/p',
                 du_lieu={'bo': 'sau_quy_hoach', 'file': None, 'to_du_kien': []})
    assert _cho_xong(dv)
    d = may.get(f'{QL}/doc').json()
    assert d['tinh_trang'] == 'xong' and len(d['loi']) == 1, d
    return d['loi'][0]


@pytest.mark.ngoai_goi
def test_ket_qua_doc_hien_du_cau_microstation_dang_mo(hai_bo, may, dv, kich_ban, monkeypatch):
    """Thay test_rs_microstation.py::TestC5fMicrostation::test_t9_901b_trang_ban_do_hien_du_cau_microstation và
    test_control_t9_901b_luot_doc_loi_khac_khong_hien_cau_microstation (T9-901b): lượt đọc bị từ chối vì MicroStation đang mở → kết quả
    đọc có trọn câu (cách đóng, ⏹ Dừng, Task Manager), không kèm gợi ý chung "kiểm MicroStation V8i…"; control: lỗi MicroStation khác →
    gợi ý chung, không có câu MicroStation đang mở."""
    cau = _cau_microstation_dang_mo(monkeypatch)
    assert cau.startswith('MicroStation đang mở trên máy này') and 'bấm ⏹ Dừng ở trang Quản trị, mục Bộ bản đồ' in cau
    assert 'tắt ustation.exe trong Task Manager' in cau
    loi = _doc_xong_voi_loi(dv, kich_ban, may, f'  ✗ {cau}')
    assert loi['ly_do'] == cau and loi['goi_y'] == '' and loi['ten'].startswith('DC82.dgn'), loi
    loi = _doc_xong_voi_loi(dv, kich_ban, may, '  ✗ MicroStation không mở được DC82.dgn: lỗi giả')
    assert loi['goi_y'].startswith('kiểm MicroStation V8i trên máy này') and 'MicroStation đang mở' not in loi['ly_do'], loi


# ================================================================================================ N9 — Báo cáo ngày: một kiểu ngày
def test_bao_cao_ngay_lan_cap_nhat_kieu_ngay_dd_mm_yyyy(dia_ban_tam, may, monkeypatch):
    """Thay test_rs_cac_buoc.py::TestC4aBaoCaoGio::test_t6_201_bao_cao_ngay_mot_kieu_ngay_tren_trang (T6-201): "File báo cáo … sửa
    <giờ>" và "Lần cập nhật gần nhất: <lúc> — ngày <ngày>" cùng kiểu dd/mm/yyyy (HH:MM), không ISO."""
    import bao_cao_ngay as BCN
    from test_bao_cao_ngay import THUA, _phan_loai_gia, _so_gia, _thon_gia
    cfg = dia_ban_tam
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    _thon_gia(cfg, ['Bích Động', 'Tự'])
    may.post('/api/bao-cao-ngay/tao-file')
    _so_gia(cfg.THEO_DOI_PATH, [('1_1', 'HS1', 'Đã nộp')])
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', 't/p', '--khong-tinh-lai']) == 0
    d = may.get('/api/bao-cao-ngay/trang-thai').json()
    gio = r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}'
    assert re.fullmatch(gio, d['sua_luc']), d['sua_luc']
    tt = d['tom_tat']
    assert re.fullmatch(gio, tt['luc']) and not re.search(r'\d{4}-\d{2}-\d{2}', tt['luc']), tt['luc']
    assert tt['ngay'] == date.today().strftime('%d/%m/%Y')
