"""Rà soát C5a (hunter T7, Drive giả) — Drive tự tăng `version` vài giây sau khi tạo file dù không ai sửa (modifiedTime giữ nguyên;
ghi ở scripts/kho/kho.py:11-13 và mô phỏng bằng MayChuGia.tang_phien_ban_sau_tao — nhưng bản giả tăng NGAY ở lần đọc đầu tiên nên
không bao giờ có lần đọc "trước khi tăng").

T7-902 (đỏ): job kéo một file máy khác vừa tạo (trước khi Drive tự tăng) → gốc ba bên ghi phiên bản trước-tăng; job đẩy bản sửa →
dong_bo.day thấy r.phien_ban != b['phien_ban'] (scripts/kho/dong_bo.py:158-161) → 'xung_dot': bản sửa thành file *.xung_dot_<máy>_*,
file chính trên kho không được cập nhật, dù không ai khác sửa.
Control (xanh): kéo SAU khi Drive đã tự tăng → 'cap_nhat' bình thường.
"""

import pytest

import config
from kho import dong_bo, vung_tam
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 'bac_ninh/viet_yen'
P = f'{DB}/dot/p1/manifest.json'


def kho_cua(mc, email, may='MAY01', viec=None):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=viec), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = kho_cua(m, KHO)
    t = k.dam_bao_diem_vao(DB)
    m.chia_se(t.id, AN, 'writer')
    m.chia_se(t.id, BINH, 'writer')
    m.tang_phien_ban_sau_tao = False          # Drive thật: tăng theo thời gian (~vài giây), không theo lần đọc
    return m


def _drive_tu_tang(mc, fid):
    f = mc.files[fid]
    f['version'] += 1                         # modifiedTime giữ nguyên, nội dung giữ nguyên


def _chay(mc, keo_truoc_khi_tang):
    t = kho_cua(mc, BINH, 'MAY02').ghi_bytes(P, b'{"phien": "p1", "buoc": 1}')     # job trước (máy Bình) vừa đẩy manifest
    if not keo_truoc_khi_tang:
        _drive_tu_tang(mc, t.id)
    vt = vung_tam.tao(3, 'p1', han_che_quyen=False)
    an = kho_cua(mc, AN, 'MAY01', viec=vt.job)
    dong_bo.keo(an, vt, [P])                  # job sau (máy An) kéo manifest
    if keo_truoc_khi_tang:
        _drive_tu_tang(mc, t.id)              # vài giây sau Drive tự tăng version
    vt.cuc_bo(P).write_bytes(b'{"phien": "p1", "buoc": 3}')                         # An chạy bước, sửa manifest
    da = dong_bo.day(an, vt, [f'{DB}/dot/p1'])
    return da[P], kho_cua(mc, KHO).doc_bytes(P)


def test_t7_902_keo_truoc_khi_drive_tu_tang_phien_ban_thi_day_thanh_xung_dot(mc):
    kq, tren_kho = _chay(mc, keo_truoc_khi_tang=True)
    assert (kq['hanh_dong'], tren_kho) == ('cap_nhat', b'{"phien": "p1", "buoc": 3}'), \
        f"không ai sửa manifest nhưng đẩy thành {kq['hanh_dong']} → {kq.get('dich')}"


def test_t7_control_keo_sau_khi_drive_tu_tang_thi_cap_nhat(mc):
    kq, tren_kho = _chay(mc, keo_truoc_khi_tang=False)
    assert (kq['hanh_dong'], tren_kho) == ('cap_nhat', b'{"phien": "p1", "buoc": 3}')
