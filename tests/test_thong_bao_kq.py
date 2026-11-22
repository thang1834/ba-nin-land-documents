"""Bước 5 --thong-bao (16/11/2026, thong_bao_kq.py): Thông báo kết quả đăng ký đất đai cho mọi hồ sơ đơn ĐKĐĐ của báo cáo — một file Word
gộp cạnh báo cáo, số tự đánh theo năm và ghi sổ thong_bao/so_thong_bao.json (không cấp trùng, hồ sơ đã có số giữ số cũ); thông tin
lấy từ đơn đã lưu ở trang Nhập đơn, đơn giấy theo bảng rà soát. Dữ liệu giả, OCR giả."""

import json
import sys
from datetime import date
from pathlib import Path

import pytest
from docx import Document

import config
from conftest import load_script
from ocr import review

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import commands  # noqa: E402

import thong_bao_kq as TB  # noqa: E402


def _chu(docx):
    d = Document(docx)
    return '\n'.join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


# ---------------------------------------------------------------- số
def test_cap_so_tiep_theo_giu_so_cu_va_bo_qua_so_da_cap():
    so_ds = [{'nam': 2026, 'so': 1, 'ma': 'A', 'ngay': '2026-11-01'}, {'nam': 2026, 'so': 2, 'ma': 'B', 'ngay': '2026-11-01'},
             {'nam': 2026, 'so': 5, 'ma': 'E', 'ngay': '2026-11-02'}, {'nam': 2025, 'so': 9, 'ma': 'Z', 'ngay': '2025-12-30'}]
    so, moi, bo = TB.cap_so(so_ds, ['b', 'C', 'D'], date(2026, 11, 20))
    assert so['b']['so'] == 2 and so['b']['ngay'] == '2026-11-01' and so['b'] not in moi       # đã có số (mã không phân biệt hoa thường)
    assert [(c['ma'], c['so'], c['nam']) for c in moi] == [('C', 6, 2026), ('D', 7, 2026)]
    assert bo == []
    _, moi, bo = TB.cap_so(so_ds, ['C', 'D', 'F'], date(2026, 11, 20), so_dau=4)
    assert [c['so'] for c in moi] == [4, 6, 7] and bo == [5]                                     # số 5 đã cấp → bỏ qua
    _, moi, _ = TB.cap_so(so_ds, ['C'], date(2027, 1, 3))
    assert moi[0]['so'] == 1 and moi[0]['nam'] == 2027                                          # năm mới đếm lại


def test_doc_so_hong_bao_loi(tmp_path):
    p = tmp_path / 'so.json'
    assert TB.doc_so(p) == []
    p.write_text('{"cap": [{"nam": 2026, "so": 3, "ma": "A"}, {"so": "x"}]}', encoding='utf-8')
    assert [c['so'] for c in TB.doc_so(p)] == [3]
    p.write_text('{hỏng', encoding='utf-8')
    with pytest.raises(ValueError, match='Không đọc được sổ số thông báo'):
        TB.doc_so(p)


def test_ten_file_va_khoang():
    assert TB.ten_file('/x/BaoCao_ThuThap_OCR_an_duc_ddk_16-11-2026_10h30.xlsx') == 'ThongBao_KetQua_an_duc_ddk_16-11-2026_10h30.docx'
    assert TB._khoang([7, 1, 2, 3]) == '1–3, 7'


# ---------------------------------------------------------------- dữ liệu
def test_du_lieu_dong_chon_mau_va_o():
    r = {'H': 'NGUYỄN VĂN GIẢ', 'J': date(1974, 11, 2), 'I': '012345678901', 'L': 'Thôn C', 'T': '23', 'U': '67', 'X': 'Thôn An Đức',
         'AA': 1250.5, 'Z': 'ONT+CLN', 'AB': 'Nhận chuyển nhượng', '_thoi_han': 'Lâu dài', '_thoi_diem': '1993', '_file_gt': 'x - GT.pdf'}
    mau, d, _ = TB.du_lieu_dong([r])
    assert mau == 'dat_o' and d['nam_sinh'] == '1974' and d['dien_tich'] == '1250,5' and d['giay_to'] == ['CCCD']
    assert (d['thua'], d['to'], d['thoi_diem'], d['thoi_han']) == ('67', '23', '1993', 'Lâu dài')
    assert TB.du_lieu_dong([{**r, 'Z': 'LUC', 'AA': 300.0, '_file_gt': ''}])[0] == 'nn1'
    assert d['cccd'] == '012345678901' and TB.du_lieu_dong([{**r, 'I': 'Chết'}])[1]['cccd'] == ''       # không in "CCCD Chết" (22/11/2026)
    mau, d, _ = TB.du_lieu_dong([r, {**r, 'U': '68', 'AA': 300.0}])
    assert mau == 'nnN' and [t['thua'] for t in d['cac_thua']] == ['67', '68'] and d['cac_thua'][1]['dien_tich'] == '300'


