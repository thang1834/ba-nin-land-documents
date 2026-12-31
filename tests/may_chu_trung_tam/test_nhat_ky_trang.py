"""Trang Quản trị → Nhật ký (trung_tam/routers/nhat_ky.py, nhat_ky_xem.py): chỉ quản trị viên, lọc / tìm, chi tiết từng ô, Excel."""

import ast
import io
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import openpyxl
import pytest
from sqlalchemy import select, text

from trung_tam import lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky_xem as X
from trung_tam.xac_thuc import CurrentUser

GOC = Path(__file__).resolve().parents[2]


@pytest.fixture
def po(phien):
    db = M.Locality(ma='bac_ninh/x', ten_tinh='Bắc Ninh', ten_xa='Xã X')
    phien.add(db)
    phien.flush()
    po = M.OcrSession(dia_ban_id=db.id, ma='p')
    phien.add(po)
    phien.flush()
    return po


@pytest.fixture
def admin(vao):
    return vao('admin@gmail.com', 'admin')


def _ai(phien, email):
    nd = phien.execute(select(M.User).where(M.User.email == email)).scalar_one()
    return CurrentUser(nd, phien.execute(select(M.Device).where(M.Device.nguoi_dung_id == nd.id)).scalars().first(), 0)


def _luot(phien, ai, nguon):
    """Bắt đầu một lượt ghi mới của người `ai`."""
    phien.info.pop('lich_su', None)
    lich_su.set(phien, ai, source=nguon)
    return phien.info['lich_su']['luot']


def _dong(phien, po, ma_dong, **gia_tri):
    d = M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=ma_dong, ma_ho_so=ma_dong.split('#')[0], gia_tri=gia_tri)
    phien.add(d)
    phien.flush()
    return d


@pytest.fixture
def du_lieu(phien, po, admin):
    """Ba lượt: máy đọc thêm hai dòng (một dòng nhat_ky chung); sửa tay một ô; gộp bảng sửa một dòng có nhat_ky riêng, một dòng không có."""
    ai = _ai(phien, 'admin@gmail.com')
    lt = [_luot(phien, ai, 'ocr')]
    a, b = _dong(phien, po, 'HS1#1', C='=1+1', D={'ngay': '2024-01-02'}), _dong(phien, po, 'HS2#1', C='c')
    nhat_ky.write(phien, ai, 'tho_ocr', 'phien_ocr', po.id, after={'bang': 'ra_soat.xlsx'}, locality_id=po.dia_ban_id)
    phien.flush()
    lt.append(_luot(phien, ai, 'tay'))
    a.gia_tri = {'C': '@SUM(A1)', 'H': '-x'}
    nhat_ky.write(phien, ai, 'sua', 'ra_soat_dong', a.id, before={'ma_dong': 'HS1#1', 'C': '=1+1'}, after={'C': '@SUM(A1)', 'H': '-x'}, locality_id=po.dia_ban_id)
    phien.flush()
    lt.append(_luot(phien, ai, 'gop'))
    a.ghi_chu = 'gộp a'
    b.ghi_chu = 'gộp b'
    phien.flush()
    nhat_ky.write(phien, ai, 'sua', 'ra_soat_dong', a.id, before={'ma_dong': 'HS1#1'}, after={'ghi_chu': 'gộp a'}, locality_id=po.dia_ban_id)
    phien.flush()
    nhat_ky.write(phien, ai, 'gop', 'ra_soat_bang', po.id, after={'bang': 'ra_soat.xlsx'}, locality_id=po.dia_ban_id)
    phien.flush()
    phien.info.pop('lich_su', None)
    phien.execute(text("SELECT " + ', '.join(f"set_config('banin.{x}', '', true)" for x in lich_su._VARIABLES)))
    phien.commit()
    return a, b, lt


def _hoi(kh, h, **tham):
    r = kh.get('/api/v1/nhat-ky', headers=h, params=tham)
    assert r.status_code == 200, r.text
    return r.json()


def _excel(kh, h, **tham):
    r = kh.get('/api/v1/nhat-ky/xuat', headers=h, params=tham)
    assert r.status_code == 200, r.text
    assert re.fullmatch(r'attachment; filename="(nhat_ky_\d{4}-\d{2}-\d{2}_\d{4}\.xlsx)"; filename\*=UTF-8\'\'\1', r.headers['content-disposition']) and r.headers['cache-control'] == 'private, no-store'
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    return ws, [tuple(o or '' for o in d) for d in ws.iter_rows(min_row=2, values_only=True)]


