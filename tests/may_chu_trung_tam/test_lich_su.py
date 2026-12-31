"""Nền nhật ký và lịch sử từng ô (migration c4f8a1e6d2b7, trung_tam/lich_su.py): trigger ghi lich_su cho mọi đường sửa, nhat_ky tự điền
email / nguồn / lượt / mã, hai bảng chỉ thêm, nối lịch sử cũ khi nâng cấp."""

from datetime import date

import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import DBAPIError

from trung_tam import lich_su, nhat_ky
from trung_tam import mo_hinh as M

from . import http_that


@pytest.fixture
def po(phien):
    db = M.Locality(ma='bac_ninh/x', ten_tinh='Bắc Ninh', ten_xa='Xã X')
    phien.add(db)
    phien.flush()
    po = M.OcrSession(dia_ban_id=db.id, ma='p')
    phien.add(po)
    phien.flush()
    return po


def _dong(phien, po, ma_dong='HS1#1', **kw):
    d = M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=ma_dong, ma_ho_so=ma_dong.split('#')[0], gia_tri={'C': 'a', 'V': '1'},
                     may={'_rel': 'x'}, **kw)
    phien.add(d)
    phien.flush()
    return d


def _ls(phien, bang='ra_soat_dong'):
    return phien.execute(select(M.History).where(M.History.bang == bang).order_by(M.History.id)).scalars().all()


def _quen(phien):
    """Trong tiến trình mọi yêu cầu chung một giao dịch: bỏ ngữ cảnh đã đặt trước đó."""
    phien.info.pop('lich_su', None)
    phien.execute(text("SELECT " + ', '.join(f"set_config('banin.{b}', '', true)" for b in lich_su._VARIABLES)))


def test_them_sua_xoa_dong_ra_soat(phien, po):
    _quen(phien)
    d = _dong(phien, po)
    phien.execute(update(M.ReviewRow).where(M.ReviewRow.id == d.id).values(gia_tri={'C': 'b', 'W': '2'}, trang_thai='Đã kiểm', phien_ban=2))
    phien.execute(update(M.ReviewRow).where(M.ReviewRow.id == d.id).values(phien_ban=3))              # không ô nào đổi: không ghi
    phien.execute(delete(M.ReviewRow).where(M.ReviewRow.id == d.id))
    them, sua, xoa = _ls(phien)
    assert (them.viec, them.truoc, them.ma, them.ma_ho_so, them.nhom, them.phien_ocr_id, them.dia_ban_id, them.ban_ghi_id) == (
        'them', None, 'HS1#1', 'HS1', 'ra_soat.xlsx', po.id, po.dia_ban_id, d.id)
    assert {k: them.sau[k] for k in ('C', 'V', '_rel', 'trang_thai')} == {'C': 'a', 'V': '1', '_rel': 'x', 'trang_thai': 'Chưa kiểm'}
    assert sua.viec == 'sua' and sua.truoc == {'C': 'a', 'V': '1', 'trang_thai': 'Chưa kiểm'}
    assert sua.sau == {'C': 'b', 'W': '2', 'trang_thai': 'Đã kiểm'}
    assert xoa.viec == 'xoa' and xoa.sau is None and xoa.truoc['C'] == 'b' and xoa.ban_ghi_id == d.id
    assert {x.nguon for x in (them, sua, xoa)} == {'khac'} and {x.email for x in (them, sua, xoa)} == {None}
    assert len({x.luot for x in (them, sua, xoa)}) == 1                             # cùng một giao dịch


