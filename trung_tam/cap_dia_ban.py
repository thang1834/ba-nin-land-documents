"""Cấp xã của một địa bàn trên máy chủ trung tâm ('Xã' / 'Phường' / 'Đặc khu' / '') và chữ thôn theo cấp cho câu máy chủ trả
(28/11/2026, người dùng: "đổi những chỗ như vậy sang tdp, cả phường đối với phường, đối với xã thì để là thôn, cả xã"). Cấp lấy như
config.cap_xa: Địa chỉ 2 cấp ở cột cau_hinh của địa bàn → bảng có sẵn trong chương trình (config.DIA_CHI_2_CAP) → ''. Chữ: config.chu_thon
/ chu_thon_dau / chu_ca_xa (xã và chưa biết cấp giữ câu cũ). Bản Rust: may_chu tuyen::bao_cao_ngay::cap_xa + loi::thon::chu_thon."""
import sys
from pathlib import Path

GOC_DU_AN = Path(__file__).resolve().parent.parent


def _cfg():
    duong = str(GOC_DU_AN / 'scripts')
    if duong not in sys.path:
        sys.path.insert(0, duong)
    import config
    return config


def cap_xa(db):
    """db: bản ghi M.DiaBan (hoặc None) → 'Xã' / 'Phường' / 'Đặc khu' / ''."""
    if db is None:
        return ''
    cfg = _cfg()
    dc = (db.cau_hinh or {}).get('dia_chi_2_cap')
    dc = dc if isinstance(dc, dict) else (cfg.DIA_CHI_2_CAP.get(db.ma) or {})
    return cfg._cap_dau(dc.get('xa_moi'), cfg.CAP_XA)


def cap_xa_id(phien, dia_ban_id):
    from trung_tam import mo_hinh as M
    return cap_xa(phien.get(M.DiaBan, dia_ban_id)) if dia_ban_id is not None else ''


def thon(db):
    """'thôn' / 'TDP' / 'thôn / TDP' — giữa câu."""
    return _cfg().chu_thon(cap_xa(db))


def thon_dau(db):
    """'Thôn' / 'TDP' / 'Thôn / TDP' — đầu câu."""
    return _cfg().chu_thon_dau(cap_xa(db))
