"""Trang Tiến độ: đổi kết quả của core/tien_do.compute_progress() sang khuôn JSON đã sẵn để hiện — chuỗi ô số / thanh / bảng, giờ, phần trăm làm
tròn như Python, dữ liệu biểu đồ đã xếp thứ tự và tô màu (đen – trắng – xám); trình duyệt không tính lại gì. Tách khỏi
ui/api/routers/tien_do.py ngày 17/11/2026 để HAI máy chủ trả cùng một khuôn: máy chủ giao diện trên máy (ui/api/routers/tien_do.py — số
tính từ file dưới data/) và máy chủ trung tâm cho bản web (trung_tam/routers/tien_do.py — số tính từ CSDL). Không import gì của FastAPI
hay của máy chủ giao diện.
"""

import config
from core import tien_do as TD
from core import tien_trinh

NO_RESULTS_MESSAGE = ('Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay '
                  'lại.')
UNASSIGNED_HAMLET = '(chưa gán thôn)'
# Màu biểu đồ theo giao diện đen / trắng / xám (như 9_tien_do.py): thứ tự khóa của MAU_TRANG_THAI là thứ tự chồng / chú giải
GRAY_PALETTE = ['#0d0d0d', '#6e6e6e', '#a3a3a3', '#cfcfcf', '#3d3d3d', '#8f8f8f', '#bdbdbd', '#e0e0e0', '#555555']
STATUS_COLORS = {'Đã kiểm': '#0d0d0d', 'Loại bỏ': '#a3a3a3', 'Chưa kiểm': '#e0e0e0', 'Đã OCR': '#0d0d0d', 'Chưa OCR': '#e0e0e0',
                  'Có chủ': '#0d0d0d', 'Đã quy chủ': '#6e6e6e', 'Chưa quy chủ': '#e0e0e0',
                  'Đã thu GCN': '#0d0d0d', 'Đã nộp đơn ĐKĐĐ': '#6e6e6e', 'Còn thu hồ sơ / đơn': '#bdbdbd'}
SESSION_KIND_LABELS = {'ocr': 'OCR hồ sơ', 'ddk': 'OCR đơn ĐKĐĐ', 'phan_loai': 'Bước 1'}


def format_number(value):
    """Số kiểu Việt (dấu chấm ngăn nghìn) — một kiểu số với trang Báo cáo ngày (07 mục 8, câu hỏi 4)."""
    return f'{value:,}'.replace(',', '.') if isinstance(value, int) else str(value)


def ratio_text(done, total):
    """'a/b (p %)' làm tròn như Python (13/40 → 32 %); mẫu số 0 → '—' (9_tien_do._ty_le, 07 D.58)."""
    return f'{format_number(done)}/{format_number(total)} ({round(100 * done / total)} %)' if total else '—'


def format_time(moment, fmt='%d/%m/%Y %H:%M'):
    return tien_trinh.format_local_time(moment.isoformat(timespec='seconds'), fmt) if moment else ''


def step1_parcel_text(totals):
    """Ô Thửa Bước 1 của bảng Mọi địa bàn — luôn là chuỗi (07 B.14): '0' khi chưa có; số trần khi log Bước 1 cũ không có phân loại;
    không thì '28.631 — 19.004 có chủ / 9.627 cần quy chủ'."""
    if not totals['thua_buoc1']:
        return '0'
    if totals['b1_co_chu'] is None:
        return format_number(totals['thua_buoc1'])
    return f'{format_number(totals["thua_buoc1"])} — {format_number(totals["b1_co_chu"])} có chủ / {format_number(totals["b1_can_quy_chu"])} cần quy chủ'


def chart_data(rows, group_axis, value_axis, order, by_status=True):
    """Dữ liệu một biểu đồ cột chồng: rows = [(nhóm, loại, số)] → {thu_tu (trục phân loại, đúng thứ tự danh sách — không xếp chữ cái),
    loai (thứ tự chồng / chú giải), mau, dong [{nhom, loai, so}]}. Loại theo MAU_TRANG_THAI (trạng thái) hoặc xếp không phân biệt hoa
    thường (thôn — biểu đồ theo kỳ), chỉ giữ loại có trong dữ liệu; màu theo MAU_TRANG_THAI, không có thì xoay vòng MAU_XAM."""
    present = {kind_name for _, kind_name, _ in rows}
    kinds = [kind for kind in (list(STATUS_COLORS) if by_status else sorted(present, key=str.casefold)) if kind in present]
    return {'truc_nhom': group_axis, 'truc_so': value_axis, 'thu_tu': list(order), 'loai': kinds,
            'mau': [STATUS_COLORS.get(kind, GRAY_PALETTE[index % len(GRAY_PALETTE)]) for index, kind in enumerate(kinds)],
            'dong': [{'nhom': group_name, 'loai': kind_name, 'so': value_count} for group_name, kind_name, value_count in rows]}


