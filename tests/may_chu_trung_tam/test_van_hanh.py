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


def test_sao_luu_khong_bo_ban_nao_tren_drive():
    """BM-13 (người dùng chốt 29/11/2026: "trên drive thì giữ alll"): sao lưu không còn xoay vòng — không có lệnh bỏ vào thùng rác,
    không còn --giu / SAO_LUU_GIU. Lượt sao lưu thật trên Drive giả: test_van_hanh_rust.py (cả hai bản)."""
    vh = _vh()
    nguon = (TK / 'van_hanh.py').read_text(encoding='utf-8')
    assert 'vao_thung_rac' not in nguon and 'SAO_LUU_GIU' not in nguon and not hasattr(vh, 'chon_bo')
    assert 'SAO_LUU_GIU' not in (TK / 'cai_van_hanh.sh').read_text(encoding='utf-8')
    assert vh.BACKUP_AGE_HOURS <= 3


def test_tep_thieu_theo_sha_va_bo_tep_drive_lech_noi_dung(tmp_path):
    vh = _vh()
    a, b, c = 'a' * 64, 'b' * 64, 'c' * 64
    for sha in (a, b, c):
        p = tmp_path / sha[:2] / sha[2:4] / sha
        p.parent.mkdir(parents=True)
        p.write_bytes(b'x')
    (tmp_path / 'aa' / 'aa' / f'{a}.tam123').write_bytes(b'dang chep')     # tên tạm của kho tệp — không tính
    tren_dia = vh.store_file(tmp_path)
    assert set(tren_dia) == {a, b, c}
    # ảnh tạm của việc đọc phiếu <kho>/.viec_tam/<2>/<2>/<sha> (sâu bốn tầng, 02/12/2026): sao lưu / bản sao chỉ lấy <2>/<2>/<sha> ở gốc
    # kho nên không lấy — giữ nguyên bố cục thư mục tạm như vậy (trung_tam/viec_tam.py)
    import trung_tam.viec_tam as VT
    d = 'd' * 64
    VT.path(tmp_path, d).parent.mkdir(parents=True)
    VT.path(tmp_path, d).write_bytes(b'anh phieu')
    assert set(vh.store_file(tmp_path)) == {a, b, c}
    drive = [{'name': a, 'sha256Checksum': a}, {'name': b, 'sha256Checksum': 'f' * 64}, {'name': 'khac'}]
    assert vh.missing_file(tren_dia, drive) == [b, c]     # b trên Drive lệch nội dung → tải lại


def test_xet_bao_moi_nhac_lai_va_da_on():
    vh = _vh()
    t0 = datetime(2026, 11, 15, 2, 0, tzinfo=timezone.utc)
    tt, tin = vh.evaluate_report({}, {'dia': 'đĩa 90%'}, t0)
    assert tin == [('moi', 'dia', 'đĩa 90%')]
    tt, tin = vh.evaluate_report(tt, {'dia': 'đĩa 91%'}, t0 + timedelta(minutes=5))
    assert tin == []                                                    # chưa tới giờ nhắc
    tt, tin = vh.evaluate_report(tt, {'dia': 'đĩa 92%'}, t0 + timedelta(hours=vh.REMIND_AGAIN_HOURS))
    assert tin == [('con', 'dia', 'đĩa 92%')]
    tt, tin = vh.evaluate_report(tt, {}, t0 + timedelta(hours=7))
    assert tin == [('het', 'dia', 'đĩa 92%')] and tt == {}


