"""
Phiếu kê thửa của trang Nhập đơn (24/11/2026 — người dùng: in cho bà con một phiếu có cột STT, Tờ, Thửa, Diện tích, Xứ đồng để tự ghi
các thửa của mình, rồi đọc phiếu đã ghi để đỡ gõ Tờ / Thửa của đơn nhiều thửa). Mã chung của máy chủ giao diện 8501
(ui/api/routers/nhap_don_phieu.py) và máy chủ trung tâm (trung_tam/routers/nhap_don_phieu.py).

- tao_phieu: Word (python-docx) A4 — tiêu đề, họ tên chủ (có thì in, không thì dòng chấm), bảng kẻ ô to (dòng ~12 mm, chữ 14 pt) để
  viết tay dễ đọc; số STT in sẵn (mốc dòng cho lượt đọc RapidOCR). Trang 1 có SO_DONG_TRANG_DAU dòng, mỗi trang sau (đầu trang "tiếp
  theo" + tiêu đề cột lặp lại) SO_DONG_TRANG_SAU dòng, STT nối tiếp. In / PDF qua don_dang_ky.html_don như đơn (phông Times New Roman).
- doc_phieu: ảnh JPEG / PNG hoặc PDF (mỗi trang một ảnh) → các dòng {trang, stt, to, thua, nghi}. Từ 27/11/2026 (người dùng chốt:
  RapidOCR trước, chỉ gửi LLM khi không chắc) RapidOCR đọc cả trang trước (ocr/toa_do.khung_dong — tìm cột theo tiêu đề "Tờ", "Thửa",
  dòng theo số STT in sẵn); chỉ dòng có ô không chắc (điểm thấp, không phải số, chữ lệch giữa hai dòng) mới gửi model OCR (LLM, cấu hình
  config.LLM_PROVIDERS như OCR hồ sơ — ocr/llm_ocr.transcribe với câu lệnh riêng, trả JSON): ảnh cắt đúng dòng đó (hai ô Tờ + Thửa); trang
  nhiều dòng không chắc (quá SO_DONG_CAT_TOI_DA) hay RapidOCR không thấy bảng / không thấy dòng nào thì gửi cả trang một lần. Ô RapidOCR
  đọc chắc giữ nguyên. Không có khóa / model không trả lời → giữ kết quả RapidOCR, ô không chắc vẫn đánh dấu. Chỉ đọc Tờ và Thửa: diện
  tích, xứ đồng không đọc (diện tích trang tự điền theo danh sách phân loại như khi gõ tay). `nghi` = ô đọc không chắc để trang tô màu
  cho người nhập soát.
- Ảnh chỉ nằm trong bộ nhớ và thư mục tạm của lần đọc (xóa ngay), không ghi log; câu lỗi tiếng Việt không lộ lỗi thư viện / nhà cung cấp.
"""

import io
import json
import re
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from core import paths

config = paths.config

TIEU_DE = 'PHIẾU KÊ THỬA ĐẤT'
COT = ('STT', 'Tờ', 'Thửa', 'Diện tích (m²)', 'Xứ đồng')
RONG_MM = (14, 30, 30, 34, 72)          # tổng 180 = A4 210 trừ lề 15 + 15
CAO_DONG_MM = 12                        # dòng viết tay
CO_CHU = 14
SO_DONG_TRANG_DAU = 15                  # trang 1: tiêu đề + họ tên + lời dặn chiếm ~45 mm
SO_DONG_TRANG_SAU = 18                  # trang sau: một dòng "tiếp theo" rồi bảng
SO_TRANG_TOI_DA = 10
SO_TRANG_MAC_DINH = 2                   # một tờ in hai mặt (28/11/2026, người dùng: "để 2 mặt luôn … nhà nào nhiều thửa còn điền được")
CHO_TEN = '…' * 22                      # vừa một dòng cùng chữ "Họ và tên:" (30 dấu thì tràn xuống dòng dưới)
LOI_DAN = ('Mỗi thửa ghi một dòng: số tờ bản đồ, số thửa, diện tích (m²), xứ đồng (tên cánh đồng để tự nhớ). Viết số rõ ràng, '
           'mỗi ô một số, không viết tràn sang ô bên cạnh.')

