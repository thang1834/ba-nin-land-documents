"""
Đơn đăng ký đất đai (ĐKĐĐ) chưa có GCN — OCR đơn đã ký + CCCD thành dòng BIEU 01 (người dùng chốt 05/11/2026).

Sheet CachNhap của mẫu BaoCao_ThuThap_OCR.xlsx: thửa chưa có GCN nhập cột C (Số phát hành) = CHUACOGIAY_<mã xã>_<tờ>_<thửa>
(ví dụ CHUACOGIAY_27625_23_67), phân loại AY = "Loại 5" (thửa loại E), tên file quét (công thức AX) <C>-GCN.pdf, <C>-GT.pdf — với hồ
sơ này "GCN" là đơn ĐKĐĐ đã ký (in từ 3 mẫu Word của Bước 3: đất ở, nông nghiệp 1 thửa, nông nghiệp nhiều thửa có bảng danh sách),
"GT" là CCCD. Mã hồ sơ = mã của thửa đầu có đủ tờ + thửa (ma_tu_don); mỗi thửa trên đơn một dòng, C riêng từng dòng.

Vai trò module:
  - ma_ho_so / la_ma_ddk / tach_ma / la_dong_ddk / ma_tam: quy ước mã.
  - loai_trang(text): trang là đơn ('DON') hay thẻ CCCD ('GT') theo nội dung — hồ sơ quét để trong một thư mục, tên file tùy ý.
  - parse_don_pages(pages): tách trường từ chữ in của đơn (nhãn của chính mẫu Word nên regex đáng tin; chữ viết tay chỉ ở thời điểm /
    thời hạn / nguồn gốc nếu Bước 3 để trống).
  - build_rows_don(...): dòng theo chữ cột BIEU 01 (H/I/J/K/L theo CCCD; đơn chỉ để đối chiếu tên + số; T/U = tờ/thửa trên đơn — đã là
    bản đồ địa chính hiện hành nên V/W trống; M = N = Cá nhân; D/E trống; AY Loại 5).
  - doi_chieu_so(rows, so_path): đối chiếu tờ-thửa + chủ với sổ theo dõi Bước 2 (cảnh báo, không chặn).
  - ghi_pdf_trang(trang, dich): tách trang đơn / trang CCCD thành "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" (pypdf).
"""

import re
import unicodedata
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.cell.cell import ERROR_CODES

import excel_io
import loi_rust
from ocr import dia_chi, validate
from ocr.extract import BACK_F, CARD_HEAD_F, fold, norm_name, parse_area

TIEN_TO = 'CHUACOGIAY'
LOAI_HO_SO = 'DDK'
PHAN_LOAI_AY = 'Loại 5'
MA_TAM_TIEN_TO = 'DDK_CHUA_RO_'
MA_RE = re.compile(rf'^{TIEN_TO}_(\d{{5}})_(\d{{1,5}}[a-zA-Z]?)_(\d{{1,5}}[a-zA-Z]?)(?:\s*\(\d+\))?$')
DON_F = re.compile(r'don\s*dang\s*ky\s*dat\s*dai|nguoi\s*su\s*dung\s*dat,?\s*nguoi\s*quan\s*ly\s*dat|danh\s*sach\s*cac\s*thua\s*dat'
                   r'|thua\s*dat\s*dang\s*ky|nguoi\s*ke\s*khai|giay\s*to\s*nhan\s*than')
REL_KHOP = 'Đơn ĐKĐĐ + CCCD cùng người'
REL_LECH = 'Đơn ĐKĐĐ và thẻ CCCD lệch tên / số'           # bắt đầu bằng "Đơn ĐKĐĐ và" → hàng xanh (review.muc_canh_bao)
REL_THIEU_GT = 'Đơn ĐKĐĐ, thiếu CCCD'
REL_THIEU_DON = 'Chỉ có CCCD, không có trang đơn ĐKĐĐ'


# ---------------------------------------------------------------- mã hồ sơ
def ma_ho_so(ma_xa, to, thua):
    """'07519', '23', '67' → 'CHUACOGIAY_07519_23_67' (cột C và mã hồ sơ; tên file <mã> - GCN.pdf / - GT.pdf)."""
    return f'{TIEN_TO}_{str(ma_xa).strip()}_{str(to).strip()}_{str(thua).strip()}'


def la_ma_ddk(s):
    """Mã CHUACOGIAY_<mã xã>_<tờ>_<thửa> (cho phép hậu tố " (2)" khi trùng tờ-thửa)."""
    return bool(MA_RE.match(str(s or '').strip()))


