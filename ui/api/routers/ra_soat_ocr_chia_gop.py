"""Trang Rà soát OCR — Chia phiên cho nhiều người và Gộp các bảng trả về (chế độ máy; 13/11/2026). Lõi: ui/core/chia_gop_ra_soat.py.

- `GET  /api/ra-soat/chia-gop?phien=&bang=` → hồ sơ của bảng (để giao) + các lần chia đã có.
- `POST /api/ra-soat/chia-gop/chia` {phien, bang, giao: [{ten, ma: [mã]}]} → mỗi phần một ZIP trong dot/<phiên>/chia/<mã lần chia>/
  (giao diện gửi tên "Phần 1", "Phần 2"…).
- `POST /api/ra-soat/chia-gop/mo-thu-muc` {phien, id} → mở thư mục lần chia trong Explorer (lấy ZIP gửi đi).
- `POST /api/ra-soat/chia-gop/nap?phien=&bang=` (multipart, các bảng .xlsx trả về) → máy chủ giữ dòng đã đọc theo `token`; bảng không
  có tab `_CHIA` (chép cả phiên rồi sửa trực tiếp) cần bản gốc trong `ung_vien`: 'chinh' = so thẳng với bảng chính hiện tại (giao diện
  chọn sẵn), hoặc bảng lúc chia / bản sao lưu để so ba chiều.
- `POST /api/ra-soat/chia-gop/so-sanh` {token, goc: {thứ tự bảng: khóa bản gốc}} → ô tự gộp, ô xung đột, dòng thêm, dòng đề xuất xóa.
- `POST /api/ra-soat/chia-gop/ghi` {token, chon: {khóa mục: lựa chọn}} → ghi bảng chính (một bản sao lưu), nhật ký log/gop_ra_soat/.

Trình duyệt không gửi đường dẫn hay giá trị ô: chỉ token + lựa chọn theo khóa mục; giá trị ghi lấy từ bản máy chủ đã đọc. Bảng chính
đổi giữa lúc so và lúc ghi (mtime + cỡ) → 409, so lại. Rào như lưu một dòng: việc đang chạy trên phiên → 423; khóa theo phiên.
"""

import secrets
import tempfile
from pathlib import Path

import config
from core import chia_gop_ra_soat as cg
from core import paths, so_nen, thong_bao
from fastapi import APIRouter, Depends, File, Form, UploadFile
from ocr import review
from pydantic import BaseModel

from api import dinh_danh, nho_dem, tai_len
from api.dich_vu import DichVu, dich_vu
from api.loi import DANG_CHAY_VIEC, DU_LIEU_DOI, DU_LIEU_SAI, FILE_DANG_MO, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi
from api.routers.ra_soat_ocr import (CAU_BAN, CHO_KHOA, ban_tren_phien, bo_anh_chup, cau_so_nen, chon_bang, doc_bang, phien_ban_bang,
                                     so_nen_bat)

router = APIRouter(prefix='/api/ra-soat/chia-gop', tags=['ra-soat'])

GIOI_HAN_THAN = {'/api/ra-soat/chia-gop/nap': 200 * 1024 ** 2}
SO_BANG_TOI_DA = 30
SO_LAN_NAP_NHO = 3
CAU_CHI_MAY = 'Chia / Gộp chỉ dùng ở chế độ máy — chế độ kho Drive mọi người sửa chung một bảng, không cần gộp.'
CAU_HET_HAN = 'Lần nạp bảng này không còn (máy chủ vừa khởi động lại hoặc đã nạp lần khác) — nạp lại các bảng trả về.'
CAU_BANG_DOI = 'Bảng chính đã đổi sau khi so sánh (vừa lưu ở trang Rà soát / Excel?) — bấm So sánh lại rồi ghi.'


def _may(nc):
    if nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_may', CAU_CHI_MAY)


def _td(nc, ma_phien):
    return config.thu_muc_dot(ma_phien, dot_dir=nc.dd['DOT_DIR'])


