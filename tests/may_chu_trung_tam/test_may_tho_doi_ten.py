"""Máy thợ — Đổi tên theo mã GCN trên thư mục nằm ở máy thợ (người dùng chốt 15/11/2026): máy thợ báo thư mục, app xếp việc đọc mã nhắm
đúng máy đó (máy khác / máy làm việc của máy chủ không nhận), kế hoạch + ảnh cắt dòng mã lên máy chủ, việc đổi tên mang sửa của người
dùng xuống máy thợ; thư mục ngoài thư mục gốc bị từ chối."""

import base64
import hashlib
import json

import pytest
from sqlalchemy import select

from trung_tam import tho, tho_doi_ten
from trung_tam import mo_hinh as M
from trung_tam import viec as V

from .test_day_len import kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import tho_khach  # noqa: F401


@pytest.fixture
def thu_muc(tmp_path, monkeypatch):
    goc = tmp_path / 'Ho so quet'
    (goc / 'Lo 1').mkdir(parents=True)
    (goc / 'Lo 1' / '061.pdf').write_bytes(b'%PDF')
    (goc / '_trung').mkdir()
    monkeypatch.setattr(tho, 'RENAME_FOLDER', tho.rename_roots([goc]))
    return goc


def test_doc_va_doi_ten_tren_may_tho(phien, may_khach, vao, kho, tho_khach, thu_muc, tmp_path):
    admin, kh, tb_id = tho_khach
    db = M.Locality(ma='t/x', ten_tinh='T', ten_xa='X')
    phien.add(db)
    phien.commit()
    mc = tho.Server(kh)
    tho.report_info(mc, ['doi_ten_doc', 'doi_ten_doi'])
    ds = may_khach.get('/api/v1/may-tho/doi-ten', headers=vao('nv@gmail.com', quyen={db.id: 'sua'})).json()
    assert ds[0]['id'] == tb_id and ds[0]['thu_muc'] == [{'goc': 'Ho so quet', 'so_pdf': 0, 'con': [{'ten': 'Lo 1', 'so_pdf': 1}]}]
    nv = vao('nv@gmail.com')
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doc', json={'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': '../x'}, headers=nv)
    assert r.status_code == 422
    # Đối chiếu bằng model OCR (gọi 9router): chỉ quản trị viên, trên máy thợ của chính họ
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doc', headers=nv, json={'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1', 'llm': True})
    assert (r.status_code, r.json()['ma']) == (403, 'chi_quan_tri_llm')
    admin2 = vao('admin2@gmail.com', 'admin')
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doc', headers=admin2, json={'may_tho': tb_id, 'goc': 'Ho so quet', 'llm': True})
    assert (r.status_code, r.json()['truong']) == (422, 'llm')
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doc', headers=admin,
                       json={'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1', 'llm': True, 'song_song': 4, 'doc_lai': True})
    assert r.status_code == 201, r.text
    assert (r.json()['tham_so']['song_song'], r.json()['tham_so']['doc_lai']) == (4, True)      # Số luồng đọc song song, Đọc lại từ đầu
    assert may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doi', json={'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1'},
                          headers=nv).status_code == 409                                     # đang đọc thì chưa đổi
    # máy làm việc của máy chủ (không thiết bị) và máy khác không nhận việc nhắm máy này
    assert V.receive(phien, None, ['doi_ten_doc']) is None
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['doi_ten_doc']}).json()['viec']
    anh = b'\xff\xd8anh-ma\xff\xd9'
    lenh_da_chay = []

    def chay(lenh, goc, ma_db, giu, moi_dong):
        lenh_da_chay.append(lenh)
        moi_dong('   • [1/1] 061.pdf\n')
        ra = lenh[lenh.index('--ra') + 1]
        with open(ra, 'w', encoding='utf-8') as f:
            json.dump({'ke_hoach': [{'ten': '061.pdf', 'khoa': '061.pdf', 'ma': 'CI 540241', 'tinh_trang': 'chac', 'doi': True,
                                     'anh': base64.b64encode(anh).decode()}], 'nhat_ky': 'nhat_ky_doc_ma.xlsx', 'llm_hong': 0}, f)
        return 0, f'đọc {lenh[lenh.index("--thu-muc") + 1]}'
    assert tho.run_one_job(mc, v, tho.CountStore(tmp_path / 'dem'), pause_extend_lease=3600,
                            work=lambda *a, **kw: tho.run_rename(*a, **kw, run=chay)) == 'xong'
    assert lenh_da_chay[0][:3] == ['-m', 'trung_tam.tho_doi_ten', 'doc'] and '--llm' in lenh_da_chay[0] and '--doc-lai' in lenh_da_chay[0]
    assert lenh_da_chay[0][lenh_da_chay[0].index('--song-song') + 1] == '4'
    assert lenh_da_chay[0][lenh_da_chay[0].index('--thu-muc') + 1] == str(thu_muc / 'Lo 1')
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=nv).json()
    sha = hashlib.sha256(anh).hexdigest()
    assert v['ket_qua']['ke_hoach'][0]['anh'] == sha and v['ket_qua']['thu_muc'] == 'Ho so quet/Lo 1'
    assert str(thu_muc) not in v['ket_qua']['nhat_ky_chay']
    assert may_khach.get(f'/api/v1/viec/{v["id"]}/anh/{sha}', headers=nv).content == anh
    assert may_khach.get(f'/api/v1/viec/{v["id"]}/anh/{"0" * 64}', headers=nv).status_code == 404
    # kế hoạch của máy thợ bản cũ (dòng không mang khóa BASE_FIELDS của lõi): máy chủ không tính lại được → 409, trang báo cập nhật máy thợ
    r = may_khach.post(f'/api/v1/viec/{v["id"]}/doi-ten/ke-hoach', json={}, headers=nv)
    assert (r.status_code, r.json()['ma']) == (409, 'may_tho_cu')
    # đổi tên mang sửa của người dùng
    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doi', headers=nv, json={
        'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1', 'sua': {'061.pdf': {'ma': 'CI 540242', 'doi': True, 'la': 1}}})
    assert r.status_code == 201 and r.json()['tham_so']['sua'] == {'061.pdf': {'ma': 'CI 540242', 'doi': True}}
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['doi_ten_doi']}).json()['viec']

    def chay_doi(lenh, goc, ma_db, giu, moi_dong):
        sua = json.loads(open(lenh[lenh.index('--sua') + 1], encoding='utf-8').read())
        assert sua == {'061.pdf': {'ma': 'CI 540242', 'doi': True}}
        with open(lenh[lenh.index('--ra') + 1], 'w', encoding='utf-8') as f:     # việc đổi tên trả kèm kế hoạch SAU khi đổi (bảng tự nạp lại)
            json.dump({'ket_qua': [['061.pdf', 'CI540242.pdf', '']], 'nhat_ky': 'nhat_ky_doi_ten.xlsx', 'canh_bao': '',
                       'thanh_cong': 'Đã đổi tên 1 file.', 'loi': [], 'trung_da_co': [],
                       'ke_hoach': [_dong('CI540242.pdf', 'CI 540242', anh=base64.b64encode(anh).decode())]}, f)
        return 0, 'xong'
    assert tho.run_one_job(mc, v, tho.CountStore(tmp_path / 'dem'), pause_extend_lease=3600,
                            work=lambda *a, **kw: tho.run_rename(*a, **kw, run=chay_doi)) == 'xong'
    kq = phien.execute(select(M.Job.ket_qua).where(M.Job.id == v['id'])).scalar_one()
    assert kq['ket_qua'] == [['061.pdf', 'CI540242.pdf', '']] and kq['thanh_cong'] == 'Đã đổi tên 1 file.'
    assert kq['ke_hoach'][0]['anh'] == sha                                       # ảnh của kế hoạch sau khi đổi cũng thành sha256 trong kho tệp
    assert may_khach.get(f'/api/v1/viec/{v["id"]}/anh/{sha}', headers=nv).content == anh
    r = may_khach.post(f'/api/v1/viec/{v["id"]}/doi-ten/ke-hoach', json={}, headers=nv).json()
    assert [(d['ten'], d['khoa_tt'], d['anh']) for d in r['bang']] == [('CI540242.pdf', 'da_dung', sha)] and r['se_doi'] == 0


