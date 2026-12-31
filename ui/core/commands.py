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
ô "Thôn / TDP" của thanh bên) → --don-vi của Bước 4; phiên là ocr_<đơn vị> (config.ocr_session_of), người dùng không gõ mã phiên hay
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


def stage_label(stage, flow=None):
    """Nhãn một bước để đưa vào runner / lịch sử: Bước 0 ghi kèm luồng (mỗi luồng kiểm khác nhau), bước khác lấy STAGES."""
    if stage == 0 and flow in FLOWS:
        return f'Bước 0 — Kiểm tra · {FLOWS[flow]["ten"]}'
    return STAGES[stage][1]


def flow_stages(flow):
    """Các bước trên thanh bước của luồng trong bản đang chạy: bản không chạy OCR (config.NO_OCR) không có Bước 4."""
    return tuple(step for step in FLOWS[flow]['buoc'] if not (step == 4 and paths.config.NO_OCR))


def next_stage(stage, flow):
    """Bước kế tiếp trong thanh bước của luồng; None khi là bước cuối hoặc bước không thuộc luồng."""
    steps = flow_stages(flow)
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
    stage = tien_trinh.SCRIPT_STAGES.get(Path(argv[0]).stem)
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


def job_on_session(status, session_code):
    """True khi runner.status() đang chạy một việc ghi vào phiên `session_code`: mã phiên có trong argv (--dot của Bước 4/5), hoặc Bước 4 OCR theo đơn vị (--don-vi <thôn>, không có --dot) mà phiên suy ra (ocr_<thôn>, ddk_<thôn> khi --loai ddk)
    đúng là `session_code`. Trang Rà soát dùng để chặn Lưu / Xóa dòng và hoãn ghi sổ nền trong lúc việc đó chạy."""
    if not (status or {}).get('running') or not session_code:
        return False
    config = paths.config
    session_code = config.nfc(session_code)
    argv = [str(arg) for arg in status.get('argv') or []]
    if session_code in (config.nfc(arg) for arg in argv):
        return True
    if not argv or tien_trinh.SCRIPT_STAGES.get(Path(argv[0]).stem) != 4:
        return False
    unit = next((argv[index + 1] for index, arg in enumerate(argv[:-1]) if arg == '--don-vi'), None)
    if not unit:
        return False
    is_ddk = next((argv[index + 1] for index, arg in enumerate(argv[:-1]) if arg == '--loai'), None) == 'ddk'
    try:
        return session_code == config.nfc(config.dkdd_session_of(unit) if is_ddk else config.ocr_session_of(unit))
    except ValueError:
        return False


# 22/11/2026 (người dùng: "trên giao diện có cái phiên này với tạo phiên chắc không cần"): trang Chạy bước Excel không còn ô phiên / ô Tổ
# dân phố của phiên — máy tự chọn phiên Bước 1 của địa bàn. Phía sau vẫn là dot/<phiên>/phan_loai/, script vẫn nhận --dot / --tdp.
STEP1_SESSION_CODE = 'buoc_1'                        # mã phiên của lần Bước 1 đầu tiên ở một địa bàn
STEP1_OVERWRITE_NOTE = 'Danh sách phân loại đã có kết quả Bước 1'


def step1_sessions(sessions, locality_name):
    """Phiên Bước 1 mà trang Chạy bước Excel làm việc — chung cho máy cục bộ (routers/luong_excel) và máy chủ trung tâm (may_tho).
    sessions: [(mã phiên, TDP)] đã có kết quả Bước 1, mới nhất trước → [{'phien', 'tdp', 'co'}], mỗi tổ dân phố một mục với phiên mới
    nhất của tổ và TDP đã gắn (phiên chưa gắn TDP: tên xã / phường); chưa có kết quả nào → một mục phiên mới STEP1_SESSION_CODE (co False), TDP =
    tên xã / phường. Từ hai mục trở lên (phường nhập theo từng tổ): trang hỏi ô Tổ dân phố, không tự chọn."""
    by_tdp, seen = {}, set()
    for session_code, tdp_name in sessions:
        if session_code not in seen:                                  # một phiên một mục, theo TDP gặp trước
            by_tdp.setdefault(paths.config.normalize_tdp(tdp_name or locality_name), {'phien': session_code, 'tdp': tdp_name or locality_name, 'co': True})
        seen.add(session_code)
    return list(by_tdp.values()) or [{'phien': STEP1_SESSION_CODE, 'tdp': locality_name, 'co': False}]


