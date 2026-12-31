"""Ba tuyến ghi còn lại của trang Nhập đơn qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi: don_chuyen.rs, don_ky_cho.rs, don_tep.rs) ghi
CSDL và kho tệp đúng như máy chủ Python: Chuyển vào OCR (POST /dia-ban/{id}/don/chuyen — việc OCR mỗi thôn, gộp vào việc còn chờ),
chữ ký chờ của Ký bù trên điện thoại (POST /don/{id}/chu-ky-cho, multipart) và tải tệp của đơn lên kho (PUT /dia-ban/{id}/tep/{sha256}).
Cùng cách so với test_cua_rust_ghi_nhap_don.py (chạy lần lượt Python rồi cửa trên cùng CSDL thử, so trả lời từng byte và ảnh chụp mọi
bảng + kho tệp); ca bản Rust phải nhường nằm trong chuỗi với mong = 'python'. In cả ngày (GET /dia-ban/{id}/don/in — ghép PDF bằng lopdf,
so theo cấu trúc): test_cua_rust_don_in.py."""

import hashlib
import re
from datetime import date
from pathlib import Path

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import GIO, B, _anh, _dien, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap_don import NGAY, S, TAO_LUC, _bo_luc, _gieo_nd, may_nd  # noqa: F401 — fixture dùng chung

PNG = b'\x89PNG\r\n\x1a\n' + b'chu ky png'
JPEG = b'\xff\xd8\xff\xe0' + b'chu ky jpeg'
MOI = b'tep moi cua don'
S_MOI = hashlib.sha256(MOI).hexdigest()
NGAY_KHAC = date(2026, 11, 21)


def _gieo_cl(m):
    """_gieo_nd + đơn đã lưu ở ba thôn (Alpha gộp vào việc còn chờ, Gamma xếp việc mới, Beta có việc lô đang chạy, Delta có việc còn chờ
    mà tham_so có số thực), đơn chưa ký / đã ký / đã hủy cho chữ ký chờ, đơn ở địa bàn khác."""
    c = _gieo_nd(m)
    with sessionmaker_(m) as p:
        tep = {k: p.query(M.FileRecord.id).filter(M.FileRecord.sha256 == S[k]).scalar() for k in ('s1', 's2', 's3', 's4', 's5', 's6')}
        db0, db1 = c['db0'], c['db1']
        c['id_nv3'] = p.query(M.User.id).filter(M.User.email == 'nv3@gmail.com').scalar()

        def don(ma_khach, ma, thon, **kw):
            d = M.RegistrationForm(**{'dia_ban_id': db0, 'ngay_luu': NGAY, 'nguoi_dung_id': c['id_nv'], 'nguon': 'may_tinh', 'tao_luc': TAO_LUC,
                             'ma_khach': ma_khach, 'ma': ma, 'khoa_ma': ma.lower(), 'thon': thon, **kw})
            p.add(d)
            p.flush()
            return d.id
        c['a1'] = don('cl-a1', 'AL 001', 'Alpha', tep_don_id=tep['s1'], tep_cccd_id=tep['s2'], ho_ten='Một Alpha')
        c['a2'] = don('cl-a2', 'AL 002', 'Alpha', tep_don_id=tep['s3'], nguoi_dung_id=c['id_nv3'])
        c['g1'] = don('cl-g1', 'GA 001', 'Gamma', tep_don_id=tep['s4'], ngay_luu=NGAY_KHAC)
        c['b1'] = don('cl-b1', 'BE 001', 'Beta', tep_don_id=tep['s5'])
        c['d1'] = don('cl-d1', 'DE 001', 'Delta', tep_don_id=tep['s6'])
        c['k1'] = don('cl-k1', 'KY 001', 'Alpha', ho_ten='Chưa Ký')
        c['k_da_ky'] = don('cl-k2', 'KY 002', 'Alpha', tep_chu_ky_id=tep['s1'])
        c['k_huy'] = don('cl-k3', 'KY 003', 'Alpha', trang_thai='huy')
        c['k_db1'] = don('cl-k4', 'KY 004', 'Alpha', dia_ban_id=db1)
        for khoa, tt, ts in (('ocr:ddk_beta#2', 'dang_lam', {'loai_ho_so': 'ddk', 'ho_so': []}),
                             ('ocr:ddk_alpha', 'cho', {'nguon': 'don_dkdd', 'loai_ho_so': 'ddk', 'thon': 'Alpha',
                                                       'ho_so': [{'id': 999999, 'ma': 'ZZ 1', 'tep': []}, {'ma': 'không id'}]}),
                             ('ocr:ddk_delta', 'cho', {'loai_ho_so': 'ddk', 'ho_so': [], 'ty_le': 1.5})):
            p.add(M.Job(dia_ban_id=db0, loai='ocr', khoa_trung=khoa, trang_thai=tt, tham_so=ts))
        p.commit()
    return c


