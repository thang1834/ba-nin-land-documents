"""
Bước 5: Xuất báo cáo thu thập theo mẫu Excel từ kết quả OCR ĐÃ RÀ SOÁT, rồi tính lại và kiểm.

Đầu vào: thư mục batch của Bước 4 (data/<địa bàn>/dot/<mã phiên>/) gồm ho_so/*.json (giá trị máy đọc)
         và ra_soat.xlsx (giá trị người kiểm đã sửa, trạng thái từng dòng); mẫu data/templates/excel/....xlsx.
Đầu ra:  data/<địa bàn>/dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<yyyy-mm-dd>_<HHmm>.xlsx (ngày giờ xuất; mỗi lần xuất
         một file mới, không ghi đè); phiên OCR theo đơn vị (manifest có 'don_vi', dot/ocr_<đơn vị>) thêm tên đơn vị dạng mã:
         BaoCao_ThuThap_OCR_<đơn vị>_<yyyy-mm-dd>_<HHmm>.xlsx — phiên đó gom hồ sơ của nhiều lần tải thêm, xuất đủ mọi hồ sơ
         data/<địa bàn>/dot/<mã phiên>/log/<tên báo cáo>_kiem.json + <tên báo cáo>_recalc_check.xlsx (bản tính lại bằng
         LibreOffice để đối chiếu).

Giá trị trong ra_soat.xlsx là giá trị nhập; ô khác giá trị máy đọc được ghi cũ → mới vào DoiChieu.
Mẫu (05/11/2026): template BIEU 01 người dùng gửi (bản trắng ở data/templates/excel), cột theo quy định nhập cachnhap.txt — giữ công thức
của mẫu ở Y, AC, AD, AH, AI, AM, AN, AX, BA, BC, BD, BG, BI, BJ (BC/BD chỉ khi I là CCCD 12 số); báo cáo thêm sheet DoiChieu.

Dòng "Loại bỏ" không vào báo cáo (liệt kê ở DoiChieu, STT trống).
Danh sách đã làm (Biểu 1 — da_lam.py, 07/11/2026; dia_ban.json "da_lam"): dòng có C hoặc mã hồ sơ trong danh sách KHÔNG vào báo cáo và không
đánh dấu sổ (DoiChieu "Bỏ qua / lỗi", log ⚠ liệt kê); dòng có tờ/thửa V/W trùng một dòng của danh sách dưới mã khác (hoặc thửa UBND đã rà)
chỉ ghi chú ở DoiChieu, vẫn xuất. Chưa khai danh sách thì như trước.

Dòng ĐẠT CHUẨN = người kiểm đã đặt "Đã kiểm" VÀ đủ bốn cột C, D, I, J (chốt 23/10/2026). Hai chế độ:
  mặc định        chỉ xuất khi mọi dòng đạt chuẩn; còn dòng chưa đạt thì dừng, không tạo file.
  --tach-chua-dat xuất dòng đạt chuẩn vào BIEU 01; dòng chưa đạt (chưa kiểm hoặc thiếu C/D/I/J) sang sheet "Chưa đạt chuẩn"
                  cùng cột với BIEU 01 + cột lý do.

Báo cáo gom nhiều thôn (02/11/2026): nhiều --dot (--dot ocr_an_duc ocr_cho_sa) hoặc --ca-xa (mọi phiên ocr_<thôn> của thon.json đã
OCR xong; thôn chưa xong chỉ được liệt kê) → mỗi phiên ghép bảng ra_soat.xlsx của nó, nối dòng; cột ghi chú DoiChieu mở đầu "Thôn: <tên>".
Ghi ở data/<địa bàn>/bao_cao_ocr/<yyyy-mm-dd>/BaoCao_ThuThap_OCR_<xã>_<yyyy-mm-dd>_<HHmm>.xlsx (mỗi ngày một thư mục, cùng thư mục
hồ sơ xuất kèm và file Thông báo — 18/11/2026), file kiểm ở bao_cao_ocr/log/.
Phiên đơn ĐKĐĐ chưa có GCN (dot/ddk_<thôn>, Bước 4 --loai ddk, 05/11/2026): tên báo cáo thêm _ddk; dòng đơn (ocr/don_dkdd.is_ddk_row) C tính lại
từ mã xã + T/U của bảng rà soát, V/W trống, AY Loại 5; --xuat-ho-so chép theo cột C của từng dòng (<C>-GCN.pdf = đơn, <C>-GT.pdf = CCCD, khớp
công thức AX); sổ theo dõi đánh dấu "Đã thu CCCD" + "Đơn ĐKĐĐ" = C + "Phiên ĐKĐĐ" theo T/U.

Cập nhật sổ theo dõi (02/11/2026, mặc định; --khong-cap-nhat-so để tắt): sau khi ghi báo cáo, mỗi dòng đạt chuẩn có Số tờ / Số thửa
BĐĐC (V/W) đánh dấu thửa "<V>_<W>" của sổ THEO_DOI_GCN.xlsx: "Đã thu GCN" = Đã thu GCN khi ô trống / "Chưa" (không đổi "Không áp
dụng"), "Hồ sơ GCN/GT" (mã hồ sơ) + "Phiên GCN/GT" (phiên OCR) điền khi ô mã trống (ô đã có mã khác giữ nguyên, báo xung đột);
"Tên file GCN" / "Tên file CCCD" ghi tên PDF của hồ sơ vào ô trống, hồ sơ có -GT.pdf thì "Đã thu CCCD" (09/11/2026).
Không đụng cột khác; sao lưu theo_doi/sao_luu/ trước khi ghi. Chưa có sổ, sổ cấu trúc cũ (chạy Bước 2 một lần để chuyển),
sổ đang mở trong Excel → chỉ cảnh báo, báo cáo vẫn đã ghi.

Xuất kèm thư mục hồ sơ (05/11/2026, --xuat-ho-so): chép file GCN/GT (theo manifest.json của phiên: mục 'ok', loại GCN/GT, nằm ở
ho_so/<Mã>/) của mọi hồ sơ có dòng trong BIEU 01 vào thư mục <tên báo cáo>_ho_so/ cạnh file báo cáo:
  theo-ho-so  mỗi hồ sơ một thư mục con <Mã hồ sơ>/ (ví dụ "AA 123456/"), giữ tên file gốc
  chung       mọi file chung một thư mục; tên file chưa mở đầu bằng mã hồ sơ thì thêm "<Mã> - " phía trước
Trùng tên thì thêm " (2)", " (3)"… — không đè. Chỉ chép, không dời / sửa file gốc.

Sổ bàn giao (14/11/2026, ban_giao.py): hồ sơ đã có trong data/<địa bàn>/ban_giao/handover_count.xlsx (người dùng bấm "Đánh dấu
đã bàn giao" cho báo cáo đã mang đi) KHÔNG xuất lại — liệt kê ở DoiChieu "Bỏ qua / lỗi" ("Đã bàn giao ngày …"), tên báo cáo thêm _dot<N>
(đợt bàn giao thứ N). Hồ sơ đã bàn giao mà bảng rà soát đổi sau đó (dấu nội dung khác) → log ⚠. --ke-ca-da-ban-giao xuất cả;
--chi-sua-sau-ban-giao chỉ xuất hồ sơ đã bàn giao bị sửa sau đó (bản bổ sung, tên _bo_sung). <tên báo cáo>_kiem.json ghi "ho_so"
{mã: phiên, thôn, số dòng, dấu nội dung} của hồ sơ trong BIEU 01 — nguồn của lần đánh dấu bàn giao.

Thông báo kết quả đăng ký đất đai (16/11/2026, --thong-bao; thong_bao_kq.py): mỗi hồ sơ đơn ĐKĐĐ có dòng trong BIEU 01 một thông báo (như
nút Thông báo của trang Nhập đơn), gộp một file Word ThongBao_KetQua_<…>.docx cạnh báo cáo, mỗi thông báo vừa một trang (nhiều thửa:
hai trang) và bắt đầu ở trang lẻ — in hai mặt. Thông tin lấy từ đơn đã lưu ở trang Nhập đơn (sổ nhap_don/), đơn giấy thì từ bảng rà
soát; loại đất trống lấy theo danh sách phân loại Bước 1, thời hạn trống như cột Thời hạn của báo cáo. Số <n>/TB-ĐKĐĐ đánh tự động theo thứ tự STT, tiếp sau số
lớn nhất đã cấp trong năm (--tb-so-dau: số bắt đầu), ngày --tb-ngay (mặc định hôm nay); sổ số đã cấp thong_bao/so_thong_bao.json —
không cấp trùng, hồ sơ đã có số giữ số cũ. Hồ sơ GCN không có thông báo.

Cách chạy:
  python scripts/5_export_ocr_report.py --dot mau_2026-10-21
  python scripts/5_export_ocr_report.py --dot mau_2026-10-21 --tach-chua-dat
  python scripts/5_export_ocr_report.py --ca-xa --tach-chua-dat          # gom mọi thôn đã OCR xong
  python scripts/5_export_ocr_report.py --ca-xa --kem-ddk                # gom cả phiên đơn ĐKĐĐ ddk_<thôn> đã xong (14/11/2026)
  python scripts/5_export_ocr_report.py --dot ocr_an_duc --xuat-ho-so theo-ho-so
  python scripts/5_export_ocr_report.py --dot ddk_an_duc --thong-bao --tb-ngay 20/11/2026   # kèm Thông báo kết quả đăng ký (16/11/2026)
"""

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ban_giao  # noqa: E402
import config  # noqa: E402
import da_lam  # noqa: E402
import thong_bao_kq  # noqa: E402
from ocr import ban_giao_hai_bo, don_dkdd, excel_report, review, validate  # noqa: E402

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


