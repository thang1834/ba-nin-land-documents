"""
Bước 0: Kiểm tra môi trường, đầu vào và đầu ra trước khi chạy các bước.

Mục đích: trả lời ba câu "máy đã sẵn sàng chưa", "đầu vào đúng chưa", "đầu ra sẽ nằm ở đâu / có đè gì không"
trước khi tốn thời gian OCR. Chỉ đọc, không sửa, không gọi dịch vụ ngoài (trừ mục 0 hỏi siêu dữ liệu Google Drive) — trừ khi có
--sap-xep: khi đó chuyển PDF nằm ngay trong thư mục --incoming vào thư mục con theo hồ sơ (<Mã>/<Mã>-GCN.pdf, <Mã>-GT.pdf), giữ tên
và nội dung file. Chạy qua bộ chạy kho (--incoming kho:…) thì dời ngay trên kho Drive (kho/sap_xep.py), không chỉ bản kéo về.

Kiểm tra:
  0. Kho Drive (chỉ khi KHO_BACKEND=drive hoặc máy đã đăng nhập Google — kho/kiem_tra.py): đăng nhập đúng Gmail, quyền với thư mục
     kho, dung lượng của mình và của kho, file chờ chuyển sở hữu, chia sẻ công khai, đồng hồ, chỗ trống vùng tạm. Ở chế độ drive
     thiếu đăng nhập / mất kết nối là lỗi chặn; ở chế độ local chỉ cảnh báo.
  1. Công cụ: Python, Tesseract + tessdata vie, LibreOffice, khóa API cho OCR LLM (chỉ báo có/không, không in khóa).
  2. Excel Bước 1 (--moi/--cu/--da-xu-ly): mở được, đủ cột bắt buộc, số dòng.
  3. Thư mục hồ sơ quét (--incoming): [--sap-xep] sắp xếp theo hồ sơ; tên file hợp lệ, file nằm nhầm thư mục hồ sơ,
     PDF không mở được (⚠ nêu tên — cùng phép kiểm tiếp nhận Bước 4, ingest.inspect_pdf), hồ sơ đủ GCN+GT, tổng số trang, ước thời gian OCR; trong bộ chạy kho thêm file/thư mục trùng tên trong cùng thư mục trên kho.
  4. Đầu ra: run_id/batch_id định dùng đã tồn tại chưa; sổ theo dõi hiện có; dung lượng thư mục kết quả.

Phạm vi theo luồng (--luong, tùy chọn):
  --luong excel (Bước 1 → 2 → 3): [1] chỉ LibreOffice (không cần Tesseract/khóa OCR), [2] Excel với --moi bắt buộc, [4] mã phiên bị
     coi là trùng khi phan_loai/ hoặc bieu_mau/ của phiên đã có dữ liệu; --incoming/--sap-xep bị bỏ qua.
  --luong ocr (Bước 4 → 5): [1] công cụ + model OCR (máy không gọi được 9router chỉ ⚠ — OCR chỉ chạy ở máy có 9router), [3a]/[3] hồ sơ quét với --incoming bắt buộc, [4] mã phiên bị coi là trùng
     khi đã có kết quả OCR (ho_so/, ra_soat.xlsx, …; đúng tập Bước 4 từ chối khi không --ghi-de); --moi/--cu/--da-xu-ly bị bỏ qua.
  Không truyền --luong: kiểm cả hai luồng một lượt như trước.

Cách chạy:
  python -X utf8 scripts/0_kiem_tra.py
  python -X utf8 scripts/0_kiem_tra.py --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "..." --da-xu-ly "..." --incoming data/<địa bàn>/dau_vao/ho_so_quet/ --dot dot01
  python -X utf8 scripts/0_kiem_tra.py --incoming data/<địa bàn>/dau_vao/ho_so_quet/ --sap-xep
  python -X utf8 scripts/0_kiem_tra.py --luong excel --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "..." --da-xu-ly "..." --dot <mã phiên>
  python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming "data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/" --sap-xep --dot <mã phiên>
Mã thoát: 0 nếu không có lỗi chặn (cảnh báo vẫn có thể có), 1 nếu có lỗi phải sửa trước khi chạy.
"""

