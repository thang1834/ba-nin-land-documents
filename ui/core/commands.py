"""
Dựng tham số dòng lệnh cho từng bước từ lựa chọn trên giao diện — đúng tham số của script (docs/cac-buoc.md).

build_argv(stage, params) -> (script, args, warnings). Không chạy gì; không chứa khóa API.
Địa bàn không đi qua tham số: runner truyền biến môi trường GTDD_DIA_BAN (xem runner.start / JobService của ui/api).
Hai luồng (FLOWS): 'excel' = Bước 0 → 1 (trang Chạy bước Excel; Bước 1 phân loại xong tự chạy Bước 2 — sổ theo dõi — qua
--roi-buoc-2, Bước 3 đơn Word hàng loạt gỡ hẳn 16/11/2026), 'ocr' = Bước 4 → 5 (trang Chạy bước OCR — từ 02/11/2026
không còn Bước 0: Bước 4 tự kiểm hồ sơ, model OCR; dòng lệnh 0_kiem_tra.py --luong ocr vẫn dùng tay được).
Số bước giữ theo tên script; Bước 0 tách theo p['luong'] → tham số --luong của 0_kiem_tra.py.
Mã phiên (--dot) dùng chung các bước của một luồng; giao diện vẫn giữ khóa p['run_id'] cho luồng Excel và p['batch_id']
cho luồng OCR để chọn phiên đã có. Luồng OCR theo ĐƠN VỊ (người dùng chốt 29/10/2026, theo thôn 02/11/2026): p['don_vi'] (thôn / TDP ở
ô "Thôn / TDP" của thanh bên) → --don-vi của Bước 4; phiên là ocr_<đơn vị> (config.phien_ocr_cua), người dùng không gõ mã phiên hay
tên bộ. Bước 5 nhận nhiều phiên (p['batch_ids'] — báo cáo gom cả xã) → nhiều --dot.
"""

from pathlib import Path

from core import paths, tien_trinh

STAGES = {
    0: ('0_kiem_tra.py', 'Bước 0 — Kiểm tra trước khi chạy'),
    1: ('1_process_land_data.py', 'Bước 1 — Gộp, lọc, phân loại'),
    2: ('2_gcn_tracker.py', 'Bước 2 — Sổ theo dõi'),
    4: ('4_ocr_processor.py', 'Bước 4 — OCR hồ sơ quét'),
    5: ('5_export_ocr_report.py', 'Bước 5 — Báo cáo Excel'),
}

# Hai luồng công việc: mỗi luồng một trang Chạy bước với thanh bước riêng (luồng Excel mở đầu bằng Bước 0 kiểm tra).
FLOWS = {
    'excel': {'ten': 'Luồng Excel đất đai', 'trang': 'Chạy bước Excel', 'url': 'luong_excel', 'buoc': (0, 1)},
    'ocr': {'ten': 'Luồng hồ sơ quét (OCR)', 'trang': 'Chạy bước OCR', 'url': 'luong_ocr', 'buoc': (4, 5)},
}
FLOW_OF_STAGE = {1: 'excel', 2: 'excel', 4: 'ocr', 5: 'ocr'}      # Bước 0: theo --luong (dòng lệnh kiểm được cả hai)


def stage_label(stage, luong=None):
    """Nhãn một bước để đưa vào runner / lịch sử: Bước 0 ghi kèm luồng (mỗi luồng kiểm khác nhau), bước khác lấy STAGES."""
    if stage == 0 and luong in FLOWS:
        return f'Bước 0 — Kiểm tra · {FLOWS[luong]["ten"]}'
    return STAGES[stage][1]


def flow_stages(luong):
    """Các bước trên thanh bước của luồng trong bản đang chạy: bản không chạy OCR (config.KHONG_OCR) không có Bước 4."""
    return tuple(step for step in FLOWS[luong]['buoc'] if not (step == 4 and paths.config.KHONG_OCR))


def next_stage(stage, luong):
    """Bước kế tiếp trong thanh bước của luồng; None khi là bước cuối hoặc bước không thuộc luồng."""
    steps = flow_stages(luong)
    if stage not in steps:
        return None
    index = steps.index(stage)
    return steps[index + 1] if index + 1 < len(steps) else None


