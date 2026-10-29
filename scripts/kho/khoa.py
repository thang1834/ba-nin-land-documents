"""
Khóa thuê (lease) trên kho Drive để hai máy không cùng chạy một việc độc quyền (cùng phiên Bước 1/3/5, sổ theo dõi, một hồ sơ
Bước 4…). Drive không có compare-and-swap nên khóa là "tạo rồi liệt kê, ai tạo sớm nhất thắng":

  1. tạo file 0 byte trong _he_thong/khoa/ mang thuộc tính gl = băm tên khóa, gx = hạn (giờ Drive + ttl), máy, email;
  2. chờ chỉ mục tìm kiếm (Drive chậm vài giây, kiểm 26/10/2026) rồi liệt kê các khóa cùng tên còn hạn;
  3. (createdTime, id) sớm nhất thắng; thua thì bỏ file của mình vào thùng rác.

Khóa chỉ để đỡ làm trùng, không bảo đảm tuyệt đối (chỉ mục chậm có thể làm hai bên cùng tưởng mình thắng): việc cần đúng tuyệt
đối phải kiểm lại bằng con_giu() trước mỗi lô ghi và dựa vào dấu hoàn tất của chính việc đó (giai đoạn 4). Hạn tính theo giờ
Drive (header Date), không theo đồng hồ máy. File khóa thuộc người tạo: khóa hết hạn của người khác không bỏ được vào thùng rác,
chỉ bị bỏ qua; mỗi máy tự dọn khóa hết hạn của mình (don_khoa_cua_minh).
"""

import hashlib
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from kho import dinh_danh as dd
from kho.loi import KhoDangGiu, KhoLoi

THU_MUC_KHOA = '_he_thong/khoa'
TTL = 600                   # giây một lần thuê
NHIP_TIM = 60               # giây giữa hai lần gia hạn
CHO_CHI_MUC = 2             # giây chờ Drive đưa khóa vừa tạo vào kết quả tìm kiếm
TRUONG_KHOA = 'id,name,createdTime,properties'   # liệt kê file khóa: đủ để xếp (createdTime, id) và đọc hạn / máy / email


@dataclass(frozen=True)
class Khoa:
    ten: str
    id: str
    may: str
    email: str
    tao_luc: str
    het_han: str            # ISO UTC theo giờ Drive


def _gl(ten):
    """Băm tên khóa sau NFC: hai máy gọi cùng một việc với tên gõ dấu khác dạng vẫn giành cùng một khóa."""
    return hashlib.sha256(unicodedata.normalize('NFC', str(ten)).encode('utf-8')).hexdigest()[:32]


def _iso(t):
    return t.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _doc_gio(s):
    return datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def _khoa(ten, f):
    tt = f.get('properties') or {}
    return Khoa(ten=ten, id=f['id'], may=tt.get('gm', ''), email=tt.get('ge', ''), tao_luc=f.get('createdTime', ''),
                het_han=tt.get('gx', ''))


def _con_han(kho, ten, bay_gio=None):
    """Các khóa cùng tên còn hạn, xếp theo (createdTime, id)."""
    bay_gio = bay_gio or kho.dr.gio_may_chu()
    q = f"properties has {{ key='gl' and value='{_gl(ten)}' }} and trashed = false"
    ds = [f for f in kho.dr.files_list(q, fields=TRUONG_KHOA) if (f.get('properties') or {}).get('gx')
          and _doc_gio(f['properties']['gx']) > bay_gio]
    return sorted(ds, key=lambda f: (f.get('createdTime') or '', f['id']))


