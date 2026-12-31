"""Lịch sử thao tác và Hoàn tác ở trang Tiếp nhận (CN-11 — trung_tam/tiep_nhan_hoan_tac.py, migration c5e1a9d3f7b2): lùi từng thao tác về
đúng trạng thái trước đó (trang, xoay, góc, mã, thôn, đổi loại, xóa / thay trang, Hủy), lịch sử gộp theo lượt, không hoàn tác hồ sơ đã
chuyển / Thu hồi / tạo hồ sơ, có thao tác mới hơn, hồ sơ đổi tiếp sau đó, ảnh trang đã mất, hoàn tác lần Hủy chỉ người gửi. Dữ liệu giả."""

from sqlalchemy import func, select, text

from tests.may_chu_trung_tam.test_tiep_nhan import _du, _jpeg, _tao, _trang, dia_ban, kho, nv  # noqa: F401 (fixture)
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan_hoan_tac as HT


def _hs(kh, h, id_):
    return kh.get(f'/api/v1/tiep-nhan/{id_}', headers=h).json()


def _anh(kh, h, id_):
    """Những gì hoàn tác phải trả lại đúng."""
    d = _hs(kh, h, id_)
    return (d['ma'], d['thon'], d['trang_thai'], d['ma_nguon'], d['can_kiem'],
            sorted((t['id'], t['loai'], t['stt'], t['xoay'], t['goc']) for t in d['trang']))


def _ls(kh, h, id_):
    r = kh.get(f'/api/v1/tiep-nhan/{id_}/lich-su', headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _hoan_tac(kh, h, id_, luot=None):
    return kh.post(f'/api/v1/tiep-nhan/{id_}/hoan-tac', headers=h, json={'luot': luot or _ls(kh, h, id_)['hoan_tac']['luot']})


def test_lui_tung_thao_tac_ve_dung_truoc_do(may_khach, nv, dia_ban):
    hs = _tao(may_khach, nv, dia_ban.id)
    id_, duong = hs['id'], f'/api/v1/tiep-nhan/{hs["id"]}'
    moc = []

    def lam(f):
        moc.append(_anh(may_khach, nv, id_))
        r = f()
        assert r.status_code == 200, r.text
        return r

    g1 = lam(lambda: _trang(may_khach, nv, id_, 'GCN', op='op-g-0001', anh=_jpeg((200, 200, 190)))).json()['trang']
    g2 = lam(lambda: _trang(may_khach, nv, id_, 'GCN', op='op-g-0002', anh=_jpeg((200, 200, 180)))).json()['trang']
    t1 = lam(lambda: _trang(may_khach, nv, id_, 'GT', op='op-t-0001', anh=_jpeg((190, 200, 200)))).json()['trang']
    lam(lambda: may_khach.post(f'{duong}/trang/{g1["id"]}/xoay', headers=nv, json={'do': 90}))
    lam(lambda: may_khach.post(f'{duong}/trang/{g2["id"]}/nan', headers=nv, json={'goc': [[0.1, 0.1], [0.9, 0.1], [0.9, 0.8], [0.1, 0.8]]}))
    lam(lambda: may_khach.put(f'{duong}/ma', headers=nv, json={'ma': 'AB 12345678', 'boi': 'tay'}))
    lam(lambda: may_khach.put(f'{duong}/thon', headers=nv, json={'thon': 'Thôn Hai'}))
    lam(lambda: may_khach.post(f'{duong}/trang/{g1["id"]}/sua', headers=nv, json={'viec': 'doi_loai'}))
    lam(lambda: may_khach.delete(f'{duong}/trang/{t1["id"]}', headers=nv))
    lam(lambda: may_khach.post(f'{duong}/trang', headers=nv, data={'loai': 'GCN', 'thay': str(g2['id']), 'may_tinh': 'true'},
                               files={'anh': ('b.jpg', _jpeg((150, 160, 170)), 'image/jpeg')}))
    ls = _ls(may_khach, nv, id_)
    assert [v['hanh_dong'] for x in ls['thao_tac'] for v in x['viec']][:3] == ['them_trang', 'xoa_trang', 'sua_trang']
    assert ls['hoan_tac']['ten'] == 'Thêm trang' and ls['thao_tac'][0]['hoan_tac_duoc'] and ls['thao_tac'][0]['ai'] == 'nv'
    thon = next(v for x in ls['thao_tac'] for v in x['viec'] if v['hanh_dong'] == 'doi_thon')
    assert thon == {'hanh_dong': 'doi_thon', 'ten': 'Đổi thôn', 'chi_tiet': 'Thôn Một → Thôn Hai'}
    for truoc in reversed(moc):
        r = _hoan_tac(may_khach, nv, id_)
        assert r.status_code == 200, r.text
        assert _anh(may_khach, nv, id_) == truoc
    assert _hs(may_khach, nv, id_)['trang'] == []
    ls = _ls(may_khach, nv, id_)
    assert ls['hoan_tac'] is None and ls['ly_do'] == HT.NOT_ALLOWED['them']          # còn lại chỉ lần tạo hồ sơ
    chu = [(x['viec'][0]['hanh_dong'], x['da_hoan_tac']) for x in ls['thao_tac']]
    assert chu.count(('hoan_tac', False)) == len(moc) and all(d for hd, d in chu if hd not in ('hoan_tac', 'them'))
    assert ls['thao_tac'][0]['viec'][0] == {'hanh_dong': 'hoan_tac', 'ten': 'Hoàn tác', 'chi_tiet': 'Thêm trang'}


def test_khong_hoan_tac_da_chuyen_thu_hoi(may_khach, nv, dia_ban):
    hs = _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, hs['id'], ma='AB 11111111')
    ngay = _hs(may_khach, nv, hs['id'])['ngay']
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay}).status_code == 200
    ls = _ls(may_khach, nv, hs['id'])
    assert ls['hoan_tac'] is None and ls['ly_do'] == HT.MOVED_MESSAGE
    r = _hoan_tac(may_khach, nv, hs['id'], ls['thao_tac'][0]['luot'])
    assert r.status_code == 409 and r.json()['ma'] == 'khong_hoan_tac_duoc' and r.json()['loi'] == HT.MOVED_MESSAGE
    assert may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/thu-hoi', headers=nv, json={}).status_code == 200
    ls = _ls(may_khach, nv, hs['id'])
    assert ls['hoan_tac'] is None and ls['ly_do'] == HT.NOT_ALLOWED['thu_hoi']
    assert _hs(may_khach, nv, hs['id'])['trang_thai'] == 'cho_chuyen'


