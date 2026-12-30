"""Hàng đợi việc có hạn thuê của máy chủ trung tâm: xếp việc, nhận (mỗi việc một máy), gia hạn, máy chết thì việc về hàng đợi, máy cũ
không ghi đè được, giới hạn số lần nhận, hủy, quyền, gửi lại không trùng, sự kiện."""

import json

import pytest
from sqlalchemy import delete, func, select, text

from trung_tam import mo_hinh as M
from trung_tam import viec as V

from . import http_that


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P')
    phien.add(db)
    phien.commit()
    return db


@pytest.fixture
def nguoi(vao, dia_ban):
    """Một nhân viên có quyền sửa + hai máy làm việc (hai thiết bị của quản trị viên)."""
    return {'nv': vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}),
            'tho1': vao('admin@gmail.com', 'admin', thiet_bi={'ten': 'Máy thợ 1', 'loai': 'windows'}),
            'tho2': vao('admin@gmail.com', 'admin', thiet_bi={'ten': 'Máy thợ 2', 'loai': 'windows'})}


def _tao(kh, h, db_id, loai='ocr', **kw):
    return kh.post(f'/api/v1/dia-ban/{db_id}/viec', headers=h, json={'loai': loai, **kw})


def _nhan(kh, h, loai=('ocr',), **kw):
    r = kh.post('/api/v1/viec/nhan', headers=h, json={'loai': list(loai), **kw})
    assert r.status_code == 200, r.text
    return r.json()['viec']


def _het_han(phien, id_):
    """Giả máy làm việc chết: hạn thuê lùi về quá khứ (now() trong test đứng yên theo giao dịch ngoài)."""
    phien.execute(text("UPDATE viec SET han_thue = now() - interval '1 second' WHERE id = :i"), {'i': id_})
    phien.commit()


def _su_kien(kh, h):
    r = kh.get('/api/v1/su-kien?tu=0&mot_lan=1', headers=h)
    ds = []
    for khoi in r.text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong:
            ds.append({'loai': dong['event'], **json.loads(dong['data'])})
    return [s for s in ds if s['doi_tuong'] == 'viec']


def test_xep_nhan_gia_han_xong(phien, may_khach, dia_ban, nguoi):
    r = _tao(may_khach, nguoi['nv'], dia_ban.id, tham_so={'phien': 'p1'})
    assert r.status_code == 201, r.text
    v = r.json()
    assert (v['trang_thai'], v['lan_nhan'], v['tham_so'], v['qua_han']) == ('cho', 0, {'phien': 'p1'}, False)
    assert _nhan(may_khach, nguoi['tho1'], loai=('doc_dgn',)) is None                           # không đúng loại máy làm được
    n = _nhan(may_khach, nguoi['tho1'], giay_thue=120)
    assert (n['id'], n['trang_thai'], n['lan_nhan']) == (v['id'], 'dang_lam', 1) and n['han_thue'] and n['bat_dau_luc']
    assert _nhan(may_khach, nguoi['tho2']) is None                                              # việc đã có máy giữ
    g = may_khach.post(f'/api/v1/viec/{v["id"]}/gia-han', headers=nguoi['tho1'], json={'lan_nhan': 1, 'tien_do': 40, 'thong_bao': '12/30 hồ sơ'})
    assert g.status_code == 200 and (g.json()['tien_do'], g.json()['thong_bao']) == (40, '12/30 hồ sơ')
    x = may_khach.post(f'/api/v1/viec/{v["id"]}/xong', headers=nguoi['tho1'], json={'lan_nhan': 1, 'ket_qua': {'so_ho_so': 30}})
    assert x.status_code == 200 and (x.json()['trang_thai'], x.json()['tien_do'], x.json()['ket_qua']) == ('xong', 100, {'so_ho_so': 30})
    assert x.json()['han_thue'] is None and x.json()['xong_luc']
    assert may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nguoi['nv']).json()['trang_thai'] == 'xong'
    sk = _su_kien(may_khach, nguoi['nv'])
    assert [s['du_lieu']['trang_thai'] for s in sk] == ['cho', 'dang_lam', 'dang_lam', 'xong']
    # giao diện áp thẳng sự kiện vào danh sách đang hiện (ui/web/src/api/hang-viec.ts): sự kiện mang đủ khóa của một dòng danh sách
    dong = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/viec?gon=true', headers=nguoi['nv']).json()[0]
    assert all(set(s['du_lieu']) == set(dong) and s['dia_ban_id'] == dia_ban.id for s in sk) and sk[-1]['du_lieu'] == dong
    assert (sk[2]['du_lieu']['tien_do'], sk[2]['du_lieu']['thong_bao'], sk[2]['du_lieu']['lan_nhan']) == (40, '12/30 hồ sơ', 1)
    assert [n.hanh_dong for n in phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'viec').order_by(M.AuditLog.id)).scalars()] == ['them', 'nhan', 'xong']
    # gia hạn không đổi tiến độ: không phát thêm sự kiện
    v2 = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    _nhan(may_khach, nguoi['tho1'])
    truoc = len(_su_kien(may_khach, nguoi['nv']))
    assert may_khach.post(f'/api/v1/viec/{v2["id"]}/gia-han', headers=nguoi['tho1'], json={'lan_nhan': 1}).status_code == 200
    assert len(_su_kien(may_khach, nguoi['nv'])) == truoc