def gianh_khoa(kho, ten, ttl_s=TTL, cho=CHO_CHI_MUC, ngu=time.sleep):
    """Giành khóa tên ten → Khoa nếu thắng, None nếu đang có máy khác giữ (xem_khoa để biết ai)."""
    bay_gio = kho.dr.gio_may_chu()
    if _con_han(kho, ten, bay_gio):
        return None                                   # có người giữ rồi: không tạo thêm file khóa vô ích
    cha = kho.tao_thu_muc(THU_MUC_KHOA).id
    tt = {'gl': _gl(ten), 'gk': 'khoa', 'gx': _iso(bay_gio + timedelta(seconds=ttl_s)),
          'gm': dd.cat_byte(kho.ai.may, 100), 'ge': dd.cat_byte(kho.ai.email, 100)}
    if kho.ai.viec:
        tt['gj'] = dd.cat_byte(kho.ai.viec, 100)
    cua_minh = kho.dr.tao({'id': kho.dr.generate_ids(1)[0], 'name': dd.cat_byte(f'{ten}.khoa', 200), 'parents': [cha],
                           'mimeType': 'application/octet-stream', 'properties': tt})
    if cho:
        ngu(cho)
    ds = _con_han(kho, ten)
    if cua_minh['id'] not in {f['id'] for f in ds}:   # chỉ mục chưa kịp có khóa của mình: vẫn tính nó
        ds = sorted(ds + [cua_minh], key=lambda f: (f.get('createdTime') or '', f['id']))
    if ds[0]['id'] == cua_minh['id']:
        return _khoa(ten, cua_minh)
    kho.dr.vao_thung_rac(cua_minh['id'])
    return None


def gia_han(kho, k, ttl_s=TTL):
    """Kéo dài hạn khóa đang giữ → Khoa mới; KhoLoi nếu khóa đã mất (bị bỏ, hết hạn rồi máy khác giành)."""
    if not con_giu(kho, k):
        raise KhoLoi(f'Mất khóa {k.ten} (hết hạn hoặc máy khác đã giành)')
    het = _iso(kho.dr.gio_may_chu() + timedelta(seconds=ttl_s))
    f = kho.dr.sua(k.id, {'properties': {'gx': het}})
    return _khoa(k.ten, f)


def con_giu(kho, k):
    """Rào chắn: khóa của mình còn hạn và vẫn là khóa sớm nhất cùng tên — gọi trước mỗi lô ghi lên kho."""
    ds = _con_han(kho, k.ten)
    return bool(ds) and ds[0]['id'] == k.id


def tra_khoa(kho, k):
    """Trả khóa (bỏ file khóa của mình vào thùng rác). Khóa đã mất thì thôi."""
    try:
        kho.dr.vao_thung_rac(k.id)
    except KhoLoi:
        pass


def xem_khoa(kho, ten):
    """Ai đang giữ khóa ten (rỗng nếu không ai)."""
    return [_khoa(ten, f) for f in _con_han(kho, ten)]


def liet_ke_khoa(kho):
    """Mọi file khóa trong _he_thong/khoa (một lượt liệt kê; tên file khóa là '<tên>.khoa', tên khóa chỉ lưu dạng băm trong thuộc tính
    nên không truy vấn theo tên được) → [(Khoa, còn hạn)] theo (tên, lúc tạo). Trang Quản trị kho xem ai đang giữ gì trên toàn kho và
    bao nhiêu khóa hết hạn chưa dọn (chủ khóa mới bỏ được file của mình; khóa thiếu hạn tính là hết hạn)."""
    t = kho.thong_tin(THU_MUC_KHOA)
    if t is None:
        return []
    bay_gio = kho.dr.gio_may_chu()
    out = []
    for f in kho.dr.files_list(f"'{dd.thoat_truy_van(t.id)}' in parents and trashed = false", fields=TRUONG_KHOA):
        ten, gx = f.get('name') or '', (f.get('properties') or {}).get('gx')
        ten = ten[:-len('.khoa')] if ten.endswith('.khoa') else ten
        out.append((_khoa(ten, f), bool(gx) and _doc_gio(gx) > bay_gio))
    return sorted(out, key=lambda x: (x[0].ten, x[0].tao_luc))


def xem_khoa_tien_to(kho, tien_to):
    """Khóa còn hạn có tên bắt đầu bằng tien_to (ví dụ mọi khóa hồ sơ của một phiên: '<địa bàn>:phien_<mã>_hs_') — lọc từ liet_ke_khoa."""
    return [k for k, con_han in liet_ke_khoa(kho) if con_han and k.ten.startswith(tien_to)]


def don_khoa_cua_minh(kho):
    """Bỏ vào thùng rác các file khóa hết hạn của chính mình (máy treo, bấm Dừng). Trả số file đã bỏ."""
    bay_gio = kho.dr.gio_may_chu()
    q = "'me' in owners and properties has { key='gk' and value='khoa' } and trashed = false"
    so = 0
    for f in kho.dr.files_list(q, fields=TRUONG_KHOA):
        gx = (f.get('properties') or {}).get('gx')
        if not gx or _doc_gio(gx) <= bay_gio:
            kho.dr.vao_thung_rac(f['id'])
            so += 1
    return so