def test_du_lieu_dong_bu_loai_dat_buoc_1_va_thoi_han():
    """18/11/2026: Z trống → mã loại đất của thửa (V/W, rồi T/U) trong danh sách Bước 1; thời hạn máy không đọc → như cột AD mẫu báo cáo."""
    r = {'H': 'A', 'T': '23', 'U': '67', 'V': '152', 'W': '9', 'Z': '', 'AA': 300.0, '_thoi_han': ''}
    bang = {('152', '9'): 'ONT+CLN', ('23', '68'): 'LUC'}
    tra = lambda to, thua: bang.get((to, thua), '')  # noqa: E731
    mau, d, bu = TB.du_lieu_dong([r], tra)
    assert (mau, d['loai_dat'], d['thoi_han'], bu) == ('dat_o', 'ONT+CLN', 'Lâu dài', 1)
    mau, d, bu = TB.du_lieu_dong([r, {**r, 'U': '68', 'V': '', 'W': ''}, {**r, 'U': '99', 'V': '', 'W': '', 'Z': 'BHK'}], tra)
    assert [(t['loai_dat'], t['thoi_han']) for t in d['cac_thua']] == [('ONT+CLN', 'Lâu dài'), ('LUC', TB.HAN_NONG_NGHIEP),
                                                                         ('BHK', TB.HAN_NONG_NGHIEP)] and bu == 2
    assert TB.du_lieu_dong([{**r, 'V': '', 'W': ''}], tra)[1]['loai_dat'] == '' and TB.thoi_han_mac_dinh('') == ''
    assert TB.du_lieu_dong([{**r, '_thoi_han': '-/-'}], tra)[1]['thoi_han'] == '-/-'                 # máy đọc được → giữ


def test_gop_moi_thong_bao_bat_dau_trang_le(dia_ban_tam):
    """18/11/2026 (in hai mặt): mỗi thông báo một section bắt đầu ở trang lẻ — không in vào mặt sau tờ của người khác."""
    DD, _ = TB._core()
    a = DD.tao_thong_bao('nn1', {'ho_ten': 'Người Giả Một', 'thua': '1', 'to': '2'}, {'so': '1'})
    b = DD.tao_thong_bao('nn1', {'ho_ten': 'Người Giả Hai', 'thua': '3', 'to': '4'}, {'so': '2'})
    c = DD.tao_thong_bao('nn1', {'ho_ten': 'Người Giả Ba', 'thua': '5', 'to': '6'}, {'so': '3'})
    g = TB.gop([a, b, c])
    xml = g.element.body.xml
    assert xml.count('<w:sectPr') == 3 and xml.count('w:val="oddPage"') == 3 and 'w:type="page"' not in xml
    assert len(g.sections) == 3 and all(s.page_height == a.sections[0].page_height for s in g.sections)
    chu = '\n'.join(c.text for t in g.tables for r in t.rows for c in r.cells)
    assert 'Số: 1/TB-ĐKĐĐ' in chu and 'Số: 2/TB-ĐKĐĐ' in chu


