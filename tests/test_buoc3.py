"""Bước 3 (scripts/3_generate_forms.py) trên máy: đơn mà lần chạy mới không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ) dời
sang bieu_mau/_cu_<giờ>/, thư mục đơn chỉ còn đơn đúng với sổ theo dõi hiện tại; dòng Kính gửi và địa danh dòng ký theo địa bàn.
Chế độ kho: test_so_theo_doi_kho.py."""

import sys

import pandas as pd
import pytest

import kho
from conftest import load_script

T = load_script('2_gcn_tracker.py')
DU = {'Xác minh chủ': 'Đã xác minh', 'Tình trạng cấp GCN': 'Chưa cấp', 'Loại đất': 'Đất ở', 'Mã loại đất': 'ODT', 'Diện tích': '100',
      'Địa chỉ thửa đất chi tiết': 'TDP X', 'Số tờ bản đồ': '1'}


def _so(path, *dong):
    """Sổ theo dõi xlsx (sheet THEO DÕI) với các thửa 1_1, 1_2… đủ điều kiện, sửa riêng từng dòng bằng dict trong dong."""
    rows = [{**{c: '' for c in T.ALL_COLUMNS}, **DU, 'Mã tờ-thửa': f'1_{i}', 'Số thứ tự thửa đất': str(i), **d}
            for i, d in enumerate(dong, 1)]
    with pd.ExcelWriter(path) as w:
        pd.DataFrame(rows, columns=T.ALL_COLUMNS).to_excel(w, sheet_name='THEO DÕI', index=False)


def _chay(monkeypatch, so, out, *them):
    monkeypatch.setattr(sys, 'argv', ['3_generate_forms.py', '--tracker', str(so), '--out-dir', str(out), '--dot', 'p1', *them])
    load_script('3_generate_forms.py').main()


def _don(d):
    return sorted(f.name for f in d.glob('*.docx') if not f.name.startswith('~$'))


