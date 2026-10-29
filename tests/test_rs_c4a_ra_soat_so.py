"""Rà soát C4a — trang Rà soát OCR (ui/views/3_ra_soat_ocr.py) và Sổ theo dõi (ui/views/4_so_theo_doi.py): form Thêm dòng tay nhận Enter
và không kiểm ô trống (T1-206); nút 'Lưu và sang dòng kế' bị cắt ở 1366×768 (T6-108); bộ lọc Trạng thái bỏ hết hiện chữ Anh 'Choose
options' (T2-309); nút làm mới mỗi trang một tên, câu báo nhắc nút không tồn tại (T6-103, T2-310); chú thích Sổ theo dõi nói 'cột xanh /
cột vàng' trong khi bảng trên trang không tô màu (T6-204). Chép / viết lại từ bộ test tái lập của đợt rà soát (test_rs_t1b_ra_soat_ocr.py)
và ảnh T6a, giữ ID trong tên hàm. Chỉ dữ liệu giả."""

import sys
from types import SimpleNamespace

import pytest

from conftest import ROOT, load_script
from ocr import review
from test_rs_c1a_so_theo_doi import _mo_trang as _mo_so, _so_may
from test_rs_c5a_bang_ra_soat import BO_QUA, COT_H, SO_HS, _dong, _nut, _o, _run

sys.path.insert(0, str(ROOT / 'ui'))

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
NUT_DOC_LAI = '↻ Đọc lại'


@pytest.fixture
def may(dia_ban_tam):
    """Chế độ máy: phiên p1 có ra_soat.xlsx (HS1#1, HS1#2, HS2#1)."""
    td = dia_ban_tam.thu_muc_dot('p1')
    td['DOT'].mkdir(parents=True, exist_ok=True)
    td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    p = td['DOT'] / 'ra_soat.xlsx'
    review.write_review(p, _dong(), BO_QUA, SO_HS)
    return SimpleNamespace(cfg=dia_ban_tam, p=p, dot=td['DOT'])


def _forms(at):
    """{form_id: enter_to_submit} của mọi st.form đang vẽ."""
    return {n.proto.form.form_id: n.proto.form.enter_to_submit for n in at.main if getattr(n, 'type', '') == 'form'}


# ---------------------------------------------------------------- T1-206: Thêm dòng tay
def test_t1_206_them_dong_tay_khong_nhan_enter_va_tu_choi_dong_trong(may):
    """T1-206: form 'Thêm dòng tay' để enter_to_submit mặc định — Enter trong ô Mã hồ sơ (điền sẵn) hay ô Họ tên là bấm 'Thêm dòng'; không
    kiểm ô trống nên thêm '<mã>#tay1' không tên / CCCD / ngày sinh, trạng thái 'Đã kiểm' (mặc định dòng tay), ẩn khỏi bộ lọc 'Chưa kiểm'
    và vào thẳng báo cáo Bước 5. ĐÚNG: Enter không thêm dòng; H, I, J đều trống thì báo lỗi, không ghi."""
    at = _run()
    assert _forms(at)['them_dong'] is False                                 # Enter trong ô không bấm Thêm dòng
    n0 = len(review.read_review(may.p))
    _nut(at, 'Thêm dòng').click()                                           # không gõ gì
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    rows = review.read_review(may.p)
    out, _, _ = load_script('5_export_ocr_report.py').merge_review(_dong(), rows)
    assert len(rows) == n0 and not [r for r in out if r['_id'] == 'HS1#tay1'], 'dòng tay trống vẫn được thêm và vào báo cáo Bước 5'
    assert any(e.value.startswith('Không thêm được dòng: chưa có Họ tên, Số định danh hay Ngày sinh') for e in at.error), \
        [e.value for e in at.error]


def test_t1_206_control_co_ho_ten_thi_them_duoc(may):
    """Rào chắn: có Họ tên thì vẫn thêm dòng như trước (trạng thái mặc định của dòng tay giữ là 'Đã kiểm' — chủ ý, HUONG_DAN)."""
    at = _run()
    _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
    _nut(at, 'Thêm dòng').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    them = [r for r in review.read_review(may.p) if r['_id'] == 'HS1#tay1']
    assert them and them[0]['H'] == 'Lê Văn Giả' and them[0]['_trang_thai'] == review.STATUS_DA


# ---------------------------------------------------------------- T6-108: nút lưu ở 1366×768
def test_t6_108_hai_nut_luu_xuong_dong_khong_cat_chu(may):
    """T6-108 (đo ở 1366×768: nhãn 'Lưu và sang dòng kế' scrollWidth 118 > clientWidth 66, cắt thành 'Lưu và s…' vì gợi ý phím tắt
    chiếm chỗ trong nửa cột form). ĐÚNG: hai nút submit cho nhãn xuống dòng (wrap=True) thay vì cắt bằng '…'; nhãn, phím tắt giữ nguyên."""
    at = _run()
    nut = {b.label: b.proto for b in at.button if b.proto.form_id == 'form_HS1#1'}
    assert set(nut) == {'Lưu', 'Lưu và sang dòng kế'}
    assert all(p.wrap for p in nut.values()), {k: p.wrap for k, p in nut.items()}
    assert nut['Lưu và sang dòng kế'].shortcut == 'ctrl+shift+enter'


