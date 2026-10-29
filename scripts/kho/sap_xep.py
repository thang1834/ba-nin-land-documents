"""
Sắp xếp hồ sơ quét ngay trên kho Drive. Bước 0 --sap-xep và Bước 4 (mặc định sắp nguồn trước khi tiếp nhận) chạy trong bộ chạy chỉ
có bản kéo về vùng tạm — sắp bản đó thì cây trên kho vẫn lộn xộn, lần sau lại sắp. Ở đây: cùng kế hoạch với máy
(ocr/ingest.ke_hoach_sap_xep) nhưng dời trên Drive (giữ ID, quyền, lịch sử; không tải lại), so trùng bằng md5Checksum Drive tính
sẵn, giữ khóa <địa bàn>:sap_xep_<thư mục> trong lúc dời để hai máy không cùng sắp một bộ; rồi sắp bản trên máy theo đúng kế hoạch đó
để phần còn lại của bước đọc cây đã xếp. File chỉ tên loại trong thư mục <Mã>/ ("GCN.pdf") được đổi tên ngay trên Drive thành
"<Mã> - GCN.pdf" (ingest.ten_dich). Bước 4 theo đơn vị sắp thẳng thư mục logic của đơn vị (sap_xep_logic), không cần bản kéo về.

Khóa không chặn được người tải thẳng lên qua web / Google Drive: dời file vào <Mã>/ đúng lúc họ đang tải cả cây thư mục thì bản họ
tải rơi vào cùng thư mục, thành hai file cùng tên (gặp 29/10/2026). Nên cây có mục tạo chưa quá VUA_TAI_LEN giây mà không do app
trên máy này tạo thì chưa sắp; đích hay nguồn đổi giữa lúc dời thì dừng, báo số file đã dời.
"""

from datetime import datetime, timedelta
from pathlib import Path

import config
from kho import dinh_danh as dd, khoa
from kho.loi import KhoKhongCo, KhoXungDot
from ocr import ingest

VUA_TAI_LEN = 300          # giây: mục mới hơn thế mà không do app máy này tạo → có thể còn đang tải lên, chưa sắp


def _luc(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def _chan_khi_dang_tai_len(k, goc, ds):
    """KhoXungDot nếu cây (ds) có file/thư mục tạo chưa quá VUA_TAI_LEN giây theo giờ Drive mà thuộc tính gm không phải máy này
    (tải qua web / Google Drive không có gm; app ở máy khác ghi gm của máy đó)."""
    moc = k.dr.gio_may_chu() - timedelta(seconds=VUA_TAI_LEN)
    moi = [x for x in ds if x.tao_luc and _luc(x.tao_luc) > moc and x.thuoc_tinh.get('gm') != k.ai.may]
    if not moi:
        return
    x = max(moi, key=lambda x: _luc(x.tao_luc))
    luc = _luc(x.tao_luc)
    ai = f'{x.chu}, máy {x.thuoc_tinh["gm"]}' if x.thuoc_tinh.get('gm') else f'{x.chu} qua web/Google Drive'
    raise KhoXungDot(f'{len(moi)} file/thư mục trong {goc} vừa được tải lên (mới nhất {dd.ten(x.duong_dan)} lúc '
                     f'{luc.astimezone():%H:%M}, {ai}) — có người đang tải lên? Sắp lúc đang tải dễ sinh hai file cùng tên trong '
                     f'một thư mục: chờ tải xong, sau {(luc + timedelta(seconds=VUA_TAI_LEN)).astimezone():%H:%M} chạy lại')


def sap_xep_cay(k, goc):
    """Như ingest.sap_xep_cay cho thư mục logic goc trên kho (một lượt liệt kê cả cây, mỗi file dời một lời gọi). → cùng dạng kết quả.
    Có file phải dời mà cây vừa có người tải lên (_chan_khi_dang_tai_len), hoặc cây đổi giữa lúc dời → KhoXungDot, không dời tiếp."""
    goc = dd.chuan_duong_dan(goc)
    ds = k.liet_ke(goc, de_quy=True)
    teps = {x.duong_dan[len(goc) + 1:]: x for x in ds if x.kieu != dd.THU_MUC}
    out = ingest.ke_hoach_sap_xep(list(teps), lambda r: teps[r].md5 or teps[r].sha256 or teps[r].id)
    doi = [(rel, sub) for rel, sub, note in out if sub and not note]
    if doi:
        _chan_khi_dang_tai_len(k, goc, ds)
    for i, (rel, sub) in enumerate(doi):
        try:
            k.di_chuyen(f'{goc}/{rel}', f'{goc}/{sub}/{ingest.ten_dich(rel)}')     # "GCN.pdf" trong <Mã>/ → tên đầy đủ
        except (KhoXungDot, KhoKhongCo) as e:
            raise KhoXungDot(f'Dừng sắp xếp sau {i}/{len(doi)} file đã dời: {e}. Cây trên kho vừa đổi trong lúc sắp — có người đang '
                             'tải lên? Chờ xong rồi chạy lại') from None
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
    out = sap_xep_logic(k, p)
    ingest.sap_xep_cay(thu_muc)                     # bản trên máy: cùng cây, cùng nội dung → cùng kế hoạch
    return out, p


def sap_xep_logic(k, p):
    """Sắp thư mục logic p ngay trên kho (sap_xep_cay) trong khóa <địa bàn>:sap_xep_<p trong địa bàn> — máy khác đang sắp cùng thư
    mục → KhoDangGiu. Bước 4 theo đơn vị (--don-vi) gọi thẳng: không kéo nguồn về, chỉ kéo hồ sơ chưa OCR sau khi sắp."""
    p = dd.chuan_duong_dan(p)
    trong = p[len(config.DIA_BAN) + 1:] if p.startswith(f'{config.DIA_BAN}/') else p
    with khoa.GiuKhoa(k, f'{config.DIA_BAN}:sap_xep_{trong}'):
        return sap_xep_cay(k, p)
