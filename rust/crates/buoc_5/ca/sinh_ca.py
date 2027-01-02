"""Ca chuẩn của crate buoc_5 (phần tính của scripts/5_export_ocr_report.py), DỮ LIỆU GIẢ.

Mỗi ca là [tên hàm, [tham số…], kết quả bản Python], cùng cách mã hóa với rust/crates/loi/ca/ca.py ('$d' dict giữ thứ tự, '$ngay',
'$t' tuple, '$f' số thực không hữu hạn). Bản Python là chuẩn: hàm gọi đúng hàm của script (nạp bằng importlib vì tên file bắt đầu bằng
số), cấu hình địa bàn / sổ / file mẫu là đồ giả gắn vào lúc gọi. Ca `chay` chạy cả main() trên cây thư mục giả ở BUOC5_GOC (mặc định
thư mục tạm cố định), ghi lại chữ in ra, mã thoát và mọi lần gọi phần đọc ghi; bản Rust nhận cùng dữ liệu qua Nguon giả
(tests/chung/mod.rs).

  python -X utf8 rust/crates/buoc_5/ca/sinh_ca.py          # ghi lại rust/crates/buoc_5/ca/*.json
  python -X utf8 rust/crates/buoc_5/ca/so_ngau_nhien.py    # so hai bản trên hàng nghìn ca ngẫu nhiên (cần nhị phân ví dụ `so`)
"""

import argparse
import contextlib
import copy
import importlib
import io
import json
import math
import os
import random
import shutil
import sys
import tempfile
import types
import unicodedata
from datetime import date, datetime
from pathlib import Path

DAY = Path(__file__).resolve().parent
GOC_DU_AN = DAY.parents[3]
sys.path.insert(0, str(GOC_DU_AN / 'scripts'))

import ban_giao  # noqa: E402
import config  # noqa: E402
import da_lam  # noqa: E402
import thong_bao_kq  # noqa: E402
from ocr import dia_chi, excel_report, ingest, review, validate  # noqa: E402

B5 = importlib.import_module('5_export_ocr_report')
T = importlib.import_module('2_gcn_tracker')
GOC = Path(os.environ.get('BUOC5_GOC') or Path(tempfile.gettempdir()) / 'buoc5_ca_gia')


# ---------------------------------------------------------------- mã hóa (như crates/loi/ca/ca.py)
def ma_hoa(v):
    if v is None or isinstance(v, (bool, str)) or type(v) is int:
        return v
    if type(v) is float:
        return v if math.isfinite(v) else {'$f': repr(v)}
    if type(v) is date:
        return {'$ngay': v.isoformat()}
    if isinstance(v, list):
        return [ma_hoa(x) for x in v]
    if isinstance(v, tuple):
        return {'$t': [ma_hoa(x) for x in v]}
    if isinstance(v, dict):
        return {'$d': [[ma_hoa(k), ma_hoa(x)] for k, x in v.items()]}
    if isinstance(v, Path):
        return str(v)
    raise TypeError(type(v).__name__)


def giai_ma(v):
    if isinstance(v, list):
        return [giai_ma(x) for x in v]
    if isinstance(v, dict):
        (k, x), = v.items()
        return {'$f': float, '$ngay': date.fromisoformat, '$t': lambda x: tuple(giai_ma(y) for y in x),
                '$d': lambda x: {giai_ma(a): giai_ma(b) for a, b in x}}[k](x)
    return v


def ban_sao(v):
    return giai_ma(ma_hoa(v))


# ---------------------------------------------------------------- đồ giả
@contextlib.contextmanager
def dia_ban(cfg, don_vi=None):
    """Cấu hình địa bàn giả: mã xã (chuỗi, hay dict địa chỉ → mã), bảng quy đổi tờ; thôn của phiên (GTDD_DON_VI)."""
    cfg = cfg or {}
    mx, bang = cfg.get('ma_xa'), cfg.get('bang')
    cu = validate.sheet_conversion_table, dia_chi.commune_code, os.environ.get(validate.UNIT_ENV)
    validate.sheet_conversion_table = lambda: copy.deepcopy(bang)
    dia_chi.commune_code = lambda s: mx if isinstance(mx, str) else (mx or {}).get(s, '') if isinstance(mx, dict) else ''
    validate.set_unit(don_vi)
    try:
        yield
    finally:
        validate.sheet_conversion_table, dia_chi.commune_code = cu[0], cu[1]
        validate.set_unit(cu[2])


@contextlib.contextmanager
def bat_in():
    f = io.StringIO()
    with contextlib.redirect_stdout(f):
        yield f


class FakeDT(datetime):
    GIO = datetime(2026, 11, 23, 9, 5, 7)

    @classmethod
    def now(cls, tz=None):
        return cls(*cls.GIO.timetuple()[:6])


@contextlib.contextmanager
def gio_gia(gio):
    cu = B5.datetime
    FakeDT.GIO = datetime.fromisoformat(gio)
    B5.datetime = FakeDT
    try:
        yield
    finally:
        B5.datetime = cu


def make_dl(v):
    if v is None:
        return None
    d = da_lam.DoneList(v['path'], 'BIEU 01')
    for x in v['dong']:
        r = {'dong': x['dong'], 'ma': x['ma'], 'to_thua': x['to_thua'], 'chu': None, 'dia_chi': None}
        if k := da_lam.key_code(x['ma']):
            d.code.setdefault(k, []).append(r)
        if x['to_thua']:
            d.sheet_parcel.setdefault(x['to_thua'], []).append(r)
    return d


class LoiGia(Exception):
    pass


class SoGia:
    """Hàm đánh dấu sổ giả: việc của từng mã tờ-thửa theo `viec` (mặc định khong_co); '__loi__': [loại, câu] → ném lỗi đó."""

    def __init__(self, viec):
        self.viec, self.goi, self.da_nem = viec or {}, [], False

    def danh_dau(self, cap_nhat, **kw):
        self.goi.append({'cap_nhat': [[k, list(v)] for k, v in cap_nhat.items()], 'loai': kw.get('kind'),
                         'thua': [[k, t] for k, t in kw['parcel'].items()] if 'parcel' in kw else None,
                         'tep': [[k, list(x)] for k, x in kw['file'].items()]})
        if '__loi__' in self.viec:
            loai, cau = self.viec['__loi__']
            self.da_nem = True
            raise {'PermissionError': PermissionError, 'RegisterChanged': T.RegisterChanged, 'OldRegisterStructure': T.OldRegisterStructure, 'OSError': OSError,
                   'ValueError': ValueError}[loai](cau)
        kq = {'danh_dau': [], 'da_co': [], 'khong_co': [], 'xung_dot': [], 'khong_ap_dung': [], 'them': [], 'ghi_chu': []}
        for k, (ma, _) in cap_nhat.items():
            v = self.viec.get(k, 'khong_co')
            if v == 'xung_dot':
                kq['xung_dot'].append((k, f'SO_{k}', ma))
            else:
                kq[v if v in kq else 'khong_co'].append(k)
        return kq


# ---------------------------------------------------------------- hàm theo tên ca
def p_tep_ho_so(m, d, cac):
    return {k: [str(p) for p in v] for k, v in B5.file_dossier(m, d, cac).items()}