def tdp_from_file(entries, filename):
    """TDP của mục trong step1_sessions trùng tên suy từ tên File TDP mới ("TDP Bích Động_1.xlsx" → Bích Động); không có → ''."""
    config = paths.config
    suggested = config.normalize_tdp(config.tdp_from_filename(filename)) if filename else ''
    return next((entry['tdp'] for entry in entries if suggested and config.normalize_tdp(entry['tdp']) == suggested), '')


def tdp_mismatch_warning(filename, tdp, locality_name):
    """Câu cảnh báo khi sắp ghi đè danh sách của một tổ dân phố (không phải danh sách cả xã) bằng file mang tên khác; không lệch → ''."""
    normalize_tdp, suggested = paths.config.normalize_tdp, paths.config.tdp_from_filename(filename)
    if not suggested or not tdp or normalize_tdp(tdp) in (normalize_tdp(locality_name), normalize_tdp(suggested)):
        return ''
    return f'Tên File TDP mới ("{suggested}") khác tổ dân phố của danh sách phân loại đang có ("{tdp}") — kiểm lại đúng file trước khi chạy'


OCR_CONNECTION_SECONDS = 30                       # kết quả kiểm model OCR nhớ ngần này giây: vẽ trang không gọi mạng mỗi lượt
_ocr_connection_cache = {}


def ocr_connection():
    """(máy này gọi được model OCR?, lý do) — ocr.llm_ocr.check_connection, nhớ OCR_CONNECTION_SECONDS giây. OCR chỉ chạy ở máy có 9router
    (28/10/2026): máy khác khóa nút Chạy của chế độ OCR mới thay vì để Bước 4 dừng giữa chừng."""
    import time
    from ocr import llm_ocr
    cache_key = tuple((provider.get('base_url'), llm_ocr.api_key(provider)) for provider in llm_ocr.available_providers())   # đổi khóa / địa chỉ → kiểm lại
    cached = _ocr_connection_cache.get(cache_key)
    if cached is None or time.monotonic() - cached[0] >= OCR_CONNECTION_SECONDS:
        cached = _ocr_connection_cache[cache_key] = (time.monotonic(), llm_ocr.check_connection())
    return cached[1]


def unit_sentence(unit_status, force=False, done_ids=(), retry_ids=()):
    """Câu về hồ sơ của đơn vị OCR từ unit_status (chú thích dưới các ô Bước 4): "Đơn vị có N hồ sơ, M đã OCR —
    lần này OCR K hồ sơ chưa OCR"; có hồ sơ chưa OCR xong (unit_status['chua_xong'], còn trang lỗi — RV-4) thì "M đã OCR (C chưa OCR xong) — lần
    này OCR K hồ sơ chưa OCR + C hồ sơ OCR lại"; force (Ép chạy lại) → OCR lại tất cả N, kết quả cũ của phiên vào _cu_<giờ>/.
    done_ids: mã hồ sơ lần này bỏ vì đã có trong danh sách đã làm (Biểu 1) — trừ khỏi K / C / N và nói số bỏ (14/11/2026: trước câu vẫn
    "lần này OCR 44 hồ sơ" khi cả 44 đều đã làm, ô Chờ OCR = 0). Không còn hồ sơ nào cần OCR → nói rõ ▶ Chạy chỉ bù phần còn thiếu.
    retry_ids: mã hồ sơ chọn OCR lại (Tùy chọn → OCR lại hồ sơ chọn, 14/11/2026) → thêm "+ L hồ sơ chọn OCR lại" (bỏ qua khi force)."""
    skipped = set(done_ids)
    total, done_count, retry_count = len(unit_status['ho_so']), len(unit_status['da_ocr']), len(retry_ids)
    pending_count = len([record_id for record_id in unit_status['chua_ocr'] if record_id not in skipped])
    unfinished_count = len([record_id for record_id in unit_status.get('chua_xong') or {} if record_id not in skipped])
    skipped_note = f' (bỏ {len(skipped)} hồ sơ đã làm — Biểu 1)' if skipped else ''
    retry_note = f' + {retry_count} hồ sơ chọn OCR lại' if retry_count else ''
    if force:
        return (f'Đơn vị có {total} hồ sơ — Ép chạy lại: OCR lại {"tất cả " if not skipped else ""}{total - len(skipped)} hồ sơ (cả {done_count} đã OCR){skipped_note}; kết '
                f'quả cũ của phiên {unit_status["phien"]} dời vào dot/{unit_status["phien"]}/_cu_<giờ>/ (không xóa)')
    if not pending_count and not unfinished_count and not retry_count:
        return (f'Đơn vị có {total} hồ sơ, {done_count} đã OCR — không có hồ sơ nào cần OCR{skipped_note}; ▶ Chạy chỉ bù bảng rà soát / tổng kết còn thiếu, '
                'không OCR, không tốn hạn mức')
    if unfinished_count:
        return f'Đơn vị có {total} hồ sơ, {done_count} đã OCR ({unfinished_count} chưa OCR xong) — lần này OCR {pending_count} hồ sơ chưa OCR + {unfinished_count} hồ sơ OCR lại{retry_note}{skipped_note}'
    return f'Đơn vị có {total} hồ sơ, {done_count} đã OCR — lần này OCR {pending_count} hồ sơ chưa OCR{retry_note}{skipped_note}'


