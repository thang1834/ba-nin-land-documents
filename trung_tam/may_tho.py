"""Phần máy chủ của chế độ MÁY THỢ (GĐ5): máy Windows quản trị (GPU, MicroStation, RapidOCR, khóa 9router) nhận việc nặng từ hàng đợi
(trung_tam/viec.py) qua API, chạy nguyên script cũ trên một vùng tạm, rồi trả kết quả lên. Tiến trình thợ: trung_tam/tho.py.

- KHÓA THỢ: quản trị viên cấp cho một máy một chuỗi phiên gắn với thiết bị loại `tho` (bảng thiet_bi), hạn xac_thuc.HAN_KHOA_THO tính
  từ lần dùng cuối — thu hồi bằng nút thu hồi thiết bị như mọi thiết bị. Thiết bị `tho` chỉ gọi được các tuyến của máy thợ
  (xac_thuc.TUYEN_CUA_THO), không làm được việc khác của quản trị viên dù khóa thuộc tài khoản quản trị; tải tệp kho chỉ được tệp của gói
  việc nó đang giữ (ghi_tep_goi / tep_cua_viec_dang_giu).
- Việc `ocr` (Bước 4): quản trị viên (từ 18/11/2026 — gọi 9router, xem mục "OCR qua 9router" dưới) xếp việc cho một đơn vị (thôn); máy thợ tải GÓI VÙNG TẠM (dung_goi_ocr) — cây data/
  của địa bàn mà Bước 4 đọc, dựng từ CSDL như Bước 5 trên máy chủ (bo_chay.dung_dia_ban …) + danh sách PDF cần kéo từ kho tệp — chạy
  scripts/4_ocr_processor.py KHÔNG ĐỔI, đẩy hồ sơ (JSON + PDF) qua các tuyến /nhap, rồi gửi phần khác nhau của bảng rà soát và thư mục
  nguồn để máy chủ áp (ap_ket_qua_ocr) trong cùng giao dịch với báo xong.
- Áp bảng rà soát kiểu ba chiều theo ô (như theo_doi.ap_tu_file của Bước 5): ô Bước 4 đổi chỉ ghi khi ô đó trên máy chủ vẫn còn giá trị
  lúc dựng gói — người rà soát sửa đúng ô ấy trong lúc OCR chạy thì giữ của họ. Dòng mới nối cuối bảng; dòng đã có thì thôi.
- NHIỀU MÁY THỢ CÙNG OCR MỘT PHIÊN (xep_ocr so_may > 1): hồ sơ của đơn vị chia thành lô (chia_lo — hồ sơ chưa OCR chia đều), mỗi lô một
  việc `ocr` khóa 'ocr:<mã phiên>#<lô>' mà gói vùng tạm chỉ chứa nguồn của lô đó. Các lô chạy song song chỉ cùng ghi manifest / tong_ket
  của phiên: gói cất bản lúc dựng vào kho tệp (ghi_goc_lo), lúc báo xong máy chủ gộp ba chiều (gop_ba_chieu) với bản đang có — máy thợ
  không đổi gì. Bảng rà soát, hồ sơ, thư mục nguồn của các lô không chạm nhau (ID dòng '<Mã>#n', hồ sơ, đường dẫn nguồn khác lô)."""

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import bo_chay, csdl, dong_bo, lich_su, nhat_ky
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import viec as V
from trung_tam import xac_thuc
from trung_tam.loi import DU_LIEU_SAI, LoiApi

LOAI_OCR = 'ocr'
GIAY_THUE_THO = 300                 # máy thợ gia hạn mỗi phút, thuê 5 phút: máy chết thì việc về hàng đợi sau tối đa 5 phút
FILE_THO = '_tho.json'              # trong gói vùng tạm: thứ máy thợ cần biết (mã phiên, tệp cần kéo, bảng / nguồn lúc dựng)
THU_MUC_NGUON = {'gcn': 'INPUT_HO_SO', 'ddk': 'INPUT_BIEU_MAU_DA_KY'}
nhat_ky_may = logging.getLogger('trung_tam.may_tho')


# ------------------------------------------------------------------------------------------------------------ khóa thợ
def cap_khoa_tho(phien, ai, ten):
    """Quản trị viên `ai` cấp khóa cho một máy thợ → (chuỗi khóa, ThietBi). Chuỗi chỉ trả MỘT lần; CSDL giữ sha256 như phiên đăng nhập."""
    tb = M.ThietBi(nguoi_dung_id=ai.nguoi.id, ten=ten, loai='tho')
    phien.add(tb)
    phien.flush()
    chuoi = secrets.token_urlsafe(32)
    phien.add(M.PhienDangNhap(thiet_bi_id=tb.id, bam=xac_thuc.bam(chuoi), het_han_luc=func.now() + xac_thuc.HAN_KHOA_THO))
    phien.flush()
    phien.refresh(tb)
    nhat_ky.ghi(phien, ai, 'cap_khoa_tho', 'thiet_bi', tb.id, sau={'ten': ten, 'loai': 'tho'})
    return chuoi, tb


def cac_may_tho(phien):
    """Máy thợ còn hiệu lực: id, tên, lần dùng cuối, việc đang giữ."""
    dang = {}
    for v in phien.execute(select(M.Viec).where(M.Viec.trang_thai == 'dang_lam')).scalars():
        dang.setdefault(v.thiet_bi_nhan_id, []).append({'id': v.id, 'loai': v.loai, 'tien_do': v.tien_do, 'thong_bao': v.thong_bao})
    return [{'id': tb.id, 'ten': tb.ten, 'nguoi_dung_id': tb.nguoi_dung_id, 'tao_luc': tb.tao_luc.isoformat(),
             'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'viec': dang.get(tb.id, [])}
            for tb in phien.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho', M.ThietBi.thu_hoi_luc.is_(None))
                                    .order_by(M.ThietBi.id)).scalars()]


DON_TEP_GOI = """DELETE FROM viec_tep WHERE ctid = ANY (ARRAY(
    SELECT ctid FROM viec_tep
     WHERE viec_id = :v OR viec_id IN (SELECT id FROM viec WHERE trang_thai <> 'dang_lam')
     ORDER BY viec_id, sha256 FOR UPDATE SKIP LOCKED))"""


def ghi_tep_goi(phien, viec_id, cac_sha):
    """Gói vùng tạm của việc `viec_id` vừa phát với các tệp `cac_sha` (tep[].sha256 của _tho.json): thay danh sách tệp của việc (bảng
    viec_tep), dọn luôn danh sách của các việc đã thôi `dang_lam` — bảng chỉ giữ việc đang làm. Nơi gọi commit.
    Hai máy phát gói cùng lúc cùng dọn dòng của việc cũ: khóa dòng theo thứ tự cố định (viec_id, sha256) và bỏ dòng đang bị lượt kia giữ
    (SKIP LOCKED — lượt kia đang xóa chính nó) thay vì xóa thẳng theo thứ tự quét bảng, không kẹt chéo (40P01). Thêm cũng theo thứ tự
    sha256, trùng thì thôi (hai lượt phát gói của cùng việc)."""
    phien.execute(text(DON_TEP_GOI), {'v': viec_id})
    if cac_sha:
        phien.execute(pg_insert(M.ViecTep).on_conflict_do_nothing(), [{'viec_id': viec_id, 'sha256': s} for s in sorted(set(cac_sha))])


CAU_TEP_KHONG_CUA_VIEC = 'Khóa máy thợ chỉ tải được tệp của việc máy này đang giữ.'     # 403 (cửa Rust tep/kho.rs viết cùng câu)


def tep_cua_viec_dang_giu(phien, thiet_bi_id, sha256):
    """Tệp `sha256` có trong gói của một việc máy thợ này ĐANG GIỮ (đang làm, chưa hết hạn thuê) không (GET /tho/tep/{sha256})."""
    return phien.execute(select(M.ViecTep.viec_id).join(M.Viec, M.Viec.id == M.ViecTep.viec_id)
                         .where(M.ViecTep.sha256 == sha256, M.Viec.thiet_bi_nhan_id == thiet_bi_id, M.Viec.trang_thai == 'dang_lam',
                                M.Viec.han_thue > func.now()).limit(1)).first() is not None


# ------------------------------------------------------------------------------------------------------------ OCR qua 9router: chỉ quản trị viên
# Người dùng chốt 18/11/2026 ("chạy ocr thì giao tiếp với 9router ở máy (chỉ admin thôi)"): việc gọi model OCR qua 9router — Bước 4 (`ocr`,
# trừ Chỉ tạo lại bảng rà soát) và Đọc mã khi bật Đối chiếu bằng model OCR (`doi_ten_doc` llm) — chỉ quản trị viên xếp, và chạy ở MÁY THỢ
# CỦA CHÍNH quản trị viên đó (thiết bị `tho` của tài khoản họ): tham_so.may_tho = id máy (trang gửi tên máy đang mở app — lệnh `ten_may`
# của app — khớp tên máy thợ báo lên), không thì tham_so.may_tho_cua = id người (máy thợ nào của họ cũng được, viec.nhan lọc). Máy thợ
# báo tên máy + tình trạng 9router của nó (kiem_ket_noi) khi hỏi việc (luu_trang_thai); máy chủ không bao giờ tự gọi 9router.
CHI_QUAN_TRI_LLM = 'chi_quan_tri_llm'       # 403
CHUA_CO_MAY_THO = 'chua_co_may_tho'         # 409 — không có máy thợ phù hợp đang chạy
TRAN_WORKERS = 16                           # trần "Hồ sơ xử lý song song" một lần chạy Bước 4 (máy thợ kẹp lại lần nữa)
PHUT_HOAT_DONG = 10                         # máy thợ hỏi việc mỗi 10 giây; lần dùng cuối ghi tối đa 5 phút một lần (xac_thuc.CHAM_DUNG_CUOI)
LENH_BAT_MAY_THO = 'python -X utf8 -m trung_tam.tho cai-tu-chay --may-chu <địa chỉ máy chủ>'
CAU_BAT_MAY_THO = (f'mở PowerShell ở thư mục dự án trên máy này, chạy {LENH_BAT_MAY_THO} (lần đầu chạy dang-ky trước — '
                   'docs/may-chu-trung-tam.md mục Máy thợ)')


def dung_llm(loai, tham_so):
    """Việc này có gọi model OCR qua 9router không: Bước 4 thật (có đơn vị / thôn, không phải Chỉ tạo lại bảng rà soát), Đọc mã có
    Đối chiếu bằng model OCR."""
    ts = tham_so or {}
    if loai == LOAI_OCR:
        return not ts.get('chi_tao_ra_soat') and bool(ts.get('don_vi') or ts.get('thon'))
    return loai == LOAI_DOI_TEN_DOC and bool(ts.get('llm'))


def kiem_quyen_llm(ai, cau='Chạy OCR (gọi model OCR qua 9router) chỉ quản trị viên xếp được — nhờ quản trị viên chạy.'):
    if not ai.la_admin:
        raise LoiApi(403, CHI_QUAN_TRI_LLM, cau)


def _ten_cua(tb):
    """Các tên máy (chữ thường) một máy thợ mang: tên máy nó báo (hostname, COMPUTERNAME) + tên mặc định lúc dang-ky "Máy thợ <tên máy>"."""
    tt = tb.thong_tin or {}
    ten = {str(x).strip().casefold() for x in (tt.get('ten_may'), tt.get('ten_may_nb')) if x}
    if tb.ten.startswith('Máy thợ '):
        ten.add(tb.ten[len('Máy thợ '):].strip().casefold())
    return ten - {''}


# Có máy thợ còn hiệu lực, hỏi việc trong PHUT_HOAT_DONG phút, báo nhận loại việc :loai (thong_tin.loai — PUT /tho/thong-tin). Cửa Rust:
# nhap_don_phien.rs SQL_CO_MAY_THO (cùng câu). PR #975 (doc_phieu) có câu riêng cho doc_phieu — gộp hai chỗ khi gộp.
SQL_CO_MAY_THO = text("SELECT EXISTS (SELECT 1 FROM thiet_bi WHERE loai = 'tho' AND thu_hoi_luc IS NULL "
                      "AND dung_cuoi_luc >= clock_timestamp() - make_interval(mins => :phut) "
                      "AND jsonb_typeof(thong_tin->'loai') = 'array' AND thong_tin->'loai' ? :loai)")


def co_may_tho_nhan(phien, loai):
    """Có máy thợ đang chạy (chưa thu hồi, hỏi việc trong PHUT_HOAT_DONG phút) báo nhận việc `loai` không."""
    return bool(phien.execute(SQL_CO_MAY_THO, {'phut': PHUT_HOAT_DONG, 'loai': loai}).scalar())


def _hoat_dong(tb, bay_gio=None):
    bay_gio = bay_gio or datetime.now(tb.dung_cuoi_luc.tzinfo)
    return tb.dung_cuoi_luc >= bay_gio - timedelta(minutes=PHUT_HOAT_DONG)


def ra_may_tho(tb, ten_may=''):
    tt = tb.thong_tin or {}
    llm = tt.get('llm') if isinstance(tt.get('llm'), dict) else None
    return {'id': tb.id, 'ten': tb.ten, 'ten_may': tt.get('ten_may') or '', 'hoat_dong': _hoat_dong(tb),
            'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'may_nay': bool(ten_may) and ten_may.strip().casefold() in _ten_cua(tb),
            'llm': {'ok': bool(llm.get('ok')), 'ly_do': str(llm.get('ly_do') or '')[:300]} if llm else None}


def may_tho_cua(phien, nguoi_id):
    """Máy thợ còn hiệu lực của một người (thiết bị `tho` chưa thu hồi), máy dùng gần nhất trước → [ThietBi]."""
    return phien.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho', M.ThietBi.thu_hoi_luc.is_(None),
                                                 M.ThietBi.nguoi_dung_id == nguoi_id)
                         .order_by(M.ThietBi.dung_cuoi_luc.desc(), M.ThietBi.id.desc())).scalars().all()


def may_tho_cung_may(phien, ten_may):
    """Máy thợ còn hiệu lực (của bất kỳ ai — chỉ quản trị viên cấp được khóa thợ) mang tên máy `ten_may`, dùng gần nhất trước."""
    k = ten_may.strip().casefold()
    return [tb for tb in phien.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho', M.ThietBi.thu_hoi_luc.is_(None))
                                       .order_by(M.ThietBi.dung_cuoi_luc.desc(), M.ThietBi.id.desc())).scalars()
            if k in _ten_cua(tb)]


