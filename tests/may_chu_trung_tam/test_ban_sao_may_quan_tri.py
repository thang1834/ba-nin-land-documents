"""KT-7 — kho tệp không phụ thuộc một token: bản sao thứ hai trên máy quản trị (trung_tam/trien_khai/keo_ban_sao.py + `banin-van-hanh
ban-sao` của van_hanh.py), khôi phục từ thư mục bản sao (`khoi-phuc --nguon`), bản dump mới nhất của CSDL trống, dọn bộ đệm chờ máy quản
trị kéo, câu báo khi Drive không tải được. Máy chủ giả = các hàm `ban-sao` của van_hanh.py chạy trên thư mục tạm, nối thẳng với lệnh kéo
(không ssh, không mạng, không Google)."""

import hashlib
import importlib.util
import io
import json
import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TK = ROOT / 'trung_tam' / 'trien_khai'


def _nap(ten, tep):
    spec = importlib.util.spec_from_file_location(ten, tep)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def vh(tmp_path):
    m = _nap('van_hanh_ban_sao', TK / 'van_hanh.py')
    m.TT_FOLDER = tmp_path / 'tt'
    m.TT_FOLDER.mkdir()
    m.KEY_FILE = tmp_path / 'sao_luu_khoa'
    m.create_key(m.KEY_FILE)
    return m


def _giai_ma(vh, p, tmp_path):
    ra = tmp_path / 'giai_ma.dump'
    vh.decrypt_file(p, ra, vh.read_key(vh.KEY_FILE), Path(p).name)
    return ra.read_bytes()


@pytest.fixture
def kb(tmp_path):
    m = _nap('keo_ban_sao_thu', TK / 'keo_ban_sao.py')
    m.BACKUP_LOCK_FILE = tmp_path / 'chua_co_ban_sao_khoa'     # không đọc .secrets/sao_luu_khoa thật của máy chạy test
    return m


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _ghi_kho(kho, noi, dau_drive=None):
    sha = _sha(noi)
    p = kho / sha[:2] / sha[2:4] / sha
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(noi)
    if dau_drive:
        d = kho / '.drive' / sha[:2] / sha[2:4] / sha
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_text(dau_drive, encoding='ascii')
    return sha


class _Luong:
    def __init__(self, ra, ma=0):
        self.ra, self.ma = io.BytesIO(ra), ma

    def done(self):
        self.ra.read()
        return self.ma, ''

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class MayChuGia:
    """`ssh … sudo banin-van-hanh ban-sao <việc>` chạy thẳng các hàm của van_hanh.py trên kho giả. hong: {sha: bytes} — tệp gửi đi
    mang nội dung khác (đường truyền hỏng); drive: {id: bytes} — Drive giả cho tệp đã rời đĩa (None: Drive hỏng)."""

    def __init__(self, vh, kho, dump=b'PGDMP du lieu'):
        self.vh, self.kho, self.dump, self.hong, self.drive, self.goi_lan = vh, kho, dump, {}, {}, []
        vh.db_dump = lambda dich, ten='banin': Path(dich).write_bytes(self.dump)

    def create_drive(self):
        may = self
        if self.drive == 'thieu_token':                        # = van_hanh.drive() khi máy chủ không có sao_luu_drive.json
            raise SystemExit('Chưa có token Drive (/etc/banin/sao_luu_drive.json)')

        class Dr:
            def download(self, id_, destination, expected_sha256=None):
                if may.drive is None:
                    raise OSError('Drive hỏng')
                Path(destination).write_bytes(may.drive[id_])
        return Dr()

    def __call__(self, viec, vao=b''):
        self.goi_lan.append(viec)
        ra = io.BytesIO()
        sha = [x for x in vao.decode('ascii').splitlines() if x]
        if viec == 'liet-ke':
            ra.write(json.dumps(self.vh.list_backups(self.kho)).encode())
        elif viec == 'csdl':
            self.vh.db_backup(ra, {})
        elif viec == 'tai':
            self.vh.download_backup(sha, ra, self.kho, create_drive=self.create_drive, in_error=lambda s: None)
            for s, nd in self.hong.items():                      # thay nội dung một mục trong luồng tar (cùng cỡ)
                b = ra.getvalue()
                i = b.find(open(self.kho / s[:2] / s[2:4] / s, 'rb').read())
                ra = io.BytesIO(b[:i] + nd + b[i + len(nd):])
        elif viec == 'xac-nhan':
            ra.write(json.dumps({'dau_moi': self.vh.confirm_backup(sha, self.kho)}).encode())
        return _Luong(ra.getvalue())


