"""Máy thợ — người có quyền sửa địa bàn đưa hồ sơ quét chờ OCR và file .dgn lên máy chủ từ giao diện (không cần lệnh day_len): tệp tải
lên kho theo sha256 ở địa bàn đó trước (POST /tep/thieu, PUT /tep/{sha256}), rồi PUT danh sách đường dẫn. Tệp chỉ có trong kho từ chỗ khác
→ 409; quyền xem → 403; đường dẫn / tên lạ → 422; bộ bản đồ chưa có → 422. .dgn chỉ quản trị viên (trang Quản trị → Bộ bản đồ)."""

import hashlib
import io
import zipfile

from .test_day_len import kho  # noqa: F401 — fixture dùng chung
from .test_buoc_1 import _dua_dia_ban, goc  # noqa: F401


def _tai(may_khach, h, db_id, noi_dung):
    """Tải các tệp lên kho ở địa bàn db_id như giao diện làm: hỏi thiếu, chỉ tải phần thiếu → [sha256]."""
    sha = [hashlib.sha256(b).hexdigest() for b in noi_dung]
    thieu = may_khach.post(f'/api/v1/dia-ban/{db_id}/tep/thieu', json={'sha256': sha}, headers=h).json()['thieu']
    for s, b in zip(sha, noi_dung):
        if s in thieu:
            assert may_khach.put(f'/api/v1/dia-ban/{db_id}/tep/{s}', content=b, headers=h).status_code == 200
    return sha


def test_dua_ho_so_quet_len_tu_giao_dien(phien, may_khach, vao, goc, kho):
    admin = vao('admin@gmail.com', 'admin')
    db_id = _dua_dia_ban(may_khach, admin, goc, {})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    a, b = _tai(may_khach, nv, db_id, [b'%PDF hs1', b'%PDF hs2'])
    tep = [{'duong': 'HS1/HS1 - GCN.pdf', 'sha256': a}, {'duong': 'HS2.pdf', 'sha256': b}]
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', json={'don_vi': 'Thôn A', 'tep': tep}, headers=nv)
    assert r.status_code == 200, r.text
    assert r.json() == {'don_vi': 'Thôn A', 'them': 2, 'thay': 0, 'giu': 0, 'bo': 0}
    assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', headers=nv).json() == [
        {'loai': 'gcn', 'don_vi': 'Thôn A', 'so_tep': 2, 'so_ho_so': 1}]
    # đưa lại một phần, một file đổi nội dung: thay đúng file đó, không gỡ file còn lại
    (c,) = _tai(may_khach, nv, db_id, [b'%PDF hs2 moi'])
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', json={'don_vi': 'Thôn A', 'tep': [{'duong': 'HS2.pdf', 'sha256': c}]}, headers=nv)
    assert r.json() == {'don_vi': 'Thôn A', 'them': 0, 'thay': 1, 'giu': 0, 'bo': 0}
    ds = may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', params={'don_vi': 'Thôn A'}, headers=nv).json()
    assert [(t['duong'], t['sha256']) for t in ds] == [('HS1/HS1 - GCN.pdf', a), ('HS2.pdf', c)]
    # đơn ĐKĐĐ là đơn vị riêng
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', json={'loai': 'ddk', 'don_vi': 'Thôn A', 'tep': tep[:1]}, headers=nv)
    assert r.json()['them'] == 1

    # tệp chưa tải lên ở địa bàn này (kho có từ chỗ khác vẫn tính là thiếu) → 409, không ghi gì
    d = hashlib.sha256(b'cua dia ban khac').hexdigest()
    kho.receive_file(d, [b'cua dia ban khac'])
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', json={'don_vi': 'Thôn B', 'tep': [{'duong': 'x.pdf', 'sha256': d}]}, headers=nv)
    assert (r.status_code, r.json()['ma'], r.json()['thieu']) == (409, 'thieu_tep', [d])
    assert [x['don_vi'] for x in may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', headers=nv).json()] == ['Thôn A', 'Thôn A']
    # đường dẫn / đơn vị lạ → 422; chỉ được xem → 403
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', json={'don_vi': 'Thôn A', 'tep': [{'duong': '../x.pdf', 'sha256': a}]}, headers=nv)
    assert r.status_code == 422
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', json={'don_vi': 'a/b', 'tep': tep}, headers=nv)
    assert r.status_code == 422
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    assert may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', json={'don_vi': 'Thôn A', 'tep': tep}, headers=xem).status_code == 403
    # đưa lên xong: xếp OCR (gọi 9router) chỉ quản trị viên có máy thợ đang chạy
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=nv).status_code == 403
    assert may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ X'}, headers=admin).status_code == 200
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).status_code == 201


