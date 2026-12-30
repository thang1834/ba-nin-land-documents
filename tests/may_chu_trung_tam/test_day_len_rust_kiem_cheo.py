"""Kiểm chéo `banin day-len` (PR #703) với `python -m trung_tam.day_len`: các nhánh bộ test của PR chưa phủ — tên lạ trong đường dẫn
URL, thứ tự / tên file (NFD, hoa thường, "-" và "/", tệp rỗng, tệp vài MB), dạng đường dẫn của --tep, đẩy lại lần hai trên cùng máy chủ,
máy chủ trả lời dở / đóng kết nối / chuyển hướng / thân lạ, nhường giữa lượt khi kéo quy chủ về (qua công tắc: bản Python chạy lại cả
lượt — file trên máy phải như khi chỉ chạy bản Python), file đệm danh sách đã làm khi địa bàn không đẩy được.

Dùng máy chủ giả và cây dữ liệu giả của test_day_len_rust.py."""

import json
import os
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

import openpyxl
import pytest
from openpyxl.worksheet.formula import ArrayFormula

import lenh_rust
from test_banin_lenh import can_nhi_phan, nhi_phan

from .test_day_len import MA_DB, PHIEN_MAY, goc, kho  # noqa: F401 — fixture dùng chung
from .test_day_len_rust import MayGia, _chay, _doc_xlsx, _dung, _hai_luot, _so, _yc_so, mau, may  # noqa: F401
from .test_day_len_so_don import so  # noqa: F401

pytestmark = can_nhi_phan
DB = ('data', 'tinh_t', 'xa_p')


def _db(noi):
    return noi.joinpath(*DB)


# ------------------------------------------------------------------------------------------------------------ tên lạ, file, --tep
def test_ma_phien_co_ngoac_vuong_ma_hoa_nhu_httpx(mau, tmp_path, may):
    """httpx (bộ ký tự đường dẫn WHATWG) để nguyên [ ] ^ trong đường dẫn; bản Rust gửi đúng từng byte như vậy với [ ]; ^ thì crate url
    của reqwest đổi thành %5E → bản Rust nhường, chưa gửi gì."""
    import shutil
    dot = _db(mau) / 'dot'
    for ten in ('p[1] {x}', 'p^x'):
        shutil.copytree(dot / PHIEN_MAY, dot / ten)
    _so(*_hai_luot(mau, tmp_path / 'chay', may, ['--phien', 'p[1] {x}', '--bo-qua-ban-do']))
    noi = _dung(mau, tmp_path / 'chay')
    may.lam_moi()
    assert _chay('rs', [MA_DB, '--may-chu', may.url, '--goc', str(noi), '--phien', 'p^x']) == (lenh_rust.CODE_YIELD, '', '')
    assert may.yc == []


def _them_file_la(db):
    """Hồ sơ quét Thôn A + bao_cao_ngay: tên hoa / thường, "-" trước "/", NFD, tệp rỗng, tệp ~3 MB."""
    nfd = unicodedata.normalize('NFD', 'Hồ sơ Đức.pdf')
    tep = {'dau_vao/ho_so_quet/Thôn A/A-b.pdf': b'%PDF ab', 'dau_vao/ho_so_quet/Thôn A/a/b.pdf': b'%PDF a/b',
           'dau_vao/ho_so_quet/Thôn A/B.pdf': b'%PDF B', 'dau_vao/ho_so_quet/Thôn A/b2.pdf': b'%PDF b2',
           f'dau_vao/ho_so_quet/Thôn A/{nfd}': b'%PDF nfd', 'dau_vao/ho_so_quet/Thôn A/rong.pdf': b'',
           'dau_vao/ho_so_quet/Thôn A/to.pdf': os.urandom(3 * 1024 * 1024),
           'bao_cao_ngay/Z.xlsx': b'z', 'bao_cao_ngay/a b/c.xlsx': b'c', f'bao_cao_ngay/{nfd}': b'nfd'}
    for d, nd in tep.items():
        (db / d).parent.mkdir(parents=True, exist_ok=True)
        (db / d).write_bytes(nd)