def chon_may_tho(phien, nguoi_id, ten_may='', cung_may=False):
    """Máy thợ của người `nguoi_id` cho việc gọi 9router → (ThietBi | None, câu khi None). ten_may (tên máy đang mở app): máy thợ cùng
    tên máy; không có: máy thợ đang chạy dùng gần nhất. Máy thợ không hỏi việc quá PHUT_HOAT_DONG phút coi như chưa chạy.
    cung_may (Bước 4, 19/11/2026): người đó không có máy thợ đang chạy trên máy đang mở app thì nhận cả máy thợ cùng tên máy của quản
    trị viên khác — máy chính chạy máy thợ bằng một Gmail quản trị, mở app bằng Gmail quản trị khác; vẫn là 9router của chính máy đó.
    Đổi tên trên thư mục bất kỳ không dùng cờ này: máy thợ chỉ nhận việc đó khi chính chủ nó xếp (tho.thu_muc_viec)."""
    cac = may_tho_cua(phien, nguoi_id)
    ten_may = (ten_may or '').strip()
    if ten_may:
        cung = [tb for tb in cac if ten_may.casefold() in _ten_cua(tb)]
        if cung_may and not any(_hoat_dong(tb) for tb in cung):
            cung += [tb for tb in may_tho_cung_may(phien, ten_may) if tb.nguoi_dung_id != nguoi_id]
        for tb in cung:
            if _hoat_dong(tb):
                return tb, ''
        if cung:
            return None, (f'Máy thợ trên máy này ({ten_may}) không hỏi việc hơn {PHUT_HOAT_DONG} phút — bật lại: {CAU_BAT_MAY_THO}.')
        if not cung_may and any(_hoat_dong(tb) for tb in may_tho_cung_may(phien, ten_may)):
            # 19/11/2026: máy thợ trên máy này chạy bằng Gmail quản trị khác — Đổi tên trên thư mục của máy chỉ chạy bằng máy thợ của
            # chính người xếp (máy thợ tự kiểm người xếp), nên nói rõ thay vì "chưa chạy máy thợ"
            return None, (f'Máy thợ trên máy này ({ten_may}) đăng ký bằng Gmail khác — việc này chỉ chạy bằng máy thợ của chính bạn: trên máy '
                          f'này chạy python -X utf8 -m trung_tam.tho dang-ky --may-chu <địa chỉ máy chủ> (lấy Gmail đang đăng nhập app) rồi '
                          f'{LENH_BAT_MAY_THO} để máy thợ chạy bằng khóa mới.')
        return None, f'Máy này ({ten_may}) chưa chạy máy thợ — {CAU_BAT_MAY_THO}.'
    for tb in cac:
        if _hoat_dong(tb):
            return tb, ''
    return None, f'Bạn chưa có máy thợ nào đang chạy — {CAU_BAT_MAY_THO}.'


def nham_may_tho(phien, ai, ten_may='', ca_nhom=False):
    """Tham số nhắm máy thợ cho việc gọi 9router của quản trị viên `ai` → {'may_tho': id} (máy thợ cùng tên máy đang mở app) hoặc
    {'may_tho_cua': id người} (máy thợ nào của họ cũng được — không có tên máy, hoặc ca_nhom: chia lô cho nhiều máy). Không có máy
    thợ phù hợp đang chạy → 409 chua_co_may_tho."""
    tb, cau = chon_may_tho(phien, ai.nguoi.id, '' if ca_nhom else ten_may, cung_may=True)
    if tb is None:
        raise LoiApi(409, CHUA_CO_MAY_THO, cau)
    return {'may_tho': tb.id} if (ten_may or '').strip() and not ca_nhom else {'may_tho_cua': ai.nguoi.id}


def tinh_trang_may_tho(phien, ai, ten_may='', cung_may=False):
    """GET /may-tho/cua-toi: trang Chạy bước OCR / Đổi tên (quản trị viên) hiện máy thợ sẽ nhận việc gọi 9router và tình trạng 9router
    nó báo. Người không phải quản trị viên: chỉ {'quan_tri': False} (trang ẩn nút chạy OCR). cung_may: như chon_may_tho (trang OCR)."""
    if not ai.la_admin:
        return {'quan_tri': False, 'may': [], 'dich': None, 'cau': ''}
    tb, cau = chon_may_tho(phien, ai.nguoi.id, ten_may, cung_may=cung_may)
    return {'quan_tri': True, 'may': [ra_may_tho(x, ten_may) for x in may_tho_cua(phien, ai.nguoi.id)],
            'dich': ra_may_tho(tb, ten_may) if tb is not None else None, 'cau': cau}


def luu_trang_thai(phien, ai, may):
    """Máy thợ hỏi việc kèm tên máy + tình trạng 9router của nó → thiet_bi.thong_tin (chỉ ghi khi đổi)."""
    tb = phien.get(M.ThietBi, ai.thiet_bi.id)
    cu = tb.thong_tin or {}
    moi = {**cu, **{k: may[k] for k in ('ten_may', 'ten_may_nb') if may.get(k)}}
    if isinstance(may.get('llm'), dict):
        moi['llm'] = {'ok': bool(may['llm'].get('ok')), 'ly_do': str(may['llm'].get('ly_do') or '')[:300]}
    if moi != cu:
        tb.thong_tin = moi
        phien.flush()


# ------------------------------------------------------------------------------------------------------------ xếp việc OCR
def ma_phien_ocr(don_vi, loai):
    cfg, _, _ = SS.loi()
    return (cfg.phien_ddk_cua if loai == 'ddk' else cfg.phien_ocr_cua)(don_vi)


def viec_ocr_mo(phien, dia_ban_id, ma_phien):
    """Việc OCR đang mở của một phiên: việc cả phiên (khóa 'ocr:<mã>') và các lô ('ocr:<mã>#<lô>') → [Viec], cũ trước."""
    k = f'ocr:{ma_phien}'
    return phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == dia_ban_id, M.Viec.trang_thai.in_(V.DANG_MO),
                                              (M.Viec.khoa_trung == k) | M.Viec.khoa_trung.startswith(k + '#', autoescape=True))
                         .order_by(M.Viec.id)).scalars().all()


def khoa_nhom(duong):
    """Hồ sơ mà một file nguồn thuộc về, để chia lô: thư mục cấp một ('<Mã>/…'), không thì mã trong tên file (`HS1 - GCN.pdf` cùng nhóm
    với thư mục `HS1/`); file rời không đọc được mã → '' (gom một lô — Bước 4 ghép ảnh rời theo cả thư mục)."""
    cfg, _, _ = SS.loi()
    from ocr import ingest
    if '/' in duong:
        return cfg.khoa_ma_ho_so(duong.split('/', 1)[0])
    ma, _, _, ly_do = ingest.parse_name(duong)
    return cfg.khoa_ma_ho_so(ma) if ma and not ly_do else ''


def chia_lo(cac_duong, da_ocr, so_lo):
    """Chia hồ sơ của nguồn thành tối đa `so_lo` lô → [[khóa nhóm]]: hồ sơ chưa OCR (khóa không có trong da_ocr) chia đều trước —
    số lô không quá số hồ sơ chưa OCR —, hồ sơ đã OCR rải tiếp cho đủ (Bước 4 chỉ so PDF rồi bỏ qua, nhưng vẫn phải thấy để biết PDF đổi).
    File rời không mã (khóa '') vào lô đầu."""
    nhom = sorted({khoa_nhom(d) for d in cac_duong})
    moi = [k for k in nhom if k and k not in da_ocr]
    n = max(1, min(so_lo, len(moi)))
    lo = [[] for _ in range(n)]
    if '' in nhom:
        lo[0].append('')
    for i, k in enumerate(moi + [k for k in nhom if k and k in da_ocr]):
        lo[i % n].append(k)
    return lo


def _da_ocr_cua(phien, dia_ban_id):
    """Hàm như config.ho_so_da_ocr(chi_ma=…) cho bảng hồ sơ của máy chủ: [mã] → {khoa_ma_ho_so: [{'phien', 'thu_muc', 'json', 'pdf'}]}
    theo tên phiên — hồ sơ đã có kết quả (bản ghi ho_so) ở mọi phiên OCR của địa bàn; 'pdf' {tên: (số byte, None)} theo ho_so_tep."""
    cfg, _, _ = SS.loi()

    def da(cac_ma):
        can = {cfg.khoa_ma_ho_so(m) for m in cac_ma}
        hs = [(i, ma, ph) for i, ma, ph in phien.execute(
            select(M.HoSo.id, M.HoSo.ma, M.PhienOcr.ma).join(M.PhienOcr, M.PhienOcr.id == M.HoSo.phien_ocr_id)
            .where(M.PhienOcr.dia_ban_id == dia_ban_id)) if cfg.khoa_ma_ho_so(ma) in can]
        pdf = {}
        if hs:
            for i, ten, co in phien.execute(select(M.HoSoTep.ho_so_id, M.HoSoTep.ten, M.Tep.co).join(M.Tep, M.Tep.id == M.HoSoTep.tep_id)
                                            .where(M.HoSoTep.ho_so_id.in_([i for i, _, _ in hs]))):
                if ten.lower().endswith('.pdf'):
                    pdf.setdefault(i, {})[ten] = (co, None)
        out = {}
        for i, ma, ph in sorted(hs, key=lambda x: (x[2], x[1])):
            out.setdefault(cfg.khoa_ma_ho_so(ma), []).append({'phien': ph, 'thu_muc': ma, 'json': [f'{ma}.json'], 'pdf': pdf.get(i, {})})
        return out
    return da


def _co_ket_qua(phien, po):
    """Phiên đã có kết quả OCR trên máy chủ (hồ sơ hay tổng kết) — như Ép chạy lại hiện được trên máy (paths.list_dot()[…]['ocr'])."""
    return po is not None and (po.tong_ket is not None or phien.execute(select(M.HoSo.id).where(M.HoSo.phien_ocr_id == po.id).limit(1)).first()
                               is not None)


def tinh_trang_ocr(phien, dia_ban, don_vi, loai='gcn', ghi_de=False, ke_ca_da_lam=False, ocr_lai=(), kem_lam=False):
    """Bước 4 của một đơn vị trên máy chủ, như /api/luong-ocr/ho-so-don-vi (gcn) và /don-dkdd (ddk) của giao diện trên máy, tính trên
    hồ sơ quét của máy chủ (bảng ho_so_quet) + hồ sơ đã OCR (bảng ho_so) bằng cùng lõi config.tinh_trang_don_vi_tu_tep /
    tinh_trang_ddk_tu_tep và core.commands.tom_tat_don_vi / tom_tat_ddk. → gcn: {loai, don_vi, phien, co_ho_so, co_the_ep, da_lam {co,
    ten, canh_bao}, ma_ocr_lai, ma_pdf_moi, o_so, cau}; ddk: {loai, don_vi, phien, co_ho_so, co_the_ep, ma_xa, so_roi, roi (≤ 5),
    thu_muc, o_so, cau}. Không có ước thời gian (số hồ sơ song song do máy thợ chọn). kem_lam (gcn, dùng nội bộ — xep_ocr): thêm 'lam'
    [mã hồ sơ lần này OCR] (ô Chờ OCR)."""
    cfg, _, _ = SS.loi()
    from core import commands
    if cfg.loi_don_vi(don_vi):
        raise LoiApi(422, DU_LIEU_SAI, cfg.loi_don_vi(don_vi), truong='don_vi')
    don_vi = cfg.ten_don_vi(don_vi)
    files = list(HQ.doc(phien, dia_ban.id, loai, don_vi))
    ma_phien = ma_phien_ocr(don_vi, loai)
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id, M.PhienOcr.ma == ma_phien)).scalar()
    da = _da_ocr_cua(phien, dia_ban.id)
    out = {'loai': loai, 'don_vi': don_vi, 'phien': ma_phien}
    if loai == 'ddk':
        thu_muc = f'dau_vao/bieu_mau_da_ky/{don_vi}'
        tt = cfg.tinh_trang_ddk_tu_tep(don_vi, thu_muc, dia_ban.ma_xa or '', files, da)
        co_ep = bool(tt['da_ocr']) or _co_ket_qua(phien, po)
        out.update(co_ho_so=bool(tt['ho_so']), co_the_ep=co_ep, ma_xa=tt['ma_xa'], so_roi=len(tt['roi']), roi=tt['roi'][:5], thu_muc=thu_muc)
        if tt['ho_so']:
            out.update(commands.tom_tat_ddk(tt, ghi_de and co_ep))
        return out
    tt = cfg.tinh_trang_don_vi_tu_tep(don_vi, ma_phien, None, files, da, lambda: (po.tong_ket if po is not None else None) or {})
    dl, ng = SS.doc_da_lam(phien, dia_ban.id)
    co_ep = bool(tt['da_ocr']) or _co_ket_qua(phien, po)
    out.update(co_ho_so=bool(tt['ho_so']), co_the_ep=co_ep, da_lam={'co': dl is not None, 'ten': ng.ten if ng else '', 'canh_bao': ''})
    if tt['ho_so']:
        tom = commands.tom_tat_don_vi(tt, ma_phien, ghi_de and co_ep, None if ke_ca_da_lam else dl, ocr_lai)
        out.update(ma_ocr_lai=tom['ma_ocr_lai'], ma_pdf_moi=tom['ma_pdf_moi'], o_so=tom['o_so'], cau=tom['cau'] + '.')
        if kem_lam:
            out['lam'] = tom['lam']
    return out


def xep_ocr(phien, ai, dia_ban, don_vi, loai='gcn', ghi_de=False, ocr_lai=(), ke_ca_da_lam=False, so_may=1, ten_may='', workers=None,
            sap_xep=True):
    """Xếp việc Bước 4 cho một đơn vị → [Viec] (một việc; so_may > 1: chia lô cho nhiều máy thợ, mỗi lô một việc). Đơn vị chưa có hồ sơ
    quét nào trên máy chủ → 422; phiên đang có việc OCR (cả phiên hay một lô) → 409 da_co. ocr_lai: chỉ hồ sơ OCR lại được
    (tinh_trang_ocr 'ma_ocr_lai' — đã OCR ở chính phiên của đơn vị), mã khác → 422; ghi tên đúng như trong nguồn. Bước 4 gọi model OCR qua
    9router: chỉ quản trị viên (403), việc nhắm máy thợ của chính họ (nham_may_tho — ten_may: máy đang mở app; chia lô: các máy thợ của họ),
    không có máy thợ phù hợp đang chạy → 409 chua_co_may_tho. workers: số hồ sơ song song của lần chạy (--workers, None = máy thợ tự đặt);
    sap_xep=False: --khong-sap-xep (không tự xếp file rời vào <Mã>/)."""
    kiem_quyen_llm(ai)
    cfg, _, _ = SS.loi()
    if cfg.loi_don_vi(don_vi):
        raise LoiApi(422, DU_LIEU_SAI, cfg.loi_don_vi(don_vi), truong='don_vi')
    don_vi = cfg.ten_don_vi(don_vi)
    if ghi_de and ocr_lai:
        raise LoiApi(422, DU_LIEU_SAI, 'Chọn một trong hai: Ép chạy lại cả đơn vị hoặc OCR lại vài hồ sơ.', truong='ocr_lai')
    if ocr_lai and loai != 'gcn':
        raise LoiApi(422, DU_LIEU_SAI, 'OCR lại hồ sơ chọn chỉ dùng cho hồ sơ GCN.', truong='ocr_lai')
    if so_may > 1 and (ghi_de or ocr_lai):
        raise LoiApi(422, DU_LIEU_SAI, 'Chia cho nhiều máy thợ chỉ dùng khi OCR hồ sơ mới — bỏ Ép chạy lại / OCR lại hồ sơ chọn.',
                     truong='so_may')
    nguon = HQ.doc(phien, dia_ban.id, loai, don_vi)
    if not nguon:
        raise LoiApi(422, 'chua_co_ho_so_quet', f'Đơn vị "{don_vi}" chưa có hồ sơ quét nào trên máy chủ — đưa hồ sơ lên trước.')
    if ocr_lai:
        duoc = {cfg.khoa_ma_ho_so(m): m for m in tinh_trang_ocr(phien, dia_ban, don_vi).get('ma_ocr_lai') or ()}
        sai = [m for m in ocr_lai if cfg.khoa_ma_ho_so(m) not in duoc]
        if sai:
            raise LoiApi(422, DU_LIEU_SAI, f'Không OCR lại được {", ".join(sai[:5])} — chỉ hồ sơ đã OCR ở phiên của đơn vị (tải lại trang rồi '
                         'chọn lại).', truong='ocr_lai')
        ocr_lai = list(dict.fromkeys(duoc[cfg.khoa_ma_ho_so(m)] for m in ocr_lai))
    nhom_moi = None
    if loai == 'gcn' and not ghi_de and not ocr_lai and so_may <= 1:
        # OCR hồ sơ mới trên một máy: gói vùng tạm chỉ chứa nguồn của hồ sơ lần này OCR (ô Chờ OCR — chưa OCR / chưa OCR xong, trừ Biểu 1)
        # + file rời không mã, như một lô (19/11/2026: 16 hồ sơ mới Trung Tâm mà máy thợ kéo 2032 tệp). Hồ sơ đã OCR không kéo: Bước 4
        # vốn bỏ qua chúng; manifest giữ mục cũ, tong_ket cộng dồn. Không có hồ sơ nào cần OCR (chỉ bù bảng) → giữ cả thư mục.
        lam = tinh_trang_ocr(phien, dia_ban, don_vi, ke_ca_da_lam=ke_ca_da_lam, kem_lam=True).get('lam') or []
        if lam:
            nhom_moi = sorted({cfg.khoa_ma_ho_so(m) for m in lam} | ({''} if any(khoa_nhom(d) == '' for d in nguon) else set()))
    ma_phien = ma_phien_ocr(don_vi, loai)
    phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{dia_ban.id}:{ma_phien}'})
    if mo := viec_ocr_mo(phien, dia_ban.id, ma_phien):
        raise LoiApi(409, V.DA_CO, 'Phiên này đang có việc OCR chờ hoặc đang chạy — chờ xong (hoặc hủy) rồi xếp lại.', hien_tai=V.ra_viec(mo[0]))
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id, M.PhienOcr.ma == ma_phien)).scalar()
    tham_so = {'don_vi': don_vi, 'loai': loai, 'ma_phien': ma_phien, 'ghi_de': bool(ghi_de), 'ocr_lai': list(ocr_lai or ()),
               'ke_ca_da_lam': bool(ke_ca_da_lam), **({'workers': max(1, min(int(workers), TRAN_WORKERS))} if workers else {}),
               **({} if sap_xep else {'sap_xep': False})}
    tham_so.update(nham_may_tho(phien, ai, ten_may, ca_nhom=so_may > 1))
    lo = [None]
    if so_may > 1:
        da_ocr = {cfg.khoa_ma_ho_so(m) for m in phien.execute(
            select(M.HoSo.ma).join(M.PhienOcr, M.PhienOcr.id == M.HoSo.phien_ocr_id).where(M.PhienOcr.dia_ban_id == dia_ban.id)).scalars()}
        lo = chia_lo(nguon, da_ocr, so_may)
    if len(lo) == 1:
        if nhom_moi is not None:
            tham_so['nhom'] = nhom_moi
        return [V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_OCR, tham_so, po.id if po else None, f'ocr:{ma_phien}')]
    if po is None:                                    # tạo phiên trước: các lô báo xong cùng lúc không tranh nhau tạo
        from trung_tam import ho_so as HS
        po = HS.lay_phien_ocr(phien, dia_ban.id, ma_phien)
    return [V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_OCR, {**tham_so, 'lo': i, 'so_lo': len(lo), 'nhom': nhom}, po.id,
                  f'ocr:{ma_phien}#{i}') for i, nhom in enumerate(lo, 1)]


