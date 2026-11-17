"""Trang Tiến độ: đổi kết quả của core/tien_do.tinh() sang khuôn JSON đã sẵn để hiện — chuỗi ô số / thanh / bảng, giờ, phần trăm làm
tròn như Python, dữ liệu biểu đồ đã xếp thứ tự và tô màu (đen – trắng – xám); trình duyệt không tính lại gì. Tách khỏi
ui/api/routers/tien_do.py ngày 17/11/2026 để HAI máy chủ trả cùng một khuôn: máy chủ giao diện trên máy (ui/api/routers/tien_do.py — số
tính từ file dưới data/) và máy chủ trung tâm cho bản web (trung_tam/routers/tien_do.py — số tính từ CSDL). Không import gì của FastAPI
hay của máy chủ giao diện.
"""

import config
from core import tien_do as TD
from core import tien_trinh

CAU_CHUA_CO_KQ = ('Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay '
                  'lại.')
CHUA_GAN = '(chưa gán thôn)'
# Màu biểu đồ theo giao diện đen / trắng / xám (như 9_tien_do.py): thứ tự khóa của MAU_TRANG_THAI là thứ tự chồng / chú giải
MAU_XAM = ['#0d0d0d', '#6e6e6e', '#a3a3a3', '#cfcfcf', '#3d3d3d', '#8f8f8f', '#bdbdbd', '#e0e0e0', '#555555']
MAU_TRANG_THAI = {'Đã kiểm': '#0d0d0d', 'Loại bỏ': '#a3a3a3', 'Chưa kiểm': '#e0e0e0', 'Đã OCR': '#0d0d0d', 'Chưa OCR': '#e0e0e0',
                  'Có chủ': '#0d0d0d', 'Đã quy chủ': '#6e6e6e', 'Chưa quy chủ': '#e0e0e0',
                  'Đã thu GCN': '#0d0d0d', 'Đã nộp đơn ĐKĐĐ': '#6e6e6e', 'Còn thu hồ sơ / đơn': '#bdbdbd'}
LOAI_PHIEN = {'ocr': 'OCR hồ sơ', 'ddk': 'OCR đơn ĐKĐĐ', 'phan_loai': 'Bước 1'}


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


def theo_thoi_gian(kq, ky, so_moc=0, den=None):
    """Thân trả lời của tab Theo thời gian, phần SỰ KIỆN (07 D.69–D.70): với `ocr` rồi `bao_cao` (bỏ `phan_loai` — người dùng chốt
    09/11/2026): biểu đồ E (cột chồng dọc theo kỳ, mọi kỳ tới `den` — mặc định hôm nay — kể cả kỳ trống, chồng theo thôn) + F (cộng dồn).
    Phần mốc chụp để trống — người gọi điền bằng them_moc (mốc lạ dạng thì bắt lỗi ở đó, biểu đồ sự kiện vẫn hiện)."""
    su_kien = []
    for loai, (nhan, don_vi) in TD.LOAI_SU_KIEN.items():
        if loai == 'phan_loai':
            continue
        g = TD.gom(kq['su_kien'], loai, ky, den)
        if not g:
            continue
        su_kien.append({'loai': loai, 'nhan': nhan, 'don_vi': don_vi, 'cong_don_cuoi': g['cong_don'][-1][1],
                        'cot': bieu_do([(r['Kỳ'], r['Thôn'], r['Số']) for r in g['bang']], 'Kỳ', f'{nhan} ({don_vi})', g['ky'],
                                       theo_trang_thai=False),
                        'cong_don': {'truc_so': f'Cộng dồn ({don_vi})', 'thu_tu': g['ky'],
                                     'dong': [{'ky': k, 'so': n} for k, n in g['cong_don']]}})
    return {'ky': ky, 'su_kien': su_kien, 'so_moc': so_moc, 'cau_mot_moc': '', 'duong': None, 'chu_thich_ky': '', 'cot_ky': [],
            'bang_ky': [], 'loi_moc': ''}


def them_moc(out, moc, ky):
    """Điền phần mốc chụp vào thân của theo_thoi_gian (07 D.71): moc = [(date, {'tong': {…}})] theo ngày (TD.doc_moc); một mốc → câu
    tóm tắt, từ hai mốc → biểu đồ G (đường theo ngày) + bảng tăng theo kỳ."""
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


