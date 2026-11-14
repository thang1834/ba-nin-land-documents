"""Trang Tiến độ (07-tien-do-bao-cao-hoi-dap-quan-tri.md, phần Tiến độ + "Bổ sung sau soát"). Trang Streamlit tương ứng:
ui/views/9_tien_do.py. Số liệu do lõi ui/core/tien_do.py tính (dùng lại nguyên, tham số hóa theo (địa bàn, root)); tuyến này chỉ chuyển
kết quả sang JSON đã sẵn để hiện: chuỗi ô số / thanh / bảng, giờ theo giờ máy, phần trăm làm tròn như Python, dữ liệu biểu đồ đã xếp
thứ tự và tô màu (đen – trắng – xám) — trình duyệt không tính lại gì.

- Chỉ chế độ máy: cổng riêng của trang chạy TRƯỚC cổng kho của vỏ → 409 chi_che_do_may, không gọi kho, không ghi mốc (07 D.29, B.17).
- Nhớ đệm phía máy chủ khóa theo gốc dữ liệu + địa bàn + TD.dau_vet (mtime sổ, thư mục nguồn, từng phiên — không đọc file).
  ↻ Đọc lại gửi `lam_moi=<mã lượt bấm>`: entry tính với mã đó dùng lại, nên dia-ban + tong-quan + moc của cùng một lượt bấm không tính
  địa bàn lớn hai lần (07 B.16b), và lượt bấm cho số mới ngay (07 mục 4: sửa lỗi ↻ chậm một lượt của Streamlit).
- Một địa bàn tính lỗi — MỌI lỗi, kể cả lỗi lạ (AttributeError / IndexError từ file lạ) — không làm hỏng các địa bàn khác: gom vào
  `loi` từng địa bàn (07 D.52); lỗi ngoài bộ LOI in traceback ra cửa sổ đen. Sau PR #135 lõi tự coi .xlsx hỏng (BadZipFile) khi ĐẾM là
  không có số (ô hiện 0, không cảnh báo); BadZipFile còn lọt tới đây chỉ từ nhật ký quy chủ.
- Mốc chụp: POST /moc (SPA gọi một lần mỗi ngày mỗi phiên trình duyệt — giữ hành vi "phiên mới chụp lại, trong phiên không chụp lại",
  07 A.5, D.27), cho MỌI địa bàn có dữ liệu (07 B.16c); khóa theo tên để hai tab không ghi chồng (07 B.8). GET không ghi gì.
"""

import traceback
import zipfile
from datetime import date

import config
from core import thong_bao, tien_trinh
from core import tien_do as TD
from fastapi import APIRouter, Depends, Query

from api import nho_dem
from api.dich_vu import DichVu, dich_vu
from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

CAU_KHO = ('Trang Tiến độ hiện chỉ đọc dữ liệu trên máy (chế độ máy). Chế độ kho Drive chưa hỗ trợ — xem tiến độ trên máy quản trị '
           'hoặc máy đã kéo dữ liệu về.')
CAU_CHUA_CO_KQ = ('Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay '
                  'lại.')
LOI = (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile)
CHUA_GAN = '(chưa gán thôn)'
# Màu biểu đồ theo giao diện đen / trắng / xám (như 9_tien_do.py): thứ tự khóa của MAU_TRANG_THAI là thứ tự chồng / chú giải
MAU_XAM = ['#0d0d0d', '#6e6e6e', '#a3a3a3', '#cfcfcf', '#3d3d3d', '#8f8f8f', '#bdbdbd', '#e0e0e0', '#555555']
MAU_TRANG_THAI = {'Đã kiểm': '#0d0d0d', 'Loại bỏ': '#a3a3a3', 'Chưa kiểm': '#e0e0e0', 'Đã OCR': '#0d0d0d', 'Chưa OCR': '#e0e0e0',
                  'Có chủ': '#0d0d0d', 'Đã quy chủ': '#6e6e6e', 'Chưa quy chủ': '#e0e0e0',
                  'Đã thu GCN': '#0d0d0d', 'Đã nộp đơn ĐKĐĐ': '#6e6e6e', 'Còn thu hồ sơ / đơn': '#bdbdbd'}
