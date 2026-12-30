"""Bản app để tự cập nhật: tuyến /api/v1/ban-app của máy chủ trung tâm (trung_tam/routers/ban_app.py) và script phát hành
(trung_tam/trien_khai/phat_hanh_app.py — phần không cần mạng)."""

import dataclasses
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from trung_tam.routers.ban_app import so_ban
from trung_tam.trien_khai import phat_hanh_android, phat_hanh_app

NEN = 'windows-x86_64'
TEP = 'BaNin_0.2.0_x64-setup.exe'


@pytest.fixture
def kho_ban(app_thu, goc_may_chu):
    """Thư mục bản app của máy chủ thử, đã phát hành bản 0.2.0 → trả thư mục của nền Windows."""
    app_thu.state.config = dataclasses.replace(app_thu.state.config, app_version_dir=str(goc_may_chu))
    thu_muc = goc_may_chu / NEN
    thu_muc.mkdir()
    (thu_muc / TEP).write_bytes(b'bo cai gia')
    (thu_muc / 'ban.json').write_text(json.dumps({'ban': '0.2.0', 'tep': TEP, 'chu_ky': 'CHU-KY', 'ghi_chu': 'Sửa lỗi đăng nhập',
                                                   'luc': '2026-11-15T20:00:00+07:00'}, ensure_ascii=False), encoding='utf-8')
    return thu_muc


def test_so_ban_so_theo_tung_so():
    assert so_ban('0.10.0') > so_ban('0.9.9') and so_ban('v1.0.0') == so_ban('1.0.0')
    assert so_ban('') == so_ban('abc') == () < so_ban('0.0.1')


def test_ban_cu_hon_thi_nhan_dung_dang_trinh_cap_nhat_doc(may_khach, kho_ban):
    r = may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'})
    assert r.status_code == 200
    assert r.json() == {'version': '0.2.0', 'notes': 'Sửa lỗi đăng nhập', 'signature': 'CHU-KY', 'pub_date': '2026-11-15T20:00:00+07:00',
                        'url': f'http://testserver/api/v1/ban-app/{NEN}/tep/{TEP}'}
    tai = may_khach.get(r.json()['url'])
    assert tai.status_code == 200 and tai.content == b'bo cai gia'


@pytest.mark.parametrize('ban', ['0.2.0', '0.3.0', '1.0.0'])
def test_dang_dung_ban_do_hoac_moi_hon_thi_204(may_khach, kho_ban, ban):
    r = may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': ban})
    assert r.status_code == 204 and r.content == b''


def test_khong_can_dang_nhap_ke_ca_khi_may_chu_dang_chan_ban_cu(app_thu, may_khach, kho_ban):
    """App cũ hơn bản tối thiểu bị mọi tuyến khác trả 426 — riêng tuyến lấy bản mới vẫn phải dùng được."""
    app_thu.state.config = dataclasses.replace(app_thu.state.config, min_app_version=200)
    assert may_khach.get('/api/v1/toi', headers={'X-BaNin-Ban': '100'}).status_code in (401, 426)
    r = may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}, headers={'X-BaNin-Ban': '100'})
    assert r.status_code == 200 and may_khach.get(r.json()['url']).status_code == 200


def test_chua_cau_hinh_chua_phat_hanh_hay_ban_json_hong_deu_la_khong_co_ban_moi(app_thu, may_khach, kho_ban):
    assert may_khach.get('/api/v1/ban-app/macos-aarch64', params={'ban': '0.1.0'}).status_code == 204       # nền chưa phát hành
    (kho_ban / 'ban.json').write_text('{"ban": "0.2.0", "tep": "khong-co.exe", "chu_ky": "x"}', encoding='utf-8')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}).status_code == 204              # bộ cài không còn
    (kho_ban / 'ban.json').write_text('không phải json', encoding='utf-8')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}).status_code == 204
    app_thu.state.config = dataclasses.replace(app_thu.state.config, app_version_dir='')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}).status_code == 204              # máy chủ chưa đặt thư mục