import argparse
import collections
import importlib
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import ingest  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'

# Phần nối vào tiêu đề khi kiểm cho một luồng — ui/core/tien_trinh.lich_su_log nhận diện luồng bằng chữ "LUỒNG EXCEL" / "LUỒNG HỒ SƠ QUÉT"
TIEU_DE_LUONG = {
    None: '',
    'excel': ' — LUỒNG EXCEL ĐẤT ĐAI (Bước 1 → 2 → 3)',
    'ocr': ' — LUỒNG HỒ SƠ QUÉT (Bước 4 → 5)',
}


def _stage1():
    """Nạp 1_process_land_data.py (tên bắt đầu bằng số nên không viết `import` thường được) để dùng lại bộ đọc Excel.
    Theo tên module, không theo đường dẫn: bản đóng gói chỉ còn file vỏ .py (dong_goi/)."""
    return importlib.import_module('1_process_land_data')


def _size(path):
    total = sum(p.stat().st_size for p in Path(path).rglob('*') if p.is_file()) if Path(path).exists() else 0
    return f'{total / 1e6:.1f} MB'


def check_tools(report, luong=None):
    """luong='excel': chỉ LibreOffice (đọc .xls), không kiểm Tesseract/khóa OCR vì Bước 1–3 không OCR; 'ocr'/None: đủ như cũ."""
    if luong == 'excel':
        lo = config.find_libreoffice()
        report(OK if lo else WARN, f'LibreOffice: {lo or "chưa cài (không đọc được .xls)"}')
        return
    if getattr(config, 'TESSERACT_ENABLED', False):
        tess = config.find_tesseract()
        report(OK if tess else WARN, f'Tesseract: {tess or "chưa cài (Bước 4 chỉ còn LLM, không có dự phòng cục bộ)"}')
        vie = (config.TESSDATA_DIR / 'vie.traineddata').exists()
        report(OK if vie else WARN, f'tessdata vie: {"có" if vie else "THIẾU " + str(config.TESSDATA_DIR)}')
    else:
        report(OK, 'Tesseract: đang tắt (config.TESSERACT_ENABLED = False) — Bước 4 chỉ dùng LLM, trang lỗi ghi "chưa OCR"')
    lo = config.find_libreoffice()
    report(OK if lo else WARN, f'LibreOffice: {lo or "chưa cài (không tính lại được công thức báo cáo, không đọc .xls)"}')
    from ocr import llm_ocr
    provs = llm_ocr.available_providers()
    if config.OCR_ENGINE == 'llm':
        ok, ly_do = llm_ocr.kiem_ket_noi(provs) if provs else (False, 'không có khóa NINE_ROUTER_API_KEY')
        if ok:
            report(OK, 'Khóa OCR LLM: ' + ', '.join(f"{p['name']} ({p['model']})" for p in provs) + ' — ảnh giấy tờ sẽ được gửi ra ngoài máy')
        else:                                # OCR chỉ chạy ở máy có 9router (28/10/2026): máy khác chỉ cảnh báo, Bước 4 tự từ chối
            report(WARN, f'Máy này không gọi được model OCR ({ly_do}) → Bước 4 '
                   + ('dùng Tesseract' if getattr(config, 'TESSERACT_ENABLED', False) else
                      '"OCR mới" / "Tham gia" chỉ chạy ở máy có 9router; máy này vẫn tiếp nhận, tổng hợp, rà soát được'))
    else:
        report(OK, 'OCR_ENGINE = tesseract (cục bộ, không gửi dữ liệu ra ngoài)')


