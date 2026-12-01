"""Máy thợ báo xong việc OCR qua cửa Rust (`POST /tho/viec/{id}/ocr-xong` — rust/crates/may_chu/src/tuyen_ghi/tho_ocr_xong.rs) trùng
từng byte bản Python (may_tho.ap_ket_qua_ocr): phiên có sẵn / phiên mới, manifest / tong_ket (đổi, không đổi theo == của Python, ký tự
điều khiển), Ép chạy lại dời bảng cũ sang _cu_<giờ>, dòng thêm (ID đã có, thiếu mã, trạng thái lạ, ngày, ô vàng), dòng sửa so ba chiều
theo ô (ô đổi ghi, ô người khác đã sửa thì giữ, 1 == 1.0, ID không có / None), thư mục nguồn (bỏ đúng tệp / giữ của người khác, thêm tệp
mới / đã có), kết quả của việc. So cả ảnh chụp mọi bảng (kể cả lịch sử từng ô của ra_soat_dong) — giờ trong tên bảng cũ che đi.
Bỏ qua khi chưa dựng nhị phân."""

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
TUYEN = {('POST', '/api/v1/tho/viec/{id}/ocr-xong')}
CU = re.compile(r'_cu_\d{8}_\d{6}')
MA_LOI = re.compile(r'(mã lỗi |"ma_loi": ?")[A-Z0-9]{6}')     # 500 của bản Python: mã lỗi ngẫu nhiên mỗi lần
TS = {'ma_phien': 'ocr_cu', 'don_vi': 'Alpha', 'loai': 'gcn'}


def _r(ma_dong, tt='Chưa kiểm', gc='', **o):
    return {'_id': ma_dong, '_ma_ho_so': 'HS0', '_trang_thai': tt, '_ghi_chu_kiem': gc, **o}


R1 = _r('HS0#1', C='AB 123', D={'ngay': '2020-01-02'}, E=5, _rel='Chủ', _yellow=['C'])
R2 = _r('HS0#2', 'Đã kiểm', C='Cũ')
R3 = _r('HS0#3', C='X')
# việc chia lô: bản gốc lúc dựng gói (ghi_goc_lo cất vào kho tệp) / bản các lô khác đã ghi / phần lô này gửi lên
GOC_LO = json.dumps({'manifest': {'don_vi': 'Alpha', 'n': 1, 'ds': [1, 2, {'a': 1, 'b': [1.0]}]},
                     'tong_ket': {'ho_so': 1, 'trang': 3, 'llm': {'giay': 1.2, 'lan': 0}, 'ocr_bat_dau': '2026-11-01 08:00'}}).encode()
SHA_GOC = hashlib.sha256(GOC_LO).hexdigest()
HIEN_LO = {'manifest': {'don_vi': 'Alpha', 'n': 2, 'ds': [1, 2, {'b': [1.0], 'a': 1}, 3], 'khac': 'x'},
           'tong_ket': {'ho_so': 2, 'trang': 5, 'llm': {'giay': 2.5, 'lan': 0.0}, 'ocr_bat_dau': '2026-11-01 07:00', 'ocr_ket_thuc': '2026-11-01 09:00'}}
LO = {'manifest': {'don_vi': 'Alpha', 'n': 3, 'ds': [2, {'a': 1, 'b': [1]}, 4, 4], 'moi': True},
      'tong_ket': {'ho_so': 2, 'trang': 4, 'llm': {'giay': 2.0, 'lan': 1}, 'ocr_bat_dau': '2026-11-01 06:00', 'ocr_ket_thuc': '2026-11-01 10:00'}}