TEP_TOI_DA = 25 * 1024 * 1024           # một lần tải lên
SO_ANH_TOI_DA = 10                      # trang ảnh mỗi lần đọc (PDF nhiều trang tính từng trang)
CANH_PDF = 2.0                          # PDF → ảnh: 2 × 72 dpi (A4 ~1190 × 1684 px — đủ cho model OCR và RapidOCR)
CANH_TOI_DA = 2500                      # cạnh dài ảnh trang giữ trong bộ nhớ (model OCR gửi 2000, RapidOCR 1400): PDF của app quét đặt trang
                                        # bằng cỡ điểm ảnh (3000 × 4000 pt) hay ảnh 50–200 MP không thành 10 ảnh vài trăm MB (kiểm chéo #713)
DIEM_ANH_TOI_DA = 60_000_000            # PNG / WebP không giải mã thu nhỏ được: quá số điểm ảnh này thì từ chối (JPEG giải mã thu nhỏ)
DINH_DANG_ANH = ('JPEG', 'PNG', 'WEBP')   # chỉ mở các dạng này (JPEG gồm cả MPO của máy ảnh) — không để Pillow thử mọi dạng (EPS gọi Ghostscript, …)
DIEM_CHAC = 0.9                         # RapidOCR: ô có điểm thấp hơn → đọc không chắc
SO_DONG_CAT_TOI_DA = 4                  # trang có nhiều dòng không chắc hơn → gửi model cả trang một lần thay vì từng dòng cắt
LAN_LLM_TOI_DA = 12                     # lần gọi model tối đa mỗi lượt đọc (10 trang × vài dòng — cửa Rust cắt yêu cầu ở 600 giây)
CAU_NHIEU_TRANG = f'Mỗi lần đọc tối đa {SO_ANH_TOI_DA} trang phiếu — chia thành nhiều lần.'
SO_HOP_LE = re.compile(r'^\d{1,4}[A-Za-z]?$')

PROMPT = (
    'Ảnh là PHIẾU KÊ THỬA ĐẤT: một bảng có các cột STT | Tờ | Thửa | Diện tích (m²) | Xứ đồng. Số STT in sẵn; các ô còn lại do người dân '
    'viết tay. CHỈ đọc hai cột Tờ (số tờ bản đồ) và Thửa (số thửa) của từng dòng có viết. Trả lời đúng MỘT mảng JSON, không markdown, '
    'không giải thích; mỗi dòng có viết là một phần tử {"stt": số STT in sẵn của dòng, "to": "chữ trong ô Tờ", "thua": "chữ trong ô '
    'Thửa", "khong_chac": danh sách ô viết mờ / khó đọc / không chắc, gồm "to" và / hoặc "thua"}. Chép đúng từng chữ số, TUYỆT ĐỐI không '
    'đoán, không bịa; ô trống ghi "". Bỏ dòng mà cả ô Tờ lẫn ô Thửa đều trống. Không đọc cột Diện tích và Xứ đồng. Không có dòng nào '
    'thì trả [].'
)
PROMPT_DONG = (
    'Ảnh là MỘT dòng cắt từ bảng PHIẾU KÊ THỬA ĐẤT, gồm hai ô viết tay: ô bên trái là Tờ (số tờ bản đồ), ô bên phải là Thửa (số '
    'thửa). Trả lời đúng MỘT đối tượng JSON, không markdown, không giải thích: {"to": "chữ trong ô Tờ", "thua": "chữ trong ô Thửa", '
    '"khong_chac": danh sách ô viết mờ / khó đọc / không chắc, gồm "to" và / hoặc "thua"}. Chép đúng từng chữ số, TUYỆT ĐỐI không đoán, '
    'không bịa; ô trống ghi "".'
)


class LoiPhieu(ValueError):
    """Lỗi có câu tiếng Việt cho người dùng; ma / trang_thai: mã lỗi và mã HTTP của trả lời (tệp không phải ảnh / PDF → 415, quá lớn →
    413, quá nhiều trang / không đọc được bằng cách nào → 422)."""

    def __init__(self, cau, ma='khong_doc_duoc', trang_thai=422):
        super().__init__(cau)
        self.ma, self.trang_thai = ma, trang_thai