def xep_tao_lai(phien, ai, dia_ban, ma_phien):
    """Chế độ *Chỉ tạo lại bảng rà soát* (Bước 4 --chi-tao-ra-soat, không OCR): việc `ocr` của máy thợ dựng bảng rà soát mới từ kết quả
    đã có của một phiên trên máy chủ — gói vùng tạm có JSON hồ sơ + bảng đang có, bảng mới mang tên ra_soat_moi_<giờ>.xlsx (phiên đã có
    ra_soat.xlsx) và được nối vào phiên như một bảng mới; bảng cũ để nguyên. Phiên không có hồ sơ đã OCR → 422; phiên đang có việc OCR →
    409 da_co. → Viec."""
    cfg, _, _ = SS.loi()
    ma_phien = cfg.nfc(ma_phien or '').strip()
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id, M.PhienOcr.ma == ma_phien)).scalar()
    if po is None or phien.execute(select(M.HoSo.id).where(M.HoSo.phien_ocr_id == po.id).limit(1)).first() is None:
        raise LoiApi(422, DU_LIEU_SAI, f'Phiên "{ma_phien}" chưa có hồ sơ đã OCR trên máy chủ — không có gì để dựng lại bảng.', truong='phien')
    if po.manifest is None:
        raise LoiApi(422, DU_LIEU_SAI, f'Phiên "{ma_phien}" thiếu manifest trên máy chủ — không dựng lại bảng được.', truong='phien')
    phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{dia_ban.id}:{ma_phien}'})
    if mo := viec_ocr_mo(phien, dia_ban.id, ma_phien):
        raise LoiApi(409, V.DA_CO, 'Phiên này đang có việc OCR chờ hoặc đang chạy — chờ xong (hoặc hủy) rồi xếp lại.', hien_tai=V.ra_viec(mo[0]))
    loai = 'ddk' if ma_phien.startswith(cfg.PHIEN_DDK_TIEN_TO) else 'gcn'
    tham_so = {'chi_tao_ra_soat': True, 'don_vi': str((po.manifest or {}).get('don_vi') or ''), 'loai': loai, 'ma_phien': ma_phien,
               'ghi_de': False, 'ocr_lai': [], 'ke_ca_da_lam': False}
    return V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_OCR, tham_so, po.id, f'ocr:{ma_phien}')


DANG_EP_CHAY_LAI = 'dang_ep_chay_lai'     # 423 — phiên có việc OCR Ép chạy lại đang chờ / đang chạy


def ep_chay_lai_dang_mo(phien, po):
    """Việc OCR *Ép chạy lại* (ghi_de) đang chờ / đang chạy trên phiên `po`, hoặc None. Đây là trường hợp DUY NHẤT phải chặn rà soát
    trong lúc có việc chạy: lúc máy thợ báo xong, mọi bảng của phiên bị đổi tên thành `…_cu_<giờ>.xlsx` (cat_bang_cu) và bảng mới được
    dựng lại từ đầu — phần vừa rà soát sẽ nằm lại ở bảng cũ, bảng chia ra sẽ gộp nhầm vào dòng vừa OCR lại. OCR thường (thêm hồ sơ mới,
    OCR lại vài hồ sơ) áp kết quả theo từng ô (ap_bang), Bước 5 và ghi sổ nền chỉ đọc một bản chụp: không cần chặn."""
    return phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == po.dia_ban_id, M.Viec.loai == LOAI_OCR, M.Viec.khoa_trung == f'ocr:{po.ma}',
                                              M.Viec.trang_thai.in_(V.DANG_MO), M.Viec.tham_so['ghi_de'].astext == 'true')
                         .order_by(M.Viec.id.desc()).limit(1)).scalar()


def cau_ep_chay_lai(v):
    """Câu cho người rà soát khi phiên đang có việc Ép chạy lại `v`."""
    dau = 'Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại)' if v.trang_thai == 'dang_lam' else         'Phiên này đang chờ máy thợ OCR lại toàn bộ (Ép chạy lại)'
    return dau + ' — xong thì bảng hiện tại được cất thành bảng cũ và có bảng mới. Chờ OCR xong rồi làm trên bảng mới, hoặc hủy việc OCR đó.'


def chan_khi_ep_chay_lai(phien, po, bang=''):
    """Lệnh ghi vào bảng rà soát (lưu / thêm / xóa dòng, chia, ghi kết quả gộp): phiên đang có việc Ép chạy lại → 423. Bảng đã cất
    (`…_cu_…`) không bị thay nữa nên không chặn."""
    if '_cu_' in (bang or ''):
        return
    v = ep_chay_lai_dang_mo(phien, po)
    if v is not None:
        raise LoiApi(423, DANG_EP_CHAY_LAI, cau_ep_chay_lai(v), viec=V.ra_viec(v))


def chuan_hoa_viec_ocr(phien, v):
    """Việc `ocr` do phần Tiếp nhận / Nhập đơn xếp (GĐ6–7: tham_so {nguon, loai_ho_so, thon, ho_so: [{id, ma, tep: [{ten, sha256}]}]} —
    tệp đi kèm việc thay vì nằm sẵn trong bảng nguồn) → ghi các tệp đó vào hồ sơ quét của thôn (<Mã>/<tên>, như máy quản trị chép vào
    dau_vao/ho_so_quet/<thôn>/<Mã>/) rồi đưa tham_so về dạng của xep_ocr. Việc đã đúng dạng thì không làm gì. → True khi đã đổi."""
    ts = dict(v.tham_so or {})
    if ts.get('don_vi') or not ts.get('thon'):
        return False
    cfg, _, _ = SS.loi()
    loai = 'ddk' if ts.get('loai_ho_so') == 'ddk' else 'gcn'
    don_vi = cfg.ten_don_vi(ts['thon'])
    co = dict(phien.execute(select(M.Tep.sha256, M.Tep.co).where(M.Tep.sha256.in_(
        [t['sha256'] for h in ts.get('ho_so') or () for t in h.get('tep') or ()] or ['']))).all())
    cac_tep = [(f'{h["ma"]}/{t["ten"]}', t['sha256'], co.get(t['sha256'], 0)) for h in ts.get('ho_so') or () for t in h.get('tep') or ()]
    kq = HQ.ghi(phien, v.dia_ban_id, loai, don_vi, cac_tep, v.nguoi_tao_id)
    ma_phien = ma_phien_ocr(don_vi, loai)
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == v.dia_ban_id, M.PhienOcr.ma == ma_phien)).scalar()
    v.tham_so = {**ts, 'don_vi': don_vi, 'loai': loai, 'ma_phien': ma_phien, 'ghi_de': False, 'ocr_lai': [], 'ke_ca_da_lam': False}
    if po is not None and v.phien_ocr_id is None:
        v.phien_ocr_id = po.id
    if kq['them'] or kq['thay']:
        dong_bo.phat(phien, 'sua', 'ho_so_quet', v.dia_ban_id, v.dia_ban_id, {'loai': loai, 'don_vi': don_vi, **kq})
    phien.flush()
    return True


# ------------------------------------------------------------------------------------------------------------ gói vùng tạm Bước 4
def _ma_ung_vien(duong):
    """Các mã hồ sơ một file nguồn có thể mang (tên thư mục, mã trong tên file) → tập khóa so (config.khoa_ma_ho_so)."""
    cfg, _, _ = SS.loi()
    from ocr import ingest
    *cha, ten = duong.split('/')
    ung = set(cha)
    ma, _, _, ly_do = ingest.parse_name(ten)
    if ma and not ly_do:
        ung.add(ma)
    return {cfg.khoa_ma_ho_so(x) for x in ung if x}


def dung_goi_ocr(phien, v, goc):
    """Dựng vùng tạm của việc OCR `v` dưới `goc` (cây data/ như máy quản trị) — chỉ JSON / xlsx; PDF máy thợ kéo theo danh sách → nội
    dung _tho.json: {tham_so (đã chuẩn hóa), ma_phien, don_vi, loai, thu_muc_nguon (tương đối goc), nguon {đường dẫn: sha256}, tep [{duong, sha256, co}],
    bang [tên bảng]}. Đồng thời ghi _tho.json vào goc."""
    cfg, _, _ = SS.loi()
    from ocr import ingest
    ts = v.tham_so or {}
    dia_ban = phien.get(M.DiaBan, v.dia_ban_id)
    loai, don_vi, ma_phien = ts.get('loai') or 'gcn', ts['don_vi'], ts['ma_phien']
    goc = Path(goc)
    dd = bo_chay.dung_dia_ban(phien, goc, dia_ban)
    # Chỉ tạo lại bảng rà soát (xep_tao_lai): không cần hồ sơ quét — chỉ JSON hồ sơ + bảng của phiên
    nguon = {} if ts.get('chi_tao_ra_soat') else HQ.doc(phien, dia_ban.id, loai, don_vi)
    if isinstance(ts.get('nhom'), list):              # một lô (chia nhiều máy thợ) / OCR hồ sơ mới (xep_ocr): chỉ nguồn của các hồ sơ đó
        nhom = set(ts['nhom'])
        nguon = {d: x for d, x in nguon.items() if khoa_nhom(d) in nhom}
    thu_muc_nguon = Path(dd[THU_MUC_NGUON[loai]]) / don_vi
    thu_muc_nguon.mkdir(parents=True, exist_ok=True)
    tep = [{'duong': (thu_muc_nguon / d).relative_to(goc).as_posix(), 'sha256': s, 'co': c} for d, (s, c) in nguon.items()]
    khoa_nguon = set().union(*(_ma_ung_vien(d) for d in nguon)) if nguon else set()
    cac_bang = []
    for po in phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id)).scalars():
        td = cfg.thu_muc_dot(po.ma, dot_dir=dd['DOT_DIR'])
        hs = [(h.id, h.ma) for h in phien.execute(select(M.HoSo.id, M.HoSo.ma).where(M.HoSo.phien_ocr_id == po.id))]
        can_pdf = {i: ma for i, ma in hs if cfg.khoa_ma_ho_so(ma) in khoa_nguon}       # bản đã OCR của hồ sơ nguồn: Bước 4 so PDF
        if po.ma == ma_phien:
            if po.manifest is not None:
                bo_chay._ghi_json(td['MANIFEST'], po.manifest)
            if po.tong_ket is not None:
                bo_chay._ghi_json(td['TONG_KET'], po.tong_ket)
            may_doc = bo_chay.ghi_ho_so_json(phien, po, td['DOT'])
            for ten_bang in [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, [])]:
                bo_chay.ghi_bang(phien, po, ten_bang, td['DOT'] / ten_bang, may_doc)
                cac_bang.append(ten_bang)
        elif can_pdf:
            bo_chay.ghi_ho_so_json(phien, po, td['DOT'], chi_ma=list(can_pdf.values()))
        if can_pdf:
            for ma, ten, sha256, co in phien.execute(
                    select(M.HoSo.ma, M.HoSoTep.ten, M.Tep.sha256, M.Tep.co).join(M.HoSoTep, M.HoSoTep.ho_so_id == M.HoSo.id)
                    .join(M.Tep, M.Tep.id == M.HoSoTep.tep_id).where(M.HoSo.id.in_(list(can_pdf)))):
                duong = ingest.thu_muc_ho_so_ket_qua(td['DOT'], ma) / ten
                tep.append({'duong': duong.relative_to(goc).as_posix(), 'sha256': sha256, 'co': co})
    tho = {'viec_id': v.id, 'tham_so': ts, 'ma_dia_ban': dia_ban.ma, 'dia_ban_id': dia_ban.id, 'ma_phien': ma_phien, 'don_vi': don_vi, 'loai': loai,
           'thu_muc_nguon': thu_muc_nguon.relative_to(goc).as_posix(), 'nguon': {d: s for d, (s, _) in nguon.items()}, 'tep': tep,
           'bang': cac_bang}
    (goc / FILE_THO).write_text(json.dumps(tho, ensure_ascii=False), encoding='utf-8')
    return tho


# ------------------------------------------------------------------------------------------------------------ áp kết quả
def _phang(trang_thai, ghi_chu, gia_tri, may):
    """Một dòng ở dạng phẳng để so ba chiều theo từng ô: ('t',) trạng thái, ('g',) ghi chú, ('c', cột) ô dữ liệu, ('m', khóa) phần máy."""
    out = {('t',): trang_thai, ('g',): ghi_chu or ''}
    out.update({('c', k): v for k, v in (gia_tri or {}).items()})
    out.update({('m', k): v for k, v in (may or {}).items()})
    return out


def _phang_dong(d):
    return _phang(d.get('_trang_thai'), d.get('_ghi_chu_kiem'), RS.gia_tri_tu_dong(d), RS.may_tu_dong(d))


def _phang_ban_ghi(bg):
    return _phang(bg.trang_thai, bg.ghi_chu, bg.gia_tri, bg.may)


def _ve_ban_ghi(bg, phang):
    bg.trang_thai, bg.ghi_chu = phang[('t',)], phang[('g',)]
    bg.gia_tri = {k[1]: v for k, v in phang.items() if k[0] == 'c' and v is not None}
    bg.may = {k[1]: v for k, v in phang.items() if k[0] == 'm' and v is not None}