def test_chi_quan_tri_vien(may_khach, vao, admin):
    nv = vao('nv@gmail.com')
    for d in ('/api/v1/nhat-ky', '/api/v1/nhat-ky/loc', '/api/v1/nhat-ky/xuat', '/api/v1/nhat-ky/1/chi-tiet'):
        assert may_khach.get(d).status_code == 401, d
        assert may_khach.get(d, headers=nv).status_code == 403, d
    assert may_khach.get('/api/v1/nhat-ky/999999999/chi-tiet', headers=admin).status_code == 404
    loc = may_khach.get('/api/v1/nhat-ky/loc', headers=admin).json()
    assert loc['hanh_dong']['sua'] == 'Sửa' and loc['doi_tuong']['ra_soat_dong'] == 'dòng rà soát'


def test_loc_va_tim(may_khach, admin, du_lieu, po, phien):
    lt = du_lieu[2]

    def hd(**tham):
        return [d['hanh_dong'] for d in _hoi(may_khach, admin, dia_ban_id=po.dia_ban_id, **tham)]
    assert hd() == ['gop', 'sua', 'sua', 'tho_ocr']
    assert hd(hanh_dong='sua', nguon='tay') == ['sua'] and hd(nguon='ocr') == ['tho_ocr'] and hd(doi_tuong='ra_soat_bang') == ['gop']
    assert hd(luot=lt[2]) == ['gop', 'sua'] and hd(tim='hs1#', doi_tuong='ra_soat_dong') == ['sua', 'sua']
    assert hd(tim='hs1#') == hd(tim='S1') == ['gop', 'sua', 'sua', 'tho_ocr']                       # cả việc cả lô, theo lich_su cùng lượt
    assert hd(tim='hs2') == ['gop', 'sua', 'tho_ocr']
    assert hd(tim='%') == [] and hd(tim='_#') == [] and len(hd(tim='')) == 4                    # không phải ký tự đại diện
    phien.add(M.AuditLog(hanh_dong='cap_quyen', doi_tuong='quyen_dia_ban', doi_tuong_id='5:Bac_Ninh'))
    phien.commit()
    assert [d['hanh_dong'] for d in _hoi(may_khach, admin, tim='bac_n')] == ['cap_quyen']       # cả cột doi_tuong_id
    d = _hoi(may_khach, admin, luot=lt[1])[0]
    assert (d['email'], d['nguon'], d['luot'], d['ma']) == ('admin@gmail.com', 'tay', lt[1], 'HS1#1')
    ngay = datetime.now(timezone(timedelta(hours=7))).date()
    assert len(hd(tu_luc=f'{ngay - timedelta(days=1)}T00:00:00+07:00', den_luc=f'{ngay + timedelta(days=1)}T00:00:00+07:00')) == 4
    assert hd(den_luc=f'{ngay - timedelta(days=1)}T00:00:00+07:00') == []


def test_tim_ten_gmail_may_viec_va_gia_tri(may_khach, admin, du_lieu, po, phien):
    """27/11/2026: ô Tìm tìm cả chữ người đọc thấy — Gmail / họ tên người làm, tên máy, tên việc / loại / nguồn, giá trị trước / sau."""
    def hd(**tham):
        return [d['hanh_dong'] for d in _hoi(may_khach, admin, dia_ban_id=po.dia_ban_id, **tham)]
    nd = phien.execute(select(M.User).where(M.User.email == 'admin@gmail.com')).scalar_one()
    nd.ho_ten = 'Trần Văn Quản'
    phien.add(M.AuditLog(hanh_dong='them', doi_tuong='thon', dia_ban_id=po.dia_ban_id, sau={'ten': 'Thôn Đông Hải'}))
    phien.commit()
    assert hd(tim='ADMIN@') == hd(tim='văn quản') == hd(tim='máy thử') == ['gop', 'sua', 'sua', 'tho_ocr']
    assert hd(tim='đông hải') == hd(tim='thôn') == ['them']                       # giá trị trong `sau`; tên loại "thôn"
    assert hd(tim='máy thợ trả') == ['tho_ocr'] and hd(tim='gộp bảng') == ['gop', 'sua']   # tên việc; nguồn "Gộp bảng" của cả lượt
    assert hd(tim='ra_soat.xlsx') == ['gop', 'tho_ocr'] and hd(tim='không có chữ này') == []
    # tên xã của địa bàn (cột Địa bàn) — địa bàn khác không ra
    assert hd(tim='xã x') == ['them', 'gop', 'sua', 'sua', 'tho_ocr']
    phien.add(M.Locality(ma='bac_ninh/y', ten_tinh='Bắc Ninh', ten_xa='Xã Yên Phụ'))
    phien.commit()
    assert hd(tim='yên phụ') == []


