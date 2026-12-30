"""Làm rõ màu ảnh trang lúc ghép PDF khi chuyển hồ sơ tiếp nhận (13/11/2026, mục 14 kế hoạch tiếp nhận giai đoạn 2 — TẮT mặc định,
config.SERVER_CLARIFY_PDF). Ảnh trong vùng chờ không đổi: chuyen.py ghi bản làm rõ vào thư mục tạm _chuyen/<id>/ rồi mới ghép.

Công thức là cccd.clarify_card (port color2 của Bá Nin Quét, đã dùng cho ảnh CCCD): nâng sáng toàn ảnh, bù bóng theo ô (chỉ làm sáng), đường
cong tông lấy nền giấy ở điểm 60 % (nền giữ, nét tối đậm lên), mực có màu (dấu đỏ, chữ xanh) không bị đẩy về đen, làm nét nhẹ kiểu
unsharp — tính phần lớn trên số nguyên, cùng ảnh vào ra cùng byte."""

import shutil
import sys
from pathlib import Path

from may_chu import cccd as CARD

JPEG_QUALITY = 90                 # JPEG như ảnh vùng chờ (anh.normalize_image)


def clarify(jpeg):
    """bytes JPEG → bytes JPEG đã làm rõ; thiếu OpenCV / ảnh không giải mã được → None."""
    cv2, _ = CARD._cv()
    image = CARD._explain(jpeg) if cv2 is not None else None
    if image is None:
        return None
    ok, buffer = cv2.imencode('.jpg', CARD.clarify_card(image), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    return buffer.tobytes() if ok else None


def clarify_in(images, folder):
    """Danh sách đường dẫn ảnh → danh sách đường dẫn bản làm rõ ghi trong folder (cùng tên, thứ tự giữ). Ảnh nào không làm rõ được
    thì chép nguyên — ghép PDF không vì thế mà hỏng; lý do chỉ vào nhật ký máy chủ."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    output = []
    for index, path in enumerate(images):
        destination = folder / f'{index:03d} {Path(path).name}'
        try:
            enhanced = clarify(Path(path).read_bytes())
        except Exception as e:
            print(f'[tiếp nhận] không làm rõ được ảnh {Path(path).name}: {e!r}', file=sys.stderr)
            enhanced = None
        if enhanced is None:
            shutil.copyfile(path, destination)
        else:
            destination.write_bytes(enhanced)
        output.append(destination)
    return output
