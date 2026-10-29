"""
Dựng tham số dòng lệnh cho từng bước từ lựa chọn trên giao diện — đúng tham số của script (docs/cac-buoc.md).

build_argv(stage, params) -> (script, args, warnings). Không chạy gì; không chứa khóa API.
Địa bàn không đi qua tham số: runner truyền biến môi trường GTDD_DIA_BAN (xem runner.start / ui/trang/chay_buoc.py).
Hai luồng (LUONG): 'excel' = Bước 0 → 1 → 2 → 3 (trang Chạy bước Excel), 'ocr' = Bước 0 → 4 → 5 (trang Chạy bước OCR).
Số bước giữ theo tên script; Bước 0 thuộc cả hai luồng và được tách bằng p['luong'] → tham số --luong của 0_kiem_tra.py.
Mã phiên (--dot) dùng chung các bước của một luồng; giao diện vẫn giữ khóa p['run_id'] cho luồng Excel và p['batch_id']
cho luồng OCR để chọn phiên đã có.
"""

import re
from pathlib import Path

from core import paths, tien_trinh

STAGES = {
    0: ('0_kiem_tra.py', 'Bước 0 — Kiểm tra trước khi chạy'),
    1: ('1_process_land_data.py', 'Bước 1 — Gộp, lọc, phân loại'),
    2: ('2_gcn_tracker.py', 'Bước 2 — Sổ theo dõi'),
    3: ('3_generate_forms.py', 'Bước 3 — Đơn Word'),
    4: ('4_ocr_processor.py', 'Bước 4 — OCR hồ sơ quét'),
    5: ('5_export_ocr_report.py', 'Bước 5 — Báo cáo Excel'),
}

# Hai luồng công việc: mỗi luồng một trang Chạy bước với thanh bước riêng, mở đầu bằng Bước 0 kiểm tra của luồng đó.
LUONG = {
    'excel': {'ten': 'Luồng Excel đất đai', 'trang': 'Chạy bước Excel', 'url': 'luong_excel', 'buoc': (0, 1, 2, 3)},
    'ocr': {'ten': 'Luồng hồ sơ quét (OCR)', 'trang': 'Chạy bước OCR', 'url': 'luong_ocr', 'buoc': (0, 4, 5)},
}
LUONG_CUA_BUOC = {1: 'excel', 2: 'excel', 3: 'excel', 4: 'ocr', 5: 'ocr'}      # Bước 0 thuộc cả hai luồng


