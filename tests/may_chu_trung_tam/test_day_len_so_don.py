"""Đẩy sổ đơn của trang Nhập đơn trên máy quản trị lên máy chủ trung tâm (day_len.day_so_don + PUT /api/v1/nhap/dia-ban/{id}/don,
18/11/2026 — người dùng: "tôi đẩy data từ local lên này, trên web không thấy hiển thị theo ngày xử lý hồ sơ"): cột Theo ngày của bản web
có đủ ngày như trên máy, giữ giờ lưu / ký bù / trạng thái, mở / in được; đẩy lại không trùng; sửa ở một phía / cả hai phía; mã trùng."""

from datetime import datetime

import pytest
from sqlalchemy import func, select

from trung_tam import day_len
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS

from .test_day_len import MA_DB, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_ho_so import _pdf

O_NHAP = {'ho_ten': 'Nguyễn Văn Giả', 'to': '5', 'thua': '12'}


@pytest.fixture
def so(goc):  # noqa: F811
    """Sổ đơn trên máy: A (11/11, Thôn A, đã ghi vào phiên ddk, đủ GCN + GT + chữ ký, ký bù), B (12/11, Thôn B, chưa vào phiên, chỉ
    GCN), C (12/11, đã xóa)."""
    cfg = SS.error()[0]
    from core import so_don as SD
    from ocr import ingest
    dd = cfg.paths(goc, MA_DB)
    s = SD.SavedFormStore(dd['FORM_ENTRY_DIR'])

    def don(ma, thon, luc, phien='', gt=False, anh=None):
        tm = cfg.dkdd_source_folder(thon, dd['INPUT_SIGNED_FORMS']) / ingest.dossier_folder_name(ma)
        _pdf(tm / f'{ma} - GCN.pdf', 2)
        if gt:
            _pdf(tm / f'{ma} - GT.pdf', 1, mau='gray')
        return s.create({'ma': ma, 'thon': thon, 'mau': 'dat_o', 'ho_ten': O_NHAP['ho_ten'], 'thua': [{'to': '5', 'thua': '12'}],
                      'du_lieu': {'ho_ten': O_NHAP['ho_ten'], 'to': '5', 'thua': '12'}, 'form': O_NHAP, 'cccd': {}, 'duong_dan': '',
                      'phien': phien}, anh, moment=luc)

    a = don('CL 000111', 'Thôn A', datetime(2026, 11, 11, 9, 5), phien='ddk_thon_a', gt=True,
            anh={'chu_ky': b'\x89PNG chu ky', 'truoc': b'\xff\xd8\xff truoc', 'sau': b'\xff\xd8\xff sau'})
    s.update(a['id'], {}, 'ky_bu', {'ma': a['ma']}, moment=datetime(2026, 11, 13, 15, 0))
    b = don('CL 000222', 'Thôn B', datetime(2026, 11, 12, 10, 30))
    c = don('CL 000333', 'Thôn B', datetime(2026, 11, 12, 11, 0))
    s.update(c['id'], {'trang_thai': SD.DELETED}, 'xoa')
    return s, dd, {'a': a['id'], 'b': b['id'], 'c': c['id']}


def _day(may_khach, h, goc, **kw):  # noqa: F811
    da_in = []
    hong = day_len.push(_gui(may_khach, h), goc, MA_DB, in_ra=da_in.append, map=False, **kw)
    return [c for m, c in hong if m.startswith('sổ đơn')], da_in


