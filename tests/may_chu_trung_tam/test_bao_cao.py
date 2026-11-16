"""Bước 5 trên máy chủ trung tâm (trung_tam/bo_chay.py): vùng tạm dựng từ CSDL đọc lại ra đúng dữ liệu (bảng rà soát, danh sách đã làm,
sổ bàn giao, cấu hình địa bàn, JSON hồ sơ); vòng xếp việc → máy làm việc → báo cáo trong kho tệp → tải → đánh dấu bàn giao. Script
Bước 5 thật được thay bằng bản giả ở đây (thử thật trên phiên thật: docs/may-chu-trung-tam.md mục 5g)."""

import json
from datetime import date

import pytest
from sqlalchemy import func, select

from trung_tam import bo_chay, lam_viec
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam.kho_tep import KhoTep

PHIEN_MAY = 'ocr_thon_a'
TEN_BC = 'BaoCao_ThuThap_OCR_thon_a_15-11-2026_10h00.xlsx'


def _dong(_id, ma, **kw):
    _, review = RS.loi()
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '',
              '_rel': 'Chủ trên GCN', '_issues': '', '_yellow': set()})
    r.update(kw)
    return r


@pytest.fixture
def du_lieu(phien):
    """Một địa bàn đủ thứ Bước 5 cần: cấu hình, 2 thôn, danh sách đã làm, sổ bàn giao, phiên có tổng kết + 2 hồ sơ + bảng 4 dòng."""
    _, _, da_lam = SS.loi()
    db = M.DiaBan(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234',
                  cau_hinh={'ma_xa': '01234', 'quy_doi_to': {'cu': {'12': '5'}}, 'da_lam': {'file': 'C:/may_quan_tri/Bieu 1.xlsx', 'sheet': 'BIEU 01'}})
    phien.add(db)
    phien.flush()
    phien.add_all([M.Thon(dia_ban_id=db.id, ten='Thôn A', thu_tu=0, to_ban_do=['5', '6'], thon_cu={'Cũ Một': ['3']}),
                   M.Thon(dia_ban_id=db.id, ten='Thôn B', thu_tu=1)])
    dl = da_lam.DaLam('Bieu 1.xlsx', 'BIEU 01')
    for dong, ma, tt, chu in ((5, 'AB 400400', '12_34', 'NGUYỄN VĂN GIẢ'), (6, 'cd 000001', '47_5', 'TRẦN THỊ GIẢ'), (9, '', '7_8', None)):
        d = {'dong': dong, 'ma': ma, 'to_thua': tt, 'chu': chu, 'dia_chi': 'Thôn A' if chu else None}
        if ma:
            dl.ma.setdefault(da_lam.khoa_ma(ma), []).append(d)
        dl.to_thua.setdefault(tt, []).append(d)
    SS.nhap_da_lam(phien, db, dl)
    SS.danh_dau(phien, None, db.id, 'dot/ocr_thon_a/bao_cao/Cu.xlsx', {'HS0': {'phien': PHIEN_MAY, 'thon': 'Thôn A', 'dong': 1, 'dau': 'aaaa'}},
                date(2026, 11, 10), 'đợt 1')
    RS.nhap_bang(phien, db, PHIEN_MAY, 'ra_soat.xlsx', [
        _dong('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN GIẢ', I='012345678901', J=date(1974, 11, 2), AA=86.3,
              _trang_thai='Đã kiểm', _ghi_chu_kiem='đã xem ảnh'),
        _dong('HS1#2', 'HS1', H='TRẦN THỊ GIẢ', J='1980', _trang_thai='Loại bỏ'),
        _dong('HS1#tay1', 'HS1', H='NGƯỜI THÊM TAY', J='khoảng 1970', _rel='Dòng người kiểm thêm tay'),
        _dong('HS2#1', 'HS2', C='XX 1', T='012', U='5')])
    po = phien.execute(select(M.PhienOcr)).scalar_one()
    po.manifest, po.tong_ket = {'don_vi': 'Thôn A', 'files': []}, {'ho_so': 2, 'pdf_hop_le': 4}
    phien.add_all([M.HoSo(phien_ocr_id=po.id, ma='HS1', ket_qua={'ma_ho_so': 'HS1', 'rows': [{'_id': 'HS1#1', 'C': 'AB 400400'}]}),
                   M.HoSo(phien_ocr_id=po.id, ma='HS 2/x', ket_qua={'ma_ho_so': 'HS 2/x', 'rows': []})])
    phien.commit()
    return db, po


@pytest.fixture
def kho(tmp_path, app_thu):
    k = KhoTep(tmp_path / 'kho_tep')
    app_thu.state.kho_tep = k
    return k