def _gieo(m):
    c = _gieo_nhap(m)
    db0, po = c['db0'], c['po_cu']
    with sessionmaker_(m) as p:
        tho = p.execute(select(M.ThietBi.id).where(M.ThietBi.loai == 'tho')).scalar_one()
        p.add_all([
            M.RaSoatDong(phien_ocr_id=po, bang='ra_soat.xlsx', ma_dong='HS0#1', ma_ho_so='HS0', trang_thai='Chưa kiểm', ghi_chu='',
                         gia_tri={'C': 'AB 123', 'D': {'ngay': '2020-01-02'}, 'E': 5.0}, may={'_rel': 'Chủ', '_yellow': ['C']}),
            M.RaSoatDong(phien_ocr_id=po, bang='ra_soat.xlsx', ma_dong='HS0#2', ma_ho_so='HS0', trang_thai='Đã kiểm', ghi_chu='người sửa',
                         gia_tri={'C': 'Người khác sửa'}, may={}),
            M.RaSoatDong(phien_ocr_id=po, bang='ra_soat.xlsx', ma_dong='HS0#3', ma_ho_so='HS0', trang_thai='Chưa kiểm', ghi_chu='',
                         gia_tri={'C': 'X'}, may={}),
            M.RaSoatDong(phien_ocr_id=po, bang='ra_soat_b.xlsx', ma_dong='HS0#1', ma_ho_so='HS0', gia_tri={}, may={}),
            M.RaSoatDong(phien_ocr_id=po, bang='ra_soat_cu_20260101_000000.xlsx', ma_dong='HS0#1', ma_ho_so='HS0', gia_tri={}, may={})])
        han = text("now() + interval '1 hour'")
        v = [M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', thiet_bi_nhan_id=tho, so_lan_nhan=1, han_thue=han, phien_ocr_id=po,
                    tham_so=TS, nhat_ky_truc_tiep={'tong': 1, 'dong': ['a']}),
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', thiet_bi_nhan_id=tho, so_lan_nhan=2, han_thue=han,
                    tham_so={'ma_phien': 'ocr_moi_x', 'don_vi': 'Alpha'}),
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', thiet_bi_nhan_id=tho, so_lan_nhan=1, han_thue=han, phien_ocr_id=po,
                    tham_so={**TS, 'nhom': ['HS0'], 'goc_lo': {'lan_nhan': 1, 'sha256': S['s1']}}),
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', thiet_bi_nhan_id=tho, so_lan_nhan=1, han_thue=han, tham_so={'don_vi': 'A'}),
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='cho', tham_so=TS),
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', thiet_bi_nhan_id=tho, so_lan_nhan=1, han_thue=han, phien_ocr_id=po,
                    tham_so={**TS, 'nhom': ['HS0'], 'goc_lo': {'lan_nhan': 1.0, 'sha256': SHA_GOC}}),
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', thiet_bi_nhan_id=tho, so_lan_nhan=1, han_thue=han, phien_ocr_id=po,
                    tham_so={**TS, 'nhom': ['HS0'], 'goc_lo': {'lan_nhan': 2, 'sha256': SHA_GOC}}),
             # quản trị viên phiên thường (không phải khóa thợ) đang giữ việc: lịch sử vẫn mang nguồn 'ocr'
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', thiet_bi_nhan_id=p.execute(select(M.ThietBi.id).where(
                 M.ThietBi.nguoi_dung_id == c['id_admin'], M.ThietBi.loai != 'tho').order_by(M.ThietBi.id).limit(1)).scalar_one(),
                    so_lan_nhan=1, han_thue=han, phien_ocr_id=po, tham_so=TS)]
        po_cu = p.get(M.PhienOcr, po)
        po_cu.manifest, po_cu.tong_ket = HIEN_LO['manifest'], HIEN_LO['tong_ket']
        p.add_all(v)
        p.commit()
        c.update({f'v{i}': x.id for i, x in enumerate(v)})
    f = m.kho / SHA_GOC[:2] / SHA_GOC[2:4] / SHA_GOC
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(GOC_LO)
    return c


def _che(x):
    return json.loads(CU.sub('_cu_GIO', json.dumps(x, ensure_ascii=False)))


class _Che:
    """Trả lời đã che giờ trong tên bảng cũ và mã lỗi của 500."""

    def __init__(self, r):
        self.status_code, self.headers = r.status_code, r.headers
        self.text = MA_LOI.sub(r'\1X', CU.sub('_cu_GIO', r.text))
        self.content = self.text.encode()

    def json(self):
        return json.loads(self.text)


