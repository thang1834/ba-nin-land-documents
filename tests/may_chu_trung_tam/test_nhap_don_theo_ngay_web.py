"""Cột Theo ngày của trang Nhập đơn trên bản web chỉ có đơn làm ở trang Nhập đơn (bảng don_dkdd — kể cả sổ đơn máy quản trị đẩy lên),
đếm theo ngày lưu (18/11/2026 — người dùng: "phần đơn ocr không đến từ nhap_don thì chỉ hiện ở phiên bên rà soát thôi"): hồ sơ phiên OCR
đơn ddk_<thôn> không hiện, không có mục "Trước 17.11"; day_len không gửi lúc vào phiên. Đơn sổ đơn nhập từ máy khác không ghi giờ đặt
sẵn; Xuất Word đơn đã lưu qua menu chuột phải."""

import json
from datetime import datetime

import pytest
from sqlalchemy import select

from trung_tam import day_len
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS

from .test_day_len import MA_DB, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_ho_so import _pdf

def _phien(db, ten, thon, cac_ma, lan_chay):
    dot = db / 'dot' / ten
    for ma in cac_ma:
        hs = dot / 'ho_so' / ma
        _pdf(hs / f'{ma} - GCN.pdf', 1)
        _pdf(hs / f'{ma} - GT.pdf', 1, mau='gray')
        (hs / f'{ma}.json').write_text(json.dumps({'ma_ho_so': ma, 'don': {'ho_ten': {'value': f'NGƯỜI GIẢ {ma[-3:]}'}, 'thua': [{}, {}]},
                                                   'rows': [{'H': 'KHÁC'}]}, ensure_ascii=False), encoding='utf-8')
    (dot / 'manifest.json').write_text(json.dumps({'don_vi': thon, 'lan_chay': lan_chay}, ensure_ascii=False), encoding='utf-8')


@pytest.fixture
def may(goc):  # noqa: F811
    cfg = SS.error()[0]
    from core import so_don as SD
    dd = cfg.duong_dan(goc, MA_DB)
    db = goc / 'data' / 'tinh_t' / 'xa_p'
    _phien(db, 'ddk_thon_a', 'Thôn A', ['CL 000111', 'CL 000222', 'CL 000333', 'CL 000444'],
           [{'thoi_gian': '2026-11-10T09:30:00', 'ho_so_moi': 1}, {'thoi_gian': '2026-11-17T11:00:00', 'chuyen_tu': 'ddk_cu', 'ho_so_them': 1},
            {'thoi_gian': '2026-11-17T13:00:00', 'ho_so_moi': 2}])
    _phien(db, 'ddk_thon_b', 'Thôn B', ['CL 000555'], [{'thoi_gian': '2026-11-18T08:20:00', 'ho_so_moi': 1}])
    so = SD.SavedFormStore(dd['NHAP_DON_DIR'])
    ban_ghi = {'thon': 'Thôn A', 'mau': 'dat_o', 'ho_ten': 'Người Giả', 'thua': [{'to': '5', 'thua': '12'}], 'du_lieu': {}, 'form': {},
               'cccd': {}, 'duong_dan': '', 'phien': 'ddk_thon_a'}
    that = so.create({**ban_ghi, 'ma': 'CL 000444'}, moment=datetime(2026, 11, 12, 8, 5))
    nhap = so.create({**ban_ghi, 'ma': 'CL 000666', 'nguon_nhap': 'Nhập từ thư mục (đơn dựng ở máy khác)'}, moment=datetime(2026, 11, 11, 12, 0))
    return so, that, nhap


def test_cot_theo_ngay_chi_co_don_nhap_don(phien, may_khach, vao, goc, kho, may):  # noqa: F811
    """Phiên đơn ddk_<thôn> (quét / OCR) đã đẩy lên mà cột Theo ngày chỉ có đơn: ngày + số = đơn đã lưu, không mục "Trước 17.11",
    không khóa ho_so; tìm cũng chỉ đơn; tuyến tệp / form hồ sơ phiên đã bỏ (404)."""
    admin = vao('admin@gmail.com', 'admin')
    hong = day_len.push(_gui(may_khach, admin), goc, MA_DB, sessions=['ddk_thon_a', 'ddk_thon_b'], in_ra=lambda _: None, map=False)
    assert hong == []
    db = phien.execute(select(M.Locality)).scalar_one()
    po = phien.execute(select(M.OcrSession).where(M.OcrSession.ma == 'ddk_thon_a')).scalar_one()
    assert po.vao_phien is None                                              # day_len thôi gửi lúc vào phiên
    assert phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id)).first() is not None
    url = f'/api/v1/dia-ban/{db.id}/don'

    ds = may_khach.get(url, headers=admin).json()
    so = {x['ngay']: x['so'] for x in ds['cac_ngay']}
    assert 'truoc' not in so and so.pop(ds['hom_nay']) == 0
    assert so == {'2026-11-12': 1, '2026-11-11': 1}
    assert [x['ngay'] for x in ds['cac_ngay']] == sorted(so | {ds['hom_nay']: 0}, reverse=True)
    assert 'ho_so' not in ds and 'ho_so' not in ds['tong']
    d12 = may_khach.get(url, headers=admin, params={'ngay': '2026-11-12'}).json()
    assert [x['ma'] for x in d12['ds']] == ['CL 000444'] and d12['tong']['don'] == 1
    # đơn sổ đơn nhập từ máy khác: giờ đặt sẵn 12:00 không hiện; đơn lưu thật giữ giờ
    d11 = may_khach.get(url, headers=admin, params={'ngay': '2026-11-11'}).json()
    assert [(x['ma'], x['gio']) for x in d11['ds']] == [('CL 000666', '')] and d12['ds'][0]['gio'] == '08:05'
    assert may_khach.get(url, headers=admin, params={'ngay': 'truoc'}).status_code == 422

    tim = may_khach.get(f'{url}/tim', headers=admin, params={'tu': 'giả 333'}).json()
    assert tim == {'ds': []}
    hs = phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id)).scalars().first()
    assert may_khach.get(f'/api/v1/ho-so-ddk/{hs.id}/tep/don', headers=admin).status_code == 404
    assert may_khach.get(f'/api/v1/ho-so-ddk/{hs.id}/form', headers=admin).status_code == 404


