"""
Dung lượng Drive. Tài khoản kho chịu phần lớn (mọi file sau khi nhận sở hữu, kể cả ảnh trang PNG ~1,2 GB/địa bàn, thùng rác và
_cu_*); mỗi người chịu tạm phần file mình vừa tạo cho tới khi kho nhận sở hữu. Người trong nhóm không đọc được `about` của tài khoản
kho, nên máy quản trị ghi số liệu kho vào _he_thong/dung_luong.json (ghi_ban_ghi_kho) cho mọi máy đọc.
"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

from kho.loi import KhoLoi

OK, WARN, ERR = '✓', '⚠', '✗'
NGUONG_CANH_BAO, NGUONG_CHAN = 0.80, 0.95      # tỷ lệ dung lượng kho: cảnh báo / chặn đẩy thêm
TOI_THIEU_CA_NHAN = 2 * 1024 ** 3               # mỗi người nên còn trống ≥ 2 GB cho file chờ kho nhận sở hữu
BAN_GHI_KHO = '_he_thong/dung_luong.json'       # đường dẫn logic trong kho
CU_SAU = timedelta(hours=1)                     # bản ghi cũ hơn → việc nền của máy quản trị có thể đã dừng


@dataclass(frozen=True)
class DungLuong:
    email: str
    gioi_han: int | None        # None = không giới hạn
    da_dung: int                # gồm cả Gmail/Photos của tài khoản đó
    trong_drive: int
    thung_rac: int
    luc: str | None = None      # thời điểm đo (bản ghi kho)

    @property
    def ty_le(self):
        return self.da_dung / self.gioi_han if self.gioi_han else None

    @property
    def con_trong(self):
        return max(self.gioi_han - self.da_dung, 0) if self.gioi_han else None


def gb(n):
    return f'{int(n) / 1024 ** 3:.1f} GB' if n not in (None, '') else '?'


def doc(dr):
    d = dr.about(fields='user(emailAddress),storageQuota')
    q = d.get('storageQuota') or {}
    return DungLuong(email=d['user']['emailAddress'], gioi_han=int(q['limit']) if q.get('limit') else None,
                     da_dung=int(q.get('usage') or 0), trong_drive=int(q.get('usageInDrive') or 0),
                     thung_rac=int(q.get('usageInDriveTrash') or 0))


def mo_ta(dl):
    tong = gb(dl.gioi_han) if dl.gioi_han else 'không giới hạn'
    return f'{gb(dl.da_dung)} / {tong} (Drive {gb(dl.trong_drive)}, thùng rác {gb(dl.thung_rac)})'


def danh_gia_kho(dl, them=0):
    """Dung lượng tài khoản kho (them: số byte sắp đẩy) → (ký hiệu, câu). ≥ 95 % chặn, ≥ 80 % cảnh báo."""
    if not dl.gioi_han:
        return OK, f'Dung lượng kho: {mo_ta(dl)}'
    ty_le = (dl.da_dung + them) / dl.gioi_han
    if ty_le >= NGUONG_CHAN:
        return ERR, f'Kho gần đầy ({ty_le:.0%}): {mo_ta(dl)} — quản trị nâng gói Google One hoặc dọn _cu_*/thùng rác trước khi đẩy thêm'
    if ty_le >= NGUONG_CANH_BAO:
        return WARN, f'Kho đã dùng {ty_le:.0%}: {mo_ta(dl)} — báo quản trị nâng gói Google One'
    return OK, f'Dung lượng kho: {mo_ta(dl)}'


def danh_gia_ca_nhan(dl):
    """Dung lượng Gmail của người đang đăng nhập → (ký hiệu, câu)."""
    if dl.con_trong is not None and dl.con_trong < TOI_THIEU_CA_NHAN:
        return WARN, (f'Gmail {dl.email} chỉ còn {gb(dl.con_trong)} trống — file bạn tạo nằm tạm ở dung lượng của bạn tới khi '
                      f'kho nhận sở hữu; nên còn ≥ {gb(TOI_THIEU_CA_NHAN)}')
    return OK, f'Dung lượng Gmail {dl.email}: {mo_ta(dl)}'


def ghi_ban_ghi_kho(kho, dl):
    """(Máy quản trị) ghi số liệu kho cho mọi máy đọc."""
    d = asdict(dl)
    d['luc'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return kho.ghi_bytes(BAN_GHI_KHO, json.dumps(d, ensure_ascii=False, indent=1).encode('utf-8'))


def doc_ban_ghi_kho(kho):
    """Số liệu kho do máy quản trị ghi, hoặc None nếu chưa có."""
    if kho.thong_tin(BAN_GHI_KHO) is None:
        return None
    return DungLuong(**json.loads(kho.doc_bytes(BAN_GHI_KHO).decode('utf-8')))


def ban_ghi_cu(dl, bay_gio=None):
    if not dl.luc:
        return True
    luc = datetime.strptime(dl.luc, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    return (bay_gio or datetime.now(timezone.utc)) - luc > CU_SAU


def chan_day(kho, them=0):
    """Câu chặn khi kho (bản ghi _he_thong/dung_luong.json của máy quản trị, còn mới) cộng them byte sắp đẩy ≥ 95 % (NGUONG_CHAN),
    không thì None — chung cho nút tải file lên của giao diện (kho_ui.tai_len_*) và Bước 4 --tham-gia (dieu_phoi.vong_nhan_viec), cùng
    câu với bộ chạy. Chưa có bản ghi, bản ghi cũ (việc nền dừng — Bước 0 / thanh bên đã báo) hay không đọc được thì không chặn."""
    try:
        dl = doc_ban_ghi_kho(kho)
    except KhoLoi:
        return None
    if dl is None or ban_ghi_cu(dl):
        return None
    muc, cau = danh_gia_kho(dl, them)
    return f'{cau} — KHÔNG đẩy (kho từ {NGUONG_CHAN:.0%})' if muc == ERR else None