def test_chi_tai_duoc_dung_bo_cai_dang_phat_hanh(may_khach, kho_ban):
    (kho_ban / 'khac.exe').write_bytes(b'tep khac')
    (kho_ban.parent / 'bi_mat.txt').write_text('x', encoding='utf-8')
    for ten in ('khac.exe', 'ban.json', '..%2Fbi_mat.txt', 'BaNin_0.1.0_x64-setup.exe'):
        r = may_khach.get(f'/api/v1/ban-app/{NEN}/tep/{ten}')
        assert r.status_code == 404, ten
    # ban.json trỏ ra ngoài thư mục của nền thì máy chủ coi như chưa phát hành
    (kho_ban / 'ban.json').write_text(json.dumps({'ban': '0.2.0', 'tep': '../bi_mat.txt', 'chu_ky': 'x'}), encoding='utf-8')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}).status_code == 204


def test_phat_hanh_doc_so_ban_va_tao_ban_json_tu_bo_cai_da_ky(tmp_path):
    assert so_ban(phat_hanh_app.version_number())                                # Cargo.toml của vỏ app ghi một số bản đọc được
    bo_cai = tmp_path / 'BaNin_0.2.0_x64-setup.exe'
    with pytest.raises(SystemExit, match='chưa có bộ cài đã ký'):
        phat_hanh_app.create_version_json('0.2.0', bo_cai, '')
    bo_cai.write_bytes(b'x')
    (tmp_path / 'BaNin_0.2.0_x64-setup.exe.sig').write_text('CHU-KY\n', encoding='utf-8')
    luc = datetime(2026, 11, 15, 20, 0, tzinfo=timezone(timedelta(hours=7)))
    assert phat_hanh_app.create_version_json('0.2.0', bo_cai, 'Sửa lỗi', luc) == {
        'ban': '0.2.0', 'tep': 'BaNin_0.2.0_x64-setup.exe', 'chu_ky': 'CHU-KY', 'ghi_chu': 'Sửa lỗi', 'luc': '2026-11-15T20:00:00+07:00'}


def test_link_bo_cai_co_dinh_chuyen_toi_ban_dang_phat(app_thu, may_khach, kho_ban):
    r = may_khach.get(f'/api/v1/ban-app/{NEN}/bo-cai', follow_redirects=False)
    assert r.status_code == 307 and r.headers['location'] == f'http://testserver/api/v1/ban-app/{NEN}/tep/{TEP}'
    assert may_khach.get(f'/api/v1/ban-app/{NEN}/bo-cai').content == b'bo cai gia'
    (kho_ban / 'ban.json').unlink()
    assert may_khach.get(f'/api/v1/ban-app/{NEN}/bo-cai').json()['ma'] == 'khong_co'


APK = 'BaNinQuet_0.1.0.apk'


@pytest.fixture
def kho_apk(kho_ban):
    """Thêm APK Bá Nin Quét đã phát hành (không có chu_ky) cạnh bộ cài Windows → thư mục của nền Android."""
    thu_muc = kho_ban.parent / 'android-apk'
    thu_muc.mkdir()
    (thu_muc / APK).write_bytes(b'apk gia')
    (thu_muc / 'ban.json').write_text(json.dumps(phat_hanh_android.create_version_json('0.1.0', thu_muc / APK, 'Sửa lỗi gửi ảnh')),
                                      encoding='utf-8')
    return thu_muc


def test_apk_tai_qua_link_co_dinh_dung_kieu_android(may_khach, kho_apk):
    """App Bá Nin Quét 0.2.0 chỉ dùng /bo-cai (đọc số bản ở tên tệp của Location) và /tep — phải chạy như cũ."""
    r = may_khach.get('/api/v1/ban-app/android-apk/bo-cai', follow_redirects=False)
    assert r.status_code == 307 and r.headers['location'] == f'http://testserver/api/v1/ban-app/android-apk/tep/{APK}'
    r = may_khach.get('/api/v1/ban-app/android-apk/bo-cai')
    assert r.status_code == 200 and r.content == b'apk gia'
    assert r.headers['content-type'] == 'application/vnd.android.package-archive'
    assert APK in r.headers['content-disposition']