def stat_tiles(progress):
    """Sáu ô số (9_tien_do.py:121-141, 07 D.59): dòng phụ màu đỏ ('do') hoặc xám ('xam'), gợi ý (tooltip) nguyên văn."""
    totals, has_register = progress['tong'], bool(progress['so'])
    step1_hint = 'Thửa trong kết quả Bước 1, kể cả thửa UBND'
    if totals['b1_co_chu'] is not None:
        step1_hint += (f': {format_number(totals["b1_co_chu"])} có chủ (đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ), {format_number(totals["b1_can_quy_chu"])} cần quy '
                     'chủ (đất ở / nông nghiệp chưa có chủ + UBND + đất khác)')
    register_hint = 'Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu)' + (
        f'; sổ {format_number(totals["so_thua"])} thửa, {format_number(totals["don_da_nop"])} đã nộp đơn ĐKĐĐ. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh '
        f'sách phân loại, tính riêng: {format_number(totals["ngoai_so_thua"])} thửa, {format_number(totals["ngoai_da_thu_gcn"])} đã thu GCN' if has_register
        else ' — chưa có sổ theo dõi')
    return [
        {'nhan': 'Thửa Bước 1', 'gia_tri': format_number(totals['thua_buoc1']) if totals['thua_buoc1'] else '—',
         'phu': f'còn {format_number(totals["b1_can_quy_chu"])} cần quy chủ' if totals['b1_can_quy_chu'] else '', 'mau_phu': 'do', 'goi_y': step1_hint},
        {'nhan': 'Hồ sơ quét', 'gia_tri': format_number(totals['ho_so']), 'phu': '', 'mau_phu': '', 'goi_y': 'Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/'},
        {'nhan': 'Đã OCR', 'gia_tri': format_number(totals['da_ocr']), 'phu': f'còn {format_number(totals["ho_so"] - totals["da_ocr"])}' if totals['ho_so'] > totals['da_ocr'] else '',
         'mau_phu': 'do', 'goi_y': 'Hồ sơ đã có kết quả Bước 4 (tong_ket.json của phiên thôn)'},
        {'nhan': 'Dòng đã kiểm', 'gia_tri': f'{format_number(totals["da_kiem"] + totals["loai_bo"])}/{format_number(totals["dong"])}',
         'phu': f'còn {format_number(totals["chua_kiem"])}' if totals['chua_kiem'] else '', 'mau_phu': 'do',
         'goi_y': 'Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát'},
        {'nhan': 'Báo cáo Bước 5', 'gia_tri': format_number(totals['so_bao_cao']),
         'phu': f'{format_number(totals["da_ban_giao"])} hồ sơ đã bàn giao' if totals.get('da_ban_giao') is not None else '', 'mau_phu': 'xam',
         'goi_y': f'Số file báo cáo đã xuất; {totals["thon_co_bao_cao"]}/{totals["so_thon"]} thôn đã có báo cáo'
                  + (f'. Sổ bàn giao: {format_number(totals["da_ban_giao"])} hồ sơ đã bàn giao, {format_number(totals["cho_ban_giao"])} hồ sơ đã kiểm chờ bàn giao'
                     if totals.get('da_ban_giao') is not None else '')},
        {'nhan': 'Đã thu GCN (sổ)', 'gia_tri': format_number(totals['da_thu_gcn'] or 0) if has_register else '—',
         'phu': f'+{format_number(totals["ngoai_da_thu_gcn"])} ngoài phân loại' if has_register and totals['ngoai_da_thu_gcn'] else '', 'mau_phu': 'xam',
         'goi_y': register_hint},
    ]


