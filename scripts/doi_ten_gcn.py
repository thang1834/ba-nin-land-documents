"""Đổi tên PDF hồ sơ quét theo mã GCN — THÍ ĐIỂM (10/11/2026; trang ui/views/11_doi_ten_gcn.py, chưa nối vào Bước 0 / Bước 4).

Người dùng: hồ sơ quét về mang tên số thứ tự / tên sai ("061.pdf") → đặt lại theo số phát hành GCN ("CI116241-GCN.pdf"), có nhật ký.
Mỗi PDF nằm NGAY trong thư mục là một hồ sơ quét gộp (GCN + đơn + giấy tờ khác): không tách file, không vào thư mục con, không sửa nội
dung.

Đọc mã (doc_ma_pdf): dựng trang 1 (không ra mã thì trang 2) cạnh dài CANH px → may_chu/goi_y_ma.doc_ma (RapidOCR bỏ phiếu đa biến thể,
offline) → cắt ảnh quanh dòng mã (kq['khung']) cho người so bằng mắt. Đo 10/11/2026 trên 62 PDF quét thật (GCN mẫu 2009, trang quét A3
mở đôi, ~6 s/file): mã đề xuất đúng 61/62; ca sai lại là ca "chắc" 4/4 phiếu — chữ I mất chân đọc thành L ("CI 116198" → "CL 116198"),
3 ca cùng kiểu khác được bắt là nhiều ứng viên. Người dùng chốt 10/11/2026: RapidOCR vẫn là máy đọc CHÍNH (mã đề xuất luôn là mã
RapidOCR), LLM tắt sẵn, chỉ bật để so sánh. Hai lớp chặn:
- doi_chieu_llm (tùy chọn): gửi RIÊNG ảnh cắt dòng mã (chỉ có số sê-ri, không có tên / CCCD) cho LLM đọc lại (ocr/llm_ocr.transcribe,
  1–2 s/ảnh; 6/6 ca thử đọc đúng, kể cả ca RapidOCR sai). Hai máy đọc trùng → chắc; khác → cần kiểm, ghi chú nêu mã LLM đọc.
- tien_to_le: chữ đầu mã chỉ gặp MỘT lần trong thư mục trong khi chữ đầu khác gặp ≥ TIEN_TO_PHO_BIEN lần → cần kiểm (bắt "CL" giữa
  57 "CI" khi không có LLM).
Đổi tên (doi_ten): os.rename trong cùng thư mục, KHÔNG ghi đè (đích đã có → bỏ qua, ghi lý do); mỗi file một dòng trong
nhat_ky_doi_ten.xlsx ngay trong thư mục (tên cũ → tên mới, mã, nguồn mã, máy đọc gì) — nhật ký đang mở trong Excel thì không đổi file
nào. Kết quả đọc nhớ ở data/_he_thong/doi_ten/<băm đường dẫn>.json theo (tên, cỡ, mtime): mở lại trang không OCR lại."""

import base64
import hashlib
import io
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

import config
from may_chu import goi_y_ma
from quy_chu import ten_may

TEN_NHAT_KY = 'nhat_ky_doi_ten.xlsx'
SHEET = 'NHAT KY'
COT = ['Thời điểm', 'Máy', 'Tên cũ', 'Tên mới', 'Mã GCN', 'Nguồn mã', 'Máy đọc', 'Kết quả']
SO_TRANG_THU = 2                    # bìa GCN thường ở trang 1; người quét lật mặt trong trước thì ở trang 2
CANH = 2800                         # cạnh dài ảnh trang dựng từ PDF: trang quét A3 mở đôi (bìa ở nửa phải) cần gấp đôi 1.400 px của bìa A4
TIEN_TO_PHO_BIEN = 3
MA_RE = re.compile(r'([A-ZĐ]{1,2})\s*(\d{6}|\d{8})')
_MA_TRONG_CAU_RE = re.compile(r'(?<![A-ZĐ0-9])([A-ZĐ]{1,2})\s?(\d{6}|\d{8})(?!\d)')     # mã trong câu trả lời của LLM: không cắt từ dãy 7 / 9 chữ số
PROMPT_MA = ('Ảnh là số phát hành (số sê-ri) in trên bìa Giấy chứng nhận quyền sử dụng đất của Việt Nam: 1–2 chữ cái in hoa rồi 6 hoặc '
             '8 chữ số. Chép lại đúng từng ký tự nhìn thấy, chỉ trả lời mã, không giải thích.')