# ---------------------------------------------------------------------------------------------------------------------------------
# In phiếu
# ---------------------------------------------------------------------------------------------------------------------------------
def so_dong(so_trang):
    """Tổng số dòng của phiếu `so_trang` trang."""
    return SO_DONG_TRANG_DAU + SO_DONG_TRANG_SAU * (max(1, so_trang) - 1)


def _doan(cho, chu='', dam=False, nghieng=False, co=CO_CHU, canh=None, truoc=0, sau=4, sang_trang=False):
    p = cho.add_paragraph()
    pf = p.paragraph_format
    pf.alignment, pf.space_before, pf.space_after, pf.line_spacing = canh, Pt(truoc), Pt(sau), 1.0
    pf.page_break_before = sang_trang or None
    r = p.add_run(chu or ' ')
    r.bold, r.italic, r.font.size = dam or None, nghieng or None, Pt(co)
    return p


def _o(o, chu, dam=False, canh=WD_ALIGN_PARAGRAPH.CENTER, co=CO_CHU, dem=8):
    """Ghi một ô: bỏ đoạn trống sẵn, một đoạn có khoảng trên / dưới `dem` pt (html_don dựng bề cao dòng từ đây — không đọc trHeight)."""
    p0 = o.paragraphs[0]
    p0._p.getparent().remove(p0._p)
    _doan(o, chu, dam=dam, co=co, canh=canh, truoc=dem, sau=dem)
    tcpr = o._tc.get_or_add_tcPr()
    v = OxmlElement('w:vAlign')
    v.set(qn('w:val'), 'center')
    tcpr.append(v)


def _bang(doc, tu, den):
    """Bảng một trang: tiêu đề cột + các dòng STT tu..den (in sẵn số)."""
    t = doc.add_table(rows=1 + den - tu + 1, cols=len(COT))
    t.style = doc.styles['Table Grid']
    t.autofit = False
    for c, w in zip(t.columns, RONG_MM):
        c.width = Mm(w)
        for o in c.cells:
            o.width = Mm(w)
    for o, chu in zip(t.rows[0].cells, COT):
        _o(o, chu, dam=True, co=12, dem=4)
    for i, hang in enumerate(t.rows[1:], tu):
        hang.height, hang.height_rule = Mm(CAO_DONG_MM), WD_ROW_HEIGHT_RULE.AT_LEAST
        hang._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        for j, o in enumerate(hang.cells):
            _o(o, str(i) if j == 0 else '', co=12 if j == 0 else CO_CHU)
    return t


def tao_phieu(ho_ten='', so_trang=SO_TRANG_MAC_DINH):
    """Phiếu kê thửa `so_trang` trang (1–SO_TRANG_TOI_DA) → Document. ho_ten: họ tên chủ in sẵn (in hoa), trống → dòng chấm để viết tay."""
    so_trang = max(1, min(int(so_trang or SO_TRANG_MAC_DINH), SO_TRANG_TOI_DA))
    ten = ' '.join(str(ho_ten or '').split()).upper()
    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Mm(210), Mm(297)
    s.top_margin = s.bottom_margin = s.left_margin = s.right_margin = Mm(15)
    st = doc.styles['Normal']
    st.font.name, st.font.size = 'Times New Roman', Pt(CO_CHU)
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), 'Times New Roman')
    giua = WD_ALIGN_PARAGRAPH.CENTER
    _doan(doc, TIEU_DE, dam=True, co=18, canh=giua, sau=10)
    _doan(doc, f'Họ và tên: {ten or CHO_TEN}', dam=bool(ten), sau=6)
    _doan(doc, LOI_DAN, nghieng=True, co=11, sau=8)
    _bang(doc, 1, SO_DONG_TRANG_DAU)
    tu = SO_DONG_TRANG_DAU + 1
    for trang in range(2, so_trang + 1):
        _doan(doc, f'{TIEU_DE} (tiếp theo — trang {trang}/{so_trang})' + (f' — {ten}' if ten else ''), dam=True, co=12, canh=giua,
              sau=8, sang_trang=True)
        _bang(doc, tu, tu + SO_DONG_TRANG_SAU - 1)
        tu += SO_DONG_TRANG_SAU
    return doc


