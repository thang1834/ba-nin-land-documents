"""Tuyến A1 (đọc) + A2 (ghi) chia/gộp của cửa Rust (rust/crates/may_chu/src/tuyen/chia_gop.rs,
tuyen_ghi/chia_gop.rs) so với máy chủ Python.

Hai phần:
1. `test_chia_gop_a1a2_trung_ban_python` — chuỗi yêu cầu chạy lần lượt trên Python rồi qua cửa
   (`rust ghi *` cho A2; A1 là tuyến đọc, mặc định chạy Rust), so từng trả lời (mã, header,
   JSON, thứ tự khóa) và ảnh chụp MỌI bảng. Chỉ gồm đường không ghi thành công (A1 đọc,
   A2 lỗi 422/423/403/404) vì lần chia thành công có mã theo giây (`ma_chia`) và file theo
   sha256 nên ảnh chụp không thể trùng tuyệt đối giữa hai lượt — phần đó ở test 2.
2. `test_chia_201_nhat_ky_va_goc` — chia thành công + gửi lại cùng Idempotency-Key + A1 sau
   chia, so theo cấu trúc (bỏ `id`/`luc` theo giờ, so nội dung `chia.json` và từng dòng
   `goc.xlsx` đọc lại bằng `review.read_review`).
3. `test_chia_503_khi_chua_dat_kho` — chưa đặt kho tệp thì cả hai bản đều 503.

Dữ liệu phân biệt (bài học #989): HS1 có 3 dòng (1 Đã kiểm), HS2 có 2 dòng (đều Chưa kiểm),
CHUACOGIAY có 1 dòng nhưng không có HoSo (→ `canh_bao`), HS2#1 thiếu cột bảng gốc
(`_khong_cot` AJ/AK/AL/AZ, điền từ JSON hồ sơ) — hai bản Python/Rust phải khác nhau nếu sai.

Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật.
"""

import dataclasses
import json
import re
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import (
    B,
    _anh,
    _bo_dem,
    _dien,
    _so_anh,
    _so_tra_loi,
    _tra_bo_dem,
    GIO,
    sessionmaker_,
)
from .test_cua_rust_ra_soat import _gieo_ra_soat

PO = '/api/v1/phien-ocr'
CG = PO + '/{po_a}/chia-gop'
CGC = CG + '/chia'
EP_CGC = PO + '/{po_ep}/chia-gop/chia'
TUYEN = {('POST', '/api/v1/phien-ocr/{id}/chia-gop/chia')}      # test_cua_rust_ghi.py: tuyến này phủ ở file này — chuỗi BUOC
        # dưới đây khẳng định từng trả lời lỗi do bản Rust trả (mong = 'rust'), test_chia_201 khẳng định 201 cũng vậy
MA_CHIA = re.compile(r'^\d{8}_\d{6}(_\d+)?$')
# `lan_chia.luc` hiển thị `DD/MM/YYYY HH:MM` (chia_gop_ra_soat.display_time, độ phân giải phút):
# hai lượt Python/Rust chạy tuần tự vắt qua ranh giới phút là lệch đúng một phút
# (Kiểm tổng #757, run 51702289163: 08:50 vs 08:51) — GIO chỉ khớp giờ ISO có giây nên không phủ.
LUC_PHUT = re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}')


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử, kho tệp đã đặt."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_chia_gop')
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

        def bat_cua(**bien):
            c = Cua(m.cong_py, {**m.bien, **bien}, tm / f'cua_{len(m.ds_cua)}.log')
            m.ds_cua.append(c)
            return c

        m.bat_cua = bat_cua
        m.cua = bat_cua(BANIN_CUA_TAT='rust ghi *')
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


