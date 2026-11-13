"""Trang Tiếp nhận hồ sơ (04-tiep-nhan-nhap-don-doi-ten.md phần Tiếp nhận + "Bổ sung sau soát"; bố cục ba cột của PR #131 — mã
ui/views/10_tiep_nhan.py ở main). Đọc vùng chờ bằng ui/core/tiep_nhan.py (thuần); mọi lời gọi máy chủ tiếp nhận + ghi thẳng khi nó tắt
hẳn qua api/cau_tiep_nhan.py (TiepNhanBridge); hàng đợi OCR từng thôn là việc nền trong tiến trình (dv.noi_bo — Q5: có nút hủy; Q6: xếp
mọi thôn đã chuyển trong ngày đang xem).

Chốt ở máy chủ (04 B6, B11, B15, C-03): chuyển kiểm lại "đang chạy việc" (423), chỉ hồ sơ chờ chuyển, hồ sơ cần kiểm chỉ đi khi thân yêu
cầu mang ca_chua_kiem; ngày qua date.fromisoformat, id qua KhoTam.thu_muc, trang qua trang_cua; Mở nhận hồ sơ một lần một lúc (423).
Chỉ chế độ máy (cổng riêng 409, không chạm Drive). Ảnh / PIN / QR trả với no-store (mọi /api/*), không lên URL tên người.

Sửa hồ sơ (11/11/2026 — người dùng: "sửa hồ sơ, xoá hồ sơ, chụp lại ảnh GCN/GT"): /ho-so/mo-lai (về Đang chụp, điện thoại nào đã ghép
nối cũng chụp lại được), /ho-so/hoan-tat, /thon, /ho-so/xoa (hủy — ảnh còn nguyên trong vùng chờ), /trang (thay / thêm một trang bằng
file ảnh từ máy tính), /trang/xoa, /ho-so/thu-hoi (hồ sơ ĐÃ CHUYỂN, kể cả đã OCR: kết quả OCR dời vào _cu_, dòng rà soát đặt Loại bỏ, thư
mục trong ho_so_quet dời về vùng chờ, hồ sơ về Chờ chuyển — core/go_phien). Mọi lệnh ghi ho_so.json đi qua TiepNhanBridge.ghi (máy chủ tiếp
nhận đang chạy thì nó ghi, tắt hẳn thì ghi thẳng); thu hồi kiểm "đang chạy việc" (423) và giữ chung khóa với Chuyển.

Chế độ tripod (12/11/2026 — điện thoại trên giá, bấm chụp từ máy tính): /trang-thai kèm 'tripod' (điện thoại tripod sẵn sàng chưa, cỡ
ảnh nó báo) và 'thon_ds'; /tripod/chup ra lệnh chụp một trang GCN / GT (hoặc chụp lại một trang) vào hồ sơ đang chụp rồi chờ ảnh về;
/ho-so/moi tạo hồ sơ mới từ máy tính. Cả hai chỉ chạy qua máy chủ tiếp nhận đang chạy (TiepNhanBridge.tripod_lenh).

Kế hoạch tiếp nhận giai đoạn 2 (13/11/2026): kiểm lô (may_chu/kiem_lo — mức của từng hàng, lỗi không chuyển), /trang/sua + /ho-so/doi-nhom
(xoay, đổi GCN ↔ GT, dời trang, đổi cả nhóm), /don-vung-cho (ảnh ngày cũ đã chuyển hết vào _thung_rac — may_chu/don_vung_cho).

Học CamScan (14/11/2026): /trang/nan — chỉnh 4 góc (nắn phẳng phối cảnh, ghi góc vào trang như 'xoay', ảnh gốc giữ nguyên; may_chu/nan.py)
qua TiepNhanBridge.ghi; /doc-vung — đọc mã chỉ trong vùng người khoanh trên ảnh bìa (goi_y_ma.doc_ma_vung, RapidOCR ngay trong máy chủ
giao diện — chỉ đọc, không ghi ho_so.json), kết quả điền vào ô mã chờ người kiểm Xác nhận.
"""

import base64
import importlib
import secrets
from datetime import date
from urllib.parse import quote

