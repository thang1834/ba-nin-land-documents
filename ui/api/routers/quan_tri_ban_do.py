"""Trang Quản trị — mục "Bộ bản đồ": bộ bản đồ, file .dgn, đọc bằng MicroStation qua việc nền, dừng, tờ không rõ nguồn, chuyển bố cục
phẳng cũ (06-ban-do.md, phần C; "Bổ sung sau soát" mục D nhãn [QL]). Đến 13/11/2026 là tab "Quản lý bản đồ" của trang Bản đồ (module
ban_do_quan_ly.py, tuyến /api/ban-do/…); người dùng: "chuyển phần quản lý bản đồ vào /quan_tri luôn" và chốt CHỈ QUẢN TRỊ VIÊN — tên
module mang tiền tố mã trang `quan_tri` nên bản phát hành không import (api/trang.module_duoc_gan), file không vào gói (dong_goi.QUAN_TRI):
gói gửi người dùng chỉ xem bản đồ và quy chủ (router ban_do.py). Bảng bộ, danh sách tờ đọc từ GET /api/ban-do/tong-quan dùng chung.

Chốt ở máy chủ (không nhờ nút bị khóa — 06 B.1): mọi lệnh ghi mang ngữ cảnh (nc_ghi → 409 khi tab khác đổi địa bàn: tab cũ bấm Bỏ bộ
không xóa bộ cùng mã của địa bàn mới — lỗi thật T5-101); mã bộ / tên file / tờ đối chiếu danh sách máy chủ tự liệt kê trước khi ghép
đường dẫn; đang đọc (runner hoặc đọc ngầm) → 423 cho mọi lệnh đổi bộ / file / đọc; runner bận việc khác → không lưu .dgn.
Đọc: xuat_ban_do.py (chế độ kho qua chay_tren_kho.py --buoc ban_do) chạy bằng JobService, nhãn 'Đọc bản đồ', loại 'doc_ban_do'; bộ +
tờ dự kiến nằm trong dữ liệu việc ở máy chủ nên ⏹ Dừng từ tab khác / sau F5 vẫn tắt đúng MicroStation và dọn đúng raw dở (L7).
Dừng đi qua /api/viec/dung chung → móc dừng đăng ký ở khoi_tao (không có endpoint dừng riêng; việc này không bao giờ bị runner.stop() trần).
"""

import os
import re
import subprocess
import threading
from pathlib import Path

import config
from core import ban_do as BD
from core import logview, paths, thong_bao
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel

from api import dinh_danh
from api.quyen_quan_tri import can_quan_tri
from api.dich_vu import DichVu, dich_vu
from api.loi import DANG_CHAY_VIEC, DU_LIEU_DOI, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi
from api.routers.ban_do import (LOAI_DOC, NHAN_DOC, _cct, bo_nho, cac_bo, can_khong_doc, dang_doc, kiem_bo, nho, ten_bo, ten_xa_cu,
                                thu_muc_bo, tom_tat_bo)


def _khoa_bo(dv, nc):
    """Khóa theo tên của MỌI thao tác đổi bộ / file / đọc trên địa bàn: kiểm "đang đọc" và làm trong cùng khóa — Bỏ bộ chạy song song
    Đọc lại tất cả không làm bộ vừa bỏ "sống lại" (soát PR #143)."""
    return dv.khoa.giu(f'ban_do:bo:{nc.dia_ban}', 'Đang có thao tác khác trên bộ bản đồ — chờ vài giây rồi làm lại.', cho=10)

# bản đóng gói: chỉ Gmail quản trị viên máy chủ trung tâm (api/quyen_quan_tri.py, 16/11/2026)
router = APIRouter(prefix='/api/quan-tri-ban-do', tags=['quan-tri-ban-do'], dependencies=[Depends(can_quan_tri)])
GIOI_HAN_THAN = {'/api/quan-tri-ban-do/tai-len': 1024 ** 3}  # nhiều file .dgn một lần (file tổng ~12 MB, bộ ~80 MB)
RE_MAU = re.compile(r'^#[0-9a-fA-F]{6}$')
TOI_DA_LOI = 20


def _xb():
    return paths.load_script('xuat_ban_do.py')


def khoi_tao(dv):
    dv.viec.dang_ky_dung(LOAI_DOC, _dung_doc)


