"""
Báo cáo ngày cho phường: điền số liệu HÔM NAY của từng tổ dân phố (TDP) vào file mẫu Excel "BÁO CÁO HẰNG NGÀY" — sheet BÁO CÁO TỔNG
(công thức lấy số từ sheet con) và mỗi TDP một sheet (mỗi ngày một dòng: số hồ sơ đã thu thập / cần quy chủ / đã quy chủ PHÁT SINH
trong ngày, cột F–J cộng dồn bằng SUMIF). Giữ nguyên công thức và định dạng của mẫu; chỉ ghi cột B/C/D của dòng hôm nay, thêm dòng ngày
khi mẫu chưa có. Người dùng chốt 28/10/2026:
  TỔNG SỐ HỒ SƠ (B4)  nhập tay trong mẫu — không đụng.
  ĐÃ THU THẬP         số thửa trong sheet TỔNG HỢP của kết quả Bước 1 mới nhất của TDP (= ket_qua.tong_hop trong phan_loai.json).
  CẦN QUY CHỦ         thửa Bước 1 chưa có chủ (Đất ở / NN - Chưa có chủ, Đất khác không tên) — đúng tab Cần quy chủ của trang Bản đồ.
  ĐÃ QUY CHỦ          thửa cần quy chủ đã có "Chủ sử dụng xác minh" trong bảng cập nhật thửa CAP_NHAT_THUA (trang Bản đồ).
  KHÔNG SỬ DỤNG (E)   nhập tay — không đụng.
Số ghi vào dòng hôm nay = lũy kế hôm nay − tổng các dòng ngày trước (chạy lại trong ngày ghi đè dòng hôm nay; âm vẫn ghi để lũy kế
đúng, có cảnh báo). TDP trong mẫu chưa chạy Bước 1 thì sheet giữ nguyên. Tên sheet ghép với TDP bỏ tiền tố "TDP", dấu cách thừa, hoa/thường.

  python -X utf8 scripts/bao_cao_ngay.py                                        # địa bàn đang chọn, ghi dòng hôm nay
  python -X utf8 scripts/bao_cao_ngay.py --mau "BÁO CÁO HẰNG NGÀY ….xlsx"       # lần đầu: chép mẫu vào data/<địa bàn>/bao_cao_ngay/
  python -X utf8 scripts/bao_cao_ngay.py --cai-lich --vai kho                   # máy quản trị: Task Scheduler 2 giờ/lần (--gio N); --go-lich gỡ
  python -X utf8 scripts/bao_cao_ngay.py --lich                                 # một lượt mọi địa bàn, log data/_he_thong/bao_cao_ngay/<ngày>.log
File làm việc: data/<địa bàn>/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx (+ bao_cao_ngay.json tóm tắt lần chạy cho trang Báo cáo ngày).
Chế độ kho Drive (KHO_BACKEND=drive): đọc Bước 1 và bảng cập nhật thửa thẳng trên kho bằng Gmail đang đăng nhập (--vai kho ở máy quản trị);
file báo cáo <địa bàn>/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx trên kho thay nội dung tại chỗ (giữ ID, lịch sử phiên bản) kèm Google Sheet
BAO_CAO_HANG_NGAY_xem để xem trên web; giữ khóa <địa bàn>:bao_cao_ngay trong lúc ghi. Xong, nếu máy có LibreOffice thì tính thử công thức
trên bản sao để bắt lỗi #REF! và in bảng BÁO CÁO TỔNG (--khong-tinh-lai bỏ). Chưa có file báo cáo và không --mau → báo ✗.
"""

import argparse
import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import excel_io  # noqa: E402
from kho import che_do, mo_kho_bang, ten_may  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'
SHEET_TONG = 'BÁO CÁO TỔNG'
SHEET_TONG_HOP = 'TỔNG HỢP'                 # sheet của PHAN_LOAI_DAT.xlsx (Bước 1): tiêu đề 2 dòng, mỗi thửa một dòng
DONG_DAU, DONG_CUOI = 7, 1196               # dòng ngày đầu / cuối trong sheet TDP của mẫu (công thức SUMIF tới dòng 1196)
COT_SO = {'thu_thap': 2, 'can_quy_chu': 3, 'da_quy_chu': 4}       # B, C, D: số phát sinh trong ngày
COT_CONG_THUC = range(6, 11)                # F–J: lũy kế (SUMIF) và còn cần quy chủ — chép từ dòng trên khi thêm dòng ngày
O_TONG = {'D4': '=SUM(B7:B1196)', 'F4': '=SUM(C7:C1196)', 'D5': '=SUM(D7:D1196)', 'B5': '=IF(B4="","",MAX(0,B4-D5))'}   # ghi khi ô trống
TEN_COT = {'thu_thap': 'đã thu thập', 'can_quy_chu': 'cần quy chủ', 'da_quy_chu': 'đã quy chủ'}
TEN_XEM = 'BAO_CAO_HANG_NGAY_xem.xlsx'      # bản Google Sheet để xem trên kho (như báo cáo Bước 5)
TEN_TOM_TAT = 'bao_cao_ngay.json'
TEN_KHOA = 'bao_cao_ngay'
TEN_LICH = 'GTDD bao cao ngay'