# ---------------------------------------------------------------- T2-309: chữ Anh cố định của Streamlit
def test_t2_309_bo_loc_trang_thai_co_placeholder_tieng_viet(may):
    """T2-309: bỏ hết lựa chọn ở bộ lọc Trạng thái thì multiselect hiện chữ Anh 'Choose options'. ĐÚNG: placeholder tiếng Việt."""
    at = _run()
    assert at.multiselect(key='ra_soat_f_status').proto.placeholder == 'Chọn trạng thái'


def test_t2_309_o_tai_file_len_co_help_tieng_viet(dia_ban_tam):
    """T2-309: ô tải file của Streamlit chỉ có chữ Anh cố định ('Drag and drop files here', nút 'Upload', '… per file'). ĐÚNG: ô có
    help tiếng Việt nói cách dùng (kéo thả hoặc bấm Upload)."""
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '7_bao_cao_ngay.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    h = at.get('file_uploader')[0].proto.help
    assert 'Kéo thả' in h and 'Upload' in h, h


# ---------------------------------------------------------------- T6-103 / T2-310: nút đọc lại và câu nhắc nút
def test_t6_103_ra_soat_nut_doc_lai(may):
    """T6-103: nút đọc lại của Rà soát OCR tên 'Làm mới', Sổ theo dõi 'Làm mới từ file', trang khác '↻ Đọc lại'… ĐÚNG: '↻ Đọc lại'."""
    at = _run()
    assert NUT_DOC_LAI in [b.label for b in at.button] and 'Làm mới' not in [b.label for b in at.button]
    _o(at, COT_H, 'form_HS1#1').set_value('SỬA')                 # bảng bị sửa ngoài sau khi nạp → câu nhắc đúng nhãn nút
    import os
    st_ = may.p.stat()
    os.utime(may.p, (st_.st_atime, st_.st_mtime + 5))
    _nut(at, 'Lưu').click()
    at.run()
    assert any(e.value == 'Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.' for e in at.error), [e.value for e in at.error]
    _nut(at, NUT_DOC_LAI).click()
    at.run()
    assert not at.exception, at.exception


def test_t6_103_so_theo_doi_nut_doc_lai(dia_ban_tam):
    """T6-103 / T2-310: Sổ theo dõi 'Làm mới từ file' trong khi câu báo nhắc 'bấm Làm mới'. ĐÚNG: nút '↻ Đọc lại', câu nhắc đúng nhãn."""
    _so_may(dia_ban_tam, '1_1', '1_2')
    at = _mo_so()
    assert NUT_DOC_LAI in [b.label for b in at.button] and not any(b.label.startswith('Làm mới') for b in at.button)


@pytest.mark.ma_nguon
def test_t2_310_cau_nhac_nut_dung_nhan_that():
    """T2-310: câu báo ở Rà soát OCR / Sổ theo dõi (và lớp ui/core của hai trang) nhắc nút 'Làm mới' / 'Làm mới từ file' không còn trên
    trang. ĐÚNG: không còn chữ 'Làm mới' — câu nhắc nút đọc lại dùng đúng nhãn '↻ Đọc lại'."""
    for f in ('ui/views/3_ra_soat_ocr.py', 'ui/views/4_so_theo_doi.py', 'ui/core/tracker_io.py', 'ui/core/ra_soat.py'):
        nd = (ROOT / f).read_text(encoding='utf-8')
        assert 'Làm mới' not in nd, f
        if f.startswith('ui/views'):
            assert f"'{NUT_DOC_LAI}'" in nd, f


# ---------------------------------------------------------------- T6-204: chú thích Sổ theo dõi
def test_t6_204_chu_thich_so_khong_noi_mau_tren_trang(dia_ban_tam):
    """T6-204: chú thích trên bảng ghi 'cột xanh từ Bước 1 (khóa), cột vàng sửa được' nhưng data_editor không tô màu cột nào (màu chỉ có
    trong file Excel). ĐÚNG: nói cột nào khóa / sửa được, màu là của file Excel."""
    _so_may(dia_ban_tam, '1_1')
    at = _mo_so()
    cap = next(c.value for c in at.caption if 'thửa' in c.value)
    assert 'cột xanh' not in cap and 'cột vàng' not in cap, cap
    assert 'khóa' in cap and 'trong file Excel' in cap, cap


# ---------------------------------------------------------------- tài liệu đi cùng nhãn mới
def test_t6_103_hai_ban_huong_dan_cung_nhan_nut_moi():
    """Đổi nhãn nút thì sửa mọi chỗ tài liệu nhắc nhãn cũ: HUONG_DAN_SU_DUNG.md và trang Hướng dẫn trong app (ui/core/huong_dan.py) cùng
    nêu '↻ Đọc lại', '⏹ Dừng' + 'Xác nhận dừng', 'Mở bản xem (Sheet)', chữ Anh cố định của Streamlit (T2-309) và câu Thêm dòng tay mới
    (T1-206); không còn 'Làm mới', '■ Dừng', '**Bản xem (Sheet)**'."""
    from core import huong_dan
    md = (ROOT / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    for ten, nd in (('HUONG_DAN_SU_DUNG.md', md), ('ui/core/huong_dan.py', huong_dan.noi_dung('t/p'))):
        for y in ('↻ Đọc lại', '⏹ Dừng', 'Xác nhận dừng', 'Mở bản xem (Sheet)', 'Drag and drop files here',
                  'Không thêm được dòng: chưa có Họ tên, Số định danh hay Ngày sinh'):
            assert y in nd, (ten, y)
        for cu in ('Làm mới', '■ Dừng', '**Bản xem (Sheet)**'):
            assert cu not in nd, (ten, cu)