def job_flow_stage(status):
    """(luồng, bước) của việc trong runner.status() (đang chạy hoặc gần nhất), đọc từ argv nên đúng cả khi việc được bấm ở tab khác.
    Bước 0: luồng = giá trị sau --luong (None nếu kiểm cả hai). Không phải một bước (ví dụ Bản đồ) hoặc chưa có việc → None."""
    argv = [str(arg) for arg in ((status or {}).get('argv') or [])]
    if not argv:
        return None
    stage = tien_trinh.SCRIPT_BUOC.get(Path(argv[0]).stem)
    if stage is None:
        return None
    if stage == 0:
        flow = next((argv[index + 1] for index, arg in enumerate(argv[:-1]) if arg == '--luong'), None)
        return (flow if flow in FLOWS else None, 0)
    return (FLOW_OF_STAGE[stage], stage)


def job_unit(status):
    """Đơn vị OCR (--don-vi) của việc Bước 0 / Bước 4 ĐANG CHẠY trong runner.status(); việc khác, không
    chạy hay không có --don-vi → None. Trang Chạy bước khóa khung tải hồ sơ của đơn vị đó: script đã liệt kê nguồn, file tải vào giữa
    chừng không được tính (và có thể đụng bước sắp xếp)."""
    if not (status or {}).get('running') or (job_flow_stage(status) or (None, None))[1] not in (0, 4):
        return None
    argv = [str(arg) for arg in status.get('argv') or []]
    return next((argv[index + 1] for index, arg in enumerate(argv[:-1]) if arg == '--don-vi'), None)


def job_on_session(status, phien):
    """True khi runner.status() đang chạy một việc ghi vào phiên `phien`: mã phiên có trong argv (--dot của Bước 4/5), hoặc Bước 4 OCR theo đơn vị (--don-vi <thôn>, không có --dot) mà phiên suy ra (ocr_<thôn>, ddk_<thôn> khi --loai ddk)
    đúng là `phien`. Trang Rà soát dùng để chặn Lưu / Xóa dòng và hoãn ghi sổ nền trong lúc việc đó chạy."""
    if not (status or {}).get('running') or not phien:
        return False
    config = paths.config
    phien = config.nfc(phien)
    argv = [str(arg) for arg in status.get('argv') or []]
    if phien in (config.nfc(arg) for arg in argv):
        return True
    if not argv or tien_trinh.SCRIPT_BUOC.get(Path(argv[0]).stem) != 4:
        return False
    unit = next((argv[index + 1] for index, arg in enumerate(argv[:-1]) if arg == '--don-vi'), None)
    if not unit:
        return False
    is_ddk = next((argv[index + 1] for index, arg in enumerate(argv[:-1]) if arg == '--loai'), None) == 'ddk'
    try:
        return phien == config.nfc(config.phien_ddk_cua(unit) if is_ddk else config.phien_ocr_cua(unit))
    except ValueError:
        return False


# 22/11/2026 (người dùng: "trên giao diện có cái phiên này với tạo phiên chắc không cần"): trang Chạy bước Excel không còn ô phiên / ô Tổ
# dân phố của phiên — máy tự chọn phiên Bước 1 của địa bàn. Phía sau vẫn là dot/<phiên>/phan_loai/, script vẫn nhận --dot / --tdp.
STEP1_SESSION_CODE = 'buoc_1'                        # mã phiên của lần Bước 1 đầu tiên ở một địa bàn
STEP1_OVERWRITE_NOTE = 'Danh sách phân loại đã có kết quả Bước 1'


def step1_sessions(cac_phien, ten_xa):
    """Phiên Bước 1 mà trang Chạy bước Excel làm việc — chung cho máy cục bộ (routers/luong_excel) và máy chủ trung tâm (may_tho).
    cac_phien: [(mã phiên, TDP)] đã có kết quả Bước 1, mới nhất trước → [{'phien', 'tdp', 'co'}], mỗi tổ dân phố một mục với phiên mới
    nhất của tổ và TDP đã gắn (phiên chưa gắn TDP: tên xã / phường); chưa có kết quả nào → một mục phiên mới STEP1_SESSION_CODE (co False), TDP =
    tên xã / phường. Từ hai mục trở lên (phường nhập theo từng tổ): trang hỏi ô Tổ dân phố, không tự chọn."""
    by_tdp, seen = {}, set()
    for session_code, tdp_name in cac_phien:
        if session_code not in seen:                                  # một phiên một mục, theo TDP gặp trước
            by_tdp.setdefault(paths.config.chuan_tdp(tdp_name or ten_xa), {'phien': session_code, 'tdp': tdp_name or ten_xa, 'co': True})
        seen.add(session_code)
    return list(by_tdp.values()) or [{'phien': STEP1_SESSION_CODE, 'tdp': ten_xa, 'co': False}]


