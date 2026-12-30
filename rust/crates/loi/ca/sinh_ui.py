"""Sinh ca của các hàm `ui/core` (ca_ui.py) bằng bản Python, dữ liệu bịa → sinh_ui.json. Cách mã hóa, cách chạy lại: ca.py.

    python -X utf8 rust/crates/loi/ca/sinh_ui.py            # sinh lại sau khi sửa hàm Python đã chuyển
    python -X utf8 rust/crates/loi/ca/sinh_ui.py loc        # bỏ khỏi thu_ui.json ca chạy lại không ra như cũ
"""

import json
import random
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ca as C  # noqa: E402
import ca_ui as CU  # noqa: E402
import sinh_ca as S  # noqa: E402

NFD = [unicodedata.normalize('NFD', x) for x in ('Đã kiểm', 'Nguyễn Văn Ả', 'Nữ', 'Thôn Triệu')]
SO_THUC = [0.0, -0.0, 1.0, 95.0, 3.7606, 1234567.125, 1e16, 1e-5, 0.1 + 0.2, 12345678901.5, float('inf'), float('nan')]
NGAY_D = [date(1974, 11, 2), date(1799, 1, 1), date(2100, 12, 31), date(2101, 1, 1), date(2009, 12, 10), datetime(2003, 7, 30, 8, 5, 1), date(999, 1, 1)]
O_LA = [None, '', ' ', 0, 1, True, False, 5, 1965, 2500, 1965.0, *SO_THUC, *NGAY_D, 'x', 'ĐỎ', ' Nữ ', *NFD, [], ['a']]
MA = ['CV 300012', 'CHUACOGIAY_07519_1_2', 'AA 00100007', 'DDK_CHUA_RO_x', 'Y900013', '']
THON = ['An Đức', 'Vũ Xá', 'Trung Tâm', 'Hoàng Lạt', 'Chợ Sa']
VAN_DE = ['Chữ mờ ở dòng tên', 'Số giấy tờ trên GCN (120000019) khác GT (120000018)', 'Số giấy tờ trên GCN (120000019) khác GT (024080000001)',
          'viết tay', 'Ngày cấp không đủ ngày', 'Chuyển nhượng cho ông A', 'ghi chú khác', 'có số giấy tờ ở phần biến động']
REL = ['', 'Chủ trên GCN (không thấy GT)', 'Trên GCN, thiếu GT', 'Đơn ĐKĐĐ và thẻ CCCD lệch tên / số', 'khớp, số gần giống', 'Khớp GCN và GT',
       'Trên GCN; thẻ GT là người sử dụng hiện tại (O/P/Q)']
COT = [c for c, _ in C._module('ocr.review').DATA_COLUMNS] if C._nap_duong() is None else []


def chep(v):
    return C.giai_ma(C.ma_hoa(v))


def o_cot(c, rd):
    """Giá trị một ô bảng rà soát."""
    if rd.random() < .25:
        return rd.choice(['', '', None])
    if rd.random() < .06:
        return rd.choice(O_LA[:30])
    if c in ('D', 'J'):
        return rd.choice([date(rd.randint(1900, 2020), rd.randint(1, 12), rd.randint(1, 28)), '1965', 1965, '02/11/1974', 'tháng 5 năm 1990'])
    if c in ('AA', 'AF', 'AK'):
        return rd.choice([95.0, 100, 3.7606, 1234.5, '609,7', rd.uniform(1, 5000)])
    if c in ('Z', 'AE', 'AJ'):
        return rd.choice(['ONT', 'CLN', 'odt', 'ONT+CLN', 'Vườn', ' LUC '])
    if c in ('T', 'U', 'V', 'W'):
        return rd.choice(['1', '2', '12a', '047', '5.0', '12', 7])
    if c in ('I', 'P', 'AZ'):
        return rd.choice(['024080000001', '120000019', 'Chết', '0240 8000 0001'])
    if c == 'K':
        return rd.choice(['Nam', 'Nữ', 'nu', 'x'])
    if c == 'C':
        return rd.choice(MA)
    if c in ('X', 'L', 'Q'):
        return rd.choice(['Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh', 'Thôn Triệu, xã Đan Hội', *S.DIA_CHI[:4]])
    return rd.choice([*S.TEN[:8], 'Hộ gia đình', 'Chủ hộ', 'Tặng cho', 'CH 00012'])


def dong(rd, ma=None, i=None):
    """Một dòng như read_review(full=True)."""
    ma = rd.choice(MA[:4]) if ma is None else ma
    r = {'_id': f'{ma}#{rd.randint(1, 4) if i is None else i}', '_ma_ho_so': ma, '_trang_thai': rd.choice(['Chưa kiểm', 'Đã kiểm', 'Loại bỏ']),
         '_ghi_chu_kiem': rd.choice(['', 'đã xem', NFD[1]]), **{c: o_cot(c, rd) for c in COT}, '_row': rd.randint(2, 99),
         '_phan_loai': rd.choice(['Đủ C, D, I, J', 'Chưa OCR xong', 'Thiếu J', '']), '_rel': rd.choice(REL),
         '_issues': ' | '.join(rd.sample(VAN_DE, rd.randint(0, 3))), '_file_gcn': rd.choice(['a-GCN.pdf', '', 'a-GCN.pdf']),
         '_file_gt': rd.choice(['a-GT.pdf', 'a-GT.pdf', '']), '_so_trang': '2 / 1', '_yellow': set(rd.sample(COT, rd.randint(0, 5)))}
    if rd.random() < .5:                       # nhiều dòng đủ ô: mức cảnh báo xanh / vàng
        r.update(C='CV 300012', D=date(2012, 5, 6), H='Nguyễn Văn A', I='024080000001', J=date(1962, 1, 2), T='1', U='2', AA=100.0,
                 _file_gcn='a', _file_gt='b', _phan_loai='', _rel=rd.choice(REL[3:]))
    return r


def rut(r, *khoa):
    """Dòng chỉ còn các khóa hàm đọc (ca ngắn)."""
    return {k: v for k, v in r.items() if k in khoa}


CANH_BAO = ('_id', '_ma_ho_so', '_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt', '_fields_src', 'C', 'D', 'H', 'I', 'J', 'T', 'U', 'AA', 'AB')


def bang(rd, n):
    """Bảng rà soát giả: ID không lặp trừ vài dòng cố ý."""
    rows, dem = [], {}
    for _ in range(n):
        ma = rd.choice(MA[:4])
        dem[ma] = dem.get(ma, 0) + 1
        r = dong(rd, ma, dem[ma])
        k = rd.random()
        r['_id'] = '' if k < .08 else f'{ma}#tay{dem[ma]}' if k < .2 else f'{ma}#0' if k < .23 else r['_id']
        if k > .97 and rows:
            r['_id'] = rows[-1]['_id']
        rows.append(r)
    return rows


