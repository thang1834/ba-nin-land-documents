"""Kiểm chéo tuyến trang Rà soát OCR qua cửa Rust (PR #672): đầu vào lạ, khóa gửi lại dùng sai, quyền, khôi phục theo nhánh lạ, lượt lịch sử
(`banin.luot`: mọi dòng một yêu cầu chung một lượt, khác lượt yêu cầu khác — ảnh chụp bảng của test_cua_rust_ra_soat.py che lượt nên không
thấy), và hai người cùng ghi một dòng / một hồ sơ (Python / cửa xen kẽ).

Cách so như test_cua_rust_ra_soat.py: cùng chuỗi yêu cầu chạy lần lượt thẳng Python rồi qua cửa trên cùng CSDL thử, so trả lời + ảnh chụp mọi
bảng; thêm so cách chia lượt của lich_su / nhat_ky."""

import threading
import unicodedata

import pytest
from sqlalchemy import text

from .test_cua_rust_ghi import GIO, B, _anh, _cho, _dem, _dien, _so_anh, _so_tra_loi, may  # noqa: F401 — may: fixture
from .test_cua_rust_ra_soat import DL, DON, HS1_1, HS1_2, HS1_T, PO, RS, SQL, XA, _gieo_ra_soat

NFD = lambda s: unicodedata.normalize('NFD', s)  # noqa: E731


def GHI(ten, cau):
    """Bước sửa thẳng CSDL giữa chuỗi (cùng câu ở cả hai lần chạy); không gửi yêu cầu nào."""
    return {'ten': ten, 'ghi': cau}


def _luot(m):
    """Cách chia lượt: dãy (bảng, chỉ số lượt theo thứ tự gặp) của lich_su rồi nhat_ky theo id — so được giữa hai lần chạy."""
    ra = []
    with m.engine.connect() as kn:
        for bang in ('lich_su', 'nhat_ky'):
            so = {}
            for (l,) in kn.execute(text(f'SELECT luot FROM {bang} ORDER BY id')):
                ra.append((bang, None if l is None else so.setdefault(l, len(so))))
    return ra


def _chay(m, kh, buoc):
    c = _gieo_ra_soat(m)
    ra = []
    for b in buoc:
        if 'sql' in b:
            c[b['ten']] = _dem(m, _dien(b['sql'], c))
            ra.append(None)
            continue
        if 'ghi' in b:
            with m.engine.begin() as kn:
                kn.execute(text(_dien(b['ghi'], c)))
            ra.append(None)
            continue
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _anh(m), _luot(m)


