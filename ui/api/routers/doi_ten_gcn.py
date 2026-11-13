"""Trang Đổi tên theo mã GCN (04-tiep-nhan-nhap-don-doi-ten.md phần Đổi tên + "Bổ sung sau soát"; trang Streamlit
ui/views/11_doi_ten_gcn.py ở main — gồm #134: hồ sơ trùng mã chuyển vào _trung). Lõi scripts/doi_ten_gcn.py dùng lại nguyên.

- Miễn cổng địa bàn (DT-21); cổng kho của vỏ vẫn áp (B35). Thư mục là đường dẫn trên MÁY NÀY, chỉ đi trong thân POST (không lên URL —
  B3); máy chủ chuẩn hóa (bỏ nháy kép, đổi về tuyệt đối — B34) và kiểm is_dir trước mọi việc (DT-19, DT-22).
- Đọc mã là việc nền trong tiến trình (dv.noi_bo, khóa theo thư mục — Q7): có Dừng (ngoại lệ Dung ném từ hàm `sau`, không phải OSError —
  B28), phần đã đọc giữ (lõi ghi bộ nhớ sau từng file — DT-12). Khóa HAI CHIỀU theo thư mục (B26, DT-06): Đổi tên / Đọc lại từ đầu giữ
  khóa `<thư mục>:ghi` rồi mới kiểm "đang đọc" (trong khóa); ▶ Đọc giữ cùng khóa đó lúc bắt đầu việc — đang đổi tên → 423, đang đọc → 423.
- Bộ nhớ đọc mã đọc qua `kho_nho` (nhớ đệm theo mtime_ns + cỡ file — GET /anh không đọc lại cả JSON mỗi ảnh; PermissionError lúc lõi đang
  os.replace thì thử lại, hết lượt → 422, không coi như "chưa đọc gì").
- Hộp chọn thư mục không giữ khóa ngữ cảnh (hộp có thể mở nhiều phút — đổi địa bàn không phải chờ): chỉ ranh giới + cổng kho.
- Đổi tên: máy chủ tự tính lại kế hoạch từ thư mục + bộ nhớ + `sua` lúc bấm, không nhận tên mới từ trình duyệt (DT-02); `sua` chỉ gồm dòng
  người dùng đã chạm, khóa `ma` chỉ có khi sửa mã (B30). Lỗi ghi bộ nhớ / nhật ký SAU khi đã đổi → báo đúng file đã đổi (A9, DT-10).
- Ảnh cắt dòng mã: GET /anh/<mã ngẫu nhiên> — mã do máy chủ cấp theo từng thư mục (giữ 3 thư mục gần nhất), không lộ đường dẫn / tên
  file trên URL (B3).
- 13/11/2026: lõi quét MỌI trang, file có từ hai GCN thì mỗi GCN một dòng bảng (khóa dòng `khoa` = '<tên file>|<thứ tự>', `tach`, `trang`)
  — `sua` và mã ảnh đi theo khóa dòng; bấm Đổi tên là cắt riêng các trang GCN ra <Mã>.pdf, file gốc tách đủ thì vào _goc. Tiến độ đọc
  theo từng trang của file đang đọc (file gộp hàng trăm trang), ⏹ Dừng có hiệu lực giữa file. Mỗi lượt đọc ghi một file nhật ký Excel.
"""

import base64
import json
import os
import secrets
import time
from pathlib import Path
from typing import Annotated

import config
from core import commands, paths, thong_bao
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, StringConstraints

from api import nho_dem
from api.dich_vu import DichVu, dich_vu
from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi
from api.viec_noi_bo import Dung

router = APIRouter(prefix='/api/doi-ten', tags=['doi-ten'])
_nc = nc_doc(can_dia_ban=False)
_ncg = nc_ghi(can_dia_ban=False)
LOI = (OSError, ValueError)
THU_TU = {'ma_sai': 0, 'trung': 0, 'khong_ma': 1, 'can_kiem': 1, 'sua_tay': 2, 'trung_chuyen': 2, 'chac': 3, 'chua_doc': 4, 'da_tach': 5,
          'da_dung': 5}
SO_DONG_TRUC_TIEP = 15
COT_DOC = {'Tên file': 'ten', 'Mã máy đọc': 'ma', 'Kết quả': 'ket_qua', 'Phiếu': 'phieu', 'Điểm': 'diem', 'Trang': 'trang',
           'Model OCR đọc': 'llm', 'Giây': 'giay', 'Đọc lúc': 'luc'}
COT_NK = {'Thời điểm': 'thoi_diem', 'Máy': 'may', 'Tên cũ': 'ten_cu', 'Trang': 'trang', 'Tên mới': 'ten_moi', 'Mã GCN': 'ma', 'Nguồn mã': 'nguon',
          'Máy đọc': 'may_doc', 'Kết quả': 'ket_qua', 'File nhật ký': 'file'}
