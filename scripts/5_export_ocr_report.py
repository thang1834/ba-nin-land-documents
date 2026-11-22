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
Mẫu (05/11/2026): template BIEU 01 người dùng gửi (bản trắng ở data/templates/excel), cột theo quy định nhập cachnhap.txt — giữ công thức
của mẫu ở Y, AC, AD, AH, AI, AM, AN, AX, BA, BC, BD, BG, BI, BJ (BC/BD chỉ khi I là CCCD 12 số); báo cáo thêm sheet DoiChieu.

Chạy trên kho Drive (bộ chạy chay_tren_kho.py): đọc bảng rà soát thẳng trên Google Sheet dot/<mã phiên>/ra_soat (--ra-soat <tên bảng>
chọn bảng khác của phiên, ví dụ ra_soat_moi_20261026_101500); JSON hồ sơ, manifest, tong_ket do bộ chạy kéo về (không kéo ảnh trang).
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
Ghi ở data/<địa bàn>/bao_cao_ocr/<dd-mm-yyyy>/BaoCao_ThuThap_OCR_<xã>_<dd-mm-yyyy>_<HHhMM>.xlsx (mỗi ngày một thư mục, cùng thư mục
hồ sơ xuất kèm và file Thông báo — 18/11/2026), file kiểm ở bao_cao_ocr/log/. Chưa chạy trên kho.
Phiên đơn ĐKĐĐ chưa có GCN (dot/ddk_<thôn>, Bước 4 --loai ddk, 05/11/2026): tên báo cáo thêm _ddk; dòng đơn (ocr/don_dkdd.la_dong_ddk) C tính lại
từ mã xã + T/U của bảng rà soát, V/W trống, AY Loại 5; --xuat-ho-so chép theo cột C của từng dòng (<C>-GCN.pdf = đơn, <C>-GT.pdf = CCCD, khớp
công thức AX); sổ theo dõi đánh dấu "Đã thu CCCD" + "Đơn ĐKĐĐ" = C + "Phiên ĐKĐĐ" theo T/U.

