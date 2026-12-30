"""Tiến độ VBDLIS theo TB phía máy chủ (Giai đoạn 4 phần server, 20/12/2026): bảng `vbdlis_tien_do` (migration sqlx 0011) +
POST/GET /api/v1/dia-ban/{id}/vbdlis/tien-do và GET …/tien-do/xuat (CSV đối chiếu, #1080). Chỉ số TB / số biên nhận /
trạng thái / giờ — không tên, không CCCD.
Bản Rust ở tuyen_ghi/vbdlis_tien_do.rs (24/12/2026, parity ở test_cua_rust_vbdlis_tien_do.py), chỉ bật bằng dòng đích danh, chưa bật production; extension tự đẩy vẫn chờ chốt xác thực máy thợ (Giai đoạn 3)."""

import csv
import io
import re
from datetime import datetime, timezone

import pytest

from trung_tam import mo_hinh as M

URL = '/api/v1/quan-tri-dia-ban'
GIO = '2026-12-20T08:00:00+07:00'
GIO_MOI = '2026-12-20T09:00:00+07:00'
GIO_CU = '2026-12-20T07:00:00+07:00'


@pytest.fixture
def qt(vao):
    return vao('qt@gmail.com', vai='admin')


def _tao_xa(kh, h, ma_xa='07519'):
    r = kh.post(f'{URL}/tinh', headers=h, json={'ten': 'Thử Nghiệm', 'cap': 'Tỉnh'})
    assert r.status_code == 200, r.text
    r = kh.post(f'{URL}/tao', headers=h, json={'tinh_ma': r.json()['ma'], 'phuong': 'Quế Thử', 'ma_xa': ma_xa})
    assert r.status_code == 200, r.text
    return r.json()['dia_ban']


def _duong(phien, ma):
    return f"/api/v1/dia-ban/{phien.query(M.Locality).filter_by(ma=ma).one().id}/vbdlis/tien-do"


def _ban(tb, trang_thai='chua', luc=GIO, **kw):
    return {'tb': tb, 'trang_thai': trang_thai, 'cap_nhat_luc': luc, **kw}


def test_day_va_doc_tien_do(may_khach, qt, phien):
    duong = _duong(phien, _tao_xa(may_khach, qt))
    r = may_khach.post(duong, headers=qt, json={'dot': 'dot-1', 'ban_ghi': [
        _ban('10', 'xong', gio_tiep_nhan=GIO, gio_tra=GIO_MOI, so_bien_nhan='KH2959.07519.1.2'),
        _ban('2', 'tn', gio_tiep_nhan=GIO),
        _ban('3', 'hoan'),
    ]})
    assert r.status_code == 200, r.text
    assert r.json()['ghi'] == 3 and r.json()['bo_qua'] == 0
    nk = phien.query(M.AuditLog).filter_by(hanh_dong='day_len', doi_tuong='vbdlis_tien_do').all()
    assert len(nk) == 1 and nk[0].doi_tuong_id == 'dot-1' and nk[0].sau == {'dot': 'dot-1', 'ghi': 3, 'bo_qua': 0}
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert r.status_code == 200, r.text
    than = r.json()
    assert than['dem'] == {'chua': 0, 'tn': 1, 'xong': 1, 'hoan': 1}
    assert [b['tb'] for b in than['ban_ghi']] == ['2', '3', '10']          # xếp theo số TB
    xong = than['ban_ghi'][2]
    assert xong['so_bien_nhan'] == 'KH2959.07519.1.2' and xong['nguon'] == 'extension'
    assert xong['gio_tra'].startswith('2026-12-20T09:00:00')
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1', 'trang_thai': 'tn'})
    assert [b['tb'] for b in r.json()['ban_ghi']] == ['2']
    assert r.json()['dem']['xong'] == 1                                    # đếm cả đợt, không theo bộ lọc
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-khac'})
    assert r.json()['ban_ghi'] == [] and r.json()['dem'] == {'chua': 0, 'tn': 0, 'xong': 0, 'hoan': 0}


def test_chi_ban_moi_hon_moi_de(may_khach, qt, phien):
    duong = _duong(phien, _tao_xa(may_khach, qt))
    day = lambda ban: may_khach.post(duong, headers=qt, json={'dot': 'dot-1', 'ban_ghi': ban}).json()   # noqa: E731
    assert day([_ban('1', 'xong', GIO)])['ghi'] == 1
    assert day([_ban('1', 'xong', GIO)]) == {'ok': True, 'dia_ban_id': int(duong.split('/')[4]), 'dot': 'dot-1',
                                             'ghi': 0, 'bo_qua': 1}         # đẩy lại cùng file: không trùng
    assert day([_ban('1', 'chua', GIO_CU)])['bo_qua'] == 1                 # file cũ hơn: không kéo lùi
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert r.json()['ban_ghi'][0]['trang_thai'] == 'xong'
    assert day([_ban('1', 'hoan', GIO_MOI)])['ghi'] == 1                   # mới hơn thì đè
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert r.json()['ban_ghi'][0]['trang_thai'] == 'hoan'
    # TB trùng trong cùng một lượt: bản mới nhất thắng, ghi một lần
    assert day([_ban('2', 'chua', GIO), _ban('2', 'tn', GIO_MOI)])['ghi'] == 1
    r = may_khach.get(duong, headers=qt, params={'dot': 'dot-1'})
    assert [b['trang_thai'] for b in r.json()['ban_ghi'] if b['tb'] == '2'] == ['tn']


