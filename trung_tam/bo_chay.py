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

from trung_tam import cap_dia_ban, dong_bo, lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import viec as V
from trung_tam.kho_tep import NoFile
from trung_tam.loi import ApiError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
JOB_KIND = 'bao_cao'
TABLE_DEFAULT = 'ra_soat.xlsx'
SCOPE = {'chua-ban-giao': (), 'tat-ca': ('--ke-ca-da-ban-giao',), 'sua-sau-ban-giao': ('--chi-sua-sau-ban-giao',)}
EXPORT_DOSSIER = ('theo-ho-so', 'chung')        # tham_so.xuat_ho_so — hai cách của ô Xuất kèm hồ sơ GCN/GT (Bước 5 --xuat-ho-so)
FALLBACK_LAND = 500 * 1024 * 1024            # chỗ trống phải còn trên đĩa của vùng tạm sau khi Bước 5 chép xong gói hồ sơ
LEASE_SECONDS = 1800                    # thuê lúc nhận; kéo hồ sơ báo đều kèm gia hạn, ngay trước Bước 5 gia hạn một lần (script ≤ HAN_SCRIPT)
DEADLINE_SCRIPT = 1500
COUNT_PULL = 6                    # số tệp tải từ Drive cùng lúc khi kéo hồ sơ (như kho_drive.SO_LUONG khi đưa lên)
INTERVAL_REPORT_SECONDS = 10                  # kéo hồ sơ: báo tiến độ + gia hạn thuê cách nhau ít nhất chừng này giây
MESSAGE_RUN_STEP5 = 'dựng báo cáo Excel'
COLUMN_FORM_1 = {'ma': 3, 'chu': 8, 'to': 22, 'thua': 23, 'dia_chi': 24}      # vị trí cột như mẫu BIEU 01 thật
log_machine = logging.getLogger('trung_tam.bo_chay')


class CannotRun(Exception):
    """Không xuất được báo cáo — thông điệp là câu cho người dùng. `nhat_ky`: phần cuối nhật ký của Bước 5 (khi nó đã chạy), cất vào
    việc để quản trị viên xem lý do — Bước 5 dừng vì lỗi chương trình thì câu cho người dùng không nói được gì."""

    def __init__(self, message, log=''):
        super().__init__(message)
        self.log = log


# ------------------------------------------------------------------------------------------------------------ dựng vùng tạm
def notice_number(session, locality_id):
    """Số Thông báo kết quả đăng ký đã cấp của địa bàn: "thong_bao"."cap" (số cấp mới) và "giu_so" (số của lần xuất trước dùng lại —
    18/11/2026) trong file kiểm của mọi báo cáo đã cất, theo thứ tự cất; một số trùng nhiều báo cáo chỉ giữ một mục."""
    cap, da = [], set()
    for (check,) in session.execute(select(M.Report.kiem).where(M.Report.dia_ban_id == locality_id).order_by(M.Report.id)):
        tb = (check or {}).get('thong_bao') or {}
        for c in [*(tb.get('cap') or []), *(tb.get('giu_so') or [])]:
            if isinstance(c, dict) and (k := (c.get('nam'), c.get('so'), c.get('ma'))) not in da:
                da.add(k)
                cap.append(c)
    return cap


def write_form1(path, data):
    """Danh sách đã làm (da_lam.DaLam dựng từ CSDL) → file BIEU 01 tối giản mà da_lam.doc_file đọc lại ra đúng danh sách đó: tiêu đề
    ở dòng 1, mỗi dòng dữ liệu đặt đúng số dòng `dong` của file gốc (log Bước 5 "dòng N" vẫn dò được trong file thật)."""
    _, _, already_work = SS.error()
    import excel_io                             # scripts/ (SS.loi đặt đường dẫn)
    by_row = {}
    for group in (data.code, data.sheet_parcel):
        for items in group.values():
            for d in items:
                by_row[d['dong']] = d
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = data.sheet
    for key, target_de in (('ma', already_work.CODE_COLUMN), ('chu', already_work.OWNER_COLUMN), ('to', already_work.MAP_SHEET_COLUMN), ('thua', already_work.PARCEL_COLUMN),
                          ('dia_chi', already_work.ADDRESS_COLUMN)):
        ws.cell(1, COLUMN_FORM_1[key]).value = target_de
    for row, d in sorted(by_row.items()):
        sheet, _, parcel = (d['to_thua'] or '').partition('_')
        for key, v in (('ma', d['ma'] or None), ('chu', d.get('chu')), ('to', sheet or None), ('thua', parcel or None), ('dia_chi', d.get('dia_chi'))):
            if v not in (None, ''):                 # mã / chủ / địa chỉ '=…' là ô chữ: da_lam đọc lại đúng chữ, không ra ô trống
                excel_io.set_text(ws.cell(row, COLUMN_FORM_1[key]), v)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _write_json(path, place_build):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(place_build, ensure_ascii=False), encoding='utf-8')


def _day_json(r):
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


