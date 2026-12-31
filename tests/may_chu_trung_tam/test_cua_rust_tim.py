"""Tìm toàn cục của bảng lệnh Ctrl K qua cửa Rust (rust/crates/may_chu/src/tuyen/tim.rs) trả lời trùng từng byte bản Python
(GET /api/v1/dia-ban/{id}/tim?q= — trung_tam/tim.py, routers/tim.py).

Hai địa bàn tạm (nhân viên chỉ được xem địa bàn đầu) gieo hồ sơ Tiếp nhận, đơn, dòng rà soát, dòng sổ theo dõi; mỗi chuỗi gõ gọi một lần
thẳng Python rồi một lần qua cửa, so mã, header, thân JSON (so_cua.so) và từng byte, kèm bên trả lời mong đợi: ba kiểu truy vấn (mã, tờ–thửa,
tên có / không dấu, chữ NFD, nhiều từ), nhóm rỗng, quá giới hạn mỗi nhóm (`con_nua`), hồ sơ / đơn đã hủy, ký tự đặc biệt của biểu thức
chính quy / LIKE, người không quyền / địa bàn khác / không có, chuỗi dưới 2 ký tự; ca bản Rust phải nhường Python. Bỏ qua khi chưa dựng nhị
phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import secrets
import unicodedata
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam import theo_doi as TD
from trung_tam import tiep_nhan as TN
from trung_tam import tim as TIM

from . import http_that, so_cua
from .test_cua_rust import _h, may  # noqa: F401 — may: fixture máy chủ Python + cửa Rust

NGAY = date(2026, 11, 20)
N = TIM.PER_GROUP


def _khoa(ma):
    return TN.error()[0].dossier_code_key(ma)


def _gieo(p, a, b):
    """Dữ liệu giả của hai địa bàn tạm a (nhân viên xem được), b (không)."""
    def tn(db, ma, tt='cho_chuyen', ngay=NGAY, thon='Thôn Một'):
        return M.IntakeDossier(dia_ban_id=db, ngay=ngay, thon=thon, ma=ma, khoa_ma=_khoa(ma) if ma else None, trang_thai=tt)

    def don(db, ma, ho_ten, form=None, mau='nn1', tt='da_luu', nguon='may_tinh', ngay=NGAY):
        return M.RegistrationForm(dia_ban_id=db, ma_khach=f'k-{secrets.token_hex(6)}', ma=ma, khoa_ma=_khoa(ma), thon='Thôn Một', ho_ten=ho_ten, mau=mau,
                         form=form or {}, ngay_luu=ngay, trang_thai=tt, nguon=nguon)

    def thua(to, so):
        return {'than': {'mau': 'nn1', 'du_lieu': {'to': to, 'thua': so}}}

    def so(db, ma_to_thua, thu_tu, tab='THEO DÕI', **cot):
        to, _, th = ma_to_thua.partition('_')
        dong = {'Mã tờ-thửa': ma_to_thua, 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': th, **cot}
        return M.ParcelTracking(dia_ban_id=db, tab=tab, ma_to_thua=ma_to_thua, thu_tu=thu_tu, **TD._row_values(dong))

    nfd = unicodedata.normalize('NFD', 'Lê Thị Hoà')
    p.add_all([tn(a, 'CS 3000123'), tn(a, 'CS 300012', 'da_chuyen', NGAY - timedelta(days=2)), tn(a, 'CS 300012', 'huy'), tn(a, 'AB 111111', 'dang_chup'),
               tn(a, 'X 50%_1', 'trung', thon=''), tn(a, 'AB 1(2).3', 'loi_chuyen'), tn(a, None, 'dang_chup'), tn(a, 'cs300012', 'cho_chuyen', NGAY - timedelta(days=1)),
               *[tn(a, f'CS {500000 + i}', ngay=NGAY - timedelta(days=i % 3)) for i in range(N + 3)], *[tn(a, f'DD {600000 + i}') for i in range(N)],
               tn(b, 'CS 300012')])
    p.add_all([don(a, 'CS 300012', 'Nguyễn Văn Đức'), don(a, 'CS 300012', 'Đơn đã hủy', tt='huy'), don(a, 'CS 300012', '', ngay=NGAY - timedelta(days=1)),
               don(a, 'M2', 'Trần Văn Đức', tt='da_chuyen'), don(a, 'M3', nfd), don(a, 'M4', 'Lê (Văn) A.B'), don(a, 'M5', 'Nguyễn_Văn%'),
               don(a, 'M6', 'Đơn một thửa', thua('12', '45')), don(a, 'M7', 'Đơn nhiều thửa', {'than': {'mau': 'nnN', 'du_lieu': {
                   'cac_thua': [{'to': '7', 'thua': '8'}, {'to': '12', 'thua': '45'}]}}}, mau='nnN'),
               don(a, 'M8', 'Đơn điện thoại', {'form': {'parcel': {'sheet': 12, 'number': 45}}}, nguon='dien_thoai'),
               don(a, 'M9', 'Thửa khác', thua('12', '456')), don(a, 'M10', 'Tờ khác', thua('45', '12')), don(a, 'M11', 'Tờ chữ', thua('12a', '3')),
               *[don(a, f'P {i}', 'Phạm Văn Sắc', ngay=NGAY - timedelta(days=i)) for i in range(N + 1)],
               don(b, 'CS 300012', 'Nguyễn Văn Đức'), don(b, 'M6', 'Xã B', thua('12', '45'))])
    po = [M.OcrSession(dia_ban_id=d, ma=ma, manifest=mf) for d, ma, mf in (
        (a, 'ocr_thon_mot', {'don_vi': 'Thôn Một'}), (a, 'ocr_khong', None), (a, 'ddk_so', {'don_vi': 5}), (b, 'ocr_b', {'don_vi': 'B'}))]
    p.add_all(po)
    p.flush()

    def rs(i, ma, n, tt='Chưa kiểm', **gt):
        return M.ReviewRow(phien_ocr_id=po[i].id, bang='ra_soat.xlsx', ma_dong=f'{ma}#{n}', ma_ho_so=ma, trang_thai=tt, gia_tri=gt)
    p.add_all([rs(0, 'CS 300012', 1, C='CS 300012', H='Nguyễn Văn Đức', V='12', W='45'), rs(0, 'HS khac', 1, 'Đã kiểm', C='cs300012', H='Trần Thị B'),
               rs(1, 'HS2', 1, H='Người khác', O='nguyễn văn đức', T='012', U='45'), rs(1, 'HS3', 1, V=12, W=45), rs(2, 'HS4', 1, 'Loại bỏ', H='', O='',
                                                                                                                  V='12', W='46'),
               rs(2, 'X 50%_1', 1, C='x 50%_1', H='Lê (Văn) A.B'), rs(0, 'HS5', 1, H='Nguyễn Thị Mai', V=' 0 ', W='0'),
               *[rs(1, f'PS{i}', 1, H='Phạm Văn Sắc') for i in range(N + 2)],
               rs(3, 'CS 300012', 1, C='CS 300012', H='Nguyễn Văn Đức')])
    p.add_all([so(a, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012', 'Thông tin chủ': 'Nguyễn Văn Đức'}), so(a, '12_456', 1),
               so(a, '112_45', 2, **{'Chủ sử dụng xác minh': 'Trần Văn Đức', 'Thông tin chủ': 'Ai Khác'}), so(a, '7_8', 3, **{'Ghi chú': 'a.b (x)'}),
               so(a, '12a_3', 4), so(a, '1_1', 0, 'HỒ SƠ OCR', **{'Thông tin chủ': 'NGUYỄN VĂN ĐỨC', 'Hồ sơ GCN/GT': 'X 50%_1'}),
               *[so(a, f'2_{i}', 10 + i, **{'Thông tin chủ': 'Phạm Văn Sắc'}) for i in range(1, N + 2)],
               so(b, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012', 'Thông tin chủ': 'Nguyễn Văn Đức'})])


@pytest.fixture(scope='module')
def hai(may):  # noqa: F811
    """(id địa bàn a, id địa bàn b) đã gieo; xóa khi xong."""
    with may.nha_may.begin() as p:
        a, b = (M.Locality(ma=f'kc/tim_{k}_{secrets.token_hex(4)}', ten_tinh='Tỉnh', ten_xa=f'Xã {k}') for k in 'ab')
        p.add_all([a, b])
        p.flush()
        p.add(M.LocalityPermission(nguoi_dung_id=may.nguoi['nv']['nd'], dia_ban_id=a.id, vai='xem'))
        _gieo(p, a.id, b.id)
        ids = (a.id, b.id)
    yield ids
    with may.nha_may.begin() as p:
        http_that.cho_xoa_nhat_ky(p)
        for d in ids:
            p.execute(text('DELETE FROM nhat_ky WHERE dia_ban_id = :d'), {'d': d})
            p.execute(text('DELETE FROM dia_ban WHERE id = :d'), {'d': d})


NFD = unicodedata.normalize('NFD', 'nguyễn đức')
# (chuỗi gõ — đã mã hóa URL thì bắt đầu bằng '?', bên trả lời, mã mong)
CA_A = [
    # mã GCN: hoa thường, khoảng trắng, một phần, đã hủy không ra, giới hạn mỗi nhóm, ký tự đặc biệt của LIKE / biểu thức chính quy
    *[(q, 'rust', 200) for q in ('cs300012', 'CS 300012', ' cs  300012 ', '300012', 'cs 5000', 'dd 6000', 'X 50%_1', '50%', '%1', '_1', '0%_', '1(2).3',
                                 'AB 1(2).3', '(2)', '\\1', 'a/1', '1/', '99999999', 'M1', 'p 1')],
    # tờ–thửa
    *[(q, 'rust', 200) for q in ('12/45', 'tờ 12 thửa 45', 'TO 12 THUA 45', '12-45', '12_45', '012/045', '7/8', '0/0', '12a/3', '12 , - 45',
                                 'tờ12thửa45', '99/99', '00012/45')],
    # tên: không dấu / có dấu / NFD / nhiều từ / một từ / ký tự đặc biệt / không có gì khớp / không còn chữ sau khi bỏ dấu
    *[(q, 'rust', 200) for q in ('nguyen duc', 'NGUYỄN ĐỨC', 'Nguyễn   Đức', NFD, 'hoa', 'van duc', 'pham sac', 'lê (văn)', 'a.b', '%%', '_x', 'đ.(\\',
                                 'x%y', '\\\\', '..', 'zz khong co', 'văn%', 'nguyen_van', '(x)', '[a]', 'a|b', '^ab', 'ab$', '́́', 'ab',
                                 'x' * 100)],
    # dưới 2 ký tự
    *[(q, 'rust', 422) for q in ('', 'a', '  a  ', '　a ')],
    # nhường Python: quá dài, chữ số ngoài ASCII, chữ ngoài ASCII sau khi bỏ dấu, NUL
    ('x' * 101, 'python', 422), ('AB ²', 'python', 200), ('١٢/٣', 'python', 200), ('Ølsen ab', 'python', 200), ('日本', 'python', 200),
    ('ab\x00', 'python', 500), ('?q=ab&q=cs300012', 'python', 200), ('?q=%FF%FE', 'python', 200),
]


@pytest.mark.parametrize('q, ben, ma', CA_A, ids=[f'{i}-{c[0][:24]!r}' for i, c in enumerate(CA_A)])
def test_tim_trung_ban_python(may, hai, q, ben, ma):  # noqa: F811
    a, _ = hai
    duong = f'/api/v1/dia-ban/{a}/tim' + (q if q.startswith('?') else '')
    kw = {} if q.startswith('?') else {'params': {'q': q}}
    dau = _h(may.nguoi['nv'])
    tl = [may.py.get(duong, headers=dau, **kw), may.rs.get(duong, headers=dau, **kw)]
    lech = so_cua.so(*tl) + (['byte'] if tl[0].status_code != 500 and tl[0].content != tl[1].content else [])
    assert not lech and tl[1].headers.get('x-banin-cua', 'python') == ben and tl[0].status_code == ma, (
        lech, tl[1].headers.get('x-banin-cua'), tl[0].status_code, tl[0].text[:300], tl[1].text[:300])


def test_ket_qua_dung_nhu_mong(may, hai):  # noqa: F811
    """Bản Rust thật sự ra kết quả (không trùng nhau vì cùng rỗng): nhóm, thứ tự, con_nua, đã hủy, địa bàn khác."""
    a, _ = hai
    dau = _h(may.nguoi['nv'])

    def nhom(q):
        r = may.rs.get(f'/api/v1/dia-ban/{a}/tim', params={'q': q}, headers=dau)
        assert r.headers.get('x-banin-cua') == 'rust', q
        j = r.json()
        assert [n['ma'] for n in j['nhom']] == list(TIM.GROUP)
        return j['kieu'], {n['ma']: n for n in j['nhom']}
    kieu, g = nhom('cs300012')
    assert kieu == 'ma' and [x['nhan'] for x in g['tiep_nhan']['ds']] == ['cs300012', 'CS 300012', 'CS 3000123']
    assert [x['nhan'] for x in g['nhap_don']['ds']] == ['Nguyễn Văn Đức', 'CS 300012']
    assert [x['dong'] for x in g['ra_soat_ocr']['ds']] == ['CS 300012#1', 'HS khac#1']
    assert g['ra_soat_ocr']['ds'][0]['phu'] == 'CS 300012 · Rà soát Thôn Một · Chưa kiểm'
    assert [(x['tab'], x['nhan']) for x in g['so_theo_doi']['ds']] == [('THEO DÕI', 'Tờ 12 thửa 45')]
    _, g = nhom('cs 5000')
    assert (len(g['tiep_nhan']['ds']), g['tiep_nhan']['con_nua']) == (N, True)
    _, g = nhom('dd 6000')
    assert (len(g['tiep_nhan']['ds']), g['tiep_nhan']['con_nua']) == (N, False)
    kieu, g = nhom('tờ 12 thửa 45')
    assert kieu == 'to_thua' and g['tiep_nhan']['ds'] == []
    assert {x['nhan'] for x in g['nhap_don']['ds']} == {'Đơn một thửa', 'Đơn nhiều thửa', 'Đơn điện thoại'}
    assert {x['dong'] for x in g['ra_soat_ocr']['ds']} == {'CS 300012#1', 'HS2#1', 'HS3#1'}
    kieu, g = nhom('pham sac')
    assert kieu == 'ten' and all((len(g[k]['ds']), g[k]['con_nua']) == (N, True) for k in ('nhap_don', 'ra_soat_ocr', 'so_theo_doi'))
    _, g = nhom('X 50%_1')
    assert [x['nhan'] for x in g['tiep_nhan']['ds']] == ['X 50%_1'] and [x['ma_to_thua'] for x in g['so_theo_doi']['ds']] == ['1_1']
    _, g = nhom('lê (văn)')
    assert [x['nhan'] for x in g['nhap_don']['ds']] == ['Lê (Văn) A.B']


@pytest.mark.parametrize('ai, dia_ban, q, ma', [
    ('admin', 'b', 'cs300012', 200), ('admin', 'b', '12/45', 200), ('admin', 'b', 'nguyen duc', 200), ('admin', 'a', 'pham sac', 200),
    ('nv', 'b', 'cs300012', 403), ('nv', 'b', 'a', 403), ('nv3', 'a', 'cs300012', 403), ('tho', 'a', 'cs300012', 403), (None, 'a', 'cs300012', 401),
    ('nv', 'khong', 'cs300012', 404), ('nv', 'khong', 'a', 404), ('admin', 'khong', '', 404),
])
def test_quyen_va_dia_ban_trung_ban_python(may, hai, ai, dia_ban, q, ma):  # noqa: F811
    db = {'a': hai[0], 'b': hai[1], 'khong': 999999999}[dia_ban]
    dau = _h(may.nguoi[ai]) if ai else {}
    tl = [k.get(f'/api/v1/dia-ban/{db}/tim', params={'q': q}, headers=dau) for k in (may.py, may.rs)]
    lech = so_cua.so(*tl) + (['byte'] if tl[0].content != tl[1].content else [])
    assert not lech and tl[0].status_code == ma and tl[1].headers.get('x-banin-cua') == 'rust', (lech, tl[0].text[:300], tl[1].text[:300])
