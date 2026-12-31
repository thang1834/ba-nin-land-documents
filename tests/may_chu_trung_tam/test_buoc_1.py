"""Bước 1 trên máy chủ trung tâm — việc `buoc_1` trên cây tệp của địa bàn (trung_tam/tep_dia_ban.py, may_tho.xep_buoc_1 / ke_hoach /
ap_ket_qua_tep, trung_tam/buoc_1.py): file TDP đẩy lên, xếp việc, máy làm việc của máy chủ (lam_viec) nhận ngay — máy thợ không nhận —,
chép đúng file + nhật ký quy chủ vào vùng tạm, chạy script (giả / thật), kết quả vào cây tệp và tải về được; người khác thay file kết
quả trong lúc chạy thì kết quả sang tên xung đột; tách theo thôn cần phân loại có sẵn; file ngoài phạm vi bị từ chối; nhật ký gửi dần."""

import hashlib
import json
import time

import pytest

from test_tien_do import _phan_loai_xlsx
from trung_tam import bo_chay, buoc_1, day_len, lam_viec, tho
from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam import viec as V
from trung_tam.loi import ApiError

from .test_day_len import MA_DB, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import tho_khach  # noqa: F401


def _dua_dia_ban(may_khach, admin, goc, tep):
    """Địa bàn + các file {đường dẫn trong địa bàn: bytes} lên máy chủ → id địa bàn."""
    gui = _gui(may_khach, admin)
    assert day_len.push(gui, goc, MA_DB, [], in_ra=lambda *_: None) == []
    thu_muc = goc / 'data' / 'tinh_t' / 'xa_p'
    for d, noi_dung in tep.items():
        (thu_muc / d).parent.mkdir(parents=True, exist_ok=True)
        (thu_muc / d).write_bytes(noi_dung)
    db_id = next(d['id'] for d in may_khach.get('/api/v1/dia-ban', headers=admin).json() if d['ma'] == MA_DB)
    assert day_len.push_file(gui, db_id, goc, MA_DB, list(tep), in_ra=lambda *_: None) == []
    return db_id


def _nhan(kh, loai='buoc_1'):
    v = kh.post('/api/v1/viec/nhan', json={'loai': [loai]}).json()['viec']
    assert v is not None
    return v


def _lam(app_thu, kho, chay):
    """Máy làm việc của máy chủ nhận việc Bước 1 cũ nhất đang chờ và làm với hàm chạy giả `chay(goc, tho, gui)` → 'xong' | 'loi'.
    Nhận riêng loại buoc_1 (lam_viec.lam_mot_viec nhận cả Bước 2 vừa tự xếp — hàm giả không dành cho nó)."""
    nm = app_thu.state.session_factory
    with nm.begin() as p:
        v = V.receive(p, None, [buoc_1.JOB_KIND], lease_seconds=600)
        assert v is not None
        vid, lan = v.id, v.so_lan_nhan
    _lam.viec_id = vid
    return buoc_1.run(nm, kho, vid, lan, chay)


def test_buoc_1_phan_loai_tren_may_chu(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi', 'dau_vao/excel/TDP Cũ.xlsx': b'cu',
                                                  'ban_do/nhat_ky_quy_chu.xlsx': b'qc'})
    assert [t['duong'] for t in may_khach.get(f'/api/v1/dia-ban/{db_id}/tep', params={'tien_to': 'dau_vao/'}, headers=admin).json()] == [
        'dau_vao/excel/Bieu 1.xlsx', 'dau_vao/excel/TDP Cũ.xlsx', 'dau_vao/excel/TDP Mới.xlsx']        # Biểu 1: phần tệp gốc của lượt đẩy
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
    # máy thợ (kể cả bản cũ còn xin buoc_1) không được giao Bước 1 — chỉ máy làm việc của máy chủ
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['buoc_1', 'ocr']}).json()['viec'] is None
    da_chay = []

    def chay(goc_, tho_, gui):
        thu_muc = goc_ / tho_['thu_muc_dia_ban']
        da_chay.append((tho_['script'], [a.replace(str(thu_muc), '<db>') for a in tho_['doi_so']],
                        sorted(p.relative_to(thu_muc).as_posix() for p in thu_muc.rglob('*.xlsx'))))
        out = thu_muc / 'dot' / 'p1' / 'phan_loai'
        out.mkdir(parents=True)
        (out / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'ket qua')
        (out / 'phan_loai.json').write_text('{}', encoding='utf-8')
        (out / 'PHAN_LOAI_DAT.123.tmp').write_bytes(b'rac')
        gui([f'đọc {goc_}/x.xlsx\n'], 1)
        return 0, f'✅ xong {goc_}'
    kq = _lam(app_thu, kho, chay)
    assert kq == 'xong'
    v = {'id': _lam.viec_id}
    script, doi_so, co = da_chay[0]
    assert script == '1_process_land_data.py' and doi_so == ['--dot', 'p1', '--moi', '{dia_ban}/dau_vao/excel/TDP Mới.xlsx',
                                                             '--cu', '{dia_ban}/dau_vao/excel/TDP Cũ.xlsx', '--tdp', 'Thôn A']
    assert 'ban_do/nhat_ky_quy_chu.xlsx' in co and 'dau_vao/excel/TDP Mới.xlsx' in co
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nv).json()
    assert v['trang_thai'] == 'xong' and v['ket_qua']['them'] == 2 and v['ket_qua']['xung_dot'] == []
    assert v['ket_qua']['nhat_ky'] == '✅ xong ' and 'may' not in v['ket_qua'] and v['thiet_bi_nhan_id'] is None   # bỏ đường dẫn vùng tạm
    assert v['ket_qua']['tep'] == ['dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', 'dot/p1/phan_loai/phan_loai.json']
    # file kết quả (giả) không đọc được: việc vẫn xong, bảng Bước 1 của máy chủ giữ như cũ, kết quả ghi câu
    assert v['ket_qua']['phan_loai']['loi'].startswith('Không đọc được danh sách phân loại vừa chạy')
    assert phien.query(M.ParcelClassification).filter_by(dia_ban_id=db_id).count() == 0
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/tep/tai', params={'duong': 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'}, headers=nv)
    assert r.content == b'ket qua' and 'PHAN_LOAI_DAT.xlsx' in r.headers['content-disposition']
    # Bước 1 phân loại xong → máy chủ xếp luôn Bước 2 của phiên (người xếp = người xếp Bước 1), cùng giao dịch với báo xong
    b2 = may_khach.get(f'/api/v1/viec/{v["ket_qua"]["buoc_2"]["viec_id"]}', headers=nv).json()
    assert v['ket_qua']['buoc_2']['moi'] is True
    assert (b2['loai'], b2['tham_so'], b2['trang_thai'], b2['nguoi_tao_id']) == ('buoc_2', {'dot': 'p1'}, 'cho', v['nguoi_tao_id'])
    # tách theo thôn giờ xếp được; kế hoạch kéo PHAN_LOAI_DAT.xlsx của phiên; xong thì KHÔNG xếp Bước 2
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'kieu': 'tach_thon_cu', 'loc_chu': 'can_quy_chu'}, headers=nv)
    assert r.status_code == 201 and r.json()['tham_so']['loc_chu'] == 'can_quy_chu'

    def chay_tach(goc_, tho_, gui):
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai' / 'theo_thon_cu'
        out.mkdir(parents=True)
        (out / 'Thôn A.xlsx').write_bytes(b'thon a')
        return 0, 'xong'

    def lam(chay_):
        assert _lam(app_thu, kho, chay_) == 'xong'
        return may_khach.get(f'/api/v1/viec/{_lam.viec_id}', headers=nv).json()
    kq_tach = lam(chay_tach)['ket_qua']
    assert 'buoc_2' not in kq_tach and 'phan_loai' not in kq_tach
    # phân loại lại khi Bước 2 của phiên còn đang chờ → dùng việc đó (nó chưa đọc gì), không xếp thêm

    def chay_lai(goc_, tho_, gui):
        (goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'ket qua 2')
        return 0, 'xong'
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', headers=nv, json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}).status_code == 201
    assert lam(chay_lai)['ket_qua']['buoc_2'] == {'viec_id': b2['id'], 'moi': False}
    assert phien.query(M.Job).filter_by(dia_ban_id=db_id, loai='buoc_2').count() == 1


