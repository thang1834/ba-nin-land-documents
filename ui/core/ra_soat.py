"""
Logic thuần Python của trang Rà soát OCR (điều hướng dòng theo ID, nhãn dòng có mức cảnh báo, so sánh thay đổi, bố cục form,
khóa widget) — tách khỏi ui/views/3_ra_soat_ocr.py để test bằng pytest.
"""

import math
import html
import re
from collections import Counter
import unicodedata
from datetime import date, datetime
from pathlib import Path

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
from ocr import review, validate

MAU = {'do': '🔴', 'xanh': '🟢', 'vang': '🟡', '': '⚪'}

HUONG_DAN_NGAN = '''**Cách làm**: chọn **Hồ sơ** rồi **Dòng** (mỗi dòng = một người × một thửa, là một dòng báo cáo Bước 5) → đối chiếu
ảnh bên phải, sửa ô sai, đặt *Đã kiểm* (hoặc *Loại bỏ*) → **💾** Lưu / **→** Lưu và sang dòng kế. Chip vàng phía trên là vấn đề máy phát hiện (một hàng — bấm *▸ N vấn đề* xem hết). Kéo khe giữa form và ảnh để đổi độ rộng
(nhấp đúp khe: về như cũ). **Bấm vào một ô của form** → khung ảnh sang trang có giá trị đó và phóng tới chỗ ấy: **khung đỏ** đúng ô khi máy đã
tìm được chữ trên ảnh, **dải vàng** ước lượng theo văn bản máy đọc (có thể lệch vài dòng — ô viết tay, hồ sơ chưa tính tọa độ).

**Chấm màu**: 🔴 thiếu tài liệu / không đọc được · 🟢 GCN–thẻ không khớp hoặc chuyển quyền · 🟡 thiếu trường hay đọc mờ · ⚪ ổn.
👉 đầu nhãn ô **Hồ sơ** = hồ sơ đang xem. Ô 🟨 trong form là ô máy đọc không chắc.

**＋ Thêm dòng chép** (nút cuối form, rê chuột xem tên): thêm dòng mới chép đủ mọi ô đang hiện trên form, kể cả ô vừa gõ (cùng ảnh,
*Chưa kiểm*) rồi chuyển sang dòng đó để sửa — người thứ hai cùng thửa, thửa thứ hai cùng người. Ô **D** chọn ngày trên
lịch (gõ được `dd/mm/yyyy`, mọi năm). Ô **J** (ngày sinh) gõ hoặc dán tự do: ngày viết kiểu nào (`15/3/1965`, `15-03-1965`, `15031965`,
`1965-03-15`) cũng tự thành `15/03/1965` — dán thì đổi ngay, gõ thì đổi khi Lưu; chỉ có năm thì gõ năm (`1965`); chữ khác giữ nguyên như gõ
(Bước 5 tính là chưa đủ ngày, như năm trơn). **K** bấm Nam / Nữ; **Z**, **AE** chọn mã loại đất (mã hay dùng trong bảng lên đầu) hoặc gõ mã khác.
**T**/**U**/**V**/**W** một hàng; **Z**/**AA**/**AB** (loại đất, diện tích, nguồn gốc 1) một hàng, **AE**/**AF**/**AG** một hàng;
*Trạng thái*, *Ghi chú người kiểm* và ba nút 💾 → ＋ cùng hàng cuối form.

**Dòng đơn ĐKĐĐ** (hồ sơ chưa có GCN, phiên `ddk_<thôn>`): ảnh là **Đơn ĐKĐĐ** + **CCCD**; ô **C** khóa, tự thành
`CHUACOGIAY_<mã xã>_<tờ>_<thửa>` từ **T**/**U** khi Lưu (máy không đọc được tờ/thửa → điền T/U rồi Lưu); không có D, E, O–R; **AY** là *Loại 5*.

**🗑** (thùng rác, hàng nút bên phải): xóa hẳn dòng thừa (trùng) khỏi bảng → **Xóa dòng này**; bảng được sao lưu trước (trên kho: nội dung dòng vào tab
`_NHAT_KY`), trang tự đọc lại. Không xóa được dòng máy đọc cuối cùng của hồ sơ (lần OCR mới sau sẽ thêm lại cả hồ sơ) — đặt *Loại bỏ*.

| Phím (ngoài ảnh) | |
|---|---|
| `Ctrl+Enter` | Lưu |
| `Ctrl+Shift+Enter` | Lưu và sang dòng kế |

| Phím (bấm vào ảnh trước) | |
|---|---|
| `←` `→` / `PageUp` `PageDown` | Trang trước / sau |
| lăn chuột · `+` `−` | Phóng quanh con trỏ |
| kéo chuột | Di ảnh |
| `0` / `1` | Vừa khung / kích thước thật |
| `R` | Xoay 90° |
| `T` | Văn bản máy đọc của trang |
| `M` / nút ⤢ | Mở rộng khung phủ kín cửa sổ (bấm lại / `Esc` để thu) |
| `F` / `Esc` | Toàn màn hình / thoát |

**Bộ lọc** mặc định chỉ *Chưa kiểm*: lưu xong dòng rời danh sách, dòng kế trượt vào. **↻ Đọc lại** đọc lại bảng sau khi sửa bằng Excel;
ô đang gõ giữ nguyên tới khi bạn Lưu hoặc bấm ↻ Đọc lại (người khác sửa bảng không xóa).
Mọi thay đổi ghi vào `ra_soat.xlsx` (sao lưu ở `log/sao_luu_ra_soat/`); chế độ kho Drive: ghi thẳng lên Google Sheet — ô người khác
vừa sửa không bị đè mà báo trùng (kèm giá trị bạn vừa nhập; trạng thái chưa đổi tới khi lưu sạch), lịch sử ở tab `_NHAT_KY` và Lịch
sử phiên bản của Sheet.'''


def chi_so_dong(view, cur_id, vi_tri_cu=0):
    """Vị trí của dòng có _id == cur_id trong `view` (đã lọc). Dòng không còn trong view (vừa lưu xong và rời bộ lọc)
    thì giữ vị trí cũ, kẹp vào [0, len-1]: dòng kế tiếp đã trượt vào đúng chỗ đó nên không nhảy cách."""
    if not view:
        return 0
    for i, r in enumerate(view):
        if r['_id'] == cur_id:
            return i
    return min(max(int(vi_tri_cu or 0), 0), len(view) - 1)


def dong_ke_id(view, idx):
    """_id của dòng kế sau vị trí idx; None nếu là dòng cuối. Gọi TRƯỚC khi lưu (lưu xong view có thể đổi)."""
    return view[idx + 1]['_id'] if 0 <= idx + 1 < len(view) else None