def build_locality(session, root, locality, form_1=True):
    """Phần địa bàn của vùng tạm (dùng chung Bước 5 và Bước 4 trên máy thợ): dia_ban.json (+ Biểu 1 dựng lại, "da_lam" trỏ về nó),
    thon.json → bảng đường dẫn config.paths của địa bàn trong vùng tạm. bieu_1=False: chỉ hai file json (ghi sổ nền đọc danh sách đã
    làm thẳng từ CSDL)."""
    cfg, _, _ = SS.error()
    dd = cfg.paths(root, locality.ma)
    config = {k: v for k, v in (locality.cau_hinh or {}).items() if k != 'da_lam'}
    data, ng = SS.read_done(session, locality.id) if form_1 else (None, None)
    if data is not None:
        write_form1(Path(dd['INPUT_EXCEL']) / ng.ten, data)
        config['da_lam'] = {'file': ng.ten, 'sheet': data.sheet}
    _write_json(Path(dd['LOCALITY_PATH']), config)
    hamlet = session.execute(select(M.Hamlet).where(M.Hamlet.dia_ban_id == locality.id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars().all()
    _write_json(Path(dd['VILLAGE_PATH']), {'thon': [t.ten for t in hamlet], 'to_ban_do': {t.ten: t.to_ban_do for t in hamlet if t.to_ban_do},
                                      'thon_cu': {t.ten: t.thon_cu for t in hamlet if t.thon_cu}})
    return dd


def write_dossier_json(session, ocr_session, folder_batch, only_code=None):
    """JSON hồ sơ của phiên `po` → <thư mục phiên>/ho_so/<Mã>/<Mã>.json (chi_ma: chỉ các mã này) → {mã: {_id dòng máy đọc: dòng}}
    (dòng máy đọc theo ID, như Bước 5 đánh — để điền cột bảng gốc không có)."""
    from ocr import ingest
    reader_machine = {}
    message = select(M.Dossier.ma, M.Dossier.ket_qua).where(M.Dossier.phien_ocr_id == ocr_session.id)
    if only_code is not None:
        message = message.where(M.Dossier.ma.in_(list(only_code)))
    for ma, result in session.execute(message):
        _write_json(ingest.result_dossier_folder(folder_batch, ma) / f'{ingest.safe_stem(ma)}.json', result)
        _group_reader_machines(reader_machine, ma, result)
    return reader_machine


def _group_reader_machines(reader_machine, ma, result):
    for n, r in enumerate(result.get('rows') or [], 1):
        reader_machine[r.get('_id') or f'{result.get("ma_ho_so") or ma}#{n}'] = _day_json(r)


def _row_full_columns(version_write, reader_machine):
    """Bản ghi của bảng → dòng đủ cột theo thứ tự bảng xlsx gốc: cột bảng gốc không có (RS.KHONG_COT) điền giá trị máy đọc."""
    row = []
    for b in sorted(version_write, key=lambda b: b.id):
        d = RS.row_from_record(b)
        for c in b.may.get(RS.NO_COLUMN, ()):
            d[c] = reader_machine.get(b.ma_dong, {}).get(c, '')
        row.append(d)
    return row


def table_reader_machine(session, ocr_session, version_write):
    """{_id dòng máy đọc: dòng} của phiên để điền cột bảng gốc không có — chỉ đọc JSON hồ sơ khi bảng có dòng thiếu cột (bảng cũ)."""
    reader_machine = {}
    if any(b.may.get(RS.NO_COLUMN) for b in version_write):
        for ma, result in session.execute(select(M.Dossier.ma, M.Dossier.ket_qua).where(M.Dossier.phien_ocr_id == ocr_session.id)):
            _group_reader_machines(reader_machine, ma, result)
    return reader_machine


def row_like_step5(session, ocr_session, table, version_write=None):
    """Dòng của bảng rà soát đúng như Bước 5 sẽ đọc từ file xlsx của vùng tạm — không ghi file nào. Để tính dấu nội dung hồ sơ
    (ban_giao.content_fingerprints) khớp với dấu Bước 5 ghi vào sổ bàn giao lúc xuất: hồ sơ đã bàn giao mà dấu lệch = bảng bị sửa sau bàn giao."""
    if version_write is None:
        version_write = RS.read_table(session, ocr_session.id, table)
    _, review = RS.error()
    row = _row_full_columns(version_write, table_reader_machine(session, ocr_session, version_write))
    for d in row:              # mỗi ô qua đúng đường ghi rồi đọc lại của bảng (như review.already_reviewed): 100 → 100.0, ngày, ô trống…
        for c, _ in review.DATA_COLUMNS:
            if c in d:
                d[c] = review._norm_read(c, review.clean(review._cell_value(c, d[c])))
    return row


def write_table(session, ocr_session, table, file_table, reader_machine, version_write=None):
    """Bảng rà soát `bang` của phiên trong CSDL → file xlsx `tep_bang` (review.write_review rồi update_review trạng thái + ghi chú
    người kiểm) → số dòng. Thứ tự dòng như bảng xlsx gốc (dòng nhập theo thứ tự file, dòng thêm sau ở cuối = thứ tự id). Cột bảng gốc
    không có (RS.KHONG_COT) = "giữ giá trị máy đọc": bảng dựng lại có đủ cột nên ô đó điền đúng giá trị máy đọc (may_doc)."""
    if version_write is None:
        version_write = RS.read_table(session, ocr_session.id, table)
    return write_table_file(file_table, _row_full_columns(version_write, reader_machine))


def row_to_pull(session, ocr_session, table):
    """Dòng của bảng rà soát như ghi_bang ghi ra file (đủ cột, thứ tự bảng gốc) — cho day_len --keo-ra-soat ghi lại ở máy quản trị bằng
    ghi_tep_bang. [] khi bảng không có dòng."""
    version_write = RS.read_table(session, ocr_session.id, table)
    return _row_full_columns(version_write, table_reader_machine(session, ocr_session, version_write))


def write_table_file(file_table, row):
    """Dòng bảng (dạng review.read_review(full=True)) → file xlsx rà soát `tep_bang` → số dòng."""
    review_core, review = RS.error()
    Path(file_table).parent.mkdir(parents=True, exist_ok=True)
    review.write_review(file_table, [review_core.warning_row(d) for d in row], [], {})
    already_edit = {d['_id']: {'_trang_thai': d['_trang_thai'], '_ghi_chu': d['_ghi_chu_kiem']} for d in row
              if d['_trang_thai'] != review.STATUS_PENDING or d['_ghi_chu_kiem']}
    if already_edit:
        review.update_review(file_table, already_edit)
    return len(row)


def hamlet_session(session, locality_id):
    """Phiên của từng thôn của địa bàn cho báo cáo gom "(cả xã)" — như Bước 5 --ca-xa / thẻ Bước 5 của giao diện trên máy: mỗi thôn
    (thứ tự bảng thon) phiên OCR ocr_<thôn> và phiên đơn ĐKĐĐ ddk_<thôn>, chỉ nhận phiên Bước 4 đã xong (có manifest + tổng kết) →
    [(tên thôn, PhienOcr | None, PhienOcr | None)]."""
    cfg, _, _ = SS.error()
    has = {p.ma: p for p in session.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == locality_id)).scalars()
          if p.manifest is not None and p.tong_ket is not None}
    result = []
    for (name,) in session.execute(select(M.Hamlet.ten).where(M.Hamlet.dia_ban_id == locality_id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)):
        try:
            result.append((name, has.get(cfg.ocr_session_of(name)), has.get(cfg.dkdd_session_of(name))))
        except ValueError:                                            # tên thôn không đặt được mã phiên: không có phiên nào của nó
            result.append((name, None, None))
    return result