def test_may_chet_viec_ve_hang_doi_may_cu_khong_ghi_de_duoc(phien, may_khach, dia_ban, nguoi):
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    assert _nhan(may_khach, nguoi['tho1'])['lan_nhan'] == 1
    _het_han(phien, v['id'])                                                                    # máy 1 chết, không gia hạn
    assert may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nguoi['nv']).json()['qua_han'] is True
    n2 = _nhan(may_khach, nguoi['tho2'])
    assert (n2['id'], n2['lan_nhan'], n2['qua_han'], n2['tien_do']) == (v['id'], 2, False, 0)
    # máy 1 tỉnh lại: gia hạn / báo xong / báo lỗi đều bị từ chối, kết quả của nó không vào
    for duong, than in (('gia-han', {'lan_nhan': 1}), ('xong', {'lan_nhan': 1, 'ket_qua': {'sai': 1}}), ('loi', {'lan_nhan': 1, 'loi': 'x'})):
        r = may_khach.post(f'/api/v1/viec/{v["id"]}/{duong}', headers=nguoi['tho1'], json=than)
        assert r.status_code == 409 and r.json()['ma'] == 'mat_viec' and r.json()['hien_tai']['lan_nhan'] == 2, duong
    # đúng số lần nhận nhưng sai thiết bị cũng không được
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/xong', headers=nguoi['tho1'], json={'lan_nhan': 2}).status_code == 409
    x = may_khach.post(f'/api/v1/viec/{v["id"]}/xong', headers=nguoi['tho2'], json={'lan_nhan': 2, 'ket_qua': {'dung': 1}})
    assert x.status_code == 200 and x.json()['ket_qua'] == {'dung': 1}
    # máy đang giữ mà quá hạn nhưng chưa ai nhận lại thì vẫn gia hạn được
    v2 = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    _nhan(may_khach, nguoi['tho1'])
    _het_han(phien, v2['id'])
    assert may_khach.post(f'/api/v1/viec/{v2["id"]}/gia-han', headers=nguoi['tho1'], json={'lan_nhan': 1}).json()['qua_han'] is False


def test_qua_so_lan_nhan_thi_dat_loi_khong_giao_nua(phien, may_khach, dia_ban, nguoi):
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    for lan in range(1, V.MAX_ATTEMPTS + 1):
        assert _nhan(may_khach, nguoi['tho1'])['lan_nhan'] == lan
        _het_han(phien, v['id'])
    assert _nhan(may_khach, nguoi['tho2']) is None                                              # lần thứ tư: không giao nữa
    sau = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nguoi['nv']).json()
    assert sau['trang_thai'] == 'loi' and 'ngừng giữa chừng 3 lần' in sau['loi'] and sau['xong_luc']


def _lui_han(phien, id_, giay):
    phien.execute(text("UPDATE viec SET han_thue = now() - make_interval(secs => :g) WHERE id = :i"), {'i': id_, 'g': giay})
    phien.commit()