def _gieo_chia(m):
    """`_gieo_ra_soat` + hồ sơ của phiên (HS1, HS2 có HoSo; HS3 và CHUACOGIAY không có)."""
    c = _gieo_ra_soat(m)
    with sessionmaker_(m) as p:
        po_a = c['po_a']
        p.add_all([
            M.Dossier(phien_ocr_id=po_a, ma='HS1', ket_qua={'rows': [
                {'_id': 'HS1#1', 'H': 'Nguyễn Văn A'},
                {'_id': 'HS1#2', 'H': 'Trần Thị B'},
                {'_id': 'HS1#tay1', 'H': 'Thêm Tay'}]}),
            M.Dossier(phien_ocr_id=po_a, ma='HS2', ket_qua={'rows': [
                # AK là cột số (diện tích 3, NUM_COLS): giá trị phải là số thì write_review mới ghi
                # được vào goc.xlsx — chuỗi 'AK-máy' bị bỏ thành rỗng ở CẢ 2 phía (đợt 3).
                {'_id': 'HS2#1', 'AJ': 'AJ-máy', 'AK': 12.5, 'AL': 'AL-máy', 'AZ': 'AZ-máy'},
                {'_id': 'HS2#0'}]}),
        ])
        p.commit()
    return c


def _chay_chia(m, kh, buoc):
    """Như `test_cua_rust_ghi._chay` nhưng gieo dữ liệu chia/gộp."""
    c = _gieo_chia(m)
    ra = []
    for b in buoc:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw)
        if b['luu']:
            assert r.status_code in (200, 201), (b['ten'], r.status_code, r.text[:500])
            c[b['luu']] = r.json()['id']
        ra.append(r)
    return ra, _anh(m)


