"""Đẩy dữ liệu từ máy quản trị lên máy chủ trung tâm qua mạng (trung_tam/day_len.py + routers/nhap.py): một lượt đẩy đưa đủ địa bàn,
hai sổ, sổ theo dõi, phiên (tổng kết, hồ sơ + PDF, bảng rà soát) — sau đó mọi tuyến đọc trả đúng như khi nhập bằng lệnh trên máy chủ;
chạy lại không đè, không tải lại tệp; chỉ quản trị viên; tệp sai băm / thiếu tệp bị từ chối."""

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select

from trung_tam import bo_chay, day_len
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam.kho_tep import FileStore

from .test_ho_so import _json_hs1, _pdf
from .test_so_sach import BC1, _bieu_1
from .test_theo_doi import _dong_so, _ghi_so

MA_DB = 'tinh_t/xa_p'
PHIEN_MAY = 'ocr_thon_a'


@pytest.fixture
def goc(tmp_path):
    """Thư mục dự án của "máy quản trị": đủ mọi thứ day_len đẩy."""
    _, review = RS.error()
    _, ban_giao, _ = SS.error()
    db = tmp_path / 'may_quan_tri' / 'data' / 'tinh_t' / 'xa_p'
    db.mkdir(parents=True)
    (db / 'thon.json').write_text(json.dumps({'thon': ['Thôn A', 'Thôn B'], 'to_ban_do': {'Thôn A': ['5', '6']}}, ensure_ascii=False), encoding='utf-8')
    (db / 'dia_ban.json').write_text(json.dumps({'ma_xa': '01234', 'ten': ['Tỉnh T', 'Xã P'], 'quy_doi_to': {'cu': {'12': '5'}},
                                                 'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'}}, ensure_ascii=False), encoding='utf-8')
    _bieu_1(db / 'dau_vao' / 'excel' / 'Bieu 1.xlsx', [('AB 400400', 12, 34, 'NGUYỄN VĂN GIẢ', 'Thôn A'), ('CD 000001', 47, 5, 'TRẦN THỊ GIẢ', 'Thôn B')])
    ban_giao.mark_report_handed_over(db / 'ban_giao' / ban_giao.FILE_NAME, BC1, {'HS0': {'phien': PHIEN_MAY, 'thon': 'Thôn A', 'dong': 1, 'dau': 'aaaa'}}, date(2026, 11, 14))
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
def kho(goc_may_chu, app_thu):
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


def _gui(may_khach, h):
    def gui(method, duong, json=None, content=None):
        r = may_khach.request(method, duong, json=json, content=content, headers=h)
        return day_len.reply(r.status_code, r)
    return gui


def test_mot_luot_day_dua_du_moi_thu_len_may_chu(phien, may_khach, vao, goc, kho):
    ra_soat, review = RS.error()
    admin = vao('admin@gmail.com', 'admin')
    da_in = []
    assert day_len.push(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], in_ra=da_in.append) == [], da_in
    db = phien.execute(select(M.Locality)).scalar_one()
    assert (db.ten_tinh, db.ten_xa, db.ma_xa) == ('Tỉnh T', 'Xã P', '01234') and db.cau_hinh['quy_doi_to'] == {'cu': {'12': '5'}}
    assert [t['ten'] for t in may_khach.get(f'/api/v1/dia-ban/{db.id}/thon', headers=admin).json()] == ['Thôn A', 'Thôn B']
    dl = may_khach.get(f'/api/v1/dia-ban/{db.id}/da-lam', headers=admin).json()
    assert (dl['co'], dl['ten'], dl['so_ma'], dl['so_dong']) == (True, 'Bieu 1.xlsx', 2, 2)
    assert [b['bao_cao'] for b in may_khach.get(f'/api/v1/dia-ban/{db.id}/ban-giao', headers=admin).json()['bao_cao']] == [BC1]
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/so-theo-doi', headers=admin).json()['tong'] == 2
    # phiên: tổng kết, bảng rà soát đúng như giao diện trên máy đọc từ file, ảnh trang dựng được từ PDF đã tải lên
    po = phien.execute(select(M.OcrSession)).scalar_one()
    assert po.ma == PHIEN_MAY and po.manifest == {'don_vi': 'Thôn A'} and po.tong_ket == {'ho_so': 1}
    bang = may_khach.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=admin).json()
    tu_file = review.read_review(goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY / 'ra_soat.xlsx', full=True)
    mong = {r['_id']: ra_soat.row_json(r, tu_file) for r in tu_file}
    assert {x['_id']: {k: v for k, v in x.items() if k not in ('id', 'phien_ban')} for x in bang['dong']} == mong
    assert bang['dong'][0]['D'] == '2003-10-06' and bang['da_lam']['ma'] == [['HS1', [5]]]      # C của HS1 có trong danh sách đã làm
    dong_id = bang['dong'][0]['id']
    trang = may_khach.get(f'/api/v1/ra-soat-dong/{dong_id}/trang-anh', headers=admin).json()
    assert [t['label'] for t in trang['trang']] == ['GCN 1/2', 'GCN 2/2', 'GT 1/1'] and not any(t['loi'] for t in trang['trang'])
    assert may_khach.get(f'/api/v1/ra-soat-dong/{dong_id}/anh?trang=0', headers=admin).content[:2] == b'\xff\xd8'
    # 2 PDF của hồ sơ + Excel đầu vào (phần tệp gốc)
    assert len([p for p in kho.root.rglob('*') if p.is_file()]) == 3 and any('tải 2 tệp' in s for s in da_in)
    bo_chay.build_temp_area(phien, goc.parent / 'vung_tam', po, db)                               # đủ đầu vào cho Bước 5 trên máy chủ
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'day_len')).scalars().all()
    assert {n.doi_tuong for n in nk} == {'dia_ban', 'da_lam', 'ban_giao', 'theo_doi', 'phien_ocr', 'ho_so_phien', 'ra_soat_bang', 'tep_dia_ban'}
    assert all(n.nguoi_dung_id for n in nk)
    ls = phien.execute(select(M.History)).scalars().all()
    assert {(x.bang, x.viec, x.nguon) for x in ls} == {('ra_soat_dong', 'them', 'day_len')}     # sổ trống nhập lần đầu: không ghi từng thửa

    # đẩy lại: địa bàn / hồ sơ không đổi, không tải lại tệp; sổ + bảng đã có trên máy chủ thì bị từ chối, không đè
    da_in.clear()
    hong = day_len.push(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], in_ra=da_in.append)
    assert [m for m, _ in hong] == ['sổ bàn giao', 'sổ theo dõi', f'phiên {PHIEN_MAY} — bảng ra_soat.xlsx'] and all('không nhập đè' in c for _, c in hong)
    assert any('không đổi 1; tải 0 tệp' in s for s in da_in) and any('địa bàn tinh_t/xa_p: không đổi' in s for s in da_in)
    assert phien.execute(select(func.count()).select_from(M.ReviewRow)).scalar() == 2
    # … trừ khi --ghi-de; --bo-qua-tep không tải PDF (hồ sơ mất file → cập nhật)
    da_in.clear()
    assert day_len.push(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], overwrite=True, remove_through_file=True, in_ra=da_in.append) == []
    assert any('cập nhật 1' in s and '--bo-qua-tep' in s for s in da_in)
    assert day_len.sessions_with_table(goc, MA_DB) == [PHIEN_MAY]
    assert [m for m, _ in day_len.push(_gui(may_khach, admin), goc, MA_DB, ['phien_khong_co'], overwrite=True, in_ra=da_in.append)] == ['phiên phien_khong_co']