def ap_bang(phien, po, ten, them, sua):
    """Áp thay đổi của Bước 4 lên một bảng rà soát trong CSDL. them: [dòng bảng] (dạng RS.dong_tu_json) — thêm nếu ID chưa có; sua:
    [(dòng lúc dựng, dòng sau Bước 4)] — ô đổi ghi khi ô trên máy chủ vẫn bằng lúc dựng. → {'them', 'sua', 'giu_cua_nguoi_khac'}."""
    _, review = RS.loi()
    kq = {'them': 0, 'sua': 0, 'giu_cua_nguoi_khac': 0}
    if sua:
        theo_id = {s['_id']: (t, s) for t, s in sua}
        for bg in phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == ten,
                                                           M.RaSoatDong.ma_dong.in_(list(theo_id))).with_for_update()).scalars():
            truoc, sau = (_phang_dong(x) for x in theo_id[bg.ma_dong])
            hien = _phang_ban_ghi(bg)
            doi = False
            for k in set(truoc) | set(sau):
                if truoc.get(k) == sau.get(k):
                    continue
                if hien.get(k) == truoc.get(k):
                    hien[k], doi = sau.get(k), True
                elif hien.get(k) != sau.get(k):
                    kq['giu_cua_nguoi_khac'] += 1
            if doi:
                _ve_ban_ghi(bg, hien)
                bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, func.now()
                kq['sua'] += 1
    if them:
        da_co = set(phien.execute(select(M.RaSoatDong.ma_dong).where(M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == ten)).scalars())
        for d in them:
            ma_dong, ma = str(d.get('_id') or ''), str(d.get('_ma_ho_so') or '').strip()
            if not ma_dong or not ma or ma_dong in da_co:
                continue
            if d.get('_trang_thai') not in review.STATUSES:
                d['_trang_thai'] = review.STATUS_CHUA
            phien.add(M.RaSoatDong(phien_ocr_id=po.id, bang=ten, ma_dong=ma_dong, ma_ho_so=ma, trang_thai=d['_trang_thai'],
                                   ghi_chu=d.get('_ghi_chu_kiem') or '', gia_tri=RS.gia_tri_tu_dong(d), may=RS.may_tu_dong(d)))
            da_co.add(ma_dong)
            kq['them'] += 1
    phien.flush()
    return kq


def cat_bang_cu(phien, po, luc=None):
    """Ép chạy lại (Bước 4 --ghi-de dời kết quả cũ vào _cu_<giờ>/): các bảng đang có của phiên đổi tên thành <tên>_cu_<giờ>.xlsx — vẫn
    mở được ở Rà soát, như thư mục _cu_ trên máy. → {tên cũ: tên mới}."""
    gio = (luc or datetime.now()).strftime('%Y%m%d_%H%M%S')
    doi = {}
    for b in RS.cac_bang(phien, [po.id]).get(po.id, []):
        if '_cu_' in b['ten']:
            continue
        moi = f'{b["ten"][:-5]}_cu_{gio}.xlsx'
        phien.execute(update(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == b['ten']).values(bang=moi))
        doi[b['ten']] = moi
    return doi


def gop_ba_chieu(goc, cua_lo, hien):
    """Gộp phần một lô đã đổi (goc → cua_lo) vào bản đang có trên máy chủ (hien — các lô khác có thể đã ghi). Dict: theo từng khóa (lô bỏ
    khóa thì bỏ); danh sách: bỏ phần tử lô bỏ, thêm phần tử lô thêm (so cả nội dung — mục manifest, lan_chay); số: cộng phần lô đổi
    (đếm hồ sơ / trang / dòng của tong_ket là cộng dồn theo hồ sơ); còn lại: lấy của lô nếu lô có đổi."""
    if cua_lo == goc:
        return hien
    if hien == goc:
        return cua_lo
    if isinstance(cua_lo, dict) and isinstance(hien, dict) and isinstance(goc, (dict, type(None))):
        goc, out = goc or {}, dict(hien)
        for k in set(goc) | set(cua_lo):
            if k in goc and k in cua_lo and cua_lo[k] == goc[k]:
                continue                                  # lô không đổi khóa này: giữ như đang có
            if k not in cua_lo:
                out.pop(k, None)
            else:
                out[k] = gop_ba_chieu(goc.get(k), cua_lo[k], hien.get(k))
        return out
    if isinstance(cua_lo, list) and isinstance(hien, list) and isinstance(goc, (list, type(None))):
        def khoa(x):
            return json.dumps(x, sort_keys=True, ensure_ascii=False)
        k_goc, k_lo = {khoa(x) for x in goc or ()}, {khoa(x) for x in cua_lo}
        bo = k_goc - k_lo
        out = [x for x in hien if khoa(x) not in bo]
        co = {khoa(x) for x in out}
        return out + [x for x in cua_lo if (k := khoa(x)) not in k_goc and k not in co]
    so = (int, float)
    if isinstance(cua_lo, so) and not isinstance(cua_lo, bool) and all(x is None or (isinstance(x, so) and not isinstance(x, bool))
                                                                     for x in (goc, hien)):
        kq = (hien or 0) + cua_lo - (goc or 0)
        # số thực của tong_ket chỉ có 'giay' của khối 'llm' (số đếm lời gọi model, Bước 4 ghi 1 chữ số lẻ — llm_ocr.cong_dem): làm tròn
        # như nơi ghi, không để nhiễu nhị phân (17.900000000000002)
        return round(kq, 1) if isinstance(kq, float) else kq
    return cua_lo


def gop_tong_ket(goc, cua_lo, hien):
    """gop_ba_chieu cho tong_ket.json, giữ giờ OCR bắt đầu sớm nhất / kết thúc muộn nhất của các lô."""
    out = gop_ba_chieu(goc, cua_lo, hien)
    if isinstance(out, dict) and isinstance(hien, dict) and isinstance(cua_lo, dict):
        for k, chon in (('ocr_bat_dau', min), ('ocr_ket_thuc', max)):
            gt = [x for x in (hien.get(k), cua_lo.get(k)) if isinstance(x, str) and x]
            if gt:
                out[k] = chon(gt)
    return out


def ghi_goc_lo(phien, kho, v):
    """Lúc dựng gói của một lô: cất manifest / tong_ket của phiên ở thời điểm dựng vào kho tệp, ghi sha256 vào tham_so.goc_lo (theo lần
    nhận) — bản gốc để gộp ba chiều khi lô báo xong."""
    po = phien.get(M.PhienOcr, v.phien_ocr_id) if v.phien_ocr_id else None
    than = json.dumps({'manifest': po.manifest if po else None, 'tong_ket': po.tong_ket if po else None}, ensure_ascii=False).encode('utf-8')
    sha = hashlib.sha256(than).hexdigest()
    kho.nhan(sha, [than])
    v.tham_so = {**(v.tham_so or {}), 'goc_lo': {'lan_nhan': v.so_lan_nhan, 'sha256': sha}}


def _goc_lo(v, lan_nhan, kho):
    """Bản gốc manifest / tong_ket của lô (ghi_goc_lo) → dict, hoặc None (việc không chia lô, gói của lần nhận khác, kho không có)."""
    g = (v.tham_so or {}).get('goc_lo') or {}
    if kho is None or not isinstance((v.tham_so or {}).get('nhom'), list) or g.get('lan_nhan') != lan_nhan:
        return None
    try:
        return json.loads(Path(kho.mo(g['sha256'])).read_bytes())
    except Exception:                                  # noqa: BLE001 — mất bản gốc thì ghi thẳng như việc một máy
        return None


def ap_ket_qua_ocr(phien, ai, viec_id, lan_nhan, vao, kho=None):
    """Máy thợ báo xong việc OCR: kiểm máy còn giữ việc (409 mat_viec nếu không), rồi trong CÙNG giao dịch — tổng kết của phiên, các
    bảng rà soát (cắt bảng cũ nếu Ép chạy lại, áp thêm / sửa), thư mục nguồn, nhật ký + sự kiện, báo xong. vao: dict đã kiểm dạng
    (routers/tho.py KetQuaOcr). → Viec."""
    lich_su.dat(phien, ai, nguon='ocr')
    v = V._dang_giu(phien, ai.thiet_bi.id, viec_id, lan_nhan)
    ts = v.tham_so or {}
    from trung_tam import ho_so as HS
    mf, tk = vao.get('manifest'), vao.get('tong_ket')
    if (goc := _goc_lo(v, lan_nhan, kho)) is not None and v.phien_ocr_id:
        # một lô của việc chia nhiều máy thợ: khóa phiên (các lô báo xong lần lượt), gộp phần lô này đổi vào bản đang có
        po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.id == v.phien_ocr_id).with_for_update()).scalar_one()
        if isinstance(mf, dict):
            mf = gop_ba_chieu(goc.get('manifest'), mf, po.manifest)
        if isinstance(tk, dict):
            tk = gop_tong_ket(goc.get('tong_ket'), tk, po.tong_ket)
    po = HS.lay_phien_ocr(phien, v.dia_ban_id, ts['ma_phien'], mf, tk)
    phien.flush()
    if v.phien_ocr_id is None:
        v.phien_ocr_id = po.id
    tom = {'phien': po.ma, 'bang': {}, 'cat_bang_cu': {}}
    if vao.get('thay_bang'):
        tom['cat_bang_cu'] = cat_bang_cu(phien, po)
    for ten, b in (vao.get('bang') or {}).items():
        if not re.fullmatch(r'ra_soat[\w.\-]*\.xlsx', ten) or len(ten) > 200:
            raise LoiApi(422, DU_LIEU_SAI, 'Tên bảng rà soát phải dạng ra_soat….xlsx.', truong='bang')
        them = [RS.dong_tu_json(d) for d in b.get('them') or ()]
        sua = [(RS.dong_tu_json(x['truoc']), RS.dong_tu_json(x['sau'])) for x in b.get('sua') or ()]
        tom['bang'][ten] = ap_bang(phien, po, ten, them, sua)
    ng = vao.get('nguon') or {}
    if ng.get('bo') or ng.get('them'):
        tom['nguon'] = HQ.ap_doi(phien, v.dia_ban_id, ts.get('loai') or 'gcn', ts['don_vi'], [(x['duong'], x['sha256']) for x in ng.get('bo') or ()],
                                 [(x['duong'], x['sha256'], x['co']) for x in ng.get('them') or ()], ai.nguoi.id)
        dong_bo.phat(phien, 'sua', 'ho_so_quet', v.dia_ban_id, v.dia_ban_id, {'loai': ts.get('loai') or 'gcn', 'don_vi': ts['don_vi'], **tom['nguon']})
    if tom['bang'] or tom['cat_bang_cu']:
        dong_bo.phat(phien, 'nhap', 'ra_soat_bang', po.id, v.dia_ban_id, {'phien_ocr_id': po.id, 'phien': po.ma, 'viec_id': v.id,
                                                                             'bang': tom['bang'], 'cat_bang_cu': tom['cat_bang_cu']})
    nhat_ky.ghi(phien, ai, 'tho_ocr', 'phien_ocr', po.id, sau=tom, dia_ban_id=v.dia_ban_id)
    return V.xong(phien, ai.thiet_bi.id, viec_id, lan_nhan, {**(vao.get('ket_qua') or {}), **tom, 'phien_ocr_id': po.id})


# ------------------------------------------------------------------------------------------------------------ việc chạy script trên cây tệp
# Việc mà đầu vào / kết quả là file của địa bàn (trung_tam/tep_dia_ban.py): máy chủ lập KẾ HOẠCH (script, đối số, file kéo về, phạm vi
# đẩy lên), máy thợ kéo file, chạy script không đổi, đẩy file mới / đổi trong phạm vi.
# 18/11/2026: Bước 1 (`buoc_1`) theo cùng kế hoạch nhưng do máy làm việc CỦA MÁY CHỦ chạy ngay (trung_tam/buoc_1.py) — máy thợ không nhận
# nữa (viec.CHI_MAY_CHU); đọc bản đồ DGN (`doc_ban_do`) vẫn ở máy thợ (MicroStation).
LOAI_BUOC_1 = 'buoc_1'
LOAI_BAN_DO = 'doc_ban_do'              # đọc .dgn (MicroStation ở máy thợ) → tờ vào bảng bản đồ của GĐ4 (trung_tam/ban_do.py)
CHAY_TREN_CAY = (LOAI_BUOC_1, LOAI_BAN_DO)
DAT = '{dia_ban}'                       # trong đối số: thư mục địa bàn trong vùng tạm (máy thợ / máy làm việc của máy chủ)
KIEU_BUOC_1 = ('phan_loai', 'tach_thon', 'tach_thon_cu')


LOC_CHU_BUOC_1 = {'co_chu': 'đã có chủ', 'can_quy_chu': 'cần quy chủ'}    # nhãn = hậu tố tên file của script (1_process_land_data.LOC_CHU)
GHI_DE_BUOC_1 = 'ghi_de_buoc1'          # 409 — phiên đã có kết quả Bước 1 mà trang chưa cho người dùng thấy cảnh báo ghi đè


def _loi_gach_dau(gia_tri, ten):
    """Giá trị đứng sau một cờ của script (--dot, --tdp, --da-xu-ly-sheet) mà bắt đầu bằng '-' thì argparse hiểu là cờ khác → câu lỗi
    ('' khi dùng được). Cùng câu với ui/api/chay_buoc.loi_gach_dau của giao diện trên máy (mô-đun của máy chủ 8501, ở đây không nạp)."""
    return f'{ten} không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu.' if str(gia_tri).startswith('-') else ''


def loi_ma_phien_buoc_1(dot):
    """Câu lỗi của một mã phiên Bước 1 ('' khi dùng được) — như ui/api/chay_buoc.phien_excel của giao diện trên máy."""
    cfg, _, _ = SS.loi()
    return cfg.loi_ma_phien(dot) or _loi_gach_dau(dot, 'Mã phiên')


def cac_phien_buoc_1(phien, kho, dia_ban_id):
    """Phiên đã có PHAN_LOAI_DAT.xlsx trong cây tệp của địa bàn (dot/<mã>/phan_loai/) → [(mã phiên, TDP)], file mới nhất trước. TDP đọc
    từ phan_loai.json của phiên bằng paths.tdp_tu_log như giao diện trên máy (kho None / thiếu tệp: TDP '')."""
    from trung_tam import tep_dia_ban as TDB
    cfg = SS.loi()[0]
    from core import paths
    theo = {}
    for duong, x in TDB.doc(phien, dia_ban_id, 'dot/').items():
        m = re.fullmatch(r'dot/([^/]+)/phan_loai/(.+)', duong)
        if not m:
            continue
        p = theo.setdefault(m[1], {'tdp': '', 'moc': ''})
        if m[2] == cfg.PHAN_LOAI_FILE:
            p['moc'] = x['sua_luc']
        elif m[2] == 'phan_loai.json' and kho is not None:
            try:
                p['tdp'] = paths.tdp_tu_log(json.loads(Path(kho.mo(x['sha256'])).read_text(encoding='utf-8')))[0]
            except (OSError, ValueError, AttributeError):          # thiếu tệp trong kho, JSON hỏng / không phải dict: coi như chưa gắn TDP
                pass
    return [(ma, p['tdp']) for ma, p in sorted(theo.items(), key=lambda t: t[1]['moc'], reverse=True) if p['moc']]