def test_day_so_don_len_cot_theo_ngay_cua_ban_web(phien, may_khach, vao, goc, kho, so):  # noqa: F811
    s, dd, id_ = so
    admin = vao('admin@gmail.com', 'admin')
    hong, da_in = _day(may_khach, admin, goc)
    assert hong == [], da_in
    assert any('sổ đơn (trang Nhập đơn): 3 đơn trên máy này — thêm 2, cập nhật 0, hủy 0, không đổi 0, bỏ qua 1' in x and 'tải 6 tệp' in x
               for x in da_in), da_in
    db = phien.execute(select(M.Locality)).scalar_one()
    url = f'/api/v1/dia-ban/{db.id}/don'

    ds = may_khach.get(url, headers=admin, params={'ngay': '2026-11-11'}).json()
    ngay = {x['ngay']: x['so'] for x in ds['cac_ngay']}
    assert ngay['2026-11-11'] == 1 and ngay['2026-11-12'] == 1                  # ngày lưu trên máy giữ nguyên
    (a,) = ds['ds']
    assert (a['ma'], a['thon'], a['trang_thai'], a['nguon'], a['gio']) == ('CL 000111', 'Thôn A', 'da_chuyen', 'may_tinh', '09:05')
    assert a['co_gt'] and a['co_chu_ky'] and a['nguoi_lam'] == 'Máy quản trị'
    assert datetime.fromisoformat(a['ky_bu_luc']) == datetime(2026, 11, 13, 15, 0, tzinfo=SS.VN_TIME)      # giờ ký bù trên máy (giờ VN)
    assert a['ma_khach'] == f'may_quan_tri:{id_["a"]}' and a['chuyen']['phien'] == 'ddk_thon_a'
    assert {'id': 0, 'ten': 'Máy quản trị', 'so': 1} in ds['nguoi_lam']
    assert [x['ma'] for x in may_khach.get(url, headers=admin, params={'ngay': '2026-11-12', 'nguoi': 0}).json()['ds']] == ['CL 000222']
    assert may_khach.get(url, headers=admin, params={'ngay': '2026-11-12', 'nguoi': 999}).json()['ds'] == []
    # mở đơn: form như bản web lưu (thân đã dựng, ô nhập, ngày in trên đơn); tệp tải được; In cả ngày ghép được PDF
    mot = may_khach.get(f'/api/v1/don/{a["id"]}', headers=admin).json()
    assert mot['form']['o_nhap'] == O_NHAP and mot['form']['than']['mau'] == 'dat_o' and mot['form']['ngay_don'] == '2026-11-11'
    assert may_khach.get(f'/api/v1/don/{a["id"]}/tep/chu_ky', headers=admin).content == b'\x89PNG chu ky'
    r = may_khach.get(f'{url}/in', headers=admin, params={'ngay': '2026-11-11'})
    assert r.status_code == 200 and r.content[:4] == b'%PDF' and r.headers['x-banin-thieu'] == '0'
    # đơn chưa vào phiên trên máy (da_luu): nạp vào form của bản web để sửa được
    b = may_khach.get(url, headers=admin, params={'ngay': '2026-11-12'}).json()['ds'][0]
    assert b['trang_thai'] == 'da_luu' and not b['co_gt'] and not b['co_chu_ky']
    mo = may_khach.post(f'/api/v1/dia-ban/{db.id}/nhap-don/mo-da-luu', headers=admin, json={'id': str(b['id'])})
    assert mo.status_code == 200 and mo.json()['form'] == O_NHAP and mo.json()['ma_khach'] == f'may_quan_tri:{id_["b"]}', mo.text
    # cùng địa bàn thấy / mở đơn của máy quản trị (24/11/2026 — xem và sửa đơn của nhau), hủy chỉ quản trị viên
    nv = vao('nv@gmail.com', 'nhan_vien', quyen={db.id: 'sua'})
    (a_nv,) = may_khach.get(url, headers=nv, params={'ngay': '2026-11-11'}).json()['ds']
    assert (a_nv['ma'], a_nv['nguoi_lam'], a_nv['xoa_duoc']) == ('CL 000111', 'Máy quản trị', False)
    assert may_khach.get(f'/api/v1/don/{a["id"]}', headers=nv).status_code == 200

    # đẩy lại không đổi gì: không tạo trùng, không tải lại tệp
    hong, da_in = _day(may_khach, admin, goc)
    assert hong == [] and any('thêm 0, cập nhật 0, hủy 0, không đổi 2, bỏ qua 1' in x and 'tải 0 tệp' in x for x in da_in), da_in
    assert phien.execute(select(func.count()).select_from(M.RegistrationForm)).scalar() == 2
    # sửa trên máy → cập nhật; xóa trên máy → hủy trên máy chủ (nội dung + tệp giữ)
    s.update(id_['b'], {'ho_ten': 'Trần Thị Sửa', 'form': {**O_NHAP, 'ho_ten': 'Trần Thị Sửa'}}, 'sua')
    s.update(id_['a'], {'trang_thai': 'da_xoa'}, 'xoa')
    hong, da_in = _day(may_khach, admin, goc)
    assert hong == [] and any('thêm 0, cập nhật 1, hủy 1, không đổi 0' in x for x in da_in), da_in
    phien.expire_all()
    dk = {d.ma: d for d in phien.execute(select(M.RegistrationForm)).scalars()}
    assert dk['CL 000222'].ho_ten == 'Trần Thị Sửa' and dk['CL 000222'].form['o_nhap']['ho_ten'] == 'Trần Thị Sửa'
    assert dk['CL 000111'].trang_thai == 'huy' and dk['CL 000111'].tep_don_id is not None
    assert phien.execute(select(func.count()).where(M.AuditLog.hanh_dong == 'day_len', M.AuditLog.doi_tuong == 'don_dkdd')).scalar() == 4