def test_ket_qua_xung_dot_va_ngoai_pham_vi(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi', 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx': b'ban cu'})
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)

    def chay(goc_, tho_, gui):
        assert tho_['truoc'] == {'dau_vao/excel/TDP Mới.xlsx': hashlib.sha256(b'moi').hexdigest(),
                                 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx': hashlib.sha256(b'ban cu').hexdigest()}
        # người khác đẩy bản khác lên trong lúc máy chủ chạy Bước 1
        sha = hashlib.sha256(b'nguoi khac').hexdigest()
        may_khach.put(f'/api/v1/nhap/tep/{sha}', content=b'nguoi khac', headers=admin)
        assert may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/tep', headers=admin,
                             json={'tep': [{'duong': 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', 'sha256': sha}]}).json()['thay'] == 1
        (goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'ban moi')
        return 0, 'xong'
    assert _lam(app_thu, kho, chay) == 'xong'
    tep = TDB.read(phien, db_id, 'dot/p1/')
    assert tep['dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx']['sha256'] == hashlib.sha256(b'nguoi khac').hexdigest()
    xd = [d for d in tep if 'xung đột' in d]
    assert len(xd) == 1 and tep[xd[0]]['sha256'] == hashlib.sha256(b'ban moi').hexdigest()
    # file ngoài phạm vi kết quả → 422
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p2', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)
    v = V.receive(phien, None, ['buoc_1'])
    with pytest.raises(ApiError) as e:
        MT.apply_file_result(phien, None, v.id, v.so_lan_nhan, [('dau_vao/excel/x.xlsx', hashlib.sha256(b'moi').hexdigest(), 3, None)], {}, kho)
    assert e.value.status == 422


def test_buoc_1_loi_khong_ra_gi(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi'})
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)
    kq = _lam(app_thu, kho, lambda *_: (1, '✗ Không suy được tên tổ dân phố từ tên file\n'))
    assert kq == 'loi'
    v = phien.get(M.Job, _lam.viec_id)
    phien.refresh(v)
    assert v.trang_thai == 'loi' and v.loi.startswith('Không suy được tên tổ dân phố')
    assert v.ket_qua['dong_loi'] == ['✗ Không suy được tên tổ dân phố từ tên file']                 # dòng lỗi cho khung kết quả của trang
    # script thoát lỗi mà vẫn ra danh sách phân loại → kết quả vẫn lên (kèm cảnh báo) nhưng không tự xếp Bước 2
    may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin)

    def chay(goc_, tho_, gui):
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai'
        out.mkdir(parents=True)
        (out / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'do dang')
        return 1, '✗ Lỗi giữa chừng\n'
    assert _lam(app_thu, kho, chay) == 'xong'
    v = phien.get(M.Job, _lam.viec_id)
    phien.refresh(v)
    assert v.ket_qua['canh_bao'] == 'Lỗi giữa chừng'
    assert v.ket_qua['ma_thoat'] == 1 and v.ket_qua['tep'] == ['dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'] and 'buoc_2' not in v.ket_qua
    assert 'phan_loai' not in v.ket_qua and v.ket_qua['dong_loi'] == ['✗ Lỗi giữa chừng']
    assert phien.query(M.Job).filter_by(dia_ban_id=db_id, loai='buoc_2').count() == 0


def _chay_phan_loai(dot, tdp):
    """Hàm chạy giả của Bước 1: ghi PHAN_LOAI_DAT.xlsx thật (110 thửa — tests/test_tien_do._phan_loai_xlsx) + phan_loai.json của phiên."""
    def chay(goc_, tho_, gui):
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / dot / 'phan_loai'
        out.mkdir(parents=True, exist_ok=True)
        _phan_loai_xlsx(out / 'PHAN_LOAI_DAT.xlsx')
        (out / 'phan_loai.json').write_text(json.dumps({'tdp': tdp}, ensure_ascii=False), encoding='utf-8')
        return 0, ('[BƯỚC 7] Xuất Excel...\n' + '=' * 80 + f'\n✅ HOÀN THÀNH\n📁 Kết quả: {out / "PHAN_LOAI_DAT.xlsx"}\n'
                   f'📄 Log:     {out / "phan_loai.json"}\n📊 TỔNG HỢP 110 dòng (UBND riêng 10; cần rà soát 0)\n   Lưu ý: không cộng sheet.\n')
    return chay


def test_buoc_1_xong_ghi_bang_phan_loai(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    """Bước 1 phân loại trên máy chủ xong → kết quả của phiên vào bảng phan_loai_thua bằng chính hàm của lệnh đẩy (ap_phan_loai): thay phần
    của TDP đó, TDP khác + quy chủ đã đẩy giữ nguyên; trang Tiến độ và Bản đồ trên máy chủ thấy số mới. Tách theo thôn không đổi bảng."""
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Thôn A.xlsx': b'moi'})
    r = may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/phan-loai', headers=admin, json={
        'tdp': [{'tdp': 'Thôn B', 'phien': 'p_cu', 'dong': {'9_1': {'Mã tờ-thửa': '9_1', 'Sheet nguồn': 'Đất khác'}}},
                {'tdp': 'thôn a', 'phien': 'p_rat_cu', 'dong': {'8_1': {'Mã tờ-thửa': '8_1', 'Sheet nguồn': 'Đất khác'}}}],
        'quy_chu': {'3_5': {'Tên chủ': 'Chủ Giả', 'Thời điểm': '2026-11-01 08:00:00'}}})
    assert r.status_code == 200 and r.json()['so_thua'] == 2
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})

    def lam(than, chay):
        assert may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', headers=nv, json=than).status_code == 201
        assert _lam(app_thu, kho, chay) == 'xong'
        return may_khach.get(f'/api/v1/viec/{_lam.viec_id}', headers=nv).json()['ket_qua']

    def bang():
        phien.expire_all()
        out = {}
        for d in phien.query(M.ParcelClassification).filter_by(dia_ban_id=db_id):
            k = (d.thu_tu_tdp, d.tdp, d.phien)
            out[k] = out.get(k, 0) + 1
        return out
    kq = lam({'dot': 'p1', 'moi': 'dau_vao/excel/TDP Thôn A.xlsx', 'tdp': 'Thôn A'}, _chay_phan_loai('p1', 'Thôn A'))
    assert kq['phan_loai'] == {'so_thua': 110, 'tdp': 'Thôn A', 'phien': 'p1', 'canh_bao_nham_so_thua': {'so': 0, 'ds': []}}
    assert kq['dong_thong_ke'] == ['📊 TỔNG HỢP 110 dòng (UBND riêng 10; cần rà soát 0)'] and kq['dong_loi'] == []   # bỏ dòng 📁 / 📄 (đường dẫn vùng tạm)
    # phiên vừa chạy thay phần của TDP "thôn a" (so theo normalize_tdp) và đứng đầu; Thôn B + quy chủ đã đẩy giữ nguyên
    assert bang() == {(0, 'Thôn A', 'p1'): 110, (1, 'Thôn B', 'p_cu'): 1}
    assert phien.query(M.ParcelOwnerAssignment).filter_by(dia_ban_id=db_id).one().gia_tri['Tên chủ'] == 'Chủ Giả'
    d = phien.query(M.ParcelClassification).filter_by(dia_ban_id=db_id, ma_to_thua='3_2').one()
    assert (d.gia_tri['Sheet nguồn'], d.gia_tri['Tên chủ'], d.gia_tri['Thông tin chủ']) == ('Đất ở - Chưa có chủ', 'Trần B', 'Trần B')
    # trang Tiến độ + trang Bản đồ của máy chủ đọc bảng này: số Bước 1 đã là của lần chạy trên máy chủ
    td = may_khach.get(f'/api/v1/dia-ban/{db_id}/tien-do', headers=nv).json()
    assert (td['o_so'][0]['nhan'], td['o_so'][0]['gia_tri']) == ('Thửa Bước 1', '111')
    assert {p['ma']: p['don_vi'] for p in td['phien']} == {'p1': 'Thôn A', 'p_cu': 'Thôn B'}
    from trung_tam import ban_do as BDT
    assert BDT.tdp_list(phien, db_id) == ['Thôn A', 'Thôn B']
    sk = [s.du_lieu for s in phien.query(M.Event).filter_by(dia_ban_id=db_id, doi_tuong='ban_do') if s.du_lieu.get('hanh_dong') == 'tho_buoc_1']
    # sự kiện/nhật ký tho_buoc_1: phan_loai chỉ {so_thua, tdp, phien}, canh_bao_nham_so_thua ở cấp ngoài và chỉ khi so > 0
    # (như PUT ban-do/to, ban-do/phan-loai, tho_ban_do) — ket_qua.phan_loai luôn mang canh_bao kể cả so = 0
    assert [s['phan_loai'] for s in sk] == [{'so_thua': 110, 'tdp': 'Thôn A', 'phien': 'p1'}]   # trang Bản đồ đang mở đọc lại
    assert all('canh_bao_nham_so_thua' not in s for s in sk)
    # phiên khác của cùng TDP chạy sau: thay phần của TDP (không cộng dồn); tách theo thôn không đổi bảng
    assert lam({'dot': 'p2', 'moi': 'dau_vao/excel/TDP Thôn A.xlsx', 'tdp': 'thôn a'}, _chay_phan_loai('p2', 'Thôn A'))['phan_loai']['phien'] == 'p2'
    assert bang() == {(0, 'Thôn A', 'p2'): 110, (1, 'Thôn B', 'p_cu'): 1}

    def chay_tach(goc_, tho_, gui):
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai' / 'theo_thon'
        out.mkdir(parents=True)
        (out / 'Thôn A phân loại đất.xlsx').write_bytes(b'thon a')
        return 0, '✅ HOÀN THÀNH TÁCH THEO THÔN: 1 file\n'
    assert 'phan_loai' not in lam({'dot': 'p1', 'kieu': 'tach_thon'}, chay_tach)
    assert bang() == {(0, 'Thôn A', 'p2'): 110, (1, 'Thôn B', 'p_cu'): 1}
    # TDP mới (Bước 1 đầu tiên của Thôn C): thêm vào đầu, hai TDP kia lùi xuống
    assert lam({'dot': 'p3', 'moi': 'dau_vao/excel/TDP Thôn A.xlsx', 'tdp': 'Thôn C'}, _chay_phan_loai('p3', 'Thôn C'))['phan_loai']['tdp'] == 'Thôn C'
    assert bang() == {(0, 'Thôn C', 'p3'): 110, (1, 'Thôn A', 'p2'): 110, (2, 'Thôn B', 'p_cu'): 1}


