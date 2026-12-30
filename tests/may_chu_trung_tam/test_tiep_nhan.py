"""Tiếp nhận hồ sơ quét (GĐ6), đơn ĐKĐĐ đã ký (GĐ7) và mã ghép điện thoại trên máy chủ trung tâm: tạo hồ sơ, gửi trang (op chống trùng,
chụp lại thay chỗ), mã / thôn / Hoàn tất / Mở lại / hủy, kiểm lô dùng chung batch_check.py, chuyển (PDF vào kho tệp + việc OCR mỗi thôn, trùng
mã không chuyển), quyền theo địa bàn, gửi lại cùng Idempotency-Key; đơn: tệp theo sha256, lưu / lưu lại theo ma_khach, trùng mã, ký bù
giữ ngày lưu, In cả ngày, chuyển; mã ghép một lần. Ảnh, tên, mã đều là dữ liệu giả."""

import hashlib
import io

import pytest
from sqlalchemy import select, update

from trung_tam import mo_hinh as M
from trung_tam.kho_tep import FileStore


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_q', ten_tinh='Tỉnh T', ten_xa='Xã Q')
    phien.add(db)
    phien.flush()
    phien.add_all([M.Hamlet(dia_ban_id=db.id, ten='Thôn Một', thu_tu=1), M.Hamlet(dia_ban_id=db.id, ten='Thôn Hai', thu_tu=2)])
    phien.commit()
    return db


@pytest.fixture
def kho(app_thu, goc_may_chu):
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


@pytest.fixture
def nv(vao, dia_ban, kho):
    return vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Điện thoại A', 'loai': 'android'})


def _jpeg(mau=(200, 200, 200), co=(1600, 1200)):
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', co, mau).save(b, 'JPEG', quality=90)
    return b.getvalue()


def _tao(kh, h, db_id, thon='Thôn Một', **kw):
    r = kh.post(f'/api/v1/dia-ban/{db_id}/tiep-nhan', headers=h, json={'thon': thon}, **kw)
    assert r.status_code == 201, r.text
    return r.json()


def _trang(kh, h, id_, loai='GCN', op=None, thay=None, anh=None):
    du = {'loai': loai, **({'op': op} if op else {}), **({'thay': str(thay)} if thay else {})}
    return kh.post(f'/api/v1/tiep-nhan/{id_}/trang', headers=h, data=du, files={'anh': ('t.jpg', anh or _jpeg(), 'image/jpeg')})


def _du(kh, h, id_, ma='AB 12345678', gt=2):
    """Hồ sơ đủ: 2 trang GCN, `gt` trang GT, mã, Hoàn tất."""
    for i in range(2):
        assert _trang(kh, h, id_, 'GCN', op=f'op-gcn-{id_}-{i}', anh=_jpeg((200, 200, 200 - i))).status_code == 200
    for i in range(gt):
        assert _trang(kh, h, id_, 'GT', op=f'op-gt-{id_}-{i}', anh=_jpeg((190, 200, 200 - i))).status_code == 200
    assert kh.put(f'/api/v1/tiep-nhan/{id_}/ma', headers=h, json={'ma': ma}).status_code == 200
    r = kh.post(f'/api/v1/tiep-nhan/{id_}/hoan-tat', headers=h, json={})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------------------------------------ hồ sơ
def test_tao_gui_trang_op_chong_trung_va_thay_cho(may_khach, nv, dia_ban):
    hs = _tao(may_khach, nv, dia_ban.id)
    assert hs['trang_thai'] == 'dang_chup' and hs['rev'] == 1 and hs['thieu'] == 'thiếu GCN · thiếu GT'
    r1 = _trang(may_khach, nv, hs['id'], op='op-trang-0001')
    assert r1.status_code == 200 and not r1.json()['da_co'] and r1.json()['trang']['stt'] == 1
    r2 = _trang(may_khach, nv, hs['id'], op='op-trang-0001')           # gửi lại sau mất mạng: không thêm trang
    assert r2.json()['da_co'] and r2.json()['trang']['id'] == r1.json()['trang']['id']
    t2 = _trang(may_khach, nv, hs['id'], op='op-trang-0002', anh=_jpeg((10, 10, 10))).json()['trang']
    assert t2['stt'] == 2 and 'ảnh tối' in t2['canh_bao']
    # chụp lại trang 1: trang mới vào đúng chỗ
    t1b = _trang(may_khach, nv, hs['id'], op='op-trang-0003', thay=r1.json()['trang']['id'], anh=_jpeg((210, 210, 210))).json()['trang']
    assert t1b['stt'] == 1
    ct = may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv).json()
    assert [(t['loai'], t['stt'], t['id']) for t in ct['trang']] == [('GCN', 1, t1b['id']), ('GCN', 2, t2['id'])]
    assert ct['thieu'] == 'thiếu GT'
    _trang(may_khach, nv, hs['id'], 'GT', op='op-trang-gt01')
    assert [t['loai'] for t in may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv).json()['trang']] == ['GCN', 'GCN', 'GT']
    # xóa trang 1 → trang còn lại thành 1; ảnh xoay
    assert may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t1b["id"]}', headers=nv).status_code == 200
    ct = may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv).json()
    assert [(t['loai'], t['stt'], t['id']) for t in ct['trang']][0] == ('GCN', 1, t2['id'])
    a = may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t2["id"]}/anh?canh=400', headers=nv)
    assert a.status_code == 200 and a.headers['content-type'] == 'image/jpeg'
    r = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t2["id"]}/xoay', headers=nv, json={'do': 90, 'rev': ct['rev']})
    assert r.status_code == 200 and r.json()['trang'][0]['xoay'] == 90
    from PIL import Image
    im = Image.open(io.BytesIO(may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t2["id"]}/anh', headers=nv).content))
    assert im.size[0] < im.size[1]                                          # 1600×1200 xoay 90° → đứng


def test_so_nhan_bang_ban_rust_sau_khi_tra_loi(may_khach, nv, dia_ban, phien, monkeypatch):
    """TRUNG_TAM_ANH_SO có `nhan` (GĐ C hướng A): mỗi trang mới ghi một việc so đã xong — số đo + nhãn bản Python (ảnh đã lưu) và bản
    Rust (byte gốc gửi lên; ở đây module giả). Không bật / gửi lại cùng op → không ghi; bản Rust không giải được → rust None; module
    lỗi lạ hay thiếu hàm → không ghi, trang vẫn nhận."""
    import sys
    import types

    from trung_tam import tiep_nhan as TN

    gui = []
    anh_hong, anh_loi = _jpeg(co=(800, 600)), _jpeg(co=(640, 480))        # khác byte hẳn với ảnh thường

    class KhongChac(Exception):
        pass

    def do(du_lieu):
        gui.append(du_lieu)
        if du_lieu == anh_hong:
            raise KhongChac('x')
        if du_lieu == anh_loi:
            raise RuntimeError('x')
        return 35.0, 30.0, 1600, 1200

    gia = types.SimpleNamespace(anh_do_anh_tep=do, KhongChac=KhongChac)
    monkeypatch.setitem(sys.modules, 'banin_loi', gia)
    viec_so = lambda: phien.execute(select(M.Job).where(M.Job.loai == 'anh_trang').order_by(M.Job.id)).scalars().all()  # noqa: E731
    hs = _tao(may_khach, nv, dia_ban.id)
    monkeypatch.delenv(TN.NUMBER_IMAGE_BOUNDARY, raising=False)
    assert _trang(may_khach, nv, hs['id'], op='op-nhan-0000').status_code == 200
    monkeypatch.setenv(TN.NUMBER_IMAGE_BOUNDARY, '1')                                   # `1` = chỉ gt: không so nhãn
    assert _trang(may_khach, nv, hs['id'], op='op-nhan-0001').status_code == 200
    assert viec_so() == [] and gui == []
    monkeypatch.setenv(TN.NUMBER_IMAGE_BOUNDARY, 'gt,nhan')
    anh = _jpeg((200, 200, 200))
    t = _trang(may_khach, nv, hs['id'], op='op-nhan-0002', anh=anh).json()['trang']
    assert _trang(may_khach, nv, hs['id'], op='op-nhan-0002', anh=anh).json()['da_co']        # gửi lại: không so lần nữa
    phien.expire_all()
    (v,) = viec_so()
    assert gui == [anh] and v.trang_thai == 'xong' and v.xong_luc is not None
    assert v.tham_so == {'so': True, 'muc': 'nhan', 'ho_so_id': hs['id'], 'trang_id': t['id'], 'loai_trang': 'GCN'}
    py, rs = v.ket_qua['may_chu'], v.ket_qua['rust']
    assert v.ket_qua['muc'] == 'nhan' and set(py) == {'net', 'sang', 'rong', 'cao', 'nhan'} and py['nhan'] == t['canh_bao'] == ['ít điểm ảnh, đưa máy lại gần', 'ảnh mờ']
    assert rs == {'net': 35.0, 'sang': 30.0, 'rong': 1600, 'cao': 1200, 'nhan': ['ít điểm ảnh, đưa máy lại gần', 'ảnh mờ', 'ảnh tối']}
    assert _trang(may_khach, nv, hs['id'], op='op-nhan-0003', anh=anh_hong).status_code == 200
    assert _trang(may_khach, nv, hs['id'], op='op-nhan-0004', anh=anh_loi).status_code == 200
    phien.expire_all()
    assert [x.ket_qua['rust'] for x in viec_so()][1:] == [None]               # KhongChac → rust None; lỗi lạ → không ghi
    monkeypatch.setitem(sys.modules, 'banin_loi', types.SimpleNamespace())    # module cũ chưa có hàm
    assert _trang(may_khach, nv, hs['id'], op='op-nhan-0005').status_code == 200
    phien.expire_all()
    assert len(viec_so()) == 2


def test_anh_sai_va_thon_la(may_khach, nv, dia_ban, phien):
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan', headers=nv, json={'thon': 'Thôn Lạ'})
    assert r.status_code == 422 and r.json()['truong'] == 'thon'
    assert r.json()['loi'] == 'Thôn "Thôn Lạ" không có trong danh sách thôn của địa bàn.'
    # phường có tổ dân phố (28/11/2026)
    dia_ban.cau_hinh = {'dia_chi_2_cap': {'xa_moi': 'Phường Q', 'tinh_moi': 'Tỉnh T', 'xa_cu': []}}
    phien.commit()
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan', headers=nv, json={'thon': 'Thôn Lạ'})
    assert r.status_code == 422 and r.json()['loi'] == 'TDP "Thôn Lạ" không có trong danh sách TDP của địa bàn.'
    dia_ban.cau_hinh = None
    phien.commit()
    hs = _tao(may_khach, nv, dia_ban.id)
    r = _trang(may_khach, nv, hs['id'], anh=b'khong phai anh')
    assert r.status_code == 422 and r.json()['ma'] == 'anh_sai'


def test_ma_hoan_tat_mo_lai_rev_va_huy(may_khach, nv, dia_ban):
    hs = _tao(may_khach, nv, dia_ban.id)
    assert may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/hoan-tat', headers=nv, json={}).json()['ma'] == 'can_gcn'
    r = may_khach.put(f'/api/v1/tiep-nhan/{hs["id"]}/ma', headers=nv, json={'ma': 'khong co so'})
    assert r.status_code == 422 and r.json()['truong'] == 'ma'
    _trang(may_khach, nv, hs['id'], op='op-a-000001')
    r = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/hoan-tat', headers=nv, json={'rev': 1})      # rev cũ
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi' and r.json()['hien_tai']['rev'] == 2
    ht = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/hoan-tat', headers=nv, json={'rev': 2}).json()
    assert ht['trang_thai'] == 'cho_chuyen' and ht['can_kiem'] and ht['muc'] == 'kiem'      # chưa có mã → cần kiểm
    r = _trang(may_khach, nv, hs['id'], op='op-a-000002')       # bỏ bước Hoàn tất (20/11/2026): đã Hoàn tất vẫn nhận trang, về Đang chụp
    assert r.status_code == 200
    assert may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv).json()['trang_thai'] == 'dang_chup'
    ma = may_khach.put(f'/api/v1/tiep-nhan/{hs["id"]}/ma', headers=nv, json={'ma': 'ab  12345678', 'boi': 'tay'}).json()
    assert ma['ma'] == 'ab 12345678' and not ma['can_kiem'] and ma['ma_nguon'] == 'tay'
    ml = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/mo-lai', headers=nv, json={}).json()
    assert ml['trang_thai'] == 'dang_chup' and ml['mo_lai']
    assert may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv).json()['trang_thai'] == 'huy'