def _doc_duoc():
    from ban_do import doc_dgn
    return doc_dgn.co_the_doc()


# ------------------------------------------------------------------------------------------------ bảng file .dgn của một bộ
def _kb(n):
    return f'{n / 1048576:.1f} MB' if n >= 1048576 else f'{n / 1024:.0f} KB'


def _ds_dgn(dv, nc, ma):
    """(file, tờ không rõ nguồn) của bộ — máy: nhớ theo (tên, mtime) mọi .dgn + mọi JSON + số việc đã xong (BD.danh_sach_dgn đọc mọi
    JSON tờ của bộ, Cẩm Lý ~28 MB); kho: từ thuộc tính tờ trên kho, không tải tờ."""
    if nc.tren_kho:
        from core import kho_ui
        return BD.danh_sach_dgn_kho(kho_ui.dgn_kho(ma), kho_ui.to_cua_bo(ma))
    tm = thu_muc_bo(nc, ma)
    a, b = _moc(tm['DGN'], '*.dgn'), _moc(tm['JSON'], '*.json')
    return nho(dv, 'bd_ds_dgn', (str(tm['DGN']), str(tm['JSON']), a, b, dv.viec.runner.finished_count()),
               lambda: BD.danh_sach_dgn(tm['DGN'], tm['JSON']), 6)


def _moc(d, mau):
    """((tên, mtime_ns), …) của các file trong d — file vừa bị dời / xóa giữa lúc liệt kê và stat thì bỏ qua (không 500)."""
    out = []
    for p in sorted(d.glob(mau)) if d.exists() else ():
        try:
            out.append((p.name, p.stat().st_mtime_ns))
        except OSError:
            pass
    return tuple(out)


def _viec_doc(dv):
    """(bộ, [file] | None = mọi file, địa bàn) của việc Đọc bản đồ gần nhất của runner, hoặc (None, None, None)."""
    r = dv.viec.runner
    if r.label != NHAN_DOC or r.started_at is None:
        return None, None, None
    v = dv.viec.viec_hien_tai()
    if v and v.get('loai') == LOAI_DOC:
        du = v.get('du_lieu') or {}
        return du.get('bo'), du.get('file'), du.get('dia_ban')
    bo, ten = BD.viec_doc(r.status().get('argv') or [])
    return bo, ten, None