@pytest.mark.chi_python('thử trung_tam.lich_su trên phiên của test')
def test_ngu_canh_theo_phien_va_bo_them(phien, po, vao):
    vao('a@gmail.com', quyen={po.dia_ban_id: 'sua'})
    nd = phien.execute(select(M.User).where(M.User.email == 'a@gmail.com')).scalar_one()
    tb = phien.execute(select(M.Device).where(M.Device.nguoi_dung_id == nd.id)).scalars().first()
    from trung_tam.xac_thuc import CurrentUser
    _quen(phien)
    lich_su.set(phien, CurrentUser(nd, tb, 0), source='gop')
    d = _dong(phien, po)
    lich_su.set(phien, source='tu_dong')
    nhat_ky.write(phien, None, 'sua', 'ra_soat_dong', d.id, before={'ma_dong': 'HS1#1'}, after={'C': 'x'}, locality_id=po.dia_ban_id)
    phien.flush()
    ls = _ls(phien)[-1]
    assert (ls.nguon, ls.email, ls.nguoi_dung_id, ls.thiet_bi_id) == ('gop', 'a@gmail.com', nd.id, tb.id)
    nk = phien.execute(select(M.AuditLog).order_by(M.AuditLog.id.desc()).limit(1).execution_options(populate_existing=True)).scalar_one()
    assert (nk.nguon, nk.email, nk.ma, nk.luot) == ('tu_dong', 'a@gmail.com', 'HS1#1', ls.luot)
    lich_su.set(phien, remove_add=True)
    n = len(_ls(phien))
    d2 = _dong(phien, po, 'HS2#1')
    assert len(_ls(phien)) == n
    phien.execute(update(M.ReviewRow).where(M.ReviewRow.id == d2.id).values(ghi_chu='x'))        # chỉ bỏ dòng thêm, lần sửa vẫn ghi
    assert [x.viec for x in _ls(phien)[n:]] == ['sua']
    with pytest.raises(ValueError):
        lich_su.set(phien, source='la')


def test_luu_o_ra_soat_mang_nguoi_va_cung_luot_voi_nhat_ky(phien, may_khach, vao, po):
    d = _dong(phien, po, trang_thai='Chưa kiểm')
    phien.commit()
    h = vao('b@gmail.com', quyen={po.dia_ban_id: 'sua'})
    bang = may_khach.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=h).json()['dong'][0]
    r = may_khach.patch(f'/api/v1/ra-soat-dong/{d.id}', headers=h, json={'phien_ban': bang['phien_ban'], 'form': {}, 'trang_thai': 'Chưa kiểm',
                                                                        'ghi_chu': 'ghi'})
    assert r.status_code == 200, r.text
    phien.expire_all()
    ls = _ls(phien)[-1]
    assert (ls.viec, ls.email, ls.nguon, ls.sau['ghi_chu'], ls.truoc.get('ghi_chu')) == ('sua', 'b@gmail.com', 'tay', 'ghi', '')
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_dong')).scalar_one()
    assert (nk.luot, nk.email, nk.nguon, nk.ma) == (ls.luot, 'b@gmail.com', 'tay', 'HS1#1')
    assert len(ls.luot) == 32


def test_ba_bang_khac(phien, po):
    db = po.dia_ban_id
    t = M.ParcelTracking(dia_ban_id=db, tab='THEO DÕI', ma_to_thua='1_2', thu_tu=0, gia_tri={'Tên chủ': 'x'})
    q = M.OwnerAssignmentEdit(dia_ban_id=db, ma_to_thua='1_2', gia_tri={'Tên chủ': 'x'})
    don = M.RegistrationForm(dia_ban_id=db, ma_khach='k', ma='D1', khoa_ma='d1', thon='T', ngay_luu=date(2026, 11, 23), nguon='may_tinh', form={'than': {'a': 1}})
    phien.add_all([t, q, don])
    phien.flush()
    t.gia_tri, t.khoa_tim, q.gia_tri, don.form, don.trang_thai = {'Tên chủ': 'y'}, 'y', {'Tên chủ': 'x', 'Ghi chú': 'g'}, {'than': {'a': 2}}, 'huy'
    phien.flush()
    a, b, c = (_ls(phien, x)[-1] for x in ('theo_doi_thua', 'quy_chu_sua', 'don_dkdd'))
    assert (a.nhom, a.ma, a.dia_ban_id, a.truoc, a.sau) == ('THEO DÕI', '1_2', db, {'Tên chủ': 'x'}, {'Tên chủ': 'y'})
    assert (b.ma, b.truoc, b.sau) == ('1_2', {}, {'Ghi chú': 'g'})
    assert (c.ma, c.ma_ho_so, c.truoc['form.than'], c.sau['form.than'], c.sau['trang_thai']) == ('D1', 'D1', {'a': 1}, {'a': 2}, 'huy')


