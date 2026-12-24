"""Chia phiên Rà soát OCR cho nhiều người (chế độ máy) và gộp các bảng trả về bằng so ba chiều (13/11/2026, người dùng: "chạy bằng
local thì tôi hay chia ra cho đồng nghiệp cùng xử lý, xong sau đó merge lại hơi tốn thời gian … nên làm diffchecker để merge").

Chia: mỗi phần một ZIP (chỉ hồ sơ được giao + bảng rà soát đã lọc còn dòng của các hồ sơ đó), giải nén vào thư mục cài bản chỉ Rà soát.
Giao diện chia theo số phần, tên phần là "Phần 1", "Phần 2"… (13/11/2026, người dùng: "chia mấy phần là được, cần gì quan tâm chia cho
ai"); lõi vẫn nhận tên bất kỳ. Bảng trong ZIP mang tab ẩn `_CHIA` (mã lần chia, tên phần, mã hồ sơ được giao). Máy chính giữ `dot/<phiên>/chia/<mã lần chia>/`:
`goc.xlsx` (bảng lúc chia — bản gốc để so), `chia.json`, các ZIP.

Gộp: bảng rà soát không có cột người sửa / giờ sửa, nên so BA CHIỀU theo `ID dòng` × cột: bản gốc lúc chia, bảng chính hiện tại, từng
bảng trả về. Chỉ một bên đổi (hoặc nhiều bên đổi cùng giá trị) → tự gộp; đổi khác nhau → xung đột, người gộp chọn. Dòng thêm tay
(`<Mã>#tay<n>` mới, hoặc dòng không ID gõ trong Excel) → thêm (update_review tự đánh lại số). Dòng có ở gốc mà mất ở bảng trả về → đề
xuất xóa. Bảng không có tab `_CHIA` (chép cả phiên rồi sửa trực tiếp, không qua nút Chia): mặc định so thẳng với bảng chính hiện tại
(hai chiều — mọi ô khác coi là bảng kia sửa, dòng thiếu mặc định giữ); bảng chính đã sửa sau lúc chép thì người gộp chọn bản sao lưu lúc
chép làm bản gốc để so ba chiều.

Module thuần (không FastAPI): router ui/api/routers/ra_soat_ocr_chia_gop.py gọi vào.
"""

import json
import re
import shutil
import zipfile
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import openpyxl

import excel_io
import loi_rust
from core import ra_soat
from ocr import ingest, review

TAB_CHIA = '_CHIA'
THU_MUC = 'chia'
TEP_GOC = 'goc.xlsx'
TEP_CHIA = 'chia.json'
THU_MUC_NHAT_KY = 'gop_ra_soat'
COT_SO = ['_trang_thai', '_ghi_chu'] + [c for c, _ in review.DATA_COLUMNS]
NHAN_COT = {'_trang_thai': 'Trạng thái rà soát', '_ghi_chu': 'Ghi chú người kiểm',
            **{c: review.data_header(c, ten) for c, ten in review.DATA_COLUMNS}}
DONG_TAY = re.compile(r'.+#tay\d+')
NGUON_GOC, NGUON_CHINH = 'goc', 'chinh'
XOA, GIU = 'xoa', 'giu'


# ------------------------------------------------------------------------------------------------ giá trị ô
def gia_tri(r, cot):
    """Giá trị một cột của dòng read_review ('_ghi_chu' nằm ở khóa '_ghi_chu_kiem'); thiếu → ''."""
    v = r.get('_ghi_chu_kiem' if cot == '_ghi_chu' else cot, '')
    return '' if v is None else v


def bang_nhau(a, b):
    """Hai giá trị ô coi là một: None = '', số lệch < 1e-9."""
    a, b = ('' if a is None else a), ('' if b is None else b)
    so = (int, float)
    if isinstance(a, so) and isinstance(b, so) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) < 1e-9
    return a == b