def test_keo_tang_dan_kiem_sha_va_bao_may_chu(vh, kb, tmp_path):
    kho, ban_sao = tmp_path / 'may_chu' / 'kho_tep', tmp_path / 'ban_sao'
    a = _ghi_kho(kho, b'PDF a' * 100, 'id_a')
    b = _ghi_kho(kho, b'PDF b')
    mc = MayChuGia(vh, kho)
    kq = kb.pull(mc, ban_sao)
    assert (kq['tep_moi'], kq['lech'], kq['chua_lay'], kq['bao_may_chu'], kq['loi_csdl']) == (2, 0, 0, 2, None)
    for s in (a, b):
        p = ban_sao / 'kho_tep' / s[:2] / s[2:4] / s
        assert _sha(p.read_bytes()) == s
        assert (kho / '.ban_sao' / s[:2] / s[2:4] / s).is_file()          # máy chủ đã ghi dấu đã kéo
    dump = sorted((ban_sao / 'csdl').glob('banin-*'))
    assert [p.name.endswith(('.dump.enc', '.dump.enc.sha256')) for p in dump] == [True, True]      # máy quản trị chỉ giữ bản mã hóa
    assert dump[0].read_bytes().startswith(vh.ENCRYPTION_STAMP) and b'PGDMP' not in dump[0].read_bytes()
    assert _giai_ma(vh, dump[0], tmp_path) == b'PGDMP du lieu'
    assert dump[1].read_text().split()[0] == _sha(dump[0].read_bytes())
    # lượt sau: chỉ xin tệp mới, không báo lại tệp đã báo
    c = _ghi_kho(kho, b'PDF c')
    mc.goi_lan.clear()
    kq = kb.pull(mc, ban_sao)
    assert (kq['tep_moi'], kq['bao_may_chu'], kq['tep_o_day'], kq['tren_may_chu']) == (1, 1, 3, 3)
    assert (ban_sao / 'kho_tep' / c[:2] / c[2:4] / c).is_file()
    assert not list((ban_sao / 'kho_tep').rglob('*.tam'))
    # không có gì mới: không gọi tai; xac-nhan vẫn gọi (danh sách trống) để máy chủ ghi giờ kéo xong
    mc.goi_lan.clear()
    lan = kho / '.ban_sao' / 'lan_nhan'
    os.utime(lan, (1, 1))
    kq = kb.pull(mc, ban_sao)
    assert kq['tep_moi'] == 0 and mc.goi_lan == ['csdl', 'liet-ke', 'xac-nhan']
    assert time.time() - lan.stat().st_mtime < 600


def test_keo_so_van_tay_voi_ban_sao_khoa_o_may_quan_tri(vh, kb, tmp_path):
    """Kiểm chéo #904: có bản sao khóa ở máy quản trị → mỗi lượt so dấu vân tay trong đầu bản .enc vừa kéo; khóa máy chủ bị thay (hay
    bản sao sai) → CSDL HỎNG (mã thoát 1), bản dump vẫn giữ, kho tệp vẫn kéo; khớp thì đủ. Không có bản sao khóa: không so."""
    kho, ban_sao = tmp_path / 'may_chu' / 'kho_tep', tmp_path / 'ban_sao'
    _ghi_kho(kho, b'PDF a')
    mc = MayChuGia(vh, kho)
    sao = tmp_path / 'ban_sao_khoa_may_quan_tri'
    sao.write_bytes(vh.KEY_FILE.read_bytes())
    kq = kb.pull(mc, ban_sao, key_file=sao)
    assert kq['loi_csdl'] is None and kq['tep_moi'] == 1
    sao.write_text(vh.KEY_STAMP + '00' * 32 + '\n', encoding='ascii')
    kq = kb.pull(mc, ban_sao, key_file=sao)
    assert kq['loi_csdl'].startswith('bản dump banin-') and 'mã hóa bằng khóa dấu vân tay' in kq['loi_csdl'], kq
    assert len(list((ban_sao / 'csdl').glob('*.dump.enc'))) >= 1
    assert kb.log_line(kq).split(' ', 2)[2].startswith('HỎNG')
    sao.write_text('la\n', encoding='ascii')
    assert 'dạng lạ' in kb.pull(mc, ban_sao, key_file=sao)['loi_csdl']
    assert kb.pull(mc, ban_sao, key_file=tmp_path / 'khong_co')['loi_csdl'] is None


