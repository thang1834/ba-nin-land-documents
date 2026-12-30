"""Tuyến A5 (nạp xlsx), A6 (so sánh), A7 (ghi) chia/gộp của cửa Rust
(rust/crates/may_chu/src/tuyen_ghi/chia_gop.rs) so với máy chủ Python.

Mỗi test chạy cùng một kịch bản trên Python rồi qua cửa (`rust ghi *`),
so từng trả lời (mã, JSON, thứ tự khóa — token/mã lần chia/giờ được chuẩn
hóa trước khi so) và ảnh chụp các bảng liên quan. Kịch bản dùng chung dữ
liệu gieo của A1/A2 (`_gieo_chia`: HS1 3 dòng, HS2 2 dòng, CHUACOGIAY 1 dòng).

Dữ liệu phân biệt (bài học #989):
- A6 bắt buộc có cả 3 chiều khác nhau ở cùng 1 ô (HS1#2 · J: gốc 1955 ·
  chính 1979 · phần 1981);
- A7 bắt buộc có ca ô người khác sửa sau lúc so (giữ giá trị họ + `canh_bao`
  + đếm `giu_cua_nguoi_khac`).

Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật.
"""

import dataclasses
import http.client
import io
import json
import re
import zipfile

import httpx
import openpyxl
import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_chia_gop_a1a2 import _gieo_chia
from .test_cua_rust_ghi import (
    B,
    GIO,
    _anh,
    _bo_dem,
    _so_anh,
    _so_tra_loi,
    _tra_bo_dem,
    sessionmaker_,
)

PO = '/api/v1/phien-ocr'
CG = PO + '/{po_a}/chia-gop'
MA_CHIA = re.compile(r'^\d{8}_\d{6}(_\d+)?$')
TOKEN = re.compile(r'^[A-Za-z0-9_-]{16}$')
GIAO = [{'ten': 'Phần 1', 'ma': ['HS1']},
        {'ten': 'Phần 2', 'ma': ['HS2', 'CHUACOGIAY_07519_1_1']}]
TUYEN = {('PUT', '/api/v1/phien-ocr/{id}/chia-gop/nap'), ('POST', '/api/v1/phien-ocr/{id}/chia-gop/so-sanh'),
         ('POST', '/api/v1/phien-ocr/{id}/chia-gop/ghi')}      # test_cua_rust_ghi.py: các tuyến này phủ ở file này — thân trả lời
        # so py/rs ở các ca A5/A6/A7, test_chia_nap_so_ghi_deu_do_ban_rust_tra_loi khẳng định phía trả lời là bản Rust


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử, kho tệp đã đặt."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_chia_gop_a5a6a7')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten = tm, engine_thu, http_that.kiem_csdl_thu(url_thu)
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist),
                         file_store=str(tm / 'kho'))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    m.cum = cum
    m.ds_cua = []
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        m.ds_cua.append(m.cua)
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        m.py.close()
        m.rs.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


# ------------------------------------------------------------------------------------------------------------ trợ giúp
GIO_PHUT = re.compile(r'\d{2}:\d{2}')     # luc/gio HH:MM: hai lượt py/rs cách nhau có thể qua ranh giới phút (flake a6/a7)
# luc/gop/da_gop dạng hiện của lan_chia_json/gio_hien: 'dd/mm/yyyy HH:MM' — Kiểm tổng #736 đỏ
# test_a7_ghi_da_gop_ghi_gio_gop vì _chuan chưa chuẩn hóa dạng này, hai lượt qua ranh giới phút là lệch.
GIO_HIEN = re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}')


def _la_gio(x):
    return isinstance(x, str) and bool(GIO_PHUT.fullmatch(x) or GIO_HIEN.fullmatch(x))


def _chuan(v, token=''):
    """Chuẩn hóa trước khi so py/rs: token ngẫu nhiên, mã lần chia theo giây, giờ ISO, luc/gio/gop/da_gop dạng hiện."""
    if isinstance(v, dict):
        return {k: ('GIỜ' if k in ('gio', 'luc', 'gop', 'da_gop') and _la_gio(x)
                    else {c: ('GIỜ' if _la_gio(g) else _chuan(g, token))
                          for c, g in x.items()} if k == 'luc' and isinstance(x, dict)
                    else _chuan(x, token)) for k, x in v.items()}
    if isinstance(v, list):
        return [_chuan(x, token) for x in v]
    if isinstance(v, str):
        if token and v == token:
            return 'TOKEN'
        if MA_CHIA.fullmatch(v):
            return 'MA_CHIA'
        if TOKEN.fullmatch(v) and token:
            return 'TOKEN'
        return GIO_HIEN.sub('GIỜ', GIO.sub('GIỜ', v))
    return v


def test_chuan_gio_hien_qua_ranh_gioi_phut():
    """Hồi quy Kiểm tổng #736: luc/gop/da_gop dạng 'dd/mm/yyyy HH:MM' của hai lượt py/rs
    qua ranh giới phút phải chuẩn hóa bằng nhau; '' (chưa gộp) vẫn khác giờ đã gộp."""
    a = [{'id': '20261220_033000', 'luc': '20/12/2026 03:30', 'bang': 'ra_soat.xlsx',
          'nguoi': [{'ten': 'Phần 1', 'gop': '20/12/2026 03:30', 'da_gop': '20/12/2026 03:30'},
                    {'ten': 'Phần 2', 'gop': ''}]}]
    b = [{'id': '20261220_033100', 'luc': '20/12/2026 03:31', 'bang': 'ra_soat.xlsx',
          'nguoi': [{'ten': 'Phần 1', 'gop': '20/12/2026 03:31', 'da_gop': '20/12/2026 03:31'},
                    {'ten': 'Phần 2', 'gop': ''}]}]
    assert _chuan(a, '') == _chuan(b, '')
    b[0]['nguoi'][1]['gop'] = '20/12/2026 03:31'
    assert _chuan(a, '') != _chuan(b, '')


