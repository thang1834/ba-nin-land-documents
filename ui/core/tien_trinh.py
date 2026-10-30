"""
Tiến độ và trạng thái cho hai trang Chạy bước (Excel / OCR, thân chung ui/trang/chay_buoc.py) — thuần Python, test bằng pytest:
- trang_thai_dot(ma_dot): bước nào đã có kết quả cho một đợt (stepper ✓ / ● / ○); trả đủ Bước 0–5, trang lấy các bước của luồng.
- doc_tien_do(lines, ...): đọc "i/N hồ sơ", pha đang chạy, ước thời gian còn lại từ log Bước 4 (dòng "• [i/N] …" của _done);
  việc chạy qua bộ chạy kho thêm pha Kéo về / Chạy / Đẩy lên / Kiểm (dòng mốc "[kho] …"), thanh_pha_kho vẽ dải pha đó.
- tom_tat_log(lines): dòng ✗ cuối và dòng kết quả để hiện sau khi chạy; tom_tat_ocr_don_vi / cau_ket_qua_ocr_don_vi: Bước 4 theo đơn
  vị OCR thêm bao nhiêu hồ sơ, bỏ qua bao nhiêu hồ sơ đã có.
- lich_su_log(thu_muc): các lần chạy trước từ data/_he_thong/log_giao_dien/<yyyymmdd_HHMMSS>_<script>.log (Bước 0 kèm luồng
  đọc từ tiêu đề log "— LUỒNG EXCEL ĐẤT ĐAI" / "— LUỒNG HỒ SƠ QUÉT").
- uoc_thoi_gian_ocr(so_trang, workers): ước giây OCR trước khi chạy.
- gio_may(luc): mốc giờ ISO (giờ Drive UTC hay giờ máy) → giờ máy dd/mm/yyyy HH:MM, dùng chung cho mọi trang.
"""

import re
from datetime import datetime
from pathlib import Path

from core import paths

RE_DONE = re.compile(r'•\s*\[(\d+)/(\d+)\]')                       # Bước 4: hồ sơ thứ i / N xong
RE_PHA = re.compile(r'^\s*\[(\d+[a-z]?)\]\s*(.+)$')                 # "[2] Đọc và OCR 66 hồ sơ ..."
RE_KET_THUC = re.compile(r'--- kết thúc, mã thoát (-?\d+) ---')
RE_TEN_LOG = re.compile(r'^(\d{8}_\d{6})_(.+)\.log$')
RE_KHO = re.compile(r'\[kho\] Chạy (\S+?)\.py')                       # dòng đầu log của bộ chạy kho (scripts/chay_tren_kho.py)
# Dòng mốc của bộ chạy kho → pha bắt đầu SAU dòng đó: "Chạy …" in lúc mở đầu (rồi giữ khóa, kéo đầu vào), "✓ Kéo về N file" lúc kéo
# xong (script chạy ngay sau), "Script xong" (rồi đẩy), "✓ Đẩy lên: …" (rồi kiểm sha256), "✓ Kiểm trên kho: khớp" (rồi ghi
# TRANG_THAI, đề nghị chuyển sở hữu, xóa vùng tạm).
RE_PHA_KHO = re.compile(r'^\[kho\] (?:[✓⚠] )?(Chạy|Kéo về|Script xong|Đẩy lên|Kiểm trên kho)\b')
PHA_THEO_DONG_KHO = {'Chạy': 'keo', 'Kéo về': 'chay', 'Script xong': 'day', 'Đẩy lên': 'kiem', 'Kiểm trên kho': 'don'}
PHA_KHO = (('keo', 'Kéo về'), ('chay', 'Chạy'), ('day', 'Đẩy lên'), ('kiem', 'Kiểm'))     # 'don': cả bốn xong, bộ chạy đang dọn
MO_TA_PHA_KHO = {'keo': 'kéo đầu vào từ kho về máy', 'day': 'đẩy kết quả lên kho', 'kiem': 'kiểm kết quả trên kho',
                 'don': 'ghi trạng thái phiên, dọn vùng tạm'}
RE_LUONG = re.compile(r'LUỒNG (EXCEL|HỒ SƠ QUÉT)')                  # tiêu đề log Bước 0 chạy cho một luồng (0_kiem_tra.py --luong)
RE_LOI_PY = re.compile(r'^[A-Za-z_][\w.]*(Error|Exception|Exit)\b')  # dòng cuối traceback Python: "RuntimeError: …", "PermissionError: …"
LUONG_THEO_TIEU_DE = {'EXCEL': 'excel', 'HỒ SƠ QUÉT': 'ocr'}
GIAY_MOI_TRANG = 12          # LLM kể cả dò hướng + đọc lại viết tay (đo 22/10/2026)
TRANG_SONG_SONG = 4          # config.LLM_PAGE_WORKERS

