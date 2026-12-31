"""Ghi sổ theo dõi nền đi thẳng trên CSDL (trung_tam/so_nen._luot_thang, 22/11/2026) phải ra ĐÚNG như đường cũ (vùng tạm xlsx + script Bước
5 thật trong tiến trình con, TRUNG_TAM_SO_NEN_CU=1): chạy cùng một chuỗi việc trên cùng một dữ liệu giả bằng hai đường, so bảng
theo_doi_thua, kết quả việc (tóm tắt, số dòng sửa / thêm, nhật ký của lượt), nhật ký máy chủ và sự kiện."""

import os
import subprocess
import sys
import unicodedata
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import delete, select, text, update

from trung_tam import lam_viec, so_nen
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam.kho_tep import FileStore

from .http_that import don_bang, kiem_csdl_thu
from .test_quan_tri_rust import GOC, _nhi_phan

GCN, DDK = 'ocr_thon_a', 'ddk_thon_a'
BANG, BANG_2 = 'ra_soat.xlsx', 'ra_soat_moi_20261101_080000.xlsx'
QUY_DOI = {'xa_moi': 'Xã P', 'thon_xa_cu': {'Thôn A': 'Đan Giả'}, 'xa_cu': [
    {'ten': 'Cẩm Giả', 'to_tu': 1, 'to_den': 129, 'cong': 0}, {'ten': 'Vũ Giả', 'to_tu': 1, 'to_den': 47, 'cong': 129},
    {'ten': 'Đan Giả', 'to_tu': 1, 'to_den': 74, 'cong': 176}]}
DU = {'C': 'AB 400400', 'D': date(2003, 10, 6), 'H': 'NGUYỄN VĂN GIẢ', 'I': '012345678901', 'J': date(1974, 11, 2)}


def _dong(_id, trang_thai='Đã kiểm', **kw):
    _, review = RS.error()
    ma = _id.split('#')[0]
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': trang_thai, '_ghi_chu_kiem': '', '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '',
              '_rel': 'Chủ trên GCN', '_issues': '', '_yellow': set()})
    r.update(kw)
    return r


def _json(dong, gt=True, bo=()):
    """Dòng bảng → dòng máy đọc trong JSON hồ sơ (Bước 4): ngày dạng chữ; `bo`: cột máy không đọc được (người kiểm điền)."""
    r = {k: v.isoformat() if isinstance(v, date) else v for k, v in dong.items() if not k.startswith('_') and k not in bo and v != ''}
    return {**r, '_id': dong['_id'], '_ma_ho_so': dong['_ma_ho_so'], '_file_gcn': dong['_file_gcn'],
            '_file_gt': f'{dong["_ma_ho_so"]}-GT.pdf' if gt else ''}


def _dong_so(khoa, chu='', xa='Xã Cẩm Giả', **kw):
    _, T = TD.error()
    to, thua = khoa.split('_')
    return {'Mã tờ-thửa': khoa, 'Xã 2 cấp': 'Xã P', 'Xã 3 cấp': xa, 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua, 'Loại đất': 'Đất ở',
            'Mã loại đất': 'ONT', 'Diện tích': '86.3', 'Thông tin chủ': chu, 'Sheet nguồn': 'Đất ở - Có chủ', **T.DEFAULTS, **kw}


@pytest.fixture
def du_lieu(phien):
    return _dung_du_lieu(phien)


