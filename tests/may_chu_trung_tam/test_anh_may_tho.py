"""Khung việc ảnh cho máy thợ (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*, GĐ A 01/12/2026):

- Nhận việc ảnh (viec.LOAI_ANH) ghi `viec_tep` từ `tham_so.tep` lúc giao — bản Python (viec.nhan) và cửa Rust (viec_chung.rs) trùng từng
  byte trả lời + ảnh chụp mọi bảng; khóa thợ tải được đúng các tệp đó (GET /tho/tep/{sha256}), tệp khác 403.
- Tuyến CHỈ có bản Rust `POST /tho/viec/{id}/anh-xong` (tuyen_ghi/tho_anh.rs): ghi được (ảnh mới, góc, xoay, hồ sơ + nhật ký + sự kiện,
  việc xong), điều kiện ghi sai (trang đã chỉnh góc / ảnh đã bị thay / hồ sơ đã chuyển → việc vẫn xong, kết quả không áp), gửi lại cùng
  Idempotency-Key, lỗi đầu vào; bản Python không có tuyến (404); cửa không bật dòng công tắc nào vẫn chạy bản Rust.
Bỏ qua khi chưa dựng nhị phân."""

import json
from datetime import date

import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M

from .test_cua_rust import Cua
from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import S, _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

NHAN, XONG = '/api/v1/viec/nhan', '/api/v1/tho/viec/{v}/anh-xong'
TUYEN = {('POST', '/api/v1/tho/viec/{id}/anh-xong'), ('POST', '/api/v1/tho/viec/{id}/anh-so')}
SO = '/api/v1/tho/viec/{v}/anh-so'


def _gieo(m, trang_thai='dang_chup', goc=None, xoay=0):
    """Hồ sơ Tiếp nhận một trang GT (ảnh s1) + việc anh_trang chờ (tham_so.tep: s1 hai lần, s2) + việc ảnh tham_so.tep sai dạng."""
    c = _gieo_nhap(m)
    db0 = c['db0']
    with sessionmaker_(m) as p:
        s1 = p.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == S['s1'])).scalar_one()
        h = M.IntakeDossier(dia_ban_id=db0, ngay=date(2026, 12, 1), thon='Alpha', ma='GT1', trang_thai=trang_thai, nguoi_dung_id=c['id_nv'])
        p.add(h)
        p.flush()
        t = M.IntakePage(ho_so_id=h.id, loai='GT', stt=1, tep_id=s1, rong=800, cao=600, goc=goc, xoay=xoay)
        p.add(t)
        p.flush()
        v = [M.Job(dia_ban_id=db0, loai='anh_trang', trang_thai='cho', tham_so={'ho_so_id': h.id, 'trang_id': t.id, 'tep': [S['s1'], S['s2'], S['s1']]}),
             M.Job(dia_ban_id=db0, loai='anh_ra_soat', trang_thai='cho', tham_so={'tep': ['KHONG-PHAI-SHA']}),
             M.Job(dia_ban_id=db0, loai='doc_phieu', trang_thai='cho', tham_so={'tep': [S['s3']]}),
             M.Job(dia_ban_id=db0, loai='doc_bia', trang_thai='cho', tham_so={'ho_so_id': h.id})]       # việc nền đọc bìa của máy chủ
        p.add_all(v)
        p.commit()
        c.update({'ho_so': h.id, 'trang': t.id, **{f'v{i}': x.id for i, x in enumerate(v)}})
    return c


# ------------------------------------------------------------------------------------------------------------ nhận việc ảnh, viec_tep
@pytest.mark.parametrize('loai', [['anh_trang'], ['anh_ra_soat'], ['doc_phieu', 'anh_trang']])
def test_nhan_viec_anh_ghi_viec_tep_nhu_python(may_nhap, loai):  # noqa: F811
    m = may_nhap
    ra = []
    for kh in (m.py, m.rs):
        c = _gieo(m)
        r = kh.post(NHAN, headers=c['h']['tho'], json={'loai': loai, 'dia_ban_id': c['db0']})
        with m.engine.connect() as kn:
            vt = kn.execute(text('SELECT viec_id, sha256 FROM viec_tep ORDER BY viec_id, sha256')).all()
        ra.append((r, _anh(m), vt, c))
    (a, anh_a, vt_a, ca), (b, anh_b, vt_b, cb) = ra
    assert (a.status_code, b.status_code, b.headers.get('x-banin-cua')) == (200, 200, 'rust'), (a.text[:300], b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), kq
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text)
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    def mong(c):
        # nhận việc cũ nhất trong các loại xin: image_page (v0) có trước doc_phieu (v2)
        return {'anh_trang': [(c['v0'], S['s1']), (c['v0'], S['s2'])], 'anh_ra_soat': [], 'doc_phieu': [(c['v2'], S['s3'])]}[
            'anh_trang' if 'anh_trang' in loai else loai[0]]
    assert (sorted(vt_a), sorted(vt_b)) == (sorted(mong(ca)), sorted(mong(cb)))