# ---------------------------------------------------------------- Rà soát
def ca_ra_soat(them, rd):
    chu = [*S.NGAY, *S.SO, *S.LA[:30], *NFD]
    for v in [*O_LA, *chu]:
        for ten in ('ngay_cho_lich', 'chuoi_dien_tich', 'o_ngay_D', 'vi_tri_gioi_tinh', 'ngay_o', 'cg_chu_hien', 'gon_ocr'):
            them(ten, v)
        for c in ('D', 'J', 'AA', 'H', 'Z'):
            them('gia_tri_widget', c, v)
    for s in [*chu, None, 0, 12.5, '1.234,5', '1,234.5', '609,7', '1,2,3', '-5', '1e999', '95', ' 95 ', '3.7606', '1.2.3,4', '.5,']:
        for goc in (None, 95.0, '3,8 m', '1965', date(1974, 11, 2)):
            them('dien_tich_tu_o', s, goc)
            them('ngay_sinh_tu_o', s, goc)
            if not (isinstance(s, str) and len(s) > 20):
                them('gia_tri_D', s, goc)
    for s in ('1974-11-02', '19741102', '1974-W10', '1974-13-02', '1974-1-2', '2101-01-01', '1800-01-01', '1974W101', '１９７４-11-02', '1974-11-0²'):
        for goc in ('', date(1799, 1, 1), 'x', datetime(1799, 1, 1)):
            them('gia_tri_D', s, goc)
            them('gia_tri_D', '', goc)
    for n in (None, date(2000, 1, 1)):
        for dau in ((None, '', ''), (None, '1965', ''), (None, '', 'chữ'), (date(1990, 1, 1), '', '')):
            them('ngay_tu_lich', n, dau)
    for ddk in (True, False):
        them('hang_form', ddk)
    for _ in range(160):
        r = dong(rd)
        them('muc_canh_bao', rut(r, *CANH_BAO))
        if rd.random() < .2:
            them('hang_cho_canh_bao', r)
        if rd.random() < .4:
            r2 = {**r, '_issues': rd.sample(VAN_DE, 2), '_fields_src': {'H': {'conf': rd.choice([60, 70.0, 69.9, None])}, 'C': None}}
            them('muc_canh_bao', rut(r2, *CANH_BAO))
            them('hang_cho_canh_bao', rut(r2, *CANH_BAO))
        vals = {c: rd.choice([r[c], o_cot(c, rd), '', None, NFD[1], unicodedata.normalize('NFD', str(r[c] or ''))]) for c in rd.sample(COT, 6)}
        them('tinh_thay_doi', rut(r, '_trang_thai', '_ghi_chu_kiem', *vals), vals, rd.choice(['Đã kiểm', r['_trang_thai']]), rd.choice(['', None, 'ghi', r['_ghi_chu_kiem']]))
    for _ in range(50):
        rows = bang(rd, rd.randint(1, 5))
        r = rd.choice(rows)
        them('ly_do_khong_xoa', [rut(x, '_id', '_ma_ho_so') for x in rows], rut(r, '_id', '_ma_ho_so'))
        if rd.random() < .5:
            them('file_anh', r, rows)
            them('dong_chep', r, rows)
    for _id in ('a#0', '#0', 'a#00', 'a#b#3', 'a#03', 'a#١', 'a\nb#1', 'a#1٢', 'a#tay1', 'a', None, ''):
        them('ly_do_khong_xoa', [{'_id': 'a#9', '_ma_ho_so': 'a'}, {'_id': None, '_ma_ho_so': 'b'}], {'_id': _id, '_ma_ho_so': rd.choice(['a', 'b'])})
    for _ in range(40):
        rows = bang(rd, rd.randint(1, 3))
        them('dong_json', rows[0], [rut(x, '_id', '_ma_ho_so') for x in rows])
    R = C._module('core.ra_soat')
    for i in range(160):
        ddk = i % 2 == 0
        goc = dong(rd)
        cot = [c for h, _ in R.form_layout(ddk) for c in h]
        form = {c: rd.choice([R.widget_value(c, goc[c]) if c != 'D' else R.date_cell_d(goc[c])[0], '', None, o_cot(c, rd)]) for c in rd.sample(cot, rd.randint(1, 8))}
        form = {c: v.isoformat() if isinstance(v, date) else v for c, v in form.items()}
        if rd.random() < .3:
            form['K'] = rd.choice(['Nam', 'Nữ', 'x', NFD[2], goc['K']])
        if rd.random() < .05:
            form.update({'ZZ': '1', 'A' * 90: '2'})
        them('gia_tri_form', form, rut(goc, 'T', 'U', 'V', 'W', *form), ddk, rd.choice(['07519', '', ' 07519 ']))
        them('c_dong_don', {c: o_cot(c, rd) for c in rd.sample(['V', 'W', 'T', 'U'], 2)}, rut(goc, 'T', 'U', 'V', 'W'), rd.choice(['07519', '']))
    for _ in range(30):
        rows = bang(rd, rd.randint(0, 6))
        them('dem_loai_dat', [rut(x, 'Z', 'AE', 'AJ') for x in rows])
        dem = {m: rd.randint(0, 5) for m in rd.sample(['ONT', 'CLN', 'ZZZ', 'ONT+CLN', '', 'ABC'], 4)}
        them('lua_chon_loai_dat', rd.choice(['', 'ONT', 'xyz']), rd.choice([(), ('HNK', 'ONT', 'AAA'), ['b', 'a', 'a']]), dem)
        them('lua_chon_dia_chi', [{'X': rd.choice(['a', 'b ', ' b', None, '', 5, 'ă'])} for _ in range(6)], rd.choice([[], ['t1', 't2', 't1']]))
    for cot in ('I', 'R', 'M', 'N', 'AB', 'AL', 'X'):
        for hien in ('', 'Vợ', 'lạ'):
            them('lua_chon', cot, hien, ('Thôn A', 'Thôn B', 'Thôn A'))
    ds = [f'Thôn {t}, Xã Cẩm Lý, Thành phố Bắc Ninh' for t in THON]
    them('dia_chi_cac_thon', ['An Đức', '', 'Vũ Xá'], 'Xã Cẩm Lý', None)
    for t in [*THON, 'AN  ĐỨC', unicodedata.normalize('NFD', 'An Đức'), '', None, 'x']:
        them('dia_chi_cua_thon', t, [*THON, ''], ds)
        them('dia_chi_cua_thon', t, THON[:2], ds)
    for p in ('ocr_an_duc', 'ddk_vu_xa', 'phien_2026', 'ocr_', 'ocr_cho_sa', 'ocr_con', ''):
        them('dia_chi_cua_phien', p, [*THON, ''], ds)
        them('dia_chi_cua_phien', p, ['CON', '???'], ['x', 'y'])
        them('dia_chi_cua_phien', p, THON[:1], ds)
    d1 = {'dong': 5, 'ma': 'CV 300012', 'to_thua': '1_2'}
    dl = {'ten': 'Bieu 1.xlsx', 'ma': {'cv 300012': [d1]}, 'to_thua': {'1_2': [d1], '47_7': [{'dong': 9, 'ma': '', 'to_thua': '47_7'}], '12_12': [{**d1, 'dong': 7}]}}
    for _ in range(25):
        rows = bang(rd, rd.randint(0, 5))
        them('da_lam_cua_phien', [rut(x, '_id', '_ma_ho_so', '_trang_thai', 'C', 'V', 'W') for x in rows], dl, '')
    them('da_lam_cua_phien', bang(rd, 3), None, 'Không đọc được')
    # vị trí ô trên ảnh
    chu_trang = ['Số phát hành: CV 300012', 'Ngày 02 tháng 11 năm 1974', 'Ông: Nguyễn Văn A', 'CCCD số 0240 8000 0001', 'Sinh năm 1962',
                 'Diện tích: 100,0 m2', 'Thửa đất số: 2; Tờ bản đồ số: 1', 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', '1. Người sử dụng đất', '',
                 'Đất ở tại nông thôn 400,0m²', 'Địa chỉ: Thôn Triệu, xã Đan Hội', 'Giới tính: Nam', '05/6/2012', 'tờ 047 thửa 12a', 'ĐẤT Ở ĐÔ THỊ']
    gia_tri = [*O_LA[:28], 'CV 300012', date(1974, 11, 2), '1962', '1974-11-02', '5/6/2012', 400.0, 400, '100', 3573.2, '3573,2', -5, 'ONT', 'odt', '12a',
               '047', '1', 'Nguyễn Văn A', 'Văn', 'An', 'Thôn Triệu, xã Đan Hội', '024080000001', '٢', 'ab']
    dong_g = [C.lay_ham('gon_ocr')(x) for x in [*chu_trang, 'so 3573,2 m2', '0400.00', '1.400,0', 'x5,0x', '400.0.5', '4000', 'abc ont xyz', 'conta', 'so ٢ x', 'a1b', '-5']]
    for g in ('ngay 02/05/1974', 'ngay 2 thang 11 nam 1974', '11/02/1974', 'nam 1974', '02 11 1974x', '0211 1974'):
        them('khop_gia_tri', 'D', date(1974, 11, 2), g)
        them('khop_gia_tri', 'J', '02/11/1974', g)
    for c in ('D', 'AA', 'Z', 'C', 'H', 'T', 'L'):
        for v in gia_tri:
            for g in rd.sample(dong_g, 5):
                them('khop_gia_tri', c, v, g)
    gcn = ['CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'Độc lập - Tự do - Hạnh phúc', 'GIẤY CHỨNG NHẬN', '1. Người sử dụng đất:', 'Ông: Nguyễn Văn A',
           'Sinh năm 1962', 'CCCD số 0240 8000 0001', 'Địa chỉ: Thôn Triệu, xã Đan Hội', 'Thửa đất số: 2; Tờ bản đồ số: 1', 'Diện tích: 100,0 m2',
           'Đất ở tại nông thôn 400,0m²', 'Giới tính: Nam', 'x', 'y', 'z', 'Ngày 02 tháng 11 năm 1974', 'Số phát hành: CV 300012']
    for n in (8, 12, 17, 30):
        for dau in (0, 1, 2):
            trang = [('a#1', 'gcn', '\n'.join(gcn[dau:n] + ['w'] * max(0, n - len(gcn))))]
            them('vi_tri_o', {'H': 'Nguyễn Văn A', 'J': '1962', 'C': 'CV 300012', 'D': date(1974, 11, 2), 'AA': 100.0, 'K': 'Nam', 'T': '1'}, trang, None, None)
    for _ in range(45):
        trang = [(f'a#{i}', rd.choice(['gcn', 'gt']), rd.choice(['\n'.join(rd.sample(chu_trang, rd.randint(0, 9))), None])) for i in range(rd.randint(0, 3))]
        r = {c: rd.choice(gia_tri) for c in rd.sample(COT, 14)}
        r = {c: v for c, v in r.items() if v not in (float('inf'),) and v == v and not isinstance(v, list)}
        nguon = {c: f'a#{rd.randint(0, 3)}' for c in rd.sample(COT, 6)}
        khung = {c: {'k': f'a#{rd.randint(0, 3)}', 'bbox': [rd.random() for _ in range(4)]} for c in rd.sample(COT, 3)}
        them('vi_tri_o', r, trang, rd.choice([nguon, None, {'H': None}]), rd.choice([khung, None, {'C': None}]))