def _chia(kh, h, po, giao=None):
    r = kh.post(f'{PO}/{po}/chia-gop/chia', headers=h,
                json={'bang': 'ra_soat.xlsx', 'giao': giao or GIAO})
    assert r.status_code == 201, r.text
    return r.json()['lan_chia']


def _zip(kh, h, po, lan_id, phan):
    r = kh.get(f'{PO}/{po}/chia-gop/{lan_id}/zip', headers=h, params={'phan': phan})
    assert r.status_code == 200, r.text
    return zipfile.ZipFile(io.BytesIO(r.content))


def _bang_tra_ve(z, tmp_path, ten='tra_ve.xlsx', sua=None, them=(), xoa=()):
    """Bảng trong ZIP của một phần → file người nhận trả về sau khi sửa."""
    _, review = RS.error()
    bang = next(n for n in z.namelist() if n.endswith('/ra_soat.xlsx'))
    tmp_path.mkdir(parents=True, exist_ok=True)      # _so_hai_ban chạy trong tmp_path/'py' và 'rs' chưa có sẵn
    f = tmp_path / ten
    f.write_bytes(z.read(bang))
    if sua or them:
        review.update_review(f, sua or {}, new_rows=list(them))
    for _id in xoa:
        review.delete_review_row(f, _id)
    return f


def _bo_tab_chia(f):
    """Xóa tab ẩn `_CHIA` khỏi bảng: update_review giữ nguyên tab nên chỉ chép bảng lúc chia
    rồi sửa thì tab vẫn còn — muốn thử đường "bảng không có tab _CHIA" phải xóa tay."""
    wb = openpyxl.load_workbook(f)
    if '_CHIA' in wb.sheetnames:
        del wb['_CHIA']
    wb.save(f)


def _nap(kh, h, po, tep, token='', ten=None, bang='ra_soat.xlsx'):
    duong = f'{PO}/{po}/chia-gop/nap'
    if isinstance(tep, (bytes, bytearray)):
        return kh.put(duong, headers=h, params={'bang': bang, 'ten': ten or 'bang.xlsx', 'token': token},
                      content=bytes(tep))
    return kh.put(duong, headers=h, params={'bang': bang, 'ten': ten or tep.name, 'token': token},
                  content=tep.read_bytes())


def _so(kh, h, po, token, goc=None):
    return kh.post(f'{PO}/{po}/chia-gop/so-sanh', headers=h, json={'token': token, 'goc': goc or {}})


def _ghi(kh, h, po, token, chon=None, khoa='k-ghi'):
    return kh.post(f'{PO}/{po}/chia-gop/ghi', headers={**h, 'Idempotency-Key': khoa},
                   json={'token': token, 'chon': chon or {}})


def _dong_db(m, ma_dong):
    with sessionmaker_(m) as p:
        return p.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == ma_dong)).scalar()


def _luu(kh, h, m, ma_dong, form, trang_thai='Chưa kiểm'):
    bg = _dong_db(m, ma_dong)
    r = kh.patch(f'/api/v1/ra-soat-dong/{bg.id}', headers=h,
                 json={'phien_ban': bg.phien_ban, 'form': form, 'trang_thai': trang_thai, 'ghi_chu': ''})
    assert r.status_code == 200, r.text
    return r.json()


def _anh_gop(m, po):
    """Ảnh chụp các bảng gộp dùng (gop_nap_bang, gop_ket_qua_so, ra_soat_dong, lich_su, viec sổ nền)."""
    with m.engine.connect() as kn:
        def dem(bang, dk=''):
            return kn.execute(text(f'SELECT count(*) FROM {bang} {dk}')).scalar()
        return {
            'nap': dem('gop_nap_bang'),
            'so': dem('gop_ket_qua_so'),
            # ma_dong KHÔNG duy nhất: EP#1 có 2 dòng (cùng phiên ep, khác bảng ra_soat.xlsx /
            # ra_soat_cu_20261101.xlsx, gia_tri 'Ép' vs 'Cũ'). ORDER BY chỉ ma_dong thì thứ tự
            # 2 dòng này không xác định — bảng bị DELETE + gieo lại trước mỗi lượt (_gieo/don_bang)
            # nên layout heap đổi theo lịch sử suite + autovacuum, py và rs có thể thấy thứ tự khác
            # nhau → so 'anh' lúc đậu lúc đỏ, test đỏ đổi giữa các lần chạy (đợt 4). Thêm bang, id
            # làm tiebreaker để thứ tự luôn xác định (bang 'ra_soat.xlsx' < 'ra_soat_cu...' nên
            # giữ đúng thứ tự thường thấy trước đây).
            'dong': [(r.ma_dong, r.trang_thai, json.dumps(r.gia_tri, ensure_ascii=False, sort_keys=True))
                     for r in kn.execute(text(
                         "SELECT ma_dong, trang_thai, gia_tri FROM ra_soat_dong ORDER BY ma_dong, bang, id"))],
            'ls_gop': dem('lich_su', "WHERE nguon = 'gop' AND bang = 'ra_soat_dong'"),  # cột `nguon` chỉ có ở `lich_su`; `tn_lich_su` không có cột này
            'viec_so_nen': dem('viec', f"WHERE khoa_trung = 'so_nen:{po}:ra_soat.xlsx'"
                                       " AND trang_thai IN ('cho', 'dang_lam')"),
        }


