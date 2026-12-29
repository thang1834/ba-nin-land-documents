"""Hướng dẫn sử dụng trong giao diện (ui/core/huong_dan.py) khớp tài liệu docs/HUONG_DAN_SU_DUNG.md: mỗi mục một tiêu đề,
Hỏi đáp. Trước đây nằm ở tests/test_ui_pages.py (bị importorskip Streamlit chặn)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))


def test_huong_dan_moi_muc_co_dung_mot_tieu_de():
    """Hướng dẫn chi tiết (trong trang Hỏi đáp) cắt nội dung theo '## <tiêu đề>' của mục chọn ở ô Mục: mỗi mục trong MUC (cả mục
    Hỏi đáp) có đúng một tiêu đề như vậy; mục Hỏi đáp dựng từ HOI_DAP có các
    câu chính của từng nhóm và giống từng chữ mục Hỏi đáp của HUONG_DAN_SU_DUNG.md; include_faq=False bỏ mục đó (trang đã vẽ riêng)."""
    from core import huong_dan
    md = huong_dan.guide_markdown('t/p')
    for _, tieu_de in huong_dan.SECTIONS:
        assert md.count(f'\n## {tieu_de}\n') == 1, tieu_de
    hoi_dap = md.split(f'\n## {dict(huong_dan.SECTIONS)["hoi_dap"]}\n')[1].split('\n## ')[0]
    assert [h[4:] for h in hoi_dap.split('\n') if h.startswith('### ')] == huong_dan.FAQ_GROUPS == [
        'Chung', 'Luồng Excel đất đai (Bước 0–2, Sổ theo dõi)', 'Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)', 'Trang Rà soát OCR',
        'Bản đồ']
    for y in ('**Mỗi bước cần gì, ra gì, chạy được khi nào?**\n\n| Bước |', '**Bước 1 gộp, lọc, phân loại thế nào?** Theo thứ tự:\n\n1. ',
              '**Sổ theo dõi được tạo, thêm thửa lúc nào?**', '**Máy nào chạy được OCR?**', '**Máy ghép người với thửa thế nào?**',
              '**Đọc file .dgn bản đồ thế nào?**', '**Tờ bản đồ tải lên theo phường hay theo tổ dân phố?**',
              'Tách: dòng chưa đạt sang sheet riêng',
              '**Sao không còn bước tạo đơn Word hàng loạt?**'):
        assert y in hoi_dap, y
    assert all(f'**{q}**' in hoi_dap for _, q, _ in huong_dan.FAQ) and hoi_dap.strip() == huong_dan.faq_markdown()
    tai_lieu = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    assert hoi_dap.strip() == tai_lieu.split('\n## 8. Hỏi đáp\n')[1].split('\n## ')[0].strip()
    khong = huong_dan.guide_markdown('t/p', include_faq=False)
    assert '## 9. Hỏi đáp' not in khong and khong == md.split('\n## 9. Hỏi đáp\n')[0]


def test_muc_ban_web_khop_huong_dan_su_dung_va_khong_co_phan_tren_may():
    """Trang Hỏi đáp của bản web (trung_tam/routers/hoi_dap.py): mục Bản web giống từng chữ mục 2d của HUONG_DAN; bỏ mục thư mục trên máy
    và câu chỉ cho máy quản trị; bản trên máy không đổi."""
    from core import huong_dan
    tai_lieu = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    assert tai_lieu.split('\n## 2d. Bản web và app Bá Nin — làm trên máy chủ trung tâm\n')[1].split('\n## ')[0].strip() == huong_dan.WEB_GUIDE
    muc = huong_dan.web_sections()
    assert [m['khoa'] for m in muc] == ['ban_web', 'tong_quan', 'chuan_bi', 'buoc_0_4', 'ra_soat', 'quy_tac', 'buoc_5', 'loi']
    assert muc[0]['markdown'].startswith(f'## {huong_dan.WEB_TITLE}\n\nTừ 16/11/2026')
    assert [m['khoa'] for m in huong_dan.split_sections(huong_dan.guide_markdown(include_faq=False))] == [k for k, _ in huong_dan.SECTIONS if k != 'hoi_dap']
    web = huong_dan.search_web_faq()
    assert {n for n, _, _ in web} == set(huong_dan.FAQ_GROUPS)
    assert not {q for _, q, _ in web} & huong_dan.ADMIN_QUESTIONS and huong_dan.REVIEW_GROUP in {n for n, _, _ in web}
    assert [q for _, q, _ in huong_dan.search_web_faq('ban web')] == [q for _, q, _ in huong_dan.search_faq('ban web', False)]