@pytest.mark.parametrize('cau', ["UPDATE nhat_ky SET hanh_dong = 'x'", 'DELETE FROM nhat_ky', 'TRUNCATE nhat_ky', "UPDATE lich_su SET ma = 'x'",
                                 'DELETE FROM lich_su', 'TRUNCATE lich_su'])
def test_chi_them(phien, po, cau):
    phien.execute(text("SELECT set_config('banin.don_nhat_ky', '', true)"))
    _dong(phien, po)
    nhat_ky.write(phien, None, 'sua', 'x')
    phien.flush()
    with pytest.raises(DBAPIError) as e, phien.begin_nested():
        phien.execute(text(cau))
    assert 'chỉ thêm' in str(e.value)
    http_that.cho_xoa_nhat_ky(phien)                                                # CSDL thử, bật tường minh: dọn được
    phien.execute(text(cau))
    phien.execute(text("SELECT set_config('banin.don_nhat_ky', '', true)"))


def test_xoa_nguoi_va_dia_ban_khong_mat_ten_trong_nhat_ky(phien, po):
    nd = M.User(email='mat@gmail.com')
    phien.add(nd)
    phien.flush()
    nk = M.AuditLog(nguoi_dung_id=nd.id, dia_ban_id=po.dia_ban_id, hanh_dong='sua', doi_tuong='x')
    phien.add(nk)
    phien.flush()
    phien.execute(delete(M.User).where(M.User.id == nd.id))
    phien.execute(delete(M.Locality).where(M.Locality.id == po.dia_ban_id))
    phien.refresh(nk)
    assert (nk.email, nk.nguoi_dung_id, nk.dia_ban_id) == ('mat@gmail.com', nd.id, po.dia_ban_id)


