"""Bước 5 trên máy chủ trung tâm (trung_tam/bo_chay.py): vùng tạm dựng từ CSDL đọc lại ra đúng dữ liệu (bảng rà soát, danh sách đã làm,
sổ bàn giao, cấu hình địa bàn, JSON hồ sơ); vòng xếp việc → máy làm việc → báo cáo trong kho tệp → tải → đánh dấu bàn giao. Script
Bước 5 thật được thay bằng bản giả ở đây (thử thật trên phiên thật: docs/may-chu-trung-tam.md mục 5g)."""

import hashlib
import importlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import types
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select

from trung_tam import bao_mat, bo_chay, lam_viec
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import ve_tai as VT
from trung_tam import viec as V
from trung_tam.kho_tep import FileStore
from trung_tam.loi import ApiError

PHIEN_MAY = 'ocr_thon_a'
TEN_BC = 'BaoCao_ThuThap_OCR_thon_a_15-11-2026_10h00.xlsx'


def _dong(_id, ma, **kw):
    _, review = RS.error()
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '',
              '_rel': 'Chủ trên GCN', '_issues': '', '_yellow': set()})
    r.update(kw)
    return r


@pytest.fixture
def du_lieu(phien):
    """Một địa bàn đủ thứ Bước 5 cần: cấu hình, 2 thôn, danh sách đã làm, sổ bàn giao, phiên có tổng kết + 2 hồ sơ + bảng 4 dòng."""
    _, _, da_lam = SS.error()
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234',
                  cau_hinh={'ma_xa': '01234', 'quy_doi_to': {'cu': {'12': '5'}}, 'da_lam': {'file': 'C:/may_quan_tri/Bieu 1.xlsx', 'sheet': 'BIEU 01'}})
    phien.add(db)
    phien.flush()
    phien.add_all([M.Hamlet(dia_ban_id=db.id, ten='Thôn A', thu_tu=0, to_ban_do=['5', '6'], thon_cu={'Cũ Một': ['3']}),
                   M.Hamlet(dia_ban_id=db.id, ten='Thôn B', thu_tu=1)])
    dl = da_lam.DoneList('Bieu 1.xlsx', 'BIEU 01')
    for dong, ma, tt, chu in ((5, 'AB 400400', '12_34', 'NGUYỄN VĂN GIẢ'), (6, 'cd 000001', '47_5', 'TRẦN THỊ GIẢ'), (9, '', '7_8', None)):
        d = {'dong': dong, 'ma': ma, 'to_thua': tt, 'chu': chu, 'dia_chi': 'Thôn A' if chu else None}
        if ma:
            dl.code.setdefault(da_lam.key_code(ma), []).append(d)
        dl.sheet_parcel.setdefault(tt, []).append(d)
    SS.import_done(phien, db, dl)
    SS.mark(phien, None, db.id, 'dot/ocr_thon_a/bao_cao/Cu.xlsx', {'HS0': {'phien': PHIEN_MAY, 'thon': 'Thôn A', 'dong': 1, 'dau': 'aaaa'}},
                date(2026, 11, 10), 'đợt 1')
    RS.import_table(phien, db, PHIEN_MAY, 'ra_soat.xlsx', [
        _dong('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN GIẢ', I='012345678901', J=date(1974, 11, 2), AA=86.3,
              _trang_thai='Đã kiểm', _ghi_chu_kiem='đã xem ảnh'),
        _dong('HS1#2', 'HS1', H='TRẦN THỊ GIẢ', J='1980', _trang_thai='Loại bỏ'),
        _dong('HS1#tay1', 'HS1', H='NGƯỜI THÊM TAY', J='khoảng 1970', _rel='Dòng người kiểm thêm tay'),
        _dong('HS2#1', 'HS2', C='XX 1', T='012', U='5')])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    po.manifest, po.tong_ket = {'don_vi': 'Thôn A', 'files': []}, {'ho_so': 2, 'pdf_hop_le': 4}
    phien.add_all([M.Dossier(phien_ocr_id=po.id, ma='HS1', ket_qua={'ma_ho_so': 'HS1', 'rows': [{'_id': 'HS1#1', 'C': 'AB 400400'}]}),
                   M.Dossier(phien_ocr_id=po.id, ma='HS 2/x', ket_qua={'ma_ho_so': 'HS 2/x', 'rows': []})])
    phien.commit()
    return db, po


@pytest.fixture
def kho(goc_may_chu, app_thu):
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


def _chay_gia(ma_thoat=0, log='BƯỚC 5 …\n📁 xong', ho_so=None, dat_kiem=True):
    """Bản giả của bo_chay.chay_buoc_5: ghi báo cáo + file kiểm vào đúng chỗ Bước 5 ghi trong vùng tạm. Nhiều phiên (ma_phien là danh
    sách — báo cáo gom): Bước 5 ghi vào bao_cao_ocr/ của địa bàn, file kiểm có "phien" và "ra_soat" từng phiên; `chay.dong` giữ số dòng
    bảng ra_soat của từng phiên đọc được trong vùng tạm."""
    goi, dong = [], {}

    def chay(goc, ma_dia_ban, ma_phien, bang, tham_so):
        cfg, _, _ = SS.error()
        _, review = RS.error()
        goi.append((ma_dia_ban, ma_phien, bang, dict(tham_so)))
        cac = [ma_phien] if isinstance(ma_phien, str) else list(ma_phien)
        dd = cfg.paths(goc, ma_dia_ban)
        cac_td = [cfg.batch_folder(m, batch_dir=dd['BATCH_DIR']) for m in cac]
        dong.update({m: len(review.read_review(td['BATCH'] / bang)) for m, td in zip(cac, cac_td)})
        if ma_thoat == 0:
            bc, nk = (cac_td[0]['REPORT'], cac_td[0]['LOG']) if len(cac) == 1 else (cfg.date_folder(dd['OCR_REPORT_DIR']), dd['OCR_REPORT_DIR'] / 'log')   # gom: thư mục ngày (18/11/2026)
            bc.mkdir(parents=True, exist_ok=True)
            nk.mkdir(parents=True, exist_ok=True)
            (bc / TEN_BC).write_bytes(b'PK-bao-cao-gia')
            kiem = {'bao_cao': str(bc / TEN_BC), 'mau': 'C:/x/mau.xlsx', 'ra_soat': str(cac_td[0]['BATCH'] / bang), 'dong': 3, 'chua_dat_chuan': 1,
                    'kiem_cong_thuc': {'dat': dat_kiem}, 'pham_vi': tham_so.get('pham_vi'),
                    'ho_so': ho_so if ho_so is not None else {'HS1': {'phien': cac[0], 'thon': 'Thôn A', 'dong': 2, 'dau': 'bbbb'},
                                                              'HS2': {'phien': cac[-1], 'thon': 'Thôn A', 'dong': 1, 'dau': 'cccc'}}}
            if len(cac) > 1:
                kiem.update({'ra_soat': [str(td['BATCH'] / bang) for td in cac_td], 'phien': cac, 'thon_chua_xong': []})
            (nk / (TEN_BC[:-5] + '_kiem.json')).write_text(json.dumps(kiem), encoding='utf-8')
        return ma_thoat, log
    chay.goi, chay.dong = goi, dong
    return chay


# ------------------------------------------------------------------------------------------------------------ vùng tạm
def test_vung_tam_doc_lai_ra_dung_du_lieu(phien, du_lieu, tmp_path):
    """Mọi thứ Bước 5 đọc trong vùng tạm — bằng chính hàm đọc của Bước 5 — ra đúng dữ liệu đang có trong CSDL."""
    db, po = du_lieu
    ra_soat, review = RS.error()
    cfg, ban_giao, da_lam = SS.error()
    from ocr import ingest
    goc = tmp_path / 'vung_tam'
    tt = bo_chay.build_temp_area(phien, goc, po, db)
    dd = cfg.paths(goc, db.ma)
    assert tt['so_dong'] == 4 and tt['so_ho_so'] == 2 and tt['dot'] == cfg.batch_folder(PHIEN_MAY, batch_dir=dd['BATCH_DIR'])['BATCH']
    # bảng rà soát: đọc lại bằng review.read_review như Bước 5 → từng ô đúng kiểu (ngày, năm trơn, chữ tự do, số, trạng thái, ghi chú)
    doc = {r['_id']: r for r in review.read_review(tt['dot'] / 'ra_soat.xlsx')}
    csdl = {b.ma_dong: RS.row_from_record(b) for b in RS.read_table(phien, po.id, 'ra_soat.xlsx')}
    assert set(doc) == set(csdl) == {'HS1#1', 'HS1#2', 'HS1#tay1', 'HS2#1'}
    for i, r in doc.items():
        assert r == {k: csdl[i][k] for k in r}, i
    assert doc['HS1#1']['D'] == date(2003, 10, 6) and doc['HS1#1']['AA'] == 86.3 and doc['HS1#1']['_trang_thai'] == 'Đã kiểm'
    assert doc['HS1#1']['_ghi_chu_kiem'] == 'đã xem ảnh' and doc['HS1#2']['J'] == '1980' and doc['HS1#tay1']['J'] == 'khoảng 1970'
    assert doc['HS2#1']['T'] == '012'                                                           # số tờ dạng chữ giữ số 0 đầu
    # danh sách đã làm: file dựng lại đọc ra đúng danh sách trong CSDL, kể cả số dòng của file gốc
    tu_csdl, _ = SS.read_done(phien, db.id)
    tu_file = da_lam.read(dd['LOCALITY_PATH'], dd['INPUT_EXCEL'])
    assert tu_file.code == tu_csdl.code and tu_file.sheet_parcel == tu_csdl.sheet_parcel and tu_file.name == 'Bieu 1.xlsx'
    assert [d['dong'] for d in tu_file.row_of_code('CD 000001')] == [6]
    # cấu hình địa bàn: giữ khóa đã nhập, "da_lam" trỏ về file trong vùng tạm (không còn đường dẫn máy quản trị); thôn từ bảng thon
    cau_hinh = json.loads(dd['LOCALITY_PATH'].read_text(encoding='utf-8'))
    assert cau_hinh == {'ma_xa': '01234', 'quy_doi_to': {'cu': {'12': '5'}}, 'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'}}
    assert json.loads(dd['VILLAGE_PATH'].read_text(encoding='utf-8')) == {'thon': ['Thôn A', 'Thôn B'], 'to_ban_do': {'Thôn A': ['5', '6']},
                                                                      'thon_cu': {'Thôn A': {'Cũ Một': ['3']}}}
    assert cfg.read_villages(dd['VILLAGE_PATH']) == ['Thôn A', 'Thôn B'] and cfg.read_commune_code(dd['LOCALITY_PATH'], db.ma) == '01234'
    # sổ bàn giao + tổng kết phiên + JSON hồ sơ (tên thư mục / file như Bước 4 đặt, mã có ký tự cấm vẫn ghi được)
    so = ban_giao.read_entries(ban_giao.ledger_path(dd))
    assert [(d['ma'], d['bao_cao'], d['ngay'], d['dau']) for d in so] == [('HS0', 'dot/ocr_thon_a/bao_cao/Cu.xlsx', '2026-11-10', 'aaaa')]
    td = cfg.batch_folder(PHIEN_MAY, batch_dir=dd['BATCH_DIR'])
    assert json.loads(td['MANIFEST'].read_text(encoding='utf-8'))['don_vi'] == 'Thôn A' and json.loads(td['SUMMARY'].read_text(encoding='utf-8'))['ho_so'] == 2
    js = ingest.find_dossier_json(td['BATCH'])
    assert sorted(json.loads(p.read_text(encoding='utf-8'))['ma_ho_so'] for p in js) == ['HS 2/x', 'HS1']


