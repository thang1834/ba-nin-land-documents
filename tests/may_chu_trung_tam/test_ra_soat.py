"""Rà soát OCR trên máy chủ trung tâm (GĐ3): nhập bảng xlsx của một phiên vào CSDL, đọc bảng đúng dạng giao diện trên máy, lưu / thêm
dòng chép / xóa dòng với khóa lạc quan theo dòng, chống gửi trùng, nhật ký, sự kiện, quyền theo địa bàn."""

import json
from datetime import date

import pytest
from sqlalchemy import func, select

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.quan_tri import main as lenh_quan_tri
from trung_tam.quan_tri import import_review

from . import http_that

PHIEN_MAY = 'phien_2026-11-15'
MA_DON = 'CHUACOGIAY_01234_5_67'


def _dong(_id, ma, **kw):
    _, review = RS.error()
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Đủ', '_issues': [], '_fields_src': {}})
    r.update(kw)
    return r


@pytest.fixture
def goc(tmp_path):
    """Thư mục dự án giả: data/tinh_t/xa_p/dot/<phiên>/ra_soat.xlsx do chính Bước 4 (review.write_review) ghi."""
    _, review = RS.error()
    goc = tmp_path / 'du_an'
    d = goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY
    d.mkdir(parents=True)
    dong = [_dong('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN GIẢ', I='012345678901', J=date(1974, 11, 2),
                  K='Nam', T='12', U='34', Z='ONT', AA=86.3, X='Thôn A, Xã P'),
            _dong('HS1#2', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='TRẦN THỊ GIẢ', I='012345678902', J='1980', T='12', U='34',
                  _issues=['Ngày sinh không đủ ngày']),
            _dong('HS2#1', 'HS2', H='LÊ VĂN GIẢ', _phan_loai='Thiếu C, D', _issues=['Cột C trống', 'Cột D trống']),
            _dong(f'{MA_DON}#1', MA_DON, C=MA_DON, H='PHẠM VĂN ĐƠN', I='012345678903', J=date(1990, 5, 5), T='5', U='67', AY='Loại 5')]
    review.write_review(d / 'ra_soat.xlsx', dong, [], {'HS1': (1, 1), 'HS2': (1, 1), MA_DON: (1, 1)})
    return goc


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
    phien.add(db)
    phien.commit()
    return db


@pytest.fixture
def bang(phien, dia_ban, goc):
    """Bảng đã nhập → id phiên OCR."""
    assert import_review(phien, 'tinh_t/xa_p', PHIEN_MAY, goc) == {'ra_soat.xlsx': 4}
    phien.commit()
    return phien.execute(select(M.OcrSession.id)).scalar_one()