# ---------------------------------------------------------------- Sổ theo dõi
def ca_so(them, rd):
    T = C._module('core.tracker_io').T
    gia = {c: [*T.DROPDOWNS.get(c, []), '', None, ' '] for c in T.ALL_COLUMNS}
    for c in ('Thông tin chủ', 'Chủ sử dụng xác minh'):
        gia[c] = [*S.TEN[:6], '', None]
    for c, ds in ((T.DOSSIER_GCN, MA), (T.DKDD_FORM, MA), ('Mã tờ-thửa', ['1_2', '12_5', '1_10', '2_1']), ('Diện tích', ['1,5', 10, 9.5, 'Tờ 2', 'Tờ 10', None, '']),
                  (T.SESSION_GCN, ['ocr_an_duc', '']), ('Lý do chưa thu', ['mất', '']), ('Số tờ bản đồ', ['2', '10', 'A1', '²', ' 3 '])):
        gia[c] = [*ds, *gia[c]]

    def d():
        r = {c: rd.choice(gia[c]) for c in T.ALL_COLUMNS}
        for c in rd.sample(T.ALL_COLUMNS[2:], rd.randint(0, 3)):
            if c != 'Mã tờ-thửa':
                del r[c]
        return r
    for _ in range(60):
        r = d()
        for ten in ('khoa_tim', 'da_nop_gcn', 'da_nop_don', 'ma_mo_ho_so', 'check_rules'):
            them(ten, r)
        them('khop_loc_nop', r, rd.choice(['(tất cả)', 'Đã nộp', 'Chưa nộp']), rd.choice(['(tất cả)', 'Đã nộp', 'Chưa nộp']), rd.random() < .5)
    for tt, thu, giay, ly, xm, chu in (('Chưa cấp', 'Chưa', '', '', '', ''), (unicodedata.normalize('NFD', 'Chưa cấp'), 'Không áp dụng', 'Báo mất', ' ', '', ''),
                                       ('', '', '', '', 'Đã xác minh', None), ('', '', 'Báo mất', 'x', 'Đã xác minh', 'A')):
        them('check_rules', {'Tình trạng cấp GCN': tt, 'Đã thu GCN': thu, 'Tình trạng giấy': giay, 'Lý do chưa thu': ly, 'Xác minh chủ': xm,
                             'Chủ sử dụng xác minh': chu})
    for _ in range(40):
        view = [{'STT': i, 'x': rd.choice(['', None, '2', '10', '1,5', -3, 'Tờ 2', 'Tờ 10', 'tờ 2', '-0', '0', 'Ánh', 'anh', '2a', 5.0])} for i in range(rd.randint(0, 9))]
        them('sap_xep', view, 'x', rd.random() < .5)
    them('sap_xep', [{'x': '²'}, {'x': '1'}], 'x', False)
    them('cot_thieu', T.ALL_COLUMNS)
    them('cot_thieu', [f' {T.DOSSIER_GCN} ', None, unicodedata.normalize('NFD', 'Ghi chú'), 5])
    for _ in range(30):
        goc = [{**d(), 'Mã tờ-thửa': f'1_{i}'} for i in range(3)]
        sua = chep(goc) + [{**d(), 'Mã tờ-thửa': '9_9'}]
        for r in sua:
            r[rd.choice(T.MANUAL_COLUMNS)] = rd.choice(['mới', '', None, 'Đã thu GCN', NFD[0]])
        them('so_diff', goc, sua)
        them('so_validate', {f'1_{i}': {rd.choice([*T.MANUAL_COLUMNS, 'Diện tích', 'x']): rd.choice(['Đã cấp', 'sai', '', None, ' Đã thu GCN ', 5])
                                       for _ in range(3)} for i in range(2)})


# ---------------------------------------------------------------- Chia / gộp
def ca_chia_gop(them, rd):
    for a in O_LA[:26]:
        for b in rd.sample(O_LA[:26], 8):
            them('cg_bang_nhau', a, b)
    them('cg_bang_nhau', 1.0, 1.0 + 1e-10)
    r = dong(rd)
    for c in ('_ghi_chu', '_trang_thai', 'H', 'khong'):
        them('cg_gia_tri', r, c)
        them('cg_gia_tri', {'_ghi_chu_kiem': None}, c)
    for v in ('2026-11-15', '2026-11-15T10:20:30', '2026-11-15 10:20', '2026-11-15T10:20:30.5+07:00', '2026-11-15T10:20Z', '', None, 5, 'hỏng', '2026-13-01',
              '20261115', '2026-11-15T25:00', '0999-01-01'):
        them('gio_hien', v)
        them('gio_tu_chu', v)
    for v in (datetime(2026, 1, 2, 3, 4, 5), date(2026, 1, 2), '2026-11-15T10:20:30.123456', 0, []):
        them('gio_tu_chu', v)
    for ds in ([], ['a'], ['a', 'b', 'a'], [str(i) for i in range(20)]):
        them('rut_gon', ds, 8)
        them('rut_gon', ds, 2)
    for giao in ([], [('', ['a'])], [('A', [])], [('A', ['a']), (' a ', ['b'])], [('A', ['a', 'a']), ('B', ['a'])], [('A', ['zz'])], [('A  B', ['a', 'b'])],
                 [('???', ['a'])], [(None, ['a'])], [('Phần 1', ['b', 'a']), ('Phần 2', ['c'])]):
        them('kiem_giao', giao, {'a', 'b', 'c'})
    them('lan_chia_json', {'id': 'x', 'luc': '2026-11-15T10:20:30', 'nguoi': [{'ten': 'A', 'ma': ['a', 'b'], 'zip': 'z.zip', 'gop': '2026-11-16T01:02:03'},
                                                                             {'ten': 'B', 'so_dong': 4, 'gop': None, 'thieu_ho_so': ['a']}]})
    them('lan_chia_json', {'id': 'x'})
    for _ in range(12):
        them('ho_so_cua_bang', [rut(x, '_ma_ho_so', '_trang_thai') for x in bang(rd, rd.randint(0, 8))])

    def sua(rows):
        kq = []
        for r in chep(rows):
            k = rd.random()
            if k < .12:
                continue
            if k < .5:
                for c in rd.sample([*COT, '_trang_thai', '_ghi_chu_kiem'], rd.randint(1, 3)):
                    r[c] = rd.choice([o_cot(c, rd), 'Đã kiểm', ''])
            kq.append(r)
        for _ in range(rd.randint(0, 2)):
            n = dong(rd, rd.choice([*MA[:3], '']))
            n['_id'] = rd.choice(['', f'{n["_ma_ho_so"]}#tay{rd.randint(1, 3)}', 'la#7'])
            kq.insert(rd.randint(0, len(kq)), n)
        if kq and rd.random() < .15:
            kq.append(chep(rd.choice(kq)))
        return kq
    CG = C._module('core.chia_gop_ra_soat')
    for _ in range(45):
        goc = bang(rd, rd.randint(1, 4))
        goc = [{k: v for k, v in r.items() if k in ('_id', '_ma_ho_so', '_trang_thai', '_ghi_chu_kiem', 'H', 'D', 'AA', 'C', 'J', '_file_gcn')} for r in goc]
        chinh, ban = sua(goc), []
        for i in range(rd.randint(1, 2)):
            hai = rd.random() < .35
            ban.append({'nhan': f'Phần {i + 1}', 'rows': sua(goc), 'goc': chep(chinh if hai else goc),
                        'ma': rd.choice([None, set(MA[:2])]), 'hai_chieu': hai})
        them('so_sanh', chinh, ban)
        try:
            ss = CG.compare_tables(chep(chinh), chep(ban))
        except Exception:  # noqa: BLE001 — ô lạ: bản Python ném lỗi, không thành ca
            continue
        them('ket_qua_json', ss, [{'nhan': b['nhan'], 'hai_chieu': b['hai_chieu']} for b in ban], [rut(x, '_id', 'H') for x in chinh])
        chon = {}
        for nhom in ('o', 'xoa', 'them'):
            for x in ss[nhom]:
                if rd.random() < .8:
                    chon[x['khoa']] = rd.choice({'o': ['goc', 'chinh', 'b0', 'b1'], 'xoa': ['xoa', 'xoa', 'giu'], 'them': [True, False]}[nhom])
        them('chua_chon', {k: [rut(x, 'khoa', 'chon') for x in ss[k]] for k in ('o', 'xoa')}, chon)
        them('ke_hoach_ghi', ss, chon, chinh)
        du = {x['khoa']: x['chon'] or rd.choice(list(x['ban'])) for x in ss['o']} | {x['khoa']: rd.choice(['xoa', 'giu']) for x in ss['xoa']}
        them('ke_hoach_ghi', ss, du, chinh)


