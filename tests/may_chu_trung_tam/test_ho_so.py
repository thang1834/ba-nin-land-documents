"""Hồ sơ + kho tệp + ảnh trang của Rà soát trên máy chủ trung tâm (GĐ3): đưa thư mục ho_so/ của một phiên lên (JSON vào CSDL, PDF vào
kho tệp theo sha256), chạy lại không chép trùng, trang ảnh của dòng đúng như giao diện trên máy, JPEG theo quyền."""

import json

import pytest
from sqlalchemy import func, select

from trung_tam import ho_so as HS
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.kho_tep import NoFile, FileStore
from trung_tam.quan_tri import main as lenh_quan_tri
from trung_tam.quan_tri import import_dossier

PHIEN_MAY = 'phien_2026-11-15'
MA_DON = 'CHUACOGIAY_01234_5_67'


def _pdf(duong, so_trang=1, co=(60, 40), mau='white'):
    from PIL import Image
    duong.parent.mkdir(parents=True, exist_ok=True)
    anh = [Image.new('RGB', co, mau) for _ in range(so_trang)]
    anh[0].save(duong, save_all=True, append_images=anh[1:])
    return duong


def _json_hs1():
    return {'ma_ho_so': 'HS1', 'documents': [
        {'file': 'HS1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': 'Số phát hành AB 400400\nÔng NGUYỄN VĂN GIẢ\x00', 'text_focus': None},
                                          {'page': 2, 'text': 'Thửa đất số 34, tờ bản đồ 12'}]},
        {'file': 'HS1-GT.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'Số / No: 012345678901', 'text_focus': 'vùng số'}]}],
        'rows': [{'_id': 'HS1#1', '_fields_src': {'C': {'file': 'HS1-GCN.pdf', 'page': 1, 'bbox': [0.1, 0.2, 0.3, 0.4]},
                                                   'I': {'file': 'HS1-GT.pdf', 'page': 1}}}]}


@pytest.fixture
def goc(tmp_path):
    """Thư mục dự án giả: dot/<phiên>/ho_so/ có HS1 (GCN 2 trang + GT), hồ sơ đơn (2 PDF trùng nội dung với nhau), một JSON hỏng."""
    hs = tmp_path / 'du_an' / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY / 'ho_so'
    _pdf(hs / 'HS1' / 'HS1-GCN.pdf', 2)
    _pdf(hs / 'HS1' / 'HS1-GT.pdf', 1, mau='gray')
    (hs / 'HS1' / 'HS1.json').write_text(json.dumps(_json_hs1(), ensure_ascii=False), encoding='utf-8')
    _pdf(hs / MA_DON / f'{MA_DON} - GCN.pdf', 1, mau='blue')
    (hs / MA_DON / f'{MA_DON} - GT.PDF').write_bytes((hs / MA_DON / f'{MA_DON} - GCN.pdf').read_bytes())   # trùng nội dung: một tệp trong kho
    (hs / MA_DON / f'{MA_DON}.json').write_text(json.dumps({'ma_ho_so': MA_DON, 'documents': [], 'rows': []}), encoding='utf-8')
    (hs / 'HONG' / 'HONG.json').parent.mkdir()
    (hs / 'HONG' / 'HONG.json').write_text('{cụt', encoding='utf-8')
    return tmp_path / 'du_an'


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
    phien.add(db)
    phien.commit()
    return db


@pytest.fixture
def kho(goc_may_chu, app_thu):
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


def _dong(_id, ma, **kw):
    _, review = RS.error()
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_file_gcn': '', '_file_gt': '', '_rel': '',
              '_issues': '', '_yellow': set()})
    r.update(kw)
    return r


@pytest.fixture
def da_nhap(phien, dia_ban, goc, kho):
    """Hồ sơ + bảng rà soát đã lên máy chủ → {ID dòng: id bản ghi}."""
    import_dossier(phien, 'tinh_t/xa_p', PHIEN_MAY, goc, store_folder=kho.root)
    RS.import_table(phien, dia_ban, PHIEN_MAY, 'ra_soat.xlsx', [
        _dong('HS1#1', 'HS1', C='AB 400400', H='NGUYỄN VĂN GIẢ', I='012345678901', _file_gcn='HS1-GCN.pdf', _file_gt='HS1-GT.pdf'),
        _dong('HS1#tay1', 'HS1', H='NGƯỜI THÊM TAY'),                              # không ghi file: lấy của dòng đầu cùng hồ sơ
        _dong('HS2#1', 'HS2', _file_gcn='HS2-GCN.pdf'),                            # hồ sơ chưa đẩy lên máy chủ
        _dong(f'{MA_DON}#1', MA_DON, C=MA_DON, _file_gcn=f'{MA_DON} - GCN.pdf', _file_gt=f'{MA_DON} - GT.PDF, khong_co.pdf')])
    phien.commit()
    return dict(phien.execute(select(M.ReviewRow.ma_dong, M.ReviewRow.id)).all())


