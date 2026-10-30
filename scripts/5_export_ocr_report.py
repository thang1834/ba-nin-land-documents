"""
Bước 5: Xuất báo cáo thu thập theo mẫu Excel từ kết quả OCR ĐÃ RÀ SOÁT, rồi tính lại và kiểm.

Đầu vào: thư mục batch của Bước 4 (data/<địa bàn>/dot/<mã phiên>/) gồm ho_so/*.json (giá trị máy đọc)
         và ra_soat.xlsx (giá trị người kiểm đã sửa, trạng thái từng dòng); mẫu data/templates/excel/....xlsx.
Đầu ra:  data/<địa bàn>/dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<dd-mm-yyyy>_<HHhMM>.xlsx (ngày giờ xuất; mỗi lần xuất
         một file mới, không ghi đè); phiên OCR theo đơn vị (manifest có 'don_vi', dot/ocr_<đơn vị>) thêm tên đơn vị dạng mã:
         BaoCao_ThuThap_OCR_<đơn vị>_<dd-mm-yyyy>_<HHhMM>.xlsx — phiên đó gom hồ sơ của nhiều lần tải thêm, xuất đủ mọi hồ sơ
         data/<địa bàn>/dot/<mã phiên>/log/<tên báo cáo>_kiem.json + <tên báo cáo>_recalc_check.xlsx (bản tính lại bằng
         LibreOffice để đối chiếu).

Giá trị trong ra_soat.xlsx là giá trị nhập; ô khác giá trị máy đọc được ghi cũ → mới vào DoiChieu.

Chạy trên kho Drive (bộ chạy chay_tren_kho.py): đọc bảng rà soát thẳng trên Google Sheet dot/<mã phiên>/ra_soat (--ra-soat <tên bảng>
chọn bảng khác của phiên, ví dụ ra_soat_moi_20261026_101500); JSON hồ sơ, manifest, tong_ket do bộ chạy kéo về (không kéo ảnh trang).
Dòng "Loại bỏ" không vào báo cáo (liệt kê ở DoiChieu, STT trống).

Dòng ĐẠT CHUẨN = người kiểm đã đặt "Đã kiểm" VÀ đủ bốn cột C, D, I, J (chốt 23/10/2026). Hai chế độ:
  mặc định        chỉ xuất khi mọi dòng đạt chuẩn; còn dòng chưa đạt thì dừng, không tạo file.
  --tach-chua-dat xuất dòng đạt chuẩn vào Data gốc / Đã quét hoàn chỉnh (Xem lại thông tin trống); dòng chưa đạt
                  (chưa kiểm hoặc thiếu C/D/I/J) sang sheet "Chưa đạt chuẩn" cùng cột với Data gốc + cột lý do.

Cách chạy:
  python scripts/5_export_ocr_report.py --dot mau_2026-10-21
  python scripts/5_export_ocr_report.py --dot mau_2026-10-21 --tach-chua-dat
"""

import argparse
import json
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import excel_report, review, validate  # noqa: E402

REPORT_KEYS = [c for c, _ in review.DATA_COLUMNS]


def _restore_dates(row):
    for k in ('D', 'J'):
        v = row.get(k)
        if isinstance(v, str) and len(v) == 10 and v[4] == '-':
            try:
                row[k] = date.fromisoformat(v)
            except ValueError:
                pass
    return row


def _same(a, b):
    """Giá trị máy đọc (JSON) và giá trị trong bảng rà soát cùng nghĩa? Chuỗi so sau NFC — người kiểm gõ lại y hệt bằng dấu tổ hợp
    không bị ghi "Người kiểm sửa: cũ → mới" vào DoiChieu."""
    if a in ('', None) and b in ('', None):
        return True
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) < 1e-9
        except (TypeError, ValueError):
            return False
    return unicodedata.normalize('NFC', str(a)) == unicodedata.normalize('NFC', str(b))


def _fmt(v):
    if v in ('', None):
        return '(trống)'
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else str(v)


