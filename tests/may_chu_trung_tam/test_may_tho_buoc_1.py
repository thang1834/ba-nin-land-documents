"""Máy thợ — việc Bước 1 trên cây tệp của địa bàn (trung_tam/tep_dia_ban.py, may_tho.xep_buoc_1 / ke_hoach / ap_ket_qua_tep, tho.lam_buoc):
file TDP đẩy lên, xếp việc, máy thợ kéo đúng file + nhật ký quy chủ, chạy script (giả), kết quả vào cây tệp và tải về được; người khác
thay file kết quả trong lúc chạy thì kết quả sang tên xung đột; tách theo thôn cần phân loại có sẵn; file ngoài phạm vi bị từ chối."""

import hashlib

from trung_tam import day_len, tho
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB

from .test_day_len import MA_DB, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import tho_khach  # noqa: F401


def _dua_dia_ban(may_khach, admin, goc, tep):
    """Địa bàn + các file {đường dẫn trong địa bàn: bytes} lên máy chủ → id địa bàn."""
    gui = _gui(may_khach, admin)
    assert day_len.day(gui, goc, MA_DB, [], in_ra=lambda *_: None) == []
    thu_muc = goc / 'data' / 'tinh_t' / 'xa_p'
    for d, noi_dung in tep.items():
        (thu_muc / d).parent.mkdir(parents=True, exist_ok=True)
        (thu_muc / d).write_bytes(noi_dung)
    db_id = next(d['id'] for d in may_khach.get('/api/v1/dia-ban', headers=admin).json() if d['ma'] == MA_DB)
    assert day_len.day_tep(gui, db_id, goc, MA_DB, list(tep), in_ra=lambda *_: None) == []
    return db_id


def _nhan(kh, loai='buoc_1'):
    v = kh.post('/api/v1/viec/nhan', json={'loai': [loai]}).json()['viec']
    assert v is not None
    return v


