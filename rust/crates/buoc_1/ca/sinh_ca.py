"""Sinh bộ ca Bước 1 cho crate buoc_1: chạy bản Python (py_b1 — gọi đúng hàm của scripts/1_process_land_data.py) trên dữ liệu giả,
lưu [ca, kết quả] vào ca/*.json để `cargo test -p buoc_1` so.

    python -X utf8 rust/crates/buoc_1/ca/sinh_ca.py            # danh_muc.json, co_dinh.json, ngau_nhien.json
    python -X utf8 rust/crates/buoc_1/ca/so_ngau_nhien.py      # so hàng nghìn ca ngẫu nhiên qua ví dụ so_json

Dữ liệu giả hoàn toàn: tên chủ ghép từ âm tiết + số ("Hộ Giả Lan 12"), không lấy từ hồ sơ thật.
"""

import datetime as _dt
import json
import random
import sys
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
sys.path.insert(0, str(THU_MUC))
import py_b1  # noqa: E402

H_TO, H_THUA, H_CHU, H_TEN, H_DC, H_DT, H_MA, H_TH = (
    'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Tên chủ', 'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất',
    'Đã thu hồi')
CHUAN = ['STT', 'Xã 2 cấp', 'Xã 3 cấp', H_TO, H_THUA, H_TO, H_THUA, H_CHU, H_TEN, H_DC, H_DT, H_MA, H_TH]
AM = ['An', 'Bình', 'Cúc', 'Dũng', 'Giả', 'Hòa', 'Lan', 'Minh', 'Nga', 'Phúc', 'Quế', 'Sơn', 'Thử', 'Uyên', 'Vân', 'Xuân']
HO = ['Hộ', 'Chủ', 'Bà', 'Ông', 'Gia đình']


def ten_gia(rng):
    return f'{rng.choice(HO)} {rng.choice(AM)} {rng.choice(AM)} {rng.randint(1, 99)}'


def nfd(s):
    import unicodedata
    return unicodedata.normalize('NFD', s)


def gia_tri(rng, loai, khoa_nho):
    """Giá trị một ô theo loại cột."""
    r = rng.random()
    if r < 0.08:
        return None
    if loai in ('to', 'thua'):
        n = rng.randint(1, khoa_nho)
        return rng.choice([n, n, n, float(n), str(n), f'0{n}', f' {n} ', f'{n}.0', f'{n}a', '', n + 0.5])
    if loai == 'chu':
        return rng.choice([ten_gia(rng), ten_gia(rng), nfd(ten_gia(rng)), 'UBND xã Giả', 'ubnd phường', '', '  ', 'Vắng chủ', '#N/A',
                           12, 'Nhà văn hóa', ' ' + ten_gia(rng) + ' '])
    if loai == 'dc':
        return rng.choice(['Thôn Giả 1', 'Xóm Thử', 'Khu ' + 'rất dài ' * rng.randint(1, 8), 7, '', 'Đường Giả số ' + str(rng.randint(1, 50))])
    if loai == 'dt':
        return rng.choice([round(rng.uniform(10, 900), 1), rng.randint(10, 900), '120,5', 0, 0.0, 1e-5, 250.0])
    if loai == 'ma':
        return rng.choice(['ODT', 'ONT', 'LUC', 'CLN', 'ODT+CLN', 'ODT(100)+CLN(227.3)', 'dgt', 'XYZ', '', ' odt ', 5, 'BHK', 'RSN',
                           'NTS', 'ODT/CLN', 'TSC', 'ONT;LUC', 'ođt'])
    if loai == 'th':
        return rng.choice([None, None, None, 1, '1', ' 1 ', 1.0, 'x', 2, True, '01', 0, '1.0', ''])
    if loai == 'stt':
        return rng.randint(1, 500)
    if loai == 'xa':
        return rng.choice(['Xã Giả', 'Phường Thử', None])
    if loai == 'khac':
        return rng.choice(['ghi chú', 3, 2.5, True, False, {'$gio': '2024-05-06T07:08:09'}, {'$gio': '2023-01-02T00:00:00.123000'},
                           {'$thoi': '10:20:00'}, '', 'x\ny', "có 'nháy'", 'O"K'])
    return None