def tach_ma(s):
    """'CHUACOGIAY_07519_23_67' → ('07519', '23', '67'); không phải mã → None."""
    m = MA_RE.match(str(s or '').strip())
    return (m.group(1), m.group(2), m.group(3)) if m else None


def ma_tam(ten_thu_muc):
    """Mã hồ sơ tạm khi chưa đọc được tờ/thửa trên đơn: DDK_CHUA_RO_<tên thư mục quét> — người kiểm điền T/U ở trang Rà soát, C tự tính."""
    t = re.sub(r'[\\/:*?"<>|]', '', ' '.join(unicodedata.normalize('NFC', str(ten_thu_muc or '')).split())).strip()
    return MA_TAM_TIEN_TO + (t or 'khong_ten')


def la_dong_ddk(row):
    """Dòng rà soát / báo cáo thuộc hồ sơ đơn ĐKĐĐ: C bắt đầu CHUACOGIAY_, hoặc mã hồ sơ là mã CHUACOGIAY / mã tạm, hoặc '_loai_ho_so'."""
    if not isinstance(row, dict):
        return False
    if row.get('_loai_ho_so') == LOAI_HO_SO:
        return True
    c = str(row.get('C') or '').strip()
    ma = str(row.get('_ma_ho_so') or '').strip()
    return c.startswith(TIEN_TO + '_') or la_ma_ddk(ma) or ma.startswith(MA_TAM_TIEN_TO)


@loi_rust.choose('c_tu_to_thua')
def c_tu_to_thua(ma_xa, t, u):
    """C của dòng đơn tính lại từ T/U (người kiểm sửa tờ/thửa ở trang Rà soát → C đổi theo): T, U hợp lệ (validate.so_to_thua) và có
    mã xã → mã; thiếu một trong ba → ''."""
    t, u = validate.so_to_thua(t), validate.so_to_thua(u)
    return ma_ho_so(ma_xa, t, u) if ma_xa and t and u else ''


@loi_rust.choose('c_dong')
def c_dong(ma_xa, v, w, t, u):
    """C của dòng đơn (19/11/2026, người dùng: "CHUACOGIAY_MASA_SOTOBDDC_SOTHUABDĐC, lấy … ở cột V và W"): V, W (tờ / thửa bản đồ địa
    chính) hợp lệ cả hai → mã theo V/W; thiếu một trong hai → theo T/U như trước (người dùng chốt: "Lấy T / U thay")."""
    v, w = validate.so_to_thua(v), validate.so_to_thua(w)
    return c_tu_to_thua(ma_xa, v, w) if v and w else c_tu_to_thua(ma_xa, t, u)


def ma_tu_don(ma_xa, don):
    """Mã hồ sơ của một đơn (parse_don_pages): mã của thửa ĐẦU TIÊN có đủ tờ + thửa — bảng danh sách có thể bỏ trống ô Tờ ở vài hàng
    (đơn Chợ Sa 10/11/2026); không thửa nào đủ → '' (Bước 4 đặt mã tạm)."""
    return next((m for m in (c_tu_to_thua(ma_xa, t['so_to']['value'], t['so_thua']['value']) for t in don.get('thua') or []) if m), '')


# ---------------------------------------------------------------- nhận dạng trang
@loi_rust.choose('loai_trang')
def loai_trang(text):
    """'DON' (trang đơn ĐKĐĐ hoặc bảng danh sách thửa), 'GT' (thẻ căn cước / CMND), '' (không rõ: trang trắng, trang lỗi)."""
    f = fold(text or '')
    if DON_F.search(f):
        return 'DON'
    if CARD_HEAD_F.search(f) or BACK_F.search(f) or re.search(r'so\s*/\s*no\.?\s*:?\s*\d{9,12}|\bidvnm', f):
        return 'GT'
    return ''


# ---------------------------------------------------------------- tách trường
def _src(pr):
    return {'file': getattr(pr, 'file', ''), 'page': getattr(pr, 'page', 0), 'bbox': None, 'conf': None}


def _field(raw, value, pr, status=None):
    raw = ' '.join(str(raw or '').split())
    return {'raw': raw, 'value': value if value is not None else raw, 'src': _src(pr) if pr is not None else None,
            'status': status or ('doc_duoc' if raw else 'trong')}


def _tim(pages, pattern, nhom=1):
    """Tìm pattern (regex trên chữ đã bỏ dấu, fold giữ độ dài) trên các trang theo thứ tự → (nguyên văn nhóm, trang) hoặc ('', None)."""
    rx = re.compile(pattern, re.IGNORECASE)
    for pr in pages:
        m = rx.search(fold(pr.text or ''))
        if m:
            return pr.text[m.start(nhom):m.end(nhom)], pr
    return '', None


