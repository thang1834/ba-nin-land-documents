"""Chia / Gộp bảng rà soát trên máy chủ trung tâm (trung_tam/chia_gop.py, routers/ra_soat_chia_gop.py): chia từ CSDL (bảng lúc chia +
chia.json vào cây tệp), ZIP của từng phần dựng lúc tải, nạp bảng trả về, so ba chiều bằng lõi của bản trên máy, ghi vào ra_soat_dong
có kiểm từng ô với giá trị đang có."""

import io
import json
import zipfile
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from trung_tam import chia_gop as CG
from trung_tam import may_tho
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import tep_dia_ban as TDB
from trung_tam.kho_tep import FileStore

PHIEN_MAY = 'ocr_thon_a'
BANG = 'ra_soat.xlsx'
GOC_ZIP = f'data/tinh_t/xa_p/dot/{PHIEN_MAY}'


def _dong(_id, ma, **kw):
    _, review = RS.error()
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '',
              '_rel': 'Chủ trên GCN', '_issues': '', '_yellow': set()})
    r.update(kw)
    return r


@pytest.fixture
def kho(goc_may_chu, app_thu):
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


@pytest.fixture
def du_lieu(phien, kho, tmp_path):
    """Địa bàn + phiên có tổng kết, bảng 4 dòng của 3 hồ sơ, JSON hồ sơ; HS1 và HS2 có PDF trong kho tệp, HS3 chưa có hồ sơ trên máy chủ."""
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234', cau_hinh={'ma_xa': '01234'})
    phien.add(db)
    phien.flush()
    RS.import_table(phien, db, PHIEN_MAY, BANG, [
        _dong('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN GIẢ', I='012345678901', J=date(1974, 11, 2), AA=86.3),
        _dong('HS1#2', 'HS1', H='TRẦN THỊ GIẢ', J='1980'),
        _dong('HS2#1', 'HS2', C='AB 500500', H='LÊ VĂN GIẢ', AA=120.0),
        _dong('HS3#1', 'HS3', C='AB 600600', H='PHẠM THỊ GIẢ', _trang_thai='Đã kiểm')])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    po.manifest, po.tong_ket = {'don_vi': 'Thôn A', 'batch_id': PHIEN_MAY, 'files': []}, {'ho_so': 3}
    for ma in ('HS1', 'HS2'):
        hs = M.Dossier(phien_ocr_id=po.id, ma=ma, ket_qua={'ma_ho_so': ma, 'rows': [{'_id': f'{ma}#1', '_ma_ho_so': ma}]})
        phien.add(hs)
        phien.flush()
        f = tmp_path / f'{ma}-GCN.pdf'
        f.write_bytes(f'%PDF-gia {ma}'.encode())
        sha256, co, _ = kho.import_file(f)
        tep = M.FileRecord(sha256=sha256, co=co)
        phien.add(tep)
        phien.flush()
        phien.add(M.DossierFile(ho_so_id=hs.id, ten=f'{ma}-GCN.pdf', tep_id=tep.id, so_trang=1))
    phien.commit()
    return db, po


def _chia(kh, h, po, giao=None):
    r = kh.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/chia', headers=h,
                json={'bang': BANG, 'giao': giao or [{'ten': 'Phần 1', 'ma': ['HS1']}, {'ten': 'Phần 2', 'ma': ['HS2', 'HS3']}]})
    assert r.status_code == 201, r.text
    return r.json()


def _zip(kh, h, po, lan, phan):
    r = kh.get(f'/api/v1/phien-ocr/{po.id}/chia-gop/{lan["id"]}/zip', headers=h, params={'phan': phan})
    assert r.status_code == 200, r.text
    return zipfile.ZipFile(io.BytesIO(r.content))


def _bang_tra_ve(z, tmp_path, ten='tra_ve.xlsx', sua=None, them=(), xoa=()):
    """Bảng trong ZIP của một phần → file người nhận trả về sau khi sửa (bằng chính review.update_review như bản chỉ Rà soát)."""
    _, review = RS.error()
    f = tmp_path / ten
    f.write_bytes(z.read(f'{GOC_ZIP}/{BANG}'))
    if sua or them:
        review.update_review(f, sua or {}, new_rows=list(them))
    for _id in xoa:
        review.delete_review_row(f, _id)
    return f