def test_loc_theo_may_va_phan_trang(may_khach, admin, du_lieu, po, phien):
    ai = _ai(phien, 'admin@gmail.com')
    phien.add(M.AuditLog(hanh_dong='them', doi_tuong='thon', dia_ban_id=po.dia_ban_id))       # lệnh trên máy chủ: không máy
    phien.commit()
    assert len(_hoi(may_khach, admin, dia_ban_id=po.dia_ban_id)) == 5
    assert [d['hanh_dong'] for d in _hoi(may_khach, admin, dia_ban_id=po.dia_ban_id, thiet_bi_id=ai.device.id)] == ['gop', 'sua', 'sua', 'tho_ocr']
    assert _hoi(may_khach, admin, thiet_bi_id=999999999) == []

    def trang(n, **tham):
        kq = _hoi(may_khach, admin, dia_ban_id=po.dia_ban_id, trang=n, gioi_han=2, **tham)
        return [d['hanh_dong'] for d in kq['dong']], kq['tong']
    assert [trang(n) for n in (1, 2, 3, 4)] == [(['them', 'gop'], 5), (['sua', 'sua'], 5), (['tho_ocr'], 5), ([], 5)]
    assert trang(2, thiet_bi_id=ai.device.id) == (['sua', 'tho_ocr'], 4) and trang(1, tim='không có') == ([], 0)
    for sai in (0, -1, X.PAGE_MAXIMUM + 1, 'x'):
        assert may_khach.get('/api/v1/nhat-ky', headers=admin, params={'trang': sai}).status_code == 422, sai
    # truoc_id cũ vẫn dùng được cùng trang
    moc = _hoi(may_khach, admin, dia_ban_id=po.dia_ban_id)[1]['id']
    assert trang(1, truoc_id=moc) == (['sua', 'sua'], 3)


def test_excel_theo_tim_chu_va_may(may_khach, admin, du_lieu, po, phien):
    ai = _ai(phien, 'admin@gmail.com')
    phien.add(M.AuditLog(hanh_dong='them', doi_tuong='thon', dia_ban_id=po.dia_ban_id, sau={'ten': 'Thôn Đông Hải'}))
    phien.commit()
    _, ds = _excel(may_khach, admin, tim='đông hải')
    assert [d[5:8] for d in ds] == [('Thêm', 'thôn', '')]
    _, ds = _excel(may_khach, admin, dia_ban_id=po.dia_ban_id, thiet_bi_id=ai.device.id)
    assert {d[2] for d in ds} == {'Máy thử'} and len(ds) == len(_excel(may_khach, admin, dia_ban_id=po.dia_ban_id)[1]) - 2   # dòng thôn, lượt xuất này
    nk = _hoi(may_khach, admin, hanh_dong='xuat_excel')
    assert [d['sau']['loc'] for d in nk[1:]] == [{'thiet_bi_id': str(ai.device.id), 'dia_ban_id': str(po.dia_ban_id)}, {'tim': 'đông hải'}]


def test_loc_theo_nguoi_ca_dong_chi_co_email(may_khach, admin, vao, phien, po):
    """Việc nền, đẩy dữ liệu: nhat_ky không có nguoi_dung_id nhưng cột Người hiện email người đó — lọc theo người phải ra."""
    nv = vao('nv@gmail.com')
    assert nv
    ai, khac = _ai(phien, 'admin@gmail.com'), _ai(phien, 'nv@gmail.com')
    _luot(phien, ai, 'tu_dong')
    nhat_ky.write(phien, None, 'cap_nhat', 'theo_doi', po.dia_ban_id, locality_id=po.dia_ban_id)
    phien.commit()
    d, = _hoi(may_khach, admin, dia_ban_id=po.dia_ban_id, nguoi_dung_id=ai.user.id)
    assert (d['nguoi_dung_id'], d['email'], d['hanh_dong']) == (None, 'admin@gmail.com', 'cap_nhat')
    assert _hoi(may_khach, admin, dia_ban_id=po.dia_ban_id, nguoi_dung_id=khac.user.id) == []