def _ban_do():
    """ui/core/ban_do.py (thuần Python, không streamlit): nap_gd1, nap_cap_nhat, danh_sach_quy_chu — cùng quy tắc với tab Cần quy chủ."""
    ui = str(Path(config.PROJECT_ROOT) / 'ui')
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from core import ban_do
    return ban_do


# ---------------------------------------------------------------- hàm thuần trên mẫu
def khoa_tdp(ten):
    """Khóa ghép tên sheet ↔ TDP: bỏ tiền tố "TDP" / "Tổ dân phố", dấu cách thừa, NFC, không phân biệt hoa/thường."""
    return config.chuan_tdp(config.tdp_tu_ten_file(ten) or ten)


def khop_sheet_tdp(ten_sheet):
    """{khóa TDP: tên sheet} của mẫu, bỏ sheet BÁO CÁO TỔNG; hai sheet cùng khóa → giữ sheet đầu. → (khớp, cảnh báo)."""
    khop, canh_bao = {}, []
    for ten in ten_sheet:
        if config.chuan_tdp(ten) == config.chuan_tdp(SHEET_TONG):      # tên sheet tổng gõ dấu tổ hợp / hoa thường khác vẫn nhận ra
            continue
        k = khoa_tdp(ten)
        if not k:
            continue
        if k in khop:
            canh_bao.append(f'sheet "{ten}" trùng TDP với sheet "{khop[k]}" — bỏ qua')
            continue
        khop[k] = ten
    return khop, canh_bao


def dem_thu_thap(nguon):
    """Số thửa đã thu thập của một kết quả Bước 1 = số dòng có Mã tờ-thửa trong sheet TỔNG HỢP (tiêu đề 2 dòng) — bằng
    ket_qua.tong_hop trong phan_loai.json. nguon: đường dẫn hoặc BytesIO. Không có sheet → None."""
    wb = openpyxl.load_workbook(nguon, read_only=True, data_only=True)
    try:
        if SHEET_TONG_HOP not in wb.sheetnames:
            return None
        rows = wb[SHEET_TONG_HOP].iter_rows(min_row=2, values_only=True)
        tieu_de = [str(h).strip() if h is not None else '' for h in next(rows, ())]
        cot = tieu_de.index('Mã tờ-thửa') if 'Mã tờ-thửa' in tieu_de else 0
        return sum(1 for r in rows if len(r) > cot and r[cot] not in (None, ''))
    finally:
        wb.close()


def so_lieu_tdp(gd1, cap_nhat, thu_thap, tu_ban_do=None):
    """{'thu_thap', 'can_quy_chu', 'da_quy_chu'} của một TDP: cần / đã quy chủ theo ban_do.danh_sach_quy_chu (tab Cần quy chủ);
    tu_ban_do: chế độ máy, tập thửa đã sửa Tên chủ trên bản đồ (gd1 đã phủ nhật ký quy chủ)."""
    ds = _ban_do().danh_sach_quy_chu(gd1, cap_nhat, tu_ban_do=tu_ban_do)
    return {'thu_thap': int(thu_thap), 'can_quy_chu': len(ds), 'da_quy_chu': sum(1 for r in ds if r['Đã quy chủ'])}