def _chay_gia(ma_thoat=0, log='BƯỚC 5 …\n📁 xong', ho_so=None):
    """Bản giả của bo_chay.chay_buoc_5: ghi báo cáo + file kiểm vào đúng chỗ Bước 5 ghi trong vùng tạm."""
    goi = []

    def chay(goc, ma_dia_ban, ma_phien, bang, tham_so):
        cfg, _, _ = SS.loi()
        goi.append((ma_dia_ban, ma_phien, bang, dict(tham_so)))
        if ma_thoat == 0:
            td = cfg.thu_muc_dot(ma_phien, dot_dir=cfg.duong_dan(goc, ma_dia_ban)['DOT_DIR'])
            td['BAO_CAO'].mkdir(parents=True, exist_ok=True)
            td['LOG'].mkdir(parents=True, exist_ok=True)
            (td['BAO_CAO'] / TEN_BC).write_bytes(b'PK-bao-cao-gia')
            (td['LOG'] / (TEN_BC[:-5] + '_kiem.json')).write_text(json.dumps({
                'bao_cao': str(td['BAO_CAO'] / TEN_BC), 'mau': 'C:/x/mau.xlsx', 'ra_soat': str(td['DOT'] / bang), 'dong': 3, 'chua_dat_chuan': 1,
                'kiem_cong_thuc': {'dat': True}, 'pham_vi': tham_so.get('pham_vi'),
                'ho_so': ho_so if ho_so is not None else {'HS1': {'phien': ma_phien, 'thon': 'Thôn A', 'dong': 2, 'dau': 'bbbb'},
                                                          'HS2': {'phien': ma_phien, 'thon': 'Thôn A', 'dong': 1, 'dau': 'cccc'}}}),
                encoding='utf-8')
        return ma_thoat, log
    chay.goi = goi
    return chay


# ------------------------------------------------------------------------------------------------------------ vùng tạm
def test_vung_tam_doc_lai_ra_dung_du_lieu(phien, du_lieu, tmp_path):
    """Mọi thứ Bước 5 đọc trong vùng tạm — bằng chính hàm đọc của Bước 5 — ra đúng dữ liệu đang có trong CSDL."""
    db, po = du_lieu
    ra_soat, review = RS.loi()
    cfg, ban_giao, da_lam = SS.loi()
    from ocr import ingest
    goc = tmp_path / 'vung_tam'
    tt = bo_chay.dung_vung_tam(phien, goc, po, db)
    dd = cfg.duong_dan(goc, db.ma)
    assert tt['so_dong'] == 4 and tt['so_ho_so'] == 2 and tt['dot'] == cfg.thu_muc_dot(PHIEN_MAY, dot_dir=dd['DOT_DIR'])['DOT']
    # bảng rà soát: đọc lại bằng review.read_review như Bước 5 → từng ô đúng kiểu (ngày, năm trơn, chữ tự do, số, trạng thái, ghi chú)
    doc = {r['_id']: r for r in review.read_review(tt['dot'] / 'ra_soat.xlsx')}
    csdl = {b.ma_dong: RS.dong_tu_ban_ghi(b) for b in RS.doc_bang(phien, po.id, 'ra_soat.xlsx')}
    assert set(doc) == set(csdl) == {'HS1#1', 'HS1#2', 'HS1#tay1', 'HS2#1'}
    for i, r in doc.items():
        assert r == {k: csdl[i][k] for k in r}, i
    assert doc['HS1#1']['D'] == date(2003, 10, 6) and doc['HS1#1']['AA'] == 86.3 and doc['HS1#1']['_trang_thai'] == 'Đã kiểm'
    assert doc['HS1#1']['_ghi_chu_kiem'] == 'đã xem ảnh' and doc['HS1#2']['J'] == '1980' and doc['HS1#tay1']['J'] == 'khoảng 1970'
    assert doc['HS2#1']['T'] == '012'                                                           # số tờ dạng chữ giữ số 0 đầu
    # danh sách đã làm: file dựng lại đọc ra đúng danh sách trong CSDL, kể cả số dòng của file gốc
    tu_csdl, _ = SS.doc_da_lam(phien, db.id)
    tu_file = da_lam.doc(dd['DIA_BAN_PATH'], dd['INPUT_EXCEL'])
    assert tu_file.ma == tu_csdl.ma and tu_file.to_thua == tu_csdl.to_thua and tu_file.ten == 'Bieu 1.xlsx'
    assert [d['dong'] for d in tu_file.dong_cua_ma('CD 000001')] == [6]
    # cấu hình địa bàn: giữ khóa đã nhập, "da_lam" trỏ về file trong vùng tạm (không còn đường dẫn máy quản trị); thôn từ bảng thon
    cau_hinh = json.loads(dd['DIA_BAN_PATH'].read_text(encoding='utf-8'))
    assert cau_hinh == {'ma_xa': '01234', 'quy_doi_to': {'cu': {'12': '5'}}, 'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'}}
    assert json.loads(dd['THON_PATH'].read_text(encoding='utf-8')) == {'thon': ['Thôn A', 'Thôn B'], 'to_ban_do': {'Thôn A': ['5', '6']},
                                                                      'thon_cu': {'Thôn A': {'Cũ Một': ['3']}}}
    assert cfg.doc_thon(dd['THON_PATH']) == ['Thôn A', 'Thôn B'] and cfg.doc_ma_xa(dd['DIA_BAN_PATH'], db.ma) == '01234'
    # sổ bàn giao + tổng kết phiên + JSON hồ sơ (tên thư mục / file như Bước 4 đặt, mã có ký tự cấm vẫn ghi được)
    so = ban_giao.doc(ban_giao.duong_dan(dd))
    assert [(d['ma'], d['bao_cao'], d['ngay'], d['dau']) for d in so] == [('HS0', 'dot/ocr_thon_a/bao_cao/Cu.xlsx', '2026-11-10', 'aaaa')]
    td = cfg.thu_muc_dot(PHIEN_MAY, dot_dir=dd['DOT_DIR'])
    assert json.loads(td['MANIFEST'].read_text(encoding='utf-8'))['don_vi'] == 'Thôn A' and json.loads(td['TONG_KET'].read_text(encoding='utf-8'))['ho_so'] == 2
    js = ingest.tim_json_ho_so(td['DOT'])
    assert sorted(json.loads(p.read_text(encoding='utf-8'))['ma_ho_so'] for p in js) == ['HS 2/x', 'HS1']