def _doc(kh, h, po_id):
    r = kh.get(f'/api/v1/phien-ocr/{po_id}/ra-soat', headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _theo_ma(d):
    return {x['_id']: x for x in d['dong']}


def _luu(kh, h, dong, form=None, trang_thai=None, ghi_chu=None, chep=False, phien_ban=None, **header):
    than = {'phien_ban': dong['phien_ban'] if phien_ban is None else phien_ban, 'form': form or {},
            'trang_thai': trang_thai or dong['_trang_thai'], 'ghi_chu': dong['_ghi_chu_kiem'] if ghi_chu is None else ghi_chu}
    duong = f'/api/v1/ra-soat-dong/{dong["id"]}'
    return kh.post(duong + '/chep', headers={**h, **header}, json=than) if chep else kh.patch(duong, headers={**h, **header}, json=than)


def _su_kien(kh, h, tu=0):
    r = kh.get(f'/api/v1/su-kien?tu={tu}&mot_lan=1', headers=h)
    assert r.status_code == 200
    ds = []
    for khoi in r.text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong:
            ds.append({'id': int(dong['id']), 'loai': dong['event'], **json.loads(dong['data'])})
    return ds


# ------------------------------------------------------------------------------------------------------------ nhập + đọc
def test_trang_thai_khop_loi():
    _, review = RS.error()
    assert list(M.REVIEW_STATUS) == review.STATUSES and RS.REL_ADD_MANUAL == 'Dòng người kiểm thêm tay'


def test_nhap_roi_doc_ra_dung_dang_dong_cua_giao_dien_tren_may(phien, may_khach, vao, dia_ban, goc, bang):
    """Dòng máy chủ trả = đúng dong_json mà giao diện trên máy tính từ cùng file xlsx (cùng quy tắc lõi) + id, phien_ban."""
    ra_soat, review = RS.error()
    d = _doc(may_khach, vao('a@gmail.com', quyen={dia_ban.id: 'xem'}), bang)
    tu_file = review.read_review(goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY / 'ra_soat.xlsx', full=True)
    theo_ma = {}
    for r in tu_file:
        theo_ma.setdefault(r['_ma_ho_so'], []).append(r)
    mong = {r['_id']: ra_soat.row_json(r, theo_ma[r['_ma_ho_so']]) for r in tu_file}
    assert [x['_id'] for x in d['dong']] == [f'{MA_DON}#1', 'HS1#1', 'HS1#2', 'HS2#1']          # theo mã hồ sơ rồi số dòng
    for x in d['dong']:
        assert {k: v for k, v in x.items() if k not in ('id', 'phien_ban')} == mong[x['_id']] and x['phien_ban'] == 1
    m = _theo_ma(d)
    assert m['HS1#1']['D'] == '2003-10-06' and m['HS1#1']['J'] == '02/11/1974' and m['HS1#1']['AA'] == '86.3'
    assert m['HS1#2']['J'] == '1980' and m['HS2#1']['muc'] == 'do' and 'C' in m['HS2#1']['_yellow']
    assert m[f'{MA_DON}#1']['la_dong_don'] is True and m['HS2#1']['ly_do_khong_xoa']
    assert d['thong_ke'] == {'tong': 4, 'da': 0, 'loai': 0, 'chua': 4} and d['bang'] == 'ra_soat.xlsx' and d['cac_bang'] == ['ra_soat.xlsx']
    assert d['goi_y']['dia_chi'] == ['Thôn A, Xã P'] and d['goi_y']['loai_dat'][:2] == ['', 'ONT'] and d['ten_cot']['H'] == 'Họ và tên'
    assert d['bo_cuc']['don'][0][0] == ['C', 'H'] and d['phien'] == {'id': bang, 'ma': PHIEN_MAY, 'dia_ban_id': dia_ban.id}
    bg = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS1#1')).scalar_one()
    assert bg.gia_tri['D'] == {'ngay': '2003-10-06'} and bg.gia_tri['AA'] == 86.3 and 'E' not in bg.gia_tri
    assert bg.may['_file_gcn'] == 'HS1-GCN.pdf' and bg.may['_so_trang'] == '2 / 2'


def test_danh_sach_phien_va_quyen(may_khach, vao, dia_ban, bang):
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    la = vao('la@gmail.com')
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/phien-ocr', headers=xem).json()
    assert ds == [{'id': bang, 'ma': PHIEN_MAY, 'ten': PHIEN_MAY, 'bang': [{'ten': 'ra_soat.xlsx', 'tong': 4, 'da': 0, 'loai': 0, 'chua': 4}]}]
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/phien-ocr', headers=la).status_code == 403
    assert may_khach.get(f'/api/v1/phien-ocr/{bang}/ra-soat', headers=la).status_code == 403
    assert may_khach.get(f'/api/v1/phien-ocr/{bang}/ra-soat').status_code == 401
    assert may_khach.get(f'/api/v1/phien-ocr/{bang}/ra-soat?bang=khac.xlsx', headers=xem).status_code == 404
    assert may_khach.get('/api/v1/phien-ocr/999999/ra-soat', headers=xem).status_code == 404
    d = _theo_ma(_doc(may_khach, xem, bang))['HS1#1']
    assert _luu(may_khach, xem, d, {'H': 'X'}).status_code == 403                               # quyền xem không sửa được
    assert _luu(may_khach, xem, d, chep=True).status_code == 403
    assert may_khach.delete(f'/api/v1/ra-soat-dong/{d["id"]}?phien_ban=1', headers=xem).status_code == 403


def test_nhap_lai_khong_de_tru_khi_ghi_de(phien, may_khach, vao, dia_ban, goc, bang):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    d = _theo_ma(_doc(may_khach, h, bang))['HS1#1']
    assert _luu(may_khach, h, d, trang_thai='Đã kiểm').status_code == 200
    with pytest.raises(SystemExit, match='không nhập đè'):
        import_review(phien, 'tinh_t/xa_p', PHIEN_MAY, goc)
    assert _doc(may_khach, h, bang)['thong_ke']['da'] == 1                                      # việc đã kiểm trên máy chủ còn nguyên
    assert import_review(phien, 'tinh_t/xa_p', PHIEN_MAY, goc, overwrite=True) == {'ra_soat.xlsx': 4}
    phien.commit()
    assert _doc(may_khach, h, bang)['thong_ke'] == {'tong': 4, 'da': 0, 'loai': 0, 'chua': 4}
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'nhap').order_by(M.AuditLog.id)).scalars().all()
    assert [n.sau['ghi_de'] for n in nk] == [False, True] and nk[1].truoc == {'so_dong': 4}
    with pytest.raises(SystemExit, match='Không thấy bảng'):
        import_review(phien, 'tinh_t/xa_p', 'phien_khong_co', goc)
    with pytest.raises(SystemExit, match='chưa có trong CSDL'):
        import_review(phien, 'tinh_t/xa_khac', PHIEN_MAY, goc)