def loai_cot(ten):
    return {H_TO: 'to', H_THUA: 'thua', H_CHU: 'chu', H_TEN: 'chu', H_DC: 'dc', H_DT: 'dt', H_MA: 'ma', H_TH: 'th', 'STT': 'stt',
            'Xã 2 cấp': 'xa', 'Xã 3 cấp': 'xa'}.get(ten, 'khac')


KIEU_COT = ['chu_thuan', 'so_thuan', 'nguyen_trong', 'ngay', 'bool', 'tron', 'trong']


def gia_tri_kho(rng, kieu, loai, khoa_nho):
    """Cả cột một kiểu (để pandas suy ra int64 / float64 / str / bool / datetime64 / object)."""
    if kieu == 'trong':
        return None
    if kieu == 'chu_thuan':
        v = gia_tri(rng, loai, khoa_nho)
        return None if v is None else str(v)
    if kieu == 'so_thuan':
        return rng.choice([rng.randint(1, khoa_nho), float(rng.randint(1, khoa_nho)), rng.uniform(0, 50)])
    if kieu == 'nguyen_trong':
        return rng.choice([rng.randint(0, khoa_nho), None])
    if kieu == 'ngay':
        return rng.choice([{'$gio': f'2024-0{rng.randint(1, 9)}-1{rng.randint(0, 9)}T0{rng.randint(0, 9)}:00:00'}, None])
    if kieu == 'bool':
        return rng.choice([True, False, True])
    return rng.choice([gia_tri(rng, loai, khoa_nho), True, {'$gio': '2020-02-29T12:30:45.500000'}, {'$thoi': '00:00:00'}, 7, 7.5,
                       '=SUM(A1:A2)', "nháy ' và \" kép"])


def sinh_sheet_tdp(rng, ten_sheet='TDP', bo_cot=None, khoa_nho=12, so_dong=None, kho=False):
    """Sheet TDP: vài dòng tiêu đề phía trên, dòng nhóm cột, dòng tên cột, dữ liệu. kho: cột trộn kiểu / một kiểu, tên cột lạ."""
    cot = list(CHUAN)
    if rng.random() < 0.3:
        cot.remove(H_TEN)
    if rng.random() < 0.35:
        cot.remove(H_TH)
    if rng.random() < 0.3:
        del cot[5:7]                 # không có cặp 3 cấp
    for them in ('Loại đất pkhai', 'Tổng', None, '1', 'Ghi chú', 'Ghi chú', 'Ngày'):
        if rng.random() < 0.15:
            cot.insert(rng.randint(0, len(cot)), them)
    if kho:
        for them in ('Loại đất', 'Có chủ', 'TDP', 'Nguồn', '_key', 'Lý do', 'Mã tờ-thửa', 'Ghi chú (2)', 'Tên loại đất', 2024,
                     'Khác biệt', 'Số tờ bản đồ cũ', 'Ghi  chú'):
            if rng.random() < 0.12:
                cot.insert(rng.randint(0, len(cot)), them)
    if bo_cot:
        cot = [c for c in cot if c not in bo_cot]
    if rng.random() < 0.08:
        rng.shuffle(cot)
    tren = [['BIỂU TỔNG HỢP GIẢ'] + [None] * (len(cot) - 1) for _ in range(rng.choice([0, 0, 0, 1, 3]))]
    nhom = [None] * len(cot)
    for i, c in enumerate(cot):
        if c == H_TO:
            nhom[i] = 'Thửa đất'
    hai = list(cot)
    if H_TH in cot and rng.random() < 0.3:                       # ô gộp dọc: tên ở dòng nhóm, dòng tên cột trống
        i = cot.index(H_TH)
        nhom[i], hai[i] = H_TH, None
    if rng.random() < 0.1:
        hai = [nfd(h) if isinstance(h, str) else h for h in hai]
    dong = tren + [nhom, hai]
    n = rng.randint(0, 14) if so_dong is None else so_dong
    kieu = {i: rng.choice(KIEU_COT) for i in range(len(cot)) if kho and rng.random() < 0.35}
    for _ in range(n):
        if rng.random() < 0.07:
            dong.append([rng.choice([None, '', ' '])] * len(cot))
            continue
        dong.append([gia_tri_kho(rng, kieu[i], loai_cot(c), khoa_nho) if i in kieu else gia_tri(rng, loai_cot(c), khoa_nho)
                     for i, c in enumerate(cot)])
    return {'ten': ten_sheet, 'dong': dong}


