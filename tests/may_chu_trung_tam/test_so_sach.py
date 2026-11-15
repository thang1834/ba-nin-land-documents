"""Hai sổ của địa bàn trên máy chủ trung tâm: danh sách đã làm (Biểu 1) nhập từ file → tra cứu như bản đọc từ file, bảng rà soát báo
hồ sơ đã làm; sổ bàn giao nhập từ so_ban_giao.xlsx, đánh dấu / bỏ đánh dấu báo cáo từ app, quyền, gửi lại, sự kiện, nhật ký."""

import json
from datetime import date

import openpyxl
import pytest
from sqlalchemy import delete, func, select, text

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam.quan_tri import main as lenh_quan_tri
from trung_tam.quan_tri import nhap_ban_giao, nhap_da_lam

MA_DB = 'tinh_t/xa_p'
BC1 = 'dot/ocr_thon_a/bao_cao/BaoCao_ThuThap_OCR_thon_a_14-11-2026_09h00.xlsx'
BC2 = 'dot/ocr_thon_a/bao_cao/BaoCao_ThuThap_OCR_thon_a_15-11-2026_10h30_dot2.xlsx'


def _bieu_1(duong, dong, ubnd=()):
    """BIEU 01 theo mẫu hiện hành (như tests/test_da_lam.bieu1_moi): tiêu đề dòng 2, dòng 4 số thứ tự cột, dữ liệu từ dòng 5.
    dong = [(mã GCN, tờ BĐĐC, thửa BĐĐC, chủ, địa chỉ)]; ubnd = [(tờ, thửa)] — dòng không mã."""
    _, _, da_lam = SS.loi()
    duong.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'BIEU 01'
    ws.append(['Số TT', 'Mã ĐVHC cấp xã', 'Thông tin về giấy chứng nhận'])
    for c, t in {3: 'Số phát hành GCN', 8: 'Họ và tên chủ sử dụng/', 22: da_lam.COT_TO_BDDC, 23: da_lam.COT_THUA_BDDC, 24: 'Địa chỉ thửa đất'}.items():
        ws.cell(2, c).value = t
    for c in range(2, 25):
        ws.cell(4, c).value = float(c - 1)
    for i, (ma, v, w, chu, dc) in enumerate(dong, 1):
        r = [None] * 24
        r[0], r[1], r[2], r[7], r[21], r[22], r[23] = i, '01234', ma, chu, v, w, dc
        ws.append(r)
    for v, w in ubnd:
        r = [None] * 24
        r[2], r[21], r[22] = 'UBND xã', v, w
        ws.append(r)
    wb.save(duong)


@pytest.fixture
def goc(tmp_path):
    """Thư mục dự án giả: Biểu 1 (3 mã GCN + 1 thửa UBND) khai trong dia_ban.json, sổ bàn giao có một báo cáo 2 hồ sơ."""
    _, ban_giao, _ = SS.loi()
    db = tmp_path / 'du_an' / 'data' / 'tinh_t' / 'xa_p'
    _bieu_1(db / 'dau_vao' / 'excel' / 'Bieu 1.xlsx', [('AB 400400', 12, 34, 'NGUYỄN VĂN GIẢ', 'Thôn A'), ('cd 000001', '047', 5.0, 'TRẦN THỊ GIẢ', 'Thôn B'),
                                                      ('EF 222222', 9, 9, 'LÊ VĂN GIẢ', 'Thôn A')], ubnd=[(7, 8)])
    (db / 'dia_ban.json').write_text(json.dumps({'ma_xa': '01234', 'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'}}), encoding='utf-8')
    ban_giao.ghi_bao_cao(db / 'ban_giao' / ban_giao.FILE, BC1, {'HS1': {'phien': 'ocr_thon_a', 'thon': 'Thôn A', 'dong': 2, 'dau': 'aaaa1111'},
                                                                'HS 2': {'phien': 'ocr_thon_a', 'thon': 'Thôn A', 'dong': 1, 'dau': 'bbbb2222'}},
                         date(2026, 11, 14), 'giao cho VPĐK')
    return tmp_path / 'du_an'