# ---------------------------------------------------------------- cả Bước 5
def _phien_ddk(dia_ban_tam, monkeypatch, capsys):
    from test_ocr_ddk import CCCD_FRONT, DON_NHIEU_THUA, MA, PHIEN, THON, _ocr_gia, _pdf
    from test_ocr_ddk import _chay as _chay_ddk
    from test_xuat_ho_so import _bang
    config.luu_thon([THON])
    config.luu_ma_xa('01234')
    hs = config.thu_muc_nguon_ddk(THON) / 'q'
    hs.mkdir(parents=True)
    _pdf(hs / 's.pdf', 2)
    b4 = load_script('4_ocr_processor.py')
    _ocr_gia(b4, monkeypatch, {('s.pdf', 1): DON_NHIEU_THUA, ('s.pdf', 2): CCCD_FRONT})
    _chay_ddk(b4, monkeypatch, capsys)
    td = config.thu_muc_dot(PHIEN)
    review.update_review(td['RA_SOAT'], {i: {'_trang_thai': review.STATUS_DA} for i in _bang(td['RA_SOAT'])})
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    return td, MA, PHIEN


def test_buoc5_thong_bao_so_so_va_don_da_luu(dia_ban_tam, monkeypatch, capsys):
    td, MA, PHIEN = _phien_ddk(dia_ban_tam, monkeypatch, capsys)

    def chay(ra, *tham_so):
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', PHIEN, '--khong-cap-nhat-so',
                                          '--out-dir', str(td['DOT'] / ra), *tham_so])
        capsys.readouterr()
        load_script('5_export_ocr_report.py').main()
        return capsys.readouterr().out, td['DOT'] / ra

    out, bc = chay('bc1', '--thong-bao', '--tb-ngay', '20/11/2026', '--tb-so-dau', '7')
    tep = next(bc.glob('ThongBao_KetQua_*.docx'))
    assert tep.name == TB.ten_file(next(bc.glob('*.xlsx'))), out[-1500:]
    chu = _chu(tep)
    assert 'Số: 7/TB-ĐKĐĐ' in chu and 'ngày 20 tháng 11 năm 2026' in chu and 'NGUYỄN VĂN GIẢ' in chu
    assert 'Tổng số thửa đất' in chu and '1250,5' in chu                                         # đơn 2 thửa → bảng các thửa
    assert '✓ 1 thông báo' in out and 'cấp mới số 7/TB-ĐKĐĐ ngày 20/11/2026' in out and '1 hồ sơ theo bảng rà soát' in out, out[-1500:]
    assert f'📁 Thông báo kết quả: {tep}' in out
    so = json.loads(TB.duong_dan().read_text(encoding='utf-8'))['cap']
    assert [(c['nam'], c['so'], c['ma'], c['phien'], c['ngay'], c['tep']) for c in so] == [(2026, 7, MA, PHIEN, '2026-11-20', tep.name)]
    kiem = json.loads(next(td['LOG'].glob(f'{next(bc.glob("*.xlsx")).stem}_kiem.json')).read_text(encoding='utf-8'))
    assert kiem['thong_bao']['ho_so'] == 1 and kiem['thong_bao']['cap'][0]['so'] == 7

    # đơn đã lưu ở trang Nhập đơn cùng mã → thông tin theo đơn (năm sinh, giấy tờ nộp kèm); xuất lại giữ số 7 + ngày cũ
    goc = Path(config.can_dia_ban()['NHAP_DON_DIR']) / '2026-11-15' / '20261115_090000_abcd'
    goc.mkdir(parents=True)
    du_lieu = {'ho_ten': 'Nguyễn Văn Giả', 'nam_sinh': '1974', 'cccd': '012345678901', 'dia_chi': 'Thôn An Đức', 'giay_to': ['CCCD', 'Sổ hộ khẩu giả', ''],
               'cac_thua': [{'thua': '67', 'to': '23', 'dia_chi': 'Thôn An Đức', 'dien_tich': '1250,5', 'loai_dat': 'LUC', 'thoi_han': '', 'nguon_goc': ''},
                            {'thua': '68', 'to': '23', 'dia_chi': 'Thôn An Đức', 'dien_tich': '300', 'loai_dat': 'BHK', 'thoi_han': '', 'nguon_goc': ''}]}
    (goc / 'don.json').write_text(json.dumps({'id': goc.name, 'tao_luc': '2026-11-15T09:00:00', 'trang_thai': 'da_luu', 'ma': MA,
                                              'thon': 'An Đức', 'mau': 'nnN', 'du_lieu': du_lieu}, ensure_ascii=False), encoding='utf-8')
    out, bc = chay('bc2', '--thong-bao', '--tb-ngay', '2026-11-25')
    chu = _chu(next(bc.glob('ThongBao_KetQua_*.docx')))
    assert 'Số: 7/TB-ĐKĐĐ' in chu and 'ngày 20 tháng 11 năm 2026' in chu, out[-1500:]
    assert 'NGUYỄN VĂN GIẢ, năm sinh: 1974' in chu and 'Sổ hộ khẩu giả' in chu and 'ngày 15/11/2026' in chu
    assert 'giữ số và ngày cũ' in out and '1 hồ sơ lấy thông tin từ đơn đã lưu' in out, out[-1500:]
    assert len(json.loads(TB.duong_dan().read_text(encoding='utf-8'))['cap']) == 1                # không cấp thêm
    kiem2 = json.loads(next(td['LOG'].glob(f'{next(bc.glob("*.xlsx")).stem}_kiem.json')).read_text(encoding='utf-8'))['thong_bao']
    assert kiem2['cap'] == [] and kiem2['giu_so'] == [{'nam': 2026, 'so': 7, 'ma': MA, 'ngay': '2026-11-20', 'phien': PHIEN}]   # máy chủ biết số đã giữ

    from trung_tam import bo_chay                                    # máy chủ dựng sổ số từ cap + giu_so, một số chỉ một mục

    class PhienGia:
        def execute(self, _):
            return [({'thong_bao': {'cap': [{'nam': 2026, 'so': 7, 'ma': MA}]}},), ({'thong_bao': kiem2},), ({},)]
    assert bo_chay.so_thong_bao(PhienGia(), 1) == [{'nam': 2026, 'so': 7, 'ma': MA}]
    assert bo_chay.so_thong_bao(type('P', (), {'execute': lambda s, _: [({'thong_bao': kiem2},)]})(), 1) == kiem2['giu_so']

    out, bc = chay('bc3')                                                                          # không cờ: không có thông báo
    assert '[7] Thông báo' not in out and not list(bc.glob('ThongBao_*'))