LOAI_PHIEN = {'ocr': 'OCR hồ sơ', 'ddk': 'OCR đơn ĐKĐĐ', 'phan_loai': 'Bước 1'}


def _chi_che_do_may(dv: DichVu = Depends(dich_vu)):
    if dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_may', CAU_KHO)


router = APIRouter(prefix='/api/tien-do', tags=['tien-do'], dependencies=[Depends(_chi_che_do_may)])


# ------------------------------------------------------------------------------------------------ hàm hiện (tách từ 9_tien_do.py)
def so(n):
    """Số kiểu Việt (dấu chấm ngăn nghìn) — một kiểu số với trang Báo cáo ngày (07 mục 8, câu hỏi 4)."""
    return f'{n:,}'.replace(',', '.') if isinstance(n, int) else str(n)


def ty_le(a, b):
    """'a/b (p %)' làm tròn như Python (13/40 → 32 %); mẫu số 0 → '—' (9_tien_do._ty_le, 07 D.58)."""
    return f'{so(a)}/{so(b)} ({round(100 * a / b)} %)' if b else '—'


def gio(luc, dang='%d/%m/%Y %H:%M'):
    return tien_trinh.gio_may(luc.isoformat(timespec='seconds'), dang) if luc else ''


def thua_b1(t):
    """Ô Thửa Bước 1 của bảng Mọi địa bàn — luôn là chuỗi (07 B.14): '0' khi chưa có; số trần khi log Bước 1 cũ không có phân loại;
    không thì '28.631 — 19.004 có chủ / 9.627 cần quy chủ'."""
    if not t['thua_buoc1']:
        return '0'
    if t['b1_co_chu'] is None:
        return so(t['thua_buoc1'])
    return f'{so(t["thua_buoc1"])} — {so(t["b1_co_chu"])} có chủ / {so(t["b1_can_quy_chu"])} cần quy chủ'


def bieu_do(dong, nhom, loai_cot, thu_tu, theo_trang_thai=True):
    """Dữ liệu một biểu đồ cột chồng: dong = [(nhóm, loại, số)] → {thu_tu (trục phân loại, đúng thứ tự danh sách — không xếp chữ cái),
    loai (thứ tự chồng / chú giải), mau, dong [{nhom, loai, so}]}. Loại theo MAU_TRANG_THAI (trạng thái) hoặc xếp không phân biệt hoa
    thường (thôn — biểu đồ theo kỳ), chỉ giữ loại có trong dữ liệu; màu theo MAU_TRANG_THAI, không có thì xoay vòng MAU_XAM."""
    co = {l for _, l, _ in dong}
    loai = [t for t in (list(MAU_TRANG_THAI) if theo_trang_thai else sorted(co, key=str.casefold)) if t in co]
    return {'truc_nhom': nhom, 'truc_so': loai_cot, 'thu_tu': list(thu_tu), 'loai': loai,
            'mau': [MAU_TRANG_THAI.get(t, MAU_XAM[i % len(MAU_XAM)]) for i, t in enumerate(loai)],
            'dong': [{'nhom': n, 'loai': l, 'so': s} for n, l, s in dong]}