# ---------------------------------------------------------------- chủ trên đơn
def ca_chu(them, rd):
    for v in [*O_LA, '#N/A', 'Vắng chủ', 'NaN', ' none ', *S.TEN]:
        them('co_ten', v)
        them('chu_gon', v)
        them('ten_xa_cu', v)
    for v in ('Xã Đan Hội', 'xã  Đan Hội', 'PHƯỜNG Bích Động', 'Thị trấn Nếnh', 'Xã', 'Xã ', unicodedata.normalize('NFD', 'Xã Vũ Xá'), 'thị trấnX'):
        them('ten_xa_cu', v)
    for a in S.TEN[:6]:
        them('khoa_giu', '1_2', a, rd.choice(S.TEN))
    them('khoa_giu', '1_2', None, 5)
    for _ in range(60):
        gd1 = {f'{t}_{u}': {'Sheet nguồn': rd.choice(['Đất khác', 'Đất UBND', 'NN - Chưa có chủ', 'Đất ở - Có chủ']), 'TDP': rd.choice(['An Đức', '']),
                            'Thông tin chủ': rd.choice([*S.TEN[:5], '', 'Vắng chủ', '#N/A'])} for t in (1, 2) for u in (1, 2, 3)}
        if rd.random() < .3:
            gd1['1_1'].pop('Thông tin chủ')
        don = [(f'2026-11-{rd.randint(10, 20)}', {'id': f'd{i}', 'ho_ten': rd.choice([*S.TEN[:5], '', None]), 'ma': rd.choice([None, 'M']), 'thon': 'An Đức',
                                                  'thua': [{'to': rd.choice(['1', '2', None]), 'thua': rd.choice(['1', '2', '9'])} for _ in range(rd.randint(0, 3))]})
               for i in range(rd.randint(0, 4))]
        tra = {f'{t}|{u}': f'{t}_{u}' for t in (1, 2) for u in (1, 2, 3)}
        giu = {C.lay_ham('khoa_giu')(m, 'Nguyễn Văn A', gd1[m].get('Thông tin chủ')): {} for m in ('1_1', '1_2')}
        them('lap_bang', don, gd1, tra, rd.choice([None, giu]))
        them('dem_lech', ['1_1', '1_2', '1_1', 'x'], rd.choice([*S.TEN[:5], None]), gd1)
        dot = {'An Đức': 'phien_1'}
        thua = rd.sample(['1_1', '1_2', '2_2', '9_9'], rd.randint(0, 3))
        ten_cu = rd.choice(['Nguyễn Văn A', ''])
        cu = rd.choice([None, {}, {'ten': ten_cu, 'thua': {m: rd.choice(['', 'Vắng chủ']) for m in rd.sample(['1_1', '2_2', '7_7'], 2)}}])
        for m in (cu or {}).get('thua', {}):
            if m in gd1 and rd.random() < .7:
                gd1[m]['Thông tin chủ'] = ten_cu
        them('tinh_dien_chu', gd1, dot, cu, thua, rd.choice(['Nguyễn  Văn A', 'Trần B', '', None]))
        ds, _ = C._module('core.doi_chieu_chu').build_table(don, gd1, lambda a, b: tra.get(f'{a}|{b}', ''))
        them('dong_ghi', dot, ds)


# ---------------------------------------------------------------- lọc văn bản OCR
CHU_GCN = ['CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'GIẤY CHỨNG NHẬN', 'I. Người sử dụng đất, chủ sở hữu nhà ở', 'Hộ ông: Nguyễn Văn Giả Sinh năm: 1962 CMND số 120000019',
           'Bà Trần Thị Mượn', 'và vợ là bà: LÊ THỊ B, sinh năm 1970', 'Địa chỉ thường trú: Thôn Triệu, xã Đan Hội,', 'huyện Lục Nam, tỉnh Bắc Giang', 'CV 300012',
           'a) Thửa đất số: 32; Tờ bản đồ số: 3', 'b) Địa chỉ: Thôn Giếng, xã Khám Lạng', 'c) Diện tích: 1.410,5 m² (Bằng chữ: một nghìn)', 'đ) Mục đích sử dụng: Đất ở tại nông thôn 400,0m²; Đất trồng cây lâu năm 1010,5m²',
           'e) Thời hạn sử dụng: Đất ở: Lâu dài;', 'cây lâu năm: đến 2043', 'g) Nguồn gốc sử dụng: Công nhận QSDĐ như giao đất có thu tiền; Nhận chuyển nhượng 10m2', 'Ghi chú: Không',
           'Ghi chú: thửa đất có hành lang lưới điện', 'Số vào sổ cấp GCN: CH 00012', 'Vào sổ cấp giấy chứng nhận', 'Số 00123', 'Ngày 02 tháng 11 năm 2012', 'TM. UỶ BAN NHÂN DÂN',
           'Nguyễn Văn Ký', 'III. Sơ đồ thửa đất', 'Đường bê tông', '12,5', 'IV. Những thay đổi sau khi cấp Giấy chứng nhận', '01/02/2015 | Tặng cho ông Trần Văn Nhận, sinh năm 1980, CCCD số 024080000001, địa chỉ thôn Triệu theo hồ sơ 12 | PGĐ',
           'Thế chấp tại ngân hàng X', 'Xóa thế chấp ngày 1/2/2016', 'Chuyển nhượng cho bà Vũ Thị Hà. Địa chỉ tại Thôn Bưởi', 'Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng',
           '9 | 108 | 1.410 | T | Lâu dài', '| 109 | 50,5 | Vườn | - |', 'Được quyền sử dụng ( 1.407,4 ) m² đất', 'Tại: Thôn Trung - Xã Đan Hội', 'Cấp ngày: 1/2/2000 Tại: CA Bắc Giang', '[không đọc được] ông: [không đọc được]',
           'Số phát hành: BA 123456', 'Thôn Triệu, xã Đan Hội, Lục Nam', 'một câu ghi thêm không có nhãn nào cả', 'Bắc Giang, ngày .. tháng .. năm 2012', 'Cần chú ý: giữ gìn', 'Ông Văn Năm sinh năm 1960',
           'Ngày sinh / Date of birth: 02/11/1974', 'Diện tích: 123.456 m2', 'Diện tích: 1.234 m2', 'Diện tích: 12.345 m2', 'Diện tích: 0.123 m2', 'Trang bổ sung', 'Đính chính họ tên của ông A thành ông Lê Văn Giả CMND 120000019 nay thay đổi', 'ngày 05 tháng 06 năm 2017', 'DT 123', 'ONT+CLN 100']
CHU_THE = ['CĂN CƯỚC CÔNG DÂN', 'Số / No.: 024080000001', 'Họ và tên / Full name:', 'NGUYỄN VĂN A', 'Ngày sinh / Date of birth: 02/11/1974', 'Giới tính / Sex: Nam Quốc tịch / Nationality: Việt Nam',
           'Quê quán / Place of origin: Đan Hội, Lục Nam', 'Nơi thường trú / Place of residence: Thôn Triệu', 'Đan Hội, Lục Nam, Bắc Giang', 'Có giá trị đến: 02/11/2034', 'Số: 120000019', 'SỐ 024080000001',
           'Họ, chữ đệm và tên khai sinh / Full name: TRẦN THỊ B', 'Số định danh cá nhân / Personal identification number:', '0240 8000 0001', 'Nơi cư trú: Thôn A', 'Đặc điểm nhận dạng: sẹo', 'IDVNM<<<', 'Giới tính:', 'Nữ']


