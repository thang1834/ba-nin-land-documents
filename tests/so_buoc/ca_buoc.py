"""Danh sách ca so của Bước 1, 2, 4 (--chi-tao-ra-soat), 5 và báo cáo ngày trên cây dữ liệu giả (du_lieu_gia.py). Thêm ca: README.md.

Ca(tên, lệnh): lệnh = [(bước, [tham số…])…] chạy lần lượt; tham số mở đầu '{db}' = thư mục địa bàn, '{goc}' = gốc dữ liệu của lượt chạy.
chuan_bi(thư mục data): sửa cây trước khi chạy. lo: cần LibreOffice thật (mặc định không: cả hai bản chạy với BANIN_KHONG_LIBREOFFICE=1).
khoa: file (tính từ data/) giữ mở như Excel trong lúc chạy — chỉ Windows. giua(thư mục data): sửa cây giữa hai lệnh liền nhau của ca (cả hai
bản như nhau)."""

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

import openpyxl

import du_lieu_gia as D

dung = D.dung
BUOC = ('1', '2', '4', '5', 'ngay')
X = '{db}/dau_vao/excel/'
XA = Path('tinh_gia/xa_thu')


@dataclass
class Ca:
    ten: str
    lenh: list
    chuan_bi: Optional[Callable] = None
    lo: bool = False
    khoa: str = ''
    dia_ban: str = D.XA
    env: dict = field(default_factory=dict)
    giua: Optional[Callable] = None

    @property
    def buoc(self):
        return self.lenh[0][0]

    @property
    def bo_qua(self):
        """Đầu tên thư mục của cây mẫu mà ca không đọc (Bước 1, 2 không đọc phiên OCR) — khỏi sao."""
        return ('ocr_', 'ddk_', 'loi_', 'mau_cu', 'nhap_don') if {b for b, _ in self.lenh} <= {'1', '2'} else ()


CA = []


def them(ten, *lenh, **kw):
    """lenh: 'buoc tham số…' dạng danh sách [buoc, …] hoặc một chuỗi cách bằng dấu |."""
    CA.append(Ca(ten, [(x.split('|')[0], [t for t in x.split('|')[1:] if t]) for x in lenh], **kw))


def chon(buoc=None, chu=None, nhanh=False):
    return [c for c in CA if (not buoc or c.buoc in buoc) and (not chu or any(x in c.ten for x in chu)) and not (nhanh and c.lo)
            and not (c.khoa and os.name != 'nt')]


# ---------------------------------------------------------------- sửa cây dữ liệu
def xa(f):
    """Hàm nhận thư mục địa bàn chính → chuan_bi; sau khi sửa đặt lại giờ file."""
    def chay(data):
        f(data / XA)
        D.dat_gio(data)
    return chay


def noi(*ham):
    return lambda db: [h(db) for h in ham]


def xoa(*duong):
    def f(db):
        for d in duong:
            p = db / d
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    return f


def thay_json(ten, **kw):
    """Đổi khóa của một file JSON của địa bàn (None = bỏ khóa)."""
    def f(db):
        d = json.loads((db / ten).read_text(encoding='utf-8'))
        for k, v in kw.items():
            d.pop(k, None) if v is None else d.__setitem__(k, v)
        D.write_json(db / ten, d)
    return f


def hong(ten, nd=b'hong'):
    def f(db):
        (db / ten).parent.mkdir(parents=True, exist_ok=True)
        (db / ten).write_bytes(nd)
    return f


def sua_xlsx(ten, f):
    def g(db):
        wb = openpyxl.load_workbook(db / ten)
        f(wb)
        wb.save(db / ten)
    return g


SO = 'theo_doi/THEO_DOI_GCN.xlsx'
KHONG_SO = xoa('theo_doi')