def _so(may, buoc):
    ra_py, anh_py, luot_py = _chay(may, may.py, buoc)
    ra_rs, anh_rs, luot_rs = _chay(may, may.rs, buoc)
    for anh in (anh_py, anh_rs):
        for d in anh['khoa_lap']:
            d['bam_than'] = 'CHE'           # thân có mã lượt (uuid mỗi yêu cầu) ở bước khôi phục lượt
    lech = []
    for b, a, r in zip(buoc, ra_py, ra_rs):
        if a is None:
            continue
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        # 423: `viec.tham_so` chép nguyên chữ JSONB (csdl::json — có dấu cách sau ':'), như GET /viec của cửa từ trước: chỉ so nội dung
        elif not b['bo'] and r.status_code != 423 and GIO.sub('GIỜ', a.content.decode()) != GIO.sub('GIỜ', r.content.decode()):
            lech.append(f'{b["ten"]}: thân khác từng byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert luot_py == luot_rs
    return dict(zip([b['ten'] for b in buoc], ra_rs))


P = {'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}
LA = [
    # --- lưu: chữ NFD, khóa form lạ, số lạ, trường thừa / null / sai kiểu
    B('luu_nfd', 'nv', 'PATCH', RS + '/' + HS1_1, json={**P, 'form': {'H': NFD(' Nguyễn  Văn Á '), 'X': NFD('Thôn Alpha')},
                                                         'ghi_chu': NFD(' Ghi chú ')}),
    B('luu_khoa_form_la', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'form': {'_trang_thai': 'Đã kiểm', '_id': 'X', '_file_gcn': 'a.pdf',
                                                                             '_yellow': 'H', '_khong_cot': 'AJ', '': 'x'}}),
    # 30 chữ số: ở test_dien_tich_30_chu_so (bản Rust ghi rồi mới nhường — bộ đếm lich_su nhảy một số). Ở đây 15 chữ số (vừa i64).
    *[B(f'luu_dt_{i}', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'phien_ban': '{pb_hs1_2}', 'form': {'AA': v}})
      for i, v in enumerate(['1' * 15, 'inf', 'nan', '1e400', '-0', '0,0', ' ', '１２'])],
    B('luu_truong_thua', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'phien_ban': '{pb_hs1_2}', 'x': 1, 'id': 5, 'form': {'K': 'Nam'}}),
    B('luu_ghi_chu_null', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'ghi_chu': None}),
    B('luu_form_null', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'form': None}),
    B('luu_form_ds', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'form': ['H']}),
    B('luu_tt_rong', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'trang_thai': ''}),
    B('luu_tt_so', 'nv', 'PATCH', RS + '/' + HS1_2, json={**P, 'trang_thai': 1}),
    B('luu_pb_chu', 'nv', 'PATCH', RS + '/' + HS1_2, 'python', json={**P, 'phien_ban': '1'}),
    B('luu_pb_lon', 'nv', 'PATCH', RS + '/' + HS1_2, 'python', json={**P, 'phien_ban': 10 ** 20}),
    B('luu_pb_thuc', 'nv', 'PATCH', RS + '/' + HS1_2, 'python', json={**P, 'phien_ban': 1.0}),
    B('luu_mang', 'nv', 'PATCH', RS + '/' + HS1_2, 'python', json=[]),
    B('luu_text', 'nv', 'PATCH', RS + '/' + HS1_2, 'python', content=b'{}', headers={'Content-Type': 'text/plain'}),
    # --- quyền: 404 trước 403
    B('luu_nv2', 'nv2', 'PATCH', RS + '/' + HS1_1, json=P),
    B('luu_nv2_khong_co', 'nv2', 'PATCH', RS + '/999999', json=P),
    B('luu_xem_khong_co', 'xem', 'DELETE', RS + '/999999?phien_ban=1'),
    B('chep_xa_khac', 'nv', 'POST', RS + '/' + XA + '/chep', json=P),
    # --- Idempotency-Key dùng sai
    B('luu_khoa', 'nv', 'PATCH', RS + '/' + HS1_2, khoa='k-x', json={**P, 'phien_ban': '{pb_hs1_2}', 'form': {'K': 'Nữ'}}),
    B('luu_khoa_than_khac', 'nv', 'PATCH', RS + '/' + HS1_2, khoa='k-x', json={**P, 'form': {'K': 'Nam'}}),
    B('chep_khoa_cua_luu', 'nv', 'POST', RS + '/' + HS1_2 + '/chep', khoa='k-x', json={**P, 'phien_ban': '{pb_hs1_2}', 'form': {'K': 'Nữ'}}),
    B('luu_khoa_dai', 'nv', 'PATCH', RS + '/' + HS1_2, khoa='x' * 101, json={}),
    B('luu_khoa_dai_404', 'nv', 'PATCH', RS + '/999999', khoa='x' * 101, json=P),
    # --- chép / xóa
    SQL('pb_hs1_1', "SELECT phien_ban FROM ra_soat_dong WHERE ma_dong = 'HS1#1'"),
    B('chep_1', 'nv', 'POST', RS + '/' + HS1_1 + '/chep', json={'phien_ban': '{pb_hs1_1}', 'form': {'H': 'Chép A'}, 'trang_thai': 'Loại bỏ'}),
    B('chep_2', 'nv', 'POST', RS + '/' + HS1_1 + '/chep', json={'phien_ban': '{pb_hs1_1}', 'trang_thai': 'Chưa kiểm'}),
    B('chep_don', 'nv', 'POST', RS + '/' + DON + '/chep', json={**P, 'form': {'V': '9', 'W': '99', 'T': ''}, 'trang_thai': 'Đã kiểm'}),
    SQL('id_tay2', "SELECT id FROM ra_soat_dong WHERE ma_dong = 'HS1#tay2'"),
    B('luu_tay2', 'nv', 'PATCH', RS + '/{id_tay2}', json={**P, 'form': {'H': 'Tay Hai', 'AJ': 'LUC'}}),
    B('xoa_tay2', 'nv', 'DELETE', RS + '/{id_tay2}?phien_ban=2'),
    B('xoa_tay2_lai', 'nv', 'DELETE', RS + '/{id_tay2}?phien_ban=2'),
    B('xoa_pb_am', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=-1', 'python'),
    B('xoa_pb_lon', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=99999999999', 'python', bo=('loi', 'ma_loi')),  # Python: 500
    B('xoa_pb_0', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=007'),
    B('xoa_pb_lap', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=7&phien_ban=1'),
    # --- đang làm
    B('dl_unicode', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': '🙂' * 64, 'phien_ocr_id': '{po_a}', 'ma_ho_so': NFD('Hồ sơ'),
                                                               'bang': 'b' * 200}),
    B('dl_65', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': '🙂' * 65}),
    B('dl_bang_null', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't', 'bang': None}),
    B('dl_phien_true', 'nv', 'PUT', DL + '/{db0}/dang-lam', 'python', json={'tab': 't', 'phien_ocr_id': True}),
    B('dl_phien_null_co_ho_so', 'admin', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 'a', 'phien_ocr_id': None, 'ma_ho_so': 'HS1', 'z': 1}),
    B('dl_khac_thay', 'admin', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 'a2', 'phien_ocr_id': '{po_a}', 'ma_ho_so': 'HS2'}),
    B('dl_nv_thay', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 'b'}),
    B('roi_unicode', 'nv', 'DELETE', DL + '/{db0}/dang-lam?tab=%F0%9F%99%82'),
    B('roi_65', 'nv', 'DELETE', DL + '/{db0}/dang-lam?tab=' + 'x' * 65),
    B('roi_khong_db', 'nv', 'DELETE', DL + '/999999/dang-lam?tab=a'),
    B('dl_sau', 'admin', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 'a3'}),
    B('bang_sau', 'nv', 'GET', PO + '/{po_a}/ra-soat'),
]
# phiên bản HS1#2 lúc chạy từng bước: bước lấy lại ngay trước mỗi lần dùng
LA = [x for b in LA for x in ([SQL('pb_hs1_2', "SELECT phien_ban FROM ra_soat_dong WHERE ma_dong = 'HS1#2'")] if 'pb_hs1_2' in str(b) else [])
      + [b]]