TEN_LY_DO = {**goi_y_ma.TEN_LY_DO, 'trang_noi_dung': 'Hai trang đầu không thấy bìa GCN có mã',
             'khong_doc_duoc': 'Không đọc được mã ở hai trang đầu', 'pdf_loi': 'Không mở được file PDF',
             'llm_khac': 'Model OCR đọc khác', 'tien_to_le': 'Chữ đầu mã chỉ gặp một lần trong thư mục — kiểm lại'}
TEN_TINH_TRANG = {'chua_doc': 'Chưa đọc', 'da_dung': 'Đã đúng tên', 'chac': 'Chắc', 'can_kiem': 'Cần kiểm', 'khong_ma': 'Chưa có mã',
                  'sua_tay': 'Sửa tay', 'ma_sai': 'Mã gõ sai dạng', 'trung': 'Trùng tên mới'}
DOI_DUOC = ('chac', 'can_kiem', 'sua_tay')             # tình trạng được phép đổi tên (cần kiểm: khi người dùng tick)


def chuan_ma(s):
    """'ci116241' / ' CI 116241 ' → 'CI 116241'; không đúng dạng mã GCN (1–2 chữ cái + 6 hoặc 8 chữ số) → ''."""
    m = MA_RE.fullmatch(config.nfc(s).upper())
    return f'{m[1]} {m[2]}' if m else ''


def ten_theo_ma(ma):
    """'CI 116241' → 'CI116241-GCN.pdf' (người dùng chốt 10/11/2026: mã viết liền + "-GCN" — đúng cú pháp <Mã>-GCN.pdf của
    ocr/ingest.NAME_RE nên Bước 4 nhận được)."""
    return ma.replace(' ', '') + '-GCN.pdf'


def ds_pdf(thu_muc):
    """PDF nằm ngay trong thư mục (không vào thư mục con), xếp tên kiểu tự nhiên ("9.pdf" trước "10.pdf")."""
    khoa = lambda p: [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', p.name)]
    return sorted((p for p in Path(thu_muc).iterdir() if p.is_file() and p.suffix.lower() == '.pdf'), key=khoa)


# ---------------------------------------------------------------- bộ nhớ kết quả đọc
def thu_muc_gan_nhat(moi=None):
    """Thư mục dùng lần trước trên máy này (trang điền sẵn sau F5); moi: ghi thư mục vừa dùng."""
    f = config.HE_THONG_DIR / 'doi_ten' / 'gan_nhat.txt'
    if moi is None:
        try:
            return f.read_text(encoding='utf-8').strip()
        except OSError:
            return ''
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(moi), encoding='utf-8')
    return str(moi)


def tep_kho_nho(thu_muc):
    khoa = hashlib.sha1(os.path.normcase(str(Path(thu_muc).resolve())).encode('utf-8')).hexdigest()[:16]
    return config.HE_THONG_DIR / 'doi_ten' / f'{khoa}.json'


