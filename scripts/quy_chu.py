"""
Quy chủ trên trang Bản đồ (chế độ máy) ghi thẳng vào file phân loại Bước 1 — PHAN_LOAI_DAT.xlsx của phiên Bước 1 mới nhất của tổ dân
phố — kèm nhật ký (người dùng chốt 05/11/2026; trước đó ghi riêng vào ban_do/CAP_NHAT_THUA.xlsx).

- Mỗi ô sửa trên thẻ thửa (cột Tên chủ, Ghi chú) ghi NGAY một dòng vào ban_do/nhat_ky_quy_chu.xlsx (ghi_nhat_ky): Thời điểm, Máy,
  TDP, Phiên, Sheet, Mã tờ-thửa, Cột, Cũ, Mới — biết sửa gì, ở đâu, ai (máy) sửa, lúc nào.
- File phân loại được cập nhật ở NỀN (xep_ghi → luồng _chay → ap_dung): giá trị MỚI NHẤT của từng (Mã tờ-thửa, Cột) trong nhật ký
  (theo cột Thời điểm, không theo thứ tự dòng — 12/11/2026; nhật ký chép vào ban_do/sao_luu/ trước lần ghi đầu mỗi ngày)
  ghi vào mọi sheet có thửa đó (sheet của thửa + TỔNG HỢP; dòng giữ nguyên sheet, người dùng chọn 05/11/2026). Ghi đè chứ không cộng
  dồn nên gọi lại bao nhiêu lần cũng vậy. Ghi lại cả file mất ~15 giây với Cẩm Lý (3,9 MB, ~50.000 dòng) nên gom các thửa chờ vào một
  lần ghi; file đang mở trong Excel thì giữ lại, thử lại sau.
- Chạy lại Bước 1 (dựng lại file từ Excel TDP) gọi ap_dung ngay sau khi ghi file → tên đã quy chủ trên bản đồ không mất.
- Lưu đơn ở trang Nhập đơn đăng ký (12/11/2026, ui/core/don_chu.py) ghi cùng nhật ký này với Cột "Thông tin chủ": thửa ở sheet cần quy chủ
  chưa điền Thông tin chủ nhận họ tên trên đơn — cùng đường ghi nền, cùng được áp lại khi chạy lại Bước 1.
- Thửa KHÔNG có trong danh sách phân loại (18/11/2026, người dùng: "cũng cho quy chủ (để dễ nhận diện tên) chứ không thay đổi gì ở danh
  sách của chúng ta"): tên gõ trên bản đồ ghi vào nhật ký với cột Sheet = NGOAI_DS, chỉ để nhận diện (nhãn, tooltip, tìm theo tên).
  moi_nhat bỏ các dòng này — không áp vào file phân loại, không vào Tiến độ / Báo cáo ngày / Cần quy chủ; ngoai_danh_sach đọc riêng.
"""

import os
import platform
import shutil
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException

import config
import loi_rust

SHEET = 'NHAT KY'
COT = ['Thời điểm', 'Máy', 'TDP', 'Phiên', 'Sheet', 'Mã tờ-thửa', 'Cột', 'Cũ', 'Mới']
COT_SUA = ('Tên chủ', 'Ghi chú', 'Thông tin chủ')   # cột của file phân loại ghi qua nhật ký: hai cột đầu từ bản đồ, cột cuối từ Nhập đơn
COT_MA = 'Mã tờ-thửa'
NGOAI_DS = 'Ngoài danh sách phân loại'         # cột Sheet của dòng quy chủ thửa không có trong danh sách phân loại (chỉ để nhận diện)
CHO_GOM_GIAY = 2.0                             # chờ thêm sau ô sửa đầu để gom các ô sửa liền nhau vào một lần ghi file
THU_LAI_GIAY = 15.0                            # file phân loại đang mở trong Excel / vừa bị Bước 1 ghi lại → thử lại sau

_KHOA_NK = threading.Lock()                    # hai tab cùng ghi nhật ký: nạp-thêm-ghi lần lượt
_KHOA_FILE = threading.Lock()                  # luồng nền và Bước 1 trong cùng tiến trình không ghi file phân loại cùng lúc
_MOC = {}                                      # {file phân loại: (mtime trước các lần ap_dung liền nhau, mtime sau lần cuối)}


