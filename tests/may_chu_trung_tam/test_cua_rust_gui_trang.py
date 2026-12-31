"""Gửi trang Tiếp nhận bản Rust (rust/crates/may_chu/src/tuyen_ghi/tiep_nhan_trang.rs — GĐ C1b của *Đẩy xử lý ảnh sang máy thợ*,
docs/ke-hoach-rust.md GĐ5). Bản Rust CỐ Ý khác bản Python (giữ byte gốc, chỉ bóc siêu dữ liệu, hướng EXIF thành `xoay`, không tự dò góc
GCN; xếp thêm việc `anh_trang` cho máy thợ) nên không so từng byte:

- chuỗi trang GCN chạy hai lần (thẳng Python / qua cửa) rồi so trả lời và các bảng theo CẤU TRÚC — mọi thứ trừ tệp (sha256, cỡ), các bảng
  việc / sự kiện / lịch sử (bản Rust có thêm việc); ảnh không EXIF, cạnh < 2.500 px để rộng / cao, lời nhắc mờ / tối hai bên như nhau;
- test riêng phía bản Rust: EXIF GPS bị bóc khỏi tệp trong kho (điểm ảnh còn nguyên), EXIF xoay → `xoay`, PNG, việc `anh_trang` / `do_gt`
  / `doc_bia` được xếp, các ca nhường Python.

Câu lỗi HEIC / quá 60 triệu điểm ảnh nằm trong chuỗi so (trả lời phải trùng). Bỏ qua khi chưa dựng nhị phân banin-may-chu hay chế độ HTTP
thật."""

import hashlib
import io
import random
from pathlib import Path

import httpx
import pytest
from PIL import Image
from sqlalchemy import text

from trung_tam import tiep_nhan as TN

from . import so_cua
from .test_cua_rust import Cua
from .test_cua_rust_ghi import _anh, _dien, _so_anh, _so_tra_loi
from .test_cua_rust_tiep_nhan import _gieo_tn, _kho, may  # noqa: F401 — may: fixture

pytestmark = pytest.mark.nhieu_ket_noi

TUYEN = {('POST', '/api/v1/tiep-nhan/{id}/trang')}         # test_cua_rust_ghi.py: tuyến này phủ ở file này
GOC = Path(__file__).resolve().parents[2]


def _nhieu(w, h, thap, cao, hat=1):
    r = random.Random(hat)
    return Image.frombytes('RGB', (w, h), bytes(r.randrange(thap, cao) for _ in range(w * h * 3)))


def _luu(im, dang='JPEG', **kw):
    b = io.BytesIO()
    im.save(b, dang, **kw)
    return b.getvalue()


TOT = _luu(_nhieu(600, 450, 140, 255), quality=95)               # GCN: ít điểm ảnh (cả hai bản)
TOT2 = _luu(_nhieu(640, 480, 150, 255, 2), quality=95)
TOI = _luu(_nhieu(500, 400, 20, 60, 3), quality=95)              # ảnh tối
MO = _luu(Image.new('RGB', (520, 390), (200, 200, 200)))         # ảnh mờ (không có nét)
PNG = _luu(_nhieu(300, 200, 150, 255, 4), 'PNG')
HEIC = b'\0\0\0\x18ftypheic\0\0\0\0mif1heic' + b'\0' * 200
GIF = _luu(Image.new('P', (5, 5)), 'GIF')


def _jpeg_qua_lon():
    """JPEG khai 10.000 × 7.000 điểm (70 triệu — dữ liệu nén giả): cả hai bản từ chối khi mới đọc phần đầu tệp."""
    def doan(ma, du):
        return bytes([0xff, ma]) + (len(du) + 2).to_bytes(2, 'big') + du
    return (b'\xff\xd8' + doan(0xe0, b'JFIF\0\x01\x01\0\0\x01\0\x01\0\0') + doan(0xdb, bytes(65))
            + doan(0xc0, bytes([8]) + (7000).to_bytes(2, 'big') + (10000).to_bytes(2, 'big') + bytes([3, 1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0]))
            + doan(0xda, bytes([1, 1, 0, 0, 0x3f, 0])) + b'\x01\x02\xff\xd9')


QUA_LON = _jpeg_qua_lon()
HS = '/api/v1/tiep-nhan'


def G(ten, ai, ho_so, anh, mong='rust', loai='GCN', luu=None, **du):
    return {'ten': ten, 'ai': ai, 'ho_so': ho_so, 'anh': anh, 'mong': mong, 'loai': loai, 'luu': luu, 'du': du}