import config
from core import commands, paths, thong_bao
from core import go_phien as GP
from core import tiep_nhan as TN
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from api import dinh_danh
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
def dong(h, r, ngay_kem=None, kiem=None):
    """Một hàng danh sách: dấu, mã chữ đơn cách (hoặc chữ trạng thái khi chưa có mã thật), thôn, GCN n / GT n — số trang lạ (chỉ khi
    điện thoại đã Hoàn tất) đánh dấu; câu khi rê chuột. Mã / thôn / tên máy là DỮ LIỆU: SPA hiện bằng {{ }} (04 B18).
    12/11/2026: kèm 'gio' (giờ tạo hồ sơ, hh:mm) và 'thiet_bi' (tên điện thoại gửi) — trước chỉ có ở đáy khung chi tiết, nay hàng ghi giờ
    và lời nhắc của hàng ghi tên điện thoại."""
    dau = TN.dau_hieu(h)
    xong = r['trang_thai'] != 'Đang chụp'
    gcn_la, gt_la = xong and r['GCN'] != 2, xong and (r['GT'] == 0 or r['GT'] % 2 == 1)
    ghi = [DAU[dau]] + ([GCN_LA] if gcn_la else []) + (['Chưa có GT.' if r['GT'] == 0 else GT_LA] if gt_la else [])
    return {'id': h['id'], 'dau': dau, 'co_ma': TN.co_ma_that(h), 'ma_hien': h['ma'] if TN.co_ma_that(h) else TEN_THAY.get(dau, 'Chưa có mã'),
            'thon': r['thon'], 'ngay': ngay_kem or '', 'nhan_ngay': TN.nhan_ngay(ngay_kem) if ngay_kem else '', 'gcn': r['GCN'], 'gt': r['GT'],
            'gcn_la': gcn_la, 'gt_la': gt_la, 'goi_y': ' · '.join(ghi), 'can_kiem': r['can_kiem'], 'trang_thai': h.get('trang_thai', ''),
            'mo_lai': bool(h.get('mo_lai')), 'gio': r['gio'], 'thiet_bi': r['thiet_bi'],
            'ghi_chu': thong_bao.cau_chuoi(r['ghi_chu']),                 # lý do chuyển hỏng có thể kèm WinError / đường dẫn (B18)
            # kiểm lô (13/11/2026): mức nặng nhất 'loi' | 'kiem' | 'canh_bao' | '' (đạt) và các câu — chỉ hồ sơ đã Hoàn tất chưa chuyển
            'kiem': _muc(kiem), 'kiem_cau': [thong_bao.cau_chuoi(c) for _, c in (kiem or [])]}


def _muc(kiem):
    from may_chu import kiem_lo as KL
    return KL.muc(kiem) if kiem is not None else ''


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
    from may_chu import don_vung_cho
    from may_chu import kiem_lo as KL
    ds = TN.ho_so_ngay(ngay)
    rows = TN.bang(ds)
    tt, tk = TN.tom_tat(ds), TN.tong_ket(ds)
    kiem = KL.kiem_lo(ds)
    try:
        don = don_vung_cho.ngay_don_duoc(TN.kho(), TN.hom_nay(), liet_ke=TN.ds_ngay_nho)
    except LOI_DOC:
        don = []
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
        'ds': [dong(h, r, kiem=kiem.get(h['id'])) for h, r in zip(ds, rows)], 'tong_ket': tk, 'goi_y_tong_ket': goi_y_tk,
        'cho': len(cho), 'can_kiem': sum(1 for h in cho if h.get('can_kiem')), 'dang_chup': sum(1 for h in ds if h.get('trang_thai') == 'dang_chup'),
        # kiểm lô (13/11/2026): số hồ sơ chờ chuyển theo mức nặng nhất; chuyển được ngay / khi tích ô "Vẫn chuyển…"
        'kiem': KL.tong(kiem), 'chuyen_ngay': sum(1 for v in kiem.values() if KL.chuyen_duoc(v, False)),
        'chuyen_khi_tich': sum(1 for v in kiem.values() if KL.chuyen_duoc(v, True)),
        'don': [{'ngay': d['ngay'], 'nhan': TN.nhan_ngay(d['ngay']), 'so': d['so_ho_so']} for d in don],
        'viec_dang_chay': dv.viec.nhan_dang_chay() if dv.viec.dang_chay() else '',
        'hang_doi': _hang_doi(dv), 'vet': repr(TN.dau_vet(ngay)),
        'tripod': dv.tiep_nhan.tripod() if trang == 'chay' else {'san_sang': False, 'ten': '', 'rong': 0, 'cao': 0, 'kieu': ''},
        'thon_ds': [t for t in config.doc_thon(nc.dd['THON_PATH']) if t],
    }