def test_dau_vao_la_trung_ban_python(may):
    ra = _so(may, LA)
    assert ra['luu_nfd'].status_code == 200 and ra['chep_1'].json()['dong_moi']['_id'] == 'HS1#tay2' and ra['chep_2'].status_code == 409
    assert ra['luu_khoa_than_khac'].json()['ma'] == 'khoa_lap_khac' and ra['chep_khoa_cua_luu'].json()['ma'] == 'khoa_lap_khac'
    assert (ra['luu_nv2'].status_code, ra['luu_nv2_khong_co'].status_code, ra['luu_xem_khong_co'].status_code) == (403, 404, 404)


KP = RS + '/' + HS1_1 + '/khoi-phuc'
KPL = PO + '/{po_a}/khoi-phuc-luot'
KHOI_PHUC = [
    B('luu_a', 'nv', 'PATCH', RS + '/' + HS1_1, json={'phien_ban': 1, 'form': {'H': 'A1', 'K': 'Nữ'}, 'trang_thai': 'Đã kiểm', 'ghi_chu': 'g'}),
    SQL('ls_a', "SELECT max(id) FROM lich_su WHERE viec = 'sua' AND ma = 'HS1#1'"),
    B('kp_o_rong', 'nv', 'POST', KP, json={'phien_ban': 2, 'lich_su_id': '{ls_a}', 'o': []}),
    B('kp_o_null', 'nv', 'POST', KP, json={'phien_ban': 2, 'lich_su_id': '{ls_a}', 'o': None, 'dong_y': None}),
    B('kp_dong_y_so', 'nv', 'POST', KP, 'python', json={'phien_ban': 3, 'lich_su_id': '{ls_a}', 'dong_y': 1}),
    B('kp_o_so', 'nv', 'POST', KP, 'python', json={'phien_ban': 3, 'lich_su_id': '{ls_a}', 'o': [1]}),
    B('kp_o_trung', 'nv', 'POST', KP, json={'phien_ban': 3, 'lich_su_id': '{ls_a}', 'o': ['H', 'H']}),
    B('kp_lai_lan_khoi_phuc', 'nv', 'POST', KP, json={'phien_ban': 3, 'lich_su_id': '{ls_a}', 'o': ['ghi_chu', 'trang_thai']}),
    SQL('ls_kp', "SELECT max(id) FROM lich_su WHERE viec = 'sua' AND ma = 'HS1#1' AND nguon = 'khoi_phuc'"),
    B('kp_cua_kp', 'nv', 'POST', KP, json={'phien_ban': 4, 'lich_su_id': '{ls_kp}'}),
    # lần sửa của dòng ở phiên khác / lần thêm: 404
    B('luu_xa', 'admin', 'PATCH', RS + '/' + XA, json={'phien_ban': 1, 'form': {'H': 'Xã B'}, 'trang_thai': 'Chưa kiểm'}),
    SQL('ls_xa', "SELECT max(id) FROM lich_su WHERE viec = 'sua' AND ma = 'X#1'"),
    B('kp_phien_khac', 'admin', 'POST', KP, json={'phien_ban': 5, 'lich_su_id': '{ls_xa}'}),
    B('chep_hs2', 'nv', 'POST', RS + '/' + HS1_2 + '/chep', json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}),
    SQL('ls_them', "SELECT max(id) FROM lich_su WHERE viec = 'them'"),
    B('kp_lan_them', 'nv', 'POST', KP, json={'phien_ban': 5, 'lich_su_id': '{ls_them}'}),
    B('kpd_lan_them', 'nv', 'POST', PO + '/{po_a}/khoi-phuc-dong', json={'lich_su_id': '{ls_them}'}),
    # dòng đơn: o rỗng vẫn tính lại C theo V / W
    B('luu_don', 'nv', 'PATCH', RS + '/' + DON, json={'phien_ban': 1, 'form': {'V': '4', 'W': '44', 'H': 'Đơn Sửa'}, 'trang_thai': 'Chưa kiểm'}),
    SQL('ls_don', "SELECT max(id) FROM lich_su WHERE viec = 'sua' AND ma = 'CHUACOGIAY_07519_1_1#1'"),
    GHI('c_lech', "UPDATE ra_soat_dong SET gia_tri = gia_tri || '{\"C\": \"SAI\"}', phien_ban = phien_ban + 1 WHERE ma_dong = 'CHUACOGIAY_07519_1_1#1'"),
    B('kp_don_o_rong', 'nv', 'POST', RS + '/' + DON + '/khoi-phuc', json={'phien_ban': 3, 'lich_su_id': '{ls_don}', 'o': []}),
    B('kp_don_c', 'nv', 'POST', RS + '/' + DON + '/khoi-phuc', json={'phien_ban': 4, 'lich_su_id': '{ls_don}', 'o': ['C']}),
    B('kp_don', 'nv', 'POST', RS + '/' + DON + '/khoi-phuc', json={'phien_ban': 4, 'lich_su_id': '{ls_don}', 'dong_y': True}),
    # sửa dòng tay → xóa → thêm lại (id mới) → khôi phục lần sửa cũ theo mã dòng
    B('luu_tay', 'nv', 'PATCH', RS + '/' + HS1_T, json={'phien_ban': 1, 'form': {'H': 'Tay Mới', 'AA': '7'}, 'trang_thai': 'Đã kiểm'}),
    SQL('ls_tay', "SELECT max(id) FROM lich_su WHERE viec = 'sua' AND ma = 'HS1#tay1'"),
    B('xoa_tay', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=2'),
    SQL('ls_xoa', "SELECT max(id) FROM lich_su WHERE viec = 'xoa' AND ma = 'HS1#tay1'"),
    SQL('luot_xoa', "SELECT luot FROM lich_su WHERE id = {ls_xoa}"),
    B('kpd', 'nv', 'POST', PO + '/{po_a}/khoi-phuc-dong', json={'lich_su_id': '{ls_xoa}'}),
    SQL('id_tay_moi', "SELECT id FROM ra_soat_dong WHERE ma_dong = 'HS1#tay1'"),
    B('kp_theo_ma', 'nv', 'POST', RS + '/{id_tay_moi}/khoi-phuc', json={'phien_ban': 1, 'lich_su_id': '{ls_tay}'}),
    B('kpl_xoa_da_co', 'nv', 'POST', KPL, json={'luot': '{luot_xoa}'}),
    # khôi phục lượt của một lần khôi phục (đảo lại), lượt dài / sai kiểu
    SQL('luot_kp', "SELECT luot FROM lich_su WHERE nguon = 'khoi_phuc' AND ma = 'HS1#tay1' ORDER BY id DESC LIMIT 1"),
    B('kpl_cua_kp', 'nv', 'POST', KPL, khoa='k-kpl', json={'luot': '{luot_kp}'}),
    B('kpl_cua_kp_lai', 'nv', 'POST', KPL, khoa='k-kpl', json={'luot': '{luot_kp}'}),
    B('kpl_dai', 'nv', 'POST', KPL, json={'luot': 'x' * 61}),
    B('kpl_so', 'nv', 'POST', KPL, json={'luot': 5}),
    B('kpl_null', 'nv', 'POST', KPL, json={'luot': None}),
    B('kpl_khong_quyen', 'nv2', 'POST', KPL, json={'luot': '{luot_kp}'}),
    B('kpd_null', 'nv', 'POST', PO + '/{po_a}/khoi-phuc-dong', json={'lich_su_id': None}),
    B('kpd_chu', 'nv', 'POST', PO + '/{po_a}/khoi-phuc-dong', 'python', json={'lich_su_id': '1'}),
    B('bang_sau', 'nv', 'GET', PO + '/{po_a}/ra-soat'),
]