def tdp_from_file(ds, tep):
    """TDP của mục trong step1_sessions trùng tên suy từ tên File TDP mới ("TDP Bích Động_1.xlsx" → Bích Động); không có → ''."""
    config = paths.config
    suggested = config.chuan_tdp(config.tdp_tu_ten_file(tep)) if tep else ''
    return next((entry['tdp'] for entry in ds if suggested and config.chuan_tdp(entry['tdp']) == suggested), '')


def tdp_mismatch_warning(tep, tdp, ten_xa):
    """Câu cảnh báo khi sắp ghi đè danh sách của một tổ dân phố (không phải danh sách cả xã) bằng file mang tên khác; không lệch → ''."""
    normalize_tdp, suggested = paths.config.chuan_tdp, paths.config.tdp_tu_ten_file(tep)
    if not suggested or not tdp or normalize_tdp(tdp) in (normalize_tdp(ten_xa), normalize_tdp(suggested)):
        return ''
    return f'Tên File TDP mới ("{suggested}") khác tổ dân phố của danh sách phân loại đang có ("{tdp}") — kiểm lại đúng file trước khi chạy'


OCR_CONNECTION_SECONDS = 30                       # kết quả kiểm model OCR nhớ ngần này giây: vẽ trang không gọi mạng mỗi lượt
_ocr_connection_cache = {}


def ocr_connection():
    """(máy này gọi được model OCR?, lý do) — ocr.llm_ocr.kiem_ket_noi, nhớ OCR_CONNECTION_SECONDS giây. OCR chỉ chạy ở máy có 9router
    (28/10/2026): máy khác khóa nút Chạy của chế độ OCR mới thay vì để Bước 4 dừng giữa chừng."""
    import time
    from ocr import llm_ocr
    cache_key = tuple((provider.get('base_url'), llm_ocr.api_key(provider)) for provider in llm_ocr.available_providers())   # đổi khóa / địa chỉ → kiểm lại
    cached = _ocr_connection_cache.get(cache_key)
    if cached is None or time.monotonic() - cached[0] >= OCR_CONNECTION_SECONDS:
        cached = _ocr_connection_cache[cache_key] = (time.monotonic(), llm_ocr.kiem_ket_noi())
    return cached[1]


def unit_sentence(tt, ep=False, da_lam=(), ocr_lai=()):
    """Câu về hồ sơ của đơn vị OCR từ tinh_trang_don_vi (chú thích dưới các ô Bước 4): "Đơn vị có N hồ sơ, M đã OCR —
    lần này OCR K hồ sơ chưa OCR"; có hồ sơ chưa OCR xong (tt['chua_xong'], còn trang lỗi — RV-4) thì "M đã OCR (C chưa OCR xong) — lần
    này OCR K hồ sơ chưa OCR + C hồ sơ OCR lại"; ep (Ép chạy lại) → OCR lại tất cả N, kết quả cũ của phiên vào _cu_<giờ>/.
    da_lam: mã hồ sơ lần này bỏ vì đã có trong danh sách đã làm (Biểu 1) — trừ khỏi K / C / N và nói số bỏ (14/11/2026: trước câu vẫn
    "lần này OCR 44 hồ sơ" khi cả 44 đều đã làm, ô Chờ OCR = 0). Không còn hồ sơ nào cần OCR → nói rõ ▶ Chạy chỉ bù phần còn thiếu.
    ocr_lai: mã hồ sơ chọn OCR lại (Tùy chọn → OCR lại hồ sơ chọn, 14/11/2026) → thêm "+ L hồ sơ chọn OCR lại" (bỏ qua khi ep)."""
    skipped = set(da_lam)
    total, done_count, retry_count = len(tt['ho_so']), len(tt['da_ocr']), len(ocr_lai)
    pending_count = len([record_id for record_id in tt['chua_ocr'] if record_id not in skipped])
    unfinished_count = len([record_id for record_id in tt.get('chua_xong') or {} if record_id not in skipped])
    skipped_note = f' (bỏ {len(skipped)} hồ sơ đã làm — Biểu 1)' if skipped else ''
    retry_note = f' + {retry_count} hồ sơ chọn OCR lại' if retry_count else ''
    if ep:
        return (f'Đơn vị có {total} hồ sơ — Ép chạy lại: OCR lại {"tất cả " if not skipped else ""}{total - len(skipped)} hồ sơ (cả {done_count} đã OCR){skipped_note}; kết '
                f'quả cũ của phiên {tt["phien"]} dời vào dot/{tt["phien"]}/_cu_<giờ>/ (không xóa)')
    if not pending_count and not unfinished_count and not retry_count:
        return (f'Đơn vị có {total} hồ sơ, {done_count} đã OCR — không có hồ sơ nào cần OCR{skipped_note}; ▶ Chạy chỉ bù bảng rà soát / tổng kết còn thiếu, '
                'không OCR, không tốn hạn mức')
    if unfinished_count:
        return f'Đơn vị có {total} hồ sơ, {done_count} đã OCR ({unfinished_count} chưa OCR xong) — lần này OCR {pending_count} hồ sơ chưa OCR + {unfinished_count} hồ sơ OCR lại{retry_note}{skipped_note}'
    return f'Đơn vị có {total} hồ sơ, {done_count} đã OCR — lần này OCR {pending_count} hồ sơ chưa OCR{retry_note}{skipped_note}'