Chu = Annotated[str, StringConstraints(max_length=1000)]


def DT():
    import doi_ten_gcn
    return doi_ten_gcn


# ------------------------------------------------------------------------------------------------ thân yêu cầu
class ThuMuc(BaseModel):
    thu_muc: Chu


class Sua(BaseModel):
    ma: str | None = Field(None, max_length=60)
    doi: bool | None = None


class KeHoach(ThuMuc):
    gcn: bool = False
    llm: bool = False
    sua: dict[str, Sua] = Field(default_factory=dict, max_length=20000)


class Doc(ThuMuc):
    llm: bool = False
    song_song: int = Field(1, ge=1, le=256)


class Chon(BaseModel):
    hien: Chu = ''


def thu_muc(s):
    """Chuỗi ô Thư mục → Path tuyệt đối có thật (bỏ nháy kép dán kèm — DT-24). Trống / không phải thư mục → 422 đúng câu (DT-22)."""
    s = str(s or '').strip().strip('"').strip()
    if not s:
        raise LoiApi(422, 'du_lieu_sai', 'Chưa có thư mục — bấm Chọn thư mục, hoặc dán đường dẫn thư mục.', truong='thu_muc')
    p = Path(s)
    p = p if p.is_absolute() else p.absolute()
    if not p.is_dir():
        raise LoiApi(422, 'khong_thay_thu_muc', 'Không thấy thư mục này trên máy — kiểm tra lại đường dẫn.', truong='thu_muc')
    try:
        return p.resolve()                       # một thư mục một khóa / một bộ nhớ dù gõ khác kiểu (ổ ánh xạ, .., chữ hoa thường)
    except OSError:
        return p


def canh_bao_thu_muc(dv, p):
    """Thư mục nằm trong data/ của dự án (ho_so_quet, ocr…) → câu nhắc: đổi tên ở đó làm lệch dữ liệu các bước."""
    try:
        trong = p.is_relative_to((Path(dv.root) / 'data').resolve())
    except (OSError, ValueError):
        trong = False
    return ('Thư mục này nằm trong thư mục dữ liệu của chương trình — đổi tên file ở đây có thể làm lệch dữ liệu các bước. Thường chỉ đổi '
            'tên thư mục PDF quét trước khi đưa vào.') if trong else ''


def doc_kho(dt, p, lan=5):
    """Bộ nhớ đọc mã của thư mục p. dt.doc_kho_nho nuốt OSError thành {} — trên Windows đọc đúng lúc lõi os.replace file bộ nhớ ra
    PermissionError, trang sẽ tưởng chưa đọc file nào. Ở đây thử lại vài lần; vẫn hỏng → PermissionError (người gọi báo 422). Chưa có /
    JSON hỏng → {} như lõi."""
    f = dt.tep_kho_nho(p)
    for i in range(lan):
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
            return d if isinstance(d, dict) else {}
        except FileNotFoundError:
            return {}
        except PermissionError:
            if i == lan - 1:
                raise
            time.sleep(0.05 * (i + 1))
        except ValueError:                      # JSON cụt / sửa tay: không được coi là "chưa đọc" rồi ghi đè mất mã đã sửa tay (11/11/2026)
            raise LoiApi(422, 'khong_doc_duoc', f'File bộ nhớ đọc mã của thư mục này ({f.name}) hỏng — đổi tên hoặc xóa file đó rồi bấm lại '
                         '(mã đã sửa tay trong đó mất, đọc lại từ đầu).') from None
    return {}


def kho_nho(dv, dt, p):
    """doc_kho có nhớ đệm theo (mtime_ns, cỡ) của file bộ nhớ — giữ 2 thư mục. Kết quả dùng chung giữa các yêu cầu: KHÔNG sửa."""
    f = dt.tep_kho_nho(p)
    try:
        st = f.stat()
    except FileNotFoundError:
        return {}
    dau = (st.st_mtime_ns, st.st_size)
    k = ('doi_ten_kho', str(dv.root), str(f))
    cu = nho_dem.lay(dv, k)
    if cu and cu[0] == dau:
        return cu[1]
    kho = doc_kho(dt, p)                         # đọc ngoài khóa nho_dem
    nho_dem.dat(dv, k, (dau, kho), bo_tien_to=k[:2], giu=1)
    return kho


def khoa_tm(p):
    return f'doi_ten:{os.path.normcase(str(p))}'


