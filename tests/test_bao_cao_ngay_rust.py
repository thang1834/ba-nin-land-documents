"""Báo cáo ngày bản Rust (rust/crates/bao_cao_ngay) trùng scripts/bao_cao_ngay.py. Dữ liệu giả, không PII.

- Bộ ca cố định ca/ham.json lưu kết quả bản Python; `cargo test -p bao_cao_ngay` so bản Rust với các kết quả đó. Ở đây chạy lại bản Python
  trên đầu vào đã lưu: script đổi mà quên sinh lại ca (ca/sinh_ca.py) thì hỏng ở đây, không lặng lẽ so Rust với kết quả cũ.
- So ngẫu nhiên một hạt qua ví dụ `goi` (ca/so_ngau_nhien.py); bỏ qua khi chưa dựng (`cargo build --release -p bao_cao_ngay --example goi`
  trong rust/)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]
CA = GOC / 'rust' / 'crates' / 'bao_cao_ngay' / 'ca'


@pytest.fixture(scope='module')
def chung():
    sys.path.insert(0, str(CA))
    try:
        import chung as c
    finally:
        sys.path.remove(str(CA))
    return c


def _co_khac(v):
    """Giá trị time / timedelta ({"$khac": …}) không dựng lại được từ JSON."""
    if isinstance(v, list):
        return any(_co_khac(x) for x in v)
    if isinstance(v, dict):
        return '$khac' in v or any(_co_khac(x) for x in v.values())
    return False


def _tham(chung, vao):
    a = {k: chung.giai_ma(v) for k, v in vao.items() if k != 'nguon'}
    if 'nguon' in vao:
        d = {k: chung.giai_ma(v) for k, v in vao['nguon'].items() if k != 'so_ban_giao'}
        if 'so_ban_giao' in vao['nguon']:
            d['so_ban_giao'] = vao['nguon']['so_ban_giao']          # danh sách / None / {"$loi": câu} — chung.nguon tự đổi
        a['nguon'] = d
    return a


def test_ca_ham_con_khop_ban_python(chung):
    ca = json.loads((CA / 'ham.json').read_text(encoding='utf-8'))
    lech, so = [], 0
    for i, (ham, vao, ra) in enumerate(ca):
        if _co_khac(vao):
            continue
        so += 1
        _, moi = chung.goi(ham, _tham(chung, vao))
        if json.dumps(moi, ensure_ascii=False, sort_keys=True) != json.dumps(ra, ensure_ascii=False, sort_keys=True):
            lech.append(f'#{i} {ham}')
    assert so > 300
    assert not lech, f'{len(lech)} ca của ca/ham.json khác bản Python hiện tại — sinh lại: python -X utf8 {CA / "sinh_ca.py"}: {lech[:10]}'


def _goi():
    ten = 'goi.exe' if os.name == 'nt' else 'goi'
    if (p := os.environ.get('BANIN_BAO_CAO_NGAY_GOI')) and Path(p).is_file():     # ví dụ goi của cau_hinh cùng tên, cùng thư mục dựng (kiem.yml)
        return Path(p)
    for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target'):
        if g and (Path(g) / 'release' / 'examples' / ten).is_file():
            return Path(g) / 'release' / 'examples' / ten
    return None


def test_so_ngau_nhien_mot_hat():
    nhi_phan = _goi()
    if nhi_phan is None:
        pytest.skip('chưa dựng ví dụ goi (cargo build --release -p bao_cao_ngay --example goi trong rust/)')
    kq = subprocess.run([sys.executable, '-X', 'utf8', str(CA / 'so_ngau_nhien.py'), '--hat', '7', '--so-hat', '1', '--nhi-phan', str(nhi_phan)],
                        capture_output=True, text=True, encoding='utf-8', check=False, timeout=900)
    assert kq.returncode == 0, kq.stdout[-2000:] + kq.stderr[-2000:]