def _dong(ten, ma, **them):
    """Một dòng kế hoạch như máy thợ gửi lên: đủ các khóa NEN của scripts/doi_ten_gcn.py (ke_hoach) — máy chủ tính lại từ đó."""
    return {'ten': ten, 'khoa': ten, 'tach': False, 'cac_trang': [], 'anh': '', 'may_doc': f'RapidOCR: {ma}' if ma else '', 'ma_may': ma,
            'da_doc': True, 'da_tach': '', 'kiem': False, 'ghi_chu_may': '', **them}


def test_ke_hoach_tinh_lai_o_may_chu_bang_loi_bat_trung_ten_moi(phien, may_khach, vao):
    """Trang trên bản web không tự tính tên mới: gửi ô đã sửa, máy chủ tính lại bằng lõi scripts/doi_ten_gcn.py từ các dòng kế hoạch máy
    thợ đã trả (thư mục nằm ở máy thợ) — trùng tên mới, mã gõ sai dạng, file trùng mã chuyển vào _trung như trang trên máy."""
    db, db2 = M.Locality(ma='t/k', ten_tinh='T', ten_xa='K'), M.Locality(ma='t/l', ten_tinh='T', ten_xa='L')
    phien.add_all([db, db2])
    phien.commit()
    nv = vao('xem@gmail.com', quyen={db.id: 'xem'})
    nd = phien.query(M.User).filter_by(email='xem@gmail.com').one()
    ts = {'may_tho': 1, 'goc': 'Ho so quet', 'thu_muc': ''}
    sha = 'a' * 64
    v = V.create(phien, nd.id, db.id, 'doi_ten_doc', ts)
    v.trang_thai = 'xong'
    v.ket_qua = {'trung_da_co': ['ci540231 (2).pdf'], 'ke_hoach': [
        _dong('1.pdf', 'CI 540230', anh=sha), _dong('2.pdf', 'CI 540231'), _dong('3.pdf', 'CI 540231', kiem=True, ghi_chu_may='Chỉ một phiếu'),
        _dong('4.pdf', '', da_doc=False), _dong('CI540233.pdf', 'CI 540233')]}
    cho = V.create(phien, nd.id, db.id, 'doi_ten_doi', ts, None, 'khac')
    v2 = V.create(phien, nd.id, db2.id, 'doi_ten_doc', ts)
    v2.trang_thai, v2.ket_qua = 'xong', {'ke_hoach': []}
    phien.commit()
    goi = lambda than, id_=v.id: may_khach.post(f'/api/v1/viec/{id_}/doi-ten/ke-hoach', json=than, headers=nv)

    r = goi({})
    assert r.status_code == 200, r.text
    kh = r.json()
    assert [(d['ten'], d['khoa_tt'], d['tinh_trang'], d['doi'], d['doi_duoc'], d['ten_moi']) for d in kh['bang']] == [
        ('1.pdf', 'chac', 'Chắc', True, True, 'CI540230.pdf'),
        ('2.pdf', 'trung', 'Trùng tên mới', False, False, 'CI540231.pdf'),              # cùng mã với dòng Cần kiểm chưa ai xem: không đổi
        ('3.pdf', 'trung', 'Trùng tên mới', False, False, 'CI540231.pdf'),
        ('4.pdf', 'chua_doc', 'Chưa đọc', False, False, ''),
        ('CI540233.pdf', 'da_dung', 'Đã đúng tên', False, False, 'CI540233.pdf')]
    assert kh['bang'][0]['anh'] == sha and kh['bang'][2]['ghi_chu'] == 'Cùng mã với 2.pdf'
    assert (kh['se_doi'], kh['so_tach']) == (1, 0) and kh['tom_tat'] == 'Sẽ đổi tên **1** file · 2 trùng tên mới · 1 đã đúng tên · 1 chưa đọc'
    assert kh['chu_thich'] == [{'ten': '2.pdf', 'ghi_chu': 'Cùng mã với 3.pdf'}, {'ten': '3.pdf', 'ghi_chu': 'Cùng mã với 2.pdf'}]
    assert kh['xem_truoc'] == [{'ten': '1.pdf', 'ten_moi': 'CI540230.pdf', 'nguon': 'Máy đọc'}]
    # tick dòng Cần kiểm (đã xem ảnh): cả nhóm chắc → file sau chuyển vào _trung, đánh số sau file _trung đang có
    kh = goi({'sua': {'3.pdf': {'doi': True}, 'la.pdf': {'ma': 'CI 540299'}}}).json()
    assert [(d['khoa_tt'], d['doi'], d['ten_moi']) for d in kh['bang'][1:3]] == [('chac', True, 'CI540231.pdf'), ('trung_chuyen', True, '_trung/CI540231 (3).pdf')]
    assert kh['se_doi'] == 3 and 'chuyển **1** file trùng mã vào thư mục _trung' in kh['tom_tat']
    # gõ mã trùng tên file đang có trong thư mục / mã sai dạng → không đổi được, có chú thích; Nối -GCN đổi tên mới
    kh = goi({'sua': {'3.pdf': {'ma': 'ci 540233'}, '2.pdf': {'ma': 'CI 5402'}}}).json()
    assert [(d['khoa_tt'], d['doi'], d['ghi_chu']) for d in kh['bang'][1:3]] == [
        ('ma_sai', False, 'Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241'), ('trung_chuyen', True, 'Cùng mã với CI540233.pdf — chuyển vào _trung')]
    kh = goi({'gcn': True, 'sua': {'3.pdf': {'ma': 'CI 540234'}}}).json()
    assert [d['ten_moi'] for d in kh['bang']] == ['CI540230-GCN.pdf', 'CI540231-GCN.pdf', 'CI540234-GCN.pdf', '', 'CI540233-GCN.pdf']
    assert [d['khoa_tt'] for d in kh['bang']] == ['chac', 'chac', 'sua_tay', 'chua_doc', 'chac'] and kh['se_doi'] == 4
    # thân sai dạng, việc chưa xong, việc không có, địa bàn không có quyền
    assert goi({'sua': {'3.pdf': {'ma': 540234}}}).status_code == 422
    r = goi({}, cho.id)
    assert (r.status_code, r.json()['ma']) == (409, 'chua_co_ke_hoach')
    assert goi({}, 10 ** 9).status_code == 404
    assert goi({}, v2.id).status_code == 403


