"""Nút "Đẩy lên Drive" (D2 phía máy chủ): trung_tam/dong_bo_tdp.py với Drive giả lập — không chạm Drive thật."""

import hashlib
import io
import json

import openpyxl
import pytest
from trung_tam import dong_bo_tdp as DB

HEADER = ['STT', 'Tờ thửa', 'Trạng thái', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất',
          'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ', 'Diện tích', 'Mã loại đất',
          'Mã GCN', 'Ghi chú', 'In lại']


def _xlsx(trang_thai='', in_lai=''):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đất NN'
    ws.append([None] * 16)
    ws.append(HEADER)
    r = [None] * 16
    r[1], r[2], r[5], r[6], r[15] = '251_10', trang_thai or None, 251, 10, in_lai or None
    ws.append(r)
    ct = wb.create_sheet('Chi tiết')
    ct.append([None] * 16)
    ct.append(HEADER)
    r2 = [None] * 16
    r2[1], r2[2], r2[15] = '251_10', '=XLOOKUP(B3,\'Đất NN\'!B:B,\'Đất NN\'!C:C)', '=XLOOKUP(B3,\'Đất NN\'!B:B,\'Đất NN\'!P:P)'
    ct.append(r2)
    dem = io.BytesIO()
    wb.save(dem)
    return dem.getvalue()


class DriveGia:
    def __init__(self, noi_dung, can_edit=True):
        self.noi_dung, self.can_edit, self.da_upload = noi_dung, can_edit, 0

    def thong_tin(self, drive_id):
        return {'modifiedTime': '2026-12-15T14:00:00Z', 'md5Checksum': hashlib.md5(self.noi_dung).hexdigest(),
                'capabilities': {'canEdit': self.can_edit}}

    def tai(self, drive_id):
        return self.noi_dung

    def cap_nhat(self, drive_id, noi_dung):
        self.da_upload += 1
        self.noi_dung = noi_dung
        return {'modifiedTime': '2026-12-15T14:05:00Z', 'md5Checksum': hashlib.md5(noi_dung).hexdigest()}


