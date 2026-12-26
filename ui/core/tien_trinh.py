"""
Tiến độ và trạng thái cho hai trang Chạy bước (Excel / OCR; máy chủ giao diện ui/api/chay_buoc.py) — thuần Python, test bằng pytest:
- trang_thai_dot(ma_dot): bước nào đã có kết quả cho một đợt (stepper ✓ / ● / ○); trả đủ Bước 0–5, trang lấy các bước của luồng.
- doc_tien_do(lines, ...): đọc "i/N hồ sơ", pha đang chạy, ước thời gian còn lại từ log Bước 4 (dòng "• [i/N] …" của _done);
- tom_tat_log(lines): dòng ✗ cuối và dòng kết quả để hiện sau khi chạy; tom_tat_ocr_don_vi / cau_ket_qua_ocr_don_vi: Bước 4 theo đơn
  vị OCR thêm bao nhiêu hồ sơ, bỏ qua bao nhiêu hồ sơ đã có.
- uoc_thoi_gian_ocr(so_trang, workers): ước giây OCR trước khi chạy.
- gio_may(luc): mốc giờ ISO (giờ UTC hay giờ máy) → giờ máy dd/mm/yyyy HH:MM, dùng chung cho mọi trang.
"""

import re
from datetime import datetime
from pathlib import Path

from core import paths

RE_DONE = re.compile(r'•\s*\[(\d+)/(\d+)\]')                       # Bước 4: hồ sơ thứ i / N xong
RE_PHASE = re.compile(r'^\s*\[(\d+[a-z]?)\]\s*(.+)$')                 # "[2] Đọc và OCR 66 hồ sơ ..."
RE_END = re.compile(r'--- kết thúc, mã thoát (-?\d+) ---')
RE_LOI_PY = re.compile(r'^[A-Za-z_][\w.]*(Error|Exception|Exit)\b')  # dòng cuối traceback Python: "RuntimeError: …", "PermissionError: …"
SECONDS_PER_PAGE = 12          # LLM kể cả dò hướng + đọc lại viết tay (đo 22/10/2026)
PARALLEL_PAGES = 4          # config.LLM_PAGE_WORKERS

TEN_BUOC = {0: 'Kiểm tra', 1: 'Phân loại', 2: 'Sổ theo dõi', 4: 'OCR', 5: 'Báo cáo'}      # Bước 3 (đơn Word hàng loạt) gỡ 16/11/2026
SCRIPT_BUOC = {'0_kiem_tra': 0, '1_process_land_data': 1, '2_gcn_tracker': 2,
               '4_ocr_processor': 4, '5_export_ocr_report': 5, 'danh_gia_ocr': 4, 'xuat_ban_do': None, 'bao_cao_ngay': None}


def trang_thai_dot(ma_dot):
    """{bước: 'xong' | 'dang' | 'chua' | 'cu' | None} cho đợt `ma_dot` ở địa bàn đang chọn. Bước 0 không để lại kết quả → None;
    Bước 2 là sổ theo dõi dùng chung của địa bàn; Bước 5 'cu' = có báo cáo nhưng bảng rà soát đổi sau báo cáo mới nhất (REPORT_STALE_SECONDS)."""
    cfg = paths.config
    out = {0: None, 1: 'chua', 2: 'chua', 4: 'chua', 5: 'chua'}
    if not cfg.DIA_BAN or not ma_dot:
        return out
    td = cfg.thu_muc_dot(ma_dot)
    if (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).exists():
        out[1] = 'xong'
    if cfg.THEO_DOI_PATH and cfg.THEO_DOI_PATH.exists():
        out[2] = 'xong'
    if td['TONG_KET'].exists():
        out[4] = 'xong'
    elif td['MANIFEST'].exists() or td['HO_SO'].exists():
        out[4] = 'dang'
    reports = [p.stat().st_mtime for p in td['BAO_CAO'].glob('*.xlsx') if not p.name.startswith(('~$', '_'))] if td['BAO_CAO'].is_dir() else []
    if reports:
        reviews = [p.stat().st_mtime for p in cfg.cac_bang_ra_soat(td['DOT'])]
        out[5] = 'cu' if reviews and max(reviews) > max(reports) + REPORT_STALE_SECONDS else 'xong'
    return out


