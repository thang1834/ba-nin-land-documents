"""Kiểm trùng xuyên trang và ba tuyến đọc Bước 5 qua cửa Rust trả lời trùng bản Python (rust/crates/may_chu/src/tuyen/kiem_trung.rs,
tuyen_ghi/kiem_trung.rs, tuyen/ban_giao.rs — routers/kiem_trung.py, routers/bao_cao.py):

- GET / POST /api/v1/dia-ban/{id}/kiem-trung: mã GCN / tờ–thửa / số CCCD trên năm nhóm (Tiếp nhận, Nhập đơn, Rà soát OCR, Sổ theo dõi, Đã làm),
  khóa sai (422 kèm trường), CCCD trong địa chỉ (422), bỏ qua đơn / hồ sơ đang mở, giới hạn mỗi nhóm; POST có CCCD ghi đúng MỘT dòng nhật ký
  `tim_cccd` như bản Python (so cả dòng nhật ký).
- GET /api/v1/phien-ocr/{id}/ban-giao, /dia-ban/{id}/bao-cao-gom: dòng bảng như Bước 5 đọc (ô ngày, số, chữ có ký tự điều khiển, "12.0"),
  dấu nội dung đối chiếu sổ bàn giao (đã / chờ / sửa sau bàn giao), gói hồ sơ GCN / GT ước lượng theo manifest, phiên thiếu bảng, Ép chạy lại.
- GET /api/v1/dia-ban/{id}/ban-giao-drive: kiem.drive các dạng, máy chủ có / không nối Drive (token giả, không gọi Google).

Mỗi yêu cầu gọi thẳng Python rồi qua cửa trên cùng dữ liệu, so mã, header, thân (so_cua.so) và từng byte, kèm bên trả lời mong đợi; ca
bản Rust phải nhường nằm ở địa bàn riêng (c). Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import hashlib
import secrets
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, text

from trung_tam import bo_chay
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import tiep_nhan as TN

from . import http_that, so_cua
from .test_cua_rust import Cua, _h, may  # noqa: F401 — may: fixture máy chủ Python + cửa Rust

NGAY = date(2026, 11, 20)
CCCD = '001234567890'
LUC = datetime(2026, 11, 21, 3, 0, tzinfo=timezone.utc)
TUYEN = {('POST', '/api/v1/dia-ban/{id}/kiem-trung')}       # tuyến ghi test này phủ (test_cua_rust_ghi.py bỏ qua)


def _khoa(ma):
    return TN.error()[0].dossier_code_key(ma)


def _tep(p, nd):
    s = hashlib.sha256(nd).hexdigest()
    t = p.execute(select(M.FileRecord).where(M.FileRecord.sha256 == s)).scalar() or M.FileRecord(sha256=s, co=len(nd))
    p.add(t)
    p.flush()
    return t


def _gieo_kiem_trung(p, a, b):
    def tn(db, ma, tt='cho_chuyen', ngay=NGAY):
        return M.IntakeDossier(dia_ban_id=db, ngay=ngay, thon='Thôn Một', ma=ma, khoa_ma=_khoa(ma) if ma else None, trang_thai=tt)

    def don(db, ma, ho_ten, form=None, tt='da_luu'):
        return M.RegistrationForm(dia_ban_id=db, ma_khach=f'k-{secrets.token_hex(6)}', ma=ma, khoa_ma=_khoa(ma), thon='Thôn Một', ho_ten=ho_ten, mau='nn1',
                         form=form or {}, ngay_luu=NGAY, trang_thai=tt, nguon='may_tinh')

    def so(db, ma_to_thua, thu_tu, **cot):
        to, _, th = ma_to_thua.partition('_')
        dong = {'Mã tờ-thửa': ma_to_thua, 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': th, **cot}
        return M.ParcelTracking(dia_ban_id=db, tab='THEO DÕI', ma_to_thua=ma_to_thua, thu_tu=thu_tu, **TD._row_values(dong))

    def thua(to, th):
        return {'than': {'mau': 'nn1', 'du_lieu': {'to': to, 'thua': th}}}

    p.add_all([tn(a, 'CS 300012', 'da_chuyen'), tn(a, 'CS 300012', 'huy'), tn(a, 'CS 3000123'), tn(a, 'cs300012', ngay=NGAY - timedelta(days=1)),
               tn(b, 'CS 300012'), *[tn(a, 'CS 700001') for _ in range(10)],
               don(a, 'CS 300012', 'Nguyễn Văn Đức'), don(a, 'CS 300012', 'Đơn đã hủy', tt='huy'), don(a, 'CS 300012', ''),
               don(a, 'M1', 'Đơn một thửa', thua('12', '45')), don(a, 'M3', 'Đơn điện thoại', {'form': {'parcel': {'sheet': 12, 'number': 45}}}),
               don(a, 'M4', 'Thửa khác', thua('12', '456')), don(a, 'M5', 'Tờ chữ', thua('12a', '3')),
               don(a, 'D1', 'Chủ ở form', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': CCCD}}}), don(a, 'D2', 'Chủ ở thẻ đọc', {'cccd': {'so': CCCD}}),
               don(a, 'D3', 'Chủ điện thoại', {'form': {'idNumber': '001 234.567-890'}}), don(a, 'D4', 'Một phần', {'cccd': {'so': CCCD + '9'}}),
               don(a, 'CS 700001', 'Đơn đang mở'), don(b, 'CS 300012', 'Xã B'),
               so(a, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012', 'Thông tin chủ': 'Nguyễn Văn Đức'}), so(a, '12_46', 1, **{'Đơn ĐKĐĐ': 'AB 1;\ncs 300012 '}),
               so(a, '3_1', 2, **{'Hồ sơ GCN/GT': 'AB 111111, CS 3000123'}), so(a, '12a_3', 3), so(b, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012'}),
               M.DoneRow(dia_ban_id=a, dong=5, ma='CS 300012', khoa_ma=_khoa('CS 300012'), to_thua='12_45', chu='Nguyễn Văn Đức'),
               M.DoneRow(dia_ban_id=a, dong=6, ma='', to_thua='12_45'), M.DoneRow(dia_ban_id=a, dong=7, ma='CS 3000123', khoa_ma=_khoa('CS 3000123')),
               M.DoneRow(dia_ban_id=b, dong=5, ma='CS 300012', khoa_ma=_khoa('CS 300012'))])
    po = [M.OcrSession(dia_ban_id=d, ma=ma, manifest=mf) for d, ma, mf in ((a, 'ocr_kt_mot', {'don_vi': 'Thôn Một'}), (a, 'ddk_kt', None), (b, 'ocr_kt_b', None))]
    p.add_all(po)
    p.flush()

    def rs(i, ma, n, tt='Chưa kiểm', **gt):
        return M.ReviewRow(phien_ocr_id=po[i].id, bang='ra_soat.xlsx', ma_dong=f'{ma}#{n}', ma_ho_so=ma, trang_thai=tt, gia_tri=gt)
    p.add_all([rs(0, 'CS 300012', 1, C='CS 300012', H='Nguyễn Văn Đức', V='12', W='45', I='0012 3456 7890'), rs(0, 'HS khac', 1, 'Đã kiểm', C='cs300012'),
               rs(1, 'HS2', 1, O='Người GCN', T='012', U='45', I=f'{CCCD}, 001234567891'), rs(1, 'HS3', 1, 'Loại bỏ', V='12', W='45', I=CCCD),
               rs(1, 'HS4', 1, I='00123456789'), rs(1, 'HS5', 1, I='Chết'), rs(2, 'CS 300012', 1, C='CS 300012', I=CCCD)])


# ------------------------------------------------------------------------------------------------------------ dữ liệu Bước 5
def _gieo_bao_cao(p, a, b, c, admin):
    """Thôn, phiên đã xong / chưa xong, bảng rà soát nhiều dạng ô, sổ bàn giao, tệp hồ sơ theo manifest, báo cáo gom, kiem.drive."""
    p.add_all([M.Hamlet(dia_ban_id=a, ten=t, thu_tu=i) for i, t in enumerate(('Thôn Một', 'Thôn Hai', 'Thôn Ba', 'Thôn?', 'Thôn Năm', 'Thôn Sáu'))])
    p.add_all([M.Hamlet(dia_ban_id=c, ten='Thôn Một', thu_tu=0)])
    tep = {k: _tep(p, k.encode() * n) for k, n in (('A1', 3), ('A1_GT', 5), ('A 7', 7), ('A3', 11), ('bc', 1), ('x', 13))}
    files = [{'ma_ho_so': 'A1', 'trang_thai': 'ok', 'loai': 'GCN', 'duong_dan': 'A1/A1.pdf'},
             {'ma_ho_so': 'A1', 'trang_thai': 'ok', 'loai': 'GT', 'duong_dan': 'A1\\A1_GT.pdf'},
             {'ma_ho_so': 'A1', 'trang_thai': 'ok', 'loai': 'GCN', 'duong_dan': 'A1/A1.pdf'},
             {'ma_ho_so': 'A 7', 'trang_thai': 'ok', 'loai': 'GCN', 'duong_dan': 'A 7/A 7.pdf'},
             {'ma_ho_so': 'A3', 'trang_thai': 'ok', 'loai': 'GCN', 'duong_dan': 'A3/A3.pdf'},
             {'ma_ho_so': 'A2', 'trang_thai': 'loi', 'loai': 'GCN', 'duong_dan': 'A2/A2.pdf'},
             {'ma_ho_so': 'A4', 'trang_thai': 'ok', 'loai': 'GCN', 'duong_dan': 'A4/chua_len_may_chu.pdf'},
             {'ma_ho_so': 'A6', 'trang_thai': 'ok', 'loai': 'Khác', 'duong_dan': 'A6/A6.pdf'},
             {'ma_ho_so': 'A1', 'trang_thai': 'ok', 'loai': 'GCN', 'duong_dan': 'x/A1/A1.pdf'}]
    po = {}
    for db, ma, mf, tk in ((a, 'ocr_thon_mot', {'don_vi': 'Thôn Một', 'files': files}, {}), (a, 'ddk_thon_mot', {'files': []}, {'x': 1}),
                           (a, 'ocr_thon_hai', {}, {}), (a, 'ocr_thon_ba', None, {}), (a, 'ocr_thon_nam', {'don_vi': 'Thôn Năm'}, {}),
                           (a, 'ocr_thon_sau', {'files': [files[0]]}, None), (b, 'ocr_b', {}, {}),
                           (c, 'ocr_thon_mot', {'files': []}, {}), (c, 'ocr_list', ['x'], {})):
        po[(db, ma)] = M.OcrSession(dia_ban_id=db, ma=ma, manifest=mf, tong_ket=tk)
    p.add_all(po.values())
    p.flush()
    p1, p2, p3, p5 = (po[(a, m)] for m in ('ocr_thon_mot', 'ddk_thon_mot', 'ocr_thon_hai', 'ocr_thon_nam'))
    for ma, ten, t in (('A1', 'A1.pdf', 'A1'), ('A1', 'A1_GT.pdf', 'A1_GT'), ('A 7', 'A 7.pdf', 'A 7'), ('A3', 'A3.pdf', 'A3'), ('A9', 'A9.pdf', 'x')):
        hs = p.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == p1.id, M.Dossier.ma == ma)).scalar() or M.Dossier(phien_ocr_id=p1.id, ma=ma)
        p.add(hs)
        p.flush()
        p.add(M.DossierFile(ho_so_id=hs.id, ten=ten, tep_id=tep[t].id))

    def rs(po_, ma, n, tt='Chưa kiểm', bang='ra_soat.xlsx', may=None, **gt):
        return M.ReviewRow(phien_ocr_id=po_.id, bang=bang, ma_dong=f'{ma}#{n}', ma_ho_so=ma, trang_thai=tt, gia_tri=gt, may=may or {})
    p.add_all([rs(p1, 'A1', 1, 'Đã kiểm', C='A1', D={'ngay': '2020-01-02'}, H='Nguyễn\x01 Văn A', J='1965', AA=100, I=CCCD, AF='abc'),
               rs(p1, 'A1', 2, H='B', T=12.0, J='12/03/1965', AK='2.50', E=' 7.0 '),
               rs(p1, 'A2', 1, 'Đã kiểm', H='C', D='2020-01-02', V=5), rs(p1, 'A3', 1, 'Đã kiểm', H='D'), rs(p1, 'A4', 1, 'Đã kiểm', H='E'),
               rs(p1, 'A5', 1, 'Loại bỏ'), rs(p1, 'A6', 1), rs(p1, 'A 7', 1, 'Đã kiểm', H='G', J=1970.0), rs(p1, 'a2', 1, 'Đã kiểm', H='trùng khóa A2'),
               rs(p1, 'A1', 1, 'Đã kiểm', bang='ra_soat_cu_1.xlsx', H='Cũ'), rs(p1, 'A8', 1, 'Chưa kiểm', bang='ra_soat_cu_1.xlsx'),
               rs(p2, 'D1', 1, 'Đã kiểm', H='Đơn'), rs(p2, 'D2', 1), rs(p3, 'X1', 1, bang='khac.xlsx'),
               rs(p5, 'N1', 1, 'Đã kiểm'),
               rs(po[(c, 'ocr_thon_mot')], 'C1', 1, 'Đã kiểm', may={'_khong_cot': ['AA']}),
               rs(po[(c, 'ocr_list')], 'L1', 1, 'Đã kiểm')])
    p.add(M.Job(dia_ban_id=a, phien_ocr_id=p5.id, loai='ocr', khoa_trung='ocr:ocr_thon_nam', trang_thai='cho', tham_so={'ghi_de': True}))
    p.flush()
    # sổ bàn giao: A2 dấu đúng nội dung hiện tại (đã bàn giao), A3 dấu khác (sửa sau bàn giao), A4 sổ không có dấu, A2 lần cũ hơn ở báo cáo khác
    _, bg, _ = SS.error()
    dau = bg.content_fingerprints(bo_chay.row_like_step5(p, p1, 'ra_soat.xlsx'))
    bc1, bc0 = 'dot/ocr_thon_mot/bao_cao/bc1.xlsx', 'bao_cao_ocr/BC gom.xlsx'
    for ma, bc, d, luc, gc in (('A2', bc0, 'cu', LUC - timedelta(days=2), ''), ('A2', bc1, dau['A2'], LUC, 'Giao "đợt 1"'), ('A3', bc1, 'khac', LUC, ''),
                               ('A4', bc1, '', LUC, ''), ('X9', bc0, 'z', LUC - timedelta(days=1), '')):
        p.add(M.Handover(dia_ban_id=a, bao_cao=bc, ma_ho_so=ma, khoa_ma=_khoa(ma), phien='ocr_thon_mot', ngay=NGAY, ghi_chu=gc, dau=d, tao_luc=luc))

    def bc(db, ten, duong, kiem, po_=None, cac=None):
        return M.Report(dia_ban_id=db, phien_ocr_id=po_.id if po_ else None, cac_phien=cac or [], ten=ten, duong_dan=duong, tep_id=tep['bc'].id,
                        tham_so={'pham_vi': 'tat-ca'}, kiem=kiem, nguoi_tao_id=admin)
    drive = {'trang_thai': 'xong', 'id': 'thu_muc_1', 'so_tep': 3, 'tong': 3, 'thieu': ['a', 'b'], 'loi': None}
    p.add_all([bc(a, 'bc1.xlsx', bc1, {'dong': 5, 'ho_so': {'A2': {}}, 'drive': drive}, p1),
               bc(a, 'BC gom.xlsx', bc0, {'dong': 7, 'ho_so': {'A2': {}, 'X9': {}}, 'pham_vi': 'tat-ca', 'drive': {'trang_thai': 'cho', 'tong': 2.5},
                                          'thong_bao': {'tep_id': tep['bc'].id, 'ten': 'TB.docx', 'ho_so': 1, 'cap': [{'so': 3}]},
                                          'xuat_ho_so': {'tep_id': tep['bc'].id, 'ten': 'BC gom_ho_so', 'cach': 'chung', 'so_tep': 2}},
                  cac=['ocr_thon_mot', 'ddk_thon_mot']),
               bc(a, 'gom 2.xlsx', 'bao_cao_ocr/gom 2.xlsx', {'drive': {'trang_thai': 'loi', 'id': 'x'}}),
               bc(a, 'gom 3.xlsx', 'bao_cao_ocr/gom 3.xlsx', {'drive': None, 'kiem_cong_thuc': {'dat': True}}),
               bc(a, 'gom 4.xlsx', 'bao_cao_ocr/gom 4.xlsx', {'drive': {'trang_thai': 'xong', 'id': '', 'loi': 'Hết hạn', 'thieu': []}}),
               bc(b, 'b.xlsx', 'bao_cao_ocr/b.xlsx', {'drive': drive}),
               bc(c, 'c.xlsx', 'bao_cao_ocr/c.xlsx', {'drive': {'trang_thai': 'cho', 'thieu': 'ab'}})])
    return {k[1] if k[0] == a else f'{k[1]}@{"b" if k[0] == b else "c"}': v.id for k, v in po.items()}


@pytest.fixture(scope='module')
def du(may):  # noqa: F811
    """{'a', 'b', 'c': id địa bàn, 'po': {mã phiên: id}}; nhân viên xem được a (c chỉ admin). Xóa khi xong."""
    with may.nha_may.begin() as p:
        dbs = [M.Locality(ma=f'kc/bgkt_{k}_{secrets.token_hex(4)}', ten_tinh='Tỉnh', ten_xa=f'Xã {k}') for k in 'abc']
        p.add_all(dbs)
        p.flush()
        a, b, c = (d.id for d in dbs)
        p.add(M.LocalityPermission(nguoi_dung_id=may.nguoi['nv']['nd'], dia_ban_id=a, vai='xem'))
        _gieo_kiem_trung(p, a, b)
        po = _gieo_bao_cao(p, a, b, c, may.nguoi['admin']['nd'])
    yield {'a': a, 'b': b, 'c': c, 'po': po}
    with may.nha_may.begin() as p:
        http_that.cho_xoa_nhat_ky(p)
        for d in (a, b, c):
            p.execute(text('DELETE FROM nhat_ky WHERE dia_ban_id = :d'), {'d': d})
            p.execute(text('DELETE FROM dia_ban WHERE id = :d'), {'d': d})


def _so_hai(may, duong, dau, ben, ma, byte=True, **kw):  # noqa: F811
    """byte=False: chỉ so JSON + thứ tự khóa — danh sách báo cáo chép nguyên văn JSONB lồng (`tham_so`, khoảng trắng sau `:`) như GET
    /phien-ocr/{id}/bao-cao đã chuyển trước đó."""
    tl = [may.py.get(duong, headers=dau, **kw), may.rs.get(duong, headers=dau, **kw)]
    lech = so_cua.so(*tl) + (['byte'] if byte and tl[0].status_code != 500 and tl[0].content != tl[1].content else [])
    ai = tl[1].headers.get('x-banin-cua', 'python')
    assert not lech and ai == ben and tl[0].status_code == ma, (duong, lech, ai, tl[0].status_code, tl[0].text[:400], tl[1].text[:400])
    return tl[0]


# ------------------------------------------------------------------------------------------------------------ kiểm trùng GET
CA_GET = [
    *[(q, 'rust', 200) for q in ({'ma': 'cs300012'}, {'ma': ' CS  300012 '}, {'ma': 'CS 3000123'}, {'ma': 'AB 999'}, {'to_thua': '12/45'},
                                  {'to_thua': 'tờ 12 thửa 045'}, {'to_thua': '12a/3'}, {'to_thua': '0/0'}, {'ma': 'CS 300012', 'to_thua': '12-45'},
                                  {'ma': 'CS 700001'}, {'ma': 'CS 700001', 'bo_qua_don': '999999999', 'bo_qua_tn': '1'}, {'ma': 'x%_1'})],
    *[(q, 'rust', 422) for q in ({}, {'ma': '   '}, {'to_thua': 'abc'}, {'cccd': CCCD}, {'ma': 'a', 'cccd': ''}, {'ma': '.'})],
    *[(q, 'python', m) for q, m in (({'ma': 'x' * 101}, 422), ({'bo_qua_don': '0', 'ma': 'a'}, 422), ({'bo_qua_tn': 'x', 'ma': 'a'}, 422),
                                     ({'ma': 'AB ²'}, 200), ({'to_thua': '١٢/٣'}, 200), ({'to_thua': '1/1' * 14}, 422))],
]


@pytest.mark.parametrize('q, ben, ma', CA_GET, ids=[f'{i}-{c[0]}'[:40] for i, c in enumerate(CA_GET)])
def test_kiem_trung_get_trung_ban_python(may, du, q, ben, ma):  # noqa: F811
    _so_hai(may, f'/api/v1/dia-ban/{du["a"]}/kiem-trung', _h(may.nguoi['nv']), ben, ma, params=q)


def test_kiem_trung_get_khong_phan_biet_bo_qua_va_lap(may, du):  # noqa: F811
    dau = _h(may.nguoi['nv'])
    a = du['a']
    _so_hai(may, f'/api/v1/dia-ban/{a}/kiem-trung?ma=a&ma=b', dau, 'python', 200)
    _so_hai(may, f'/api/v1/dia-ban/{a}/kiem-trung?cccd', dau, 'rust', 422)
    # bỏ qua đúng đơn / hồ sơ đang mở (id thật của bản Python)
    j = may.py.get(f'/api/v1/dia-ban/{a}/kiem-trung', params={'ma': 'CS 700001'}, headers=dau).json()
    g = {n['ma']: n for n in j['nhom']}
    assert (len(g['tiep_nhan']['ds']), g['tiep_nhan']['con_nua']) == (8, True) and len(g['nhap_don']['ds']) == 1
    q = {'ma': 'CS 700001', 'bo_qua_don': g['nhap_don']['ds'][0]['id'], 'bo_qua_tn': g['tiep_nhan']['ds'][0]['id']}
    j = _so_hai(may, f'/api/v1/dia-ban/{a}/kiem-trung', dau, 'rust', 200, params=q).json()
    g = {n['ma']: n for n in j['nhom']}
    assert g['nhap_don']['ds'] == [] and (len(g['tiep_nhan']['ds']), g['tiep_nhan']['con_nua']) == (8, True)


@pytest.mark.parametrize('ai, dia_ban, ma', [('admin', 'b', 200), ('nv', 'b', 403), ('nv3', 'a', 403), ('tho', 'a', 403), (None, 'a', 401),
                                             ('nv', 'khong', 404)])
def test_kiem_trung_quyen_trung_ban_python(may, du, ai, dia_ban, ma):  # noqa: F811
    db = {'a': du['a'], 'b': du['b'], 'khong': 999999999}[dia_ban]
    _so_hai(may, f'/api/v1/dia-ban/{db}/kiem-trung', _h(may.nguoi[ai]) if ai else {}, 'rust', ma, params={'ma': 'CS 300012'})


def test_kiem_trung_ket_qua_dung_nhu_mong(may, du):  # noqa: F811
    """Bản Rust thật sự ra kết quả (không trùng nhau vì cùng rỗng)."""
    j = may.rs.get(f'/api/v1/dia-ban/{du["a"]}/kiem-trung', params={'ma': 'cs300012', 'to_thua': '12/45'}, headers=_h(may.nguoi['nv'])).json()
    g = {n['ma']: n for n in j['nhom']}
    assert j['khoa'] == {'ma': 'cs300012', 'to_thua': ['12', '45']}
    assert [x['nhan'] for x in g['tiep_nhan']['ds']] == ['CS 300012', 'cs300012']
    assert {x['nhan']: x['khop'] for x in g['nhap_don']['ds']}['Nguyễn Văn Đức'] == ['ma']
    assert {x['dong']: x['khop'] for x in g['ra_soat_ocr']['ds']}['CS 300012#1'] == ['ma', 'to_thua']
    assert [(x['ma_to_thua'], x['khop']) for x in g['so_theo_doi']['ds']] == [('12_45', ['ma', 'to_thua']), ('12_46', ['ma'])]
    assert [(x['dong'], x['khop']) for x in g['da_lam']['ds']] == [(5, ['ma', 'to_thua']), (6, ['to_thua'])]


# ------------------------------------------------------------------------------------------------------------ kiểm trùng POST
def _nhat_ky_cccd(may):  # noqa: F811
    with may.nha_may.begin() as p:
        return [tuple(r) for r in p.execute(text(
            "SELECT nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau FROM nhat_ky"
            " WHERE hanh_dong = 'tim_cccd' ORDER BY id"))]


@pytest.fixture(scope='module')
def cua_ghi(may):  # noqa: F811
    """Cửa thứ hai bật mọi tuyến ghi (POST kiem-trung)."""
    c = may.bat_cua(BANIN_CUA_TAT='rust ghi *')
    kh = httpx.Client(base_url=c.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    yield kh
    kh.close()


CA_POST = [
    *[(t, 'rust', 200) for t in ({'cccd': CCCD}, {'cccd': '001 234.567-890'}, {'cccd': ' 123456789 '}, {'ma': 'CS 300012', 'cccd': CCCD, 'to_thua': '12/45'},
                                 {'ma': 'cs300012'}, {'to_thua': '12/45', 'bo_qua_don': None, 'bo_qua_tn': None, 'khac': 1}, {'cccd': '', 'ma': 'M1'})],
    *[(t, 'rust', 422) for t in ({}, {'ma': '   '}, {'to_thua': 'abc'}, {'cccd': '12345'}, {'cccd': CCCD + '1'}, {'cccd': 'abcdefghijkl'},
                                 {'ma': 1}, {'ma': 'x' * 101}, {'cccd': '1' * 41})],
    *[(t, 'python', m) for t, m in (({'cccd': CCCD, 'bo_qua_don': 0}, 422), ({'ma': 'a', 'bo_qua_tn': '5'}, 200), ({'cccd': '１２３４５６７８９'}, 200),
                                     ({'ma': 'a', 'bo_qua_don': True}, 200), ({'ma': 'AB ²'}, 200))],
]


@pytest.mark.parametrize('than, ben, ma', CA_POST, ids=[f'{i}-{c[0]}'[:40] for i, c in enumerate(CA_POST)])
def test_kiem_trung_post_trung_ban_python_ca_nhat_ky(may, du, cua_ghi, than, ben, ma):  # noqa: F811
    duong, dau = f'/api/v1/dia-ban/{du["a"]}/kiem-trung', _h(may.nguoi['nv'])
    n0 = _nhat_ky_cccd(may)
    a = may.py.post(duong, json=than, headers=dau)
    n1 = _nhat_ky_cccd(may)
    b = cua_ghi.post(duong, json=than, headers=dau)
    n2 = _nhat_ky_cccd(may)
    lech = so_cua.so(a, b) + (['byte'] if a.content != b.content else [])
    assert not lech and b.headers.get('x-banin-cua', 'python') == ben and a.status_code == ma, (lech, b.headers.get('x-banin-cua'), a.text[:300], b.text[:300])
    them_py, them_rs = n1[len(n0):], n2[len(n1):]
    assert them_py == them_rs and len(them_py) == (1 if ma == 200 and than.get('cccd', '').strip() else 0), (them_py, them_rs)
    assert CCCD not in str(them_rs)


@pytest.mark.parametrize('ai, dia_ban, ma', [('nv', 'b', 403), (None, 'a', 401), ('nv', 'khong', 404), ('admin', 'b', 200)])
def test_kiem_trung_post_quyen(may, du, cua_ghi, ai, dia_ban, ma):  # noqa: F811
    db = {'a': du['a'], 'b': du['b'], 'khong': 999999999}[dia_ban]
    duong, dau = f'/api/v1/dia-ban/{db}/kiem-trung', _h(may.nguoi[ai]) if ai else {}
    a, b = may.py.post(duong, json={'cccd': CCCD}, headers=dau), cua_ghi.post(duong, json={'cccd': CCCD}, headers=dau)
    assert not so_cua.so(a, b) and a.status_code == ma and b.headers.get('x-banin-cua') == 'rust', (a.text[:300], b.text[:300])


# ------------------------------------------------------------------------------------------------------------ Bước 5: bàn giao, (cả xã), Drive
def test_ban_giao_cua_phien_trung_ban_python(may, du):  # noqa: F811
    nv, admin, po = _h(may.nguoi['nv']), _h(may.nguoi['admin']), du['po']
    p1 = po['ocr_thon_mot']
    j = _so_hai(may, f'/api/v1/phien-ocr/{p1}/ban-giao', nv, 'rust', 200).json()
    tt = {h['ma']: h['tinh_trang'] for h in j['ho_so']}
    assert tt == {'A1': 'cho_ban_giao', 'A2': 'da_ban_giao', 'A3': 'sua_sau_ban_giao', 'A4': 'da_ban_giao', 'A5': 'loai_bo', 'A6': 'chua_kiem',
                  'A 7': 'cho_ban_giao', 'a2': 'sua_sau_ban_giao'}, tt
    assert j['ho_so_kem']['tat-ca'] == {'so_tep': 4, 'co': 2 * 3 + 5 * 5 + 3 * 7 + 2 * 11} and j['tong']['ma_sua'] == ['A3', 'a2']
    for q in ('?bang=ra_soat_cu_1.xlsx', '?bang=ra_soat.xlsx', '?bang='):
        _so_hai(may, f'/api/v1/phien-ocr/{p1}/ban-giao{q}', nv, 'rust', 200)
    _so_hai(may, f'/api/v1/phien-ocr/{p1}/ban-giao?bang=khong.xlsx', nv, 'rust', 404)
    _so_hai(may, f'/api/v1/phien-ocr/{po["ocr_thon_hai"]}/ban-giao', nv, 'rust', 200)          # không có ra_soat.xlsx: bảng đầu tiên
    _so_hai(may, f'/api/v1/phien-ocr/{po["ocr_thon_ba"]}/ban-giao', nv, 'rust', 404)          # phiên không có bảng nào
    _so_hai(may, f'/api/v1/phien-ocr/{po["ddk_thon_mot"]}/ban-giao', nv, 'rust', 200)
    _so_hai(may, f'/api/v1/phien-ocr/{po["ocr_b@b"]}/ban-giao', nv, 'rust', 403)
    _so_hai(may, f'/api/v1/phien-ocr/{po["ocr_b@b"]}/ban-giao', admin, 'rust', 404)
    _so_hai(may, '/api/v1/phien-ocr/999999999/ban-giao', nv, 'rust', 404)
    _so_hai(may, f'/api/v1/phien-ocr/{p1}/ban-giao', {}, 'rust', 401)
    _so_hai(may, f'/api/v1/phien-ocr/{p1}/ban-giao?bang=a&bang=ra_soat.xlsx', nv, 'python', 200)
    # nhường: bảng cũ thiếu cột (ô lấy từ JSON hồ sơ), manifest không phải dict (bản Python lỗi 500)
    _so_hai(may, f'/api/v1/phien-ocr/{po["ocr_thon_mot@c"]}/ban-giao', admin, 'python', 200)
    _so_hai(may, f'/api/v1/phien-ocr/{po["ocr_list@c"]}/ban-giao', admin, 'python', 500)


def test_bao_cao_gom_trung_ban_python(may, du):  # noqa: F811
    nv, admin = _h(may.nguoi['nv']), _h(may.nguoi['admin'])
    j = _so_hai(may, f'/api/v1/dia-ban/{du["a"]}/bao-cao-gom', nv, 'rust', 200, byte=False).json()
    thon = {t['ten']: t for t in j['thon']}
    assert list(thon) == ['Thôn Một', 'Thôn Hai', 'Thôn Ba', 'Thôn?', 'Thôn Năm', 'Thôn Sáu']
    assert thon['Thôn Một']['ocr']['tong'] == 9 and thon['Thôn Một']['ddk']['da_kiem'] == 1
    assert thon['Thôn Hai']['ocr']['loi'] and thon['Thôn Ba']['ocr'] is None and thon['Thôn?'] == {'ten': 'Thôn?', 'ocr': None, 'ddk': None}
    assert thon['Thôn Năm']['ocr']['canh_bao'].startswith('Phiên này đang chờ') and thon['Thôn Sáu']['ocr'] is None
    assert [b['ten'] for b in j['bao_cao']] == ['gom 4.xlsx', 'gom 3.xlsx', 'gom 2.xlsx', 'BC gom.xlsx'] and j['bao_cao'][-1]['ban_giao']['so_ho_so'] == 2
    _so_hai(may, f'/api/v1/dia-ban/{du["b"]}/bao-cao-gom', nv, 'rust', 403)
    _so_hai(may, f'/api/v1/dia-ban/{du["b"]}/bao-cao-gom', admin, 'rust', 200, byte=False)
    _so_hai(may, '/api/v1/dia-ban/999999999/bao-cao-gom', admin, 'rust', 404)
    _so_hai(may, f'/api/v1/dia-ban/{du["c"]}/bao-cao-gom', admin, 'python', 200)        # thôn có bảng cũ thiếu cột


def test_ban_giao_drive_trung_ban_python(may, du):  # noqa: F811
    nv, admin = _h(may.nguoi['nv']), _h(may.nguoi['admin'])
    j = _so_hai(may, f'/api/v1/dia-ban/{du["a"]}/ban-giao-drive', nv, 'rust', 200).json()
    assert j['bat'] is False and sorted(x['trang_thai'] for x in j['bao_cao'].values()) == ['cho', 'xong', 'xong']
    _so_hai(may, f'/api/v1/dia-ban/{du["b"]}/ban-giao-drive', nv, 'rust', 403)
    _so_hai(may, '/api/v1/dia-ban/999999999/ban-giao-drive', nv, 'rust', 404)
    _so_hai(may, f'/api/v1/dia-ban/{du["c"]}/ban-giao-drive', admin, 'python', 200)     # thieu là chữ: len() của chuỗi
    # máy chủ có nối Drive (token giả — tuyến không gọi Google): bat = true ở cả hai bản
    token = may.tm / 'token_gia.json'
    token.write_text('{}', encoding='utf-8')
    ch = replace(may.cau_hinh, drive_token=str(token))
    cong = may.cum.cong(ch)
    c = Cua(cong, http_that.bien_may_chu(ch, may.tm), may.tm / 'cua_drive.log')
    may.ds_cua.append(c)
    duong = f'/api/v1/dia-ban/{du["a"]}/ban-giao-drive'
    with httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as py, \
            httpx.Client(base_url=c.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
        a, b = py.get(duong, headers=nv), rs.get(duong, headers=nv)
    assert not so_cua.so(a, b) and a.content == b.content and b.headers.get('x-banin-cua') == 'rust' and a.json()['bat'] is True, (a.text, b.text)