def test_viec_ton_dem_viec_cho_va_het_thue(monkeypatch):
    """PC-1: kiem-tra đếm việc chờ quá JOB_WAIT_MINUTES phút và việc đang làm quá hạn thuê bằng một câu psql; psql hỏng / trả lạ → None
    (không báo, không làm hỏng cả lượt kiem-tra)."""
    import subprocess
    vh = _vh()
    sql = []

    def psql(cau, csdl=vh.DB):
        sql.append(cau)
        return ra
    monkeypatch.setattr(vh, '_psql', psql)
    for ra, mong in (([['3', '2', '1', 'Máy A']], (3, 2, 1, 'Máy A')), ([['0', '0', '0', '']], (0, 0, 0, '')), ([['x', '1', '0', '']], None),
                     ([], None), ([['1', '2', '0', ''], ['3', '4', '0', '']], None), ([['1', '2']], None), ([['²', '1', '0', '']], None),
                     ([['1', '2', '3', 'a', 'b']], None)):
        assert vh.backlog() == mong, ra
    assert f"interval '{vh.JOB_WAIT_MINUTES} minutes'" in sql[0] and "trang_thai = 'dang_lam' and han_thue < now()" in sql[0]
    assert "coalesce(v.khong_truoc, v.tao_luc)" in sql[0]                # việc hẹn giờ (ghi sổ nền) tính từ giờ hẹn

    def hong(cau, csdl=vh.DB):
        raise subprocess.CalledProcessError(2, 'psql')
    monkeypatch.setattr(vh, '_psql', hong)
    assert vh.backlog() is None


def test_viec_anh_cho_dem_viec_anh_qua_4_gio(monkeypatch):
    """GĐ A đẩy ảnh sang máy thợ: waiting_image_job đếm việc ảnh (viec.LOAI_ANH) chờ quá IMAGE_WAIT_HOURS giờ; trả lạ / psql hỏng → None."""
    import subprocess
    from trung_tam import viec as V
    vh = _vh()
    assert all(f"'{x}'" in vh.SQL_WAITING_IMAGE_JOB for x in V.WORKER_IMAGE_KIND) and "'doc_bia'" not in vh.SQL_WAITING_IMAGE_JOB
    assert f"interval '{vh.IMAGE_WAIT_HOURS} hours'" in vh.SQL_WAITING_IMAGE_JOB
    for ra, mong in (([['3', 'anh']], 3), ([['0', 'anh']], 0), ([['3', 'x']], None), ([['3']], None), ([], None), ([['²', 'anh']], None)):
        monkeypatch.setattr(vh, '_psql', lambda cau, csdl=vh.DB, ra=ra: ra)
        assert vh.waiting_image_job() == mong, ra

    def hong(cau, csdl=vh.DB):
        raise subprocess.CalledProcessError(2, 'psql')
    monkeypatch.setattr(vh, '_psql', hong)
    assert vh.waiting_image_job() is None


def test_sql_viec_ton_tren_csdl_thu(phien):
    """SQL_BACKLOG chạy trên CSDL thử: việc chờ quá 60 phút chỉ tính khi không máy nhận được nào đang làm (việc `dang_lam` còn hạn thuê)
    — (a) máy thợ còn sống mà hàng dài: không báo; (b) việc nhắm máy: tính theo đúng máy đó (hay máy của người được nhắm)."""
    from sqlalchemy import text

    from trung_tam import mo_hinh as M
    vh = _vh()
    nay = datetime.now(timezone.utc)
    db = M.Locality(ma='tinh_t/xa_viec_ton', ten_tinh='T', ten_xa='X')
    a, b = M.User(email='ton-a@gmail.com', vai='admin'), M.User(email='ton-b@gmail.com', vai='admin')
    phien.add_all([db, a, b])
    phien.flush()
    x, y = M.Device(nguoi_dung_id=a.id, ten='Máy thợ X|1', loai='tho'), M.Device(nguoi_dung_id=a.id, ten='Máy thợ Y', loai='tho')
    z = M.Device(nguoi_dung_id=b.id, ten='Máy thợ Z', loai='tho')
    phien.add_all([x, y, z])
    phien.flush()
    cu = nay - timedelta(hours=2)
    viec = lambda **kw: M.Job(**{'dia_ban_id': db.id, 'loai': 'ocr', 'tao_luc': cu, **kw})          # noqa: E731
    phien.add_all([viec(), viec(tham_so={'may_tho': x.id}), viec(tham_so={'may_tho_cua': b.id}),
                   viec(tao_luc=nay - timedelta(minutes=10)), viec(khong_truoc=nay - timedelta(minutes=10)),        # còn mới / hẹn giờ
                   viec(trang_thai='dang_lam', thiet_bi_nhan_id=y.id, han_thue=nay - timedelta(minutes=1))])       # hết hạn thuê
    phien.flush()

    def dem():
        return tuple(phien.execute(text(vh.SQL_BACKLOG)).one())
    assert dem() == (1, 2, 1, f'Máy thợ X 1, thợ của người dùng id {b.id}')
    phien.add(viec(trang_thai='dang_lam', thiet_bi_nhan_id=y.id, han_thue=nay + timedelta(minutes=5)))   # (a) Y đang làm
    phien.flush()
    assert dem() == (0, 2, 1, f'Máy thợ X 1, thợ của người dùng id {b.id}')                       # X, máy của B vẫn không ai làm
    phien.add(viec(trang_thai='dang_lam', thiet_bi_nhan_id=x.id, han_thue=nay + timedelta(minutes=5)))
    phien.flush()
    assert dem() == (0, 1, 1, f'thợ của người dùng id {b.id}')
    phien.add(viec(trang_thai='dang_lam', thiet_bi_nhan_id=z.id, han_thue=nay + timedelta(minutes=5)))
    phien.flush()
    assert dem() == (0, 0, 1, '')