# ================================================================ Bước 1
P1 = f'1|--moi|{X}TDP An Phú_1.xlsx'
DXL = f'|--da-xu-ly|{X}Da xu ly.xlsx'
them('b1_day_du', f'{P1}|--cu|{X}Thôn Bình An (1).xlsx{DXL}|--dot|thu|--tdp|  An   Phú ')
them('b1_mot_file_nhat_ky', f'{P1}|--dot|thu', chuan_bi=xa(D.nhat_ky))
them('b1_nhat_ky_thieu_nhieu', f'{P1}|--phien|thu', chuan_bi=xa(lambda db: D.nhat_ky(db, [('2026-11-19 12:00:00', '', 'x', f'600_{i}', 'Tên chủ', '', 'A') for i in range(25)])))
them('b1_nhat_ky_hong', f'{P1}|--dot|thu', chuan_bi=xa(hong('ban_do/nhat_ky_quy_chu.xlsx')))
them('b1_nhat_ky_sai_sheet', f'{P1}|--dot|thu', chuan_bi=xa(lambda db: (D.nhat_ky(db), sua_xlsx('ban_do/nhat_ky_quy_chu.xlsx', lambda wb: setattr(wb.active, 'title', 'X'))(db))))
them('b1_nhat_ky_khong_doi', f'{P1}|--dot|thu', chuan_bi=xa(lambda db: (D.nhat_ky(db), sua_xlsx('ban_do/nhat_ky_quy_chu.xlsx', lambda wb: wb.active.delete_rows(2, 99))(db))))
them('b1_ghi_de_ket_qua_cu', f'{P1}|--dot|b1_an_phu')
them('b1_khong_cot_thu_hoi', f'1|--moi|{X}Khu phố 12.xlsx|--dot|thu')
them('b1_cu_truoc_cu_khong_ten_chu', f'1|--moi|{X}Thôn Bình An (1).xlsx|--cu|{X}TDP An Phú_1.xlsx|--run-id|thu|--da-xu-ly|{X}Da xu ly.xlsx|--da-xu-ly-sheet|Biểu cũ')
them('b1_file_rong', f'1|--moi|{X}TDP Rỗng.xlsx|--dot|thu')
them('b1_roi_buoc_2_moi', f'{P1}{DXL}|--dot|thu|--roi-buoc-2', chuan_bi=xa(KHONG_SO))
them('b1_roi_buoc_2_co_so', f'{P1}|--dot|thu|--roi-buoc-2|--dia-ban|{D.XA}')
them('b1_roi_buoc_2_loi', f'{P1}|--dot|thu|--roi-buoc-2', chuan_bi=xa(sua_xlsx(SO, lambda wb: setattr(wb['THEO DÕI'], 'title', 'Đổi tên'))))
them('b1_thu_muc_rieng', f'{P1}|--out-dir|{{goc}}/ra|--log-dir|{{goc}}/log')
them('b1_thu_muc_rieng_mot', f'{P1}|--out-dir|{{goc}}/ra')
them('b1_khong_tham_so', '1')
them('b1_loc_chu_khong_tach', f'{P1}|--loc-chu|co_chu')
them('b1_loc_chu_la', f'{P1}|--loc-chu|xx')
them('b1_roi_buoc_2_cung_tach', '1|--tach-theo-thon|--roi-buoc-2')
them('b1_tham_so_la', f'{P1}|--khong-co')
them('b1_khong_suy_tdp', f'1|--moi|{X}1.xlsx|--dot|thu')
them('b1_thieu_cot', f'1|--moi|{X}TDP Thiếu cột.xlsx|--dot|thu')
them('b1_khong_co_file', f'1|--moi|{X}TDP Không có.xlsx|--dot|thu')
them('b1_file_hong', f'1|--moi|{X}TDP Hỏng.xlsx|--dot|thu')
them('b1_da_xu_ly_sai_sheet', f'{P1}{DXL}|--da-xu-ly-sheet|Không có|--dot|thu')
them('b1_da_xu_ly_thieu_cot', f'{P1}{DXL}|--da-xu-ly-sheet|Thiếu|--dot|thu')
them('b1_da_xu_ly_mat_file', f'{P1}|--da-xu-ly|{X}Mất.xlsx|--dot|thu')
them('b1_ma_phien_sai', f'{P1}|--dot|29/10')
them('b1_ma_phien_trong', f'{P1}|--dot|...')
them('b1_dia_ban_sai', f'{P1}|--dot|thu|--dia-ban|Bắc Ninh')
them('b1_chua_chon_dia_ban', f'{P1}|--dot|thu', chuan_bi=lambda data: (data / 'cau_hinh.json').unlink())
them('b1_dia_ban_khac', f'{P1}|--dot|thu|--dia-ban|{D.PHUONG}')
them('b1_can_lo_khong_co', f'1|--moi|{X}TDP Công thức.xlsx|--dot|thu')
them('b1_fods_khong_lo', f'1|--moi|{X}TDP Cẩm Giả.fods|--dot|thu')
them('b1_lo_cong_thuc', f'1|--moi|{X}TDP Công thức.xlsx|--cu|{X}TDP Cẩm Giả.fods|--dot|thu', lo=True)

TACH = '1|--tach-theo-thon|--dot|b1_an_phu'
them('b1_tach', TACH)
them('b1_tach_sau_buoc_1', f'{P1}|--cu|{X}Thôn Bình An (1).xlsx|--dot|thu', '1|--tach-theo-thon|--dot|thu', '1|--tach-theo-thon-cu|--dot|thu|--loc-chu|can_quy_chu')
them('b1_tach_co_chu', TACH + '|--loc-chu|co_chu')
them('b1_tach_can_quy_chu', TACH + '|--loc-chu|can_quy_chu')
them('b1_tach_cu', '1|--tach-theo-thon-cu|--dot|b1_an_phu')
them('b1_tach_cu_co_chu', '1|--tach-theo-thon-cu|--dot|b1_an_phu|--loc-chu|co_chu')
them('b1_tach_cu_tat_ca', '1|--tach-theo-thon-cu|--tach-theo-thon|--dot|b1_an_phu|--loc-chu|tat_ca')
them('b1_tach_khong_co_phien', '1|--tach-theo-thon|--dot|khong_co')
them('b1_tach_chua_khai_to', TACH, chuan_bi=xa(thay_json('thon.json', to_ban_do={})))
them('b1_tach_chua_khai_thon_cu', '1|--tach-theo-thon-cu|--dot|b1_an_phu', chuan_bi=xa(thay_json('thon.json', thon_cu=None)))
them('b1_tach_khong_3_cap', TACH, chuan_bi=xa(lambda db: D.phien_b1(db, 'b1_an_phu', cot=[c for c in D.COT_PL if '(3 cấp)' not in c and c != 'Tên chủ'])))
them('b1_tach_khong_cot_chu', TACH + '|--loc-chu|can_quy_chu', chuan_bi=xa(lambda db: D.phien_b1(db, 'b1_an_phu', cot=['STT', 'Mã tờ-thửa', 'Số tờ bản đồ', 'Diện tích', 'Mã loại đất'])))
them('b1_tach_it_thua', TACH, chuan_bi=xa(lambda db: D.phien_b1(db, 'b1_an_phu', {'Đất ở - Có chủ': [D.pl('101_1', chu='A')]}, sheets=('Đất ở - Có chủ',))))
them('b1_tach_dich_dang_mo', TACH, '1|--tach-theo-thon|--dot|b1_an_phu', chuan_bi=xa(hong('dot/b1_an_phu/phan_loai/theo_thon/An Phú phân loại đất.xlsx', b'cu')),
     khoa='tinh_gia/xa_thu/dot/b1_an_phu/phan_loai/theo_thon/An Phú phân loại đất.xlsx')
them('b1_dich_dang_mo', f'{P1}|--dot|b1_an_phu', khoa='tinh_gia/xa_thu/dot/b1_an_phu/phan_loai/PHAN_LOAI_DAT.xlsx')

# ================================================================ Bước 2
P2 = '2|--input|{db}/dot/b1_an_phu/phan_loai/PHAN_LOAI_DAT.xlsx'