def test_apk_hoi_ban_moi_tra_ban_bam_co_va_ghi_chu(may_khach, kho_apk):
    r = may_khach.get('/api/v1/ban-app/android-apk', params={'ban': '0.0.1'})
    assert r.status_code == 200
    tt = r.json()
    assert tt == {'version': '0.1.0', 'notes': 'Sửa lỗi gửi ảnh', 'pub_date': tt['pub_date'], 'size': len(b'apk gia'),
                  'sha256': hashlib.sha256(b'apk gia').hexdigest(), 'url': f'http://testserver/api/v1/ban-app/android-apk/tep/{APK}'}
    assert 'signature' not in tt and may_khach.get(tt['url']).content == b'apk gia'
    for ban in ('0.1.0', '0.2.0'):                                       # đang dùng bản đó hay mới hơn → không có bản mới
        assert may_khach.get('/api/v1/ban-app/android-apk', params={'ban': ban}).status_code == 204


def test_apk_ban_json_cu_khong_bam_van_tra_ban_va_co(may_khach, kho_apk):
    """ban.json chép lên trước khi script ghi băm: vẫn trả bản + cỡ (đọc ở tệp), không có sha256 — app tải như bản 0.2.0."""
    (kho_apk / 'ban.json').write_text(json.dumps({'ban': '0.1.0', 'tep': APK, 'ghi_chu': '', 'luc': '2026-11-16T09:00:00+07:00'}),
                                      encoding='utf-8')
    tt = may_khach.get('/api/v1/ban-app/android-apk', params={'ban': '0.0.1'}).json()
    assert tt['version'] == '0.1.0' and tt['size'] == len(b'apk gia') and 'sha256' not in tt and tt['notes'] == ''


def test_apk_lech_co_voi_ban_json_coi_nhu_chua_phat_hanh(may_khach, kho_apk):
    """APK trên máy chủ không đúng tệp đã ghi băm (chép dở, bị thay) → không phát, không tải."""
    (kho_apk / APK).write_bytes(b'apk khac han')
    assert may_khach.get('/api/v1/ban-app/android-apk', params={'ban': '0.0.1'}).status_code == 204
    assert may_khach.get('/api/v1/ban-app/android-apk/bo-cai').status_code == 404
    assert may_khach.get(f'/api/v1/ban-app/android-apk/tep/{APK}').status_code == 404


def test_trang_dau_chua_phat_hanh_thi_nut_mo(may_khach):
    r = may_khach.get('/')
    assert r.status_code == 200 and r.headers['content-type'].startswith('text/html')
    assert "default-src 'none'" in r.headers['content-security-policy'] and r.headers['x-content-type-options'] == 'nosniff'
    assert 'Bá Nin' in r.text and r.text.count('Chưa phát hành') == 2 and 'href="/api/v1/ban-app' not in r.text
    assert '<script' not in r.text and '$' not in r.text


def test_trang_dau_co_nut_tai_ca_hai_ban_dang_phat(may_khach, kho_apk):
    r = may_khach.get('/')
    assert 'href="/api/v1/ban-app/windows-x86_64/bo-cai"' in r.text and 'Bản 0.2.0 · .exe' in r.text
    assert 'href="/api/v1/ban-app/android-apk/bo-cai"' in r.text and 'Bản 0.1.0 · .apk' in r.text
    assert 'Chưa phát hành' not in r.text
    assert may_khach.head('/').status_code == 200