@pytest.fixture
def dia_ban(phien):
    db = M.DiaBan(ma=MA_DB, ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
    phien.add(db)
    phien.commit()
    return db


def _hs(**kw):
    return {'phien': 'ocr_thon_a', 'thon': 'Thôn A', 'dong': 1, 'dau': 'cccc3333', **kw}


def _su_kien(kh, h):
    r = kh.get('/api/v1/su-kien?tu=0&mot_lan=1', headers=h)
    ds = []
    for khoi in r.text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong:
            ds.append({'loai': dong['event'], **json.loads(dong['data'])})
    return ds


# ------------------------------------------------------------------------------------------------------------ danh sách đã làm
def test_nhap_da_lam_tra_cuu_nhu_ban_doc_tu_file(phien, may_khach, vao, dia_ban, goc, tmp_path):
    cfg, _, da_lam = SS.loi()
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/da-lam', headers=h).json()['co'] is False
    assert nhap_da_lam(phien, MA_DB, goc, thu_muc_kho=tmp_path / 'kho') == ('Bieu 1.xlsx', 4)
    phien.commit()
    tu_file = da_lam.doc(cfg.duong_dan(goc, MA_DB)['DIA_BAN_PATH'], cfg.duong_dan(goc, MA_DB)['INPUT_EXCEL'])
    dl, ng = SS.doc_da_lam(phien, dia_ban.id)
    assert dl.ma == tu_file.ma and dl.to_thua == tu_file.to_thua and (dl.so_dong, dl.so_dong_co_khoa) == (tu_file.so_dong, tu_file.so_dong_co_khoa)
    assert dl.co_ma('ab  400400') and dl.co_ma('CD 000001') and not dl.co_ma('ZZ 1')            # khóa mã: gộp trắng, không phân hoa thường
    assert [d['ma'] for d in dl.theo_to_thua('47', 5)] == ['cd 000001'] and dl.theo_to_thua(7, 8)[0]['ma'] == ''
    assert ng.tep_id is not None and len([p for p in (tmp_path / 'kho').rglob('*') if p.is_file()]) == 1   # bản gốc vào kho tệp
    tt = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/da-lam', headers=h).json()
    assert (tt['co'], tt['ten'], tt['sheet'], tt['so_ma'], tt['so_thua'], tt['so_dong']) == (True, 'Bieu 1.xlsx', 'BIEU 01', 3, 4, 4)
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/da-lam', headers=vao('la@gmail.com')).status_code == 403
    # nhập lại (file đổi): thay cả danh sách, không cộng dồn
    _bieu_1(goc / 'data' / 'tinh_t' / 'xa_p' / 'dau_vao' / 'excel' / 'Bieu 1.xlsx', [('AB 400400', 12, 34, 'A', 'x')])
    assert nhap_da_lam(phien, MA_DB, goc)[1] == 1
    assert phien.execute(select(func.count()).select_from(M.DaLamDong)).scalar() == 1
    assert phien.execute(select(func.count()).select_from(M.DaLamNguon)).scalar() == 1
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.doi_tuong == 'da_lam').order_by(M.NhatKy.id)).scalars().all()
    assert [n.sau['so_dong'] for n in nk] == [4, 1] and nk[1].truoc['so_dong'] == 4


def test_nhap_da_lam_chua_khai_hoac_mat_file(phien, dia_ban, goc):
    db = goc / 'data' / 'tinh_t' / 'xa_p'
    (db / 'dau_vao' / 'excel' / 'Bieu 1.xlsx').unlink()
    with pytest.raises(SystemExit, match='Không đọc được danh sách đã làm'):
        nhap_da_lam(phien, MA_DB, goc)
    (db / 'dia_ban.json').write_text(json.dumps({'ma_xa': '01234'}), encoding='utf-8')
    with pytest.raises(SystemExit, match='chưa khai danh sách đã làm'):
        nhap_da_lam(phien, MA_DB, goc)
    with pytest.raises(SystemExit, match='chưa có trong CSDL'):
        nhap_da_lam(phien, 'tinh_t/xa_khac', goc)