def test_vung_tam_thieu_tong_ket_hoac_bang(phien, du_lieu, tmp_path):
    db, po = du_lieu
    with pytest.raises(bo_chay.KhongChayDuoc, match='chưa có bảng rà soát đó'):
        bo_chay.dung_vung_tam(phien, tmp_path / 'a', po, db, 'ra_soat_khac.xlsx')
    po.tong_ket = None
    phien.commit()
    with pytest.raises(bo_chay.KhongChayDuoc, match='chưa có tổng kết Bước 4'):
        bo_chay.dung_vung_tam(phien, tmp_path / 'b', po, db)


def test_dia_ban_khong_co_hai_so_van_dung_duoc(phien, tmp_path):
    cfg, ban_giao, da_lam = SS.loi()
    db = M.DiaBan(ma='tinh_t/xa_q', ten_tinh='T', ten_xa='Q', cau_hinh={'da_lam': {'file': 'x.xlsx'}})
    phien.add(db)
    phien.flush()
    RS.nhap_bang(phien, db, 'p', 'ra_soat.xlsx', [_dong('HS1#1', 'HS1')])
    po = phien.execute(select(M.PhienOcr)).scalar_one()
    po.manifest, po.tong_ket = {}, {}
    phien.commit()
    bo_chay.dung_vung_tam(phien, tmp_path / 'vt', po, db)
    dd = cfg.duong_dan(tmp_path / 'vt', db.ma)
    assert json.loads(dd['DIA_BAN_PATH'].read_text(encoding='utf-8')) == {}                     # chưa nhập danh sách: bỏ khai báo cũ
    assert da_lam.doc(dd['DIA_BAN_PATH'], dd['INPUT_EXCEL']) is None and not ban_giao.duong_dan(dd).exists()


def test_cau_loi_tu_nhat_ky(tmp_path):
    goc = tmp_path / 'vt'
    log = f'BƯỚC 5\n   ⚠ cảnh báo\n✗ Còn 3 dòng chưa đạt chuẩn trong {goc}\\data\\x\\ra_soat.xlsx (chưa kiểm 3). Đối chiếu ảnh…'
    assert bo_chay.cau_loi(log, goc) == 'Còn 3 dòng chưa đạt chuẩn trong \\data\\x\\ra_soat.xlsx (chưa kiểm 3). Đối chiếu ảnh…'
    assert 'không báo lý do' in bo_chay.cau_loi('Traceback…', goc)
    # câu Bước 5 viết cho người chạy lệnh (cờ dòng lệnh) đổi sang thứ người dùng app bấm được
    cau = bo_chay.cau_loi('✗ Còn 2 dòng chưa đạt chuẩn. Đặt Đã kiểm / Loại bỏ; hoặc chạy với --tach-chua-dat để xuất dòng đạt chuẩn.', goc)
    assert cau.endswith('hoặc chọn chế độ Tách để xuất dòng đạt chuẩn.') and '--' not in cau