def _bar(label, done, total, note):
    """Một thanh (07 D.60): chữ 'Nhãn: a/b (p %)', thanh kẹp ở 100 % nhưng chữ ghi số thật; mẫu số 0 → None (ô đó để trống, các thanh
    khác không dồn sang — 07 B.10)."""
    if not total:
        return None
    return {'chu': f'{label}: {ratio_text(done, total)}', 'ty_le': min(1.0, done / total), 'chu_thich': note}


def progress_bars(progress):
    totals = progress['tong']
    return [_bar('Quy chủ', totals['b1_da_quy_chu'] or 0, totals['b1_can_quy_chu'] or 0, 'thửa cần quy chủ đã có tên chủ'),
            _bar('Hồ sơ đã nộp', (totals['da_thu_gcn'] or 0) + (totals['don_da_nop'] or 0), totals['b1_co_chu'] or 0,
                   'thửa có chủ đã thu GCN hoặc nộp đơn ĐKĐĐ (theo sổ)'),
            _bar('OCR hồ sơ', totals['da_ocr'], totals['ho_so'], 'hồ sơ quét đã có kết quả Bước 4'),
            _bar('Rà soát OCR', totals['da_kiem'] + totals['loai_bo'], totals['dong'], 'dòng rà soát đã kiểm hoặc loại bỏ')] + (
            # thanh thứ năm khi địa bàn đã có sổ bàn giao (14/11/2026): hồ sơ đã bàn giao / (đã bàn giao + đã kiểm chờ bàn giao)
            [_bar('Bàn giao', totals['da_ban_giao'], totals['da_ban_giao'] + (totals.get('cho_ban_giao') or 0),
                    'hồ sơ đã kiểm đã đánh dấu bàn giao (sổ bàn giao)')] if totals.get('da_ban_giao') is not None else [])


def classification_block(progress):
    """Khối Phân loại Bước 1 (07 D.62): bốn nhóm + Tổng, Chưa quy chủ = cần − đã; biểu đồ A (cột chồng ngang)."""
    classification = progress['phan_loai']
    if not classification:
        return None
    table = [{'nhom': row['nhom'], 'so_thua': row['so_thua'], 'co_chu': row['co_chu'], 'can_quy_chu': row['can_quy_chu'],
             'da_quy_chu': row['da_quy_chu'], 'chua_quy_chu': row['can_quy_chu'] - row['da_quy_chu']} for row in classification['nhom'] + [{'nhom': 'Tổng', **classification['tong']}]]
    chart = chart_data([(row['nhom'], by_sheet, count) for row in classification['nhom']
                  for by_sheet, count in (('Có chủ', row['co_chu']), ('Đã quy chủ', row['da_quy_chu']), ('Chưa quy chủ', row['can_quy_chu'] - row['da_quy_chu']))],
                 'Nhóm', 'Thửa', [row['nhom'] for row in classification['nhom']])
    return {'bang': table, 'bieu_do': chart}


def by_hamlet_sheet(progress):
    """Khối Theo thôn và tờ bản đồ (07 D.63–D.64): một dòng mỗi thôn, dòng (chưa gán thôn) cuối; tờ 2 cấp '1, 3' / '4-6', tờ 3 cấp
    '<xã cũ>: 11, 13'; biểu đồ B. 'old_village' (11/11/2026): thôn cũ gộp vào thôn kèm tờ trước quy đổi, mỗi thôn cũ một dòng — theo
    thon.json "old_village"; 'co_thon_cu' = địa bàn có khai (SPA chỉ hiện cột khi có)."""
    by_sheet = progress['theo_to']
    if not by_sheet:
        return None
    old_hamlets = by_sheet.get('thon_cu') or {}
    table = [{'thon': row['thon'] or UNASSIGNED_HAMLET, 'so_thua': row['so_thua'], 'con_quy_chu': row['con_quy_chu'], 'da_thu_gcn': row['da_thu_gcn'],
             'da_nop_don': row['da_nop_don'], 'con_ho_so': row['con_ho_so'], 'to_2_cap': config.sheet_range_string(row['to']),
             'to_3_cap': TD.sheet3_text(row['to3']), 'thon_cu': TD.old_hamlets_text(old_hamlets.get(row['thon'], {}))} for row in by_sheet['thon']]
    chart = chart_data([(row['thon'] or UNASSIGNED_HAMLET, status, count) for row in by_sheet['thon']
                  for status, count in (('Đã thu GCN', row['da_thu_gcn']), ('Đã nộp đơn ĐKĐĐ', row['da_nop_don']),
                               ('Còn thu hồ sơ / đơn', row['con_ho_so']), ('Chưa quy chủ', row['con_quy_chu']))],
                 'Thôn', 'Thửa', [row['thon'] or UNASSIGNED_HAMLET for row in by_sheet['thon']])
    return {'chua_gan_to': not any(row['to'] for row in by_sheet['thon'] if row['thon']), 'co_thon_cu': bool(old_hamlets), 'bang': table, 'bieu_do': chart}