Cập nhật sổ theo dõi (02/11/2026, mặc định; --khong-cap-nhat-so để tắt): sau khi ghi báo cáo, mỗi dòng đạt chuẩn có Số tờ / Số thửa
BĐĐC (V/W) đánh dấu thửa "<V>_<W>" của sổ THEO_DOI_GCN.xlsx: "Đã thu GCN" = Đã thu GCN khi ô trống / "Chưa" (không đổi "Không áp
dụng"), "Hồ sơ GCN/GT" (mã hồ sơ) + "Phiên GCN/GT" (phiên OCR) điền khi ô mã trống (ô đã có mã khác giữ nguyên, báo xung đột);
"Tên file GCN" / "Tên file CCCD" ghi tên PDF của hồ sơ vào ô trống, hồ sơ có -GT.pdf thì "Đã thu CCCD" (09/11/2026).
Không đụng cột khác; sao lưu theo_doi/sao_luu/ trước khi ghi. Chưa có sổ, sổ cấu trúc cũ (chạy Bước 2 một lần để chuyển), chế độ kho,
sổ đang mở trong Excel → chỉ cảnh báo, báo cáo vẫn đã ghi.

Xuất kèm thư mục hồ sơ (05/11/2026, --xuat-ho-so): chép file GCN/GT (theo manifest.json của phiên: mục 'ok', loại GCN/GT, nằm ở
ho_so/<Mã>/) của mọi hồ sơ có dòng trong BIEU 01 vào thư mục <tên báo cáo>_ho_so/ cạnh file báo cáo:
  theo-ho-so  mỗi hồ sơ một thư mục con <Mã hồ sơ>/ (ví dụ "AA 123456/"), giữ tên file gốc
  chung       mọi file chung một thư mục; tên file chưa mở đầu bằng mã hồ sơ thì thêm "<Mã> - " phía trước
Trùng tên thì thêm " (2)", " (3)"… — không đè. Chỉ chép, không dời / sửa file gốc. Chưa chạy trên kho Drive.

Sổ bàn giao (14/11/2026, ban_giao.py; kho Drive: bộ chạy kéo sổ về vùng tạm): hồ sơ đã có trong data/<địa bàn>/ban_giao/so_ban_giao.xlsx (người dùng bấm "Đánh dấu
đã bàn giao" cho báo cáo đã mang đi) KHÔNG xuất lại — liệt kê ở DoiChieu "Bỏ qua / lỗi" ("Đã bàn giao ngày …"), tên báo cáo thêm _dot<N>
(đợt bàn giao thứ N). Hồ sơ đã bàn giao mà bảng rà soát đổi sau đó (dấu nội dung khác) → log ⚠. --ke-ca-da-ban-giao xuất cả;
--chi-sua-sau-ban-giao chỉ xuất hồ sơ đã bàn giao bị sửa sau đó (bản bổ sung, tên _bo_sung). <tên báo cáo>_kiem.json ghi "ho_so"
{mã: phiên, thôn, số dòng, dấu nội dung} của hồ sơ trong BIEU 01 — nguồn của lần đánh dấu bàn giao.

Thông báo kết quả đăng ký đất đai (16/11/2026, --thong-bao; thong_bao_kq.py): mỗi hồ sơ đơn ĐKĐĐ có dòng trong BIEU 01 một thông báo (như
nút Thông báo của trang Nhập đơn), gộp một file Word ThongBao_KetQua_<…>.docx cạnh báo cáo, mỗi thông báo vừa một trang (nhiều thửa:
hai trang) và bắt đầu ở trang lẻ — in hai mặt. Thông tin lấy từ đơn đã lưu ở trang Nhập đơn (sổ nhap_don/), đơn giấy thì từ bảng rà
soát; loại đất trống lấy theo danh sách phân loại Bước 1, thời hạn trống như cột Thời hạn của báo cáo. Số <n>/TB-ĐKĐĐ đánh tự động theo thứ tự STT, tiếp sau số
lớn nhất đã cấp trong năm (--tb-so-dau: số bắt đầu), ngày --tb-ngay (mặc định hôm nay); sổ số đã cấp thong_bao/so_thong_bao.json —
không cấp trùng, hồ sơ đã có số giữ số cũ. Hồ sơ GCN không có thông báo. Chưa chạy trên kho Drive.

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
from pathlib import Path, PurePosixPath, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ban_giao  # noqa: E402
import config  # noqa: E402
import da_lam  # noqa: E402
import thong_bao_kq  # noqa: E402
from ocr import don_dkdd, excel_report, review, validate  # noqa: E402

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
            base.update({'AY': rec.get('AY') or (don_dkdd.PHAN_LOAI_AY if don_dkdd.la_dong_ddk(rec) else 'Loại 4'), '_ma_ho_so': rec['_ma_ho_so'], '_file_gcn': '', '_file_gt': '',
                         '_rel': 'Dòng người kiểm thêm tay', '_so_trang': '', '_issues': ['Dòng thêm tay khi rà soát, không có giá trị máy đọc'],
                         '_fields_src': {}, '_id': rec['_id'] or f"{rec['_ma_ho_so']}#tay"})
            if mat_json:
                base.update({'_rel': 'Có ID máy nhưng không thấy JSON hồ sơ',
                             '_issues': [f'ID {rec["_id"]} của máy đọc nhưng không thấy JSON hồ sơ trong ho_so/ (bị xóa / dời, hoặc hồ sơ lỗi '
                                         'khi OCR): không đối chiếu được giá trị máy đọc, tên file GCN/GT trống']})
        else:
            base = dict(base)
            base['_issues'] = list(base.get('_issues', []))
            base.setdefault('_dia_chi_goc', base.get('X') or '')   # JSON trước 02/11/2026: X máy đọc — xã cũ để quy đổi tờ (V/W)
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
        # AB/AG/AL phải đúng chữ danh sách chọn của mẫu: ô trống / ngoài danh sách (bảng rà soát trước 05/11/2026 ghi nguyên văn GCN)
        # → tính theo sổ đỏ/sổ hồng + loại đất; ô người kiểm chọn đúng danh sách giữ nguyên
        for c, cu, moi in validate.ap_dung_nguon_goc(base, giu_trong_danh_sach=True):
            base['_issues'].append(f'{c} tính theo sổ đỏ/sổ hồng (ngày cấp) và loại đất: {_fmt(cu)} → {moi}')
        # Lý do chưa đạt chuẩn: chưa kiểm (giá trị máy đọc, chưa đối chiếu ảnh) và/hoặc thiếu C/D/I/J
        ly_do = []
        if rec['_trang_thai'] != review.STATUS_DA:
            unreviewed += 1
            if rec['_trang_thai'] in review.STATUSES:
                ly_do.append('Chưa kiểm')
            else:
                lech['trang_thai_la'].append((rec['_id'] or rec['_ma_ho_so'], rec['_trang_thai']))
                ly_do.append(f'Trạng thái "{rec["_trang_thai"]}" không hợp lệ (chỉ nhận {" / ".join(review.STATUSES)})')
        if not str(base.get('_phan_loai') or '').startswith('Đủ'):
            ly_do.append(base['_phan_loai'])
        base['_ly_do_chua_dat'] = '; '.join(ly_do)
        rows.append(base)
    return rows, removed, unreviewed


def _loc_da_lam(g, dl, da_lam_bo, da_lam_tt):
    """Bước 5 với danh sách đã làm (da_lam.DaLam, Biểu 1 — 07/11/2026): dòng có C (số phát hành GCN sau rà soát) hoặc mã hồ sơ trong danh
    sách → bỏ khỏi báo cáo (vào g['removed'] như dòng Loại bỏ → DoiChieu "Bỏ qua / lỗi"), ghi da_lam_bo {mã: [dòng Biểu 1]}; dòng còn lại
    có tờ/thửa V/W trùng một dòng của danh sách (GCN khác mã — cấp đổi? quy đổi tờ sai? — hoặc thửa UBND đã rà) → nối ghi chú vào
    '_issues' (DoiChieu), da_lam_tt [(ID, V_W, mã Biểu 1, dòng)], vẫn xuất. Trả danh sách dòng giữ lại."""
    giu, g['da_lam'] = [], []
    for r in g['rows']:
        ds = dl.dong_cua_ma(r.get('C')) or dl.dong_cua_ma(r['_ma_ho_so'])
        if ds:
            da_lam_bo.setdefault(r['_ma_ho_so'], ds)
            if 'Chưa kiểm' in str(r.get('_ly_do_chua_dat') or ''):
                g['unreviewed'] -= 1
            g['da_lam'].append({'ma_ho_so': r['_ma_ho_so'], 'ten_file': r.get('_file_gcn', ''), 'loai': 'GCN',
                                'ly_do': f'Đã có trong {dl.ten} (đã làm, {da_lam.cau_dong(ds)}) — không xuất, không đánh dấu sổ '
                                         f'(ID {r.get("_id") or "thêm tay"}, {_fmt(r.get("H"))})'})
            continue
        d = next(iter(dl.theo_to_thua(r.get('V'), r.get('W'))), None)
        if d is not None:
            r['_issues'] = list(r.get('_issues', [])) + [
                f'Thửa {d["to_thua"]} đã có trong {dl.ten} (đã làm) ' + (f'dưới mã {d["ma"]} (dòng {d["dong"]}) — kiểm lại: GCN cấp đổi hay '
                                                                         'quy đổi tờ sai' if d['ma'] else f'là thửa UBND đã rà (dòng {d["dong"]})')]
            da_lam_tt.append((r.get('_id'), d['to_thua'], d['ma'], d['dong']))
        giu.append(r)
    return giu


PHAM_VI = ('chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao')


def _loc_ban_giao(g, so, dau, pham_vi, bo, sua):
    """Bước 5 với sổ bàn giao (ban_giao.py, 14/11/2026). so: {khoa mã: lần bàn giao mới nhất}; dau: {mã: dấu nội dung hiện tại}.
    Hồ sơ đã bàn giao mà dấu khác dấu trong sổ (dấu sổ không trống) → sua {mã: dòng sổ}. pham_vi:
      'chua-ban-giao'    bỏ hồ sơ đã bàn giao (vào g['ban_giao'] → DoiChieu "Bỏ qua / lỗi", bo {mã: dòng sổ}) — mặc định;
      'tat-ca'           giữ mọi dòng;
      'sua-sau-ban-giao' chỉ giữ hồ sơ trong sua (bản bổ sung); hồ sơ khác bỏ lặng (không liệt kê ở DoiChieu).
    Dòng bỏ mà "Chưa kiểm" thì trừ g['unreviewed'] (như _loc_da_lam). Trả danh sách dòng giữ lại."""
    giu, g['ban_giao'] = [], []
    for r in g['rows']:
        ma = r['_ma_ho_so']
        d = so.get(ban_giao.khoa(ma))
        doi = d is not None and bool(d.get('dau')) and dau.get(ma) != d['dau']
        if doi:
            sua.setdefault(ma, d)
        if pham_vi == 'tat-ca' or (pham_vi == 'chua-ban-giao' and d is None) or (pham_vi == 'sua-sau-ban-giao' and doi):
            giu.append(r)
            continue
        if 'Chưa kiểm' in str(r.get('_ly_do_chua_dat') or ''):
            g['unreviewed'] -= 1
        if pham_vi == 'chua-ban-giao':
            bo.setdefault(ma, d)
            g['ban_giao'].append({'ma_ho_so': ma, 'ten_file': r.get('_file_gcn', ''), 'loai': 'GCN',
                                  'ly_do': f'Đã bàn giao ngày {_ngay_vn(d.get("ngay"))} (báo cáo {Path(d.get("bao_cao") or "").name})'
                                           + (' — bảng rà soát đã sửa sau đó' if doi else '') + ' — không xuất lại '
                                           f'(ID {r.get("_id") or "thêm tay"}, {_fmt(r.get("H"))})'})
    return giu


def _ngay_vn(s):
    try:
        return date.fromisoformat(str(s)[:10]).strftime('%d/%m/%Y')
    except ValueError:
        return str(s or '?')


def tach_dat_chuan(rows):
    """→ (dòng đạt chuẩn, dòng chưa đạt) theo '_ly_do_chua_dat' do merge_review ghi."""
    dat = [r for r in rows if not r.get('_ly_do_chua_dat')]
    return dat, [r for r in rows if r.get('_ly_do_chua_dat')]


def _thieu_cot(chua_dat):
    return sum(1 for r in chua_dat if not str(r.get('_phan_loai') or '').startswith('Đủ'))


def _tach_va_dem(all_rows, n_json, n_rev, n_loai, unreviewed):
    """tach_dat_chuan + dòng đếm của bước [2]."""
    rows, chua_dat = tach_dat_chuan(all_rows)
    print(f'   Máy đọc {n_json} dòng; bảng rà soát {n_rev} dòng → loại bỏ {n_loai}; '
          f'đạt chuẩn {len(rows)}; chưa đạt {len(chua_dat)} (chưa kiểm {unreviewed}, thiếu C/D/I/J {_thieu_cot(chua_dat)})')
    return rows, chua_dat


def _bao_trang_thai_la(la):
    if la:
        print(f'   ⚠ Trạng thái rà soát không hợp lệ: {la} — tính là chưa kiểm (chỉ nhận {" / ".join(review.STATUSES)})')


def _bao_da_lam(dl, da_lam_bo, da_lam_tt):
    """In hồ sơ đã làm bị bỏ và dòng trùng tờ/thửa (_loc_da_lam)."""
    if da_lam_bo:
        print(f'   ⚠ {len(da_lam_bo)} hồ sơ đã có trong {dl.ten} (đã làm) — không xuất, không đánh dấu sổ (liệt kê ở DoiChieu):')
        for m, ds in sorted(da_lam_bo.items()):
            print(f'     ↳ {m} ({da_lam.cau_dong(ds)})')
    if da_lam_tt:
        print(f'   ⚠ {len(da_lam_tt)} dòng có tờ/thửa V/W trùng {dl.ten} dưới mã khác hoặc thửa UBND đã rà — ghi ở DoiChieu, vẫn xuất:')
        for i, k, m, dong in da_lam_tt:
            print(f'     ↳ {i}: thửa {k} — {m or "UBND xã"} (dòng {dong})')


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
        if ten == 'ra_soat' or config.la_bang_chinh(ten):
            return ''
        m = re.fullmatch(r'ra_soat_moi_(\d{8}_\d{6})(?:\.xlsx)?', ten)
        return m.group(1) if m else None
    m0 = moc(dang_dung)
    if m0 is None:
        return []
    return sorted({Path(str(t)).name for t in cac_ten if (moc(t) or '') > m0}, reverse=True)


def _doc_phien(batch_id):
    """tong_ket.json + manifest.json của một phiên Bước 4 → (td, stats, manifest); thiếu / hỏng → SystemExit có cách xử lý."""
    td = config.thu_muc_dot(batch_id)
    batch_dir = td['DOT']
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


def phien_ca_xa(kem_ddk=False):
    """--ca-xa: phiên ocr_<thôn> của mọi thôn trong thon.json → (mã phiên đã OCR xong (có tong_ket.json), [thôn chưa có phiên xong]).
    kem_ddk (--kem-ddk, 14/11/2026): thêm phiên đơn ĐKĐĐ ddk_<thôn> đã xong của mọi thôn (thôn không có không báo)."""
    xong, chua = [], []
    for t in config.doc_thon():
        ma = config.phien_ocr_cua(t)
        if config.thu_muc_dot(ma)['TONG_KET'].exists():
            xong.append(ma)
        else:
            chua.append(t)
    if kem_ddk:
        xong += [config.phien_ddk_cua(t) for t in config.doc_thon() if config.thu_muc_dot(config.phien_ddk_cua(t))['TONG_KET'].exists()]
    return xong, chua


def khoa_dong(r):
    """Mã tờ-thửa của sổ cho một dòng báo cáo: V/W (tờ/thửa BĐĐC); dòng đơn ĐKĐĐ → T/U (tờ/thửa trên đơn đã là BĐĐC, V/W trống)."""
    return khoa_to_thua(r.get('T'), r.get('U')) if don_dkdd.la_dong_ddk(r) else khoa_to_thua(r.get('V'), r.get('W'))


def cap_nhat_so(rows, so_path, backup_dir, danh_dau=None):
    """Bước 5 → sổ theo dõi (người dùng chốt 02/11/2026; mã + phiên 06/11/2026): mỗi dòng đạt chuẩn có Số tờ / Số thửa BĐĐC (V/W)
    đánh dấu thửa make_key(V, W) của sổ là "Đã thu GCN", điền "Hồ sơ GCN/GT" (mã hồ sơ) + "Phiên GCN/GT" (phiên của dòng, '_phien')
    (2_gcn_tracker.danh_dau_da_thu). Dòng đơn ĐKĐĐ (05/11/2026): khóa theo T/U, đánh dấu "Đã thu CCCD" (không có GCN), "Đơn ĐKĐĐ" = C
    (CHUACOGIAY_…) + "Phiên ĐKĐĐ". Tên file GCN / GT của hồ sơ ('_file_gcn' / '_file_gt' — dòng thêm tay trống, lấy từ dòng khác cùng
    hồ sơ) → "Tên file GCN" / "Tên file CCCD" + "Đã thu CCCD" (danh_dau_da_thu tep=, 09/11/2026). danh_dau(cap_nhat, loai=, thua=, tep=)
    → kết quả: đánh dấu sổ không phải file (cap_nhat_so_thang); None = file so_path. → (kết quả, [mã hồ sơ của dòng thiếu tờ/thửa])."""
    if danh_dau is None:
        import importlib
        T = importlib.import_module('2_gcn_tracker')

        def danh_dau(cap_nhat, **kw):
            return T.danh_dau_da_thu(so_path, cap_nhat, backup_dir, **kw)
    cap_nhat, cap_nhat_don, thua, thieu, tep, tep_don = {}, {}, {}, [], {}, {}

    def gop_tep(d, k, r):
        t = d.setdefault(k, ['', ''])
        for i, c in enumerate(('_file_gcn', '_file_gt')):
            if not t[i] and r.get(c):
                t[i] = str(r[c])
    for r in rows:
        k = khoa_dong(r)
        if not k:
            thieu.append(str(r.get('_ma_ho_so') or ''))
            continue
        if don_dkdd.la_dong_ddk(r):
            c_ma = str(r.get('C') or r.get('_ma_ho_so') or '')
            cap_nhat_don.setdefault(k, (c_ma, str(r.get('_phien') or '')))
            if cap_nhat_don[k][0] == c_ma:
                gop_tep(tep_don, k, r)
            continue
        ma = str(r.get('_ma_ho_so') or '')
        cap_nhat.setdefault(k, (ma, str(r.get('_phien') or '')))
        if cap_nhat[k][0] != ma:
            continue                          # thửa đã gắn hồ sơ trước: thông tin thửa / Ghi chú theo hồ sơ đó
        gop_tep(tep, k, r)
        t = thua.setdefault(k, {'V': r.get('V'), 'W': r.get('W'), 'T': r.get('T'), 'U': r.get('U'), 'xa_cu': r.get('_xa_cu') or '',
                                'chu': [], 'dien_tich': r.get('AA'), 'ma_loai': r.get('Z'),
                                'dia_chi': r.get('_dia_chi_goc') or r.get('X')})
        ten = ' '.join(str(r.get('H') or '').split())
        if ten and config.khong_dau(ten) not in {config.khong_dau(x) for x in t['chu']}:
            t['chu'].append(ten)              # mọi người đứng tên GCN (mỗi người một dòng báo cáo)
    vo = {'danh_dau': [], 'da_co': [], 'khong_co': [], 'xung_dot': [], 'khong_ap_dung': [], 'them': [], 'ghi_chu': []}
    kq = danh_dau(cap_nhat, thua=thua, tep=tep) if cap_nhat else vo
    if cap_nhat_don:
        kq2 = danh_dau(cap_nhat_don, loai='ddk', tep=tep_don)
        for k in kq:
            kq[k] = kq[k] + kq2[k]
    return kq, thieu


def khoa_to_thua(to, thua):
    """Mã tờ-thửa của sổ từ V/W — cùng quy tắc 1_process_land_data.make_key ('047' → '47', '47.0' → '47'; thiếu một → ''); không nạp
    script Bước 1 vì nó đọc bảng mã loại đất ngay lúc nạp."""
    def so(v):
        s = unicodedata.normalize('NFC', '' if v is None else str(v)).strip()
        if s.endswith('.0') and s[:-2].lstrip('-').isdigit():
            s = s[:-2]
        return (s.lstrip('0') or '0') if s.isdigit() else s
    a, b = so(to), so(thua)
    return f'{a}_{b}' if a and b else ''


def _cap_nhat_so(rows, khong_cap_nhat):
    """Bước [5]: đánh dấu sổ theo dõi; lỗi chỉ cảnh báo — báo cáo đã ghi. → tóm tắt cho _kiem.json."""
    print('\n[5] Cập nhật sổ theo dõi (Đã thu GCN + Hồ sơ GCN/GT + phiên theo Mã tờ-thửa = Số tờ/Số thửa BĐĐC V/W; đơn ĐKĐĐ theo T/U)...')
    import kho
    if khong_cap_nhat:
        print('   - bỏ qua cập nhật sổ (--khong-cap-nhat-so)')
        return {'bo_qua': '--khong-cap-nhat-so'}
    if kho.tren_kho():
        print('   - bỏ qua cập nhật sổ: chế độ kho chưa hỗ trợ — đánh dấu Đã thu GCN trên trang Sổ theo dõi')
        return {'bo_qua': 'kho'}
    so = config.THEO_DOI_PATH
    if not so or not Path(so).exists():
        print('   - bỏ qua cập nhật sổ: chưa có sổ theo dõi (Bước 2 tạo sổ)')
        return {'bo_qua': 'chua_co_so'}
    import importlib
    T = importlib.import_module('2_gcn_tracker')
    try:
        kq, thieu = cap_nhat_so(rows, so, config.THEO_DOI_BACKUP)
    except PermissionError:
        print(f'   ⚠ Không ghi được sổ {Path(so).name} (đang mở trong Excel?) — đóng Excel rồi chạy lại Bước 5; báo cáo vẫn đã ghi')
        return {'loi': 'PermissionError'}
    except T.SoDaDoi:
        print(f'   ⚠ Sổ {Path(so).name} liên tục bị ghi ở nơi khác — chạy lại Bước 5 sau; báo cáo vẫn đã ghi')
        return {'loi': 'SoDaDoi'}
    except T.SoCauTrucCu as e:
        print(f'   ⚠ {e}; báo cáo vẫn đã ghi')
        return {'loi': 'SoCauTrucCu'}
    except (OSError, KeyError, ValueError) as e:
        print(f'   ⚠ Không cập nhật được sổ ({type(e).__name__}: {e}); báo cáo vẫn đã ghi')
        return {'loi': f'{type(e).__name__}: {e}'}
    return _bao_cap_nhat_so(rows, kq, thieu)


def _bao_cap_nhat_so(rows, kq, thieu):
    """In kết quả cap_nhat_so (số thửa, danh sách dưới từng dòng ⚠) → tóm tắt {việc: số thửa}."""
    import importlib
    T = importlib.import_module('2_gcn_tracker')
    ho_so_cua = {}                            # mã tờ-thửa → mọi hồ sơ có dòng ở thửa đó (cap_nhat_so chỉ giữ hồ sơ đầu)
    for r in rows:
        if k := khoa_dong(r):
            ho_so_cua.setdefault(k, [])
            if (ma := str(r.get('_ma_ho_so') or '')) not in ho_so_cua[k]:
                ho_so_cua[k].append(ma)

    def hs(k):
        return ', '.join(ho_so_cua.get(k, []))
    print(f'   ✓ Đánh dấu {len(kq["danh_dau"])} thửa "Đã thu GCN" (hồ sơ đơn ĐKĐĐ: "Đã thu CCCD"); {len(kq["da_co"])} thửa đã đánh dấu từ trước'
          + (' (bản trước khi ghi ở theo_doi/sao_luu/)' if kq['danh_dau'] or kq['them'] or kq['ghi_chu'] else ''))
    if kq['them']:
        print(f'   ✓ Thêm {len(kq["them"])} thửa có hồ sơ GCN/GT nhưng không có trong bảng phân loại Bước 1 vào sổ (Sheet nguồn '
              f'"{T.SHEET_OCR}", Ghi chú ghi khác biệt) (mã tờ-thửa — hồ sơ):')
        chi_tiet([f'{k} — {hs(k)}' for k in sorted(kq['them'], key=_thu_tu_to_thua)])
    if kq['ghi_chu']:
        print(f'   - {len(kq["ghi_chu"])} thửa có chủ / diện tích trên GCN khác sổ — đã ghi vào cột Ghi chú (mã tờ-thửa — hồ sơ):')
        chi_tiet([f'{k} — {hs(k)}' for k in sorted(kq['ghi_chu'], key=_thu_tu_to_thua)])
    if kq['khong_co']:
        print(f'   ⚠ {len(kq["khong_co"])} mã tờ-thửa (V/W) không có trong sổ — kiểm V/W trong bảng rà soát (mã tờ-thửa — hồ sơ):')
        chi_tiet([f'{k} — {hs(k)}' for k in sorted(kq['khong_co'], key=_thu_tu_to_thua)])
    if thieu:
        print(f'   ⚠ {len(thieu)} dòng không có Số tờ / Số thửa BĐĐC (V/W), không đánh dấu được:')
        chi_tiet([f'{r.get("_ma_ho_so") or ""} ({r.get("_id") or "thêm tay"}) {_fmt(r.get("H"))} — tờ/thửa trên GCN (T/U): '
                  f'{_fmt(r.get("T"))} / {_fmt(r.get("U"))}' + (f' — {r["_ly_do_vw"]}' if r.get('_ly_do_vw') else '')
                  for r in rows if not khoa_dong(r)])
    if kq['khong_ap_dung']:
        print(f'   - {len(kq["khong_ap_dung"])} thửa sổ ghi "Không áp dụng" — giữ nguyên (mã tờ-thửa — hồ sơ):')
        chi_tiet([f'{k} — {hs(k)}' for k in sorted(kq['khong_ap_dung'], key=_thu_tu_to_thua)])
    if kq['xung_dot']:
        print(f'   ⚠ {len(kq["xung_dot"])} thửa sổ đã có mã hồ sơ khác (cột Hồ sơ GCN/GT / Đơn ĐKĐĐ) — giữ mã trong sổ:')
        chi_tiet([f'{k}: sổ {a} ≠ OCR {b}' for k, a, b in sorted(kq['xung_dot'], key=lambda x: _thu_tu_to_thua(x[0]))])
    return {**{k: len(v) for k, v in kq.items()}, 'thieu_vw': len(thieu)}

TOM_TAT_SO = 'cap_nhat_so.json'          # --chi-cap-nhat-so: tóm tắt lần ghi sổ ở dot/<mã phiên>/log/ (trang Rà soát đọc; ui/core/so_nen)


def ho_so_chua_kiem_het(all_rows):
    """Mã hồ sơ còn dòng chưa kiểm (Chưa kiểm hoặc trạng thái ngoài danh mục — hai lý do đứng đầu '_ly_do_chua_dat' của merge_review).
    --chi-cap-nhat-so chưa ghi sổ cho hồ sơ đó: một GCN nhiều người là nhiều dòng, ghi khi mới kiểm người đầu thì danh sách chủ ghi vào
    Ghi chú khác biệt của sổ thiếu người (danh_dau_da_thu chỉ ghi một lần cho mỗi hồ sơ)."""
    return {r['_ma_ho_so'] for r in all_rows
            if any(p.startswith(('Chưa kiểm', 'Trạng thái "')) for p in str(r.get('_ly_do_chua_dat') or '').split('; '))}


def chi_cap_nhat_so(rows, all_rows, log_dir, nhan_phien):
    """--chi-cap-nhat-so (09/11/2026, người dùng chốt: sổ theo dõi cập nhật ngay trong lúc rà soát, không chờ Bước 5): đánh dấu sổ với
    dòng đạt chuẩn (rows) của hồ sơ đã rà soát hết dòng (ho_so_chua_kiem_het), cùng quy tắc bước [5]; không xuất báo cáo. Tóm tắt ghi
    log_dir/TOM_TAT_SO (ghi đè mỗi lần) để trang Rà soát hiện; lỗi sổ (đang mở trong Excel…) chỉ ghi vào đó, mã thoát vẫn 0 — lần lưu
    sau chạy lại. → dict tóm tắt."""
    kq = _ghi_so_ho_so_xong(rows, all_rows, nhan_phien, lambda ghi: _cap_nhat_so(ghi, False))
    # tên tạm theo pid (config.ghi_json): so_nen của giao diện chạy --chi-cap-nhat-so nền đúng lúc người dùng chạy tay cùng phiên không tráo
    # file tạm của nhau (11/11/2026)
    config.ghi_json(log_dir / TOM_TAT_SO, json.loads(json.dumps(kq, default=str)))
    print(f'\n✓ Tóm tắt: {log_dir / TOM_TAT_SO}')
    return kq


def _ghi_so_ho_so_xong(rows, all_rows, nhan_phien, ghi_so):
    """Phần chung của chi_cap_nhat_so và cap_nhat_so_thang: chọn dòng của hồ sơ đã rà soát hết dòng, ghi_so(dòng) → tóm tắt sổ. → dict
    tóm tắt."""
    cho = ho_so_chua_kiem_het(all_rows)
    ghi = [r for r in rows if r['_ma_ho_so'] not in cho]
    print(f'   Ghi sổ cho {len(ghi)} dòng đạt chuẩn của {len({r["_ma_ho_so"] for r in ghi})} hồ sơ đã rà soát hết dòng'
          + (f'; {len(cho)} hồ sơ còn dòng chưa kiểm — chờ lần sau: {", ".join(sorted(cho)[:5])}{" …" if len(cho) > 5 else ""}'
             if cho else ''))
    if ghi:
        so = ghi_so(ghi)
    else:
        print('\n[5] Không có dòng để ghi sổ')
        so = {'bo_qua': 'khong_co_dong'}
    return {'batch_id': nhan_phien, 'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'dong': len(ghi),
            'ho_so': sorted({r['_ma_ho_so'] for r in ghi}), 'ho_so_cho': sorted(cho), 'cap_nhat_so': so}


def cap_nhat_so_thang(ma_phien, manifest, cac_hs, ra_soat, reviewed, dl, danh_dau):
    """--chi-cap-nhat-so của MỘT phiên trên dữ liệu đã có trong bộ nhớ, không đọc / ghi file nào của phiên hay của sổ (máy chủ trung tâm,
    trung_tam/so_nen.py, 22/11/2026) — cùng các bước, cùng hàm với main(): ghép bảng rà soát, quy đổi tờ theo thôn của phiên, bỏ hồ sơ
    trong danh sách đã làm, chỉ hồ sơ rà soát hết dòng. config đang ở địa bàn của phiên (bảng quy đổi tờ, mã xã).
    cac_hs: JSON hồ sơ (dict như ho_so/<Mã>/<Mã>.json); ra_soat: Path tên bảng rà soát (chỉ để in); reviewed: dòng của bảng như
    review.read_review; dl: da_lam.DaLam | None; danh_dau: hàm đánh dấu sổ (cap_nhat_so). Lỗi ném ra người gọi. → dict tóm tắt."""
    g = _ghep_don_vi(ma_phien, manifest, lambda: ghep_bang(cac_hs, ra_soat, reviewed))
    da_lam_bo, da_lam_tt = {}, []
    if dl is not None:
        g['rows'] = _loc_da_lam(g, dl, da_lam_bo, da_lam_tt)
    _bao_da_lam(dl, da_lam_bo, da_lam_tt)
    rows, _ = _tach_va_dem(g['rows'], len(g['json_rows']), len(reviewed), len(g['removed']), g['unreviewed'])
    _bao_trang_thai_la(g['la'])

    def ghi_so(ghi):
        print('\n[5] Cập nhật sổ theo dõi…')
        return _bao_cap_nhat_so(ghi, *cap_nhat_so(ghi, None, None, danh_dau))
    return _ghi_so_ho_so_xong(rows, g['rows'], ma_phien, ghi_so)


def chi_tiet(dong):
    """Danh sách đủ dưới một dòng ⚠: mỗi mục một dòng mở đầu '↳' — khung log của giao diện (core/logview) gom các dòng này thành khối
    thu gọn dưới dòng ⚠ ngay trên (người dùng yêu cầu 02/11/2026: liệt kê đủ, không cắt '…')."""
    for d in dong:
        print(f'      ↳ {d}')

def _thu_tu_to_thua(k):
    """Sắp mã tờ-thửa theo số tờ rồi số thửa ('246_53' trước '246_152'); phần không phải số so như chữ."""
    return [(0, int(x), '') if x.isdigit() else (1, 0, x) for x in str(k).split('_')]


XUAT_HO_SO = ('theo-ho-so', 'chung')         # --xuat-ho-so: mỗi hồ sơ một thư mục con / mọi file chung một thư mục
_KY_TU_CAM = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _ten_an_toan(s):
    """Tên thư mục / file dùng được trên Windows: ký tự cấm → '_', bỏ dấu chấm / khoảng trắng cuối."""
    return _KY_TU_CAM.sub('_', unicodedata.normalize('NFC', str(s))).strip().rstrip('. ') or '_'


def tep_ho_so(manifest, ho_so_dir, cac_ma, out=None):
    """File GCN/GT của các hồ sơ cac_ma theo manifest Bước 4 (mục trang_thai 'ok', loai GCN/GT; duong_dan tính từ ho_so_dir) →
    {mã: [Path]} (cộng dồn vào out khi gom nhiều phiên). Mã so sau NFC (dòng thêm tay gõ mã bằng dấu tổ hợp)."""
    out = {} if out is None else out
    can = {unicodedata.normalize('NFC', str(m)): m for m in cac_ma if m}
    for e in manifest.get('files') or []:
        ma = can.get(unicodedata.normalize('NFC', str(e.get('ma_ho_so') or '')))
        if ma and e.get('trang_thai') == 'ok' and e.get('loai') in ('GCN', 'GT') and e.get('duong_dan'):
            p = Path(ho_so_dir).joinpath(*PureWindowsPath(e['duong_dan']).parts)      # manifest ghi dấu '\' trên Windows
            if p not in out.setdefault(ma, []):
                out[ma].append(p)
    return out


def xuat_thu_muc_ho_so(tep, dich, cach):
    """Chép (không dời, không sửa file gốc) file GCN/GT vào thư mục dich. cach 'theo-ho-so' → dich/<Mã>/<tên file gốc>; 'chung' →
    dich/<tên file>, tên chưa mở đầu bằng mã hồ sơ thì thêm '<Mã> - '. Trùng tên (không phân biệt hoa thường, như Windows) → thêm
    ' (2)', ' (3)'… không đè. tep: {mã: [Path]}. → {'ho_so': số hồ sơ đã chép được file, 'file': số file đã chép, 'thieu': [Path không
    còn trên đĩa]}."""
    import shutil
    dich = Path(dich)
    da_dung, thieu, n_file, n_ho_so = set(), [], 0, 0
    for ma in sorted(tep, key=lambda m: unicodedata.normalize('NFC', str(m))):
        ten_ma, co = _ten_an_toan(ma), False
        for p in tep[ma]:
            if not p.is_file():
                thieu.append(p)
                continue
            ten = _ten_an_toan(p.name)
            if cach == 'chung' and not ten.casefold().startswith(ten_ma.casefold()):
                ten = f'{ten_ma} - {ten}'
            thu_muc = dich / ten_ma if cach == 'theo-ho-so' else dich
            goc, duoi, n = Path(ten).stem, Path(ten).suffix, 1
            while (thu_muc / ten).as_posix().casefold() in da_dung or (thu_muc / ten).exists():
                n += 1
                ten = f'{goc} ({n}){duoi}'
            da_dung.add((thu_muc / ten).as_posix().casefold())
            thu_muc.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, thu_muc / ten)
            n_file, co = n_file + 1, True
        n_ho_so += co
    return {'ho_so': n_ho_so, 'file': n_file, 'thieu': thieu}


def tep_theo_c(tep, c_don):
    """Hồ sơ đơn ĐKĐĐ (c_don {mã: [C từng dòng]}): tách khỏi tep → {C: {'GCN': Path đơn, 'GT': Path CCCD}} — mỗi dòng một bộ file mang
    tên C (đơn nhiều thửa: nhiều bản của cùng file); dòng C trống (chưa rõ tờ/thửa) không xuất → danh sách mã. → (tep_c, [mã không C])."""
    tep_c, khong_c = {}, []
    for ma, cs in c_don.items():
        paths = tep.pop(ma, [])
        theo_loai = {}
        for p in paths:
            loai = 'GT' if re.search(r'[-_ ]\s*GT\b', p.stem, re.IGNORECASE) else 'GCN'
            theo_loai.setdefault(loai, p)
        for c in dict.fromkeys(cs):
            if not c:
                khong_c.append(ma)
            elif theo_loai:
                tep_c.setdefault(c, theo_loai)
    return tep_c, sorted(set(khong_c))


def xuat_ho_so_theo_c(tep_c, dich, cach):
    """Chép file của hồ sơ đơn ĐKĐĐ theo cột C (công thức AX của mẫu: <C>-GCN.pdf, <C>-GT.pdf): 'theo-ho-so' → dich/<C>/<C>-GCN.pdf;
    'chung' → dich/<C>-GCN.pdf. Trùng tên → thêm ' (2)'… → {'ho_so', 'file', 'thieu'} như xuat_thu_muc_ho_so."""
    import shutil
    dich = Path(dich)
    thieu, n_file, n_ho_so = [], 0, 0
    for c in sorted(tep_c):
        ten_c, co = _ten_an_toan(c), False
        for loai, p in sorted(tep_c[c].items()):
            if not p.is_file():
                thieu.append(p)
                continue
            thu_muc = dich / ten_c if cach == 'theo-ho-so' else dich
            ten, n = f'{ten_c}-{loai}.pdf', 1
            while (thu_muc / ten).exists():
                n += 1
                ten = f'{ten_c}-{loai} ({n}).pdf'
            thu_muc.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, thu_muc / ten)
            n_file, co = n_file + 1, True
        n_ho_so += co
    return {'ho_so': n_ho_so, 'file': n_file, 'thieu': thieu}