def test_quyen_theo_dia_ban(may_khach, vao, nv, dia_ban, phien):
    khac = M.Locality(ma='tinh_t/xa_khac', ten_tinh='Tỉnh T', ten_xa='Xã Khác')
    phien.add(khac)
    phien.commit()
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    la = vao('la@gmail.com', quyen={khac.id: 'sua'})
    hs = _tao(may_khach, nv, dia_ban.id)
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan', headers=xem, json={'thon': 'Thôn Một'}).status_code == 403
    assert may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}', headers=xem).status_code == 200        # cùng địa bàn: xem được (24/11/2026)
    assert _trang(may_khach, xem, hs['id']).status_code == 403
    assert may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}', headers=la).status_code == 403
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan', headers=la).status_code == 403
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan').status_code == 401


def test_cung_dia_ban_xem_sua_ho_so_cua_nhau_khong_xoa(may_khach, vao, nv, dia_ban, kho, phien):
    """24/11/2026 (người dùng: "Cùng địa bàn xem và sửa hồ sơ của nhau ở tiếp nhận và nhập đơn, không xoá"): ai có quyền ở địa bàn thấy /
    sửa / lấy GT / chuyển mọi hồ sơ của địa bàn, mỗi hồ sơ kèm người gửi, ô Người làm + lọc `nguoi`; `cua_toi=1` (trang điện thoại) chỉ
    hồ sơ của mình; nhật ký ghi người sửa, rev lệch → 409; Hủy chỉ người gửi + quản trị viên (403); người khác địa bàn → 403."""
    b = vao('b@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Điện thoại B', 'loai': 'android'})
    ad = vao('sep@gmail.com', vai='admin')
    khac = M.Locality(ma='tinh_t/xa_khac2', ten_tinh='Tỉnh T', ten_xa='Xã Khác')
    phien.add(khac)
    phien.commit()
    la = vao('la2@gmail.com', quyen={khac.id: 'sua'})
    a1 = _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, a1['id'], ma='AB 11111111')
    b1 = _tao(may_khach, b, dia_ban.id)
    _du(may_khach, b, b1['id'], ma='AB 22222222')
    ds_url = f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan'
    d = may_khach.get(ds_url, headers=b).json()
    assert {h['id'] for h in d['ho_so']} == {a1['id'], b1['id']} and d['xem_tat_ca'] and d['tong']['ho_so'] == 2
    assert {h['id']: (h['nguoi_lam'], h['cua_toi']) for h in d['ho_so']} == {a1['id']: ('nv', False), b1['id']: ('b', True)}
    assert sorted((n['ten'], n['so']) for n in d['nguoi_lam']) == [('b', 1), ('nv', 1)] and d['cac_ngay'][0]['so'] == 2
    id_nv = next(n['id'] for n in d['nguoi_lam'] if n['ten'] == 'nv')
    assert [h['id'] for h in may_khach.get(ds_url, headers=b, params={'nguoi': id_nv}).json()['ho_so']] == [a1['id']]
    assert [h['id'] for h in may_khach.get(ds_url, headers=b, params={'cua_toi': 1}).json()['ho_so']] == [b1['id']]
    assert {h['id'] for h in may_khach.get(f'{ds_url}/tim', headers=b, params={'tu': 'AB'}).json()['ho_so']} == {a1['id'], b1['id']}
    assert {h['id'] for h in may_khach.get(f'{ds_url}/bo-sung', headers=b).json()['ho_so']} == {a1['id'], b1['id']}
    # xem + sửa hồ sơ của nv: mã, rev lệch → 409, nhật ký ghi b là người sửa
    mot = may_khach.get(f'/api/v1/tiep-nhan/{a1["id"]}', headers=b).json()
    assert mot['nguoi_lam'] == 'nv' and not mot['cua_toi']
    r = may_khach.put(f'/api/v1/tiep-nhan/{a1["id"]}/ma', headers=b, json={'ma': 'AB 33333333', 'boi': 'tay', 'rev': mot['rev']})
    assert r.status_code == 200 and r.json()['ma'] == 'AB 33333333', r.text
    r = may_khach.put(f'/api/v1/tiep-nhan/{a1["id"]}/ma', headers=nv, json={'ma': 'AB 44444444', 'rev': mot['rev']})
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi' and r.json()['hien_tai']['ma'] == 'AB 33333333'
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'tn_ho_so', M.AuditLog.doi_tuong_id == str(a1['id']))
                       .order_by(M.AuditLog.id.desc())).scalars().first()
    id_b = phien.execute(select(M.User.id).where(M.User.email == 'b@gmail.com')).scalar_one()
    assert nk.nguoi_dung_id == id_b
    assert phien.get(M.IntakeDossier, a1['id']).nguoi_dung_id == id_nv            # người gửi giữ nguyên
    # lấy GT từ hồ sơ người khác cùng địa bàn
    b2 = _tao(may_khach, b, dia_ban.id)
    assert {h['id'] for h in may_khach.get(f'/api/v1/tiep-nhan/{b2["id"]}/nguon-gt', headers=b).json()['ho_so']} == {a1['id'], b1['id']}
    assert may_khach.post(f'/api/v1/tiep-nhan/{b2["id"]}/gt-tu/{a1["id"]}', headers=b, json={}).json()['gt_chep_tu'] == a1['id']
    # hủy: chỉ người gửi + quản trị viên
    a2 = _tao(may_khach, nv, dia_ban.id)
    r = may_khach.delete(f'/api/v1/tiep-nhan/{a2["id"]}', headers=b)
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen'
    assert may_khach.get(f'/api/v1/tiep-nhan/{a2["id"]}', headers=b).json()['trang_thai'] == 'dang_chup'
    assert may_khach.delete(f'/api/v1/tiep-nhan/{b2["id"]}', headers=ad).json()['trang_thai'] == 'huy'
    assert may_khach.delete(f'/api/v1/tiep-nhan/{a2["id"]}', headers=nv).json()['trang_thai'] == 'huy'
    # người khác địa bàn
    assert may_khach.get(f'/api/v1/tiep-nhan/{a1["id"]}', headers=la).status_code == 403
    assert may_khach.put(f'/api/v1/tiep-nhan/{a1["id"]}/ma', headers=la, json={'ma': 'AB 55555555'}).status_code == 403
    # chuyển: b chuyển cả hồ sơ của nv; lọc một người thì chỉ của người đó
    r = may_khach.post(f'{ds_url}/chuyen', headers=b, json={'ngay': d['ngay'], 'nguoi': id_b})
    assert r.status_code == 200 and [k['id'] for k in r.json()['ket_qua']] == [b1['id']]
    r = may_khach.post(f'{ds_url}/chuyen', headers=b, json={'ngay': d['ngay']})
    assert r.status_code == 200 and [k['id'] for k in r.json()['ket_qua']] == [a1['id']]


