"""Nền kho Drive (scripts/kho/): định danh, token, gọi REST Drive và Sheets — chạy với phiên HTTP giả, không gọi mạng."""

import json
import os

import pytest
import requests
from requests.structures import CaseInsensitiveDict

import config
from kho import dinh_danh, drive_rest, xac_thuc
from kho.drive_rest import DriveRest
from kho.loi import KhoChuaDangNhap, KhoHetDungLuong, KhoKhongCoQuyen, KhoLoi, KhoMatKetNoi


class Resp:
    def __init__(self, status=200, body=None, headers=None, content=b'', dut_sau=None):
        self.status_code, self._body, self._content, self._dut_sau = status, body, content, dut_sau
        self.headers = CaseInsensitiveDict(headers or {})

    @property
    def text(self):
        return json.dumps(self._body) if self._body is not None else ''

    def json(self):
        if self._body is None:
            raise ValueError('không có JSON')
        return self._body

    def iter_content(self, n):
        if self._dut_sau is not None:
            yield self._content[:self._dut_sau]
            raise requests.exceptions.ChunkedEncodingError('đứt giữa chừng')
        for i in range(0, len(self._content), n):
            yield self._content[i:i + n]

    def close(self):
        pass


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
    dr = DriveRest(Phien(xu_ly), ngu=ngu.append)
    return dr, ngu


# ---------- định danh ----------

def test_chuan_duong_dan_nfc_gach_cheo_va_khoa_so_sanh():
    nfd = 'bac_ninh\\viet_yen/dot/Bích Động/'
    assert dinh_danh.chuan_duong_dan(nfd) == 'bac_ninh/viet_yen/dot/Bích Động'
    assert dinh_danh.ma_gp(nfd) == dinh_danh.ma_gp('bac_ninh/viet_yen/dot/Bích Động') and len(dinh_danh.ma_gp(nfd)) == 32
    assert dinh_danh.khoa_so_sanh('A/Ra_Soat.xlsx') == dinh_danh.khoa_so_sanh('a/ra_soat.XLSX')
    assert dinh_danh.ma_gp('A/Ra_Soat.xlsx') != dinh_danh.ma_gp('a/ra_soat.xlsx')
    assert dinh_danh.cha('a/b/c.json') == 'a/b' and dinh_danh.ten('a/b/c.json') == 'c.json' and dinh_danh.cha('a') == ''


@pytest.mark.parametrize('xau', ['', '/', 'a/../b', 'a/./b', 'a/b:c', 'a/b?'])
def test_chuan_duong_dan_tu_choi(xau):
    with pytest.raises(ValueError):
        dinh_danh.chuan_duong_dan(xau)


def test_thuoc_tinh_vua_gioi_han_124_byte():
    dai = 'Phiên rà soát tổ dân phố Bích Động ' * 6
    tt = dinh_danh.thuoc_tinh('bac_ninh/viet_yen/dot/x/ra_soat.xlsx', dinh_danh.SHEET, ma_phien=dai, may='MAY01')
    assert tt['gk'] == 'sheet' and tt['gm'] == 'MAY01' and 'gj' not in tt
    assert all(len(k.encode()) + len(v.encode()) <= 124 for k, v in tt.items())
    assert dai.startswith(tt['gd'])                       # cắt đúng biên ký tự, không vỡ chữ có dấu
    with pytest.raises(ValueError):
        dinh_danh.thuoc_tinh('a', 'la')


def test_ten_tren_drive_truy_van_va_chon_ban_chinh():
    assert dinh_danh.ten_tren_drive('dot/p/ra_soat.xlsx', dinh_danh.SHEET) == 'ra_soat'
    assert dinh_danh.ten_tren_drive('dot/p/bao_cao/BaoCao.xlsx', dinh_danh.NHI_PHAN) == 'BaoCao.xlsx'
    q = dinh_danh.truy_van_theo_gp("id'x", 'a/b')
    assert "'id\\'x' in parents" in q and dinh_danh.ma_gp('a/b') in q and 'trashed = false' in q
    files = [{'id': 'b', 'createdTime': '2026-10-26T01:00:00Z'}, {'id': 'a', 'createdTime': '2026-10-26T01:00:00Z'},
             {'id': 'c', 'createdTime': '2026-10-26T00:59:00Z'}]
    chinh, thua = dinh_danh.chon_ban_chinh(files)
    assert chinh['id'] == 'c' and [f['id'] for f in thua] == ['a', 'b']
    assert dinh_danh.chon_ban_chinh([]) == (None, [])