def test_keo_tep_lech_sha_bo_va_ma_thoat_2(vh, kb, tmp_path, monkeypatch):
    kho, ban_sao = tmp_path / 'kho', tmp_path / 'ban_sao'
    tot, hong = _ghi_kho(kho, b'tep tot'), _ghi_kho(kho, b'tep hong')
    mc = MayChuGia(vh, kho)
    mc.hong[hong] = b'TEP HONG'
    ma = kb.main(['ubuntu@may', '--khoa', 'k', '--thu-muc', str(ban_sao)], package=mc)
    assert ma == 2
    assert (ban_sao / 'kho_tep' / tot[:2] / tot[2:4] / tot).is_file()
    assert not (ban_sao / 'kho_tep' / hong[:2] / hong[2:4] / hong).exists() and not list(ban_sao.rglob('*.tam'))
    assert not (kho / '.ban_sao' / hong[:2] / hong[2:4] / hong).exists()       # chưa nhận đúng: máy chủ không được dọn
    dong = (ban_sao / 'nhat_ky.txt').read_text(encoding='utf-8').splitlines()
    assert len(dong) == 1 and 'THIẾU' in dong[0] and 'lệch sha256 1' in dong[0]
    mc.hong.clear()
    assert kb.main(['ubuntu@may', '--khoa', 'k', '--thu-muc', str(ban_sao)], package=mc) == 0       # đêm sau: lấy nốt
    assert (ban_sao / 'kho_tep' / hong[:2] / hong[2:4] / hong).read_bytes() == b'tep hong'


def test_keo_tep_chi_con_tren_drive_va_drive_hong(vh, kb, tmp_path):
    kho, ban_sao = tmp_path / 'kho', tmp_path / 'ban_sao'
    tren_dia = _ghi_kho(kho, b'con tren dia', 'id_1')
    roi = _ghi_kho(kho, b'da roi dia', 'id_2')
    roi2 = _ghi_kho(kho, b'da roi dia 2', 'id_3')
    for s in (roi, roi2):
        (kho / s[:2] / s[2:4] / s).unlink()                                    # dong-bo đã dọn: chỉ còn dấu .drive/
    mc = MayChuGia(vh, kho)
    mc.drive = None                                                             # token chết
    kq = kb.pull(mc, ban_sao)
    assert (kq['tep_moi'], kq['chua_lay'], kq['chi_tren_drive'], kq['bao_may_chu']) == (1, 2, 2, 1)
    mc.drive = {'id_2': b'da roi dia', 'id_3': b'da roi dia 2'}
    kq = kb.pull(mc, ban_sao)
    assert (kq['tep_moi'], kq['chua_lay']) == (2, 0)
    assert (ban_sao / 'kho_tep' / roi[:2] / roi[2:4] / roi).read_bytes() == b'da roi dia'
    assert not list((tmp_path / 'tt').iterdir())                               # tệp tải tạm từ Drive đã dọn
    assert tren_dia


def test_thieu_token_drive_systemexit_khong_dut_luong_tar(vh, kb, tmp_path):
    """Kiểm chéo #843: máy chủ thiếu sao_luu_drive.json mà còn dấu .drive/ → drive() ném SystemExit. Tệp chỉ còn trên Drive đứng ĐẦU
    danh sách không được làm hỏng cả luồng tar: bỏ tệp đó (chưa lấy, mã thoát 2), các tệp sau vẫn kéo + xác nhận. KeyboardInterrupt
    thì không nuốt."""
    kho, ban_sao = tmp_path / 'kho', tmp_path / 'ban_sao'
    sau = _ghi_kho(kho, b'tep tren dia')
    i = 0
    while (roi := _sha(b'roi %d' % i)) > sau:
        i += 1
    _ghi_kho(kho, b'roi %d' % i, 'id_roi')
    (kho / roi[:2] / roi[2:4] / roi).unlink()
    mc = MayChuGia(vh, kho)
    mc.drive = 'thieu_token'
    assert kb.main(['u@m', '--khoa', 'k', '--thu-muc', str(ban_sao)], package=mc) == 2
    assert (ban_sao / 'kho_tep' / sau[:2] / sau[2:4] / sau).read_bytes() == b'tep tren dia'
    assert (kho / '.ban_sao' / sau[:2] / sau[2:4] / sau).is_file() and not (kho / '.ban_sao' / roi[:2] / roi[2:4] / roi).exists()
    assert 'chưa lấy được 1 (chỉ còn trên Drive 1)' in (ban_sao / 'nhat_ky.txt').read_text(encoding='utf-8')

    def ngat():
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        vh.download_backup([roi], io.BytesIO(), kho, create_drive=ngat, in_error=lambda s: None)