# Bước 5 'cu' (14/11/2026): phiên OCR dùng lâu dài (ocr_<thôn>), OCR thêm / rà soát tiếp sau khi xuất thì báo cáo cũ không còn đủ — trước
# thanh bước vẫn "Đã có kết quả" chỉ vì có file. Cũ = bảng rà soát (mọi ra_soat*: OCR mới nối dòng, trang Rà soát / Excel lưu) đổi sau báo
# cáo mới nhất quá REPORT_STALE_SECONDS giây — cùng quy tắc câu "việc tiếp theo" của trang Tiến độ (tien_do.viec_tiep_theo). Không xét
# tong_ket.json: Bước 4 ghi lại nó cả khi không có hồ sơ mới; bảng rà soát thì "không có gì đổi thì không ghi" (review.noi_review).
REPORT_STALE_SECONDS = 60


def bieu_tuong(trang_thai):
    return {'xong': '✓', 'dang': '●', 'chua': '○'}.get(trang_thai, '·')


# Thanh bước của trang Chạy bước (03/11/2026, người dùng yêu cầu làm rõ quy trình — thay ✓ ● ○ · bằng biểu tượng Material có màu):
# trạng thái → (màu, biểu tượng, chữ nhãn cạnh tiêu đề bước) — ui/api/chay_buoc.trang_thai_buoc. None = Bước 0 (chỉ kiểm, không có kết quả).
TRANG_THAI_BUOC = {'xong': ('green', 'check_circle', 'Đã có kết quả'), 'dang': ('orange', 'timelapse', 'Dở dang'),
                   'cu': ('orange', 'schedule', 'Báo cáo cũ — bảng rà soát đổi sau lần xuất gần nhất'),
                   'chua': ('gray', 'radio_button_unchecked', 'Chưa chạy'), None: ('gray', 'checklist', 'Chỉ kiểm tra, không tạo file')}
# Bước 0 (chỉ kiểm tra) xám thay xanh dương từ 04/11/2026 — giao diện kiểu ChatGPT chỉ giữ màu cho trạng thái có kết quả / dở dang.


def dinh_dang_giay(s):
    s = int(max(0, round(s)))
    if s < 60:
        return f'{s} giây'
    if s < 3600:
        return f'{s // 60} phút' + (f' {s % 60} giây' if s % 60 and s < 600 else '')
    return f'{s // 3600} giờ {(s % 3600) // 60} phút'


def gio_may(luc, dang='%d/%m/%Y %H:%M'):
    """Mốc giờ ISO → chuỗi theo giờ máy này (mặc định dd/mm/yyyy HH:MM — một định dạng cho mọi trang). Giờ UTC
    (đuôi Z) → đổi múi; giờ không múi (ghi bằng datetime.now() trên máy, ngày yyyy-mm-dd) giữ nguyên. Trống / sai
    dạng → ''. Trước 29/10/2026 vài trang cắt thẳng chuỗi UTC (lệch 7 giờ, có khi khác ngày — rà soát T6-105)."""
    try:
        t = datetime.fromisoformat(str(luc or '').replace('Z', '+00:00'))
    except ValueError:
        return ''
    return (t.astimezone() if t.tzinfo else t).strftime(dang)