def test_bo_chay_con_tra_ke_hoach_tinh_lai_duoc_va_doc_lai_tu_dau(tmp_path, dia_ban_tam, monkeypatch):
    """trung_tam.tho_doi_ten (tiến trình con của máy thợ) với lõi thật, máy đọc giả: kết quả đọc mang kế hoạch đủ khóa NEN, tên trong
    _trung, số luồng của máy, hai nhật ký; --doc-lai đọc lại cả thư mục; đổi tên trả câu kết quả như trang trên máy + kế hoạch sau khi đổi."""
    dt = tho_doi_ten._dt()
    tm = tmp_path / 'quet'
    (tm / '_trung').mkdir(parents=True)
    for ten in ('1.pdf', '2.pdf', '_trung/CI540230 (2).pdf'):
        (tm / ten).write_bytes(b'%PDF')
    da_doc = []

    def doc_ma(p, luong=None, **kw):
        da_doc.append(p.name)
        ma = {'1.pdf': 'CI 540230', '2.pdf': 'CI 540231'}[p.name]
        return {'ma': ma, 'can_kiem': False, 'ly_do': '', 'ung_vien': [ma], 'trang': 1, 'phieu': {ma: {'phieu': 4, 'diem': 0.99, 'sach': True}},
                'khung': [0.6, 0.8, 0.8, 0.83], 'anh': b'jpeg-' + ma.encode()}
    monkeypatch.setattr(dt, 'read_pdf_code', doc_ma)
    ra = tmp_path / 'ra.json'
    chay = lambda *them: tho_doi_ten.main([them[0], '--thu-muc', str(tm), '--ra', str(ra), *them[1:]])
    assert chay('doc') == 0
    kq = json.loads(ra.read_text(encoding='utf-8'))
    assert [(d['ten'], d['tinh_trang'], d['doi']) for d in kq['ke_hoach']] == [('1.pdf', 'chac', True), ('2.pdf', 'chac', True)]
    assert all(k in d for d in kq['ke_hoach'] for k in dt.BASE_FIELDS) and kq['trung_da_co'] == ['ci540230 (2).pdf']
    assert 1 <= kq['so_luong']['goi_y'] <= kq['so_luong']['toi_da'] and kq['llm_hong'] == 0 and kq['nhat_ky'].startswith('nhat_ky_doc_ma_')
    assert [d['Tên file'] for d in kq['nhat_ky_doc']] == ['1.pdf', '2.pdf'] and kq['nhat_ky_doi_ten'] == {'dong': [], 'so_dong': 0, 'so_lan': 0}
    assert base64.b64decode(kq['ke_hoach'][0]['anh']) == b'jpeg-CI 540230'
    # phần trang trên máy có mà bản web thiếu tới 17/11/2026: thứ tự bảng, tóm tắt nhật ký đọc, dòng cấu hình máy, cảnh báo đọc
    assert kq['thu_tu'] == ['1.pdf', '2.pdf'] and kq['tom_tat_doc'].startswith('**Nhật ký đọc mã** — đã đọc **2/2** file · ra mã **2**')
    assert kq['cau_may'].startswith('Máy thợ: ') and 'Gợi ý đọc **' in kq['cau_may'] and kq['canh_bao_doc'] == []
    assert chay('doc') == 0 and da_doc == ['1.pdf', '2.pdf']                         # đã nhớ: không đọc lại
    assert chay('doc', '--doc-lai') == 0 and da_doc == ['1.pdf', '2.pdf'] * 2        # Đọc lại từ đầu
    # máy chủ tính lại từ các dòng này như lõi tính trên thư mục: gõ mã của 2.pdf trùng 1.pdf → chuyển vào _trung, sau file đang có
    kh = dt.recalculate(kq['ke_hoach'], {'2.pdf': {'ma': 'CI 540230'}}, False, kq['trung_da_co'])
    assert kh == json.loads(json.dumps(dt.plan(tm, dt.read_cache(tm), {'2.pdf': {'ma': 'CI 540230'}})))
    assert kh[1]['ten_moi'] == '_trung/CI540230 (3).pdf'
    # đổi tên: bỏ tick 2.pdf
    sua = tmp_path / 'sua.json'
    sua.write_text(json.dumps({'2.pdf': {'doi': False}}), encoding='utf-8')
    assert chay('doi', '--sua', str(sua)) == 0
    kq = json.loads(ra.read_text(encoding='utf-8'))
    assert kq['ket_qua'] == [['1.pdf', 'CI540230.pdf', '']] and kq['loi'] == [] and kq['canh_bao'] == ''
    assert kq['thanh_cong'] == f'Đã đổi tên 1 file — nhật ký của lần này: {kq["nhat_ky"]}.'
    assert [(d['ten'], d['tinh_trang']) for d in kq['ke_hoach']] == [('2.pdf', 'chac'), ('CI540230.pdf', 'da_dung')]      # kế hoạch SAU khi đổi
    assert kq['thu_tu'] == ['2.pdf', 'CI540230.pdf'] and 'cau_may' not in kq
    assert (kq['nhat_ky_doi_ten']['so_dong'], kq['nhat_ky_doi_ten']['so_lan']) == (1, 1)
    assert kq['nhat_ky_doi_ten']['dong'][0]['Tên mới'] == 'CI540230.pdf' and kq['nhat_ky_doi_ten']['dong'][0]['File nhật ký'] == kq['nhat_ky']
    assert chay('doi', '--sua', str(sua)) == 2                                       # không còn dòng nào để đổi