def test_nhap_de_chi_sua_dong_khac(phien, dia_ban):
    """Nhập đè so theo ID dòng: dòng không đổi giữ nguyên (id, phien_ban, không lịch sử), dòng khác thì sửa, thêm / xóa phần chênh —
    bảng cuối như nhập mới từ cùng file."""
    def dong(_id, ma, **kw):
        return {**_dong(_id, ma, **kw), '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_issues': '', '_yellow': set()}

    def noi_dung(ma_phien):
        po = phien.execute(select(M.OcrSession).where(M.OcrSession.ma == ma_phien)).scalar_one()
        return po, {b.ma_dong: (b.ma_ho_so, b.trang_thai, b.ghi_chu, b.gia_tri, b.may) for b in RS.read_table(phien, po.id, 'ra_soat.xlsx')}
    cu = [dong('HS1#1', 'HS1', H='A', AA=100), dong('HS1#2', 'HS1', H='B', D=date(2003, 10, 6)), dong('HS2#1', 'HS2', H='C'),
          dong('', 'HS2', H='THÊM BẰNG EXCEL')]
    moi = [dong('HS3#1', 'HS3', H='D'), dong('HS1#1', 'HS1', H='A', AA=100.0), dong('HS1#2', 'HS1', H='B', D=date(2003, 10, 6)),
           {**dong('HS2#1', 'HS2', H='C'), '_yellow': {'H'}, '_trang_thai': 'Đã kiểm'}]
    RS.import_table(phien, dia_ban, 'p', 'ra_soat.xlsx', cu)
    phien.commit()
    po, _ = noi_dung('p')
    id_cu = {b.ma_dong: b.id for b in RS.read_table(phien, po.id, 'ra_soat.xlsx')}
    so_ls = phien.execute(select(func.max(M.History.id))).scalar()

    def lich_su():
        return [(x.viec, x.ma, sorted(x.sau or x.truoc)) for x in phien.execute(select(M.History).where(M.History.id > so_ls).order_by(M.History.id)).scalars()]
    RS.import_table(phien, dia_ban, 'p', 'ra_soat.xlsx', cu, overwrite=True)                          # không đổi gì
    phien.commit()
    assert lich_su() == [] and {b.ma_dong: b.id for b in RS.read_table(phien, po.id, 'ra_soat.xlsx')} == id_cu
    RS.import_table(phien, dia_ban, 'p', 'ra_soat.xlsx', moi, overwrite=True)
    RS.import_table(phien, dia_ban, 'p_moi', 'ra_soat.xlsx', moi)
    phien.commit()
    phien.expire_all()
    assert noi_dung('p')[1] == noi_dung('p_moi')[1] and set(noi_dung('p')[1]) == {'HS1#1', 'HS1#2', 'HS2#1', 'HS3#1'}
    b = {x.ma_dong: x for x in RS.read_table(phien, po.id, 'ra_soat.xlsx')}
    assert {k: b[k].id for k in ('HS1#1', 'HS1#2', 'HS2#1')} == {k: id_cu[k] for k in ('HS1#1', 'HS1#2', 'HS2#1')}
    assert (b['HS1#1'].phien_ban, b['HS1#2'].phien_ban, b['HS2#1'].phien_ban) == (1, 1, 2)
    ls = [x for x in lich_su() if x[0] != 'them']
    assert ls == [('sua', 'HS2#1', ['_yellow', 'trang_thai']), ('xoa', 'HS2#tay1', ls[-1][2])]
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_bang', M.AuditLog.doi_tuong_id == str(po.id)).order_by(M.AuditLog.id)).scalars().all()
    assert [{k: n.sau[k] for k in ('them', 'sua', 'xoa')} for n in nk] == [
        {'them': 4, 'sua': 0, 'xoa': 0}, {'them': 0, 'sua': 0, 'xoa': 0}, {'them': 1, 'sua': 1, 'xoa': 1}]


def test_nhap_dong_khong_id_va_id_trung(phien, dia_ban):
    dong = [_dong('HS1#1', 'HS1'), _dong('', 'HS1', H='THÊM BẰNG EXCEL'), _dong('HS1#tay1', 'HS1')]
    for r in dong:
        r.update({'_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_issues': '', '_yellow': set()})
    assert RS.import_table(phien, dia_ban, 'p', 'ra_soat.xlsx', dong) == 3
    assert sorted(phien.execute(select(M.ReviewRow.ma_dong)).scalars()) == ['HS1#1', 'HS1#tay1', 'HS1#tay2']
    with pytest.raises(SystemExit, match='ID dòng trùng'):
        RS.import_table(phien, dia_ban, 'p2', 'ra_soat.xlsx', [dong[0], dong[0]])
    with pytest.raises(SystemExit, match='không có Mã hồ sơ'):
        RS.import_table(phien, dia_ban, 'p3', 'ra_soat.xlsx', [{**dong[0], '_ma_ho_so': ''}])


