"""Phần chung của hai trang Chạy bước Excel (luong_excel, url '/') và Chạy bước OCR (luong_ocr) — docs/chuyen-giao-dien/03-chay-buoc.md
(phần "# Bổ sung sau soát" có hiệu lực cao hơn thân). Router của hai trang: api/routers/luong_excel.py, api/routers/luong_ocr.py — mỗi
trang một tiền tố (/api/luong-excel, /api/luong-ocr), các tuyến chung dựng bằng gan_tuyen_chung(router, luong).

Nghiệp vụ vẫn ở ui/core (commands.build_argv, tien_trinh, paths, kho_ui) — ở đây chỉ phần trước đây nằm lẫn trong ui/trang/chay_buoc.py:
- dung_p(): tham số trình duyệt gửi (TÊN file, mã phiên, chế độ, tùy chọn) → dict `p` cho commands.build_argv. MỌI định danh đối chiếu
  danh sách máy chủ tự liệt kê (file Excel của dau_vao/excel/, phiên, bảng rà soát, thôn); máy chủ tự kẹp / bỏ cờ mà Streamlit chỉ chặn
  bằng ô bị ẩn (03 B.2–B.4: workers 1…số nhân, Kể cả hồ sơ đã làm chỉ chế độ máy, Ép chạy lại chỉ khi có kết quả để làm lại; Bước 5 trên
  kho không xuất kèm hồ sơ); lệnh Bước 1 vừa xong lấy từ runner (không nhận từ trình duyệt);
- kiem_lenh(): lỗi dựng lệnh + cảnh báo (không trả argv — giao diện không hiện lệnh);
- chay(): kiểm lại MỌI điều kiện lúc bấm (đang chạy việc → 423, lỗi dựng lệnh → 422, không gọi được model OCR → 422, chốt ghi đè Bước 1
  trên kho → 409) rồi dv.viec.chay(...) với đường dẫn kết quả giữ ở máy chủ (mọi tab thấy đúng kết quả — 03 câu hỏi 1, T21);
- ket_qua(): khung kết quả của việc gần nhất (đọc runner lúc gọi, không theo tab bấm).
Chế độ kho: lỗi đọc danh sách của kho_ui (@_an_toan nuốt vào một biến chung) được bắt lại theo từng yêu cầu và trả `loi_kho` — không
đổi thành câu "chưa có …" sai nguyên nhân (03 A.6, A.7, D.36).
"""

import os
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import quote

import config
import da_lam
from core import commands, paths, thong_bao, tien_trinh
from fastapi import Depends
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from api import dinh_danh
from api.dich_vu import DichVu, dich_vu
from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

LOAI = 'chay_buoc'                       # loại việc (JobService) của mọi bước chạy từ hai trang này
TRANG = {'excel': 'luong_excel', 'ocr': 'luong_ocr'}
GHI_DE_B1 = 'đã có kết quả Bước 1'
CHE_DO4 = {'moi': 'OCR mới', 'ddk': 'OCR đơn ĐKĐĐ (chưa có GCN)', 'tao_lai': 'Chỉ tạo lại bảng rà soát'}
XUAT_HO_SO5 = {'khong': None, 'theo-ho-so': 'theo-ho-so', 'chung': 'chung'}