def _tim_nhieu(pages, pattern, nhoms):
    """Như _tim nhưng trả nhiều nhóm của cùng một match → ([nguyên văn…], trang)."""
    rx = re.compile(pattern, re.IGNORECASE)
    for pr in pages:
        m = rx.search(fold(pr.text or ''))
        if m:
            return [pr.text[m.start(g):m.end(g)] for g in nhoms], pr
    return ['' for _ in nhoms], None


def _sach(s):
    """Bỏ dấu chấm / chấm dòng kẻ ở cuối ("NGUYỄN VĂN A." / "..........")."""
    s = ' '.join(str(s or '').split())
    s = re.sub(r'[\s.·…_-]+$', '', s)
    return s.strip(' ,;:')


def _trong(s):
    """Giá trị in là dòng kẻ chấm / trống → ''."""
    t = _sach(s)
    return '' if not t or re.fullmatch(r'[.·…_\-\s]+', t) else t


def _so_viet_tay(raw, loai):
    """Số tờ / thửa viết tay ở mục 2a (đơn quét thật Cẩm Lý 06/11/2026): bỏ "[không đọc được]", chữ "Tờ" / "SĐ", dấu chấm dòng kẻ, rồi
    lấy các cụm số. loai 'to': người kê khai hay ghi cả tờ cũ lẫn tờ bản đồ địa chính ("56 232", "52. 228", "Tờ 56, 232") → lấy cụm
    CUỐI (tờ BĐĐC — tờ mới của Đan Hội cũ = tờ cũ + 176) kèm ghi chú; loai 'thua': đúng một cụm số mới nhận ("550 546" → trống, ghi chú).
    → (giá trị qua validate.so_to_thua, ghi chú | '')."""
    s = re.sub(r'\[[^\]]*\]', ' ', str(raw or ''))
    cum = re.findall(r'\d{1,5}[a-zA-Z]?(?![\w])', s)
    if not cum:
        return '', ''
    if len(cum) == 1:
        v = validate.so_to_thua(cum[0])
        if loai == 'to' and len(re.sub(r'\D', '', v)) >= 4:      # "6228", "8278": nhiều khả năng hai số viết liền (tờ cũ + tờ BĐĐC)
            return v, f'Số tờ {v} có {len(re.sub(r"\D", "", v))} chữ số: có thể là tờ cũ và tờ BĐĐC viết liền — đối chiếu ảnh, sửa T'
        return v, ''
    goc = ' '.join(_sach(s).strip(' .·…_-').split())
    if loai == 'to':
        return validate.so_to_thua(cum[-1]), f'Tờ bản đồ ghi nhiều số ("{goc}"): lấy {cum[-1]} (tờ BĐĐC), số trước là tờ cũ — đối chiếu ảnh'
    return '', f'Thửa đất số ghi nhiều số ("{goc}"): chưa rõ thửa nào — xem ảnh, điền U'


# Tên thường gọi người dân viết tay ở mục 2a → mã (đơn quét thật An Đức 06/11/2026: "Đất ở", "Đất ở Đất ở", "Lúa nước", "cây lâu năm").
# "Đất ở" trần → ONT vì đơn ở xã (nông thôn); ODT chỉ khi ghi rõ "đô thị".
TEN_LOAI_DAT = (
    (r'(?<![a-z])o\s*(?:tai\s*)?do\s*thi', 'ODT'),
    (r'dat\s*o(?![a-z])', 'ONT'),
    (r'cay\s*lau\s*nam', 'CLN'),
    (r'thuy\s*san', 'NTS'),
    (r'lua', 'LUC'),
)


@loi_rust.choose('ma_loai_dat_don')
def ma_loai_dat(raw):
    """'Đất ở (ONT)' / 'ONT' / 'LUC, từ…' → mã loại đất (chữ in hoa 2–4 ký tự, ưu tiên trong ngoặc); không có mã → tên thường gọi theo
    TEN_LOAI_DAT ("Đất ở" → ONT, "Lúa nước" → LUC…); không nhận ra → nguyên văn gọn ("[không đọc được]" → '')."""
    s = _trong(raw)
    m = re.search(r'\(([A-Z]{2,4})\)', s) or re.search(r'(?<![A-Za-z])([A-Z]{2,4})(?![A-Za-z])', s)
    if m:
        return m.group(1)
    low = fold(s)
    return next((ma for rx, ma in TEN_LOAI_DAT if re.search(rx, low)), '' if s == '[không đọc được]' else s)