def test_vung_tam_thieu_tong_ket_hoac_bang(phien, du_lieu, tmp_path):
    db, po = du_lieu
    with pytest.raises(bo_chay.CannotRun, match='chưa có bảng rà soát đó'):
        bo_chay.build_temp_area(phien, tmp_path / 'a', po, db, 'ra_soat_khac.xlsx')
    po.tong_ket = None
    phien.commit()
    with pytest.raises(bo_chay.CannotRun, match='chưa có tổng kết Bước 4'):
        bo_chay.build_temp_area(phien, tmp_path / 'b', po, db)


def test_dia_ban_khong_co_hai_so_van_dung_duoc(phien, tmp_path):
    cfg, ban_giao, da_lam = SS.error()
    db = M.Locality(ma='tinh_t/xa_q', ten_tinh='T', ten_xa='Q', cau_hinh={'da_lam': {'file': 'x.xlsx'}})
    phien.add(db)
    phien.flush()
    RS.import_table(phien, db, 'p', 'ra_soat.xlsx', [_dong('HS1#1', 'HS1')])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    po.manifest, po.tong_ket = {}, {}
    phien.commit()
    bo_chay.build_temp_area(phien, tmp_path / 'vt', po, db)
    dd = cfg.paths(tmp_path / 'vt', db.ma)
    assert json.loads(dd['LOCALITY_PATH'].read_text(encoding='utf-8')) == {}                     # chưa nhập danh sách: bỏ khai báo cũ
    assert da_lam.read(dd['LOCALITY_PATH'], dd['INPUT_EXCEL']) is None and not ban_giao.ledger_path(dd).exists()


def test_cau_loi_tu_nhat_ky(tmp_path):
    goc = tmp_path / 'vt'
    log = f'BƯỚC 5\n   ⚠ cảnh báo\n✗ Còn 3 dòng chưa đạt chuẩn trong {goc}\\data\\x\\ra_soat.xlsx (chưa kiểm 3). Đối chiếu ảnh…'
    assert bo_chay.error_message(log, goc) == 'Còn 3 dòng chưa đạt chuẩn trong \\data\\x\\ra_soat.xlsx (chưa kiểm 3). Đối chiếu ảnh…'
    assert 'không báo lý do' in bo_chay.error_message('Traceback…', goc)
    # câu Bước 5 viết cho người chạy lệnh (cờ dòng lệnh) đổi sang thứ người dùng app bấm được
    cau = bo_chay.error_message('✗ Còn 2 dòng chưa đạt chuẩn. Đặt Đã kiểm / Loại bỏ; hoặc chạy với --tach-chua-dat để xuất dòng đạt chuẩn.', goc)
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
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    assert chay.goi == [('tinh_t/xa_p', PHIEN_MAY, 'ra_soat.xlsx', v['tham_so'])]
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) is None                # hàng đợi hết việc
    xong = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=xem).json()
    assert xong['trang_thai'] == 'xong' and xong['ket_qua']['ten'] == TEN_BC and 'BƯỚC 5' in xong['ket_qua']['nhat_ky']
    ds = may_khach.get(duong, headers=xem).json()
    assert len(ds) == 1 and ds[0]['id'] == xong['ket_qua']['bao_cao_id']
    bc = ds[0]
    assert (bc['ten'], bc['duong_dan'], bc['so_dong'], bc['chua_dat_chuan'], bc['so_ho_so'], bc['dat_kiem_cong_thuc'], bc['ban_giao']) == (
        TEN_BC, f'dot/{PHIEN_MAY}/bao_cao/{TEN_BC}', 3, 1, 2, True, None)
    luu = phien.execute(select(M.Report)).scalar_one()
    assert luu.kiem['bao_cao'] == TEN_BC and luu.kiem['ra_soat'] == 'ra_soat.xlsx' and luu.nguoi_tao_id is not None   # không giữ đường dẫn vùng tạm
    assert luu.kiem['drive'] == {'trang_thai': 'cho'}                                          # chờ timer banin-ban-giao chép lên Drive
    # tải về: đúng nội dung, đúng tên, cần quyền
    t = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=xem)
    assert t.status_code == 200 and t.content == b'PK-bao-cao-gia' and TEN_BC in t.headers['content-disposition']
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=vao('la@gmail.com')).status_code == 403
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai').status_code == 401
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tai_ve')).scalar_one()                 # lượt bị từ chối không ghi
    assert (nk.doi_tuong, nk.doi_tuong_id, nk.email, nk.sau) == ('bao_cao', str(bc['id']), 'x@gmail.com', {'bao_cao': bc['ten']})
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
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    ten = [b['ten'] for b in may_khach.get(duong, headers=xem).json()]
    assert ten == [TEN_BC[:-5] + ' (2).xlsx', TEN_BC]
    sk = [s for s in _su_kien(may_khach, xem) if s['doi_tuong'] == 'bao_cao']
    assert [s['du_lieu']['ten'] for s in sk] == [TEN_BC, TEN_BC[:-5] + ' (2).xlsx']


def test_danh_dau_ban_giao_khi_xuat_xong(phien, may_khach, app_thu, vao, du_lieu, kho):
    """CN-4: ô Đánh dấu đã bàn giao khi xuất xong → việc mang tham_so.ban_giao, lúc lưu báo cáo mọi hồ sơ BIEU 01 vào sổ bàn giao (người
    xếp việc, ngày hôm nay giờ Việt Nam, ghi chú gửi kèm); chưa đạt kiểm công thức / không có hồ sơ → không đánh dấu, ket_qua nói lý do."""
    from datetime import timedelta
    db, po = du_lieu
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    duong = f'/api/v1/phien-ocr/{po.id}/bao-cao'
    r = may_khach.post(duong, headers=sua, json={'ban_giao': {'ghi_chu': 'giao  VPĐK'}})
    assert r.status_code == 201, r.text
    assert r.json()['tham_so'] == {'bang': 'ra_soat.xlsx', 'tach_chua_dat': False, 'pham_vi': 'chua-ban-giao',
                                   'ban_giao': {'ngay': None, 'ghi_chu': 'giao  VPĐK'}}
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia()) == 'xong'
    hom_nay = datetime.now(timezone(timedelta(hours=7))).date().isoformat()
    kq = may_khach.get(f'/api/v1/viec/{r.json()["id"]}', headers=xem).json()['ket_qua']
    assert kq['ban_giao'] == {'so_ho_so': 2, 'ngay': hom_nay}
    bc = may_khach.get(duong, headers=xem).json()[0]
    assert (bc['ban_giao']['ngay'], bc['ban_giao']['ghi_chu'], bc['ban_giao']['so_ho_so']) == (hom_nay, 'giao VPĐK', 2)
    nd = phien.execute(select(M.User).where(M.User.email == 'a@gmail.com')).scalar_one()
    dong = phien.execute(select(M.Handover).where(M.Handover.bao_cao == bc['duong_dan'])).scalars().all()
    assert len(dong) == 2 and {(b.nguoi_dung_id, b.may) for b in dong} == {(nd.id, 'Máy chủ')}
    dd = select(func.count()).select_from(M.AuditLog).where(M.AuditLog.hanh_dong == 'danh_dau')
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'danh_dau', M.AuditLog.sau['bao_cao'].astext == bc['duong_dan'])).scalar_one()
    assert nk.nguoi_dung_id == nd.id and nk.sau['so_ho_so'] == 2
    so_dd = phien.execute(dd).scalar()
    # chưa đạt kiểm công thức / không có hồ sơ: không đánh dấu
    for chay, cau in ((_chay_gia(dat_kiem=False), bo_chay.MESSAGE_REMOVE_BG_NOT_YET_LAND), (_chay_gia(ho_so={}), bo_chay.MESSAGE_REMOVE_BG_NO_DOSSIER)):
        r = may_khach.post(duong, headers=sua, json={'pham_vi': 'tat-ca', 'ban_giao': {'ngay': '2026-11-20'}})
        assert r.status_code == 201, r.text
        assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
        assert may_khach.get(f'/api/v1/viec/{r.json()["id"]}', headers=xem).json()['ket_qua']['ban_giao'] == {'bo_qua': cau}
        assert may_khach.get(duong, headers=xem).json()[0]['ban_giao'] is None
    assert phien.execute(dd).scalar() == so_dd
    # không tích ô: như cũ, ket_qua không có ban_giao
    r = may_khach.post(duong, headers=sua, json={'pham_vi': 'tat-ca'})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia()) == 'xong'
    assert 'ban_giao' not in may_khach.get(f'/api/v1/viec/{r.json()["id"]}', headers=xem).json()['ket_qua']


def test_danh_dau_khi_xuat_xong_het_quyen_loi_va_chay_lai(phien, may_khach, app_thu, vao, du_lieu, kho, monkeypatch):
    """Kiểm chéo #920: người xếp việc bị thu quyền sửa trước khi việc chạy → không đánh dấu; danh_dau hỏng → báo cáo vẫn lưu (savepoint),
    ket_qua nói lý do; đánh dấu lại cùng báo cáo (việc chạy lại) thay dấu cũ, không nhân đôi."""
    db, po = du_lieu
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    duong = f'/api/v1/phien-ocr/{po.id}/bao-cao'
    nd = phien.execute(select(M.User).where(M.User.email == 'a@gmail.com')).scalar_one()
    # thu quyền sửa giữa lúc xếp và lúc chạy
    r = may_khach.post(duong, headers=sua, json={'ban_giao': {}})
    q = phien.execute(select(M.LocalityPermission).where(M.LocalityPermission.nguoi_dung_id == nd.id)).scalar_one()
    q.vai = 'xem'
    phien.commit()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia()) == 'xong'
    kq = may_khach.get(f'/api/v1/viec/{r.json()["id"]}', headers=xem).json()['ket_qua']
    assert kq['ban_giao'] == {'bo_qua': bo_chay.MESSAGE_REMOVE_BG_EXPIRED_PERMISSION} and may_khach.get(duong, headers=xem).json()[0]['ban_giao'] is None
    q.vai = 'sua'
    phien.commit()
    # mark hỏng: báo cáo vẫn lưu, sổ không đổi
    def hong(*a, **k):
        raise RuntimeError('giả')
    monkeypatch.setattr(SS, 'mark', hong)
    r = may_khach.post(duong, headers=sua, json={'pham_vi': 'tat-ca', 'ban_giao': {}})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia()) == 'xong'
    kq = may_khach.get(f'/api/v1/viec/{r.json()["id"]}', headers=xem).json()['ket_qua']
    assert kq['ban_giao'] == {'bo_qua': bo_chay.MESSAGE_REMOVE_BG_ERROR}
    ds = may_khach.get(duong, headers=xem).json()
    assert len(ds) == 2 and ds[0]['id'] == kq['bao_cao_id'] and ds[0]['ban_giao'] is None
    monkeypatch.undo()
    # đánh dấu lại cùng báo cáo hai lần: hai hồ sơ trong sổ, không bốn
    bc = phien.get(M.Report, kq['bao_cao_id'])
    v = phien.get(M.Job, r.json()['id'])
    for _ in range(2):
        assert bo_chay.self_handover(phien, bc, v, {})['so_ho_so'] == 2
        phien.commit()
    so = phien.execute(select(func.count()).select_from(M.Handover).where(M.Handover.bao_cao == bc.duong_dan)).scalar()
    assert so == 2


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
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'loi'
    loi = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()
    assert loi['trang_thai'] == 'loi' and loi['loi'].startswith('Còn 2 dòng chưa đạt chuẩn trong ra_soat.xlsx')
    assert loi['ket_qua']['nhat_ky'].startswith('BƯỚC 5\n✗ Còn 2 dòng')              # nhật ký Bước 5 còn lại để xem lý do
    assert may_khach.get(duong, headers=sua).json() == [] and phien.execute(select(func.count()).select_from(M.Report)).scalar() == 0
    # Bước 5 dừng vì lỗi chương trình (không có dòng ✗): câu cho người dùng chỉ nói chung, nhật ký (đã bỏ đường dẫn vùng tạm) nằm ở việc
    v3 = may_khach.post(duong, headers=sua, json={}).json()
    chay3 = _chay_gia(1, "BƯỚC 5\nTraceback (most recent call last):\nKeyError: 'files'\n")
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay3) == 'loi'
    loi3 = may_khach.get(f'/api/v1/viec/{v3["id"]}', headers=sua).json()
    assert 'không báo lý do' in loi3['loi'] and "KeyError: 'files'" in loi3['ket_qua']['nhat_ky']
    # phiên thiếu tổng kết Bước 4: việc lỗi kèm câu, không chạy script
    po.manifest = None
    phien.commit()
    v2 = may_khach.post(duong, headers=sua, json={}).json()                                     # việc trước đã kết thúc: xếp lại được
    chay2 = _chay_gia()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay2) == 'loi' and chay2.goi == []
    assert 'chưa có tổng kết Bước 4' in may_khach.get(f'/api/v1/viec/{v2["id"]}', headers=sua).json()['loi']