def test_quet_tra_viec_qua_han_lau_ve_hang(phien, may_khach, dia_ban, nguoi):
    """KT-4 (a): lượt quét (viec.tra_qua_han, máy làm việc của máy chủ gọi mỗi phút) trả việc quá hạn thuê hơn TRA_SAU_GIAY giây về
    hàng dù không máy nào hỏi việc; quá hạn ít hơn thì để nguyên (máy thợ ngủ dậy vẫn gia hạn tiếp được); đủ 3 lần nhận → lỗi."""
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    _nhan(may_khach, nguoi['tho1'])
    _lui_han(phien, v['id'], V.RETURN_AFTER_SECONDS - 60)                                               # quá hạn nhưng chưa lâu
    assert V.return_overdue(phien) == 0
    phien.commit()
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/gia-han', headers=nguoi['tho1'], json={'lan_nhan': 1}).status_code == 200
    _lui_han(phien, v['id'], V.RETURN_AFTER_SECONDS + 60)
    truoc = len(_su_kien(may_khach, nguoi['nv']))
    assert V.return_overdue(phien) == 1
    phien.commit()
    sau = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nguoi['nv']).json()
    assert (sau['trang_thai'], sau['thiet_bi_nhan_id'], sau['han_thue'], sau['lan_nhan'], sau['qua_han'], sau['thong_bao']) == \
        ('cho', None, None, 1, False, V.RETURN_TO_QUEUE_MESSAGE)
    sk = _su_kien(may_khach, nguoi['nv'])
    assert len(sk) == truoc + 1 and sk[-1]['du_lieu'] == sau                                     # trang đang mở thấy ngay
    r = may_khach.post(f'/api/v1/viec/{v["id"]}/gia-han', headers=nguoi['tho1'], json={'lan_nhan': 1})
    assert r.status_code == 409 and r.json()['ma'] == 'mat_viec'                                # máy cũ tỉnh lại: không ghi đè
    assert _nhan(may_khach, nguoi['tho2'])['lan_nhan'] == 2
    # đủ SO_LAN_TOI_DA lần: lượt quét đặt lỗi như lúc nhận
    v2 = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    for lan in range(1, V.MAX_ATTEMPTS + 1):
        assert _nhan(may_khach, nguoi['tho1'])['lan_nhan'] == lan
        if lan < V.MAX_ATTEMPTS:
            _het_han(phien, v2['id'])
    _lui_han(phien, v2['id'], V.RETURN_AFTER_SECONDS + 1)
    assert V.return_overdue(phien) == 1
    phien.commit()
    sau = may_khach.get(f'/api/v1/viec/{v2["id"]}', headers=nguoi['nv']).json()
    assert sau['trang_thai'] == 'loi' and 'ngừng giữa chừng 3 lần' in sau['loi']
    assert V.return_overdue(phien) == 0                                                            # lượt sau: không còn gì


def test_tra_lai_khi_dung_giua_chung(phien, may_khach, dia_ban, nguoi):
    """KT-4 (c): máy đang giữ dừng giữa chừng (SIGTERM) trả việc về hàng ngay (viec.tra_lai) — lan_nhan giữ nguyên lúc trả; sai máy /
    sai lần nhận / việc đã xong thì không đổi gì."""
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    n = _nhan(may_khach, nguoi['tho1'])
    tb1 = n['thiet_bi_nhan_id']
    assert not V.return_back(phien, tb1 + 10 ** 6, v['id'], 1) and not V.return_back(phien, tb1, v['id'], 2)
    assert not V.return_back(phien, tb1, 10 ** 9, 1)
    assert V.return_back(phien, tb1, v['id'], 1)
    phien.commit()
    sau = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nguoi['nv']).json()
    assert (sau['trang_thai'], sau['thiet_bi_nhan_id'], sau['han_thue'], sau['lan_nhan'], sau['thong_bao']) == \
        ('cho', None, None, 1, V.STOP_MESSAGE)
    assert _su_kien(may_khach, nguoi['nv'])[-1]['du_lieu'] == sau
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/xong', headers=nguoi['tho1'], json={'lan_nhan': 1}).status_code == 409
    assert _nhan(may_khach, nguoi['tho2'])['lan_nhan'] == 2                                     # nhận lại ngay, không chờ hết thuê
    may_khach.post(f'/api/v1/viec/{v["id"]}/xong', headers=nguoi['tho2'], json={'lan_nhan': 2})
    assert not V.return_back(phien, None, v['id'], 2) and not V.return_back(phien, n['thiet_bi_nhan_id'], v['id'], 2)


