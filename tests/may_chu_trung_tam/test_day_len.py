"""Đẩy dữ liệu từ máy quản trị lên máy chủ trung tâm qua mạng (trung_tam/day_len.py + routers/nhap.py): một lượt đẩy đưa đủ địa bàn,
hai sổ, sổ theo dõi, phiên (tổng kết, hồ sơ + PDF, bảng rà soát) — sau đó mọi tuyến đọc trả đúng như khi nhập bằng lệnh trên máy chủ;
chạy lại không đè, không tải lại tệp; chỉ quản trị viên; tệp sai băm / thiếu tệp bị từ chối."""

import hashlib
import json
from datetime import date

import pytest
from sqlalchemy import func, select

from trung_tam import bo_chay, day_len
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam.kho_tep import KhoTep

from .test_ho_so import _json_hs1, _pdf
from .test_so_sach import BC1, _bieu_1
from .test_theo_doi import _dong_so, _ghi_so

MA_DB = 'tinh_t/xa_p'
PHIEN_MAY = 'ocr_thon_a'


@pytest.fixture
def goc(tmp_path):
    """Thư mục dự án của "máy quản trị": đủ mọi thứ day_len đẩy."""
    _, review = RS.loi()
    _, ban_giao, _ = SS.loi()
    db = tmp_path / 'may_quan_tri' / 'data' / 'tinh_t' / 'xa_p'
    db.mkdir(parents=True)
    (db / 'thon.json').write_text(json.dumps({'thon': ['Thôn A', 'Thôn B'], 'to_ban_do': {'Thôn A': ['5', '6']}}, ensure_ascii=False), encoding='utf-8')
    (db / 'dia_ban.json').write_text(json.dumps({'ma_xa': '01234', 'ten': ['Tỉnh T', 'Xã P'], 'quy_doi_to': {'cu': {'12': '5'}},
                                                 'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'}}, ensure_ascii=False), encoding='utf-8')
    _bieu_1(db / 'dau_vao' / 'excel' / 'Bieu 1.xlsx', [('AB 400400', 12, 34, 'NGUYỄN VĂN GIẢ', 'Thôn A'), ('CD 000001', 47, 5, 'TRẦN THỊ GIẢ', 'Thôn B')])
    ban_giao.ghi_bao_cao(db / 'ban_giao' / ban_giao.FILE, BC1, {'HS0': {'phien': PHIEN_MAY, 'thon': 'Thôn A', 'dong': 1, 'dau': 'aaaa'}}, date(2026, 11, 14))
    _ghi_so(db / 'theo_doi' / 'THEO_DOI_GCN.xlsx', [_dong_so('12_34', 'Nguyễn Văn Giả'), _dong_so('47_5', 'Trần Thị Giả')])
    dot = db / 'dot' / PHIEN_MAY
    _pdf(dot / 'ho_so' / 'HS1' / 'HS1-GCN.pdf', 2)
    _pdf(dot / 'ho_so' / 'HS1' / 'HS1-GT.pdf', 1, mau='gray')
    (dot / 'ho_so' / 'HS1' / 'HS1.json').write_text(json.dumps(_json_hs1(), ensure_ascii=False), encoding='utf-8')
    (dot / 'manifest.json').write_text(json.dumps({'don_vi': 'Thôn A'}, ensure_ascii=False), encoding='utf-8')
    (dot / 'tong_ket.json').write_text(json.dumps({'ho_so': 1}), encoding='utf-8')
    dong = []
    for _id, kw in (('HS1#1', {'C': 'AB 400400', 'D': date(2003, 10, 6), 'H': 'NGUYỄN VĂN GIẢ', 'I': '012345678901', 'J': date(1974, 11, 2), 'AA': 86.3}),
                    ('HS1#2', {'H': 'TRẦN THỊ GIẢ', 'J': '1980'})):
        r = {c: '' for c, _ in review.DATA_COLUMNS}
        r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': 'HS1', '_file_gcn': 'HS1-GCN.pdf', '_file_gt': 'HS1-GT.pdf', '_rel': 'Chủ trên GCN',
                  '_so_trang': '2 / 1', '_phan_loai': 'Đủ', '_issues': [], '_fields_src': {}, **kw})
        dong.append(r)
    review.write_review(dot / 'ra_soat.xlsx', dong, [], {'HS1': (1, 1)})
    return tmp_path / 'may_quan_tri'