class ThamSo(BaseModel):
    """Lựa chọn trên trang (03 mục 4.1). Tên file / phiên / bảng là TÊN — máy chủ quy ra đường dẫn (03 câu hỏi 11)."""
    model_config = ConfigDict(extra='forbid')
    phien: str | None = None                  # Excel: mã phiên đang làm (đã có, hoặc mã mới khi chọn ＋ Phiên mới…)
    moi: str | None = None                    # Bước 0/1: tên file trong dau_vao/excel/
    cu: str | None = None
    da_xu_ly: str | None = None
    da_xu_ly_sheet: str = 'BIEU 01'
    tdp: str | None = None                    # Bước 1: Tổ dân phố của phiên (chọn hoặc gõ tay)
    che_do1: Literal['moi', 'theo_thon', 'theo_thon_cu'] = 'moi'   # Bước 1: Phân loại | Tách theo thôn | Tách theo thôn cũ (từ kết quả đã có của phiên)
    loc_chu1: Literal['tat_ca', 'co_chu', 'can_quy_chu'] = 'tat_ca'   # Bước 1, hai chế độ tách: Tất cả | Đã có chủ | Cần quy chủ
    phien_buoc1: str | None = None            # Bước 2: Kết quả Bước 1 làm đầu vào
    che_do4: Literal['moi', 'ddk', 'tao_lai'] = 'moi'
    workers: int | None = None
    sap_xep: bool = True
    engine: str = 'llm'
    ghi_de: bool = False
    ke_ca_da_lam: bool = False
    ocr_lai: list[str] | None = None          # Bước 4 OCR mới: mã hồ sơ chọn OCR lại (Tùy chọn, 14/11/2026)
    phien_tao_lai: str | None = None          # Bước 4 Chỉ tạo lại bảng rà soát
    phien5: str | None = None                 # Bước 5 một phiên
    ra_soat: str | None = None                # Bước 5: tên bảng rà soát của phiên
    thon5: list[str] | None = None            # Bước 5 "(cả xã)": thôn đưa vào báo cáo gom
    kem_ddk5: bool = False                    # Bước 5 "(cả xã)": gom kèm phiên đơn ĐKĐĐ ddk_<thôn> của các thôn chọn (14/11/2026)
    tach_chua_dat: bool = False
    xuat_ho_so: Literal['khong', 'theo-ho-so', 'chung'] = 'khong'
    pham_vi5: Literal['chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao'] = 'chua-ban-giao'   # Bước 5: sổ bàn giao (14/11/2026)
    thong_bao5: bool = False                  # Bước 5: kèm Thông báo kết quả đăng ký đất đai của hồ sơ đơn ĐKĐĐ (16/11/2026)
    tb_so5: int | None = Field(None, ge=1, le=999_999)      # số thông báo bắt đầu (None = tiếp sau số đã cấp)
    tb_ngay5: str | None = Field(None, max_length=10)       # ngày ký thông báo yyyy-mm-dd (None = hôm nay)


class YeuCau(BaseModel):
    model_config = ConfigDict(extra='forbid')
    buoc: int
    tham_so: ThamSo = ThamSo()
    da_thay_ghi_de: str | None = None         # Bước 1 trên kho: mã phiên mà lần kiểm lệnh trước đã hiện cảnh báo ghi đè (03 D.15)


# ------------------------------------------------------------------------------------------------ đọc chung
class LoiKho:
    """Bắt lỗi kho của các lần đọc danh sách trong một yêu cầu (kho_ui._an_toan ghi câu vào biến chung rồi trả mặc định)."""

    def __init__(self, nc):
        self.tren = nc.tren_kho
        self.cau = ''
        if self.tren:
            from core import kho_ui
            kho_ui.xoa_loi()

    def lay(self):
        if self.tren and not self.cau:
            from core import kho_ui
            self.cau = kho_ui.loi_gan_nhat()
        return self.cau


def lam_moi_kho(nc, dv):
    """Chế độ kho: việc vừa xong → bỏ đúng phần nhớ kho việc đó đổi, một lần cho cả tiến trình, TRƯỚC mọi lần đọc danh sách (03 D.26)."""
    if nc.tren_kho:
        from core import kho_ui
        kho_ui.lam_moi_sau_viec(dv.viec.runner)


def so_nhan():
    return max(1, os.cpu_count() or 1)


def kep_workers(w):
    """Hồ sơ xử lý song song: không gửi → số nhân CPU của máy chủ; gửi → kẹp 1…số nhân (03 B.2, D.32; máy 1 nhân → 1)."""
    return so_nhan() if w is None else min(max(1, int(w)), so_nhan())


def trang_thai_buoc(tt):
    """Trạng thái một bước ('xong' | 'dang' | 'chua' | 'cu' | None) → {trang_thai, mau, bieu_tuong, chu} (tien_trinh.TRANG_THAI_BUOC)."""
    mau, bt, chu = tien_trinh.TRANG_THAI_BUOC.get(tt, tien_trinh.TRANG_THAI_BUOC[None])
    return {'trang_thai': tt, 'mau': mau, 'bieu_tuong': bt, 'chu': chu}


def ds_buoc(luong, trang_thai):
    return [{'so': s, 'ten': tien_trinh.TEN_BUOC[s], 'nhan': commands.nhan_buoc(s, luong), **trang_thai_buoc(trang_thai.get(s))}
            for s in commands.buoc_cua(luong)]


def buoc_da_co(ma, luong):
    """Số các bước của luồng đã có kết quả (xong / dở dang) ở phiên `ma` — nhãn mục các ô chọn phiên "<mã> · TDP … · đã có B1, B2"
    (12/11/2026: trước chỉ hiện mã trần, phải chọn từng mục mới biết phiên nào). Cùng cách xét với dòng "Đã có: Bước …" của phiên."""
    tt = tien_trinh.trang_thai_dot(ma)
    return [s for s in commands.LUONG[luong]['buoc'] if s != 0 and tt.get(s) in ('xong', 'dang', 'cu')]


