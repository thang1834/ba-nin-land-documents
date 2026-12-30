"""Cấu hình địa bàn cho app điện thoại Bá Nin Quét: config.app_config / all_app_config, scripts/xuat_dia_ban_app.py."""

import json

import xuat_dia_ban_app


def _khai(cfg):
    cfg.save_villages(['An Đức', 'Chợ Sa'], sheet_map={'An Đức': ['7', '8']}, old_village={'An Đức': {'Triệu': ['26']}})
    cfg.save_commune_code('07519')
    cfg.save_two_level_address({'xa_moi': 'Xã Phú Mẫu', 'tinh_moi': 'Tỉnh Thử', 'xa_cu': ['Cũ Một', 'Cũ Hai'],
                           'thon_doi': {'Triệu': 'An Đức'}})
    cfg.save_name('Tỉnh Thử', 'Phú Mẫu')


def test_mot_dia_ban_gop_du_cac_lop(dia_ban_tam):
    cfg = dia_ban_tam
    _khai(cfg)
    d = cfg.app_config('t/p')
    assert d['ma'] == 't/p' and d['tinh'] == 'Tỉnh Thử' and d['xa'] == 'Phú Mẫu'
    assert d['cap_xa'] == 'Xã' and d['ma_xa'] == '07519'
    assert d['xa_moi'] == 'Xã Phú Mẫu' and d['tinh_moi'] == 'Tỉnh Thử' and d['xa_cu'] == ['Cũ Một', 'Cũ Hai']
    assert d['thon'] == ['An Đức', 'Chợ Sa']
    assert d['to_ban_do'] == {'An Đức': ['7', '8']}
    assert d['thon_cu'] == {'An Đức': {'Triệu': ['26']}}
    assert d['thon_doi'] == {'Triệu': 'An Đức'}
    json.dumps(d, ensure_ascii=False)                     # ghi được JSON


def test_dia_ban_chua_khai_gi_van_co_ten_va_danh_sach_rong(dia_ban_tam):
    d = dia_ban_tam.app_config('t/p')
    assert d['thon'] == [] and d['ma_xa'] == '' and d['cap_xa'] == '' and d['xa_cu'] == []
    assert d['tinh'] and d['xa']


def test_tat_ca_va_script_xuat(dia_ban_tam, tmp_path):
    cfg = dia_ban_tam
    _khai(cfg)
    cfg.save_locality('t/p', cfg.DATA_ROOT)
    tat_ca = cfg.all_app_config(cfg.DATA_ROOT)
    assert tat_ca['phien_ban'] == cfg.APP_CONFIG_VERSION and tat_ca['dang_lam'] == 't/p'
    assert [x['ma'] for x in tat_ca['dia_ban']] == ['t/p']
    ra = tmp_path / 'ra' / 'dia_ban.json'
    assert xuat_dia_ban_app.main(['--ra', str(ra), '--goc', str(cfg.DATA_ROOT)]) == 0
    d = json.loads(ra.read_text(encoding='utf-8'))
    assert d['dia_ban'][0]['thon'] == ['An Đức', 'Chợ Sa'] and d['dia_ban'][0]['ma_xa'] == '07519'


def test_script_bao_khi_chua_co_dia_ban(tmp_path, capsys):
    assert xuat_dia_ban_app.main(['--ra', str(tmp_path / 'x.json'), '--goc', str(tmp_path)]) == 1
    assert 'Chưa có địa bàn' in capsys.readouterr().err
    assert not (tmp_path / 'x.json').exists()