def _kich_ban(m, kh, tmp, sua1=None, them1=(), xoa1=(), sua2=None, them2=(), xoa2=(),
              luu_truoc_so=(), luu_sau_so=(), goc=None, chon=None, ghi=False, khoa='k-ghi',
              nap1='phan1.xlsx', nap2='phan2.xlsx', giao=None):
    """Kịch bản chuẩn: chia → 2 bảng trả về → nạp → (sửa chính trước so) → so → (sửa chính sau so) → ghi.

    Trả dict các trả lời + ảnh DB; mỗi test tự khẳng định trên lượt py và so py == rs đã chuẩn hóa.
    """
    c = _gieo_chia(m)
    h, po = c['h']['nv'], c['po_a']
    lan = _chia(kh, h, po, giao)
    tv1 = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp, nap1, sua1, them1, xoa1)
    tv2 = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 2'), tmp, nap2, sua2, them2, xoa2)
    r1 = _nap(kh, h, po, tv1)
    assert r1.status_code == 200, r1.text
    token = r1.json()['token']
    r2 = _nap(kh, h, po, tv2, token=token)
    assert r2.status_code == 200, r2.text
    for ma_dong, form in luu_truoc_so:
        _luu(kh, h, m, ma_dong, form)
    r_so = _so(kh, h, po, token, goc)
    assert r_so.status_code == 200, r_so.text
    for ma_dong, form in luu_sau_so:
        _luu(kh, h, m, ma_dong, form)
    ra = {'lan': lan, 'nap1': r1.json(), 'nap2': r2.json(), 'so': r_so.json(), 'token': token}
    if ghi:
        r_ghi = _ghi(kh, h, po, token, chon, khoa)
        ra['ghi'] = (r_ghi.status_code, r_ghi.json())
    ra['anh'] = _anh_gop(m, po)
    return ra


def _so_hai_ban(may, tmp_path, **kw):
    """Chạy `_kich_ban` trên py rồi rs, so toàn bộ đã chuẩn hóa (token, mã lần chia, giờ).

    Kiểm #731 test_a5_nap_them_bang_vao_token_cu đỏ không traceback (huỷ giữa chừng):
    lớp flake khả nghi nhất là trạng thái theo thời gian/thứ tự vật lý giữa hai lượt
    (ranh giới phút/giờ trong so, autovacuum đổi layout heap). Lệch thì chạy lại cả
    cặp một lần từ dữ liệu gieo mới; lệch thật lặp lại cả hai cặp và assert in khóa
    lệch đầu tiên thay vì chỉ thấy hai dict dài."""
    for luot in (1, 2):
        a = _kich_ban(may, may.py, tmp_path / 'py', **kw)
        b = _kich_ban(may, may.rs, tmp_path / 'rs', **kw)
        ca, cb = _chuan(a, a['token']), _chuan(b, b['token'])
        if ca == cb:
            return a, b
        if luot == 2:
            lech = [k for k in ca if ca[k] != cb.get(k)]
            assert not lech, f'lệch py/rs ở {lech}: ' + '; '.join(
                f'{k}: {ca[k]!r} != {cb.get(k)!r}' for k in lech[:3])


# ------------------------------------------------------------------------------------------------------------ A5: nạp
def test_a5_nap_moi_tra_token_va_ban(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path)
    nap = a['nap1']
    assert TOKEN.fullmatch(nap['token']) and nap['bo_qua'] == [] and nap['ung_vien'] == []
    assert [(b['ten_tep'], b['nguoi'], b['so_dong'], b['can_goc'], b['da_gop']) for b in nap['ban']] == [
        ('phan1.xlsx', 'Phần 1', 3, False, '')]
    assert [b['nguoi'] for b in a['nap2']['ban']] == ['Phần 1', 'Phần 2']


def test_a5_nap_them_bang_vao_token_cu(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path)
    assert len(a['nap2']['ban']) == 2 and a['nap2']['token'] == a['nap1']['token']
    assert a['nap2']['ban'][1]['ten_tep'] == 'phan2.xlsx'