@pytest.fixture
def kho(tmp_path, app_thu):
    k = KhoTep(tmp_path / 'kho_may_chu')
    app_thu.state.kho_tep = k
    return k


def _gui(may_khach, h):
    def gui(method, duong, json=None, content=None):
        r = may_khach.request(method, duong, json=json, content=content, headers=h)
        return day_len.tra_loi(r.status_code, r)
    return gui


def test_mot_luot_day_dua_du_moi_thu_len_may_chu(phien, may_khach, vao, goc, kho):
    ra_soat, review = RS.loi()
    admin = vao('admin@gmail.com', 'admin')
    da_in = []
    assert day_len.day(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], in_ra=da_in.append) == [], da_in
    db = phien.execute(select(M.DiaBan)).scalar_one()
    assert (db.ten_tinh, db.ten_xa, db.ma_xa) == ('Tỉnh T', 'Xã P', '01234') and db.cau_hinh['quy_doi_to'] == {'cu': {'12': '5'}}
    assert [t['ten'] for t in may_khach.get(f'/api/v1/dia-ban/{db.id}/thon', headers=admin).json()] == ['Thôn A', 'Thôn B']
    dl = may_khach.get(f'/api/v1/dia-ban/{db.id}/da-lam', headers=admin).json()
    assert (dl['co'], dl['ten'], dl['so_ma'], dl['so_dong']) == (True, 'Bieu 1.xlsx', 2, 2)
    assert [b['bao_cao'] for b in may_khach.get(f'/api/v1/dia-ban/{db.id}/ban-giao', headers=admin).json()['bao_cao']] == [BC1]
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/so-theo-doi', headers=admin).json()['tong'] == 2
    # phiên: tổng kết, bảng rà soát đúng như giao diện trên máy đọc từ file, ảnh trang dựng được từ PDF đã tải lên
    po = phien.execute(select(M.PhienOcr)).scalar_one()
    assert po.ma == PHIEN_MAY and po.manifest == {'don_vi': 'Thôn A'} and po.tong_ket == {'ho_so': 1}
    bang = may_khach.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=admin).json()
    tu_file = review.read_review(goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY / 'ra_soat.xlsx', full=True)
    mong = {r['_id']: ra_soat.dong_json(r, tu_file) for r in tu_file}
    assert {x['_id']: {k: v for k, v in x.items() if k not in ('id', 'phien_ban')} for x in bang['dong']} == mong
    assert bang['dong'][0]['D'] == '2003-10-06' and bang['da_lam']['ma'] == [['HS1', [5]]]      # C của HS1 có trong danh sách đã làm
    dong_id = bang['dong'][0]['id']
    trang = may_khach.get(f'/api/v1/ra-soat-dong/{dong_id}/trang-anh', headers=admin).json()
    assert [t['label'] for t in trang['trang']] == ['GCN 1/2', 'GCN 2/2', 'GT 1/1'] and not any(t['loi'] for t in trang['trang'])
    assert may_khach.get(f'/api/v1/ra-soat-dong/{dong_id}/anh?trang=0', headers=admin).content[:2] == b'\xff\xd8'
    assert len([p for p in kho.goc.rglob('*') if p.is_file()]) == 2 and any('tải 2 tệp' in s for s in da_in)
    bo_chay.dung_vung_tam(phien, goc.parent / 'vung_tam', po, db)                               # đủ đầu vào cho Bước 5 trên máy chủ
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.hanh_dong == 'day_len')).scalars().all()
    assert {n.doi_tuong for n in nk} == {'dia_ban', 'da_lam', 'ban_giao', 'theo_doi', 'ho_so_phien', 'ra_soat_bang'} and all(n.nguoi_dung_id for n in nk)

    # đẩy lại: địa bàn / hồ sơ không đổi, không tải lại tệp; sổ + bảng đã có trên máy chủ thì bị từ chối, không đè
    da_in.clear()
    hong = day_len.day(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], in_ra=da_in.append)
    assert [m for m, _ in hong] == ['sổ bàn giao', 'sổ theo dõi', f'phiên {PHIEN_MAY} — bảng ra_soat.xlsx'] and all('không nhập đè' in c for _, c in hong)
    assert any('không đổi 1; tải 0 tệp' in s for s in da_in) and any('địa bàn tinh_t/xa_p: không đổi' in s for s in da_in)
    assert phien.execute(select(func.count()).select_from(M.RaSoatDong)).scalar() == 2
    # … trừ khi --ghi-de; --bo-qua-tep không tải PDF (hồ sơ mất file → cập nhật)
    da_in.clear()
    assert day_len.day(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], ghi_de=True, bo_qua_tep=True, in_ra=da_in.append) == []
    assert any('cập nhật 1' in s and '--bo-qua-tep' in s for s in da_in)
    assert day_len.cac_phien_co_bang(goc, MA_DB) == [PHIEN_MAY]
    assert [m for m, _ in day_len.day(_gui(may_khach, admin), goc, MA_DB, ['phien_khong_co'], ghi_de=True, in_ra=da_in.append)] == ['phiên phien_khong_co']