# ------------------------------------------------------------------------------------------------------------ xếp việc → làm → tải
def test_xep_viec_lam_xong_tai_ve_danh_dau_ban_giao(phien, may_khach, app_thu, vao, du_lieu, kho):
    db, po = du_lieu
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    duong = f'/api/v1/phien-ocr/{po.id}/bao-cao'
    assert may_khach.get(duong, headers=xem).json() == []
    r = may_khach.post(duong, headers=sua, json={'tach_chua_dat': True})
    assert r.status_code == 201, r.text
    v = r.json()
    assert (v['loai'], v['trang_thai'], v['phien_ocr_id'], v['khoa_trung']) == ('bao_cao', 'cho', po.id, f'bao_cao:{po.id}')
    assert v['tham_so'] == {'bang': 'ra_soat.xlsx', 'tach_chua_dat': True, 'pham_vi': 'chua-ban-giao'}
    assert may_khach.post(duong, headers=sua, json={}).status_code == 409                       # phiên đang có việc xuất
    # máy làm việc của máy chủ nhận và làm
    chay = _chay_gia()
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'xong'
    assert chay.goi == [('tinh_t/xa_p', PHIEN_MAY, 'ra_soat.xlsx', v['tham_so'])]
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) is None                # hàng đợi hết việc
    xong = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=xem).json()
    assert xong['trang_thai'] == 'xong' and xong['ket_qua']['ten'] == TEN_BC and 'BƯỚC 5' in xong['ket_qua']['nhat_ky']
    ds = may_khach.get(duong, headers=xem).json()
    assert len(ds) == 1 and ds[0]['id'] == xong['ket_qua']['bao_cao_id']
    bc = ds[0]
    assert (bc['ten'], bc['duong_dan'], bc['so_dong'], bc['chua_dat_chuan'], bc['so_ho_so'], bc['dat_kiem_cong_thuc'], bc['ban_giao']) == (
        TEN_BC, f'dot/{PHIEN_MAY}/bao_cao/{TEN_BC}', 3, 1, 2, True, None)
    luu = phien.execute(select(M.BaoCao)).scalar_one()
    assert luu.kiem['bao_cao'] == TEN_BC and luu.kiem['ra_soat'] == 'ra_soat.xlsx' and luu.nguoi_tao_id is not None   # không giữ đường dẫn vùng tạm
    # tải về: đúng nội dung, đúng tên, cần quyền
    t = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=xem)
    assert t.status_code == 200 and t.content == b'PK-bao-cao-gia' and TEN_BC in t.headers['content-disposition']
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=vao('la@gmail.com')).status_code == 403
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai').status_code == 401
    # đánh dấu bàn giao từ chính báo cáo: danh sách hồ sơ lấy ở máy chủ
    assert may_khach.post(f'/api/v1/bao-cao/{bc["id"]}/ban-giao', headers=xem, json={}).status_code == 403
    g = may_khach.post(f'/api/v1/bao-cao/{bc["id"]}/ban-giao', headers=sua, json={'ngay': '2026-11-15', 'ghi_chu': 'giao VPĐK'})
    assert g.status_code == 200 and g.json() == {'bao_cao': bc['duong_dan'], 'ngay': '2026-11-15', 'so_ho_so': 2}
    bg = may_khach.get(duong, headers=xem).json()[0]['ban_giao']
    assert (bg['ngay'], bg['ghi_chu'], bg['so_ho_so']) == ('2026-11-15', 'giao VPĐK', 2)
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/ban-giao', headers=xem).json()['so_ho_so'] == 3      # HS0 (sổ cũ) + HS1 + HS2
    x = may_khach.delete(f'/api/v1/bao-cao/{bc["id"]}/ban-giao', headers=sua)
    assert x.json()['so_ho_so'] == 2 and may_khach.get(duong, headers=xem).json()[0]['ban_giao'] is None
    # xuất lần nữa trong cùng phút (Bước 5 đặt tên theo phút): tên không đè báo cáo trước
    assert may_khach.post(duong, headers=sua, json={'pham_vi': 'tat-ca'}).status_code == 201     # việc trước xong rồi: xếp lại được
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'xong'
    ten = [b['ten'] for b in may_khach.get(duong, headers=xem).json()]
    assert ten == [TEN_BC[:-5] + ' (2).xlsx', TEN_BC]
    sk = [s for s in _su_kien(may_khach, xem) if s['doi_tuong'] == 'bao_cao']
    assert [s['du_lieu']['ten'] for s in sk] == [TEN_BC, TEN_BC[:-5] + ' (2).xlsx']


