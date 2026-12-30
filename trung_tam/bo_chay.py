"""Bộ chạy Bước 5 trên máy chủ trung tâm: dựng một VÙNG TẠM có đúng cây data/ mà scripts/5_export_ocr_report.py đọc — từ CSDL — rồi
chạy script đó KHÔNG ĐỔI (GTDD_DATA_ROOT trỏ vào vùng tạm), cất báo cáo vào kho tệp. Nhờ vậy báo cáo trên máy chủ ra đúng như bản
Windows: mọi quy tắc (ghép bảng rà soát, đạt chuẩn C/D/I/J, quy đổi tờ, danh sách đã làm, sổ bàn giao, DoiChieu, kiểm công thức bằng
LibreOffice) vẫn là mã của Bước 5.

Vùng tạm <gốc>/data/<tỉnh>/<xã>/:
  dia_ban.json            dia_ban.cau_hinh (nguyên dia_ban.json đã nhập) — "da_lam" trỏ về file dựng lại bên dưới
  thon.json               từ bảng thon (tên theo thứ tự, tờ bản đồ, thôn cũ)
  dau_vao/excel/<Biểu 1>  danh sách đã làm dựng lại từ bảng da_lam_dong: mỗi dòng đặt ĐÚNG số dòng của file gốc, không công thức
                          (khỏi chờ LibreOffice tính lại file gốc 10–20 giây)
  ban_giao/handover_count.xlsx   sổ bàn giao từ bảng ban_giao (ban_giao.ledger_bytes)
  dot/<phiên>/manifest.json, tong_ket.json, ho_so/<Mã>/<Mã>.json   từ phien_ocr + ho_so
  dot/<phiên>/<bảng rà soát>.xlsx   từ ra_soat_dong (review.write_review rồi update_review trạng thái + ghi chú người kiểm)
  theo_doi/THEO_DOI_GCN.xlsx        sổ theo dõi từ bảng theo_doi_thua (theo_doi.dung_file); Bước 5 đánh dấu lên file này, xong thì
                          những ô nó đổi được đưa lại vào CSDL (theo_doi.ap_tu_file). Địa bàn chưa có sổ trong CSDL → --khong-cap-nhat-so
  thong_bao/so_thong_bao.json       sổ số Thông báo kết quả đăng ký đã cấp (scripts/thong_bao_kq.py), dựng lại từ "thong_bao"."cap" trong
                          file kiểm của mọi báo cáo đã cất của địa bàn — lần xuất sau không cấp trùng số (16/11/2026)
  dot/<phiên>/ho_so/<Mã>/<file GCN / GT>.pdf   CHỈ khi việc có `xuat_ho_so` (17/11/2026 — ô Xuất kèm hồ sơ GCN/GT như Bước 5 trên máy):
                          tệp của kho tệp đặt vào bằng liên kết (không chép), chỉ hồ sơ có dòng Đã kiểm — đoạn dưới
Việc có `thong_bao` → Bước 5 --thong-bao; file Word thông báo cất kho tệp cạnh báo cáo (kiem["thong_bao"]["tep_id"], tải ở
GET /api/v1/bao-cao/{id}/thong-bao).

Xuất kèm hồ sơ GCN / GT (17/11/2026): việc có `tham_so.xuat_ho_so` ('theo-ho-so' | 'chung') → Bước 5 chạy thêm `--xuat-ho-so <cách>`
như ui/core/commands.py dựng. Bước 5 tìm file theo manifest của phiên (file_dossier) rồi chép vào <tên báo cáo>_ho_so/ cạnh báo cáo — đặt
tên, xếp thư mục, đơn ĐKĐĐ theo cột C vẫn là mã của nó. Vùng tạm phải có sẵn các file đó: pdf_ho_so hỏi chính file_dossier xem Bước 5 sẽ
tìm đường dẫn nào, đối với ho_so_tep của máy chủ, rồi keo_pdf đặt tệp của kho vào đúng chỗ bằng LIÊN KẾT (cứng; khác ổ đĩa thì mềm;
cuối cùng mới chép) — không tốn chỗ. Chỉ kéo hồ sơ có ít nhất một dòng Đã kiểm trong bảng (dòng khác không bao giờ đạt chuẩn nên không
vào báo cáo); lọc tiếp theo Phạm vi / danh sách đã làm là việc của Bước 5. Tệp đã rời bộ đệm được tải về từ Drive SO_LUONG_KEO tệp một
lúc (24/11/2026: báo cáo cả xã kèm hồ sơ cần 4.493 tệp / 7,8 GB, tải lần lượt mất hơn 2 giờ); trong lúc kéo, việc được gia hạn thuê và
mang câu "lấy hồ sơ GCN/GT từ kho: i/N tệp" (NHIP_BAO_GIAY giây một lần) — trước đây việc quá hạn thuê 30 phút giữa chừng, trang báo
"mất liên lạc" dù vẫn đang chạy; việc bị hủy thì dừng kéo ở lần báo kế. Thư mục Bước 5 xếp xong KHÔNG cất thành ZIP: mọi file trong
đó là bản chép của tệp kho đang giữ (cùng sha256), nên chỉ cất DANH SÁCH [đường dẫn, sha256, số byte] (một file JSON nhỏ trong kho tệp,
kiem["xuat_ho_so"]["tep_id"]); ZIP dựng dạng luồng từ danh sách đó mỗi lần tải (routers/bao_cao.py). Vùng tạm — kể cả bản chép của
Bước 5 — xóa khi việc kết thúc, xong hay lỗi.

Báo cáo GOM nhiều phiên của địa bàn (17/11/2026 — "(cả xã)" + ô Kèm đơn ĐKĐĐ như Bước 5 trên máy): việc không gắn một phiên mà mang
`tham_so.cac_phien` (mã các phiên: ocr_<thôn> của các thôn chọn, rồi ddk_<thôn> khi kèm đơn — phien_cua_thon). Vùng tạm có đủ dot/<phiên>/
của từng phiên (mỗi phiên bảng ra_soat.xlsx), Bước 5 nhận `--dot <phiên 1> <phiên 2> …` đúng như giao diện trên máy dựng lệnh
(ui/core/commands.py), báo cáo ra bao_cao_ocr/ của địa bàn trong vùng tạm rồi cất kho tệp với `bao_cao.phien_ocr_id` trống,
`bao_cao.cac_phien` = các phiên đã gom, tên trong sổ bàn giao bao_cao_ocr/<tên file>.

Đánh dấu đã bàn giao khi xuất xong (CN-4, 29/11/2026): việc có `tham_so.ban_giao` ({ngay?, ghi_chu?} — ô tích ở hộp Báo cáo Bước 5,
mặc định tắt: xuất báo cáo CHƯA là bàn giao, docs/nghiep-vu/06-quy-tac-nghiep-vu.md BR-22) → cùng giao dịch lưu báo cáo, mọi hồ sơ
BIEU 01 của báo cáo vào sổ bàn giao như nút Đánh dấu đã bàn giao (so_sach.danh_dau, người = người xếp việc, máy "Máy chủ"; ngày trống
= hôm nay theo giờ Việt Nam) — trừ báo cáo không có hồ sơ nào hay chưa đạt kiểm công thức (để người xem lại rồi bấm tay), người xếp
việc hết quyền sửa lúc việc chạy; đánh dấu hỏng (savepoint) không làm mất báo cáo.
ket_qua.ban_giao = {so_ho_so, ngay} | {bo_qua: câu}.

Việc `bao_cao` của hàng đợi (trung_tam/viec.py) do tiến trình `python -m trung_tam.lam_viec` thực hiện bằng lam_bao_cao()."""

import importlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import openpyxl
from sqlalchemy import func, select

from trung_tam import dong_bo, lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import viec as V
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import LoiApi

GOC_DU_AN = Path(__file__).resolve().parent.parent
LOAI_VIEC = 'bao_cao'
BANG_MAC_DINH = 'ra_soat.xlsx'
PHAM_VI = {'chua-ban-giao': (), 'tat-ca': ('--ke-ca-da-ban-giao',), 'sua-sau-ban-giao': ('--chi-sua-sau-ban-giao',)}
XUAT_HO_SO = ('theo-ho-so', 'chung')        # tham_so.xuat_ho_so — hai cách của ô Xuất kèm hồ sơ GCN/GT (Bước 5 --xuat-ho-so)
DU_PHONG_DIA = 500 * 1024 * 1024            # chỗ trống phải còn trên đĩa của vùng tạm sau khi Bước 5 chép xong gói hồ sơ
GIAY_THUE = 1800                    # thuê lúc nhận; kéo hồ sơ báo đều kèm gia hạn, ngay trước Bước 5 gia hạn một lần (script ≤ HAN_SCRIPT)
HAN_SCRIPT = 1500
SO_LUONG_KEO = 6                    # số tệp tải từ Drive cùng lúc khi kéo hồ sơ (như kho_drive.SO_LUONG khi đưa lên)
NHIP_BAO_GIAY = 10                  # kéo hồ sơ: báo tiến độ + gia hạn thuê cách nhau ít nhất chừng này giây
CAU_CHAY_BUOC_5 = 'dựng báo cáo Excel'
COT_BIEU_1 = {'ma': 3, 'chu': 8, 'to': 22, 'thua': 23, 'dia_chi': 24}      # vị trí cột như mẫu BIEU 01 thật
nhat_ky_may = logging.getLogger('trung_tam.bo_chay')


class KhongChayDuoc(Exception):
    """Không xuất được báo cáo — thông điệp là câu cho người dùng. `nhat_ky`: phần cuối nhật ký của Bước 5 (khi nó đã chạy), cất vào
    việc để quản trị viên xem lý do — Bước 5 dừng vì lỗi chương trình thì câu cho người dùng không nói được gì."""

    def __init__(self, cau, nhat_ky=''):
        super().__init__(cau)
        self.nhat_ky = nhat_ky


# ------------------------------------------------------------------------------------------------------------ dựng vùng tạm
def so_thong_bao(phien, dia_ban_id):
    """Số Thông báo kết quả đăng ký đã cấp của địa bàn: "thong_bao"."cap" (số cấp mới) và "giu_so" (số của lần xuất trước dùng lại —
    18/11/2026) trong file kiểm của mọi báo cáo đã cất, theo thứ tự cất; một số trùng nhiều báo cáo chỉ giữ một mục."""
    cap, da = [], set()
    for (kiem,) in phien.execute(select(M.BaoCao.kiem).where(M.BaoCao.dia_ban_id == dia_ban_id).order_by(M.BaoCao.id)):
        tb = (kiem or {}).get('thong_bao') or {}
        for c in [*(tb.get('cap') or []), *(tb.get('giu_so') or [])]:
            if isinstance(c, dict) and (k := (c.get('nam'), c.get('so'), c.get('ma'))) not in da:
                da.add(k)
                cap.append(c)
    return cap


def ghi_bieu_1(duong, dl):
    """Danh sách đã làm (da_lam.DaLam dựng từ CSDL) → file BIEU 01 tối giản mà da_lam.doc_file đọc lại ra đúng danh sách đó: tiêu đề
    ở dòng 1, mỗi dòng dữ liệu đặt đúng số dòng `dong` của file gốc (log Bước 5 "dòng N" vẫn dò được trong file thật)."""
    _, _, da_lam = SS.loi()
    import excel_io                             # scripts/ (SS.loi đặt đường dẫn)
    theo_dong = {}
    for nhom in (dl.code, dl.sheet_parcel):
        for ds in nhom.values():
            for d in ds:
                theo_dong[d['dong']] = d
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = dl.sheet
    for khoa, tieu_de in (('ma', da_lam.CODE_COLUMN), ('chu', da_lam.OWNER_COLUMN), ('to', da_lam.MAP_SHEET_COLUMN), ('thua', da_lam.PARCEL_COLUMN),
                          ('dia_chi', da_lam.ADDRESS_COLUMN)):
        ws.cell(1, COT_BIEU_1[khoa]).value = tieu_de
    for dong, d in sorted(theo_dong.items()):
        to, _, thua = (d['to_thua'] or '').partition('_')
        for khoa, v in (('ma', d['ma'] or None), ('chu', d.get('chu')), ('to', to or None), ('thua', thua or None), ('dia_chi', d.get('dia_chi'))):
            if v not in (None, ''):                 # mã / chủ / địa chỉ '=…' là ô chữ: da_lam đọc lại đúng chữ, không ra ô trống
                excel_io.set_text(ws.cell(dong, COT_BIEU_1[khoa]), v)
    duong.parent.mkdir(parents=True, exist_ok=True)
    wb.save(duong)


def _ghi_json(duong, noi_dung):
    duong.parent.mkdir(parents=True, exist_ok=True)
    duong.write_text(json.dumps(noi_dung, ensure_ascii=False), encoding='utf-8')


def _ngay_json(r):
    """Dòng máy đọc trong JSON hồ sơ ghi ngày dạng 'yyyy-mm-dd' → date (như _restore_dates của Bước 5)."""
    r = dict(r)
    for k in ('D', 'J'):
        v = r.get(k)
        if isinstance(v, str) and len(v) == 10 and v[4] == '-':
            try:
                r[k] = date.fromisoformat(v)
            except ValueError:
                pass
    return r


