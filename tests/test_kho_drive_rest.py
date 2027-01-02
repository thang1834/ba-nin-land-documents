"""Phần scripts/kho/ còn dùng sau khi gỡ chế độ kho Drive (22/11/2026): token tài khoản kho, gọi REST Drive (máy chủ trung tâm), lệnh
kho_dang_nhap.py --kho — phiên HTTP giả, không gọi mạng; và câu báo máy còn đặt chế độ kho."""

import json
import os

import pytest
import requests
from requests.structures import CaseInsensitiveDict

import config
from kho import drive_rest, xac_thuc
from kho.drive_rest import DriveRest
from kho.loi import StoreNotSignedIn, StoreOutOfSpace, StoreNoPermission, StoreError, StoreDisconnected


class Resp:
    def __init__(self, status=200, body=None, headers=None, content=b'', dut_sau=None):
        self.status_code, self._body, self._content, self._dut_sau = status, body, content, dut_sau
        self.headers = CaseInsensitiveDict(headers or {})
        self.da_dong = False

    @property
    def text(self):
        if self._body is not None:
            return json.dumps(self._body)
        return self._content.decode('utf-8', 'replace') if self._content else ''

    def json(self):
        if self._body is not None:
            return self._body
        if self._content:
            return json.loads(self._content)
        raise ValueError('không có JSON')

    def iter_content(self, n):
        if self._dut_sau is not None:
            yield self._content[:self._dut_sau]
            raise requests.exceptions.ChunkedEncodingError('đứt giữa chừng')
        for i in range(0, len(self._content), n):
            yield self._content[i:i + n]

    def close(self):
        self.da_dong = True


class Phien:
    """Phiên HTTP giả: xu_ly(method, url, kw) → Resp hoặc Exception (bị raise); ghi lại mọi lời gọi."""

    def __init__(self, xu_ly):
        self.xu_ly, self.goi = xu_ly, []

    def request(self, method, url, **kw):
        self.goi.append((method, url, kw))
        r = self.xu_ly(method, url, kw)
        if isinstance(r, Exception):
            raise r
        return r


def loi(status, reason):
    return Resp(status, {'error': {'code': status, 'errors': [{'reason': reason}]}})


def drive(xu_ly):
    ngu = []
    dr = DriveRest(Phien(xu_ly), sleep=ngu.append)
    return dr, ngu


# ---------- token ----------

@pytest.fixture
def token_tam(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'STORE_TOKEN_FILE', tmp_path / 'kho.dpapi')
    return tmp_path


def test_token_ma_hoa_dpapi_khu_hoi(token_tam):
    pytest.importorskip('win32crypt')
    from google.oauth2.credentials import Credentials
    creds = Credentials(token=None, refresh_token='rt-bi-mat-123', client_id='cid', client_secret='cs',
                        token_uri='https://oauth2.googleapis.com/token', scopes=list(xac_thuc.SCOPES))
    f = xac_thuc.save_token(creds)
    assert b'rt-bi-mat-123' not in f.read_bytes() and not list(token_tam.glob('*.tmp'))
    assert xac_thuc.has_token() and xac_thuc.read_token().refresh_token == 'rt-bi-mat-123'
    assert xac_thuc.sign_out() and not xac_thuc.has_token() and not xac_thuc.sign_out()


def test_token_hong_hoac_chua_dang_nhap_bao_dang_nhap_lai(token_tam):
    pytest.importorskip('win32crypt')
    with pytest.raises(StoreNotSignedIn, match='kho_dang_nhap.py --kho'):
        xac_thuc.http_session()
    (token_tam / 'kho.dpapi').write_bytes(b'khong phai dpapi')
    with pytest.raises(StoreNotSignedIn, match='không giải mã được'):
        xac_thuc.read_token()


def test_thieu_client_file(tmp_path):
    with pytest.raises(StoreNotSignedIn, match='Desktop'):
        xac_thuc.browser_sign_in(client_file=tmp_path / 'khong_co.json')