def test_tim_khong_do_lai_lich_su_cho_tung_dong():
    """`… OR luot IN (SELECT … lich_su)`: quá work_mem thì PostgreSQL dò lại cả danh sách lượt cho từng dòng nhật ký (726.000 dòng: hơn 30
    giây chưa xong; viết dạng UNION với DISTINCT: 0,6 giây)."""
    cau = str(select(M.AuditLog.id).where(*X.condition(find='x')))
    assert 'UNION' in cau and 'SELECT DISTINCT lich_su.luot' in cau and 'luot IN' not in cau


def test_sua_thang_csdl_len_nhat_ky(phien, may_khach, admin, du_lieu, po):
    """Không có ngữ cảnh (psql, script): mỗi giao dịch mỗi bảng một dòng nhật ký, nối được với từng ô; mã có ngữ cảnh thì không thêm dòng."""
    a, b, _ = du_lieu
    phien.execute(text("UPDATE ra_soat_dong SET ghi_chu = 'thẳng' WHERE id IN (:a, :b)"), {'a': a.id, 'b': b.id})
    phien.commit()
    ds = _hoi(may_khach, admin, hanh_dong='sua_thang')
    assert [(d['nguon'], d['email'], d['dia_ban_id'], d['sau']['bang_csdl']) for d in ds] == [('khac', None, po.dia_ban_id, 'ra_soat_dong')]
    ct = may_khach.get(f'/api/v1/nhat-ky/{ds[0]["id"]}/chi-tiet', headers=admin).json()
    assert sorted((x['ma'], x['o'][0]['moi']) for x in ct['dong']) == [('HS1#1', 'thẳng'), ('HS2#1', 'thẳng')]


def test_chi_tiet_tung_o(may_khach, admin, du_lieu, phien):
    a, b, lt = du_lieu

    def ct(luot, hanh_dong):
        id_ = next(d['id'] for d in _hoi(may_khach, admin, luot=luot) if d['hanh_dong'] == hanh_dong)
        r = may_khach.get(f'/api/v1/nhat-ky/{id_}/chi-tiet', headers=admin)
        assert r.status_code == 200, r.text
        return r.json()
    d = ct(lt[1], 'sua')
    assert d['con'] == 0 and [(x['bang'], x['ten_bang'], x['viec'], x['ma'], x['nhom']) for x in d['dong']] == [
        ('ra_soat_dong', 'dòng rà soát', 'sua', 'HS1#1', 'ra_soat.xlsx')]
    assert sorted((o['cot'], o['ten'], o['cu'], o['moi']) for o in d['dong'][0]['o']) == [
        ('C', 'C · Số phát hành GCN', '=1+1', '@SUM(A1)'), ('D', 'D · Ngày cấp GCN', '02/01/2024', ''), ('H', 'H · Họ và tên', '', '-x')]
    assert sorted((o['cot'], o['cu'], o['moi']) for o in d['o']) == [('C', '=1+1', '@SUM(A1)'), ('H', '', '-x')]      # không kể ID dòng
    assert d['truoc'] == {'ma_dong': 'HS1#1', 'C': '=1+1'}
    d = ct(lt[0], 'tho_ocr')
    assert [(x['viec'], x['ma']) for x in d['dong']] == [('them', 'HS1#1'), ('them', 'HS2#1')]
    assert ('C · Số phát hành GCN', '', 'c') in [(o['ten'], o['cu'], o['moi']) for o in d['dong'][1]['o']]
    # dòng của đúng bản ghi đứng trước
    nk_b = M.AuditLog(hanh_dong='sua', doi_tuong='ra_soat_dong', doi_tuong_id=str(b.id), luot=lt[2])
    phien.add(nk_b)
    phien.commit()
    r = may_khach.get(f'/api/v1/nhat-ky/{nk_b.id}/chi-tiet', headers=admin).json()
    assert [x['ma'] for x in r['dong']] == ['HS2#1', 'HS1#1']