def doc_kho_nho(thu_muc):
    """{tên file: mục đã đọc}; chưa có / file hỏng → {}."""
    try:
        d = json.loads(tep_kho_nho(thu_muc).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _luu_kho_nho(thu_muc, kho):
    f = tep_kho_nho(thu_muc)
    f.parent.mkdir(parents=True, exist_ok=True)
    tam = f.with_name(f'{f.name}.{os.getpid()}.tmp')
    tam.write_text(json.dumps(kho, ensure_ascii=False), encoding='utf-8')
    os.replace(tam, f)


def _dau(p):
    st = p.stat()
    return [st.st_size, st.st_mtime_ns]


def _con_dung(p, muc):
    return bool(muc) and muc.get('dau') == _dau(p)


# ---------------------------------------------------------------- đọc mã
def _anh_ma(img, khung):
    """JPEG cắt quanh dòng mã (khung 0–1 của doc_ma) để người xem so bằng mắt và để gửi LLM; không có khung → cả trang thu nhỏ."""
    w, h = img.size
    if khung:
        x0, y0, x1, y1 = khung
        dx, dy = (x1 - x0) * 0.25, (y1 - y0) * 0.6
        a = img.crop((int(max(0, x0 - dx) * w), int(max(0, y0 - dy) * h), int(min(1, x1 + dx) * w), int(min(1, y1 + dy) * h)))
        a.thumbnail((640, 200))
    else:
        a = img.copy()
        a.thumbnail((900, 900))
    ra = io.BytesIO()
    a.save(ra, 'JPEG', quality=85)
    return ra.getvalue()


def doc_ma_pdf(pdf, luong=None):
    """Mã GCN của một PDF → {'ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang', 'khung', 'anh' (bytes JPEG)}: trang đầu tiên
    trong SO_TRANG_THU trang đầu đọc ra mã; không trang nào ra → kết quả của trang 1 (ma None). PDF không mở được → 'pdf_loi'."""
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(str(pdf))
    except Exception:                                   # pdfium ném PdfiumError / lỗi riêng theo bản — file hỏng, có mật khẩu
        return {'ma': None, 'can_kiem': True, 'ly_do': 'pdf_loi', 'ung_vien': [], 'phieu': {}, 'trang': None, 'khung': None, 'anh': b''}
    try:
        dau = None
        for trang in range(min(SO_TRANG_THU, len(doc))):
            w, h = doc[trang].get_size()
            img = doc[trang].render(scale=CANH / max(w, h, 1.0)).to_pil().convert('RGB')
            kq = goi_y_ma.doc_ma(img, luong)
            kq = {**kq, 'trang': trang + 1, 'khung': kq.get('khung'), 'anh': _anh_ma(img, kq.get('khung'))}
            if kq['ma']:
                return kq
            dau = dau or kq
        return dau or {'ma': None, 'can_kiem': True, 'ly_do': 'pdf_loi', 'ung_vien': [], 'phieu': {}, 'trang': None, 'khung': None, 'anh': b''}
    finally:
        doc.close()


def doi_chieu_llm(anh, transcribe=None):
    """Ảnh cắt dòng mã (bytes JPEG) → mã LLM đọc ('CI 116198'), '' khi LLM trả lời nhưng không ra dạng mã, None khi LLM không trả lời
    (mất kết nối, hết hạn mức…)."""
    if transcribe is None:
        from ocr import llm_ocr
        transcribe = llm_ocr.transcribe
    fd, tam = tempfile.mkstemp(suffix='.jpg')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(anh)
        text, _ = transcribe(tam, prompt=PROMPT_MA)
    finally:
        if os.path.exists(tam):
            os.remove(tam)
    if text is None:
        return None
    m = _MA_TRONG_CAU_RE.search(config.nfc(text).upper())
    return f'{m[1]} {m[2]}' if m else ''


def doc_thu_muc(thu_muc, llm=False, tien_do=None, transcribe=None, luong=None):
    """Đọc mã các PDF chưa có trong bộ nhớ (hoặc đã đổi cỡ / mtime); llm=True: hỏi thêm LLM cho mục có ảnh cắt dòng mã mà chưa hỏi. Ghi
    bộ nhớ sau TỪNG file (ngắt giữa chừng không mất phần đã đọc); tien_do(i, n, tên) gọi trước mỗi file phải làm. LLM không trả lời
    một lần → ngừng hỏi LLM cho phần còn lại (không chờ thử lại từng file). → (bộ nhớ, số file LLM không trả lời)."""
    thu_muc = Path(thu_muc)
    tep = ds_pdf(thu_muc)
    kho = {t: m for t, m in doc_kho_nho(thu_muc).items() if (thu_muc / t).is_file()}
    can = [p for p in tep if not _con_dung(p, kho.get(p.name)) or (llm and kho[p.name].get('khung') and kho[p.name].get('llm') is None)]
    llm_hong = 0
    for i, p in enumerate(can):
        if tien_do:
            tien_do(i, len(can), p.name)
        muc = kho.get(p.name)
        if not _con_dung(p, muc):
            kq = doc_ma_pdf(p, luong)
            muc = {'dau': _dau(p), **{k: kq[k] for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang')},
                   'khung': bool(kq['khung']), 'anh': base64.b64encode(kq['anh']).decode('ascii'), 'llm': None}
        if llm and muc['khung'] and muc['llm'] is None:
            if llm_hong:
                llm_hong += 1
            else:
                muc['llm'] = doi_chieu_llm(base64.b64decode(muc['anh']), transcribe)
                llm_hong += muc['llm'] is None
        kho[p.name] = muc
        _luu_kho_nho(thu_muc, kho)
    return kho, llm_hong


# ---------------------------------------------------------------- kế hoạch đổi tên
def tien_to_le(cac_ma):
    """{tên: mã} → tập tên có chữ đầu mã chỉ gặp MỘT lần trong lô trong khi có chữ đầu khác gặp ≥ TIEN_TO_PHO_BIEN lần."""
    dem = Counter(m.split()[0] for m in cac_ma.values() if m)
    if not dem or max(dem.values()) < TIEN_TO_PHO_BIEN:
        return set()
    return {t for t, m in cac_ma.items() if m and dem[m.split()[0]] == 1}


def _de_xuat(kho):
    """Bộ nhớ → {tên: (mã đề xuất | '', cần kiểm, lý do, mô tả máy đọc)}: mã RapidOCR, so với LLM (nếu đã hỏi) và xét tiền tố lẻ. Mục có
    'chot' (mã người dùng đã duyệt ở lần đổi tên trước, kể cả mã sửa tay) → đề xuất đúng mã đó, không hỏi lại."""
    ra = {}
    for ten, m in kho.items():
        ma, kiem, ly_do, llm = m.get('ma') or '', bool(m.get('can_kiem')), m.get('ly_do') or '', m.get('llm')
        p = (m.get('phieu') or {}).get(ma) or {}
        mo_ta = f'RapidOCR: {ma} ({p.get("phieu", 0)} phiếu, điểm {p.get("diem", 0)})' if ma else 'RapidOCR: không ra mã'
        if ma and llm:
            mo_ta += f' · LLM: {llm}'
            kiem, ly_do = (False, '') if llm == ma else (True, 'llm_khac')   # khác nhau: mã đề xuất VẪN là mã RapidOCR, LLM chỉ để so sánh
        ra[ten] = [m['chot'], False, '', mo_ta, True] if m.get('chot') else [ma, kiem, ly_do, mo_ta, bool(ma and llm)]
    for t in tien_to_le({t: v[0] for t, v in ra.items()}):
        if not ra[t][1] and not ra[t][4]:                                   # mục LLM đã đọc trùng / người đã duyệt: không xét tiền tố lẻ
            ra[t][1:3] = True, 'tien_to_le'
    return {t: tuple(v[:4]) for t, v in ra.items()}


def ke_hoach(thu_muc, kho, sua=None):
    """Mỗi PDF một dòng {'ten', 'ma_may' (đề xuất), 'ma' (đang dùng), 'ten_moi', 'tinh_trang' (khóa TEN_TINH_TRANG), 'ghi_chu', 'doi',
    'nguon', 'may_doc', 'anh' (base64 JPEG | '')}. sua: {tên: {'ma': chữ người gõ, 'doi': bool ô tick}} từ bảng trên trang — gõ mã
    khác đề xuất = Sửa tay; sửa mã ở dòng chưa tick sẵn thì coi là đồng ý đổi. Mặc định chỉ dòng Chắc được tick."""
    thu_muc = Path(thu_muc)
    de_xuat = _de_xuat(kho)
    dong = []
    for p in ds_pdf(thu_muc):
        ten, muc, s = p.name, kho.get(p.name), (sua or {}).get(p.name) or {}
        d = {'ten': ten, 'ma_may': '', 'ma': '', 'ten_moi': '', 'tinh_trang': 'chua_doc', 'ghi_chu': '', 'doi': False,
             'nguon': 'Máy đọc', 'may_doc': '', 'anh': ''}
        dong.append(d)
        if not _con_dung(p, muc):
            continue
        ma, kiem, ly_do, d['may_doc'] = de_xuat[ten]
        d.update(ma_may=ma, ma=ma, anh=muc.get('anh') or '', tinh_trang='khong_ma' if not ma else 'can_kiem' if kiem else 'chac',
                 ghi_chu=(TEN_LY_DO.get(ly_do, '') + (f': {muc.get("llm")}' if ly_do == 'llm_khac' else '')) if kiem else '')
        tick_san = bool(ma) and not kiem and ten_theo_ma(ma) != ten           # dòng Chắc (chưa đúng tên) được tick sẵn trên bảng
        go = config.nfc(s['ma']) if 'ma' in s else ma
        da_sua = go.replace(' ', '').upper() != ma.replace(' ', '')
        if da_sua:
            d.update(ma=chuan_ma(go), nguon='Sửa tay', tinh_trang='sua_tay' if chuan_ma(go) else 'ma_sai' if go else 'khong_ma',
                     ghi_chu='' if chuan_ma(go) or not go else 'Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 116241')
        if d['ma']:
            d['ten_moi'] = ten_theo_ma(d['ma'])
            if d['ten_moi'] == ten:
                d.update(tinh_trang='da_dung', ghi_chu='')
        d['doi'] = True if da_sua and not tick_san else bool(s.get('doi', tick_san))
    dem = Counter(d['ten_moi'].lower() for d in dong if d['ten_moi'])
    ten_co = {d['ten'].lower() for d in dong}
    for d in dong:
        moi = d['ten_moi'].lower()
        if moi and d['tinh_trang'] != 'da_dung':
            if moi in ten_co and moi != d['ten'].lower():                    # không ghi đè: file mang tên đó đã nằm trong thư mục
                d.update(tinh_trang='trung', ghi_chu=f'Thư mục đã có file {d["ten_moi"]}')
            elif dem[moi] > 1:
                khac = [x['ten'] for x in dong if x is not d and x['ten_moi'].lower() == moi]
                d.update(tinh_trang='trung', ghi_chu=f'Cùng mã với {", ".join(khac)}')
        if d['tinh_trang'] not in DOI_DUOC:
            d['doi'] = False
    return dong


# ---------------------------------------------------------------- nhật ký + đổi tên
def doc_nhat_ky(thu_muc):
    """Dòng nhật ký (dict theo COT, mới nhất trước); chưa có file → []; file hỏng / không đúng mẫu → ValueError."""
    f = Path(thu_muc) / TEN_NHAT_KY
    if not f.exists():
        return []
    try:
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    except Exception as e:
        raise ValueError(f'{TEN_NHAT_KY} hỏng hoặc không phải file Excel — đổi tên file này để trang tạo nhật ký mới') from e
    try:
        if SHEET not in wb.sheetnames:
            raise ValueError(f'{TEN_NHAT_KY} không có sheet "{SHEET}" — đổi tên file này để trang tạo nhật ký mới')
        hang = wb[SHEET].iter_rows(values_only=True)
        dau = [config.nfc(c) for c in next(hang, ())]
        ra = [{c: config.nfc(r[dau.index(c)]) if c in dau and dau.index(c) < len(r) else '' for c in COT}
              for r in hang if r and any(v not in (None, '') for v in r)]
    finally:
        wb.close()
    return ra[::-1]


def _ghi_nhat_ky(thu_muc, dong):
    f = Path(thu_muc) / TEN_NHAT_KY
    if f.exists():
        wb = openpyxl.load_workbook(f)
        ws = wb[SHEET]
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = SHEET
        ws.append(COT)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill('solid', fgColor='DDEBF7')
        for chu_cot, rong in zip('ABCDEFGH', (20, 14, 28, 28, 14, 12, 52, 40)):
            ws.column_dimensions[chu_cot].width = rong
        ws.freeze_panes = 'A2'
    for d in dong:
        ws.append([d.get(c, '') for c in COT])
    fd, tam = tempfile.mkstemp(dir=f.parent, prefix=f'{f.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        wb.save(tam)
        os.replace(tam, f)
    finally:
        if os.path.exists(tam):
            os.remove(tam)


def doi_ten(thu_muc, cac_dong):
    """Đổi tên các dòng kế hoạch có 'doi' (os.rename trong cùng thư mục, không ghi đè), ghi mỗi dòng vào nhật ký và chuyển mục bộ nhớ
    sang tên mới kèm 'chot' = mã đã dùng. → [(tên cũ, tên mới, lỗi | '')]. Nhật ký đang mở trong Excel / hỏng → PermissionError /
    ValueError, CHƯA đổi file nào."""
    thu_muc = Path(thu_muc)
    nk = thu_muc / TEN_NHAT_KY
    if nk.exists():
        doc_nhat_ky(thu_muc)                             # hỏng / sai mẫu → ValueError trước khi đổi
        with open(nk, 'r+b'):                            # đang mở trong Excel → PermissionError trước khi đổi
            pass
    kho = doc_kho_nho(thu_muc)
    luc, may, kq, nhat_ky = datetime.now().strftime('%Y-%m-%d %H:%M:%S'), ten_may(), [], []
    for d in cac_dong:
        if not d.get('doi') or d.get('tinh_trang') not in DOI_DUOC:
            continue
        nguon, dich = thu_muc / d['ten'], thu_muc / d['ten_moi']
        loi = ''
        if not nguon.is_file():
            loi = 'không còn file này trong thư mục'
        elif dich.exists() and not os.path.samefile(nguon, dich):
            loi = 'thư mục đã có file cùng tên'
        else:
            try:
                os.rename(nguon, dich)
            except PermissionError:
                loi = 'file đang mở ở chương trình khác'
            except OSError:
                loi = 'máy không cho đổi tên file'
        if not loi and d['ten'] in kho:
            kho[d['ten_moi']] = {**kho.pop(d['ten']), 'chot': d['ma']}       # nhớ mã đã duyệt: lần sau không đề xuất lại mã máy đọc
        kq.append((d['ten'], d['ten_moi'], loi))
        nhat_ky.append({'Thời điểm': luc, 'Máy': may, 'Tên cũ': d['ten'], 'Tên mới': d['ten_moi'], 'Mã GCN': d['ma'],
                        'Nguồn mã': d['nguon'], 'Máy đọc': d['may_doc'], 'Kết quả': f'Không đổi: {loi}' if loi else 'Đã đổi'})
    if nhat_ky:
        _luu_kho_nho(thu_muc, kho)
        _ghi_nhat_ky(thu_muc, nhat_ky)
    return kq