def doc_ngay(s, nam=False):
    """Ô ngày (D, J) gõ / dán dạng chữ → date; trống → None. Nhận dd/mm/yyyy (dấu / - . hoặc khoảng trắng, ngày tháng một chữ số),
    ddmmyyyy, yyyy-mm-dd (kèm giờ "00:00:00" khi chép từ Excel), "ngày d tháng m năm yyyy"; mọi năm 1800–2100 (st.date_input cũ chỉ
    cho ±10 năm quanh giá trị). nam=True (ô J): nhận cả năm sinh trơn "1965" → chuỗi năm (GCN chỉ ghi năm sinh, chốt 03/11/2026).
    Sai → ValueError có câu báo. Các cách viết này phải khớp hàm chuan của DAN_NGAY_JS (dán vào ô J: đổi ngay trên trình duyệt)."""
    s = unicodedata.normalize('NFC', str(s or '')).strip()
    if not s:
        return None
    if nam and review.nam_sinh(s):
        return s
    if m := re.fullmatch(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?', s):
        y, mo, d = map(int, m.groups())
    elif m := (re.fullmatch(r'(\d{1,2})\s*[-/.\s]\s*(\d{1,2})\s*[-/.\s]\s*(\d{4})', s) or re.fullmatch(r'(\d{2})(\d{2})(\d{4})', s)
               or re.fullmatch(r'ng[àa]y\s*(\d{1,2})\s*th[áa]ng\s*(\d{1,2})\s*n[ăa]m\s*(\d{4})', s, re.IGNORECASE)):
        d, mo, y = map(int, m.groups())
    elif nam:
        raise ValueError(f'"{s}" không phải ngày đầy đủ dd/mm/yyyy hay năm sinh yyyy')
    else:
        raise ValueError(f'"{s}" không phải ngày đầy đủ dd/mm/yyyy')
    try:
        if not 1800 <= y <= 2100:
            raise ValueError
        return date(y, mo, d)
    except ValueError:
        raise ValueError(f'"{s}" không phải ngày có thật (dd/mm/yyyy)') from None


NGAY_MIN, NGAY_MAX = date(1800, 1, 1), date(2100, 12, 31)      # ô lịch D: mọi năm như doc_ngay (mặc định date_input chỉ ±10 năm)

# Ô J · Ngày sinh: ô chữ gõ / dán tự do (10/11/2026, người dùng yêu cầu "cho phép ngày sinh nhập bất kỳ, cho phép dán — khi dán tự định
# dạng"; từ 03/11 đến 09/11/2026 là ô lịch như D: không gõ được năm trơn, không dán được ngày viết kiểu khác)
COT_NGAY_SINH = 'J'


def ngay_sinh_tu_o(s, goc):
    """Ô J gõ / dán tự do → giá trị ghi bảng, không bao giờ báo lỗi: chữ như lúc hiện (gia_tri_widget) → goc (không đổi); trống → None;
    ngày đủ ở mọi cách viết doc_ngay nhận → date (form hiện lại dd/mm/yyyy); năm trơn → 'yyyy'; chữ khác → giữ nguyên như gõ (NFC) —
    Bước 5 tính J chưa đủ ngày như năm trơn."""
    s = unicodedata.normalize('NFC', str(s or '')).strip()
    if s == gia_tri_widget(COT_NGAY_SINH, goc):
        return goc
    try:
        return doc_ngay(s, nam=True)
    except ValueError:
        return s


# Dán vào ô J (10/11/2026): ngày ở cách viết khác (15-3-1965, 15.03.1965, 15031965, 1965-03-15, "ngày 15 tháng 3 năm 1965") đổi NGAY
# trên trình duyệt thành 15/03/1965 — form Streamlit chỉ gửi giá trị khi Lưu nên phải làm bằng JS: trang cha nghe 'paste' ở pha capture,
# ô có nhãn "J · …" trong khung form; ghép chữ dán vào chỗ con trỏ / vùng chọn, cả ô thành một ngày có thật thì thay giá trị (setter gốc
# của input + sự kiện 'input' để React của Streamlit nhận), không thì để trình duyệt dán như thường (ô nhận mọi chữ). Hàm chuan phải khớp
# doc_ngay. Không viết dấu nhỏ hơn liền chữ / số (DOMPurify gỡ cả thẻ script — test_ui_pages).
DAN_NGAY_JS = r"""<script>(function(){
 if(window.__gtddDanNgay) return; window.__gtddDanNgay=true;
 const hai=n=>(n>9?'':'0')+n;
 const chuan=s=>{s=(s||'').normalize('NFC').trim(); let m,d,mo,y;
   if(m=/^(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$/.exec(s)){y=+m[1];mo=+m[2];d=+m[3];}
   else if(m=/^(\d{1,2})\s*[-\/.\s]\s*(\d{1,2})\s*[-\/.\s]\s*(\d{4})$/.exec(s)||/^(\d{2})(\d{2})(\d{4})$/.exec(s)
     ||/^ng[àa]y\s*(\d{1,2})\s*th[áa]ng\s*(\d{1,2})\s*n[ăa]m\s*(\d{4})$/i.exec(s)){d=+m[1];mo=+m[2];y=+m[3];}
   else return null;
   const t=new Date(y,mo-1,d);
   return y>=1800&&2100>=y&&t.getFullYear()===y&&t.getMonth()===mo-1&&t.getDate()===d?hai(d)+'/'+hai(mo)+'/'+y:null;};
 window.__gtddChuanNgay=chuan;
 document.addEventListener('paste',e=>{const t=e.target;
   if(!t||t.tagName!=='INPUT'||!t.closest||!t.closest('[class*="st-key-rs_khung_form"]')) return;
   const el=t.closest('[data-testid=stElementContainer]'), lb=el&&el.querySelector('[data-testid=stWidgetLabel]');
   if(!lb||!/^J ·/.test(lb.textContent.trim())) return;
   const dan=(e.clipboardData||window.clipboardData).getData('text');
   const a=t.selectionStart==null?t.value.length:t.selectionStart, b=t.selectionEnd==null?a:t.selectionEnd;
   const kq=chuan(t.value.slice(0,a)+dan+t.value.slice(b)); if(!kq) return;
   e.preventDefault();
   Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(t,kq);
   t.dispatchEvent(new Event('input',{bubbles:true}));},true);
})();</script>"""


def ngay_cho_lich(v):
    """Giá trị ô D trong bảng → (date cho ô lịch | None, năm sinh trơn 'yyyy' | '', chữ cũ không đọc được thành ngày | ''). Ô lịch
    thay ô chữ dd/mm/yyyy từ 03/11/2026 (người dùng yêu cầu; ô J về ô chữ gõ tự do 10/11/2026 — ngay_sinh_tu_o); năm trơn và chữ OCR
    sai không hiện được trên lịch — giữ ở phần tử thứ hai / ba để Lưu không xóa âm thầm."""
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return (v, '', '') if NGAY_MIN <= v <= NGAY_MAX else (None, '', v.isoformat())
    if review.nam_sinh(v):
        return None, review.nam_sinh(v), ''
    s = unicodedata.normalize('NFC', str(v or '')).strip()
    if not s:
        return None, '', ''
    try:
        d = doc_ngay(s)
    except ValueError:
        return None, '', s
    return d, '', ''


def ngay_tu_lich(ngay, dau):
    """Giá trị ghi bảng của ô D từ ô lịch (`ngay`: date | None); `dau` = ngay_cho_lich(giá trị cũ). Chọn ngày → ngày. Lịch trống: giá
    trị cũ là năm trơn / chữ không đọc được (lịch không hiện được) → giữ nguyên; giá trị cũ là ngày (người kiểm xóa) → None."""
    _, nam_dau, chu_cu = dau
    return ngay if ngay is not None else (nam_dau or chu_cu or None)


def chuoi_dien_tich(v):
    """Giá trị ô diện tích (AA, AF) trong bảng → chữ trên ô: dấu chấm thập phân, không nhóm nghìn, bỏ số 0 thừa (95.0 → '95', 3.7606 →
    '3.7606'); chữ lạ (OCR) giữ nguyên. Ô chữ thay st.number_input từ 03/11/2026 — number_input hiện '3,8' theo ngôn ngữ trình duyệt."""
    if v in ('', None):
        return ''
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'{float(v):.10g}'
    return unicodedata.normalize('NFC', str(v)).strip()


def dien_tich_tu_o(s, goc):
    """Ô diện tích (AA / AF) → giá trị ghi bảng. Chữ như lúc hiện (chuoi_dien_tich(goc)) → goc (không đổi, kể cả chữ OCR lạ); trống →
    None. Phần thập phân bắt buộc dấu chấm (03/11/2026, người dùng yêu cầu): có dấu phẩy, không phải số hay số âm → ValueError có câu báo."""
    s = unicodedata.normalize('NFC', str(s or '')).strip()
    if s == chuoi_dien_tich(goc):
        return goc
    if not s:
        return None
    if ',' in s:
        raise ValueError(f'"{s}" — dùng dấu chấm . cho phần thập phân (ví dụ 12.5), không dùng dấu phẩy')
    try:
        x = float(s)
    except ValueError:
        raise ValueError(f'"{s}" không phải số (ví dụ 12.5)') from None
    if not math.isfinite(x) or x < 0:
        raise ValueError(f'"{s}" không phải diện tích (số từ 0 trở lên)')
    return x


def tinh_thay_doi(row, vals, status, note):
    """Dict thay đổi gửi review.update_review: chỉ cột khác giá trị đang có (None và '' coi như nhau; chuỗi so và ghi dạng NFC — dán
    chữ gõ dấu tổ hợp vào ô không thành "sửa"), kèm '_trang_thai' / '_ghi_chu' khi đổi."""
    def norm(v):
        return '' if v is None else unicodedata.normalize('NFC', v) if isinstance(v, str) else v
    changes = {c: norm(v) for c, v in vals.items() if norm(v) != norm(row.get(c))}
    if status != row['_trang_thai']:
        changes['_trang_thai'] = status
    if norm(note) != norm(row['_ghi_chu_kiem']):
        changes['_ghi_chu'] = norm(note)
    return changes


def hang_cho_canh_bao(row):
    """Adapter: dòng của read_review(full=True) có _issues là chuỗi ' | ' và không có _fields_src →
    dạng mà review.muc_canh_bao chấp nhận."""
    r = dict(row)
    iss = r.get('_issues') or []
    if isinstance(iss, str):
        iss = [s for s in iss.split(' | ') if s]
    r['_issues'] = iss
    r.setdefault('_fields_src', {})
    return r


def muc_canh_bao(row):
    return review.muc_canh_bao(hang_cho_canh_bao(row))


def nhan_dong(row):
    """'🔴 N 760153#1 — NGUYỄN VĂN TẬP — Chưa kiểm' cho selectbox Dòng."""
    return f'{MAU[muc_canh_bao(row)]} {row["_id"]} — {row.get("H") or "(chưa có tên)"} — {row["_trang_thai"]}'


def nhan_ho_so(ma, rows, dang_xem=False):
    """'🔴 DA 908762 — 2 dòng · 0/2 đã kiểm' cho selectbox Hồ sơ: chấm màu = mức cảnh báo nặng nhất trong các dòng. dang_xem:
    hồ sơ đang chọn thêm '👉 ' đầu nhãn — mở danh sách vẫn thấy mình đang ở hồ sơ nào; chọn hồ sơ khác thì dấu dời theo."""
    thu_tu = ['do', 'xanh', 'vang', '']
    muc = min((muc_canh_bao(r) for r in rows), key=thu_tu.index, default='')
    xong = sum(1 for r in rows if r['_trang_thai'] != review.STATUS_CHUA)
    return f'{"👉 " if dang_xem else ""}{MAU[muc]} {ma} — {len(rows)} dòng · {xong}/{len(rows)} đã kiểm'


def thanh_trang_thai(rows, so=None):
    """HTML thanh trạng thái đầu trang Rà soát (03/11/2026, người dùng yêu cầu — trước một dòng chữ xám "12 / 31 dòng · Đã kiểm …"):
    thanh tiến độ trên mọi dòng của bảng (xanh = Đã kiểm, xám = Loại bỏ — trạng thái lạ tính như Chưa kiểm), "Đã xong x/n · p %", số
    từng trạng thái. Số dòng đang lọc và dòng đang xem bỏ 04/11/2026 (người dùng yêu cầu; dòng đang xem đã có ở ô Dòng người–thửa).
    so (09/11/2026): câu trạng thái ghi sổ theo dõi nền (core/so_nen.cau_trang_thai) nối cuối thanh, cắt "…" khi hẹp (title đủ câu)."""
    n = len(rows)
    da = sum(r['_trang_thai'] == review.STATUS_DA for r in rows)
    loai = sum(r['_trang_thai'] == review.STATUS_LOAI for r in rows)
    chua, xong = n - da - loai, da + loai
    pt = round(100 * xong / n) if n else 0
    rong = (f'{100 * da / n:.1f}', f'{100 * loai / n:.1f}') if n else ('0', '0')
    ds = [f'<div class="rs-tt-thanh" title="Đã kiểm {da} · Loại bỏ {loai} · Chưa kiểm {chua}"><i class="da" style="width:{rong[0]}%"></i>'
          f'<i class="loai" style="width:{rong[1]}%"></i></div>',
          f'<b class="{"rs-tt-xong" if n and not chua else ""}">Đã xong {xong}/{n}</b><span class="rs-tt-pt">{pt} %</span>',
          f'<span class="rs-tt-so"><em class="da">✔ {da}</em> đã kiểm · <em class="loai">✖ {loai}</em> loại bỏ · '
          f'<em class="chua">○ {chua}</em> chưa kiểm</span>']
    if so:
        ds.append(f'<span class="rs-tt-so rs-tt-so-nen" title="{html.escape(so, quote=True)}">· {html.escape(so)}</span>')
    return '<div class="rs-tt">' + ''.join(ds) + '</div>'


def ly_do_khong_xoa(rows, row):
    """Vì sao nút 🗑 không xóa dòng `row` (None = xóa được). rows: mọi dòng của bảng (không lọc). Không xóa: dòng không có ID; dòng
    chờ '<Mã>#0' của hồ sơ lỗi khi OCR (Bước 4 tự đặt Loại bỏ khi OCR lại); dòng máy đọc '<Mã>#<n>' cuối cùng của hồ sơ — bảng không
    còn dòng máy đọc nào của hồ sơ thì lần OCR mới sau Bước 4 thêm lại mọi dòng từ JSON (4_ocr_processor can_them). Dòng thêm tay
    '<Mã>#tay<n>' xóa được."""
    _id, ma = row['_id'], row['_ma_ho_so']
    if not _id:
        return 'Dòng không có ID dòng — xóa bằng Excel.'
    if re.fullmatch(r'.+#0', _id):
        return f'{_id} là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ.'
    may = re.compile(r'.+#[1-9]\d*')
    if may.fullmatch(_id) and not any(may.fullmatch(r['_id'] or '') for r in rows if r['_ma_ho_so'] == ma and r['_id'] != _id):
        return (f'{_id} là dòng máy đọc cuối cùng của hồ sơ {ma}: xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay '
                'vì xóa.')
    return None


def dong_chep(row, rows=()):
    """Dòng mới cho nút ➕ Thêm dòng chép (trong form): chép đủ mọi ô dữ liệu của dòng (trang truyền giá trị đang có trên form), cùng Mã
    hồ sơ, File GCN / File GT (ảnh của hồ sơ — file_anh), trạng thái Chưa kiểm (người kiểm sửa Họ tên / CCCD… của người kia rồi đặt
    Đã kiểm), ghi chú nói chép từ dòng nào. Dạng new_rows của update_review / sua_ra_soat_sheets."""
    moi = {c: row.get(c, '') for c, _ in review.DATA_COLUMNS}
    f_gcn, f_gt = file_anh(row, rows)
    moi.update({'_ma_ho_so': row['_ma_ho_so'], '_file_gcn': f_gcn, '_file_gt': f_gt, '_trang_thai': review.STATUS_CHUA,
                '_ghi_chu': f'Chép từ dòng {row["_id"]}'})
    return moi


def id_tay_ke(rows, ma):
    """ID dòng tay kế tiếp của hồ sơ `ma`: '<ma>#tay<n lớn nhất + 1>' (như review.update_review / sua_ra_soat_sheets)."""
    so = [int(m[1]) for r in rows if (m := re.fullmatch(re.escape(ma) + r'#tay(\d+)', r['_id'] or ''))]
    return f'{ma}#tay{max(so, default=0) + 1}'


def file_anh(row, rows):
    """(File GCN, File GT) để hiện ảnh của dòng: dòng tay thêm trước 02/11/2026 không ghi hai cột này → lấy của dòng đầu tiên cùng
    hồ sơ có ghi, để người / thửa thêm tay vẫn thấy ảnh hồ sơ."""
    if row.get('_file_gcn') or row.get('_file_gt'):
        return row.get('_file_gcn', ''), row.get('_file_gt', '')
    for r in rows:
        if r.get('_ma_ho_so') == row.get('_ma_ho_so') and (r.get('_file_gcn') or r.get('_file_gt')):
            return r.get('_file_gcn', ''), r.get('_file_gt', '')
    return '', ''


# Phần đất của form (03/11/2026): Địa chỉ thửa đất (dài) rộng 2/3 hàng cạnh Phân loại thửa đất, rồi Loại đất – Diện tích – Nguồn gốc
# của mỗi loại đất một hàng ba ô (trước hai ô một hàng: Z | AA, AB | AE…, loại đất và diện tích của nó lệch hàng)
# Lần hai (người dùng yêu cầu): loại đất (mã 3 chữ cái) và diện tích (5–6 chữ số) chỉ rộng vừa nội dung — px cố định, ô nguồn gốc giãn
# hết phần còn lại ('stretch'; hàng có 'stretch' vẽ bằng st.container ngang thay vì st.columns tỉ lệ)
HANG_DAT = ((('X', 'AY'), (2, 1)), (('Z', 'AA', 'AB'), (100, 116, 'stretch')), (('AE', 'AF', 'AG'), (100, 116, 'stretch')),
            (('AJ', 'AK', 'AL'), (100, 116, 'stretch')))          # loại đất 3 (cachnhap 05/11/2026)


# Ô dữ liệu còn lại (03/11/2026, người dùng yêu cầu form đỡ phải cuộn — trước hai ô một hàng, 13 hàng cả form): ô ngắn ba ô một
# hàng, ô dài (họ tên, địa chỉ, tên người SD) 2/3 hàng cạnh một ô ngắn; số tờ / số thửa hai ô một hàng — T U · V W (04/11/2026, người
# dùng yêu cầu; trước bốn ô một hàng, nhãn dài chật) — cả form 11 hàng. Thứ tự hàng là thứ tự phím Tab.
# 05/11/2026 (cachnhap): thêm AZ (số CMND trên GCN) cạnh I / J; M về hàng L · M · N
HANG_NGUOI = ((('C', 'D', 'E'), (1, 1, 1)), (('H', 'K'), (2, 1)), (('I', 'J', 'AZ'), (1, 1, 1)), (('L', 'M', 'N'), (2, 1, 1)),
              (('O', 'P'), (2, 1)), (('Q', 'R'), (2, 1)), (('T', 'U'), (1, 1)), (('V', 'W'), (1, 1)))


HANG_NGUOI_DON = ((('C', 'H'), (1, 2)), (('I', 'J', 'K'), (1, 1, 1)), (('L',), (1,)), (('T', 'U'), (1, 1)), (('V', 'W'), (1, 1)))


def hang_form(ddk=False):
    """Bố cục ô dữ liệu của form Rà soát: [(các cột, độ rộng)] — HANG_NGUOI rồi phần đất HANG_DAT; đủ mọi cột của
    review.DATA_COLUMNS trừ cột '_…' (không có trên form), mỗi cột một lần. Độ rộng: tỉ lệ st.columns, hoặc px / 'stretch' khi hàng
    có 'stretch' (ô vừa nội dung + ô giãn). ddk (dòng đơn ĐKĐĐ chưa có GCN, 05/11/2026): không có D / E (ngày cấp, số vào sổ), M / N
    (luôn Cá nhân), O–R (người SD hiện tại), AZ — HANG_NGUOI_DON; C tự tính từ mã xã + T + U (ô khóa)."""
    return list((HANG_NGUOI_DON if ddk else HANG_NGUOI) + HANG_DAT)


def la_dong_don(row):
    """Dòng thuộc hồ sơ đơn ĐKĐĐ chưa có GCN (ocr/don_dkdd.la_dong_ddk)."""
    from ocr import don_dkdd
    return don_dkdd.la_dong_ddk(row)


def c_dong_don(vals, goc):
    """C của dòng đơn khi Lưu: mã xã của địa bàn + T + U đang có trên form (don_dkdd.c_tu_to_thua) — thiếu một trong ba → ''. Người kiểm
    sửa tờ / thửa thì C (và tên file xuất ở Bước 5) đổi theo."""
    from ocr import don_dkdd
    import config
    t = vals.get('T', goc.get('T'))
    u = vals.get('U', goc.get('U'))
    return don_dkdd.c_tu_to_thua(config.doc_ma_xa(), t, u)


# Ô Loại đất 1 / 2: ô chọn mã (phổ biến trước, người dùng chốt 02/11/2026), vẫn gõ được mã khác (st.selectbox accept_new_options)
# Ô chọn trạng thái rà soát cuối form (03/11/2026, người dùng yêu cầu đẹp hơn; ba ô đều nhau từ 04/11): biểu tượng Material trước chữ; màu khi chọn ở CSS
# của trang (xám / xanh / đỏ theo thứ tự review.STATUSES)
BIEU_TUONG_TT = {review.STATUS_CHUA: ':material/schedule:', review.STATUS_DA: ':material/check_circle:', review.STATUS_LOAI: ':material/block:'}


def nhan_trang_thai(s):
    """Nhãn một lựa chọn trạng thái trên form: ':material/check_circle: Đã kiểm' (giá trị radio vẫn là chữ trạng thái)."""
    return f'{BIEU_TUONG_TT[s]} {s}' if s in BIEU_TUONG_TT else s


COT_LOAI_DAT = ('Z', 'AE', 'AJ')
# Mã loại đất hay gặp (sau các mã đã dùng trong bảng — dem_loai_dat), rồi phần còn lại của danh sách ô Z trong mẫu báo cáo
LOAI_DAT_PHO_BIEN = ('ODT', 'ONT', 'LUK', 'LUC', 'RSX', 'CLN', 'NTS', 'BHK', 'DGT')


def dem_loai_dat(rows):
    """Số lần mỗi giá trị Loại đất (ô Z, AE, AJ — đã chuẩn chữ hoa) có trong bảng rà soát đang mở — mã hay chọn lên đầu danh sách chọn."""
    return Counter(v for r in rows for c in COT_LOAI_DAT if (v := chuan_loai_dat(r.get(c))))


def lua_chon_loai_dat(hien='', ma_khac=(), dem=None):
    """Danh sách chọn của ô Z / AE / AJ (Loại đất) trên form: '' (để trống); rồi giá trị hay dùng trong bảng (dem = dem_loai_dat(dòng): nhiều
    trước, bằng nhau theo thứ tự mã phổ biến rồi A–Z — 03/11/2026, người dùng yêu cầu mã hay chọn hiện lên trên); rồi mã phổ biến còn lại,
    mã khác của land-classification-codes.json (ma_khac, A–Z). Giá trị đang có ngoài danh sách (mã gõ tay, ghép 'ONT+CLN'…) đứng ngay sau
    ô trống để form hiện đúng."""
    goc = [*LOAI_DAT_PHO_BIEN, *sorted(set(ma_khac) - set(LOAI_DAT_PHO_BIEN))]
    vt = {m: i for i, m in enumerate(goc)}
    hay = sorted((m for m, n in (dem or {}).items() if m and n > 0), key=lambda m: (-dem[m], vt.get(m, len(goc)), m))
    ds = ['', *dict.fromkeys([*hay, *goc])]
    return ds if hien in ds else ['', hien, *ds[1:]]


# Ô chọn gõ được (07/11/2026, người dùng yêu cầu): R / M / N danh mục cố định; X (địa chỉ thửa) theo thôn của địa bàn + địa chỉ đang có
# trong bảng. Máy đọc có thể ghi chữ khác danh mục (R "Tặng cho", "Phân chia quyền sử dụng đất chung của hộ gia đình"): giá trị đang có
# ngoài danh sách đứng ngay sau ô trống như ô Loại đất, không bị đổi khi Lưu.
LUA_CHON_CO_DINH = {'R': ['Cho/ Tặng', 'Chuyển Nhượng', 'Thừa Kế'],
                    'M': ['Hộ gia đình', 'Vợ chồng', 'Đồng sử dụng', 'Cộng đồng dân cư', 'Tổ chức', 'Cá nhân'],
                    'N': ['Cá nhân', 'Chủ hộ', 'Chồng', 'Vợ', 'Người đại diện', 'Thành viên'],
                    # Nguồn gốc 1/2/3: sổ đỏ / sổ hồng × đất ở (có thu tiền) / loại khác (không thu tiền) — đúng chữ Bước 5 ghi
                    **{c: list(validate.NGUON_GOC_MAU.values()) for c in ('AB', 'AG', 'AL')}}
COT_CHON = ('X', *LUA_CHON_CO_DINH)


def dia_chi_thon():
    """Địa chỉ 2 cấp của từng thôn trong thon.json của địa bàn: "Thôn <thôn>, <xã mới>, <tỉnh mới>" theo config.DIA_CHI_2_CAP (Cẩm Lý:
    "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"); địa bàn không có cấu hình → tên có dấu của địa bàn (config.ten_co_dau). Lỗi → []."""
    cfg = paths.config
    try:
        thon = list(cfg.doc_thon())
        c = cfg.DIA_CHI_2_CAP.get(cfg.DIA_BAN) or {}
        xa, tinh = (c.get('xa_moi'), c.get('tinh_moi')) if c else cfg.ten_co_dau(cfg.DIA_BAN)[::-1]
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn, thiếu thon.json
        return []
    return [f'Thôn {t}, {xa}, {tinh}' for t in thon if t]


def lua_chon_dia_chi(rows):
    """Danh sách gợi ý ô X: địa chỉ đã có trong bảng (nhiều trước, bằng nhau A–Z) rồi địa chỉ theo thôn (dia_chi_thon) chưa có."""
    dem = Counter(str(r.get('X') or '').strip() for r in rows)
    hay = sorted((x for x, n in dem.items() if x), key=lambda x: (-dem[x], x))
    return list(dict.fromkeys([*hay, *dia_chi_thon()]))


def lua_chon(cot, hien='', goi_y_x=()):
    """Lựa chọn của ô chọn gõ được theo cột (COT_CHON): '' (để trống), giá trị đang có nếu ngoài danh sách, rồi danh sách của cột
    (X: goi_y_x = lua_chon_dia_chi(rows); R / M / N: LUA_CHON_CO_DINH)."""
    ds = ['', *dict.fromkeys(goi_y_x if cot == 'X' else LUA_CHON_CO_DINH[cot])]
    return ds if hien in ds else ['', hien, *ds[1:]]


def ma_loai_dat_mau():
    """Mọi mã loại đất (3 chữ) của data/templates/reference/land-classification-codes.json; file thiếu / hỏng → () (ô vẫn có mã
    phổ biến và gõ được mã khác)."""
    import json

    import config
    from ban_do import nhan
    try:
        return tuple(sorted(nhan.ma_loai_dat_tu_json(json.loads(Path(config.LAND_CODES_JSON).read_text(encoding='utf-8')))))
    except (OSError, ValueError):
        return ()


# Ô K · Giới tính (03/11/2026, người dùng yêu cầu): radio Nam / Nữ thay ô chữ
COT_GIOI_TINH = 'K'
GIOI_TINH = ('Nam', 'Nữ')          # danh sách ô K của mẫu báo cáo (sheet TrangThaiXacThucSoGiayTo)


def vi_tri_gioi_tinh(v):
    """Vị trí trong GIOI_TINH của giá trị đang có (nhận cả 'nam', ' NỮ ', 'Nu' gõ tay / máy đọc); trống hay giá trị khác → None: radio
    chưa chọn — trang giữ nguyên giá trị cũ khi người kiểm không chọn (không xóa giá trị lạ lúc Lưu)."""
    return {'nam': 0, 'nữ': 1, 'nu': 1}.get(unicodedata.normalize('NFC', str(v or '')).strip().lower())


def chuan_loai_dat(v):
    """Giá trị ô chọn Loại đất → chuỗi ghi bảng: chưa chọn (None) → ''; mã gõ tay viết thường ('odt') → chữ hoa; chữ khác giữ nguyên."""
    s = str(v or '').strip()
    return s.upper() if re.fullmatch(r'[A-Za-z]{2,4}', s) else s


# Bố cục hai cột form | khung ảnh phía trình duyệt (03/11/2026, người dùng yêu cầu), chạy bằng st.html(unsafe_allow_javascript=True) —
# chạy lại mỗi lần vẽ (áp lại lựa chọn đã nhớ), cài nghe sự kiện một lần cho cửa sổ:
# - kéo khe giữa hai cột đổi độ rộng cột form (25–70 %, biến CSS --rs-trai mà CSS của trang dùng làm flex-basis), nhớ localStorage; nhấp
#   đúp khe → về mặc định. Lúc kéo tắt chuột của iframe (khung ảnh nuốt pointermove) và chọn chữ; thả thì phát resize để ảnh vừa lại;
# - nút ⇄ (key rs_doi_ben) đổi bên form / khung ảnh: lớp html.rs-doi (CSS row-reverse), nhớ localStorage. Chặn cú bấm ở pha capture của
#   document trước React nên Streamlit không chạy lại trang (khung ảnh không nạp lại).
BO_CUC_JS = """<script>(function(){
 const K='gtdd_rs_trai', KD='gtdd_rs_doi', R=document.documentElement;
 const dat=p=>{if(p) R.style.setProperty('--rs-trai',p+'%'); else R.style.removeProperty('--rs-trai');};
 try{const p=parseFloat(localStorage.getItem(K)); if(p>=25&&p<=70) dat(p); R.classList.toggle('rs-doi',localStorage.getItem(KD)==='1');}
 catch(e){}
 if(window.__gtddBoCuc) return; window.__gtddBoCuc=true;
 const khoi=t=>t&&t.matches&&t.matches('[data-testid=stHorizontalBlock]')
   &&t.querySelector(':scope > [data-testid=stColumn] [class*="st-key-rs_khung_form"]')?t:null;
 document.addEventListener('pointerdown',e=>{const k=khoi(e.target); if(!k||e.button!==0) return; e.preventDefault();
   const b=k.getBoundingClientRect(), doi=R.classList.contains('rs-doi'); R.classList.add('rs-keo');
   const di=ev=>dat(Math.min(70,Math.max(25,((doi?b.right-ev.clientX:ev.clientX-b.left)-8)/b.width*100)).toFixed(1));
   const tha=()=>{R.classList.remove('rs-keo'); document.removeEventListener('pointermove',di); document.removeEventListener('pointerup',tha);
     try{const v=parseFloat(R.style.getPropertyValue('--rs-trai')); if(v) localStorage.setItem(K,v);}catch(e){}
     window.dispatchEvent(new Event('resize'));};
   document.addEventListener('pointermove',di); document.addEventListener('pointerup',tha);},true);
 document.addEventListener('dblclick',e=>{if(!khoi(e.target)) return; dat(null); try{localStorage.removeItem(K)}catch(e){}
   window.dispatchEvent(new Event('resize'));},true);
 document.addEventListener('click',e=>{if(!(e.target.closest&&e.target.closest('.st-key-rs_doi_ben button'))) return;
   e.preventDefault(); e.stopPropagation(); const d=!R.classList.contains('rs-doi'); R.classList.toggle('rs-doi',d);
   try{localStorage.setItem(KD,d?'1':'0')}catch(e){}},true);
})();</script>"""

# Bấm vào ô của form → khung ảnh hiện vị trí tương ứng (08/11/2026, người dùng yêu cầu). Trang cha nghe focusin / click trong khung form,
# đọc chữ cột ở đầu nhãn ô ("H · Họ và tên") rồi gọi hàm __gtddO(cột) mà khung ảnh (iframe cùng origin, image_viewer.JS) đặt lên
# window của nó — không chạy lại trang. Cài nghe sự kiện một lần cho cửa sổ; khung ảnh dựng lại theo dòng nên tìm iframe mỗi lần.
TIEU_DIEM_JS = """<script>(function(){
 if(window.__gtddTieuDiem) return; window.__gtddTieuDiem=true;
 const o=e=>{const t=e.target; if(!t||!t.closest||!t.closest('[class*="st-key-rs_khung_form"]')) return;
   const el=t.closest('[data-testid=stElementContainer]'), lb=el&&el.querySelector('[data-testid=stWidgetLabel]');
   const m=lb&&/^([A-Z]{1,2}) ·/.exec(lb.textContent.trim()); if(!m) return;
   document.querySelectorAll('iframe').forEach(f=>{try{const w=f.contentWindow; if(w&&w.__gtddO) w.__gtddO(m[1]);}catch(x){}});};
 document.addEventListener('focusin',o,true); document.addEventListener('click',o,true);
})();</script>"""

# ---------- vị trí ô trên ảnh trang (08/11/2026) ----------
# OCR bằng LLM không trả tọa độ; ho_so/<mã>.json chỉ ghi file + trang đã đọc mỗi ô (_fields_src → images.ho_so_nguon_o). Vị trí dọc
# ƯỚC LƯỢNG theo thứ tự dòng trong văn bản OCR của trang (model chép từ trên xuống: dòng thứ i trong n dòng ≈ i/n chiều cao trang;
# trang GCN chỉnh theo bố cục — _y_uoc_luong) nên khung ảnh phóng vào một dải gần đúng, không phải ô chính xác. Dòng chọn = dòng có giá trị ô (điểm 2) + từ khóa của cột (điểm 1);
# trang ưu tiên: trang đã đọc ô (_fields_src), rồi GCN trước GT (K giới tính: GT trước — GCN không ghi).
NEO_O = {'C': ('so phat hanh', 'seri'), 'D': ('ngay', 'thang'), 'E': ('so vao so',), 'H': ('ong ', 'ba ', 'ho va ten', 'nguoi su dung dat'),
         'I': ('cccd', 'cmnd', 'dinh danh', 'so / no', 'can cuoc'), 'J': ('ngay sinh', 'sinh nam', 'nam sinh'), 'K': ('gioi tinh',),
         'L': ('thuong tru', 'dia chi'), 'M': ('nguoi su dung dat',), 'N': ('nguoi su dung dat',),
         'O': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'), 'P': ('bien dong', 'cccd', 'cmnd'), 'Q': ('bien dong', 'dia chi'),
         'R': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'), 'T': ('to ban do',), 'V': ('to ban do',), 'U': ('thua dat so', 'thua so'),
         'W': ('thua dat so', 'thua so'), 'X': ('dia chi thua', 'dia chi'), 'Z': ('loai dat', 'muc dich'), 'AE': ('loai dat', 'muc dich'),
         'AJ': ('loai dat', 'muc dich'), 'AA': ('dien tich',), 'AF': ('dien tich',), 'AK': ('dien tich',), 'AB': ('nguon goc',),
         'AG': ('nguon goc',), 'AL': ('nguon goc',), 'AZ': ('cmnd', 'cccd')}
TEN_LOAI_DAT = {'ONT': 'o tai nong thon', 'ODT': 'o tai do thi', 'CLN': 'cay lau nam', 'LUC': 'trong lua', 'LUK': 'trong lua',
                'BHK': 'hang nam', 'NTS': 'thuy san', 'RSX': 'rung san xuat', 'DGT': 'giao thong'}
UU_TIEN_GT = {'K'}


def _gon(s):
    """Bỏ dấu (đ → d), chữ thường, gọn khoảng trắng — để so giá trị ô với dòng văn bản OCR."""
    s = unicodedata.normalize('NFD', str(s or '')).replace('đ', 'd').replace('Đ', 'D')
    return re.sub(r'\s+', ' ', ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()).strip()


def _ngay_o(v):
    """(ngày, tháng, năm) của ô ngày: date, 'yyyy-mm-dd', 'dd/mm/yyyy'; chỉ năm → (None, None, năm); khác → None."""
    if isinstance(v, date):
        return v.day, v.month, v.year
    s = str(v or '').strip()
    if m := re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})', s):
        return int(m[3]), int(m[2]), int(m[1])
    if m := re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', s):
        return int(m[1]), int(m[2]), int(m[3])
    return (None, None, int(s)) if re.fullmatch(r'(18|19|20)\d\d', s) else None


