"""
Luật trạng thái file .dgn của một bộ bản đồ: đã đọc / cần đọc lại / chưa đọc / lỗi, tờ nào từ file nào — chung cho bảng file trên máy
(ui/core/ban_do.danh_sach_dgn) và máy chủ trung tâm (trung_tam/quan_tri_ban_do). "Cần đọc lại" so sha256 trước, không có sha256 mới so
giờ: chép / kéo dữ liệu đổi giờ sửa mà nội dung giữ nguyên.
"""

from datetime import datetime

CAN_DOC = ('Chưa đọc', 'Cần đọc lại', 'Lỗi')         # trạng thái file .dgn phải đọc (nút "Đọc N file cần đọc")


def xep_dgn(files, theo_nguon):
    """files: [(tên .dgn, kích thước, giờ sửa, sha256 | None)]; theo_nguon: {tên .dgn nguồn: [tờ]} → (danh sách file, tờ không rõ
    nguồn). trang_thai mỗi file: 'Đã đọc' hoặc một trong CAN_DOC. Cần đọc lại: tờ ghi sha256 .dgn lúc đọc khác sha256 bây giờ; không
    có sha256 thì .dgn sửa sau lần đọc mới nhất."""
    out = []
    for ten, kich_thuoc, sua_luc, sha in files:
        cac_to = sorted(theo_nguon.pop(ten, []), key=lambda t: (not t['to'].isdigit(), int(t['to']) if t['to'].isdigit() else t['to']))
        doc_luc = max((t['xuat_luc'] for t in cac_to), default='')
        loi = [f'tờ {t["to"]}: {t["loi"]}' for t in cac_to if t['loi']]
        sha_doc = {t['sha'].lower() for t in cac_to if t.get('sha')}
        if not cac_to:
            tt = 'Chưa đọc'
        elif loi and len(loi) == len(cac_to):
            tt = 'Lỗi'
        elif sha_doc and sha:
            tt = 'Cần đọc lại' if sha_doc != {sha.lower()} else 'Đã đọc'
        elif doc_luc and sua_luc > datetime.fromisoformat(doc_luc):
            tt = 'Cần đọc lại'
        else:
            tt = 'Đã đọc'
        out.append({'ten': ten, 'kich_thuoc': kich_thuoc, 'sua_luc': sua_luc,
                    'to': [t['to'] for t in cac_to], 'so_thua': sum(t['so_thua'] for t in cac_to), 'trang_thai': tt, 'doc_luc': doc_luc, 'loi': loi})
    khong_ro = sorted(({**t, 'nguon': ng} for ng, ds in theo_nguon.items() for t in ds),
                      key=lambda t: (not t['to'].isdigit(), int(t['to']) if t['to'].isdigit() else t['to']))
    return out, khong_ro