def sua_sach(sua, ten_co):
    """{khóa dòng: {ma?, doi?}} chỉ với file đang có (khóa dòng: tên file; GCN trong file gộp '<tên file>|<thứ tự>'); không gửi `ma`
    thì không có khóa `ma` (B30)."""
    out = {}
    for ten, s in (sua or {}).items():
        if ten not in ten_co and ten.rpartition('|')[0] not in ten_co:
            continue
        d = {}
        if s.ma is not None:
            d['ma'] = s.ma
        if s.doi is not None:
            d['doi'] = s.doi
        if d:
            out[ten] = d
    return out


def ds_pdf(p):
    try:
        return DT().ds_pdf(p)
    except OSError as e:
        raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được thư mục: {thong_bao.cau_loi(e)}') from None


def _bang_anh(dv, p):
    """Bảng mã ảnh của thư mục p: {tm, thu_muc, theo_ten, theo_ma} — giữ 3 thư mục gần nhất (hai tab xem hai thư mục không xóa mã của
    nhau). tm (8 chữ hex) đứng đầu mọi mã ảnh của thư mục → GET /anh tìm đúng bảng, không duyệt dv.nho."""
    k = ('doi_ten_anh', str(dv.root), os.path.normcase(str(p)))
    b = nho_dem.lay(dv, k)
    if b is None:
        b = nho_dem.dat(dv, k, {'tm': secrets.token_hex(4), 'thu_muc': str(p), 'theo_ten': {}, 'theo_ma': {}}, bo_tien_to=k[:2], giu=2)
        nho_dem.dat(dv, ('doi_ten_anh_tm', str(dv.root), b['tm']), k, bo_tien_to=('doi_ten_anh_tm', str(dv.root)), giu=2)
    return b


def _ma_anh(dv, b, ten):
    """Mã ngẫu nhiên của ảnh cắt dòng mã (file `ten` trong bảng `b`)."""
    with nho_dem.khoa(dv):                       # bảng dùng chung giữa các yêu cầu song song
        if ten not in b['theo_ten']:
            m = secrets.token_hex(8)
            b['theo_ten'][ten], b['theo_ma'][m] = m, ten
        return b['tm'] + b['theo_ten'][ten]


def _so(x):
    return f'{x:.1f}'.replace('.', ',').removesuffix(',0')


def _nghin(n):
    return f'{n:,}'.replace(',', '.')                # 1078 → '1.078'


def cau_may(dt, may, toc_do, goi_y, toi_da):
    """Dòng cấu hình máy + số đo tốc độ (ba biến thể nguyên văn — DT-32); máy có bộ đọc GPU (gói phát hành 11/11/2026: onnxruntime-directml)
    thì ghi rõ đọc mã bằng card màn hình."""
    nhan = f'{may["nhan"]} nhân / ' if may.get('nhan') else ''
    gpu = dt.toa_do.loai_gpu()
    that = dt.toa_do.may_doc()                       # phiên onnxruntime thật (engine đã dựng); '' = chưa đọc file nào trong tiến trình này
    if gpu and that.startswith('CPU'):
        gpu = f' · có gói GPU ({gpu}) nhưng đang đọc bằng **CPU** — thiếu thư viện CUDA / cuDNN hay card không hỗ trợ (docs/cai-dat.md)'
    elif gpu:
        gpu = f' · đọc mã bằng **card màn hình (GPU, {gpu})**, CPU nhẹ'
    ram = f' · RAM {_so(may["ram_gb"])} GB (đang trống {_so(may["ram_trong_gb"])} GB)' if may['ram_gb'] and may['ram_trong_gb'] is not None else ''
    if toc_do:
        bang, don_vi = dt._giay_mot_don_vi(toc_do)   # theo trang khi mọi mức đều biết số trang (file dài ngắn khác nhau không so được theo file)
        da_do = ' · '.join(f'{k} luồng {_so(bang[k])} giây/{don_vi} ({_nghin(v[don_vi])} {don_vi})' for k, v in sorted(toc_do.items()))
        cau_do = f' Đã đo trên máy này: {da_do}.' + (' Gợi ý lấy mức nhanh nhất đã đo.' if len(toc_do) > 1 else
                                                  ' Muốn biết mức nào nhanh nhất thì đọc lại với số luồng khác.')
    else:
        cau_do = (f' Máy này chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU một luồng đọc; đọc xong một lượt từ {dt.SO_FILE_DO_TOC_DO} file '
                  'trở lên trang sẽ ghi tốc độ thật của máy.')
    return (f'Máy này: {may["cpu"] or "CPU"} · {nhan}{may["luong"]} luồng CPU{ram}{gpu}. Gợi ý đọc **{goi_y}** luồng song song, tối đa '
            f'**{toi_da}** (mỗi luồng đọc chiếm khoảng một nhân CPU và {_so(dt.RAM_MOI_TIEN_TRINH_GB)} GB RAM — máy cần làm việc khác thì '
            f'giảm xuống, đọc chậm hơn).{cau_do}')