def dossier_pdf(session, ocr_session, all_code):
    """File GCN / GT mà Bước 5 --xuat-ho-so sẽ tìm cho các hồ sơ `cac_ma` của phiên — chọn bằng chính hàm của Bước 5 (file_dossier: mục
    manifest 'ok', loại GCN / GT, đường dẫn tính từ ho_so/ của phiên) — đối với tệp máy chủ đang giữ (ho_so_tep, theo thư mục hồ sơ +
    tên file) → [(mã hồ sơ, đường dẫn tính từ ho_so/, sha256, số byte)]. File manifest ghi mà máy chủ chưa từng nhận thì không có ở
    đây: Bước 5 không thấy nó trong vùng tạm và tự báo "không còn trên đĩa"."""
    SS.error()                                                          # thêm scripts/ vào sys.path
    from ocr import ingest
    step5 = importlib.import_module('5_export_ocr_report')           # tên file bắt đầu bằng số: không import thường được

    def nfc(s):
        return unicodedata.normalize('NFC', str(s))
    held = {(nfc(ingest.dossier_folder_name(ma)), nfc(name)): (sha256, has) for ma, name, sha256, has in session.execute(
        select(M.Dossier.ma, M.DossierFile.ten, M.FileRecord.sha256, M.FileRecord.co).join(M.DossierFile, M.DossierFile.ho_so_id == M.Dossier.id)
        .join(M.FileRecord, M.FileRecord.id == M.DossierFile.tep_id).where(M.Dossier.phien_ocr_id == ocr_session.id))}
    has = []
    for ma, items in step5.file_dossier(ocr_session.manifest or {}, Path(), all_code).items():
        for path in items:
            # Bước 4 luôn ghi <thư mục hồ sơ>/<tên file>; đường dẫn dạng khác (tuyệt đối, có '..') không bao giờ thành đích trong vùng tạm
            build_in_progress = len(path.parts) == 2 and not path.anchor and '..' not in path.parts
            file = held.get((nfc(path.parent.name), nfc(path.name))) if build_in_progress else None
            if file is not None:
                has.append((ma, path, *file))
    return has


def _place_file(source, target):
    """Đặt một tệp của kho vào vùng tạm mà không tốn chỗ: liên kết cứng (cùng ổ đĩa), không được thì liên kết mềm (Linux, khác ổ), cuối
    cùng mới chép. Bước 5 chỉ đọc file này; xóa vùng tạm chỉ gỡ liên kết — tệp trong kho còn nguyên."""
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        try:
            os.symlink(source, target)
        except OSError:
            shutil.copyfile(source, target)


def _pull_one(store, sha256, all_target):
    """Một tệp của kho → đặt vào mọi chỗ cần nó trong vùng tạm. False: tệp không còn trong kho."""
    try:
        source = store.open_file(sha256)                                        # kho có Drive: tệp đã rời bộ đệm được tải về ở đây
    except NoFile:
        return False
    for target in all_target:
        _place_file(source, target)
    return True


def _number(n):
    return f'{n:,}'.replace(',', '.')