def test_trang_dau_tieng_anh_theo_lang_va_accept_language(may_khach):
    """#1046 đợt 149: ?lang=en và Accept-Language English trước tiếng Việt → trang đầu English; mặc định tiếng Việt nguyên văn."""
    r = may_khach.get('/', params={'lang': 'en'})
    assert '<html lang="en">' in r.text and 'Land records' in r.text and r.text.count('Not released yet') == 2
    assert 'Download Windows app' in r.text and 'Chưa phát hành' not in r.text and '$' not in r.text
    r = may_khach.get('/', headers={'Accept-Language': 'en-US,en;q=0.9,vi;q=0.8'})
    assert 'Land records' in r.text
    r = may_khach.get('/', headers={'Accept-Language': 'vi-VN,vi;q=0.9,en;q=0.8'})
    assert 'Hồ sơ đất đai' in r.text and 'Chưa phát hành' in r.text
    r = may_khach.get('/', params={'lang': 'fr'})
    assert 'Hồ sơ đất đai' in r.text


def test_phat_hanh_android_doc_so_ban_va_tao_ban_json(tmp_path):
    assert so_ban(phat_hanh_android.version_number())                            # build.gradle.kts của app Android ghi versionName đọc được
    apk = tmp_path / APK
    apk.write_bytes(b'x' * (3 << 20))                                     # lớn hơn một khúc đọc 1 MB
    luc = datetime(2026, 11, 16, 9, 0, tzinfo=timezone(timedelta(hours=7)))
    assert phat_hanh_android.create_version_json('0.1.0', apk, 'Bản đầu', luc) == {
        'ban': '0.1.0', 'tep': APK, 'sha256': hashlib.sha256(b'x' * (3 << 20)).hexdigest(), 'co': 3 << 20, 'ghi_chu': 'Bản đầu',
        'luc': '2026-11-16T09:00:00+07:00'}


def test_phat_hanh_android_hoi_lai_may_chu(may_khach, kho_apk):
    """Script coi là đã phát khi tuyến hỏi bản mới trả đúng bản + băm + cỡ; máy chủ mã cũ (204, chuỗi rỗng) hay bản khác thì không."""
    ban_json = json.loads((kho_apk / 'ban.json').read_text(encoding='utf-8'))
    tra = may_khach.get('/api/v1/ban-app/android-apk', params={'ban': '0.0.0'}).text
    assert phat_hanh_android.release_building(tra, ban_json)
    assert not phat_hanh_android.release_building('', ban_json)
    assert not phat_hanh_android.release_building(tra, {**ban_json, 'sha256': '0' * 64})
    assert not phat_hanh_android.release_building('[]', ban_json)

TEP_THU = 'BaNin_0.3.0_x64-setup.exe'


@pytest.fixture
def kho_thu(kho_ban):
    """Kênh thử (VH-7): bản 0.3.0 ở thư mục windows-x86_64-thu, kênh ổn định vẫn 0.2.0."""
    thu_muc = kho_ban.parent / f'{NEN}-thu'
    thu_muc.mkdir()
    (thu_muc / TEP_THU).write_bytes(b'bo cai thu')
    (thu_muc / 'ban.json').write_text(json.dumps({'ban': '0.3.0', 'tep': TEP_THU, 'chu_ky': 'CHU-KY-THU', 'ghi_chu': 'Bản thử'}), encoding='utf-8')
    return thu_muc


def test_may_on_dinh_khong_thay_ban_thu(may_khach, kho_thu):
    """Không gửi kênh (máy cũ, máy mặc định) hay kênh khác `thu` → chỉ thấy bản ổn định."""
    for tham_so in ({'ban': '0.1.0'}, {'ban': '0.1.0', 'kenh': 'on_dinh'}, {'ban': '0.1.0', 'kenh': ''}):
        assert may_khach.get(f'/api/v1/ban-app/{NEN}', params=tham_so).json()['version'] == '0.2.0'
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.2.0'}).status_code == 204


def test_may_kenh_thu_nhan_ban_thu_va_tai_tu_thu_muc_thu(may_khach, kho_thu):
    r = may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.2.0', 'kenh': 'thu'})
    assert r.status_code == 200
    assert r.json() == {'version': '0.3.0', 'notes': 'Bản thử', 'signature': 'CHU-KY-THU',
                        'url': f'http://testserver/api/v1/ban-app/{NEN}-thu/tep/{TEP_THU}'}
    assert may_khach.get(r.json()['url']).content == b'bo cai thu'
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.3.0', 'kenh': 'thu'}).status_code == 204


