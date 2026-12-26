"""
Trang ảnh GCN/GT của một dòng bảng rà soát (thuần Python, test bằng pytest): danh sách trang theo thứ tự GCN rồi GT (danh_sach_trang),
nhãn loại tài liệu (nhan_loai — dòng đơn ĐKĐĐ: Đơn ĐKĐĐ / CCCD), cạnh dài JPEG gửi trình duyệt (SIDE). Máy chủ giao diện
(ui/api/anh_ho_so.py) dựng ảnh và vị trí ô; khung xem ảnh (phóng, xoay, khung đỏ / dải vàng của ô đang sửa) là thành phần Vue. Khung
HTML + JS tự chứa của giao diện Streamlit (render) bỏ 11/11/2026.
"""

from core import images
from ocr import don_dkdd

SIDE = 1600            # cạnh dài JPEG nhúng: zoom 2 lần vẫn đọc được chữ viết tay (~350–450 KB/trang; 07/11/2026 hạ từ 2200 — trang dựng
                       # từ PDF 700–900 KB/trang, hồ sơ 6 trang gửi 6 MB lên trình duyệt làm đổi hồ sơ chậm)


def tach_file(s):
    return [f.strip() for f in (s or '').split(',') if f.strip()]


def danh_sach_trang(bdir, row):
    """Trang ảnh của một dòng theo thứ tự GCN rồi GT:
    [{'kind': 'gcn'|'gt', 'file': tên PDF, 'path': Path PDF trong ho_so/<Mã>/, 'page': n, 'label': 'GCN 1/2', 'k': 'file#n'}].
    Dòng đơn ĐKĐĐ (ocr/don_dkdd.la_dong_ddk): file "GCN" là đơn → nhãn 'Đơn ĐKĐĐ 1/2', file GT là CCCD → 'CCCD 1/2'."""
    out = []
    for kind, field in (('gcn', '_file_gcn'), ('gt', '_file_gt')):
        pages = [(f, p, n) for f in tach_file(row.get(field, '')) for p, n in images.page_images(bdir, f, row.get('_ma_ho_so', ''))]
        label = nhan_loai(row, kind)
        for i, (f, p, page) in enumerate(pages, 1):
            out.append({'kind': kind, 'file': f, 'path': p, 'page': page, 'label': f'{label} {i}/{len(pages)}', 'k': f'{f}#{page}'})
    return out


def nhan_loai(row, kind):
    """Nhãn loại tài liệu trên khung ảnh: 'GCN' / 'GT'; dòng đơn ĐKĐĐ → 'Đơn ĐKĐĐ' / 'CCCD'."""
    if don_dkdd.la_dong_ddk(row):
        return 'Đơn ĐKĐĐ' if kind == 'gcn' else 'CCCD'
    return kind.upper()