def o_so(kq):
    """Sáu ô số (9_tien_do.py:121-141, 07 D.59): dòng phụ màu đỏ ('do') hoặc xám ('xam'), gợi ý (tooltip) nguyên văn."""
    t, co_so = kq['tong'], bool(kq['so'])
    goi_y_b1 = 'Thửa trong kết quả Bước 1, kể cả thửa UBND'
    if t['b1_co_chu'] is not None:
        goi_y_b1 += (f': {so(t["b1_co_chu"])} có chủ (đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ), {so(t["b1_can_quy_chu"])} cần quy '
                     'chủ (đất ở / nông nghiệp chưa có chủ + UBND + đất khác)')
    goi_y_so = 'Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu)' + (
        f'; sổ {so(t["so_thua"])} thửa, {so(t["don_da_nop"])} đã nộp đơn ĐKĐĐ. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh '
        f'sách phân loại, tính riêng: {so(t["ngoai_so_thua"])} thửa, {so(t["ngoai_da_thu_gcn"])} đã thu GCN' if co_so
        else ' — chưa có sổ theo dõi')
    return [
        {'nhan': 'Thửa Bước 1', 'gia_tri': so(t['thua_buoc1']) if t['thua_buoc1'] else '—',
         'phu': f'còn {so(t["b1_can_quy_chu"])} cần quy chủ' if t['b1_can_quy_chu'] else '', 'mau_phu': 'do', 'goi_y': goi_y_b1},
        {'nhan': 'Hồ sơ quét', 'gia_tri': so(t['ho_so']), 'phu': '', 'mau_phu': '', 'goi_y': 'Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/'},
        {'nhan': 'Đã OCR', 'gia_tri': so(t['da_ocr']), 'phu': f'còn {so(t["ho_so"] - t["da_ocr"])}' if t['ho_so'] > t['da_ocr'] else '',
         'mau_phu': 'do', 'goi_y': 'Hồ sơ đã có kết quả Bước 4 (tong_ket.json của phiên thôn)'},
        {'nhan': 'Dòng đã kiểm', 'gia_tri': f'{so(t["da_kiem"] + t["loai_bo"])}/{so(t["dong"])}',
         'phu': f'còn {so(t["chua_kiem"])}' if t['chua_kiem'] else '', 'mau_phu': 'do',
         'goi_y': 'Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát'},
        {'nhan': 'Báo cáo Bước 5', 'gia_tri': so(t['so_bao_cao']),
         'phu': f'{so(t["da_ban_giao"])} hồ sơ đã bàn giao' if t.get('da_ban_giao') is not None else '', 'mau_phu': 'xam',
         'goi_y': f'Số file báo cáo đã xuất; {t["thon_co_bao_cao"]}/{t["so_thon"]} thôn đã có báo cáo'
                  + (f'. Sổ bàn giao: {so(t["da_ban_giao"])} hồ sơ đã bàn giao, {so(t["cho_ban_giao"])} hồ sơ đã kiểm chờ bàn giao'
                     if t.get('da_ban_giao') is not None else '')},
        {'nhan': 'Đã thu GCN (sổ)', 'gia_tri': so(t['da_thu_gcn'] or 0) if co_so else '—',
         'phu': f'+{so(t["ngoai_da_thu_gcn"])} ngoài phân loại' if co_so and t['ngoai_da_thu_gcn'] else '', 'mau_phu': 'xam',
         'goi_y': goi_y_so},
    ]


def _thanh(nhan, a, b, chu_thich):
    """Một thanh (07 D.60): chữ 'Nhãn: a/b (p %)', thanh kẹp ở 100 % nhưng chữ ghi số thật; mẫu số 0 → None (ô đó để trống, các thanh
    khác không dồn sang — 07 B.10)."""
    if not b:
        return None
    return {'chu': f'{nhan}: {ty_le(a, b)}', 'ty_le': min(1.0, a / b), 'chu_thich': chu_thich}


def thanh(kq):
    t = kq['tong']
    return [_thanh('Quy chủ', t['b1_da_quy_chu'] or 0, t['b1_can_quy_chu'] or 0, 'thửa cần quy chủ đã có tên chủ'),
            _thanh('Hồ sơ đã nộp', (t['da_thu_gcn'] or 0) + (t['don_da_nop'] or 0), t['b1_co_chu'] or 0,
                   'thửa có chủ đã thu GCN hoặc nộp đơn ĐKĐĐ (theo sổ)'),
            _thanh('OCR hồ sơ', t['da_ocr'], t['ho_so'], 'hồ sơ quét đã có kết quả Bước 4'),
            _thanh('Rà soát OCR', t['da_kiem'] + t['loai_bo'], t['dong'], 'dòng rà soát đã kiểm hoặc loại bỏ')] + (
            # thanh thứ năm khi địa bàn đã có sổ bàn giao (14/11/2026): hồ sơ đã bàn giao / (đã bàn giao + đã kiểm chờ bàn giao)
            [_thanh('Bàn giao', t['da_ban_giao'], t['da_ban_giao'] + (t.get('cho_ban_giao') or 0),
                    'hồ sơ đã kiểm đã đánh dấu bàn giao (sổ bàn giao)')] if t.get('da_ban_giao') is not None else [])


