"""Khoá #1677: nhãn xã/phường + thôn/TDP không hard-code ở các chỗ đã rà (28/12/2026).

Xã → cả xã/thôn, phường → cả phường/TDP, đặc khu → cả đặc khu + thôn / TDP, chưa biết → cả xã + thôn / TDP. Giao diện qua
chuCaXa/chuThon (cap-don-vi), câu lỗi máy chủ qua cap_dia_ban (Python) và loi::thon (Rust).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _doc(p):
    return (ROOT / p).read_text(encoding='utf-8')


def test_nhan_cap_khong_hard_code():
    import config

    # máy chủ đặt nhãn "(cả …)" của biểu đồ/Tiến độ theo cấp — khớp chuCaXa (cap-don-vi) và loi::thon::chu_ca_xa
    assert [config.whole_commune_owner(c) for c in ('Xã', 'Phường', 'Đặc khu', '')] == \
        ['cả xã', 'cả phường', 'cả đặc khu', 'cả xã']
    assert "(cả đặc khu)" in _doc('ui/web/src/components/chung/bieu-do.ts')   # laCaXa nhận chuỗi tổng đặc khu

    # Sheet Sổ theo dõi phía Rust nhãn theo cấp như Python, không còn nhường phường / đặc khu (#1677)
    sheet_rs = _doc('rust/crates/kho_drive/src/sheet/so_theo_doi.rs')
    assert 'loi::thon::chu_ca_xa(cap_xa)' in sheet_rs and 'loi::thon::chu_thon(cap_xa)' in sheet_rs
    assert '"Cả xã (mỗi thửa một lần)".to_string()' not in sheet_rs and 'địa bàn phường / đặc khu' not in sheet_rs
    assert 'phường / đặc khu: Sheet chữ TDP' not in _doc('rust/crates/may_chu/src/tuyen_ghi/google_sheet.rs')

    # thư mục báo cáo không phiên trong cây kho Drive theo cấp ở cả hai bản, không hard-code "Cả xã" (#1677)
    muc_luc_py = _doc('trung_tam/muc_luc_drive.py')
    assert 'cap_dia_ban.commune_level' in muc_luc_py and 'whole_commune_owner' in muc_luc_py
    assert "('Cả xã',)" not in muc_luc_py
    muc_luc_rs = _doc('rust/crates/kho_drive/src/muc_luc.rs')
    assert 'loi::thon::chu_ca_xa(cap_xa)' in muc_luc_rs and '"Cả xã".into()' not in muc_luc_rs

    ngon = _doc('ui/web/src/ngon-ngu.ts')
    assert "'bdo.ca_xa'" not in ngon and "'td.bd_thon'" not in ngon
    assert "'bdo.thon_khong_to': '{thon} này" in ngon
    assert "'ocr4.cau_ddk': '{thon} có" in ngon

    ban_do = _doc('ui/web/src/pages/ban_do.vue')
    assert 'chuCaXa(capXa.value)' in ban_do and 'chuThon(capXa.value)' in ban_do

    assert 'chuThon(capXa)' in _doc('ui/web/src/components/may_tho/nhan-ocr4.ts')
    assert "v === 'Thôn' ? chuThon(capXa)" in _doc('ui/web/src/components/tien_do/nhan-tien-do.ts')
    assert "thon = 'thôn'" not in _doc('ui/web/src/api/trang-thai.ts')

    for p in ('trung_tam/routers/don_dkdd.py', 'trung_tam/routers/nhap_don.py', 'trung_tam/routers/nhap.py'):
        s = _doc(p)
        assert 'cap_dia_ban.hamlet' in s, p
        assert 'không có trong danh sách thôn' not in s, p

    for p in ('rust/crates/may_chu/src/tuyen_ghi/don.rs',
              'rust/crates/may_chu/src/tuyen_ghi/nhap_don_luu.rs',
              'rust/crates/may_chu/src/tuyen_ghi/nhap_don_may.rs'):
        s = _doc(p)
        assert 'loi::thon::chu_thon' in s, p
        assert 'không có trong danh sách thôn' not in s, p