def test_client_sai_loai_web_bi_chan(tmp_path):
    """File tải từ client "Web application" (khóa 'web') không dùng được với đăng nhập 127.0.0.1 cổng ngẫu nhiên."""
    web, desk, hong = tmp_path / 'web.json', tmp_path / 'desk.json', tmp_path / 'hong.json'
    web.write_text(json.dumps({'web': {'client_id': 'x.apps.googleusercontent.com'}}), encoding='utf-8')
    desk.write_text(json.dumps({'installed': {'client_id': 'x.apps.googleusercontent.com'}}), encoding='utf-8')
    hong.write_text('không phải json', encoding='utf-8')
    assert xac_thuc.check_client(desk) is None and 'không đọc được' in xac_thuc.check_client(hong)
    with pytest.raises(StoreNotSignedIn, match='Web application.*Desktop app'):
        xac_thuc.browser_sign_in(client_file=web)


# ---------- gọi REST: thử lại, phân loại lỗi ----------

def test_thu_lai_429_theo_retry_after_va_403_gioi_han_toc_do():
    tra = iter([Resp(429, {'error': {}}, {'Retry-After': '3'}), loi(403, 'userRateLimitExceeded'),
                Resp(200, {'user': {'emailAddress': 'a@gmail.com'}})])
    dr, ngu = drive(lambda m, u, kw: next(tra))
    assert dr.about()['user']['emailAddress'] == 'a@gmail.com'
    assert ngu[0] == 3 and len(ngu) == 2 and 1 <= ngu[1] <= 64


@pytest.mark.parametrize('resp, kieu', [(loi(403, 'storageQuotaExceeded'), StoreOutOfSpace),
                                        (loi(403, 'insufficientFilePermissions'), StoreNoPermission),
                                        (loi(403, 'generatedIdNotSupported'), drive_rest.StoreHttpError),   # Sheet + ID dựng sẵn, không phải quyền
                                        (Resp(401, {'error': {}}), StoreNotSignedIn)])
def test_loi_khong_thu_lai(resp, kieu):
    dr, ngu = drive(lambda m, u, kw: resp)
    with pytest.raises(kieu):
        dr.files_get('x')
    assert len(dr.session.goi) == 1 and ngu == []


def test_mat_mang_het_lan_thu_va_token_bi_thu_hoi():
    dr, ngu = drive(lambda m, u, kw: requests.ConnectionError('mất mạng'))
    with pytest.raises(StoreDisconnected):
        dr.files_get('x')
    assert len(dr.session.goi) == drive_rest.MAX_ATTEMPTS and max(ngu) <= drive_rest.MAX_WAIT
    from google.auth.exceptions import RefreshError
    dr, _ = drive(lambda m, u, kw: RefreshError('invalid_grant'))
    with pytest.raises(StoreNotSignedIn, match='đăng nhập lại'):
        dr.about()


def test_het_lan_thu_vi_429_bao_qua_han_muc_khong_phai_mat_mang():
    """T7-201c: hết lần thử vì 429 → câu quá hạn mức, chờ một phút; vì 5xx → "Drive không phản hồi"."""
    dr, _ = drive(lambda m, u, kw: Resp(429, {'error': {}}))
    with pytest.raises(StoreDisconnected, match='quá hạn mức'):
        dr.files_get('x')
    dr, _ = drive(lambda m, u, kw: Resp(503, {'error': {}}))
    with pytest.raises(StoreDisconnected, match='không phản hồi'):
        dr.files_get('x')


def test_khong_co_lenh_xoa_vinh_vien():
    dr, _ = drive(lambda m, u, kw: Resp(204))
    with pytest.raises(ValueError, match='vao_thung_rac'):
        dr._call('DELETE', f'{drive_rest.ROOT_URL}/files/x')
    assert dr.session.goi == []
    assert not [m for m in dir(DriveRest) if 'delete' in m.lower() or m.lower().startswith('xoa')]
    dr.remove_permission('x', 'q1')                              # DELETE chỉ được cho quyền chia sẻ
    assert dr.session.goi[0][0] == 'DELETE' and dr.session.goi[0][1].endswith('/files/x/permissions/q1')
    dr2, _ = drive(lambda m, u, kw: Resp(200, {'id': 'x', 'trashed': kw['json']['trashed']}))
    assert dr2.trash('x')['trashed'] is True and dr2.session.goi[0][0] == 'PATCH'


