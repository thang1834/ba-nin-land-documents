"""Máy chủ Google giả (HTTP 127.0.0.1) cho các test so bản Python với bản Rust của phần gọi Google (kho_drive dong-bo / muc-luc…):
OAuth token, Drive v3 (files.list theo các dạng q mà mã gửi — tên, loại, thư mục cha, thuộc tính, thùng rác tính cả thư mục cha; lật trang
4 file / trang; tạo; sửa: tên, thuộc tính gộp, thùng rác, addParents / removeParents; tải lên multipart / nối tiếp; quyền chia sẻ: liệt kê,
cấp, bỏ — Google Sheet mới có sẵn quyền chủ của tài khoản kho CHU), ghi lại mọi yêu cầu.

Bản Python chạy qua `chay_python.py` (vá requests đổi https://www.googleapis.com, https://oauth2.googleapis.com sang máy chủ này), bản Rust
qua biến BANIN_GOOGLE_GOC_THU. Không phải test (pytest không gom)."""

import hashlib
import json
import re
import threading
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

THU_MUC = 'application/vnd.google-apps.folder'
LOI_TAT = 'application/vnd.google-apps.shortcut'
SHEET = 'application/vnd.google-apps.spreadsheet'
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
TRANG = 4
CHU = 'kho@gmail.com'                   # tài khoản kho: chủ mọi Google Sheet tạo ra


class Drive:
    def __init__(self):
        self.tep, self.dem, self.phien_tai = {}, 0, {}
        self.nhat_ky = []
        self.khoa = threading.RLock()
        self.loi_tai_len = {}           # tên file → (mã, thân JSON) trả cho mọi lần tải lên file đó
        self.loi_ghi = {}               # id file → (mã, thân JSON) trả cho PATCH file đó
        self.quyen, self.dem_quyen = {}, 0  # id file → [quyền chia sẻ]
        self.loi_quyen = {}             # tên file → (mã, thân JSON) trả cho mọi lời gọi quyền của file đó

    def them(self, ten, cha='my_drive', noi_dung=None, loai='application/octet-stream', thuoc_tinh=None, dich=None, sha=None):
        with self.khoa:
            self.dem += 1
            i = f'f{self.dem:03d}'
        f = {'id': i, 'name': ten, 'mimeType': loai, 'parents': [cha] if cha else [], 'properties': dict(thuoc_tinh or {}),
             'trashed': False, 'createdTime': f'2026-01-01T00:{self.dem // 60:02d}:{self.dem % 60:02d}Z',
             'noi_dung': noi_dung if noi_dung is not None else b'', 'sha': sha}
        if dich:
            f['shortcutDetails'] = {'targetId': dich}
        self.tep[i] = f
        if loai == SHEET:
            self.them_quyen(i, CHU, 'owner')
        return i

    def them_quyen(self, i, email, role='reader', loai='user'):
        with self.khoa:
            self.dem_quyen += 1
            q = {'id': f'q{self.dem_quyen:03d}', 'type': loai, 'role': role, **({'emailAddress': email} if email else {})}
        self.quyen.setdefault(i, []).append(q)
        return q

    def quyen_anh(self):
        """Quyền chia sẻ cuối, không phụ thuộc id: [(đường dẫn theo tên, loại, vai, email)] đã xếp."""
        return sorted((self.duong(i), q['type'], q['role'], q.get('emailAddress')) for i, ds in self.quyen.items() for q in ds)

    def thu_muc(self, ten, cha='my_drive', **tt):
        return self.them(ten, cha, loai=THU_MUC, thuoc_tinh=tt)

    def bi_bo(self, i):
        """Trong thùng rác, hay nằm trong thư mục ở thùng rác."""
        da = set()
        while i in self.tep and i not in da:
            da.add(i)
            if self.tep[i]['trashed']:
                return True
            i = (self.tep[i]['parents'] or [None])[0]
        return False

    def tai_nguyen(self, f):
        d = {k: f[k] for k in ('id', 'name', 'mimeType', 'parents', 'createdTime', 'properties')}
        if 'shortcutDetails' in f:
            d['shortcutDetails'] = dict(f['shortcutDetails'])
        if f['mimeType'] not in (THU_MUC, LOI_TAT, SHEET):
            b = f['noi_dung']
            d.update(size=str(len(b)), sha256Checksum=f['sha'] or hashlib.sha256(b).hexdigest(), md5Checksum=hashlib.md5(b).hexdigest(),
                     version='3')
        return json.loads(json.dumps(d))

    def ten_id(self, i):
        f = self.tep.get(i)
        return f'id:{f["name"]}' if f else i

    def doi_id(self, x):
        """Thay mọi id file trong giá trị (chuỗi, danh sách, dict) bằng 'id:<tên>' — so hai bản không phụ thuộc thứ tự cấp id."""
        if isinstance(x, str):
            return re.sub(r'\bf\d{3}\b', lambda m: self.ten_id(m.group(0)), x)
        if isinstance(x, list):
            return [self.doi_id(v) for v in x]
        if isinstance(x, dict):
            return {k: self.doi_id(v) for k, v in x.items()}
        return x

    def duong(self, i):
        out, da = [], set()
        while i in self.tep and i not in da:
            da.add(i)
            out.append(self.tep[i]['name'])
            i = (self.tep[i]['parents'] or [None])[0]
        return '/'.join(reversed(out))

    def anh(self):
        """Trạng thái cuối, không phụ thuộc id: [(đường dẫn theo tên, loại, thuộc tính, thùng rác, đích lối tắt, sha256)] đã xếp. Google
        Sheet (tải lên từ xlsx — hai bản ghi xlsx khác byte) không kèm sha256: so nội dung bằng sheet_xlsx()."""
        out = []
        for i, f in self.tep.items():
            dich = (f.get('shortcutDetails') or {}).get('targetId')
            sha = hashlib.sha256(f['noi_dung']).hexdigest() if f['noi_dung'] and f['mimeType'] != SHEET else None
            out.append((self.duong(i), f['mimeType'], json.dumps(f['properties'], sort_keys=True), f['trashed'],
                        self.duong(dich) if dich else None, sha))
        return sorted(out, key=repr)

    def yeu_cau(self, bo_token=True):
        """Các yêu cầu đã nhận (bỏ /token: mỗi luồng của bản Python làm mới riêng) — đã xếp, để so như một túi."""
        return sorted((json.dumps(x, sort_keys=True, ensure_ascii=False) for x in self.nhat_ky
                       if not (bo_token and x.get('duong') == '/token')))