def moc_doc(path, mtime):
    """mtime dùng làm khóa nhớ khi trang đọc file phân loại: file vừa do ap_dung ghi (chỉ đổi Tên chủ / Ghi chú — trang đã phủ nhật ký
    lên dữ liệu đọc trước đó) → mtime trước các lần ghi đó, khỏi đọc lại cả file (~5 giây với Cẩm Lý) sau mỗi lần quy chủ."""
    m = _MOC.get(str(path))
    return m[0] if m and m[1] == mtime else mtime


def _chu(v):
    return '' if v is None else config.nfc(str(v)).strip()


def ten_may():
    """Như kho.ten_may (không nạp gói kho): GTDD_MAY, tên máy Windows, tên máy hệ điều hành."""
    return os.environ.get('GTDD_MAY') or os.environ.get('COMPUTERNAME') or platform.node() or 'may'


# ---------------------------------------------------------------- nhật ký
def _mo_nhat_ky(path, **kw):
    """openpyxl.load_workbook nhật ký; file hỏng / không phải Excel / thiếu sheet → ValueError nêu tên file và cách sửa."""
    try:
        wb = openpyxl.load_workbook(path, **kw)
    except (zipfile.BadZipFile, InvalidFileException, KeyError) as e:
        raise ValueError(f'{Path(path).name} hỏng hoặc không phải file Excel ({type(e).__name__}) — mở bản sao lưu, hoặc đổi tên '
                         f'file này để app tạo nhật ký mới') from e
    if SHEET not in wb.sheetnames:
        wb.close()
        raise ValueError(f'{Path(path).name} không có sheet "{SHEET}" (có: {", ".join(wb.sheetnames)}) — mở file trong Excel, đổi '
                         f'tên sheet về đúng "{SHEET}", lưu, đóng Excel rồi tải lại trang')
    return wb


def doc_nhat_ky(path):
    """→ danh sách dòng (dict chuỗi theo COT, đúng thứ tự ghi); file chưa có → []; file hỏng → ValueError."""
    path = Path(path)
    if not path.exists():
        return []
    wb = _mo_nhat_ky(path, read_only=True, data_only=True)
    try:
        hang = wb[SHEET].iter_rows(values_only=True)
        dau = [_chu(c) for c in next(hang, ())]
        return [{c: _chu(r[dau.index(c)]) if c in dau and dau.index(c) < len(r) else '' for c in COT}
                for r in hang if r and any(v not in (None, '') for v in r)]
    finally:
        wb.close()


def ghi_nhat_ky(path, dong):
    """Thêm các dòng (dict theo COT; thiếu Thời điểm / Máy thì tự điền) vào cuối nhật ký; chưa có file thì tạo. Ghi file tạm rồi đổi tên.
    PermissionError khi file nhật ký đang mở trong Excel; ValueError khi file hỏng."""
    path = Path(path)
    luc = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with _KHOA_NK:
        _ghi_nk(path, dong, luc, ten_may())


@loi_rust.chon_sua('ghi_nhat_ky_quy_chu')
def _ghi_nk(path, dong, luc, may):
    """Thân ghi_nhat_ky (trong khóa nhật ký): ô Thời điểm / Máy trống nhận `luc` / `may`."""
    if path.exists():
        wb = _mo_nhat_ky(path)
        ws = wb[SHEET]
        _sao_luu_dau_ngay(path)                    # nhật ký là nguồn duy nhất của tên chủ sửa trên Bản đồ (12/11/2026)
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = SHEET
        ws.append(COT)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill('solid', fgColor='DDEBF7')
        for chu_cot, rong in zip('ABCDEFGHI', (20, 12, 14, 18, 22, 12, 10, 30, 30)):
            ws.column_dimensions[chu_cot].width = rong
        ws.freeze_panes = 'A2'
    for d in dong:
        ws.append([_chu(d.get(c)) or (luc if c == 'Thời điểm' else may if c == 'Máy' else None) for c in COT])
        for c in ws[ws.max_row]:
            if isinstance(c.value, str) and c.value.startswith('='):
                c.data_type = 's'                  # ghi chú "=> ..." là chữ, không phải công thức
    path.parent.mkdir(parents=True, exist_ok=True)
    _luu_tam(wb, path)