def _dung_du_lieu(phien):
    _, T = TD.error()
    _, _, da_lam = SS.error()
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234', cau_hinh={'ma_xa': '01234', 'quy_doi_to': QUY_DOI})
    phien.add(db)
    phien.flush()
    phien.add(M.Hamlet(dia_ban_id=db.id, ten='Thôn A', thu_tu=0, thon_cu={'Cũ B': ['1']}))
    ocr = {'Sheet nguồn': T.SHEET_OCR, 'Tình trạng cấp GCN': 'Đã cấp', T.COLLECTED_GCN: T.COLLECTED_GCN}
    TD.import_ledger(phien, db, {
        T.TRACKER_SHEET: [
            _dong_so('12_34', 'Nguyễn Văn Giả'), _dong_so('47_5', 'Trần Thị Giả', **{'Diện tích': '1182'}),
            _dong_so('12_35', 'Nguyễn Văn Giả', **{T.DOSSIER_GCN: 'KHÁC 1', T.SESSION_GCN: 'ocr_b'}),
            _dong_so('12_36', **{T.COLLECTED_GCN: 'Không áp dụng'}),
            _dong_so('134_6', 'Lê Văn Khác', 'Xã Vũ Giả', **{'Ghi chú': 'ghi tay'}),
            _dong_so('181_7', 'Chủ Cũ', 'Xã Đan Giả'), _dong_so('12_37', 'Phạm Văn Giả'), _dong_so('12_38', 'Phạm Văn Giả'),
            _dong_so('12_39', 'Phạm Thị Trùng', **{T.DOSSIER_GCN: 'HS20', T.SESSION_GCN: 'ocr_cu', T.COLLECTED_GCN: T.COLLECTED_GCN, T.FILENAME_GCN: 'tay.pdf'}),
            _dong_so('12_40', 'Vũ Thị Giả'), _dong_so('12_41', **{T.DKDD_FORM: 'CHUACOGIAY_01234_9_9', T.COLLECTED_CCCD: T.COLLECTED_CCCD}),
            _dong_so('12_42', 'Nguyễn Văn Giả', 'Xã Vũ Giả'), _dong_so('12_43'), _dong_so('12_44'), _dong_so('12_45', **{T.COLLECTED_GCN: ''})],
        T.OCR_SHEET: [
            _dong_so('250_1', **ocr, **{T.DOSSIER_GCN: 'HS12', T.SESSION_GCN: 'ocr_cu', 'Ghi chú': 'Thêm từ hồ sơ'}),
            _dong_so('250_2', **ocr, **{T.DOSSIER_GCN: 'HS99', T.SESSION_GCN: 'ocr_cu'})]})
    dl = da_lam.DoneList('Bieu 1.xlsx', 'BIEU 01')
    for d in ({'dong': 5, 'ma': 'HS 09', 'to_thua': '12_43', 'chu': 'A', 'dia_chi': 'Thôn A'},
              {'dong': 6, 'ma': '', 'to_thua': '12_44', 'chu': None, 'dia_chi': None}):
        if d['ma']:
            dl.code.setdefault(da_lam.key_code(d['ma']), []).append(d)
        dl.sheet_parcel.setdefault(d['to_thua'], []).append(d)
    SS.import_done(phien, db, dl)

    thua = {'T': '12', 'V': '12', 'AA': 86.3, 'Z': 'ONT', 'X': 'Thôn A, xã Cẩm Giả, huyện H'}
    gcn = [
        _dong('HS01#1', **DU, **thua, U='34', W='34'),                                            # khớp sổ, có GCN + GT
        _dong('HS02#1', **DU, **{**thua, 'T': '300', 'V': '300', 'U': '1', 'W': '1'}),            # thửa mới, hai người, trùng tên trong sổ
        _dong('HS02#2', **{**DU, 'H': 'NGƯỜI KHÔNG CÓ TRONG SỔ', 'J': date(1980, 1, 1)}, **{**thua, 'T': '300', 'V': '300', 'U': '1', 'W': '1'}),
        _dong('HS03#1', **DU, **thua, U='37', W='37'), _dong('HS03#2', 'Chưa kiểm', **DU, **thua, U='37', W='37'),      # còn dòng chưa kiểm
        _dong('HS04#1', 'Loại bỏ', **DU, **thua, U='38', W='38'), _dong('HS04#2', **DU, **thua, U='38', W='38'),
        _dong('HS05#1', **DU, **thua, U='35', W='35'),                                            # ô mã đã có mã khác
        _dong('HS06#1', **DU, **thua, U='36', W='36'),                                            # sổ ghi Không áp dụng
        _dong('HS07#1', **{**DU, 'C': 'AB 7'}, T='5', U='6', AA=100.5, X='Xóm X, xã Vũ Giả, huyện H'),       # V/W trống → quy đổi 134; chủ + diện tích khác sổ
        _dong('HS08#1', **DU, T='5', U='7', X='Thôn A'),                                          # xã cũ mặc định của thôn → 181
        _dong('HS08#2', **DU, T='Mảnh', U='', X='Thôn A'),                                        # không ra tờ / thửa
        _dong('HS 09#1', **DU, **thua, U='43', W='43'),                                           # trong danh sách đã làm
        _dong('HS10#1', **DU, **thua, U='44', W='44'),                                            # thửa UBND đã rà: vẫn ghi
        _dong('HS11#tay1', **DU, **thua, U='45', W='45', AY='Loại 4'),                            # dòng thêm tay
        _dong('HS11#1', **DU, **thua, U='45', W='45'),                                            # ID máy, không có JSON
        _dong('HS12#1', **{**DU, 'C': 'AB 12'}, **{**thua, 'V': '250', 'W': '1', 'U': '1'}),      # đã ở HỒ SƠ OCR, cùng mã, phiên mới
        _dong('HS13#1', **{**DU, 'J': ''}, **thua, U='35', W='35'),                               # thiếu J
        _dong('HS14#1', **{**DU, 'H': 'PHẠM VĂN GIẢ'}, **thua, U='34', W='34'),                   # cùng thửa với HS01
        _dong('HS15#1', **{**DU, 'H': unicodedata.normalize('NFD', 'TRẦN THỊ GIẢ')}, T='47', U='5', V='047', W='5', AA='1182'),
        _dong('HS16#1', **DU, T='300a', U='2', V='300a', W='2', X='Xóm Y, xã Lạ', Z='CLN'),       # thửa mới, tờ có chữ, không diện tích
        _dong('HS17#1', **{**DU, 'J': '1980'}, **thua, U='38', W='38'),                           # J chỉ có năm
        _dong('HS18#1', **DU, **{**thua, 'T': '301', 'V': '301', 'U': '9', 'W': '9', 'X': 'xã Vũ Giả'}),
        _dong('HS20#1', **{**DU, 'H': 'PHẠM THỊ TRÙNG'}, **thua, U='39', W='39'),                 # cùng mã, phiên mới, tên file đã nhập tay
        _dong('HS21#1', 'Chưa kiểm', C='XX 1', V='47', W='5'),
        _dong('HS22#1', 'Loại bỏ', **DU, **thua, U='42', W='42')]
    for d in gcn[8:9]:                                                                             # bảng cũ: không có cột AJ…AZ
        for c in ('AJ', 'AK', 'AL', 'AZ'):
            d.pop(c)
    RS.import_table(phien, db, GCN, BANG, gcn)
    don = {'I': '012345678901', 'J': date(1974, 11, 2), 'H': 'VŨ THỊ GIẢ', 'AY': 'Loại 5', 'X': 'Thôn A, xã Cẩm Giả'}
    RS.import_table(phien, db, GCN, BANG_2, [
        _dong('HS21#1', **DU, V='47', W='5', T='47', U='5', AA=90.0), _dong('HS06#1', 'Chưa kiểm'),
        _dong('HS23#1', **DU, **{**thua, 'V': '302', 'T': '302', 'U': '3', 'W': '3'}),
        _dong('CHUACOGIAY_01234_302_3#1', **don, C='CHUACOGIAY_01234_302_3', T='302', U='3')])           # đơn của thửa vừa thêm trong cùng lượt
    ddk = [_dong(f'CHUACOGIAY_01234_{ma}#{n}', **{**don, **them}, C=f'CHUACOGIAY_01234_{to}_{thua_}', T=to, U=thua_) for ma, n, to, thua_, them in (
        ('12_40', 1, '12', '40', {}), ('12_42', 1, '12', '42', {}), ('12_42', 2, '999', '1', {}),       # đơn hai thửa, một thửa không có trong sổ
        ('12_41', 1, '12', '41', {}), ('250_2', 1, '250', '2', {}), ('12_34', 1, '12', '34', {'J': ''}))]
    RS.import_table(phien, db, DDK, BANG, ddk)
    po = {p.ma: p for p in phien.execute(select(M.OcrSession)).scalars()}
    for p in po.values():
        p.manifest, p.tong_ket = {'don_vi': 'Thôn A', 'batch_id': p.ma, 'files': []}, {'ho_so': 1}
    po[DDK].manifest = {**po[DDK].manifest, 'loai': 'DDK'}
    for p, ds in ((po[GCN], gcn), (po[DDK], ddk)):
        theo_ma = {}
        for d in ds:
            if not d['_ma_ho_so'].startswith('HS11'):
                theo_ma.setdefault(d['_ma_ho_so'], []).append(_json(d, gt=d['_ma_ho_so'] not in ('HS05', 'HS16'), bo=('V', 'H') if d['_id'] == 'HS02#1' else ()))
        for ma, rows in theo_ma.items():
            phien.add(M.Dossier(phien_ocr_id=p.id, ma=ma, ket_qua={'ma_ho_so': ma, 'id_dau': None, 'trang': ['chữ OCR ' * 50], 'rows': rows}))
    phien.commit()
    return db, po