def danh_sach_buoc_1(phien, kho, dia_ban):
    """Phiên Bước 1 mà trang Chạy bước Excel của bản web làm việc (22/11/2026 — trang không còn ô phiên): commands.danh_sach_buoc_1 như
    giao diện trên máy, từ phiên Bước 1 mới nhất của từng TDP (bảng phan_loai_thua — phiên mà trang Bản đồ, Tiến độ, Google Sheet danh
    sách phân loại đang theo), rồi phiên trong cây tệp của TDP chưa có ở bảng. `co`: phiên đã có PHAN_LOAI_DAT.xlsx trên máy chủ."""
    RS.loi()
    from core import commands
    bang = phien.execute(select(M.PhanLoaiThua.phien, M.PhanLoaiThua.tdp)
                         .where(M.PhanLoaiThua.dia_ban_id == dia_ban.id, M.PhanLoaiThua.phien != '')
                         .group_by(M.PhanLoaiThua.phien, M.PhanLoaiThua.tdp).order_by(func.min(M.PhanLoaiThua.thu_tu_tdp))).all()
    cay = cac_phien_buoc_1(phien, kho, dia_ban.id)
    co = {ma for ma, _ in cay}
    return [{**d, 'co': d['phien'] in co} for d in commands.danh_sach_buoc_1([*bang, *cay], dia_ban.ten_xa)]


def cac_tdp_buoc_1(phien, kho, dia_ban_id):
    """TDP đã có Bước 1 trên máy chủ (như paths.list_tdp của máy): TDP của các phiên trong cây tệp (mới nhất trước) rồi TDP của bảng
    phan_loai_thua (máy quản trị đẩy lên) — gom theo config.chuan_tdp, giữ tên gặp trước."""
    from trung_tam import ban_do as BDT
    cfg = SS.loi()[0]
    out = {}
    for t in [t for _, t in cac_phien_buoc_1(phien, kho, dia_ban_id)] + BDT.cac_tdp(phien, dia_ban_id):
        if t:
            out.setdefault(cfg.chuan_tdp(t), t)
    return list(out.values())


def ngu_canh_buoc_1(phien, kho, dia_ban, moi=''):
    """Dữ liệu mở trang Chạy bước Excel của bản web — như /api/luong-excel/ngu-canh của giao diện trên máy: danh_sach (phiên, TDP do máy
    chủ tự chọn — danh_sach_buoc_1; từ hai mục thì trang hỏi ô Tổ dân phố), tdp_theo_file (TDP của mục trùng tên file TDP mới `moi`), danh
    sách đã làm của địa bàn trên máy chủ (bảng da_lam — mục 5f)."""
    RS.loi()
    from core import commands
    ds = danh_sach_buoc_1(phien, kho, dia_ban)
    dl, ng = SS.doc_da_lam(phien, dia_ban.id)
    return {'danh_sach': ds, 'tdp_theo_file': commands.tdp_theo_file(ds, moi),
            'da_lam': {'co': dl is not None, 'ten': ng.ten if ng else '', 'sheet': ng.sheet if ng else '',
                       'so_ma': len(dl.ma) if dl else 0, 'so_thua': len(dl.to_thua) if dl else 0}}


def tham_so_buoc_1(phien, dia_ban, kho=None, kieu='phan_loai', dot='', moi='', cu='', da_xu_ly='', da_xu_ly_sheet='', tdp='',
                   loc_chu='tat_ca', da_lam_dia_ban=False):
    """Kiểm lựa chọn của một lần chạy Bước 1 → tham_so của việc (sai → LoiApi 422 kèm `truong`). phan_loai: gộp / lọc / phân loại từ file
    TDP trong cây tệp (moi bắt buộc, cu / da_xu_ly tùy chọn — đường dẫn trong thư mục địa bàn, vd dau_vao/excel/TDP X.xlsx);
    da_lam_dia_ban: lọc thửa đã xử lý bằng danh sách đã làm của địa bàn trên máy chủ (bảng da_lam, mục 5f — gói vùng tạm dựng lại Biểu 1)
    thay cho một file da_xu_ly; tdp gõ tay trùng TDP đã có (khác hoa / thường, cách gõ dấu) → đúng tên đã có. tach_thon / tach_thon_cu:
    tách PHAN_LOAI_DAT.xlsx đã có của phiên theo thôn (loc_chu như --loc-chu)."""
    from trung_tam import tep_dia_ban as TDB
    cfg, _, _ = SS.loi()
    if kieu not in KIEU_BUOC_1:
        raise LoiApi(422, DU_LIEU_SAI, f'Chế độ phải là một trong {", ".join(KIEU_BUOC_1)}.', truong='kieu')
    dot = cfg.nfc(dot or '')
    if not dot or loi_ma_phien_buoc_1(dot):
        raise LoiApi(422, DU_LIEU_SAI, loi_ma_phien_buoc_1(dot) if dot else 'Thiếu mã phiên.', truong='dot')
    if loc_chu not in ('tat_ca', *LOC_CHU_BUOC_1):
        raise LoiApi(422, DU_LIEU_SAI, 'Lọc theo chủ phải là tat_ca, co_chu hoặc can_quy_chu.', truong='loc_chu')
    tham_so = {'kieu': kieu, 'dot': dot}
    if kieu == 'phan_loai':
        if loc_chu != 'tat_ca':
            from trung_tam import cap_dia_ban
            raise LoiApi(422, DU_LIEU_SAI, f'Lọc theo chủ chỉ dùng khi tách theo {cap_dia_ban.thon(dia_ban)}.', truong='loc_chu')
        if da_lam_dia_ban and da_xu_ly:
            raise LoiApi(422, DU_LIEU_SAI, 'Chọn một trong hai: danh sách đã làm của địa bàn hoặc một file Tổng hợp thửa đã xử lý.',
                         truong='da_xu_ly')
        for ten, duong in (('moi', moi), ('cu', cu), ('da_xu_ly', da_xu_ly)):
            if not duong:
                if ten == 'moi':
                    raise LoiApi(422, DU_LIEU_SAI, 'Chọn file TDP mới.', truong='moi')
                continue
            try:
                duong = HQ.chuan_duong(duong)
            except ValueError:
                raise LoiApi(422, DU_LIEU_SAI, f'Đường dẫn file không hợp lệ: {duong}', truong=ten) from None
            if TDB.mot(phien, dia_ban.id, duong) is None:
                raise LoiApi(422, 'chua_co_tep', f'Máy chủ chưa có file {duong} của địa bàn — đưa file lên trước.', truong=ten)
            tham_so[ten] = duong
        sheet = cfg.nfc(da_xu_ly_sheet or '').strip()
        if loi := _loi_gach_dau(sheet, 'Tên sheet đã xử lý'):
            raise LoiApi(422, DU_LIEU_SAI, loi, truong='da_xu_ly_sheet')
        tdp = ' '.join(cfg.nfc(tdp or '').split())
        if tdp:
            if loi := cfg.loi_don_vi(tdp) or _loi_gach_dau(tdp, 'Tên tổ dân phố'):
                raise LoiApi(422, DU_LIEU_SAI, loi.replace('đơn vị OCR', 'tổ dân phố'), truong='tdp')
            tdp = next((t for t in cac_tdp_buoc_1(phien, kho, dia_ban.id) if cfg.chuan_tdp(t) == cfg.chuan_tdp(tdp)), tdp)
        tham_so.update({'da_xu_ly_sheet': sheet, 'tdp': tdp})
        if da_lam_dia_ban:
            if SS.doc_da_lam(phien, dia_ban.id)[1] is None:
                raise LoiApi(422, DU_LIEU_SAI, 'Địa bàn chưa có danh sách đã làm trên máy chủ — chọn một file, hoặc nhờ quản trị viên '
                             'đưa danh sách đã làm của địa bàn lên.', truong='da_xu_ly')
            tham_so['da_lam_dia_ban'] = True
    else:
        if TDB.mot(phien, dia_ban.id, f'dot/{dot}/phan_loai/{cfg.PHAN_LOAI_FILE}') is None:
            raise LoiApi(422, 'chua_co_tep', 'Địa bàn chưa có danh sách phân loại trên máy chủ — chạy Bước 1 chế độ Phân loại trước.', truong='dot')
        tham_so['loc_chu'] = loc_chu
    return tham_so


def canh_bao_buoc_1(phien, dia_ban, ts):
    """Câu cảnh báo trước khi chạy Bước 1 với tham_so `ts` (đã qua tham_so_buoc_1) → ([câu], phiên đã có kết quả Bước 1 sẽ bị ghi đè).
    Cùng câu với ui/core/commands.build_argv của giao diện trên máy, chỉ khác nơi xét là cây tệp của địa bàn trên máy chủ."""
    from trung_tam import tep_dia_ban as TDB
    cfg, _, _ = SS.loi()
    RS.loi()
    from core import commands
    pl = f'dot/{ts["dot"]}/phan_loai/'
    if ts['kieu'] != 'phan_loai':
        from trung_tam import cap_dia_ban
        cu, t = ts['kieu'] == 'tach_thon_cu', cap_dia_ban.thon(dia_ban)              # phường: TDP (28/11/2026)
        ten, loc = ('thôn cũ' if cu else t), LOC_CHU_BUOC_1.get(ts.get('loc_chu'))
        thon = phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == dia_ban.id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars().all()
        warn = []
        thieu = [t.ten for t in thon if not t.to_ban_do]
        if thieu:
            warn.append(f'{cap_dia_ban.thon_dau(dia_ban)} chưa khai tờ bản đồ (không có file): {", ".join(thieu)}')
        duoi = f' phân loại đất - {loc}.xlsx' if loc else ' phân loại đất.xlsx'
        if any(d.endswith(duoi) for d in TDB.doc(phien, dia_ban.id, pl + (cfg.PHAN_LOAI_THEO_THON_CU if cu else cfg.PHAN_LOAI_THEO_THON) + '/')):
            warn.append(f'Đã có file tách theo {ten}' + (f' (chỉ thửa {loc})' if loc else '') + f' — chạy lại ghi đè file của từng {ten}')
        return warn, False
    warn = ['Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên']
    ghi_de = TDB.mot(phien, dia_ban.id, pl + cfg.PHAN_LOAI_FILE) is not None
    if ghi_de:
        warn.append(f'{commands.CAU_GHI_DE_B1} — sẽ bị ghi đè')
        if lech := commands.canh_bao_lech_tdp(ts['moi'], ts['tdp'], dia_ban.ten_xa):
            warn.append(lech)
    if not ts.get('cu'):
        warn.append('Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp')
    if not ts.get('da_xu_ly') and not ts.get('da_lam_dia_ban'):
        warn.append('Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý')
    return warn, ghi_de


def kiem_buoc_1(phien, dia_ban, kho=None, **vao):
    """Kiểm lựa chọn trước khi bấm chạy (như POST /api/luong-excel/kiem-lenh của giao diện trên máy) → {'loi' (câu, '' khi chạy được),
    'truong', 'canh_bao': [câu], 'ghi_de' (phiên đã có kết quả Bước 1 — sẽ bị ghi đè)}. Không ghi gì, không xếp việc."""
    try:
        ts = tham_so_buoc_1(phien, dia_ban, kho, **vao)
    except LoiApi as e:
        return {'loi': e.loi, 'truong': e.chi_tiet.get('truong', ''), 'canh_bao': [], 'ghi_de': False}
    warn, ghi_de = canh_bao_buoc_1(phien, dia_ban, ts)
    return {'loi': '', 'truong': '', 'canh_bao': warn, 'ghi_de': ghi_de}


def xep_buoc_1(phien, ai, dia_ban, kho=None, da_thay_ghi_de=None, **vao):
    """Xếp việc Bước 1 (1_process_land_data.py) — máy làm việc của máy chủ nhận ngay và chạy (trung_tam/buoc_1.py), không qua máy thợ;
    tham số như tham_so_buoc_1. → Viec; một phiên một việc Bước 1 mở (409
    da_co). da_thay_ghi_de (trang gửi mã phiên mà người dùng đã thấy câu "sẽ bị ghi đè", '' = chưa thấy; None = không kiểm — lời gọi
    cũ): phiên đã có kết quả Bước 1 mà chưa thấy cảnh báo (người khác vừa chạy Bước 1 phiên này) → 409 ghi_de_buoc1 kèm `canh_bao`, chưa
    xếp."""
    ts = tham_so_buoc_1(phien, dia_ban, kho, **vao)
    if da_thay_ghi_de is not None:
        warn, ghi_de = canh_bao_buoc_1(phien, dia_ban, ts)
        if ghi_de and da_thay_ghi_de != ts['dot']:
            raise LoiApi(409, GHI_DE_BUOC_1, 'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè (người khác vừa chạy Bước 1) — chưa '
                         'chạy; kiểm lại rồi bấm lần nữa nếu vẫn muốn ghi đè.', canh_bao=warn, phien=ts['dot'])
    return V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_BUOC_1, ts, None, f'excel:{ts["dot"]}')


# ------------------------------------------------------------------------------------------------------------ Bước 0 — Kiểm tra (luồng Excel)
# 17/11/2026: Bước 0 của trang Chạy bước Excel chạy NGAY TRÊN MÁY CHỦ (không qua máy thợ): nó chỉ đọc file đã có trên máy chủ (Excel TDP
# trong cây tệp, Biểu 1 dựng từ bảng da_lam, tên các phiên), vài giây là xong — người dùng không phải chờ một máy thợ đang chạy. Cùng cách
# với Bước 5 trên máy chủ (bo_chay): dựng vùng tạm có cây data/ mà scripts/0_kiem_tra.py đọc rồi chạy script KHÔNG ĐỔI (--luong excel).
HAN_BUOC_0 = 300                        # giây — đọc .xls / file có công thức chưa tính qua LibreOffice mất 10–20 giây mỗi file
_LUOT_BUOC_0 = threading.BoundedSemaphore(2)          # tối đa hai lượt cùng lúc trên máy chủ (LibreOffice nặng)
NHAN_BUOC_0 = 'Bước 0 — Kiểm tra · Luồng Excel đất đai'      # = core.commands.nhan_buoc(0, 'excel') của giao diện trên máy


def dong_nhat_ky(chu, dau=1):
    """Chữ nhật ký (chuỗi, hoặc danh sách dòng) → [{'so', 'chu', 'lop'}] cho LogView.vue (lớp màu theo core.logview.classify như khối Log
    của giao diện trên máy); dau: số thứ tự của dòng đầu."""
    RS.loi()
    from core import logview
    ds = (chu or '').splitlines() if isinstance(chu, str) else list(chu)
    return [{'so': i, 'chu': d, 'lop': logview.classify(d)} for i, d in enumerate(ds, dau)]


def _co(n):
    return f'{n / 1e6:.1f} MB'


def _dung_luong(phien, dia_ban_id):
    """Dòng "Dung lượng địa bàn …" của Bước 0 tính trên máy chủ (vùng tạm chỉ có vài file nên số của script không đúng): đầu vào = cây
    tệp dau_vao/ + hồ sơ quét chờ OCR, các phiên = cây tệp dot/ + file hồ sơ đã OCR, bản đồ = cây tệp ban_do/."""
    tong = {'dau_vao/': 0, 'dot/': 0, 'ban_do/': 0}
    for duong, co in phien.execute(select(M.TepDiaBan.duong, M.Tep.co).join(M.Tep, M.Tep.id == M.TepDiaBan.tep_id)
                                   .where(M.TepDiaBan.dia_ban_id == dia_ban_id)):
        for k in tong:
            if duong.startswith(k):
                tong[k] += co
    tong['dau_vao/'] += int(phien.execute(select(func.coalesce(func.sum(M.Tep.co), 0)).join(M.HoSoQuet, M.HoSoQuet.tep_id == M.Tep.id)
                                          .where(M.HoSoQuet.dia_ban_id == dia_ban_id)).scalar_one())
    tong['dot/'] += int(phien.execute(select(func.coalesce(func.sum(M.Tep.co), 0)).join(M.HoSoTep, M.HoSoTep.tep_id == M.Tep.id)
                                      .join(M.HoSo, M.HoSo.id == M.HoSoTep.ho_so_id).join(M.PhienOcr, M.PhienOcr.id == M.HoSo.phien_ocr_id)
                                      .where(M.PhienOcr.dia_ban_id == dia_ban_id)).scalar_one())
    return tong


