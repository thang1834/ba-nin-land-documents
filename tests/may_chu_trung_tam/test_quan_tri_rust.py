"""Lệnh quản trị bản Rust (`banin-may-chu quan-tri …`, rust/crates/may_chu/src/viec_nen/quan_tri.rs) so với bản Python
(`python -m trung_tam.quan_tri`): cùng dữ liệu trên CSDL thử, mỗi ca chạy bản Python, dọn bảng, dựng lại, chạy bản Rust — mã thoát, dòng in
(stdout, stderr) và CSDL sau khi chạy (người dùng, quyền, thiết bị, nhật ký) phải trùng. Dòng lệnh bản Rust không làm thì nó thoát 75 và
không ghi gì (vỏ trung_tam/trien_khai/banin-quan-tri chạy bản Python).

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> hoặc bản dựng trong CARGO_TARGET_DIR / rust/target (release trước debug)."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .http_that import don_bang, kiem_csdl_thu

GOC = Path(__file__).resolve().parents[2]
TEN = 'banin-may-chu' + ('.exe' if os.name == 'nt' else '')

pytestmark = [pytest.mark.chi_python, pytest.mark.nhieu_ket_noi]


def _nhi_phan():
    ung = [os.environ.get('BANIN_MAY_CHU_RUST')]
    for goc in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target'):
        ung += [Path(goc) / k / TEN for k in ('release', 'debug')] if goc else []
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture
def rust():
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    return exe


def _chay(lenh, args, url):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('TRUNG_TAM_', 'BANIN_')) and k != 'TZ'}
    env.update(TRUNG_TAM_DB_URL=url, PYTHONUTF8='1')
    goi = [sys.executable, '-X', 'utf8', '-m', 'trung_tam.quan_tri', *args] if lenh == 'py' else [lenh, 'quan-tri', *args]
    r = subprocess.run(goi, cwd=GOC, env=env, capture_output=True, timeout=120)
    # print của Python trên Windows ra CRLF (Linux LF, như bản Rust)
    return r.returncode, *(x.decode('utf-8').replace('\r\n', '\n') for x in (r.stdout, r.stderr))


def _dung(phien):
    """Dữ liệu mẫu → {tên: id} để thay vào dòng lệnh."""
    db = M.Locality(ma='bac_ninh/cam_ly', ten_tinh='Bắc Ninh', ten_xa='Cẩm Lý')
    phien.add(db)
    nd = {e: M.User(email=e, ho_ten=h, vai=v, khoa=k) for e, h, v, k in (
        ('admin@gmail.com', 'Quản trị', 'admin', False), ('nv@gmail.com', 'Nguyễn Văn A', 'nhan_vien', False),
        ('nv2@gmail.com', '', 'nhan_vien', False), ('khoa@gmail.com', 'Người khóa', 'nhan_vien', True),
        ('admin_khoa@gmail.com', '', 'admin', True))}
    phien.add_all(nd.values())
    phien.flush()
    phien.add(M.LocalityPermission(nguoi_dung_id=nd['nv2@gmail.com'].id, dia_ban_id=db.id, vai='xem'))
    tb = [M.Device(nguoi_dung_id=nd[e].id, ten=t, loai=l, ban_app=b, dung_cuoi_luc=text(f"'{d}'::timestamptz"),
                    thu_hoi_luc=text(f"'{th}'::timestamptz") if th else None) for e, t, l, b, d, th in (
        ('nv@gmail.com', 'Máy\tvăn phòng', 'windows', 61, '2026-11-20 08:05:59+07', None),
        ('nv@gmail.com', 'Điện thoại', 'android', None, '2026-11-01 23:59:00+07', '2026-11-02 00:30:00+07'),
        ('nv2@gmail.com', 'Máy nhà', 'web', 0, '2026-01-01 00:00:00+00', None),
        ('admin@gmail.com', 'Máy thợ', 'tho', 7, '2026-11-24 17:00:00+00', None))]
    phien.add_all(tb)
    phien.commit()
    return {'TB_MOI': str(tb[0].id), 'TB_DA_THU': str(tb[1].id), **{f'TB{i}': str(x.id) for i, x in enumerate(tb)}}


def _anh(phien):
    """CSDL sau khi chạy, bỏ id tự tăng (hai lượt cấp id khác nhau) — khóa ngoại / doi_tuong_id đổi ra email, mã địa bàn, tên máy."""
    phien.rollback()
    q = lambda sql: [list(r) for r in phien.execute(text(sql))]      # noqa: E731
    email = dict(q('SELECT id, email FROM nguoi_dung'))
    ten_tb = dict(q('SELECT id, ten FROM thiet_bi'))
    ma_db = dict(q('SELECT id, ma FROM dia_ban'))

    def doi(doi_tuong, x):
        if x is None:
            return None
        if doi_tuong == 'nguoi_dung':
            return email.get(int(x), x)
        if doi_tuong == 'thiet_bi':
            return ten_tb.get(int(x), x)
        if doi_tuong == 'quyen_dia_ban':
            a, b = x.split(':', 1)
            return f'{email.get(int(a), a)}:{b}'
        return x

    def json_(v):
        if isinstance(v, dict) and 'nguoi_dung_id' in v:
            v = {**v, 'nguoi_dung_id': email.get(v['nguoi_dung_id'])}
        return json.dumps(v, ensure_ascii=False, sort_keys=True)
    nhat_ky = [[r[0], r[1], doi(r[1], r[2]), json_(r[3]), r[4], json_(r[5]), r[6], ma_db.get(r[7]), *r[8:]]
               for r in q("""SELECT hanh_dong, doi_tuong, doi_tuong_id, truoc, jsonb_typeof(truoc), sau, jsonb_typeof(sau), dia_ban_id,
                                    nguoi_dung_id, thiet_bi_id, email, nguon,
                                    regexp_replace(luot, '^x[0-9]+$', 'x<mã giao dịch>') AS luot, ma, luc >= now() - interval '1 day'
                               FROM nhat_ky ORDER BY id""")]
    return {
        'nguoi': q('SELECT email, ho_ten, vai, khoa, phien_ban, sua_luc = tao_luc FROM nguoi_dung ORDER BY email'),
        'quyen': sorted([email[a], ma_db[b], v, t] for a, b, v, t in q("SELECT nguoi_dung_id, dia_ban_id, vai, tao_luc >= now() - interval "
                                                              "'1 day' FROM quyen_dia_ban")),   # ORDER BY không có: vị trí vật lý khác nhau giữa hai lượt (quyen_cap_moi, Kiểm #730)
        'thiet_bi': sorted([email[a], t, h, m] for a, t, h, m in q("SELECT nguoi_dung_id, ten, thu_hoi_luc IS NOT NULL, thu_hoi_luc >= "
                                                                  "now() - interval '5 minutes' FROM thiet_bi")),
        'nhat_ky': nhat_ky,
    }


def _hai_ban(rust, phien, engine_thu, url_thu, args):
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        ids = _dung(phien)
        a = [ids.get(x, x) for x in args]
        ma, ra, loi = _chay(lenh, a, url_thu)
        for nhan, id_ in ids.items():                   # số thiết bị in ra: mỗi lượt dựng lại thì id mới
            if re.fullmatch(r'TB\d', nhan):
                ra = re.sub(rf'\b{id_}\b', nhan, ra)
        kq.append((ma, ra, loi, _anh(phien)))
    return kq


CA = {
    'them_moi': ['them-nguoi', '--email', ' Moi@Gmail.COM ', '--ho-ten', '  Trần Thị B '],
    'them_moi_mac_dinh': ['them-nguoi', '--email', 'moi2@gmail.com'],
    'them_moi_admin': ['them-nguoi', '--vai', 'admin', '--email=moi3@gmail.com', '--ho-ten='],
    'them_da_co_giu_ten': ['them-nguoi', '--email', 'NV@gmail.com', '--ho-ten', '   '],
    'them_da_co_doi_ten_vai': ['them-nguoi', '--email', 'nv@gmail.com', '--ho-ten', 'Tên mới', '--vai', 'admin'],
    'them_mo_khoa': ['them-nguoi', '--email', 'khoa@gmail.com'],
    'them_email_trong': ['them-nguoi', '--email', ''],
    'quyen_cap_moi': ['quyen', '--email', 'nv@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'sua'],
    'quyen_doi': ['quyen', '--email', 'nv2@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'sua'],
    'quyen_nhu_cu': ['quyen', '--vai', 'xem', '--dia-ban', 'bac_ninh/cam_ly', '--email', ' NV2@gmail.com'],
    'quyen_bo': ['quyen', '--email', 'nv2@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'bo'],
    'quyen_bo_khong_co': ['quyen', '--email', 'nv@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'bo'],
    'quyen_admin': ['quyen', '--email', 'admin@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'xem'],
    'quyen_khong_nguoi': ['quyen', '--email', ' Khong@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'sua'],
    'quyen_khong_dia_ban': ['quyen', '--email', 'nv@gmail.com', '--dia-ban', 'bac_ninh/khong', '--vai', 'sua'],
    'khoa': ['khoa-nguoi', '--email', 'nv@gmail.com'],
    'khoa_da_khoa': ['khoa-nguoi', '--email', 'KHOA@gmail.com'],
    'khoa_admin_cuoi': ['khoa-nguoi', '--email', 'admin@gmail.com'],
    'khoa_admin_da_khoa': ['khoa-nguoi', '--email', 'admin_khoa@gmail.com'],
    'khoa_khong_nguoi': ['khoa-nguoi', '--email', 'khong@gmail.com'],
    'thiet_bi': ['thiet-bi'],
    'thiet_bi_ca': ['thiet-bi', '--ca-da-thu-hoi'],
    'thiet_bi_nguoi': ['thiet-bi', '--ca-da-thu-hoi', '--email', ' NV@Gmail.com'],
    'thiet_bi_email_trong': ['thiet-bi', '--email', ''],
    'thiet_bi_email_trang': ['thiet-bi', '--email=  '],
    'thu_hoi': ['thu-hoi-thiet-bi', 'TB_MOI'],
    'thu_hoi_da_thu': ['thu-hoi-thiet-bi', 'TB_DA_THU'],
    'thu_hoi_khong_co': ['thu-hoi-thiet-bi', '0099999999'],
}


@pytest.mark.parametrize('ca', list(CA))
def test_quan_tri_rust_trung_python(rust, phien, engine_thu, url_thu, ca):
    (ma, ra, loi, csdl), (ma_rs, ra_rs, loi_rs, csdl_rs) = _hai_ban(rust, phien, engine_thu, url_thu, CA[ca])
    assert ma in (0, 1) and 'Traceback' not in loi, loi
    assert (ma_rs, ra_rs, loi_rs) == (ma, ra, loi)
    for k in csdl:
        assert csdl_rs[k] == csdl[k], k


def test_quan_tri_rust_khoa_admin_khi_con_admin_khac(rust, phien, engine_thu, url_thu):
    """Còn admin khác đang mở thì khóa được admin."""
    them = CA['them_moi_admin']
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        _dung(phien)
        assert _chay(lenh, them, url_thu)[0] == 0
        kq = _chay(lenh, ['khoa-nguoi', '--email', 'admin@gmail.com'], url_thu)
        if lenh == 'py':
            py = (kq, _anh(phien))
    assert (kq, _anh(phien)) == py and kq[0] == 0


@pytest.mark.parametrize('args', [[], ['-h'], ['--help'], ['them-nguoi'], ['them-nguoi', '-h'], ['them-nguoi', '--em', 'a@b'],
                                  ['them-nguoi', '--email', 'a@b', '--email', 'c@d'], ['them-nguoi', '--email', '-x'],
                                  ['them-nguoi', '--email', 'Đ@gmail.com'], ['them-nguoi', '--email', 'a@b', '--vai', 'chu'],
                                  ['them-nguoi', '--email', 'a@b', 'thua'], ['quyen', '--email', 'nv@gmail.com', '--dia-ban', 'x/y'],
                                  ['quyen', '--email', 'nv@gmail.com', '--dia-ban', 'x/y', '--vai', 'admin'],
                                  ['thiet-bi', '--ca-da-thu-hoi=1'], ['thu-hoi-thiet-bi'], ['thu-hoi-thiet-bi', '+5'],
                                  ['thu-hoi-thiet-bi', ' 5'], ['thu-hoi-thiet-bi', '-5'], ['thu-hoi-thiet-bi', '99999999999999999999'],
                                  ['thu-hoi-thiet-bi', '1', '2'], ['nhap-dia-ban', 'bac_ninh/cam_ly'], ['nhap-ho-so', 'a/b', 'p'],
                                  ['xoa-nguoi', '--email', 'a@b']])
def test_quan_tri_rust_nhuong_khong_ghi(rust, phien, engine_thu, url_thu, args):
    """Dạng bản Rust không làm: thoát 75, không in, không ghi gì."""
    phien.rollback()
    don_bang(engine_thu, kiem_csdl_thu(url_thu))
    _dung(phien)
    truoc = _anh(phien)
    assert _chay(rust, args, url_thu) == (75, '', '')
    assert _anh(phien) == truoc


def test_quan_tri_rust_khong_toi_csdl_nhuong(rust):
    """Không nối được CSDL: nhường (bản Python báo lỗi của nó)."""
    assert _chay(rust, ['thiet-bi'], 'postgresql+psycopg://khong:co@127.0.0.1:1/khong_thu')[0] == 75


@pytest.mark.parametrize('rust_env, co_rust, ma_rust, mong, ma', [
    (None, True, 0, 'py:thiet-bi', 0),                              # chưa có rust.env (máy chưa bật phần Rust nào): bản Python
    ('BANIN_LOI_RUST=so\n', True, 0, 'py:thiet-bi', 0),             # công tắc chưa bật
    ('BANIN_QUAN_TRI_RUST=1\nBANIN_LOI_RUST=so\n', False, 0, 'py:thiet-bi', 0),      # bật mà bản Rust hiện tại thiếu nhị phân
    ('BANIN_QUAN_TRI_RUST=1\nBANIN_LOI_RUST=so\n', True, 0, 'rs:quan-tri thiet-bi', 0),
    ('BANIN_QUAN_TRI_RUST=1\n', True, 1, 'rs:quan-tri thiet-bi', 1),
    ('BANIN_QUAN_TRI_RUST=1\n', True, 75, 'rs:quan-tri thiet-bi|py:thiet-bi', 0),
    ('BANIN_QUAN_TRI_RUST=1\n', True, 'cu', 'rs:quan-tri --help|py:thiet-bi', 0)])     # bản Rust cũ chưa có quan-tri: bản Python
def test_vo_banin_quan_tri(tmp_path, rust_env, co_rust, ma_rust, mong, ma):
    """Vỏ trung_tam/trien_khai/banin-quan-tri (= /usr/local/bin/banin-quan-tri): BANIN_QUAN_TRI_RUST=1 trong rust.env và có nhị phân thì
    chạy `banin-may-chu quan-tri …`, giữ mã thoát; 75 → bản Python cùng tham số. Bản Python không nhận các công tắc khác của rust.env."""
    ung_vien = [p for p in [shutil.which('bash')] if p and 'system32' not in p.lower()]
    if sys.platform == 'win32' and shutil.which('git'):
        ung_vien += [str(g / d / 'bash.exe') for g in Path(shutil.which('git')).resolve().parents for d in ('bin', 'usr/bin')]
    bash = next((b for b in ung_vien if os.path.isfile(b)), None)
    if not bash:
        pytest.skip('không có bash')
    vo = (GOC / 'trung_tam' / 'trien_khai' / 'banin-quan-tri').read_text(encoding='utf-8')
    ghi_ra, rs, py = tmp_path / 'ra.txt', tmp_path / 'rs.sh', tmp_path / 'py.sh'
    # vỏ hỏi `quan-tri --help` trước: bản biết lệnh trả 75 (không ghi gì ở đây), bản cũ ('cu') thoát 1 với mọi tham số
    hoi = '' if ma_rust == 'cu' else 'case "$*" in *--help) exit 75;; esac\n'
    rs.write_text(f'#!/bin/sh\n{hoi}printf "rs:%s|" "$*" >> "{ghi_ra.as_posix()}"\nexit {1 if ma_rust == "cu" else ma_rust}\n',
                  encoding='utf-8', newline='\n')
    py.write_text(f'#!/bin/sh\nprintf "py:%s%s|" "$*" "$BANIN_LOI_RUST" >> "{ghi_ra.as_posix()}"\n', encoding='utf-8', newline='\n')
    if co_rust:
        os.chmod(rs, 0o755)
    (tmp_path / 'trung_tam.env').write_text('TRUNG_TAM_DB_URL=postgresql+psycopg:///banin\n', encoding='utf-8', newline='\n')
    if rust_env is not None:
        (tmp_path / 'rust.env').write_text(rust_env, encoding='utf-8', newline='\n')
    for cu, moi in (('/etc/banin/trung_tam.env', (tmp_path / 'trung_tam.env').as_posix()),
                    ('/etc/banin/rust.env', (tmp_path / 'rust.env').as_posix()), ('cd /opt/banin/app', f'cd "{tmp_path.as_posix()}"'),
                    ('/opt/banin/rust/hien_tai/banin-may-chu', rs.as_posix() if co_rust else (tmp_path / 'khong-co').as_posix()),
                    ('runuser -u banin -- env HOME=/var/lib/banin ', ''),
                    ('runuser -u banin -- env PYTHONUTF8=1 HOME=/var/lib/banin /opt/banin/venv/bin/python -m trung_tam.quan_tri',
                     f'sh {py.as_posix()}')):
        assert cu in vo, cu
        vo = vo.replace(cu, moi)
    tep = tmp_path / 'vo.sh'
    tep.write_text(vo, encoding='utf-8', newline='\n')
    r = subprocess.run([bash, str(tep), 'thiet-bi'], capture_output=True, text=True)
    assert r.returncode == ma, r.stderr
    assert ghi_ra.read_text(encoding='utf-8').rstrip('|') == mong
