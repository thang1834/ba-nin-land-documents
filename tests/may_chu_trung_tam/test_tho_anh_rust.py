"""Đầu-cuối khung việc ảnh GĐ A (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*): máy chủ thử (Python + cửa Rust
`rust ghi *`, CSDL thử) xếp sẵn việc `anh_trang` cho một trang Tiếp nhận → `banin-tho chay --loai anh_trang --mot-lan` nhận việc qua
cửa (viec_tep ghi lúc giao), tải ảnh gốc (GET /tho/tep/{sha256}), đọc cỡ ảnh, báo `POST /tho/viec/{id}/anh-xong` (tuyến chỉ có bản Rust)
→ trang mang cỡ ảnh thật, việc xong `ap`. Không khai `--loai` thì máy thợ không nhận việc ảnh (GĐ A chưa xử lý ảnh thật).

Cần nhị phân: BANIN_THO_RUST=<banin-tho.exe> (`cargo build -p tho`) và banin-may-chu (như test_cua_rust); không có thì bỏ qua."""

import hashlib
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import sessionmaker_
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

ROOT = Path(__file__).resolve().parents[2]
# JPEG tối thiểu đủ đầu tệp: SOI, APP0 (16 byte), SOF0 cao 600 rộng 800, EOI
JPEG = bytes([0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, *b'JFIF\x00', *([0] * 9), 0xFF, 0xC0, 0x00, 0x11, 0x08, 0x02, 0x58, 0x03, 0x20, 0x03,
              *([0] * 9), 0xFF, 0xD9])
SHA = hashlib.sha256(JPEG).hexdigest()


@pytest.fixture
def nhi_phan():
    p = os.environ.get('BANIN_THO_RUST', '')
    if not p or not Path(p).is_file():
        pytest.skip('chưa có nhị phân banin-tho (BANIN_THO_RUST=<đường dẫn>, cargo build -p tho)')
    return p


def _gieo(m):
    c = _gieo_nhap(m)
    f = m.kho / SHA[:2] / SHA[2:4] / SHA
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(JPEG)
    with sessionmaker_(m) as p:
        t = M.Tep(sha256=SHA, co=len(JPEG))
        h = M.TnHoSo(dia_ban_id=c['db0'], ngay=date(2026, 12, 1), thon='Alpha', ma='GT9', nguoi_dung_id=c['id_nv'])
        p.add_all([t, h])
        p.flush()
        tr = M.TnTrang(ho_so_id=h.id, loai='GT', stt=1, tep_id=t.id, rong=100, cao=100)
        p.add(tr)
        p.flush()
        v = M.Viec(dia_ban_id=c['db0'], loai='anh_trang', trang_thai='cho', tham_so={'ho_so_id': h.id, 'trang_id': tr.id, 'tep': [SHA]})
        p.add(v)
        p.commit()
        c.update({'trang': tr.id, 'viec': v.id})
    return c


def _chay(nhi_phan, m, c, tmp_path, *argv, may_chu=None):
    tam = tmp_path / 'tam'                          # thư mục tạm riêng: banin-tho dọn thư mục tạm sót lúc khởi động — không đụng %TEMP% thật
    tam.mkdir(exist_ok=True)
    bien = {**os.environ, 'LOCALAPPDATA': str(tmp_path), 'TRUNG_TAM_KHOA_THO': c['h']['tho']['Authorization'].removeprefix('Bearer '),
            'BANIN_PYTHON': sys.executable, 'BANIN_GOC': str(ROOT), 'PYTHONIOENCODING': 'utf-8', 'TEMP': str(tam), 'TMP': str(tam)}
    return subprocess.run([nhi_phan, 'chay', '--may-chu', may_chu or m.cua.goc, '--mot-lan', *argv], env=bien, cwd=ROOT, capture_output=True,
                          text=True, encoding='utf-8', errors='replace', timeout=300)


def _doc(m, c):
    with m.engine.connect() as kn:
        v = kn.execute(text('SELECT trang_thai, ket_qua::text FROM viec WHERE id = :i'), {'i': c['viec']}).one()
        tr = kn.execute(text('SELECT rong, cao FROM tn_trang WHERE id = :i'), {'i': c['trang']}).one()
        vt = kn.execute(text('SELECT viec_id, sha256 FROM viec_tep')).all()
    return v[0], json.loads(v[1]) if v[1] else None, tuple(tr), vt


def test_banin_tho_lam_viec_anh_trang_qua_cua(nhi_phan, may_nhap, tmp_path):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    r = _chay(nhi_phan, m, c, tmp_path, '--loai', 'anh_trang')
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    tt, kq, tr, vt = _doc(m, c)
    assert (tt, kq, tr) == ('xong', {'ap': True, 'trang_id': c['trang']}, (800, 600)), (r.stdout[-2000:], r.stderr[-2000:])
    assert vt == [] or vt == [(c['viec'], SHA)]          # dòng của việc đã thôi `dang_lam` dọn ở lượt giao / phát gói sau
    assert not list((tmp_path / 'tam').glob('gtdd_anh_tho_*'))   # ảnh hồ sơ không nằm lại thư mục tạm
    with m.engine.connect() as kn:
        assert kn.execute(text("SELECT count(*) FROM nhat_ky WHERE hanh_dong = 'anh_may_tho' AND nguon = 'tu_dong'")).scalar() == 1


def test_banin_tho_khong_nhan_viec_anh_khi_khong_khai_loai(nhi_phan, may_nhap, tmp_path):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    r = _chay(nhi_phan, m, c, tmp_path)
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    assert _doc(m, c)[:3] == ('cho', None, (100, 100))


def test_banin_tho_cua_chet_404_la_loi_tam_thoi(nhi_phan, may_nhap, tmp_path):  # noqa: F811
    """Máy thợ nói thẳng với Python (cửa chết): anh-xong 404 → báo lỗi kèm thử lại (việc về hàng / hết lượt thì lỗi), trang không đổi."""
    m = may_nhap
    c = _gieo(m)
    r = _chay(nhi_phan, m, c, tmp_path, '--loai', 'anh_trang', may_chu=f'http://127.0.0.1:{m.cong_py}')
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    tt, kq, tr, _ = _doc(m, c)
    assert tt in ('cho', 'loi') and kq is None and tr == (100, 100), (tt, kq, r.stdout[-1500:])
    with m.engine.connect() as kn:
        cau = kn.execute(text('SELECT coalesce(loi, thong_bao) FROM viec WHERE id = :i'), {'i': c['viec']}).scalar()
    assert 'không đẩy được kết quả lên máy chủ' in cau or 'ngừng giữa chừng' in cau, cau


def test_banin_tho_loai_anh_trang_hop_le_trong_tham_so(nhi_phan, tmp_path):
    r = subprocess.run([nhi_phan, 'chay', '--may-chu', 'http://127.0.0.1:9', '--loai', 'anh_trang_khong_co'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env={**os.environ, 'LOCALAPPDATA': str(tmp_path), 'TEMP': str(tmp_path),
                                                            'TMP': str(tmp_path)}, timeout=60)
    assert r.returncode == 2 and "'anh_trang'" in r.stderr, r.stderr