def test_quan_tri_vien_dua_dgn_cua_bo_len(phien, may_khach, vao, goc, kho):
    admin = vao('admin@gmail.com', 'admin')
    db_id = _dua_dia_ban(may_khach, admin, goc, {})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    a, b = _tai(may_khach, admin, db_id, [b'dgn 81', b'dgn 82'])
    tep = [{'ten': 'DC81.dgn', 'sha256': a}, {'ten': 'DC82.DGN', 'sha256': b}]
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/dgn', json={'bo': 'bo_a', 'tep': tep}, headers=admin)
    assert r.status_code == 422                                                          # bộ chưa có trên máy chủ
    assert may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/bo', headers=admin,
                         json={'chinh': 'bo_a', 'bo': [{'ma': 'bo_a', 'ten': 'Bộ A', 'mau': '#000', 'to': []}]}).status_code == 200
    for sai in ('DC81.pdf', 'a/DC81.dgn', '.dgn'):
        r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/dgn', json={'bo': 'bo_a', 'tep': [{'ten': sai, 'sha256': a}]}, headers=admin)
        assert r.status_code == 422, sai
    # đọc DGN chỉ ở trang Quản trị: người có quyền sửa địa bàn mà không phải quản trị viên → 403 (cả đưa .dgn lên lẫn xếp đọc)
    assert may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/dgn', json={'bo': 'bo_a', 'tep': tep}, headers=nv).status_code == 403
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ban-do/doc', json={'bo': 'bo_a'}, headers=nv).status_code == 403
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/dgn', json={'bo': 'bo_a', 'tep': tep}, headers=admin)
    assert r.status_code == 200, r.text
    assert (r.json()['bo'], r.json()['them']) == ('bo_a', 2)
    cay = may_khach.get(f'/api/v1/dia-ban/{db_id}/tep', params={'tien_to': 'dau_vao/ban_do/'}, headers=admin).json()
    assert [(t['duong'], t['sha256']) for t in cay] == [('dau_vao/ban_do/bo_a/DC81.dgn', a), ('dau_vao/ban_do/bo_a/DC82.DGN', b)]
    # tệp chưa tải lên → 409; đã có file thì xếp đọc được
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/dgn', json={'bo': 'bo_a', 'tep': [{'ten': 'DC83.dgn', 'sha256': '0' * 64}]}, headers=admin)
    assert (r.status_code, r.json()['ma']) == (409, 'thieu_tep')
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ban-do/doc', json={'bo': 'bo_a'}, headers=admin).status_code == 201


def _zip(muc):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for ten, nd in muc.items():
            z.writestr(ten, nd)
    return b.getvalue()


def test_dua_zip_ho_so_quet_len_giai_nen_an_toan(phien, may_khach, vao, goc, kho):
    """Trang Chạy bước OCR (bản web) nhận file .zip hồ sơ quét: máy chủ kiểm bằng lõi ingest.check_zip ('..', đường dẫn tuyệt đối, zip
    bomb…), chỉ lấy PDF / ảnh (bỏ file ẩn, ZIP lồng, file khác — báo lại), bỏ thư mục gốc trùng tên đơn vị, tệp vào kho + hồ sơ quét."""
    admin = vao('admin@gmail.com', 'admin')
    db_id = _dua_dia_ban(may_khach, admin, goc, {})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    url = f'/api/v1/dia-ban/{db_id}/ho-so-quet/zip'
    nd = _zip({'Thôn A/HS1/HS1 - GCN.pdf': b'%PDF 1', 'Thôn A/HS2.JPG': b'anh', 'Thôn A/ghi chu.txt': b'x', 'Thôn A/.an.pdf': b'x',
               'Thôn A/trong.zip': b'PK', '__MACOSX/Thôn A/._HS2.JPG': b'x'})
    r = may_khach.put(url, params={'don_vi': 'Thôn A', 'ten': 'a.zip'}, content=nd, headers=nv)
    assert r.status_code == 200, r.text
    kq = r.json()
    assert (kq['don_vi'], kq['so_tep'], kq['them'], kq['so_bo_qua']) == ('Thôn A', 2, 2, 2)
    assert sorted(b['ten'] for b in kq['bo_qua']) == ['Thôn A/ghi chu.txt', 'Thôn A/trong.zip']
    ds = may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', params={'don_vi': 'Thôn A'}, headers=nv).json()
    assert [(t['duong'], t['sha256']) for t in ds] == [('HS1/HS1 - GCN.pdf', hashlib.sha256(b'%PDF 1').hexdigest()),
                                                       ('HS2.JPG', hashlib.sha256(b'anh').hexdigest())]
    # tệp vào kho ở địa bàn này: đưa thư mục lên lại bằng sha đó không thiếu tệp
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/tep/thieu', json={'sha256': [ds[0]['sha256']]}, headers=nv).json()['thieu'] == []
    # thư mục gốc khác tên đơn vị (thư mục <Mã>/) giữ nguyên; đơn ĐKĐĐ là đơn vị riêng
    r = may_khach.put(url, params={'don_vi': 'Thôn B', 'loai': 'ddk'}, content=_zip({'HS9/don.pdf': b'%PDF 9'}), headers=nv)
    assert r.status_code == 200 and r.json()['them'] == 1
    assert [t['duong'] for t in may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', params={'don_vi': 'Thôn B', 'loai': 'ddk'},
                                              headers=nv).json()] == ['HS9/don.pdf']
    # '..' / hỏng / không có gì dùng được → 422, không ghi gì; quyền xem → 403; đơn vị lạ → 422
    for than in (_zip({'../x.pdf': b'%PDF'}), b'khong phai zip', _zip({'a.txt': b'x'})):
        r = may_khach.put(url, params={'don_vi': 'Thôn C'}, content=than, headers=nv)
        assert r.status_code == 422, r.text
    assert 'Thôn C' not in [x['don_vi'] for x in may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', headers=nv).json()]
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    assert may_khach.put(url, params={'don_vi': 'Thôn A'}, content=nd, headers=xem).status_code == 403
    assert may_khach.put(url, params={'don_vi': 'a/b'}, content=nd, headers=nv).status_code == 422
