"""Hướng dẫn sử dụng trong giao diện (ui/core/huong_dan.py) khớp tài liệu docs/HUONG_DAN_SU_DUNG.md: mỗi mục một tiêu đề, mục kho
dữ liệu chung, Hỏi đáp. Trước đây nằm ở tests/test_ui_pages.py (bị importorskip Streamlit chặn)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import tien_trinh  # noqa: E402


def test_huong_dan_moi_muc_co_dung_mot_tieu_de():
    """Hướng dẫn chi tiết (trong trang Hỏi đáp) cắt nội dung theo '## <tiêu đề>' của mục chọn ở ô Mục: mỗi mục trong MUC (cả mục kho
    dữ liệu chung và Hỏi đáp) có đúng một tiêu đề như vậy; mục kho nói đủ việc người vận hành cần; mục Hỏi đáp dựng từ HOI_DAP có các
    câu chính của từng nhóm và giống từng chữ mục Hỏi đáp của HUONG_DAN_SU_DUNG.md; hoi_dap=False bỏ mục đó (trang đã vẽ riêng)."""
    from core import huong_dan
    md = huong_dan.noi_dung('t/p')
    for _, tieu_de in huong_dan.MUC:
        assert md.count(f'\n## {tieu_de}\n') == 1, tieu_de
    kho = md.split('\n## 3b. ')[1].split('\n## ')[0]
    for y in ('Đăng nhập Google', 'Giải phóng khóa của máy này', 'Tải lên kho hồ sơ đơn vị', 'Chọn Thư mục',
              'chỉ kéo PDF của hồ sơ chưa OCR', 'đã được sửa ở trình duyệt', 'không đổi tên, di chuyển, xóa file', '⬇ Tải về', tien_trinh.thanh_pha_kho('chay')):
        assert y in kho, y
    for y in ('Tiếp nhận cho nhiều máy', 'Tham gia OCR phiên đang chạy', 'Bảng điều phối', 'Chấm điểm theo bộ chuẩn'):
        assert y not in kho, y                                             # chế độ đã gỡ khỏi giao diện (29/10/2026)
    md_2c =(ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8').split('\n## 2c. ')[1].split('\n## ')[0]
    for dau in ('- **Đang chạy**: ', '- **Chạy xong**: '):                 # chạy bước trên kho: mục 2c và mục 3b cùng câu
        assert next(ln for ln in kho.split('\n') if ln.startswith(dau)) in md_2c.split('\n'), dau
    hoi_dap = md.split(f'\n## {dict(huong_dan.MUC)["hoi_dap"]}\n')[1].split('\n## ')[0]
    assert [h[4:] for h in hoi_dap.split('\n') if h.startswith('### ')] == huong_dan.NHOM_HOI_DAP == [
        'Chung', 'Luồng Excel đất đai (Bước 0–2, Sổ theo dõi)', 'Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)', 'Trang Rà soát OCR',
        'Bản đồ', 'Kho dữ liệu chung (Google Drive)']
    for y in ('**Mỗi bước cần gì, ra gì, chạy được khi nào?**\n\n| Bước |', '**Bước 1 gộp, lọc, phân loại thế nào?** Theo thứ tự:\n\n1. ',
              '**Sổ theo dõi được tạo, thêm thửa lúc nào?**', '**Máy nào chạy được OCR?**', '**Máy ghép người với thửa thế nào?**',
              '**Đọc file .dgn bản đồ thế nào?**', '**Tờ bản đồ tải lên theo phường hay theo tổ dân phố?**',
              '**Vùng tạm là gì, có phải dọn không?**',
              '**Máy quản trị là máy nào, tạo địa bàn mới thế nào?**', 'Tách: dòng chưa đạt sang sheet riêng',
              '**Sao không còn bước tạo đơn Word hàng loạt?**'):
        assert y in hoi_dap, y
    assert all(f'**{q}**' in hoi_dap for _, q, _ in huong_dan.HOI_DAP) and hoi_dap.strip() == huong_dan.hoi_dap_markdown()
    tai_lieu = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    assert hoi_dap.strip() == tai_lieu.split('\n## 8. Hỏi đáp\n')[1].split('\n## ')[0].strip()
    khong = huong_dan.noi_dung('t/p', hoi_dap=False)
    assert '## 9. Hỏi đáp' not in khong and khong == md.split('\n## 9. Hỏi đáp\n')[0]


def test_muc_ban_web_khop_huong_dan_su_dung_va_khong_co_phan_tren_may():
    """Trang Hỏi đáp của bản web (trung_tam/routers/hoi_dap.py): mục Bản web giống từng chữ mục 2d của HUONG_DAN; bỏ mục thư mục trên máy
    và kho Drive, bỏ nhóm câu hỏi kho Drive và câu chỉ cho máy quản trị; bản trên máy không đổi."""
    from core import huong_dan
    tai_lieu = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    assert tai_lieu.split('\n## 2d. Bản web và app Bá Nin — làm trên máy chủ trung tâm\n')[1].split('\n## ')[0].strip() == huong_dan.BAN_WEB
    muc = huong_dan.muc_ban_web()
    assert [m['khoa'] for m in muc] == ['ban_web', 'tong_quan', 'chuan_bi', 'buoc_0_4', 'ra_soat', 'quy_tac', 'buoc_5', 'loi']
    assert muc[0]['markdown'].startswith(f'## {huong_dan.TIEU_DE_BAN_WEB}\n\nTừ 16/11/2026')
    assert [m['khoa'] for m in huong_dan.chia_muc(huong_dan.noi_dung(hoi_dap=False))] == [k for k, _ in huong_dan.MUC if k != 'hoi_dap']
    web = huong_dan.tim_hoi_dap_web()
    assert {n for n, _, _ in web} == set(huong_dan.NHOM_HOI_DAP) - set(huong_dan.NHOM_KHONG_CO_TREN_WEB)
    assert not {q for _, q, _ in web} & huong_dan.CAU_QUAN_TRI and huong_dan.NHOM_RA_SOAT in {n for n, _, _ in web}
    assert [q for _, q, _ in huong_dan.tim_hoi_dap_web('ban web')] == [q for n, q, _ in huong_dan.tim_hoi_dap('ban web', False)
                                                                       if n not in huong_dan.NHOM_KHONG_CO_TREN_WEB]