@router.get('/tim')
def tim(tu: str = Query('', max_length=60), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Tìm theo mã trên mọi ngày (bỏ khoảng trắng, không phân biệt hoa thường)."""
    return {'tu': tu.strip(), 'ds': [dong(h, TN.bang([h])[0], ngay_kem=n) for n, h in TN.tim_ho_so(tu)]}


@router.get('/ho-so')
def ho_so(id: str = Query(..., max_length=80), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Khung chi tiết: câu trạng thái, mã / mã máy đọc / ứng viên, trang GCN / GT theo thứ tự PDF, thôn · máy · giờ; 'trang_thai',
    'mo_lai' (máy tính đã mở lại để chụp), 'thon_ds' (ô đổi thôn), 'da_ocr' (hồ sơ đã chuyển: các phiên đang có kết quả OCR / dòng của
    mã — hộp xác nhận Thu hồi nói rõ), 'gt_chep_tu' (13/11/2026: GT chép từ hồ sơ khác trên điện thoại — mã hiện tại của hồ sơ nguồn,
    '' khi không chép)."""
    from may_chu import kiem_lo as KL
    from may_chu import nan as NAN
    k, h = doc_ho_so(dv, nc, id)
    trang = TN.trang_theo_loai(h)
    r = TN.bang([h])[0]
    da_ocr = []
    if h.get('trang_thai') == 'da_chuyen' and h.get('ma'):
        try:
            da_ocr = sorted(GP.phien_co(h['ma'], nc.dd, [config.phien_ocr_cua(h.get('thon') or '')], xem_bang=False))
        except (OSError, ValueError, SystemExit):
            da_ocr = []
    gt_chep_tu = ''
    if h.get('gt_chep_tu'):
        try:
            gt_chep_tu = k.doc(h['gt_chep_tu']).get('ma') or ''
        except LookupError:                        # kho_tam.KhongCo — hồ sơ nguồn không đọc được: lấy mã ghi lúc chép
            pass
        gt_chep_tu = gt_chep_tu or next((s['chi_tiet'].get('ma') for s in reversed(h.get('su_kien', []))
                                         if s.get('loai') == 'chep_gt' and s.get('chi_tiet', {}).get('ma')), '') or 'chưa có mã'
    return {'id': h['id'], 'gt_chep_tu': gt_chep_tu, 'dau': TN.dau_hieu(h), 'dau_chu': DAU[TN.dau_hieu(h)], 'cau': thong_bao.cau_chuoi(TN.cau_trang_thai(h)),
            'trang_thai': h.get('trang_thai', ''), 'mo_lai': bool(h.get('mo_lai')), 'da_ocr': da_ocr,
            'thon_ds': [t for t in config.doc_thon(nc.dd['THON_PATH']) if t],
            'da_chuyen': h.get('trang_thai') == 'da_chuyen', 'co_ma': TN.co_ma_that(h), 'ma': h.get('ma') or '',
            'ma_goi_y': h.get('ma_goi_y') or '', 'ung_vien': [u for u in (h.get('ma_ung_vien') or []) if u != h.get('ma_goi_y')],
            'can_kiem': r['can_kiem'], 'rev': h.get('rev'),
            'kiem': [{'muc': m, 'cau': c} for m, c in KL.kiem_lo(TN.ho_so_ngay(TN.kho().ngay_cua(h['id']))).get(h['id'], [])],
            # 'goc' (14/11/2026): 4 góc đã nắn, theo ảnh ĐANG HIỆN (đã xoay) — khung Chỉnh 4 góc vẽ lại; null khi chưa nắn
            'trang': {l: [{'id': t['id'], 'stt': t['stt'], 'xoay': int(t.get('xoay') or 0),
                           'goc': NAN.doi_khung(t['goc'], t.get('xoay'), ve_goc=False) if t.get('goc') else None} for t in ds]
                      for l, ds in trang.items()},
            'thon': h.get('thon', ''), 'thiet_bi': (h.get('thiet_bi') or {}).get('ten', ''), 'gio': str(h.get('tao_luc', ''))[11:16]}


@router.get('/anh')
def anh(id: str = Query(..., max_length=80), trang: str = Query(..., max_length=80), nho: bool = Query(False), nan: bool = Query(True),
        nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Ảnh một trang (ảnh gốc, không có thì ảnh nhỏ). id / trang tra trong ho_so.json (trang_cua) — không nhận đường dẫn. 13/11/2026:
    trang đã xoay (trang['xoay']) trả ảnh đã xoay; ảnh đã dọn vào _thung_rac vẫn xem được (don_vung_cho.tim_anh). 14/11/2026: trang đã
    chỉnh 4 góc trả ảnh đã nắn; nan=0 (khung Chỉnh 4 góc) trả ảnh chưa nắn, chỉ xoay."""
    from may_chu import don_vung_cho, kho_tam
    from may_chu import nan as NAN
    k, h = doc_ho_so(dv, nc, id)
    try:
        t = k.trang_cua(h, trang)
    except kho_tam.KhongCo:
        raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang này.') from None
    for la_nho in ([True] if nho else [False, True]):
        p = don_vung_cho.tim_anh(k, h, t, nho=la_nho)
        if p:
            try:
                return Response(NAN.anh_trang(p.read_bytes(), t if nan else {'xoay': t.get('xoay')}), media_type='image/jpeg')
            except (OSError, ValueError) as e:
                raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được ảnh {t["loai"]} {t["stt"]}: {thong_bao.cau_loi(e)}') from None
    raise LoiApi(404, 'khong_co', f'Không thấy ảnh {t["loai"]} {t["stt"]}.')


def lien_ket_qr(dv, sk, pin, don=False):
    """→ (liên kết trang điện thoại kèm PIN, mã QR PNG base64, câu lỗi QR). IP theo /api/suc-khoe của máy chủ tiếp nhận (nó dò lại mỗi
    lần). don=True: thêm ?don=1 — điện thoại vào thẳng màn CCCD + chữ ký của trang Nhập đơn (PR #158, như _url_don của trang Streamlit)."""
    from may_chu import mang
    ip = sk['url'].split('//')[1].split(':')[0] if sk.get('url') else mang.ip_lan()
    url = mang.url_dien_thoai(ip, dv.tiep_nhan.cong, pin, https=str(sk.get('url') or '').startswith('https://'),
                              van_tay=str(sk.get('van_tay_ca') or '') if pin else None)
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


# ------------------------------------------------------------------------------------------------ sửa hồ sơ (11/11/2026)
class MotHoSo(BaseModel):
    id: str = Field(max_length=80)
    rev: int | None = None                       # phiên bản ho_so.json lúc trang mở hồ sơ — đổi ở nơi khác → 409 du_lieu_doi


class DoiThon(MotHoSo):
    thon: str = Field(max_length=120)


class XoaTrang(BaseModel):
    id: str = Field(max_length=80)
    trang: str = Field(max_length=80)


def _qt(ho_so_id, duoi=''):
    return f'/quan-tri/ho-so/{quote(ho_so_id, safe="")}{duoi}'


@router.post('/ho-so/mo-lai')
def mo_lai(than: MotHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Mở lại để chụp: hồ sơ đã Hoàn tất (chờ chuyển / trùng / lỗi chuyển) về Đang chụp + cờ mo_lai — điện thoại nào đã ghép nối cũng
    thấy trong danh sách của nó, chụp lại / xóa / thêm trang rồi Hoàn tất. Đã chuyển → 422 (Thu hồi trước)."""
    doc_ho_so(dv, nc, than.id)
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, '/mo-lai'), 'POST', {'rev': than.rev}, lambda k: k.mo_lai(than.id, rev=than.rev))
    return {'ok': True}


@router.post('/ho-so/hoan-tat')
def hoan_tat(than: MotHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Hoàn tất hộ điện thoại (hồ sơ đang chụp / đã mở lại mà không chụp lại nữa): cần ít nhất một trang GCN → Chờ chuyển."""
    doc_ho_so(dv, nc, than.id)
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, '/hoan-tat'), 'POST', {'rev': than.rev}, lambda k: k.hoan_tat(than.id, rev=than.rev))
    return {'ok': True}


@router.put('/thon')
def doi_thon(than: DoiThon, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Sửa thôn của hồ sơ chưa chuyển — thôn phải có trong danh sách thôn của địa bàn (422)."""
    doc_ho_so(dv, nc, than.id)
    t = dinh_danh.thon(than.thon, [x for x in config.doc_thon(nc.dd['THON_PATH']) if x], truong='thon')
    if not t:
        raise LoiApi(422, 'du_lieu_sai', 'Chọn thôn của hồ sơ.', truong='thon')
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, '/thon'), 'PUT', {'thon': t, 'rev': than.rev}, lambda k: k.doi_thon(than.id, t, rev=than.rev))
    return {'ok': True, 'thon': t}


@router.post('/ho-so/xoa')
def xoa_ho_so(than: MotHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Xóa hồ sơ khỏi danh sách (trạng thái Đã hủy — ảnh còn nguyên trong thư mục vùng chờ, không xóa byte nào). Hồ sơ đã chuyển → 409
    da_chuyen: Thu hồi trước."""
    _, h = doc_ho_so(dv, nc, than.id)
    if h.get('trang_thai') == 'da_chuyen':
        raise LoiApi(409, 'da_chuyen', 'Hồ sơ đã chuyển vào thư mục quét — bấm Thu hồi trước rồi mới xóa.')
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id), 'DELETE', None, lambda k: k.huy(than.id, boi='giao_dien'))
    return {'ok': True}


@router.post('/trang/xoa')
def xoa_trang(than: XoaTrang, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Xóa một trang (ảnh vào _xoa/ của hồ sơ, các trang sau dồn số). Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN (422)."""
    from may_chu import kho_tam
    k, h = doc_ho_so(dv, nc, than.id)
    try:
        k.trang_cua(h, than.trang)
    except kho_tam.KhongCo:
        raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang này — tải lại.') from None
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, f'/trang/{quote(than.trang, safe="")}'), 'DELETE', None,
                     lambda k: k.xoa_trang(than.id, than.trang, giao_dien=True))
    return {'ok': True}


class SuaTrang(BaseModel):
    id: str = Field(max_length=80)
    trang: str = Field(max_length=80)
    viec: str = Field(max_length=20)
    rev: int | None = None


@router.post('/trang/sua')
def sua_trang(than: SuaTrang, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Sửa một trang của hồ sơ chưa chuyển (13/11/2026, kế hoạch giai đoạn 2 mục 8): xoay_trai / xoay_phai (chỉ ghi số độ, áp lúc xem
    và lúc ghép PDF), doi_loai (GCN ↔ GT), len / xuong (đổi chỗ trong nhóm). Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN (422)."""
    from may_chu import kho_tam
    k, h = doc_ho_so(dv, nc, than.id)
    if than.viec not in kho_tam.KhoTam.VIEC_TRANG:
        raise LoiApi(422, 'du_lieu_sai', 'Việc sửa trang không hợp lệ.', truong='viec')
    try:
        k.trang_cua(h, than.trang)
    except kho_tam.KhongCo:
        raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang này — tải lại.') from None
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, f'/trang/{quote(than.trang, safe="")}/sua'), 'POST', {'viec': than.viec, 'rev': than.rev},
                     lambda k: k.sua_trang(than.id, than.trang, than.viec, rev=than.rev))
    return {'ok': True}