def test_tao_gui_lai_cung_khoa_khong_trung(may_khach, nv, dia_ban, phien):
    k = {**nv, 'Idempotency-Key': 'tn-tao-0001'}
    a = _tao(may_khach, k, dia_ban.id)
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan', headers=k, json={'thon': 'Thôn Một'})
    assert r.status_code == 201 and r.headers.get('Idempotent-Replayed') == 'true' and r.json()['id'] == a['id']
    assert len(phien.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == dia_ban.id)).scalars().all()) == 1


def test_danh_sach_kiem_lo_va_tim(may_khach, nv, dia_ban):
    a = _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, a['id'], 'AB 12345678')
    b = _tao(may_khach, nv, dia_ban.id, 'Thôn Hai')
    _du(may_khach, nv, b['id'], 'ab  12345678', gt=1)                    # trùng mã a (khác hoa thường), GT lẻ
    c = _tao(may_khach, nv, dia_ban.id)
    _trang(may_khach, nv, c['id'], op='op-c-000001')                     # đang chụp
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan?ngay=hom-nay', headers=nv).json()
    theo = {h['id']: h for h in ds['ho_so']}
    assert theo[a['id']]['muc'] == 'loi' and theo[b['id']]['muc'] == 'loi'
    assert any('GT có 1 trang' in k['cau'] for k in theo[b['id']]['kiem'])
    # đang chụp cũng được kiểm (bỏ bước Hoàn tất 20/11/2026): chưa có mã → cần kiểm; vừa nhận trang → dang_nhan
    assert theo[c['id']]['muc'] == 'kiem' and theo[c['id']]['dang_nhan'] and not theo[a['id']]['dang_nhan']
    assert ds['tong']['dang_chup'] == 1 and ds['tong']['ho_so'] == 3
    assert ds['kiem']['loi'] == 2 and ds['kiem']['kiem'] == 1 and ds['chuyen_ngay'] == 0
    assert ds['cac_ngay'][0]['ngay'] == ds['hom_nay'] and ds['thon'] == ['Thôn Một', 'Thôn Hai']
    assert {h['id'] for h in may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/tim?tu=b1234', headers=nv).json()['ho_so']} \
        == {a['id'], b['id']}


def test_chuyen_dung_pdf_xep_viec_va_trung_ma(may_khach, nv, dia_ban, phien, kho):
    a = _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, a['id'], 'AB 11111111')
    b = _tao(may_khach, nv, dia_ban.id, 'Thôn Hai')
    _du(may_khach, nv, b['id'], 'AB 22222222')
    c = _tao(may_khach, nv, dia_ban.id)
    _trang(may_khach, nv, c['id'], op='op-c-000002')
    may_khach.post(f'/api/v1/tiep-nhan/{c["id"]}/hoan-tat', headers=nv, json={})        # chưa có mã → cần kiểm, không chuyển
    # mã AB 22222222 đã OCR ở một phiên → b trùng
    po = M.OcrSession(dia_ban_id=dia_ban.id, ma='ocr_thu')
    phien.add(po)
    phien.flush()
    phien.add(M.Dossier(phien_ocr_id=po.id, ma='AB 22222222'))
    phien.commit()
    ngay = may_khach.get(f'/api/v1/tiep-nhan/{a["id"]}', headers=nv).json()['ngay']
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay})
    assert r.status_code == 200, r.text
    kq = {x['id']: x for x in r.json()['ket_qua']}
    assert set(kq) == {a['id'], b['id']}
    assert kq[a['id']]['ket_qua'] == 'da_chuyen' and kq[b['id']]['ket_qua'] == 'trung' and 'ocr_thu' in kq[b['id']]['ghi_chu']
    [v] = r.json()['viec']
    viec = phien.get(M.Job, v['id'])
    assert viec.loai == 'ocr' and viec.tham_so['thon'] == 'Thôn Một' and viec.tham_so['loai_ho_so'] == 'gcn'
    tep = viec.tham_so['ho_so'][0]['tep']
    assert [t['ten'] for t in tep] == ['AB 11111111 - GCN.pdf', 'AB 11111111 - GT.pdf']
    from pypdf import PdfReader
    assert len(PdfReader(str(kho.open_file(tep[0]['sha256']))).pages) == 2 and len(PdfReader(str(kho.open_file(tep[1]['sha256']))).pages) == 2
    ha = may_khach.get(f'/api/v1/tiep-nhan/{a["id"]}', headers=nv).json()
    assert ha['trang_thai'] == 'da_chuyen' and ha['chuyen']['viec_id'] == v['id']
    assert may_khach.delete(f'/api/v1/tiep-nhan/{a["id"]}', headers=nv).json()['ma'] == 'da_chuyen'
    # sửa mã b → về chờ chuyển, chuyển lại được; lần hai không còn gì
    assert may_khach.put(f'/api/v1/tiep-nhan/{b["id"]}/ma', headers=nv, json={'ma': 'AB 33333333', 'boi': 'tay'}).json()['trang_thai'] \
        == 'cho_chuyen'
    r2 = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay})
    assert [x['ket_qua'] for x in r2.json()['ket_qua']] == ['da_chuyen']
    r3 = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay})
    assert r3.status_code == 409
    # tích "chuyển cả hồ sơ chưa kiểm mã": c chưa có mã → lỗi chuyển, không vào OCR
    r4 = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay, 'ca_chua_kiem': True})
    assert [(x['id'], x['ket_qua']) for x in r4.json()['ket_qua']] == [(c['id'], 'loi_chuyen')] and r4.json()['viec'] == []