def test_hoan_tac_huy_chi_nguoi_gui(may_khach, nv, dia_ban, vao):
    nv2 = vao('nv2@gmail.com', quyen={dia_ban.id: 'sua'})
    hs = _tao(may_khach, nv, dia_ban.id)
    _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001')
    assert may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv).status_code == 200
    ls = _ls(may_khach, nv2, hs['id'])
    assert ls['hoan_tac'] is None and 'người gửi' in ls['ly_do']
    luot = ls['thao_tac'][0]['luot']
    r = _hoan_tac(may_khach, nv2, hs['id'], luot)
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen'
    r = _hoan_tac(may_khach, nv, hs['id'], luot)
    assert r.status_code == 200, r.text
    assert r.json()['trang_thai'] == 'dang_chup' and r.json()['so_trang'] == {'GCN': 1, 'GT': 0}


def test_thao_tac_moi_hon_va_doi_tiep_sau_do(may_khach, nv, dia_ban, phien):
    hs = _tao(may_khach, nv, dia_ban.id)
    duong = f'/api/v1/tiep-nhan/{hs["id"]}'
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001').json()['trang']
    may_khach.post(f'{duong}/trang/{t["id"]}/xoay', headers=nv, json={'do': 90})
    cu = _ls(may_khach, nv, hs['id'])['hoan_tac']['luot']
    may_khach.put(f'{duong}/thon', headers=nv, json={'thon': 'Thôn Hai'})
    r = _hoan_tac(may_khach, nv, hs['id'], cu)                             # khung Lịch sử mở từ trước lần đổi thôn
    assert r.status_code == 409 and r.json()['ma'] == 'da_co_thao_tac_moi'
    assert _hoan_tac(may_khach, nv, hs['id']).json()['thon'] == 'Thôn Một'
    # trang bị đổi xoay ngoài thao tác của người (sửa thẳng CSDL): hoàn tác lần xoay không đè, không ghi gì
    phien.execute(text('UPDATE tn_trang SET xoay = 270 WHERE id = :id'), {'id': t['id']})
    phien.commit()
    rev = _hs(may_khach, nv, hs['id'])['rev']
    r = _hoan_tac(may_khach, nv, hs['id'], cu)
    assert r.status_code == 409 and r.json()['ma'] == 'da_doi_sau'
    h = _hs(may_khach, nv, hs['id'])
    assert h['rev'] == rev and h['trang'][0]['xoay'] == 270