def don_vi_ocr():
    """(tên đơn vị OCR, câu lỗi | '') của thôn / TDP đang chọn (03 mục 3.1 trang OCR)."""
    dv = config.ten_don_vi(paths.don_vi_ocr())
    return dv, config.loi_don_vi(dv) or loi_gach_dau(dv, 'Tên đơn vị OCR')


def ca_xa():
    return bool(paths.list_thon()) and not paths.tdp_hien()


def ten_excel(raw):
    """[{ten, ten_hien}] của ô chọn file (ui/trang/chay_buoc._ten_hien: chỉ tên; trùng tên thì kèm thư mục cha)."""
    out = []
    for f in raw:
        f = Path(f)
        ten = f.name + ('/' if paths.la_thu_muc(f) else '')
        if sum(1 for x in raw if Path(x).name == f.name) > 1:
            ten = f'{f.parent.name}/{ten}'
        out.append({'ten': f.name, 'ten_hien': ten})
    return out


def _tep(ten, raw, truong):
    """Tên file trình duyệt gửi → đường dẫn trong list_raw_excel() (03 D.1); rỗng → None."""
    if not ten:
        return None
    ten = dinh_danh.ten_an_toan(ten, truong)
    for f in raw:
        if dinh_danh.nfc(Path(f).name) == ten:
            return str(f)
    raise dinh_danh.sai(truong, f'Không có file {ten} trong dau_vao/excel/ — tải lại trang rồi chọn lại.')


def quy_tdp(go):
    """Tên TDP gõ tay: NFC, gộp khoảng trắng; trùng TDP đã có (khác hoa / thường, cách gõ dấu) → đúng tên đã có (03 D.18)."""
    go = ' '.join(dinh_danh.nfc(go).split())
    if not go:
        return ''
    loi = config.loi_don_vi(go) or loi_gach_dau(go, 'Tên tổ dân phố')
    if loi:
        raise dinh_danh.sai('tdp', loi.replace('đơn vị OCR', 'tổ dân phố'))
    return next((t for t in paths.list_tdp() if config.chuan_tdp(t) == config.chuan_tdp(go)), go)


def goi_y_tdp(tep):
    """Ô Tổ dân phố của phiên (03 mục 3.5): gợi ý từ tên File TDP mới; có gợi ý → [TDP đã có trùng gợi ý hoặc chính gợi ý] + TDP khác;
    không → mặc định Khác… (gõ tay, không tự gán TDP của phiên khác)."""
    goi_y = config.tdp_tu_ten_file(tep) if tep else ''
    tdp_ds = list(paths.list_tdp())
    trung = next((t for t in tdp_ds if config.chuan_tdp(t) == config.chuan_tdp(goi_y)), '') if goi_y else ''
    lua_chon = ([trung or goi_y] if goi_y else []) + [t for t in tdp_ds if t != trung]
    return {'goi_y': goi_y, 'lua_chon': lua_chon, 'mac_dinh': (trung or goi_y) if goi_y else ''}


def lenh_buoc1_vua_xong(dv):
    """argv của Bước 1 vừa xong mã 0 trong runner (mọi tab) — build_argv chỉ bỏ cảnh báo ghi đè khi lệnh sắp chạy trùng hẳn (03 D.14)."""
    s = dv.viec.runner.status()
    if dv.viec.dang_chay() or s['returncode'] != 0 or commands.viec_thuoc(s) != ('excel', 1):
        return None
    return [str(a) for a in s.get('argv') or []]


def loi_gach_dau(gia_tri, ten):
    """Giá trị đi vào argv sau một cờ (--dot, --tdp, --da-xu-ly-sheet, --don-vi) mà bắt đầu bằng '-' thì argparse hiểu là cờ khác và dừng
    với câu tiếng Anh (soát PR #145) → câu lỗi ('' nếu dùng được)."""
    return f'{ten} không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu.' if str(gia_tri).startswith('-') else ''


def phien_excel(ma):
    """Mã phiên Excel (đã có hoặc mới) qua config.loi_ma_phien (03 D.16) và không bắt đầu bằng '-' → NFC."""
    ma = dinh_danh.ma_phien(ma or '', truong='phien')
    if loi := loi_gach_dau(ma, 'Mã phiên'):
        raise dinh_danh.sai('phien', loi)
    return ma


def tinh_trang_dv(don_vi, loi_kho):
    """paths.tinh_trang_don_vi; trên kho lỗi → None và câu lỗi vào loi_kho (03 A.7)."""
    tt = paths.tinh_trang_don_vi(don_vi)
    loi_kho.lay()
    return tt


def co_the_ep4(tt_dv, dots, ma_dot):
    return bool(tt_dv and (tt_dv['da_ocr'] or (dots.get(ma_dot) or {}).get('ocr')))