def test_keo_tep_het_cho_trong_luc_nhan_dung_som(vh, kb, tmp_path):
    """Kiểm chéo #843: cỡ tệp chỉ còn trên Drive máy chủ không biết (None) nên kiểm trước "đủ chỗ + 1 GB" lọt — keo_tep kiểm lại trước
    mỗi tệp, dừng sớm với câu rõ, không để tệp tạm."""
    kho, ban_sao = tmp_path / 'kho', tmp_path / 'ban_sao'
    roi = _ghi_kho(kho, b'R' * 5000, 'id_roi')
    (kho / roi[:2] / roi[2:4] / roi).unlink()
    mc = MayChuGia(vh, kho)
    mc.drive = {'id_roi': b'R' * 5000}

    class Dia:
        free = kb.RESERVE_BYTES + 1000
    with pytest.raises(kb.PullError, match=r'sắp hết chỗ: còn .* tệp kế 0\.0 MB \+ 1 GB để trống — dừng, đã giữ 0 tệp'):
        kb.pull(mc, ban_sao, wait_inside=lambda _: Dia)
    assert not (ban_sao / 'kho_tep' / roi[:2] / roi[2:4] / roi).exists() and not list(ban_sao.rglob('*.tam'))
    Dia.free = kb.RESERVE_BYTES + 6000
    assert kb.pull(mc, ban_sao, wait_inside=lambda _: Dia)['tep_moi'] == 1


def test_keo_tep_luong_dut_giua_tep_xoa_tep_tam(vh, kb, tmp_path):
    """Kiểm chéo #843: luồng tar đứt giữa một tệp → PullError, không để lại <sha>.tam; tệp chưa đủ không thành tệp kho."""
    kho, ban_sao = tmp_path / 'kho', tmp_path / 'ban_sao'
    a = _ghi_kho(kho, b'A' * 5000)
    mc = MayChuGia(vh, kho)

    def dut(viec, vao=b''):
        l = mc(viec, vao)
        if viec == 'tai':
            l.ra = io.BytesIO(l.ra.getvalue()[:512 + 2000])          # đầu mục tar + nửa tệp
        return l
    with pytest.raises(kb.PullError, match='luồng tệp đứt giữa chừng'):
        kb.pull(dut, ban_sao)
    assert not list(ban_sao.rglob('*.tam')) and not (ban_sao / 'kho_tep' / a[:2] / a[2:4] / a).exists()


def test_giu_0_bao_loi_tham_so(kb, tmp_path, capsys):
    with pytest.raises(SystemExit):
        kb.main(['u@m', '--khoa', 'k', '--thu-muc', str(tmp_path / 'b'), '--giu', '0'], package=lambda *a: pytest.fail('không được kéo'))
    assert '--giu phải từ 1 trở lên' in capsys.readouterr().err and not (tmp_path / 'b').exists()


def test_kiem_tra_bao_may_quan_tri_lau_chua_keo(vh, tmp_path):
    """`kiem-tra`: có .ban_sao/ mà lần kéo xong gần nhất (.ban_sao/lan_nhan, chưa có thì giờ sửa của .ban_sao/) cũ hơn 3 ngày → báo; chưa
    dùng bản sao máy quản trị thì không. Bản Rust: test_van_hanh_rust.py::test_kiem_tra_bao_ban_sao_may_quan_tri."""
    from datetime import datetime, timezone
    kho = tmp_path / 'kho'
    luc = datetime.now(timezone.utc)
    assert vh.evaluate_backup_copy(kho, luc) is None                                # chưa có .ban_sao/
    a = _ghi_kho(kho, b'a')
    vh.confirm_backup([a], kho)
    lan = kho / '.ban_sao' / 'lan_nhan'
    assert lan.is_file() and vh.evaluate_backup_copy(kho, luc) is None
    cu = time.time() - 4.5 * 86400
    os.utime(lan, (cu, cu))
    assert vh.evaluate_backup_copy(kho, luc).startswith('máy quản trị chưa kéo bản sao 4 ngày — ')
    vh.confirm_backup([], kho)                                                # lượt kéo không có gì mới vẫn ghi giờ
    assert vh.evaluate_backup_copy(kho, luc) is None
    lan.unlink()
    os.utime(kho / '.ban_sao', (cu, cu))
    assert '4 ngày' in vh.evaluate_backup_copy(kho, luc)
    trong = tmp_path / 'trong'
    vh.confirm_backup([], trong)                                              # chưa có .ban_sao/: không tạo
    assert not (trong / '.ban_sao').exists()