def test_sao_chep_chep_phia_google():
    dr, _ = drive(lambda m, u, kw: Resp(200, {'id': 'ban_chep'}))
    assert dr.copy('goc', {'name': 'a.pdf', 'parents': ['tm']}, fields='id') == {'id': 'ban_chep'}
    m, u, kw = dr.session.goi[0]
    assert (m, u, kw['json'], kw['params']) == ('POST', f'{drive_rest.ROOT_URL}/files/goc/copy', {'name': 'a.pdf', 'parents': ['tm']}, {'fields': 'id'})


def test_files_list_lat_trang():
    trang = {None: {'files': [{'id': '1'}], 'nextPageToken': 't2'}, 't2': {'files': [{'id': '2'}]}}
    dr, _ = drive(lambda m, u, kw: Resp(200, trang[kw['params'].get('pageToken')]))
    assert [f['id'] for f in dr.files_list("'goc' in parents")] == ['1', '2']


def test_than_json_dung_tran_16mib_doc_tron_du_content_length_khai_nho():
    # #1029: thân JSON đúng trần đọc trọn như cũ; đếm byte thực, Content-Length khai nhỏ không nới / không chặn
    assert drive_rest.RESPONSE_BODY_CAP == 16 * 1024 * 1024
    than = b'{"x":"' + b'a' * (drive_rest.RESPONSE_BODY_CAP - 8) + b'"}'
    resp = Resp(200, content=than, headers={'Content-Length': '1'})
    dr, _ = drive(lambda m, u, kw: resp)
    assert len(dr.files_get('x')['x']) == drive_rest.RESPONSE_BODY_CAP - 8
    assert dr.session.goi[0][2]['stream'] is True and resp.da_dong


@pytest.mark.parametrize('status', [200, 503])
def test_than_json_vuot_tran_16mib_bi_chan_khong_thu_lai(status):
    # #1029: vượt trần (kể cả thân lỗi 503 vốn thử lại) → ResponseBodyTooLarge ngay, một lời gọi, không ngủ thử lại
    resp = Resp(status, content=b'x' * (drive_rest.RESPONSE_BODY_CAP + 1), headers={'Content-Length': '1'})
    dr, ngu = drive(lambda m, u, kw: resp)
    with pytest.raises(drive_rest.ResponseBodyTooLarge, match='16 MiB'):
        dr.files_get('x')
    assert len(dr.session.goi) == 1 and ngu == [] and resp.da_dong


def test_dut_giua_than_json_thu_lai_nhu_loi_mang():
    # Đọc thân theo khúc có trần: đứt giữa thân (ChunkedEncodingError) vẫn thử lại như lỗi mạng lúc gửi yêu cầu
    tra = iter([Resp(200, content=b'{"id":"F1"}', dut_sau=2), Resp(200, content=b'{"id":"F1"}')])
    dr, ngu = drive(lambda m, u, kw: next(tra))
    assert dr.files_get('F1') == {'id': 'F1'}
    assert len(dr.session.goi) == 2 and len(ngu) == 1


def test_tai_noi_dung_file_stream_khong_qua_tran_json(tmp_path, monkeypatch):
    # Trần chỉ cho thân JSON / lỗi đọc vào RAM: nội dung file tải về (stream, ghi thẳng ra đĩa) lớn hơn trần vẫn tải trọn;
    # thân lỗi của lượt tải đó vẫn bị chặn bởi trần
    monkeypatch.setattr(drive_rest, 'RESPONSE_BODY_CAP', 1024)
    du_lieu = os.urandom(5000)
    dr, _ = drive(lambda m, u, kw: Resp(200, {'version': '1', 'md5Checksum': 'x'}) if 'fields' in (kw.get('params') or {}) else Resp(200, content=du_lieu))
    dich = tmp_path / 'lon.bin'
    dr.download('F1', dich)
    assert dich.read_bytes() == du_lieu
    dr, ngu = drive(lambda m, u, kw: Resp(200, {'version': '1', 'md5Checksum': 'x'}) if 'fields' in (kw.get('params') or {})
                    else Resp(503, content=b'x' * 1025))
    with pytest.raises(drive_rest.ResponseBodyTooLarge, match='trần'):
        dr.download('F1', tmp_path / 'loi.bin')
    assert ngu == [] and not (tmp_path / 'loi.bin').exists()


# ---------- tải lên ----------

