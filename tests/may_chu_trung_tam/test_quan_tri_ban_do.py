"""Trang Quản trị → Bộ bản đồ trên bản web / app Windows (trung_tam/quan_tri_ban_do.py, routers/quan_tri_ban_do.py — 18/11/2026): Thêm /
Sửa / Đặt bộ chính / Bỏ bộ (cất mềm), bảng file .dgn với trạng thái như máy (theo nguồn tờ máy thợ ghi), đọc N file cần đọc / file đã chọn
kèm Số tờ ở máy thợ, Xóa tờ không rõ nguồn; chỉ quản trị viên; đang có việc đọc → 423. Dữ liệu giả, không PII."""

import hashlib
import json

from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam import tho

from core import ban_do as BD

from .test_ban_do import _day, _thua, ban_do_gia, tren_may_chu  # noqa: F401 — fixture dùng chung
from .test_buoc_1 import _dua_dia_ban, goc  # noqa: F401 — fixture dùng chung
from .test_day_len import kho  # noqa: F401
from .test_may_tho import tho_khach  # noqa: F401
from .test_may_tho_tai_len import _tai


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def test_quan_tri_bo_ban_do_tren_may_chu(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/ban_do/bo_a/DC81.dgn': b'dgn 81', 'dau_vao/ban_do/bo_a/DC82.dgn': b'dgn 82'})
    url = f'/api/v1/dia-ban/{db_id}/quan-tri-ban-do'
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    assert may_khach.get(f'{url}/bo', headers=nv).status_code == 403
    assert may_khach.post(f'{url}/bo', headers=nv, json={'ten': 'Bộ A'}).status_code == 403

    # Thêm bộ: mã từ tên, bộ đầu tiên là bộ chính; trùng tên / tên không chữ / màu sai → 422
    assert may_khach.post(f'{url}/bo', headers=admin, json={'ten': ' Bộ   A '}).json() == {'ma': 'bo_a'}
    for than in ({'ten': 'bộ a'}, {'ten': '!!!'}, {'ten': 'Bộ C', 'mau': 'xanh'}, {'ten': 'Bộ C', 'mau': 'red;position:fixed'}):  # #1032
        assert may_khach.post(f'{url}/bo', headers=admin, json=than).status_code == 422, than
    assert may_khach.post(f'{url}/bo', headers=admin, json={'ten': 'Bộ B', 'mau': '#123456'}).json() == {'ma': 'bo_b'}
    tq = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/tong-quan', headers=admin).json()
    assert tq['bo']['chinh'] == 'bo_a' and [(b['ma'], b['ten']) for b in tq['bo']['ds']] == [('bo_a', 'Bộ A'), ('bo_b', 'Bộ B')]
    assert tq['goi_y_bo']['mau'].startswith('#')
    assert may_khach.get(f'{url}/bo', headers=admin).json() == {'so_dgn': {'bo_a': 2, 'bo_b': 0}}
    f = may_khach.get(f'{url}/bo/file', headers=admin, params={'ma': 'bo_a'}).json()
    assert [(x['ten'], x['trang_thai']) for x in f['file']] == [('DC81.dgn', 'Chưa đọc'), ('DC82.dgn', 'Chưa đọc')]
    assert f['can_doc'] == ['DC81.dgn', 'DC82.dgn'] and f['khong_ro'] == [] and f['ten'] == 'Bộ A'
    assert may_khach.get(f'{url}/bo/file', headers=admin, params={'ma': '../x'}).status_code == 422

    # đọc lại 1 file đã chọn thành tờ 81 → việc doc_ban_do (--to); đang đọc: file hiện "Đang đọc…", mọi lệnh ghi → 423
    assert may_khach.post(f'{url}/doc', headers=admin, json={'ma': 'bo_a', 'kieu': 'chon', 'ten': ['DC81.dgn'], 'so_to': 'x'}).status_code == 422
    assert may_khach.post(f'{url}/doc', headers=admin, json={'ma': 'bo_a', 'kieu': 'chon', 'ten': ['DC99.dgn']}).status_code == 422
    r = may_khach.post(f'{url}/doc', headers=admin, json={'ma': 'bo_a', 'kieu': 'chon', 'ten': ['DC81.dgn'], 'so_to': '81'})
    assert r.status_code == 201, r.text
    assert r.json()['dung_so_to'] is True
    assert r.json()['viec']['tham_so'] == {'bo': 'bo_a', 'dgn': ['dau_vao/ban_do/bo_a/DC81.dgn'], 'ghi_de': True, 'so_to': '81'}
    f = may_khach.get(f'{url}/bo/file', headers=admin, params={'ma': 'bo_a'}).json()
    assert [x['trang_thai'] for x in f['file']] == ['Đang đọc…', 'Chưa đọc']
    for method, duong, than in (('put', '/bo-chinh', {'ma': 'bo_b'}), ('post', '/bo', {'ten': 'Bộ D'}), ('post', '/doc', {'ma': 'bo_a', 'kieu': 'tat_ca'})):
        r = getattr(may_khach, method)(url + duong, headers=admin, json=than)
        assert r.status_code == 423 and 'máy thợ' in r.json()['loi'], duong
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['doc_ban_do']}).json()['viec']
    da = []

    def chay(goc_, tho_, ts, giu, workers):
        thu_muc = goc_ / tho_['thu_muc_dia_ban']
        da.append([a.replace(str(thu_muc), '<db>') for a in tho_['doi_so']])
        out = thu_muc / 'ban_do' / 'bo_a'
        out.mkdir(parents=True, exist_ok=True)
        for so, nguon, sha in ((81, 'DC81.dgn', _sha(b'dgn 81')), (99, 'DC_cu.dgn', '')):
            (out / f'{so}.json').write_text(json.dumps({'to': so, 'nguon': nguon, 'xuat_luc': '2026-11-18T09:00:00', 'sha_nguon': sha,
                                                       'loi': '', 'thua': [_thua(1, 0), _thua(2, 20)]}), encoding='utf-8')
        return 0, 'xong'
    assert tho.run_one_job(tho.Server(kh), v, tho.CountStore(tmp_path / 'dem'), work=lambda *a, **kw: tho.run_step(*a, **kw, run=chay),
                            pause_extend_lease=3600) == 'xong'
    assert da == [['--bo', 'bo_a', '--dgn', '{dia_ban}/dau_vao/ban_do/bo_a/DC81.dgn', '--ghi-de', '--to', '81']]

    # trạng thái file theo nguồn tờ: đã đọc / chưa đọc, tờ của .dgn không có trên máy chủ → không rõ nguồn
    f = may_khach.get(f'{url}/bo/file', headers=admin, params={'ma': 'bo_a'}).json()
    assert [(x['ten'], x['trang_thai'], x['to'], x['thua']) for x in f['file']] == [('DC81.dgn', 'Đã đọc', '81', 2), ('DC82.dgn', 'Chưa đọc', '', None)]
    assert f['can_doc'] == ['DC82.dgn'] and f['khong_ro'] == [{'to': '99', 'nguon': 'DC_cu.dgn'}]
    # .dgn đổi nội dung trên máy chủ → Cần đọc lại
    (a,) = _tai(may_khach, admin, db_id, [b'dgn 81 moi'])
    assert may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/dgn', headers=admin, json={'bo': 'bo_a', 'tep': [{'ten': 'DC81.dgn', 'sha256': a}]}).status_code == 200
    f = may_khach.get(f'{url}/bo/file', headers=admin, params={'ma': 'bo_a'}).json()
    assert [x['trang_thai'] for x in f['file']] == ['Cần đọc lại', 'Chưa đọc'] and f['can_doc'] == ['DC81.dgn', 'DC82.dgn']

    # Xóa tờ không rõ nguồn: số lúc bấm phải khớp, chỉ xóa tờ đó
    duong = f'{url}/to-khong-ro-nguon'
    assert may_khach.delete(duong, headers=admin, params={'ma': 'bo_a', 'da_thay': 0}).status_code == 409
    assert may_khach.delete(duong, headers=admin, params={'ma': 'bo_a', 'da_thay': 1}).json() == {'da_xoa': ['99']}
    to = phien.execute(select(M.MapSheet.so_to).join(M.MapSet, M.MapSet.id == M.MapSheet.bo_id).where(M.MapSet.dia_ban_id == db_id)).scalars().all()
    assert to == ['81']

    # Sửa bộ: tên trùng / xã cũ ngoài bảng quy đổi tờ → 422; lưu tên + màu; Đặt bộ chính
    assert may_khach.put(f'{url}/bo', headers=admin, json={'ma': 'bo_b', 'ten': 'bộ A'}).status_code == 422
    assert may_khach.put(f'{url}/bo', headers=admin, json={'ma': 'bo_b', 'xa_cu': 'Xã Lạ'}).status_code == 422
    assert may_khach.put(f'{url}/bo', headers=admin, json={'ma': 'bo_b', 'mau': '#fff;position:fixed'}).status_code == 422  # #1032
    assert may_khach.put(f'{url}/bo', headers=admin, json={'ma': 'bo_b', 'ten': 'Bộ B mới', 'mau': '#00ff00', 'xa_cu': ''}).json() == {'ma': 'bo_b'}
    assert may_khach.put(f'{url}/bo-chinh', headers=admin, json={'ma': 'bo_b'}).json() == {'ma': 'bo_b'}
    tq = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/tong-quan', headers=admin).json()
    assert tq['bo']['chinh'] == 'bo_b' and tq['bo']['ds'][1] == {'ma': 'bo_b', 'ten': 'Bộ B mới', 'mau': '#00ff00', 'so_to': 0, 'xa_cu': ''}

    # Bỏ bộ: bộ chính khi còn bộ khác → 422; bỏ bộ A — cất mềm: không còn hiện, tờ giữ, .dgn + JSON tờ dời sang _cu_<giờ>/
    assert may_khach.delete(f'{url}/bo', headers=admin, params={'ma': 'bo_b'}).status_code == 422
    assert may_khach.delete(f'{url}/bo', headers=admin, params={'ma': 'bo_a'}).json() == {'ma': 'bo_a', 'chinh': 'bo_b'}
    tq = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/tong-quan', headers=admin).json()
    assert [b['ma'] for b in tq['bo']['ds']] == ['bo_b'] and tq['to'] == []
    cay = [t['duong'] for t in may_khach.get(f'/api/v1/dia-ban/{db_id}/tep', headers=admin, params={'tien_to': 'dau_vao/ban_do/'}).json()]
    assert len(cay) == 2 and all(d.startswith('dau_vao/ban_do/_cu_') and '/bo_a/DC8' in d for d in cay)
    cay = [t['duong'] for t in may_khach.get(f'/api/v1/dia-ban/{db_id}/tep', headers=admin, params={'tien_to': 'ban_do/'}).json()]
    assert cay and all(d.startswith('ban_do/_cu_') for d in cay)
    bo_a = phien.execute(select(M.MapSet).where(M.MapSet.dia_ban_id == db_id, M.MapSet.ma == 'bo_a')).scalar_one()
    assert bo_a.bo_luc is not None and phien.execute(select(M.MapSheet.so_to).where(M.MapSheet.bo_id == bo_a.id)).scalars().all() == ['81']
    assert phien.execute(select(M.AuditLog).where(M.AuditLog.dia_ban_id == db_id, M.AuditLog.hanh_dong == 'bo_bo')).scalar_one().nguoi_dung_id
    # bộ đã bỏ không nhận .dgn / việc đọc; tạo lại bộ cùng tên được (mã cũ chỉ còn ở bộ đã bỏ)
    assert may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/dgn', headers=admin, json={'bo': 'bo_a', 'tep': [{'ten': 'DC81.dgn', 'sha256': a}]}).status_code == 422
    assert may_khach.post(f'{url}/bo', headers=admin, json={'ten': 'Bộ A'}).json() == {'ma': 'bo_a'}
    assert may_khach.get(f'{url}/bo', headers=admin).json() == {'so_dgn': {'bo_b': 0, 'bo_a': 0}}
    assert may_khach.get(f'{url}/bo/file', headers=admin, params={'ma': 'bo_a'}).json()['khong_ro'] == []


