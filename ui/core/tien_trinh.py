"""
Tiến độ và trạng thái cho hai trang Chạy bước (Excel / OCR; máy chủ giao diện ui/api/chay_buoc.py) — thuần Python, test bằng pytest:
- batch_stage_status(batch_code): bước nào đã có kết quả cho một đợt (stepper ✓ / ● / ○); trả đủ Bước 0–5, trang lấy các bước của luồng.
- parse_progress_log(lines, ...): đọc "i/N hồ sơ", pha đang chạy, ước thời gian còn lại từ log Bước 4 (dòng "• [i/N] …" của _done);
- summarize_log(lines): dòng ✗ cuối và dòng kết quả để hiện sau khi chạy; summarize_unit_ocr_log / unit_ocr_result_message: Bước 4 theo đơn
  vị OCR thêm bao nhiêu hồ sơ, bỏ qua bao nhiêu hồ sơ đã có.
- estimate_ocr_seconds(page_count, workers): ước giây OCR trước khi chạy.
- format_local_time(moment): mốc giờ ISO (giờ UTC hay giờ máy) → giờ máy dd/mm/yyyy HH:MM, dùng chung cho mọi trang.
"""

import re
from datetime import datetime
from pathlib import Path

from core import paths

RE_DONE = re.compile(r'•\s*\[(\d+)/(\d+)\]')                       # Bước 4: hồ sơ thứ i / N xong
RE_PHASE = re.compile(r'^\s*\[(\d+[a-z]?)\]\s*(.+)$')                 # "[2] Đọc và OCR 66 hồ sơ ..."
RE_END = re.compile(r'--- kết thúc, mã thoát (-?\d+) ---')
PYTHON_ERROR_RE = re.compile(r'^[A-Za-z_][\w.]*(Error|Exception|Exit)\b')  # dòng cuối traceback Python: "RuntimeError: …", "PermissionError: …"
SECONDS_PER_PAGE = 12          # LLM kể cả dò hướng + đọc lại viết tay (đo 22/10/2026)
PARALLEL_PAGES = 4          # config.LLM_PAGE_WORKERS

STAGE_LABELS = {0: 'Kiểm tra', 1: 'Phân loại', 2: 'Sổ theo dõi', 4: 'OCR', 5: 'Báo cáo'}      # Bước 3 (đơn Word hàng loạt) gỡ 16/11/2026
SCRIPT_STAGES = {'0_kiem_tra': 0, '1_process_land_data': 1, '2_gcn_tracker': 2,
               '4_ocr_processor': 4, '5_export_ocr_report': 5, 'danh_gia_ocr': 4, 'xuat_ban_do': None, 'bao_cao_ngay': None}


def batch_stage_status(batch_code):
    """{bước: 'xong' | 'dang' | 'chua' | 'cu' | None} cho đợt `batch_code` ở địa bàn đang chọn. Bước 0 không để lại kết quả → None;
    Bước 2 là sổ theo dõi dùng chung của địa bàn; Bước 5 'cu' = có báo cáo nhưng bảng rà soát đổi sau báo cáo mới nhất (REPORT_STALE_SECONDS)."""
    config = paths.config
    out = {0: None, 1: 'chua', 2: 'chua', 4: 'chua', 5: 'chua'}
    if not config.LOCALITY or not batch_code:
        return out
    batch = config.batch_folder(batch_code)
    if (batch['CLASSIFICATION'] / config.CLASSIFICATION_FILE).exists():
        out[1] = 'xong'
    if config.TRACKING_PATH and config.TRACKING_PATH.exists():
        out[2] = 'xong'
    if batch['SUMMARY'].exists():
        out[4] = 'xong'
    elif batch['MANIFEST'].exists() or batch['DOSSIER'].exists():
        out[4] = 'dang'
    reports = [path.stat().st_mtime for path in batch['REPORT'].glob('*.xlsx') if not path.name.startswith(('~$', '_'))] if batch['REPORT'].is_dir() else []
    if reports:
        reviews = [path.stat().st_mtime for path in config.review_tables(batch['BATCH'])]
        out[5] = 'cu' if reviews and max(reviews) > max(reports) + REPORT_STALE_SECONDS else 'xong'
    return out