def _nap(kh, h, po, tep, token='', ten=None):
    r = kh.put(f'/api/v1/phien-ocr/{po.id}/chia-gop/nap', headers=h, params={'bang': BANG, 'ten': ten or tep.name, 'token': token},
               content=tep.read_bytes())
    return r


def _so(kh, h, po, token, goc=None):
    r = kh.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/so-sanh', headers=h, json={'token': token, 'goc': goc or {}})
    assert r.status_code == 200, r.text
    return r.json()


def _dong_db(phien, ma_dong):
    phien.expire_all()
    return phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == ma_dong)).scalar()


def _luu(kh, h, phien, ma_dong, form, trang_thai='Chưa kiểm'):
    bg = _dong_db(phien, ma_dong)
    r = kh.patch(f'/api/v1/ra-soat-dong/{bg.id}', headers=h, json={'phien_ban': bg.phien_ban, 'form': form, 'trang_thai': trang_thai, 'ghi_chu': ''})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------------------------------------------------ chia
def test_chia_luu_bang_goc_vao_cay_tep_va_zip_dung_luc_tai(phien, may_khach, vao, du_lieu, kho, tmp_path):
    db, po = du_lieu
    cg, review, _ = CG.error()
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    duong = f'/api/v1/phien-ocr/{po.id}/chia-gop'
    tq = may_khach.get(duong, headers=xem).json()
    assert tq['phien'] == PHIEN_MAY and tq['bang'] == BANG and tq['lan_chia'] == []
    assert tq['ho_so'] == [{'ma': 'HS1', 'so_dong': 2, 'chua': 2}, {'ma': 'HS2', 'so_dong': 1, 'chua': 1}, {'ma': 'HS3', 'so_dong': 1, 'chua': 0}]
    kq = _chia(may_khach, sua, po)
    lan = kq['lan_chia']
    assert [(n['ten'], n['so_ho_so'], n['so_dong'], n['zip'], n['thieu_ho_so']) for n in lan['nguoi']] == [
        ('Phần 1', 1, 2, f'{PHIEN_MAY}__Phần 1.zip', []), ('Phần 2', 2, 2, f'{PHIEN_MAY}__Phần 2.zip', ['HS3'])]
    assert 'thành 2 phần' in kq['cau'] and len(kq['canh_bao']) == 1 and 'HS3' in kq['canh_bao'][0]
    # bảng lúc chia + chia.json nằm trong cây tệp của địa bàn, không có file ZIP nào được lưu
    tep = TDB.read(phien, db.id, f'dot/{PHIEN_MAY}/chia/')
    assert sorted(d.rsplit('/', 1)[-1] for d in tep) == ['chia.json', 'goc.xlsx'] and all(f'/chia/{lan["id"]}/' in d for d in tep)
    assert may_khach.get(duong, headers=xem).json()['lan_chia'] == [lan]
    # ZIP phần 1: đúng đường dẫn giải nén vào thư mục cài bản chỉ Rà soát; bảng chỉ còn dòng của HS1, mang tab _CHIA
    z = _zip(may_khach, sua, po, lan, 'Phần 1')
    assert sorted(z.namelist()) == sorted([f'{GOC_ZIP}/{BANG}', f'{GOC_ZIP}/manifest.json', f'{GOC_ZIP}/tong_ket.json',
                                           f'{GOC_ZIP}/ho_so/HS1/HS1.json', f'{GOC_ZIP}/ho_so/HS1/HS1-GCN.pdf'])
    assert z.read(f'{GOC_ZIP}/ho_so/HS1/HS1-GCN.pdf') == b'%PDF-gia HS1' and json.loads(z.read(f'{GOC_ZIP}/manifest.json'))['don_vi'] == 'Thôn A'
    f = _bang_tra_ve(z, tmp_path)
    assert [(r['_id'], r['H']) for r in review.read_review(f)] == [('HS1#1', 'NGUYỄN VĂN GIẢ'), ('HS1#2', 'TRẦN THỊ GIẢ')]
    dau = cg.read_split_header(f)
    assert (dau['id'], dau['phien'], dau['nguoi'], dau['ma'], dau['bang']) == (lan['id'], PHIEN_MAY, 'Phần 1', ['HS1'], BANG)
    # phần 2: HS3 chưa có hồ sơ trên máy chủ → ZIP vẫn có bảng + hồ sơ HS2
    z2 = _zip(may_khach, sua, po, lan, 'Phần 2')
    assert f'{GOC_ZIP}/ho_so/HS2/HS2-GCN.pdf' in z2.namelist() and not [n for n in z2.namelist() if '/HS3/' in n]
    # quyền + dữ liệu sai
    assert may_khach.post(f'{duong}/chia', headers=xem, json={'giao': [{'ten': 'P', 'ma': ['HS1']}]}).status_code == 403
    assert may_khach.get(f'{duong}/{lan["id"]}/zip', headers=xem, params={'phan': 'Phần 1'}).status_code == 403
    assert may_khach.get(f'{duong}/{lan["id"]}/zip', headers=sua, params={'phan': 'Phần 9'}).status_code == 404
    assert may_khach.get(f'{duong}/khong_co/zip', headers=sua, params={'phan': 'Phần 1'}).status_code == 404
    for giao, chu in (([{'ten': 'A', 'ma': ['HS1']}, {'ten': 'B', 'ma': ['HS1']}], 'đang giao cho cả'), ([{'ten': 'A', 'ma': ['LA']}], 'không có trong bảng'),
                      ([{'ten': 'A', 'ma': []}], 'chưa được giao')):
        r = may_khach.post(f'{duong}/chia', headers=sua, json={'bang': BANG, 'giao': giao})
        assert r.status_code == 422 and chu in r.json()['loi'], r.text
    assert may_khach.get(duong, headers=xem, params={'bang': 'la.xlsx'}).status_code == 404
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_bang', M.AuditLog.hanh_dong == 'chia')).scalar_one()
    assert nk.sau['lan_chia'] == lan['id'] and [p['so_ho_so'] for p in nk.sau['phan']] == [1, 2]