def test_buoc_5_khoa_dong_so_truoc_khi_phat_su_kien(phien, may_khach, app_thu, vao, du_lieu, kho, monkeypatch):
    """Giao dịch cuối của Bước 5 khóa dòng sổ (theo_doi.apply_from_file) TRƯỚC khóa sự kiện (dong_bo.emit của báo cáo) — cùng thứ tự tuyến
    sửa Sổ theo dõi (dong_bo.cap_nhat khóa dòng rồi mới phát); ngược lại thì hai bên giữ khóa ngược chiều nhau → khóa chết."""
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    thu_tu = []

    def build_file(_p, _db_id, duong):                     # giả: địa bàn có sổ — Bước 5 (giả) để nguyên file sổ của vùng tạm
        duong.parent.mkdir(parents=True, exist_ok=True)
        duong.write_bytes(b'so-gia')
        return {}

    def apply_from_file(*_a, **_kw):
        thu_tu.append('apply_from_file')
        return {'sua': 1, 'them': 0, 'giu_cua_nguoi_khac': 0}
    goc_phat = bo_chay.dong_bo.emit

    def phat(p, loai, doi_tuong, *a, **kw):
        thu_tu.append(doi_tuong)
        return goc_phat(p, loai, doi_tuong, *a, **kw)
    monkeypatch.setattr(bo_chay.TD, 'build_file', build_file)
    monkeypatch.setattr(bo_chay.TD, 'apply_from_file', apply_from_file)
    monkeypatch.setattr(bo_chay.dong_bo, 'emit', phat)
    may_khach.post(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=sua, json={})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia()) == 'xong'
    cuoi = thu_tu[thu_tu.index('apply_from_file'):]
    assert 'bao_cao' not in thu_tu[:thu_tu.index('apply_from_file')] and cuoi[:3] == ['apply_from_file', 'bao_cao', 'theo_doi'], thu_tu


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
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia(ho_so={})) == 'xong'
    bc = may_khach.get(duong, headers=sua).json()[0]
    assert may_khach.post(f'/api/v1/bao-cao/{bc["id"]}/ban-giao', headers=sua, json={}).status_code == 422
    for f in [p for p in kho.root.rglob('*') if p.is_file()]:
        f.unlink()
    r = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=sua)
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_tep'
    app_thu.state.file_store = None
    assert may_khach.post(duong, headers=sua, json={}).status_code == 503
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=sua).status_code == 503


def test_vung_tam_cot_vang_dien_gia_tri_may_doc_va_giu_thu_tu_bang_goc(phien, tmp_path):
    """Cột bảng gốc không có → bảng dựng lại điền giá trị máy đọc của JSON hồ sơ (Bước 5 không ghi "Người kiểm sửa … → (trống)", không
    xóa giá trị); dòng xếp theo thứ tự bảng gốc (thứ tự nhập, dòng thêm sau ở cuối) chứ không theo mã hồ sơ."""
    _, review = RS.error()
    db = M.Locality(ma='tinh_t/xa_r', ten_tinh='T', ten_xa='R')
    phien.add(db)
    phien.flush()
    thieu = {k: v for k, v in _dong('ZZ9#1', 'ZZ9', C='ZZ 9', H='NGƯỜI Z').items() if k not in ('AJ', 'AK', 'AL', 'D')}
    RS.import_table(phien, db, 'p', 'ra_soat.xlsx', [thieu, _dong('AA1#1', 'AA1', H='NGƯỜI A', AK=7.0)])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    po.manifest, po.tong_ket = {}, {}
    phien.add(M.Dossier(phien_ocr_id=po.id, ma='ZZ9', ket_qua={'ma_ho_so': 'ZZ9', 'rows': [
        {'C': 'ZZ 9', 'H': 'MÁY ĐỌC KHÁC', 'D': '2001-02-03', 'AJ': 'ONT', 'AK': 485.0, 'AL': 'Công nhận QSDĐ'}]}))
    phien.commit()
    tt = bo_chay.build_temp_area(phien, tmp_path / 'vt', po, db)
    doc = review.read_review(tt['dot'] / 'ra_soat.xlsx')
    assert [r['_id'] for r in doc] == ['ZZ9#1', 'AA1#1']                                       # thứ tự bảng gốc, không phải A → Z
    z = doc[0]
    assert (z['AJ'], z['AK'], z['AL'], z['D']) == ('ONT', 485.0, 'Công nhận QSDĐ', date(2001, 2, 3))   # cột vắng: giá trị máy đọc
    assert z['H'] == 'NGƯỜI Z' and doc[1]['AK'] == 7.0 and doc[1]['AJ'] == ''                  # cột có trong bảng: giá trị của bảng


# ------------------------------------------------------------------------------------------------------------ hồ sơ của bảng ↔ sổ bàn giao
def _dau_qua_file(phien, po, db, thu_muc, bang='ra_soat.xlsx'):
    """Dấu nội dung hồ sơ như Bước 5 tính: từ file xlsx của vùng tạm đọc lại bằng review.read_review."""
    _, bg, _ = SS.error()
    _, review = RS.error()
    return bg.content_fingerprints(review.read_review(bo_chay.build_temp_area(phien, thu_muc, po, db, bang)['dot'] / bang))


def test_ho_so_cua_bang_doi_chieu_so_ban_giao(phien, may_khach, vao, du_lieu, tmp_path):
    db, po = du_lieu
    _, bg, _ = SS.error()
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    duong = f'/api/v1/phien-ocr/{po.id}/ban-giao'
    d = may_khach.get(duong, headers=xem).json()
    assert d['bang'] == 'ra_soat.xlsx' and d['tong'] == {'ho_so': 2, 'ho_so_chua_kiem_het': 2, 'da_ban_giao': 0, 'cho_ban_giao': 1,
                                                        'sua_sau_ban_giao': 0, 'ma_sua': []}
    assert d['ho_so'] == [
        {'ma': 'HS1', 'so_dong': 3, 'da_kiem': 1, 'loai_bo': 1, 'chua_kiem': 1, 'tinh_trang': 'cho_ban_giao', 'bao_cao': '', 'ngay': '', 'ghi_chu': ''},
        {'ma': 'HS2', 'so_dong': 1, 'da_kiem': 0, 'loai_bo': 0, 'chua_kiem': 1, 'tinh_trang': 'chua_kiem', 'bao_cao': '', 'ngay': '', 'ghi_chu': ''}]
    # dấu tính thẳng từ CSDL phải bằng dấu Bước 5 tính từ file của vùng tạm (ngày, số, ô trống, dòng thêm tay)
    dau = bg.content_fingerprints(bo_chay.row_like_step5(phien, po, 'ra_soat.xlsx'))
    assert dau == _dau_qua_file(phien, po, db, tmp_path / 'vt1') and set(dau) == {'HS1', 'HS2'}
    # bàn giao HS1 (mã viết khác kiểu vẫn là một hồ sơ) với đúng dấu lúc xuất → Đã bàn giao kèm báo cáo, ngày, ghi chú
    SS.mark(phien, None, db.id, 'dot/ocr_thon_a/bao_cao/Moi.xlsx', {'hs1': {'phien': PHIEN_MAY, 'thon': 'Thôn A', 'dong': 1, 'dau': dau['HS1']}},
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
    _, bg, _ = SS.error()
    db = M.Locality(ma='tinh_t/xa_s', ten_tinh='T', ten_xa='S')
    phien.add(db)
    phien.flush()
    thieu = {k: v for k, v in _dong('ZZ9#1', 'ZZ9', C='ZZ 9', H='NGƯỜI Z', _trang_thai='Đã kiểm').items() if k not in ('AJ', 'AK', 'AL', 'D')}
    RS.import_table(phien, db, 'p', 'ra_soat.xlsx', [thieu, _dong('AA1#1', 'AA1', H='NGƯỜI A', AK=7.0, AA=100, D=date(2001, 2, 3))])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    po.manifest, po.tong_ket = {}, {}
    phien.add(M.Dossier(phien_ocr_id=po.id, ma='ZZ9', ket_qua={'ma_ho_so': 'ZZ9', 'rows': [
        {'C': 'ZZ 9', 'H': 'MÁY ĐỌC KHÁC', 'D': '2001-02-03', 'AJ': 'ONT', 'AK': 485.0, 'AL': 'Công nhận QSDĐ'}]}))
    phien.commit()
    dong = bo_chay.row_like_step5(phien, po, 'ra_soat.xlsx')
    assert (dong[0]['AJ'], dong[0]['AK'], dong[0]['D']) == ('ONT', 485.0, date(2001, 2, 3))      # cột vắng: giá trị máy đọc
    assert isinstance(dong[1]['AA'], float)                                                      # 100 → 100.0 như đọc lại từ xlsx
    assert bg.content_fingerprints(dong) == _dau_qua_file(phien, po, db, tmp_path / 'vt')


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
        cfg, _, _ = SS.error()
        p = thong_bao_kq.paths(cfg.paths(goc, ma_dia_ban))
        so_thay.append(json.loads(p.read_text(encoding='utf-8'))['cap'] if p.exists() else None)
        ma, log = _chay_gia()(goc, ma_dia_ban, ma_phien, bang, tham_so)
        td = cfg.batch_folder(ma_phien, batch_dir=cfg.paths(goc, ma_dia_ban)['BATCH_DIR'])
        (td['REPORT'] / thong_bao_kq.filename(TEN_BC)).write_bytes(b'PK-thong-bao-gia')
        f = td['LOG'] / (TEN_BC[:-5] + '_kiem.json')
        k = json.loads(f.read_text(encoding='utf-8'))
        so = len(so_thay)
        k['thong_bao'] = {'tep': thong_bao_kq.filename(TEN_BC), 'ho_so': 1, 'cap': [{'nam': 2026, 'so': so, 'ma': f'HS{so}', 'ngay': '2026-11-20'}]}
        f.write_text(json.dumps(k), encoding='utf-8')
        return ma, log

    r = may_khach.post(duong, headers=sua, json={'thong_bao': True, 'tb_so_dau': 5, 'tb_ngay': '2026-11-20'})
    assert r.status_code == 201 and r.json()['tham_so'] == {'bang': 'ra_soat.xlsx', 'tach_chua_dat': False, 'pham_vi': 'chua-ban-giao',
                                                            'thong_bao': True, 'tb_so_dau': 5, 'tb_ngay': '2026-11-20'}
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    bc = may_khach.get(duong, headers=sua).json()[0]
    assert bc['thong_bao'] == {'ten': thong_bao_kq.filename(TEN_BC), 'so_ho_so': 1, 'so': [1]}
    t = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/thong-bao', headers=sua)
    assert t.status_code == 200 and t.content == b'PK-thong-bao-gia' and 'ThongBao_KetQua_' in t.headers['content-disposition']
    may_khach.post(duong, headers=sua, json={'thong_bao': True})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    assert so_thay[0] is None and [c['so'] for c in so_thay[1]] == [1]                      # lần sau: sổ số dựng lại từ báo cáo đã cất
    # báo cáo không kèm thông báo → 404 có câu; thiếu quyền → 403
    may_khach.post(duong, headers=sua, json={})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia()) == 'xong'
    moi = may_khach.get(duong, headers=sua).json()[0]
    assert moi['thong_bao'] is None and may_khach.get(f'/api/v1/bao-cao/{moi["id"]}/thong-bao', headers=sua).status_code == 404
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/thong-bao', headers=vao('la@gmail.com')).status_code == 403
    assert may_khach.post(duong, headers=sua, json={'thong_bao': True, 'tb_so_dau': 0}).status_code == 422


