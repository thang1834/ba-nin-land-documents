"""Trang Tiếp nhận hồ sơ (04-tiep-nhan-nhap-don-doi-ten.md phần Tiếp nhận + "Bổ sung sau soát"; bố cục ba cột của PR #131 — mã
ui/views/10_tiep_nhan.py ở main). Đọc vùng chờ bằng ui/core/tiep_nhan.py (thuần); mọi lời gọi máy chủ tiếp nhận + ghi thẳng khi nó tắt
hẳn qua api/cau_tiep_nhan.py (TiepNhanBridge); hàng đợi OCR từng thôn là việc nền trong tiến trình (dv.noi_bo — Q5: có nút hủy; Q6: xếp
mọi thôn đã chuyển trong ngày đang xem).

Chốt ở máy chủ (04 B6, B11, B15, C-03): chuyển kiểm lại "đang chạy việc" (423), chỉ hồ sơ chờ chuyển, hồ sơ cần kiểm chỉ đi khi thân yêu
cầu mang ca_chua_kiem; ngày qua date.fromisoformat, id qua KhoTam.thu_muc, trang qua trang_cua; Mở nhận hồ sơ một lần một lúc (423).
Chỉ chế độ máy (cổng riêng 409, không chạm Drive). Ảnh / PIN / QR trả với no-store (mọi /api/*), không lên URL tên người.
"""

import base64
import importlib
from datetime import date

from core import commands, paths, thong_bao
from core import tiep_nhan as TN
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from api.dich_vu import DichVu, dich_vu
from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

CAU_KHO = ('Trang Tiếp nhận hồ sơ chỉ dùng ở chế độ máy: ảnh chụp từ điện thoại lưu trên máy chủ rồi ghép thành PDF; chế độ kho Drive '
           'chưa hỗ trợ.')
NHAN_CHUYEN = 'Chuyển vào thư mục quét và OCR'
CHO = ('cho_chuyen', 'trung', 'loi_chuyen')
DAU = {'co_ma': 'Đã có mã', 'cho_xac_nhan': 'Chờ xác nhận mã', 'chua_co_ma': 'Chưa có mã', 'loi': 'Trùng mã hoặc lỗi chuyển',
       'dang_chup': 'Đang chụp trên điện thoại', 'dang_doc': 'Đang đọc mã', 'cho_gcn': 'Chờ GCN', 'da_chuyen': 'Đã chuyển vào thư mục quét'}
TEN_THAY = {'chua_co_ma': 'Chưa có mã', 'cho_gcn': 'Chờ GCN', 'dang_doc': 'Đang đọc mã…'}
GCN_LA = 'GCN thường có 2 trang: mặt ngoài và mặt trong.'
GT_LA = 'GT thường có số trang chẵn: hai mặt mỗi thẻ.'
LOI_DOC = (OSError, ValueError, KeyError, TypeError)


def _chi_che_do_may(dv: DichVu = Depends(dich_vu)):
    if dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_may', CAU_KHO)


router = APIRouter(prefix='/api/tiep-nhan', tags=['tiep-nhan'], dependencies=[Depends(_chi_che_do_may)])


def khoa_hang_doi(dv):
    return f'tiep_nhan_ocr:{dv.root}'


# ------------------------------------------------------------------------------------------------ định danh
def kiem_ngay(ngay, truong='ngay'):
    if not ngay:
        return TN.hom_nay().isoformat()
    try:
        return date.fromisoformat(str(ngay)).isoformat()
    except ValueError:
        raise LoiApi(422, 'du_lieu_sai', 'Ngày phải dạng yyyy-mm-dd.', truong=truong) from None


