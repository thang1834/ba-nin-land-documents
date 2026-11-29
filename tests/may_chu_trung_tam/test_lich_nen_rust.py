"""Lượt 23:00 Báo cáo ngày cả lượt bằng Rust (`banin-may-chu lich-nen bao-cao-ngay`, rust/crates/may_chu/src/viec_nen/lich_nen.rs) so với
bản Python (`python -m trung_tam.lich_nen bao-cao-ngay` — lich_bao_cao_ngay.chay_luot) trên CSDL thử và máy chủ Google giả (google_gia.py,
dựng lại cho mỗi bản; máy chủ nối Drive): cùng dữ liệu gieo (test_cua_rust_bao_cao_ngay._gieo_bcn, thêm thôn cho địa bàn có file hỏng và
địa bàn có tệp đã mất khỏi kho), mỗi bản một lượt. So: ảnh chụp mọi bảng (nhật ký, lịch sử, cây tệp, sheet_nho), nội dung tệp trong kho,
trạng thái Drive, túi yêu cầu Drive, nội dung Google Sheet ô từng ô, câu "xong x/y". Địa bàn bản Rust nhường (tệp đã mất) do bản Python
làm qua `--dia-ban`. Khóa lượt dùng chung: đang có tiến trình khác giữ thì cả hai bản bỏ lượt. Vỏ banin-lich-nen chọn bản như banin-lam-viec.
Dữ liệu giả, không PII, không gọi Google thật.

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> hoặc bản dựng trong CARGO_TARGET_DIR / rust/target (release trước debug)."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import khoa_chung as KC
from trung_tam import lich_bao_cao_ngay as LBC
from trung_tam import mo_hinh as M

from . import google_gia as GG
from . import http_that
from .test_cua_rust import _nhi_phan
from .test_cua_rust_bao_cao_ngay import _bo_tep, _cay_tep, _gieo_bcn
from .test_cua_rust_ghi import _anh, _bo_dem, _so_anh, _tra_bo_dem, sessionmaker_

pytestmark = pytest.mark.nhieu_ket_noi

GOC = Path(__file__).resolve().parents[2]
SITE = Path(__file__).resolve().parent / 'google_gia_site'
DAU = re.compile(r'"banin_sha256": "[0-9a-f]{64}"')


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    tm = tmp_path_factory.mktemp('lich_nen')
    m = May()
    m.exe, m.tm, m.engine, m.url, m.ten, m.kho = exe, tm, engine_thu, url_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.dist = tm / 'dist'
    m.dist.mkdir()
    (m.dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        yield m
    finally:
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _gieo(m):
    c = _gieo_bcn(m)
    with sessionmaker_(m) as p:                   # db3: file hỏng + tóm tắt không phải UTF-8; db4: tệp đã mất khỏi kho
        p.add_all([M.Thon(dia_ban_id=c['db3'], ten='Một', thu_tu=0), M.Thon(dia_ban_id=c['db4'], ten='Một', thu_tu=0)])
        p.execute(text('DELETE FROM sheet_nho'))
        p.commit()
    return c


def _env(m, goc, dia):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_', 'TRUNG_TAM_', 'GOOGLE_GIA'))}
    env.update(TRUNG_TAM_DB_URL=m.url, TRUNG_TAM_KHO_TEP=str(m.kho), TRUNG_TAM_KHO_DRIVE_TOKEN=str(goc / 'token.json'),
               TRUNG_TAM_WEB_DIST=str(m.dist), TRUNG_TAM_PHU_RUST='0', PYTHONIOENCODING='utf-8', PYTHONUTF8='1',
               GOOGLE_GIA=dia, BANIN_GOOGLE_GOC_THU=dia, BANIN_LICH_PYTHON=sys.executable,
               PYTHONPATH=os.pathsep.join([str(SITE), *filter(None, [os.environ.get('PYTHONPATH')])]))
    return env


def _lenh(m, ban):
    return [sys.executable, '-X', 'utf8', '-m', 'trung_tam.lich_nen', 'bao-cao-ngay'] if ban == 'py' else [str(m.exe), 'lich-nen',
                                                                                                         'bao-cao-ngay']


def _luot(m, ban):
    """Gieo lại, một lượt của `ban` trên Google giả mới → (mã thoát, stderr, kết quả so được, ngữ cảnh gieo)."""
    c = _gieo(m)
    goc = m.tm / f'{ban}_{len(list(m.tm.iterdir()))}'
    goc.mkdir()
    GG.token(goc / 'token.json')
    dr = GG.Drive()
    sv = GG.may_chu(dr)
    try:
        r = subprocess.run(_lenh(m, ban), cwd=GOC, env=_env(m, goc, f'http://127.0.0.1:{sv.server_address[1]}'), capture_output=True,
                           timeout=300)
    finally:
        sv.shutdown()
    anh = _bo_tep(_anh(m))
    for d in anh.get('sheet_nho', ()):
        if d.get('dau') and re.fullmatch(r'[0-9a-f]{64}', d['dau']):
            d['dau'] = 'DAU'                      # sha256 của xlsx: hai bản ghi xlsx khác byte
    with m.engine.connect() as kn:
        sha_tep = kn.execute(text("SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id WHERE f.duong LIKE '%.xlsx' "
                                  'AND f.dia_ban_id = :d'), {'d': c['db0']}).scalar()
    sheet_tt = [tt for (_, loai, tt, *_) in dr.anh() if loai == GG.SHEET]
    kq = {'anh': anh, 'cay': _cay_tep(m), 'drive': [tuple(DAU.sub('"banin_sha256": "DAU"', x) if isinstance(x, str) else x for x in f)
                                                    for f in dr.anh()],
          'yeu_cau': sorted(DAU.sub('"banin_sha256": "DAU"', x) for x in dr.yeu_cau()), 'sheet': GG.sheet_xlsx(dr),
          'dau_dung': [f'"banin_sha256": "{sha_tep}"' in x for x in sheet_tt]}
    return r.returncode, r.stderr.decode('utf-8', 'replace'), kq, c


def test_ca_luot_ban_rust_trung_ban_python(may):
    ma_py, loi_py, py, c = _luot(may, 'py')
    ma_rs, loi_rs, rs, _ = _luot(may, 'rs')
    assert ma_py == 0, loi_py
    assert ma_rs == 0, loi_rs
    assert not (lech := _so_anh(py['anh'], rs['anh'])), '\n'.join(lech[:30])
    for k in ('cay', 'drive', 'yeu_cau', 'sheet', 'dau_dung'):
        assert py[k] == rs[k], k
    assert rs['dau_dung'] == [True] and len(rs['sheet']) == 1               # một Sheet "Báo cáo công việc — …", dấu = sha256 tệp hiện có
    nk = [d for d in rs['anh']['nhat_ky'] if d['doi_tuong'] == 'bao_cao_ngay']
    assert len(nk) == 1 and nk[0]['nguoi_dung_id'] is None and '"tu_dong": true' in nk[0]['sau']
    assert 'xong 1/4 địa bàn' in loi_py and 'xong 1/4 địa bàn' in loi_rs
    assert f'địa bàn id {c["db4"]} để bản Python làm' in loi_rs                # tệp không còn trên đĩa → bản Python (--dia-ban)
    # db3 (file hỏng) bản Rust, db4 bản Python con — nhật ký của tiến trình con ra cùng stderr (journald), như lượt bản Python
    assert loi_rs.count('không đọc được file của địa bàn') == loi_py.count('không đọc được file của địa bàn') == 2, loi_rs
    assert 'lỗi ở địa bàn' not in loi_rs, loi_rs


@pytest.mark.parametrize('ban', ['py', 'rs'])
def test_khoa_luot_dang_giu_thi_bo_luot(may, ban):
    """Khóa lượt (khoa_chung 'lich_bao_cao_ngay') đang có tiến trình khác giữ: cả hai bản bỏ lượt, mã 0, không ghi gì."""
    _gieo(may)
    truoc = _anh(may)
    goc = may.tm / f'khoa_{ban}'
    goc.mkdir()
    GG.token(goc / 'token.json')
    with KC.thu_giu(may.engine, LBC.KHOA_LUOT) as duoc:
        assert duoc
        r = subprocess.run(_lenh(may, ban), cwd=GOC, env=_env(may, goc, 'http://127.0.0.1:9'), capture_output=True, timeout=120)
    loi = r.stderr.decode('utf-8', 'replace')
    assert r.returncode == 0 and 'lượt đang chạy ở tiến trình khác' in loi, loi
    assert not _so_anh(truoc, _anh(may))


def test_chay_luot_giu_khoa_tren_csdl_thu(may, monkeypatch):
    """chay_luot: lấy được khóa thì chạy chay_mot_luot (đang chạy thì tiến trình khác không lấy được), nhả khi xong."""
    from types import SimpleNamespace
    app = SimpleNamespace(state=SimpleNamespace(engine=may.engine))
    thay = []

    def luot(a):
        with KC.thu_giu(may.engine, LBC.KHOA_LUOT) as duoc:
            thay.append(duoc)
        return {1: 2}
    monkeypatch.setattr(LBC, 'chay_mot_luot', luot)
    assert LBC.chay_luot(app) == {1: 2} and thay == [False]
    assert LBC.chay_luot(app) == {1: 2} and thay == [False, False]
    with KC.thu_giu(may.engine, LBC.KHOA_LUOT) as duoc:
        assert duoc and LBC.chay_luot(app) is None and len(thay) == 2


# ------------------------------------------------------------------------------------------------------------ vỏ banin-lich-nen
@pytest.mark.parametrize('bat, co_rust, ma_rust, mong, ma', [
    ('', True, 0, 'py:-m trung_tam.lich_nen bao-cao-ngay', 0),
    ('1', False, 0, 'py:-m trung_tam.lich_nen bao-cao-ngay', 0),
    ('1', True, 0, 'rs:lich-nen bao-cao-ngay|PY', 0),
    ('1', True, 1, 'rs:lich-nen bao-cao-ngay|PY', 1),
    ('1', True, 75, 'rs:lich-nen bao-cao-ngay|PY|py:-m trung_tam.lich_nen bao-cao-ngay', 0),
    ('1', True, 'cu', 'rs:lich-nen --help||py:-m trung_tam.lich_nen bao-cao-ngay', 0)])     # bản Rust cũ chưa có lich-nen
def test_vo_banin_lich_nen(tmp_path, bat, co_rust, ma_rust, mong, ma):
    """Vỏ trung_tam/trien_khai/banin-lich-nen (ExecStart của banin-bao-cao-ngay.service…): BANIN_LICH_RUST=1 và có nhị phân biết lệnh →
    bản Rust (biết Python của máy qua BANIN_LICH_PYTHON), giữ mã thoát; 75 → bản Python cùng tham số; mặc định bản Python."""
    ung_vien = [p for p in [shutil.which('bash')] if p and 'system32' not in p.lower()]
    if sys.platform == 'win32' and shutil.which('git'):
        ung_vien += [str(g / d / 'bash.exe') for g in Path(shutil.which('git')).resolve().parents for d in ('bin', 'usr/bin')]
    bash = next((b for b in ung_vien if os.path.isfile(b)), None)
    if not bash:
        pytest.skip('không có bash')
    vo = (GOC / 'trung_tam' / 'trien_khai' / 'banin-lich-nen').read_text(encoding='utf-8')
    ghi_ra, rs, py = tmp_path / 'ra.txt', tmp_path / 'rs.sh', tmp_path / 'py.sh'
    hoi = '' if ma_rust == 'cu' else 'case "$*" in *--help) exit 75;; esac\n'
    rs.write_text(f'#!/bin/sh\n{hoi}printf "rs:%s|%s|" "$*" "$BANIN_LICH_PYTHON" >> "{ghi_ra.as_posix()}"\n'
                  f'exit {1 if ma_rust == "cu" else ma_rust}\n', encoding='utf-8', newline='\n')
    py.write_text(f'#!/bin/sh\nprintf "py:%s|" "$*" >> "{ghi_ra.as_posix()}"\n', encoding='utf-8', newline='\n')
    os.chmod(py, 0o755)
    if co_rust:
        os.chmod(rs, 0o755)
    for cu, moi in (('/opt/banin/rust/hien_tai/banin-may-chu', rs.as_posix() if co_rust else (tmp_path / 'khong-co').as_posix()),
                    ('PY=/opt/banin/venv/bin/python', f'PY={py.as_posix()}')):
        assert cu in vo, cu
        vo = vo.replace(cu, moi)
    tep = tmp_path / 'vo.sh'
    tep.write_text(vo, encoding='utf-8', newline='\n')
    r = subprocess.run([bash, str(tep), 'bao-cao-ngay'], capture_output=True, text=True, env={**os.environ, 'BANIN_LICH_RUST': bat})
    assert r.returncode == ma, r.stderr
    assert ghi_ra.read_text(encoding='utf-8').rstrip('|') == mong.replace('PY', py.as_posix())