def test_khai_bao_sua_tren_may_chu_khong_bi_luot_day_ghi_de(phien, may_khach, vao, goc, kho):
    """17/11/2026: khai báo địa bàn sửa ở trang Quản trị của bản web không bị lượt day_len sau âm thầm ghi đè — máy chủ giữ bản của nó,
    báo chỗ khác; --keo-khai-bao lấy về máy quản trị, --ghi-de-khai-bao thay bằng bản của máy quản trị."""
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []
    qt, thu_muc = '/api/v1/quan-tri-dia-ban', goc / 'data' / 'tinh_t' / 'xa_p'

    def day(**kw):
        da_in.clear()
        return [m for m, _ in day_len.push(gui, goc, MA_DB, in_ra=da_in.append, map=False, **kw)]

    def thon_may_chu():
        phien.expire_all()
        return [(t.ten, t.to_ban_do) for t in phien.execute(select(M.Hamlet).order_by(M.Hamlet.thu_tu)).scalars()]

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
    day_len.pull_declaration(gui, goc, MA_DB, in_ra=da_in.append)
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
    assert 'khai báo địa bàn' not in day(overwrite_declare_report=True) and any('đã cập nhật' in s and 'xóa 1' in s for s in da_in)
    assert thon_may_chu() == [('Thôn A', ['5']), ('Thôn C', [])] and phien.execute(select(M.Locality)).scalar_one().ten_xa == 'Xã P'
    assert 'khai báo địa bàn' not in day() and any('địa bàn tinh_t/xa_p: không đổi' in s for s in da_in)   # lần đổi gần nhất là lượt đẩy
    # chỉ quản trị viên đọc được khai báo; mã lạ → 404
    assert may_khach.get('/api/v1/nhap/dia-ban', params={'ma': MA_DB}, headers=vao('nv@gmail.com')).status_code == 403
    assert may_khach.get('/api/v1/nhap/dia-ban', params={'ma': 'tinh_t/khong_co'}, headers=admin).status_code == 404


def test_thon_cu_giu_thu_tu_khai_qua_luot_day_va_keo_khai_bao(phien, may_khach, vao, goc, kho):
    """17/11/2026: thôn cũ của một thôn lên máy chủ rồi về lại máy quản trị vẫn đúng thứ tự khai trong thon.json (cột JSONB dạng object
    xếp lại khóa theo độ dài: 'Cũ' lên trước 'Xóm Dài Hơn'); chỉ đổi thứ tự cũng là đổi — lượt đẩy sau ghi lại, khai báo sửa trên máy chủ
    khác mỗi thứ tự thôn cũ thì lượt đẩy không đè."""
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []
    f = goc / 'data' / 'tinh_t' / 'xa_p' / 'thon.json'
    qt = '/api/v1/quan-tri-dia-ban'

    def ghi(cu):
        f.write_text(json.dumps({'thon': ['Thôn A', 'Thôn B'], 'to_ban_do': {'Thôn A': ['5', '6']}, 'thon_cu': {'Thôn B': cu}}, ensure_ascii=False),
                     encoding='utf-8')

    def day(**kw):
        da_in.clear()
        return [m for m, _ in day_len.push(gui, goc, MA_DB, in_ra=da_in.append, map=False, **kw)]

    def may_chu():
        kb = may_khach.get('/api/v1/nhap/dia-ban', params={'ma': MA_DB}, headers=admin).json()
        return list(kb['thon'][1]['thon_cu'].items())

    cu = {'Xóm Dài Hơn': ['3', '4'], 'Giữa': [], 'Cũ': ['1']}
    ghi(cu)
    assert 'khai báo địa bàn' not in day() and may_chu() == list(cu.items())
    db = phien.execute(select(M.Locality)).scalar_one()
    # tuyến thôn của app, mục Thôn / TDP của trang Quản trị, thon.json dựng cho script chạy trên máy chủ: cùng thứ tự đó
    assert list(may_khach.get(f'/api/v1/dia-ban/{db.id}/thon', headers=admin).json()[1]['thon_cu']) == list(cu)
    bang = may_khach.get(f'{qt}/thon-moi-xa', headers=admin).json()['xa'][0]['dong']
    assert bang[1]['thon_cu'] == [{'ten': k, 'to': v} for k, v in cu.items()]
    dd = bo_chay.build_locality(phien, goc.parent / 'vung_tam_thu_tu', db)
    assert list(json.loads(Path(dd['VILLAGE_PATH']).read_text(encoding='utf-8'))['thon_cu']['Thôn B']) == list(cu)

    # file chỉ đổi thứ tự thôn cũ → lượt đẩy sau cập nhật thôn đó
    dao = dict(reversed(list(cu.items())))
    ghi(dao)
    assert 'khai báo địa bàn' not in day() and any('thôn thêm 0, sửa 1' in s for s in da_in), da_in
    assert may_chu() == list(dao.items())
    assert 'khai báo địa bàn' not in day() and any('địa bàn tinh_t/xa_p: không đổi' in s for s in da_in)

    # --keo-khai-bao ghi về thon.json đúng thứ tự máy chủ đang giữ
    ghi(cu)
    day_len.pull_declaration(gui, goc, MA_DB, in_ra=da_in.append)
    assert list(json.loads(f.read_text(encoding='utf-8'))['thon_cu']['Thôn B'].items()) == list(dao.items())

    # quản trị viên xếp lại thôn cũ trên bản web → lượt đẩy thấy khác (chỉ khác thứ tự) và giữ bản của máy chủ
    dong = [{'ten': 'Thôn A', 'to_ban_do': ['5', '6'], 'thon_cu': [], 'ten_cu': []},
            {'ten': 'Thôn B', 'to_ban_do': [], 'thon_cu': [{'ten': k, 'to': v} for k, v in cu.items()], 'ten_cu': []}]
    assert may_khach.put(f'{qt}/thon', headers=admin, json={'dia_ban': MA_DB, 'dong': dong}).status_code == 200
    assert may_chu() == list(cu.items())
    assert 'khai báo địa bàn' in day() and may_chu() == list(cu.items())
    cau = next(s for s in da_in if 'khai báo địa bàn' in s)
    assert 'thôn cũ' in cau and 'tờ của thôn' not in cau and 'danh sách thôn' not in cau