# ------------------------------------------------------------------------------------------------------------ kho tệp
def test_kho_tep_theo_sha256(tmp_path):
    k = FileStore(tmp_path / 'kho')
    a = _pdf(tmp_path / 'a.pdf')
    sha, co, moi = k.import_file(a)
    assert moi and co == a.stat().st_size and len(sha) == 64 and k.has_file(sha) and k.open_file(sha).read_bytes() == a.read_bytes()
    assert k.open_file(sha).relative_to(k.root).parts == (sha[:2], sha[2:4], sha)
    assert k.import_file(a) == (sha, co, False)                                            # đã có: không chép lại
    assert not [p for p in k.root.rglob('*') if p.suffix == '.tam']
    with pytest.raises(NoFile):
        k.open_file('0' * 64)
    for sai in ('', '../x', 'A' * 64, sha + '/..'):
        with pytest.raises(ValueError):
            k.path_of(sai)


# ------------------------------------------------------------------------------------------------------------ nhập hồ sơ
def test_nhap_ho_so_chay_lai_khong_trung_va_cap_nhat_khi_doi(phien, dia_ban, goc, kho):
    kq = import_dossier(phien, 'tinh_t/xa_p', PHIEN_MAY, goc, store_folder=kho.root)
    assert (kq['them'], kq['sua'], kq['khong_doi'], kq['tep_moi']) == (2, 0, 0, 3) and kq['loi'] == ['HONG: không đọc được HONG.json']
    assert phien.execute(select(func.count()).select_from(M.FileRecord)).scalar() == 3    # hai PDF của hồ sơ đơn trùng nội dung → một tệp
    hs = phien.execute(select(M.Dossier).where(M.Dossier.ma == 'HS1')).scalar_one()
    assert '\x00' not in hs.ket_qua['documents'][0]['pages'][0]['text'] and hs.phien_ban == 1
    tep = dict(phien.execute(select(M.DossierFile.ten, M.DossierFile.so_trang).where(M.DossierFile.ho_so_id == hs.id)).all())
    assert tep == {'HS1-GCN.pdf': 2, 'HS1-GT.pdf': 1}
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ho_so_phien')).scalar_one()
    assert nk.sau['them'] == 2 and nk.sau['so_loi'] == 1 and nk.dia_ban_id == dia_ban.id
    # chạy lại: không đổi gì, không chép, không thêm nhật ký
    kq = import_dossier(phien, 'tinh_t/xa_p', PHIEN_MAY, goc, store_folder=kho.root)
    assert (kq['them'], kq['sua'], kq['khong_doi'], kq['tep_moi']) == (0, 0, 2, 0)
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.doi_tuong == 'ho_so_phien')).scalar() == 1
    # OCR lại (JSON đổi), thay PDF GT, bỏ một PDF của hồ sơ đơn
    d = goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY / 'ho_so'
    moi = _json_hs1()
    moi['documents'][1]['pages'][0]['text'] = 'đọc lại'
    (d / 'HS1' / 'HS1.json').write_text(json.dumps(moi, ensure_ascii=False), encoding='utf-8')
    _pdf(d / 'HS1' / 'HS1-GT.pdf', 3, mau='red')
    (d / MA_DON / f'{MA_DON} - GT.PDF').unlink()
    kq = import_dossier(phien, 'tinh_t/xa_p', PHIEN_MAY, goc, store_folder=kho.root)
    assert (kq['them'], kq['sua'], kq['khong_doi'], kq['tep_moi']) == (0, 2, 0, 1)
    phien.refresh(hs)
    assert hs.phien_ban == 2 and hs.ket_qua['documents'][1]['pages'][0]['text'] == 'đọc lại'
    tep = dict(phien.execute(select(M.DossierFile.ten, M.DossierFile.so_trang).where(M.DossierFile.ho_so_id == hs.id)).all())
    assert tep == {'HS1-GCN.pdf': 2, 'HS1-GT.pdf': 3}
    assert phien.execute(select(func.count()).select_from(M.DossierFile)).scalar() == 3
    with pytest.raises(SystemExit, match='chưa có trong CSDL'):
        import_dossier(phien, 'tinh_t/xa_khac', PHIEN_MAY, goc, store_folder=kho.root)
    with pytest.raises(SystemExit, match='Không thấy thư mục hồ sơ'):
        import_dossier(phien, 'tinh_t/xa_p', 'phien_khong_co', goc, store_folder=kho.root)