TEN_BUOC = {0: 'Kiểm tra', 1: 'Phân loại', 2: 'Sổ theo dõi', 3: 'Đơn Word', 4: 'OCR', 5: 'Báo cáo'}
SCRIPT_BUOC = {'0_kiem_tra': 0, '1_process_land_data': 1, '2_gcn_tracker': 2, '3_generate_forms': 3,
               '4_ocr_processor': 4, '5_export_ocr_report': 5, 'danh_gia_ocr': 4, 'xuat_ban_do': None, 'bao_cao_ngay': None}


def mo_goi_kho(argv):
    """argv của runner [script, *args]: việc chạy qua bộ chạy kho (chay_tren_kho.py --buoc N -- <script> …) → argv của script bên trong."""
    if argv and Path(str(argv[0])).stem == 'chay_tren_kho' and '--' in argv:
        return list(argv[argv.index('--') + 1:])
    return list(argv)


def trang_thai_dot(ma_dot):
    """{bước: 'xong' | 'dang' | 'chua' | None} cho đợt `ma_dot` ở địa bàn đang chọn. Bước 0 không để lại kết quả → None;
    Bước 2 là sổ theo dõi dùng chung của địa bàn."""
    cfg = paths.config
    out = {0: None, 1: 'chua', 2: 'chua', 3: 'chua', 4: 'chua', 5: 'chua'}
    if not cfg.DIA_BAN or not ma_dot:
        return out
    if paths.tren_kho():                       # chế độ kho: xét phiên trên kho
        from core import kho_ui
        return kho_ui.trang_thai_phien(ma_dot)
    td = cfg.thu_muc_dot(ma_dot)
    if (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).exists():
        out[1] = 'xong'
    if cfg.THEO_DOI_PATH and cfg.THEO_DOI_PATH.exists():
        out[2] = 'xong'
    bm = td['BIEU_MAU']
    if bm.exists() and (any(bm.glob('*/*.docx')) or any(bm.glob('LY_DO_CHUA_TAO*.xlsx'))):
        out[3] = 'xong'
    if td['TONG_KET'].exists():
        out[4] = 'xong'
    elif td['MANIFEST'].exists() or td['HO_SO'].exists():
        out[4] = 'dang'
    if td['BAO_CAO'].exists() and any(td['BAO_CAO'].glob('*.xlsx')):
        out[5] = 'xong'
    return out


def bieu_tuong(trang_thai):
    return {'xong': '✓', 'dang': '●', 'chua': '○'}.get(trang_thai, '·')


def dinh_dang_giay(s):
    s = int(max(0, round(s)))
    if s < 60:
        return f'{s} giây'
    if s < 3600:
        return f'{s // 60} phút' + (f' {s % 60} giây' if s % 60 and s < 600 else '')
    return f'{s // 3600} giờ {(s % 3600) // 60} phút'


def gio_may(luc, dang='%d/%m/%Y %H:%M'):
    """Mốc giờ ISO → chuỗi theo giờ máy này (mặc định dd/mm/yyyy HH:MM — một định dạng cho mọi trang). Giờ của Drive / khóa / bản ghi
    dung lượng là UTC (đuôi Z) → đổi múi; giờ không múi (ghi bằng datetime.now() trên máy, ngày yyyy-mm-dd) giữ nguyên. Trống / sai
    dạng → ''. Trước 29/10/2026 vài trang cắt thẳng chuỗi UTC (lệch 7 giờ, có khi khác ngày — rà soát T6-105)."""
    try:
        t = datetime.fromisoformat(str(luc or '').replace('Z', '+00:00'))
    except ValueError:
        return ''
    return (t.astimezone() if t.tzinfo else t).strftime(dang)