def phan_loai(kq):
    """Khối Phân loại Bước 1 (07 D.62): bốn nhóm + Tổng, Chưa quy chủ = cần − đã; biểu đồ A (cột chồng ngang)."""
    pl = kq['phan_loai']
    if not pl:
        return None
    bang = [{'nhom': r['nhom'], 'so_thua': r['so_thua'], 'co_chu': r['co_chu'], 'can_quy_chu': r['can_quy_chu'],
             'da_quy_chu': r['da_quy_chu'], 'chua_quy_chu': r['can_quy_chu'] - r['da_quy_chu']} for r in pl['nhom'] + [{'nhom': 'Tổng', **pl['tong']}]]
    bd = bieu_do([(r['nhom'], tt, n) for r in pl['nhom']
                  for tt, n in (('Có chủ', r['co_chu']), ('Đã quy chủ', r['da_quy_chu']), ('Chưa quy chủ', r['can_quy_chu'] - r['da_quy_chu']))],
                 'Nhóm', 'Thửa', [r['nhom'] for r in pl['nhom']])
    return {'bang': bang, 'bieu_do': bd}


def theo_to(kq):
    """Khối Theo thôn và tờ bản đồ (07 D.63–D.64): một dòng mỗi thôn, dòng (chưa gán thôn) cuối; tờ 2 cấp '1, 3' / '4-6', tờ 3 cấp
    '<xã cũ>: 11, 13'; biểu đồ B. 'thon_cu' (11/11/2026): thôn cũ gộp vào thôn kèm tờ trước quy đổi, mỗi thôn cũ một dòng — theo
    thon.json "thon_cu"; 'co_thon_cu' = địa bàn có khai (SPA chỉ hiện cột khi có)."""
    tt = kq['theo_to']
    if not tt:
        return None
    cu = tt.get('thon_cu') or {}
    bang = [{'thon': r['thon'] or CHUA_GAN, 'so_thua': r['so_thua'], 'con_quy_chu': r['con_quy_chu'], 'da_thu_gcn': r['da_thu_gcn'],
             'da_nop_don': r['da_nop_don'], 'con_ho_so': r['con_ho_so'], 'to_2_cap': config.chuoi_day_to(r['to']),
             'to_3_cap': TD.chuoi_to3(r['to3']), 'thon_cu': TD.chuoi_thon_cu(cu.get(r['thon'], {}))} for r in tt['thon']]
    bd = bieu_do([(r['thon'] or CHUA_GAN, s, n) for r in tt['thon']
                  for s, n in (('Đã thu GCN', r['da_thu_gcn']), ('Đã nộp đơn ĐKĐĐ', r['da_nop_don']),
                               ('Còn thu hồ sơ / đơn', r['con_ho_so']), ('Chưa quy chủ', r['con_quy_chu']))],
                 'Thôn', 'Thửa', [r['thon'] or CHUA_GAN for r in tt['thon']])
    return {'chua_gan_to': not any(r['to'] for r in tt['thon'] if r['thon']), 'co_thon_cu': bool(cu), 'bang': bang, 'bieu_do': bd}


def _bao_cao_gan(bc):
    if not bc:
        return ''
    return gio(bc['luc']) + (' · đạt' if bc['dat'] else ' · chưa đạt' if bc['dat'] is False else '')