def khop_gia_tri(c, v, g):
    """Dòng văn bản OCR đã _gon (`g`) có chứa giá trị `v` của cột `c`? Ngày: đủ ngày + tháng + năm (chỉ năm: năm); diện tích: số với
    dấu , hoặc . ("400,0m²" khớp 400.0, không khớp 3573,2 với 3573); mã loại đất: mã hoặc tên ("Đất ở tại nông thôn"); mã / số giấy tờ:
    so chữ số bỏ khoảng cách ("0240 7000 0050" khớp 024070000050), số ngắn (tờ, thửa) phải là từ riêng; chữ: cả chuỗi hoặc ≥ 60 % từ."""
    if c in review.DATE_COLS:
        n = _ngay_o(v)
        if not n or not re.search(rf'(?<!\d){n[2]}(?!\d)', g):
            return False
        return n[0] is None or bool(re.search(rf'(?<!\d)0?{n[0]}(?!\d)', g) and re.search(rf'(?<!\d)0?{n[1]}(?!\d)', g))
    if c in review.NUM_COLS:
        try:
            x = float(str(v).replace(',', '.'))
        except ValueError:
            return False
        if x.is_integer():
            return bool(re.search(rf'(?<![\d.,]){int(x)}(?:[.,]0+)?(?!\d|[.,]\d)', g))
        a, b = repr(x).split('.')
        return bool(re.search(rf'(?<![\d.,]){a}[.,]{b}0*(?!\d)', g))
    gv = _gon(v)
    if not gv:
        return False
    if c in COT_LOAI_DAT:
        ten = TEN_LOAI_DAT.get(str(v).strip().upper())
        return bool(ten and ten in g) or bool(re.search(rf'(?<![a-z]){re.escape(gv)}(?![a-z])', g))
    if c in review.TEXT_COLS:
        so = re.sub(r'\W+', '', gv)
        if not so:
            return False
        if len(so) < 4:
            return bool(re.search(rf'(?<!\w){re.escape(so)}(?!\w)', g))
        return so in re.sub(r'\W+', '', g)
    if gv in g if len(gv) >= 3 else re.search(rf'(?<!\w){re.escape(gv)}(?!\w)', g):     # chữ ngắn (1–2 ký tự) phải là từ riêng
        return True
    tu = [t for t in gv.split() if len(t) >= 2]
    return len(tu) >= 2 and sum(t in g for t in tu) >= max(2, math.ceil(0.6 * len(tu)))