def test_chay_buoc_5_truyen_co_thong_bao(monkeypatch, tmp_path):
    goi = []

    class Kq:
        returncode, stdout, stderr = 0, '', ''
    monkeypatch.setattr(bo_chay.subprocess, 'run', lambda lenh, **kw: goi.append(lenh) or Kq())
    bo_chay.run_step5(tmp_path, 'tinh_t/xa_p', 'ddk_thon_a', 'ra_soat.xlsx', {'thong_bao': True, 'tb_so_dau': 3, 'tb_ngay': '2026-11-20'})
    assert goi[-1][-5:] == ['--thong-bao', '--tb-so-dau', '3', '--tb-ngay', '2026-11-20']
    bo_chay.run_step5(tmp_path, 'tinh_t/xa_p', 'ddk_thon_a', 'ra_soat.xlsx', {})
    assert '--thong-bao' not in goi[-1]


# ------------------------------------------------------------------------------------------------------------ báo cáo gom "(cả xã)" (17/11/2026)
PHIEN_B, PHIEN_DDK = 'ocr_thon_b', 'ddk_thon_a'
MA_DON = 'CHUACOGIAY_01234_7_8'


def _them_phien(phien, db, ma, don_vi, dong, loai=None):
    """Thêm một phiên Bước 4 đã xong (tổng kết + bảng ra_soat.xlsx + JSON hồ sơ của các mã trong bảng)."""
    RS.import_table(phien, db, ma, 'ra_soat.xlsx', dong)
    po = phien.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == db.id, M.OcrSession.ma == ma)).scalar_one()
    po.manifest, po.tong_ket = {'don_vi': don_vi, 'files': [], **({'loai': loai} if loai else {})}, {'ho_so': 1, 'pdf_hop_le': 1}
    for hs in dict.fromkeys([d['_ma_ho_so'] for d in dong]):
        phien.add(M.Dossier(phien_ocr_id=po.id, ma=hs, ket_qua={'ma_ho_so': hs, 'rows': []}))
    phien.commit()
    return po


@pytest.fixture
def ca_xa(phien, du_lieu):
    """du_lieu (Thôn A: ocr_thon_a 4 dòng) + phiên OCR của Thôn B (2 dòng) + phiên đơn ĐKĐĐ của Thôn A (1 dòng)."""
    db, po = du_lieu
    po_b = _them_phien(phien, db, PHIEN_B, 'Thôn B', [
        _dong('HS5#1', 'HS5', C='BB 500500', D=date(2010, 1, 2), H='LÊ VĂN GIẢ', I='012345678902', J=date(1980, 3, 4), _trang_thai='Đã kiểm'),
        _dong('HS6#1', 'HS6', C='BB 600600', _trang_thai='Loại bỏ')])
    po_d = _them_phien(phien, db, PHIEN_DDK, 'Thôn A', [
        _dong(f'{MA_DON}#1', MA_DON, C=MA_DON, H='PHẠM THỊ GIẢ', I='012345678903', J=date(1975, 5, 6), T='7', U='8', _trang_thai='Đã kiểm')], loai='DDK')
    return db, po, po_b, po_d


def test_gom_ca_xa_kem_don_mot_bao_cao(phien, may_khach, app_thu, vao, ca_xa, kho):
    """(cả xã) + Kèm đơn ĐKĐĐ: một việc cho cả địa bàn, vùng tạm có đủ ba phiên, Bước 5 nhận danh sách phiên theo thứ tự giao diện trên
    máy dựng (ocr_<thôn>… rồi ddk_<thôn>…); báo cáo gắn địa bàn + các phiên đã gom, tải về và đánh dấu bàn giao như báo cáo một phiên."""
    db, po, po_b, po_d = ca_xa
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    duong = f'/api/v1/dia-ban/{db.id}/bao-cao-gom'
    d = may_khach.get(duong, headers=xem).json()
    assert d['bao_cao'] == [] and [t['ten'] for t in d['thon']] == ['Thôn A', 'Thôn B']
    a, b = d['thon']
    assert (a['ocr']['id'], a['ocr']['ma'], a['ddk']['ma'], b['ocr']['ma'], b['ddk']) == (po.id, PHIEN_MAY, PHIEN_DDK, PHIEN_B, None)

    def so(x):
        return {k: x[k] for k in ('tong', 'da_kiem', 'chua_kiem', 'loai_bo', 'ho_so', 'ho_so_chua_kiem_het', 'cho_ban_giao')}
    assert so(a['ocr']) == {'tong': 4, 'da_kiem': 1, 'chua_kiem': 2, 'loai_bo': 1, 'ho_so': 2, 'ho_so_chua_kiem_het': 2, 'cho_ban_giao': 1}
    assert so(b['ocr']) == {'tong': 2, 'da_kiem': 1, 'chua_kiem': 0, 'loai_bo': 1, 'ho_so': 2, 'ho_so_chua_kiem_het': 0, 'cho_ban_giao': 1}
    assert so(a['ddk']) == {'tong': 1, 'da_kiem': 1, 'chua_kiem': 0, 'loai_bo': 0, 'ho_so': 1, 'ho_so_chua_kiem_het': 0, 'cho_ban_giao': 1}
    assert a['ocr']['loi'] == '' and a['ocr']['canh_bao'] == ''
    # xếp việc: không gắn một phiên, khóa trùng theo địa bàn
    r = may_khach.post(duong, headers=sua, json={'kem_ddk': True, 'tach_chua_dat': True})
    assert r.status_code == 201, r.text
    v = r.json()
    assert (v['loai'], v['phien_ocr_id'], v['khoa_trung'], v['dia_ban_id']) == ('bao_cao', None, 'bao_cao:gom', db.id)
    assert v['tham_so'] == {'cac_phien': [PHIEN_MAY, PHIEN_B, PHIEN_DDK], 'kem_ddk': True, 'tach_chua_dat': True, 'pham_vi': 'chua-ban-giao'}
    assert may_khach.post(duong, headers=sua, json={}).status_code == 409                       # địa bàn đang có việc gom
    assert may_khach.post(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=sua, json={}).status_code == 201     # báo cáo riêng một phiên: việc khác
    chay = _chay_gia()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    assert chay.goi[0] == ('tinh_t/xa_p', [PHIEN_MAY, PHIEN_B, PHIEN_DDK], 'ra_soat.xlsx', v['tham_so'])
    assert chay.dong == {PHIEN_MAY: 4, PHIEN_B: 2, PHIEN_DDK: 1}                                # vùng tạm: bảng của cả ba phiên, đủ dòng
    xong = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=xem).json()
    assert xong['trang_thai'] == 'xong' and xong['ket_qua']['ten'] == TEN_BC
    # báo cáo gom: của địa bàn, không của riêng phiên nào
    ds = may_khach.get(duong, headers=xem).json()['bao_cao']
    assert len(ds) == 1 and ds[0]['id'] == xong['ket_qua']['bao_cao_id']
    bc = ds[0]
    assert (bc['ten'], bc['duong_dan'], bc['phien_ocr_id'], bc['cac_phien'], bc['so_ho_so']) == (
        TEN_BC, f'bao_cao_ocr/{TEN_BC}', None, [PHIEN_MAY, PHIEN_B, PHIEN_DDK], 2)
    assert may_khach.get(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=xem).json() == []
    luu = phien.execute(select(M.Report)).scalar_one()
    assert luu.dia_ban_id == db.id and luu.phien_ocr_id is None and luu.kiem['phien'] == [PHIEN_MAY, PHIEN_B, PHIEN_DDK]
    assert luu.kiem['ra_soat'] == [f'{m}/ra_soat.xlsx' for m in (PHIEN_MAY, PHIEN_B, PHIEN_DDK)]  # không giữ đường dẫn vùng tạm
    t = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/tai', headers=xem)
    assert t.status_code == 200 and t.content == b'PK-bao-cao-gia' and TEN_BC in t.headers['content-disposition']
    # đánh dấu bàn giao: tên trong sổ là bao_cao_ocr/<tên> như giao diện trên máy; phiên của từng hồ sơ lấy từ file kiểm
    g = may_khach.post(f'/api/v1/bao-cao/{bc["id"]}/ban-giao', headers=sua, json={'ngay': '2026-11-17'})
    assert g.status_code == 200 and g.json() == {'bao_cao': f'bao_cao_ocr/{TEN_BC}', 'ngay': '2026-11-17', 'so_ho_so': 2}
    d = may_khach.get(duong, headers=xem).json()
    assert d['bao_cao'][0]['ban_giao']['so_ho_so'] == 2 and d['thon'][0]['ocr']['da_ban_giao'] == 2
    theo_ma = {x.ma_ho_so: x.phien for x in SS.read_ledger(phien, db.id)}
    assert (theo_ma['HS1'], theo_ma['HS2']) == (PHIEN_MAY, PHIEN_DDK)
    # việc một phiên xếp lúc nãy vẫn chạy như trước, báo cáo vào danh sách của phiên
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong' and chay.goi[1][1] == PHIEN_MAY
    assert [x['duong_dan'] for x in may_khach.get(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=xem).json()] == [f'dot/{PHIEN_MAY}/bao_cao/{TEN_BC}']
    assert len(may_khach.get(duong, headers=xem).json()['bao_cao']) == 1