def _lan_chia_json(c):
    return {'id': c['id'], 'luc': cg.gio_hien(c.get('luc')), 'bang': c.get('bang', ''),
            'nguoi': [{'ten': n['ten'], 'so_ho_so': len(n.get('ma', [])), 'so_dong': n.get('so_dong', 0), 'zip': n.get('zip', ''),
                       'thieu_ho_so': n.get('thieu_ho_so', []), 'gop': cg.gio_hien(n['gop']) if n.get('gop') else ''} for n in c.get('nguoi', [])]}


# ------------------------------------------------------------------------------------------------ chia
@router.get('')
def tong_quan(phien: str, bang: str = '', nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    _may(nc)
    ma_phien, h, ten = chon_bang(dv, nc, phien, bang)
    _, rows = doc_bang(dv, nc, ma_phien, h, ten, chi_doc=True)
    return {'phien': ma_phien, 'bang': ten, 'ho_so': cg.ho_so_cua_bang(rows),
            'lan_chia': [_lan_chia_json(c) for c in cg.cac_lan_chia(_td(nc, ma_phien))]}


class Giao(BaseModel):
    ten: str
    ma: list[str]


class Chia(BaseModel):
    phien: str
    bang: str
    giao: list[Giao]


def _tien_to_zip(td):
    """Đường dẫn thư mục phiên bên trong ZIP: 'data/<tỉnh>/<xã>/dot/<phiên>' — giải nén thẳng vào thư mục cài bản chỉ Rà soát."""
    d = Path(td['DOT'])
    try:
        return d.relative_to(config.DATA_ROOT).as_posix()
    except ValueError:
        return '/'.join(('data', *d.parts[-4:]))


@router.post('/chia')
def chia(than: Chia, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    _may(nc)
    ma_phien, h, ten = chon_bang(dv, nc, than.phien, than.bang)
    if ban_tren_phien(dv, ma_phien):
        raise LoiApi(423, DANG_CHAY_VIEC, CAU_BAN)
    td = _td(nc, ma_phien)
    with dv.khoa.giu(f'ra_soat:{dv.root}:{nc.dia_ban}:{ma_phien}', cho=CHO_KHOA,
                     cau='Đang ghi bảng này ở tab khác — chờ vài giây rồi bấm Chia lại.'):
        try:
            kq = cg.chia_phien(td, h, ma_phien, [(g.ten, [dinh_danh.nfc(m) for m in g.ma]) for g in than.giao], _tien_to_zip(td))
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, str(e), truong='giao') from None
        except SystemExit as e:
            raise LoiApi(422, 'loi_nghiep_vu', thong_bao.cau_loi(e)) from None
        except OSError as e:
            raise LoiApi(500, 'loi_ghi', f'Không tạo được gói chia: {thong_bao.cau_loi(e)}') from None
    thieu = sorted({m for n in kq['nguoi'] for m in n['thieu_ho_so']})
    return {'lan_chia': _lan_chia_json(kq),
            'cau': f'Đã chia phiên {ma_phien} thành {len(kq["nguoi"])} phần — mỗi phần một file ZIP, bấm Mở thư mục để lấy file gửi đi.',
            'canh_bao': [f'Không thấy thư mục hồ sơ của {cg.rut_gon(thieu)} trên máy này — gói vẫn có bảng nhưng thiếu ảnh các hồ sơ đó.']
            if thieu else []}


class MoThuMuc(BaseModel):
    phien: str
    id: str


@router.post('/mo-thu-muc')
def mo_thu_muc(than: MoThuMuc, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    _may(nc)
    ma_phien, _, _ = chon_bang(dv, nc, than.phien, '')
    td = _td(nc, ma_phien)
    ma_chia = dinh_danh.trong_danh_sach(than.id, [c['id'] for c in cg.cac_lan_chia(td)], 'id')
    paths.mo_thu_muc(td['DOT'] / cg.THU_MUC / ma_chia)
    return {'cau': 'Đã mở thư mục chứa các file ZIP trong Explorer.'}


# ------------------------------------------------------------------------------------------------ gộp: nạp bảng trả về
def _doc_tep(t):
    """Một file tải lên → (dòng read_review(full=True), đầu chia | None). File hỏng → ValueError (câu cho người dùng)."""
    with tempfile.TemporaryDirectory(prefix='gtdd_gop_') as d:
        p = Path(d) / 'bang.xlsx'
        p.write_bytes(t.doc())
        try:
            return review.read_review(p, full=True), cg.doc_dau_chia(p)
        except SystemExit:
            raise ValueError('không đọc được — không phải bảng rà soát (thiếu tab Rà soát / cột ID dòng) hoặc file hỏng') from None


@router.post('/nap')
def nap(phien: str, bang: str = '', tep: list[UploadFile] = File(...), duong_dan: list[str] = Form([]), nc: NC = Depends(nc_ghi()),
        dv: DichVu = Depends(dich_vu)):
    _may(nc)
    ma_phien, _, ten = chon_bang(dv, nc, phien, bang)
    ok, bo = tai_len.nhan(tep, duong_dan, {'.xlsx'})
    if len(ok) > SO_BANG_TOI_DA:
        raise LoiApi(422, DU_LIEU_SAI, f'Mỗi lần gộp tối đa {SO_BANG_TOI_DA} bảng — chọn ít hơn.', truong='tep')
    td = _td(nc, ma_phien)
    lan_chia = {c['id']: c for c in cg.cac_lan_chia(td)}
    ban, bo_qua = [], [{'ten': t, 'ly_do': ly_do} for t, ly_do in bo]
    for t in ok:
        ten_tep = t.ten.rsplit('/', 1)[-1]
        try:
            rows, dau = _doc_tep(t)
        except ValueError as e:
            bo_qua.append({'ten': ten_tep, 'ly_do': str(e)})
            continue
        if dau and dau.get('phien') != ma_phien:
            bo_qua.append({'ten': ten_tep, 'ly_do': f'bảng này chia từ phiên {dau.get("phien")}, không phải phiên {ma_phien}'})
            continue
        lc = lan_chia.get(dau['id']) if dau else None
        co_goc = bool(lc) and (td['DOT'] / cg.THU_MUC / dau['id'] / cg.TEP_GOC).is_file()
        ng = next((n for n in lc['nguoi'] if n['ten'] == dau.get('nguoi')), None) if lc else None
        ban.append({'ten_tep': ten_tep, 'rows': rows, 'nguoi': (dau or {}).get('nguoi') or '', 'chia': dau['id'] if co_goc else None,
                    'ma': set(dau['ma']) if dau else None, 'da_gop': cg.gio_hien(ng['gop']) if ng and ng.get('gop') else ''})
    if not ban:
        raise LoiApi(422, DU_LIEU_SAI, 'Không có bảng nào dùng được: ' + '; '.join(f'{b["ten"]} — {b["ly_do"]}' for b in bo_qua),
                     truong='tep')
    token = secrets.token_urlsafe(12)
    nho_dem.dat(dv, ('rs_gop', token), {'phien': ma_phien, 'bang': ten, 'dia_ban': nc.dia_ban, 'ban': ban, 'ss': None},
                bo_tien_to=('rs_gop',), giu=SO_LAN_NAP_NHO - 1)
    return {'token': token, 'ban': [{'ten_tep': b['ten_tep'], 'nguoi': b['nguoi'], 'so_dong': len(b['rows']), 'can_goc': b['chia'] is None,
                                     'da_gop': b['da_gop']} for b in ban],
            'bo_qua': bo_qua, 'ung_vien': cg.ung_vien_goc(td) if any(b['chia'] is None for b in ban) else []}


def _lan_nap(dv, nc, token):
    n = nho_dem.lay(dv, ('rs_gop', str(token)))
    if n is None or n['dia_ban'] != nc.dia_ban:
        raise LoiApi(409, DU_LIEU_DOI, CAU_HET_HAN)
    return n


# ------------------------------------------------------------------------------------------------ gộp: so sánh
class SoSanh(BaseModel):
    token: str
    goc: dict[str, str] = {}


def _nhan(b):
    return b['nguoi'] or b['ten_tep']


def _them_json(t, nhan):
    r = t['dong']
    return {'khoa': t['khoa'], 'nguon': t['nguon'], 'nguoi': nhan, 'id': t['id'], 'ma': t['ma'], 'trang_thai': r['_trang_thai'],
            'o': [[cg.NHAN_COT[c], cg.chu_hien(cg.gia_tri(r, c))] for c in cg.COT_SO[1:] if cg.gia_tri(r, c) != '']}


@router.post('/so-sanh')
def so_sanh(than: SoSanh, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    _may(nc)
    n = _lan_nap(dv, nc, than.token)
    ma_phien, h, ten = chon_bang(dv, nc, n['phien'], n['bang'])
    td = _td(nc, ma_phien)
    da_doc = {}
    bo_anh_chup(dv, nc, ma_phien, ten, the_he_moi=False)             # so với bảng chính vừa đọc từ đĩa, không phải ảnh chụp cũ
    pb, chinh = doc_bang(dv, nc, ma_phien, h, ten)

    def goc_cua(i, b):
        khoa = than.goc.get(str(i), '')
        if not b['chia'] and khoa == cg.NGUON_CHINH:                 # bảng sửa trực tiếp: so thẳng với bảng chính (hai chiều)
            return chinh
        p = td['DOT'] / cg.THU_MUC / b['chia'] / cg.TEP_GOC if b['chia'] else cg.duong_goc(td, khoa)
        if p is None or not p.is_file():
            raise LoiApi(422, DU_LIEU_SAI, f'Chưa chọn bản gốc cho bảng {b["ten_tep"]} — chọn bản sao lưu lúc bạn chép bảng này đi.',
                         truong='goc')
        if p not in da_doc:
            try:
                da_doc[p] = review.read_review(p, full=True)
            except SystemExit as e:
                raise LoiApi(422, 'loi_nghiep_vu', thong_bao.cau_loi(e)) from None
        return da_doc[p]

    ban = [{'nhan': _nhan(b), 'rows': b['rows'], 'goc': goc_cua(i, b), 'ma': b['ma']} for i, b in enumerate(n['ban'])]
    for b in ban:
        b['hai_chieu'] = b['goc'] is chinh
    ss = cg.so_sanh(chinh, ban)
    n['ss'] = {'kq': ss, 'chinh': chinh, 'phien_ban': pb}
    nhan = {f'b{i}': b['nhan'] for i, b in enumerate(ban)}
    ten_chu = {r['_id']: cg.chu_hien(r.get('H')) for r in chinh}
    return {'token': than.token, 'phien': ma_phien, 'bang': ten, 'nguon': [{'ma': k, 'nhan': v} for k, v in nhan.items()],
            'so_thang': all(b['hai_chieu'] for b in ban),            # mọi bảng so thẳng: cột Bản gốc trùng cột Bảng chính, giao diện ẩn

            'o': [{'khoa': o['khoa'], 'id': o['id'], 'ma': o['ma'], 'cot': cg.NHAN_COT[o['cot']], 'goc': cg.chu_hien(o['goc']),
                   'chinh': cg.chu_hien(o['chinh']), 'ban': {k: cg.chu_hien(v) for k, v in o['ban'].items()}, 'loai': o['loai'],
                   'chon': o['chon']} for o in ss['o']],
            'them': [_them_json(t, nhan[t['nguon']]) for t in ss['them']],
            'xoa': [{'khoa': x['khoa'], 'id': x['id'], 'ma': x['ma'], 'ten': ten_chu.get(x['id'], ''), 'nguoi': [nhan[k] for k in x['nguon']],
                     'chinh_da_sua': x['chinh_da_sua'], 'ly_do': x['ly_do'], 'chon': x['chon']} for x in ss['xoa']],
            'canh_bao': ss['canh_bao'],
            'thong_ke': {'tu_gop': sum(o['loai'] == 'tu_gop' for o in ss['o']), 'xung_dot': sum(o['loai'] == 'xung_dot' for o in ss['o']),
                         'them': len(ss['them']), 'xoa': len(ss['xoa'])}}


# ------------------------------------------------------------------------------------------------ gộp: ghi
class Ghi(BaseModel):
    token: str
    chon: dict[str, str | bool] = {}


@router.post('/ghi')
def ghi(than: Ghi, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    _may(nc)
    n = _lan_nap(dv, nc, than.token)
    if not n['ss']:
        raise LoiApi(409, DU_LIEU_DOI, 'Chưa so sánh — bấm So sánh trước khi ghi.')
    ma_phien, h, ten = chon_bang(dv, nc, n['phien'], n['bang'])
    ss = n['ss']
    thieu = cg.chua_chon(ss['kq'], than.chon)
    if thieu:
        raise LoiApi(422, DU_LIEU_SAI, f'Còn {len(thieu)} chỗ xung đột chưa chọn — chọn hết rồi ghi.', truong='chon', thieu=thieu[:50])
    if ban_tren_phien(dv, ma_phien):
        raise LoiApi(423, DANG_CHAY_VIEC, CAU_BAN)
    td = _td(nc, ma_phien)
    with dv.khoa.giu(f'ra_soat:{dv.root}:{nc.dia_ban}:{ma_phien}', cho=CHO_KHOA,
                     cau='Đang ghi bảng này ở tab khác — chờ vài giây rồi bấm Ghi lại.'):
        hien, st = phien_ban_bang(dv, nc, ma_phien, h, ten)
        if hien != ss['phien_ban']:
            raise LoiApi(409, DU_LIEU_DOI, CAU_BANG_DOI)
        try:
            kq = cg.ap_dung(h, ss['kq'], than.chon, ss['chinh'], backup_dir=td['RA_SOAT_BACKUP'], mtime=st.st_mtime)
        except review.BangDaDoi:
            raise LoiApi(409, DU_LIEU_DOI, CAU_BANG_DOI) from None
        except PermissionError:
            raise LoiApi(423, FILE_DANG_MO, 'Không ghi được: bảng đang mở trong Excel. Đóng Excel rồi bấm Ghi lại.') from None
        except KeyError as e:
            raise LoiApi(409, DU_LIEU_DOI, f'Không ghi được: {e.args[0] if e.args else e} — bấm So sánh lại.') from None
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, f'Không ghi được: {e.args[0] if e.args else e}') from None
        except OSError as e:
            raise LoiApi(500, 'loi_ghi', f'Không ghi được bảng: {thong_bao.cau_loi(e)} — bấm So sánh lại để xem phần nào đã ghi.') from None
        finally:
            bo_anh_chup(dv, nc, ma_phien, ten)
        nho_dem.bo(dv, ('rs_gop', than.token))
    cg.danh_dau_da_gop(td, {(b['chia'], b['nguoi']) for b in n['ban'] if b['chia']})
    chon_dung = {k: v for k, v in than.chon.items()}
    cg.ghi_nhat_ky(td, {'phien': ma_phien, 'bang': ten, 'ban': [{'ten_tep': b['ten_tep'], 'nguoi': b['nguoi'], 'chia': b['chia']} for b in n['ban']],
                        'ket_qua': {k: v for k, v in kq.items() if k != 'canh_bao'}, 'canh_bao': kq['canh_bao'] + ss['kq']['canh_bao'],
                        'o': [{'id': o['id'], 'cot': cg.NHAN_COT[o['cot']], 'goc': o['goc'], 'chinh': o['chinh'], 'ban': o['ban'],
                               'loai': o['loai'], 'chon': chon_dung.get(o['khoa']) or o['chon']} for o in ss['kq']['o']],
                        'them': [{'nguon': t['nguon'], 'ma': t['ma'], 'bo': chon_dung.get(t['khoa']) is False} for t in ss['kq']['them']],
                        'xoa': [{'id': x['id'], 'chon': chon_dung.get(x['khoa']) or x['chon']} for x in ss['kq']['xoa']]})
    da_hen = False
    if so_nen_bat(nc) and kq['co_trang_thai']:
        so_nen.bo().hen(ma_phien, h, ban=lambda p=ma_phien: ban_tren_phien(dv, p))
        da_hen = True
    phan = [f'sửa {kq["o"]} ô của {kq["dong"]} dòng'] if kq['o'] else []
    phan += [f'thêm {kq["them"]} dòng'] if kq['them'] else []
    phan += [f'xóa {kq["xoa"]} dòng'] if kq['xoa'] else []
    return {'thong_bao': f'Đã gộp vào {ten}: ' + ', '.join(phan) + '.' if phan else 'Không có gì phải ghi — bảng chính đã đủ.',
            'ket_qua': {k: v for k, v in kq.items() if k != 'canh_bao'}, 'canh_bao': kq['canh_bao'], 'so_nen': cau_so_nen(nc, ma_phien),
            'da_hen_so_nen': da_hen}