def doc_tien_do(lines, giay_troi=None, kho=False):
    """Đọc log (danh sách dòng hoặc chuỗi) → {'i', 'n', 'pha', 'pha_kho', 'xong', 'eta_giay', 'thong_diep'}.
    i/n từ dòng "• [i/N]" cuối cùng (Bước 4); pha từ dòng "[k] …" cuối; xong khi gặp "--- kết thúc" hoặc "✅".
    pha_kho (việc chạy qua bộ chạy kho): 'keo' | 'chay' | 'day' | 'kiem' | 'don' theo dòng mốc "[kho] …" cuối (PHA_THEO_DONG_KHO);
    kho=True mà đoạn log không còn dòng mốc nào → 'chay' (script in nhiều, dòng đầu đã trôi khỏi đoạn đang xem), log trống → 'keo'.
    Ngoài pha 'chay', thong_diep là việc bộ chạy đang làm (MO_TA_PHA_KHO) thay cho pha cuối của script.
    eta_giay = giay_troi / i × (n − i) khi biết giay_troi và i > 0."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    i = n = None
    pha = ''
    pha_kho = None
    xong = False
    for ln in lines:
        m = RE_DONE.search(ln)
        if m:
            i, n = int(m.group(1)), int(m.group(2))
        m = RE_PHA.match(ln)
        if m:
            pha = m.group(2).strip().rstrip('.')
        m = RE_PHA_KHO.match(ln)
        if m:
            pha_kho = PHA_THEO_DONG_KHO[m.group(1)]
        if RE_KET_THUC.search(ln) or ln.strip().startswith('✅'):
            xong = True
    if kho and pha_kho is None:
        pha_kho = 'chay' if any(ln.strip() for ln in lines) else 'keo'
    eta = None
    if giay_troi is not None and i and n and i < n:
        eta = giay_troi / i * (n - i)
    if pha_kho in MO_TA_PHA_KHO:
        msg = MO_TA_PHA_KHO[pha_kho]
    elif i is not None and n:
        msg = f'{i}/{n} hồ sơ'
        if eta is not None:
            msg += f' — còn khoảng {dinh_dang_giay(eta)}'
    else:
        msg = pha or 'đang chạy'
    return {'i': i, 'n': n, 'pha': pha, 'pha_kho': pha_kho, 'xong': xong, 'eta_giay': eta, 'thong_diep': msg}


def thanh_pha_kho(pha_kho):
    """Dải pha của bộ chạy kho cho khung đang chạy: '✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm' ('don': cả bốn ✓)."""
    hien = len(PHA_KHO) if pha_kho == 'don' else [k for k, _ in PHA_KHO].index(pha_kho)
    return ' → '.join(f'{bieu_tuong("xong" if j < hien else "dang" if j == hien else "chua")} {ten}'
                      for j, (_, ten) in enumerate(PHA_KHO))


def tom_tat_log(lines, so_loi=3):
    """{'loi': [tối đa 3 dòng ✗ cuối], 'ket_qua': [dòng ✅ và dòng thống kê ngay sau nó], 'ma_thoat': int|None}.
    Dòng lỗi = bắt đầu bằng ✗, có "Traceback", hoặc dòng cuối traceback "TênLỗi: thông điệp" (để khung lỗi hiện đúng câu giải thích)."""
    if isinstance(lines, str):
        lines = lines.split('\n')
    loi = [ln.strip() for ln in lines
           if ln.strip().startswith('✗') or 'Traceback' in ln or ln.strip().startswith('Error') or RE_LOI_PY.match(ln.strip())]
    ket_qua, ma_thoat = [], None
    for k, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith('✅'):
            ket_qua = [s] + [x.strip() for x in lines[k + 1:k + 4] if x.strip() and not x.strip().startswith(('=', '-'))]
        m = RE_KET_THUC.search(ln)
        if m:
            ma_thoat = int(m.group(1))
    return {'loi': loi[-so_loi:], 'ket_qua': ket_qua[:4], 'ma_thoat': ma_thoat}


RE_OCR_DON_VI = re.compile(r'✅ HOÀN THÀNH OCR ĐƠN VỊ .+?: (\d+) hồ sơ mới')
RE_OCR_DON_VI_BO_QUA = re.compile(r'Bỏ qua (\d+) hồ sơ đã OCR(?: \((\d+) có file khác bản đã OCR\))?; phiên (\S+) có (\d+) hồ sơ')
RE_DA_OCR_O_PHIEN = re.compile(r'• (\d+) hồ sơ đã OCR ở phiên ')
RE_KHONG_MOI_THAY = re.compile(r'(\d+) hồ sơ đã OCR có PDF khác bản đã OCR bị bỏ qua')
RE_OCR_LAI = re.compile(r'OCR lại (\d+) hồ sơ chưa OCR xong: (\d+) xong hẳn(?:, (\d+) vẫn còn trang chưa OCR được \((.*?)\) —)?'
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
        if m := RE_OCR_DON_VI.search(ln):
            out = {'moi': int(m.group(1)), 'bo_qua': 0, 'thay': 0, 'phien': '', 'tong': None}
        elif out is not None and (m := RE_OCR_DON_VI_BO_QUA.search(ln)):
            out.update(bo_qua=int(m.group(1)), thay=int(m.group(2) or 0), phien=m.group(3), tong=int(m.group(4)))
        elif out is not None and (m := RE_OCR_LAI.search(ln)):
            out.update(lai=int(m.group(1)), lai_xong=int(m.group(2)), lai_con=int(m.group(3) or 0), lai_ds=m.group(4) or '',
                       lai_loi=int(m.group(5) or 0))
        elif '✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR' in ln:
            mt = RE_KHONG_MOI_THAY.search(ln)
            out = {'moi': 0, 'bo_qua': sum(int(m.group(1)) for x in lines if (m := RE_DA_OCR_O_PHIEN.search(x))),
                   'thay': int(mt.group(1)) if mt else 0, 'phien': '', 'tong': None}
    return out


def cau_ket_qua_ocr_don_vi(kq):
    """Câu kết quả Bước 4 theo đơn vị cho khung "xong" của trang Chạy bước OCR (từ tom_tat_ocr_don_vi). Hồ sơ đã OCR có PDF khác bản
    đã OCR (bổ sung GT sau…) được nói rõ ở cả nhánh không có hồ sơ mới — chỉ Ép chạy lại mới OCR chúng (rà soát RV-6). Hồ sơ OCR lại
    (chưa OCR xong): bao nhiêu xong hẳn, bao nhiêu vẫn còn trang lỗi — hồ sơ nào, đã OCR lại mấy lần, lần sau bấm sẽ thử lại (RV-4)."""
    thay = (f' {kq["thay"]} hồ sơ đã OCR có PDF khác bản đã OCR (dòng ⚠ trong Log) bị bỏ qua — file mới của chúng CHƯA được OCR; muốn OCR '
            'lại: tích Ép chạy lại (cả đơn vị).' if kq['thay'] else '')
    lai = (f' OCR lại {kq["lai"]} hồ sơ chưa OCR xong: {kq["lai_xong"]} xong hẳn'
           + (f', {kq["lai_con"]} vẫn còn trang chưa OCR được ({kq["lai_ds"]}) — lần sau bấm ▶ Chạy (OCR mới) sẽ thử lại' if kq['lai_con']
              else '')
           + (f', {kq["lai_loi"]} lỗi khi OCR (dòng ✗ trong Log)' if kq['lai_loi'] else '') + '.' if kq.get('lai') else '')
    phien = f' — phiên {kq["phien"]} có {kq["tong"]} hồ sơ' if kq['phien'] else ''
    if not kq['moi'] and lai:
        return f'Không có hồ sơ mới; bỏ qua {kq["bo_qua"]} hồ sơ đã có{phien}.' + lai + thay
    if not kq['moi']:
        return (f'Không có hồ sơ mới cần OCR — bỏ qua {kq["bo_qua"]} hồ sơ đã có.' + thay + ' Tải thêm hồ sơ của đơn vị rồi bấm ▶ Chạy '
                'lần nữa (chỉ hồ sơ chưa OCR được làm).')
    return f'Đã OCR thêm {kq["moi"]} hồ sơ, bỏ qua {kq["bo_qua"]} đã có{phien}.' + lai + thay


def lich_su_log(thu_muc, n=20):
    """Các lần chạy gần nhất (mới trước): [{'file', 'luc', 'script', 'buoc', 'luong', 'ma_thoat', 'dong_cuoi'}].
    'luong' = 'excel' | 'ocr' khi tiêu đề log Bước 0 ghi luồng (chạy từ trang Chạy bước), None với bước khác / kiểm cả hai."""
    d = Path(thu_muc)
    if not d.exists():
        return []
    out = []
    for f in sorted(d.glob('*.log'), key=lambda p: p.name, reverse=True)[:n]:
        m = RE_TEN_LOG.match(f.name)
        luc, script = (datetime.strptime(m.group(1), '%Y%m%d_%H%M%S'), m.group(2)) if m else (datetime.fromtimestamp(f.stat().st_mtime), f.stem)
        try:
            text = f.read_text(encoding='utf-8', errors='replace')
        except OSError:
            text = ''
        duoi = text.rstrip().split('\n')[-3:] if text.strip() else []
        ma_thoat = None
        for ln in duoi:
            mm = RE_KET_THUC.search(ln)
            if mm:
                ma_thoat = int(mm.group(1))
        mk = RE_KHO.search(text[:400]) if script == 'chay_tren_kho' else None
        if mk:                                                     # chạy trên kho: ghi theo script bên trong
            script = mk.group(1)
        ml = RE_LUONG.search(text[:600])
        out.append({'file': f, 'luc': luc, 'script': script, 'buoc': SCRIPT_BUOC.get(script),
                    'luong': LUONG_THEO_TIEU_DE.get(ml.group(1)) if ml else None, 'ma_thoat': ma_thoat,
                    'dong_cuoi': duoi[-1].strip() if duoi else ''})
    return out


def uoc_thoi_gian_ocr(so_trang, workers, giay_moi_trang=GIAY_MOI_TRANG, trang_song_song=TRANG_SONG_SONG):
    """Giây OCR ước tính cho so_trang trang với `workers` hồ sơ song song (mỗi hồ sơ gửi trang_song_song trang cùng lúc)."""
    if not so_trang:
        return 0
    return so_trang * giay_moi_trang / max(1, workers * trang_song_song)