def test_khoa_tho_tai_dung_tep_cua_viec_anh(may_nhap):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    assert m.rs.post(NHAN, headers=c['h']['tho'], json={'loai': ['anh_trang']}).json()['viec']['id'] == c['v0']
    for kh in (m.py, m.rs):
        assert kh.get(f'/api/v1/tho/tep/{S["s1"]}', headers=c['h']['tho']).content == b'tep s1'
        assert kh.get(f'/api/v1/tho/tep/{S["s3"]}', headers=c['h']['tho']).status_code == 403


# ------------------------------------------------------------------------------------------------------------ anh-xong (chỉ Rust)
def _nhan(m, c):
    v = m.rs.post(NHAN, headers=c['h']['tho'], json={'loai': ['anh_trang']}).json()['viec']
    assert v['id'] == c['v0'], v
    return v['lan_nhan']


def _than(c, lan, **kw):
    return {'lan_nhan': lan, 'trang_id': c['trang'], 'sha_goc': S['s1'], 'sha_moi': S['s3'], 'rong': 1200, 'cao': 900,
            'goc': [[0.1, 0.123456], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]], 'xoay': 90, 'lam_ro_sha': S['s4'], **kw}


def _doc(m, c):
    with m.engine.connect() as kn:
        tr = kn.execute(text('SELECT t.sha256, tr.rong, tr.cao, tr.goc::text, tr.xoay FROM tn_trang tr JOIN tep t ON t.id = tr.tep_id '
                             'WHERE tr.id = :i'), {'i': c['trang']}).one()
        h = kn.execute(text('SELECT phien_ban FROM tn_ho_so WHERE id = :i'), {'i': c['ho_so']}).scalar()
        v = kn.execute(text('SELECT trang_thai, ket_qua::text FROM viec WHERE id = :i'), {'i': c['v0']}).one()
        nk = kn.execute(text("SELECT nguon, sau::text FROM nhat_ky WHERE hanh_dong = 'anh_may_tho'")).all()
        sk = kn.execute(text("SELECT count(*) FROM su_kien WHERE doi_tuong = 'tn_ho_so' AND doi_tuong_id = :i"), {'i': str(c['ho_so'])}).scalar()
    return tr, h, (v[0], json.loads(v[1]) if v[1] else None), nk, sk


def test_anh_xong_ghi_duoc_va_gui_lai_cung_khoa(may_nhap):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    lan = _nhan(m, c)
    tr0, h0, _, _, sk0 = _doc(m, c)
    dau = {**c['h']['tho'], 'Idempotency-Key': 'k-anh'}
    r = m.rs.post(XONG.format(v=c['v0']), headers=dau, json=_than(c, lan))
    assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:400]
    tr, h, (tt, kq), nk, sk = _doc(m, c)
    assert kq.get('ap'), kq
    assert tr[0] == S['s3'] and tr[1:3] == (1200, 900) and json.loads(tr[3]) == [[0.1, 0.1235], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]] and tr[4] == 90
    assert h == h0 + 1 and sk == sk0 + 1
    assert tt == 'xong' and kq == {'ap': True, 'trang_id': c['trang'], 'sha_moi': S['s3'], 'lam_ro_sha': S['s4']}
    assert [(x[0], json.loads(x[1])['viec_id']) for x in nk] == [('tu_dong', c['v0'])]
    assert r.json()['trang_thai'] == 'xong' and r.json()['ket_qua'] == kq
    anh = _anh(m)
    lai = m.rs.post(XONG.format(v=c['v0']), headers=dau, json=_than(c, lan))
    assert lai.status_code == 200 and lai.headers.get('idempotent-replayed') == 'true' and lai.json() == r.json()
    assert not (kq := _so_anh(anh, _anh(m))), kq[:20]
    # việc đã xong: gửi lại khóa khác → 409 mat_viec
    assert m.rs.post(XONG.format(v=c['v0']), headers=c['h']['tho'], json=_than(c, lan)).status_code == 409