def _loc(dr, q):
    ten, loai, cha = (re.search(m, q) for m in (r"name = '([^']*)'", r"mimeType = '([^']*)'", r"'([^']+)' in parents"))
    tt = re.search(r"properties has \{ key='([^']+)' and value='([^']*)' \}", q)
    assert 'trashed = false' in q, q
    out = []
    for i, f in dr.tep.items():
        if (dr.bi_bo(i) or (ten and f['name'] != ten.group(1)) or (loai and f['mimeType'] != loai.group(1))
                or (cha and cha.group(1) not in f['parents']) or (tt and f['properties'].get(tt.group(1)) != tt.group(2))):
            continue
        out.append(f)
    return out


def may_chu(dr):
    class Xu(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def gui(self, ma, than=b'', kieu='application/json', them=()):
            if isinstance(than, (dict, list)):
                than = json.dumps(than).encode()
            self.send_response(ma)
            self.send_header('Content-Type', kieu)
            self.send_header('Content-Length', str(len(than)))
            for k, v in them:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(than)

        def than(self):
            n = int(self.headers.get('Content-Length') or 0)
            return self.rfile.read(n) if n else b''

        def ghi(self, **kw):
            with dr.khoa:
                dr.nhat_ky.append(dr.doi_id({'method': self.command, **kw}))

        def do_GET(self):
            self.xu('GET')

        def do_POST(self):
            self.xu('POST')

        def do_PATCH(self):
            self.xu('PATCH')

        def do_PUT(self):
            self.xu('PUT')

        def do_DELETE(self):
            self.xu('DELETE')

        def xu(self, method):
            u = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
            b = self.than()
            duong = u.path
            if duong == '/token':
                form = {k: v[0] for k, v in parse_qs(b.decode()).items()}
                self.ghi(duong='/token', form={k: v for k, v in form.items() if k != 'refresh_token'})
                return self.gui(200, {'access_token': 'tk', 'expires_in': 3599, 'scope': form.get('scope'), 'token_type': 'Bearer'})
            if not duong.startswith(('/drive/v3', '/upload/drive/v3')):
                return self.gui(404, b'{}')
            if self.headers.get('Authorization') != 'Bearer tk':
                self.ghi(duong=duong, loi='401')
                return self.gui(401, {'error': {'errors': [{'reason': 'authError'}]}})
            with dr.khoa:
                return self.drive(method, duong, q, b)

        def drive(self, method, duong, q, b):
            if duong == '/drive/v3/files' and method == 'GET':
                ds = sorted(_loc(dr, q['q']), key=lambda f: f['createdTime'] if q.get('orderBy') == 'createdTime' else f['id'])
                dau = int(q.get('pageToken') or 0)
                dr.nhat_ky.append(dr.doi_id({'method': method, 'duong': duong, 'q': {k: v for k, v in q.items() if k != 'pageToken'},
                                             'trang': dau}))
                d = {'files': [dr.tai_nguyen(f) for f in ds[dau:dau + TRANG]]}
                if dau + TRANG < len(ds):
                    d['nextPageToken'] = str(dau + TRANG)
                return self.gui(200, d)
            if duong == '/drive/v3/files' and method == 'POST':
                meta = json.loads(b)
                dr.nhat_ky.append(dr.doi_id({'method': method, 'duong': duong, 'q': q, 'json': meta}))
                i = dr.them(meta['name'], (meta.get('parents') or ['my_drive'])[0], loai=meta.get('mimeType', 'application/octet-stream'),
                            thuoc_tinh=meta.get('properties'), dich=(meta.get('shortcutDetails') or {}).get('targetId'))
                return self.gui(200, {'id': i})
            mq = re.fullmatch(r'/drive/v3/files/(\w+)/permissions(?:/(\w+))?', duong)
            if mq:
                return self.quyen(method, duong, q, b, *mq.groups())
            m = re.fullmatch(r'/drive/v3/files/(\w+)', duong)
            if m and method == 'PATCH':
                meta = json.loads(b or b'{}')
                i = m.group(1)
                dr.nhat_ky.append(dr.doi_id({'method': method, 'duong': f'/drive/v3/files/{i}', 'q': q, 'json': meta}))
                if i in dr.loi_ghi:
                    return self.gui(*dr.loi_ghi[i])
                f = dr.tep[i]
                if 'name' in meta:
                    f['name'] = meta['name']
                if 'trashed' in meta:
                    f['trashed'] = bool(meta['trashed'])
                for k, v in (meta.get('properties') or {}).items():
                    if v is None:
                        f['properties'].pop(k, None)
                    else:
                        f['properties'][k] = v
                bo = [p for p in (q.get('removeParents') or '').split(',') if p]
                f['parents'] = [p for p in f['parents'] if p not in bo] + [p for p in (q.get('addParents') or '').split(',') if p]
                return self.gui(200, dr.tai_nguyen(f))
            if m and method == 'GET':
                f = dr.tep[m.group(1)]
                dr.nhat_ky.append(dr.doi_id({'method': method, 'duong': duong, 'q': q}))
                return self.gui(200, dr.tai_nguyen(f))
            mu = re.fullmatch(r'/upload/drive/v3/files(?:/(\w+))?', duong)
            if mu and q.get('uploadType') == 'multipart':
                tin = BytesParser().parsebytes(f'Content-Type: {self.headers.get("Content-Type")}\r\n\r\n'.encode() + b)
                phan = tin.get_payload()
                meta = json.loads(phan[0].get_payload(decode=True))
                noi = phan[1].get_payload(decode=True)
                mime = phan[1].get_content_type()
                dr.nhat_ky.append(dr.doi_id({'method': self.command, 'duong': duong, 'q': q, 'json': meta, 'mime': mime,
                                             'sha': None if mime == XLSX else hashlib.sha256(noi).hexdigest()}))
                if mu.group(1):                 # thay nội dung file có sẵn (PATCH)
                    f = dr.tep.get(mu.group(1))
                    if f is None or f['trashed']:
                        return self.gui(404, {'error': {'errors': [{'reason': 'notFound'}], 'code': 404}})
                    f['noi_dung'] = noi
                    f['properties'].update(meta.get('properties') or {})
                    return self.gui(200, {'id': f['id']})
                return self.tao_tep(meta, noi)
            if duong == '/upload/drive/v3/files' and q.get('uploadType') == 'resumable' and method == 'POST':
                meta = json.loads(b)
                n = str(len(dr.phien_tai) + 1)
                dr.phien_tai[n] = {'meta': meta, 'b': b''}
                dr.nhat_ky.append(dr.doi_id({'method': method, 'duong': duong, 'q': q, 'json': meta,
                                             'mime': self.headers.get('X-Upload-Content-Type'),
                                             'dai': self.headers.get('X-Upload-Content-Length')}))
                return self.gui(200, b'', them=[('Location', f'http://{self.headers.get("Host")}/upload/drive/v3/files?'
                                                             f'uploadType=resumable&upload_id={n}')])
            if duong == '/upload/drive/v3/files' and method == 'PUT':
                p = dr.phien_tai[q['upload_id']]
                cr = self.headers.get('Content-Range')
                dr.nhat_ky.append({'method': method, 'duong': duong, 'range': cr, 'sha': hashlib.sha256(b).hexdigest()})
                p['b'] += b
                tong = int(cr.rsplit('/', 1)[1])
                if len(p['b']) >= tong:
                    return self.tao_tep(p['meta'], p['b'])
                return self.gui(308, b'', 'text/plain', them=[('Range', f'bytes=0-{len(p["b"]) - 1}')])
            return self.gui(404, b'{}')

        def quyen(self, method, duong, q, b, i, qid):
            body = json.loads(b) if b else None
            dr.nhat_ky.append(dr.doi_id({'method': method, 'duong': duong, 'q': q, **({'json': body} if body is not None else {})}))
            f = dr.tep.get(i)
            if f is None or dr.bi_bo(i):
                return self.gui(404, {'error': {'errors': [{'reason': 'notFound'}], 'code': 404}})
            if f['name'] in dr.loi_quyen:
                return self.gui(*dr.loi_quyen[f['name']])
            ds = dr.quyen.setdefault(i, [])
            if method == 'GET' and qid is None:
                return self.gui(200, {'permissions': [dict(x) for x in ds]})
            if method == 'POST' and qid is None:
                return self.gui(200, dr.them_quyen(i, body.get('emailAddress'), body.get('role', 'reader'), body.get('type', 'user')))
            if method == 'DELETE' and qid is not None:
                for x in ds:
                    if x['id'] == qid:
                        ds.remove(x)
                        return self.gui(204, b'', 'text/plain')
                return self.gui(404, {'error': {'errors': [{'reason': 'notFound'}], 'code': 404}})
            return self.gui(404, b'{}')

        def tao_tep(self, meta, noi):
            if meta['name'] in dr.loi_tai_len:
                return self.gui(*dr.loi_tai_len[meta['name']])
            i = dr.them(meta['name'], (meta.get('parents') or ['my_drive'])[0], noi, thuoc_tinh=meta.get('properties'),
                        loai=meta.get('mimeType', 'application/octet-stream'))
            d = dr.tai_nguyen(dr.tep[i])
            return self.gui(200, {k: d[k] for k in ('id', 'name', 'size', 'sha256Checksum') if k in d})

    s = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def sheet_xlsx(dr):
    """{tên Sheet: {'tab': [tên tab], <tab>: {'o': [[giá trị]], 'kieu': {ô: (đậm, cỡ, nền, dạng số, xuống dòng, canh dọc)}, 'khung',
    'loc', 'rong', 'cong_thuc': [ô công thức]}}} — nội dung các Google Sheet (bản xlsx đã tải lên) đọc bằng openpyxl, để so ô từng ô hai bản; ô A2 của tab Tổng hợp
    bỏ phần giờ cập nhật."""
    import io

    import openpyxl
    out = {}
    for f in dr.tep.values():
        if f['mimeType'] != SHEET or not f['noi_dung']:
            continue
        wb = openpyxl.load_workbook(io.BytesIO(f['noi_dung']))
        tab = {}
        for ws in wb.worksheets:
            o = [[c.value for c in r] for r in ws.iter_rows()]
            if ws.title == 'Tổng hợp' and len(o) > 1 and isinstance(o[1][0], str):
                o[1][0] = o[1][0].split('. ', 1)[-1]
            kieu = {c.coordinate: (bool(c.font.b), c.font.sz, c.fill.fgColor.rgb if c.fill.fill_type else None, c.number_format,
                                   bool(c.alignment.wrap_text), c.alignment.vertical)
                    for r in ws.iter_rows() for c in r if c.has_style}
            rong = {k: d.width for k, d in ws.column_dimensions.items() if d.customWidth}
            cong_thuc = [c.coordinate for r in ws.iter_rows() for c in r if c.data_type == 'f']      # chữ '=…' phải là ô chữ (BM-9)
            tab[ws.title] = {'o': o, 'kieu': kieu, 'khung': ws.freeze_panes, 'loc': ws.auto_filter.ref, 'rong': rong, 'cong_thuc': cong_thuc}
        out[f['name']] = {'tab': list(tab), **tab}
    return out


def token(tep):
    """File token authorized_user không có access token (bản nào cũng làm mới một lần ở máy chủ giả)."""
    tep.write_text(json.dumps({'refresh_token': 'r', 'client_id': 'c', 'client_secret': 's',
                               'token_uri': 'https://oauth2.googleapis.com/token'}), encoding='utf-8')
    return tep