def test_chan_du_lieu_ca_nhan_va_dau_vao_sai(may_khach, qt, phien):
    duong = _duong(phien, _tao_xa(may_khach, qt))
    day = lambda than: may_khach.post(duong, headers=qt, json=than).status_code   # noqa: E731
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', ho_ten='Người Thử')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', cccd='001234567890')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', ly_do_tam_hoan='chữ tự do')]}) == 422
    assert day({'dot': 'Đợt của Người Thử', 'ban_ghi': [_ban('1')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('TB1')]}) == 422
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban('1', luc='2026-12-20T08:00:00')]}) == 422   # giờ thiếu múi giờ
    assert day({'dot': 'dot-1', 'ban_ghi': [_ban(str(i)) for i in range(501)]}) == 422       # trần 500 TB/lần
    assert day({'dot': 'dot-1', 'ban_ghi': []}) == 422
    phien.expire_all()
    assert phien.query(M.VbdlisProgress).count() == 0                          # sai thì không ghi gì
    cot = set(M.VbdlisProgress.__table__.columns.keys())
    assert not cot & {'ten', 'ho_ten', 'cccd', 'so_giay_to', 'dia_chi', 'ngay_sinh', 'ly_do_tam_hoan', 'can_xem'}


def test_quyen_xem_sua(may_khach, qt, vao, phien):
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    duong = f'/api/v1/dia-ban/{db.id}/vbdlis/tien-do'
    than = {'dot': 'dot-1', 'ban_ghi': [_ban('1')]}
    assert may_khach.post(duong, json=than).status_code == 401
    assert may_khach.get(duong, params={'dot': 'dot-1'}).status_code == 401
    ngoai = vao('ngoai@gmail.com')
    assert may_khach.post(duong, headers=ngoai, json=than).status_code == 403
    assert may_khach.get(duong, headers=ngoai, params={'dot': 'dot-1'}).status_code == 403
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    assert may_khach.get(duong, headers=xem, params={'dot': 'dot-1'}).status_code == 200
    assert may_khach.post(duong, headers=xem, json=than).status_code == 403
    sua = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(duong, headers=sua, json=than).status_code == 200


def test_dia_ban_khong_co_404(may_khach, qt):
    duong = '/api/v1/dia-ban/999999/vbdlis/tien-do'
    assert may_khach.get(duong, headers=qt, params={'dot': 'dot-1'}).status_code == 404
    assert may_khach.post(duong, headers=qt, json={'dot': 'dot-1', 'ban_ghi': [_ban('1')]}).status_code == 404


COT_CSV = ['dia_ban_id', 'dot', 'tb', 'so_bien_nhan', 'trang_thai', 'gio_tiep_nhan', 'gio_nhap_don',
           'gio_chuyen_ld', 'gio_tra', 'cap_nhat_luc', 'nguon']


def _doc_csv(r):
    assert r.status_code == 200, r.text
    assert r.headers['content-type'].startswith('text/csv')
    assert 'charset=utf-8' in r.headers['content-type']
    assert r.headers['cache-control'] == 'private, no-store'
    assert r.content.startswith(b'\xef\xbb\xbf')                       # BOM: Excel Windows đọc đúng UTF-8
    assert b'\r\n' in r.content
    return list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig'))))