def test_bang_ra_soat_bao_ho_so_da_lam(phien, may_khach, vao, dia_ban, goc):
    """Như khung "hồ sơ đã có trong danh sách đã làm" của trang Rà soát trên máy: khớp theo C rồi mã hồ sơ; tờ / thửa trùng dưới mã
    khác chỉ báo; dòng Loại bỏ không xét."""
    _, review = RS.loi()

    def dong(_id, ma, **kw):
        r = {c: '' for c, _ in review.DATA_COLUMNS}
        r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_issues': '', '_yellow': set()})
        r.update(kw)
        return r
    RS.nhap_bang(phien, dia_ban, 'ocr_thon_a', 'ra_soat.xlsx', [
        dong('HS1#1', 'HS1', C='AB 400400'),                              # C có trong danh sách
        dong('EF 222222#1', 'EF 222222'),                                 # mã hồ sơ có trong danh sách
        dong('HS3#1', 'HS3', C='XX 9', V='47', W='5'),                    # tờ / thửa trùng dòng của mã khác
        dong('HS4#1', 'HS4', C='CD 000001', _trang_thai='Loại bỏ'),       # Loại bỏ: không xét
        dong('HS5#1', 'HS5', C='YY 1', V='1', W='1')])
    phien.commit()
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    po_id = phien.execute(select(M.PhienOcr.id)).scalar_one()
    d = may_khach.get(f'/api/v1/phien-ocr/{po_id}/ra-soat', headers=h).json()
    assert d['da_lam'] == {'ten': '', 'canh_bao': '', 'ma': [], 'to_thua': []}                 # chưa nhập danh sách
    nhap_da_lam(phien, MA_DB, goc)
    phien.commit()
    d = may_khach.get(f'/api/v1/phien-ocr/{po_id}/ra-soat', headers=h).json()
    assert d['da_lam']['ten'] == 'Bieu 1.xlsx' and d['da_lam']['ma'] == [['EF 222222', [7]], ['HS1', [5]]]
    assert d['da_lam']['to_thua'] == [['HS3#1', '47_5', 'cd 000001', 6]]


# ------------------------------------------------------------------------------------------------------------ sổ bàn giao
def test_nhap_so_ban_giao_giu_luc_ghi_khong_de(phien, may_khach, vao, dia_ban, goc):
    assert nhap_ban_giao(phien, MA_DB, goc) == 2
    phien.commit()
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    so = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/ban-giao', headers=h).json()
    assert so['so_ho_so'] == 2 and len(so['bao_cao']) == 1
    bc = so['bao_cao'][0]
    assert (bc['bao_cao'], bc['ngay'], bc['ghi_chu'], bc['so_ho_so']) == (BC1, '2026-11-14', 'giao cho VPĐK', 2)
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/ban-giao/ho-so', headers=h).json()
    assert [(x['ma'], x['dong'], x['dau'], x['phien'], x['thon']) for x in ds] == [('HS 2', '1', 'bbbb2222', 'ocr_thon_a', 'Thôn A'),
                                                                                   ('HS1', '2', 'aaaa1111', 'ocr_thon_a', 'Thôn A')]
    _, ban_giao, _ = SS.loi()
    tu_file = ban_giao.doc(goc / 'data' / 'tinh_t' / 'xa_p' / 'ban_giao' / ban_giao.FILE)
    assert [x['luc'] for x in ds] == [d['luc'] for d in tu_file] and all(x['may'] for x in ds)   # giữ Ghi lúc + tên máy của sổ cũ
    with pytest.raises(SystemExit, match='không nhập đè'):
        nhap_ban_giao(phien, MA_DB, goc)
    assert nhap_ban_giao(phien, MA_DB, goc, ghi_de=True) == 2
    assert phien.execute(select(func.count()).select_from(M.BanGiao)).scalar() == 2
    (goc / 'data' / 'tinh_t' / 'xa_p' / 'ban_giao' / ban_giao.FILE).unlink()
    with pytest.raises(SystemExit, match='Không thấy sổ bàn giao'):
        nhap_ban_giao(phien, MA_DB, goc, ghi_de=True)