def _theo_thoi_diem(nhat_ky):
    """Dòng nhật ký xếp theo cột Thời điểm (sắp ổn định: cùng thời điểm giữ thứ tự trong file). Dòng không đọc được thời điểm (trống,
    gõ tay) đi theo dòng đọc được đứng ngay trước nó — file chưa ai đụng thì vẫn đúng thứ tự ghi."""
    khoa, truoc = [], datetime.min
    for d in nhat_ky:
        try:
            truoc = datetime.fromisoformat(str(d.get('Thời điểm') or '')).replace(tzinfo=None)
        except ValueError:
            pass
        khoa.append(truoc)
    return [nhat_ky[i] for i in sorted(range(len(khoa)), key=khoa.__getitem__)]


def moi_nhat(nhat_ky, tdp=None):
    """{Mã tờ-thửa: {cột: giá trị mới nhất, 'Thời điểm': lúc sửa cuối, 'TDP': …, 'Phiên': …}} từ nhật ký. tdp (không None): chỉ dòng
    của TDP đó (so bằng config.chuan_tdp; dòng hay file chưa gắn TDP thì coi là khớp). "Mới nhất" theo cột Thời điểm, không theo thứ tự
    dòng (12/11/2026): mở nhật ký trong Excel, sắp xếp rồi lưu từng làm tên cũ bị áp trở lại. Thời điểm ghi tới giây — hai lần sửa cùng
    một ô trong một giây thì theo thứ tự dòng. Dòng của thửa ngoài danh sách phân loại (Sheet = NGOAI_DS) không tính — ngoai_danh_sach."""
    out = {}
    for d in _theo_thoi_diem(nhat_ky):
        ma, cot = d.get(COT_MA), d.get('Cột')
        if not ma or cot not in COT_SUA or d.get('Sheet') == NGOAI_DS:
            continue
        if tdp is not None and tdp and d.get('TDP') and config.chuan_tdp(d['TDP']) != config.chuan_tdp(tdp):
            continue
        r = out.setdefault(ma, {})
        r[cot] = d.get('Mới', '')
        r.update({'Thời điểm': d.get('Thời điểm', ''), 'TDP': d.get('TDP', ''), 'Phiên': d.get('Phiên', '')})
    return out


def ngoai_danh_sach(nhat_ky):
    """{Mã tờ-thửa: {cột: giá trị mới nhất, 'Thời điểm': lúc sửa cuối}} chỉ từ dòng của thửa ngoài danh sách phân loại (Sheet = NGOAI_DS):
    tên gõ trên bản đồ để nhận diện thửa, không thuộc danh sách phân loại (moi_nhat bỏ các dòng này)."""
    out = {}
    for d in _theo_thoi_diem(nhat_ky):
        ma, cot = d.get(COT_MA), d.get('Cột')
        if not ma or cot not in COT_SUA or d.get('Sheet') != NGOAI_DS:
            continue
        r = out.setdefault(ma, {})
        r[cot] = d.get('Mới', '')
        r['Thời điểm'] = d.get('Thời điểm', '')
    return out


# ---------------------------------------------------------------- áp vào file phân loại
def _luu_tam(wb, path, truoc_khi_thay=None):
    """Ghi wb ra file tạm cạnh path rồi os.replace. truoc_khi_thay(): gọi sau khi save xong, ngay trước khi đổi tên — ném lỗi thì không
    đè path; file tạm luôn được dọn."""
    fd, tam = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        wb.save(tam)
        if truoc_khi_thay:
            truoc_khi_thay()
        os.replace(tam, path)
    finally:
        if os.path.exists(tam):
            os.remove(tam)