def sinh_sheet_con(rng, khoa_nho):
    dong = [[None, None, None], ['Số tờ bản đồ', 'Số thứ tự thửa đất', 'Đã thu hồi']]
    if rng.random() < 0.1:
        dong[1] = ['Số tờ bản đồ', 'Ghi chú', 'Đã thu hồi']           # thiếu cột thửa → KeyError
    for _ in range(rng.randint(0, 5)):
        dong.append([gia_tri(rng, 'to', khoa_nho), gia_tri(rng, 'thua', khoa_nho), rng.choice([1, '1', None, 'x', 1.0])])
    return {'ten': rng.choice(['Thu hồi', 'TH', 'Sheet2']) + str(rng.randint(1, 3)), 'dong': dong, 'an': rng.random() < 0.2}


def sinh_tep(rng, khoa_nho, kho=False):
    if rng.random() < 0.03:
        return {'loi': 'LibreOffice không chuyển được file (giả)'}
    sheets = [sinh_sheet_tdp(rng, khoa_nho=khoa_nho, kho=kho, so_dong=rng.choice([None, None, 0, 1]) if kho else None)]
    for _ in range(rng.choice([0, 0, 1, 2])):
        sheets.append(sinh_sheet_con(rng, khoa_nho))
    t = {'sheets': sheets, 'nhat_ky_doc': {'doc_bang': 'openpyxl'}}
    if rng.random() < 0.1:
        t['nhat_ky_doc'] = {'doc_bang': 'libreoffice→openpyxl', 'ly_do': '2 ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice'}
        t['in_doc'] = ['   ⚠ x.xlsx: 2 ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice']
    return t


TEN_MOI = ['TDP Bích Giả_1.xlsx', 'TDP Thử Một.xlsx', 'Thôn Trung Giả (2).xlsx', '1.xlsx', 'TDP 12.xlsx', 'TDP Hùng Giả 1 2026_2027_1.xlsx']


def sinh_phan_loai(rng):
    khoa_nho = rng.choice([4, 8, 15, 40])
    kho = rng.random() < 0.5
    moi = 'vao/' + rng.choice(TEN_MOI)
    ca = {'lenh': 'phan_loai', 'tham_so': {'moi': moi}, 'tep': {moi: sinh_tep(rng, khoa_nho, kho)}}
    if rng.random() < 0.15:
        ca['tham_so']['tdp'] = rng.choice(['Giả  Một', '  ', nfd('Bích Giả'), ''])
    if rng.random() < 0.6:
        cu = 'vao/TDP Cũ Giả.xlsx'
        ca['tham_so']['cu'] = cu
        ca['tep'][cu] = sinh_tep(rng, khoa_nho, kho)
    if rng.random() < 0.4:
        ca['tham_so']['da_xu_ly'] = 'vao/Đã xử lý giả.xlsx'
        if rng.random() < 0.3:
            ca['tham_so']['da_xu_ly_sheet'] = rng.choice(['BIEU  01', 'Tổng hợp'])
        r = rng.random()
        if r < 0.05:
            ca['da_xu_ly'] = {'loi_sheet': 'File Đã xử lý giả.xlsx không có sheet "Tổng hợp"'}
        elif r < 0.1:
            ca['da_xu_ly'] = {'loi': 'File Đã xử lý giả.xlsx thiếu cột "Số hiệu tờ trên bản đồ địa chính"'}
        else:
            to_thua = {}
            for _ in range(rng.randint(0, 8)):
                k = f'{rng.randint(1, khoa_nho)}_{rng.randint(1, khoa_nho)}'
                to_thua.setdefault(k, []).append({'dong': rng.randint(5, 300), 'dia_chi': rng.choice(['Thôn Giả', None, 'Xóm Thử 2'])})
            ca['da_xu_ly'] = {'to_thua': to_thua, 'so_dong_co_khoa': sum(len(v) for v in to_thua.values()) + rng.randint(0, 3),
                              'nhat_ky_doc': {'doc_bang': 'openpyxl', 'dong_tieu_de': 2}}
            if rng.random() < 0.3:
                ca['da_xu_ly']['in_doc'] = ['   · Đã xử lý giả.xlsx (0.1 MB): đang đọc…']
    if rng.random() < 0.2:
        ca['nhat_ky_quy_chu'] = 'ban_do/nhat_ky_quy_chu.xlsx'
        r = rng.random()
        if r < 0.1:
            ca['quy_chu'] = {'loi': 'file vừa bị ghi lại'}
        else:
            thieu = [f'{i}_{i + 1}' for i in range(rng.choice([0, 0, 2, 25]))]
            ca['quy_chu'] = {'o': rng.randint(0, 9), 'thua': rng.randint(0, 5), 'thieu': thieu}
    return ca