def ho_so_ocr_lai_duoc(tt_dv, ma_dot):
    """Hồ sơ của nguồn chọn OCR lại được (Bước 4 --ocr-lai, 14/11/2026): đã có kết quả ở CHÍNH phiên ma_dot, không thuộc "chưa OCR xong"
    (những hồ sơ đó OCR mới đã tự OCR lại)."""
    cx = tt_dv.get('chua_xong') or {}
    return [m for m, ps in (tt_dv.get('da_ocr') or {}).items() if ma_dot in ps and m not in cx]


def ds_da_lam(nc):
    """(DaLam | None, câu cảnh báo) — chỉ chế độ máy; kho không đọc danh sách này (03 D.33)."""
    return (None, '') if nc.tren_kho else da_lam.hay_none()


def dung_p(luong, buoc, ts, nc, dv):
    """Tham số trình duyệt → p cho commands.build_argv; định danh sai → 422 (LoiApi). Không đọc / ghi gì ngoài liệt kê."""
    if buoc not in commands.buoc_cua(luong):
        raise dinh_danh.sai('buoc', f'Bước {buoc} không thuộc trang {commands.LUONG[luong]["trang"]}.')
    p = {}
    if luong == 'excel':
        ma = phien_excel(ts.phien)
        if buoc == 1 and ts.che_do1 != 'moi':             # không đọc Excel nguồn / TDP: chỉ kết quả Bước 1 đã có của phiên
            return {'run_id': ma, 'tach_' + ts.che_do1: True, 'loc_chu': ts.loc_chu1}
        if buoc in (0, 1):
            raw = paths.list_raw_excel()
            p['moi'] = _tep(ts.moi, raw, 'moi')
            p['cu'] = _tep(ts.cu, raw, 'cu')
            p['da_xu_ly'] = _tep(ts.da_xu_ly, raw, 'da_xu_ly')
            sheet = dinh_danh.nfc(ts.da_xu_ly_sheet) or 'BIEU 01'
            if len(sheet) > 100 or any(ord(c) < 32 for c in sheet):
                raise dinh_danh.sai('da_xu_ly_sheet', 'Tên sheet không hợp lệ.')
            if loi := loi_gach_dau(sheet, 'Tên sheet'):
                raise dinh_danh.sai('da_xu_ly_sheet', loi)
            p['da_xu_ly_sheet'] = sheet if p['da_xu_ly'] else 'BIEU 01'
        if buoc == 0:
            p['dot'], p['luong'] = ma, 'excel'
        elif buoc == 1:
            p['run_id'] = ma
            p['lenh_vua_xong'] = lenh_buoc1_vua_xong(dv)
            p['tdp'] = quy_tdp(ts.tdp or '')
        elif buoc == 2:
            p['run_id'] = dinh_danh.trong_danh_sach(ts.phien_buoc1, paths.list_runs(), 'phien_buoc1') if ts.phien_buoc1 else None
        return p
    don_vi, loi = don_vi_ocr()
    if loi:
        raise LoiApi(422, 'don_vi_sai', loi + ' — chọn thôn / TDP khác ở ô Địa bàn làm việc đầu trang', truong='don_vi')
    xa = ca_xa()
    ma_dot = config.phien_ocr_cua(don_vi)
    dots = dict(paths.list_dot())
    if buoc == 4 and ts.che_do4 == 'moi' and not xa:
        tt_dv = paths.tinh_trang_don_vi(don_vi)
        p['don_vi'], p['batch_id'] = don_vi, ma_dot
        p['workers'] = kep_workers(ts.workers)          # 03 B.2 / D.32
        p['sap_xep'] = bool(ts.sap_xep)
        if ts.engine not in ('llm', 'tesseract'):
            raise dinh_danh.sai('engine', 'Engine chỉ là llm hoặc tesseract.')
        p['engine'] = ts.engine                                                  # tesseract khi đang tắt: build_argv từ chối (D.34)
        if ts.ghi_de and co_the_ep4(tt_dv, dots, ma_dot):                       # 03 B.4 / D.13
            p['ghi_de'] = True
        dl, _ = ds_da_lam(nc)
        if ts.ke_ca_da_lam and dl is not None:                                   # 03 B.3 / D.33
            p['ke_ca_da_lam'] = True
        if ts.ocr_lai and not p.get('ghi_de'):                                   # OCR lại hồ sơ chọn (14/11/2026)
            duoc = ho_so_ocr_lai_duoc(tt_dv or {}, ma_dot)
            p['ocr_lai'] = list(dict.fromkeys([dinh_danh.trong_danh_sach(m, duoc, 'ocr_lai', khoa=config.khoa_ma_ho_so)
                                               for m in ts.ocr_lai[:500]]))
    elif buoc == 4 and ts.che_do4 == 'ddk' and not xa:
        ma_ddk = config.phien_ddk_cua(don_vi)
        p['don_vi'], p['batch_id'], p['loai'], p['engine'] = don_vi, ma_ddk, 'ddk', 'llm'
        tt_dk = paths.tinh_trang_ddk(don_vi)
        if ts.ghi_de and tt_dk is not None and (tt_dk['da_ocr'] or (dots.get(ma_ddk) or {}).get('ocr')):
            p['ghi_de'] = True
    elif buoc == 4 and ts.che_do4 == 'tao_lai':
        co = [b for b, _ in paths.list_batches()]
        p['batch_id'] = dinh_danh.trong_danh_sach(ts.phien_tao_lai, co, 'phien_tao_lai') if ts.phien_tao_lai else None
        p['chi_tao_ra_soat'] = True
    elif buoc == 5:
        done = [b for b, ok in paths.list_batches() if ok]
        if xa:
            xong = [t for t in paths.list_thon() if config.phien_ocr_cua(t) in done]
            chon = xong if ts.thon5 is None else [dinh_danh.trong_danh_sach(t, xong, 'thon5', khoa=config.chuan_tdp) for t in ts.thon5]
            p['batch_ids'] = [config.phien_ocr_cua(t) for t in chon]
            if ts.kem_ddk5:                                                      # đơn ĐKĐĐ của các thôn chọn, phiên đã xong
                p['batch_ids'] += [config.phien_ddk_cua(t) for t in chon if config.phien_ddk_cua(t) in done]
        else:
            p['batch_id'] = dinh_danh.trong_danh_sach(ts.phien5, done, 'phien5') if ts.phien5 else None
            if p['batch_id']:
                bang = paths.list_ra_soat(p['batch_id'])
                if ts.ra_soat:
                    ten = dinh_danh.ten_an_toan(ts.ra_soat, 'ra_soat')
                    p['ra_soat'] = str(next((b for b in bang if dinh_danh.nfc(Path(b).name) == ten), None)
                                       or _khong_co_bang(ten))
                elif bang:
                    p['ra_soat'] = str(bang[0])
        p['tach_chua_dat'] = bool(ts.tach_chua_dat)
        p['xuat_ho_so'] = None if nc.tren_kho else XUAT_HO_SO5[ts.xuat_ho_so]          # 03 D.20
        p['pham_vi'] = ts.pham_vi5                                                       # sổ bàn giao (máy và kho)
        p['thong_bao'] = bool(ts.thong_bao5) and not nc.tren_kho
        if p['thong_bao']:
            p['tb_so_dau'] = ts.tb_so5
            if ts.tb_ngay5:
                try:
                    p['tb_ngay'] = date.fromisoformat(ts.tb_ngay5).isoformat()
                except ValueError:
                    raise dinh_danh.sai('tb_ngay5', 'Ngày thông báo không hợp lệ — chọn lại ngày.') from None
    return p


