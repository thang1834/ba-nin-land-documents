"""Bản Google Sheet cố định của file Báo cáo ngày (trung_tam/bao_cao_drive.py + các tuyến google-sheet / chia-se của
trung_tam/routers/tien_do_bao_cao_ngay.py): một Sheet mỗi địa bàn, file đổi thì thay nội dung chính Sheet đó (giữ ID), chia sẻ theo Gmail.
Drive thay bằng bản giả trong bộ nhớ hiểu đúng các câu hỏi mã gửi. Dữ liệu giả, không PII."""

import hashlib
import re

import pytest

from tests.may_chu_trung_tam.test_tien_do_bao_cao_ngay import db, tren_may  # noqa: F401 (fixture)
from trung_tam import bao_cao_drive as BCD
from trung_tam import khoa_chung as KC
from trung_tam import mo_hinh as M
from trung_tam import muc_luc_drive as ML
from trung_tam import tep_dia_ban as TDB

CHU = 'kho@gmail.com'


class StoreHttpError(Exception):
    def __init__(self, status):
        super().__init__(f'Drive HTTP {status}')
        self.status = status


class GiaDrive:
    def __init__(self):
        self.tep = {}                 # id → {name, mimeType, parents, properties, du_lieu, quyen: [{id, type, emailAddress, role}]}
        self.so_tai_len = 0
        self.thu = []                 # (id Sheet, email) Google gửi thư báo
        self.hong = False
        self.dem = 0

    def _kiem(self):
        if self.hong:
            raise ConnectionError('Drive không trả lời')

    def files_list(self, q, fields=None, order_by=None, page_size=1000):
        self._kiem()
        ten = re.search(r"name = '([^']*)'", q)
        tt = re.search(r"properties has \{ key='([^']+)' and value='([^']*)' \}", q)
        cha = re.search(r"'([^']+)' in parents", q)
        out = []
        for i, f in self.tep.items():
            if f.get('trashed') or (ten and f['name'] != ten.group(1)) or (cha and cha.group(1) not in f.get('parents', ())):
                continue
            if tt and (f.get('properties') or {}).get(tt.group(1)) != tt.group(2):
                continue
            out.append({'id': i, 'name': f['name'], 'parents': list(f.get('parents') or ()), 'properties': dict(f.get('properties') or {})})
        return out

    def create(self, meta, fields=None):
        self._kiem()
        self.dem += 1
        i = f'id{self.dem}'
        self.tep[i] = {**meta, 'quyen': [{'id': 'p0', 'type': 'user', 'emailAddress': CHU, 'role': 'owner'}]}
        return {'id': i}

    def upload(self, source, meta, file_id=None, mime=None, fields=None):
        self._kiem()
        self.so_tai_len += 1
        if file_id:
            if file_id not in self.tep:
                raise StoreHttpError(404)
            f = self.tep[file_id]
            f['du_lieu'] = source
            f['properties'] = {**f.get('properties', {}), **meta.get('properties', {})}
            return {'id': file_id}
        r = self.create(meta)
        self.tep[r['id']]['du_lieu'] = source
        return r

    def list_permissions(self, file_id):
        self._kiem()
        return [dict(p) for p in self.tep[file_id]['quyen']]

    def create_permission(self, file_id, body, send_email=False):
        q = self.tep[file_id]['quyen']
        q.append({**body, 'id': f'p{len(q)}'})
        if send_email:
            self.thu.append((file_id, body['emailAddress']))
        return q[-1]

    def remove_permission(self, file_id, permission_id):
        self.tep[file_id]['quyen'] = [p for p in self.tep[file_id]['quyen'] if p['id'] != permission_id]

    def duong(self, i):
        out = []
        while i in self.tep:
            out.insert(0, self.tep[i]['name'])
            i = (self.tep[i].get('parents') or [None])[0]
        return out

    def sheet(self):
        return [(i, f) for i, f in self.tep.items() if f.get('mimeType') == BCD.MIME_SHEET]


def quen(app, **doi):
    """Bỏ (doi: sửa) mọi id Sheet đã nhớ."""
    with KC.private_connection(app.state.engine) as kn:
        kn.execute(M.SheetCache.__table__.update().values(**doi) if doi else M.SheetCache.__table__.delete())


@pytest.fixture
def drive(app_thu):
    quen(app_thu)
    gia = GiaDrive()
    app_thu.state.drive_store = lambda: gia
    yield gia
    quen(app_thu)