def test_tai_len_mot_lan_multipart(tmp_path):
    f = tmp_path / 'tong_ket.json'
    f.write_bytes('{"so": "Bích Động"}'.encode())
    dr, _ = drive(lambda m, u, kw: Resp(200, {'id': 'F1'}))
    meta = {'id': 'F1', 'name': f.name, 'parents': ['P'], 'properties': {'gp': 'abc'}}
    assert dr.upload(f, meta)['id'] == 'F1'
    method, url, kw = dr.session.goi[0]
    assert method == 'POST' and url.endswith('/upload/drive/v3/files') and kw['params']['uploadType'] == 'multipart'
    ranh = kw['headers']['Content-Type'].split('boundary=')[1]
    assert kw['data'].count(ranh.encode()) == 3 and '"parents": ["P"]'.encode() in kw['data'] and f.read_bytes() in kw['data']


def test_tai_len_id_dung_san_da_toi_noi_tra_409(tmp_path):
    f = tmp_path / 'a.json'
    f.write_bytes(b'{}')

    def xu_ly(m, u, kw):
        return Resp(409, {'error': {'errors': [{'reason': 'duplicate'}]}}) if m == 'POST' else Resp(200, {'id': 'F9', 'size': '2'})
    dr, _ = drive(xu_ly)
    assert dr.upload(f, {'id': 'F9', 'name': 'a.json'})['id'] == 'F9'
    assert [g[0] for g in dr.session.goi] == ['POST', 'GET']


class MayChuNoiTiep:
    """Drive giả cho tải lên nối tiếp: ghép khối theo Content-Range, có thể làm đứt mạng ở lần PUT thứ n
    hoặc báo phiên cũ hết hạn."""

    def __init__(self, tong, dut_o_lan=None, uri_het_han=()):
        self.tong, self.dut_o_lan, self.uri_het_han = tong, dut_o_lan, set(uri_het_han)
        self.nhan, self.so_phien, self.so_put = {}, 0, 0

    def __call__(self, m, u, kw):
        if m in ('POST', 'PATCH') and kw['params'].get('uploadType') == 'resumable':
            assert kw['headers']['X-Upload-Content-Length'] == str(self.tong)
            self.so_phien += 1
            uri = f'https://upload.test/phien{self.so_phien}'
            self.nhan[uri] = bytearray()
            return Resp(200, {}, {'Location': uri})
        assert m == 'PUT'
        if u in self.uri_het_han:
            return Resp(404, {'error': {}})
        buf, cr = self.nhan[u], kw['headers']['Content-Range']
        if cr == f'bytes */{self.tong}':
            if len(buf) == self.tong:
                return Resp(200, {'id': 'FX', 'size': str(self.tong)})
            return Resp(308, None, {'Range': f'bytes=0-{len(buf) - 1}'} if buf else {})
        self.so_put += 1
        dau = int(cr.split()[1].split('-')[0])
        assert dau == len(buf), 'gửi lệch vị trí'
        if self.so_put == self.dut_o_lan:
            buf.extend(kw['data'][:1000])          # Drive nhận một phần rồi đứt
            return requests.ConnectionError('đứt')
        buf.extend(kw['data'])
        if len(buf) == self.tong:
            return Resp(200, {'id': 'FX', 'size': str(self.tong)})
        return Resp(308, None, {'Range': f'bytes=0-{len(buf) - 1}'})


@pytest.fixture
def khoi_nho(monkeypatch):
    monkeypatch.setattr(drive_rest, 'CHUNK', 256 * 1024)
    monkeypatch.setattr(drive_rest, 'RESUMABLE_THRESHOLD', 100 * 1024)


def test_tai_len_noi_tiep_dut_mang_thi_gui_tiep(tmp_path, khoi_nho):
    f = tmp_path / 'trang_p1.png'
    du_lieu = os.urandom(700 * 1024)
    f.write_bytes(du_lieu)
    may = MayChuNoiTiep(len(du_lieu), dut_o_lan=2)
    dr, _ = drive(may)
    uri_luu, tien = [], []
    kq = dr.upload(f, {'id': 'FX', 'name': f.name}, save_uri=uri_luu.append, progress=lambda a, b: tien.append((a, b)))
    assert kq['id'] == 'FX' and bytes(may.nhan['https://upload.test/phien1']) == du_lieu
    assert uri_luu == ['https://upload.test/phien1'] and tien[-1] == (len(du_lieu), len(du_lieu)) and may.so_phien == 1