def test_danh_dau_thay_bo_danh_dau_tu_app(phien, may_khach, vao, dia_ban, goc):
    nhap_ban_giao(phien, MA_DB, goc)
    # Sổ cũ ghi từ hôm trước. (Trong test, now() của CSDL đứng yên ở lúc mở giao dịch ngoài — sớm hơn "Ghi lúc" mà fixture vừa ghi vào
    # file bằng đồng hồ máy — nên không lùi thì thứ tự "báo cáo mới nhất" lúc đúng lúc sai theo ranh giới giây.)
    phien.execute(text("UPDATE ban_giao SET tao_luc = now() - interval '1 day'"))
    phien.commit()
    a = vao('a@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Máy của A', 'loai': 'windows'})
    duong = f'/api/v1/dia-ban/{dia_ban.id}/ban-giao'
    r = may_khach.post(duong, headers=a, json={'bao_cao': BC2, 'ngay': '2026-11-15', 'ghi_chu': '  đợt  2 ',
                                               'ho_so': {'HS3': _hs(), 'hs1': _hs(dau='dddd4444', dong=3), 'HS3 ': _hs()}})
    assert r.status_code == 200 and r.json() == {'bao_cao': BC2, 'ngay': '2026-11-15', 'so_ho_so': 2}, r.text   # 'HS3' và 'HS3 ' cùng khóa
    so = may_khach.get(duong, headers=a).json()
    assert [b['bao_cao'] for b in so['bao_cao']] == [BC2, BC1] and so['so_ho_so'] == 3                     # HS1 có ở cả hai báo cáo
    assert so['bao_cao'][0]['ghi_chu'] == 'đợt 2'
    # lần bàn giao hiện hành của HS1 là dòng mới nhất (báo cáo 2) — đúng quy tắc theo_ma của ban_giao.py
    _, ban_giao, _ = SS.loi()
    theo = ban_giao.theo_ma([SS.dong_so(b) for b in SS.doc_so(phien, dia_ban.id)])
    assert theo[ban_giao.khoa('HS1')]['bao_cao'] == BC2 and theo[ban_giao.khoa('HS1')]['dau'] == 'dddd4444'
    cua_bc2 = may_khach.get(duong + '/ho-so', headers=a, params={'bao_cao': BC2}).json()
    assert {x['ma'] for x in cua_bc2} == {'HS3', 'hs1'} and all(x['may'] == 'Máy của A' and x['nguoi_dung_id'] for x in cua_bc2)
    # đánh dấu lại cùng báo cáo: thay (đổi ngày, danh sách), không cộng dồn
    r = may_khach.post(duong, headers=a, json={'bao_cao': BC2, 'ngay': '2026-11-16', 'ho_so': {'HS9': _hs()}})
    assert r.json()['so_ho_so'] == 1 and may_khach.get(duong, headers=a).json()['so_ho_so'] == 3            # HS1, HS 2 (BC1) + HS9
    assert [x['ma'] for x in may_khach.get(duong + '/ho-so', headers=a, params={'bao_cao': BC2}).json()] == ['HS9']
    # bỏ đánh dấu: xóa dòng của báo cáo, bản cũ còn trong nhật ký; bỏ lần nữa → 0
    x = may_khach.delete(duong, headers=a, params={'bao_cao': BC2})
    assert x.status_code == 200 and x.json() == {'bao_cao': BC2, 'so_ho_so': 1}
    assert may_khach.delete(duong, headers=a, params={'bao_cao': BC2}).json()['so_ho_so'] == 0
    assert [b['bao_cao'] for b in may_khach.get(duong, headers=a).json()['bao_cao']] == [BC1]
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.doi_tuong == 'ban_giao', M.NhatKy.nguoi_dung_id.is_not(None)).order_by(M.NhatKy.id)).scalars().all()
    assert [n.hanh_dong for n in nk] == ['danh_dau', 'danh_dau', 'bo_danh_dau']
    assert nk[1].truoc == {'so_ho_so': 2} and nk[2].truoc['dong'][0]['ma'] == 'HS9'
    sk = [s['du_lieu'] for s in _su_kien(may_khach, a) if s['doi_tuong'] == 'ban_giao' and 'da_ban_giao' in s['du_lieu']]
    assert [(s['bao_cao'], s['da_ban_giao']) for s in sk] == [(BC2, True), (BC2, True), (BC2, False)]


def test_ban_giao_quyen_du_lieu_sai_gui_lai(phien, may_khach, vao, dia_ban):
    sua, xem, la = vao('a@gmail.com', quyen={dia_ban.id: 'sua'}), vao('x@gmail.com', quyen={dia_ban.id: 'xem'}), vao('la@gmail.com')
    duong = f'/api/v1/dia-ban/{dia_ban.id}/ban-giao'
    than = {'bao_cao': BC1, 'ho_so': {'HS1': _hs()}}
    assert may_khach.post(duong, headers=xem, json=than).status_code == 403
    assert may_khach.delete(duong, headers=xem, params={'bao_cao': BC1}).status_code == 403
    assert may_khach.get(duong, headers=la).status_code == 403 and may_khach.get(duong + '/ho-so', headers=la).status_code == 403
    assert may_khach.get(duong).status_code == 401 and may_khach.get('/api/v1/dia-ban/999999/ban-giao', headers=sua).status_code == 404
    for sai in ({'bao_cao': '', 'ho_so': {'HS1': _hs()}}, {'bao_cao': BC1, 'ho_so': {}}, {'bao_cao': BC1, 'ho_so': {' ': _hs()}},
                {'bao_cao': BC1, 'ngay': '32/13/2026', 'ho_so': {'HS1': _hs()}}, {'bao_cao': BC1, 'ho_so': {'HS1': _hs(dong=-1)}}):
        assert may_khach.post(duong, headers=sua, json=sai).status_code == 422, sai
    assert may_khach.delete(duong, headers=sua).status_code == 422                                          # thiếu ?bao_cao=
    # không gửi ngày: lấy hôm nay; gửi lại cùng khóa không ghi hai lần
    hk = {**sua, 'Idempotency-Key': 'k-bg'}
    r1, r2 = may_khach.post(duong, headers=hk, json=than), may_khach.post(duong, headers=hk, json=than)
    assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json() and r1.json()['ngay'] == date.today().isoformat()
    assert phien.execute(select(func.count()).select_from(M.NhatKy).where(M.NhatKy.hanh_dong == 'danh_dau')).scalar() == 1