def dung_vung_buoc_0(phien, kho, goc, dia_ban, ts):
    """Vùng tạm của Bước 0 dưới `goc` → (đối số của 0_kiem_tra.py, thư mục địa bàn trong vùng tạm). Có: dia_ban.json + thon.json +
    Biểu 1 (bo_chay.dung_dia_ban), các file Excel chọn (chép từ kho tệp), thư mục rỗng của mọi phiên của địa bàn (cây tệp dot/ + phiên OCR — dòng "Phiên đã có"), file RỖNG
    cùng tên với file của phiên đang kiểm (mục [4] chỉ xét có file hay không) và file sổ theo dõi rỗng khi địa bàn đã có sổ trong CSDL
    (dòng "Sổ theo dõi: có …") — không kéo nội dung nào không cần."""
    from trung_tam import tep_dia_ban as TDB
    dd = bo_chay.dung_dia_ban(phien, goc, dia_ban)
    thu_muc = Path(dd['DIA_BAN_PATH']).parent
    doi_so = ['--luong', 'excel', '--dot', ts['dot']]
    for ten, co in (('moi', '--moi'), ('cu', '--cu'), ('da_xu_ly', '--da-xu-ly')):
        if ts.get(ten):
            r = TDB.mot(phien, dia_ban.id, ts[ten])
            dich = thu_muc / ts[ten]
            dich.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(kho.mo(r[1]), dich)          # chép, không liên kết: script chỉ đọc nhưng kho tệp không được phép đổi
            doi_so += [co, str(dich)]
    if ts.get('da_xu_ly') and ts.get('da_xu_ly_sheet'):
        doi_so += ['--da-xu-ly-sheet', ts['da_xu_ly_sheet']]
    if ts.get('da_lam_dia_ban') and (ng := SS.doc_da_lam(phien, dia_ban.id)[1]) is not None:
        doi_so += ['--da-xu-ly', str(Path(dd['INPUT_EXCEL']) / ng.ten), '--da-xu-ly-sheet', ng.sheet]
    cac_phien = {po for po in phien.execute(select(M.PhienOcr.ma).where(M.PhienOcr.dia_ban_id == dia_ban.id)).scalars()}
    for duong in TDB.doc(phien, dia_ban.id, 'dot/'):
        phan = duong.split('/')
        if len(phan) < 3:
            continue
        cac_phien.add(phan[1])
        if phan[1] == ts['dot']:
            (thu_muc / duong).parent.mkdir(parents=True, exist_ok=True)
            (thu_muc / duong).touch()
    for ma in cac_phien:
        (Path(dd['DOT_DIR']) / ma).mkdir(parents=True, exist_ok=True)
    if phien.execute(select(M.TheoDoiThua.id).where(M.TheoDoiThua.dia_ban_id == dia_ban.id).limit(1)).first() is not None:
        Path(dd['THEO_DOI_PATH']).parent.mkdir(parents=True, exist_ok=True)
        Path(dd['THEO_DOI_PATH']).touch()
    return doi_so, thu_muc


def chay_buoc_0(goc, ma_dia_ban, doi_so):
    """Chạy scripts/0_kiem_tra.py trên vùng tạm → (mã thoát, toàn bộ chữ script in ra) — như bo_chay.chay_buoc_5."""
    cfg, _, _ = SS.loi()
    import lenh_rust
    lenh = lenh_rust.lenh(bo_chay.GOC_DU_AN / 'scripts' / '0_kiem_tra.py', doi_so)
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(goc), 'GTDD_DIA_BAN': ma_dia_ban, 'PYTHONIOENCODING': 'utf-8', cfg.KHO_BACKEND_ENV: 'local'}
    try:
        p = subprocess.run(lenh, env=env, cwd=str(bo_chay.GOC_DU_AN), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=HAN_BUOC_0)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode('utf-8', 'replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        return 124, out + f'\n✗ Bước 0 chạy quá {HAN_BUOC_0 // 60} phút — đã dừng.'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def kiem_buoc_0(phien, dia_ban, kho, chay=chay_buoc_0, **vao):
    """Bước 0 — Kiểm tra trước khi chạy (luồng Excel) cho lựa chọn của ô Bước 1 (dot, moi, cu, da_xu_ly, da_xu_ly_sheet, da_lam_dia_ban —
    kiểm như tham_so_buoc_1, sai → 422) → {'nhan', 'ma_thoat', 'giay', 'nhat_ky' [{so, chu, lop}], 'dong_loi' [≤ 3 dòng ✗ cuối],
    'dong_ket_qua' [dòng ✅ cuối], 'so_loi', 'so_canh_bao'}. Chạy đồng bộ trong yêu cầu (vài giây); không ghi gì vào CSDL hay cây tệp.
    Đường dẫn vùng tạm bỏ khỏi nhật ký; dòng "Dung lượng địa bàn" thay bằng số của máy chủ (_dung_luong)."""
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.')
    ts = tham_so_buoc_1(phien, dia_ban, kho, kieu='phan_loai', **{k: vao.get(k, '') for k in ('dot', 'moi', 'cu', 'da_xu_ly', 'da_xu_ly_sheet')},
                        da_lam_dia_ban=bool(vao.get('da_lam_dia_ban')))
    if not _LUOT_BUOC_0.acquire(timeout=60):
        raise LoiApi(503, 'ban', 'Máy chủ đang chạy Bước 0 cho người khác — bấm lại sau ít phút.')
    try:
        with tempfile.TemporaryDirectory(prefix='banin_buoc0_') as tam:
            goc = Path(tam)
            ma_dia_ban, dia_ban_id = dia_ban.ma, dia_ban.id
            doi_so, thu_muc = dung_vung_buoc_0(phien, kho, goc, dia_ban, ts)
            tong = _dung_luong(phien, dia_ban_id)
            phien.rollback()                                    # nhả kết nối CSDL trong lúc script chạy
            csdl.tra_cho(phien)                                 # … và chỗ của cổng: script chạy lâu không chiếm chỗ của yêu cầu khác
            bat_dau = time.monotonic()
            ma, log = chay(goc, ma_dia_ban, doi_so)
            giay = round(time.monotonic() - bat_dau)
    finally:
        _LUOT_BUOC_0.release()
    for duong in (thu_muc, goc):                                # đường dẫn trong vùng tạm → tính từ thư mục địa bàn ("dot/p1")
        for chuoi in dict.fromkeys((str(duong), str(duong).replace('\\', '/'))):
            log = log.replace(chuoi + '\\', '').replace(chuoi + '/', '').replace(chuoi, '')
    dong = []
    for d in log.splitlines():
        if d.startswith('[1] Công cụ'):
            d = re.sub(r', thư mục dự án .*\)$', ')', d)                 # thư mục cài đặt của máy chủ: không cho người dùng xem
        elif d.strip().startswith('✓ Dung lượng địa bàn'):
            d = (d[:len(d) - len(d.lstrip())] + f'✓ Dung lượng địa bàn {ma_dia_ban} trên máy chủ: đầu vào {_co(tong["dau_vao/"])}, các phiên '
                 f'{_co(tong["dot/"])}, bản đồ {_co(tong["ban_do/"])}')
        dong.append(d)
    log = '\n'.join(dong)
    tom = tom_tat_nhat_ky(log)
    ket = [d.strip() for d in dong if d.strip().startswith('✅')]
    return {'nhan': NHAN_BUOC_0, 'ma_thoat': ma, 'giay': giay, 'nhat_ky': dong_nhat_ky(log), 'dong_loi': tom['dong_loi'][-3:],
            'dong_ket_qua': ket[-1:], 'so_loi': sum(1 for d in dong if d.startswith('   ✗')),
            'so_canh_bao': sum(1 for d in dong if d.strip().startswith('⚠'))}


# ------------------------------------------------------------------------------------------------------------ nhật ký chạy trực tiếp
# 17/11/2026: máy thợ gửi dần nhật ký của script trong lúc chạy (theo lô, kèm lần gia hạn — trung_tam/tho.GiuViec), máy chủ giữ phần đuôi
# có trần ở cột viec.nhat_ky_truc_tiep; trang web xem bằng LogView.vue như khối Log của trang trên máy. Máy thợ bản cũ không gửi: trang chỉ
# thấy nhật ký khi việc xong (ket_qua) như trước.
TRAN_DONG_NHAT_KY = 1000                # dòng giữ lại trên máy chủ cho một việc
TRAN_KY_TU_NHAT_KY = 200_000            # tổng số ký tự giữ lại
TRAN_DONG_MOT_LO = 500                  # = trung_tam/tho.TRAN_LO_NHAT_KY — dòng một lần gửi
TRAN_KY_TU_MOT_DONG = 2000


def ghi_nhat_ky_truc_tiep(phien, ai, viec_id, lan_nhan, dau, dong, giay_thue=V.GIAY_THUE_MAC_DINH, tien_do=None, thong_bao=None):
    """Máy thợ đang giữ việc gửi một lô dòng nhật ký (dòng `dau` trở đi, đánh số từ 1 theo lần nhận) — kiêm gia hạn như POST …/gia-han
    (409 mat_viec khi không còn giữ). Lô gửi lại (lỗi mạng) thì bỏ phần đã có; lô hụt dòng (máy thợ bỏ bớt khi dồn quá trần) thì phần đuôi
    bắt đầu lại từ một dòng "…" — số thứ tự các dòng luôn liền nhau. Giữ ≤ TRAN_DONG_NHAT_KY dòng / TRAN_KY_TU_NHAT_KY ký tự cuối. Không phát sự kiện cho nhật ký. → Viec."""
    v = V.gia_han(phien, ai.thiet_bi.id if ai else None, viec_id, lan_nhan, giay_thue, tien_do, thong_bao)   # ai None: máy chủ (buoc_1.py)
    cu = v.nhat_ky_truc_tiep if isinstance(v.nhat_ky_truc_tiep, dict) else {}
    tong, ds = int(cu.get('tong') or 0), list(cu.get('dong') or [])
    moi = [str(d)[:TRAN_KY_TU_MOT_DONG] for d in dong]
    if dau <= tong:                                     # gửi lại: bỏ phần đã nhận
        moi, dau = moi[tong - dau + 1:], tong + 1
    if not moi:
        return v
    if dau > tong + 1:                                  # lô hụt dòng: phần đuôi bắt đầu lại từ một dòng "…" (mang số dau - 1)
        ds = [f'… ({dau - tong - 1} dòng nhật ký không gửi kịp — máy thợ bỏ bớt khi in quá nhanh)']
    ds += moi
    tong = dau + len(moi) - 1
    ds = ds[-TRAN_DONG_NHAT_KY:]
    ky_tu = sum(len(d) for d in ds)
    bo = 0
    while ky_tu > TRAN_KY_TU_NHAT_KY and bo < len(ds) - 1:
        ky_tu -= len(ds[bo])
        bo += 1
    v.nhat_ky_truc_tiep = {'tong': tong, 'dong': ds[bo:]}
    phien.flush()
    return v


def doc_nhat_ky_truc_tiep(v, sau=0):
    """Nhật ký của một việc cho LogView của bản web → {'nguon': 'truc_tiep' (máy thợ đang / đã gửi dần) | 'ket_qua' (việc xong: nhật ký
    cuối trong ket_qua — máy thợ bản cũ, hay việc đã xong) | '' (chưa có), 'tong', 'dau' (số của dòng đầu còn giữ), 'dong' [{so, chu,
    lop}] (chỉ dòng số > sau), 'trang_thai', 'tien_do', 'thong_bao'}."""
    nk = v.nhat_ky_truc_tiep if isinstance(v.nhat_ky_truc_tiep, dict) else {}
    kq = v.ket_qua if isinstance(v.ket_qua, dict) else {}
    chu = '\n\n'.join(x for x in (kq.get('canh_bao'), kq.get('nhat_ky'), kq.get('nhat_ky_chay')) if isinstance(x, str) and x)
    if nk.get('dong') and (v.trang_thai in V.DANG_MO or not chu):     # việc đã kết thúc: nhật ký cuối (đủ tới dòng chót) nếu có
        ds, tong, nguon = list(nk['dong']), int(nk.get('tong') or 0), 'truc_tiep'
    else:
        ds = chu.splitlines()
        tong, nguon = len(ds), 'ket_qua' if ds else ''
    dau = tong - len(ds) + 1
    tu = max(int(sau) + 1, dau)
    return {'nguon': nguon, 'tong': tong, 'dau': dau, 'dong': dong_nhat_ky(ds[tu - dau:], tu), 'trang_thai': v.trang_thai,
            'tien_do': v.tien_do, 'thong_bao': v.thong_bao}


def xep_doc_ban_do(phien, ai, dia_ban, bo, dgn=(), ghi_de=False, so_to=''):
    """Xếp việc đọc bản đồ của bộ `bo` (xuat_ban_do.py --bo, MicroStation ở máy thợ). .dgn lấy từ cây tệp `dau_vao/ban_do/<bộ>/` (dgn:
    chỉ các file này, đường dẫn trong thư mục địa bàn; rỗng = mọi .dgn của bộ; so_to: --to của đúng một file — trang Quản trị → Bộ bản đồ
    đã kiểm). Bộ phải có trên máy chủ (danh sách bộ — GĐ4) → Viec."""
    from trung_tam import tep_dia_ban as TDB
    if phien.execute(select(M.BoBanDo.id).where(M.BoBanDo.dia_ban_id == dia_ban.id, M.BoBanDo.ma == bo,
                                                M.BoBanDo.bo_luc.is_(None))).scalar() is None:
        raise LoiApi(422, DU_LIEU_SAI, f'Chưa có bộ bản đồ "{bo}" trên máy chủ — quản trị viên đẩy danh sách bộ lên trước.', truong='bo')
    co = [d for d in TDB.doc(phien, dia_ban.id, f'dau_vao/ban_do/{bo}/') if d.lower().endswith('.dgn')]
    if dgn:
        thieu = [d for d in dgn if d not in co]
        if thieu:
            raise LoiApi(422, 'chua_co_tep', f'Máy chủ chưa có file {", ".join(thieu[:5])} của bộ — đưa file lên trước.', truong='dgn')
    elif not co:
        raise LoiApi(422, 'chua_co_tep', f'Bộ "{bo}" chưa có file .dgn nào trên máy chủ — báo quản trị viên đưa file .dgn của bộ lên trước.',
                     truong='bo')
    ts = {'bo': bo, 'dgn': list(dgn or ()), 'ghi_de': bool(ghi_de), **({'so_to': str(so_to)} if so_to else {})}
    return V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_BAN_DO, ts, None, f'ban_do:{bo}')


def ke_hoach(phien, v):
    """Kế hoạch của việc chạy script → {'script', 'doi_so' (DAT thay bằng thư mục địa bàn trong vùng tạm), 'keo' [đường dẫn], 'day'
    [tiền tố]}."""
    from trung_tam import tep_dia_ban as TDB
    cfg, _, _ = SS.loi()
    ts = v.tham_so or {}
    if v.loai == LOAI_BAN_DO:
        bo = ts['bo']
        dgn = list(ts.get('dgn') or ()) or [d for d in TDB.doc(phien, v.dia_ban_id, f'dau_vao/ban_do/{bo}/') if d.lower().endswith('.dgn')]
        keo = dgn + ([] if ts.get('ghi_de') else [d for d in TDB.doc(phien, v.dia_ban_id, f'ban_do/{bo}/') if d.endswith('.json')
                                                    and '/raw/' not in d])
        doi_so = (['--bo', bo, '--dgn', *(f'{DAT}/{d}' for d in dgn)] + (['--ghi-de'] if ts.get('ghi_de') else [])
                  + (['--to', str(ts['so_to'])] if ts.get('so_to') else []))
        return {'script': 'xuat_ban_do.py', 'doi_so': doi_so, 'keo': keo, 'day': [f'ban_do/{bo}/'], 'bo_qua': ['*/raw/*', '*.pid']}
    if v.loai != LOAI_BUOC_1:
        raise LoiApi(422, DU_LIEU_SAI, 'Việc này không chạy trên cây tệp.')
    phan_loai = f'dot/{ts["dot"]}/phan_loai/'
    keo = list(TDB.doc(phien, v.dia_ban_id, phan_loai))                # kết quả cũ: tách theo thôn đọc lại; phân loại ghi đè đúng file
    doi_so = ['--dot', ts['dot']]
    if ts['kieu'] == 'phan_loai':
        for ten, co in (('moi', '--moi'), ('cu', '--cu'), ('da_xu_ly', '--da-xu-ly')):
            if ts.get(ten):
                keo.append(ts[ten])
                doi_so += [co, f'{DAT}/{ts[ten]}']
        if ts.get('da_xu_ly_sheet') and ts.get('da_xu_ly'):
            doi_so += ['--da-xu-ly-sheet', ts['da_xu_ly_sheet']]
        if ts.get('da_lam_dia_ban') and (ng := SS.doc_da_lam(phien, v.dia_ban_id)[1]) is not None:
            # danh sách đã làm của địa bàn: gói vùng tạm dựng lại Biểu 1 từ CSDL ở dau_vao/excel/<tên file> (bo_chay.dung_dia_ban)
            doi_so += ['--da-xu-ly', f'{DAT}/dau_vao/excel/{ng.ten}', '--da-xu-ly-sheet', ng.sheet]
        if ts.get('tdp'):
            doi_so += ['--tdp', ts['tdp']]
        keo += list(TDB.doc(phien, v.dia_ban_id, f'ban_do/{cfg.BAN_DO_NHAT_KY_FILE}'))     # quy chủ đã ghi: Bước 1 áp lại sau khi dựng file
    else:
        doi_so += ['--tach-theo-thon-cu' if ts['kieu'] == 'tach_thon_cu' else '--tach-theo-thon']
        if ts.get('loc_chu', 'tat_ca') != 'tat_ca':
            doi_so += ['--loc-chu', ts['loc_chu']]
    return {'script': '1_process_land_data.py', 'doi_so': doi_so, 'keo': list(dict.fromkeys(keo)), 'day': [phan_loai], 'bo_qua': []}


def dung_goi_buoc(phien, v, goc):
    """Gói vùng tạm của việc chạy script: cây data/ của địa bàn (dia_ban.json, thon.json, Biểu 1) + _tho.json {tham_so, ma_dia_ban,
    dia_ban_id, script, doi_so, day, thu_muc_dia_ban (tương đối goc), tep [{duong (tương đối goc), sha256, co}], truoc {đường dẫn
    trong địa bàn: sha256 lúc kéo}}. Đồng thời ghi _tho.json vào goc."""
    from trung_tam import tep_dia_ban as TDB
    goc = Path(goc)
    dia_ban = phien.get(M.DiaBan, v.dia_ban_id)
    dd = bo_chay.dung_dia_ban(phien, goc, dia_ban)
    thu_muc = Path(dd['DIA_BAN_PATH']).parent
    kh = ke_hoach(phien, v)
    tep, truoc = [], {}
    for duong in kh['keo']:
        r = TDB.mot(phien, dia_ban.id, duong)
        if r is None:
            continue
        tep.append({'duong': (thu_muc / duong).relative_to(goc).as_posix(), 'sha256': r[1], 'co': r[2]})
        truoc[duong] = r[1]
    tho = {'viec_id': v.id, 'tham_so': v.tham_so, 'ma_dia_ban': dia_ban.ma, 'dia_ban_id': dia_ban.id, 'script': kh['script'],
           'doi_so': kh['doi_so'], 'day': kh['day'], 'bo_qua': kh['bo_qua'], 'thu_muc_dia_ban': thu_muc.relative_to(goc).as_posix(), 'tep': tep, 'truoc': truoc}
    (goc / FILE_THO).write_text(json.dumps(tho, ensure_ascii=False), encoding='utf-8')
    return tho


def ap_ket_qua_tep(phien, ai, viec_id, lan_nhan, cac_tep, ket_qua, kho=None):
    """Máy thợ (ai None: máy làm việc của máy chủ — Bước 1, trung_tam/buoc_1.py) báo xong việc chạy script: kiểm máy còn giữ việc, file nằm trong phạm vi đẩy của kế hoạch, ghi vào cây tệp (xung đột thì
    sang tên khác), nhật ký + sự kiện `tep_dia_ban`, Bước 1 phân loại thì ghi kết quả của phiên vào bảng phan_loai_thua
    (ghi_phan_loai_sau_buoc_1), xếp luôn Bước 2 (xep_buoc_2_sau_buoc_1) và việc đẩy dữ liệu khi có máy thợ nhận
    (xep_day_len_sau_buoc_1, 28/11/2026), báo xong — một giao dịch. Việc Bước 1 thêm `dong_thong_ke` /
    `dong_loi` (tom_tat_nhat_ky) vào kết quả cho khung kết quả của trang. cac_tep [(đường dẫn, sha256, số byte, sha256 lúc kéo)]."""
    from trung_tam import tep_dia_ban as TDB
    tb = ai.thiet_bi.id if ai else None
    v = V._dang_giu(phien, tb, viec_id, lan_nhan)
    day = ke_hoach(phien, v)['day']
    for duong, *_ in cac_tep:
        if not any(HQ.chuan_duong(duong).startswith(p) for p in day):
            raise LoiApi(422, DU_LIEU_SAI, f'File {duong} nằm ngoài phạm vi kết quả của việc này.', truong='tep')
    kq = TDB.ghi_ket_qua(phien, v.dia_ban_id, cac_tep, ai.nguoi.id if ai else None, v.id)
    tom = {**kq, 'tep': sorted(HQ.chuan_duong(d) for d, *_ in cac_tep)}
    if v.loai == LOAI_BAN_DO:
        tom['to'] = ap_to_ban_do(phien, ai, v, kho, cac_tep)
    if cac_tep:
        nhat_ky.ghi(phien, ai, 'tho_tep', 'dia_ban', v.dia_ban_id, sau={'viec_id': v.id, **tom}, dia_ban_id=v.dia_ban_id)
        dong_bo.phat(phien, 'sua', 'tep_dia_ban', v.dia_ban_id, v.dia_ban_id, {'viec_id': v.id, **tom})
    if v.loai == LOAI_BUOC_1:
        tom.update({k: x for k, x in tom_tat_nhat_ky((ket_qua or {}).get('nhat_ky')).items() if k not in (ket_qua or {})})
    if v.loai == LOAI_BUOC_1 and (v.tham_so or {}).get('kieu') == 'phan_loai' and not (ket_qua or {}).get('ma_thoat'):
        tom['phan_loai'] = ghi_phan_loai_sau_buoc_1(phien, ai, v, kho)
        tom['buoc_2'] = xep_buoc_2_sau_buoc_1(phien, ai, v)
        if (d := xep_day_len_sau_buoc_1(phien, ai, v)) is not None:
            tom['day_len'] = d
    return V.xong(phien, tb, viec_id, lan_nhan, {**(ket_qua or {}), **tom})


def tom_tat_nhat_ky(log):
    """Nhật ký một lần chạy script → {'dong_thong_ke': [dòng sau ✅ cuối], 'dong_loi': [≤ 3 dòng ✗ cuối]} cho khung kết quả của trang —
    đọc bằng tien_trinh.tom_tat_log và thong_bao.dong_log như khung kết quả của giao diện trên máy (ui/api/chay_buoc.ket_qua). Bỏ dòng
    📁 / 📄 (đường dẫn trong vùng tạm của máy thợ — trang đã có bảng file kết quả)."""
    RS.loi()
    from core import thong_bao, tien_trinh
    tt = tien_trinh.tom_tat_log(log or '')
    return {'dong_thong_ke': [d for d in tt['ket_qua'][1:] if not d.startswith(('📁', '📄'))],
            'dong_loi': list(dict.fromkeys(c for c in map(thong_bao.dong_log, tt['loi']) if c))}


def ghi_phan_loai_sau_buoc_1(phien, ai, v, kho):
    """Bước 1 phân loại `v` vừa xong → kết quả của phiên vào bảng phan_loai_thua (trang Tiến độ, trang Bản đồ và app điện thoại đọc bảng
    này), trong cùng giao dịch với báo xong. Làm như lệnh đẩy của máy quản trị (ban_do.doc_may → ap_phan_loai): đọc PHAN_LOAI_DAT.xlsx
    của phiên trong cây tệp bằng BD.nap_gd1, TDP lấy ở phan_loai.json của phiên (paths.tdp_tu_log; không có thì tham_so.tdp), rồi THAY
    phần của TDP đó — phiên vừa chạy là phiên Bước 1 mới nhất của TDP nên đứng đầu (thu_tu_tdp 0, như paths.list_tdp), các TDP khác và
    quy chủ đã đẩy (quy_chu_thua) giữ nguyên, ghi lại bằng chính ap_phan_loai. Tách theo thôn / thôn cũ / lọc chủ không qua đây (không
    đổi danh sách phân loại). → {'so_thua', 'tdp', 'phien', 'canh_bao_nham_so_thua'} (hậu kiểm #1115 luôn có trong kết quả;
    nhật ký/sự kiện tho_buoc_1 chỉ mang canh_bao_nham_so_thua ở cấp ngoài khi so > 0, như các đường import bản đồ/phân loại khác); không đọc được file → {'loi': câu} (việc vẫn xong, bảng giữ như cũ)."""
    from trung_tam import ban_do as BDT
    from trung_tam import tep_dia_ban as TDB
    BD, cfg, paths = BDT.loi()
    dot = v.tham_so['dot']
    thu_muc = f'dot/{dot}/phan_loai/'
    tep = TDB.mot(phien, v.dia_ban_id, thu_muc + cfg.PHAN_LOAI_FILE)
    if tep is None or kho is None:
        return {'loi': 'Máy chủ không có danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.'}
    try:
        dong = BD.nap_gd1(kho.mo(tep[1]))
    except Exception:                                  # noqa: BLE001 — file hỏng kiểu nào cũng không được làm hỏng lượt báo xong của máy thợ
        nhat_ky_may.exception('việc %s: không đọc được danh sách phân loại phiên %s', v.id, dot)
        return {'loi': 'Không đọc được danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.'}
    tdp = ''
    if (log := TDB.mot(phien, v.dia_ban_id, thu_muc + 'phan_loai.json')) is not None:
        try:
            tdp = paths.tdp_tu_log(json.loads(Path(kho.mo(log[1])).read_text(encoding='utf-8')))[0]
        except (OSError, ValueError, AttributeError):
            pass
    tdp = tdp or (v.tham_so.get('tdp') or '')
    db = phien.get(M.DiaBan, v.dia_ban_id)
    phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'phan_loai:{db.id}'})    # hai phiên xong cùng lúc: lần lượt
    khac = {}
    for t, ma_phien, ma, gt in phien.execute(
            select(M.PhanLoaiThua.tdp, M.PhanLoaiThua.phien, M.PhanLoaiThua.ma_to_thua, M.PhanLoaiThua.gia_tri)
            .where(M.PhanLoaiThua.dia_ban_id == db.id).order_by(M.PhanLoaiThua.thu_tu_tdp, M.PhanLoaiThua.id)):
        if cfg.chuan_tdp(t) != cfg.chuan_tdp(tdp):
            khac.setdefault(t, {'tdp': t, 'phien': ma_phien, 'dong': {}})['dong'][ma] = gt
    quy_chu = dict(phien.execute(select(M.QuyChuThua.ma_to_thua, M.QuyChuThua.gia_tri).where(M.QuyChuThua.dia_ban_id == db.id)).all())
    BDT.ap_phan_loai(phien, db, [{'tdp': tdp, 'phien': dot, 'dong': dong}, *khac.values()], quy_chu)
    canh_bao = BDT.canh_bao_nham_so_thua(phien, db)     # hậu kiểm nhầm số thửa (#1115) với phân loại vừa ghi
    kq = {'so_thua': len(dong), 'tdp': tdp, 'phien': dot, 'canh_bao_nham_so_thua': canh_bao}
    BDT.bao_doi(phien, ai, db, 'tho_buoc_1', {'phan_loai': {k: kq[k] for k in ('so_thua', 'tdp', 'phien')}, 'viec_id': v.id,
                                              **({'canh_bao_nham_so_thua': canh_bao} if canh_bao['so'] else {})})
    return kq