# Mô tả cho người vận hành: bước làm gì, cần gì trước, cho ra gì (đường dẫn tính từ thư mục địa bàn data/<tinh>/<phuong>/)
# Khóa 0 là Bước 0 kiểm cả hai luồng (dòng lệnh không --luong); trên giao diện dùng KIEM_TRA_INFO[luồng] qua thong_tin_buoc().
STAGE_INFO = {
    0: {'lam_gi': 'Kiểm tra đầu vào trước khi chạy: Excel có đủ cột, tên file PDF hợp lệ, hồ sơ đủ GCN + GT, mã phiên định dùng '
                  'đã tồn tại chưa. Tích "Sắp xếp" để chuyển file của mỗi hồ sơ vào một thư mục riêng (ví dụ "CV 318011/" chứa '
                  '"CV 318011-GCN.pdf" và "CV 318011-GT.pdf"); ngoài việc đó Bước 0 chỉ đọc, không tạo gì.',
        'chuan_bi': ['Đặt Excel của tổ vào dau_vao/excel/ và PDF quét vào dau_vao/ho_so_quet/<bộ>/ của địa bàn (nếu có)',
                     'Chọn các file/thư mục bên dưới để được kiểm; để trống phần chưa có'],
        'ket_qua': 'Danh sách ✓/⚠/✗ trong log; có ✗ thì sửa trước khi chạy bước sau.'},
    1: {'lam_gi': 'Gộp bảng TDP mới với bảng cũ (ưu tiên bảng mới khi trùng thửa), loại thửa đã thu hồi, tách đất UBND, '
                  'loại thửa đã xử lý, rồi chia thửa theo Đất ở / Nông nghiệp × có chủ / chưa có chủ.',
        'chuan_bi': ['Excel của tổ trong dau_vao/excel/ (quy tắc cột: trang Hỏi đáp, câu "Excel của tổ cần những gì?")',
                     'Chạy Bước 0 của luồng này để chắc Excel đủ cột', 'Đặt mã phiên mới (không trùng phiên cũ)'],
        'ket_qua': 'dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx (sheet TỔNG HỢP, Đất ở/NN có chủ–chưa chủ, UBND, Cần rà soát) + log đếm từng bước.'},
    2: {'lam_gi': 'Tạo hoặc cập nhật sổ theo dõi quy chủ / đăng ký cấp GCN theo từng thửa từ kết quả Bước 1. Chạy lại không mất '
                  'dữ liệu đã nhập tay; thửa mới được thêm, khác biệt nguồn ghi vào sheet "Xung đột nguồn".',
        'chuan_bi': ['Đã có một phiên Bước 1', 'Đóng file THEO_DOI_GCN.xlsx nếu đang mở trong Excel'],
        'ket_qua': 'theo_doi/THEO_DOI_GCN.xlsx của địa bàn (dùng chung mọi phiên) — sau đó nhập cột vàng ở trang Sổ theo dõi (hoặc Excel).'},
    3: {'lam_gi': 'In sẵn đơn đăng ký đất đai (file Word) cho từng thửa đã quy chủ xong nhưng chưa có GCN, để chủ ký. Mỗi thửa đất ở '
                  'một đơn; đất nông nghiệp gộp theo chủ (một thửa hoặc nhiều thửa một đơn). Dữ liệu lấy từ cột vàng sổ theo dõi: '
                  'tên chủ đã xác minh, CCCD, địa chỉ, tờ/thửa, loại đất, diện tích. Thửa chưa đủ dữ liệu không in mà ghi lý do '
                  'vào file LY_DO_CHUA_TAO để bổ sung rồi chạy lại; không tự bịa dữ liệu còn thiếu.',
        'chuan_bi': ['Sổ theo dõi đã nhập: Xác minh chủ = Đã xác minh, Tình trạng cấp GCN = Chưa cấp, Đồng sử dụng = Không, '
                     'đủ Chủ sử dụng xác minh / Số CCCD / Địa chỉ thường trú', 'Đất ở phải có mã ONT hoặc ODT (mã ghép thì tách trước)'],
        'ket_qua': 'dot/<mã phiên>/bieu_mau/: dat_o, nong_nghiep_1chu1thua, nong_nghiep_1chunhieuthua (*.docx) + LY_DO_CHUA_TAO_<mã phiên>.xlsx; '
                   'đơn cũ lần này không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ) dời sang bieu_mau/_cu_<giờ>/.'},
    4: {'lam_gi': 'Nhận PDF/ZIP hồ sơ quét, tự xếp PDF rời vào thư mục từng hồ sơ, kiểm tên file, xoay thẳng từng trang, đọc chữ, '
                  'đọc lại dòng viết tay, trích thông tin GCN và CCCD, ghép người–thửa và lập bảng rà soát. Trang không đọc được '
                  'ghi "Chưa OCR xong" để chạy lại. Chế độ "Chấm điểm theo bộ chuẩn" so kết quả OCR của phiên với bộ chuẩn '
                  'data/chuan/bo_chuan.json (chế độ kho: chuan/bo_chuan.json trên kho) để biết trường nào tốt lên / xấu đi sau khi đổi '
                  'model hay quy tắc đọc; tạo bộ chuẩn bằng dòng lệnh (scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat).',
        'chuan_bi': ['PDF quét trong dau_vao/ho_so_quet/<bộ>/ của địa bàn — rời hay đã xếp <Mã>/ đều được (Bước 4 tự xếp)',
                     'Chạy Bước 0 của luồng này với hồ sơ quét để thấy file sai tên, hồ sơ thiếu GCN/GT và số trang',
                     'Mã phiên mới; nhiều hồ sơ thì nên thử vài hồ sơ trước trong một thư mục riêng'],
        'ket_qua': 'dot/<mã phiên>/: ho_so/<Mã>/ (bản sao PDF + ảnh trang + <Mã>.json của từng hồ sơ), ra_soat.xlsx (bảng rà soát), '
                   'manifest.json, tong_ket.json. Tiếp theo: rà soát ở trang Rà soát OCR. Chấm điểm: dot/<mã phiên>/danh_gia/<mã phiên>.md '
                   '(% ô đúng từng trường, dòng sai lệch).'},
    5: {'lam_gi': 'Điền bảng rà soát ĐÃ KIỂM vào mẫu báo cáo thu thập Excel, ghi mọi ô người kiểm đã sửa vào DoiChieu, tính lại '
                  'công thức bằng LibreOffice và kiểm.',
        'chuan_bi': ['Phiên Bước 4 đã chạy xong',
                     'Dòng đạt chuẩn = đã đặt Đã kiểm và đủ C, D, I, J. Chế độ "chỉ xuất khi mọi dòng đạt chuẩn" dừng nếu còn dòng '
                     'chưa đạt; chế độ "tách" xuất dòng đạt chuẩn, dòng chưa đạt sang sheet "Chưa đạt chuẩn"',
                     'Đóng bảng rà soát nếu đang mở trong Excel'],
        'ket_qua': 'dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx (mỗi lần xuất một file mới) + dot/<mã phiên>/log/<tên báo cáo>_kiem.json. '
                   'Dòng cuối log phải là "BÁO CÁO ĐẠT KIỂM CÔNG THỨC".'},
}

