"""Trang Bản đồ — tab "Bản đồ": xem tờ + thẻ thửa + quy chủ (06-ban-do.md, phần A và B; "Bổ sung sau soát" mục D nhãn [BĐ], [chung]).

Lõi dùng lại nguyên: ui/core/ban_do.py (BD: bộ, Bước 1, trạng thái + màu, ghép hai bộ, GeoJSON), scripts/quy_chu.py (QC: nhật ký
ban_do/nhat_ky_quy_chu.xlsx + luồng ghi nền file phân loại Bước 1, chế độ máy), core/kho_ui (chế độ kho). Trang Streamlit tương ứng:
ui/views/5_ban_do.py. Quản lý bản đồ (bộ, .dgn, đọc) là mục "Bộ bản đồ" của trang Quản trị từ 13/11/2026: quan_tri_ban_do.py (chỉ bản
đầy đủ; bản phát hành chỉ có module này) — dùng chung các hàm đọc ở đây.

- Tờ đang mở dựng từng tờ (GET /to); công tắc "Hiện tất cả tờ" xin lớp chính gọn của nhiều tờ một lần (GET /nhieu-to). Trình duyệt
  không tự tính trạng thái / màu / ghép hai bộ — luật ở BD, có test.
- Nhớ đệm ở máy chủ (dv.nho) theo (file, mtime) / (ID Drive, phiên bản): tờ, từng file phân loại Bước 1 (khóa mtime qua QC.moc_doc: file
  vừa do luồng quy chủ ghi không làm đọc lại), bản gộp theo TDP (đổi TDP không đọc lại file), nhật ký quy chủ, bảng cập nhật trên kho.
- Quy chủ: chỉ ghi ô đã đổi so với giá trị lúc mở thẻ (so bằng T.chuan_so ở máy chủ). Máy: ô đổi mà giá trị hiện có (Bước 1 phủ nhật ký)
  khác giá trị lúc mở thẻ → 409 du_lieu_doi, không ghi (tab / máy khác vừa sửa cùng ô); kho: giá trị kỳ vọng (BD.luu_cap_nhat_kho).
"""

import io
import json
import re
import threading
import time
import zipfile

import config
from core import ban_do as BD
from core import paths, thong_bao
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from api import dinh_danh
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_DOI, FILE_DANG_MO, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

import quy_chu as QC                    # scripts/ trong sys.path qua core.paths

router = APIRouter(prefix='/api/ban-do', tags=['ban-do'])

NHAN_DOC = 'Đọc bản đồ'                 # nhãn việc của runner (trang khác / thanh bên nhận ra việc của trang này theo nhãn)
LOAI_DOC = 'doc_ban_do'
NHO_TO = 40                             # số tờ giữ trong nhớ (mỗi tờ ~150–650 KB JSON)
NHO_CN_KHO_GIAY = 20                    # thông tin bảng CAP_NHAT_THUA trên kho: hỏi lại sau ngần này giây (như _tep_cap_nhat ttl=20)
MUC_QUAN_TRI = 'trang Quản trị, mục Bộ bản đồ'      # nơi quản lý bộ / .dgn / đọc (chỉ quản trị viên — bản phát hành không có trang này)
DOC_LAI = f'quản trị viên đọc lại file .dgn của tờ ở {MUC_QUAN_TRI} (chọn file → Đọc lại)'
LOI_DOC_FILE = (ValueError, OSError, zipfile.BadZipFile, KeyError)
_KHOA_NHO = threading.Lock()
_DANG_TINH = {}                         # (id(dv.nho), khóa nhớ) → [khóa của lượt đang tính, số luồng đang tính / chờ]


def _xbn():
    return paths.load_script('xuat_ban_do_ngam.py')


def _cct():
    return paths.load_script('chuyen_cau_truc_du_lieu.py')


# ------------------------------------------------------------------------------------------------ nhớ đệm nhỏ của trang
def nho(dv, nhom, khoa, ham, toi_da=8):
    """dv.nho[(nhom, khoa)] — tính bằng ham() khi chưa có; mỗi nhóm giữ tối đa toi_da mục (bỏ mục cũ nhất). Khóa luôn gồm file / phiên
    bản; nhớ theo DichVu (mỗi app một gốc dữ liệu) nên không rò giữa hai cây. Hai yêu cầu cùng cần một mục chưa có (mở trang: GET /to và
    GET /can-quy-chu cùng đọc file phân loại Bước 1, mỗi lượt ~6 giây ở Cẩm Lý) thì một luồng tính, luồng kia chờ rồi dùng kết quả —
    không đọc file hai lần; ham() lỗi thì luồng chờ tự tính lại."""
    k = (nhom, khoa)
    kt = (id(dv.nho), k)

    def da_co():
        if k in dv.nho:
            dv.nho[k] = dv.nho.pop(k)       # đưa về cuối: mục vừa dùng bị bỏ sau cùng
            return True
        return False

    with _KHOA_NHO:
        if da_co():
            return dv.nho[k]
        dang = _DANG_TINH.setdefault(kt, [threading.Lock(), 0])
        dang[1] += 1
    try:
        with dang[0]:
            with _KHOA_NHO:
                if da_co():                 # luồng khác vừa tính xong trong lúc chờ
                    return dv.nho[k]
            v = ham()
            with _KHOA_NHO:
                dv.nho[k] = v
                cung = [x for x in list(dv.nho) if isinstance(x, tuple) and x and x[0] == nhom]
                for x in cung[:-toi_da]:
                    dv.nho.pop(x, None)
            return v
    finally:
        with _KHOA_NHO:
            dang[1] -= 1
            if not dang[1]:
                _DANG_TINH.pop(kt, None)


def bo_nho(dv, *nhom):
    with _KHOA_NHO:
        for x in [x for x in list(dv.nho) if isinstance(x, tuple) and x and x[0] in nhom]:
            dv.nho.pop(x, None)


def nho_lay(dv, k, mac_dinh=None):
    with _KHOA_NHO:
        return dv.nho.get(k, mac_dinh)


def nho_dat(dv, k, v):
    with _KHOA_NHO:
        dv.nho[k] = v


def nho_xoa(dv, k):
    with _KHOA_NHO:
        dv.nho.pop(k, None)


_RE_DUONG_DAN = re.compile(r"'?(?:[A-Za-z]:[\\/]|\\\\|/)[^'\n]*?([^\\/'\n]+)'?(?=[\s:;,)]|$)")
_RE_WINERR = re.compile(r'\[(?:WinError|Errno) \d+\]\s*')


def ghi_nen():
    """QC.trang_thai() với câu lỗi đã làm sạch: lõi ghép nguyên OSError ({e}: [WinError …] + đường dẫn tuyệt đối) — chỉ giữ tên file, qua
    thong_bao.cau_loi (không lộ đường dẫn / mã lỗi Windows)."""
    tt = dict(QC.trang_thai())
    if tt.get('loi'):
        loi = _RE_DUONG_DAN.sub(lambda m: m[1], _RE_WINERR.sub('', tt['loi']))
        tt['loi'] = thong_bao.cau_loi(loi)
    return tt


def _kho_ui():
    from core import kho_ui
    return kho_ui