def test_gom_chon_thon_va_du_lieu_sai(phien, may_khach, app_thu, vao, ca_xa, kho):
    db, po, po_b, po_d = ca_xa
    sua, xem, la = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'}), vao('la@gmail.com')
    duong = f'/api/v1/dia-ban/{db.id}/bao-cao-gom'
    assert may_khach.post(duong, headers=xem, json={}).status_code == 403 and may_khach.get(duong, headers=la).status_code == 403
    assert may_khach.get(duong).status_code == 401 and may_khach.get('/api/v1/dia-ban/999999/bao-cao-gom', headers=sua).status_code == 404
    assert may_khach.post(duong, headers=sua, json={'thon': []}).status_code == 422
    r = may_khach.post(duong, headers=sua, json={'thon': ['Thôn A', 'Thôn Lạ']})
    assert r.status_code == 422 and 'Thôn Lạ chưa OCR xong' in r.json()['loi']
    assert r.json()['loi'] == 'Thôn Lạ chưa OCR xong (hoặc không có trong danh sách thôn) — bỏ khỏi báo cáo gom.'
    db.cau_hinh = {**(db.cau_hinh or {}), 'dia_chi_2_cap': {'xa_moi': 'Phường P', 'tinh_moi': 'Tỉnh T', 'xa_cu': []}}      # phường: TDP
    phien.commit()
    r = may_khach.post(duong, headers=sua, json={'thon': []})
    assert r.json()['loi'] == 'Bước 5 cần chọn phiên Bước 4 — chọn ít nhất một TDP'
    r = may_khach.post(duong, headers=sua, json={'thon': ['Thôn A', 'Thôn Lạ']})
    assert r.json()['loi'] == 'Thôn Lạ chưa OCR xong (hoặc không có trong danh sách TDP) — bỏ khỏi báo cáo gom.'
    db.cau_hinh = {k: v for k, v in db.cau_hinh.items() if k != 'dia_chi_2_cap'} or None
    phien.commit()
    assert may_khach.post(duong, headers=sua, json={'pham_vi': 'la'}).status_code == 422
    # không kèm đơn: chỉ phiên OCR của các thôn chọn, theo thứ tự chọn
    v = may_khach.post(duong, headers=sua, json={'thon': ['Thôn B', 'Thôn A'], 'thong_bao': True, 'tb_so_dau': 4}).json()
    assert v['tham_so'] == {'cac_phien': [PHIEN_B, PHIEN_MAY], 'kem_ddk': False, 'tach_chua_dat': False, 'pham_vi': 'chua-ban-giao',
                            'thong_bao': True, 'tb_so_dau': 4, 'tb_ngay': None}
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=sua).status_code == 200
    # một thôn, không kèm đơn → việc của riêng phiên đó (báo cáo của thôn, như giao diện trên máy)
    v1 = may_khach.post(duong, headers=sua, json={'thon': ['Thôn B']}).json()
    assert (v1['phien_ocr_id'], v1['khoa_trung']) == (po_b.id, f'bao_cao:{po_b.id}')
    assert v1['tham_so'] == {'bang': 'ra_soat.xlsx', 'tach_chua_dat': False, 'pham_vi': 'chua-ban-giao'}
    # một thôn + kèm đơn → gom hai phiên của thôn đó
    v2 = may_khach.post(duong, headers=sua, json={'thon': ['Thôn A'], 'kem_ddk': True}).json()
    assert v2['tham_so']['cac_phien'] == [PHIEN_MAY, PHIEN_DDK] and v2['phien_ocr_id'] is None
    # phiên bị xóa sau khi xếp việc: việc lỗi kèm câu, không chạy Bước 5
    phien.delete(po_d)
    phien.commit()
    chay = _chay_gia()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'              # việc một phiên của Thôn B
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'loi' and len(chay.goi) == 1
    assert f'Phiên {PHIEN_DDK} không còn trên máy chủ' in may_khach.get(f'/api/v1/viec/{v2["id"]}', headers=sua).json()['loi']
    # phiên thiếu bảng ra_soat.xlsx: GET báo ở phiên đó, POST từ chối gom nó; thôn chưa OCR xong (thiếu tổng kết) không có phiên
    phien.execute(M.ReviewRow.__table__.delete().where(M.ReviewRow.phien_ocr_id == po_b.id))
    phien.commit()
    d = may_khach.get(duong, headers=xem).json()
    assert d['thon'][0]['ddk'] is None and 'chưa có bảng ra_soat.xlsx' in d['thon'][1]['ocr']['loi'] and 'tong' not in d['thon'][1]['ocr']
    r = may_khach.post(duong, headers=sua, json={})
    assert r.status_code == 422 and f'Phiên {PHIEN_B} chưa có bảng rà soát' in r.json()['loi']
    po_b.tong_ket = None
    phien.commit()
    assert may_khach.get(duong, headers=xem).json()['thon'][1]['ocr'] is None
    r = may_khach.post(duong, headers=sua, json={'thon': ['Thôn B']})
    assert r.status_code == 422 and 'Thôn B chưa OCR xong' in r.json()['loi']
    app_thu.state.file_store = None
    assert may_khach.post(duong, headers=sua, json={}).status_code == 503


def test_gom_phien_dang_ep_chay_lai_chi_bao(phien, may_khach, vao, ca_xa, kho):
    """Phiên đang có việc OCR Ép chạy lại: không chặn xuất (Bước 5 đọc một bản chụp — như báo cáo một phiên), hộp báo cáo nói rõ."""
    db, po, po_b, _ = ca_xa
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    phien.add(M.Job(dia_ban_id=db.id, phien_ocr_id=po_b.id, loai='ocr', khoa_trung=f'ocr:{PHIEN_B}', tham_so={'ghi_de': True}))
    phien.commit()
    d = may_khach.get(f'/api/v1/dia-ban/{db.id}/bao-cao-gom', headers=sua).json()
    assert 'Ép chạy lại' in d['thon'][1]['ocr']['canh_bao'] and d['thon'][0]['ocr']['canh_bao'] == '' and d['thon'][1]['ocr']['tong'] == 2
    assert may_khach.post(f'/api/v1/dia-ban/{db.id}/bao-cao-gom', headers=sua, json={}).status_code == 201


def test_chay_buoc_5_nhieu_phien_mot_dot(monkeypatch, tmp_path):
    """Báo cáo gom: một --dot nhiều mã, không --ra-soat — đúng tham số ui/core/commands.py dựng cho "(cả xã)" + Kèm đơn ĐKĐĐ."""
    goi = []

    class Kq:
        returncode, stdout, stderr = 0, '', ''
    monkeypatch.setattr(bo_chay.subprocess, 'run', lambda lenh, **kw: goi.append(lenh) or Kq())
    cac = ['ocr_thon_a', 'ocr_thon_b', 'ddk_thon_a']
    bo_chay.run_step5(tmp_path, 'tinh_t/xa_p', cac, 'ra_soat.xlsx', {'tach_chua_dat': True, 'pham_vi': 'tat-ca', 'thong_bao': True})
    assert goi[-1][4:] == ['--dot', *cac, '--khong-cap-nhat-so', '--tach-chua-dat', '--ke-ca-da-ban-giao', '--thong-bao']
    SS.error()
    from core import commands
    _, args, _ = commands.build_argv(5, {'batch_ids': cac, 'tach_chua_dat': True, 'pham_vi': 'tat-ca', 'thong_bao': True})
    assert sorted(a for a in goi[-1][4:] if a != '--khong-cap-nhat-so') == sorted(args)        # cùng tham số bản trên máy dựng


def test_gom_chay_buoc_5_that_so_dong_bao_cao(phien, may_khach, app_thu, vao, ca_xa, kho, monkeypatch, capsys):
    """Chạy Bước 5 THẬT (trong tiến trình test, không gọi LibreOffice — như tests/test_thon.py) trên vùng tạm của việc gom: BIEU 01 có
    đúng các dòng đạt chuẩn của cả ba phiên, dòng đơn ĐKĐĐ cùng báo cáo, file kiểm ghi đủ phiên; báo cáo một phiên vẫn ra riêng."""
    import importlib
    import io
    import sys

    import openpyxl
    db, po, po_b, po_d = ca_xa
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    hs1 = phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id, M.Dossier.ma == 'HS1')).scalar_one()
    hs1.ket_qua = {'ma_ho_so': 'HS1', 'rows': [{'_id': 'HS1#1', '_ma_ho_so': 'HS1', 'C': 'AB 400400'}]}   # dòng máy đọc như Bước 4 ghi
    phien.commit()
    config, _, _ = SS.error()
    b5 = importlib.import_module('5_export_ocr_report')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)

    def chay(goc, ma_dia_ban, ma_phien, bang, tham_so):
        cu = config.DATA_ROOT, config.TEMPLATE_ROOT, config.LOCALITY
        cac = [ma_phien] if isinstance(ma_phien, str) else list(ma_phien)
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', ma_dia_ban, '--dot', *cac, '--khong-cap-nhat-so',
                                          *(['--tach-chua-dat'] if tham_so.get('tach_chua_dat') else []), *bo_chay.SCOPE[tham_so['pham_vi']]])
        config.set_locality(ma_dia_ban, root=goc, root_template=config.PROJECT_ROOT)
        capsys.readouterr()
        try:
            b5.main()
            ma = 0
        except SystemExit as e:
            ma = 1
            print(e)
        finally:
            config.set_locality(cu[2], root=cu[0], root_template=cu[1])
        return ma, capsys.readouterr().out

    v = may_khach.post(f'/api/v1/dia-ban/{db.id}/bao-cao-gom', headers=sua, json={'kem_ddk': True, 'tach_chua_dat': True}).json()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong', may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()
    bc = may_khach.get(f'/api/v1/dia-ban/{db.id}/bao-cao-gom', headers=sua).json()['bao_cao'][0]
    luu = phien.execute(select(M.Report)).scalar_one()
    k = luu.kiem
    assert k['phien'] == [PHIEN_MAY, PHIEN_B, PHIEN_DDK] and bc['cac_phien'] == k['phien'] and bc['ten'].startswith('BaoCao_ThuThap_OCR_xa_p_')
    # dòng đạt chuẩn: HS5 (Thôn B) + đơn (Thôn A); HS1#1 có mã trong danh sách đã làm → không xuất; còn lại chưa kiểm / loại bỏ
    assert (k['dong'], bc['so_dong'], sorted(k['ho_so'])) == (2, 2, sorted(['HS5', MA_DON])), k
    assert (k['ho_so']['HS5']['phien'], k['ho_so']['HS5']['thon'], k['ho_so'][MA_DON]['phien']) == (PHIEN_B, 'Thôn B', PHIEN_DDK)
    ws = openpyxl.load_workbook(io.BytesIO(kho.open_file(phien.get(M.FileRecord, luu.tep_id).sha256).read_bytes()))['BIEU 01']   # kho tệp: file không đuôi
    cot_c = [c for (c,) in ws.iter_rows(min_col=3, max_col=3, values_only=True) if c in ('BB 500500', MA_DON, 'AB 400400', 'XX 1')]
    assert cot_c == ['BB 500500', MA_DON]
    log = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()['ket_qua']['nhat_ky']
    assert f'Gom 3 phiên: {PHIEN_MAY}, {PHIEN_B}, {PHIEN_DDK}' in log
    # một phiên như cũ: báo cáo của riêng Thôn B, không vào danh sách gom
    may_khach.post(f'/api/v1/phien-ocr/{po_b.id}/bao-cao', headers=sua, json={'tach_chua_dat': True, 'pham_vi': 'tat-ca'})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    mot = may_khach.get(f'/api/v1/phien-ocr/{po_b.id}/bao-cao', headers=sua).json()
    assert len(mot) == 1 and (mot[0]['so_dong'], mot[0]['cac_phien']) == (1, [])
    assert mot[0]['duong_dan'].startswith(f'dot/{PHIEN_B}/bao_cao/BaoCao_ThuThap_OCR_thon_b_')
    assert len(may_khach.get(f'/api/v1/dia-ban/{db.id}/bao-cao-gom', headers=sua).json()['bao_cao']) == 1


# ------------------------------------------------------------------------------------------------------------ xuất kèm hồ sơ GCN / GT (17/11/2026)
def _them_pdf(phien, kho, tmp_path, po, tep):
    """PDF của hồ sơ như lệnh nhap-ho-so đưa lên sau Bước 4: nội dung vào kho tệp, tên file vào ho_so_tep, một mục 'ok' trong manifest
    của phiên. tep: {mã hồ sơ: [tên file]} (hồ sơ chưa có thì tạo) → {(mã, tên file): nội dung}."""
    from ocr import ingest
    nd, files = {}, list((po.manifest or {}).get('files') or [])
    for ma, ds in tep.items():
        hs = phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id, M.Dossier.ma == ma)).scalar()
        if hs is None:
            hs = M.Dossier(phien_ocr_id=po.id, ma=ma, ket_qua={'ma_ho_so': ma, 'rows': []})
            phien.add(hs)
            phien.flush()
        for ten in ds:
            noi_dung = f'%PDF-giả {po.ma} / {ma} / {ten}'.encode('utf-8')
            f = tmp_path / 'nguon.pdf'
            f.write_bytes(noi_dung)
            sha256, co, _ = kho.import_file(f)
            t = M.FileRecord(sha256=sha256, co=co)
            phien.add(t)
            phien.flush()
            phien.add(M.DossierFile(ho_so_id=hs.id, ten=ten, tep_id=t.id, so_trang=1))
            files.append({'ten_file': ten, 'duong_dan': f'{ingest.dossier_folder_name(ma)}\\{ten}', 'sha256': sha256, 'kich_thuoc': co,
                          'ma_ho_so': ma, 'loai': 'GT' if '- GT' in ten else 'GCN', 'trang_thai': 'ok'})
            nd[(ma, ten)] = noi_dung
    po.manifest = {**(po.manifest or {}), 'files': files}
    phien.commit()
    return nd


@pytest.fixture
def thu_muc_tam(tmp_path, monkeypatch):
    """Thư mục tạm của hệ thống trỏ vào một thư mục riêng của test: vùng tạm của việc dựng trong đó, việc kết thúc thì phải trống."""
    d = tmp_path / 'tam'
    d.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(d))
    return d


def _zip(noi_dung):
    z = zipfile.ZipFile(io.BytesIO(noi_dung))
    return {n: z.read(n) for n in z.namelist()}