def test_keo_giu_n_ban_dump_va_dump_lech_bo(vh, kb, tmp_path, monkeypatch):
    kho, ban_sao = tmp_path / 'kho', tmp_path / 'ban_sao'
    kho.mkdir()
    (ban_sao / 'csdl').mkdir(parents=True)
    for d in range(1, 6):
        (ban_sao / 'csdl' / f'banin-2026-11-{d:02d}_0130.dump').write_bytes(b'cu')
        (ban_sao / 'csdl' / f'banin-2026-11-{d:02d}_0130.dump.sha256').write_text('x  y\n')
    mc = MayChuGia(vh, kho)
    vh.hour_label = lambda luc=None: '2026-11-28_0130'
    kq = kb.pull(mc, ban_sao, keep=3)
    ten = sorted(p.name for p in (ban_sao / 'csdl').glob('banin-*') if not p.name.endswith('.sha256'))
    # bản thô cũ (máy chủ trước 29/11/2026) và bản mã hóa mới xếp chung theo mốc giờ trong tên
    assert ten == ['banin-2026-11-04_0130.dump', 'banin-2026-11-05_0130.dump', 'banin-2026-11-28_0130.dump.enc'] and kq['bo_dump'] == 3
    assert not (ban_sao / 'csdl' / 'banin-2026-11-01_0130.dump.sha256').exists()
    # bản dump đến lệch sha256: bỏ, mã thoát 1, kho tệp vẫn kéo
    _ghi_kho(kho, b'tep moi')
    goc = mc.__call__

    def hong(viec, vao=b''):
        l = goc(viec, vao)
        if viec == 'csdl':
            b = l.ra.getvalue()
            l.ra = io.BytesIO(b[:-1] + bytes([b[-1] ^ 1]))
        return l
    vh.hour_label = lambda luc=None: '2026-11-29_0130'
    assert kb.main(['u@m', '--khoa', 'k', '--thu-muc', str(ban_sao)], package=hong) == 1
    assert not (ban_sao / 'csdl' / 'banin-2026-11-29_0130.dump.enc').exists() and not list(ban_sao.rglob('*.tam'))
    assert len(list((ban_sao / 'kho_tep').rglob('*'))) == 3                    # 2 thư mục + tệp mới
    assert 'HỎNG: CSDL HỎNG' in (ban_sao / 'nhat_ky.txt').read_text(encoding='utf-8')


def test_keo_thieu_cho_trong_va_thu_muc_trong_du_an(vh, kb, tmp_path, capsys):
    kho, ban_sao = tmp_path / 'kho', tmp_path / 'ban_sao'
    _ghi_kho(kho, b'x' * 1000)
    mc = MayChuGia(vh, kho)

    class Dia:
        free = 500 * 1024 * 1024
    with pytest.raises(kb.PullError, match='không đủ chỗ'):
        kb.pull(mc, ban_sao, wait_inside=lambda _: Dia)
    with pytest.raises(SystemExit):
        kb.main(['u@m', '--khoa', 'k', '--thu-muc', str(ROOT / 'data' / 'ban_sao')], package=mc)
    assert 'nằm trong thư mục dự án' in capsys.readouterr().err


def test_ssh_hong_ma_thoat_1(vh, kb, tmp_path):
    def goi(viec, vao=b''):
        return _Luong(b'', ma=255)
    ban_sao = tmp_path / 'b'
    assert kb.main(['u@m', '--khoa', 'k', '--thu-muc', str(ban_sao)], package=goi) == 1
    assert 'mã 255' in (ban_sao / 'nhat_ky.txt').read_text(encoding='utf-8')