def test_su_kien_khi_doi(may_khach, nv, dia_ban, phien):
    hs = _tao(may_khach, nv, dia_ban.id)
    _trang(may_khach, nv, hs['id'], op='op-sk-000001')
    loai = [(s.loai, s.doi_tuong) for s in phien.execute(select(M.Event).where(M.Event.doi_tuong == 'tn_ho_so')
                                                         .order_by(M.Event.id)).scalars()]
    assert loai == [('them', 'tn_ho_so'), ('sua', 'tn_ho_so')]


# ------------------------------------------------------------------------------------------------------------ đơn ĐKĐĐ
def _pdf(chu='don'):
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    w.add_metadata({'/Title': chu})
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def _tai(kh, h, db_id, du_lieu):
    sha = hashlib.sha256(du_lieu).hexdigest()
    r = kh.put(f'/api/v1/dia-ban/{db_id}/tep/{sha}', headers=h, content=du_lieu)
    assert r.status_code == 200, r.text
    return sha


def test_don_tep_luu_luu_lai_trung_ky_bu_in_chuyen(may_khach, nv, dia_ban, phien):
    don, cccd = _pdf('don 1'), _pdf('cccd 1')
    sha_don = hashlib.sha256(don).hexdigest()
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tep/thieu', headers=nv, json={'sha256': [sha_don]})
    assert r.json()['thieu'] == [sha_don]
    than = {'ma_khach': 'app-don-0001', 'ma': '12345.23.67', 'thon': 'Thôn Một', 'ho_ten': 'Nguyễn Văn Giả', 'mau': 'dat_o',
            'form': {'du_lieu': {'thua': '67', 'to': '23'}}, 'so_thua': 1, 'nguon': 'dien_thoai', 'tep': {'don': sha_don}}
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json=than)
    assert r.status_code == 409 and r.json()['ma'] == 'thieu_tep' and r.json()['thieu'] == [sha_don]
    _tai(may_khach, nv, dia_ban.id, don)
    r = may_khach.put(f'/api/v1/dia-ban/{dia_ban.id}/tep/{"0" * 64}', headers=nv, content=b'sai')
    assert r.status_code == 422 and r.json()['ma'] == 'sai_sha256'
    d = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json=than)
    assert d.status_code == 201, d.text
    d = d.json()
    assert d['trang_thai'] == 'da_luu' and not d['co_chu_ky'] and not d['co_gt'] and d['tep']['don'] == sha_don
    # lưu lại cùng ma_khach (thêm CCCD) → cùng đơn, phiên bản tăng
    than['tep']['cccd'] = _tai(may_khach, nv, dia_ban.id, cccd)
    d2 = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json=than)
    assert d2.status_code == 200 and d2.json()['id'] == d['id'] and d2.json()['phien_ban'] == 2 and d2.json()['co_gt']
    # đơn khác cùng mã → trùng
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json={**than, 'ma_khach': 'app-don-0002'})
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma'
    # ký bù: giữ ngày lưu, có chữ ký
    ky = _tai(may_khach, nv, dia_ban.id, b'\x89PNG chu ky gia')
    don2 = _tai(may_khach, nv, dia_ban.id, _pdf('don 1 da ky'))
    kb = may_khach.post(f'/api/v1/don/{d["id"]}/ky-bu', headers=nv, json={'phien_ban': 2, 'chu_ky': ky, 'don': don2}).json()
    assert kb['co_chu_ky'] and kb['ky_bu_luc'] and kb['ngay_luu'] == d['ngay_luu'] and kb['tep']['don'] == don2
    assert may_khach.post(f'/api/v1/don/{d["id"]}/ky-bu', headers=nv, json={'phien_ban': 2, 'chu_ky': ky, 'don': don2}).status_code == 409
    # danh sách, tệp, in cả ngày
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv).json()
    assert [x['id'] for x in ds['ds']] == [d['id']] and ds['tong'] == {'don': 1, 'thua': 1, 'thieu_cccd': 0, 'thieu_chu_ky': 0,
                                                                         'chua_chuyen': 1,
                                                                         'ngoai_ds': None}   # địa bàn thử chưa có Bước 1 (#591)
    t = may_khach.get(f'/api/v1/don/{d["id"]}/tep/don', headers=nv)
    assert t.status_code == 200 and t.headers['content-type'] == 'application/pdf' and t.content.startswith(b'%PDF')
    p = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don/in?ngay={d["ngay_luu"]}', headers=nv)
    from pypdf import PdfReader
    assert p.status_code == 200 and len(PdfReader(io.BytesIO(p.content)).pages) == 4 and p.headers['X-BaNin-Thieu'] == '0'
    # chuyển → việc OCR đơn ĐKĐĐ của thôn
    c = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don/chuyen', headers=nv, json={'ngay': d['ngay_luu']})
    assert c.status_code == 200 and c.json()['so_don'] == 1
    v = phien.get(M.Job, c.json()['viec'][0]['id'])
    assert v.khoa_trung == 'ocr:ddk_thon_mot'
    assert v.tham_so['loai_ho_so'] == 'ddk' and [t['ten'] for t in v.tham_so['ho_so'][0]['tep']] == ['12345.23.67 - GCN.pdf',
                                                                                                     '12345.23.67 - GT.pdf']
    # hủy đơn đã chuyển (18/11/2026 — như Xóa đơn trên máy): việc OCR còn chờ bỏ đơn ra (hết đơn → hủy việc)
    h = may_khach.delete(f'/api/v1/don/{d["id"]}?phien_ban=4', headers=nv).json()
    assert h['trang_thai'] == 'huy' and h['go_ocr']['bo_khoi_viec'] is True


def test_don_huy_va_quyen(may_khach, vao, nv, dia_ban):
    xem = vao('xem2@gmail.com', quyen={dia_ban.id: 'xem'})
    sha = _tai(may_khach, nv, dia_ban.id, _pdf('don h'))
    assert may_khach.put(f'/api/v1/dia-ban/{dia_ban.id}/tep/{sha}', headers=xem, content=_pdf('don h')).status_code == 403
    d = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json={
        'ma_khach': 'app-don-h001', 'ma': '12345.5.6', 'thon': 'Thôn Hai', 'tep': {'don': sha}}).json()
    assert may_khach.delete(f'/api/v1/don/{d["id"]}?phien_ban=1', headers=xem).status_code == 403
    assert may_khach.delete(f'/api/v1/don/{d["id"]}?phien_ban=1', headers=nv).json()['trang_thai'] == 'huy'
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=xem).json()['ds'] == []