def test_tra_lai_van_tinh_vao_tran_lan_nhan(phien, may_khach, dia_ban, nguoi):
    """lan_nhan vừa là số lần nhận vừa là mã chống máy cũ ghi đè nên không lùi khi trả việc: dừng êm 2 lần rồi máy chết 1 lần (quá hạn
    ở lần nhận thứ 3) → việc thành `loi`, không giao nữa."""
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    for lan in (1, 2):
        n = _nhan(may_khach, nguoi['tho1'])
        assert n['lan_nhan'] == lan and V.return_back(phien, n['thiet_bi_nhan_id'], v['id'], lan)
        phien.commit()
    assert _nhan(may_khach, nguoi['tho1'])['lan_nhan'] == 3
    _het_han(phien, v['id'])
    assert _nhan(may_khach, nguoi['tho2']) is None
    sau = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nguoi['nv']).json()
    assert sau['trang_thai'] == 'loi' and 'ngừng giữa chừng 3 lần' in sau['loi']


def test_bao_loi_thu_lai_va_khong(may_khach, dia_ban, nguoi):
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    _nhan(may_khach, nguoi['tho1'])
    r = may_khach.post(f'/api/v1/viec/{v["id"]}/loi', headers=nguoi['tho1'], json={'lan_nhan': 1, 'loi': 'Mất mạng tới 9router', 'thu_lai': True})
    assert (r.json()['trang_thai'], r.json()['thong_bao'], r.json()['thiet_bi_nhan_id']) == ('cho', 'Mất mạng tới 9router', None)
    assert _nhan(may_khach, nguoi['tho2'])['lan_nhan'] == 2
    r = may_khach.post(f'/api/v1/viec/{v["id"]}/loi', headers=nguoi['tho2'], json={'lan_nhan': 2, 'loi': 'Thư mục quét trống'})
    assert (r.json()['trang_thai'], r.json()['loi']) == ('loi', 'Thư mục quét trống') and _nhan(may_khach, nguoi['tho1']) is None


def test_khoa_trung_khong_xep_hai_viec_cung_mo(may_khach, dia_ban, nguoi):
    a = _tao(may_khach, nguoi['nv'], dia_ban.id, khoa_trung='ocr:p1')
    b = _tao(may_khach, nguoi['nv'], dia_ban.id, khoa_trung='ocr:p1')
    assert a.status_code == 201 and b.status_code == 409 and b.json()['ma'] == 'da_co' and b.json()['hien_tai']['id'] == a.json()['id']
    assert _tao(may_khach, nguoi['nv'], dia_ban.id, khoa_trung='ocr:p2').status_code == 201      # khóa khác: được
    assert _tao(may_khach, nguoi['nv'], dia_ban.id).status_code == 201                           # không khóa: không giới hạn
    assert _tao(may_khach, nguoi['nv'], dia_ban.id).status_code == 201
    n = _nhan(may_khach, nguoi['tho1'])
    assert _tao(may_khach, nguoi['nv'], dia_ban.id, khoa_trung='ocr:p1').status_code == 409      # đang làm vẫn tính là mở
    may_khach.post(f'/api/v1/viec/{n["id"]}/xong', headers=nguoi['tho1'], json={'lan_nhan': 1})
    assert _tao(may_khach, nguoi['nv'], dia_ban.id, khoa_trung='ocr:p1').status_code == 201      # xong rồi: xếp lại được