def test_dang_ky_va_go_lich_task_scheduler(kb, tmp_path):
    goi = []
    tm = tmp_path / "ban sao's"
    assert kb.main(['ubuntu@1.2.3.4', '--khoa', str(tmp_path / 'khoa'), '--thu-muc', str(tm), '--dang-ky-lich'], run_schedule=goi.append) == 0
    lenh = goi[-1]
    assert 'Register-ScheduledTask' in lenh and "-Daily -At '01:30'" in lenh and '-StartWhenAvailable' in lenh
    assert '-MultipleInstances IgnoreNew' in lenh and f"-TaskName '{kb.SCHEDULE_NAME}'" in lenh
    assert 'keo_ban_sao.py' in lenh and 'ubuntu@1.2.3.4' in lenh and '--thu-muc' in lenh and "ban sao''s" in lenh   # nháy đơn nhân đôi
    assert not tm.exists()                                                      # đăng ký lịch không kéo gì
    kb.main(['u@m', '--khoa', 'k', '--thu-muc', str(tm), '--dang-ky-lich', '23:05'], run_schedule=goi.append)
    assert "-At '23:05'" in goi[-1]
    with pytest.raises(SystemExit):
        kb.main(['u@m', '--khoa', 'k', '--dang-ky-lich', '25:00'], run_schedule=goi.append)
    kb.main(['--go-lich'], run_schedule=goi.append)
    assert goi[-1] == f"Unregister-ScheduledTask -TaskName '{kb.SCHEDULE_NAME}' -Confirm:$false"


def test_xac_nhan_va_liet_ke_may_chu(vh, tmp_path):
    kho = tmp_path / 'kho'
    a = _ghi_kho(kho, b'a', 'id_a')
    b = _ghi_kho(kho, b'b', 'id_b')
    (kho / b[:2] / b[2:4] / b).unlink()
    (kho / '.crc' / 'ab').mkdir(parents=True)                                  # thư mục dấu khác không tính
    assert vh.list_backups(kho) == {'tep': sorted([[a, 1, False], [b, None, False]])}
    assert vh.confirm_backup([a, 'khong-phai-sha', a], kho) == 1
    assert vh.confirm_backup([a], kho) == 0
    assert {x[0]: x[2] for x in vh.list_backups(kho)['tep']} == {a: True, b: False}
    assert vh.read_sha_in(io.StringIO(f'{a}\n\n x \n{b}\r\n')) == [a, b]
    from trung_tam.kho_tep import BACKUP_FOLDER
    assert vh.BACKUP_FOLDER == BACKUP_FOLDER


def test_dong_bo_khong_don_tep_may_quan_tri_chua_keo(tmp_path):
    from trung_tam import kho_drive as KD
    from trung_tam.kho_tep import FileStore
    kho = FileStore(tmp_path / 'kho')
    a, b = _ghi_kho(kho.root, b'a', 'id_a'), _ghi_kho(kho.root, b'b', 'id_b')
    cu = time.time() - 48 * 3600
    for s in (a, b):
        os.utime(kho.path_of(s), (cu, cu))
    so, _, con = KD.clean_done(kho, KD.file_on_disk(kho), set())
    assert so == 2 and not con                                                  # chưa có .ban_sao: như cũ
    a, b = _ghi_kho(kho.root, b'a'), _ghi_kho(kho.root, b'b')
    for s in (a, b):
        os.utime(kho.path_of(s), (cu, cu))
    d = kho.root / '.ban_sao' / a[:2] / a[2:4] / a
    d.parent.mkdir(parents=True)
    d.write_bytes(b'')
    so, _, con = KD.clean_done(kho, KD.file_on_disk(kho), set())
    assert so == 1 and set(con) == {b}                                          # b máy quản trị chưa nhận: giữ