@pytest.mark.usefixtures('db_url_gia')
def test_lenh_nhap_ra_soat(monkeypatch, phien, dia_ban, goc, capsys):
    """Lệnh dòng lệnh: chạy trong giao dịch riêng của nó — ở đây thay engine bằng phiên của test để không đụng CSDL thật."""
    import trung_tam.quan_tri as QT

    class NhaMay:
        def begin(self):
            return self

        def __enter__(self):
            return phien

        def __exit__(self, *a):
            phien.flush()

    monkeypatch.setattr(QT, 'create_db_engine', lambda url: type('E', (), {'dispose': lambda self: None})())
    monkeypatch.setattr(QT, 'create_factory', lambda e: NhaMay())
    assert lenh_quan_tri(['nhap-ra-soat', 'tinh_t/xa_p', PHIEN_MAY, '--goc', str(goc), '--bang', 'ra_soat.xlsx']) == 0
    assert 'đã nhập 4 dòng' in capsys.readouterr().out
    assert phien.execute(select(func.count()).select_from(M.ReviewRow)).scalar() == 4


# ------------------------------------------------------------------------------------------------------------ lưu
def test_luu_doi_kieu_nhu_giao_dien_tren_may_va_ghi_nhat_ky(phien, may_khach, vao, dia_ban, bang):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    d = _theo_ma(_doc(may_khach, h, bang))['HS1#2']
    r = _luu(may_khach, h, d, {'J': '5/3/1980', 'AA': '120.50', 'Z': 'odt', 'K': 'Nữ', 'D': '', 'H': ' Trần Thị Giả '}, 'Đã kiểm', 'đã xem ảnh')
    assert r.status_code == 200, r.text
    kq = r.json()
    moi = kq['dong']
    assert kq['khong_doi'] is False and kq['thong_bao'] == 'Đã lưu HS1#2' and moi['phien_ban'] == 2
    assert (moi['J'], moi['AA'], moi['Z'], moi['K'], moi['D'], moi['H']) == ('05/03/1980', '120.5', 'ODT', 'Nữ', '', 'Trần Thị Giả')
    assert moi['_trang_thai'] == 'Đã kiểm' and moi['_ghi_chu_kiem'] == 'đã xem ảnh'
    bg = phien.execute(select(M.ReviewRow).where(M.ReviewRow.id == d['id'])).scalar_one()
    phien.refresh(bg)
    assert bg.gia_tri['J'] == {'ngay': '1980-03-05'} and bg.gia_tri['AA'] == 120.5 and 'D' not in bg.gia_tri and bg.phien_ban == 2
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_dong')).scalar_one()
    assert nk.hanh_dong == 'sua' and nk.dia_ban_id == dia_ban.id and nk.truoc['ma_dong'] == 'HS1#2'
    assert nk.truoc['J'] == '1980' and nk.sau['J'] == {'ngay': '1980-03-05'} and nk.truoc['D'] == {'ngay': '2003-10-06'} and nk.sau['D'] is None
    assert nk.truoc['trang_thai'] == 'Chưa kiểm' and nk.sau['trang_thai'] == 'Đã kiểm' and 'C' not in nk.sau
    # gửi lại nguyên form: không đổi gì, không tăng phiên bản, không thêm nhật ký
    r2 = _luu(may_khach, h, moi, {'J': '05/03/1980', 'AA': '120.5'})
    assert r2.json()['khong_doi'] is True and r2.json()['dong']['phien_ban'] == 2
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_dong')).scalar() == 1


def test_luu_sai_thi_422_khong_ghi(phien, may_khach, vao, dia_ban, bang):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    m = _theo_ma(_doc(may_khach, h, bang))
    d = m['HS1#1']
    for form, tt, truong in (({'AA': '12,5,1'}, None, 'form'), ({'K': 'Khác'}, None, 'form.K'), ({'D': '32/01/2020'}, None, 'form.D'),
                             ({'KHONG': 'x'}, None, 'form'), ({}, 'Xong', 'trang_thai')):
        r = _luu(may_khach, h, d, form, tt)
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and r.json()['truong'] == truong, (form, r.text)
    assert _luu(may_khach, h, m[f'{MA_DON}#1'], {'D': '2020-01-01'}).status_code == 422          # dòng đơn không có ô D
    assert 'không phải số' in _luu(may_khach, h, d, {'AA': '12,5,1'}).json()['loi']                  # một dấu phẩy thì tự đổi (21/11/2026)
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_dong')).scalar() == 0
    assert _theo_ma(_doc(may_khach, h, bang))['HS1#1']['phien_ban'] == 1