# Bước 0 của từng luồng (giao diện): kiểm đúng phần luồng đó cần, không bắt luồng Excel phải có khóa OCR và ngược lại.
KIEM_TRA_INFO = {
    'excel': {'lam_gi': 'Kiểm tra trước khi chạy luồng Excel: LibreOffice (để đọc .xls), Excel TDP mới / cũ / tổng hợp đã xử lý mở được '
                        'và đủ cột bắt buộc, mã phiên định dùng đã có kết quả Bước 1 hay Bước 3 chưa, sổ theo dõi của địa bàn đã có chưa. '
                        'Chỉ đọc, không tạo gì; không cần khóa OCR.',
              'chuan_bi': ['Đặt Excel của tổ vào dau_vao/excel/ của địa bàn (quy tắc cột: trang Hỏi đáp, câu "Excel của tổ cần những gì?")',
                           'Chọn File TDP mới (bắt buộc); file cũ và tổng hợp đã xử lý nếu tổ có',
                           'Đặt mã phiên mới (mỗi tổ dân phố một phiên)'],
              'ket_qua': 'Danh sách ✓/⚠/✗ trong log: [0] kho Drive (khi dùng), [1] công cụ, [2] Excel đầu vào, [4] đầu ra. Có ✗ thì sửa trước khi chạy Bước 1.'},
    'ocr': {'lam_gi': 'Kiểm tra trước khi chạy luồng hồ sơ quét: khóa OCR / Tesseract / LibreOffice, tên file PDF hợp lệ, hồ sơ đủ GCN + GT, '
                      'tổng số trang và ước thời gian OCR, mã phiên định dùng đã có kết quả OCR chưa. Tích "Sắp xếp" để chuyển file của '
                      'mỗi hồ sơ vào một thư mục riêng (ví dụ "CV 318011/" chứa "CV 318011-GCN.pdf" và "CV 318011-GT.pdf"); ngoài việc đó '
                      'Bước 0 chỉ đọc, không tạo gì.',
            'chuan_bi': ['Chép PDF quét (hoặc ZIP) vào dau_vao/ho_so_quet/<bộ>/ của địa bàn',
                         'Chọn thư mục bộ hồ sơ hoặc file ZIP ở ô bên dưới (bắt buộc)',
                         'Đặt mã phiên mới (mỗi bộ hồ sơ quét một phiên)'],
            'ket_qua': 'Danh sách ✓/⚠/✗ trong log: [0] kho Drive (khi dùng), [1] công cụ, [3a] sắp xếp, [3] hồ sơ quét, [4] đầu ra. Có ✗ thì sửa trước khi chạy Bước 4.'},
}


def nhan_buoc(stage, luong=None):
    """Nhãn một bước để đưa vào runner / lịch sử: Bước 0 ghi kèm luồng (mỗi luồng kiểm khác nhau), bước khác lấy STAGES."""
    if stage == 0 and luong in LUONG:
        return f'Bước 0 — Kiểm tra · {LUONG[luong]["ten"]}'
    return STAGES[stage][1]


def thong_tin_buoc(stage, luong=None):
    """Mô tả bước cho khối "Bước này làm gì": Bước 0 của một luồng → KIEM_TRA_INFO[luồng], còn lại STAGE_INFO."""
    if stage == 0 and luong in LUONG:
        return KIEM_TRA_INFO[luong]
    return STAGE_INFO[stage]


def buoc_ke(stage, luong):
    """Bước kế tiếp trong thanh bước của luồng; None khi là bước cuối hoặc bước không thuộc luồng."""
    buoc = LUONG[luong]['buoc']
    if stage not in buoc:
        return None
    i = buoc.index(stage)
    return buoc[i + 1] if i + 1 < len(buoc) else None


def viec_thuoc(status):
    """(luồng, bước) của việc trong runner.status() (đang chạy hoặc gần nhất), đọc từ argv nên đúng cả khi việc được bấm ở tab khác.
    Bước 0: luồng = giá trị sau --luong (None nếu kiểm cả hai). Không phải một bước (ví dụ Bản đồ) hoặc chưa có việc → None."""
    argv = tien_trinh.mo_goi_kho([str(a) for a in ((status or {}).get('argv') or [])])
    if not argv:
        return None
    stage = tien_trinh.SCRIPT_BUOC.get(Path(argv[0]).stem)
    if stage is None:
        return None
    if stage == 0:
        luong = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a == '--luong'), None)
        return (luong if luong in LUONG else None, 0)
    return (LUONG_CUA_BUOC[stage], stage)


