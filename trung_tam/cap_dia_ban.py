"""Cấp xã của một địa bàn trên máy chủ trung tâm ('Xã' / 'Phường' / 'Đặc khu' / '') và chữ thôn theo cấp cho câu máy chủ trả
(28/11/2026, người dùng: "đổi những chỗ như vậy sang tdp, cả phường đối với phường, đối với xã thì để là thôn, cả xã"). Cấp lấy như
config.cap_xa: Địa chỉ 2 cấp ở cột cau_hinh của địa bàn → bảng có sẵn trong chương trình (config.DIA_CHI_2_CAP) → ''. Chữ: config.chu_thon
/ chu_thon_dau / chu_ca_xa (xã và chưa biết cấp giữ câu cũ). Bản Rust: may_chu tuyen::bao_cao_ngay::cap_xa + loi::thon::chu_thon."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _config():
    path = str(PROJECT_ROOT / 'scripts')
    if path not in sys.path:
        sys.path.insert(0, path)
    import config
    return config


def cap_xa(locality):
    """locality: bản ghi M.DiaBan (hoặc None) → 'Xã' / 'Phường' / 'Đặc khu' / ''."""
    if locality is None:
        return ''
    config = _config()
    address = (locality.cau_hinh or {}).get('dia_chi_2_cap')
    address = address if isinstance(address, dict) else (config.DIA_CHI_2_CAP.get(locality.ma) or {})
    return config._cap_dau(address.get('xa_moi'), config.CAP_XA)


def cap_xa_id(session, dia_ban_id):
    from trung_tam import mo_hinh as M
    return cap_xa(session.get(M.DiaBan, dia_ban_id)) if dia_ban_id is not None else ''


def thon(locality):
    """'thôn' / 'TDP' / 'thôn / TDP' — giữa câu."""
    return _config().chu_thon(cap_xa(locality))


def thon_dau(locality):
    """'Thôn' / 'TDP' / 'Thôn / TDP' — đầu câu."""
    return _config().chu_thon_dau(cap_xa(locality))