# (tên, người, hồ sơ, ảnh, ai trả lời, …trường form) — hồ sơ / trang gieo: test_cua_rust_tiep_nhan._gieo_tn
CHUOI = [
    G('moi', 'nv', 'h7', TOT, op='op-moi-0001', luu='t_moi'),               # trang đầu: bìa đổi (bản Rust xếp doc_bia)
    G('gui_lai', 'nv', 'h7', TOT, op='op-moi-0001'),                        # cùng op: trả trang cũ, không thêm
    G('them_2', 'nv', 'h7', TOT2, op='op-moi-0002', luu='t_2'),
    G('toi', 'nv', 'h7', TOI),
    G('mo', 'nv', 'h7', MO, may_tinh='true'),
    G('png', 'nv', 'h7', PNG, op='op-png-00001'),
    G('cho_chuyen_ve_dang_chup', 'nv', 'h2', TOT),                          # điện thoại thêm trang hồ sơ Hoàn tất: về Đang chụp
    G('thay_cung_loai', 'nv', 'h1', TOT2, thay='{h1_t1}', may_tinh='true'),
    G('thay_khac_loai', 'nv', 'h1', TOI, thay='{h1_t2}', may_tinh='true'),  # GT 1 bị bỏ, GCN mới cuối nhóm
    G('thay_trang_ho_so_khac', 'nv', 'h1', MO, thay='{h2_t0}'),             # trang của hồ sơ khác: như không thay
    G('thay_bia_rapidocr', 'nv', 'h13', TOT, thay='{h13_t0}', op='op-bia-0001'),     # bìa đổi, mã máy chủ đọc → cần kiểm
    G('huy', 'nv', 'h4', TOT),
    G('huy_may_tinh', 'nv', 'h4', TOT, may_tinh='true'),
    G('heic', 'nv', 'h7', HEIC),
    G('qua_lon', 'nv', 'h7', QUA_LON),
    G('heic_ho_so_huy', 'nv', 'h4', HEIC),                                  # hồ sơ hủy trước, ảnh sau (thứ tự bản Python)
    G('chi_xem', 'xem', 'h7', TOT),
    G('khong_quyen', 'nv2', 'h7', TOT),
    G('khong_co', 'nv', 999999, TOT),
    G('da_chuyen', 'nv', 'h3', TOT, 'python'),                              # bản Python tự Thu hồi
    G('gif', 'nv', 'h7', GIF, 'python'),                                    # câu lỗi nêu định dạng Pillow nhận ra
    G('loai_sai', 'nv', 'h7', TOT, 'python', loai='ABC'),                   # FastAPI 422
    G('op_ngan', 'nv', 'h7', TOT, 'python', op='ngan'),
]
XOA = ('xoa_roi_gui_lai', 'nv', 'h7')       # xóa trang `t_moi` rồi gửi lại op của nó: trả bản dựng lại từ tn_lich_su
BO = ('gio', 'dang_nhan')
BANG_KHAC = {'tep', 'viec', 'viec_tep', 'su_kien', 'tn_lich_su'}       # tệp khác byte; việc bản Rust xếp thêm


def _gui(kh, c, g):
    du = {k: _dien(v, c) for k, v in g['du'].items()}
    ho_so = c[g['ho_so']] if isinstance(g['ho_so'], str) else g['ho_so']
    return kh.post(f'{HS}/{ho_so}/trang', headers=c['h'][g['ai']], data={'loai': g['loai'], **du},
                   files={'anh': ('a.jpg', g['anh'], 'image/jpeg')})


def _chay(m, kh):
    c = _gieo_tn(m)
    ra = []
    for g in CHUOI:
        r = _gui(kh, c, g)
        if g['luu']:
            assert r.status_code == 200, (g['ten'], r.text[:300])
            c[g['luu']] = r.json()['trang']['id']
        ra.append(r)
    ra.append(kh.delete(f'{HS}/{c["h7"]}/trang/{c["t_moi"]}', headers=c['h']['nv']))
    ra.append(_gui(kh, c, G(*XOA, TOT, op='op-moi-0001')))
    return c, ra, _anh(m)