def test_thu_tu_ten_nfd_tep_rong_tep_to(mau, tmp_path, may):
    _them_file_la(_db(mau))
    py, rs = _hai_luot(mau, tmp_path / 'chay', may, ['--bo-qua-ban-do', '--ho-so-quet', 'Thôn A', '--tep', 'bao_cao_ngay', '--luu-tru'])
    assert py['ma'] == 0, py['ra']
    _so(py, rs)


@pytest.mark.parametrize('duong', ['dau_vao/excel/', './bao_cao_ngay', r'dau_vao\ho_so_quet\Thôn B', 'dau_vao//excel', 'dot/../bao_cao_ngay',
                                   'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', unicodedata.normalize('NFD', 'dau_vao/ho_so_quet/Thôn B')])
def test_dang_duong_dan_cua_tep(mau, tmp_path, may, duong):
    _so(*_hai_luot(mau, tmp_path / 'chay', may, ['--bo-qua-ban-do', '--tep', duong]))


def test_duong_dan_tuyet_doi_cua_tep(mau, tmp_path, may):
    noi = tmp_path / 'chay'
    _so(*_hai_luot(mau, noi, may, ['--bo-qua-ban-do', '--tep', str(_db(noi) / 'bao_cao_ngay')]))


def test_day_lai_lan_hai_khong_tai_lai(mau, tmp_path, may):
    """Hai lượt liền trên cùng máy chủ giả (giữ tệp đã có): lượt hai không tải tệp nào, yêu cầu trùng giữa hai bản."""
    argv = ['--phien', PHIEN_MAY, '--ho-so-quet', 'Thôn A', '--don-ddk', 'Thôn A', '--tep', 'bao_cao_ngay', '--luu-tru']
    kq = []
    for lenh in ('py', 'rs'):
        noi = _dung(mau, tmp_path / 'chay')
        may.lam_moi()
        for _ in range(2):
            may.yc = []
            ma, ra, loi = _chay(lenh, [MA_DB, '--may-chu', may.url, '--goc', str(noi), *argv], {'GTDD_DATA_ROOT': str(noi)})
        kq.append((ma, ra, loi, _yc_so(may.yc)))
    assert kq[0][0] == 0 and not any(m == 'PUT' and d.startswith('/api/v1/nhap/tep/') for m, d, *_ in kq[0][3]), kq[0][1]
    assert kq[1][:2] == kq[0][:2]
    assert kq[1][3] == kq[0][3]


# ------------------------------------------------------------------------------------------------------------ máy chủ lạ
class MayLa(MayGia):
    """Máy chủ giả trả lời thô ở một tuyến: `la(method, duong)` → None (như MayGia) | 'dong' (đóng kết nối, không trả lời) |
    'do' (header + một phần thân rồi đóng) | (mã, header thêm, byte thân)."""

    def __init__(self, la):
        self.yc, self.co, self.doi = [], set(), None
        may = self

        class Xu(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def _lam(self):
                n = int(self.headers.get('Content-Length') or 0)
                than = self.rfile.read(n) if n else b''
                may.yc.append((self.command, self.path, self.headers.get('Content-Type'), self.headers.get('Authorization'), than))
                cach = la(self.command, self.path)
                if cach == 'dong':
                    self.close_connection = True
                    return
                if cach == 'do':
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', '100')
                    self.end_headers()
                    self.wfile.write(b'{"so_dong"')
                    self.wfile.flush()
                    self.close_connection = True
                    return
                if cach is None:
                    ma, ra = may.tra(self.command, self.path, than)
                    cach = (ma, {}, json.dumps(ra, ensure_ascii=False).encode('utf-8'))
                ma, them, b = cach
                self.send_response(ma)
                for k, v in {'Content-Type': 'application/json', **them}.items():
                    self.send_header(k, v)
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            do_GET = do_PUT = do_POST = _lam

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.sv.server_address[1]}'