def test_danh_sach_da_lam_luu_tren_ban_web_khong_bi_luot_day_ghi_de(phien, may_khach, vao, goc, kho, tmp_path):
    """17/11/2026: ô Tổng hợp thửa đã xử lý của bản web lưu được danh sách đã làm của địa bàn (PUT /dia-ban/{id}/da-lam — file Excel đã
    tải lên cây tệp, đọc bằng da_lam.doc_file); lượt day_len sau không âm thầm thay — máy chủ giữ bản của nó, --ghi-de-da-lam thì thay."""
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []

    def day(**kw):
        da_in.clear()
        return [m for m, _ in day_len.push(gui, goc, MA_DB, in_ra=da_in.append, map=False, **kw)]
    assert day() == []
    db_id = phien.execute(select(M.Locality.id)).scalar_one()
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
    assert r.status_code == 422 and 'Bieu moi.xlsx không có sheet' in r.json()['loi'] and str(kho.root) not in r.json()['loi']
    assert may_chu() == ('Bieu 1.xlsx', 2, 2)
    # lưu: thay cả danh sách, nhật ký ghi người lưu, Bước 1 / Bước 4 đọc danh sách mới
    r = may_khach.put(f'{u}/da-lam', json=than, headers=nv)
    assert r.status_code == 200 and r.json() == {'ten': 'Bieu moi.xlsx', 'sheet': 'BIEU 01', 'so_dong': 1, 'so_ma': 1, 'so_thua': 1}
    assert may_chu() == ('Bieu moi.xlsx', 1, 1) and SS.read_done(phien, db_id)[0].has_code('ef 222222')
    assert may_khach.get(f'{u}/buoc-1/ngu-canh', headers=nv).json()['da_lam'] == {'co': True, 'ten': 'Bieu moi.xlsx', 'sheet': 'BIEU 01',
                                                                                 'so_ma': 1, 'so_thua': 1}
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'da_lam', M.AuditLog.hanh_dong == 'nhap').order_by(M.AuditLog.id.desc())).scalars().first()
    assert nk.nguoi_dung_id is not None and (nk.truoc['ten'], nk.sau['ten']) == ('Bieu 1.xlsx', 'Bieu moi.xlsx')
    assert SS.done_saver(phien, db_id)[0] == 'nv@gmail.com'
    # lượt đẩy của máy quản trị (file khác): máy chủ GIỮ bản vừa lưu, báo ✗ kèm cách làm; các mục sau vẫn đẩy
    assert 'danh sách đã làm' in day() and may_chu() == ('Bieu moi.xlsx', 1, 1)
    cau = next(s for s in da_in if s.startswith('✗ danh sách đã làm'))
    assert 'nv@gmail.com' in cau and 'Bieu moi.xlsx' in cau and 'Bieu 1.xlsx' in cau and '--ghi-de-da-lam' in cau
    assert any(s.startswith('✓ sổ bàn giao') or s.startswith('✗ sổ bàn giao') for s in da_in)
    # --ghi-de-da-lam: thay bằng bản của máy quản trị; lần đổi gần nhất là lượt đẩy → lượt sau đẩy như thường
    assert 'danh sách đã làm' not in day(overwrite_already_work=True) and may_chu() == ('Bieu 1.xlsx', 2, 2)
    assert SS.done_saver(phien, db_id) is None and 'danh sách đã làm' not in day()
    # lưu trên bản web đúng file máy quản trị đang dùng: hai bản giống nhau → lượt đẩy không báo gì
    assert may_khach.put(f'{u}/tep-excel', params={'ten': 'Bieu 1.xlsx'}, headers=nv,
                         content=(goc / 'data' / 'tinh_t' / 'xa_p' / 'dau_vao' / 'excel' / 'Bieu 1.xlsx').read_bytes()).status_code == 200
    assert may_khach.put(f'{u}/da-lam', json={'tep': 'dau_vao/excel/Bieu 1.xlsx'}, headers=nv).json()['so_ma'] == 2
    assert SS.done_saver(phien, db_id)[0] == 'nv@gmail.com' and 'danh sách đã làm' not in day()
    # máy chủ chưa đặt kho tệp: 503, không 500
    kho_cu, may_khach.app.state.file_store = may_khach.app.state.file_store, None
    assert may_khach.put(f'{u}/da-lam', json=than, headers=nv).json()['ma'] == 'chua_co_kho_tep'
    may_khach.app.state.file_store = kho_cu