def doc_tien_do(lines, giay_troi=None):
    """Đọc log (danh sách dòng hoặc chuỗi) → {'i', 'n', 'pha', 'xong', 'eta_giay', 'thong_diep'}.
    i/n từ dòng "• [i/N]" cuối cùng (Bước 4); pha từ dòng "[k] …" cuối; xong khi gặp "--- kết thúc" hoặc "✅".
    eta_giay = giay_troi / i × (n − i) khi biết giay_troi và i > 0."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    i = n = None
    phase = ''
    done = False
    for ln in lines:
        m = RE_DONE.search(ln)
        if m:
            i, n = int(m.group(1)), int(m.group(2))
        m = RE_PHASE.match(ln)
        if m:
            phase = m.group(2).strip().rstrip('.')
        if RE_END.search(ln) or ln.strip().startswith('✅'):
            done = True
    eta = None
    if giay_troi is not None and i and n and i < n:
        eta = giay_troi / i * (n - i)
    if i is not None and n:
        msg = f'{i}/{n} hồ sơ'
        if eta is not None:
            msg += f' — còn khoảng {dinh_dang_giay(eta)}'
    else:
        msg = phase or 'đang chạy'
    return {'i': i, 'n': n, 'pha': phase, 'xong': done, 'eta_giay': eta, 'thong_diep': msg}


def tom_tat_log(lines, so_loi=3):
    """{'loi': [tối đa 3 dòng ✗ cuối], 'ket_qua': [dòng ✅ và dòng thống kê ngay sau nó], 'ma_thoat': int|None}.
    Dòng lỗi = bắt đầu bằng ✗, có "Traceback", hoặc dòng cuối traceback "TênLỗi: thông điệp" (để khung lỗi hiện đúng câu giải thích)."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    errors = [ln.strip() for ln in lines
           if ln.strip().startswith('✗') or 'Traceback' in ln or ln.strip().startswith('Error') or RE_LOI_PY.match(ln.strip())]
    result, exit_code = [], None
    for k, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith('✅'):
            result = [s] + [x.strip() for x in lines[k + 1:k + 4] if x.strip() and not x.strip().startswith(('=', '-'))]
        m = RE_END.search(ln)
        if m:
            exit_code = int(m.group(1))
    return {'loi': errors[-so_loi:], 'ket_qua': result[:4], 'ma_thoat': exit_code}


RE_OCR_UNIT = re.compile(r'✅ HOÀN THÀNH OCR (?:ĐƠN ĐKĐĐ )?ĐƠN VỊ .+?: (\d+) hồ sơ mới')   # cả --loai ddk (05/11/2026)
RE_OCR_UNIT_SKIPPED = re.compile(r'Bỏ qua (\d+) hồ sơ đã OCR(?: \((\d+) có file khác bản đã OCR\))?; phiên (\S+) có (\d+) hồ sơ')
RE_ALREADY_OCR_IN_SESSION = re.compile(r'• (\d+) hồ sơ đã OCR ở phiên ')
RE_NO_NEW_CHANGED = re.compile(r'(\d+) hồ sơ đã OCR có PDF khác bản đã OCR bị bỏ qua')
RE_OCR_RETRY = re.compile(r'OCR lại (\d+) hồ sơ chưa OCR xong: (\d+) xong hẳn(?:, (\d+) vẫn còn trang chưa OCR được \((.*?)\) —)?'
                        r'(?:.*?, (\d+) lỗi khi OCR)?')