DB = '/api/v1/dia-ban/{db0}'
CH = DB + '/don/chuyen'
CKC = '/api/v1/don/{%s}/chu-ky-cho'


def _anh_ky(b, ten='chu_ky.png', kieu='image/png'):
    return {'anh': (ten, b, kieu)}


BUOC = [
    # --- Chuyển vào OCR
    B('ch_chi_xem', 'xem', 'POST', CH, json={}),
    B('ch_khong_db', 'nv', 'POST', '/api/v1/dia-ban/999999/don/chuyen', json={}),
    B('ch_db_chi_xem', 'nv', 'POST', '/api/v1/dia-ban/{db1}/don/chuyen', json={}),
    B('ch_beta_dang_ocr', 'nv', 'POST', CH, json={'ids': ['{b1}']}),
    B('ch_rong', 'nv', 'POST', CH, json={'ngay': '2026-01-01'}),
    B('ch_ids_rong', 'nv', 'POST', CH, json={'ids': []}),
    B('ch_ids_chu', 'nv', 'POST', CH, 'python', json={'ids': '1'}),
    B('ch_ngay_sai', 'nv', 'POST', CH, 'python', json={'ngay': '20/11/2026'}),
    B('ch_nguoi_chu', 'nv', 'POST', CH, 'python', json={'nguoi': '3'}),
    B('ch_nguoi_may', 'admin', 'POST', CH, json={'nguoi': 0}),
    B('ch_alpha_gop', 'nv', 'POST', CH, khoa='k-ch', json={'ids': ['{a2}', '{b1}', 999999], 'nguoi': '{id_nv3}'}),
    B('ch_alpha_gop_lai', 'nv', 'POST', CH, khoa='k-ch', json={'ids': ['{a2}', '{b1}', 999999], 'nguoi': '{id_nv3}'}),
    B('ch_ngay', 'nv', 'POST', CH, json={'ngay': NGAY_KHAC.isoformat(), 'ids': ['{g1}', '{a1}']}),
    B('ch_hai_thon', 'nv', 'POST', CH, json={'ids': ['{a1}', '{g1}']}),
    B('ch_delta_so_thuc', 'nv', 'POST', CH, 'python', json={'ids': ['{d1}']}),
    B('ch_da_chuyen', 'nv', 'POST', CH, json={'ids': ['{a1}', '{d1}']}),
    # --- chữ ký chờ (Ký bù trên điện thoại)
    B('ckc_khong_co', 'nv', 'POST', '/api/v1/don/999999/chu-ky-cho', files=_anh_ky(PNG)),
    B('ckc_khong_co_truoc_anh_sai', 'nv', 'POST', '/api/v1/don/999999/chu-ky-cho', files=_anh_ky(b'GIF89a...', 'a.gif', 'image/gif')),
    B('ckc_chi_xem', 'xem', 'POST', CKC % 'k1', files=_anh_ky(PNG)),
    B('ckc_db_khac', 'nv', 'POST', CKC % 'k_db1', files=_anh_ky(PNG)),
    B('ckc_huy', 'nv', 'POST', CKC % 'k_huy', files=_anh_ky(PNG)),
    B('ckc_da_ky', 'nv', 'POST', CKC % 'k_da_ky', files=_anh_ky(PNG)),
    B('ckc_dien_thoai', 'nv', 'POST', CKC % 'don_dt', files=_anh_ky(PNG)),
    B('ckc_thieu_anh', 'nv', 'POST', CKC % 'k1', 'python', files={'x': ('a.png', PNG, 'image/png')}),
    B('ckc_anh_la_chu', 'nv', 'POST', CKC % 'k1', 'python', data={'anh': 'abc'}),
    B('ckc', 'nv', 'POST', CKC % 'k1', files=_anh_ky(PNG)),
    B('ckc_thay', 'nv3', 'POST', CKC % 'k1', files=_anh_ky(JPEG, 'chu_ky.jpg', 'image/jpeg')),
    B('ckc_khong_dang_nhap', None, 'POST', CKC % 'k1', files=_anh_ky(PNG)),
    # --- tải tệp của đơn lên kho
    B('tep_tai', 'nv', 'PUT', DB + '/tep/' + S_MOI, content=MOI),
    B('tep_tai_lai', 'nv3', 'PUT', DB + '/tep/' + S_MOI, content=MOI),
    B('tep_da_co_kho', 'admin', 'PUT', DB + '/tep/' + S['s1'], content=b'tep s1'),
    B('tep_sai_bam', 'nv', 'PUT', DB + '/tep/' + S['s9'], content=b'khac'),
    B('tep_sha_hoa', 'nv', 'PUT', DB + '/tep/' + S_MOI.upper(), content=MOI),
    B('tep_sha_ngan', 'nv', 'PUT', DB + '/tep/abc', content=MOI),
    B('tep_chi_xem', 'xem', 'PUT', DB + '/tep/' + S_MOI, content=MOI),
    B('tep_db_chi_xem', 'nv', 'PUT', '/api/v1/dia-ban/{db1}/tep/' + S_MOI, content=MOI),
    B('tep_khong_db', 'nv', 'PUT', '/api/v1/dia-ban/999999/tep/' + S_MOI, content=MOI),
    B('tep_khong_dang_nhap', None, 'PUT', DB + '/tep/' + S_MOI, 'python', content=MOI),
    B('tep_thieu_sau', 'nv', 'POST', DB + '/tep/thieu', json={'sha256': [S_MOI, S['s9']]}),
]