def test_chi_tiet_don_trai_o_form(may_khach, admin, phien, po):
    ai = _ai(phien, 'admin@gmail.com')
    _luot(phien, ai, 'nhap_don')
    don = M.RegistrationForm(dia_ban_id=po.dia_ban_id, ma_khach='k', ma='D1', khoa_ma='d1', thon='T', ngay_luu=datetime(2026, 11, 23).date(), nguon='may_tinh',
                    form={'than': {'ho_ten': 'A', 'thua': [{'to': '1'}]}, 'ngay_don': 'x'})
    phien.add(don)
    phien.flush()
    luot = _luot(phien, ai, 'tay')
    don.form = {'than': {'ho_ten': 'B', 'thua': [{'to': '1'}, {'to': '2'}]}, 'ngay_don': 'x'}
    phien.flush()
    nhat_ky.write(phien, ai, 'sua', 'don_dkdd', don.id, before={'ma': 'D1'}, after={'ma': 'D1'}, locality_id=po.dia_ban_id)
    phien.commit()
    id_ = _hoi(may_khach, admin, luot=luot, tim='d1')[0]['id']
    d = may_khach.get(f'/api/v1/nhat-ky/{id_}/chi-tiet', headers=admin).json()
    assert [(o['ten'], o['cu'], o['moi']) for o in d['dong'][0]['o']] == [('Form đơn: than › ho_ten', 'A', 'B'), ('Form đơn: than › thua › 2 › to', '', '2')]
    assert d['o'] == []


def test_excel_theo_bo_loc_moi_o_mot_dong(may_khach, admin, du_lieu, po, phien):
    _, _, lt = du_lieu
    ws, ds = _excel(may_khach, admin, dia_ban_id=po.dia_ban_id)
    assert [o.value for o in ws[1]] == ['Lúc', 'Người', 'Máy', 'Địa bàn', 'Nguồn', 'Việc', 'Loại', 'Mã', 'Ô', 'Giá trị cũ', 'Giá trị mới']
    assert ds[0][1:5] == ('admin@gmail.com', 'Máy thử', 'Xã X', 'Gộp bảng') and re.fullmatch(r'\d\d/\d\d/\d{4} \d\d:\d\d:\d\d', ds[0][0])
    o = [d[4:] for d in ds]
    # lượt gộp: dòng HS1 có nhat_ky riêng, dòng HS2 không có thì nằm dưới dòng nhat_ky đầu tiên của lượt
    assert o[:2] == [('Gộp bảng', 'Gộp bảng · Sửa', 'dòng rà soát', 'HS2#1', 'Ghi chú', '', 'gộp b'),
                     ('Gộp bảng', 'Sửa', 'dòng rà soát', 'HS1#1', 'Ghi chú', '', 'gộp a')]
    assert sorted(o[2:5]) == [('Sửa tay', 'Sửa', 'dòng rà soát', 'HS1#1', 'C · Số phát hành GCN', '=1+1', '@SUM(A1)'),
                              ('Sửa tay', 'Sửa', 'dòng rà soát', 'HS1#1', 'D · Ngày cấp GCN', '02/01/2024', ''),
                              ('Sửa tay', 'Sửa', 'dòng rà soát', 'HS1#1', 'H · Họ và tên', '', '-x')]
    assert {(x[1], x[3]) for x in o[5:]} == {('Máy thợ trả kết quả OCR · Thêm', 'HS1#1'), ('Máy thợ trả kết quả OCR · Thêm', 'HS2#1')}
    # không ô nào là công thức
    assert {c.data_type for d in ws.iter_rows(min_row=2) for c in d if c.value is not None} == {'s'}
    assert all(c.quotePrefix for d in ws.iter_rows(min_row=2) for c in d if str(c.value or '')[:1] in '=+-@' and c.value)
    # lọc như trang; dòng không có lịch sử từng ô: tóm tắt trước / sau
    assert [d[5:8] for d in _excel(may_khach, admin, luot=lt[1])[1]] == [('Sửa', 'dòng rà soát', 'HS1#1')] * 3
    phien.add(M.AuditLog(hanh_dong='cap_quyen', doi_tuong='quyen_dia_ban', doi_tuong_id='5:x', truoc={'vai': 'xem'}, sau={'vai': 'sua', 'moi': None}))
    phien.commit()
    _, ds = _excel(may_khach, admin, hanh_dong='cap_quyen')
    assert [d[1:] for d in ds] == [('lệnh trên máy chủ', '', '', 'Sửa thẳng máy chủ', 'Cấp quyền', 'quyền địa bàn', '5:x', '', 'Vai: xem', 'Vai: sua')]
    # chính lượt xuất vào nhật ký
    nk = _hoi(may_khach, admin, hanh_dong='xuat_excel')
    assert len(nk) == 3 and nk[0]['sau'] == {'so_dong': 1, 'loc': {'hanh_dong': 'cap_quyen'}} and nk[0]['email'] == 'admin@gmail.com'