_BANG_ONG = re.compile(r'^\s*\|?\s*(\d{1,3})\s*\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*)\|\s*([^|\n]*?)\s*\|?\s*$')
_BANG_PHANG = re.compile(r'^\s*(\d{1,3})\s+(\d{1,5}[a-zA-Z]?)\s+(\d{1,5}[a-zA-Z]?)\s+(.+?)\s+(\d[\d.,]*)\s+([A-Z]{2,4})(?![A-Za-z])\s*(.*)$')


def _hang_bang(pages):
    """Hàng của bảng DANH SÁCH CÁC THỬA ĐẤT (mẫu nhiều thửa; 8 cột STT | Thửa | Tờ | Địa chỉ | Diện tích | Mục đích | Thời hạn | Nguồn
    gốc): LLM chép bảng bằng " | " (_BANG_ONG); PDF có text layer in phẳng một dòng (_BANG_PHANG). Hàng cần số thửa; ô Tờ trống / không
    phải số vẫn giữ hàng (đơn Chợ Sa 10/11/2026 chỉ ghi thửa — T để trống, người kiểm tra bản đồ điền). → [(stt, thửa, tờ, địa chỉ, dt,
    mục đích, thời hạn, nguồn gốc, trang)]."""
    out = []
    for pr in pages:
        for ln in (pr.text or '').splitlines():
            m = _BANG_ONG.match(ln)
            if m:
                stt, thua, to, dc, dt, md, th, ng = (g.strip() for g in m.groups())
            else:
                m = _BANG_PHANG.match(ln)
                if not m:
                    continue
                stt, thua, to, dc, dt, md, con = (g.strip() for g in m.groups())
                th, ng = (con.split('|', 1) + [''])[:2] if '|' in con else (con, '')
            if not re.fullmatch(r'\d{1,5}[a-zA-Z]?', thua):
                continue                                  # hàng tiêu đề "(1) | (2)…", hàng "STT | Thửa", hàng trống
            out.append((stt, thua, to, dc, dt, md, th.strip(), ng.strip(), pr))
    return out


