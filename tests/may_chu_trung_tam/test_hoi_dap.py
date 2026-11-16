"""Trang Hỏi đáp của bản web (trung_tam/routers/hoi_dap.py): cùng khuôn với /api/hoi-dap/* của 8501, nội dung từ ui/core/huong_dan.py —
mục Bản web đứng đầu, không mục / nhóm về thư mục data/ trên máy và kho Google Drive, không câu chỉ cho máy quản trị."""

URL = '/api/v1/hoi-dap'


def _hd():
    from trung_tam import ra_soat as RS
    RS.loi()
    from core import huong_dan
    return huong_dan


def test_can_dang_nhap(may_khach):
    for duong in ('cau-hoi', 'huong-dan'):
        assert may_khach.get(f'{URL}/{duong}').status_code == 401


def test_cau_hoi_cua_ban_web(may_khach, vao):
    hd = _hd()
    dau = vao('a@gmail.com', thiet_bi={'ten': 'Trình duyệt', 'loai': 'web'})
    d = may_khach.get(f'{URL}/cau-hoi', headers=dau).json()
    assert d['tim'] == '' and d['mo_dau'] == hd.HOI_DAP_MO_DAU_WEB
    ten = [n['ten'] for n in d['nhom']]
    assert ten == [n for n in hd.NHOM_HOI_DAP if n not in hd.NHOM_KHONG_CO_TREN_WEB] and hd.NHOM_RA_SOAT in ten and len(ten) == 5
    cau = [c['cau_hoi'] for n in d['nhom'] for c in n['cau']]
    assert d['so_cau'] == len(cau) == len(hd.tim_hoi_dap_web()) and not set(cau) & hd.CAU_QUAN_TRI
    assert 'Làm việc bằng trình duyệt, không cài app được không?' in cau
    # tìm không dấu, mọi từ — đúng tập của lõi; không ra câu của nhóm kho Drive
    d = may_khach.get(f'{URL}/cau-hoi', headers=dau, params={'tim': '  ep chay lai '}).json()
    assert d['tim'] == 'ep chay lai' and d['so_cau'] == len(hd.tim_hoi_dap_web('ep chay lai')) > 0
    assert all(n['ten'] not in hd.NHOM_KHONG_CO_TREN_WEB for n in d['nhom'])
    assert may_khach.get(f'{URL}/cau-hoi', headers=dau, params={'tim': 'x' * 201}).status_code == 422


def test_huong_dan_chi_tiet_cua_ban_web(may_khach, vao):
    hd = _hd()
    dau = vao('a@gmail.com', thiet_bi={'ten': 'Trình duyệt', 'loai': 'web'})
    muc = may_khach.get(f'{URL}/huong-dan', headers=dau).json()['muc']
    khoa = [m['khoa'] for m in muc]
    assert khoa == ['ban_web'] + [k for k, _ in hd.MUC if k not in hd.MUC_KHONG_CO_TREN_WEB + ('hoi_dap',)]
    assert muc[0]['tieu_de'] == hd.TIEU_DE_BAN_WEB and muc[0]['markdown'] == f'## {hd.TIEU_DE_BAN_WEB}\n\n{hd.BAN_WEB}'
    assert all(m['markdown'].startswith(f'## {m["tieu_de"]}') for m in muc)
    assert 'nhóm Kho Drive của trang Quản trị' not in ''.join(m['markdown'] for m in muc)          # không đoạn chỉ cho máy quản trị