@pytest.mark.parametrize('kieu', ['dong', 'do', 'chuyen', 'ds_loi', 'loi_tu', 'khong_json', 'than_ds_200', 'loi_so'])
def test_may_chu_tra_loi_la(mau, tmp_path, kieu):
    def la(method, duong):
        if not duong.endswith('/ban-giao'):
            return None
        return {'dong': 'dong', 'do': 'do',
                'chuyen': (301, {'Location': '/api/v1/khac'}, b''),
                'ds_loi': (409, {}, b'["loi", "x"]'),
                'loi_tu': (400, {}, json.dumps({'loi': {'a': 1, 'b': [None, True]}}).encode()),
                'khong_json': (200, {'Content-Type': 'text/html'}, '<p>xin chào</p>'.encode()),
                'than_ds_200': (200, {}, b'[1, 2]'),
                'loi_so': (500, {}, b'{"loi": 12.50}')}[kieu]
    may = MayLa(la)
    try:
        py, rs = _hai_luot(mau, tmp_path / 'chay', may, ['--bo-qua-ban-do'])
    finally:
        may.dong()
    _so(py, rs)


# ------------------------------------------------------------------------------------------------------------ nhường giữa lượt
def test_nhuong_giua_luot_qua_cong_tac_file_tren_may_nhu_ban_python(mau, tmp_path):
    """Kéo quy chủ về: file phân loại của TDP có ô công thức mảng (bản Rust chưa chắc → nhường SAU khi đã ghi nhật ký). Qua công tắc,
    bản Python chạy lại cả lượt; nhật ký + file phân loại trên máy phải như khi chỉ chạy bản Python (quy chủ vẫn ghi vào file phân loại)."""
    f = _db(mau) / 'dot' / 'b1_thon_a' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx'
    wb = openpyxl.load_workbook(f)
    ws = wb['Đất ở - Có chủ']
    ws['A10'] = ArrayFormula('A10', '=SUM(G3:G3)')   # cột Mã tờ-thửa
    wb.save(f)
    ds = [{'ma': '5_1', 'nguoi': 'Người Web', 'gia_tri': {'Tên chủ': 'Chủ Web', 'TDP': 'Thôn A', 'Phiên': 'b1_thon_a',
                                                           'Sheet': 'Đất ở - Có chủ', 'luc': {'Tên chủ': '2026-11-20 09:00:00'}}}]
    may = MayGia(lambda method, duong, j: (200, ds) if duong.endswith('/ban-do/quy-chu-sua') else None)
    bat = {'BANIN_LENH_RUST': 'day-len', 'BANIN_LENH_RUST_TEP': nhi_phan(), 'GTDD_MAY': 'MAY-THU'}
    o = []
    try:
        for env in ({'GTDD_MAY': 'MAY-THU'}, bat):
            noi = _dung(mau, tmp_path / 'chay')
            may.lam_moi()
            ma, ra, loi = _chay('py', [MA_DB, '--may-chu', may.url, '--goc', str(noi)], {'GTDD_DATA_ROOT': str(noi), **env})
            db = _db(noi)
            nk = _doc_xlsx(db / 'ban_do' / 'nhat_ky_quy_chu.xlsx')
            nk = {t: [r[1:] for r in d] for t, d in nk.items()}             # bỏ cột Thời điểm ghi (giờ chạy)
            o.append((ma, nk, _doc_xlsx(f.relative_to(mau).__class__(noi / f.relative_to(mau)))))
    finally:
        may.dong()
    assert o[0][0] == 0
    assert o[1] == o[0]


# ------------------------------------------------------------------------------------------------------------ file đệm
def test_dia_ban_khong_day_duoc_thi_khong_ghi_dem_da_lam(mau, tmp_path):
    """Bản Python đọc danh sách đã làm (ghi file đệm) chỉ sau khi đẩy được địa bàn; địa bàn lỗi thì không có file đệm mới."""
    def doi(method, duong, j):
        return (502, {}) if duong == '/api/v1/nhap/dia-ban' else None
    may = MayGia(doi)
    ds = []
    try:
        for lenh in ('py', 'rs'):
            noi = _dung(mau, tmp_path / 'chay')
            truoc = {p for p in noi.rglob('*') if p.is_file()}
            may.lam_moi()
            ma, _, _ = _chay(lenh, [MA_DB, '--may-chu', may.url, '--goc', str(noi)], {'GTDD_DATA_ROOT': str(noi)})
            ds.append((ma, sorted(str(p.relative_to(noi)) for p in noi.rglob('*') if p.is_file() and p not in truoc)))
    finally:
        may.dong()
    assert ds[0][0] == 1
    assert ds[1] == ds[0]