def test_bao_cao_ngay_sua_tren_ban_web_khong_bi_day_tep_ghi_de(phien, may_khach, vao, goc, kho):
    """17/11/2026: `day_len --tep bao_cao_ngay` không âm thầm đè file Báo cáo ngày vừa được sửa ở bản web (lần ghi gần nhất trong nhật ký
    'bao_cao_ngay' là them / sua của trang, không phải một lượt đẩy) — giữ cả bộ file bao_cao_ngay/, file khác của lượt --tep vẫn đẩy;
    --ghi-de-bao-cao-ngay thì thay."""
    from trung_tam import tep_dia_ban as TDB
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []
    assert day_len.push(gui, goc, MA_DB, in_ra=lambda *_: None, map=False) == []
    db_id = phien.execute(select(M.Locality.id)).scalar_one()
    thu_muc = goc / 'data' / 'tinh_t' / 'xa_p'
    f_bc, f_tt, f_tdp = 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'bao_cao_ngay/bao_cao_ngay.json', 'dau_vao/excel/TDP X.xlsx'

    def may(**tep):
        for d, nd in tep.items():
            (thu_muc / d).parent.mkdir(parents=True, exist_ok=True)
            (thu_muc / d).write_bytes(nd)

    def day_tep(**kw):
        da_in.clear()
        return [m for m, _ in day_len.push_file(gui, db_id, goc, MA_DB, ['bao_cao_ngay', f_tdp], in_ra=da_in.append, **kw)]

    def tren_may_chu(d):
        phien.expire_all()
        r = TDB.one_file(phien, db_id, d)
        return kho.open_file(r[1]).read_bytes() if r else None

    def web_sua(d, nd):
        """Như một lần Lưu ở tab Báo cáo ngày của bản web: file vào cây tệp + dòng nhật ký 'sua' của người sửa."""
        nguoi = phien.execute(select(M.User.id).where(M.User.email == 'nv@gmail.com')).scalar_one()
        sha = hashlib.sha256(nd).hexdigest()
        kho.receive_file(sha, [nd])
        TDB.write(phien, db_id, [(d, sha, len(nd))], nguoi)
        phien.add(M.AuditLog(nguoi_dung_id=nguoi, dia_ban_id=db_id, hanh_dong='sua', doi_tuong='bao_cao_ngay', doi_tuong_id=str(db_id)))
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
    assert day_tep(overwrite_report_day=True) == [] and (tren_may_chu(f_bc), tren_may_chu(f_tt)) == (b'ban may 3', b'{"a": 1}')
    may(**{f_bc: b'ban may 4'})
    assert day_tep() == [] and tren_may_chu(f_bc) == b'ban may 4'                    # sau khi ghi đè, mốc gần nhất lại là lượt đẩy
    # bản web sửa ra đúng nội dung máy quản trị đang có: không có gì để giữ
    web_sua(f_bc, b'ban may 4')
    assert day_tep() == []


def test_tep_goc_va_luu_tru(phien, may_khach, vao, goc, kho):
    """Phần tệp gốc của mỗi lượt đẩy (Excel đầu vào luôn; .dgn gốc, thư mục bản đồ, danh sách phân loại khi đẩy bản đồ — bỏ sao_luu/,
    raw/) và lượt --luu-tru: chỉ file máy chủ chưa có, vào cây tệp _luu_tru_may/<đường dẫn>; chạy lại không ghi thêm."""
    from trung_tam import tep_dia_ban as TDB
    admin = vao('admin@gmail.com', 'admin')
    gui = _gui(may_khach, admin)
    thu_muc = goc / 'data' / 'tinh_t' / 'xa_p'
    for d, nd in {'dau_vao/ban_do/bo_a/t1.dgn': b'dgn', 'ban_do/bo_a/1.json': b'{}', 'ban_do/bo_a/raw/1.txt': b'raw',
                  'ban_do/sao_luu/cu.json': b'cu', 'dot/phien_x/phan_loai/PHAN_LOAI_DAT.xlsx': b'pl',
                  'dot/phien_x/phan_loai/sao_luu/PHAN_LOAI_DAT_1.xlsx': b'pl cu', 'dot/phien_x/_cu_1/a.txt': b'a'}.items():
        (thu_muc / d).parent.mkdir(parents=True, exist_ok=True)
        (thu_muc / d).write_bytes(nd)
    assert day_len.push(gui, goc, MA_DB, in_ra=lambda *_: None, map=False) == []
    db_id = phien.execute(select(M.Locality.id)).scalar_one()

    def cay():
        phien.expire_all()
        return set(TDB.read(phien, db_id))
    assert {'dau_vao/excel/Bieu 1.xlsx'} <= cay() and not any(d.startswith(('ban_do/', 'dau_vao/ban_do/', 'dot/')) for d in cay())
    from trung_tam import so_sach as SS2
    dd = SS2.error()[0].paths(goc, MA_DB)
    assert day_len.push_file(gui, db_id, goc, MA_DB, day_len.original_file(dd, goc, MA_DB, True, ['phien_x', 'phien_x']), in_ra=lambda *_: None,
                           bo=day_len.ORIGINAL_SET, receive='tệp gốc', missing_im=True) == []
    goc_may_chu = cay()
    assert {'dau_vao/ban_do/bo_a/t1.dgn', 'ban_do/bo_a/1.json', 'dot/phien_x/phan_loai/PHAN_LOAI_DAT.xlsx'} <= goc_may_chu
    assert not any('/raw/' in d or '/sao_luu/' in d or '_cu_' in d for d in goc_may_chu)
    da_in = []
    assert day_len.push_storage(gui, db_id, goc, MA_DB, in_ra=da_in.append) == []
    moi = cay() - goc_may_chu
    assert {'_luu_tru_may/ban_do/bo_a/raw/1.txt', '_luu_tru_may/ban_do/sao_luu/cu.json', '_luu_tru_may/dot/phien_x/_cu_1/a.txt',
            '_luu_tru_may/dot/phien_x/phan_loai/sao_luu/PHAN_LOAI_DAT_1.xlsx'} <= moi
    assert all(d.startswith('_luu_tru_may/') for d in moi) and '_luu_tru_may/dau_vao/excel/Bieu 1.xlsx' not in moi
    da_in.clear()
    assert day_len.push_storage(gui, db_id, goc, MA_DB, in_ra=da_in.append) == [] and cay() == goc_may_chu | moi
    assert any('máy chủ đã có đủ' in s for s in da_in)


BC_A = 'BaoCao_ThuThap_OCR_thon_a_10-11-2026_08h00'
BC_B = 'BaoCao_ThuThap_OCR_thon_a_11-11-2026_09h15'
BC_GOM = 'BaoCao_ThuThap_OCR_xa_p_12-11-2026_10h00'