def test_sql_viec_anh_cho_tren_csdl_thu(phien):
    """SQL_WAITING_IMAGE_JOB trên CSDL thử: đếm việc ảnh cho máy thợ chờ quá 4 giờ (việc mới / hẹn giờ chưa tới, doc_bia — việc nền máy chủ —,
    việc khác loại không tính); có máy đang làm một việc ảnh còn hạn thuê thì không báo (hàng dài mà máy thợ vẫn làm)."""
    from sqlalchemy import text

    from trung_tam import mo_hinh as M
    vh = _vh()
    nay = datetime.now(timezone.utc)
    db = M.Locality(ma='tinh_t/xa_viec_anh', ten_tinh='T', ten_xa='X')
    a = M.User(email='anh-a@gmail.com', vai='admin')
    phien.add_all([db, a])
    phien.flush()
    x = M.Device(nguoi_dung_id=a.id, ten='Máy thợ X', loai='tho')
    phien.add(x)
    phien.flush()
    cu = nay - timedelta(hours=5)
    viec = lambda **kw: M.Job(**{'dia_ban_id': db.id, 'loai': 'anh_trang', 'tao_luc': cu, **kw})          # noqa: E731
    phien.add_all([viec(), viec(loai='doc_phieu'), viec(loai='doc_bia'), viec(loai='ocr'), viec(tao_luc=nay - timedelta(hours=1)),
                   viec(khong_truoc=nay - timedelta(hours=1)), viec(trang_thai='dang_lam', thiet_bi_nhan_id=x.id, han_thue=nay - timedelta(minutes=1))])
    phien.flush()

    def dem():
        return tuple(phien.execute(text(vh.SQL_WAITING_IMAGE_JOB)).one())
    assert dem() == (2, 'anh')
    phien.add(viec(trang_thai='dang_lam', thiet_bi_nhan_id=x.id, han_thue=nay + timedelta(minutes=5)))
    phien.flush()
    assert dem() == (0, 'anh')


def test_danh_gia_sao_luu_theo_tuoi_ban_moi_nhat():
    vh = _vh()
    luc = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
    assert 'chưa có' in vh.evaluate_backup({}, luc)
    assert vh.evaluate_backup({'xong': True, 'luc': (luc - timedelta(hours=2)).isoformat()}, luc) is None
    assert '5 giờ' in vh.evaluate_backup({'xong': True, 'luc': (luc - timedelta(hours=5)).isoformat()}, luc)