def dong_doc(d):
    return {COT_DOC[k]: v for k, v in d.items() if k in COT_DOC}


def nhan_dong(d):
    """Tên hiện tại của một dòng kế hoạch: tên file; GCN trong file gộp kèm trang ('001.pdf (trang 3–4)')."""
    return d['ten'] + (f' (trang {d["trang"]})' if d['tach'] else '')


def tom_tat_tach(dt, kho, tep):
    """Mỗi file gộp (từ hai GCN) một câu: bao nhiêu trang, thấy bao nhiêu GCN, bao nhiêu trang không thuộc GCN nào — để người dùng so
    với số GCN họ biết (file 346 trang phải ra 173 GCN)."""
    out = []
    for t in tep:
        muc = kho.get(t.name) or {}
        if not muc.get('gcn') or not dt._con_dung(t, muc):
            continue
        trong = sum(len(g.get('cac_trang') or ()) for g in muc['gcn'])
        ngoai = (muc.get('so_trang') or trong) - trong
        da = sum(1 for g in muc['gcn'] if g.get('da_tach'))
        out.append({'ten': t.name, 'cau': f'{muc.get("so_trang") or trong} trang → **{len(muc["gcn"])} GCN** ({trong} trang)'
                    + (f', {ngoai} trang giấy tờ khác không thuộc GCN nào (ở lại file gốc)' if ngoai else '')
                    + (f' · đã tách {da}' if da else '')})
    return out


# ------------------------------------------------------------------------------------------------ tuyến
def _gan_nhat():
    try:
        return DT().thu_muc_gan_nhat() or ''
    except OSError:                              # B33: không đọc được file nhớ — coi như chưa có
        return ''


def _cong_kho(request: Request):
    """Chỉ cổng kho của vỏ (ranh giới đã qua ở lớp ASGI), không giữ khóa đọc ngữ cảnh suốt yêu cầu: hộp chọn thư mục có thể mở nhiều
    phút — đổi địa bàn / TDP ở tab khác không phải chờ nó."""
    dv = request.app.state.dv
    dv.khoa_nc.mo_doc()
    try:
        dv.ngu_canh.kiem_cong(can_dia_ban=False)
    finally:
        dv.khoa_nc.nha_doc()


@router.get('/gan-nhat')
def gan_nhat(nc: NC = Depends(_nc)):
    return {'thu_muc': _gan_nhat()}


@router.post('/mo')
def mo(than: ThuMuc, nc: NC = Depends(_ncg)):
    """Mở thư mục: kiểm is_dir rồi nhớ làm "gần nhất" NGAY (kể cả khi chưa có PDF — A11, DT-24)."""
    p = thu_muc(than.thu_muc)
    try:
        if str(p) != DT().thu_muc_gan_nhat():
            DT().thu_muc_gan_nhat(str(p))
    except OSError:
        pass                                     # không nhớ được gần nhất: không chặn việc chính (B33)
    return {'thu_muc': str(p)}


@router.post('/chon-thu-muc', dependencies=[Depends(_cong_kho)])
def chon_thu_muc(than: Chon, dv: DichVu = Depends(dich_vu)):
    """Hộp chọn thư mục của hệ điều hành trên máy chủ (người dùng ngồi tại máy) — một hộp một lúc (423, B34). Hủy → ''; không mở được →
    khong_mo (trang nhắc dán đường dẫn — DT-23)."""
    hien = str(than.hien or '').strip().strip('"').strip()
    with dv.khoa.giu(f'doi_ten:hop_thoai:{dv.root}', cau='Hộp chọn thư mục đang mở — xem thanh tác vụ (có thể nằm sau cửa sổ trình duyệt).'):
        p = paths.chon_thu_muc('Chọn thư mục chứa PDF hồ sơ quét', hien if hien and Path(hien).is_dir() else _gan_nhat())
    return {'thu_muc': p or '', 'khong_mo': p is None}


@router.post('/mo-thu-muc')
def mo_thu_muc(than: ThuMuc, nc: NC = Depends(_ncg)):
    """Mở thư mục trong Explorer — chỉ khi đường dẫn là thư mục có thật (B27, DT-19)."""
    paths.mo_thu_muc(thu_muc(than.thu_muc))
    return {'ok': True}