@loi_rust.choose('parse_don_pages')
def parse_don_pages(pages):
    """Trường của đơn ĐKĐĐ từ các trang đơn (PageRead có text). → dict:
    ho_ten, so_cccd, dia_chi_chu, dien_thoai, thoi_diem, so_luong_thua, ngay_ky (trường {'raw','value','src','status'}),
    thua: [{'so_thua','so_to','dia_chi','dien_tich','loai_dat','thoi_han','nguon_goc'}] (mỗi thửa một bộ trường),
    trang: số trang đơn đọc được, issues: []."""
    pages = [p for p in pages if getattr(p, 'status', 'ok') == 'ok' and (p.text or '').strip()]
    don = {'trang': len(pages), 'issues': [], 'thua': []}
    raw, pr = _tim(pages, r'ho\s*va\s*ten[^:\n]*:\s*([^\n]+)')
    m = re.search(r'\s*,?\s*nam\s*sinh\b', fold(raw), re.IGNORECASE)        # mẫu PL01 (16/11/2026): "<HỌ TÊN>, năm sinh: <năm>."
    raw = raw[:m.start()] if m else raw
    don['ho_ten'] = _field(_trong(raw), _trong(raw).upper(), pr)
    raw, pr = _tim(pages, r'(?:giay\s*to\s*nhan\s*than[^\n]*?)?\b(?:cccd|can\s*cuoc|cmnd)\s*[:\s]*(\d{9,12})')
    don['so_cccd'] = _field(raw, raw.strip(), pr)
    raw, pr = _tim(pages, r'(?:c\)\s*)?dia\s*chi\s*\(4\)\s*:\s*([^\n]+)')
    don['dia_chi_chu'] = _field(_trong(raw), _trong(raw), pr)
    raw, pr = _tim(pages, r'dien\s*thoai[^:\n]*:\s*([^\n]*?)\s*(?:hop\s*thu|$)')
    don['dien_thoai'] = _field(_trong(raw), _trong(raw), pr)
    raw, pr = _tim(pages, r'tong\s*so\s*thua\s*dat\s*:\s*(\d+)')
    don['so_luong_thua'] = _field(raw, int(raw) if raw.strip().isdigit() else None, pr)
    raws, pr = _tim_nhieu(pages, r'ngay\s*([^\n]{0,6}?)\s*thang\s*([^\n]{0,6}?)\s*nam\s*(\d{4}|[.…_]{2,})', (1, 2, 3))
    ky = [_trong(x) for x in raws]
    don['ngay_ky'] = _field('/'.join(x or '…' for x in ky) if pr else '', '/'.join(ky) if all(ky) else '', pr)

    # Một thửa (mẫu đất ở / nông nghiệp 1 thửa)
    # dấu ";" giữa hai mục chỉ có ở mẫu in của Bước 3; đơn quét thật là dòng kẻ chấm, "Tờ bản đồ" có khi thiếu chữ "số" (06/11/2026)
    raws, pr1 = _tim_nhieu(pages, r'thua\s*dat\s*so\s*:\s*([^\n]*?)\s*;?\s*to\s*ban\s*do(?:\s*so)?\s*:\s*([^\n]+)', (1, 2))
    raw_dc, pr_dc = _tim(pages, r'(?:b\)\s*)?dia\s*chi\s*\(5\)\s*:\s*([^\n]+)')
    raw_dt, pr_dt = _tim(pages, r'dien\s*tich\s*\(6\)\s*:\s*([\d.,]+)\s*m')
    raws_md, pr_md = _tim_nhieu(pages, r'muc\s*dich\s*\(7\)\s*:\s*([^\n]+?)\s*,?\s*tu\s*thoi\s*diem\s*:?\s*([^\n]*)', (1, 2))
    raw_th, pr_th = _tim(pages, r'thoi\s*han[^\n(]*\(8\)\s*:\s*([^\n]*)')
    raw_ng, pr_ng = _tim(pages, r'nguon\s*goc[^\n(]*\(9\)\s*:\s*([^\n]*)')
    don['thoi_diem'] = _field(_trong(raws_md[1]), _trong(raws_md[1]), pr_md)
    hang = _hang_bang(pages)
    if hang:
        for stt, thua, to, dc, dt, md, th, ng, p in hang:
            don['thua'].append({'so_thua': _field(thua, validate.so_to_thua(thua), p), 'so_to': _field(to, validate.so_to_thua(to), p),
                                'dia_chi': _field(dc, _trong(dc), p), 'dien_tich': _field(dt, parse_area(dt), p),
                                'loai_dat': _field(md, ma_loai_dat(md), p), 'thoi_han': _field(th, _trong(th), p),
                                'nguon_goc': _field(ng, _trong(ng), p)})
        n = don['so_luong_thua']['value']
        if n is not None and n != len(hang):
            don['issues'].append(f'Đơn ghi tổng số thửa {n} nhưng bảng danh sách đọc được {len(hang)} hàng: đối chiếu ảnh')
    elif pr1 is not None or raw_dt or raw_dc:
        thua_v, gc_thua = _so_viet_tay(raws[0], 'thua')
        to_v, gc_to = _so_viet_tay(raws[1], 'to')
        don['issues'] += [x for x in (gc_thua, gc_to) if x]
        don['thua'].append({'so_thua': _field(raws[0], thua_v, pr1),
                            'so_to': _field(raws[1], to_v, pr1),
                            'dia_chi': _field(_trong(raw_dc), _trong(raw_dc), pr_dc),
                            'dien_tich': _field(raw_dt, parse_area(raw_dt), pr_dt),
                            'loai_dat': _field(raws_md[0], ma_loai_dat(raws_md[0]), pr_md),
                            'thoi_han': _field(_trong(raw_th), _trong(raw_th), pr_th),
                            'nguon_goc': _field(_trong(raw_ng), _trong(raw_ng), pr_ng)})
    if not pages:
        don['issues'].append('Không có trang đơn ĐKĐĐ đọc được')
    elif not don['thua']:
        don['issues'].append('Không đọc được thửa / tờ nào trên đơn (mục 2 hoặc bảng danh sách thửa): xem ảnh, điền T/U')
    return don


# ---------------------------------------------------------------- dòng BIEU 01
def _chon_nguoi(don, persons):
    """Thẻ CCCD ứng với người kê khai: cùng số với đơn (bằng nhau hoặc số ngắn là hậu tố), không thì cùng tên / tên gần giống, không thì
    thẻ duy nhất. → (người | None, cách khớp)."""
    so = don['so_cccd']['value']
    ten = don['ho_ten']['value']
    for p in persons:
        s = str(p.get('so_dinh_danh') or '')
        if so and s and (s == so or (len(s) != len(so) and (s.endswith(so) or so.endswith(s)))):
            return p, 'số'
    for p in persons:
        if ten and norm_name(p['ho_ten']['value']) == norm_name(ten):
            return p, 'tên'
    for p in persons:
        if ten and validate._names_close(p['ho_ten']['value'], ten):
            return p, 'tên gần giống'
    if len(persons) == 1:
        return persons[0], 'thẻ duy nhất'
    return None, ''