def _sha256(noi_dung):
    return hashlib.sha256(noi_dung).hexdigest()


def _nguyen_ven(kho, nd):
    """Tệp trong kho còn nguyên sau khi vùng tạm bị xóa (liên kết cứng đã gỡ hết, nội dung không đổi)."""
    for noi_dung in nd.values():
        f = kho.open_file(_sha256(noi_dung))
        assert f.read_bytes() == noi_dung and os.stat(f).st_nlink == 1


def test_xuat_kem_ho_so_keo_pdf_cat_danh_sach_tai_zip(phien, may_khach, app_thu, vao, du_lieu, kho, tmp_path, thu_muc_tam, monkeypatch):
    """xuat_ho_so: vùng tạm có sẵn PDF của hồ sơ có dòng Đã kiểm ở đúng chỗ manifest ghi (Bước 5 giả kiểm rồi chép như Bước 5 thật);
    máy chủ chỉ cất danh sách file, ZIP dựng lúc tải — qua tuyến có đăng nhập và qua vé (12 giờ, dùng nhiều lần, tải tiếp bằng Range);
    vùng tạm dọn cả khi lỗi."""
    db, po = du_lieu
    cfg, _, _ = SS.error()
    sua, xem, la = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'}), vao('la@gmail.com')
    duong = f'/api/v1/phien-ocr/{po.id}/bao-cao'
    # HS1 có dòng Đã kiểm (2 file, một file đã mất khỏi kho); HS2 chỉ có dòng Chưa kiểm; một mục manifest máy chủ chưa từng nhận tệp
    nd = _them_pdf(phien, kho, tmp_path, po, {'HS1': ['HS1 - GCN.pdf', 'HS1 - GT.pdf'], 'HS2': ['HS2 - GCN.pdf']})
    po.manifest = {**po.manifest, 'files': po.manifest['files'] + [
        {'ten_file': 'HS1 - GCN (2).pdf', 'duong_dan': 'HS1\\HS1 - GCN (2).pdf', 'ma_ho_so': 'HS1', 'loai': 'GCN', 'trang_thai': 'ok'},
        {'ten_file': 'x.pdf', 'duong_dan': '..\\..\\HS1\\HS1 - GCN.pdf', 'ma_ho_so': 'HS1', 'loai': 'GCN', 'trang_thai': 'ok'}]}
    phien.commit()
    kho.open_file(_sha256(nd.pop(('HS1', 'HS1 - GT.pdf')))).unlink()
    assert may_khach.post(duong, headers=sua, json={'xuat_ho_so': 'tat_ca'}).status_code == 422
    # cỡ ước lượng theo Phạm vi: chỉ hồ sơ có dòng Đã kiểm, theo tệp máy chủ đang giữ (kể cả tệp kho vừa mất — bảng ho_so_tep còn ghi)
    co_hs1 = sum(len(f'%PDF-giả {po.ma} / HS1 / {t}'.encode('utf-8')) for t in ('HS1 - GCN.pdf', 'HS1 - GT.pdf'))
    uoc = may_khach.get(f'/api/v1/phien-ocr/{po.id}/ban-giao', headers=xem).json()['ho_so_kem']
    assert uoc == {'chua-ban-giao': {'so_tep': 2, 'co': co_hs1}, 'tat-ca': {'so_tep': 2, 'co': co_hs1}, 'sua-sau-ban-giao': {'so_tep': 0, 'co': 0}}

    thay = []

    def chay(goc, ma_dia_ban, ma_phien, bang, tham_so, chep=True, ma_thoat=0):
        """Bước 5 giả: xem PDF nào đang có trong ho_so/ của vùng tạm, chép chúng vào <tên báo cáo>_ho_so/ (cách 'chung')."""
        td = cfg.batch_folder(ma_phien, batch_dir=cfg.paths(goc, ma_dia_ban)['BATCH_DIR'])
        co = sorted(p for p in td['DOSSIER'].rglob('*.pdf'))
        thay.append({p.relative_to(td['DOSSIER']).as_posix(): p.read_bytes() for p in co})
        if ma_thoat:
            return ma_thoat, '✗ Bước 5 dừng'
        ma, log = _chay_gia()(goc, ma_dia_ban, ma_phien, bang, tham_so)
        dich = td['REPORT'] / (TEN_BC[:-5] + '_ho_so')
        if chep:
            dich.mkdir()
            for p in co:
                (dich / p.name).write_bytes(p.read_bytes())
        f = td['LOG'] / (TEN_BC[:-5] + '_kiem.json')
        k = json.loads(f.read_text(encoding='utf-8'))
        k['xuat_ho_so'] = {'cach': 'chung', 'thu_muc': str(dich), 'ho_so': len(co) and 1, 'file': len(co) if chep else 0, 'thieu': 1,
                           'ho_so_khong_file': 0, 'theo_c': 0, 'khong_c': 0}
        f.write_text(json.dumps(k), encoding='utf-8')
        return ma, log

    v = may_khach.post(duong, headers=sua, json={'xuat_ho_so': 'chung'}).json()
    assert v['tham_so'] == {'bang': 'ra_soat.xlsx', 'tach_chua_dat': False, 'pham_vi': 'chua-ban-giao', 'xuat_ho_so': 'chung'}
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    # vùng tạm lúc Bước 5 chạy: đúng một file — của HS1, ở <thư mục hồ sơ>/<tên file>; không có HS2 (chưa kiểm), file mất, đường dẫn lạ
    assert thay == [{'HS1/HS1 - GCN.pdf': nd[('HS1', 'HS1 - GCN.pdf')]}]
    assert list(thu_muc_tam.iterdir()) == []                                                    # vùng tạm (kể cả bản chép) đã xóa
    _nguyen_ven(kho, nd)
    xong = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()
    bc = may_khach.get(duong, headers=xem).json()[0]
    goi = {'ten': TEN_BC[:-5] + '_ho_so.zip', 'cach': 'chung', 'so_ho_so': 1, 'so_tep': 1, 'co': len(nd[('HS1', 'HS1 - GCN.pdf')]),
           'thieu_tep': 1, 'ho_so_khong_tep': 0}
    assert bc['ho_so_kem'] == goi and xong['ket_qua']['ho_so_kem'] == goi
    luu = phien.execute(select(M.Report)).scalar_one()
    assert 'thu_muc' not in luu.kiem['xuat_ho_so'] and str(thu_muc_tam) not in json.dumps(luu.kiem)    # không giữ đường dẫn vùng tạm
    # tải có đăng nhập (quyền xem như tải báo cáo): ZIP dựng từ kho tệp, mọi file dưới <tên báo cáo>_ho_so/
    t = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/ho-so', headers=xem)
    assert t.status_code == 200 and t.headers['content-type'] == 'application/zip' and '_ho_so.zip' in t.headers['content-disposition']
    assert _zip(t.content) == {f'{TEN_BC[:-5]}_ho_so/HS1 - GCN.pdf': nd[('HS1', 'HS1 - GCN.pdf')]}
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/ho-so', headers=la).status_code == 403
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/ho-so').status_code == 401
    # vé tải: không cần header đăng nhập, dùng được nhiều lần trong 12 giờ; quyền kiểm lại mỗi lần dùng
    d_ve = f'/api/v1/bao-cao/{bc["id"]}/ho-so/ve-tai'
    assert may_khach.post(d_ve, headers=la).status_code == 403 and may_khach.post(d_ve).status_code == 401
    ve = may_khach.post(d_ve, headers=xem).json()
    assert ve['duong'].startswith('/api/v1/tai-zip-ho-so/') and (ve['ten'], ve['het_han_giay']) == (goi['ten'], 12 * 3600)
    t = may_khach.get(ve['duong'])
    ca, etag = t.content, t.headers['etag']
    assert t.status_code == 200 and list(_zip(ca)) == [f'{TEN_BC[:-5]}_ho_so/HS1 - GCN.pdf'] and ve['co'] == len(ca)
    assert (t.headers['content-length'], t.headers['accept-ranges']) == (str(len(ca)), 'bytes') and etag.startswith('"')
    assert may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/ho-so', headers=xem).content == ca                # cùng báo cáo → cùng từng byte
    # tải tiếp (như Chrome / Edge "Tiếp tục": Range + If-Range; như curl -C -: chỉ Range) từ giữa đầu mục, ranh giới, giữa tệp, danh mục
    for a in (1, 29, 30, 30 + len(f'{TEN_BC[:-5]}_ho_so/HS1 - GCN.pdf'.encode()), len(ca) // 2, len(ca) - 23, len(ca) - 1):
        for h in ({'Range': f'bytes={a}-', 'If-Range': etag}, {'Range': f'bytes={a}-'}):
            r = may_khach.get(ve['duong'], headers=h)
            assert r.status_code == 206 and r.headers['content-range'] == f'bytes {a}-{len(ca) - 1}/{len(ca)}' and ca[:a] + r.content == ca
            assert r.headers['etag'] == etag and r.headers['content-length'] == str(len(ca) - a)
    r = may_khach.get(ve['duong'], headers={'Range': 'bytes=10-', 'If-Range': '"ban-khac"'})              # gói đã khác: tải lại cả gói
    assert r.status_code == 200 and r.content == ca
    r = may_khach.get(ve['duong'], headers={'Range': f'bytes={len(ca)}-'})
    assert r.status_code == 416 and r.headers['content-range'] == f'bytes */{len(ca)}'
    assert may_khach.get('/api/v1/tai-zip-ho-so/ve-khong-co').status_code == 404
    # nhật ký: mỗi lượt bắt đầu từ byte 0 một dòng (tuyến có đăng nhập ×2, vé ×1, If-Range khác ×1), lần tải tiếp không ghi
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tai_zip', M.AuditLog.doi_tuong == 'bao_cao')).scalars().all()
    assert len(nk) == 4 and nk[0].sau['goi'] == goi['ten'] and nk[0].sau['so_tep'] == 1 and nk[2].sau['byte'] == len(ca)
    # kiểm chéo 24/11/2026: liên kết lộ ra, người khác (IP khác) xin Range từ byte 1 — trước đây tải trọn gói (byte 0 là 'P' của 'PK')
    # mà không để lại dòng nào. Nay IP chưa có dòng cho báo cáo này thì ghi một dòng (kèm IP, byte đầu); cùng IP tải tiếp thì không ghi
    monkeypatch.setattr(bao_mat, 'INFO_PROXY', bao_mat.INFO_PROXY | {'testclient'})        # trong tiến trình: tin X-Forwarded-For như Caddy
    for _ in range(2):
        r = may_khach.get(ve['duong'], headers={'Range': 'bytes=1-', 'X-Forwarded-For': '203.0.113.9'})
        assert r.status_code == 206 and b'P' + r.content == ca
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tai_zip', M.AuditLog.doi_tuong == 'bao_cao')
                       .order_by(M.AuditLog.id)).scalars().all()
    assert len(nk) == 5 and (nk[-1].sau['ip'], nk[-1].sau['tu_byte'], nk[-1].nguoi_dung_id) == ('203.0.113.9', 1, nk[2].nguoi_dung_id)
    # vé hết hạn / người bị khóa / bị thu quyền → 404 có câu bảo bấm Hồ sơ lại
    nguoi_xem = phien.query(M.User).filter_by(email='x@gmail.com').one()
    ve2, ve3 = (may_khach.post(d_ve, headers=xem).json() for _ in range(2))
    phien.execute(M.DownloadTicket.__table__.update().where(M.DownloadTicket.bam == VT._ticket_hash(ve2['duong'].rsplit('/', 1)[1]))
                  .values(het_han_luc=datetime(2026, 11, 1, tzinfo=timezone.utc)))
    phien.commit()
    r = may_khach.get(ve2['duong'])
    assert r.status_code == 404 and 'hết hạn' in r.json()['loi'] and 'Hồ sơ' in r.json()['loi']
    assert may_khach.get(ve3['duong'], headers={'Range': 'bytes=5-'}).status_code == 206
    nguoi_xem.khoa = True
    phien.commit()
    r = may_khach.get(ve3['duong'], headers={'Range': 'bytes=5-'})
    assert r.status_code == 404 and 'Hồ sơ' in r.json()['loi']
    nguoi_xem.khoa = False
    phien.commit()
    assert may_khach.get(ve3['duong'], headers={'Range': 'bytes=5-'}).status_code == 206
    phien.execute(M.LocalityPermission.__table__.delete().where(M.LocalityPermission.nguoi_dung_id == nguoi_xem.id))
    phien.commit()
    assert may_khach.get(ve3['duong'], headers={'Range': 'bytes=5-'}).status_code == 404         # vừa bị thu quyền: vé hết dùng
    assert len(phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tai_zip')).scalars().all()) == 5
    # Bước 5 không chép được file nào → báo cáo vẫn có, không có gói; tải → 404 có câu
    may_khach.post(duong, headers=sua, json={'xuat_ho_so': 'theo-ho-so', 'pham_vi': 'tat-ca'})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, lambda *a: chay(*a, chep=False)) == 'xong'
    moi = may_khach.get(duong, headers=sua).json()[0]
    assert moi['ho_so_kem'] is None and moi['id'] != bc['id']
    r = may_khach.get(f'/api/v1/bao-cao/{moi["id"]}/ho-so', headers=sua)
    assert r.status_code == 404 and 'không xuất kèm hồ sơ' in r.json()['loi']
    assert may_khach.post(f'/api/v1/bao-cao/{moi["id"]}/ho-so/ve-tai', headers=sua).status_code == 404
    # không xin xuất kèm: không kéo PDF nào vào vùng tạm
    may_khach.post(duong, headers=sua, json={'pham_vi': 'tat-ca'})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, lambda *a: chay(*a, chep=False)) == 'xong' and thay[-1] == {}
    # Bước 5 lỗi / bộ chạy hỏng giữa chừng / đĩa không đủ chỗ: việc lỗi, vùng tạm vẫn được dọn, tệp kho còn nguyên
    v1 = may_khach.post(duong, headers=sua, json={'xuat_ho_so': 'chung'}).json()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, lambda *a: chay(*a, ma_thoat=1)) == 'loi' and len(thay[-1]) == 1
    assert may_khach.get(f'/api/v1/viec/{v1["id"]}', headers=sua).json()['loi'] == 'Bước 5 dừng'

    def hong(*a):
        raise RuntimeError('hỏng giữa chừng')
    may_khach.post(duong, headers=sua, json={'xuat_ho_so': 'chung'})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, hong) == 'loi'
    v3 = may_khach.post(duong, headers=sua, json={'xuat_ho_so': 'chung'}).json()
    monkeypatch.setattr(bo_chay.shutil, 'disk_usage', lambda d: types.SimpleNamespace(free=10 * 1024 * 1024))
    da_chay = len(thay)
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'loi' and len(thay) == da_chay
    assert 'không đủ chỗ trống để xuất kèm hồ sơ GCN/GT' in may_khach.get(f'/api/v1/viec/{v3["id"]}', headers=sua).json()['loi']
    assert list(thu_muc_tam.iterdir()) == []
    _nguyen_ven(kho, nd)
    # file danh sách mất khỏi kho → 404 có câu
    for f in [p for p in kho.root.rglob('*') if p.is_file()]:
        f.unlink()
    r = may_khach.get(f'/api/v1/bao-cao/{bc["id"]}/ho-so', headers=sua)
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_tep'