def xep_buoc_2_sau_buoc_1(phien, ai, v):
    """Bước 1 phân loại `v` vừa xong → xếp luôn Bước 2 (thêm thửa của phiên vào sổ theo dõi — trung_tam/buoc_2.py) trong cùng giao dịch
    với báo xong; người xếp là người đã xếp Bước 1 (người dùng chốt 16/11/2026, không còn nút "Thêm thửa từ Bước 1"). Tách theo thôn /
    thôn cũ không xếp (không đổi danh sách phân loại của phiên); script Bước 1 thoát lỗi mà vẫn ra file (ket_qua.ma_thoat ≠ 0) cũng
    không. → {'viec_id', 'moi'} (moi False: dùng việc Bước 2 đang chờ của phiên), hoặc None khi phiên không có danh sách phân loại
    trên máy chủ."""
    from trung_tam import buoc_2 as B2
    from trung_tam import tep_dia_ban as TDB
    dot = v.tham_so['dot']
    if TDB.mot(phien, v.dia_ban_id, B2.duong_nguon(dot)) is None:
        return None
    b2, moi = B2.xep(phien, v.nguoi_tao_id, v.dia_ban_id, dot)
    if moi:
        nhat_ky.ghi(phien, ai, 'them', 'viec', b2.id, sau={'loai': b2.loai, 'tham_so': b2.tham_so, 'sau_viec': v.id}, dia_ban_id=v.dia_ban_id)
    return {'viec_id': b2.id, 'moi': moi}


# ------------------------------------------------------------------------------------------------------------ đẩy dữ liệu từ máy quản trị
# 28/11/2026 (docs/ke-hoach-cai-thien.md CN-4): trang Tiến độ chỉ đủ số khi máy quản trị đã chạy lệnh đẩy (trung_tam/day_len.py — sổ bàn
# giao, sổ đơn, bản đồ, báo cáo đã xuất… nằm ở data/ của máy đó). Việc `day_len` nhắm một MÁY THỢ báo nhận loại này và có dữ liệu của
# địa bàn (máy thợ chỉ báo khi máy nó chạy có data/<tỉnh>/<xã>/thon.json, kèm danh sách mã đó — trung_tam/tho.py) — máy thợ chạy
# `python -m trung_tam.day_len <mã> --may-chu <địa chỉ của nó> --keo-khai-bao` trên dữ liệu của chính máy đó, bằng phiên app Bá Nin đã
# đăng nhập ở máy (như chạy tay). Quản trị viên xếp bằng nút ở trang Tiến độ (đẩy cả bản đồ); Bước 1 phân loại xong thì máy chủ tự xếp
# (xep_day_len_sau_buoc_1, không đẩy bản đồ) khi có máy thợ nhận.
LOAI_DAY_LEN = 'day_len'
KHOA_DAY_LEN = 'day_len'                # một việc đẩy dữ liệu mở mỗi địa bàn


def may_tho_day_len(phien, ma, nguoi_id=None, ten_may=''):
    """Máy thợ đang chạy (hỏi việc trong PHUT_HOAT_DONG phút) có báo nhận việc `day_len` và có dữ liệu của địa bàn `ma` (thong_tin.dia_ban —
    máy thợ báo các data/<tỉnh>/<xã>/thon.json của nó) → ThietBi | None: cùng tên máy `ten_may` trước, rồi máy thợ của người `nguoi_id`,
    rồi máy dùng gần nhất."""
    k = (ten_may or '').strip().casefold()
    cac = [tb for tb in phien.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho', M.ThietBi.thu_hoi_luc.is_(None))
                                      .order_by(M.ThietBi.dung_cuoi_luc.desc(), M.ThietBi.id.desc())).scalars()
           if isinstance(tt := tb.thong_tin or {}, dict) and LOAI_DAY_LEN in (tt.get('loai') or []) and ma in (tt.get('dia_ban') or [])
           and _hoat_dong(tb)]
    cac.sort(key=lambda tb: (not (k and k in _ten_cua(tb)), tb.nguoi_dung_id != nguoi_id))
    return cac[0] if cac else None