@router.post('/ke-hoach')
def ke_hoach(than: KeHoach, nc: NC = Depends(_nc), dv: DichVu = Depends(dich_vu)):
    """Toàn bộ trạng thái trang cho thư mục: đếm, cấu hình máy + gợi ý số luồng, nút đọc, bảng (thứ tự theo kế hoạch NỀN — không nhảy khi
    đang sửa, DT-36; trạng thái / tick theo `sua`), tóm tắt, xem trước, hai nhật ký, việc đọc đang chạy. Không ghi gì."""
    dt = DT()
    p = thu_muc(than.thu_muc)
    tep = ds_pdf(p)
    viec = dv.noi_bo.lay(khoa_tm(p))
    out = {'thu_muc': str(p), 'so_pdf': len(tep), 'viec': viec.to_dict() if viec else None, 'an_cot': bool(config.BAN_PHAT_HANH),
           'canh_bao_thu_muc': canh_bao_thu_muc(dv, p)}
    if not tep:
        return {**out, 'trong': 'Thư mục chưa có file PDF nào nằm ngay bên trong (trang không đọc thư mục con).'}
    try:
        kho = kho_nho(dv, dt, p)
        goc = dt.ke_hoach(p, kho, gcn=than.gcn)
        kh = {d['khoa']: d for d in dt.ke_hoach(p, kho, sua_sach(than.sua, {t.name for t in tep}), than.gcn)}
    except LOI as e:
        raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được thư mục: {thong_bao.cau_loi(e)}') from None
    dem = {k: sum(1 for d in goc if d['tinh_trang'] == k) for k in dt.TEN_TINH_TRANG}
    co_llm, ly_do_llm = commands.ket_noi_ocr()
    llm = than.llm and co_llm
    chua_hoi = sum(1 for t in tep if dt._con_dung(t, kho.get(t.name)) and dt._chua_hoi_llm(kho[t.name])) if llm else 0
    can_doc = dem['chua_doc'] + chua_hoi
    da_doc = len(tep) - dem['chua_doc']              # file chưa đọc luôn là một dòng; file gộp đã đọc thì mỗi GCN một dòng
    may, toc_do = dt.cau_hinh_may(), dt.doc_toc_do()
    # tối đa theo số VIỆC đọc: một file gộp hàng trăm trang cũng chia được cho nhiều luồng đọc (13/11/2026)
    goi_y, toi_da = dt.goi_y_song_song(may, dt.so_viec_doc([t for t in tep if not dt._con_dung(t, kho.get(t.name))]) or len(tep), toc_do)
    from ocr import toa_do
    goc.sort(key=lambda d: THU_TU[d['tinh_trang']])
    ba = _bang_anh(dv, p)
    bang = [{'ten': d['ten'], 'khoa': d['khoa'], 'tach': d['tach'], 'trang': d['trang'], 'ma_may': d['ma_may'],
             'anh': _ma_anh(dv, ba, d['khoa']) if d['anh'] else '', 'doi': kh[d['khoa']]['doi'],
             'ma': kh[d['khoa']]['ma'], 'tinh_trang': dt.TEN_TINH_TRANG[kh[d['khoa']]['tinh_trang']], 'khoa_tt': kh[d['khoa']]['tinh_trang'],
             'ghi_chu': kh[d['khoa']]['ghi_chu'], 'doi_duoc': kh[d['khoa']]['tinh_trang'] in dt.DOI_DUOC} for d in goc]
    se_doi = [d for d in kh.values() if d['doi']]
    so_tach = sum(1 for d in se_doi if d['tach'])
    dem2 = {k: sum(1 for d in kh.values() if d['tinh_trang'] == k) for k in dt.TEN_TINH_TRANG}
    chua_tick = sum(1 for d in kh.values() if d['tinh_trang'] == 'can_kiem' and not d['doi'])
    so_chuyen = sum(1 for d in se_doi if d['tinh_trang'] == 'trung_chuyen')
    phan = [f'Sẽ đổi tên **{len(se_doi) - so_chuyen - so_tach}** file']
    if so_tach:
        phan.append(f'tách **{so_tach}** GCN ra file riêng (file gốc tách đủ mọi GCN thì chuyển vào thư mục {dt.THU_MUC_GOC})')
    if so_chuyen:
        phan.append(f'chuyển **{so_chuyen}** file trùng mã vào thư mục {dt.THU_MUC_TRUNG}')
    if chua_tick:
        phan.append(f'{chua_tick} dòng Cần kiểm chưa tick')
    for k, cau in (('khong_ma', 'chưa có mã'), ('ma_sai', 'mã gõ sai dạng'), ('trung', 'trùng tên mới'), ('da_dung', 'đã đúng tên'),
                   ('da_tach', 'GCN đã tách'), ('chua_doc', 'chưa đọc')):
        if dem2[k]:
            phan.append(f'{dem2[k]} {cau}')
    tt, dong = dt.nhat_ky_doc(p, kho)
    pnk = [f'đã đọc **{tt["da_doc"]}/{tt["tep"]}** file', f'ra mã **{tt["ra_ma"]}** (Chắc {tt["chac"]}, Cần kiểm {tt["can_kiem"]})',
           f'không ra mã **{tt["khong_ma"]}**']
    if tt['co_giay']:
        # theo TRANG khi biết số trang (người dùng 13/11/2026: "trung bình tận 44 giây" — lô có file 346 trang); mục đọc kiểu cũ: theo file
        tb = (f'{_so(tt["giay_trang"] / tt["trang"])} giây/trang ({_nghin(tt["trang"])} trang)' if tt['trang'] else
              f'{tt["giay"] / tt["co_giay"]:.1f}'.replace('.', ',') + ' giây/file')
        pnk.append(f'tổng **{dt.thoi_gian(tt["giay"])}**, trung bình {tb}'
                   + (f' ({tt["da_doc"] - tt["co_giay"]} file đọc trước đó chưa đo thời gian)' if tt['co_giay'] != tt['da_doc'] else ''))
    else:
        pnk.append('thời gian: các file này đọc trước khi có số đo')
    try:
        nk = dt.doc_nhat_ky(p)
        loi_nk = ''
    except OSError as e:
        nk, loi_nk = [], thong_bao.cau_loi(e)
    return {
        **out, 'da_doc': da_doc, 'dem': dem, 'co_llm': co_llm, 'ly_do_llm': '' if co_llm else str(ly_do_llm),
        'co_rapidocr': toa_do.co_rapidocr(), 'cau_may': cau_may(dt, may, toc_do, goi_y, toi_da), 'goi_y': goi_y, 'toi_da': toi_da,
        'can_doc': can_doc, 'chua_hoi': chua_hoi,
        'nut_doc': f'Đọc mã {can_doc} file' if dem['chua_doc'] else f'Đối chiếu {chua_hoi} file bằng model OCR',
        'bang': bang if da_doc else [], 'file_gop': tom_tat_tach(dt, kho, tep),
        'tom_tat': ' · '.join(phan), 'chu_thich': [{'ten': nhan_dong(d), 'ghi_chu': d['ghi_chu']} for d in kh.values() if d['tinh_trang'] in ('ma_sai', 'trung')],
        'se_doi': len(se_doi), 'so_tach': so_tach,
        'xem_truoc': [{'ten': nhan_dong(d), 'ten_moi': d['ten_moi'], 'nguon': d['nguon']} for d in se_doi],
        'nhat_ky_doc': {'tom_tat': '**Nhật ký đọc mã** — ' + ' · '.join(pnk), 'dong': [dong_doc(d) for d in dong]},
        'nhat_ky_doi_ten': {'dong': [{COT_NK[k]: v for k, v in d.items() if k in COT_NK} for d in nk], 'so_lan': len({d['File nhật ký'] for d in nk}),
                            'loi': loi_nk, 'tien_to': dt.TIEN_TO_NHAT_KY, 'tien_to_doc': dt.TIEN_TO_NHAT_KY_DOC},
    }


