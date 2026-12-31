"""csdl.thoat_like (#1031): ký tự đại diện của LIKE/ILIKE trong chữ tìm thành chữ thật; bản Rust csdl::thoat_like
có test cùng ca trong rust/crates/may_chu/src/csdl.rs, tuyến don/tim so qua so_cua.py (tu=%, tu=_, tu=\\)."""

from trung_tam.csdl import escape_like


def test_thoat_like_ky_tu_dai_dien():
    assert escape_like('%') == '\\%'
    assert escape_like('_') == '\\_'
    assert escape_like('a%b_c\\d') == 'a\\%b\\_c\\\\d'
    assert escape_like('bac_ninh') == 'bac\\_ninh'     # mã tỉnh có _ không khớp mã khác một ký tự
    assert escape_like('Nguyễn Văn A') == 'Nguyễn Văn A'
