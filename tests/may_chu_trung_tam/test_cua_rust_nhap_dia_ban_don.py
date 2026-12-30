"""Ba tuyến ghi còn lại của danh sách đã làm / máy quản trị đẩy lên qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi: nhap_dia_ban.rs,
nhap_don_may.rs, da_lam_tep.rs) ghi CSDL đúng như máy chủ Python: khai báo địa bàn + thôn (PUT /nhap/dia-ban — so ba phía với bản sửa trên
web), sổ đơn của trang Nhập đơn trên máy (PUT /nhap/dia-ban/{id}/don) và ô Tổng hợp thửa đã xử lý của bản web (PUT /dia-ban/{id}/da-lam —
file Excel trong cây tệp thành danh sách đã làm).

Cùng cách so với test_cua_rust_nhap_con_lai.py: mỗi ca gieo lại CSDL + kho tệp (test_cua_rust_ghi_nhap._gieo_nhap, thêm đơn / nhật ký / file
Excel khi ca cần), gọi một lần thẳng Python rồi một lần qua cửa, so mã, header, thân (từng byte khi bỏ giờ) và ảnh chụp mọi bảng giữ id. Ca bản
Rust phải nhường có mong = 'python'. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import hashlib
import io
from datetime import date, datetime, timezone

import openpyxl
import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M

from .test_cua_rust import _phien
from .test_cua_rust_ghi import GIO, _anh, _bo_dem, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import S, _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

TUYEN = {('PUT', '/api/v1/nhap/dia-ban'), ('PUT', '/api/v1/nhap/dia-ban/{id}/don'), ('PUT', '/api/v1/dia-ban/{id}/da-lam')}
ID_MAY = ('20261111_090000_aaaa', '20261111_090000_bbbb', '20261111_090000_cccc', '20261111_090000_dddd', '20261111_090000_eeee')
TIEU_DE = ['STT', 'Số phát hành GCN', 'Họ và tên chủ sử dụng đất', 'Địa chỉ thửa đất', 'Số hiệu tờ trên bản đồ địa chính',
           'Số thứ tự thửa trên bản đồ địa chính']


def _xlsx(dong, sheet='BIEU 01', cong_thuc=False):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(['DANH SÁCH HỒ SƠ ĐÃ LÀM'])
    ws.append(TIEU_DE)
    for d in dong:
        ws.append(d)
    if cong_thuc:
        ws.append([None, '=B3', None, None, 1, 9])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


XLSX = {
    'dau_vao/excel/Đã làm.xlsx': _xlsx([[1, 'AA 001', 'Nguyễn Văn Một', 'Thôn Alpha', 3, 12], [2, 'AA 002', 'Trần Hai', None, 3, 13],
                                         [3, None, 'Chỉ tờ thửa', 'Xóm', 4, 5], [4, 'aa 001', 'Trùng mã', '', 4, 6], [5, None, None, None, None, None]]),
    'dau_vao/excel/khac_sheet.xlsx': _xlsx([[1, 'BB 1', 'Ba', 'X', 1, 1]], sheet='Tổng hợp'),
    'dau_vao/excel/chu_so.xlsx': _xlsx([[1, 'CC 1', 12345, 'X', 1, 1]]),
    'dau_vao/excel/cong_thuc.xlsx': _xlsx([[1, 'DD 1', 'Bốn', 'X', 1, 1]], cong_thuc=True),
    'dau_vao/excel/cu.xls': _xlsx([[1, 'EE 1', 'Năm', 'X', 1, 1]]),
    'dau_vao/excel/hong.xlsx': b'PK\x03\x04 rac, khong phai xlsx',
}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


LUC = text("'2026-11-20T08:00:00.123456+07:00'")


def _gieo_cl(m, trang_thai):
    """_gieo_nhap + ('web') dòng nhật ký một người sửa thôn của db0 trên máy chủ; ('don') đơn đã đẩy lên từ máy + đơn làm trên web;
    ('xlsx') file Excel trong cây tệp của db0 + danh sách đã làm đang có. Mọi trạng thái: phiên điện thoại của quản trị viên (`dt`). Giờ của
    dòng nhật ký / đơn gieo sẵn cố định — trường `luc` của giu_may_chu so được từng chữ."""
    c = _gieo_nhap(m)
    db0 = c['db0']
    with sessionmaker_(m) as p:
        c['h']['dt'] = {'Authorization': 'Bearer ' + _phien(p, p.get(M.User, c['id_admin']), 'android', chi_dien_thoai=True)['chuoi']}
        if trang_thai == 'web':
            p.add(M.AuditLog(nguoi_dung_id=c['id_admin'], dia_ban_id=db0, hanh_dong='sua', doi_tuong='thon', doi_tuong_id='1', sau={},
                           luc=LUC))
        if trang_thai == 'don':
            tep = dict(p.execute(select(M.FileRecord.sha256, M.FileRecord.id)).all())

            def don(i, ma, **kw):
                may = kw.pop('may', {'id': ID_MAY[i], 'rev': 1, 'phien_ban': 1, 'gio_ro': True})
                d = M.RegistrationForm(**{'dia_ban_id': db0, 'ma_khach': 'may_quan_tri:' + ID_MAY[i], 'ma': ma, 'khoa_ma': ma.lower(), 'thon': 'Alpha',
                                 'ngay_luu': date(2026, 11, 11), 'nguon': 'may_tinh', 'form': {'o_nhap': {'x': 1}, 'may_quan_tri': may},
                                 'tep_don_id': tep[S['s1']], **kw})
                p.add(d)
                p.flush()
                return d.id
            don(0, 'MA 001')
            sua = don(1, 'MA 002', phien_ban=2)
            p.add(M.AuditLog(nguoi_dung_id=c['id_nv'], dia_ban_id=db0, hanh_dong='sua', doi_tuong='don_dkdd', doi_tuong_id=str(sua), sau={},
                           luc=LUC))
            don(2, 'MA 003', phien_ban=3, trang_thai='da_chuyen', chuyen={'viec_id': 7, 'luc': '2026-11-12T08:00:00+07:00'}, sua_luc=LUC)
            don(3, 'MA 004', may={'id': ID_MAY[3], 'rev': 1, 'phien_ban': 1})
            p.add(M.RegistrationForm(dia_ban_id=db0, ma_khach='web-1', ma='TR 001', khoa_ma='tr 001', thon='Beta', ngay_luu=date(2026, 11, 10),
                            nguon='dien_thoai', nguoi_dung_id=c['id_nv']))
        if trang_thai == 'xlsx':
            for duong, nd in XLSX.items():
                s = _sha(nd)
                t = M.FileRecord(sha256=s, co=len(nd))
                p.add(t)
                p.flush()
                (f := m.kho / s[:2] / s[2:4] / s).parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(nd)
                p.add(M.LocalityFile(dia_ban_id=db0, duong=duong, tep_id=t.id, nguoi_sua_id=c['id_nv']))
            p.add(M.DoneSource(dia_ban_id=db0, ten='cu.xlsx', sheet='S', so_dong=1))
            p.add(M.DoneRow(dia_ban_id=db0, dong=2, ma='ZZ 9', khoa_ma='zz 9', to_thua='9_9'))
        p.commit()
    return c


def _goi(m, kh, trang_thai, ai, pt, duong, than):
    c = _gieo_cl(m, trang_thai)
    r = kh.request(pt, duong.format(**c), headers=c['h'][ai], json=than)
    return r, _anh(m)


NDB = '/api/v1/nhap/dia-ban'
SD = '/api/v1/nhap/dia-ban/{db0}/don'
DL = '/api/v1/dia-ban/{db0}/da-lam'
CH = {'quy_doi_to': {'cu': {'12': '5'}}, 'so': [1.5, 2, 1e5, 0.1], 'ten': ['Tỉnh', 'Xã "P"']}
ALPHA = {'ten': 'Alpha', 'thu_tu': 0, 'to_ban_do': ['3'], 'thon_cu': {'Zulu': ['9'], 'A': ['1']}}
BETA = {'ten': 'Beta', 'thu_tu': 1}


def _kb(ma='bac_ninh/cam_ly', thon=(ALPHA, BETA), **kw):
    return {'ma': ma, 'ten_tinh': 'Bắc Ninh', 'ten_xa': 'Cẩm Lý', 'ma_xa': '07519', 'cau_hinh': CH, 'thon': list(thon), **kw}


def _dm(i, ma, rev=2, trang_thai='da_luu', **kw):
    return {'id': ID_MAY[i], 'rev': rev, 'ngay_luu': '2026-11-11', 'tao_luc': '2026-11-11T09:00:00', 'ma': ma, 'thon': 'Alpha',
            'trang_thai': trang_thai, **kw}


CA = [
    # --- khai báo địa bàn
    ('kb_moi', 'trong', 'admin', 'PUT', NDB, _kb('hue/moi', ({'ten': 'Một', 'to_ban_do': ['1', '2'], 'thon_cu': {'Cũ B': ['01'], 'Cũ A': []}},
                                                             {'ten': 'Hai', 'thu_tu': 5}), ma_xa=None, cau_hinh={'a': [1, 1.10, True]}), 200, 'rust'),
    ('kb_giong', 'trong', 'admin', 'PUT', NDB, _kb(), 200, 'rust'),
    ('kb_giong_so_khac_kieu', 'trong', 'admin', 'PUT', NDB, _kb(cau_hinh={**CH, 'so': [1.5, 2.0, 100000, 0.1]}), 200, 'rust'),
    ('kb_sua', 'trong', 'admin', 'PUT', NDB, _kb(thon=({**ALPHA, 'to_ban_do': ['3', '4'], 'thon_cu': {'A': ['1'], 'Zulu': ['9']}},
                                                       {'ten': 'Gamma', 'thu_tu': 2}), ten_xa='Cẩm Lý Mới', cau_hinh={'x': 1}), 200, 'rust'),
    ('kb_ghi_de_xoa', 'trong', 'admin', 'PUT', NDB, _kb(thon=(ALPHA,), ghi_de_khai_bao=True), 200, 'rust'),
    ('kb_web_giong', 'web', 'admin', 'PUT', NDB, _kb(thon=(BETA, ALPHA)), 200, 'rust'),
    ('kb_web_khac', 'web', 'admin', 'PUT', NDB, _kb(thon=({**ALPHA, 'to_ban_do': ['4'], 'thon_cu': {'A': ['1'], 'Zulu': ['9']}},
                                                           {'ten': 'Beta', 'thu_tu': -1}), ma_xa='07520',
                                                     cau_hinh={'quy_doi_to': {'cu': {'12': '6'}}, 'dia_chi_2_cap': {}}), 200, 'rust'),
    ('kb_web_ten', 'web', 'admin', 'PUT', NDB, _kb(ten_tinh='Bắc Giang'), 200, 'rust'),
    ('kb_web_ghi_de', 'web', 'admin', 'PUT', NDB, _kb(ten_tinh='Bắc Giang', ghi_de_khai_bao=True), 200, 'rust'),
    ('kb_thieu', 'trong', 'admin', 'PUT', NDB, {'ma': 'Sai Ma', 'ten_tinh': '', 'cau_hinh': None}, 422, 'rust'),
    ('kb_nv', 'trong', 'nv', 'PUT', NDB, _kb(), 403, 'rust'),
    ('kb_thon_thieu_ten', 'trong', 'admin', 'PUT', NDB, _kb(thon=({'thu_tu': 1},)), 422, 'python'),
    ('kb_thu_tu_chu', 'trong', 'admin', 'PUT', NDB, _kb(thon=({'ten': 'A', 'thu_tu': '1'},)), 200, 'python'),
    ('kb_trung_thon', 'trong', 'admin', 'PUT', NDB, _kb('hue/moi', ({'ten': 'A'}, {'ten': 'A'})), 500, 'python'),
    ('kb_ma_xa_unicode', 'trong', 'admin', 'PUT', NDB, _kb(ma_xa='٠١٢٣٤'), 200, 'python'),
    ('kb_ma_xa_rong', 'trong', 'admin', 'PUT', NDB, _kb(ma_xa=''), 422, 'rust'),
    ('kb_ma_xa_xuong_dong', 'trong', 'admin', 'PUT', NDB, _kb(ma_xa='07519\n'), 422, 'rust'),
    ('kb_thu_tu_lon', 'trong', 'admin', 'PUT', NDB, _kb(thon=({'ten': 'A', 'thu_tu': 2 ** 40},)), 500, 'python'),
    ('kb_dien_thoai', 'trong', 'dt', 'PUT', NDB, _kb(), 403, 'rust'),
    ('kb_tho', 'trong', 'tho', 'PUT', NDB, _kb(), 403, 'rust'),
    # --- sổ đơn của máy quản trị
    ('sd_moi', 'trong', 'admin', 'PUT', SD, {'don': [
        _dm(0, 'MA 001', tep={'don': S['s1'], 'cccd': S['s2'], 'chu_ky': S['s3']}, ho_ten='  Nguyễn   Một ', mau='dat_o', so_thua=1,
            form={'than': {'mau': 'dat_o'}, 'o_nhap': {'a': 1.10}}, ky_bu_luc='2026-11-12T10:00:00'),
        _dm(1, 'ma 002', trang_thai='da_chuyen', phien='ddk_alpha', tep={'don': S['s1'], 'cccd': S['s4']}, gio_ro=False),
        _dm(2, 'MA 003', trang_thai='huy'), _dm(3, '???', thon='Alpha'), _dm(4, 'MA 005', thon='  Gamma ')]}, 200, 'rust'),
    ('sd_co', 'don', 'admin', 'PUT', SD, {'don': [
        _dm(0, 'MA 001', rev=1), _dm(1, 'MA 002 sua'), _dm(2, 'MA 003'), _dm(3, 'MA 004', rev=1, gio_ro=False),
        _dm(4, 'tr 001')]}, 200, 'rust'),
    ('sd_ghi_de', 'don', 'admin', 'PUT', SD, {'ghi_de': True, 'don': [
        _dm(0, 'MA 001 moi', tep={'don': S['s2']}), _dm(1, 'MA 002 sua', trang_thai='da_chuyen', phien='p'), _dm(2, 'MA 003'),
        _dm(3, 'MA 004', trang_thai='huy')]}, 200, 'rust'),
    ('sd_huy', 'don', 'admin', 'PUT', SD, {'don': [_dm(0, 'MA 001', trang_thai='huy'), _dm(4, 'MA 001')]}, 200, 'rust'),
    ('sd_thieu_tep', 'trong', 'admin', 'PUT', SD, {'don': [_dm(0, 'A 1', tep={'don': S['s9'], 'cccd': S['mat']}), _dm(1, 'A 2', tep={'don': S['s9']})]},
     409, 'rust'),
    ('sd_rong', 'trong', 'admin', 'PUT', SD, {'don': []}, 422, 'rust'),
    ('sd_khong_db', 'trong', 'admin', 'PUT', '/api/v1/nhap/dia-ban/999999/don', {'don': [_dm(0, 'A 1')]}, 404, 'rust'),
    ('sd_nv', 'trong', 'nv', 'PUT', SD, {'don': [_dm(0, 'A 1')]}, 403, 'rust'),
    ('sd_gio_mui', 'trong', 'admin', 'PUT', SD, {'don': [_dm(0, 'A 1', tao_luc='2026-11-11T09:00:00Z')]}, 200, 'python'),
    ('sd_id_sai', 'trong', 'admin', 'PUT', SD, {'don': [{**_dm(0, 'A 1'), 'id': 'abc'}]}, 422, 'python'),
    ('sd_rev_chu', 'trong', 'admin', 'PUT', SD, {'don': [_dm(0, 'A 1', rev='2')]}, 200, 'python'),
    ('sd_dien_thoai', 'trong', 'dt', 'PUT', SD, {'don': [_dm(0, 'A 1')]}, 403, 'rust'),
    ('sd_tho', 'trong', 'tho', 'PUT', SD, {'don': [_dm(0, 'A 1')]}, 403, 'rust'),
    # --- ô Tổng hợp thửa đã xử lý
    ('dl_tep', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/excel/Đã làm.xlsx'}, 200, 'rust'),
    ('dl_tep_sheet', 'xlsx', 'admin', 'PUT', DL, {'tep': 'dau_vao\\excel\\khac_sheet.xlsx', 'sheet': ' Tổng  hợp '}, 200, 'rust'),
    ('dl_sheet_khac_hoa', 'xlsx', 'admin', 'PUT', DL, {'tep': 'dau_vao/excel/khac_sheet.xlsx', 'sheet': 'tổng hợp'}, 422, 'python'),
    ('dl_ngoai_excel', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/khac/a.xlsx'}, 422, 'rust'),
    ('dl_chua_co', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/excel/khong.xlsx'}, 422, 'rust'),
    ('dl_thieu', 'xlsx', 'nv', 'PUT', DL, {'sheet': 5}, 422, 'rust'),
    ('dl_xem', 'xlsx', 'xem', 'PUT', DL, {'tep': 'dau_vao/excel/Đã làm.xlsx'}, 403, 'rust'),
    ('dl_khong_db', 'xlsx', 'admin', 'PUT', '/api/v1/dia-ban/999999/da-lam', {'tep': 'dau_vao/excel/a.xlsx'}, 404, 'rust'),
    ('dl_hong', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/excel/hong.xlsx'}, 422, 'python'),
    ('dl_dien_thoai', 'xlsx', 'dt', 'PUT', DL, {'tep': 'dau_vao/excel/Đã làm.xlsx'}, 403, 'rust'),
    ('dl_tho', 'xlsx', 'tho', 'PUT', DL, {'tep': 'dau_vao/excel/Đã làm.xlsx'}, 403, 'rust'),
    ('dl_thieu_sheet', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/excel/khac_sheet.xlsx'}, 422, 'python'),
    ('dl_chu_so', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/excel/chu_so.xlsx'}, 200, 'python'),
    ('dl_cong_thuc', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/excel/cong_thuc.xlsx'}, None, 'python'),
    ('dl_xls', 'xlsx', 'nv', 'PUT', DL, {'tep': 'dau_vao/excel/cu.xls'}, None, 'python'),
]


@pytest.mark.parametrize('ten, trang_thai, ai, pt, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, trang_thai, ai, pt, duong, than, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, trang_thai, ai, pt, duong, than) for kh in (may_nhap.py, may_nhap.rs))
    # ma None: mã do bản Python quyết (LibreOffice có hay không trên máy chạy test) — chỉ cần hai bên như nhau và bản Rust nhường
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), (a.status_code, b.status_code, b.text[:300])
    if b.status_code == 500:
        assert a.status_code == 500 and a.json()['ma'] == 'loi_chuong_trinh'
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:300], b.text[:300])     # từng byte, bỏ giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


# Ca bản Rust nhường: phải nhường TRƯỚC lần ghi đầu — so cả bộ đếm id (pg_sequences) sau lượt thẳng Python và lượt qua cửa.
CA_NHUONG = [
    ('sd_form_nul', 'trong', SD, {'don': [_dm(0, 'A 1'), _dm(1, 'A 2', form={'x': 'a\x00'})]}),
    ('kb_trung_thon_sau_dia_ban', 'trong', NDB, _kb(thon=(ALPHA, {'ten': 'Gamma'}, {'ten': 'Gamma'}), ten_xa='Đổi')),
]


@pytest.mark.parametrize('ten, trang_thai, duong, than', CA_NHUONG, ids=[x[0] for x in CA_NHUONG])
def test_nhuong_truoc_lan_ghi_dau(may_nhap, ten, trang_thai, duong, than):  # noqa: F811
    m, ra = may_nhap, []
    for kh in (m.py, m.rs):
        c = _gieo_cl(m, trang_thai)
        r = kh.put(duong.format(**c), headers=c['h']['admin'], json=than)
        ra.append((r, _anh(m), _bo_dem(m.engine)))
    (a, anh_a, dem_a), (b, anh_b, dem_b) = ra
    assert (a.status_code, b.status_code, b.headers.get('x-banin-cua', 'python')) == (500, 500, 'python'), b.text[:300]
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert dem_a == dem_b, {k: (dem_a.get(k), dem_b.get(k)) for k in set(dem_a) | set(dem_b) if dem_a.get(k) != dem_b.get(k)}


@pytest.mark.parametrize('trang_thai, duong, than', [
    ('web', NDB, _kb(ten_tinh='Bắc Giang')),
    ('don', SD, {'don': [_dm(1, 'MA 002 sua'), _dm(2, 'MA 003')], 'ghi_de': False}),
], ids=['khai_bao', 'so_don'])
def test_luc_giu_may_chu_tung_chu(may_nhap, trang_thai, duong, than):  # noqa: F811
    """`luc` của giu_may_chu (giờ nhật ký / sua_luc gieo cố định) trùng từng chữ — so bỏ giờ ở test_nhu_python có thể che lệch múi giờ."""
    a, b = (_goi(may_nhap, kh, trang_thai, 'admin', 'PUT', duong, than)[0] for kh in (may_nhap.py, may_nhap.rs))
    assert b.headers.get('x-banin-cua') == 'rust', b.text[:300]
    gp, gr = a.json()['giu_may_chu'], b.json()['giu_may_chu']
    luc = [x['luc'] for x in gp] if isinstance(gp, list) else [gp['luc']]
    moc = datetime(2026, 11, 20, 1, 0, 0, 123456, tzinfo=timezone.utc)                   # LUC; chuỗi in theo múi giờ phiên CSDL
    assert luc and all(datetime.fromisoformat(x) == moc for x in luc), luc
    assert gp == gr


def test_da_lam_roi_doc_lai_nhu_python(may_nhap):  # noqa: F811
    """Sau khi lưu qua cửa, GET /dia-ban/{id}/da-lam (bản Python) đọc lại đúng tên file, sheet, số dòng — dòng nhật ký có người lưu."""
    m = may_nhap
    c = _gieo_cl(m, 'xlsx')
    r = m.rs.put(DL.format(**c), headers=c['h']['nv'], json={'tep': 'dau_vao/excel/Đã làm.xlsx'})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text
    g = m.py.get(DL.format(**c), headers=c['h']['nv']).json()
    assert (g['co'], g['ten'], g['sheet'], g['so_dong']) == (True, 'Đã làm.xlsx', 'BIEU 01', r.json()['so_dong'])
    with m.engine.connect() as kn:
        nguoi = kn.execute(text("SELECT nguoi_dung_id FROM nhat_ky WHERE doi_tuong = 'da_lam' AND hanh_dong = 'nhap' ORDER BY id DESC LIMIT 1"))
        assert nguoi.scalar() == c['id_nv']


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {(pt, d.replace('{db0}', '{id}')) for _, _, _, pt, d, _, ma, ben in CA if ben == 'rust' and ma and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