def _khoi_loi():
    from kho.loi import KhoLoi
    return KhoLoi


# ------------------------------------------------------------------------------------------------ bộ, tờ
def cac_bo():
    return BD.cac_bo()


def ten_bo(bo, ma):
    return bo['bo'].get(ma, {}).get('ten', ma or '')


def thu_muc_bo(nc, ma_bo):
    return config.thu_muc_bo_ban_do(ma_bo, nc.dd['INPUT_BAN_DO'], nc.dd['BAN_DO_DIR'])


def to_theo_bo(bo):
    return {m: [str(t) for t in paths.list_ban_do(m)] for m in bo['bo']}


def kiem_bo(ma, bo, truong='bo'):
    """Mã bộ từ trình duyệt → mã có trong bo_ban_do.json của địa bàn (422 nếu không)."""
    return dinh_danh.trong_danh_sach(str(ma or ''), list(bo['bo']), truong, khoa=lambda x: str(x).strip())


# Cách xem "tờ 2 cấp" (12/11/2026): danh sách tờ theo số sau sáp nhập, mỗi tờ lấy bản vẽ từ bộ của xã cũ (BD.to_hai_cap) và mang số tờ
# 2 cấp khi ghép → khóa thửa khớp Bước 1. cach = '' là cách xem theo bộ (bộ chính + bộ so sánh cùng số tờ) như trước.
CACH_HAI_CAP = 'hai_cap'
TEN_HAI_CAP = 'bản đồ các xã cũ'


def quy_doi_to(nc):
    return config.quy_doi_to(nc.dia_ban, nc.dd['DIA_BAN_PATH'])


def ten_xa_cu(nc):
    return [m['ten'] for m in (quy_doi_to(nc) or {}).get('xa_cu', ())]


def tom_tat_bo(nc, bo, theo_bo=None):
    """{'chinh', 'ds': [{'ma', 'ten', 'mau', 'so_to', 'xa_cu'}]} — 'xa_cu': tên xã cũ bộ thuộc về (đã ghi hoặc nhận theo tên), '' = không."""
    theo_bo = theo_bo if theo_bo is not None else to_theo_bo(bo)
    xa = BD.xa_cu_cua_bo(bo, quy_doi_to(nc))
    return {'chinh': bo['chinh'], 'ds': [{'ma': m, 'ten': b['ten'], 'mau': b['mau'], 'so_to': len(theo_bo[m]), 'xa_cu': (xa[m] or {}).get('ten', '')}
                                         for m, b in bo['bo'].items()]}


def hai_cap(nc, bo, theo_bo, cach):
    """cach từ trình duyệt → {tờ 2 cấp: [nguồn]} (cách xem 2 cấp) hoặc {} (theo bộ). cach lạ / địa bàn không có cách xem 2 cấp → 422."""
    if not cach:
        return {}
    hc = BD.to_hai_cap(bo, theo_bo, quy_doi_to(nc)) if cach == CACH_HAI_CAP else {}
    if not hc:
        raise dinh_danh.sai('cach', 'Địa bàn này không có cách xem tờ 2 cấp — tải lại trang.')
    return hc


def to_2_cap(tj, so_to):
    """JSON tờ của bộ xã cũ mang số tờ 2 cấp (bản sao nông — JSON nhớ đệm giữ nguyên)."""
    return {**tj, 'to': so_to_json(so_to)}


def dang_doc(dv):
    """'runner' (việc Đọc bản đồ của runner đang chạy), 'ngam' (lần đọc ngầm xuat_ban_do_ngam.bat), hoặc None."""
    if dv.viec.dang_chay() and dv.viec.runner.label == NHAN_DOC:
        return 'runner'
    try:
        return 'ngam' if _xbn().dang_doc_ngam() else None
    except OSError:
        return None


def nap_to(dv, nc, so_to, ma_bo):
    """JSON tờ của một bộ (nhớ theo file + mtime / ID + phiên bản). Đọc lỗi → tờ rỗng mang 'loi' (câu báo, không traceback)."""
    if nc.tren_kho:
        kho_ui, KhoLoi = _kho_ui(), _khoi_loi()
        try:
            t = kho_ui.tep_to(so_to, ma_bo)
            if t is None:
                return {'to': so_to, 'thua': [], 'loi': 'không có trên kho'}
            return nho(dv, 'bd_to_kho', (t.id, t.phien_ban), lambda: kho_ui.doc_json(t.id), NHO_TO)
        except KhoLoi as e:
            return {'to': so_to, 'thua': [], 'loi': f'không đọc được trên kho ({thong_bao.cau_loi(e)})'}
        except ValueError as e:
            return {'to': so_to, 'thua': [], 'loi': f'không đọc được JSON tờ trên kho ({thong_bao.cau_loi(e)}) — {DOC_LAI}'}
    p = thu_muc_bo(nc, ma_bo)['JSON'] / f'{so_to}.json'
    try:
        st = p.stat()
        return nho(dv, 'bd_to', (str(p), st.st_mtime_ns, st.st_size), lambda: json.loads(p.read_text(encoding='utf-8')), NHO_TO)
    except (ValueError, OSError) as e:
        return {'to': so_to, 'thua': [], 'loi': f'không đọc được {p.name} ({thong_bao.cau_loi(e)}) — file hỏng / chép dở: {DOC_LAI}'}


def khoa_file_to(nc, so_to, ma_bo):
    """Phiên bản file tờ như khóa nhớ của nap_to: máy (đường dẫn, mtime, cỡ), kho (ID, phiên bản); None = không có / đọc lỗi."""
    try:
        if nc.tren_kho:
            t = _kho_ui().tep_to(so_to, ma_bo)
            return ('kho', t.id, t.phien_ban) if t is not None else None
        p = thu_muc_bo(nc, ma_bo)['JSON'] / f'{so_to}.json'
        st = p.stat()
        return (str(p), st.st_mtime_ns, st.st_size)
    except (OSError, _khoi_loi()):
        return None


def so_to_json(so_to):
    return int(so_to) if str(so_to).isdigit() else so_to


# ------------------------------------------------------------------------------------------------ Bước 1 + quy chủ / bảng cập nhật
def nap_gd1(dv, nc, tdp_chon):
    """(gd1 gộp theo TDP, {TDP: phiên Bước 1 mới nhất}, câu lỗi). Đọc từng file nhớ theo file + mốc (máy: QC.moc_doc — file vừa do
    luồng quy chủ ghi thì giữ bản đã đọc, trang phủ nhật ký lên), gộp nhớ theo TDP đang chọn: đổi TDP không đọc lại file nào."""
    dot_theo_tdp = {tdp: ds[0] for tdp, ds in paths.list_tdp(ca_chua_gan=True).items()}
    if not dot_theo_tdp:
        return {}, {}, ''
    ds, khoa = [], []
    try:
        if nc.tren_kho:
            kho_ui = _kho_ui()
            for tdp, m in dot_theo_tdp.items():
                t = kho_ui.tep_phan_loai(m)
                if t:
                    k = (t.id, t.phien_ban, t.kieu)
                    ds.append((tdp, nho(dv, 'bd_gd1_kho', k, lambda t=t: BD.nap_gd1(io.BytesIO(kho_ui.doc_bang(t.id, t.kieu))), 40)))
                    khoa.append((tdp, *k))
        else:
            for tdp, m in dot_theo_tdp.items():
                p = BD.duong_dan_gd1(m)
                moc = QC.moc_doc(p, p.stat().st_mtime)
                ds.append((tdp, nho(dv, 'bd_gd1', (str(p), moc), lambda p=p: BD.nap_gd1(p), 40)))
                khoa.append((tdp, str(p), moc))
    except _khoi_loi() as e:
        return {}, dot_theo_tdp, f'Không đọc được kết quả Bước 1 trên kho: {thong_bao.cau_loi(e)}'
    except LOI_DOC_FILE as e:
        return {}, dot_theo_tdp, f'Không đọc được kết quả Bước 1: {thong_bao.cau_loi(e)}'
    gd1 = nho(dv, 'bd_gop', (nc.dia_ban, tdp_chon, tuple(khoa)), lambda: BD.gop_gd1_theo_tdp(ds, tdp_chon), 4)
    return gd1, dot_theo_tdp, ''


