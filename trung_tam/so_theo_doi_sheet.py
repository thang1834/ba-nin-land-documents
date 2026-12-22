"""Google Sheet CỐ ĐỊNH "Sổ theo dõi theo thôn" của mỗi địa bàn để chia sẻ cho người ngoài nhóm xem (20/11/2026 — người dùng: "tạo link
ggsheets để tôi có thể share cho người khác xem"; chốt: tab Tổng hợp + mỗi thôn một tab thửa còn thiếu, chia sẻ theo Gmail chỉ xem).

Nội dung (chỉ sheet THEO DÕI — thửa của danh sách phân loại; HỒ SƠ OCR là thửa đã có hồ sơ nên không có gì "còn thiếu"):
- tab "Tổng hợp": số thửa / đã thu hồ sơ GCN/GT / đã nộp đơn ĐKĐĐ / còn thiếu / tỷ lệ xong của từng thôn, dòng Cả xã (mỗi thửa một lần),
  rồi bảng như vậy của từng thôn cũ (khi địa bàn có khai thôn cũ);
- mỗi thôn một tab (thêm tab "Chưa gán thôn" khi có): thửa CÒN THIẾU (chưa GCN, chưa đơn) của thôn đó, xếp theo tờ, thửa — kèm thôn cũ,
  tờ chung với thôn nào, chủ, địa chỉ, lý do chưa thu, ghi chú. Không đưa cột mã / phiên hồ sơ.
Chia thôn, "còn thiếu": trung_tam/theo_doi_thon.py (quy tắc Tách theo thôn của Bước 1).

Sheet nằm trên Drive tài khoản kho, cùng thư mục với Sheet Báo cáo ngày (trung_tam/bao_cao_drive.dong_bo_chung), nhận ra bằng thuộc
tính banin_so_theo_doi = id địa bàn. Bản trên Drive mang `dau` — dấu của dữ liệu làm ra nó (số dòng, id lớn nhất, giờ sửa gần nhất,
tổng phiên bản dòng của sheet THEO DÕI + thôn / tờ / thôn cũ đã khai + PHIEN_BAN của cách dựng): dấu không đổi thì không dựng lại.

Khi nào cập nhật: bấm Mở trên Google Sheets (đồng bộ ngay trong lời gọi), và luồng nền bat_dau() mỗi CHU_KY giây đưa bản mới lên cho
những địa bàn ĐÃ có Sheet (chưa ai bấm Mở thì không tạo) — người xem link thấy sổ chậm nhiều nhất vài phút. Lượt nền đó (luot) chạy
được ngoài API: timer banin-so-theo-doi-sheet (trung_tam/lich_nen.py, KT-5) — timer đã bật thì luồng trong API thôi."""

import hashlib
import io
import json
import logging
import re
import threading
import time
from datetime import datetime

from sqlalchemy import func, select

from trung_tam import bao_cao_drive as BCD
from trung_tam import cap_dia_ban as CD
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import theo_doi_thon as TT

