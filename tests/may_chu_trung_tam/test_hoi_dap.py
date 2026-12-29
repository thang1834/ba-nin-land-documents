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
    assert d['tim'] == '' and d['mo_dau'] == hd.WEB_FAQ_INTRO
    ten = [n['ten'] for n in d['nhom']]
    assert ten == hd.FAQ_GROUPS and hd.REVIEW_GROUP in ten and len(ten) == 5
    cau = [c['cau_hoi'] for n in d['nhom'] for c in n['cau']]
    assert d['so_cau'] == len(cau) == len(hd.search_web_faq()) and not set(cau) & hd.ADMIN_QUESTIONS
    assert 'Làm việc bằng trình duyệt, không cài app được không?' in cau
    # tìm không dấu, mọi từ — đúng tập của lõi
    d = may_khach.get(f'{URL}/cau-hoi', headers=dau, params={'tim': '  ep chay lai '}).json()
    assert d['tim'] == 'ep chay lai' and d['so_cau'] == len(hd.search_web_faq('ep chay lai')) > 0
    assert may_khach.get(f'{URL}/cau-hoi', headers=dau, params={'tim': 'x' * 201}).status_code == 422


def test_huong_dan_chi_tiet_cua_ban_web(may_khach, vao):
    hd = _hd()
    dau = vao('a@gmail.com', thiet_bi={'ten': 'Trình duyệt', 'loai': 'web'})
    muc = may_khach.get(f'{URL}/huong-dan', headers=dau).json()['muc']
    khoa = [m['khoa'] for m in muc]
    assert khoa == ['ban_web'] + [k for k, _ in hd.SECTIONS if k not in hd.WEB_EXCLUDED_SECTIONS + ('hoi_dap',)]
    assert muc[0]['tieu_de'] == hd.WEB_TITLE and muc[0]['markdown'] == f'## {hd.WEB_TITLE}\n\n{hd.WEB_GUIDE}'
    assert all(m['markdown'].startswith(f'## {m["tieu_de"]}') for m in muc)