def ten_file(ho_ten=''):
    """Tên file Word của phiếu: Phieu_ke_thua[_<họ tên>].docx."""
    ten = '_'.join(str(ho_ten or '').split())
    ten = re.sub(r'[\\/:*?"<>|]', '', ten)[:60]
    return f'Phieu_ke_thua{"_" + ten if ten else ""}.docx'


# ---------------------------------------------------------------------------------------------------------------------------------
# Đọc phiếu đã ghi
# ---------------------------------------------------------------------------------------------------------------------------------
def _trang_pdf(trang):
    """Một trang PDF → ảnh RGB, cạnh dài ≤ CANH_TOI_DA (trang khổ lớn thì hạ tỉ lệ dựng thay vì dựng to rồi thu)."""
    rong, cao = trang.get_size()
    ti_le = min(CANH_PDF, CANH_TOI_DA / max(rong, cao, 1))
    return trang.render(scale=ti_le).to_pil().convert('RGB')


def anh_trang(du_lieu):
    """Tệp tải lên (bytes) → [ảnh PIL RGB, cạnh dài ≤ CANH_TOI_DA] — PDF mỗi trang một ảnh (pypdfium2), ảnh (DINH_DANG_ANH) thì xoay theo
    EXIF. Không phải ảnh / PDF, quá SO_ANH_TOI_DA trang → LoiPhieu; ảnh không phải JPEG quá DIEM_ANH_TOI_DA điểm ảnh → LoiPhieu 413."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if du_lieu[:5] == b'%PDF-':
        import pypdfium2 as pdfium
        try:
            with config.KHOA_PDFIUM:
                pdf = pdfium.PdfDocument(du_lieu)
                try:
                    if len(pdf) > SO_ANH_TOI_DA:
                        raise LoiPhieu(CAU_NHIEU_TRANG, 'qua_nhieu_trang')
                    return [_trang_pdf(pdf[i]) for i in range(len(pdf))]
                finally:
                    pdf.close()
        except LoiPhieu:
            raise
        except Exception:  # noqa: BLE001 — PDF hỏng / có mật khẩu: pdfium ném lỗi riêng theo bản
            raise LoiPhieu('Không mở được file PDF (hỏng hoặc có mật khẩu) — chụp lại phiếu thành ảnh.', 'anh_khong_hop_le', 415) from None
    try:
        img = Image.open(io.BytesIO(du_lieu), formats=DINH_DANG_ANH)
        if img.format in ('JPEG', 'MPO'):
            img.draft('RGB', (CANH_TOI_DA, CANH_TOI_DA))      # giải mã thu nhỏ 1/2 – 1/8: ảnh 200 MP không bung ra bộ nhớ
        elif img.width * img.height > DIEM_ANH_TOI_DA:
            raise LoiPhieu('Ảnh quá lớn (quá nhiều điểm ảnh) — chụp lại ảnh JPG, hoặc thu nhỏ ảnh rồi chọn lại.', 'anh_qua_lon', 413)
        img.load()
        img = ImageOps.exif_transpose(img).convert('RGB')
        img.thumbnail((CANH_TOI_DA, CANH_TOI_DA))
        return [img]
    except LoiPhieu:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise LoiPhieu('File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.', 'anh_khong_hop_le', 415) from None


def _tho(v):
    """Chữ một ô như model / RapidOCR trả, bỏ khoảng trắng; số thực tròn (12.0 — model trả số thay chuỗi) → '12'."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r'\s+', '', str(v if v is not None else ''))


def _gon_so(v):
    """Chữ một ô Tờ / Thửa: bỏ khoảng trắng, dấu chấm / phẩy thừa ở hai đầu."""
    return _tho(v).strip('.,;:-_|')


