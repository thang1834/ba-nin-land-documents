"""Tuyến ghi của trang Quản trị địa bàn và Quản trị → Bộ bản đồ qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/quan_tri_dia_ban.rs,
quan_tri_ban_do.rs) trả lời và ghi CSDL đúng như máy chủ Python: tỉnh, kiểm tên / tạo / đưa lại xã, hộp Sửa xã, bảng thôn, bảng tờ, bảng quy đổi
tờ, thêm / sửa / đặt chính / bỏ bộ, xếp việc đọc bản đồ, xóa tờ không rõ nguồn.

Cách so như test_cua_rust_ghi.py: chạy LẦN LƯỢT cùng chuỗi yêu cầu trên cùng CSDL thử (xóa bảng, bộ đếm về 1, gieo lại) — một lần thẳng
Python, một lần qua cửa — rồi so từng trả lời và ảnh chụp mọi bảng (nhật ký, sự kiện, việc, cây tệp). Thư mục cất `_cu_<giờ>` của Bỏ bộ
theo đồng hồ lúc chạy nên thay bằng dấu trước khi so. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import hashlib
import re
import time
from pathlib import Path

from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import GIO, B, _anh, _dien, _gieo, _so_anh, _so_tra_loi, may, sessionmaker_  # noqa: F401 — may: fixture

GOC = Path(__file__).resolve().parents[2]
# Tuyến ghi của bảng cửa mà test này phải phủ
MAU_TUYEN = re.compile(r'/quan-tri-ban-do/|/quan-tri-dia-ban/(?!cat$)')
CU = re.compile(r'_cu_\d{8}_\d{6}')


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _gieo_quan_tri(m):
    c = _gieo(m)
    with sessionmaker_(m) as p:
        def them(x):
            p.add(x)
            p.flush()
            return x
        db0, db1, db2 = c['db0'], c['db1'], c['db2']
        p.add_all([M.Province(ma='hue', ten='Thừa Thiên Huế', cap='Tỉnh'), M.Province(ma='quang_tri', ten='Quảng Trị', cap='')])
        x_a = p.get(M.Locality, db1)
        x_a.cau_hinh = {'dia_chi_2_cap': {'xa_moi': 'Xã A', 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['A1'], 'thon_doi': {'Cũ': ['Một', 'Hai']}},
                        'quy_doi_to': {'xa_cu': [{'ten': 'A1', 'to_tu': 1, 'to_den': 10, 'cong': 100}, {'ten': 'A2', 'to_tu': 1, 'to_den': 10, 'cong': 0}]},
                        'da_lam': {'file': 'x.xlsx'}, 'so_thuc': 1.5, 'so_lon': 12345678901234567890}
        p.add_all([M.Hamlet(dia_ban_id=db1, ten='Một', thu_tu=0, to_ban_do=['101', 'x']), M.Hamlet(dia_ban_id=db1, ten='Hai', thu_tu=1)])
        tep = {k: them(M.FileRecord(sha256=_sha(k), co=len(k) * 1000)) for k in ('a', 'b', 'c', 'd', 'e', 'sub', 'j3', 'j77', 'r77', 'h1', 'h2', 'h3')}
        for duong, k in (('dau_vao/ban_do/cam_ly/a.dgn', 'a'), ('dau_vao/ban_do/cam_ly/B.DGN', 'b'), ('dau_vao/ban_do/cam_ly/c.dgn', 'c'),
                         ('dau_vao/ban_do/cam_ly/d.dgn', 'd'), ('dau_vao/ban_do/cam_ly/e.dgn', 'e'), ('dau_vao/ban_do/cam_ly/sub/f.dgn', 'sub'),
                         ('dau_vao/ban_do/cam_ly/ghi_chu.txt', 'h3'), ('ban_do/cam_ly/3.json', 'j3'), ('ban_do/cam_ly/77.json', 'j77'),
                         ('ban_do/cam_ly/raw/77.raw.json', 'r77')):
            p.add(M.LocalityFile(dia_ban_id=db0, duong=duong, tep_id=tep[k].id))
        for dv, duong, loai in (('Alpha', 'HS1/a.pdf', 'gcn'), ('Alpha', 'HS1/b.pdf', 'gcn'), ('Alpha', 'HS2/a.pdf', 'gcn'), ('Beta', 'B1/x.pdf', 'gcn'),
                                ('Gamma', 'G1/x.pdf', 'gcn'), ('Cẩm Lý', 'C1/x.pdf', 'gcn'), ('Delta', 'D1/x.pdf', 'ddk'), ('Epsilon', 'le.pdf', 'gcn'),
                                ('_tam', 'T1/x.pdf', 'gcn')):
            p.add(M.ScannedDossier(dia_ban_id=db0, loai=loai, don_vi=dv, duong=duong, tep_id=tep['h1'].id))
        bo = {ma: them(M.MapSet(dia_ban_id=d, ma=ma, ten=ten, mau='#e53935', thu_tu=i, chinh=ch)) for d, ma, ten, i, ch in (
            (db0, 'cam_ly', 'Cẩm Lý', 0, True), (db0, 'vu_xa', 'Vũ Xá', 1, False), (db1, 'x_a', 'Xã A', 0, True), (db2, 'hue_d', 'D', 0, True))}
        for so_to, goc, so_thua in (
                ('3', {'nguon': 'a.dgn', 'xuat_luc': '2026-11-19T09:00:00', 'sha_nguon': _sha('a').upper()}, 4),
                ('12', {'nguon': 'a.dgn', 'xuat_luc': '2026-11-19T10:00:00', 'sha_nguon': _sha('a')}, 5),
                ('40', {'nguon': 'B.DGN', 'xuat_luc': '2026-11-19T09:00:00', 'loi': 'hỏng'}, 0),
                ('50', {'nguon': 'd.dgn', 'xuat_luc': '2026-01-01T00:00:00'}, 2), ('60', {'nguon': 'e.dgn', 'sha_nguon': 'ff'}, 1),
                ('77', {'nguon': 'mat.dgn', 'xuat_luc': '2026-01-01'}, 1), ('78', None, 1)):
            p.add(M.MapSheet(bo_id=bo['cam_ly'].id, so_to=so_to, sha256=_sha(so_to), noi_dung=b'{}', so_thua=so_thua, goc=goc))
        p.add(M.MapSheet(bo_id=bo['vu_xa'].id, so_to='130', sha256=_sha('130'), noi_dung=b'{}'))
        them(M.Job(dia_ban_id=db2, loai='doc_ban_do', trang_thai='cho', tham_so={'bo': 'hue_d'}))
        p.commit()
    return c


QD, QB, QB2 = '/api/v1/quan-tri-dia-ban', '/api/v1/dia-ban/{db0}/quan-tri-ban-do', '/api/v1/dia-ban/{db2}/quan-tri-ban-do'
DONG_DOC = "UPDATE viec SET trang_thai = 'xong' WHERE loai = 'doc_ban_do' AND dia_ban_id = {db0}"


def SQL(ten, cau):
    """Bước chạy một câu SQL giữa chuỗi (đóng việc đọc vừa xếp để lệnh sau không bị 423); không gửi yêu cầu nào."""
    return {'ten': ten, 'sql': cau}


BUOC = [
    # --- tỉnh / thành phố
    B('tinh_them', 'admin', 'POST', QD + '/tinh', json={'ten': '  Quảng   Ninh ', 'cap': 'Tỉnh'}),
    B('tinh_them_lai', 'admin', 'POST', QD + '/tinh', json={'ten': 'Quảng Ninh', 'cap': 'Tỉnh'}),
    B('tinh_them_tinh_cua_xa', 'admin', 'POST', QD + '/tinh', json={'ten': 'Hue', 'cap': 'Tỉnh'}),
    B('tinh_them_cap_sai', 'admin', 'POST', QD + '/tinh', json={'ten': 'Lào Cai', 'cap': 'Huyện'}),
    B('tinh_them_ten_sai', 'admin', 'POST', QD + '/tinh', json={'ten': 'A/B', 'cap': 'Tỉnh'}),
    B('tinh_them_rong', 'admin', 'POST', QD + '/tinh', json={'cap': 'Tỉnh'}),
    B('tinh_them_he_thong', 'admin', 'POST', QD + '/tinh', json={'ten': 'Chuẩn', 'cap': 'Tỉnh'}),
    B('tinh_them_windows', 'admin', 'POST', QD + '/tinh', json={'ten': 'Com1', 'cap': 'Thành phố'}),
    B('tinh_them_khong_chu', 'admin', 'POST', QD + '/tinh', json={'ten': '(.)', 'cap': 'Tỉnh'}),
    B('tinh_them_kieu_sai', 'admin', 'POST', QD + '/tinh', json={'ten': 5, 'cap': None}),
    B('tinh_them_nv', 'nv', 'POST', QD + '/tinh', json={'ten': 'X', 'cap': 'Tỉnh'}),
    B('tinh_sua', 'admin', 'PUT', QD + '/tinh', json={'tinh': ' bac_ninh ', 'ten': 'Bắc  Ninh Mới', 'cap': 'Tỉnh'}),
    B('tinh_sua_giu', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'bac_ninh', 'ten': 'Bắc Ninh Mới', 'cap': 'Tỉnh'}),
    B('tinh_sua_doi_ten', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'bac_ninh', 'ten': 'Bắc Ninh', 'cap': ''}),
    B('tinh_sua_khong_co', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'zz', 'ten': 'Z', 'cap': 'Tỉnh'}),
    B('tinh_sua_ten_sai', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'hue', 'ten': 'Huế!', 'cap': 'Tỉnh'}),
    B('tinh_sua_ten_rong', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'hue', 'ten': '  ', 'cap': 'Tỉnh'}),
    B('tinh_sua_cap_sai', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'hue', 'ten': 'Huế', 'cap': 'Bang'}),
    B('tinh_sua_cap_rong', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'hue', 'ten': 'Huế', 'cap': ''}),
    B('tinh_sua_chi_ban_ghi', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'quang_tri', 'ten': 'Quảng Trị', 'cap': 'Tỉnh'}),
    B('tinh_sua_cat', 'admin', 'PUT', QD + '/tinh', json={'tinh': 'ha_noi', 'ten': 'Hà Nội', 'cap': ''}),
    # --- kiểm tên / tạo xã
    B('kiem_moi', 'admin', 'POST', QD + '/kiem-ten', json={'tinh_ma': 'hue', 'phuong': ' Phú  Hội ', 'ma_xa': ''}),
    B('kiem_da_co', 'admin', 'POST', QD + '/kiem-ten', json={'tinh_ma': 'bac_ninh', 'phuong': 'Cẩm Lý'}),
    B('kiem_da_cat', 'admin', 'POST', QD + '/kiem-ten', json={'tinh_ma': 'ha_noi', 'phuong': 'C'}),
    B('kiem_tinh_la', 'admin', 'POST', QD + '/kiem-ten', json={'tinh_ma': 'xyz', 'phuong': 'A'}),
    B('kiem_loi', 'admin', 'POST', QD + '/kiem-ten', json={'tinh_ma': 'hue', 'phuong': 'Con!', 'ma_xa': '12'}),
    B('kiem_windows', 'admin', 'POST', QD + '/kiem-ten', json={'tinh_ma': 'hue', 'phuong': 'Lpt3'}),
    B('kiem_rong', 'admin', 'POST', QD + '/kiem-ten', json={}),
    B('kiem_tinh_rieng', 'admin', 'POST', QD + '/kiem-ten', json={'tinh_ma': 'quang_tri', 'phuong': 'Đông Hà', 'ma_xa': '01234'}),
    B('kiem_nv', 'nv', 'POST', QD + '/kiem-ten', json={}),
    B('tao', 'admin', 'POST', QD + '/tao', json={'tinh_ma': 'hue', 'phuong': 'Phú Hội', 'ma_xa': '01234'}),
    B('tao_khong_ma_xa', 'admin', 'POST', QD + '/tao', json={'tinh_ma': 'quang_ninh', 'phuong': 'Hạ Long'}),
    B('tao_da_co', 'admin', 'POST', QD + '/tao', json={'tinh_ma': 'bac_ninh', 'phuong': 'Cẩm  Lý'}),
    B('tao_dua_lai', 'admin', 'POST', QD + '/tao', json={'tinh_ma': 'ha_noi', 'phuong': 'C'}),
    B('tao_loi', 'admin', 'POST', QD + '/tao', json={'tinh_ma': 'xyz', 'phuong': 'A'}),
    B('tao_rong', 'admin', 'POST', QD + '/tao', json={'tinh_ma': 'hue'}),
    # --- hộp Sửa xã
    B('xa_sua', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'bac_ninh/x_a', 'ten': 'Xã A  Mới', 'ma_xa': '01111', 'cap_xa': 'Phường',
                                                   'xa_cu': ['B1', ' b1 ', 'B2']}),
    B('xa_sua_ten_kem_cap', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'bac_ninh/x_a', 'ten': 'Phường X', 'cap_xa': ''}),
    B('xa_sua_chua_khai', 'admin', 'PUT', QD + '/xa', json={'dia_ban': ' hue/d ', 'ten': 'Đ', 'cap_xa': 'Xã'}),
    B('xa_sua_khong_cap', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'hue/e', 'ten': 'E Mới', 'ma_xa': ''}),
    B('xa_sua_cam_ly', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'bac_ninh/cam_ly', 'ten': 'Cẩm Lý', 'cap_xa': '', 'xa_cu': None}),
    B('xa_cu_khong_cap', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'hue/e', 'ten': 'E', 'xa_cu': ['X']}),
    B('xa_cap_sai', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'hue/e', 'ten': 'E', 'cap_xa': 'Huyện'}),
    B('xa_ten_rong', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'hue/e', 'ten': ' '}),
    B('xa_ten_sai', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'hue/e', 'ten': 'A/B'}),
    B('xa_ma_xa_sai', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'hue/e', 'ten': 'E', 'ma_xa': '123'}),
    B('xa_khong_co', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'a/b', 'ten': 'E'}),
    B('xa_cap_tinh_thieu', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'ha_noi/c', 'ten': 'C', 'cap_xa': 'Phường'}),
    B('xa_kieu_sai', 'admin', 'PUT', QD + '/xa', json={'dia_ban': 'hue/e', 'xa_cu': 'X'}),
    B('xa_cu_long_sai', 'admin', 'PUT', QD + '/xa', 'python', json={'dia_ban': 'hue/e', 'xa_cu': [1]}),
    # --- bảng thôn
    B('thon_kiem', 'admin', 'POST', QD + '/thon/kiem', json={
        'dia_ban': 'bac_ninh/cam_ly', 'them': ['Gamma'],
        'dong': [{'ten': 'Alpha', 'to_ban_do': ['3', '4-5', '78', '12']}, {'ten': ' alpha '}, {'ten': 'Mới', 'to_ban_do': ['#1']},
                 {'ten': ' ', 'to_ban_do': ['9']}, {'ten': 'Cũ', 'thon_cu': [{'ten': '', 'to': ['1']}, {'ten': 'Z', 'to': ['9-1']}]}]}),
    B('thon_kiem_them_la', 'admin', 'POST', QD + '/thon/kiem', json={'dia_ban': 'bac_ninh/cam_ly', 'them': ['Khác']}),
    B('thon_kiem_khong_co', 'admin', 'POST', QD + '/thon/kiem', json={'dia_ban': 'zz/zz'}),
    B('thon_luu', 'admin', 'PUT', QD + '/thon', json={
        'dia_ban': 'bac_ninh/cam_ly', 'them': ['Gamma'],
        'dong': [{'ten': 'Alpha', 'to_ban_do': ['3', '12'], 'thon_cu': [{'ten': 'Zulu', 'to': ['9']}, {'ten': 'A', 'to': ['01']}]},
                 {'ten': 'Beta Mới', 'to_ban_do': ['12', '13-14'], 'ten_cu': ['Triệu', ' ']}]}),
    B('thon_luu_giu', 'admin', 'PUT', QD + '/thon', json={
        'dia_ban': 'bac_ninh/cam_ly',
        'dong': [{'ten': 'Alpha', 'to_ban_do': ['3', '12'], 'thon_cu': [{'ten': 'Zulu', 'to': ['9']}, {'ten': 'A', 'to': ['1']}]},
                 {'ten': 'Beta Mới', 'to_ban_do': ['12', '13', '14']}, {'ten': 'Gamma'}]}),
    B('thon_luu_doi_thu_tu_cu', 'admin', 'PUT', QD + '/thon', json={
        'dia_ban': 'bac_ninh/cam_ly', 'dong': [{'ten': 'Alpha', 'to_ban_do': ['3'], 'thon_cu': [{'ten': 'A', 'to': ['1']}, {'ten': 'Zulu', 'to': ['9']}]},
                                               {'ten': 'Gamma'}, {'ten': 'Beta Mới', 'to_ban_do': ['12']}]}),
    B('thon_luu_loi', 'admin', 'PUT', QD + '/thon', json={'dia_ban': 'bac_ninh/cam_ly', 'dong': [{'ten': 'Alpha', 'to_ban_do': ['x-y']}]}),
    B('thon_luu_ten_cu_chua_dc', 'admin', 'PUT', QD + '/thon', json={'dia_ban': 'hue/e', 'dong': [{'ten': 'Một', 'ten_cu': ['Cũ']}]}),
    B('thon_luu_xa_a', 'admin', 'PUT', QD + '/thon', json={'dia_ban': 'bac_ninh/x_a', 'dong': [{'ten': 'Một', 'ten_cu': ['Cũ']}, {'ten': 'Ba'}]}),
    B('thon_luu_khong_co', 'admin', 'PUT', QD + '/thon', json={'dia_ban': 'zz/zz', 'dong': []}),
    B('thon_luu_dong_sai', 'admin', 'PUT', QD + '/thon', json={'dia_ban': 'hue/e', 'dong': 'x', 'them': 'y'}),
    B('thon_luu_dong_long_sai', 'admin', 'PUT', QD + '/thon', 'python', json={'dia_ban': 'hue/e', 'dong': [1]}),
    B('thon_luu_nv', 'nv', 'PUT', QD + '/thon', json={'dia_ban': 'bac_ninh/cam_ly'}),
    # --- bảng tờ
    B('to_luu', 'admin', 'PUT', QD + '/to?dia_ban=bac_ninh/cam_ly', json={'dong': [
        {'to': '3', 'thon': ['alpha']}, {'to': '10-11', 'thon': ['Gamma', 'Alpha']}, {'to': ' ', 'thon': ['Không']}, {'to': '3', 'thon': ['Gamma']},
        {'to': '140', 'thon': []}]}),
    B('to_luu_loi', 'admin', 'PUT', QD + '/to?dia_ban=bac_ninh/cam_ly', json={'dong': [{'to': '5-1', 'thon': ['Alpha']}, {'to': '3', 'thon': ['Zz']}]}),
    B('to_luu_khong_thon', 'admin', 'PUT', QD + '/to?dia_ban=hue/e', json={'dong': []}),
    B('to_luu_khong_co', 'admin', 'PUT', QD + '/to?dia_ban=zz/zz', json={}),
    B('to_luu_dong_sai', 'admin', 'PUT', QD + '/to?dia_ban=hue/e', json={'dong': {}}),
    # --- bảng quy đổi tờ
    B('qd_luu', 'admin', 'PUT', QD + '/quy-doi-to?dia_ban=bac_ninh/x_a', json={'bang': {
        'xa_moi': 'Xã A', 'thon_xa_cu': {'Một': 'a1', '': 'A2'},
        'xa_cu': [{'ten': 'A1', 'to_tu': '1', 'to_den': 10, 'cong': 100, 'to_doi_thua': '3, 5-6'}, {'ten': 'A2', 'to_tu': 1, 'to_den': 5}]}}),
    B('qd_luu_sai', 'admin', 'PUT', QD + '/quy-doi-to?dia_ban=bac_ninh/x_a', json={'bang': {'mac_dinh': [{'to_tu': 5, 'to_den': 1}]}}),
    B('qd_luu_kieu_sai', 'admin', 'PUT', QD + '/quy-doi-to?dia_ban=bac_ninh/x_a', json={'bang': [1]}),
    B('qd_thu', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=bac_ninh/x_a', json={'to': ' 5 ', 'xa_cu': 'A1'}),
    B('qd_thu_khong_ro', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=bac_ninh/x_a', json={'to': '5'}),
    B('qd_thu_bang', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=bac_ninh/x_a',
      json={'bang': {'mac_dinh': [{'to_tu': 1, 'to_den': 54, 'cong': 100}]}, 'to': '7'}),
    B('qd_thu_bang_rong', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=bac_ninh/x_a', json={'bang': {}, 'to': '7'}),
    B('qd_thu_to_sai', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=bac_ninh/x_a', json={'to': 'a'}),
    B('qd_thu_bang_sai', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=bac_ninh/x_a', json={'bang': {'xa_cu': 'x'}, 'to': '1'}),
    B('qd_thu_cam_ly', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=bac_ninh/cam_ly', json={'to': '3', 'xa_cu': 'Vũ Xá'}),
    B('qd_thu_khong_bang', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=hue/d', json={'to': '3'}),
    B('qd_thu_khong_co', 'admin', 'POST', QD + '/quy-doi-to/thu?dia_ban=zz', json={'to': '3'}),
    B('qd_luu_null', 'admin', 'PUT', QD + '/quy-doi-to?dia_ban=bac_ninh/x_a', json={'bang': None}),
    B('qd_luu_nv', 'nv', 'PUT', QD + '/quy-doi-to?dia_ban=bac_ninh/x_a', json={}),
    # --- bộ bản đồ: thêm / sửa / đặt chính
    B('bo_them', 'admin', 'POST', QB + '/bo', json={'ten': '  Bộ   Mới ', 'mau': ''}),
    B('bo_them_trung', 'admin', 'POST', QB + '/bo', json={'ten': 'bộ mới'}),
    B('bo_them_khong_chu', 'admin', 'POST', QB + '/bo', json={'ten': '---'}),
    B('bo_them_mau_sai', 'admin', 'POST', QB + '/bo', json={'ten': 'X', 'mau': 'red'}),
    B('bo_them_mau_css', 'admin', 'POST', QB + '/bo', json={'ten': 'X', 'mau': 'red;position:fixed'}),  # #1032
    B('bo_them_mau_xuong_dong', 'admin', 'POST', QB + '/bo', json={'ten': 'Có Màu', 'mau': '#AABBCC\n'}),
    B('bo_them_he_thong', 'admin', 'POST', QB + '/bo', json={'ten': 'Raw'}),
    B('bo_them_thieu', 'admin', 'POST', QB + '/bo', json={}),
    B('bo_them_dai', 'admin', 'POST', QB + '/bo', json={'ten': 'x' * 201, 'mau': '#' * 21}),
    B('bo_them_nv', 'nv', 'POST', QB + '/bo', json={'ten': 'X'}),
    B('bo_them_khong_dia_ban', 'admin', 'POST', '/api/v1/dia-ban/999999/quan-tri-ban-do/bo', json={'ten': 'X'}),
    B('bo_them_dang_doc', 'admin', 'POST', QB2 + '/bo', json={'ten': 'Y'}),
    B('bo_sua', 'admin', 'PUT', QB + '/bo', json={'ma': ' vu_xa ', 'ten': 'Vũ Xá  Cũ', 'mau': '#123456', 'xa_cu': ' Vũ Xá '}),
    B('bo_sua_giu', 'admin', 'PUT', QB + '/bo', json={'ma': 'vu_xa', 'ten': 'Vũ Xá Cũ', 'mau': '', 'xa_cu': 'Vũ Xá'}),
    B('bo_sua_null', 'admin', 'PUT', QB + '/bo', json={'ma': 'vu_xa', 'ten': None, 'mau': None, 'xa_cu': None}),
    B('bo_sua_xa_cu_sai', 'admin', 'PUT', QB + '/bo', json={'ma': 'vu_xa', 'xa_cu': 'Không'}),
    B('bo_sua_xa_cu_rong', 'admin', 'PUT', QB + '/bo', json={'ma': 'vu_xa', 'xa_cu': ''}),
    B('bo_sua_khong_co', 'admin', 'PUT', QB + '/bo', json={'ma': 'zz'}),
    B('bo_sua_ten_trung', 'admin', 'PUT', QB + '/bo', json={'ma': 'vu_xa', 'ten': 'cẩm lý'}),
    B('bo_sua_mau_sai', 'admin', 'PUT', QB + '/bo', json={'ma': 'vu_xa', 'mau': '#12345g'}),
    B('bo_sua_mau_css', 'admin', 'PUT', QB + '/bo', json={'ma': 'vu_xa', 'mau': '#fff;position:fixed'}),  # #1032
    B('bo_sua_xa_a', 'admin', 'PUT', '/api/v1/dia-ban/{db1}/quan-tri-ban-do/bo', json={'ma': 'x_a', 'xa_cu': 'A1'}),
    B('bo_sua_thieu', 'admin', 'PUT', QB + '/bo', json={'ten': 'X'}),
    B('bo_chinh', 'admin', 'PUT', QB + '/bo-chinh', json={'ma': 'vu_xa'}),
    B('bo_chinh_lai', 'admin', 'PUT', QB + '/bo-chinh', json={'ma': 'vu_xa'}),
    B('bo_chinh_khong_co', 'admin', 'PUT', QB + '/bo-chinh', json={'ma': 'zz'}),
    B('bo_chinh_ve', 'admin', 'PUT', QB + '/bo-chinh', json={'ma': 'cam_ly'}),
    # --- đọc bản đồ (việc ở máy thợ)
    B('doc_can_doc', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'can_doc', 'so_to': '5'}),
    B('doc_dang_doc', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'tat_ca'}),
    SQL('dong_1', DONG_DOC),
    B('doc_chon_mot', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'chon', 'ten': ['c.dgn'], 'so_to': ' 85 '}),
    SQL('dong_2', DONG_DOC),
    B('doc_chon_nhieu_to', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'chon', 'ten': [' a.dgn ', 'a.dgn'], 'so_to': '7'}),
    SQL('dong_3', DONG_DOC),
    B('doc_chon_hai', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'chon', 'ten': ['c.dgn', 'd.dgn'], 'so_to': '7'}),
    SQL('dong_4', DONG_DOC),
    B('doc_tat_ca', 'admin', 'POST', QB + '/doc', json={'ma': ' cam_ly', 'kieu': 'tat_ca', 'so_to': '9'}),
    SQL('dong_5', DONG_DOC),
    B('doc_chon_khong_co', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'chon', 'ten': ['c.dgn', 'zz.dgn']}),
    B('doc_chon_rong', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'chon'}),
    B('doc_chon_thu_muc_con', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'chon', 'ten': ['sub/f.dgn']}),
    B('doc_tat_ca_khong_file', 'admin', 'POST', QB + '/doc', json={'ma': 'vu_xa', 'kieu': 'tat_ca'}),
    B('doc_can_doc_khong_file', 'admin', 'POST', QB + '/doc', json={'ma': 'vu_xa', 'kieu': 'can_doc'}),
    B('doc_kieu_sai', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'abc'}),
    B('doc_so_to_sai', 'admin', 'POST', QB + '/doc', json={'ma': 'cam_ly', 'kieu': 'tat_ca', 'so_to': '0'}),
    B('doc_thieu', 'admin', 'POST', QB + '/doc', json={'ten': ['x'] * 501, 'so_to': '12345678901'}),
    B('doc_khong_bo', 'admin', 'POST', QB + '/doc', json={'ma': 'zz', 'kieu': 'tat_ca'}),
    B('doc_dang_doc_noi_khac', 'admin', 'POST', QB2 + '/doc', json={'ma': 'hue_d', 'kieu': 'tat_ca'}),
    # --- tờ không rõ nguồn
    B('xoa_lech', 'admin', 'DELETE', QB + '/to-khong-ro-nguon?ma=cam_ly&da_thay=5'),
    B('xoa', 'admin', 'DELETE', QB + '/to-khong-ro-nguon?ma=x&ma=cam_ly&da_thay=1'),
    B('xoa_lai', 'admin', 'DELETE', QB + '/to-khong-ro-nguon?ma=cam_ly&da_thay=0'),
    B('xoa_thieu', 'admin', 'DELETE', QB + '/to-khong-ro-nguon?ma='),
    B('xoa_am', 'admin', 'DELETE', QB + '/to-khong-ro-nguon?ma=cam_ly&da_thay=-1', 'python'),
    B('xoa_dang_doc', 'admin', 'DELETE', QB2 + '/to-khong-ro-nguon?ma=hue_d&da_thay=0'),
    # --- bỏ bộ
    B('bo_bo_chinh', 'admin', 'DELETE', QB + '/bo?ma=cam_ly'),
    B('bo_bo', 'admin', 'DELETE', QB + '/bo?ma=%20vu_xa'),
    B('bo_bo_lai', 'admin', 'DELETE', QB + '/bo?ma=vu_xa'),
    B('bo_bo_thieu', 'admin', 'DELETE', QB + '/bo'),
    B('bo_bo_dai', 'admin', 'DELETE', QB + '/bo?ma=' + 'x' * 61),
    B('bo_bo_mot_bo_chinh', 'admin', 'DELETE', '/api/v1/dia-ban/{db1}/quan-tri-ban-do/bo?ma=x_a'),
    B('bo_bo_nv', 'nv', 'DELETE', QB + '/bo?ma=cam_ly'),
    B('bo_them_sau_bo', 'admin', 'POST', QB + '/bo', json={'ten': 'Vũ Xá'}),
    B('qd_luu_cam_ly', 'admin', 'PUT', QD + '/quy-doi-to?dia_ban=bac_ninh/cam_ly&dia_ban=bac_ninh/cam_ly',
      json={'bang': {'mac_dinh': [{'to_tu': 1, 'to_den': 5, 'cong': 0}, {'to_tu': 6, 'to_den': 9, 'cong': -5}]}}),
    # --- cấu hình VBDLIS (GĐ C, PR #1001)
    B('vbdlis_luu', 'admin', 'PUT', QD + '/vbdlis/cau-hinh',
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {'ma_dvhc': '07519', 'ten': 'Xã Cẩm Lý'}}),
    B('vbdlis_luu_sai', 'admin', 'PUT', QD + '/vbdlis/cau-hinh',
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {'ma_dvhc': '123'}}),
    B('vbdlis_luu_nv', 'nv', 'PUT', QD + '/vbdlis/cau-hinh',
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {'ma_dvhc': '07519', 'ten': 'Xã Cẩm Lý'}}),
    B('vbdlis_luu_khong_co', 'admin', 'PUT', QD + '/vbdlis/cau-hinh',
      json={'dia_ban': 'zz/zz', 'cau_hinh': {}}),
]


def _che_cu(x):
    """Thư mục cất _cu_<giờ> (đồng hồ lúc chạy) → dấu."""
    if isinstance(x, str):
        return CU.sub('_cu_GIO', x)
    if isinstance(x, dict):
        return {k: _che_cu(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_che_cu(v) for v in x]
    return x


def _chay(m, kh):
    c = _gieo_quan_tri(m)
    ra = []
    for b in BUOC:
        if 'sql' in b:
            with m.engine.begin() as kn:
                kn.execute(text(_dien(b['sql'], c)))
            ra.append(None)
            continue
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _che_cu(_anh(m))


def test_quan_tri_ghi_trung_ban_python(may):
    t0 = time.perf_counter()
    ra_py, anh_py = _chay(may, may.py)
    t1 = time.perf_counter()
    ra_rs, anh_rs = _chay(may, may.rs)
    t2 = time.perf_counter()
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if 'sql' in b:
            continue
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        elif GIO.sub('GIỜ', a.content.decode()) != GIO.sub('GIỜ', r.content.decode()):      # JSON viết gọn như JSONResponse
            lech.append(f'{b["ten"]}: thân khác từng byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    ma = {r.status_code for r in ra_rs if r is not None}
    assert {200, 201, 403, 404, 409, 422, 423} <= ma, ma
    # chuỗi đi qua đủ các nhánh đã định
    theo = {b['ten']: r for b, r in zip(BUOC, ra_rs) if r is not None}
    assert theo['doc_chon_mot'].json()['dung_so_to'] is True and theo['doc_chon_nhieu_to'].json()['dung_so_to'] is False
    assert theo['xoa'].json() == {'da_xoa': ['77']} and theo['xoa_lech'].json()['so_moi'] == 1
    assert theo['tinh_sua'].json() == {'ok': True, 'doi_ten': ['bac_ninh/cam_ly', 'bac_ninh/x_a'], 'doi_cap': ['bac_ninh/cam_ly', 'bac_ninh/x_a']}
    assert theo['thon_luu_loi'].json()['loi_dong'] and theo['tao_dua_lai'].status_code == 200
    with may.engine.connect() as kn:
        tt = dict(kn.execute(text("SELECT duong, phien_ban FROM tep_dia_ban WHERE duong LIKE 'dau_vao/ban_do/_cu_%'")).all())
        assert len(tt) == 0      # vu_xa không có .dgn: không dời file nào
        assert kn.execute(text("SELECT count(*) FROM thon WHERE ten = 'Beta'")).scalar() == 0
    print(f'\n{len(ra_rs)} bước: Python {(t1 - t0) * 1000:.0f} ms, qua cửa {(t2 - t1) * 1000:.0f} ms (kể cả gieo)')


def test_moi_tuyen_quan_tri_cua_bang_deu_duoc_lam():
    """Mọi tuyến ghi Quản trị địa bàn / Bộ bản đồ trong bảng của cửa đều có bước ở test này mà bản Rust làm."""
    tep = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')
    bang = {(pt, d) for pt, d in re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', tep) if MAU_TUYEN.search(d)}
    co = {(b['pt'], re.sub(r'\{\w+\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0])) for b in BUOC if b.get('mong') == 'rust'}
    assert bang and bang <= co, bang - co


def test_hang_so_chep_tay_khop_python():
    """config.MAP_SET_COLORS / _NON_LOCALITY_NAMES / _WINDOWS_FORBIDDEN_NAMES chép tay trong quan_tri_dia_ban.rs, quan_tri_ban_do.rs (ADDRESS_2_LEVEL,
    SHEET_CONVERSION lấy ở bang_py.rs — test_cua_rust.test_bang_hang_khop_ban_python giữ khớp)."""
    from trung_tam import ban_do as BDT
    _, config, _ = BDT.error()
    rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/quan_tri_dia_ban.rs').read_text('utf-8')
    bd = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/quan_tri_ban_do.rs').read_text('utf-8')
    assert 'const DIA_CHI_2_CAP' not in rs and 'bang_py::{ADDRESS_2_LEVEL' in rs      # không còn bản chép tay
    assert re.findall(r'"(#[0-9a-f]{6})"', bd) == config.MAP_SET_COLORS
    assert set(re.search(r'TEN_KHONG_DIA_BAN: \[&str; \d\] = \[(.*?)\]', rs)[1].replace('"', '').split(', ')) == config._NON_LOCALITY_NAMES
    assert config._WINDOWS_FORBIDDEN_NAMES == {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
