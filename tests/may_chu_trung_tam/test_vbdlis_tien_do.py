"""Tiến độ VBDLIS theo TB phía máy chủ (Giai đoạn 4 phần server, 20/12/2026): bảng `vbdlis_tien_do` (migration sqlx 0011) +
POST/GET /api/v1/dia-ban/{id}/vbdlis/tien-do. Chỉ số TB / số biên nhận / trạng thái / giờ — không tên, không CCCD.
Tuyến Python trước, chưa có bản Rust, chưa bật gì trên production; extension tự đẩy vẫn chờ chốt xác thực máy thợ (Giai đoạn 3)."""

import pytest

from trung_tam import mo_hinh as M

URL = '/api/v1/quan-tri-dia-ban'
GIO = '2026-12-20T08:00:00+07:00'
GIO_MOI = '2026-12-20T09:00:00+07:00'
GIO_CU = '2026-12-20T07:00:00+07:00'


@pytest.fixture
def qt(vao):
    return vao('qt@gmail.com', vai='admin')


def _tao_xa(kh, h, ma_xa='07519'):
    r = kh.post(f'{URL}/tinh', headers=h, json={'ten': 'Thử Nghiệm', 'cap': 'Tỉnh'})
    assert r.status_code == 200, r.text
    r = kh.post(f'{URL}/tao', headers=h, json={'tinh_ma': r.json()['ma'], 'phuong': 'Quế Thử', 'ma_xa': ma_xa})
    assert r.status_code == 200, r.text
    return r.json()['dia_ban']


def _duong(phien, ma):
    return f"/api/v1/dia-ban/{phien.query(M.DiaBan).filter_by(ma=ma).one().id}/vbdlis/tien-do"


def _ban(tb, trang_thai='chua', luc=GIO, **kw):
    return {'tb': tb, 'trang_thai': trang_thai, 'cap_nhat_luc': luc, **kw}


def test_day_va_doc_tien_do(may_khach, qt, phien):
    duong = _duong(phien, _tao_xa(may_khach, qt))
    r = may_khach.post(duong, headers=qt, json={'dot': 'dot-1', 'ban_ghi': [
        _ban('10', 'xong', gio_tiep_nhan=GIO, gio_tra=GIO_MOI, so_bien_nhan='KH2959.07519.1.2'),
        _ban('2', 'tn', gio_tiep_nhan=GIO),
        _ban('3', 'hoan'),
    ]})
    assert r.status_code == 200, r.text
    assert r.json()['ghi'] == 3 and r.json()['bo_qua'] == 0
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert r.status_code == 200, r.text
    than = r.json()
    assert than['dem'] == {'chua': 0, 'tn': 1, 'xong': 1, 'hoan': 1}
    assert [b['tb'] for b in than['ban_ghi']] == ['2', '3', '10']          # xếp theo số TB
    xong = than['ban_ghi'][2]
    assert xong['so_bien_nhan'] == 'KH2959.07519.1.2' and xong['nguon'] == 'extension'
    assert xong['gio_tra'].startswith('2026-12-20T09:00:00')
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1', 'trang_thai': 'tn'})
    assert [b['tb'] for b in r.json()['ban_ghi']] == ['2']
    assert r.json()['dem']['xong'] == 1                                    # đếm cả đợt, không theo bộ lọc
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-khac'})
    assert r.json()['ban_ghi'] == [] and r.json()['dem'] == {'chua': 0, 'tn': 0, 'xong': 0, 'hoan': 0}


def test_chi_ban_moi_hon_moi_de(may_khach, qt, phien):
    duong = _duong(phien, _tao_xa(may_khach, qt))
    day = lambda ban: may_khach.post(duong, headers=qt, json={'dot': 'dot-1', 'ban_ghi': ban}).json()   # noqa: E731
    assert day([_ban('1', 'xong', GIO)])['ghi'] == 1
    assert day([_ban('1', 'xong', GIO)]) == {'ok': True, 'dia_ban_id': int(duong.split('/')[4]), 'dot': 'dot-1',
                                             'ghi': 0, 'bo_qua': 1}         # đẩy lại cùng file: không trùng
    assert day([_ban('1', 'chua', GIO_CU)])['bo_qua'] == 1                 # file cũ hơn: không kéo lùi
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert r.json()['ban_ghi'][0]['trang_thai'] == 'xong'
    assert day([_ban('1', 'hoan', GIO_MOI)])['ghi'] == 1                   # mới hơn thì đè
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert r.json()['ban_ghi'][0]['trang_thai'] == 'hoan'
    # TB trùng trong cùng một lượt: bản mới nhất thắng, ghi một lần
    assert day([_ban('2', 'chua', GIO), _ban('2', 'tn', GIO_MOI)])['ghi'] == 1
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert [b['trang_thai'] for b in r.json()['ban_ghi'] if b['tb'] == '2'] == ['tn']


def test_chan_du_lieu_ca_nhan_va_dau_vao_sai(may_khach, qt, phien):
    duong = _duong(phien, _tao_xa(may_khach, qt))
    day = lambda than: may_khach.post(duong, headers=qt, json=than).status_code   # noqa: E731
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', ho_ten='Người Thử')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', cccd='001234567890')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', ly_do_tam_hoan='chữ tự do')]}) == 422
    assert day({'dot': 'Đợt của Người Thử', 'ban_ghi': [_ban('1')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('TB1')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', luc='2026-12-20T08:00:00')]}) == 422   # giờ thiếu múi giờ
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban(str(i)) for i in range(501)]}) == 422       # trần 500 TB/lần
    assert day({'dot': 'dot-1', 'ban_ghi': []}) == 422
    phien.expire_all()
    assert phien.query(M.VbdlisTienDo).count() == 0                          # sai thì không ghi gì
    cot = set(M.VbdlisTienDo.__table__.columns.keys())
    assert not cot & {'ten', 'ho_ten', 'cccd', 'so_giay_to', 'dia_chi', 'ngay_sinh', 'ly_do_tam_hoan', 'can_xem'}


def test_quyen_xem_sua(may_khach, qt, vao, phien):
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.DiaBan).filter_by(ma=ma).one()
    duong = f'/api/v1/dia-ban/{db.id}/vbdlis/tien-do'
    than = {'dot': 'dot-1', 'ban_ghi': [_ban('1')]}
    assert may_khach.post(duong, json=than).status_code == 401
    assert may_khach.get(duong, params={'dot': 'dot-1'}).status_code == 401
    ngoai = vao('ngoai@gmail.com')
    assert may_khach.post(duong, headers=ngoai, json=than).status_code == 403
    assert may_khach.get(duong, headers=ngoai, params={'dot': 'dot-1'}).status_code == 403
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    assert may_khach.get(duong, headers=xem, params={'dot': 'dot-1'}).status_code == 200
    assert may_khach.post(duong, headers=xem, json=than).status_code == 403
    sua = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(duong, headers=sua, json=than).status_code == 200


def test_dia_ban_khong_co_404(may_khach, qt):
    duong = '/api/v1/dia-ban/999999/vbdlis/tien-do'
    assert may_khach.get(duong, headers=qt, params={'dot': 'dot-1'}).status_code == 404
    assert may_khach.post(duong, headers=qt, json={'dot': 'dot-1', 'ban_ghi': [_ban('1')]}).status_code == 404