def test_dong_don_c_tinh_theo_ma_xa_cua_dia_ban(may_khach, vao, dia_ban, bang):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    d = _theo_ma(_doc(may_khach, h, bang))[f'{MA_DON}#1']
    kq = _luu(may_khach, h, d, {'U': '68', 'C': 'trình duyệt gửi bừa'}).json()
    assert kq['dong']['C'] == 'CHUACOGIAY_01234_5_68' and kq['thong_bao'] == f'Đã lưu {MA_DON}#1 — C thành CHUACOGIAY_01234_5_68'
    b = _doc(may_khach, h, bang)
    assert b['ma_xa'] == '01234'                                                                        # trang tính C khi gõ V / W
    kq = _luu(may_khach, h, _theo_ma(b)[f'{MA_DON}#1'], {'V': '105', 'W': '7'}).json()                  # 19/11/2026: C theo V/W
    assert kq['dong']['C'] == 'CHUACOGIAY_01234_105_7'


def test_hai_nguoi_sua_cung_dong_nguoi_sau_409_khac_dong_thi_khong_cham_nhau(may_khach, vao, dia_ban, bang):
    a, b = vao('a@gmail.com', quyen={dia_ban.id: 'sua'}), vao('b@gmail.com', quyen={dia_ban.id: 'sua'})
    m = _theo_ma(_doc(may_khach, a, bang))
    assert _luu(may_khach, a, m['HS1#1'], {'H': 'NGUYỄN VĂN A'}).status_code == 200
    assert _luu(may_khach, b, m['HS1#2'], {'H': 'TRẦN THỊ B'}).status_code == 200              # dòng khác: không chạm nhau
    r = _luu(may_khach, b, m['HS1#1'], {'I': '999999999999'})                                   # cùng dòng, bản đã cũ
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    hien = r.json()['hien_tai']
    assert hien['H'] == 'NGUYỄN VĂN A' and hien['I'] == '012345678901' and hien['phien_ban'] == 2
    assert _luu(may_khach, b, hien, {'I': '999999999999'}).json()['dong']['phien_ban'] == 3    # sửa lại trên bản mới thì được
    sau = _theo_ma(_doc(may_khach, a, bang))['HS1#1']
    assert (sau['H'], sau['I']) == ('NGUYỄN VĂN A', '999999999999')                            # không ai mất sửa


def test_gui_lai_cung_khoa_khong_luu_hai_lan(phien, may_khach, vao, dia_ban, bang):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    d = _theo_ma(_doc(may_khach, h, bang))['HS1#1']
    r1 = _luu(may_khach, h, d, {'H': 'TÊN MỚI'}, **{'Idempotency-Key': 'k-luu'})
    r2 = _luu(may_khach, h, d, {'H': 'TÊN MỚI'}, **{'Idempotency-Key': 'k-luu'})            # mất mạng, app gửi lại y nguyên
    assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json() and r2.headers['Idempotent-Replayed'] == 'true'
    assert r1.json()['dong']['phien_ban'] == 2
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_dong')).scalar() == 1
    c1 = _luu(may_khach, h, r1.json()['dong'], chep=True, **{'Idempotency-Key': 'k-chep'})
    c2 = _luu(may_khach, h, r1.json()['dong'], chep=True, **{'Idempotency-Key': 'k-chep'})
    assert c1.status_code == c2.status_code == 201 and c1.json() == c2.json()
    assert phien.execute(select(func.count()).select_from(M.ReviewRow)).scalar() == 5        # chỉ một dòng chép


# ------------------------------------------------------------------------------------------------------------ thêm dòng chép, xóa
def test_them_dong_chep_roi_xoa(phien, may_khach, vao, dia_ban, bang):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    d = _theo_ma(_doc(may_khach, h, bang))['HS1#1']
    r = _luu(may_khach, h, d, {'H': 'NGƯỜI THỨ HAI'}, chep=True)
    assert r.status_code == 201, r.text
    kq = r.json()
    moi = kq['dong_moi']
    assert kq['dong']['H'] == 'NGƯỜI THỨ HAI' and kq['dong']['phien_ban'] == 2                 # ô đã sửa của dòng gốc cũng lưu
    assert moi['_id'] == 'HS1#tay1' and moi['H'] == 'NGƯỜI THỨ HAI' and moi['C'] == 'AB 400400' and moi['D'] == '2003-10-06'
    assert moi['_trang_thai'] == 'Chưa kiểm' and moi['_ghi_chu_kiem'] == 'Chép từ dòng HS1#1' and moi['ly_do_khong_xoa'] == ''
    assert 'Đã thêm dòng HS1#tay1' in kq['thong_bao'] and 'cũng đã lưu' in kq['thong_bao']
    bg = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS1#tay1')).scalar_one()
    assert bg.may == {'_rel': 'Dòng người kiểm thêm tay', '_file_gcn': 'HS1-GCN.pdf', '_file_gt': 'HS1-GT.pdf'}
    moi2 = _luu(may_khach, h, kq['dong'], chep=True).json()['dong_moi']
    assert moi2['_id'] == 'HS1#tay2'
    assert [x['_id'] for x in _doc(may_khach, h, bang)['dong']][1:5] == ['HS1#1', 'HS1#2', 'HS1#tay1', 'HS1#tay2']
    # xóa: sai phiên bản → 409; đúng → xóa hẳn, bản cũ còn trong nhật ký; thêm lại không trùng ID còn lại
    assert may_khach.delete(f'/api/v1/ra-soat-dong/{moi["id"]}?phien_ban=9', headers=h).status_code == 409
    x = may_khach.delete(f'/api/v1/ra-soat-dong/{moi["id"]}?phien_ban=1', headers=h)
    assert x.status_code == 200 and x.json() == {'ok': True, 'id': moi['id'], 'thong_bao': 'Đã xóa dòng HS1#tay1'}
    assert may_khach.delete(f'/api/v1/ra-soat-dong/{moi["id"]}?phien_ban=1', headers=h).status_code == 404
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'xoa')).scalar_one()
    assert nk.truoc['ma_dong'] == 'HS1#tay1' and nk.truoc['gia_tri']['H'] == 'NGƯỜI THỨ HAI'
    assert _luu(may_khach, h, kq['dong'], chep=True).json()['dong_moi']['_id'] == 'HS1#tay3'
    assert _doc(may_khach, h, bang)['thong_ke']['tong'] == 6