def test_lenh_nhap_hai_so(monkeypatch, phien, dia_ban, goc, capsys):
    import trung_tam.quan_tri as QT

    class NhaMay:
        def begin(self):
            return self

        def __enter__(self):
            return phien

        def __exit__(self, *a):
            phien.flush()

    monkeypatch.setattr(QT, 'tao_engine', lambda url: type('E', (), {'dispose': lambda self: None})())
    monkeypatch.setattr(QT, 'tao_nha_may', lambda e: NhaMay())
    monkeypatch.delenv('TRUNG_TAM_KHO_TEP', raising=False)
    assert lenh_quan_tri(['nhap-da-lam', MA_DB, '--goc', str(goc)]) == 0
    assert lenh_quan_tri(['nhap-ban-giao', MA_DB, '--goc', str(goc)]) == 0
    assert lenh_quan_tri(['nhap-ban-giao', MA_DB, '--goc', str(goc), '--ghi-de']) == 0
    ra = capsys.readouterr().out
    assert 'đã nhập 4 dòng từ Bieu 1.xlsx' in ra and ra.count('Sổ bàn giao của tinh_t/xa_p: đã nhập 2 dòng') == 2


# ------------------------------------------------------------------------------------------------------------ nhiều giao dịch thật
def test_hai_nguoi_danh_dau_cung_bao_cao_cung_luc(engine_thu, url_thu, monkeypatch):
    """Kết nối thật: 6 yêu cầu đánh dấu CÙNG một báo cáo cùng lúc (mỗi yêu cầu một danh sách 3 hồ sơ) → không ai lỗi, sổ còn đúng 3
    dòng của một yêu cầu trọn vẹn (ghi sổ của địa bàn đi lần lượt — không trộn, không vi phạm ràng buộc duy nhất)."""
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from trung_tam import xac_thuc
    from trung_tam.cau_hinh import CauHinh
    from trung_tam.ung_dung import tao_ung_dung
    monkeypatch.setattr(xac_thuc, 'kiem_google', lambda token, _ids: {'email': token.partition(':')[2], 'email_verified': True})
    nm = sessionmaker(bind=engine_thu, expire_on_commit=False)
    with nm.begin() as p:
        db = M.DiaBan(ma='song_song/ban_giao', ten_tinh='T', ten_xa='X')
        nd = M.NguoiDung(email='bg-song-song@gmail.com', vai='admin')
        p.add_all([db, nd])
        p.flush()
        db_id, nd_id = db.id, nd.id
    try:
        with TestClient(tao_ung_dung(CauHinh(db_url=url_thu), engine=engine_thu), raise_server_exceptions=False) as kh:
            r = kh.post('/api/v1/dang-nhap/google', json={'id_token': 'gia:bg-song-song@gmail.com', 'thiet_bi': {'ten': 'Máy', 'loai': 'windows'}})
            h = {'Authorization': f'Bearer {r.json()["phien"]}'}
            duong = f'/api/v1/dia-ban/{db_id}/ban-giao'
            with ThreadPoolExecutor(6) as ex:
                kq = list(ex.map(lambda i: kh.post(duong, headers=h, json={'bao_cao': BC1, 'ghi_chu': f'lượt {i}',
                                                                           'ho_so': {f'HS{k}': _hs(dau=f'luot{i}') for k in range(3)}}), range(6)))
            assert [r.status_code for r in kq] == [200] * 6, [r.text for r in kq if r.status_code != 200]
            ds = kh.get(duong + '/ho-so', headers=h).json()
            assert len(ds) == 3 and len({x['dau'] for x in ds}) == 1 and len({x['ghi_chu'] for x in ds}) == 1
    finally:
        with nm.begin() as p:
            p.execute(delete(M.NhatKy).where((M.NhatKy.dia_ban_id == db_id) | (M.NhatKy.nguoi_dung_id == nd_id)))
            p.execute(delete(M.DiaBan).where(M.DiaBan.id == db_id))
            p.execute(delete(M.NguoiDung).where(M.NguoiDung.id == nd_id))