def test_goi_he_thong_khong_mang_token_hay_cau_hinh_bao(tmp_path):
    vh = _vh()
    assert not [d for d in vh.SYSTEM_PACKAGE if d in (str(vh.TOKEN_FILE), str(vh.ENV_FILE))]
    (tmp_path / 'a.env').write_text('X=1', encoding='utf-8')
    goi = tmp_path / 'g.tar.gz'
    vh.system_package(goi, [str(tmp_path / 'a.env'), str(tmp_path / 'khong_co')])
    with tarfile.open(goi) as t:
        assert [m.name.endswith('a.env') for m in t.getmembers()] == [True]


def test_nhan_gio_theo_gio_viet_nam_va_xep_duoc():
    vh = _vh()
    assert vh.hour_label(datetime(2026, 11, 15, 19, 5, tzinfo=timezone.utc)) == '2026-11-16_0205'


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

        def upload(self, p, meta, **kw):
            return {'id': 'x', 'sha256Checksum': meta['name'] if meta['name'] != f'{7:064x}' or not lech else 'khac'}

    lech = False
    assert vh.upload_parallel('tm', tep, count=4, create_drive=DrGia, in_ra=lambda *_: None) == sum(range(1, 13))
    assert 1 <= len(phien) <= 4
    lech = True
    with pytest.raises(RuntimeError, match='lệch'):
        vh.upload_parallel('tm', tep, count=4, create_drive=DrGia, in_ra=lambda *_: None)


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


# ---------- token Drive (22/11/2026: token hết hạn 7 ngày mà kiem-tra vẫn báo ổn) ----------

def _vh_token(tmp_path, monkeypatch):
    vh = _vh()
    monkeypatch.setattr(vh, 'TOKEN_FILE', tmp_path / 'sao_luu_drive.json')
    monkeypatch.setattr(vh, 'TT_FOLDER', tmp_path / 'tt')
    vh.TOKEN_FILE.write_text('{"refresh_token": "r", "client_id": "c", "client_secret": "s"}', encoding='utf-8')
    return vh


def test_thu_drive_phan_biet_token_bi_tu_choi_va_loi_tam(tmp_path, monkeypatch):
    import requests
    from google.auth.exceptions import RefreshError, TransportError
    from google.auth.transport import requests as gr
    vh = _vh_token(tmp_path, monkeypatch)
    tra = []

    class PhienGia:
        def __init__(self, creds):
            assert creds.refresh_token == 'r'

        def get(self, url, **kw):
            assert url.endswith('/drive/v3/about') and kw['timeout'] <= 10         # kiem-tra có hạn 2 phút
            if isinstance(tra[0], Exception):
                raise tra[0]
            r = requests.Response()
            r.status_code, r._content = tra[0]
            return r

    monkeypatch.setattr(gr, 'AuthorizedSession', PhienGia)
    for kq, loai in (((200, b'{}'), 'on'), ((401, b''), 'token'), ((403, b'insufficientPermissions'), 'token'),
                     ((403, b'userRateLimitExceeded'), 'tam'), ((503, b''), 'tam'),
                     (RefreshError('invalid_grant: Token has been expired or revoked.', {}), 'token'),
                     (RefreshError('internal_failure', retryable=True), 'tam'), (TransportError('x'), 'tam'),
                     (requests.ConnectionError('x'), 'tam'), (requests.Timeout('x'), 'tam')):
        tra[:] = [kq]
        assert vh.try_drive()[0] == loai, kq
    vh.TOKEN_FILE.write_text('{hỏng', encoding='utf-8')
    assert vh.try_drive()[0] == 'token'