def test_trang_da_xoa_mat_anh_khong_them_lai(may_khach, nv, dia_ban, kho, phien):
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001', anh=_jpeg((10, 20, 30))).json()['trang']
    assert may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}', headers=nv).status_code == 200
    sha = phien.execute(select(M.FileRecord.sha256).join(M.IntakeHistory, M.IntakeHistory.truoc['tep_id'].as_integer() == M.FileRecord.id)
                        .where(M.IntakeHistory.ban_ghi_id == t['id'], M.IntakeHistory.viec == 'xoa')).scalar_one()
    kho.path_of(sha).unlink()
    r = _hoan_tac(may_khach, nv, hs['id'])
    assert r.status_code == 409 and r.json()['ma'] == 'mat_anh'
    assert _hs(may_khach, nv, hs['id'])['trang'] == []


def test_dien_thoai_gui_lai_cung_op_sau_hoan_tac_khong_them_lai(may_khach, nv, dia_ban):
    """Điện thoại mất phản hồi rồi gửi lại cùng op (hàng đợi gửi lại của trang chụp) sau khi máy tính đã hoàn tác trang đó: không thêm lại."""
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001').json()['trang']
    assert _hoan_tac(may_khach, nv, hs['id']).json()['so_trang'] == {'GCN': 0, 'GT': 0}
    r = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001')
    assert r.status_code == 200 and r.json()['da_co'] is True and r.json()['trang']['id'] == t['id']
    assert _hs(may_khach, nv, hs['id'])['trang'] == []
    assert _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0002').json()['da_co'] is False      # op mới vẫn nhận


def test_gui_lai_cung_op_sau_khi_xoa_thay_trang_khong_them_lai(may_khach, nv, dia_ban, phien):
    """Xóa trang thường, chụp lại (thay), xóa ngoài tuyến Python (cửa Rust, sửa thẳng CSDL — trigger vẫn ghi tn_lich_su): điện thoại gửi lại
    cùng op của trang đã bỏ thì trả da_co, không thêm lại; Hoàn tác lần xóa thì trang về và gửi lại trả đúng trang đó."""
    hs = _tao(may_khach, nv, dia_ban.id)
    duong = f'/api/v1/tiep-nhan/{hs["id"]}'
    a = _trang(may_khach, nv, hs['id'], 'GCN', op='op-a-0001').json()['trang']
    b = _trang(may_khach, nv, hs['id'], 'GCN', op='op-b-0001', anh=_jpeg((10, 20, 30))).json()['trang']
    assert may_khach.delete(f'{duong}/trang/{a["id"]}', headers=nv).status_code == 200
    r = _trang(may_khach, nv, hs['id'], 'GCN', op='op-a-0001')
    assert r.json()['da_co'] is True and r.json()['trang']['id'] == a['id']
    assert [t['id'] for t in _hs(may_khach, nv, hs['id'])['trang']] == [b['id']]
    c = _trang(may_khach, nv, hs['id'], 'GCN', op='op-c-0001', thay=b['id'], anh=_jpeg((40, 50, 60))).json()['trang']
    assert _trang(may_khach, nv, hs['id'], 'GCN', op='op-b-0001').json()['da_co'] is True
    phien.execute(text('DELETE FROM tn_trang WHERE id = :id'), {'id': c['id']})
    phien.commit()
    assert _trang(may_khach, nv, hs['id'], 'GCN', op='op-c-0001').json()['da_co'] is True
    assert _hs(may_khach, nv, hs['id'])['trang'] == []
    # hoàn tác lần chụp lại (thay b bằng c): b về, gửi lại op của b trả đúng trang b
    phien.execute(text('INSERT INTO tn_trang SELECT * FROM jsonb_populate_record(NULL::tn_trang, '
                       "(SELECT truoc FROM tn_lich_su WHERE ban_ghi_id = :id AND viec = 'xoa' ORDER BY id DESC LIMIT 1))"), {'id': c['id']})
    phien.commit()
    assert _hoan_tac(may_khach, nv, hs['id']).status_code == 200
    assert [t['id'] for t in _hs(may_khach, nv, hs['id'])['trang']] == [b['id']]
    r = _trang(may_khach, nv, hs['id'], 'GCN', op='op-b-0001')
    assert r.json()['da_co'] is True and r.json()['trang']['id'] == b['id']
    assert _trang(may_khach, nv, hs['id'], 'GCN', op='op-d-0001').json()['da_co'] is False


