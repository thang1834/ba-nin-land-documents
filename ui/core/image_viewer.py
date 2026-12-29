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


def tach_file(text):
    return [file_name.strip() for file_name in (text or '').split(',') if file_name.strip()]


def danh_sach_trang(batch_path, row):
    """Trang ảnh của một dòng theo thứ tự GCN rồi GT:
    [{'kind': 'gcn'|'gt', 'file': tên PDF, 'path': Path PDF trong ho_so/<Mã>/, 'page': n, 'label': 'GCN 1/2', 'k': 'file#n'}].
    Dòng đơn ĐKĐĐ (ocr/don_dkdd.la_dong_ddk): file "GCN" là đơn → nhãn 'Đơn ĐKĐĐ 1/2', file GT là CCCD → 'CCCD 1/2'."""
    results = []
    for kind, field in (('gcn', '_file_gcn'), ('gt', '_file_gt')):
        pages = [(file_name, path, page) for file_name in tach_file(row.get(field, '')) for path, page in images.page_images(batch_path, file_name, row.get('_ma_ho_so', ''))]
        label = nhan_loai(row, kind)
        for index, (file_name, path, page) in enumerate(pages, 1):
            results.append({'kind': kind, 'file': file_name, 'path': path, 'page': page, 'label': f'{label} {index}/{len(pages)}', 'k': f'{file_name}#{page}'})
    return results


def nhan_loai(row, kind):
    """Nhãn loại tài liệu trên khung ảnh: 'GCN' / 'GT'; dòng đơn ĐKĐĐ → 'Đơn ĐKĐĐ' / 'CCCD'."""
    if don_dkdd.la_dong_ddk(row):
        return 'Đơn ĐKĐĐ' if kind == 'gcn' else 'CCCD'
    return kind.upper()
