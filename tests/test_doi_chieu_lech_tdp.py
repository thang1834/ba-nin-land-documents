"""Đối chiếu khô lệch Chi tiết ↔ sheet phụ Đất ở/Đất NN (#1079) — dữ liệu giả, khuôn kiểu Mỏ Thổ.

Mỏ Thổ 20/12/2026: Chi tiết Trạng thái/Ghi chú/In lại là giá trị cố định (C/O/P), Thông tin chủ
(J) là ArrayFormula tra sheet Quy chủ — fixture giữ đúng bố cục cột đó, không dữ liệu thật.
"""

import csv
import json
import re
import zipfile
from xml.sax.saxutils import escape

import openpyxl
from openpyxl.worksheet.formula import ArrayFormula

from trung_tam.doi_chieu_lech_tdp import doi_chieu

# 16 cột A–P: C Trạng thái, J Thông tin chủ, O Ghi chú, P In lại (bố cục Mỏ Thổ).
TIEU_DE = ['STT', 'Tờ thửa', 'Trạng thái', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất',
           'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
           'Diện tích (m²)', 'Mã loại đất', 'Mã GCN', 'Ghi chú', 'In lại']
SHEET = ('Chi tiết', 'Đất ở', 'Đất NN')


def _dong(to, thua, chu='Chủ Giả', trang_thai='', ghi_chu='', in_lai='', ma_loai_dat='LUC'):
    return [None, f'{to}_{thua}', trang_thai, 'Việt Yên', 'Xã Giả', to, thua, to, thua, chu,
            'Thôn Giả', 100.0, ma_loai_dat, '', ghi_chu, in_lai]


def _file(tmp_path, chi_tiet=(), dat_o=(), dat_nn=()):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for ten, dong in zip(SHEET, (chi_tiet, dat_o, dat_nn), strict=True):
        ws = wb.create_sheet(ten)
        ws.append([''] * len(TIEU_DE))
        ws.append(TIEU_DE)
        for d in dong:
            ws.append(d)
    p = tmp_path / 'TDP_Gia.xlsx'
    wb.save(p)
    return p


def _gan_gia_tri_luu(p, gia_tri):
    """Gắn giá trị đã lưu cho ô công thức {(sheet, ô): giá trị} như file Excel/Sheets đã tính xong.

    openpyxl ghi công thức không kèm giá trị lưu; vá XML trong zip để mô phỏng file thật tải từ Drive.
    """
    ra = p.with_name('TDP_Gia_luu.xlsx')
    with zipfile.ZipFile(p) as zin, zipfile.ZipFile(ra, 'w', zipfile.ZIP_DEFLATED) as zout:
        for muc in zin.infolist():
            du_lieu = zin.read(muc.filename)
            m = re.fullmatch(r'xl/worksheets/sheet(\d+)\.xml', muc.filename)
            if m:
                ten_sheet = SHEET[int(m.group(1)) - 1]
                xml = du_lieu.decode('utf-8')
                for (sheet, o), v in gia_tri.items():
                    if sheet != ten_sheet:
                        continue
                    xml, n = re.subn(rf'<c r="{o}"[^>]*>(<f[^>]*>.*?</f>)(?:<v\s*/>|<v>.*?</v>)</c>',
                                     rf'<c r="{o}" t="str">\1<v>{escape(v)}</v></c>', xml)
                    assert n == 1, f'không vá được ô {sheet}!{o}'
                du_lieu = xml.encode('utf-8')
            zout.writestr(muc, du_lieu)
    return ra