def doc_ho_so(dv, nc, ho_so_id):
    """id → ho_so (dict) qua KhoTam.thu_muc (không '/', '\\', '..', không bắt đầu bằng dấu chấm) — sai → 422, không có → 404."""
    from may_chu import kho_tam
    k = dv.tiep_nhan.kho(nc.dd)
    try:
        k.thu_muc(ho_so_id)
    except kho_tam.KhongCo:
        raise LoiApi(422, 'du_lieu_sai', 'Mã hồ sơ tiếp nhận không hợp lệ.', truong='id') from None
    try:
        return k, k.doc(ho_so_id)
    except kho_tam.KhongCo:
        raise LoiApi(404, 'khong_co', 'Không còn hồ sơ này — tải lại danh sách.') from None


# ------------------------------------------------------------------------------------------------ hiển thị (tách từ view)
def dong(h, r, ngay_kem=None):
    """Một hàng danh sách: dấu, mã chữ đơn cách (hoặc chữ trạng thái khi chưa có mã thật), thôn, GCN n / GT n — số trang lạ (chỉ khi
    điện thoại đã Hoàn tất) đánh dấu; câu khi rê chuột. Mã / thôn / tên máy là DỮ LIỆU: SPA hiện bằng {{ }} (04 B18)."""
    dau = TN.dau_hieu(h)
    xong = r['trang_thai'] != 'Đang chụp'
    gcn_la, gt_la = xong and r['GCN'] != 2, xong and (r['GT'] == 0 or r['GT'] % 2 == 1)
    ghi = [DAU[dau]] + ([GCN_LA] if gcn_la else []) + (['Chưa có GT.' if r['GT'] == 0 else GT_LA] if gt_la else [])
    return {'id': h['id'], 'dau': dau, 'co_ma': TN.co_ma_that(h), 'ma_hien': h['ma'] if TN.co_ma_that(h) else TEN_THAY.get(dau, 'Chưa có mã'),
            'thon': r['thon'], 'ngay': ngay_kem or '', 'nhan_ngay': TN.nhan_ngay(ngay_kem) if ngay_kem else '', 'gcn': r['GCN'], 'gt': r['GT'],
            'gcn_la': gcn_la, 'gt_la': gt_la, 'goi_y': ' · '.join(ghi), 'can_kiem': r['can_kiem'], 'trang_thai': h.get('trang_thai', ''),
            'ghi_chu': thong_bao.cau_chuoi(r['ghi_chu'])}                 # lý do chuyển hỏng có thể kèm WinError / đường dẫn (B18)


def _hang_doi(dv):
    tv = dv.noi_bo.lay(khoa_hang_doi(dv))
    return tv.to_dict() if tv else None


