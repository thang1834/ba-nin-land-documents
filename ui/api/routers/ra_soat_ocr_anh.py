"""Trang Rà soát OCR — phần ảnh trang (05 mục 3.8, mục 5 "Nạp ảnh + văn bản + vị trí ô", "Lấy ảnh một trang", B11, B20, Q13).

- `GET /api/ra-soat/trang-anh?phien=&bang=&id=` → trang của dòng (nhãn, loại, cỡ ảnh, văn bản OCR, `loc` = thông tin đưa vào Excel
  của core/loc_thong_tin, URL ảnh) + vị trí từng ô trên ảnh
  (ra_soat.vi_tri_o: khung đỏ khi có hộp thật, dải vàng ước lượng) + `dang_tinh_toa_do` (máy kích tính tọa độ ở nền — lượt mở sau có
  khung đỏ). Lỗi ảnh chỉ làm khung ảnh báo lỗi, form vẫn dùng được (Q13).
- `GET /api/ra-soat/anh?phien=&bang=&id=&trang=<thứ tự>&v=<phiên bản>` → JPEG. Chỉ nhận (phiên, bảng, ID dòng, thứ tự trang): file tự
  tìm lại theo dòng, không nhận tên file / góc từ trình duyệt (B11). URL có phiên bản file + góc → trình duyệt nhớ (Cache-Control private).
Đọc bảng / xem ảnh KHÔNG bị chặn khi Bước 4/5 đang chạy (D.55); chỉ việc tính tọa độ nền thì hoãn.
"""

from urllib.parse import urlencode

from core import loc_thong_tin, ra_soat
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from api import anh_ho_so
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_SAI, KHONG_CO, LOI_KHO, LoiApi
from api.ngu_canh import NC, nc_doc
from api.routers.ra_soat_ocr import ban_tren_phien, chon_bang, cau_loi_kho, doc_bang, ket_noi_kho

router = APIRouter(prefix='/api/ra-soat', tags=['ra-soat'])

NHO_ANH_GIAY = 86400


def _dong(dv, nc, phien, bang, _id):
    ma_phien, h, ten = chon_bang(dv, nc, phien, bang)
    _, rows = doc_bang(dv, nc, ma_phien, h, ten, chi_doc=True)       # không làm mất ảnh chụp bảng của form đang mở
    row = next((r for r in rows if r['_id'] == _id), None)
    if row is None:
        raise LoiApi(404, KHONG_CO, f'Không có dòng ID "{_id}" trong {ten} — bấm ↻ Đọc lại.')
    return ma_phien, ten, row, rows


def _trang(dv, nc, ma_phien, row, rows):
    """(kho | None, trang, nguon_o, khung_o, json_path) — lỗi kho → 502 với câu "Không đọc được ảnh trang trên kho Drive: …"."""
    import config
    kho = None
    an = anh_ho_so.cua(dv)
    if nc.tren_kho:
        from kho.loi import KhoLoi
        try:
            kho, _ = ket_noi_kho(dv)
            return (kho, *an.trang_dong(None, row, rows, kho=kho, dia_ban=nc.dia_ban, phien=ma_phien))
        except KhoLoi as e:
            raise LoiApi(502, LOI_KHO, cau_loi_kho(e, 'ảnh trang trên kho Drive')) from None
    dot = config.thu_muc_dot(ma_phien, dot_dir=nc.dd['DOT_DIR'])['DOT']
    return (None, *an.trang_dong(dot, row, rows))


@router.get('/trang-anh')
def trang_anh(phien: str, bang: str, id: str, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    ma_phien, ten, row, rows = _dong(dv, nc, phien, bang, id)
    kho, pgs, nguon_o, khung_o, jp = _trang(dv, nc, ma_phien, row, rows)
    an = anh_ho_so.cua(dv)
    out = []
    for i, p in enumerate(pgs):
        loi = ''
        try:
            w, h = _co_anh(an, p, kho)
        except Exception as e:                                     # noqa: BLE001 — PDF hỏng / vừa dời: CHỈ trang đó báo, trang tốt vẫn hiện (Q13)
            from kho.loi import KhoLoi
            if isinstance(e, KhoLoi):
                raise LoiApi(502, LOI_KHO, cau_loi_kho(e, 'ảnh trang trên kho Drive')) from None
            from core import thong_bao
            w, h, loi = 1131, 1600, f'Không dựng được ảnh trang {p["label"]} ({p["file"]}): {thong_bao.cau_loi(e)}'
        # v đổi khi file / trang / phiên bản file / góc đổi → URL mới (ảnh nhớ 1 ngày ở trình duyệt)
        q = urlencode({'phien': ma_phien, 'bang': ten, 'id': id, 'trang': i, 'v': f'{p["k"]}:{p["phien_ban"]}:{p["rotation"]}'})
        out.append({'k': p['k'], 'kind': p['kind'], 'label': p['label'], 'w': w, 'h': h, 'text': p['text'], 'text_focus': p['text_focus'],
                    'loc': loc_thong_tin.loc(p['text'], p['text_focus'], 'gcn' if p['kind'] == 'gcn' else 'gt'),
                    'url': f'/api/ra-soat/anh?{q}', 'loi': loi})
    vi_tri = ra_soat.vi_tri_o(row, [(p['k'], p['kind'], p['text']) for p in pgs], nguon_o, khung_o)
    dang = False
    if jp is not None and pgs:                                    # máy: tính tọa độ ô ở nền khi JSON còn trang chưa có khung
        dang = an.tinh_toa_do_nen(jp, lambda: ban_tren_phien(dv, ma_phien)) is not None
    return {'trang': out, 'vi_tri': vi_tri, 'dang_tinh_toa_do': dang}


def _co_anh(an, p, kho):
    from core import images
    return images.jpeg_size(an.jpeg(p, kho))


@router.get('/anh')
def anh(phien: str, bang: str, id: str, trang: int = Query(..., ge=0), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    ma_phien, _, row, rows = _dong(dv, nc, phien, bang, id)
    kho, pgs, _, _, _ = _trang(dv, nc, ma_phien, row, rows)
    if trang >= len(pgs):
        raise LoiApi(422, DU_LIEU_SAI, 'Không có trang này của dòng — bấm ↻ Đọc lại.', truong='trang')
    try:
        data = anh_ho_so.cua(dv).jpeg(pgs[trang], kho)
    except Exception as e:                                         # noqa: BLE001
        from kho.loi import KhoLoi
        if isinstance(e, KhoLoi):
            raise LoiApi(502, LOI_KHO, cau_loi_kho(e, 'ảnh trang trên kho Drive')) from None
        raise LoiApi(422, 'loi_anh', 'Không dựng được ảnh trang.') from None
    return Response(data, media_type='image/jpeg', headers={'Cache-Control': f'private, max-age={NHO_ANH_GIAY}'})
