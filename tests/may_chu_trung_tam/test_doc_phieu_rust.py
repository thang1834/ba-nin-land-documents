"""Đọc Phiếu kê thửa trên máy thợ (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*, GĐ F — người dùng chốt 02/12/2026):
bản Rust của POST /dia-ban/{id}/nhap-don/phieu-ke-thua/doc xếp việc `doc_phieu` (202 {viec}) — chỉ bật bằng dòng đích danh trong công
tắc (`rust ghi *` không bật: trả lời khác dạng bản Python), 409 chua_co_may_tho khi không máy thợ nào đang chạy báo nhận `doc_phieu`;
tệp nằm ở <kho>/.viec_tam/ (không vào kho tệp thường); máy thợ tải qua GET /tho/tep/{sha256} (cửa Rust lẫn bản Python), báo
POST /tho/viec/{id}/doc-phieu-xong (tuyến chỉ có bản Rust) → việc xong / lỗi, tệp rời thư mục tạm; lượt dọn (trung_tam/viec_tam.py).
Đầu-cuối với `banin-tho` thật khi có BANIN_THO_RUST (không gọi model OCR nào: không khóa, gốc dự án là worktree không có .secrets/).

Không gửi ảnh hợp lệ cho bản Python của tuyến (nó đọc ngay — RapidOCR / model OCR của tiến trình máy chủ thử)."""

import hashlib
import io
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import text

from trung_tam import viec_tam as VT

from .test_cua_rust import Cua
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

ROOT = Path(__file__).resolve().parents[2]
TUYEN = '/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/doc'
# hai tuyến cửa Rust test ở file này (test_cua_rust_ghi kiểm mọi tuyến ghi có chỗ test)
TUYEN_RUST = {('POST', TUYEN), ('POST', '/api/v1/tho/viec/{id}/doc-phieu-xong')}


def _png(rong=60, cao=40):
    b = io.BytesIO()
    Image.new('RGB', (rong, cao), 'white').save(b, format='PNG')
    return b.getvalue()


