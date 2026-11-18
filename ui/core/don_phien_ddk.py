"""Hồ sơ đơn ĐKĐĐ trong các phiên OCR đơn của thôn (dot/ddk_<thôn>/) ở cột Theo ngày của trang Nhập đơn (18/11/2026 — người dùng:
"dựa vào data, những ngày cũ hơn thì gom vào 1 ngày, những ngày mới thì cập nhật cho đúng"; "Trước ngày 17.11 gộp 1 mục nếu không rõ
ngày tháng upload, nếu rõ thì để đúng ngày"). Chỉ xem / mở PDF, không sửa ở trang Nhập đơn.

Ngày của một hồ sơ = lúc hồ sơ vào phiên: giờ tạo thư mục ho_so/<Mã>/ (lần Bước 4 đầu tiên ghi hồ sơ đó). Lúc đó RÕ là ngày hồ sơ tới,
trừ khi thư mục được tạo ngay sau một lần chuyển hồ sơ từ phiên khác sang (manifest.json, `lan_chay` có khóa 'chuyen_tu' — chia phiên
đơn về thôn): khi đó giờ tạo thư mục chỉ là giờ chuyển → không rõ. Cột Theo ngày: rõ ngày và từ MOC trở
đi → đúng ngày, có giờ; còn lại (trước MOC, không rõ) → một mục TRUOC ("Trước 17.11"). Hồ sơ có đơn trong sổ đơn (Lưu vào hồ sơ trên
máy / đơn đã lưu trên máy chủ — cùng mã) không hiện lại: đơn đó đã có ở ngày lưu của nó.

Máy chủ giao diện (ui/api/routers/nhap_don.py: GET /da-luu) đọc thẳng thư mục phiên; máy chủ trung tâm nhận `vao_phien` do day_len
tính trên máy (PUT /api/v1/nhap/dia-ban/{id}/phien-ocr/{mã}) — trên máy chủ không còn giờ tạo thư mục. Phần thuần, không ghi gì."""

import json
import os
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

MOC = date(2026, 11, 17)
CUA_SO_CHUYEN = timedelta(minutes=10)
TRUOC = 'truoc'                                  # khóa ngày của mục gộp
NHAN_TRUOC = f'Trước {MOC:%d.%m}'
TIEN_TO = 'ddk_'                                 # config.PHIEN_DDK_TIEN_TO


def chuan(ten):
    """Khóa so tên thôn như config.chuan_tdp: NFC, gộp khoảng trắng, không phân biệt hoa / thường."""
    return ' '.join(unicodedata.normalize('NFC', str(ten or '')).split()).casefold()


def luc_tao(p):
    """Giờ tạo thư mục / file (Windows, macOS: giờ tạo thật; hệ khác: giờ sửa) → datetime theo giờ máy."""
    st = os.stat(p)
    t = getattr(st, 'st_birthtime', None)
    if t is None:
        t = st.st_ctime if os.name == 'nt' else st.st_mtime
    return datetime.fromtimestamp(t).replace(microsecond=0)


def lan_chay(manifest):
    """[(lúc bắt đầu, là lần chuyển từ phiên khác)] của manifest, cũ trước; mục hỏng bỏ qua."""
    out = []
    cac = manifest.get('lan_chay') if isinstance(manifest, dict) else None
    for x in cac if isinstance(cac, list) else []:
        try:
            out.append((datetime.fromisoformat(str(x['thoi_gian'])), bool(x.get('chuyen_tu'))))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out)


def ro_ngay(luc, cac_lan):
    """Lúc `luc` hồ sơ vào phiên có phải lúc hồ sơ tới không: thư mục tạo trong CUA_SO_CHUYEN sau một lần chuyển từ phiên khác (việc
    chép tức thì — manifest ghi lúc bắt đầu chuyển) → không. Lần OCR ghi `thoi_gian` lúc chạy XONG nên không so được theo kiểu "lần chạy
    mới nhất trước lúc đó" (đo 17/11/2026: hồ sơ OCR 12:31–12:41, lần chạy ghi 12:41:27)."""
    return not any(chuyen and t <= luc <= t + CUA_SO_CHUYEN for t, chuyen in cac_lan)


def khoa_ngay(luc, ro):
    """Khóa ngày ở cột Theo ngày: 'yyyy-mm-dd' khi rõ ngày và không trước MOC, không thì TRUOC. luc: ISO / datetime / None."""
    s = luc.isoformat() if isinstance(luc, datetime) else str(luc or '')
    try:
        ngay = date.fromisoformat(s[:10])
    except ValueError:
        return TRUOC
    return ngay.isoformat() if ro and ngay >= MOC else TRUOC


def gio(luc, ro):
    """Giờ 'HH:MM' hiện cạnh hồ sơ — chỉ khi hồ sơ nằm đúng ngày (khoa_ngay không phải TRUOC)."""
    s = luc.isoformat() if isinstance(luc, datetime) else str(luc or '')
    return s[11:16] if khoa_ngay(s, ro) != TRUOC else ''


