"""Đóng gói hai bộ, đối chiếu Excel địa chính, sửa tên theo nội dung (skill OCR Việt Yên)."""
import sys
import zipfile
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ocr import ban_giao_hai_bo, ingest  # noqa: E402


def _excel_dc(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    # cột mã ở N như Thiết Sơn: dò theo tiêu đề, không cố định cột
    ws['A1'], ws['B1'], ws['C1'], ws['N1'] = 'Tờ BĐĐC 2 cấp', 'Thửa BĐĐC 2 cấp', 'Diện tích', 'Số phát hành GCN'
    ws.append([345, 249, 473.5] + [None] * 10 + ['CI 540241'])
    ws.append([345, 250, 100.0] + [None] * 10 + ['CI 540241'])
    p = tmp_path / 'dc.xlsx'
    wb.save(p)
    return p


def test_doi_chieu_excel_dia_chinh(tmp_path):
    rows = [{'C': 'CI540241', '_ma_ho_so': 'CI540241', 'AA': 473.5, 'V': '', 'W': '', '_issues': []},
            {'C': 'XX 999999', '_ma_ho_so': 'XX 999999', 'AA': 10, 'V': '1', 'W': '2', '_issues': []},
            {'C': 'CI 540241', '_ma_ho_so': 'CI 540241', 'AA': 999, 'V': '345', 'W': '999', '_issues': []}]
    kq = ban_giao_hai_bo.doi_chieu_excel_dia_chinh(rows, _excel_dc(tmp_path))
    assert rows[0]['V'] == 345 and rows[0]['W'] == 249 and kq['dien_vw'] == 1 and kq['khop'] == 1
    assert 'MA_KHONG_KHOP' in rows[1]['_nhan_loi']
    assert 'CHENH_SO_THUA' in rows[2]['_nhan_loi']


def test_sua_ten_theo_noi_dung():
    muc = [{'ten_file': 'CI540241-GCN_550e8400-e29b-41d4-a716-446655440000.pdf', 'loai_ruot': 'CCCD',
            'ma_doc': 'CI 540241', 'sha256': 'a'},
           {'ten_file': 'CI540241-GT.pdf', 'loai_ruot': 'GT', 'ma_doc': 'CI 540241', 'sha256': 'b'},
           {'ten_file': 'ZZ1-GCN.pdf', 'loai_ruot': 'GCN', 'ma_doc': 'ZZ 111111', 'sha256': 'c'}]
    kh = ingest.ke_hoach_sua_ten_theo_noi_dung(muc, ma_excel={'CI540241'})
    assert kh[0]['ten_moi'] == 'CI 540241-GT.pdf' and 'CCCD' in kh[0]['ly_do']
    assert '_CAN_SOAT_1' in kh[1]['ten_moi']
    assert kh[2]['ten_moi'] is None and kh[2]['can_soat']


def test_dong_goi_hai_bo(tmp_path):
    mau = Path(__file__).resolve().parents[1] / 'data/templates/excel'
    templates = list(mau.glob('*.xlsx')) if mau.exists() else []
    if not templates:
        pytest.skip('không có mẫu BIEU 01 trong repo')
    pdf = tmp_path / 'CI540241-GCN.pdf'
    pdf.write_bytes(b'%PDF-1.4 fake')
    rows = [{'C': 'CI 540241', 'H': 'Nguyễn Văn A', '_ma_ho_so': 'CI540241', '_issues': []}]
    chua = [{'C': '', 'H': 'Nguyễn Văn B', '_ma_ho_so': 'BB1', '_ly_do_chua_dat': 'thiếu C', '_issues': []}]
    kq = ban_giao_hai_bo.dong_goi_hai_bo(templates[0], rows, chua, {'CI540241': [pdf]}, tmp_path / 'bg', 'BaoCao')
    wb = openpyxl.load_workbook(kq['DAT']['xlsx'])
    assert wb.sheetnames == ['BIEU 01']
    with zipfile.ZipFile(tmp_path / 'bg/BaoCao_DAT_PDF.zip') as z:
        assert z.namelist() == ['CI540241/CI540241-GCN.pdf']
    assert 'thiếu C' in (tmp_path / 'bg/BaoCao_CHUA_CHUAN_loi.txt').read_text(encoding='utf-8')
