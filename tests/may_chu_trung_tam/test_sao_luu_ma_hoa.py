"""PC-2 — bản dump CSDL mã hóa trước khi rời máy chủ (trung_tam/trien_khai/van_hanh.py): khóa ở máy chủ (root, 600), mã hóa / giải mã
từng khúc, sai khóa / tệp bị sửa / cắt cụt → dừng, không để lại bản giải mã nửa vời, bản thô cũ vẫn khôi phục, khóa không lọt ra
màn hình. Dữ liệu giả, không Drive / PostgreSQL thật."""

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TK = ROOT / 'trung_tam' / 'trien_khai'


@pytest.fixture
def vh(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('van_hanh_ma_hoa', TK / 'van_hanh.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.THU_MUC_TT = tmp_path / 'tt'
    m.THU_MUC_TT.mkdir()
    m.TEP_KHOA = tmp_path / 'etc' / 'sao_luu_khoa'
    assert m.tao_khoa(m.TEP_KHOA)
    return m


def _hex_khoa(vh):
    return vh.TEP_KHOA.read_text(encoding='ascii').strip()[len(vh.DAU_KHOA):]


@pytest.mark.parametrize('co', [0, 1, (1 << 16) - 1, 1 << 16, (1 << 16) + 1, 3 * (1 << 16) + 5])
def test_ma_hoa_roi_giai_ma_ra_dung_tung_byte(vh, tmp_path, co):
    noi = os.urandom(co)
    (tmp_path / 'a.dump').write_bytes(noi)
    khoa = vh.doc_khoa(vh.TEP_KHOA)
    vh.ma_hoa_tep(tmp_path / 'a.dump', tmp_path / 'a.enc', khoa)
    ma = (tmp_path / 'a.enc').read_bytes()
    so_khuc = max(1, -(-co // vh.KHUC_MA_HOA))
    assert ma.startswith(vh.DAU_MA_HOA) and len(ma) == 40 + co + 16 * so_khuc
    assert co < 64 or noi[:64] not in ma
    assert vh.la_ban_ma_hoa(tmp_path / 'a.enc') and not vh.la_ban_ma_hoa(tmp_path / 'a.dump')
    vh.giai_ma_tep(tmp_path / 'a.enc', tmp_path / 'b.dump', khoa, 'a.enc')
    assert (tmp_path / 'b.dump').read_bytes() == noi
    vh.ma_hoa_tep(tmp_path / 'a.dump', tmp_path / 'c.enc', khoa)          # muối mới mỗi lần: hai bản mã hóa khác nhau
    assert (tmp_path / 'c.enc').read_bytes() != ma


def test_sai_khoa_hay_tep_bi_sua_thi_dung_khong_giai_ma_nua_voi(vh, tmp_path):
    noi = os.urandom(3 * (1 << 16) + 100)
    (tmp_path / 'a.dump').write_bytes(noi)
    khoa = vh.doc_khoa(vh.TEP_KHOA)
    vh.ma_hoa_tep(tmp_path / 'a.dump', tmp_path / 'a.enc', khoa)
    ma = (tmp_path / 'a.enc').read_bytes()
    ra = tmp_path / 'ra.dump'
    with pytest.raises(SystemExit, match=r'^x\.enc: mã hóa bằng khóa dấu vân tay [0-9a-f-]{19}, khóa của máy này là [0-9a-f-]{19} — '):
        vh.giai_ma_tep(tmp_path / 'a.enc', ra, os.urandom(32), 'x.enc')
    assert not ra.exists()
    khuc = (1 << 16) + 16
    hong = {
        'sửa một byte khúc 1': ma[:40 + khuc + 7] + bytes([ma[40 + khuc + 7] ^ 1]) + ma[40 + khuc + 8:],
        'cắt cụt khúc cuối': ma[:40 + 3 * khuc],
        'cắt cụt giữa khúc': ma[:-50],
        'thêm byte cuối': ma + b'\0',
        'đảo hai khúc': ma[:40] + ma[40 + khuc:40 + 2 * khuc] + ma[40:40 + khuc] + ma[40 + 2 * khuc:],
        'sửa muối ở đầu': ma[:30] + bytes([ma[30] ^ 1]) + ma[31:],
        'chỉ còn đầu': ma[:40],
    }
    for ly_do, b in hong.items():
        (tmp_path / 'h.enc').write_bytes(b)
        with pytest.raises(SystemExit, match=r'^h\.enc: bản mã hóa hỏng hoặc bị sửa \(khúc \d+\) — không giải mã'):
            vh.giai_ma_tep(tmp_path / 'h.enc', ra, khoa, 'h.enc')
        assert not ra.exists(), ly_do
    (tmp_path / 'h.enc').write_bytes(ma[:20])
    with pytest.raises(SystemExit, match='không phải bản mã hóa'):
        vh.giai_ma_tep(tmp_path / 'h.enc', ra, khoa, 'h.enc')
    assert not ra.exists()


def test_tao_khoa_khong_ghi_de_quyen_600_va_kiem_dang(vh, tmp_path, capsys):
    cu = vh.TEP_KHOA.read_bytes()
    assert vh.tao_khoa(vh.TEP_KHOA) is False and vh.TEP_KHOA.read_bytes() == cu       # có rồi: không ghi đè
    assert len(vh.doc_khoa(vh.TEP_KHOA)) == 32
    if os.name == 'posix':
        assert vh.TEP_KHOA.stat().st_mode & 0o777 == 0o600
        os.chmod(vh.TEP_KHOA, 0o644)
        with pytest.raises(SystemExit, match='quyền 600 — đang 644'):
            vh.doc_khoa(vh.TEP_KHOA)
        os.chmod(vh.TEP_KHOA, 0o600)
    # Windows không có bit quyền rw------- kiểu POSIX (os.chmod chỉ bật / tắt chỉ-đọc): phần quyền chỉ kiểm được trên máy chủ Linux
    hex_ = _hex_khoa(vh)
    for nd in ('', 'banin-sao-luu-1:abc', f'khac:{hex_}', f'{vh.DAU_KHOA}{hex_.upper()}', f'{vh.DAU_KHOA}{hex_}00'):
        p = tmp_path / 'k_la'
        p.write_text(nd, encoding='ascii')
        with pytest.raises(SystemExit, match='dạng lạ') as e:
            vh.doc_khoa(p)
        assert hex_ not in str(e.value) and hex_.upper() not in str(e.value)
    with pytest.raises(SystemExit, match='Chưa có khóa mã hóa bản sao lưu .* sudo banin-van-hanh khoa tao'):
        vh.doc_khoa(tmp_path / 'khong_co')
    assert vh.tep_khoa({}) == vh.TEP_KHOA and vh.tep_khoa({'SAO_LUU_KHOA': '/x/k'}) == Path('/x/k')


def gia_root(vh, monkeypatch):
    """main() đòi root. Windows: giả euid 0 (không có bit quyền POSIX, doc_khoa bỏ qua phần chủ / quyền). Linux không phải root: bỏ qua —
    giả euid 0 thì tệp khóa của người chạy test lại thành "không thuộc root"."""
    if os.name == 'posix' and os.geteuid() != 0:
        pytest.skip('main() cần root; trên Linux chạy bằng root mới thử được (máy kiểm / CI là Windows)')
    monkeypatch.setattr(vh.os, 'geteuid', lambda: 0, raising=False)


def test_lenh_khoa_in_dau_van_tay_khong_in_khoa(vh, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(vh.doc_env, '__defaults__', (tmp_path / 'van_hanh.env',))
    gia_root(vh, monkeypatch)
    vt = vh.hien_van_tay(vh.van_tay(vh.doc_khoa(vh.TEP_KHOA)))
    vh.main(['khoa', 'tao'])
    vh.main(['khoa', 'van-tay'])
    moi = tmp_path / 'moi_khoa'
    (tmp_path / 'van_hanh.env').write_text(f'SAO_LUU_KHOA={moi}\n', encoding='utf-8')
    vh.main(['khoa', 'tao'])
    ra = capsys.readouterr()
    assert ra.out.count('Đã có khóa') == 1 and ra.out.count(f'Dấu vân tay khóa: {vt}') == 2 and 'Đã sinh khóa' in ra.out
    for k in (_hex_khoa(vh), moi.read_text(encoding='ascii').strip()[len(vh.DAU_KHOA):]):
        assert k not in ra.out and k not in ra.err
    assert len(vt) == 19 and vt.count('-') == 3


def test_lenh_khoa_giai_ma_ra_tep_moi_khong_ghi_de(vh, tmp_path, capsys, monkeypatch):
    """`khoa giai-ma <vào> <ra>`: bản rõ đúng từng byte, tệp ra 600 (máy POSIX), đã có thì dừng không ghi đè; tệp bị sửa → không để lại
    tệp ra; sai số tham số → lỗi argparse."""
    monkeypatch.setattr(vh.doc_env, '__defaults__', (tmp_path / 'van_hanh.env',))
    gia_root(vh, monkeypatch)
    noi = os.urandom(200_000)
    (tmp_path / 'goi.tar.gz').write_bytes(noi)
    vao = tmp_path / 'he_thong-2026-11-29_1405.tar.gz.enc'
    vh.ma_hoa_tep(tmp_path / 'goi.tar.gz', vao, vh.doc_khoa(vh.TEP_KHOA))
    ra = tmp_path / 'ra.tar.gz'
    vh.main(['khoa', 'giai-ma', str(vao), str(ra)])
    assert ra.read_bytes() == noi and 'Đã giải mã he_thong-2026-11-29_1405.tar.gz.enc' in capsys.readouterr().out
    if os.name == 'posix':
        assert ra.stat().st_mode & 0o777 == 0o600
    with pytest.raises(SystemExit, match='đã có — chọn tên tệp ra khác'):
        vh.main(['khoa', 'giai-ma', str(vao), str(ra)])
    assert ra.read_bytes() == noi
    hong = tmp_path / 'hong.enc'
    ma = vao.read_bytes()
    hong.write_bytes(ma[:-1] + bytes([ma[-1] ^ 1]))
    with pytest.raises(SystemExit, match='bản mã hóa hỏng hoặc bị sửa'):
        vh.main(['khoa', 'giai-ma', str(hong), str(tmp_path / 'ra2')])
    assert not (tmp_path / 'ra2').exists()
    for sai in (['khoa', 'giai-ma', str(vao)], ['khoa', 'van-tay', str(vao)]):
        with pytest.raises(SystemExit) as e:
            vh.main(sai)
        assert e.value.code == 2


def test_goi_cau_hinh_khong_mang_khoa_hay_token(vh, tmp_path):
    """Gói he_thong-*.tar.gz (cũng mã hóa) không chứa tệp khóa, van_hanh.env, token Drive — khóa nằm cùng gói thì mã hóa vô nghĩa."""
    bi_mat = ('/etc/banin/sao_luu_khoa', '/etc/banin/van_hanh.env', '/etc/banin/sao_luu_drive.json')
    for d in vh.GOI_HE_THONG:                # không tệp bí mật nào, cũng không thư mục cha của nó (/etc/banin, /etc…)
        assert not any(b == d or b.startswith(d.rstrip('/') + '/') for b in bi_mat), d
    # gói dựng thật từ một cây giả có cả tệp khóa cạnh trung_tam.env: chỉ tệp trong danh sách vào gói
    import tarfile
    goc = tmp_path / 'goc'
    for t in ('etc/banin/trung_tam.env', 'etc/banin/sao_luu_khoa', 'etc/banin/van_hanh.env'):
        (goc / t).parent.mkdir(parents=True, exist_ok=True)
        (goc / t).write_text('x\n', encoding='utf-8')
    duong = [str(goc / d.lstrip('/')) for d in vh.GOI_HE_THONG]
    vh.goi_he_thong(tmp_path / 'g.tar.gz', duong)
    with tarfile.open(tmp_path / 'g.tar.gz') as t:
        ten = [m.name for m in t.getmembers()]
    assert any(x.endswith('etc/banin/trung_tam.env') for x in ten) and not any('sao_luu_khoa' in x or 'van_hanh.env' in x for x in ten)


def test_sao_luu_chi_tai_len_ban_ma_hoa_va_thieu_khoa_thi_dung_truoc(vh, tmp_path, monkeypatch, capsys):
    tho = b'PGDMP' + os.urandom(200_000)
    len_drive = {}

    class Dr:
        def tai_len(self, nguon, meta, fields=None):
            len_drive[meta['name']] = Path(nguon).read_bytes()
            return {'size': str(Path(nguon).stat().st_size)}

        def vao_thung_rac(self, id_):
            pass
    monkeypatch.setattr(vh, 'drive', Dr)
    monkeypatch.setattr(vh, 'cac_thu_muc', lambda dr, tao=True: ('g', 'csdl', 'kho'))
    monkeypatch.setattr(vh, 'ban_trong', lambda dr, tm: [])
    monkeypatch.setattr(vh, 'tep_kho', lambda goc=None: {})
    monkeypatch.setattr(vh, 'dump_csdl', lambda dich, ten='banin': Path(dich).write_bytes(tho))
    monkeypatch.setattr(vh, 'goi_he_thong', lambda dich, cac_duong=(): Path(dich).write_bytes(b'goi'))
    monkeypatch.setattr(vh, 'nhan_gio', lambda luc=None: '2026-11-29_1405')
    tt = vh.sao_luu({}, 30)
    assert sorted(len_drive) == ['banin-2026-11-29_1405.dump.enc', 'he_thong-2026-11-29_1405.tar.gz.enc']
    assert len_drive['he_thong-2026-11-29_1405.tar.gz.enc'].startswith(vh.DAU_MA_HOA)
    ma = len_drive['banin-2026-11-29_1405.dump.enc']
    assert ma.startswith(vh.DAU_MA_HOA) and tho[:5000] not in ma and tt['csdl']['ten'] == 'banin-2026-11-29_1405.dump.enc'
    (tmp_path / 'x.enc').write_bytes(ma)
    vh.giai_ma_tep(tmp_path / 'x.enc', tmp_path / 'x.dump', vh.doc_khoa(vh.TEP_KHOA), 'x.enc')
    assert (tmp_path / 'x.dump').read_bytes() == tho
    assert not list(vh.THU_MUC_TT.rglob('*.dump'))                       # bản thô đã xóa cùng thư mục tạm
    assert _hex_khoa(vh) not in capsys.readouterr().out
    # thiếu khóa: dừng trước khi pg_dump hay gọi Drive
    vh.TEP_KHOA.unlink()
    monkeypatch.setattr(vh, 'dump_csdl', lambda *a, **k: pytest.fail('không được pg_dump khi thiếu khóa'))
    monkeypatch.setattr(vh, 'drive', lambda: pytest.fail('không được gọi Drive khi thiếu khóa'))
    with pytest.raises(SystemExit, match='Chưa có khóa mã hóa bản sao lưu'):
        vh.sao_luu({}, 30)


def test_khoi_phuc_ban_ma_hoa_va_ban_tho_cu(vh, tmp_path):
    khoa = vh.doc_khoa(vh.TEP_KHOA)
    tho = tmp_path / 'tam' / 'khoi_phuc.dump'
    tho.parent.mkdir()
    tho.write_bytes(b'PGDMP ban cu')
    # bản thô cũ (Drive giữ từ trước 29/11/2026): khôi phục như cũ, không cần khóa
    assert vh.ban_de_khoi_phuc(tho, 'banin-2026-11-20_0205.dump', {'SAO_LUU_KHOA': str(tmp_path / 'khong_co')}) == tho
    with pytest.raises(SystemExit, match=r'^banin-2026-11-29_0205\.dump\.enc: không phải bản mã hóa'):
        vh.ban_de_khoi_phuc(tho, 'banin-2026-11-29_0205.dump.enc', {})
    goc = tmp_path / 'goc.dump'
    goc.write_bytes(b'PGDMP ban moi' * 9000)
    vh.ma_hoa_tep(goc, tho, khoa)
    ro = vh.ban_de_khoi_phuc(tho, 'banin-2026-11-29_0205.dump.enc', {})
    assert ro == tho.with_name('khoi_phuc.dump.ro') and ro.read_bytes() == goc.read_bytes()
    ra = tmp_path / 'rieng'
    ra.mkdir()
    assert vh.ban_de_khoi_phuc(tho, 'x.dump.enc', {}, ra) == ra / 'khoi_phuc.dump.ro'
    # thiếu khóa khi bản là bản mã hóa → câu rõ
    with pytest.raises(SystemExit, match='Chưa có khóa mã hóa bản sao lưu'):
        vh.ban_de_khoi_phuc(tho, 'x.dump.enc', {'SAO_LUU_KHOA': str(tmp_path / 'khong_co')})