def loc_dot_theo_luong(dots, luong):
    """Phiên thuộc một luồng, từ paths.list_dot(): excel = đã có Bước 1 hoặc chưa có gì; ocr = đã có Bước 4 hoặc chưa có gì.
    Phiên chưa có kết quả nào hiện ở cả hai (mới đặt mã, hoặc chỉ mới chạy Bước 0)."""
    if luong == 'excel':
        return [(m, i) for m, i in dots if i.get('phan_loai') or not i.get('ocr')]
    if luong == 'ocr':
        return [(m, i) for m, i in dots if i.get('ocr') or not i.get('phan_loai')]
    return list(dots)


KET_NOI_OCR_GIAY = 30                       # kết quả kiểm model OCR nhớ ngần này giây: vẽ trang không gọi mạng mỗi lượt
_ket_noi_ocr = {}


def ket_noi_ocr():
    """(máy này gọi được model OCR?, lý do) — ocr.llm_ocr.kiem_ket_noi, nhớ KET_NOI_OCR_GIAY giây. OCR chỉ chạy ở máy có 9router
    (28/10/2026): máy khác khóa nút Chạy của chế độ OCR mới / Tham gia thay vì để Bước 4 dừng giữa chừng."""
    import time
    from ocr import llm_ocr
    khoa = tuple((p.get('base_url'), llm_ocr.api_key(p)) for p in llm_ocr.available_providers())   # đổi khóa / địa chỉ → kiểm lại
    v = _ket_noi_ocr.get(khoa)
    if v is None or time.monotonic() - v[0] >= KET_NOI_OCR_GIAY:
        v = _ket_noi_ocr[khoa] = (time.monotonic(), llm_ocr.kiem_ket_noi())
    return v[1]


def dong_model_ocr():
    """Dòng "Sẵn sàng?" về model OCR (Bước 0 luồng OCR, Bước 4) → (đạt, thông điệp)."""
    ok, ly_do = ket_noi_ocr()
    return (True, f'Model OCR: {ly_do}') if ok else (False, f'Máy này không gọi được model OCR ({ly_do}) — OCR mới / Tham gia chỉ chạy '
                                                           'ở máy có 9router; tiếp nhận, tổng hợp, tạo lại bảng rà soát vẫn chạy được')


def dong_dung_luong_kho():
    """Dòng "Sẵn sàng?" (chế độ kho) khi kho đã dùng ≥ 95 % theo bản ghi còn mới của máy quản trị: bộ chạy chặn đẩy (chay_tren_kho
    _kiem_dung_luong) → [(False, câu)]; còn chỗ, chưa có / bản ghi cũ, chưa đăng nhập → []."""
    from core import kho_ui
    from kho import dung_luong
    from kho.loi import KhoLoi
    try:
        tt = kho_ui.tom_tat()
    except KhoLoi:
        return []
    if tt.get('kho') is None or tt.get('kho_cu'):
        return []
    muc, cau = dung_luong.danh_gia_kho(tt['kho'])
    return [(False, f'{cau} — bộ chạy KHÔNG đẩy kết quả lên kho (vùng tạm giữ lại để Đẩy tiếp sau khi dọn)')] if muc == dung_luong.ERR else []