def vi_tri_o(row, trang, nguon=None, khung=None):
    """Vị trí của mỗi ô dữ liệu trên ảnh trang. trang: [(k 'file#trang', kind 'gcn'|'gt', text OCR)] theo thứ tự khung ảnh;
    nguon: {cột: k} trang đã đọc ô (images.ho_so_nguon_o của dòng); khung: {cột: {'k', 'bbox'}} hộp thật 0–1 (images.ho_so_khung_o —
    RapidOCR, 08/11/2026). → {cột: {'k': k, 'y': 0–1 (tâm dải), 'dong': dòng văn bản}} ước lượng theo văn bản; ô có hộp thật thêm
    'bbox' (k, y theo hộp; 'dong' chỉ giữ khi cùng trang — khung ảnh vẽ khung đỏ thay dải vàng); không tìm được dòng mà biết trang →
    chỉ {'k'}; ô trống và không biết trang → bỏ."""
    nguon, khung = nguon or {}, khung or {}
    ks = {k for k, _, _ in trang}
    dong_trang = [(k, kind, [(d, _gon(d)) for d in (text or '').split('\n') if d.strip()]) for k, kind, text in trang]
    out = {}
    for c, _ in review.DATA_COLUMNS:
        if c.startswith('_'):
            continue
        v, neo, tot = row.get(c), NEO_O.get(c, ()), None
        if v not in ('', None):
            thu_tu = sorted(dong_trang, key=lambda t: (t[0] != nguon.get(c), (t[1] == 'gt') != (c in UU_TIEN_GT)))
            for k, _, ds in thu_tu:
                for i, (d, g) in enumerate(ds):
                    diem = (2 if khop_gia_tri(c, v, g) else 0) + (1 if any(n in g for n in neo) else 0)
                    if diem and (tot is None or diem > tot[0]):
                        tot = (diem, k, _y_uoc_luong(ds, i), d)
                if tot and tot[0] == 3:
                    break
        if tot:
            out[c] = {'k': tot[1], 'y': tot[2], 'dong': tot[3]}
        elif nguon.get(c) in ks:
            out[c] = {'k': nguon[c]}
        h = khung.get(c)
        if h and h.get('k') in ks and v not in ('', None):
            b = [round(float(x), 4) for x in h['bbox']]
            o = out.setdefault(c, {})
            if o.get('k') != h['k']:
                o.pop('dong', None)
            o.update(k=h['k'], bbox=b, y=round((b[1] + b[3]) / 2, 3))
    return out