# ------------------------------------------------------------------------------------------------ đọc
@router.get('/trang-thai')
def trang_thai(ngay: str = Query(''), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Ba cột: ngày (mọi ngày có hồ sơ + hôm nay — ngày máy chủ, B16), hồ sơ của ngày, trạng thái máy chủ tiếp nhận / phiên; khối chuyển;
    hàng đợi OCR. `vet` đổi khi ho_so.json của ngày đổi — SPA hỏi lại mỗi 5 giây, so `vet` mới nạp lại (không xóa ô đang gõ)."""
    hom_nay = TN.hom_nay().isoformat()
    try:
        ngay_so = TN.dem_theo_ngay()
    except LOI_DOC as e:
        raise LoiApi(422, 'khong_doc_duoc', thong_bao.cau_loi(e)) from None
    ngay = kiem_ngay(ngay)
    if ngay not in {n for n, _ in ngay_so}:
        ngay = hom_nay
    ds = TN.ho_so_ngay(ngay)
    rows = TN.bang(ds)
    tt, tk = TN.tom_tat(ds), TN.tong_ket(ds)
    goi_y_tk = ('Theo thôn: ' + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thon'].items())) + '\n\nTheo điện thoại: '
                + ' · '.join(f'{k} {v}' for k, v in sorted(tt['thiet_bi'].items())) + (f'\n\n{tt["da_sua_ma"]} mã đã sửa tay' if tt['da_sua_ma'] else ''))
    trang, sk = dv.tiep_nhan.suc_khoe()
    phien = {}
    if trang == 'chay':
        try:
            phien = dv.tiep_nhan.quan_tri('/quan-tri/phien')
        except LoiApi:
            phien = sk.get('phien') or {}            # B12: hỏng thì dùng phần công khai (không PIN)
    cho = [h for h in ds if h.get('trang_thai') in CHO]
    return {
        'dia_ban': nc.dia_ban, 'hom_nay': hom_nay, 'ngay': ngay, 'nhan_ngay': TN.nhan_ngay(ngay),
        'cac_ngay': [{'ngay': n, 'nhan': TN.nhan_ngay(n), 'so': so} for n, so in ngay_so],
        'may_chu': {'trang': trang, 'goi_y_ma': bool(trang == 'chay' and sk.get('goi_y_ma')),
                    'khac_goc': dv.tiep_nhan.khac_goc().loi if trang == 'khac' else '',
                    'lech_dia_ban': sk.get('dia_ban') if trang == 'chay' and sk.get('dia_ban') and sk.get('dia_ban') != nc.dia_ban else ''},
        'phien': {'mo': bool(trang == 'chay' and phien.get('mo')), 'mo_luc': str(phien.get('mo_luc', ''))[11:16],
                  'so_thiet_bi': int(phien.get('so_thiet_bi') or 0),
                  # PR #160/#164: sai PIN tổng 30 lần → máy chủ tiếp nhận tự đóng phiên; trang ghi lý do thay "Chưa mở nhận hồ sơ"
                  'khoa_vi_sai_pin': bool(trang == 'chay' and not phien.get('mo') and phien.get('khoa_vi_sai_pin'))},
        'ds': [dong(h, r) for h, r in zip(ds, rows)], 'tong_ket': tk, 'goi_y_tong_ket': goi_y_tk,
        'cho': len(cho), 'can_kiem': sum(1 for h in cho if h.get('can_kiem')), 'dang_chup': sum(1 for h in ds if h.get('trang_thai') == 'dang_chup'),
        'viec_dang_chay': dv.viec.nhan_dang_chay() if dv.viec.dang_chay() else '',
        'hang_doi': _hang_doi(dv), 'vet': repr(TN.dau_vet(ngay)),
    }


@router.get('/tim')
def tim(tu: str = Query('', max_length=60), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Tìm theo mã trên mọi ngày (bỏ khoảng trắng, không phân biệt hoa thường)."""
    return {'tu': tu.strip(), 'ds': [dong(h, TN.bang([h])[0], ngay_kem=n) for n, h in TN.tim_ho_so(tu)]}


@router.get('/ho-so')
def ho_so(id: str = Query(..., max_length=80), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Khung chi tiết: câu trạng thái, mã / mã máy đọc / ứng viên, trang GCN / GT theo thứ tự PDF, thôn · máy · giờ."""
    _, h = doc_ho_so(dv, nc, id)
    trang = TN.trang_theo_loai(h)
    r = TN.bang([h])[0]
    return {'id': h['id'], 'dau': TN.dau_hieu(h), 'dau_chu': DAU[TN.dau_hieu(h)], 'cau': thong_bao.cau_chuoi(TN.cau_trang_thai(h)),
            'da_chuyen': h.get('trang_thai') == 'da_chuyen', 'co_ma': TN.co_ma_that(h), 'ma': h.get('ma') or '',
            'ma_goi_y': h.get('ma_goi_y') or '', 'ung_vien': [u for u in (h.get('ma_ung_vien') or []) if u != h.get('ma_goi_y')],
            'can_kiem': r['can_kiem'], 'rev': h.get('rev'),
            'trang': {l: [{'id': t['id'], 'stt': t['stt']} for t in ds] for l, ds in trang.items()},
            'thon': h.get('thon', ''), 'thiet_bi': (h.get('thiet_bi') or {}).get('ten', ''), 'gio': str(h.get('tao_luc', ''))[11:16]}


@router.get('/anh')
def anh(id: str = Query(..., max_length=80), trang: str = Query(..., max_length=80), nho: bool = Query(False),
        nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Ảnh một trang (ảnh gốc, không có thì ảnh nhỏ). id / trang tra trong ho_so.json (trang_cua) — không nhận đường dẫn."""
    from may_chu import kho_tam
    k, h = doc_ho_so(dv, nc, id)
    try:
        t = k.trang_cua(h, trang)
    except kho_tam.KhongCo:
        raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang này.') from None
    for p in ([k.duong_dan_thu_nho(h, t)] if nho else [k.duong_dan_anh(h, t), k.duong_dan_thu_nho(h, t)]):
        if p.is_file():
            return Response(p.read_bytes(), media_type='image/jpeg')
    raise LoiApi(404, 'khong_co', f'Không thấy ảnh {t["loai"]} {t["stt"]}.')


def lien_ket_qr(dv, sk, pin, don=False):
    """→ (liên kết trang điện thoại kèm PIN, mã QR PNG base64, câu lỗi QR). IP theo /api/suc-khoe của máy chủ tiếp nhận (nó dò lại mỗi
    lần). don=True: thêm ?don=1 — điện thoại vào thẳng màn CCCD + chữ ký của trang Nhập đơn (PR #158, như _url_don của trang Streamlit)."""
    from may_chu import mang
    ip = sk['url'].split('//')[1].split(':')[0] if sk.get('url') else mang.ip_lan()
    url = mang.url_dien_thoai(ip, dv.tiep_nhan.cong, pin)
    if don:
        url += '&don=1' if '?' in url else '?don=1'
    try:
        return url, 'data:image/png;base64,' + base64.b64encode(mang.qr_png(url)).decode(), ''
    except LOI_DOC as e:
        return url, '', thong_bao.cau_loi(e)


@router.get('/ket-noi')
def ket_noi(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bảng mã QR (chỉ khi đang nhận): QR (PNG base64) của liên kết kèm PIN, liên kết, PIN dùng chung, điện thoại còn hạn."""
    trang, sk = dv.tiep_nhan.suc_khoe()
    if trang == 'khac':
        raise dv.tiep_nhan.khac_goc()
    if trang != 'chay':
        raise LoiApi(409, 'may_chu_tat', 'Máy chủ tiếp nhận chưa chạy — bấm Mở nhận hồ sơ.')
    phien = dv.tiep_nhan.quan_tri('/quan-tri/phien')
    if not phien.get('mo'):
        raise LoiApi(409, 'chua_mo', 'Chưa mở nhận hồ sơ — bấm Mở nhận hồ sơ.')
    url, qr, loi_qr = lien_ket_qr(dv, sk, phien.get('pin'))
    try:
        tb = [t for t in dv.tiep_nhan.quan_tri('/quan-tri/thiet-bi').get('thiet_bi', []) if t.get('con_han')]
    except LoiApi:
        tb = []
    return {'pin': str(phien.get('pin') or ''), 'url': url, 'qr': qr, 'loi_qr': loi_qr, 'goi_y_ma': bool(sk.get('goi_y_ma')),
            'thiet_bi': [{'id': t['id'], 'ten': str(t.get('ten', '')), 'ip': str(t.get('ip', '')), 'lan_cuoi': str(t.get('lan_cuoi', ''))[11:16]}
                         for t in tb]}


# ------------------------------------------------------------------------------------------------ ghi
@router.post('/mo-nhan')
def mo_nhan(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Mở nhận hồ sơ: tường lửa → máy chủ (đúng cổng, đúng gốc dữ liệu) → phiên PIN dùng chung. Một lần một lúc (B15: hai tab → hai hộp
    UAC, hai máy chủ tranh cổng) → 423. Trả từng bước; chỉ bước hỏng là lỗi."""
    with dv.khoa.giu(f'tiep_nhan:mo:{dv.root}', cau='Đang mở nhận hồ sơ ở tab khác — chờ xong.'):
        return {'buoc': [{'buoc': b, 'ok': ok, 'cau': cau} for b, ok, cau in dv.tiep_nhan.bat_dau_nhan()]}


@router.post('/dong-nhan')
def dong_nhan(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Xác nhận đóng: thu hồi mọi điện thoại + hủy PIN dùng chung (hồ sơ đã nhận còn nguyên)."""
    kq = dv.tiep_nhan.quan_tri('/quan-tri/phien', 'DELETE')
    return {'da_thu_hoi': int(kq.get('da_thu_hoi') or 0)}


class ThuHoi(BaseModel):
    id: str = Field(max_length=80)


@router.post('/thu-hoi')
def thu_hoi(than: ThuHoi, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Thu hồi một điện thoại — id phải có trong danh sách máy chủ tiếp nhận đang giữ."""
    ds = dv.tiep_nhan.quan_tri('/quan-tri/thiet-bi').get('thiet_bi', [])
    if than.id not in {str(t.get('id')) for t in ds}:
        raise LoiApi(422, 'du_lieu_sai', 'Không có điện thoại này trong danh sách — tải lại.', truong='id')
    dv.tiep_nhan.quan_tri(f'/quan-tri/thiet-bi/{than.id}', 'DELETE')
    return {'ok': True}


class MoThuMuc(BaseModel):
    id: str = Field(max_length=80)


@router.post('/mo-thu-muc')
def mo_thu_muc(than: MoThuMuc, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """📂 Mở thư mục của hồ sơ trong trình quản lý file của máy chạy máy chủ: hồ sơ đã chuyển → dau_vao/ho_so_quet/<thôn>/<Mã>/ (hai PDF
    Bước 4 đọc — tính lại như may_chu/chuyen, không tin đường dẫn ghi trong ho_so.json); chưa chuyển, hoặc thư mục đó không còn (đã đổi
    tên / dời) → thư mục ảnh chụp ở vùng chờ tiep_nhan/<ngày>/<id>/. id qua doc_ho_so — không nhận đường dẫn từ trình duyệt."""
    import config
    from ocr import ingest
    k, h = doc_ho_so(dv, nc, than.id)
    d, cau, da_chuyen = k.thu_muc(h['id']), 'Đã mở thư mục ảnh chụp của hồ sơ ở vùng chờ (chưa chuyển vào thư mục quét).', False
    if h.get('trang_thai') == 'da_chuyen':
        ma = ingest.ma_tu_thu_muc(h.get('ma') or '')
        try:
            dich = config.thu_muc_nguon_ocr(h.get('thon', ''), nc.dd['INPUT_HO_SO']) / ingest.ten_thu_muc_ho_so(ma) if ma else None
        except ValueError:
            dich = None
        if dich is not None and dich.is_dir():
            d, cau, da_chuyen = dich, f'Đã mở thư mục hồ sơ {ma} trong thư mục quét của thôn {h.get("thon", "")}.', True
        else:
            cau = (f'Thư mục hồ sơ {h.get("ma") or ""} không còn trong thư mục quét của thôn {h.get("thon", "")} (đã đổi tên hoặc dời) — '
                   'đã mở thư mục ảnh chụp ở vùng chờ.')
    paths.mo_thu_muc(d)
    return {'cau': cau, 'da_chuyen': da_chuyen}


class SuaMa(BaseModel):
    id: str = Field(max_length=80)
    ma: str = Field(max_length=60)
    rev: int | None = None                       # phiên bản ho_so.json lúc trang mở hồ sơ — đổi ở nơi khác → 409 du_lieu_doi


@router.put('/ma')
def sua_ma(than: SuaMa, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Xác nhận / Lưu mã: qua máy chủ tiếp nhận khi nó trả lời; tắt hẳn → ghi thẳng (KhoTam dùng chung + khóa vùng chờ); bận → 503.
    Hồ sơ đã chuyển → 422 (đổi tên thư mục trong ho_so_quet). Trả cảnh báo trùng mã nếu có."""
    doc_ho_so(dv, nc, than.id)
    ma = ' '.join(than.ma.split())
    if not ma:
        raise LoiApi(422, 'du_lieu_sai', 'Gõ mã hồ sơ trước khi lưu.', truong='ma')
    return dv.tiep_nhan.sua_ma(nc.dd, than.id, ma, dv.khoa, rev=than.rev)


class Chuyen(BaseModel):
    ngay: str = ''
    ca_chua_kiem: bool = False


@router.post('/chuyen')
def chuyen(than: Chuyen, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Chuyển vào thư mục quét và OCR (B6): đang chạy việc → 423; chỉ hồ sơ chờ chuyển của ngày; hồ sơ cần kiểm chỉ khi ca_chua_kiem.
    Chuyển từng hồ sơ (qua máy chủ tiếp nhận hoặc ghi thẳng khi nó tắt hẳn), rồi xếp hàng Bước 4 cho MỌI thôn đã chuyển trong ngày (Q6)."""
    dv.viec.can_ranh()
    ngay = kiem_ngay(than.ngay)
    with dv.khoa.giu(f'tiep_nhan:chuyen:{dv.root}', cau='Đang chuyển hồ sơ ở tab khác — chờ xong.'):
        ds = TN.ho_so_ngay(ngay)
        cho = [h for h in ds if h.get('trang_thai') in CHO]
        if not cho:
            raise LoiApi(409, 'khong_co_ho_so', 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất).')
        duoc = [h for h in cho if than.ca_chua_kiem or not h.get('can_kiem')]
        if not duoc:
            n = sum(1 for h in cho if h.get('can_kiem'))
            raise LoiApi(409, 'can_kiem', f'Còn {n} hồ sơ cần kiểm mã — sửa mã rồi Lưu mã, hoặc tích "Chuyển cả hồ sơ chưa kiểm mã".')
        kq = []
        for h in duoc:
            r = dv.tiep_nhan.chuyen(nc.dd, h['id'], dv.khoa)
            ket_qua = r['loi'] or {'da_chuyen': '✓ Đã chuyển', 'trung': '✗ Trùng — không chuyển', 'loi_chuyen': '✗ Lỗi'}.get(r['trang_thai'], r['trang_thai'])
            kq.append({'ma': h.get('ma', ''), 'thon': h.get('thon', ''), 'ket_qua': ket_qua, 'ghi_chu': r['ly_do']})
        thon = TN.thon_can_ocr(TN.ho_so_ngay(ngay))
    hd = xep_hang_ocr(dv, nc.dia_ban, thon) if thon else None
    return {'ket_qua': kq, 'so_da_chuyen': sum(1 for k in kq if k['ket_qua'].startswith('✓')), 'hang_doi': hd}


@router.post('/hang-doi/huy')
def huy_hang_doi(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Hủy hàng đợi OCR: không chạy thêm thôn nào; Bước 4 đang chạy (nếu có) vẫn chạy — dừng bằng ⏹ của khung việc."""
    tv = dv.noi_bo.dang_chay(khoa_hang_doi(dv))
    return {'da_huy': bool(tv and dv.noi_bo.dung(tv.id))}


# ------------------------------------------------------------------------------------------------ hàng đợi OCR (việc nền trong tiến trình)
def xep_hang_ocr(dv, dia_ban, thon):
    """Đang có hàng đợi → nối thôn mới vào cuối (trong khóa của LocalTaskService — không rơi thôn giữa lúc hàng đợi quyết thoát); không
    thì bắt đầu việc nền chạy Bước 4 lần lượt từng thôn (lệnh như trang Tiếp nhận Streamlit: build_argv(4, {don_vi, engine 'llm'}) — không
    --workers, không --khong-sap-xep, B10). Thôn trước dừng / lỗi (mã thoát của CHÍNH Bước 4 thôn đó, không phải việc gần nhất của runner)
    → dừng hàng đợi (B9)."""
    def noi(tv):
        for t in thon:
            if t not in tv.du_lieu['hang_doi'] and t != tv.ket_qua.get('dang_chay'):
                tv.du_lieu['hang_doi'].append(t)
                tv.du_lieu['thon'].append(t)

    def ham(tv):
        hd = tv.du_lieu['hang_doi']
        while not dv.noi_bo.dong_neu(tv, lambda: not hd):
            tv.kiem_dung()
            if importlib.import_module('config').DIA_BAN != dia_ban:   # module config hiện hành (sau nạp lại), không phải bản luồng giữ lúc tạo (11/11/2026)
                tv.cap_nhat(canh_bao=f'Địa bàn vừa đổi — hàng đợi OCR dừng; chạy Bước 4 cho thôn {", ".join(hd)} ở trang Chạy bước OCR.')
                hd.clear()
                continue
            if dv.viec.dang_chay():
                tv.cap_nhat(cau=f'Đang chạy {dv.viec.nhan_dang_chay()} — còn {len(hd)} thôn chờ OCR: {", ".join(hd)}.')
                tv.cho(2)
                continue
            truoc, ma_truoc = tv.ket_qua.get('dang_chay'), tv.ket_qua.get('ma_thoat')
            if truoc and ma_truoc not in (None, 0):                       # B9: thôn trước dừng / lỗi → không chạy tiếp
                tv.cap_nhat(canh_bao=f'Bước 4 của thôn {truoc} dừng / có lỗi — các thôn còn lại chưa OCR: {", ".join(hd)}. Xem log ở trang '
                                     'Chạy bước OCR.', dang_chay='')
                hd.clear()
                continue
            ok, vi_sao = commands.ket_noi_ocr()
            if not ok:
                tv.cap_nhat(canh_bao=f'Hồ sơ đã vào thư mục quét nhưng máy này không gọi được model OCR ({thong_bao.cau_chuoi(vi_sao)}) — '
                                     f'chạy Bước 4 cho thôn {", ".join(hd)} ở trang Chạy bước OCR khi có kết nối.', dang_chay='')
                hd.clear()
                continue
            t = hd[0]
            try:
                script, args, _ = commands.build_argv(4, {'don_vi': t, 'engine': 'llm'})
                dv.viec.chay('tiep_nhan_ocr', commands.nhan_buoc(4, 'ocr'), script, args, du_lieu={'don_vi': t}, dia_ban=dia_ban)
            except LoiApi:                       # tab khác vừa chạy việc: chờ lượt sau
                tv.cho(2)
                continue
            bat_dau = dv.viec.runner.started_at
            hd.pop(0)
            tv.cap_nhat(dang_chay=t, ma_thoat=None,
                        cau=f'Đang chạy Bước 4 cho thôn {t}' + (f'; còn {len(hd)} thôn chờ: {", ".join(hd)}.' if hd else '.'))
            while dv.viec.dang_chay():
                if tv.cho(2):
                    return                       # hủy hàng đợi: Bước 4 đang chạy để nguyên
            if dv.viec.runner.started_at == bat_dau:                    # mã thoát của chính Bước 4 thôn này
                tv.cap_nhat(ma_thoat=dv.viec.runner.returncode)
        if tv.ket_qua.get('dang_chay') and tv.ket_qua.get('ma_thoat') not in (None, 0) and not tv.ket_qua.get('canh_bao'):
            tv.cap_nhat(canh_bao=f'Bước 4 của thôn {tv.ket_qua["dang_chay"]} dừng / có lỗi — xem log ở trang Chạy bước OCR.')
        if not tv.ket_qua.get('canh_bao'):
            tv.cap_nhat(cau='Đã chạy Bước 4 cho mọi thôn đã chuyển.')

    return dv.noi_bo.chay('tiep_nhan_ocr', 'Hàng đợi OCR (Tiếp nhận hồ sơ)', khoa_hang_doi(dv), ham,
                          du_lieu={'hang_doi': list(thon), 'thon': list(thon), 'dia_ban': dia_ban}, noi=noi).to_dict()