def _dong(trang, stt, to, thua, nghi=()):
    tho = {'to': _tho(to), 'thua': _tho(thua)}
    to, thua = _gon_so(to), _gon_so(thua)
    ng = {k for k in nghi if k in ('to', 'thua')}
    ng |= {k for k, v in (('to', to), ('thua', thua)) if not SO_HOP_LE.match(v)}
    # dấu bị bỏ ngoài dấu chấm / phẩy cuối ("-5", "|12", "12;"): chữ còn lại có thể không đúng ý người viết → tô cho người nhập soát
    ng |= {k for k, v in (('to', to), ('thua', thua)) if tho[k].rstrip('.,') != v}
    return {'trang': trang, 'stt': stt, 'to': to, 'thua': thua, 'nghi': sorted(ng)}


def doc_json(chu, trang=1):
    """Trả lời của model → các dòng. Không phải mảng JSON đúng dạng → None (nơi gọi đọc lại bằng RapidOCR)."""
    s = re.sub(r'^```(?:json)?|```$', '', str(chu or '').strip(), flags=re.M).strip()
    a, b = s.find('['), s.rfind(']')
    if a < 0 or b < a:
        return None
    try:
        ds = json.loads(s[a:b + 1])
    except ValueError:
        return None
    if not isinstance(ds, list) or not all(isinstance(x, dict) for x in ds):
        return None
    out = []
    for x in ds:
        to, thua = x.get('to'), x.get('thua')
        if not all(v is None or isinstance(v, (str, int, float)) for v in (to, thua)):
            return None
        if not _gon_so(to) and not _gon_so(thua):
            continue
        stt = x.get('stt')
        stt = int(stt) if isinstance(stt, int) or (isinstance(stt, str) and stt.strip().isdigit()) else None
        nghi = x.get('khong_chac') or []
        out.append(_dong(trang, stt, to, thua, nghi if isinstance(nghi, list) else []))
    return out


def doc_json_dong(chu, trang, stt):
    """Trả lời của model cho một dòng cắt (PROMPT_DONG) → dòng, hoặc None (sai dạng / model thấy cả hai ô trống)."""
    s = re.sub(r'^```(?:json)?|```$', '', str(chu or '').strip(), flags=re.M).strip()
    a, b = s.find('{'), s.rfind('}')
    if a < 0 or b < a:
        return None
    try:
        x = json.loads(s[a:b + 1])
    except ValueError:
        return None
    if not isinstance(x, dict):
        return None
    to, thua = x.get('to'), x.get('thua')
    if not all(v is None or isinstance(v, (str, int, float)) for v in (to, thua)) or (not _gon_so(to) and not _gon_so(thua)):
        return None
    nghi = x.get('khong_chac') or []
    return _dong(trang, stt, to, thua, nghi if isinstance(nghi, list) else [])


def co_llm():
    """Có nhà cung cấp model OCR (khóa API) không — không có thì doc_phieu không cắt ảnh gửi đi."""
    from ocr import llm_ocr
    return bool(llm_ocr.available_providers())


def _goi_llm(img, prompt):
    """Một ảnh + câu lệnh → (chữ trả lời hoặc None, model có trả lời không). Trả lời False (không cấu hình, hết giờ, lỗi nhà cung cấp)
    thì doc_phieu không gọi model nữa trong lần đọc."""
    from ocr import llm_ocr
    if not llm_ocr.available_providers():
        return None, False
    with tempfile.TemporaryDirectory(prefix='gtdd_phieu_') as tm:
        f = Path(tm) / 'anh.jpg'
        img.save(f, format='JPEG', quality=90)
        try:
            chu, _ = llm_ocr.transcribe(f, prompt=prompt, loai_anh='phieu_ke_thua')
        except Exception:  # noqa: BLE001 — lỗi lạ của lối gọi: giữ kết quả RapidOCR, không 500
            return None, False
    return (chu, True) if chu else (None, False)


