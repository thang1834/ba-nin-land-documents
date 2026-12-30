"""Trang Quản trị → Hạn lưu qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/quan_tri_xoa.rs) đúng như máy chủ Python
(routers/quan_tri_xoa.py, trung_tam/xoa_ho_so.py): Xóa ảnh hồ sơ đã bàn giao quá 12 tháng (xem trước + xóa thật, có / không Drive giữ
bản gốc) và phần xem trước của Xóa theo hồ sơ; phần xóa thật của Xóa theo hồ sơ nhường Python.

Cách so như test_cua_rust_luu_ho_so.py: mỗi ca gieo lại CSDL (bộ đếm id về 1) + kho tệp (tệp, dấu "đã lên Drive"), gọi thẳng Python rồi
qua cửa, so mã, header, thân từng byte (trừ giờ), ảnh chụp mọi bảng (nhật ký, lịch sử, sự kiện) và kho tệp trên đĩa — bản Python bỏ tệp
sau khi trả lời (BackgroundTasks) nên chờ kho đứng yên rồi mới chụp. Hai cấu hình: có token Drive (tệp giả — không bản nào gọi Drive) và
không. Ca bản Rust nhường có bên = 'python'. Dữ liệu giả, không PII. Bỏ qua khi chưa dựng nhị phân banin-may-chu."""

import hashlib
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import tiep_nhan as TN
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import GIO, _anh, _bo_dem, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_

pytestmark = pytest.mark.nhieu_ket_noi

TUYEN = {('POST', '/api/v1/quan-tri/dia-ban/{id}/xoa-ho-so'), ('POST', '/api/v1/quan-tri/dia-ban/{id}/xoa-anh-ban-giao')}
BG = '/api/v1/quan-tri/dia-ban/{db0}/xoa-anh-ban-giao'
HS = '/api/v1/quan-tri/dia-ban/{db0}/xoa-ho-so'
CU = datetime.now(timezone.utc) - timedelta(days=500)


class May:
    pass


def _cum(m, cau_hinh, them=None):
    cong = m.cum.cong(cau_hinh)
    bien = {**http_that.bien_may_chu(cau_hinh, m.tm), 'BANIN_CUA_TAT': 'rust ghi *', **(them or {})}
    cua = Cua(cong, bien, m.tm / f'cua_{len(m.ds_cua)}.log')
    m.ds_cua.append(cua)
    py = httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=so_cua.CUNG_HOST, timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    rs = httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    m.kh += [py, rs]
    return py, rs


@pytest.fixture(scope='module')
def may_x(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_quan_tri_xoa')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.kho.mkdir()
    token = tm / 'token_gia.json'
    token.write_text('{}', encoding='utf-8')              # chỉ để "có Drive": không bản nào gọi Drive ở hai tuyến này
    m.cum, m.ds_cua, m.kh = http_that.CumMayChu(tm), [], []
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        ch = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho), drive_token=str(token))
        m.cap = {'drive': _cum(m, ch), 'kd': _cum(m, Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho)))}
        m.rs_nen = _cum(m, ch, {'TRUNG_TAM_NEN_HANG_VIEC': '1'})[1]
        yield m
    finally:
        for k in m.kh:
            k.close()
        for c in m.ds_cua:
            c.dong()
        m.cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _khoa(ma):
    return TN.error()[0].dossier_code_key(ma)