def _goi(m, kh, ai, duong, than):
    c = _gieo(m)
    r = kh.post(duong.format(**c), headers=c['h'][ai], json=than)
    return _Che(r), _che(_anh(m))


X = '/api/v1/tho/viec/{v0}/ocr-xong'
DAY_DU = {
    'lan_nhan': 1, 'manifest': {'don_vi': 'Alpha', 'x': 'a\u0001b', 'ho_so': [1, 2.5]}, 'tong_ket': {'ho_so': 1},
    'bang': {
        'ra_soat.xlsx': {
            'them': [_r('HS1#1', 'Lạ', 'ghi', C='CD 1', D={'ngay': '2021-03-04'}, _yellow=['D', 'C'], _rel='Chủ'), R1, {**R2, '_ma_ho_so': ' '},
                     {'_ma_ho_so': 'HS2'}, _r('HS2#1', 'Đã kiểm', H='Tên', _so_trang='3'), _r('HS2#1', C='lặp')],
            'sua': [{'truoc': R1, 'sau': {**{k: v for k, v in R1.items() if k != '_yellow'}, 'C': 'AB 999', 'E': 5, '_trang_thai': 'Đã kiểm'}},
                    {'truoc': R2, 'sau': {**R2, 'C': 'Mới', '_ghi_chu_kiem': 'ghi mới'}},
                    {'truoc': R3, 'sau': {**R3, '_ghi_chu_kiem': 'g', 'H': 'Tên'}},
                    {'truoc': R3, 'sau': {**R3, '_id': 'HS0#9', 'C': 'Y'}},
                    {'truoc': R3, 'sau': {**R3, '_id': None, 'C': 'Y'}}]},
        'ra_soat_b.xlsx': {'them': [_r('HS3#1')], 'sua': []},
        'ra_soat_moi.xlsx': {}},
    'nguon': {'bo': [{'duong': 'cu.pdf', 'sha256': S['s2']}, {'duong': 'HS9/a.pdf', 'sha256': S['s3']}, {'duong': 'khong/co.pdf', 'sha256': S['s1']}],
              'them': [{'duong': 'moi\\x.pdf', 'sha256': S['s3'], 'co': 7}, {'duong': ' moi/./y.pdf ', 'sha256': S['s9'], 'co': 12},
                       {'duong': 'HS9/a.pdf', 'sha256': S['s1']}, {'duong': 'cu.pdf', 'sha256': S['s4']}, {'duong': 'moi/x.pdf', 'sha256': S['s1']}]},
    'ket_qua': {'nhat_ky': ['xong'], 'phien': 'bi_de', 'so': 1.5}}
