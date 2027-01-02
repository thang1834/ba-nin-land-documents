"""Sinh lời gọi cho bộ ca báo cáo ngày: sinh(rd, n) → [(tên ca, tham số Python)]. sinh_ca.py lưu một bộ cố định (hạt 2026) vào
ca/*.json; so_ngau_nhien.py dùng hạt khác, số lượng lớn, so thẳng với nhị phân Rust. Tham số dựng từ du_lieu.py (dữ liệu giả)."""

import io
from datetime import date

import du_lieu as D
from chung import B, luu_mo

TEN_KHO = ['TDP Bích Động', 'Bích Động 2026_2027_1.xlsx', 'TDP Dục Quang (1)', 'Thôn Trung_2', 'Tổ 12', 'tdp  hùng  lãm 1', '1',
           '_', 'TỔNG HỢP', 'tổng hợp', 'Tờ bản đồ thôn cũ', 'LƯU Ý', ' ', '', 'Khu phố 3', 'Thôn', 'TDP 12', 'An.Lạc', 'An (2)',
           'Tổ dân phố  Nam Sơn', 'B́ích', 'ĐÔNG', 'Đông_1', 'x' * 40, 'Quy đổi tờ bản đồ', 'Ghi chép', 'Sheet1', '2026-2027']


def _ten(rd):
    return rd.choice(TEN_KHO) if rd.random() < .5 else D.bien_the(rd, rd.choice(D.TEN))


def _so_lieu(rd, giao=None):
    giao = rd.random() < .6 if giao is None else giao
    out = {}
    for ma, _ in B.LAND_KIND:
        o = {k: rd.randint(0, 30) for k in B.COLUMN_MACHINE}
        if giao:
            o.update(giao_gcn=rd.randint(0, 9), giao_don=rd.randint(0, 9))
        out[ma] = o
    return out


def _tu_dem_cu(rd, ten):
    if rd.random() < .35:
        return None
    return {t: {ma: [rd.choice([None, 0, 3, rd.randint(0, 9)]), rd.choice([None, 3, rd.randint(0, 9)])]
                for ma, _ in B.LAND_KIND if rd.random() < .7} for t in ten if rd.random() < .8}


def _ten_thon(wb):
    return list(B.match_tdp_sheet(wb.sheetnames)[0].values())


def _so(rd):
    """File báo cáo đã có (lượt đầu tạo), có thể đã sửa tay, đã ghi rồi mở lại."""
    wb, thon, to_thon, thon_cu, quy_doi = D.tao_file(rd)
    if rd.random() < .7:
        wb = D.sua_tay(rd, wb)
    return wb, thon, to_thon, thon_cu, quy_doi


def _luot(rd, n_luot):
    """Một hoặc hai lượt chay() liền nhau trên cùng file (giữa hai lượt người dùng sửa tay): mỗi lượt một ca 'luot'."""
    out = []
    wb, thon, *_ = D.tao_file(rd)
    tu_dem_cu = None
    for _ in range(n_luot):
        if rd.random() < .6:
            wb = D.sua_tay(rd, wb)
        ng, qd = D.nguon_gia(rd, _ten_thon(wb) if rd.random() < .7 else thon)
        ng['thon'] = thon
        try:
            sl = B.current_figures(B_nguon(ng), wb.sheetnames)
        except ValueError:                                      # nhật ký quy chủ hỏng giả: lượt chay() dừng trước khi ghi
            continue
        tk = sl['phan_khai']
        if not sl['tdp']:
            continue
        a = {'so': wb, 'ngay': D.ngay_ngau_nhien(rd), 'so_lieu': sl['tdp'], 'tu_dem_cu': tu_dem_cu, 'thong_ke': tk,
             'bo_qua': sl['bo_qua'], 'thon': thon, 'to_thon': ng['to_thon'], 'thon_cu': ng['thon_cu'], 'quy_doi': qd,
             'ban_phat_hanh': rd.random() < .2, 'cap_xa': rd.choice(['', 'Xã', 'Phường', 'Đặc khu'])}
        out.append(('luot', a))
        # lượt sau: chạy bản Python trên bản sao để lấy file và tu_dem như lượt thật
        wb2 = luu_mo(wb)
        try:
            kq = B.fill_report(wb2, a['ngay'], a['so_lieu'], tu_dem_cu, tk)
            B.use_locality_sheet(wb2, thon, ng['to_thon'], ng['thon_cu'], qd)
            B.use_note_sheet(wb2, a['ngay'], tk, a['bo_qua'], a['cap_xa'])
        except Exception:  # noqa: BLE001 — lượt này lỗi (ô bị gộp…): không có lượt sau
            break
        wb, tu_dem_cu = luu_mo(wb2), kq['tu_dem']
    return out


def B_nguon(d):
    from chung import nguon
    return nguon(d)