@pytest.fixture
def kho(tmp_path):
    return FileStore(tmp_path / 'kho_tep')


def _chay(phien, nha_may, kho, po, bang):
    """Hẹn rồi làm một việc ghi sổ → kết quả việc so được giữa hai đường."""
    assert so_nen.schedule_update(phien, None, po, bang) is True
    phien.execute(update(M.Job).where(M.Job.trang_thai == 'cho').values(khong_truoc=datetime(2000, 1, 1, tzinfo=timezone.utc)))
    phien.commit()
    lam_viec.run_one_job(nha_may, kho)
    return _ket_qua(phien)


def _ket_qua(phien):
    phien.expire_all()
    v = phien.execute(select(M.Job).order_by(M.Job.khong_truoc.is_distinct_from(datetime(2000, 1, 1, tzinfo=timezone.utc)), M.Job.id.desc())
                      .limit(1)).scalar_one()
    kq = dict(v.ket_qua or {})
    tom_tat = dict(kq.get('tom_tat') or {})
    tom_tat.pop('thoi_gian', None)
    # nhật ký của lượt: bỏ tiêu đề bước, dòng chỉ chỗ ghi file tóm tắt và dòng đọc file Biểu 1 dựng lại (đường mới không có hai file đó)
    nk = [d for d in kq.get('nhat_ky', '').splitlines() if d.startswith('   ') and not d.startswith('   · Bieu 1.xlsx')]
    cau = so_nen.message_of(phien, phien.get(M.OcrSession, v.phien_ocr_id), v.tham_so['bang'])
    return {'trang_thai': v.trang_thai, 'loi': v.loi, 'tham_so': v.tham_so, 'tom_tat': tom_tat, 'so': kq.get('so_theo_doi'), 'nk': nk,
            'cau': cau and cau.split(': ', 1)[1]}