def merge_review(json_rows, reviewed, deviation=None):
    """Ghép giá trị người kiểm vào dòng OCR. → (rows xuất, dòng loại bỏ, số dòng chưa kiểm).
    lech (dict, tùy chọn) nhận các chỗ lệch để main báo (rà soát 29/10/2026): 'trung_id' — ID dòng gặp lần thứ hai trở đi (sao chép dòng
    trong Excel quên xóa ID; dòng sau coi là thêm tay, không so với dòng máy đọc của dòng gốc); 'mat_json' — ID máy <Mã>#<n> không có
    JSON hồ sơ (ho_so/ bị xóa / dời, hoặc hồ sơ lỗi khi OCR — không coi là thêm tay); 'trang_thai_la' — [(ID, giá trị)] ô trạng thái
    ngoài danh mục (dán đè qua dropdown), tính là chưa kiểm."""
    by_id = {r['_id']: r for r in json_rows if r.get('_id')}
    rows, removed, unreviewed = [], [], 0
    deviation = {} if deviation is None else deviation
    for k in ('trung_id', 'mat_json', 'trang_thai_la'):
        deviation[k] = []
    done_gap = set()
    for rec in reviewed:
        center = bool(rec['_id']) and rec['_id'] in done_gap
        done_gap.add(rec['_id'])
        if center and rec['_id'] not in deviation['trung_id']:
            deviation['trung_id'].append(rec['_id'])
        base = None if center else by_id.get(rec['_id'])
        manual = base is None
        face_json = manual and not center and bool(re.fullmatch(r'.+#\d+', rec['_id'] or ''))
        if manual:
            if not rec['_ma_ho_so']:
                continue
            base = {k: '' for k in REPORT_KEYS}
            base.update({'AY': rec.get('AY') or (don_dkdd.THAT_CLASSIFICATION if don_dkdd.is_ddk_row(rec) else 'Loại 4'), '_ma_ho_so': rec['_ma_ho_so'], '_file_gcn': '', '_file_gt': '',
                         '_rel': 'Dòng người kiểm thêm tay', '_so_trang': '', '_issues': ['Dòng thêm tay khi rà soát, không có giá trị máy đọc'],
                         '_fields_src': {}, '_id': rec['_id'] or f"{rec['_ma_ho_so']}#tay"})
            if face_json:
                base.update({'_rel': 'Có ID máy nhưng không thấy JSON hồ sơ',
                             '_issues': [f'ID {rec["_id"]} của máy đọc nhưng không thấy JSON hồ sơ trong ho_so/ (bị xóa / dời, hoặc hồ sơ lỗi '
                                         'khi OCR): không đối chiếu được giá trị máy đọc, tên file GCN/GT trống']})
        else:
            base = dict(base)
            base['_issues'] = list(base.get('_issues', []))
            base.setdefault('_dia_chi_goc', base.get('X') or '')   # JSON trước 02/11/2026: X máy đọc — xã cũ để quy đổi tờ (V/W)
        if rec['_trang_thai'] == review.STATUS_REJECTED:
            removed.append({'ma_ho_so': rec['_ma_ho_so'], 'ten_file': base.get('_file_gcn', ''), 'loai': 'GCN',
                            'ly_do': 'Loại bỏ khi rà soát' + (f': {rec["_ghi_chu_kiem"]}' if rec['_ghi_chu_kiem'] else '')
                                     + f' (ID {rec["_id"] or "thêm tay"}, {_fmt(base.get("H"))})'})
            continue
        if face_json:
            deviation['mat_json'].append(rec['_id'])
        diffs = []
        for c in REPORT_KEYS:
            if c not in rec:
                continue
            if manual and rec[c] in ('', None):
                continue                      # dòng thêm tay: ô trống là chưa điền, giữ mặc định
            if not _same(base.get(c, ''), rec[c]):
                diffs.append(f'{c}: {_fmt(base.get(c, ""))} → {_fmt(rec[c])}')
                base[c] = rec[c]
        if face_json:
            diffs = []                        # không có giá trị máy đọc để so: không ghi "Người kiểm sửa: (trống) → …"
        notes = []
        if diffs:
            notes.append('Người kiểm sửa: ' + '; '.join(diffs))
        if rec['_ghi_chu_kiem']:
            notes.append('Ghi chú người kiểm: ' + rec['_ghi_chu_kiem'])
        base['_issues'] = notes + base['_issues']     # ghi chú người kiểm đứng trước cảnh báo máy
        base['_phan_loai'] = validate.classify(base)
        validate.apply_bddc_address(base)           # X/B/V/W tính lại theo giá trị sau rà soát
        # AB/AG/AL phải đúng chữ danh sách chọn của mẫu: ô trống / ngoài danh sách (bảng rà soát trước 05/11/2026 ghi nguyên văn GCN)
        # → tính theo sổ đỏ/sổ hồng + loại đất; ô người kiểm chọn đúng danh sách giữ nguyên
        for c, old, new in validate.apply_origin(base, keep_in_list=True):
            base['_issues'].append(f'{c} tính theo sổ đỏ/sổ hồng (ngày cấp) và loại đất: {_fmt(old)} → {new}')
        # Lý do chưa đạt chuẩn: chưa kiểm (giá trị máy đọc, chưa đối chiếu ảnh) và/hoặc thiếu C/D/I/J
        reason = []
        if rec['_trang_thai'] != review.STATUS_DONE:
            unreviewed += 1
            if rec['_trang_thai'] in review.STATUSES:
                reason.append('Chưa kiểm')
            else:
                deviation['trang_thai_la'].append((rec['_id'] or rec['_ma_ho_so'], rec['_trang_thai']))
                reason.append(f'Trạng thái "{rec["_trang_thai"]}" không hợp lệ (chỉ nhận {" / ".join(review.STATUSES)})')
        if not str(base.get('_phan_loai') or '').startswith('Đủ'):
            reason.append(base['_phan_loai'])
        base['_ly_do_chua_dat'] = '; '.join(reason)
        rows.append(base)
    return rows, removed, unreviewed


def _filter_done(g, data, done_set, done_status):
    """Bước 5 với danh sách đã làm (da_lam.DaLam, Biểu 1 — 07/11/2026): dòng có C (số phát hành GCN sau rà soát) hoặc mã hồ sơ trong danh
    sách → bỏ khỏi báo cáo (vào g['removed'] như dòng Loại bỏ → DoiChieu "Bỏ qua / lỗi"), ghi da_lam_bo {mã: [dòng Biểu 1]}; dòng còn lại
    có tờ/thửa V/W trùng một dòng của danh sách (GCN khác mã — cấp đổi? quy đổi tờ sai? — hoặc thửa UBND đã rà) → nối ghi chú vào
    '_issues' (DoiChieu), da_lam_tt [(ID, V_W, mã Biểu 1, dòng)], vẫn xuất. Trả danh sách dòng giữ lại."""
    keep, g['da_lam'] = [], []
    for r in g['rows']:
        items = data.row_of_code(r.get('C')) or data.row_of_code(r['_ma_ho_so'])
        if items:
            done_set.setdefault(r['_ma_ho_so'], items)
            if 'Chưa kiểm' in str(r.get('_ly_do_chua_dat') or ''):
                g['unreviewed'] -= 1
            g['da_lam'].append({'ma_ho_so': r['_ma_ho_so'], 'ten_file': r.get('_file_gcn', ''), 'loai': 'GCN',
                                'ly_do': f'Đã có trong {data.name} (đã làm, {da_lam.sentence_row(items)}) — không xuất, không đánh dấu sổ '
                                         f'(ID {r.get("_id") or "thêm tay"}, {_fmt(r.get("H"))})'})
            continue
        d = next(iter(data.by_sheet_parcel(r.get('V'), r.get('W'))), None)
        if d is not None:
            r['_issues'] = list(r.get('_issues', [])) + [
                f'Thửa {d["to_thua"]} đã có trong {data.name} (đã làm) ' + (f'dưới mã {d["ma"]} (dòng {d["dong"]}) — kiểm lại: GCN cấp đổi hay '
                                                                         'quy đổi tờ sai' if d['ma'] else f'là thửa UBND đã rà (dòng {d["dong"]})')]
            done_status.append((r.get('_id'), d['to_thua'], d['ma'], d['dong']))
        keep.append(r)
    return keep


SCOPE = ('chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao')


def _filter_handover(g, number, first, scope, remove, edit):
    """Bước 5 với sổ bàn giao (ban_giao.py, 14/11/2026). so: {khoa mã: lần bàn giao mới nhất}; dau: {mã: dấu nội dung hiện tại}.
    Hồ sơ đã bàn giao mà dấu khác dấu trong sổ (dấu sổ không trống) → sua {mã: dòng sổ}. pham_vi:
      'chua-ban-giao'    bỏ hồ sơ đã bàn giao (vào g['ban_giao'] → DoiChieu "Bỏ qua / lỗi", bo {mã: dòng sổ}) — mặc định;
      'tat-ca'           giữ mọi dòng;
      'sua-sau-ban-giao' chỉ giữ hồ sơ trong sua (bản bổ sung); hồ sơ khác bỏ lặng (không liệt kê ở DoiChieu).
    Dòng bỏ mà "Chưa kiểm" thì trừ g['unreviewed'] (như _filter_done). Trả danh sách dòng giữ lại."""
    keep, g['ban_giao'] = [], []
    for r in g['rows']:
        code = r['_ma_ho_so']
        d = number.get(ban_giao.record_key(code))
        change = d is not None and bool(d.get('dau')) and first.get(code) != d['dau']
        if change:
            edit.setdefault(code, d)
        if scope == 'tat-ca' or (scope == 'chua-ban-giao' and d is None) or (scope == 'sua-sau-ban-giao' and change):
            keep.append(r)
            continue
        if 'Chưa kiểm' in str(r.get('_ly_do_chua_dat') or ''):
            g['unreviewed'] -= 1
        if scope == 'chua-ban-giao':
            remove.setdefault(code, d)
            g['ban_giao'].append({'ma_ho_so': code, 'ten_file': r.get('_file_gcn', ''), 'loai': 'GCN',
                                  'ly_do': f'Đã bàn giao ngày {_date_vn(d.get("ngay"))} (báo cáo {Path(d.get("bao_cao") or "").name})'
                                           + (' — bảng rà soát đã sửa sau đó' if change else '') + ' — không xuất lại '
                                           f'(ID {r.get("_id") or "thêm tay"}, {_fmt(r.get("H"))})'})
    return keep


def _date_vn(s):
    try:
        return date.fromisoformat(str(s)[:10]).strftime('%d/%m/%Y')
    except ValueError:
        return str(s or '?')


def split_set_standard(rows):
    """→ (dòng đạt chuẩn, dòng chưa đạt) theo '_ly_do_chua_dat' do merge_review ghi."""
    set = [r for r in rows if not r.get('_ly_do_chua_dat')]
    return set, [r for r in rows if r.get('_ly_do_chua_dat')]