def check_excel(report, label, path, required_sheet=None, bat_buoc=False):
    """bat_buoc=True (--moi của luồng Excel): thiếu file là lỗi chặn, không chỉ cảnh báo."""
    if not path:
        if bat_buoc:
            report(ERR, f'{label}: bắt buộc cho luồng Excel (Bước 1 cần file TDP mới)')
        else:
            report(WARN, f'{label}: không truyền → bước tương ứng sẽ bị bỏ qua')
        return
    p = Path(path)
    if not p.exists():
        report(ERR, f'{label}: không thấy file {p}')
        return
    stage1 = _stage1()
    try:
        import excel_io
        wb = excel_io.load_values(p)
    except Exception as e:  # noqa: BLE001
        report(ERR, f'{label}: không mở được ({type(e).__name__}: {e})')
        return
    if required_sheet:
        ten_sheet = {stage1.chuan_hoa_ten_cot(s): s for s in wb.sheetnames}      # tên sheet / tiêu đề so sau NFC như Bước 1
        required_sheet = stage1.chuan_hoa_ten_cot(required_sheet)
        if required_sheet not in ten_sheet:
            report(ERR, f'{label}: không có sheet "{required_sheet}" (có: {wb.sheetnames})')
            return
        ws = wb[ten_sheet[required_sheet]]
        max_r, max_c = stage1.pham_vi_du_lieu(ws)            # chỉ tới ô có giá trị thật (sheet kẻ khung tới đáy không làm chậm)
        header = {stage1.chuan_hoa_ten_cot(ws.cell(1, c).value) for c in range(1, max_c + 1) if ws.cell(1, c).value}
        missing = [c for c in (stage1.DA_XU_LY_COL_TO, stage1.DA_XU_LY_COL_THUA) if c not in header]
        report(ERR if missing else OK, f'{label}: sheet "{required_sheet}", {max(0, max_r - 3)} dòng dữ liệu'
               + (f', THIẾU cột {missing}' if missing else ''))
        return
    ws = wb.worksheets[0]
    df = stage1.read_two_row_header_sheet(ws)
    dong = stage1.tim_dong_ten_cot(ws)
    missing = [c for c in stage1.REQUIRED_COLUMNS if c not in df.columns]
    extra = [c for c in (stage1.COL_TEN_CHU, stage1.COL_THU_HOI) if c in df.columns]
    report(ERR if missing else OK, f'{label}: sheet "{ws.title}", {len(df)} dòng, {len(df.columns)} cột'
           + (f', tên cột ở dòng {dong}' if dong != 2 else '')
           + (f', THIẾU cột bắt buộc {missing}; cột đọc được: {list(df.columns)[:14]}' if missing else '')
           + (f', có thêm {extra}' if extra else ''))


def check_incoming(report, folder, bat_buoc=False):
    """bat_buoc=True (luồng hồ sơ quét): thiếu --incoming là lỗi chặn, không chỉ cảnh báo."""
    if not folder:
        if bat_buoc:
            report(ERR, '--incoming: bắt buộc cho luồng hồ sơ quét (thư mục bộ hồ sơ hoặc file ZIP)')
        else:
            report(WARN, 'Hồ sơ quét: không truyền --incoming → bỏ qua kiểm tra')
        return
    src = Path(folder)
    if not src.exists():
        report(ERR, f'Hồ sơ quét: không thấy {src}')
        return
    pdfs = sorted(p for p in src.rglob('*.pdf'))
    zips = sorted(p for p in src.rglob('*.zip'))
    bad, hong, groups, nham, pages = [], [], collections.defaultdict(set), [], 0
    for p in pdfs:
        ma, loai, ghichu, why = ingest.parse_name(p.name)
        if why:
            bad.append((p.name, why))
        else:
            n, loi = ingest.inspect_pdf(p)           # cùng phép kiểm tiếp nhận Bước 4 (pypdf đếm trang + pdfium dựng ảnh trang)
            if loi:
                hong.append((p.name, loi))           # Bước 4 ghi lỗi, không OCR → không tính vào mã hồ sơ / số trang
            else:
                groups[re.sub(r'\s+', ' ', ma)].add(loai)
                pages += n
        if src.is_dir() and ingest.nham_thu_muc(p, src, ma):
            nham.append(f'{p.parent.name}/{p.name}')
    full = sum(1 for v in groups.values() if v == {'GCN', 'GT'})
    report(OK if pdfs or zips else ERR, f'Hồ sơ quét: {len(pdfs)} PDF, {len(zips)} ZIP, {len(groups)} mã hồ sơ ({full} đủ GCN+GT, {len(groups) - full} thiếu một loại)')
    if nham:
        report(WARN, f'{len(nham)} file nằm trong thư mục hồ sơ khác mã (Bước 4 vẫn ghép theo tên file): ' + ', '.join(nham[:8])
               + (' …' if len(nham) > 8 else ''))
    if bad:
        report(WARN, f'{len(bad)} file tên sai cú pháp (sẽ bị bỏ qua): ' + ', '.join(n for n, _ in bad[:8]) + (' …' if len(bad) > 8 else ''))
    if hong:
        report(WARN, f'{len(hong)} PDF không mở được — Bước 4 ghi lỗi, không OCR; xin lại bản quét: '
               + ', '.join(f'{n} ({loi[:80]})' for n, loi in hong[:8]) + (' …' if len(hong) > 8 else ''))
    import kho
    if kho.tren_kho() and src.is_dir():
        from kho import kiem_tra
        kiem_tra.ban_trung(report, src)
    report(OK, f'Tổng {pages} trang → ước OCR LLM ~{pages * 12 / 60 / 16:.0f} phút với 4 hồ sơ × 4 trang song song (~12 s/trang kể cả dò hướng, đọc lại viết tay)')