def test_tai_len_noi_tiep_phien_cu_het_han_lam_lai(tmp_path, khoi_nho):
    f = tmp_path / 'trang_p2.png'
    du_lieu = os.urandom(300 * 1024)
    f.write_bytes(du_lieu)
    may = MayChuNoiTiep(len(du_lieu), uri_het_han={'https://upload.test/cu'})
    dr, _ = drive(may)
    assert dr.upload(f, {'name': f.name}, file_id='FX', resume_uri='https://upload.test/cu')['id'] == 'FX'
    assert bytes(may.nhan['https://upload.test/phien1']) == du_lieu
    assert any(g[0] == 'PATCH' and g[1].endswith('/upload/drive/v3/files/FX') for g in dr.session.goi)


def test_than_json_tai_len_noi_tiep_vuot_tran_bi_chan(tmp_path, khoi_nho, monkeypatch):
    # #1029: đường tải lên nối tiếp không qua _call (hỏi vị trí, gửi khối) cũng đọc thân JSON / lỗi có trần
    monkeypatch.setattr(drive_rest, 'RESPONSE_BODY_CAP', 1024)
    dr, ngu = drive(lambda m, u, kw: Resp(200, content=b'x' * 1025))
    with pytest.raises(drive_rest.ResponseBodyTooLarge, match='trần'):
        dr._query_position('https://upload.test/phien', 10)
    assert ngu == []

    def xu_ly(m, u, kw):
        if kw.get('params', {}).get('uploadType') == 'resumable':
            return Resp(200, {}, {'Location': 'https://upload.test/phien1'})
        return Resp(200, content=b'x' * 1025)
    f = tmp_path / 'lon.png'
    f.write_bytes(os.urandom(200 * 1024))
    dr, _ = drive(xu_ly)
    with pytest.raises(drive_rest.ResponseBodyTooLarge, match='trần'):
        dr.upload(f, {'name': f.name})


# ---------- tải về ----------

def _thong_tin(kw):
    """Lời gọi files.get lấy dấu bản (version + md5Checksum) trước khi tải — không phải lời gọi lấy nội dung (alt=media)."""
    return 'fields' in (kw.get('params') or {})


def _drive_tai_ve(ban, du_lieu, dut_sau=None, loi_mang=False):
    """Drive giả cho tải về: trả version + md5 của bản hiện tại, nội dung (đứt sau dut_sau byte lần đầu; loi_mang: mọi lần xin tiếp đều
    đứt), ghi lại header Range của từng lời gọi nội dung."""
    tra = []

    def xu_ly(m, u, kw):
        if _thong_tin(kw):
            return Resp(200, {'version': str(ban), 'md5Checksum': drive_rest.hashlib.md5(du_lieu).hexdigest()})
        rng = kw['headers'].get('Range')
        tra.append(rng)
        if rng is None:
            return Resp(200, content=du_lieu, dut_sau=dut_sau)
        if loi_mang:
            return Resp(206, content=b'', dut_sau=0)       # đứt ngay khi đang nhận nội dung (ChunkedEncodingError trong vòng tải về)
        dau = int(rng.split('=')[1].rstrip('-'))
        return Resp(206, content=du_lieu[dau:])
    dr, _ = drive(xu_ly)
    return dr, tra


def test_tai_ve_dut_giua_chung_xin_tiep_va_kiem_sha(tmp_path):
    du_lieu = os.urandom(3 * 1024 * 1024 + 17)
    sha = drive_rest.hashlib.sha256(du_lieu).hexdigest()
    dr, tra = _drive_tai_ve(1, du_lieu, dut_sau=1024 * 1024)
    dich = tmp_path / 'ho_so' / 'U1.pdf'
    assert dr.download('F1', dich, expected_sha256=sha.upper()) == sha
    assert dich.read_bytes() == du_lieu and not (tmp_path / 'ho_so' / 'U1.pdf.part').exists()
    assert not (tmp_path / 'ho_so' / 'U1.pdf.part.json').exists()                      # dấu bản dọn cùng .part
    assert tra == [None, f'bytes={1024 * 1024}-']