def test_sua_tren_ban_web_khong_bi_luot_day_ghi_de(phien, may_khach, vao, goc, kho, so):  # noqa: F811
    """Đơn chỉ đổi trên máy chủ (hủy ở bản web) → lượt đẩy sau giữ bản máy chủ, không báo; đổi cả hai phía → ✗, --ghi-de-so-don thay."""
    s, dd, id_ = so
    admin = vao('admin@gmail.com', 'admin')
    assert _day(may_khach, admin, goc)[0] == []
    d = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == 'CL 000222')).scalar_one()
    assert may_khach.delete(f'/api/v1/don/{d.id}', headers=admin, params={'phien_ban': d.phien_ban}).status_code == 200
    hong, da_in = _day(may_khach, admin, goc)
    assert hong == [] and any('không đổi 2' in x for x in da_in), da_in
    phien.expire_all()
    assert phien.get(M.RegistrationForm, d.id).trang_thai == 'huy'
    # người khác chỉ XEM tệp đơn sau lần sửa (nhật ký xem_giay_to, BM-7): câu báo vẫn ghi người sửa thật
    xem = vao('xem@gmail.com', 'nhan_vien', quyen={d.dia_ban_id: 'xem'})
    assert may_khach.get(f'/api/v1/don/{d.id}/tep/don', headers=xem).status_code == 200
    s.update(id_['b'], {'ho_ten': 'Trần Thị Sửa'}, 'sua')
    hong, da_in = _day(may_khach, admin, goc)
    assert len(hong) == 1 and 'CL 000222' in hong[0] and 'admin@gmail.com' in hong[0] and '--ghi-de-so-don' in hong[0], da_in
    assert 'xem@gmail.com' not in hong[0]
    phien.expire_all()
    assert phien.get(M.RegistrationForm, d.id).trang_thai == 'huy'
    hong, da_in = _day(may_khach, admin, goc, overwrite_number_form=True)
    assert hong == [] and any('cập nhật 1' in x for x in da_in), da_in
    phien.expire_all()
    assert (phien.get(M.RegistrationForm, d.id).trang_thai, phien.get(M.RegistrationForm, d.id).ho_ten) == ('da_luu', 'Trần Thị Sửa')


def test_ma_trung_don_tren_may_chu_va_thon_la_bao_khong_gop(phien, may_khach, vao, goc, kho, so):  # noqa: F811
    s, dd, id_ = so
    admin = vao('admin@gmail.com', 'admin')
    _day(may_khach, admin, goc, overwrite_number_form=False)
    db = phien.execute(select(M.Locality)).scalar_one()
    # một đơn điện thoại gửi lên máy chủ mã CL 000444, rồi máy quản trị cũng lưu đơn mã đó; thêm một đơn thôn máy chủ không có
    r =may_khach.post(f'/api/v1/dia-ban/{db.id}/don', headers=admin, json={'ma_khach': 'app-don-9', 'ma': 'CL 000444', 'thon': 'Thôn A',
                                                                           'nguon': 'dien_thoai', 'form': {}})
    assert r.status_code == 201, r.text
    from core import so_don as SD
    SD.SavedFormStore(dd['FORM_ENTRY_DIR']).create({'ma': 'CL 000444', 'thon': 'Thôn A', 'mau': 'dat_o', 'thua': [], 'phien': ''}, moment=datetime(2026, 11, 14, 8))
    SD.SavedFormStore(dd['FORM_ENTRY_DIR']).create({'ma': 'CL 000555', 'thon': 'Thôn Lạ', 'mau': 'dat_o', 'thua': [], 'phien': ''}, moment=datetime(2026, 11, 14, 9))
    hong, da_in = _day(may_khach, admin, goc)
    assert len(hong) == 2, da_in
    assert 'mã CL 000444 đã có đơn điện thoại gửi trên máy chủ' in hong[0] and 'không gộp' in hong[0]
    assert 'CL 000555' in hong[1] and 'Thôn Lạ' in hong[1]
    assert phien.execute(select(func.count()).where(M.RegistrationForm.ma == 'CL 000444')).scalar() == 1


def test_tuyen_nhap_don_chi_quan_tri_vien_va_thieu_tep(phien, may_khach, vao, kho, goc):  # noqa: F811
    admin = vao('admin@gmail.com', 'admin')
    _day(may_khach, admin, goc)
    db = phien.execute(select(M.Locality)).scalar_one()
    mot = {'id': '20261111_090000_abcd', 'rev': 1, 'ngay_luu': '2026-11-11', 'tao_luc': '2026-11-11T09:00:00', 'ma': 'CL 1', 'thon': 'Thôn A',
           'trang_thai': 'da_luu', 'tep': {'don': 'a' * 64}}
    nv = vao('nv@gmail.com', 'nhan_vien', quyen={db.id: 'sua'})
    assert may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/don', headers=nv, json={'don': [mot]}).status_code == 403
    r = may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/don', headers=admin, json={'don': [mot]})
    assert r.status_code == 409 and r.json()['ma'] == 'thieu_tep' and r.json()['thieu'] == ['a' * 64]
    r = may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/don', headers=admin, json={'don': [{**mot, 'id': '../x'}]})
    assert r.status_code == 422
    assert phien.execute(select(func.count()).select_from(M.RegistrationForm)).scalar() == 0