@pytest.mark.parametrize('ten, gieo, than, ly_do', [
    ('da_chinh_goc', {'goc': [[0, 0], [1, 0], [1, 1], [0, 1]]}, {}, 'người dùng đã chỉnh góc'),
    # góc người chỉnh tính theo ảnh gốc: máy không gửi góc mà đổi ảnh / cỡ thì vẫn không được áp
    ('da_chinh_goc_may_khong_gui_goc', {'goc': [[0, 0], [1, 0], [1, 1], [0, 1]]}, {'goc': None, 'xoay': None}, 'người dùng đã chỉnh góc'),
    ('da_xoay', {'xoay': 90}, {}, 'người dùng đã xoay trang'),
    ('da_xoay_may_gui_xoay_0', {'xoay': 270}, {'xoay': 0, 'goc': None}, 'người dùng đã xoay trang'),
    ('anh_da_thay', {}, {'sha_goc': S['s2']}, 'ảnh của trang đã bị thay'),
    ('ho_so_da_chuyen', {'trang_thai': 'da_chuyen'}, {}, 'hồ sơ đã chuyển / hủy'),
])
def test_anh_xong_dieu_kien_sai_bo_ket_qua_viec_van_xong(may_nhap, ten, gieo, than, ly_do):  # noqa: F811
    m = may_nhap
    c = _gieo(m, **gieo)
    lan = _nhan(m, c)
    tr0, h0, _, _, sk0 = _doc(m, c)
    r = m.rs.post(XONG.format(v=c['v0']), headers=c['h']['tho'], json=_than(c, lan, **than))
    assert r.status_code == 200, r.text[:300]
    tr, h, (tt, kq), nk, sk = _doc(m, c)
    assert (tr, h, sk, nk) == (tr0, h0, sk0, [])
    assert tt == 'xong' and kq['ap'] is False and kq['ly_do'] == ly_do


def test_anh_xong_du_dieu_kien_khong_doi_gi(may_nhap):  # noqa: F811
    """Cùng ảnh, cùng cỡ, không góc, xoay 0: việc xong `ap` + `khong_doi`, trang / hồ sơ / nhật ký / sự kiện hồ sơ không đổi."""
    m = may_nhap
    c = _gieo(m)
    lan = _nhan(m, c)
    tr0, h0, _, _, sk0 = _doc(m, c)
    r = m.rs.post(XONG.format(v=c['v0']), headers=c['h']['tho'],
                  json=_than(c, lan, sha_moi=S['s1'], rong=800, cao=600, goc=None, xoay=0, lam_ro_sha=None))
    assert r.status_code == 200, r.text[:300]
    tr, h, (tt, kq), nk, sk = _doc(m, c)
    assert (tr, h, sk, nk) == (tr0, h0, sk0, [])
    assert (tt, kq) == ('xong', {'ap': True, 'khong_doi': True, 'trang_id': c['trang'], 'sha_moi': S['s1']})


def test_viec_ton_dem_viec_anh_cho_tru_doc_bia(may_nhap):  # noqa: F811
    """Thanh bên: anh_cho đếm việc ảnh cho máy thợ đang chờ (anh_trang, anh_ra_soat, doc_phieu) — không đếm doc_bia (việc nền máy chủ)."""
    m = may_nhap
    c = _gieo(m)
    r = m.py.get(f'/api/v1/dia-ban/{c["db0"]}/viec-ton', headers=c['h']['admin'])
    assert r.status_code == 200 and r.json()['viec']['anh_cho'] == 3, r.text[:300]


@pytest.mark.parametrize('ten, ai, than, viec, ma', [
    ('thieu_tep', 'tho', {'sha_moi': S['s9']}, 'v0', (409, 'thieu_tep')),
    ('mat_viec', 'tho', {'lan_nhan': 99}, 'v0', (409, 'mat_viec')),
    ('trang_khac', 'tho', {'trang_id': 999999}, 'v0', (422, 'du_lieu_sai')),
    ('goc_sai', 'tho', {'goc': [[0, 0], [2, 0], [1, 1], [0, 1]]}, 'v0', (422, 'du_lieu_sai')),
    ('xoay_sai', 'tho', {'xoay': 45}, 'v0', (422, 'du_lieu_sai')),
    ('thieu_sha_goc', 'tho', {'sha_goc': None}, 'v0', (422, 'du_lieu_sai')),
    ('khong_admin', 'nv', {}, 'v0', (403, 'khong_du_quyen')),
    ('chua_dang_nhap', None, {}, 'v0', (401, None)),
    ('khong_co_viec', 'tho', {}, None, (404, 'khong_co')),
])
def test_anh_xong_loi_dau_vao(may_nhap, ten, ai, than, viec, ma):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    lan = _nhan(m, c)
    anh = _anh(m)
    r = m.rs.post(XONG.format(v=c[viec] if viec else 999999), headers=c['h'][ai], json=_than(c, lan, **than))
    assert (r.status_code, r.headers.get('x-banin-cua')) == (ma[0], 'rust'), r.text[:300]
    if ma[1]:
        assert r.json()['ma'] == ma[1], r.text[:300]
    assert not (kq := _so_anh(anh, _anh(m))), kq[:20]