def _latest_report(report):
    if not report:
        return ''
    return format_time(report['luc']) + (' · đạt' if report['dat'] else ' · chưa đạt' if report['dat'] is False else '')


def hamlet_block(progress):
    """Tab Hồ sơ OCR theo thôn (07 D.66–D.67): bảng 11 cột, hai biểu đồ C, D (chỉ thôn có hồ sơ quét hoặc đã OCR), việc tiếp theo
    (tên thôn là dữ liệu: trả tách riêng, SPA in đậm bằng văn bản — không ghép Markdown, 07 B.4), thôn chưa có hồ sơ quét."""
    hamlets = progress['thon']
    if not hamlets:
        return None
    table = [{'thon': row['thon'], 'ho_so': row['ho_so'], 'da_ocr': row['da_ocr'], 'dong': row['dong'], 'da_kiem': row['da_kiem'], 'loai_bo': row['loai_bo'],
             'chua_kiem': row['chua_kiem'], 'don': f'{row["don"]["ho_so"]} hồ sơ, {row["don"]["chua_kiem"]} dòng chưa kiểm' if row['don'] else '',
             'bao_cao_gan_nhat': _latest_report(row['bao_cao']), 'ocr_gan_nhat': format_time(row['ocr_luc']), 'viec': row['viec'],
             # hai cột sổ bàn giao (14/11/2026) chỉ khi địa bàn đã có sổ — SPA thêm cột khi có khóa
             **({'da_ban_giao': row['da_ban_giao'], 'cho_ban_giao': row['cho_ban_giao']} if row.get('da_ban_giao') is not None else {})}
            for row in hamlets]
    with_work = [row for row in hamlets if row['ho_so'] or row['da_ocr']]
    names = [row['thon'] for row in with_work]
    return {
        'bang': table,
        'bieu_do_ocr': chart_data([(row['thon'], status, count) for row in with_work for status, count in (('Đã OCR', row['da_ocr']), ('Chưa OCR', max(0, row['ho_so'] - row['da_ocr'])))],
                               'Thôn', 'Hồ sơ quét', names) if with_work else None,
        'bieu_do_ra_soat': chart_data([(row['thon'], status, count) for row in with_work
                                    for status, count in (('Đã kiểm', row['da_kiem']), ('Loại bỏ', row['loai_bo']), ('Chưa kiểm', row['chua_kiem']))],
                                   'Thôn', 'Dòng rà soát', names) if with_work else None,
        'viec': [{'thon': row['thon'], 'cau': row['viec'] + (f' Đơn ĐKĐĐ: {row["don"]["chua_kiem"]} dòng chưa kiểm.' if row['don'] and row['don']['chua_kiem'] else '')}
                 for row in hamlets if row['ho_so'] or row['da_ocr'] or row['don']],
        'chua_ho_so': [row['thon'] for row in hamlets if not (row['ho_so'] or row['da_ocr'] or row['don'])],
    }


def session_rows(progress):
    """Bảng Các phiên của địa bàn (9_tien_do.py:235-240): loại tiếng Việt, '(đang chạy)' khi thiếu tong_ket.json (07 D.73)."""
    result = []
    for session in progress['phien']:
        is_step1 = session['loai'] == 'phan_loai'
        result.append({'ma': session['ma'], 'don_vi': session['don_vi'], 'loai': SESSION_KIND_LABELS[session['loai']],
                    'ho_so': (session['phan_loai']['so_thua'] or 0) if is_step1 else session['ho_so'], 'lan_chay': 1 if is_step1 else len(session['lan_chay']),
                    'xong_luc': format_time(session['phan_loai']['luc'] if is_step1 else session['ocr_luc']) + (' (đang chạy)' if session['dang_chay'] else ''),
                    'ra_soat': f'{session["ra_soat"][TD.CHECKED] + session["ra_soat"][TD.EXCLUDED]}/{session["ra_soat"]["dong"]} đã kiểm' if session['ra_soat'] else '',
                    'bao_cao': f'{len(session["bao_cao"])} lần, gần nhất {format_time(session["bao_cao"][-1]["luc"])}' if session['bao_cao'] else ''})
    return result