def tom_tat_ocr_don_vi(lines):
    """Bước 4 theo đơn vị (--don-vi) vừa xong → {'moi': hồ sơ vừa OCR, 'bo_qua': đã OCR nên bỏ qua, 'thay': trong đó có PDF khác bản
    đã OCR, 'phien', 'tong': hồ sơ của phiên} đọc từ khối ✅ cuối log; có hồ sơ OCR lại (chưa OCR xong — RV-4) thì thêm 'lai' (số hồ
    sơ), 'lai_xong', 'lai_con' (vẫn còn trang lỗi), 'lai_ds' (chữ "<Mã>: N trang, đã OCR lại K lần; …"), 'lai_loi'; "KHÔNG CÓ HỒ SƠ
    MỚI" → 'moi' 0, 'bo_qua' cộng các dòng "• N hồ sơ đã OCR ở phiên …", 'thay' từ chính dòng ✅ đó; log không phải OCR theo đơn vị → None."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    out = None
    for ln in lines:
        if m := RE_OCR_UNIT.search(ln):
            out = {'moi': int(m.group(1)), 'bo_qua': 0, 'thay': 0, 'phien': '', 'tong': None}
        elif out is not None and (m := RE_OCR_UNIT_SKIPPED.search(ln)):
            out.update(bo_qua=int(m.group(1)), thay=int(m.group(2) or 0), phien=m.group(3), tong=int(m.group(4)))
        elif out is not None and (m := RE_OCR_RETRY.search(ln)):
            out.update(lai=int(m.group(1)), lai_xong=int(m.group(2)), lai_con=int(m.group(3) or 0), lai_ds=m.group(4) or '',
                       lai_loi=int(m.group(5) or 0))
        elif '✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR' in ln:
            mt = RE_NO_NEW_CHANGED.search(ln)
            out = {'moi': 0, 'bo_qua': sum(int(m.group(1)) for x in lines if (m := RE_ALREADY_OCR_IN_SESSION.search(x))),
                   'thay': int(mt.group(1)) if mt else 0, 'phien': '', 'tong': None}
    return out


def cau_ket_qua_ocr_don_vi(kq):
    """Câu kết quả Bước 4 theo đơn vị cho khung "xong" của trang Chạy bước OCR (từ tom_tat_ocr_don_vi). Hồ sơ đã OCR có PDF khác bản
    đã OCR (bổ sung GT sau…) được nói rõ ở cả nhánh không có hồ sơ mới — chỉ Ép chạy lại mới OCR chúng (rà soát RV-6). Hồ sơ OCR lại
    (chưa OCR xong): bao nhiêu xong hẳn, bao nhiêu vẫn còn trang lỗi — hồ sơ nào, đã OCR lại mấy lần, lần sau bấm sẽ thử lại (RV-4)."""
    changed = (f' {kq["thay"]} hồ sơ đã OCR có PDF khác bản đã OCR (dòng ⚠ trong Log) bị bỏ qua — file mới của chúng CHƯA được OCR; muốn OCR '
            'lại: tích Ép chạy lại (cả đơn vị).' if kq['thay'] else '')
    retry = (f' OCR lại {kq["lai"]} hồ sơ chưa OCR xong: {kq["lai_xong"]} xong hẳn'
           + (f', {kq["lai_con"]} vẫn còn trang chưa OCR được ({kq["lai_ds"]}) — lần sau bấm ▶ Chạy (OCR mới) sẽ thử lại' if kq['lai_con']
              else '')
           + (f', {kq["lai_loi"]} lỗi khi OCR (dòng ✗ trong Log)' if kq['lai_loi'] else '') + '.' if kq.get('lai') else '')
    session = f' — phiên {kq["phien"]} có {kq["tong"]} hồ sơ' if kq['phien'] else ''
    if not kq['moi'] and retry:
        return f'Không có hồ sơ mới; bỏ qua {kq["bo_qua"]} hồ sơ đã có{session}.' + retry + changed
    if not kq['moi']:
        return (f'Không có hồ sơ mới cần OCR — bỏ qua {kq["bo_qua"]} hồ sơ đã có.' + changed + ' Tải thêm hồ sơ của đơn vị rồi bấm ▶ Chạy '
                'lần nữa (chỉ hồ sơ chưa OCR được làm).')
    return f'Đã OCR thêm {kq["moi"]} hồ sơ, bỏ qua {kq["bo_qua"]} đã có{session}.' + retry + changed


def uoc_thoi_gian_ocr(so_trang, workers, giay_moi_trang=SECONDS_PER_PAGE, trang_song_song=PARALLEL_PAGES):
    """Giây OCR ước tính cho so_trang trang với `workers` hồ sơ song song (mỗi hồ sơ gửi trang_song_song trang cùng lúc)."""
    if not so_trang:
        return 0
    return so_trang * giay_moi_trang / max(1, workers * trang_song_song)