def test_chon_ban_csdl_moi_nhat_cua_csdl_trong_bat_chon_ro(vh):
    ds = [{'name': 'banin-2026-11-01_0205.dump', 'size': '25000000'}, {'name': 'banin-2026-11-02_0205.dump', 'size': '40000'}]
    assert vh.choose_db_version(ds, None)['name'] == 'banin-2026-11-02_0205.dump'              # --thu: như cũ
    with pytest.raises(SystemExit, match=r'^Bản CSDL mới nhất banin-2026-11-02_0205.dump \(0.0 MB\) chưa bằng một nửa bản lớn nhất '
                                         r'banin-2026-11-01_0205.dump \(25.0 MB\) — có thể là bản của CSDL trống'):
        vh.choose_db_version(ds, None, check_has=True)
    assert vh.choose_db_version(ds, 'banin-2026-11-02_0205.dump', check_has=True)['size'] == '40000'
    ds[1]['size'] = '12500000'
    assert vh.choose_db_version(ds, '', check_has=True)['name'] == 'banin-2026-11-02_0205.dump'
    with pytest.raises(SystemExit, match='Không có bản CSDL x trong /n'):
        vh.choose_db_version(ds, 'x', True, 'trong /n')


def test_khoi_phuc_tu_thu_muc_ban_sao(vh, tmp_path, monkeypatch, capsys):
    nguon, dich = tmp_path / 'nguon', tmp_path / 'kho_moi'
    a, b = _ghi_kho(nguon / 'kho_tep', b'tep a'), _ghi_kho(nguon / 'kho_tep', b'tep b')
    _ghi_kho(dich, b'tep a')                                                    # đã có: không chép lại
    (nguon / 'csdl').mkdir()
    for ten, nd in (('banin-2026-11-27_0130.dump', b'D' * 100), ('banin-2026-11-28_0130.dump', b'D' * 90)):
        (nguon / 'csdl' / ten).write_bytes(nd)
        (nguon / 'csdl' / (ten + '.sha256')).write_text(f'{_sha(nd)}  {ten}\n')
    khoi_phuc = []
    monkeypatch.setattr(vh, 'restore_db', lambda dump, ten: khoi_phuc.append((Path(dump).name, ten)))
    monkeypatch.setattr(vh, 'count_rows', lambda csdl: {'ho_so': 7})
    monkeypatch.setattr(vh, 'drive', lambda: pytest.fail('khôi phục từ thư mục không được gọi Drive'))
    monkeypatch.setattr(vh.os, 'geteuid', lambda: 0, raising=False)
    vh.main(['khoi-phuc', '--csdl', 'banin_moi', '--kho-tep', str(dich), '--nguon', str(nguon)])
    assert khoi_phuc == [('banin-2026-11-28_0130.dump', 'banin_moi')]
    assert (dich / b[:2] / b[2:4] / b).read_bytes() == b'tep b'
    ra = capsys.readouterr().out
    assert 'Đã khôi phục banin-2026-11-28_0130.dump vào CSDL banin_moi: 7 dòng' in ra and 'chép 1 tệp mới / 2 tệp' in ra
    vh.main(['khoi-phuc', '--liet-ke', '--nguon', str(nguon)])
    assert capsys.readouterr().out.splitlines()[-1] == f'kho tệp trong {nguon}: 2 tệp'
    # bản dump hỏng (lệch .sha256) → dừng trước khi khôi phục; tệp kho lệch → bỏ, báo
    (nguon / 'csdl' / 'banin-2026-11-28_0130.dump').write_bytes(b'X' * 90)
    with pytest.raises(SystemExit, match='sha256 không khớp'):
        vh.main(['khoi-phuc', '--csdl', 'banin_2', '--nguon', str(nguon)])
    (nguon / 'kho_tep' / a[:2] / a[2:4] / a).write_bytes(b'hong')
    with pytest.raises(SystemExit, match='1 tệp .* lệch sha256'):
        vh.copy_file_store(nguon, tmp_path / 'kho_3')
    assert (tmp_path / 'kho_3' / b[:2] / b[2:4] / b).is_file()
    with pytest.raises(SystemExit):
        vh.main(['khoi-phuc', '--thu', '--nguon', str(nguon)])