def thon(kq):
    """Tab Hồ sơ OCR theo thôn (07 D.66–D.67): bảng 11 cột, hai biểu đồ C, D (chỉ thôn có hồ sơ quét hoặc đã OCR), việc tiếp theo
    (tên thôn là dữ liệu: trả tách riêng, SPA in đậm bằng văn bản — không ghép Markdown, 07 B.4), thôn chưa có hồ sơ quét."""
    ds = kq['thon']
    if not ds:
        return None
    bang = [{'thon': r['thon'], 'ho_so': r['ho_so'], 'da_ocr': r['da_ocr'], 'dong': r['dong'], 'da_kiem': r['da_kiem'], 'loai_bo': r['loai_bo'],
             'chua_kiem': r['chua_kiem'], 'don': f'{r["don"]["ho_so"]} hồ sơ, {r["don"]["chua_kiem"]} dòng chưa kiểm' if r['don'] else '',
             'bao_cao_gan_nhat': _bao_cao_gan(r['bao_cao']), 'ocr_gan_nhat': gio(r['ocr_luc']), 'viec': r['viec'],
             # hai cột sổ bàn giao (14/11/2026) chỉ khi địa bàn đã có sổ — SPA thêm cột khi có khóa
             **({'da_ban_giao': r['da_ban_giao'], 'cho_ban_giao': r['cho_ban_giao']} if r.get('da_ban_giao') is not None else {})}
            for r in ds]
    co_viec = [r for r in ds if r['ho_so'] or r['da_ocr']]
    ten = [r['thon'] for r in co_viec]
    return {
        'bang': bang,
        'bieu_do_ocr': bieu_do([(r['thon'], s, n) for r in co_viec for s, n in (('Đã OCR', r['da_ocr']), ('Chưa OCR', max(0, r['ho_so'] - r['da_ocr'])))],
                               'Thôn', 'Hồ sơ quét', ten) if co_viec else None,
        'bieu_do_ra_soat': bieu_do([(r['thon'], s, n) for r in co_viec
                                    for s, n in (('Đã kiểm', r['da_kiem']), ('Loại bỏ', r['loai_bo']), ('Chưa kiểm', r['chua_kiem']))],
                                   'Thôn', 'Dòng rà soát', ten) if co_viec else None,
        'viec': [{'thon': r['thon'], 'cau': r['viec'] + (f' Đơn ĐKĐĐ: {r["don"]["chua_kiem"]} dòng chưa kiểm.' if r['don'] and r['don']['chua_kiem'] else '')}
                 for r in ds if r['ho_so'] or r['da_ocr'] or r['don']],
        'chua_ho_so': [r['thon'] for r in ds if not (r['ho_so'] or r['da_ocr'] or r['don'])],
    }


def phien(kq):
    """Bảng Các phiên của địa bàn (9_tien_do.py:235-240): loại tiếng Việt, '(đang chạy)' khi thiếu tong_ket.json (07 D.73)."""
    out = []
    for p in kq['phien']:
        b1 = p['loai'] == 'phan_loai'
        out.append({'ma': p['ma'], 'don_vi': p['don_vi'], 'loai': LOAI_PHIEN[p['loai']],
                    'ho_so': (p['phan_loai']['so_thua'] or 0) if b1 else p['ho_so'], 'lan_chay': 1 if b1 else len(p['lan_chay']),
                    'xong_luc': gio(p['phan_loai']['luc'] if b1 else p['ocr_luc']) + (' (đang chạy)' if p['dang_chay'] else ''),
                    'ra_soat': f'{p["ra_soat"][TD.DA_KIEM] + p["ra_soat"][TD.LOAI_BO]}/{p["ra_soat"]["dong"]} đã kiểm' if p['ra_soat'] else '',
                    'bao_cao': f'{len(p["bao_cao"])} lần, gần nhất {gio(p["bao_cao"][-1]["luc"])}' if p['bao_cao'] else ''})
    return out


def dong_dia_ban(kq):
    """Một dòng bảng Mọi địa bàn (9_tien_do._bang_dia_ban, 07 D.68)."""
    t, co_so = kq['tong'], bool(kq['so'])
    return {'ma': kq['dia_ban'], 'ten': kq['ten'], 'thua_buoc1': thua_b1(t), 'ho_so': t['ho_so'], 'da_ocr': t['da_ocr'],
            'dong_da_kiem': ty_le(t['da_kiem'] + t['loai_bo'], t['dong']), 'thon_co_bao_cao': f'{t["thon_co_bao_cao"]}/{t["so_thon"]}',
            'da_thu_gcn': ty_le(t['da_thu_gcn'] or 0, t['so_thua'] or 0) if co_so else 'chưa có sổ',
            'ngoai_phan_loai': f'{so(t["ngoai_so_thua"])} thửa, {so(t["ngoai_da_thu_gcn"])} đã thu GCN' if co_so and t['ngoai_so_thua'] else '',
            'cap_nhat': gio(kq['cap_nhat']) or 'chưa có dữ liệu'}