def test_khong_xoa_dong_may_doc_cuoi_cung_cua_ho_so(may_khach, vao, dia_ban, bang):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    m = _theo_ma(_doc(may_khach, h, bang))
    r = may_khach.delete(f'/api/v1/ra-soat-dong/{m["HS2#1"]["id"]}?phien_ban=1', headers=h)
    assert r.status_code == 422 and r.json()['ma'] == 'khong_duoc_xoa' and 'dòng máy đọc cuối cùng' in r.json()['loi']
    assert may_khach.delete(f'/api/v1/ra-soat-dong/{m["HS1#2"]["id"]}?phien_ban=1', headers=h).status_code == 200   # HS1 còn #1
    r = may_khach.delete(f'/api/v1/ra-soat-dong/{m["HS1#1"]["id"]}?phien_ban=1', headers=h)
    assert r.status_code == 422 and r.json()['ma'] == 'khong_duoc_xoa'                                              # giờ #1 là cuối cùng


# ------------------------------------------------------------------------------------------------------------ sự kiện
def test_su_kien_cho_nguoi_dang_mo_bang(may_khach, vao, dia_ban, bang):
    a = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    la = vao('la@gmail.com')
    d = _doc(may_khach, xem, bang)                                                              # người xem mở bảng, nhớ con trỏ
    goc = _theo_ma(d)['HS1#1']
    moi = _luu(may_khach, a, goc, {'H': 'ĐỔI TÊN'}, chep=True).json()
    may_khach.delete(f'/api/v1/ra-soat-dong/{moi["dong_moi"]["id"]}?phien_ban=1', headers=a)
    sk = [s for s in _su_kien(may_khach, xem, d['su_kien_id']) if s['doi_tuong'] == 'ra_soat_dong']
    assert [s['loai'] for s in sk] == ['sua', 'them', 'xoa']
    assert sk[0]['du_lieu']['dong']['H'] == 'ĐỔI TÊN' and sk[0]['du_lieu']['dong']['phien_ban'] == 2
    assert sk[0]['du_lieu']['phien_ocr_id'] == bang and sk[0]['du_lieu']['bang'] == 'ra_soat.xlsx'
    assert sk[1]['du_lieu']['dong']['_id'] == 'HS1#tay1' and sk[2]['du_lieu'] == {'phien_ocr_id': bang, 'bang': 'ra_soat.xlsx',
                                                                                  'id': moi['dong_moi']['id'], 'ma_dong': 'HS1#tay1'}
    assert not [s for s in _su_kien(may_khach, la) if s['doi_tuong'].startswith('ra_soat')]     # không có quyền địa bàn: không nhận