# ---------- token ----------

@pytest.fixture
def token_tam(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'KHO_TOKEN_FILES', {'nguoi': tmp_path / 'nguoi.dpapi', 'kho': tmp_path / 'kho.dpapi'})
    return tmp_path


def test_token_ma_hoa_dpapi_khu_hoi(token_tam):
    pytest.importorskip('win32crypt')
    from google.oauth2.credentials import Credentials
    creds = Credentials(token=None, refresh_token='rt-bi-mat-123', client_id='cid', client_secret='cs',
                        token_uri='https://oauth2.googleapis.com/token', scopes=list(xac_thuc.PHAM_VI))
    f = xac_thuc.luu_token(creds, 'nguoi')
    assert b'rt-bi-mat-123' not in f.read_bytes() and not list(token_tam.glob('*.tmp'))
    assert xac_thuc.co_token('nguoi') and not xac_thuc.co_token('kho')
    assert xac_thuc.doc_token('nguoi').refresh_token == 'rt-bi-mat-123'
    assert xac_thuc.dang_xuat('nguoi') and not xac_thuc.co_token('nguoi') and not xac_thuc.dang_xuat('nguoi')


def test_token_hong_hoac_chua_dang_nhap_bao_dang_nhap_lai(token_tam):
    pytest.importorskip('win32crypt')
    with pytest.raises(KhoChuaDangNhap, match='kho_dang_nhap.py --kho'):
        xac_thuc.phien_http('kho')
    (token_tam / 'nguoi.dpapi').write_bytes(b'khong phai dpapi')
    with pytest.raises(KhoChuaDangNhap, match='không giải mã được'):
        xac_thuc.doc_token('nguoi')
    with pytest.raises(ValueError):
        xac_thuc.duong_dan_token('admin')


def test_thieu_client_file(tmp_path):
    with pytest.raises(KhoChuaDangNhap, match='Desktop'):
        xac_thuc.dang_nhap_trinh_duyet(client_file=tmp_path / 'khong_co.json')


def test_client_sai_loai_web_bi_chan(tmp_path):
    """File tải từ client "Web application" (khóa 'web') không dùng được với đăng nhập 127.0.0.1 cổng ngẫu nhiên."""
    web, desk, hong = tmp_path / 'web.json', tmp_path / 'desk.json', tmp_path / 'hong.json'
    web.write_text(json.dumps({'web': {'client_id': 'x.apps.googleusercontent.com'}}), encoding='utf-8')
    desk.write_text(json.dumps({'installed': {'client_id': 'x.apps.googleusercontent.com'}}), encoding='utf-8')
    hong.write_text('không phải json', encoding='utf-8')
    assert xac_thuc.kiem_client(desk) is None and 'không đọc được' in xac_thuc.kiem_client(hong)
    with pytest.raises(KhoChuaDangNhap, match='Web application.*Desktop app'):
        xac_thuc.dang_nhap_trinh_duyet(client_file=web)


# ---------- gọi REST: thử lại, phân loại lỗi ----------

def test_thu_lai_429_theo_retry_after_va_403_gioi_han_toc_do():
    tra = iter([Resp(429, {'error': {}}, {'Retry-After': '3'}), loi(403, 'userRateLimitExceeded'),
                Resp(200, {'user': {'emailAddress': 'a@gmail.com'}})])
    dr, ngu = drive(lambda m, u, kw: next(tra))
    assert dr.about()['user']['emailAddress'] == 'a@gmail.com'
    assert ngu[0] == 3 and len(ngu) == 2 and 1 <= ngu[1] <= 64