def pull_pdf(store, root, can, report=None):
    """Đặt PDF hồ sơ vào vùng tạm cho Bước 5 --xuat-ho-so. can: [(đường dẫn đích, sha256, số byte)]. Tệp không còn trong kho thì bỏ
    (Bước 5 sẽ báo "không còn trên đĩa"); tệp đã rời bộ đệm (kho có Drive) tải về SO_LUONG_KEO tệp một lúc. Chỗ trống: Bước 5 CHÉP các
    file sang thư mục xuất (đĩa của vùng tạm) và tệp phải tải về nằm lại trong kho (đĩa của kho tệp) — mỗi đĩa cần phần của nó +
    DU_PHONG_DIA, không đủ → KhongChayDuoc trước khi kéo tệp nào. bao(câu): báo tiến độ lúc bắt đầu, NHIP_BAO_GIAY giây một lần và lúc
    xong (lam_bao_cao gia hạn thuê kèm câu đó); nó ném lỗi (việc bị hủy) thì thôi tải phần còn lại."""
    total = sum(has for _, _, has in can)
    by_file = {}
    for target, sha256, has in can:
        by_file.setdefault(sha256, ([], has))[0].append(target)
    load = sum(has for sha256, (_, has) in by_file.items() if not store.path_of(sha256).is_file())
    root.mkdir(parents=True, exist_ok=True)
    need_wait = {root: total}
    if load:
        land_store = root if os.stat(root).st_dev == os.stat(store.root).st_dev else store.root
        need_wait[land_store] = need_wait.get(land_store, 0) + load
    if any(shutil.disk_usage(d).free < n + FALLBACK_LAND for d, n in need_wait.items()):
        raise CannotRun(f'Máy chủ không đủ chỗ trống để xuất kèm hồ sơ GCN/GT (cần khoảng {(total + load) // (1024 * 1024) + 1} MB) — '
                            'chọn "Không xuất" ở ô Xuất kèm hồ sơ GCN/GT rồi xuất lại, và báo quản trị viên.')
    file_count, done, missing = len(by_file), 0, 0
    if report and file_count:
        report(f'lấy hồ sơ GCN/GT từ kho: 0/{_number(file_count)} tệp')
    time_report = time.monotonic()
    ex = ThreadPoolExecutor(COUNT_PULL, thread_name_prefix='keo_pdf')
    try:
        all_job = {ex.submit(_pull_one, store, sha256, all_target): len(all_target) for sha256, (all_target, _) in by_file.items()}
        for f in as_completed(all_job):
            if not f.result():
                missing += all_job[f]
            done += 1
            if report and (done == file_count or time.monotonic() - time_report >= INTERVAL_REPORT_SECONDS):
                report(f'lấy hồ sơ GCN/GT từ kho: {_number(done)}/{_number(file_count)} tệp')
                time_report = time.monotonic()
    finally:
        ex.shutdown(wait=True, cancel_futures=True)                   # lỗi / việc bị hủy: bỏ tệp chưa bắt đầu tải, chờ tệp đang tải
    log_machine.info('xuất kèm hồ sơ: đặt %s tệp (%s MB, tải về %s MB) vào vùng tạm, %s tệp không còn trong kho', len(can) - missing,
                     total // (1024 * 1024), load // (1024 * 1024), missing)


def sessions_table(session, all_ocr_session, table, locality=None):
    """{id phiên: bản ghi của bảng `bang`}; phiên chưa có tổng kết Bước 4 / chưa có bảng đó → KhongChayDuoc (câu cho người dùng;
    chữ thôn/TDP theo cấp của `locality` — #1677, như routers/bao_cao.py). Bản Rust: viec_nen/bao_cao.rs."""
    group = len(all_ocr_session) > 1
    t = cap_dia_ban.hamlet(locality)
    table_of = {}
    for p in all_ocr_session:
        name = f'Phiên {p.ma}' if group else 'Phiên này'
        if p.manifest is None or p.tong_ket is None:
            raise CannotRun(f'{name} chưa có tổng kết Bước 4 trên máy chủ — quản trị viên đưa hồ sơ của phiên lên lại (lệnh nhap-ho-so).')
        table_of[p.id] = RS.read_table(session, p.id, table)
        if not table_of[p.id]:
            raise CannotRun(f'{name} chưa có bảng rà soát {table} trên máy chủ — bỏ {t} đó khỏi báo cáo gom.' if group else
                                'Phiên này chưa có bảng rà soát đó trên máy chủ.')
    return table_of


def build_temp_area(session, root, ocr_session, locality, table=TABLE_DEFAULT, store=None, report=None):
    """Dựng cây data/ của Bước 5 dưới thư mục `goc` cho phiên `po` — hoặc DANH SÁCH phiên (báo cáo gom: mỗi phiên bảng `bang`, Bước 5
    ghi báo cáo vào bao_cao_ocr/ của địa bàn) → {'dot': thư mục phiên (đầu tiên), 'bao_cao' / 'log': nơi Bước 5 ghi báo cáo / file kiểm,
    'row_count': số dòng bảng rà soát, 'so_ho_so': số JSON hồ sơ}. Thiếu thứ Bước 5 bắt buộc có → KhongChayDuoc (câu cho người dùng).
    `kho` (kho tệp — chỉ truyền khi việc xuất kèm hồ sơ GCN/GT): đặt thêm PDF của hồ sơ có dòng Đã kiểm vào ho_so/ của từng phiên;
    `bao`: hàm báo tiến độ của lúc kéo PDF (keo_pdf)."""
    cfg, handover, _ = SS.error()
    all_ocr_session = list(ocr_session) if isinstance(ocr_session, (list, tuple)) else [ocr_session]
    group = len(all_ocr_session) > 1
    table_of = sessions_table(session, all_ocr_session, table, locality)
    # --- cấu hình địa bàn + hai sổ
    dd = build_locality(session, root, locality)
    number_before = TD.build_file(session, locality.id, Path(dd['TRACKING_PATH']))      # None: địa bàn chưa có sổ theo dõi trong CSDL
    if cap := notice_number(session, locality.id):
        import thong_bao_kq
        _write_json(thong_bao_kq.paths(dd), {'cap': cap})
    row_bg = [SS.ledger_row(b) for b in SS.read_ledger(session, locality.id)]
    if row_bg:
        number = handover.ledger_path(dd)
        number.parent.mkdir(parents=True, exist_ok=True)
        number.write_bytes(handover.ledger_bytes(row_bg))
    # --- từng phiên: tổng kết, JSON hồ sơ, bảng rà soát
    all_td, row_count = [], 0
    for p in all_ocr_session:
        td = cfg.batch_folder(p.ma, batch_dir=dd['BATCH_DIR'])
        _write_json(td['MANIFEST'], p.manifest)
        _write_json(td['SUMMARY'], p.tong_ket)
        reader_machine = write_dossier_json(session, p, td['BATCH'])
        # Thứ tự dòng như bảng xlsx gốc: STT của BIEU 01 ra như bản Windows.
        row_count += write_table(session, p, table, td['BATCH'] / table, reader_machine, table_of[p.id])
        all_td.append(td)
    number_dossier = session.execute(select(func.count()).select_from(M.Dossier).where(M.Dossier.phien_ocr_id.in_([p.id for p in all_ocr_session]))).scalar_one()
    if store is not None:                                                        # xuất kèm hồ sơ GCN/GT: PDF của hồ sơ có dòng Đã kiểm
        _, review = RS.error()
        can = []
        for p, td in zip(all_ocr_session, all_td):
            already_check = list(dict.fromkeys(b.ma_ho_so for b in table_of[p.id] if b.trang_thai == review.STATUS_DONE))
            can += [(td['DOSSIER'] / path, sha256, has) for _, path, sha256, has in dossier_pdf(session, p, already_check)]
        pull_pdf(store, Path(root), can, report)
    place = Path(dd['OCR_REPORT_DIR']) if group else all_td[0]['REPORT']         # báo cáo gom: Bước 5 ghi vào bao_cao_ocr/ của địa bàn
    return {'dot': all_td[0]['BATCH'], 'bao_cao': place, 'log': place / 'log' if group else all_td[0]['LOG'], 'so_dong': row_count,
            'so_ho_so': number_dossier, 'so_theo_doi': Path(dd['TRACKING_PATH']), 'so_truoc': number_before}


# ------------------------------------------------------------------------------------------------------------ chạy script
def run_step5(root, locality_code, session_code, table, participate_number):
    """Chạy scripts/5_export_ocr_report.py trên vùng tạm → (mã thoát, toàn bộ chữ script in ra). ma_phien: một mã, hoặc danh sách mã
    (báo cáo gom: `--dot a b c` như ui/core/commands.py dựng cho "(cả xã)" — Bước 5 lấy ra_soat.xlsx của từng phiên)."""
    cfg, _, _ = SS.error()
    all = [session_code] if isinstance(session_code, str) else list(session_code)
    import lenh_rust
    command = lenh_rust.command(PROJECT_ROOT / 'scripts' / '5_export_ocr_report.py', ['--dot', *all])
    if not Path(cfg.paths(root, locality_code)['TRACKING_PATH']).is_file():     # vùng tạm không có sổ (địa bàn chưa nhập sổ vào CSDL)
        command.append('--khong-cap-nhat-so')
    if table != TABLE_DEFAULT and len(all) == 1:                                 # --ra-soat chỉ dùng với một phiên
        command += ['--ra-soat', str(cfg.batch_folder(all[0], batch_dir=cfg.paths(root, locality_code)['BATCH_DIR'])['BATCH'] / table)]
    if participate_number.get('tach_chua_dat'):
        command.append('--tach-chua-dat')
    if participate_number.get('xuat_ho_so') in EXPORT_DOSSIER:                   # Xuất kèm hồ sơ GCN/GT (17/11/2026): PDF đã nằm sẵn trong vùng tạm
        command += ['--xuat-ho-so', participate_number['xuat_ho_so']]
    command += SCOPE[participate_number.get('pham_vi') or 'chua-ban-giao']
    if participate_number.get('thong_bao'):                                  # Thông báo kết quả đăng ký của hồ sơ đơn ĐKĐĐ (16/11/2026)
        command.append('--thong-bao')
        if participate_number.get('tb_so_dau'):
            command += ['--tb-so-dau', str(participate_number['tb_so_dau'])]
        if participate_number.get('tb_ngay'):
            command += ['--tb-ngay', str(participate_number['tb_ngay'])]
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(root), 'GTDD_DIA_BAN': locality_code, 'PYTHONIOENCODING': 'utf-8', cfg.STORE_BACKEND_ENV: 'local'}
    try:
        p = subprocess.run(command, env=env, cwd=str(PROJECT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=DEADLINE_SCRIPT)
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') + f'\n✗ Bước 5 chạy quá {DEADLINE_SCRIPT // 60} phút — đã dừng.'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


MESSAGE_BY_APP = (('chạy với --tach-chua-dat', 'chọn chế độ Tách'),)


def error_message(log, root, step='Bước 5'):
    """Câu cho người dùng từ nhật ký của script lỗi: dòng ✗ cuối cùng (câu script viết cho người dùng), bỏ đường dẫn vùng tạm."""
    row = [d.strip() for d in (log or '').splitlines() if d.strip().startswith('✗')]
    if not row:
        return f'{step} dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.'
    message = row[-1].lstrip('✗ ').strip()
    for path in (str(root), str(root).replace('\\', '/')):
        message = message.replace(path, '').replace(path.lower(), '')
    for of_command, of_app in MESSAGE_BY_APP:                   # câu Bước 5 viết cho người chạy lệnh: đổi sang thứ người dùng app bấm được
        message = message.replace(of_command, of_app)
    return message[:1000]


# ------------------------------------------------------------------------------------------------------------ cất kết quả
def _cut_file(session, store, f):
    """File → kho tệp + bảng tep (một bản cho mỗi nội dung) → id."""
    sha256, has, _ = store.import_file(f)
    file_id = session.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == sha256)).scalar()
    if file_id is None:
        file = M.FileRecord(sha256=sha256, co=has)
        session.add(file)
        session.flush()
        file_id = file.id
    return file_id