def p_tep_theo_c(tep, c_don):
    tep = {k: [Path(p) for p in v] for k, v in tep.items()}
    tc, kc = B5.file_by_c(tep, c_don)
    return [{c: {loai: str(p) for loai, p in d.items()} for c, d in tc.items()}, kc, {k: [str(p) for p in v] for k, v in tep.items()}]


def p_merge_review(jr, rv, cfg, don_vi):
    with dia_ban(cfg, don_vi):
        lech = {}
        rows, removed, un = B5.merge_review(jr, rv, lech)
    return [rows, removed, un, lech]


def p_ghep_bang(cac_hs, ra_soat, reviewed, cac_bang, thu_muc, nhan, cfg, don_vi):
    with dia_ban(cfg, don_vi), bat_in() as f:
        g = B5.join_table(cac_hs, Path(ra_soat), reviewed, cac_bang, None if thu_muc is None else Path(thu_muc), nhan)
    return [{'rows': g['rows'], 'removed': g['removed'], 'unreviewed': g['unreviewed'], 'ra_soat': str(g['ra_soat']),
             'json_rows': g['json_rows'], 'la': g['la']}, f.getvalue()]


def p_ghep_don_vi(ma, manifest, rows, cfg):
    with dia_ban(cfg, None):
        g = B5._join_unit(ma, manifest, lambda: {'rows': rows, 'la': os.environ.get(validate.UNIT_ENV) or '<None>'})
    return [g['rows'], g['la']]


def p_loc_da_lam(rows, un, dl):
    g, bo, tt, d = {'rows': rows, 'unreviewed': un}, {}, [], make_dl(dl)
    giu = B5._filter_done(g, d, bo, tt)
    with bat_in() as f:
        B5._report_done(d, bo, tt)
    return [giu, g['da_lam'], g['unreviewed'], {m: [x['dong'] for x in ds] for m, ds in bo.items()}, tt, f.getvalue()]


def p_loc_ban_giao(rows, un, dong, dau, pv):
    g, bo, sua = {'rows': rows, 'unreviewed': un}, {}, {}
    giu = B5._filter_handover(g, ban_giao.latest_by_record(dong), dau, pv, bo, sua)
    return [giu, g['ban_giao'], g['unreviewed'], bo, sua]


def p_tach_va_dem(rows, nj, nr, nl, un, la):
    with bat_in() as f:
        dat, chua = B5._split_mend_count(rows, nj, nr, nl, un)
        cho = sorted(B5.dossier_pending_check_exhausted(rows))
        B5._report_status_invalid(la)
    return [dat, chua, B5._missing_column(chua), cho, f.getvalue()]


def p_cap_nhat_so(rows, viec):
    sg = SoGia(viec)
    kq, thieu = B5.update_number(rows, None, None, sg.danh_dau)
    with bat_in() as f:
        tt = B5._report_update_number(rows, kq, thieu)
    return [kq, thieu, sg.goi, f.getvalue(), tt]


def p_cap_nhat_so_thang(ma, manifest, cac_hs, ra_soat, reviewed, dl, viec, cfg, gio):
    sg = SoGia(viec)
    with dia_ban(cfg), gio_gia(gio), bat_in() as f:
        try:
            t = B5.update_number_month(ma, manifest, cac_hs, Path(ra_soat), reviewed, make_dl(dl), sg.danh_dau)
        except Exception:
            if not sg.da_nem:
                raise
            t = {'$loi': viec['__loi__']}
    return [t, f.getvalue(), sg.goi]


class _Dung(Exception):
    pass


def bat_tham_so(argv, sau_parse=None):
    """Chạy main() tới apply_locality → (args dict, kết quả parser.error / ngày --tb-ngay, parser)."""
    cap = {}
    goc_parse, goc_error, goc_ap = argparse.ArgumentParser.parse_args, argparse.ArgumentParser.error, config.apply_locality

    def parse_args(self, *a, **k):
        ns = goc_parse(self, *a, **k)
        cap['args'], cap['parser'] = dict(vars(ns)), self
        return ns

    def error(self, msg):
        if 'args' in cap:
            cap['ket_qua'] = {'loi': msg}
            raise _Dung()
        raise RuntimeError(f'argparse: {msg}')

    def ap(args):
        cap['ket_qua'] = {'ngay': sys._getframe(1).f_locals['date_notice']}
        raise _Dung()
    argparse.ArgumentParser.parse_args, argparse.ArgumentParser.error, config.apply_locality = parse_args, error, ap
    cu_argv = sys.argv
    sys.argv = ['5_export_ocr_report.py', *argv]
    try:
        with bat_in():
            try:
                B5.main()
            except (_Dung, SystemExit):
                pass
    finally:
        argparse.ArgumentParser.parse_args, argparse.ArgumentParser.error, config.apply_locality = goc_parse, goc_error, goc_ap
        sys.argv = cu_argv
    return cap.get('args'), cap.get('ket_qua'), cap.get('parser')


def p_khai_bao():
    _, _, parser = bat_tham_so(['--dot', 'a'])
    nhom = {id(a) for g in parser._mutually_exclusive_groups for a in g._group_actions}
    ra = []
    for a in parser._actions:
        if isinstance(a, argparse._HelpAction):
            continue
        mv = '' if a.nargs == 0 else parser._get_formatter()._metavar_formatter(a, a.dest.upper())(1)[0]
        ra.append({'ten': list(a.option_strings), 'nargs': a.nargs, 'type': 'int' if a.type is int else None,
                   'choices': list(a.choices) if a.choices else None, 'metavar': mv, 'help': a.help,
                   'nhom': 'ban_giao' if id(a) in nhom else ''})
    return ra


def _fromiso(s):
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


HAM = {
    'same': B5._same, 'fmt': B5._fmt, 'restore_dates': B5._restore_dates, 'ngay_vn': B5._date_vn,
    'fromiso': lambda s: _fromiso(s),
    'bang_tao_sau': B5.tables_created_after, 'khoa_to_thua': B5.key_sheet_parcel, 'khoa_dong': B5.key_row,
    'sap_to_thua': lambda ds: sorted(ds, key=B5._order_sheet_parcel), 'ten_an_toan': B5._name_safety_safety,
    'tep_ho_so': p_tep_ho_so, 'tep_theo_c': p_tep_theo_c, 'merge_review': p_merge_review, 'ghep_bang': p_ghep_bang,
    'ghep_don_vi': p_ghep_don_vi, 'loc_da_lam': p_loc_da_lam, 'loc_ban_giao': p_loc_ban_giao, 'dau_ho_so': ban_giao.content_fingerprints,
    'tach_va_dem': p_tach_va_dem, 'cap_nhat_so': p_cap_nhat_so, 'cap_nhat_so_thang': p_cap_nhat_so_thang,
    'cong_stats': B5._gate_stats, 'khai_bao': p_khai_bao,
}


def ket_qua(ham, vao):
    """Gọi bản Python trên bản sao tham số → kết quả đã mã hóa (lỗi: {'$loi': [loại, câu]})."""
    if ham == 'chay':
        raise ValueError('ca chay dựng bằng chay_ca')
    if ham == 'kiem_tham_so':
        return ma_hoa(vao[1])
    try:
        return ma_hoa(HAM[ham](*ban_sao(vao)))
    except Exception as e:  # noqa: BLE001 — ghi loại lỗi của bản Python
        return {'$loi': [type(e).__name__, str(e)]}