def _missing_column(pending_set):
    return sum(1 for r in pending_set if not str(r.get('_phan_loai') or '').startswith('Đủ'))


def _split_mend_count(all_rows, n_json, n_rev, n_kind, unreviewed):
    """split_set_standard + dòng đếm của bước [2]."""
    rows, pending_set = split_set_standard(all_rows)
    print(f'   Máy đọc {n_json} dòng; bảng rà soát {n_rev} dòng → loại bỏ {n_kind}; '
          f'đạt chuẩn {len(rows)}; chưa đạt {len(pending_set)} (chưa kiểm {unreviewed}, thiếu C/D/I/J {_missing_column(pending_set)})')
    return rows, pending_set


def _report_status_invalid(invalid):
    if invalid:
        print(f'   ⚠ Trạng thái rà soát không hợp lệ: {invalid} — tính là chưa kiểm (chỉ nhận {" / ".join(review.STATUSES)})')


def _report_done(data, done_set, done_status):
    """In hồ sơ đã làm bị bỏ và dòng trùng tờ/thửa (_filter_done)."""
    if done_set:
        print(f'   ⚠ {len(done_set)} hồ sơ đã có trong {data.name} (đã làm) — không xuất, không đánh dấu sổ (liệt kê ở DoiChieu):')
        for m, items in sorted(done_set.items()):
            print(f'     ↳ {m} ({da_lam.sentence_row(items)})')
    if done_status:
        print(f'   ⚠ {len(done_status)} dòng có tờ/thửa V/W trùng {data.name} dưới mã khác hoặc thửa UBND đã rà — ghi ở DoiChieu, vẫn xuất:')
        for i, k, m, row in done_status:
            print(f'     ↳ {i}: thửa {k} — {m or "UBND xã"} (dòng {row})')


def tables_created_after(in_progress_use, items_name):
    """Bảng rà soát của phiên tạo SAU bảng đang dùng → tên, mới nhất trước. ra_soat.xlsx là bảng đầu; --phan-tich-lai /
    --chi-tao-ra-soat không ghi đè bảng cũ mà tạo ra_soat_moi_<giờ>. Rà soát T8-903 (29/10/2026): xuất trên bảng cũ sau
    --phan-tich-lai thì mọi ô máy đọc mới khác bảng bị ghi "Người kiểm sửa" — Bước 5 cảnh báo. Bảng tên khác (tự đặt) → [].
    ra_soat.xlsx tạo lại sau ra_soat_moi_* (đổi tên bảng hỏng rồi --chi-tao-ra-soat) thì không biết được: giờ sửa đổi mỗi lần Lưu — chữ
    cảnh báo dặn bỏ qua trường hợp đó."""
    def marker(name):
        name = Path(str(name)).name
        if name == 'ra_soat' or config.is_main_table(name):
            return ''
        m = re.fullmatch(r'ra_soat_moi_(\d{8}_\d{6})(?:\.xlsx)?', name)
        return m.group(1) if m else None
    m0 = marker(in_progress_use)
    if m0 is None:
        return []
    return sorted({Path(str(t)).name for t in items_name if (marker(t) or '') > m0}, reverse=True)


def _read_session(batch_id):
    """tong_ket.json + manifest.json của một phiên Bước 4 → (td, stats, manifest); thiếu / hỏng → SystemExit có cách xử lý."""
    td = config.batch_folder(batch_id)
    batch_dir = td['BATCH']
    if not (batch_dir / 'tong_ket.json').exists():
        raise SystemExit(f'✗ Chưa có kết quả Bước 4 cho batch {batch_id} ({batch_dir})')
    try:                                      # đọc ngay, trước cổng kiểm mẫu và ghép bảng: file cụt / bị dời → ✗ có cách xử lý
        with open(batch_dir / 'tong_ket.json', encoding='utf-8') as f:
            stats = json.load(f)
    except (OSError, ValueError) as e:
        raise SystemExit(f'✗ Không đọc được tong_ket.json của phiên {batch_id} ({type(e).__name__}: {e}) — file hỏng / ghi dở: đổi tên '
                         'file đó rồi chạy Bước 4 chế độ "Chỉ tạo lại bảng rà soát" (--chi-tao-ra-soat) để dựng lại tổng kết từ JSON hồ sơ') from None
    try:
        with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
            manifest = json.load(f)
    except (OSError, ValueError) as e:
        raise SystemExit(f'✗ Không đọc được manifest.json của phiên {batch_id} ({type(e).__name__}: {e}) — file bị xóa / dời / hỏng: '
                         'chép lại từ bản sao (thư mục _cu_… của phiên, máy khác) hoặc chạy lại Bước 4 "Ép chạy lại"') from None
    return td, stats, manifest


def session_case_commune(attached_dkdd=False):
    """--ca-xa: phiên ocr_<thôn> của mọi thôn trong thon.json → (mã phiên đã OCR xong (có tong_ket.json), [thôn chưa có phiên xong]).
    kem_ddk (--kem-ddk, 14/11/2026): thêm phiên đơn ĐKĐĐ ddk_<thôn> đã xong của mọi thôn (thôn không có không báo)."""
    done, pending = [], []
    for t in config.read_villages():
        code = config.ocr_session_of(t)
        if config.batch_folder(code)['SUMMARY'].exists():
            done.append(code)
        else:
            pending.append(t)
    if attached_dkdd:
        done += [config.dkdd_session_of(t) for t in config.read_villages() if config.batch_folder(config.dkdd_session_of(t))['SUMMARY'].exists()]
    return done, pending


def key_row(r):
    """Mã tờ-thửa của sổ cho một dòng báo cáo: V/W (tờ/thửa BĐĐC); dòng đơn ĐKĐĐ → T/U (tờ/thửa trên đơn đã là BĐĐC, V/W trống)."""
    return key_sheet_parcel(r.get('T'), r.get('U')) if don_dkdd.is_ddk_row(r) else key_sheet_parcel(r.get('V'), r.get('W'))


def update_number(rows, register_path, backup_dir, mark_fn=None):
    """Bước 5 → sổ theo dõi (người dùng chốt 02/11/2026; mã + phiên 06/11/2026): mỗi dòng đạt chuẩn có Số tờ / Số thửa BĐĐC (V/W)
    đánh dấu thửa make_key(V, W) của sổ là "Đã thu GCN", điền "Hồ sơ GCN/GT" (mã hồ sơ) + "Phiên GCN/GT" (phiên của dòng, '_phien')
    (2_gcn_tracker.mark_collected). Dòng đơn ĐKĐĐ (05/11/2026): khóa theo T/U, đánh dấu "Đã thu CCCD" (không có GCN), "Đơn ĐKĐĐ" = C
    (CHUACOGIAY_…) + "Phiên ĐKĐĐ". Tên file GCN / GT của hồ sơ ('_file_gcn' / '_file_gt' — dòng thêm tay trống, lấy từ dòng khác cùng
    hồ sơ) → "Tên file GCN" / "Tên file CCCD" + "Đã thu CCCD" (mark_collected tep=, 09/11/2026). danh_dau(cap_nhat, loai=, thua=, tep=)
    → kết quả: đánh dấu sổ không phải file (update_number_month); None = file so_path. → (kết quả, [mã hồ sơ của dòng thiếu tờ/thửa])."""
    if mark_fn is None:
        import importlib
        T = importlib.import_module('2_gcn_tracker')

        def mark_fn(update, **kw):
            return T.mark_collected(register_path, update, backup_dir, **kw)
    update, update_form, parcel, missing, file, file_form = {}, {}, {}, [], {}, {}

    def merge_file(d, k, r):
        t = d.setdefault(k, ['', ''])
        for i, c in enumerate(('_file_gcn', '_file_gt')):
            if not t[i] and r.get(c):
                t[i] = str(r[c])
    for r in rows:
        k = key_row(r)
        if not k:
            missing.append(str(r.get('_ma_ho_so') or ''))
            continue
        if don_dkdd.is_ddk_row(r):
            c_code = str(r.get('C') or r.get('_ma_ho_so') or '')
            update_form.setdefault(k, (c_code, str(r.get('_phien') or '')))
            if update_form[k][0] == c_code:
                merge_file(file_form, k, r)
            continue
        code = str(r.get('_ma_ho_so') or '')
        update.setdefault(k, (code, str(r.get('_phien') or '')))
        if update[k][0] != code:
            continue                          # thửa đã gắn hồ sơ trước: thông tin thửa / Ghi chú theo hồ sơ đó
        merge_file(file, k, r)
        t = parcel.setdefault(k, {'V': r.get('V'), 'W': r.get('W'), 'T': r.get('T'), 'U': r.get('U'), 'xa_cu': r.get('_xa_cu') or '',
                                'chu': [], 'dien_tich': r.get('AA'), 'ma_loai': r.get('Z'),
                                'dia_chi': r.get('_dia_chi_goc') or r.get('X')})
        name = ' '.join(str(r.get('H') or '').split())
        if name and config.unaccented(name) not in {config.unaccented(x) for x in t['chu']}:
            t['chu'].append(name)              # mọi người đứng tên GCN (mỗi người một dòng báo cáo)
    break_value = {'danh_dau': [], 'da_co': [], 'khong_co': [], 'xung_dot': [], 'khong_ap_dung': [], 'them': [], 'ghi_chu': []}
    result = mark_fn(update, parcel=parcel, file=file) if update else break_value
    if update_form:
        kq2 = mark_fn(update_form, kind='ddk', file=file_form)
        for k in result:
            result[k] = result[k] + kq2[k]
    return result, missing


def key_sheet_parcel(to, parcel):
    """Mã tờ-thửa của sổ từ V/W — cùng quy tắc 1_process_land_data.make_key ('047' → '47', '47.0' → '47'; thiếu một → ''); không nạp
    script Bước 1 vì nó đọc bảng mã loại đất ngay lúc nạp."""
    def number(v):
        s = unicodedata.normalize('NFC', '' if v is None else str(v)).strip()
        if s.endswith('.0') and s[:-2].lstrip('-').isdigit():
            s = s[:-2]
        return (s.lstrip('0') or '0') if s.isdigit() else s
    a, b = number(to), number(parcel)
    return f'{a}_{b}' if a and b else ''