def test_ngu_canh_kiem_va_canh_bao_ghi_de(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    """Trang Chạy bước Excel của bản web: phiên + TDP máy chủ tự chọn (22/11/2026), câu cảnh báo ghi đè
    trước khi chạy (và 409 khi trang chưa cho thấy), tên TDP gõ tay về đúng tên đã có, danh sách đã làm của địa bàn thay file Biểu 1."""
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Thôn A_1.xlsx': b'moi'})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    url = f'/api/v1/dia-ban/{db_id}/buoc-1'
    assert may_khach.get(f'{url}/ngu-canh', headers=vao('la@gmail.com')).status_code == 403
    nc = may_khach.get(f'{url}/ngu-canh', params={'moi': 'dau_vao/excel/TDP Thôn A_1.xlsx'}, headers=xem).json()
    ten_xa = phien.get(M.Locality, db_id).ten_xa
    assert nc['danh_sach'] == [{'phien': 'buoc_1', 'tdp': ten_xa, 'co': False}] and nc['tdp_theo_file'] == ''         # chưa có Bước 1 nào
    assert nc['da_lam'] == {'co': True, 'ten': 'Bieu 1.xlsx', 'sheet': 'BIEU 01', 'so_ma': 2, 'so_thua': 2}       # day_len đã đưa Biểu 1 lên
    assert may_khach.post(f'{url}/kiem', json={'dot': '-x', 'moi': 'dau_vao/excel/TDP Thôn A_1.xlsx', 'tdp': 'A'},
                          headers=xem).json()['loi'].startswith('Mã phiên không được bắt đầu')                  # API vẫn nhận `dot`
    than = {'dot': 'p1', 'moi': 'dau_vao/excel/TDP Thôn A_1.xlsx', 'tdp': 'Thôn A'}
    k = may_khach.post(f'{url}/kiem', json=than, headers=xem).json()
    assert k['loi'] == '' and k['ghi_de'] is False and k['canh_bao'] == [
        'Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên',
        'Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp', 'Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý']
    k = may_khach.post(f'{url}/kiem', json={**than, 'moi': ''}, headers=xem).json()
    assert (k['loi'], k['truong']) == ('Chọn file TDP mới.', 'moi')
    k = may_khach.post(f'{url}/kiem', json={**than, 'tdp': 'a/b'}, headers=xem).json()
    assert k['truong'] == 'tdp' and 'không dùng được' in k['loi'] and 'đơn vị OCR' not in k['loi']
    # danh sách đã làm của địa bàn: không còn câu "KHÔNG lọc", kế hoạch trỏ vào Biểu 1 dựng lại trong gói vùng tạm
    k = may_khach.post(f'{url}/kiem', json={**than, 'da_lam_dia_ban': True}, headers=xem).json()
    assert k['loi'] == '' and not any('KHÔNG lọc' in c for c in k['canh_bao'])
    assert may_khach.post(f'{url}/kiem', json={**than, 'da_lam_dia_ban': True, 'da_xu_ly': 'dau_vao/excel/TDP Thôn A_1.xlsx'},
                          headers=xem).json()['truong'] == 'da_xu_ly'
    r = may_khach.post(url, json={**than, 'da_lam_dia_ban': True, 'da_thay_ghi_de': ''}, headers=nv)
    assert r.status_code == 201 and r.json()['tham_so']['da_lam_dia_ban'] is True
    thay = {}

    def chay(goc_, tho_, gui):
        thu_muc = goc_ / tho_['thu_muc_dia_ban']
        thay['doi_so'] = [a.replace('{dia_ban}', '<db>') for a in tho_['doi_so']]
        thay['bieu_1'] = (thu_muc / 'dau_vao' / 'excel' / 'Bieu 1.xlsx').is_file()
        return _chay_phan_loai('p1', 'Thôn A')(goc_, tho_, gui)
    assert _lam(app_thu, kho, chay) == 'xong'
    assert thay['bieu_1'] and thay['doi_so'] == ['--dot', 'p1', '--moi', '<db>/dau_vao/excel/TDP Thôn A_1.xlsx',
                                                '--da-xu-ly', '<db>/dau_vao/excel/Bieu 1.xlsx', '--da-xu-ly-sheet', 'BIEU 01', '--tdp', 'Thôn A']
    # đã có kết quả: phiên đó (máy chủ chọn), giữ TDP đã gắn; câu ghi đè; file mang tên khác → thêm câu cảnh báo
    nc = may_khach.get(f'{url}/ngu-canh', params={'moi': than['moi']}, headers=xem).json()
    assert nc['danh_sach'] == [{'phien': 'p1', 'tdp': 'Thôn A', 'co': True}] and nc['tdp_theo_file'] == 'Thôn A'
    k = may_khach.post(f'{url}/kiem', json={**than, 'tdp': 'Thôn C'}, headers=xem).json()
    assert any('kiểm lại đúng file' in c for c in k['canh_bao'])
    k = may_khach.post(f'{url}/kiem', json=than, headers=xem).json()
    assert k['ghi_de'] is True and 'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè' in k['canh_bao']
    assert not any('kiểm lại đúng file' in c for c in k['canh_bao'])
    # trang chưa cho thấy cảnh báo (người khác vừa chạy) → 409 kèm câu, chưa xếp; đã thấy thì xếp; lời gọi cũ không gửi cờ vẫn xếp như trước
    r = may_khach.post(url, json={**than, 'da_thay_ghi_de': ''}, headers=nv)
    assert (r.status_code, r.json()['ma'], r.json()['phien']) == (409, 'ghi_de_buoc1', 'p1') and r.json()['canh_bao'] == k['canh_bao']
    assert phien.query(M.Job).filter_by(dia_ban_id=db_id, loai='buoc_1', trang_thai='cho').count() == 0
    # tên TDP gõ khác hoa / thường → đúng tên đã có
    r = may_khach.post(url, json={**than, 'tdp': '  thôn   a ', 'da_thay_ghi_de': 'p1'}, headers=nv)
    assert r.status_code == 201 and r.json()['tham_so']['tdp'] == 'Thôn A'
    assert may_khach.post(f'/api/v1/viec/{r.json()["id"]}/huy', headers=nv).status_code == 200
    assert may_khach.post(url, json=than, headers=nv).status_code == 201
    # tách theo thôn: thôn chưa khai tờ + đã có file tách
    k = may_khach.post(f'{url}/kiem', json={'dot': 'p1', 'kieu': 'tach_thon', 'loc_chu': 'co_chu'}, headers=xem).json()
    assert k['loi'] == '' and k['canh_bao'] == ['Thôn chưa khai tờ bản đồ (không có file): Thôn B']
    assert may_khach.post(f'{url}/kiem', json={'dot': 'p9', 'kieu': 'tach_thon'}, headers=xem).json()['truong'] == 'dot'


def test_danh_sach_buoc_1_phien_moi_nhat_moi_tdp(phien, may_khach, vao, goc, kho, tho_khach):
    """22/11/2026: máy chủ chọn phiên theo bảng phan_loai_thua (phiên mới nhất của từng TDP), rồi phiên trong cây tệp của TDP chưa có ở
    bảng; từ hai TDP thì mỗi tổ một mục, tên file khớp tổ nào thì trả tổ đó."""
    from trung_tam import ban_do as BDT
    admin, _, _ = tho_khach
    log = json.dumps({'tdp': 'Thôn B'}, ensure_ascii=False).encode()
    db_id = _dua_dia_ban(may_khach, admin, goc, {f'dot/{ma}/phan_loai/PHAN_LOAI_DAT.xlsx': b'x' for ma in ('p_cu', 'p_moi', 'p_b')}
                         | {f'dot/{ma}/phan_loai/phan_loai.json': json.dumps({'tdp': 'Thôn A'}).encode() for ma in ('p_cu', 'p_moi')}
                         | {'dot/p_b/phan_loai/phan_loai.json': log})
    db = phien.get(M.Locality, db_id)
    BDT.apply_classification(phien, db, [{'tdp': 'Thôn A', 'phien': 'p_moi', 'dong': {'1_1': {}}}], {})
    phien.commit()
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    nc = may_khach.get(f'/api/v1/dia-ban/{db_id}/buoc-1/ngu-canh', params={'moi': 'dau_vao/excel/TDP Thôn b_2.xlsx'}, headers=xem).json()
    assert nc['danh_sach'] == [{'phien': 'p_moi', 'tdp': 'Thôn A', 'co': True}, {'phien': 'p_b', 'tdp': 'Thôn B', 'co': True}]
    assert nc['tdp_theo_file'] == 'Thôn B'
    # bảng có, cây tệp không có file: vẫn là phiên đó (không mở phiên mới), trạng thái chưa có kết quả
    BDT.apply_classification(phien, db, [{'tdp': 'Thôn A', 'phien': 'p_xa', 'dong': {'1_1': {}}}], {})
    phien.commit()
    nc = may_khach.get(f'/api/v1/dia-ban/{db_id}/buoc-1/ngu-canh', headers=xem).json()
    assert nc['danh_sach'][0] == {'phien': 'p_xa', 'tdp': 'Thôn A', 'co': False} and nc['tdp_theo_file'] == ''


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


def test_buoc_0_kiem_tra_tren_may_chu(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    """Bước 0 — Kiểm tra (luồng Excel) của bản web chạy ngay trên máy chủ: scripts/0_kiem_tra.py thật trên vùng tạm có file Excel chọn +
    tên các phiên; quyền như xếp Bước 1; nhật ký không lộ đường dẫn vùng tạm / thư mục cài đặt; không ghi gì vào cây tệp."""
    from test_stage1 import make_tdp
    tdp = tmp_path / 'TDP.xlsx'
    make_tdp(tdp, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', None)])
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': tdp.read_bytes(), 'dau_vao/excel/Hỏng.xlsx': b'khong phai excel',
                                                  'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx': b'x'})
    so_tep = len(TDB.read(phien, db_id))
    url = f'/api/v1/dia-ban/{db_id}/buoc-0'
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    assert may_khach.post(url, json={'dot': 'p2', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=xem).status_code == 403
    r = may_khach.post(url, json={'dot': 'p2', 'moi': 'dau_vao/excel/TDP Thiếu.xlsx'}, headers=nv)
    assert (r.status_code, r.json()['ma'], r.json()['truong']) == (422, 'chua_co_tep', 'moi')
    assert may_khach.post(url, json={'dot': 'a/b', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=nv).status_code == 422

    r = may_khach.post(url, json={'dot': 'p2', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=nv)
    assert r.status_code == 200, r.text
    kq = r.json()
    chu = [d['chu'] for d in kq['nhat_ky']]
    assert kq['nhan'] == 'Bước 0 — Kiểm tra · Luồng Excel đất đai' and kq['ma_thoat'] == 0 and kq['dong_loi'] == [], chu
    assert any('LUỒNG EXCEL ĐẤT ĐAI' in d for d in chu)
    assert kq['dong_ket_qua'] and kq['dong_ket_qua'][0].startswith('✅')
    moi = next(d for d in kq['nhat_ky'] if '--moi:' in d['chu'])
    assert moi['lop'] == 'ok' and '2 dòng' in moi['chu']
    assert any("Phiên đã có: ['p1']" in d for d in chu)                         # tên phiên từ cây tệp, không kéo nội dung
    assert any('Mã phiên "p2": chưa dùng' in d for d in chu)
    assert any(d.strip().startswith(f'✓ Dung lượng địa bàn {MA_DB} trên máy chủ: đầu vào') for d in chu)
    assert not any('banin_buoc0_' in d or 'thư mục dự án' in d for d in chu)

    # phiên đã có kết quả Bước 1 + file không mở được → mã thoát 1, dòng lỗi cho khung kết quả; đường dẫn tính từ thư mục địa bàn
    r = may_khach.post(url, json={'dot': 'p1', 'moi': 'dau_vao/excel/Hỏng.xlsx'}, headers=nv)
    kq = r.json()
    chu = [d['chu'] for d in kq['nhat_ky']]
    assert r.status_code == 200 and kq['ma_thoat'] == 1 and kq['so_loi'] == 2 and kq['dong_loi'], chu
    assert any('--moi: không mở được' in d['chu'] and d['lop'] == 'err' for d in kq['nhat_ky'])
    assert any('Mã phiên "p1": ĐÃ có kết quả (phan_loai) tại dot' in d for d in chu)
    assert not any('banin_buoc0_' in d for d in chu)
    assert len(TDB.read(phien, db_id)) == so_tep


@pytest.mark.chi_python('thay phần chạy script của Bước 0, thu nhỏ cổng ngay trong tiến trình')
def test_buoc_0_tra_cho_cua_cong_trong_luc_script_chay(may_khach, vao, goc, kho, tho_khach, app_thu, monkeypatch):
    """Script Bước 0 chạy lâu ngoài CSDL: yêu cầu đã nhả kết nối thì trả luôn chỗ của cổng (csdl.tra_cho) — cổng chỉ một chỗ mà yêu cầu
    khác vẫn vào được trong lúc script chạy."""
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi'})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    app_thu.state.gate.slot_count, app_thu.state.gate.wait_seconds = 1, 3
    that, trong = MT.check_step0, []

    def chay(*_):
        trong.append(may_khach.get('/api/v1/dia-ban', headers=nv).status_code)
        return 0, ''
    monkeypatch.setattr(MT, 'check_step0', lambda *a, **k: that(*a, chay=chay, **k))
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-0', json={'dot': 'p2', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=nv)
    assert r.status_code == 200 and trong == [200], r.text


def test_nhat_ky_truc_tiep_tu_may_tho(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    """Máy thợ gửi dần nhật ký của script trong lúc chạy (kèm gia hạn, theo lô); máy chủ giữ phần đuôi có trần, bỏ lô gửi lại, đánh dấu
    lô hụt; trang (quyền xem) đọc phần mới bằng ?sau=; việc xong thì cột được xóa và trang đọc nhật ký cuối trong ket_qua; máy chủ bản
    cũ (404) thì máy thợ thôi gửi, chỉ gia hạn. (Việc OCR — Bước 1 nay chạy trên máy chủ: test_nhat_ky_buoc_1_tren_may_chu.)"""
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi'})
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    nguoi_ngoai = vao('ngoai@gmail.com')
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/viec', json={'loai': 'ocr', 'tham_so': {'don_vi': 'Thôn A'}},
                          headers=admin).status_code == 201
    v = _nhan(kh, 'ocr')
    url = f'/api/v1/viec/{v["id"]}/nhat-ky-truc-tiep'
    assert may_khach.get(url, headers=xem).json() == {'nguon': '', 'tong': 0, 'dau': 1, 'dong': [], 'trang_thai': 'dang_lam', 'tien_do': 0,
                                                     'thong_bao': ''}
    assert may_khach.get(url, headers=nguoi_ngoai).status_code == 403
    mc = tho.Server(kh)
    giu = tho.HeldJob(mc, v, paused=3600, interval_log=3600)                   # không chạy luồng nền: gửi tay bằng gia_han_ngay
    for d in ('[1] Công cụ\n', '   ✓ LibreOffice: có\n', '   ⚠ thiếu cột phụ\n', '   ✗ lỗi thử\n'):
        giu.write(d)
    giu.report(40, 'Đang chạy')
    giu.report(10, 'Nhịp đến muộn')                # tiến độ không đi lùi (Kiểm tổng #744: 90% rồi 88%)
    giu.extend_lease_now()
    assert not giu.has_pending_log()
    r = may_khach.get(url, headers=xem).json()
    assert (r['nguon'], r['tong'], r['tien_do'], r['thong_bao']) == ('truc_tiep', 4, 40, 'Đang chạy')
    assert [(d['so'], d['chu'], d['lop']) for d in r['dong']] == [(1, '[1] Công cụ', 'step'), (2, '   ✓ LibreOffice: có', 'ok'),
                                                                  (3, '   ⚠ thiếu cột phụ', 'warn'), (4, '   ✗ lỗi thử', 'err')]
    # lô gửi lại (lỗi mạng) không nhân đôi; ?sau= chỉ trả phần mới
    kh.post(f'/api/v1/tho/viec/{v["id"]}/nhat-ky', json={'lan_nhan': v['lan_nhan'], 'dau': 3, 'dong': ['   ⚠ thiếu cột phụ', '   ✗ lỗi thử', 'dòng 5']})
    r = may_khach.get(url, params={'sau': 4}, headers=xem).json()
    assert (r['tong'], [(d['so'], d['chu']) for d in r['dong']]) == (5, [(5, 'dòng 5')])
    # lô hụt dòng (máy thợ bỏ bớt khi in quá nhanh): phần đuôi bắt đầu lại từ dòng "…", số dòng liền nhau
    kh.post(f'/api/v1/tho/viec/{v["id"]}/nhat-ky', json={'lan_nhan': v['lan_nhan'], 'dau': 10, 'dong': ['dòng 10']})
    r = may_khach.get(url, headers=xem).json()
    assert [d['so'] for d in r['dong']] == [9, 10] and r['dong'][0]['chu'].startswith('… (4 dòng nhật ký không gửi kịp')
    # trần dòng giữ trên máy chủ; lô quá 500 dòng bị từ chối
    for k in range(3):
        kh.post(f'/api/v1/tho/viec/{v["id"]}/nhat-ky', json={'lan_nhan': v['lan_nhan'], 'dau': 11 + 500 * k, 'dong': [f'd{k}'] * 500})
    nk = phien.get(M.Job, v['id'])
    phien.refresh(nk)
    assert nk.nhat_ky_truc_tiep['tong'] == 1510 and len(nk.nhat_ky_truc_tiep['dong']) == MT.CAP_LOG_LINE
    assert may_khach.get(url, headers=xem).json()['dau'] == 511
    assert kh.post(f'/api/v1/tho/viec/{v["id"]}/nhat-ky', json={'lan_nhan': v['lan_nhan'], 'dau': 1511, 'dong': ['x'] * 501}).status_code == 422
    # danh sách việc / sự kiện không mang nhật ký đang chạy
    assert 'nhat_ky_truc_tiep' not in may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()
    # máy không còn giữ việc → 409 mat_viec như gia hạn
    assert kh.post(f'/api/v1/tho/viec/{v["id"]}/nhat-ky', json={'lan_nhan': v['lan_nhan'] + 1, 'dau': 1, 'dong': ['x']}).json()['ma'] == 'mat_viec'

    # việc xong: cột xóa, trang đọc nhật ký cuối trong ket_qua
    assert kh.post(f'/api/v1/viec/{v["id"]}/xong', json={'lan_nhan': v['lan_nhan'], 'ket_qua': {'nhat_ky': '✅ xong Bước 1'}}).status_code == 200
    phien.refresh(nk)
    assert nk.nhat_ky_truc_tiep is None
    r = may_khach.get(url, headers=xem).json()
    assert (r['nguon'], r['trang_thai'], [d['chu'] for d in r['dong']]) == ('ket_qua', 'xong', ['✅ xong Bước 1'])

    # máy chủ bản cũ (không có tuyến nhật ký): máy thợ thôi gửi, vẫn gia hạn
    class MayChuCu:
        def __init__(self):
            self.gia_han_goi = 0

        def log(self, *a, **kw):
            raise tho.ServerError('Not Found', 404)

        def extend_lease(self, *a, **kw):
            self.gia_han_goi += 1
    cu = MayChuCu()
    g = tho.HeldJob(cu, v, paused=3600, interval_log=3600)
    g.write('a\n')
    g.extend_lease_now()
    g.write('b\n')
    assert (cu.gia_han_goi, g.send_log, g.has_pending_log()) == (1, False, False)


def test_chay_script_dua_tung_dong_vao_nhat_ky_bo_duong_dan_vung_tam(tmp_path):
    """chay_script (Bước 1 / 4 / đổi tên ở máy thợ) đưa từng dòng stdout vào GiuViec.ghi, bỏ đường dẫn vùng tạm như nhật ký cuối."""
    script = tmp_path / 'in_ra.py'
    script.write_text(f'print("một"); print(r"đọc {tmp_path}\\x.xlsx"); print("ba")', encoding='utf-8')

    class Giu:
        def __init__(self):
            self.on_lost, self.dong = [], []

        def write(self, d):
            self.dong.append(d.rstrip('\r\n'))
    g = Giu()
    ma, log = tho.run_script([str(script)], tmp_path, 'tinh_t/xa_p', g)
    assert ma == 0 and g.dong == ['một', 'đọc \\x.xlsx', 'ba'] and str(tmp_path) in log


def test_luot_day_khong_thay_buoc_1_vua_chay_tren_may_chu(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    """17/11/2026: lượt đẩy của máy quản trị (PUT nhap/…/ban-do/phan-loai) không thay phần Bước 1 vừa chạy trên máy chủ (bản web —
    trước 18/11 ở máy thợ) bằng bản cũ hơn —
    bảng giữ phiên Bước 1 mới nhất của từng TDP: máy quản trị gửi bản chạy trước / không rõ lúc chạy / không gửi TDP đó → giữ bản máy
    chủ (trả 'giu_may_chu'); gửi bản chạy sau → bản của máy quản trị thay; TDP không chạy trên máy chủ thì thay / bỏ như cũ."""
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Thôn A.xlsx': b'moi'})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})

    def day(*tdp):
        r = may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/phan-loai', headers=admin, json={
            'tdp': [{'tdp': t, 'phien': p, 'luc': luc, 'dong': {f'{i}_1': {'Mã tờ-thửa': f'{i}_1', 'Sheet nguồn': 'Đất khác'}}}
                    for i, (t, p, luc) in enumerate(tdp, 7)], 'quy_chu': {}})
        assert r.status_code == 200, r.text
        return [(g['tdp'], g['phien']) for g in r.json()['giu_may_chu']]

    def bang():
        phien.expire_all()
        out = {}
        for d in phien.query(M.ParcelClassification).filter_by(dia_ban_id=db_id):
            out[(d.thu_tu_tdp, d.tdp, d.phien)] = out.get((d.thu_tu_tdp, d.tdp, d.phien), 0) + 1
        return out
    assert day(('Thôn A', 'p_may', '2026-01-01T08:00:00'), ('Thôn B', 'p_b', '')) == []          # chưa có gì của máy thợ: thay như cũ
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', headers=nv,
                          json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Thôn A.xlsx', 'tdp': 'Thôn A'}).status_code == 201
    assert _lam(app_thu, kho, _chay_phan_loai('p1', 'Thôn A')) == 'xong'
    assert bang() == {(0, 'Thôn A', 'p1'): 110, (1, 'Thôn B', 'p_b'): 1}
    # máy quản trị gửi Thôn A chạy TRƯỚC lượt ở máy thợ → giữ bản máy thợ (đứng đầu); Thôn B đổi phiên, Thôn C mới: theo máy quản trị
    assert day(('thôn a', 'p_may', '2026-01-01T08:00:00'), ('Thôn B', 'p_b2', '2026-01-02T08:00:00'), ('Thôn C', 'p_c', '')) == [('Thôn A', 'p1')]
    assert bang() == {(0, 'Thôn A', 'p1'): 110, (1, 'Thôn B', 'p_b2'): 1, (2, 'Thôn C', 'p_c'): 1}
    # không gửi Thôn A / gửi mà không rõ lúc chạy (day_len bản cũ): vẫn giữ; Thôn C máy quản trị đã bỏ → bỏ
    assert day(('Thôn B', 'p_b2', '')) == [('Thôn A', 'p1')] and bang() == {(0, 'Thôn A', 'p1'): 110, (1, 'Thôn B', 'p_b2'): 1}
    assert day(('Thôn A', 'p_may', ''), ('Thôn B', 'p_b2', '')) == [('Thôn A', 'p1')] and (0, 'Thôn A', 'p1') in bang()
    nk = phien.query(M.AuditLog).filter_by(dia_ban_id=db_id, doi_tuong='ban_do', hanh_dong='day_len').order_by(M.AuditLog.id.desc()).first()
    assert [(g['tdp'], g['phien']) for g in nk.sau['giu_may_chu']] == [('Thôn A', 'p1')]
    # máy quản trị chạy lại Bước 1 của Thôn A SAU lượt ở máy thợ → bản của máy quản trị thay; từ đó Thôn A không còn là của máy thợ
    assert day(('Thôn A', 'p_may_moi', '2999-01-01T08:00:00'), ('Thôn B', 'p_b2', '')) == []
    assert bang() == {(0, 'Thôn A', 'p_may_moi'): 1, (1, 'Thôn B', 'p_b2'): 1}
    assert day(('Thôn B', 'p_b2', '')) == [] and bang() == {(0, 'Thôn B', 'p_b2'): 1}


def test_lam_viec_chay_buoc_1_that(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    """Máy làm việc của máy chủ (lam_viec.lam_mot_viec) nhận việc Bước 1 và chạy scripts/1_process_land_data.py THẬT trên vùng tạm: file
    kết quả vào cây tệp (tải về được), bảng phan_loai_thua theo phiên, Bước 2 tự xếp rồi cũng do máy chủ làm — không cần máy thợ."""
    from test_stage1 import make_tdp
    tdp = tmp_path / 'TDP Thôn A.xlsx'
    make_tdp(tdp, [('1_1', 1, 1, 1, 'Nguyễn A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'Trần B', 'y', 200, 'LUC', None)])
    admin, kh, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Thôn A.xlsx': tdp.read_bytes()})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', headers=nv, json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Thôn A.xlsx', 'tdp': 'Thôn A'})
    assert r.status_code == 201, r.text
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['buoc_1']}).json()['viec'] is None          # máy thợ không nhận
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho) == 'xong'
    v = may_khach.get(f'/api/v1/viec/{r.json()["id"]}', headers=nv).json()
    kq = v['ket_qua']
    assert v['trang_thai'] == 'xong' and kq['ma_thoat'] == 0, kq.get('nhat_ky')
    assert 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx' in kq['tep'] and kq['phan_loai'] == {'so_thua': 2, 'tdp': 'Thôn A', 'phien': 'p1', 'canh_bao_nham_so_thua': {'so': 0, 'ds': []}}
    assert 'banin_buoc1_' not in kq['nhat_ky'] and kq['dong_thong_ke']
    assert phien.query(M.ParcelClassification).filter_by(dia_ban_id=db_id).count() == 2
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/tep/tai', params={'duong': 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'}, headers=nv)
    assert r.status_code == 200 and r.content[:2] == b'PK'
    # Bước 2 (đã tự xếp) cũng chạy trên máy chủ: hai thửa của phiên thêm vào sổ theo dõi đã đẩy lên
    truoc = phien.query(M.ParcelTracking).filter_by(dia_ban_id=db_id).count()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho) == 'xong'
    assert phien.query(M.ParcelTracking).filter_by(dia_ban_id=db_id).count() == truoc + 2


def test_nhat_ky_buoc_1_tren_may_chu_va_huy(phien, may_khach, vao, goc, kho, tho_khach, app_thu, tmp_path):
    """Trong lúc máy chủ chạy Bước 1: nhật ký gửi dần (bỏ đường dẫn vùng tạm), câu "Máy chủ đang chạy Bước 1", trang đọc bằng
    nhat-ky-truc-tiep; người dùng Hủy giữa chừng → lần gửi kế nhận mat_viec, script dừng, không ghi file nào, việc giữ trạng thái hủy."""
    admin, _, _ = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi'})
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    vid = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': 'p1', 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=admin).json()['id']
    url = f'/api/v1/viec/{vid}/nhat-ky-truc-tiep'
    thay = {}

    def chay(goc_, tho_, gui):
        gui(['[BƯỚC 1] Đọc file\n', f'   ✓ {goc_ / tho_["thu_muc_dia_ban"]}/dau_vao/excel/TDP Mới.xlsx: 2 dòng\n'], 1)
        thay['dang'] = may_khach.get(url, headers=xem).json()
        assert may_khach.post(f'/api/v1/viec/{vid}/huy', headers=admin).status_code == 200
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / 'p1' / 'phan_loai'
        out.mkdir(parents=True)
        (out / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'x')
        gui(['dòng 3\n'], 3)
        return 0, 'xong'
    with pytest.raises(ApiError) as e:
        _lam(app_thu, kho, chay)
    assert e.value.code == V.LOST_JOB
    r = thay['dang']
    assert (r['nguon'], r['trang_thai'], r['thong_bao']) == ('truc_tiep', 'dang_lam', buoc_1.RUNNING_MESSAGE)
    assert [(d['so'], d['chu'], d['lop']) for d in r['dong']] == [(1, '[BƯỚC 1] Đọc file', 'step'),
                                                                  (2, '   ✓ dau_vao/excel/TDP Mới.xlsx: 2 dòng', 'ok')]
    assert phien.get(M.Job, vid).trang_thai == 'huy' and TDB.read(phien, db_id, 'dot/') == {}
    # máy làm việc của máy chủ (lam_viec) coi là mất việc, không làm gì thêm
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho) is None