# ------------------------------------------------------------------------------------------------------------ nhiều giao dịch thật
def test_them_chep_va_xoa_song_song_tren_cung_ho_so(may_khach_that):
    """Các test trên dùng chung MỘT kết nối nên không có hai giao dịch thật chạy cùng lúc. Ở đây app dùng thẳng engine (mỗi yêu cầu một
    kết nối, commit thật): 6 người thêm dòng chép cùng hồ sơ cùng lúc → đủ 6 ID #tay<n> khác nhau, không ai lỗi (người sau phải đọc
    lại sau khi chờ khóa); hai người xóa hai dòng máy đọc của một hồ sơ cùng lúc → chỉ một dòng bị xóa. Dữ liệu commit thật, xong xóa."""
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import delete
    kh, nm = may_khach_that
    dong = [_dong(i, 'HS1', H='NGƯỜI GIẢ') for i in ('HS1#1', 'HS1#2')]
    for r in dong:
        r.update({'_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_issues': '', '_yellow': set()})
    with nm.begin() as p:
        db = M.Locality(ma='song_song/thu', ten_tinh='T', ten_xa='X')
        nd = M.User(email='song-song@gmail.com', vai='admin')
        p.add_all([db, nd])
        p.flush()
        RS.import_table(p, db, 'p', 'ra_soat.xlsx', dong)
        db_id, nd_id = db.id, nd.id
    try:
        r = kh.post('/api/v1/dang-nhap/google', json={'id_token': 'gia:song-song@gmail.com', 'thiet_bi': {'ten': 'Máy', 'loai': 'windows'}})
        h = {'Authorization': f'Bearer {r.json()["phien"]}'}
        po_id = kh.get(f'/api/v1/dia-ban/{db_id}/phien-ocr', headers=h).json()[0]['id']
        m = _theo_ma(_doc(kh, h, po_id))
        with ThreadPoolExecutor(6) as ex:
            kq = list(ex.map(lambda i: _luu(kh, h, m['HS1#1' if i % 2 else 'HS1#2'], chep=True), range(6)))
        assert [r.status_code for r in kq] == [201] * 6, [r.text for r in kq if r.status_code != 201]
        assert sorted(r.json()['dong_moi']['_id'] for r in kq) == [f'HS1#tay{n}' for n in range(1, 7)]
        with ThreadPoolExecutor(2) as ex:
            xoa = list(ex.map(lambda k: kh.delete(f'/api/v1/ra-soat-dong/{m[k]["id"]}?phien_ban=1', headers=h).status_code,
                              ['HS1#1', 'HS1#2']))
        assert sorted(xoa) == [200, 422]
    finally:
        with nm.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(delete(M.AuditLog).where((M.AuditLog.dia_ban_id == db_id) | (M.AuditLog.nguoi_dung_id == nd_id)))
            p.execute(delete(M.History).where(M.History.dia_ban_id == db_id))
            p.execute(delete(M.Locality).where(M.Locality.id == db_id))
            p.execute(delete(M.User).where(M.User.id == nd_id))


# ------------------------------------------------------------------------------------------------------------ bảng cũ thiếu cột
def test_bang_cu_thieu_cot_nho_cot_vang_va_bo_khi_nguoi_kiem_dien(phien, may_khach, vao, dia_ban, goc):
    """Bảng tạo trước 05/11/2026 không có cột AJ / AK / AL: cột vắng khác ô trống (Bước 5 giữ giá trị máy đọc của cột vắng). CSDL nhớ
    cột vắng theo từng dòng; người kiểm điền ô của cột đó thì dòng ấy có cột — dòng khác vẫn vắng."""
    import openpyxl
    _, review = RS.error()
    tep = goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY / 'ra_soat.xlsx'
    wb = openpyxl.load_workbook(tep)
    ws = wb[review.SHEET]
    for tieu_de in ('AL · Nguồn gốc 3', 'AK · Diện tích 3', 'AJ · Loại đất 3'):
        ws.delete_cols(next(c.column for c in ws[1] if c.value == tieu_de))
    wb.save(tep)
    assert 'AK' not in review.read_review(tep, full=True)[0]
    import_review(phien, 'tinh_t/xa_p', PHIEN_MAY, goc)
    phien.commit()
    bg = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS1#1')).scalar_one()
    assert bg.may['_khong_cot'] == ['AJ', 'AK', 'AL'] and 'AK' not in RS.row_from_record(bg) and 'AA' in RS.row_from_record(bg)
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    po_id = phien.execute(select(M.OcrSession.id)).scalar_one()
    d = _theo_ma(_doc(may_khach, h, po_id))['HS1#1']
    assert (d['AJ'], d['AK'], d['AL']) == ('', '', '')                                         # form vẫn hiện ô, để trống
    assert _luu(may_khach, h, d, {'AK': ''}).json()['khong_doi'] is True                       # gửi lại ô trống: không tính là sửa
    moi = _luu(may_khach, h, d, {'AK': '12.5', 'H': 'TÊN MỚI'}).json()['dong']
    assert moi['AK'] == '12.5'
    phien.refresh(bg)
    assert bg.may['_khong_cot'] == ['AJ', 'AL'] and bg.gia_tri['AK'] == 12.5 and bg.may['_file_gcn'] == 'HS1-GCN.pdf'
    khac = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS2#1')).scalar_one()
    assert khac.may['_khong_cot'] == ['AJ', 'AK', 'AL']                                        # dòng khác không đổi