# ---------------------------------------------------------------- dữ liệu giả ngẫu nhiên
HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ']
TEN = ['Văn An', 'Thị Bình', 'Đức Cường', 'Thị Dung', 'Văn Em', 'Thị Gấm']
DIA_CHI = ['Thôn Vũ Xá, xã Cẩm Lý', 'Thôn Giếng, xã Khám Lạng', 'xã Đan Hội', 'Thôn An Đức, xã Cẩm Lý', 'Địa chỉ: Thôn Chợ, xã Vũ Xá.',
           '', 'Thôn Triệu, xã Đan Hội, huyện Lục Nam', 'xã Đại Hội', 'Tổ 3, thị trấn Đồi Ngô']
LOAI_DAT = ['ONT', 'CLN', 'LUC', 'BHK', '', 'odt', 'NTS']
NGUON = ['Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', 'Nhà nước giao đất có thu tiền sử dụng đất',
         'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất', 'Giao đất cũ', '']
THON = ['An Đức', 'Chợ Sa', 'Vũ Xá', 'Bích Động']
BANG = {'xa_moi': 'Cẩm Lý', 'xa_cu': [{'ten': 'Cẩm Lý', 'to_tu': 1, 'to_den': 129, 'cong': 0},
                                      {'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 47, 'cong': 129},
                                      {'ten': 'Đan Hội', 'to_tu': 1, 'to_den': 74, 'cong': 176}],
        'thon_xa_cu': {'An Đức': 'Đan Hội'}}
BANG_VY = {'mac_dinh': [{'to_tu': 1, 'to_den': 54, 'cong': 100}]}


def chon(rd, ds):
    return ds[rd.randrange(len(ds))]


def bien_the(rd, s):
    """Cùng chữ nhưng khác cách viết: NFD, hoa, khoảng trắng, ký tự điều khiển."""
    if not isinstance(s, str) or not s:
        return s
    k = rd.random()
    if k < 0.15:
        return unicodedata.normalize('NFD', s)
    if k < 0.22:
        return f'  {s} '
    if k < 0.27:
        return s.upper()
    if k < 0.3:
        return s + '\x07'
    return s


def cfg_ngau_nhien(rd):
    k = rd.random()
    bang = BANG if k < 0.6 else BANG_VY if k < 0.8 else None if k < 0.92 else {}
    mx = chon(rd, ['07519', '07519', '', {'xã Đan Hội': '07888', 'Thôn Vũ Xá, xã Cẩm Lý': '07519'}])
    return {'ma_xa': mx, 'bang': bang}


def ma_hs(rd, ddk=False):
    if ddk:
        return chon(rd, [f'CHUACOGIAY_07519_{rd.randint(1, 140)}_{rd.randint(1, 300)}', f'DDK_CHUA_RO_{rd.randint(1, 9)}'])
    return chon(rd, ['AA', 'BX', 'CS', 'Đ']) + f' {rd.randint(0, 999999):06d}'


def ngay_str(rd):
    return chon(rd, ['2008-05-01', '2015-01-21', '2009-12-10', '2009-12-09', '', '1999', '2020W011', '20201231', '2020-02-30',
                     '2021-W03-2', '1965-03-02', '0001-01-01'])


def so_to(rd, la=False):
    return chon(rd, [str(rd.randint(1, 200)), f'0{rd.randint(1, 99)}', '12a', '', rd.randint(1, 140), float(rd.randint(1, 60)),
                     str(rd.randint(1, 60)) + '.0', '-5.0', ' 7 '] + (['²', '٣', '0012', '٠٠١٢'] if la else []))


def dong_json(rd, ma, n, ddk=False):
    r = {}
    if rd.random() < 0.8:
        r['_id'] = f'{ma}#{n}' if rd.random() < 0.97 else None
    c = ma if not ma.startswith(('CHUACOGIAY', 'DDK')) else chon(rd, [ma, '', 'CHUACOGIAY_07519_3_4'])
    vals = {
        'C': chon(rd, [c, c, '', 'AA 000001']), 'D': ngay_str(rd), 'E': chon(rd, ['CH01234', '', 'CS 55']),
        'H': f'{chon(rd, HO)} {chon(rd, TEN)}' if rd.random() < 0.9 else '', 'I': chon(rd, ['001087012345', '123456789', '', 'CMND']),
        'J': chon(rd, ['1965', '1965-03-02', '', 'khoảng 1960', '1971-12-31']), 'K': chon(rd, ['Nam', 'Nữ', '']),
        'L': chon(rd, DIA_CHI), 'T': so_to(rd), 'U': so_to(rd), 'V': chon(rd, ['', '', '', '112']), 'W': chon(rd, ['', '', '7']),
        'X': chon(rd, DIA_CHI), 'Z': chon(rd, LOAI_DAT), 'AA': chon(rd, [120.5, 300, '', '1.200,5', 0.1 + 0.2]),
        'AB': chon(rd, NGUON), 'AE': chon(rd, LOAI_DAT), 'AF': chon(rd, ['', 50.0, 75]), 'AG': chon(rd, NGUON), 'AY': chon(rd, ['Loại 4', '', 'Loại 5']),
        'AZ': chon(rd, ['', '012345678']), '_thoi_han': chon(rd, ['Lâu dài', '']),
    }
    for k, v in vals.items():
        if rd.random() < 0.93:
            r[k] = bien_the(rd, v)
    r.update({'_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf' if rd.random() < 0.9 else '', '_file_gt': chon(rd, ['', f'{ma}-GT.pdf']),
              '_rel': 'Chủ trên GCN (1/1)', '_so_trang': '1', '_fields_src': {'C': 'ocr'}})
    if rd.random() < 0.9:
        r['_issues'] = chon(rd, [[], ['mờ'], ['C viết tay', 'D không đủ ngày']])
    if rd.random() < 0.6:
        r['_dia_chi_goc'] = chon(rd, DIA_CHI)
    if ddk and rd.random() < 0.7:
        r['_loai_ho_so'] = 'DDK'
    return r


def gia_tri_bang(rd, c, v):
    """Giá trị như review.read_review trả: D/J ngày / năm / chữ, AA… số thực, cột chữ là chuỗi NFC đã strip."""
    if v in ('', None):
        return ''
    if c in ('D', 'J'):
        try:
            return date.fromisoformat(str(v)) if len(str(v)) == 10 else review.birth_year(v) or (str(v) if c == 'J' else '')
        except ValueError:
            return review.birth_year(v) or (str(v) if c == 'J' else '')
    if c in ('AA', 'AF', 'AK'):
        try:
            return float(v)
        except (TypeError, ValueError):
            return ''
    s = unicodedata.normalize('NFC', str(v)).strip()
    if c in review.TEXT_COLS and s.endswith('.0') and s[:-2].isdigit():
        s = s[:-2]
    return review.clean(s)


def dong_bang(rd, r, cot, trang_thai=None):
    """Dòng bảng rà soát từ dòng máy đọc r, người kiểm sửa vài ô."""
    rec = {'_id': r.get('_id') or '', '_ma_ho_so': r['_ma_ho_so'],
           '_trang_thai': trang_thai or chon(rd, ['Đã kiểm'] * 5 + ['Chưa kiểm', 'Loại bỏ', 'đã kiểm', 'Xong']),
           '_ghi_chu_kiem': chon(rd, [''] * 4 + ['kiểm lại số tờ'])}
    for c in cot:
        v = gia_tri_bang(rd, c, r.get(c, ''))
        k = rd.random()
        if k < 0.08:
            v = ''
        elif k < 0.16:
            v = gia_tri_bang(rd, c, {'C': 'AA 999999', 'D': '2016-06-06', 'H': 'Lê Văn Sửa', 'T': '15', 'U': '20', 'V': '144', 'W': '20',
                                     'X': 'Thôn Vũ Xá, xã Cẩm Lý', 'Z': 'ONT', 'AA': 99.5, 'AB': NGUON[0], 'I': '001087099999',
                                     'J': '1970-01-01'}.get(c, 'sửa'))
        rec[c] = v
    return rec


def phien_ngau_nhien(rd, ma_phien, ddk=False, n_hs=5):
    """→ (JSON hồ sơ, dòng bảng rà soát)."""
    cac_hs, reviewed = [], []
    cot = [c for c, _ in review.DATA_COLUMNS if not (c == '_thoi_han' and rd.random() < 0.3)]
    for _ in range(rd.randint(1, n_hs)):
        ma = ma_hs(rd, ddk or rd.random() < 0.1)
        hs = {'ma_ho_so': ma, 'rows': [dong_json(rd, ma, n, ddk) for n in range(1, rd.randint(1, 4) + 1)]}
        if rd.random() < 0.15:
            hs['id_dau'] = 3
            for n, r in enumerate(hs['rows'], 3):
                r['_id'] = f'{ma}#{n}'
            reviewed.append(dong_bang(rd, {**hs['rows'][0], '_id': f'{ma}#1'}, cot))
        cac_hs.append(hs)
        for r in hs['rows']:
            if rd.random() < 0.92:
                reviewed.append(dong_bang(rd, r, cot))
            if rd.random() < 0.06:
                reviewed.append(dong_bang(rd, r, cot))          # dòng chép trùng ID
    for _ in range(rd.randint(0, 2)):                            # dòng thêm tay / ID máy mất JSON
        ma = chon(rd, [cac_hs[0]['ma_ho_so'], ma_hs(rd, ddk), ''])
        r = dong_json(rd, ma or 'XX 1', 1, ddk)
        r['_id'] = chon(rd, ['', f'{ma}#tay1', f'ZZ {rd.randint(1, 9)}#{rd.randint(1, 4)}', 'XX#'])
        rec = dong_bang(rd, r, cot)
        rec['_ma_ho_so'] = ma
        reviewed.append(rec)
    rd.shuffle(reviewed)
    return cac_hs, reviewed


def dl_ngau_nhien(rd, rows):
    dong, n = [], 5
    for r in rows:
        if rd.random() < 0.15:
            dong.append({'dong': n, 'ma': chon(rd, [str(r.get('C') or ''), r['_ma_ho_so']]), 'to_thua': ''})
        if rd.random() < 0.15:
            dong.append({'dong': n + 1, 'ma': chon(rd, ['', 'BX 000777']),
                         'to_thua': da_lam.parcel_key(r.get('V') or r.get('T'), r.get('W') or r.get('U'))})
        n += 2
    dong.append({'dong': 2, 'ma': 'UBND xã', 'to_thua': '1_1'})
    return {'path': 'D:/du_lieu/Bieu 1 da lam.xlsx', 'dong': dong}


def so_bg_ngau_nhien(rd, ma_list, reviewed, phien=('ocr_an_duc',)):
    dau = ban_giao.content_fingerprints(reviewed)
    dong = []
    for i, ma in enumerate(ma_list):
        if rd.random() < 0.35:
            dong.append({'ma': bien_the(rd, ma).strip(), 'phien': chon(rd, list(phien) + ['ocr_khac']), 'thon': 'An Đức',
                         'bao_cao': chon(rd, ['D:/bc/BaoCao_ThuThap_OCR_an_duc_20-11-2026_10h00.xlsx', 'BaoCao_2.xlsx', '']),
                         'ngay': chon(rd, ['2026-11-20', '2026-11-21T08:00:00', '', 'hôm qua']), 'ghi_chu': '', 'dong': '2',
                         'dau': chon(rd, [dau.get(ma, ''), 'cu000000', '']), 'luc': f'2026-11-2{i % 9}T10:00:00', 'may': 'M1'})
    return dong


# ---------------------------------------------------------------- ca đơn lẻ
def ca_don_le(rd):
    """Một ca ngẫu nhiên của một hàm (trừ chay) → [tên hàm, tham số]."""
    ham = chon(rd, ['same', 'fmt', 'fromiso', 'restore_dates', 'ngay_vn', 'bang_tao_sau', 'khoa_to_thua', 'khoa_dong', 'sap_to_thua',
                    'ten_an_toan', 'tep_ho_so', 'tep_theo_c', 'merge_review', 'merge_review', 'ghep_bang', 'ghep_bang', 'ghep_don_vi',
                    'loc_da_lam', 'loc_ban_giao', 'dau_ho_so', 'tach_va_dem', 'cap_nhat_so', 'cap_nhat_so', 'cap_nhat_so_thang',
                    'cong_stats', 'kiem_tham_so'])
    gia = [None, '', 0, 1, 1.0, 0.0, 1e-10, 3.5, '3.5', ' 3.5 ', '1_0', 'nan', 'inf', 'None', '5', 5, True, False, 'abc',
           unicodedata.normalize('NFD', 'Thị'), 'Thị', date(2020, 1, 2), '2020-01-02', '١٢', 10 ** 18]
    if ham == 'same':
        return ham, [chon(rd, gia), chon(rd, gia)]
    if ham == 'fmt':
        return ham, [chon(rd, gia + [date(5, 1, 2)])]
    if ham == 'fromiso':
        s = chon(rd, ['2020-01-02', '20200102', '2020-W01-1', '2020W011', '2020W01', '2020-W53-7', '2021-W53-1', '20201231ab',
                      '2020-1231', '２020-01-01', '0000-01-01', '9999-W52-6', '0001-W01-1', '2020-02-29', '2019-02-29', '2020-13-01',
                      'abcdefghij', '2020-W00-1', '2020-W01-8', '2026-W48'])
        return ham, [s]
    if ham == 'restore_dates':
        return ham, [{'D': ngay_str(rd), 'J': chon(rd, ['1965-03-02', '2020W01', 5, '١٩٦٥-٠٣-٠٢', '2021-W03-2', '20201231'])}]
    if ham == 'ngay_vn':
        return ham, [chon(rd, ['2026-11-20', '2026-11-21T08:00:00', '', None, 'hôm qua', '20261120', '2026-W47-1xx', 5])]
    if ham == 'bang_tao_sau':
        ten = ['ra_soat.xlsx', 'ra_soat', 'Rà soát An Đức.xlsx', 'Đơn ĐKĐĐ An Đức.xlsx', 'ra_soat_moi_20261101_101010.xlsx',
               'ra_soat_moi_20261102_090000.xlsx', 'ra_soat_moi_20261102_090000', 'bang_tu_dat.xlsx', 'D:/x/ra_soat_moi_20261103_000000.xlsx',
               'ra_soat_moi_٢٠٢٦١١٠٤_000000.xlsx', unicodedata.normalize('NFD', 'Rà soát Vũ Xá.xlsx')]
        return ham, [chon(rd, ten), rd.sample(ten, rd.randint(0, 6))]
    if ham == 'khoa_to_thua':
        return ham, [so_to(rd, True), so_to(rd, True)]
    if ham == 'khoa_dong':
        return ham, [dong_json(rd, ma_hs(rd, rd.random() < 0.3), 1)]
    if ham == 'sap_to_thua':
        return ham, [[f'{so_to(rd, True)}_{so_to(rd, True)}' for _ in range(rd.randint(0, 6))] + chon(rd, [[], ['00012_3', '12_a'], ['²_1']])]
    if ham == 'ten_an_toan':
        return ham, [chon(rd, ['AA 123456', 'a/b:c*?.pdf', ' . ', '', 'tên. ', unicodedata.normalize('NFD', 'Đơn'), 'x\x01y', '...'])]
    if ham == 'tep_ho_so':
        cac = [ma_hs(rd) for _ in range(3)]
        files = [{'ma_ho_so': bien_the(rd, chon(rd, cac + ['ZZ 1'])), 'trang_thai': chon(rd, ['ok', 'ok', 'loi']),
                  'loai': chon(rd, ['GCN', 'GT', 'GCN', 'KHAC']), 'duong_dan': chon(rd, ['A\\b.pdf', 'A/./c.pdf', 'x.pdf', '', 'A\\b.pdf'])}
                 for _ in range(rd.randint(0, 6))]
        return ham, [{'files': files} if rd.random() < 0.9 else {}, '/gia/ho_so', cac + ['']]
    if ham == 'tep_theo_c':
        tep = {ma_hs(rd, True): [chon(rd, ['/h/a-GCN.pdf', '/h/a - gt.pdf', '/h/a_GT.pdf', '/h/aGT.pdf', '/h/a- \tGTx.pdf', '/h/a-GT́.pdf'])
                                for _ in range(rd.randint(0, 3))] for _ in range(3)}
        c_don = {k: [chon(rd, ['', 'C1', 'C2', 'C1']) for _ in range(rd.randint(1, 3))] for k in list(tep)[:2]}
        return ham, [tep, c_don]
    if ham == 'cong_stats':
        return ham, [[{'pdf_hop_le': chon(rd, [1, 2.5, True, 'x']), 'ghi_chu': chon(rd, ['a', 1]), 'ho_so': rd.randint(0, 9)}
                      for _ in range(rd.randint(1, 3))]]
    if ham == 'kiem_tham_so':
        argv = [*chon(rd, [['--dot', 'a'], ['--ca-xa'], [], ['--dot', 'a', 'b']]), *chon(rd, [[], ['--kem-ddk'], ['--thong-bao']]),
                *chon(rd, [[], ['--tb-so-dau', chon(rd, ['0', '3'])], ['--tb-ngay', chon(rd, ['20/11/2026', '2026-11-20', '5/3/2026', ' 5/3/2026',
                           '31/02/2026', '20/11/26', '2026-1-20', '٢٠/١١/٢٠٢٦', '1٢/11/2026', '', '20/11/2026 ', '００/11/2026'])]])]
        args, kq, _ = bat_tham_so(argv)
        return ham, [args, kq]
    cfg = cfg_ngau_nhien(rd)
    ddk = rd.random() < 0.2
    cac_hs, reviewed = phien_ngau_nhien(rd, 'ocr_an_duc', ddk)
    don_vi = chon(rd, [None, 'An Đức', 'Vũ Xá'])
    if ham == 'merge_review':
        jr = [B5._restore_dates(review.deep_clean(dict(r, _id=r.get('_id') or f"{h['ma_ho_so']}#{n}")))
              for h in cac_hs for n, r in enumerate(h['rows'], 1)]
        return ham, [jr, reviewed, cfg, don_vi]
    if ham == 'ghep_bang':
        bang = chon(rd, ['/g/dot/ocr_an_duc/Rà soát An Đức.xlsx', '/g/dot/p/ra_soat.xlsx', '/g/dot/p/ra_soat_moi_20261101_101010.xlsx',
                         '/g/dot/p/tu_dat.xlsx'])
        moi = rd.sample(['ra_soat_moi_20261101_101010.xlsx', 'ra_soat_moi_20261105_080000.xlsx', 'ra_soat_moi_20261106_080000.xlsx',
                         'ra_soat_moi_20261107_080000.xlsx', 'ra_soat_moi_x.xlsx'], rd.randint(0, 5))
        return ham, [cac_hs, bang, reviewed, moi, chon(rd, [None, '/g/dot/p']), chon(rd, ['', '[An Đức] ']), cfg, don_vi]
    rows = p_merge_review([B5._restore_dates(review.deep_clean(dict(r, _id=r.get('_id') or f"{h['ma_ho_so']}#{n}")))
                           for h in cac_hs for n, r in enumerate(h['rows'], 1)], ban_sao(reviewed), cfg, don_vi)[0]
    if ham == 'ghep_don_vi':
        return ham, [chon(rd, ['ocr_an_duc', 'p1']), chon(rd, [{}, {'don_vi': 'An Đức'}, {'don_vi': '  Vũ Xá '}, {'don_vi': '  '}]), rows, cfg]
    un = sum(1 for r in rows if 'Chưa kiểm' in r['_ly_do_chua_dat'])
    if ham == 'loc_da_lam':
        return ham, [rows, un, dl_ngau_nhien(rd, rows)]
    if ham == 'loc_ban_giao':
        mas = list(dict.fromkeys(r['_ma_ho_so'] for r in rows))
        return ham, [rows, un, so_bg_ngau_nhien(rd, mas, reviewed), ban_giao.content_fingerprints(reviewed),
                     chon(rd, ['chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao'])]
    if ham == 'dau_ho_so':
        return ham, [reviewed]
    if ham == 'tach_va_dem':
        return ham, [rows, len(rows) + 1, len(reviewed), rd.randint(0, 3), un, chon(rd, ['', '"x" ở AA 1#1'])]
    viec = {}
    for r in rows:
        k = B5.key_row(r)
        if k and rd.random() < 0.8:
            viec[k] = chon(rd, ['danh_dau', 'da_co', 'khong_co', 'xung_dot', 'khong_ap_dung', 'them', 'ghi_chu'])
    if rd.random() < 0.08:
        viec['__loi__'] = chon(rd, [['PermissionError', 'bị khóa'], ['RegisterChanged', 'đổi'], ['OldRegisterStructure', 'Sổ cấu trúc cũ'],
                                    ['OSError', 'đĩa'], ['ValueError', 'hỏng']])
    if ham == 'cap_nhat_so':
        viec.pop('__loi__', None)
        for r in rows:
            if rd.random() < 0.1:
                r['_ly_do_vw'] = 'Không rõ xã cũ'
        return ham, [rows, viec]
    return ham, ['ocr_an_duc', chon(rd, [{'don_vi': 'An Đức'}, {}]), cac_hs, '/g/dot/ocr_an_duc/Rà soát An Đức.xlsx', reviewed,
                 dl_ngau_nhien(rd, rows) if rd.random() < 0.4 else None, viec, cfg, '2026-11-23T09:05:07']


# ---------------------------------------------------------------- main() trên cây giả
def kich_ban(rd):
    """Một lần chạy main(): phiên, file trên đĩa, đồ giả."""
    thon = rd.sample(THON, rd.randint(1, 3))
    kieu = chon(rd, ['mot', 'mot', 'nhieu', 'ca_xa'])
    phien = {}
    if kieu == 'mot':
        ten = chon(rd, ['ocr_' + config.normalize_name(thon[0]), 'mau_2026-10-21', 'ddk_' + config.normalize_name(thon[0])])
        dot = [ten]
    elif kieu == 'nhieu':
        dot = ['ocr_' + config.normalize_name(t) for t in thon] + (['ocr_an_duc'] if rd.random() < 0.2 else [])
    else:
        dot = ['ocr_' + config.normalize_name(t) for t in thon if rd.random() < 0.8]
        dot += ['ddk_' + config.normalize_name(t) for t in thon if rd.random() < 0.4]
    for ma in dict.fromkeys(dot):
        ddk = ma.startswith('ddk_')
        dv = next((t for t in thon if config.normalize_name(t) == ma.split('_', 1)[1]), None)
        cac_hs, reviewed = phien_ngau_nhien(rd, ma, ddk, 9)
        if rd.random() < 0.7:
            for r in reviewed:
                if r['_trang_thai'] in ('Chưa kiểm', 'đã kiểm', 'Xong') or rd.random() < 0.5:
                    r['_trang_thai'] = 'Đã kiểm'
                for c in ('C', 'D', 'I', 'J', 'T', 'U'):
                    if r.get(c, '') == '' and rd.random() < 0.8:
                        r[c] = {'D': date(2015, 1, 21), 'J': date(1970, 1, 1)}.get(c, '15')
        manifest = {'files': []}
        if dv and rd.random() < 0.9:
            manifest['don_vi'] = dv
        if ddk:
            manifest['loai'] = 'DDK'
        pdf = []
        for hs in cac_hs:
            ma_h = hs['ma_ho_so']
            for loai, ten in (('GCN', f'{ma_h}-GCN.pdf'), ('GT', chon(rd, [f'{ma_h}-GT.pdf', 'scan.pdf', f'{ma_h} - gt.pdf']))):
                if rd.random() < 0.85:
                    tt = chon(rd, ['ok'] * 6 + ['loi'])
                    manifest['files'].append({'ma_ho_so': ma_h, 'trang_thai': tt, 'loai': loai, 'duong_dan': f'{ingest.dossier_folder_name(ma_h)}\\{ten}',
                                              'ten_file': ten, 'ly_do': '' if tt == 'ok' else 'Không đọc được'})
                    if rd.random() < 0.9:
                        pdf.append(f'{ingest.dossier_folder_name(ma_h)}/{ten}')
        phien[ma] = {
            'tong_ket': chon(rd, [{'pdf_hop_le': rd.randint(1, 9), 'pdf_bo_qua': 0, 'pdf_loi': rd.randint(0, 2), 'ho_so': len(cac_hs),
                                   'ty_le': 0.5, 'ghi_chu': 'gia'}] * 12 + [None, 'HONG']),
            'manifest': manifest if rd.random() < 0.97 else 'HONG', 'ho_so': cac_hs, 'reviewed': reviewed, 'pdf': pdf,
            'co_bang': rd.random() < 0.96, 'bang_moi': rd.sample(['ra_soat_moi_20261101_101010.xlsx', 'ra_soat_moi_20990101_000000.xlsx'],
                                                                 rd.randint(0, 1) if rd.random() < 0.3 else 0),
        }
    tat_ca = [r for p in phien.values() for r in p['reviewed']]
    argv = []
    if kieu == 'ca_xa':
        argv += ['--ca-xa'] + (['--kem-ddk'] if rd.random() < 0.5 else [])
        if rd.random() < 0.2:
            argv += ['--dot', dot[0]] if dot else []
    else:
        argv += ['--dot', *dot]
        if rd.random() < 0.05:
            argv += ['--dot', chon(rd, ['29/10', 'a.', 'khong_co'])]
    for co, p in (('--tach-chua-dat', 0.85), ('--khong-cap-nhat-so', 0.15), ('--chi-cap-nhat-so', 0.15), ('--thong-bao', 0.2)):
        if rd.random() < p:
            argv.append(co)
    if rd.random() < 0.4:
        argv += ['--xuat-ho-so', chon(rd, ['theo-ho-so', 'chung'])]
    if '--thong-bao' in argv and rd.random() < 0.5:
        argv += chon(rd, [['--tb-ngay', '20/11/2026'], ['--tb-so-dau', '5'], ['--tb-ngay', '2026-02-30']])
    if rd.random() < 0.2:
        argv.append(chon(rd, ['--ke-ca-da-ban-giao', '--chi-sua-sau-ban-giao']))
    if rd.random() < 0.1 and kieu == 'mot':
        argv += ['--out-dir', str(GOC / 'ra_rieng')]
    if rd.random() < 0.05 and dot:
        argv += ['--ra-soat', str(GOC / 'dot' / dot[0] / chon(rd, ['ra_soat.xlsx', 'khong_co.xlsx']))]
    mas = list(dict.fromkeys(r['_ma_ho_so'] for r in tat_ca if r['_ma_ho_so']))
    rows_gia = [dict(r, V=r.get('V') or r.get('T'), W=r.get('W') or r.get('U')) for r in tat_ca]
    so_bg = so_bg_ngau_nhien(rd, mas, tat_ca, tuple(phien)) if rd.random() < 0.5 else []
    viec = {}
    for r in rows_gia:
        k = da_lam.parcel_key(r.get('V'), r.get('W'))
        if k and rd.random() < 0.7:
            viec[k] = chon(rd, ['danh_dau', 'da_co', 'khong_co', 'xung_dot', 'khong_ap_dung', 'them', 'ghi_chu'])
    if rd.random() < 0.12:
        viec['__loi__'] = chon(rd, [['PermissionError', 'bị khóa'], ['RegisterChanged', 'đổi'], ['OldRegisterStructure', 'Sổ cấu trúc cũ'], ['ValueError', 'hỏng']])
    return {
        'argv': argv, 'thon': thon if rd.random() < 0.95 else [], 'dia_ban': 'bac_ninh/cam_ly', 'cfg': cfg_ngau_nhien(rd), 'phien': phien,
        'mau': {'co': rd.random() < 0.97, 'cong_thuc': ['Y', 'AC', 'AX'], 'dong_cu': rd.randint(0, 3),
                'van_de': [] if rd.random() < 0.95 else ['Thiếu sheet "BIEU 01"']},
        'da_lam': dl_ngau_nhien(rd, rows_gia) if rd.random() < 0.3 else None, 'canh_dl': chon(rd, [''] * 5 + ['Chưa khai danh sách đã làm']),
        'so_ban_giao': so_bg if rd.random() < 0.95 else 'Sổ bàn giao hỏng (BadZipFile)', 'so_theo_doi': rd.random() < 0.85,
        'so_gia': viec, 'extra': {'dong': 7, 'du_CDIJ': 5, 'can_bo_sung': 2, 'chua_dat': 1},
        'check': {'dat': rd.random() < 0.8, 'kiem': ['Y = AA + AF + AK'], 'loi': [] if rd.random() < 0.8 else ['#REF! ở Y7']},
        'thong_bao': chon(rd, [{'tep': None, 'tom_tat': {'ho_so': 0}}, {'tep': str(GOC / 'ThongBao_KetQua.docx'), 'tom_tat': {'ho_so': 2}}]),
        'chep_loi': None if rd.random() < 0.85 else chon(rd, [['PermissionError', 'bị khóa'], ['OSError', 'đĩa đầy']]),
        'gio': chon(rd, ['2026-11-23T09:05:07', '2026-01-02T23:59:00']),
    }


def doc_phien_gia(ma):
    d = GOC / 'dot' / ma
    tm = {'dot': str(d), 'ho_so': str(d / 'ho_so'), 'log': str(d / 'log'), 'bao_cao': str(d / 'bao_cao')}
    if not (d / 'tong_ket.json').exists():
        return {'thu_muc': tm, 'loi': ['chua_co', '', '']}
    ra = {'thu_muc': tm}
    for ten, khoa in (('tong_ket', 'stats'), ('manifest', 'manifest')):
        try:
            with open(d / f'{ten}.json', encoding='utf-8') as f:
                ra[khoa] = json.load(f)
        except (OSError, ValueError) as e:
            return {'thu_muc': tm, 'loi': [ten, type(e).__name__, str(e)]}
    return ra


def chay_ca(kb):
    """Dựng cây giả theo kịch bản, chạy main() của script → (tham số cho bản Rust, kết quả mã hóa)."""
    shutil.rmtree(GOC, ignore_errors=True)
    GOC.mkdir(parents=True)
    config._SMALL_UNIT.clear()
    bang_dong = {}
    for ma, p in kb['phien'].items():
        d = GOC / 'dot' / ma
        d.mkdir(parents=True)
        for ten in ('tong_ket', 'manifest'):
            v = p[ten]
            if v == 'HONG':
                (d / f'{ten}.json').write_text('{"a": ', encoding='utf-8')
            elif v is not None:
                (d / f'{ten}.json').write_text(json.dumps(v, ensure_ascii=False), encoding='utf-8')
        for hs in p['ho_so']:
            t = d / 'ho_so' / ingest.dossier_folder_name(hs['ma_ho_so'])
            t.mkdir(parents=True, exist_ok=True)
            (t / f'{ingest.dossier_folder_name(hs["ma_ho_so"])}.json').write_text(json.dumps(hs, ensure_ascii=False), encoding='utf-8')
        for f in p['pdf']:
            (d / 'ho_so' / f).parent.mkdir(parents=True, exist_ok=True)
            (d / 'ho_so' / f).write_bytes(b'%PDF')
        for b in p['bang_moi']:
            (d / b).write_bytes(b'')
        bang = config.review_table(d)
        if p['co_bang']:
            bang.write_bytes(b'')
        bang_dong[str(bang)] = p['reviewed']
    if '--ra-soat' in kb['argv']:
        r = Path(kb['argv'][kb['argv'].index('--ra-soat') + 1])
        if r.exists():
            bang_dong[str(r)] = next(iter(kb['phien'].values()))['reviewed']
    if kb['mau']['co']:
        (GOC / 'mau.xlsx').write_bytes(b'')
    so_td = GOC / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
    if kb['so_theo_doi']:
        so_td.parent.mkdir(parents=True)
        so_td.write_bytes(b'')
    cac_dot = [m for m in kb['argv'][kb['argv'].index('--dot') + 1:] if not m.startswith('--')] if '--dot' in kb['argv'] else []
    ten_phien = list(dict.fromkeys(list(kb['phien']) + cac_dot + [f(t) for t in kb['thon'] for f in (config.ocr_session_of, config.dkdd_session_of)]))
    vao = {
        'goc': str(GOC), 'dia_ban': kb['dia_ban'], 'thon': kb['thon'], 'cau_khai': config.declared_locality_sentence('thon'),
        'co_tong_ket': [m for m in ten_phien if not config.session_code_error(m) and (GOC / 'dot' / m / 'tong_ket.json').exists()],
        'phien': {m: {'doc': doc_phien_gia(m), 'bang': str(config.review_table(GOC / 'dot' / m)),
                      'json': [json.loads(p.read_text(encoding='utf-8')) for p in ingest.find_dossier_json(GOC / 'dot' / m)],
                      'bang_moi': [p.name for p in (GOC / 'dot' / m).glob('ra_soat_moi_*.xlsx')]}
                  for m in ten_phien if not config.session_code_error(m)},
        'bang_dong': bang_dong, 'tep_co_san': sorted(str(p) for p in GOC.rglob('*') if p.is_file()),
        'mau': kb['mau'], 'da_lam': kb['da_lam'], 'canh_dl': kb['canh_dl'], 'so_ban_giao': kb['so_ban_giao'], 'cfg': kb['cfg'],
        'bao_cao_ocr': str(GOC / 'bao_cao_ocr'), 'so_theo_doi': so_td.name if kb['so_theo_doi'] else None, 'so_gia': kb['so_gia'],
        'extra': kb['extra'], 'check': kb['check'], 'thong_bao': kb['thong_bao'], 'chep_loi': kb['chep_loi'], 'gio': kb['gio'],
    }
    vao = ma_hoa(vao)                                    # chụp trước khi bản Python chạy (có hàm sửa tại chỗ)
    su_kien, sg = [], SoGia(kb['so_gia'])
    ghi = lambda *x: su_kien.append(ma_hoa(list(x)))  # noqa: E731

    def write_report(template, rows, out_path, batch_id, stats, chua_dat=()):
        ghi('ghi_bao_cao', str(template), rows, str(out_path), batch_id, stats, list(chua_dat))
        return out_path, dict(kb['extra'])

    def recalc_check(p, n, log_dir):
        ghi('kiem_tinh_lai', str(p), n, str(log_dir))
        return copy.deepcopy(kb['check'])

    def mark_collected(path, cap_nhat, backup_dir, **kw):
        try:
            return sg.danh_dau(cap_nhat, **kw)
        finally:
            ghi('danh_dau', sg.goi[-1])

    goc_copy = shutil.copy2

    def copy2(a, b):
        if kb['chep_loi']:
            raise {'PermissionError': PermissionError, 'OSError': OSError}[kb['chep_loi'][0]](kb['chep_loi'][1])
        ghi('copy', str(a), str(b))
        return goc_copy(a, b)

    def xuat_tb(rows, bao_cao, ngay=None, so_dau=None, dd=None):
        print('\n[7] Thông báo kết quả đăng ký đất đai (hồ sơ đơn ĐKĐĐ chưa có GCN)...')
        ghi('thong_bao', rows, str(bao_cao), ngay, so_dau)
        t = kb['thong_bao']
        return (Path(t['tep']) if t['tep'] else None), copy.deepcopy(t['tom_tat'])

    def dump(obj, f, **kw):
        ghi('ghi_kiem', f.name, json.loads(json.dumps(obj, default=str, ensure_ascii=False)))

    def ban_giao_doc(_):
        if isinstance(kb['so_ban_giao'], str):
            raise ValueError(kb['so_ban_giao'])
        return copy.deepcopy(kb['so_ban_giao'])

    thay = [
        (config, 'apply_locality', lambda args: None), (config, 'read_villages', lambda: list(kb['thon'])),
        (config, 'batch_folder', lambda ma: {k: GOC / 'dot' / ma / v for k, v in (('BATCH', ''), ('DOSSIER', 'ho_so'), ('LOG', 'log'),
                                                                                    ('REPORT', 'bao_cao'), ('SUMMARY', 'tong_ket.json'))}),
        (config, 'date_folder', lambda goc, luc=None: Path(goc) / FakeDT.now().strftime(config.DATE_FOLDER_PATTERN)),
        (config, 'write_json', lambda p, obj, *a, **k: ghi('ghi_tom_tat', str(p), obj)),
        (config, 'LOCALITY', kb['dia_ban']), (config, 'OCR_REPORT_DIR', GOC / 'bao_cao_ocr'), (config, 'TRACKING_PATH', so_td),
        (config, 'TRACKING_BACKUP', GOC / 'theo_doi' / 'sao_luu'), (config, 'EXCEL_OCR_TEMPLATE', GOC / 'mau.xlsx'),
        (excel_report, 'check_template', lambda p: ({'formulas': kb['mau']['cong_thuc'], 'old_rows': kb['mau']['dong_cu']},
                                                    list(kb['mau']['van_de']))),
        (excel_report, 'write_report', write_report), (excel_report, 'recalc_check', recalc_check),
        (da_lam, 'hay_none', lambda *a, **k: (make_dl(kb['da_lam']), kb['canh_dl'])),
        (ban_giao, 'read_entries', ban_giao_doc), (ban_giao, 'ledger_path', lambda *a: GOC / 'ban_giao.xlsx'),
        (review, 'read_review', lambda p, full=False: copy.deepcopy(bang_dong[str(p)])),
        (T, 'mark_collected', mark_collected), (shutil, 'copy2', copy2), (thong_bao_kq, 'export', xuat_tb),
        (B5, 'json', types.SimpleNamespace(dump=dump, load=json.load, loads=json.loads, dumps=json.dumps)),
    ]
    cu = [(m, k, getattr(m, k)) for m, k, _ in thay]
    args_cap = {}
    goc_parse, goc_error = argparse.ArgumentParser.parse_args, argparse.ArgumentParser.error

    def parse_args(self, *a, **k):
        ns = goc_parse(self, *a, **k)
        args_cap['args'] = dict(vars(ns))
        return ns

    def error(self, msg):
        raise SystemExit(('__2__', msg))
    for m, k, v in thay:
        setattr(m, k, v)
    argparse.ArgumentParser.parse_args, argparse.ArgumentParser.error = parse_args, error
    cu_argv, sys.argv = sys.argv, ['5_export_ocr_report.py', *kb['argv']]
    try:
        with dia_ban(kb['cfg']), gio_gia(kb['gio']), bat_in() as f:
            try:
                B5.main()
                ra = {'thoat': 0, 'cau': None}
            except SystemExit as e:
                if isinstance(e.code, tuple):
                    ra = {'thoat': 2, 'cau': e.code[1]}
                else:
                    ra = {'thoat': 1, 'cau': e.code}
            except Exception as e:  # noqa: BLE001
                ra = {'$loi': [type(e).__name__, str(e)]}
    finally:
        for m, k, v in cu:
            setattr(m, k, v)
        argparse.ArgumentParser.parse_args, argparse.ArgumentParser.error = goc_parse, goc_error
        sys.argv = cu_argv
    vao['$d'].append(['ts', ma_hoa(args_cap.get('args'))])
    if '$loi' in ra:
        return vao, ra
    if ra['thoat'] == 2:
        return vao, ma_hoa(ra)
    kq = ma_hoa({'thoat': ra['thoat'], 'cau': ra['cau'], 'in': f.getvalue()})
    kq['$d'].append(['su_kien', su_kien])
    return vao, kq


# ---------------------------------------------------------------- ghi ca
def ca_co_dinh():
    """Ca biên viết tay."""
    ca = [('khai_bao', [])]
    for s in ['2020-01-02', '20201231ab', '2020W011xx', '2020-W53-7', '2021-W53-1', '9999-W52-6', '0001-W01-1', '２020-01-01']:
        ca.append(('fromiso', [s]))
    for a, b in [(None, ''), (None, 'None'), (1, 1.0), (1, '1'), (1.0, '1'), (0.1 + 0.2, 0.3), ('nan', float('nan')),
                 (date(2020, 1, 2), '2020-01-02'), (True, 1.0), ('Thị', unicodedata.normalize('NFD', 'Thị'))]:
        ca.append(('same', [a, b]))
    return ca


def sinh(n_moi_ham, hat=20261123):
    rd = random.Random(hat)
    theo = {}
    for ham, vao in ca_co_dinh():
        theo.setdefault(ham, []).append([ham, ma_hoa(vao), ket_qua(ham, vao)])
    dem = {}
    while any(dem.get(h, 0) < n_moi_ham for h in HAM_SINH):
        ham, vao = ca_don_le(rd)
        if dem.get(ham, 0) >= n_moi_ham:
            continue
        dem[ham] = dem.get(ham, 0) + 1
        theo.setdefault(ham, []).append([ham, ma_hoa(vao), ket_qua(ham, vao)])
    for _ in range(n_moi_ham * 10 // 3):
        vao, kq = chay_ca(kich_ban(rd))
        theo.setdefault('chay', []).append(['chay', [vao], kq])
    return theo


HAM_SINH = ['same', 'fmt', 'fromiso', 'restore_dates', 'ngay_vn', 'bang_tao_sau', 'khoa_to_thua', 'khoa_dong', 'sap_to_thua',
            'ten_an_toan', 'tep_ho_so', 'tep_theo_c', 'merge_review', 'ghep_bang', 'ghep_don_vi', 'loc_da_lam', 'loc_ban_giao', 'dau_ho_so',
            'tach_va_dem', 'cap_nhat_so', 'cap_nhat_so_thang', 'cong_stats', 'kiem_tham_so']


def ghi(p, ds):
    p.write_text('[\n' + ',\n'.join(json.dumps(c, ensure_ascii=False, separators=(',', ':')) for c in ds) + '\n]\n', encoding='utf-8')


def main():
    theo = sinh(int(sys.argv[1]) if len(sys.argv) > 1 else 15)
    for f in DAY.glob('*.json'):
        f.unlink()
    nhom = {'ghep': ['merge_review', 'ghep_bang', 'ghep_don_vi', 'tach_va_dem'], 'loc': ['loc_da_lam', 'loc_ban_giao', 'dau_ho_so'],
            'so': ['cap_nhat_so', 'cap_nhat_so_thang', 'khoa_to_thua', 'khoa_dong', 'sap_to_thua'],
            'ho_so': ['tep_ho_so', 'tep_theo_c', 'ten_an_toan'], 'chay': ['chay', 'cong_stats', 'kiem_tham_so', 'khai_bao']}
    da = set()
    for ten, hams in nhom.items():
        ds = [c for h in hams for c in theo.get(h, [])]
        da.update(hams)
        ghi(DAY / f'{ten}.json', ds)
    ghi(DAY / 'gia_tri.json', [c for h, cs in theo.items() if h not in da for c in cs])
    print({h: len(c) for h, c in theo.items()}, 'tổng', sum(len(c) for c in theo.values()))


if __name__ == '__main__':
    main()