# Bước 5 'cu' (14/11/2026): phiên OCR dùng lâu dài (ocr_<thôn>), OCR thêm / rà soát tiếp sau khi xuất thì báo cáo cũ không còn đủ — trước
# thanh bước vẫn "Đã có kết quả" chỉ vì có file. Cũ = bảng rà soát (mọi ra_soat*: OCR mới nối dòng, trang Rà soát / Excel lưu) đổi sau báo
# cáo mới nhất quá REPORT_STALE_SECONDS giây — cùng quy tắc câu "việc tiếp theo" của trang Tiến độ (tien_do.viec_tiep_theo). Không xét
# total_result.json: Bước 4 ghi lại nó cả khi không có hồ sơ mới; bảng rà soát thì "không có gì đổi thì không ghi" (review.append_review).
REPORT_STALE_SECONDS = 60


def status_symbol(status):
    return {'xong': '✓', 'dang': '●', 'chua': '○'}.get(status, '·')


# Thanh bước của trang Chạy bước (03/11/2026, người dùng yêu cầu làm rõ quy trình — thay ✓ ● ○ · bằng biểu tượng Material có màu):
# trạng thái → (màu, biểu tượng, chữ nhãn cạnh tiêu đề bước) — ui/api/chay_buoc.trang_thai_buoc. None = Bước 0 (chỉ kiểm, không có kết quả).
STAGE_STATUS_STYLES = {'xong': ('green', 'check_circle', 'Đã có kết quả'), 'dang': ('orange', 'timelapse', 'Dở dang'),
                   'cu': ('orange', 'schedule', 'Báo cáo cũ — bảng rà soát đổi sau lần xuất gần nhất'),
                   'chua': ('gray', 'radio_button_unchecked', 'Chưa chạy'), None: ('gray', 'checklist', 'Chỉ kiểm tra, không tạo file')}
# Bước 0 (chỉ kiểm tra) xám thay xanh dương từ 04/11/2026 — giao diện kiểu ChatGPT chỉ giữ màu cho trạng thái có kết quả / dở dang.


def format_duration(seconds):
    seconds = int(max(0, round(seconds)))
    if seconds < 60:
        return f'{seconds} giây'
    if seconds < 3600:
        return f'{seconds // 60} phút' + (f' {seconds % 60} giây' if seconds % 60 and seconds < 600 else '')
    return f'{seconds // 3600} giờ {(seconds % 3600) // 60} phút'


def format_local_time(moment, fmt='%d/%m/%Y %H:%M'):
    """Mốc giờ ISO → chuỗi theo giờ máy này (mặc định dd/mm/yyyy HH:MM — một định dạng cho mọi trang). Giờ UTC
    (đuôi Z) → đổi múi; giờ không múi (ghi bằng datetime.now() trên máy, ngày yyyy-mm-dd) giữ nguyên. Trống / sai
    dạng → ''. Trước 29/10/2026 vài trang cắt thẳng chuỗi UTC (lệch 7 giờ, có khi khác ngày — rà soát T6-105)."""
    try:
        parsed = datetime.fromisoformat(str(moment or '').replace('Z', '+00:00'))
    except ValueError:
        return ''
    return (parsed.astimezone() if parsed.tzinfo else parsed).strftime(fmt)