def test_buoc5_thong_bao_phien_gcn_khong_co(dia_ban_tam, monkeypatch, capsys):
    rows = [{'_ma_ho_so': 'CV 300012', 'C': 'DH 123456'}]
    assert TB.xuat(rows, dia_ban_tam.can_dia_ban()['DIA_BAN_DIR'] / 'BaoCao_ThuThap_OCR_x.xlsx') == (None, {'ho_so': 0})
    assert 'không có hồ sơ đơn ĐKĐĐ' in capsys.readouterr().out


def test_cli_tham_so_va_kho(dia_ban_tam, monkeypatch):
    for tham_so, cau in ((['--tb-ngay', '20/11/2026'], 'chỉ đi với --thong-bao'), (['--thong-bao', '--tb-ngay', '31/02/2026'], 'không hợp lệ'),
                         (['--thong-bao', '--tb-so-dau', '0'], 'phải từ 1')):
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', 'ddk_x', *tham_so])
        with pytest.raises(SystemExit):
            load_script('5_export_ocr_report.py').main()
    import kho
    monkeypatch.setattr(kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', 'ddk_x', '--thong-bao'])
    with pytest.raises(SystemExit, match='Thông báo kết quả đăng ký chưa chạy được trên kho Drive'):
        load_script('5_export_ocr_report.py').main()


def test_build_argv(dia_ban_tam, monkeypatch):
    _, a, _ = commands.build_argv(5, {'batch_id': 'ddk_an_duc', 'thong_bao': True, 'tb_so_dau': 12, 'tb_ngay': '2026-11-20'})
    assert a[-5:] == ['--thong-bao', '--tb-so-dau', '12', '--tb-ngay', '2026-11-20']
    _, a, _ = commands.build_argv(5, {'batch_id': 'ddk_an_duc', 'thong_bao': True})
    assert a[-1] == '--thong-bao' and '--tb-so-dau' not in a
    monkeypatch.setattr(commands, '_che_do_kho', lambda: 'drive')
    with pytest.raises(ValueError, match='chưa chạy được trên kho Drive'):
        commands.build_argv(5, {'batch_id': 'ddk_an_duc', 'thong_bao': True})