def _khong_co_bang(ten):
    raise dinh_danh.sai('ra_soat', f'Không có bảng rà soát {ten} trong phiên — tải lại trang rồi chọn lại.')


def dung_lenh(buoc, p):
    """(script, args, cảnh báo, câu lỗi | '') — lỗi dựng lệnh (ValueError của build_argv) qua thong_bao.cau_loi (03 D.35)."""
    try:
        script, args, warns = commands.build_argv(buoc, p)
        return script, args, warns, ''
    except ValueError as e:
        return None, [], [], thong_bao.cau_loi(e)


# ------------------------------------------------------------------------------------------------ kiểm lệnh / chạy
CAU_DANG_TAI = 'Đang tải hồ sơ lên đơn vị {don_vi} — chờ tải xong rồi bấm ▶ Chạy (Bước 4 liệt kê hồ sơ lúc bắt đầu).'


def khoa_tai_len(dv, dia_ban, don_vi):
    """Tên khóa chung của 📎 tải hồ sơ vào một đơn vị và ▶ Chạy Bước 4 OCR mới của đơn vị đó (không chờ: bên sau nhận 423 dang_khoa)."""
    return f'tai_len_ho_so:{dv.root}:{dia_ban}:{config.chuan_tdp(don_vi)}'


def kiem_lenh(luong, yc, nc, dv):
    lam_moi_kho(nc, dv)
    loi_kho = LoiKho(nc)
    p = dung_p(luong, yc.buoc, yc.tham_so, nc, dv)
    _, _, warns, loi = dung_lenh(yc.buoc, p)
    return {'loi': loi, 'canh_bao': warns, 'ghi_de_buoc1': any(GHI_DE_B1 in w for w in warns),
            'kiem_ocr': yc.buoc == 4 and p.get('engine') == 'llm', 'loi_kho': loi_kho.lay()}