def test_dung_giua_luc_doc_giu_phan_da_doc(tmp_path, dia_ban_tam, monkeypatch):
    """⏹ Dừng trên bản web = hủy việc đọc mã; máy thợ dừng cả cây tiến trình (taskkill, không kịp chạy gì thêm). Bộ nhớ đọc mã ghi sau
    TỪNG file nên file đã đọc được giữ; lần Đọc mã sau chỉ đọc phần còn lại (như ⏹ Dừng của trang trên máy). Giả tiến trình bị giết
    bằng một BaseException ném ra giữa file thứ hai."""
    dt = tho_doi_ten._dt()
    tm = tmp_path / 'quet'
    tm.mkdir()
    for ten in ('1.pdf', '2.pdf', '3.pdf'):
        (tm / ten).write_bytes(b'%PDF')
    da_doc, giet = [], {'o': '2.pdf'}

    class BiGiet(BaseException):
        pass

    def doc_ma(p, luong=None, **kw):
        if p.name == giet['o']:
            raise BiGiet
        da_doc.append(p.name)
        ma = {'1.pdf': 'CI 540230', '2.pdf': 'CI 540231', '3.pdf': 'CI 540232'}[p.name]
        return {'ma': ma, 'can_kiem': False, 'ly_do': '', 'ung_vien': [ma], 'trang': 1, 'phieu': {ma: {'phieu': 4, 'diem': 0.99, 'sach': True}},
                'khung': [0.6, 0.8, 0.8, 0.83], 'anh': b'jpeg'}
    monkeypatch.setattr(dt, 'read_pdf_code', doc_ma)
    ra = tmp_path / 'ra.json'
    with pytest.raises(BiGiet):
        tho_doi_ten.main(['doc', '--thu-muc', str(tm), '--ra', str(ra)])
    assert not ra.exists() and da_doc == ['1.pdf'] and set(dt.read_cache(tm)) == {'1.pdf'}
    giet['o'] = ''
    assert tho_doi_ten.main(['doc', '--thu-muc', str(tm), '--ra', str(ra)]) == 0
    assert da_doc == ['1.pdf', '2.pdf', '3.pdf']                                     # chỉ đọc phần còn lại
    assert json.loads(ra.read_text(encoding='utf-8'))['tom_tat_doc'].startswith('**Nhật ký đọc mã** — đã đọc **3/3** file')