def test_nhi_phan_khong_chay_duoc_thi_ban_python(mau, tmp_path, may):
    """BANIN_LENH_RUST_TEP trỏ tới file không chạy được (không phải chương trình): bản Python chạy, không vỡ."""
    hong = tmp_path / 'banin.bin'       # không đặt .exe: Windows bật hộp thoại "Unsupported 16-Bit Application" trên máy chạy CI
    hong.write_bytes(b'khong phai chuong trinh')
    noi = _dung(mau, tmp_path / 'chay')
    ma, ra, loi = _chay('py', [MA_DB, '--may-chu', may.url, '--goc', str(noi), '--bo-qua-ban-do'],
                        {'GTDD_DATA_ROOT': str(noi), 'BANIN_LENH_RUST': 'day-len', 'BANIN_LENH_RUST_TEP': str(hong)})
    assert ma == 0 and 'Xong: đã đẩy hết.' in ra, (ra, loi)
    assert lenh_rust.CODE_YIELD == 75


# ------------------------------------------------------------------------------------------------------------ chia lô, cờ riêng lẻ
def test_chia_lo_nhu_ban_python(mau, tmp_path, may):
    """Vượt mọi cỡ lô: 120 hồ sơ (LO_HO_SO 50), 105 đơn (LO_DON 100), 45 tờ một bộ (NHIEU_TO_TOI_DA 40), 2.050 file --tep (LO_BAM 1000,
    LO_CAY 2000)."""
    import shutil

    from .test_day_len_rust import _thua, _to
    from .test_ho_so import _json_hs1
    db = _db(mau)
    hs = db / 'dot' / PHIEN_MAY / 'ho_so'
    for i in range(2, 122):
        (hs / f'HS{i}').mkdir()
        (hs / f'HS{i}' / f'HS{i}.json').write_text(json.dumps({**_json_hs1(), 'ma_ho_so': f'HS{i}'}, ensure_ascii=False), encoding='utf-8')
    ngay = sorted((db / 'nhap_don').iterdir())[-1]
    mau_don = next(p for p in sorted(ngay.iterdir()) if json.loads((p / 'don.json').read_text(encoding='utf-8'))['trang_thai'] == 'da_luu')
    for i in range(105):
        id_ = f'{ngay.name.replace("-", "")}_{i:06d}_{i:04x}'
        shutil.copytree(mau_don, ngay / id_)
        r = json.loads((ngay / id_ / 'don.json').read_text(encoding='utf-8'))
        r.update({'id': id_, 'ma': f'CL {900000 + i}'})
        (ngay / id_ / 'don.json').write_text(json.dumps(r, ensure_ascii=False), encoding='utf-8')
    for so_to in range(100, 145):
        _to(db / 'ban_do' / 'nam', str(so_to), [_thua('1', so_to)])
    nhieu = db / 'bao_cao_ngay' / 'nhieu'
    nhieu.mkdir(parents=True)
    for i in range(2050):
        (nhieu / f'{i:05d}.txt').write_text(f'tệp {i}', encoding='utf-8')
    py, rs = _hai_luot(mau, tmp_path / 'chay', may, ['--phien', PHIEN_MAY, '--tep', 'bao_cao_ngay'])
    assert 'hồ sơ thêm 121' in py['ra'] and '— thêm 108,' in py['ra'] and '2051 file' in py['ra'], py['ra']
    _so(py, rs)


@pytest.mark.parametrize('co', ['--ghi-de', '--ghi-de-da-lam', '--ghi-de-so-don', '--ghi-de-khai-bao', '--ghi-de-bo-ban-do',
                                '--ghi-de-bao-cao-ngay', '--bo-qua-tep', '--go-file-khac'])
def test_moi_co_rieng_le(mau, tmp_path, may, co):
    """Từng cờ một mình (bộ test của PR bật nhiều cờ cùng lúc: đổi chỗ hai cờ không lộ)."""
    _so(*_hai_luot(mau, tmp_path / 'chay', may, ['--phien', PHIEN_MAY, '--ho-so-quet', 'Thôn A', '--tep', 'bao_cao_ngay', co]))