def ca_loc(them, rd):
    for s in [*S.MOI[:400]]:
        them('kd', s)
    for i in range(330):
        gcn = i % 5 != 0
        ds = rd.choices(CHU_GCN if gcn else CHU_THE, k=rd.randint(1, 16))
        if i % 3 == 0:                          # đúng thứ tự trang
            kho = CHU_GCN if gcn else CHU_THE
            ds = [kho[j] for j in sorted(rd.sample(range(len(kho)), rd.randint(2, 18)))]
        t = '\n'.join(ds)
        if rd.random() < .5:
            t = S.pha(t, rd)
        f = S.pha('\n'.join(rd.choices(CHU_GCN, k=3)), rd) if rd.random() < .25 else rd.choice([None, None, ''])
        them('loc_thong_tin', t, f, 'gcn' if gcn else 'gt')
    for t, f in S.GCN_MAU:
        them('loc_thong_tin', t, f, 'gcn')
    for dau in ('Số tờ | Số thửa | Diện tích', 'Số tờ | Số thửa | Ghi chú', 'Tờ bản đồ | Thửa | Diện tích | Mục đích', 'Thửa | Diện tích'):
        them('loc_thong_tin', f'I. Người sử dụng đất\nÔng: Nguyễn Văn A\n{dau}\n9 | 108 | 1.410\n| 109 | 50,5 | x', None, 'gcn')
    for t in (None, '', '\n\n', *S.LA[:20]):
        them('loc_thong_tin', t, None, 'gcn')


# ---------------------------------------------------------------- Bản đồ
def thua_bd(rd, n, x0=0.0):
    """Thửa của một tờ như JSON đọc từ DGN."""
    out = []
    for i in range(n):
        x, y, w = x0 + i * 10 + rd.choice([0, 0.2, 0.7]), rd.choice([0.0, 0.3]), rd.choice([10.0, 10.2])
        vn = [(x, y), (x + w, y), (x + w, y + 10), (x, y + 10)]
        out.append({'so_thua': rd.choice([i + 1, i + 1, None, 90 + i, f'{i}a']), 'vn2000': rd.choice([vn, vn, [list(p) for p in vn], None]),
                    'wgs84': rd.choice([[[106.0 + x / 1e5, 21.0 + y / 1e5], [106.0001, 21.0], [106, 21.0002]], None, []]), 'tam': [106.1 + i, 21.2],
                    'chu': rd.choice([*S.TEN[:3], '', None]), 'ma_loai_dat': rd.choice(['ONT', 'CLN', None, '']), 'dien_tich': rd.choice([100.0, None, 99]),
                    'dien_tich_tinh': rd.choice([100.0, 101.5, 1234567.0, 98, None]), 'dia_chi': rd.choice(['', 'xứ đồng A']),
                    'so_khac': rd.choice([[], [5, '6a']]), 'canh_bao': rd.choice(['', None, 'lệch']), 'ghi_chu': 'x', 'to': 5})
    return out


LOG_DOC = ['GIAI ĐOẠN 1: đọc 2 file', '[1/2] [dc79.dgn] tờ 79 (ứng viên 79)', '[2/2] [dc80.dgn] tờ None', 'khởi động MicroStation ngầm', '  MicroStation đã mở file', '✗ không đoán được số tờ: dc.dgn',
           'GIAI ĐOẠN 2: dựng thửa', '  [1/2] tờ 79 (dc79.dgn): level "10", 1234 thửa, 1200 có số thửa, 3 cảnh báo, tờ ghi 1240 thửa (thiếu 6 số, 1 số mới, 2 không số, 0 trùng)',
           '[2/2] tờ 80 (dc80.dgn): level "Level 10", 5 thửa, 0 có số thửa', 'tờ 81 (a b.dgn): level "", 5 thửa, 4 có số thửa, x, 0 cảnh báo ✗ lỗi dựng', '[2/2] ✗ tờ 82 (dc82.dgn): không có đoạn nào làm ranh',
           '✗ MicroStation đang mở', '✗ Máy này không phải Windows', 'XONG: 1/2 tờ', 'XONG', '--- đã dừng theo yêu cầu ---', '--- kết thúc, mã thoát 1 ---', 'Traceback (most recent call last):', 'RuntimeError: không mở được file',
           'ValueError: bad thing (HTTPConnection(host=x))', 'Không có file .dgn trong bộ', 'đã quét 100 phần tử', '[1/2] [dc79.dgn] tờ 79 — phiên 2', '[a/b] tờ 9 x', '⚠ bỏ qua', 'sẵn sàng (ustation pid 5)', '[3/3] tờ', '[x']
LOI = ['', None, '✗ Sổ "a" không mở được', 'RuntimeError: không mở được', 'KeyError: abc', 'boom', 'Lỗi (HTTPSConnectionPool(host=x, port=443): Max retries (a(b))) — thử lại', "không thấy 'C:\\Bá Nin\\x.xlsx'", "Error: 'C:\\Bá Nin\\x.xlsx'",
       '[Errno 13] lỗi quyền', '[WinError -2] chạy lại: python -X utf8 scripts/2_gcn_tracker.py --input data/x --dot a', 'chạy `python.exe -X utf8 scripts\\ocr\\a.py`', 'mở ngoặc (timed out', 'a (Timeout', 'PermissionError', 'XyzException:lạ ạ',
       'đọc (tiếng Việt ạ) HTTP', 'lỗi kết nối (máy chủ HTTP 500 lỗi) — thử lại', 'hỏng (đường dẫn https://x ạ)', 'A.b_Error: sai ô', 'ﬀ ª', '"/tmp/Đ" x', "'C:/á\"", 'đ']