def _ngay(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for mau in ('%d/%m/%Y', '%Y-%m-%d'):
            try:
                return datetime.strptime(v.strip(), mau).date()
            except ValueError:
                pass
    return None


def _so(v):
    try:
        return float(v) if v not in (None, '') else 0.0
    except (TypeError, ValueError):
        return 0.0


def doc_dong_ngay(ws):
    """[(dòng, ngày, [B, C, D])] các dòng có ngày ở cột A (dòng 7 trở đi)."""
    out = []
    for r in range(DONG_DAU, min(ws.max_row, DONG_CUOI) + 1):
        ng = _ngay(ws.cell(r, 1).value)
        if ng:
            out.append((r, ng, [ws.cell(r, c).value for c in COT_SO.values()]))
    return out


def them_dong_ngay(ws, dong_truoc, dong_moi, ngay):
    """Dòng ngày mới ngay sau dòng ngày cuối: A = ngày, định dạng chép từ dòng trên, F–J chép công thức dời dòng (Translator) —
    cũng ghi đè công thức sẵn có ở dòng đó của mẫu. → cảnh báo."""
    canh_bao = []
    for c in range(1, 11):
        goc, o = ws.cell(dong_truoc, c), ws.cell(dong_moi, c)
        o.font, o.border, o.alignment = copy.copy(goc.font), copy.copy(goc.border), copy.copy(goc.alignment)
        o.number_format = goc.number_format
        if c in COT_CONG_THUC:
            ct = goc.value
            if isinstance(ct, str) and ct.startswith('='):
                cot = get_column_letter(c)
                o.value = Translator(ct, origin=f'{cot}{dong_truoc}').translate_formula(f'{cot}{dong_moi}')
            else:
                canh_bao.append(f'cột {get_column_letter(c)} dòng {dong_truoc} không có công thức để chép xuống dòng {dong_moi}')
    ws.cell(dong_moi, 1).value = datetime(ngay.year, ngay.month, ngay.day)
    return canh_bao


def dien_sheet_tdp(ws, ngay, so_lieu):
    """Ghi dòng ngay của sheet TDP: B/C/D = lũy kế hôm nay (so_lieu) − tổng các dòng ngày trước; chạy lại cùng ngày ghi đè.
    → {'dong', 'tang', 'luy_ke', 'them_dong', 'canh_bao'}; ValueError khi mẫu không điền được."""
    canh_bao = []
    for o, ct in O_TONG.items():
        if ws[o].value in (None, ''):
            ws[o].value = ct
            canh_bao.append(f'ô {o} trống — đã ghi công thức {ct}')
    dong = doc_dong_ngay(ws)
    truoc = {k: 0.0 for k in COT_SO}
    dong_nay, sau = None, 0
    for r, ng, gt in dong:
        if ng < ngay:
            for k, v in zip(COT_SO, gt):
                truoc[k] += _so(v)
        elif ng == ngay:
            dong_nay = dong_nay or r
        elif any(v not in (None, '') for v in gt):
            sau += 1
    them = False
    if dong_nay is None:
        if dong and ngay < dong[-1][1]:
            raise ValueError(f'sheet "{ws.title}" không có dòng ngày {ngay:%d/%m/%Y} dù có dòng ngày sau đó — thêm dòng đúng ngày vào mẫu')
        dong_moi = dong[-1][0] + 1 if dong else DONG_DAU
        if dong_moi > DONG_CUOI:
            raise ValueError(f'sheet "{ws.title}" đã hết chỗ (dòng {DONG_CUOI}) — mở rộng mẫu')
        if dong:
            canh_bao += them_dong_ngay(ws, dong[-1][0], dong_moi, ngay)
        else:
            ws.cell(dong_moi, 1).value = datetime(ngay.year, ngay.month, ngay.day)
        dong_nay, them = dong_moi, True
    tang = {}
    for k, c in COT_SO.items():
        tang[k] = int(round(so_lieu[k] - truoc[k]))
        ws.cell(dong_nay, c).value = tang[k]
        if tang[k] < 0:
            canh_bao.append(f'{TEN_COT[k]} hôm nay {so_lieu[k]} nhỏ hơn lũy kế các ngày trước {int(truoc[k])} — ghi số âm để lũy kế đúng')
    if sau:
        canh_bao.append(f'có số liệu ở {sau} dòng sau ngày {ngay:%d/%m/%Y} — lũy kế các ngày đó sẽ cộng cả hôm nay')
    return {'dong': dong_nay, 'tang': tang, 'luy_ke': {k: int(so_lieu[k]) for k in COT_SO}, 'them_dong': them, 'canh_bao': canh_bao}


def dien_bao_cao(wb, ngay, so_lieu):
    """Điền dòng ngay cho các sheet trong so_lieu (kết quả so_lieu_hien_tai()['tdp']); sheet BÁO CÁO TỔNG, cột E, ô B4 không đụng.
    → {'ngay', 'tdp': {tên sheet: kết quả dien_sheet_tdp + 'tdp', 'phien'}, 'canh_bao'}."""
    kq = {'ngay': ngay.isoformat(), 'tdp': {}, 'canh_bao': []}
    for ten, s in so_lieu.items():
        r = dien_sheet_tdp(wb[ten], ngay, s)
        kq['canh_bao'] += [f'{ten}: {c}' for c in r.pop('canh_bao')]
        kq['tdp'][ten] = {**r, 'tdp': s['tdp'], 'phien': s['phien']}
    wb.calculation.fullCalcOnLoad = True        # openpyxl không tính công thức: Excel tính lại khi mở
    return kq


# ---------------------------------------------------------------- nguồn số liệu: máy / kho
def _tdp_tu_log(log):
    """TDP của một phiên Bước 1 từ phan_loai.json (như ui/core/paths.tdp_tu_log): khóa 'tdp', phiên cũ suy từ tên file --moi."""
    if log.get('tdp'):
        return str(log['tdp'])
    files = log.get('doc_file') or []
    return config.tdp_tu_ten_file(files[0].get('file', '')) if files else ''


class NguonMay:
    """Dữ liệu trong data/<địa bàn>/ trên máy."""
    tren_kho = False

    def __init__(self, dia_ban, root=None):
        self.dia_ban = dia_ban
        self.d = config.duong_dan(root or config.DATA_ROOT, dia_ban, root_mau=config.MAU_ROOT)
        self.tep = self.d['BAO_CAO_NGAY_PATH']

    def mo_ta(self):
        return f'data/{self.dia_ban}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}'

    def phien_buoc1(self):
        """{khóa TDP: (tên TDP, mã phiên, mốc, nguồn PHAN_LOAI_DAT)} — phiên Bước 1 mới nhất (theo lúc chạy) của từng TDP."""
        out, d = {}, self.d['DOT_DIR']
        if not d.exists():
            return out
        for p in sorted(d.iterdir()):
            if not p.is_dir():
                continue
            td = config.thu_muc_dot(p.name, d)
            f = td['PHAN_LOAI'] / config.PHAN_LOAI_FILE
            if not f.exists():
                continue
            try:
                log = json.loads((td['PHAN_LOAI'] / 'phan_loai.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                log = {}
            tdp = _tdp_tu_log(log)
            if not tdp:
                continue
            moc = str(log.get('thoi_gian') or datetime.fromtimestamp(f.stat().st_mtime).isoformat())
            k = khoa_tdp(tdp)
            if k not in out or moc > out[k][2]:
                out[k] = (tdp, p.name, moc, f)
        return out

    def doc_gd1(self, nguon):
        return Path(nguon).read_bytes()

    def doc_nhat_ky(self):
        """Quy chủ trên bản đồ, chế độ máy (05/11/2026): giá trị mới nhất theo thửa trong ban_do/nhat_ky_quy_chu.xlsx."""
        import quy_chu
        return quy_chu.moi_nhat(quy_chu.doc_nhat_ky(self.d['BAN_DO_NHAT_KY']))

    def doc_cap_nhat(self):
        return _ban_do().cap_nhat_tu_nhat_ky(self.doc_nhat_ky())

    def co_bao_cao(self):
        return self.tep.exists()

    def doc_bao_cao(self):
        return self.tep.read_bytes()

    def chep_mau(self, mau):
        self.tep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mau, self.tep)

    def ghi_bao_cao(self, nd, tom_tat):
        # Tên tạm theo tiến trình: lượt lịch (--lich) và nút Cập nhật hôm nay chạy cùng lúc thì mỗi bên đổi tên file tạm của mình —
        # trước 29/10/2026 tên chung, bên sau FileNotFoundError, trang báo 'có lỗi (mã 1)' dù file đã ghi (rà soát T4-107)
        tam = self.tep.with_name(f'{self.tep.stem}.{os.getpid()}.tmp')
        tam.write_bytes(nd)
        try:
            os.replace(tam, self.tep)                  # file đang mở trong Excel → PermissionError
        except PermissionError:
            tam.unlink(missing_ok=True)
            raise
        f = self.tep.parent / TEN_TOM_TAT              # json cũng qua file tạm: bên kia (trang) không đọc phải file đang ghi dở
        tam = f.with_name(f'{f.stem}.{os.getpid()}.tmp')
        tam.write_text(json.dumps(tom_tat, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tam, f)

    def doc_tom_tat(self):
        """Tóm tắt lần cập nhật gần nhất; None khi chưa có file. File có mà không đọc được (cụt, hỏng) → ValueError để trang báo đúng
        nguyên nhân, không coi là "chưa cập nhật lần nào" (rà soát T2-207)."""
        f = self.tep.parent / TEN_TOM_TAT
        if not f.exists():
            return None
        try:
            return json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise ValueError(f'không đọc được {TEN_TOM_TAT} ({type(e).__name__}: {e})') from e


class NguonKho:
    """Dữ liệu của địa bàn trên kho Drive, đọc thẳng qua API (không qua bộ chạy); file báo cáo và bản xem cũng trên kho."""
    tren_kho = True

    def __init__(self, k, b, dia_ban):
        self.k, self.b, self.dia_ban = k, b, dia_ban
        goc = f'{dia_ban}/bao_cao_ngay'
        self.p_bao_cao, self.p_xem, self.p_tom_tat = f'{goc}/{config.BAO_CAO_NGAY_FILE}', f'{goc}/{TEN_XEM}', f'{goc}/{TEN_TOM_TAT}'
        self.t = None
        self.vua_tao = False                     # file báo cáo do chính lượt này chép từ mẫu (chep_mau)

    def mo_ta(self):
        return f'{self.p_bao_cao} trên kho'

    def phien_buoc1(self):
        from kho import dinh_danh as dd
        phien = [t for t in self.k.liet_ke(f'{self.dia_ban}/dot') if t.kieu == dd.THU_MUC]
        con = self.k.liet_ke_nhieu([f'{t.duong_dan}/phan_loai' for t in phien])
        out = {}
        for p, ds in con.items():
            tep = {Path(t.duong_dan).name: t for t in ds}
            f, lg = tep.get(config.PHAN_LOAI_FILE), tep.get('phan_loai.json')
            if f is None:
                continue
            try:
                log = json.loads(self.k.dr.doc_noi_dung(lg.id)) if lg is not None else {}
            except (KhoLoi, ValueError):
                log = {}
            tdp = _tdp_tu_log(log)
            if not tdp:
                continue
            moc = str(log.get('thoi_gian') or f.sua_luc)
            k, ma = khoa_tdp(tdp), p.split('/')[-2]
            if k not in out or moc > out[k][2]:
                out[k] = (tdp, ma, moc, f)
        return out

    def doc_gd1(self, t):
        from kho import dinh_danh as dd
        return self.k.dr.doc_noi_dung(t.id, xuat_mime=dd.MIME_XLSX if t.kieu == dd.SHEET else None)

    def doc_nhat_ky(self):
        return None                      # trên kho quy chủ nằm ở bảng CAP_NHAT_THUA (doc_cap_nhat), không ghi vào file phân loại

    def doc_cap_nhat(self):
        BD = _ban_do()
        t = self.k.thong_tin(BD.cap_nhat_tren_kho(self.dia_ban))
        return BD.nap_cap_nhat_kho(self.b, t.id) if t is not None else {}

    def co_bao_cao(self):
        self.t = self.k.thong_tin(self.p_bao_cao)
        return self.t is not None

    def doc_bao_cao(self):
        from kho import dinh_danh as dd
        if self.t is None:
            self.co_bao_cao()
        if self.t is not None and self.t.kieu == dd.SHEET:
            raise ValueError(f'{self.p_bao_cao} trên kho đã bị chuyển thành Google Sheet — tải lại file mẫu .xlsx ở trang Báo cáo ngày')
        return self.k.doc_bytes(self.p_bao_cao)

    def chep_mau(self, mau):
        self.t = self.k.tai_len(Path(mau), self.p_bao_cao)
        self.vua_tao = True

    def ghi_bao_cao(self, nd, tom_tat):
        from kho import chuyen_doi
        # Chỉ ghi khi file trên kho còn đúng phiên bản đã đọc (co_bao_cao / doc_bao_cao): ai thay file (tải mẫu mới, máy khác) giữa lúc
        # đọc và ghi (hàng chục giây tính + LibreOffice) → KhoXungDot, không đè (rà soát T3-107). File lượt này vừa chép từ mẫu thì không
        # so: Drive tự tăng version vài giây sau khi tạo (kho.py)
        neu = None if self.vua_tao or self.t is None else self.t.phien_ban
        with tempfile.TemporaryDirectory(prefix='gtdd_bao_cao_ngay_') as d:
            f = Path(d) / config.BAO_CAO_NGAY_FILE           # tải từ file (không phải bytes) để Drive nhận đúng loại xlsx
            f.write_bytes(nd)
            self.t = self.k.tai_len(f, self.p_bao_cao, neu_phien_ban=neu)   # thay nội dung tại chỗ: giữ ID, quyền, lịch sử phiên bản
            chuyen_doi.day_bang(self.k, f, self.p_xem, sr=self.b.sr)
        self.k.ghi_bytes(self.p_tom_tat, json.dumps(tom_tat, ensure_ascii=False, indent=1).encode('utf-8'))

    def doc_tom_tat(self):
        """Như NguonMay.doc_tom_tat: None khi chưa có file trên kho; lỗi kho để nguyên (KhoLoi), file hỏng → ValueError."""
        t = self.k.thong_tin(self.p_tom_tat)
        if t is None:
            return None
        try:
            return json.loads(self.k.dr.doc_noi_dung(t.id))
        except ValueError as e:
            raise ValueError(f'không đọc được {TEN_TOM_TAT} trên kho ({type(e).__name__}: {e})') from e


# ---------------------------------------------------------------- tính và điền
def so_lieu_hien_tai(ng, wb=None):
    """Số liệu hôm nay của từng TDP có sheet trong file báo cáo (chưa ghi gì) → {'tdp': {tên sheet: {'tdp', 'phien', 'tong' (B4),
    'thu_thap', 'can_quy_chu', 'da_quy_chu'}}, 'bo_qua': [sheet chưa có Bước 1], 'canh_bao': [...]}. wb: workbook đã mở (khi điền)."""
    BD = _ban_do()
    if wb is None:
        wb = openpyxl.load_workbook(io.BytesIO(ng.doc_bao_cao()), read_only=True)
    khop, canh_bao = khop_sheet_tdp(wb.sheetnames)
    phien = ng.phien_buoc1()
    out = {'tdp': {}, 'bo_qua': [], 'canh_bao': canh_bao}
    cap_nhat = ng.doc_cap_nhat() if any(k in phien for k in khop) else {}
    moi_nk = ng.doc_nhat_ky() if any(k in phien for k in khop) else None     # chế độ máy: quy chủ ghi thẳng file phân loại
    for k, ten in khop.items():
        if k not in phien:
            out['bo_qua'].append(ten)
            continue
        tdp, ma, _, nguon = phien[k]
        nd = ng.doc_gd1(nguon)
        tt = dem_thu_thap(io.BytesIO(nd))
        gd1 = BD.nap_gd1(io.BytesIO(nd))
        if moi_nk is not None:                   # phủ ô quy chủ chưa kịp ghi vào file phân loại (như trang Bản đồ)
            gd1 = BD.phu_nhat_ky({m: dict(r, TDP=tdp) for m, r in gd1.items()}, moi_nk)
        if tt is None:
            canh_bao.append(f'{ten}: phiên {ma} không có sheet {SHEET_TONG_HOP} — đếm theo các sheet phân loại')
            tt = len(gd1)
        tong = wb[ten]['B4'].value
        out['tdp'][ten] = {'tdp': tdp, 'phien': ma, 'tong': int(tong) if isinstance(tong, (int, float)) else None,
                           **so_lieu_tdp(gd1, cap_nhat, tt, None if moi_nk is None else
                                         {m for m, d in moi_nk.items() if 'Tên chủ' in d})}
    for k, (tdp, ma, _, _) in phien.items():
        if k not in khop:
            canh_bao.append(f'phiên {ma} (TDP "{tdp}") không có sheet trong mẫu')
    return out


def kiem_tinh_lai(nd, kq):
    """Tính thử công thức bằng LibreOffice trên bản sao (không thay file báo cáo) → {'engine', 'loi', 'tong': {TDP: {...}}};
    máy không có LibreOffice → engine None."""
    if not config.find_libreoffice():
        return {'engine': None, 'loi': [], 'tong': {}}
    with tempfile.TemporaryDirectory(prefix='gtdd_bao_cao_ngay_') as d:
        src = Path(d) / 'kiem.xlsx'
        src.write_bytes(nd)
        wb = openpyxl.load_workbook(excel_io.convert_with_libreoffice(src, Path(d) / 'ra'), data_only=True)
    loi, tong = [], {}

    def _loi(v):
        return isinstance(v, str) and v.startswith('#')
    for ten, r in kq['tdp'].items():
        for c in COT_CONG_THUC:
            v = wb[ten].cell(r['dong'], c).value
            if _loi(v):
                loi.append(f'{ten}!{get_column_letter(c)}{r["dong"]} = {v}')
    ten_tong = next((s for s in wb.sheetnames if config.chuan_tdp(s) == config.chuan_tdp(SHEET_TONG)), None)
    if ten_tong:
        for row in wb[ten_tong].iter_rows(min_row=7, max_row=25, values_only=True):
            if row[1] in (None, ''):
                continue
            tong[config.nfc(row[1])] = {'tong': row[2], 'thu_thap': row[3], 'can_quy_chu': row[4], 'da_quy_chu': row[5], 'con': row[7]}
            loi += [f'{SHEET_TONG} "{row[1]}": {v}' for v in row[2:10] if _loi(v)]
    return {'engine': 'libreoffice', 'loi': loi, 'tong': tong}


def chay(ng, ngay=None, mau=None, tinh_lai=True, email=''):
    """Một lượt cho một địa bàn: chép mẫu nếu cần → tính số liệu → điền → ghi file (+ bản xem, json) → tính thử. → (mã thoát, kết quả)."""
    ngay = ngay or date.today()
    if not ng.co_bao_cao():
        if not mau:
            print(f'{ERR} Chưa có file báo cáo ngày ({ng.mo_ta()}) — tải mẫu lên ở trang Báo cáo ngày hoặc chạy với --mau <file.xlsx>')
            return 1, None
        ng.chep_mau(mau)
        print(f'{OK} Đã chép mẫu {Path(mau).name} → {ng.mo_ta()}')
    wb = openpyxl.load_workbook(io.BytesIO(ng.doc_bao_cao()))
    sl = so_lieu_hien_tai(ng, wb)
    if not sl['tdp']:
        print(f'{ERR} Không TDP nào trong mẫu có kết quả Bước 1 (sheet: {", ".join(sl["bo_qua"][:5])}{"…" if len(sl["bo_qua"]) > 5 else ""})')
        for c in sl['canh_bao']:
            print(f'{WARN} {c}')
        return 1, None
    kq = dien_bao_cao(wb, ngay, sl['tdp'])
    kq['bo_qua'], kq['canh_bao'] = sl['bo_qua'], sl['canh_bao'] + kq['canh_bao']
    buf = io.BytesIO()
    wb.save(buf)
    nd = buf.getvalue()
    kiem = None
    if tinh_lai:
        try:
            kiem = kiem_tinh_lai(nd, kq)
        except RuntimeError as e:
            kiem = {'engine': None, 'loi': [str(e)], 'tong': {}}
    kq['tinh_lai'] = kiem
    tom_tat = {'phien_ban': 1, 'luc': datetime.now().isoformat(timespec='seconds'), 'may': ten_may(), 'email': email, **kq}
    ng.ghi_bao_cao(nd, tom_tat)
    for ten, r in kq['tdp'].items():
        t, l = r['tang'], r['luy_ke']
        print(f'{OK} {ten} (phiên {r["phien"]}) dòng {r["dong"]}{" mới" if r["them_dong"] else ""}: '
              f'thu thập {t["thu_thap"]:+d}, cần quy chủ {t["can_quy_chu"]:+d}, đã quy chủ {t["da_quy_chu"]:+d} '
              f'— lũy kế {l["thu_thap"]} / {l["can_quy_chu"]} / {l["da_quy_chu"]}')
    if kq['bo_qua']:
        print(f'   Chưa có Bước 1, giữ nguyên: {", ".join(kq["bo_qua"])}')
    for c in kq['canh_bao']:
        print(f'{WARN} {c}')
    print(f'{OK} Đã ghi {ng.mo_ta()} (ngày {ngay:%d/%m/%Y})')
    ma = 0
    if kiem is not None:
        if kiem['engine'] is None:
            print(f'{WARN} Không tính thử công thức: ' + (kiem['loi'][0] if kiem['loi'] else 'máy không có LibreOffice (Excel tự tính khi mở)'))
        elif kiem['loi']:
            ma = 1
            print(f'{ERR} Công thức lỗi sau khi điền: {"; ".join(kiem["loi"][:5])}')
        else:
            print(f'{OK} Công thức tính được (LibreOffice). {SHEET_TONG}:')
            for tdp, s in kiem['tong'].items():
                if tdp in kq['tdp']:
                    print(f'   {tdp}: tổng {s["tong"]}, đã thu thập {s["thu_thap"]}, cần quy chủ {s["can_quy_chu"]}, đã quy chủ {s["da_quy_chu"]}, còn {s["con"]}')
    return ma, kq


# ---------------------------------------------------------------- lịch (Task Scheduler) và dòng lệnh
def lenh_lich(gio, vai):
    py = Path(sys.executable)
    exe = py.with_name('pythonw.exe') if py.with_name('pythonw.exe').exists() else py   # pythonw: không bật cửa sổ đen
    tr = f'"{exe}" -X utf8 "{Path(__file__).resolve()}" --lich --vai {vai}'
    if len(tr) > 261:
        raise ValueError(f'Lệnh lịch dài {len(tr)} ký tự, Task Scheduler chỉ nhận 261 — chuyển dự án vào thư mục có đường dẫn ngắn hơn')
    return ['schtasks', '/Create', '/F', '/SC', 'HOURLY', '/MO', str(gio), '/TN', TEN_LICH, '/TR', tr]


def _schtasks(lenh, chay_lenh):
    r = chay_lenh(lenh, capture_output=True, text=True, errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def _mo_kho(a, kho, bang):
    if kho is not None:
        return kho, bang
    try:
        return mo_kho_bang(a.vai, TEN_KHOA)
    except KhoLoi as e:
        raise SystemExit(f'{ERR} Kho Drive: {e}') from None


def _chay_kho(k, b, dia_ban, a, lich=False):
    """Một địa bàn trên kho dưới khóa <địa bàn>:bao_cao_ngay. → mã thoát."""
    from kho import khoa, so_huu
    from kho.loi import KhoDangGiu
    try:
        with khoa.GiuKhoa(k, f'{dia_ban}:{TEN_KHOA}'):
            ma, _ = chay(NguonKho(k, b, dia_ban), mau=a.mau, tinh_lai=not a.khong_tinh_lai, email=k.ai.email)
        so_huu.de_nghi_cua_toi(k)                         # file / Sheet vừa tạo về tài khoản kho (chạy bằng Gmail cá nhân)
        return ma
    except KhoDangGiu as e:
        print(f'{WARN} {dia_ban}: {e}' + (' — bỏ qua lượt này' if lich else ''))
        return 1
    except (KhoLoi, ValueError) as e:
        print(f'{ERR} {dia_ban}: {e}')
        return 1


def _chay_may(dia_ban, a):
    try:
        ma, _ = chay(NguonMay(dia_ban), mau=a.mau, tinh_lai=not a.khong_tinh_lai, email=os.environ.get('GTDD_NGUOI', ''))
        return ma
    except PermissionError:
        print(f'{ERR} {dia_ban}: không ghi được file báo cáo — đang mở trong Excel? Đóng rồi chạy lại')
        return 1
    except OSError as e:
        print(f'{ERR} {dia_ban}: không ghi được file báo cáo ({e}) — chạy lại')
        return 1
    except ValueError as e:
        print(f'{ERR} {dia_ban}: {e}')
        return 1


def _lich(a, kho, bang):
    """Một lượt mọi địa bàn (lịch 2 giờ/lần): địa bàn chưa có file báo cáo thì bỏ qua."""
    ma = 0
    if che_do() == 'drive':
        k, b = _mo_kho(a, kho, bang)
        for db in [t.duong_dan for t in k.liet_ke_dia_ban()]:
            if k.thong_tin(f'{db}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}') is None:
                print(f'{WARN} {db}: chưa có file báo cáo ngày — bỏ qua')
                continue
            ma = _chay_kho(k, b, db, a, lich=True) or ma
        return ma
    for db in config.liet_ke_dia_ban(config.DATA_ROOT):
        if not NguonMay(db).co_bao_cao():
            print(f'{WARN} {db}: chưa có file báo cáo ngày — bỏ qua')
            continue
        ma = _chay_may(db, a) or ma
    return ma


def main(argv=None, kho=None, bang=None, chay_lenh=subprocess.run):
    p = argparse.ArgumentParser(description='Báo cáo ngày cho phường: điền số liệu hôm nay của từng tổ dân phố vào file mẫu Excel')
    config.them_tham_so_dia_ban(p)
    p.add_argument('--mau', metavar='FILE.xlsx', help='lần đầu: chép file mẫu BÁO CÁO HẰNG NGÀY vào chỗ làm việc khi chưa có file báo cáo')
    p.add_argument('--vai', choices=('nguoi', 'kho'), default='nguoi',
                   help='chế độ kho: đăng nhập dùng (nguoi = Gmail của bạn, mặc định; kho = tài khoản kho ở máy quản trị, file thuộc kho ngay)')
    p.add_argument('--khong-tinh-lai', action='store_true', help='không tính thử công thức bằng LibreOffice sau khi ghi')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--lich', action='store_true', help='một lượt mọi địa bàn, ghi log data/_he_thong/bao_cao_ngay/<ngày>.log (lịch gọi)')
    g.add_argument('--cai-lich', action='store_true', help='đăng ký Task Scheduler chạy --lich định kỳ (máy quản trị)')
    g.add_argument('--go-lich', action='store_true', help='gỡ lịch đã đăng ký')
    p.add_argument('--gio', type=int, default=2, help='với --cai-lich: mấy giờ một lượt (mặc định 2)')
    a = p.parse_args(argv)
    if a.cai_lich or a.go_lich:
        try:
            lenh = lenh_lich(a.gio, a.vai) if a.cai_lich else ['schtasks', '/Delete', '/F', '/TN', TEN_LICH]
        except ValueError as e:
            print(f'{ERR} {e}')
            return 1
        ma, ra = _schtasks(lenh, chay_lenh)
        if ma:
            print(f'{ERR} schtasks lỗi (mã {ma}): {ra.strip()}')
            return 1
        print(f'{OK} ' + (f'Đã đặt lịch "{TEN_LICH}" mỗi {a.gio} giờ (Task Scheduler, tài khoản Windows đang đăng nhập, --vai {a.vai})'
                          if a.cai_lich else f'Đã gỡ lịch "{TEN_LICH}"'))
        return 0
    if a.lich:
        thu_muc = Path(config.HE_THONG_DIR) / 'bao_cao_ngay'
        thu_muc.mkdir(parents=True, exist_ok=True)
        with open(thu_muc / f'{datetime.now():%Y-%m-%d}.log', 'a', encoding='utf-8') as f, \
                contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            print(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}')
            return _lich(a, kho, bang)
    if che_do() == 'drive':                               # đọc thẳng trên kho, không qua bộ chạy (config không đặt địa bàn ở chế độ này)
        k, b = _mo_kho(a, kho, bang)
        dia_ban = a.dia_ban or config.chon_dia_ban(config.DATA_ROOT)
        if not dia_ban:
            print(f'{ERR} Chưa chọn địa bàn: thêm --dia-ban <tinh>/<phuong> hoặc chọn ở thanh bên giao diện')
            return 1
        return _chay_kho(k, b, dia_ban, a)
    config.ap_dung_dia_ban(a)
    return _chay_may(config.DIA_BAN, a)


if __name__ == '__main__':
    sys.exit(main())