class _DriveCham:
    """Drive giả của FileStore (24/11/2026): mỗi lần tải mất `cham` giây; nhớ số lần tải cùng lúc nhiều nhất và tệp đã tải."""

    def __init__(self, tep, cham=0.05):
        self.tep, self.cham, self.dang, self.nhieu_nhat, self.da_tai = tep, cham, 0, 0, []
        self.khoa = threading.Lock()

    def download(self, file_id, destination, expected_sha256=None):
        with self.khoa:
            self.dang += 1
            self.nhieu_nhat = max(self.nhieu_nhat, self.dang)
        time.sleep(self.cham)
        Path(destination).write_bytes(self.tep[file_id])
        with self.khoa:
            self.dang -= 1
            self.da_tai.append(file_id)


def _kho_roi_dem(thu_muc, so_roi=8):
    """Kho có Drive giả: `so_roi` tệp đã rời bộ đệm (chỉ còn trên Drive), 2 tệp còn trên đĩa, 1 tệp không còn ở đâu; một tệp cần ở hai
    chỗ → (kho, drive, can, goc vùng tạm, nội dung theo sha256)."""
    dr = _DriveCham({})
    kho = FileStore(thu_muc / 'kho', drive=lambda: dr)
    goc, nd, can = thu_muc / 'vt', {}, []
    thu_muc.mkdir()
    for i in range(so_roi + 2):
        f = thu_muc / f'nguon{i}.pdf'
        f.write_bytes(f'%PDF-giả {i}'.encode() * (i + 1))
        sha256, co, _ = kho.import_file(f)
        nd[sha256] = f.read_bytes()
        kho.write_stamp(sha256, f'id{i}')
        dr.tep[f'id{i}'] = nd[sha256]
        if i < so_roi:
            kho.path_of(sha256).unlink()
        can.append((goc / f'HS{i}' / f'HS{i} - GCN.pdf', sha256, co))
    can.append((goc / 'HS0b' / 'HS0b - GCN.pdf', can[0][1], can[0][2]))      # cùng nội dung với HS0, chỗ khác
    can.append((goc / 'HSx' / 'HSx - GT.pdf', 'f' * 64, 99))                 # không còn trong kho lẫn Drive
    return kho, dr, can, goc, nd


def test_keo_pdf_tai_song_song_bao_tien_do_kiem_cho(tmp_path, monkeypatch):
    """24/11/2026 — báo cáo cả xã kèm hồ sơ cần 4.493 tệp, tải lần lượt từ Drive hơn 2 giờ mà trang báo "mất liên lạc": kéo tải
    SO_LUONG_KEO tệp cùng lúc, báo "lấy hồ sơ GCN/GT từ kho: i/N tệp" (N = số tệp khác nhau), kiểm chỗ trống tính cả phần phải tải về,
    bao ném lỗi (việc bị hủy) thì thôi tải phần còn lại."""
    kho, dr, can, goc, nd = _kho_roi_dem(tmp_path / 'a')
    tong = sum(co for _, _, co in can)
    tai = sum({sha: co for _, sha, co in can if not kho.path_of(sha).is_file()}.values())
    # chỗ trống đủ cho bản chép của Bước 5 nhưng không đủ cho phần tải về (cùng đĩa) → lỗi trước khi tải gì
    monkeypatch.setattr(bo_chay.shutil, 'disk_usage', lambda d: types.SimpleNamespace(free=tong + tai + bo_chay.FALLBACK_LAND - 1))
    with pytest.raises(bo_chay.CannotRun, match='không đủ chỗ trống'):
        bo_chay.pull_pdf(kho, goc, can)
    assert dr.da_tai == []
    monkeypatch.setattr(bo_chay.shutil, 'disk_usage', lambda d: types.SimpleNamespace(free=tong + tai + bo_chay.FALLBACK_LAND))
    monkeypatch.setattr(bo_chay, 'INTERVAL_REPORT_SECONDS', 0)
    bao = []
    bo_chay.pull_pdf(kho, goc, can, bao.append)
    assert 1 < dr.nhieu_nhat <= bo_chay.COUNT_PULL and len(dr.da_tai) == 8                    # tải song song, mỗi tệp một lần
    assert bao == [f'lấy hồ sơ GCN/GT từ kho: {i}/11 tệp' for i in range(12)]
    for dich, sha256, _ in can[:-1]:
        assert dich.read_bytes() == nd[sha256]
    assert not can[-1][0].exists()                                                               # tệp không còn ở đâu: bỏ, Bước 5 tự báo
    # việc bị hủy giữa chừng (bao ném ApiError ở lần báo thứ ba): dừng, không tải hết
    kho, dr, can, goc, _ = _kho_roi_dem(tmp_path / 'b')
    monkeypatch.setattr(bo_chay, 'COUNT_PULL', 1)

    def huy(cau):
        bao.append(cau)
        if len(bao) == 3:
            raise ApiError(409, V.LOST_JOB, 'mất việc')
    bao.clear()
    with pytest.raises(ApiError):
        bo_chay.pull_pdf(kho, goc, can, huy)
    assert len(bao) == 3 and len(dr.da_tai) < 8


@pytest.mark.nhieu_ket_noi
def test_lam_bao_cao_kem_ho_so_bao_tien_do_gia_han_dung_khi_huy(phien, may_khach, app_thu, vao, du_lieu, kho, tmp_path, thu_muc_tam,
                                                                monkeypatch):
    """Việc Bước 5 kèm hồ sơ: lúc kéo PDF báo tiến độ + gia hạn thuê, ngay trước Bước 5 gia hạn thêm một lần với câu "dựng báo cáo
    Excel" (máy chủ thấy việc còn sống, trang không báo "ngừng giữa chừng"); bị hủy lúc đang kéo → dừng, không chạy Bước 5, vùng tạm dọn."""
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    _them_pdf(phien, kho, tmp_path, po, {'HS1': ['HS1 - GCN.pdf', 'HS1 - GT.pdf']})
    nha_may, goc_gia_han, gia_han, trong_buoc_5 = app_thu.state.session_factory, bo_chay.V.extend_lease, [], []

    def ghi_gia_han(p, thiet_bi_id, id_, lan_nhan, **kw):
        gia_han.append((kw['notice'], kw['lease_seconds']))
        return goc_gia_han(p, thiet_bi_id, id_, lan_nhan, **kw)
    monkeypatch.setattr(bo_chay.V, 'extend_lease', ghi_gia_han)
    gia = _chay_gia()

    def chay(goc, ma_dia_ban, ma_phien, bang, tham_so):
        with nha_may() as p:
            v = p.execute(select(M.Job).where(M.Job.loai == bo_chay.JOB_KIND)).scalar_one()
            trong_buoc_5.append((v.trang_thai, v.thong_bao, v.han_thue > p.execute(select(func.now())).scalar()))
        return gia(goc, ma_dia_ban, ma_phien, bang, tham_so)

    v = may_khach.post(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=sua, json={'xuat_ho_so': 'chung'}).json()
    assert lam_viec.run_one_job(nha_may, kho, chay) == 'xong'
    assert gia_han == [('lấy hồ sơ GCN/GT từ kho: 0/2 tệp', bo_chay.LEASE_SECONDS), ('lấy hồ sơ GCN/GT từ kho: 2/2 tệp', bo_chay.LEASE_SECONDS),
                       (bo_chay.MESSAGE_RUN_STEP5, bo_chay.LEASE_SECONDS)]
    assert trong_buoc_5 == [('dang_lam', bo_chay.MESSAGE_RUN_STEP5, True)]
    assert may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()['trang_thai'] == 'xong'

    # bị hủy (nút Hủy ở bảng việc) lúc đang kéo hồ sơ: lần gia hạn kế nhận 409 mat_viec → dừng, Bước 5 không chạy
    def huy_roi_gia_han(p, thiet_bi_id, id_, lan_nhan, **kw):
        assert may_khach.post(f'/api/v1/viec/{id_}/huy', headers=sua).status_code == 200
        return ghi_gia_han(p, thiet_bi_id, id_, lan_nhan, **kw)
    monkeypatch.setattr(bo_chay.V, 'extend_lease', huy_roi_gia_han)
    v2 = may_khach.post(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=sua, json={'xuat_ho_so': 'chung'}).json()
    assert lam_viec.run_one_job(nha_may, kho, chay) == 'mat_viec'
    assert len(trong_buoc_5) == 1 and list(thu_muc_tam.iterdir()) == []
    assert may_khach.get(f'/api/v1/viec/{v2["id"]}', headers=sua).json()['trang_thai'] == 'huy'