def _update_number(rows, no_update):
    """Bước [5]: đánh dấu sổ theo dõi; lỗi chỉ cảnh báo — báo cáo đã ghi. → tóm tắt cho _kiem.json."""
    print('\n[5] Cập nhật sổ theo dõi (Đã thu GCN + Hồ sơ GCN/GT + phiên theo Mã tờ-thửa = Số tờ/Số thửa BĐĐC V/W; đơn ĐKĐĐ theo T/U)...')
    if no_update:
        print('   - bỏ qua cập nhật sổ (--khong-cap-nhat-so)')
        return {'bo_qua': '--khong-cap-nhat-so'}
    number = config.TRACKING_PATH
    if not number or not Path(number).exists():
        print('   - bỏ qua cập nhật sổ: chưa có sổ theo dõi (Bước 2 tạo sổ)')
        return {'bo_qua': 'chua_co_so'}
    import importlib
    T = importlib.import_module('2_gcn_tracker')
    try:
        result, missing = update_number(rows, number, config.TRACKING_BACKUP)
    except PermissionError:
        print(f'   ⚠ Không ghi được sổ {Path(number).name} (đang mở trong Excel?) — đóng Excel rồi chạy lại Bước 5; báo cáo vẫn đã ghi')
        return {'loi': 'PermissionError'}
    except T.RegisterChanged:
        print(f'   ⚠ Sổ {Path(number).name} liên tục bị ghi ở nơi khác — chạy lại Bước 5 sau; báo cáo vẫn đã ghi')
        return {'loi': 'RegisterChanged'}
    except T.OldRegisterStructure as e:
        print(f'   ⚠ {e}; báo cáo vẫn đã ghi')
        return {'loi': 'OldRegisterStructure'}
    except (OSError, KeyError, ValueError) as e:
        print(f'   ⚠ Không cập nhật được sổ ({type(e).__name__}: {e}); báo cáo vẫn đã ghi')
        return {'loi': f'{type(e).__name__}: {e}'}
    return _report_update_number(rows, result, missing)


def _report_update_number(rows, result, missing):
    """In kết quả update_number (số thửa, danh sách dưới từng dòng ⚠) → tóm tắt {việc: số thửa}."""
    import importlib
    T = importlib.import_module('2_gcn_tracker')
    dossier_of = {}                            # mã tờ-thửa → mọi hồ sơ có dòng ở thửa đó (update_number chỉ giữ hồ sơ đầu)
    for r in rows:
        if k := key_row(r):
            dossier_of.setdefault(k, [])
            if (code := str(r.get('_ma_ho_so') or '')) not in dossier_of[k]:
                dossier_of[k].append(code)

    def dossier(k):
        return ', '.join(dossier_of.get(k, []))
    print(f'   ✓ Đánh dấu {len(result["danh_dau"])} thửa "Đã thu GCN" (hồ sơ đơn ĐKĐĐ: "Đã thu CCCD"); {len(result["da_co"])} thửa đã đánh dấu từ trước'
          + (' (bản trước khi ghi ở theo_doi/sao_luu/)' if result['danh_dau'] or result['them'] or result['ghi_chu'] else ''))
    if result['them']:
        print(f'   ✓ Thêm {len(result["them"])} thửa có hồ sơ GCN/GT nhưng không có trong bảng phân loại Bước 1 vào sổ (Sheet nguồn '
              f'"{T.SHEET_OCR}", Ghi chú ghi khác biệt) (mã tờ-thửa — hồ sơ):')
        only_detail([f'{k} — {dossier(k)}' for k in sorted(result['them'], key=_order_sheet_parcel)])
    if result['ghi_chu']:
        print(f'   - {len(result["ghi_chu"])} thửa có chủ / diện tích trên GCN khác sổ — đã ghi vào cột Ghi chú (mã tờ-thửa — hồ sơ):')
        only_detail([f'{k} — {dossier(k)}' for k in sorted(result['ghi_chu'], key=_order_sheet_parcel)])
    if result['khong_co']:
        print(f'   ⚠ {len(result["khong_co"])} mã tờ-thửa (V/W) không có trong sổ — kiểm V/W trong bảng rà soát (mã tờ-thửa — hồ sơ):')
        only_detail([f'{k} — {dossier(k)}' for k in sorted(result['khong_co'], key=_order_sheet_parcel)])
    if missing:
        print(f'   ⚠ {len(missing)} dòng không có Số tờ / Số thửa BĐĐC (V/W), không đánh dấu được:')
        only_detail([f'{r.get("_ma_ho_so") or ""} ({r.get("_id") or "thêm tay"}) {_fmt(r.get("H"))} — tờ/thửa trên GCN (T/U): '
                  f'{_fmt(r.get("T"))} / {_fmt(r.get("U"))}' + (f' — {r["_ly_do_vw"]}' if r.get('_ly_do_vw') else '')
                  for r in rows if not key_row(r)])
    if result['khong_ap_dung']:
        print(f'   - {len(result["khong_ap_dung"])} thửa sổ ghi "Không áp dụng" — giữ nguyên (mã tờ-thửa — hồ sơ):')
        only_detail([f'{k} — {dossier(k)}' for k in sorted(result['khong_ap_dung'], key=_order_sheet_parcel)])
    if result['xung_dot']:
        print(f'   ⚠ {len(result["xung_dot"])} thửa sổ đã có mã hồ sơ khác (cột Hồ sơ GCN/GT / Đơn ĐKĐĐ) — giữ mã trong sổ:')
        only_detail([f'{k}: sổ {a} ≠ OCR {b}' for k, a, b in sorted(result['xung_dot'], key=lambda x: _order_sheet_parcel(x[0]))])
    return {**{k: len(v) for k, v in result.items()}, 'thieu_vw': len(missing)}

SUMMARY_NUMBER = 'cap_nhat_so.json'          # --chi-cap-nhat-so: tóm tắt lần ghi sổ ở dot/<mã phiên>/log/ (trang Rà soát đọc; ui/core/so_nen)


def dossier_pending_check_exhausted(all_rows):
    """Mã hồ sơ còn dòng chưa kiểm (Chưa kiểm hoặc trạng thái ngoài danh mục — hai lý do đứng đầu '_ly_do_chua_dat' của merge_review).
    --chi-cap-nhat-so chưa ghi sổ cho hồ sơ đó: một GCN nhiều người là nhiều dòng, ghi khi mới kiểm người đầu thì danh sách chủ ghi vào
    Ghi chú khác biệt của sổ thiếu người (mark_collected chỉ ghi một lần cho mỗi hồ sơ)."""
    return {r['_ma_ho_so'] for r in all_rows
            if any(p.startswith(('Chưa kiểm', 'Trạng thái "')) for p in str(r.get('_ly_do_chua_dat') or '').split('; '))}


def only_update_number(rows, all_rows, log_dir, receive_session):
    """--chi-cap-nhat-so (09/11/2026, người dùng chốt: sổ theo dõi cập nhật ngay trong lúc rà soát, không chờ Bước 5): đánh dấu sổ với
    dòng đạt chuẩn (rows) của hồ sơ đã rà soát hết dòng (dossier_pending_check_exhausted), cùng quy tắc bước [5]; không xuất báo cáo. Tóm tắt ghi
    log_dir/SUMMARY_NUMBER (ghi đè mỗi lần) để trang Rà soát hiện; lỗi sổ (đang mở trong Excel…) chỉ ghi vào đó, mã thoát vẫn 0 — lần lưu
    sau chạy lại. → dict tóm tắt."""
    result = _write_number_dossier_done(rows, all_rows, receive_session, lambda write: _update_number(write, False))
    # tên tạm theo pid (config.write_json): so_nen của giao diện chạy --chi-cap-nhat-so nền đúng lúc người dùng chạy tay cùng phiên không tráo
    # file tạm của nhau (11/11/2026)
    config.write_json(log_dir / SUMMARY_NUMBER, json.loads(json.dumps(result, default=str)))
    print(f'\n✓ Tóm tắt: {log_dir / SUMMARY_NUMBER}')
    return result


def _write_number_dossier_done(rows, all_rows, receive_session, write_number):
    """Phần chung của only_update_number và update_number_month: chọn dòng của hồ sơ đã rà soát hết dòng, ghi_so(dòng) → tóm tắt sổ. → dict
    tóm tắt."""
    for_value = dossier_pending_check_exhausted(all_rows)
    write = [r for r in rows if r['_ma_ho_so'] not in for_value]
    print(f'   Ghi sổ cho {len(write)} dòng đạt chuẩn của {len({r["_ma_ho_so"] for r in write})} hồ sơ đã rà soát hết dòng'
          + (f'; {len(for_value)} hồ sơ còn dòng chưa kiểm — chờ lần sau: {", ".join(sorted(for_value)[:5])}{" …" if len(for_value) > 5 else ""}'
             if for_value else ''))
    if write:
        number = write_number(write)
    else:
        print('\n[5] Không có dòng để ghi sổ')
        number = {'bo_qua': 'khong_co_dong'}
    return {'batch_id': receive_session, 'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'dong': len(write),
            'ho_so': sorted({r['_ma_ho_so'] for r in write}), 'ho_so_cho': sorted(for_value), 'cap_nhat_so': number}


def update_number_month(session_code, manifest, items_dossier, review, reviewed, data, mark_fn):
    """--chi-cap-nhat-so của MỘT phiên trên dữ liệu đã có trong bộ nhớ, không đọc / ghi file nào của phiên hay của sổ (máy chủ trung tâm,
    trung_tam/so_nen.py, 22/11/2026) — cùng các bước, cùng hàm với main(): ghép bảng rà soát, quy đổi tờ theo thôn của phiên, bỏ hồ sơ
    trong danh sách đã làm, chỉ hồ sơ rà soát hết dòng. config đang ở địa bàn của phiên (bảng quy đổi tờ, mã xã).
    cac_hs: JSON hồ sơ (dict như ho_so/<Mã>/<Mã>.json); ra_soat: Path tên bảng rà soát (chỉ để in); reviewed: dòng của bảng như
    review.read_review; dl: da_lam.DaLam | None; danh_dau: hàm đánh dấu sổ (update_number). Lỗi ném ra người gọi. → dict tóm tắt."""
    g = _join_unit(session_code, manifest, lambda: join_table(items_dossier, review, reviewed))
    done_set, done_status = {}, []
    if data is not None:
        g['rows'] = _filter_done(g, data, done_set, done_status)
    _report_done(data, done_set, done_status)
    rows, _ = _split_mend_count(g['rows'], len(g['json_rows']), len(reviewed), len(g['removed']), g['unreviewed'])
    _report_status_invalid(g['la'])

    def write_number(write):
        print('\n[5] Cập nhật sổ theo dõi…')
        return _report_update_number(write, *update_number(write, None, None, mark_fn))
    return _write_number_dossier_done(rows, g['rows'], session_code, write_number)