def _gieo_xoa(m, sua=None):
    """_gieo + bốn hồ sơ ở địa bàn db0 có mặt ở mọi bảng lệnh đụng tới: AB 10000001 (bàn giao 400 ngày trước, mọi tệp đã lên Drive, có
    tệp bổ sung SAU bàn giao, tệp CCCD địa bàn khác cũng tải lên, dòng sổ riêng + dòng sổ ghi chung mã khác, đơn đã tự điền Thông tin chủ
    + đơn đang mở), AB 10000002 (bàn giao cũ, một tệp chưa lên Drive), AB 10000003 (bàn giao 30 ngày), AB 10000004 (bàn giao cũ, có việc
    OCR chờ). Kho tệp dựng lại trên đĩa."""
    for f in sorted(m.kho.rglob('*'), reverse=True):
        f.unlink() if f.is_file() else f.rmdir()
    c = _gieo(m)
    with sessionmaker_(m) as p:
        db0, db1, nv = c['db0'], c['db1'], c['id_nv']

        def them(x):
            p.add(x)
            p.flush()
            return x
        po = them(M.OcrSession(dia_ban_id=db0, ma='ocr_alpha'))

        def tep(ma, nd, dau=True, cu=True):
            b = f'{ma} {nd}'.encode()
            s = hashlib.sha256(b).hexdigest()
            t = them(M.FileRecord(sha256=s, co=len(b), **({'tao_luc': CU} if cu else {})))
            (f := m.kho / s[:2] / s[2:4] / s).parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b)
            if dau:
                (d := m.kho / '.drive' / s[:2] / s[2:4] / s).parent.mkdir(parents=True, exist_ok=True)
                d.write_text('id-drive', encoding='ascii')
            return t.id

        for i, (ma, ten, ngay_bg) in enumerate((('AB 10000001', 'Nguyễn Văn Một', 400), ('AB 10000002', 'Trần Thị Hai', 400),
                                                 ('AB 10000003', 'Lê Văn Ba', 30), ('AB 10000004', 'Phạm Thị Bốn', 400)), 1):
            k = _khoa(ma)
            h = them(M.IntakeDossier(dia_ban_id=db0, ngay=date(2025, 1, i), thon='Alpha', ma=ma, khoa_ma=k, trang_thai='da_chuyen',
                              chuyen={'luc': '2025-01-0%dT08:00:00+07:00' % i, 'tep': [{'ten': f'{ma} - GCN.pdf', 'sha256': 'x' * 64}]}))
            p.add(M.IntakePage(ho_so_id=h.id, loai='GCN', stt=1, tep_id=tep(ma, 'trang', dau=i != 2), rong=10, cao=10))
            hs = them(M.Dossier(phien_ocr_id=po.id, ma=ma, ket_qua={'trang': []}))
            p.add(M.DossierFile(ho_so_id=hs.id, ten=f'{ma} - GCN.pdf', tep_id=tep(ma, 'pdf')))
            dong = them(M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{ma}#1', ma_ho_so=ma, trang_thai='Chưa kiểm',
                                     ghi_chu='', gia_tri={'C': ma, 'H': ten, 'V': '12', 'W': str(30 + i)}, may={}))
            nhat_ky.write(p, None, 'sua', 'ra_soat_dong', dong.id, before={'H': 'cũ'}, after={'H': ten}, locality_id=db0)
            p.add(M.ScannedDossier(dia_ban_id=db0, loai='gcn', don_vi='Alpha', duong=f'{ma}/{ma} - GCN.pdf', tep_id=tep(ma, 'quet')))
            p.add(M.LocalityFile(dia_ban_id=db0, duong=f'dau_vao/ho_so_quet/Alpha/{ma}/{ma} - GT.pdf', tep_id=tep(ma, 'cay')))
            cccd = tep(ma, 'cccd')
            p.add(M.UploadedFile(dia_ban_id=db0, tep_id=cccd))
            goc = tep(ma, 'anh goc')
            dm = them(M.OpenForm(dia_ban_id=db0, nguoi_dung_id=nv, anh={'truoc': {'tep_id': goc, 'sha256': 'y' * 64, 'luc': 'x'}},
                              ket_qua={'cccd': {'so': '0010990000%02d' % i, 'ho_ten': ten}}))
            p.add(M.RegistrationForm(dia_ban_id=db0, ma_khach=f'k-{ma}', ma=ma, khoa_ma=k, thon='Alpha', ho_ten=ten, ngay_luu=date(2025, 1, i),
                            nguon='may_tinh', form={'than': {'mau': '', 'don_id': str(dm.id), 'du_lieu': {'ho_ten': ten, 'to': '12',
                                                                                                         'thua': str(30 + i)}}},
                            tep_cccd_id=cccd, dien_chu={'ten': ten, 'thua': {f'12_{30 + i}': ''}}))
            p.add(M.OwnerAssignmentEdit(dia_ban_id=db0, ma_to_thua=f'12_{30 + i}', gia_tri={'Thông tin chủ': ten}, nguoi_dung_id=nv))
            p.add(M.ParcelTracking(dia_ban_id=db0, tab='THEO DÕI', ma_to_thua=f'12_{30 + i}', thu_tu=i,
                                gia_tri={'Hồ sơ GCN/GT': ma, 'Chủ sử dụng xác minh': ten}, khoa_tim=f'12_{30 + i} {ma} {ten}'.lower(),
                                da_nop_gcn=True, da_nop_don=False))
            p.add(M.DoneRow(dia_ban_id=db0, dong=i, ma=ma, khoa_ma=k, to_thua=f'12_{30 + i}', chu=ten, dia_chi='Alpha'))
            p.add(M.Handover(dia_ban_id=db0, bao_cao='dot/x/bao_cao/a.xlsx', ma_ho_so=ma, khoa_ma=k, ngay=datetime.now(timezone(timedelta(hours=7))).date(),
                            tao_luc=datetime.now(timezone.utc) - timedelta(days=ngay_bg)))
            c[f'cccd{i}'] = cccd
            if i == 1:
                p.add(M.DossierFile(ho_so_id=hs.id, ten=f'{ma} - GCN bổ sung.pdf', tep_id=tep(ma, 'bo sung', cu=False)))
                p.add(M.UploadedFile(dia_ban_id=db1, tep_id=cccd))           # địa bàn khác cũng tải lên tệp CCCD này: giữ
                p.add(M.ParcelTracking(dia_ban_id=db0, tab='THEO DÕI', ma_to_thua='12_99', thu_tu=9,
                                    gia_tri={'Hồ sơ GCN/GT': f'{ma}; XY 9', 'Chủ sử dụng xác minh': 'Khác'},
                                    khoa_tim=f'12_99 {ma} xy 9'.lower(), da_nop_gcn=True, da_nop_don=False))
        p.add(M.Job(dia_ban_id=db0, loai='ocr', trang_thai='cho', tham_so={'ho_so': [{'id': 1, 'ma': 'ab 10000004', 'tep': []}]}))
        p.add(M.Job(dia_ban_id=db0, loai='ocr', trang_thai='xong', tham_so={'don_vi': 'Alpha'}))
        p.flush()
        if sua:
            sua(p, c)
        p.commit()
    return c