def test_kiem_token_drive_nhip_bao_ngay_va_loi_tam_phai_lap(tmp_path, monkeypatch):
    import os
    vh = _vh_token(tmp_path, monkeypatch)
    kq, goi = [('on', '')], []
    monkeypatch.setattr(vh, 'try_drive', lambda: (goi.append(1), kq[0])[1])
    t0 = datetime(2026, 11, 22, 8, 0, tzinfo=timezone.utc)

    def luc(phut):
        return vh.check_drive_token(t0 + timedelta(minutes=phut))

    assert luc(0) is None and luc(5) is None and luc(10) is None and len(goi) == 1      # 5 phút / lần mà chỉ gọi Drive mỗi 15 phút
    kq[0] = ('token', 'invalid_grant')
    cau = luc(15)                                                                        # token bị từ chối: báo ngay
    assert len(goi) == 2 and 'dang_nhap_drive.py' in cau and 'invalid_grant' in cau
    assert luc(20) == cau and len(goi) == 2                                              # giữa hai lượt gọi giữ câu, không báo "đã ổn"
    kq[0] = ('tam', 'ConnectionError')
    assert luc(30) == cau                                                                # mất mạng không xóa câu đang báo
    kq[0] = ('on', '')
    os.utime(vh.TOKEN_FILE, (t0.timestamp(), t0.timestamp()))                             # cấp lại token (file mới) → thử ngay
    assert luc(31) is None and len(goi) == 4
    kq[0] = ('tam', 'ConnectionError')
    assert luc(46) is None and luc(51) is None                                           # lỗi tạm lượt đầu: chưa báo
    assert 'ConnectionError' in luc(61) and 'dang_nhap_drive' not in luc(61)             # lặp lại: báo
    kq[0] = ('on', '')
    assert luc(76) is None
    kq[0] = ('tam', 'x')
    assert luc(91) is None                                                               # đếm lại từ đầu
    vh.TOKEN_FILE.unlink()
    assert luc(200) is None and len(goi) == 8                                            # máy chưa có token: không gọi gì


def test_nhac_token_tu_5_ngay_moi_ngay_mot_lan_va_tat_duoc(tmp_path, monkeypatch):
    import os
    vh = _vh_token(tmp_path, monkeypatch)
    tin, hc, vd = [], [], {}
    monkeypatch.setattr(vh, 'send_ntfy', lambda env, td, nd, **kw: tin.append(td + ' ' + nd))
    monkeypatch.setattr(vh, 'call_healthchecks', lambda env, loi=None: hc.append(loi))
    monkeypatch.setattr(vh, 'check_all', lambda env: dict(vd))
    cap = datetime(2026, 11, 15, 2, 0, tzinfo=timezone.utc)
    os.utime(vh.TOKEN_FILE, (cap.timestamp(), cap.timestamp()))

    def chay(ngay, gio=0, **env):
        monkeypatch.setattr(vh, 'now', lambda: cap + timedelta(days=ngay, hours=gio))
        n = len(tin)
        vh.validate_all(env)
        return tin[n:]

    assert chay(4, 23) == []
    t = chay(5)
    assert len(t) == 1 and 'đã cấp 5 ngày' in t[0] and 'dang_nhap_drive.py' in t[0] and 'NHAC_TOKEN_DRIVE=0' in t[0]
    assert chay(5, 12) == [] and len(chay(6, 1)) == 1                                    # mỗi ngày một lần
    assert chay(8, NHAC_TOKEN_DRIVE='0') == []                                           # app đã In production: tắt
    assert hc == [None] * len(hc)                                                        # nhắc không phải vấn đề
    vd['token_drive'] = 'máy chủ hết quyền vào Google Drive'
    assert [x for x in chay(9) if 'sắp hết hạn' in x] == [] and len(tin) == 3            # đã hết hạn: chỉ báo vấn đề