def nap_nhat_ky(dv, nc):
    """Nhật ký quy chủ (chế độ máy) → giá trị mới nhất theo thửa (QC.moi_nhat, mọi TDP); hỏng → 422 câu nêu file."""
    p = nc.dd['BAN_DO_NHAT_KY']
    moc = p.stat().st_mtime_ns if p.exists() else 0
    try:
        return nho(dv, 'bd_nhat_ky', (str(p), moc), lambda: QC.moi_nhat(QC.doc_nhat_ky(p)), 2)
    except (OSError, ValueError) as e:
        raise LoiApi(422, 'nhat_ky_hong', f'Không đọc được nhật ký quy chủ {paths.rel(p)}: {thong_bao.cau_loi(e)}') from None


def ket_noi_kho(dv):
    kho_ui = _kho_ui()
    return nho(dv, 'bd_ket_noi', (kho_ui.moc_dang_nhap(),), BD.ket_noi_kho, 1)


def nap_cap_nhat_kho(dv, nc, lam_moi=False):
    """(TepKho bảng CAP_NHAT_THUA hoặc None, {mã: bản ghi}) — thông tin bảng hỏi lại sau 20 giây; bảng nhớ theo ID + phiên bản; thửa tab
    / tiến trình này vừa lưu phủ lên (khỏi đọc lại cả bảng sau mỗi ô — mỗi ô giữ 2 đọc + 2 ghi Sheets). Lỗi kho → 502 câu nguyên văn."""
    try:
        k, b = ket_noi_kho(dv)
        khoa_tt = ('bd_tep_cn', nc.dia_ban)
        luc, t = nho_lay(dv, khoa_tt, (0.0, None))
        if lam_moi or time.monotonic() - luc > NHO_CN_KHO_GIAY:
            t = k.thong_tin(BD.cap_nhat_tren_kho(nc.dia_ban))
            nho_dat(dv, khoa_tt, (time.monotonic(), t))
        if t is None:
            return None, {}
        cn = nho(dv, 'bd_cn_kho', (t.id, t.phien_ban), lambda: BD.nap_cap_nhat_kho(b, t.id), 2)
    except _khoi_loi() as e:
        raise LoiApi(502, 'loi_kho', f'Không đọc được bảng cập nhật trên kho: {thong_bao.cau_loi(e)}') from None
    vua = nho_lay(dv, ('bd_vua_luu', nc.dia_ban))
    if vua and vua[0] == (t.id, t.phien_ban):
        cn = {**cn, **vua[1]}
    return t, cn


def du_lieu(dv, nc):
    """Mọi thứ cần để ghép tờ / Cần quy chủ / thẻ: {'tdp', 'gd1' (máy: đã phủ nhật ký), 'dot', 'cap_nhat', 'moi_nk' (máy), 'loi_gd1',
    't_cn' (kho), 'moc'}. Lỗi đọc nhật ký / bảng cập nhật → LoiApi (tab Bản đồ dừng ở khung đỏ, tab Quản lý vẫn dùng — D.46).
    'moc': phiên bản dữ liệu ghép (cung_moc) — chính các đối tượng trong nhớ đệm (Bước 1 gộp, nhật ký / mục "vừa lưu" của kho) cùng TDP,
    loi_gd1, bảng cập nhật trên kho: đọc lại / lưu quy chủ là đối tượng mới, bản gọn của lớp tất cả tờ tính lại."""
    tdp = paths.tdp_loc()
    gd1, dot, loi = nap_gd1(dv, nc, tdp)
    out = {'tdp': tdp, 'dot': dot, 'loi_gd1': loi, 'moi_nk': None, 't_cn': None}
    if nc.tren_kho:
        out['t_cn'], out['cap_nhat'] = nap_cap_nhat_kho(dv, nc)
        out['gd1'] = gd1
        t = out['t_cn']
        out['moc'] = (gd1, nho_lay(dv, ('bd_vua_luu', nc.dia_ban)), tdp, loi, (t.id, t.phien_ban) if t is not None else None)
    else:
        moi = nap_nhat_ky(dv, nc)
        out['moi_nk'] = moi
        out['gd1'] = BD.phu_nhat_ky(gd1, moi)
        out['cap_nhat'] = BD.cap_nhat_tu_nhat_ky(moi)
        out['moc'] = (gd1, moi, tdp, loi)
    return out


def cung_moc(a, b):
    """Hai phiên bản dữ liệu ghép (du_lieu 'moc') là một: đối tượng nhớ đệm so bằng `is` (không so cả bảng), chữ / số / bộ so bằng ==,
    bảng rỗng (địa bàn chưa chạy Bước 1: nap_gd1 trả {} mới mỗi lần) là một."""
    return len(a) == len(b) and all(x is y or (isinstance(x, (str, int, tuple)) and x == y) or (isinstance(x, dict) and not x and y == {})
                                    for x, y in zip(a, b))


# ------------------------------------------------------------------------------------------------ tổng quan
def nhan_to(t, bo, theo_bo, tdp, so_thua_to):
    """'81 (cả 2 bộ)' / '82 (chỉ Vũ Xá)' / '81' + ' · N thửa <TDP>' (V:1341–1347)."""
    co = [m for m in bo['bo'] if t in theo_bo[m]]
    phan = '' if len(bo['bo']) < 2 else f' (cả {len(co)} bộ)' if len(co) == len(bo['bo']) else f' (chỉ {", ".join(ten_bo(bo, m) for m in co)})'
    return f'{t}{phan}' + (f' · {so_thua_to.get(str(t), 0)} thửa {tdp}' if tdp else '')


def ds_to(bo, theo_bo):
    return [str(t) for t in paths.sap_xep_to({t for ds in theo_bo.values() for t in ds})]


def nhan_to_hai_cap(t, nguon, tdp, so_thua_to):
    """'236 · Đan Hội 60' / '12 · Cẩm Lý' (tờ cũ cùng số) + ' · N thửa <TDP>'."""
    n = nguon[0]
    return f'{t} · {n["xa_cu"]}' + ('' if n['to_cu'] == t else f' {n["to_cu"]}') + (f' · {so_thua_to.get(str(t), 0)} thửa {tdp}' if tdp else '')