def test_don_cung_dia_ban_xem_sua_cua_nhau_khong_xoa(may_khach, vao, nv, dia_ban, phien):
    """24/11/2026 (người dùng: "Cùng địa bàn xem và sửa hồ sơ của nhau ở tiếp nhận và nhập đơn, không xoá" — trước đó, từ 17/11/2026,
    đơn của ai người đó thấy): ai có quyền ở địa bàn thấy / mở / in / sửa / ký bù / bổ sung CCCD / chuyển mọi đơn của địa bàn, mỗi đơn
    kèm người làm, ô Người làm + lọc `nguoi`; người lưu giữ nguyên, nhật ký ghi người sửa; Hủy chỉ người lưu + quản trị viên (403);
    người khác địa bàn → 403."""
    from pypdf import PdfReader
    nv2 = vao('nv2@gmail.com', quyen={dia_ban.id: 'sua'})
    sep = vao('sep@gmail.com', vai='admin')
    khac = M.Locality(ma='tinh_t/xa_khac3', ten_tinh='Tỉnh T', ten_xa='Xã Khác')
    phien.add(khac)
    phien.commit()
    la = vao('la3@gmail.com', quyen={khac.id: 'sua'})
    id_cua = {e: phien.execute(select(M.User.id).where(M.User.email == f'{e}@gmail.com')).scalar_one() for e in ('nv', 'nv2')}
    url = f'/api/v1/dia-ban/{dia_ban.id}/don'
    sha = _tai(may_khach, nv, dia_ban.id, _pdf('don a'))
    _tai(may_khach, nv2, dia_ban.id, _pdf('don a'))

    def luu(h, ma_khach, ma, ten, **them):
        r = may_khach.post(url, headers=h, json={'ma_khach': ma_khach, 'ma': ma, 'thon': 'Thôn Một', 'ho_ten': ten, 'so_thua': 1,
                                                 'nguon': 'may_tinh', 'tep': {'don': sha}, **them})
        assert r.status_code in (200, 201), r.text
        return r.json()
    a, b = luu(nv, 'may-don-a001', '12345.1.1', 'Nguyễn Văn Giả'), luu(nv2, 'may-don-b001', '12345.1.2', 'Trần Thị Giả')
    ngay = a['ngay_luu']
    # mỗi người thấy đơn của cả hai, kèm người làm; lọc một người; tìm; đơn chưa ký (điện thoại); In cả ngày của mọi người
    ds = may_khach.get(url, headers=nv).json()
    assert [(x['id'], x['nguoi_lam'], x['nguoi_dung_id']) for x in ds['ds']] == [(b['id'], 'nv2', id_cua['nv2']), (a['id'], 'nv', id_cua['nv'])]
    assert ds['xem_tat_ca'] is True and ds['cac_ngay'] == [{'ngay': ngay, 'so': 2}] and ds['tong']['don'] == 2
    assert ds['nguoi_lam'] == [{'id': id_cua['nv'], 'ten': 'nv', 'so': 1}, {'id': id_cua['nv2'], 'ten': 'nv2', 'so': 1}]
    loc = may_khach.get(f'{url}?nguoi={id_cua["nv2"]}', headers=nv).json()
    assert [x['id'] for x in loc['ds']] == [b['id']] and loc['cac_ngay'] == [{'ngay': ngay, 'so': 1}]
    assert [x['nguoi_lam'] for x in may_khach.get(f'{url}/tim?tu=Giả', headers=nv).json()['ds']] == ['nv2', 'nv']
    assert {x['id'] for x in may_khach.get(f'{url}/chua-ky', headers=nv).json()['ds']} == {a['id'], b['id']}
    so_trang = lambda r: len(PdfReader(io.BytesIO(r.content)).pages)      # noqa: E731
    assert so_trang(may_khach.get(f'{url}/in?ngay={ngay}', headers=nv)) == 2 * so_trang(may_khach.get(f'{url}/in?ngay={ngay}&nguoi={id_cua["nv"]}', headers=nv))
    # mở / tệp / mở để sửa đơn của nv2
    cua_b = f'/api/v1/don/{b["id"]}'
    assert may_khach.get(cua_b, headers=nv).json()['ho_ten'] == 'Trần Thị Giả'
    r = may_khach.get(f'{cua_b}/tep/don', headers=nv)
    assert r.status_code == 200 and r.headers['cache-control'] == 'private, no-store'      # của người khác: không đệm, lần xem lại cũng tới máy chủ
    assert may_khach.get(f'{cua_b}/tep/don', headers=nv).status_code == 200               # cùng giờ: không thêm dòng (BM-7)
    r = may_khach.get(f'{cua_b}/tep/don', headers=nv2)
    assert r.status_code == 200 and r.headers['cache-control'] == 'private, max-age=600'  # đơn của mình: đệm như cũ
    xem = phien.execute(select(M.AuditLog.nguoi_dung_id, M.AuditLog.sau).where(M.AuditLog.doi_tuong == 'don_dkdd', M.AuditLog.hanh_dong == 'xem_giay_to',
                                                                        M.AuditLog.doi_tuong_id == str(b['id'])).order_by(M.AuditLog.id)).all()
    assert [tuple(x) for x in xem] == [(id_cua[e], {'ma': '12345.1.2', 'giay': 'PDF đơn'}) for e in ('nv', 'nv2')]    # ai xem, mỗi người mỗi giờ một dòng
    mo = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/mo-da-luu', headers=nv, json={'id': str(b['id'])})
    assert mo.status_code in (200, 422), mo.text           # đơn thử lưu không kèm ô nhập → 422 khong_co_form, không còn 404
    assert mo.status_code == 200 or mo.json()['ma'] == 'khong_co_form'
    # sửa đơn của nv2 (lưu lại cùng ma_khach): người lưu giữ nguyên, nhật ký ghi nv; phien_ban cũ → 409 du_lieu_doi
    r = luu(nv, 'may-don-b001', '12345.1.2', 'Trần Thị Sửa', phien_ban=1)
    assert r['phien_ban'] == 2 and r['ho_ten'] == 'Trần Thị Sửa'
    r = may_khach.post(url, headers=nv2, json={'ma_khach': 'may-don-b001', 'ma': '12345.1.2', 'thon': 'Thôn Một', 'tep': {'don': sha},
                                               'phien_ban': 1})
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    assert phien.get(M.RegistrationForm, b['id']).nguoi_dung_id == id_cua['nv2']
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'don_dkdd', M.AuditLog.doi_tuong_id == str(b['id']),
                                              M.AuditLog.hanh_dong == 'sua')).scalars().one()
    assert nk.nguoi_dung_id == id_cua['nv']
    # mã vẫn không trùng trong cả địa bàn — đơn của người khác giờ báo đủ như đơn của mình
    r = may_khach.post(url, headers=nv, json={'ma_khach': 'may-don-a002', 'ma': '12345.1.2', 'thon': 'Thôn Một', 'tep': {'don': sha}})
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma' and r.json()['hien_tai']['id'] == b['id']
    # ký bù trên điện thoại (chữ ký chờ) + ký bù đơn của nv2
    png = b'\x89PNG\r\n\x1a\n chu ky gia'
    assert may_khach.post(f'{cua_b}/chu-ky-cho', headers=nv, files={'anh': ('k.png', png, 'image/png')}).json()['cho_ghep'] is True
    ky = _tai(may_khach, nv, dia_ban.id, png)
    r = may_khach.post(f'{cua_b}/ky-bu', headers=nv, json={'phien_ban': 3, 'chu_ky': ky, 'don': sha})
    assert r.status_code == 200 and r.json()['co_chu_ky'], r.text
    # hủy: chỉ người lưu + quản trị viên
    r = may_khach.delete(f'{cua_b}?phien_ban=4', headers=nv)
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen'
    assert may_khach.get(cua_b, headers=nv2).json()['trang_thai'] == 'da_luu'
    # người khác địa bàn
    assert may_khach.get(cua_b, headers=la).status_code == 403
    assert may_khach.get(url, headers=la).status_code == 403
    # chuyển vào OCR: nv chuyển cả đơn của nv2
    c = may_khach.post(f'{url}/chuyen', headers=nv, json={'ngay': ngay})
    assert c.status_code == 200 and c.json()['so_don'] == 2
    # đơn đã chuyển của người khác: sửa không đụng OCR (họ tên) được; sửa phải gỡ kết quả OCR (đổi thôn, Bổ sung CCCD — như Thu hồi ở
    # Tiếp nhận) chỉ người lưu + quản trị viên (kiểm chéo 24/11/2026)
    pb = lambda: phien.get(M.RegistrationForm, b['id']).phien_ban                 # noqa: E731
    phien.expire_all()
    r = luu(nv, 'may-don-b001', '12345.1.2', 'Trần Thị Sửa Lại', phien_ban=pb())
    assert r['trang_thai'] == 'da_chuyen' and 'go_ocr' not in r
    phien.expire_all()
    r = may_khach.post(url, headers=nv, json={'ma_khach': 'may-don-b001', 'ma': '12345.1.2', 'thon': 'Thôn Hai', 'ho_ten': 'Trần Thị Giả',
                                              'so_thua': 1, 'nguon': 'may_tinh', 'tep': {'don': sha}, 'phien_ban': pb()})
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen', r.text
    cccd = _tai(may_khach, nv, dia_ban.id, _pdf('cccd b'))
    r = may_khach.post(f'{cua_b}/bo-sung-cccd', headers=nv, json={'phien_ban': pb(), 'cccd': cccd})
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen', r.text
    phien.expire_all()
    assert phien.get(M.RegistrationForm, b['id']).trang_thai == 'da_chuyen' and phien.get(M.RegistrationForm, b['id']).thon == 'Thôn Một'
    _tai(may_khach, nv2, dia_ban.id, _pdf('cccd b'))
    r = may_khach.post(f'{cua_b}/bo-sung-cccd', headers=nv2, json={'phien_ban': pb(), 'cccd': cccd})
    assert r.status_code == 200 and r.json()['trang_thai'] == 'da_luu' and r.json()['go_ocr'], r.text
    assert may_khach.delete(f'/api/v1/don/{a["id"]}?phien_ban=2', headers=nv).json()['trang_thai'] == 'huy'
    phien.expire_all()
    assert may_khach.delete(f'{cua_b}?phien_ban={pb()}', headers=sep).json()['trang_thai'] == 'huy'