def test_dang_nhap_drive_ghi_token_dung_quyen_cai_van_hanh(tmp_path):
    """Token ghi root:banin 640 như cai_van_hanh.sh — umask 077 để lại root 600 thì dịch vụ banin không đọc được."""
    import os
    import subprocess
    from trung_tam.trien_khai import dang_nhap_drive as dn
    assert "'" not in dn.WRITE_COMMAND                                                        # nằm trong sudo sh -c '…'
    bash, dich = _bash(), tmp_path / 't.json'
    gia = 'getent() { [ "$CO_NHOM" = 1 ]; }; chown() { echo "chown $1"; }; chmod() { echo "chmod $1"; }\n'
    for co, ra in (('1', 'chown root:banin\nchmod 640\n'), ('0', '')):
        r = subprocess.run([bash, '-c', gia + dn.WRITE_COMMAND.replace(dn.TOKEN_DESTINATION, dich.as_posix())], input=b'{"x": 1}', capture_output=True,
                           env={**os.environ, 'CO_NHOM': co})
        assert (r.returncode, r.stdout.decode()) == (0, ra), r.stderr
        assert dich.read_bytes() == b'{"x": 1}' and not (tmp_path / 't.json.tmp').exists()
        dich.unlink()


def test_dang_nhap_drive_token_kho_het_han_dung_truoc_khi_mo_trinh_duyet(monkeypatch):
    import pytest
    from google.auth.exceptions import RefreshError
    from trung_tam.trien_khai import dang_nhap_drive as dn
    from kho import xac_thuc

    class KhoGia:
        token = 'k'

        def refresh(self, _req):
            raise RefreshError('invalid_grant', {})

    monkeypatch.setattr(xac_thuc, 'read_token', lambda: KhoGia())
    import google_auth_oauthlib.flow as gf
    monkeypatch.setattr(gf.InstalledAppFlow, 'from_client_secrets_file', lambda *a: pytest.fail('không được mở trình duyệt'))
    with pytest.raises(SystemExit, match='kho_dang_nhap.py --kho.*--tai-khoan-khac'):
        dn.main(['u@may', '--khoa', 'k', '--client', 'c.json'])


def test_dem_dong_tu_choi_ten_bang_la(monkeypatch):
    r"""Rà soát bảo mật 28/11/2026: chỉ tên bảng / tên CSDL chữ ASCII, số, _ mới ghép vào câu SQL — tên lạ (', ", \', |, dấu cách, chữ có
    dấu…) thì dừng trước khi gọi psql lần nữa (nhân đôi dấu nháy không an toàn khi standard_conforming_strings=off)."""
    import pytest
    vh = _vh()
    cau = []

    def psql(sql, csdl=vh.DB):
        cau.append(sql)
        if 'from pg_tables' in sql:
            return [t.split('|') for t in bang]
        return [f'{t}|{i}'.split('|') for i, t in enumerate(bang)]
    monkeypatch.setattr(vh, '_psql', psql)
    bang = ['alembic_version', 'HoSo', '_x1']
    assert vh.count_rows('banin') == {t: i for i, t in enumerate(bang)}
    assert cau[1] == ("select 'alembic_version', count(*) from public.\"alembic_version\" union all select 'HoSo', count(*) from "
                      "public.\"HoSo\" union all select '_x1', count(*) from public.\"_x1\"")
    for la in ["a'b", 'x"y', r"a\'; drop table ho_so; --", 'c|d', 'có dấu', '1a', 'a b']:
        cau.clear()
        bang = ['ho_so', la]
        with pytest.raises(SystemExit, match=r"^Bảng tên lạ .* — không ghép vào câu SQL \(chỉ nhận chữ ASCII, số, _\)$"):
            vh.count_rows('banin')
        assert len(cau) == 1                                      # chỉ câu hỏi pg_tables, không câu đếm nào
    cau.clear()
    with pytest.raises(SystemExit, match='^CSDL tên lạ'):
        vh.has_db(r"x\' or 1=1 --")
    assert cau == []