def ket_noi_ocr():
    ok, ly_do = commands.ket_noi_ocr()
    return {'ok': bool(ok), 'ly_do': ly_do or '',
            'cau': '' if ok else (f'Máy này không gọi được model OCR ({ly_do}). OCR chỉ chạy ở máy có 9router — chạy chế độ này ở máy đó. '
                                  'Máy này vẫn chạy được Chỉ tạo lại bảng rà soát và rà soát.')}


def chay(luong, yc, nc, dv):
    """▶ Chạy: máy chủ tự dựng lệnh và kiểm lại mọi điều kiện lúc bấm (03 D.1, D.27); một việc một lúc → 423 (D.24)."""
    dv.viec.can_ranh()
    lam_moi_kho(nc, dv)
    p = dung_p(luong, yc.buoc, yc.tham_so, nc, dv)
    script, args, warns, loi = dung_lenh(yc.buoc, p)
    if loi:
        raise LoiApi(422, 'loi_lenh', loi)
    if yc.buoc == 4 and p.get('engine') == 'llm':
        kn = ket_noi_ocr()
        if not kn['ok']:
            raise LoiApi(422, 'khong_goi_duoc_ocr', kn['cau'])
    if nc.tren_kho and yc.buoc == 1 and dinh_danh.nfc(yc.da_thay_ghi_de or '') != p['run_id']:     # run_id đã NFC (soát PR #145)
        # Chốt kho (03 D.15, ui/trang/chay_buoc._ghi_de_buoc1_moi): trình duyệt chưa thấy cảnh báo ghi đè của phiên này → bỏ nhớ, hỏi thẳng
        # kho; có kết quả (máy khác vừa chạy) → không chạy, trả cảnh báo để trang hiện; bấm lần nữa (kèm da_thay_ghi_de) mới chạy
        moi = [w for w in warns if GHI_DE_B1 in w]
        if not moi:
            from core import kho_ui
            kho_ui.quen_buoc1()
            script, args, warns, loi = dung_lenh(1, p)
            if loi:
                raise LoiApi(422, 'loi_lenh', loi)
            moi = [w for w in warns if GHI_DE_B1 in w]
        if moi:
            raise LoiApi(409, 'ghi_de_buoc1', moi[0] + ' (máy khác vừa chạy Bước 1 phiên này) — chưa chạy; kiểm lại rồi bấm ▶ Chạy lần '
                         'nữa nếu vẫn muốn ghi đè.', canh_bao=warns, phien=p['run_id'])
    du_lieu = {'luong': luong, 'buoc': yc.buoc, 'phien': p.get('run_id') or p.get('dot') or p.get('batch_id') or '',
               'don_vi': p.get('don_vi') or '', 'qua_kho': nc.tren_kho, 'chi_tao_ra_soat': bool(p.get('chi_tao_ra_soat')),
               'trang': TRANG[luong]}
    if p.get('batch_ids'):
        du_lieu['phien'] = ', '.join(p['batch_ids'])
    kw = dict(du_lieu=du_lieu, dia_ban=nc.dia_ban, ket_qua_duong_dan=commands.ket_qua_duong_dan(yc.buoc, p))
    if p.get('don_vi') and p.get('loai') != 'ddk':
        # Bước 4 OCR mới đọc dau_vao/ho_so_quet/<đơn vị>/ — 📎 đang tải vào đó (kho có thể đẩy vài phút) thì không chạy, kẻo OCR bộ hồ sơ dở
        # (soát PR #145; chiều ngược lại: tai-len-ho-so → 423 khi Bước 0 / 4 của đơn vị đang chạy)
        with dv.khoa.giu(khoa_tai_len(dv, nc.dia_ban, p['don_vi']), cau=CAU_DANG_TAI.format(don_vi=p['don_vi'])):
            out = dv.viec.chay(LOAI, commands.nhan_buoc(yc.buoc, luong), script, args, **kw)
    else:
        out = dv.viec.chay(LOAI, commands.nhan_buoc(yc.buoc, luong), script, args, **kw)
    return {**out, 'ghi_de_da_dung': bool(p.get('ghi_de')), 'phien_moi': p.get('run_id') or p.get('dot') or ''}


# ------------------------------------------------------------------------------------------------ kết quả việc gần nhất
TRANG_CUA_VIEC = {'bao_cao_ngay': 'tien_do', 'xuat_ban_do': 'ban_do'}       # Báo cáo ngày: tab của trang Tiến độ (11/11/2026)