def readiness(stage, luong=None):
    """Điều kiện để chạy bước, kiểm ngay trên dữ liệu hiện có → [(đạt: bool, thông điệp)].
    Bước 0 theo luồng: 'excel' chỉ xét Excel; 'ocr' xét PDF/ZIP + khóa OCR; None (kiểm cả hai) như Bước 1.
    Chế độ kho: đăng nhập, quyền với địa bàn và dữ liệu trên kho (core/kho_ui.readiness), kho đã dùng ≥ 95 % thì ❌ (bộ chạy không
    đẩy kết quả lên)."""
    if _che_do_kho() == 'drive':
        from core import kho_ui
        return kho_ui.readiness(stage, luong) + dong_dung_luong_kho()
    cfg = paths.config
    out = []
    raw = paths.list_raw_excel()
    runs = paths.list_runs()
    batches = paths.list_batches()
    tracker = paths.tracker_path()
    if stage == 1 or (stage == 0 and luong != 'ocr'):
        out.append((bool(raw), f'Excel trong dau_vao/excel: {len(raw)} file' if raw else 'Chưa có Excel trong dau_vao/excel/ của địa bàn'))
    if stage == 2:
        out.append((bool(runs), f'Kết quả Bước 1 mới nhất: mã phiên {runs[0]} (chọn mã khác ở ô bên dưới nếu cần)' if runs else 'Chưa chạy Bước 1 lần nào'))
        out.append((True, 'Sổ theo dõi đã có → sẽ cập nhật, giữ dữ liệu nhập tay' if tracker.exists() else 'Chưa có sổ → sẽ tạo mới'))
    if stage == 3:
        out.append((tracker.exists(), 'Có sổ theo dõi' if tracker.exists() else 'Chưa có sổ theo dõi (chạy Bước 2)'))
        if tracker.exists():
            try:
                from core import tracker_io
                rows, _ = tracker_io.load(tracker)
                n = sum(1 for r in rows if r.get('Xác minh chủ') == 'Đã xác minh' and r.get('Tình trạng cấp GCN') == 'Chưa cấp'
                        and r.get('Đồng sử dụng') == 'Không' and all(r.get(c) for c in ('Chủ sử dụng xác minh', 'Số CCCD', 'Địa chỉ thường trú')))
                out.append((n > 0, f'{n} thửa đủ điều kiện tạo đơn' if n else 'Chưa có thửa nào đủ điều kiện — nhập cột vàng ở trang Sổ theo dõi trước'))
            except Exception as e:  # noqa: BLE001
                out.append((False, f'Không đọc được sổ theo dõi: {e}'))
    if stage == 4 or (stage == 0 and luong == 'ocr'):
        src = paths.list_incoming_sources()
        n_pdf = len(list(cfg.INPUT_HO_SO.rglob('*.pdf'))) if cfg.INPUT_HO_SO and cfg.INPUT_HO_SO.exists() else 0
        out.append((n_pdf > 0 or len(src) > 1, f'{n_pdf} PDF trong dau_vao/ho_so_quet' if n_pdf else 'Chưa có PDF/ZIP trong dau_vao/ho_so_quet/ của địa bàn'))
        out.append(dong_model_ocr())
    if stage == 4:
        chuan = cfg.BO_CHUAN_JSON
        out.append((True, f'Bộ chuẩn để chấm: {chuan.name}' if chuan.exists()
                    else 'Chưa có bộ chuẩn data/chuan/bo_chuan.json (chỉ cần khi chấm điểm; tạo bằng dòng lệnh danh_gia_ocr.py)'))
    if stage == 5:
        done = [b for b, ok in batches if ok]
        out.append((bool(done), f'Phiên OCR (Bước 4) đã xong: {", ".join(done[:3])}' if done else 'Chưa có phiên OCR (Bước 4) nào xong'))
        if done:
            from ocr import review
            sheets = paths.list_ra_soat(done[0])
            try:                                 # bảng hỏng / thiếu sheet, cột: read_review ném SystemExit — Streamlit coi như st.stop, trang cụt
                rows = [r for r in review.read_review(sheets[0]) if r['_trang_thai'] != review.STATUS_LOAI] if sheets else None
            except (Exception, SystemExit) as e:  # noqa: BLE001 — như Bước 3 ở trên: báo ❌, trang vẫn vẽ
                loi = str(e).removeprefix('✗ ') if isinstance(e, SystemExit) else f'không đọc được {sheets[0].name} ({type(e).__name__}: {e})'
                out.append((False, f'Bảng rà soát của {done[0]}: {loi}' + ('' if 'Chỉ tạo lại bảng rà soát' in loi else
                            ' — đổi tên file đó rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát", hoặc chọn phiên khác')))
                rows = None
            if rows is not None:
                # Như Bước 5 (merge_review): mọi trạng thái khác 'Đã kiểm' — kể cả gõ tay ngoài danh mục — là chưa kiểm
                chua = sum(1 for r in rows if r['_trang_thai'] != review.STATUS_DA)
                thieu = sum(1 for r in rows if any(r.get(k) in ('', None) for k in ('C', 'D', 'I', 'J')))
                chua_dat = sum(1 for r in rows if r['_trang_thai'] != review.STATUS_DA
                               or any(r.get(k) in ('', None) for k in ('C', 'D', 'I', 'J')))
                out.append((chua_dat == 0, f'{sheets[0].name} của {done[0]}: {len(rows)} dòng, {len(rows) - chua_dat} đạt chuẩn'
                            + (f', {chua_dat} chưa đạt ({chua} chưa kiểm, {thieu} thiếu C/D/I/J) → cần chế độ tách' if chua_dat else '')))
    return out


def _opt(args, flag, value):
    if value not in (None, ''):
        args += [flag, str(value)]


def _che_do_kho():
    import kho
    return kho.che_do()


def _chuan_p(p):
    """Tham số gõ tay trên trang về NFC (mã phiên, tên sheet; TDP gộp cả khoảng trắng) trước khi dựng lệnh — script nhận cùng dạng
    với tên đã có trên đĩa / trên kho. Đường dẫn file giữ nguyên (tên trên đĩa không được đổi dạng)."""
    cfg = paths.config
    p = {**p, **{k: cfg.nfc(p[k]) for k in ('run_id', 'dot', 'batch_id', 'da_xu_ly_sheet') if isinstance(p.get(k), str)}}
    if isinstance(p.get('tdp'), str):
        p['tdp'] = ' '.join(cfg.nfc(p['tdp']).split())
    return p