def sinh_tach(rng):
    """Sổ PHAN_LOAI_DAT.xlsx giả + cấu hình thôn."""
    to = [str(i) for i in range(1, rng.choice([4, 7, 12]))]
    to3 = [str(i) for i in range(1, 6)]
    thon = ['Giả Một', 'Thử Hai', 'Ba/Giả', 'Chưa gán thôn' if rng.random() < 0.03 else 'Bốn']
    to_thon = {}
    for th in thon[:rng.randint(0, 4)]:
        to_thon[th] = rng.sample(to, rng.randint(0, min(3, len(to))))
    thon_cu = {}
    cu_ten = ['Cũ A', 'Cũ B', 'Cũ C']
    for th in to_thon:
        if rng.random() < 0.6:
            thon_cu[th] = {c: rng.sample(to3, rng.randint(0, 3)) for c in rng.sample(cu_ten, rng.randint(1, 2))}
    if rng.random() < 0.1:
        thon_cu['Không có tờ'] = {'Cũ D': ['1']}
    cot = ['STT', 'Mã tờ-thửa', 'TDP', 'Xã 2 cấp', 'Xã 3 cấp', H_TO, H_THUA, 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', H_CHU,
           H_TEN, H_DC, H_DT, H_MA, 'Tên loại đất', 'Nguồn']
    if rng.random() < 0.2:
        cot.remove('Số tờ bản đồ (3 cấp)')
    if rng.random() < 0.2:
        cot.remove(H_TEN)
    if rng.random() < 0.1:
        cot.remove('STT')
    nguon = []
    for ten in ['TỔNG HỢP', 'Đất ở - Có chủ', 'Đất UBND', 'Cần rà soát', 'Khác biệt trùng khóa', '_DANH_MUC']:
        if rng.random() < 0.25 and ten not in ('TỔNG HỢP',):
            continue
        if ten == 'Khác biệt trùng khóa':
            nguon.append({'ten': ten, 'dong': [[None] * 4, ['Mã tờ-thửa', 'Giữ (nguồn)', 'Loại (nguồn)', 'Khác biệt'], ['1_2', 'a', 'b', 'x']]})
            continue
        c = list(cot) + (['Lý do'] if ten == 'Cần rà soát' else [])
        dong = [[None] * len(c), c + ([None, None] if rng.random() < 0.2 else [])]
        for _ in range(rng.randint(0, 10)):
            d = []
            for h in c:
                if h in (H_TO,):
                    d.append(rng.choice([int(rng.choice(to)), rng.choice(to), None, 99, float(rng.choice(to))]))
                elif h == 'Số tờ bản đồ (3 cấp)':
                    d.append(rng.choice([int(rng.choice(to3)), rng.choice(to3), None, '0' + rng.choice(to3)]))
                elif h in (H_CHU, H_TEN):
                    d.append(rng.choice([ten_gia(rng), None, '', 'vắng chủ', '#N/A', 'NaN', nfd('Vắng Chủ'), 'None ']))
                elif h == 'STT':
                    d.append(rng.randint(1, 99))
                else:
                    d.append(gia_tri(rng, loai_cot(h), 9))
            if rng.random() < 0.05:
                d = [None] * len(c)
            dong.append(d)
        nguon.append({'ten': ten, 'dong': dong, 'an': ten == '_DANH_MUC'})
    return {'lenh': 'tach', 'nguon': None if rng.random() < 0.03 else nguon, 'to_thon': to_thon, 'thon_cu': thon_cu,
            'thon': thon[:rng.randint(0, 4)], 'theo_cu': rng.random() < 0.4,
            'loc_chu': rng.choice([None, None, 'co_chu', 'can_quy_chu']), 'ban_phat_hanh': rng.random() < 0.2}