def parse_progress_log(lines, elapsed_seconds=None):
    """Đọc log (danh sách dòng hoặc chuỗi) → {'i', 'n', 'pha', 'xong', 'eta_giay', 'thong_diep'}.
    i/n từ dòng "• [i/N]" cuối cùng (Bước 4); pha từ dòng "[k] …" cuối; xong khi gặp "--- kết thúc" hoặc "✅".
    eta_giay = elapsed_seconds / i × (n − i) khi biết elapsed_seconds và i > 0."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    current = total = None
    phase = ''
    done = False
    for line in lines:
        match = RE_DONE.search(line)
        if match:
            current, total = int(match.group(1)), int(match.group(2))
        match = RE_PHASE.match(line)
        if match:
            phase = match.group(2).strip().rstrip('.')
        if RE_END.search(line) or line.strip().startswith('✅'):
            done = True
    eta = None
    if elapsed_seconds is not None and current and total and current < total:
        eta = elapsed_seconds / current * (total - current)
    if current is not None and total:
        message = f'{current}/{total} hồ sơ'
        if eta is not None:
            message += f' — còn khoảng {format_duration(eta)}'
    else:
        message = phase or 'đang chạy'
    return {'i': current, 'n': total, 'pha': phase, 'xong': done, 'eta_giay': eta, 'thong_diep': message}


def summarize_log(lines, max_errors=3):
    """{'loi': [tối đa 3 dòng ✗ cuối], 'ket_qua': [dòng ✅ và dòng thống kê ngay sau nó], 'ma_thoat': int|None}.
    Dòng lỗi = bắt đầu bằng ✗, có "Traceback", hoặc dòng cuối traceback "TênLỗi: thông điệp" (để khung lỗi hiện đúng câu giải thích)."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    errors = [line.strip() for line in lines
           if line.strip().startswith('✗') or 'Traceback' in line or line.strip().startswith('Error') or PYTHON_ERROR_RE.match(line.strip())]
    result, exit_code = [], None
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith('✅'):
            result = [stripped] + [extra.strip() for extra in lines[index + 1:index + 4] if extra.strip() and not extra.strip().startswith(('=', '-'))]
        match = RE_END.search(line)
        if match:
            exit_code = int(match.group(1))
    return {'loi': errors[-max_errors:], 'ket_qua': result[:4], 'ma_thoat': exit_code}


RE_OCR_UNIT = re.compile(r'✅ HOÀN THÀNH OCR (?:ĐƠN ĐKĐĐ )?ĐƠN VỊ .+?: (\d+) hồ sơ mới')   # cả --loai ddk (05/11/2026)
RE_OCR_UNIT_SKIPPED = re.compile(r'Bỏ qua (\d+) hồ sơ đã OCR(?: \((\d+) có file khác bản đã OCR\))?; phiên (\S+) có (\d+) hồ sơ')
RE_ALREADY_OCR_IN_SESSION = re.compile(r'• (\d+) hồ sơ đã OCR ở phiên ')
RE_NO_NEW_CHANGED = re.compile(r'(\d+) hồ sơ đã OCR có PDF khác bản đã OCR bị bỏ qua')
RE_OCR_RETRY = re.compile(r'OCR lại (\d+) hồ sơ chưa OCR xong: (\d+) xong hẳn(?:, (\d+) vẫn còn trang chưa OCR được \((.*?)\) —)?'
                        r'(?:.*?, (\d+) lỗi khi OCR)?')