def _y_uoc_luong(ds, i):
    """Tâm dải ước lượng (0–1) của dòng i trong các dòng `ds` (đã _gon) của trang: tỉ lệ dòng (i + 0,5) / n. Trang GCN (quốc hiệu đầu
    trang và có mục "1. …"): quốc hiệu + tiêu đề + quốc huy chiếm ~0,3 trang mà chỉ vài dòng, các mục 1–3 là chữ dày ngay sau đó
    (~0,025 trang mỗi dòng), phần dưới (sơ đồ, chữ ký, số seri) thưa → max(0,3 + 0,025·(i − dòng mục 1), tỉ lệ dòng): đo trên GCN thật
    08/11/2026 dòng tên chủ ~0,33 (tỉ lệ dòng cho 0,24), dòng thửa đất ~0,45, dòng ngày ký ~0,72 (tỉ lệ dòng đúng). Thẻ CCCD: tỉ lệ dòng."""
    y = (i + 0.5) / len(ds)
    if any('cong hoa xa hoi' in g for _, g in ds[:2]):
        muc1 = next((j for j, (_, g) in enumerate(ds) if re.match(r'1\.\s', g)), None)
        if muc1 is not None and i >= muc1:
            y = max(y, 0.3 + 0.025 * (i - muc1))
    return round(min(y, 0.97), 3)