class NanTrang(BaseModel):
    id: str = Field(max_length=80)
    trang: str = Field(max_length=80)
    goc: list[list[float]] | None = Field(None, max_length=4)    # 4 góc 0–1 trên ảnh đang hiện (đã xoay); null = Lấy lại ảnh gốc
    rev: int | None = None


@router.post('/trang/nan')
def nan_trang(than: NanTrang, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Chỉnh 4 góc (14/11/2026, học CamScan): góc chấm trên ảnh đang hiện (đã xoay) → đổi về khung ảnh gốc (nan.doi_khung) → máy chủ
    tiếp nhận / ghi thẳng KhoTam.nan_trang. Hồ sơ chưa chuyển (422 khi đã chuyển); tứ giác không lồi / sai thứ tự / quá nhỏ → 422 truong
    'goc'. Ảnh gốc giữ nguyên; goc null = Lấy lại ảnh gốc. Bìa GCN đổi hình: mã máy đọc thành cần kiểm, máy chủ đang chạy thì đọc lại."""
    from may_chu import kho_tam
    from may_chu import nan as NAN
    k, h = doc_ho_so(dv, nc, than.id)
    try:
        t = k.trang_cua(h, than.trang)
    except kho_tam.KhongCo:
        raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang này — tải lại.') from None
    goc = None
    if than.goc is not None:
        try:
            goc = NAN.kiem_goc(NAN.doi_khung(NAN.kiem_goc(than.goc), t.get('xoay'), ve_goc=True))
        except ValueError as e:
            raise LoiApi(422, 'du_lieu_sai', thong_bao.cau_loi(e), truong='goc') from None
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, f'/trang/{quote(than.trang, safe="")}/nan'), 'POST', {'goc': goc, 'rev': than.rev},
                     lambda k: k.nan_trang(than.id, than.trang, goc, rev=than.rev))
    return {'ok': True}


class DocVung(BaseModel):
    id: str = Field(max_length=80)
    trang: str = Field(max_length=80)
    vung: list[float] = Field(min_length=4, max_length=4)        # [x0, y0, x1, y1] 0–1 trên ảnh đang hiện (đã nắn + xoay)


@router.post('/doc-vung')
def doc_vung(than: DocVung, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Khoanh vùng đọc mã (14/11/2026, học "Chọn vùng OCR" của CamScan): RapidOCR đọc lại chỉ trong vùng người khoanh trên ảnh như trang
    hiện ra → {'ma', 'ung_vien'}. Chỉ đọc — không ghi ho_so.json: mã điền vào ô để người kiểm bấm Xác nhận. Vùng quá nhỏ → 422; máy
    không có RapidOCR → 409 khong_rapidocr."""
    from may_chu import don_vung_cho, goi_y_ma, kho_tam
    from may_chu import nan as NAN
    k, h = doc_ho_so(dv, nc, than.id)
    try:
        t = k.trang_cua(h, than.trang)
    except kho_tam.KhongCo:
        raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang này — tải lại.') from None
    x0, y0, x1, y1 = (min(max(v, 0.0), 1.0) for v in than.vung)
    if abs(x1 - x0) < 0.01 or abs(y1 - y0) < 0.005:
        raise LoiApi(422, 'du_lieu_sai', 'Vùng khoanh quá nhỏ — kéo một khung bao quanh số phát hành.', truong='vung')
    p = don_vung_cho.tim_anh(k, h, t, nho=False) or don_vung_cho.tim_anh(k, h, t, nho=True)
    if not p:
        raise LoiApi(404, 'khong_co', f'Không thấy ảnh {t["loai"]} {t["stt"]}.')
    try:
        kq = goi_y_ma.doc_ma_vung(NAN.anh_trang(p.read_bytes(), t), [x0, y0, x1, y1])
    except RuntimeError as e:
        raise LoiApi(409, 'khong_rapidocr', str(e)) from None
    except (OSError, ValueError) as e:
        raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được ảnh {t["loai"]} {t["stt"]}: {thong_bao.cau_loi(e)}') from None
    return {'ma': kq['ma'] or '', 'ung_vien': kq['ung_vien']}


@router.post('/ho-so/doi-nhom')
def doi_nhom(than: MotHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Đổi chỗ cả nhóm: mọi trang GCN thành GT và ngược lại (người chụp chụp nhầm mục). Hồ sơ đã Hoàn tất mà chưa có GT → 422."""
    doc_ho_so(dv, nc, than.id)
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, '/doi-nhom'), 'POST', {'rev': than.rev}, lambda k: k.doi_nhom(than.id, rev=than.rev))
    return {'ok': True}


@router.post('/trang')
def them_trang(id: str = Form(..., max_length=80), loai: str = Form(..., max_length=4), thay: str = Form('', max_length=80),
               tep: UploadFile = File(...), nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Thay một trang (thay = id trang — "chụp lại" bằng file ảnh từ máy tính, giữ số trang) hoặc thêm một trang vào cuối loại GCN / GT.
    Ảnh JPEG / PNG, chuẩn hóa như ảnh điện thoại gửi (xoay EXIF, cạnh dài ≤ 2500 px, bỏ EXIF). Sai loại → 422, ảnh không nhận → 415, hỏng
    → 422, quá 30 MB → 413. Thay trang bìa GCN: máy chủ tiếp nhận đang chạy thì đọc lại mã, đang tắt thì mã máy đọc cũ thành cần kiểm."""
    from may_chu import anh as ANH
    from may_chu import kho_tam
    k, h = doc_ho_so(dv, nc, id)
    loai = loai.upper()
    if loai not in kho_tam.LOAI:
        raise LoiApi(422, 'du_lieu_sai', 'Loại trang phải là GCN hoặc GT.', truong='loai')
    if thay:
        try:
            k.trang_cua(h, thay)
        except kho_tam.KhongCo:
            raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang cần thay — tải lại.') from None
    du_lieu = tep.file.read()
    if len(du_lieu) > config.MAY_CHU_ANH_TOI_DA:
        raise LoiApi(413, 'anh_qua_lon', f'File quá lớn (tối đa {config.MAY_CHU_ANH_TOI_DA // 1024 ** 2} MB).')
    try:
        jpeg, rong, cao = ANH.chuan_hoa_anh(du_lieu)
    except ANH.AnhKhongHopLe as e:
        raise LoiApi(415, 'anh_khong_hop_le', thong_bao.cau_loi(e)) from None
    except ANH.AnhHong as e:
        raise LoiApi(422, 'anh_hong', thong_bao.cau_loi(e)) from None
    op = f'gd-{secrets.token_hex(8)}'
    body = {'loai': loai, 'thay': thay or None, 'op': op, 'rong': rong, 'cao': cao, 'anh_b64': base64.b64encode(jpeg).decode()}
    dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(id, '/trang'), 'POST', body,
                     lambda k: k.them_trang(id, loai, jpeg, rong, cao, op, thay=thay or None, giao_dien=True)[1], timeout=60.0)
    return {'ok': True}


# ------------------------------------------------------------------------------------------------ chế độ tripod (12/11/2026)
class HoSoMoi(BaseModel):
    thon: str = Field(max_length=120)


class ChupTripod(BaseModel):
    id: str = Field(max_length=80)
    loai: str = Field(max_length=4)
    thay: str = Field('', max_length=80)         # id trang cần chụp lại (giữ số trang); rỗng = thêm trang vào cuối loại


@router.post('/ho-so/moi')
def ho_so_moi(than: HoSoMoi, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Hồ sơ mới ở trạng thái Đang chụp, tạo từ máy tính (chế độ tripod: không phải chạm điện thoại để tạo) — gán cho điện thoại
    tripod. Thôn phải có trong danh sách thôn (422); chưa có điện thoại tripod → 409 tripod_chua_san_sang."""
    t = dinh_danh.thon(than.thon, [x for x in config.doc_thon(nc.dd['THON_PATH']) if x], truong='thon')
    if not t:
        raise LoiApi(422, 'du_lieu_sai', 'Chọn thôn của hồ sơ mới.', truong='thon')
    d = dv.tiep_nhan.tripod_lenh('/quan-tri/ho-so', {'thon': t}, nc.dia_ban, timeout=10.0)
    return {'ok': True, 'id': d.get('id', ''), 'ngay': TN.hom_nay().isoformat(), 'thon': t}


@router.post('/tripod/chup')
def tripod_chup(than: ChupTripod, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Bấm Chụp trên máy tính: điện thoại tripod chụp một ảnh và gửi vào ĐÚNG hồ sơ + loại này (thay = chụp lại trang đó). Chờ ảnh về
    (tối đa ~30 giây) rồi trả trang vừa có + cỡ ảnh gốc + cảnh báo khi ảnh quá nhỏ. Hồ sơ phải đang chụp (409 khong_dang_chup — Mở lại
    để chụp trước); chưa có điện thoại tripod / đang chụp ảnh trước 409; điện thoại không trả lời / báo lỗi 502."""
    from may_chu import kho_tam
    k, h = doc_ho_so(dv, nc, than.id)
    loai = than.loai.upper()
    if loai not in kho_tam.LOAI:
        raise LoiApi(422, 'du_lieu_sai', 'Loại trang phải là GCN hoặc GT.', truong='loai')
    if h.get('trang_thai') != kho_tam.DANG_CHUP:
        raise LoiApi(409, 'khong_dang_chup', 'Hồ sơ không ở trạng thái Đang chụp — bấm Mở lại để chụp rồi chụp tiếp.')
    if than.thay:
        try:
            k.trang_cua(h, than.thay)
        except kho_tam.KhongCo:
            raise LoiApi(404, 'khong_co', 'Hồ sơ không có trang cần chụp lại — tải lại.') from None
    d = dv.tiep_nhan.tripod_lenh('/quan-tri/tripod/chup', {'kieu': 'ho_so', 'ho_so_id': than.id, 'loai': loai, 'thay': than.thay or None}, nc.dia_ban)
    t = d.get('trang') or {}
    return {'ok': True, 'trang': {'id': t.get('id', ''), 'loai': t.get('loai', loai), 'stt': t.get('stt', 0)}, 'anh': dv.tiep_nhan.tripod_anh(d),
            'thiet_bi': str(d.get('thiet_bi', ''))}


@router.post('/ho-so/thu-hoi')
def thu_hoi_ho_so(than: MotHoSo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Thu hồi hồ sơ ĐÃ CHUYỂN (kể cả đã OCR — người dùng chốt 11/11/2026) về Chờ chuyển để sửa / xóa / chụp lại rồi chuyển lại: đang
    chạy việc → 423; kết quả OCR của mã ở mọi phiên dời vào dot/<phiên>/_cu_<giờ>/, dòng rà soát của nó đặt Loại bỏ (kèm ghi chú), thư
    mục trong ho_so_quet dời về tiep_nhan/_thu_hoi/ — không xóa gì. Bảng rà soát / file hồ sơ đang mở → 423 file_dang_mo, chưa đổi gì.
    Máy chủ tiếp nhận đang chạy bản cũ → 409 may_chu_cu trước khi đụng gì."""
    from ocr import review
    dv.viec.can_ranh()
    k, h = doc_ho_so(dv, nc, than.id)
    if h.get('trang_thai') != 'da_chuyen':
        raise LoiApi(409, 'chua_chuyen', 'Chỉ thu hồi hồ sơ đã chuyển vào thư mục quét — tải lại danh sách.')
    dv.tiep_nhan.can_ban_moi(nc.dia_ban)
    with dv.khoa.giu(f'tiep_nhan:chuyen:{dv.root}', cau='Đang chuyển / thu hồi hồ sơ ở tab khác — chờ xong.'):
        try:
            kq = GP.thu_hoi_da_chuyen(h, nc.dd, k.goc)
        except PermissionError as e:
            raise LoiApi(423, 'file_dang_mo', f'Chưa thu hồi được: {thong_bao.cau_loi(e)} — đóng bảng rà soát / file hồ sơ đang mở (Excel, '
                         'trình xem PDF) rồi bấm lại.') from None
        except (OSError, ValueError, KeyError, SystemExit, review.BangDaDoi) as e:
            raise LoiApi(422, 'loi_ghi', f'Chưa thu hồi được: {thong_bao.cau_loi(e)}') from None
        ct = {'thu_muc': kq['thu_muc'], 'phien': [p['phien'] for p in kq['phien']]}
        dv.tiep_nhan.ghi(nc.dd, dv.khoa, _qt(than.id, '/thu-hoi'), 'POST', {'chi_tiet': ct}, lambda k: k.thu_hoi(than.id, ct))
    return {'ok': True, 'phien': kq['phien'], 'thu_muc': kq['thu_muc'], 'so_dong': sum(p['so_dong'] for p in kq['phien'])}


class Chuyen(BaseModel):
    ngay: str = ''
    ca_chua_kiem: bool = False


@router.post('/chuyen')
def chuyen(than: Chuyen, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Chuyển vào thư mục quét và OCR (B6): đang chạy việc → 423; chỉ hồ sơ chờ chuyển của ngày. Kiểm lô (13/11/2026, may_chu/kiem_lo):
    hồ sơ có lỗi (chưa có GCN, trùng mã trong ngày, lần chuyển trước báo trùng / lỗi) không chuyển; cần kiểm mã chỉ khi ca_chua_kiem;
    cảnh báo (thiếu GT, số trang lạ, ảnh mờ…) chỉ hiện, không giữ lại. Chuyển từng hồ sơ (qua máy chủ tiếp nhận hoặc ghi thẳng khi nó tắt hẳn), rồi xếp hàng Bước 4 cho MỌI thôn đã chuyển
    trong ngày (Q6). Bản không chạy OCR (config.KHONG_OCR): chỉ chuyển, không xếp hàng Bước 4."""
    from may_chu import kiem_lo as KL
    dv.viec.can_ranh()
    ngay = kiem_ngay(than.ngay)
    with dv.khoa.giu(f'tiep_nhan:chuyen:{dv.root}', cau='Đang chuyển hồ sơ ở tab khác — chờ xong.'):
        ds = TN.ho_so_ngay(ngay)
        cho = [h for h in ds if h.get('trang_thai') in CHO]
        if not cho:
            raise LoiApi(409, 'khong_co_ho_so', 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất).')
        kiem = KL.kiem_lo(ds)
        duoc = [h for h in cho if KL.chuyen_duoc(kiem.get(h['id'], []), than.ca_chua_kiem)]
        if not duoc:
            dem = KL.tong(kiem)
            if dem['loi'] == len(cho):
                raise LoiApi(409, 'co_loi', f'Cả {len(cho)} hồ sơ chờ chuyển đều có lỗi (dấu ✗ ở danh sách) — sửa rồi chuyển.')
            raise LoiApi(409, 'can_kiem', f'Còn {dem["kiem"]} hồ sơ cần kiểm mã — sửa mã rồi Lưu mã, hoặc tích "Chuyển cả hồ sơ chưa kiểm mã".')
        kq = []
        for h in duoc:
            r = dv.tiep_nhan.chuyen(nc.dd, h['id'], dv.khoa)
            ket_qua = r['loi'] or {'da_chuyen': '✓ Đã chuyển', 'trung': '✗ Trùng — không chuyển', 'loi_chuyen': '✗ Lỗi'}.get(r['trang_thai'], r['trang_thai'])
            kq.append({'ma': h.get('ma', ''), 'thon': h.get('thon', ''), 'ket_qua': ket_qua, 'ghi_chu': r['ly_do']})
        thon = TN.thon_can_ocr(TN.ho_so_ngay(ngay))
    hd = xep_hang_ocr(dv, nc.dia_ban, thon) if thon and not config.KHONG_OCR else None
    return {'ket_qua': kq, 'so_da_chuyen': sum(1 for k in kq if k['ket_qua'].startswith('✓')), 'hang_doi': hd}


class DonVungCho(BaseModel):
    ngay: list[str] = Field(default_factory=list, max_length=400)


@router.post('/don-vung-cho')
def don_vung_cho(than: DonVungCho, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Dọn ảnh đã chuyển (13/11/2026, kế hoạch giai đoạn 2 mục 15): mỗi ngày gửi lên phải còn trong danh sách nhắc dọn (cũ hơn 7 ngày,
    mọi hồ sơ đã chuyển / đã hủy — tính lại ở đây, không tin trình duyệt) → ảnh dời vào tiep_nhan/_thung_rac/<ngày>/<id>/, ho_so.json ở
    lại. Giữ khóa chuyển (Thu hồi cùng khóa: không dọn giữa lúc thu hồi)."""
    from may_chu import don_vung_cho as DV
    ngay = [kiem_ngay(n) for n in than.ngay]
    if not ngay:
        raise LoiApi(422, 'du_lieu_sai', 'Chọn ngày cần dọn.', truong='ngay')
    with dv.khoa.giu(f'tiep_nhan:chuyen:{dv.root}', cau='Đang chuyển / thu hồi hồ sơ ở tab khác — chờ xong.'):
        k = TN.kho()
        duoc = {d['ngay'] for d in DV.ngay_don_duoc(k, TN.hom_nay())}
        sai = [n for n in ngay if n not in duoc]
        if sai:
            raise LoiApi(409, 'khong_don_duoc', f'Ngày {", ".join(TN.nhan_ngay(n) for n in sai)} chưa dọn được (chưa đủ 7 ngày hoặc còn hồ sơ '
                         'chưa chuyển) — tải lại.')
        so_hs = so_tep = 0
        try:
            for n in ngay:
                kq = DV.don_ngay(k, n)
                so_hs, so_tep = so_hs + kq['so_ho_so'], so_tep + kq['so_tep']
        except OSError as e:
            raise LoiApi(423 if isinstance(e, PermissionError) else 422, 'loi_ghi',
                         f'Dọn được {so_hs} hồ sơ thì dừng: {thong_bao.cau_loi(e)} — đóng ảnh đang mở rồi bấm lại.') from None
    return {'so_ho_so': so_hs, 'so_tep': so_tep}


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