def _xuat_ho_so(cach, nguon, out_path):
    """Bước [6]: chép file GCN/GT của hồ sơ trong BIEU 01 vào <tên báo cáo>_ho_so/ cạnh báo cáo. nguon: [(ho_so_dir, manifest,
    [mã hồ sơ], {mã đơn ĐKĐĐ: [C từng dòng]})] theo phiên; hồ sơ đơn ĐKĐĐ chép theo C (xuat_ho_so_theo_c), hồ sơ GCN theo mã
    (xuat_thu_muc_ho_so). Lỗi chỉ cảnh báo — báo cáo đã ghi. → (thư mục | None, tóm tắt cho _kiem.json)."""
    print('\n[6] Xuất kèm thư mục hồ sơ (chép file GCN/GT, không đổi file gốc)...')
    tep, cac_ma, c_don = {}, [], {}
    for ho_so_dir, manifest, ma, *con in nguon:
        tep_ho_so(manifest, ho_so_dir, ma, tep)
        cac_ma += ma
        c_don.update(con[0] if con else {})
    khong_file = sorted({m for m in cac_ma if m and not tep.get(m)})
    tep_c, khong_c = tep_theo_c(tep, c_don)
    dich = out_path.parent / f'{out_path.stem}_ho_so'
    try:
        kq = xuat_thu_muc_ho_so(tep, dich, cach)
        if tep_c:
            kq_c = xuat_ho_so_theo_c(tep_c, dich, cach)
            kq = {'ho_so': kq['ho_so'] + kq_c['ho_so'], 'file': kq['file'] + kq_c['file'], 'thieu': kq['thieu'] + kq_c['thieu']}
    except OSError as e:
        print(f'   ⚠ Không chép được hồ sơ vào {dich} ({type(e).__name__}: {e}) — ổ đĩa đầy / thư mục bị khóa? Báo cáo vẫn đã ghi')
        return None, {'cach': cach, 'loi': f'{type(e).__name__}: {e}'}
    kieu = 'mỗi hồ sơ một thư mục' if cach == 'theo-ho-so' else 'chung một thư mục'
    print(f'   ✓ Chép {kq["file"]} file GCN/GT của {kq["ho_so"]} hồ sơ ({kieu}) → {dich}'
          + (f'; {len(tep_c)} bộ đơn ĐKĐĐ + CCCD đặt tên theo cột C (<C>-GCN.pdf, <C>-GT.pdf)' if tep_c else ''))
    if khong_c:
        print(f'   ⚠ {len(khong_c)} hồ sơ đơn ĐKĐĐ có dòng chưa có C (chưa rõ tờ/thửa) — không chép file cho dòng đó:')
        chi_tiet(khong_c)
    if kq['thieu']:
        print(f'   ⚠ {len(kq["thieu"])} file trong manifest không còn trên đĩa (ho_so/ bị xóa / dời?) — không chép:')
        chi_tiet([str(p) for p in kq['thieu']])
    if khong_file:
        print(f'   ⚠ {len(khong_file)} hồ sơ trong báo cáo không có file GCN/GT trong manifest của phiên (dòng thêm tay gõ mã khác?):')
        chi_tiet(khong_file)
    return (dich if kq['file'] else None), {'cach': cach, 'thu_muc': str(dich), 'ho_so': kq['ho_so'], 'file': kq['file'],
                                            'thieu': len(kq['thieu']), 'ho_so_khong_file': len(khong_file), 'theo_c': len(tep_c),
                                            'khong_c': len(khong_c)}