def _sao_luu_dau_ngay(path):
    """Chép path vào <thư mục file>/sao_luu/<tên>_<ngày>.xlsx nếu hôm nay chưa có bản nào: bản trước lần ghi đầu tiên trong ngày."""
    sl = path.parent / 'sao_luu' / f'{path.stem}_{datetime.now():%Y%m%d}.xlsx'
    if not sl.exists():
        sl.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, sl)


def _dau_cot(ws):
    """(số dòng tiêu đề, {tên cột: chỉ số cột 1-based}) — tiêu đề là dòng có ô 'Mã tờ-thửa' trong 3 dòng đầu (file Bước 1: dòng 2)."""
    for i, hang in enumerate(ws.iter_rows(min_row=1, max_row=3, values_only=True), 1):
        ten = [_chu(v) for v in hang]
        if COT_MA in ten:
            return i, {t: j + 1 for j, t in enumerate(ten) if t}
    return None, {}


def ap_dung(path, nhat_ky_path, tdp=''):
    """Ghi giá trị mới nhất trong nhật ký (của tdp) vào file phân loại path: mọi sheet có cột 'Mã tờ-thửa' và cột cần sửa. Chỉ ghi
    file khi có ô đổi; bản sao lưu đầu tiên mỗi ngày vào <thư mục file>/sao_luu/. → {'o': số ô đã đổi, 'thua': số thửa có ô đổi,
    'thieu': [mã trong nhật ký không có trong file]}. RuntimeError khi file vừa bị ghi lại trong lúc đang áp (Bước 1 chạy lại) —
    không đè, gọi lại sau; PermissionError khi file đang mở trong Excel."""
    path = Path(path)
    can = moi_nhat(doc_nhat_ky(nhat_ky_path), tdp)
    if not can or not path.exists():
        return {'o': 0, 'thua': 0, 'thieu': []}
    with _KHOA_FILE:
        dau = path.stat()
        kq = _ap_file(path, can, (dau.st_mtime_ns, dau.st_size))
        if kq['o']:
            cu = _MOC.get(str(path))
            _MOC[str(path)] = (cu[0] if cu and cu[1] == dau.st_mtime else dau.st_mtime, path.stat().st_mtime)
    return kq


@loi_rust.chon_sua('ap_quy_chu')
def _ap_file(path, can, dau):
    """Thân ap_dung (trong khóa file): ghi `can` (moi_nhat) vào file phân loại. dau: (st_mtime_ns, st_size) lúc bắt đầu; file đổi trước
    khi thay → RuntimeError."""
    wb = openpyxl.load_workbook(path)
    co, doi, so_o = set(), set(), 0              # mã có trong file / mã có ô đổi / số ô đổi
    for ws in wb.worksheets:
        hang_dau, cot = _dau_cot(ws)
        if not hang_dau:
            continue
        for hang in ws.iter_rows(min_row=hang_dau + 1):
            ma = _chu(hang[cot[COT_MA] - 1].value) if cot[COT_MA] <= len(hang) else ''
            if ma not in can:
                continue
            co.add(ma)
            for c in COT_SUA:
                if c not in can[ma] or c not in cot or cot[c] > len(hang):
                    continue
                o, moi = hang[cot[c] - 1], can[ma][c]
                if _chu(o.value) != moi:
                    o.value = moi or None
                    if moi.startswith('='):
                        o.data_type = 's'
                    so_o += 1
                    doi.add(ma)
    kq = {'o': so_o, 'thua': len(doi), 'thieu': sorted(set(can) - co)}
    if so_o:
        def con_nguyen():
            # So dấu SAU khi save ra file tạm (save ~15 giây với Cẩm Lý), ngay trước os.replace — như 2_gcn_tracker.luu_so. Trước
            # 12/11/2026 so trước khi save: Bước 1 (tiến trình con) thay file đúng lúc đang save thì bản cũ đè lên kết quả Bước 1.
            sau = path.stat()
            if (sau.st_mtime_ns, sau.st_size) != dau:
                raise RuntimeError(f'{path.name} vừa được ghi lại trong lúc áp nhật ký — thử lại')
        con_nguyen()                               # đã đổi ngay từ lúc nạp: khỏi sao lưu, khỏi save
        _sao_luu_dau_ngay(path)
        _luu_tam(wb, path, con_nguyen)
    wb.close()
    return kq