#: tuyến ghi của cửa mà chuỗi này phủ (test_cua_rust_ghi bỏ qua khi kiểm "mọi tuyến đã được bản Rust làm").
TUYEN = {('POST', '/api/v1/dia-ban/{id}/don/chuyen'), ('POST', '/api/v1/don/{id}/chu-ky-cho'), ('PUT', '/api/v1/dia-ban/{id}/tep/{ten}')}


def _chay(m, kh):
    c = _gieo_cl(m)
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _bo_luc(_anh(m)), sorted(str(f.relative_to(m.kho)) for f in m.kho.rglob('*') if f.is_file())


def test_chuoi_nhap_don_con_lai_trung_ban_python(may_nd):  # noqa: F811
    ra_py, anh_py, kho_py = _chay(may_nd, may_nd.py)
    ra_rs, anh_rs, kho_rs = _chay(may_nd, may_nd.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        if not kq and 'idempotent-replayed' not in r.headers and GIO.sub('GIỜ', a.text) != GIO.sub('GIỜ', r.text):
            lech.append(f'{b["ten"]}: thân khác byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert kho_py == kho_rs
    ma = {b['ten']: r.status_code for b, r in zip(BUOC, ra_rs)}
    assert {ma[k] for k in ('ch_chi_xem', 'ch_db_chi_xem', 'ckc_chi_xem', 'ckc_db_khac', 'tep_chi_xem', 'tep_db_chi_xem')} == {403}
    assert (ma['ch_beta_dang_ocr'], ma['ckc_khong_co_truoc_anh_sai'], ma['ckc_khong_co'], ma['tep_sai_bam'], ma['tep_sha_hoa']) == (409, 404, 404, 422, 422)
    phat_lai = [b['ten'] for b, r in zip(BUOC, ra_rs) if r.headers.get('idempotent-replayed') == 'true']
    assert phat_lai == ['ch_alpha_gop_lai'], phat_lai
    da_lam = {(b['pt'], re.sub(r'\{(db\d|don\w*|a\d|g\d|k\w*)\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0]))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    da_lam = {(pt, re.sub(r'/tep/[0-9a-f]{64}$', '/tep/{ten}', d)) for pt, d in da_lam}
    assert TUYEN <= da_lam, TUYEN - da_lam
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang
    # số liệu chính: Alpha gộp vào việc còn chờ (giữ hồ sơ cũ), Gamma xếp việc mới, chữ ký chờ thay bằng JPEG
    j = {b['ten']: r.json() for b, r in zip(BUOC, ra_rs) if r.headers.get('content-type', '').startswith('application/json')}
    assert j['ch_beta_dang_ocr']['thon'] == ['Beta'] and j['ch_alpha_gop']['so_don'] == 1
    assert [v['thon'] for v in j['ch_ngay']['viec']] == ['Gamma'] and [v['thon'] for v in j['ch_hai_thon']['viec']] == ['Alpha']
    assert j['ckc'] == {'ma': 'KY 001', 'thon': 'Alpha', 'ho_ten': 'Chưa Ký', 'ngay_don': '20/11/2026', 'loi_phien': '', 'cho_ghep': True}
    assert (j['tep_tai']['moi'], j['tep_tai_lai']['moi'], j['tep_thieu_sau']['thieu']) == (True, False, [S['s9']])
    with sessionmaker_(may_nd) as p:
        id_ma = dict(p.query(M.RegistrationForm.ma, M.RegistrationForm.id).all())
        v = p.query(M.Job).filter(M.Job.khoa_trung == 'ocr:ddk_alpha').one()
        assert [h.get('id') for h in v.tham_so['ho_so']] == [999999, None, id_ma['AL 002'], id_ma['AL 001']]
        assert p.get(M.RegistrationForm, id_ma['AL 001']).chuyen['viec_id'] == v.id
        d = p.get(M.RegistrationForm, id_ma['KY 001'])
        assert d.chu_ky_cho_tep_id == p.query(M.FileRecord.id).filter(M.FileRecord.sha256 == hashlib.sha256(JPEG).hexdigest()).scalar()