def test_don_khong_tao_lai_doi_sang_cu(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    _so(so, {'Chủ sử dụng xác minh': 'A'}, {'Chủ sử dụng xác minh': 'B'}, {'Chủ sử dụng xác minh': 'C'})
    _chay(monkeypatch, so, out)
    assert _don(out / 'dat_o') == ['Don_A_To1_Thua1.docx', 'Don_B_To1_Thua2.docx', 'Don_C_To1_Thua3.docx']
    assert not list(out.glob('_cu_*'))
    (out / 'dat_o' / '~$n_A_To1_Thua1.docx').write_bytes(b'')         # file khóa của Word đang mở đơn: để nguyên
    _so(so, {'Chủ sử dụng xác minh': 'A'}, {'Chủ sử dụng xác minh': 'B', 'Xác minh chủ': 'Chưa xác minh'},
        {'Chủ sử dụng xác minh': 'C2'})                                 # 1_2 bỏ xác minh, 1_3 đổi tên chủ
    capsys.readouterr()
    _chay(monkeypatch, so, out)
    assert _don(out / 'dat_o') == ['Don_A_To1_Thua1.docx', 'Don_C2_To1_Thua3.docx']
    cu = list(out.glob('_cu_*'))
    assert len(cu) == 1 and _don(cu[0] / 'dat_o') == ['Don_B_To1_Thua2.docx', 'Don_C_To1_Thua3.docx']
    assert (out / 'dat_o' / '~$n_A_To1_Thua1.docx').exists()
    assert '2 đơn cũ không tạo lại lần này' in capsys.readouterr().out
    _chay(monkeypatch, so, out)                                        # sổ không đổi: không dời gì thêm
    assert len(list(out.glob('_cu_*'))) == 1 and _don(out / 'dat_o') == ['Don_A_To1_Thua1.docx', 'Don_C2_To1_Thua3.docx']


def test_don_de_trong_phan_nguoi(tmp_path, monkeypatch):
    """Người dùng chốt 06/11/2026: sổ không còn Số CCCD / Địa chỉ thường trú / Điện thoại / Đồng sử dụng / Thời điểm / Nguồn gốc /
    Thời hạn → đơn vẫn tạo khi đã xác minh chủ + chưa cấp; tên chủ và thửa in sẵn, CCCD / địa chỉ / điện thoại là dòng chấm."""
    from docx import Document
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    _so(so, {'Chủ sử dụng xác minh': 'Nguyễn Văn A'})
    _chay(monkeypatch, so, out)
    assert _don(out / 'dat_o') == ['Don_Nguyễn_Văn_A_To1_Thua1.docx']
    b3 = load_script('3_generate_forms.py')
    chu = '\n'.join(p.text for p in Document(out / 'dat_o' / 'Don_Nguyễn_Văn_A_To1_Thua1.docx').paragraphs)
    assert 'NGUYỄN VĂN A' in chu and f'CCCD {b3.CHO_VIET_TAY}' in chu and f'Địa chỉ (4): {b3.CHO_VIET_TAY}' in chu
    assert '{{' not in chu
    assert b3.eligibility({**DU, 'Chủ sử dụng xác minh': 'A', 'Số thứ tự thửa đất': '1', 'Loại đất': 'Đất ở'}) == ''
    # mẫu đơn Phụ lục 01 (16/11/2026): năm sinh viết tay, diện tích một chữ số thập phân, chung / quản lý viết tay, mục đ) Thời hạn
    assert f'a) Họ và tên (2): NGUYỄN VĂN A, năm sinh: {b3.CHO_NAM_SINH}.' in chu
    assert f'c) Diện tích (6): 100,0 m²: sử dụng chung: {b3.CHO_DT} m²; sử dụng riêng: 100,0 m².' in chu
    assert f'Diện tích quản lý: {b3.CHO_DT} m²' in chu and 'đ) Thời hạn đề nghị được sử dụng đất (8):' in chu


@pytest.mark.parametrize('vao, ra', [('100', '100,0'), ('1436.35', '1436,4'), ('1.436,3', '1436,3'), ('150,55', '150,6'),
                                     ('khoảng 100', 'khoảng 100'), ('', '')])
def test_dien_tich_mot_chu_so_thap_phan(vao, ra):
    assert load_script('3_generate_forms.py').dien_tich_in(vao) == ra


@pytest.mark.parametrize('dia_ban, kinh_gui, dia_danh', [
    ('bac_ninh/cam_ly', 'Ủy ban nhân dân xã Cẩm Lý', 'Cẩm Lý'),               # config.DIA_CHI_2_CAP có xã mới
    ('bac_ninh/viet_yen', 'Ủy ban nhân dân phường Việt Yên', 'Việt Yên'),      # không cấu hình: ra như trước 10/11/2026
    (None, 'Ủy ban nhân dân phường Việt Yên', 'p'),                             # địa bàn giả t/p không cấu hình: giữ chữ mẫu
])
def test_kinh_gui_va_dia_danh_theo_dia_ban(dia_ban_tam, tmp_path, monkeypatch, dia_ban, kinh_gui, dia_danh):
    """10/11/2026: ba mẫu ghi cứng "Kính gửi: Ủy ban nhân dân phường Việt Yên" và địa danh dòng ký từng là config.DIA_DANH_KY ("Việt
    Yên") cho mọi địa bàn → theo địa bàn như trang Nhập đơn đăng ký, ở cả ba mẫu (mẫu nhiều thửa cả dòng ký cuối bảng thửa).
    --dia-ban áp cả khi đã có --tracker và --out-dir."""
    from docx import Document
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    nn = {'Loại đất': 'Đất nông nghiệp', 'Mã loại đất': 'LUC'}
    _so(so, {'Chủ sử dụng xác minh': 'A'}, {'Chủ sử dụng xác minh': 'B', **nn}, *[{'Chủ sử dụng xác minh': 'C', **nn}] * 2)
    _chay(monkeypatch, so, out, *(('--dia-ban', dia_ban) if dia_ban else ()))
    for f in (out / 'dat_o' / 'Don_A_To1_Thua1.docx', out / 'nong_nghiep_1chu1thua' / 'Don_B_To1_Thua2.docx',
              out / 'nong_nghiep_1chunhieuthua' / 'Don_C_2_thua.docx'):
        doc = Document(f)
        chu = [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells]
        assert f'Kính gửi: {kinh_gui}' in chu, f.name
        assert any(c.text.startswith(f'{dia_danh}, ngày ') for r in doc.tables[0].rows for c in r.cells), f.name    # khối ký của mẫu
        if f.name == 'Don_C_2_thua.docx':
            assert doc.tables[-1].rows[-1].cells[0].text.startswith(f'{dia_danh}, ngày ')                          # cuối bảng thửa
        if dia_ban == 'bac_ninh/cam_ly':
            assert not any('Việt Yên' in x for x in chu), f.name


def test_mac_dinh_chua_chon_dia_ban(monkeypatch):
    """Chưa chọn địa bàn (chạy bằng --tracker + --out-dir): giữ dòng Kính gửi của mẫu, địa danh config.DIA_DANH_KY như trước."""
    import config
    b3 = load_script('3_generate_forms.py')
    monkeypatch.setattr(config, 'DIA_BAN', None)
    assert b3.kinh_gui_mac_dinh() == '' and b3.dia_danh_mac_dinh() == config.DIA_DANH_KY