def phan_loai(theo_sheet=None, **kw):
    return xa(lambda db: D.phien_b1(db, 'b1_an_phu', theo_sheet, **kw))


them('b2_tao_moi', P2, chuan_bi=xa(KHONG_SO))
them('b2_cap_nhat', P2)
them('b2_hai_luot', P2, P2, chuan_bi=xa(KHONG_SO))
them('b2_so_cu_1', P2, chuan_bi=xa(lambda db: D.so_cu(db, 1)))
them('b2_so_cu_2', P2, chuan_bi=xa(lambda db: D.so_cu(db, 2)))
them('b2_so_cu_khong_du_lieu', P2, chuan_bi=xa(noi(lambda db: D.so_cu(db, 1), sua_xlsx(SO, lambda wb: wb.active.delete_rows(2, 9)))))
them('b2_dong_ocr_trong_theo_doi', P2, chuan_bi=xa(noi(sua_xlsx(SO, lambda wb: (wb['THEO DÕI'].append([c.value for c in wb['HỒ SƠ OCR'][2]]), wb.remove(wb['HỒ SƠ OCR']))))))
them('b2_khong_sheet_dien', P2, chuan_bi=phan_loai(sheets=D.SHEET_B1[:5]))
them('b2_thieu_sheet', P2, chuan_bi=phan_loai(sheets=('TỔNG HỢP', 'NN - Có chủ')))
them('b2_khong_sheet_nao', P2, chuan_bi=phan_loai(sheets=('TỔNG HỢP',)))
them('b2_thieu_cot', P2, chuan_bi=phan_loai(cot=[c for c in D.COT_PL if c != 'Diện tích']))
them('b2_khong_3_cap', P2, chuan_bi=phan_loai(cot=[c for c in D.COT_PL if '(3 cấp)' not in c]))
them('b2_so_rong', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: wb['THEO DÕI'].delete_rows(2, 99))))
them('b2_so_mat_sheet', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: setattr(wb['THEO DÕI'], 'title', 'X'))))
them('b2_so_mat_cot', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: setattr(wb['THEO DÕI']['B1'], 'value', 'Mã'))))
them('b2_so_mat_cot_ca_hai', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: (setattr(wb['THEO DÕI']['B1'], 'value', 'Mã'), wb.remove(wb['HỒ SƠ OCR'])))))
them('b2_so_hong', P2, chuan_bi=xa(hong(SO)))
them('b2_nguon_khong_co', '2|--input|{db}/khong_co.xlsx')
them('b2_tracker_rieng', P2 + '|--tracker|{goc}/so/rieng.xlsx', P2 + '|--tracker|{goc}/so/rieng.xlsx')
them('b2_khong_tham_so', '2')
them('b2_nguon_buoc_1_that', f'{P1}|--dot|thu', '2|--input|{db}/dot/thu/phan_loai/PHAN_LOAI_DAT.xlsx|--dia-ban|' + D.XA)
them('b2_dang_mo', P2, khoa=f'tinh_gia/xa_thu/{SO}')
them('b2_dia_ban_chua_co_gi', '2|--input|{db}/dot/b1_an_phu/phan_loai/PHAN_LOAI_DAT.xlsx|--dia-ban|' + D.TRONG)

# ================================================================ Bước 5
AP = '5|--dot|ocr_an_phu'
BA = '5|--dot|ocr_binh_an'
DK = '5|--dot|ddk_an_phu'
BG = [('AA 100001', 'ocr_an_phu', False), ('AA 100002', 'ocr_an_phu', True), ('aa  100013', 'ocr_an_phu', None), ('AA 100011', 'ocr_an_phu', False)]
bg = xa(lambda db: D.handover_count(db, BG))


def bg_het(db):
    """Mọi hồ sơ của phiên An Phú đã bàn giao, không hồ sơ nào sửa sau."""
    ds = [p.name for p in (db / 'dot' / 'ocr_an_phu' / 'ho_so').iterdir()]
    D.handover_count(db, [(m, 'ocr_an_phu', False) for m in ds + ['AA 100099', D.DON.format(101, 60)]])


def cat_kiem(data):
    """giua của ca Bước 5 hai lượt: <tên báo cáo>_kiem.json đặt tên theo phút ở cả hai bản, hai lượt cùng phút thì lượt sau đè lượt trước,
    khác phút thì còn hai file — bản nhanh bản chậm rơi mỗi bên một kiểu (lệch "cây: thiếu …_kiem.json#2" chập chờn). Đổi tên file kiểm của
    lượt trước thành <tên>_kiem.luot1.json (Bước 5 không đọc lại file kiểm) để lượt nào cũng còn file kiểm, so được cả hai."""
    for p in (data / XA / 'dot').glob('*/log/*_kiem.json'):
        p.rename(p.with_suffix('.luot1.json'))


them('b5_mot_phien', AP)
them('b5_mot_phien_lo', AP, lo=True)
them('b5_khong_so', AP + '|--khong-cap-nhat-so')
them('b5_chua_co_so', AP, chuan_bi=xa(KHONG_SO))
them('b5_so_chua_co_sheet_ocr', AP, chuan_bi=xa(sua_xlsx(SO, lambda wb: wb.remove(wb['HỒ SƠ OCR']))))
them('b5_so_cu_chua_chuyen', AP, chuan_bi=xa(lambda db: D.so_cu(db, 1)))
them('b5_so_mat_sheet', AP, chuan_bi=xa(sua_xlsx(SO, lambda wb: setattr(wb['THEO DÕI'], 'title', 'X'))))
them('b5_so_hong', AP, chuan_bi=xa(hong(SO)))
them('b5_so_mat_cot', AP, chuan_bi=xa(sua_xlsx(SO, lambda wb: setattr(wb['HỒ SƠ OCR']['B1'], 'value', 'Mã'))))
them('b5_so_dang_mo', AP, khoa=f'tinh_gia/xa_thu/{SO}')
them('b5_hai_luot_so_da_danh_dau', AP + '|--out-dir|{goc}/r1', AP + '|--out-dir|{goc}/r2', giua=cat_kiem)
them('b5_chua_dat_dung', BA)
them('b5_tach_chua_dat', BA + '|--tach-chua-dat')
them('b5_ra_soat_khac', BA + '|--tach-chua-dat|--ra-soat|{db}/dot/ocr_binh_an/ra_soat_moi_20261102_080000.xlsx')
them('b5_ra_soat_ten_rieng', BA + '|--tach-chua-dat|--ra-soat|{db}/dot/ocr_binh_an/Bảng của tôi.xlsx',
     chuan_bi=xa(lambda db: __import__('shutil').copy2(db / 'dot/ocr_binh_an/ra_soat.xlsx', db / 'dot/ocr_binh_an/Bảng của tôi.xlsx')))
