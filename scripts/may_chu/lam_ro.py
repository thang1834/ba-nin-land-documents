"""Làm rõ màu ảnh trang lúc ghép PDF khi chuyển hồ sơ tiếp nhận (13/11/2026, mục 14 kế hoạch tiếp nhận giai đoạn 2 — TẮT mặc định,
config.MAY_CHU_LAM_RO_PDF). Ảnh trong vùng chờ không đổi: chuyen.py ghi bản làm rõ vào thư mục tạm _chuyen/<id>/ rồi mới ghép.

Công thức là cccd.lam_ro_the (port color2 của Bá Nin Quét, đã dùng cho ảnh CCCD): nâng sáng toàn ảnh, bù bóng theo ô (chỉ làm sáng), đường
cong tông lấy nền giấy ở điểm 60 % (nền giữ, nét tối đậm lên), mực có màu (dấu đỏ, chữ xanh) không bị đẩy về đen, làm nét nhẹ kiểu
unsharp — tính phần lớn trên số nguyên, cùng ảnh vào ra cùng byte."""

import shutil
import sys
from pathlib import Path

from may_chu import cccd as THE

CHAT_LUONG = 90                 # JPEG như ảnh vùng chờ (anh.chuan_hoa_anh)


def lam_ro(jpeg):
    """bytes JPEG → bytes JPEG đã làm rõ; thiếu OpenCV / ảnh không giải mã được → None."""
    cv2, _ = THE._cv()
    img = THE._giai(jpeg) if cv2 is not None else None
    if img is None:
        return None
    ok, buf = cv2.imencode('.jpg', THE.lam_ro_the(img), [cv2.IMWRITE_JPEG_QUALITY, CHAT_LUONG])
    return buf.tobytes() if ok else None


def lam_ro_vao(anh, thu_muc):
    """Danh sách đường dẫn ảnh → danh sách đường dẫn bản làm rõ ghi trong thu_muc (cùng tên, thứ tự giữ). Ảnh nào không làm rõ được
    thì chép nguyên — ghép PDF không vì thế mà hỏng; lý do chỉ vào nhật ký máy chủ."""
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    ra = []
    for i, p in enumerate(anh):
        dich = thu_muc / f'{i:03d} {Path(p).name}'
        try:
            moi = lam_ro(Path(p).read_bytes())
        except Exception as e:
            print(f'[tiếp nhận] không làm rõ được ảnh {Path(p).name}: {e!r}', file=sys.stderr)
            moi = None
        if moi is None:
            shutil.copyfile(p, dich)
        else:
            dich.write_bytes(moi)
        ra.append(dich)
    return ra