def summarize_unit_ocr_log(lines):
    """Bước 4 theo đơn vị (--don-vi) vừa xong → {'moi': hồ sơ vừa OCR, 'bo_qua': đã OCR nên bỏ qua, 'thay': trong đó có PDF khác bản
    đã OCR, 'phien', 'tong': hồ sơ của phiên} đọc từ khối ✅ cuối log; có hồ sơ OCR lại (chưa OCR xong — RV-4) thì thêm 'lai' (số hồ
    sơ), 'lai_xong', 'lai_con' (vẫn còn trang lỗi), 'lai_ds' (chữ "<Mã>: N trang, đã OCR lại K lần; …"), 'lai_loi'; "KHÔNG CÓ HỒ SƠ
    MỚI" → 'moi' 0, 'bo_qua' cộng các dòng "• N hồ sơ đã OCR ở phiên …", 'thay' từ chính dòng ✅ đó; log không phải OCR theo đơn vị → None."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    out = None
    for line in lines:
        if match := RE_OCR_UNIT.search(line):
            out = {'moi': int(match.group(1)), 'bo_qua': 0, 'thay': 0, 'phien': '', 'tong': None}
        elif out is not None and (match := RE_OCR_UNIT_SKIPPED.search(line)):
            out.update(bo_qua=int(match.group(1)), thay=int(match.group(2) or 0), phien=match.group(3), tong=int(match.group(4)))
        elif out is not None and (match := RE_OCR_RETRY.search(line)):
            out.update(lai=int(match.group(1)), lai_xong=int(match.group(2)), lai_con=int(match.group(3) or 0), lai_ds=match.group(4) or '',
                       lai_loi=int(match.group(5) or 0))
        elif '✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR' in line:
            changed_match = RE_NO_NEW_CHANGED.search(line)
            out = {'moi': 0, 'bo_qua': sum(int(match.group(1)) for other_line in lines if (match := RE_ALREADY_OCR_IN_SESSION.search(other_line))),
                   'thay': int(changed_match.group(1)) if changed_match else 0, 'phien': '', 'tong': None}
    return out


def unit_ocr_result_message(summary):
    """Câu kết quả Bước 4 theo đơn vị cho khung "xong" của trang Chạy bước OCR (từ summarize_unit_ocr_log). Hồ sơ đã OCR có PDF khác bản
    đã OCR (bổ sung GT sau…) được nói rõ ở cả nhánh không có hồ sơ mới — chỉ Ép chạy lại mới OCR chúng (rà soát RV-6). Hồ sơ OCR lại
    (chưa OCR xong): bao nhiêu xong hẳn, bao nhiêu vẫn còn trang lỗi — hồ sơ nào, đã OCR lại mấy lần, lần sau bấm sẽ thử lại (RV-4)."""
    changed = (f' {summary["thay"]} hồ sơ đã OCR có PDF khác bản đã OCR (dòng ⚠ trong Log) bị bỏ qua — file mới của chúng CHƯA được OCR; muốn OCR '
            'lại: tích Ép chạy lại (cả đơn vị).' if summary['thay'] else '')
    retry = (f' OCR lại {summary["lai"]} hồ sơ chưa OCR xong: {summary["lai_xong"]} xong hẳn'
           + (f', {summary["lai_con"]} vẫn còn trang chưa OCR được ({summary["lai_ds"]}) — lần sau bấm ▶ Chạy (OCR mới) sẽ thử lại' if summary['lai_con']
              else '')
           + (f', {summary["lai_loi"]} lỗi khi OCR (dòng ✗ trong Log)' if summary['lai_loi'] else '') + '.' if summary.get('lai') else '')
    session = f' — phiên {summary["phien"]} có {summary["tong"]} hồ sơ' if summary['phien'] else ''
    if not summary['moi'] and retry:
        return f'Không có hồ sơ mới; bỏ qua {summary["bo_qua"]} hồ sơ đã có{session}.' + retry + changed
    if not summary['moi']:
        return (f'Không có hồ sơ mới cần OCR — bỏ qua {summary["bo_qua"]} hồ sơ đã có.' + changed + ' Tải thêm hồ sơ của đơn vị rồi bấm ▶ Chạy '
                'lần nữa (chỉ hồ sơ chưa OCR được làm).')
    return f'Đã OCR thêm {summary["moi"]} hồ sơ, bỏ qua {summary["bo_qua"]} đã có{session}.' + retry + changed


def estimate_ocr_seconds(page_count, workers, seconds_per_page=SECONDS_PER_PAGE, parallel_pages=PARALLEL_PAGES):
    """Giây OCR ước tính cho page_count trang với `workers` hồ sơ song song (mỗi hồ sơ gửi parallel_pages trang cùng lúc)."""
    if not page_count:
        return 0
    return page_count * seconds_per_page / max(1, workers * parallel_pages)