def test_huy_may_dang_lam_biet_o_lan_gia_han_ke(phien, may_khach, dia_ban, nguoi):
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    _nhan(may_khach, nguoi['tho1'])
    h = may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=nguoi['nv'])
    assert h.status_code == 200 and h.json()['trang_thai'] == 'huy'
    r = may_khach.post(f'/api/v1/viec/{v["id"]}/gia-han', headers=nguoi['tho1'], json={'lan_nhan': 1})
    assert r.status_code == 409 and r.json()['ma'] == 'mat_viec' and r.json()['hien_tai']['trang_thai'] == 'huy'
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=nguoi['nv']).json()['ma'] == 'viec_da_ket_thuc'
    assert _nhan(may_khach, nguoi['tho2']) is None
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.hanh_dong == 'huy')).scalar() == 1


def test_quyen_va_du_lieu_sai(phien, may_khach, vao, dia_ban, nguoi):
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    la = vao('la@gmail.com')
    v = _tao(may_khach, nguoi['nv'], dia_ban.id).json()
    assert _tao(may_khach, xem, dia_ban.id).status_code == 403 and _tao(may_khach, la, dia_ban.id).status_code == 403
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/viec', headers=xem).status_code == 200
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/viec', headers=la).status_code == 403
    assert may_khach.get(f'/api/v1/viec/{v["id"]}', headers=la).status_code == 403
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=xem).status_code == 403
    # nhận / gia hạn / xong / lỗi: chỉ quản trị viên (máy làm việc)
    assert may_khach.post('/api/v1/viec/nhan', headers=nguoi['nv'], json={'loai': ['ocr']}).status_code == 403
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/xong', headers=nguoi['nv'], json={'lan_nhan': 1}).status_code == 403
    assert may_khach.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).status_code == 401
    for than in ({'loai': 'Có Dấu'}, {'loai': ''}, {'loai': 'ocr', 'khoa_trung': ''}, {'loai': 'ocr', 'phien_ocr_id': 999999}):
        assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/viec', headers=nguoi['nv'], json=than).status_code == 422, than
    assert may_khach.post('/api/v1/viec/nhan', headers=nguoi['tho1'], json={'loai': []}).status_code == 422
    assert may_khach.post('/api/v1/viec/nhan', headers=nguoi['tho1'], json={'loai': ['ocr'], 'giay_thue': 5}).status_code == 422
    assert may_khach.post('/api/v1/viec/999999/huy', headers=nguoi['nv']).status_code == 404
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/viec?trang_thai=la', headers=xem).status_code == 422
    # phiên OCR của địa bàn khác không gắn được
    khac = M.Locality(ma='tinh_t/xa_khac', ten_tinh='T', ten_xa='K')
    phien.add(khac)
    phien.flush()
    po = M.OcrSession(dia_ban_id=khac.id, ma='p')
    phien.add(po)
    phien.commit()
    assert _tao(may_khach, nguoi['nv'], dia_ban.id, phien_ocr_id=po.id).status_code == 422
    # nhận theo địa bàn + danh sách lọc trạng thái
    assert _nhan(may_khach, nguoi['tho1'], dia_ban_id=khac.id) is None
    assert _nhan(may_khach, nguoi['tho1'], dia_ban_id=dia_ban.id)['id'] == v['id']
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/viec?trang_thai=dang_lam', headers=xem).json()
    assert [x['id'] for x in ds] == [v['id']] and may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/viec?trang_thai=cho', headers=xem).json() == []


def test_gui_lai_cung_khoa(phien, may_khach, dia_ban, nguoi):
    hk = {**nguoi['nv'], 'Idempotency-Key': 'k-tao'}
    a, b = _tao(may_khach, hk, dia_ban.id), _tao(may_khach, hk, dia_ban.id)
    assert a.status_code == b.status_code == 201 and a.json() == b.json()
    assert phien.execute(select(func.count()).select_from(M.Job)).scalar() == 1
    # máy làm việc mất mạng lúc nhận: gửi lại đúng khóa → nhận lại CHÍNH việc đó, không đốt thêm lượt
    hn = {**nguoi['tho1'], 'Idempotency-Key': 'k-nhan'}
    n1 = may_khach.post('/api/v1/viec/nhan', headers=hn, json={'loai': ['ocr']}).json()['viec']
    n2 = may_khach.post('/api/v1/viec/nhan', headers=hn, json={'loai': ['ocr']}).json()['viec']
    assert n1 == n2 and n1['lan_nhan'] == 1
    # … và lúc báo xong: gửi lại không thành mat_viec
    hx = {**nguoi['tho1'], 'Idempotency-Key': 'k-xong'}
    x1 = may_khach.post(f'/api/v1/viec/{n1["id"]}/xong', headers=hx, json={'lan_nhan': 1})
    x2 = may_khach.post(f'/api/v1/viec/{n1["id"]}/xong', headers=hx, json={'lan_nhan': 1})
    assert x1.status_code == x2.status_code == 200 and x1.json() == x2.json() and x2.headers['Idempotent-Replayed'] == 'true'