def _cat_dong(img, hinh, stt):
    """Ảnh cắt một dòng (hai ô Tờ + Thửa, chừa mép) theo hình bảng RapidOCR tìm được; dòng thấp thì phóng 2 × cho model dễ đọc."""
    w, h = img.size
    y, cao = hinh['y'][stt], hinh['cao']
    hop = (max(0, int((hinh['trai'] - 0.01) * w)), max(0, int((y - cao * 0.7) * h)),
           min(w, int((hinh['phai'] + 0.01) * w) + 1), min(h, int((y + cao * 0.7) * h) + 1))
    anh = img.crop(hop)
    if anh.height < 80:
        anh = anh.resize((anh.width * 2, anh.height * 2))
    return anh


def _gon_chu(s):
    import unicodedata
    s = unicodedata.normalize('NFD', str(s).replace('đ', 'd').replace('Đ', 'D'))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).lower().split())


LA_TO = re.compile(r'(so )?t[o0]')                   # "Tờ" sau khi bỏ dấu; RapidOCR hay đọc "Tò", "Tô"
LA_THUA = re.compile(r'(so )?th\w{0,3}')              # "Thửa": RapidOCR hay rơi chữ có dấu — "Thra", "Tha", "Thua"


def dong_tu_khung(khung, trang=1):
    """Các khung chữ RapidOCR của một trang ([chữ, x0, y0, x1, y1, điểm], tọa độ 0–1) → các dòng. Cột theo khung tiêu đề "Tờ" và
    "Thửa" cùng hàng với "STT" (hai cột rộng bằng nhau, liền nhau; thấy STT mà thiếu một trong hai thì suy theo bề rộng cột đã in —
    RONG_MM); dòng theo số STT in sẵn ở bên trái cột Tờ. Không thấy tiêu đề → []."""
    return doc_khung(khung, trang)[0]