def test_ten_sql_neo_ca_chuoi_chi_ascii_va_moi_bang_that_deu_qua():
    """Kiểm chéo #777. (1) Khớp CẢ chuỗi: xuống dòng / khoảng trắng ở đầu hay cuối không lọt (`$` của re khớp trước \\n cuối — ở đây
    là fullmatch). (2) Chỉ ASCII: chữ số / chữ cái Unicode mà str.isalnum, \\w, [a-z] kèm IGNORECASE nhận (số Ả Rập – Ấn, chữ rộng, ſ, K
    Kelvin) đều bị từ chối. (3) Mọi bảng thật (mo_hinh + alembic_version) và hai tên CSDL của lệnh đều qua — bảng mới đặt tên lạ thì
    hỏng ở đây chứ không phải ở lượt thử khôi phục Chủ nhật trên máy chủ. (4) Câu báo in tên bằng ascii()."""
    import pytest

    from trung_tam import mo_hinh as M
    vh = _vh()
    # ٣ (số Ả Rập – Ấn), １ và ａ (chữ rộng), ſ, K Kelvin, ó, dấu cách không ngắt, ký tự không bề rộng
    la = [f'a{chr(m)}' for m in (0x663, 0xff11, 0xff41, 0x17f, 0x212a, 0xf3, 0xa0, 0x200b)]
    for ten in ['ho_so\n', '\nho_so', 'ho_so\r\n', 'ho_so ', ' ho_so', 'ho_so\x00', 'ho\x0bso', *la, '', '9', 'a-b', 'a.b', 'a;b', 'a$b', 'public.ho_so',
                '"ho_so"', 'a/*b*/']:
        with pytest.raises(SystemExit) as e:
            vh._sql_name(ten, 'Bảng')
        assert str(e.value) == f'Bảng tên lạ {ascii(ten)} — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)'
        assert str(e.value)[len('Bảng tên lạ '):-len(' — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)')].isascii()
    bang = sorted(M.Base.metadata.tables) + ['alembic_version']
    assert len(bang) > 40 and 'ho_so' in bang
    for ten in [*bang, vh.DB, vh.TEST_DB, 'A', '_', '_9', 'Zz_09']:
        assert vh._sql_name(ten, 'Bảng') == ten


def test_tai_kho_tep_ten_sha_khop_ca_chuoi(monkeypatch, tmp_path):
    """Kiểm chéo #777: tên tệp kho trên Drive thành đường dẫn trên đĩa chỉ khi là đúng 64 chữ số hex — MAU_SHA có `$` mà dùng .match thì
    tên "<sha256>" + xuống dòng lọt (`$` khớp trước xuống dòng cuối chuỗi; bản Rust la_sha không nhận): nay fullmatch."""
    vh = _vh()
    sha = 'ab' * 32
    tai = []

    class Dr:
        def download(self, id_, destination, expected_sha256=None):
            tai.append((id_, Path(destination).name, expected_sha256))
    monkeypatch.setattr(vh, 'folders', lambda dr, create=True: (None, None, 'kho'))
    monkeypatch.setattr(vh, 'empty_copy', lambda dr, tm: [{'id': 'a', 'name': sha}, {'id': 'b', 'name': sha[:-2] + 'cd' + chr(10)},
                                                        {'id': 'c', 'name': 'AB' * 32}, {'id': 'd', 'name': sha + '0'}])
    monkeypatch.setattr(vh, 'drive', Dr)
    assert vh.download_file_store(Dr(), tmp_path) == (1, 4) and tai == [('a', sha, sha)]



# --- số đo từ PostgreSQL (PC-1: cửa ghi so_do_tuyen / so_do_meta; tệp cũ chỉ còn là đường lui) ---

def _psql_so_do(monkeypatch, vh, hang):
    """Giả _psql: trả meta + các dòng so_do_tuyen cho câu SELECT tương ứng."""
    def gia(sql, csdl=None):
        if 'so_do_meta' in sql:
            return [hang['meta']]
        return hang['dong']
    monkeypatch.setattr(vh, '_psql', gia)


def test_doc_so_do_tu_postgresql(monkeypatch):
    vh = _vh()
    _psql_so_do(monkeypatch, vh, {'meta': ['123', '1765123456.5', '2'],
                                  'dong': [['GET /api/v1/toi', '10', '1', '0', '250.5', '80.0'],
                                           ['GET /api/v1/quan-tri/so-do', '3', '0', '1', '30.0', '12.5']]})
    assert vh.read_metrics() == {'pid': 123, 'tu_luc': 1765123456.5, 'tu_choi': 2,
                              'tuyen': {'GET /api/v1/toi': [10, 1, 0, 250.5, 80.0],
                                        'GET /api/v1/quan-tri/so-do': [3, 0, 1, 30.0, 12.5]}}