def _bao_cao_va_moc(goc):
    """Thêm vào "máy quản trị" những thứ trang Tiến độ trên máy đọc mà lượt đẩy trước 17/11/2026 không mang: hai báo cáo Bước 5 đã xuất
    của phiên (một có file kiểm với đường dẫn của máy, một không — giờ theo tên file), bản kiểm công thức (không phải báo cáo), một
    báo cáo gom cả xã, một mốc chụp hàng ngày. → thư mục địa bàn."""
    db = goc / 'data' / 'tinh_t' / 'xa_p'
    dot = db / 'dot' / PHIEN_MAY
    for thu_muc in (dot / 'bao_cao', dot / 'log', db / 'bao_cao_ocr' / 'log', db / 'tien_do'):
        thu_muc.mkdir(parents=True)
    (dot / 'bao_cao' / f'{BC_A}.xlsx').write_bytes(b'bao cao A')
    (dot / 'bao_cao' / f'{BC_A}_recalc_check.xlsx').write_bytes(b'ban kiem cong thuc')
    (dot / 'bao_cao' / f'{BC_B}.xlsx').write_bytes(b'bao cao B')
    (dot / 'log' / f'{BC_A}_kiem.json').write_text(json.dumps({
        'thoi_gian': '2026-11-10T08:00:30', 'dong': 2, 'bao_cao': r'C:\Users\gia\data\dot\ocr_thon_a\bao_cao\a.xlsx', 'mau': r'C:\mau\mau.xlsx',
        'ra_soat': r'C:\Users\gia\data\dot\ocr_thon_a\ra_soat.xlsx', 'kiem_cong_thuc': {'dat': True, 'engine': r'C:\LibreOffice\soffice.exe', 'loi': []},
        'ho_so': {'HS1': {'phien': PHIEN_MAY, 'thon': 'Thôn A', 'dong': 2, 'dau': 'bbbb'}},
        'thong_bao': {'tep': 'tb.docx', 'tep_id': 1, 'cap': [{'nam': 2026, 'so': 7, 'ma': 'HS1'}]},
        'xuat_ho_so': {'cach': 'chung', 'thu_muc': r'C:\Users\gia\ho_so', 'tep_id': 1}}), encoding='utf-8')
    (db / 'bao_cao_ocr' / f'{BC_GOM}.xlsx').write_bytes(b'bao cao gom')
    (db / 'bao_cao_ocr' / 'log' / f'{BC_GOM}_kiem.json').write_text(json.dumps({
        'thoi_gian': '2026-11-12T10:00:05', 'dong': 2, 'phien': [PHIEN_MAY], 'ra_soat': [r'C:\Users\gia\data\dot\ocr_thon_a\ra_soat.xlsx']}), encoding='utf-8')
    (db / 'tien_do' / 'moc_2026-11-10.json').write_text(json.dumps({'luc': '2026-11-10T17:00:00', 'tong': {'da_kiem': 1, 'da_ocr': 1}, 'thon': {}}),
                                                         encoding='utf-8')
    return db