# ------------------------------------------------------------------------------------------------------------ gộp
def test_gop_ba_chieu_tu_gop_xung_dot_them_xoa(phien, may_khach, vao, du_lieu, kho, tmp_path):
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po)['lan_chia']
    # người nhận phần 1: sửa họ tên + đặt Đã kiểm ở HS1#1, sửa ngày sinh HS1#2, thêm một dòng tay; phần 2: xóa HS3#1, sửa HS2#1
    tv1 = _bang_tra_ve(_zip(may_khach, sua, po, lan, 'Phần 1'), tmp_path, 'phan1.xlsx',
                       sua={'HS1#1': {'H': 'NGUYỄN VĂN GIẢ A', '_trang_thai': 'Đã kiểm'}, 'HS1#2': {'J': '1981'}},
                       them=[{'_ma_ho_so': 'HS1', '_trang_thai': 'Đã kiểm', '_ghi_chu': 'thêm ở máy riêng', 'H': 'NGƯỜI THÊM', 'J': '1990'}])
    tv2 = _bang_tra_ve(_zip(may_khach, sua, po, lan, 'Phần 2'), tmp_path, 'phan2.xlsx', sua={'HS2#1': {'AA': 125.5}}, xoa=['HS3#1'])
    # trong lúc đó trên máy chủ: người khác sửa đúng ô ngày sinh của HS1#2 (xung đột) và ô khác của HS1#1 (không đụng nhau)
    _luu(may_khach, sua, phien, 'HS1#2', {'J': '1979'})
    _luu(may_khach, sua, phien, 'HS1#1', {'I': '099999999999'})
    r = _nap(may_khach, sua, po, tv1)
    assert r.status_code == 200, r.text
    nap = r.json()
    assert [(b['ten_tep'], b['nguoi'], b['so_dong'], b['can_goc'], b['da_gop']) for b in nap['ban']] == [('phan1.xlsx', 'Phần 1', 3, False, '')]
    nap = _nap(may_khach, sua, po, tv2, token=nap['token']).json()
    assert [b['nguoi'] for b in nap['ban']] == ['Phần 1', 'Phần 2'] and nap['bo_qua'] == [] and nap['ung_vien'] == []
    ss = _so(may_khach, sua, po, nap['token'])
    assert ss['thong_ke'] == {'tu_gop': 3, 'xung_dot': 1, 'them': 1, 'xoa': 1} and ss['so_thang'] is False
    assert [n['nhan'] for n in ss['nguon']] == ['Phần 1', 'Phần 2']
    xd = next(o for o in ss['o'] if o['loai'] == 'xung_dot')
    assert (xd['id'], xd['goc'], xd['chinh'], xd['ban'], xd['chon']) == ('HS1#2', '1980', '1979', {'b0': '1981'}, None)
    assert ss['them'][0]['ma'] == 'HS1' and ss['xoa'][0]['id'] == 'HS3#1' and ss['xoa'][0]['ly_do']      # dòng máy đọc duy nhất: không xóa được
    duong = f'/api/v1/phien-ocr/{po.id}/chia-gop/ghi'
    r = may_khach.post(duong, headers=sua, json={'token': nap['token'], 'chon': {}})
    assert r.status_code == 422 and r.json()['thieu'] == [xd['khoa']]                               # còn xung đột chưa chọn
    r = may_khach.post(duong, headers=sua, json={'token': nap['token'], 'chon': {xd['khoa']: 'b0'}})
    assert r.status_code == 200, r.text
    kq = r.json()
    assert kq['ket_qua'] == {'o': 4, 'dong': 3, 'them': 1, 'xoa': 0, 'giu_cua_nguoi_khac': 0, 'co_trang_thai': True}
    assert kq['thong_bao'] == f'Đã gộp vào {BANG}: sửa 4 ô của 3 dòng, thêm 1 dòng.' and kq['canh_bao'] == []
    d1, d2, d3 = _dong_db(phien, 'HS1#1'), _dong_db(phien, 'HS1#2'), _dong_db(phien, 'HS2#1')
    assert (d1.gia_tri['H'], d1.trang_thai, d1.gia_tri['I']) == ('NGUYỄN VĂN GIẢ A', 'Đã kiểm', '099999999999')   # ô người khác sửa vẫn còn
    assert RS.decode(d2.gia_tri['J']) == '1981' and RS.decode(d3.gia_tri['AA']) == 125.5
    tay = _dong_db(phien, 'HS1#tay1')
    assert (tay.gia_tri['H'], tay.trang_thai, tay.ghi_chu, tay.may['_rel']) == ('NGƯỜI THÊM', 'Đã kiểm', 'thêm ở máy riêng', RS.REL_ADD_MANUAL)
    assert _dong_db(phien, 'HS3#1') is not None
    ls = phien.execute(select(M.History).where(M.History.bang == 'ra_soat_dong', M.History.nguon == 'gop')).scalars().all()
    assert sorted((x.viec, x.ma) for x in ls) == [('sua', 'HS1#1'), ('sua', 'HS1#2'), ('sua', 'HS2#1'), ('them', 'HS1#tay1')]
    assert len({x.luot for x in ls}) == 1 and all(x.email for x in ls)
    # nhật ký từng dòng + một dòng tổng; sự kiện cho người đang mở bảng; lần chia ghi giờ gộp của cả hai phần
    assert phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_bang', M.AuditLog.hanh_dong == 'gop')).scalar_one().sau['ket_qua']['o'] == 4
    sk = [json.loads(x.split('data: ', 1)[1].splitlines()[0]) for x in may_khach.get('/api/v1/su-kien?tu=0&mot_lan=1', headers=sua).text.split('\n\n')
          if 'data: ' in x]
    assert {x['du_lieu']['ma_dong'] for x in sk if x['doi_tuong'] == 'ra_soat_dong'} >= {'HS1#1', 'HS1#2', 'HS2#1', 'HS1#tay1'}
    lan_sau = may_khach.get(f'/api/v1/phien-ocr/{po.id}/chia-gop', headers=sua).json()['lan_chia'][0]
    assert all(n['gop'] for n in lan_sau['nguoi'])
    # lần nạp đã dùng xong; nạp lại bảng đã gộp: không còn gì để ghi, dòng thêm tay không thêm lần hai
    assert may_khach.post(duong, headers=sua, json={'token': nap['token'], 'chon': {}}).status_code == 409
    nap2 = _nap(may_khach, sua, po, tv1).json()
    assert nap2['ban'][0]['da_gop']
    ss2 = _so(may_khach, sua, po, nap2['token'])
    assert ss2['thong_ke'] == {'tu_gop': 0, 'xung_dot': 0, 'them': 0, 'xoa': 0} and any('đã có trong bảng chính' in c for c in ss2['canh_bao'])