@router.get('/bo')
def so_file_cua_bo(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Cột File .dgn của bảng bộ: số file .dgn của TỪNG bộ — máy: đếm *.dgn trong thư mục bộ; kho: danh sách .dgn của bộ trên kho (đã
    nhớ). Không đọc tờ (bảng file đầy đủ của một bộ: GET /bo/file)."""
    bo = cac_bo()
    if nc.tren_kho:
        from core import kho_ui
        from kho.loi import KhoLoi
        try:
            return {'so_dgn': {m: len(kho_ui.dgn_kho(m)) for m in bo['bo']}}
        except KhoLoi:
            return {'so_dgn': {}}
    return {'so_dgn': {m: len(_moc(thu_muc_bo(nc, m)['DGN'], '*.dgn')) for m in bo['bo']}}


@router.get('/bo/file')
def bang_file(ma: str = Query(...), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bảng file .dgn của bộ (tám cột đã định dạng), file cần đọc, tờ không rõ nguồn, đường dẫn thư mục bộ (máy) / liên kết Drive (kho)."""
    bo = cac_bo()
    ma = kiem_bo(ma, bo)
    ds, khong_ro = _ds_dgn(dv, nc, ma)
    d = dang_doc(dv)
    viec_bo, viec_file, _ = _viec_doc(dv)
    dang_doc_bo = d == 'runner' and viec_bo == ma
    dong = [{'ten': f['ten'],
             'trang_thai': 'Đang đọc…' if dang_doc_bo and (viec_file is None or f['ten'] in viec_file) else f['trang_thai'],
             'to': ', '.join(f['to']) if len(f['to']) <= 8 else f'{len(f["to"])} tờ: ' + ', '.join(f['to'][:6]) + ' …',
             'so_to': len(f['to']), 'thua': f['so_thua'] or None,
             'doc_luc': f['doc_luc'].replace('T', ' ')[:16] if f['doc_luc'] else '', 'dung_luong': _kb(f['kich_thuoc']),
             'sua_luc': f['sua_luc'].strftime('%Y-%m-%d %H:%M'), 'loi': '; '.join(f['loi'])[:200]} for f in ds]
    from kho.to_ban_do import CAN_DOC
    out = {'ma': ma, 'ten': ten_bo(bo, ma), 'file': dong, 'can_doc': [f['ten'] for f in ds if f['trang_thai'] in CAN_DOC],
           'khong_ro': [{'to': str(t['to']), 'nguon': t['nguon'] or '?'} for t in khong_ro], 'thu_muc': '', 'link': None}
    if nc.tren_kho:
        from core import kho_ui
        from kho.loi import KhoLoi
        try:
            out['link'] = kho_ui.link(kho_ui.logic(nc.dd['BAN_DO_DIR']))
        except KhoLoi:
            out['link'] = None
    else:
        out['thu_muc'] = paths.rel(thu_muc_bo(nc, ma)['DGN'])
    return out


# ------------------------------------------------------------------------------------------------ bộ: tạo / sửa / bộ chính / bỏ
class TaoBo(BaseModel):
    ten: str
    mau: str = ''


class SuaBo(BaseModel):
    ma: str
    ten: str | None = None
    mau: str | None = None
    xa_cu: str | None = None                # tên xã cũ bộ thuộc về (cách xem tờ 2 cấp); '' = không thuộc xã cũ nào; None = giữ nguyên


class MaBo(BaseModel):
    ma: str


def _kiem_mau(mau):
    if mau and not RE_MAU.match(mau):
        raise dinh_danh.sai('mau', 'Màu phải dạng #rrggbb.')
    return mau


def _cau_bo(e):
    if isinstance(e, KeyError):
        return LoiApi(409, DU_LIEU_DOI, 'Bộ này vừa bị bỏ ở tab / máy khác — tải lại trang rồi làm lại.')
    if isinstance(e, ValueError):
        return LoiApi(422, 'du_lieu_sai', thong_bao.cau_loi(e))
    return LoiApi(500, 'khong_ghi_duoc', f'Không ghi được cấu hình bộ: {thong_bao.cau_loi(e)}')


@router.post('/bo')
def tao_bo(than: TaoBo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """＋ Tạo bộ: mã thư mục tự sinh từ tên (không bao giờ raw / sao_luu, trùng thì _2, _3); trùng tên → 422; bộ đầu tiên thành bộ
    chính. Đang đọc → 423."""
    _kiem_mau(than.mau)
    with _khoa_bo(dv, nc):
        can_khong_doc(dv)
        try:
            ma, _ = BD.tao_bo(than.ten, than.mau or None)
        except (ValueError, KeyError, OSError) as e:
            raise _cau_bo(e) from None
    return {'ma': ma, 'bo': tom_tat_bo(nc, cac_bo())}


@router.put('/bo')
def sua_bo(than: SuaBo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu tên / màu / xã cũ: tên trống / trùng tên bộ khác → 422 (như Tạo bộ; bản Streamlit im lặng giữ tên cũ — L8); xã cũ ngoài bảng
    quy đổi tờ của địa bàn → 422."""
    _kiem_mau(than.mau)
    xa_cu = than.xa_cu
    if xa_cu:
        xa_cu = dinh_danh.trong_danh_sach(xa_cu, ten_xa_cu(nc), 'xa_cu')
    with _khoa_bo(dv, nc):
        can_khong_doc(dv)
        bo = cac_bo()
        ma = kiem_bo(than.ma, bo)
        if than.ten is not None:
            ten = ' '.join(config.nfc(than.ten).split())
            if not re.search(r'\w', ten):
                raise dinh_danh.sai('ten', 'Tên bộ phải có ít nhất một chữ hoặc số')
            if any(m != ma and config.chuan_tdp(b['ten']) == config.chuan_tdp(ten) for m, b in bo['bo'].items()):
                raise dinh_danh.sai('ten', f'Đã có bộ tên "{ten}"')
        try:
            BD.doi_bo(ma, than.ten, than.mau or None, xa_cu)
        except (ValueError, KeyError, OSError) as e:
            raise _cau_bo(e) from None
    return {'ma': ma, 'bo': tom_tat_bo(nc, cac_bo())}


@router.put('/bo-chinh')
def dat_bo_chinh(than: MaBo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    with _khoa_bo(dv, nc):
        can_khong_doc(dv)
        ma = kiem_bo(than.ma, cac_bo())
        try:
            BD.dat_bo_chinh(ma)
        except (ValueError, KeyError, OSError) as e:
            raise _cau_bo(e) from None
    return {'ma': ma, 'bo': tom_tat_bo(nc, cac_bo())}


@router.delete('/bo')
def bo_bo(than: MaBo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Bỏ bộ, dời .dgn sang _cu_ (không xác nhận — Q11): thư mục .dgn DỜI sang dau_vao/ban_do/_cu_<giờ>/<bộ>/, chỉ xóa thư mục tờ đã đọc
    (đọc lại được). Bộ chính còn bộ khác / mã raw, sao_luu → 422 đúng câu; chế độ kho → 409 (quản trị xóa trên Drive)."""
    if nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_may', 'Xóa bộ trên kho: nhờ quản trị (Drive).')
    with _khoa_bo(dv, nc):
        can_khong_doc(dv)
        ma = kiem_bo(than.ma, cac_bo())
        try:
            cfg = BD.xoa_bo(ma)
        except (ValueError, KeyError, OSError) as e:
            raise _cau_bo(e) from None
    bo_nho(dv, 'bd_to', 'bd_ds_dgn')
    return {'ma': ma, 'chinh': cfg['chinh'], 'bo': tom_tat_bo(nc, cac_bo())}


# ------------------------------------------------------------------------------------------------ đọc .dgn (việc nền)
def _dgn_doi_so(nc, tm, ten):
    """Đối số --dgn: đường dẫn trên máy, hoặc kho:<đường dẫn trong địa bàn> cho bộ chạy kho."""
    p = tm['DGN'] / ten
    return 'kho:' + p.relative_to(nc.dd['DIA_BAN_DIR']).as_posix() if nc.tren_kho else str(p)


def _chay_doc(dv, nc, ma, args, ten_file, so_to='', moi_file=False):
    """Chạy xuat_ban_do.py --bo <bộ> qua JobService (kho: qua bộ chạy). Bộ, file (None = mọi file của bộ), tờ dự kiến (để ⏹ Dừng dọn raw
    dở — có --to thì đúng tờ đó, không đoán từ tên file: L7) ghi vào dữ liệu việc ở máy chủ."""
    script, truoc = ('chay_tren_kho.py', ['--buoc', 'ban_do', '--', 'xuat_ban_do.py']) if nc.tren_kho else ('xuat_ban_do.py', [])
    du_kien = [[int(so_to)]] if so_to else [_xb().so_to_tu_ten(n) for n in ten_file]
    return dv.viec.chay(LOAI_DOC, NHAN_DOC, script, [*truoc, '--bo', ma, *args], dia_ban=nc.dia_ban,
                        du_lieu={'bo': ma, 'file': None if moi_file else ten_file, 'to_du_kien': du_kien, 'kho': nc.tren_kho})


def _so_to(s):
    """Ô Số tờ (tùy chọn): trống hoặc số nguyên dương (script khai --to type=int — chữ thì argparse báo lỗi tiếng Anh, L6)."""
    s = (s or '').strip()
    if s and not (s.isdigit() and int(s) > 0):
        raise dinh_danh.sai('so_to', 'Số tờ phải là số nguyên (ví dụ 85) hoặc để trống.')
    return s


class Doc(BaseModel):
    ma: str
    kieu: str                               # can_doc | chon | tat_ca
    ten: list[str] = []
    so_to: str = ''


@router.post('/doc', status_code=202)
def doc(than: Doc, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Đọc N file cần đọc / Đọc lại N file đã chọn [thành tờ N] / Đọc lại tất cả — luôn kèm --ghi-de --doc-lai. --to chỉ khi chọn đúng
    một file chưa đọc ra nhiều tờ. Máy không đọc được .dgn → 409; đang đọc → 423; runner bận việc khác → 423 câu của runner."""
    with _khoa_bo(dv, nc):
        can_khong_doc(dv)
        doc_duoc, ly_do = _doc_duoc()
        if not doc_duoc:
            raise LoiApi(409, 'khong_doc_duoc', f'{ly_do}. Tờ đã đọc vẫn xem và cập nhật được; đọc ở máy Windows.')
        bo = cac_bo()
        ma = kiem_bo(than.ma, bo)
        so_to = _so_to(than.so_to)
        ds, _ = _ds_dgn(dv, nc, ma)
        tm = thu_muc_bo(nc, ma)
        if than.kieu == 'can_doc':
            from kho.to_ban_do import CAN_DOC
            ten = [f['ten'] for f in ds if f['trang_thai'] in CAN_DOC]
            if not ten:
                raise LoiApi(422, 'khong_co_file', 'Không có file nào cần đọc.')
            args, so_to = ['--dgn', *[_dgn_doi_so(nc, tm, n) for n in ten], '--ghi-de', '--doc-lai'], ''
        elif than.kieu == 'chon':
            if not than.ten:
                raise dinh_danh.sai('ten', 'Chưa chọn file nào.')
            co = [f['ten'] for f in ds]
            ten = list(dict.fromkeys([dinh_danh.trong_danh_sach(n, co, 'ten', khoa=str) for n in than.ten]))
            if len(ten) != 1 or len(next(f for f in ds if f['ten'] == ten[0])['to']) > 1:
                so_to = ''                       # nhiều file / file tổng nhiều tờ: không nhận số tờ (--to tắt tách khung tờ)
            args = ['--dgn', *[_dgn_doi_so(nc, tm, n) for n in ten], '--ghi-de', '--doc-lai'] + (['--to', so_to] if so_to else [])
        elif than.kieu == 'tat_ca':
            ten, args, so_to = [f['ten'] for f in ds], ['--ghi-de', '--doc-lai'], ''
            if not ten:
                raise LoiApi(422, 'khong_co_file', f'Bộ "{ten_bo(bo, ma)}" chưa có file .dgn nào.')
        else:
            raise dinh_danh.sai('kieu', 'Kiểu đọc không hợp lệ.')
        tt = _chay_doc(dv, nc, ma, args, ten, so_to, moi_file=than.kieu == 'tat_ca')
    return {**tt, 'dung_so_to': bool(so_to)}


@router.post('/tai-len')
def tai_len(ma: str = Form(...), so_to: str = Form(''), tep: list[UploadFile] = File(...),
            nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Chọn file .dgn là lưu vào bộ đang chọn rồi đọc ngay (không --ghi-de --doc-lai; --to khi đúng một file có Số tờ). Chỉ nhận .dgn,
    chỉ tên trần (tên có ..\\, ổ đĩa không ghi ra ngoài thư mục bộ), cùng tên thay file cũ. Runner bận / đang đọc → 423, KHÔNG lưu file.
    Máy không đọc được → chỉ lưu. Kho: tải lên kho (≥ 95 % → không tải, không đọc; tên chỉ khác hoa / thường → từ chối file đó)."""
    so_to = _so_to(so_to)
    nhan, khong = [], []
    for f in tep:
        ten = Path(str(f.filename or '').replace('\\', '/')).name
        try:
            ten = dinh_danh.ten_an_toan(ten, 'tep')
        except LoiApi:
            khong.append({'ten': ten or '(không tên)', 'ly_do': 'tên file không hợp lệ'})
            continue
        if not ten.lower().endswith('.dgn'):
            khong.append({'ten': ten, 'ly_do': 'chỉ nhận file .dgn'})
            continue
        nhan.append((ten, f))
    if not nhan:
        raise LoiApi(422, 'du_lieu_sai', 'Không có file .dgn nào để lưu: ' + '; '.join(f'{x["ten"]} — {x["ly_do"]}' for x in khong),
                     khong_luu=khong)
    with _khoa_bo(dv, nc):
        can_khong_doc(dv)
        if dv.viec.dang_chay():
            raise LoiApi(423, DANG_CHAY_VIEC, f'Đang chạy "{dv.viec.runner.label}", chờ xong hoặc bấm ⏹ Dừng rồi chọn file lại.')
        bo = cac_bo()
        ma = kiem_bo(ma, bo)
        tm = thu_muc_bo(nc, ma)
        if nc.tren_kho:
            from core import kho_ui
            from kho.loi import KhoLoi
            gui = [(ten, f.file.read()) for ten, f in nhan]
            try:
                chan = kho_ui._chan_kho_day(kho_ui.ket_noi()[0], gui)
            except KhoLoi as e:
                raise LoiApi(502, 'loi_kho', f'Không tải lên kho được: {thong_bao.cau_loi(e)}') from None
            if chan:
                raise LoiApi(507, 'kho_gan_day', f'Không tải lên kho được: {chan}')
            try:
                kq = kho_ui.tai_len_dgn(ma, gui)
            except (KhoLoi, ValueError) as e:
                raise LoiApi(502 if isinstance(e, KhoLoi) else 422, 'loi_kho' if isinstance(e, KhoLoi) else 'du_lieu_sai',
                             f'Không tải lên kho được: {thong_bao.cau_loi(e)}') from None
            luu = [ten for ten, p, _ in kq if p]
            khong += [{'ten': ten, 'ly_do': gc} for ten, p, gc in kq if not p]
        else:
            tm['DGN'].mkdir(parents=True, exist_ok=True)
            luu = []
            for ten, f in nhan:
                dich = tm['DGN'] / ten
                tam = dich.with_name(f'{ten}.{os.getpid()}_{threading.get_ident()}.tmp')
                try:
                    with open(tam, 'wb') as out:
                        while chunk := f.file.read(1 << 20):
                            out.write(chunk)
                    os.replace(tam, dich)
                    luu.append(ten)
                except OSError as e:
                    tam.unlink(missing_ok=True)
                    khong.append({'ten': ten, 'ly_do': thong_bao.cau_loi(e)})
        bo_nho(dv, 'bd_ds_dgn')
        out = {'da_luu': luu, 'khong_luu': khong, 'da_chay_doc': False, 'tin': '', 'loi': '', 'dung_so_to': False}
        if khong:
            out['loi'] = 'Không tải lên: ' + '; '.join(f'{x["ten"]} — {x["ly_do"]}' for x in khong)
        if not luu:
            return out
        doc_duoc, ly_do = _doc_duoc()
        if not doc_duoc:
            out['tin'] = f'Đã lưu {len(luu)} file .dgn vào bộ "{ten_bo(bo, ma)}" — chưa đọc: {ly_do}.'
            return out
        args = ['--dgn', *[_dgn_doi_so(nc, tm, t) for t in luu]] + (['--to', so_to] if so_to and len(luu) == 1 else [])
        try:
            _chay_doc(dv, nc, ma, args, luu, so_to if '--to' in args else '')
        except LoiApi as e:                     # runner vừa bị việc khác giành: file đã lưu, báo câu của runner
            out['loi'] = '; '.join(x for x in (out['loi'], e.loi) if x)
            return out
        out['da_chay_doc'], out['dung_so_to'] = True, '--to' in args
        return out


# ------------------------------------------------------------------------------------------------ dừng (móc của /api/viec/dung)
def _dung_doc(js, v):
    """⏹ Dừng → Xác nhận dừng của việc Đọc bản đồ (gọi từ JobService.dung, mọi tab / sau F5): máy — dừng cả cây tiến trình, tắt MicroStation
    ngầm theo PID ghi trong thư mục của BỘ ĐANG ĐỌC (chỉ PID còn là ustation.exe), xóa raw của tờ dự kiến chưa có JSON; kho — tắt riêng
    script + MicroStation của vùng tạm lần này (bộ chạy vẫn đẩy tờ đã xong), chưa tới pha đọc thì dừng cả bộ chạy, đang đẩy thì để làm nốt."""
    du = v.get('du_lieu') or {}
    if du.get('kho'):
        return _dung_doc_kho(js, du)
    js.runner.stop()
    from ban_do import doc_dgn
    dd = config.duong_dan(js.root, du.get('dia_ban'))
    tm = config.thu_muc_bo_ban_do(du.get('bo') or '', dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])
    doc_dgn.tat_microstation_da_ghi(tm['JSON'])
    for uv in du.get('to_du_kien') or []:
        if uv and not (tm['JSON'] / f'{uv[0]}.json').exists():
            (tm['RAW'] / f'{uv[0]}.raw.json').unlink(missing_ok=True)


def _dung_doc_kho(js, du):
    from ban_do import doc_dgn
    from core import kho_ui
    from kho import ke_hoach, vung_tam
    r = js.runner
    bat_dau = r.started_at.strftime('%Y%m%d_%H%M%S') if r.started_at else ''
    # chỉ vùng tạm của lần đọc này (tạo từ lúc runner bắt đầu): vùng tạm cũ treo lại có pid_script đã chết — không taskkill nhầm (T4-203)
    vt = next((x for x in vung_tam.con_sot() if x.trang_thai().get('buoc') == ke_hoach.BAN_DO and x.job >= bat_dau), None)
    tt = vt.trang_thai() if vt else {}
    if tt.get('pha') == 'chay' and tt.get('pid_script'):
        subprocess.run(['taskkill', '/PID', str(tt['pid_script']), '/T', '/F'], capture_output=True)
        ma_bo = ke_hoach.gia_tri(tt.get('tham_so') or [], '--bo')
        dd = config.duong_dan(js.root, du.get('dia_ban'))
        doc_dgn.tat_microstation_da_ghi(vt.cuc_bo(kho_ui.logic(config.thu_muc_bo_ban_do(ma_bo, dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])['JSON'])))
    elif tt.get('pha') not in ('chay', 'chay_xong', 'day', 'kiem', 'kiem_xong'):
        r.stop()


# ------------------------------------------------------------------------------------------------ lần đọc: đang đọc / kết quả
@router.get('/doc')
def trang_thai_doc(day_du: bool = Query(False), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Khối lần đọc (3 giây / lần khi đang đọc): đang đọc — bộ, file (≤ 8 tên), dải pha ✓ ● ○, câu, tỉ lệ (None = khung ⏳), thời gian;
    đọc ngầm — chỉ cờ (không PID, không lệnh); xong — câu kết quả + mức, ≤ 20 lỗi kèm cách xử lý, xung đột kho, chi tiết tờ, địa bàn
    của việc. Log gọn 80 dòng cuối / đầy đủ 400 dòng cuối (Log đầy đủ)."""
    r = dv.viec.runner
    d = dang_doc(dv)
    bo = cac_bo()
    if d == 'ngam':
        return {'tinh_trang': 'ngam'}
    viec_bo, viec_file, viec_db = _viec_doc(dv)
    if viec_bo is None and r.label != NHAN_DOC:
        return {'tinh_trang': 'ranh'}
    s = r.status()
    log = r.tail(5000)
    dong = (log if day_du else BD.log_gon(log)).splitlines()[-(400 if day_du else 80):]
    kho = bool(((dv.viec.viec_hien_tai() or {}).get('du_lieu') or {}).get('kho', nc.tren_kho))
    cung_db = viec_db in (None, nc.dia_ban)
    ten = ten_bo(bo, viec_bo) if cung_db else (viec_bo or '')
    out = {'bo': viec_bo, 'ten_bo': ten, 'dia_ban': viec_db or nc.dia_ban, 'cung_dia_ban': cung_db, 'da_chay': s['elapsed'],
           'file': viec_file, 'log': [{'so': i, 'chu': x, 'lop': logview.classify(x)} for i, x in enumerate(dong, 1)],
           'so_viec_xong': r.finished_count()}
    if d == 'runner':
        tt = BD.trang_thai_doc(r.tail(400), kho=kho)
        return {**out, 'tinh_trang': 'dang_doc', 'dai_pha': tt['dai_pha'], 'cau': tt['cau'], 'ti_le': tt['ti_le']}
    kq = BD.ket_qua_doc(log)
    cau, muc = BD.tom_tat_ket_qua(kq, s['returncode'], kho=kho)
    so = all(t['to'].isdigit() for t in kq['to'])
    to = sorted(kq['to'], key=lambda t: (not t['to'].isdigit(), int(t['to']) if t['to'].isdigit() else 0, t['to']))
    return {**out, 'tinh_trang': 'xong', 'cau': f'Bộ "{ten}" — {cau} · {s["elapsed"]}', 'muc': muc,
            'loi': kq['loi'][:TOI_DA_LOI], 'loi_them': max(0, len(kq['loi']) - TOI_DA_LOI),
            'luu_kho': kq['luu_kho'] if kho and kq['xung_dot'] else '',
            'chi_tiet': [{'to': int(t['to']) if so else t['to'], 'file': t['file'], 'thua': t['so_thua'], 'co_so': t['co_so'],
                          'to_ghi': t.get('tong_ghi'), **{k: t.get(k) for k in ('thieu', 'so_moi', 'khong_so', 'trung')},
                          'canh_bao': t['canh_bao'], 'loi': t['loi']} for t in to] if len(to) > 1 else []}


# ------------------------------------------------------------------------------------------------ tờ không rõ nguồn
class XoaKhongRo(BaseModel):
    ma: str
    da_thay: int                            # số tờ không rõ nguồn trình duyệt đang hiển thị lúc bấm


@router.delete('/to-khong-ro-nguon')
def xoa_khong_ro(than: XoaKhongRo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Xóa hẳn (sau hộp xác nhận "Không hoàn tác được."): JSON + raw của MỌI tờ không rõ nguồn của bộ, tính lại lúc bấm; số tờ khác số
    trình duyệt đã thấy → 409 du_lieu_doi, không xóa gì (Q11). Chỉ chế độ máy; không đụng file .dgn. Đang đọc → 423."""
    if nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_may', 'Chế độ kho không xóa tờ từ trang — nhờ quản trị (Drive).')
    with _khoa_bo(dv, nc):
        can_khong_doc(dv)
        ma = kiem_bo(than.ma, cac_bo())
        if ma in BD.MA_HE_THONG:
            raise LoiApi(422, 'du_lieu_sai', f'Bộ "{ma}" trùng thư mục hệ thống ban_do/{ma}/ (sao lưu / dữ liệu thô) — không xóa tờ từ trang; '
                         'sửa tay ban_do/bo_ban_do.json')
        tm = thu_muc_bo(nc, ma)
        _, khong_ro = BD.danh_sach_dgn(tm['DGN'], tm['JSON'])
        if len(khong_ro) != than.da_thay:
            raise LoiApi(409, DU_LIEU_DOI, f'Danh sách tờ không rõ nguồn vừa đổi: lúc bấm thấy {than.da_thay} tờ, giờ là {len(khong_ro)} tờ — '
                         'chưa xóa gì; xem lại danh sách rồi bấm Xóa hẳn lần nữa.', so_moi=len(khong_ro))
        da_xoa = []
        try:
            for t in khong_ro:
                BD.xoa_to(t['to'], ban_do_dir=tm['JSON'])
                da_xoa.append(str(t['to']))
        except OSError as e:
            raise LoiApi(500, 'khong_xoa_duoc', f'Đã xóa {len(da_xoa)} tờ, dừng ở tờ {t["to"]}: {thong_bao.cau_loi(e)}',
                         da_xoa=da_xoa) from None
    bo_nho(dv, 'bd_to', 'bd_ds_dgn')
    return {'da_xoa': da_xoa}


# ------------------------------------------------------------------------------------------------ bố cục phẳng (máy)
@router.post('/chuyen-bo-phang')
def chuyen_bo_phang(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Chuyển bố cục phẳng (trước 24/10/2026) vào bộ mặc định (bộ mang tên xã của địa bàn — config.bo_ban_do_mac_dinh): đổi chỗ file,
    không chép. Đang đọc → 423."""
    if nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_may', 'Chế độ kho không có bố cục phẳng.')
    with dv.khoa.giu(f'ban_do:bo:{nc.dia_ban}', cho=10):
        can_khong_doc(dv)
        dd = {k: nc.dd[k] for k in ('INPUT_BAN_DO', 'BAN_DO_DIR', 'BAN_DO_BO')}
        try:
            n1, n2 = _cct().chuyen_bo_ban_do_phang(dd, *config.bo_ban_do_mac_dinh(nc.dia_ban, root=dv.root))
        except OSError as e:
            raise LoiApi(500, 'khong_ghi_duoc', f'Không chuyển được: {thong_bao.cau_loi(e)}') from None
    bo_nho(dv, 'bd_to')
    return {'so_dgn': n1, 'so_to': n2, 'cau': f'Đã chuyển {n1} .dgn, {n2} tờ'}


# ------------------------------------------------------------------------------------------------ kho: đọc lại
@router.post('/doc-lai-kho')
def doc_lai_kho(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """↻ Đọc lại kho: bỏ nhớ danh sách bộ, tờ, file .dgn trên kho (tự đọc lại sau 1 phút)."""
    if not nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_kho', 'Chỉ có ở chế độ kho Drive.')
    from core import kho_ui
    kho_ui.doc_lai()
    bo_nho(dv, 'bd_ds_dgn')
    return {'ok': True}