def _ocr_ca_don_vi(p, c):
    """Việc OCR cả đơn vị đang chạy: chặn mọi mã (409 ở xem trước; xóa ảnh bàn giao bỏ qua mọi hồ sơ có tệp)."""
    p.add(M.Job(dia_ban_id=c['db0'], loai='ocr', trang_thai='dang_lam', tham_so={'don_vi': 'Alpha'}))


# (tên, người gọi, cấu hình, đường dẫn, thân, đổi thêm khi gieo, mã mong, bên trả lời)
CA = [
    ('bg_xem', 'admin', 'drive', BG, {}, None, 200, 'rust'),
    ('bg_xoa', 'admin', 'drive', BG, {'thu': False}, None, 200, 'rust'),
    ('bg_xem_ocr_ca_don_vi', 'admin', 'drive', BG, {'thu': True}, _ocr_ca_don_vi, 200, 'rust'),
    ('bg_xoa_ocr_ca_don_vi', 'admin', 'drive', BG, {'thu': False}, _ocr_ca_don_vi, 200, 'rust'),
    ('bg_xem_khong_drive', 'admin', 'kd', BG, {}, None, 200, 'rust'),
    ('bg_xoa_khong_drive', 'admin', 'kd', BG, {'thu': False}, None, 200, 'rust'),
    ('bg_dia_ban_trong', 'admin', 'drive', '/api/v1/quan-tri/dia-ban/{db1}/xoa-anh-ban-giao', {'thu': False}, None, 200, 'rust'),
    ('bg_nhan_vien', 'nv', 'drive', BG, {}, None, 403, 'rust'),
    ('bg_khong_dia_ban', 'admin', 'drive', '/api/v1/quan-tri/dia-ban/999999/xoa-anh-ban-giao', {}, None, 404, 'rust'),
    ('bg_thu_null', 'admin', 'drive', BG, {'thu': None}, None, 422, 'rust'),
    ('bg_thu_chu', 'admin', 'drive', BG, {'thu': 'false'}, None, None, 'python'),
    ('hs_xem', 'admin', 'drive', HS, {'ma': ' AB 10000001 ', 'ly_do': 'Dân yêu cầu'}, None, 200, 'rust'),
    ('hs_xem_ma_khac', 'admin', 'drive', HS, {'ma': 'ab 10000003', 'ly_do': 'xem trước', 'thu': True}, None, 200, 'rust'),
    ('hs_xem_khong_co', 'admin', 'drive', HS, {'ma': 'ZZ 1', 'ly_do': 'xem trước'}, None, 200, 'rust'),
    ('hs_dang_ocr', 'admin', 'drive', HS, {'ma': 'AB 10000004', 'ly_do': 'xem trước'}, None, 409, 'rust'),
    ('hs_ocr_ca_don_vi', 'admin', 'drive', HS, {'ma': 'AB 10000001', 'ly_do': 'xem trước'}, _ocr_ca_don_vi, 409, 'rust'),
    ('hs_ma_rong', 'admin', 'drive', HS, {'ma': '***', 'ly_do': 'nhập nhầm'}, None, 422, 'rust'),
    ('hs_ly_do_ngan', 'admin', 'drive', HS, {'ma': 'AB 10000001', 'ly_do': 'a'}, None, 422, 'rust'),
    ('hs_thieu_than', 'admin', 'drive', HS, {}, None, 422, 'rust'),
    ('hs_nhan_vien', 'nv', 'drive', HS, {'ma': 'AB 10000001', 'ly_do': 'xem trước'}, None, 403, 'rust'),
    ('hs_khong_dia_ban', 'admin', 'drive', '/api/v1/quan-tri/dia-ban/999999/xoa-ho-so', {'ma': 'AB 1', 'ly_do': 'abc'}, None, 404, 'rust'),
    # nhường Python: xóa thật của Xóa theo hồ sơ, mã không có khúc chữ-số ASCII
    ('hs_xoa_that', 'admin', 'drive', HS, {'ma': 'AB 10000001', 'ly_do': 'Dân yêu cầu', 'thu': False}, None, 200, 'python'),
    ('hs_ma_khong_khuc', 'admin', 'drive', HS, {'ma': 'Đ', 'ly_do': 'xem trước'}, None, None, 'python'),
]