# ---------------------------------------------------------------------------------------------- tab Báo cáo ngày
COT_SO_BAO_CAO = ('tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don', 'giao_gcn', 'giao_don')
MA_NGOAI = 'ngoai'                       # dòng Chưa khớp danh sách phân khai của sheet thôn (scripts/bao_cao_ngay.MA_NGOAI)


def bao_cao_ngay(nd):
    """Nội dung file BÁO CÁO CÔNG VIỆC (scripts/bao_cao_ngay.doc_noi_dung) → khuôn của tab Báo cáo ngày, các ô công thức tính lại ở đây
    như trong file (openpyxl không tính công thức): 'tong_hop' mỗi thôn một dòng + 'tong_cong'; 'thon' mỗi thôn sáu dòng loại đất + dòng
    tổng. Số là số nguyên (None = ô nhập tay còn trống), ngày dd/mm/yyyy. 'tong_phan_khai' của thôn = cộng Tổng phải làm sáu dòng loại
    đất (17/11/2026: tự tính từ danh sách phân loại theo thôn — Phân khai 2026 / 2027 nhập tay không còn cộng vào); 'ghi_chu' = dòng
    ghi chú cách tính dưới bảng TỔNG HỢP; 'bang_phu' = hai sheet tờ bản đồ thôn cũ / quy đổi tờ dạng bảng [{'ten' (tên sheet, chữ
    thường), 'chu_thich', 'cot' [{'khoa', 'nhan'}], 'dong' [{khóa: chữ}]}] (bảng của trang tự có cột STT).
    17/11/2026 — dòng 'ngoai' (Chưa khớp danh sách phân khai) của thôn tách riêng: ở 'tong_hop' / 'tong_cong' các số triển khai và đã bàn
    giao là phần TRONG danh sách, phần ngoài nằm ở khóa 'ngoai' {thu_gcn, …, giao_don}; 'con' (còn phải làm) = Tổng phân khai − đã bàn
    giao trong danh sách; dòng 'ngoai' của bảng thôn có 'con' None, dòng tổng của bảng thôn cộng cả dòng đó trừ 'con'.
    18/11/2026 — 'tong_cong': 'tong_phan_khai' = số thửa KHÔNG TRÙNG ghi ở dòng TỔNG CỘNG của file (nd['tong_phan_khai']; file chưa có
    số đó thì cộng các thôn), 'con' = số ấy − đã bàn giao trong danh sách — nên có thể nhỏ hơn tổng cột của các thôn."""
    def cong(dong):
        return {k: sum(d[k] or 0 for d in dong) for k in COT_SO_BAO_CAO}
    trien_khai = COT_SO_BAO_CAO[1:]
    tong_hop, thon = [], []
    for i, t in enumerate(nd['thon'], 1):
        pk26, pk27 = t['phan_khai']
        c, trong = cong(t['dong']), cong([d for d in t['dong'] if d['ma'] != MA_NGOAI])
        dong = [{**d, 'con': None if d['ma'] == MA_NGOAI else d['tong'] - (d['giao_gcn'] or 0) - (d['giao_don'] or 0),
                 'ngay': d['ngay'].strftime('%d/%m/%Y') if d['ngay'] else ''} for d in t['dong']]
        con = trong['tong'] - trong['giao_gcn'] - trong['giao_don']
        thon.append({'thon': t['thon'], 'phan_khai_2026': pk26, 'phan_khai_2027': pk27, 'dong': dong, 'tong': {**c, 'con': con}})
        tong_hop.append({'stt': i, 'thon': t['thon'], 'phan_khai_2026': pk26, 'phan_khai_2027': pk27, 'tong_phan_khai': trong['tong'],
                         **{k: trong[k] for k in trien_khai}, 'ngoai': {k: c[k] - trong[k] for k in trien_khai}, 'con': con})
    co = [r for r in tong_hop if r['phan_khai_2026'] is not None or r['phan_khai_2027'] is not None]
    tong_cong = {'phan_khai_2026': sum(r['phan_khai_2026'] or 0 for r in co) if co else None,
                 'phan_khai_2027': sum(r['phan_khai_2027'] or 0 for r in co) if co else None,
                 **{k: sum(r[k] for r in tong_hop) for k in ('tong_phan_khai', *trien_khai)},
                 'ngoai': {k: sum(r['ngoai'][k] for r in tong_hop) for k in trien_khai}}
    if nd.get('tong_phan_khai') is not None:     # dòng TỔNG CỘNG của file ghi số thửa không trùng (thửa ở tờ chung tính cho nhiều thôn)
        tong_cong['tong_phan_khai'] = nd['tong_phan_khai']
    tong_cong['con'] = tong_cong['tong_phan_khai'] - tong_cong['giao_gcn'] - tong_cong['giao_don']
    bang_phu = [{'ten': b['ten'].capitalize(), 'chu_thich': b['chu_thich'], 'cot': [{'khoa': f'c{j}', 'nhan': n} for j, n in enumerate(b['cot'])],
                 'dong': [{f'c{j}': v for j, v in enumerate(d)} for d in b['dong']]} for b in nd.get('bang_phu') or []]
    return {'ky': nd['ky'], 'tong_hop': tong_hop, 'tong_cong': tong_cong, 'thon': thon, 'ghi_chu': nd.get('ghi_chu') or '',
            'bang_phu': bang_phu, 'chua_cap_nhat': not any(d['tong'] for t in nd['thon'] for d in t['dong'])}