def test_tai_ve_lech_sha_khong_de_lai_file(tmp_path):
    dr, _ = drive(lambda m, u, kw: Resp(200, {'version': '1', 'md5Checksum': 'x'}) if _thong_tin(kw) else Resp(200, content=b'noi dung'))
    dich = tmp_path / 'a.json'
    with pytest.raises(StoreError, match='lệch sha256'):
        dr.download('F1', dich, expected_sha256='0' * 64)
    assert not dich.exists() and not (tmp_path / 'a.json.part').exists() and not (tmp_path / 'a.json.part.json').exists()


def _tai_dut_hang(tmp_path, ban, du_lieu):
    """Lần tải đầu đứt sau 1 MiB rồi mọi lần xin tiếp đều mất mạng → StoreDisconnected, để lại .part (1 MiB của bản `ban`) + dấu bản."""
    dr, tra = _drive_tai_ve(ban, du_lieu, dut_sau=1024 * 1024, loi_mang=True)
    dich = tmp_path / 'U1.pdf'
    with pytest.raises(StoreDisconnected, match='phần đã tải giữ ở U1.pdf.part'):
        dr.download('F1', dich)
    tam, dau = tmp_path / 'U1.pdf.part', tmp_path / 'U1.pdf.part.json'
    assert tam.stat().st_size == 1024 * 1024 and tam.read_bytes() == du_lieu[:1024 * 1024]
    assert json.loads(dau.read_text(encoding='utf-8')) == {'version': str(ban), 'md5': drive_rest.hashlib.md5(du_lieu).hexdigest()}
    return dich, tam, dau


def test_tai_ve_part_sot_cung_ban_thi_noi_tiep(tmp_path):
    """.part của lần trước + Drive vẫn bản đó (version, md5 khớp dấu) → xin tiếp bằng Range từ byte đã có, file ghép đúng."""
    du_lieu = os.urandom(2 * 1024 * 1024 + 5)
    dich, tam, dau = _tai_dut_hang(tmp_path, 7, du_lieu)
    dr, tra = _drive_tai_ve(7, du_lieu)
    assert dr.download('F1', dich) == drive_rest.hashlib.sha256(du_lieu).hexdigest()
    assert dich.read_bytes() == du_lieu and not tam.exists() and not dau.exists()
    assert tra == [f'bytes={1024 * 1024}-']


def test_tai_ve_part_sot_khac_ban_thi_tai_lai_tu_dau(tmp_path):
    """Rà soát 11/11/2026: .part sót (bản 7) mà Drive đã có bản 8 nội dung khác → KHÔNG nối tiếp (file lai hai bản), bỏ .part, tải từ đầu
    (không header Range); dấu bản thiếu / hỏng cũng tải lại từ đầu."""
    cu, moi = os.urandom(2 * 1024 * 1024 + 5), os.urandom(2 * 1024 * 1024 + 5)
    dich, tam, dau = _tai_dut_hang(tmp_path, 7, cu)
    dr, tra = _drive_tai_ve(8, moi)
    assert dr.download('F1', dich) == drive_rest.hashlib.sha256(moi).hexdigest()
    assert dich.read_bytes() == moi and not tam.exists() and not dau.exists()
    assert tra == [None]
    # .part không có dấu (bản cũ của chương trình / dấu hỏng) → cũng tải lại từ đầu
    tam.write_bytes(cu[:1000])
    dau.write_text('hỏng', encoding='utf-8')
    dr, tra = _drive_tai_ve(8, moi)
    dich.unlink()
    assert dr.download('F1', dich) == drive_rest.hashlib.sha256(moi).hexdigest() and dich.read_bytes() == moi and tra == [None]
    tam.write_bytes(cu[:1000])
    dr, tra = _drive_tai_ve(8, moi)
    dich.unlink()
    assert dr.download('F1', dich) == drive_rest.hashlib.sha256(moi).hexdigest() and tra == [None]


MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def test_xuat_sheet_ra_xlsx_dung_export(tmp_path):
    dr, _ = drive(lambda m, u, kw: Resp(200, content=b'PK...'))
    dr.download('S1', tmp_path / 'ra_soat.xlsx', export_mime=MIME_XLSX)
    m, u, kw = dr.session.goi[0]
    assert u.endswith('/files/S1/export') and kw['params']['mimeType'] == MIME_XLSX


# ---------- kho_dang_nhap.py ----------