def test_khoi_phuc_nhanh_la_trung_ban_python(may):
    ra = _so(may, KHOI_PHUC)
    assert ra['kp_theo_ma'].status_code == 200 and ra['kpd'].status_code == 201, ra['kp_theo_ma'].text
    assert (ra['kp_phien_khac'].status_code, ra['kp_lan_them'].status_code, ra['kpd_lan_them'].status_code) == (404, 404, 404)
    assert ra['kpl_cua_kp_lai'].headers.get('idempotent-replayed') == 'true'


EP_1 = '{ep_ra_soat_xlsx_ep_1}'
MO_EP, DONG_EP = "UPDATE viec SET trang_thai = '{tt}' WHERE khoa_trung = 'ocr:ocr_ep'", "UPDATE viec SET trang_thai = 'xong' WHERE khoa_trung = 'ocr:ocr_ep'"
KPL_EP = PO + '/{po_ep}/khoi-phuc-luot'
EP_CHAN = [
    # tạm tắt việc Ép chạy lại để có lịch sử sửa / xóa của phiên đó, rồi mở lại: mọi lần khôi phục phải 423 (chờ / đang chạy)
    GHI('tat_ep', DONG_EP),
    GHI('them_tay', "INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so) VALUES ({po_ep}, 'ra_soat.xlsx', 'EP#tay1', 'EP')"),
    SQL('id_ep_tay', "SELECT id FROM ra_soat_dong WHERE ma_dong = 'EP#tay1'"),
    B('luu_ep', 'admin', 'PATCH', RS + '/' + EP_1, json={'phien_ban': 1, 'form': {'H': 'Ép Sửa'}, 'trang_thai': 'Đã kiểm'}),
    SQL('ls_ep', "SELECT max(id) FROM lich_su WHERE viec = 'sua' AND ma = 'EP#1'"),
    SQL('luot_ep', "SELECT luot FROM lich_su WHERE id = {ls_ep}"),
    B('xoa_ep_tay', 'admin', 'DELETE', RS + '/{id_ep_tay}?phien_ban=1'),
    SQL('ls_ep_xoa', "SELECT max(id) FROM lich_su WHERE viec = 'xoa' AND ma = 'EP#tay1'"),
    SQL('luot_ep_xoa', "SELECT luot FROM lich_su WHERE id = {ls_ep_xoa}"),
    *[x for tt in ('cho', 'dang_lam') for x in (
        GHI(f'mo_ep_{tt}', MO_EP.format(tt=tt)),
        B(f'kp_ep_{tt}', 'admin', 'POST', RS + '/' + EP_1 + '/khoi-phuc', khoa=f'k-{tt}', json={'phien_ban': 2, 'lich_su_id': '{ls_ep}'}),
        B(f'kpd_ep_{tt}', 'admin', 'POST', PO + '/{po_ep}/khoi-phuc-dong', khoa=f'k-{tt}', json={'lich_su_id': '{ls_ep_xoa}'}),
        B(f'kpl_ep_{tt}', 'admin', 'POST', KPL_EP, json={'luot': '{luot_ep}'}),
        B(f'kpl_ep_xoa_{tt}', 'admin', 'POST', KPL_EP, json={'luot': '{luot_ep_xoa}'}),
        B(f'bang_ep_{tt}', 'admin', 'GET', PO + '/{po_ep}/ra-soat'),
        GHI(f'tat_ep_{tt}', DONG_EP))],
    B('kpl_ep_mo', 'admin', 'POST', KPL_EP, json={'luot': '{luot_ep}'}),
    B('kpd_ep_mo', 'admin', 'POST', PO + '/{po_ep}/khoi-phuc-dong', json={'lich_su_id': '{ls_ep_xoa}'}),
]


