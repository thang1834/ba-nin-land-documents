"""API trang Hỏi đáp (mã trang huong_dan) — danh sách kiểm 07 "Bổ sung sau soát" mục D, nhãn [HĐ]; tương đương
tests/test_ui_pages.py::test_hoi_dap_trang_tim_nhom_va_huong_dan_chi_tiet và test_dong_goi.py::test_hoi_dap_ban_phat_hanh_an_phan_quan_tri."""

import config
from core import huong_dan as HD

URL = '/api/hoi-dap'
QUAN_TRI = not config.BAN_PHAT_HANH            # bộ test còn chạy trên gói đã biên dịch (07 B.6)


def test_cau_hoi_nhom_va_so_cau(may):
    d = may.get(f'{URL}/cau-hoi').json()
    assert d['mo_dau'] == HD.HOI_DAP_MO_DAU and d['tim'] == ''
    assert [n['ten'] for n in d['nhom']] == HD.NHOM_HOI_DAP                                            # D.83: đúng thứ tự
    so = [len(n['cau']) for n in d['nhom']]
    # số câu mỗi nhóm đếm từ lõi (main thêm câu thì không phải sửa test); bản phát hành bớt đúng 9 câu quản trị (12/11/2026 thêm câu thành viên xin địa bàn mới — hộp Thêm địa bàn chỉ có ở trang Quản trị địa bàn;
    # 13/11/2026 thêm ba câu tải / đọc .dgn — mục Bộ bản đồ của trang Quản trị, bản phát hành chỉ xem bản đồ và quy chủ; 14/11/2026 thêm câu mục Đóng gói)
    assert so == [len(c) for _, c in HD.hoi_dap_theo_nhom(HD.tim_hoi_dap('', QUAN_TRI))] and len(so) == 6 and all(so)
    assert d['so_cau'] == len(HD.tim_hoi_dap('', QUAN_TRI)) == sum(so)
    assert len(HD.tim_hoi_dap('', True)) - len(HD.tim_hoi_dap('', False)) == 9
    assert [(c['cau_hoi'], c['tra_loi']) for n in d['nhom'] for c in n['cau']] == [(q, a) for _, q, a in HD.tim_hoi_dap('', QUAN_TRI)]


def test_tim_khong_dau_va_moi_tu(may):
    """D.84: ra đúng tập của tim_hoi_dap (không dấu, mọi từ là chuỗi con), nhóm rỗng ẩn."""
    for tim in ('ep chay lai', 'KHOA', 'ban do', '  đăng nhập  ', 'zzz khong co'):
        d = may.get(f'{URL}/cau-hoi', params={'tim': tim}).json()
        mong = HD.tim_hoi_dap(tim.strip(), QUAN_TRI)
        assert d['tim'] == tim.strip() and d['so_cau'] == len(mong)
        assert [c['cau_hoi'] for n in d['nhom'] for c in n['cau']] == [q for _, q, _ in mong]
        assert all(n['cau'] for n in d['nhom'])
    assert may.get(f'{URL}/cau-hoi', params={'tim': 'zzz khong co'}).json()['nhom'] == []


def test_huong_dan_chin_muc_mot_tieu_de(may):
    """D.86: chín mục (không có 9. Hỏi đáp), mỗi mục bắt đầu bằng '## <tiêu đề>'; D.89: ví dụ đường dẫn theo địa bàn đang chọn."""
    d = may.get(f'{URL}/huong-dan').json()
    assert [m['tieu_de'] for m in d['muc']] == [t for k, t in HD.MUC if k != 'hoi_dap']
    for m in d['muc']:
        assert m['markdown'].startswith(f'## {m["tieu_de"]}\n') and m['markdown'].count('\n## ') == 0
    assert d['dia_ban'] == 't/p' and 'data/t/p' in next(m['markdown'] for m in d['muc'] if m['khoa'] == 'thu_muc')
    toan_bo = '\n\n'.join(m['markdown'] for m in d['muc'])
    assert toan_bo.split() == HD.noi_dung('t/p', hoi_dap=False, quan_tri=QUAN_TRI).split()          # không mất chữ khi chia mục


def test_mo_duoc_khi_chua_chon_dia_ban_va_kho_chua_dang_nhap(may, dv, dia_ban_tam, monkeypatch):
    """D.55: miễn cổng địa bàn và cổng kho; chưa chọn địa bàn → ví dụ bac_ninh/viet_yen; không gọi kho."""
    dia_ban_tam.dat_dia_ban(None, root=dia_ban_tam.DATA_ROOT, root_mau=dia_ban_tam.MAU_ROOT)
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)

    def cam(*a, **k):
        raise AssertionError('không được gọi kho')
    for ten in ('ds_dia_ban', 'trang_thai', 'can_dang_nhap', 'can_chia_se'):
        monkeypatch.setattr(dv.kho, ten, cam)
    assert may.c.get(f'{URL}/cau-hoi').status_code == 200
    d = may.c.get(f'{URL}/huong-dan').json()
    assert d['dia_ban'] == 'bac_ninh/viet_yen' and 'data/bac_ninh/viet_yen' in d['muc'][2]['markdown']


def test_ban_phat_hanh_khong_tra_phan_quan_tri(may, monkeypatch):
    """D.56: bản phát hành — máy chủ không trả 4 câu CAU_QUAN_TRI (còn 72) và đoạn Máy quản trị của mục 3b."""
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    d = may.get(f'{URL}/cau-hoi').json()
    assert d['so_cau'] == len(HD.HOI_DAP) - len(HD.CAU_QUAN_TRI)
    assert not {c['cau_hoi'] for n in d['nhom'] for c in n['cau']} & HD.CAU_QUAN_TRI
    md = may.get(f'{URL}/huong-dan').text
    assert 'Máy quản trị — trang Quản trị kho' not in md and 'Trang Quản trị kho là gì' not in md and '3b. Kho dữ liệu chung' in md


def test_sai_tham_so(may):
    assert may.get(f'{URL}/cau-hoi', params={'tim': 'a' * 201}).status_code == 422
