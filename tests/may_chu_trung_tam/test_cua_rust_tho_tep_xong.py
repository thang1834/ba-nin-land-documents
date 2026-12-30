"""Máy thợ đọc bản đồ báo xong qua cửa Rust (`POST /tho/viec/{id}/tep-xong` — rust/crates/may_chu/src/tuyen_ghi/tho_tep_xong.rs) trùng từng
byte bản Python (may_tho.ap_ket_qua_tep): file kết quả vào cây tệp (thêm / thay / giữ, xung đột với bản người khác vừa thay → tên xung
đột), tờ ban_do/<bộ>/<tờ>.json vào bảng to_ban_do (thêm, sửa, không đổi; gzip JSON gọn trùng byte), bỏ qua tờ "_…", thư mục con, file không
phải .json; bộ không có / đã bỏ → 404; kết quả của việc gộp `ket_qua` gửi lên. So cả ảnh chụp mọi bảng — giờ trong tên xung đột che đi.
Khác đã biết (như banin day_len, rust/README.md): byte gzip của to_ban_do.noi_dung — zlib-rs mức 6 nén khác zlib của Python ở vài tờ —
nên cột này so sau khi giải nén, kèm kiểm sha256 / so_thua của dòng khớp JSON giải nén ra. Bỏ qua khi chưa dựng nhị phân."""

import gzip
import hashlib
import json
import re
from pathlib import Path

import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import S, _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('POST', '/api/v1/tho/viec/{id}/tep-xong')}
XD = re.compile(r'\(xung đột \d{8} \d{6}\)')
MA_LOI = re.compile(r'(mã lỗi |"ma_loi": ?")[A-Z0-9]{6}')     # 500 của bản Python: mã lỗi ngẫu nhiên mỗi lần


def _j(x):
    return json.dumps(x, ensure_ascii=False).encode()


TO = {
    't5': _j({'to': '5', 'loi': '', 'thua': [{'so_thua': '1', 'chu': 'Á "b"', 'x': 9, 'dien_tich': 12.5, 'tam': [1.0, 2.25]}],
              'nguon': 'DC5.dgn', 'xuat_luc': '2026-11-30 10:00', 'sha_nguon': 'ab', 'thong_ke': {'n': 1}}),
    't7': _j({'to': 7, 'loi': 'đọc thiếu', 'thua': [{'vn2000': [[1e5, 0.1]], 'so_thua': 3, 'wgs84': None}, {}], 'nguon': 5, 'sha_nguon': None,
              'loi_khac': 1}),
    't8': _j({'thua': None, 'loi': 0}),
    'meta': _j({'x': 1}),
    'hong': b'{"thua": [',
    'nan': b'{"to": "9", "thua": [{"dien_tich": NaN}]}',
    'thua_so': _j({'to': '9', 'thua': [1]}),
    'loi_ds': _j({'to': '9', 'thua': [], 'loi': ['a']}),
    'txt': b'van ban',
}
SO = {k: hashlib.sha256(v).hexdigest() for k, v in TO.items()}


def _gieo(m):
    c = _gieo_nhap(m)
    db0 = c['db0']
    for b in TO.values():
        s = hashlib.sha256(b).hexdigest()
        f = m.kho / s[:2] / s[2:4] / s
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
    with sessionmaker_(m) as p:
        tho = p.execute(select(M.Device.id).where(M.Device.loai == 'tho')).scalar_one()
        s1 = p.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == S['s1'])).scalar_one()
        p.add_all([M.LocalityFile(dia_ban_id=db0, duong='ban_do/nam/xd.txt', tep_id=s1, nguoi_sua_id=c['id_nv']),
                   M.LocalityFile(dia_ban_id=db0, duong='ban_do/nam/giu.txt', tep_id=s1, nguoi_sua_id=c['id_nv'], phien_ban=3)])
        han = text("now() + interval '1 hour'")

        def dang(loai, ts, lan=1, **kw):
            return M.Job(dia_ban_id=db0, loai=loai, trang_thai='dang_lam', thiet_bi_nhan_id=tho, so_lan_nhan=lan, han_thue=han, tham_so=ts, **kw)
        v = [dang('doc_ban_do', {'bo': 'nam', 'dgn': ['dau_vao/ban_do/nam/DC5.dgn']}, nhat_ky_truc_tiep={'tong': 1, 'dong': ['a']}),
             dang('buoc_1', {'dot': 'p1', 'kieu': 'tach_thon'}),
             dang('ocr', {'ma_phien': 'x', 'don_vi': 'Alpha'}),
             dang('doc_ban_do', {'bo': 'khong_co'}),
             dang('doc_ban_do', {'bo': 'bo_cu'}),
             dang('doc_ban_do', {}),
             M.Job(dia_ban_id=db0, loai='doc_ban_do', trang_thai='cho', tham_so={'bo': 'nam'}),
             dang('doc_ban_do', {'bo': 'nam', 'dgn': 5})]
        p.add_all(v)
        p.commit()
        c.update({f'v{i}': x.id for i, x in enumerate(v)})
    return c