def test_day_bao_cao_da_xuat_va_moc_de_tien_do_ban_web_du_so(phien, may_khach, vao, goc, kho):
    """17/11/2026: trang Tiến độ của bản web thiếu số vì lượt đẩy không mang báo cáo Bước 5 đã xuất trên máy và mốc chụp hàng ngày. Đẩy
    phiên → báo cáo của phiên; mọi lượt → báo cáo gom + mốc. Báo cáo đẩy lên dùng được như báo cáo máy chủ tự xuất (liệt kê, tải, đánh
    dấu bàn giao), chạy lại không tạo trùng, không đụng báo cáo máy chủ tự xuất; mốc chỉ thêm ngày máy chủ chưa có."""
    admin = vao('admin@gmail.com', 'admin')
    db_may = _bao_cao_va_moc(goc)
    da_in = []
    assert day_len.push(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], in_ra=da_in.append) == [], da_in
    assert any(f'phiên {PHIEN_MAY} — báo cáo Bước 5: 2 báo cáo đã xuất trên máy này — thêm 2' in s for s in da_in)
    assert any('báo cáo gom cả xã: 1 báo cáo đã xuất trên máy này — thêm 1' in s for s in da_in)
    assert any('mốc chụp trang Tiến độ: 1 ngày trên máy này — thêm 1, máy chủ đã có 0' in s for s in da_in)
    db = phien.execute(select(M.Locality)).scalar_one()
    po = phien.execute(select(M.OcrSession)).scalar_one()
    bc = {b.ten: b for b in phien.execute(select(M.Report)).scalars()}
    assert set(bc) == {f'{BC_A}.xlsx', f'{BC_B}.xlsx', f'{BC_GOM}.xlsx'}                         # _recalc_check không phải báo cáo
    a, b, gom = bc[f'{BC_A}.xlsx'], bc[f'{BC_B}.xlsx'], bc[f'{BC_GOM}.xlsx']
    assert (a.duong_dan, a.phien_ocr_id, a.cac_phien, a.viec_id) == (f'dot/{PHIEN_MAY}/bao_cao/{BC_A}.xlsx', po.id, [], None)
    assert (gom.duong_dan, gom.phien_ocr_id, gom.cac_phien) == (f'bao_cao_ocr/{BC_GOM}.xlsx', None, [PHIEN_MAY])
    # giờ xuất = giờ trên máy quản trị (giờ Việt Nam): file kiểm > giờ trong tên file
    gio = {t: x.tao_luc.astimezone(SS.VN_TIME).strftime('%d/%m/%Y %H:%M:%S') for t, x in ((1, a), (2, b), (3, gom))}
    assert gio == {1: '10/11/2026 08:00:30', 2: '11/11/2026 09:15:00', 3: '12/11/2026 10:00:05'}
    # file kiểm: đường dẫn của máy chỉ còn tên, không mang tep_id (file Thông báo / hồ sơ xuất kèm không đẩy lên)
    assert (a.kiem['bao_cao'], a.kiem['mau'], a.kiem['ra_soat'], a.kiem['kiem_cong_thuc']) == \
        ('a.xlsx', 'mau.xlsx', 'ra_soat.xlsx', {'dat': True, 'engine': 'soffice.exe', 'loi': []})
    assert a.kiem['thong_bao'] == {'tep': 'tb.docx', 'cap': [{'nam': 2026, 'so': 7, 'ma': 'HS1'}]} and a.kiem['xuat_ho_so'] == {'cach': 'chung'}
    assert gom.kiem['ra_soat'] == [f'{PHIEN_MAY}/ra_soat.xlsx'] and b.kiem == {} and a.tham_so == {'nguon': 'may_quan_tri'}
    assert phien.execute(select(M.ProgressMilestone.ngay, M.ProgressMilestone.du_lieu)).all() == \
        [(date(2026, 11, 10), {'luc': '2026-11-10T17:00:00', 'tong': {'da_kiem': 1, 'da_ocr': 1}, 'thon': {}})]

    # trang Tiến độ của bản web: đủ báo cáo (2 của thôn + 1 gom), hồ sơ quét không còn 0 dù không đẩy --ho-so-quet, có mốc
    td = may_khach.get(f'/api/v1/dia-ban/{db.id}/tien-do', headers=admin).json()
    o = {x['nhan']: x['gia_tri'] for x in td['o_so']}
    assert (o['Báo cáo Bước 5'], o['Hồ sơ quét'], o['Đã OCR']) == ('3', '1', '1')
    assert td['thon']['bang'][0]['bao_cao_gan_nhat'] == '11/11/2026 09:15' and td['bao_cao_gom'] == [{'file': f'{BC_GOM}.xlsx', 'luc': '12/11/2026 10:00'}]
    assert {p['ma']: p['bao_cao'] for p in td['phien']} == {PHIEN_MAY: '2 lần, gần nhất 11/11/2026 09:15'}
    tg = may_khach.get(f'/api/v1/dia-ban/{db.id}/tien-do/theo-thoi-gian', headers=admin).json()
    assert tg['so_moc'] == 1 and '10/11/2026' in tg['cau_mot_moc']
    assert [(s['loai'], s['cong_don_cuoi']) for s in tg['su_kien']] == [('bao_cao', 3)]
    # hộp Báo cáo Bước 5: liệt kê, tải, đánh dấu bàn giao (báo cáo có "ho_so" trong file kiểm) như báo cáo máy chủ tự xuất
    ds = may_khach.get(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=admin).json()
    assert [(x['ten'], x['so_dong'], x['so_ho_so'], x['dat_kiem_cong_thuc'], x['thong_bao'], x['ho_so_kem']) for x in ds] == \
        [(f'{BC_B}.xlsx', None, 0, None, None, None), (f'{BC_A}.xlsx', 2, 1, True, None, None)]
    assert [x['ten'] for x in may_khach.get(f'/api/v1/dia-ban/{db.id}/bao-cao-gom', headers=admin).json()['bao_cao']] == [f'{BC_GOM}.xlsx']
    assert may_khach.get(f'/api/v1/bao-cao/{a.id}/tai', headers=admin).content == b'bao cao A'
    assert may_khach.get(f'/api/v1/bao-cao/{a.id}/thong-bao', headers=admin).status_code == 404
    assert may_khach.post(f'/api/v1/bao-cao/{b.id}/ban-giao', headers=admin, json={}).status_code == 422       # file kiểm thiếu "ho_so"
    g = may_khach.post(f'/api/v1/bao-cao/{a.id}/ban-giao', headers=admin, json={'ngay': '2026-11-15'})
    assert g.status_code == 200 and g.json()['so_ho_so'] == 1 and g.json()['bao_cao'] == a.duong_dan
    assert bo_chay.notice_number(phien, db.id) == [{'nam': 2026, 'so': 7, 'ma': 'HS1'}]            # số thông báo máy đã cấp: máy chủ cấp tiếp

    # đẩy lại: không tạo trùng; mốc: ngày máy chủ đã có giữ bản máy chủ, chỉ thêm ngày mới; báo cáo xuất lại cùng tên → cập nhật
    (db_may / 'tien_do' / 'moc_2026-11-10.json').write_text(json.dumps({'luc': 'x', 'tong': {'da_kiem': 99}}), encoding='utf-8')
    (db_may / 'tien_do' / 'moc_2026-11-11.json').write_text(json.dumps({'luc': 'y', 'tong': {'da_kiem': 2}}), encoding='utf-8')
    (db_may / 'tien_do' / 'moc_hong.json').write_text('{}', encoding='utf-8')
    (db_may / 'dot' / PHIEN_MAY / 'bao_cao' / f'{BC_B}.xlsx').write_bytes(b'bao cao B xuat lai')
    # … và một báo cáo MÁY CHỦ TỰ XUẤT trùng tên một báo cáo mới của máy: giữ bản máy chủ
    ten_trung = 'BaoCao_ThuThap_OCR_thon_a_13-11-2026_07h00.xlsx'
    (db_may / 'dot' / PHIEN_MAY / 'bao_cao' / ten_trung).write_bytes(b'ban cua may')
    phien.add(M.Report(dia_ban_id=db.id, phien_ocr_id=po.id, ten=ten_trung, duong_dan=f'dot/{PHIEN_MAY}/bao_cao/{ten_trung}', tep_id=a.tep_id,
                       tham_so={'bang': 'ra_soat.xlsx'}, kiem={'dong': 5}))
    phien.commit()
    da_in.clear()
    assert day_len.push(_gui(may_khach, admin), goc, MA_DB, [PHIEN_MAY], overwrite=True, in_ra=da_in.append) == [], da_in
    assert any('báo cáo Bước 5: 3 báo cáo đã xuất trên máy này — thêm 0, cập nhật 1, không đổi 1' in s for s in da_in)
    assert any(s.startswith(f'• phiên {PHIEN_MAY} — báo cáo Bước 5: dot/{PHIEN_MAY}/bao_cao/{ten_trung} trùng tên') for s in da_in)
    assert any('báo cáo gom cả xã: 1 báo cáo đã xuất trên máy này — thêm 0, cập nhật 0, không đổi 1' in s for s in da_in)
    assert any('mốc chụp trang Tiến độ: 2 ngày trên máy này — thêm 1, máy chủ đã có 1' in s for s in da_in)
    phien.expire_all()
    assert phien.execute(select(func.count()).select_from(M.Report)).scalar() == 4
    trung = phien.execute(select(M.Report).where(M.Report.ten == ten_trung)).scalar_one()
    assert (trung.tep_id, trung.kiem, trung.tham_so) == (a.tep_id, {'dong': 5}, {'bang': 'ra_soat.xlsx'})
    assert may_khach.get(f'/api/v1/bao-cao/{b.id}/tai', headers=admin).content == b'bao cao B xuat lai'
    assert {n.isoformat(): d['tong']['da_kiem'] for n, d in phien.execute(select(M.ProgressMilestone.ngay, M.ProgressMilestone.du_lieu))} == \
        {'2026-11-10': 1, '2026-11-11': 2}
    nk = phien.execute(select(M.AuditLog.doi_tuong).where(M.AuditLog.hanh_dong == 'day_len', M.AuditLog.doi_tuong.in_(['bao_cao', 'tien_do_moc']))).all()
    assert sorted(x[0] for x in nk) == ['bao_cao', 'bao_cao', 'bao_cao', 'tien_do_moc', 'tien_do_moc']
    # không đẩy phiên nào: báo cáo gom + mốc vẫn đi, báo cáo của phiên thì không
    da_in.clear()
    day_len.push(_gui(may_khach, admin), goc, MA_DB, overwrite=True, in_ra=da_in.append)
    assert any('báo cáo gom cả xã' in s for s in da_in) and any('mốc chụp trang Tiến độ' in s for s in da_in)
    assert not any('báo cáo Bước 5' in s for s in da_in)