# ------------------------------------------------------------------------------------------------------------ mã ghép
def test_ma_ghep_mot_lan(may_khach, nv, dia_ban, phien):
    r = may_khach.post('/api/v1/ma-ghep', headers=nv, json={'dia_ban_id': dia_ban.id})
    assert r.status_code == 201 and r.json()['giay'] == 600
    ma = r.json()['ma']
    tb = {'ten': 'Điện thoại B', 'loai': 'android'}
    d = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': tb})
    assert d.status_code == 200 and d.json()['nguoi']['email'] == 'nv@gmail.com' and d.json()['dia_ban_id'] == dia_ban.id
    h = {'Authorization': f'Bearer {d.json()["phien"]}'}
    assert _tao(may_khach, h, dia_ban.id)['thiet_bi']['ten'] == 'Điện thoại B'
    assert may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': tb}).json()['ma'] == 'token_sai'     # dùng rồi
    ma2 = may_khach.post('/api/v1/ma-ghep', headers=nv, json={}).json()['ma']
    phien.execute(update(M.PairingCode).values(het_han_luc=M.func.now() - __import__('datetime').timedelta(minutes=1))
                  .where(M.PairingCode.dung_luc.is_(None)))
    phien.commit()
    assert may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma2, 'thiet_bi': tb}).status_code == 401
    assert may_khach.post('/api/v1/ma-ghep', json={}).status_code == 401
    q = may_khach.post('/api/v1/ma-ghep', headers=nv, json={'dia_ban_id': dia_ban.id, 'goc': 'https://may.chu.thu'}).json()
    assert q['lien_ket'] == f'https://may.chu.thu/?ghep={q["ma"]}' and q['qr'].startswith('data:image/png;base64,')
    assert may_khach.post('/api/v1/ma-ghep', headers=nv, json={'goc': 'javascript:alert(1)'}).status_code == 422


def test_ma_ghep_trang_ho_so_dien_thoai_web_chup_ho_so(may_khach, nv, dia_ban):
    """Mã ghép của trang Tiếp nhận (19/11/2026 — iPhone chưa có app): trang 'ho_so' → /lam-viec/chup?muc=ho_so&ghep=, camera thường mở
    trang Điện thoại của bản web ở mục Hồ sơ. Thiết bị web đổi mã lấy phiên cùng người rồi làm trọn một hồ sơ như app Bá Nin Quét."""
    q = may_khach.post('/api/v1/ma-ghep', headers=nv, json={'dia_ban_id': dia_ban.id, 'goc': 'https://may.chu.thu', 'trang': 'ho_so'}).json()
    assert q['lien_ket'] == f'https://may.chu.thu/lam-viec/chup?muc=ho_so&ghep={q["ma"]}'
    d = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': q['ma'], 'thiet_bi': {'ten': 'iPhone · Safari', 'loai': 'web'}})
    assert d.status_code == 200 and d.json()['dia_ban_id'] == dia_ban.id
    dt = {'Authorization': f'Bearer {d.json()["phien"]}'}
    h = _tao(may_khach, dt, dia_ban.id)
    assert h['thiet_bi']['ten'] == 'iPhone · Safari'
    assert _du(may_khach, dt, h['id'])['trang_thai'] == 'cho_chuyen'
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan', headers=nv, params={'cua_toi': 1}).json()['ho_so']
    assert [x['id'] for x in ds] == [h['id']]                    # cùng tài khoản với máy tính tạo mã


def test_viec_ocr_khoa_theo_phien_gop_hoac_cho(may_khach, nv, dia_ban, phien):
    """Việc OCR mang khoa_trung 'ocr:<mã phiên>' (như lệnh OCR mới của máy thợ): lần chuyển sau khi việc còn chờ → gộp hồ sơ vào việc đó;
    việc đã được máy thợ nhận → 409 dang_ocr, không hồ sơ nào đổi trạng thái."""
    a = _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, a['id'], 'AB 44444441')
    ngay = may_khach.get(f'/api/v1/tiep-nhan/{a["id"]}', headers=nv).json()['ngay']
    v1 = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay}).json()['viec'][0]['id']
    viec = phien.get(M.Job, v1)
    assert viec.khoa_trung == 'ocr:ocr_thon_mot'
    b = _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, b['id'], 'AB 44444442')
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay})
    assert r.status_code == 200 and r.json()['viec'][0]['id'] == v1
    phien.expire_all()
    assert [h['ma'] for h in phien.get(M.Job, v1).tham_so['ho_so']] == ['AB 44444441', 'AB 44444442']
    # máy thợ nhận việc → thôn đang chạy OCR: lần chuyển kế tiếp bị từ chối, hồ sơ vẫn chờ chuyển
    phien.execute(update(M.Job).where(M.Job.id == v1).values(trang_thai='dang_lam'))
    phien.commit()
    c = _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, c['id'], 'AB 44444443')
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay})
    assert r.status_code == 409 and r.json()['ma'] == 'dang_ocr' and r.json()['thon'] == ['Thôn Một']
    assert may_khach.get(f'/api/v1/tiep-nhan/{c["id"]}', headers=nv).json()['trang_thai'] == 'cho_chuyen'
    # thôn khác không bị chặn
    d = _tao(may_khach, nv, dia_ban.id, 'Thôn Hai')
    _du(may_khach, nv, d['id'], 'AB 44444444')
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/chuyen', headers=nv, json={'ngay': ngay, 'ids': [d['id']]})
    assert r.status_code == 200 and phien.get(M.Job, r.json()['viec'][0]['id']).khoa_trung == 'ocr:ocr_thon_hai'


def test_don_khong_dung_duoc_tep_cua_dia_ban_khac(may_khach, vao, nv, dia_ban, phien):
    """Biết sha256 của một tệp ở địa bàn A (ảnh CCCD…) không đủ để gắn vào đơn ở địa bàn B rồi tải về: tep/thieu ở B báo thiếu (không lộ
    kho có tệp), lưu đơn / ký bù ở B với sha256 đó → 409 thieu_tep, kể cả người có quyền ở cả hai địa bàn; tải nội dung lên ở B rồi thì được."""
    b = M.Locality(ma='tinh_t/xa_b', ten_tinh='Tỉnh T', ten_xa='Xã B')
    phien.add(b)
    phien.flush()
    phien.add(M.Hamlet(dia_ban_id=b.id, ten='Thôn B', thu_tu=1))
    phien.commit()
    nguoi_b = vao('b@gmail.com', quyen={b.id: 'sua'})
    hai_noi = vao('hai@gmail.com', quyen={b.id: 'sua', dia_ban.id: 'sua'})
    cccd = _pdf('cccd cua dia ban A')
    sha = _tai(may_khach, nv, dia_ban.id, cccd)
    don_b = _tai(may_khach, nguoi_b, b.id, _pdf('don cua dia ban B'))
    assert may_khach.post(f'/api/v1/dia-ban/{b.id}/tep/thieu', headers=nguoi_b, json={'sha256': [sha, don_b]}).json()['thieu'] == [sha]
    than = {'ma_khach': 'b-don-0001', 'ma': '12345.9.9', 'thon': 'Thôn B', 'tep': {'don': don_b, 'cccd': sha}}
    for h in (nguoi_b, hai_noi):
        r = may_khach.post(f'/api/v1/dia-ban/{b.id}/don', headers=h, json=than)
        assert r.status_code == 409 and r.json()['ma'] == 'thieu_tep' and r.json()['thieu'] == [sha]
    d = may_khach.post(f'/api/v1/dia-ban/{b.id}/don', headers=nguoi_b, json={**than, 'tep': {'don': don_b}}).json()
    r = may_khach.post(f'/api/v1/don/{d["id"]}/ky-bu', headers=nguoi_b, json={'phien_ban': d['phien_ban'], 'chu_ky': sha, 'don': don_b})
    assert r.status_code == 409 and r.json()['ma'] == 'thieu_tep'
    # người ở B tự có tệp đó (tải đủ nội dung lên) thì dùng được
    assert _tai(may_khach, nguoi_b, b.id, cccd) == sha
    r = may_khach.post(f'/api/v1/dia-ban/{b.id}/don', headers=nguoi_b, json=than)
    assert r.status_code == 200 and r.json()['tep']['cccd'] == sha