def only_detail(row):
    """Danh sách đủ dưới một dòng ⚠: mỗi mục một dòng mở đầu '↳' — khung log của giao diện (core/logview) gom các dòng này thành khối
    thu gọn dưới dòng ⚠ ngay trên (người dùng yêu cầu 02/11/2026: liệt kê đủ, không cắt '…')."""
    for d in row:
        print(f'      ↳ {d}')

def _order_sheet_parcel(k):
    """Sắp mã tờ-thửa theo số tờ rồi số thửa ('246_53' trước '246_152'); phần không phải số so như chữ."""
    return [(0, int(x), '') if x.isdigit() else (1, 0, x) for x in str(k).split('_')]


EXPORT_DOSSIER = ('theo-ho-so', 'chung')         # --xuat-ho-so: mỗi hồ sơ một thư mục con / mọi file chung một thư mục
_CHARACTER_CAMERA = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _name_safety_safety(s):
    """Tên thư mục / file dùng được trên Windows: ký tự cấm → '_', bỏ dấu chấm / khoảng trắng cuối."""
    return _CHARACTER_CAMERA.sub('_', unicodedata.normalize('NFC', str(s))).strip().rstrip('. ') or '_'


def file_dossier(manifest, dossier_dir, items_code, out=None):
    """File GCN/GT của các hồ sơ cac_ma theo manifest Bước 4 (mục trang_thai 'ok', loai GCN/GT; paths tính từ ho_so_dir) →
    {mã: [Path]} (cộng dồn vào out khi gom nhiều phiên). Mã so sau NFC (dòng thêm tay gõ mã bằng dấu tổ hợp)."""
    out = {} if out is None else out
    need = {unicodedata.normalize('NFC', str(m)): m for m in items_code if m}
    for e in manifest.get('files') or []:
        code = need.get(unicodedata.normalize('NFC', str(e.get('ma_ho_so') or '')))
        if code and e.get('trang_thai') == 'ok' and e.get('loai') in ('GCN', 'GT') and e.get('duong_dan'):
            p = Path(dossier_dir).joinpath(*PureWindowsPath(e['duong_dan']).parts)      # manifest ghi dấu '\' trên Windows
            if p not in out.setdefault(code, []):
                out[code].append(p)
    return out


def export_folder_dossier(file, target, way):
    """Chép (không dời, không sửa file gốc) file GCN/GT vào thư mục dich. cach 'theo-ho-so' → dich/<Mã>/<tên file gốc>; 'chung' →
    dich/<tên file>, tên chưa mở đầu bằng mã hồ sơ thì thêm '<Mã> - '. Trùng tên (không phân biệt hoa thường, như Windows) → thêm
    ' (2)', ' (3)'… không đè. tep: {mã: [Path]}. → {'ho_so': số hồ sơ đã chép được file, 'file': số file đã chép, 'thieu': [Path không
    còn trên đĩa]}."""
    import shutil
    target = Path(target)
    done_use, missing, n_file, n_dossier = set(), [], 0, 0
    for code in sorted(file, key=lambda m: unicodedata.normalize('NFC', str(m))):
        name_code, has = _name_safety_safety(code), False
        for p in file[code]:
            if not p.is_file():
                missing.append(p)
                continue
            name = _name_safety_safety(p.name)
            if way == 'chung' and not name.casefold().startswith(name_code.casefold()):
                name = f'{name_code} - {name}'
            folder = target / name_code if way == 'theo-ho-so' else target
            root, below, n = Path(name).stem, Path(name).suffix, 1
            while (folder / name).as_posix().casefold() in done_use or (folder / name).exists():
                n += 1
                name = f'{root} ({n}){below}'
            done_use.add((folder / name).as_posix().casefold())
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, folder / name)
            n_file, has = n_file + 1, True
        n_dossier += has
    return {'ho_so': n_dossier, 'file': n_file, 'thieu': missing}


def file_by_c(file, c_form):
    """Hồ sơ đơn ĐKĐĐ (c_don {mã: [C từng dòng]}): tách khỏi tep → {C: {'GCN': Path đơn, 'GT': Path CCCD}} — mỗi dòng một bộ file mang
    tên C (đơn nhiều thửa: nhiều bản của cùng file); dòng C trống (chưa rõ tờ/thửa) không xuất → danh sách mã. → (tep_c, [mã không C])."""
    file_c, no_c = {}, []
    for code, base in c_form.items():
        paths = file.pop(code, [])
        by_kind = {}
        for p in paths:
            kind = 'GT' if re.search(r'[-_ ]\s*GT\b', p.stem, re.IGNORECASE) else 'GCN'
            by_kind.setdefault(kind, p)
        for c in dict.fromkeys(base):
            if not c:
                no_c.append(code)
            elif by_kind:
                file_c.setdefault(c, by_kind)
    return file_c, sorted(set(no_c))


def export_dossier_by_c(file_c, target, way):
    """Chép file của hồ sơ đơn ĐKĐĐ theo cột C (công thức AX của mẫu: <C>-GCN.pdf, <C>-GT.pdf): 'theo-ho-so' → dich/<C>/<C>-GCN.pdf;
    'chung' → dich/<C>-GCN.pdf. Trùng tên → thêm ' (2)'… → {'ho_so', 'file', 'thieu'} như export_folder_dossier."""
    import shutil
    target = Path(target)
    missing, n_file, n_dossier = [], 0, 0
    for c in sorted(file_c):
        name_c, has = _name_safety_safety(c), False
        for kind, p in sorted(file_c[c].items()):
            if not p.is_file():
                missing.append(p)
                continue
            folder = target / name_c if way == 'theo-ho-so' else target
            name, n = f'{name_c}-{kind}.pdf', 1
            while (folder / name).exists():
                n += 1
                name = f'{name_c}-{kind} ({n}).pdf'
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, folder / name)
            n_file, has = n_file + 1, True
        n_dossier += has
    return {'ho_so': n_dossier, 'file': n_file, 'thieu': missing}


def _export_dossier(way, source, out_path):
    """Bước [6]: chép file GCN/GT của hồ sơ trong BIEU 01 vào <tên báo cáo>_ho_so/ cạnh báo cáo. nguon: [(ho_so_dir, manifest,
    [mã hồ sơ], {mã đơn ĐKĐĐ: [C từng dòng]})] theo phiên; hồ sơ đơn ĐKĐĐ chép theo C (export_dossier_by_c), hồ sơ GCN theo mã
    (export_folder_dossier). Lỗi chỉ cảnh báo — báo cáo đã ghi. → (thư mục | None, tóm tắt cho _kiem.json)."""
    print('\n[6] Xuất kèm thư mục hồ sơ (chép file GCN/GT, không đổi file gốc)...')
    file, items_code, c_form = {}, [], {}
    for dossier_dir, manifest, code, *remaining in source:
        file_dossier(manifest, dossier_dir, code, file)
        items_code += code
        c_form.update(remaining[0] if remaining else {})
    no_file = sorted({m for m in items_code if m and not file.get(m)})
    file_c, no_c = file_by_c(file, c_form)
    target = out_path.parent / f'{out_path.stem}_ho_so'
    try:
        result = export_folder_dossier(file, target, way)
        if file_c:
            result_c = export_dossier_by_c(file_c, target, way)
            result = {'ho_so': result['ho_so'] + result_c['ho_so'], 'file': result['file'] + result_c['file'], 'thieu': result['thieu'] + result_c['thieu']}
    except OSError as e:
        print(f'   ⚠ Không chép được hồ sơ vào {target} ({type(e).__name__}: {e}) — ổ đĩa đầy / thư mục bị khóa? Báo cáo vẫn đã ghi')
        return None, {'cach': way, 'loi': f'{type(e).__name__}: {e}'}
    kind = 'mỗi hồ sơ một thư mục' if way == 'theo-ho-so' else 'chung một thư mục'
    print(f'   ✓ Chép {result["file"]} file GCN/GT của {result["ho_so"]} hồ sơ ({kind}) → {target}'
          + (f'; {len(file_c)} bộ đơn ĐKĐĐ + CCCD đặt tên theo cột C (<C>-GCN.pdf, <C>-GT.pdf)' if file_c else ''))
    if no_c:
        print(f'   ⚠ {len(no_c)} hồ sơ đơn ĐKĐĐ có dòng chưa có C (chưa rõ tờ/thửa) — không chép file cho dòng đó:')
        only_detail(no_c)
    if result['thieu']:
        print(f'   ⚠ {len(result["thieu"])} file trong manifest không còn trên đĩa (ho_so/ bị xóa / dời?) — không chép:')
        only_detail([str(p) for p in result['thieu']])
    if no_file:
        print(f'   ⚠ {len(no_file)} hồ sơ trong báo cáo không có file GCN/GT trong manifest của phiên (dòng thêm tay gõ mã khác?):')
        only_detail(no_file)
    return (target if result['file'] else None), {'cach': way, 'thu_muc': str(target), 'ho_so': result['ho_so'], 'file': result['file'],
                                            'thieu': len(result['thieu']), 'ho_so_khong_file': len(no_file), 'theo_c': len(file_c),
                                            'khong_c': len(no_c)}


def _gate_stats(items):
    """Cộng tong_ket.json của nhiều phiên: khóa số cộng dồn, khóa khác lấy của phiên đầu."""
    out = {}
    for s in items:
        for k, v in s.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = out.get(k, 0) + v
            else:
                out.setdefault(k, v)
    return out