def build_argv(stage, p):
    """Lệnh chạy một bước: như _build_argv; ở chế độ kho Drive (KHO_BACKEND=drive) bọc qua scripts/chay_tren_kho.py — đường dẫn
    trong thư mục địa bàn thành đối số kho:<đường dẫn trong địa bàn> (bộ chạy kéo về vùng tạm, chạy, đẩy kết quả lên rồi xóa).
    Chấm điểm (danh_gia_ocr.py) là việc riêng của bộ chạy: --buoc danh_gia (kho/ke_hoach.py).
    p['lenh_vua_xong'] (trang Chạy bước): argv của Bước 1 vừa xong trong runner — lệnh dựng ra trùng hẳn thì bỏ cảnh báo 'sẽ bị ghi
    đè' (chạy lại y hệt lệnh vừa tạo kết quả đó, rà soát T6-202); khác bất kỳ tham số nào thì vẫn cảnh báo (RV-1 của C4)."""
    p = _chuan_p(p)
    script, args, warn = _build_argv(stage, p)
    if _che_do_kho() == 'drive':
        from kho import ke_hoach
        buoc = ke_hoach.DANH_GIA if script == 'danh_gia_ocr.py' else stage
        goc = Path(paths.config.DIA_BAN_DIR).resolve()

        def doi(a):
            if not Path(str(a)).is_absolute():
                return str(a)
            try:
                return 'kho:' + Path(a).resolve().relative_to(goc).as_posix()
            except ValueError:
                raise ValueError(f'{a} nằm ngoài thư mục địa bàn — trên kho Drive chỉ dùng được file trong địa bàn') from None
        dot = p.get('run_id') or p.get('dot') or p.get('batch_id')
        boc = ['--buoc', str(buoc)] + (['--dot', str(dot)] if dot else []) + ['--', script, *[doi(a) for a in args]]
        script, args = 'chay_tren_kho.py', boc
        warn = warn + ['Chế độ kho Drive: kéo đầu vào về vùng tạm, chạy, đẩy kết quả lên kho rồi xóa bản trên máy']
    if stage == 1 and p.get('lenh_vua_xong') == [script, *args]:
        warn = [w for w in warn if not w.startswith(f'Mã phiên "{p["run_id"]}" đã có kết quả Bước 1')]
    return script, args, warn