def test_may_kenh_thu_khi_ban_thu_khong_moi_hon_thi_theo_ban_on_dinh(may_khach, kho_thu):
    """Đưa bản thử lên ổn định xong (hay ổn định đã vượt) thì máy thử nhận bản ổn định, không kẹt ở bản thử cũ."""
    (kho_thu / 'ban.json').write_text(json.dumps({'ban': '0.1.5', 'tep': TEP_THU, 'chu_ky': 'X'}), encoding='utf-8')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0', 'kenh': 'thu'}).json()['version'] == '0.2.0'
    (kho_thu / 'ban.json').write_text(json.dumps({'ban': '0.2.0', 'tep': TEP_THU, 'chu_ky': 'X'}), encoding='utf-8')
    r = may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0', 'kenh': 'thu'}).json()
    assert r['signature'] == 'CHU-KY' and r['url'].endswith(f'/{NEN}/tep/{TEP}')           # bằng nhau → bản ổn định


def test_kenh_thu_chua_co_ban_thi_nhan_ban_on_dinh(may_khach, kho_ban):
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0', 'kenh': 'thu'}).json()['version'] == '0.2.0'


def test_link_bo_cai_cua_kenh_thu_va_on_dinh_tach_nhau(may_khach, kho_thu):
    assert may_khach.get(f'/api/v1/ban-app/{NEN}-thu/bo-cai').content == b'bo cai thu'
    assert may_khach.get(f'/api/v1/ban-app/{NEN}/bo-cai').content == b'bo cai gia'


def test_len_on_dinh_chep_ban_thu_sang_on_dinh_va_bo_ban_cu():
    """Lệnh chạy trên máy chủ: ban.json chép sau bộ cài, mỗi tệp chép xong phải khớp sha256 rồi mới xóa gì; bỏ tệp cũ chỉ trong thư mục ổn định."""
    lenh = phat_hanh_app.stable_up_command(TEP_THU)
    on, thu = '/var/lib/banin/ban_app/windows-x86_64', '/var/lib/banin/ban_app/windows-x86_64-thu'
    chi = {x: i for i, x in enumerate(lenh)}
    cai_exe = next(x for x in lenh if TEP_THU in x and 'install -o' in x)
    cai_json = next(x for x in lenh if x.endswith(f'{thu}/ban.json {on}/'))
    bam = [i for i, x in enumerate(lenh) if x.startswith('test "$(sudo sha256sum')]
    xoa_cu = next(i for i, x in enumerate(lenh) if x.startswith(f'sudo find {on} ') and f"! -name '{TEP_THU}'" in x and x.endswith('-delete'))
    assert len(bam) == 2 and chi[cai_exe] < bam[0] < chi[cai_json] < bam[1] < xoa_cu < len(lenh) - 1
    assert lenh[-1] == f'sudo rm -rf {thu}'


def _may_chu_gia(monkeypatch, thu, on_dinh, tra_hoi=None):
    """doc_ban_may giả theo nền; chay giả ghi lại các lệnh ssh gửi đi (lượt hỏi cuối trả tra_hoi)."""
    gui = []
    monkeypatch.setattr(phat_hanh_app, 'read_machine_version', lambda may, khoa, nen: thu if nen == phat_hanh_app.TEST_PLATFORM else on_dinh)

    class Tra:
        stdout = json.dumps({'version': tra_hoi}) if tra_hoi else ''

    def chay(lenh, **kw):
        gui.append(lenh)
        return Tra()
    monkeypatch.setattr(phat_hanh_app, 'run', chay)
    return gui


def test_len_on_dinh_dung_khi_kenh_thu_trong(monkeypatch):
    gui = _may_chu_gia(monkeypatch, None, None)
    with pytest.raises(SystemExit, match='kênh thử chưa có bản nào'):
        phat_hanh_app.up_stable('u@m', 'khoa')
    _may_chu_gia(monkeypatch, {'ban': '0.3.0', 'tep': '../x'}, None)
    with pytest.raises(SystemExit, match='kênh thử chưa có bản nào'):
        phat_hanh_app.up_stable('u@m', 'khoa')
    assert gui == []