def test_ban_rust_nhuong_tiep_thi_doc_not_khong_doc_lai(tmp_path, dia_ban_tam, monkeypatch):
    """`banin doi-ten-gcn` (BANIN_LENH_RUST) thoát lenh_rust.CODE_YIELD_NEXT (đã đọc một phần, gặp dạng lạ giữa lượt): bản Python chạy
    tiếp BỎ --doc-lai — chỉ đọc file bộ nhớ chưa có, không đọc lại phần bản Rust đã đọc. Mã khác của bản Rust trả nguyên; None → Python."""
    import lenh_rust
    dt = tho_doi_ten._dt()
    tm = tmp_path / 'quet'
    tm.mkdir()
    for ten in ('1.pdf', '2.pdf'):
        (tm / ten).write_bytes(b'%PDF')
    da_doc = []

    def doc_ma(p, luong=None, **kw):
        da_doc.append(p.name)
        return {'ma': 'CI 540230', 'can_kiem': False, 'ly_do': '', 'ung_vien': ['CI 540230'], 'trang': 1,
                'phieu': {'CI 540230': {'phieu': 4, 'diem': 0.99, 'sach': True}}, 'khung': None, 'anh': b'jpeg'}
    monkeypatch.setattr(dt, 'read_pdf_code', doc_ma)
    ra = tmp_path / 'ra.json'
    argv = ['doc', '--doc-lai', '--thu-muc', str(tm), '--ra', str(ra)]
    goi = []
    monkeypatch.setattr(lenh_rust, 'run_command', lambda ten, a, goc=None: goi.append((ten, list(a))) or lenh_rust.CODE_YIELD_NEXT)
    lai = []
    monkeypatch.setattr(dt, 'reread_from_start', lambda tm: lai.append(tm))
    assert tho_doi_ten.main(argv) == 0
    assert goi == [('doi-ten-gcn', argv)] and lai == [] and da_doc == ['1.pdf', '2.pdf'] and ra.is_file()
    monkeypatch.setattr(lenh_rust, 'run_command', lambda ten, a, goc=None: 0)
    da_doc.clear()
    ra.unlink()
    assert tho_doi_ten.main(argv) == 0 and da_doc == [] and not ra.exists()     # bản Rust làm xong: không chạy Python


