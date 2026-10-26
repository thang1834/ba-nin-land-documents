"""
Sắp xếp hồ sơ quét ngay trên kho Drive. Bước 0 --sap-xep và Bước 4 (mặc định sắp nguồn trước khi tiếp nhận) chạy trong bộ chạy chỉ
có bản kéo về vùng tạm — sắp bản đó thì cây trên kho vẫn lộn xộn, lần sau lại sắp. Ở đây: cùng kế hoạch với máy
(ocr/ingest.ke_hoach_sap_xep) nhưng dời trên Drive (giữ ID, quyền, lịch sử; không tải lại), so trùng bằng md5Checksum Drive tính
sẵn, giữ khóa <địa bàn>:sap_xep_<thư mục> trong lúc dời để hai máy không cùng sắp một bộ; rồi sắp bản trên máy theo đúng kế hoạch đó
để phần còn lại của bước đọc cây đã xếp.
"""

from pathlib import Path

import config
from kho import dinh_danh as dd, khoa
from ocr import ingest


def sap_xep_cay(k, goc):
    """Như ingest.sap_xep_cay cho thư mục logic goc trên kho (một lượt liệt kê cả cây, mỗi file dời một lời gọi). → cùng dạng kết quả."""
    goc = dd.chuan_duong_dan(goc)
    teps = {x.duong_dan[len(goc) + 1:]: x for x in k.liet_ke(goc, de_quy=True) if x.kieu != dd.THU_MUC}
    out = ingest.ke_hoach_sap_xep(list(teps), lambda r: teps[r].md5 or teps[r].sha256 or teps[r].id)
    for rel, sub, note in out:
        if sub and not note:
            k.di_chuyen(f'{goc}/{rel}', f'{goc}/{sub}/{dd.ten(rel)}')
    return out


def duong_dan_logic(p):
    """Đường dẫn trên máy trong cây dữ liệu đang dùng (vùng tạm của bộ chạy: GTDD_DATA_ROOT/data/…) → đường dẫn logic trên kho;
    nằm ngoài cây → None."""
    try:
        return dd.chuan_duong_dan(Path(p).resolve().relative_to((Path(config.DATA_ROOT) / 'data').resolve()).as_posix())
    except ValueError:
        return None


def sap_xep(thu_muc):
    """Sắp thu_muc (Bước 0 --sap-xep, Bước 4). Trong bộ chạy (kho.tren_kho()) mà thu_muc là bản kéo về từ kho → sắp trên kho (giữ
    khóa; máy khác đang sắp → KhoDangGiu) rồi sắp bản trên máy cho khớp; còn lại sắp trên máy như cũ.
    → (kết quả như ingest.sap_xep_cay, đường dẫn logic đã sắp trên kho hoặc None)."""
    import kho
    p = duong_dan_logic(thu_muc) if kho.tren_kho() else None
    if p is None:
        return ingest.sap_xep_cay(thu_muc), None
    k, _ = kho.mo_kho_bang()
    trong = p[len(config.DIA_BAN) + 1:] if p.startswith(f'{config.DIA_BAN}/') else p
    with khoa.GiuKhoa(k, f'{config.DIA_BAN}:sap_xep_{trong}'):
        out = sap_xep_cay(k, p)
    ingest.sap_xep_cay(thu_muc)                     # bản trên máy: cùng cây, cùng nội dung → cùng kế hoạch
    return out, p