# ------------------------------------------------------------------------------------------------ tính + nhớ đệm
def tinh(dv, db, lam_moi=''):
    """TD.tinh có nhớ: khóa gốc dữ liệu + địa bàn; dùng lại khi dấu vết mtime không đổi và (không có lam_moi hoặc entry đã tính cho
    đúng lượt bấm lam_moi này). Lỗi để người gọi bắt."""
    khoa = ('tien_do', str(dv.root), db)
    vet = TD.dau_vet(db, dv.root)
    cu = nho_dem.lay(dv, khoa)                   # handler def chạy trong nhóm luồng: truy cập dv.nho qua khóa (nho_dem)
    if cu and cu[0] == vet and (not lam_moi or cu[1] == lam_moi):
        return cu[2]
    kq = TD.tinh(db, dv.root)                    # tính ngoài khóa
    nho_dem.dat(dv, khoa, (vet, lam_moi, kq))
    return kq


def _cau_loi(db, e):
    if not isinstance(e, LOI):
        traceback.print_exc()                    # lỗi lạ: chi tiết ra cửa sổ đen, trang chỉ nhận câu tiếng Việt
    cau = 'file không phải Excel (.xlsx) hoặc bị hỏng' if isinstance(e, zipfile.BadZipFile) else thong_bao.cau_loi(e)
    return f'Không tính được tiến độ của {db}: {cau}'


def _lam_moi(lam_moi: str = Query('', max_length=40)):
    return lam_moi