def main():
    parser = argparse.ArgumentParser(description='Bước 5: xuất báo cáo Excel theo mẫu và kiểm công thức; đánh dấu sổ theo dõi')
    parser.add_argument('--dot', '--phien', '--batch-id', dest='cac_dot', action='extend', nargs='+', default=None,
                        help='Mã phiên Bước 4; nhiều phiên (--dot ocr_an_duc ocr_cho_sa) → một báo cáo gom ở bao_cao_ocr/<yyyy-mm-dd>/')
    parser.add_argument('--ca-xa', action='store_true',
                        help='Gom mọi phiên ocr_<thôn> của thon.json đã OCR xong (thôn chưa xong chỉ được liệt kê)')
    parser.add_argument('--kem-ddk', action='store_true',
                        help='Với --ca-xa: gom kèm phiên đơn ĐKĐĐ ddk_<thôn> đã xong của các thôn (dòng đơn: C CHUACOGIAY_…, AY Loại 5)')
    config.add_locality_argument(parser)
    parser.add_argument('--template', default=str(config.EXCEL_OCR_TEMPLATE))
    parser.add_argument('--out-dir', default=None)
    parser.add_argument('--ra-soat', default=None, help='Bảng rà soát (mặc định bảng chính của phiên: "Rà soát <thôn>.xlsx" / "Đơn ĐKĐĐ <thôn>.xlsx" hoặc ra_soat.xlsx) — '
                                                        'chỉ với một phiên; báo cáo gom dùng bảng chính của từng phiên')
    parser.add_argument('--tach-chua-dat', action='store_true',
                        help='Xuất dòng đạt chuẩn (Đã kiểm, đủ C/D/I/J) vào BIEU 01; dòng chưa đạt sang sheet "Chưa đạt chuẩn". '
                             'Không có cờ này: còn dòng chưa đạt thì dừng, không tạo báo cáo')
    parser.add_argument('--khong-cap-nhat-so', action='store_true',
                        help='Không đánh dấu "Đã thu GCN" / mã hồ sơ + phiên vào sổ theo dõi sau khi xuất')
    parser.add_argument('--chi-cap-nhat-so', action='store_true',
                        help='Chỉ đánh dấu sổ theo dõi từ bảng rà soát, không xuất báo cáo: dòng đạt chuẩn của hồ sơ đã rà soát hết dòng '
                             '(không còn dòng Chưa kiểm); tóm tắt ghi dot/<mã phiên>/log/cap_nhat_so.json. Trang Rà soát OCR tự chạy '
                             'ở nền sau mỗi lần lưu Đã kiểm / Loại bỏ (ui/core/so_nen)')
    parser.add_argument('--xuat-ho-so', choices=EXPORT_DOSSIER, default=None,
                        help='Chép kèm file GCN/GT của hồ sơ có dòng trong BIEU 01 vào thư mục <tên báo cáo>_ho_so/ cạnh báo cáo: '
                             'theo-ho-so = mỗi hồ sơ một thư mục con <Mã hồ sơ>/; chung = mọi file chung một thư mục, tên file mở '
                             'đầu bằng mã hồ sơ. Chỉ chép, không đổi file gốc')
    parser.add_argument('--thong-bao', action='store_true',
                        help='Kèm Thông báo kết quả đăng ký đất đai cho mọi hồ sơ đơn ĐKĐĐ (chưa có GCN) trong BIEU 01: một file Word '
                             'ThongBao_KetQua_<…>.docx cạnh báo cáo, mỗi thông báo vừa một trang và bắt đầu ở trang lẻ (in hai mặt); số tự đánh, '
                             'ghi sổ thong_bao/so_thong_bao.json')
    parser.add_argument('--tb-so-dau', type=int, default=None,
                        help='Với --thong-bao: số thông báo bắt đầu (mặc định: tiếp sau số lớn nhất đã cấp trong năm); số đã cấp thì bỏ qua')
    parser.add_argument('--tb-ngay', default=None,
                        help='Với --thong-bao: ngày ký thông báo dd/mm/yyyy hoặc yyyy-mm-dd (mặc định hôm nay)')
    bg = parser.add_mutually_exclusive_group()
    bg.add_argument('--ke-ca-da-ban-giao', action='store_true',
                    help='Xuất cả hồ sơ đã có trong sổ bàn giao (ban_giao/so_ban_giao.xlsx). Mặc định hồ sơ đã bàn giao không xuất lại')
    bg.add_argument('--chi-sua-sau-ban-giao', action='store_true',
                    help='Bản bổ sung: chỉ xuất hồ sơ đã bàn giao mà bảng rà soát đổi sau lần bàn giao đó')
    parser.add_argument('--excel-dia-chinh', default=None,
                        help='Excel địa chính đối chiếu theo mã GCN (dò cột mã phát hành; điền V/W 2 cấp, '
                             'báo CHENH_SO_THUA/CHENH_DIEN_TICH/MA_KHONG_KHOP)')
    parser.add_argument('--ban-giao-hai-bo', action='store_true',
                        help='Đóng gói thêm hai bộ ĐẠT/CHƯA CHUẨN cạnh báo cáo: Excel chỉ BIEU 01 + ZIP PDF khớp mã + lỗi .txt')
    args = parser.parse_args()
    if not args.cac_dot and not args.ca_xa:
        parser.error('cần --dot <mã phiên> hoặc --ca-xa')
    if args.kem_ddk and not args.ca_xa:
        parser.error('--kem-ddk chỉ đi với --ca-xa (gom nhiều phiên thì liệt kê thẳng các phiên ddk_<thôn> ở --dot)')
    if (args.tb_so_dau is not None or args.tb_ngay) and not args.thong_bao:
        parser.error('--tb-so-dau / --tb-ngay chỉ đi với --thong-bao')
    if args.tb_so_dau is not None and args.tb_so_dau < 1:
        parser.error('--tb-so-dau: số thông báo bắt đầu phải từ 1')
    date_notice = None
    if args.tb_ngay:
        try:
            date_notice = (date.fromisoformat(args.tb_ngay) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', args.tb_ngay)
                       else datetime.strptime(args.tb_ngay, '%d/%m/%Y').date())
        except ValueError:
            parser.error(f'--tb-ngay: ngày "{args.tb_ngay}" không hợp lệ (dd/mm/yyyy)')

    print('=' * 80)
    print('BƯỚC 5: XUẤT BÁO CÁO THU THẬP OCR THEO MẪU')
    print('=' * 80)
    for code in args.cac_dot or []:
        if config.session_code_error(code):
            raise SystemExit(f'✗ --dot: {config.session_code_error(code)}')
    config.apply_locality(args)
    sessions, village_pending = list(dict.fromkeys(args.cac_dot or [])), []
    if args.ca_xa:
        if not config.read_villages():
            raise SystemExit(f'✗ --ca-xa: địa bàn chưa có danh sách thôn (thon.json) — {config.declared_locality_sentence("thon")}')
        done, village_pending = session_case_commune(args.kem_ddk)
        sessions = list(dict.fromkeys(sessions + done))
        if village_pending:
            print(f'   ⚠ Thôn chưa có phiên OCR xong, không có trong báo cáo: {", ".join(village_pending)}')
        if not sessions:
            raise SystemExit('✗ --ca-xa: chưa thôn nào OCR xong — chọn một thôn ở ô Địa bàn làm việc đầu trang và chạy Bước 4 trước')
    gather = len(sessions) > 1 or args.ca_xa
    if gather and args.ra_soat:
        raise SystemExit('✗ --ra-soat chỉ dùng với một phiên; báo cáo gom lấy bảng chính của từng phiên')
    read = [(code, *_read_session(code)) for code in sessions]
    template = Path(args.template)
    if args.chi_cap_nhat_so:
        print('\n[1] Chỉ cập nhật sổ theo dõi (--chi-cap-nhat-so): không kiểm mẫu, không xuất báo cáo')
    else:
        if not template.exists():
            raise SystemExit(f'✗ Không thấy mẫu {template}')
        print(f'\n[1] Cổng kiểm mẫu: {template.name}')
        info, problems = excel_report.check_template(template)
        if problems:
            raise SystemExit('✗ Mẫu không đạt:\n  - ' + '\n  - '.join(problems))
        print(f'   ✓ Sheet {excel_report.SHEET_DATA}, tiêu đề cột đúng vị trí; công thức mẫu ở {len(info["formulas"])} cột '
              f'({", ".join(info["formulas"])}); dòng dữ liệu cũ trong mẫu sẽ bị bỏ: {info["old_rows"]}')

    print('\n[2] Gom dòng người–thửa (máy đọc) và ghép bảng rà soát...')
    data, side_data = da_lam.hay_none()           # danh sách đã làm (Biểu 1, 07/11/2026): hồ sơ trong đó không xuất, không đánh dấu sổ
    if side_data:
        print(f'   ⚠ {side_data}')
    done_set, done_status = {}, []             # {mã hồ sơ: [dòng Biểu 1]} không xuất; [(ID, V_W, mã Biểu 1, dòng)] tờ/thửa trùng dưới mã khác
    scope = 'tat-ca' if args.ke_ca_da_ban_giao else 'sua-sau-ban-giao' if args.chi_sua_sau_ban_giao else 'chua-ban-giao'
    # sổ bàn giao (14/11/2026); --chi-cap-nhat-so không lọc
    number_bg, number_bg_row = {}, []
    if not args.chi_cap_nhat_so:
        try:
            number_bg_row = ban_giao.read_entries(ban_giao.ledger_path())
            number_bg = ban_giao.latest_by_record(number_bg_row)
        except ValueError as e:
            if scope != 'tat-ca':
                raise SystemExit(f'✗ {e} — hoặc chạy với --ke-ca-da-ban-giao (xuất cả hồ sơ đã bàn giao)') from None
            print(f'   ⚠ {e} — xuất cả hồ sơ đã bàn giao (--ke-ca-da-ban-giao), không xét hồ sơ sửa sau bàn giao')
    bg_set, bg_edit, first_dossier = {}, {}, {}        # {mã: dòng sổ} không xuất lại / sửa sau bàn giao; {mã: dấu nội dung hiện tại}
    all_rows, removed, set_result, unreviewed, invalid, review_list, n_json, n_rev, items_stats = [], [], [], 0, [], [], 0, 0, []
    source_dossier = []                          # --xuat-ho-so: (ho_so/ của phiên, manifest, [mã hồ sơ có dòng đạt chuẩn])
    for code, td, stats, manifest in read:
        village = manifest.get('don_vi') or code
        g = _join_unit(code, manifest, lambda: _join_session(code, td['BATCH'], args.ra_soat, f'[{village}] ' if gather else ''))
        if data is not None:
            g['rows'] = _filter_done(g, data, done_set, done_status)
        first = ban_giao.content_fingerprints(g['reviewed'])
        first_dossier.update(first)
        if number_bg or scope == 'sua-sau-ban-giao':
            g['rows'] = _filter_handover(g, number_bg, first, scope, bg_set, bg_edit)
        if gather:
            print(f'   {village} ({code}): máy đọc {len(g["json_rows"])} dòng; bảng rà soát {len(g["reviewed"])} dòng → loại bỏ {len(g["removed"])}')
            for r in g['rows']:
                r['_thon'] = village
        all_rows += g['rows']
        removed += g['removed']
        set_result += ([e for e in manifest['files'] if e['trang_thai'] != 'ok'] + g['removed'] + g.get('da_lam', [])
                   + g.get('ban_giao', []))   # DoiChieu "Bỏ qua / lỗi"
        unreviewed += g['unreviewed']
        if g['la']:
            invalid.append((f'[{village}] ' if gather else '') + g['la'])
        review_list.append(g['ra_soat'])
        n_json += len(g['json_rows'])
        n_rev += len(g['reviewed'])
        items_stats.append(stats)
        set = [r for r in g['rows'] if not r.get('_ly_do_chua_dat')]
        c_form = {}                            # hồ sơ đơn ĐKĐĐ: file xuất đặt tên theo C của TỪNG dòng (<C>-GCN.pdf / -GT.pdf, 05/11/2026)
        for r in set:
            if don_dkdd.is_ddk_row(r):
                if r.get('_ma_ho_so'):
                    c_form.setdefault(r['_ma_ho_so'], []).append(str(r.get('C') or ''))
        # dòng rà soát không JSON hồ sơ không có _ma_ho_so: bỏ qua khi gom nguồn hồ sơ
        source_dossier.append((td['DOSSIER'], manifest, list(dict.fromkeys([r['_ma_ho_so'] for r in set if r.get('_ma_ho_so')])), c_form))
    _report_done(data, done_set, done_status)
    if bg_set:
        by_report = {}
        for d in bg_set.values():
            k = (d.get('ngay') or '', Path(d.get('bao_cao') or '').name)
            by_report[k] = by_report.get(k, 0) + 1
        print(f'   • {len(bg_set)} hồ sơ đã bàn giao — không xuất lại (liệt kê ở DoiChieu; xuất cả: --ke-ca-da-ban-giao):')
        only_detail([f'{n} hồ sơ bàn giao ngày {_date_vn(date)} — {report}' for (date, report), n in sorted(by_report.items())])
    if bg_edit:
        print(f'   ⚠ {len(bg_edit)} hồ sơ đã bàn giao bị sửa sau đó trong bảng rà soát'
              + (' — xuất bản bổ sung: --chi-sua-sau-ban-giao (giao diện: Phạm vi "Chỉ hồ sơ sửa sau bàn giao")' if scope != 'sua-sau-ban-giao'
                 else '') + ':')
        only_detail([f'{m} (bàn giao {_date_vn(d.get("ngay"))})' for m, d in sorted(bg_edit.items())])
    if not all_rows and not args.chi_cap_nhat_so:
        if scope == 'sua-sau-ban-giao':
            raise SystemExit('✗ Không có hồ sơ đã bàn giao nào bị sửa sau lần bàn giao — không có gì cho bản bổ sung')
        if bg_set:
            raise SystemExit(f'✗ Không còn hồ sơ nào chưa bàn giao để xuất ({len(bg_set)} hồ sơ đã bàn giao). Rà soát / OCR thêm rồi xuất lại; '
                             'xuất lại cả hồ sơ đã bàn giao: --ke-ca-da-ban-giao (giao diện: Phạm vi "Tất cả")')
    rows, pending_set = _split_mend_count(all_rows, n_json, n_rev, len(removed), unreviewed)
    missing = _missing_column(pending_set)
    invalid = ' · '.join(invalid)
    if args.chi_cap_nhat_so:
        _report_status_invalid(invalid)
        only_update_number(rows, all_rows, config.OCR_REPORT_DIR / 'log' if gather else read[0][1]['LOG'], ', '.join(sessions))
        return
    if pending_set and not args.tach_chua_dat:
        content = review_list[0].name if not gather else 'bảng rà soát của ' + ', '.join(dict.fromkeys([r['_thon'] for r in pending_set]))
        raise SystemExit(f'✗ Còn {len(pending_set)} dòng chưa đạt chuẩn trong {content} (chưa kiểm {unreviewed}, thiếu C/D/I/J {missing}). '
                         + (f'Trạng thái rà soát không hợp lệ: {invalid} — chỉ nhận {" / ".join(review.STATUSES)}, chọn lại trong ô. '
                            if invalid else '')
                         + 'Đối chiếu ảnh, điền đủ C/D/I/J và đặt Đã kiểm / Loại bỏ; hoặc chạy với --tach-chua-dat để xuất dòng đạt chuẩn, '
                         'dòng chưa đạt sang sheet "Chưa đạt chuẩn".')
    _report_status_invalid(invalid)
    stats = _gate_stats(items_stats) if gather else items_stats[0]
    stats['bo_qua'] = set_result
    if gather:                                   # báo cáo gom: thôn của từng dòng đứng đầu cột ghi chú DoiChieu / lý do Chưa đạt chuẩn
        for r in all_rows:
            r['_issues'] = [f'Thôn: {r["_thon"]}'] + list(r.get('_issues', []))
    stats['dong_co_van_de'] = sum(1 for r in rows if r.get('_issues'))

    if gather:
        receive_session = ', '.join(sessions)
        out_dir = Path(args.out_dir) if args.out_dir else config.date_folder(config.OCR_REPORT_DIR)   # mỗi ngày một thư mục
        log_dir = config.OCR_REPORT_DIR / 'log'
        name = config.normalize_name(config.LOCALITY.split('/')[-1])         # tên thư mục xã
    else:
        receive_session, (_, td, _, manifest) = sessions[0], read[0]
        out_dir = Path(args.out_dir) if args.out_dir else td['REPORT']
        log_dir = td['LOG']
        name = config.normalize_name(manifest.get('don_vi') or '')          # phiên OCR theo đơn vị: tên đơn vị trong tên báo cáo
    if all(str(m.get('loai') or '').upper() == don_dkdd.DOSSIER_TYPE for *_, m in read):   # phiên đơn ĐKĐĐ: thêm "ddk" (05/11/2026)
        name = f'{name}_ddk' if name else 'ddk'
    # đợt bàn giao (14/11/2026): đã có N báo cáo bàn giao của các phiên này → báo cáo mới là đợt N + 1 (_dot2…); bản bổ sung → _bo_sung
    if scope == 'sua-sau-ban-giao':
        name = f'{name}_bo_sung' if name else 'bo_sung'
    elif scope == 'chua-ban-giao' and (n_batch := len({d['bao_cao'] for d in number_bg_row if d.get('phien') in sessions})):
        name = f'{name}_dot{n_batch + 1}' if name else f'dot{n_batch + 1}'
    reconcile_dc = None
    if args.excel_dia_chinh:
        reconcile_dc = ban_giao_hai_bo.compare_cadastral_excel(rows + pending_set, args.excel_dia_chinh)
        print(f'   Đối chiếu Excel địa chính: {reconcile_dc}')
    out_path = out_dir / f'BaoCao_ThuThap_OCR_{name + "_" if name else ""}{datetime.now().strftime("%Y-%m-%d_%H%M")}.xlsx'
    print(f'\n[3] Ghi báo cáo: {out_path}')
    out_path, extra = excel_report.write_report(template, rows, out_path, receive_session, stats, pending_set)
    print(f'   ✓ {excel_report.SHEET_DATA} {extra["dong"]} dòng ({extra["du_CDIJ"]} hoàn chỉnh; {extra["can_bo_sung"]} cần bổ sung, tô vàng)'
          + (f'; Chưa đạt chuẩn {extra["chua_dat"]} (sheet riêng)' if pending_set else ''))

    print('\n[4] Tính lại công thức trên bản sao (LibreOffice) và kiểm...')
    check = excel_report.recalc_check(out_path, len(rows), log_dir)
    for k in check['kiem']:
        print(f'   - {k}')
    for e in check['loi']:
        print(f'   ✗ {e}')

    two_set = None
    if args.ban_giao_hai_bo:
        file_dossier_all = {}
        for dossier_dir, manifest, code, *remaining in source_dossier:
            file_dossier(manifest, dossier_dir, list(dict.fromkeys(
                [r['_ma_ho_so'] for r in rows + pending_set])), file_dossier_all)
        two_set = ban_giao_hai_bo.pack_two_sets(template, rows, pending_set, file_dossier_all,
                                                 out_path.parent / f'{out_path.stem}_ban_giao', out_path.stem)
        print(f'   Đóng gói hai bộ ĐẠT/CHƯA CHUẨN: {two_set}')
    number = _update_number(rows, args.khong_cap_nhat_so)
    folder_dossier, export_dossier = _export_dossier(args.xuat_ho_so, source_dossier, out_path) if args.xuat_ho_so else (None, None)
    file_notice, notice = thong_bao_kq.export(rows, out_path, date_notice, args.tb_so_dau) if args.thong_bao else (None, None)

    result = {'batch_id': receive_session, 'bao_cao': str(out_path), 'mau': str(template),
              'ra_soat': [str(x) for x in review_list] if gather else str(review_list[0]),
              'thoi_gian': datetime.now().isoformat(timespec='seconds'),
              'thong_ke': {k: v for k, v in stats.items() if k != 'bo_qua'}, 'dong': extra['dong'], 'du_CDIJ': extra['du_CDIJ'],
              'can_bo_sung': extra['can_bo_sung'], 'loai_bo_khi_ra_soat': len(removed), 'chua_kiem': unreviewed,
              'chua_dat_chuan': len(pending_set), 'kiem_cong_thuc': check, 'cap_nhat_so': number}
    if reconcile_dc:
        result['doi_chieu_excel_dia_chinh'] = reconcile_dc
    if two_set:
        result['ban_giao_hai_bo'] = two_set
    if export_dossier:
        result['xuat_ho_so'] = export_dossier
    if notice:
        result['thong_bao'] = notice
    # hồ sơ có dòng trong BIEU 01 + dấu nội dung lúc xuất (14/11/2026): "Đánh dấu đã bàn giao" chép vào sổ bàn giao (ban_giao.py)
    village_of = {code: m.get('don_vi') or '' for code, _, _, m in read}
    dossier_report = {}
    for r in rows:
        if not r.get('_ma_ho_so'):       # dòng rà soát không JSON hồ sơ: không thuộc hồ sơ nào trong báo cáo
            continue
        h = dossier_report.setdefault(r['_ma_ho_so'], {'phien': r.get('_phien', ''), 'thon': r.get('_thon') or village_of.get(r.get('_phien'), ''),
                                                 'dong': 0, 'dau': first_dossier.get(r['_ma_ho_so'], '')})
        h['dong'] += 1
    result.update({'ho_so': dossier_report, 'pham_vi': scope, 'da_ban_giao_bo': len(bg_set), 'sua_sau_ban_giao': sorted(bg_edit)})
    if data is not None:
        result['da_lam'] = {'file': data.name, 'khong_xuat': {m: [d['dong'] for d in items] for m, items in done_set.items()},
                            'to_thua_trung': [{'id': i, 'to_thua': k, 'ma': m, 'dong': row} for i, k, m, row in done_status]}
    if gather:
        result.update({'phien': sessions, 'thon_chua_xong': village_pending})
    log_dir.mkdir(parents=True, exist_ok=True)
    check_path = log_dir / f'{out_path.stem}_kiem.json'          # mỗi báo cáo một file kiểm (cạnh <tên>_recalc_check.xlsx)
    with open(check_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1, default=str)

    print('\n' + '=' * 80)
    if check['dat']:
        print('✅ BÁO CÁO ĐẠT KIỂM CÔNG THỨC (vẫn cần mở Excel kiểm font/màu/dropdown và truy vết DoiChieu)')
    else:
        print(f'⚠ BÁO CÁO CHƯA ĐẠT NGHIỆM THU: xem lỗi ở trên và {"bao_cao_ocr" if gather else "dot/" + receive_session}/log/{check_path.name}')
    print(f'📁 {out_path}')
    if folder_dossier:
        print(f'📁 Hồ sơ GCN/GT: {folder_dossier} ({export_dossier["file"]} file, {export_dossier["ho_so"]} hồ sơ)')
    if file_notice:
        print(f'📁 Thông báo kết quả: {file_notice} ({notice["ho_so"]} thông báo)')
    if gather:
        print(f'   Gom {len(sessions)} phiên: {receive_session}' + (f'; thôn chưa OCR xong (không có trong báo cáo): {", ".join(village_pending)}'
                                                             if village_pending else ''))
    print(f'   PDF hợp lệ {stats.get("pdf_hop_le")} / bỏ qua {stats.get("pdf_bo_qua")} / lỗi {stats.get("pdf_loi")}; hồ sơ {stats.get("ho_so")}; '
          f'dòng đạt chuẩn {extra["dong"]} (loại bỏ khi rà soát {len(removed)}); có ghi chú phải kiểm {stats["dong_co_van_de"]}')
    if pending_set:
        print(f'   ⚠ {len(pending_set)} dòng chưa đạt chuẩn (chưa kiểm {unreviewed}, thiếu C/D/I/J {missing}) nằm ở sheet "Chưa đạt chuẩn", '
              f'KHÔNG có trong {excel_report.SHEET_DATA}: rà soát xong thì chạy lại Bước 5 để đưa vào báo cáo')
    print(f'   {len(dossier_report)} hồ sơ trong báo cáo' + (f' (đã bỏ {len(bg_set)} hồ sơ đã bàn giao)' if bg_set else '')
          + ' — mang đi bàn giao thì bấm "Đánh dấu đã bàn giao" ở Bước 5 trang Chạy bước OCR: lần xuất sau không có lại các hồ sơ này')
    print('=' * 80)


