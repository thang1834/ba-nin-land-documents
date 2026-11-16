"""Bản app để tự cập nhật: tuyến /api/v1/ban-app của máy chủ trung tâm (trung_tam/routers/ban_app.py) và script phát hành
(trung_tam/trien_khai/phat_hanh_app.py — phần không cần mạng)."""

import dataclasses
import json
from datetime import datetime, timedelta, timezone

import pytest

from trung_tam.routers.ban_app import so_ban
from trung_tam.trien_khai import phat_hanh_android, phat_hanh_app

NEN = 'windows-x86_64'
TEP = 'BaNin_0.2.0_x64-setup.exe'


@pytest.fixture
def kho_ban(app_thu, tmp_path):
    """Thư mục bản app của máy chủ thử, đã phát hành bản 0.2.0 → trả thư mục của nền Windows."""
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, ban_app=str(tmp_path))
    thu_muc = tmp_path / NEN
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
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, ban_toi_thieu=200)
    assert may_khach.get('/api/v1/toi', headers={'X-BaNin-Ban': '100'}).status_code in (401, 426)
    r = may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}, headers={'X-BaNin-Ban': '100'})
    assert r.status_code == 200 and may_khach.get(r.json()['url']).status_code == 200


def test_chua_cau_hinh_chua_phat_hanh_hay_ban_json_hong_deu_la_khong_co_ban_moi(app_thu, may_khach, kho_ban):
    assert may_khach.get('/api/v1/ban-app/macos-aarch64', params={'ban': '0.1.0'}).status_code == 204       # nền chưa phát hành
    (kho_ban / 'ban.json').write_text('{"ban": "0.2.0", "tep": "khong-co.exe", "chu_ky": "x"}', encoding='utf-8')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}).status_code == 204              # bộ cài không còn
    (kho_ban / 'ban.json').write_text('không phải json', encoding='utf-8')
    assert may_khach.get(f'/api/v1/ban-app/{NEN}', params={'ban': '0.1.0'}).status_code == 204
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, ban_app='')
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
    assert so_ban(phat_hanh_app.so_ban())                                # Cargo.toml của vỏ app ghi một số bản đọc được
    bo_cai = tmp_path / 'BaNin_0.2.0_x64-setup.exe'
    with pytest.raises(SystemExit, match='chưa có bộ cài đã ký'):
        phat_hanh_app.tao_ban_json('0.2.0', bo_cai, '')
    bo_cai.write_bytes(b'x')
    (tmp_path / 'BaNin_0.2.0_x64-setup.exe.sig').write_text('CHU-KY\n', encoding='utf-8')
    luc = datetime(2026, 11, 15, 20, 0, tzinfo=timezone(timedelta(hours=7)))
    assert phat_hanh_app.tao_ban_json('0.2.0', bo_cai, 'Sửa lỗi', luc) == {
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
    (thu_muc / 'ban.json').write_text(json.dumps(phat_hanh_android.tao_ban_json('0.1.0', APK, '')), encoding='utf-8')
    return thu_muc


def test_apk_tai_qua_link_co_dinh_dung_kieu_android_nhung_khong_qua_tuyen_tu_cap_nhat(may_khach, kho_apk):
    r = may_khach.get('/api/v1/ban-app/android-apk/bo-cai')
    assert r.status_code == 200 and r.content == b'apk gia'
    assert r.headers['content-type'] == 'application/vnd.android.package-archive'
    assert APK in r.headers['content-disposition']
    # tuyến hỏi bản mới là dạng trình cập nhật Tauri, cần chữ ký — APK không có nên luôn "không có bản mới"
    assert may_khach.get('/api/v1/ban-app/android-apk', params={'ban': '0.0.1'}).status_code == 204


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


def test_phat_hanh_android_doc_so_ban_va_tao_ban_json():
    assert so_ban(phat_hanh_android.so_ban())                            # build.gradle.kts của app Android ghi versionName đọc được
    luc = datetime(2026, 11, 16, 9, 0, tzinfo=timezone(timedelta(hours=7)))
    assert phat_hanh_android.tao_ban_json('0.1.0', APK, 'Bản đầu', luc) == {
        'ban': '0.1.0', 'tep': APK, 'ghi_chu': 'Bản đầu', 'luc': '2026-11-16T09:00:00+07:00'}