def khoa_cua_may(kho):
    """Khóa còn hạn do chính máy + Gmail này đang giữ (thanh bên giao diện: biết máy mình đang giữ gì trước khi giải phóng)."""
    bay_gio = kho.dr.gio_may_chu()
    may, out = dd.cat_byte(kho.ai.may, 100), []
    for f in kho.dr.files_list("'me' in owners and properties has { key='gk' and value='khoa' } and trashed = false",
                               fields=TRUONG_KHOA):
        tt, ten = f.get('properties') or {}, f.get('name') or ''
        if tt.get('gm') == may and tt.get('gx') and _doc_gio(tt['gx']) > bay_gio:
            out.append(_khoa(ten[:-len('.khoa')] if ten.endswith('.khoa') else ten, f))
    return sorted(out, key=lambda x: x.ten)


def giai_phong_cua_may(kho, ten=None, cua_viec=None):
    """Bỏ mọi khóa (hoặc khóa tên ten) do chính máy + Gmail này đang giữ, kể cả còn hạn — sau khi bấm Dừng / máy treo mà
    không muốn chờ hết hạn. Khóa của lần chạy còn sống trên máy này (vùng tạm có bộ chạy / script còn chạy — ví dụ Bước 4
    --tham-gia ở dòng lệnh, ngoài giao diện) thì giữ lại. cua_viec: chỉ bỏ khóa của job này (Đẩy tiếp sau khi Dừng). Trả số khóa đã bỏ."""
    from kho import vung_tam
    q = "'me' in owners and properties has { key='gk' and value='khoa' } and trashed = false"
    if ten is not None:
        q += f" and properties has {{ key='gl' and value='{_gl(ten)}' }}"
    song = {dd.cat_byte(v.job, 100) for v in vung_tam.con_sot() if v.dang_song()}
    so = 0
    for f in kho.dr.files_list(q, fields=TRUONG_KHOA):
        tt = f.get('properties') or {}
        if tt.get('gm') != dd.cat_byte(kho.ai.may, 100) or tt.get('gj') in song:
            continue
        if cua_viec is not None and tt.get('gj') != dd.cat_byte(cua_viec, 100):
            continue
        kho.dr.vao_thung_rac(f['id'])
        so += 1
    return so


class GiuKhoa:
    """Giữ khóa trong khối with: giành khi vào (KhoDangGiu nếu máy khác đang giữ), gia hạn mỗi NHIP_TIM giây ở luồng nền, trả khi ra.
    self.mat = True nếu một lần gia hạn thất bại (mọi lỗi, không riêng KhoLoi — luồng nền không được chết im), self.loi ghi lý do
    — việc đang chạy phải kiểm con_giu() trước khi ghi tiếp."""

    def __init__(self, kho, ten, ttl_s=TTL, nhip=NHIP_TIM, cho=CHO_CHI_MUC, ngu=time.sleep):
        self.kho, self.ten, self.ttl_s, self.nhip, self.cho, self.ngu = kho, ten, ttl_s, nhip, cho, ngu
        self.khoa, self.mat, self.loi = None, False, None
        self._dung = threading.Event()
        self._luong = None

    def __enter__(self):
        self.khoa = gianh_khoa(self.kho, self.ten, self.ttl_s, self.cho, self.ngu)
        if self.khoa is None:
            ai = ', '.join(f'{k.email} ({k.may}, hết hạn {k.het_han})' for k in xem_khoa(self.kho, self.ten)) or 'máy khác'
            raise KhoDangGiu(f'Đang có người giữ "{self.ten}": {ai} — chờ họ xong hoặc khóa hết hạn rồi chạy lại')
        if self.nhip:
            self._luong = threading.Thread(target=self._nhip_tim, daemon=True)
            self._luong.start()
        return self

    def _nhip_tim(self):
        while not self._dung.wait(self.nhip):
            try:
                self.khoa = gia_han(self.kho, self.khoa, self.ttl_s)
            except Exception as e:  # noqa: BLE001 — gia hạn hỏng vì bất cứ lý do gì (đứt mạng giữa phản hồi, header lạ) là mất khóa
                self.mat, self.loi = True, f'{type(e).__name__}: {e}'
                return

    def __exit__(self, *exc):
        self._dung.set()
        if self._luong:
            self._luong.join(timeout=5)
        tra_khoa(self.kho, self.khoa)
        return False