CA = [
    ('day_du', 'tho', X, DAY_DU, 200, 'rust'),
    ('ep_chay_lai', 'tho', X, {'lan_nhan': 1, 'thay_bang': True, 'bang': {'ra_soat.xlsx': {'them': [_r('HS0#1', C='mới')]}}}, 200, 'rust'),
    ('ep_chay_lai_khong_bang', 'tho', X, {'lan_nhan': 1, 'thay_bang': True}, 200, 'rust'),
    ('manifest_khong_doi', 'tho', X, {'lan_nhan': 1, 'manifest': None, 'tong_ket': {}}, 200, 'rust'),
    ('phien_moi', 'tho', '/api/v1/tho/viec/{v1}/ocr-xong', {'lan_nhan': 2, 'manifest': {'a': 1}, 'bang': {'ra_soat.xlsx': {'them': [_r('HS5#1')]}}},
     200, 'rust'),
    ('chi_ket_qua', 'admin', X, {'lan_nhan': 1, 'ket_qua': {}}, 409, 'rust'),
    ('mat_viec_lan_nhan', 'tho', X, {'lan_nhan': 2}, 409, 'rust'),
    ('mat_viec_cho', 'tho', '/api/v1/tho/viec/{v4}/ocr-xong', {'lan_nhan': 0}, 409, 'rust'),
    ('khong_co_viec', 'tho', '/api/v1/tho/viec/999999/ocr-xong', {'lan_nhan': 1}, 404, 'rust'),
    ('ten_bang_sai', 'tho', X, {'lan_nhan': 1, 'bang': {'ra_soat.xlsx': {'them': [_r('HS7#1')]}, 'bang.xlsx': {}}}, 422, 'rust'),
    ('ten_bang_dai', 'tho', X, {'lan_nhan': 1, 'bang': {'ra_soat' + 'a' * 190 + '.xlsx': {}}}, 422, 'rust'),
    ('thieu_lan_nhan', 'tho', X, {}, 422, 'rust'),
    ('khong_admin', 'nv', X, {'lan_nhan': 1}, 403, 'rust'),
    ('chua_dang_nhap', None, X, {'lan_nhan': 1}, 401, 'rust'),
    ('lo_goc_khong_doc_duoc', 'tho', '/api/v1/tho/viec/{v2}/ocr-xong', {'lan_nhan': 1, **LO}, 200, 'python'),
    ('lo_gop_ba_chieu', 'tho', '/api/v1/tho/viec/{v5}/ocr-xong', {'lan_nhan': 1, **LO}, 200, 'rust'),
    ('lo_khong_doi_tong_ket', 'tho', '/api/v1/tho/viec/{v5}/ocr-xong',
     {'lan_nhan': 1, 'manifest': LO['manifest'], 'tong_ket': json.loads(GOC_LO)['tong_ket']}, 200, 'rust'),
    ('lo_khong_doi_manifest', 'tho', '/api/v1/tho/viec/{v5}/ocr-xong', {'lan_nhan': 1, 'manifest': json.loads(GOC_LO)['manifest']}, 200, 'rust'),
    ('lo_lan_nhan_khac', 'tho', '/api/v1/tho/viec/{v6}/ocr-xong', {'lan_nhan': 1, **LO}, 200, 'rust'),
    ('thieu_ma_phien', 'tho', '/api/v1/tho/viec/{v3}/ocr-xong', {'lan_nhan': 1}, 500, 'python'),
    ('ten_bang_unicode', 'tho', X, {'lan_nhan': 1, 'bang': {'ra_soat_ă.xlsx': {}}}, 200, 'python'),
    ('sua_thieu_id', 'tho', X, {'lan_nhan': 1, 'bang': {'ra_soat.xlsx': {'sua': [{'truoc': R1, 'sau': {'C': 'x'}}]}}}, 500, 'python'),
    ('id_so', 'tho', X, {'lan_nhan': 1, 'bang': {'ra_soat.xlsx': {'them': [{'_id': 5, '_ma_ho_so': 'HS0'}]}}}, 200, 'python'),
    ('ngay_sai', 'tho', X, {'lan_nhan': 1, 'bang': {'ra_soat.xlsx': {'them': [_r('HS8#1', D={'ngay': 'x'})]}}}, 422, 'python'),
    ('nguon_sha_sai', 'tho', X, {'lan_nhan': 1, 'nguon': {'them': [{'duong': 'a.pdf', 'sha256': 'ABC'}]}}, 422, 'python'),
    ('nguon_duong_sai', 'tho', X, {'lan_nhan': 1, 'nguon': {'them': [{'duong': '../a.pdf', 'sha256': S['s1']}]}}, 422, 'python'),
    ('ket_qua_null', 'tho', X, {'lan_nhan': 1, 'ket_qua': None}, 422, 'python'),
    ('admin_giu_viec_nguon_ocr', 'admin', '/api/v1/tho/viec/{v7}/ocr-xong',
     {'lan_nhan': 1, 'bang': {'ra_soat.xlsx': {'sua': [{'truoc': R3, 'sau': {**R3, 'C': 'Y', '_trang_thai': 'Đã kiểm'}}]}}}, 200, 'rust'),
]


@pytest.mark.parametrize('ten, ai, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, ai, duong, than, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, ai, duong, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:400], b.text[:400])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:400], b.text[:400])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


LAP_DUONG, LAP_THAN = X, {'lan_nhan': 1, 'bang': {'ra_soat.xlsx': {'them': [_r('HS6#1')], 'sua': [{'truoc': R3, 'sau': {**R3, 'C': 'Y'}}]}}}
GIAI = lambda anh: anh  # noqa: E731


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