def merge_review(json_rows, reviewed, lech=None):
    """Ghép giá trị người kiểm vào dòng OCR. → (rows xuất, dòng loại bỏ, số dòng chưa kiểm).
    lech (dict, tùy chọn) nhận các chỗ lệch để main báo (rà soát 29/10/2026): 'trung_id' — ID dòng gặp lần thứ hai trở đi (sao chép dòng
    trong Excel quên xóa ID; dòng sau coi là thêm tay, không so với dòng máy đọc của dòng gốc); 'mat_json' — ID máy <Mã>#<n> không có
    JSON hồ sơ (ho_so/ bị xóa / dời, hoặc hồ sơ lỗi khi OCR — không coi là thêm tay); 'trang_thai_la' — [(ID, giá trị)] ô trạng thái
    ngoài danh mục (dán đè qua dropdown), tính là chưa kiểm."""
    by_id = {r['_id']: r for r in json_rows if r.get('_id')}
    rows, removed, unreviewed = [], [], 0
    lech = {} if lech is None else lech
    for k in ('trung_id', 'mat_json', 'trang_thai_la'):
        lech[k] = []
    da_gap = set()
    for rec in reviewed:
        trung = bool(rec['_id']) and rec['_id'] in da_gap
        da_gap.add(rec['_id'])
        if trung and rec['_id'] not in lech['trung_id']:
            lech['trung_id'].append(rec['_id'])
        base = None if trung else by_id.get(rec['_id'])
        manual = base is None
        mat_json = manual and not trung and bool(re.fullmatch(r'.+#\d+', rec['_id'] or ''))
        if manual:
            if not rec['_ma_ho_so']:
                continue
            base = {k: '' for k in REPORT_KEYS}
            base.update({'AY': rec.get('AY') or 'Loại 4', '_ma_ho_so': rec['_ma_ho_so'], '_file_gcn': '', '_file_gt': '',
                         '_rel': 'Dòng người kiểm thêm tay', '_so_trang': '', '_issues': ['Dòng thêm tay khi rà soát, không có giá trị máy đọc'],
                         '_fields_src': {}, '_id': rec['_id'] or f"{rec['_ma_ho_so']}#tay"})
            if mat_json:
                base.update({'_rel': 'Có ID máy nhưng không thấy JSON hồ sơ',
                             '_issues': [f'ID {rec["_id"]} của máy đọc nhưng không thấy JSON hồ sơ trong ho_so/ (bị xóa / dời, hoặc hồ sơ lỗi '
                                         'khi OCR): không đối chiếu được giá trị máy đọc, tên file GCN/GT trống']})
        else:
            base = dict(base)
            base['_issues'] = list(base.get('_issues', []))
        if rec['_trang_thai'] == review.STATUS_LOAI:
            removed.append({'ma_ho_so': rec['_ma_ho_so'], 'ten_file': base.get('_file_gcn', ''), 'loai': 'GCN',
                            'ly_do': 'Loại bỏ khi rà soát' + (f': {rec["_ghi_chu_kiem"]}' if rec['_ghi_chu_kiem'] else '')
                                     + f' (ID {rec["_id"] or "thêm tay"}, {_fmt(base.get("H"))})'})
            continue
        if mat_json:
            lech['mat_json'].append(rec['_id'])
        diffs = []
        for c in REPORT_KEYS:
            if c not in rec:
                continue
            if manual and rec[c] in ('', None):
                continue                      # dòng thêm tay: ô trống là chưa điền, giữ mặc định
            if not _same(base.get(c, ''), rec[c]):
                diffs.append(f'{c}: {_fmt(base.get(c, ""))} → {_fmt(rec[c])}')
                base[c] = rec[c]
        if mat_json:
            diffs = []                        # không có giá trị máy đọc để so: không ghi "Người kiểm sửa: (trống) → …"
        notes = []
        if diffs:
            notes.append('Người kiểm sửa: ' + '; '.join(diffs))
        if rec['_ghi_chu_kiem']:
            notes.append('Ghi chú người kiểm: ' + rec['_ghi_chu_kiem'])
        base['_issues'] = notes + base['_issues']     # ghi chú người kiểm đứng trước cảnh báo máy
        base['_phan_loai'] = validate.classify(base)
        validate.ap_dung_dia_chi_bddc(base)           # X/B/V/W tính lại theo giá trị sau rà soát
        if base['_dia_chi_chua_2_cap'] and not any(i.startswith('Địa chỉ thửa chưa chuyển') for i in base['_issues']):
            base['_issues'].append('Địa chỉ thửa chưa chuyển được sang 2 cấp: ' + base['_dia_chi_chua_2_cap'])
        # Lý do chưa đạt chuẩn: chưa kiểm (giá trị máy đọc, chưa đối chiếu ảnh) và/hoặc thiếu C/D/I/J
        ly_do = []
        if rec['_trang_thai'] != review.STATUS_DA:
            unreviewed += 1
            if rec['_trang_thai'] in review.STATUSES:
                ly_do.append('Chưa kiểm')
            else:
                lech['trang_thai_la'].append((rec['_id'] or rec['_ma_ho_so'], rec['_trang_thai']))
                ly_do.append(f'Trạng thái "{rec["_trang_thai"]}" không hợp lệ (chỉ nhận {" / ".join(review.STATUSES)})')
        if base['_phan_loai'] != 'Đủ C, D, I, J':
            ly_do.append(base['_phan_loai'])
        base['_ly_do_chua_dat'] = '; '.join(ly_do)
        rows.append(base)
    return rows, removed, unreviewed