def build_rows_don(ma, don, persons, orphans, files, ma_xa, so_trang=''):
    """→ (rows, issues) của một hồ sơ đơn ĐKĐĐ: mỗi thửa trên đơn một dòng theo chữ cột BIEU 01. don: parse_don_pages; persons / orphans:
    extract.merge_cards của trang CCCD; files {'GCN': [tên file đơn], 'GT': [tên file CCCD]}. Không đọc được tờ/thửa → C trống (mã tạm),
    người kiểm điền T/U rồi C tự tính (validate.ap_dung_dia_chi_bddc)."""
    issues = list(don.get('issues') or [])
    gcn_file, gt_file = ', '.join(files.get('GCN', [])), ', '.join(files.get('GT', []))
    p, cach = _chon_nguoi(don, persons)
    ten_don, so_don = don['ho_ten']['value'], don['so_cccd']['value']
    if not persons:
        issues.append('Không có thẻ CCCD đọc được trong hồ sơ: H/I/J/K/L theo đơn, xem ảnh')
    for o in orphans or []:
        issues.append('Thẻ CCCD không đọc được số định danh' + (f': {o.get("file", "")} trang {o.get("page", "")}' if isinstance(o, dict) else ''))
    rel = REL_KHOP if p is not None else (REL_THIEU_GT if don.get('trang') else REL_THIEU_DON)
    if p is not None:
        ten_gt, so_gt = p['ho_ten']['value'], str(p.get('so_dinh_danh') or '')
        if ten_don and ten_gt and norm_name(ten_don) != norm_name(ten_gt):
            issues.append(f'Tên trên đơn "{ten_don}" khác thẻ CCCD "{ten_gt}"' + (' (gần giống — OCR có thể sai một chữ)' if cach == 'tên gần giống' else '')
                          + ': H theo thẻ, xem ảnh')
            rel = REL_LECH
        if so_don and so_gt and so_don != so_gt and not (so_gt.endswith(so_don) or so_don.endswith(so_gt)):
            issues.append(f'Số CCCD trên đơn {so_don} khác thẻ {so_gt}: I theo thẻ, xem ảnh')
            rel = REL_LECH
        if cach == 'thẻ duy nhất' and (ten_don or so_don):
            issues.append('Thẻ CCCD không khớp tên / số trên đơn, hồ sơ chỉ có một thẻ nên vẫn ghép: xem ảnh')
            rel = REL_LECH
        khac = [x for x in persons if x is not p]
        if khac:
            issues.append('Hồ sơ có thêm thẻ CCCD không phải người kê khai (không lập dòng): '
                          + '; '.join(f'{x["ho_ten"]["value"]} ({x.get("so_dinh_danh") or "?"})' for x in khac))
    if not don.get('trang'):
        issues.append('Không có trang đơn ĐKĐĐ: C/T/U/X/Z/AA trống')
    h = (p['ho_ten']['value'] if p is not None and p['ho_ten']['value'] else ten_don)
    so_gt = str(p.get('so_dinh_danh') or '') if p is not None else ''
    i_ = so_gt if validate.la_cccd(so_gt) else (so_gt or so_don)
    j = p['ngay_sinh']['value'] if p is not None and isinstance(p['ngay_sinh']['value'], date) else ''
    k = p['gioi_tinh']['value'] if p is not None else ''
    l_ = (p['thuong_tru']['value'] if p is not None and p['thuong_tru']['value'] else don['dia_chi_chu']['value'])
    chung = []
    if p is not None and not p['ho_ten']['value'] and ten_don:
        chung.append('Thẻ CCCD không đọc được tên: H theo đơn')
    if not i_:
        chung.append('Không đọc được số CCCD trên thẻ lẫn trên đơn: điền I')
    elif not validate.la_cccd(i_):
        chung.append(f'Số định danh "{i_}" không phải CCCD 12 số: xem ảnh')
    if p is not None and not j:
        chung.append('Thẻ CCCD không đọc được ngày sinh: điền J')
    if p is not None and not k:
        chung.append('Thẻ CCCD không đọc được giới tính: điền K')
    if p is not None and not p['thuong_tru']['value']:
        chung.append('Thẻ CCCD không đọc được nơi thường trú: L theo địa chỉ trên đơn' if l_ else 'Không đọc được địa chỉ thường trú: điền L')
    if p is not None:
        chung += list(p.get('issues') or [])
    rows = []
    for thua in don.get('thua') or [None]:
        t = thua['so_to']['value'] if thua else ''
        u = thua['so_thua']['value'] if thua else ''
        r = {
            'B': ma_xa or '', 'C': c_tu_to_thua(ma_xa, t, u), 'D': '', 'E': '',
            'H': h, 'I': i_, 'J': j, 'K': k, 'L': l_, 'M': 'Cá nhân', 'N': 'Cá nhân',
            'O': '', 'P': '', 'Q': '', 'R': '',
            'T': t, 'U': u, 'V': '', 'W': '',
            'X': dia_chi.goc(thua['dia_chi']['value']) if thua else '',
            'Z': thua['loai_dat']['value'] if thua else '',
            'AA': thua['dien_tich']['value'] if thua and thua['dien_tich']['value'] is not None else '',
            'AB': thua['nguon_goc']['value'] if thua else '', 'AE': '', 'AF': '', 'AG': '', 'AJ': '', 'AK': '', 'AL': '',
            'AY': PHAN_LOAI_AY, 'AZ': '',
            '_loai_ho_so': LOAI_HO_SO, '_ma_ho_so': ma, '_file_gcn': gcn_file, '_file_gt': gt_file, '_rel': rel,
            '_so_trang': so_trang or f"{don.get('trang', 0)} / {files.get('_gt_pages', 0)}",
            '_thoi_han': thua['thoi_han']['value'] if thua else '',
            '_thoi_diem': don['thoi_diem']['value'],
            '_issues': list(chung), '_fields_src': {},
        }
        # 21/11/2026 (người dùng: đơn ĐKĐĐ mặc định nguồn gốc theo sổ hồng): đơn không ghi nguồn gốc → sổ hồng × loại đất; chữ đơn ghi /
        # người dùng gõ ở Nhập đơn giữ nguyên (Bước 5 chuẩn hóa chữ ngoài danh sách như dòng GCN)
        for z, ng in validate.CAP_NGUON_GOC:
            if r[z] and not str(r[ng] or '').strip():
                r[ng] = validate.nguon_goc(r[z], None, la_don=True)
        if p is not None:
            r['_fields_src']['H'] = p['ho_ten'].get('src')
        if thua:
            for kc, fld in (('T', thua['so_to']), ('U', thua['so_thua']), ('AA', thua['dien_tich']), ('Z', thua['loai_dat']), ('X', thua['dia_chi'])):
                r['_fields_src'][kc] = fld.get('src')
                if kc in ('T', 'U') and fld.get('raw') and not fld.get('value'):
                    r['_issues'].append(f'Cột {kc}: đơn ghi "{fld["raw"]}" (không phải số tờ/thửa): để trống')
            if u and not thua['so_to'].get('raw'):
                r['_issues'].append(f'Đơn bỏ trống tờ bản đồ của thửa {u}: tra bản đồ theo số thửa và địa chỉ thửa, điền T (C tự tính khi Lưu)')
            if not r['AA']:
                r['_issues'].append('Không đọc được diện tích trên đơn: điền AA')
            if not r['Z']:
                r['_issues'].append('Không đọc được mục đích sử dụng trên đơn: điền Z')
            elif r['Z'] not in validate.MA_LOAI_DAT_MAU:
                r['_issues'].append(f'Cột Z = {r["Z"]} không có trong danh sách chọn của mẫu ({", ".join(validate.MA_LOAI_DAT_MAU)}): xem lại')
            if not r['X']:
                r['_issues'].append('Không đọc được địa chỉ thửa trên đơn: điền X')
        if not r['C']:
            r['_issues'].append('Chưa có mã CHUACOGIAY (thiếu mã xã hoặc tờ/thửa): điền T/U, C tự tính khi Lưu')
        if rel != REL_KHOP:
            r['_issues'].append(rel)
        r['_issues'] += issues
        rows.append(r)
    return rows, issues