def _ban_hien(phien, d):
    return TDB.one_file(phien, d.id, 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx')[1]


@pytest.mark.chi_python('Drive giả trong tiến trình (app.state.drive_store)')
def test_mot_sheet_moi_dia_ban_thay_noi_dung_khi_file_doi(db, phien, may_khach, vao, drive, app_thu):  # noqa: F811
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    sua = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.get(f'{u}/trang-thai', headers=sua).json()['google_sheet'] is True
    # tạo file + cập nhật: việc nền đưa lên một Sheet (thư mục Bảng theo dõi của xã, tên theo xã), nội dung = bản xlsx đang có trong cây tệp
    assert may_khach.post(f'{u}/tao-file', headers=sua).status_code == 200
    assert may_khach.post(f'{u}/cap-nhat', headers=sua).status_code == 200
    (id_s, f), = drive.sheet()
    assert f['name'] == 'Báo cáo công việc — p' and f['properties'][BCD.LOCALITY_LOCK] == str(db.id)
    assert drive.duong(id_s)[:-1] == [ML.ROOT_NAME, 'p', ML.TABLE]
    sha = _ban_hien(phien, db)
    assert f['properties'][BCD.KEY_SHA] == sha and f['du_lieu'] == app_thu.state.file_store.open_file(sha).read_bytes()
    # sửa số nhập tay: CHÍNH Sheet đó đổi nội dung, không thêm Sheet
    assert may_khach.put(f'{u}/ky-theo-doi', headers=sua, json={'ky': '01/11–30/11/2026'}).status_code == 200
    assert [i for i, _ in drive.sheet()] == [id_s] and drive.tep[id_s]['properties'][BCD.KEY_SHA] == _ban_hien(phien, db) != sha
    # mở trên Google Sheets: bản đã đúng thì không tải lại; Gmail người bấm được quyền xem (không gửi thư); bấm lại không thêm quyền
    n = drive.so_tai_len
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    r = may_khach.post(f'{u}/google-sheet', headers=xem)
    assert r.json() == {'url': f'https://docs.google.com/spreadsheets/d/{id_s}/edit'} and drive.so_tai_len == n
    assert may_khach.post(f'{u}/google-sheet', headers=xem).status_code == 200
    assert [p['emailAddress'] for p in drive.tep[id_s]['quyen']] == [CHU, 'xem@gmail.com'] and drive.thu == []
    # quên id (CSDL dựng lại, bản nhớ quá hạn): tìm lại đúng Sheet theo properties, không tạo thêm
    quen(app_thu)
    assert may_khach.post(f'{u}/google-sheet', headers=sua).status_code == 200
    assert [i for i, _ in drive.sheet()] == [id_s] and drive.so_tai_len == n
    # Sheet bị xóa hẳn trên Drive → lượt sau tạo Sheet mới
    del drive.tep[id_s]
    quen(app_thu, dau='cu')
    url = may_khach.post(f'{u}/google-sheet', headers=sua).json()['url']
    (id_moi, _), = drive.sheet()
    assert id_moi != id_s and id_moi in url


@pytest.mark.chi_python('Drive giả trong tiến trình (app.state.drive_store)')
def test_chia_se_theo_gmail_va_quyen(db, phien, may_khach, vao, drive, app_thu):  # noqa: F811
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    sua = vao('sua@gmail.com', quyen={db.id: 'sua'})
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    # chưa có file: 404, không tạo Sheet
    assert may_khach.post(f'{u}/google-sheet', headers=xem).json()['ma'] == 'chua_co_file'
    assert may_khach.post(f'{u}/cap-nhat', headers=sua).status_code == 200
    # người chỉ xem: mở được, không xem / sửa được danh sách chia sẻ
    assert may_khach.get(f'{u}/chia-se', headers=xem).status_code == 403
    assert may_khach.post(f'{u}/chia-se', headers=xem, json={'email': 'sep@gmail.com'}).status_code == 403
    assert may_khach.delete(f'{u}/chia-se', headers=xem, params={'email': 'sua@gmail.com'}).status_code == 403
    la = vao('la@gmail.com')
    assert may_khach.post(f'{u}/google-sheet', headers=la).status_code == 403
    # chia sẻ cho lãnh đạo: quyền xem, Google gửi thư; gõ chữ hoa / thừa khoảng trắng vẫn một người
    r = may_khach.post(f'{u}/chia-se', headers=sua, json={'email': ' Sep@Gmail.com '})
    assert r.status_code == 200 and 'sep@gmail.com' in r.json()['cau']
    assert may_khach.post(f'{u}/chia-se', headers=sua, json={'email': 'sep@gmail.com'}).json()['cau'] == 'sep@gmail.com đã xem được Google Sheet này.'
    (id_s, _), = drive.sheet()
    assert drive.thu == [(id_s, 'sep@gmail.com')]
    ds = may_khach.get(f'{u}/chia-se', headers=sua).json()
    assert ds == {'url': BCD.url(id_s), 'nguoi': [{'email': CHU, 'vai': 'owner'}, {'email': 'sep@gmail.com', 'vai': 'reader'}]}
    r = may_khach.post(f'{u}/chia-se', headers=sua, json={'email': 'khong-phai-email'})
    assert r.status_code == 422 and r.json()['truong'] == 'email'
    # bỏ quyền; chủ Sheet / người không có trong danh sách → 404
    assert may_khach.delete(f'{u}/chia-se', headers=sua, params={'email': 'sep@gmail.com'}).status_code == 200
    assert may_khach.delete(f'{u}/chia-se', headers=sua, params={'email': 'sep@gmail.com'}).status_code == 404
    assert may_khach.delete(f'{u}/chia-se', headers=sua, params={'email': CHU}).status_code == 404
    assert [p['emailAddress'] for p in drive.tep[id_s]['quyen']] == [CHU]
    # email rỗng không khớp quyền "bất kỳ ai có link" (không mang email) — 404, quyền còn nguyên (28/11/2026)
    drive.tep[id_s]['quyen'].append({'id': 'p_link', 'type': 'anyone', 'role': 'reader'})
    for rong in ('', '   '):
        assert may_khach.delete(f'{u}/chia-se', headers=sua, params={'email': rong}).status_code == 404
    assert [p['id'] for p in drive.tep[id_s]['quyen']][-1] == 'p_link'
    drive.tep[id_s]['quyen'].pop()
    nk = phien.query(M.AuditLog).filter_by(doi_tuong='bao_cao_ngay_chia_se').order_by(M.AuditLog.id).all()
    assert [(n.hanh_dong, (n.sau or n.truoc)['email']) for n in nk] == [('them', 'sep@gmail.com'), ('xoa', 'sep@gmail.com')]
    # Drive không trả lời: lệnh ghi file vẫn xong (việc nền chỉ ghi log), nút mở báo câu, không 500
    drive.hong = True
    assert may_khach.put(f'{u}/ky-theo-doi', headers=sua, json={'ky': 'x'}).status_code == 200
    r = may_khach.post(f'{u}/google-sheet', headers=sua)
    assert r.status_code == 502 and r.json()['ma'] == 'loi_drive'
    # máy chủ không nối Drive: trang không hiện nút, các tuyến 503
    app_thu.state.drive_store = None
    assert may_khach.get(f'{u}/trang-thai', headers=sua).json()['google_sheet'] is False
    assert may_khach.post(f'{u}/google-sheet', headers=sua).json()['ma'] == 'chua_co_drive'


@pytest.mark.chi_python('Drive giả trong tiến trình (app.state.drive_store)')
def test_day_len_file_bao_cao_cung_dua_len_sheet(tren_may, db, phien, may_khach, vao, drive, app_thu):  # noqa: F811
    """Lượt `day_len --tep bao_cao_ngay` thay file của máy chủ → Sheet theo bản vừa đẩy."""
    kho = app_thu.state.file_store
    ad = vao('admin@gmail.com', 'admin')
    sua = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(f'/api/v1/dia-ban/{db.id}/bao-cao-ngay/cap-nhat', headers=sua).status_code == 200
    moi = b'PK-gia-ban-may-quan-tri'
    sha = hashlib.sha256(moi).hexdigest()
    kho.receive_file(sha, [moi])
    r = may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/tep', headers=ad,
                      json={'tep': [{'duong': 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'sha256': sha}], 'ghi_de_bao_cao_ngay': True})
    assert r.status_code == 200
    (_, f), = drive.sheet()
    assert f['du_lieu'] == moi and f['properties'][BCD.KEY_SHA] == sha


def test_email_regex_khong_redos_va_giu_nghia_cu():
    """CodeQL py/polynomial-redos (20/12/2026): EMAIL possessive — chuỗi dài quanh dấu chấm miền không quay lui đa thức,
    nghĩa nhận/từ chối như mẫu cũ."""
    import time
    for dung in ('a@b.co', 'nguoi.dung+1@mail.example.com', 'x@y.z'):
        assert BCD.EMAIL.match(dung), dung
    for sai in ('a@b', 'a b@c.d', '@b.co', 'a@.co', 'a@b.', 'a@@b.co', ''):
        assert not BCD.EMAIL.match(sai), sai
    dau = time.monotonic()
    assert not BCD.EMAIL.match('a@' + 'b.' * 20000 + '.')   # '!' là ký tự nhãn miền hợp lệ theo mẫu cũ — chuỗi hỏng phải kết thúc bằng dấu chấm
    assert time.monotonic() - dau < 1