def _cong_stats(cac):
    """Cộng tong_ket.json của nhiều phiên: khóa số cộng dồn, khóa khác lấy của phiên đầu."""
    out = {}
    for s in cac:
        for k, v in s.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = out.get(k, 0) + v
            else:
                out.setdefault(k, v)
    return out


def main():
    parser = argparse.ArgumentParser(description='Bước 5: xuất báo cáo Excel theo mẫu và kiểm công thức; đánh dấu sổ theo dõi')
    parser.add_argument('--dot', '--phien', '--batch-id', dest='cac_dot', action='extend', nargs='+', default=None,
                        help='Mã phiên Bước 4; nhiều phiên (--dot ocr_an_duc ocr_cho_sa) → một báo cáo gom ở bao_cao_ocr/<dd-mm-yyyy>/')
    parser.add_argument('--ca-xa', action='store_true',
                        help='Gom mọi phiên ocr_<thôn> của thon.json đã OCR xong (thôn chưa xong chỉ được liệt kê)')
    parser.add_argument('--kem-ddk', action='store_true',
                        help='Với --ca-xa: gom kèm phiên đơn ĐKĐĐ ddk_<thôn> đã xong của các thôn (dòng đơn: C CHUACOGIAY_…, AY Loại 5)')
    config.them_tham_so_dia_ban(parser)
    parser.add_argument('--template', default=str(config.EXCEL_OCR_TEMPLATE))
    parser.add_argument('--out-dir', default=None)
    parser.add_argument('--ra-soat', default=None, help='Bảng rà soát (mặc định bảng chính của phiên: "Rà soát <thôn>.xlsx" / "Đơn ĐKĐĐ <thôn>.xlsx" hoặc ra_soat.xlsx; trên kho: tên bảng của phiên) — '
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
    parser.add_argument('--xuat-ho-so', choices=XUAT_HO_SO, default=None,
                        help='Chép kèm file GCN/GT của hồ sơ có dòng trong BIEU 01 vào thư mục <tên báo cáo>_ho_so/ cạnh báo cáo: '
                             'theo-ho-so = mỗi hồ sơ một thư mục con <Mã hồ sơ>/; chung = mọi file chung một thư mục, tên file mở '
                             'đầu bằng mã hồ sơ. Chỉ chép, không đổi file gốc; chưa chạy trên kho Drive')
    parser.add_argument('--thong-bao', action='store_true',
                        help='Kèm Thông báo kết quả đăng ký đất đai cho mọi hồ sơ đơn ĐKĐĐ (chưa có GCN) trong BIEU 01: một file Word '
                             'ThongBao_KetQua_<…>.docx cạnh báo cáo, mỗi thông báo vừa một trang và bắt đầu ở trang lẻ (in hai mặt); số tự đánh, '
                             'ghi sổ thong_bao/so_thong_bao.json. '
                             'Chưa chạy trên kho Drive')
    parser.add_argument('--tb-so-dau', type=int, default=None,
                        help='Với --thong-bao: số thông báo bắt đầu (mặc định: tiếp sau số lớn nhất đã cấp trong năm); số đã cấp thì bỏ qua')
    parser.add_argument('--tb-ngay', default=None,
                        help='Với --thong-bao: ngày ký thông báo dd/mm/yyyy hoặc yyyy-mm-dd (mặc định hôm nay)')
    bg = parser.add_mutually_exclusive_group()
    bg.add_argument('--ke-ca-da-ban-giao', action='store_true',
                    help='Xuất cả hồ sơ đã có trong sổ bàn giao (ban_giao/so_ban_giao.xlsx). Mặc định hồ sơ đã bàn giao không xuất lại')
    bg.add_argument('--chi-sua-sau-ban-giao', action='store_true',
                    help='Bản bổ sung: chỉ xuất hồ sơ đã bàn giao mà bảng rà soát đổi sau lần bàn giao đó')
    args = parser.parse_args()
    if not args.cac_dot and not args.ca_xa:
        parser.error('cần --dot <mã phiên> hoặc --ca-xa')
    if args.kem_ddk and not args.ca_xa:
        parser.error('--kem-ddk chỉ đi với --ca-xa (gom nhiều phiên thì liệt kê thẳng các phiên ddk_<thôn> ở --dot)')
    if (args.tb_so_dau is not None or args.tb_ngay) and not args.thong_bao:
        parser.error('--tb-so-dau / --tb-ngay chỉ đi với --thong-bao')
    if args.tb_so_dau is not None and args.tb_so_dau < 1:
        parser.error('--tb-so-dau: số thông báo bắt đầu phải từ 1')
    ngay_tb = None
    if args.tb_ngay:
        try:
            ngay_tb = (date.fromisoformat(args.tb_ngay) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', args.tb_ngay)
                       else datetime.strptime(args.tb_ngay, '%d/%m/%Y').date())
        except ValueError:
            parser.error(f'--tb-ngay: ngày "{args.tb_ngay}" không hợp lệ (dd/mm/yyyy)')

    print('=' * 80)
    print('BƯỚC 5: XUẤT BÁO CÁO THU THẬP OCR THEO MẪU')
    print('=' * 80)
    for ma in args.cac_dot or []:
        if config.loi_ma_phien(ma):
            raise SystemExit(f'✗ --dot: {config.loi_ma_phien(ma)}')
    config.ap_dung_dia_ban(args)
    cac_phien, thon_chua = list(dict.fromkeys(args.cac_dot or [])), []
    if args.ca_xa:
        if not config.doc_thon():
            raise SystemExit(f'✗ --ca-xa: địa bàn chưa có danh sách thôn (thon.json) — {config.cau_khai_dia_ban("thon")}')
        xong, thon_chua = phien_ca_xa(args.kem_ddk)
        cac_phien = list(dict.fromkeys(cac_phien + xong))
        if thon_chua:
            print(f'   ⚠ Thôn chưa có phiên OCR xong, không có trong báo cáo: {", ".join(thon_chua)}')
        if not cac_phien:
            raise SystemExit('✗ --ca-xa: chưa thôn nào OCR xong — chọn một thôn ở ô Địa bàn làm việc đầu trang và chạy Bước 4 trước')
    gom = len(cac_phien) > 1 or args.ca_xa
    import kho
    if gom and args.ra_soat:
        raise SystemExit('✗ --ra-soat chỉ dùng với một phiên; báo cáo gom lấy bảng chính của từng phiên')
    if gom and kho.tren_kho():
        raise SystemExit('✗ Báo cáo gom nhiều phiên chưa chạy được trên kho Drive — xuất từng thôn, hoặc chạy trên máy (KHO_BACKEND=local)')
    if args.xuat_ho_so and kho.tren_kho():      # PDF hồ sơ nằm trên Drive, bộ chạy không kéo về: chưa hỗ trợ
        raise SystemExit('✗ Xuất kèm thư mục hồ sơ chưa chạy được trên kho Drive — bỏ tùy chọn này, hoặc chạy trên máy (KHO_BACKEND=local)')
    if args.thong_bao and kho.tren_kho():
        raise SystemExit('✗ Thông báo kết quả đăng ký chưa chạy được trên kho Drive — bỏ tùy chọn này, hoặc chạy trên máy (KHO_BACKEND=local)')
    doc = [(ma, *_doc_phien(ma)) for ma in cac_phien]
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
    dl, canh_dl = da_lam.hay_none()           # danh sách đã làm (Biểu 1, 07/11/2026): hồ sơ trong đó không xuất, không đánh dấu sổ
    if canh_dl:
        print(f'   ⚠ {canh_dl}')
    da_lam_bo, da_lam_tt = {}, []             # {mã hồ sơ: [dòng Biểu 1]} không xuất; [(ID, V_W, mã Biểu 1, dòng)] tờ/thửa trùng dưới mã khác
    pham_vi = 'tat-ca' if args.ke_ca_da_ban_giao else 'sua-sau-ban-giao' if args.chi_sua_sau_ban_giao else 'chua-ban-giao'
    # sổ bàn giao (14/11/2026); --chi-cap-nhat-so không lọc. Kho Drive: bộ chạy đã kéo sổ về vùng tạm (kho/ke_hoach keo_neu_co) nên
    # ban_giao.duong_dan() của gốc dữ liệu vùng tạm là bản trên kho — đọc như chế độ máy
    so_bg, so_bg_dong = {}, []
    if not args.chi_cap_nhat_so:
        try:
            so_bg_dong = ban_giao.doc(ban_giao.duong_dan())
            so_bg = ban_giao.theo_ma(so_bg_dong)
        except ValueError as e:
            if pham_vi != 'tat-ca':
                raise SystemExit(f'✗ {e} — hoặc chạy với --ke-ca-da-ban-giao (xuất cả hồ sơ đã bàn giao)') from None
            print(f'   ⚠ {e} — xuất cả hồ sơ đã bàn giao (--ke-ca-da-ban-giao), không xét hồ sơ sửa sau bàn giao')
    bg_bo, bg_sua, dau_hs = {}, {}, {}        # {mã: dòng sổ} không xuất lại / sửa sau bàn giao; {mã: dấu nội dung hiện tại}
    all_rows, removed, bo_qua, unreviewed, la, ra_soat_ds, n_json, n_rev, cac_stats = [], [], [], 0, [], [], 0, 0, []
    nguon_ho_so = []                          # --xuat-ho-so: (ho_so/ của phiên, manifest, [mã hồ sơ có dòng đạt chuẩn])
    for ma, td, stats, manifest in doc:
        thon = manifest.get('don_vi') or ma
        g = _ghep_don_vi(ma, manifest, lambda: _ghep_phien(ma, td['DOT'], args.ra_soat, f'[{thon}] ' if gom else ''))
        if dl is not None:
            g['rows'] = _loc_da_lam(g, dl, da_lam_bo, da_lam_tt)
        dau = ban_giao.dau_ho_so(g['reviewed'])
        dau_hs.update(dau)
        if so_bg or pham_vi == 'sua-sau-ban-giao':
            g['rows'] = _loc_ban_giao(g, so_bg, dau, pham_vi, bg_bo, bg_sua)
        if gom:
            print(f'   {thon} ({ma}): máy đọc {len(g["json_rows"])} dòng; bảng rà soát {len(g["reviewed"])} dòng → loại bỏ {len(g["removed"])}')
            for r in g['rows']:
                r['_thon'] = thon
        all_rows += g['rows']
        removed += g['removed']
        bo_qua += ([e for e in manifest['files'] if e['trang_thai'] != 'ok'] + g['removed'] + g.get('da_lam', [])
                   + g.get('ban_giao', []))   # DoiChieu "Bỏ qua / lỗi"
        unreviewed += g['unreviewed']
        if g['la']:
            la.append((f'[{thon}] ' if gom else '') + g['la'])
        ra_soat_ds.append(g['ra_soat'])
        n_json += len(g['json_rows'])
        n_rev += len(g['reviewed'])
        cac_stats.append(stats)
        dat = [r for r in g['rows'] if not r.get('_ly_do_chua_dat')]
        c_don = {}                            # hồ sơ đơn ĐKĐĐ: file xuất đặt tên theo C của TỪNG dòng (<C>-GCN.pdf / -GT.pdf, 05/11/2026)
        for r in dat:
            if don_dkdd.la_dong_ddk(r):
                c_don.setdefault(r['_ma_ho_so'], []).append(str(r.get('C') or ''))
        nguon_ho_so.append((td['HO_SO'], manifest, list(dict.fromkeys([r['_ma_ho_so'] for r in dat])), c_don))
    _bao_da_lam(dl, da_lam_bo, da_lam_tt)
    if bg_bo:
        theo_bc = {}
        for d in bg_bo.values():
            k = (d.get('ngay') or '', Path(d.get('bao_cao') or '').name)
            theo_bc[k] = theo_bc.get(k, 0) + 1
        print(f'   • {len(bg_bo)} hồ sơ đã bàn giao — không xuất lại (liệt kê ở DoiChieu; xuất cả: --ke-ca-da-ban-giao):')
        chi_tiet([f'{n} hồ sơ bàn giao ngày {_ngay_vn(ngay)} — {bc}' for (ngay, bc), n in sorted(theo_bc.items())])
    if bg_sua:
        print(f'   ⚠ {len(bg_sua)} hồ sơ đã bàn giao bị sửa sau đó trong bảng rà soát'
              + (' — xuất bản bổ sung: --chi-sua-sau-ban-giao (giao diện: Phạm vi "Chỉ hồ sơ sửa sau bàn giao")' if pham_vi != 'sua-sau-ban-giao'
                 else '') + ':')
        chi_tiet([f'{m} (bàn giao {_ngay_vn(d.get("ngay"))})' for m, d in sorted(bg_sua.items())])
    if not all_rows and not args.chi_cap_nhat_so:
        if pham_vi == 'sua-sau-ban-giao':
            raise SystemExit('✗ Không có hồ sơ đã bàn giao nào bị sửa sau lần bàn giao — không có gì cho bản bổ sung')
        if bg_bo:
            raise SystemExit(f'✗ Không còn hồ sơ nào chưa bàn giao để xuất ({len(bg_bo)} hồ sơ đã bàn giao). Rà soát / OCR thêm rồi xuất lại; '
                             'xuất lại cả hồ sơ đã bàn giao: --ke-ca-da-ban-giao (giao diện: Phạm vi "Tất cả")')
    rows, chua_dat = _tach_va_dem(all_rows, n_json, n_rev, len(removed), unreviewed)
    thieu = _thieu_cot(chua_dat)
    la = ' · '.join(la)
    if args.chi_cap_nhat_so:
        _bao_trang_thai_la(la)
        chi_cap_nhat_so(rows, all_rows, config.BAO_CAO_OCR_DIR / 'log' if gom else doc[0][1]['LOG'], ', '.join(cac_phien))
        return
    if chua_dat and not args.tach_chua_dat:
        noi = ra_soat_ds[0].name if not gom else 'bảng rà soát của ' + ', '.join(dict.fromkeys([r['_thon'] for r in chua_dat]))
        raise SystemExit(f'✗ Còn {len(chua_dat)} dòng chưa đạt chuẩn trong {noi} (chưa kiểm {unreviewed}, thiếu C/D/I/J {thieu}). '
                         + (f'Trạng thái rà soát không hợp lệ: {la} — chỉ nhận {" / ".join(review.STATUSES)}, chọn lại trong ô. '
                            if la else '')
                         + 'Đối chiếu ảnh, điền đủ C/D/I/J và đặt Đã kiểm / Loại bỏ; hoặc chạy với --tach-chua-dat để xuất dòng đạt chuẩn, '
                         'dòng chưa đạt sang sheet "Chưa đạt chuẩn".')
    _bao_trang_thai_la(la)
    stats = _cong_stats(cac_stats) if gom else cac_stats[0]
    stats['bo_qua'] = bo_qua
    if gom:                                   # báo cáo gom: thôn của từng dòng đứng đầu cột ghi chú DoiChieu / lý do Chưa đạt chuẩn
        for r in all_rows:
            r['_issues'] = [f'Thôn: {r["_thon"]}'] + list(r.get('_issues', []))
    stats['dong_co_van_de'] = sum(1 for r in rows if r.get('_issues'))

    if gom:
        nhan_phien = ', '.join(cac_phien)
        out_dir = Path(args.out_dir) if args.out_dir else config.thu_muc_ngay(config.BAO_CAO_OCR_DIR)   # mỗi ngày một thư mục
        log_dir = config.BAO_CAO_OCR_DIR / 'log'
        ten = config.chuan_hoa_ten(config.DIA_BAN.split('/')[-1])         # tên thư mục xã
    else:
        nhan_phien, (_, td, _, manifest) = cac_phien[0], doc[0]
        out_dir = Path(args.out_dir) if args.out_dir else td['BAO_CAO']
        log_dir = td['LOG']
        ten = config.chuan_hoa_ten(manifest.get('don_vi') or '')          # phiên OCR theo đơn vị: tên đơn vị trong tên báo cáo
    if all(str(m.get('loai') or '').upper() == don_dkdd.LOAI_HO_SO for *_, m in doc):   # phiên đơn ĐKĐĐ: thêm "ddk" (05/11/2026)
        ten = f'{ten}_ddk' if ten else 'ddk'
    # đợt bàn giao (14/11/2026): đã có N báo cáo bàn giao của các phiên này → báo cáo mới là đợt N + 1 (_dot2…); bản bổ sung → _bo_sung
    if pham_vi == 'sua-sau-ban-giao':
        ten = f'{ten}_bo_sung' if ten else 'bo_sung'
    elif pham_vi == 'chua-ban-giao' and (n_dot := len({d['bao_cao'] for d in so_bg_dong if d.get('phien') in cac_phien})):
        ten = f'{ten}_dot{n_dot + 1}' if ten else f'dot{n_dot + 1}'
    out_path = out_dir / f'BaoCao_ThuThap_OCR_{ten + "_" if ten else ""}{datetime.now().strftime("%d-%m-%Y_%Hh%M")}.xlsx'
    print(f'\n[3] Ghi báo cáo: {out_path}')
    out_path, extra = excel_report.write_report(template, rows, out_path, nhan_phien, stats, chua_dat)
    print(f'   ✓ {excel_report.SHEET_DATA} {extra["dong"]} dòng ({extra["du_CDIJ"]} hoàn chỉnh; {extra["can_bo_sung"]} cần bổ sung, tô vàng)'
          + (f'; Chưa đạt chuẩn {extra["chua_dat"]} (sheet riêng)' if chua_dat else ''))

    print('\n[4] Tính lại công thức trên bản sao (LibreOffice) và kiểm...')
    check = excel_report.recalc_check(out_path, len(rows), log_dir)
    for k in check['kiem']:
        print(f'   - {k}')
    for e in check['loi']:
        print(f'   ✗ {e}')

    so = _cap_nhat_so(rows, args.khong_cap_nhat_so)
    thu_muc_ho_so, xuat_hs = _xuat_ho_so(args.xuat_ho_so, nguon_ho_so, out_path) if args.xuat_ho_so else (None, None)
    tep_tb, thong_bao = thong_bao_kq.xuat(rows, out_path, ngay_tb, args.tb_so_dau) if args.thong_bao else (None, None)

    result = {'batch_id': nhan_phien, 'bao_cao': str(out_path), 'mau': str(template),
              'ra_soat': [str(x) for x in ra_soat_ds] if gom else str(ra_soat_ds[0]),
              'thoi_gian': datetime.now().isoformat(timespec='seconds'),
              'thong_ke': {k: v for k, v in stats.items() if k != 'bo_qua'}, 'dong': extra['dong'], 'du_CDIJ': extra['du_CDIJ'],
              'can_bo_sung': extra['can_bo_sung'], 'loai_bo_khi_ra_soat': len(removed), 'chua_kiem': unreviewed,
              'chua_dat_chuan': len(chua_dat), 'kiem_cong_thuc': check, 'cap_nhat_so': so}
    if xuat_hs:
        result['xuat_ho_so'] = xuat_hs
    if thong_bao:
        result['thong_bao'] = thong_bao
    # hồ sơ có dòng trong BIEU 01 + dấu nội dung lúc xuất (14/11/2026): "Đánh dấu đã bàn giao" chép vào sổ bàn giao (ban_giao.py)
    thon_cua = {ma: m.get('don_vi') or '' for ma, _, _, m in doc}
    ho_so_bc = {}
    for r in rows:
        h = ho_so_bc.setdefault(r['_ma_ho_so'], {'phien': r.get('_phien', ''), 'thon': r.get('_thon') or thon_cua.get(r.get('_phien'), ''),
                                                 'dong': 0, 'dau': dau_hs.get(r['_ma_ho_so'], '')})
        h['dong'] += 1
    result.update({'ho_so': ho_so_bc, 'pham_vi': pham_vi, 'da_ban_giao_bo': len(bg_bo), 'sua_sau_ban_giao': sorted(bg_sua)})
    if dl is not None:
        result['da_lam'] = {'file': dl.ten, 'khong_xuat': {m: [d['dong'] for d in ds] for m, ds in da_lam_bo.items()},
                            'to_thua_trung': [{'id': i, 'to_thua': k, 'ma': m, 'dong': dong} for i, k, m, dong in da_lam_tt]}
    if gom:
        result.update({'phien': cac_phien, 'thon_chua_xong': thon_chua})
    log_dir.mkdir(parents=True, exist_ok=True)
    kiem_path = log_dir / f'{out_path.stem}_kiem.json'          # mỗi báo cáo một file kiểm (cạnh <tên>_recalc_check.xlsx)
    with open(kiem_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1, default=str)

    print('\n' + '=' * 80)
    if check['dat']:
        print('✅ BÁO CÁO ĐẠT KIỂM CÔNG THỨC (vẫn cần mở Excel kiểm font/màu/dropdown và truy vết DoiChieu)')
    else:
        print(f'⚠ BÁO CÁO CHƯA ĐẠT NGHIỆM THU: xem lỗi ở trên và {"bao_cao_ocr" if gom else "dot/" + nhan_phien}/log/{kiem_path.name}')
    print(f'📁 {out_path}')
    if thu_muc_ho_so:
        print(f'📁 Hồ sơ GCN/GT: {thu_muc_ho_so} ({xuat_hs["file"]} file, {xuat_hs["ho_so"]} hồ sơ)')
    if tep_tb:
        print(f'📁 Thông báo kết quả: {tep_tb} ({thong_bao["ho_so"]} thông báo)')
    if gom:
        print(f'   Gom {len(cac_phien)} phiên: {nhan_phien}' + (f'; thôn chưa OCR xong (không có trong báo cáo): {", ".join(thon_chua)}'
                                                             if thon_chua else ''))
    print(f'   PDF hợp lệ {stats.get("pdf_hop_le")} / bỏ qua {stats.get("pdf_bo_qua")} / lỗi {stats.get("pdf_loi")}; hồ sơ {stats.get("ho_so")}; '
          f'dòng đạt chuẩn {extra["dong"]} (loại bỏ khi rà soát {len(removed)}); có ghi chú phải kiểm {stats["dong_co_van_de"]}')
    if chua_dat:
        print(f'   ⚠ {len(chua_dat)} dòng chưa đạt chuẩn (chưa kiểm {unreviewed}, thiếu C/D/I/J {thieu}) nằm ở sheet "Chưa đạt chuẩn", '
              f'KHÔNG có trong {excel_report.SHEET_DATA}: rà soát xong thì chạy lại Bước 5 để đưa vào báo cáo')
    print(f'   {len(ho_so_bc)} hồ sơ trong báo cáo' + (f' (đã bỏ {len(bg_bo)} hồ sơ đã bàn giao)' if bg_bo else '')
          + ' — mang đi bàn giao thì bấm "Đánh dấu đã bàn giao" ở Bước 5 trang Chạy bước OCR: lần xuất sau không có lại các hồ sơ này')
    print('=' * 80)


def _ghep_don_vi(ma, manifest, ghep):
    """ghep() (→ dict của ghep_bang) của phiên `ma` với thôn của phiên đang đặt, kèm '_phien' và '_xa_cu' của từng dòng."""
    cu = validate.dat_don_vi(manifest.get('don_vi'))      # quy đổi tờ theo xã cũ mặc định của thôn (An Đức → Đan Hội, 06/11/2026)
    try:
        g = ghep()
        for r in g['rows']:
            r['_phien'] = ma                  # sổ theo dõi: cột Phiên GCN/GT / Phiên ĐKĐĐ (cap_nhat_so)
            r['_xa_cu'] = (validate.chon_xa_cu(r.get('_dia_chi_goc') or r.get('X'))[0] or {}).get('ten', '')   # Ghi chú dòng thêm vào sổ
    finally:
        validate.dat_don_vi(cu)
    return g


def _ghep_phien(batch_id, batch_dir, ra_soat_arg, nhan=''):
    """Dòng máy đọc (ho_so/*.json) + bảng rà soát của MỘT phiên → merge_review, in cảnh báo của phiên (nhan: '[thôn] ' khi gom).
    → dict của ghep_bang."""
    from ocr import ingest

    def cac_hs():
        for p in ingest.tim_json_ho_so(batch_dir):
            with open(p, encoding='utf-8') as f:
                yield json.load(f)
    import kho
    if kho.tren_kho() and not (ra_soat_arg and Path(ra_soat_arg).exists()):
        ra_soat, reviewed = doc_ra_soat_kho(batch_id, ra_soat_arg)
        cac_bang, thu_muc_bang = ten_bang_kho(batch_id), None
    else:
        ra_soat = Path(ra_soat_arg) if ra_soat_arg else config.bang_ra_soat(batch_dir)
        if not ra_soat.exists():
            raise SystemExit(f'✗ {nhan}Không thấy bảng rà soát {ra_soat}; chạy 4_ocr_processor.py --chi-tao-ra-soat nếu cần')
        reviewed = review.read_review(ra_soat)
        cac_bang, thu_muc_bang = [p.name for p in batch_dir.glob('ra_soat_moi_*.xlsx')], batch_dir
    return ghep_bang(cac_hs(), ra_soat, reviewed, cac_bang, thu_muc_bang, nhan)


def ghep_bang(cac_hs, ra_soat, reviewed, cac_bang=(), thu_muc_bang=None, nhan=''):
    """Phần ghép của _ghep_phien, không đọc file: cac_hs (JSON hồ sơ) + reviewed (dòng bảng rà soát `ra_soat`) → merge_review, in cảnh
    báo. cac_bang / thu_muc_bang: các bảng khác của phiên (bang_tao_sau). → dict rows (chưa tách đạt / chưa đạt), removed, unreviewed,
    ra_soat, json_rows, reviewed, la (trạng thái lạ, chuỗi)."""
    json_rows, id_dau = [], {}
    for hs in cac_hs:
        if hs.get('id_dau'):                  # hồ sơ OCR lại vào cùng phiên (Bước 4 theo đơn vị): dòng của lần trước có số ID nhỏ hơn
            id_dau[hs['ma_ho_so']] = hs['id_dau']
        for n, r in enumerate(hs['rows'], 1):
            r.setdefault('_id', f"{hs['ma_ho_so']}#{n}")
            json_rows.append(_restore_dates(review.sach_sau(r)))      # JSON đợt cũ có thể còn ký tự điều khiển
    lech = {}
    all_rows, removed, unreviewed = merge_review(json_rows, reviewed, lech)
    moi_hon = bang_tao_sau(ra_soat.name, cac_bang)
    if moi_hon:
        print(f'   ⚠ {nhan}Phiên có bảng rà soát tạo sau bảng đang dùng ({", ".join(moi_hon[:3])}{" …" if len(moi_hon) > 3 else ""}): sau '
              f'--phan-tich-lai bảng {ra_soat.name} giữ giá trị máy đọc cũ — ô máy đọc mới khác bảng bị ghi "Người kiểm sửa" trong '
              f'DoiChieu. Dùng bảng mới: ô Bảng rà soát của Bước 5 trên giao diện, dòng lệnh --ra-soat '
              + (moi_hon[0] if thu_muc_bang is None else f'"{thu_muc_bang / moi_hon[0]}"')
              + (f' — {ra_soat.name} vừa tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng rà soát) thì nó mới hơn các bảng trên: bỏ qua dòng này'
                 if ra_soat.name == 'ra_soat' or config.la_bang_chinh(ra_soat.name) else ''))
    if lech['trung_id']:
        print(f'   ⚠ {nhan}Bảng rà soát có {len(lech["trung_id"])} ID dòng trùng: dòng sau coi là dòng thêm tay — dòng chép để thêm người '
              'thì xóa ô ID dòng của nó, dán trùng thì xóa dòng thừa (ID — số dòng — họ tên):')
        cung_id = {}
        for rec in reviewed:
            if rec['_id'] in lech['trung_id']:
                cung_id.setdefault(rec['_id'], []).append(rec)
        chi_tiet([f'{i} — {len(cung_id[i])} dòng — ' + ', '.join(dict.fromkeys([_fmt(x.get('H')) for x in cung_id[i]]))
                  for i in lech['trung_id']])
    cu_lai = [i for i in lech['mat_json'] if (m := re.fullmatch(r'(.+)#(\d+)', i)) and 0 < int(m[2]) < id_dau.get(m[1], 0)]
    mat = [i for i in lech['mat_json'] if i not in cu_lai]
    if cu_lai:                                # RV-4: Bước 4 giữ dòng cũ đã rà soát của hồ sơ OCR lại — có thể xuất trùng với dòng mới
        print(f'   ⚠ {nhan}{len(cu_lai)} dòng của lần OCR trước của hồ sơ đã OCR lại vẫn được xuất — dòng máy đọc mới của các hồ sơ đó '
              'cũng có trong bảng: đặt Loại bỏ cho dòng không dùng để không xuất trùng; dòng cũ không có tên file GCN/GT trong báo cáo:')
        chi_tiet(cu_lai)
    if mat:
        print(f'   ⚠ {nhan}{len(mat)} dòng có ID máy nhưng không thấy JSON hồ sơ — ho_so/ của phiên bị xóa / dời, hoặc hồ sơ lỗi khi '
              'OCR: báo cáo không có tên file GCN/GT và không ghi được cũ → mới cho các dòng này:')
        chi_tiet(mat)
    la = '; '.join(f'"{v}" ở {i}' for i, v in lech['trang_thai_la'][:5]) + ('…' if len(lech['trang_thai_la']) > 5 else '')
    return {'rows': all_rows, 'removed': removed, 'unreviewed': unreviewed, 'ra_soat': ra_soat, 'json_rows': json_rows,
            'reviewed': reviewed, 'la': la}


if __name__ == '__main__':
    main()