def test_khoi_phuc_khi_ep_chay_lai_trung_ban_python(may):
    ra = _so(may, EP_CHAN)
    assert {ra[f'{k}_ep_{tt}'].status_code for k in ('kp', 'kpd', 'kpl') for tt in ('cho', 'dang_lam')} == {423}
    assert {ra[f'kpl_ep_xoa_{tt}'].status_code for tt in ('cho', 'dang_lam')} == {423}
    assert (ra['kpl_ep_mo'].status_code, ra['kpd_ep_mo'].status_code) == (200, 201)


DONG_SO_NEN = "UPDATE viec SET trang_thai = 'xong' WHERE loai = 'cap_nhat_so' AND trang_thai IN ('cho', 'dang_lam')"
HEN = [
    # khôi phục làm dòng thành Đã kiểm khi chưa có việc ghi sổ nền nào mở: phải tạo việc mới (sự kiện 'them' viec)
    GHI('them_da_kiem', "INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, gia_tri) VALUES "
                        "({po_a}, 'ra_soat.xlsx', 'HS1#tay9', 'HS1', 'Đã kiểm', '{\"H\": \"Chín\"}')"),
    SQL('id9', "SELECT id FROM ra_soat_dong WHERE ma_dong = 'HS1#tay9'"),
    B('xoa9', 'nv', 'DELETE', RS + '/{id9}?phien_ban=1'),
    SQL('ls9', "SELECT max(id) FROM lich_su WHERE viec = 'xoa' AND ma = 'HS1#tay9'"),
    B('kpd9', 'nv', 'POST', PO + '/{po_a}/khoi-phuc-dong', json={'lich_su_id': '{ls9}'}),
    GHI('dong_so_1', DONG_SO_NEN),
    SQL('id9b', "SELECT id FROM ra_soat_dong WHERE ma_dong = 'HS1#tay9'"),
    B('luu9_chua', 'nv', 'PATCH', RS + '/{id9b}', json={'phien_ban': 1, 'form': {'H': 'Chín Sửa'}, 'trang_thai': 'Chưa kiểm'}),
    SQL('luot9', "SELECT luot FROM lich_su WHERE ma = 'HS1#tay9' ORDER BY id DESC LIMIT 1"),
    SQL('ls9s', "SELECT max(id) FROM lich_su WHERE ma = 'HS1#tay9' AND viec = 'sua'"),
    B('kpl9', 'nv', 'POST', PO + '/{po_a}/khoi-phuc-luot', json={'luot': '{luot9}'}),
    GHI('dong_so_2', DONG_SO_NEN),
    B('luu9_chua_2', 'nv', 'PATCH', RS + '/{id9b}', json={'phien_ban': 3, 'form': {'H': 'Chín Hai'}, 'trang_thai': 'Chưa kiểm'}),
    SQL('ls9s2', "SELECT max(id) FROM lich_su WHERE ma = 'HS1#tay9' AND viec = 'sua'"),
    B('kp9', 'nv', 'POST', RS + '/{id9b}/khoi-phuc', json={'phien_ban': 4, 'lich_su_id': '{ls9s2}'}),
    B('bang_sau', 'nv', 'GET', PO + '/{po_a}/ra-soat'),
]


