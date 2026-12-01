"""Tuyến xếp việc của trang máy thợ (routers/tho.py) qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/tho_xep.rs) đúng như bản Python: đẩy
dữ liệu từ máy quản trị (`POST /dia-ban/{id}/day-len`), Chỉ tạo lại bảng rà soát (`POST …/ocr/tao-lai`), đọc bản đồ DGN (`POST
…/ban-do/doc`), đọc mã / đổi tên theo mã GCN (`POST …/doi-ten/doc`, `…/doi`).

Mỗi ca gieo lại CSDL (test_cua_rust_ghi_nhap._gieo_nhap + máy thợ có thông tin, phiên OCR, cây tệp .dgn; trạng thái 'mo' thêm việc đang
mở cùng khóa trùng), gọi một lần thẳng Python rồi một lần qua cửa (`rust ghi *`), so mã, header, thân (từng byte khi bỏ giờ) và ảnh chụp
mọi bảng giữ id. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import hashlib
import re
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select

from trung_tam import mo_hinh as M

from .test_cua_rust import _phien
from .test_cua_rust_ghi import GIO, _anh, _so_tra_loi, _so_anh, sessionmaker_
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('POST', f'/api/v1/dia-ban/{{id}}/{d}') for d in ('day-len', 'ocr/tao-lai', 'ban-do/doc', 'doi-ten/doc', 'doi-ten/doi')}


def _gieo_xep(m, trang_thai):
    """_gieo_nhap + ba máy thợ (A của admin đang chạy, nhận day_len ở db0, khai thư mục đổi tên; B của admin2 đang chạy, tên máy MAY-B;
    C của admin quá 10 phút không hỏi việc, tên máy MAY-C), phiên OCR (ddk không manifest đơn vị, chưa có hồ sơ, thiếu manifest, manifest
    đơn vị là số, phiên có lô OCR đang mở), file .dgn của bộ 'nam'. trang_thai 'mo': thêm việc đẩy dữ liệu / đọc bản đồ / đổi tên đang mở."""
    c = _gieo_nhap(m)
    db0 = c['db0']
    with sessionmaker_(m) as p:
        a = p.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho', M.ThietBi.nguoi_dung_id == c['id_admin'])).scalar()
        a.thong_tin = {'loai': ['ocr', 'day_len'], 'dia_ban': ['bac_ninh/cam_ly'], 'ten_may': 'MAY-A',
                       'thu_muc_doi_ten': [{'goc': 'D:/Quet', 'so_pdf': 3, 'con': [{'ten': 'Thon A', 'so_pdf': 2}, {'ten': 5}]},
                                           {'goc': 7, 'con': []}]}
        b = M.ThietBi(nguoi_dung_id=c['id_admin2'], ten='Máy thợ MAY-B', loai='tho',
                      thong_tin={'loai': ['day_len'], 'dia_ban': ['bac_ninh/cam_ly', 'hue/d'], 'thu_muc_doi_ten': [{'goc': 'E:/X'}]})
        cc = M.ThietBi(nguoi_dung_id=c['id_admin'], ten='Máy thợ MAY-C', loai='tho', dung_cuoi_luc=func.now() - timedelta(hours=1),
                       thong_tin={'ten_may': 'MAY-C', 'loai': ['day_len'], 'dia_ban': ['hue/e']})
        p.add_all([b, cc])
        p.flush()
        c.update(tb_a=a.id, tb_b=b.id, tb_c=cc.id)
        for ma, mf, hs in (('ddk_Beta', {}, True), ('trong', {'don_vi': 'x'}, False), ('thieu_mf', None, True), ('mf_so', {'don_vi': 5}, True),
                           ('ocr_dang', {'don_vi': 'Alpha'}, True)):
            po = M.PhienOcr(dia_ban_id=db0, ma=ma, manifest=mf)
            p.add(po)
            p.flush()
            if hs:
                p.add(M.HoSo(phien_ocr_id=po.id, ma='H1', ket_qua={}))
        p.add(M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', khoa_trung='ocr:ocr_dang#2', tham_so={'lo': 2}))
        tep = p.execute(select(M.Tep.id)).scalars().first()
        p.add_all([M.TepDiaBan(dia_ban_id=db0, duong=d, tep_id=tep) for d in ('dau_vao/ban_do/nam/DC5.dgn', 'dau_vao/ban_do/nam/DC6.DGN',
                                                                             'dau_vao/ban_do/nam/ghi_chu.txt')])
        for ten, nd in (('dt', 'id_nv'), ('dt_admin', 'id_admin')):                         # phiên chỉ điện thoại (BM-5)
            dt = _phien(p, p.get(M.NguoiDung, c[nd]), 'android', chi_dien_thoai=True)
            c['h'][ten] = {'Authorization': f'Bearer {dt["chuoi"]}'}
        if trang_thai == 'la':                     # máy thợ thong_tin không phải dict (Python bỏ qua), 'loai' là chuỗi (so chuỗi con)
            p.add_all([M.ThietBi(nguoi_dung_id=c['id_admin'], ten='Máy thợ D', loai='tho', thong_tin=['day_len']),
                       M.ThietBi(nguoi_dung_id=c['id_admin2'], ten='Máy thợ E', loai='tho',
                                 thong_tin={'loai': 'ocr,day_len', 'dia_ban': {'bac_ninh/cam_ly': 1}})])
        if trang_thai == 'mo':
            p.add_all([M.Viec(dia_ban_id=db0, loai='day_len', trang_thai='cho', khoa_trung='day_len', tham_so={}),
                       M.Viec(dia_ban_id=db0, loai='doc_ban_do', trang_thai='cho', khoa_trung='ban_do:nam', tham_so={'bo': 'nam'}),
                       M.Viec(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='dang_lam', khoa_trung=f'doi_ten:{a.id}:D:/Quet/', tham_so={}),
                       M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='cho', khoa_trung='ocr:ocr_cu', tham_so={}),
                       M.Viec(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='cho', tham_so={},
                              khoa_trung=f'doi_ten:{a.id}:@{hashlib.sha256(r"D:\X\Y".casefold().encode()).hexdigest()[:24]}')])
        p.commit()
    return c


def _dien(x, c):
    if isinstance(x, str):
        return c[x[1:-1]] if re.fullmatch(r'\{\w+\}', x) else x.format(**c)
    if isinstance(x, list):
        return [_dien(v, c) for v in x]
    if isinstance(x, dict):
        return {k: _dien(v, c) for k, v in x.items()}
    return x


def _goi(m, kh, trang_thai, ai, duong, than):
    c = _gieo_xep(m, trang_thai)
    r = kh.post(duong.format(**c), headers=c['h'][ai], json=_dien(than, c))
    return r, _anh(m)


DL, TL, BD = '/api/v1/dia-ban/{db0}/day-len', '/api/v1/dia-ban/{db0}/ocr/tao-lai', '/api/v1/dia-ban/{db0}/ban-do/doc'
DT, DD = '/api/v1/dia-ban/{db0}/doi-ten/doc', '/api/v1/dia-ban/{db0}/doi-ten/doi'
A = {'may_tho': '{tb_a}', 'goc': 'D:/Quet'}

# (tên, trạng thái gieo, người gọi, đường dẫn, thân, mã mong, bên mong)
CA = [
    # --- đẩy dữ liệu
    ('dl_may_cua_minh', 'trong', 'admin', DL, {}, 201, 'rust'),
    ('dl_cung_ten_may', 'trong', 'admin', DL, {'ten_may': ' may-b '}, 201, 'rust'),
    ('dl_khong_may_nhan', 'trong', 'admin', '/api/v1/dia-ban/{db1}/day-len', {}, 409, 'rust'),
    ('dl_dang_mo', 'mo', 'admin', DL, {}, 409, 'rust'),
    ('dl_ten_may_sai_kieu', 'trong', 'admin', DL, {'ten_may': 5}, 422, 'rust'),
    ('dl_nhan_vien', 'trong', 'nv', DL, {}, 403, 'rust'),
    ('dl_chua_dang_nhap', 'trong', None, DL, {}, 401, 'rust'),
    ('dl_khoa_tho', 'trong', 'tho', DL, {}, 403, 'rust'),
    ('dl_dien_thoai_quan_tri', 'trong', 'dt_admin', DL, {}, 403, 'rust'),
    ('dl_may_thong_tin_la', 'la', 'admin', DL, {'ten_may': 'e'}, 201, 'rust'),
    ('dl_dia_ban_khong_co', 'trong', 'admin', '/api/v1/dia-ban/999999/day-len', {}, 404, 'rust'),
    # --- Chỉ tạo lại bảng rà soát
    ('tl_gcn', 'trong', 'nv', TL, {'phien': 'ocr_cu'}, 201, 'rust'),
    ('tl_bo_khoang_trang', 'trong', 'nv', TL, {'phien': '  ocr_cu '}, 201, 'rust'),
    ('tl_ddk_manifest_rong', 'trong', 'admin', TL, {'phien': 'ddk_Beta'}, 201, 'rust'),
    ('tl_chua_co_ho_so', 'trong', 'nv', TL, {'phien': 'trong'}, 422, 'rust'),
    ('tl_khong_co_phien', 'trong', 'nv', TL, {'phien': 'khong'}, 422, 'rust'),
    ('tl_thieu_manifest', 'trong', 'nv', TL, {'phien': 'thieu_mf'}, 422, 'rust'),
    ('tl_lo_dang_mo', 'trong', 'nv', TL, {'phien': 'ocr_dang'}, 409, 'rust'),
    ('tl_ca_phien_dang_mo', 'mo', 'nv', TL, {'phien': 'ocr_cu'}, 409, 'rust'),
    ('tl_than_sai', 'trong', 'nv', TL, {'phien': ''}, 422, 'rust'),
    ('tl_chi_xem', 'trong', 'xem', TL, {'phien': 'ocr_cu'}, 403, 'rust'),
    ('tl_phien_dien_thoai', 'trong', 'dt', TL, {'phien': 'ocr_cu'}, 403, 'rust'),
    ('tl_khoa_tho', 'trong', 'tho', TL, {'phien': 'ocr_cu'}, 403, 'rust'),
    ('tl_manifest_don_vi_so', 'trong', 'nv', TL, {'phien': 'mf_so'}, 201, 'python'),
    # --- đọc bản đồ
    ('bd_ca_bo', 'trong', 'admin', BD, {'bo': 'nam'}, 201, 'rust'),
    ('bd_chon_file', 'trong', 'admin', BD, {'bo': 'nam', 'dgn': ['dau_vao/ban_do/nam/DC6.DGN'], 'ghi_de': True}, 201, 'rust'),
    ('bd_file_khong_co', 'trong', 'admin', BD, {'bo': 'nam', 'dgn': ['a.dgn', 'dau_vao/ban_do/nam/ghi_chu.txt']}, 422, 'rust'),
    ('bd_bo_chua_co_file', 'trong', 'admin', BD, {'bo': 'web_sua'}, 422, 'rust'),
    ('bd_bo_da_bo', 'trong', 'admin', BD, {'bo': 'bo_cu'}, 422, 'rust'),
    ('bd_dang_mo', 'mo', 'admin', BD, {'bo': 'nam'}, 409, 'rust'),
    ('bd_than_sai', 'trong', 'admin', BD, {'bo': '', 'ghi_de': None}, 422, 'rust'),
    ('bd_dien_thoai_quan_tri', 'trong', 'dt_admin', BD, {'bo': 'nam'}, 403, 'rust'),
    ('bd_nhan_vien', 'trong', 'nv', BD, {'bo': 'nam'}, 403, 'rust'),
    ('bd_dgn_so', 'trong', 'admin', BD, {'bo': 'nam', 'dgn': [1]}, 422, 'python'),
    # --- đọc mã / đổi tên
    ('dt_doc', 'trong', 'nv', DT, A, 201, 'rust'),
    ('dt_doc_thu_muc_con', 'trong', 'nv', DT, {**A, 'thu_muc': ' /Thon A/ ', 'gcn': True, 'song_song': 4, 'doc_lai': True}, 201, 'rust'),
    ('dt_doc_dang_mo', 'mo', 'nv', DT, A, 409, 'rust'),
    ('dt_thu_muc_con_khong_co', 'trong', 'nv', DT, {**A, 'thu_muc': 'Khong'}, 422, 'rust'),
    ('dt_goc_khong_khai', 'trong', 'nv', DT, {**A, 'goc': 'X:/'}, 422, 'rust'),
    ('dt_may_tho_khong_co', 'trong', 'nv', DT, {'may_tho': 999999, 'goc': 'D:/Quet'}, 422, 'rust'),
    ('dt_chua_chon_thu_muc', 'trong', 'nv', DT, {}, 422, 'rust'),
    ('dt_llm_nhan_vien', 'trong', 'nv', DT, {**A, 'llm': True}, 403, 'rust'),
    ('dt_llm_may_nguoi_khac', 'trong', 'admin', DT, {'may_tho': '{tb_b}', 'goc': 'E:/X', 'llm': True}, 422, 'rust'),
    ('dt_llm_may_cua_minh', 'trong', 'admin', DT, {**A, 'llm': True}, 201, 'rust'),
    ('dt_duong_dan', 'trong', 'admin', DT, {'duong_dan': ' "D:\\Quét\\Thôn A" '}, 201, 'rust'),
    ('dt_duong_dan_may_cua_minh', 'trong', 'admin', DT, {'duong_dan': r'D:\x', 'may_tho': '{tb_a}'}, 201, 'rust'),
    ('dt_duong_dan_khac_hoa_thuong', 'mo', 'admin', DT, {'duong_dan': r'd:\x\y', 'may_tho': '{tb_a}'}, 409, 'rust'),
    ('dt_duong_dan_may_tat', 'trong', 'admin', DT, {'duong_dan': 'D:\\x', 'ten_may': 'MAY-C'}, 409, 'rust'),
    ('dt_duong_dan_tuong_doi', 'trong', 'admin', DT, {'duong_dan': 'Quet\\x'}, 422, 'rust'),
    ('dt_duong_dan_may_nguoi_khac', 'trong', 'admin', DT, {'duong_dan': 'D:\\x', 'may_tho': '{tb_b}'}, 422, 'rust'),
    ('dt_duong_dan_nhan_vien', 'trong', 'nv', DT, {'duong_dan': 'D:\\x'}, 403, 'rust'),
    ('dt_song_song_qua', 'trong', 'nv', DT, {**A, 'song_song': 9}, 422, 'rust'),
    ('dt_sua_khong_phai_dict', 'trong', 'nv', DT, {**A, 'sua': []}, 422, 'rust'),
    ('dt_chi_xem', 'trong', 'xem', DT, A, 403, 'rust'),
    ('dt_phien_dien_thoai', 'trong', 'dt', DT, A, 403, 'rust'),
    ('dt_mang_may_trong', 'trong', 'admin', DT, {'duong_dan': '\\\\may\\chia'}, 201, 'python'),
    ('doi_sua', 'trong', 'nv', DD, {**A, 'sua': {'a.pdf': {'ma': 'AB 123456', 'doi': True, 'khac': 1}, 'b.pdf': {}, '3': {'ma': None}}}, 201, 'rust'),
    ('doi_dang_mo', 'mo', 'nv', DD, {**A, 'sua': {}}, 409, 'rust'),
    ('doi_sua_null', 'trong', 'nv', DD, {**A, 'sua': None}, 422, 'rust'),
    ('doi_sua_qua_nhieu', 'trong', 'nv', DD, {**A, 'sua': {str(i): {} for i in range(20001)}}, 422, 'rust'),
    ('doi_sua_so_thuc', 'trong', 'nv', DD, {**A, 'sua': {'a.pdf': {'ma': 1.5}}}, 201, 'python'),
    ('doi_sua_gia_tri_la', 'trong', 'nv', DD, {**A, 'sua': {'a.pdf': 1}}, 422, 'python'),
]


@pytest.mark.parametrize('ten, trang_thai, ai, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, trang_thai, ai, duong, than, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, trang_thai, ai, duong, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:300], b.text[:300])     # từng byte, bỏ giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {('POST', re.sub(r'\{db\d\}', '{id}', d)) for _, _, _, d, _, ma, ben in CA if ben == 'rust' and ma < 300}
    assert TUYEN <= ca, TUYEN - ca


LAP = [('day-len', DL, 'admin', {}), ('tao-lai', TL, 'nv', {'phien': 'ocr_cu'}), ('ban-do-doc', BD, 'admin', {'bo': 'nam'}),
       ('doi-ten-doc', DT, 'nv', A), ('doi-ten-doi', DD, 'nv', {**A, 'sua': {'a.pdf': {'ma': 'AB 123456'}}})]


@pytest.mark.parametrize('ten, duong, ai, than', LAP, ids=[x[0] for x in LAP])
def test_gui_lai_cung_khoa_nhu_python(may_nhap, ten, duong, ai, than):  # noqa: F811
    """Idempotency-Key: gửi lại cùng khóa cùng thân → phản hồi lần đầu (idempotent-replayed), cùng khóa khác thân → 422 khoa_lap_khac;
    một việc, như bản Python (chuỗi chung của test_cua_rust_ghi.py để năm tuyến này cho file này)."""
    ra = []
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_xep(may_nhap, 'trong')
        h = {**c['h'][ai], 'Idempotency-Key': f'k-{ten}'}
        rs = [kh.post(duong.format(**c), headers=h, json=t) for t in (_dien(than, c), _dien(than, c), {**_dien(than, c), 'x': 1})]
        ra.append((rs, _anh(may_nhap)))
    (a, anh_a), (b, anh_b) = ra
    assert [r.status_code for r in b] == [201, 201, 422] and all(r.headers.get('x-banin-cua') == 'rust' for r in b), [r.text[:200] for r in b]
    assert b[1].headers.get('idempotent-replayed') == 'true' and b[2].json()['ma'] == 'khoa_lap_khac'
    for x, y in zip(a, b):
        assert not (kq := _so_tra_loi(x, y, ())), (kq, x.text[:300], y.text[:300])
        assert GIO.sub('GIỜ', x.text) == GIO.sub('GIỜ', y.text)
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