def _su_kien(kh, h):
    r = kh.get('/api/v1/su-kien?tu=0&mot_lan=1', headers=h)
    ds = []
    for khoi in r.text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong:
            ds.append({'loai': dong['event'], **json.loads(dong['data'])})
    return ds


def test_buoc_5_loi_thi_viec_loi_kem_cau_cua_buoc_5(phien, may_khach, app_thu, vao, du_lieu, kho):
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    duong = f'/api/v1/phien-ocr/{po.id}/bao-cao'
    v = may_khach.post(duong, headers=sua, json={}).json()
    chay = _chay_gia(1, 'BƯỚC 5\n✗ Còn 2 dòng chưa đạt chuẩn trong ra_soat.xlsx (chưa kiểm 2, thiếu C/D/I/J 1). Đối chiếu ảnh…')
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'loi'
    loi = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()
    assert loi['trang_thai'] == 'loi' and loi['loi'].startswith('Còn 2 dòng chưa đạt chuẩn trong ra_soat.xlsx')
    assert loi['ket_qua']['nhat_ky'].startswith('BƯỚC 5\n✗ Còn 2 dòng')              # nhật ký Bước 5 còn lại để xem lý do
    assert may_khach.get(duong, headers=sua).json() == [] and phien.execute(select(func.count()).select_from(M.BaoCao)).scalar() == 0
    # Bước 5 dừng vì lỗi chương trình (không có dòng ✗): câu cho người dùng chỉ nói chung, nhật ký (đã bỏ đường dẫn vùng tạm) nằm ở việc
    v3 = may_khach.post(duong, headers=sua, json={}).json()
    chay3 = _chay_gia(1, "BƯỚC 5\nTraceback (most recent call last):\nKeyError: 'files'\n")
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay3) == 'loi'
    loi3 = may_khach.get(f'/api/v1/viec/{v3["id"]}', headers=sua).json()
    assert 'không báo lý do' in loi3['loi'] and "KeyError: 'files'" in loi3['ket_qua']['nhat_ky']
    # phiên thiếu tổng kết Bước 4: việc lỗi kèm câu, không chạy script
    po.manifest = None
    phien.commit()
    v2 = may_khach.post(duong, headers=sua, json={}).json()                                     # việc trước đã kết thúc: xếp lại được
    chay2 = _chay_gia()
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay2) == 'loi' and chay2.goi == []
    assert 'chưa có tổng kết Bước 4' in may_khach.get(f'/api/v1/viec/{v2["id"]}', headers=sua).json()['loi']


def test_bao_cao_quyen_va_du_lieu_sai(may_khach, app_thu, vao, du_lieu, kho):
    db, po = du_lieu
    sua, xem, la = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'}), vao('la@gmail.com')
    duong = f'/api/v1/phien-ocr/{po.id}/bao-cao'
    assert may_khach.post(duong, headers=xem, json={}).status_code == 403 and may_khach.get(duong, headers=la).status_code == 403
    assert may_khach.post('/api/v1/phien-ocr/999999/bao-cao', headers=sua, json={}).status_code == 404
    assert may_khach.post(duong, headers=sua, json={'bang': 'khong_co.xlsx'}).status_code == 422
    assert may_khach.post(duong, headers=sua, json={'pham_vi': 'la'}).status_code == 422
    assert may_khach.get('/api/v1/bao-cao/999999/tai', headers=sua).status_code == 404
    # báo cáo không có hồ sơ nào: không đánh dấu bàn giao được; file mất khỏi kho: 404 có câu
    may_khach.post(duong, headers=sua, json={})
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, _chay_gia(ho_so={})) == 'xong'
    bc = may_khach.get(duong, headers=sua).json()[0]
    assert may_khach.post(f'/api/v1/bao-cao/{bc["id"]}/ban-giao', headers=sua, json={}).status_code == 422
    for f in [p for p in kho.goc.rglob('*') if p.is_file()]:
        f.unlink()
    r = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=sua)
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_tep'
    app_thu.state.kho_tep = None
    assert may_khach.post(duong, headers=sua, json={}).status_code == 503
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=sua).status_code == 503