def test_ghi_giu_o_nguoi_khac_vua_sua_sau_luc_so(phien, may_khach, vao, du_lieu, kho, tmp_path):
    """Người khác vẫn lưu trong lúc gộp: ô / dòng đổi SAU lúc so sánh thì không bị ghi đè, không bị xóa."""
    db, po = du_lieu
    sua, khac = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('b@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])['lan_chia']
    tv = _bang_tra_ve(_zip(may_khach, sua, po, lan, 'Phần 1'), tmp_path, sua={'HS1#1': {'H': 'TÊN TỪ BẢNG TRẢ VỀ', 'AA': 90.0}}, xoa=['HS1#2'])
    nap = _nap(may_khach, sua, po, tv).json()
    ss = _so(may_khach, sua, po, nap['token'])
    assert ss['thong_ke'] == {'tu_gop': 2, 'xung_dot': 0, 'them': 0, 'xoa': 1} and ss['xoa'][0]['chon'] == 'xoa'
    _luu(may_khach, khac, phien, 'HS1#1', {'H': 'NGƯỜI KHÁC VỪA SỬA'})                           # đúng ô sắp ghi
    _luu(may_khach, khac, phien, 'HS1#2', {'H': 'TRẦN THỊ GIẢ B'})                               # dòng sắp xóa
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/ghi', headers=sua, json={'token': nap['token'], 'chon': {}})
    assert r.status_code == 200, r.text
    kq = r.json()
    assert kq['ket_qua'] == {'o': 1, 'dong': 1, 'them': 0, 'xoa': 0, 'giu_cua_nguoi_khac': 2, 'co_trang_thai': False}
    assert len(kq['canh_bao']) == 2 and all('vừa được người khác sửa' in c for c in kq['canh_bao']) and 'NGƯỜI KHÁC VỪA SỬA' in kq['canh_bao'][0]
    d1 = _dong_db(phien, 'HS1#1')
    assert d1.gia_tri['H'] == 'NGƯỜI KHÁC VỪA SỬA' and RS.decode(d1.gia_tri['AA']) == 90.0       # ô không ai đụng vẫn được ghi
    assert _dong_db(phien, 'HS1#2').gia_tri['H'] == 'TRẦN THỊ GIẢ B'
    # người khác (cùng quyền sửa) không dùng được lần nạp của người này
    nap3 = _nap(may_khach, sua, po, tv).json()
    assert may_khach.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/so-sanh', headers=khac, json={'token': nap3['token']}).status_code == 409


def test_bang_khong_co_tab_chia_va_file_khong_dung(phien, may_khach, vao, du_lieu, kho, tmp_path):
    db, po = du_lieu
    _, review, _ = CG.error()
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])['lan_chia']
    # bảng chép cả phiên rồi sửa trực tiếp (không qua nút Chia): lấy chính bảng lúc chia trong kho, sửa một ô
    goc = next(c for c in CG.split_times(phien, kho, po) if c['id'] == lan['id'])['_goc']
    f = tmp_path / 'chep_ca_phien.xlsx'
    f.write_bytes(kho.open_file(goc).read_bytes())
    review.update_review(f, {'HS2#1': {'H': 'LÊ VĂN GIẢ C'}})
    r = _nap(may_khach, sua, po, f)
    nap = r.json()
    assert nap['ban'][0]['can_goc'] is True and nap['ban'][0]['nguoi'] == ''
    assert [u['khoa'] for u in nap['ung_vien']] == ['chinh', f'chia:{lan["id"]}']
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/so-sanh', headers=sua, json={'token': nap['token'], 'goc': {}})
    assert r.status_code == 422 and 'Chưa chọn bản gốc' in r.json()['loi']
    thang = _so(may_khach, sua, po, nap['token'], {'0': 'chinh'})                                # so thẳng hai bảng
    assert thang['so_thang'] is True and thang['thong_ke'] == {'tu_gop': 1, 'xung_dot': 0, 'them': 0, 'xoa': 0}
    _luu(may_khach, sua, phien, 'HS2#1', {'H': 'LÊ VĂN GIẢ D'})                                   # bảng chính đã sửa sau lúc chép
    ba = _so(may_khach, sua, po, nap['token'], {'0': f'chia:{lan["id"]}'})                        # so ba chiều với bảng lúc chia
    assert ba['so_thang'] is False and ba['thong_ke']['xung_dot'] == 1 and ba['o'][0]['goc'] == 'LÊ VĂN GIẢ'
    # file không phải bảng rà soát / không phải xlsx / bảng của phiên khác / token lạ
    rac = tmp_path / 'rac.xlsx'
    rac.write_bytes(b'khong phai xlsx')
    r = _nap(may_khach, sua, po, rac)
    assert r.status_code == 422 and 'không đọc được' in r.json()['loi']
    r = _nap(may_khach, sua, po, rac, token=nap['token'], ten='ghi_chu.docx')
    assert r.status_code == 200 and r.json()['bo_qua'] == [{'ten': 'ghi_chu.docx', 'ly_do': 'không phải file .xlsx'}] and len(r.json()['ban']) == 1
    assert _nap(may_khach, sua, po, f, token='token-la').status_code == 409
    assert _nap(may_khach, vao('x@gmail.com', quyen={db.id: 'xem'}), po, f).status_code == 403