def test_anh_xong_viec_khong_phai_anh_trang(may_nhap):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    v = m.rs.post(NHAN, headers=c['h']['tho'], json={'loai': ['doc_phieu']}).json()['viec']
    r = m.rs.post(XONG.format(v=v['id']), headers=c['h']['tho'], json=_than(c, v['lan_nhan']))
    assert (r.status_code, r.json()['truong']) == (422, 'viec'), r.text[:300]


def test_anh_xong_chi_rust_python_khong_co_cua_khong_cong_tac_van_chay(may_nhap, tmp_path):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    lan = _nhan(m, c)
    assert m.py.post(XONG.format(v=c['v0']), headers=c['h']['tho'], json=_than(c, lan)).status_code == 404
    cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': ''}, tmp_path / 'cua_trong.log')
    m.ds_cua.append(cua)
    import httpx

    from . import so_cua
    with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
        r = kh.post(XONG.format(v=c['v0']), headers=c['h']['tho'], json=_than(c, lan))
        assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:300]
        # JSON hỏng (tuyến thường nhường Python) → 503 của cửa, không chuyển sang Python
        r = kh.post(XONG.format(v=c['v0']), headers={**c['h']['tho'], 'Content-Type': 'application/json'}, content=b'{"lan_nhan": ')
        assert (r.status_code, r.json()['ma']) == (503, 'chua_xu_ly_duoc'), r.text[:300]


# ------------------------------------------------------------------------------------------------------------ anh-so (chạy song song, GĐ B)
def _thanh_so(m, c):
    with m.engine.begin() as kn:
        kn.execute(text('''UPDATE viec SET tham_so = tham_so || '{"so": true, "muc": "gt"}'::jsonb WHERE id = :i'''), {'i': c['v0']})


def test_anh_so_chi_ghi_vao_viec_khong_doi_ho_so(may_nhap):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    _thanh_so(m, c)
    lan = _nhan(m, c)
    tr0, h0, _, _, sk0 = _doc(m, c)
    dau = {**c['h']['tho'], 'Idempotency-Key': 'k-so'}
    ket_qua = {'goc': [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]], 'xoay': 90}
    r = m.rs.post(SO.format(v=c['v0']), headers=dau, json={'lan_nhan': lan, 'ket_qua': ket_qua})
    assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:300]
    tr, h, (tt, kq), nk, sk = _doc(m, c)
    assert (tr, h, sk, nk) == (tr0, h0, sk0, [])
    assert (tt, kq) == ('xong', {'muc': 'gt', 'may_tho': ket_qua})
    anh = _anh(m)
    lai = m.rs.post(SO.format(v=c['v0']), headers=dau, json={'lan_nhan': lan, 'ket_qua': ket_qua})
    assert lai.status_code == 200 and lai.headers.get('idempotent-replayed') == 'true' and lai.json() == r.json()
    assert not (kq := _so_anh(anh, _anh(m))), kq[:20]
    assert m.py.post(SO.format(v=c['v0']), headers=c['h']['tho'], json={'lan_nhan': lan, 'ket_qua': {}}).status_code == 404


@pytest.mark.parametrize('ten, so, duong, than, truong', [
    ('anh_xong_cho_viec_so', True, XONG, None, 'viec'),
    ('anh_so_cho_viec_thuong', False, SO, {'ket_qua': {'ma': 'x'}}, 'viec'),
    ('anh_so_thieu_ket_qua', True, SO, {}, 'ket_qua'),
    ('anh_so_goc_thieu_diem', True, SO, {'ket_qua': {'goc': [[0, 0], [1, 0]], 'xoay': 0}}, 'ket_qua'),
    ('anh_so_goc_ngoai_anh', True, SO, {'ket_qua': {'goc': [[0, 0], [1.2, 0], [1, 1], [0, 1]]}}, 'ket_qua'),
    ('anh_so_xoay_sai', True, SO, {'ket_qua': {'xoay': 45}}, 'ket_qua'),
    ('anh_so_khoa_la', True, SO, {'ket_qua': {'goc': None, 'them': 'x' * 1000}}, 'ket_qua'),
    ('anh_so_khoa_cua_muc_khac', True, SO, {'ket_qua': {'ma': 'AB 123456'}}, 'ket_qua'),
])
def test_anh_so_va_anh_xong_dung_loai_viec(may_nhap, ten, so, duong, than, truong):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    if so:
        _thanh_so(m, c)
    lan = _nhan(m, c)
    anh = _anh(m)
    r = m.rs.post(duong.format(v=c['v0']), headers=c['h']['tho'], json=_than(c, lan) if than is None else {'lan_nhan': lan, **than})
    assert (r.status_code, r.headers.get('x-banin-cua')) == (422, 'rust'), r.text[:300]
    t = r.json()['truong']
    assert t == truong or t == [truong], r.text[:300]
    assert not (kq := _so_anh(anh, _anh(m))), kq[:20]
