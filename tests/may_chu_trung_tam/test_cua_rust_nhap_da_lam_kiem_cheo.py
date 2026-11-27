"""Kiểm chéo #751: PUT /api/v1/nhap/dia-ban/{id}/da-lam qua cửa Rust (tuyen_ghi/nhap_da_lam.rs) đúng như routers/nhap.da_lam.

Mỗi ca gieo lại CSDL (test_cua_rust_ghi._gieo) + danh sách đã làm của db0 ở một trạng thái (chưa có, bản một người lưu trên máy chủ, bản
máy quản trị đẩy, người lưu rồi máy đẩy sau, người lưu mà mất nguồn), gọi một lần thẳng Python rồi một lần qua cửa, so mã, header, thân
và ảnh chụp mọi bảng (da_lam_*, nhat_ky, su_kien…). Ca bản Python lỗi 500 (mã lỗi ngẫu nhiên) chỉ so mã + bên trả lời.
Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import pytest

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import JSON, _anh, _gieo, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

DONG_CU = [{'dong': 2, 'ma': 'AA 1', 'to_thua': '1_1', 'chu': 'Một'}, {'dong': 3, 'ma': '', 'to_thua': '1_2', 'dia_chi': 'Xóm'}]


def _gieo_dl(m, trang_thai):
    c = _gieo(m)
    db = c['db0']
    with sessionmaker_(m) as p:
        if trang_thai in ('nguoi', 'may', 'nguoi_roi_may', 'nguoi_ten_gach'):
            p.add(M.DaLamNguon(dia_ban_id=db, ten='thu/web.xlsx' if trang_thai == 'nguoi_ten_gach' else 'web.xlsx', sheet='S1', so_dong=2))
            p.add_all([M.DaLamDong(dia_ban_id=db, dong=2, ma='AA 1', khoa_ma='AA1', to_thua='1_1', chu='Một'),
                       M.DaLamDong(dia_ban_id=db, dong=3, ma='', to_thua='1_2', dia_chi='Xóm')])
        nk = {'nguoi': [c['id_nv']], 'nguoi_ten_gach': [c['id_nv']], 'may': [None], 'nguoi_roi_may': [c['id_admin'], None],
              'mat_nguon': [c['id_nv']]}.get(trang_thai, [])
        for n in nk:
            p.add(M.NhatKy(nguoi_dung_id=n, dia_ban_id=db, hanh_dong='nhap', doi_tuong='da_lam', doi_tuong_id=str(db), sau={'so_dong': 2}))
            p.flush()
        p.commit()
    return c


def T(ten='Đã làm.xlsx', sheet='Sheet1', dong=(), **kw):
    return {'ten': ten, 'sheet': sheet, 'dong': list(dong), **kw}


DB = '/api/v1/nhap/dia-ban/{db}/da-lam'
# (tên, trạng thái gieo, người gọi, thân (json | bytes), mã mong, bên mong)
CA = [
    ('moi_trung_dong_va_nfc', 'trong', 'admin', T(dong=[
        {'dong': 9, 'ma': 'A\u0301 \u3000 12', 'to_thua': ''}, {'dong': 4, 'ma': 'UBND xã', 'to_thua': '3_4', 'chu': ''},
        {'dong': 9, 'ma': '', 'to_thua': '3_4', 'dia_chi': 'Đầu'}, {'dong': -1, 'ma': 'Á 12'}, {'dong': 0, 'ma': False, 'to_thua': []},
        {'dong': 7, 'ma': 'bb 7', 'to_thua': '1_1', 'chu': None, 'khac': {'x': 1}}, {'dong': 7, 'ma': 'BB7', 'dong': 8},
        {'dong': 11, 'ma': 'Straße ẞ 5 / Ǆ'}, {'dong': 12, 'ma': 'STRASSE SS 5 / ǆ', 'to_thua': '9_9'}]), 200, 'rust'),
    ('rong', 'trong', 'admin', T(), 200, 'rust'),
    ('nguoi_giu', 'nguoi', 'admin', T(ten='web.xlsx', sheet='S1', dong=[{'dong': 2, 'ma': 'AA 1', 'to_thua': '1_1'}]), 200, 'rust'),
    ('nguoi_khac_sheet', 'nguoi', 'admin', T(ten='web.xlsx', sheet='S2', dong=DONG_CU), 200, 'rust'),
    ('nguoi_khac_ten', 'nguoi', 'admin', T(ten='Web.xlsx', sheet='S1', dong=DONG_CU), 200, 'rust'),
    ('nguoi_khac_chu', 'nguoi', 'admin', T(ten='web.xlsx', sheet='S1', dong=[{**DONG_CU[0], 'chu': 'Hai'}, DONG_CU[1]]), 200, 'rust'),
    ('nguoi_khac_dia_chi', 'nguoi', 'admin', T(ten='web.xlsx', sheet='S1', dong=[DONG_CU[0], {**DONG_CU[1], 'dia_chi': None}]), 200,
     'rust'),
    ('nguoi_giong_dao_thu_tu', 'nguoi', 'admin', T(ten='web.xlsx', sheet='S1', dong=DONG_CU[::-1]), 200, 'rust'),
    ('nguoi_giong_chu_rong', 'nguoi', 'admin', T(ten='web.xlsx', sheet='S1', dong=[
        {**DONG_CU[0], 'dia_chi': ''}, {**DONG_CU[1], 'chu': None, 'ma': 0}]), 200, 'rust'),
    ('nguoi_ghi_de', 'nguoi', 'admin', T(ghi_de=True, dong=[{'dong': 1, 'ma': 'X 1'}]), 200, 'rust'),
    ('nguoi_ghi_de_false', 'nguoi', 'admin', T(ghi_de=False, dong=[{'dong': 1, 'ma': 'X 1'}]), 200, 'rust'),
    ('may_day', 'may', 'admin', T(dong=[{'dong': 1, 'ma': 'X 1'}]), 200, 'rust'),
    ('nguoi_roi_may', 'nguoi_roi_may', 'admin', T(dong=[{'dong': 1, 'ma': 'X 1'}]), 200, 'rust'),
    ('khoa_lap_trong_dong', 'trong', 'admin',
     b'{"ten": "a", "sheet": "b", "dong": [{"dong": null, "ma": "X 1", "dong": 5}], "ten": "c.xlsx"}', 200, 'rust'),
    ('thieu_dong_o_phan_tu_2', 'trong', 'admin', T(dong=[{'dong': 1, 'ma': 'X 1'}, {'ma': 'Y 2'}]), 422, 'rust'),
    ('dong_la_mang', 'trong', 'admin', T(dong=[{'dong': [1], 'ma': 'X 1'}]), 422, 'rust'),
    ('dong_la_dict', 'trong', 'admin', T(dong=[{'dong': {}, 'ma': 'X 1'}]), 422, 'rust'),
    ('loi_truoc_404', 'trong', 'admin', {'ten': 'a', 'sheet': 'b', 'dong': 'x'}, 422, 'rust'),
    ('ghi_de_null', 'trong', 'admin', T(ghi_de=None), 422, 'rust'),
    ('nhan_vien', 'trong', 'nv', T(), 403, 'rust'),
    ('may_tho', 'trong', 'tho', T(), 403, 'rust'),
    ('chua_dang_nhap', 'trong', None, T(), 401, 'rust'),
    # nhường Python
    ('ten_co_gach_cheo', 'trong', 'admin', T(ten='thu_muc/Đã làm.xlsx', dong=[{'dong': 1, 'ma': 'X 1'}]), 200, 'python'),
    ('ten_co_gach_nguoc', 'trong', 'admin', T(ten='C:\\thu\\a.xlsx', dong=[{'dong': 1, 'ma': 'X 1'}]), 200, 'python'),
    ('ten_cham', 'trong', 'admin', T(ten='.', dong=[{'dong': 1, 'ma': 'X 1'}]), 200, 'python'),
    ('nguon_cu_ten_co_gach', 'nguoi_ten_gach', 'admin', T(ten='web.xlsx', sheet='S1', dong=DONG_CU), 200, 'python'),
    ('loi_long_kem_loi_khac', 'trong', 'admin', {'ten': '', 'sheet': 'b', 'dong': [1]}, 422, 'python'),
    ('ghi_de_chu', 'trong', 'admin', T(ghi_de='yes'), 200, 'python'),
    ('dong_la_chu', 'trong', 'admin', T(dong=[{'dong': ' 4 ', 'ma': 'X 1'}]), 200, 'python'),
    ('dong_so_thuc', 'trong', 'admin', T(dong=[{'dong': 4.9, 'ma': 'X 1'}]), 200, 'python'),
    ('to_thua_mang', 'trong', 'admin', T(dong=[{'dong': 4, 'to_thua': ['1']}]), 422, 'python'),
    ('ma_chu_so_mu', 'trong', 'admin', T(dong=[{'dong': 4, 'ma': 'AB ²'}]), 200, 'python'),
    ('ma_khoang_1c', 'trong', 'admin', T(dong=[{'dong': 4, 'ma': 'AB\x1c12'}]), 200, 'python'),
    ('mat_nguon', 'mat_nguon', 'admin', T(dong=[{'dong': 1, 'ma': 'X 1'}]), 500, 'python'),
    ('ma_qua_dai', 'trong', 'admin', T(dong=[{'dong': 1, 'ma': 'X 1' + 'a' * 300}]), 500, 'python'),
    ('dong_qua_int', 'trong', 'admin', T(dong=[{'dong': 2 ** 31, 'ma': 'X 1'}]), 500, 'python'),
]


@pytest.mark.parametrize('ten, trang_thai, ai, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_da_lam_nhu_python(may_nhap, ten, trang_thai, ai, than, ma, ben):  # noqa: F811
    ra, anh = [], []
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_dl(may_nhap, trang_thai)
        duong = DB.format(db=c['db0'])
        kw = {'content': than, 'headers': {**c['h'][ai], **JSON}} if isinstance(than, bytes) else {'json': than, 'headers': c['h'][ai]}
        ra.append(kh.put(duong, **kw))
        anh.append(_anh(may_nhap))
    a, b = ra
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    if ma == 500:
        assert a.status_code == 500 and a.json()['ma'] == 'loi_chuong_trinh'
    else:
        assert not (kq := _so_tra_loi(a, b, ('luc',))), (kq, a.text[:300], b.text[:300])
    assert not (kq := _so_anh(*anh)), kq[:20]


def test_khong_co_dia_ban_va_giu_may_chu(may_nhap):  # noqa: F811
    """404 sau khi thân hợp lệ; bản giữ trả đúng tên nguồn / email người lưu / giờ dòng nhật ký (cùng chữ giờ hai bản)."""
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_dl(may_nhap, 'trong')
        r = kh.put('/api/v1/nhap/dia-ban/999999/da-lam', headers=c['h']['admin'], json=T())
        assert (r.status_code, r.json()['ma']) == (404, 'khong_co')
    ra = []
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_dl(may_nhap, 'nguoi')
        ra.append(kh.put(DB.format(db=c['db0']), headers=c['h']['admin'], json=T(dong=[{'dong': 1, 'ma': 'X 1'}])))
    assert not (kq := _so_tra_loi(*ra, ('luc',))) and ra[1].headers.get('x-banin-cua') == 'rust', kq
    j = ra[1].json()
    assert j['so_dong'] == 2 and j['giu_may_chu']['ten'] == 'web.xlsx' and j['giu_may_chu']['nguoi'] == 'nv@gmail.com'