@pytest.mark.chi_python('gọi thẳng hàm, đổi trần')
def test_excel_qua_nhieu_dong(phien, du_lieu, po, monkeypatch):
    for tran in (3, 7):                                # vượt ở một lô lịch sử / ở tổng số hàng
        monkeypatch.setattr(X, 'CAP_EXCEL', tran)
        with pytest.raises(X.TooMany):
            X.export_excel(phien, X.condition(locality_id=po.dia_ban_id))


@pytest.mark.chi_python('đổi trần trong tiến trình')
def test_excel_qua_nhieu_dong_bao_cau_ro(may_khach, admin, du_lieu, monkeypatch):
    monkeypatch.setattr(X, 'CAP_EXCEL', 1)
    r = may_khach.get('/api/v1/nhat-ky/xuat', headers=admin)
    assert r.status_code == 422 and 'thu hẹp khoảng ngày' in r.json()['loi']


def test_excel_bo_ky_tu_la_va_cat_o_dai(phien):
    phien.add(M.AuditLog(hanh_dong='sua', doi_tuong='la', ma='\x0b=CMD', sau={'x': 'y' * 40_000}))
    phien.flush()
    nd, n = X.export_excel(phien, X.condition(find='=cmd'))
    hang = openpyxl.load_workbook(io.BytesIO(nd)).active[2]
    assert n == 1 and hang[7].value == '=CMD' and hang[7].data_type == 's' and len(hang[10].value) == X.CELL_WIDTH and hang[6].value == 'la'


def test_chu():
    assert [X.text(v) for v in (None, {}, [], True, 0, 1.5, 'a', ['a', 2], {'ngay': '2026-11-23'}, {'ngay': 'x'}, [{'a': 1}])] == [
        '', '', '', 'có', '0', '1.5', 'a', 'a, 2', '23/11/2026', '{"ngay": "x"}', '[{"a": 1}]']
    assert X.cells('chữ', None) == [{'cot': 'gia_tri', 'ten': 'Giá trị', 'cu': 'chữ', 'moi': ''}]


def test_moi_viec_trong_ma_deu_co_ten():
    """Việc / loại viết thẳng trong mã (nhat_ky.write, notify_change, nhap._log_upload, viec._log_job, M.NhatKy) có tên tiếng Việt; nhãn nguồn khớp trang web."""
    hd, dt = set(), set()

    def them(tap, nut):
        for n in ast.walk(nut):
            if isinstance(n, ast.IfExp):
                them(tap, n.body)
                them(tap, n.orelse)
        if isinstance(nut, ast.Constant) and isinstance(nut.value, str):
            tap.add(nut.value)
    for f in (GOC / 'trung_tam').rglob('*.py'):
        cay = ast.parse(f.read_text('utf-8'))
        for n in ast.walk(cay):
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id.startswith('DOI_TUONG') and f.stem != 'don_mo':
                them(dt, n.value)
            if not isinstance(n, ast.Call):
                continue
            ten, doi = ast.unparse(n.func), n.args
            if ten == 'nhat_ky.write' or ten == 'NK.write':
                them(hd, doi[2])
                them(dt, doi[3])
            elif ten in ('nhat_ky.write_view', 'NK.write_view'):                # lượt xem giấy tờ (BM-7): việc xem_giay_to
                hd.add('xem_giay_to')
                them(dt, doi[2])
            elif ten == 'BDT.notify_change':
                them(hd, doi[3])
            elif ten in ('_log_upload', '_log_job') and f.name in ('nhap.py', 'viec.py'):
                them(dt if f.name == 'nhap.py' else hd, doi[2])
            elif ten == 'M.NhatKy':
                for k in n.keywords:
                    if k.arg in ('hanh_dong', 'doi_tuong'):
                        them(hd if k.arg == 'hanh_dong' else dt, k.value)
    assert len(hd) > 40 and len(dt) > 25
    assert not hd - set(X.ACTION_NAME) and not dt - set(X.OBJECT_NAME)
    ts = (GOC / 'ui/web/src/components/lich_su/nhan-nguon.ts').read_text('utf-8')
    khoa = dict(re.findall(r"(\w+): '(ls\.nguon_\w+)'", ts))
    ngon_ngu = (GOC / 'ui/web/src/ngon-ngu.ts').read_text('utf-8')
    chu_vi = {}
    for k, chu in re.findall(r"'(ls\.nguon_\w+)': '([^']+)'", ngon_ngu):  # khối vi đứng trước khối en
        chu_vi.setdefault(k, chu)
    assert {ma: chu_vi[k] for ma, k in khoa.items()} == X.SOURCE_NAME and set(X.SOURCE_NAME) == set(lich_su.SOURCE)