def test_day_len_giu_bo_lam_tren_web(tren_may_chu, ban_do_gia, tmp_path, may_khach, phien):
    """Lượt day_len sau khi quản trị viên làm bộ trên bản web (như khai báo địa bàn / danh sách đã làm): bộ chỉ có trên máy chủ không bị
    xóa, bộ sửa trên web không bị đè, bộ bỏ trên web không được tạo lại (tờ của nó không tải), bộ chính đặt trên web giữ — mỗi chỗ một dòng
    • trong log; bộ mới / sửa ở máy quản trị mà web không đụng vẫn lên; --ghi-de-bo-ban-do thay bằng danh sách của máy quản trị."""
    admin, db_id, get = tren_may_chu
    url = f'/api/v1/dia-ban/{db_id}/quan-tri-ban-do'
    assert may_khach.post(f'{url}/bo', headers=admin, json={'ten': 'Bộ Web'}).json() == {'ma': 'bo_web'}
    assert may_khach.put(f'{url}/bo', headers=admin, json={'ma': 'bac_gia', 'ten': 'Bắc Giả sửa'}).status_code == 200
    assert may_khach.delete(f'{url}/bo', headers=admin, params={'ma': 'nam_gia_nn'}).status_code == 200
    assert may_khach.put(f'{url}/bo-chinh', headers=admin, json={'ma': 'nam_gia_o'}).status_code == 200
    BD.update_set('xa_moi', name='Xã Mới máy')                          # máy quản trị sửa bộ web không đụng
    BD.create_set('Bộ Máy Mới')                                          # và thêm bộ mới

    da_in = _day(may_khach, admin, tmp_path)
    giu = [s for s in da_in if s.startswith('• bản đồ — bộ')]
    assert len(giu) == 4 and all('--ghi-de-bo-ban-do' in s for s in giu), da_in
    for ma, ly_do in (('bo_web', 'thêm trên bản web'), ('bac_gia', 'sửa trên bản web'), ('nam_gia_nn', 'đã bỏ trên bản web'),
                      ('nam_gia_o', 'bộ chính trên bản web')):
        assert any(f'({ma})' in s and ly_do in s for s in giu), (ma, giu)
    tq = get('tong-quan')
    assert tq['bo']['chinh'] == 'nam_gia_o'
    assert {b['ma']: b['ten'] for b in tq['bo']['ds']} == {'nam_gia_o': 'Nam Giả-Ở', 'xa_moi': 'Xã Mới máy', 'bac_gia': 'Bắc Giả sửa',
                                                           'sau_quy_hoach': 'Sau quy hoạch', 'bo_may_moi': 'Bộ Máy Mới', 'bo_web': 'Bộ Web'}
    # đẩy lại không cờ: vẫn giữ (dấu web còn), không lỗi
    assert len([s for s in _day(may_khach, admin, tmp_path) if s.startswith('• bản đồ — bộ')]) == 4

    da_in = _day(may_khach, admin, tmp_path, overwrite_remove_map=True)
    assert not [s for s in da_in if s.startswith('• bản đồ — bộ')], da_in
    tq = get('tong-quan')
    assert tq['bo']['chinh'] == 'xa_moi'
    assert [(b['ma'], b['ten']) for b in tq['bo']['ds']] == [('nam_gia_o', 'Nam Giả-Ở'), ('nam_gia_nn', 'Nam giả-NN'), ('xa_moi', 'Xã Mới máy'),
                                                             ('bac_gia', 'Bắc Giả'), ('sau_quy_hoach', 'Sau quy hoạch'), ('bo_may_moi', 'Bộ Máy Mới')]
    assert next(b for b in tq['bo']['ds'] if b['ma'] == 'nam_gia_nn')['so_to'] == 2              # bộ tạo lại: tờ tải lên lại
    # sau khi thay, lượt đẩy thường không còn gì để giữ
    assert not [s for s in _day(may_khach, admin, tmp_path) if s.startswith('• bản đồ — bộ')]