def test_chay_buoc_1_gui_dan_va_dung_script(monkeypatch, tmp_path):
    """chay_buoc_1 chạy scripts/<script> của kế hoạch (DAT → thư mục địa bàn), gửi dần từng lô dòng in ra; gui ném (việc bị hủy) → dừng
    script ngay, ném tiếp; script chạy quá SCRIPT_TIMEOUT_SECONDS → dừng, mã 124 kèm dòng ✗."""
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts' / 'in_ra.py').write_text(
        'import sys, time\nprint("một", *sys.argv[1:])\nsys.stdout.flush()\ntime.sleep(float(sys.argv[2]))\nprint("hai")\n', encoding='utf-8')
    monkeypatch.setattr(bo_chay, 'PROJECT_ROOT', tmp_path)
    monkeypatch.setattr(buoc_1, 'LOG_FLUSH_INTERVAL_SECONDS', 0.2)
    tho_ = {'script': 'in_ra.py', 'doi_so': [f'{MT.LOCALITY_PLACEHOLDER}/a.xlsx', '0.5'], 'thu_muc_dia_ban': 'data/t/x', 'ma_dia_ban': 't/x'}
    lo = []
    ma, log = buoc_1.run_step1(tmp_path / 'goc', tho_, lambda dong, dau: lo.append((dau, [d.rstrip('\r\n') for d in dong])))
    assert ma == 0 and log.splitlines()[1] == 'hai'
    goc_db = str(tmp_path / 'goc' / 'data/t/x')
    assert [d for _, ds in lo for d in ds] == [f"một {goc_db}/a.xlsx 0.5", "hai"]
    assert all(b[0] == sum(len(x[1]) for x in lo[:i]) + 1 for i, b in enumerate(lo))      # số dòng đầu mỗi lô liền nhau

    def gui_huy(dong, dau):
        if dong:
            raise ApiError(409, V.LOST_JOB, 'mất việc')
    bat_dau = time.monotonic()
    with pytest.raises(ApiError):
        buoc_1.run_step1(tmp_path / 'goc', {**tho_, 'doi_so': ['x', '30']}, gui_huy)
    assert time.monotonic() - bat_dau < 15
    monkeypatch.setattr(buoc_1, 'SCRIPT_TIMEOUT_SECONDS', 0.5)
    ma, log = buoc_1.run_step1(tmp_path / 'goc', {**tho_, 'doi_so': ['x', '30']}, lambda *_: None)
    assert ma == 124 and log.rstrip().endswith('— đã dừng.') and time.monotonic() - bat_dau < 30
