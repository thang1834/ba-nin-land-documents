"""Bước 1 --tach-theo-thon (12/11/2026): tách PHAN_LOAI_DAT.xlsx đã có của phiên thành mỗi thôn một file theo tờ bản đồ của thôn trong
thon.json — tờ chung vào mọi thôn có tờ đó, tờ chưa gán ra file riêng, thôn không có thửa / chưa khai tờ không có file."""

import json
import sys

import openpyxl
import pytest

from conftest import load_script
from test_stage1 import make_tdp


def _chay(monkeypatch, *argv):
    s1 = load_script('1_process_land_data.py')
    monkeypatch.setattr(sys, 'argv', ['1_process_land_data.py', *argv])
    s1.main()
    return s1


def _buoc1(cfg, tmp_path, monkeypatch):
    """Kết quả Bước 1 thật của phiên p1: tờ 1 (2 thửa), tờ 2 (1 thửa + 1 thửa UBND), tờ 3 (1 thửa, không thôn nào khai)."""
    moi = tmp_path / 'TDP Bích Động_1.xlsx'
    make_tdp(moi, [('1_1', 1, 1, 1, 'Nguyễn Văn A', 'Bích Động', 100, 'ODT', None), ('1_2', 2, 1, 2, '', 'Bích Động', 50, 'LUC', None),
                   ('2_5', 3, 2, 5, 'Trần Thị B', 'Bích Động', 70, 'ODT', None), ('2_6', 4, 2, 6, 'UBND phường', 'Bích Động', 30, 'DGT', None),
                   ('3_9', 5, 3, 9, 'Lê Văn C', 'Bích Động', 80, 'CLN', None)])
    _chay(monkeypatch, '--moi', str(moi), '--dot', 'p1', '--tdp', 'Bích Động')
    return cfg.thu_muc_dot('p1')['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE


def _thon(cfg, **them):
    cfg.THON_PATH.write_text(json.dumps({'thon': ['Đông', 'Tây', 'Nam', 'Bắc'], **them}, ensure_ascii=False), encoding='utf-8')


def _sheet(f, ten):
    """(tên cột dòng 2, [dòng dữ liệu theo dict])."""
    ws = openpyxl.load_workbook(f)[ten]
    cot = [c.value for c in ws[2]]
    return cot, [dict(zip(cot, r)) for r in ws.iter_rows(min_row=3, values_only=True)]


def test_tach_theo_thon_to_chung_chua_gan_va_thon_cu(dia_ban_tam, tmp_path, monkeypatch, capsys):
    cfg = dia_ban_tam
    nguon = _buoc1(cfg, tmp_path, monkeypatch)
    _thon(cfg, to_ban_do={'Đông': ['1', '2'], 'Tây': ['2'], 'Nam': ['9']},
          thon_cu={'Đông': {'Xóm Trên': ['1'], 'Xóm Dưới': ['1', '2']}})
    truoc = nguon.read_bytes()
    capsys.readouterr()
    _chay(monkeypatch, '--tach-theo-thon', '--dot', 'p1')
    out = capsys.readouterr().out
    thu_muc = nguon.parent / 'theo_thon'
    assert sorted(f.name for f in thu_muc.iterdir()) == ['Chưa gán thôn phân loại đất.xlsx', 'Tây phân loại đất.xlsx', 'Đông phân loại đất.xlsx']
    assert nguon.read_bytes() == truoc                                               # file gốc chỉ đọc
    assert '⚠ Thôn chưa khai tờ bản đồ (không có file): Bắc' in out and 'Không có thửa nào ở tờ của: Nam' in out
    assert '✅ HOÀN THÀNH TÁCH THEO THÔN: 3 file' in out and '✓ Đông: TỔNG HỢP 3 (1 ở tờ chung), Đất UBND 1 (1 ở tờ chung) → Đông phân loại đất.xlsx' in out
    assert '✓ Chưa gán thôn: TỔNG HỢP 1, Đất UBND 0 → ' in out

    dong = thu_muc / 'Đông phân loại đất.xlsx'
    wb = openpyxl.load_workbook(dong)
    goc = [w.title for w in openpyxl.load_workbook(nguon).worksheets]
    assert [w.title for w in wb.worksheets] == [t for t in goc if t not in ('Khác biệt trùng khóa', 'Đã xử lý - loại')]
    assert wb['_DANH_MUC'].sheet_state == 'hidden'
    assert wb['TỔNG HỢP']['D1'].value == 'Tên đơn vị hành chính cấp xã'                 # tiêu đề hai cấp như file gốc
    cot, ds = _sheet(dong, 'TỔNG HỢP')
    assert cot[:2] == ['STT', 'Mã tờ-thửa'] and cot[-2:] == ['Thôn cũ', 'Tờ chung với']
    assert [(d['STT'], d['Mã tờ-thửa'], d['Thôn cũ'], d['Tờ chung với']) for d in ds] == [
        (1, '1_1', 'Xóm Trên, Xóm Dưới', None), (2, '1_2', 'Xóm Trên, Xóm Dưới', None), (3, '2_5', 'Xóm Dưới', 'Tây')]
    assert [d['Mã tờ-thửa'] for d in _sheet(dong, 'Đất UBND')[1]] == ['2_6']
    assert [d['Mã tờ-thửa'] for d in _sheet(dong, 'Đất ở - Có chủ')[1]] == ['1_1', '2_5']

    _, tay = _sheet(thu_muc / 'Tây phân loại đất.xlsx', 'TỔNG HỢP')                    # tờ 2 chung: thửa 2_5 có ở cả hai thôn
    assert [(d['STT'], d['Mã tờ-thửa'], d['Thôn cũ'], d['Tờ chung với']) for d in tay] == [(1, '2_5', None, 'Đông')]
    _, chua = _sheet(thu_muc / 'Chưa gán thôn phân loại đất.xlsx', 'TỔNG HỢP')
    assert [(d['Mã tờ-thửa'], d['Tờ chung với']) for d in chua] == [('3_9', None)]

    _thon(cfg, to_ban_do={'Đông': ['1'], 'Tây': ['2', '3']})                          # sửa tờ của thôn rồi chạy lại: ghi đè, không còn .tmp
    _chay(monkeypatch, '--tach-theo-thon', '--dot', 'p1')
    assert sorted(f.name for f in thu_muc.iterdir()) == ['Chưa gán thôn phân loại đất.xlsx', 'Tây phân loại đất.xlsx', 'Đông phân loại đất.xlsx']
    assert [d['Mã tờ-thửa'] for d in _sheet(thu_muc / 'Tây phân loại đất.xlsx', 'TỔNG HỢP')[1]] == ['2_5', '3_9']
    assert [d['Mã tờ-thửa'] for d in _sheet(dong, 'TỔNG HỢP')[1]] == ['1_1', '1_2']


def test_thon_cu_tach_vao_moi_thon_moi_co_khai(dia_ban_tam, tmp_path, monkeypatch, capsys):
    """Thôn cũ tách (13/11/2026 — Hoàng Lạt cũ: một phần về Vũ Xá, một phần về Hoàng Lạt): thôn cũ khai cùng tên ở hai thôn mới → thửa ở
    tờ của nó vào file của cả hai thôn mới dù tờ 2 cấp chỉ thuộc một thôn và thôn kia khai thôn cũ ấy không kèm tờ; tách theo thôn cũ
    thì vẫn một file, cột Thôn mới ghi đủ hai thôn."""
    cfg = dia_ban_tam
    nguon = _buoc1(cfg, tmp_path, monkeypatch)
    _thon(cfg, to_ban_do={'Đông': ['1'], 'Tây': ['2']},
          thon_cu={'Đông': {'Xóm Tách': ['1'], 'Xóm Riêng': ['1']}, 'Tây': {'Xóm Tách': [], 'Xóm Bãi': ['2']}, 'Bắc': {'Xóm Tách': []}})
    capsys.readouterr()
    _chay(monkeypatch, '--tach-theo-thon', '--dot', 'p1')
    out = capsys.readouterr().out
    assert 'Thôn cũ Xóm Tách tách về Đông, Tây: thửa ở tờ của thôn cũ này vào file của cả các thôn ấy' in out   # Bắc chưa khai tờ: không tính
    assert '✓ Tây: TỔNG HỢP 3 (2 ở tờ chung), Đất UBND 1 → Tây phân loại đất.xlsx' in out

    def dong(thu_muc, ten, cot_kem):
        _, ds = _sheet(nguon.parent / thu_muc / f'{ten} phân loại đất.xlsx', 'TỔNG HỢP')
        return [(d['STT'], d['Mã tờ-thửa'], d[cot_kem], d['Tờ chung với']) for d in ds]

    assert dong('theo_thon', 'Đông', 'Thôn cũ') == [(1, '1_1', 'Xóm Tách, Xóm Riêng', 'Tây'), (2, '1_2', 'Xóm Tách, Xóm Riêng', 'Tây')]
    assert dong('theo_thon', 'Tây', 'Thôn cũ') == [(1, '1_1', 'Xóm Tách', 'Đông'), (2, '1_2', 'Xóm Tách', 'Đông'), (3, '2_5', 'Xóm Bãi', None)]
    assert sorted(f.name for f in (nguon.parent / 'theo_thon').iterdir()) == [
        'Chưa gán thôn phân loại đất.xlsx', 'Tây phân loại đất.xlsx', 'Đông phân loại đất.xlsx']

    _chay(monkeypatch, '--tach-theo-thon-cu', '--dot', 'p1')
    assert 'Thôn cũ Xóm Tách tách về Đông, Tây: thửa ở tờ của thôn cũ này ghi đủ các thôn mới ấy ở cột Thôn mới' in capsys.readouterr().out
    assert dong('theo_thon_cu', 'Xóm Tách', 'Thôn mới') == [(1, '1_1', 'Đông, Tây', 'Xóm Riêng'), (2, '1_2', 'Đông, Tây', 'Xóm Riêng')]
    assert dong('theo_thon_cu', 'Xóm Riêng', 'Thôn mới') == [(1, '1_1', 'Đông', 'Xóm Tách'), (2, '1_2', 'Đông', 'Xóm Tách')]


def test_tach_theo_thon_thieu_dau_vao(dia_ban_tam, tmp_path, monkeypatch, capsys):
    cfg = dia_ban_tam
    _thon(cfg, to_ban_do={'Đông': ['1']})
    with pytest.raises(SystemExit, match='chưa có kết quả Bước 1'):                  # phiên chưa chạy Bước 1
        _chay(monkeypatch, '--tach-theo-thon', '--dot', 'p1')
    nguon = _buoc1(cfg, tmp_path, monkeypatch)
    _thon(cfg)
    with pytest.raises(SystemExit, match='Chưa thôn nào khai tờ bản đồ'):
        _chay(monkeypatch, '--tach-theo-thon', '--dot', 'p1')
    assert not (nguon.parent / 'theo_thon').exists()
    with pytest.raises(SystemExit) as e:                                             # không --moi, không --tach-theo-thon
        _chay(monkeypatch, '--dot', 'p1')
    assert e.value.code == 2 and '--tach-theo-thon' in capsys.readouterr().err


def test_tach_theo_thon_cu(dia_ban_tam, tmp_path, monkeypatch, capsys):
    """--tach-theo-thon-cu (13/11/2026): mỗi thôn cũ một file trong theo_thon_cu/ — thửa về thôn cũ khi tờ 2 cấp thuộc thôn mới chứa
    thôn cũ ấy và tờ 3 cấp có trong tờ của thôn cũ; tờ chung vào mọi thôn cũ có tờ đó; thửa không về thôn cũ nào ra file riêng (vẫn ghi
    thôn mới); chưa thôn nào khai thôn cũ → dừng."""
    cfg = dia_ban_tam
    nguon = _buoc1(cfg, tmp_path, monkeypatch)
    _thon(cfg, to_ban_do={'Đông': ['1', '2'], 'Tây': ['2', '3']})
    with pytest.raises(SystemExit, match='Chưa thôn nào khai thôn cũ'):
        _chay(monkeypatch, '--tach-theo-thon-cu', '--dot', 'p1')
    _thon(cfg, to_ban_do={'Đông': ['1', '2'], 'Tây': ['2', '3']},
          thon_cu={'Đông': {'Xóm Trên': ['1'], 'Xóm Dưới': ['1', '2'], 'Xóm Vắng': ['7']}, 'Tây': {'Xóm Bãi': ['2']}})
    truoc = nguon.read_bytes()
    capsys.readouterr()
    s1 = _chay(monkeypatch, '--tach-theo-thon-cu', '--dot', 'p1')
    out = capsys.readouterr().out
    thu_muc = nguon.parent / 'theo_thon_cu'
    assert sorted(f.name for f in thu_muc.iterdir()) == ['Chưa gán thôn cũ phân loại đất.xlsx', 'Xóm Bãi phân loại đất.xlsx',
                                                         'Xóm Dưới phân loại đất.xlsx', 'Xóm Trên phân loại đất.xlsx']
    assert nguon.read_bytes() == truoc and not (nguon.parent / 'theo_thon').exists()
    assert '✅ HOÀN THÀNH TÁCH THEO THÔN CŨ: 4 file' in out and 'Không có thửa nào ở tờ của: Xóm Vắng' in out
    assert '✓ Xóm Dưới: TỔNG HỢP 3 (3 ở tờ chung), Đất UBND 1 (1 ở tờ chung) → Xóm Dưới phân loại đất.xlsx' in out
    assert '✓ Chưa gán thôn cũ: TỔNG HỢP 1, Đất UBND 0 → ' in out

    def dong(ten):
        cot, ds = _sheet(thu_muc / f'{ten} phân loại đất.xlsx', 'TỔNG HỢP')
        assert cot[-2:] == ['Thôn mới', 'Tờ chung với']
        return [(d['STT'], d['Mã tờ-thửa'], d['Thôn mới'], d['Tờ chung với']) for d in ds]

    assert dong('Xóm Trên') == [(1, '1_1', 'Đông', 'Xóm Dưới'), (2, '1_2', 'Đông', 'Xóm Dưới')]
    assert dong('Xóm Dưới') == [(1, '1_1', 'Đông', 'Xóm Trên'), (2, '1_2', 'Đông', 'Xóm Trên'), (3, '2_5', 'Đông', 'Xóm Bãi')]
    assert dong('Xóm Bãi') == [(1, '2_5', 'Tây', 'Xóm Dưới')]                          # tờ 2 chung hai thôn mới: mỗi bên một thôn cũ
    assert dong('Chưa gán thôn cũ') == [(1, '3_9', 'Tây', None)]                       # tờ 3 của Tây, không thôn cũ nào khai
    assert [d['Mã tờ-thửa'] for d in _sheet(thu_muc / 'Xóm Bãi phân loại đất.xlsx', 'Đất UBND')[1]] == ['2_6']
    assert s1.ten_file_thon('Xóm A/B') == 'Xóm A_B phân loại đất.xlsx'                 # tên thôn cũ gõ tự do → tên file hợp lệ
