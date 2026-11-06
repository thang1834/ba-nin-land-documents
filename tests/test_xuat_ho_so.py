"""Bước 5 xuất kèm thư mục hồ sơ (05/11/2026, --xuat-ho-so): chép file GCN/GT của hồ sơ có dòng trong Data gốc vào
<tên báo cáo>_ho_so/ cạnh báo cáo — mỗi hồ sơ một thư mục con <Mã>/ (theo-ho-so) hoặc chung một thư mục, tên file mở đầu bằng mã
(chung); trùng tên thêm " (2)", không đè; file gốc giữ nguyên; chưa chạy trên kho Drive."""

import json
import sys
from pathlib import Path

import pytest

import config
from conftest import load_script
from ocr import review

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import commands  # noqa: E402
from test_ocr_theo_don_vi import P, _bang, _chay, _chuan_bi  # noqa: E402

b5 = load_script('5_export_ocr_report.py')


def _tep(tmp_path, *ten):
    out = []
    for t in ten:
        p = tmp_path / 'goc' / t
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(t.encode())
        out.append(p)
    return out


def test_xuat_theo_ho_so_va_chung(tmp_path):
    tep = {'AA 1': _tep(tmp_path, 'a/AA 1-GCN.pdf', 'a/AA 1-GT.pdf'),
           'BB/2': _tep(tmp_path, 'b/GCN.pdf', 'b/gcn.pdf') + [tmp_path / 'goc' / 'mat.pdf']}
    kq = b5.xuat_thu_muc_ho_so(tep, tmp_path / 'ra1', 'theo-ho-so')
    assert kq['ho_so'] == 2 and kq['file'] == 4 and kq['thieu'] == [tmp_path / 'goc' / 'mat.pdf']
    assert sorted(p.relative_to(tmp_path / 'ra1').as_posix() for p in (tmp_path / 'ra1').rglob('*.pdf')) == [
        'AA 1/AA 1-GCN.pdf', 'AA 1/AA 1-GT.pdf', 'BB_2/GCN.pdf', 'BB_2/gcn (2).pdf']          # '/' trong mã → '_'; hoa thường trùng
    assert (tmp_path / 'ra1' / 'AA 1' / 'AA 1-GT.pdf').read_bytes() == b'a/AA 1-GT.pdf'

    kq = b5.xuat_thu_muc_ho_so(tep, tmp_path / 'ra2', 'chung')
    assert kq['file'] == 4
    assert sorted(p.name for p in (tmp_path / 'ra2').iterdir()) == [
        'AA 1-GCN.pdf', 'AA 1-GT.pdf', 'BB_2 - GCN.pdf', 'BB_2 - gcn (2).pdf']                 # đã có mã thì giữ tên
    assert all(p.exists() for p in tep['AA 1'])                                                # chỉ chép, file gốc còn nguyên


def test_tep_ho_so_theo_manifest(tmp_path):
    m = {'files': [{'ma_ho_so': 'HS1', 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'HS1\\HS1 - GCN.pdf'},
                   {'ma_ho_so': 'HS1', 'loai': 'GT', 'trang_thai': 'ok', 'duong_dan': 'HS1/HS1 - GT.pdf'},
                   {'ma_ho_so': 'HS1', 'loai': '', 'trang_thai': 'bo_qua', 'duong_dan': ''},
                   {'ma_ho_so': 'HS1', 'loai': 'GCN', 'trang_thai': 'bo_qua', 'duong_dan': 'HS1\\HS1 - GCN (2).pdf'},
                   {'ma_ho_so': 'HS2', 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'HS2\\HS2 - GCN.pdf'}]}
    out = b5.tep_ho_so(m, tmp_path, ['HS1'])
    assert out == {'HS1': [tmp_path / 'HS1' / 'HS1 - GCN.pdf', tmp_path / 'HS1' / 'HS1 - GT.pdf']}


