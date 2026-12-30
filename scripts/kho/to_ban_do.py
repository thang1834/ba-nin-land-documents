"""
Luật trạng thái file .dgn của một bộ bản đồ: đã đọc / cần đọc lại / chưa đọc / lỗi, tờ nào từ file nào — chung cho bảng file trên máy
(ui/core/ban_do.danh_sach_dgn) và máy chủ trung tâm (trung_tam/quan_tri_ban_do). "Cần đọc lại" so sha256 trước, không có sha256 mới so
giờ: chép / kéo dữ liệu đổi giờ sửa mà nội dung giữ nguyên.
"""

from datetime import datetime

READABLE_EXTENSIONS = ('Chưa đọc', 'Cần đọc lại', 'Lỗi')         # trạng thái file .dgn phải đọc (nút "Đọc N file cần đọc")


def sort_dgn(files, by_source):
    """files: [(tên .dgn, kích thước, giờ sửa, sha256 | None)]; theo_nguon: {tên .dgn nguồn: [tờ]} → (danh sách file, tờ không rõ
    nguồn). trang_thai mỗi file: 'Đã đọc' hoặc một trong CAN_DOC. Cần đọc lại: tờ ghi sha256 .dgn lúc đọc khác sha256 bây giờ; không
    có sha256 thì .dgn sửa sau lần đọc mới nhất."""
    out = []
    for name, kich_thuoc, updated_at, sha in files:
        all_sheets = sorted(by_source.pop(name, []), key=lambda t: (not t['to'].isdigit(), int(t['to']) if t['to'].isdigit() else t['to']))
        read_at = max((t['xuat_luc'] for t in all_sheets), default='')
        error = [f'tờ {t["to"]}: {t["loi"]}' for t in all_sheets if t['loi']]
        sha_read = {t['sha'].lower() for t in all_sheets if t.get('sha')}
        if not all_sheets:
            tt = 'Chưa đọc'
        elif error and len(error) == len(all_sheets):
            tt = 'Lỗi'
        elif sha_read and sha:
            tt = 'Cần đọc lại' if sha_read != {sha.lower()} else 'Đã đọc'
        elif read_at and updated_at > datetime.fromisoformat(read_at):
            tt = 'Cần đọc lại'
        else:
            tt = 'Đã đọc'
        out.append({'ten': name, 'kich_thuoc': kich_thuoc, 'sua_luc': updated_at,
                    'to': [t['to'] for t in all_sheets], 'so_thua': sum(t['so_thua'] for t in all_sheets), 'trang_thai': tt, 'doc_luc': read_at, 'loi': error})
    unknown = sorted(({**t, 'nguon': ng} for ng, ds in by_source.items() for t in ds),
                      key=lambda t: (not t['to'].isdigit(), int(t['to']) if t['to'].isdigit() else t['to']))
    return out, unknown