def test_xuat_csv_doi_chieu_loc_va_thu_tu(may_khach, qt, phien):
    duong = _duong(phien, _tao_xa(may_khach, qt))
    may_khach.post(duong, headers=qt, json={'dot': 'dot-1', 'ban_ghi': [
        _ban('10', 'xong', gio_tiep_nhan=GIO, gio_tra=GIO_MOI, so_bien_nhan='KH2959.07519.1.2'),
        _ban('2', 'tn', gio_tiep_nhan=GIO),
        _ban('3', 'hoan'),
    ]})
    may_khach.post(duong, headers=qt, json={'dot': 'dot-2', 'ban_ghi': [_ban('1', 'xong')]})   # đợt khác: không lẫn
    r = may_khach.get(duong + '/xuat', headers=qt, params={'dot': 'dot-1'})
    # tên file máy đọc: ngày/giờ ISO cuối tên (#1041, docs/quy-uoc-ten-file.md) — khóa mẫu, không khóa giờ chạy test
    assert re.fullmatch(r'attachment; filename="(vbdlis-tien-do-dot-1_\d{4}-\d{2}-\d{2}_\d{4}\.csv)"; filename\*=UTF-8\'\'\1',
                        r.headers['content-disposition'])
    hang = _doc_csv(r)
    assert list(hang[0]) == COT_CSV                                     # đúng cột trắng, đúng thứ tự
    assert [h['tb'] for h in hang] == ['2', '3', '10']                  # xếp theo số TB như GET JSON
    assert {h['dot'] for h in hang} == {'dot-1'}
    xong = hang[2]
    assert xong['so_bien_nhan'] == 'KH2959.07519.1.2' and xong['nguon'] == 'extension'
    assert xong['gio_tra'].startswith('2026-12-20T09:00:00')
    assert hang[0]['so_bien_nhan'] == '' and hang[0]['gio_tra'] == ''   # thiếu giờ/biên nhận: ô trống, không 'None'
    # lọc trạng thái + tên file kèm trạng thái
    r = may_khach.get(duong + '/xuat', headers=qt, params={'dot': 'dot-1', 'trang_thai': 'tn'})
    assert re.fullmatch(r'attachment; filename="(vbdlis-tien-do-dot-1-tn_\d{4}-\d{2}-\d{2}_\d{4}\.csv)"; filename\*=UTF-8\'\'\1',
                        r.headers['content-disposition'])
    assert [h['tb'] for h in _doc_csv(r)] == ['2']
    # đợt chưa có TB nào: file chỉ có dòng tiêu đề, vẫn tải được để đối chiếu
    r = may_khach.get(duong + '/xuat', headers=qt, params={'dot': 'dot-trong'})
    assert _doc_csv(r) == []
    assert r.content.decode('utf-8-sig') == ','.join(COT_CSV) + '\r\n'


def test_xuat_csv_quyen_va_dau_vao_sai(may_khach, qt, vao, phien):
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    duong = f'/api/v1/dia-ban/{db.id}/vbdlis/tien-do/xuat'
    assert may_khach.get(duong, params={'dot': 'dot-1'}).status_code == 401
    ngoai = vao('ngoai-csv@gmail.com')
    assert may_khach.get(duong, headers=ngoai, params={'dot': 'dot-1'}).status_code == 403
    xem = vao('xem-csv@gmail.com', quyen={db.id: 'xem'})                # quyền xem là đủ, như GET tien-do
    assert may_khach.get(duong, headers=xem, params={'dot': 'dot-1'}).status_code == 200
    assert may_khach.get('/api/v1/dia-ban/999999/vbdlis/tien-do/xuat', headers=qt,
                         params={'dot': 'dot-1'}).status_code == 404
    # mã đợt chữ tự do / ký tự lạ (lọt vào tên file) và trạng thái lạ đều 422, không xuất file
    for params in ({'dot': 'Đợt của Người Thử'}, {'dot': '../dot-1'}, {'dot': ''},
                   {'dot': 'dot-1', 'trang_thai': 'xongg'}, {'trang_thai': 'xong'}):
        assert may_khach.get(duong, headers=qt, params=params).status_code == 422, params


def test_xuat_csv_escape_va_khong_lo_truong_cam(may_khach, qt, phien):
    """Dữ liệu bẩn lọt thẳng vào CSDL (bỏ qua khuôn POST): ô chứa dấu phẩy/nháy/xuống dòng/công thức/tiếng Việt
    vẫn phải quote + trung hòa đúng, và file không được chứa tên trường dữ liệu cá nhân nào."""
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    ban = '=1+1,"Người Thử"\ndòng hai'
    phien.add(M.VbdlisProgress(dia_ban_id=db.id, dot='dot-1', tb='7', so_bien_nhan=ban, trang_thai='hoan',
                             cap_nhat_luc=datetime(2026, 12, 20, 8, tzinfo=timezone.utc), nguon='extension'))
    phien.commit()
    r = may_khach.get(f'/api/v1/dia-ban/{db.id}/vbdlis/tien-do/xuat', headers=qt, params={'dot': 'dot-1'})
    hang = _doc_csv(r)
    assert list(hang[0]) == COT_CSV
    assert hang[0]['so_bien_nhan'] == "'" + ban                         # trung hòa công thức, giữ nguyên phần còn lại
    than = r.content.decode('utf-8-sig')
    for cam in ('ho_ten', 'cccd', 'dia_chi', 'ngay_sinh', 'ly_do_tam_hoan', 'can_xem', 'so_giay_to'):
        assert cam not in than