def sinh(rd, n, n_so=None):
    """n = hệ số số lượng ca hàm thuần (1: bộ cố định), n_so = của ca trên workbook (mặc định = n)."""
    n_so = n if n_so is None else n_so
    out = []

    def them(ham, a):
        out.append((ham, a))
    for _ in range(25 * n):
        them('khoa_tdp', {'ten': _ten(rd)})
        them('ten_sheet', {'ten': _ten(rd) + rd.choice(['', ' [a]:b*c?d/e\\f', '   '])})
    for _ in range(15 * n):
        them('khop_sheet_tdp', {'ten_sheet': [_ten(rd) for _ in range(rd.randint(0, 6))]})
    for x in ['Xã', 'Phường', '', 'Đặc khu', 'xã']:
        them('chu_thon', {'cap_xa': x})
    for x in [0, 1, 999, 1000, 12345, 1234567, -1, -1234, 10 ** 12]:
        them('so_viet', {'n': x})
    for _ in range(12 * n):
        tk = D.thong_ke_ngau_nhien(rd)
        them('cau_phan_khai', {'tk': tk, 'cap_xa': rd.choice(['', 'Xã', 'Phường', 'Đặc khu'])})
        them('nhom_luu_y', {'tk': tk, 'bo_qua': rd.choice([[], ['An'], ['An', 'TDP Bích Động']]),
                            'ban_phat_hanh': rd.random() < .3, 'cap_xa': rd.choice(['', 'Xã', 'Phường', 'Đặc khu'])})
    for m in ['12_5', '012_5', '12', '', '_5', 'a_b_c', '12.0_3', 'B_1', '²_1', ' 7 _2']:
        them('to_cua', {'ma': m})
    for nhom in D.NHOM + ['', 'đất ở']:
        for can in (False, True):
            them('loai_cua', {'b': {'nhom': nhom, 'can': can, 'quy': rd.random() < .5, 'to3': ''}})
    them('loai_cua', {'b': {'can': True, 'quy': False}})
    for _ in range(4 * n):
        _, _, qd = D.dia_ban(rd, ['An', 'Bình'])
        them('khoang_quy_doi', {'bang': qd})
        them('nhom_quy_doi', {'quy_doi': qd})
    them('khoang_quy_doi', {'bang': {'mac_dinh': [{'to_tu': 1, 'to_den': 5}, {'to_tu': 'x', 'to_den': 2, 'cong': 1},
                                                  {'to_tu': '3', 'to_den': '9', 'cong': '2'}, {'to_den': 1},
                                                  {'to_tu': '\x1c3', 'to_den': 9, 'cong': 2},
                                                  {'to_tu': '　4', 'to_den': '9 ', 'cong': '\x1f2'}]}})
    for _ in range(10 * n):
        thon = D.ds_thon(rd)
        to_thon, thon_cu, qd = D.dia_ban(rd, thon)
        them('nhom_thon_cu', {'thon': thon + ([] if rd.random() < .8 else ['Không khai']), 'to_thon': to_thon,
                              'thon_cu': thon_cu, 'quy_doi': qd})
        b1 = D.thua_buoc1(rd, thon, to_thon, thon_cu)
        them('gop_ho_so', {'cac_dong': D.dong_ra_soat(rd, thon, to_thon, b1)})
        kh = B.conversion_range(qd)
        tap = {m: (rd.sample(['an', 'bình', 'đông'], rd.randint(0, 2)), rd.choice(['o_co', 'nn_khong', 'khac_co']))
               for _, t in b1 for m in t}
        for _ in range(3):
            m = D.ma_thua(rd, to_thon) if rd.random() < .5 else f'{rd.randint(1, 12)}_{rd.randint(1, 60)}'
            them('to_don_quy_doi', {'ma': m, 'khoang': kh, 'b1': tap, 'k': rd.choice(['an', 'bình', 'đông'])})
    for _ in range(20 * n):
        ng, _ = D.nguon_gia(rd)
        thon = ng['thon'] if rd.random() < .8 else ng['thon'] + ['Mới']
        them('so_lieu_thon', {'nguon': ng, 'thon': thon, 'ban_phat_hanh': rd.random() < .2})
        cac = [B.SHEET_TOTAL] + [B.sheet_name(t) for t in ng['thon']] + rd.choice([[], [B.NOTE_SHEET], ['Ghi chép']])
        them('so_lieu_hien_tai', {'nguon': ng, 'cac_sheet': cac, 'ban_phat_hanh': rd.random() < .2})
    for v in [None, '', 0, 3, 2.5, 3.5, -2.5, 1e300, True, False, '12', ' 7 ', '1e3', 'nan', 'inf', '1_000', '٣', 'abc', '=SUM(A1)',
              date(2026, 1, 2), D.datetime(2026, 11, 3, 8, 0), '20/11/2026', '2026-11-03', ' 3/1/2026 ', '31/02/2026', '١/٢/٢٠٢٦',
              '3/1/26', '03/01/2026x', D.time(8, 30), D.timedelta(0), 10 ** 20, 2.0 ** 70, -0.5, 0.5,
              # float() không bỏ \x1c–\x1f ở hai đầu như str.strip() (kiểm chéo 23/11/2026)
              '\x1c4', '4\x1f', '\x1c\x1f+4', '\x851_000\x1f　', '　4\x85']:
        them('so', {'v': v})
        them('so_tay', {'v': v})
        them('ngay', {'v': v})
    # ---- workbook
    for _ in range(6 * n_so):
        thon = D.ds_thon(rd)
        them('tao_mau', {'ten_dia_ban': rd.choice(['Cẩm Lý', '', ' hùng lãm ']), 'thon': thon,
                         'cap_xa': rd.choice(['Xã', 'Phường', '', 'Đặc khu']), 'ky': rd.choice(['', 'Tháng 11', 'đến 01/11/2026'])})
    them('tao_mau', {'ten_dia_ban': 'X', 'thon': ['', '  '], 'cap_xa': 'Xã', 'ky': '', 'ban_phat_hanh': True})
    them('tao_mau', {'ten_dia_ban': 'X', 'thon': ['***', 'Đông', 'đông', 'TỔNG HỢP', 'An' * 20, ('An' * 20)[:31] + 'x'], 'cap_xa': 'Xã',
                     'ky': ''})
    for _ in range(4 * n_so):
        wb, thon, to_thon, thon_cu, qd = _so(rd)
        ten = _ten_thon(wb)
        if ten:
            them('dien_sheet_thon', {'so': wb, 'sheet': rd.choice(ten), 'ngay': D.ngay_ngau_nhien(rd), 'so_lieu': _so_lieu(rd),
                                     'tu_dem_cu': (_tu_dem_cu(rd, ['x']) or {}).get('x')})
        wb, thon, to_thon, thon_cu, qd = _so(rd)
        them('cap_nhat_khung', {'so': wb, 'thong_ke': rd.choice([None, {}, D.thong_ke_ngau_nhien(rd)]), 'cap_xa': rd.choice(['', 'Xã', 'Phường', 'Đặc khu'])})
        wb, *_ = _so(rd)
        them('dien_ky_tu_dong', {'so': wb, 'ngay': D.ngay_ngau_nhien(rd)})
        wb, *_ = _so(rd)
        ten = _ten_thon(wb)
        them('dien_bao_cao', {'so': wb, 'ngay': D.ngay_ngau_nhien(rd), 'so_lieu': {t: {'tdp': t, 'thua': 1, 'ho_so': 2,
                                                                                         'loai': _so_lieu(rd)} for t in ten},
                              'tu_dem_cu': _tu_dem_cu(rd, ten), 'thong_ke': rd.choice([None, D.thong_ke_ngau_nhien(rd)]), 'cap_xa': rd.choice(['', 'Xã', 'Phường', 'Đặc khu'])})
        wb, thon, to_thon, thon_cu, qd = _so(rd)
        them('dung_sheet_dia_ban', {'so': wb, 'thon': thon, 'to_thon': to_thon, 'thon_cu': thon_cu, 'quy_doi': qd})
        wb, *_ = _so(rd)
        them('dung_sheet_luu_y', {'so': wb, 'ngay': D.ngay_ngau_nhien(rd), 'thong_ke': D.thong_ke_ngau_nhien(rd),
                                  'bo_qua': rd.choice([(), ['An']]), 'ban_phat_hanh': rd.random() < .3,
                                  'cap_xa': rd.choice(['', 'Xã', 'Phường', 'Đặc khu'])})
        wb, thon, *_ = _so(rd)
        ten = _ten_thon(wb)
        them('ghi_nhap_tay', {'so': wb, 'thon': rd.choice(ten + thon + ['Không có']) if ten else 'An',
                              'phan_khai': (rd.choice([None, 5, 0]), rd.choice([None, 7])),
                              'ban_giao': {ma: (rd.choice([None, 2, 0]), rd.choice([None, 4])) for ma, _ in B.LAND_KIND if rd.random() < .5},
                              'ngay': D.ngay_ngau_nhien(rd)})
        wb, *_ = _so(rd)
        them('ghi_ky', {'so': wb, 'ky': rd.choice(['', None, 'Quý  IV /2026 ', 'đến 01/01/2026'])})
        wb, *_ = _so(rd)
        them('dong_tong_hop', {'so': wb})
        wb, *_ = _so(rd)
        buf = io.BytesIO()
        wb.save(buf)
        them('doc_noi_dung', {'nd': buf.getvalue()})
        wb, *_ = _so(rd)
        ten = _ten_thon(wb)
        wb = D.ghi_cot(wb, rd)
        buf = io.BytesIO()
        wb.save(buf)
        them('kiem_tinh_lai', {'nd': buf.getvalue(), 'tdp': rd.sample(ten, min(len(ten), 2))})
    for _ in range(4 * n_so):
        for ca in _luot(rd, rd.choice([1, 2, 2])):
            them(*ca)
    return out