def trang_cua_viec(dv):
    """Mã trang của việc đang chạy / gần nhất — trường `trang` của /api/viec/trang-thai (12/11/2026: dấu hiệu việc đang chạy ở dải thu gọn
    của thanh bên bấm sang đúng trang; thông báo nổi "việc … xong" chỉ hiện khi đang ở trang khác). Cùng quy tắc với ket_qua(): một bước →
    trang Chạy bước của luồng; không phải bước → loại việc nếu là mã trang, không thì theo script (TRANG_CUA_VIEC). '' = chưa có việc,
    hoặc không xác định được (Bước 0 kiểm cả hai luồng, Đẩy tiếp kết quả lên kho…)."""
    s = dv.viec.runner.status()
    if not s['label']:
        return ''
    vt = commands.viec_thuoc(s)
    if vt is not None:
        return TRANG.get(vt[0], '')
    from api import trang as T
    loai = (dv.viec.viec_hien_tai() or {}).get('loai')
    return loai if loai in T.MA_TRANG else TRANG_CUA_VIEC.get(Path(str((s.get('argv') or [''])[0])).stem, '')


def _viec_cua_luong(dv, luong):
    """(status runner, (luồng, bước) | None, có phải việc của luồng này) — Bước 0 kiểm cả hai luồng cũng tính (03 mục 3.3)."""
    s = dv.viec.runner.status()
    vt = commands.viec_thuoc(s)
    return s, vt, vt is not None and vt[0] in (luong, None)


def ket_qua(luong, nc, dv):
    """Khung kết quả lần chạy gần nhất (03 mục 3.10): việc của luồng này → xong / lỗi + đường dẫn kết quả (máy chủ giữ — mọi tab), dòng
    thống kê, câu OCR theo đơn vị, bước kế; việc của luồng kia / không phải bước → câu trỏ trang. Không chạm Drive ngoài link / tên tải
    về (nhớ 600 s) — SPA chỉ gọi khi mở trang và khi việc vừa xong (03 B.14)."""
    s, vt, cua = _viec_cua_luong(dv, luong)
    dang = dv.viec.dang_chay()
    if not s['label']:
        return {'loai': 'trong'}
    v = dv.viec.viec_hien_tai() or {}
    r = dv.viec.runner
    out = {'nhan': s['label'], 'dang_chay': dang, 'da_chay': s['elapsed'], 'ma_viec': r.started_at.isoformat() if r.started_at else ''}
    if vt is None:
        goc = Path(str((s.get('argv') or [''])[0])).stem
        from api import trang as T
        trang = v.get('loai') if v.get('loai') in T.MA_TRANG else TRANG_CUA_VIEC.get(goc)   # trỏ đúng trang khởi chạy (03 câu hỏi 7)
        return {**out, 'loai': 'khong_phai_buoc', 'day_tiep': goc == 'chay_tren_kho', 'trang': trang or ''}
    if not cua:
        return {**out, 'loai': 'luong_kia', 'trang': TRANG[vt[0]]}
    if dang:
        return {**out, 'loai': 'cua_luong', 'buoc': vt[1]}
    with dv.viec.runner._lock:
        dong = list(dv.viec.runner._lines)[-400:]
    tt = tien_trinh.tom_tat_log(dong)
    sc = vt[1]
    xong = s['returncode'] == 0
    out.update(loai='cua_luong', buoc=sc, xong=xong, kho=nc.tren_kho)
    if not xong:
        out['da_dung'] = bool(v.get('dung'))              # người dùng bấm ⏹ Dừng: khung ghi "đã dừng theo yêu cầu", không phải lỗi (12/11/2026)
        out['dong_loi'] =list(dict.fromkeys([c for c in map(thong_bao.dong_log, tt['loi']) if c]))
        return out
    kq = v.get('ket_qua_duong_dan') or ''                 # đường dẫn thật máy chủ giữ; ra giao diện qua paths.rel
    out['duong_dan'] = paths.rel(kq) if kq else ''
    if nc.tren_kho:
        from core import kho_ui
        out['dong_thong_ke'] = [kho_ui.bo_vung_tam(ln) for ln in tt['ket_qua'][1:]]
        if kq:
            try:
                lg = kho_ui.logic(kq)
                out['duong_dan'] = lg
                out['link'] = kho_ui.link(lg)
                out['ten_tai_ve'] = kho_ui.tai_ve(lg)[0] if out['link'] else ''
            except Exception:  # noqa: BLE001 — chỉ là nút mở / tải; lỗi kho báo ở chỗ khác
                out['link'], out['ten_tai_ve'] = None, ''
    else:
        out['dong_thong_ke'] = list(tt['ket_qua'][1:])
    chi_tao = '--chi-tao-ra-soat' in [str(a) for a in s.get('argv') or []] or bool((v.get('du_lieu') or {}).get('chi_tao_ra_soat'))
    out['chi_tao_ra_soat'] = chi_tao
    if sc == 4 and not chi_tao:
        kq4 = tien_trinh.tom_tat_ocr_don_vi(dong)
        out['cau_ocr'] = tien_trinh.cau_ket_qua_ocr_don_vi(kq4) if kq4 else ''
    tach = {'--tach-theo-thon', '--tach-theo-thon-cu'} & {str(a) for a in s.get('argv') or []}
    out['co_buoc_2'] = sc == 1 and '--roi-buoc-2' in [str(a) for a in s.get('argv') or []]   # Bước 2 chạy kèm (16/11/2026)
    ke = None if sc == 1 and tach else commands.buoc_ke(sc, luong)
    out['buoc_ke'] = ke
    out['nhan_buoc_ke'] = commands.nhan_buoc(ke, luong) if ke is not None else ''
    return out