def _join_unit(code, manifest, join):
    """ghep() (→ dict của join_table) của phiên `ma` với thôn của phiên đang đặt, kèm '_phien' và '_xa_cu' của từng dòng."""
    old = validate.set_unit(manifest.get('don_vi'))      # quy đổi tờ theo xã cũ mặc định của thôn (An Đức → Đan Hội, 06/11/2026)
    try:
        g = join()
        for r in g['rows']:
            r['_phien'] = code                  # sổ theo dõi: cột Phiên GCN/GT / Phiên ĐKĐĐ (update_number)
            r['_xa_cu'] = (validate.choose_old_commune(r.get('_dia_chi_goc') or r.get('X'))[0] or {}).get('ten', '')   # Ghi chú dòng thêm vào sổ
    finally:
        validate.set_unit(old)
    return g


def _join_session(batch_id, batch_dir, review_arg, receive=''):
    """Dòng máy đọc (ho_so/*.json) + bảng rà soát của MỘT phiên → merge_review, in cảnh báo của phiên (nhan: '[thôn] ' khi gom).
    → dict của join_table."""
    from ocr import ingest

    def items_dossier():
        for p in ingest.find_dossier_json(batch_dir):
            with open(p, encoding='utf-8') as f:
                yield json.load(f)
    review_path = Path(review_arg) if review_arg else config.review_table(batch_dir)
    if not review_path.exists():
        raise SystemExit(f'✗ {receive}Không thấy bảng rà soát {review_path}; chạy 4_ocr_processor.py --chi-tao-ra-soat nếu cần')
    reviewed = review.read_review(review_path)
    return join_table(items_dossier(), review_path, reviewed, [p.name for p in batch_dir.glob('ra_soat_moi_*.xlsx')], batch_dir, receive)


