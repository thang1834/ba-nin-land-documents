"""Phần vận hành máy chủ thật (trung_tam/trien_khai/van_hanh.py, cai_van_hanh.sh): chọn bản sao lưu bỏ, tệp kho còn thiếu trên Drive,
nhịp báo (mới / nhắc lại / đã ổn), tuổi bản sao lưu, gói cấu hình không mang bí mật. Phần gọi Drive / PostgreSQL / systemd chỉ chạy
được trên máy chủ — đã thử tay trên máy Oracle (docs/quan-tri-may-chu.md)."""

import importlib.util
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TK = ROOT / 'trung_tam' / 'trien_khai'


def _vh():
    spec = importlib.util.spec_from_file_location('van_hanh_thu', TK / 'van_hanh.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_chon_bo_giu_n_ban_moi_nhat_moi_loai():
    vh = _vh()
    ban = [{'id': f'c{i}', 'name': f'banin-2026-11-{i:02d}_0200.dump', 'properties': {'loai': 'csdl'}} for i in range(1, 6)]
    ban += [{'id': f'h{i}', 'name': f'he_thong-2026-11-{i:02d}_0200.tar.gz', 'properties': {'loai': 'he_thong'}} for i in range(1, 4)]
    bo = {b['id'] for b in vh.chon_bo(ban, 2, giu_gio=0)}
    assert bo == {'c1', 'c2', 'c3', 'h1'}
    assert vh.chon_bo(ban, 30) == []


def test_chon_bo_sao_luu_moi_gio_giu_gan_day_va_moi_ngay_mot_ban():
    vh = _vh()
    ban = [{'id': f'{d}_{h:02d}', 'name': f'banin-2026-11-{d:02d}_{h:02d}05.dump', 'properties': {'loai': 'csdl'}}
           for d in range(1, 6) for h in range(24)]                        # 5 ngày × 24 giờ
    giu = {b['id'] for b in ban} - {b['id'] for b in vh.chon_bo(ban, 3, giu_gio=30)}
    gan_day = {f'5_{h:02d}' for h in range(24)} | {f'4_{h:02d}' for h in range(18, 24)}     # 30 bản mới nhất
    assert giu == gan_day | {'3_23'}                                          # + bản cuối của ngày thứ ba (ngày 5, 4 đã có bản cuối)
    assert vh.GIU_GIO == 48 and vh.TUOI_SAO_LUU_GIO <= 3


def test_tep_thieu_theo_sha_va_bo_tep_drive_lech_noi_dung(tmp_path):
    vh = _vh()
    a, b, c = 'a' * 64, 'b' * 64, 'c' * 64
    for sha in (a, b, c):
        p = tmp_path / sha[:2] / sha[2:4] / sha
        p.parent.mkdir(parents=True)
        p.write_bytes(b'x')
    (tmp_path / 'aa' / 'aa' / f'{a}.tam123').write_bytes(b'dang chep')     # tên tạm của kho tệp — không tính
    tren_dia = vh.tep_kho(tmp_path)
    assert set(tren_dia) == {a, b, c}
    drive = [{'name': a, 'sha256Checksum': a}, {'name': b, 'sha256Checksum': 'f' * 64}, {'name': 'khac'}]
    assert vh.tep_thieu(tren_dia, drive) == [b, c]     # b trên Drive lệch nội dung → tải lại


def test_xet_bao_moi_nhac_lai_va_da_on():
    vh = _vh()
    t0 = datetime(2026, 11, 15, 2, 0, tzinfo=timezone.utc)
    tt, tin = vh.xet_bao({}, {'dia': 'đĩa 90%'}, t0)
    assert tin == [('moi', 'dia', 'đĩa 90%')]
    tt, tin = vh.xet_bao(tt, {'dia': 'đĩa 91%'}, t0 + timedelta(minutes=5))
    assert tin == []                                                    # chưa tới giờ nhắc
    tt, tin = vh.xet_bao(tt, {'dia': 'đĩa 92%'}, t0 + timedelta(hours=vh.NHAC_LAI_GIO))
    assert tin == [('con', 'dia', 'đĩa 92%')]
    tt, tin = vh.xet_bao(tt, {}, t0 + timedelta(hours=7))
    assert tin == [('het', 'dia', 'đĩa 92%')] and tt == {}


def test_danh_gia_sao_luu_theo_tuoi_ban_moi_nhat():
    vh = _vh()
    luc = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
    assert 'chưa có' in vh.danh_gia_sao_luu({}, luc)
    assert vh.danh_gia_sao_luu({'xong': True, 'luc': (luc - timedelta(hours=2)).isoformat()}, luc) is None
    assert '5 giờ' in vh.danh_gia_sao_luu({'xong': True, 'luc': (luc - timedelta(hours=5)).isoformat()}, luc)


def test_goi_he_thong_khong_mang_token_hay_cau_hinh_bao(tmp_path):
    vh = _vh()
    assert not [d for d in vh.GOI_HE_THONG if d in (str(vh.TEP_TOKEN), str(vh.TEP_ENV))]
    (tmp_path / 'a.env').write_text('X=1', encoding='utf-8')
    goi = tmp_path / 'g.tar.gz'
    vh.goi_he_thong(goi, [str(tmp_path / 'a.env'), str(tmp_path / 'khong_co')])
    with tarfile.open(goi) as t:
        assert [m.name.endswith('a.env') for m in t.getmembers()] == [True]


def test_nhan_gio_theo_gio_viet_nam_va_xep_duoc():
    vh = _vh()
    assert vh.nhan_gio(datetime(2026, 11, 15, 19, 5, tzinfo=timezone.utc)) == '2026-11-16_0205'


def test_cai_van_hanh_dat_lich_va_khong_de_cau_hinh():
    sh = (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8')
    for don_vi in ('banin-sao-luu', 'banin-thu-khoi-phuc', 'banin-kiem-tra'):
        assert don_vi in sh and f'{don_vi}.timer' in sh
    assert 'if [ ! -f /etc/banin/van_hanh.env ]' in sh and 'umask 077' in sh
    assert 'sshd -t' in sh.split('systemctl reload ssh')[0]               # kiểm cấu hình ssh trước khi nạp
    assert 'cai_van_hanh.sh' in (TK / 'cap_nhat.sh').read_text(encoding='utf-8')
    for f in ('banin-api.service', 'banin-tho.service'):
        assert 'StartLimitIntervalSec=0' in (TK / f).read_text(encoding='utf-8')


def test_tai_len_song_song_moi_luong_mot_phien_va_dung_khi_lech_sha(tmp_path):
    import threading
    import pytest
    vh = _vh()
    tep = []
    for i in range(12):
        p = tmp_path / f'{i}'
        p.write_bytes(b'x' * (i + 1))
        tep.append((f'{i:064x}', p))
    phien = set()

    class DrGia:
        def __init__(self):
            phien.add(threading.get_ident())

        def tai_len(self, p, meta, **kw):
            return {'id': 'x', 'sha256Checksum': meta['name'] if meta['name'] != f'{7:064x}' or not lech else 'khac'}

    lech = False
    assert vh.tai_len_song_song('tm', tep, so_luong=4, tao_drive=DrGia, in_ra=lambda *_: None) == sum(range(1, 13))
    assert 1 <= len(phien) <= 4
    lech = True
    with pytest.raises(RuntimeError, match='lệch'):
        vh.tai_len_song_song('tm', tep, so_luong=4, tao_drive=DrGia, in_ra=lambda *_: None)


def _bash():
    """Bash thật để chạy đoạn script (Windows: bash của Git — không lấy bash.exe của WSL trong System32). Không có thì bỏ qua."""
    import shutil
    import sys
    import pytest
    ung_vien = [Path(p) for p in [shutil.which('bash')] if p]
    if sys.platform == 'win32':
        ung_vien = [b for b in ung_vien if 'system32' not in str(b).lower()]
        git = shutil.which('git')
        if git:
            ung_vien += [g / d / 'bash.exe' for g in Path(git).resolve().parents for d in ('bin', 'usr/bin')]
    for b in ung_vien:
        if b.is_file():
            return str(b)
    pytest.skip('không có bash')


def test_nhieu_ten_mien_ten_dau_la_ten_chinh(tmp_path):
    """16/11/2026 máy chủ có thêm app.banin.id.vn bên cạnh sslip.io: cai_dat.sh nhận "tên1,tên2" và ghi Caddyfile "tên1, tên2 {";
    cai_van_hanh.sh lấy tên đầu (bỏ dấu phẩy) khi chưa có van_hanh.env, và đưa tên miền thì ghi đè dòng TEN_MIEN của van_hanh.env đã có."""
    import os
    import subprocess
    bash = _bash()

    def chay(ma, *doi, **env):
        r = subprocess.run([bash, '-c', 'set -euo pipefail\n' + ma, 'x', *doi], capture_output=True, text=True, encoding='utf-8',
                           env={**os.environ, **env})
        return r.returncode, r.stdout.strip()

    cai_dat = (TK / 'cai_dat.sh').read_text(encoding='utf-8').splitlines()
    i = next(n for n, d in enumerate(cai_dat) if d.startswith('TEN_MIEN="${1:?'))
    j = next(n for n, d in enumerate(cai_dat) if d.startswith('DIA_CHI_CADDY='))
    tach = '\n'.join(cai_dat[i:j + 1]) + '\necho "$DIA_CHI_CADDY"'
    assert chay(tach, 'app.banin.id.vn,129-221-140-229.sslip.io') == (0, 'app.banin.id.vn, 129-221-140-229.sslip.io')
    assert chay(tach, '203-0-113-7.sslip.io') == (0, '203-0-113-7.sslip.io')
    for sai in ('a.vn, b.io', 'a.vn,,b.io', 'a.vn;rm -rf /', 'https://a.vn'):
        assert chay(tach, sai)[0] == 2, sai
    assert '${DIA_CHI_CADDY} {' in '\n'.join(cai_dat).split('/etc/caddy/Caddyfile <<EOF')[1].split('EOF')[0]

    van_hanh = (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8').splitlines()
    doc = next(d for d in van_hanh if 'TEN_MIEN=$(awk' in d).replace('/etc/caddy/Caddyfile', '"$CADDYFILE"')
    doc = 'TEN_MIEN=\n' + doc + '\necho "$TEN_MIEN"'
    caddy = tmp_path / 'Caddyfile'
    for dong_dau, ten in (('129-221-140-229.sslip.io, app.banin.id.vn {', '129-221-140-229.sslip.io'),
                          ('app.banin.id.vn {', 'app.banin.id.vn')):
        caddy.write_text(f'# chú thích\n\n{dong_dau}\n\treverse_proxy 127.0.0.1:8600\n}}\n', encoding='utf-8', newline='\n')
        assert chay(doc, CADDYFILE=caddy.as_posix()) == (0, ten)

    # khối "elif [ -n "$TEN_MIEN_DUA" ]; then … fi": phần thân (if grep … fi) chạy riêng với van_hanh.env giả
    i = next(n for n, d in enumerate(van_hanh) if d.startswith('elif [ -n "$TEN_MIEN_DUA" ]'))
    j = next(n for n, d in enumerate(van_hanh) if n > i and d == 'fi')
    ghi = 'TEN_MIEN_DUA=app.banin.id.vn\n' + '\n'.join(van_hanh[i + 1:j]).replace('/etc/banin/van_hanh.env', '"$VH_ENV"')
    env_tep = tmp_path / 'van_hanh.env'
    env_tep.write_text('NTFY_TOPIC=abc\nTEN_MIEN=129-221-140-229.sslip.io\nSAO_LUU_GIU=30\n', encoding='utf-8', newline='\n')
    assert chay(ghi, VH_ENV=env_tep.as_posix())[0] == 0
    assert env_tep.read_bytes().decode('utf-8') == 'NTFY_TOPIC=abc\nTEN_MIEN=app.banin.id.vn\nSAO_LUU_GIU=30\n'
    env_tep.write_text('SAO_LUU_GIU=30\n', encoding='utf-8', newline='\n')
    assert chay(ghi, VH_ENV=env_tep.as_posix())[0] == 0
    assert env_tep.read_bytes().decode('utf-8') == 'SAO_LUU_GIU=30\nTEN_MIEN=app.banin.id.vn\n'
