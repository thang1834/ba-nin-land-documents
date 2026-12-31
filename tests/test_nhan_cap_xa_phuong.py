"""Khoá #1677: nhãn xã/phường + thôn/TDP không hard-code ở các chỗ đã rà (28/12/2026).

Xã → cả xã/thôn, phường → cả phường/TDP, đặc khu/chưa biết → thôn / TDP. Giao diện qua
chuCaXa/chuThon (cap-don-vi), câu lỗi máy chủ qua cap_dia_ban (Python) và loi::thon (Rust).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _doc(p):
    return (ROOT / p).read_text(encoding='utf-8')


def test_nhan_cap_khong_hard_code():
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