them('b5_ra_soat_mat', BA + '|--ra-soat|{db}/dot/ocr_binh_an/khong_co.xlsx')
them('b5_tat_ca_loai_bo', '5|--dot|ocr_cau_da')
them('b5_khong_da_lam', AP, chuan_bi=xa(thay_json('dia_ban.json', da_lam=None)))
them('b5_da_lam_mat_file', AP, chuan_bi=xa(xoa('dau_vao/excel/Bieu 1.xlsx')))
them('b5_da_lam_sai_sheet', AP, chuan_bi=xa(thay_json('dia_ban.json', da_lam={'file': 'Bieu 1.xlsx', 'sheet': 'Khác'})))
them('b5_da_lam_thieu_cot', AP, chuan_bi=xa(thay_json('dia_ban.json', da_lam={'file': 'Da xu ly.xlsx', 'sheet': 'Thiếu'})))
them('b5_da_lam_chua_kiem', AP + '|--tach-chua-dat', chuan_bi=xa(lambda db: D.sua_bang(db / 'dot/ocr_an_phu/Rà soát An Phú.xlsx', {'AA 100008#1': {'tt': 'Chưa kiểm'}})))
them('b5_da_lam_hai_luot_dem', AP + '|--out-dir|{goc}/r1|--khong-cap-nhat-so', AP + '|--out-dir|{goc}/r2|--khong-cap-nhat-so', giua=cat_kiem)
them('b5_dem_da_lam_hong', AP, chuan_bi=xa(hong('../../_he_thong/da_lam/x.json')))
them('b5_xuat_theo_ho_so', AP + '|--xuat-ho-so|theo-ho-so|--khong-cap-nhat-so')
them('b5_xuat_chung', AP + '|--xuat-ho-so|chung|--khong-cap-nhat-so')
them('b5_don', DK + '|--tach-chua-dat')
them('b5_don_lo', DK + '|--thong-bao', lo=True)
them('b5_don_xuat_ho_so', DK + '|--xuat-ho-so|theo-ho-so')
them('b5_don_xuat_chung', DK + '|--xuat-ho-so|chung')
them('b5_don_thong_bao', DK + '|--thong-bao|--tb-so-dau|7|--tb-ngay|20/11/2026')
them('b5_don_thong_bao_lai', DK + '|--thong-bao|--tb-ngay|2026-11-25|--out-dir|{goc}/r1', DK + '|--thong-bao|--out-dir|{goc}/r2|--tb-so-dau|1',
     giua=cat_kiem,
     chuan_bi=xa(lambda db: D.write_json(db / 'thong_bao/so_thong_bao.json', {'cap': [
         {'nam': 2026, 'so': 2, 'ma': D.DON.format(101, 7), 'ngay': '2026-11-01'}, {'nam': 2026, 'so': 3, 'ma': 'khác', 'ngay': '2026-11-01'},
         {'nam': 2025, 'so': 90, 'ma': D.DON.format(101, 8), 'ngay': 'lạ'}, {'nam': '2026', 'so': 4}, 'rác']})))