def test_buoc5_xuat_ho_so_hai_cach(dia_ban_tam, monkeypatch, capsys):
    from ocr import ingest
    b4 = load_script('4_ocr_processor.py')
    _chuan_bi(b4, monkeypatch, [])
    nguon = config.thu_muc_nguon_ocr('An Đức')
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g')), ('HS2 - GT.pdf', P('2t'))],
                       nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', 'An Đức')
    td = config.thu_muc_dot('ocr_an_duc')
    bang = _bang(td['RA_SOAT'])
    review.update_review(td['RA_SOAT'], {i: {'_trang_thai': review.STATUS_DA if i.startswith('HS1') else review.STATUS_LOAI}
                                         for i in bang})                      # HS2 loại bỏ → không có trong Data gốc, không chép
    goc = sorted(p.relative_to(td['HO_SO']).as_posix() for p in td['HO_SO'].rglob('*.pdf'))
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)

    def chay(ra, *tham_so):                                                   # mỗi lần một --out-dir: báo cáo cùng phút không ghi đè
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', 'ocr_an_duc', '--khong-cap-nhat-so',
                                          '--out-dir', str(td['DOT'] / ra), *tham_so])
        capsys.readouterr()
        load_script('5_export_ocr_report.py').main()
        return capsys.readouterr().out, td['DOT'] / ra

    out, bc = chay('bc1', '--xuat-ho-so', 'theo-ho-so')
    d = next(bc.glob('*_ho_so'))
    assert sorted(p.relative_to(d).as_posix() for p in d.rglob('*.pdf')) == ['HS1/HS1 - GCN.pdf', 'HS1/HS1 - GT.pdf'], out[-1500:]
    assert d.name == next(bc.glob('*.xlsx')).stem + '_ho_so'
    assert '📁 Hồ sơ GCN/GT:' in out and '(2 file, 1 hồ sơ)' in out, out[-1500:]
    kiem = json.loads(next(td['LOG'].glob('*_kiem.json')).read_text(encoding='utf-8'))
    assert kiem['xuat_ho_so']['cach'] == 'theo-ho-so' and kiem['xuat_ho_so']['file'] == 2

    out, bc = chay('bc2', '--xuat-ho-so', 'chung')
    d = next(bc.glob('*_ho_so'))
    assert sorted(p.name for p in d.iterdir()) == ['HS1 - GCN.pdf', 'HS1 - GT.pdf'], out[-1500:]
    assert sorted(p.relative_to(td['HO_SO']).as_posix() for p in td['HO_SO'].rglob('*.pdf')) == goc          # file gốc giữ nguyên

    out, bc = chay('bc3')                                                     # không cờ: không có thư mục hồ sơ
    assert '[6] Xuất kèm' not in out and not list(bc.glob('*_ho_so'))


def test_build_argv_va_kho(dia_ban_tam, monkeypatch):
    _, a, _ = commands.build_argv(5, {'batch_id': 'ocr_an_duc', 'xuat_ho_so': 'chung'})
    assert a[-2:] == ['--xuat-ho-so', 'chung']
    _, a, _ = commands.build_argv(5, {'batch_id': 'ocr_an_duc', 'xuat_ho_so': None})
    assert '--xuat-ho-so' not in a
    monkeypatch.setattr(commands, '_che_do_kho', lambda: 'drive')
    with pytest.raises(ValueError, match='chưa chạy được trên kho Drive'):
        commands.build_argv(5, {'batch_id': 'ocr_an_duc', 'xuat_ho_so': 'theo-ho-so'})


def test_cli_tu_choi_tren_kho(dia_ban_tam, monkeypatch):
    import kho
    monkeypatch.setattr(kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', 'ocr_x', '--xuat-ho-so', 'chung'])
    with pytest.raises(SystemExit, match='Xuất kèm thư mục hồ sơ chưa chạy được trên kho Drive'):
        load_script('5_export_ocr_report.py').main()


def test_giao_dien_o_xuat_ho_so(dia_ban_tam, monkeypatch):
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    goi, build = [], commands.build_argv
    monkeypatch.setattr(commands, 'build_argv', lambda stage, p: (goi.append(dict(p)), build(stage, p))[1])
    td = config.thu_muc_dot('ocr_p')
    td['DOT'].mkdir(parents=True)
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    td['MANIFEST'].write_text('{}', encoding='utf-8')
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '2_luong_ocr.py'), default_timeout=60)
    at.run()
    at.segmented_control(key='ocr_stage_sel').set_value(5).run()
    assert not at.exception, at.exception
    o = at.selectbox(key='ocr_xuat_ho_so5')
    assert list(o.options) == ['Không xuất', 'Mỗi hồ sơ một thư mục', 'Chung một thư mục'] and o.value == 'Không xuất'
    o.set_value('Mỗi hồ sơ một thư mục').run()
    assert not at.exception, at.exception
    assert goi[-1].get('xuat_ho_so') == 'theo-ho-so', goi[-1:]                 # trang → build_argv → --xuat-ho-so theo-ho-so