def test_lech_bon_cot_phan_loai_theo_cot_va_sheet(tmp_path):
    dat_o = [_dong(251, 10, chu='Chủ A', trang_thai='đã thu đơn', in_lai='đã in', ma_loai_dat='ONT')]
    dat_nn = [_dong(252, 20, chu='Chủ B', in_lai='chưa in'),
              _dong(252, 21, chu='Chủ D', trang_thai='đã thu đơn')]
    chi_tiet = [_dong(251, 10, chu='Chủ A', trang_thai='đã scan gcn', ghi_chu='Không biết',
                      in_lai='đã in', ma_loai_dat='ONT'),                      # lệch Trạng thái + Ghi chú
                _dong(252, 20, chu='Chủ C', in_lai='đã in'),                  # lệch chủ tĩnh + In lại
                _dong(252, 21, chu='  Chủ D  ', trang_thai='đã thu đơn')]     # khoảng trắng thừa: khớp
    bc = doi_chieu(_file(tmp_path, chi_tiet, dat_o, dat_nn))
    assert not bc['ok'] and bc['loi_cau_truc'] == [] and bc['canh_bao'] == []
    tk = bc['thong_ke']
    assert (tk['o_lech'], tk['thua_lech'], tk['thua_doi_chieu']) == (4, 2, 3)
    assert tk['lech_theo_cot'] == {'Trạng thái': 1, 'Ghi chú': 1, 'In lại': 1, 'Thông tin chủ': 1}
    assert tk['lech_theo_sheet_nguon'] == {'Đất ở': 2, 'Đất NN': 2}
    assert tk['lech_theo_cot_va_sheet']['Ghi chú'] == {'Đất ở': 1, 'Đất NN': 0}
    lech_chu = next(x for x in bc['lech'] if x['cot'] == 'Thông tin chủ')
    assert lech_chu == {'ma': '252_20', 'cot': 'Thông tin chủ', 'sheet_nguon': 'Đất NN',
                        'ma_loai_dat': 'LUC', 'gia_tri_chi_tiet': 'Chủ C', 'gia_tri_nguon': 'Chủ B',
                        'dang_chi_tiet': 'tinh', 'dang_nguon': 'tinh',
                        'dong_chi_tiet': 4, 'dong_nguon': 3}


def test_chu_cong_thuc_doc_gia_tri_luu_va_chu_tinh_lan(tmp_path):
    dat_o = [_dong(251, 10, chu='Chủ A', trang_thai='')]
    dat_nn = [_dong(252, 20, chu='Chủ B', in_lai='chưa in')]
    d1 = _dong(251, 10, chu='Chủ A')
    d1[9] = ArrayFormula('J3', 'INDEX(QuyChu,MATCH(1,1,0))')    # chủ tra Quy chủ, giá trị lưu khớp nguồn
    d1[2] = "='Đất ở'!C3"                                       # Trạng thái công thức, giá trị lưu lệch nguồn
    d2 = _dong(252, 20, chu='Chủ B')                            # chủ tĩnh khớp, nhưng dòng khác dùng công thức
    d2[15] = "='Đất NN'!P3"                                     # In lại công thức chưa có giá trị lưu
    p = _gan_gia_tri_luu(_file(tmp_path, [d1, d2], dat_o, dat_nn),
                         {('Chi tiết', 'J3'): 'Chủ A', ('Chi tiết', 'C3'): 'đã in'})
    bc = doi_chieu(p)
    assert [(x['ma'], x['cot'], x['dang_chi_tiet'], x['gia_tri_chi_tiet']) for x in bc['lech']] == \
        [('251_10', 'Trạng thái', 'cong_thuc', 'đã in')]
    canh_bao = {x['loai']: x for x in bc['canh_bao']}
    assert canh_bao['chu_tinh']['ma'] == ['252_20']
    assert canh_bao['khong_doc_duoc_gia_tri']['muc'] == [
        {'ma': '252_20', 'cot': 'In lại', 'sheet_nguon': 'Đất NN', 'phia': 'chi_tiet'}]
    assert not bc['ok']                                          # còn 1 ô lệch thật


