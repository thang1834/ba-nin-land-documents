"""
Drive giả trong bộ nhớ cho test và chạy thử không mạng: DriveGia có cùng tên hàm với drive_rest.DriveRest. Mô phỏng những điều
kế hoạch kho dựa vào: tên được trùng; createdTime tăng dần; version tăng mỗi lần đổi; người tạo là chủ sở hữu và chịu dung lượng;
quyền thừa kế từ thư mục cha (chủ thư mục cha có quyền sửa file con); chỉ chủ được bỏ vào thùng rác, bỏ thư mục thì file con cùng
chủ vào thùng rác theo còn file con của người khác bị tách ra (giả định, chưa kiểm trên Drive thật); chuyển sở hữu hai bước giữa
hai Gmail cá nhân (chủ đặt pendingOwner, người nhận tự nhận); Sheet chỉ xuất được, không tải thẳng; ID dựng sẵn trùng → 409,
Sheet mang ID dựng sẵn → 403 generatedIdNotSupported; người sửa di chuyển được file của người khác (đã kiểm F-13 trên Drive thật).
Mỗi lời gọi DriveGia nguyên tử (khóa chung của MayChuGia) như trên máy chủ thật — test nhiều luồng / nhiều "máy" cùng lúc.
Trả đúng các trường xin trong fields (như Drive: đọc trường không xin thì test lộ ra); fields=None → đủ trường.
Không mô phỏng: độ trễ chỉ mục tìm kiếm, giới hạn tốc độ, tải lên nối tiếp.

  mc = MayChuGia(kho_email='kho@gmail.com')       # một "Drive" dùng chung cho mọi người
  goc = mc.tao_goc()                              # thư mục GTDD của tài khoản kho
  mc.chia_se(goc, 'nguoi@gmail.com', 'writer')
  dr = mc.ket_noi('nguoi@gmail.com')              # thay cho DriveRest(xac_thuc.phien_http())
"""

import functools
import hashlib
import inspect
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from kho.dinh_danh import MIME_SHEET, MIME_THU_MUC
from kho.loi import KhoHetDungLuong, KhoKhongCoQuyen, KhoLechSha, KhoLoiHttp

THU_TU_VAI = {None: 0, 'reader': 1, 'commenter': 2, 'writer': 3, 'owner': 4}