def _cut_attached_dossier(session, store, folder, xh, name_report):
    """Thư mục <tên báo cáo>_ho_so/ Bước 5 --xuat-ho-so vừa xếp trong vùng tạm → DANH SÁCH [đường dẫn trong thư mục, sha256, số byte]
    cất kho tệp (một file JSON nhỏ). Không cất ZIP, không cất lại PDF: file xuất là bản chép của tệp kho đang giữ (kho.nhap thấy cùng
    sha256 thì không chép gì); ZIP dựng dạng luồng từ danh sách này mỗi lần tải. xh: mục "xuat_ho_so" của file kiểm → chính mục đó, bỏ
    đường dẫn vùng tạm, thêm `tep_id` (danh sách), `ten` (tên thư mục gốc trong ZIP = tên báo cáo đã cất + _ho_so), `so_tep`, `co`
    (tổng byte). Bước 5 không chép được file nào → không có `tep_id` (báo cáo không có gói hồ sơ)."""
    xh = {k: v for k, v in xh.items() if k != 'thu_muc'}
    items = []
    for p in sorted(x for x in folder.rglob('*') if x.is_file()) if folder.is_dir() else ():
        sha256, has, _ = store.import_file(p)
        items.append([p.relative_to(folder).as_posix(), sha256, has])
    if not items:
        return xh
    f = folder.parent / f'{folder.name}.json'
    f.write_text(json.dumps(items, ensure_ascii=False), encoding='utf-8')
    return {**xh, 'tep_id': _cut_file(session, store, f), 'ten': f'{Path(name_report).stem}_ho_so', 'so_tep': len(items), 'co': sum(x[2] for x in items)}