@pytest.fixture(scope='module')
def cua_nen(may):  # noqa: F811
    """Cửa thứ hai có TRUNG_TAM_NEN_HANG_VIEC=1 (trang GT: bản Rust xếp do_gt thay vì nhường)."""
    c = Cua(may.cong_py, {**may.bien, 'BANIN_CUA_TAT': 'rust ghi *', 'TRUNG_TAM_NEN_HANG_VIEC': '1'}, may.tm / 'cua_nen.log')
    may.ds_cua.append(c)
    with httpx.Client(base_url=c.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
        yield kh


def _viec(m):
    with m.engine.connect() as kn:
        return [dict(r._mapping) for r in kn.execute(text('SELECT id, loai, khoa_trung, tham_so, nguoi_tao_id, trang_thai FROM viec '
                                                          "WHERE loai IN ('anh_trang', 'do_gt', 'doc_bia') ORDER BY id"))]


def _tep_cua(m, trang_id):
    with m.engine.connect() as kn:
        sha = kn.execute(text('SELECT f.sha256 FROM tn_trang t JOIN tep f ON f.id = t.tep_id WHERE t.id = :t'), {'t': trang_id}).scalar_one()
    return sha, (m.kho / sha[:2] / sha[2:4] / sha).read_bytes()


def test_chuoi_trang_gcn_trung_ban_python_theo_cau_truc(may):  # noqa: F811
    _, ra_py, anh_py = _chay(may, may.py)
    c, ra_rs, anh_rs = _chay(may, may.rs)
    ten = [g['ten'] for g in CHUOI] + ['xoa_trang', XOA[0]]
    mong = [g['mong'] for g in CHUOI] + ['python', 'rust']        # xóa bìa: tuyến xóa trang nhường Python (đọc lại mã bìa)
    lech = [f'{t}: {", ".join(kq[:6])} — {a.text[:200]} / {b.text[:200]}' for t, a, b in zip(ten, ra_py, ra_rs)
            if (kq := _so_tra_loi(a, b, BO))]
    lech += [f'{t}: {r.headers.get("x-banin-cua", "python")} trả lời, mong {m}' for t, r, m in zip(ten, ra_rs, mong)
             if r.headers.get('x-banin-cua', 'python') != m]
    assert not lech, '\n'.join(lech)
    ma = dict(zip(ten, (r.status_code for r in ra_rs)))
    assert {k: ma[k] for k in ('moi', 'heic', 'qua_lon', 'huy', 'huy_may_tinh', 'heic_ho_so_huy', 'chi_xem', 'khong_co', 'gif')} == {
        'moi': 200, 'heic': 422, 'qua_lon': 422, 'huy': 409, 'huy_may_tinh': 409, 'heic_ho_so_huy': 409, 'chi_xem': 403, 'khong_co': 404,
        'gif': 422}, ma
    kq = dict(zip(ten, ra_rs))
    assert kq['gui_lai'].json()['da_co'] and kq['gui_lai'].json()['trang'] == kq['moi'].json()['trang']
    assert kq[XOA[0]].json()['da_co'] and kq[XOA[0]].json()['trang']['id'] == c['t_moi']
    assert kq['toi'].json()['trang']['canh_bao'] == ['ít điểm ảnh, đưa máy lại gần', 'ảnh tối']
    assert kq['mo'].json()['trang']['canh_bao'] == ['ít điểm ảnh, đưa máy lại gần', 'ảnh mờ'] and 'ho_so' in kq['mo'].json()
    assert kq['qua_lon'].json()['loi'].startswith('Ảnh quá nhiều điểm ảnh (tối đa 60 triệu điểm)')
    # trang hồ sơ đã chuyển do bản Python nhận ở cả hai lượt: lượt qua cửa, ảnh chuẩn hóa của nó khác byte gốc bản Rust đã cất → dòng
    # `tep` mới, id khác
    py_nhan = str(kq['da_chuyen'].json()['trang']['id'])
    for a in (anh_py, anh_rs):
        a['tn_trang'] = [{**d, 'tep_id': 'BỎ'} if d['id'] == py_nhan else d for d in a['tn_trang']]
    assert not (lech := _so_anh({k: v for k, v in anh_py.items() if k not in BANG_KHAC},
                                {k: v for k, v in anh_rs.items() if k not in BANG_KHAC})), '\n'.join(lech[:30])
    # bản Rust: mỗi trang mới một việc image_page (ảnh trong kho), bìa đổi của hồ sơ chưa có mã người đặt → doc_bia
    viec = _viec(may)
    anh = [v for v in viec if v['loai'] == 'anh_trang']
    moi = [r.json()['trang']['id'] for t, r in zip(ten, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code == 200
           and not r.json()['da_co']]
    assert [v['tham_so']['trang_id'] for v in anh] == moi and len(moi) == 10, (anh, moi)
    for v in anh:
        assert v['khoa_trung'] == f'anh_trang:{v["tham_so"]["trang_id"]}' and v['nguoi_tao_id'] is None and v['trang_thai'] == 'cho'
        sha = v['tham_so']['tep'][0]
        assert hashlib.sha256((may.kho / sha[:2] / sha[2:4] / sha).read_bytes()).hexdigest() == sha
        assert v['tham_so']['trang_id'] == c['t_moi'] or sha == _tep_cua(may, v['tham_so']['trang_id'])[0]
    # h1: thay trang không phải bìa — bìa giữ nguyên, không đọc lại
    assert {v['khoa_trung'] for v in viec if v['loai'] == 'doc_bia'} == {f'doc_bia:{c["h7"]}', f'doc_bia:{c["h13"]}'}
    assert not [v for v in viec if v['loai'] == 'do_gt']
    # tệp trong kho: byte gốc (đã bóc siêu dữ liệu) — PNG giữ nguyên vì không có khúc nào phải bỏ
    assert _tep_cua(may, kq['png'].json()['trang']['id'])[1] == PNG
    assert _tep_cua(may, kq['them_2'].json()['trang']['id'])[1] == TOT2
    with may.engine.connect() as kn:
        nk = kn.execute(text("SELECT sau FROM nhat_ky WHERE hanh_dong = 'them_trang' ORDER BY id")).scalars().all()
    assert {'trang', 'loai', 'stt', 'thay'} <= set(nk[0]) and all('goc_tu_do' not in x for x in nk)


def _exif(huong, gps=True):
    ex = Image.Exif()
    ex[0x0112] = huong
    ex[0x010F] = 'Hang May Anh'
    if gps:
        ex[0x8825] = {1: 'N', 2: (21.0, 1.0, 42.0), 3: 'E', 4: (105.0, 51.0, 13.0)}
    return ex


@pytest.mark.parametrize('huong, xoay', [(1, 0), (3, 180), (6, 90), (8, 270)])
def test_exif_gps_bi_boc_huong_thanh_xoay(may, cua_nen, huong, xoay):  # noqa: F811
    c = _gieo_tn(may)
    im = _nhieu(400, 300, 140, 255, 9)
    goc = _luu(im, quality=95, exif=_exif(huong).tobytes())
    assert Image.open(io.BytesIO(goc)).getexif().get_ifd(0x8825)            # ảnh gửi có GPS
    r = _gui(cua_nen, c, G('exif', 'nv', 'h7', goc, may_tinh='true'))
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text
    t = r.json()['trang']
    assert (t['rong'], t['cao'], t['xoay'], t['goc']) == (400, 300, xoay, None)        # cỡ ảnh gốc, điểm ảnh không xoay
    assert [x for x in r.json()['ho_so']['trang'] if x['id'] == t['id']][0]['xoay'] == xoay
    sha, luu = _tep_cua(may, t['id'])
    assert sha == hashlib.sha256(luu).hexdigest() and luu != goc
    for chu in (b'Exif', b'Hang May Anh'):
        assert chu in goc and chu not in luu, chu
    da = Image.open(io.BytesIO(luu))
    assert not da.getexif() and da.size == (400, 300)
    assert da.tobytes() == Image.open(io.BytesIO(goc)).tobytes()        # cùng dữ liệu nén: điểm ảnh như ảnh gốc (chưa xoay)


def test_jpeg_mpf_va_duoi_sau_eoi_bi_bo(may, cua_nen):  # noqa: F811
    """Ảnh điện thoại kèm ảnh phụ sau EOI (MPF / đuôi của hãng — ảnh phụ mang EXIF riêng): kho chỉ giữ ảnh chính."""
    c = _gieo_tn(may)
    chinh = _luu(_nhieu(300, 200, 140, 255, 5), quality=95, exif=_exif(1).tobytes())
    phu = _luu(_nhieu(30, 20, 0, 255, 6), exif=_exif(6).tobytes())
    r = _gui(cua_nen, c, G('mpf', 'nv', 'h7', chinh + phu))
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text
    _, luu = _tep_cua(may, r.json()['trang']['id'])
    assert b'Exif' not in luu and luu.endswith(b'\xff\xd9') and len(luu) < len(chinh)
    assert Image.open(io.BytesIO(luu)).size == (300, 200)


def test_png_bo_exif_va_chu(may, cua_nen):  # noqa: F811
    from PIL import PngImagePlugin
    c = _gieo_tn(may)
    tt = PngImagePlugin.PngInfo()
    tt.add_text('Comment', 'GPS 21.0285 105.8542')
    goc = _luu(_nhieu(300, 200, 140, 255, 7), 'PNG', pnginfo=tt, exif=_exif(8))
    r = _gui(cua_nen, c, G('png', 'nv', 'h7', goc))
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text
    assert (r.json()['trang']['xoay'], r.json()['trang']['rong']) == (270, 300)
    _, luu = _tep_cua(may, r.json()['trang']['id'])
    assert b'GPS' not in luu and b'eXIf' not in luu and b'tEXt' not in luu
    assert Image.open(io.BytesIO(luu)).tobytes() == Image.open(io.BytesIO(goc)).tobytes()


def test_trang_gt_xep_do_gt_va_anh_trang(may, cua_nen):  # noqa: F811
    c = _gieo_tn(may)
    r = _gui(cua_nen, c, G('gt', 'nv', 'h7', TOT, loai='GT', op='op-gt-00001'))
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text
    tid = r.json()['trang']['id']
    assert r.json()['trang']['canh_bao'] == ['ít điểm ảnh, đưa máy lại gần']        # GT 600 × 450: 0,27 triệu điểm < 0,5
    viec = _viec(may)
    assert [(v['loai'], v['khoa_trung'], v['tham_so']) for v in viec] == [
        ('do_gt', f'do_gt:{tid}', {'ho_so_id': c['h7'], 'trang_id': tid}),
        ('anh_trang', f'anh_trang:{tid}', {'ho_so_id': c['h7'], 'trang_id': tid, 'tep': [_tep_cua(may, tid)[0]]})]
    # gửi lại cùng op: không xếp thêm
    r2 = _gui(cua_nen, c, G('gt', 'nv', 'h7', TOT, loai='GT', op='op-gt-00001'))
    assert r2.json()['da_co'] and len(_viec(may)) == 2
    # chưa bật TRUNG_TAM_NEN_HANG_VIEC: bản Python dò thẻ bằng BackgroundTasks → nhường
    r3 = may.rs.post(f'{HS}/{c["h7"]}/trang', headers=c['h']['nv'], data={'loai': 'GT', 'op': 'op-gt-00001'},
                     files={'anh': ('a.jpg', TOT, 'image/jpeg')})
    assert r3.status_code == 200 and r3.headers.get('x-banin-cua', 'python') == 'python' and r3.json()['da_co']


@pytest.mark.parametrize('huong', [2, 4, 5, 7])
def test_exif_lat_guong_nhuong_python(may, cua_nen, huong):  # noqa: F811
    c = _gieo_tn(may)
    goc = _luu(_nhieu(64, 48, 140, 255), exif=_exif(huong, gps=False).tobytes())
    r = _gui(cua_nen, c, G('lat', 'nv', 'h7', goc))
    assert r.status_code == 200 and r.headers.get('x-banin-cua', 'python') == 'python', r.text
    assert (r.json()['trang']['xoay'], r.json()['trang']['rong']) == (0, 64 if huong in (2, 4) else 48)


def test_hang_so_khop_ban_python():
    chu = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/tiep_nhan_trang.rs').read_text('utf-8')
    _, _, anh, _, _ = TN.error()
    import config
    assert f'DIEM_ANH_TOI_DA: u64 = {config.SERVER_IMAGE_SCORE_MAX:_};' in chu
    assert f'const NGUONG_NET: f64 = {float(anh.THRESHOLD_NET)};' in chu and f'const NGUONG_TOI: f64 = {float(anh.THRESHOLD_TO)};' in chu
    assert f'const DIEM_ANH_IT: [(&str, f64); 2] = [("GCN", {anh.POINT_IMAGE_IT["GCN"]}), ("GT", {anh.POINT_IMAGE_IT["GT"]})];' in chu
    assert f'MUC_SO_MAC_DINH: [&str; 1] = ["{TN.NUMBER_LEVEL_DEFAULT[0]}"];' in chu and len(TN.NUMBER_LEVEL_DEFAULT) == 1
    assert (TN.JOB_KIND_IMAGE, TN.JOB_KIND_GT, TN.JOB_KIND_COVER) == ('anh_trang', 'do_gt', 'doc_bia')
    for cau in ('ít điểm ảnh, đưa máy lại gần', 'ảnh mờ', 'ảnh tối', 'Hồ sơ đã hủy — chụp hồ sơ mới.', 'thêm / thay trang'):
        assert f'"{cau}' in chu or f'{cau}"' in chu, cau