def test_len_on_dinh_bao_xong_khi_may_chu_phat_dung_ban(monkeypatch, capsys):
    gui = _may_chu_gia(monkeypatch, {'ban': '0.3.0', 'tep': TEP_THU}, {'ban': '0.2.0'}, tra_hoi='0.3.0')
    phat_hanh_app.up_stable('u@m', 'khoa')
    assert 'đã lên kênh ổn định' in capsys.readouterr().out and len(gui) == 1
    _may_chu_gia(monkeypatch, {'ban': '0.3.0', 'tep': TEP_THU}, None)                     # máy chủ không phát đúng bản sau khi chép
    with pytest.raises(SystemExit, match='chưa phát nó'):
        phat_hanh_app.up_stable('u@m', 'khoa')


@pytest.mark.parametrize('ban_on_dinh', ['0.3.0', '0.3.1', 'v1.0.0'])
def test_len_on_dinh_tu_choi_ha_ban_va_khong_gui_lenh_nao(monkeypatch, ban_on_dinh):
    """Bản thử không lớn hơn bản ổn định: đưa lên sẽ đè bản ổn định bằng bản thấp hơn và xóa bộ cài của nó → máy đang dùng bản ổn định kẹt."""
    gui = _may_chu_gia(monkeypatch, {'ban': '0.3.0', 'tep': TEP_THU}, {'ban': ban_on_dinh}, tra_hoi='0.3.0')
    with pytest.raises(SystemExit, match='HẠ bản'):
        phat_hanh_app.up_stable('u@m', 'khoa')
    assert gui == []


def test_so_phien_ban_nhu_may_chu():
    assert phat_hanh_app.version_count('v0.10.0') > phat_hanh_app.version_count('0.9.9') and phat_hanh_app.version_count('x') == ()


def test_ban_thu_thieu_chu_ky_thi_roi_ve_ban_on_dinh_moi_hon(may_khach, kho_thu):
    """Bản thử lớn hơn nhưng không có chu_ky (không dùng được): máy thử nhận bản ổn định nếu nó mới hơn máy, không phải 204."""
    (kho_thu / 'ban.json').write_text(json.dumps({'ban': '0.3.0', 'tep': TEP_THU}), encoding='utf-8')
    r = may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0', 'kenh': 'thu'}).json()
    assert r['version'] == '0.2.0' and r['signature'] == 'CHU-KY'
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.2.0', 'kenh': 'thu'}).status_code == 204


def test_nen_regex_khong_redos_va_symlink_bo_cai_ra_ngoai_bi_tu_choi(may_khach, kho_ban, goc_may_chu):
    """CodeQL 20/12/2026: NEN possessive (py/polynomial-redos); ban.json trỏ tep là symlink ra ngoài thư mục nền → không phát."""
    import time

    from trung_tam.routers.ban_app import PLATFORM_RE as MAU_NEN
    for dung in ('windows-x86_64', 'android-apk', 'android-apk-thu'):
        assert MAU_NEN.fullmatch(dung), dung
    for sai in ('-x', 'x-', 'x', 'a--b', 'a_b-c', '../windows-x86_64'):
        assert not MAU_NEN.fullmatch(sai), sai
    dau = time.monotonic()
    assert not MAU_NEN.fullmatch('a-' + 'b-' * 20000 + '!')
    assert time.monotonic() - dau < 1
    ngoai = goc_may_chu / 'ngoai.exe'
    ngoai.write_bytes(b'ngoai')
    (kho_ban / TEP).unlink()
    try:
        (kho_ban / TEP).symlink_to(ngoai)
    except OSError:
        pytest.skip('máy này không tạo được symlink')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}).status_code == 204
    assert may_khach.get(f'/api/v1/ban-app/{NEN}/tep/{TEP}').status_code == 404