def test_buoc_1_phan_loai_tren_may_tho(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi', 'dau_vao/excel/TDP Cũ.xlsx': b'cu',
                                                  'ban_do/nhat_ky_quy_chu.xlsx': b'qc'})
    assert [t['duong'] for t in may_khach.get(f'/api/v1/dia-ban/{db_id}/tep', params={'tien_to': 'dau_vao/'}, headers=admin).json()] == [
        'dau_vao/excel/TDP Cũ.xlsx', 'dau_vao/excel/TDP Mới.xlsx']
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Thiếu.xlsx'}, headers=nv)
    assert (r.status_code, r.json()['ma']) == (422, 'chua_co_tep')
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'kieu': 'tach_thon'}, headers=nv)
    assert (r.status_code, r.json()['ma']) == (422, 'chua_co_tep')                    # tách cần phân loại có sẵn
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', headers=nv, json={
        'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx', 'cu': 'dau_vao/excel/TDP Cũ.xlsx', 'tdp': 'Thôn A'})
    assert r.status_code == 201, r.text
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'},
                          headers=nv).status_code == 409
    v = _nhan(kh)
    da_chay = []

    def chay(goc_, tho_, ts, giu, workers):
        thu_muc = goc_ / tho_['thu_muc_dia_ban']
        da_chay.append((tho_['script'], [a.replace(str(thu_muc), '<db>') for a in tho_['doi_so']],
                        sorted(p.relative_to(thu_muc).as_posix() for p in thu_muc.rglob('*.xlsx'))))
        out = thu_muc / 'dot' / 'p1' / 'phan_loai'
        out.mkdir(parents=True)
        (out / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'ket qua')
        (out / 'phan_loai.json').write_text('{}', encoding='utf-8')
        (out / 'PHAN_LOAI_DAT.123.tmp').write_bytes(b'rac')
        return 0, f'✅ xong {goc_}'
    kq = tho.lam_mot_viec(tho.MayChu(kh), v, tho.KhoDem(tmp_path / 'dem'), lam=lambda *a, **kw: tho.lam_buoc(*a, **kw, chay=chay),
                          nghi_gia_han=3600)
    assert kq == 'xong'
    script, doi_so, co = da_chay[0]
    assert script == '1_process_land_data.py' and doi_so == ['--dot', 'p1', '--moi', '{dia_ban}/dau_vao/excel/TDP Mới.xlsx',
                                                             '--cu', '{dia_ban}/dau_vao/excel/TDP Cũ.xlsx', '--tdp', 'Thôn A']
    assert 'ban_do/nhat_ky_quy_chu.xlsx' in co and 'dau_vao/excel/TDP Mới.xlsx' in co
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nv).json()
    assert v['trang_thai'] == 'xong' and v['ket_qua']['them'] == 2 and v['ket_qua']['xung_dot'] == []
    assert v['ket_qua']['tep'] == ['dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', 'dot/p1/phan_loai/phan_loai.json']
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/tep/tai', params={'duong': 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'}, headers=nv)
    assert r.content == b'ket qua' and 'PHAN_LOAI_DAT.xlsx' in r.headers['content-disposition']
    # Bước 1 phân loại xong → máy chủ xếp luôn Bước 2 của phiên (người xếp = người xếp Bước 1), cùng giao dịch với báo xong
    b2 = may_khach.get(f'/api/v1/viec/{v["ket_qua"]["buoc_2"]["viec_id"]}', headers=nv).json()
    assert v['ket_qua']['buoc_2']['moi'] is True
    assert (b2['loai'], b2['tham_so'], b2['trang_thai'], b2['nguoi_tao_id']) == ('buoc_2', {'dot': 'p1'}, 'cho', v['nguoi_tao_id'])
    # tách theo thôn giờ xếp được; kế hoạch kéo PHAN_LOAI_DAT.xlsx của phiên; xong thì KHÔNG xếp Bước 2
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'kieu': 'tach_thon_cu', 'loc_chu': 'can_quy_chu'}, headers=nv)
    assert r.status_code == 201 and r.json()['tham_so']['loc_chu'] == 'can_quy_chu'

    def chay_tach(goc_, tho_, ts, giu, workers):
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai' / 'theo_thon_cu'
        out.mkdir(parents=True)
        (out / 'Thôn A.xlsx').write_bytes(b'thon a')
        return 0, 'xong'

    def lam(chay_):
        v_ = _nhan(kh)
        assert tho.lam_mot_viec(tho.MayChu(kh), v_, tho.KhoDem(tmp_path / 'dem'), nghi_gia_han=3600,
                                lam=lambda *a, **kw: tho.lam_buoc(*a, **kw, chay=chay_)) == 'xong'
        return may_khach.get(f'/api/v1/viec/{v_["id"]}', headers=nv).json()
    assert 'buoc_2' not in lam(chay_tach)['ket_qua']
    # phân loại lại khi Bước 2 của phiên còn đang chờ → dùng việc đó (nó chưa đọc gì), không xếp thêm

    def chay_lai(goc_, tho_, ts, giu, workers):
        (goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'ket qua 2')
        return 0, 'xong'
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', headers=nv, json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}).status_code == 201
    assert lam(chay_lai)['ket_qua']['buoc_2'] == {'viec_id': b2['id'], 'moi': False}
    assert phien.query(M.Viec).filter_by(dia_ban_id=db_id, loai='buoc_2').count() == 1