def test_vung_tam_cot_vang_dien_gia_tri_may_doc_va_giu_thu_tu_bang_goc(phien, tmp_path):
    """Cột bảng gốc không có → bảng dựng lại điền giá trị máy đọc của JSON hồ sơ (Bước 5 không ghi "Người kiểm sửa … → (trống)", không
    xóa giá trị); dòng xếp theo thứ tự bảng gốc (thứ tự nhập, dòng thêm sau ở cuối) chứ không theo mã hồ sơ."""
    _, review = RS.loi()
    db = M.DiaBan(ma='tinh_t/xa_r', ten_tinh='T', ten_xa='R')
    phien.add(db)
    phien.flush()
    thieu = {k: v for k, v in _dong('ZZ9#1', 'ZZ9', C='ZZ 9', H='NGƯỜI Z').items() if k not in ('AJ', 'AK', 'AL', 'D')}
    RS.nhap_bang(phien, db, 'p', 'ra_soat.xlsx', [thieu, _dong('AA1#1', 'AA1', H='NGƯỜI A', AK=7.0)])
    po = phien.execute(select(M.PhienOcr)).scalar_one()
    po.manifest, po.tong_ket = {}, {}
    phien.add(M.HoSo(phien_ocr_id=po.id, ma='ZZ9', ket_qua={'ma_ho_so': 'ZZ9', 'rows': [
        {'C': 'ZZ 9', 'H': 'MÁY ĐỌC KHÁC', 'D': '2001-02-03', 'AJ': 'ONT', 'AK': 485.0, 'AL': 'Công nhận QSDĐ'}]}))
    phien.commit()
    tt = bo_chay.dung_vung_tam(phien, tmp_path / 'vt', po, db)
    doc = review.read_review(tt['dot'] / 'ra_soat.xlsx')
    assert [r['_id'] for r in doc] == ['ZZ9#1', 'AA1#1']                                       # thứ tự bảng gốc, không phải A → Z
    z = doc[0]
    assert (z['AJ'], z['AK'], z['AL'], z['D']) == ('ONT', 485.0, 'Công nhận QSDĐ', date(2001, 2, 3))   # cột vắng: giá trị máy đọc
    assert z['H'] == 'NGƯỜI Z' and doc[1]['AK'] == 7.0 and doc[1]['AJ'] == ''                  # cột có trong bảng: giá trị của bảng


# ------------------------------------------------------------------------------------------------------------ hồ sơ của bảng ↔ sổ bàn giao
def _dau_qua_file(phien, po, db, thu_muc, bang='ra_soat.xlsx'):
    """Dấu nội dung hồ sơ như Bước 5 tính: từ file xlsx của vùng tạm đọc lại bằng review.read_review."""
    _, bg, _ = SS.loi()
    _, review = RS.loi()
    return bg.dau_ho_so(review.read_review(bo_chay.dung_vung_tam(phien, thu_muc, po, db, bang)['dot'] / bang))


