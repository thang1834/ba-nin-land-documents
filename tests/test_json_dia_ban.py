"""File JSON khai báo của địa bàn (10/11/2026): dia_ban.json ("ma_xa", "da_lam"), thon.json, ban_do/bo_ban_do.json đọc-sửa-ghi dưới
khóa (config.json_lock), ghi tạm tên riêng + os.replace (config.write_json); file hỏng → config.JsonHong câu tiếng Việt, không ghi đè.
Trước đây file hỏng bị đọc thành rỗng rồi ghi lại (mất khai báo khác), hai tab cùng lưu thì bên ghi sau đè mất khóa bên kia, và
bo_ban_do.json ghi thẳng (cụt khi lỗi giữa chừng). Cây tạm (dia_ban_tam), dữ liệu bịa."""

import json
import os
import threading
import time

import pytest

import config
import da_lam

HONG = '{"ma_xa": "07519", "da_lam": '          # JSON cụt (máy tắt giữa lúc ghi, sửa tay sai…)


def test_luu_ma_xa_file_hong_khong_ghi_de(dia_ban_tam):
    f = dia_ban_tam.LOCALITY_PATH
    f.write_text(HONG, encoding='utf-8')
    with pytest.raises(config.BrokenJson, match='dia_ban.json của địa bàn bị hỏng'):
        config.save_commune_code('01234')
    assert f.read_text(encoding='utf-8') == HONG
    assert not list(f.parent.glob('*.tmp'))


def test_luu_khai_bao_da_lam_file_hong_khong_ghi_de_va_giu_ma_xa(dia_ban_tam):
    f = dia_ban_tam.LOCALITY_PATH
    f.write_text('[1, 2]', encoding='utf-8')                       # JSON đúng cú pháp mà không phải dict: cũng là hỏng
    with pytest.raises(config.BrokenJson):
        da_lam.save_declare_report('b1.xlsx')
    assert f.read_text(encoding='utf-8') == '[1, 2]'
    f.unlink()
    config.save_commune_code('07519')
    assert da_lam.save_declare_report('b1.xlsx') == {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}
    assert json.loads(f.read_text(encoding='utf-8')) == {'ma_xa': '07519', 'da_lam': {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}}


def test_hai_luong_cung_luu_dia_ban_json_khong_mat_khoa(dia_ban_tam, monkeypatch):
    """Tab A lưu "da_lam", tab B lưu "ma_xa" cùng lúc: không khóa thì bên ghi sau đè mất khóa bên kia vừa ghi."""
    that = config.write_json

    def cham(f, d, indent=1):
        time.sleep(0.2)                                            # nới khe giữa đọc và ghi
        that(f, d, indent)
    monkeypatch.setattr(config, 'write_json', cham)
    a = threading.Thread(target=da_lam.save_declare_report, args=('b1.xlsx',))
    a.start()
    time.sleep(0.05)
    config.save_commune_code('07519')
    a.join(5)
    d = json.loads(dia_ban_tam.LOCALITY_PATH.read_text(encoding='utf-8'))
    assert d == {'da_lam': {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}, 'ma_xa': '07519'}


def test_luu_thon_giu_to_file_hong_thi_bao_loi(dia_ban_tam):
    f = dia_ban_tam.VILLAGE_PATH
    config.save_villages(['An Đức', 'Tam Kiệu'], sheet_map={'An Đức': '232, 234-236'})
    config.save_villages(['An Đức', 'Tam Kiệu', 'Chợ Sa'])               # to_ban_do None: giữ tờ đã khai
    assert config.read_sheet_villages() == {'An Đức': ['232', '234', '235', '236']}
    f.write_text(HONG, encoding='utf-8')
    with pytest.raises(config.BrokenJson, match='thon.json'):
        config.save_villages(['An Đức'])                                 # cần đọc tờ cũ: không đoán là rỗng
    assert f.read_text(encoding='utf-8') == HONG
    assert config.save_villages(['An Đức'], sheet_map={'An Đức': [5]}) == ['An Đức']      # đủ nội dung mới: ghi được, sửa luôn file hỏng
    assert json.loads(f.read_text(encoding='utf-8')) == {'thon': ['An Đức'], 'to_ban_do': {'An Đức': ['5']}}


def test_sua_bo_ban_do_file_hong_khong_ghi_de(dia_ban_tam):
    f = dia_ban_tam.MAP_DIR / config.MAP_SET_FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('{"chinh": "sau_quy', encoding='utf-8')
    goi = []
    with pytest.raises(config.BrokenJson, match='bo_ban_do.json'):
        config.edit_map_set(goi.append)
    assert not goi and f.read_text(encoding='utf-8') == '{"chinh": "sau_quy'
    assert config.read_map_set() == {'chinh': None, 'bo': {}}      # đọc để hiện trang vẫn như cũ (mặc định)
    f.unlink()

    def them(cfg):
        cfg['bo']['moi'] = {'ten': 'Mới', 'mau': '#000000'}
        return 'xong'
    cfg, kq = config.edit_map_set(them)
    assert kq == 'xong' and cfg['bo']['moi']['ten'] == 'Mới'
    assert config.read_map_set()['chinh'] == 'moi'                   # đọc lại: bộ duy nhất thành bộ chính
    assert json.loads(f.read_text(encoding='utf-8'))['bo']['moi'] == {'ten': 'Mới', 'mau': '#000000'}


def test_ghi_bo_ban_do_nguyen_tu(dia_ban_tam, monkeypatch):
    """Ghi lỗi giữa chừng (đĩa đầy…) không để lại bo_ban_do.json cụt / rỗng: bản cũ giữ nguyên, file tạm được dọn."""
    cu = {'chinh': 'a', 'bo': {'a': {'ten': 'A', 'mau': '#111111'}}}
    config.write_map_set(cu)
    f = dia_ban_tam.MAP_DIR / config.MAP_SET_FILE

    def hong(*a, **k):
        raise OSError(28, 'đĩa đầy')
    monkeypatch.setattr(os, 'replace', hong)
    with pytest.raises(OSError):
        config.write_map_set({'chinh': 'b', 'bo': {}})
    assert json.loads(f.read_text(encoding='utf-8')) == cu and not list(f.parent.glob('*.tmp'))
