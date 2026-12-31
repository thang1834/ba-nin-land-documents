"""Máy thợ — đọc bản đồ DGN (việc `doc_ban_do`): .dgn nằm ở cây tệp của địa bàn, máy thợ chạy xuat_ban_do.py (ở đây hàm giả ghi tờ JSON
như script ghi), tờ vào bảng to_ban_do của GĐ4 bằng chính hàm nhập của GĐ4 (đọc lại qua tuyến trang Bản đồ được); raw/ không đẩy;
bộ chưa có trên máy chủ / bộ chưa có .dgn → 422."""

import json

from sqlalchemy import select

from trung_tam import tho
from trung_tam import mo_hinh as M

from .test_ban_do import _thua
from .test_day_len import kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import tho_khach  # noqa: F401
from .test_buoc_1 import _dua_dia_ban, goc  # noqa: F401


def test_doc_ban_do_tren_may_tho_vao_bang_ban_do(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/ban_do/bo_a/DC81.dgn': b'dgn 81', 'dau_vao/ban_do/bo_a/ghi chu.txt': b'x'})
    nv = admin                                                                           # đọc DGN: chỉ quản trị viên
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ban-do/doc', json={'bo': 'bo_a'}, headers=nv)
    assert r.status_code == 422                                                          # bộ chưa có trên máy chủ
    assert may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/bo', headers=admin,
                         json={'chinh': 'bo_a', 'bo': [{'ma': 'bo_a', 'ten': 'Bộ A', 'mau': '#000', 'to': []},
                                                       {'ma': 'bo_b', 'ten': 'Bộ B', 'mau': '#111', 'to': []}]}).status_code == 200
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ban-do/doc', json={'bo': 'bo_b'}, headers=nv)
    assert (r.status_code, r.json()['ma']) == (422, 'chua_co_tep')                    # bộ chưa có .dgn
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ban-do/doc', json={'bo': 'bo_a'}, headers=nv)
    assert r.status_code == 201, r.text
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['doc_ban_do']}).json()['viec']
    da = []

    def chay(goc_, tho_, ts, giu, workers):
        thu_muc = goc_ / tho_['thu_muc_dia_ban']
        da.append([a.replace(str(thu_muc), '<db>') for a in tho_['doi_so']])
        out = thu_muc / 'ban_do' / 'bo_a'
        (out / 'raw').mkdir(parents=True)
        (out / 'raw' / '81.raw.json').write_text('{}', encoding='utf-8')
        (out / 'microstation_1.pid').write_text('1', encoding='utf-8')
        (out / '81.json').write_text(json.dumps({'to': 81, 'loi': '', 'thua': [_thua(1, 0), _thua(2, 20)]}), encoding='utf-8')
        return 0, 'xong'
    assert tho.run_one_job(tho.Server(kh), v, tho.CountStore(tmp_path / 'dem'), work=lambda *a, **kw: tho.run_step(*a, **kw, run=chay),
                            pause_extend_lease=3600) == 'xong'
    assert da == [['--bo', 'bo_a', '--dgn', '{dia_ban}/dau_vao/ban_do/bo_a/DC81.dgn']]
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nv).json()
    assert v['ket_qua']['tep'] == ['ban_do/bo_a/81.json'] and v['ket_qua']['to'] == {'them': 1, 'sua': 0, 'khong_doi': 0, 'loi': [], 'canh_bao_nham_so_thua': {'so': 0, 'ds': []}}
    to = phien.execute(select(M.MapSheet).join(M.MapSet, M.MapSet.id == M.MapSheet.bo_id).where(M.MapSet.dia_ban_id == db_id)).scalar_one()
    assert (to.so_to, to.so_thua) == ('81', 2)