def sap_xep(report, folder):
    """Chuyển PDF rời trong folder và các thư mục con (bộ hồ sơ, ZIP đã giải nén) vào <Mã>/ (ocr/ingest.sap_xep_cay), in từng file.
    Chạy trong bộ chạy kho: dời ngay trên kho Drive (kho/sap_xep.py), không chỉ bản kéo về."""
    src = Path(folder) if folder else None
    if not src or not src.is_dir():
        report(WARN, 'Sắp xếp hồ sơ: cần --incoming là thư mục → bỏ qua')
        return
    from kho import sap_xep as kho_sap_xep
    from kho.loi import KhoLoi
    try:
        res, tren_kho = kho_sap_xep.sap_xep(src)
    except KhoLoi as e:
        report(ERR, f'Sắp xếp trên kho Drive: {e}')
        return
    moved = [r for r in res if r[1] and not r[2]]
    for name, sub, note in res:
        if note:
            report(WARN, f'{name}: {note}' + (f' ({sub}/)' if sub else ''))
        else:
            report(OK, f'{name} → {sub}/')
    report(OK, (f'Đã chuyển {len(moved)} file vào {len({r[1] for r in moved})} thư mục hồ sơ'
                if moved else 'Không có PDF rời cần sắp xếp (hồ sơ đã nằm trong thư mục riêng)')
           + (f' — dời ngay trên kho Drive ({tren_kho})' if tren_kho and moved else ''))