# ------------------------------------------------------------------------------------------------------------ vé tải ZIP dạng luồng
def test_ve_tai_zip_dung_nhieu_lan_tai_tiep_khong_can_header_dang_nhap(phien, may_khach, vao, du_lieu, kho):
    db, po = du_lieu
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    lan = _chia(may_khach, sua, po)['lan_chia']
    duong = f'/api/v1/phien-ocr/{po.id}/chia-gop/{lan["id"]}/ve-tai'
    assert may_khach.post(duong, headers=xem, json={'phan': 'Phần 1'}).status_code == 403
    assert may_khach.post(duong, headers=sua, json={'phan': 'Phần 9'}).status_code == 404
    ve = may_khach.post(duong, headers=sua, json={'phan': 'Phần 1'}).json()
    assert ve['duong'].startswith('/api/v1/tai-zip-chia/') and ve['ten'] == f'{PHIEN_MAY}__Phần 1.zip' and ve['het_han_giay'] == 12 * 3600
    r = may_khach.get(ve['duong'])                                                               # không gửi Authorization: vé là quyền
    assert r.status_code == 200 and r.headers['content-type'] == 'application/zip' and "filename*=UTF-8''" in r.headers['content-disposition']
    ca = r.content
    assert len(ca) == ve['co'] == int(r.headers['content-length']) and r.headers['accept-ranges'] == 'bytes'
    z = zipfile.ZipFile(io.BytesIO(ca))
    assert z.testzip() is None and z.read(f'{GOC_ZIP}/ho_so/HS1/HS1-GCN.pdf') == b'%PDF-gia HS1' and f'{GOC_ZIP}/{BANG}' in z.namelist()
    # gói giữ trong vé: tải tiếp (kể cả sau vài giây — bảng xlsx dựng lại sẽ khác giờ) ghép lại đúng từng byte
    for a in (1, len(ca) // 3, len(ca) - 1):
        t = may_khach.get(ve['duong'], headers={'Range': f'bytes={a}-', 'If-Range': r.headers['etag']})
        assert t.status_code == 206 and ca[:a] + t.content == ca
    assert may_khach.get('/api/v1/tai-zip-chia/ve-khong-co').status_code == 404
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tai_zip')).scalar_one()             # lần tải tiếp không ghi thêm
    assert nk.sau['phan'] == 'Phần 1' and nk.sau['so_tep'] == 1 and nk.nguoi_dung_id is not None
    # kiểm chéo 24/11/2026: lượt đầu của một phần mà xin Range từ byte 1 (liên kết lộ ra: tải trọn gói trừ 'P' của 'PK') trước đây không
    # để lại dòng nào — nay IP chưa có dòng cho phần đó thì ghi (kèm IP, byte đầu); cùng IP tải tiếp thì không ghi thêm
    ve2 = may_khach.post(duong, headers=sua, json={'phan': 'Phần 2'}).json()
    for _ in range(2):
        assert may_khach.get(ve2['duong'], headers={'Range': 'bytes=1-'}).status_code == 206
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tai_zip').order_by(M.AuditLog.id)).scalars().all()
    assert len(nk) == 2 and (nk[1].sau['phan'], nk[1].sau['tu_byte']) == ('Phần 2', 1) and nk[1].sau['ip']
    # người vừa bị thu quyền sửa thì vé đã cấp cũng hết dùng
    ve3 = may_khach.post(duong, headers=sua, json={'phan': 'Phần 2'}).json()
    phien.execute(M.LocalityPermission.__table__.update().where(M.LocalityPermission.dia_ban_id == db.id).values(vai='xem'))
    phien.commit()
    r = may_khach.get(ve3['duong'])
    assert r.status_code == 404 and 'Tải ZIP' in r.json()['loi']


def test_ve_tai_zip_het_han(phien, may_khach, vao, du_lieu, kho):
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po)['lan_chia']
    ve = may_khach.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/{lan["id"]}/ve-tai', headers=sua, json={'phan': 'Phần 2'}).json()
    phien.execute(M.DownloadTicket.__table__.update().values(het_han_luc=datetime(2026, 11, 1, tzinfo=timezone.utc)))
    phien.commit()
    r = may_khach.get(ve['duong'])
    assert r.status_code == 404 and 'hết hạn' in r.json()['loi']