def test_may_khac_khong_nhan_viec_nham_may_nay(phien, tho_khach, thu_muc):
    _, kh, tb_id = tho_khach
    db = M.Locality(ma='t/y', ten_tinh='T', ten_xa='Y')
    nd = M.User(email='a@b.c', vai='admin')
    phien.add_all([db, nd])
    phien.flush()
    V.create(phien, nd.id, db.id, 'doi_ten_doc', {'may_tho': tb_id + 999, 'goc': 'x', 'thu_muc': ''})
    phien.commit()
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['doi_ten_doc']}).json() == {'viec': None}


def test_thu_muc_viec_khong_ra_ngoai_goc(thu_muc):
    assert tho.job_folder({'goc': 'Ho so quet', 'thu_muc': 'Lo 1'}) == thu_muc / 'Lo 1'
    for ts in ({'goc': 'Khac', 'thu_muc': ''}, {'goc': 'Ho so quet', 'thu_muc': '..'}, {'goc': 'Ho so quet', 'thu_muc': 'Khong co'}):
        with pytest.raises(ValueError):
            tho.job_folder(ts)
    assert tho_doi_ten.clean_fix({'a.pdf': {'ma': 'X', 'doi': True, 'khac': 1}, 'a.pdf|1': {'doi': False}, 'b.pdf': {'ma': 'Y'}},
                                {'a.pdf'}) == {'a.pdf': {'ma': 'X', 'doi': True}, 'a.pdf|1': {'doi': False}}