@pytest.mark.usefixtures('db_url_gia')
def test_lenh_nhap_ho_so(monkeypatch, phien, dia_ban, goc, tmp_path, capsys):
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
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP', str(tmp_path / 'kho_lenh'))
    assert lenh_quan_tri(['nhap-ho-so', 'tinh_t/xa_p', PHIEN_MAY, '--goc', str(goc)]) == 0
    ra = capsys.readouterr().out
    assert 'hồ sơ thêm 2' in ra and 'chép 3 tệp mới' in ra and 'bỏ qua — HONG' in ra
    assert len([p for p in (tmp_path / 'kho_lenh').rglob('*') if p.is_file()]) == 3


# ------------------------------------------------------------------------------------------------------------ trang ảnh
def test_trang_anh_cua_dong_nhu_giao_dien_tren_may(may_khach, vao, dia_ban, da_nhap):
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    r = may_khach.get(f'/api/v1/ra-soat-dong/{da_nhap["HS1#1"]}/trang-anh', headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert [(t['label'], t['kind'], t['k']) for t in d['trang']] == [('GCN 1/2', 'gcn', 'HS1-GCN.pdf#1'), ('GCN 2/2', 'gcn', 'HS1-GCN.pdf#2'),
                                                                     ('GT 1/1', 'gt', 'HS1-GT.pdf#1')]
    t1, t2, t3 = d['trang']
    assert (t1['w'], t1['h']) == (1067, 1600) and (t2['w'], t2['h']) == (1600, 1067)   # trang 1 xoay 90° theo JSON hồ sơ
    assert t1['text'].startswith('Số phát hành') and t3['text_focus'] == 'vùng số' and not any(t['loi'] for t in d['trang'])
    assert all(isinstance(t['loc'], list) for t in d['trang'])                          # bảng Văn bản gọn (core/loc_thong_tin)
    assert t1['url'].startswith(f'/api/v1/ra-soat-dong/{da_nhap["HS1#1"]}/anh?trang=0&v=') and t1['url'].endswith('-90')
    assert d['vi_tri']['C']['k'] == 'HS1-GCN.pdf#1' and d['vi_tri']['C']['bbox'] == [0.1, 0.2, 0.3, 0.4]   # hộp thật từ JSON hồ sơ
    assert d['vi_tri']['I']['k'] == 'HS1-GT.pdf#1' and 'bbox' not in d['vi_tri']['I']                       # ước lượng theo văn bản
    # dòng thêm tay không ghi file → ảnh của hồ sơ; hồ sơ chưa lên máy chủ → không có trang; dòng đơn → nhãn Đơn ĐKĐĐ / CCCD
    tay = may_khach.get(f'/api/v1/ra-soat-dong/{da_nhap["HS1#tay1"]}/trang-anh', headers=h).json()
    assert [t['label'] for t in tay['trang']] == ['GCN 1/2', 'GCN 2/2', 'GT 1/1']
    assert may_khach.get(f'/api/v1/ra-soat-dong/{da_nhap["HS2#1"]}/trang-anh', headers=h).json() == {'trang': [], 'vi_tri': {}}
    don = may_khach.get(f'/api/v1/ra-soat-dong/{da_nhap[MA_DON + "#1"]}/trang-anh', headers=h).json()
    assert [t['label'] for t in don['trang']] == ['Đơn ĐKĐĐ 1/1', 'CCCD 1/1']                              # file không có bị bỏ qua


def test_anh_jpeg_theo_quyen(may_khach, vao, dia_ban, da_nhap):
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    duong = f'/api/v1/ra-soat-dong/{da_nhap["HS1#1"]}'
    r = may_khach.get(duong + '/anh?trang=0', headers=h)
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg' and r.content[:2] == b'\xff\xd8'
    assert r.headers['cache-control'] == 'private, max-age=86400'
    _, images = HS._image_core()
    assert images.jpeg_size(r.content) == (1067, 1600) and images.jpeg_size(may_khach.get(duong + '/anh?trang=1', headers=h).content) == (1600, 1067)
    assert may_khach.get(duong + '/anh?trang=3', headers=h).status_code == 422
    assert may_khach.get(duong + '/anh?trang=-1', headers=h).status_code == 422
    assert may_khach.get(duong + '/anh?trang=0').status_code == 401                                         # ảnh cũng cần đăng nhập
    la = vao('la@gmail.com')
    assert may_khach.get(duong + '/anh?trang=0', headers=la).status_code == 403
    assert may_khach.get(duong + '/trang-anh', headers=la).status_code == 403
    assert may_khach.get('/api/v1/ra-soat-dong/999999/trang-anh', headers=h).status_code == 404


def test_xem_anh_vao_nhat_ky_gop_theo_gio(may_khach, vao, dia_ban, da_nhap, phien):
    """BM-7: lượt xem ảnh trang một dòng → một dòng `xem_giay_to` mỗi người + dòng + GCN / GT + giờ; lượt lỗi không ghi."""
    h, h2 = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}), vao('xem2@gmail.com', quyen={dia_ban.id: 'xem'})
    duong = f'/api/v1/ra-soat-dong/{da_nhap["HS1#1"]}/anh?trang='
    for kh, n in ((h, 0), (h, 1), (h, 0), (h, 2), (h2, 1), (h, 9), (vao('la@gmail.com'), 0)):
        may_khach.get(duong + str(n), headers=kh)
    phien.expire_all()
    nk = phien.execute(select(M.AuditLog.email, M.AuditLog.doi_tuong, M.AuditLog.doi_tuong_id, M.AuditLog.dia_ban_id, M.AuditLog.ma, M.AuditLog.sau)
                       .where(M.AuditLog.hanh_dong == 'xem_giay_to').order_by(M.AuditLog.id)).all()
    id_ = str(da_nhap['HS1#1'])
    assert [tuple(x) for x in nk] == [
        ('xem@gmail.com', 'ra_soat_dong', id_, dia_ban.id, 'HS1', {'giay': 'Ảnh trang GCN', 'ma': 'HS1'}),
        ('xem@gmail.com', 'ra_soat_dong', id_, dia_ban.id, 'HS1', {'giay': 'Ảnh trang GT', 'ma': 'HS1'}),
        ('xem2@gmail.com', 'ra_soat_dong', id_, dia_ban.id, 'HS1', {'giay': 'Ảnh trang GCN', 'ma': 'HS1'})]