def save_report(session, store, place, all_ocr_session, job):
    """Báo cáo Bước 5 vừa ghi trong vùng tạm (noi: kết quả dung_vung_tam — thư mục báo cáo, thư mục file kiểm) → kho tệp + bảng
    bao_cao → BaoCao. cac_po một phiên → báo cáo của phiên đó; nhiều phiên → báo cáo gom của địa bàn (phien_ocr_id trống, cac_phien =
    mã các phiên, tên trong sổ bàn giao bao_cao_ocr/<tên> như giao diện trên máy)."""
    cfg, _, _ = SS.error()
    items = sorted((p for p in cfg.report_file(place['bao_cao']) if p.name.startswith('BaoCao_ThuThap_OCR_')), key=lambda p: p.stat().st_mtime)
    if not items:
        raise CannotRun('Bước 5 chạy xong nhưng không thấy file báo cáo — báo quản trị viên xem nhật ký của việc.')
    f = items[-1]
    folder = f.parent                                            # báo cáo gom: bao_cao_ocr/<yyyy-mm-dd>/ (cũ dd-mm-yyyy) (Thông báo, _ho_so cạnh báo cáo)
    try:
        check = json.loads((Path(place['log']) / f'{f.stem}_kiem.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        check = {}
    for k in ('bao_cao', 'mau', 'ra_soat'):                       # đường dẫn trong vùng tạm vô nghĩa sau khi xóa: chỉ giữ tên file
        if isinstance(check.get(k), str):
            check[k] = Path(check[k]).name
        elif isinstance(check.get(k), list):                       # báo cáo gom: bảng rà soát của từng phiên → <phiên>/<tên bảng>
            check[k] = [f'{Path(str(x)).parent.name}/{Path(str(x)).name}' for x in check[k]]
    group = len(all_ocr_session) > 1
    locality_id = all_ocr_session[0].dia_ban_id
    first = 'bao_cao_ocr' if group else f'dot/{all_ocr_session[0].ma}/bao_cao'
    file_id = _cut_file(session, store, f)
    name, n = f.name, 1
    while session.execute(select(M.Report.id).where(M.Report.dia_ban_id == locality_id, M.Report.duong_dan == f'{first}/{name}')).scalar() is not None:
        n += 1                                                    # hai lần xuất trong cùng một phút: Bước 5 đặt tên theo phút
        name = f'{f.stem} ({n}){f.suffix}'
    tb = check.get('thong_bao')
    if isinstance(tb, dict) and tb.get('tep') and (f_tb := folder / Path(str(tb['tep'])).name).is_file():
        import thong_bao_kq                                       # file Word Thông báo kết quả đăng ký (Bước 5 --thong-bao)
        check['thong_bao'] = {**tb, 'tep_id': _cut_file(session, store, f_tb), 'ten': thong_bao_kq.filename(name)}
    if isinstance(check.get('xuat_ho_so'), dict):                  # thư mục hồ sơ GCN / GT xuất kèm (Bước 5 --xuat-ho-so)
        check['xuat_ho_so'] = _cut_attached_dossier(session, store, folder / f'{f.stem}_ho_so', check['xuat_ho_so'], name)
    check['drive'] = {'trang_thai': 'cho'}                         # bàn giao tự động lên Drive (ban_giao_drive, timer banin-ban-giao)
    report = M.Report(dia_ban_id=locality_id, phien_ocr_id=None if group else all_ocr_session[0].id, cac_phien=[p.ma for p in all_ocr_session] if group else [],
                  viec_id=job.id, ten=name, duong_dan=f'{first}/{name}', tep_id=file_id, tham_so=job.tham_so or {}, kiem=check,
                  nguoi_tao_id=job.nguoi_tao_id)
    session.add(report)
    session.flush()
    session.refresh(report)
    return report


MESSAGE_REMOVE_BG_NO_DOSSIER = 'Báo cáo không có hồ sơ nào trong BIEU 01 — không có gì để đánh dấu bàn giao.'
MESSAGE_REMOVE_BG_NOT_YET_LAND = 'Báo cáo chưa đạt kiểm công thức — chưa đánh dấu bàn giao; xem lại rồi bấm Đánh dấu đã bàn giao.'
MESSAGE_REMOVE_BG_EXPIRED_PERMISSION = 'Người xuất không còn quyền sửa ở địa bàn này — chưa đánh dấu bàn giao.'
MESSAGE_REMOVE_BG_ERROR = 'Không đánh dấu bàn giao được — báo cáo vẫn đã xuất; bấm Đánh dấu đã bàn giao ở bảng.'


def self_handover(session, report, job, bg):
    """tham_so.ban_giao của việc → đánh dấu báo cáo bc đã bàn giao (so_sach.danh_dau) → {so_ho_so, ngay} | {bo_qua: câu}. Người xếp việc
    phải CÒN quyền sửa địa bàn lúc việc chạy (bị thu quyền / khóa / xóa giữa chừng thì không đánh dấu). Đánh dấu chạy trong savepoint:
    hỏng thì chỉ bỏ phần đánh dấu — báo cáo vẫn lưu, ket_qua nói lý do. Chạy lại cho cùng báo cáo thay dấu cũ (danh_dau), không nhân đôi."""
    from trung_tam.xac_thuc import CurrentUser, check_permission
    k = report.kiem or {}
    dossier = k.get('ho_so') or {}
    if not dossier:
        return {'bo_qua': MESSAGE_REMOVE_BG_NO_DOSSIER}
    if (k.get('kiem_cong_thuc') or {}).get('dat') is False:
        return {'bo_qua': MESSAGE_REMOVE_BG_NOT_YET_LAND}
    nd = session.get(M.User, job.nguoi_tao_id) if job.nguoi_tao_id else None
    if nd is None or nd.khoa:
        return {'bo_qua': MESSAGE_REMOVE_BG_EXPIRED_PERMISSION}
    try:
        check_permission(session, CurrentUser(nd, None, 0), report.dia_ban_id, 'sua')
    except ApiError:
        return {'bo_qua': MESSAGE_REMOVE_BG_EXPIRED_PERMISSION}
    user = SimpleNamespace(user=nd, device=SimpleNamespace(id=None, ten='Máy chủ'))
    day = date.fromisoformat(bg['ngay']) if bg.get('ngay') else datetime.now(timezone(timedelta(hours=7))).date()
    layer = session.begin_nested()
    try:
        n = SS.mark(session, user, report.dia_ban_id, report.duong_dan, dossier, day, bg.get('ghi_chu') or '')
        layer.commit()
    except Exception:                                     # noqa: BLE001 — lỗi đánh dấu không được làm mất báo cáo vừa xuất
        layer.rollback()
        log_machine.exception('không đánh dấu bàn giao được báo cáo %s', report.id)
        return {'bo_qua': MESSAGE_REMOVE_BG_ERROR}
    return {'so_ho_so': n, 'ngay': day.isoformat()}


def report_out(report, handover=None):
    k = report.kiem or {}
    return {'id': report.id, 'phien_ocr_id': report.phien_ocr_id, 'cac_phien': report.cac_phien or [], 'ten': report.ten, 'duong_dan': report.duong_dan, 'tao_luc': report.tao_luc.isoformat(),
            'nguoi_tao_id': report.nguoi_tao_id, 'tham_so': report.tham_so, 'so_dong': k.get('dong'), 'chua_dat_chuan': k.get('chua_dat_chuan'),
            'so_ho_so': len(k.get('ho_so') or {}), 'dat_kiem_cong_thuc': (k.get('kiem_cong_thuc') or {}).get('dat'),
            'pham_vi': k.get('pham_vi'), 'ban_giao': handover, 'thong_bao': _notice_out(k.get('thong_bao')),
            'ho_so_kem': _dossier_out_attached(k.get('xuat_ho_so'))}


def _dossier_out_attached(xh):
    """Gói hồ sơ GCN / GT xuất kèm báo cáo → {'ten' (file ZIP), 'cach', 'so_ho_so', 'so_tep', 'co' (byte), 'thieu_tep' (manifest ghi mà
    máy chủ không có), 'ho_so_khong_tep' (hồ sơ trong báo cáo không có file GCN / GT)} hoặc None (không xuất kèm / không có file nào)."""
    if not isinstance(xh, dict) or not xh.get('tep_id'):
        return None
    return {'ten': f'{xh.get("ten") or "ho_so"}.zip', 'cach': xh.get('cach'), 'so_ho_so': xh.get('ho_so'), 'so_tep': xh.get('so_tep'),
            'co': xh.get('co'), 'thieu_tep': xh.get('thieu') or 0, 'ho_so_khong_tep': xh.get('ho_so_khong_file') or 0}


def _notice_out(tb):
    """Thông báo kết quả đăng ký kèm báo cáo → {'ten', 'so_ho_so', 'so'} (số mới cấp) hoặc None (không xuất / không có hồ sơ đơn)."""
    if not isinstance(tb, dict) or not tb.get('tep_id'):
        return None
    return {'ten': tb.get('ten') or '', 'so_ho_so': tb.get('ho_so'), 'so': sorted(c.get('so') for c in tb.get('cap') or [] if isinstance(c, dict))}


# ------------------------------------------------------------------------------------------------------------ làm một việc
def job_session(session, v):
    """Các phiên OCR của việc `bao_cao`: việc gắn một phiên → [phiên đó]; việc gom (tham_so.cac_phien = mã các phiên của địa bàn) →
    các phiên theo đúng thứ tự đã xếp. Phiên không còn → KhongChayDuoc."""
    if v.phien_ocr_id:
        ocr_session = session.get(M.OcrSession, v.phien_ocr_id)
        return [ocr_session] if ocr_session is not None else []
    all_code = list(dict.fromkeys([str(m) for m in (v.tham_so or {}).get('cac_phien') or []]))
    has = {p.ma: p for p in session.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == v.dia_ban_id,
                                                                  M.OcrSession.ma.in_(all_code or ['']))).scalars()}
    if missing := [m for m in all_code if m not in has]:
        raise CannotRun(f'Phiên {", ".join(missing)} không còn trên máy chủ — mở lại hộp báo cáo rồi xuất lại.')
    return [has[m] for m in all_code]