def test_buoc5_phien_ddk_xuat_theo_c_loai_5_va_so(dia_ban_tam, monkeypatch, capsys):
    """Phiên đơn ĐKĐĐ (05/11/2026): báo cáo tên …_<thôn>_ddk_…, BIEU 01 B = mã xã, C = CHUACOGIAY_…, AY Loại 5, D trống; thư mục hồ sơ
    đặt tên theo C của từng dòng (<C>-GCN.pdf / -GT.pdf — đơn nhiều thửa chép nhiều bản); sổ theo dõi đánh dấu "Đã thu CCCD" + Đơn ĐKĐĐ
    + Phiên ĐKĐĐ theo T/U; danh sách chọn AY mở tới Loại 5."""
    import openpyxl
    from test_ocr_ddk import CCCD_FRONT, DON_NHIEU_THUA, MA, PHIEN, THON, _ocr_gia, _pdf
    from test_ocr_ddk import _chay as _chay_ddk
    from test_thon import _o, _so
    config.luu_thon([THON])
    config.luu_ma_xa('01234')
    hs = config.thu_muc_nguon_ddk(THON) / 'q'
    hs.mkdir(parents=True)
    _pdf(hs / 's.pdf', 2)
    b4 = load_script('4_ocr_processor.py')
    _ocr_gia(b4, monkeypatch, {('s.pdf', 1): DON_NHIEU_THUA, ('s.pdf', 2): CCCD_FRONT})
    _chay_ddk(b4, monkeypatch, capsys)
    td = config.thu_muc_dot(PHIEN)
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {f'{MA}#1', f'{MA}#2'}
    review.update_review(td['RA_SOAT'], {i: {'_trang_thai': review.STATUS_DA} for i in bang})
    so = _so(dia_ban_tam, '23_67', '23_68', '1_1')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)

    def chay(ra, *tham_so):
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', PHIEN, '--out-dir', str(td['DOT'] / ra), *tham_so])
        capsys.readouterr()
        load_script('5_export_ocr_report.py').main()
        return capsys.readouterr().out, td['DOT'] / ra

    out, bc = chay('bc1', '--xuat-ho-so', 'chung')
    xlsx = next(bc.glob('*.xlsx'))
    assert xlsx.name.startswith('BaoCao_ThuThap_OCR_an_duc_ddk_'), xlsx.name
    ws = openpyxl.load_workbook(xlsx)['BIEU 01']
    assert [ws[f'{c}5'].value for c in ('B', 'C', 'D', 'T', 'U', 'V', 'AY')] == ['01234', MA, None, '23', '67', None, 'Loại 5']
    assert ws['C6'].value == 'CHUACOGIAY_01234_23_68' and ws['AY6'].value == 'Loại 5' and ws['Z6'].value == 'BHK'
    dv_ay = next(dv for dv in ws.data_validations.dataValidation if 'AY5' in str(dv.sqref))
    assert '$A$56:$A$60' in dv_ay.formula1                                                   # Loại 1–5
    d = next(bc.glob('*_ho_so'))
    assert sorted(p.name for p in d.iterdir()) == [f'{MA}-GCN.pdf', f'{MA}-GT.pdf', 'CHUACOGIAY_01234_23_68-GCN.pdf', 'CHUACOGIAY_01234_23_68-GT.pdf']
    assert '2 bộ đơn ĐKĐĐ + CCCD đặt tên theo cột C' in out and '(4 file, 2 hồ sơ)' in out, out[-1500:]
    # sổ theo dõi: Đã thu CCCD + Đơn ĐKĐĐ = C + Phiên ĐKĐĐ theo T/U; Đã thu GCN, Hồ sơ GCN/GT giữ nguyên
    assert _o(so, '23_67', 'Đã thu CCCD') == 'Đã thu CCCD' and _o(so, '23_67', 'Đơn ĐKĐĐ') == MA and _o(so, '23_67', 'Phiên ĐKĐĐ') == PHIEN
    assert _o(so, '23_68', 'Đơn ĐKĐĐ') == 'CHUACOGIAY_01234_23_68' and _o(so, '23_67', 'Đã thu GCN') == 'Chưa'
    assert not _o(so, '23_67', 'Hồ sơ GCN/GT') and not _o(so, '1_1', 'Đơn ĐKĐĐ') and '✓ Đánh dấu 2 thửa' in out, out[-2500:]
    out, bc = chay('bc2', '--xuat-ho-so', 'theo-ho-so', '--khong-cap-nhat-so')
    d = next(bc.glob('*_ho_so'))
    assert sorted(p.relative_to(d).as_posix() for p in d.rglob('*.pdf')) == [
        f'{MA}/{MA}-GCN.pdf', f'{MA}/{MA}-GT.pdf', 'CHUACOGIAY_01234_23_68/CHUACOGIAY_01234_23_68-GCN.pdf',
        'CHUACOGIAY_01234_23_68/CHUACOGIAY_01234_23_68-GT.pdf']