def test_tep_thieu_trong_kho_chi_trang_do_bao_loi(may_khach, vao, dia_ban, da_nhap, kho, phien):
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    sha = phien.execute(select(M.FileRecord.sha256).join(M.DossierFile, M.DossierFile.tep_id == M.FileRecord.id).where(M.DossierFile.ten == 'HS1-GT.pdf')).scalar_one()
    kho.open_file(sha).unlink()
    duong = f'/api/v1/ra-soat-dong/{da_nhap["HS1#1"]}'
    d = may_khach.get(duong + '/trang-anh', headers=h).json()
    assert [bool(t['loi']) for t in d['trang']] == [False, False, True] and 'chưa có trên máy chủ' in d['trang'][2]['loi']
    assert (d['trang'][2]['w'], d['trang'][2]['h']) == (1131, 1600)
    r = may_khach.get(duong + '/anh?trang=2', headers=h)
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_tep'
    assert may_khach.get(duong + '/anh?trang=0', headers=h).status_code == 200


def test_chua_dat_kho_tep_thi_503(may_khach, vao, dia_ban, da_nhap, app_thu):
    app_thu.state.file_store = None
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    r = may_khach.get(f'/api/v1/ra-soat-dong/{da_nhap["HS1#1"]}/trang-anh', headers=h)
    assert r.status_code == 503 and r.json()['ma'] == 'chua_co_kho_tep'
    assert may_khach.get(f'/api/v1/ra-soat-dong/{da_nhap["HS1#1"]}/anh?trang=0', headers=h).status_code == 503