def _so(phien, db):
    return [tuple(x) for x in phien.execute(select(M.ParcelTracking.tab, M.ParcelTracking.thu_tu, M.ParcelTracking.ma_to_thua, M.ParcelTracking.phien_ban, M.ParcelTracking.gia_tri,
                                                   M.ParcelTracking.khoa_tim, M.ParcelTracking.da_nop_gcn, M.ParcelTracking.da_nop_don)
                                            .where(M.ParcelTracking.dia_ban_id == db.id).order_by(M.ParcelTracking.tab, M.ParcelTracking.thu_tu, M.ParcelTracking.ma_to_thua))]


def _vet(phien, sau_nk, sau_sk):
    nk = [(x.hanh_dong, x.doi_tuong, x.truoc, x.sau) for x in phien.execute(select(M.AuditLog).where(M.AuditLog.id > sau_nk, M.AuditLog.doi_tuong == 'theo_doi')
                                                                            .order_by(M.AuditLog.id)).scalars()]
    sk = [(x.loai, x.doi_tuong, x.du_lieu) for x in phien.execute(select(M.Event).where(M.Event.id > sau_sk, M.Event.doi_tuong == 'theo_doi')
                                                                  .order_by(M.Event.id)).scalars()]
    return nk, sk


def _hai_duong(phien, ket_noi, app_thu, kho, monkeypatch, db, kich_ban):
    """Chạy kich_ban(chay) bằng đường cũ rồi đường mới, mỗi lần trên đúng dữ liệu ban đầu (savepoint rồi rollback) → hai kết quả."""
    nha_may = app_thu.state.session_factory
    ra = []
    for cu in ('1', ''):
        monkeypatch.setenv(so_nen.PATH_OLD, cu)
        phien.commit()
        sp = ket_noi.begin_nested()
        nk, sk = (ket_noi.execute(text(f'SELECT coalesce(max(id), 0) FROM {b}')).scalar() for b in ('nhat_ky', 'su_kien'))
        kq = kich_ban(lambda po, bang=BANG: _chay(phien, nha_may, kho, po, bang))
        ra.append({'viec': kq, 'so': _so(phien, db), 'vet': _vet(phien, nk, sk)})
        phien.commit()
        sp.rollback()
        phien.expire_all()
    return ra