@pytest.mark.parametrize('resp, kieu', [(loi(403, 'storageQuotaExceeded'), KhoHetDungLuong),
                                        (loi(403, 'insufficientFilePermissions'), KhoKhongCoQuyen),
                                        (loi(403, 'generatedIdNotSupported'), drive_rest.KhoLoiHttp),   # Sheet + ID dựng sẵn, không phải quyền
                                        (Resp(401, {'error': {}}), KhoChuaDangNhap)])
def test_loi_khong_thu_lai(resp, kieu):
    dr, ngu = drive(lambda m, u, kw: resp)
    with pytest.raises(kieu):
        dr.files_get('x')
    assert len(dr.phien.goi) == 1 and ngu == []


def test_mat_mang_het_lan_thu_va_token_bi_thu_hoi():
    dr, ngu = drive(lambda m, u, kw: requests.ConnectionError('mất mạng'))
    with pytest.raises(KhoMatKetNoi):
        dr.files_get('x')
    assert len(dr.phien.goi) == drive_rest.SO_LAN_THU and max(ngu) <= drive_rest.CHO_TOI_DA
    from google.auth.exceptions import RefreshError
    dr, _ = drive(lambda m, u, kw: RefreshError('invalid_grant'))
    with pytest.raises(KhoChuaDangNhap, match='đăng nhập lại'):
        dr.about()


def test_khong_co_lenh_xoa_vinh_vien():
    dr, _ = drive(lambda m, u, kw: Resp(204))
    with pytest.raises(ValueError, match='vao_thung_rac'):
        dr._goi('DELETE', f'{drive_rest.GOC}/files/x')
    assert dr.phien.goi == []
    assert not [m for m in dir(DriveRest) if 'delete' in m.lower() or m.lower().startswith('xoa')]
    dr.quyen_bo('x', 'q1')                              # DELETE chỉ được cho quyền chia sẻ
    assert dr.phien.goi[0][0] == 'DELETE' and dr.phien.goi[0][1].endswith('/files/x/permissions/q1')
    dr2, _ = drive(lambda m, u, kw: Resp(200, {'id': 'x', 'trashed': kw['json']['trashed']}))
    assert dr2.vao_thung_rac('x')['trashed'] is True and dr2.phien.goi[0][0] == 'PATCH'


def test_files_list_lat_trang():
    trang = {None: {'files': [{'id': '1'}], 'nextPageToken': 't2'}, 't2': {'files': [{'id': '2'}]}}
    dr, _ = drive(lambda m, u, kw: Resp(200, trang[kw['params'].get('pageToken')]))
    assert [f['id'] for f in dr.files_list("'goc' in parents")] == ['1', '2']


# ---------- tải lên ----------

def test_tai_len_mot_lan_multipart(tmp_path):
    f = tmp_path / 'tong_ket.json'
    f.write_bytes('{"so": "Bích Động"}'.encode())
    dr, _ = drive(lambda m, u, kw: Resp(200, {'id': 'F1'}))
    meta = {'id': 'F1', 'name': f.name, 'parents': ['P'], 'properties': {'gp': 'abc'}}
    assert dr.tai_len(f, meta)['id'] == 'F1'
    method, url, kw = dr.phien.goi[0]
    assert method == 'POST' and url.endswith('/upload/drive/v3/files') and kw['params']['uploadType'] == 'multipart'
    ranh = kw['headers']['Content-Type'].split('boundary=')[1]
    assert kw['data'].count(ranh.encode()) == 3 and '"parents": ["P"]'.encode() in kw['data'] and f.read_bytes() in kw['data']


def test_tai_len_id_dung_san_da_toi_noi_tra_409(tmp_path):
    f = tmp_path / 'a.json'
    f.write_bytes(b'{}')

    def xu_ly(m, u, kw):
        return Resp(409, {'error': {'errors': [{'reason': 'duplicate'}]}}) if m == 'POST' else Resp(200, {'id': 'F9', 'size': '2'})
    dr, _ = drive(xu_ly)
    assert dr.tai_len(f, {'id': 'F9', 'name': 'a.json'})['id'] == 'F9'
    assert [g[0] for g in dr.phien.goi] == ['POST', 'GET']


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
    monkeypatch.setattr(drive_rest, 'KHOI', 256 * 1024)
    monkeypatch.setattr(drive_rest, 'NGUONG_NOI_TIEP', 100 * 1024)