def test_tuyen_nhan_bao_cao_va_moc_tu_choi_du_lieu_sai(phien, may_khach, vao, kho):
    admin, nv = vao('admin@gmail.com', 'admin'), vao('nv@gmail.com')
    db = M.Locality(ma=MA_DB, ten_tinh='T', ten_xa='P')
    phien.add(db)
    phien.commit()
    url_bc, url_moc = f'/api/v1/nhap/dia-ban/{db.id}/bao-cao', f'/api/v1/nhap/dia-ban/{db.id}/tien-do-moc'
    noi_dung = b'bao cao'
    sha = hashlib.sha256(noi_dung).hexdigest()
    muc = {'phien': '', 'ten': 'a.xlsx', 'sha256': sha, 'luc': '2026-11-10T08:00:00'}
    for url, than in ((url_bc, {'bao_cao': []}), (url_moc, {'moc': {}})):
        assert may_khach.put(url, json=than, headers=nv).status_code == 403 and may_khach.put(url, json=than).status_code == 401
        assert may_khach.put(url.replace(f'/{db.id}/', '/999999/'), json=than, headers=admin).status_code == 404
    r = may_khach.put(url_bc, json={'bao_cao': [muc]}, headers=admin)
    assert r.status_code == 409 and r.json()['ma'] == 'thieu_tep' and r.json()['thieu'] == [sha]              # tệp chưa tải lên
    assert may_khach.put(f'/api/v1/nhap/tep/{sha}', content=noi_dung, headers=admin).status_code == 200
    for sua in ({'phien': 'ocr_chua_day'}, {'luc': 'hom qua'}, {'ten': 'a/b.xlsx'}, {'ten': 'a.pdf'}):
        r = may_khach.put(url_bc, json={'bao_cao': [{**muc, **sua}]}, headers=admin)
        assert r.status_code == 422, sua
    assert phien.execute(select(func.count()).select_from(M.Report)).scalar() == 0
    assert may_khach.put(url_bc, json={'bao_cao': [muc]}, headers=admin).json() == {'them': 1, 'sua': 0, 'khong_doi': 0, 'giu_may_chu': []}
    assert may_khach.put(url_bc, json={'bao_cao': [muc]}, headers=admin).json() == {'them': 0, 'sua': 0, 'khong_doi': 1, 'giu_may_chu': []}
    assert may_khach.put(url_bc, json={'bao_cao': []}, headers=admin).json() == {'them': 0, 'sua': 0, 'khong_doi': 0, 'giu_may_chu': []}
    for moc in ({'10-11-2026': {'tong': {}}}, {'2026-11-10': {'luc': 'x'}}, {'2026-11-10': {'tong': 3}}):
        assert may_khach.put(url_moc, json={'moc': moc}, headers=admin).status_code == 422, moc
    assert may_khach.put(url_moc, json={'moc': {}}, headers=admin).json() == {'them': 0, 'giu': 0}
    assert phien.execute(select(func.count()).select_from(M.ProgressMilestone)).scalar() == 0


def test_chi_quan_tri_vien_day_duoc(phien, may_khach, vao, goc, kho):
    nv = vao('nv@gmail.com')
    hong = day_len.push(_gui(may_khach, nv), goc, MA_DB, [PHIEN_MAY], in_ra=lambda s: None)
    assert [m for m, _ in hong] == ['địa bàn'] and phien.execute(select(func.count()).select_from(M.Locality)).scalar() == 0
    for method, duong, than in (('PUT', '/api/v1/nhap/dia-ban/1/da-lam', {'ten': 'x', 'sheet': 'y', 'dong': []}), ('POST', '/api/v1/nhap/tep/thieu', {'sha256': []}),
                                ('PUT', '/api/v1/nhap/tep/' + '0' * 64, None), ('PUT', '/api/v1/nhap/phien-ocr/1/ho-so', {'ho_so': [{'ma': 'a', 'ket_qua': {}}]})):
        assert may_khach.request(method, duong, json=than, headers=nv).status_code == 403, duong
        assert may_khach.request(method, duong, json=than).status_code == 401, duong


def test_tep_sai_bam_thieu_tep_du_lieu_sai(phien, may_khach, vao, kho):
    admin = vao('admin@gmail.com', 'admin')
    db = M.Locality(ma=MA_DB, ten_tinh='T', ten_xa='P')
    phien.add(db)
    phien.commit()
    noi_dung = b'%PDF-gia'
    dung = hashlib.sha256(noi_dung).hexdigest()
    assert may_khach.put('/api/v1/nhap/tep/' + '0' * 64, content=noi_dung, headers=admin).json()['ma'] == 'sai_sha256'
    assert not kho.has_file('0' * 64) and not [p for p in kho.root.rglob('*.tam')]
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
    assert phien.execute(select(func.count()).select_from(M.Dossier)).scalar() == 0                                  # thiếu tệp: không ghi gì
    r = may_khach.put(f'/api/v1/nhap/phien-ocr/{po["id"]}/ho-so', headers=admin,
                      json={'ho_so': [{'ma': 'HS1', 'ket_qua': {'ma_ho_so': 'HS1'}, 'tep': [{'ten': 'a.pdf', 'sha256': dung, 'so_trang': 3}]}]})
    assert r.json() == {'them': 1, 'sua': 0, 'khong_doi': 0}
    assert phien.execute(select(M.DossierFile.so_trang)).scalar_one() == 3 and phien.execute(select(M.FileRecord.co)).scalar_one() == 8
    # bảng: tên sai dạng, trạng thái lạ; sổ theo dõi: sheet lạ; địa bàn / phiên không có
    for ten, than, ma in (('bang.xlsx', {'dong': []}, 422), ('ra_soat.xlsx', {'dong': [{'_id': 'A#1', '_ma_ho_so': 'A', '_trang_thai': 'Xong'}]}, 422)):
        assert may_khach.put(f'/api/v1/nhap/phien-ocr/{po["id"]}/bang/{ten}', json=than, headers=admin).status_code == ma, ten
    assert may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/so-theo-doi', json={'theo_tab': {'Sheet lạ': []}}, headers=admin).status_code == 422
    assert may_khach.put('/api/v1/nhap/dia-ban/999999/ban-giao', json={'dong': []}, headers=admin).status_code == 404
    assert may_khach.put('/api/v1/nhap/phien-ocr/999999/bang/ra_soat.xlsx', json={'dong': []}, headers=admin).status_code == 404
    kho_cu, may_khach.app.state.file_store = may_khach.app.state.file_store, None
    assert may_khach.post('/api/v1/nhap/tep/thieu', json={'sha256': []}, headers=admin).status_code == 503
    may_khach.app.state.file_store = kho_cu