def tach_dat_chuan(rows):
    """→ (dòng đạt chuẩn, dòng chưa đạt) theo '_ly_do_chua_dat' do merge_review ghi."""
    dat = [r for r in rows if not r.get('_ly_do_chua_dat')]
    return dat, [r for r in rows if r.get('_ly_do_chua_dat')]


def doc_ra_soat_kho(ma_phien, ten=None):
    """Bảng rà soát của phiên trên kho (Google Sheet) → (đường dẫn logic, dòng như review.read_review)."""
    import kho
    from kho import dinh_danh as dd
    from kho.bang import BangRef
    from kho.loi import KhoLoi
    ten = Path(ten).name if ten else 'ra_soat.xlsx'
    p = f'{config.DIA_BAN}/dot/{ma_phien}/{ten if ten.endswith(".xlsx") else ten + ".xlsx"}'
    try:
        k, b = kho.mo_kho_bang()
        t = k.thong_tin(p)
        if t is None or t.kieu != dd.SHEET:
            raise SystemExit(f'✗ Không thấy bảng rà soát {p} (Google Sheet) trên kho; chạy Bước 4 --chi-tao-ra-soat nếu cần')
        return PurePosixPath(p), review.doc_ra_soat_sheets(b, BangRef(t.id, review.SHEET))
    except KhoLoi as e:
        raise SystemExit(f'✗ Không đọc được bảng rà soát trên kho: {e}') from None


def ten_bang_kho(ma_phien):
    """Tên các bảng rà soát (ra_soat*) của phiên trên kho — chỉ để cảnh báo bang_tao_sau; lỗi kho → [] (không chặn Bước 5)."""
    import kho
    from kho import dinh_danh as dd
    from kho.loi import KhoLoi
    try:
        k, _ = kho.mo_kho_bang()
        return [dd.ten(x.duong_dan) for x in k.liet_ke(f'{config.DIA_BAN}/dot/{ma_phien}') if dd.ten(x.duong_dan).startswith('ra_soat')]
    except KhoLoi:
        return []


def bang_tao_sau(dang_dung, cac_ten):
    """Bảng rà soát của phiên tạo SAU bảng đang dùng → tên, mới nhất trước. ra_soat.xlsx là bảng đầu; --phan-tich-lai /
    --chi-tao-ra-soat không ghi đè bảng cũ mà tạo ra_soat_moi_<giờ>. Rà soát T8-903 (29/10/2026): xuất trên bảng cũ sau
    --phan-tich-lai thì mọi ô máy đọc mới khác bảng bị ghi "Người kiểm sửa" — Bước 5 cảnh báo. Bảng tên khác (tự đặt) → [].
    ra_soat.xlsx tạo lại sau ra_soat_moi_* (đổi tên bảng hỏng rồi --chi-tao-ra-soat) thì không biết được: giờ tạo Sheet trên Drive là
    lúc chuyển phiên lên kho, bảng kéo về máy là file xuất mới, giờ sửa đổi mỗi lần Lưu — chữ cảnh báo dặn bỏ qua trường hợp đó."""
    def moc(ten):
        ten = Path(str(ten)).name
        if ten in ('ra_soat.xlsx', 'ra_soat'):
            return ''
        m = re.fullmatch(r'ra_soat_moi_(\d{8}_\d{6})(?:\.xlsx)?', ten)
        return m.group(1) if m else None
    m0 = moc(dang_dung)
    if m0 is None:
        return []
    return sorted({Path(str(t)).name for t in cac_ten if (moc(t) or '') > m0}, reverse=True)