def test_khoi_phuc_hen_ghi_so_nen_trung_ban_python(may):
    ra = _so(may, HEN)
    assert (ra['kpd9'].status_code, ra['kpl9'].status_code, ra['kp9'].status_code) == (201, 200, 200)
    assert _dem(may, "SELECT count(*) FROM viec WHERE loai = 'cap_nhat_so' AND tham_so ->> 'bang' = 'ra_soat.xlsx'") == 3    # kpd9, kpl9, kp9 (việc gieo không có tham_so.bang)
    assert ra['kp9'].json()['da_hen_so_nen'] is True


def test_gui_lai_trung_tung_byte(may):
    """Phản hồi phát lại (Idempotency-Key) và phản hồi thường của lưu / chép: thân trùng từng byte giữa Python và cửa."""
    tho = []
    for kh in (may.py, may.rs):
        c = _gieo_ra_soat(may)
        h = {**c['h']['nv'], 'Idempotency-Key': 'k-byte'}
        than = {'phien_ban': 1, 'form': {'H': 'Byte Á', 'AA': '12,5'}, 'trang_thai': 'Đã kiểm'}
        tho.append([kh.patch(f'{RS}/{c["a_ra_soat_xlsx_hs1_1"]}', headers=h, json=than).content for _ in range(2)])
        h2 = {**c['h']['nv'], 'Idempotency-Key': 'k-byte2'}
        tho[-1] += [kh.post(f'{RS}/{c["a_ra_soat_xlsx_hs1_2"]}/chep', headers=h2, json=P).content for _ in range(2)]
    tho = [[GIO.sub('GIỜ', x.decode()) for x in d] for d in tho]
    assert tho[0] == tho[1]


def test_lich_su_dung_nguoi_nguon_luot_qua_cua(may):
    """Qua cửa: lần thêm chép (sửa dòng gốc + thêm dòng) một lượt chung cho lich_su và nhat_ky, đúng người / email / thiết bị, nguồn tay;
    khôi phục lượt: nguồn khoi_phuc, một lượt mới."""
    c = _gieo_ra_soat(may)
    h = c['h']['nv']
    r = may.rs.post(f'{RS}/{c["a_ra_soat_xlsx_hs1_1"]}/chep', headers=h, json={'phien_ban': 1, 'form': {'H': 'Lượt'}, 'trang_thai': 'Đã kiểm'})
    assert r.status_code == 201 and r.headers['x-banin-cua'] == 'rust', r.text
    nd = _dem(may, "SELECT id FROM nguoi_dung WHERE email = 'nv@gmail.com'")
    with may.engine.connect() as kn:
        ls = kn.execute(text("SELECT viec, nguoi_dung_id, email, thiet_bi_id, nguon, luot FROM lich_su WHERE ma LIKE 'HS1#%' AND nguon <> 'khac' ORDER BY id")).all()
        nk = kn.execute(text("SELECT hanh_dong, nguoi_dung_id, nguon, luot FROM nhat_ky WHERE doi_tuong = 'ra_soat_dong' ORDER BY id")).all()
    assert [x.viec for x in ls] == ['sua', 'them'] and {x.luot for x in ls} == {x.luot for x in nk} and len({x.luot for x in ls}) == 1
    assert {(x.nguoi_dung_id, x.email, x.nguon) for x in ls} == {(nd, 'nv@gmail.com', 'tay')} and all(x.thiet_bi_id for x in ls)
    assert {(x.nguoi_dung_id, x.nguon) for x in nk} == {(nd, 'tay')}
    luot = ls[0].luot
    r = may.rs.post(f'{PO}/{c["po_a"]}/khoi-phuc-luot', headers=h, json={'luot': luot})
    assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust', r.text
    with may.engine.connect() as kn:
        moi = kn.execute(text("SELECT nguon, luot, email FROM lich_su WHERE luot <> :l AND nguon <> 'khac'"), {'l': luot}).all()
    assert moi and {(x.nguon, x.email) for x in moi} == {('khoi_phuc', 'nv@gmail.com')} and len({x.luot for x in moi}) == 1