def test_tai_len_noi_tiep_dut_mang_thi_gui_tiep(tmp_path, khoi_nho):
    f = tmp_path / 'trang_p1.png'
    du_lieu = os.urandom(700 * 1024)
    f.write_bytes(du_lieu)
    may = MayChuNoiTiep(len(du_lieu), dut_o_lan=2)
    dr, _ = drive(may)
    uri_luu, tien = [], []
    kq = dr.tai_len(f, {'id': 'FX', 'name': f.name}, luu_uri=uri_luu.append, tien_do=lambda a, b: tien.append((a, b)))
    assert kq['id'] == 'FX' and bytes(may.nhan['https://upload.test/phien1']) == du_lieu
    assert uri_luu == ['https://upload.test/phien1'] and tien[-1] == (len(du_lieu), len(du_lieu)) and may.so_phien == 1


def test_tai_len_noi_tiep_phien_cu_het_han_lam_lai(tmp_path, khoi_nho):
    f = tmp_path / 'trang_p2.png'
    du_lieu = os.urandom(300 * 1024)
    f.write_bytes(du_lieu)
    may = MayChuNoiTiep(len(du_lieu), uri_het_han={'https://upload.test/cu'})
    dr, _ = drive(may)
    assert dr.tai_len(f, {'name': f.name}, file_id='FX', uri_tiep='https://upload.test/cu')['id'] == 'FX'
    assert bytes(may.nhan['https://upload.test/phien1']) == du_lieu
    assert any(g[0] == 'PATCH' and g[1].endswith('/upload/drive/v3/files/FX') for g in dr.phien.goi)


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
    assert dr.tai_ve('F1', dich, sha256_mong_doi=sha.upper()) == sha
    assert dich.read_bytes() == du_lieu and not (tmp_path / 'ho_so' / 'U1.pdf.part').exists()
    assert not (tmp_path / 'ho_so' / 'U1.pdf.part.json').exists()                      # dấu bản dọn cùng .part
    assert tra == [None, f'bytes={1024 * 1024}-']


def test_tai_ve_lech_sha_khong_de_lai_file(tmp_path):
    dr, _ = drive(lambda m, u, kw: Resp(200, {'version': '1', 'md5Checksum': 'x'}) if _thong_tin(kw) else Resp(200, content=b'noi dung'))
    dich = tmp_path / 'a.json'
    with pytest.raises(KhoLoi, match='lệch sha256'):
        dr.tai_ve('F1', dich, sha256_mong_doi='0' * 64)
    assert not dich.exists() and not (tmp_path / 'a.json.part').exists() and not (tmp_path / 'a.json.part.json').exists()


def _tai_dut_hang(tmp_path, ban, du_lieu):
    """Lần tải đầu đứt sau 1 MiB rồi mọi lần xin tiếp đều mất mạng → KhoMatKetNoi, để lại .part (1 MiB của bản `ban`) + dấu bản."""
    dr, tra = _drive_tai_ve(ban, du_lieu, dut_sau=1024 * 1024, loi_mang=True)
    dich = tmp_path / 'U1.pdf'
    with pytest.raises(KhoMatKetNoi, match='phần đã tải giữ ở U1.pdf.part'):
        dr.tai_ve('F1', dich)
    tam, dau = tmp_path / 'U1.pdf.part', tmp_path / 'U1.pdf.part.json'
    assert tam.stat().st_size == 1024 * 1024 and tam.read_bytes() == du_lieu[:1024 * 1024]
    assert json.loads(dau.read_text(encoding='utf-8')) == {'version': str(ban), 'md5': drive_rest.hashlib.md5(du_lieu).hexdigest()}
    return dich, tam, dau


def test_tai_ve_part_sot_cung_ban_thi_noi_tiep(tmp_path):
    """.part của lần trước + Drive vẫn bản đó (version, md5 khớp dấu) → xin tiếp bằng Range từ byte đã có, file ghép đúng."""
    du_lieu = os.urandom(2 * 1024 * 1024 + 5)
    dich, tam, dau = _tai_dut_hang(tmp_path, 7, du_lieu)
    dr, tra = _drive_tai_ve(7, du_lieu)
    assert dr.tai_ve('F1', dich) == drive_rest.hashlib.sha256(du_lieu).hexdigest()
    assert dich.read_bytes() == du_lieu and not tam.exists() and not dau.exists()
    assert tra == [f'bytes={1024 * 1024}-']