def test_danh_sach_gon_bo_khoa_nang_cua_ket_qua(may_khach, dia_ban, nguoi, phien):
    """?gon=true: bỏ kế hoạch / hai nhật ký / kết quả từng file của việc Đổi tên (thư mục 500 file), giữ khóa nhỏ bảng Việc cần; đọc một
    việc vẫn đủ. Đo cỡ trả lời trước / sau."""
    ke_hoach = [{'ten': f'{i:04d}.pdf', 'khoa': f'{i:04d}.pdf', 'tach': False, 'trang': '', 'ma_may': 'CI 540241', 'anh': 'a' * 64, 'doi': True,
                 'ma': 'CI 540241', 'ten_moi': 'CI540241.pdf', 'tinh_trang': 'chac', 'ghi_chu': '', 'kiem': False, 'da_doc': True,
                 'da_tach': '', 'cac_trang': [1], 'ghi_chu_may': ''} for i in range(500)]
    nhat_ky_doc = [{'Tên file': f'{i:04d}.pdf', 'Mã máy đọc': 'CI 540241', 'Kết quả': 'Chắc', 'Phiếu': 3, 'Điểm': 0.98, 'Trang': 1,
                    'Model OCR đọc': '', 'Giây': 1.2, 'Đọc lúc': '2026-11-17 09:00:00'} for i in range(500)]
    nhat_ky_doi = [{'Thời điểm': '2026-11-17 09:10:00', 'Máy': 'MAY-THO', 'Tên cũ': f'{i:04d}.pdf', 'Trang': '', 'Tên mới': 'CI540241.pdf',
                    'Mã GCN': 'CI 540241', 'Kết quả': 'Đã đổi', 'File nhật ký': 'nhat_ky_doi_ten_20261117_091000.xlsx'} for i in range(500)]
    kq = {'ke_hoach': ke_hoach, 'trung_da_co': [f'ci540241 ({i}).pdf' for i in range(50)], 'nhat_ky_doc': nhat_ky_doc,
          'nhat_ky_doi_ten': {'dong': nhat_ky_doi, 'so_dong': 500, 'so_lan': 1}, 'ket_qua': [[f'{i:04d}.pdf', 'CI540241.pdf', ''] for i in range(500)],
          'so_luong': {'goi_y': 4, 'toi_da': 8}, 'llm_hong': 0, 'nhat_ky': 'nhat_ky_doc_ma_20261117.xlsx', 'canh_bao': '', 'may': 'MAY-THO', 'giay': 95,
          'thu_muc': 'Ho so/Thon A'}
    v = _tao(may_khach, nguoi['nv'], dia_ban.id, loai='ocr').json()   # doi_ten không tạo qua tuyến generic nữa (#1027): gieo rồi đổi loại thẳng CSDL
    phien.execute(text("UPDATE viec SET loai = 'doi_ten_doc' WHERE id = :i"), {'i': v['id']})
    phien.commit()
    _nhan(may_khach, nguoi['tho1'], loai=('doi_ten_doc',))
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/xong', headers=nguoi['tho1'], json={'lan_nhan': 1, 'ket_qua': kq}).status_code == 200
    _tao(may_khach, nguoi['nv'], dia_ban.id, loai='ocr')                      # việc chưa có kết quả: bản gọn như bản đủ
    url = f'/api/v1/dia-ban/{dia_ban.id}/viec'
    du, gon = may_khach.get(url, headers=nguoi['nv']), may_khach.get(f'{url}?gon=true', headers=nguoi['nv'])
    assert du.status_code == gon.status_code == 200
    print(f'\ncỡ danh sách việc: đủ {len(du.content):,} byte → gọn {len(gon.content):,} byte')
    assert len(du.content) > 300_000 and len(gon.content) < 2_000
    d, g = {x['id']: x for x in du.json()}, {x['id']: x for x in gon.json()}
    assert d[v['id']]['ket_qua'] == kq
    assert g[v['id']]['ket_qua'] == {'so_luong': {'goi_y': 4, 'toi_da': 8}, 'llm_hong': 0, 'nhat_ky': 'nhat_ky_doc_ma_20261117.xlsx', 'canh_bao': '',
                                     'may': 'MAY-THO', 'giay': 95, 'thu_muc': 'Ho so/Thon A',
                                     'rut_gon': ['ke_hoach', 'trung_da_co', 'nhat_ky_doc', 'nhat_ky_doi_ten', 'ket_qua']}
    assert {k: x for k, x in g[v['id']].items() if k != 'ket_qua'} == {k: x for k, x in d[v['id']].items() if k != 'ket_qua'}
    assert [x for x in g.values() if x['id'] != v['id']] == [x for x in d.values() if x['id'] != v['id']]
    assert may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nguoi['nv']).json()['ket_qua'] == kq    # một việc: đủ