def test_ho_so_cua_bang_doi_chieu_so_ban_giao(phien, may_khach, vao, du_lieu, tmp_path):
    db, po = du_lieu
    _, bg, _ = SS.loi()
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    duong = f'/api/v1/phien-ocr/{po.id}/ban-giao'
    d = may_khach.get(duong, headers=xem).json()
    assert d['bang'] == 'ra_soat.xlsx' and d['tong'] == {'ho_so': 2, 'ho_so_chua_kiem_het': 2, 'da_ban_giao': 0, 'cho_ban_giao': 1,
                                                        'sua_sau_ban_giao': 0, 'ma_sua': []}
    assert d['ho_so'] == [
        {'ma': 'HS1', 'so_dong': 3, 'da_kiem': 1, 'loai_bo': 1, 'chua_kiem': 1, 'tinh_trang': 'cho_ban_giao', 'bao_cao': '', 'ngay': '', 'ghi_chu': ''},
        {'ma': 'HS2', 'so_dong': 1, 'da_kiem': 0, 'loai_bo': 0, 'chua_kiem': 1, 'tinh_trang': 'chua_kiem', 'bao_cao': '', 'ngay': '', 'ghi_chu': ''}]
    # dấu tính thẳng từ CSDL phải bằng dấu Bước 5 tính từ file của vùng tạm (ngày, số, ô trống, dòng thêm tay)
    dau = bg.dau_ho_so(bo_chay.dong_nhu_buoc_5(phien, po, 'ra_soat.xlsx'))
    assert dau == _dau_qua_file(phien, po, db, tmp_path / 'vt1') and set(dau) == {'HS1', 'HS2'}
    # bàn giao HS1 (mã viết khác kiểu vẫn là một hồ sơ) với đúng dấu lúc xuất → Đã bàn giao kèm báo cáo, ngày, ghi chú
    SS.danh_dau(phien, None, db.id, 'dot/ocr_thon_a/bao_cao/Moi.xlsx', {'hs1': {'phien': PHIEN_MAY, 'thon': 'Thôn A', 'dong': 1, 'dau': dau['HS1']}},
                date(2026, 11, 16), 'giao VPĐK')
    phien.commit()
    d = may_khach.get(duong, headers=xem, params={'bang': 'ra_soat.xlsx'}).json()
    assert d['tong'] == {'ho_so': 2, 'ho_so_chua_kiem_het': 2, 'da_ban_giao': 1, 'cho_ban_giao': 0, 'sua_sau_ban_giao': 0, 'ma_sua': []}
    assert d['ho_so'][0] == {'ma': 'HS1', 'so_dong': 3, 'da_kiem': 1, 'loai_bo': 1, 'chua_kiem': 1, 'tinh_trang': 'da_ban_giao',
                             'bao_cao': 'Moi.xlsx', 'ngay': '2026-11-16', 'ghi_chu': 'giao VPĐK'}
    # sửa một dòng của hồ sơ đã bàn giao → Sửa sau bàn giao (vẫn tính là đã bàn giao)
    dong = may_khach.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=sua).json()['dong'][0]
    r = may_khach.patch(f'/api/v1/ra-soat-dong/{dong["id"]}', headers=sua, json={'phien_ban': dong['phien_ban'], 'form': {'H': 'NGUYỄN VĂN GIẢ B'},
                                                                                'trang_thai': 'Đã kiểm', 'ghi_chu': ''})
    assert r.status_code == 200, r.text
    d = may_khach.get(duong, headers=xem).json()
    assert d['tong'] == {'ho_so': 2, 'ho_so_chua_kiem_het': 2, 'da_ban_giao': 1, 'cho_ban_giao': 0, 'sua_sau_ban_giao': 1, 'ma_sua': ['HS1']}
    assert d['ho_so'][0]['tinh_trang'] == 'sua_sau_ban_giao' and d['ho_so'][0]['bao_cao'] == 'Moi.xlsx'
    # quyền, bảng lạ
    assert may_khach.get(duong, headers=vao('la@gmail.com')).status_code == 403 and may_khach.get(duong).status_code == 401
    assert may_khach.get(duong, headers=xem, params={'bang': 'khong_co.xlsx'}).status_code == 404
    assert may_khach.get('/api/v1/phien-ocr/999999/ban-giao', headers=xem).status_code == 404


def test_dau_ho_so_cua_bang_thieu_cot_khop_dau_buoc_5(phien, tmp_path):
    """Bảng cũ thiếu cột: Bước 5 đọc file vùng tạm có ô đó điền giá trị máy đọc — dấu tính từ CSDL cũng phải điền như vậy, không thì
    mọi hồ sơ đã bàn giao của bảng cũ bị báo nhầm "sửa sau bàn giao"."""
    _, bg, _ = SS.loi()
    db = M.DiaBan(ma='tinh_t/xa_s', ten_tinh='T', ten_xa='S')
    phien.add(db)
    phien.flush()
    thieu = {k: v for k, v in _dong('ZZ9#1', 'ZZ9', C='ZZ 9', H='NGƯỜI Z', _trang_thai='Đã kiểm').items() if k not in ('AJ', 'AK', 'AL', 'D')}
    RS.nhap_bang(phien, db, 'p', 'ra_soat.xlsx', [thieu, _dong('AA1#1', 'AA1', H='NGƯỜI A', AK=7.0, AA=100, D=date(2001, 2, 3))])
    po = phien.execute(select(M.PhienOcr)).scalar_one()
    po.manifest, po.tong_ket = {}, {}
    phien.add(M.HoSo(phien_ocr_id=po.id, ma='ZZ9', ket_qua={'ma_ho_so': 'ZZ9', 'rows': [
        {'C': 'ZZ 9', 'H': 'MÁY ĐỌC KHÁC', 'D': '2001-02-03', 'AJ': 'ONT', 'AK': 485.0, 'AL': 'Công nhận QSDĐ'}]}))
    phien.commit()
    dong = bo_chay.dong_nhu_buoc_5(phien, po, 'ra_soat.xlsx')
    assert (dong[0]['AJ'], dong[0]['AK'], dong[0]['D']) == ('ONT', 485.0, date(2001, 2, 3))      # cột vắng: giá trị máy đọc
    assert isinstance(dong[1]['AA'], float)                                                      # 100 → 100.0 như đọc lại từ xlsx
    assert bg.dau_ho_so(dong) == _dau_qua_file(phien, po, db, tmp_path / 'vt')