def test_tai_ve_part_sot_khac_ban_thi_tai_lai_tu_dau(tmp_path):
    """Rà soát 11/11/2026: .part sót (bản 7) mà Drive đã có bản 8 nội dung khác → KHÔNG nối tiếp (file lai hai bản), bỏ .part, tải từ đầu
    (không header Range); dấu bản thiếu / hỏng cũng tải lại từ đầu."""
    cu, moi = os.urandom(2 * 1024 * 1024 + 5), os.urandom(2 * 1024 * 1024 + 5)
    dich, tam, dau = _tai_dut_hang(tmp_path, 7, cu)
    dr, tra = _drive_tai_ve(8, moi)
    assert dr.tai_ve('F1', dich) == drive_rest.hashlib.sha256(moi).hexdigest()
    assert dich.read_bytes() == moi and not tam.exists() and not dau.exists()
    assert tra == [None]
    # .part không có dấu (bản cũ của chương trình / dấu hỏng) → cũng tải lại từ đầu
    tam.write_bytes(cu[:1000])
    dau.write_text('hỏng', encoding='utf-8')
    dr, tra = _drive_tai_ve(8, moi)
    dich.unlink()
    assert dr.tai_ve('F1', dich) == drive_rest.hashlib.sha256(moi).hexdigest() and dich.read_bytes() == moi and tra == [None]
    tam.write_bytes(cu[:1000])
    dr, tra = _drive_tai_ve(8, moi)
    dich.unlink()
    assert dr.tai_ve('F1', dich) == drive_rest.hashlib.sha256(moi).hexdigest() and tra == [None]


def test_xuat_sheet_ra_xlsx_dung_export(tmp_path):
    dr, _ = drive(lambda m, u, kw: Resp(200, content=b'PK...'))
    dr.tai_ve('S1', tmp_path / 'ra_soat.xlsx', xuat_mime=dinh_danh.MIME_XLSX)
    m, u, kw = dr.phien.goi[0]
    assert u.endswith('/files/S1/export') and kw['params']['mimeType'] == dinh_danh.MIME_XLSX


# ---------- Sheets API (kho/sheets_rest.py) và kiểm thử độ trung thực (kho_thu_sheets.py) ----------

def test_sheets_doc_nhieu_vung_va_them_dong_chen_moi():
    from kho.sheets_rest import SheetsRest
    tra = iter([Resp(200, {'valueRanges': [{'values': [['k1', 1]]}, {}]}), Resp(200, {'updates': {'updatedRows': 1}}),
                loi(429, 'rateLimitExceeded'), Resp(200, {'replies': [{}]})])
    sr = SheetsRest(Phien(lambda m, u, kw: next(tra)), ngu=lambda s: None)
    assert sr.sheets_doc('S1', ['A1:B2', 'Z1']) == [[['k1', 1]], []]                 # vùng trống → []
    sr.sheets_noi_dong('S1', 'A1:B1', [['k2', 2]])
    sr.sheets_cap_nhat('S1', [{'repeatCell': {}}])                                  # 429 → thử lại như Drive
    (_, u0, kw0), (m1, u1, kw1), *_, (_, u3, kw3) = sr.phien.goi
    assert u0.endswith('/spreadsheets/S1/values:batchGet') and kw0['params']['valueRenderOption'] == 'UNFORMATTED_VALUE'
    assert m1 == 'POST' and u1.endswith('/values/A1%3AB1:append')                 # vùng mã hóa (tên tab có dấu, khoảng trắng)
    assert kw1['params'] == {'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'}   # F-09: chỉ INSERT_ROWS không mất dòng
    assert u3.endswith('/spreadsheets/S1:batchUpdate') and len(sr.phien.goi) == 4