def test_lenh_day_len(monkeypatch, may_khach, vao, goc, kho, capsys):
    admin = vao('admin@gmail.com', 'admin')
    monkeypatch.setattr(day_len, 'create_send', lambda may_chu, chuoi: _gui(may_khach, admin) if chuoi == 'phien-thu' else None)
    monkeypatch.setenv(day_len.SESSION_BOUNDARY, 'phien-thu')
    assert day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu/', '--goc', str(goc), '--moi-phien']) == 0
    ra = capsys.readouterr().out
    assert 'Xong: đã đẩy hết.' in ra and f'phiên {PHIEN_MAY} — bảng ra_soat.xlsx: 2 dòng' in ra and 'sổ theo dõi: 2 dòng sheet THEO DÕI' in ra
    assert day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu', '--goc', str(goc), '--phien', PHIEN_MAY]) == 1    # đẩy lại không --ghi-de
    assert 'mục không đẩy được' in capsys.readouterr().out
    monkeypatch.delenv(day_len.SESSION_BOUNDARY)
    monkeypatch.setattr(day_len, 'app_session', lambda may_chu: None)
    with pytest.raises(SystemExit, match='Chưa có phiên đăng nhập'):
        day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu', '--goc', str(goc)])


def test_keo_ra_soat_ve_may_quan_tri(phien, may_khach, vao, goc, kho, monkeypatch, capsys):
    """18/11/2026: bảng rà soát sửa trên bản web (Loại bỏ, sửa ô, thêm dòng) → day_len --keo-ra-soat ghi về file bảng của máy này (bảng
    chính tên theo đơn vị vẫn ghi đúng file đó), bản cũ chép sang sao_luu/; file đang mở trong Excel / phiên máy chủ không có thì báo."""
    _, review = RS.error()
    admin = vao('admin@gmail.com', 'admin')
    gui, da_in = _gui(may_khach, admin), []
    assert day_len.push(gui, goc, MA_DB, [PHIEN_MAY], in_ra=da_in.append) == [], da_in
    thu_muc = goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_MAY
    tep = thu_muc / 'Rà soát Thôn A.xlsx'
    (thu_muc / 'ra_soat.xlsx').rename(tep)                                   # bảng chính tên theo đơn vị
    po = phien.execute(select(M.OcrSession)).scalar_one()
    dong = {x['_id']: x for x in may_khach.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=admin).json()['dong']}

    def luu(d, **than):
        r = may_khach.patch(f'/api/v1/ra-soat-dong/{d["id"]}', headers=admin,
                            json={'phien_ban': d['phien_ban'], 'form': {}, 'trang_thai': d['_trang_thai'], 'ghi_chu': '', **than})
        assert r.status_code == 200, r.text
    luu(dong['HS1#1'], trang_thai='Loại bỏ', ghi_chu='trùng hồ sơ')
    luu(dong['HS1#2'], trang_thai='Đã kiểm', form={'H': 'Trần Thị Giả Sửa'})
    r = may_khach.post(f'/api/v1/ra-soat-dong/{dong["HS1#2"]["id"]}/chep', headers=admin,
                       json={'phien_ban': dong['HS1#2']['phien_ban'] + 1, 'form': {'H': 'Lê Văn Thêm'}, 'trang_thai': 'Chưa kiểm', 'ghi_chu': ''})
    assert r.status_code in (200, 201), r.text

    # file đang mở trong Excel: không ghi, không chép bản cũ
    (thu_muc / f'~${tep.name}').write_bytes(b'')
    da_in.clear()
    hong = day_len.pull_review(gui, goc, MA_DB, [PHIEN_MAY, 'ocr_khong_co'], in_ra=da_in.append)
    assert [m for m, _ in hong] == [f'phiên {PHIEN_MAY} — bảng ra_soat.xlsx', 'phiên ocr_khong_co'], hong
    assert 'đang mở trong Excel' in hong[0][1] and 'máy chủ chưa có phiên này' in hong[1][1]
    assert not (thu_muc / 'sao_luu').exists() and len(review.read_review(tep, full=True)) == 2
    (thu_muc / f'~${tep.name}').unlink()

    da_in.clear()
    assert day_len.pull_review(gui, goc, MA_DB, [PHIEN_MAY], in_ra=da_in.append) == [], da_in
    moi = {d['_id']: d for d in review.read_review(tep, full=True)}
    assert sorted(moi) == ['HS1#1', 'HS1#2', 'HS1#tay1'] and [p.name for p in thu_muc.glob('*.xlsx')] == [tep.name]
    assert (moi['HS1#1']['_trang_thai'], moi['HS1#1']['_ghi_chu_kiem']) == ('Loại bỏ', 'trùng hồ sơ')
    may_chu = {x['_id']: x for x in may_khach.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=admin).json()['dong']}
    assert {k: (d['_trang_thai'], d['H']) for k, d in moi.items()} == {k: (d['_trang_thai'], d['H']) for k, d in may_chu.items()}
    assert 'Lê Văn Thêm' in {d['H'] for d in moi.values()}
    assert moi['HS1#1']['D'] == date(2003, 10, 6) and moi['HS1#1']['AA'] == 86.3
    cu = list((thu_muc / 'sao_luu').glob('truoc_keo_may_chu_*/' + tep.name))
    assert len(cu) == 1 and {d['_trang_thai'] for d in review.read_review(cu[0], full=True)} == {'Chưa kiểm'}
    assert any('3 dòng' in s and 'Loại bỏ 1' in s and 'máy này trước đó Chưa kiểm 2' in s for s in da_in), da_in
    # đẩy lại sau khi kéo: bảng máy chủ đã có → vẫn từ chối như cũ (không đè), số dòng máy chủ không đổi
    assert phien.execute(select(func.count()).select_from(M.ReviewRow)).scalar() == 3

    # lệnh: --keo-ra-soat chỉ kéo, cần phiên
    monkeypatch.setattr(day_len, 'create_send', lambda may_chu, chuoi: gui)
    monkeypatch.setenv(day_len.SESSION_BOUNDARY, 'phien-thu')
    assert day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu', '--goc', str(goc), '--keo-ra-soat', '--moi-phien']) == 0
    assert 'Xong: đã kéo hết.' in capsys.readouterr().out
    with pytest.raises(SystemExit, match='--keo-ra-soat cần'):
        day_len.main([MA_DB, '--may-chu', 'http://may-chu.thu', '--goc', str(goc), '--keo-ra-soat'])
    # tuyến đọc chỉ quản trị viên; bảng không có → 404
    nguoi = vao('nv@gmail.com')
    assert may_khach.get(f'/api/v1/nhap/phien-ocr/{po.id}/bang/ra_soat.xlsx', headers=nguoi).status_code == 403
    assert may_khach.get(f'/api/v1/nhap/phien-ocr/{po.id}/bang/ra_soat_moi_x.xlsx', headers=admin).status_code == 404