# ------------------------------------------------------------------------------------------------------------ ai đang làm hồ sơ nào
def test_dang_lam_thay_nguoi_khac(may_khach, vao, phien, dia_ban, bang):
    a, b = vao('an@gmail.com', quyen={dia_ban.id: 'sua'}), vao('binh@gmail.com', quyen={dia_ban.id: 'xem'})
    nd_b = phien.query(M.User).filter_by(email='binh@gmail.com').one()
    nd_b.ho_ten = 'Trần Bình'
    phien.commit()
    duong = f'/api/v1/dia-ban/{dia_ban.id}/dang-lam'
    r = may_khach.put(duong, headers=a, json={'tab': 't1', 'phien_ocr_id': bang, 'bang': 'ra_soat.xlsx', 'ma_ho_so': 'HS1', 'ma_dong': 'HS1#1'})
    assert r.status_code == 200, r.text
    assert r.json() == {'nguoi': []}                                    # chính mình không hiện
    r = may_khach.put(duong, headers=b, json={'tab': 't2', 'phien_ocr_id': bang, 'bang': 'ra_soat.xlsx', 'ma_ho_so': 'HS2', 'ma_dong': 'HS2#1'})
    assert r.json()['nguoi'] == [{'nguoi_dung_id': phien.query(M.User).filter_by(email='an@gmail.com').one().id, 'ten': 'an',
                                  'phien_ocr_id': bang, 'phien': PHIEN_MAY, 'bang': 'ra_soat.xlsx', 'ma_ho_so': 'HS1', 'ma_dong': 'HS1#1'}]
    r = may_khach.put(duong, headers=a, json={'tab': 't1', 'phien_ocr_id': bang, 'bang': 'ra_soat.xlsx', 'ma_ho_so': 'HS1', 'ma_dong': 'HS1#2'})
    assert [(n['ten'], n['ma_ho_so']) for n in r.json()['nguoi']] == [('Trần Bình', 'HS2')]
    # rời trang → người kia không còn thấy
    assert may_khach.delete(duong, headers=b, params={'tab': 't2'}).status_code == 204
    assert may_khach.put(duong, headers=a, json={'tab': 't1', 'phien_ocr_id': bang, 'ma_ho_so': 'HS1'}).json() == {'nguoi': []}
    # không mở hồ sơ nào (phien_ocr_id null) → mục của tab bị xóa, vẫn đọc được danh sách
    may_khach.put(duong, headers=a, json={'tab': 't1'})
    assert may_khach.put(duong, headers=b, json={'tab': 't2'}).json() == {'nguoi': []}


def test_dang_lam_quyen_va_phien_sai(may_khach, vao, phien, dia_ban, bang):
    la = vao('la@gmail.com')
    duong = f'/api/v1/dia-ban/{dia_ban.id}/dang-lam'
    assert may_khach.put(duong, headers=la, json={'tab': 't'}).status_code == 403
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    db2 = M.Locality(ma='tinh_t/xa_q', ten_tinh='Tỉnh T', ten_xa='Xã Q')
    phien.add(db2)
    phien.commit()
    vao('a@gmail.com', quyen={db2.id: 'xem'})
    # phiên OCR của địa bàn khác → 404, không ghi
    r = may_khach.put(f'/api/v1/dia-ban/{db2.id}/dang-lam', headers=h, json={'tab': 't', 'phien_ocr_id': bang, 'ma_ho_so': 'HS1'})
    assert r.status_code == 404
    assert may_khach.put(duong, headers=h, json={'tab': ''}).status_code == 422
    # rời trang cũng kiểm địa bàn + quyền xem như PUT (28/11/2026 — ma trận phân quyền tìm ra tuyến DELETE không kiểm)
    assert may_khach.delete(duong, headers=la, params={'tab': 't'}).status_code == 403
    assert may_khach.delete('/api/v1/dia-ban/999999/dang-lam', headers=h, params={'tab': 't'}).status_code == 404
    assert may_khach.delete(duong, headers=h, params={'tab': 't'}).status_code == 204


def test_dang_lam_het_han(phien):
    from datetime import timedelta

    from trung_tam import dang_lam as DL

    def lui(tab, giay):
        phien.execute(M.Presence.__table__.update().where(M.Presence.tab == tab).values(luc=M.Presence.luc - timedelta(seconds=giay)))

    DL.set_entry(phien, 1, 7, 'x', DL.Entry('An', 3, 'p', 'b', 'HS1', 'HS1#1'))
    DL.set_entry(phien, 1, 7, 'y', DL.Entry('An', 3, 'p', 'b', 'HS2', 'HS2#1'))             # hai tab của cùng một người: hai dòng
    assert [m.ma_ho_so for m in DL.of_locality(phien, 1, exclude_user_id=8)] == ['HS1', 'HS2']
    assert DL.of_locality(phien, 1, exclude_user_id=7) == []
    assert DL.of_locality(phien, 2) == []
    lui('x', DL.EXPIRED + 1)
    lui('y', DL.EXPIRED - 2)
    assert [m.ma_ho_so for m in DL.of_locality(phien, 1)] == ['HS2']
    DL.set_entry(phien, 1, 7, 'y', DL.Entry('An', 3, 'p', 'b', 'HS3', 'HS3#1'))             # tab y vẫn gửi nhịp, tab x im → dòng x bị dọn
    assert [m.ma_ho_so for m in DL.of_locality(phien, 1)] == ['HS3']
    assert phien.execute(select(M.Presence.tab)).scalars().all() == ['y']