def test_hai_duong_cho_ra_cung_mot_so(phien, ket_noi, app_thu, kho, monkeypatch, du_lieu):
    db, po = du_lieu
    _, T = TD.error()
    goc = _so(phien, db)
    cu, moi = _hai_duong(phien, ket_noi, app_thu, kho, monkeypatch, db, lambda chay: [
        chay(po[GCN]), chay(po[GCN]), chay(po[DDK]), chay(po[GCN], BANG_2), chay(po[DDK])])
    for a, b in zip(cu['viec'], moi['viec'], strict=True):
        for k in a:
            assert b[k] == a[k], k
    assert moi['so'] == cu['so'] and moi['vet'] == cu['vet'] and moi['so'] != goc
    # dữ liệu giả thật sự đi qua các nhánh
    lan_1, lan_2, don, bang_2, don_2 = moi['viec']
    assert {v['trang_thai'] for v in moi['viec']} == {'xong'}
    so_1 = lan_1['tom_tat']['cap_nhat_so']
    assert min(so_1[k] for k in ('danh_dau', 'da_co', 'xung_dot', 'khong_ap_dung', 'them', 'ghi_chu', 'thieu_vw')) > 0, so_1
    assert lan_1['tom_tat']['ho_so_cho'] == ['HS03', 'HS21'] and 'HS 09' not in lan_1['tom_tat']['ho_so'] and 'HS10' in lan_1['tom_tat']['ho_so']
    assert lan_2['so'] == {'sua': 0, 'them': 0, 'giu_cua_nguoi_khac': 0} and don_2['so'] == lan_2['so']
    assert don['tom_tat']['cap_nhat_so']['khong_co'] == 1 and don['tom_tat']['cap_nhat_so']['xung_dot'] == 1 and bang_2['so']['them'] == 1
    assert bang_2['tom_tat']['cap_nhat_so']['danh_dau'] == 1
    assert [x[3]['ra_soat'] for x in moi['vet'][0]] == [GCN, DDK, GCN]         # lượt không đổi gì: không nhật ký, không sự kiện
    dong = {(t, k): g for t, _, k, _, g, *_ in moi['so']}
    assert dong[(T.TRACKER_SHEET, '134_6')]['Ghi chú'].startswith('ghi tay; GCN HS07: ')
    assert 'đứng tên: 12_34' in dong[(T.OCR_SHEET, '300_1')]['Ghi chú'] and dong[(T.OCR_SHEET, '300_1')]['Diện tích'] == '86.3'
    assert dong[(T.OCR_SHEET, '250_1')][T.SESSION_GCN] == GCN and dong[(T.TRACKER_SHEET, '12_35')][T.DOSSIER_GCN] == 'KHÁC 1'
    assert (dong[(T.OCR_SHEET, '302_3')][T.DOSSIER_GCN], dong[(T.OCR_SHEET, '302_3')][T.DKDD_FORM]) == ('HS23', 'CHUACOGIAY_01234_302_3')
    assert dong[(T.TRACKER_SHEET, '12_40')][T.DKDD_FORM] == 'CHUACOGIAY_01234_12_40' and dong[(T.TRACKER_SHEET, '181_7')][T.DOSSIER_GCN] == 'HS08'


def test_hai_duong_giu_o_nguoi_khac_vua_sua_va_ghi_them_luot(phien, ket_noi, app_thu, kho, monkeypatch, du_lieu):
    """Trong lúc lượt ghi đang tính: người khác sửa đúng ô sắp ghi, lượt khác vừa thêm thửa, có lần lưu mới (cờ lai)."""
    db, po = du_lieu
    _, T = TD.error()
    db_id, po_id = db.id, po[GCN].id

    def giua_chung():
        with app_thu.state.session_factory.begin() as p:
            bg = p.execute(select(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '12_34')).scalar_one()
            for k, v in TD.value_after(bg, {T.DOSSIER_GCN: 'NGƯỜI KHÁC', 'Ghi chú': 'vừa gõ'}).items():
                setattr(bg, k, v)
            p.add(M.ParcelTracking(dia_ban_id=db_id, tab=T.OCR_SHEET, ma_to_thua='300_1', thu_tu=2, **TD._row_values(_dong_so('300_1'))))
            assert so_nen.schedule_update(p, None, p.get(M.OcrSession, po_id), BANG) is True

    for ten in ('_direct_round', '_file_round'):
        def boc(*a, _goc=getattr(so_nen, ten), **kw):
            tinh = _goc(*a, **kw)

            def moi():
                kq = tinh()
                giua_chung()
                return kq
            return moi
        monkeypatch.setattr(so_nen, ten, boc)

    def kich_ban(chay):
        kq = chay(po[GCN])
        return kq, [(v.trang_thai, v.tham_so, v.khoa_trung) for v in phien.execute(select(M.Job).order_by(M.Job.id)).scalars()]
    cu, moi = _hai_duong(phien, ket_noi, app_thu, kho, monkeypatch, db, kich_ban)
    assert moi == cu
    kq, cac_viec = moi['viec']
    assert kq['so']['giu_cua_nguoi_khac'] > 0 and [x[0] for x in cac_viec] == ['xong', 'cho'] and cac_viec[0][1] == {'bang': BANG, 'lai': True}
    dong = {(t, k): g for t, _, k, _, g, *_ in moi['so']}
    assert dong[(T.TRACKER_SHEET, '12_34')][T.DOSSIER_GCN] == 'NGƯỜI KHÁC' and dong[(T.TRACKER_SHEET, '12_34')]['Ghi chú'] == 'vừa gõ'
    assert T.DOSSIER_GCN not in dong[(T.OCR_SHEET, '300_1')]                                        # thửa lượt khác vừa thêm: không đè


@pytest.mark.parametrize('hong', ['go_so', 'mat_tong_ket', 'mat_bang', 'json_hong'])
def test_hai_duong_bao_cung_mot_loi(phien, ket_noi, app_thu, kho, monkeypatch, du_lieu, hong):
    db, po = du_lieu

    def kich_ban(chay):
        assert so_nen.schedule_update(phien, None, po[GCN], BANG) is True
        if hong == 'go_so':
            phien.execute(delete(M.ParcelTracking))
        elif hong == 'mat_tong_ket':
            phien.execute(update(M.OcrSession).values(tong_ket=None))
        elif hong == 'mat_bang':
            phien.execute(delete(M.ReviewRow).where(M.ReviewRow.bang == BANG))
        else:
            phien.execute(update(M.Dossier).where(M.Dossier.ma == 'HS01').values(ket_qua={'ma_ho_so': 'HS01'}))
        phien.execute(update(M.Job).values(khong_truoc=datetime(2000, 1, 1, tzinfo=timezone.utc)))
        phien.commit()
        lam_viec.run_one_job(app_thu.state.session_factory, kho)
        kq = _ket_qua(phien)
        kq.pop('nk')                                    # vết lỗi khác nhau (một bên là tiến trình con)
        return kq
    cu, moi = _hai_duong(phien, ket_noi, app_thu, kho, monkeypatch, db, kich_ban)
    assert moi == cu
    assert (moi['viec']['trang_thai'], moi['viec']['tom_tat']) == (('xong', {'cap_nhat_so': {'bo_qua': 'chua_co_so'}}) if hong == 'go_so' else ('loi', {}))
    assert hong == 'go_so' or moi['viec']['loi']


def test_duong_moi_loi_thi_viec_loi_kem_vet(phien, app_thu, kho, monkeypatch, du_lieu):
    """Lỗi chương trình ở đường mới: việc báo lỗi, vết lỗi nằm trong nhật ký của việc, config trả về như cũ, sổ không đổi."""
    db, po = du_lieu
    _, T = TD.error()
    cfg, _, _ = SS.error()
    truoc, so = (cfg.LOCALITY, cfg.DATA_ROOT, cfg.LOCALITY_PATH), _so(phien, db)
    monkeypatch.setattr(T, '_cell_file', lambda *a: 1 / 0)
    kq = _chay(phien, app_thu.state.session_factory, kho, po[GCN], BANG)
    assert kq['trang_thai'] == 'loi' and 'báo quản trị viên' in kq['loi'] and kq['cau'] == so_nen.ERROR_MESSAGE.split(': ', 1)[1]
    v = phien.execute(select(M.Job)).scalar_one()
    assert 'ZeroDivisionError' in v.ket_qua['nhat_ky']
    assert (cfg.LOCALITY, cfg.DATA_ROOT, cfg.LOCALITY_PATH) == truoc and _so(phien, db) == so


def test_duong_moi_chi_ghi_dong_that_su_doi(phien, app_thu, kho, monkeypatch, du_lieu):
    """Ô chữ mà vòng qua file xlsx làm đổi cách viết ("12.0", chữ mở đầu bằng "=") không bị đường mới đụng tới; không tiến trình con."""
    db, po = du_lieu
    phien.execute(update(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '12_42').values(gia_tri={'Mã tờ-thửa': '12_42', 'Ghi chú': '=abc',
                                                                                               'Lý do chưa thu': '12.0', 'Diện tích': '86.30'}))
    phien.commit()
    truoc = {(x[0], x[2]): x for x in _so(phien, db)}
    monkeypatch.setattr(so_nen, 'run_ledger_update', None)
    monkeypatch.setattr(TD, 'build_file', None)
    kq = _chay(phien, app_thu.state.session_factory, kho, po[GCN], BANG)
    sau = {(x[0], x[2]): x for x in _so(phien, db)}
    doi = [k for k in truoc if sau[k] != truoc[k]]
    assert kq['trang_thai'] == 'xong' and kq['so']['sua'] == len(doi) and all(sau[k][3] == 2 for k in doi)
    assert sau[('THEO DÕI', '12_42')] == truoc[('THEO DÕI', '12_42')]


@pytest.mark.nhieu_ket_noi
def test_rust_cap_nhat_so_trung_python(phien, engine_thu, url_thu, app_thu, kho, monkeypatch):
    """Thân update_number bản Rust (banin-may-chu lam-viec --mot-lan) trên cùng dữ liệu giả như hai đường Python: cùng chuỗi việc
    GCN/DDK/bảng mới, kết quả việc (tóm tắt, số sửa/thêm/giữ, nhật ký lượt, câu trang Rà soát), sổ theo_doi_thua, nhật ký máy chủ và
    sự kiện theo_doi phải trùng bản Python đường thẳng. Chưa bật BANIN_VIEC_RUST production — test gọi thẳng nhị phân."""
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    monkeypatch.delenv(so_nen.PATH_OLD, raising=False)
    kich_ban = [(GCN, BANG), (GCN, BANG), (DDK, BANG), (GCN, BANG_2), (DDK, BANG)]
    ra = []
    for lenh in ('py', exe):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        db, po = _dung_du_lieu(phien)
        phien.commit()
        ket_qua = []
        for ma_po, bang in kich_ban:
            assert so_nen.schedule_update(phien, None, po[ma_po], bang) is True
            phien.execute(update(M.Job).where(M.Job.trang_thai == 'cho')
                          .values(khong_truoc=datetime(2000, 1, 1, tzinfo=timezone.utc)))
            phien.commit()
            if lenh == 'py':
                lam_viec.run_one_job(app_thu.state.session_factory, kho)
            else:
                env = {k: v for k, v in os.environ.items() if not k.startswith(('TRUNG_TAM_', 'BANIN_'))}
                env.update(TRUNG_TAM_DB_URL=url_thu, TRUNG_TAM_KHO_TEP=str(kho.root), PYTHONUTF8='1',
                           BANIN_VIEC_PYTHON=sys.executable)
                r = subprocess.run([exe, 'lam-viec', '--mot-lan'], cwd=GOC, env=env, capture_output=True, timeout=600)
                assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
            ket_qua.append(_ket_qua(phien))
        ra.append({'viec': ket_qua, 'so': _so(phien, db), 'vet': _vet(phien, 0, 0)})
    py, rs = ra
    for a, b in zip(py['viec'], rs['viec'], strict=True):
        for k in a:
            assert b[k] == a[k], k
    assert rs['so'] == py['so'] and rs['vet'] == py['vet']
    assert {v['trang_thai'] for v in rs['viec']} == {'xong'}