@router.get('/anh/{ma}')
def anh(ma: str, nc: NC = Depends(_nc), dv: DichVu = Depends(dich_vu)):
    """Ảnh cắt dòng mã (base64 trong bộ nhớ đọc mã) theo mã máy chủ cấp — không nhận đường dẫn / tên file. Bộ nhớ đọc qua kho_nho
    (nhớ đệm theo mtime + cỡ: một trang 300 ảnh không đọc lại 300 lần cả file JSON)."""
    k = nho_dem.lay(dv, ('doi_ten_anh_tm', str(dv.root), ma[:8]))
    b = nho_dem.lay(dv, k) if k else None
    with nho_dem.khoa(dv):
        ten = b['theo_ma'].get(ma[8:]) if b else None
    if not ten:
        raise LoiApi(404, 'khong_co', 'Không còn ảnh này — tải lại trang.')
    try:
        muc = DT().muc_cua(kho_nho(dv, DT(), Path(b['thu_muc'])), ten) or {}
    except OSError:
        raise LoiApi(404, 'khong_co', 'Chưa đọc được ảnh này — tải lại trang.') from None
    if not muc.get('anh'):
        raise LoiApi(404, 'khong_co', 'Không còn ảnh này — tải lại trang.')
    return Response(base64.b64decode(muc['anh']), media_type='image/jpeg')