def _build_argv(stage, p):
    """p: dict tham số từ trang. Trả (script, args, warnings).
    Bước 0: p['luong'] ('excel' | 'ocr') → --luong và chỉ các đầu vào của luồng đó; thiếu đầu vào chính thì vẫn dựng lệnh
    (nút Chạy luôn bấm được, script tự báo ✗), chỉ kèm cảnh báo. Không có p['luong'] → kiểm cả hai như dòng lệnh cũ."""
    cfg = paths.config
    p = _chuan_p(p)
    args, warn = [], []
    script = STAGES[stage][0]
    if stage == 0:
        luong = p.get('luong')
        if luong:
            if luong not in LUONG:
                raise ValueError(f'Luồng không hợp lệ: {luong}')
            args += ['--luong', luong]
        if luong != 'ocr':
            for k in ('moi', 'cu', 'da_xu_ly'):
                _opt(args, '--' + k.replace('_', '-'), p.get(k))
        if luong != 'excel':
            _opt(args, '--incoming', p.get('incoming'))
        _opt(args, '--dot', p.get('dot') or p.get('run_id') or p.get('batch_id'))
        if luong != 'excel' and p.get('sap_xep') and p.get('incoming'):
            args.append('--sap-xep')
        if luong != 'ocr' and p.get('da_xu_ly') and p.get('da_xu_ly_sheet') and p.get('da_xu_ly_sheet') != 'BIEU 01':
            _opt(args, '--da-xu-ly-sheet', p['da_xu_ly_sheet'])
        if luong == 'excel' and not p.get('moi'):
            warn.append('Chưa chọn File TDP mới — Bước 0 sẽ báo ✗ (luồng Excel bắt buộc có file này)')
        if luong == 'ocr' and not p.get('incoming'):
            warn.append('Chưa chọn hồ sơ quét — Bước 0 sẽ báo ✗ (luồng hồ sơ quét bắt buộc có thư mục bộ hoặc ZIP)')
    elif stage == 1:
        if not p.get('moi'):
            raise ValueError('Bước 1 cần file TDP mới')
        if not p.get('run_id'):
            raise ValueError('Bước 1 cần mã phiên')
        _opt(args, '--moi', p['moi'])
        _opt(args, '--cu', p.get('cu'))
        _opt(args, '--da-xu-ly', p.get('da_xu_ly'))
        if p.get('da_xu_ly_sheet') and p.get('da_xu_ly_sheet') != 'BIEU 01':
            _opt(args, '--da-xu-ly-sheet', p['da_xu_ly_sheet'])
        _opt(args, '--dot', p['run_id'])
        if not p.get('tdp'):
            raise ValueError('Bước 1 cần tên tổ dân phố')
        _opt(args, '--tdp', p['tdp'])
        if _che_do_kho() == 'drive':                      # kết quả Bước 1 nằm trên kho (data/ trên máy trống): hỏi thẳng kho
            from core import kho_ui
            if kho_ui.co_ket_qua_buoc1(p['run_id']):
                warn.append(f'Mã phiên "{p["run_id"]}" đã có kết quả Bước 1 trên kho — sẽ bị ghi đè; nên dùng mã mới')
        elif (cfg.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).exists():
            warn.append(f'Mã phiên "{p["run_id"]}" đã có kết quả Bước 1 — sẽ bị ghi đè; nên dùng mã mới')
        if not p.get('cu'):                          # câu cho trang: tên ô trên trang, không phải tham số dòng lệnh (T6-107)
            warn.append('Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp')
        if not p.get('da_xu_ly'):
            warn.append('Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý')
    elif stage == 2:
        if not p.get('run_id'):
            raise ValueError('Bước 2 cần chọn phiên Bước 1')
        _opt(args, '--input', cfg.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE)
        if paths.tracker_path().exists():
            warn.append('Sổ theo dõi đã có: dữ liệu nhập tay được giữ, chỉ thêm thửa mới; bản cũ tự sao lưu')
    elif stage == 3:
        if not p.get('run_id'):
            raise ValueError('Bước 3 cần mã phiên (đơn Word vào dot/<mã phiên>/bieu_mau/)')
        _opt(args, '--dot', p['run_id'])
        if not paths.tracker_path().exists() and _che_do_kho() != 'drive':      # trên kho: bộ chạy tự báo khi thiếu sổ
            raise ValueError('Chưa có sổ theo dõi (chạy Bước 2 trước)')
    elif stage == 4:
        if not p.get('batch_id'):
            raise ValueError('Bước 4 cần mã phiên')
        if p.get('cham_diem'):                 # chấm đợt theo bộ chuẩn (scripts/danh_gia_ocr.py)
            script = 'danh_gia_ocr.py'
            args = ['--dot', str(p['batch_id'])]
            if _che_do_kho() == 'drive':          # bộ chuẩn dùng chung trên kho, bộ chạy kéo về; lỗi kho (None) thì để bộ chạy báo
                from core import kho_ui
                if kho_ui.co_bo_chuan() is False:
                    raise ValueError('Chưa thấy bộ chuẩn chuan/bo_chuan.json trên kho (chưa có, hoặc Gmail này chưa được chia sẻ '
                                     'thư mục chuan/) — nhờ quản trị đưa bộ chuẩn lên kho')
            elif not cfg.BO_CHUAN_JSON.exists():
                raise ValueError('Chưa có bộ chuẩn data/chuan/bo_chuan.json: tạo bằng '
                                 '"python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat <ra_soat đã kiểm>.xlsx"')
            return script, args, warn
        _opt(args, '--dot', p['batch_id'])
        che_do = p.get('che_do')                  # phiên nhiều máy trên kho: tiep-nhan | ocr (tham gia) | tong-hop; None = một máy làm hết
        if che_do == 'tong-hop':
            args += ['--che-do', 'tong-hop'] + (['--cho-phep-thieu'] if p.get('cho_phep_thieu') else [])
        elif che_do == 'ocr':
            engine = p.get('engine') or 'llm'
            if engine == 'tesseract' and not getattr(cfg, 'TESSERACT_ENABLED', False):
                raise ValueError('Tesseract đang tắt (config.TESSERACT_ENABLED = False): chỉ dùng engine llm')
            args.append('--tham-gia')
            _opt(args, '--engine', engine)
            _opt(args, '--workers', p.get('workers'))
        elif p.get('phan_tich_lai'):
            args.append('--phan-tich-lai')
        elif p.get('chi_tao_ra_soat'):
            args.append('--chi-tao-ra-soat')
        else:
            if not p.get('source'):
                raise ValueError('Bước 4 cần nguồn PDF/ZIP: thư mục hoặc ZIP')
            _opt(args, '--source', p['source'])
            if che_do == 'tiep-nhan':             # tiếp nhận không OCR: không cần engine / số hồ sơ song song
                args += ['--che-do', 'tiep-nhan']
            else:
                engine = p.get('engine') or 'llm'
                if engine == 'tesseract' and not getattr(cfg, 'TESSERACT_ENABLED', False):
                    raise ValueError('Tesseract đang tắt (config.TESSERACT_ENABLED = False): chỉ dùng engine llm')
                _opt(args, '--engine', engine)
                _opt(args, '--workers', p.get('workers'))
            if p.get('sap_xep') is False:
                args.append('--khong-sap-xep')
            cu = cfg.ket_qua_ocr_cu(cfg.thu_muc_dot(p['batch_id']))
            if p.get('ghi_de') and _che_do_kho() == 'drive':      # kết quả cũ nằm trên kho, không ở data/ trên máy
                args.append('--ghi-de')
                warn.append(f'Ép chạy lại: kết quả OCR cũ của phiên "{p["batch_id"]}" trên kho (nếu có) được dời vào _cu_<thời gian>/ '
                            'ngay trên Drive rồi OCR lại từ đầu')
            elif cu and p.get('ghi_de'):
                args.append('--ghi-de')
                warn.append(f'Ép chạy lại: chuyển kết quả OCR cũ của phiên "{p["batch_id"]}" ({", ".join(x.name for x in cu)}) '
                            'vào _cu_<thời gian>/ rồi OCR lại từ đầu')
            elif cu:
                warn.append(f'Phiên "{p["batch_id"]}" đã có kết quả OCR ({", ".join(x.name for x in cu)}) — script sẽ từ chối; '
                            'tích "Ép chạy lại" để dời kết quả cũ vào dot/<mã phiên>/_cu_<thời gian>/ (không xóa), hoặc dùng mã phiên mới')
    elif stage == 5:
        if not p.get('batch_id'):
            raise ValueError('Bước 5 cần chọn phiên Bước 4')
        _opt(args, '--dot', p['batch_id'])
        if p.get('ra_soat'):
            rs = Path(p['ra_soat'])
            if rs.name != 'ra_soat.xlsx':
                _opt(args, '--ra-soat', rs)
        if p.get('tach_chua_dat'):
            args.append('--tach-chua-dat')
            warn.append('Dòng chưa đạt chuẩn (chưa kiểm hoặc thiếu C/D/I/J) sẽ nằm ở sheet "Chưa đạt chuẩn", không có trong Data gốc')
    else:
        raise ValueError(f'Bước không hợp lệ: {stage}')
    return script, args, warn