def _so_chuoi_chia(m, buoc):
    a, anh_a = _chay_chia(m, m.py, buoc)
    b, anh_b = _chay_chia(m, m.rs, buoc)
    lech = []
    for x, y, bu in zip(a, b, buoc):
        if kq := _so_tra_loi(x, y, bu['bo']):
            lech.append(f'{bu["ten"]}: {", ".join(kq[:6])}')
        ai = y.headers.get('x-banin-cua', 'python')
        if ai != bu['mong']:
            lech.append(f'{bu["ten"]}: {ai} trả lời, mong {bu["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_a, anh_b)), '\n'.join(kq[:30])


# ------------------------------------------------------------------------------------------------------------ test 1: chuỗi không ghi
BUOC = [
    # A1 — 200 đúng hình (lan_chia rỗng), dữ liệu phân biệt: HS1 3 dòng / 1 Đã kiểm, HS2 2 dòng
    B('a1_200', 'xem', 'GET', CG),
    B('a1_bang_moi', 'xem', 'GET', CG + '?bang=ra_soat_moi.xlsx'),
    B('a1_ep', 'admin', 'GET', PO + '/{po_ep}/chia-gop'),
    B('a1_xa_khac', 'nv', 'GET', PO + '/{po_x}/chia-gop'),
    # A1 — 404 / 403
    B('a1_404_phien', 'admin', 'GET', PO + '/999999/chia-gop'),
    B('a1_404_bang', 'nv', 'GET', CG + '?bang=khong.xlsx'),
    B('a1_404_chua_co_bang', 'admin', 'GET', PO + '/{po_rong}/chia-gop'),
    B('a1_403', 'nv2', 'GET', CG),
    # A2 — 422 giao sai (cùng mã 2 phần, mã lạ, phần trống, tên trống, thiếu giao)
    B('a2_422_hai_phan', 'nv', 'POST', CGC,
      json={'giao': [{'ten': 'Phần 1', 'ma': ['HS1']}, {'ten': 'Phần 2', 'ma': ['HS1', 'HS2']}] }),
    B('a2_422_ma_la', 'nv', 'POST', CGC, json={'giao': [{'ten': 'Phần 1', 'ma': ['HS1', 'HS9']}] }),
    B('a2_422_phan_trong', 'nv', 'POST', CGC, json={'giao': [{'ten': 'Phần 1', 'ma': []}] }),
    B('a2_422_ten_trong', 'nv', 'POST', CGC, json={'giao': [{'ten': '   ', 'ma': ['HS1']}] }),
    B('a2_422_thieu_giao', 'nv', 'POST', CGC, json={}),
    # A2 — lỗi trong mô hình con (ma không phải danh sách): bản Rust nhường Python (truong `giao.0.ma`)
    B('a2_422_ma_khong_phai_ds', 'nv', 'POST', CGC, mong='python',
      json={'giao': [{'ten': 'Phần 1', 'ma': 'HS1'}]}),
    # A2 — 423 Ép chạy lại, 404, 403, 404 bảng
    B('a2_423', 'nv', 'POST', EP_CGC, json={'giao': [{'ten': 'Phần 1', 'ma': ['EP']}] }),
    B('a2_404_phien', 'admin', 'POST', PO + '/999999/chia-gop/chia',
      json={'giao': [{'ten': 'P', 'ma': ['HS1']}] }),
    B('a2_403', 'xem', 'POST', CGC, json={'giao': [{'ten': 'P', 'ma': ['HS1']}] }),
    B('a2_404_bang', 'nv', 'POST', CGC,
      json={'bang': 'khong.xlsx', 'giao': [{'ten': 'P', 'ma': ['HS1']}] }),
]


def test_chia_gop_a1a2_trung_ban_python(may):
    _so_chuoi_chia(may, BUOC)


# ------------------------------------------------------------------------------------------------------------ test 2: chia thành công (so cấu trúc)
def _chuan_chia(v):
    """Chuẩn hoá mã/giờ theo lúc chạy của lần chia trước khi so: mã theo giây, giờ ISO có giây
    (GIO), và riêng trường `luc` hiển thị tới phút (`DD/MM/YYYY HH:MM`) — chỉ đúng trường đó,
    chuỗi cùng định dạng ở trường khác vẫn so nguyên văn."""
    if isinstance(v, dict):
        return {k: ('GIỜ' if k == 'luc' and isinstance(x, str) and LUC_PHUT.fullmatch(x)
                    else _chuan_chia(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [_chuan_chia(x) for x in v]
    if isinstance(v, str):
        if MA_CHIA.fullmatch(v):
            return 'MA_CHIA'
        return GIO.sub('GIỜ', v)
    return v


def _duong_chuan(d):
    return re.sub(r'/chia/\d{8}_\d{6}(_\d+)?/', '/chia/MA_CHIA/', d)


def test_chuan_chia_chi_chuan_hoa_luc_phut():
    """Flake Kiểm tổng #757: `lan_chia.luc` 08:50 (Python) vs 08:51 (Rust) vắt ranh giới phút
    phải so bằng; mọi trường còn lại — kể cả chuỗi cùng định dạng ở khóa khác và `luc` sai
    định dạng — vẫn so nguyên văn."""
    a = {'lan_chia': {'id': '20261225_085059', 'luc': '25/12/2026 08:50', 'bang': 'ra_soat.xlsx',
                       'nhan': '25/12/2026 08:50'}}
    b = {'lan_chia': {'id': '20261225_085101', 'luc': '25/12/2026 08:51', 'bang': 'ra_soat.xlsx',
                       'nhan': '25/12/2026 08:50'}}
    assert _chuan_chia(a) == _chuan_chia(b)
    b['lan_chia']['nhan'] = '25/12/2026 08:51'
    assert _chuan_chia(a) != _chuan_chia(b), 'chuỗi giờ ở khóa khác không được chuẩn hoá'
    assert _chuan_chia({'luc': '25/12/2026'}) == {'luc': '25/12/2026'}, 'luc sai định dạng giữ nguyên'
    assert _chuan_chia({'luc': '2026-12-25T08:50:59'}) == {'luc': 'GIỜ'}, 'luc ISO có giây vẫn chuẩn hoá qua GIO'


def _lan_chia(kh, h, po):
    r = kh.get(f'{PO}/{po}/chia-gop', headers=h)
    assert r.status_code == 200, (r.status_code, r.text[:300])
    return r.json()['lan_chia']


def _kho_tep(m, sha):
    return Path(m.cau_hinh.file_store) / sha[:2] / sha[2:4] / sha


def _chay_thanh_cong(m, kh):
    """Chia 2 lần + đọc A1 sau mỗi lần → (trả lời, lan_chia sau mỗi lần, nhật ký, cây tệp, goc.xlsx)."""
    c = _gieo_chia(m)
    h = c['h']['nv']
    po = c['po_a']
    giao1 = {'giao': [{'ten': 'Phần 1', 'ma': ['HS1']},
                      {'ten': 'Phần 2', 'ma': ['HS2', 'CHUACOGIAY_07519_1_1']}]}
    r1 = kh.post(f'{PO}/{po}/chia-gop/chia', headers={**h, 'Idempotency-Key': 'k-chia-1'}, json=giao1)
    assert r1.status_code == 201, (r1.status_code, r1.text[:500])
    if kh is m.rs:
        assert r1.headers.get('x-banin-cua') == 'rust', r1.headers      # chia 201 phải do bản Rust trả lời, không phải nhường Python
    r1_lai = kh.post(f'{PO}/{po}/chia-gop/chia', headers={**h, 'Idempotency-Key': 'k-chia-1'}, json=giao1)
    assert r1_lai.status_code == 201, (r1_lai.status_code, r1_lai.text[:500])
    assert r1_lai.headers.get('idempotent-replayed') == 'true'
    assert r1_lai.json() == r1.json(), 'gửi lại cùng khóa phải trả đúng kết quả cũ'
    lan1 = _lan_chia(kh, h, po)
    assert len(lan1) == 1 and lan1[0]['id'] == r1.json()['lan_chia']['id']
    r2 = kh.post(f'{PO}/{po}/chia-gop/chia', headers={**h, 'Idempotency-Key': 'k-chia-2'},
                 json={'giao': [{'ten': 'Phần A', 'ma': ['HS2']}]})
    assert r2.status_code == 201, (r2.status_code, r2.text[:500])
    if kh is m.rs:
        assert r2.headers.get('x-banin-cua') == 'rust', r2.headers
    lan2 = _lan_chia(kh, h, po)
    assert [x['id'] for x in lan2] == [r2.json()['lan_chia']['id'], r1.json()['lan_chia']['id']], \
        'lan_chia mới nhất trước'
    with sessionmaker_(m) as p:
        nk = p.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'chia')
                     .order_by(M.AuditLog.id)).scalars().all()
        assert len(nk) == 2, 'mỗi lần chia ghi đúng 1 dòng nhật ký chia'
        cay = p.execute(select(M.LocalityFile).where(M.LocalityFile.dia_ban_id == c['db0'])
                      .order_by(M.LocalityFile.duong)).scalars().all()
        assert len(cay) == 4, 'mỗi lần chia ghi 2 dòng cây tệp (goc.xlsx, chia.json)'
        tep = {t.id: t for t in p.execute(select(M.FileRecord)).scalars().all()}
    _, review = RS.error()
    goc = []
    chia_json = []
    for d in cay:
        t = tep[d.tep_id]
        f = _kho_tep(m, t.sha256)
        assert f.is_file(), f'tệp {d.duong} không có trong kho'
        if d.duong.endswith('goc.xlsx'):
            # tệp trong kho tên là sha256 không đuôi — openpyxl chỉ mở file có đuôi .xlsx
            tam = m.tm / f'goc_{len(goc)}.xlsx'
            tam.write_bytes(f.read_bytes())
            goc.append(review.read_review(tam))
        else:
            chia_json.append(json.loads(f.read_text('utf-8')))
    return {
        'r1': r1.json(), 'r2': r2.json(), 'lan1': lan1, 'lan2': lan2,
        'nk': [{'hanh_dong': n.hanh_dong, 'doi_tuong': n.doi_tuong, 'doi_tuong_id': n.doi_tuong_id,
                'sau': _chuan_chia(n.sau), 'dia_ban_id': n.dia_ban_id} for n in nk],
        'cay': [(_duong_chuan(d.duong), d.phien_ban, d.nguoi_sua_id) for d in cay],
        'goc': goc, 'chia_json': [_chuan_chia(x) for x in chia_json],
    }


def test_chia_201_nhat_ky_va_goc(may):
    a = _chay_thanh_cong(may, may.py)
    b = _chay_thanh_cong(may, may.rs)
    # 201: lan_chia / cau / canh_bao (bỏ id, luc theo giờ)
    assert _chuan_chia(a['r1']) == _chuan_chia(b['r1'])
    assert _chuan_chia(a['r2']) == _chuan_chia(b['r2'])
    assert a['r1']['lan_chia']['nguoi'] == [
        {'ten': 'Phần 1', 'so_ho_so': 1, 'so_dong': 3, 'zip': 'ocr_alpha__Phần 1.zip',
         'thieu_ho_so': [], 'gop': ''},
        {'ten': 'Phần 2', 'so_ho_so': 2, 'so_dong': 3, 'zip': 'ocr_alpha__Phần 2.zip',
         'thieu_ho_so': ['CHUACOGIAY_07519_1_1'], 'gop': ''}]
    assert a['r1']['cau'] == 'Đã chia phiên ocr_alpha thành 2 phần — bấm Tải ZIP ở từng phần để lấy file gửi đi.'
    assert len(a['r1']['canh_bao']) == 1 and 'CHUACOGIAY_07519_1_1' in a['r1']['canh_bao'][0]
    assert a['r2']['lan_chia']['nguoi'] == [
        {'ten': 'Phần A', 'so_ho_so': 1, 'so_dong': 2, 'zip': 'ocr_alpha__Phần A.zip',
         'thieu_ho_so': [], 'gop': ''}]
    # A1 sau chia: lan_chia mới nhất trước, đúng hình
    assert _chuan_chia(a['lan1']) == _chuan_chia(b['lan1'])
    assert _chuan_chia(a['lan2']) == _chuan_chia(b['lan2'])
    assert a['lan1'][0]['nguoi'][0]['ten'] == 'Phần 1'
    # Nhật ký + cây tệp (bỏ mã lần chia theo giờ)
    assert a['nk'] == b['nk']
    assert a['nk'][0]['sau'] == {'phien': 'ocr_alpha', 'bang': 'ra_soat.xlsx', 'lan_chia': 'MA_CHIA',
                                 'phan': [{'ten': 'Phần 1', 'so_ho_so': 1}, {'ten': 'Phần 2', 'so_ho_so': 2}]}
    assert a['cay'] == b['cay']
    # chia.json trong kho: đúng nội dung (bỏ id, luc)
    assert a['chia_json'] == b['chia_json']
    # goc.xlsx trong kho: đọc lại từng dòng phải trùng (kể cả dòng HS2#1 điền cột thiếu từ máy đọc,
    # dòng HS1#tay1 đã kiểm) — so từng dòng để lệch hiện rõ dòng nào
    assert len(a['goc']) == len(b['goc']) == 2
    for i, (x, y) in enumerate(zip(a['goc'], b['goc'])):
        assert x == y, f'goc.xlsx lần {i + 1} khác nhau'
    assert [(r['_id'], r['_trang_thai']) for r in a['goc'][0]] == [
        ('HS1#1', 'Chưa kiểm'), ('HS1#2', 'Chưa kiểm'), ('HS1#tay1', 'Đã kiểm'),
        ('HS2#1', 'Chưa kiểm'), ('HS2#0', 'Chưa kiểm'), ('CHUACOGIAY_07519_1_1#1', 'Chưa kiểm')]
    assert [(r['_id'], r.get('AJ'), r.get('AK')) for r in a['goc'][0] if r['_id'] == 'HS2#1'] == [
        ('HS2#1', 'AJ-máy', 12.5)]


# ------------------------------------------------------------------------------------------------------------ test 3: 503 chưa đặt kho
def test_chia_503_khi_chua_dat_kho(may):
    ch2 = dataclasses.replace(may.cau_hinh, file_store='')
    cong2 = may.cum.cong(ch2)
    cua2 = Cua(cong2, {**may.bien, 'TRUNG_TAM_KHO_TEP': '', 'BANIN_CUA_TAT': 'rust ghi *'},
               may.tm / 'cua_khong_kho.log')
    may.ds_cua.append(cua2)
    py2 = httpx.Client(base_url=f'http://127.0.0.1:{cong2}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    rs2 = httpx.Client(base_url=cua2.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    try:
        c = _gieo_chia(may)
        h = c['h']['nv']
        for kh in (py2, rs2):
            r = kh.get(f'{PO}/{c["po_a"]}/chia-gop', headers=h)
            assert r.status_code == 503, (r.status_code, r.text[:300])
            assert r.json()['ma'] == 'chua_co_kho_tep'
            r = kh.post(f'{PO}/{c["po_a"]}/chia-gop/chia', headers=h,
                        json={'giao': [{'ten': 'P', 'ma': ['HS1']}]})
            assert r.status_code == 503, (r.status_code, r.text[:300])
            assert r.json()['ma'] == 'chua_co_kho_tep'
    finally:
        py2.close()
        rs2.close()
