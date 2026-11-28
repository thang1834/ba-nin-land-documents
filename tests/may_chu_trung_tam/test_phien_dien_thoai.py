"""Phiên điện thoại (BM-5 của docs/ke-hoach-cai-thien.md, trung_tam/xac_thuc.py): phiên đăng nhập bằng mã ghép chỉ gọi được nhóm tuyến
chụp / gửi / ký (TUYEN_CUA_DIEN_THOAI) — tuyến khác 403 khong_du_quyen, kể cả mã do quản trị viên tạo; hạn 72 giờ tính từ lần dùng cuối,
không quá trần 30 ngày; chỉ máy tính ghép bằng mã của quản trị viên (bộ cài máy thợ) giữ phiên đầy đủ. Bảng tuyến của cửa Rust
(rust/crates/may_chu/src/xac_thuc.rs) chép đúng bảng Python và không khớp nhầm tuyến khác. Dữ liệu giả."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M
from trung_tam import xac_thuc
from trung_tam.xac_thuc import CAU_DIEN_THOAI, TUYEN_CUA_DIEN_THOAI

from .test_ma_tran_phan_quyen import BANG

XT_RS = Path(__file__).resolve().parents[2] / 'rust' / 'crates' / 'may_chu' / 'src' / 'xac_thuc.rs'


def _mau(duong):
    return re.sub(r'\{[^}]*\}', '{}', duong)


def _bang_rust():
    chu = XT_RS.read_text('utf-8')
    khoi = re.search(r'const TUYEN_CUA_DIEN_THOAI: &\[\(&str, &str\)\] = &\[(.*?)\];', chu, re.S)
    assert khoi, 'mẫu đọc bảng tuyến điện thoại của cửa Rust không còn khớp'
    return re.findall(r'\("(\w+)",\s*"([^"]+)"\)', khoi.group(1))


def _khop_rust(mau, duong):
    """Chép xac_thuc.rs khop_mau: `{}` là một đoạn bất kỳ không rỗng."""
    a, b = mau.split('/'), duong.split('/')
    return len(a) == len(b) and all(m == x or (m == '{}' and x) for m, x in zip(a, b))


# ------------------------------------------------------------------------------------------------------------ bảng tuyến
def test_bang_tuyen_dien_thoai_khop_cua_rust_va_ton_tai():
    rs = _bang_rust()
    assert len(rs) == len(set(rs)) == len(TUYEN_CUA_DIEN_THOAI) == 33
    assert set(rs) == {(pt, _mau(d)) for pt, d in TUYEN_CUA_DIEN_THOAI}
    assert {(pt, d) for pt, d in TUYEN_CUA_DIEN_THOAI} <= {tuple(k.split(' ', 1)) for k in BANG}, 'tuyến điện thoại không còn trong app'
    # không tuyến nào của điện thoại chạm quản trị / mã ghép / máy thợ / nhập / sự kiện / tạo việc
    assert not [d for _, d in TUYEN_CUA_DIEN_THOAI if re.search(r'quan-tri|ma-ghep|nguoi-dung|thiet-bi|/tho/|/nhap/|su-kien|/viec|goi-ma|/toi', d)]
    chu = XT_RS.read_text('utf-8')
    assert f'const CAU_DIEN_THOAI: &str = "{CAU_DIEN_THOAI}";' in chu
    assert xac_thuc.HAN_PHIEN_DIEN_THOAI == timedelta(hours=72) and chu.count('CASE WHEN p.chi_dien_thoai THEN 72 ELSE $2 END') == 1
    assert chu.count('CASE WHEN chi_dien_thoai THEN 72 ELSE $2 END') == 2


def test_mau_rust_khong_khop_nham_tuyen_khac():
    """Cửa Rust so đường dẫn thật với mẫu `{}`, Python so mẫu tuyến FastAPI đã khớp: thay tham số của MỌI tuyến trong app bằng một giá trị
    thì mẫu Rust chỉ khớp đúng những tuyến có trong bảng Python."""
    rs = _bang_rust()
    lech = []
    for khoa in BANG:
        pt, mau = khoa.split(' ', 1)
        for gt in ('1', 'abc'):
            duong = re.sub(r'\{[^}]*\}', gt, mau)
            if any(p == pt and _khop_rust(m, duong) for p, m in rs) != ((pt, mau) in TUYEN_CUA_DIEN_THOAI):
                lech.append((khoa, duong))
    assert not lech, lech


# ------------------------------------------------------------------------------------------------------------ đăng nhập bằng mã ghép
@pytest.fixture
def db_thu(phien):
    db = M.DiaBan(ma='tinh_thu/xa_dt', ten_tinh='Tỉnh Thử', ten_xa='Xã Điện Thoại')
    phien.add(db)
    phien.flush()
    phien.add(M.Thon(dia_ban_id=db.id, ten='Thôn Một'))
    phien.commit()
    return db.id


def _ghep(may_khach, nguoi, loai='web', dia_ban_id=None):
    ma = may_khach.post('/api/v1/ma-ghep', headers=nguoi, json={'dia_ban_id': dia_ban_id}).json()['ma']
    r = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': {'ten': f'Điện thoại {loai}', 'loai': loai}})
    assert r.status_code == 200, r.text
    return {'Authorization': f'Bearer {r.json()["phien"]}'}, r.json()


def _pdn(phien, h):
    phien.expire_all()
    return phien.execute(select(M.PhienDangNhap).where(M.PhienDangNhap.bam == xac_thuc.bam(h['Authorization'].split(' ', 1)[1]))).scalar_one()


def _con_gio(phien, h):
    return phien.execute(text('SELECT extract(epoch FROM het_han_luc - now()) / 3600 FROM phien_dang_nhap WHERE id = :i'),
                         {'i': _pdn(phien, h).id}).scalar()


def _bi_chan(r):
    assert (r.status_code, r.json()['ma'], r.json()['loi']) == (403, 'khong_du_quyen', CAU_DIEN_THOAI), r.text[:300]


def test_phien_ma_ghep_chi_goi_duoc_tuyen_dien_thoai(phien, may_khach, vao, db_thu):
    nv = vao('nv@thu.vn', quyen={db_thu: 'sua'})
    for loai in ('web', 'android'):
        dt, tl = _ghep(may_khach, nv, loai, db_thu)
        assert tl['dia_ban_id'] == db_thu and 71.9 < _con_gio(phien, dt) <= 72 and _pdn(phien, dt).chi_dien_thoai
        assert may_khach.get('/api/v1/dia-ban', headers=dt).status_code == 200
        assert may_khach.get(f'/api/v1/dia-ban/{db_thu}/tiep-nhan', headers=dt, params={'cua_toi': 1}).status_code == 200
        r = may_khach.post(f'/api/v1/dia-ban/{db_thu}/tiep-nhan', headers=dt, json={'thon': 'Thôn Một'})
        assert r.status_code == 201, r.text
        for pt, duong, kw in (('GET', '/api/v1/toi', {}), ('POST', '/api/v1/ma-ghep', {'json': {}}), ('GET', '/api/v1/su-kien?mot_lan=1', {}),
                              ('GET', f'/api/v1/dia-ban/{db_thu}/viec', {}), ('POST', f'/api/v1/dia-ban/{db_thu}/tiep-nhan/chuyen', {'json': {}}),
                              ('GET', f'/api/v1/dia-ban/{db_thu}/don', {}), ('GET', '/api/v1/quan-tri/nguoi-dung', {})):
            _bi_chan(may_khach.request(pt, duong, headers=dt, **kw))
        assert may_khach.post('/api/v1/dang-xuat', headers=dt).status_code == 200
        assert may_khach.get('/api/v1/dia-ban', headers=dt).status_code == 401
    assert may_khach.get('/api/v1/toi', headers=nv).status_code == 200       # phiên Google của máy tính tạo mã không đổi


def test_ma_cua_quan_tri_vien_chi_may_tinh_giu_phien_day_du(phien, may_khach, vao):
    """Điện thoại của quản trị viên cũng chỉ chụp / gửi / ký; máy tính (bộ cài máy thợ banin-cai, loại windows) ghép bằng mã của quản trị
    viên thì giữ phiên đầy đủ như trước để cấp khóa thợ. Máy tính ghép bằng mã của nhân viên: phiên điện thoại."""
    admin, nv = vao('qt@thu.vn', vai='admin'), vao('nv@thu.vn')
    dt, _ = _ghep(may_khach, admin, 'web')
    _bi_chan(may_khach.post('/api/v1/quan-tri/may-tho', headers=dt, json={'ten': 'Máy thợ'}))
    _bi_chan(may_khach.get('/api/v1/quan-tri/nguoi-dung', headers=dt))
    cai, _ = _ghep(may_khach, admin, 'windows')
    assert not _pdn(phien, cai).chi_dien_thoai
    assert may_khach.post('/api/v1/quan-tri/may-tho', headers=cai, json={'ten': 'Máy thợ'}).status_code == 200
    assert may_khach.get('/api/v1/toi', headers=cai).status_code == 200
    may_nv, _ = _ghep(may_khach, nv, 'windows')
    assert _pdn(phien, may_nv).chi_dien_thoai
    _bi_chan(may_khach.get('/api/v1/toi', headers=may_nv))


def test_phien_dien_thoai_gia_han_72_gio_khong_qua_tran(phien, may_khach, vao, db_thu):
    nv = vao('nv@thu.vn', quyen={db_thu: 'xem'})
    thon = f'/api/v1/dia-ban/{db_thu}/thon'                                   # tuyến điện thoại không đổi chuỗi phiên web
    web, _ = _ghep(may_khach, nv, 'web')
    app, _ = _ghep(may_khach, nv, 'android')
    for h in (web, app):
        phien.execute(text("UPDATE phien_dang_nhap SET het_han_luc = now() + interval '30 minutes' WHERE id = :i"), {'i': _pdn(phien, h).id})
        phien.commit()
        assert may_khach.get(thon, headers=h).status_code == 200
        assert 71.9 < _con_gio(phien, h) <= 72                               # gia hạn theo lần dùng, cả điện thoại có app (không phải web)
        phien.execute(text("UPDATE phien_dang_nhap SET tao_luc = now() - interval '30 days' + interval '2 hours', "
                           "het_han_luc = now() + interval '30 minutes' WHERE id = :i"), {'i': _pdn(phien, h).id})
        phien.commit()
        assert may_khach.get(thon, headers=h).status_code == 200
        assert 1.9 < _con_gio(phien, h) <= 2.01                              # đẩy tới trần 30 ngày, không quá
    # đổi chuỗi phiên mỗi 24 giờ: chỉ phiên web (app giữ chuỗi trong máy)
    for h in (web, app):
        phien.execute(text("UPDATE phien_dang_nhap SET tao_luc = now() - interval '25 hours' WHERE id = :i"), {'i': _pdn(phien, h).id})
    phien.commit()
    assert may_khach.get(xac_thuc.TUYEN_XOAY, headers=web).headers.get('x-banin-phien-moi')
    assert 'x-banin-phien-moi' not in may_khach.get(xac_thuc.TUYEN_XOAY, headers=app).headers