def check_outputs(report, dot, luong=None):
    """Mã phiên trùng xét theo luồng: 'excel' → phan_loai/ hoặc bieu_mau/ đã có dữ liệu; 'ocr' → đã có kết quả OCR
    (config.ket_qua_ocr_cu, đúng tập Bước 4 từ chối); None → bất kỳ thư mục kết quả nào. Dòng sổ theo dõi chỉ có ý nghĩa với Bước 2."""
    if dot:
        td = config.thu_muc_dot(dot)
        if luong == 'ocr':
            cu = config.ket_qua_ocr_cu(td)
            report(ERR if cu else OK, f'Mã phiên "{dot}": '
                   + (f'ĐÃ có kết quả OCR ({", ".join(x.name for x in cu)}) tại {td["DOT"]} — tích "Ép chạy lại" ở Bước 4 hoặc chọn mã khác'
                      if cu else 'chưa có kết quả OCR'))
        else:
            khoa = ('PHAN_LOAI', 'BIEU_MAU') if luong == 'excel' else ('PHAN_LOAI', 'HO_SO', 'BIEU_MAU', 'BAO_CAO')
            co = [k for k in khoa if td[k].exists() and any(td[k].iterdir())]
            report(ERR if co else OK, f'Mã phiên "{dot}": ' + (f'ĐÃ có kết quả ({", ".join(k.lower() for k in co)}) tại {td["DOT"]} — chọn mã khác'
                                                         if co else 'chưa dùng'))
    if luong != 'ocr':
        tracker = config.THEO_DOI_PATH
        report(OK, f'Sổ theo dõi: {"có, Bước 2 sẽ giữ dữ liệu nhập tay" if tracker.exists() else "chưa có, Bước 2 sẽ tạo mới"}')
    report(OK, f'Dung lượng địa bàn {config.DIA_BAN}: đầu vào {_size(config.INPUT_DIR)}, các phiên {_size(config.DOT_DIR)}, bản đồ {_size(config.BAN_DO_DIR)}')
    dots = sorted(p.name for p in config.DOT_DIR.iterdir() if p.is_dir()) if config.DOT_DIR.exists() else []
    report(OK, f'Phiên đã có: {dots or "không"}')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Bước 0: kiểm tra môi trường, đầu vào, đầu ra')
    parser.add_argument('--luong', choices=('excel', 'ocr'), default=None,
                        help='Chỉ kiểm cho một luồng: excel = Bước 1→3 (Excel TDP, sổ theo dõi, đơn Word); '
                             'ocr = Bước 4→5 (hồ sơ quét, OCR, báo cáo). Không truyền = kiểm cả hai như trước.')
    parser.add_argument('--moi'); parser.add_argument('--cu'); parser.add_argument('--da-xu-ly')
    parser.add_argument('--da-xu-ly-sheet', default='BIEU 01')
    parser.add_argument('--incoming', help='Thư mục hoặc ZIP hồ sơ quét định đưa vào Bước 4')
    parser.add_argument('--sap-xep', action='store_true',
                        help='Chuyển PDF rời trong --incoming vào thư mục con theo hồ sơ (<Mã>/<Mã>-GCN.pdf, <Mã>-GT.pdf)')
    parser.add_argument('--dot', '--phien', '--run-id', '--batch-id', dest='dot', help='Mã phiên định dùng (kiểm trùng)')
    config.them_tham_so_dia_ban(parser)
    args = parser.parse_args(argv)
    config.ap_dung_dia_ban(args)
    luong = args.luong

    errors = []

    def report(level, msg):
        print(f'   {level} {msg}')
        if level == ERR:
            errors.append(msg)

    print('=' * 80)
    print('BƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY' + TIEU_DE_LUONG[luong])
    print('=' * 80)
    from kho import che_do, xac_thuc
    if che_do() == 'drive' or xac_thuc.co_token('nguoi'):
        from kho import kiem_tra
        print(f'\n[0] Kho dữ liệu chung Google Drive (chế độ {che_do()})')
        kiem_tra.kiem_kho(report, bat_buoc=che_do() == 'drive', dia_ban=config.DIA_BAN)
    print(f'\n[1] Công cụ (Python {sys.version.split()[0]}, thư mục dự án {config.PROJECT_ROOT})')
    check_tools(report, luong)
    if luong != 'ocr':
        print('\n[2] Excel đầu vào Bước 1')
        check_excel(report, '--moi', args.moi, bat_buoc=luong == 'excel')
        check_excel(report, '--cu', args.cu)
        check_excel(report, '--da-xu-ly', args.da_xu_ly, required_sheet=args.da_xu_ly_sheet)
        if luong == 'excel' and (args.incoming or args.sap_xep):
            report(WARN, '--incoming/--sap-xep không thuộc luồng Excel → bỏ qua')
    elif args.moi or args.cu or args.da_xu_ly:
        report(WARN, '--moi/--cu/--da-xu-ly không thuộc luồng hồ sơ quét → bỏ qua')
    if luong != 'excel':
        if args.sap_xep:
            print('\n[3a] Sắp xếp hồ sơ vào thư mục riêng')
            sap_xep(report, args.incoming)
        print('\n[3] Hồ sơ quét đầu vào Bước 4')
        check_incoming(report, args.incoming, bat_buoc=luong == 'ocr')
    print('\n[4] Đầu ra')
    check_outputs(report, args.dot, luong)
    print('\n' + '=' * 80)
    if errors:
        print(f'✗ {len(errors)} lỗi phải sửa trước khi chạy:')
        for e in errors:
            print(f'   - {e}')
        sys.exit(1)
    print('✅ Không có lỗi chặn. Xem các cảnh báo (⚠) nếu có.')


if __name__ == '__main__':
    main()