# Hai câu chép dữ liệu cũ của migration c4f8a1e6d2b7
# (trung_tam/migrations/versions/20261123_c4f8a1e6d2b7_lich_su_nhat_ky_chi_them.py, đã xóa trong đợt cắt Alembic→sqlx) —
# chép nguyên văn; phần tạo bảng / trigger / cột của migration KHÔNG chép vì CSDL thử đã ở head.
CHEP_RA_SOAT = """
INSERT INTO lich_su (luc, bang, viec, ban_ghi_id, dia_ban_id, phien_ocr_id, nhom, ma, ma_ho_so, truoc, sau, nguoi_dung_id, email,
                     thiet_bi_id, nguon, luot)
SELECT n.luc, 'ra_soat_dong', n.hanh_dong, n.doi_tuong_id::bigint, n.dia_ban_id, coalesce(d.phien_ocr_id, m.phien_ocr_id),
       coalesce(d.bang, m.bang), x.ma_dong, coalesce(d.ma_ho_so, n.sau ->> 'ma_ho_so', n.truoc ->> 'ma_ho_so', split_part(x.ma_dong, '#', 1)),
       CASE n.hanh_dong WHEN 'them' THEN NULL WHEN 'sua' THEN jsonb_strip_nulls(n.truoc - 'ma_dong')
            ELSE jsonb_strip_nulls((n.truoc - 'gia_tri' - 'may') || coalesce(n.truoc -> 'gia_tri', '{}') || coalesce(n.truoc -> 'may', '{}')) END,
       CASE n.hanh_dong WHEN 'xoa' THEN NULL WHEN 'sua' THEN jsonb_strip_nulls(n.sau)
            ELSE jsonb_strip_nulls((n.sau - 'gia_tri' - 'may') || coalesce(n.sau -> 'gia_tri', '{}') || coalesce(n.sau -> 'may', '{}')) END,
       n.nguoi_dung_id, n.email, n.thiet_bi_id, n.nguon, n.luot
FROM nhat_ky n
CROSS JOIN LATERAL (SELECT coalesce(n.truoc ->> 'ma_dong', n.sau ->> 'ma_dong') AS ma_dong) x
LEFT JOIN ra_soat_dong d ON d.id::text = n.doi_tuong_id
LEFT JOIN LATERAL (SELECT min(r.phien_ocr_id) AS phien_ocr_id, min(r.bang) AS bang FROM ra_soat_dong r JOIN phien_ocr p ON p.id = r.phien_ocr_id
                   WHERE d.id IS NULL AND p.dia_ban_id = n.dia_ban_id AND r.ma_dong = x.ma_dong HAVING count(*) = 1) m ON true
WHERE n.doi_tuong = 'ra_soat_dong' AND n.hanh_dong IN ('them', 'sua', 'xoa') AND x.ma_dong IS NOT NULL ORDER BY n.id"""
CHEP_THUA = """
INSERT INTO lich_su (luc, bang, viec, ban_ghi_id, dia_ban_id, nhom, ma, truoc, sau, nguoi_dung_id, email, thiet_bi_id, nguon, luot)
SELECT n.luc, b.ten, n.hanh_dong, coalesce(t.id, q.id), n.dia_ban_id, t.tab, b.ma, jsonb_strip_nulls(n.truoc - 'ma_to_thua'),
       jsonb_strip_nulls(n.sau), n.nguoi_dung_id, n.email, n.thiet_bi_id, n.nguon, n.luot
FROM nhat_ky n
CROSS JOIN LATERAL (SELECT CASE n.doi_tuong WHEN 'quy_chu' THEN 'quy_chu_sua' ELSE 'theo_doi_thua' END AS ten,
                           CASE n.doi_tuong WHEN 'quy_chu' THEN n.doi_tuong_id ELSE n.truoc ->> 'ma_to_thua' END AS ma) b
LEFT JOIN theo_doi_thua t ON n.doi_tuong = 'theo_doi_thua' AND t.id::text = n.doi_tuong_id
LEFT JOIN quy_chu_sua q ON n.doi_tuong = 'quy_chu' AND q.dia_ban_id = n.dia_ban_id AND q.ma_to_thua = n.doi_tuong_id
WHERE n.doi_tuong IN ('quy_chu', 'theo_doi_thua') AND n.hanh_dong = 'sua' AND b.ma IS NOT NULL ORDER BY n.id"""