# ------------------------------------------------------------------------------------------------------------ cùng lúc
def _cung_luc(may, khoa_sql, viec):
    """Giữ khóa (khoa_sql trong giao dịch riêng), chạy các yêu cầu `viec` [(client, method, url, kw)] lần lượt cho tới khi từng cái đứng chờ
    khóa, rồi nhả → các trả lời."""
    kq = {}
    cho = "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type IN ('Lock', 'LWLock') AND datname = current_database()"
    with may.engine.connect() as giu:
        gd = giu.begin()
        giu.execute(text(khoa_sql))
        luong = [threading.Thread(target=lambda i=i, v=v: kq.__setitem__(i, v[0].request(v[1], v[2], **v[3]))) for i, v in enumerate(viec)]
        try:
            for i, t in enumerate(luong):
                t.start()
                _cho(may, cho, i + 1)
        finally:
            gd.rollback()
        for t in luong:
            t.join(30)
    return [kq[i] for i in range(len(viec))]


CAP = [('py', 'rs'), ('rs', 'py'), ('rs', 'rs')]


@pytest.mark.parametrize('dau, sau', CAP)
def test_hai_nguoi_luu_cung_dong(may, dau, sau):
    """Hai người lưu cùng một dòng cùng phiên bản: một người được, người kia 409 kèm bản mới; lịch sử / nhật ký đúng một lần sửa."""
    c = _gieo_ra_soat(may)
    id_ = c['a_ra_soat_xlsx_hs1_1']
    viec = [(getattr(may, k), 'PATCH', f'{RS}/{id_}', {'headers': c['h'][ai], 'json': {'phien_ban': 1, 'form': {'H': ten},
                                                                                         'trang_thai': 'Đã kiểm'}})
            for k, ai, ten in ((dau, 'nv', 'Người Một'), (sau, 'admin', 'Người Hai'))]
    ra = _cung_luc(may, f'SELECT id FROM ra_soat_dong WHERE id = {id_} FOR UPDATE', viec)
    assert sorted(r.status_code for r in ra) == [200, 409], [r.text[:300] for r in ra]
    thua = next(r for r in ra if r.status_code == 409).json()
    duoc = next(r for r in ra if r.status_code == 200).json()
    assert thua['ma'] == 'du_lieu_doi' and thua['hien_tai'] == duoc['dong'] and thua['hien_tai']['phien_ban'] == 2
    assert _dem(may, "SELECT count(*) FROM lich_su WHERE ma = 'HS1#1' AND viec = 'sua'") == 1
    assert _dem(may, f"SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'ra_soat_dong' AND doi_tuong_id = '{id_}'") == 1
    assert _dem(may, "SELECT count(*) FROM su_kien WHERE doi_tuong = 'ra_soat_dong'") == 1
    assert _dem(may, "SELECT count(*) FROM khoa_lap") == 0


@pytest.mark.parametrize('dau, sau', CAP)
def test_luu_va_xoa_cung_dong(may, dau, sau):
    """Một người lưu dòng tay, người kia xóa nó cùng lúc: lưu trước → xóa 409; xóa trước → lưu 404. Không 500, CSDL khớp trả lời."""
    c = _gieo_ra_soat(may)
    id_ = c['a_ra_soat_xlsx_hs1_tay1']
    viec = [(getattr(may, dau), 'PATCH', f'{RS}/{id_}', {'headers': c['h']['nv'], 'json': {'phien_ban': 1, 'form': {'H': 'X'},
                                                                                            'trang_thai': 'Chưa kiểm'}}),
            (getattr(may, sau), 'DELETE', f'{RS}/{id_}?phien_ban=1', {'headers': c['h']['admin']})]
    ra = _cung_luc(may, f'SELECT id FROM ra_soat_dong WHERE id = {id_} FOR UPDATE', viec)
    ma = tuple(r.status_code for r in ra)
    assert ma in ((200, 409), (404, 200)), [r.text[:300] for r in ra]
    con = _dem(may, f'SELECT count(*) FROM ra_soat_dong WHERE id = {id_}')
    assert con == (1 if ma[0] == 200 else 0)
    assert _dem(may, "SELECT count(*) FROM lich_su WHERE ma = 'HS1#tay1' AND nguon <> 'khac'") == 1      # khac: dòng gieo