def ca_ban_do(them, rd):
    bo = {'chinh': 'cam_ly', 'bo': {'cam_ly': {'ten': 'Cẩm Lý'}, 'dan_hoi_o': {'ten': 'Đan Hội-Ở'}, 'dan_hoi_nn': {'ten': 'Đan hội NN', 'xa_cu': 'Vũ Xá'}, 'vu_xa': {}, 'la': {'ten': 'Lạ', 'xa_cu': ''}}}
    qd = {**S.QUY_DOI_CAM_LY, 'xa_cu': [{**m, **({'to_doi_thua': [5, '6', 5]} if m['ten'] == 'Vũ Xá' else {})} for m in S.QUY_DOI_CAM_LY['xa_cu']]}
    theo_bo = {'cam_ly': ['1', '12', 'A1'], 'dan_hoi_o': ['60', '99', '060'], 'dan_hoi_nn': [1, 2], 'vu_xa': ['47', '48', '²'][:2]}
    for q in (None, {}, qd, S.QUY_DOI_CAM_LY, S.QUY_DOI_VIET_YEN):
        them('xa_cu_cua_bo', bo, q)
        them('to_hai_cap', bo, theo_bo, q)
        them('to_doi_thua', q)
    for t in [*S.MOI[:60], '', None, 'Sao lưu', 'raw', 'Đất ở', 'x' * 60, '___a']:
        them('ma_bo_tu_ten', t, rd.choice([(), ['dat_o', 'dat_o_2'], ('sao_luu_2',)]))
    for t in ('5', 5, 5.0, '005', None, float('nan'), ' 7 ', '5.0', 'A1', '-5.0'):
        for u in ('12', None, 3, '3a', ''):
            them('ma_to_thua', t, u)
        if t is not None:
            them('so_to_json', t)
            them('to_2_cap', {'to': 1, 'thua': []}, t)
    for m in ('cam_ly', 'vu_xa', 'khong', None, ''):
        them('ten_bo', bo, m)
    for t in ('1', '60', 1, '99', 'x'):
        for tdp in ('', 'An Đức'):
            for b in (bo, {'bo': {}}, {'bo': {'cam_ly': {'ten': 'Cẩm Lý'}}}):
                them('nhan_to', t, b, {m: set(map(str, theo_bo.get(m, []))) if m == 'cam_ly' else theo_bo.get(m, []) for m in b['bo']}, tdp, {'1': 5, '60': 7})
            them('nhan_to_hai_cap', t, [{'xa_cu': 'Đan Hội', 'to_cu': '60'}], tdp, {'1': 5})
    for _ in range(45):
        def rec():
            r = {'Tên chủ': rd.choice([*S.TEN[:4], '', None]), 'Thông tin chủ': rd.choice([*S.TEN[:4], '', 'Vắng chủ']), 'Sheet nguồn': rd.choice(
                ['Đất ở - Chưa có chủ', 'NN - Có chủ', 'Đất khác', 'Đất UBND', '', 'Lạ']), 'Lý do rà soát': rd.choice(['', '', 'lệch']), 'Mã loại đất': 'ONT',
                'Số tờ bản đồ': '1', 'Số thứ tự thửa đất': '2', 'Diện tích': rd.choice(['100.5', ''])}
            for c in rd.sample(list(r), rd.randint(0, 2)):
                del r[c]
            return r
        ma = ['5_1', '5_2', '10_3', 'A1_2', '5_90', '5', '2_10']
        gd1 = {m: rec() for m in rd.sample(ma, 5)}
        nk = {m: {k: v for k, v in {'Tên chủ': 'Mới', 'Ghi chú': 'gc', 'Thông tin chủ': 'tt', 'Thời điểm': '2026-11-01 10:00:00', 'TDP': rd.choice(['', 'An Đức', 'an  đức']), 'Phiên': 'p'}.items()
                  if rd.random() < .7} for m in rd.sample(ma, 3)}
        cac = [(t, {m: rec() for m in rd.sample(ma, 4)}) for t in rd.sample(['An Đức', 'AN ĐỨC', 'Vũ Xá', '', None], 3)]
        chon = rd.choice(['', 'An Đức', 'vũ xá', None])
        them('gop_gd1_theo_tdp', cac, chon)
        gop = C.lay_ham('gop_gd1_theo_tdp')(chep(cac), chon)
        them('phu_nhat_ky', gop, nk)
        them('cap_nhat_tu_nhat_ky', nk)
        ngoai = {'7_7': {'Tên chủ': 'Ngoài DS', 'Thời điểm': 't'}, **nk}
        them('cap_nhat_may', nk, rd.choice([None, ngoai]), gd1)
        cn = C.lay_ham('cap_nhat_may')(nk, ngoai, gd1)
        for m in rd.sample(list(cn), 1):
            cn[m] = {**cn[m], 'Xác minh chủ': rd.choice(['Đã xác minh', ' Đã xác minh', NFD[0], None]), 'Tình trạng cấp GCN': 'Đã cấp'}
        for r in rd.sample([*gop.values(), None, {}], 3):
            them('ngoai_pham_vi', r, chon)
            them('trang_thai_thua', r, rd.choice([None, {}, *cn.values()]), chon)
        them('danh_sach_quy_chu', gop, rd.choice([None, cn]), chon, rd.choice([(), set(nk), ['5_1']]))
        them('tim_theo_chu', gop, rd.choice([None, cn]), rd.choice(['nguyen', 'van a', 'NGUYỄN  VĂN', '', None, 'moi', 'ngoai ds', 'zzz']), rd.choice([200, 1, 0]))
        tj = {'to': rd.choice([5, '5', 10]), 'thua': thua_bd(rd, 4)}
        them('ghep_thua', tj, gop, rd.choice([None, cn]), chon)
        ghep = C.lay_ham('ghep_thua')(chep(tj), gop, cn, chon)
        phu = thua_bd(rd, rd.randint(0, 5), rd.choice([0.0, 3.0]))
        chinh = thua_bd(rd, 4)
        them('ghep_hai_bo', chinh, phu)
        them('khac_nhau', chinh[0], (phu or chinh)[0])
        to, nho = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)], [(10.0, 10.0), (20.0, 10.0), (20.0, 20.0), (10.0, 20.0)]
        for a, b in ((to, nho), (nho, to)):
            them('ghep_hai_bo', [{**chinh[0], 'so_thua': 1, 'vn2000': a}], [{**chinh[0], 'so_thua': 2, 'vn2000': b}])
        for a, b in ((50.0, 51.0), (100.0, 101.0), (200.0, 202.0), (50.0, 50.5), (0, 1), (300, 303.5)):
            them('khac_nhau', {**chinh[0], 'dien_tich_tinh': a}, {**chinh[0], 'dien_tich_tinh': b})
        C.lay_ham('ghep_hai_bo')(ghep, chep(phu))
        them('geojson', ghep, rd.choice(['', 'cam_ly']))
        them('geojson_gon', ghep)
        them('khung_bao_wgs84', [{'wgs84': t['wgs84']} if t['wgs84'] is not None else {} for t in ghep])
    for n in (0, 5, 999, 1000, 1234567, -1234):
        them('so_ngan', n)
    for argv in ([], ['--bo', 'a'], ['--bo'], ['x', '--dgn', 'C:\\a\\b.dgn', '/c/d.dgn', '--bo', 'm'], ['--dgn'], ['--dgn', '--bo', 'x', '--dgn', 'z']):
        them('viec_doc', argv)
    for i in range(130):
        ds = rd.choices(LOG_DOC, k=rd.randint(0, 9)) if i % 2 else [x for x in LOG_DOC if rd.random() < .4]
        log = rd.choice(['\n', '\r\n', '\n  ']).join(ds)
        for ten in ('tien_do_doc', 'trang_thai_doc', 'ket_qua_doc', 'log_gon'):
            them(ten, log)
        them('tom_tat_ket_qua', C.lay_ham('ket_qua_doc')(log), rd.choice([0, 1, None, -1]))
    for ten in ('tien_do_doc', 'trang_thai_doc', 'ket_qua_doc', 'log_gon'):
        them(ten, None)
    them('tien_do_doc', '[²/2] x')
    for s in LOI:
        them('cau_chuoi', s)
        them('cau_chuoi', f'  {s}  ')