def _thay(v, c):
    if isinstance(v, str):
        return v.format(**c) if '{' in v else v
    if isinstance(v, dict):
        return {k: _thay(x, c) for k, x in v.items()}
    return v


def _kho(m, han=10):
    """Kho tệp trên đĩa khi đã đứng yên (bản Python bỏ tệp sau khi trả lời): hai lần chụp cách 0,3 giây trùng nhau."""
    def chup():
        return {f.relative_to(m.kho).as_posix(): f.read_bytes() for f in sorted(m.kho.rglob('*')) if f.is_file()}
    truoc, het = chup(), time.monotonic() + han
    while time.monotonic() < het:
        time.sleep(0.3)
        sau = chup()
        if sau == truoc:
            return sau
        truoc = sau
    return truoc


def _chay(m, kh, ai, duong, than, sua):
    c = _gieo_xoa(m, sua)
    r = kh.post(duong.format(**c), headers=c['h'][ai], json=_thay(than, c))
    return r, _anh(m), _kho(m)


@pytest.mark.parametrize('ten, ai, cap, duong, than, sua, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_x, ten, ai, cap, duong, than, sua, ma, ben):
    py, rs = may_x.cap[cap]
    a, anh_a, kho_a = _chay(may_x, py, ai, duong, than, sua)
    b, anh_b, kho_b = _chay(may_x, rs, ai, duong, than, sua)
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:600], b.text[:600])     # từng byte, trừ các giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert kho_a == kho_b, sorted(set(kho_a) ^ set(kho_b))


def test_xoa_anh_ban_giao_qua_cua_dung_nghiep_vu(may_x):
    """Qua cửa: chỉ AB 10000001 bị xóa ảnh (AB 10000002 có tệp chưa lên Drive, AB 10000004 đang OCR, AB 10000003 chưa quá 12 tháng); tệp
    bổ sung sau bàn giao và tệp CCCD địa bàn khác cũng tải lên giữ; hàng giữ; một dòng nhật ký."""
    from sqlalchemy import select
    m = may_x
    c = _gieo_xoa(m)
    r = m.cap['drive'][1].post(BG.format(**c), headers=c['h']['admin'], json={'thu': False})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    j = r.json()
    assert (j['ho_so'], j['bo_qua']) == (1, {'chua_len_drive': 1, 'dang_ocr': 1}) and j['tep_xoa'] == 5, j
    with sessionmaker_(m) as p:
        assert p.get(M.FileRecord, c['cccd1']) is not None                                     # địa bàn khác còn dùng
        assert p.execute(select(M.DossierFile.ten).join(M.Dossier).where(M.Dossier.ma == 'AB 10000001')).scalars().all() == [
            'AB 10000001 - GCN bổ sung.pdf']
        assert p.execute(select(M.ReviewRow.gia_tri).where(M.ReviewRow.ma_ho_so == 'AB 10000001')).scalar_one()['H'] == 'Nguyễn Văn Một'
        nk = p.execute(select(M.AuditLog.sau).where(M.AuditLog.hanh_dong == 'xoa_anh_ban_giao')).scalar_one()
        assert (nk['ma'], nk['thang']) == (['AB 10000001'], 12)


def test_nen_hang_viec_thi_nhuong(may_x):
    """TRUNG_TAM_NEN_HANG_VIEC=1 (bản Python xếp việc delete_image thay vì xóa tệp sau commit): xóa thật nhường Python; xem trước vẫn Rust."""
    m = may_x
    c = _gieo_xoa(m)
    r = m.rs_nen.post(BG.format(**c), headers=c['h']['admin'], json={})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    r = m.rs_nen.post(BG.format(**c), headers=c['h']['admin'], json={'thu': False})
    assert r.status_code == 200 and r.headers.get('x-banin-cua', 'python') == 'python', r.text[:300]


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {('POST', re.sub(r'\{db\d\}|\d{6}', '{id}', d)) for _, _, _, d, _, _, ma, ben in CA if ben == 'rust' and ma and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