def widget_key(col, row_id, mtime):
    """Khóa widget gắn với mốc nạp form (`mtime`: trang Rà soát truyền bộ đếm rs_nap — tăng khi chính người kiểm Lưu, Thêm dòng,
    ↻ Đọc lại): mốc đổi → widget nạp lại giá trị từ bảng thay vì giữ giá trị cũ trong session_state. Không truyền mtime file / phiên
    bản Drive: người khác sửa bảng sẽ làm mất ô đang gõ."""
    return f'{col}_{row_id}_{int(mtime)}'


def gia_tri_widget(col, v):
    """Giá trị khởi tạo cho widget theo loại cột (ngày → chuỗi 'dd/mm/yyyy', năm trơn → năm; J còn nhận chữ gõ tự do → nguyên chữ; diện
    tích → chữ dấu chấm thập phân, còn lại → str)."""
    if col in review.DATE_COLS:
        if isinstance(v, date):
            return v.strftime('%d/%m/%Y')
        return review.nam_sinh(v) or (str(v or '').strip() if col == COT_NGAY_SINH else '')
    if col in review.NUM_COLS:
        return chuoi_dien_tich(v)
    return str(v or '')


# ---------- chế độ kho Drive (KHO_BACKEND=drive): bảng là Google Sheet, ảnh trang đọc từ kho vào bộ nhớ ----------