def chu_hien(v):
    """Giá trị ô → chữ hiện trên bảng so sánh (ngày dd/mm/yyyy, số bỏ .0)."""
    if v is None or v == '':
        return ''
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return v.strftime('%d/%m/%Y')
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f'{v:.10g}'
    return str(v)


def _khoa_dong(r):
    """Dấu vân một dòng (mã hồ sơ + mọi cột so) — nhận dòng thêm tay trùng nhau."""
    return (r['_ma_ho_so'],) + tuple(chu_hien(gia_tri(r, c)) for c in COT_SO)


# ------------------------------------------------------------------------------------------------ chia
def ho_so_cua_bang(rows):
    """[{ma, so_dong, chua}] theo thứ tự bảng — bảng hồ sơ của hộp Chia phiên."""
    kq = {}
    for r in rows:
        ma = r['_ma_ho_so']
        if not ma:
            continue
        d = kq.setdefault(ma, {'ma': ma, 'so_dong': 0, 'chua': 0})
        d['so_dong'] += 1
        d['chua'] += r['_trang_thai'] == review.STATUS_CHUA
    return list(kq.values())


def _kiem_giao(giao, ma_bang):
    """giao: [(tên người, [mã hồ sơ])] → [(tên, tên file an toàn, [mã])]; sai → ValueError (câu cho người dùng)."""
    kq, da_ten, da_ma = [], set(), {}
    for ten, ma in giao:
        ten = ' '.join(str(ten or '').split())
        tep = ingest.ten_thu_muc_ho_so(ten)
        if not ten or not tep:
            raise ValueError('Tên người nhận còn trống — gõ tên từng người.')
        if tep.casefold() in da_ten:
            raise ValueError(f'Tên người nhận "{ten}" bị trùng — mỗi người một tên khác nhau.')
        da_ten.add(tep.casefold())
        ma = list(dict.fromkeys(ma))
        if not ma:
            raise ValueError(f'{ten} chưa được giao hồ sơ nào — giao ít nhất một hồ sơ hoặc bỏ người này.')
        for m in ma:
            if m not in ma_bang:
                raise ValueError(f'Hồ sơ {m} không có trong bảng rà soát — bấm ↻ Đọc lại rồi chia lại.')
            if m in da_ma:
                raise ValueError(f'Hồ sơ {m} đang giao cho cả {da_ma[m]} và {ten} — mỗi hồ sơ chỉ giao một người.')
            da_ma[m] = ten
        kq.append((ten, tep, ma))
    if not kq:
        raise ValueError('Chưa giao hồ sơ cho ai.')
    return kq


@loi_rust.chon_sua('loc_bang_ra_soat', lambda g, ra, nguon, dich, mas, dau: g(nguon, ra or dich, mas, dau), file_index=1)
def loc_bang(nguon, dich, mas, dau):
    """Chép bảng rà soát `nguon` sang `dich`, tab Rà soát chỉ còn dòng của các mã hồ sơ `mas` (giữ định dạng, ô vàng, tab phụ), thêm tab
    ẩn `_CHIA`: ô A1 = JSON `dau`, từ A2 mỗi ô một mã hồ sơ. → số dòng còn lại."""
    mas = set(mas)
    wb = review._mo_ghi(nguon)
    ws = wb[review.SHEET]
    cm = review._header_map(ws)['Mã hồ sơ']
    bo = [r for r in range(2, ws.max_row + 1) if review._chu(ws.cell(r, cm).value) not in mas]
    con = ws.max_row - 1 - len(bo)
    khuc = []                                           # gộp dòng liền nhau thành khúc, xóa từ dưới lên (ít lần dời ô)
    for r in bo:
        if khuc and khuc[-1][0] + khuc[-1][1] == r:
            khuc[-1][1] += 1
        else:
            khuc.append([r, 1])
    for r, n in reversed(khuc):
        ws.delete_rows(r, n)
    if ws.auto_filter.ref:
        ws.auto_filter.ref = f'A1:{openpyxl.utils.get_column_letter(ws.max_column)}{max(2, con + 1)}'
    if TAB_CHIA in wb.sheetnames:
        del wb[TAB_CHIA]
    ws2 = wb.create_sheet(TAB_CHIA)
    ws2['A1'] = json.dumps(dau, ensure_ascii=False)
    for i, m in enumerate(sorted(mas), 2):
        excel_io.dat_chu(ws2.cell(i, 1), m)             # mã hồ sơ "=…" là chữ, không thành công thức
        ws2.cell(i, 1).number_format = '@'
    ws2.sheet_state = 'hidden'
    wb.save(dich)
    return con