@router.post('/doc', status_code=202)
def doc(than: Doc, nc: NC = Depends(_ncg), dv: DichVu = Depends(dich_vu)):
    """▶ Đọc mã / Đối chiếu: việc nền trong tiến trình, khóa theo thư mục (đang đọc → 423). Máy không có RapidOCR mà còn file chưa đọc →
    409 (DT-26). Model chỉ hỏi khi máy gọi được (DT-25); số luồng kẹp trong 1…tối đa của máy."""
    dt = DT()
    p = thu_muc(than.thu_muc)
    tep = ds_pdf(p)
    if not tep:
        raise LoiApi(409, 'khong_co_pdf', 'Thư mục chưa có file PDF nào nằm ngay bên trong (trang không đọc thư mục con).')
    try:
        kho = kho_nho(dv, dt, p)
    except OSError as e:
        raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được bộ nhớ đọc mã: {thong_bao.cau_loi(e)}') from None
    chua_doc = [t for t in tep if not dt._con_dung(t, kho.get(t.name))]
    from ocr import toa_do
    if chua_doc and not toa_do.co_rapidocr():
        raise LoiApi(409, 'khong_rapidocr', 'Máy này chưa cài bộ đọc chữ RapidOCR nên không đọc được mã — báo quản trị cài rồi mở lại trang.')
    llm = than.llm and commands.ket_noi_ocr()[0]
    _, toi_da = dt.goi_y_song_song(dt.cau_hinh_may(), dt.so_viec_doc(chua_doc) or len(tep), dt.doc_toc_do())
    song_song = max(1, min(than.song_song, toi_da))

    def ham(tv):
        vua, bat_dau, thong_ke = [], time.monotonic(), {}

        def sau(i, n, ten, muc):
            con = f' · còn khoảng {dt.thoi_gian((time.monotonic() - bat_dau) / (i + 1) * (n - i - 1))}' if i + 1 != n else ''
            vua.insert(0, dong_doc(dt.dong_doc(ten, muc)))
            tv.cap_nhat(i + 1, n, f'Đã đọc {i + 1}/{n} file (vừa xong {ten}){con}', vua_xong=vua[:SO_DONG_TRUC_TIEP])
            tv.kiem_dung()                       # Dung (không phải OSError): dừng hẳn, không đọc tiếp lần lượt (B28)

        def trang(ten, i, n):                    # file gộp hàng trăm trang: tiến độ theo trang, Dừng giữa file (13/11/2026)
            tv.cap_nhat(cau=f'Đang đọc {ten} — trang {i + 1}/{n}')
            tv.kiem_dung()

        tv.cap_nhat(cau='Đang đọc… (bắt đầu các luồng đọc mất vài giây)' if song_song > 1 else 'Đang đọc file đầu tiên…')
        try:
            _, hong = dt.doc_thu_muc(p, llm=llm, sau=sau, song_song=song_song, thong_ke=thong_ke, trang=trang)
        except Dung:
            raise
        except LOI as e:
            tv.cap_nhat(loi_doc=f'Đọc mã dừng giữa chừng: {thong_bao.cau_loi(e)}')
            raise
        finally:
            tv.cap_nhat(nhat_ky=thong_ke.get('nhat_ky') or '')
        bao = []
        if not thong_ke.get('nhat_ky') and thong_ke.get('so_file'):
            bao.append('Không ghi được file nhật ký đọc mã vào thư mục này (thư mục / ổ đĩa không ghi được) — kết quả đọc vẫn được nhớ.')
        if hong:
            bao.append(f'Model OCR không trả lời nên {hong} file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi model OCR gọi '
                       'lại được thì bấm nút đối chiếu để hỏi tiếp.')
        if thong_ke.get('song_song_hong'):
            bao.append('Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.')
        tv.cap_nhat(canh_bao=bao)

    with dv.khoa.giu(f'{khoa_tm(p)}:ghi', cau='Thư mục này đang được đổi tên / đặt đọc lại — chờ xong rồi đọc.'):   # DT-06 chiều ngược
        tv = dv.noi_bo.chay('doi_ten_doc', 'Đọc mã GCN', khoa_tm(p), ham, du_lieu={'song_song': song_song, 'llm': llm},
                            cau_ban='Thư mục này đang được đọc mã — chờ xong (hoặc bấm Dừng).')
    return tv.to_dict()


@router.post('/viec')
def viec(than: ThuMuc, nc: NC = Depends(_nc), dv: DichVu = Depends(dich_vu)):
    tv = dv.noi_bo.lay(khoa_tm(thu_muc(than.thu_muc)))
    return {'viec': tv.to_dict() if tv else None}


@router.post('/dung')
def dung(than: ThuMuc, nc: NC = Depends(_ncg), dv: DichVu = Depends(dich_vu)):
    """⏹ Dừng đọc: phần đã đọc giữ nguyên (lõi ghi bộ nhớ sau từng file)."""
    tv = dv.noi_bo.dang_chay(khoa_tm(thu_muc(than.thu_muc)))
    return {'da_dung': bool(tv and dv.noi_bo.dung(tv.id))}