def test_thu_muc_bat_ky_tren_may_quan_tri_chi_chinh_chu_may_tho(phien, may_khach, vao, kho, tho_khach, tmp_path, monkeypatch):
    """Đổi tên trên thư mục BẤT KỲ của máy quản trị viên (18/11/2026): chỉ quản trị viên xếp, việc nhắm máy thợ của chính họ (tên máy
    đang mở app khớp tên máy thợ báo); máy thợ tự kiểm lại — chỉ nhận khi việc do chính chủ máy thợ xếp, đường dẫn tuyệt đối có thật."""
    admin, kh, tb_id = tho_khach
    db = M.Locality(ma='t/z', ten_tinh='T', ten_xa='Z')
    phien.add(db)
    phien.commit()
    thu = tmp_path / 'Quét tay'
    thu.mkdir()
    (thu / '061.pdf').write_bytes(b'%PDF')
    monkeypatch.setattr(tho, 'machine_name', lambda: {'ten_may': 'MAY-A', 'ten_may_nb': 'MAY-A'})
    assert tho.Server(kh).receive(['doi_ten_doi'], machine=tho.machine_status(['doi_ten_doi'])) is None      # máy thợ báo tên máy
    url = f'/api/v1/dia-ban/{db.id}/doi-ten/doc'
    nv = vao('nv@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(url, json={'duong_dan': str(thu)}, headers=nv).json()['ma'] == 'chi_quan_tri_llm'
    r = may_khach.post(url, json={'duong_dan': 'tuong/doi'}, headers=admin)
    assert (r.status_code, r.json()['truong']) == (422, 'duong_dan')
    r = may_khach.post(url, json={'duong_dan': str(thu), 'ten_may': 'may-khac'}, headers=admin)
    assert (r.status_code, r.json()['ma']) == (409, 'chua_co_may_tho')
    admin2 = vao('admin2@gmail.com', 'admin')
    assert may_khach.post(url, json={'duong_dan': str(thu), 'may_tho': tb_id}, headers=admin2).status_code == 422     # máy thợ người khác
    r = may_khach.post(url, json={'duong_dan': f' "{thu}" ', 'ten_may': 'may-a', 'llm': True}, headers=admin)
    assert r.status_code == 201, r.text
    ts = r.json()['tham_so']
    assert (ts['may_tho'], ts['duong_dan'], ts['goc'], ts['llm']) == (tb_id, str(thu), '', True)
    assert may_khach.post(url, json={'duong_dan': str(thu), 'ten_may': 'MAY-A'}, headers=admin).status_code == 409     # thư mục đang đọc
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['doi_ten_doc']}).json()['viec']
    # máy thợ kiểm lại, không tin máy chủ: chưa biết chủ / người khác xếp / máy khác / thư mục không có → từ chối
    monkeypatch.setattr(tho, 'OWNER_INFO', {})
    with pytest.raises(ValueError):
        tho.job_folder(v['tham_so'], v)
    toi = kh.get('/api/v1/toi').json()
    monkeypatch.setattr(tho, 'OWNER_INFO', {'thiet_bi_id': toi['thiet_bi']['id'], 'nguoi_id': toi['nguoi']['id']})
    assert tho.job_folder(v['tham_so'], v) == thu.resolve()
    for ts_, v_ in (({**v['tham_so']}, {**v, 'nguoi_tao_id': -1}), ({**v['tham_so'], 'may_tho': -1}, v),
                    ({**v['tham_so'], 'duong_dan': str(tmp_path / 'khong_co')}, v), ({**v['tham_so'], 'duong_dan': 'tuong/doi'}, v)):
        with pytest.raises(ValueError):
            tho.job_folder(ts_, v_)
    # chạy: lệnh đọc mã trên đúng thư mục đó, kết quả ghi đường dẫn
    da_chay = []

    def chay(lenh, goc, ma_db, giu, moi_dong):
        da_chay.append(lenh)
        with open(lenh[lenh.index('--ra') + 1], 'w', encoding='utf-8') as f:
            json.dump({'ke_hoach': [], 'llm_hong': 0}, f)
        return 0, 'xong'
    mc = tho.Server(kh)
    assert tho.run_one_job(mc, v, None, work=lambda *a, **kw: tho.run_rename(*a, **kw, run=chay), pause_extend_lease=3600) == 'xong'
    assert da_chay[0][da_chay[0].index('--thu-muc') + 1] == str(thu.resolve()) and '--llm' in da_chay[0]
    assert may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()['ket_qua']['thu_muc'] == str(thu)