class FakeCreds:
    refresh_token = 'rt'

    def to_json(self):
        return '{}'


def _fake_sign_in(monkeypatch, email):
    import kho_dang_nhap
    saved = []
    monkeypatch.setattr(xac_thuc, 'browser_sign_in', lambda email_hint=None: FakeCreds())
    monkeypatch.setattr(xac_thuc, 'save_token', lambda creds: saved.append(creds) or config.STORE_TOKEN_FILE)
    monkeypatch.setattr(xac_thuc, 'session_from_creds', lambda creds: Phien(lambda m, u, kw: Resp(200, {'user': {'emailAddress': email}})))
    monkeypatch.setenv(config.STORE_EMAIL_ENV, 'kho.gtdd@gmail.com')
    return kho_dang_nhap, saved


def test_vault_sign_in_saves_token_only_for_vault_account(monkeypatch, capsys):
    mod, saved = _fake_sign_in(monkeypatch, 'nguoi.lam@gmail.com')
    assert mod.main(['--kho']) == 1 and saved == []
    assert 'KHÔNG lưu token' in capsys.readouterr().out
    mod, saved = _fake_sign_in(monkeypatch, 'Kho.GTDD@gmail.com')             # Gmail không phân biệt hoa thường
    assert mod.main(['--kho']) == 0 and len(saved) == 1
    assert 'Kho.GTDD@gmail.com (tài khoản kho)' in capsys.readouterr().out


def test_sign_in_requires_vault_flag_and_status(monkeypatch, capsys):
    """Đăng nhập Gmail từng người đã gỡ: thiếu --kho là lỗi tham số, không mở trình duyệt."""
    mod, saved = _fake_sign_in(monkeypatch, 'kho.gtdd@gmail.com')
    with pytest.raises(SystemExit) as e:
        mod.main([])
    assert e.value.code == 2 and saved == []
    capsys.readouterr()
    assert mod.main(['--kho', '--trang-thai']) == 1 and 'chưa đăng nhập tài khoản kho' in capsys.readouterr().out
    monkeypatch.setattr(xac_thuc, 'has_token', lambda: True)
    monkeypatch.setattr(xac_thuc, 'http_session', lambda: Phien(lambda m, u, kw: Resp(200, {
        'user': {'emailAddress': 'kho.gtdd@gmail.com'}, 'storageQuota': {'usage': str(2 * 1024 ** 3)}})))
    assert mod.main(['--kho', '--trang-thai']) == 0
    assert 'kho.gtdd@gmail.com — đã dùng 2.0 GB / không giới hạn' in capsys.readouterr().out


@pytest.mark.parametrize('error, sentence', [(RuntimeError('access_denied'), 'bấm Hủy'), (Warning('Scope has changed from a to b'), 'Chưa tích đủ quyền'),
                                    (RuntimeError('mất mạng giả'), 'Lỗi RuntimeError (mất mạng giả)')])
def test_sign_in_library_error_is_one_vietnamese_line(monkeypatch, capsys, error, sentence):
    mod, _ = _fake_sign_in(monkeypatch, 'kho.gtdd@gmail.com')

    def fail(email_hint=None):
        raise error
    monkeypatch.setattr(xac_thuc, 'browser_sign_in', fail)
    assert mod.main(['--kho']) == 1
    output = capsys.readouterr().out
    assert output.startswith('✗ ') and sentence in output and 'Traceback' not in output


def test_may_chu_dang_nhap_drive_so_gmail_voi_token_kho(monkeypatch):
    """trung_tam/trien_khai/dang_nhap_drive.py: lấy Gmail của token kho trên máy để so; máy chưa đăng nhập kho → không so."""
    dn = pytest.importorskip('trung_tam.trien_khai.dang_nhap_drive')
    monkeypatch.setattr(dn, '_email', {'t-kho': 'kho@gmail.com'}.__getitem__)
    kho = type('C', (), {'token': 't-kho', 'refresh': lambda self, req: None})()
    monkeypatch.setattr(xac_thuc, 'read_token', lambda: kho)
    assert dn.store_gmail() == 'kho@gmail.com'
    monkeypatch.setattr(xac_thuc, 'read_token', lambda: None)
    assert dn.store_gmail() is None