@pytest.mark.parametrize('dau, sau', CAP)
def test_hai_nguoi_them_lai_cung_dong(may, dau, sau):
    """Hai lần thêm lại cùng một dòng đã xóa cùng lúc: một 201, một 409 da_co; bảng có đúng một dòng."""
    c = _gieo_ra_soat(may)
    h = c['h']['nv']
    assert may.py.delete(f'{RS}/{c["a_ra_soat_xlsx_hs1_tay1"]}?phien_ban=1', headers=h).status_code == 200
    ls = _dem(may, "SELECT max(id) FROM lich_su WHERE viec = 'xoa' AND ma = 'HS1#tay1'")
    viec = [(getattr(may, k), 'POST', f'{PO}/{c["po_a"]}/khoi-phuc-dong', {'headers': h, 'json': {'lich_su_id': ls}}) for k in (dau, sau)]
    ra = _cung_luc(may, 'SELECT pg_advisory_xact_lock(731420001)', viec)       # dong_bo.KHOA_SU_KIEN: người đầu chờ ở phat sau khi thêm
    assert sorted(r.status_code for r in ra) == [201, 409], [r.text[:300] for r in ra]
    assert _dem(may, "SELECT count(*) FROM ra_soat_dong WHERE ma_dong = 'HS1#tay1'") == 1
    assert _dem(may, "SELECT count(*) FROM lich_su WHERE ma = 'HS1#tay1' AND viec = 'them' AND nguon <> 'khac'") == 1


@pytest.mark.parametrize('dau, sau', CAP)
def test_chep_va_xoa_cung_ho_so(may, dau, sau):
    """Thêm chép HS1#1 và xóa HS1#2 cùng lúc (cùng hồ sơ, khóa cả hồ sơ): cả hai được, không trùng mã, không xóa dòng máy đọc cuối cùng."""
    c = _gieo_ra_soat(may)
    viec = [(getattr(may, dau), 'POST', f'{RS}/{c["a_ra_soat_xlsx_hs1_1"]}/chep', {'headers': c['h']['nv'], 'json': {
                'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}}),
            (getattr(may, sau), 'DELETE', f'{RS}/{c["a_ra_soat_xlsx_hs1_2"]}?phien_ban=1', {'headers': c['h']['admin']})]
    ra = _cung_luc(may, f'SELECT id FROM ra_soat_dong WHERE id = {c["a_ra_soat_xlsx_hs1_tay1"]} FOR UPDATE', viec)
    assert [r.status_code for r in ra] == [201, 200], [r.text[:300] for r in ra]
    assert ra[0].json()['dong_moi']['_id'] == 'HS1#tay2'
    assert _dem(may, "SELECT string_agg(ma_dong, ',' ORDER BY ma_dong) FROM ra_soat_dong WHERE ma_ho_so = 'HS1'") == 'HS1#1,HS1#tay1,HS1#tay2'


def test_dien_tich_30_chu_so(may):
    """Diện tích 30 chữ số: bản Python lưu số thực 1.1…e29 — JSONB trả lại thành số nguyên 30 chữ số, bản Rust không đọc được (nhường, kể cả
    sau khi đã UPDATE: bộ đếm lich_su nhảy một số). Qua cửa vẫn ra đúng trả lời và dữ liệu như Python, bảng đọc lại như nhau."""
    ra = []
    for kh in (may.py, may.rs):
        c = _gieo_ra_soat(may)
        ra.append(kh.patch(f'{RS}/{c["a_ra_soat_xlsx_hs1_2"]}', headers=c['h']['nv'], json={**P, 'form': {'AA': '1' * 30}}))
        ra.append(_dem(may, "SELECT gia_tri ->> 'AA' FROM ra_soat_dong WHERE ma_dong = 'HS1#2'"))
        ra.append(kh.get(f'{PO}/{c["po_a"]}/ra-soat', headers=c['h']['nv']))
    assert not _so_tra_loi(ra[0], ra[3], ()) and ra[1] == ra[4] and not _so_tra_loi(ra[2], ra[5], ())