def doc_khung(khung, trang=1):
    """Như dong_tu_khung, kèm hình bảng để cắt dòng gửi model: (các dòng, {trai, phai — mép cột Tờ / Thửa, y: {stt: tâm dòng}, cao}
    — tọa độ 0–1); không thấy bảng → ([], None). Chữ nằm giữa hai dòng (lệch tâm dòng 0,6–1 chiều cao dòng — viết tràn dòng) vào dòng
    gần nhất và đánh dấu ô đó không chắc; xa hơn thì bỏ như trước."""
    giua = lambda k: ((k[1] + k[3]) / 2, (k[2] + k[4]) / 2)  # noqa: E731
    stt = next((k for k in khung if _gon_chu(k[0]) == 'stt'), None)
    cung_hang = (lambda k: abs(giua(k)[1] - giua(stt)[1]) < max(stt[4] - stt[2], 0.005)) if stt else (lambda k: True)
    tieu_de = {}
    for k in khung:
        g = _gon_chu(k[0])
        if not cung_hang(k):
            continue
        if LA_TO.fullmatch(g) and 'to' not in tieu_de:
            tieu_de['to'] = k
        elif LA_THUA.fullmatch(g) and 'thua' not in tieu_de:
            tieu_de['thua'] = k
    x = {c: giua(k)[0] for c, k in tieu_de.items()}
    if stt and len(x) == 1:
        # tâm cột theo mm từ mép trái bảng: STT 7, Tờ 14 + 15, Thửa 14 + 30 + 15
        tam = {'stt': RONG_MM[0] / 2, 'to': RONG_MM[0] + RONG_MM[1] / 2, 'thua': RONG_MM[0] + RONG_MM[1] + RONG_MM[2] / 2}
        (co, xc), x_stt = next(iter(x.items())), giua(stt)[0]
        ti_le = (xc - x_stt) / (tam[co] - tam['stt'])
        thieu = 'thua' if co == 'to' else 'to'
        x[thieu] = x_stt + ti_le * (tam[thieu] - tam['stt'])
    if len(x) < 2:
        return [], None
    x_to, x_thua = x['to'], x['thua']
    nua = abs(x_thua - x_to) / 2
    if nua < 0.01:
        return [], None
    tren = max([k[4] for k in tieu_de.values()] + ([stt[4]] if stt else []))
    trai_to, giua_cot, phai_thua = x_to - nua, (x_to + x_thua) / 2, x_thua + nua
    moc = sorted((giua(k)[1], int(k[0])) for k in khung
                 if k[0].strip().isdigit() and giua(k)[1] > tren and giua(k)[0] < trai_to and len(k[0].strip()) <= 3)
    if not moc:
        return [], None
    buoc = sorted(b[0] - a[0] for a, b in zip(moc, moc[1:]))
    cao = buoc[len(buoc) // 2] if buoc else 0.04
    o, lech = {}, set()
    for k in khung:
        x, y = giua(k)
        if y <= tren or not trai_to <= x <= phai_thua:
            continue
        gan = min(moc, key=lambda m: abs(m[0] - y))
        if abs(gan[0] - y) > cao:
            continue
        cot = 'to' if x < giua_cot else 'thua'
        if abs(gan[0] - y) > cao * 0.6:
            lech.add((gan[1], cot))
        o.setdefault((gan[1], cot), []).append((x, k[0], float(k[5])))
    out = []
    for _, stt in moc:
        a, b = sorted(o.get((stt, 'to'), [])), sorted(o.get((stt, 'thua'), []))
        if not a and not b:
            continue
        thap = {c for c, ds in (('to', a), ('thua', b)) if not ds or min(d for _, _, d in ds) < DIEM_CHAC or (stt, c) in lech}
        out.append(_dong(trang, stt, ''.join(t for _, t, _ in a), ''.join(t for _, t, _ in b), thap))
    return out, {'trai': trai_to, 'phai': phai_thua, 'y': {s: y for y, s in moc}, 'cao': cao}


def _doc_rapidocr(img, trang):
    from ocr import toa_do
    return doc_khung(toa_do.khung_dong(img), trang)


def _ghep(rap, llm):
    """Kết quả RapidOCR + kết quả model cả trang: dòng RapidOCR đọc chắc giữ nguyên; dòng không chắc lấy của model (cùng STT, model có
    đọc); dòng chỉ model thấy (RapidOCR không thấy chữ) thêm vào. Xếp theo STT."""
    theo = {d['stt']: d for d in llm if d['stt'] is not None}
    out = [theo.get(d['stt'], d) if d['nghi'] else d for d in rap]
    co = {d['stt'] for d in rap}
    out += [d for d in llm if d['stt'] is None or d['stt'] not in co]
    return sorted(out, key=lambda d: (d['stt'] is None, d['stt'] or 0))


def doc_tep(cac_file):
    """Các tệp tải lên (đối tượng có .read) → list bytes, đọc tới TEP_TOI_DA + 1 byte cho CẢ lần (không phải mỗi tệp — máy chủ trung tâm
    nhận thân tới 300 MB) và tối đa SO_ANH_TOI_DA + 1 tệp; quá thì doc_phieu báo 413 / quá nhiều trang."""
    out, con = [], TEP_TOI_DA + 1
    for t in cac_file[:SO_ANH_TOI_DA + 1]:
        b = t.read(con)
        out.append(b)
        con -= len(b)
        if con <= 0:
            break
    return out


def doc_phieu(cac_tep, mo=None):
    """Các tệp ảnh / PDF phiếu đã ghi (list bytes — một lần tải lên) → {dong: [{trang, stt, to, thua, nghi}], nguon: 'llm' | 'rapidocr' |
    'ca_hai', canh_bao: [câu], so_trang}; trang đánh số nối tiếp qua các tệp. Từng trang: RapidOCR trước, dòng không chắc (hay cả trang
    khi không chắc nhiều / RapidOCR không thấy gì) mới nhờ model OCR — xem đầu file. Chưa chọn tệp / quá lớn / quá SO_ANH_TOI_DA trang /
    không cách nào đọc được (máy không có RapidOCR và model không trả lời) → LoiPhieu. mo: hàm thay anh_trang (máy chủ trung tâm giải mã
    PDF trong tiến trình con — trung_tam/giai_ma.anh_trang_phieu)."""
    if not cac_tep:
        raise LoiPhieu('Chưa chọn ảnh phiếu.', 'du_lieu_sai')
    if sum(len(b) for b in cac_tep) > TEP_TOI_DA:
        raise LoiPhieu(f'Ảnh quá lớn (tối đa {TEP_TOI_DA // 1024 ** 2} MB mỗi lần đọc).', 'anh_qua_lon', 413)
    anh = []
    for b in cac_tep:
        anh += (mo or anh_trang)(b)
        if len(anh) > SO_ANH_TOI_DA:
            raise LoiPhieu(CAU_NHIEU_TRANG, 'qua_nhieu_trang')
    from ocr import toa_do
    co_rap = toa_do.co_rapidocr()
    if not co_rap and not co_llm():
        raise LoiPhieu('Không đọc được phiếu: máy này chưa cài RapidOCR và model OCR chưa cấu hình — gõ tay Tờ / Thửa.')
    dong, nguon = [], set()
    goi = {'con': co_llm(), 'lan': 0}          # model còn dùng được (một lần không trả lời → thôi cả lượt đọc), số lần đã gọi
    con_nghi = False                            # còn ô / trang cần model mà không nhờ được

    def hoi(img, prompt):
        if not goi['con'] or goi['lan'] >= LAN_LLM_TOI_DA:
            return None
        goi['lan'] += 1
        chu, tra_loi = _goi_llm(img, prompt)
        goi['con'] = goi['con'] and tra_loi
        return chu
    for i, img in enumerate(anh, 1):
        kq, hinh, rap_loi = [], None, False
        if co_rap:
            try:
                kq, hinh = _doc_rapidocr(img, i)
            except Exception:  # noqa: BLE001 — model RapidOCR lỗi: nhờ model OCR cả trang, không có thì báo câu
                if not goi['con']:
                    raise LoiPhieu('Không đọc được phiếu bằng RapidOCR — thử lại, hoặc gõ tay Tờ / Thửa.') from None
                rap_loi = True
            if kq:
                nguon.add('rapidocr')
        nghi = [d for d in kq if d['nghi']]
        if kq and not nghi:
            dong += kq
            continue
        if kq and len(nghi) <= SO_DONG_CAT_TOI_DA and hinh is not None:      # từng dòng không chắc: ảnh cắt hai ô Tờ + Thửa
            moi = {}
            for d in nghi:
                chu = hoi(_cat_dong(img, hinh, d['stt']), PROMPT_DONG)
                x = doc_json_dong(chu, i, d['stt']) if chu else None
                if x is None:
                    con_nghi = True
                else:
                    moi[d['stt']] = x
            if moi:
                nguon.add('llm')
            dong += [moi.get(d['stt'], d) for d in kq]
            continue
        chu = hoi(img, PROMPT)                  # cả trang một lần: nhiều dòng không chắc, hay RapidOCR không thấy bảng / dòng nào
        llm = doc_json(chu, i) if chu else None
        if llm is None:
            # trang không có kết quả RapidOCR (chưa cài / lỗi) mà model không đọc được (không trả lời, chưa cấu hình, trả lời sai dạng):
            # báo lỗi — trả 0 dòng thì người dùng tưởng phiếu trắng (27/11/2026, góp ý rà soát #772)
            if not co_rap or rap_loi:
                raise LoiPhieu('Không đọc được phiếu: model OCR không đọc được (không trả lời, chưa cấu hình hoặc trả lời sai dạng) và '
                               + ('RapidOCR lỗi' if rap_loi else 'máy này chưa cài RapidOCR') + ' — gõ tay Tờ / Thửa.')
            con_nghi = con_nghi or bool(nghi)
            dong += kq
            continue
        nguon.add('llm')
        dong += _ghep(kq, llm)
    canh_bao = []
    if con_nghi:
        canh_bao.append('Đọc bằng RapidOCR; các ô không chắc chưa nhờ được model OCR (chưa cấu hình hoặc không trả lời) — soát kỹ các ô tô '
                        'vàng với phiếu.')
    if not dong:
        canh_bao.append('Không thấy dòng nào có Tờ / Thửa — chụp lại thẳng, rõ, đủ cả bảng (cả dòng tiêu đề cột).')
    return {'dong': dong, 'nguon': 'ca_hai' if len(nguon) > 1 else (nguon.pop() if nguon else 'rapidocr'), 'canh_bao': canh_bao,
            'so_trang': len(anh)}