def _iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%S.') + f'{t.microsecond // 1000:03d}Z'


def _tg(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def _bo_thoat(s):
    return re.sub(r'\\(.)', r'\1', s)


_GT = r"'((?:[^'\\]|\\.)*)'"
_MENH_DE = [
    (re.compile(r'\(\s*(' + _GT + r'\s+in\s+parents(?:\s+or\s+' + _GT + r'\s+in\s+parents)*)\s*\)'),     # ('a' in parents or …)
     lambda dr, f, m: any(_bo_thoat(x) in f['parents'] for x in re.findall(_GT + r'\s+in\s+parents', m[1]))),
    (re.compile(_GT + r'\s+in\s+parents'), lambda dr, f, m: _bo_thoat(m[1]) in f['parents']),
    (re.compile(r'trashed\s*=\s*(true|false)'), lambda dr, f, m: f['trashed'] == (m[1] == 'true')),
    (re.compile(r"properties\s+has\s+\{\s*key\s*=\s*" + _GT + r"\s+and\s+value\s*=\s*" + _GT + r"\s*\}"),
     lambda dr, f, m: f['properties'].get(_bo_thoat(m[1])) == _bo_thoat(m[2])),
    (re.compile(r"(not\s+)?" + _GT + r"\s+in\s+owners"),
     lambda dr, f, m: (f['owner'] == dr._email(_bo_thoat(m[2]))) != bool(m[1])),
    (re.compile(r'name\s*=\s*' + _GT), lambda dr, f, m: f['name'] == _bo_thoat(m[1])),
    (re.compile(r'mimeType\s*(=|!=)\s*' + _GT), lambda dr, f, m: (f['mimeType'] == _bo_thoat(m[2])) == (m[1] == '=')),
    (re.compile(r'modifiedTime\s*(>|<)\s*' + _GT),
     lambda dr, f, m: (_tg(f['modifiedTime']) > _tg(m[2])) if m[1] == '>' else (_tg(f['modifiedTime']) < _tg(m[2]))),
]


def _truong_dau(fields):
    """'id,name,owners(emailAddress),capabilities(canEdit)' → {'id', 'name', 'owners', 'capabilities'}; None / '*' → None (đủ)."""
    if not fields or fields.strip() == '*':
        return None
    s, truoc = fields, None
    while s != truoc:
        truoc, s = s, re.sub(r'\([^()]*\)', '', s)
    return {x.strip().split('/')[0] for x in s.split(',') if x.strip()}


def _loc(f, fields):
    """Như Drive: chỉ trả các trường xin trong fields (test lộ ra chỗ đọc trường không xin); fields=None → đủ."""
    keo = _truong_dau(fields)
    return f if keo is None else {k: v for k, v in f.items() if k in keo}


def _phan_tich(q):
    """q của Drive (chỉ các mệnh đề kho dùng, nối bằng and) → danh sách (hàm, khớp). Mệnh đề lạ → ValueError để test lộ ra."""
    out, i, q = [], 0, q.strip()
    while i < len(q):
        for rx, ham in _MENH_DE:
            m = rx.match(q, i)
            if m:
                out.append((ham, m))
                i = m.end()
                break
        else:
            raise ValueError(f'Drive giả chưa hiểu truy vấn: {q[i:]!r}')
        tiep = re.compile(r'\s+and\s+|\s*$').match(q, i)
        if not tiep:
            raise ValueError(f'Drive giả chưa hiểu truy vấn: {q[i:]!r}')
        i = tiep.end()
    return out


class MayChuGia:
    def __init__(self, kho_email, han_muc=None, gio=None):
        self.kho_email = kho_email
        self.files = {}
        self.han_muc = dict(han_muc or {})          # email → byte tối đa (không có = không giới hạn)
        self.gio = gio or datetime.now(timezone.utc)
        self.editor_di_chuyen = True                # Drive thật cho người sửa di chuyển (F-13, 26/10); False = chỉ chủ sở hữu
        self.tre_chi_muc = False                    # True: file mới chưa hiện trong tìm kiếm (files_list) tới khi lap_chi_muc(),
        self._chua_lap = set()                      # như Drive thật vài giây sau khi tạo; files_get vẫn thấy ngay
        self._dem = 0
        self.khoa = threading.RLock()               # mỗi lời gọi API một lượt (_nguyen_tu)
        self.tang_phien_ban_sau_tao = True          # Drive thật tự tăng version vài giây sau khi tạo file, không đổi modifiedTime
                                                    # (kiểm 26/10/2026): giả tăng một lần ở lần đọc đầu tiên sau khi tạo
        self.xuat_sheet = None                      # xuat_sheet(file_id) → xlsx của Google Sheet theo dữ liệu bảng hiện tại (gắn
                                                    # MayChuSheets.xuat_xlsx); None: xuất ra đúng nội dung lúc chuyển đổi

    def lap_chi_muc(self):
        self._chua_lap.clear()

    def _so(self):
        self._dem += 1
        return self._dem

    def _gio(self):
        self.gio += timedelta(milliseconds=1)
        return _iso(self.gio)

    def tien_gio(self, giay):
        with self.khoa:
            self.gio += timedelta(seconds=giay)

    def _them(self, id_, ten, mime, cha, chu, noi_dung=None, properties=None):
        luc = self._gio()
        f = {'id': id_, 'name': ten, 'mimeType': mime, 'parents': list(cha), 'owner': chu, 'nguoi_sua': chu,
             'properties': dict(properties or {}),
             'trashed': False, 'version': 1, 'cho_tang': self.tang_phien_ban_sau_tao, 'createdTime': luc, 'modifiedTime': luc,
             'noi_dung': noi_dung,
             'quyen': [{'id': f'q{self._so()}', 'type': 'user', 'emailAddress': chu, 'role': 'owner', 'pendingOwner': False}],
             'writersCanShare': True}
        self.files[id_] = f
        if self.tre_chi_muc:
            self._chua_lap.add(id_)
        return f

    def tao_goc(self, ten='GTDD'):
        return self._them(f'goc{self._so()}', ten, MIME_THU_MUC, [], self.kho_email)['id']

    def chia_se(self, file_id, email, vai='writer'):
        self.files[file_id]['quyen'].append({'id': f'q{self._so()}', 'type': 'user', 'emailAddress': email, 'role': vai,
                                             'pendingOwner': False})

    def ket_noi(self, email):
        return DriveGia(self, email)

    def da_dung(self, email, thung_rac=None):
        return sum(len(f['noi_dung'] or b'') for f in self.files.values()
                   if f['owner'] == email and f['mimeType'] not in (MIME_THU_MUC, MIME_SHEET)
                   and (thung_rac is None or f['trashed'] == thung_rac))


class DriveGia:
    def __init__(self, may_chu, email):
        self.mc, self.email = may_chu, email

    # ---- quyền ----
    def _email(self, s):
        return self.email if s == 'me' else s

    def _vai(self, f):
        """Vai cao nhất của người đang đăng nhập với f: quyền trực tiếp, quyền thừa kế từ thư mục cha; chủ thư mục cha → writer."""
        best, node, truc_tiep = None, f, True
        while node is not None:
            for q in node['quyen']:
                if q['type'] == 'anyone' or q.get('emailAddress') == self.email:
                    vai = q['role'] if truc_tiep or q['role'] != 'owner' else 'writer'
                    if THU_TU_VAI[vai] > THU_TU_VAI[best]:
                        best = vai
            node = self.mc.files.get(node['parents'][0]) if node['parents'] else None
            truc_tiep = False
        return best

    def _lay(self, file_id, toi_thieu='reader'):
        f = self.mc.files.get(file_id)
        if f is None or self._vai(f) is None:
            raise KhoLoiHttp(404, 'notFound', f'File not found: {file_id}')
        if THU_TU_VAI[self._vai(f)] < THU_TU_VAI[toi_thieu]:
            raise KhoKhongCoQuyen(f'Tài khoản đang đăng nhập không có quyền (insufficientFilePermissions) với {f["name"]}')
        return f

    def _kiem_dung_luong(self, chu, them):
        gh = self.mc.han_muc.get(chu)
        if gh is not None and self.mc.da_dung(chu) + them > gh:
            raise KhoHetDungLuong('Drive báo hết dung lượng của tài khoản tạo file (storageQuotaExceeded)')

    def _doi(self, f):
        f['version'] += 1
        f['modifiedTime'] = self.mc._gio()
        f['nguoi_sua'] = self.email

    def _ra(self, f):
        nhi_phan = f['mimeType'] not in (MIME_THU_MUC, MIME_SHEET)
        nd = f['noi_dung'] or b''
        vai = self._vai(f)
        out = {'id': f['id'], 'name': f['name'], 'mimeType': f['mimeType'], 'parents': list(f['parents']),
               'version': str(f['version']), 'createdTime': f['createdTime'], 'modifiedTime': f['modifiedTime'],
               'trashed': f['trashed'], 'ownedByMe': f['owner'] == self.email, 'owners': [{'emailAddress': f['owner']}],
               'lastModifyingUser': {'emailAddress': f['nguoi_sua']},
               'properties': dict(f['properties']),
               'capabilities': {'canEdit': THU_TU_VAI[vai] >= 3, 'canTrash': f['owner'] == self.email}}
        if f['owner'] == self.email:                    # như Drive: permissions chỉ trả cho file mình chia sẻ được
            out['permissions'] = [dict(q) for q in f['quyen']]
        if nhi_phan:
            out.update(size=str(len(nd)), md5Checksum=hashlib.md5(nd).hexdigest(), sha256Checksum=hashlib.sha256(nd).hexdigest())
        return out

    # ---- siêu dữ liệu ----
    def about(self, fields=None):
        gh = self.mc.han_muc.get(self.email)
        q = {'usage': str(self.mc.da_dung(self.email)), 'usageInDrive': str(self.mc.da_dung(self.email, False)),
             'usageInDriveTrash': str(self.mc.da_dung(self.email, True))}
        if gh is not None:
            q['limit'] = str(gh)
        return {'user': {'emailAddress': self.email, 'displayName': self.email.split('@')[0]}, 'storageQuota': q}

    def gio_may_chu(self):
        return self.mc.gio

    @staticmethod
    def _doc_lai(f):
        if f.pop('cho_tang', False):                  # MayChuGia.tang_phien_ban_sau_tao
            f['version'] += 1
        return f

    def files_get(self, file_id, fields=None):
        return _loc(self._ra(self._doc_lai(self._lay(file_id))), fields)

    def files_list(self, q, fields=None, order_by=None, page_size=None):
        menh_de = _phan_tich(q)
        ds = [f for f in self.mc.files.values() if f['id'] not in self.mc._chua_lap and self._vai(f) is not None
              and all(h(self, f, m) for h, m in menh_de)]
        return [_loc(self._ra(self._doc_lai(f)), fields) for f in sorted(ds, key=lambda f: (f['createdTime'], f['id']))]

    def generate_ids(self, count=1):
        return [f'gen{self.mc._so():05d}' for _ in range(count)]

    def _tao_trong(self, metadata, noi_dung, mime_mac_dinh):
        id_ = metadata.get('id') or f'f{self.mc._so():05d}'
        if id_ in self.mc.files:
            raise KhoLoiHttp(409, 'duplicate', 'A file already exists with the provided ID')
        cha = metadata.get('parents') or []
        for c in cha:
            self._lay(c, 'writer')
        mime = metadata.get('mimeType') or mime_mac_dinh
        if metadata.get('id') and mime == MIME_SHEET:          # như Drive thật (kiểm 26/10/2026)
            raise KhoLoiHttp(403, 'generatedIdNotSupported', 'Generated IDs are not supported for this file type')
        if noi_dung is not None and mime not in (MIME_THU_MUC, MIME_SHEET):
            self._kiem_dung_luong(self.email, len(noi_dung))
        return self.mc._them(id_, metadata.get('name') or 'Untitled', mime, cha, self.email, noi_dung, metadata.get('properties'))

    def tao(self, metadata, fields=None):
        return _loc(self._ra(self._tao_trong(metadata, b'', 'application/octet-stream')), fields)

    def tao_thu_muc(self, ten, cha_id, properties=None, file_id=None, fields=None):
        meta = {'name': ten, 'mimeType': MIME_THU_MUC, 'parents': [cha_id], 'properties': properties or {}}
        if file_id:
            meta['id'] = file_id
        return self.tao(meta, fields)

    def sua(self, file_id, metadata=None, add_parents=None, remove_parents=None, fields=None):
        f = self._lay(file_id)
        metadata = dict(metadata or {})
        if 'trashed' in metadata:
            if f['owner'] != self.email:
                raise KhoKhongCoQuyen(f'Chỉ chủ sở hữu bỏ được "{f["name"]}" vào thùng rác (insufficientFilePermissions)')
            f['trashed'] = bool(metadata.pop('trashed'))
            self._thung_rac_con(f)
        if metadata or add_parents or remove_parents:
            self._lay(file_id, 'writer')
        if add_parents or remove_parents:
            if not self.mc.editor_di_chuyen and f['owner'] != self.email:
                raise KhoKhongCoQuyen(f'Chỉ chủ sở hữu di chuyển được "{f["name"]}"')
            if add_parents:
                self._lay(add_parents, 'writer')
                f['parents'].append(add_parents)
            if remove_parents:
                f['parents'] = [p for p in f['parents'] if p != remove_parents]
        if 'name' in metadata:
            f['name'] = metadata['name']
        for k, v in (metadata.get('properties') or {}).items():
            if v is None:
                f['properties'].pop(k, None)
            else:
                f['properties'][k] = v
        if 'writersCanShare' in metadata:
            if f['owner'] != self.email:
                raise KhoKhongCoQuyen('Chỉ chủ sở hữu đổi được quyền chia sẻ lại')
            f['writersCanShare'] = bool(metadata['writersCanShare'])
        self._doi(f)
        return _loc(self._ra(f), fields)

    def _thung_rac_con(self, f):
        """Bỏ/khôi phục thư mục: file con cùng chủ đi theo (ngầm); file con của người khác bị tách khỏi thư mục (mồ côi)."""
        con = [x for x in self.mc.files.values() if f['id'] in x['parents']]
        for x in con:
            if x['owner'] != f['owner']:
                if f['trashed']:
                    x['parents'] = [p for p in x['parents'] if p != f['id']]
                continue
            if f['trashed'] and not x['trashed']:
                x['trashed'], x['ngam'] = True, True
                self._thung_rac_con(x)
            elif not f['trashed'] and x.get('ngam'):
                x['trashed'], x['ngam'] = False, False
                self._thung_rac_con(x)

    def vao_thung_rac(self, file_id):
        return self.sua(file_id, {'trashed': True})

    def khoi_phuc(self, file_id):
        return self.sua(file_id, {'trashed': False})

    def sao_chep(self, file_id, metadata, fields=None):
        f = self._lay(file_id)
        if f['mimeType'] == MIME_THU_MUC:
            raise KhoLoiHttp(403, 'fileNotCopyable', 'Folders cannot be copied')
        meta = {'name': f['name'], 'parents': f['parents'], 'mimeType': f['mimeType'], **metadata}
        return _loc(self._ra(self._tao_trong(meta, bytes(f['noi_dung'] or b''), f['mimeType'])), fields)

    # ---- nội dung ----
    def tai_len(self, nguon, metadata, file_id=None, mime=None, fields=None, uri_tiep=None, luu_uri=None, tien_do=None):
        nd = bytes(nguon) if isinstance(nguon, (bytes, bytearray)) else Path(nguon).read_bytes()
        if file_id:
            f = self._lay(file_id, 'writer')
            if f['mimeType'] == MIME_THU_MUC:
                raise KhoLoiHttp(400, 'badRequest', 'Folders have no content')
            if f['mimeType'] != MIME_SHEET:
                self._kiem_dung_luong(f['owner'], len(nd) - len(f['noi_dung'] or b''))
            f['noi_dung'] = nd
            for k, v in (metadata.get('properties') or {}).items():
                f['properties'][k] = v
            if 'name' in metadata:
                f['name'] = metadata['name']
            self._doi(f)
        else:
            f = self._tao_trong(metadata, nd, mime or 'application/octet-stream')
        if tien_do:
            tien_do(len(nd), len(nd))
        return _loc(self._ra(f), fields)

    def doc_noi_dung(self, file_id, xuat_mime=None):
        f = self._lay(file_id)
        if f['mimeType'] == MIME_SHEET and not xuat_mime:
            raise KhoLoiHttp(403, 'fileNotDownloadable', 'Use Export with Docs Editors files')
        if f['mimeType'] != MIME_SHEET and xuat_mime:
            raise KhoLoiHttp(403, 'fileNotExportable', 'Export only supports Docs Editors files')
        if f['mimeType'] == MIME_SHEET and self.mc.xuat_sheet is not None:
            return self.mc.xuat_sheet(file_id)
        return bytes(f['noi_dung'] or b'')

    def tai_ve(self, file_id, dich, sha256_mong_doi=None, xuat_mime=None):
        nd = self.doc_noi_dung(file_id, xuat_mime)
        sha = hashlib.sha256(nd).hexdigest()
        if sha256_mong_doi and sha != sha256_mong_doi.lower():
            raise KhoLechSha('lệch sha256')
        Path(dich).parent.mkdir(parents=True, exist_ok=True)
        Path(dich).write_bytes(nd)
        return sha

    # ---- quyền chia sẻ ----
    def _quyen(self, f, quyen_id):
        for q in f['quyen']:
            if q['id'] == quyen_id:
                return q
        raise KhoLoiHttp(404, 'notFound', f'Permission not found: {quyen_id}')

    def _duoc_chia_se(self, f):
        vai = self._vai(f)
        if not (f['owner'] == self.email or (vai == 'writer' and f['writersCanShare'])):
            raise KhoKhongCoQuyen(f'Không có quyền chia sẻ "{f["name"]}"')

    def quyen_liet_ke(self, file_id):
        f = self._lay(file_id, 'writer')
        return [dict(q) for q in f['quyen']]

    def quyen_tao(self, file_id, body, gui_thu=False):
        f = self._lay(file_id)
        self._duoc_chia_se(f)
        if body.get('pendingOwner') and (f['owner'] != self.email or body.get('role') != 'writer'):
            raise KhoKhongCoQuyen('Chỉ chủ sở hữu đề nghị chuyển sở hữu, với vai writer')
        q = {'id': f'q{self.mc._so()}', 'type': body.get('type', 'user'), 'emailAddress': body.get('emailAddress'),
             'role': body['role'], 'pendingOwner': bool(body.get('pendingOwner'))}
        f['quyen'].append(q)
        return dict(q)

    def quyen_sua(self, file_id, quyen_id, body, chuyen_so_huu=False):
        f = self._lay(file_id)
        q = self._quyen(f, quyen_id)
        if body.get('role') == 'owner':
            if not (chuyen_so_huu and q['emailAddress'] == self.email and q['pendingOwner']):
                raise KhoKhongCoQuyen('Gmail cá nhân: chỉ người được đề nghị (pendingOwner) tự nhận làm chủ, kèm transferOwnership')
            for k in f['quyen']:
                if k['role'] == 'owner':
                    k['role'] = 'writer'
            q.update(role='owner', pendingOwner=False)
            f['owner'] = self.email
            self._doi(f)
            return dict(q)
        self._duoc_chia_se(f)
        if 'pendingOwner' in body and (f['owner'] != self.email or (body.get('role') or q['role']) != 'writer'):
            raise KhoKhongCoQuyen('Chỉ chủ sở hữu đề nghị chuyển sở hữu, với vai writer')
        q.update({k: v for k, v in body.items() if k in ('role', 'pendingOwner')})
        return dict(q)

    def quyen_bo(self, file_id, quyen_id):
        f = self._lay(file_id)
        self._duoc_chia_se(f)
        q = self._quyen(f, quyen_id)
        if q['role'] == 'owner':
            raise KhoLoiHttp(403, 'cannotRemoveOwner', 'The owner of a file cannot be removed')
        f['quyen'].remove(q)


def _nguyen_tu(ham):
    @functools.wraps(ham)
    def boc(self, *a, **kw):
        with self.mc.khoa:
            return ham(self, *a, **kw)
    return boc


for _ten, _ham in list(vars(DriveGia).items()):               # mỗi lời gọi API một lượt, như máy chủ thật nhận từng yêu cầu
    if not _ten.startswith('_') and inspect.isfunction(_ham):
        setattr(DriveGia, _ten, _nguyen_tu(_ham))