def test_nhan_viec_cu_nhat_truoc(may_khach, dia_ban, nguoi):
    ids = [_tao(may_khach, nguoi['nv'], dia_ban.id, loai=l).json()['id'] for l in ('ocr', 'doc_dgn', 'ocr')]
    assert _nhan(may_khach, nguoi['tho1'], loai=('ocr', 'doc_dgn'))['id'] == ids[0]
    assert _nhan(may_khach, nguoi['tho2'], loai=('ocr',))['id'] == ids[2]
    assert _nhan(may_khach, nguoi['tho2'], loai=('ocr', 'doc_dgn'))['id'] == ids[1]


# ------------------------------------------------------------------------------------------------------------ nhiều giao dịch thật
def test_nhieu_may_nhan_cung_luc_moi_viec_mot_may(may_khach_that):
    """App dùng thẳng engine (mỗi yêu cầu một kết nối, commit thật): 8 máy hỏi việc cùng lúc khi hàng đợi có 5 việc → đúng 5 máy nhận,
    5 việc khác nhau, 3 máy nhận "không có việc" (SKIP LOCKED: không máy nào chờ máy nào, không việc nào giao hai lần)."""
    from concurrent.futures import ThreadPoolExecutor

    kh, nm = may_khach_that
    with nm.begin() as p:
        db = M.Locality(ma='song_song/viec', ten_tinh='T', ten_xa='X')
        nd = M.User(email='tho-song-song@gmail.com', vai='admin')
        p.add_all([db, nd])
        p.flush()
        for _ in range(5):
            V.create(p, nd.id, db.id, 'ocr_song_song')
        db_id, nd_id = db.id, nd.id
    try:
        may = []
        for i in range(8):
            r = kh.post('/api/v1/dang-nhap/google', json={'id_token': 'gia:tho-song-song@gmail.com',
                                                         'thiet_bi': {'ten': f'Máy {i}', 'loai': 'windows'}})
            may.append({'Authorization': f'Bearer {r.json()["phien"]}'})
        with ThreadPoolExecutor(8) as ex:
            kq = list(ex.map(lambda h: kh.post('/api/v1/viec/nhan', headers=h, json={'loai': ['ocr_song_song']}), may))
        assert all(r.status_code == 200 for r in kq), [r.text for r in kq if r.status_code != 200]
        nhan = [r.json()['viec'] for r in kq if r.json()['viec']]
        assert len(nhan) == 5 and len({v['id'] for v in nhan}) == 5 and len({v['thiet_bi_nhan_id'] for v in nhan}) == 5
        assert all(v['lan_nhan'] == 1 for v in nhan)
    finally:
        with nm.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(delete(M.AuditLog).where((M.AuditLog.dia_ban_id == db_id) | (M.AuditLog.nguoi_dung_id == nd_id)))
            p.execute(delete(M.History).where(M.History.dia_ban_id == db_id))
            p.execute(delete(M.Locality).where(M.Locality.id == db_id))
            p.execute(delete(M.User).where(M.User.id == nd_id))