them('b5_don_so_thong_bao_hong', DK + '|--thong-bao', chuan_bi=xa(hong('thong_bao/so_thong_bao.json', b'{"cap": 5}')))
them('b5_don_thong_bao_khong_b1', DK + '|--thong-bao', chuan_bi=xa(xoa('dot/b1_an_phu', 'dot/b1_an_phu_cu', 'dot/b1_khong_log', 'dot/b1_suy_ten', 'dot/b1_hong', 'nhap_don')))
them('b5_thong_bao_phien_gcn', AP + '|--thong-bao|--khong-cap-nhat-so', chuan_bi=xa(lambda db: D.sua_bang(db / 'dot/ocr_an_phu/Rà soát An Phú.xlsx', {'tay#1': {'tt': 'Loại bỏ'}})))
them('b5_mau_cu', '5|--dot|mau_cu')
them('b5_gom', '5|--dot|ocr_an_phu|ocr_binh_an|--dot|ocr_an_phu|--tach-chua-dat')
them('b5_gom_dung', '5|--dot|ocr_an_phu|ocr_binh_an')
them('b5_ca_xa', '5|--ca-xa|--tach-chua-dat')
them('b5_ca_xa_kem_ddk', '5|--ca-xa|--kem-ddk|--tach-chua-dat|--xuat-ho-so|theo-ho-so|--thong-bao')
them('b5_ca_xa_lo', '5|--ca-xa|--kem-ddk|--tach-chua-dat', lo=True)
them('b5_hai_phien_don', '5|--dot|ddk_an_phu|ddk_binh_an|--tach-chua-dat')
them('b5_ca_xa_chua_thon', f'5|--ca-xa|--dia-ban|{D.TRONG}')
them('b5_ca_xa_chua_ocr', '5|--ca-xa', chuan_bi=xa(xoa('dot/ocr_an_phu', 'dot/ocr_binh_an', 'dot/ocr_cau_da')))
them('b5_ca_xa_ra_soat', '5|--ca-xa|--ra-soat|x.xlsx')
them('b5_ban_giao', AP, chuan_bi=bg)
them('b5_ban_giao_ke_ca', AP + '|--ke-ca-da-ban-giao', chuan_bi=bg)
them('b5_ban_giao_bo_sung', AP + '|--chi-sua-sau-ban-giao', chuan_bi=bg)
them('b5_ban_giao_bo_sung_gom', '5|--dot|ocr_an_phu|ocr_binh_an|--chi-sua-sau-ban-giao|--tach-chua-dat', chuan_bi=bg)
them('b5_ban_giao_gom', '5|--ca-xa|--tach-chua-dat', chuan_bi=bg)
them('b5_ban_giao_don', DK, chuan_bi=xa(lambda db: D.handover_count(db, [(D.DON.format(101, 7), 'ddk_an_phu', False)])))
them('b5_ban_giao_bo_sung_khong_co', AP + '|--chi-sua-sau-ban-giao')
them('b5_ban_giao_het', AP, chuan_bi=xa(bg_het))
them('b5_ban_giao_chua_kiem', BA + '|--tach-chua-dat', chuan_bi=xa(lambda db: D.handover_count(db, [('BB 200002', 'ocr_binh_an', None)], bao_cao='')))
them('b5_ban_giao_hong', AP, chuan_bi=xa(hong('ban_giao/so_ban_giao.xlsx')))
them('b5_ban_giao_hong_ke_ca', AP + '|--ke-ca-da-ban-giao', chuan_bi=xa(hong('ban_giao/so_ban_giao.xlsx')))
them('b5_ban_giao_sai_sheet', AP, chuan_bi=xa(lambda db: (D.handover_count(db, BG), sua_xlsx('ban_giao/so_ban_giao.xlsx', lambda wb: setattr(wb.active, 'title', 'X'))(db))))
them('b5_ban_giao_thieu_cot', AP, chuan_bi=xa(lambda db: (D.handover_count(db, BG), sua_xlsx('ban_giao/so_ban_giao.xlsx', lambda wb: setattr(wb.active['A1'], 'value', 'X'))(db))))
them('b5_ban_giao_kieu_o', AP, chuan_bi=xa(lambda db: (D.handover_count(db, BG), sua_xlsx('ban_giao/so_ban_giao.xlsx', lambda wb: (
    setattr(wb.active['E2'], 'value', date(2026, 11, 1)), setattr(wb.active['E4'], 'value', 'không rõ'), setattr(wb.active['I2'], 'value', datetime(2026, 11, 1, 8)), wb.active.append([None, 'x']), wb.active.append(['ZZ']))) (db))))
them('b5_chi_cap_nhat_so', '5|--dot|ocr_an_phu|--chi-cap-nhat-so')
them('b5_chi_cap_nhat_so_con_chua', BA + '|--chi-cap-nhat-so')
them('b5_chi_cap_nhat_so_khong_dong', '5|--dot|ocr_cau_da|--chi-cap-nhat-so')
them('b5_chi_cap_nhat_so_gom', '5|--ca-xa|--kem-ddk|--chi-cap-nhat-so')
them('b5_chi_cap_nhat_so_dang_mo', '5|--dot|ocr_an_phu|--chi-cap-nhat-so', khoa=f'tinh_gia/xa_thu/{SO}')
them('b5_mau_khong_co', AP + '|--template|{goc}/khong_co.xlsx')
them('b5_mau_sai', AP + f'|--template|{X}Bieu 1.xlsx')
them('b5_mau_thieu_sheet', AP + f'|--template|{X}1.xlsx')
them('b5_dia_ban_mac_dinh', f'5|--dot|ocr_tu|--dia-ban|{D.PHUONG}|--tach-chua-dat')
them('b5_dia_ban_bang_ma', f'5|--dot|ocr_an_duc|--dia-ban|{D.CAM_LY}|--tach-chua-dat')
them('b5_khong_bang_quy_doi', AP, chuan_bi=xa(thay_json('dia_ban.json', quy_doi_to={})))
them('b5_thieu_phien', '5')
them('b5_phien_khong_co', '5|--dot|khong_co')
them('b5_ma_phien_sai', '5|--dot|a:b')
them('b5_kem_ddk_khong_ca_xa', AP + '|--kem-ddk')
them('b5_tb_khong_co', AP + '|--tb-so-dau|3')
them('b5_tb_ngay_khong_co', AP + '|--tb-ngay|20/11/2026')
them('b5_tb_so_dau_0', AP + '|--thong-bao|--tb-so-dau|0')
them('b5_tb_ngay_sai', AP + '|--thong-bao|--tb-ngay|31/02/2026')
them('b5_tb_ngay_iso_sai', AP + '|--thong-bao|--tb-ngay|2026-02-31')
them('b5_hai_pham_vi', AP + '|--ke-ca-da-ban-giao|--chi-sua-sau-ban-giao')
them('b5_xuat_ho_so_la', AP + '|--xuat-ho-so|khac')
for m in ('loi_tong_ket', 'loi_manifest', 'loi_bang', 'loi_bang_hong', 'loi_sheet', 'loi_cot'):
    them(f'b5_{m}', f'5|--dot|{m}')

# ================================================================ Bước 4 (bản Rust: --chi-tao-ra-soat; chế độ khác nhường bản Python)
def json_hs(phien, ma, f):
    """Sửa JSON hồ sơ <ma> của phiên: f(dict)."""
    def g(db):
        from ocr import ingest
        p = next(x for x in ingest.find_dossier_json(db / 'dot' / phien) if x.stem == ingest.safe_stem(ma))   # cả JSON phẳng kiểu cũ
        hs = json.loads(p.read_text(encoding='utf-8'))
        f(hs)
        D.write_json(p, hs)
    return g


def trang(*st):
    """documents giả: một file GCN, mỗi (trạng thái, engine, lỗi) một trang."""
    return lambda hs: hs.__setitem__('documents', [{'file': 'x.pdf', 'loai': 'GCN', 'pages': [
        {'page': i, 'status': s, 'engine': e, 'error': loi} for i, (s, e, loi) in enumerate(st, 1)]}])