def test_sigterm_giua_buoc_5_tra_viec_ve_hang_nhan_lai_ngay(phien, may_khach, app_thu, vao, du_lieu, kho, thu_muc_tam):
    """KT-4 (c): SIGTERM (systemd dừng / khởi động lại banin-tho) tới lúc Bước 5 đang chạy — qua đúng bộ nhận tín hiệu của
    `python -m trung_tam.lam_viec` (dat_tin_hieu): thân việc không bắt nó thành "lỗi", vùng tạm dọn, việc về hàng `cho` NGAY (không treo
    "đang làm" tới hết thuê 30 phút), lượt nhận kế làm lại từ đầu; tín hiệu thứ hai trong lúc trả việc bị bỏ qua."""
    import signal

    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    nha_may = app_thu.state.session_factory
    v = may_khach.post(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=sua, json={}).json()
    ten = [t for t in ('SIGTERM', 'SIGBREAK') if hasattr(signal, t)]
    cu = {t: signal.getsignal(getattr(signal, t)) for t in ten}
    trong_luc = []

    def chay(goc, *a):
        trong_luc.append(any(goc.iterdir()))                    # vùng tạm đã dựng
        signal.raise_signal(signal.SIGTERM)
        raise AssertionError('không tới đây')
    try:
        lam_viec.set_signal()
        with pytest.raises(lam_viec.Stop):
            lam_viec.run_one_job(nha_may, kho, chay)
        assert signal.getsignal(signal.SIGTERM) is signal.SIG_IGN          # tín hiệu thứ hai không cắt ngang lúc trả việc
    finally:
        for t, h in cu.items():
            signal.signal(getattr(signal, t), h)
    assert trong_luc == [True] and list(thu_muc_tam.iterdir()) == []
    sau = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()
    assert (sau['trang_thai'], sau['han_thue'], sau['lan_nhan'], sau['thong_bao'], sau['loi']) == ('cho', None, 1, V.STOP_MESSAGE, None)
    chay2 = _chay_gia()
    assert lam_viec.run_one_job(nha_may, kho, chay2) == 'xong' and len(chay2.goi) == 1
    xong = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()
    assert (xong['trang_thai'], xong['lan_nhan']) == ('xong', 2)


def test_chay_buoc_5_truyen_co_xuat_ho_so(monkeypatch, tmp_path):
    """--xuat-ho-so <cách>: cùng tham số ui/core/commands.py dựng cho ô Xuất kèm hồ sơ GCN/GT của bản trên máy."""
    goi = []

    class Kq:
        returncode, stdout, stderr = 0, '', ''
    monkeypatch.setattr(bo_chay.subprocess, 'run', lambda lenh, **kw: goi.append(lenh) or Kq())
    SS.error()
    from core import commands
    for ts, cac in (({'xuat_ho_so': 'theo-ho-so', 'tach_chua_dat': True}, ['ocr_thon_a']),
                    ({'xuat_ho_so': 'chung', 'pham_vi': 'tat-ca'}, ['ocr_thon_a', 'ocr_thon_b', 'ddk_thon_a'])):
        bo_chay.run_step5(tmp_path, 'tinh_t/xa_p', cac if len(cac) > 1 else cac[0], 'ra_soat.xlsx', ts)
        assert goi[-1][goi[-1].index('--xuat-ho-so') + 1] == ts['xuat_ho_so']
        _, args, _ = commands.build_argv(5, {'batch_ids': cac, **ts})
        assert sorted(a for a in goi[-1][4:] if a != '--khong-cap-nhat-so') == sorted(args)
    bo_chay.run_step5(tmp_path, 'tinh_t/xa_p', 'ocr_thon_a', 'ra_soat.xlsx', {'xuat_ho_so': 'khong'})
    assert '--xuat-ho-so' not in goi[-1]


@pytest.fixture
def buoc_5_that(monkeypatch, capsys):
    """bo_chay.chay_buoc_5 THẬT, chỉ thay tiến trình con bằng chạy Bước 5 ngay trong tiến trình test (không LibreOffice — như
    tests/test_thon.py) với ĐÚNG dòng lệnh và môi trường chay_buoc_5 dựng → danh sách tham số của các lần chạy."""
    config, _, _ = SS.error()
    b5 = importlib.import_module('5_export_ocr_report')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    goi = []

    def run(lenh, env, **kw):
        goi.append(lenh[4:])
        cu = config.DATA_ROOT, config.TEMPLATE_ROOT, config.LOCALITY
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', env['GTDD_DIA_BAN'], *lenh[4:]])
        config.set_locality(env['GTDD_DIA_BAN'], root=Path(env[config.DATA_ROOT_ENV]), root_template=config.PROJECT_ROOT)
        capsys.readouterr()
        try:
            b5.main()
            ma = 0
        except SystemExit as e:
            ma = 1
            print(e)
        finally:
            config.set_locality(cu[2], root=cu[0], root_template=cu[1])
        return types.SimpleNamespace(returncode=ma, stdout=capsys.readouterr().out, stderr='')
    monkeypatch.setattr(bo_chay.subprocess, 'run', run)
    return goi


def test_xuat_kem_ho_so_buoc_5_that_gom_va_mot_phien(phien, may_khach, app_thu, vao, ca_xa, kho, tmp_path, thu_muc_tam, buoc_5_that):
    """Bước 5 THẬT xếp và đặt tên file: báo cáo gom ba phiên "Mỗi hồ sơ một thư mục" (hồ sơ GCN theo mã, đơn ĐKĐĐ theo cột C) và báo
    cáo một phiên "Chung một thư mục" — ZIP tải về có đúng các file đó với đúng nội dung; hồ sơ đã làm / loại bỏ không có trong gói."""
    db, po, po_b, po_d = ca_xa
    _, bg, _ = SS.error()
    sua, xem = vao('a@gmail.com', quyen={db.id: 'sua'}), vao('x@gmail.com', quyen={db.id: 'xem'})
    hs1 = phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id, M.Dossier.ma == 'HS1')).scalar_one()
    hs1.ket_qua = {'ma_ho_so': 'HS1', 'rows': [{'_id': 'HS1#1', '_ma_ho_so': 'HS1', 'C': 'AB 400400'}]}   # dòng máy đọc như Bước 4 ghi
    phien.commit()
    nd = {**_them_pdf(phien, kho, tmp_path, po, {'HS1': ['HS1 - GCN.pdf']}),                    # Đã kiểm nhưng có trong danh sách đã làm
          **_them_pdf(phien, kho, tmp_path, po_b, {'HS5': ['HS5 - GCN.pdf', 'HS5 - GT.pdf'], 'HS6': ['HS6 - GCN.pdf']}),     # HS6: Loại bỏ
          **_them_pdf(phien, kho, tmp_path, po_d, {MA_DON: [f'{MA_DON} - GCN.pdf', f'{MA_DON} - GT.pdf']})}
    co = {k: len(v) for k, v in nd.items()}
    d_gom = f'/api/v1/dia-ban/{db.id}/bao-cao-gom'
    # cỡ ước lượng của từng phiên trong hộp (cả xã)
    a, b = may_khach.get(d_gom, headers=xem).json()['thon']
    co_b = co[('HS5', 'HS5 - GCN.pdf')] + co[('HS5', 'HS5 - GT.pdf')]
    assert a['ocr']['ho_so_kem']['chua-ban-giao'] == {'so_tep': 1, 'co': co[('HS1', 'HS1 - GCN.pdf')]} and a['ddk']['ho_so_kem']['tat-ca']['so_tep'] == 2
    assert b['ocr']['ho_so_kem'] == {'chua-ban-giao': {'so_tep': 2, 'co': co_b}, 'tat-ca': {'so_tep': 2, 'co': co_b},
                                     'sua-sau-ban-giao': {'so_tep': 0, 'co': 0}}
    # --- báo cáo gom, mỗi hồ sơ một thư mục
    v = may_khach.post(d_gom, headers=sua, json={'kem_ddk': True, 'tach_chua_dat': True, 'xuat_ho_so': 'theo-ho-so'}).json()
    assert v['tham_so']['xuat_ho_so'] == 'theo-ho-so'
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho) == 'xong', may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()
    assert buoc_5_that[-1] == ['--dot', PHIEN_MAY, PHIEN_B, PHIEN_DDK, '--khong-cap-nhat-so', '--tach-chua-dat', '--xuat-ho-so', 'theo-ho-so']
    assert list(thu_muc_tam.iterdir()) == []
    _nguyen_ven(kho, nd)
    bc = may_khach.get(d_gom, headers=xem).json()['bao_cao'][0]
    goc = bc['ten'][:-5] + '_ho_so'
    mong = {f'{goc}/HS5/HS5 - GCN.pdf': nd[('HS5', 'HS5 - GCN.pdf')], f'{goc}/HS5/HS5 - GT.pdf': nd[('HS5', 'HS5 - GT.pdf')],
            f'{goc}/{MA_DON}/{MA_DON}-GCN.pdf': nd[(MA_DON, f'{MA_DON} - GCN.pdf')], f'{goc}/{MA_DON}/{MA_DON}-GT.pdf': nd[(MA_DON, f'{MA_DON} - GT.pdf')]}
    assert bc['ho_so_kem'] == {'ten': f'{goc}.zip', 'cach': 'theo-ho-so', 'so_ho_so': 2, 'so_tep': 4, 'co': sum(len(x) for x in mong.values()),
                               'thieu_tep': 0, 'ho_so_khong_tep': 0}
    ve = may_khach.post(f'/api/v1/bao-cao/{bc["id"]}/ho-so/ve-tai', headers=xem).json()
    assert _zip(may_khach.get(ve['duong']).content) == mong
    log = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=sua).json()['ket_qua']['nhat_ky']
    assert 'Chép 4 file GCN/GT của 2 hồ sơ (mỗi hồ sơ một thư mục)' in log and '2 bộ đơn ĐKĐĐ' not in log and '1 bộ đơn ĐKĐĐ + CCCD' in log
    # --- một phiên (Thôn B), chung một thư mục, Phạm vi Tất cả
    may_khach.post(f'/api/v1/phien-ocr/{po_b.id}/bao-cao', headers=sua, json={'tach_chua_dat': True, 'pham_vi': 'tat-ca', 'xuat_ho_so': 'chung'})
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho) == 'xong'
    assert buoc_5_that[-1] == ['--dot', PHIEN_B, '--khong-cap-nhat-so', '--tach-chua-dat', '--xuat-ho-so', 'chung', '--ke-ca-da-ban-giao']
    mot = may_khach.get(f'/api/v1/phien-ocr/{po_b.id}/bao-cao', headers=xem).json()[0]
    goc = mot['ten'][:-5] + '_ho_so'
    assert mot['ho_so_kem']['cach'] == 'chung' and mot['ho_so_kem']['so_tep'] == 2
    assert _zip(may_khach.get(f'/api/v1/bao-cao/{mot["id"]}/ho-so', headers=xem).content) == {
        f'{goc}/HS5 - GCN.pdf': nd[('HS5', 'HS5 - GCN.pdf')], f'{goc}/HS5 - GT.pdf': nd[('HS5', 'HS5 - GT.pdf')]}
    assert list(thu_muc_tam.iterdir()) == []
    # --- HS5 đã bàn giao rồi bị sửa (dấu khác): ước lượng theo Phạm vi đổi theo
    SS.mark(phien, None, db.id, f'dot/{PHIEN_B}/bao_cao/X.xlsx', {'HS5': {'phien': PHIEN_B, 'thon': 'Thôn B', 'dong': 1, 'dau': 'zzzz'}},
                date(2026, 11, 17), '')
    phien.commit()
    uoc = may_khach.get(f'/api/v1/phien-ocr/{po_b.id}/ban-giao', headers=xem).json()['ho_so_kem']
    assert (uoc['chua-ban-giao']['so_tep'], uoc['tat-ca']['so_tep'], uoc['sua-sau-ban-giao']) == (0, 2, {'so_tep': 2, 'co': co_b})
