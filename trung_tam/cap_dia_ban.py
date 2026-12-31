"""Cấp xã của một địa bàn trên máy chủ trung tâm ('Xã' / 'Phường' / 'Đặc khu' / '') và chữ thôn theo cấp cho câu máy chủ trả
(28/11/2026, người dùng: "đổi những chỗ như vậy sang tdp, cả phường đối với phường, đối với xã thì để là thôn, cả xã"). Cấp lấy như
config.commune_level_name: Địa chỉ 2 cấp ở cột cau_hinh của địa bàn → bảng có sẵn trong chương trình (config.ADDRESS_2_LEVEL) → ''. Chữ: config.village_owner
/ first_village_owner / whole_commune_owner (xã và chưa biết cấp giữ câu cũ). Bản Rust: may_chu tuyen::bao_cao_ngay::commune_level_name + loi::thon::village_owner."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _config():
    path = str(PROJECT_ROOT / 'scripts')
    if path not in sys.path:
        sys.path.insert(0, path)
    import config
    return config


def commune_level(locality):
    """locality: bản ghi M.Locality (hoặc None) → 'Xã' / 'Phường' / 'Đặc khu' / ''."""
    if locality is None:
        return ''
    config = _config()
    address = (locality.cau_hinh or {}).get('dia_chi_2_cap')
    address = address if isinstance(address, dict) else (config.ADDRESS_2_LEVEL.get(locality.ma) or {})
    return config._first_level(address.get('xa_moi'), config.COMMUNE_LEVEL)


def commune_level_id(session, locality_id):
    from trung_tam import mo_hinh as M
    return commune_level(session.get(M.Locality, locality_id)) if locality_id is not None else ''


def hamlet(locality):
    """'thôn' / 'TDP' / 'thôn / TDP' — giữa câu."""
    return _config().village_owner(commune_level(locality))


def first_hamlet(locality):
    """'Thôn' / 'TDP' / 'Thôn / TDP' — đầu câu."""
    return _config().first_village_owner(commune_level(locality))