def retryable_records(tt, ma_dot):
    """Hồ sơ của nguồn chọn OCR lại được (Bước 4 --ocr-lai, 14/11/2026): đã có kết quả ở CHÍNH phiên ma_dot, không thuộc "chưa OCR xong"
    (những hồ sơ đó OCR mới đã tự OCR lại)."""
    unfinished = tt.get('chua_xong') or {}
    return [record_id for record_id, sessions in (tt.get('da_ocr') or {}).items() if ma_dot in sessions and record_id not in unfinished]


def unit_summary(tt, ma_dot, ep=False, dl=None, ocr_lai=()):
    """Ô số + câu của Bước 4 OCR mới một đơn vị (tt = config.tinh_trang_don_vi có hồ sơ) — chung cho giao diện trên máy
    (/api/luong-ocr/ho-so-don-vi) và máy chủ trung tâm (trung_tam/may_tho.tinh_trang_ocr): ô Hồ sơ / Đã OCR / Chưa OCR xong / Đã làm
    (Biểu 1) / Có PDF mới / Chờ OCR. dl: danh sách đã làm (da_lam.DaLam) khi không tích Kể cả hồ sơ đã làm, None = không lọc; ocr_lai:
    mã hồ sơ đang chọn OCR lại (khớp theo config.khoa_ma_ho_so, chỉ hồ sơ OCR lại được; bỏ qua khi ep). → {'ma_ocr_lai', 'ma_pdf_moi',
    'o_so', 'cau' (chưa có phần ước thời gian, không chấm cuối), 'lam' [mã hồ sơ lần này OCR]}."""
    import config
    import da_lam
    retryable = retryable_records(tt, ma_dot)
    result = {'ma_ocr_lai': sorted(retryable, key=str.casefold), 'ma_pdf_moi': sorted(tt.get('thay') or {}, key=str.casefold)}
    unfinished_count = len(tt.get('chua_xong') or {})
    to_run = list(tt['ho_so']) if ep else tt['chua_ocr'] + list(tt.get('chua_xong') or {})
    done_map = da_lam.chia_theo_ma(dl, to_run) if dl is not None else {}
    to_run = [record_id for record_id in to_run if record_id not in done_map]
    wanted = {config.khoa_ma_ho_so(raw.strip()) for raw in ocr_lai if raw.strip()}
    chosen = [] if ep else [chosen_id for chosen_id in retryable if config.khoa_ma_ho_so(chosen_id) in wanted]
    to_run += chosen
    stat_boxes = [{'nhan': 'Hồ sơ', 'gia_tri': len(tt['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(tt['da_ocr'])}]
    if unfinished_count:
        stat_boxes.append({'nhan': 'Chưa OCR xong', 'gia_tri': unfinished_count, 'goi_y': 'Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ'})
    if done_map:
        stat_boxes.append({'nhan': 'Đã làm (Biểu 1)', 'gia_tri': len(done_map),
                     'goi_y': f'Hồ sơ có mã trong {dl.ten} — không OCR (Tùy chọn → Kể cả hồ sơ đã làm để OCR)'})
    if tt.get('thay'):
        stat_boxes.append({'nhan': 'Có PDF mới', 'gia_tri': len(tt['thay']),
                     'goi_y': 'Hồ sơ đã OCR mà thư mục nguồn có PDF bản đã OCR không có (ví dụ GT bổ sung sau) — OCR mới bỏ qua; '
                              'muốn đọc lại: Tùy chọn → OCR lại hồ sơ chọn'})
    stat_boxes.append({'nhan': 'Chờ OCR', 'gia_tri': len(to_run)})
    return {**result, 'o_so': stat_boxes, 'cau': unit_sentence(tt, ep, done_map, chosen), 'lam': to_run}


def ddk_summary(tt, ep=False):
    """Ô số + câu của Bước 4 OCR đơn ĐKĐĐ một thôn (tt = config.tinh_trang_ddk có hồ sơ) — chung cho giao diện trên máy
    (/api/luong-ocr/don-dkdd) và máy chủ trung tâm. → {'o_so', 'cau'}."""
    run_count = len(tt['ho_so']) if ep else len(tt['chua_ocr'])
    return {'o_so': [{'nhan': 'Hồ sơ', 'gia_tri': len(tt['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(tt['da_ocr'])},
                     {'nhan': 'Chờ OCR', 'gia_tri': run_count}],
            'cau': (f'Thôn có {len(tt["ho_so"])} hồ sơ đơn, {len(tt["da_ocr"])} đã OCR — lần này OCR {run_count} hồ sơ'
                    + (' (ép chạy lại)' if ep else '') + '.')}


def _add_opt(args, flag, value):
    if value not in (None, ''):
        args += [flag, str(value)]


def _normalize_params(p):
    """Tham số gõ tay trên trang về NFC (mã phiên, tên sheet; TDP gộp cả khoảng trắng) trước khi dựng lệnh — script nhận cùng dạng
    với tên đã có trên đĩa. Đường dẫn file giữ nguyên (tên trên đĩa không được đổi dạng)."""
    config = paths.config
    p = {**p, **{key: config.nfc(p[key]) for key in ('run_id', 'dot', 'batch_id', 'da_xu_ly_sheet') if isinstance(p.get(key), str)}}
    for key in ('tdp', 'don_vi'):
        if isinstance(p.get(key), str):
            p[key] = ' '.join(config.nfc(p[key]).split())
    return p


def build_argv(stage, p):
    """Lệnh chạy một bước: như _build_argv.
    p['lenh_vua_xong'] (trang Chạy bước): argv của Bước 1 vừa xong trong runner — lệnh dựng ra trùng hẳn thì bỏ cảnh báo 'sẽ bị ghi
    đè' (chạy lại y hệt lệnh vừa tạo kết quả đó, rà soát T6-202); khác bất kỳ tham số nào thì vẫn cảnh báo (RV-1 của C4)."""
    p = _normalize_params(p)
    script, args, warn = _build_argv(stage, p)
    if stage == 1 and p.get('lenh_vua_xong') == [script, *args]:
        warn = [warning for warning in warn if not warning.startswith(STEP1_OVERWRITE_NOTE)]
    return script, args, warn


OWNER_FILTERS = {'co_chu': 'đã có chủ', 'can_quy_chu': 'cần quy chủ'}   # Bước 1, hai chế độ tách: --loc-chu → nhãn (như script Bước 1)


def _build_argv(stage, p):
    """p: dict tham số từ trang. Trả (script, args, warnings).
    Bước 0: p['luong'] ('excel' | 'ocr') → --luong và chỉ các đầu vào của luồng đó (luồng OCR: p['don_vi'] → --don-vi, script tự
    suy phiên ocr_<…> và thư mục nguồn); thiếu đầu vào chính thì vẫn dựng lệnh (nút Chạy luôn bấm được, script tự báo ✗), chỉ kèm
    cảnh báo. Không có p['luong'] → kiểm cả hai như dòng lệnh cũ.
    Bước 1: p['tach_theo_thon'] → --tach-theo-thon --dot <phiên> (tách PHAN_LOAI_DAT đã có thành mỗi thôn một file);
    p['tach_theo_thon_cu'] → --tach-theo-thon-cu --dot <phiên> (mỗi thôn cũ một file); hai chế độ tách nhận p['loc_chu'] ('co_chu' |
    'can_quy_chu', khác thì mọi thửa) → --loc-chu <giá trị>.
    Bước 4: p['chi_tao_ra_soat'] / p['phan_tich_lai'] → --dot <phiên> + cờ đó (từ JSON đã có, không OCR); còn lại OCR mới theo đơn vị
    → --don-vi <tên> (script chỉ OCR hồ sơ chưa OCR), p['ghi_de'] (Ép chạy lại) → --ghi-de."""
    config = paths.config
    p = _normalize_params(p)
    args, warn = [], []
    script = STAGES[stage][0]
    if stage == 0:
        flow = p.get('luong')
        if flow:
            if flow not in FLOWS:
                raise ValueError(f'Luồng không hợp lệ: {flow}')
            args += ['--luong', flow]
        if flow != 'ocr':
            for key in ('moi', 'cu', 'da_xu_ly'):
                _add_opt(args, '--' + key.replace('_', '-'), p.get(key))
        if flow != 'excel':
            _add_opt(args, '--don-vi', p.get('don_vi'))
            _add_opt(args, '--incoming', p.get('incoming'))
        _add_opt(args, '--dot', p.get('dot') or p.get('run_id') or p.get('batch_id'))
        if flow != 'excel' and p.get('sap_xep') and (p.get('incoming') or p.get('don_vi')):
            args.append('--sap-xep')
        if flow != 'ocr' and p.get('da_xu_ly') and p.get('da_xu_ly_sheet') and p.get('da_xu_ly_sheet') != 'BIEU 01':
            _add_opt(args, '--da-xu-ly-sheet', p['da_xu_ly_sheet'])
        if flow == 'excel' and not p.get('moi'):
            warn.append('Chưa chọn File TDP mới — Bước 0 sẽ báo ✗ (luồng Excel bắt buộc có file này)')
        if flow == 'ocr' and not p.get('incoming') and not p.get('don_vi'):
            warn.append('Chưa có đơn vị OCR — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang; Bước 0 sẽ báo ✗ (luồng hồ sơ quét cần '
                        'hồ sơ để kiểm)')
    elif stage == 1:
        by_old_hamlet = bool(p.get('tach_theo_thon_cu'))
        if by_old_hamlet or p.get('tach_theo_thon'):    # chế độ Tách theo thôn (12/11/2026) / thôn cũ (13/11/2026): chỉ đọc kết quả Bước 1 đã có
            kind_label = 'thôn cũ' if by_old_hamlet else 'thôn'
            if not p.get('run_id'):
                raise ValueError(f'Tách theo {kind_label} cần mã phiên đã có kết quả Bước 1')
            classification_dir = config.thu_muc_dot(p['run_id'])['PHAN_LOAI']
            if not (classification_dir / config.PHAN_LOAI_FILE).exists():
                raise ValueError('Địa bàn chưa có kết quả Bước 1 — chạy chế độ Phân loại trước')
            sheets_by_hamlet = config.doc_to_thon()
            if not sheets_by_hamlet:
                raise ValueError(f'Chưa thôn nào khai tờ bản đồ — {config.cau_khai_dia_ban("to")}')
            if by_old_hamlet and not config.doc_thon_cu():
                raise ValueError(f'Chưa thôn nào khai thôn cũ — {config.cau_khai_dia_ban("thon_cu")}')
            args += ['--tach-theo-thon-cu' if by_old_hamlet else '--tach-theo-thon', '--dot', p['run_id']]
            owner_label = OWNER_FILTERS.get(p.get('loc_chu'))                # nhãn = hậu tố tên file của script (1_process_land_data.LOC_CHU)
            if owner_label:
                args += ['--loc-chu', p['loc_chu']]
            missing = [hamlet for hamlet in config.doc_thon() if hamlet not in sheets_by_hamlet]
            if missing:
                warn.append(f'Thôn chưa khai tờ bản đồ (không có file): {", ".join(missing)}')
            pattern = f'* phân loại đất - {owner_label}.xlsx' if owner_label else '* phân loại đất.xlsx'
            if any((classification_dir / (config.PHAN_LOAI_THEO_THON_CU if by_old_hamlet else config.PHAN_LOAI_THEO_THON)).glob(pattern)):
                warn.append(f'Đã có file tách theo {kind_label}' + (f' (chỉ thửa {owner_label})' if owner_label else '')
                            + f' — chạy lại ghi đè file của từng {kind_label}')
            return script, args, warn
        if not p.get('moi'):
            raise ValueError('Bước 1 cần file TDP mới')
        if not p.get('run_id'):
            raise ValueError('Bước 1 cần mã phiên')
        _add_opt(args, '--moi', p['moi'])
        _add_opt(args, '--cu', p.get('cu'))
        _add_opt(args, '--da-xu-ly', p.get('da_xu_ly'))
        if p.get('da_xu_ly_sheet') and p.get('da_xu_ly_sheet') != 'BIEU 01':
            _add_opt(args, '--da-xu-ly-sheet', p['da_xu_ly_sheet'])
        _add_opt(args, '--dot', p['run_id'])
        if not p.get('tdp'):
            raise ValueError('Bước 1 cần tên tổ dân phố')
        _add_opt(args, '--tdp', p['tdp'])
        # 16/11/2026 (người dùng: "bước 1 có kết quả thì cứ chạy luôn bước 2"): phân loại xong tự thêm thửa mới vào sổ theo dõi
        args.append('--roi-buoc-2')
        warn.append('Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên, bản cũ tự sao lưu')
        if (config.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / config.PHAN_LOAI_FILE).exists():
            warn.append(f'{STEP1_OVERWRITE_NOTE} — sẽ bị ghi đè')
            if mismatch := tdp_mismatch_warning(p['moi'], p['tdp'], config.ten_co_dau(config.DIA_BAN)[1]):
                warn.append(mismatch)
        if not p.get('cu'):                          # câu cho trang: tên ô trên trang, không phải tham số dòng lệnh (T6-107)
            warn.append('Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp')
        if not p.get('da_xu_ly'):
            warn.append('Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý')
    elif stage == 2:
        if not p.get('run_id'):
            raise ValueError('Bước 2 cần chọn phiên Bước 1')
        _add_opt(args, '--input', config.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / config.PHAN_LOAI_FILE)
        if paths.tracker_path().exists():
            warn.append('Sổ theo dõi đã có: dữ liệu nhập tay được giữ, chỉ thêm thửa mới; bản cũ tự sao lưu')
    elif stage == 4:
        if p.get('phan_tich_lai') or p.get('chi_tao_ra_soat'):     # từ JSON đã có của một phiên, không OCR
            if not p.get('batch_id'):
                raise ValueError('Bước 4 cần chọn phiên đã OCR')
            _add_opt(args, '--dot', p['batch_id'])
            args.append('--phan-tich-lai' if p.get('phan_tich_lai') else '--chi-tao-ra-soat')
            return script, args, warn
        unit = p.get('don_vi')                  # OCR mới theo đơn vị: phiên ocr_<đơn vị> và nguồn dau_vao/ho_so_quet/<đơn vị>/ do script suy
        if not unit:
            raise ValueError('Bước 4 cần đơn vị OCR — chọn một thôn để OCR ở ô Địa bàn làm việc đầu trang')
        if config.loi_don_vi(unit):
            raise ValueError(config.loi_don_vi(unit))
        _add_opt(args, '--don-vi', unit)
        is_ddk = p.get('loai') == 'ddk'              # đơn ĐKĐĐ chưa có GCN (05/11/2026): phiên ddk_<đơn vị>, nguồn bieu_mau_da_ky/<đơn vị>/
        if is_ddk:
            if not config.doc_ma_xa():
                raise ValueError(f'OCR đơn đăng ký cần mã xã của địa bàn — {config.cau_khai_dia_ban("ma_xa")}')
            args += ['--loai', 'ddk']
        engine = p.get('engine') or 'llm'
        if engine == 'tesseract' and not getattr(config, 'TESSERACT_ENABLED', False):
            raise ValueError('Tesseract đang tắt (config.TESSERACT_ENABLED = False): chỉ dùng engine llm')
        _add_opt(args, '--engine', engine)
        _add_opt(args, '--workers', p.get('workers'))
        if p.get('sap_xep') is False:
            args.append('--khong-sap-xep')
        if p.get('ke_ca_da_lam'):                 # ô "Kể cả hồ sơ đã làm (Biểu 1)" trong Tùy chọn (07/11/2026)
            args.append('--ke-ca-da-lam')
        if p.get('ghi_de'):
            session_code = config.phien_ddk_cua(unit) if is_ddk else config.phien_ocr_cua(unit)
            args.append('--ghi-de')
            warn.append(f'Ép chạy lại: kết quả OCR cũ của phiên "{session_code}" (nếu có) được dời vào dot/{session_code}/_cu_<thời gian>/ (không xóa)'
                        f' rồi OCR lại tất cả hồ sơ của đơn vị {unit} '
                        '(tốn hạn mức); phiên cũ theo ngày để nguyên')
        elif p.get('ocr_lai') and not is_ddk:         # OCR lại hồ sơ chọn (14/11/2026) — Ép chạy lại đã OCR lại tất cả
            args += ['--ocr-lai', *p['ocr_lai']]
            warn.append(f'OCR lại {len(p["ocr_lai"])} hồ sơ chọn (tốn hạn mức): kết quả cũ của chúng dời vào _cu_<thời gian>/, dòng cũ chưa rà '
                        'soát đặt Loại bỏ, dòng đã rà soát giữ nguyên — xem lại cả dòng cũ lẫn dòng mới ở trang Rà soát OCR')
    elif stage == 5:
        session_codes = list(dict.fromkeys(p.get('batch_ids') or ([p['batch_id']] if p.get('batch_id') else [])))
        if not session_codes:
            raise ValueError('Bước 5 cần chọn phiên Bước 4' + (' — chọn ít nhất một thôn' if 'batch_ids' in p else ''))
        if len(session_codes) > 1:                          # báo cáo gom nhiều thôn: một --dot nhiều mã, bảng rà soát mới nhất của từng phiên
            args += ['--dot', *session_codes]
        else:
            _add_opt(args, '--dot', session_codes[0])
        if p.get('ra_soat') and len(session_codes) == 1:
            review_path = Path(p['ra_soat'])
            if not paths.config.la_bang_chinh(review_path.name):
                _add_opt(args, '--ra-soat', review_path)
        if p.get('tach_chua_dat'):
            args.append('--tach-chua-dat')
            warn.append('Dòng chưa đạt chuẩn (chưa kiểm hoặc thiếu C/D/I/J) sẽ nằm ở sheet "Chưa đạt chuẩn", không có trong BIEU 01')
        if p.get('xuat_ho_so'):                   # 'theo-ho-so' | 'chung' (05/11/2026): chép file GCN/GT cạnh báo cáo
            _add_opt(args, '--xuat-ho-so', p['xuat_ho_so'])
        if p.get('thong_bao'):                    # Thông báo kết quả đăng ký đất đai của hồ sơ đơn ĐKĐĐ (16/11/2026)
            args.append('--thong-bao')
            if p.get('tb_so_dau'):
                _add_opt(args, '--tb-so-dau', p['tb_so_dau'])
            if p.get('tb_ngay'):
                _add_opt(args, '--tb-ngay', p['tb_ngay'])
        if p.get('pham_vi') == 'tat-ca':          # sổ bàn giao (14/11/2026): mặc định không xuất lại hồ sơ đã bàn giao
            args.append('--ke-ca-da-ban-giao')
            warn.append('Xuất cả hồ sơ đã bàn giao — báo cáo này có lại các hồ sơ đã mang đi bàn giao trước đây')
        elif p.get('pham_vi') == 'sua-sau-ban-giao':
            args.append('--chi-sua-sau-ban-giao')
    else:
        raise ValueError(f'Bước không hợp lệ: {stage}')
    return script, args, warn


def result_path(stage, p):
    """Nơi kết quả của một lần chạy sẽ nằm — ĐƯỜNG DẪN THẬT trên máy (máy chủ giữ để mở thư mục; ra giao diện thì
    qua paths.rel — gốc dữ liệu ngoài thư mục dự án không dựng lại được từ đường dẫn hiển thị, 12/11/2026); '' nếu bước không tạo file."""
    config = paths.config
    if stage == 1 and p.get('run_id'):
        return str(config.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / (config.PHAN_LOAI_THEO_THON_CU if p.get('tach_theo_thon_cu') else
                                                                config.PHAN_LOAI_THEO_THON if p.get('tach_theo_thon') else config.PHAN_LOAI_FILE))
    if stage == 2:
        return str(paths.tracker_path())
    if stage == 4 and p.get('batch_id'):
        return str(config.thu_muc_dot(p['batch_id'])['RA_SOAT'])
    if stage == 5 and len(p.get('batch_ids') or []) > 1:
        return str(config.BAO_CAO_OCR_DIR)
    if stage == 5 and (p.get('batch_id') or p.get('batch_ids')):
        return str(config.thu_muc_dot(p.get('batch_id') or p['batch_ids'][0])['BAO_CAO'])
    return ''