def test_trung_thieu_thua_va_dong_hong_khong_crash(tmp_path):
    dat_o = [_dong(260, 3), _dong(261, 1), _dong(262, 1)]
    dat_nn = [_dong(260, 1), _dong(260, 1),                      # trùng trong sheet
              _dong(260, 2),                                     # thiếu ở Chi tiết
              _dong(262, 1),                                     # trùng giữa Đất ở / Đất NN
              ['TDP CŨ: GIẢ'],                                   # dòng ngăn mục: bỏ qua
              _dong(260, 'x'),                                   # thửa không phải số: dòng hỏng
              _dong('', 5)]                                      # thiếu tờ: dòng hỏng
    chi_tiet = [_dong(260, 3), _dong(260, 4),                    # 260_4 thừa ở Chi tiết
                _dong(260, 1), _dong(262, 1),                    # nguồn trùng: đã lỗi riêng, không báo thừa chồng
                _dong(261, 1), _dong(261, 1)]                    # trùng ở Chi tiết: không báo thiếu chồng
    bc = doi_chieu(_file(tmp_path, chi_tiet, dat_o, dat_nn))
    assert not bc['ok'] and bc['lech'] == []                     # thửa sạch duy nhất 260_3 khớp
    loi = {(x['loai'], x['ma']) for x in bc['loi_cau_truc'] if isinstance(x.get('ma'), str)}
    assert {('ma_trung', '260_1'), ('ma_trung', '261_1'), ('ma_trung_giua_sheet_nguon', '262_1')} <= loi
    theo_loai = {x['loai']: x for x in bc['loi_cau_truc'] if x['loai'] in ('thieu_o_chi_tiet', 'thua_o_chi_tiet')}
    assert theo_loai['thieu_o_chi_tiet']['ma'] == ['260_2']
    assert theo_loai['thua_o_chi_tiet']['ma'] == ['260_4']
    hong = [(x['sheet'], x['to'], x['thua']) for x in bc['loi_cau_truc'] if x['loai'] == 'dong_hong']
    assert hong == [('Đất NN', '260', 'x'), ('Đất NN', '', '5')]
    assert bc['thong_ke']['dong_hong'] == 2
    assert bc['thong_ke']['dong_bo_qua']['Đất NN'] == 1


def test_thieu_sheet_va_cot(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Chi tiết'
    ws.append([''] * len(TIEU_DE))
    ws.append([t if t != 'Ghi chú' else 'Ghi chu' for t in TIEU_DE])   # thiếu cột Ghi chú đúng tiêu đề
    ws.append(_dong(251, 10))
    p = tmp_path / 'hong.xlsx'
    wb.save(p)
    bc = doi_chieu(p)
    assert not bc['ok'] and bc['lech'] == []
    loi = {x['loai']: x for x in bc['loi_cau_truc']}
    assert loi['thieu_sheet']['sheet'] == ['Đất ở', 'Đất NN']
    assert loi['thieu_cot'] == {'loai': 'thieu_cot', 'sheet': 'Chi tiết', 'cot': ['Ghi chú']}


def test_phan_biet_hoa_thuong_gia_tri(tmp_path):
    bc = doi_chieu(_file(tmp_path, [_dong(251, 10, in_lai='Đã in')], [],
                         [_dong(251, 10, in_lai='đã in')]))
    assert [(x['ma'], x['cot']) for x in bc['lech']] == [('251_10', 'In lại')]


def test_cli_ma_thoat_csv_json_va_an_gia_tri(tmp_path, capsys):
    from scripts.doi_chieu_lech_tdp import main
    p = _file(tmp_path, [_dong(251, 10, chu='Chủ Bí Mật', ghi_chu='Không biết')], [],
              [_dong(251, 10, chu='Chủ Khác')])
    csv_ra, json_ra = tmp_path / 'lech.csv', tmp_path / 'bao-cao.json'
    assert main([str(p), '--csv', str(csv_ra), '--bao-cao', str(json_ra)]) == 1
    out = capsys.readouterr().out
    assert 'DRY-RUN' in out and 'LỆCH 251_10 · Ghi chú' in out and 'CÓ LỆCH' in out
    dong_csv = list(csv.DictReader(csv_ra.open(encoding='utf-8-sig')))
    assert [(d['ma'], d['cot'], d['gia_tri_chi_tiet']) for d in dong_csv] == [
        ('251_10', 'Ghi chú', 'Không biết'), ('251_10', 'Thông tin chủ', 'Chủ Bí Mật')]
    bc = json.loads(json_ra.read_text(encoding='utf-8'))
    assert not bc['ok'] and bc['thong_ke']['o_lech'] == 2

    assert main([str(p), '--csv', str(csv_ra), '--bao-cao', str(json_ra), '--an-gia-tri']) == 1
    out = capsys.readouterr().out
    assert 'Chủ Bí Mật' not in out and 'Không biết' not in out and '•••' in out
    assert 'Chủ Bí Mật' not in csv_ra.read_text(encoding='utf-8-sig')
    assert 'Chủ Bí Mật' not in json_ra.read_text(encoding='utf-8')

    khop = _file(tmp_path, [_dong(251, 10)], [], [_dong(251, 10)])
    assert main([str(khop)]) == 0
    assert 'KHÔNG LỆCH' in capsys.readouterr().out
    assert main([str(tmp_path / 'khong-co.xlsx')]) == 2