def dung_dia_ban(phien, goc, dia_ban, bieu_1=True):
    """Phần địa bàn của vùng tạm (dùng chung Bước 5 và Bước 4 trên máy thợ): dia_ban.json (+ Biểu 1 dựng lại, "da_lam" trỏ về nó),
    thon.json → bảng đường dẫn config.paths của địa bàn trong vùng tạm. bieu_1=False: chỉ hai file json (ghi sổ nền đọc danh sách đã
    làm thẳng từ CSDL)."""
    cfg, _, _ = SS.loi()
    dd = cfg.paths(goc, dia_ban.ma)
    cau_hinh = {k: v for k, v in (dia_ban.cau_hinh or {}).items() if k != 'da_lam'}
    dl, ng = SS.doc_da_lam(phien, dia_ban.id) if bieu_1 else (None, None)
    if dl is not None:
        ghi_bieu_1(Path(dd['INPUT_EXCEL']) / ng.ten, dl)
        cau_hinh['da_lam'] = {'file': ng.ten, 'sheet': dl.sheet}
    _ghi_json(Path(dd['LOCALITY_PATH']), cau_hinh)
    thon = phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == dia_ban.id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars().all()
    _ghi_json(Path(dd['VILLAGE_PATH']), {'thon': [t.ten for t in thon], 'to_ban_do': {t.ten: t.to_ban_do for t in thon if t.to_ban_do},
                                      'thon_cu': {t.ten: t.old_village for t in thon if t.old_village}})
    return dd


def ghi_ho_so_json(phien, po, thu_muc_dot, chi_ma=None):
    """JSON hồ sơ của phiên `po` → <thư mục phiên>/ho_so/<Mã>/<Mã>.json (chi_ma: chỉ các mã này) → {mã: {_id dòng máy đọc: dòng}}
    (dòng máy đọc theo ID, như Bước 5 đánh — để điền cột bảng gốc không có)."""
    from ocr import ingest
    may_doc = {}
    cau = select(M.HoSo.ma, M.HoSo.ket_qua).where(M.HoSo.phien_ocr_id == po.id)
    if chi_ma is not None:
        cau = cau.where(M.HoSo.ma.in_(list(chi_ma)))
    for ma, ket_qua in phien.execute(cau):
        _ghi_json(ingest.result_dossier_folder(thu_muc_dot, ma) / f'{ingest.safe_stem(ma)}.json', ket_qua)
        _gom_may_doc(may_doc, ma, ket_qua)
    return may_doc


def _gom_may_doc(may_doc, ma, ket_qua):
    for n, r in enumerate(ket_qua.get('rows') or [], 1):
        may_doc[r.get('_id') or f'{ket_qua.get("ma_ho_so") or ma}#{n}'] = _ngay_json(r)


def _dong_du_cot(ban_ghi, may_doc):
    """Bản ghi của bảng → dòng đủ cột theo thứ tự bảng xlsx gốc: cột bảng gốc không có (RS.KHONG_COT) điền giá trị máy đọc."""
    dong = []
    for b in sorted(ban_ghi, key=lambda b: b.id):
        d = RS.dong_tu_ban_ghi(b)
        for c in b.may.get(RS.KHONG_COT, ()):
            d[c] = may_doc.get(b.ma_dong, {}).get(c, '')
        dong.append(d)
    return dong


def may_doc_cua_bang(phien, po, ban_ghi):
    """{_id dòng máy đọc: dòng} của phiên để điền cột bảng gốc không có — chỉ đọc JSON hồ sơ khi bảng có dòng thiếu cột (bảng cũ)."""
    may_doc = {}
    if any(b.may.get(RS.KHONG_COT) for b in ban_ghi):
        for ma, ket_qua in phien.execute(select(M.HoSo.ma, M.HoSo.ket_qua).where(M.HoSo.phien_ocr_id == po.id)):
            _gom_may_doc(may_doc, ma, ket_qua)
    return may_doc


def dong_nhu_buoc_5(phien, po, bang, ban_ghi=None):
    """Dòng của bảng rà soát đúng như Bước 5 sẽ đọc từ file xlsx của vùng tạm — không ghi file nào. Để tính dấu nội dung hồ sơ
    (ban_giao.content_fingerprints) khớp với dấu Bước 5 ghi vào sổ bàn giao lúc xuất: hồ sơ đã bàn giao mà dấu lệch = bảng bị sửa sau bàn giao."""
    if ban_ghi is None:
        ban_ghi = RS.doc_bang(phien, po.id, bang)
    _, review = RS.loi()
    dong = _dong_du_cot(ban_ghi, may_doc_cua_bang(phien, po, ban_ghi))
    for d in dong:              # mỗi ô qua đúng đường ghi rồi đọc lại của bảng (như review.already_reviewed): 100 → 100.0, ngày, ô trống…
        for c, _ in review.DATA_COLUMNS:
            if c in d:
                d[c] = review._norm_read(c, review.clean(review._cell_value(c, d[c])))
    return dong


def ghi_bang(phien, po, bang, tep_bang, may_doc, ban_ghi=None):
    """Bảng rà soát `bang` của phiên trong CSDL → file xlsx `tep_bang` (review.write_review rồi update_review trạng thái + ghi chú
    người kiểm) → số dòng. Thứ tự dòng như bảng xlsx gốc (dòng nhập theo thứ tự file, dòng thêm sau ở cuối = thứ tự id). Cột bảng gốc
    không có (RS.KHONG_COT) = "giữ giá trị máy đọc": bảng dựng lại có đủ cột nên ô đó điền đúng giá trị máy đọc (may_doc)."""
    if ban_ghi is None:
        ban_ghi = RS.doc_bang(phien, po.id, bang)
    return ghi_tep_bang(tep_bang, _dong_du_cot(ban_ghi, may_doc))


def dong_de_keo(phien, po, bang):
    """Dòng của bảng rà soát như ghi_bang ghi ra file (đủ cột, thứ tự bảng gốc) — cho day_len --keo-ra-soat ghi lại ở máy quản trị bằng
    ghi_tep_bang. [] khi bảng không có dòng."""
    ban_ghi = RS.doc_bang(phien, po.id, bang)
    return _dong_du_cot(ban_ghi, may_doc_cua_bang(phien, po, ban_ghi))


def ghi_tep_bang(tep_bang, dong):
    """Dòng bảng (dạng review.read_review(full=True)) → file xlsx rà soát `tep_bang` → số dòng."""
    ra_soat, review = RS.loi()
    Path(tep_bang).parent.mkdir(parents=True, exist_ok=True)
    review.write_review(tep_bang, [ra_soat.hang_cho_canh_bao(d) for d in dong], [], {})
    da_sua = {d['_id']: {'_trang_thai': d['_trang_thai'], '_ghi_chu': d['_ghi_chu_kiem']} for d in dong
              if d['_trang_thai'] != review.STATUS_PENDING or d['_ghi_chu_kiem']}
    if da_sua:
        review.update_review(tep_bang, da_sua)
    return len(dong)