def test_doc_so_do_ve_tep_khi_postgresql_hong(monkeypatch, tmp_path):
    vh = _vh()
    monkeypatch.setattr(vh, '_psql', lambda sql, csdl=None: (_ for _ in ()).throw(RuntimeError('CSDL chưa lên')))
    tep = tmp_path / 'so_do.json'
    tep.write_text('{"pid": 7, "tu_luc": 100.0, "tu_choi": 0, "tuyen": {"GET /a": [1, 0, 0, 5.0, 5.0]}}', encoding='utf-8')
    monkeypatch.setattr(vh, 'METRICS_FILE', tep)
    assert vh.read_metrics() == {'pid': 7, 'tu_luc': 100.0, 'tu_choi': 0, 'tuyen': {'GET /a': [1, 0, 0, 5.0, 5.0]}}


def test_doc_so_do_hang_sai_dang_ve_tep(monkeypatch, tmp_path):
    vh = _vh()
    _psql_so_do(monkeypatch, vh, {'meta': ['123', '1765123456.5', '2'], 'dong': [['GET /a', 'khong-phai-so', '0', '0', '1.0', '1.0']]})
    tep = tmp_path / 'so_do.json'
    tep.write_text('{"pid": 7, "tu_luc": 100.0, "tu_choi": 0, "tuyen": {}}', encoding='utf-8')
    monkeypatch.setattr(vh, 'METRICS_FILE', tep)
    assert vh.read_metrics() == {'pid': 7, 'tu_luc': 100.0, 'tu_choi': 0, 'tuyen': {}}


def test_so_do_kiem_tu_postgresql(monkeypatch, tmp_path):
    vh = _vh()
    monkeypatch.setattr(vh, 'TT_FOLDER', tmp_path)
    hang = {'meta': ['123', '1765123456.5', '0'],
            'dong': [['GET /api/v1/toi', '10', '0', '0', '250.0', '80.0']]}
    _psql_so_do(monkeypatch, vh, hang)
    luc = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
    assert vh.metrics_check({'SO_DO_5XX': '1', 'SO_DO_TU_CHOI': '1'}, luc) == {}     # lần đầu: chỉ ghi mốc
    hang['dong'] = [['GET /api/v1/toi', '12', '2', '0', '300.0', '90.0']]
    vd = vh.metrics_check({'SO_DO_5XX': '1', 'SO_DO_TU_CHOI': '1'}, luc)
    assert 'so_do_5xx' in vd and '2 yêu cầu lỗi 5xx' in vd['so_do_5xx']
    tt = vh.read_metrics_status()
    assert tt['cong']['GET /api/v1/toi'] == [2, 2, 0, 50.0, 90.0]


def test_lay_dau_kia_tra_dong_khong_phai_http():
    """#1023: cổng bị tiến trình khác chiếm, đầu kia nhận kết nối rồi trả dòng không phải HTTP
    (BadStatusLine — kế thừa HTTPException, không phải OSError) → _get coi như không trả lời
    (None, {}) như bản Rust, để wait_health hỏi lại rồi open_gate tắt lại banin-cua thay vì sập."""
    import socket
    import threading

    vh = _vh()
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        s.listen(1)
        cong = s.getsockname()[1]

        def tra_rac():
            c, _ = s.accept()
            c.recv(4096)
            c.sendall(b'GET /api/v1/suc-khoe HTTP/1.1\r\n\r\n')
            c.close()

        t = threading.Thread(target=tra_rac, daemon=True)
        t.start()
        assert vh._get(f'http://127.0.0.1:{cong}/api/v1/suc-khoe') == (None, {})
        t.join(timeout=5)