# ------------------------------------------------------------------------------------------------------------ cấu hình cho app
def test_cau_hinh_app_dung_khuon_8510_tu_csdl(may_khach, vao, nv, dia_ban, phien):
    phien.execute(update(M.Locality).where(M.Locality.id == dia_ban.id).values(cau_hinh={
        'ma_xa': '99999', 'dia_chi_2_cap': {'xa_moi': 'Xã Q', 'tinh_moi': 'Tỉnh T', 'xa_cu': ['Xã Cũ Giả']}, 'da_lam': {'file': 'x.xlsx'}}))
    phien.execute(update(M.Hamlet).where(M.Hamlet.dia_ban_id == dia_ban.id, M.Hamlet.ten == 'Thôn Một')
                  .values(to_ban_do=['12', '13'], thon_cu={'Thôn Cũ Giả': ['5']}))
    phien.commit()
    r = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/cau-hinh-app', headers=nv)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d['dang_lam'] == 'tinh_t/xa_q' and len(d['dia_ban']) == 1 and d['phien_ban'] >= 1 and d['tao_luc']
    a = d['dia_ban'][0]
    assert (a['ma'], a['tinh'], a['xa'], a['ma_xa']) == ('tinh_t/xa_q', 'Tỉnh T', 'Xã Q', '99999')
    assert a['thon'] == ['Thôn Một', 'Thôn Hai'] and a['xa_cu'] == ['Xã Cũ Giả'] and a['xa_moi'] == 'Xã Q'
    assert a['to_ban_do'] == {'Thôn Một': ['12', '13']} and a['thon_cu'] == {'Thôn Một': {'Thôn Cũ Giả': ['5']}}
    la = vao('la@gmail.com')                                            # không có quyền ở địa bàn này
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/cau-hinh-app', headers=la).status_code == 403
    assert may_khach.get('/api/v1/dia-ban/999999/cau-hinh-app', headers=nv).status_code == 404


# ------------------------------------------------------------------------------------------------------------ bốn việc của 8510
def test_dung_gt_ho_so_khac_va_cho_bo_sung(may_khach, vao, nv, dia_ban):
    # máy khác của CÙNG tài khoản; hồ sơ của người khác cùng địa bàn cũng hiện (24/11/2026 — test_cung_dia_ban_xem_sua_ho_so_cua_nhau_khong_xoa)
    khac = vao('nv@gmail.com', thiet_bi={'ten': 'Điện thoại B', 'loai': 'android'})
    nguon = _tao(may_khach, khac, dia_ban.id)
    _du(may_khach, khac, nguon['id'], ma='AB 11111111', gt=2)            # hồ sơ của máy khác, đã Hoàn tất, có 2 trang GT
    nguoi_khac = vao('nv2@gmail.com', quyen={dia_ban.id: 'sua'})
    cua_khac = _tao(may_khach, nguoi_khac, dia_ban.id)
    _du(may_khach, nguoi_khac, cua_khac['id'], ma='AB 99999999', gt=2)
    khong_gt = _tao(may_khach, nv, dia_ban.id)
    assert _trang(may_khach, nv, khong_gt['id'], 'GCN', op='op-kg-0000001').status_code == 200
    dich = _tao(may_khach, nv, dia_ban.id)
    assert _trang(may_khach, nv, dich['id'], 'GCN', op='op-dich-000001').status_code == 200
    ds = may_khach.get(f'/api/v1/tiep-nhan/{dich["id"]}/nguon-gt', headers=nv).json()['ho_so']
    assert [x['id'] for x in ds] == [cua_khac['id'], nguon['id']] and ds[1]['so_gt'] == 2
    assert ds[1]['thiet_bi'] == 'Điện thoại B' and not ds[1]['cua_toi']
    r = may_khach.post(f'/api/v1/tiep-nhan/{dich["id"]}/gt-tu/{khong_gt["id"]}', headers=nv, json={})
    assert r.status_code == 409 and r.json()['ma'] == 'nguon_sai'
    r = may_khach.post(f'/api/v1/tiep-nhan/{dich["id"]}/gt-tu/{nguon["id"]}', headers=nv, json={})
    assert r.status_code == 200, r.text
    hs = r.json()
    assert hs['gt_chep_tu'] == nguon['id'] and hs['so_trang'] == {'GCN': 1, 'GT': 2}
    assert [t['stt'] for t in hs['trang'] if t['loai'] == 'GT'] == [1, 2]
    lai = may_khach.post(f'/api/v1/tiep-nhan/{dich["id"]}/gt-tu/{nguon["id"]}', headers=nv, json={})   # gửi lại: không chép lần hai
    assert lai.status_code == 200 and lai.json()['so_trang']['GT'] == 2
    gt1 = [t for t in hs['trang'] if t['loai'] == 'GT'][0]['id']
    goc = may_khach.get(f'/api/v1/tiep-nhan/{dich["id"]}/trang/{gt1}/anh', headers=nv)          # cùng tệp với trang GT của nguồn
    assert goc.status_code == 200 and goc.content[:3] == b'\xff\xd8\xff'
    # chụp bổ sung: hồ sơ chưa chuyển (cả đang chụp — bỏ bước Hoàn tất 20/11/2026) của mọi máy, hôm nay
    bs = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/bo-sung', headers=nv).json()
    assert {x['id'] for x in bs['ho_so']} == {nguon['id'], khong_gt['id'], dich['id'], cua_khac['id']}
    x = next(x for x in bs['ho_so'] if x['id'] == nguon['id'])
    assert x['thiet_bi'] == 'Điện thoại B' and not x['cua_toi']
    assert next(x for x in may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/bo-sung', headers=khac).json()['ho_so']
                if x['id'] == nguon['id'])['cua_toi']
    mo = may_khach.post(f'/api/v1/tiep-nhan/{nguon["id"]}/mo-lai', headers=nv, json={}).json()
    assert mo['trang_thai'] == 'dang_chup' and mo['mo_lai']