def join_table(items_dossier, review_path, reviewed, tables=(), folder_table=None, receive=''):
    """Phần ghép của _join_session, không đọc file: cac_hs (JSON hồ sơ) + reviewed (dòng bảng rà soát `ra_soat`) → merge_review, in cảnh
    báo. cac_bang / thu_muc_bang: các bảng khác của phiên (bang_tao_sau). → dict rows (chưa tách đạt / chưa đạt), removed, unreviewed,
    ra_soat, json_rows, reviewed, la (trạng thái lạ, chuỗi)."""
    json_rows, id_first = [], {}
    for dossier in items_dossier:
        if dossier.get('id_dau'):                  # hồ sơ OCR lại vào cùng phiên (Bước 4 theo đơn vị): dòng của lần trước có số ID nhỏ hơn
            id_first[dossier['ma_ho_so']] = dossier['id_dau']
        for n, r in enumerate(dossier['rows'], 1):
            r.setdefault('_id', f"{dossier['ma_ho_so']}#{n}")
            json_rows.append(_restore_dates(review.deep_clean(r)))      # JSON đợt cũ có thể còn ký tự điều khiển
    deviation = {}
    all_rows, removed, unreviewed = merge_review(json_rows, reviewed, deviation)
    new_more = tables_created_after(review_path.name, tables)
    if new_more:
        print(f'   ⚠ {receive}Phiên có bảng rà soát tạo sau bảng đang dùng ({", ".join(new_more[:3])}{" …" if len(new_more) > 3 else ""}): sau '
              f'--phan-tich-lai bảng {review_path.name} giữ giá trị máy đọc cũ — ô máy đọc mới khác bảng bị ghi "Người kiểm sửa" trong '
              f'DoiChieu. Dùng bảng mới: ô Bảng rà soát của Bước 5 trên giao diện, dòng lệnh --ra-soat '
              + (new_more[0] if folder_table is None else f'"{folder_table / new_more[0]}"')
              + (f' — {review_path.name} vừa tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng rà soát) thì nó mới hơn các bảng trên: bỏ qua dòng này'
                 if review_path.name == 'ra_soat' or config.is_main_table(review_path.name) else ''))
    if deviation['trung_id']:
        print(f'   ⚠ {receive}Bảng rà soát có {len(deviation["trung_id"])} ID dòng trùng: dòng sau coi là dòng thêm tay — dòng chép để thêm người '
              'thì xóa ô ID dòng của nó, dán trùng thì xóa dòng thừa (ID — số dòng — họ tên):')
        hardware_id = {}
        for rec in reviewed:
            if rec['_id'] in deviation['trung_id']:
                hardware_id.setdefault(rec['_id'], []).append(rec)
        only_detail([f'{i} — {len(hardware_id[i])} dòng — ' + ', '.join(dict.fromkeys([_fmt(x.get('H')) for x in hardware_id[i]]))
                  for i in deviation['trung_id']])
    old_again = [i for i in deviation['mat_json'] if (m := re.fullmatch(r'(.+)#(\d+)', i)) and 0 < int(m[2]) < id_first.get(m[1], 0)]
    face = [i for i in deviation['mat_json'] if i not in old_again]
    if old_again:                                # RV-4: Bước 4 giữ dòng cũ đã rà soát của hồ sơ OCR lại — có thể xuất trùng với dòng mới
        print(f'   ⚠ {receive}{len(old_again)} dòng của lần OCR trước của hồ sơ đã OCR lại vẫn được xuất — dòng máy đọc mới của các hồ sơ đó '
              'cũng có trong bảng: đặt Loại bỏ cho dòng không dùng để không xuất trùng; dòng cũ không có tên file GCN/GT trong báo cáo:')
        only_detail(old_again)
    if face:
        print(f'   ⚠ {receive}{len(face)} dòng có ID máy nhưng không thấy JSON hồ sơ — ho_so/ của phiên bị xóa / dời, hoặc hồ sơ lỗi khi '
              'OCR: báo cáo không có tên file GCN/GT và không ghi được cũ → mới cho các dòng này:')
        only_detail(face)
    invalid = '; '.join(f'"{v}" ở {i}' for i, v in deviation['trang_thai_la'][:5]) + ('…' if len(deviation['trang_thai_la']) > 5 else '')
    return {'rows': all_rows, 'removed': removed, 'unreviewed': unreviewed, 'ra_soat': review_path, 'json_rows': json_rows,
            'reviewed': reviewed, 'la': invalid}


if __name__ == '__main__':
    main()