@router.get('/tong-quan')
def tong_quan(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Mở trang: chế độ, bố cục phẳng (máy), bộ + số tờ, danh sách tờ (hợp mọi bộ, nhãn), TDP lọc, có Bước 1, đang đọc, máy đọc .dgn được
    không, gợi ý bộ kế tiếp. Không ghi dữ liệu (chế độ kho: bỏ nhớ danh sách kho khi việc Đọc bản đồ vừa xong — như app.py mỗi lượt)."""
    from ban_do import doc_dgn
    doc_duoc, ly_do = doc_dgn.co_the_doc()
    out = {'dia_ban': nc.dia_ban, 'che_do': 'kho' if nc.tren_kho else 'may', 'doc_duoc': doc_duoc, 'ly_do_khong_doc': ly_do,
           'phang': None, 'loi_kho': '', 'dang_doc': dang_doc(dv), 'so_viec_xong': dv.viec.runner.finished_count()}
    if nc.tren_kho:
        kho_ui = _kho_ui()
        kho_ui.xoa_loi()
        kho_ui.lam_moi_sau_viec(dv.viec.runner)
    else:
        dd = {k: nc.dd[k] for k in ('INPUT_BAN_DO', 'BAN_DO_DIR', 'BAN_DO_BO')}
        ph = _cct().bo_ban_do_phang(dd)
        if ph:
            ma, ten = config.bo_ban_do_mac_dinh(nc.dia_ban, root=dv.root)
            out['phang'] = {'so_dgn': len(ph['dgn']), 'so_to': len(ph['json']), 'ma_bo': ma, 'ten_bo': ten,
                            'thu_muc': f'{paths.rel(nc.dd["INPUT_BAN_DO"])}\\{ma}, {paths.rel(nc.dd["BAN_DO_DIR"])}\\{ma}'}
            return out
    bo = cac_bo()
    if nc.tren_kho:
        out['loi_kho'] = _kho_ui().loi_gan_nhat()
    theo_bo = to_theo_bo(bo)
    tdp = paths.tdp_loc()
    co_b1 = bool(paths.list_tdp(ca_chua_gan=True))
    so_thua_to = {}
    if tdp:
        gd1, _, _ = nap_gd1(dv, nc, tdp)
        for r in gd1.values():
            if not BD.ngoai_pham_vi(r, tdp):
                k = str(r.get('Số tờ bản đồ', ''))
                so_thua_to[k] = so_thua_to.get(k, 0) + 1
    ds = ds_to(bo, theo_bo)
    qd = quy_doi_to(nc)
    da_co_xa = {m['ten'] for m in BD.xa_cu_cua_bo(bo, qd).values() if m}
    goi_y_ten = next((x for x in ten_xa_cu(nc) if x not in da_co_xa), '')      # bộ đặt theo xã cũ: gợi ý xã cũ chưa có bộ nào
    hc, doi_thua = BD.to_hai_cap(bo, theo_bo, qd), BD.to_doi_thua(qd)
    out.update({
        'bo': tom_tat_bo(nc, bo, theo_bo),
        'to': [{'to': t, 'nhan': nhan_to(t, bo, theo_bo, tdp, so_thua_to), 'co_o_bo': [m for m in bo['bo'] if t in theo_bo[m]]} for t in ds],
        'xa_cu': ten_xa_cu(nc),
        'hai_cap': {'to': [{'to': t, 'nhan': nhan_to_hai_cap(t, hc[t], tdp, so_thua_to), 'doi_thua': t in doi_thua,
                            'nguon': [{'bo': n['bo'], 'ten': ten_bo(bo, n['bo']), 'to_cu': n['to_cu'], 'xa_cu': n['xa_cu']} for n in hc[t]]}
                           for t in paths.sap_xep_to(hc)]} if hc else None,
        'tdp': tdp, 'co_buoc_1': co_b1,
        # ô Phạm vi của công tắc Hiện tất cả tờ (14/11/2026): tờ 2 cấp của từng thôn (thon.json "to_ban_do", trang Quản trị mục Tờ bản đồ)
        'to_thon': [{'ten': t, 'to': ds} for t, ds in config.doc_to_thon(nc.dd['THON_PATH']).items()],
        'goi_y_bo': {'ten': goi_y_ten, 'mau': config.BAN_DO_BO_MAU[len(bo['bo']) % len(config.BAN_DO_BO_MAU)]},
        'thu_muc_dgn_chinh': paths.rel(thu_muc_bo(nc, bo['chinh'])['DGN']) if bo['chinh'] and not nc.tren_kho else '',
    })
    return out


# ------------------------------------------------------------------------------------------------ một tờ
@router.get('/to')
def mot_to(so_to: str = Query(...), bo_phu: str = Query(''), cach: str = Query(''), nc: NC = Depends(nc_doc()),
           dv: DichVu = Depends(dich_vu)):
    """Một tờ: lớp bộ chính (thửa ghép Bước 1 + quy chủ, trạng thái, màu) và lớp bộ phụ (chỉ bản vẽ, ghép hai bộ ở máy chủ), khung, tâm,
    bảng màu trạng thái. Tờ không có ở bộ chính vẫn mở được (chỉ lớp bộ phụ). Tờ / bộ ngoài danh sách → 422.
    cach=hai_cap: so_to là tờ 2 cấp — lớp chính là bộ nguồn đầu của tờ (bản vẽ xã cũ mang số tờ 2 cấp nên ghép đúng Bước 1), bo_phu chỉ
    nhận các bộ nguồn còn lại của tờ; kèm 'nguon' (xã cũ + tờ cũ) và 'canh_bao' (tờ đã đánh lại số thửa)."""
    bo = cac_bo()
    if not bo['chinh']:
        raise LoiApi(409, 'chua_co_bo', f'Chưa có bộ bản đồ nào — quản trị viên thêm bộ ở {MUC_QUAN_TRI}.')
    theo_bo = to_theo_bo(bo)
    hc = hai_cap(nc, bo, theo_bo, cach)
    canh_bao, nguon = [], None
    if hc:
        so_to = dinh_danh.trong_danh_sach(str(so_to).strip(), paths.sap_xep_to(hc), 'so_to', khoa=lambda x: str(x).strip())
        ng = hc[so_to]
        chinh, to_chinh = ng[0]['bo'], ng[0]['to_cu']
        to_phu_theo_bo = {n['bo']: n['to_cu'] for n in ng[1:]}
        phu = dinh_danh.trong_danh_sach(str(bo_phu), list(to_phu_theo_bo), 'bo_phu', khoa=lambda x: str(x).strip()) if bo_phu else None
        to_phu = to_phu_theo_bo.get(phu)
        nguon = {'xa_cu': ng[0]['xa_cu'], 'to_cu': to_chinh}
        if so_to in BD.to_doi_thua(quy_doi_to(nc)):
            canh_bao.append(f'Tờ {so_to} đã đánh lại số thửa sau sáp nhập — số thửa trên bản vẽ {ng[0]["xa_cu"]} cũ (tờ {to_chinh}) có thể '
                            'khác Bước 1: kiểm số thửa trước khi quy chủ.')
    else:
        so_to = dinh_danh.trong_danh_sach(str(so_to).strip(), ds_to(bo, theo_bo), 'so_to', khoa=lambda x: str(x).strip())
        chinh = bo['chinh']
        phu = kiem_bo(bo_phu, bo, 'bo_phu') if bo_phu else None
        if phu == chinh:
            raise dinh_danh.sai('bo_phu', 'Bộ so sánh phải khác bộ chính.')
        to_chinh = so_to if so_to in theo_bo[chinh] else None
        to_phu = so_to if phu and so_to in theo_bo[phu] else None
    dl = du_lieu(dv, nc)
    loi = []
    if dl['loi_gd1']:
        loi.append(dl['loi_gd1'])

    def nap(ma_bo, to_file):
        tj = nap_to(dv, nc, to_file, ma_bo)
        if tj.get('loi'):
            loi.append(f'Tờ {to_file} ({ten_bo(bo, ma_bo)}): {tj["loi"]}')
        return to_2_cap(tj, so_to) if hc else tj

    tj = nap(chinh, to_chinh) if to_chinh is not None else {'to': so_to_json(so_to), 'thua': [], 'loi': ''}
    thua = BD.ghep(tj, dl['gd1'], dl['cap_nhat'], dl['tdp'])
    thua_phu = []
    if to_phu is not None:
        thua_phu = BD.ghep(nap(phu, to_phu), {}, {})
        BD.ghep_hai_bo(thua, thua_phu)
    khung = BD.khung_bao_wgs84(thua) or BD.khung_bao_wgs84(thua_phu)
    tam = [(khung[0][0] + khung[1][0]) / 2, (khung[0][1] + khung[1][1]) / 2] if khung else [21.27, 106.1]
    b_chinh = {'ma': chinh, 'ten': ten_bo(bo, chinh), 'mau': bo['bo'][chinh]['mau']}
    b_phu = {'ma': phu, 'ten': ten_bo(bo, phu), 'mau': bo['bo'][phu]['mau']} if thua_phu else None
    # JSONResponse thẳng (json.dumps): toàn kiểu JSON sẵn, khỏi jsonable_encoder của FastAPI đi đệ quy từng tọa độ — ~20 ms / tờ 300 thửa,
    # gần nửa thời gian một tờ; công tắc "Hiện tất cả tờ" xin cả trăm tờ liền
    return JSONResponse({'dia_ban': nc.dia_ban, 'to': so_to, 'bo': {'chinh': b_chinh, 'phu': b_phu}, 'khung': khung, 'tam': tam,
                         'co_o_chinh': to_chinh is not None, 'chinh': BD.geojson(thua, chinh), 'phu': BD.geojson(thua_phu, phu or ''),
                         'mau_trang_thai': BD.TRANG_THAI, 'loi': loi, 'tdp': dl['tdp'], 'cach': CACH_HAI_CAP if hc else '',
                         'nguon': nguon, 'canh_bao': canh_bao})


# ------------------------------------------------------------------------------------------------ nhiều tờ (lớp tất cả tờ)
NHIEU_TO_TOI_DA = 40                    # số tờ một yêu cầu (trang xin từng lô 20 để có tiến độ)
NHO_GON_TOI_DA = 2000                   # số bản gọn giữ trong một lứa (Cẩm Lý: 198 tờ, ~33 MB) — quá thì bỏ cả lứa (file tờ đọc lại nhiều lần)


def lua_gon(dv, nc, dl):
    """Lứa nhớ bản gọn của lớp tất cả tờ (14/11/2026, người dùng: "mỗi lần f5 thì load lâu"): {'moc', 'to': {khóa: bytes JSON một tờ}}
    theo địa bàn. Dữ liệu ghép đổi (Bước 1, nhật ký quy chủ, bảng cập nhật trên kho, TDP — dl['moc']) → bỏ cả lứa, khỏi giữ bản cũ."""
    k = ('bd_gon', nc.dia_ban)
    with _KHOA_NHO:
        g = dv.nho.get(k)
        if g is None or not cung_moc(g['moc'], dl['moc']) or len(g['to']) > NHO_GON_TOI_DA:
            g = dv.nho[k] = {'moc': dl['moc'], 'to': {}}
        return g


def _json(v):
    """Như JSONResponse.render (gọn, giữ chữ Việt)."""
    return json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def geojson_gon(thua):
    """Thửa đã ghép (BD.ghep) → FeatureCollection chỉ gồm thuộc tính lớp tất cả tờ cần: tô màu, lọc, chú thích nổi, nhãn, mở thửa. Giá trị
    từng khóa như BD.geojson (test giữ hai bên khớp) — thẻ thửa lấy đủ thuộc tính ở GET /to khi trang mở tờ đó."""
    feats = []
    for t in thua:
        w = t.get('wgs84')
        if not w:
            continue
        feats.append({'type': 'Feature', 'geometry': {'type': 'Polygon', 'coordinates': [[*w, w[0]]]}, 'properties': {
            'to': t['to'], 'so_thua': t['so_thua'] if t['so_thua'] is not None else '', 'ma_to_thua': t['ma_to_thua'],
            'trang_thai': t['trang_thai'], 'mau': t['mau'], 'tdp': t.get('tdp', ''),
            'chu': t['chu_xac_minh'] or t['chu_gd1'] or t['chu'] or '', 'loai_dat': t['ma_loai_dat'] or '',
            'dien_tich': t['dien_tich'] if t['dien_tich'] is not None else '', 'dien_tich_tinh': t['dien_tich_tinh'],
            'tam_lon': t['tam'][0], 'tam_lat': t['tam'][1], 'da_cap_nhat': t['da_cap_nhat'], 'cap_nhat_luc': t['cap_nhat_luc']}})
    return {'type': 'FeatureCollection', 'features': feats}


@router.get('/nhieu-to')
def nhieu_to(so_to: str = Query(...), cach: str = Query(''), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Lớp tất cả tờ (công tắc "Hiện tất cả tờ"): lớp chính của nhiều tờ một lần, thuộc tính gọn (geojson_gon), không bộ so sánh — so với
    xin từng tờ ở GET /to (Cẩm Lý 198 tờ: 12 giây, 56 MB): phần chuẩn bị chung (bộ, Bước 1, nhật ký) làm một lần mỗi lô, mỗi thửa ít
    thuộc tính hơn. so_to: các số tờ cách nhau dấu phẩy, tối đa NHIEU_TO_TOI_DA; theo bộ: tờ của bộ chính; cach=hai_cap: tờ 2 cấp (bản vẽ
    bộ nguồn đầu, mang số tờ 2 cấp). Tờ ngoài danh sách → 422. Tờ đọc lỗi: thửa rỗng kèm 'loi'.
    Nhớ đệm (lua_gon): mỗi tờ giữ sẵn JSON đã đóng gói theo phiên bản file tờ + tên / màu bộ — F5 không đọc lại file, không ghép, không
    đóng gói (Cẩm Lý 198 tờ, 33 MB: máy chủ ~2,8 → 0,2 giây; F5 tới khi đủ tờ 3,5 → 1,2 giây); tờ đọc lỗi không nhớ."""
    bo = cac_bo()
    if not bo['chinh']:
        raise LoiApi(409, 'chua_co_bo', f'Chưa có bộ bản đồ nào — quản trị viên thêm bộ ở {MUC_QUAN_TRI}.')
    theo_bo = to_theo_bo(bo)
    hc = hai_cap(nc, bo, theo_bo, cach)
    hop_le = [str(t) for t in paths.sap_xep_to(hc)] if hc else theo_bo[bo['chinh']]
    ds = [x.strip() for x in str(so_to).split(',') if x.strip()]
    if not ds or len(ds) > NHIEU_TO_TOI_DA:
        raise dinh_danh.sai('so_to', f'Mỗi lần xin từ 1 đến {NHIEU_TO_TOI_DA} tờ — tải lại trang.')
    ds = [dinh_danh.trong_danh_sach(t, hop_le, 'so_to', khoa=lambda x: str(x).strip()) for t in ds]
    dl = du_lieu(dv, nc)
    g = lua_gon(dv, nc, dl)
    out = []
    for t in ds:
        ma_bo, to_file = (hc[t][0]['bo'], hc[t][0]['to_cu']) if hc else (bo['chinh'], t)
        b_chinh = {'ma': ma_bo, 'ten': ten_bo(bo, ma_bo), 'mau': bo['bo'][ma_bo]['mau']}
        kf = khoa_file_to(nc, to_file, ma_bo)
        khoa = (kf, t, bool(hc), b_chinh['ten'], b_chinh['mau'])
        b = g['to'].get(khoa) if kf else None
        if b is None:
            tj = nap_to(dv, nc, to_file, ma_bo)
            loi = [f'Tờ {to_file} ({ten_bo(bo, ma_bo)}): {tj["loi"]}'] if tj.get('loi') else []
            thua = BD.ghep(to_2_cap(tj, t) if hc else tj, dl['gd1'], dl['cap_nhat'], dl['tdp'])
            b = _json({'dia_ban': nc.dia_ban, 'to': t, 'cach': CACH_HAI_CAP if hc else '', 'bo': {'chinh': b_chinh, 'phu': None},
                       'chinh': geojson_gon(thua), 'loi': loi})
            if kf and not loi:
                g['to'][khoa] = b
        out.append(b)
    return Response(b'{"to":[' + b','.join(out) + b'],"loi_gd1":' + _json(dl['loi_gd1']) + b'}', media_type='application/json')


# ------------------------------------------------------------------------------------------------ thẻ thửa + quy chủ
def _tim_thua(dv, nc, bo, so_to, ma, cach=''):
    """(JSON tờ lớp chính kèm 'ma_bo' = bộ của nó, thửa có mã ma) — tờ / thửa ngoài danh sách → 422 (không đọc / ghi gì). Theo bộ: tờ của
    bộ chính; cach=hai_cap: so_to là tờ 2 cấp, lấy bản vẽ bộ nguồn đầu của tờ, mang số tờ 2 cấp (mã thửa = khóa Bước 1)."""
    theo_bo = to_theo_bo(bo)
    chinh = bo['chinh']
    if not chinh:
        raise LoiApi(409, 'chua_co_bo', f'Chưa có bộ bản đồ nào — quản trị viên thêm bộ ở {MUC_QUAN_TRI}.')
    hc = hai_cap(nc, bo, theo_bo, cach)
    if hc:
        so_to = dinh_danh.trong_danh_sach(str(so_to).strip(), paths.sap_xep_to(hc), 'so_to', khoa=lambda x: str(x).strip())
        chinh = hc[so_to][0]['bo']
        tj = to_2_cap(nap_to(dv, nc, hc[so_to][0]['to_cu'], chinh), so_to)
    else:
        so_to = dinh_danh.trong_danh_sach(str(so_to).strip(), theo_bo[chinh], 'so_to', khoa=lambda x: str(x).strip())
        tj = nap_to(dv, nc, so_to, chinh)
    ma = dinh_danh.nfc(ma)
    t = next((x for x in tj.get('thua') or [] if x.get('so_thua') is not None and BD.ma_to_thua(tj['to'], x['so_thua']) == ma), None)
    if not ma or t is None:
        raise dinh_danh.sai('ma', f'Không có thửa {ma[:30]} trên tờ {so_to} — tải lại trang rồi chọn lại.')
    return {**tj, 'ma_bo': chinh}, t


def _o_kho(cn, chu_b1):
    """Giá trị khởi tạo các cột của bảng cập nhật (kho): bản ghi, chưa có thì tên chủ Bước 1 điền sẵn; giá trị danh mục lạ → trống
    (V:1670–1679)."""
    goc = cn if cn else {'Chủ sử dụng xác minh': chu_b1}
    kt = {c: BD.T.chuan_so(goc.get(c, '')) for c in BD.CAP_NHAT_SUA}
    for c, ds in BD.DROPDOWNS.items():
        if kt[c] not in ds:
            kt[c] = ''
    return kt


def _the(dv, nc, bo, dl, tj, t):
    """Dữ liệu tab Quy chủ của một thửa bộ chính (giá trị khởi tạo ô = giá trị lúc mở thẻ)."""
    ma = BD.ma_to_thua(tj['to'], t['so_thua'])
    g = BD.ghep({'to': tj['to'], 'thua': [t]}, dl['gd1'], dl['cap_nhat'], dl['tdp'])[0]
    r = dl['gd1'].get(ma)
    cn = dl['cap_nhat'].get(ma) or {}
    out = {'ma': ma, 'to': str(tj['to']), 'so_thua': t['so_thua'], 'trang_thai': g['trang_thai'], 'tdp': g['tdp'], 'che_do': 'kho' if nc.tren_kho else 'may',
           'chu_b1': g['chu_gd1'], 'sheet': g['sheet_nguon'], 'ly_do': '', 'sua_luc': cn.get('Cập nhật lúc', ''), 'phien': '',
           'o': {'chu': '', 'ghi_chu': ''}, 'ban_ghi': None, 'ghi_nen': None}
    if g['trang_thai'] == 'TDP khác':
        out['ly_do'] = 'tdp_khac'
    elif nc.tren_kho:
        kt = _o_kho(cn, g['chu_gd1'])
        out['o'] = {'chu': kt['Chủ sử dụng xác minh'], 'ghi_chu': kt['Ghi chú']}
        out['ban_ghi'] = {c: BD.T.chuan_so(cn.get(c, '')) for c in BD.CAP_NHAT_SUA}
    elif r is None:
        out['ly_do'] = 'khong_co_trong_phan_loai'
    else:
        out['phien'] = dl['dot'].get(r.get('TDP', ''), '')
        out['o'] = {'chu': BD.T.chuan_so(r.get('Tên chủ')), 'ghi_chu': BD.T.chuan_so(r.get('Ghi chú'))}
        out['ghi_nen'] = ghi_nen()
    return out


@router.get('/thua')
def the_thua(so_to: str = Query(...), ma: str = Query(...), cach: str = Query(''), nc: NC = Depends(nc_doc()),
             dv: DichVu = Depends(dich_vu)):
    """Mở tab Quy chủ của thẻ thửa: giá trị khởi tạo các ô (máy: cột Tên chủ / Ghi chú của file phân loại đã phủ nhật ký; kho: bản ghi
    CAP_NHAT_THUA, chưa có thì tên chủ Bước 1), lý do không sửa được, sheet / phiên, giờ sửa cuối, trạng thái ghi nền. Không ghi gì.
    cach=hai_cap: so_to là tờ 2 cấp (_tim_thua)."""
    bo = cac_bo()
    tj, t = _tim_thua(dv, nc, bo, so_to, ma, cach)
    return _the(dv, nc, bo, du_lieu(dv, nc), tj, t)


@router.get('/quy-chu/ghi-nen')
def trang_thai_ghi_nen(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Hàng chờ ghi nền file phân loại (chế độ máy): {cho, dang, loi, xong_luc}."""
    return ghi_nen()


class QuyChu(BaseModel):
    so_to: str
    ma: str
    gia_tri: dict[str, str]                 # {'chu': …, 'ghi_chu': …} — ô đang có trên thẻ
    goc: dict[str, str]                     # giá trị các ô lúc mở thẻ (lần nạp gần nhất)
    ban_ghi_goc: dict[str, str] | None = None   # kho: bản ghi CAP_NHAT_THUA lúc mở thẻ (kỳ vọng cho ô đã đổi)
    cach: str = ''                          # 'hai_cap': so_to là tờ 2 cấp (cách xem tờ 2 cấp); '' = tờ của bộ chính


O = {'chu': 'Chủ sử dụng xác minh', 'ghi_chu': 'Ghi chú'}       # ô trên thẻ → nhãn ô
COT_MAY = {'chu': 'Tên chủ', 'ghi_chu': 'Ghi chú'}               # → cột file phân loại Bước 1 (QC.COT_SUA)


def _props(dl, tj, t, bo):
    """Thuộc tính GeoJSON mới của một thửa bộ chính sau khi lưu (trình duyệt vá tại chỗ, giữ đối ứng bộ phụ đang so)."""
    g = BD.ghep({'to': tj['to'], 'thua': [t]}, dl['gd1'], dl['cap_nhat'], dl['tdp'])
    p = BD.geojson(g, tj.get('ma_bo') or bo['chinh'])['features']
    return p[0]['properties'] if p else None


@router.put('/quy-chu')
def quy_chu(than: QuyChu, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Tự lưu một ô quy chủ (không có nút Lưu): chỉ ô đổi so với lúc mở thẻ (so bằng T.chuan_so). Máy: mỗi ô đổi một dòng nhật ký rồi
    xếp ghi nền file phân loại (phiên Bước 1 mới nhất của TDP của thửa); ô đổi mà giá trị hiện có khác lúc mở thẻ → 409 du_lieu_doi, không
    ghi. Kho: ghi CAP_NHAT_THUA kèm giá trị kỳ vọng, ô người khác vừa sửa không bị đè (xung_dot). Hai tab lưu hai thửa: lần lượt."""
    for k in (*than.gia_tri, *than.goc):
        if k not in O:
            raise dinh_danh.sai('gia_tri', f'Ô "{k[:30]}" không sửa được từ bản đồ.')
    with dv.khoa.giu(f'ban_do:quy_chu:{nc.dia_ban}', 'Đang lưu một ô khác — chờ vài giây rồi sửa lại ô.', cho=15):
        bo = cac_bo()
        tj, t = _tim_thua(dv, nc, bo, than.so_to, than.ma, than.cach)
        dl = du_lieu(dv, nc)
        the = _the(dv, nc, bo, dl, tj, t)
        ma = the['ma']
        if the['ly_do'] == 'tdp_khac':
            raise LoiApi(422, 'khong_sua_duoc', f'Thửa thuộc TDP {the["tdp"]} — ngoài phạm vi đang làm. Đổi Thôn / TDP ở ô Địa bàn làm việc đầu trang để cập nhật.')
        if the['ly_do'] == 'khong_co_trong_phan_loai':
            raise LoiApi(422, 'khong_sua_duoc', 'Thửa không có trong file phân loại Bước 1 nên không có dòng để ghi tên chủ — thêm thửa vào '
                         'Excel TDP rồi chạy lại Bước 1.')
        moi = {k: BD.T.chuan_so(v) for k, v in than.gia_tri.items()}
        goc = {k: BD.T.chuan_so(than.goc.get(k, '')) for k in O}
        doi = [k for k in O if k in moi and moi[k] != goc[k]]
        if not doi:
            return {'da_luu': [], 'cau': '', 'the': the, 'thua': None, 'xung_dot': []}
        if nc.tren_kho:
            return _luu_kho(dv, nc, bo, dl, tj, t, the, moi, doi, than.ban_ghi_goc or {})
        return _luu_may(dv, nc, bo, dl, tj, t, the, moi, goc, doi)


def _luu_may(dv, nc, bo, dl, tj, t, the, moi, goc, doi):
    ma = the['ma']
    xd = [{'o': k, 'cot': O[k], 'hien_tai': the['o'][k]} for k in doi if the['o'][k] != goc[k]]
    if xd:
        raise LoiApi(409, DU_LIEU_DOI, '; '.join(f'Không lưu "{x["cot"]}": tab / máy khác vừa sửa — giờ là "{x["hien_tai"]}"' for x in xd)
                     + '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.', xung_dot=xd, the=the)
    r = dl['gd1'][ma]
    tdp, sheet, phien = r.get('TDP', ''), r.get('Sheet nguồn', ''), the['phien']
    p_nk = nc.dd['BAN_DO_NHAT_KY']
    try:
        QC.ghi_nhat_ky(p_nk, [{'TDP': tdp, 'Phiên': phien, 'Sheet': sheet, 'Mã tờ-thửa': ma, 'Cột': COT_MAY[k], 'Cũ': goc[k], 'Mới': moi[k]}
                              for k in doi])
    except PermissionError:
        raise LoiApi(423, FILE_DANG_MO, f'Không ghi được: {p_nk.name} đang mở trong Excel. Đóng Excel rồi sửa lại ô.') from None
    except (OSError, ValueError) as e:
        raise LoiApi(422, 'khong_ghi_duoc', f'Không ghi được nhật ký quy chủ: {thong_bao.cau_loi(e)} — giá trị vẫn còn trong ô, sửa lại ô '
                     'để lưu lại.') from None
    if phien:
        QC.xep_ghi(BD.duong_dan_gd1(phien), p_nk, tdp)
    dl2 = du_lieu(dv, nc)
    the2 = _the(dv, nc, bo, dl2, tj, t)
    cau = f'Đã lưu thửa {ma} — đang ghi vào file phân loại' if phien else f'Đã lưu thửa {ma}'
    return {'da_luu': [O[k] for k in doi], 'cau': cau, 'the': the2, 'thua': _props(dl2, tj, t, bo), 'xung_dot': []}


def _luu_kho(dv, nc, bo, dl, tj, t, the, moi, doi, ban_ghi_goc):
    ma = the['ma']
    cn = dl['cap_nhat'].get(ma) or {}
    kt = _o_kho(cn, the['chu_b1'])                       # ô không đổi / không hiện: giá trị mới nhất
    ghi = {c: (moi[k] if k in doi else kt[c]) for k, c in O.items()}
    ghi = {**{c: kt[c] for c in BD.CAP_NHAT_SUA}, **ghi}
    if not BD.T.chuan_so(ghi['Chủ sử dụng xác minh']) and ghi['Xác minh chủ'] == 'Đã xác minh':
        ghi['Xác minh chủ'] = ''                          # xóa tên chủ của thửa đã xác minh: bỏ luôn xác minh (V:1696–1697)
    loi = BD.kiem_cap_nhat(ghi)
    if loi:
        raise LoiApi(422, 'du_lieu_sai', '; '.join(e + ' — chưa lưu.' for e in loi))
    ky_vong = {**cn, **{O[k]: BD.T.chuan_so((ban_ghi_goc or {}).get(O[k], '')) for k in doi}}
    try:
        k_kho, b_kho = ket_noi_kho(dv)
        rec, kq = BD.luu_cap_nhat_kho(k_kho, b_kho, nc.dia_ban, ma, tj['to'], t['so_thua'], ghi, ky_vong, t=dl['t_cn'])
    except OSError as e:
        raise LoiApi(500, 'khong_ghi_duoc', f'Không ghi được bảng cập nhật: {thong_bao.cau_loi(e)} — giá trị vẫn còn trong ô, sửa lại ô '
                     'để lưu lại.') from None
    except _khoi_loi() as e:
        raise LoiApi(502, 'loi_kho', f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (giá trị vẫn còn trong ô)') from None
    t_cn = dl['t_cn']
    if t_cn and not kq.xung_dot:                          # ghi đủ: phủ bản vừa lưu, không đọc lại cả bảng
        moc = (t_cn.id, t_cn.phien_ban)
        with _KHOA_NHO:
            cu = dv.nho.get(('bd_vua_luu', nc.dia_ban))
            dv.nho[('bd_vua_luu', nc.dia_ban)] = (moc, {**(cu[1] if cu and cu[0] == moc else {}), ma: rec})
        dl['cap_nhat'] = {**dl['cap_nhat'], ma: rec}
    else:                                                 # bảng vừa tạo / có ô không ghi được → đọc lại
        nho_xoa(dv, ('bd_tep_cn', nc.dia_ban))
        bo_nho(dv, 'bd_cn_kho')
        dl = du_lieu(dv, nc)
    xd = [{'cot': x.get('cot', ''), 'ly_do': x.get('ly_do', ''), **({'hien_tai': x['hien_tai']} if 'hien_tai' in x else {})}
          for x in (kq.xung_dot or [])]
    the2 = _the(dv, nc, bo, dl, tj, t)
    cau = f'Đã lưu thửa {ma}' + (' (có ô không lưu — xem cảnh báo)' if xd else '')
    return {'da_luu': [O[k] for k in doi], 'cau': cau, 'the': the2, 'thua': _props(dl, tj, t, bo), 'xung_dot': xd}


# ------------------------------------------------------------------------------------------------ Cần quy chủ
@router.get('/can-quy-chu')
def can_quy_chu(cach: str = Query(''), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Thửa Bước 1 cần quy chủ trong phạm vi TDP (BD.danh_sach_quy_chu): còn / tổng, từng thửa kèm tờ có bản đồ ở bộ nào. Đọc Bước 1 lỗi
    → câu lỗi (không báo nhầm "không còn thửa" — L3). cach=hai_cap: tờ có bản đồ / mở được = các tờ 2 cấp có bản vẽ xã cũ."""
    dl = du_lieu(dv, nc)
    bo = cac_bo()
    theo_bo = to_theo_bo(bo)
    hc = hai_cap(nc, bo, theo_bo, cach)
    to_hc = [str(t) for t in paths.sap_xep_to(hc)]
    tu_ban_do = None if nc.tren_kho else {m for m, d in (dl['moi_nk'] or {}).items() if 'Tên chủ' in d}
    ds = BD.danh_sach_quy_chu(dl['gd1'], dl['cap_nhat'], dl['tdp'], tu_ban_do=tu_ban_do)
    return {'co_buoc_1': bool(dl['dot']), 'loi': dl['loi_gd1'], 'con': sum(1 for r in ds if not r['Đã quy chủ']), 'tong': len(ds),
            'to_co_ban_do': to_hc if hc else ds_to(bo, theo_bo),
            'to_bo_chinh': to_hc if hc else theo_bo.get(bo['chinh'], []) if bo['chinh'] else [],
            'ten_bo_chinh': TEN_HAI_CAP if hc else ten_bo(bo, bo['chinh']),
            'ds': [{'ma': r['Mã tờ-thửa'], 'to': str(r['Tờ']), 'thua': r['Thửa'], 'loai_dat': r['Loại đất'], 'dien_tich': r['Diện tích'],
                    'sheet': r['Sheet'], 'da_quy_chu': r['Đã quy chủ'], 'chu': r['Chủ xác minh']} for r in ds]}


# ------------------------------------------------------------------------------------------------ tìm thửa theo tên chủ
TIM_CHU_TOI_DA = 200


@router.get('/tim-chu')
def tim_chu(q: str = Query(..., max_length=100), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Ô tìm trên bản đồ gõ tên (14/11/2026, người dùng: "cho phép tìm kiếm theo tên … hiển thị ra danh sách các thửa đất với chủ có tên
    như vậy"): thửa Bước 1 của cả xã (mọi TDP) có tên chủ chứa mọi từ đã gõ, không dấu cũng được (BD.tim_theo_chu) — tối đa
    TIM_CHU_TOI_DA dòng theo tờ, thửa kèm 'tong'. Tên đã quy chủ trên bản đồ tính luôn (máy: nhật ký; kho: bảng cập nhật). Trình duyệt
    tự xét tờ nào mở được theo danh sách tờ của cách xem đang chọn. Đọc Bước 1 lỗi → câu lỗi (không báo nhầm "không thấy")."""
    dl = du_lieu(dv, nc)
    ds, tong = BD.tim_theo_chu(dl['gd1'], dl['cap_nhat'], q, TIM_CHU_TOI_DA)
    return {'co_buoc_1': bool(dl['dot']), 'loi': dl['loi_gd1'], 'tong': tong, 'ds': ds}


def can_khong_doc(dv):
    """Đang đọc bản đồ (runner hoặc đọc ngầm) → 423: hai lượt đọc chồng nhau bám chung một MicroStation; bỏ bộ thì dời thư mục bên kia
    đang ghi (V:748–752; khóa ở máy chủ, không nhờ nút bị khóa — 06 B.1 điểm 1)."""
    d = dang_doc(dv)
    if d == 'runner':
        raise LoiApi(423, 'dang_chay_viec', f'Đang đọc bản đồ — chờ xong (hoặc ⏹ Dừng ở {MUC_QUAN_TRI}) rồi làm lại.')
    if d == 'ngam':
        raise LoiApi(423, 'dang_chay_viec', 'Đang có lần đọc bản đồ ngầm (mở bằng xuat_ban_do_ngam.bat) — chờ xong rồi làm lại.')