@router.post('/doc-lai')
def doc_lai(than: ThuMuc, nc: NC = Depends(_ncg), dv: DichVu = Depends(dich_vu)):
    """Xác nhận đọc lại N file: chỉ bỏ dấu cỡ / giờ sửa, giữ mã đã duyệt, không đổi tên file nào (DT-20). Đang đọc → 423 (DT-06)."""
    p = thu_muc(than.thu_muc)
    with dv.khoa.giu(f'{khoa_tm(p)}:ghi', cau='Thư mục này đang được đổi tên / đặt đọc lại ở tab khác — chờ xong.'):
        dv.noi_bo.can_ranh(khoa_tm(p), 'Thư mục này đang được đọc mã — chờ xong (hoặc bấm Dừng) rồi đọc lại.')   # trong khóa (DT-06)
        try:
            DT().doc_lai_tu_dau(p)
        except LOI as e:
            raise LoiApi(422, 'khong_ghi_duoc', f'Không ghi được bộ nhớ đọc mã: {thong_bao.cau_loi(e)}') from None
    return {'ok': True}


@router.post('/doi')
def doi(than: KeHoach, nc: NC = Depends(_ncg), dv: DichVu = Depends(dich_vu)):
    """Đổi tên K file: kế hoạch tính lại ở máy chủ từ thư mục + bộ nhớ + `sua` lúc bấm (DT-02); đang đọc → 423 (DT-06); hai tab bấm cùng
    lúc → 423. Kết quả theo từng file; thư mục không ghi được trước khi đổi → 422 "Chưa đổi tên file nào …" (DT-09); ghi bộ nhớ / nhật ký
    hỏng SAU khi đã đổi → vẫn báo đúng file đã đổi kèm cảnh báo (DT-10)."""
    dt = DT()
    p = thu_muc(than.thu_muc)
    with dv.khoa.giu(f'{khoa_tm(p)}:ghi', cau='Đang đổi tên ở tab khác — chờ xong.'):
        dv.noi_bo.can_ranh(khoa_tm(p), 'Thư mục này đang được đọc mã — chờ đọc xong (hoặc bấm Dừng) rồi đổi tên.')   # trong khóa (DT-06)
        tep = ds_pdf(p)
        try:
            kh = dt.ke_hoach(p, doc_kho(dt, p), sua_sach(than.sua, {t.name for t in tep}), than.gcn)
        except LOI as e:
            raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được thư mục: {thong_bao.cau_loi(e)}') from None
        if not any(d['doi'] for d in kh):
            raise LoiApi(409, 'khong_co_gi', 'Chưa có file nào để đổi tên — tick dòng cần đổi hoặc sửa mã.')
        canh_bao = ''
        try:
            kq, ten_nk = dt.doi_ten(p, kh)
        except dt.DaDoiChuaGhiDu as e:          # đã đổi, ghi bộ nhớ / nhật ký SAU khi đổi hỏng (A9, DT-10) — không phải OSError
            kq, ten_nk, canh_bao = e.kq, e.ten_nk, str(e)
        except LOI as e:
            raise LoiApi(422, 'chua_doi', f'Chưa đổi tên file nào — không ghi được vào thư mục này: {thong_bao.cau_loi(e)}') from None
    xong, hong = [k for k in kq if not k[2]], [k for k in kq if k[2]]
    cap_tach = {(d['ten'], d['ten_moi']) for d in kh if d['tach']}
    chuyen = sum(1 for k in xong if k[1].startswith(dt.THU_MUC_TRUNG + '/'))
    goc = sum(1 for k in xong if k[1].startswith(dt.THU_MUC_GOC + '/'))
    tach = sum(1 for k in xong if k[:2] in cap_tach)
    doi_ten = len(xong) - chuyen - goc - tach
    phan = [f'Đã đổi tên {doi_ten} file'] if doi_ten or not tach else []
    if tach:
        phan.append(('tách' if phan else 'Đã tách') + f' {tach} GCN ra file riêng'
                    + (f' (chuyển {goc} file gốc đã tách đủ vào thư mục {dt.THU_MUC_GOC})' if goc else ''))
    if chuyen:
        phan.append(f'chuyển {chuyen} file trùng mã vào thư mục {dt.THU_MUC_TRUNG}')
    loai_viec = lambda cu, moi: 'tách' if (cu, moi) in cap_tach else 'chuyển' if moi.startswith(dt.THU_MUC_GOC + '/') else 'đổi'
    return {'thanh_cong': (', '.join(phan) + (f' — nhật ký của lần này: {ten_nk}.' if ten_nk else '.')) if xong else '',
            'canh_bao': canh_bao + '.' if canh_bao else '',
            'loi': [f'Không {loai_viec(cu, moi)} được {cu} → {moi}: {ly_do}.' for cu, moi, ly_do in hong]}