def tren_kho():
    import kho
    return kho.che_do() == 'drive'


def ket_noi_kho():
    """(Kho, Bang) bằng Gmail đang đăng nhập máy này; việc 'ra_soat' ghi vào tab _NHAT_KY của bảng."""
    import kho
    return kho.mo_kho_bang('nguoi', 'ra_soat')


def xep_dong(rows):
    """Dòng bảng trên kho theo (Mã hồ sơ, n) như bảng một máy: phiên nhiều máy thêm dòng lên Sheet theo thứ tự hồ sơ xong
    (kho/dieu_phoi) và app không sắp xếp lại Sheet đang có người sửa. Dòng thêm tay (<Mã>#tay<n>) sau dòng máy của cùng hồ sơ."""
    def khoa(r):
        m = re.fullmatch(r'.*#(tay)?(\d+)', str(r.get('_id') or ''))
        return r.get('_ma_ho_so') or '', (1 if m[1] else 0, int(m[2])) if m else (2, 0)
    return sorted(rows, key=khoa)


def ten_bang(h):
    """Tên hiển thị của bảng rà soát: file xlsx (Path) hoặc Google Sheet trên kho (TepKho, tên logic có .xlsx)."""
    from kho import dinh_danh as dd
    return h.name if hasattr(h, 'name') else dd.ten(h.duong_dan)