def ca_co_dinh():
    """Ca viết tay cho từng tình huống chính."""
    H = ['STT', 'Xã 2 cấp', 'Xã 3 cấp', H_TO, H_THUA, H_TO, H_THUA, H_CHU, H_TEN, H_DC, H_DT, H_MA, H_TH]
    nhom = [None, None, None, 'Thửa đất', None, 'Thửa đất 3 cấp', None, None, None, None, None, None, None]

    def tdp(rows, h=H, them=()):
        return {'sheets': [{'ten': 'TDP', 'dong': [nhom[:len(h)], h] + rows}, *them], 'nhat_ky_doc': {'doc_bang': 'openpyxl'}}

    r = [
        [1, 'Xã Giả', 'Phường Thử', 12, 5, 3, 7, 'Hộ Giả An 1', None, 'Thôn Giả', 120.5, 'ODT', None],
        [2, 'Xã Giả', 'Phường Thử', 12, 5, 3, 7, 'Hộ Giả An 2', 'Bà Thử', 'Thôn Giả', 120, 'ODT+CLN', None],
        [3, 'Xã Giả', 'Phường Thử', 13, None, 3, 8, 'UBND xã Giả', None, 'Thôn Giả', 50, 'DGT', None],
        [4, 'Xã Giả', 'Phường Thử', 14, 7, 3, 9, None, None, 'Xóm Thử', 30, None, 1],
        [5, 'Xã Giả', 'Phường Thử', '014', '7.0', 3, 9, None, 'UBND phường', 'Xóm Thử', 30, 'LUC', 'x'],
        [6, 'Xã Giả', 'Phường Thử', 15, 1, 4, 1, 'Hộ Giả Bình 3', None, 'Thôn Giả', 99.9, 'XYZ', None],
        [7, 'Xã Giả', 'Phường Thử', 15, 2, 4, 2, None, None, 'Thôn Giả', 99.9, 'CLN', None],
    ]
    cu = [
        [1, 'Xã Giả', 'Phường Thử', 12, 5, 3, 7, 'Hộ Giả Khác', None, 'Thôn Giả', 121, 'ODT', None],
        [2, 'Xã Giả', 'Phường Thử', 20, 1, 5, 1, 'Hộ Giả Cũ', None, 'Thôn Giả', 10, 'NTS', None],
    ]
    ds = []
    ds.append({'ten': 'mot_file', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/TDP Bích Giả_1.xlsx'}, 'tep': {'vao/TDP Bích Giả_1.xlsx': tdp(r)}})
    ds.append({'ten': 'hai_file_da_xu_ly', 'lenh': 'phan_loai',
               'tham_so': {'moi': 'vao/TDP Bích Giả_1.xlsx', 'cu': 'vao/TDP cũ.xlsx', 'da_xu_ly': 'vao/Đã xử lý.xlsx', 'tdp': 'Bích  Giả'},
               'tep': {'vao/TDP Bích Giả_1.xlsx': tdp(r), 'vao/TDP cũ.xlsx': tdp(cu)},
               'da_xu_ly': {'to_thua': {'15_1': [{'dong': 7, 'dia_chi': 'Thôn Giả'}, {'dong': 9, 'dia_chi': None}]}, 'so_dong_co_khoa': 2,
                            'nhat_ky_doc': {'doc_bang': 'openpyxl'}}})
    ds.append({'ten': 'thieu_cot', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/TDP Giả.xlsx'},
               'tep': {'vao/TDP Giả.xlsx': tdp([[1, 'a', 'b', 1, 2, 3]], h=H[:6])}})
    ds.append({'ten': 'khong_suy_duoc_tdp', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/1.xlsx'}, 'tep': {'vao/1.xlsx': tdp(r)}})
    ds.append({'ten': 'libreoffice_loi', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/TDP Giả.xlsx'},
               'tep': {'vao/TDP Giả.xlsx': {'loi': 'Không tìm thấy LibreOffice (giả)'}}})
    ds.append({'ten': 'khong_dong_nao', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/TDP Giả.xlsx'},
               'tep': {'vao/TDP Giả.xlsx': tdp([])}})
    ds.append({'ten': 'moi_dong_thu_hoi', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/TDP Giả.xlsx'},
               'tep': {'vao/TDP Giả.xlsx': tdp([[1, 'a', 'b', 1, 2, 3, 4, 'x', None, 'y', 1, 'ODT', 1]])}})
    con = {'ten': 'Thu hồi', 'dong': [[None] * 3, [H_TO, H_THUA, H_TH], [12, 5, 1], [None, 3, '1'], [15, 2, None]]}
    H2 = [h for h in H if h != H_TH]
    ds.append({'ten': 'thu_hoi_sheet_con', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/TDP Giả.xlsx'},
               'tep': {'vao/TDP Giả.xlsx': tdp([x[:-1] for x in r], h=H2, them=[con])}})
    ds.append({'ten': 'quy_chu', 'lenh': 'phan_loai', 'tham_so': {'moi': 'vao/TDP Giả.xlsx'}, 'tep': {'vao/TDP Giả.xlsx': tdp(r)},
               'nhat_ky_quy_chu': 'ban_do/nhat_ky_quy_chu.xlsx', 'quy_chu': {'o': 3, 'thua': 2, 'thieu': ['1_1', '2_2']}})
    tong = [[None] * 9, ['STT', 'Mã tờ-thửa', 'TDP', 'Xã 2 cấp', 'Xã 3 cấp', H_TO, H_THUA, 'Số tờ bản đồ (3 cấp)', H_CHU],
            [1, '1_1', 'Giả', 'X', 'Y', 1, 1, 2, 'Hộ Giả An 1'], [2, '2_1', 'Giả', 'X', 'Y', 2, 1, 3, None],
            [3, '3_1', 'Giả', 'X', 'Y', 3, 1, 1, 'vắng chủ'], [4, '9_1', 'Giả', 'X', 'Y', 9, 1, None, 'Hộ Giả An 2']]
    to_thon = {'Giả Một': ['1', '2'], 'Thử Hai': ['2', '3']}
    thon_cu = {'Giả Một': {'Cũ A': ['2', '3']}, 'Thử Hai': {'Cũ A': [], 'Cũ B': ['1']}}
    for theo_cu in (False, True):
        for loc in (None, 'co_chu', 'can_quy_chu'):
            ds.append({'ten': f'tach_{theo_cu}_{loc}', 'lenh': 'tach', 'nguon': [{'ten': 'TỔNG HỢP', 'dong': tong}],
                       'to_thon': to_thon, 'thon_cu': thon_cu, 'thon': ['Giả Một', 'Thử Hai', 'Ba'], 'theo_cu': theo_cu, 'loc_chu': loc})
    ds.append({'ten': 'tach_chua_co_file', 'lenh': 'tach', 'nguon': None, 'to_thon': to_thon, 'thon_cu': {}, 'thon': []})
    ds.append({'ten': 'tach_chua_khai_to', 'lenh': 'tach', 'nguon': [{'ten': 'TỔNG HỢP', 'dong': tong}], 'to_thon': {}, 'thon_cu': {}, 'thon': [], 'ban_phat_hanh': True})
    ds.append({'ten': 'tach_chua_khai_thon_cu', 'lenh': 'tach', 'nguon': [{'ten': 'TỔNG HỢP', 'dong': tong}], 'to_thon': to_thon, 'thon_cu': {}, 'thon': [],
               'theo_cu': True})
    return ds


def chay(ca):
    import copy
    ca = copy.deepcopy(ca)
    kq = py_b1.goi(ca)
    return [ca, kq]


def main():
    (THU_MUC / 'danh_muc.json').write_text(json.dumps(py_b1.DANH_MUC, ensure_ascii=False, indent=0), encoding='utf-8')
    co_dinh = [chay(c) for c in ca_co_dinh()]
    rng = random.Random(20261123)
    ngau = []
    for i in range(300):
        ca = sinh_phan_loai(rng) if i % 3 else sinh_tach(rng)
        ca['ten'] = f'ngau_nhien_{i}'
        ngau.append(chay(ca))
    for ten, ds in (('co_dinh.json', co_dinh), ('ngau_nhien.json', ngau)):
        (THU_MUC / ten).write_text(json.dumps(ds, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        print(f'{ten}: {len(ds)} ca')


if __name__ == '__main__':
    main()