def make_report(factory, store, job_id, time_receive, run=run_step5):
    """Thực hiện việc `bao_cao` đã nhận (đúng lần nhận `lan_nhan`): dựng vùng tạm → chạy Bước 5 → cất báo cáo → báo xong; hỏng thì
    báo lỗi kèm câu cho người dùng. Mỗi chặng một giao dịch riêng; vùng tạm xóa khi xong. → 'xong' | 'loi'. Việc gom nhiều phiên:
    `chay` nhận danh sách mã phiên thay cho một mã. Kéo hồ sơ báo tiến độ kèm gia hạn thuê; ngay trước Bước 5 gia hạn thêm một lần (câu
    CAU_CHAY_BUOC_5) — việc bị hủy giữa chừng thì gia hạn ném ApiError mat_viec, dừng ở đó."""
    def bao(message):
        with factory.begin() as p:
            V.extend_lease(p, None, job_id, time_receive, lease_seconds=LEASE_SECONDS, notice=message)

    with tempfile.TemporaryDirectory(prefix='banin_buoc5_') as temp:
        root = Path(temp)
        try:
            with factory() as p:
                v = p.get(M.Job, job_id)
                all_ocr_session = job_session(p, v)
                if not all_ocr_session:
                    raise CannotRun('Việc xuất báo cáo này không gắn với phiên OCR nào.')
                locality = p.get(M.Locality, v.dia_ban_id)
                group = len(all_ocr_session) > 1
                participate_number, locality_code, all_code = dict(v.tham_so or {}), locality.ma, [ocr_session.ma for ocr_session in all_ocr_session]
                table = TABLE_DEFAULT if group else participate_number.get('bang') or TABLE_DEFAULT      # báo cáo gom: ra_soat.xlsx của từng phiên
                attached_dossier = participate_number.get('xuat_ho_so') in EXPORT_DOSSIER
                info = build_temp_area(p, root, all_ocr_session if group else all_ocr_session[0], locality, table, store if attached_dossier else None, bao)
                p.rollback()
            bao(MESSAGE_RUN_STEP5)
            ma, log = run(root, locality_code, all_code if group else all_code[0], table, participate_number)
            if ma != 0:
                raise CannotRun(error_message(log, root), (log or '').replace(str(root), '')[-6000:])
            with factory.begin() as p:
                v = p.get(M.Job, job_id)
                lich_su.set_job(p, v.nguoi_tao_id)
                report = save_report(p, store, info, job_session(p, v), v)
                # Bước 2 / ghi sổ nền ở làn kia có thể đang ghi cùng sổ: khóa sau phần cất tệp (lâu, chỉ đụng dòng mới của tep / bao_cao),
                # trước khóa dòng sổ và khóa sự kiện. Dòng sổ khóa TRƯỚC khóa sự kiện (cùng thứ tự tuyến sửa Sổ theo dõi — dong_bo.cap_nhat
                # rồi phat): phát sự kiện bao_cao trước ap_tu_file thì hai bên giữ khóa ngược chiều nhau → khóa chết
                TD.ledger_write_lock(p, report.dia_ban_id)
                nhat_ky.write(p, None, 'them', 'bao_cao', report.id, after={'ten': report.ten, 'phien': ', '.join(all_code), 'tham_so': report.tham_so},
                            locality_id=report.dia_ban_id)
                number = None
                if info['so_truoc'] is not None and info['so_theo_doi'].is_file():      # Bước 5 đã đánh dấu lên file sổ của vùng tạm
                    number = TD.apply_from_file(p, report.dia_ban_id, info['so_theo_doi'], info['so_truoc'])
                # Đánh dấu bàn giao khi xuất xong: khóa sổ bàn giao SAU dòng sổ theo dõi, TRƯỚC khóa sự kiện (tuyến Đánh dấu đã bàn giao
                # cũng khóa sổ bàn giao rồi mới phát sự kiện)
                self_deliver = self_handover(p, report, v, participate_number['ban_giao']) if isinstance(participate_number.get('ban_giao'), dict) else None
                dong_bo.emit(p, 'them', 'bao_cao', report.id, report.dia_ban_id, report_out(report))
                if number is not None:
                    if number['sua'] or number['them']:
                        nhat_ky.write(p, None, 'cap_nhat', 'theo_doi', report.dia_ban_id, after={**number, 'bao_cao': report.ten}, locality_id=report.dia_ban_id)
                        dong_bo.emit(p, 'sua', 'theo_doi', report.dia_ban_id, report.dia_ban_id, {**number, 'bao_cao': report.ten})
                result = {'bao_cao_id': report.id, 'ten': report.ten, 'so_theo_doi': number, 'nhat_ky': log[-6000:]}
                if self_deliver is not None:
                    result['ban_giao'] = self_deliver
                if attached_dossier:                                     # None: Bước 5 không chép được file nào (máy chủ chưa có PDF của các hồ sơ đó)
                    result['ho_so_kem'] = _dossier_out_attached(report.kiem.get('xuat_ho_so'))
                V.done(p, None, job_id, time_receive, result)
            return 'xong'
        except CannotRun as e:
            message, log_error = str(e), e.log
        except ApiError:
            raise                                                 # mất việc (đã hủy / máy khác nhận): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            log_machine.exception('lỗi khi làm việc bao_cao %s', job_id)
            message, log_error = 'Máy chủ gặp lỗi khi xuất báo cáo — báo quản trị viên.', ''
        with factory.begin() as p:
            V.report_error(p, None, job_id, time_receive, message, result={'nhat_ky': log_error} if log_error else None)
        return 'loi'