# ---------------------------------------------------------------- sổ theo dõi
_SO_CACHE = {}                    # (đường dẫn sổ, mtime, cỡ) → {(tờ, thửa): dòng sổ}; một lượt Bước 4 chỉ đọc sổ một lần


def _khoa_so(t, u):
    return (str(t or '').strip().lstrip('0'), str(u or '').strip().lstrip('0'))


_COT_SO = ('Số tờ bản đồ', 'Số thứ tự thửa đất', 'Chủ sử dụng xác minh', 'Số CCCD')     # các cột sổ mà doi_chieu_so dùng


def _chu_o(v):
    """Giá trị ô sổ → chuỗi như pandas read_excel(dtype=str).fillna('') trả trước đây: trống / ô lỗi → '', số nguyên dạng 12.0 → '12'."""
    if v is None or (isinstance(v, str) and v in ERROR_CODES):
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _doc_dong_so(so_path):
    """Các dòng của sheet THEO DÕI (dòng đầu là tiêu đề). Đọc nhanh thẳng XML (excel_io.row_nhanh), dạng ô lạ → iter_rows."""
    wb = openpyxl.load_workbook(so_path, read_only=True, data_only=True)
    try:
        ws = wb['THEO DÕI']
        dong = excel_io.row_nhanh(wb, ws)
        return dong if dong is not None else list(ws.iter_rows(values_only=True))
    finally:
        wb.close()