def test_khong_tai_duoc_tep_tra_503_cau_ro_rang():
    """Tuyến bắt NoFile rồi ném ApiError 404 `chua_co_tep` (mọi tuyến tệp đang làm vậy): lỗi gốc là CannotDownloadFile (Drive không trả lời)
    → bộ bắt lỗi chung đổi thành 503 `kho_chua_tai_duoc` + Retry-After, câu tiếng Việt; tệp không có thật vẫn 404."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from trung_tam.kho_tep import MESSAGE_NOT_DOWNLOADABLE, NoFile, CannotDownloadFile
    from trung_tam.loi import ApiError, attach_error_handler
    from ui.core.thong_bao import message_from_error

    app = FastAPI()
    attach_error_handler(app)

    @app.get('/tep/{kieu}')
    def tep(kieu: str):
        try:
            raise (CannotDownloadFile if kieu == 'drive' else NoFile)('a' * 64)
        except NoFile:
            raise ApiError(404, 'chua_co_tep', 'Kho tệp của máy chủ không có tệp này.') from None

    kh = TestClient(app)
    r = kh.get('/tep/drive')
    assert r.status_code == 503 and r.headers['retry-after'] == '3'
    assert r.json() == {'loi': MESSAGE_NOT_DOWNLOADABLE, 'ma': 'kho_chua_tai_duoc', 'thu_lai_sau': 3}
    r = kh.get('/tep/khong')
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_tep'
    assert message_from_error(CannotDownloadFile('a' * 64)) == MESSAGE_NOT_DOWNLOADABLE == 'Tệp đang ở kho, chưa tải được — thử lại sau.'


def test_khoi_phuc_tu_thu_muc_ban_sao_ban_ma_hoa(vh, tmp_path, monkeypatch, capsys):
    """Bản sao máy quản trị giữ bản mã hóa (.dump.enc): máy chủ giải mã bằng khóa của nó vào thư mục tạm của root (không cạnh bản sao
    người quản trị chép lên), rồi mới pg_restore; bản thô cũ vẫn khôi phục; sai khóa → dừng, chưa khôi phục gì."""
    if os.name == 'posix' and os.geteuid() != 0:
        pytest.skip('main() cần root (máy kiểm / CI là Windows)')
    nguon = tmp_path / 'nguon'
    (nguon / 'csdl').mkdir(parents=True)
    (nguon / 'kho_tep').mkdir()
    (tmp_path / 'tho').write_bytes(b'PGDMP moi' * 5000)
    ten = 'banin-2026-11-29_0130.dump.enc'
    vh.encrypt_file(tmp_path / 'tho', nguon / 'csdl' / ten, vh.read_key(vh.KEY_FILE))
    (nguon / 'csdl' / (ten + '.sha256')).write_text(f'{_sha((nguon / "csdl" / ten).read_bytes())}  {ten}\n')
    (nguon / 'csdl' / 'banin-2026-11-28_0130.dump').write_bytes(b'PGDMP cu' * 5000)
    khoi_phuc = []
    monkeypatch.setattr(vh, 'restore_db', lambda dump, ten: khoi_phuc.append((Path(dump), Path(dump).read_bytes(), ten)))
    monkeypatch.setattr(vh, 'count_rows', lambda csdl: {'ho_so': 7})
    monkeypatch.setattr(vh, 'drive', lambda: pytest.fail('khôi phục từ thư mục không được gọi Drive'))
    monkeypatch.setattr(vh.os, 'geteuid', lambda: 0, raising=False)
    monkeypatch.setattr(vh.read_env, '__defaults__', (tmp_path / 'khong_co.env',))
    vh.main(['khoi-phuc', '--csdl', 'banin_moi', '--nguon', str(nguon)])
    (dump, nd, csdl), = khoi_phuc
    assert nd == b'PGDMP moi' * 5000 and csdl == 'banin_moi' and vh.TT_FOLDER in dump.parents
    assert not dump.exists() and sorted(p.name for p in (nguon / 'csdl').iterdir()) == [
        'banin-2026-11-28_0130.dump', ten, ten + '.sha256']                    # thư mục nguồn không thêm bản giải mã nào
    assert f'Đã khôi phục {ten} vào CSDL banin_moi' in capsys.readouterr().out
    vh.main(['khoi-phuc', '--csdl', 'banin_cu', '--nguon', str(nguon), '--ban', 'banin-2026-11-28_0130.dump'])
    assert khoi_phuc[-1][1:] == (b'PGDMP cu' * 5000, 'banin_cu')               # bản thô cũ vẫn khôi phục được
    vh.KEY_FILE.write_text(vh.KEY_STAMP + '0' * 64 + '\n', encoding='ascii')     # khóa khác (máy dựng lại chưa chép bản sao khóa)
    khoi_phuc.clear()
    with pytest.raises(SystemExit, match=f'^{ten}: mã hóa bằng khóa dấu vân tay'):
        vh.main(['khoi-phuc', '--csdl', 'banin_2', '--nguon', str(nguon)])
    assert not khoi_phuc and not list(vh.TT_FOLDER.rglob('*.ro'))