def test_cau_hinh_gmail_kho_mac_dinh_va_bien_moi_truong_de(monkeypatch):
    monkeypatch.setattr(config, 'STORE_EMAIL_DEFAULT', 'mac.dinh@gmail.com')
    assert config.vault_email() == 'mac.dinh@gmail.com'
    monkeypatch.setenv(config.STORE_EMAIL_ENV, ' khac@gmail.com ')
    assert config.vault_email() == 'khac@gmail.com'


def test_phien_xin_gzip_va_tai_ve_khong_nen(tmp_path):
    """Phiên HTTP xin gzip đúng điều kiện của Google (Accept-Encoding: gzip + "gzip" trong User-Agent); tải nội dung file xin bản
    không nén (Range tính đúng byte khi tải tiếp)."""
    from google.oauth2.credentials import Credentials
    s = xac_thuc.session_from_creds(Credentials(token='gia'))
    assert s.headers['Accept-Encoding'] == 'gzip' and 'gzip' in s.headers['User-Agent']
    # tai_ve hỏi version + md5 trước (rà soát 11/11/2026) rồi mới tải nội dung — lời gọi cuối là lời tải nội dung
    dr, _ = drive(lambda m, u, kw: Resp(200, {'version': '1', 'md5Checksum': ''}) if _thong_tin(kw) else Resp(200, content=b'abc'))
    dr.download('F1', tmp_path / 'x.bin')
    assert dr.session.goi[-1][2]['headers']['Accept-Encoding'] == 'identity' and (tmp_path / 'x.bin').read_bytes() == b'abc'


# ---------- máy còn đặt chế độ kho Drive đã gỡ ----------

@pytest.fixture
def may_chua_dat(tmp_path, monkeypatch):
    """Máy không đặt gì, data/cau_hinh.json trong cây tạm (dia_ban_tam trỏ DATA_ROOT; CONFIG_FILE theo đó)."""
    f = tmp_path / 'cau_hinh.json'
    monkeypatch.delenv(config.STORE_BACKEND_ENV, raising=False)
    monkeypatch.setattr(config, 'CONFIG_FILE', f)
    return f


def test_may_dat_che_do_kho_bao_ro_va_khong_tu_sua_cau_hinh(may_chua_dat, monkeypatch):
    f = may_chua_dat
    assert config.removed_drive_store_error() == ''
    f.write_text('hỏng{', encoding='utf-8')
    assert config.removed_drive_store_error() == ''                                 # file hỏng: như không đặt
    noi_dung = json.dumps({'kho': 'Drive', 'dia_ban': 't/p'})
    f.write_text(noi_dung, encoding='utf-8')
    cau = config.removed_drive_store_error()
    for x in ('Chế độ kho Drive (GTDD) đã gỡ', '"kho": "drive" trong data/cau_hinh.json', 'Dữ liệu vẫn nguyên trên Google Drive', 'Về chế độ máy', 'docs/kho-drive.md'):
        assert x in cau, x
    with pytest.raises(SystemExit, match='Chế độ kho Drive'):
        config.block_removed_drive_store()
    assert f.read_text(encoding='utf-8') == noi_dung
    monkeypatch.setenv(config.STORE_BACKEND_ENV, 'local')                       # biến đè cau_hinh.json như trước
    assert config.removed_drive_store_error() == ''
    monkeypatch.setenv(config.STORE_BACKEND_ENV, ' DRIVE ')
    assert 'biến môi trường KHO_BACKEND=drive' in config.removed_drive_store_error()


def test_kho_da_go_bo_qua_goc_du_lieu_chi_ro_va_ban_mot_trang(may_chua_dat, monkeypatch, tmp_path):
    monkeypatch.setenv(config.STORE_BACKEND_ENV, 'drive')
    with pytest.raises(SystemExit):
        config.apply_locality(type('A', (), {'dia_ban': None})())
    monkeypatch.setenv(config.DATA_ROOT_ENV, str(tmp_path))                   # máy thợ / máy chủ: gốc do bên gọi chỉ rõ
    config.block_removed_drive_store()
    monkeypatch.delenv(config.DATA_ROOT_ENV)
    for co in ('REVIEW_ONLY', 'RENAME_ONLY'):
        with monkeypatch.context() as m:
            m.setattr(config, co, True)
            assert config.removed_drive_store_error() == ''