def test_khai_bao_sua_tren_may_chu_khong_bi_luot_day_ghi_de(phien, may_khach, vao, goc, kho):
    """17/11/2026: khai báo địa bàn sửa ở trang Quản trị của bản web không bị lượt day_len sau âm thầm ghi đè — máy chủ giữ bản của nó,
    báo chỗ khác; --keo-khai-bao lấy về máy quản trị, --ghi-de-khai-bao thay bằng bản của máy quản trị."""
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []
    qt, thu_muc = '/api/v1/quan-tri-dia-ban', goc / 'data' / 'tinh_t' / 'xa_p'

    def day(**kw):
        da_in.clear()
        return [m for m, _ in day_len.day(gui, goc, MA_DB, in_ra=da_in.append, ban_do=False, **kw)]

    def thon_may_chu():
        phien.expire_all()
        return [(t.ten, t.to_ban_do) for t in phien.execute(select(M.Thon).order_by(M.Thon.thu_tu)).scalars()]

    def dong(ten, *to):
        return {'ten': ten, 'to_ban_do': list(to), 'thon_cu': [], 'ten_cu': []}

    assert day() == []
    # quản trị viên sửa bảng thôn trên bản web: bớt tờ của Thôn A, bỏ Thôn B, thêm Thôn C
    assert may_khach.put(f'{qt}/thon', headers=admin, json={'dia_ban': MA_DB, 'dong': [dong('Thôn A', '5'), dong('Thôn C')]}).status_code == 200
    assert thon_may_chu() == [('Thôn A', ['5']), ('Thôn C', [])]
    assert 'khai báo địa bàn' in day() and thon_may_chu() == [('Thôn A', ['5']), ('Thôn C', [])]
    cau = next(s for s in da_in if 'khai báo địa bàn' in s)
    assert 'admin@gmail.com' in cau and 'danh sách thôn' in cau and 'tờ của thôn' in cau and '--keo-khai-bao' in cau and '--ghi-de-khai-bao' in cau
    assert any('danh sách đã làm' in s and s.startswith('✓') for s in da_in)            # các mục sau vẫn đẩy

    # --keo-khai-bao: bản của máy chủ về file của máy quản trị (khóa khác của dia_ban.json giữ nguyên), bản cũ được chép lại
    kb = may_khach.get('/api/v1/nhap/dia-ban', params={'ma': MA_DB}, headers=admin).json()
    assert (kb['ten_xa'], [t['ten'] for t in kb['thon']]) == ('Xã P', ['Thôn A', 'Thôn C'])
    day_len.keo_khai_bao(gui, goc, MA_DB, in_ra=da_in.append)
    assert json.loads((thu_muc / 'thon.json').read_text(encoding='utf-8')) == {'thon': ['Thôn A', 'Thôn C'], 'to_ban_do': {'Thôn A': ['5']}}
    may = json.loads((thu_muc / 'dia_ban.json').read_text(encoding='utf-8'))
    assert may['da_lam'] == {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'} and may['quy_doi_to'] == {'cu': {'12': '5'}} and may['ten'] == ['Tỉnh T', 'Xã P']
    luu = list((goc / 'data' / '_he_thong' / 'sao_luu_khai_bao').iterdir())
    assert len(luu) == 1 and json.loads((luu[0] / 'thon.json').read_text(encoding='utf-8'))['thon'] == ['Thôn A', 'Thôn B']
    assert 'khai báo địa bàn' not in day() and any('địa bàn tinh_t/xa_p: không đổi' in s for s in da_in)

    # sửa tiếp trên bản web (đổi tên xã, thêm Thôn D) rồi --ghi-de-khai-bao: máy chủ về đúng bản của máy quản trị, thôn thừa bị xóa
    assert may_khach.put(f'{qt}/xa', headers=admin, json={'dia_ban': MA_DB, 'ten': 'Xã P Mới', 'ma_xa': '', 'cap_xa': '', 'xa_cu': []}).status_code == 200
    assert may_khach.put(f'{qt}/thon', headers=admin, json={'dia_ban': MA_DB, 'dong': [dong('Thôn A', '5'), dong('Thôn C'), dong('Thôn D')]}).status_code == 200
    assert 'khai báo địa bàn' in day() and 'tên' in next(s for s in da_in if 'khai báo địa bàn' in s)
    assert 'khai báo địa bàn' not in day(ghi_de_khai_bao=True) and any('đã cập nhật' in s and 'xóa 1' in s for s in da_in)
    assert thon_may_chu() == [('Thôn A', ['5']), ('Thôn C', [])] and phien.execute(select(M.DiaBan)).scalar_one().ten_xa == 'Xã P'
    assert 'khai báo địa bàn' not in day() and any('địa bàn tinh_t/xa_p: không đổi' in s for s in da_in)   # lần đổi gần nhất là lượt đẩy
    # chỉ quản trị viên đọc được khai báo; mã lạ → 404
    assert may_khach.get('/api/v1/nhap/dia-ban', params={'ma': MA_DB}, headers=vao('nv@gmail.com')).status_code == 403
    assert may_khach.get('/api/v1/nhap/dia-ban', params={'ma': 'tinh_t/khong_co'}, headers=admin).status_code == 404


def test_danh_sach_da_lam_luu_tren_ban_web_khong_bi_luot_day_ghi_de(phien, may_khach, vao, goc, kho, tmp_path):
    """17/11/2026: ô Tổng hợp thửa đã xử lý của bản web lưu được danh sách đã làm của địa bàn (PUT /dia-ban/{id}/da-lam — file Excel đã
    tải lên cây tệp, đọc bằng da_lam.doc_file); lượt day_len sau không âm thầm thay — máy chủ giữ bản của nó, --ghi-de-da-lam thì thay."""
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []

    def day(**kw):
        da_in.clear()
        return [m for m, _ in day_len.day(gui, goc, MA_DB, in_ra=da_in.append, ban_do=False, **kw)]
    assert day() == []
    db_id = phien.execute(select(M.DiaBan.id)).scalar_one()
    u = f'/api/v1/dia-ban/{db_id}'
    nv, xem = vao('nv@gmail.com', quyen={db_id: 'sua'}), vao('xem@gmail.com', quyen={db_id: 'xem'})

    def tai_len(ten, dong):
        _bieu_1(tmp_path / 'web' / ten, dong)
        assert may_khach.put(f'{u}/tep-excel', params={'ten': ten}, content=(tmp_path / 'web' / ten).read_bytes(), headers=nv).status_code == 200

    def may_chu():
        tt = may_khach.get(f'{u}/da-lam', headers=xem).json()
        return tt['ten'], tt['so_ma'], tt['so_thua']
    tai_len('Bieu moi.xlsx', [('EF 222222', 9, 9, 'LÊ VĂN GIẢ', 'Thôn A')])
    assert may_chu() == ('Bieu 1.xlsx', 2, 2)
    # không lưu được: chỉ quyền xem, file chưa có trên máy chủ, đường dẫn ngoài dau_vao/excel/, sai sheet — danh sách giữ như cũ
    than = {'tep': 'dau_vao/excel/Bieu moi.xlsx', 'sheet': ''}
    assert may_khach.put(f'{u}/da-lam', json=than, headers=xem).status_code == 403
    r = may_khach.put(f'{u}/da-lam', json={'tep': 'dau_vao/excel/Khong co.xlsx'}, headers=nv)
    assert (r.status_code, r.json()['ma'], r.json()['truong']) == (422, 'chua_co_tep', 'tep')
    assert may_khach.put(f'{u}/da-lam', json={'tep': 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'}, headers=nv).status_code == 422
    r = may_khach.put(f'{u}/da-lam', json={**than, 'sheet': 'Sheet lạ'}, headers=nv)
    assert r.status_code == 422 and 'Bieu moi.xlsx không có sheet' in r.json()['loi'] and str(kho.goc) not in r.json()['loi']
    assert may_chu() == ('Bieu 1.xlsx', 2, 2)
    # lưu: thay cả danh sách, nhật ký ghi người lưu, Bước 1 / Bước 4 đọc danh sách mới
    r = may_khach.put(f'{u}/da-lam', json=than, headers=nv)
    assert r.status_code == 200 and r.json() == {'ten': 'Bieu moi.xlsx', 'sheet': 'BIEU 01', 'so_dong': 1, 'so_ma': 1, 'so_thua': 1}
    assert may_chu() == ('Bieu moi.xlsx', 1, 1) and SS.doc_da_lam(phien, db_id)[0].co_ma('ef 222222')
    assert may_khach.get(f'{u}/buoc-1/ngu-canh', headers=nv).json()['da_lam'] == {'co': True, 'ten': 'Bieu moi.xlsx', 'sheet': 'BIEU 01',
                                                                                 'so_ma': 1, 'so_thua': 1}
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.doi_tuong == 'da_lam', M.NhatKy.hanh_dong == 'nhap').order_by(M.NhatKy.id.desc())).scalars().first()
    assert nk.nguoi_dung_id is not None and (nk.truoc['ten'], nk.sau['ten']) == ('Bieu 1.xlsx', 'Bieu moi.xlsx')
    assert SS.nguoi_luu_da_lam(phien, db_id)[0] == 'nv@gmail.com'
    # lượt đẩy của máy quản trị (file khác): máy chủ GIỮ bản vừa lưu, báo ✗ kèm cách làm; các mục sau vẫn đẩy
    assert 'danh sách đã làm' in day() and may_chu() == ('Bieu moi.xlsx', 1, 1)
    cau = next(s for s in da_in if s.startswith('✗ danh sách đã làm'))
    assert 'nv@gmail.com' in cau and 'Bieu moi.xlsx' in cau and 'Bieu 1.xlsx' in cau and '--ghi-de-da-lam' in cau
    assert any(s.startswith('✓ sổ bàn giao') or s.startswith('✗ sổ bàn giao') for s in da_in)
    # --ghi-de-da-lam: thay bằng bản của máy quản trị; lần đổi gần nhất là lượt đẩy → lượt sau đẩy như thường
    assert 'danh sách đã làm' not in day(ghi_de_da_lam=True) and may_chu() == ('Bieu 1.xlsx', 2, 2)
    assert SS.nguoi_luu_da_lam(phien, db_id) is None and 'danh sách đã làm' not in day()
    # lưu trên bản web đúng file máy quản trị đang dùng: hai bản giống nhau → lượt đẩy không báo gì
    assert may_khach.put(f'{u}/tep-excel', params={'ten': 'Bieu 1.xlsx'}, headers=nv,
                         content=(goc / 'data' / 'tinh_t' / 'xa_p' / 'dau_vao' / 'excel' / 'Bieu 1.xlsx').read_bytes()).status_code == 200
    assert may_khach.put(f'{u}/da-lam', json={'tep': 'dau_vao/excel/Bieu 1.xlsx'}, headers=nv).json()['so_ma'] == 2
    assert SS.nguoi_luu_da_lam(phien, db_id)[0] == 'nv@gmail.com' and 'danh sách đã làm' not in day()
    # máy chủ chưa đặt kho tệp: 503, không 500
    kho_cu, may_khach.app.state.kho_tep = may_khach.app.state.kho_tep, None
    assert may_khach.put(f'{u}/da-lam', json=than, headers=nv).json()['ma'] == 'chua_co_kho_tep'
    may_khach.app.state.kho_tep = kho_cu


def test_bao_cao_ngay_sua_tren_ban_web_khong_bi_day_tep_ghi_de(phien, may_khach, vao, goc, kho):
    """17/11/2026: `day_len --tep bao_cao_ngay` không âm thầm đè file Báo cáo ngày vừa được sửa ở bản web (lần ghi gần nhất trong nhật ký
    'bao_cao_ngay' là them / sua của trang, không phải một lượt đẩy) — giữ cả bộ file bao_cao_ngay/, file khác của lượt --tep vẫn đẩy;
    --ghi-de-bao-cao-ngay thì thay."""
    from trung_tam import tep_dia_ban as TDB
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []
    assert day_len.day(gui, goc, MA_DB, in_ra=lambda *_: None, ban_do=False) == []
    db_id = phien.execute(select(M.DiaBan.id)).scalar_one()
    thu_muc = goc / 'data' / 'tinh_t' / 'xa_p'
    f_bc, f_tt, f_tdp = 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'bao_cao_ngay/bao_cao_ngay.json', 'dau_vao/excel/TDP X.xlsx'

    def may(**tep):
        for d, nd in tep.items():
            (thu_muc / d).parent.mkdir(parents=True, exist_ok=True)
            (thu_muc / d).write_bytes(nd)

    def day_tep(**kw):
        da_in.clear()
        return [m for m, _ in day_len.day_tep(gui, db_id, goc, MA_DB, ['bao_cao_ngay', f_tdp], in_ra=da_in.append, **kw)]

    def tren_may_chu(d):
        phien.expire_all()
        r = TDB.mot(phien, db_id, d)
        return kho.mo(r[1]).read_bytes() if r else None

    def web_sua(d, nd):
        """Như một lần Lưu ở tab Báo cáo ngày của bản web: file vào cây tệp + dòng nhật ký 'sua' của người sửa."""
        nguoi = phien.execute(select(M.NguoiDung.id).where(M.NguoiDung.email == 'nv@gmail.com')).scalar_one()
        sha = hashlib.sha256(nd).hexdigest()
        kho.nhan(sha, [nd])
        TDB.ghi(phien, db_id, [(d, sha, len(nd))], nguoi)
        phien.add(M.NhatKy(nguoi_dung_id=nguoi, dia_ban_id=db_id, hanh_dong='sua', doi_tuong='bao_cao_ngay', doi_tuong_id=str(db_id)))
        phien.commit()
    vao('nv@gmail.com', quyen={db_id: 'sua'})
    may(**{f_bc: b'ban may 1', f_tt: b'{}', f_tdp: b'tdp 1'})
    assert day_tep() == [] and tren_may_chu(f_bc) == b'ban may 1'                    # chưa ai sửa trên web: đẩy như cũ
    may(**{f_bc: b'ban may 2'})
    assert day_tep() == [] and tren_may_chu(f_bc) == b'ban may 2'                    # lần ghi gần nhất là lượt đẩy: máy quản trị vẫn thay được
    web_sua(f_bc, b'ban web')
    may(**{f_bc: b'ban may 3', f_tt: b'{"a": 1}', f_tdp: b'tdp 2'})
    assert day_tep() == ['Báo cáo ngày']
    assert (tren_may_chu(f_bc), tren_may_chu(f_tt), tren_may_chu(f_tdp)) == (b'ban web', b'{}', b'tdp 2')   # giữ cả bộ báo cáo, file khác vẫn đẩy
    cau = next(s for s in da_in if s.startswith('✗ Báo cáo ngày'))
    assert 'nv@gmail.com' in cau and f_bc in cau and '--ghi-de-bao-cao-ngay' in cau
    assert any(s.startswith('✓ tệp địa bàn: 1 file') for s in da_in)
    assert day_tep() == ['Báo cáo ngày'] and tren_may_chu(f_bc) == b'ban web'        # đẩy lại vẫn giữ
    assert day_tep(ghi_de_bao_cao_ngay=True) == [] and (tren_may_chu(f_bc), tren_may_chu(f_tt)) == (b'ban may 3', b'{"a": 1}')
    may(**{f_bc: b'ban may 4'})
    assert day_tep() == [] and tren_may_chu(f_bc) == b'ban may 4'                    # sau khi ghi đè, mốc gần nhất lại là lượt đẩy
    # bản web sửa ra đúng nội dung máy quản trị đang có: không có gì để giữ
    web_sua(f_bc, b'ban may 4')
    assert day_tep() == []


def test_chi_quan_tri_vien_day_duoc(phien, may_khach, vao, goc, kho):
    nv = vao('nv@gmail.com')
    hong = day_len.day(_gui(may_khach, nv), goc, MA_DB, [PHIEN_MAY], in_ra=lambda s: None)
    assert [m for m, _ in hong] == ['địa bàn'] and phien.execute(select(func.count()).select_from(M.DiaBan)).scalar() == 0
    for method, duong, than in (('PUT', '/api/v1/nhap/dia-ban/1/da-lam', {'ten': 'x', 'sheet': 'y', 'dong': []}), ('POST', '/api/v1/nhap/tep/thieu', {'sha256': []}),
                                ('PUT', '/api/v1/nhap/tep/' + '0' * 64, None), ('PUT', '/api/v1/nhap/phien-ocr/1/ho-so', {'ho_so': [{'ma': 'a', 'ket_qua': {}}]})):
        assert may_khach.request(method, duong, json=than, headers=nv).status_code == 403, duong
        assert may_khach.request(method, duong, json=than).status_code == 401, duong


def test_tep_sai_bam_thieu_tep_du_lieu_sai(phien, may_khach, vao, kho):
    admin = vao('admin@gmail.com', 'admin')
    db = M.DiaBan(ma=MA_DB, ten_tinh='T', ten_xa='P')
    phien.add(db)
    phien.commit()
    noi_dung = b'%PDF-gia'
    dung = hashlib.sha256(noi_dung).hexdigest()
    assert may_khach.put('/api/v1/nhap/tep/' + '0' * 64, content=noi_dung, headers=admin).json()['ma'] == 'sai_sha256'
    assert not kho.co('0' * 64) and not [p for p in kho.goc.rglob('*.tam')]
    assert may_khach.put('/api/v1/nhap/tep/khong-phai-bam', content=noi_dung, headers=admin).status_code == 422
    assert may_khach.post('/api/v1/nhap/tep/thieu', json={'sha256': [dung, dung]}, headers=admin).json() == {'thieu': [dung]}
    assert may_khach.put(f'/api/v1/nhap/tep/{dung}', content=noi_dung, headers=admin).json() == {'sha256': dung, 'co': 8, 'moi': True}
    assert may_khach.put(f'/api/v1/nhap/tep/{dung}', content=noi_dung, headers=admin).json()['moi'] is False       # tải lại: không ghi lần hai
    assert may_khach.post('/api/v1/nhap/tep/thieu', json={'sha256': [dung]}, headers=admin).json() == {'thieu': []}
    po = may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/phien-ocr/p1', json={}, headers=admin).json()
    assert po['ma'] == 'p1' and may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/phien-ocr/a%2Fb', json={}, headers=admin).status_code in (404, 422)
    thieu = 'f' * 64
    r = may_khach.put(f'/api/v1/nhap/phien-ocr/{po["id"]}/ho-so', headers=admin,
                      json={'ho_so': [{'ma': 'HS1', 'ket_qua': {'ma_ho_so': 'HS1'}, 'tep': [{'ten': 'a.pdf', 'sha256': dung}, {'ten': 'b.pdf', 'sha256': thieu}]}]})
    assert r.status_code == 409 and r.json()['ma'] == 'thieu_tep' and r.json()['thieu'] == [thieu]
    assert phien.execute(select(func.count()).select_from(M.HoSo)).scalar() == 0                                  # thiếu tệp: không ghi gì
    r = may_khach.put(f'/api/v1/nhap/phien-ocr/{po["id"]}/ho-so', headers=admin,
                      json={'ho_so': [{'ma': 'HS1', 'ket_qua': {'ma_ho_so': 'HS1'}, 'tep': [{'ten': 'a.pdf', 'sha256': dung, 'so_trang': 3}]}]})
    assert r.json() == {'them': 1, 'sua': 0, 'khong_doi': 0}
    assert phien.execute(select(M.HoSoTep.so_trang)).scalar_one() == 3 and phien.execute(select(M.Tep.co)).scalar_one() == 8
    # bảng: tên sai dạng, trạng thái lạ; sổ theo dõi: sheet lạ; địa bàn / phiên không có
    for ten, than, ma in (('bang.xlsx', {'dong': []}, 422), ('ra_soat.xlsx', {'dong': [{'_id': 'A#1', '_ma_ho_so': 'A', '_trang_thai': 'Xong'}]}, 422)):
        assert may_khach.put(f'/api/v1/nhap/phien-ocr/{po["id"]}/bang/{ten}', json=than, headers=admin).status_code == ma, ten
    assert may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/so-theo-doi', json={'theo_tab': {'Sheet lạ': []}}, headers=admin).status_code == 422
    assert may_khach.put('/api/v1/nhap/dia-ban/999999/ban-giao', json={'dong': []}, headers=admin).status_code == 404
    assert may_khach.put('/api/v1/nhap/phien-ocr/999999/bang/ra_soat.xlsx', json={'dong': []}, headers=admin).status_code == 404
    kho_cu, may_khach.app.state.kho_tep = may_khach.app.state.kho_tep, None
    assert may_khach.post('/api/v1/nhap/tep/thieu', json={'sha256': []}, headers=admin).status_code == 503
    may_khach.app.state.kho_tep = kho_cu


def test_lenh_day_len(monkeypatch, may_khach, vao, goc, kho, capsys):
    admin = vao('admin@gmail.com', 'admin')
    monkeypatch.setattr(day_len, 'tao_gui', lambda may_chu, chuoi: _gui(may_khach, admin) if chuoi == 'phien-thu' else None)
    monkeypatch.setenv(day_len.BIEN_PHIEN, 'phien-thu')
    assert day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu/', '--goc', str(goc), '--moi-phien']) == 0
    ra = capsys.readouterr().out
    assert 'Xong: đã đẩy hết.' in ra and f'phiên {PHIEN_MAY} — bảng ra_soat.xlsx: 2 dòng' in ra and 'sổ theo dõi: 2 dòng sheet THEO DÕI' in ra
    assert day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu', '--goc', str(goc), '--phien', PHIEN_MAY]) == 1    # đẩy lại không --ghi-de
    assert 'mục không đẩy được' in capsys.readouterr().out
    monkeypatch.delenv(day_len.BIEN_PHIEN)
    monkeypatch.setattr(day_len, 'phien_cua_app', lambda may_chu: None)
    with pytest.raises(SystemExit, match='Chưa có phiên đăng nhập'):
        day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu', '--goc', str(goc)])