LOG = logging.getLogger(__name__)
KHOA_DIA_BAN = 'banin_so_theo_doi'
PHIEN_BAN = 2                   # 2: cột thôn của tab Tổng hợp theo cấp xã (28/11/2026). Đổi cách dựng (cột, tab) thì tăng: mọi Sheet được dựng lại ở lượt sau
CHU_KY = 300                    # giây giữa hai lượt đồng bộ nền
TAB_TONG = 'Tổng hợp'
COT_TONG = ['Số thửa', 'Đã thu hồ sơ GCN/GT', 'Đã nộp đơn ĐKĐĐ', 'Còn thiếu', 'Tỷ lệ xong']
COT_THUA = ['Mã tờ-thửa', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'Xã 3 cấp',
            'Thôn cũ', 'Tờ chung với', 'Loại đất', 'Diện tích', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết', 'Lý do chưa thu', 'Ghi chú']
COT_SO = {'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'Diện tích'}
RONG = {'Mã tờ-thửa': 12, 'Xã 3 cấp': 16, 'Thôn cũ': 18, 'Tờ chung với': 18, 'Loại đất': 16, 'Thông tin chủ': 40,
        'Địa chỉ thửa đất chi tiết': 40, 'Lý do chưa thu': 24, 'Ghi chú': 30}


def ten(ten_xa, cap_xa=''):
    """Tên Sheet lúc tạo mới; phường: "Sổ theo dõi theo TDP — …" (config.chu_thon, 28/11/2026). Sheet đã có giữ tên."""
    return f'Sổ theo dõi theo {CD._config().chu_thon(cap_xa)} — {ten_xa}'


def dau(phien, db):
    """Dấu của dữ liệu làm ra Sheet của địa bàn `db` (đổi khi sổ / thôn đổi)."""
    _, T = TD.loi()
    so = phien.execute(select(func.count(), func.max(M.TheoDoiThua.id), func.max(M.TheoDoiThua.sua_luc),
                              func.coalesce(func.sum(M.TheoDoiThua.phien_ban), 0))
                       .where(M.TheoDoiThua.dia_ban_id == db.id, M.TheoDoiThua.tab == T.TRACKER_SHEET)).one()
    thon = phien.execute(select(M.Thon.ten, M.Thon.thu_tu, M.Thon.to_ban_do, M.Thon.thon_cu).where(M.Thon.dia_ban_id == db.id)
                         .order_by(M.Thon.thu_tu, M.Thon.id)).all()
    # cấp xã ('Xã' / 'Phường' / 'Đặc khu' / '') luôn vào dấu: chữ của Sheet theo cấp (cột "Thôn" / "TDP" / "Thôn / TDP"…) — khai / đổi
    # cấp thì Sheet dựng lại (28/11/2026; cùng lần PHIEN_BAN 2 nên xã đã có cấp không dựng lại thêm lần nào)
    goc = [PHIEN_BAN, db.ten_xa, [str(x) for x in so], [list(t) for t in thon], CD.cap_xa(db)]
    return hashlib.sha256(json.dumps(goc, ensure_ascii=False, default=str).encode('utf-8')).hexdigest()


def co_so(phien, dia_ban_id):
    _, T = TD.loi()
    return phien.execute(select(M.TheoDoiThua.id).where(M.TheoDoiThua.dia_ban_id == dia_ban_id, M.TheoDoiThua.tab == T.TRACKER_SHEET)
                         .limit(1)).first() is not None


# ------------------------------------------------------------------------------------------------------------ dựng xlsx
def _so(v):
    """Ô số (tờ, thửa, diện tích) ghi thành số để Sheets sắp / lọc đúng; '047', chữ → giữ chữ."""
    _, T = TD.loi()
    s = str(v or '').strip()
    if not T.SO_RE.match(s):
        return s or None
    return float(s) if '.' in s else int(s)


def _khoa_xep(d):
    def so(v):
        s = str(v or '').strip()
        return (0, int(s), '') if s.isdigit() else (1, 0, s)
    return so(d.get('Số tờ bản đồ')), so(d.get('Số thứ tự thửa đất')), d.get('Mã tờ-thửa') or ''


def _ten_tab(t, da_dung):
    """Tên tab hợp lệ của Excel / Sheets (≤ 31 ký tự, không []:*?/\\), không trùng tab đã có."""
    goc = re.sub(r'[\[\]:*?/\\]', '_', t).strip()[:31] or 'Thôn'
    ten_, i = goc, 2
    while ten_.casefold() in da_dung:
        hau = f' ({i})'
        ten_, i = goc[:31 - len(hau)] + hau, i + 1
    da_dung.add(ten_.casefold())
    return ten_


def dung_xlsx(phien, db, bay_gio=None):
    """Sheet của địa bàn dưới dạng xlsx (bytes) — Drive đổi thành Google Sheet khi tải lên."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    _, T = TD.loi()
    import excel_io                             # scripts/ (TD.loi đặt đường dẫn): chữ '=…' của sổ / tên thôn ghi là ô chữ, không thành công thức
    bay_gio = bay_gio or datetime.now(SS.GIO_VN)
    pt = TT.PhanThon(phien, db.id)
    cfg = CD._config()
    t_nho, ca = cfg.chu_thon(pt.cap_xa), cfg.chu_ca_xa(pt.cap_xa)      # phường: TDP, cả phường
    # chỉ đọc đúng các ô cần (sổ một xã ~30.000 dòng): tờ + hai cờ của mọi dòng; đủ cột của tab thôn chỉ cho dòng còn thiếu
    g, dk = M.TheoDoiThua.gia_tri, (M.TheoDoiThua.dia_ban_id == db.id, M.TheoDoiThua.tab == T.TRACKER_SHEET)
    hang = [(to, to3, bool(gcn), bool(don)) for to, to3, gcn, don in phien.execute(
        select(g[TT.COT_TO].astext, g[TT.COT_TO3].astext, M.TheoDoiThua.da_nop_gcn, M.TheoDoiThua.da_nop_don).where(*dk))]
    cot_doc = list(dict.fromkeys([*COT_THUA, TT.COT_TO3]))
    ds = [dict(zip(cot_doc, h)) for h in phien.execute(
        select(*[g[c].astext for c in cot_doc]).where(*dk, M.TheoDoiThua.da_nop_gcn.is_(False), M.TheoDoiThua.da_nop_don.is_(False))
        .order_by(M.TheoDoiThua.thu_tu, M.TheoDoiThua.id))]
    dam, nen = Font(bold=True), PatternFill('solid', fgColor='EEEEEE')

    wb = Workbook()
    ws = wb.active
    ws.title = TAB_TONG
    ws.append([f'SỔ THEO DÕI THEO {t_nho.upper()} — {db.ten_xa.upper()}'])
    ws['A1'].font = Font(bold=True, size=13)
    ws.append([f'Cập nhật lúc {bay_gio:%H:%M %d/%m/%Y}. Còn thiếu = chưa thu hồ sơ GCN/GT và chưa nộp đơn ĐKĐĐ. Thửa ở tờ chung của '
               f'nhiều {t_nho} được tính cho mọi {t_nho} có tờ đó.'])

    def bang(tieu_de, nhom, ca_xa=None):
        ws.append([])
        ws.append([tieu_de, *COT_TONG])
        for c in ws[ws.max_row]:
            c.font, c.fill = dam, nen
        for n in nhom + ([ca_xa] if ca_xa else []):
            ws.append(excel_io.dong_chu(ws, [n['ten'], n['tong'], n['gcn'], n['don'], n['thieu'],
                                             (n['tong'] - n['thieu']) / n['tong'] if n['tong'] else None]))
            ws.cell(ws.max_row, 6).number_format = '0.0%'
        if ca_xa:
            for c in ws[ws.max_row]:
                c.font = dam

    tong = len(hang)
    gcn_, don_ = sum(h[2] for h in hang), sum(h[3] for h in hang)
    ca_xa = {'ten': f'{ca[:1].upper()}{ca[1:]} (mỗi thửa một lần)', 'tong': tong, 'gcn': gcn_, 'don': don_, 'thieu': sum(not h[2] and not h[3] for h in hang)}
    theo_thon = pt.dem(hang, 'thon') if pt.co() else []
    bang({'Xã': 'Thôn', 'Phường': 'TDP'}.get(pt.cap_xa, 'Thôn / TDP'), theo_thon, ca_xa)
    if pt.co('thon_cu'):
        bang('Thôn cũ', pt.dem(hang, 'thon_cu'))
    ws.column_dimensions['A'].width = 30
    for i in range(2, 2 + len(COT_TONG)):
        ws.column_dimensions[get_column_letter(i)].width = 18

    # mỗi thôn một tab: thửa còn thiếu của thôn đó
    phan = {n['ten']: [] for n in theo_thon}
    for d in ds:                                # chỉ dòng còn thiếu (chưa nộp GCN, chưa nộp đơn)
        nhom = pt.nhom(d.get(TT.COT_TO), d.get(TT.COT_TO3), 'thon') if pt.co() else {pt.chua_gan('thon'): []}
        for t, kem in nhom.items():
            phan.setdefault(t, []).append({**d, 'Thôn cũ': ', '.join(kem), 'Tờ chung với': ', '.join(x for x in nhom if x != t)})
    da_dung = {TAB_TONG.casefold()}
    for t, dong in phan.items():
        if not dong and t == pt.chua_gan('thon'):
            continue
        w = wb.create_sheet(_ten_tab(t, da_dung))
        w.append(['STT', *COT_THUA])
        for c in w[1]:
            c.font, c.fill = dam, nen
            c.alignment = Alignment(wrap_text=True, vertical='center')
        for i, d in enumerate(sorted(dong, key=_khoa_xep), 1):
            w.append(excel_io.dong_chu(w, [i, *[_so(d.get(c)) if c in COT_SO else (str(d.get(c) or '') or None) for c in COT_THUA]]))
        w.freeze_panes = 'C2'
        w.auto_filter.ref = f'A1:{get_column_letter(1 + len(COT_THUA))}{max(1, w.max_row)}'
        w.column_dimensions['A'].width = 6
        for i, c in enumerate(COT_THUA, 2):
            w.column_dimensions[get_column_letter(i)].width = RONG.get(c, 11)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ------------------------------------------------------------------------------------------------------------ đồng bộ
def dong_bo(dr, phien, db):
    """Sheet của địa bàn mang đúng dữ liệu hiện có (dựng + tải lên khi dấu đổi; chưa có thì tạo) → id Sheet."""
    return BCD.dong_bo_chung(phien.get_bind().engine, dr, KHOA_DIA_BAN, db.id, db.ten_xa, ten(db.ten_xa, CD.cap_xa(db)),
                             lambda: (dau(phien, db), lambda: dung_xlsx(phien, db)))


def dong_bo_neu_co(app, dr, dia_ban_id):
    """Lượt nền cho một địa bàn: chỉ khi địa bàn ĐÃ có Sheet (đã có người bấm Mở) → id Sheet, không thì None."""
    if not BCD.co_sheet(app.state.engine, dr, KHOA_DIA_BAN, dia_ban_id):
        return None
    with app.state.nha_may_phien() as phien:
        db = phien.get(M.DiaBan, dia_ban_id)
        return dong_bo(dr, phien, db) if db is not None and co_so(phien, dia_ban_id) else None


def chay_mot_luot(app):
    """Đồng bộ mọi địa bàn có sổ và đã có Sheet. Lỗi của một địa bàn không chặn địa bàn sau. → {id địa bàn: id Sheet | None}."""
    if getattr(app.state, 'drive_kho', None) is None:
        return {}
    dr = app.state.drive_kho()
    with app.state.nha_may_phien() as phien:
        ds = phien.execute(select(M.TheoDoiThua.dia_ban_id).distinct().order_by(M.TheoDoiThua.dia_ban_id)).scalars().all()
    out = {}
    for id_ in ds:
        try:
            out[id_] = dong_bo_neu_co(app, dr, id_)
        except Exception:                       # Drive chậm / token hết hiệu lực: lượt sau thử lại
            LOG.warning('Không đưa được Sổ theo dõi theo thôn của địa bàn %s lên Google Sheet', id_, exc_info=True)
            out[id_] = None
    return out


def chay_rust():
    """BANIN_LENH_RUST có drive-sheet: lượt này do `banin-may-chu kho-drive sheet so-theo-doi` làm (cùng Sheet, cùng dấu, cùng sheet_nho —
    rust/README.md mục Đồng bộ Sheet) → mã thoát; None (tắt, nhường) → bản Python làm lượt này."""
    from trung_tam import kho_drive as KD
    return KD.chay_rust(['sheet', 'so-theo-doi'], lenh='drive-sheet')


def luot(app):
    """Một lượt nền: bản Rust (chay_rust) làm được thì thôi, không thì chay_mot_luot — luồng nền _vong và timer (`python -m
    trung_tam.lich_nen so-theo-doi-sheet`, KT-5) cùng gọi."""
    if chay_rust() != 0:
        chay_mot_luot(app)


def _vong(app):
    from trung_tam import lich_nen
    while True:
        time.sleep(CHU_KY)
        try:
            if app.state.nen.la_minh() and not lich_nen.da_bat_timer('so-theo-doi-sheet'):     # timer đã bật: lượt do nó chạy
                luot(app)
        except Exception:                       # CSDL mất kết nối…: lượt sau thử lại, luồng không chết
            LOG.exception('Sổ theo dõi theo thôn: lượt đồng bộ Google Sheet hỏng')


def bat_dau(app):
    """Bật luồng nền đồng bộ (daemon: tắt theo tiến trình); nhiều tiến trình cùng bật thì chỉ một làm (app.state.nen)."""
    threading.Thread(target=_vong, args=(app,), name='so_theo_doi_sheet', daemon=True).start()