def phien_cua_thon(phien, dia_ban_id):
    """Phiên của từng thôn của địa bàn cho báo cáo gom "(cả xã)" — như Bước 5 --ca-xa / thẻ Bước 5 của giao diện trên máy: mỗi thôn
    (thứ tự bảng thon) phiên OCR ocr_<thôn> và phiên đơn ĐKĐĐ ddk_<thôn>, chỉ nhận phiên Bước 4 đã xong (có manifest + tổng kết) →
    [(tên thôn, PhienOcr | None, PhienOcr | None)]."""
    cfg, _, _ = SS.loi()
    co = {p.ma: p for p in phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban_id)).scalars()
          if p.manifest is not None and p.tong_ket is not None}
    kq = []
    for (ten,) in phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == dia_ban_id).order_by(M.Thon.thu_tu, M.Thon.id)):
        try:
            kq.append((ten, co.get(cfg.ocr_session_of(ten)), co.get(cfg.dkdd_session_of(ten))))
        except ValueError:                                            # tên thôn không đặt được mã phiên: không có phiên nào của nó
            kq.append((ten, None, None))
    return kq


def pdf_ho_so(phien, po, cac_ma):
    """File GCN / GT mà Bước 5 --xuat-ho-so sẽ tìm cho các hồ sơ `cac_ma` của phiên — chọn bằng chính hàm của Bước 5 (file_dossier: mục
    manifest 'ok', loại GCN / GT, đường dẫn tính từ ho_so/ của phiên) — đối với tệp máy chủ đang giữ (ho_so_tep, theo thư mục hồ sơ +
    tên file) → [(mã hồ sơ, đường dẫn tính từ ho_so/, sha256, số byte)]. File manifest ghi mà máy chủ chưa từng nhận thì không có ở
    đây: Bước 5 không thấy nó trong vùng tạm và tự báo "không còn trên đĩa"."""
    SS.loi()                                                          # thêm scripts/ vào sys.path
    from ocr import ingest
    buoc_5 = importlib.import_module('5_export_ocr_report')           # tên file bắt đầu bằng số: không import thường được

    def nfc(s):
        return unicodedata.normalize('NFC', str(s))
    dang_giu = {(nfc(ingest.dossier_folder_name(ma)), nfc(ten)): (sha256, co) for ma, ten, sha256, co in phien.execute(
        select(M.HoSo.ma, M.HoSoTep.ten, M.Tep.sha256, M.Tep.co).join(M.HoSoTep, M.HoSoTep.ho_so_id == M.HoSo.id)
        .join(M.Tep, M.Tep.id == M.HoSoTep.tep_id).where(M.HoSo.phien_ocr_id == po.id))}
    co = []
    for ma, ds in buoc_5.file_dossier(po.manifest or {}, Path(), cac_ma).items():
        for duong in ds:
            # Bước 4 luôn ghi <thư mục hồ sơ>/<tên file>; đường dẫn dạng khác (tuyệt đối, có '..') không bao giờ thành đích trong vùng tạm
            dung_dang = len(duong.parts) == 2 and not duong.anchor and '..' not in duong.parts
            tep = dang_giu.get((nfc(duong.parent.name), nfc(duong.name))) if dung_dang else None
            if tep is not None:
                co.append((ma, duong, *tep))
    return co


def _dat_tep(nguon, dich):
    """Đặt một tệp của kho vào vùng tạm mà không tốn chỗ: liên kết cứng (cùng ổ đĩa), không được thì liên kết mềm (Linux, khác ổ), cuối
    cùng mới chép. Bước 5 chỉ đọc file này; xóa vùng tạm chỉ gỡ liên kết — tệp trong kho còn nguyên."""
    dich.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(nguon, dich)
    except OSError:
        try:
            os.symlink(nguon, dich)
        except OSError:
            shutil.copyfile(nguon, dich)


def _keo_mot(kho, sha256, cac_dich):
    """Một tệp của kho → đặt vào mọi chỗ cần nó trong vùng tạm. False: tệp không còn trong kho."""
    try:
        nguon = kho.mo(sha256)                                        # kho có Drive: tệp đã rời bộ đệm được tải về ở đây
    except KhongCoTep:
        return False
    for dich in cac_dich:
        _dat_tep(nguon, dich)
    return True


def _so(n):
    return f'{n:,}'.replace(',', '.')