def _che(x):
    return json.loads(XD.sub('(xung đột GIỜ)', json.dumps(x, ensure_ascii=False)))


class _Che:
    """Trả lời đã che giờ trong tên xung đột và mã lỗi của 500."""

    def __init__(self, r):
        self.status_code, self.headers = r.status_code, r.headers
        self.text = MA_LOI.sub(r'\1X', XD.sub('(xung đột GIỜ)', r.text))
        self.content = self.text.encode()

    def json(self):
        return json.loads(self.text)


def _giai_nen(anh):
    """to_ban_do.noi_dung (bytea dạng chữ, hex sau hai ký tự đầu) → JSON gọn giải nén; sha256 / so_thua của dòng phải khớp JSON đó."""
    for d in anh['to_ban_do']:
        b = bytes.fromhex(d['noi_dung'][2:])
        if b[:2] != bytes((0x1F, 0x8B)):           # tờ gieo sẵn không nén (b'x', b'y')
            continue
        j = gzip.decompress(b)
        if d['sha256'] == hashlib.sha256(j).hexdigest():
            assert int(d['so_thua']) == len(json.loads(j)['thua']), d
        d['noi_dung'] = j.decode('utf-8')
    return anh


def _goi(m, kh, ai, duong, than):
    c = _gieo(m)
    r = kh.post(duong.format(**c), headers=c['h'][ai], json=than)
    return _Che(r), _che(_giai_nen(_anh(m)))


def _t(duong, k, truoc=None):
    return {'duong': duong, 'sha256': SO.get(k) or S[k], **({'truoc': truoc} if truoc is not None else {})}


X = '/api/v1/tho/viec/{v0}/tep-xong'
DAY_DU = {'lan_nhan': 1, 'ket_qua': {'nhat_ky': 'chạy xong', 'them': 99, 'so': 1.5}, 'tep': [
    _t('ban_do/nam/5.json', 't5'), _t('ban_do\\nam\\7.json', 't7'), _t(' ban_do/nam/./8.json ', 't8'), _t('ban_do/nam/_meta.json', 'meta'),
    _t('ban_do/nam/raw/9.json', 'hong'), _t('ban_do/nam/a.txt', 'txt'), _t('ban_do/nam/xd.txt', 'txt', S['s2']),
    _t('ban_do/nam/giu.txt', 's1'), _t('ban_do/nam/5.json', 't5'), _t('ban_do/nam/10.JSON', 'hong'), _t('ban_do/nam/.json', 'hong')]}