def main():
    parser = argparse.ArgumentParser(description='Bước 5: xuất báo cáo Excel theo mẫu và kiểm công thức')
    parser.add_argument('--dot', '--phien', '--batch-id', dest='batch_id', required=True, help='Mã phiên Bước 4')
    config.them_tham_so_dia_ban(parser)
    parser.add_argument('--template', default=str(config.EXCEL_OCR_TEMPLATE))
    parser.add_argument('--out-dir', default=None)
    parser.add_argument('--ra-soat', default=None, help='Bảng rà soát (mặc định <batch>/ra_soat.xlsx; trên kho: tên bảng của phiên)')
    parser.add_argument('--tach-chua-dat', action='store_true',
                        help='Xuất dòng đạt chuẩn (Đã kiểm, đủ C/D/I/J); dòng chưa đạt sang sheet "Chưa đạt chuẩn". '
                             'Không có cờ này: còn dòng chưa đạt thì dừng, không tạo báo cáo')
    args = parser.parse_args()

    print('=' * 80)
    print('BƯỚC 5: XUẤT BÁO CÁO THU THẬP OCR THEO MẪU')
    print('=' * 80)
    config.ap_dung_dia_ban(args)
    td = config.thu_muc_dot(args.batch_id)
    batch_dir = td['DOT']
    if not (batch_dir / 'tong_ket.json').exists():
        raise SystemExit(f'✗ Chưa có kết quả Bước 4 cho batch {args.batch_id} ({batch_dir})')
    try:                                      # đọc ngay, trước cổng kiểm mẫu và ghép bảng: file cụt / bị dời → ✗ có cách xử lý
        with open(batch_dir / 'tong_ket.json', encoding='utf-8') as f:
            stats = json.load(f)
    except (OSError, ValueError) as e:
        raise SystemExit(f'✗ Không đọc được tong_ket.json của phiên {args.batch_id} ({type(e).__name__}: {e}) — file hỏng / ghi dở: đổi tên '
                         'file đó rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" (--chi-tao-ra-soat) để dựng lại tổng kết từ JSON hồ sơ') from None
    try:
        with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
            manifest = json.load(f)
    except (OSError, ValueError) as e:
        raise SystemExit(f'✗ Không đọc được manifest.json của phiên {args.batch_id} ({type(e).__name__}: {e}) — file bị xóa / dời / hỏng: '
                         'chép lại từ bản sao (thư mục _cu_… của phiên, máy khác) hoặc chạy lại Bước 4 "Ép chạy lại"') from None
    template = Path(args.template)
    if not template.exists():
        raise SystemExit(f'✗ Không thấy mẫu {template}')

    print(f'\n[1] Cổng kiểm mẫu: {template.name}')
    info, problems = excel_report.check_template(template)
    if problems:
        raise SystemExit('✗ Mẫu không đạt:\n  - ' + '\n  - '.join(problems))
    print(f'   ✓ 6 sheet đúng, cột B/C/D/I/J đúng vị trí; công thức mẫu ở {len(info["formulas"])} cột; '
          f'dữ liệu phiên cũ trong mẫu sẽ bị bỏ: {info["old_rows"]}')

    print('\n[2] Gom dòng người–thửa (máy đọc) và ghép bảng rà soát...')
    json_rows, id_dau = [], {}
    from ocr import ingest
    for p in ingest.tim_json_ho_so(batch_dir):
        with open(p, encoding='utf-8') as f:
            hs = json.load(f)
        if hs.get('id_dau'):                  # hồ sơ OCR lại vào cùng phiên (Bước 4 theo đơn vị): dòng của lần trước có số ID nhỏ hơn
            id_dau[hs['ma_ho_so']] = hs['id_dau']
        for n, r in enumerate(hs['rows'], 1):
            r.setdefault('_id', f"{hs['ma_ho_so']}#{n}")
            json_rows.append(_restore_dates(review.sach_sau(r)))      # JSON đợt cũ có thể còn ký tự điều khiển
    import kho
    if kho.tren_kho() and not (args.ra_soat and Path(args.ra_soat).exists()):
        ra_soat, reviewed = doc_ra_soat_kho(args.batch_id, args.ra_soat)
        cac_bang, thu_muc_bang = ten_bang_kho(args.batch_id), None
    else:
        ra_soat = Path(args.ra_soat) if args.ra_soat else batch_dir / 'ra_soat.xlsx'
        if not ra_soat.exists():
            raise SystemExit(f'✗ Không thấy bảng rà soát {ra_soat}; chạy 4_ocr_processor.py --chi-tao-ra-soat nếu cần')
        reviewed = review.read_review(ra_soat)
        cac_bang, thu_muc_bang = [p.name for p in batch_dir.glob('ra_soat_moi_*.xlsx')], batch_dir
    lech = {}
    all_rows, removed, unreviewed = merge_review(json_rows, reviewed, lech)
    rows, chua_dat = tach_dat_chuan(all_rows)
    thieu = sum(1 for r in chua_dat if r['_phan_loai'] != 'Đủ C, D, I, J')
    print(f'   Máy đọc {len(json_rows)} dòng; bảng rà soát {len(reviewed)} dòng → loại bỏ {len(removed)}; '
          f'đạt chuẩn {len(rows)}; chưa đạt {len(chua_dat)} (chưa kiểm {unreviewed}, thiếu C/D/I/J {thieu})')
    moi_hon = bang_tao_sau(ra_soat.name, cac_bang)
    if moi_hon:
        print(f'   ⚠ Phiên có bảng rà soát tạo sau bảng đang dùng ({", ".join(moi_hon[:3])}{" …" if len(moi_hon) > 3 else ""}): sau '
              f'--phan-tich-lai bảng {ra_soat.name} giữ giá trị máy đọc cũ — ô máy đọc mới khác bảng bị ghi "Người kiểm sửa" trong '
              f'DoiChieu. Dùng bảng mới: ô Bảng rà soát của Bước 5 trên giao diện, dòng lệnh --ra-soat '
              + (moi_hon[0] if thu_muc_bang is None else f'"{thu_muc_bang / moi_hon[0]}"')
              + (f' — {ra_soat.name} vừa tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng rà soát) thì nó mới hơn các bảng trên: bỏ qua dòng này'
                 if ra_soat.name in ('ra_soat.xlsx', 'ra_soat') else ''))
    if lech['trung_id']:
        print(f'   ⚠ Bảng rà soát có ID dòng trùng ({", ".join(lech["trung_id"][:5])}{"…" if len(lech["trung_id"]) > 5 else ""}): dòng sau '
              'coi là dòng thêm tay — dòng chép để thêm người thì xóa ô ID dòng của nó, dán trùng thì xóa dòng thừa')
    cu_lai = [i for i in lech['mat_json'] if (m := re.fullmatch(r'(.+)#(\d+)', i)) and 0 < int(m[2]) < id_dau.get(m[1], 0)]
    mat = [i for i in lech['mat_json'] if i not in cu_lai]
    if cu_lai:                                # RV-4: Bước 4 giữ dòng cũ đã rà soát của hồ sơ OCR lại — có thể xuất trùng với dòng mới
        print(f'   ⚠ {len(cu_lai)} dòng của lần OCR trước của hồ sơ đã OCR lại vẫn được xuất ({", ".join(cu_lai[:5])}'
              f'{"…" if len(cu_lai) > 5 else ""}) — dòng máy đọc mới của các hồ sơ đó cũng có trong bảng: đặt Loại bỏ cho dòng không dùng '
              'để không xuất trùng; dòng cũ không có tên file GCN/GT trong báo cáo')
    if mat:
        print(f'   ⚠ {len(mat)} dòng có ID máy nhưng không thấy JSON hồ sơ ({", ".join(mat[:5])}'
              f'{"…" if len(mat) > 5 else ""}) — ho_so/ của phiên bị xóa / dời, hoặc hồ sơ lỗi khi OCR: báo cáo không có tên '
              'file GCN/GT và không ghi được cũ → mới cho các dòng này')
    la = '; '.join(f'"{v}" ở {i}' for i, v in lech['trang_thai_la'][:5]) + ('…' if len(lech['trang_thai_la']) > 5 else '')
    if chua_dat and not args.tach_chua_dat:
        raise SystemExit(f'✗ Còn {len(chua_dat)} dòng chưa đạt chuẩn trong {ra_soat.name} (chưa kiểm {unreviewed}, thiếu C/D/I/J {thieu}). '
                         + (f'Trạng thái rà soát không hợp lệ: {la} — chỉ nhận {" / ".join(review.STATUSES)}, chọn lại trong ô. '
                            if la else '')
                         + 'Đối chiếu ảnh, điền đủ C/D/I/J và đặt Đã kiểm / Loại bỏ; hoặc chạy với --tach-chua-dat để xuất dòng đạt chuẩn, '
                         'dòng chưa đạt sang sheet "Chưa đạt chuẩn".')
    if la:
        print(f'   ⚠ Trạng thái rà soát không hợp lệ: {la} — tính là chưa kiểm (chỉ nhận {" / ".join(review.STATUSES)})')
    stats['bo_qua'] = [e for e in manifest['files'] if e['trang_thai'] != 'ok'] + removed
    stats['dong_co_van_de'] = sum(1 for r in rows if r.get('_issues'))

    out_dir = Path(args.out_dir) if args.out_dir else td['BAO_CAO']
    don_vi = config.chuan_hoa_ten(manifest.get('don_vi') or '')          # phiên OCR theo đơn vị: tên đơn vị trong tên báo cáo
    out_path = out_dir / f'BaoCao_ThuThap_OCR_{don_vi + "_" if don_vi else ""}{datetime.now().strftime("%d-%m-%Y_%Hh%M")}.xlsx'
    print(f'\n[3] Ghi báo cáo: {out_path}')
    out_path, extra = excel_report.write_report(template, rows, out_path, args.batch_id, stats, chua_dat)
    print(f'   ✓ Data gốc {extra["dong"]} dòng; Đã quét hoàn chỉnh {extra["du_CDIJ"]}; Xem lại thông tin {extra["can_bo_sung"]}'
          + (f'; Chưa đạt chuẩn {extra["chua_dat"]} (sheet riêng)' if chua_dat else ''))

    print('\n[4] Tính lại công thức trên bản sao (LibreOffice) và kiểm...')
    log_dir = td['LOG']
    check = excel_report.recalc_check(out_path, len(rows), log_dir)
    for k in check['kiem']:
        print(f'   - {k}')
    for e in check['loi']:
        print(f'   ✗ {e}')
    result = {'batch_id': args.batch_id, 'bao_cao': str(out_path), 'mau': str(template), 'ra_soat': str(ra_soat),
              'thoi_gian': datetime.now().isoformat(timespec='seconds'),
              'thong_ke': {k: v for k, v in stats.items() if k != 'bo_qua'}, 'dong': extra['dong'], 'du_CDIJ': extra['du_CDIJ'],
              'can_bo_sung': extra['can_bo_sung'], 'loai_bo_khi_ra_soat': len(removed), 'chua_kiem': unreviewed,
              'chua_dat_chuan': len(chua_dat), 'kiem_cong_thuc': check}
    log_dir.mkdir(parents=True, exist_ok=True)
    kiem_path = log_dir / f'{out_path.stem}_kiem.json'          # mỗi báo cáo một file kiểm (cạnh <tên>_recalc_check.xlsx)
    with open(kiem_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1, default=str)

    print('\n' + '=' * 80)
    if check['dat']:
        print('✅ BÁO CÁO ĐẠT KIỂM CÔNG THỨC (vẫn cần mở Excel kiểm font/màu/dropdown và truy vết DoiChieu)')
    else:
        print(f'⚠ BÁO CÁO CHƯA ĐẠT NGHIỆM THU: xem lỗi ở trên và dot/{args.batch_id}/log/{kiem_path.name}')
    print(f'📁 {out_path}')
    print(f'   PDF hợp lệ {stats.get("pdf_hop_le")} / bỏ qua {stats.get("pdf_bo_qua")} / lỗi {stats.get("pdf_loi")}; hồ sơ {stats.get("ho_so")}; '
          f'dòng đạt chuẩn {extra["dong"]} (loại bỏ khi rà soát {len(removed)}); có ghi chú phải kiểm {stats["dong_co_van_de"]}')
    if chua_dat:
        print(f'   ⚠ {len(chua_dat)} dòng chưa đạt chuẩn (chưa kiểm {unreviewed}, thiếu C/D/I/J {thieu}) nằm ở sheet "Chưa đạt chuẩn", '
              'KHÔNG có trong Data gốc: rà soát xong thì chạy lại Bước 5 để đưa vào báo cáo')
    print('=' * 80)


if __name__ == '__main__':
    main()
