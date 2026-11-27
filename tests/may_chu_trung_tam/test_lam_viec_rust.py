"""Vòng nhận việc bản Rust (`banin-may-chu lam-viec`, rust/crates/may_chu/src/viec_nen/lam_viec.rs) so với bản Python
(`python -m trung_tam.lam_viec`): cùng hàng đợi trên CSDL thử, chạy `--mot-lan` bản Python, dọn bảng + kho tệp, dựng lại, chạy bản Rust —
bảng viec, sự kiện, nhật ký, sổ theo dõi và kho tệp sau khi chạy phải trùng. Thân từng việc bản Rust giao lại bản Python
(`--viec <id> --lan <n>`), nên việc Bước 2 thật chạy scripts/2_gcn_tracker.py như khi bản Python tự nhận.

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> hoặc bản dựng trong CARGO_TARGET_DIR / rust/target (release trước debug)."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import buoc_2 as B2
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam.kho_tep import KhoTep

from .http_that import don_bang, kiem_csdl_thu
from .test_buoc_2 import _ghi_nguon, _thua
from .test_quan_tri_rust import GOC, _nhi_phan

pytestmark = [pytest.mark.chi_python, pytest.mark.nhieu_ket_noi]
GIO = ('han_thue', 'khong_truoc', 'tao_luc', 'bat_dau_luc', 'xong_luc')


@pytest.fixture
def rust():
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    return exe


def _env(url, kho):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('TRUNG_TAM_', 'BANIN_'))}
    env.update(TRUNG_TAM_DB_URL=url, PYTHONUTF8='1', BANIN_VIEC_PYTHON=sys.executable)
    if kho:
        env['TRUNG_TAM_KHO_TEP'] = str(kho)
    return env


def _chay(lenh, args, url, kho):
    goi = [sys.executable, '-X', 'utf8', '-m', 'trung_tam.lam_viec', *args] if lenh == 'py' else [lenh, 'lam-viec', *args]
    return subprocess.run(goi, cwd=GOC, env=_env(url, kho), capture_output=True, timeout=600)


def _dung(phien, kho, tmp_path):
    """Hàng đợi mẫu → {id việc: nhãn}."""
    db = M.DiaBan(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
    nd = M.NguoiDung(email='xep@gmail.com', vai='admin')
    phien.add_all([db, nd])
    phien.flush()
    nguon = tmp_path / 'p1.xlsx'                                # một file cho mọi lượt (openpyxl ghi giờ tạo vào file)
    if not nguon.is_file():
        _ghi_nguon(nguon, {'Đất ở - Có chủ': [_thua('1_2', 'Người Một')], 'NN - Có chủ': [_thua('3_4', 'Người Hai')]})
    sha256, co, _ = KhoTep(kho).nhap(nguon)
    TDB.ghi(phien, db.id, [(B2.duong_nguon('p1'), sha256, co)])
    qua = text("now() - interval '1 hour'")
    viec = {
        'buoc_2_that': M.Viec(dia_ban_id=db.id, loai='buoc_2', tham_so={'dot': 'p1'}, nguoi_tao_id=nd.id),
        'so_nen_khong_phien': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', tham_so={'bang': 'ra_soat.xlsx'}, khoa_trung='so_nen:x'),
        'bao_cao_khong_phien': M.Viec(dia_ban_id=db.id, loai='bao_cao', tham_so={'xuat_ho_so': 'khong', 'so': 1.5}, nguoi_tao_id=nd.id),
        'buoc_2_thieu_tep': M.Viec(dia_ban_id=db.id, loai='buoc_2', tham_so={'dot': 'p2'}),
        'qua_han_3_lan': M.Viec(dia_ban_id=db.id, loai='bao_cao', trang_thai='dang_lam', so_lan_nhan=3, han_thue=qua, bat_dau_luc=qua),
        'qua_han_nhan_lai': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', trang_thai='dang_lam', so_lan_nhan=1, han_thue=qua,
                                   bat_dau_luc=qua, tien_do=40, thong_bao='đang ghi', nhat_ky_truc_tiep={'tong': 1, 'dong': ['dòng cũ']}),
        'hen_gio': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', khong_truoc=text("now() + interval '1 hour'")),
        'nham_may_tho': M.Viec(dia_ban_id=db.id, loai='buoc_2', tham_so={'dot': 'p1', 'may_tho': 999}),
        'nham_may_tho_cua': M.Viec(dia_ban_id=db.id, loai='bao_cao', tham_so={'may_tho_cua': 999999}),
        'loai_khac': M.Viec(dia_ban_id=db.id, loai='ocr', tham_so={}),
        'dang_lam_con_han': M.Viec(dia_ban_id=db.id, loai='buoc_2', trang_thai='dang_lam', so_lan_nhan=1,
                                   han_thue=text("now() + interval '1 hour'")),
    }
    for v in viec.values():                                     # thêm lần lượt: id tăng theo thứ tự trên (thứ tự nhận)
        phien.add(v)
        phien.flush()
    phien.commit()
    return {v.id: k for k, v in viec.items()}, db.id


def _anh(phien, nhan, db_id, kho):
    phien.rollback()
    q = lambda sql: [list(r) for r in phien.execute(text(sql))]      # noqa: E731

    def gon(d):
        d = {k: (v is not None if k in GIO else v) for k, v in d.items()}
        for k in ('id', 'doi_tuong_id'):
            if k in d and str(d[k]).isdigit():
                d[k] = nhan.get(int(d[k]), d[k])
        if d.get('dia_ban_id') == db_id:
            d['dia_ban_id'] = 'db'
        if d.get('nguoi_tao_id') is not None:
            d['nguoi_tao_id'] = 'nd'
        return json.dumps(d, ensure_ascii=False, sort_keys=True)
    cot = ', '.join(c.name for c in M.Viec.__table__.columns)
    return {
        'viec': sorted(gon(dict(zip(cot.split(', '), r))) for r in q(f'SELECT {cot} FROM viec')),
        'su_kien': [gon({'loai': r[0], 'doi_tuong': r[1], 'doi_tuong_id': r[2] if r[1] == 'viec' else 'db', 'dia_ban_id': r[3],
                         'du_lieu': json.loads(gon(r[4])) if r[1] == 'viec' else r[4]})
                    for r in q('SELECT loai, doi_tuong, doi_tuong_id, dia_ban_id, du_lieu FROM su_kien ORDER BY id')],
        'nhat_ky': [gon({'hanh_dong': r[0], 'doi_tuong': r[1], 'sau': r[2], 'dia_ban_id': r[3], 'nguon': r[4]})
                    for r in q('SELECT hanh_dong, doi_tuong, sau, dia_ban_id, nguon FROM nhat_ky ORDER BY id')],
        'theo_doi': sorted(json.dumps(r[0], ensure_ascii=False, sort_keys=True) for r in
                           q("SELECT to_jsonb(t) - 'id' - 'dia_ban_id' - 'tao_luc' - 'sua_luc' FROM theo_doi_thua t")),
        'kho': sorted(p.relative_to(kho).as_posix() for p in kho.rglob('*') if p.is_file()),
    }


def test_lam_viec_rust_trung_python(rust, phien, engine_thu, url_thu, tmp_path):
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        kho = tmp_path / 'kho_tep'
        shutil.rmtree(kho, ignore_errors=True)
        nhan, db_id = _dung(phien, kho, tmp_path)
        r = _chay(lenh, ['--mot-lan'], url_thu, kho)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
        kq.append(_anh(phien, nhan, db_id, kho))
    py, rs = kq
    viec = {json.loads(v)['id']: json.loads(v) for v in py['viec']}
    assert viec['buoc_2_that']['trang_thai'] == 'xong' and viec['qua_han_3_lan']['trang_thai'] == 'loi'
    assert viec['qua_han_nhan_lai']['so_lan_nhan'] == 2 and viec['qua_han_nhan_lai']['trang_thai'] == 'loi'
    assert {viec[k]['trang_thai'] for k in ('hen_gio', 'nham_may_tho', 'nham_may_tho_cua', 'loai_khac')} == {'cho'}
    assert len(py['theo_doi']) == 2 and len(py['su_kien']) > 10
    for k in py:
        assert rs[k] == py[k], k


def test_lam_viec_rust_nhuong(rust, tmp_path):
    """Dạng bản Rust không nhận chắc: thoát 75 trước khi nối CSDL (vỏ chạy bản Python, in đúng câu của nó)."""
    url = 'postgresql+psycopg://khong:co@127.0.0.1:1/khong_thu'
    for args, kho in ((['--nghi', '1e1'], tmp_path), (['-h'], tmp_path), (['--viec', '1', '--lan', '1'], tmp_path), ([], None)):
        r = _chay(rust, args, url, kho)
        assert (r.returncode, r.stdout) == (75, b''), args


def test_python_viec_khong_con_giu_thi_khong_lam(phien, engine_thu, url_thu, tmp_path):
    """`--viec/--lan` của bản Python: lần nhận không khớp (việc đã sang lần khác, đã xong, máy thợ giữ) → không làm, mã 0."""
    phien.rollback()
    don_bang(engine_thu, kiem_csdl_thu(url_thu))
    nhan, db_id = _dung(phien, tmp_path / 'kho_tep', tmp_path)
    truoc = _anh(phien, nhan, db_id, tmp_path / 'kho_tep')
    theo_nhan = {v: k for k, v in nhan.items()}
    for id_, lan in ((theo_nhan['dang_lam_con_han'], 2), (theo_nhan['buoc_2_that'], 0), (theo_nhan['loai_khac'], 0), (10 ** 9, 1)):
        r = _chay('py', ['--viec', str(id_), '--lan', str(lan)], url_thu, tmp_path / 'kho_tep')
        assert r.returncode == 0 and 'không còn giữ' in r.stderr.decode('utf-8'), r.stderr
    assert _anh(phien, nhan, db_id, tmp_path / 'kho_tep') == truoc


@pytest.mark.parametrize('bat, co_rust, ma_rust, mong, ma', [
    ('', True, 0, 'py:-m trung_tam.lam_viec', 0),
    ('1', False, 0, 'py:-m trung_tam.lam_viec', 0),
    ('1', True, 0, 'rs:lam-viec|PY', 0),
    ('1', True, 1, 'rs:lam-viec|PY', 1),
    ('1', True, 75, 'rs:lam-viec|PY|py:-m trung_tam.lam_viec', 0),
    ('1', True, 'cu', 'rs:lam-viec --help||py:-m trung_tam.lam_viec', 0)])      # bản Rust cũ chưa có lam-viec (thoát 1 mọi tham số)
def test_vo_banin_lam_viec(tmp_path, bat, co_rust, ma_rust, mong, ma):
    """Vỏ trung_tam/trien_khai/banin-lam-viec (ExecStart của banin-tho.service): BANIN_VIEC_RUST=1 và có nhị phân → vòng bản Rust (biết
    Python của máy qua BANIN_VIEC_PYTHON), giữ mã thoát; 75 → bản Python; mặc định bản Python."""
    ung_vien = [p for p in [shutil.which('bash')] if p and 'system32' not in p.lower()]
    if sys.platform == 'win32' and shutil.which('git'):
        ung_vien += [str(g / d / 'bash.exe') for g in Path(shutil.which('git')).resolve().parents for d in ('bin', 'usr/bin')]
    bash = next((b for b in ung_vien if os.path.isfile(b)), None)
    if not bash:
        pytest.skip('không có bash')
    vo = (GOC / 'trung_tam' / 'trien_khai' / 'banin-lam-viec').read_text(encoding='utf-8')
    ghi_ra, rs, py = tmp_path / 'ra.txt', tmp_path / 'rs.sh', tmp_path / 'py.sh'
    # vỏ hỏi `lam-viec --help` trước: bản biết lệnh trả 75 (không ghi gì ở đây), bản cũ ('cu') thoát 1 với mọi tham số
    hoi = '' if ma_rust == 'cu' else 'case "$*" in *--help) exit 75;; esac\n'
    rs.write_text(f'#!/bin/sh\n{hoi}printf "rs:%s|%s|" "$*" "$BANIN_VIEC_PYTHON" >> "{ghi_ra.as_posix()}"\n'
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
    r = subprocess.run([bash, str(tep)], capture_output=True, text=True, env={**os.environ, 'BANIN_VIEC_RUST': bat})
    assert r.returncode == ma, r.stderr
    assert ghi_ra.read_text(encoding='utf-8').rstrip('|') == mong.replace('PY', py.as_posix())