def test_nhan_gio_dat_san_cap_nhat_khi_day_lai_khong_doi_don(phien, may_khach, vao, goc, kho, may):  # noqa: F811
    """Đơn đã đẩy trước khi day_len biết nhãn giờ: đẩy lại (đơn trên máy không đổi rev) chỉ sửa nhãn, không tính là đổi đơn."""
    so, that, _ = may
    admin = vao('admin@gmail.com', 'admin')
    gui = _gui(may_khach, admin)
    assert day_len.push(gui, goc, MA_DB, in_ra=lambda _: None, map=False) == []
    d = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == 'CL 000444')).scalar_one()
    ban = d.phien_ban
    r = json.loads((so.folder(that['id']) / 'don.json').read_text(encoding='utf-8'))
    r['nguon_nhap'] = 'Nhập từ máy khác'                                     # rev giữ nguyên
    (so.folder(that['id']) / 'don.json').write_text(json.dumps(r, ensure_ascii=False), encoding='utf-8')
    da_in = []
    hong = day_len.push(gui, goc, MA_DB, in_ra=da_in.append, map=False)
    assert [c for m, c in hong if m.startswith('sổ đơn')] == []              # sổ bàn giao / theo dõi đã có: lượt hai từ chối nhập đè, đúng
    assert any('không đổi 2' in x for x in da_in), da_in
    phien.expire_all()
    d = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == 'CL 000444')).scalar_one()
    assert d.phien_ban == ban and d.form['may_quan_tri']['gio_ro'] is False
    db = phien.execute(select(M.Locality)).scalar_one()
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/don', headers=admin, params={'ngay': '2026-11-12'}).json()['ds'][0]['gio'] == ''


def test_xuat_word_don_da_luu_qua_menu_chuot_phai(phien, may_khach, vao, goc, kho, may):  # noqa: F811
    """Menu chuột phải → Xuất Word (.docx) của một đơn đã lưu: máy chủ dựng lại từ form.than (18/11/2026 — nút Xuất file trên hàng nút
    đã bỏ). Đơn của người khác cùng địa bàn xuất được (24/11/2026), khác địa bàn → 403; đơn không có form.than (điện thoại gửi) → 422 khong_co_form."""
    admin = vao('admin@gmail.com', 'admin')
    assert [c for m, c in day_len.push(_gui(may_khach, admin), goc, MA_DB, in_ra=lambda _: None, map=False) if m.startswith('sổ đơn')] == []
    db = phien.execute(select(M.Locality)).scalar_one()
    d = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == 'CL 000444')).scalar_one()
    url = f'/api/v1/dia-ban/{db.id}/nhap-don/da-luu/{d.id}/word'
    r = may_khach.get(url, headers=admin)
    assert r.status_code == 200, r.text
    assert r.content[:2] == b'PK' and '.docx' in r.headers['content-disposition']
    nv = vao('nv@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.get(url, headers=nv).status_code == 200
    assert may_khach.get(url, headers=vao('la@gmail.com')).status_code == 403
    nk = phien.execute(select(M.AuditLog.email, M.AuditLog.sau).where(M.AuditLog.hanh_dong == 'tai_ve', M.AuditLog.doi_tuong_id == str(d.id))).all()
    assert ('nv@gmail.com', {'ma': 'CL 000444', 'tep': 'Word'}) in [tuple(x) for x in nk]           # đơn của người khác: ghi nhật ký
    d.form = {k: v for k, v in d.form.items() if k != 'than'}
    phien.commit()
    r = may_khach.get(url, headers=admin)
    assert r.status_code == 422 and r.json()['ma'] == 'khong_co_form'