def keo_pdf(kho, goc, can, bao=None):
    """Đặt PDF hồ sơ vào vùng tạm cho Bước 5 --xuat-ho-so. can: [(đường dẫn đích, sha256, số byte)]. Tệp không còn trong kho thì bỏ
    (Bước 5 sẽ báo "không còn trên đĩa"); tệp đã rời bộ đệm (kho có Drive) tải về SO_LUONG_KEO tệp một lúc. Chỗ trống: Bước 5 CHÉP các
    file sang thư mục xuất (đĩa của vùng tạm) và tệp phải tải về nằm lại trong kho (đĩa của kho tệp) — mỗi đĩa cần phần của nó +
    DU_PHONG_DIA, không đủ → KhongChayDuoc trước khi kéo tệp nào. bao(câu): báo tiến độ lúc bắt đầu, NHIP_BAO_GIAY giây một lần và lúc
    xong (lam_bao_cao gia hạn thuê kèm câu đó); nó ném lỗi (việc bị hủy) thì thôi tải phần còn lại."""
    tong = sum(co for _, _, co in can)
    theo_tep = {}
    for dich, sha256, co in can:
        theo_tep.setdefault(sha256, ([], co))[0].append(dich)
    tai = sum(co for sha256, (_, co) in theo_tep.items() if not kho.duong(sha256).is_file())
    goc.mkdir(parents=True, exist_ok=True)
    can_cho = {goc: tong}
    if tai:
        dia_kho = goc if os.stat(goc).st_dev == os.stat(kho.goc).st_dev else kho.goc
        can_cho[dia_kho] = can_cho.get(dia_kho, 0) + tai
    if any(shutil.disk_usage(d).free < n + DU_PHONG_DIA for d, n in can_cho.items()):
        raise KhongChayDuoc(f'Máy chủ không đủ chỗ trống để xuất kèm hồ sơ GCN/GT (cần khoảng {(tong + tai) // (1024 * 1024) + 1} MB) — '
                            'chọn "Không xuất" ở ô Xuất kèm hồ sơ GCN/GT rồi xuất lại, và báo quản trị viên.')
    so_tep, xong, thieu = len(theo_tep), 0, 0
    if bao and so_tep:
        bao(f'lấy hồ sơ GCN/GT từ kho: 0/{_so(so_tep)} tệp')
    lan_bao = time.monotonic()
    ex = ThreadPoolExecutor(SO_LUONG_KEO, thread_name_prefix='keo_pdf')
    try:
        cac_viec = {ex.submit(_keo_mot, kho, sha256, cac_dich): len(cac_dich) for sha256, (cac_dich, _) in theo_tep.items()}
        for f in as_completed(cac_viec):
            if not f.result():
                thieu += cac_viec[f]
            xong += 1
            if bao and (xong == so_tep or time.monotonic() - lan_bao >= NHIP_BAO_GIAY):
                bao(f'lấy hồ sơ GCN/GT từ kho: {_so(xong)}/{_so(so_tep)} tệp')
                lan_bao = time.monotonic()
    finally:
        ex.shutdown(wait=True, cancel_futures=True)                   # lỗi / việc bị hủy: bỏ tệp chưa bắt đầu tải, chờ tệp đang tải
    nhat_ky_may.info('xuất kèm hồ sơ: đặt %s tệp (%s MB, tải về %s MB) vào vùng tạm, %s tệp không còn trong kho', len(can) - thieu,
                     tong // (1024 * 1024), tai // (1024 * 1024), thieu)


def bang_cac_phien(phien, cac_po, bang):
    """{id phiên: bản ghi của bảng `bang`}; phiên chưa có tổng kết Bước 4 / chưa có bảng đó → KhongChayDuoc (câu cho người dùng)."""
    gom = len(cac_po) > 1
    bang_cua = {}
    for p in cac_po:
        ten = f'Phiên {p.ma}' if gom else 'Phiên này'
        if p.manifest is None or p.tong_ket is None:
            raise KhongChayDuoc(f'{ten} chưa có tổng kết Bước 4 trên máy chủ — quản trị viên đưa hồ sơ của phiên lên lại (lệnh nhap-ho-so).')
        bang_cua[p.id] = RS.doc_bang(phien, p.id, bang)
        if not bang_cua[p.id]:
            raise KhongChayDuoc(f'{ten} chưa có bảng rà soát {bang} trên máy chủ — bỏ thôn đó khỏi báo cáo gom.' if gom else
                                'Phiên này chưa có bảng rà soát đó trên máy chủ.')
    return bang_cua


def dung_vung_tam(phien, goc, po, dia_ban, bang=BANG_MAC_DINH, kho=None, bao=None):
    """Dựng cây data/ của Bước 5 dưới thư mục `goc` cho phiên `po` — hoặc DANH SÁCH phiên (báo cáo gom: mỗi phiên bảng `bang`, Bước 5
    ghi báo cáo vào bao_cao_ocr/ của địa bàn) → {'dot': thư mục phiên (đầu tiên), 'bao_cao' / 'log': nơi Bước 5 ghi báo cáo / file kiểm,
    'row_count': số dòng bảng rà soát, 'so_ho_so': số JSON hồ sơ}. Thiếu thứ Bước 5 bắt buộc có → KhongChayDuoc (câu cho người dùng).
    `kho` (kho tệp — chỉ truyền khi việc xuất kèm hồ sơ GCN/GT): đặt thêm PDF của hồ sơ có dòng Đã kiểm vào ho_so/ của từng phiên;
    `bao`: hàm báo tiến độ của lúc kéo PDF (keo_pdf)."""
    cfg, ban_giao, _ = SS.loi()
    cac_po = list(po) if isinstance(po, (list, tuple)) else [po]
    gom = len(cac_po) > 1
    bang_cua = bang_cac_phien(phien, cac_po, bang)
    # --- cấu hình địa bàn + hai sổ
    dd = dung_dia_ban(phien, goc, dia_ban)
    so_truoc = TD.dung_file(phien, dia_ban.id, Path(dd['TRACKING_PATH']))      # None: địa bàn chưa có sổ theo dõi trong CSDL
    if cap := so_thong_bao(phien, dia_ban.id):
        import thong_bao_kq
        _ghi_json(thong_bao_kq.paths(dd), {'cap': cap})
    dong_bg = [SS.dong_so(b) for b in SS.doc_so(phien, dia_ban.id)]
    if dong_bg:
        so = ban_giao.ledger_path(dd)
        so.parent.mkdir(parents=True, exist_ok=True)
        so.write_bytes(ban_giao.ledger_bytes(dong_bg))
    # --- từng phiên: tổng kết, JSON hồ sơ, bảng rà soát
    cac_td, so_dong = [], 0
    for p in cac_po:
        td = cfg.batch_folder(p.ma, batch_dir=dd['BATCH_DIR'])
        _ghi_json(td['MANIFEST'], p.manifest)
        _ghi_json(td['SUMMARY'], p.tong_ket)
        may_doc = ghi_ho_so_json(phien, p, td['BATCH'])
        # Thứ tự dòng như bảng xlsx gốc: STT của BIEU 01 ra như bản Windows.
        so_dong += ghi_bang(phien, p, bang, td['BATCH'] / bang, may_doc, bang_cua[p.id])
        cac_td.append(td)
    so_ho_so = phien.execute(select(func.count()).select_from(M.HoSo).where(M.HoSo.phien_ocr_id.in_([p.id for p in cac_po]))).scalar_one()
    if kho is not None:                                                        # xuất kèm hồ sơ GCN/GT: PDF của hồ sơ có dòng Đã kiểm
        _, review = RS.loi()
        can = []
        for p, td in zip(cac_po, cac_td):
            da_kiem = list(dict.fromkeys(b.ma_ho_so for b in bang_cua[p.id] if b.trang_thai == review.STATUS_DONE))
            can += [(td['DOSSIER'] / duong, sha256, co) for _, duong, sha256, co in pdf_ho_so(phien, p, da_kiem)]
        keo_pdf(kho, Path(goc), can, bao)
    noi = Path(dd['OCR_REPORT_DIR']) if gom else cac_td[0]['REPORT']         # báo cáo gom: Bước 5 ghi vào bao_cao_ocr/ của địa bàn
    return {'dot': cac_td[0]['BATCH'], 'bao_cao': noi, 'log': noi / 'log' if gom else cac_td[0]['LOG'], 'so_dong': so_dong,
            'so_ho_so': so_ho_so, 'so_theo_doi': Path(dd['TRACKING_PATH']), 'so_truoc': so_truoc}


# ------------------------------------------------------------------------------------------------------------ chạy script
def chay_buoc_5(goc, ma_dia_ban, ma_phien, bang, tham_so):
    """Chạy scripts/5_export_ocr_report.py trên vùng tạm → (mã thoát, toàn bộ chữ script in ra). ma_phien: một mã, hoặc danh sách mã
    (báo cáo gom: `--dot a b c` như ui/core/commands.py dựng cho "(cả xã)" — Bước 5 lấy ra_soat.xlsx của từng phiên)."""
    cfg, _, _ = SS.loi()
    cac = [ma_phien] if isinstance(ma_phien, str) else list(ma_phien)
    import lenh_rust
    lenh = lenh_rust.command(GOC_DU_AN / 'scripts' / '5_export_ocr_report.py', ['--dot', *cac])
    if not Path(cfg.paths(goc, ma_dia_ban)['TRACKING_PATH']).is_file():     # vùng tạm không có sổ (địa bàn chưa nhập sổ vào CSDL)
        lenh.append('--khong-cap-nhat-so')
    if bang != BANG_MAC_DINH and len(cac) == 1:                                 # --ra-soat chỉ dùng với một phiên
        lenh += ['--ra-soat', str(cfg.batch_folder(cac[0], batch_dir=cfg.paths(goc, ma_dia_ban)['BATCH_DIR'])['BATCH'] / bang)]
    if tham_so.get('tach_chua_dat'):
        lenh.append('--tach-chua-dat')
    if tham_so.get('xuat_ho_so') in XUAT_HO_SO:                   # Xuất kèm hồ sơ GCN/GT (17/11/2026): PDF đã nằm sẵn trong vùng tạm
        lenh += ['--xuat-ho-so', tham_so['xuat_ho_so']]
    lenh += PHAM_VI[tham_so.get('pham_vi') or 'chua-ban-giao']
    if tham_so.get('thong_bao'):                                  # Thông báo kết quả đăng ký của hồ sơ đơn ĐKĐĐ (16/11/2026)
        lenh.append('--thong-bao')
        if tham_so.get('tb_so_dau'):
            lenh += ['--tb-so-dau', str(tham_so['tb_so_dau'])]
        if tham_so.get('tb_ngay'):
            lenh += ['--tb-ngay', str(tham_so['tb_ngay'])]
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(goc), 'GTDD_DIA_BAN': ma_dia_ban, 'PYTHONIOENCODING': 'utf-8', cfg.STORE_BACKEND_ENV: 'local'}
    try:
        p = subprocess.run(lenh, env=env, cwd=str(GOC_DU_AN), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=HAN_SCRIPT)
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') + f'\n✗ Bước 5 chạy quá {HAN_SCRIPT // 60} phút — đã dừng.'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


CAU_THEO_APP = (('chạy với --tach-chua-dat', 'chọn chế độ Tách'),)


def cau_loi(log, goc, buoc='Bước 5'):
    """Câu cho người dùng từ nhật ký của script lỗi: dòng ✗ cuối cùng (câu script viết cho người dùng), bỏ đường dẫn vùng tạm."""
    dong = [d.strip() for d in (log or '').splitlines() if d.strip().startswith('✗')]
    if not dong:
        return f'{buoc} dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.'
    cau = dong[-1].lstrip('✗ ').strip()
    for duong in (str(goc), str(goc).replace('\\', '/')):
        cau = cau.replace(duong, '').replace(duong.lower(), '')
    for cua_lenh, cua_app in CAU_THEO_APP:                   # câu Bước 5 viết cho người chạy lệnh: đổi sang thứ người dùng app bấm được
        cau = cau.replace(cua_lenh, cua_app)
    return cau[:1000]


# ------------------------------------------------------------------------------------------------------------ cất kết quả
def _cat_tep(phien, kho, f):
    """File → kho tệp + bảng tep (một bản cho mỗi nội dung) → id."""
    sha256, co, _ = kho.nhap(f)
    tep_id = phien.execute(select(M.Tep.id).where(M.Tep.sha256 == sha256)).scalar()
    if tep_id is None:
        tep = M.Tep(sha256=sha256, co=co)
        phien.add(tep)
        phien.flush()
        tep_id = tep.id
    return tep_id


def _cat_ho_so_kem(phien, kho, thu_muc, xh, ten_bao_cao):
    """Thư mục <tên báo cáo>_ho_so/ Bước 5 --xuat-ho-so vừa xếp trong vùng tạm → DANH SÁCH [đường dẫn trong thư mục, sha256, số byte]
    cất kho tệp (một file JSON nhỏ). Không cất ZIP, không cất lại PDF: file xuất là bản chép của tệp kho đang giữ (kho.nhap thấy cùng
    sha256 thì không chép gì); ZIP dựng dạng luồng từ danh sách này mỗi lần tải. xh: mục "xuat_ho_so" của file kiểm → chính mục đó, bỏ
    đường dẫn vùng tạm, thêm `tep_id` (danh sách), `ten` (tên thư mục gốc trong ZIP = tên báo cáo đã cất + _ho_so), `so_tep`, `co`
    (tổng byte). Bước 5 không chép được file nào → không có `tep_id` (báo cáo không có gói hồ sơ)."""
    xh = {k: v for k, v in xh.items() if k != 'thu_muc'}
    ds = []
    for p in sorted(x for x in thu_muc.rglob('*') if x.is_file()) if thu_muc.is_dir() else ():
        sha256, co, _ = kho.nhap(p)
        ds.append([p.relative_to(thu_muc).as_posix(), sha256, co])
    if not ds:
        return xh
    f = thu_muc.parent / f'{thu_muc.name}.json'
    f.write_text(json.dumps(ds, ensure_ascii=False), encoding='utf-8')
    return {**xh, 'tep_id': _cat_tep(phien, kho, f), 'ten': f'{Path(ten_bao_cao).stem}_ho_so', 'so_tep': len(ds), 'co': sum(x[2] for x in ds)}


def luu_bao_cao(phien, kho, noi, cac_po, viec):
    """Báo cáo Bước 5 vừa ghi trong vùng tạm (noi: kết quả dung_vung_tam — thư mục báo cáo, thư mục file kiểm) → kho tệp + bảng
    bao_cao → BaoCao. cac_po một phiên → báo cáo của phiên đó; nhiều phiên → báo cáo gom của địa bàn (phien_ocr_id trống, cac_phien =
    mã các phiên, tên trong sổ bàn giao bao_cao_ocr/<tên> như giao diện trên máy)."""
    cfg, _, _ = SS.loi()
    ds = sorted((p for p in cfg.report_file(noi['bao_cao']) if p.name.startswith('BaoCao_ThuThap_OCR_')), key=lambda p: p.stat().st_mtime)
    if not ds:
        raise KhongChayDuoc('Bước 5 chạy xong nhưng không thấy file báo cáo — báo quản trị viên xem nhật ký của việc.')
    f = ds[-1]
    thu_muc = f.parent                                            # báo cáo gom: bao_cao_ocr/<yyyy-mm-dd>/ (cũ dd-mm-yyyy) (Thông báo, _ho_so cạnh báo cáo)
    try:
        kiem = json.loads((Path(noi['log']) / f'{f.stem}_kiem.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        kiem = {}
    for k in ('bao_cao', 'mau', 'ra_soat'):                       # đường dẫn trong vùng tạm vô nghĩa sau khi xóa: chỉ giữ tên file
        if isinstance(kiem.get(k), str):
            kiem[k] = Path(kiem[k]).name
        elif isinstance(kiem.get(k), list):                       # báo cáo gom: bảng rà soát của từng phiên → <phiên>/<tên bảng>
            kiem[k] = [f'{Path(str(x)).parent.name}/{Path(str(x)).name}' for x in kiem[k]]
    gom = len(cac_po) > 1
    dia_ban_id = cac_po[0].dia_ban_id
    dau = 'bao_cao_ocr' if gom else f'dot/{cac_po[0].ma}/bao_cao'
    tep_id = _cat_tep(phien, kho, f)
    ten, n = f.name, 1
    while phien.execute(select(M.BaoCao.id).where(M.BaoCao.dia_ban_id == dia_ban_id, M.BaoCao.duong_dan == f'{dau}/{ten}')).scalar() is not None:
        n += 1                                                    # hai lần xuất trong cùng một phút: Bước 5 đặt tên theo phút
        ten = f'{f.stem} ({n}){f.suffix}'
    tb = kiem.get('thong_bao')
    if isinstance(tb, dict) and tb.get('tep') and (f_tb := thu_muc / Path(str(tb['tep'])).name).is_file():
        import thong_bao_kq                                       # file Word Thông báo kết quả đăng ký (Bước 5 --thong-bao)
        kiem['thong_bao'] = {**tb, 'tep_id': _cat_tep(phien, kho, f_tb), 'ten': thong_bao_kq.filename(ten)}
    if isinstance(kiem.get('xuat_ho_so'), dict):                  # thư mục hồ sơ GCN / GT xuất kèm (Bước 5 --xuat-ho-so)
        kiem['xuat_ho_so'] = _cat_ho_so_kem(phien, kho, thu_muc / f'{f.stem}_ho_so', kiem['xuat_ho_so'], ten)
    kiem['drive'] = {'trang_thai': 'cho'}                         # bàn giao tự động lên Drive (ban_giao_drive, timer banin-ban-giao)
    bc = M.BaoCao(dia_ban_id=dia_ban_id, phien_ocr_id=None if gom else cac_po[0].id, cac_phien=[p.ma for p in cac_po] if gom else [],
                  viec_id=viec.id, ten=ten, duong_dan=f'{dau}/{ten}', tep_id=tep_id, tham_so=viec.tham_so or {}, kiem=kiem,
                  nguoi_tao_id=viec.nguoi_tao_id)
    phien.add(bc)
    phien.flush()
    phien.refresh(bc)
    return bc


CAU_BO_BG_KHONG_HO_SO = 'Báo cáo không có hồ sơ nào trong BIEU 01 — không có gì để đánh dấu bàn giao.'
CAU_BO_BG_CHUA_DAT = 'Báo cáo chưa đạt kiểm công thức — chưa đánh dấu bàn giao; xem lại rồi bấm Đánh dấu đã bàn giao.'
CAU_BO_BG_HET_QUYEN = 'Người xuất không còn quyền sửa ở địa bàn này — chưa đánh dấu bàn giao.'
CAU_BO_BG_LOI = 'Không đánh dấu bàn giao được — báo cáo vẫn đã xuất; bấm Đánh dấu đã bàn giao ở bảng.'


def tu_ban_giao(phien, bc, viec, bg):
    """tham_so.ban_giao của việc → đánh dấu báo cáo bc đã bàn giao (so_sach.danh_dau) → {so_ho_so, ngay} | {bo_qua: câu}. Người xếp việc
    phải CÒN quyền sửa địa bàn lúc việc chạy (bị thu quyền / khóa / xóa giữa chừng thì không đánh dấu). Đánh dấu chạy trong savepoint:
    hỏng thì chỉ bỏ phần đánh dấu — báo cáo vẫn lưu, ket_qua nói lý do. Chạy lại cho cùng báo cáo thay dấu cũ (danh_dau), không nhân đôi."""
    from trung_tam.xac_thuc import NguoiHienTai, kiem_quyen
    k = bc.kiem or {}
    ho_so = k.get('ho_so') or {}
    if not ho_so:
        return {'bo_qua': CAU_BO_BG_KHONG_HO_SO}
    if (k.get('kiem_cong_thuc') or {}).get('dat') is False:
        return {'bo_qua': CAU_BO_BG_CHUA_DAT}
    nd = phien.get(M.NguoiDung, viec.nguoi_tao_id) if viec.nguoi_tao_id else None
    if nd is None or nd.khoa:
        return {'bo_qua': CAU_BO_BG_HET_QUYEN}
    try:
        kiem_quyen(phien, NguoiHienTai(nd, None, 0), bc.dia_ban_id, 'sua')
    except LoiApi:
        return {'bo_qua': CAU_BO_BG_HET_QUYEN}
    ai = SimpleNamespace(nguoi=nd, thiet_bi=SimpleNamespace(id=None, ten='Máy chủ'))
    ngay = date.fromisoformat(bg['ngay']) if bg.get('ngay') else datetime.now(timezone(timedelta(hours=7))).date()
    lop = phien.begin_nested()
    try:
        n = SS.danh_dau(phien, ai, bc.dia_ban_id, bc.duong_dan, ho_so, ngay, bg.get('ghi_chu') or '')
        lop.commit()
    except Exception:                                     # noqa: BLE001 — lỗi đánh dấu không được làm mất báo cáo vừa xuất
        lop.rollback()
        nhat_ky_may.exception('không đánh dấu bàn giao được báo cáo %s', bc.id)
        return {'bo_qua': CAU_BO_BG_LOI}
    return {'so_ho_so': n, 'ngay': ngay.isoformat()}


def ra_bao_cao(bc, ban_giao=None):
    k = bc.kiem or {}
    return {'id': bc.id, 'phien_ocr_id': bc.phien_ocr_id, 'cac_phien': bc.cac_phien or [], 'ten': bc.ten, 'duong_dan': bc.duong_dan, 'tao_luc': bc.tao_luc.isoformat(),
            'nguoi_tao_id': bc.nguoi_tao_id, 'tham_so': bc.tham_so, 'so_dong': k.get('dong'), 'chua_dat_chuan': k.get('chua_dat_chuan'),
            'so_ho_so': len(k.get('ho_so') or {}), 'dat_kiem_cong_thuc': (k.get('kiem_cong_thuc') or {}).get('dat'),
            'pham_vi': k.get('pham_vi'), 'ban_giao': ban_giao, 'thong_bao': _ra_thong_bao(k.get('thong_bao')),
            'ho_so_kem': _ra_ho_so_kem(k.get('xuat_ho_so'))}


def _ra_ho_so_kem(xh):
    """Gói hồ sơ GCN / GT xuất kèm báo cáo → {'ten' (file ZIP), 'cach', 'so_ho_so', 'so_tep', 'co' (byte), 'thieu_tep' (manifest ghi mà
    máy chủ không có), 'ho_so_khong_tep' (hồ sơ trong báo cáo không có file GCN / GT)} hoặc None (không xuất kèm / không có file nào)."""
    if not isinstance(xh, dict) or not xh.get('tep_id'):
        return None
    return {'ten': f'{xh.get("ten") or "ho_so"}.zip', 'cach': xh.get('cach'), 'so_ho_so': xh.get('ho_so'), 'so_tep': xh.get('so_tep'),
            'co': xh.get('co'), 'thieu_tep': xh.get('thieu') or 0, 'ho_so_khong_tep': xh.get('ho_so_khong_file') or 0}


def _ra_thong_bao(tb):
    """Thông báo kết quả đăng ký kèm báo cáo → {'ten', 'so_ho_so', 'so'} (số mới cấp) hoặc None (không xuất / không có hồ sơ đơn)."""
    if not isinstance(tb, dict) or not tb.get('tep_id'):
        return None
    return {'ten': tb.get('ten') or '', 'so_ho_so': tb.get('ho_so'), 'so': sorted(c.get('so') for c in tb.get('cap') or [] if isinstance(c, dict))}


# ------------------------------------------------------------------------------------------------------------ làm một việc
def phien_cua_viec(phien, v):
    """Các phiên OCR của việc `bao_cao`: việc gắn một phiên → [phiên đó]; việc gom (tham_so.cac_phien = mã các phiên của địa bàn) →
    các phiên theo đúng thứ tự đã xếp. Phiên không còn → KhongChayDuoc."""
    if v.phien_ocr_id:
        po = phien.get(M.PhienOcr, v.phien_ocr_id)
        return [po] if po is not None else []
    cac_ma = list(dict.fromkeys([str(m) for m in (v.tham_so or {}).get('cac_phien') or []]))
    co = {p.ma: p for p in phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == v.dia_ban_id,
                                                                  M.PhienOcr.ma.in_(cac_ma or ['']))).scalars()}
    if thieu := [m for m in cac_ma if m not in co]:
        raise KhongChayDuoc(f'Phiên {", ".join(thieu)} không còn trên máy chủ — mở lại hộp báo cáo rồi xuất lại.')
    return [co[m] for m in cac_ma]


def lam_bao_cao(nha_may, kho, viec_id, lan_nhan, chay=chay_buoc_5):
    """Thực hiện việc `bao_cao` đã nhận (đúng lần nhận `lan_nhan`): dựng vùng tạm → chạy Bước 5 → cất báo cáo → báo xong; hỏng thì
    báo lỗi kèm câu cho người dùng. Mỗi chặng một giao dịch riêng; vùng tạm xóa khi xong. → 'xong' | 'loi'. Việc gom nhiều phiên:
    `chay` nhận danh sách mã phiên thay cho một mã. Kéo hồ sơ báo tiến độ kèm gia hạn thuê; ngay trước Bước 5 gia hạn thêm một lần (câu
    CAU_CHAY_BUOC_5) — việc bị hủy giữa chừng thì gia hạn ném LoiApi mat_viec, dừng ở đó."""
    def bao(cau):
        with nha_may.begin() as p:
            V.gia_han(p, None, viec_id, lan_nhan, giay_thue=GIAY_THUE, thong_bao=cau)

    with tempfile.TemporaryDirectory(prefix='banin_buoc5_') as tam:
        goc = Path(tam)
        try:
            with nha_may() as p:
                v = p.get(M.Viec, viec_id)
                cac_po = phien_cua_viec(p, v)
                if not cac_po:
                    raise KhongChayDuoc('Việc xuất báo cáo này không gắn với phiên OCR nào.')
                dia_ban = p.get(M.DiaBan, v.dia_ban_id)
                gom = len(cac_po) > 1
                tham_so, ma_dia_ban, cac_ma = dict(v.tham_so or {}), dia_ban.ma, [po.ma for po in cac_po]
                bang = BANG_MAC_DINH if gom else tham_so.get('bang') or BANG_MAC_DINH      # báo cáo gom: ra_soat.xlsx của từng phiên
                kem_ho_so = tham_so.get('xuat_ho_so') in XUAT_HO_SO
                thong_tin = dung_vung_tam(p, goc, cac_po if gom else cac_po[0], dia_ban, bang, kho if kem_ho_so else None, bao)
                p.rollback()
            bao(CAU_CHAY_BUOC_5)
            ma, log = chay(goc, ma_dia_ban, cac_ma if gom else cac_ma[0], bang, tham_so)
            if ma != 0:
                raise KhongChayDuoc(cau_loi(log, goc), (log or '').replace(str(goc), '')[-6000:])
            with nha_may.begin() as p:
                v = p.get(M.Viec, viec_id)
                lich_su.dat_viec(p, v.nguoi_tao_id)
                bc = luu_bao_cao(p, kho, thong_tin, phien_cua_viec(p, v), v)
                # Bước 2 / ghi sổ nền ở làn kia có thể đang ghi cùng sổ: khóa sau phần cất tệp (lâu, chỉ đụng dòng mới của tep / bao_cao),
                # trước khóa dòng sổ và khóa sự kiện. Dòng sổ khóa TRƯỚC khóa sự kiện (cùng thứ tự tuyến sửa Sổ theo dõi — dong_bo.cap_nhat
                # rồi phat): phát sự kiện bao_cao trước ap_tu_file thì hai bên giữ khóa ngược chiều nhau → khóa chết
                TD.khoa_ghi_so(p, bc.dia_ban_id)
                nhat_ky.ghi(p, None, 'them', 'bao_cao', bc.id, sau={'ten': bc.ten, 'phien': ', '.join(cac_ma), 'tham_so': bc.tham_so},
                            dia_ban_id=bc.dia_ban_id)
                so = None
                if thong_tin['so_truoc'] is not None and thong_tin['so_theo_doi'].is_file():      # Bước 5 đã đánh dấu lên file sổ của vùng tạm
                    so = TD.ap_tu_file(p, bc.dia_ban_id, thong_tin['so_theo_doi'], thong_tin['so_truoc'])
                # Đánh dấu bàn giao khi xuất xong: khóa sổ bàn giao SAU dòng sổ theo dõi, TRƯỚC khóa sự kiện (tuyến Đánh dấu đã bàn giao
                # cũng khóa sổ bàn giao rồi mới phát sự kiện)
                tu_giao = tu_ban_giao(p, bc, v, tham_so['ban_giao']) if isinstance(tham_so.get('ban_giao'), dict) else None
                dong_bo.phat(p, 'them', 'bao_cao', bc.id, bc.dia_ban_id, ra_bao_cao(bc))
                if so is not None:
                    if so['sua'] or so['them']:
                        nhat_ky.ghi(p, None, 'cap_nhat', 'theo_doi', bc.dia_ban_id, sau={**so, 'bao_cao': bc.ten}, dia_ban_id=bc.dia_ban_id)
                        dong_bo.phat(p, 'sua', 'theo_doi', bc.dia_ban_id, bc.dia_ban_id, {**so, 'bao_cao': bc.ten})
                ket_qua = {'bao_cao_id': bc.id, 'ten': bc.ten, 'so_theo_doi': so, 'nhat_ky': log[-6000:]}
                if tu_giao is not None:
                    ket_qua['ban_giao'] = tu_giao
                if kem_ho_so:                                     # None: Bước 5 không chép được file nào (máy chủ chưa có PDF của các hồ sơ đó)
                    ket_qua['ho_so_kem'] = _ra_ho_so_kem(bc.kiem.get('xuat_ho_so'))
                V.xong(p, None, viec_id, lan_nhan, ket_qua)
            return 'xong'
        except KhongChayDuoc as e:
            cau, log_loi = str(e), e.nhat_ky
        except LoiApi:
            raise                                                 # mất việc (đã hủy / máy khác nhận): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            nhat_ky_may.exception('lỗi khi làm việc bao_cao %s', viec_id)
            cau, log_loi = 'Máy chủ gặp lỗi khi xuất báo cáo — báo quản trị viên.', ''
        with nha_may.begin() as p:
            V.bao_loi(p, None, viec_id, lan_nhan, cau, ket_qua={'nhat_ky': log_loi} if log_loi else None)
        return 'loi'
