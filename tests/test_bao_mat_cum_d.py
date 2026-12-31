"""Cụm D (#1029/#1034): chỗ thân lớn đồng thời, header lỗi sớm + Cache-Control JSON, parity cửa Rust."""
import asyncio
import json
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent


def _chay(lop, duong='/api/v1/thu', dau=(), than=b'{}'):
    gui = []

    async def nhan():
        return {'type': 'http.request', 'body': than, 'more_body': False}

    async def gui_di(tin):
        gui.append(tin)

    scope = {'type': 'http', 'method': 'POST', 'path': duong, 'client': ('1.2.3.4', 1),
             'headers': [(k.lower().encode(), v.encode()) for k, v in dau]}
    asyncio.run(lop(scope, nhan, gui_di))
    dau_tra = {k.decode(): v.decode() for k, v in gui[0]['headers']}
    return gui[0]['status'], dau_tra, json.loads(gui[1]['body'])


def _lop():
    from trung_tam.bao_mat import SecurityLayer

    async def app(scope, receive, send):
        await receive()
        than = b'{"ok": true}'
        await send({'type': 'http.response.start', 'status': 200,
                    'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(than)).encode())]})
        await send({'type': 'http.response.body', 'body': than})

    return SecurityLayer(app)


def test_than_lon_het_cho_503_va_header_loi_du():
    from trung_tam import bao_mat
    lop = _lop()
    lon = str(bao_mat.CAP_NO_SIGN_IN + 1)
    # Authorization giả nâng trần nhưng không qua được trần chỗ đồng thời
    lop._large_bodies = bao_mat.NUMBER_BODY_BIG
    status, dau, than = _chay(lop, dau=[('Authorization', 'Bearer gia'), ('Content-Length', lon)])
    assert status == 503 and than['ma'] == 'qua_tai' and 'retry-after' in dau
    for ten, gt in [('x-content-type-options', 'nosniff'), ('referrer-policy', 'same-origin'),
                    ('cross-origin-opener-policy', bao_mat.COOP), ('cross-origin-resource-policy', bao_mat.CORP),
                    ('cache-control', 'no-store')]:
        assert dau[ten] == gt
    # thân nhỏ không cần chỗ; còn chỗ thì thân lớn qua và chỗ được nhả sau trả lời
    assert _chay(lop, dau=[('Content-Length', '2')])[0] == 200
    lop._large_bodies = 0
    assert _chay(lop, dau=[('Authorization', 'Bearer gia'), ('Content-Length', lon)])[0] == 200
    assert lop._large_bodies == 0
    # 413 sớm (không đăng nhập, vượt 1 MB) cũng đủ header như lỗi tuyến
    status, dau, than = _chay(lop, dau=[('Content-Length', lon)])
    assert status == 413 and than['ma'] == 'qua_lon' and dau['cache-control'] == 'no-store'
    assert dau['cross-origin-resource-policy'] == bao_mat.CORP
    # Cửa Rust đếm cùng trần đồng thời ở cửa vào (#1029): tuyến Rust xử lý trực tiếp không qua LopBaoMat,
    # hằng hai bản phải khớp nhau — đổi một phía thì test này báo.
    than_lon = (GOC / 'rust/crates/may_chu/src/than_lon.rs').read_text(encoding='utf-8')
    assert f'SO_THAN_LON: usize = {bao_mat.NUMBER_BODY_BIG};' in than_lon
    assert f'TRAN_THAN: u64 = {bao_mat.CAP_BODY // (1024 * 1024)} * 1024 * 1024;' in than_lon
    assert bao_mat.CAP_NO_SIGN_IN == 1024 * 1024
    assert 'TRAN_KHONG_DANG_NHAP: u64 = 1024 * 1024;' in than_lon
    lib = (GOC / 'rust/crates/may_chu/src/lib.rs').read_text(encoding='utf-8')
    assert 'than_lon::vao(&app, yeu_cau)' in lib and 'boc_tra_loi(&app, &dau, tl)' in lib
    tra_loi = (GOC / 'rust/crates/may_chu/src/tra_loi.rs').read_text(encoding='utf-8')
    assert '"ma": "qua_tai", "thu_lai_sau": 3' in tra_loi and 'RETRY_AFTER' in tra_loi


def test_json_api_no_store_va_cua_rust_parity():
    from trung_tam import bao_mat
    status, dau, _ = _chay(_lop(), dau=[('Content-Length', '2')])
    assert status == 200 and dau['cache-control'] == 'no-store'
    assert dau['cross-origin-opener-policy'] == bao_mat.COOP
    rs = (GOC / 'rust/crates/may_chu/src/tra_loi.rs').read_text(encoding='utf-8')
    # lỗi cửa Rust đi qua cùng gan_du với trả lời tuyến: Referrer/COOP/CORP/Cache-Control/x-banin-cua
    assert rs.count('gan_du(app, &mut tl)') == 3
    for dau_rs in ('REFERRER_POLICY', 'CACHE_CONTROL', '"no-store"', 'HEADER_CUA'):
        assert dau_rs in rs


    # JSON qua đường tệp (tep::ra) cũng phải no-store như bao_mat — sót chỗ này
    # làm 39 test parity đỏ ở Kiểm tổng #708 (lỗi/JSON của tuyến tệp thiếu header)
    tep = (GOC / 'rust/crates/may_chu/src/tep/mod.rs').read_text(encoding='utf-8')
    assert 'starts_with(b"application/json")' in tep and 'header::CACHE_CONTROL' in tep