@pytest.mark.ngoai_goi
def test_so_sanh_workbook_bo_qua_byte_alpha_cua_mau(tmp_path):
    import openpyxl
    from openpyxl.styles import PatternFill
    import kho_thu_sheets
    a, b = tmp_path / 'a.xlsx', tmp_path / 'b.xlsx'
    for f, mau, an, cccd in ((a, '00FFF2CC', 'hidden', '012345678901'), (b, 'FFFFF2CC', 'visible', '12345678901')):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws['A1'] = 'Mã'
        ws['A1'].fill = PatternFill('solid', fgColor=mau)
        ws['A2'] = cccd
        ws['A2'].number_format = '@' if f == a else 'General'
        wb.create_sheet('_DANH_MUC').sheet_state = an
        wb.save(f)
    kh = kho_thu_sheets.so_sanh_workbook(a, b)
    assert kh['mau'] == [] and kh['tab_an'] == ['_DANH_MUC: hidden → visible']
    assert kh['gia_tri'] == ["Sheet!A2: '012345678901' → '12345678901'"] and kh['dinh_dang_chu'] == ['Sheet!A2: @ → General']
    assert not any(kho_thu_sheets.so_sanh_workbook(a, a).values())


# ---------- kho_dang_nhap.py ----------

class CredsGia:
    refresh_token = 'rt'

    def to_json(self):
        return '{}'


def _gia_dang_nhap(monkeypatch, email, quyen_sua=True):
    import kho_dang_nhap
    luu = []
    monkeypatch.setattr(xac_thuc, 'dang_nhap_trinh_duyet', lambda email_goi_y=None: CredsGia())
    monkeypatch.setattr(xac_thuc, 'luu_token', lambda creds, vai: luu.append(vai) or config.KHO_TOKEN_FILES[vai])
    dia_ban = {'id': 'DB1', 'name': 'viet_yen', 'mimeType': dinh_danh.MIME_THU_MUC, 'createdTime': '2026-10-26T00:00:00Z',
               'properties': {'gv': 'bac_ninh/viet_yen', 'gl': 'dia_ban'}, 'capabilities': {'canEdit': quyen_sua},
               'owners': [{'emailAddress': 'kho.gtdd@gmail.com'}]}

    def xu_ly(m, u, kw):
        if u.endswith('/about'):
            return Resp(200, {'user': {'emailAddress': email}})
        if u.endswith('/files'):
            return Resp(200, {'files': [dia_ban]})
        return Resp(200, {'id': 'GOC', 'name': 'GTDD', 'capabilities': {'canEdit': quyen_sua}})
    monkeypatch.setattr(xac_thuc, 'phien_tu_creds', lambda creds: Phien(xu_ly))
    monkeypatch.setenv(config.KHO_EMAIL_ENV, 'kho.gtdd@gmail.com')
    monkeypatch.setenv(config.KHO_GOC_ID_ENV, 'GOC')
    return kho_dang_nhap, luu


def test_dang_nhap_nguoi_luu_token_va_bao_quyen(monkeypatch, capsys):
    mod, luu = _gia_dang_nhap(monkeypatch, 'nguoi.lam@gmail.com')
    assert mod.main([]) == 0 and luu == ['nguoi']
    out = capsys.readouterr().out
    assert 'nguoi.lam@gmail.com' in out and 'Được chia sẻ 1 địa bàn: bac_ninh/viet_yen' in out and '(chỉ xem)' not in out


def test_dang_nhap_kho_sai_tai_khoan_khong_luu(monkeypatch, capsys):
    mod, luu = _gia_dang_nhap(monkeypatch, 'nguoi.lam@gmail.com')
    assert mod.main(['--kho']) == 1 and luu == []
    assert 'KHÔNG lưu token' in capsys.readouterr().out


def test_nguoi_dang_nhap_bang_tai_khoan_kho_bi_tu_choi(monkeypatch, capsys):
    mod, luu = _gia_dang_nhap(monkeypatch, 'Kho.GTDD@gmail.com')
    assert mod.main([]) == 1 and luu == []
    assert 'Gmail của mình' in capsys.readouterr().out
    assert mod.main(['--kho']) == 0 and luu == ['kho']
    assert 'Thư mục gốc kho "GTDD" sửa được' in capsys.readouterr().out