def phien_kho(k, dia_ban):
    """[(mã phiên, [TepKho bảng rà soát mới sửa trước])] của địa bàn trên kho — chỉ phiên đã có bảng, phiên mới sửa trước."""
    from kho import dinh_danh as dd
    goc = f'{dia_ban}/dot'
    if k.thong_tin(goc) is None:
        return []
    out = []
    for d in k.liet_ke(goc):
        if d.kieu != dd.THU_MUC:
            continue
        bang = sorted((x for x in k.liet_ke(d.duong_dan) if x.kieu == dd.SHEET and dd.ten(x.duong_dan).startswith('ra_soat')),
                      key=lambda x: x.sua_luc, reverse=True)
        if bang:
            out.append((dd.ten(d.duong_dan), bang))
    return sorted(out, key=lambda x: x[1][0].sua_luc, reverse=True)


def trang_kho(k, dia_ban, ma_phien, ma_ho_so, file_gcn, file_gt):
    """Như image_viewer.danh_sach_trang nhưng trên kho (một lượt liệt kê thư mục hồ sơ; số trang đọc từ bản sao PDF tải về bộ nhớ):
    → ([{'kind', 'file', 'tep': TepKho PDF, 'page', 'label', 'k'}], TepKho JSON hồ sơ hoặc None)."""
    from kho import dinh_danh as dd
    from ocr import ingest

    from core import image_viewer, images
    thu_muc = f'{dia_ban}/dot/{ma_phien}/ho_so/{ingest.ten_thu_muc_ho_so(ma_ho_so)}'
    ds = {dd.ten(x.duong_dan): x for x in k.liet_ke(thu_muc)} if k.thong_tin(thu_muc) else {}
    out = []
    for kind, gia_tri in (('gcn', file_gcn), ('gt', file_gt)):
        pgs = []
        for f in image_viewer.tach_file(gia_tri):
            t = ds.get(f)
            if t is not None:
                pgs += [(f, n, t) for n in range(1, images.so_trang(k.doc_bytes(t.duong_dan)) + 1)]
        for i, (f, page, t) in enumerate(pgs, 1):
            out.append({'kind': kind, 'file': f, 'tep': t, 'page': page, 'label': f'{kind.upper()} {i}/{len(pgs)}', 'k': f'{f}#{page}'})
    return out, ds.get(f'{ingest.safe_stem(ma_ho_so)}.json')


def da_lam_cua_phien(rows):
    """Hồ sơ của bảng rà soát có trong danh sách đã làm của địa bàn (da_lam.py — Biểu 1, 07/11/2026) → {'ten': tên file, 'canh_bao': câu
    khi khai mà không đọc được, 'ma': {mã hồ sơ: [dòng Biểu 1]} (khớp theo C sau rà soát rồi mã hồ sơ — Bước 5 không xuất, Bước 4 không
    OCR lại), 'to_thua': [(ID, V_W, mã Biểu 1, dòng)] (dòng còn lại có tờ/thửa V/W trùng một dòng GCN của danh sách dưới mã khác — chỉ
    báo)}. Dòng Loại bỏ không xét; chưa khai danh sách → mọi mục trống."""
    import da_lam
    dl, canh = da_lam.hay_none()
    out = {'ten': dl.ten if dl is not None else '', 'canh_bao': canh, 'ma': {}, 'to_thua': []}
    if dl is None:
        return out
    for r in rows:
        if r.get('_trang_thai') == review.STATUS_LOAI:
            continue
        ds = dl.dong_cua_ma(r.get('C')) or dl.dong_cua_ma(r.get('_ma_ho_so'))
        if ds:
            out['ma'].setdefault(r['_ma_ho_so'], [d['dong'] for d in ds])
            continue
        d = next(iter(dl.theo_to_thua(r.get('V'), r.get('W'))), None)
        if d is not None and d['ma']:
            out['to_thua'].append((r.get('_id'), d['to_thua'], d['ma'], d['dong']))
    return out