def test_don_dang_mo_anh_dien_thoai_ket_qua_may_tinh(may_khach, vao, nv, dia_ban, phien):
    trong = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json()
    assert trong == {'id': None}
    m = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={}).json()
    assert m['id'] and m['anh'] == {} and not m['dong']
    dt = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json()        # điện thoại (cùng người) thấy đơn đang mở
    assert dt['id'] == m['id']
    jpg = _jpeg((120, 130, 140))
    r = may_khach.post(f'/api/v1/don-mo/{m["id"]}/anh', headers=nv, data={'loai': 'truoc'},
                       files={'anh': ('a.jpg', jpg, 'image/jpeg')})
    assert r.status_code == 200 and r.json()['anh'] == {'truoc': {'cat': False}} and r.json()['rev'] == m['rev'] + 1
    r = may_khach.post(f'/api/v1/don-mo/{m["id"]}/anh', headers=nv, data={'loai': 'sau'},
                       files={'anh': ('a.txt', b'khong phai anh', 'text/plain')})
    assert r.status_code == 415
    goc = may_khach.get(f'/api/v1/don-mo/{m["id"]}/anh/truoc', headers=nv)
    assert goc.status_code == 200 and goc.content == jpg
    sha = hashlib.sha256(jpg).hexdigest()
    # máy tính ghi kết quả xử lý; kết quả của ảnh cũ (sha lệch) bị bỏ
    k = may_khach.put(f'/api/v1/don-mo/{m["id"]}/ket-qua', headers=nv, json={
        'anh': {'truoc': {'sha256': sha, 'cat': True}, 'sau': {'sha256': '0' * 64, 'cat': True}},
        'cccd': {'so': '000000000000', 'ho_ten': 'NGUYỄN VĂN GIẢ', 'nguon': 'qr'}}).json()
    assert k['anh'] == {'truoc': {'cat': True}} and k['cccd']['ho_ten'] == 'NGUYỄN VĂN GIẢ' and k['anh_goc']['truoc']['sha256'] == sha
    # người khác cùng địa bàn (27/11/2026 — theo quyền địa bàn): điện thoại của họ không nhận đơn này (đơn đang mở theo người), nhưng xem
    # (quyền xem) / sửa (quyền sửa) được; đóng chỉ người mở + quản trị viên; khác địa bàn 403
    khac = vao('nv3@gmail.com', quyen={dia_ban.id: 'sua'})
    chi_xem = vao('nv4@gmail.com', quyen={dia_ban.id: 'xem'})
    ngoai = vao('nv5@gmail.com')
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=khac).json() == {'id': None}
    g = may_khach.get(f'/api/v1/don-mo/{m["id"]}/anh/truoc', headers=khac)
    assert g.status_code == 200 and g.content == jpg
    assert may_khach.get(f'/api/v1/don-mo/{m["id"]}', headers=chi_xem).json()['anh_goc']['truoc']['sha256'] == sha
    assert may_khach.post(f'/api/v1/don-mo/{m["id"]}/anh', headers=chi_xem, data={'loai': 'chu_ky'},
                          files={'anh': ('k.jpg', jpg, 'image/jpeg')}).status_code == 403
    assert may_khach.get(f'/api/v1/don-mo/{m["id"]}', headers=ngoai).status_code == 403
    r = may_khach.post(f'/api/v1/don-mo/{m["id"]}/dong', headers=khac)
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen'
    r = may_khach.post(f'/api/v1/don-mo/{m["id"]}/anh', headers=khac, data={'loai': 'chu_ky'}, files={'anh': ('k.jpg', jpg, 'image/jpeg')})
    assert r.status_code == 200 and set(r.json()['anh']) == {'truoc', 'chu_ky'}
    # mở lại đúng id → vẫn đơn đó; xóa ảnh mặt trước → mất cả họ tên đã đọc; đóng → điện thoại không còn đơn
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={'id': m['id']}).json()['id'] == m['id']
    x = may_khach.delete(f'/api/v1/don-mo/{m["id"]}/anh/truoc', headers=nv).json()
    assert x['anh'] == {'chu_ky': {'cat': False}} and x['cccd']['ho_ten'] == ''
    assert may_khach.post(f'/api/v1/don-mo/{m["id"]}/dong', headers=nv).json() == {'ok': True}
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json() == {'id': None}
    r = may_khach.post(f'/api/v1/don-mo/{m["id"]}/anh', headers=nv, data={'loai': 'chu_ky'},
                       files={'anh': ('k.jpg', jpg, 'image/jpeg')})
    assert r.status_code == 409 and r.json()['ma'] == 'da_dong'
    # nhật ký mọi lệnh ghi (không số / họ tên CCCD) + lượt xem ảnh CCCD (của mình lẫn người khác — BM-7)
    phien.expire_all()
    nk = phien.execute(select(M.AuditLog.hanh_dong, M.AuditLog.email, M.AuditLog.truoc, M.AuditLog.sau)
                       .where(M.AuditLog.doi_tuong == 'don_mo', M.AuditLog.doi_tuong_id == str(m['id'])).order_by(M.AuditLog.id)).all()
    e, k, t = 'nv@gmail.com', 'nv3@gmail.com', {'anh': 'Mặt trước CCCD'}
    xem = {'giay': 'Mặt trước CCCD'}
    assert [tuple(x) for x in nk] == [
        ('them', e, None, None), ('gui_anh', e, None, t), ('xem_giay_to', e, None, xem),
        ('ghi_ket_qua', e, None, {'anh': ['Mặt trước CCCD', 'Mặt sau CCCD'], 'doc_the': True}),
        ('xem_giay_to', k, None, xem), ('gui_anh', k, None, {'anh': 'Chữ ký'}), ('mo_lai', e, None, None), ('xoa_anh', e, t, None), ('dong', e, None, None)]
    assert 'GIẢ' not in str(nk)
    moi = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={'id': m['id']}).json()    # đã đóng → đơn mới
    assert moi['id'] != m['id']


def test_don_dang_mo_qua_24_gio_het_han(may_khach, vao, nv, dia_ban, phien):
    """Đơn đang mở không đổi quá 24 giờ (rời tab / F5 không đóng): điện thoại không thấy; lần mở đơn kế tiếp (của bất kỳ ai) đóng nó,
    mở lại đúng id cũ → đơn mới. Đơn còn trong hạn (bản nháp mở lại sau F5) vẫn dùng lại được."""
    from datetime import timedelta
    khac = vao('nv3@gmail.com', quyen={dia_ban.id: 'sua'})
    cu = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={}).json()
    cua_khac = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=khac, json={}).json()
    # 23 giờ: còn hạn — mở lại đúng id giữ đơn (bản nháp sau F5)
    phien.execute(update(M.OpenForm).where(M.OpenForm.id == cu['id']).values(sua_luc=M.func.now() - timedelta(hours=23)))
    phien.commit()
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json()['id'] == cu['id']
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={'id': cu['id']}).json()['id'] == cu['id']
    # 25 giờ: hết hạn — điện thoại không thấy, chưa ai mở đơn thì dòng vẫn chưa đóng
    phien.execute(update(M.OpenForm).where(M.OpenForm.id.in_([cu['id'], cua_khac['id']]))
                  .values(sua_luc=M.func.now() - timedelta(hours=25)))
    phien.commit()
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json() == {'id': None}
    assert may_khach.get(f'/api/v1/don-mo/{cu["id"]}', headers=nv).json()['dong'] is False
    moi = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={'id': cu['id']}).json()
    assert moi['id'] != cu['id'] and not moi['dong']
    assert may_khach.get(f'/api/v1/don-mo/{cu["id"]}', headers=nv).json()['dong'] is True
    assert may_khach.get(f'/api/v1/don-mo/{cua_khac["id"]}', headers=khac).json()['dong'] is True    # đơn bỏ dở của người khác cũng đóng
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json()['id'] == moi['id']


def test_ky_bu_dien_thoai_chu_ky_cho_may_tinh_ghep(may_khach, nv, dia_ban):
    don = _tai(may_khach, nv, dia_ban.id, _pdf('don may tinh'))
    d = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json={
        'ma_khach': 'may-don-0001', 'ma': '12345.7.8', 'thon': 'Thôn Một', 'ho_ten': 'Trần Thị Giả', 'so_thua': 1, 'nguon': 'may_tinh',
        'tep': {'don': don}}).json()
    dt = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json={
        'ma_khach': 'app-don-0009', 'ma': '12345.7.9', 'thon': 'Thôn Một', 'nguon': 'dien_thoai', 'tep': {'don': don}}).json()
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don/chua-ky', headers=nv).json()['ds']
    assert [x['id'] for x in ds] == [d['id']] and ds[0]['ho_ten'] == 'Trần Thị Giả' and ds[0]['so_thua'] == 1
    png = b'\x89PNG\r\n\x1a\n chu ky gia'
    r = may_khach.post(f'/api/v1/don/{dt["id"]}/chu-ky-cho', headers=nv, files={'anh': ('k.png', png, 'image/png')})
    assert r.status_code == 409 and r.json()['ma'] == 'don_dien_thoai'
    r = may_khach.post(f'/api/v1/don/{d["id"]}/chu-ky-cho', headers=nv, files={'anh': ('k.png', png, 'image/png')})
    assert r.status_code == 200 and r.json()['cho_ghep'] and r.json()['ma'] == '12345.7.8'
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don/chua-ky', headers=nv).json()['ds'] == []    # vừa ký: không còn trong danh sách
    mot = may_khach.get(f'/api/v1/don/{d["id"]}', headers=nv).json()
    assert mot['chu_ky_cho'] and mot['chu_ky_cho_boi'] == 'Điện thoại A' and not mot['co_chu_ky']
    t = may_khach.get(f'/api/v1/don/{d["id"]}/tep/chu_ky_cho', headers=nv)
    assert t.status_code == 200 and t.content == png and t.headers['content-type'] == 'image/png'
    # máy tính dựng lại đơn kèm chữ ký → ký bù xóa chữ ký chờ
    ky = _tai(may_khach, nv, dia_ban.id, b'\x89PNG chu ky da chuan')
    don2 = _tai(may_khach, nv, dia_ban.id, _pdf('don may tinh da ky'))
    kb = may_khach.post(f'/api/v1/don/{d["id"]}/ky-bu', headers=nv,
                        json={'phien_ban': mot['phien_ban'], 'chu_ky': ky, 'don': don2}).json()
    assert kb['co_chu_ky'] and not kb['chu_ky_cho']
    r = may_khach.post(f'/api/v1/don/{d["id"]}/chu-ky-cho', headers=nv, files={'anh': ('k.png', png, 'image/png')})
    assert r.status_code == 409 and r.json()['ma'] == 'da_ky'