def tom_tat_bao_cao_ngay(tt):
    """bao_cao_ngay.json của lần cập nhật gần nhất → phần 'tom_tat' của trạng thái tab Báo cáo ngày. LibreOffice không chạy được (engine
    None) không phải "công thức lỗi" (07 B.19): tách thành cảnh báo riêng."""
    tinh_lai = tt.get('tinh_lai') or {}
    loi_ct = list(tinh_lai.get('loi') or [])[:5]
    return {'luc': tien_trinh.gio_may(tt.get('luc')), 'ngay': tien_trinh.gio_may(tt.get('ngay'), '%d/%m/%Y'),
            'may': tt.get('may', ''), 'email': tt.get('email', ''),
            'bo_qua': list(tt.get('bo_qua') or []), 'canh_bao': list(tt.get('canh_bao') or []),
            'cong_thuc_loi': loi_ct if tinh_lai.get('engine') else [], 'khong_tinh_thu': loi_ct if not tinh_lai.get('engine') else []}


def dong_dia_ban(kq):
    """Một dòng bảng Mọi địa bàn (9_tien_do._bang_dia_ban, 07 D.68)."""
    t, co_so = kq['tong'], bool(kq['so'])
    return {'ma': kq['dia_ban'], 'ten': kq['ten'], 'thua_buoc1': thua_b1(t), 'ho_so': t['ho_so'], 'da_ocr': t['da_ocr'],
            'dong_da_kiem': ty_le(t['da_kiem'] + t['loai_bo'], t['dong']), 'thon_co_bao_cao': f'{t["thon_co_bao_cao"]}/{t["so_thon"]}',
            'da_thu_gcn': ty_le(t['da_thu_gcn'] or 0, t['so_thua'] or 0) if co_so else 'chưa có sổ',
            'ngoai_phan_loai': f'{so(t["ngoai_so_thua"])} thửa, {so(t["ngoai_da_thu_gcn"])} đã thu GCN' if co_so and t['ngoai_so_thua'] else '',
            'cap_nhat': gio(kq['cap_nhat']) or 'chưa có dữ liệu'}


def than_dia_ban(kq, dia_ban):
    """Thân trả lời của tuyến "địa bàn đang chọn" (GET /api/tien-do/dia-ban của máy, GET /api/v1/dia-ban/{id}/tien-do của máy chủ trung
    tâm): tiêu đề, ô số, thanh, tab Quy chủ và tab Hồ sơ OCR; chưa có kết quả bước nào → co_du_lieu=false kèm câu (07 D.53)."""
    out = {'dia_ban': dia_ban, 'ten': kq['ten'], 'co_du_lieu': kq['co_du_lieu']}
    if not kq['co_du_lieu']:
        return {**out, 'cau': CAU_CHUA_CO_KQ}
    return {**out, 'o_so': o_so(kq), 'thanh': thanh(kq), 'phan_loai': phan_loai(kq), 'theo_to': theo_to(kq), 'thon': thon(kq),
            'phien': phien(kq), 'bao_cao_gom': [{'file': b['file'].name, 'luc': gio(b['luc'])} for b in kq['bao_cao_gom']],
            'canh_bao_ban_giao': kq.get('loi_ban_giao') or ''}