# ------------------------------------------------------------------------------------------------------------ lần nạp sống qua khởi động lại
def test_lan_nap_con_sau_khi_may_chu_khoi_dong_lai(phien, may_khach, khoi_dong_lai, vao, du_lieu, kho, tmp_path):
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])['lan_chia']
    tv = _bang_tra_ve(_zip(may_khach, sua, po, lan, 'Phần 1'), tmp_path, sua={'HS1#1': {'H': 'TÊN TỪ BẢNG TRẢ VỀ'}})
    nap = _nap(may_khach, sua, po, tv).json()
    luu = phien.execute(select(M.MergeImportTable)).scalar_one()
    assert (luu.token, luu.ten_tep, luu.bang, luu.thong_tin['nguoi'], luu.thong_tin['ma'], len(luu.dong)) == (nap['token'], 'tra_ve.xlsx', BANG, 'Phần 1', ['HS1'], 2)
    assert _so(may_khach, sua, po, nap['token'])['thong_ke']['tu_gop'] == 1
    khoi_dong_lai()
    phien.execute(M.MergeLedgerResult.__table__.delete())                                              # CSDL dựng lại: bảng UNLOGGED trống
    phien.commit()
    duong = f'/api/v1/phien-ocr/{po.id}/chia-gop/ghi'
    r = may_khach.post(duong, headers=sua, json={'token': nap['token'], 'chon': {}})
    assert r.status_code == 409 and r.json()['ma'] == 'chua_so_sanh'                             # kết quả so mất, bảng đã nạp vẫn còn
    assert _so(may_khach, sua, po, nap['token'])['thong_ke']['tu_gop'] == 1                      # so lại bằng đúng token cũ, không nạp lại
    r = may_khach.post(duong, headers=sua, json={'token': nap['token'], 'chon': {}})
    assert r.status_code == 200 and r.json()['ket_qua']['o'] == 1, r.text
    assert _dong_db(phien, 'HS1#1').gia_tri['H'] == 'TÊN TỪ BẢNG TRẢ VỀ'
    assert phien.execute(select(M.MergeImportTable)).scalars().all() == []                             # ghi xong: dọn lần nạp
    # lần nạp bỏ dở quá 2 ngày được dọn ở lần nạp sau
    cu = _nap(may_khach, sua, po, tv).json()['token']
    phien.execute(M.MergeImportTable.__table__.update().values(tao_luc=datetime(2026, 11, 1, tzinfo=timezone.utc)))
    phien.commit()
    moi = _nap(may_khach, sua, po, tv).json()['token']
    phien.expire_all()
    assert [b.token for b in phien.execute(select(M.MergeImportTable)).scalars()] == [moi] and cu != moi