def _chi_muc_so(so_path):
    """{(tờ, thửa): {cột trong _COT_SO: chuỗi}} của sheet THEO DÕI; None khi không có sổ / đọc lỗi / thiếu cột tờ-thửa. Giữ theo (đường
    dẫn, mtime, cỡ file) — trước 11/11/2026 doi_chieu_so đọc lại cả sổ (~28 nghìn dòng, ~20 s) cho MỖI hồ sơ đơn: 360 đơn mất hơn 2 giờ
    chỉ để đọc sổ; sổ đổi (Bước 2, ghi nền) thì mtime đổi → đọc lại. Trang Nhập đơn gặp đúng ca đọc lại ở gần như mỗi lần Lưu vào hồ sơ
    (sổ được ghi nền 60 giây sau đơn trước), nên từ 12/11/2026 đọc bằng _doc_dong_so thay pandas và chỉ giữ các cột cần."""
    so_path = Path(so_path) if so_path else None
    if not so_path or not so_path.exists():
        return None
    st = so_path.stat()
    key = (str(so_path.resolve()), st.st_mtime_ns, st.st_size)
    if key in _SO_CACHE:
        return _SO_CACHE[key]
    try:
        dong = _doc_dong_so(so_path)
    except Exception:  # noqa: BLE001 — sổ hỏng / đang mở / mất sheet: bỏ qua đối chiếu (không giữ, lần sau đọc lại)
        return None
    td = [unicodedata.normalize('NFC', str(h)) for h in (dong[0] if dong else ())]
    if any(c not in td for c in _COT_SO[:2]):
        so = None
    else:
        vt = [(c, td.index(c)) for c in _COT_SO if c in td]
        so = {}
        for r in dong[1:]:
            s = {c: _chu_o(r[i]) if i < len(r) else '' for c, i in vt}
            so.setdefault(_khoa_so(s[_COT_SO[0]], s[_COT_SO[1]]), s)
    _SO_CACHE.clear()                                  # chỉ giữ bản mới nhất
    _SO_CACHE[key] = so
    return so


def doi_chieu_so(rows, so_path):
    """Đối chiếu dòng đơn với sổ theo dõi Bước 2 (THEO_DOI_GCN.xlsx, sheet THEO DÕI) theo tờ-thửa (T/U — tờ/thửa bản đồ địa chính):
    không có trong sổ → cảnh báo; có → so Chủ sử dụng xác minh (sổ cấu trúc cũ còn Số CCCD thì so cả số), khớp thì '_rel' thêm
    "khớp sổ theo dõi". Không có sổ / đọc lỗi → không làm gì. → số dòng khớp sổ."""
    so = _chi_muc_so(so_path)
    if so is None:
        return 0
    k = _khoa_so
    n = 0
    for r in rows:
        if not r.get('T') or not r.get('U'):
            continue
        s = so.get(k(r['T'], r['U']))
        if s is None:
            r['_issues'].append(f'Tờ {r["T"]} thửa {r["U"]} không có trong sổ theo dõi: kiểm tra tờ/thửa trên đơn')
            continue
        chu = ' '.join(str(s.get('Chủ sử dụng xác minh') or '').split())
        cccd = str(s.get('Số CCCD') or '').strip()
        lech = []
        if chu and r.get('H') and norm_name(chu) != norm_name(r['H']):
            lech.append(f'sổ ghi chủ "{chu}", hồ sơ đọc "{r["H"]}"')
        if cccd and r.get('I') and cccd != str(r['I']):
            lech.append(f'sổ ghi CCCD {cccd}, hồ sơ đọc {r["I"]}')
        if lech:
            r['_issues'].append(f'Tờ {r["T"]} thửa {r["U"]} lệch sổ theo dõi: ' + '; '.join(lech))
        else:
            r['_rel'] = f'{r.get("_rel") or ""} · khớp sổ theo dõi'.strip(' ·')
            n += 1
    return n


# ---------------------------------------------------------------- tách PDF
def ghi_pdf_trang(trang, dich):
    """Ghi các trang (danh sách (đường dẫn PDF nguồn, số trang 1-based)) thành một PDF ở dich (pypdf, không nén lại ảnh). → số trang."""
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    doc = {}
    for pdf, so in trang:
        pdf = Path(pdf)
        if pdf not in doc:
            doc[pdf] = PdfReader(str(pdf))
        w.add_page(doc[pdf].pages[so - 1])
    dich = Path(dich)
    dich.parent.mkdir(parents=True, exist_ok=True)
    with open(dich, 'wb') as f:
        w.write(f)
    return len(trang)