def test_xep_lai_trang_mot_dong_lich_su_moi_trang_doi(may_khach, nv, dia_ban, phien):
    """Chép GT / dời lên / dời xuống / đổi nhóm / xóa trang: mỗi trang thật sự đổi đúng một dòng tn_lich_su, không bước stt âm tạm, không chép
    phien_ban / sua_luc / bia_rev / ma_goi_y (như cửa Rust — test_cua_rust_tiep_nhan so từng dòng; main đỏ sau #903); hoàn tác lùi từng
    bước về đúng trạng thái trước bước đó (kiểm chéo #933)."""
    nguon = _tao(may_khach, nv, dia_ban.id)
    _trang(may_khach, nv, nguon['id'], 'GT', op='op-n-0001', anh=_jpeg((90, 90, 90)))
    hs = _tao(may_khach, nv, dia_ban.id)
    duong = f'/api/v1/tiep-nhan/{hs["id"]}'
    g = [_trang(may_khach, nv, hs['id'], 'GCN', op=f'op-g-{i:04d}', anh=_jpeg((200, 200, 190 + i))).json()['trang'] for i in range(3)]
    L = M.IntakeHistory

    def moi(truoc):
        return phien.execute(select(L).where(L.ho_so_id == hs['id'], L.id > truoc).order_by(L.id)).scalars().all()

    def cuoi():
        phien.commit()
        return phien.execute(select(func.max(L.id)).where(L.ho_so_id == hs['id'])).scalar() or 0

    moc = []

    def lam(f):
        moc.append(_anh(may_khach, nv, hs['id']))
        m = cuoi()
        r = f()
        assert r.status_code == 200, r.text
        return [x for x in moi(m) if x.bang == 'tn_trang']

    ds = lam(lambda: may_khach.post(f'{duong}/gt-tu/{nguon["id"]}', headers=nv, json={}))
    assert [x.viec for x in ds] == ['them']
    ds = lam(lambda: may_khach.post(f'{duong}/trang/{g[2]["id"]}/sua', headers=nv, json={'viec': 'len'}))
    assert [(x.ban_ghi_id, x.truoc['stt'], x.sau['stt']) for x in ds] == [(g[1]['id'], 2, 3), (g[2]['id'], 3, 2)]   # thứ tự (loại, stt)
    ds = lam(lambda: may_khach.post(f'{duong}/trang/{g[0]["id"]}/sua', headers=nv, json={'viec': 'xuong'}))
    assert [(x.ban_ghi_id, x.truoc['stt'], x.sau['stt']) for x in ds] == [(g[0]['id'], 1, 2), (g[2]['id'], 2, 1)]
    ds = lam(lambda: may_khach.post(f'{duong}/doi-nhom', headers=nv, json={}))
    assert len(ds) == 4 and len({x.ban_ghi_id for x in ds}) == 4                  # 3 GCN + 1 GT chép: mỗi trang một dòng
    ds = lam(lambda: may_khach.delete(f'{duong}/trang/{g[1]["id"]}', headers=nv))
    assert [x.viec for x in ds][0] == 'xoa' and all(x.viec == 'sua' for x in ds[1:])
    tat_ca = phien.execute(select(L).where(L.ho_so_id == hs['id'])).scalars().all()
    assert all((x.sau or {}).get('stt', 1) > 0 for x in tat_ca)
    assert not any(k in (x.truoc or {}) or k in (x.sau or {}) for x in tat_ca for k in ('phien_ban', 'sua_luc', 'bia_rev', 'ma_goi_y'))
    for truoc in reversed(moc):
        r = _hoan_tac(may_khach, nv, hs['id'])
        assert r.status_code == 200, r.text
        assert _anh(may_khach, nv, hs['id']) == truoc