def _viec_xong_cua_luong(luong, dv):
    s, vt, cua = _viec_cua_luong(dv, luong)
    if not s['label'] or not cua or dv.viec.dang_chay() or s['returncode'] != 0:
        raise LoiApi(404, 'khong_co', 'Chưa có kết quả lần chạy gần nhất của trang này.')
    kq = (dv.viec.viec_hien_tai() or {}).get('ket_qua_duong_dan') or ''
    if not kq:
        raise LoiApi(404, 'khong_co', 'Lần chạy gần nhất không có thư mục kết quả.')
    return kq


def mo_thu_muc(luong, nc, dv):
    """📂 Mở thư mục kết quả của việc gần nhất (đường dẫn máy chủ tự giữ — không nhận đường dẫn từ trình duyệt; 03 B.13 dùng
    paths.mo_thu_muc, thư mục không còn thì báo)."""
    if nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_may', 'Kết quả nằm trên kho Drive — dùng Mở trên Drive / ⬇ Tải về.')
    kq = _viec_xong_cua_luong(luong, dv)
    p = Path(kq)
    p = p if p.is_dir() else p.parent
    if not p.exists():
        raise LoiApi(404, 'khong_co', f'Thư mục kết quả không còn: {paths.rel(p)}')
    paths.mo_thu_muc(p)
    return {'da_mo': paths.rel(p)}


def tai_ve(luong, nc, dv):
    """⬇ Tải về (chế độ kho): đọc thẳng kho lúc bấm vào RAM (file, hoặc thư mục nén zip) — kho_ui.tai_ve (03 D.44)."""
    if not nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_kho', 'Chế độ máy: kết quả nằm trên máy — dùng 📂 Mở thư mục.')
    kq = _viec_xong_cua_luong(luong, dv)
    from core import kho_ui
    ten, doc = kho_ui.tai_ve(kho_ui.logic(kq))
    nd = doc()
    kieu = 'application/zip' if ten.lower().endswith('.zip') else 'application/octet-stream'
    return Response(nd, media_type=kieu, headers={'Content-Disposition': f"attachment; filename*=utf-8''{quote(ten)}"})


def gan_tuyen_chung(router, luong):
    """Tuyến giống nhau ở hai trang: kiểm lệnh, chạy, kết quả, mở thư mục, tải về."""

    @router.post('/kiem-lenh')
    def _kiem_lenh(yc: YeuCau, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
        """Đổi bất kỳ ô tham số: lỗi dựng lệnh + cảnh báo (không trả lệnh). Chỉ đọc."""
        return kiem_lenh(luong, yc, nc, dv)

    @router.post('/chay', status_code=202)
    def _chay(yc: YeuCau, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
        return chay(luong, yc, nc, dv)

    @router.get('/ket-qua')
    def _ket_qua(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
        return ket_qua(luong, nc, dv)

    @router.post('/mo-thu-muc')
    def _mo_thu_muc(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
        return mo_thu_muc(luong, nc, dv)

    @router.get('/tai-ve-ket-qua')
    def _tai_ve(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
        return tai_ve(luong, nc, dv)

    @router.post('/doc-lai-kho')
    def _doc_lai_kho(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
        """↻ Đọc lại kho: bỏ nhớ danh sách của kho (nhớ 60 s) — chỉ chế độ kho; không ghi dữ liệu."""
        if not nc.tren_kho:
            raise LoiApi(409, 'chi_che_do_kho', 'Chế độ máy đọc thẳng đĩa mỗi lần — không có nhớ để đọc lại.')
        from core import kho_ui
        kho_ui.doc_lai()
        return {'da_doc_lai': True}


def hom_nay():
    return datetime.now().strftime('%Y-%m-%d')