# ------------------------------------------------------------------------------------------------------------ chặn khi Ép chạy lại
def test_chan_luu_chia_gop_khi_phien_dang_ep_chay_lai(phien, may_khach, vao, du_lieu, kho, tmp_path):
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])['lan_chia']
    tv = _bang_tra_ve(_zip(may_khach, sua, po, lan, 'Phần 1'), tmp_path, sua={'HS1#1': {'H': 'TÊN MỚI'}})
    nap = _nap(may_khach, sua, po, tv).json()
    _so(may_khach, sua, po, nap['token'])

    def viec_ocr(ghi_de, trang_thai='cho'):
        v = M.Job(dia_ban_id=db.id, loai=may_tho.KIND_OCR, khoa_trung=f'ocr:{po.ma}', phien_ocr_id=po.id, trang_thai=trang_thai,
                   tham_so={'don_vi': 'Thôn A', 'loai': 'gcn', 'ma_phien': po.ma, 'ghi_de': ghi_de, 'ocr_lai': []})
        phien.add(v)
        phien.commit()
        return v

    def bang():
        return may_khach.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=sua).json()
    than = lambda d: {'phien_ban': d['phien_ban'], 'form': {'H': 'SỬA'}, 'trang_thai': 'Chưa kiểm', 'ghi_chu': ''}    # noqa: E731
    # OCR thường (thêm hồ sơ mới / OCR lại vài hồ sơ): kết quả áp theo từng ô → không chặn gì
    thuong = viec_ocr(False, 'dang_lam')
    b = bang()
    assert b['canh_bao_phien'] == '' and may_khach.patch(f'/api/v1/ra-soat-dong/{b["dong"][2]["id"]}', headers=sua, json=than(b['dong'][2])).status_code == 200
    thuong.trang_thai = 'xong'
    phien.commit()
    # Ép chạy lại đang chờ máy thợ: bảng sắp bị cất → chặn lưu, thêm, xóa, chia, ghi gộp; đọc vẫn được, có câu báo
    ep = viec_ocr(True)
    b = bang()
    assert 'Ép chạy lại' in b['canh_bao_phien'] and 'đang chờ máy thợ' in b['canh_bao_phien']
    d = b['dong'][0]
    for r in (may_khach.patch(f'/api/v1/ra-soat-dong/{d["id"]}', headers=sua, json=than(d)),
              may_khach.post(f'/api/v1/ra-soat-dong/{d["id"]}/chep', headers=sua, json=than(d)),
              may_khach.delete(f'/api/v1/ra-soat-dong/{b["dong"][1]["id"]}', headers=sua, params={'phien_ban': b['dong'][1]['phien_ban']}),
              may_khach.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/chia', headers=sua, json={'bang': BANG, 'giao': [{'ten': 'P', 'ma': ['HS2']}]}),
              may_khach.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/ghi', headers=sua, json={'token': nap['token'], 'chon': {}})):
        assert r.status_code == 423 and r.json()['ma'] == 'dang_ep_chay_lai' and r.json()['viec']['id'] == ep.id, r.text
    assert _dong_db(phien, 'HS1#1').gia_tri['H'] == 'NGUYỄN VĂN GIẢ'
    ep.trang_thai = 'dang_lam'
    phien.commit()
    assert 'Máy thợ đang OCR lại toàn bộ' in bang()['canh_bao_phien']
    # hủy / xong việc đó: làm tiếp được, lần nạp vẫn còn
    ep.trang_thai = 'huy'
    phien.commit()
    assert bang()['canh_bao_phien'] == ''
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/chia-gop/ghi', headers=sua, json={'token': nap['token'], 'chon': {}})
    assert r.status_code == 200 and _dong_db(phien, 'HS1#1').gia_tri['H'] == 'TÊN MỚI', r.text