CA = [
    ('day_du', 'tho', X, DAY_DU, 200, 'rust'),
    ('xung_dot_khong_truoc', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/xd.txt', 's2'), _t('ban_do/nam/moi.txt', 's3', S['s4'])]}, 200, 'rust'),
    ('khong_tep', 'tho', X, {'lan_nhan': 1}, 200, 'rust'),
    ('bo_khong_co', 'tho', '/api/v1/tho/viec/{v3}/tep-xong', {'lan_nhan': 1, 'tep': [_t('ban_do/khong_co/1.json', 't5')]}, 404, 'rust'),
    ('bo_da_bo', 'tho', '/api/v1/tho/viec/{v4}/tep-xong', {'lan_nhan': 1, 'tep': [_t('ban_do/bo_cu/1.json', 't5')]}, 404, 'rust'),
    ('ngoai_pham_vi', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/1.json', 't5'), _t('dot/p1/a.xlsx', 's1')]}, 422, 'rust'),
    ('viec_ocr', 'tho', '/api/v1/tho/viec/{v2}/tep-xong', {'lan_nhan': 1}, 422, 'rust'),
    ('thieu_tep', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/a.txt', 's9'), _t('ban_do/nam/b.txt', 'mat'), _t('ban_do/nam/c.txt', 's9')]},
     409, 'rust'),
    ('mat_viec_lan_nhan', 'tho', X, {'lan_nhan': 2}, 409, 'rust'),
    ('mat_viec_cho', 'tho', '/api/v1/tho/viec/{v6}/tep-xong', {'lan_nhan': 0}, 409, 'rust'),
    ('chi_admin_khong_giu', 'admin', X, {'lan_nhan': 1}, 409, 'rust'),
    ('khong_co_viec', 'tho', '/api/v1/tho/viec/999999/tep-xong', {'lan_nhan': 1}, 404, 'rust'),
    ('thieu_lan_nhan', 'tho', X, {}, 422, 'rust'),
    ('sha_sai', 'tho', X, {'lan_nhan': 1, 'tep': [{'duong': 'a', 'sha256': 'ABC'}]}, 422, 'python'),
    ('khong_admin', 'nv', X, {'lan_nhan': 1}, 403, 'rust'),
    ('chua_dang_nhap', None, X, {'lan_nhan': 1}, 401, 'rust'),
    ('buoc_1', 'tho', '/api/v1/tho/viec/{v1}/tep-xong', {'lan_nhan': 1, 'ket_qua': {'ma_thoat': 0}}, 200, 'python'),
    ('thieu_bo', 'tho', '/api/v1/tho/viec/{v5}/tep-xong', {'lan_nhan': 1}, 500, 'python'),
    ('dgn_so', 'tho', '/api/v1/tho/viec/{v7}/tep-xong', {'lan_nhan': 1}, 500, 'python'),
    ('to_hong', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/5.json', 't5'), _t('ban_do/nam/h.json', 'hong')]}, 200, 'python'),
    ('to_nan', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/9.json', 'nan')]}, 200, 'python'),
    ('to_thua_so', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/9.json', 'thua_so')]}, 200, 'python'),
    ('to_loi_ds', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/9.json', 'loi_ds')]}, 200, 'python'),
    ('duong_sai', 'tho', X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/../x.txt', 'txt')]}, 422, 'python'),
    ('ket_qua_null', 'tho', X, {'lan_nhan': 1, 'ket_qua': None}, 422, 'python'),
]


@pytest.mark.parametrize('ten, ai, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, ai, duong, than, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, ai, duong, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:400], b.text[:400])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:400], b.text[:400])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


LAP_DUONG, LAP_THAN = X, {'lan_nhan': 1, 'tep': [_t('ban_do/nam/5.json', 't5'), _t('ban_do/nam/xd.txt', 'txt')]}
GIAI = _giai_nen


@pytest.mark.parametrize('ben', ['py', 'rs'])
def test_gui_lai_cung_khoa(may_nhap, ben):  # noqa: F811
    """Gửi lại cùng Idempotency-Key: lần sau trả đúng phản hồi đã lưu (Idempotent-Replayed), không ghi lần hai — CSDL như sau lần đầu."""
    m = may_nhap
    c = _gieo(m)
    kh = getattr(m, ben)
    gui = lambda: _Che(kh.post(LAP_DUONG.format(**c), headers={**c['h']['tho'], 'Idempotency-Key': 'k-lap'}, json=LAP_THAN))  # noqa: E731
    a = gui()
    anh = _che(GIAI(_anh(m)))
    b = gui()
    # phản hồi đã lưu đọc lại từ JSONB: cùng nội dung, khóa theo thứ tự của JSONB
    assert a.status_code == b.status_code == 200 and a.json() == b.json(), (a.status_code, b.status_code, b.text[:300])
    assert b.headers.get('idempotent-replayed') == 'true' and 'idempotent-replayed' not in a.headers
    assert ('x-banin-cua' in a.headers) == (ben == 'rs')
    assert not (kq := _so_anh(anh, _che(GIAI(_anh(m))))), kq[:20]


def test_tuyen_co_trong_bang():
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang
