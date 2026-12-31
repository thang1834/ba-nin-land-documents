"""Các tuyến máy quản trị đẩy lên còn lại của routers/nhap.py qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/nhap_ban_giao.rs,
nhap_so_theo_doi.rs, nhap_bang_ra_soat.rs, nhap_keo_bang.rs, nhap_bao_cao.rs, nhap_phan_loai.rs) đúng như bản Python: sổ bàn giao, sổ
theo dõi, bảng rà soát (đẩy + kéo về), báo cáo Bước 5 đã xuất, kết quả Bước 1 + quy chủ.

Mỗi ca gieo lại CSDL + kho tệp (test_cua_rust_ghi_nhap._gieo_nhap, thêm sổ / bảng / Bước 1 / báo cáo khi ca cần "đã có"), gọi một lần thẳng
Python rồi một lần qua cửa, so mã, header, thân (từng byte khi bỏ giờ) và ảnh chụp mọi bảng giữ id; cột giờ ghi từ thân (ban_giao.tao_luc,
bao_cao.tao_luc) so riêng. Ca bản Python lỗi 500 (mã lỗi ngẫu nhiên) chỉ so mã + bên trả lời. Ca bản Rust nhường giữa chừng (NUL trong ô,
tệp chỉ còn trên Drive) so thêm bộ đếm id: nhường phải xảy ra trước lần ghi đầu. Bỏ qua khi chưa dựng nhị phân banin-may-chu
hay đang chạy ở chế độ HTTP thật."""

import base64
from datetime import date

import httpx
import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M

from . import so_cua
from .test_cua_rust import Cua
from .test_cua_rust_ghi import GIO, JSON, _anh, _bo_dem, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import S, TO_NHAM, _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

TUYEN = {('PUT', '/api/v1/nhap/dia-ban/{id}/ban-giao'), ('PUT', '/api/v1/nhap/dia-ban/{id}/so-theo-doi'),
         ('PUT', '/api/v1/nhap/phien-ocr/{id}/bang/{ten}'), ('GET', '/api/v1/nhap/phien-ocr/{id}/bang/{ten}'),
         ('PUT', '/api/v1/nhap/dia-ban/{id}/bao-cao'), ('PUT', '/api/v1/nhap/dia-ban/{id}/ban-do/phan-loai')}


def _gieo_cl(m, trang_thai):
    """_gieo_nhap + (trang_thai 'co') sổ bàn giao, sổ theo dõi, bảng rà soát ra_soat.xlsx của phiên ocr_cu, Bước 1 hai TDP (Alpha do máy
    thợ chạy — dòng nhật ký tho_buoc_1), báo cáo đẩy lên + báo cáo máy chủ tự xuất; ('cu') thêm bảng cũ có cột thiếu."""
    c = _gieo_nhap(m)
    db, po = c['db0'], c['po_cu']
    with sessionmaker_(m) as p:
        tep = dict(p.execute(select(M.FileRecord.sha256, M.FileRecord.id)).all())
        if trang_thai in ('co', 'cu'):
            p.add_all([M.Handover(dia_ban_id=db, bao_cao='dot/ocr_cu/bao_cao/a.xlsx', ma_ho_so='HS 1', khoa_ma='hs 1', ngay=date(2026, 11, 1)),
                       M.Handover(dia_ban_id=db, bao_cao='dot/ocr_cu/bao_cao/a.xlsx', ma_ho_so='HS 2', khoa_ma='hs 2', ngay=date(2026, 11, 1),
                                 so_dong=4, phien='ocr_cu')])
            p.add_all([M.ParcelTracking(dia_ban_id=db, tab='THEO DÕI', ma_to_thua=ma, thu_tu=i, gia_tri={'Mã tờ-thửa': ma, **gt}, khoa_tim=ma)
                       for i, (ma, gt) in enumerate((('1_1', {'Thông tin chủ': 'Một'}), ('1_2', {'Hồ sơ GCN/GT': 'HS 2'}), ('1_3', {})))])
            p.add_all([M.ReviewRow(phien_ocr_id=po, bang='ra_soat.xlsx', ma_dong=ma, ma_ho_so=hs, trang_thai=tt, gia_tri=gt, may=may)
                       for ma, hs, tt, gt, may in (
                           ('HS0#1', 'HS0', 'Chưa kiểm', {'C': 'AB 1', 'D': {'ngay': '2026-01-02'}, 'AA': 100.5}, {'_yellow': ['C', 'H'], '_so_trang': '2'}),
                           ('HS0#2', 'HS0', 'Đã kiểm', {'H': 'Nguyễn'}, {}),
                           ('HS0#tay1', 'HS0', 'Loại bỏ', {}, {'_rel': 'Dòng người kiểm thêm tay'}))])
            p.add_all([M.ParcelClassification(dia_ban_id=db, tdp=t, thu_tu_tdp=i, phien=ph, ma_to_thua=ma, gia_tri=gt) for t, i, ph, ma, gt in (
                ('Alpha', 0, 'p1', '1_1', {'Tên chủ': 'Một', 'dt': 1.10}), ('Alpha', 0, 'p1', '1_2', {}), ('Beta', 1, 'p2', '2_1', {'x': 'y'}))])
            p.add(M.ParcelOwnerAssignment(dia_ban_id=db, ma_to_thua='9_9', gia_tri={'Tên chủ': 'Cũ'}))
            p.add(M.AuditLog(dia_ban_id=db, hanh_dong='tho_buoc_1', doi_tuong='ban_do', doi_tuong_id=str(db),
                           sau={'phan_loai': {'tdp': 'ALPHA ', 'phien': 'p1'}}))
            p.add_all([M.Report(dia_ban_id=db, phien_ocr_id=po, ten='may.xlsx', duong_dan='dot/ocr_cu/bao_cao/may.xlsx', tep_id=tep[S['s1']],
                                tham_so={'nguon': 'may_quan_tri'}, kiem={'so': 1, 'thong_bao': {'tep_id': 9, 'ten': 'TB'}},
                                tao_luc=text("'2026-11-17T10:00:00+07:00'")),
                       M.Report(dia_ban_id=db, phien_ocr_id=po, ten='web.xlsx', duong_dan='dot/ocr_cu/bao_cao/web.xlsx', tep_id=tep[S['s1']],
                                tham_so={'viec': 1}, kiem={})])
        if trang_thai == 'nham':
            # #1115: tờ 5 bộ chính mang đa giác gán 9, so_khac 2 — phân loại gửi lên có 5_2 khớp diện tích → cảnh báo hậu kiểm
            bo = p.execute(select(M.MapSet.id).where(M.MapSet.dia_ban_id == db, M.MapSet.ma == 'nam')).scalar_one()
            to = p.execute(select(M.MapSheet).where(M.MapSheet.bo_id == bo, M.MapSheet.so_to == '5')).scalar_one()
            to.sha256, to.noi_dung = TO_NHAM[0], base64.b64decode(TO_NHAM[1])
        if trang_thai == 'cu':
            p.add(M.ReviewRow(phien_ocr_id=po, bang='ra_soat_cu.xlsx', ma_dong='HS0#1', ma_ho_so='HS0', gia_tri={'C': 'x'},
                               may={'_khong_cot': ['AJ', 'AK']}))
        p.commit()
    return c


def _goi(m, kh, trang_thai, ai, pt, duong, than):
    c = _gieo_cl(m, trang_thai)
    duong = duong.format(**c)
    kw = {'headers': c['h'][ai]}
    if isinstance(than, bytes):
        kw = {'content': than, 'headers': {**c['h'][ai], **JSON}}
    elif than is not None:
        kw['json'] = than
    r = kh.request(pt, duong, **kw)
    with m.engine.connect() as kn:
        luc = kn.execute(text("SELECT 'bg', id, tao_luc::text FROM ban_giao WHERE tao_luc < now() - interval '1 hour' UNION ALL "
                              "SELECT 'bc', id, tao_luc::text FROM bao_cao WHERE tao_luc < now() - interval '1 hour' ORDER BY 1, 2")).all()
    return r, _anh(m), luc


BG = '/api/v1/nhap/dia-ban/{db0}/ban-giao'
TD = '/api/v1/nhap/dia-ban/{db0}/so-theo-doi'
RS = '/api/v1/nhap/phien-ocr/{po_cu}/bang/'
BC = '/api/v1/nhap/dia-ban/{db0}/bao-cao'
PL = '/api/v1/nhap/dia-ban/{db0}/ban-do/phan-loai'


def _bg(*dong, **kw):
    return {'dong': list(dong), **kw}


def _dbg(ma='HS 1', bao_cao='dot/p/bao_cao/a.xlsx', ngay='2026-11-05', **kw):
    return {'ma': ma, 'bao_cao': bao_cao, 'ngay': ngay, **kw}


def _td(**theo_tab):
    return {'theo_tab': {k.replace('_', ' '): v for k, v in theo_tab.items()}}


def _drs(id_='', ma='HS0', tt='Chưa kiểm', **o):
    return {'_id': id_, '_ma_ho_so': ma, '_trang_thai': tt, **o}


def _bc(ten='a.xlsx', phien='ocr_cu', sha='s1', luc='2026-11-17T09:00:00', **kw):
    return {'phien': phien, 'ten': ten, 'sha256': S[sha], 'luc': luc, **kw}


def _tdp(tdp='Alpha', phien='p9', luc='', dong=None, **kw):
    return {'tdp': tdp, 'phien': phien, 'luc': luc, 'dong': dong if dong is not None else {'1_1': {'Tên chủ': 'Mới', 'so': 2.50}}, **kw}


DU = {c: f'gt {c}' for c in ('C', 'E', 'H', 'I', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'T', 'U', 'V', 'W', 'X', 'Z', 'AB', 'AE', 'AG',
                              'AJ', 'AL', 'AY', 'AZ', '_thoi_han')}
DU.update({'D': {'ngay': '2026-01-05'}, 'J': '', 'AA': 120.5, 'AF': 3, 'AK': None})

# (tên, trạng thái gieo, người gọi, phương thức, đường dẫn, thân, mã mong, bên mong)
CA = [
    # --- sổ bàn giao
    ('bg_moi', 'trong', 'admin', 'PUT', BG, _bg(
        _dbg(luc='2026-11-05T10:00:00', dong=' 12 ', phien=0, may='MÁY-A', dau='d1'),
        _dbg(ma='hs  1', luc='2026-11-04T09:00:00', dong=7, thon='Alpha', ghi_chu='cũ hơn'),
        _dbg(ma='HS 2', luc='', dong=-3, ngay='2026-11-06T08:00'), _dbg(ma='HS 3', dong=5.0), _dbg(ma='HS 4', dong=True, ghi_chu=''),
        _dbg(ma='HS 5', dong='1.0'), _dbg(ma='', bao_cao='x'), _dbg(bao_cao='', ngay=None), _dbg(ma='HS 6', bao_cao='dot/q/b.xlsx', dong='007'),
        {'ma': 'HS 7', 'bao_cao': 'z', 'ngay': '2026-02-28', 'khac': [1]}), 200, 'rust'),
    ('bg_rong', 'trong', 'admin', 'PUT', BG, _bg(), 200, 'rust'),
    ('bg_khong_ghi_de', 'co', 'admin', 'PUT', BG, _bg(_dbg()), 422, 'rust'),
    ('bg_ghi_de', 'co', 'admin', 'PUT', BG, _bg(_dbg(luc='2026-10-01T01:02:03'), ghi_de=True), 200, 'rust'),
    ('bg_ghi_de_rong', 'co', 'admin', 'PUT', BG, _bg(ghi_de=True), 200, 'rust'),
    ('bg_ngay_thieu', 'trong', 'admin', 'PUT', BG, _bg({'ma': 'HS 1', 'bao_cao': 'b'}), 422, 'rust'),
    ('bg_ngay_rong', 'trong', 'admin', 'PUT', BG, _bg(_dbg(ngay='')), 422, 'rust'),
    ('bg_ngay_null_sau_dong_dung', 'trong', 'admin', 'PUT', BG, _bg(_dbg(luc='2026-11-02T00:00:00'), _dbg(ma='HS 9', ngay=None, luc='2026-11-01T00:00:00')),
     422, 'rust'),
    ('bg_dong_la_chu', 'trong', 'admin', 'PUT', BG, _bg(dong='x'), 422, 'rust'),
    ('bg_ghi_de_null', 'trong', 'admin', 'PUT', BG, _bg(ghi_de=None), 422, 'rust'),
    ('bg_nhan_vien', 'trong', 'nv', 'PUT', BG, _bg(), 403, 'rust'),
    ('bg_chua_dang_nhap', 'trong', None, 'PUT', BG, _bg(), 401, 'rust'),
    ('bg_ngay_kieu_khac', 'trong', 'admin', 'PUT', BG, _bg(_dbg(ngay='05/11/2026')), 422, 'python'),
    ('bg_ngay_tuan', 'trong', 'admin', 'PUT', BG, _bg(_dbg(ngay='2026-W45-2')), 200, 'python'),
    ('bg_luc_kieu_khac', 'trong', 'admin', 'PUT', BG, _bg(_dbg(luc='2026-11-05 10:00:00')), 200, 'python'),
    ('bg_luc_null', 'trong', 'admin', 'PUT', BG, _bg(_dbg(luc=None)), 500, 'python'),
    ('bg_ma_so', 'trong', 'admin', 'PUT', BG, _bg(_dbg(ma=5)), 200, 'python'),
    ('bg_dong_chu_so_mu', 'trong', 'admin', 'PUT', BG, _bg(_dbg(dong='²')), 500, 'python'),
    ('bg_phien_qua_dai', 'trong', 'admin', 'PUT', BG, _bg(_dbg(phien='p' * 121)), 500, 'python'),
    ('bg_phan_tu_khong_dict', 'trong', 'admin', 'PUT', BG, _bg(1), 422, 'python'),
    # --- sổ theo dõi
    ('td_moi', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI=[
        {'Mã tờ-thửa': ' 1_1 ', 'Thông tin chủ': 'Nguyễn', 'Diện tích': 120.5, 'Hồ sơ GCN/GT': 'HS 1', 'khac': 'bỏ'},
        {'Mã tờ-thửa': '1_2', 'Đã thu CCCD': 'Đã thu CCCD', 'Số tờ bản đồ': 3, 'STT': '99', 'Kiểm tra': 'x'},
        {'Mã tờ-thửa': 5, 'Ghi chú': None, 'Đã thu GCN': True}], HỒ_SƠ_OCR=[{'Mã tờ-thửa': '1_1', 'Đơn ĐKĐĐ': 'Đ 1'}]), 200, 'rust'),
    ('td_tab_rong', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI=[]), 200, 'rust'),
    ('td_khong_ghi_de', 'co', 'admin', 'PUT', TD, _td(THEO_DÕI=[{'Mã tờ-thửa': '1_1'}]), 422, 'rust'),
    ('td_ghi_de', 'co', 'admin', 'PUT', TD, {**_td(THEO_DÕI=[{'Mã tờ-thửa': '1_2', 'Hồ sơ GCN/GT': 'HS 2'}, {'Mã tờ-thửa': '1_1', 'Thông tin chủ': 'Hai'},
                                                           {'Mã tờ-thửa': '1_9'}]), 'ghi_de': True}, 200, 'rust'),
    ('td_ghi_de_giong', 'co', 'admin', 'PUT', TD, {**_td(THEO_DÕI=[{'Mã tờ-thửa': '1_1', 'Thông tin chủ': 'Một'},
                                                                 {'Mã tờ-thửa': '1_2', 'Hồ sơ GCN/GT': 'HS 2'}, {'Mã tờ-thửa': '1_3'}]),
                                                   'ghi_de': True}, 200, 'rust'),
    ('td_tab_la', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI=[], Khac=[]), 422, 'rust'),
    ('td_khong_tab', 'trong', 'admin', 'PUT', TD, {'theo_tab': {}}, 422, 'rust'),
    ('td_theo_tab_mang', 'trong', 'admin', 'PUT', TD, {'theo_tab': []}, 422, 'rust'),
    ('td_trung_ma', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI=[{'Mã tờ-thửa': '1_1'}, {'Mã tờ-thửa': '1_1 '}]), 422, 'rust'),
    ('td_thieu_ma', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI=[{'Mã tờ-thửa': '1_1'}, {'Ghi chú': 'x'}]), 422, 'rust'),
    ('td_nhan_vien', 'trong', 'nv', 'PUT', TD, _td(THEO_DÕI=[]), 403, 'rust'),
    ('td_o_mang', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI=[{'Mã tờ-thửa': '1_1', 'Ghi chú': ['a']}]), 200, 'python'),
    ('td_sheet_khong_mang', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI={'a': 1}), 422, 'python'),
    ('td_ma_qua_dai', 'trong', 'admin', 'PUT', TD, _td(THEO_DÕI=[{'Mã tờ-thửa': '1' * 81}]), 500, 'python'),
    # --- bảng rà soát đẩy lên
    ('rs_moi', 'trong', 'admin', 'PUT', RS + 'ra_soat_moi.xlsx', {'dong': [
        _drs('HS0#1', **DU, _yellow=['H', 'C', 'H'], _so_trang=2, _phan_loai='A', _rel='', _ghi_chu_kiem='g', khac={'ngay': '2026-03-04'}),
        _drs(ma=' HS0 ', tt='Đã kiểm', H='Một', AA=0), _drs(ma='HS0', C='x'), _drs(5, ma='HS1', tt='Loại bỏ', _yellow=[], _issues=True)]},
     200, 'rust'),
    ('rs_rong', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': []}, 200, 'rust'),
    ('rs_khong_ghi_de', 'co', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs('HS0#1')]}, 422, 'rust'),
    ('rs_ghi_de', 'co', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'ghi_de': True, 'dong': [
        _drs('HS0#2', tt='Đã kiểm', H='Nguyễn'), _drs('HS0#1', C='AB 2', D={'ngay': '2026-01-02'}, AA=100.5, _yellow=['C', 'H'], _so_trang='2'),
        _drs(H='Mới'), _drs('HS9#1', ma='HS9')]}, 200, 'rust'),
    ('rs_ghi_de_giong', 'co', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'ghi_de': True, 'dong': [
        _drs('HS0#1', C='AB 1', D={'ngay': '2026-01-02'}, AA=100.50, _yellow=['C', 'H'], _so_trang=2, **{c: None for c in DU if c not in 'CDAA'}),
        _drs('HS0#2', tt='Đã kiểm', H='Nguyễn', **{c: None for c in DU if c != 'H'})]}, 200, 'rust'),
    ('rs_id_trung', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(f'HS0#{i % 7}') for i in range(14)]}, 422, 'rust'),
    ('rs_thieu_ma', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs('HS0#1'), _drs('X#1', ma='  ')]}, 422, 'rust'),
    ('rs_trang_thai_sai', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(tt='Xong')]}, 422, 'rust'),
    ('rs_trang_thai_null', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs('HS0#3', tt=None)]}, 422, 'rust'),
    ('rs_trang_thai_thieu', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [{'_id': 'a', '_ma_ho_so': 'HS0'}]}, 422, 'rust'),
    ('rs_ten_sai', 'trong', 'admin', 'PUT', RS + 'bang.xlsx', {'dong': []}, 422, 'rust'),
    ('rs_ngay_thieu_khoa', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(D={'x': 1})]}, 422, 'rust'),
    ('rs_ngay_so', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(D={'ngay': 5})]}, 422, 'rust'),
    ('rs_vang_null', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(_yellow=None)]}, 422, 'rust'),
    ('rs_nhan_vien', 'trong', 'nv', 'PUT', RS + 'ra_soat.xlsx', {'dong': []}, 403, 'rust'),
    ('rs_ngay_kieu_khac', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(D={'ngay': '20260105'})]}, 200, 'python'),
    ('rs_vang_chuoi', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(_yellow='CH')]}, 200, 'python'),
    ('rs_o_mang', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(C=['a'])]}, 200, 'python'),
    ('rs_ghi_chu_so', 'trong', 'admin', 'PUT', RS + 'ra_soat.xlsx', {'dong': [_drs(_ghi_chu_kiem=5)]}, 200, 'python'),
    # --- bảng rà soát kéo về
    ('keo_co', 'co', 'admin', 'GET', RS + 'ra_soat.xlsx', None, 200, 'rust'),
    ('keo_khong_co_bang', 'co', 'admin', 'GET', RS + 'khong.xlsx', None, 404, 'rust'),
    ('keo_nhan_vien', 'co', 'nv', 'GET', RS + 'ra_soat.xlsx', None, 403, 'rust'),
    ('keo_chua_dang_nhap', 'co', None, 'GET', RS + 'ra_soat.xlsx', None, 401, 'rust'),
    ('keo_bang_cu', 'cu', 'admin', 'GET', RS + 'ra_soat_cu.xlsx', None, 200, 'python'),
    # --- báo cáo Bước 5 đã xuất
    ('bc_moi', 'trong', 'admin', 'PUT', BC, {'bao_cao': [
        _bc(kiem={'so': 1.50, 'thong_bao': {'tep_id': 3, 'ten': 'TB'}, 'xuat_ho_so': [1]}, cac_phien=['x']),
        _bc(ten='gom.xlsx', phien='', sha='s2', cac_phien=['ocr_cu', 'b']), _bc(phien=' ocr_cu ', ten='b.xlsx', sha='s3')]}, 200, 'rust'),
    ('bc_co', 'co', 'admin', 'PUT', BC, {'bao_cao': [
        _bc(ten='may.xlsx', luc='2026-11-17T10:00:00', kiem={'so': 1.0, 'thong_bao': {'ten': 'TB', 'tep_id': 5}}),
        _bc(ten='web.xlsx'), _bc(ten='may.xlsx', luc='2026-11-17T10:00:01', kiem={'so': 1}), _bc(ten='may.xlsx', sha='s2', kiem={'so': 1}),
        _bc(ten='may.xlsx', sha='s2', kiem={'so': 1.0})]}, 200, 'rust'),
    ('bc_rong', 'trong', 'admin', 'PUT', BC, {'bao_cao': []}, 200, 'rust'),
    ('bc_thieu_tep', 'trong', 'admin', 'PUT', BC, {'bao_cao': [_bc(sha='s9'), _bc(sha='mat'), _bc(sha='s9')]}, 409, 'rust'),
    ('bc_phien_la', 'trong', 'admin', 'PUT', BC, {'bao_cao': [_bc(phien='khong'), _bc(phien='a b'), _bc(phien='khong')]}, 422, 'rust'),
    ('bc_ten_sai', 'trong', 'admin', 'PUT', BC, {'bao_cao': [_bc(ten='a/b.xlsx')]}, 422, 'python'),
    ('bc_luc_kieu_khac', 'trong', 'admin', 'PUT', BC, {'bao_cao': [_bc(luc='2026-11-17 09:00')]}, 200, 'python'),
    ('bc_luc_sai', 'trong', 'admin', 'PUT', BC, {'bao_cao': [_bc(luc='hôm qua')]}, 422, 'python'),
    ('bc_nhan_vien', 'trong', 'nv', 'PUT', BC, {'bao_cao': []}, 403, 'rust'),
    ('bc_khong_mang', 'trong', 'admin', 'PUT', BC, {'bao_cao': 5}, 422, 'rust'),
    # --- Bước 1 + quy chủ
    ('pl_moi', 'trong', 'admin', 'PUT', PL, {'tdp': [_tdp(luc='2026-11-17T08:00:00'), _tdp('Beta', 'p2', dong={'2_1': {}, '2_2': {'a': [1, None]}})],
                                            'quy_chu': {'1_1': {'Tên chủ': 'A', 'luc': {'Tên chủ': '2026'}}, '1_2': {}}}, 200, 'rust'),
    ('pl_rong', 'trong', 'admin', 'PUT', PL, {'tdp': []}, 200, 'rust'),
    ('pl_nham', 'nham', 'admin', 'PUT', PL, {'tdp': [_tdp(dong={'5_2': {'Diện tích': '100'}})]}, 200, 'rust'),
    ('pl_giu_tho', 'co', 'admin', 'PUT', PL, {'tdp': [_tdp(luc=''), _tdp('Gamma', 'p3', luc='2026-11-17T08:00:00')]}, 200, 'rust'),
    ('pl_moi_hon_tho', 'co', 'admin', 'PUT', PL, {'tdp': [_tdp('alpha', luc='2999-01-01T00:00:00')]}, 200, 'rust'),
    ('pl_khong_gui_tdp_tho', 'co', 'admin', 'PUT', PL, {'tdp': [_tdp('Beta', 'p9')], 'quy_chu': {'5_5': {'x': 1}}}, 200, 'rust'),
    ('pl_tdp_trung', 'trong', 'admin', 'PUT', PL, {'tdp': [_tdp(), _tdp()]}, 422, 'rust'),
    ('pl_quy_chu_mang', 'trong', 'admin', 'PUT', PL, {'tdp': [], 'quy_chu': []}, 422, 'rust'),
    ('pl_thieu_tdp', 'trong', 'admin', 'PUT', PL, {'quy_chu': {}}, 422, 'rust'),
    ('pl_khong_db', 'trong', 'admin', 'PUT', '/api/v1/nhap/dia-ban/999999/ban-do/phan-loai', {'tdp': []}, 404, 'rust'),
    ('pl_nhan_vien', 'trong', 'nv', 'PUT', PL, {'tdp': []}, 403, 'rust'),
    ('pl_thieu_dong', 'trong', 'admin', 'PUT', PL, {'tdp': [{'tdp': 'A'}]}, 422, 'python'),
    ('pl_quy_chu_gia_tri_chu', 'trong', 'admin', 'PUT', PL, {'tdp': [], 'quy_chu': {'1_1': 'x'}}, 422, 'python'),
    ('pl_ma_qua_dai', 'trong', 'admin', 'PUT', PL, {'tdp': [_tdp(dong={'1' * 81: {}})]}, 500, 'python'),
]


@pytest.mark.parametrize('ten, trang_thai, ai, pt, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, trang_thai, ai, pt, duong, than, ma, ben):  # noqa: F811
    (a, anh_a, luc_a), (b, anh_b, luc_b) = (_goi(may_nhap, kh, trang_thai, ai, pt, duong, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    if ma == 500:
        assert a.status_code == 500 and a.json()['ma'] == 'loi_chuong_trinh'
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:300], b.text[:300])     # từng byte, bỏ giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert luc_a == luc_b


def test_khong_co_dia_ban_phien(may_nhap):  # noqa: F811
    """404 sau khi thân hợp lệ (địa bàn / phiên không có), trước tên bảng sai."""
    for duong, than in (('/api/v1/nhap/dia-ban/999999/ban-giao', _bg()), ('/api/v1/nhap/dia-ban/999999/so-theo-doi', _td(THEO_DÕI=[])),
                        ('/api/v1/nhap/phien-ocr/999999/bang/khong.xlsx', {'dong': []}), ('/api/v1/nhap/dia-ban/999999/bao-cao', {'bao_cao': []})):
        ra = []
        for kh in (may_nhap.py, may_nhap.rs):
            c = _gieo_cl(may_nhap, 'trong')
            ra.append(kh.put(duong, headers=c['h']['admin'], json=than))
        assert [r.status_code for r in ra] == [404, 404] and ra[1].headers.get('x-banin-cua') == 'rust', duong
        assert not _so_tra_loi(*ra, ())
    ra = []
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_cl(may_nhap, 'trong')
        ra.append(kh.get('/api/v1/nhap/phien-ocr/999999/bang/ra_soat.xlsx', headers=c['h']['admin']))
    assert [r.status_code for r in ra] == [404, 404] and not _so_tra_loi(*ra, ())

@pytest.fixture(scope='module')
def rs_drive(may_nhap):  # noqa: F811
    """Cửa coi như nối Drive (cửa chỉ xem biến TRUNG_TAM_KHO_DRIVE_TOKEN có đặt không, không đọc file): tệp chỉ có dấu .drive/ thì bản Rust
    coi như có trong kho, tới lúc đọc số byte thì nhường. Máy chủ Python của test không nối Drive (bỏ qua dấu → 409 thieu_tep)."""
    m = may_nhap
    c = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *', 'TRUNG_TAM_KHO_DRIVE_TOKEN': str(m.tm / 'token_gia.json')}, m.tm / 'cua_drive.log')
    m.ds_cua.append(c)
    kh = httpx.Client(base_url=c.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    yield kh
    kh.close()


# Nhường bản Python sau lần ghi đầu thì rollback vẫn sạch nhưng bộ đếm id đã bị tiêu (bản Python làm lại ra id khác): các ca dưới bản Rust
# phải nhường TRƯỚC lần ghi đầu — so cả bộ đếm (pg_sequences) sau lượt thẳng Python và lượt qua cửa. (tên, trạng thái gieo, đường dẫn,
# thân, mã mong, sha chỉ còn dấu .drive/)
CA_NHUONG = [
    # dòng HS0#1 sửa (UPDATE đầu tiên, trigger lich_su) đứng trước dòng HS0#2 có NUL trong ô → bản Python lỗi CSDL ở dòng sau
    ('rs_nul_sau_dong_sua', 'co', RS + 'ra_soat.xlsx', {'ghi_de': True, 'dong': [
        _drs('HS0#1', C='AB 2', D={'ngay': '2026-01-02'}, AA=100.5), _drs('HS0#2', tt='Đã kiểm', H='Ngu\x00yễn')]}, 500, ()),
    ('rs_nul_dong_them', 'co', RS + 'ra_soat.xlsx', {'ghi_de': True, 'dong': [
        _drs('HS0#1', C='AB 2'), _drs('HS0#2', tt='Đã kiểm', H='Nguyễn'), _drs('HS0#9', C='a\x00')]}, 500, ()),
    # thửa 1_3 xóa + 1_1 sửa đứng trước 1_2 có NUL trong ô
    ('td_nul_sau_dong_sua', 'co', TD, {**_td(THEO_DÕI=[{'Mã tờ-thửa': '1_1', 'Thông tin chủ': 'Hai'},
                                                       {'Mã tờ-thửa': '1_2', 'Hồ sơ GCN/GT': 'HS\x002'}]), 'ghi_de': True}, 500, ()),
    ('td_nul_dong_them', 'co', TD, {**_td(THEO_DÕI=[{'Mã tờ-thửa': '1_1', 'Thông tin chủ': 'Hai'}, {'Mã tờ-thửa': '1_2'},
                                                    {'Mã tờ-thửa': '1_9', 'Ghi chú': '\x00'}]), 'ghi_de': True}, 500, ()),
    # báo cáo thứ hai chỉ còn trên Drive (báo cáo thứ nhất thêm dòng bao_cao)
    ('bc_tep_chi_tren_drive', 'trong', BC, {'bao_cao': [_bc(), _bc(ten='b.xlsx', sha='mat')]}, 409, ('mat',)),
    # báo cáo thứ hai có NUL trong kiem
    ('bc_nul_bao_cao_sau', 'trong', BC, {'bao_cao': [_bc(), _bc(ten='b.xlsx', kiem={'x': 'a\x00'})]}, 500, ()),
]


@pytest.mark.parametrize('ten, trang_thai, duong, than, ma, drive', CA_NHUONG, ids=[x[0] for x in CA_NHUONG])
def test_nhuong_truoc_lan_ghi_dau(may_nhap, rs_drive, ten, trang_thai, duong, than, ma, drive):  # noqa: F811
    m, ra = may_nhap, []
    for kh in (m.py, rs_drive if drive else m.rs):
        c = _gieo_cl(m, trang_thai)
        for k in drive:
            (f := m.kho / '.drive' / S[k][:2] / S[k][2:4] / S[k]).parent.mkdir(parents=True, exist_ok=True)
            f.write_text('id_drive_gia', encoding='utf-8')
        r = kh.put(duong.format(**c), headers=c['h']['admin'], json=than)
        ra.append((r, _anh(m), _bo_dem(m.engine)))
    (a, anh_a, dem_a), (b, anh_b, dem_b) = ra
    assert (a.status_code, b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ma, 'python'), b.text[:300]
    if ma != 500:
        assert not (kq := _so_tra_loi(a, b, ())), kq
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert dem_a == dem_b, {k: (dem_a.get(k), dem_b.get(k)) for k in set(dem_a) | set(dem_b) if dem_a.get(k) != dem_b.get(k)}


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {(pt, re.sub(r'\{(db0|po_cu)\}', '{id}', re.sub(r'/bang/[^/]+$', '/bang/{ten}', d))) for _, _, _, pt, d, _, ma, ben in CA
          if ben == 'rust' and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