def test_ket_qua_xung_dot_va_ngoai_pham_vi(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi', 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx': b'ban cu'})
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)
    v = _nhan(kh)

    def chay(goc_, tho_, ts, giu, workers):
        assert tho_['truoc'] == {'dau_vao/excel/TDP Mới.xlsx': hashlib.sha256(b'moi').hexdigest(),
                                 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx': hashlib.sha256(b'ban cu').hexdigest()}
        # người khác đẩy bản khác lên trong lúc máy thợ chạy
        sha = hashlib.sha256(b'nguoi khac').hexdigest()
        may_khach.put(f'/api/v1/nhap/tep/{sha}', content=b'nguoi khac', headers=admin)
        assert may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/tep', headers=admin,
                             json={'tep': [{'duong': 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', 'sha256': sha}]}).json()['thay'] == 1
        (goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'ban moi')
        return 0, 'xong'
    assert tho.lam_mot_viec(tho.MayChu(kh), v, tho.KhoDem(tmp_path / 'dem'),
                            lam=lambda *a, **kw: tho.lam_buoc(*a, **kw, chay=chay), nghi_gia_han=3600) == 'xong'
    tep = TDB.doc(phien, db_id, 'dot/p1/')
    assert tep['dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx']['sha256'] == hashlib.sha256(b'nguoi khac').hexdigest()
    xd = [d for d in tep if 'xung đột' in d]
    assert len(xd) == 1 and tep[xd[0]]['sha256'] == hashlib.sha256(b'ban moi').hexdigest()
    # file ngoài phạm vi kết quả → 422
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p2', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)
    v = _nhan(kh)
    sha = hashlib.sha256(b'moi').hexdigest()
    r = kh.post(f'/api/v1/tho/viec/{v["id"]}/tep-xong', json={'lan_nhan': v['lan_nhan'], 'tep': [{'duong': 'dau_vao/excel/x.xlsx', 'sha256': sha}]})
    assert r.status_code == 422


def test_buoc_1_loi_khong_ra_gi(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi'})
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)
    v = _nhan(kh)
    kq = tho.lam_mot_viec(tho.MayChu(kh), v, tho.KhoDem(tmp_path / 'dem'), nghi_gia_han=3600,
                          lam=lambda *a, **kw: tho.lam_buoc(*a, **kw, chay=lambda *_: (1, '✗ Không suy được tên tổ dân phố từ tên file\n')))
    assert kq == 'loi'
    v = phien.get(M.Viec, v['id'])
    phien.refresh(v)
    assert v.trang_thai == 'loi' and v.loi.startswith('Không suy được tên tổ dân phố')
    # script thoát lỗi mà vẫn ra danh sách phân loại → kết quả vẫn lên (kèm cảnh báo) nhưng không tự xếp Bước 2
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)
    v = _nhan(kh)

    def chay(goc_, tho_, ts, giu, workers):
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai'
        out.mkdir(parents=True)
        (out / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'do dang')
        return 1, '✗ Lỗi giữa chừng\n'
    assert tho.lam_mot_viec(tho.MayChu(kh), v, tho.KhoDem(tmp_path / 'dem'), nghi_gia_han=3600,
                            lam=lambda *a, **kw: tho.lam_buoc(*a, **kw, chay=chay)) == 'xong'
    v = phien.get(M.Viec, v['id'])
    phien.refresh(v)
    assert v.ket_qua['ma_thoat'] == 1 and v.ket_qua['tep'] == ['dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'] and 'buoc_2' not in v.ket_qua
    assert phien.query(M.Viec).filter_by(dia_ban_id=db_id, loai='buoc_2').count() == 0


def test_tai_len_excel_tu_trang(phien, may_khach, vao, goc, kho, tho_khach):
    """Trang Chạy bước Excel (Nơi làm = Máy chủ trung tâm) đưa file TDP lên dau_vao/excel/ — quyền sửa, chỉ file Excel, trùng tên thì thay;
    file vừa đưa lên dùng được ngay cho Bước 1."""
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {})
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    nv = vao('nv2@gmail.com', quyen={db_id: 'sua'})
    url = f'/api/v1/dia-ban/{db_id}/tep-excel'
    assert may_khach.put(url, params={'ten': 'TDP A.xlsx'}, content=b'a', headers=xem).status_code == 403
    for ten in ('x.pdf', '../a.xlsx', 'a/b.xlsx', '.xlsx'):
        r = may_khach.put(url, params={'ten': ten}, content=b'a', headers=nv)
        assert (r.status_code, r.json()['truong']) == (422, 'ten'), ten
    assert may_khach.put(url, params={'ten': 'TDP A.xlsx'}, content=b'', headers=nv).status_code == 422
    r = may_khach.put(url, params={'ten': 'TDP A.xlsx'}, content=b'mot', headers=nv)
    assert r.status_code == 200 and r.json()['duong'] == 'dau_vao/excel/TDP A.xlsx' and r.json()['them'] == 1
    r = may_khach.put(url, params={'ten': 'TDP A.xlsx'}, content=b'hai', headers=nv)
    assert r.json()['thay'] == 1 and r.json()['sha256'] == hashlib.sha256(b'hai').hexdigest()
    assert may_khach.get(f'/api/v1/dia-ban/{db_id}/tep/tai', params={'duong': 'dau_vao/excel/TDP A.xlsx'}, headers=nv).content == b'hai'
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p2', 'moi': 'dau_vao/excel/TDP A.xlsx'}, headers=nv)
    assert r.status_code == 201, r.text