def ho_so_loi(phien, loi, ma='AA 100050'):
    """Hồ sơ lỗi khi OCR: mục manifest (không JSON) + tong_ket 'ho_so_loi' (kèm mã có JSON / không trong manifest: không lập dòng)."""
    def g(db):
        d = db / 'dot' / phien
        mf = json.loads((d / 'manifest.json').read_text(encoding='utf-8'))
        for e in mf['files']:
            e.setdefault('duong_dan', '')                   # mục bỏ qua của phiên giả thiếu paths: bản Python chết (TypeError)
        mf['files'] += [{'ten_file': f'{ma}-GCN.pdf', 'ma_ho_so': ma, 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': f'{ma}\\{ma}-GCN.pdf'},
                        {'ten_file': f'{ma}-GT.pdf', 'ma_ho_so': ma, 'loai': 'GT', 'trang_thai': 'ok', 'duong_dan': f'{ma}\\{ma}-GT.pdf',
                         'canh_bao': ['Có 2 file cùng mã', 'khác']}]
        D.write_json(d / 'manifest.json', mf)
        tk = json.loads((d / 'tong_ket.json').read_text(encoding='utf-8'))
        tk['ho_so_loi'] = {ma: loi, 'AA 100001': 'có JSON', 'DD 400001': 'có JSON', 'ZZ 1': 'không trong manifest'}
        D.write_json(d / 'tong_ket.json', tk)
    return g


def du_duong(phien):
    """Mục manifest thiếu paths (bản Python chết TypeError) → ''."""
    def g(db):
        p = db / 'dot' / phien / 'manifest.json'
        mf = json.loads(p.read_text(encoding='utf-8'))
        for e in mf['files']:
            e.setdefault('duong_dan', '')
        D.write_json(p, mf)
    return g


B4 = '4|--chi-tao-ra-soat|--dot|'
POOL = 'BrokenProcessPool: tiến trình con bị ngắt (thiếu RAM / lỗi bản địa) — thường không phải lỗi file của hồ sơ này'
DUNG = 'chưa OCR: Bước 4 ngừng nhận hồ sơ mới vì tài khoản trong 9router mất đăng nhập'
TRANG_DU = (('ok', 'llm:gpt', ''), ('ok', 'text-layer', ''), ('ok', 'tesseract-vie', ''), ('loi', 'llm', 'het_han_muc: x'), ('thieu_engine', 'none', ''),
            ('loi', None, None), ('khac', '', 'het_han_muc'))
for m in ('ocr_an_phu', 'ocr_binh_an', 'ocr_cau_da', 'ddk_an_phu', 'ddk_binh_an', 'mau_cu', 'loi_tong_ket', 'loi_manifest', 'loi_bang_hong'):
    them(f'b4_{m}', B4 + m)
them('b4_ocr_an_phu_du', B4 + 'ocr_an_phu', chuan_bi=xa(du_duong('ocr_an_phu')))
them('b4_theo_don_vi', '4|--don-vi|  An   Phú |--chi-tao-ra-soat', chuan_bi=xa(du_duong('ocr_an_phu')))
them('b4_theo_don_vi_ddk', '4|--don-vi|An Phú|--loai|ddk|--chi-tao-ra-soat|--workers|3')
them('b4_dung_tong_ket', B4 + 'ocr_cau_da', chuan_bi=xa(xoa('dot/ocr_cau_da/tong_ket.json')))
them('b4_dung_tong_ket_ddk', B4 + 'ddk_an_phu', chuan_bi=xa(xoa('dot/ddk_an_phu/tong_ket.json')))
them('b4_dung_tong_ket_mau_cu', B4 + 'mau_cu', chuan_bi=xa(xoa('dot/mau_cu/tong_ket.json')))
them('b4_dung_tong_ket_thieu', B4 + 'ocr_an_phu', chuan_bi=xa(noi(du_duong('ocr_an_phu'), xoa('dot/ocr_an_phu/tong_ket.json'))))
them('b4_dung_tong_ket_trang', B4 + 'ocr_cau_da', chuan_bi=xa(noi(xoa('dot/ocr_cau_da/tong_ket.json'), json_hs('ocr_cau_da', 'CC 300001', trang(*TRANG_DU)))))
them('b4_chua_xong', B4 + 'ocr_cau_da', chuan_bi=xa(json_hs('ocr_cau_da', 'CC 300001', trang(('ok', 'llm', ''), ('loi', 'llm', 'HTTP 503')))))
them('b4_chua_xong_cu', B4 + 'ocr_cau_da', chuan_bi=xa(thay_json('dot/ocr_cau_da/tong_ket.json', ho_so_chua_xong={'CC 300001': 2, 'XX': 1})))
them('b4_chua_xong_bang', B4 + 'ocr_cau_da', chuan_bi=xa(noi(json_hs('ocr_cau_da', 'CC 300001', trang(('loi', 'llm', ''), ('loi', 'llm', ''))),
                                                             thay_json('dot/ocr_cau_da/tong_ket.json', ho_so_chua_xong={'CC 300001': 2.0}))))
them('b4_chua_xong_mau_cu', B4 + 'mau_cu', chuan_bi=xa(json_hs('mau_cu', 'DD 400001', trang(('loi', 'llm', '')))))
them('b4_ho_so_loi', B4 + 'ocr_an_phu', chuan_bi=xa(ho_so_loi('ocr_an_phu', 'ValueError: ' + 'x' * 300)))
them('b4_ho_so_loi_pool', B4 + 'ocr_an_phu', chuan_bi=xa(ho_so_loi('ocr_an_phu', POOL)))
them('b4_ho_so_loi_dung_som', B4 + 'ocr_an_phu', chuan_bi=xa(ho_so_loi('ocr_an_phu', DUNG)))
them('b4_ho_so_loi_theo_ngay', B4 + 'mau_cu', chuan_bi=xa(ho_so_loi('mau_cu', POOL)))
them('b4_ho_so_loi_theo_ngay_khac', B4 + 'mau_cu', chuan_bi=xa(ho_so_loi('mau_cu', 'OSError: hỏng')))
them('b4_ho_so_loi_dung_som_theo_ngay', B4 + 'mau_cu', chuan_bi=xa(ho_so_loi('mau_cu', DUNG)))
them('b4_ho_so_loi_rong', B4 + 'ocr_an_phu', chuan_bi=xa(noi(du_duong('ocr_an_phu'), thay_json('dot/ocr_an_phu/tong_ket.json', ho_so_loi={}))))
them('b4_ho_so_loi_la', B4 + 'ocr_an_phu', chuan_bi=xa(noi(du_duong('ocr_an_phu'), thay_json('dot/ocr_an_phu/tong_ket.json', ho_so_loi=['x']))))
them('b4_tong_ket_danh_sach', B4 + 'ocr_an_phu', chuan_bi=xa(noi(du_duong('ocr_an_phu'), hong('dot/ocr_an_phu/tong_ket.json', b'[1]'))))
them('b4_json_hong', B4 + 'ocr_cau_da', chuan_bi=xa(hong('dot/ocr_cau_da/ho_so/CC 300001/CC_300001.json')))
them('b4_json_thieu_rows', B4 + 'ocr_cau_da', chuan_bi=xa(json_hs('ocr_cau_da', 'CC 300001', lambda hs: hs.pop('rows'))))
them('b4_ngay_dang_khac', B4 + 'ocr_cau_da', chuan_bi=xa(json_hs('ocr_cau_da', 'CC 300001', lambda hs: hs['rows'][0].update(D='31/12/2010', J='2020-02-30'))))
them('b4_ngay_tuan', B4 + 'ocr_cau_da', chuan_bi=xa(json_hs('ocr_cau_da', 'CC 300001', lambda hs: hs['rows'][0].update(D='2020-W01-1'))))
them('b4_phien_khong_co', B4 + 'khong_co')
them('b4_ma_phien_sai', B4 + 'a:b')
them('b4_don_vi_sai', '4|--don-vi|a/b|--chi-tao-ra-soat|--ocr-lai|x')
them('b4_khong_tham_so', '4')
them('b4_ddk_thieu_don_vi', '4|--loai|ddk|--chi-tao-ra-soat|--dot|ddk_an_phu')
them('b4_ocr_lai_ghi_de', '4|--don-vi|An Phú|--ocr-lai|AA 1|--ghi-de')
them('b4_ocr_lai_khong_don_vi', B4 + 'ocr_an_phu|--ocr-lai|AA 1')
them('b4_loai_sai', B4 + 'ocr_an_phu|--loai|xyz')
them('b4_dia_ban_khac', B4 + f'ocr_tu|--dia-ban|{D.PHUONG}')
them('b4_toa_do_nhuong', B4 + 'ocr_cau_da|--toa-do')
them('b4_phan_tich_lai_nhuong', '4|--dot|ocr_cau_da|--phan-tich-lai')

# ================================================================ báo cáo ngày
BC = 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx'
N = 'ngay'


def co_bao_cao(sua=None, thon=('An Phú', 'Bình An', 'Cầu Đá', 'Đông Hải'), tom_tat=None, khung_cu=False):
    def f(db):
        import bao_cao_ngay as B
        wb = B.create_template('Thử', list(thon), 'Xã')
        if khung_cu:
            _ve_khung_cu(B, wb, thon)
        if sua:
            sua(B, wb)
        D.luu(wb, db / BC)
        if tom_tat is not None:
            D.write_json(db / 'bao_cao_ngay' / 'bao_cao_ngay.json', tom_tat)
    return f


def _ve_khung_cu(B, wb, thon):
    """Khung trước 17/11/2026: E = C + D, F–M lấy thẳng dòng TỔNG CỘNG của sheet thôn, không có khối O–T, dòng 13 trống."""
    ws = wb[B.SHEET_TOTAL]
    for v in ('O3:T3', 'O4:P4', 'Q4:R4', 'S4:T4'):
        ws.unmerge_cells(v)
    ws.delete_cols(15, 6)
    ws['F3'] = 'Triển khai thực hiện'
    ws.column_dimensions['H'].hidden = ws.column_dimensions['I'].hidden = False
    for r, t in enumerate(thon, B.ROW_VILLAGE):
        ws[f'E{r}'], ws[f'N{r}'] = f'=SUM(C{r}:D{r})', f'=E{r}-L{r}-M{r}'
        for c, cot in zip('FGJKLM', 'DEFGHI'):
            ws[f'{c}{r}'] = f"='{t}'!{cot}14"
        w = wb[t]
        w['C14'], w['J14'] = f"=IF('TỔNG HỢP'!E{r}>0,'TỔNG HỢP'!E{r},SUM(C7:C13))", '=C14-H14-I14'
        for c in range(1, 12):
            w.cell(13, c).value = None
            w.cell(13, c).fill = openpyxl.styles.PatternFill()


def _sua_tay(B, wb):
    """Người dùng sửa trong Excel: số nhập tay, kỳ, ghi chú riêng, sheet lạ, sheet trùng thôn, ô xám gõ đè, chữ vào ô số."""
    B.write_manual_entry(wb, 'An Phú', (10, None), {'o_co': (3, None), 'nn_co': (None, 2)}, date(2026, 11, 1))
    B.write_sign(wb, 'tháng 11/2026')
    w = wb['An Phú']
    for o, v in (('H8', 1), ('I8', 4), ('H10', 'ba'), ('D7', '7'), ('E7', 2.6)):
        w[o].value = v
    for o in ('H8', 'I8', 'H11'):
        w[o].fill = openpyxl.styles.PatternFill('solid', fgColor=B.FROM_TEMPLATE)
    wb['Bình An']['K7'].value = '01/11/2026'
    ws = wb[B.SHEET_TOTAL]
    r = B._grand_total_row(ws)
    ws.cell(r + 2, 1).value = 'Ghi chú của tôi'
    ws['B8'].value = None
    wb.create_sheet('Thôn  an phú')['A1'] = 'trùng'
    wb.create_sheet('Biểu đồ của tôi')['A1'] = 'x'
    wb['Bình An'].column_dimensions['B'].width = 40
    wb['Bình An']['C7'].font = openpyxl.styles.Font(name='Arial', size=9, italic=True)


def _bg_ngay(db):
    D.handover_count(db, [('AA 100001', 'ocr_an_phu', False), (D.DON.format(101, 7), 'ddk_an_phu', False), ('AA 100002', 'ocr_an_phu', None)])


them('ngay_tao_moi', N)
them('ngay_tao_moi_lo', N, lo=True)
them('ngay_hai_luot', N, N, chuan_bi=xa(_bg_ngay))
them('ngay_cap_nhat_tay', N + '|--khong-tinh-lai', chuan_bi=xa(noi(co_bao_cao(_sua_tay, tom_tat={'phien_ban': 3, 'tu_dem': {'An Phú': {'o_khong': [1, 2]}}}), _bg_ngay, D.nhat_ky)))
them('ngay_cap_nhat_tay_lo', N, lo=True, chuan_bi=xa(noi(co_bao_cao(_sua_tay), _bg_ngay)))
them('ngay_khung_cu', N, chuan_bi=xa(co_bao_cao(lambda B, wb: setattr(wb['An Phú']['H7'], 'value', 5), khung_cu=True, tom_tat={'phien_ban': 2})))
them('ngay_tom_tat_hong', N, chuan_bi=xa(noi(co_bao_cao(), hong('bao_cao_ngay/bao_cao_ngay.json'))))
them('ngay_ban_giao_hong', N, chuan_bi=xa(noi(co_bao_cao(lambda B, wb: (setattr(wb['An Phú']['H7'], 'value', 2), B._background(wb['An Phú']['H7'], B.FROM_TEMPLATE))), hong('ban_giao/so_ban_giao.xlsx'))))
them('ngay_it_sheet', N, chuan_bi=xa(co_bao_cao(thon=('An Phú', 'Đông Hải'))))
them('ngay_khong_thon_dung_sheet', N, chuan_bi=xa(noi(co_bao_cao(thon=('An Phú',)), thay_json('thon.json', thon=[]))))
them('ngay_khong_tong_cong', N, chuan_bi=xa(co_bao_cao(lambda B, wb: setattr(wb[B.SHEET_TOTAL].cell(B._grand_total_row(wb[B.SHEET_TOTAL]), 2), 'value', 'CỘNG'))))
them('ngay_chua_thon', f'{N}|--dia-ban|{D.TRONG}')
them('ngay_chua_so_lieu', N, chuan_bi=xa(noi(xoa('dot'), co_bao_cao(thon=('An Phú',)))))
them('ngay_khong_co_dot_tao', N, chuan_bi=xa(xoa('dot')))
them('ngay_khong_quy_doi', N, chuan_bi=xa(noi(thay_json('dia_ban.json', quy_doi_to={'xa_cu': [{'ten': 'Sai', 'to_tu': 'a', 'to_den': 2}]}), thay_json('thon.json', thon_cu=None))))
them('ngay_quy_doi_hong_co_file', N, chuan_bi=xa(noi(co_bao_cao(), thay_json('dia_ban.json', quy_doi_to={'mac_dinh': [{'to_tu': 'a', 'to_den': 2}, {'to_tu': 1, 'to_den': 5}]}))))
them('ngay_file_hong', N, chuan_bi=xa(hong(BC)))
them('ngay_khong_tong_hop', N, chuan_bi=xa(co_bao_cao(lambda B, wb: setattr(wb[B.SHEET_TOTAL], 'title', 'Khác'))))
them('ngay_dang_mo', N, chuan_bi=xa(co_bao_cao()), khoa=f'tinh_gia/xa_thu/{BC}')
them('ngay_nhat_ky_hong', N, chuan_bi=xa(hong('ban_do/nhat_ky_quy_chu.xlsx')))
them('ngay_phuong', f'{N}|--dia-ban|{D.PHUONG}')
them('ngay_cam_ly', f'{N}|--dia-ban|{D.CAM_LY}')
them('ngay_lich', f'{N}|--lich', chuan_bi=xa(noi(co_bao_cao(), lambda db: co_bao_cao(thon=('Tự',))(db.parent / 'phuong_thu'))))
them('ngay_lich_mot_hong', f'{N}|--lich|--khong-tinh-lai', chuan_bi=xa(noi(co_bao_cao(), lambda db: hong(BC)(db.parent / 'phuong_thu'))))
them('ngay_hai_co', f'{N}|--lich|--cai-lich')
them('ngay_ra_soat_la', N, chuan_bi=xa(noi(hong('dot/loi_bang/Rà soát Đông Hải.xlsx'), lambda db: D.sua_bang(db / 'dot/ocr_binh_an/ra_soat.xlsx', {
    'BB 200007#2': {'*': None},
    'BB 200001#1': {'V': '998', 'W': '2'}, 'BB 200002#1': {'V': '888', 'W': '1'}, 'BB 200003#1': {'V': '101', 'W': '3'}, 'BB 200004#1': {'V': '101', 'W': '555'}}))))

import ca_kiem_cheo_b12  # noqa: E402,F401  — ca của lượt kiểm chéo Bước 1 / 2 (thêm vào CA khi nạp)
import ca_kiem_cheo_b5  # noqa: E402,F401  — ca của lượt kiểm chéo Bước 5 / báo cáo ngày (file đã qua Excel thật)
import ca_kiem_cheo_b4  # noqa: E402,F401  — ca của lượt kiểm chéo Bước 4 --chi-tao-ra-soat (kiểu ô lạ, total_result viết lại, tham số)