PHIA = {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn', 'In lại': 'đã in'}}


def test_thu_chi_doc_va_tra_diff_kem_ma_ke_hoach(tmp_path):
    drive = DriveGia(_xlsx())
    kq = DB.thu_day_drive('Mỏ Thổ', PHIA, drive=drive, thu_muc=tmp_path)
    assert kq['se_ghi'] == 2 and kq['ma_ke_hoach'] and drive.da_upload == 0
    assert [(x['cot'], x['phia_csdl']) for x in kq['chi_tiet_ghi']] == [('Trạng thái', 'đã thu đơn'), ('In lại', 'đã in')]


def test_ghi_upload_kiem_chung_luu_moc_va_sao_luu(tmp_path):
    drive = DriveGia(_xlsx())
    thu = DB.thu_day_drive('Mỏ Thổ', PHIA, drive=drive, thu_muc=tmp_path)
    kq = DB.ghi_day_drive('Mỏ Thổ', PHIA, thu['ma_ke_hoach'], drive=drive, thu_muc=tmp_path)
    assert kq['da_ghi'] == 2 and drive.da_upload == 1 and kq['md5_truoc'] != kq['md5_sau']
    assert kq['o_lookup_chi_tiet'] == 2                       # Chi tiết còn công thức lookup
    moc = json.loads((tmp_path / 'moc-mo-tho.json').read_text(encoding='utf-8'))
    assert moc['o']['Mỏ Thổ|251_10|Trạng thái'] == 'đã thu đơn'
    assert list((tmp_path / 'sao-luu').glob('*.xlsx'))        # sao lưu trước ghi
    sheet = DB.doc_sheet_tdp(drive.noi_dung)
    assert sheet['251_10'][0]['o']['Trạng thái']['gia_tri'] == 'đã thu đơn'


def test_sheet_doi_sau_luot_thu_thi_dung_khong_ghi(tmp_path):
    drive = DriveGia(_xlsx())
    thu = DB.thu_day_drive('Mỏ Thổ', PHIA, drive=drive, thu_muc=tmp_path)
    drive.noi_dung = _xlsx(trang_thai='bán')                  # Hiệp sửa sheet sau lượt thử
    with pytest.raises(DB.DongBoLoi) as e:
        DB.ghi_day_drive('Mỏ Thổ', PHIA, thu['ma_ke_hoach'], drive=drive, thu_muc=tmp_path)
    assert e.value.status == 409 and drive.da_upload == 0
    assert not (tmp_path / 'moc-mo-tho.json').exists()


def test_khong_quyen_sua_thi_bao_ro(tmp_path):
    with pytest.raises(DB.DongBoLoi) as e:
        DB.thu_day_drive('Mỏ Thổ', PHIA, drive=DriveGia(_xlsx(), can_edit=False), thu_muc=tmp_path)
    assert e.value.status == 403 and 'Editor' in e.value.cau


def test_tdp_chua_anh_xa_va_khoa_tdp(tmp_path):
    with pytest.raises(DB.DongBoLoi) as e:
        DB.thu_day_drive('Đức Liễn', {}, drive=DriveGia(_xlsx()), thu_muc=tmp_path)
    assert e.value.status == 422
    khoa = DB._khoa_tdp('Mỏ Thổ')
    khoa.acquire()
    try:
        with pytest.raises(DB.DongBoLoi) as e:
            DB.thu_day_drive('Mỏ Thổ', PHIA, drive=DriveGia(_xlsx()), thu_muc=tmp_path)
        assert e.value.status == 409
    finally:
        khoa.release()


def test_khong_co_o_nao_can_ghi_thi_khong_upload(tmp_path):
    drive = DriveGia(_xlsx(trang_thai='đã thu đơn', in_lai='đã in'))
    thu = DB.thu_day_drive('Mỏ Thổ', PHIA, drive=drive, thu_muc=tmp_path)
    assert thu['se_ghi'] == 0 and thu['giong_nhau'] == 2
    kq = DB.ghi_day_drive('Mỏ Thổ', PHIA, thu['ma_ke_hoach'], drive=drive, thu_muc=tmp_path)
    assert kq['da_ghi'] == 0 and drive.da_upload == 0


# ------------------------------------------------------------------ kéo sheet → CSDL (hai chiều 17/12/2026)
DAY_DU = {'251_10': {'Trạng thái đơn': '', 'In lại': ''}}


def test_keo_sheet_sua_tay_ve_csdl_theo_moc():
    sheet = DB.doc_sheet_tdp(_xlsx(trang_thai='đã thu đơn', in_lai='chưa in'))
    moc = {'o': {'Mỏ Thổ|251_10|Trạng thái': '', 'Mỏ Thổ|251_10|In lại': ''}}
    kh = DB.ke_hoach_keo_sheet('Mỏ Thổ', DAY_DU, sheet, moc)
    assert [(x['cot_csdl'], x['tren_sheet']) for x in kh['se_keo']] == [
        ('Trạng thái đơn', 'đã thu đơn'), ('In lại', 'chưa in')]
    assert not kh['xung_dot']


def test_keo_chua_moc_csdl_trong_thi_lay_sheet_ca_hai_co_gia_tri_thi_db_thang():
    sheet = DB.doc_sheet_tdp(_xlsx(trang_thai='đã thu đơn'))
    kh = DB.ke_hoach_keo_sheet('Mỏ Thổ', DAY_DU, sheet, None)
    assert [x['tren_sheet'] for x in kh['se_keo']] == ['đã thu đơn']
    kh2 = DB.ke_hoach_keo_sheet('Mỏ Thổ', {'251_10': {'Trạng thái đơn': 'bán', 'In lại': ''}}, sheet, None)
    assert not kh2['se_keo'] and len(kh2['xung_dot']) == 1


def test_keo_ca_hai_cung_sua_thi_xung_dot_csdl_doi_sheet_nguyen_thi_khong_keo():
    sheet = DB.doc_sheet_tdp(_xlsx(trang_thai='đã thu hồi'))
    moc = {'o': {'Mỏ Thổ|251_10|Trạng thái': 'đã kiểm, chưa ký'}}
    kh = DB.ke_hoach_keo_sheet('Mỏ Thổ', {'251_10': {'Trạng thái đơn': 'đã thu đơn', 'In lại': ''}}, sheet, moc)
    assert not kh['se_keo'] and len(kh['xung_dot']) == 1
    sheet2 = DB.doc_sheet_tdp(_xlsx(trang_thai='đã kiểm, chưa ký'))
    kh2 = DB.ke_hoach_keo_sheet('Mỏ Thổ', {'251_10': {'Trạng thái đơn': 'đã thu đơn', 'In lại': ''}}, sheet2, moc)
    assert not kh2['se_keo'] and not kh2['xung_dot']      # chỉ CSDL đổi → lượt đẩy lo