def by_period(progress, period, snapshot_count=0, until=None):
    """Thân trả lời của tab Theo thời gian, phần SỰ KIỆN (07 D.69–D.70): với `ocr` rồi `bao_cao` (bỏ `phan_loai` — người dùng chốt
    09/11/2026): biểu đồ E (cột chồng dọc theo kỳ, mọi kỳ tới `until` — mặc định hôm nay — kể cả kỳ trống, chồng theo thôn) + F (cộng dồn).
    Phần mốc chụp để trống — người gọi điền bằng them_moc (mốc lạ dạng thì bắt lỗi ở đó, biểu đồ sự kiện vẫn hiện)."""
    events = []
    for kind, (label, unit) in TD.EVENT_KINDS.items():
        if kind == 'phan_loai':
            continue
        grouped = TD.group_events(progress['su_kien'], kind, period, until)
        if not grouped:
            continue
        events.append({'loai': kind, 'nhan': label, 'don_vi': unit, 'cong_don_cuoi': grouped['cong_don'][-1][1],
                        'cot': chart_data([(row['Kỳ'], row['Thôn'], row['Số']) for row in grouped['bang']], 'Kỳ', f'{label} ({unit})', grouped['ky'],
                                       by_status=False),
                        'cong_don': {'truc_so': f'Cộng dồn ({unit})', 'thu_tu': grouped['ky'],
                                     'dong': [{'ky': key, 'so': snapshot_date} for key, snapshot_date in grouped['cong_don']]}})
    return {'ky': period, 'su_kien': events, 'so_moc': snapshot_count, 'cau_mot_moc': '', 'duong': None, 'chu_thich_ky': '', 'cot_ky': [],
            'bang_ky': [], 'loi_moc': ''}


def add_snapshots(body, snapshots, period):
    """Điền phần mốc chụp vào thân của theo_thoi_gian (07 D.71): snapshots = [(date, {'tong': {…}})] theo ngày (TD.read_snapshots); một mốc → câu
    tóm tắt, từ hai mốc → biểu đồ G (đường theo ngày) + bảng tăng theo kỳ."""
    if len(snapshots) == 1:
        snapshot_date, snapshot_data = snapshots[0]
        body['cau_mot_moc'] = (f'Mới có một mốc ({snapshot_date:%d/%m/%Y}): dòng đã kiểm {snapshot_data["tong"].get("da_kiem", 0)}, đã thu GCN '
                              f'{snapshot_data["tong"].get("da_thu_gcn") or 0}, hồ sơ đã OCR {snapshot_data["tong"].get("da_ocr", 0)}. Từ ngày mai mở trang mới có '
                              'đường theo ngày và bảng tăng theo kỳ.')
    elif snapshots:
        series = TD.snapshot_series(snapshots, period)
        metrics = [label for _, label in TD.SNAPSHOT_METRICS]
        body['duong'] = {'chi_so': metrics, 'mau': GRAY_PALETTE[:len(metrics)],
                        'dong': [{'ngay': row['Ngày'].isoformat(), 'chi_so': label, 'so': row[label]} for row in series['ngay'] for label in metrics]}
        body['chu_thich_ky'] = f'Tăng trong {TD.PERIOD_LABELS[period].lower()} (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)'
        body['cot_ky'] = [{'khoa': 'ky', 'nhan': 'Kỳ'}, *({'khoa': key, 'nhan': label, 'so': True} for key, label in TD.SNAPSHOT_METRICS)]
        body['bang_ky'] = [{'ky': row['Kỳ'], **{key: row[label] for key, label in TD.SNAPSHOT_METRICS}} for row in series['ky']]


# ---------------------------------------------------------------------------------------------- tab Báo cáo ngày
DAILY_REPORT_COUNT_COLUMNS = ('tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don', 'giao_gcn', 'giao_don')
OUTSIDE_CODE = 'ngoai'                       # dòng Chưa khớp danh sách phân khai của sheet thôn (scripts/bao_cao_ngay.CODE_OUTSIDE)