# ------------------------------------------------------------------------------------------------------------ Thông báo kết quả (16/11/2026)
def test_thong_bao_ket_qua_kem_bao_cao_va_so_da_cap(phien, may_khach, app_thu, vao, du_lieu, kho):
    """thong_bao: true → Bước 5 --thong-bao; file Word cất kho tệp, tải ở /bao-cao/{id}/thong-bao; số đã cấp (kiem.thong_bao.cap) dựng
    lại thành sổ số trong vùng tạm của lần xuất sau — không cấp trùng."""
    import thong_bao_kq
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    duong = f'/api/v1/phien-ocr/{po.id}/bao-cao'
    so_thay = []

    def chay(goc, ma_dia_ban, ma_phien, bang, tham_so):
        cfg, _, _ = SS.loi()
        p = thong_bao_kq.duong_dan(cfg.duong_dan(goc, ma_dia_ban))
        so_thay.append(json.loads(p.read_text(encoding='utf-8'))['cap'] if p.exists() else None)
        ma, log = _chay_gia()(goc, ma_dia_ban, ma_phien, bang, tham_so)
        td = cfg.thu_muc_dot(ma_phien, dot_dir=cfg.duong_dan(goc, ma_dia_ban)['DOT_DIR'])
        (td['BAO_CAO'] / thong_bao_kq.ten_file(TEN_BC)).write_bytes(b'PK-thong-bao-gia')
        f = td['LOG'] / (TEN_BC[:-5] + '_kiem.json')
        k = json.loads(f.read_text(encoding='utf-8'))
        so = len(so_thay)
        k['thong_bao'] = {'tep': thong_bao_kq.ten_file(TEN_BC), 'ho_so': 1, 'cap': [{'nam': 2026, 'so': so, 'ma': f'HS{so}', 'ngay': '2026-11-20'}]}
        f.write_text(json.dumps(k), encoding='utf-8')
        return ma, log

    r = may_khach.post(duong, headers=sua, json={'thong_bao': True, 'tb_so_dau': 5, 'tb_ngay': '2026-11-20'})
    assert r.status_code == 201 and r.json()['tham_so'] == {'bang': 'ra_soat.xlsx', 'tach_chua_dat': False, 'pham_vi': 'chua-ban-giao',
                                                            'thong_bao': True, 'tb_so_dau': 5, 'tb_ngay': '2026-11-20'}
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'xong'
    bc = may_khach.get(duong, headers=sua).json()[0]
    assert bc['thong_bao'] == {'ten': thong_bao_kq.ten_file(TEN_BC), 'so_ho_so': 1, 'so': [1]}
    t = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/thong-bao', headers=sua)
    assert t.status_code == 200 and t.content == b'PK-thong-bao-gia' and 'ThongBao_KetQua_' in t.headers['content-disposition']
    may_khach.post(duong, headers=sua, json={'thong_bao': True})
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'xong'
    assert so_thay[0] is None and [c['so'] for c in so_thay[1]] == [1]                      # lần sau: sổ số dựng lại từ báo cáo đã cất
    # báo cáo không kèm thông báo → 404 có câu; thiếu quyền → 403
    may_khach.post(duong, headers=sua, json={})
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, _chay_gia()) == 'xong'
    moi = may_khach.get(duong, headers=sua).json()[0]
    assert moi['thong_bao'] is None and may_khach.get(f'/api/v1/bao-cao/{moi["id"]}/thong-bao', headers=sua).status_code == 404
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/thong-bao', headers=vao('la@gmail.com')).status_code == 403
    assert may_khach.post(duong, headers=sua, json={'thong_bao': True, 'tb_so_dau': 0}).status_code == 422


def test_chay_buoc_5_truyen_co_thong_bao(monkeypatch, tmp_path):
    goi = []

    class Kq:
        returncode, stdout, stderr = 0, '', ''
    monkeypatch.setattr(bo_chay.subprocess, 'run', lambda lenh, **kw: goi.append(lenh) or Kq())
    bo_chay.chay_buoc_5(tmp_path, 'tinh_t/xa_p', 'ddk_thon_a', 'ra_soat.xlsx', {'thong_bao': True, 'tb_so_dau': 3, 'tb_ngay': '2026-11-20'})
    assert goi[-1][-5:] == ['--thong-bao', '--tb-so-dau', '3', '--tb-ngay', '2026-11-20']
    bo_chay.chay_buoc_5(tmp_path, 'tinh_t/xa_p', 'ddk_thon_a', 'ra_soat.xlsx', {})
    assert '--thong-bao' not in goi[-1]