def doc_dau_chia(path):
    """Tab ẩn `_CHIA` của một bảng → {id, phien, nguoi, luc, bang, ma: [mã]}; bảng không có tab (hoặc tab hỏng) → None."""
    try:
        wb = openpyxl.load_workbook(path, read_only=True)
    except Exception:                                  # noqa: BLE001 — file không phải xlsx: nơi gọi báo qua read_review
        return None
    try:
        if TAB_CHIA not in wb.sheetnames:
            return None
        hang = [r[0] if r else None for r in wb[TAB_CHIA].iter_rows(values_only=True)]
        dau = json.loads(hang[0])
        if not isinstance(dau, dict) or not dau.get('id'):
            return None
        dau['ma'] = [review._chu(v) for v in hang[1:] if v not in (None, '')]
        return dau
    except (ValueError, TypeError, IndexError):
        return None
    finally:
        wb.close()


def chia_phien(td, bang, phien, giao, tien_to_zip, luc=None):
    """Chia bảng `bang` của phiên cho từng người. td: config.thu_muc_dot(phiên); giao: [(tên người, [mã hồ sơ])]; tien_to_zip: đường dẫn
    của thư mục phiên bên trong ZIP ('data/<tỉnh>/<xã>/dot/<phiên>'). → nội dung chia.json (thêm 'thu_muc'). ValueError khi giao sai."""
    rows = review.read_review(bang)
    ds = _kiem_giao(giao, {r['_ma_ho_so'] for r in rows})
    luc = luc or datetime.now()
    ma_chia = luc.strftime('%Y%m%d_%H%M%S')
    d = td['DOT'] / THU_MUC / ma_chia
    n = 1
    while d.exists():
        n += 1
        d = td['DOT'] / THU_MUC / f'{ma_chia}_{n}'
    ma_chia = d.name
    d.mkdir(parents=True)
    shutil.copy2(bang, d / TEP_GOC)
    tien_to = tien_to_zip.strip('/')
    nguoi = []
    for ten, tep, ma in ds:
        tam = d / f'_{tep}.xlsx.tmp'
        so_dong = loc_bang(bang, tam, ma, {'id': ma_chia, 'phien': phien, 'nguoi': ten, 'luc': luc.isoformat(timespec='seconds'),
                                           'bang': bang.name})
        ten_zip = f'{phien}__{tep}.zip'
        thieu = []
        try:
            with zipfile.ZipFile(d / ten_zip, 'w', zipfile.ZIP_STORED) as z:           # PDF không nén thêm được: chỉ đóng gói
                z.write(tam, f'{tien_to}/{bang.name}')
                for x in (td['MANIFEST'], td['TONG_KET']):
                    if x.is_file():
                        z.write(x, f'{tien_to}/{x.name}')
                for m in ma:
                    hs = td['HO_SO'] / ingest.ten_thu_muc_ho_so(m)
                    if not hs.is_dir():
                        thieu.append(m)
                        continue
                    for f in sorted(p for p in hs.rglob('*') if p.is_file()):
                        z.write(f, f'{tien_to}/ho_so/{f.relative_to(td["HO_SO"]).as_posix()}')
        finally:
            tam.unlink(missing_ok=True)
        nguoi.append({'ten': ten, 'ma': ma, 'so_dong': so_dong, 'zip': ten_zip, 'thieu_ho_so': thieu, 'gop': None})
    kq = {'id': ma_chia, 'phien': phien, 'luc': luc.isoformat(timespec='seconds'), 'bang': bang.name, 'nguoi': nguoi}
    (d / TEP_CHIA).write_text(json.dumps(kq, ensure_ascii=False, indent=1), encoding='utf-8')
    return {**kq, 'thu_muc': d}