def daily_report(content):
    """Nội dung file BÁO CÁO CÔNG VIỆC (scripts/bao_cao_ngay.read_content) → khuôn của tab Báo cáo ngày, các ô công thức tính lại ở đây
    như trong file (openpyxl không tính công thức): 'tong_hop' mỗi thôn một dòng + 'tong_cong'; 'thon' mỗi thôn sáu dòng loại đất + dòng
    tổng. Số là số nguyên (None = ô nhập tay còn trống), ngày dd/mm/yyyy. 'tong_phan_khai' của thôn = cộng Tổng phải làm sáu dòng loại
    đất (17/11/2026: tự tính từ danh sách phân loại theo thôn — Phân khai 2026 / 2027 nhập tay không còn cộng vào); 'ghi_chu' = dòng
    ghi chú cách tính dưới bảng TỔNG HỢP; 'bang_phu' = hai sheet tờ bản đồ thôn cũ / quy đổi tờ dạng bảng [{'ten' (tên sheet, chữ
    thường), 'chu_thich', 'cot' [{'khoa', 'nhan'}], 'dong' [{khóa: chữ}]}] (bảng của trang tự có cột STT).
    17/11/2026 — dòng 'ngoai' (Chưa khớp danh sách phân khai) của thôn tách riêng: ở 'tong_hop' / 'tong_cong' các số triển khai và đã bàn
    giao là phần TRONG danh sách, phần ngoài nằm ở khóa 'ngoai' {thu_gcn, …, giao_don}; 'con' (còn phải làm) = Tổng phân khai − đã bàn
    giao trong danh sách; dòng 'ngoai' của bảng thôn có 'con' None, dòng tổng của bảng thôn cộng cả dòng đó trừ 'con'.
    18/11/2026 — 'tong_cong': 'tong_phan_khai' = số thửa KHÔNG TRÙNG ghi ở dòng TỔNG CỘNG của file (content['tong_phan_khai']; file chưa có
    số đó thì cộng các thôn), 'con' = số ấy − đã bàn giao trong danh sách — nên có thể nhỏ hơn tổng cột của các thôn."""
    def total_of(rows):
        return {key: sum(row_data[key] or 0 for row_data in rows) for key in DAILY_REPORT_COUNT_COLUMNS}
    progress_cols = DAILY_REPORT_COUNT_COLUMNS[1:]
    summary, hamlet_rows = [], []
    for index, hamlet in enumerate(content['thon'], 1):
        declared_2026, declared_2027 = hamlet['phan_khai']
        totals, inside = total_of(hamlet['dong']), total_of([row_data for row_data in hamlet['dong'] if row_data['ma'] != OUTSIDE_CODE])
        rows = [{**row_data, 'con': None if row_data['ma'] == OUTSIDE_CODE else row_data['tong'] - (row_data['giao_gcn'] or 0) - (row_data['giao_don'] or 0),
                 'ngay': row_data['ngay'].strftime('%d/%m/%Y') if row_data['ngay'] else ''} for row_data in hamlet['dong']]
        remaining = inside['tong'] - inside['giao_gcn'] - inside['giao_don']
        hamlet_rows.append({'thon': hamlet['thon'], 'phan_khai_2026': declared_2026, 'phan_khai_2027': declared_2027, 'dong': rows, 'tong': {**totals, 'con': remaining}})
        summary.append({'stt': index, 'thon': hamlet['thon'], 'phan_khai_2026': declared_2026, 'phan_khai_2027': declared_2027, 'tong_phan_khai': inside['tong'],
                         **{key: inside[key] for key in progress_cols}, 'ngoai': {key: totals[key] - inside[key] for key in progress_cols}, 'con': remaining})
    with_declaration = [row for row in summary if row['phan_khai_2026'] is not None or row['phan_khai_2027'] is not None]
    grand_total = {'phan_khai_2026': sum(row['phan_khai_2026'] or 0 for row in with_declaration) if with_declaration else None,
                 'phan_khai_2027': sum(row['phan_khai_2027'] or 0 for row in with_declaration) if with_declaration else None,
                 **{key: sum(row[key] for row in summary) for key in ('tong_phan_khai', *progress_cols)},
                 'ngoai': {key: sum(row['ngoai'][key] for row in summary) for key in progress_cols}}
    if content.get('tong_phan_khai') is not None:     # dòng TỔNG CỘNG của file ghi số thửa không trùng (thửa ở tờ chung tính cho nhiều thôn)
        grand_total['tong_phan_khai'] = content['tong_phan_khai']
    grand_total['con'] = grand_total['tong_phan_khai'] - grand_total['giao_gcn'] - grand_total['giao_don']
    extra_tables = [{'ten': extra['ten'].capitalize(), 'chu_thich': extra['chu_thich'], 'cot': [{'khoa': f'c{index}', 'nhan': name} for index, name in enumerate(extra['cot'])],
                 'dong': [{f'c{index}': value for index, value in enumerate(row_data)} for row_data in extra['dong']]} for extra in content.get('bang_phu') or []]
    return {'ky': content['ky'], 'tong_hop': summary, 'tong_cong': grand_total, 'thon': hamlet_rows, 'ghi_chu': content.get('ghi_chu') or '',
            'bang_phu': extra_tables, 'chua_cap_nhat': not any(row_data['tong'] for hamlet in content['thon'] for row_data in hamlet['dong'])}