def test_nang_cap_noi_lich_su_cu(phien, po, ket_noi):
    """Dữ liệu trước 23/11/2026: nhat_ky không có email / lượt; lần sửa của dòng còn, dòng đã thay (mã còn ở một bảng), dòng không còn đâu.

    Không còn downgrade (sqlx không hạ cấp): CSDL thử đã ở head nên gieo thẳng 6 dòng nhat_ky cũ bằng tay rồi chạy trực tiếp hai câu
    CHEP_RA_SOAT / CHEP_THUA của migration c4f8a1e6d2b7 (đã xóa) — chỉ còn kiểm phần CHÉP dữ liệu cũ sang lich_su, không kiểm phần tạo
    bảng / trigger / cột của migration nữa (phần đó do `banin-csdl len` dựng, kiểm ở test_nen.py). Trước khi tạo `d`, đặt bo_them để
    trigger lich_su_ghi bỏ qua dòng THÊM của `d` — bản cũ xóa dòng này nhờ DROP TABLE lich_su khi downgrade. Trên lược đồ hiện tại
    trigger nhat_ky_dien tự điền email='cu@gmail.com', nguon='tay', luot='x'||txid cho 6 dòng gieo (bản cũ điền bằng câu UPDATE của
    migration: email/nguon trùng, luot khác dạng 'nk'||id — test KHÔNG assert luot nên không ảnh hưởng). INSERT vào lich_su trực tiếp
    không chạm trigger lich_su_ghi (trigger đó chỉ gắn trên ra_soat_dong / theo_doi_thua / quy_chu_sua / don_dkdd)."""
    _quen(phien)
    lich_su.set(phien, remove_add=True)
    d = _dong(phien, po)
    phien.flush()
    phien.commit()
    db = po.dia_ban_id
    ket_noi.execute(text("INSERT INTO nguoi_dung (email) VALUES ('cu@gmail.com')"))
    nd = ket_noi.execute(text("SELECT id FROM nguoi_dung WHERE email = 'cu@gmail.com'")).scalar()
    cau = text('INSERT INTO nhat_ky (nguoi_dung_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau) VALUES '
               '(:nd, :db, :hd, :dt, :id, CAST(:truoc AS jsonb), CAST(:sau AS jsonb))')

    def them(hd, dt, id_, truoc, sau):
        ket_noi.execute(cau, {'nd': nd, 'db': db, 'hd': hd, 'dt': dt, 'id': id_, 'truoc': truoc, 'sau': sau})
    them('sua', 'ra_soat_dong', str(d.id), '{"ma_dong": "HS1#1", "C": "z", "W": null}', '{"C": "a"}')
    them('sua', 'ra_soat_dong', str(d.id + 900), '{"ma_dong": "HS1#1", "trang_thai": "Chưa kiểm"}', '{"trang_thai": "Đã kiểm"}')
    them('xoa', 'ra_soat_dong', str(d.id + 901), '{"ma_dong": "HS9#1", "ma_ho_so": "HS9", "trang_thai": "Chưa kiểm", "ghi_chu": "", '
         '"gia_tri": {"C": "q"}, "may": {"_rel": "r"}}', 'null')                    # ORM cũ lưu None thành JSON null
    them('sua', 'quy_chu', '5_6', '{"Tên chủ": "x"}', '{"Tên chủ": "y"}')
    them('sua', 'dia_ban', 'abc', 'null', 'null')
    them('them', 'ra_soat_dong', str(d.id + 902), 'null', '{"ma_dong": "HS8#1", "ma_ho_so": "HS8", "gia_tri": {"C": "t"}, "may": {}}')
    ket_noi.execute(text(CHEP_RA_SOAT))
    ket_noi.execute(text(CHEP_THUA))
    phien.expire_all()
    ls = _ls(phien)
    assert [(x.viec, x.ma, x.phien_ocr_id, x.nhom, x.ma_ho_so, x.truoc, x.sau) for x in ls] == [
        ('sua', 'HS1#1', po.id, 'ra_soat.xlsx', 'HS1', {'C': 'z'}, {'C': 'a'}),
        ('sua', 'HS1#1', po.id, 'ra_soat.xlsx', 'HS1', {'trang_thai': 'Chưa kiểm'}, {'trang_thai': 'Đã kiểm'}),
        ('xoa', 'HS9#1', None, None, 'HS9', {'ma_dong': 'HS9#1', 'ma_ho_so': 'HS9', 'trang_thai': 'Chưa kiểm', 'ghi_chu': '', 'C': 'q', '_rel': 'r'},
         None),
        ('them', 'HS8#1', None, None, 'HS8', None, {'ma_dong': 'HS8#1', 'ma_ho_so': 'HS8', 'C': 't'})]
    assert {(x.email, x.nguon, x.nguoi_dung_id) for x in ls} == {('cu@gmail.com', 'tay', nd)}
    assert [(x.ma, x.sau) for x in _ls(phien, 'quy_chu_sua')] == [('5_6', {'Tên chủ': 'y'})]