@pytest.fixture
def cua_doc(may_nhap):  # noqa: F811
    """Cửa thứ hai: `rust ghi *` + dòng đích danh của tuyến đọc phiếu."""
    m = may_nhap
    c = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': f'rust ghi *\nrust POST {TUYEN}'}, m.tm / 'cua_doc.log')
    m.ds_cua.append(c)
    import httpx

    from . import so_cua
    with httpx.Client(base_url=c.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as k:
        yield k


def _may_tho(m, loai=('ocr', 'doc_phieu'), phut=0):
    """Thiết bị máy thợ của dữ liệu gieo báo loại việc nhận (như PUT /tho/thong-tin) và lần dùng cuối cách đây `phut` phút."""
    with m.engine.begin() as kn:
        kn.execute(text("UPDATE thiet_bi SET thong_tin = CAST(:t AS jsonb), dung_cuoi_luc = now() - make_interval(mins => :p) "
                        "WHERE loai = 'tho'"), {'t': '{"loai": %s}' % str(list(loai)).replace("'", '"'), 'p': phut})


def _gui(k, c, *tep, ai='nv'):
    return k.post(TUYEN.format(id=c['db0']), headers=c['h'][ai], files=[('tep', (f'p{i}.png', b, 'image/png')) for i, b in enumerate(tep)])


def test_xep_viec_doc_phieu_qua_cua(may_nhap, cua_doc, tmp_path):  # noqa: F811
    m, k = may_nhap, cua_doc
    c = _gieo_nhap(m)
    anh = _png()
    sha = hashlib.sha256(anh).hexdigest()
    # quyền: người chỉ xem → 403; tệp lạ → 415; quá 10 tệp → 422 — trước khi xét máy thợ
    assert _gui(k, c, anh, ai='xem').status_code == 403
    r = _gui(k, c, b'khong phai anh')
    assert (r.status_code, r.json()['ma'], r.headers.get('x-banin-cua')) == (415, 'anh_khong_hop_le', 'rust')
    r = _gui(k, c, *[anh] * 11)
    assert (r.status_code, r.json()['ma']) == (422, 'qua_nhieu_trang')
    # chưa máy thợ nào báo nhận doc_phieu / máy thợ báo nhận mà quá 10 phút không hỏi việc → 409
    for loai, phut in ((('ocr',), 0), (('doc_phieu',), 11)):
        _may_tho(m, loai, phut)
        r = _gui(k, c, anh)
        assert (r.status_code, r.json()['ma']) == (409, 'chua_co_may_tho'), r.text
    assert not (m.kho / VT.FOLDER).exists()
    _may_tho(m)
    r = _gui(k, c, anh, anh)
    assert r.status_code == 202, r.text
    v = r.json()['viec']
    assert (v['loai'], v['trang_thai'], v['tham_so']) == ('doc_phieu', 'cho', {'tep': [sha, sha]})
    p = VT.path(m.kho, sha)
    assert p.read_bytes() == anh and not (m.kho / sha[:2] / sha[2:4] / sha).exists()     # thư mục tạm, không vào kho tệp thường
    with m.engine.connect() as kn:
        nk = kn.execute(text("SELECT sau FROM nhat_ky WHERE hanh_dong = 'doc' AND doi_tuong = 'phieu_ke_thua'")).scalar_one()
        assert nk == {'viec_id': v['id'], 'so_tep': 2}
        assert kn.execute(text("SELECT count(*) FROM tep WHERE sha256 = :s"), {'s': sha}).scalar() == 0
    # cửa chỉ có `rust ghi *`: bản Python trả lời (không có dấu cửa)
    r = _gui(m.rs, c, b'khong phai anh')
    assert r.status_code == 415 and r.headers.get('x-banin-cua') is None
    # WebP: bản Rust nhường bản Python (tệp hỏng: Python trả 415, không OCR gì)
    r = _gui(k, c, b'RIFF\0\0\0\0WEBPhong')
    assert r.status_code == 415 and r.headers.get('x-banin-cua') is None

    # máy thợ (khóa thợ) nhận việc, tải ảnh ở thư mục tạm qua cửa lẫn bản Python, báo xong
    h = c['h']['tho']
    r = k.post('/api/v1/viec/nhan', headers=h, json={'loai': ['doc_phieu']})
    v = r.json()['viec']
    assert v['loai'] == 'doc_phieu' and v['tham_so'] == {'tep': [sha, sha]}
    for kh in (k, m.py):
        r = kh.get(f'/api/v1/tho/tep/{sha}', headers=h)
        assert (r.status_code, r.content) == (200, anh)
    r = k.get(f'/api/v1/tho/tep/{"0" * 64}', headers=h)
    assert r.status_code == 403
    xong = f'/api/v1/tho/viec/{v["id"]}/doc-phieu-xong'
    kq = {'dong': [{'trang': 1, 'stt': 1, 'to': '12', 'thua': '345', 'nghi': []}], 'nguon': 'rapidocr', 'canh_bao': [], 'so_trang': 2}
    for sai in ({'lan_nhan': v['lan_nhan'], 'ket_qua': {**kq, 'nguon': 'khac'}}, {'lan_nhan': v['lan_nhan']},
                {'lan_nhan': v['lan_nhan'], 'ket_qua': kq, 'loi': {'ma': 'anh_qua_lon', 'cau': 'x', 'trang_thai': 413}}):
        assert k.post(xong, headers=h, json=sai).status_code == 422
    assert m.py.post(xong, headers=h, json={'lan_nhan': v['lan_nhan'], 'ket_qua': kq}).status_code == 404   # bản Python không có tuyến
    r = k.post(xong, headers={**h, 'Idempotency-Key': 'doc-1'}, json={'lan_nhan': v['lan_nhan'], 'ket_qua': kq})
    assert r.status_code == 200 and (r.json()['trang_thai'], r.json()['ket_qua']) == ('xong', kq), r.text
    r2 = k.post(xong, headers={**h, 'Idempotency-Key': 'doc-1'}, json={'lan_nhan': v['lan_nhan'], 'ket_qua': kq})
    assert r2.json() == r.json()
    assert not p.exists()                                                       # tệp rời thư mục tạm ngay khi xong
    nv = c['h']['nv']
    r = m.py.get(f'/api/v1/viec/{v["id"]}', headers=nv)                      # trang Nhập đơn đọc kết quả (quyền xem địa bàn)
    assert (r.json()['trang_thai'], r.json()['ket_qua']) == ('xong', kq)
    with m.engine.connect() as kn:
        assert kn.execute(text("SELECT count(*) FROM nhat_ky WHERE hanh_dong = 'xong' AND doi_tuong = 'viec' AND doi_tuong_id = :i"),
                          {'i': str(v['id'])}).scalar() == 1

    # lỗi của tệp: việc `loi`, câu cho trang
    r = _gui(k, c, _png(70, 50))
    assert r.status_code == 202
    v = k.post('/api/v1/viec/nhan', headers=h, json={'loai': ['doc_phieu']}).json()['viec']
    cau = 'File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.'
    r = k.post(f'/api/v1/tho/viec/{v["id"]}/doc-phieu-xong', headers=h,
               json={'lan_nhan': v['lan_nhan'], 'loi': {'ma': 'anh_khong_hop_le', 'cau': cau, 'trang_thai': 415}})
    assert (r.json()['trang_thai'], r.json()['loi'], r.json()['ket_qua']) == ('loi', cau, {'ma': 'anh_khong_hop_le', 'trang_thai': 415})
    # việc không phải doc_phieu → 422
    with m.engine.begin() as kn:
        tb = kn.execute(text("SELECT id FROM thiet_bi WHERE loai = 'tho'")).scalar()
        i = kn.execute(text("INSERT INTO viec (dia_ban_id, loai, trang_thai, thiet_bi_nhan_id, so_lan_nhan, han_thue, tham_so) "
                            "VALUES (:d, 'anh_trang', 'dang_lam', :t, 1, now() + interval '5 minutes', '{}') RETURNING id"),
                       {'d': c['db0'], 't': tb}).scalar()
    assert k.post(f'/api/v1/tho/viec/{i}/doc-phieu-xong', headers=h, json={'lan_nhan': 1, 'ket_qua': kq}).status_code == 422


def test_khong_tu_xep_viec_anh_va_viec_doc_phieu_chi_lay_thu_muc_tam(may_nhap, cua_doc):  # noqa: F811
    """Kiểm chéo #975: (a) POST /dia-ban/{id}/viec không tạo được loại việc ảnh của máy thợ (doc_phieu, anh_trang…) — cả nhân viên quyền
    sửa lẫn quản trị viên, cả bản Python lẫn cửa Rust; (b) việc doc_phieu nêu sha của một tệp kho tệp thường (không ở thư mục tạm):
    khóa thợ đang giữ việc đó KHÔNG tải được tệp kho (404 — chỉ thư mục tạm), dù chính tệp đó máy thợ tải được qua việc loại khác."""
    m, k = may_nhap, cua_doc
    c = _gieo_nhap(m)
    from trung_tam import viec as V
    for kh in (m.py, k):
        for ai in ('nv', 'admin'):
            for loai in V.IMAGE_KIND:
                r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/viec', headers=c['h'][ai], json={'loai': loai, 'tham_so': {'tep': ['0' * 64]}})
                assert (r.status_code, r.json().get('truong')) == (422, 'loai'), (kh.base_url, ai, loai, r.text)
    # tệp kho thường (như ảnh CCCD của một hồ sơ)
    anh = bytes([0xFF, 0xD8, 0xFF]) + b" anh cccd"
    sha = hashlib.sha256(anh).hexdigest()
    f = m.kho / sha[:2] / sha[2:4] / sha
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(anh)
    with m.engine.begin() as kn:
        tb = kn.execute(text("SELECT id FROM thiet_bi WHERE loai = 'tho'")).scalar()
        vid = kn.execute(text("INSERT INTO viec (dia_ban_id, loai, trang_thai, thiet_bi_nhan_id, so_lan_nhan, han_thue, tham_so) "
                              "VALUES (:d, 'doc_phieu', 'dang_lam', :t, 1, now() + interval '5 minutes', CAST(:ts AS jsonb)) RETURNING id"),
                         {'d': c['db0'], 't': tb, 'ts': '{"tep": ["%s"]}' % sha}).scalar()
        kn.execute(text('INSERT INTO viec_tep (viec_id, sha256) VALUES (:v, :s)'), {'v': vid, 's': sha})
    h = c['h']['tho']
    for kh in (k, m.py):
        r = kh.get(f'/api/v1/tho/tep/{sha}', headers=h)
        assert (r.status_code, r.json()['ma']) == (404, 'chua_co_tep'), (kh.base_url, r.status_code)
    # cùng tệp, máy thợ giữ thêm một việc loại khác nêu nó → tải được từ kho (đường cũ không đổi)
    with m.engine.begin() as kn:
        v2 = kn.execute(text("INSERT INTO viec (dia_ban_id, loai, trang_thai, thiet_bi_nhan_id, so_lan_nhan, han_thue) "
                             "VALUES (:d, 'ocr', 'dang_lam', :t, 1, now() + interval '5 minutes') RETURNING id"), {'d': c['db0'], 't': tb}).scalar()
        kn.execute(text('INSERT INTO viec_tep (viec_id, sha256) VALUES (:v, :s)'), {'v': v2, 's': sha})
    for kh in (k, m.py):
        r = kh.get(f'/api/v1/tho/tep/{sha}', headers=h)
        assert (r.status_code, r.content) == (200, anh)


def test_tran_ket_qua_hai_ben_khop():
    """Trần `ket_qua` máy thợ kẹp (tho/src/phieu.rs) = trần tuyến báo xong của máy chủ nhận (nhap_don_doc_phieu.rs) — lệch thì máy chủ
    trả 422, việc bị đọc lại tới hết lượt."""
    import re
    goc = ROOT / 'rust' / 'crates'
    def tran(p):
        return dict(re.findall(r'const (TRAN_[A-Z_]+): \w+ = (\d+);', p.read_text(encoding='utf-8')))
    tho, may_chu = tran(goc / 'tho' / 'src' / 'phieu.rs'), tran(goc / 'may_chu' / 'src' / 'tuyen_ghi' / 'nhap_don_doc_phieu.rs')
    assert set(may_chu) == {'TRAN_O', 'TRAN_STT', 'TRAN_DONG', 'TRAN_CANH_BAO', 'TRAN_CAU'} and {k: tho[k] for k in may_chu} == may_chu


def test_don_thu_muc_tam(may_nhap, cua_doc):  # noqa: F811
    """Lượt dọn (viec_tam.don — máy làm việc của máy chủ mỗi phút): việc đọc phiếu chờ quá 1 giờ → lỗi kèm câu; tệp không còn việc nào
    giữ mà đã quá 2 phút thì xóa; tệp của việc đang chờ giữ lại."""
    m, k = may_nhap, cua_doc
    c = _gieo_nhap(m)
    _may_tho(m)
    a, b = _png(10, 10), _png(20, 20)
    va = _gui(k, c, a).json()['viec']
    vb = _gui(k, c, b).json()['viec']
    vc = _gui(k, c, _png(30, 30)).json()['viec']
    with m.engine.begin() as kn:
        kn.execute(text("UPDATE viec SET tao_luc = now() - interval '2 hours' WHERE id = :i"), {'i': va['id']})
        # máy thợ treo giữa lúc đọc (RapidOCR chưa có trần thời gian): đang làm, còn hạn thuê, tạo quá 1 giờ → cũng lỗi
        kn.execute(text("UPDATE viec SET tao_luc = now() - interval '2 hours', trang_thai = 'dang_lam', so_lan_nhan = 1, "
                        "han_thue = now() + interval '5 minutes' WHERE id = :i"), {'i': vc['id']})
    cu = time.time() - 600
    for x in (a, b):
        os.utime(VT.path(m.kho, hashlib.sha256(x).hexdigest()), (cu, cu))
    from trung_tam.csdl import create_factory
    assert VT.clean(create_factory(m.engine), m.kho) == 2
    with m.engine.connect() as kn:
        tt = dict(kn.execute(text('SELECT id, trang_thai FROM viec WHERE id IN (:a, :b, :c)'),
                             {'a': va['id'], 'b': vb['id'], 'c': vc['id']}).all())
        loi = kn.execute(text('SELECT loi FROM viec WHERE id = :a'), {'a': va['id']}).scalar()
    assert tt == {va['id']: 'loi', vb['id']: 'cho', vc['id']: 'loi'} and loi == VT.OVERTIME_MESSAGE
    assert not VT.path(m.kho, hashlib.sha256(a).hexdigest()).exists() and VT.path(m.kho, hashlib.sha256(b).hexdigest()).exists()


# ------------------------------------------------------------------------------------------------------------ đầu-cuối với banin-tho
@pytest.fixture
def nhi_phan_tho():
    p = os.environ.get('BANIN_THO_RUST', '')
    if not p or not Path(p).is_file():
        pytest.skip('chưa có nhị phân banin-tho (BANIN_THO_RUST=<đường dẫn>, cargo build -p tho)')
    return p


@pytest.mark.parametrize('dang', ['png', 'pdf'])
def test_banin_tho_doc_phieu_qua_cua(nhi_phan_tho, may_nhap, cua_doc, tmp_path, dang):  # noqa: F811
    """banin-tho thật (--loai doc_phieu --mot-lan) nhận việc, tải ảnh, đọc bằng RapidOCR bản Rust (có rapidocr trong Python đang chạy
    test) — phiếu chữ in đọc chắc nên không cần model; PDF dựng trang bằng pdfium trong tiến trình con của máy thợ. Máy không có
    RapidOCR / pdfium thì việc lỗi với câu tương ứng."""
    from test_phieu_ke_thua import _anh_phieu_in
    m, k = may_nhap, cua_doc
    c = _gieo_nhap(m)
    _may_tho(m)
    cac = [('12', '345'), ('7', '89'), ('130', '1024')]
    anh = _anh_phieu_in(cac)
    if dang == 'pdf':
        b = io.BytesIO()
        Image.open(io.BytesIO(anh)).save(b, format='PDF')
        anh = b.getvalue()
    r = _gui(k, c, anh)
    assert r.status_code == 202, r.text
    vid = r.json()['viec']['id']
    tam = tmp_path / 'tam'
    tam.mkdir()
    bien = {**os.environ, 'LOCALAPPDATA': str(tmp_path), 'TRUNG_TAM_KHOA_THO': c['h']['tho']['Authorization'].removeprefix('Bearer '),
            'BANIN_PYTHON': sys.executable, 'BANIN_GOC': str(ROOT), 'PYTHONIOENCODING': 'utf-8', 'TEMP': str(tam), 'TMP': str(tam),
            'NINE_ROUTER_API_KEY': ''}                       # không khóa model OCR: không gọi dịch vụ ngoài nào
    r = subprocess.run([nhi_phan_tho, 'chay', '--may-chu', str(k.base_url).rstrip('/'), '--mot-lan', '--loai', 'doc_phieu'], env=bien,
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    v = k.get(f'/api/v1/viec/{vid}', headers=c['h']['nv']).json()
    import importlib.util
    du = importlib.util.find_spec('rapidocr') and importlib.util.find_spec('onnxruntime') and importlib.util.find_spec('pypdfium2_raw')
    if v['trang_thai'] == 'loi' and not du:
        assert 'chưa cài RapidOCR' in v['loi'] or 'chưa có pdfium' in v['loi'], (v, r.stdout[-1500:])
    else:
        assert v['trang_thai'] == 'xong', (v, r.stdout[-1500:], r.stderr[-1500:])
        assert [(d['to'], d['thua']) for d in v['ket_qua']['dong']] == cac and v['ket_qua']['nguon'] == 'rapidocr'
        assert v['ket_qua']['so_trang'] == 1 and all(not d['nghi'] for d in v['ket_qua']['dong'])
    assert not VT.path(m.kho, hashlib.sha256(anh).hexdigest()).exists()
    assert not list(tam.glob('gtdd_anh_tho_*'))                # ảnh phiếu không nằm lại thư mục tạm của máy thợ


def test_khong_lach_tuyen_rieng_day_len_doi_ten_qua_viec_generic(may_nhap, cua_doc):  # noqa: F811
    """#1027: POST /dia-ban/{id}/viec không lách được tuyến riêng — doi_ten_doc/doi_ten_doi bị 422 cả nhân viên lẫn
    quản trị viên; day_len nhân viên quyền sửa bị 403, quản trị viên tạo được nhưng tham_so.ma bị máy chủ ghi đè
    bằng mã địa bàn của việc (không đẩy được địa bàn khác). Cả bản Python lẫn cửa Rust."""
    m, k = may_nhap, cua_doc
    c = _gieo_nhap(m)
    with m.engine.begin() as kn:
        ma_db = kn.execute(text("SELECT ma FROM dia_ban WHERE id = :i"), {'i': c['db0']}).scalar()
    for kh in (m.py, k):
        for ai in ('nv', 'admin'):
            for loai in ('doi_ten_doc', 'doi_ten_doi'):
                r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/viec', headers=c['h'][ai],
                            json={'loai': loai, 'tham_so': {'goc': 'x', 'thu_muc': 'y', 'sua': []}})
                assert (r.status_code, r.json().get('truong')) == (422, 'loai'), (kh.base_url, ai, loai, r.text)
        r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/viec', headers=c['h']['nv'],
                    json={'loai': 'day_len', 'tham_so': {'ma': 'tinh_khac/xa_khac'}})
        assert r.status_code == 403, (kh.base_url, r.text)
        r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/viec', headers=c['h']['admin'],
                    json={'loai': 'day_len', 'tham_so': {'ma': 'tinh_khac/xa_khac'}})
        assert r.status_code == 201, (kh.base_url, r.text)
        assert r.json()['tham_so']['ma'] == ma_db, (kh.base_url, r.text)