def daily_report_summary(summary_status):
    """bao_cao_ngay.json của lần cập nhật gần nhất → phần 'summary' của trạng thái tab Báo cáo ngày. LibreOffice không chạy được (engine
    None) không phải "công thức lỗi" (07 B.19): tách thành cảnh báo riêng."""
    recalc = summary_status.get('tinh_lai') or {}
    formula_errors = list(recalc.get('loi') or [])[:5]
    return {'luc': tien_trinh.format_local_time(summary_status.get('luc')), 'ngay': tien_trinh.format_local_time(summary_status.get('ngay'), '%d/%m/%Y'),
            'may': summary_status.get('may', ''), 'email': summary_status.get('email', ''),
            'bo_qua': list(summary_status.get('bo_qua') or []), 'canh_bao': list(summary_status.get('canh_bao') or []),
            'cong_thuc_loi': formula_errors if recalc.get('engine') else [], 'khong_tinh_thu': formula_errors if not recalc.get('engine') else []}


def locality_row(progress):
    """Một dòng bảng Mọi địa bàn (9_tien_do._bang_dia_ban, 07 D.68)."""
    totals, has_register = progress['tong'], bool(progress['so'])
    return {'ma': progress['dia_ban'], 'ten': progress['ten'], 'thua_buoc1': step1_parcel_text(totals), 'ho_so': totals['ho_so'], 'da_ocr': totals['da_ocr'],
            'dong_da_kiem': ratio_text(totals['da_kiem'] + totals['loai_bo'], totals['dong']), 'thon_co_bao_cao': f'{totals["thon_co_bao_cao"]}/{totals["so_thon"]}',
            'da_thu_gcn': ratio_text(totals['da_thu_gcn'] or 0, totals['so_thua'] or 0) if has_register else 'chưa có sổ',
            'ngoai_phan_loai': f'{format_number(totals["ngoai_so_thua"])} thửa, {format_number(totals["ngoai_da_thu_gcn"])} đã thu GCN' if has_register and totals['ngoai_so_thua'] else '',
            'cap_nhat': format_time(progress['cap_nhat']) or 'chưa có dữ liệu'}


def locality_body(progress, locality_code):
    """Thân trả lời của tuyến "địa bàn đang chọn" (GET /api/tien-do/dia-ban của máy, GET /api/v1/dia-ban/{id}/tien-do của máy chủ trung
    tâm): tiêu đề, ô số, thanh, tab Quy chủ và tab Hồ sơ OCR; chưa có kết quả bước nào → co_du_lieu=false kèm câu (07 D.53)."""
    result = {'dia_ban': locality_code, 'ten': progress['ten'], 'co_du_lieu': progress['co_du_lieu']}
    if not progress['co_du_lieu']:
        return {**result, 'cau': NO_RESULTS_MESSAGE}
    return {**result, 'o_so': stat_tiles(progress), 'thanh': progress_bars(progress), 'phan_loai': classification_block(progress), 'theo_to': by_hamlet_sheet(progress), 'thon': hamlet_block(progress),
            'phien': session_rows(progress), 'bao_cao_gom': [{'file': report['file'].name, 'luc': format_time(report['luc'])} for report in progress['bao_cao_gom']],
            'canh_bao_ban_giao': progress.get('loi_ban_giao') or ''}