def cac_lan_chia(td):
    """Các lần chia của phiên (nội dung chia.json), mới nhất trước."""
    goc = td['DOT'] / THU_MUC
    kq = []
    for f in sorted(goc.glob(f'*/{TEP_CHIA}'), reverse=True) if goc.is_dir() else []:
        try:
            kq.append(json.loads(f.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
    return kq


def lan_chia_json(c):
    """Nội dung chia.json của một lần chia → JSON cho hộp Chia phiên (giờ ở dạng hiện)."""
    return {'id': c['id'], 'luc': gio_hien(c.get('luc')), 'bang': c.get('bang', ''),
            'nguoi': [{'ten': n['ten'], 'so_ho_so': len(n.get('ma', [])), 'so_dong': n.get('so_dong', 0), 'zip': n.get('zip', ''),
                       'thieu_ho_so': n.get('thieu_ho_so', []), 'gop': gio_hien(n['gop']) if n.get('gop') else ''} for n in c.get('nguoi', [])]}


def danh_dau_da_gop(td, da_gop, luc=None):
    """Ghi giờ gộp vào chia.json. da_gop: [(mã lần chia, tên người)]."""
    luc = (luc or datetime.now()).isoformat(timespec='seconds')
    for ma_chia in {m for m, _ in da_gop}:
        f = td['DOT'] / THU_MUC / ma_chia / TEP_CHIA
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for ng in d.get('nguoi', []):
            if (ma_chia, ng.get('ten')) in da_gop:
                ng['gop'] = luc
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')


# ------------------------------------------------------------------------------------------------ bản gốc để so
def ung_vien_goc(td):
    """Bản gốc chọn được cho bảng trả về không có tab `_CHIA`: bảng chính hiện tại (so thẳng hai bảng — mặc định của màn hình Gộp), bảng
    lúc chia của từng lần chia + các bản sao lưu của phiên, mới nhất trước. → [{khoa, nhan}] — `khoa` chỉ là tên trong danh sách này
    (duong_goc kiểm lại, không nhận đường dẫn; khóa NGUON_CHINH không có đường dẫn — nơi gọi dùng dòng bảng chính)."""
    kq = [{'khoa': NGUON_CHINH, 'nhan': 'Bảng chính hiện tại (so thẳng hai bảng)'}]
    for c in cac_lan_chia(td):
        if (td['DOT'] / THU_MUC / c['id'] / TEP_GOC).is_file():
            kq.append({'khoa': f'chia:{c["id"]}', 'nhan': f'Bảng lúc chia {gio_hien(c.get("luc"))}'})
    sl = td['RA_SOAT_BACKUP']
    for f in sorted(sl.glob('*.xlsx'), key=lambda p: p.stat().st_mtime, reverse=True) if sl.is_dir() else []:
        kq.append({'khoa': f'sao_luu:{f.name}', 'nhan': f'Bản sao lưu {datetime.fromtimestamp(f.stat().st_mtime):%d/%m/%Y %H:%M:%S}'})
    return kq


def gio_hien(iso):
    try:
        return f'{datetime.fromisoformat(iso):%d/%m/%Y %H:%M}'
    except (TypeError, ValueError):
        return str(iso or '')


def duong_goc(td, khoa):
    """Khóa của ung_vien_goc → Path; khóa lạ (và NGUON_CHINH — không phải file) → None."""
    if khoa == NGUON_CHINH or khoa not in {u['khoa'] for u in ung_vien_goc(td)}:
        return None
    loai, _, ten = khoa.partition(':')
    return td['DOT'] / THU_MUC / ten / TEP_GOC if loai == 'chia' else td['RA_SOAT_BACKUP'] / ten


# ------------------------------------------------------------------------------------------------ so ba chiều
def so_sanh(chinh, ban):
    """So bảng chính hiện tại với các bảng trả về.

    chinh: dòng read_review(full=True) của bảng chính. ban: [{'nhan': tên người / tên file, 'rows': dòng bảng trả về, 'goc': dòng bản
    gốc của bảng đó, 'ma': tập mã hồ sơ được giao | None (cả bảng), 'hai_chieu': True khi không có bản gốc — 'goc' chính là dòng bảng
    chính (so thẳng hai bảng: mọi ô khác bảng chính coi là bảng kia sửa)}] — nguồn thứ i mang mã 'b<i>'.
    → {'o': [ô đổi], 'them': [dòng thêm], 'xoa': [dòng đề xuất xóa], 'canh_bao': [câu]}:
    - ô: {khoa, id, ma, cot, goc, chinh, ban: {nguồn: giá trị}, loai: 'tu_gop' | 'xung_dot', chon: nguồn mặc định | None}
    - thêm: {khoa, nguon, id, ma, dong}
    - xóa: {khoa, id, ma, nguon: [nguồn], chinh_da_sua, hai_chieu, ly_do (không xóa được vì…) | '', chon: 'xoa' | 'giu' | None} — dòng
      chỉ thiếu ở bảng so thẳng (hai_chieu) mặc định GIỮ: không có bản gốc thì không biết bảng kia xóa hay bảng chính mới thêm.
    """
    cm = {r['_id']: r for r in chinh if r['_id']}
    thu_tu = {r['_id']: i for i, r in enumerate(chinh)}
    tay_chinh = Counter(_khoa_dong(r) for r in chinh if not r['_id'] or DONG_TAY.fullmatch(r['_id']))
    o, them, xoa, canh_bao = {}, [], {}, []
    for i, b in enumerate(ban):
        nguon, nhan, pham_vi = f'b{i}', b['nhan'], b['ma']
        goc = {r['_id']: r for r in b['goc'] if r['_id']}
        goc_khong_id = Counter(_khoa_dong(r) for r in b['goc'] if not r['_id'])
        thay, ngoai, mat, la, trung_id, da_co = set(), set(), [], [], [], 0
        for r in b['rows']:
            _id, ma = r['_id'], r['_ma_ho_so']
            if pham_vi is not None and ma and ma not in pham_vi:
                ngoai.add(ma)
                continue
            if _id and _id in thay:
                trung_id.append(_id)
                continue
            if _id and _id in goc:
                thay.add(_id)
                g = goc[_id]
                doi = [c for c in COT_SO if not bang_nhau(gia_tri(r, c), gia_tri(g, c))]
                if not doi:
                    continue
                m = cm.get(_id)
                if m is None:
                    mat.append(_id)
                    continue
                for c in doi:
                    it = o.setdefault((_id, c), {'khoa': f'o|{_id}|{c}', 'id': _id, 'ma': ma, 'cot': c, 'goc': gia_tri(g, c),
                                                 'chinh': gia_tri(m, c), 'ban': {}})
                    it['ban'][nguon] = gia_tri(r, c)
            elif not _id or DONG_TAY.fullmatch(_id):
                k = _khoa_dong(r)
                if not _id and goc_khong_id[k] > 0:              # dòng không ID đã có sẵn lúc chia
                    goc_khong_id[k] -= 1
                    continue
                if not ma:
                    canh_bao.append(f'{nhan}: có dòng thêm tay không có Mã hồ sơ — bỏ qua.')
                    continue
                if tay_chinh[k] > 0:                             # gộp lại lần hai: dòng này đã vào bảng chính
                    tay_chinh[k] -= 1
                    da_co += 1
                    continue
                them.append({'khoa': f'them|{len(them)}', 'nguon': nguon, 'id': _id, 'ma': ma, 'dong': r})
            else:
                la.append(_id)
        # so thẳng một bảng không có phần giao (sửa trực tiếp): hồ sơ vắng hẳn trong bảng đó là chưa ai làm, không phải bị xóa —
        # chỉ đề xuất xóa dòng của hồ sơ bảng đó có (17/11: gộp file nửa phiên + Xóa hết đã xóa dòng của 206 hồ sơ chưa kiểm)
        co_mat = {r['_ma_ho_so'] for r in b['rows'] if r['_ma_ho_so']} if b.get('hai_chieu') and pham_vi is None else None
        vang = set()
        for _id, g in goc.items():
            if _id in thay or _id not in cm or (pham_vi is not None and g['_ma_ho_so'] not in pham_vi):
                continue
            if co_mat is not None and g['_ma_ho_so'] not in co_mat:
                vang.add(g['_ma_ho_so'])
                continue
            x = xoa.setdefault(_id, {'khoa': f'xoa|{_id}', 'id': _id, 'ma': g['_ma_ho_so'], 'nguon': [], 'hai_chieu': True,
                                     'chinh_da_sua': any(not bang_nhau(gia_tri(cm[_id], c), gia_tri(g, c)) for c in COT_SO)})
            x['nguon'].append(nguon)
            x['hai_chieu'] = x['hai_chieu'] and bool(b.get('hai_chieu'))
        if ngoai:
            canh_bao.append(f'{nhan}: bỏ qua dòng của hồ sơ không giao cho người này ({rut_gon(sorted(ngoai))}).')
        if vang:
            canh_bao.append(f'{nhan}: không có {len(vang)} hồ sơ của bảng chính — coi là chưa làm, giữ nguyên ({rut_gon(sorted(vang))}).')
        if mat:
            canh_bao.append(f'{nhan}: bỏ qua phần sửa của dòng không còn trong bảng chính ({rut_gon(mat)}).')
        if la:
            canh_bao.append(f'{nhan}: bỏ qua dòng có ID không có ở bản gốc ({rut_gon(la)}).')
        if trung_id:
            canh_bao.append(f'{nhan}: ID dòng bị lặp ({rut_gon(trung_id)}) — chỉ lấy dòng đầu.')
        if da_co:
            canh_bao.append(f'{nhan}: {da_co} dòng thêm tay đã có trong bảng chính (bảng này gộp rồi?) — không thêm lần nữa.')
    ds_o = []
    for it in o.values():
        khac = []
        for v in it['ban'].values():
            if not any(bang_nhau(v, k) for k in khac):
                khac.append(v)
        chinh_doi = not bang_nhau(it['chinh'], it['goc'])
        if len(khac) == 1 and bang_nhau(it['chinh'], khac[0]):
            continue                                             # bảng chính đã mang đúng giá trị này
        if len(khac) == 1 and not chinh_doi:
            it['loai'], it['chon'] = 'tu_gop', next(iter(it['ban']))
        else:
            it['loai'], it['chon'] = 'xung_dot', None
        ds_o.append(it)
    ds_o.sort(key=lambda it: (thu_tu.get(it['id'], 0), COT_SO.index(it['cot'])))
    ds_xoa = sorted(xoa.values(), key=lambda x: thu_tu.get(x['id'], 0))
    for x in ds_xoa:
        x['ly_do'] = ra_soat.ly_do_khong_xoa(chinh, cm[x['id']]) or ''
        x['chon'] = GIU if x['ly_do'] or x['hai_chieu'] else None if x['chinh_da_sua'] else XOA
    return {'o': ds_o, 'them': them, 'xoa': ds_xoa, 'canh_bao': canh_bao}


def nhan_ban(b):
    """Tên một bảng trả về trên màn hình Gộp: tên phần (tab `_CHIA`), không có thì tên file."""
    return b['nguoi'] or b['ten_tep']


def ket_qua_json(ss, ban, chinh):
    """Kết quả so_sanh → JSON cho màn hình Gộp (giá trị ô ở dạng chữ hiện) — dùng chung cho máy chủ giao diện trên máy và máy chủ trung
    tâm. ban: danh sách đã truyền cho so_sanh (mỗi phần tử có 'nhan', 'hai_chieu'); chinh: dòng bảng chính lúc so."""
    nhan = {f'b{i}': b['nhan'] for i, b in enumerate(ban)}
    ten_chu = {r['_id']: chu_hien(r.get('H')) for r in chinh}

    def them(t):
        r = t['dong']
        return {'khoa': t['khoa'], 'nguon': t['nguon'], 'nguoi': nhan[t['nguon']], 'id': t['id'], 'ma': t['ma'], 'trang_thai': r['_trang_thai'],
                'o': [[NHAN_COT[c], chu_hien(gia_tri(r, c))] for c in COT_SO[1:] if gia_tri(r, c) != '']}
    return {'nguon': [{'ma': k, 'nhan': v} for k, v in nhan.items()],
            'so_thang': all(b['hai_chieu'] for b in ban),            # mọi bảng so thẳng: cột Bản gốc trùng cột Bảng chính, giao diện ẩn
            'o': [{'khoa': o['khoa'], 'id': o['id'], 'ma': o['ma'], 'cot': NHAN_COT[o['cot']], 'goc': chu_hien(o['goc']),
                   'chinh': chu_hien(o['chinh']), 'ban': {k: chu_hien(v) for k, v in o['ban'].items()}, 'loai': o['loai'],
                   'chon': o['chon']} for o in ss['o']],
            'them': [them(t) for t in ss['them']],
            'xoa': [{'khoa': x['khoa'], 'id': x['id'], 'ma': x['ma'], 'ten': ten_chu.get(x['id'], ''), 'nguoi': [nhan[k] for k in x['nguon']],
                     'chinh_da_sua': x['chinh_da_sua'], 'ly_do': x['ly_do'], 'chon': x['chon']} for x in ss['xoa']],
            'canh_bao': ss['canh_bao'],
            'thong_ke': {'tu_gop': sum(o['loai'] == 'tu_gop' for o in ss['o']), 'xung_dot': sum(o['loai'] == 'xung_dot' for o in ss['o']),
                         'them': len(ss['them']), 'xoa': len(ss['xoa'])}}


def rut_gon(ds, n=8):
    ds = list(dict.fromkeys(ds))
    return ', '.join(ds[:n]) + (f' … (+{len(ds) - n})' if len(ds) > n else '')


def chua_chon(kq, chon):
    """Khóa của các mục xung đột chưa có lựa chọn."""
    thieu = [it['khoa'] for it in kq['o'] if (chon.get(it['khoa']) or it['chon']) is None]
    return thieu + [x['khoa'] for x in kq['xoa'] if (chon.get(x['khoa']) or x['chon']) is None]


def ke_hoach_ghi(kq, chon, chinh):
    """Phần tính của ap_dung (không đọc ghi) → {'changes', 'moi' (như update_review nhận), 'xoa': [ID dòng xóa được, theo thứ tự xóa], 'o':
    số ô sửa, 'co_trang_thai', 'canh_bao'}. Còn xung đột chưa chọn, lựa chọn không hợp lệ → ValueError."""
    thieu = chua_chon(kq, chon)
    if thieu:
        raise ValueError(f'Còn {len(thieu)} chỗ xung đột chưa chọn — chọn hết rồi ghi.')
    ds_xoa = [x for x in kq['xoa'] if (chon.get(x['khoa']) or x['chon']) == XOA]
    bo = {x['id'] for x in ds_xoa}
    changes, so_o, co_tt = {}, 0, False
    for it in kq['o']:
        c = chon.get(it['khoa']) or it['chon']
        if c == NGUON_CHINH or it['id'] in bo:
            continue
        if c != NGUON_GOC and c not in it['ban']:
            raise ValueError(f'Lựa chọn không hợp lệ cho {it["id"]} · {NHAN_COT[it["cot"]]}.')
        v = it['goc'] if c == NGUON_GOC else it['ban'][c]
        if bang_nhau(v, it['chinh']):
            continue
        changes.setdefault(it['id'], {})[it['cot']] = v
        so_o += 1
        co_tt = co_tt or (it['cot'] == '_trang_thai' and v != review.STATUS_CHUA)
    moi = []
    for t in kq['them']:
        if chon.get(t['khoa'], True) is False:
            continue
        r = t['dong']
        nr = {'_ma_ho_so': r['_ma_ho_so'], '_trang_thai': r['_trang_thai'], '_ghi_chu': gia_tri(r, '_ghi_chu'),
              '_file_gcn': r.get('_file_gcn') or '', '_file_gt': r.get('_file_gt') or ''}
        nr.update({c: gia_tri(r, c) for c, _ in review.DATA_COLUMNS})
        moi.append(nr)
        co_tt = co_tt or r['_trang_thai'] != review.STATUS_CHUA
    con, xoa, canh_bao = list(chinh), [], []
    for x in ds_xoa:
        row = next((r for r in con if r['_id'] == x['id']), None)
        ly_do = ra_soat.ly_do_khong_xoa(con, row) if row else 'dòng không còn trong bảng'
        if ly_do:
            canh_bao.append(f'Không xóa dòng {x["id"]}: {ly_do}')
            continue
        con.remove(row)
        xoa.append(x['id'])
    return {'changes': changes, 'moi': moi, 'xoa': xoa, 'o': so_o, 'co_trang_thai': co_tt, 'canh_bao': canh_bao}


def ap_dung(path, kq, chon, chinh, backup_dir=None, mtime=None):
    """Ghi kết quả gộp vào bảng chính `path`. kq: kết quả so_sanh; chon: {khóa mục: lựa chọn} — ô: 'goc' | 'chinh' | 'b<i>'; xóa: 'xoa'
    | 'giu'; thêm: True | False (thiếu → mặc định của so_sanh; thêm mặc định True). chinh: dòng bảng chính lúc so.
    Một lần update_review cho mọi ô sửa + dòng thêm (một bản sao lưu, kiểm mtime), rồi xóa từng dòng. Còn xung đột chưa chọn →
    ValueError. → {'o', 'dong', 'them', 'xoa', 'co_trang_thai', 'canh_bao'}; lỗi ghi ném như update_review."""
    kh = ke_hoach_ghi(kq, chon, chinh)
    path = Path(path)
    if kh['changes'] or kh['moi']:
        review.update_review(path, kh['changes'], new_rows=kh['moi'], backup_dir=backup_dir, mtime=mtime)
        mtime = None
    for _id in kh['xoa']:
        review.xoa_dong_review(path, _id, backup_dir=backup_dir, mtime=mtime)
        mtime = None
    return {'o': kh['o'], 'dong': len(kh['changes']), 'them': len(kh['moi']), 'xoa': len(kh['xoa']), 'co_trang_thai': kh['co_trang_thai'],
            'canh_bao': kh['canh_bao']}


def ghi_nhat_ky(td, noi_dung, luc=None):
    """Nhật ký một lần gộp → log/gop_ra_soat/<giờ>.json (giá trị ô ghi dạng chữ). → Path."""
    luc = luc or datetime.now()
    d = td['LOG'] / THU_MUC_NHAT_KY
    d.mkdir(parents=True, exist_ok=True)
    f = d / f'{luc:%Y%m%d_%H%M%S_%f}.json'
    f.write_text(json.dumps({'luc': luc.isoformat(timespec='seconds'), **noi_dung}, ensure_ascii=False, indent=1, default=chu_hien),
                 encoding='utf-8')
    return f