# ---------------------------------------------------------------- Tiến độ
def ca_tien_do(them, rd):
    TD = C._module('core.tien_do')

    def g(n=0):
        return datetime(2026, rd.randint(9, 11), rd.randint(1, 28), rd.randint(0, 23), rd.randint(0, 59), 0, rd.choice([0, 5]) if n else 0)
    ma = [f'{t}_{u}' for t in (130, 131, 5, 'A1') for u in (1, 2)] + ['047_3', 'x', '']
    for _ in range(50):
        dong_so = [(rd.choice(['THEO DÕI', 'HỒ SƠ OCR']), {k: v for k, v in {'Mã tờ-thửa': rd.choice(ma), 'Đã thu GCN': rd.choice(['Đã thu GCN', 'Chưa']), 'Đơn ĐKĐĐ': rd.choice(['', 'M']),
                    'Hồ sơ GCN/GT': rd.choice(['', 'CV 1']), 'Đã thu CCCD': rd.choice(['Đã thu CCCD', '']), 'Xã 3 cấp': rd.choice(['Xã Đan Hội', 'Vũ Xá', '']),
                    'Số tờ bản đồ (3 cấp)': rd.choice(['18', '019', '5.0', ''])}.items() if rd.random() < .9}) for _ in range(rd.randint(0, 8))]
        them('dem_dong_so', dong_so, rd.choice([None, g()]))
        so = {}
        TD.tracker_row_counts(chep(dong_so), so)
        nk = {'130_1': {'Tên chủ': rd.choice(['', 'A'])}, '131_1': {'Thông tin chủ': None}}
        a = (rd.choice([*ma, 5]), rd.choice(O_LA[:8] + S.TEN[:3]), rd.choice(['', 'Vắng chủ', 'B']), rd.choice(['Xã Đan Hội', None]), rd.choice(['18', 5.0, None, '²']), nk)
        them('dong_phan_loai', *a)
        ts = {sh: [TD.classification_row(rd.choice(ma), rd.choice(['A', '']), '', rd.choice(['Xã Đan Hội', '']), rd.choice(['18', '9', '']), nk) for _ in range(rd.randint(0, 4))]
              for _, *hai in TD.STEP1_GROUPS for sh in hai if sh and rd.random() < .8}
        them('dem_phan_loai_dong', ts)
        b1 = {}
        ds = TD.classification_row_counts(chep(ts), b1)
        them('gop_phan_loai', rd.choice([[], [ds], [ds, chep(ds)]]))
        to_thon = {'Vũ Xá': ['130', '0131'], 'An Đức': ['5', '131'], 'Trung Tâm': []}
        thon = rd.choice([(), ['An Đức', 'Liên Phong'], ['', 'Vũ Xá']])
        them('theo_to_thon', b1, so, to_thon, thon)
        cu = {'Vũ Xá': {'Hoàng Lạt': ['2', '3', '2'], 'Vũ Trù': ['1']}, 'An Đức': {'Triệu': []}}
        them('theo_to_dia_ban', b1, so, to_thon, list(thon), rd.choice([cu, {}]), rd.choice([None, S.QUY_DOI_CAM_LY]))
        to3 = {'Đan Hội': rd.sample(['18', '19', '20', 'A', '5'], 3), '': ['7']}
        them('chuoi_to3', to3)
        them('chuoi_thon_cu', cu['Vũ Xá'])
        them('them_to3_thon_cu', to3, rd.choice([cu['Vũ Xá'], {}]), ['130', '131', '132'], rd.choice([None, {}, S.QUY_DOI_CAM_LY]))
    them('chuoi_thon_cu', cu['An Đức'])
    them('theo_to_dia_ban', {}, {}, {}, [], {}, None)
    for log in ({}, {'ket_qua': None}, {'ket_qua': {'tong_hop': 5}}, {'ket_qua': {'tong_hop': 5, 'ubnd': 2}, 'buoc': {'phan_loai': {'Đất ở': {'co_chu': 3}, 'Đất nông nghiệp': None}}},
                {'ket_qua': {'tong_hop': '5'}}, {'ket_qua': {'tong_hop': 5}, 'buoc': []}, {'ket_qua': {'tong_hop': 5}, 'buoc': {'phan_loai': None}}):
        them('thua_buoc1', log)
    them('phien_trong', 'ocr_x')

    def bao_cao():
        return {'file': 'BaoCao.xlsx', 'luc': rd.choice([g(), g(), None]), 'dong': 5, 'dat': rd.choice([True, False, None]), 'chua_kiem': 0}

    def phien(ten):
        p = TD.empty_session(ten)
        TD.fill_ocr_session(p, {'ho_so': rd.randint(0, 5), 'don_vi': rd.choice(THON)}, {}, rd.random() < .8, lambda: 1, rd.choice([None, g()]))
        p.update(lan_chay=[(g(), rd.randint(0, 3)) for _ in range(rd.randint(0, 2))], ra_soat=rd.choice([None, {'Đã kiểm': 2, 'Chưa kiểm': rd.randint(0, 2), 'Loại bỏ': 1, 'dong': 5}]),
                 ra_soat_luc=rd.choice([None, g(1)]), bao_cao=[bao_cao() for _ in range(rd.randint(0, 2))], ma_da_kiem=set(rd.sample(MA[:4], rd.randint(0, 3))))
        return p

    def phien_b1():
        p = TD.empty_session('phien_1')
        p.update(loai='phan_loai', don_vi=rd.choice(['An Đức', '']), phan_loai={'luc': rd.choice([None, g()]), 'so_thua': rd.choice([None, 0, 10]), 'co_chu': rd.choice([None, 4]), 'can_quy_chu': rd.choice([None, 6])})
        return p
    for tk in ({}, {'ho_so': 3, 'don_vi': NFD[3], 'lan_chay': [{'thoi_gian': '2026-11-01T10:00:00', 'ho_so_moi': 2}, 'x', {'thoi_gian': 'hỏng'}, {'thoi_gian': '2026-11-02 10:00', 'ho_so_moi': None}],
                   'ocr_ket_thuc': '2026-11-01T11:00:00.5'}, {'thoi_gian': '2026-11-03', 'ho_so': 'x'}):
        for m in ({}, {'don_vi': 'Vũ Xá', 'lan_chay': [{'thoi_gian': '2026-10-01T10:00:00'}]}):
            for ten in ('ocr_an_duc', 'ddk_x', 'phien_1'):
                them('dien_ocr', TD.empty_session(ten), tk, m, rd.random() < .5, 4, rd.choice([None, g()]))
    for _ in range(40):
        ds = [phien(rd.choice(['ocr_', 'ddk_']) + f'p{i}') for i in range(rd.randint(0, 3))]
        nguon = {t: rd.randint(0, 4) for t in rd.sample([*THON, 'AN ĐỨC'], 3)}
        so_bg = rd.choice([None, {}, {'cv 300012': {'thon': 'an đức', 'phien': 'x'}, 'y900013': {'thon': None, 'phien': 'ocr_p0'}}])
        ten = rd.sample(THON, rd.randint(0, 3))
        them('theo_thon_tu', ten, nguon, ds, so_bg)
        thon = TD.hamlet_rows_from(ten, nguon, chep(ds), so_bg)
        for t in thon[:2]:
            t = {k: v for k, v in t.items() if k != 'viec'}
            them('viec_tiep_theo', t)
            t.update(da_ocr=3, ho_so=rd.choice([3, 5]), dang_chay=False, chua_kiem=rd.choice([0, 2]), bao_cao=rd.choice([None, bao_cao()]), cho_ban_giao=rd.choice([None, 0, 2]),
                     da_ban_giao=rd.choice([None, 0, 4]), ra_soat_luc=rd.choice([None, g(1)]))
            them('viec_tiep_theo', t)
        for t in thon[:1]:
            for giay in (0, 5, 30, 59, 60, 61, 120):
                bc = {'luc': datetime(2026, 11, 1, 10, 0, 0), 'dat': True}
                t2 = {**{k: v for k, v in t.items() if k != 'viec'}, 'dang_chay': False, 'da_ocr': 3, 'ho_so': 3, 'chua_kiem': 0, 'bao_cao': bc,
                      'cho_ban_giao': None, 'ra_soat_luc': datetime(2026, 11, 1, 10, giay // 60, giay % 60, 1)}
                them('viec_tiep_theo', t2)
        tat_ca = ds + [phien_b1() for _ in range(rd.randint(0, 2))]
        gom = [bao_cao() for _ in range(rd.randint(0, 2))]
        them('su_kien', tat_ca, gom)
        dem = rd.choice([None, TD.tracker_row_counts([('THEO DÕI', {'Đơn ĐKĐĐ': 'x'})], None, g())])
        ct = rd.choice([None, {'nhom': [], 'tong': {'da_quy_chu': 3}}])
        them('tong_hop', 'bac_ninh/cam_ly', 'Bắc Ninh › Cẩm Lý', tat_ca, thon, dem, gom, ct, None, so_bg, rd.choice(['', 'sổ hỏng']))
        kq = TD.assemble_progress('bac_ninh/cam_ly', 'x', chep(tat_ca), chep(thon), dem, chep(gom), ct, None, so_bg)
        them('noi_dung_moc', {'tong': kq['tong'], 'thon': [rut(x, 'thon', 'da_kiem', 'chua_kiem', 'da_ocr') for x in kq['thon']]}, g(1))
        for loai in ('ocr', 'bao_cao'):
            them('gom_su_kien', kq['su_kien'], loai, rd.choice(['tuan', 'thang']), date(2026, rd.randint(8, 12), 15))
        moc = [(date(2026, 10, 5 + 7 * i + rd.randint(0, 6)), {'tong': {'da_kiem': rd.randint(0, 9), 'da_ocr': rd.choice([None, 5]), 'da_thu_gcn': 2}}) for i in range(rd.randint(0, 3))]
        them('chuoi_moc', moc, rd.choice(['tuan', 'thang']))
    for d in (date(2026, 11, 23), date(2026, 1, 1), date(2027, 1, 1), date(2024, 12, 30), datetime(2026, 11, 22, 23, 59), date(2021, 1, 3), date(2024, 2, 29)):
        for ky in ('tuan', 'thang'):
            them('dau_ky', d, ky)
            if type(d) is date:
                them('nhan_ky', d, ky)
                them('cac_ky', d, date(2027, 2, 1), ky)
                them('cac_ky', d, d, ky)


# ---------------------------------------------------------------- Nhập đơn
def ca_nhap_don(them, rd):
    for s in [*S.LA, *S.NHAN[:20], 'a\x00b\x0b\x1f\x7f\ufffe\uffff\t\n\r']:
        them('sach', s)
        them('gon_dien_thoai', s)
        them('loai_dien_thoai', s)
    for v in (None, 5, 'odt + cln', 'ODT+CLN', 'ODT+', 'đất ở', '+', 'ab+abcde', 'OdT\n', 'Ａ+b', 'a b+cd', 'ont'):
        them('loai_dien_thoai', v)
        them('gon_dien_thoai', v)
    for v in [*O_LA[:26], *S.SO, '1436.3', '300.0', '1.436,3', '1,436.3', '0.00001', '12.34567', '-0.00001']:
        them('dien_tich_don', v)
    for anh in (None, {}, {'chu_ky': b''.hex()}, {'chu_ky': 'x', 'truoc': 'x'}, {'truoc': '', 'sau': 'x'}, {'chu_ky': 1, 'truoc': 1, 'sau': 1}):
        if anh is not None:
            them('canh_bao_anh', anh)
            for so in ('', '024080000001'):
                them('trang_thai_phien', {'id': 1, 'anh': anh, 'cccd': {'so': so, 'ho_ten': rd.choice(['', 'A'])}}, rd.random() < .5)
    them('trang_thai_phien', {'anh': ['truoc', 'sau', 'chu_ky'], 'cccd': {'so': '', 'ho_ten': ''}, 'du': 0}, True)
    NF = C._module('core.nhap_don_form')
    for i in range(90):
        o = {k: rd.choice(['', 'x', 'a\x0bb', '1.234', 'Nguyễn']) for k in ('ho_ten', 'nam_sinh', 'cccd', 'thua', 'to', 'dia_chi_thua', 'dien_tich', 'dt_chung', 'loai_dat', 'thoi_diem', 'thoi_han')}
        o['giay_to'] = rd.choice([['CCCD', '', ''], ['a\x01'], []])
        o['cac_thua'] = [{'thua': rd.choice(['1', 'x\x02']), 'to': '2'} for _ in range(rd.randint(0, 2))]
        o['thoi_diem_ngay'] = rd.choice(['', '', '1993-05-06', '1899-12-31', '1900-01-01', '2026-11-23', '2999-01-01', 'hỏng', '19930506', '1993-02-30'])
        if rd.random() < .15:
            o[rd.choice(['ho_ten', 'thoi_diem_ngay'])] = 'a {{x}}'
        if rd.random() < .05:
            o['giay_to'] = ['}}']
        than = NF.FormBody(mau=rd.choice(['dat_o', 'nn1', 'nnN', 'nnN', 'la']), du_lieu=o, tb={'so': 'a\x03', 'ngay': rd.choice(['', '2026-11-01', 'x', '2026-13-01']), 'xac_nhan': 'ok\n'})
        them('chuan_bi_don', than.model_dump(), CU.HOM_NAY)
        them('chuan_bi_thong_bao', than.model_dump())
    # DuLieu.chung_quyen (27/11/2026, Mẫu số 15a): None, rỗng, có người (ký tự điều khiển, ô thiếu), "{{" trong một ô, trần 50 dòng —
    # không dùng rd để ca sau giữ nguyên
    nguoi = {'ho_ten': 'Trần\x0bB', 'nam_sinh': '1970', 'loai_giay_to': 'CCCD', 'so_giay_to': '024080000001', 'ngay_cap': '01/02/2021',
             'noi_cap': 'Cục CS', 'dia_chi': 'Thôn A\x7f'}
    for cq in (None, [], [nguoi], [{'ho_ten': 'C'}, nguoi], [{'dia_chi': 'a {{x}}'}], [{'noi_cap': '}}'}], [nguoi] * NF.MAX_CO_OWNERS):
        for mau in ('dat_o', 'nn1', 'nnN'):
            than = NF.FormBody(mau=mau, du_lieu={'ho_ten': 'A\x01', 'thoi_diem_ngay': '1993-05-06', 'chung_quyen': cq})
            them('chuan_bi_don', than.model_dump(), CU.HOM_NAY)
    gd1 = {'1_2': {'TDP': 'An Đức', 'Sheet nguồn': 'Đất khác', 'Tên chủ': '', 'Thông tin chủ': 'A', 'Diện tích': '1436.3', 'Mã loại đất': 'ONT'}, '3_4': {'Tên chủ': 'B'}, '5_6': {}}
    for co in (True, False):
        them('ket_qua_thua', gd1, co, [{'to': t, 'thua': u} for t, u in (('1', '2'), ('001', '2.0'), ('3', '4'), ('', '2'), ('9', '9'), ('5\x00', '6'), ('5', '6'))])
    for i in range(60):
        f = {k: rd.choice(['', ' A  B ', None, 5, NFD[1]]) for k in ('fullName', 'idNumber', 'address', 'phone', 'email', 'since')}
        f.update(template=rd.choice(['dat_o', 'nn1', 'nnN', 'nnN', 'la', None]), attachments=rd.choice([None, [], ['CCCD', 'x', '', 'thừa', ' '], 'x', ['a', 5]]))
        f.update(parcel=rd.choice([None, {'number': ' 5 ', 'sheet': '1', 'area': '100', 'landUse': 'ont+cln', 'term': 'Lâu dài', 'origin': None}, 'x']))
        f.update(parcels=rd.choice([None, [{'number': '1', 'landUse': 'đất lạ'}, {}, 'x', {'sheet': ' '}], 'x']))
        f.update(year=rd.choice([2026, '2026', ' 2026 ', 2026.0, None, 'x', True, '²', -5, 10 ** 12, '-2026']), month=rd.choice([11, '11', 13]), day=rd.choice([15, 31, '0']))
        bg = {'form': rd.choice([f, f, f, None, 'x']), 'sameParcelNumber': rd.choice([None, 1, 2, 3, True, '2'])}
        them('form_dien_thoai', rd.choice([bg, bg, bg, None, {}]))
        them('la_don_dien_thoai', rd.choice([bg, {'form': f, 'o_nhap': {}}, {'form': f, 'o_nhap': None}, None, 5]))


# ---------------------------------------------------------------- kiểm chéo 23/11/2026: lệch đã sửa ở bản Rust
def ca_kiem_cheo(them, vao):
    # date.fromisoformat của CPython: độ dài tính theo byte UTF-8; dạng không gạch dài 10 byte bỏ qua 2 byte cuối
    for s in ('19741102 ,', '19741102,5', '2310123101', '19741102é', '19741102xW', '1974-11-0W', '19741302ab', '00001102ab', '1974110é',
              '\xa019741102 , ', '1974-1102xx', '1974-11-02'):
        them('gia_tri_D', s, None)
        them('gia_tri_D', s, datetime(1974, 11, 2))
    NF = C._module('core.nhap_don_form')
    for ngay in ('19930506xy', '1993050é', '2026112399'):
        than = NF.FormBody(mau='nnN', du_lieu={'thoi_diem_ngay': ngay}, tb={'ngay': ngay})
        them('chuan_bi_don', than.model_dump(), CU.HOM_NAY)
        them('chuan_bi_thong_bao', than.model_dump())
    # ngay_tu_lich: `ngay` khác None trả nguyên, kể cả khi không phải date
    them('ngay_tu_lich', ' ', (date(1990, 1, 1), '', 'C'))
    them('ngay_tu_lich', 'O', (None, '', 'T'))
    # None tường minh khác giá trị mặc định ('gcn', '')
    them('loc_thong_tin', ' 1962 CMND số 120000019\nBà Trần T', 'O', None)
    them('loc_thong_tin', ' theo hồ sơ 12 | PGĐ\n', '', None)
    for v in list(vao['geojson'].values())[:3]:
        them('geojson', C.giai_ma(v)[0], None)
    for v in list(vao['tong_hop'].values())[:3]:
        them('tong_hop', *C.giai_ma(v)[:9], None)
    # int của Python không tràn: bản Rust nhường thay vì quay vòng i64
    n = 2 ** 63 - 1
    them('gop_phan_loai', [[{'so_thua': 8, 'co_chu': 4, 'can_quy_chu': 4, 'da_quy_chu': n}, {'so_thua': 1, 'co_chu': 0, 'can_quy_chu': 1, 'da_quy_chu': 1}]])
    them('thua_buoc1', {'ket_qua': {'tong_hop': 5, 'ubnd': n}})
    them('to_hai_cap', {'bo': {'xa_moi': {}}}, {'xa_moi': ['1']}, {'xa_cu': [{'ten': 'Xã ', 'to_tu': 1, 'to_den': 30, 'cong': n}]})
    them('tom_tat_ket_qua', {'to': [{'so_thua': 5, 'co_so': 4, 'canh_bao': 0}, {'so_thua': n, 'co_so': 1, 'canh_bao': 3}], 'loi': [], 'tong': None,
                             'huy': False}, 0)
    them('viec_tiep_theo', {'ho_so': 5, 'da_ocr': -n - 1, 'dang_chay': False, 'chua_kiem': 0, 'bao_cao': None})
    # năm 10000: Python ValueError, bản Rust nhường
    them('cac_ky', date(2026, 11, 2), date(9999, 12, 31), 'thang')
    them('chuoi_moc', [(date(9999, 12, 31), {'tong': {}})], 'thang')


def sinh():
    C._nap_duong()
    vao = {ten: {} for ten in C.HAM_UI}

    def them(ten, *a):
        v = C.ma_hoa(list(a))
        vao[ten][json.dumps(v)] = v
    rd = random.Random(20261123)
    for ham in (ca_ra_soat, ca_so, ca_chia_gop, ca_chu, ca_loc, ca_ban_do, ca_tien_do, ca_nhap_don):
        ham(them, rd)
    ca_kiem_cheo(them, vao)
    ra = {ten: [c for c in (S.chay(ten, v) for v in ds.values()) if c] for ten, ds in vao.items()}
    C.ghi_ca('sinh_ui.json', ra)
    so = sum(map(len, ra.values()))
    print(f'sinh_ui.json: {so} ca, {len(ra)} hàm; bỏ {sum(map(len, vao.values())) - so} đầu vào bản Python không nhận; '
          f'hàm không có ca: {[t for t in ra if not ra[t]]}')


if __name__ == '__main__':
    if sys.argv[1:] == ['loc']:
        C._nap_duong()
        S.loc_tep('thu_ui.json')
    else:
        sinh()