def retryable_records(unit_status, session_code):
    """Hồ sơ của nguồn chọn OCR lại được (Bước 4 --ocr-lai, 14/11/2026): đã có kết quả ở CHÍNH phiên ma_dot, không thuộc "chưa OCR xong"
    (những hồ sơ đó OCR mới đã tự OCR lại)."""
    unfinished = unit_status.get('chua_xong') or {}
    return [record_id for record_id, sessions in (unit_status.get('da_ocr') or {}).items() if session_code in sessions and record_id not in unfinished]


def unit_summary(unit_status, session_code, force=False, done_list=None, retry_ids=()):
    """Ô số + câu của Bước 4 OCR mới một đơn vị (unit_status = config.unit_status có hồ sơ) — chung cho giao diện trên máy
    (/api/luong-ocr/ho-so-don-vi) và máy chủ trung tâm (trung_tam/may_tho.tinh_trang_ocr): ô Hồ sơ / Đã OCR / Chưa OCR xong / Đã làm
    (Biểu 1) / Có PDF mới / Chờ OCR. done_list: danh sách đã làm (da_lam.DaLam) khi không tích Kể cả hồ sơ đã làm, None = không lọc; ocr_lai:
    mã hồ sơ đang chọn OCR lại (khớp theo config.dossier_code_key, chỉ hồ sơ OCR lại được; bỏ qua khi force). → {'ma_ocr_lai', 'ma_pdf_moi',
    'o_so', 'cau' (chưa có phần ước thời gian, không chấm cuối), 'lam' [mã hồ sơ lần này OCR]}."""
    import config
    import da_lam
    retryable = retryable_records(unit_status, session_code)
    result = {'ma_ocr_lai': sorted(retryable, key=str.casefold), 'ma_pdf_moi': sorted(unit_status.get('thay') or {}, key=str.casefold)}
    unfinished_count = len(unit_status.get('chua_xong') or {})
    to_run = list(unit_status['ho_so']) if force else unit_status['chua_ocr'] + list(unit_status.get('chua_xong') or {})
    done_map = da_lam.split_by_code(done_list, to_run) if done_list is not None else {}
    to_run = [record_id for record_id in to_run if record_id not in done_map]
    wanted = {config.dossier_code_key(raw.strip()) for raw in retry_ids if raw.strip()}
    chosen = [] if force else [chosen_id for chosen_id in retryable if config.dossier_code_key(chosen_id) in wanted]
    to_run += chosen
    stat_boxes = [{'nhan': 'Hồ sơ', 'gia_tri': len(unit_status['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(unit_status['da_ocr'])}]
    if unfinished_count:
        stat_boxes.append({'nhan': 'Chưa OCR xong', 'gia_tri': unfinished_count, 'goi_y': 'Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ'})
    if done_map:
        stat_boxes.append({'nhan': 'Đã làm (Biểu 1)', 'gia_tri': len(done_map),
                     'goi_y': f'Hồ sơ có mã trong {done_list.name} — không OCR (Tùy chọn → Kể cả hồ sơ đã làm để OCR)'})
    if unit_status.get('thay'):
        stat_boxes.append({'nhan': 'Có PDF mới', 'gia_tri': len(unit_status['thay']),
                     'goi_y': 'Hồ sơ đã OCR mà thư mục nguồn có PDF bản đã OCR không có (ví dụ GT bổ sung sau) — OCR mới bỏ qua; '
                              'muốn đọc lại: Tùy chọn → OCR lại hồ sơ chọn'})
    stat_boxes.append({'nhan': 'Chờ OCR', 'gia_tri': len(to_run)})
    return {**result, 'o_so': stat_boxes, 'cau': unit_sentence(unit_status, force, done_map, chosen), 'lam': to_run}


def ddk_summary(unit_status, force=False):
    """Ô số + câu của Bước 4 OCR đơn ĐKĐĐ một thôn (unit_status = config.dkdd_status có hồ sơ) — chung cho giao diện trên máy
    (/api/luong-ocr/don-dkdd) và máy chủ trung tâm. → {'o_so', 'cau'}."""
    run_count = len(unit_status['ho_so']) if force else len(unit_status['chua_ocr'])
    return {'o_so': [{'nhan': 'Hồ sơ', 'gia_tri': len(unit_status['ho_so'])}, {'nhan': 'Đã OCR', 'gia_tri': len(unit_status['da_ocr'])},
                     {'nhan': 'Chờ OCR', 'gia_tri': run_count}],
            'cau': (f'Thôn có {len(unit_status["ho_so"])} hồ sơ đơn, {len(unit_status["da_ocr"])} đã OCR — lần này OCR {run_count} hồ sơ'
                    + (' (ép chạy lại)' if force else '') + '.')}


def _add_opt(args, flag, value):
    if value not in (None, ''):
        args += [flag, str(value)]


def _normalize_params(params):
    """Tham số gõ tay trên trang về NFC (mã phiên, tên sheet; TDP gộp cả khoảng trắng) trước khi dựng lệnh — script nhận cùng dạng
    với tên đã có trên đĩa. Đường dẫn file giữ nguyên (tên trên đĩa không được đổi dạng)."""
    config = paths.config
    params = {**params, **{key: config.nfc(params[key]) for key in ('run_id', 'dot', 'batch_id', 'da_xu_ly_sheet') if isinstance(params.get(key), str)}}
    for key in ('tdp', 'don_vi'):
        if isinstance(params.get(key), str):
            params[key] = ' '.join(config.nfc(params[key]).split())
    return params


def build_argv(stage, params):
    """Lệnh chạy một bước: như _build_argv.
    params['lenh_vua_xong'] (trang Chạy bước): argv của Bước 1 vừa xong trong runner — lệnh dựng ra trùng hẳn thì bỏ cảnh báo 'sẽ bị ghi
    đè' (chạy lại y hệt lệnh vừa tạo kết quả đó, rà soát T6-202); khác bất kỳ tham số nào thì vẫn cảnh báo (RV-1 của C4)."""
    params = _normalize_params(params)
    script, args, warn = _build_argv(stage, params)
    if stage == 1 and params.get('lenh_vua_xong') == [script, *args]:
        warn = [warning for warning in warn if not warning.startswith(STEP1_OVERWRITE_NOTE)]
    return script, args, warn


OWNER_FILTERS = {'co_chu': 'đã có chủ', 'can_quy_chu': 'cần quy chủ'}   # Bước 1, hai chế độ tách: --loc-chu → nhãn (như script Bước 1)


def _build_argv(stage, params):
    """params: dict tham số từ trang. Trả (script, args, warnings).
    Bước 0: params['luong'] ('excel' | 'ocr') → --luong và chỉ các đầu vào của luồng đó (luồng OCR: params['don_vi'] → --don-vi, script tự
    suy phiên ocr_<…> và thư mục nguồn); thiếu đầu vào chính thì vẫn dựng lệnh (nút Chạy luôn bấm được, script tự báo ✗), chỉ kèm
    cảnh báo. Không có params['luong'] → kiểm cả hai như dòng lệnh cũ.
    Bước 1: params['split_by_village'] → --tach-theo-thon --dot <phiên> (tách PHAN_LOAI_DAT đã có thành mỗi thôn một file);
    params['tach_theo_thon_cu'] → --tach-theo-thon-cu --dot <phiên> (mỗi thôn cũ một file); hai chế độ tách nhận params['loc_chu'] ('co_chu' |
    'can_quy_chu', khác thì mọi thửa) → --loc-chu <giá trị>.
    Bước 4: params['chi_tao_ra_soat'] / params['phan_tich_lai'] → --dot <phiên> + cờ đó (từ JSON đã có, không OCR); còn lại OCR mới theo đơn vị
    → --don-vi <tên> (script chỉ OCR hồ sơ chưa OCR), params['ghi_de'] (Ép chạy lại) → --ghi-de."""
    config = paths.config
    params = _normalize_params(params)
    args, warn = [], []
    script = STAGES[stage][0]
    if stage == 0:
        flow = params.get('luong')
        if flow:
            if flow not in FLOWS:
                raise ValueError(f'Luồng không hợp lệ: {flow}')
            args += ['--luong', flow]
        if flow != 'ocr':
            for key in ('moi', 'cu', 'da_xu_ly'):
                _add_opt(args, '--' + key.replace('_', '-'), params.get(key))
        if flow != 'excel':
            _add_opt(args, '--don-vi', params.get('don_vi'))
            _add_opt(args, '--incoming', params.get('incoming'))
        _add_opt(args, '--dot', params.get('dot') or params.get('run_id') or params.get('batch_id'))
        if flow != 'excel' and params.get('sap_xep') and (params.get('incoming') or params.get('don_vi')):
            args.append('--sap-xep')
        if flow != 'ocr' and params.get('da_xu_ly') and params.get('da_xu_ly_sheet') and params.get('da_xu_ly_sheet') != 'BIEU 01':
            _add_opt(args, '--da-xu-ly-sheet', params['da_xu_ly_sheet'])
        if flow == 'excel' and not params.get('moi'):
            warn.append('Chưa chọn File TDP mới — Bước 0 sẽ báo ✗ (luồng Excel bắt buộc có file này)')
        if flow == 'ocr' and not params.get('incoming') and not params.get('don_vi'):
            warn.append('Chưa có đơn vị OCR — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang; Bước 0 sẽ báo ✗ (luồng hồ sơ quét cần '
                        'hồ sơ để kiểm)')
    elif stage == 1:
        by_old_hamlet = bool(params.get('tach_theo_thon_cu'))
        if by_old_hamlet or params.get('tach_theo_thon'):    # chế độ Tách theo thôn (12/11/2026) / thôn cũ (13/11/2026): chỉ đọc kết quả Bước 1 đã có
            kind_label = 'thôn cũ' if by_old_hamlet else 'thôn'
            if not params.get('run_id'):
                raise ValueError(f'Tách theo {kind_label} cần mã phiên đã có kết quả Bước 1')
            classification_dir = config.batch_folder(params['run_id'])['CLASSIFICATION']
            if not (classification_dir / config.CLASSIFICATION_FILE).exists():
                raise ValueError('Địa bàn chưa có kết quả Bước 1 — chạy chế độ Phân loại trước')
            sheets_by_hamlet = config.read_sheet_villages()
            if not sheets_by_hamlet:
                raise ValueError(f'Chưa thôn nào khai tờ bản đồ — {config.declared_locality_sentence("to")}')
            if by_old_hamlet and not config.read_old_villages():
                raise ValueError(f'Chưa thôn nào khai thôn cũ — {config.declared_locality_sentence("thon_cu")}')
            args += ['--tach-theo-thon-cu' if by_old_hamlet else '--tach-theo-thon', '--dot', params['run_id']]
            owner_label = OWNER_FILTERS.get(params.get('loc_chu'))                # nhãn = hậu tố tên file của script (1_process_land_data.FILTER_OWNER)
            if owner_label:
                args += ['--loc-chu', params['loc_chu']]
            missing = [hamlet for hamlet in config.read_villages() if hamlet not in sheets_by_hamlet]
            if missing:
                warn.append(f'Thôn chưa khai tờ bản đồ (không có file): {", ".join(missing)}')
            pattern = f'* phân loại đất - {owner_label}.xlsx' if owner_label else '* phân loại đất.xlsx'
            if any((classification_dir / (config.CLASSIFICATION_BY_OLD_VILLAGE if by_old_hamlet else config.CLASSIFICATION_BY_VILLAGE)).glob(pattern)):
                warn.append(f'Đã có file tách theo {kind_label}' + (f' (chỉ thửa {owner_label})' if owner_label else '')
                            + f' — chạy lại ghi đè file của từng {kind_label}')
            return script, args, warn
        if not params.get('moi'):
            raise ValueError('Bước 1 cần file TDP mới')
        if not params.get('run_id'):
            raise ValueError('Bước 1 cần mã phiên')
        _add_opt(args, '--moi', params['moi'])
        _add_opt(args, '--cu', params.get('cu'))
        _add_opt(args, '--da-xu-ly', params.get('da_xu_ly'))
        if params.get('da_xu_ly_sheet') and params.get('da_xu_ly_sheet') != 'BIEU 01':
            _add_opt(args, '--da-xu-ly-sheet', params['da_xu_ly_sheet'])
        _add_opt(args, '--dot', params['run_id'])
        if not params.get('tdp'):
            raise ValueError('Bước 1 cần tên tổ dân phố')
        _add_opt(args, '--tdp', params['tdp'])
        # 16/11/2026 (người dùng: "bước 1 có kết quả thì cứ chạy luôn bước 2"): phân loại xong tự thêm thửa mới vào sổ theo dõi
        args.append('--roi-buoc-2')
        warn.append('Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên, bản cũ tự sao lưu')
        if (config.batch_folder(params['run_id'])['CLASSIFICATION'] / config.CLASSIFICATION_FILE).exists():
            warn.append(f'{STEP1_OVERWRITE_NOTE} — sẽ bị ghi đè')
            if mismatch := tdp_mismatch_warning(params['moi'], params['tdp'], config.accented_name(config.LOCALITY)[1]):
                warn.append(mismatch)
        if not params.get('cu'):                          # câu cho trang: tên ô trên trang, không phải tham số dòng lệnh (T6-107)
            warn.append('Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp')
        if not params.get('da_xu_ly'):
            warn.append('Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý')
    elif stage == 2:
        if not params.get('run_id'):
            raise ValueError('Bước 2 cần chọn phiên Bước 1')
        _add_opt(args, '--input', config.batch_folder(params['run_id'])['CLASSIFICATION'] / config.CLASSIFICATION_FILE)
        if paths.tracker_path().exists():
            warn.append('Sổ theo dõi đã có: dữ liệu nhập tay được giữ, chỉ thêm thửa mới; bản cũ tự sao lưu')
    elif stage == 4:
        if params.get('phan_tich_lai') or params.get('chi_tao_ra_soat'):     # từ JSON đã có của một phiên, không OCR
            if not params.get('batch_id'):
                raise ValueError('Bước 4 cần chọn phiên đã OCR')
            _add_opt(args, '--dot', params['batch_id'])
            args.append('--phan-tich-lai' if params.get('phan_tich_lai') else '--chi-tao-ra-soat')
            return script, args, warn
        unit = params.get('don_vi')                  # OCR mới theo đơn vị: phiên ocr_<đơn vị> và nguồn dau_vao/ho_so_quet/<đơn vị>/ do script suy
        if not unit:
            raise ValueError('Bước 4 cần đơn vị OCR — chọn một thôn để OCR ở ô Địa bàn làm việc đầu trang')
        if config.unit_error(unit):
            raise ValueError(config.unit_error(unit))
        _add_opt(args, '--don-vi', unit)
        is_ddk = params.get('loai') == 'ddk'              # đơn ĐKĐĐ chưa có GCN (05/11/2026): phiên ddk_<đơn vị>, nguồn bieu_mau_da_ky/<đơn vị>/
        if is_ddk:
            if not config.read_commune_code():
                raise ValueError(f'OCR đơn đăng ký cần mã xã của địa bàn — {config.declared_locality_sentence("ma_xa")}')
            args += ['--loai', 'ddk']
        engine = params.get('engine') or 'llm'
        if engine == 'tesseract' and not getattr(config, 'TESSERACT_ENABLED', False):
            raise ValueError('Tesseract đang tắt (config.TESSERACT_ENABLED = False): chỉ dùng engine llm')
        _add_opt(args, '--engine', engine)
        _add_opt(args, '--workers', params.get('workers'))
        if params.get('sap_xep') is False:
            args.append('--khong-sap-xep')
        if params.get('ke_ca_da_lam'):                 # ô "Kể cả hồ sơ đã làm (Biểu 1)" trong Tùy chọn (07/11/2026)
            args.append('--ke-ca-da-lam')
        if params.get('ghi_de'):
            session_code = config.dkdd_session_of(unit) if is_ddk else config.ocr_session_of(unit)
            args.append('--ghi-de')
            warn.append(f'Ép chạy lại: kết quả OCR cũ của phiên "{session_code}" (nếu có) được dời vào dot/{session_code}/_cu_<thời gian>/ (không xóa)'
                        f' rồi OCR lại tất cả hồ sơ của đơn vị {unit} '
                        '(tốn hạn mức); phiên cũ theo ngày để nguyên')
        elif params.get('ocr_lai') and not is_ddk:         # OCR lại hồ sơ chọn (14/11/2026) — Ép chạy lại đã OCR lại tất cả
            args += ['--ocr-lai', *params['ocr_lai']]
            warn.append(f'OCR lại {len(params["ocr_lai"])} hồ sơ chọn (tốn hạn mức): kết quả cũ của chúng dời vào _cu_<thời gian>/, dòng cũ chưa rà '
                        'soát đặt Loại bỏ, dòng đã rà soát giữ nguyên — xem lại cả dòng cũ lẫn dòng mới ở trang Rà soát OCR')
    elif stage == 5:
        session_codes = list(dict.fromkeys(params.get('batch_ids') or ([params['batch_id']] if params.get('batch_id') else [])))
        if not session_codes:
            raise ValueError('Bước 5 cần chọn phiên Bước 4' + (' — chọn ít nhất một thôn' if 'batch_ids' in params else ''))
        if len(session_codes) > 1:                          # báo cáo gom nhiều thôn: một --dot nhiều mã, bảng rà soát mới nhất của từng phiên
            args += ['--dot', *session_codes]
        else:
            _add_opt(args, '--dot', session_codes[0])
        if params.get('ra_soat') and len(session_codes) == 1:
            review_path = Path(params['ra_soat'])
            if not paths.config.is_main_table(review_path.name):
                _add_opt(args, '--ra-soat', review_path)
        if params.get('tach_chua_dat'):
            args.append('--tach-chua-dat')
            warn.append('Dòng chưa đạt chuẩn (chưa kiểm hoặc thiếu C/D/I/J) sẽ nằm ở sheet "Chưa đạt chuẩn", không có trong BIEU 01')
        if params.get('xuat_ho_so'):                   # 'theo-ho-so' | 'chung' (05/11/2026): chép file GCN/GT cạnh báo cáo
            _add_opt(args, '--xuat-ho-so', params['xuat_ho_so'])
        if params.get('thong_bao'):                    # Thông báo kết quả đăng ký đất đai của hồ sơ đơn ĐKĐĐ (16/11/2026)
            args.append('--thong-bao')
            if params.get('tb_so_dau'):
                _add_opt(args, '--tb-so-dau', params['tb_so_dau'])
            if params.get('tb_ngay'):
                _add_opt(args, '--tb-ngay', params['tb_ngay'])
        if params.get('pham_vi') == 'tat-ca':          # sổ bàn giao (14/11/2026): mặc định không xuất lại hồ sơ đã bàn giao
            args.append('--ke-ca-da-ban-giao')
            warn.append('Xuất cả hồ sơ đã bàn giao — báo cáo này có lại các hồ sơ đã mang đi bàn giao trước đây')
        elif params.get('pham_vi') == 'sua-sau-ban-giao':
            args.append('--chi-sua-sau-ban-giao')
    else:
        raise ValueError(f'Bước không hợp lệ: {stage}')
    return script, args, warn


def result_path(stage, params):
    """Nơi kết quả của một lần chạy sẽ nằm — ĐƯỜNG DẪN THẬT trên máy (máy chủ giữ để mở thư mục; ra giao diện thì
    qua paths.rel — gốc dữ liệu ngoài thư mục dự án không dựng lại được từ đường dẫn hiển thị, 12/11/2026); '' nếu bước không tạo file."""
    config = paths.config
    if stage == 1 and params.get('run_id'):
        return str(config.batch_folder(params['run_id'])['CLASSIFICATION'] / (config.CLASSIFICATION_BY_OLD_VILLAGE if params.get('tach_theo_thon_cu') else
                                                                config.CLASSIFICATION_BY_VILLAGE if params.get('tach_theo_thon') else config.CLASSIFICATION_FILE))
    if stage == 2:
        return str(paths.tracker_path())
    if stage == 4 and params.get('batch_id'):
        return str(config.batch_folder(params['batch_id'])['REVIEW'])
    if stage == 5 and len(params.get('batch_ids') or []) > 1:
        return str(config.OCR_REPORT_DIR)
    if stage == 5 and (params.get('batch_id') or params.get('batch_ids')):
        return str(config.batch_folder(params.get('batch_id') or params['batch_ids'][0])['REPORT'])
    return ''
