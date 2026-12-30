"""So bản Python và bản Rust của scripts/xuat_dia_ban_app.py ↔ `banin xuat-dia-ban-app` (rust/README.md mục Công cụ một lần) trên cùng
cây data/ giả (địa bàn khai đủ thôn / tờ / mã xã / địa chỉ 2 cấp, địa bàn tên có dấu chưa khai gì): cùng mã thoát, dòng in, câu lỗi, cùng
byte file JSON ra (trừ giờ "tao_luc") — --goc, GTDD_DATA_ROOT, thư mục ra chưa có, chưa có địa bàn, thiếu --ra.

Cần nhị phân: BANIN_LENH_RUST_TEP (hay <CARGO_TARGET_DIR | rust/target>/<release|debug>/banin; `cargo build -p banin --bin banin`);
không có thì bỏ qua."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]
SCRIPT = GOC / 'scripts' / 'xuat_dia_ban_app.py'
TEN = 'banin.exe' if os.name == 'nt' else 'banin'


def _nhi_phan():
    ung = [os.environ.get('BANIN_LENH_RUST_TEP')]
    ung += [Path(g) / k / TEN for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g for k in ('release', 'debug')]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


BANIN = _nhi_phan()
pytestmark = pytest.mark.skipif(BANIN is None, reason='chưa dựng nhị phân banin (cargo build -p banin --bin banin trong rust/)')


def _chay(ban, du_lieu, *doi_so):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH', 'GTDD_'))}
    e.update({'GTDD_DATA_ROOT': str(du_lieu), 'BANIN_GOC': str(GOC), 'PYTHONIOENCODING': 'utf-8'})
    cmd = [BANIN, 'xuat-dia-ban-app', *doi_so] if ban == 'rust' else [sys.executable, '-X', 'utf8', str(SCRIPT), *doi_so]
    p = subprocess.run(cmd, cwd=GOC, env=e, capture_output=True, text=True, encoding='utf-8', timeout=120)
    return p.returncode, p.stdout, (p.stderr.strip().splitlines() or [''])[-1]


def _bo_gio(b):
    return re.sub(rb'"tao_luc": "[^"]*"', b'"tao_luc": "<gio>"', b)


@pytest.fixture
def cay(dia_ban_tam):
    cfg = dia_ban_tam
    cfg.save_villages(['An Đức', 'Chợ Sa'], sheet_map={'An Đức': ['7', '8']}, old_village={'An Đức': {'Triệu': ['26']}})
    cfg.save_commune_code('07519')
    cfg.save_two_level_address({'xa_moi': 'Xã Phú Mẫu', 'tinh_moi': 'Tỉnh Thử', 'xa_cu': ['Cũ Một', 'Cũ Hai'],
                           'thon_doi': {'Triệu': 'An Đức'}})
    cfg.save_name('Tỉnh Thử', 'Phú Mẫu')
    cfg.create_locality('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    cfg.save_locality('t/p', cfg.DATA_ROOT)
    return Path(cfg.DATA_ROOT)


@pytest.mark.parametrize('co_goc', [True, False])
def test_hai_ban_cung_byte(cay, tmp_path, co_goc):
    kq = {}
    for ban in ('python', 'rust'):
        ra = tmp_path / ban / 'chua_co' / 'dia_ban.json'
        ma, dong, loi = _chay(ban, cay, '--ra', str(ra), *(('--goc', str(cay)) if co_goc else ()))
        kq[ban] = (ma, dong, loi, _bo_gio(ra.read_bytes()))
    assert kq['python'] == kq['rust']
    assert kq['rust'][0] == 0 and kq['rust'][1] == 'Đã ghi 2 địa bàn: bac_ninh/cam_ly, t/p\n'


def test_chua_co_dia_ban(tmp_path):
    for ban in ('python', 'rust'):
        ra = tmp_path / f'{ban}.json'
        ma, dong, loi = _chay(ban, tmp_path, '--ra', str(ra), '--goc', str(tmp_path))
        assert (ma, dong, loi) == (1, '', 'Chưa có địa bàn nào trong data/ — tạo địa bàn ở trang Quản trị trước') and not ra.exists(), ban


def test_thieu_ra(tmp_path):
    for ban in ('python', 'rust'):
        ma, dong, loi = _chay(ban, tmp_path)
        assert ma == 2 and dong == '' and loi.endswith('error: the following arguments are required: --ra'), ban