# ---------------------------------------------------------------- ghi nền (trang Bản đồ)
_TT = {'cho': {}, 'dang': '', 'loi': '', 'xong_luc': '', 'xong': {}}   # cho: {đường dẫn file: (nhật ký, tdp)}
_SU_KIEN = threading.Event()
_LUONG = []


def xep_ghi(path, nhat_ky_path, tdp=''):
    """Đưa file phân loại vào hàng chờ ghi nền (luồng _chay gom các ô sửa liền nhau, ghi một lần)."""
    _TT['cho'][str(path)] = (str(nhat_ky_path), tdp)
    if not _LUONG or not _LUONG[0].is_alive():
        _LUONG[:] = [threading.Thread(target=_chay, name='gtdd-quy-chu', daemon=True)]
        _LUONG[0].start()
    _SU_KIEN.set()


def trang_thai():
    """{'cho': số file chờ ghi, 'dang': tên file đang ghi, 'loi': lỗi lần ghi gần nhất, 'xong_luc': giờ ghi xong gần nhất}."""
    return {'cho': len(_TT['cho']), 'dang': _TT['dang'], 'loi': _TT['loi'], 'xong_luc': _TT['xong_luc']}


def dung_ghi_nen(giay=30.0):
    """Bỏ các file đang chờ ghi nền và chờ lần ghi đang chạy (nếu có) xong, tối đa giay giây. Test gọi sau mỗi ca (tests/conftest.py) để
    việc nền của ca trước không chạy chồng sang ca sau (ca sau hay thay tạm shutil / os.replace / openpyxl toàn cục)."""
    _TT['cho'].clear()
    het = time.monotonic() + giay
    while _TT['dang'] and time.monotonic() < het:
        time.sleep(0.05)


def _chay():
    while True:
        _SU_KIEN.wait()
        time.sleep(CHO_GOM_GIAY)
        _SU_KIEN.clear()
        for path, (nk, tdp) in list(_TT['cho'].items()):
            _TT['dang'] = Path(path).name                  # đặt trước khi lấy khỏi hàng chờ: dung_ghi_nen không lọt khe
            if _TT['cho'].pop(path, None) is None:         # vừa bị dung_ghi_nen bỏ
                _TT['dang'] = ''
                continue
            try:
                _TT['xong'][path] = ap_dung(path, nk, tdp)
                _TT['loi'] = ''
                _TT['xong_luc'] = datetime.now().strftime('%H:%M:%S')
            except PermissionError:
                _TT['loi'] = f'{Path(path).name} đang mở trong Excel — đóng Excel, app tự ghi lại sau ít giây'
                _TT['cho'].setdefault(path, (nk, tdp))
            except (RuntimeError, OSError) as e:
                _TT['loi'] = f'Chưa ghi được vào {Path(path).name}: {e} — app tự thử lại'
                _TT['cho'].setdefault(path, (nk, tdp))
            except Exception as e:                     # lỗi khác (nhật ký / file phân loại hỏng → ValueError…): báo, ghi chi tiết, luồng
                # sống tiếp — trước 10/11/2026 luồng chết im, mọi ô sửa sau đó không bao giờ vào file. Không xếp lại (lỗi lặp lại mãi);
                # ô sửa kế tiếp xếp lại, ap_dung áp mọi giá trị mới nhất của nhật ký nên không mất gì.
                ly_do = str(e) if isinstance(e, ValueError) else 'lỗi không lường trước — chi tiết ở cửa sổ đen của chay_giao_dien.bat'
                _TT['loi'] = f'Chưa ghi được vào {Path(path).name}: {ly_do}. Sửa xong nguyên nhân, sửa lại một ô bất kỳ để ghi lại'
                print(f'[quy chủ ghi nền] lỗi khi ghi {path}:', file=sys.stderr)
                traceback.print_exc()
            finally:
                _TT['dang'] = ''
        if _TT['cho']:
            time.sleep(THU_LAI_GIAY)
            _SU_KIEN.set()