def xep_day_len(phien, ai, dia_ban, ten_may=''):
    """Quản trị viên xếp việc đẩy dữ liệu của địa bàn từ máy quản trị (nút ở trang Tiến độ) → Viec — đẩy cả bản đồ của máy. Chưa có máy
    thợ nhận (có dữ liệu của địa bàn) → 409 chua_co_may_tho; đang có việc đẩy mở ở địa bàn → 409 da_co (viec.tao)."""
    tb = may_tho_day_len(phien, dia_ban.ma, ai.nguoi.id, ten_may)
    if tb is None:
        raise LoiApi(409, CHUA_CO_MAY_THO, 'Chưa có máy thợ nào nhận việc đẩy dữ liệu đang chạy — máy thợ trên máy quản trị (máy có thư mục '
                     f'data/{dia_ban.ma}/) tự nhận khi chạy bản mới; bật: {CAU_BAT_MAY_THO}.')
    return V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_DAY_LEN, {'ma': dia_ban.ma, 'may_tho': tb.id}, None, KHOA_DAY_LEN)


def xep_day_len_sau_buoc_1(phien, ai, v):
    """Bước 1 phân loại `v` vừa xong → xếp việc đẩy dữ liệu (người xếp = người đã xếp Bước 1, tham_so.tu_dong) khi có máy thợ nhận
    có dữ liệu của địa bàn, trong cùng giao dịch với báo xong. → {'viec_id', 'moi'} (moi False: dùng việc đẩy đang mở), hoặc None khi
    không có máy thợ nhận. Việc tự xếp KHÔNG đẩy bản đồ (tham_so.bo_qua_ban_do → day_len --bo-qua-ban-do): bộ bản đồ gốc từ máy quản trị
    chưa mang dấu sửa trên web, đẩy lên có thể bỏ tờ vừa đọc DGN trên web / thay tờ đọc lại bằng bản cũ của máy (ban_do.py)."""
    db = phien.get(M.DiaBan, v.dia_ban_id)
    tb = may_tho_day_len(phien, db.ma)
    if tb is None:
        return None
    try:
        d = V.tao(phien, v.nguoi_tao_id, db.id, LOAI_DAY_LEN, {'ma': db.ma, 'may_tho': tb.id, 'tu_dong': True, 'bo_qua_ban_do': True},
                  None, KHOA_DAY_LEN)
    except LoiApi as e:
        if e.ma != 'da_co':
            raise
        return {'viec_id': e.chi_tiet['hien_tai']['id'], 'moi': False}
    nhat_ky.ghi(phien, ai, 'them', 'viec', d.id, sau={'loai': d.loai, 'tham_so': d.tham_so, 'sau_viec': v.id}, dia_ban_id=v.dia_ban_id)
    return {'viec_id': d.id, 'moi': True}


# ------------------------------------------------------------------------------------------------------------ đổi tên theo mã GCN
# Người dùng chốt 15/11/2026: thư mục PDF quét (có khi hàng trăm GB) nằm ở MÁY THỢ, không tải lên máy chủ. Máy thợ khai các thư mục gốc
# (tho.py --thu-muc-doi-ten) và báo danh sách thư mục con lên (thiet_bi.thong_tin); người dùng chọn một thư mục trên app → việc
# `doi_ten_doc` nhắm đúng máy đó (tham_so.may_tho) đọc mã, trả kế hoạch + ảnh cắt dòng mã; người dùng duyệt / sửa mã → việc `doi_ten_doi`
# đổi tên tại chỗ, trả kết quả từng file. Lõi đọc / đổi là scripts/doi_ten_gcn.py (như trang Đổi tên theo mã GCN trên máy).
LOAI_DOI_TEN_DOC, LOAI_DOI_TEN_DOI = 'doi_ten_doc', 'doi_ten_doi'


def luu_thong_tin(phien, ai, thong_tin):
    """Máy thợ báo thông tin của nó (loại việc nhận, thư mục đổi tên, tên máy) → lưu vào thiet_bi.thong_tin (chỉ khi đổi). Tên máy /
    tình trạng 9router nó báo lúc hỏi việc (luu_trang_thai) giữ lại khi lần báo này không mang."""
    tb = phien.get(M.ThietBi, ai.thiet_bi.id)
    cu = tb.thong_tin or {}
    thong_tin = {**{k: cu[k] for k in ('ten_may', 'ten_may_nb', 'llm') if k in cu}, **{k: v for k, v in thong_tin.items() if v is not None}}
    if tb.thong_tin != thong_tin:
        tb.thong_tin = thong_tin
        phien.flush()
    return tb


def cac_may_tho_doi_ten(phien):
    """Máy thợ còn hiệu lực có thư mục đổi tên → [{id, ten, dung_cuoi_luc, thu_muc: [{goc, con: [{ten, so_pdf}]}]}]."""
    return [{'id': tb.id, 'ten': tb.ten, 'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'thu_muc': (tb.thong_tin or {}).get('thu_muc_doi_ten') or []}
            for tb in phien.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho', M.ThietBi.thu_hoi_luc.is_(None))
                                    .order_by(M.ThietBi.id)).scalars()
            if (tb.thong_tin or {}).get('thu_muc_doi_ten')]


def _duong_dan_tuyet_doi(d):
    """Đường dẫn thư mục quản trị viên gõ / chọn trên máy của họ → chuỗi đã gọn; không phải đường dẫn tuyệt đối (ổ đĩa, máy trong mạng,
    /…) → 422. Máy thợ tự kiểm lại (thư mục có thật, việc do chính chủ máy thợ xếp) — tho.thu_muc_viec."""
    d = (d or '').strip().strip('"').strip()
    if not d or len(d) > 1000 or any(ord(c) < 32 for c in d) or not (PureWindowsPath(d).is_absolute() or PurePosixPath(d).is_absolute()):
        raise LoiApi(422, DU_LIEU_SAI, r'Đường dẫn thư mục phải đầy đủ, ví dụ D:\Quét\Thôn A.', truong='duong_dan')
    return d


def xep_doi_ten(phien, ai, dia_ban, loai, may_tho, goc, thu_muc='', llm=False, gcn=False, song_song=2, sua=None, doc_lai=False, duong_dan='',
                ten_may=''):
    """Xếp việc đọc mã (`doi_ten_doc`) / đổi tên (`doi_ten_doi`) cho thư mục `<goc>/<thu_muc>` ở máy thợ `may_tho`. Máy thợ không còn / không
    khai thư mục đó → 422. Một thư mục một việc mở (khoa_trung theo máy + thư mục: không đổi tên khi đang đọc). doc_lai (chỉ việc đọc):
    Đọc lại từ đầu — máy thợ bỏ kết quả máy đọc đã nhớ của thư mục rồi đọc lại, mã đã duyệt được giữ.
    18/11/2026: duong_dan — thư mục BẤT KỲ trên máy của quản trị viên (chỉ quản trị viên, 403): việc nhắm máy thợ của chính họ (may_tho
    của họ, không thì máy thợ cùng ten_may / đang chạy — chon_may_tho), máy thợ chỉ nhận khi chính chủ nó xếp. llm (Đối chiếu bằng model
    OCR — gọi 9router): chỉ quản trị viên, và chỉ trên máy thợ của chính họ (422 nếu máy thợ chọn là của người khác)."""
    if llm and loai == LOAI_DOI_TEN_DOC:
        kiem_quyen_llm(ai, 'Đối chiếu bằng model OCR (gọi 9router) chỉ quản trị viên bật được — tắt công tắc đó rồi bấm Đọc mã.')
    if duong_dan:
        kiem_quyen_llm(ai, 'Chọn thư mục bất kỳ trên máy chỉ quản trị viên làm được — chọn thư mục máy thợ đã khai.')
        duong_dan = _duong_dan_tuyet_doi(duong_dan)
        if may_tho:
            tb = phien.get(M.ThietBi, may_tho)
            if tb is None or tb.loai != 'tho' or tb.thu_hoi_luc is not None or tb.nguoi_dung_id != ai.nguoi.id:
                raise LoiApi(422, DU_LIEU_SAI, 'Thư mục trên máy chỉ đổi tên được ở máy thợ của chính bạn.', truong='may_tho')
        else:
            tb, cau = chon_may_tho(phien, ai.nguoi.id, ten_may)
            if tb is None:
                raise LoiApi(409, CHUA_CO_MAY_THO, cau)
        tham_so = {'may_tho': tb.id, 'goc': '', 'thu_muc': '', 'duong_dan': duong_dan, 'gcn': bool(gcn)}
        khoa = f'doi_ten:{tb.id}:@{hashlib.sha256(duong_dan.casefold().encode()).hexdigest()[:24]}'
    else:
        tb = phien.get(M.ThietBi, may_tho)
        if tb is None or tb.loai != 'tho' or tb.thu_hoi_luc is not None:
            raise LoiApi(422, DU_LIEU_SAI, 'Không có máy thợ này (hoặc đã bị thu hồi).', truong='may_tho')
        cac_goc = {g['goc']: g for g in (tb.thong_tin or {}).get('thu_muc_doi_ten') or ()}
        if goc not in cac_goc:
            raise LoiApi(422, DU_LIEU_SAI, f'Máy thợ "{tb.ten}" không khai thư mục "{goc}".', truong='goc')
        thu_muc = (thu_muc or '').strip().strip('/').strip(chr(92))
        if thu_muc and thu_muc not in {c['ten'] for c in cac_goc[goc].get('con') or ()}:
            raise LoiApi(422, DU_LIEU_SAI, f'Thư mục "{goc}" trên máy thợ không có thư mục con "{thu_muc}".', truong='thu_muc')
        tham_so = {'may_tho': tb.id, 'goc': goc, 'thu_muc': thu_muc, 'gcn': bool(gcn)}
        khoa = f'doi_ten:{tb.id}:{goc}/{thu_muc}'
    if llm and loai == LOAI_DOI_TEN_DOC and tb.nguoi_dung_id != ai.nguoi.id:
        raise LoiApi(422, DU_LIEU_SAI, f'Đối chiếu bằng model OCR chỉ chạy trên máy thợ của chính bạn (9router của máy bạn) — "{tb.ten}" là máy '
                     'thợ của người khác; tắt công tắc đó hoặc chọn máy thợ của bạn.', truong='llm')
    if loai == LOAI_DOI_TEN_DOC:
        tham_so.update(llm=bool(llm), song_song=max(1, min(int(song_song or 1), 8)), **({'doc_lai': True} if doc_lai else {}))
    else:
        tham_so['sua'] = {str(k): {kk: vv for kk, vv in (v or {}).items() if kk in ('ma', 'doi')} for k, v in (sua or {}).items()}
    return V.tao(phien, ai.nguoi.id, dia_ban.id, loai, tham_so, None, khoa)


def ke_hoach_doi_ten(v, gcn=False, sua=None):
    """Kế hoạch đổi tên của việc đọc mã / đổi tên đã xong `v`, tính lại theo ô sửa trên bảng (`sua` {khóa dòng: {ma?, doi?}}) và kiểu tên
    (`gcn`) bằng đúng lõi scripts/doi_ten_gcn.py (tinh_lai: trùng tên mới, mã gõ sai dạng, file trùng mã chuyển vào _trung — như trang
    trên máy tính lại ở /api/doi-ten/ke-hoach). Thư mục nằm ở máy thợ, nên dựng từ các dòng kế hoạch máy thợ đã trả (chúng mang đủ khóa
    NEN của lõi) + tên đang có trong _trung. → {bang: [dòng bảng], tom_tat, chu_thich, se_doi, so_tach, xem_truoc}. Việc chưa có kế
    hoạch → 409 chua_co_ke_hoach; kết quả của máy thợ bản trước 17/11/2026 (dòng thiếu khóa NEN) → 409 may_tho_cu."""
    from trung_tam import ra_soat as RS
    RS.loi()
    import doi_ten_gcn as dt
    kq = v.ket_qua or {}
    nen = kq.get('ke_hoach')
    if v.loai not in (LOAI_DOI_TEN_DOC, LOAI_DOI_TEN_DOI) or v.trang_thai != 'xong' or not isinstance(nen, list):
        raise LoiApi(409, 'chua_co_ke_hoach', 'Việc này chưa có kế hoạch đổi tên — bấm Đọc mã.')
    if any(not isinstance(d, dict) or any(k not in d for k in dt.NEN) for d in nen):
        raise LoiApi(409, 'may_tho_cu', 'Kế hoạch này do máy thợ bản cũ lập nên chưa kiểm được trùng tên mới — báo quản trị viên cập nhật máy '
                     'thợ rồi bấm Đọc mã lại.')
    khoa = {d['khoa'] for d in nen}
    kh = dt.tinh_lai(nen, {k: s for k, s in (sua or {}).items() if k in khoa}, gcn, kq.get('trung_da_co') or ())
    bang = [{'ten': d['ten'], 'khoa': d['khoa'], 'tach': d['tach'], 'trang': d['trang'], 'ma_may': d['ma_may'], 'anh': d['anh'], 'doi': d['doi'],
             'ma': d['ma'], 'ten_moi': d['ten_moi'], 'tinh_trang': dt.TEN_TINH_TRANG[d['tinh_trang']], 'khoa_tt': d['tinh_trang'],
             'ghi_chu': d['ghi_chu'], 'doi_duoc': d['tinh_trang'] in dt.DOI_DUOC} for d in kh]
    return {'bang': bang, **dt.tom_tat_ke_hoach(kh)}


def ap_to_ban_do(phien, ai, v, kho, cac_tep):
    """Tờ bản đồ máy thợ vừa đọc (ban_do/<bộ>/<tờ>.json trong kết quả) → bảng to_ban_do của GĐ4 bằng chính hàm nhập của GĐ4
    (ban_do.dong_goi_to + ap_to: JSON gọn nén gzip, tờ không đổi thì bỏ). → {'them', 'sua', 'khong_doi', 'loi': [câu],
    'canh_bao_nham_so_thua'} (hậu kiểm #1115 trên các tờ vừa đọc)."""
    from trung_tam import ban_do as BDT
    db = phien.get(M.DiaBan, v.dia_ban_id)
    bo = v.tham_so['bo']
    kq = {'them': 0, 'sua': 0, 'khong_doi': 0, 'loi': []}
    cac_to = []
    for duong, sha256, *_ in cac_tep:
        p = PurePosixPath(HQ.chuan_duong(duong))
        if p.parent.as_posix() != f'ban_do/{bo}' or p.suffix != '.json' or p.stem.startswith('_'):
            continue
        try:
            tj = json.loads(kho.mo(sha256).read_text(encoding='utf-8'))
            sha, nen = BDT.dong_goi_to(tj)
            kq[BDT.ap_to(phien, db, bo, p.stem, sha, nen, BDT.goc_to(tj))] += 1
            cac_to.append((bo, p.stem))
        except (OSError, ValueError, KeyError, TypeError) as e:
            kq['loi'].append(f'tờ {p.stem}: {type(e).__name__}')
    phien.flush()
    canh_bao = BDT.canh_bao_nham_so_thua(phien, db, cac_to)
    if kq['them'] or kq['sua']:
        BDT.bao_doi(phien, ai, db, 'tho_ban_do', {'bo': bo, 'to': {k: kq[k] for k in ('them', 'sua', 'khong_doi')},
                                                  **({'canh_bao_nham_so_thua': canh_bao} if canh_bao['so'] else {})})
    return {**kq, 'canh_bao_nham_so_thua': canh_bao}