def moi_truong_chay():
    """Biến môi trường thêm cho tiến trình con: địa bàn đang chọn (script đọc qua config.chon_dia_ban)."""
    return {'GTDD_DIA_BAN': paths.config.DIA_BAN} if paths.config.DIA_BAN else {}


def ket_qua_duong_dan(stage, p):
    """Nơi kết quả của một lần chạy sẽ nằm (để dòng trạng thái báo "xong — kết quả ở …"); '' nếu bước không tạo file."""
    cfg = paths.config
    if stage == 1 and p.get('run_id'):
        return paths.rel(cfg.thu_muc_dot(p['run_id'])['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE)
    if stage == 2:
        return paths.rel(paths.tracker_path())
    if stage == 3 and p.get('run_id'):
        return paths.rel(cfg.thu_muc_dot(p['run_id'])['BIEU_MAU'])
    if stage == 4 and p.get('batch_id'):
        td = cfg.thu_muc_dot(p['batch_id'])
        return paths.rel(td['DANH_GIA'] if p.get('cham_diem') else td['RA_SOAT'])
    if stage == 5 and p.get('batch_id'):
        return paths.rel(cfg.thu_muc_dot(p['batch_id'])['BAO_CAO'])
    return ''


THAM_SO_TRON = re.compile(r'[\w./:\\=+-]+')            # PowerShell đọc nguyên văn khi không bọc nháy (chữ có dấu nằm trong \w)


def display_command(script, args):
    """Chuỗi lệnh để người dùng chép chạy tay trong PowerShell. Tham số có ký tự ngoài chữ / số / _ . / : \\ = + - (dấu cách, & ' | ;
    ( ) $ { } ` , …) bọc nháy đơn — trong nháy đơn PowerShell không mở rộng $ hay ` — và nháy đơn trong tên nhân đôi (PowerShell coi
    cả ‘ ’ ‚ ‛ là nháy đơn). Trước 29/10/2026 chỉ bọc nháy kép khi có dấu cách: tên như 'A&B(1).xlsx' dán vào là lỗi cú pháp / sai
    tham số (rà soát T4-206). Lệnh thật của runner là danh sách argv, không qua shell."""
    def q(a):
        a = str(a)
        return a if THAM_SO_TRON.fullmatch(a) else "'" + re.sub("(['\u2018-\u201b])", r'\1\1', a) + "'"
    return 'python -X utf8 scripts/' + script + ''.join(' ' + q(a) for a in args)