def nhan(khoa):
    """Nhãn của một khóa ngày: TRUOC → 'Trước 17.11', 'yyyy-mm-dd' → 'dd.mm.yy' (như so_don.nhan_ngay)."""
    return NHAN_TRUOC if khoa == TRUOC else f'{khoa[8:10]}.{khoa[5:7]}.{khoa[2:4]}'


def sap_khoa(cac_khoa):
    """Khóa ngày mới nhất trước, mục TRUOC cuối."""
    cac_khoa = set(cac_khoa)
    return sorted(cac_khoa - {TRUOC}, reverse=True) + ([TRUOC] if TRUOC in cac_khoa else [])


def tom_tat(kq):
    """Họ tên + số thửa của hồ sơ từ nội dung <Mã>.json Bước 4 (phần đơn: don.ho_ten / don.thua; không có thì dòng người–thửa đầu)."""
    kq = kq if isinstance(kq, dict) else {}
    don = kq.get('don') if isinstance(kq.get('don'), dict) else {}
    ho_ten = don.get('ho_ten')
    ten = str((ho_ten.get('value') if isinstance(ho_ten, dict) else ho_ten) or '').strip()
    rows = [r for r in kq.get('rows') or [] if isinstance(r, dict)]
    if not ten:
        ten = next((str(r['H']).strip() for r in rows if r.get('H')), '')
    thua = don.get('thua')
    return {'ho_ten': ten, 'so_thua': len(thua) if isinstance(thua, list) and thua else len(rows)}


def _pdf(thu_muc, duoi):
    """File '<…> - GCN.pdf' / '<…> - GT.pdf' đầu tiên trong thư mục hồ sơ."""
    return next((p for p in sorted(thu_muc.iterdir()) if p.is_file() and p.name.lower().endswith(duoi)), None)


_NHO = {}                    # đường dẫn <Mã>.json → ((mtime, cỡ), (mã, tóm tắt)): cột Theo ngày không đọc lại JSON không đổi


def _doc_json(jp):
    st = jp.stat()
    vet = (st.st_mtime_ns, st.st_size)
    co = _NHO.get(str(jp))
    if co and co[0] == vet:
        return co[1]
    kq = json.loads(jp.read_text(encoding='utf-8'))
    ma = str(kq.get('ma_ho_so') or '').strip() if isinstance(kq, dict) else ''
    _NHO[str(jp)] = (vet, (ma, tom_tat(kq)))
    return _NHO[str(jp)][1]


def quet_phien(dot):
    """Hồ sơ của một thư mục phiên dot/<mã>/ → (đơn vị trong manifest, [{'ma', 'ho_ten', 'so_thua', 'luc', 'ro', 'gcn', 'gt'}]).
    'ma' là ma_ho_so trong <Mã>.json (như máy chủ trung tâm), 'gcn' / 'gt': Path | None. JSON hỏng / thiếu mã bỏ qua."""
    from ocr import ingest
    dot = Path(dot)
    try:
        manifest = json.loads((dot / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        manifest = {}
    cac_lan = lan_chay(manifest)
    out, da_gap = [], set()
    for jp in ingest.tim_json_ho_so(dot):
        try:
            ma, tt = _doc_json(jp)
            luc = luc_tao(jp.parent)
        except (OSError, ValueError):
            continue
        if not ma or ma in da_gap:
            continue
        da_gap.add(ma)
        out.append({'ma': ma, **tt, 'luc': luc.isoformat(), 'ro': ro_ngay(luc, cac_lan),
                    'gcn': _pdf(jp.parent, ' - gcn.pdf'), 'gt': _pdf(jp.parent, ' - gt.pdf')})
    don_vi = manifest.get('don_vi') if isinstance(manifest, dict) else ''
    return str(don_vi or ''), out


def ket_qua(dot, ma):
    """Nội dung <Mã>.json Bước 4 của hồ sơ mã `ma` trong thư mục phiên `dot` (trang Nhập đơn nạp vào form — nhap_don_form.form_ocr) →
    dict, không có → None. JSON hỏng bỏ qua như quet_phien."""
    from ocr import ingest
    for jp in ingest.tim_json_ho_so(Path(dot)):
        try:
            if _doc_json(jp)[0] == ma:
                kq = json.loads(jp.read_text(encoding='utf-8'))
                return kq if isinstance(kq, dict) else None
        except (OSError, ValueError):
            continue
    return None


def vao_phien(dot):
    """{mã hồ sơ: {'luc', 'ro'}} của một phiên — day_len gửi kèm phiên OCR lên máy chủ trung tâm."""
    return {h['ma']: {'luc': h['luc'], 'ro': h['ro']} for h in quet_phien(dot)[1]}


def cac_phien(dot_dir):
    """Thư mục các phiên đơn ĐKĐĐ (dot/ddk_*/) của địa bàn, theo tên."""
    d = Path(dot_dir)
    return sorted(p for p in d.iterdir() if p.is_dir() and p.name.startswith(TIEN_TO)) if d.is_dir() else []