# ------------------------------------------------------------------------------------------------ tuyến
@router.get('/dia-ban')
def dia_ban(lam_moi: str = Depends(_lam_moi), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Địa bàn đang chọn: tiêu đề, ô số, thanh, tab Quy chủ và tab Hồ sơ OCR. Chưa có kết quả bước nào → co_du_lieu=false kèm câu
    (07 D.53). Tính lỗi → 422 khong_tinh_duoc (SPA hiện tiêu đề "Tiến độ" + bảng mọi địa bàn + cảnh báo, không câu D.53 — 07 D.54)."""
    try:
        kq = tinh(dv, nc.dia_ban, lam_moi)
    except Exception as e:  # noqa: BLE001 — một địa bàn lỗi không thành 500 (07 D.52, D.54)
        raise LoiApi(422, 'khong_tinh_duoc', _cau_loi(nc.dia_ban, e)) from None
    out = {'dia_ban': nc.dia_ban, 'ten': kq['ten'], 'co_du_lieu': kq['co_du_lieu']}
    if not kq['co_du_lieu']:
        return {**out, 'cau': CAU_CHUA_CO_KQ}
    return {**out, 'o_so': o_so(kq), 'thanh': thanh(kq), 'phan_loai': phan_loai(kq), 'theo_to': theo_to(kq), 'thon': thon(kq),
            'phien': phien(kq), 'bao_cao_gom': [{'file': b['file'].name, 'luc': gio(b['luc'])} for b in kq['bao_cao_gom']],
            'canh_bao_ban_giao': kq.get('loi_ban_giao') or ''}


@router.get('/tong-quan')
def tong_quan(lam_moi: str = Depends(_lam_moi), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bảng Mọi địa bàn trong data/ của gốc đang chạy + các địa bàn tính lỗi (mỗi địa bàn bắt lỗi riêng)."""
    dong, loi = [], []
    for db in config.liet_ke_dia_ban(dv.root):
        try:
            dong.append(dong_dia_ban(tinh(dv, db, lam_moi)))
        except Exception as e:  # noqa: BLE001 — lỗi của một địa bàn thành cảnh báo riêng (07 D.52)
            loi.append({'dia_ban': db, 'cau': _cau_loi(db, e)})
    return {'dong': dong, 'loi': loi}


@router.get('/theo-thoi-gian')
def theo_thoi_gian(ky: str = Query('tuan'), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Tab Theo thời gian (07 D.69–D.71): với `ocr` rồi `bao_cao` (bỏ `phan_loai` — người dùng chốt 09/11/2026): biểu đồ E (cột chồng
    dọc theo kỳ, mọi kỳ tới hôm nay kể cả kỳ trống, chồng theo thôn) + F (cộng dồn); mốc chụp: 0 / 1 / từ 2 mốc (biểu đồ G + bảng tăng
    theo kỳ)."""
    if ky not in TD.KY:
        raise LoiApi(422, 'du_lieu_sai', 'Kỳ phải là tuan hoặc thang.', truong='ky')
    try:
        kq = tinh(dv, nc.dia_ban)
    except Exception as e:  # noqa: BLE001 — một địa bàn lỗi không thành 500 (07 D.52, D.54)
        raise LoiApi(422, 'khong_tinh_duoc', _cau_loi(nc.dia_ban, e)) from None
    su_kien = []
    for loai, (nhan, don_vi) in TD.LOAI_SU_KIEN.items():
        if loai == 'phan_loai':
            continue
        g = TD.gom(kq['su_kien'], loai, ky)
        if not g:
            continue
        su_kien.append({'loai': loai, 'nhan': nhan, 'don_vi': don_vi, 'cong_don_cuoi': g['cong_don'][-1][1],
                        'cot': bieu_do([(r['Kỳ'], r['Thôn'], r['Số']) for r in g['bang']], 'Kỳ', f'{nhan} ({don_vi})', g['ky'],
                                       theo_trang_thai=False),
                        'cong_don': {'truc_so': f'Cộng dồn ({don_vi})', 'thu_tu': g['ky'],
                                     'dong': [{'ky': k, 'so': n} for k, n in g['cong_don']]}})
    moc = TD.doc_moc(TD.duong_dan(nc.dia_ban, dv.root))
    out = {'ky': ky, 'su_kien': su_kien, 'so_moc': len(moc), 'cau_mot_moc': '', 'duong': None, 'chu_thich_ky': '', 'cot_ky': [],
           'bang_ky': [], 'loi_moc': ''}
    try:
        _them_moc(out, moc, ky)
    except Exception as e:  # noqa: BLE001 — mốc lạ dạng ("tong" sai kiểu…): biểu đồ sự kiện vẫn hiện, mốc thành cảnh báo
        if not isinstance(e, LOI):
            traceback.print_exc()
        out.update(so_moc=0, cau_mot_moc='', duong=None, chu_thich_ky='', cot_ky=[], bang_ky=[],
                   loi_moc=f'Không đọc được mốc chụp trong thư mục tien_do/ của địa bàn: {thong_bao.cau_loi(e)}')
    return out


def _them_moc(out, moc, ky):
    if len(moc) == 1:
        n, d = moc[0]
        out['cau_mot_moc'] = (f'Mới có một mốc ({n:%d/%m/%Y}): dòng đã kiểm {d["tong"].get("da_kiem", 0)}, đã thu GCN '
                              f'{d["tong"].get("da_thu_gcn") or 0}, hồ sơ đã OCR {d["tong"].get("da_ocr", 0)}. Từ ngày mai mở trang mới có '
                              'đường theo ngày và bảng tăng theo kỳ.')
    elif moc:
        ch = TD.chuoi_moc(moc, ky)
        chi_so = [nh for _, nh in TD.CHI_SO_MOC]
        out['duong'] = {'chi_so': chi_so, 'mau': MAU_XAM[:len(chi_so)],
                        'dong': [{'ngay': r['Ngày'].isoformat(), 'chi_so': nh, 'so': r[nh]} for r in ch['ngay'] for nh in chi_so]}
        out['chu_thich_ky'] = f'Tăng trong {TD.KY[ky].lower()} (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)'
        out['cot_ky'] = [{'khoa': 'ky', 'nhan': 'Kỳ'}, *({'khoa': k, 'nhan': nh, 'so': True} for k, nh in TD.CHI_SO_MOC)]
        out['bang_ky'] = [{'ky': r['Kỳ'], **{k: r[nh] for k, nh in TD.CHI_SO_MOC}} for r in ch['ky']]


@router.post('/moc')
def moc(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Chụp mốc hôm nay cho MỌI địa bàn có dữ liệu (07 B.16c) — địa bàn trống không sinh thư mục tien_do/ (07 D.26); địa bàn tính lỗi bỏ
    qua; lỗi ghi (ổ chỉ đọc) bỏ qua — chup_moc trả None (07 D.28). Cùng ngày ghi đè. Khóa theo gốc dữ liệu: hai tab không ghi chồng."""
    da_chup = []
    with dv.khoa.giu(f'tien_do:moc:{dv.root}', cho=60):
        for db in config.liet_ke_dia_ban(dv.root):
            try:
                kq = tinh(dv, db)
            except Exception:  # noqa: BLE001 — địa bàn tính lỗi: bỏ qua khi chụp mốc
                continue
            if kq['co_du_lieu'] and TD.chup_moc(kq, dv.root, date.today()):
                da_chup.append(db)
    return {'da_chup': da_chup}