def test_a5_nap_toi_da_30_bang(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx')
        r = _nap(kh, h, po, tv, ten='b0.xlsx')
        assert r.status_code == 200, r.text
        token = r.json()['token']
        for i in range(1, 30):
            r = _nap(kh, h, po, tv, token=token, ten=f'b{i}.xlsx')
            assert r.status_code == 200, (i, r.text)
        r = _nap(kh, h, po, tv, token=token, ten='b30.xlsx')
        return r
    r_py, r_rs = chay(may.py), chay(may.rs)
    assert r_py.status_code == r_rs.status_code == 422
    assert r_py.json()['ma'] == r_rs.json()['ma'] == 'du_lieu_sai'
    assert r_py.json()['truong'] == r_rs.json()['truong'] == 'tep'
    assert '30 bảng' in r_py.json()['loi'] and '30 bảng' in r_rs.json()['loi']


def test_a5_nap_file_khong_xlsx_vao_bo_qua(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx')
        rac = tmp_path / 'ghi_chu.docx'
        rac.write_bytes(b'khong phai xlsx')
        r1 = _nap(kh, h, po, rac, ten='ghi_chu.docx')
        r2 = _nap(kh, h, po, tv, token=r1.json()['token'] if r1.status_code == 200 else '', ten='mot.xlsx')
        return r1, r2
    (a1, a2), (b1, b2) = chay(may.py), chay(may.rs)
    assert a1.status_code == b1.status_code == 422 and 'Không có bảng nào dùng được' in a1.json()['loi']
    assert a2.status_code == b2.status_code == 200
    assert 'ghi_chu.docx' in a1.json()['loi'] and 'không phải file .xlsx' in a1.json()['loi']
    assert a2.json()['bo_qua'] == b2.json()['bo_qua'] == []  # lần nạp 422 không lưu token nên lý do không theo sang
    assert len(a2.json()['ban']) == len(b2.json()['ban']) == 1


def test_a5_nap_bang_phien_khac_vao_bo_qua(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po_a, po_ep = c['h']['nv'], c['po_a'], c['po_ep']
        lan = _chia(kh, h, po_a)
        tv = _bang_tra_ve(_zip(kh, h, po_a, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx')
        # nạp bảng của phiên ocr_alpha vào phiên ocr_ep (có bảng EP#1)
        return _nap(kh, h, po_ep, tv)
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 422
    assert 'không phải phiên' in a.json()['loi'] and 'không phải phiên' in b.json()['loi']


def test_a5_nap_file_hong(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        _chia(kh, h, po)
        return _nap(kh, h, po, b'khong phai xlsx', ten='rac.xlsx')
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 422
    assert 'không đọc được' in a.json()['loi'] and 'không đọc được' in b.json()['loi']


def test_a5_nap_token_nguoi_khac_409(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        # người thứ hai phải có quyền sửa ở địa bàn (nv2 không có quyền nào ở đây nên cả hai bên
        # đều 403 vì kiểm quyền trước, không tới được bước kiểm token) — admin dùng token của nv phải ra 409
        h, h2, po = c['h']['nv'], c['h']['admin'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx')
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        return _nap(kh, h2, po, tv, token=r.json()['token'])
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 409 and a.json()['ma'] == b.json()['ma'] == 'du_lieu_doi'


def test_a5_nap_quyen_xem_403(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['xem'], c['po_a']
        return _nap(kh, h, po, b'x', ten='a.xlsx')
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 403


def test_a5_nap_don_lan_nap_qua_2_ngay(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        with sessionmaker_(may) as p:
            p.execute(text(
                "INSERT INTO gop_nap_bang (token, nguoi_dung_id, phien_ocr_id, bang, thu_tu, ten_tep, dong, thong_tin, tao_luc)"
                " VALUES ('cu-token', :ng, :po, 'ra_soat.xlsx', 0, 'cu.xlsx', '[]'::jsonb, '{}'::jsonb, now() - interval '3 days')"),
                {'ng': c['id_nv'], 'po': po})
            p.commit()
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx')
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        with sessionmaker_(may) as p:
            con = p.execute(text("SELECT count(*) FROM gop_nap_bang WHERE token = 'cu-token'")).scalar()
        return r, con
    (a, a_con), (b, b_con) = chay(may.py), chay(may.rs)
    assert a_con == b_con == 0, 'lần nạp bỏ dở quá 2 ngày bị dọn ở lần nạp sau'
    assert a.json()['ban'][0]['ten_tep'] == b.json()['ban'][0]['ten_tep'] == 'mot.xlsx'


def test_a5_nap_413_khi_content_length_lon(may, tmp_path):
    # Máy chủ trả 413 chỉ từ header Content-Length, trước khi đọc thân — nên chỉ cần gửi
    # header khai 30 MB + 1 byte thân. httpx/h11 hiện tại từ chối gửi kiểu này (thân thật ngắn
    # hơn Content-Length đã khai → LocalProtocolError) nên dùng http.client, vốn không kiểm tra.
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        _chia(kh, h, po)
        conn = http.client.HTTPConnection(kh.base_url.host, kh.base_url.port, timeout=30)
        try:
            conn.putrequest('PUT', f'{PO}/{po}/chia-gop/nap?bang=ra_soat.xlsx&ten=lon.xlsx&token=',
                            skip_host=True)
            conn.putheader('Host', 'so-cua.test')
            conn.putheader('Authorization', h['Authorization'])
            conn.putheader('Content-Length', '31457281')
            conn.endheaders()
            conn.send(b'x')
            r = conn.getresponse()
            return r.status, json.loads(r.read())
        finally:
            conn.close()
    (a_ma, a_json), (b_ma, b_json) = chay(may.py), chay(may.rs)
    assert a_ma == b_ma == 413
    assert a_json['ma'] == b_json['ma'] == 'tep_qua_lon'


# ------------------------------------------------------------------------------------------------------------ A6: so sánh
def test_a6_so_ba_chieu_tu_gop_xung_dot(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       sua1={'HS1#1': {'H': 'NGUYỄN VĂN GIẢ A', '_trang_thai': 'Đã kiểm'}, 'HS1#2': {'J': '1981'}},
                       them1=[{'_ma_ho_so': 'HS1', '_trang_thai': 'Đã kiểm', '_ghi_chu': 'thêm ở máy riêng',
                               'H': 'NGƯỜI THÊM', 'J': '1990'}],
                       sua2={'HS2#1': {'AA': 125.5}},
                       luu_truoc_so=[('HS1#2', {'J': '1979'}), ('HS1#1', {'I': '099999999999'})])
    ss = a['so']
    assert ss['thong_ke'] == {'tu_gop': 3, 'xung_dot': 1, 'them': 1, 'xoa': 0} and ss['so_thang'] is False
    assert [n['nhan'] for n in ss['nguon']] == ['Phần 1', 'Phần 2']
    xd = next(o for o in ss['o'] if o['loai'] == 'xung_dot')
    # cả 3 chiều khác nhau ở cùng 1 ô: gốc 1955 · chính 1979 · phần 1981
    assert (xd['id'], xd['goc'], xd['chinh'], xd['ban'], xd['chon']) == ('HS1#2', '1955', '1979', {'b0': '1981'}, None)
    assert ss['them'][0]['ma'] == 'HS1' and ss['them'][0]['trang_thai'] == 'Đã kiểm'


def test_a6_so_dong_them(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       them1=[{'_ma_ho_so': 'HS1', '_trang_thai': 'Chưa kiểm', 'H': 'NGƯỜI THÊM', 'J': '1990'}])
    assert a['so']['thong_ke']['them'] == 1
    # update_review sinh ID "<mã>#tay<n>" cho dòng thêm (HS1 đã có #tay1 nên dòng này là
    # #tay2) — so_sanh giữ nguyên id đó trong them[0]; kỳ vọng cũ "id is None" là sai (đợt 3).
    assert a['so']['them'][0]['ma'] == 'HS1' and a['so']['them'][0]['id'] == 'HS1#tay2'


def test_a6_so_dong_de_xuat_xoa(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path, xoa1=['HS1#tay1'])
    assert a['so']['thong_ke'] == {'tu_gop': 0, 'xung_dot': 0, 'them': 0, 'xoa': 1}
    x = a['so']['xoa'][0]
    assert x['id'] == 'HS1#tay1' and x['chon'] == 'xoa' and not x['ly_do']


def test_a6_so_thang_hai_chieu(may, tmp_path):
    # bảng không có tab _CHIA: chép bảng lúc chia rồi sửa một ô, so thẳng với bảng chính
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        _, review = RS.error()
        lan = _chia(kh, h, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])
        z = _zip(kh, h, po, lan['id'], 'Phần 1')
        bang = next(n for n in z.namelist() if n.endswith('/ra_soat.xlsx'))
        f = tmp_path / 'chep.xlsx'
        f.write_bytes(z.read(bang))
        _bo_tab_chia(f)
        review.update_review(f, {'HS1#2': {'H': 'TRẦN THỊ GIẢ C'}})
        r = _nap(kh, h, po, f)
        assert r.status_code == 200, r.text
        nap = r.json()
        assert nap['ban'][0]['can_goc'] is True and nap['ban'][0]['nguoi'] == ''
        assert [u['khoa'] for u in nap['ung_vien']] == ['chinh', f"chia:{lan['id']}"]
        r = _so(kh, h, po, nap['token'], {'0': 'chinh'})
        return r
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 200
    assert _chuan(a.json(), a.json()['token']) == _chuan(b.json(), b.json()['token'])
    assert a.json()['so_thang'] is True and a.json()['thong_ke'] == {'tu_gop': 1, 'xung_dot': 0, 'them': 0, 'xoa': 0}


def test_a6_so_voi_bang_luc_chia(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        _, review = RS.error()
        lan = _chia(kh, h, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])
        z = _zip(kh, h, po, lan['id'], 'Phần 1')
        bang = next(n for n in z.namelist() if n.endswith('/ra_soat.xlsx'))
        f = tmp_path / 'chep.xlsx'
        f.write_bytes(z.read(bang))
        review.update_review(f, {'HS1#2': {'H': 'TRẦN THỊ GIẢ C'}})
        r = _nap(kh, h, po, f)
        assert r.status_code == 200, r.text
        nap = r.json()
        _luu(kh, h, may, 'HS1#2', {'H': 'TRẦN THỊ GIẢ D'})
        return _so(kh, h, po, nap['token'], {'0': f"chia:{lan['id']}"})
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 200
    assert _chuan(a.json(), a.json()['token']) == _chuan(b.json(), b.json()['token'])
    assert a.json()['so_thang'] is False and a.json()['thong_ke']['xung_dot'] == 1
    # 'goc' là giá trị lúc chia, lấy nguyên từ seed (_gieo_ra_soat: HS1#2 H='Trần Thị B');
    # không có bước chuẩn hoá hoa/thường nào — kỳ vọng cũ 'TRẦN THỊ B' là sai (đợt 3).
    assert a.json()['o'][0]['goc'] == 'Trần Thị B'


def test_a6_so_chua_chon_ban_goc_422(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        _, review = RS.error()
        lan = _chia(kh, h, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])
        z = _zip(kh, h, po, lan['id'], 'Phần 1')
        bang = next(n for n in z.namelist() if n.endswith('/ra_soat.xlsx'))
        f = tmp_path / 'chep.xlsx'
        f.write_bytes(z.read(bang))
        _bo_tab_chia(f)
        review.update_review(f, {'HS1#2': {'H': 'TRẦN THỊ GIẢ C'}})
        r = _nap(kh, h, po, f)
        assert r.status_code == 200, r.text
        return _so(kh, h, po, r.json()['token'], {})
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 422
    assert 'Chưa chọn bản gốc' in a.json()['loi'] and a.json()['truong'] == 'goc'
    assert a.json()['loi'] == b.json()['loi']


def test_a6_so_ket_qua_luu_va_so_lai(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx',
                          sua={'HS1#2': {'J': '1981'}})
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        token = r.json()['token']
        s1 = _so(kh, h, po, token)
        s2 = _so(kh, h, po, token)
        with sessionmaker_(may) as p:
            con = p.execute(text("SELECT count(*) FROM gop_ket_qua_so WHERE token = :t"), {'t': token}).scalar()
        return s1, s2, con
    (a1, a2, a_con), (b1, b2, b_con) = chay(may.py), chay(may.rs)
    assert a1.status_code == b1.status_code == 200 and a_con == b_con == 1
    assert _chuan(a1.json(), a1.json()['token']) == _chuan(b1.json(), b1.json()['token']) == \
        _chuan(a2.json(), a2.json()['token']) == _chuan(b2.json(), b2.json()['token'])


def test_a6_so_token_la_409(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        return _so(kh, h, po, 'token-khong-co')
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 409 and a.json()['ma'] == b.json()['ma'] == 'du_lieu_doi'


def test_a6_so_nhieu_bang(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       sua1={'HS1#2': {'J': '1981'}},
                       sua2={'HS2#1': {'AA': 125.5}})
    assert a['so']['thong_ke'] == {'tu_gop': 2, 'xung_dot': 0, 'them': 0, 'xoa': 0}
    assert len(a['so']['nguon']) == 2


def test_a6_so_o_ngay_va_so(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       sua1={'HS1#1': {'AA': 90.0, 'J': '1970-05-06'}, 'HS1#2': {'J': '1981'}},
                       luu_truoc_so=[('HS1#2', {'J': '1979'})])
    o = {x['id'] + '|' + x['cot']: x for x in a['so']['o']}
    assert o['HS1#1|AA · Diện tích 1']['ban'] == {'b0': '90'} and o['HS1#1|AA · Diện tích 1']['chinh'] == '120.5'
    assert o['HS1#1|J · Ngày sinh']['ban'] == {'b0': '06/05/1970'}
    assert o['HS1#2|J · Ngày sinh']['goc'] == '1955' and o['HS1#2|J · Ngày sinh']['chinh'] == '1979'


# ------------------------------------------------------------------------------------------------------------ A7: ghi
def test_a7_ghi_day_du(may, tmp_path):
    """Toàn luồng: nạp 2 bảng → so 3 chiều → ghi 422 khi chưa chọn → chọn b0 rồi ghi 200."""
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv1 = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'phan1.xlsx',
                           sua={'HS1#1': {'H': 'NGUYỄN VĂN GIẢ A', '_trang_thai': 'Đã kiểm'},
                                'HS1#2': {'J': '1981'}},
                           them=[{'_ma_ho_so': 'HS1', '_trang_thai': 'Đã kiểm', '_ghi_chu': 'thêm ở máy riêng',
                                 'H': 'NGƯỜI THÊM', 'J': '1990'}])
        tv2 = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 2'), tmp_path, 'phan2.xlsx',
                           sua={'HS2#1': {'AA': 125.5}}, xoa=['CHUACOGIAY_07519_1_1#1'])
        _luu(kh, h, may, 'HS1#2', {'J': '1979'})
        _luu(kh, h, may, 'HS1#1', {'I': '099999999999'})
        r = _nap(kh, h, po, tv1)
        assert r.status_code == 200, r.text
        token = r.json()['token']
        r = _nap(kh, h, po, tv2, token=token)
        assert r.status_code == 200, r.text
        ss = _so(kh, h, po, token)
        assert ss.status_code == 200, ss.text
        ss = ss.json()
        xd = next(o for o in ss['o'] if o['loai'] == 'xung_dot')
        assert (xd['id'], xd['goc'], xd['chinh'], xd['ban']) == ('HS1#2', '1955', '1979', {'b0': '1981'})
        duong = f'{PO}/{po}/chia-gop/ghi'
        r = kh.post(duong, headers=h, json={'token': token, 'chon': {}})
        assert r.status_code == 422 and r.json()['thieu'] == [xd['khoa']]
        r = kh.post(duong, headers={**h, 'Idempotency-Key': 'k-ghi-du'}, json={'token': token, 'chon': {xd['khoa']: 'b0'}})
        assert r.status_code == 200, r.text
        kq = r.json()
        assert kq['ket_qua'] == {'o': 4, 'dong': 3, 'them': 1, 'xoa': 0, 'giu_cua_nguoi_khac': 0, 'co_trang_thai': True}
        assert kq['thong_bao'] == 'Đã gộp vào ra_soat.xlsx: sửa 4 ô của 3 dòng, thêm 1 dòng.'
        assert kq['canh_bao'] == []
        d1, d2, d3 = _dong_db(may, 'HS1#1'), _dong_db(may, 'HS1#2'), _dong_db(may, 'HS2#1')
        assert (d1.gia_tri['H'], d1.trang_thai, d1.gia_tri['I']) == ('NGUYỄN VĂN GIẢ A', 'Đã kiểm', '099999999999')
        assert RS.decode(d2.gia_tri['J']) == '1981' and RS.decode(d3.gia_tri['AA']) == 125.5
        tay = _dong_db(may, 'HS1#tay2')
        assert tay is not None and (tay.gia_tri['H'], tay.trang_thai, tay.ghi_chu, tay.may['_rel']) == (
            'NGƯỜI THÊM', 'Đã kiểm', 'thêm ở máy riêng', RS.REL_ADD_MANUAL)
        assert _dong_db(may, 'CHUACOGIAY_07519_1_1#1') is not None, 'dòng máy đọc cuối không bị xóa'
        with sessionmaker_(may) as p:
            ls = p.execute(select(M.History).where(M.History.bang == 'ra_soat_dong',
                                                 M.History.nguon == 'gop')).scalars().all()
            assert sorted((x.viec, x.ma) for x in ls) == [('sua', 'HS1#1'), ('sua', 'HS1#2'), ('sua', 'HS2#1'),
                                                         ('them', 'HS1#tay2')]
            assert len({x.luot for x in ls}) == 1
            nk = p.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_bang',
                                                 M.AuditLog.hanh_dong == 'gop')).scalar_one()
            assert nk.sau['ket_qua']['o'] == 4
        lan_sau = kh.get(f'{PO}/{po}/chia-gop', headers=h).json()['lan_chia'][0]
        assert all(n['gop'] for n in lan_sau['nguoi'])
        assert kh.post(duong, headers=h, json={'token': token, 'chon': {}}).status_code == 409
        nap2 = _nap(kh, h, po, tv1)
        assert nap2.status_code == 200 and nap2.json()['ban'][0]['da_gop']
        ss2 = _so(kh, h, po, nap2.json()['token'])
        assert ss2.status_code == 200
        assert ss2.json()['thong_ke'] == {'tu_gop': 0, 'xung_dot': 0, 'them': 0, 'xoa': 0}
        assert any('đã có trong bảng chính' in c for c in ss2.json()['canh_bao'])
        return kq
    a, b = chay(may.py), chay(may.rs)
    assert _chuan(a, '') == _chuan(b, '')


def test_a7_ghi_409_chua_so_sanh(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx')
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        return _ghi(kh, h, po, r.json()['token'])
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 409
    assert a.json()['ma'] == b.json()['ma'] == 'chua_so_sanh'


def test_a7_ghi_422_con_xung_dot_chua_chon(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       sua1={'HS1#2': {'J': '1981'}},
                       luu_truoc_so=[('HS1#2', {'J': '1979'})],
                       ghi=True, chon={})
    assert a['ghi'][0] == 422
    assert a['ghi'][1]['truong'] == 'chon' and len(a['ghi'][1]['thieu']) == 1
    assert a['ghi'][1]['thieu'][0] == next(o['khoa'] for o in a['so']['o'] if o['loai'] == 'xung_dot')
    assert a['anh']['so'] == 1, 'ghi lỗi 422 rollback khôi phục kết quả so đã xóa'


def test_a7_ghi_giu_o_nguoi_khac_vua_sua_sau_luc_so(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       sua1={'HS1#1': {'H': 'TÊN TỪ BẢNG TRẢ VỀ', 'AA': 90.0}},
                       xoa1=['HS1#2'],
                       luu_sau_so=[('HS1#1', {'H': 'NGƯỜI KHÁC VỪA SỬA'}), ('HS1#2', {'H': 'TRẦN THỊ GIẢ B'})],
                       ghi=True, chon={}, khoa='k-ghi-giu')
    assert a['ghi'][0] == 200, a['ghi']
    assert a['ghi'][1]['ket_qua'] == {'o': 1, 'dong': 1, 'them': 0, 'xoa': 0,
                                      'giu_cua_nguoi_khac': 2, 'co_trang_thai': False}
    assert len(a['ghi'][1]['canh_bao']) == 2
    assert all('vừa được người khác sửa' in c for c in a['ghi'][1]['canh_bao'])
    assert any('NGƯỜI KHÁC VỪA SỬA' in c for c in a['ghi'][1]['canh_bao'])
    assert any('Không xóa dòng HS1#2' in c for c in a['ghi'][1]['canh_bao'])
    d1 = _dong_db(may, 'HS1#1')
    assert d1.gia_tri['H'] == 'NGƯỜI KHÁC VỪA SỬA' and RS.decode(d1.gia_tri['AA']) == 90.0
    assert _dong_db(may, 'HS1#2').gia_tri['H'] == 'TRẦN THỊ GIẢ B'


def test_a7_ghi_khong_xoa_dong_vua_bi_sua_sau_luc_so(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       xoa1=['HS1#2'],
                       luu_sau_so=[('HS1#2', {'H': 'TRẦN THỊ GIẢ B'})],
                       ghi=True, chon={}, khoa='k-ghi-xoa')
    assert a['ghi'][0] == 200, a['ghi']
    assert a['ghi'][1]['ket_qua']['xoa'] == 0 and a['ghi'][1]['ket_qua']['giu_cua_nguoi_khac'] == 1
    assert _dong_db(may, 'HS1#2') is not None


def test_a7_ghi_khong_xoa_dong_may_doc_cuoi(may, tmp_path):
    # CHUACOGIAY chỉ có đúng 1 dòng máy đọc → đề xuất xóa mang ly_do, mặc định giữ lại
    a, _ = _so_hai_ban(may, tmp_path,
                       sua2={'HS2#1': {'AA': 125.5}},
                       xoa2=['CHUACOGIAY_07519_1_1#1'],
                       ghi=True, chon={}, khoa='k-ghi-cuoi')
    assert a['ghi'][0] == 200, a['ghi']
    x = next(x for x in a['so']['xoa'] if x['id'] == 'CHUACOGIAY_07519_1_1#1')
    assert x['chon'] == 'giu' and 'cuối cùng' in (x['ly_do'] or '')
    assert a['ghi'][1]['ket_qua']['xoa'] == 0
    assert _dong_db(may, 'CHUACOGIAY_07519_1_1#1') is not None


def test_a7_ghi_dong_them_nhan_id_tay_ke_tiep(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       them1=[{'_ma_ho_so': 'HS1', '_trang_thai': 'Đã kiểm', '_ghi_chu': 'thêm ở máy riêng',
                               'H': 'NGƯỜI THÊM', 'J': '1990'}],
                       ghi=True, chon={}, khoa='k-ghi-them')
    assert a['ghi'][0] == 200, a['ghi']
    assert a['ghi'][1]['ket_qua']['them'] == 1
    tay = _dong_db(may, 'HS1#tay2')
    assert tay is not None and (tay.gia_tri['H'], tay.trang_thai, tay.ghi_chu, tay.may['_rel']) == (
        'NGƯỜI THÊM', 'Đã kiểm', 'thêm ở máy riêng', RS.REL_ADD_MANUAL)


def test_a7_ghi_da_gop_ghi_gio_gop(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx',
                          sua={'HS1#2': {'J': '1981'}})
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        token = r.json()['token']
        assert _so(kh, h, po, token).status_code == 200
        r = _ghi(kh, h, po, token, {}, 'k-ghi-gop')
        assert r.status_code == 200, r.text
        r = kh.get(f'{PO}/{po}/chia-gop', headers=h)
        assert r.status_code == 200, r.text
        return r.json()['lan_chia']
    a, b = chay(may.py), chay(may.rs)
    assert _chuan(a, '') == _chuan(b, '')
    assert all(n['gop'] for n in a[0]['nguoi'] if n['ten'] == 'Phần 1')
    assert not any(n['gop'] for n in a[0]['nguoi'] if n['ten'] == 'Phần 2')


def test_a7_ghi_token_dung_lai_409(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx',
                          sua={'HS1#2': {'J': '1981'}})
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        token = r.json()['token']
        assert _so(kh, h, po, token).status_code == 200
        assert _ghi(kh, h, po, token, {}, 'k-ghi-1').status_code == 200
        return _ghi(kh, h, po, token, {}, 'k-ghi-2')
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 409
    # Ghi lần 1 đã xóa cả dòng nạp lẫn kết quả so nên ghi lần 2 (khóa khác) chạm kiểm tra nạp trước → 409 du_lieu_doi ở cả hai phía.
    assert a.json()['ma'] == b.json()['ma'] == 'du_lieu_doi'


def test_a7_ghi_hen_so_nen_khi_co_o_trang_thai(may, tmp_path):
    a, _ = _so_hai_ban(may, tmp_path,
                       sua1={'HS1#1': {'_trang_thai': 'Đã kiểm'}},
                       ghi=True, chon={}, khoa='k-ghi-nen')
    assert a['ghi'][0] == 200, a['ghi']
    assert a['ghi'][1]['ket_qua']['co_trang_thai'] is True
    assert a['ghi'][1]['da_hen_so_nen'] is True
    assert a['anh']['viec_so_nen'] == 1
    assert a['ghi'][1]['so_nen'] is not None and 'ghi sau 60 giây' in a['ghi'][1]['so_nen']


def test_a7_ghi_423_ep_chay_lai(may, tmp_path):
    # Việc Ép chạy lại chặn cả chia lẫn ghi (chan_khi_ep_chay_lai) nên muốn thử riêng 423 ở ghi
    # thì phải gỡ việc ép lúc gieo trước, chia/nạp/so xong rồi đặt lại việc ép rồi mới ghi.
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_ep']
        with sessionmaker_(may) as p:
            p.execute(text("DELETE FROM viec WHERE khoa_trung = 'ocr:ocr_ep'"))
            p.commit()
        lan = _chia(kh, h, po, [{'ten': 'Phần E', 'ma': ['EP']}])
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần E'), tmp_path, 'mot.xlsx',
                          sua={'EP#1': {'H': 'Ép Mới'}})
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        token = r.json()['token']
        assert _so(kh, h, po, token).status_code == 200
        with sessionmaker_(may) as p:
            p.add(M.Job(dia_ban_id=c['db0'], loai='ocr', trang_thai='cho', khoa_trung='ocr:ocr_ep',
                         tham_so={'ghi_de': True}))
            p.commit()
        return _ghi(kh, h, po, token, {}, 'k-ghi-ep')
    a, b = chay(may.py), chay(may.rs)
    assert a.status_code == b.status_code == 423
    assert a.json()['ma'] == b.json()['ma'] == 'dang_ep_chay_lai'


def test_a7_ghi_idempotency_gui_lai(may, tmp_path):
    def chay(kh):
        c = _gieo_chia(may)
        h, po = c['h']['nv'], c['po_a']
        lan = _chia(kh, h, po)
        tv = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'mot.xlsx',
                          sua={'HS1#2': {'J': '1981'}})
        r = _nap(kh, h, po, tv)
        assert r.status_code == 200, r.text
        token = r.json()['token']
        assert _so(kh, h, po, token).status_code == 200
        r1 = _ghi(kh, h, po, token, {}, 'k-ghi-lap')
        r2 = _ghi(kh, h, po, token, {}, 'k-ghi-lap')
        return r1, r2
    (a1, a2), (b1, b2) = chay(may.py), chay(may.rs)
    assert a1.status_code == b1.status_code == 200
    assert a2.headers.get('idempotent-replayed') == b2.headers.get('idempotent-replayed') == 'true'
    assert a2.json() == a1.json() and b2.json() == b1.json()
    assert _chuan(a1.json(), '') == _chuan(b1.json(), '')


def test_chia_nap_so_ghi_deu_do_ban_rust_tra_loi(may, tmp_path):
    """Bằng chứng cho TUYEN của file này (+ chia của A1/A2): toàn luồng chuẩn chỉ chạy qua cửa, mỗi tuyến ghi đều có
    x-banin-cua == 'rust'. Thân trả lời so py/rs đã có ở các ca A5/A6/A7; ở đây chỉ khẳng định phía trả lời là bản Rust
    (không nhường Python) — không khẳng định nội dung (bảng trả về giữ nguyên, không sửa gì)."""
    m = may
    c = _gieo_chia(m)
    h, po = c['h']['nv'], c['po_a']
    kh = m.rs
    r = kh.post(f'{PO}/{po}/chia-gop/chia', headers=h, json={'bang': 'ra_soat.xlsx', 'giao': GIAO})
    assert r.status_code == 201 and r.headers.get('x-banin-cua') == 'rust', (r.status_code, r.text[:300])
    lan = r.json()['lan_chia']
    tv1 = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 1'), tmp_path, 'phan1.xlsx')
    tv2 = _bang_tra_ve(_zip(kh, h, po, lan['id'], 'Phần 2'), tmp_path, 'phan2.xlsx')
    r1 = _nap(kh, h, po, tv1)
    assert r1.status_code == 200 and r1.headers.get('x-banin-cua') == 'rust', (r1.status_code, r1.text[:300])
    token = r1.json()['token']
    assert TOKEN.fullmatch(token)
    r2 = _nap(kh, h, po, tv2, token=token)
    assert r2.status_code == 200 and r2.headers.get('x-banin-cua') == 'rust', (r2.status_code, r2.text[:300])
    r_so = _so(kh, h, po, token)
    assert r_so.status_code == 200 and r_so.headers.get('x-banin-cua') == 'rust', (r_so.status_code, r_so.text[:300])
    r_ghi = _ghi(kh, h, po, token, {}, 'k-ghi-rust')
    assert r_ghi.status_code == 200 and r_ghi.headers.get('x-banin-cua') == 'rust', (r_ghi.status_code, r_ghi.text[:300])
