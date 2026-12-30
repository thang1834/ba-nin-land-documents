"""Trang Bản đồ: hình học, nhãn TCVN3, ghép nhãn–đa giác, tọa độ, KML, ghép Bước 1 + cập nhật từ bản đồ/đối chiếu — dữ liệu giả, không cần MicroStation."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'ui'))

from ban_do import ghep, hinh_hoc, kml, nhan, toa_do  # noqa: E402

MA = {'ODT', 'ONT', 'CLN', 'LUC', 'DGT', 'NTS'}


# ---------------------------------------------------------------- hình học
def test_dung_da_giac_luoi_va_canh_cut():
    doan = [[(0, 0), (1, 0), (2, 0)], [(0, 1), (1, 1), (2, 1)], [(0, 2), (1, 2), (2, 2)],
            [(0, 0), (0, 1), (0, 2)], [(1, 0), (1, 1), (1, 2)], [(2, 0), (2, 1), (2, 2)],
            [(1, 1), (1.5, 1.5)]]                                    # cạnh cụt
    dg, tk = hinh_hoc.build_polygons(doan)
    assert len(dg) == 4 and tk['canh_cut'] == 1
    assert all(abs(hinh_hoc.area(p) - 1.0) < 1e-9 for p in dg)


def test_dung_da_giac_noi_chu_t():
    """Đường giữa kết thúc trên đoạn khác mà không có đỉnh (giao chữ T chưa nối) vẫn tách được 2 ô."""
    doan = [[(0, 0), (2, 0)], [(0, 2), (2, 2)], [(0, 0), (0, 2)], [(2, 0), (2, 2)], [(1, 0.01), (1, 1.99)]]
    dg, tk = hinh_hoc.build_polygons(doan)
    assert len(dg) == 2 and tk['canh_cut'] == 0


def test_diem_trong_tam_khung():
    sq = [(0, 0), (4, 0), (4, 2), (0, 2)]
    assert hinh_hoc.point_in_polygon((1, 1), sq) and not hinh_hoc.point_in_polygon((5, 1), sq)
    assert hinh_hoc.center(sq) == (2.0, 1.0)
    assert hinh_hoc.bounding_box(sq) == (0, 0, 4, 2)


# ---------------------------------------------------------------- nhãn
def test_tcvn3():
    assert nhan.tcvn3_to_unicode('NguyÔn V¨n Dòng') == 'Nguyễn Văn Dũng'
    assert nhan.tcvn3_to_unicode('Th«n T¨ng Quang') == 'Thôn Tăng Quang'
    assert nhan.tcvn3_to_unicode('Vũ Văn Lưu') == 'Vũ Văn Lưu'          # đã Unicode
    assert nhan.tcvn3_to_unicode('UBND xã') == 'UBND xã'                # mập mờ, không ép
    assert nhan.tcvn3_to_unicode('Phè III', 'tcvn3') == 'Phố III'       # mập mờ, theo mặc định nhóm


def test_chu_chuyen_ma_hai_lan():
    """04/11/2026: bộ Vũ Xá, Đan Hội-Ở (Cẩm Lý) hiện "ùằ¿VèÊ TrÃ¯ LÂàng" — chữ TCVN3 bị đọc nhầm Windows-1258 rồi lưu UTF-8 có BOM
    vào .dgn, MicroStation trả theo cp1252. ĐÚNG: gỡ từng lớp rồi chuyển TCVN3; byte cp1252 không có (0x90…) và ký tự riêng U+E001
    của MicroStation; chữ TCVN3 / Unicode thường giữ nguyên như trước."""
    def g(s):
        return nhan.decode_texts([{'level': 'L7', 'lines': [s]}])[0]['lines'][0]
    assert g('ï»¿ThÂ«n VÌ£ TrÃ¯ TrÂ¹i') == 'Thôn Vũ Trù Trại'
    assert g('ï»¿RÃ©c Soi, thÂ«n VÌ£ TrÃ¯ LÂµng') == 'Rộc Soi, thôn Vũ Trù Làng'
    assert g('TrÂ\xadÂ¬ng VÂ¨n CÂ\xadÃªng') == 'Trương Văn Cường'                 # không BOM
    assert g('KÄ\x90o chÂ¶o') == 'Kéo chảo'                                    # 0x90: cp1252 không có
    assert g('XÂ· CÂm LÃ½') == 'Xã Cẩm Lý' and g('cÃa thÃ¶a') == 'của thửa'
    assert g('Nguyá»…n VÄƒn A') == 'Nguyễn Văn A'                             # Unicode thật bị đọc theo cp1252
    for s in ('NguyÔn V¨n Dòng', 'BẢN ĐỒ ĐỊA CHÍNH XÃ CẨM LÝ', 'Thôn', '¢n V¨n Vinh', 'UBND x·', ''):
        assert nhan.unwrap_double_encoding(s) == s, s                                   # TCVN3 / Unicode thường: không đụng


def test_ky_tu_microstation_thay_trong_tcvn3():
    """04/11/2026, mọi bộ của Cẩm Lý: MicroStation trả "∅" thay byte TCVN3 "Ø" (ỉ) và "~" thay "Þ" (ị) → chuỗi có "∅" bị coi là
    Unicode, không chuyển ("NguyÔn V¨n Ch∅nh"). ĐÚNG: đổi lại khi đứng sau chữ / ký tự TCVN3; "∅", "~" đứng riêng giữ nguyên; Unicode
    gõ "Ð" (Eth) thay "Đ" → "Đ"."""
    def g(s):
        return nhan.decode_texts([{'level': 'L1', 'lines': [s]}])[0]['lines'][0]
    assert g('NguyÔn H÷u S∅nh') == 'Nguyễn Hữu Sỉnh' and g('Ph¹m ThÞ §∅nh') == 'Phạm Thị Đỉnh'
    assert g('§Æng Th~ T∅nh') == 'Đặng Thị Tỉnh' and g('§¬n v~ ®o ®¹c') == 'Đơn vị đo đạc' and g('T∅ lÖ 1:1000') == 'Tỉ lệ 1:1000'
    assert g('∅ 100') == '∅ 100' and g('a ~ b') == 'a ~ b'
    assert g('Ðào Đăng Nghĩa') == 'Đào Đăng Nghĩa'


def test_giai_ma_theo_nhom():
    texts = [{'level': 'L2', 'lines': ['Hoµng Kh¾c Kh\xad¬ng']}, {'level': 'L2', 'lines': ['Phè III']},
             {'level': 'L1', 'lines': ['81', 'Tạ Thị Thanh', 'UBND xã']}]
    out = nhan.decode_texts(texts)
    assert out[0]['lines'] == ['Hoàng Khắc Khương']
    assert out[1]['lines'] == ['Phố III']                 # cùng level với mẫu TCVN3
    assert out[2]['lines'] == ['81', 'Tạ Thị Thanh', 'UBND xã']   # node Unicode


def test_phan_loai_va_ma():
    assert nhan.classify('81', MA) == ('so', 81)
    assert nhan.classify('263.9', MA) == ('dien_tich', 263.9)
    assert nhan.classify('ODT+CLN', MA) == ('loai_dat', 'ODT+CLN')
    assert nhan.classify('Nguyễn Văn A', MA) == ('ten', 'Nguyễn Văn A')
    assert nhan.classify('/', MA) == (None, None)
    assert nhan.split_lines(['41/268.0', 'ODT']) == ['41', '268.0', 'ODT']
    ma = nhan.land_type_codes_from_json({'landClassificationCodes': {'A': {'items': {'1': {'code': 'ODT', 'subitems': {'x': {'code': 'ONT'}}}}},
                                                               'B': {'code': 'CNV'}}})
    assert ma == {'ODT', 'ONT'}


# ---------------------------------------------------------------- ghép
def _hai_o():
    return [[(0, 0), (10, 0), (10, 10), (0, 10)], [(10, 0), (20, 0), (20, 10), (10, 10)]]


def test_ghep_text_node_gcadas_va_kieu_cu():
    texts = [{'level': 'L1', 'lines': ['12', '100', 'ODT', 'NguyÔn V¨n A', 'TDP Trung'], 'x': 5, 'y': 5},   # [thửa, dt, lđ, chủ, đc]
             {'level': 'L1', 'lines': ['81', '13', 'CLN', 'Trần Thị B', 'Thôn Đông'], 'x': 15, 'y': 5}]     # [tờ, thửa, lđ, chủ, đc]
    thua, tk = ghep.merge_parcels(_hai_o(), texts, MA, sheet_number=81)
    a, b = thua
    assert (a['so_thua'], a['dien_tich'], a['ma_loai_dat'], a['chu'], a['dia_chi']) == (12, 100.0, 'ODT', 'Nguyễn Văn A', 'TDP Trung')
    assert (b['so_thua'], b['ma_loai_dat'], b['chu'], b['dia_chi']) == (13, 'CLN', 'Trần Thị B', 'Thôn Đông')
    assert b['dien_tich'] is None and b['dien_tich_tinh'] == 100.0
    assert tk['co_so_thua'] == 2 and not tk['trung_so_thua']


def test_ghep_text_roi_nhieu_level_va_canh_bao():
    texts = [{'level': 'So', 'lines': ['7'], 'x': 2, 'y': 2}, {'level': 'Dt', 'lines': ['99.5'], 'x': 2, 'y': 3},
             {'level': 'Ld', 'lines': ['LUC'], 'x': 2, 'y': 4}, {'level': 'Cu', 'lines': ['81'], 'x': 3, 'y': 3},   # số tờ: bỏ
             {'level': 'Cu', 'lines': ['120'], 'x': 4, 'y': 4},                                                  # số cũ
             {'level': 'So', 'lines': ['7/50.0'], 'x': 15, 'y': 5},                                              # trùng số 7
             {'level': 'So', 'lines': ['999'], 'x': 50, 'y': 50}]                                                # ngoài đa giác
    thua, tk = ghep.merge_parcels(_hai_o(), texts, MA, sheet_number=81)
    a, b = thua
    assert a['so_thua'] == 7 and a['so_khac'] == [120] and a['dien_tich'] == 99.5 and a['ma_loai_dat'] == 'LUC'
    assert b['so_thua'] == 7 and b['dien_tich'] == 50.0 and 'diện tích nhãn 50.0' in b['canh_bao']
    assert tk['trung_so_thua'] == [7] and 'trùng số thửa 7' in a['canh_bao']
    assert tk['nhan_ngoai_da_giac'] == {'So': 1} and tk['level_so_thua'] == 'So'


def test_ghep_nhan_vao_da_giac_nho_nhat_chua_no():
    """Mạng đường / mương nối thành một mặt mà khối thửa bên trong không chạm mép (hở > 5 cm): mặt đường bao trùm cả khối vì thuật
    toán mặt không trừ lỗ. Nhãn vào đa giác NHỎ NHẤT chứa nó; trước 31/10/2026 vào đa giác đầu tiên nên mặt đường nuốt số cả khối
    (tờ NN Đan Hội 67: một mặt 50 ha giữ 400 số, 253/706 thửa có số)."""
    duong = [(0, 0), (40, 0), (40, 30), (0, 30)]                     # mép ngoài dải đường, bao cả khối bên trong
    khoi = _hai_o()
    khoi = [[(x + 5, y + 5) for x, y in o] for o in khoi]            # hai ô 10×10 trong lòng, không chạm mép đường
    texts = [{'level': 'L1', 'lines': ['12', '100', 'LUC'], 'x': 10, 'y': 10},
             {'level': 'L1', 'lines': ['13', '100', 'LUC'], 'x': 20, 'y': 10},
             {'level': 'L1', 'lines': ['14', 'DGT'], 'x': 35, 'y': 25}]      # nhãn của chính dải đường
    thua, tk = ghep.merge_parcels([duong, *khoi], texts, MA, sheet_number=81)
    assert [t['so_thua'] for t in thua] == [14, 12, 13] and tk['co_so_thua'] == 3
    assert not any('nhiều số thửa' in t['canh_bao'] for t in thua)


def test_ghep_khong_nhan():
    thua, tk = ghep.merge_parcels(_hai_o(), [], MA, sheet_number=1)
    assert all(t['so_thua'] is None and 'không có số thửa' in t['canh_bao'] for t in thua) and tk['co_so_thua'] == 0


# ---------------------------------------------------------------- tọa độ, KML, xuất
def test_vn2000_bac_giang():
    lon, lat = toa_do.vn2000_to_wgs84([406503.33], [2351878.07], 107.0)
    assert abs(lon[0] - 106.101) < 0.002 and abs(lat[0] - 21.259) < 0.002
    assert toa_do.check_bounds(lon[0], lat[0], (105.8, 21.1, 107.2, 21.65))
    assert not toa_do.check_bounds(lon[0], lat[0], (106.5, 21.1, 107.2, 21.65))


def test_xu_ly_tu_raw_va_kml():
    import xuat_ban_do as X
    raw = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': p} for p in
                    [[(0, 0), (10, 0)], [(10, 0), (10, 10)], [(10, 10), (0, 10)], [(0, 10), (0, 0)]]]
           + [{'level': 'Level 63', 'kind': 'line', 'pts': [(-5, -5), (-5, 50)]}],
            'texts': [{'level': 'L1', 'lines': ['5', '100', 'ODT', 'Lê Văn C', 'TDP 1'], 'x': 5, 'y': 5}]}
    # dịch về VN-2000 Bắc Giang để qua kiểm tra khung
    for d in raw['doan']:
        d['pts'] = [(x + 406503, y + 2351807) for x, y in d['pts']]
    raw['texts'][0]['x'] += 406503
    raw['texts'][0]['y'] += 2351807
    assert X.is_grid_segment([(406500, 2351000), (406500, 2352000)]) and not X.is_grid_segment([(406503, 2351807), (406513, 2351807)])
    kq = X.process(raw, 81, MA)
    assert kq['level_ranh'] == 'Level 10' and len(kq['thua']) == 1 and not kq['loi']   # Level 63 không dựng thêm thửa nào → bỏ
    t = kq['thua'][0]
    assert t['so_thua'] == 5 and len(t['wgs84']) == 4 and 21.2 < t['tam'][1] < 21.3
    assert X.sheet_number_from_name('dc85-4.dgn') == [85, 4] and X.sheet_number_from_name('DC81.dgn') == [81]
    root = ET.fromstring(kml.build_kml(kq))
    ns = {'k': 'http://www.opengis.net/kml/2.2'}
    pm = root.findall('.//k:Placemark', ns)
    assert len(pm) == 1 and pm[0].find('k:name', ns).text == '5' and 'Lê Văn C' in pm[0].find('k:description', ns).text


def test_xu_ly_ban_ve_gan_nhu_trong():
    """Bản vẽ không còn đoạn nào làm ranh (trống, chỉ lưới km, chỉ đoạn hai điểm không phải đường thẳng): tờ không có thửa kèm lỗi
    rõ ràng, không vỡ "max() iterable argument is empty"."""
    import xuat_ban_do as X
    for doan in ([], [{'level': 'L1', 'kind': 'line', 'pts': [(406500, 2351000), (406500, 2352000)]}],
                 [{'level': 'L1', 'kind': 'shape', 'pts': [(1, 1), (5, 1)]}]):
        for level in (None, 'L1'):
            kq = X.process({'doan': doan, 'texts': []}, 302, MA, level=level)
            assert kq['thua'] == [] and kq['thong_ke']['so_da_giac'] == 0
            assert kq['loi'].startswith('Bản vẽ không có đoạn nào làm ranh thửa được')


def test_xu_ly_guard_khung_bao_khong_lo_to_167():
    """14/12/2026 (Nghĩa Trung tờ 12 = tờ 2 cấp 167): .dgn dùng level quy hoạch HTKT_GT_* + level 0 trải 10–18 km, exporter tự
    chọn lấy mọi level làm ranh → 1.217 đa giác, 21.911,7 ha phủ cả xã, phải sửa tay bằng --level 5 level ranh thật. Guard:
    tự chọn thì bỏ level khung bao > 5 km (còn level khác) và ghi lý do vào bo_level; --level ép dùng level khổng lồ thì hậu
    kiểm vẫn đặt 'loi' khổng lồ thay vì lặng lẽ ghi tờ hỏng. Tờ thật 313 tờ Việt Yên: rộng nhất 2,58 km, 88,9 ha — không chạm ngưỡng."""
    import xuat_ban_do as X
    x0, y0 = 406503, 2351807
    def o(x, y, canh=100):
        return [[(x, y), (x + canh, y)], [(x + canh, y), (x + canh, y + canh)],
                [(x + canh, y + canh), (x, y + canh)], [(x, y + canh), (x, y)]]
    doan = [{'level': 'TRANHCHAP', 'kind': 'line', 'pts': [(x + x0, y + y0) for x, y in p]}
            for p in o(0, 0) + o(100, 0)]
    # level quy hoạch: khung 15×12 km bao cả hai thửa thật, nét chéo cắt ngang tờ
    doan += [{'level': 'HTKT_GT_DUONG', 'kind': 'line',          # ngũ giác lệch góc: không phải khung tờ chữ nhật bị bỏ sẵn
              'pts': [(x0 - 7000, y0 - 6000), (x0 + 8000, y0 - 6000), (x0 + 8000, y0 + 6000), (x0 - 6500, y0 + 6500),
                      (x0 - 7000, y0 - 6000)]},
             {'level': 'HTKT_GT_DUONG', 'kind': 'line', 'pts': [(x0 - 7000, y0 - 6000), (x0 + 8000, y0 + 6000)]}]
    texts = [{'level': 'L1', 'lines': ['5', '10000', 'LUC'], 'x': x0 + 50, 'y': y0 + 50},
             {'level': 'L1', 'lines': ['6', '10000', 'LUC'], 'x': x0 + 150, 'y': y0 + 50}]
    assert X.level_bboxes(doan)['HTKT_GT_DUONG'] == (15000, 12500)
    kq = X.process({'doan': doan, 'texts': texts}, 167, MA)
    assert kq['level_ranh'] == 'TRANHCHAP' and len(kq['thua']) == 2 and not kq['loi']
    assert 'khung bao 15.0×12.5 km' in kq['thong_ke']['bo_level']['HTKT_GT_DUONG']
    # ép dùng đúng level khổng lồ: không qua guard bỏ level, nhưng hậu kiểm báo lỗi (thửa vẫn ghi để xem lại)
    kq2 = X.process({'doan': doan, 'texts': texts}, 167, MA, level='HTKT_GT_DUONG')
    assert kq2['thua'] and 'khổng lồ so với một tờ địa chính' in kq2['loi'] and '--level' in kq2['loi']
    assert X.oversize_error(kq['thua']) == '' and X.oversize_error([]) == ''


def test_guard_khung_bao_ca_bien_nguong_5km():
    """Ca biên guard khung bao (#1079, rà 20/12/2026; bản Rust gương ở xu_ly.rs): đúng 5.000 m không bị bỏ (ngưỡng là
    > 5.000), 5.001 m thì bỏ khi còn level khác, chỉ cao > 5 km (rộng nhỏ) cũng bỏ vì xét max(rộng, cao); mọi level
    ứng viên đều khổng lồ thì giữ nguyên (file tổng chưa tách khung) và hậu kiểm đặt 'loi' thay vì bỏ sạch ranh."""
    import xuat_ban_do as X
    x0, y0 = 406503, 2351807
    def o(x, y, canh=100):
        return [[(x, y), (x + canh, y)], [(x + canh, y), (x + canh, y + canh)],
                [(x + canh, y + canh), (x, y + canh)], [(x, y + canh), (x, y)]]
    def chay(pts_phu):
        doan = [{'level': 'TRANHCHAP', 'kind': 'line', 'pts': [(x + x0, y + y0) for x, y in p]}
                for p in o(0, 0) + o(100, 0)]
        doan.append({'level': 'PHU', 'kind': 'line', 'pts': pts_phu})
        texts = [{'level': 'L1', 'lines': ['5', '10000', 'LUC'], 'x': x0 + 50, 'y': y0 + 50},
                 {'level': 'L1', 'lines': ['6', '10000', 'LUC'], 'x': x0 + 150, 'y': y0 + 50}]
        return X.process({'doan': doan, 'texts': texts}, 167, MA)
    # ngũ giác lệch góc như ca tờ 167 để không bị bỏ sẵn như khung tờ chữ nhật
    dung = chay([(x0 - 2500, y0 - 50), (x0 + 2500, y0 - 50), (x0 + 2500, y0 + 250),
                 (x0 - 2400, y0 + 250), (x0 - 2500, y0 - 50)])
    assert 'PHU' not in dung['thong_ke']['bo_level'] and not dung['loi']
    qua = chay([(x0 - 2500, y0 - 50), (x0 + 2501, y0 - 50), (x0 + 2501, y0 + 250),
                (x0 - 2400, y0 + 250), (x0 - 2500, y0 - 50)])
    assert qua['level_ranh'] == 'TRANHCHAP' and len(qua['thua']) == 2 and not qua['loi']
    assert 'khung bao 5.0×0.3 km' in qua['thong_ke']['bo_level']['PHU']
    cao = chay([(x0 - 50, y0 - 3000), (x0 + 250, y0 - 3000), (x0 + 250, y0 + 3000),
                (x0 + 150, y0 + 3000), (x0 - 50, y0 - 3000)])
    assert cao['level_ranh'] == 'TRANHCHAP' and len(cao['thua']) == 2
    assert 'khung bao 0.3×6.0 km' in cao['thong_ke']['bo_level']['PHU']
    # mọi level đều khổng lồ: không bỏ level nào, hậu kiểm báo lỗi
    doan = [{'level': 'TRANHCHAP', 'kind': 'line', 'pts': [(x + x0, y + y0) for x, y in p]}
            for p in o(0, 0, 3000) + o(3000, 0, 3000)]
    texts = [{'level': 'L1', 'lines': ['5', '9000000', 'LUC'], 'x': x0 + 1500, 'y': y0 + 1500},
             {'level': 'L1', 'lines': ['6', '9000000', 'LUC'], 'x': x0 + 4500, 'y': y0 + 1500}]
    het = X.process({'doan': doan, 'texts': texts}, 167, MA)
    assert het['level_ranh'] == 'TRANHCHAP' and len(het['thua']) == 2
    assert het['thong_ke']['bo_level'] == {} and 'khổng lồ so với một tờ địa chính' in het['loi']


def test_ghep_so_to_cu_dau_node_va_guard_trung_so_thua_to_100():
    """16/12/2026 (#1115): Bích Động tờ 100 (dc100-19.dgn) có 183/194 đa giác cùng so_thua=19, số đúng ở so_khac.
    Node kiểu cũ [tờ cũ, thửa, …] mà so_to lấy từ tên file là số tờ mới (100) thì đầu node 19 không bị bỏ như số tờ.
    ĐÚNG: đầu node lặp ở đa số node + dòng hai không trùng → số tờ cũ, bỏ đi, thửa lấy dòng hai; tờ vẫn hỏng kiểu
    khác (một số chiếm đa số) thì hậu kiểm dominant_number_error đặt 'loi', không lặng lẽ lên bản đồ."""
    import xuat_ban_do as X
    dg = [[(i * 10, 0), (i * 10 + 10, 0), (i * 10 + 10, 10), (i * 10, 10)] for i in range(12)]
    texts = [{'level': 'L1', 'lines': ['19', str(100 + i), 'ODT'], 'x': i * 10 + 5, 'y': 5} for i in range(12)]
    thua, tk = ghep.merge_parcels(dg, texts, MA, sheet_number=100)
    assert [t['so_thua'] for t in thua] == list(range(100, 112)) and tk['so_to_cu_trong_node'] == 19
    assert not tk['trung_so_thua'] and X.dominant_number_error(thua) == ''
    # ít node lặp đầu thì không đoán là số tờ cũ (giữ cách chọn cũ)
    thua2, tk2 = ghep.merge_parcels(dg[:2], texts[:2], MA, sheet_number=100)
    assert 'so_to_cu_trong_node' not in tk2 and [t['so_thua'] for t in thua2] == [19, 19]
    # guard: ≥20 đa giác và ≥1/2 cùng một số → lỗi; trùng ít thì không
    hong = [{'so_thua': 19}] * 183 + [{'so_thua': i} for i in range(11)]
    assert '183/194 đa giác cùng số thửa 19' in X.dominant_number_error(hong)
    assert X.dominant_number_error([{'so_thua': 7}] * 19 + [{'so_thua': i} for i in range(30)]) == ''
    assert X.dominant_number_error([]) == '' and X.dominant_number_error([{'so_thua': None}] * 30) == ''


def test_tach_giao_cat_khep_mat_khi_duong_cat_cheo_khong_dinh():
    """04/11/2026 (Cẩm Lý tờ 13: Level 25 cắt Level 10 ở 229 chỗ không có đỉnh chung): đường cắt ngang hình vuông, hai đầu vẽ lố
    ra ngoài, không có đỉnh ở chỗ cắt → không tách: một mặt (đường bị tỉa); tach_cat: hai mặt, đoạn lố bị tỉa."""
    vuong = [[(0, 0), (10, 0)], [(10, 0), (10, 10)], [(10, 10), (0, 10)], [(0, 10), (0, 0)]]
    cat = [[(-2, 5), (12, 5)]]
    assert len(hinh_hoc.build_polygons(vuong + cat)[0]) == 1
    dg, tk = hinh_hoc.build_polygons(vuong + cat, split_cut=True)
    assert sorted(round(abs(hinh_hoc.area(p))) for p in dg) == [50, 50] and tk['canh_cut'] == 2


def test_net_lac_noi_ve_goc_toa_do():
    """25/11/2026 (Minh Đức tờ 28 / 38 / 53 / 73 / 75): một nét nối (0, 0) → điểm trong tờ phủ 1,5 tỷ ô lưới 25 m, mỗi tiến trình dựng
    thửa ăn 8–28 GB, việc đọc treo. Cạnh phủ quá O_TOI_DA ô chỉ lấy ô dọc cạnh (vẫn tìm đủ chỗ cắt / chữ T); xu_ly bỏ hẳn nét đó."""
    import xuat_ban_do as X
    a, b = (0.0, 0.0), (409141.1, 2356687.7)
    o = hinh_hoc.cells_for(a, b)
    assert 9 * 10_000 < len(o) < 9 * 200_000 and len(set(o)) == len(o)
    assert hinh_hoc.cells_for((0, 0), (30, 30)) == [(0, 0), (0, 1), (1, 0), (1, 1)]         # cạnh thường: mọi ô khung bao như cũ
    # đoạn dài cắt chéo hình vuông 10 m ở xa gốc, không có đỉnh chung: vẫn tách được hai mặt
    x0, y0 = b[0] * 0.9999 - 5, b[1] * 0.9999 - 5                                      # tâm hình vuông nằm trên đoạn (0, 0) → b
    vuong = [[(x0, y0), (x0 + 10, y0)], [(x0 + 10, y0), (x0 + 10, y0 + 10)], [(x0 + 10, y0 + 10), (x0, y0 + 10)], [(x0, y0 + 10), (x0, y0)]]
    dg, _ = hinh_hoc.build_polygons(vuong + [[a, b]], split_cut=True)
    assert len(dg) == 2
    assert X.has_origin_vertex([(0, 0), (1, 1)]) and X.has_origin_vertex([(5, 5), (0.2, -0.3)]) and not X.has_origin_vertex([(5, 5), (406503, 2351807)])
    raw = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': [(x + 406503, y + 2351807) for x, y in p]} for p in
                    [[(0, 0), (10, 0)], [(10, 0), (10, 10)], [(10, 10), (0, 10)], [(0, 10), (0, 0)]]]
           + [{'level': 'Level 10', 'kind': 'line', 'pts': [(0.0, 0.0), (406508.0, 2351812.0)]}],
           'texts': [{'level': 'L1', 'lines': ['5', '100', 'ODT'], 'x': 406508, 'y': 2351812}]}
    log = []
    kq = X.process(raw, 81, MA, log=log.append)
    assert len(kq['thua']) == 1 and kq['thua'][0]['so_thua'] == 5 and kq['thong_ke']['bo_net_goc'] == 1 and not kq['loi']
    assert any('1 nét lạc nối về gốc tọa độ' in d for d in log)
    raw['doan'].pop()
    assert 'bo_net_goc' not in X.process(raw, 81, MA)['thong_ke']


def test_ghep_nhieu_so_chon_so_khop_dien_tich():
    """04/11/2026 (Cẩm Lý tờ 43): đa giác 342,5 m² chứa nhãn "95 / 3.5" (thửa tí hon không có ranh riêng) và "96 / 342.5" — trước
    chọn số đầu (95), thửa 96 coi như thiếu. ĐÚNG: chọn số có nhãn diện tích đi kèm khớp diện tích tính."""
    da_giac = [[(0, 0), (10, 0), (10, 34.25), (0, 34.25)]]
    texts = [{'level': 'L13', 'lines': [s], 'x': x, 'y': y} for s, x, y in
             (('95', 2, 30), ('3.5', 2, 26.7), ('96', 6, 10), ('342.5', 6, 6.7))]
    t = ghep.merge_parcels(da_giac, texts, MA, 43)[0][0]
    assert t['so_thua'] == 96 and t['so_khac'] == [95] and t['dien_tich'] == 342.5
    texts[3] = {**texts[3], 'lines': ['999.0']}                          # không số nào khớp → giữ cách chọn cũ (số đầu)
    assert ghep.merge_parcels(da_giac, texts, MA, 43)[0][0]['so_thua'] == 95
    # tờ 44: số đầu "65" không kèm nhãn diện tích → không mượn "342.5" của "51" bên cạnh (ghép 1–1 theo khoảng cách)
    texts = [{'level': 'L13', 'lines': [s], 'x': x, 'y': y} for s, x, y in (('65', 2, 20), ('51', 6, 10), ('342.5', 6, 6.7))]
    assert ghep.merge_parcels(da_giac, texts, MA, 44)[0][0]['so_thua'] == 51
    # tờ 116: "159.2" nằm ngay dưới "70" (3,4 m) nhưng cũng ngay trên "82" (3,2 m) — của 70 (bố cục chuẩn: diện tích dưới số)
    texts = [{'level': 'L13', 'lines': [s], 'x': x, 'y': y} for s, x, y in (('70', 5, 20), ('342.5', 4.2, 16.6), ('82', 4.1, 13.4),
                                                                            ('36.7', 3.2, 10))]
    assert ghep.merge_parcels(da_giac, texts, MA, 116)[0][0]['so_thua'] == 70
    # 16/12/2026 (Hồng Thái tờ 27 = tờ 345): đa giác CLN 473,5 m² chứa nhãn leader "246" của thửa nhỏ bên cạnh và node
    # "249 / 473.5 / CLN" ở level khác level chủ đạo — trước gán 246, đúng là 249 (345_249 trong phân loại, không có 345_246)
    da_giac = [[(0, 0), (20, 0), (20, 23.675), (0, 23.675)]]                     # 473,5 m²
    texts = [{'level': 'L13', 'lines': ['246'], 'x': 2, 'y': 5},
             {'level': 'L99', 'lines': ['249', '473.5', 'CLN'], 'x': 10, 'y': 15}]
    t = ghep.merge_parcels(da_giac, texts, MA, 27)[0][0]
    assert t['so_thua'] == 249 and t['so_khac'] == [246] and t['dien_tich'] == 473.5, t
    # nhiều số mà diện tích không chọn được → cảnh báo riêng để rà soát sau import
    texts[1] = {**texts[1], 'lines': ['249', '999.0', 'CLN']}
    t = ghep.merge_parcels(da_giac, texts, MA, 27)[0][0]
    assert 'nhiều số thửa chưa chọn được theo diện tích: [246, 249]' in t['canh_bao'], t


def test_ghep_nhan_dat_nho_vao_thua_khong_so():
    """14/11/2026 (Cẩm Lý tờ 25: dựng đủ 938 thửa = số ghi mà thiếu 68 số, 66 thửa không số): thửa nhỏ / dải mương có nhãn đặt nhờ —
    trong thửa bên cạnh ("65 / 8.6 / DGT" nằm trong thửa 51) hoặc ngoài mọi thửa ("70" + "12.0" ngay dưới) → số về thửa không số gần
    đó có diện tích tính khớp diện tích nhãn, kèm cảnh báo; thửa chứa nhãn bỏ số đó khỏi số khác. Không khớp diện tích / quá xa → giữ
    không số."""
    lon = [(0, 0), (40, 0), (40, 17.135), (0, 17.135)]                 # 685.4 m²
    nho = [(40, 0), (42, 0), (42, 4.3), (40, 4.3)]                     # 8.6 m², không nhãn
    dai = [(0, 17.135), (40, 17.135), (40, 17.435), (0, 17.435)]       # 12.0 m², không nhãn
    xa = [(200, 0), (202, 0), (202, 4.3), (200, 4.3)]                  # 8.6 m² nhưng cách xa
    texts = [{'level': 'L13', 'lines': ['51', '685.4', 'LUC'], 'x': 10, 'y': 8},
             {'level': 'L13', 'lines': ['65', '8.6', 'DGT'], 'x': 37, 'y': 3},
             {'level': 'L13', 'lines': ['70'], 'x': 20, 'y': 25}, {'level': 'L13', 'lines': ['12.0'], 'x': 20, 'y': 21.7}]
    thua, tk = ghep.merge_parcels([lon, nho, dai, xa], texts, MA, 44)
    so = {i: (t['so_thua'], t['dien_tich'], t['ma_loai_dat']) for i, t in enumerate(thua)}
    assert so == {0: (51, 685.4, 'LUC'), 1: (65, 8.6, 'DGT'), 2: (70, 12.0, ''), 3: (None, None, '')}, so
    assert thua[0]['so_khac'] == [] and 'nhiều số thửa' not in thua[0]['canh_bao'], thua[0]
    assert thua[1]['canh_bao'] == 'số thửa lấy từ nhãn đặt ngoài thửa (cách 3 m)', thua[1]['canh_bao']
    assert thua[2]['canh_bao'].startswith('số thửa lấy từ nhãn đặt ngoài thửa (cách 8 m)') and tk['ghep_nhan_dat_nho'] == 2
    # diện tích nhãn không khớp thửa không số nào → không ghép
    texts[1] = {**texts[1], 'lines': ['65', '30.0', 'DGT']}
    assert ghep.merge_parcels([lon, nho, dai, xa], texts, MA, 44)[0][1]['so_thua'] is None


def test_ghep_guard_so_thua_0_va_don_canh_bao_sau_ghep_dat_nho():
    """17/12/2026 (#1115): số thửa đánh từ 1 — nhãn "0" không phải số thửa (Minh Đức tờ 48 = 278: 278_0, đúng 276).
    Trước: đa giác chỉ có nhãn "0" mang so_thua=0 không cảnh báo; "0" lọt vào so_khac / cảnh báo nhiều số.
    Kèm: nhãn đất nhỏ đã ghép về thửa của nó thì thửa chứa nhãn bỏ cả cảnh báo "chưa chọn được theo diện tích"
    (trước chỉ bỏ so_khac + cảnh báo "nhiều số thửa trong một thửa", cảnh báo mới của #1114 sót lại)."""
    dg = [[(0, 0), (20, 0), (20, 10.6), (0, 10.6)]]                       # 212 m²
    t, tk = ghep.merge_parcels(dg, [{'level': 'L13', 'lines': ['0'], 'x': 2, 'y': 5}], MA, sheet_number=48)
    assert t[0]['so_thua'] is None and 'không có số thửa' in t[0]['canh_bao'] and tk['co_so_thua'] == 0, t
    texts = [{'level': 'L13', 'lines': ['0'], 'x': 2, 'y': 5},
             {'level': 'L99', 'lines': ['276', '212.0', 'ONT'], 'x': 10, 'y': 5}]
    t = ghep.merge_parcels(dg, texts, MA, sheet_number=48)[0][0]
    assert t['so_thua'] == 276 and t['so_khac'] == [] and 'nhiều số thửa' not in t['canh_bao'], t
    # node "0 / diện tích khớp" cũng không thắng số thật rời
    texts = [{'level': 'L13', 'lines': ['0', '212.0', 'ONT'], 'x': 2, 'y': 5},
             {'level': 'L13', 'lines': ['276'], 'x': 10, 'y': 5}]
    assert ghep.merge_parcels(dg, texts, MA, sheet_number=48)[0][0]['so_thua'] == 276
    # tờ 1 thửa 1 (số trùng số tờ, không còn số nào khác) vẫn giữ
    assert ghep.merge_parcels(_hai_o()[:1], [{'level': 'L1', 'lines': ['1'], 'x': 5, 'y': 5}], MA, sheet_number=1)[0][0]['so_thua'] == 1
    # cảnh báo "chưa chọn được" dọn sau khi nhãn đất nhỏ về thửa của nó
    lon = [(0, 0), (40, 0), (40, 17.135), (0, 17.135)]                    # 685.4 m², nhãn diện tích không khớp
    nho = [(40, 0), (42, 0), (42, 4.3), (40, 4.3)]                        # 8.6 m², không nhãn
    texts = [{'level': 'L13', 'lines': ['51', '999.0', 'LUC'], 'x': 10, 'y': 8},
             {'level': 'L13', 'lines': ['65', '8.6', 'DGT'], 'x': 37, 'y': 3}]
    thua, tk = ghep.merge_parcels([lon, nho], texts, MA, sheet_number=44)
    assert thua[1]['so_thua'] == 65 and tk['ghep_nhan_dat_nho'] == 1
    assert thua[0]['so_khac'] == [] and 'nhiều số thửa' not in thua[0]['canh_bao'], thua[0]


def test_xu_ly_level_ranh_chuan_va_level_chinh_ly():
    """14/11/2026 (ảnh người dùng: Cẩm Lý tờ 117 khung trong Level 62 vẽ bằng 4 nét rời thành "thửa" 49 ha phủ cả tờ; tờ 80 / 83 ranh
    xứ đồng Level 45; tờ 41 cả một tờ khác ở Level 49 dán đè): dựng từ level ranh chuẩn 10 / 23 / 31 / 32, giữ thửa không nhãn trên
    các level đó (thửa chưa quy chủ); level khác chỉ thêm khi dựng thêm thửa khớp diện tích nhãn mà không đẻ mặt không nhãn (thửa
    tách chỉnh lý ở Level 2 — tờ 89 thửa 120–123). Bỏ: khung, xứ đồng, nét chia không có nhãn (Level 58), ký hiệu. --level: chỉ dùng
    đúng các level đó."""
    import xuat_ban_do as X
    x0, y0 = 406503, 2351807
    def d(level, *pts):
        return {'level': level, 'kind': 'line', 'pts': [(x0 + x, y0 + y) for x, y in pts]}
    doan = [d('Level 10', (0, 0), (100, 0)), d('Level 10', (100, 0), (100, 100)), d('Level 10', (100, 100), (0, 100)),
            d('Level 10', (0, 100), (0, 0)), d('Level 10', (40, 0), (40, 100)),
            d('Level 31', (35, 50), (60, 50)), d('Level 31', (60, 50), (80, 50)), d('Level 31', (80, 50), (105, 50)),
            d('Level 31', (100, 20), (130, 20), (130, 80), (100, 80)),
            d('Level 10', (130, 80), (160, 80), (160, 50), (130, 50)),                                  # thửa không nhãn ở Level 10: giữ
            d('Level 58', (130, 50), (160, 50)), d('Level 58', (160, 50), (160, 20), (130, 20)),      # mặt không nhãn ở Level 58: bỏ
            d('Level 2', (70, 50), (70, 100)),                                                        # chỉnh lý: tách thửa 7 / 8
            d('Level 62', (-50, -50), (250, -50)), d('Level 62', (250, -50), (250, 250)),             # khung trong 4 nét rời
            d('Level 62', (250, 250), (-50, 250)), d('Level 62', (-50, 250), (-50, -50)),
            # ranh xứ đồng: cắt ngang thửa 1, 3, 4 (đi qua giữa các ô, không trùng ranh)
            d('Level 45', (-5, 30), (20, 30)), d('Level 45', (20, 30), (55, 30)), d('Level 45', (55, 30), (135, 35))]
    doan += [d('Level 11', (5 + i, 5), (5.5 + i, 5.5)) for i in range(6)]                        # ký hiệu lúa
    texts = [{'level': 'Level 13', 'lines': [s], 'x': x0 + x, 'y': y0 + y} for s, x, y in
             (('1', 20, 60), ('4000.0', 20, 56.7), ('7', 55, 75), ('1500.0', 55, 71.7), ('8', 85, 75), ('1500.0', 85, 71.7),
              ('3', 70, 15), ('3000.0', 70, 11.7), ('4', 115, 50), ('1800.0', 115, 46.7))]
    log = []
    kq = X.process({'doan': doan, 'texts': texts}, 9, MA, log=log.append)
    assert kq['level_ranh'] == 'Level 10+Level 2+Level 31', kq['level_ranh']
    bo = kq['thong_ke']['bo_level']
    assert bo['Level 11'] == 'ký hiệu', bo
    assert {lv for lv, ly_do in bo.items() if ly_do.startswith('ngoài phân lớp ranh chuẩn')} == {'Level 45', 'Level 58', 'Level 62'}, bo
    so = sorted((t['so_thua'] or 0, round(t['dien_tich_tinh'])) for t in kq['thua'])
    assert so == [(0, 900), (1, 4000), (3, 3000), (4, 1800), (7, 1500), (8, 1500)], so           # 0: thửa không nhãn Level 10
    assert any('thêm level "Level 2" (ngoài phân lớp chuẩn): thêm 2 thửa khớp diện tích nhãn' in s for s in log), log
    chi_dinh = X.process({'doan': doan, 'texts': texts}, 9, MA, level='Level 10')
    assert chi_dinh['level_ranh'] == 'Level 10' and sorted(t['so_thua'] for t in chi_dinh['thua'] if t['so_thua']) == [1, 7]


def test_lech_so_ghi_tach_thieu_so_moi_khong_so_trung():
    """14/11/2026 (Cẩm Lý tờ 124 ghi 374 thửa, dựng 375: bỏ 6 số khi chỉnh lý, cấp 7 số 375–381): độ lệch so với "Tổng số thửa"
    tách thành số thiếu, số mới (ngoài 1…N), thửa không số, thửa trùng số — số dựng = N − thiếu + mới + không số + trùng; in cuối
    dòng log của tờ, trang Quản trị đọc lại thành cột của bảng Chi tiết tờ."""
    import xuat_ban_do as X
    from core import ban_do as BD
    thua = [{'so_thua': s} for s in (1, 2, 2, 4, 6, 7, None, 0)]
    l = X.number_deviation(thua, 5)
    assert l == {'thieu': [3, 5], 'so_moi': [0, 6, 7], 'khong_so': 1, 'trung': 1}
    assert len(thua) == 5 - len(l['thieu']) + len(l['so_moi']) + l['khong_so'] + l['trung']
    assert X.number_deviation(thua, None) is None
    duoi = X.describe_deviation({'tong_so_thua_ghi': 5, 'lech_so_ghi': l})
    assert duoi == ', tờ ghi 5 thửa (thiếu 2 số, 3 số mới, 1 không số, 1 trùng)' and X.describe_deviation({'tong_so_thua_ghi': None}) == ''
    kq = BD.read_result('GIAI ĐOẠN 2/2: dựng thửa 1 tờ\n  [1/1] tờ 9 (DC9.dgn): level "Level 10", 8 thửa, 7 có số thửa, 0 đoạn cụt '
                        'bị bỏ, trùng số [2], 2 cảnh báo' + duoi + '\n')['to'][0]
    assert (kq['tong_ghi'], kq['thieu'], kq['so_moi'], kq['khong_so'], kq['trung'], kq['canh_bao']) == (5, 2, 3, 1, 1, 2)


def test_xu_ly_to_khong_theo_phan_lop_chuan_dung_moi_level():
    """Tờ vẽ ranh ở level riêng (Đan Hội-Ở tờ 48–58: Level 24, 25…; level chuẩn gần như trống): level chuẩn dựng < một nửa số thửa
    khớp của mọi level → dùng mọi level có nét như trước 14/11/2026, vẫn bỏ level cắt ngang thửa khớp diện tích nhãn (Level 45)."""
    import xuat_ban_do as X
    x0, y0 = 406503, 2351807
    def d(level, *pts):
        return {'level': level, 'kind': 'line', 'pts': [(x0 + x, y0 + y) for x, y in pts]}
    # 6 thửa 50 × 100 m (Level 24 khung + hàng giữa, Level 25 hai đường chia), một thửa nhỏ Level 10; xứ đồng cắt hàng dưới
    doan = [d('Level 24', (0, 0), (150, 0), (150, 200), (0, 200), (0, 0)), d('Level 24', (0, 100), (150, 100)),
            d('Level 25', (50, 0), (50, 200)), d('Level 25', (100, 0), (100, 200)),
            d('Level 10', (300, 0), (310, 0), (310, 10), (300, 10), (300, 0)),
            d('Level 45', (-5, 30), (20, 30)), d('Level 45', (20, 30), (75, 31)), d('Level 45', (75, 31), (155, 35))]
    nhan_thua = [('1', 25, 60), ('2', 75, 60), ('3', 125, 60), ('4', 25, 160), ('5', 75, 160), ('6', 125, 160)]
    texts = [{'level': 'Level 13', 'lines': [s], 'x': x0 + x, 'y': y0 + y} for s, x, y in
             [*nhan_thua, *[('5000.0', x, y - 3.3) for _, x, y in nhan_thua], ('7', 305, 6), ('100.0', 305, 3)]]
    log = []
    kq = X.process({'doan': doan, 'texts': texts}, 50, MA, log=log.append)
    assert kq['level_ranh'] == 'Level 10+Level 24+Level 25', kq['level_ranh']
    assert kq['thong_ke']['bo_level']['Level 45'].startswith('cắt ngang 3 thửa')
    assert sorted(t['so_thua'] for t in kq['thua']) == [1, 2, 3, 4, 5, 6, 7]
    assert any('tờ không theo phân lớp chuẩn' in s for s in log), log


def test_xu_ly_bo_duong_dong_muc_va_nhan_do_cao():
    """05/11/2026 (Cẩm Lý tờ 1, ảnh người dùng gửi): 195 đường đồng mức Level 25/26 cắt 3 thửa rừng thành dải, nhãn độ cao Level 27
    ("250", "300") thành số thửa, điểm độ cao Level 28 ("429,2") thành diện tích. ĐÚNG: bỏ level đồng mức (số level 25/26, nét
    nhiều đỉnh) và nhãn độ cao; thửa trùng số tờ (thửa 1 tờ 1) vẫn có số khi đa giác không còn số nào khác."""
    import xuat_ban_do as X
    x0, y0 = 406503, 2351807
    def d(level, *pts):
        return {'level': level, 'kind': 'line', 'pts': [(x0 + x, y0 + y) for x, y in pts]}
    doan = [d('10', (0, 0), (100, 0), (100, 100), (0, 100), (0, 0)), d('Level 40', (50, 0), (50, 100))]
    doan += [d('Level 25', (-1, 5 + 9 * k), *[(x, 5 + 9 * k + (x % 7) / 10) for x in range(5, 100, 9)], (101, 5 + 9 * k))
             for k in range(11)]                                                                  # 11 đường, 14 đỉnh mỗi đường
    t = [('1', 25, 50), ('5000.0', 25, 46.7), ('2', 75, 50), ('5000.0', 75, 46.7),
         ('250', 20, 14), ('300', 70, 23), ('256,9', 30, 80), ('.', 30, 79.5), ('429,2', 80, 80), ('.', 80, 79.5)]
    lv = {'250': 'Level 27', '300': 'Level 27', '256,9': 'Level 28', '429,2': 'Level 28', '.': 'Level 28'}
    texts = [{'level': lv.get(s, 'Level 13'), 'lines': [s], 'x': x0 + x, 'y': y0 + y} for s, x, y in t]
    kq = X.process({'doan': doan, 'texts': texts}, 1, MA)
    assert kq['thong_ke']['bo_level'] == {'Level 25': 'đồng mức'}
    assert sorted((t['so_thua'], t['dien_tich']) for t in kq['thua']) == [(1, 5000.0), (2, 5000.0)]
    assert X.elevation_levels(texts) == {'Level 27', 'Level 28'}


def test_tong_so_thua_ghi_va_bo_canh_khung_bang():
    """05/11/2026: dưới khung tờ ghi "Tổng số thửa : 37" → đối chiếu (cột Tờ ghi trang Bản đồ). Khung, bảng (ghi chú thửa nhỏ — ô có
    số 1…N thành thửa trùng số; tờ 9 Level 55 bảng 219 ô) vẽ bằng cạnh đứng / ngang tuyệt đối: bỏ các cạnh đó; level còn nét xiên
    (mép đường cùng level với khung) giữ phần xiên; level không còn nét nào ghi vào bo_level."""
    import xuat_ban_do as X
    assert X.written_parcel_total([{'level': '_0', 'lines': ['Tổng số thửa : 37'], 'x': 0, 'y': 0}]) == 37
    assert X.written_parcel_total([]) is None
    bang = [{'level': 'Level 55', 'kind': 'line', 'pts': [(0, 10 * i), (100, 10 * i)]} for i in range(11)]         + [{'level': 'Level 55', 'kind': 'line', 'pts': [(10 * i, 0), (10 * i, 100)]} for i in range(11)]
    lan = [{'level': 'Level 63', 'kind': 'line', 'pts': [(0, 200), (0, 300), (50, 330), (90, 360), (90, 400)]}]         + [{'level': 'Level 63', 'kind': 'line', 'pts': [(200 + i, 0), (200 + i, 50)]} for i in range(20)]
    ranh = [{'level': 'Level 10', 'kind': 'line', 'pts': [(0.3 * i, 500), (0.3 * i + 7, 520)]} for i in range(30)]
    bo = {}
    doan, net = X.frame_segments(bang + lan + ranh, bo)
    assert bo == {'Level 55': 'khung, lưới, bảng'} and net == {'Level 63': 22}
    assert [d['pts'] for d in doan if d['level'] == 'Level 63'] == [[(0, 300), (50, 330), (90, 360)]]
    assert sum(1 for d in doan if d['level'] == 'Level 10') == 30


def test_doc_ban_ve_gan_nhu_trong_ghi_to_kem_loi(tmp_path, capsys):
    """Như file DC302.dgn lúc chạy thật 27/10/2026: lần đọc vẫn xong, ghi tờ không có thửa kèm lỗi, script trả mã 1 như tờ lỗi khác."""
    import json
    import xuat_ban_do as X
    out = tmp_path / 'ban_do'
    (out / 'raw').mkdir(parents=True)
    (out / 'raw' / '302.raw.json').write_text(json.dumps(
        {'doan': [{'level': 'L1', 'kind': 'line', 'pts': [[406500, 2351000], [406500, 2352000]]}], 'texts': []}), encoding='utf-8')
    assert X.main(['--dgn', str(tmp_path / 'DC302.dgn'), '--out', str(out), '--tu-raw', '--song-song', '1']) == 1
    tj = json.loads((out / '302.json').read_text(encoding='utf-8'))
    assert tj['thua'] == [] and tj['nguon'] == 'DC302.dgn' and tj['loi'].startswith('Bản vẽ không có đoạn nào làm ranh thửa được')
    o = capsys.readouterr().out
    assert 'max() iterable argument is empty' not in o and 'XONG: 0/1 tờ' in o


def test_doc_dxf_phan_tu_lat_guong_ra_toa_do_that(tmp_path):
    """Phần tử lật gương (extrusion 0,0,−1) ghi tọa độ trong hệ riêng (OCS, x đổi dấu): TEXT (cả căn khác trái-dưới), LWPOLYLINE, POLYLINE 2D
    — đặt thẳng hay nằm trong block lật — phải ra đúng tọa độ bản vẽ như phần tử thường; LINE, MTEXT vốn đã ghi tọa độ bản vẽ."""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    from ban_do import doc_dgn
    goc = [(600100.5, 2346000.25), (600120.5, 2346000.25), (600120.5, 2346010.25)]

    def ve(dich, lat):
        doc = ezdxf.new('R2010')
        msp, o = doc.modelspace(), {'extrusion': (0, 0, -1)} if lat else {}
        ocs = [(-x, y) for x, y in goc] if lat else goc
        msp.add_lwpolyline(ocs, close=True, dxfattribs={'layer': 'lw', **o})
        msp.add_polyline2d(ocs, dxfattribs={'layer': 'pl', **o})
        msp.add_text('15', dxfattribs={'layer': 'chu', **o}).set_placement(ocs[0])
        msp.add_text('16', dxfattribs={'layer': 'giua', **o}).set_placement(ocs[1], align=TextEntityAlignment.MIDDLE_CENTER)
        msp.add_line(goc[0], goc[1], dxfattribs={'layer': 'ln', **o})
        msp.add_mtext('17', dxfattribs={'layer': 'mt', 'insert': goc[2], **o})
        khoi = doc.blocks.new('K')
        khoi.add_text('18', dxfattribs={'layer': 'trong'}).set_placement((-2 if lat else 2, 3))
        khoi.add_lwpolyline([(-1 if lat else 1, 0), (-5 if lat else 5, 4)], dxfattribs={'layer': 'trong'})
        msp.add_blockref('K', goc[0], dxfattribs={'xscale': -1 if lat else 1})      # cell lật gương quanh điểm chèn
        doc.saveas(dich)
        return doc_dgn.read_dxf(dich, log=lambda s: None)

    thuong, lat = ve(tmp_path / 'thuong.dxf', False), ve(tmp_path / 'lat.dxf', True)
    assert len(thuong['texts']) == 4 and len(thuong['doan']) == 4
    assert thuong['doan'][0]['pts'] == goc and [(t['x'], t['y']) for t in thuong['texts'][:2]] == goc[:2]
    for a, b in zip(thuong['doan'], lat['doan']):
        assert (a['level'], a['kind']) == (b['level'], b['kind']) and [p for q in b['pts'] for p in q] == pytest.approx([p for q in a['pts'] for p in q], abs=1e-9)
    for a, b in zip(thuong['texts'], lat['texts']):
        assert (a['level'], a['lines']) == (b['level'], b['lines']) and (b['x'], b['y']) == pytest.approx((a['x'], a['y']), abs=1e-9)


@pytest.mark.doc_dgn_that
@pytest.mark.ma_nguon
def test_may_khong_doc_duoc_dgn_mot_loi_khong_lo_lenh(tmp_path, monkeypatch, capsys):
    """03/11/2026 (chạy trên macOS: mỗi file một dòng "Thiếu pywin32 (pip install pywin32)"): máy không phải Windows → lượt đọc in MỘT
    dòng lỗi chung, không mở MicroStation, câu không có lệnh dòng lệnh; trang Bản đồ (core.ban_do.ket_qua_doc) gom thành một lỗi
    "Đọc bản đồ" có gợi ý đọc ở máy Windows. Windows mà thiếu pywin32 → câu riêng, cũng không có lệnh pip.
    Giả sys.platform chỉ tác dụng trên mã nguồn: Nuitka gấp `sys.platform` thành hằng lúc biên dịch → bỏ qua trên bản đóng gói (07/11/2026)."""
    import sys
    import xuat_ban_do as X
    from ban_do import doc_dgn
    from core import ban_do as BD
    monkeypatch.setattr(sys, 'platform', 'darwin')
    assert doc_dgn.can_read() == (False, doc_dgn.NOT_WINDOWS)
    ten = ('DC81.dgn', 'DC82.dgn', 'tong.dgn')
    for t in ten:
        (tmp_path / t).write_bytes(b'')
    out = tmp_path / 'ban_do'
    assert X.main(['--dgn', *[str(tmp_path / t) for t in ten], '--out', str(out), '--song-song', '1', '--phien-ms', '1']) == 1
    o = capsys.readouterr().out
    assert [d for d in o.splitlines() if '✗' in d] == [f'✗ {doc_dgn.NOT_WINDOWS} — 3 file cần đọc qua MicroStation chưa đọc'], o
    assert 'pip' not in o and 'pywin32' not in o
    kq = BD.read_result(o)
    assert len(kq['loi']) == 1 and kq['loi'][0]['ten'] == 'Đọc bản đồ' and 'máy Windows' in kq['loi'][0]['goi_y'], kq['loi']
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setitem(sys.modules, 'win32com', None)               # import win32com.client → ImportError
    assert doc_dgn.can_read() == (False, doc_dgn.MISSING_PYWIN32) and 'pip' not in doc_dgn.MISSING_PYWIN32


def test_file_tong_ten_khong_co_so_van_tach_theo_khung(tmp_path, capsys):
    """03/11/2026: file tổng đặt tên không có số ("tong.dgn") trước đây bị loại trước khi đọc ("không đoán được số tờ từ tên file, dùng
    --to") nên không bao giờ được tách; nay đọc trước (dữ liệu thô lưu theo tên file: raw/_tong_<tên>.raw.json) rồi tách theo khung
    "TỜ SỐ N" như file tổng có số. File không số mà không phải file tổng → một lỗi, câu không có cờ dòng lệnh."""
    import hashlib
    import json
    import xuat_ban_do as X
    x0, y0 = 406503, 2351807                                         # VN-2000 Bắc Giang để qua kiểm tra khung
    doan, texts = [], []
    for k, so in enumerate((81, 82)):
        a = x0 + 700 * k
        doan.append({'level': 'Level 63', 'kind': 'shape', 'pts': [[a, y0], [a + 700, y0], [a + 700, y0 + 700], [a, y0 + 700], [a, y0]]})
        texts.append({'level': 'Level 63', 'lines': [f'TỜ SỐ {so}'], 'x': a + 350, 'y': y0 - 20})
        b, c = a + 300, y0 + 300                                     # một thửa 10 m trong mỗi khung
        doan += [{'level': 'Level 10', 'kind': 'line', 'pts': p} for p in
                 ([[b, c], [b + 10, c]], [[b + 10, c], [b + 10, c + 10]], [[b + 10, c + 10], [b, c + 10]], [[b, c + 10], [b, c]])]
        texts.append({'level': 'L1', 'lines': ['5', '100', 'ODT', 'Lê Văn C', 'TDP 1'], 'x': b + 5, 'y': c + 5})
    out = tmp_path / 'ban_do'
    (out / 'raw').mkdir(parents=True)
    (out / 'raw' / '_tong_tong.raw.json').write_text(json.dumps({'doan': doan, 'texts': texts}), encoding='utf-8')
    (tmp_path / 'tong.dgn').write_bytes(b'')
    assert X.main(['--dgn', str(tmp_path / 'tong.dgn'), '--out', str(out), '--tu-raw', '--song-song', '1']) == 0, capsys.readouterr().out
    o = capsys.readouterr().out
    assert 'file tổng: 2 khung tờ' in o and 'không đoán được số tờ' not in o, o
    for so in (81, 82):
        tj = json.loads((out / f'{so}.json').read_text(encoding='utf-8'))
        assert tj['nguon'] == 'tong.dgn' and len(tj['thua']) == 1, (so, tj.get('loi'))
        assert tj['sha_nguon'] == hashlib.sha256(b'').hexdigest()            # sha256 .dgn lúc đọc (04/11/2026)
    (out / 'raw' / '_tong_le.raw.json').write_text(json.dumps({'doan': doan[1:5], 'texts': []}), encoding='utf-8')
    (tmp_path / 'le.dgn').write_bytes(b'')
    assert X.main(['--dgn', str(tmp_path / 'le.dgn'), '--out', str(out), '--tu-raw', '--song-song', '1']) == 1
    o = capsys.readouterr().out
    assert '✗ không đoán được số tờ: tên file không có số tờ' in o and '--to' not in o, o


# ---------------------------------------------------------------- ui/core/ban_do
def _to_json():
    return {'to': 81, 'thua': [
        {'so_thua': 1, 'so_khac': [], 'ma_loai_dat': 'ODT', 'dien_tich': 100.0, 'dien_tich_tinh': 100.2, 'chu': 'A', 'dia_chi': '',
         'ghi_chu': '', 'canh_bao': '', 'vn2000': [], 'wgs84': [(106.1, 21.2), (106.2, 21.2), (106.2, 21.3)], 'tam': (106.15, 21.23)},
        {'so_thua': 2, 'so_khac': [], 'ma_loai_dat': 'CLN', 'dien_tich': 50.0, 'dien_tich_tinh': 50.0, 'chu': '', 'dia_chi': '',
         'ghi_chu': '', 'canh_bao': '', 'vn2000': [], 'wgs84': [(106.3, 21.2), (106.4, 21.2), (106.4, 21.3)], 'tam': (106.35, 21.23)},
        {'so_thua': 3, 'so_khac': [], 'ma_loai_dat': 'ODT', 'dien_tich': None, 'dien_tich_tinh': 70.0, 'chu': 'C', 'dia_chi': '',
         'ghi_chu': '', 'canh_bao': '', 'vn2000': [], 'wgs84': [(106.5, 21.2), (106.6, 21.2), (106.6, 21.3)], 'tam': (106.55, 21.23)},
    ]}


def _gd1():
    return {'81_1': {'Mã tờ-thửa': '81_1', 'Số tờ bản đồ': '81', 'Số thứ tự thửa đất': '1', 'Sheet nguồn': 'Đất ở - Có chủ', 'Tên chủ': 'Anh A',
                     'Thông tin chủ': 'A', 'Mã loại đất': 'ODT', 'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': '100',
                     'Địa chỉ thửa đất chi tiết': 'TDP 1', 'Lý do rà soát': ''},
            '81_2': {'Mã tờ-thửa': '81_2', 'Số tờ bản đồ': '81', 'Số thứ tự thửa đất': '2', 'Sheet nguồn': 'NN - Chưa có chủ', 'Tên chủ': '',
                     'Thông tin chủ': '', 'Mã loại đất': 'LUC', 'Tên loại đất': '', 'Diện tích': '80', 'Địa chỉ thửa đất chi tiết': '',
                     'Lý do rà soát': ''},
            '81_9': {'Mã tờ-thửa': '81_9', 'Số tờ bản đồ': '81', 'Số thứ tự thửa đất': '9', 'Sheet nguồn': 'Đất UBND', 'Tên chủ': 'UBND',
                     'Thông tin chủ': '', 'Mã loại đất': 'DGT', 'Tên loại đất': '', 'Diện tích': '10', 'Địa chỉ thửa đất chi tiết': '',
                     'Lý do rà soát': ''},
            '82_1': {'Mã tờ-thửa': '82_1', 'Số tờ bản đồ': '82', 'Số thứ tự thửa đất': '1', 'Sheet nguồn': 'Đất ở - Có chủ', 'Tên chủ': 'B',
                     'Thông tin chủ': '', 'Mã loại đất': 'ODT', 'Tên loại đất': '', 'Diện tích': '1', 'Địa chỉ thửa đất chi tiết': '',
                     'Lý do rà soát': ''}}


def _cap_nhat():
    return {'81_1': {'Mã tờ-thửa': '81_1', 'Số tờ bản đồ': '81', 'Số thứ tự thửa đất': '1', 'Chủ sử dụng xác minh': 'Nguyễn Văn A',
                     'Xác minh chủ': 'Đã xác minh', 'Tình trạng cấp GCN': 'Đã cấp', 'Số điện thoại': '', 'Ghi chú': '', 'Cập nhật lúc': 'x'}}


def test_ghep_trang_thai_geojson_khung():
    from core import ban_do as BD
    thua = BD.merge_parcels(_to_json(), _gd1(), _cap_nhat())
    assert [t['trang_thai'] for t in thua] == ['Đã xác minh', 'Chưa có chủ', 'Không có trong danh sách phân loại']
    assert thua[0]['chu_gd1'] == 'Anh A' and thua[0]['chu_xac_minh'] == 'Nguyễn Văn A' and thua[0]['ma_to_thua'] == '81_1'
    assert thua[0]['da_cap_nhat'] and not thua[1]['da_cap_nhat']
    assert BD.merge_parcels(_to_json(), _gd1())[0]['trang_thai'] == 'Có chủ'                 # không có cập nhật → theo sheet Bước 1
    assert BD.parcel_status({'Sheet nguồn': 'Đất UBND'}) == 'Đất UBND' and BD.parcel_status({'Sheet nguồn': 'Đất khác'}) == 'Khác'
    assert BD.parcel_status({'Sheet nguồn': 'Đất ở - Có chủ', 'Lý do rà soát': 'mã ghép'}) == 'Cần rà soát'
    assert BD.parcel_status(None, {'Xác minh chủ': 'Đã xác minh'}) == 'Đã xác minh'   # cập nhật thửa ngoài Bước 1 vẫn tính
    fc = BD.geojson(thua)
    assert len(fc['features']) == 3 and fc['features'][0]['properties']['mau'] == BD.STATUS_COLORS['Đã xác minh']
    assert fc['features'][0]['properties']['chu'] == 'Nguyễn Văn A' and fc['features'][2]['properties']['chu'] == 'C'
    assert fc['features'][0]['geometry']['coordinates'][0][-1] == [106.1, 21.2]      # vòng khép kín
    assert BD.bounds_wgs84(thua) == [[21.2, 106.1], [21.3, 106.6]]


def test_nap_gd1_tu_xlsx(tmp_path):
    """Đọc PHAN_LOAI_DAT.xlsx giả: header hai dòng, nhiều sheet, Cần rà soát gắn lý do, khóa lặp giữ dòng đầu."""
    import pandas as pd
    from core import ban_do as BD
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']

    def sheet(rows):
        return pd.DataFrame([[''] * len(cot), cot] + rows)       # dòng 1: header nhóm (bỏ), dòng 2: tên cột
    p = tmp_path / 'PHAN_LOAI_DAT.xlsx'
    with pd.ExcelWriter(p) as w:
        sheet([[1, '81_1', None, 'Anh A', 81, 1, 'A', 'TDP 1', 100.0, 'ODT', 'Đất ở tại đô thị']]).to_excel(w, sheet_name='Đất ở - Có chủ', index=False, header=False)
        sheet([[1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', '']]).to_excel(w, sheet_name='NN - Chưa có chủ', index=False, header=False)
        sheet([[1, '81_1', None, 'Trùng', 81, 1, '', '', 1.0, 'ODT', '']]).to_excel(w, sheet_name='Đất khác', index=False, header=False)
        pd.DataFrame([[''] * 3, ['STT', 'Mã tờ-thửa', 'Lý do'], [1, '81_2', 'mã ghép']]).to_excel(w, sheet_name='Cần rà soát', index=False, header=False)
    g = BD.load_step1(p)
    assert set(g) == {'81_1', '81_2'} and g['81_1']['Tên chủ'] == 'Anh A' and g['81_1']['Diện tích'] == '100'
    assert g['81_1']['Sheet nguồn'] == 'Đất ở - Có chủ' and g['81_2']['Lý do rà soát'] == 'mã ghép'
    assert BD.parcel_status(g['81_2']) == 'Cần rà soát'


def test_danh_sach_quy_chu():
    """Chỉ sheet "Chưa có chủ" và "Đất khác" không tên; Tên chủ đã sửa trên bản đồ (phủ nhật ký) → Đã quy chủ."""
    from core import ban_do as BD
    gd1 = dict(_gd1())
    gd1['81_3'] = {**gd1['81_2'], 'Mã tờ-thửa': '81_3', 'Số thứ tự thửa đất': '3', 'Sheet nguồn': 'Đất khác'}
    gd1['81_4'] = {**gd1['81_3'], 'Mã tờ-thửa': '81_4', 'Số thứ tự thửa đất': '4', 'Thông tin chủ': 'Có tên'}
    gd1['81_3']['Tên chủ'] = 'Bà B'
    ds = BD.owner_assignment_list(gd1, _cap_nhat(), map_edited={'81_3'})
    assert [(r['Mã tờ-thửa'], r['Đã quy chủ'], r['Chủ xác minh']) for r in ds] == [('81_2', False, ''), ('81_3', True, 'Bà B')]
    assert ds[0]['Sheet'] == 'NN - Chưa có chủ' and ds[0]['Tờ'] == '81' and ds[0]['Thửa'] == '2'


def test_danh_sach_xoa_dgn_va_tien_do(tmp_path):
    """Liệt kê file .dgn theo trường nguồn trong JSON tờ (file tổng nhiều tờ, tên không có số vẫn Đã đọc), cần đọc lại, lỗi, xóa tờ,
    tiến độ log."""
    import json
    import os
    import time
    from datetime import datetime, timedelta
    from core import ban_do as BD
    inp, out = tmp_path / 'dau_vao', tmp_path / 'ban_do'
    inp.mkdir()
    (out / 'raw').mkdir(parents=True)
    for ten in ('DC81.dgn', 'Tong.dgn', 'DC90.dgn', 'DC95.dgn', 'moi.dgn'):
        (inp / ten).write_bytes(b'x')
    doc_luc = (datetime.now() - timedelta(hours=1)).isoformat(timespec='seconds')   # lần đọc 1 giờ trước, tính theo lúc chạy test
    def to(so, nguon, luc=doc_luc, loi=''):
        (out / f'{so}.json').write_text(json.dumps({'to': so, 'nguon': nguon, 'xuat_luc': luc, 'loi': loi, 'thong_ke': {'so_da_giac': 3}, 'thua': []}), encoding='utf-8')
    to(81, 'DC81.dgn'); to(12, 'Tong.dgn'); to(13, 'Tong.dgn'); to(90, 'DC90.dgn', loi='sai kinh tuyến'); to(95, 'DC95.dgn'); to(7, 'da_xoa.dgn')
    (out / 'raw' / '81.raw.json').write_text('{}'); (out / 'raw' / '12.raw.json').write_text('{}')
    cu = time.time() - 3600 * 24
    for ten in ('DC81.dgn', 'Tong.dgn', 'DC90.dgn'):
        os.utime(inp / ten, (cu, cu))                       # file cũ hơn lần đọc → Đã đọc; DC95.dgn mới hơn → Cần đọc lại
    ds, khong_ro = BD.list_dgn(inp, out)
    tt = {f['ten']: f['trang_thai'] for f in ds}
    assert tt == {'DC81.dgn': 'Đã đọc', 'Tong.dgn': 'Đã đọc', 'DC90.dgn': 'Lỗi', 'DC95.dgn': 'Cần đọc lại', 'moi.dgn': 'Chưa đọc'}
    tong = next(f for f in ds if f['ten'] == 'Tong.dgn')
    assert tong['to'] == ['12', '13'] and tong['so_thua'] == 6 and tong['doc_luc'] == doc_luc
    assert [t['to'] for t in khong_ro] == ['7'] and khong_ro[0]['nguon'] == 'da_xoa.dgn'
    assert BD.delete_sheet('12', out) == 2 and not (out / '12.json').exists() and not (out / 'raw' / '12.raw.json').exists()
    assert BD.delete_sheet('7', out) == 1 and not (out / '7.json').exists()
    log = ('GIAI ĐOẠN 1/2: đọc 3 file DGN qua MicroStation\n[1/3] [DC81.dgn] tờ 81 (ứng viên [81])\n  đọc...\n[2/3] [DC82.dgn] tờ 82 (ứng viên [82])\n'
           'GIAI ĐOẠN 2/2: dựng thửa 2 tờ, 4 tiến trình song song…\n  [1/2] tờ 81 (DC81.dgn): level "Level 10", 5 thửa\n  [2/2] ✗ tờ 82 (DC82.dgn): hỏng\n')
    assert BD.read_progress(log.split('GIAI ĐOẠN 2')[0]) == {'giai_doan': 1, 'xong': 1, 'tong': 3, 'dong': '[2/3] [DC82.dgn] tờ 82 (ứng viên [82])', 'to_xong': []}
    td = BD.read_progress(log)
    assert td['giai_doan'] == 2 and td['xong'] == 2 and td['tong'] == 2 and td['to_xong'] == ['81']
    assert BD.read_progress(log + 'XONG: 1/2 tờ ghi vào x, 1 lỗi\n')['dong'].startswith('XONG')
    ss = 'GIAI ĐOẠN 1/2: đọc 4 file DGN qua MicroStation (3 phiên ngầm)\n  3 phiên MicroStation ngầm\n[1/4] [a.dgn] tờ 1 (ứng viên [1]) — phiên 2, 7 giây\n  DXF 0.3 MB sau 4 giây\n'
    assert BD.read_progress(ss)['xong'] == 1 and BD.read_progress(ss)['tong'] == 4        # song song: dòng in khi file xong
    assert BD.read_progress('')['giai_doan'] == 0


# log thật của lần đọc tờ 79 (29/10/2026)
LOG_DOC = '''GIAI ĐOẠN 1/2: đọc 1 file DGN qua MicroStation (1 phiên ngầm)
[1/1] [dc79.dgn] tờ 79 (ứng viên [79])
  khởi động MicroStation (ngầm)…
  MicroStation đã mở file, đang xuất DXF…
  DXF 1.3 MB sau 2 giây
GIAI ĐOẠN 2/2: dựng thửa 1 tờ, 15 tiến trình song song…
  [1/1] tờ 79 (dc79.dgn): level "Level 10", 241 thửa, 232 có số thửa, 1 đoạn cụt bị bỏ, trùng số không, 31 cảnh báo, tờ ghi 240 thửa
XONG: 1/1 tờ ghi vào C:\\x\\data\\ban_do\\ban_do_moi
--- kết thúc, mã thoát 0 ---'''


def test_thong_bao_doc_theo_pha():
    """Mỗi mốc log → dải pha và câu thường; pha không đếm được không có thanh tiến độ."""
    from core import ban_do as BD
    dong = LOG_DOC.splitlines()

    def tt(den):
        return BD.read_status('\n'.join(dong[:dong.index(den) + 1]))
    assert tt('  khởi động MicroStation (ngầm)…')['cau'].startswith('Đang mở MicroStation ngầm')
    t = tt('  MicroStation đã mở file, đang xuất DXF…')
    assert t['cau'] == 'Đang đọc dc79.dgn (tờ 79) — file 1/1' and t['ti_le'] == 0.0
    assert t['dai_pha'].startswith('● Đọc')
    t = tt(next(x for x in dong if x.startswith('  [1/1] tờ 79')))
    assert t['pha'] == 'dung' and t['ti_le'] == 1.0 and t['cau'] == 'Đang dựng thửa — xong 1/1 tờ · tờ 79: 241 thửa'
    t = BD.read_status(LOG_DOC)                              # DONE là xong cả hai pha
    assert t['dai_pha'] == '✓ Đọc (MicroStation) → ✓ Dựng thửa' and t['ti_le'] is None
    assert BD.read_status('')['dai_pha'] == '● Đọc (MicroStation) → ○ Dựng thửa'
    assert BD.read_job(['xuat_ban_do.py', '--bo', 'sqh', '--dgn', 'C:\\d\\DC85-4.dgn', '--to', '85']) == ('sqh', ['DC85-4.dgn'])
    assert BD.read_job(['xuat_ban_do.py', '--bo', 'sqh', '--ghi-de', '--doc-lai']) == ('sqh', None)   # Đọc lại tất cả


def test_ket_qua_doc_va_log_gon():
    from core import ban_do as BD
    kq = BD.read_result(LOG_DOC)
    assert kq['to'] == [{'to': '79', 'file': 'dc79.dgn', 'so_thua': 241, 'co_so': 232, 'canh_bao': 31, 'tong_ghi': 240, 'thieu': None, 'so_moi': None,
                         'khong_so': None, 'trung': None, 'loi': ''}]         and kq['loi'] == []
    assert BD.result_summary(kq, 0) == ('Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo', 'success')
    loi = ('GIAI ĐOẠN 1/2: đọc 3 file DGN qua MicroStation\n[1/3] [ban ve.dgn] tờ None (ứng viên [])\n  ✗ không đoán được số tờ từ tên file, dùng --to\n'
           '[2/3] [DC81.dgn] tờ 81 (ứng viên [81])\n[3/3] [DC82.dgn] tờ 82 (ứng viên [82])\n'
           'GIAI ĐOẠN 2/2: dựng thửa 2 tờ, 4 tiến trình song song…\n'
           '  [1/2] tờ 81 (DC81.dgn): level "L", 1200 thửa, 1190 có số thửa, 0 đoạn cụt bị bỏ, trùng số không, 0 cảnh báo\n'
           '  ✗ Bản vẽ không có đoạn nào làm ranh thửa được (đã bỏ lưới km và khung tờ)\n'
           '  [2/2] ✗ tờ 82 (DC82.dgn): hỏng\nXONG: 0/2 tờ ghi vào x, 3 lỗi\n--- kết thúc, mã thoát 1 ---')
    kq = BD.read_result(loi)
    assert [(l['ten'], l['goi_y'] != '') for l in kq['loi']] == [('ban ve.dgn', True), ('Tờ 81 (DC81.dgn)', True), ('Tờ 82 (DC82.dgn)', False)]
    assert kq['to'][0]['loi'].startswith('Bản vẽ không có đoạn') and (kq['ok'], kq['tong']) == (0, 2)
    assert BD.result_summary(kq, 1) == ('Đọc xong 1/2 tờ: 1.200 thửa (1.190 có số) · 3 lỗi (xem bên dưới)', 'warning')
    huy = BD.read_result(loi.split('  [2/2]')[0] + '--- đã dừng theo yêu cầu ---')
    assert BD.result_summary(huy, 1) == ('Đã hủy — 1 tờ dựng xong trước đó vẫn giữ · 2 lỗi (xem bên dưới)', 'warning')
    tb = BD.read_result('GIAI ĐOẠN 1/2: x\nTraceback (most recent call last):\n  File "a.py", line 1\nRuntimeError: hỏng hẳn\n')
    assert tb['loi'] == [{'ten': 'Lỗi chương trình', 'ly_do': 'hỏng hẳn', 'goi_y': ''}]       # không hiện tên lớp lỗi Python
    gon = BD.compact_log(LOG_DOC).splitlines()
    assert '  DXF 1.3 MB sau 2 giây' not in gon and '  MicroStation đã mở file, đang xuất DXF…' not in gon
    assert gon[:3] == LOG_DOC.splitlines()[:3] and '  khởi động MicroStation (ngầm)…' in gon and gon[-1] == '--- kết thúc, mã thoát 0 ---'


def test_danh_sach_dgn_so_sha_khong_so_gio(tmp_path):
    """04/11/2026: 01/11 kéo dữ liệu Cẩm Lý từ Drive về máy → mọi .dgn mang giờ chép (mới hơn lần đọc 31/10) → cả bộ "Cần đọc lại" dù
    file không đổi. ĐÚNG: tờ ghi sha256 .dgn lúc đọc (sha_nguon) thì so nội dung — chép lại nguyên file vẫn "Đã đọc", sửa nội dung
    mới "Cần đọc lại"; tờ đọc trước khi có sha_nguon vẫn so giờ như cũ."""
    import hashlib
    import json
    from datetime import datetime, timedelta
    from core import ban_do as BD
    inp, out = tmp_path / 'dau_vao', tmp_path / 'ban_do'
    inp.mkdir()
    out.mkdir()
    doc_luc = (datetime.now() - timedelta(days=1)).isoformat(timespec='seconds')
    for ten, nd in (('DC1.dgn', b'mot'), ('DC2.dgn', b'hai'), ('DC3.dgn', b'ba')):
        (inp / ten).write_bytes(nd)                                      # vừa chép: giờ sửa = bây giờ, mới hơn lần đọc
        sha = hashlib.sha256(nd).hexdigest() if ten != 'DC3.dgn' else ''  # DC3: tờ đọc trước 04/11/2026, không có sha
        (out / f'{ten[2]}.json').write_text(json.dumps({'to': int(ten[2]), 'nguon': ten, 'sha_nguon': sha, 'xuat_luc': doc_luc,
                                                        'loi': '', 'thong_ke': {'so_da_giac': 1}, 'thua': []}), encoding='utf-8')
    (inp / 'DC2.dgn').write_bytes(b'hai da sua')
    tt = {f['ten']: f['trang_thai'] for f in BD.list_dgn(inp, out)[0]}
    assert tt == {'DC1.dgn': 'Đã đọc', 'DC2.dgn': 'Cần đọc lại', 'DC3.dgn': 'Cần đọc lại'}, tt


# ---------------------------------------------------------------- bộ bản đồ (tên bộ trong test là tên bất kỳ; bộ tạo đầu tiên là bộ chính)
def test_bo_ban_do_tao_doi_xoa(dia_ban_tam):
    from core import ban_do as BD
    assert BD.map_sets() == {'chinh': None, 'bo': {}}
    with pytest.raises(ValueError):
        BD.create_set('   ')
    with pytest.raises(ValueError):
        BD.create_set('???')
    assert BD.set_code_from_name('Sau Quy Hoạch') == 'sau_quy_hoach' and BD.set_code_from_name('Đất ở  2026') == 'dat_o_2026'
    assert BD.set_code_from_name('Sau quy hoạch', {'sau_quy_hoach', 'sau_quy_hoach_2'}) == 'sau_quy_hoach_3'
    ma, cfg = BD.create_set('Trước quy hoạch')
    assert ma == 'truoc_quy_hoach' and cfg['chinh'] == 'truoc_quy_hoach' and cfg['bo']['truoc_quy_hoach']['ten'] == 'Trước quy hoạch'
    tm = dia_ban_tam.map_set_folder('truoc_quy_hoach')
    assert tm['DGN'].is_dir() and tm['JSON'].is_dir()
    with pytest.raises(ValueError):
        BD.create_set('Màu Lạ', 'red;position:fixed')       # #1032: màu ghép vào style, chỉ nhận #rrggbb
    ma, cfg = BD.create_set('Sau Quy Hoạch', '#123456')
    assert ma == 'sau_quy_hoach' and cfg['bo']['sau_quy_hoach'] == {'ten': 'Sau Quy Hoạch', 'mau': '#123456'}
    assert cfg['chinh'] == 'truoc_quy_hoach'            # 13/11/2026: không mã nào tự giành bộ chính — bộ tạo đầu tiên giữ, đổi bằng tay
    with pytest.raises(ValueError):
        BD.create_set('sau quy hoạch')                      # trùng tên (không phân biệt hoa thường)
    ma3, cfg = BD.create_set('Sau quy hoạch!')              # khác tên, cùng slug → thêm hậu tố
    assert ma3 == 'sau_quy_hoach_2' and cfg['chinh'] == 'truoc_quy_hoach'
    BD.delete_set('sau_quy_hoach_2')
    assert BD.set_main_set('sau_quy_hoach')['chinh'] == 'sau_quy_hoach' and BD.main_set() == 'sau_quy_hoach'
    assert BD.update_set('sau_quy_hoach', name='Sau quy hoạch')['bo']['sau_quy_hoach']['ten'] == 'Sau quy hoạch'
    with pytest.raises(ValueError):
        BD.update_set('sau_quy_hoach', color='#fff;position:fixed')
    with pytest.raises(ValueError):
        BD.delete_set('sau_quy_hoach')                       # đang là bộ chính, còn bộ khác
    (tm['JSON'] / '81.json').write_text('{"to": 81}')
    assert BD.load_sheet(81, 'truoc_quy_hoach') == {'to': 81}
    assert BD.delete_sheet(81, set_code='truoc_quy_hoach') == 1
    cfg = BD.delete_set('truoc_quy_hoach')
    assert list(cfg['bo']) == ['sau_quy_hoach'] and not tm['JSON'].exists()
    cfg = BD.delete_set('sau_quy_hoach')                      # bộ cuối cùng xóa được
    assert cfg == {'chinh': None, 'bo': {}}


def _o(x0, y0, w=10, h=10):
    return [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]


def _thua(so, pts, ma='ODT', chu='A', dt=None):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': ma, 'dien_tich': dt, 'dien_tich_tinh': round(abs(hinh_hoc.area(pts)), 1),
            'chu': chu, 'dia_chi': '', 'ghi_chu': '', 'canh_bao': '', 'vn2000': pts, 'wgs84': [(106.1, 21.2)] * 4, 'tam': (106.1, 21.2)}


def test_ghep_hai_bo():
    from core import ban_do as BD
    chinh = [_thua(1, _o(0, 0)),                       # giống hệt
             _thua(2, _o(10, 0), ma='CLN'),            # cùng số, đổi loại đất
             _thua(3, _o(20, 0, 10, 20)),              # cùng số, gộp 3+4 cũ → diện tích khác
             _thua(None, _o(40, 0)),                   # không số, ghép theo vị trí với thửa 9 cũ (đánh lại số)
             _thua(7, _o(60, 0))]                      # chỉ có ở bản chính
    phu = [_thua(1, _o(0, 0)), _thua(2, _o(10, 0)), _thua(3, _o(20, 0)), _thua(4, _o(20, 10)), _thua(9, _o(40, 0), chu='B'),
           _thua(8, _o(80, 0))]                        # 4: bị gộp; 8: chỉ ở bản phụ
    con = BD.merge_two_sets(chinh, phu)
    du = [t['doi_ung'] for t in chinh]
    assert du[0]['cach'] == 'so' and du[0]['khac'] == []
    assert du[1]['cach'] == 'so' and du[1]['khac'] == ['loại đất ODT → CLN']
    assert du[2]['cach'] == 'so' and any(d.startswith('diện tích 100 → 200') for d in du[2]['khac'])
    assert du[3]['cach'] == 'vi_tri' and du[3]['so_thua'] == 9 and du[3]['khac'] == ['chủ "B" → "A"']
    assert du[4] is None
    assert [t['so_thua'] for t in con] == [4, 8]
    fc = BD.geojson(BD.merge_parcels({'to': 5, 'thua': chinh}, {}), set_code='sau_quy_hoach')
    assert fc['features'][1]['properties']['bo'] == 'sau_quy_hoach' and fc['features'][1]['properties']['khac'] == 'loại đất ODT → CLN'
    assert fc['features'][4]['properties']['doi_ung'] is None


def test_ten_dxf_tam_ascii():
    """Tên DXF tạm chỉ ASCII: tên .dgn có dấu/khoảng trắng không được lọt vào key-in MicroStation (lỗi treo 30 phút/file 24/10/2026)."""
    from ban_do import doc_dgn
    for ten in ('x/dc117 (đông ).dgn', 'dc111 (đông lương).dgn', 'DC81.dgn', 'đồng.dgn', 'ầ.dgn'):
        t = doc_dgn.temp_dxf_name(ten, 7)
        assert t.isascii() and t.startswith('gtdd_') and t.endswith('_7.dxf') and ' ' not in t and '(' not in t, (ten, t)
    assert doc_dgn.temp_dxf_name('x/dc117 (đông ).dgn', 7) == 'gtdd_dc117_ng_7.dxf' and doc_dgn.temp_dxf_name('DC81.dgn', 7) == 'gtdd_DC81_7.dxf'
    assert doc_dgn.temp_dxf_name('ầ.dgn', 7) == 'gtdd_dgn_7.dxf' and doc_dgn.temp_dxf_name('a.dgn').endswith('.dxf')


def test_pham_vi_tdp(tmp_path):
    """Gộp Bước 1 nhiều TDP: thửa TDP khác → 'TDP khác', ẩn khỏi Cần quy chủ; thửa có ở 2 TDP giữ bản TDP đang chọn."""
    from core import ban_do as BD
    a = dict(_gd1())                                  # TDP A: 81_1 (có chủ), 81_2 (NN chưa chủ)
    b = {'81_2': {**a['81_2'], 'Tên chủ': 'Bà B'}, '81_3': {**a['81_2'], 'Mã tờ-thửa': '81_3', 'Số thứ tự thửa đất': '3'}}
    import openpyxl
    def ghi(ten, recs):
        wb = openpyxl.Workbook(); wb.remove(wb.active)
        for sheet in ('Đất ở - Có chủ', 'NN - Chưa có chủ'):
            ws = wb.create_sheet(sheet); ws.append([''] * len(BD.STEP1_COLUMNS)); ws.append(BD.STEP1_COLUMNS)
            for r in recs.values():
                if r['Sheet nguồn'] == sheet:
                    ws.append([r.get(c, '') for c in BD.STEP1_COLUMNS])
        p = tmp_path / ten; wb.save(p); return p
    cac = [('A', ghi('a.xlsx', a)), ('B', ghi('b.xlsx', b))]
    g = BD.load_step1_by_tdp(cac, 'B')
    assert g['81_1']['TDP'] == 'A' and g['81_3']['TDP'] == 'B'
    assert g['81_2']['TDP'] == 'B' and g['81_2']['Tên chủ'] == 'Bà B' and g['81_2']['Trùng TDP'] == 'A'   # TDP đang chọn thắng
    assert BD.load_step1_by_tdp(cac, '')['81_2']['TDP'] == 'A'                                            # cả xã: bản gặp trước
    thua = BD.merge_parcels(_to_json(), g, {}, 'B')
    assert [t['trang_thai'] for t in thua] == ['TDP khác', 'Chưa có chủ', 'Chưa có chủ'] and thua[0]['tdp'] == 'A'
    assert [r['Mã tờ-thửa'] for r in BD.owner_assignment_list(g, {}, 'B')] == ['81_2', '81_3'] and BD.owner_assignment_list(g, {}, 'A') == []
    assert BD.merge_parcels(_to_json(), g, {}, '')[0]['trang_thai'] == 'Có chủ'                                   # cả xã: không có "TDP khác"


QUY_DOI_GIA = {'xa_moi': 'Xã Mới', 'xa_cu': [{'ten': 'Xã Mới', 'to_tu': 1, 'to_den': 30, 'cong': 0},
                                             {'ten': 'Bắc Giả', 'to_tu': 1, 'to_den': 9, 'cong': 10, 'to_doi_thua': [11, 12]},
                                             {'ten': 'Nam Giả', 'to_tu': 1, 'to_den': 9, 'cong': 20}]}


def test_xa_cu_cua_bo_va_to_hai_cap():
    """Cách xem tờ 2 cấp (12/11/2026): bộ ↔ xã cũ nhận theo tên hoặc theo 'xa_cu' đã ghi; tờ 2 cấp = tờ cũ + cong, nguồn theo thứ tự bộ."""
    from core import ban_do as BD
    bo = {'chinh': 'sau_quy_hoach', 'bo': {'nam_gia_o': {'ten': 'Nam Giả-Ở'}, 'nam_gia_nn': {'ten': 'Nam giả-NN'}, 'xa_moi': {'ten': 'Xã Mới'},
                                            'bac': {'ten': 'BẮC GIẢ'}, 'sau_quy_hoach': {'ten': 'Sau quy hoạch'}, 'nam_gian': {'ten': 'Nam Giản'}}}
    xa = BD.old_commune_of_set(bo, QUY_DOI_GIA)
    assert {m: (x or {}).get('ten') for m, x in xa.items()} == {'nam_gia_o': 'Nam Giả', 'nam_gia_nn': 'Nam Giả', 'xa_moi': 'Xã Mới', 'bac': 'Bắc Giả',
                                                                'sau_quy_hoach': None, 'nam_gian': None}     # "Nam Giản" không phải "Nam Giả…"
    bo['bo']['sau_quy_hoach']['xa_cu'] = 'Bắc Giả'       # ghi sẵn: theo đó, không đoán
    bo['bo']['bac']['xa_cu'] = ''                         # '' = không thuộc xã cũ nào dù tên khớp
    bo['bo']['xa_moi']['xa_cu'] = 'Xã Lạ'                 # tên không còn trong bảng → không thuộc
    xa = BD.old_commune_of_set(bo, QUY_DOI_GIA)
    assert xa['sau_quy_hoach']['cong'] == 10 and xa['bac'] is None and xa['xa_moi'] is None
    assert BD.old_commune_of_set(bo, None) == dict.fromkeys(bo['bo']) and BD.old_commune_of_set(bo, {'mac_dinh': []}) == dict.fromkeys(bo['bo'])

    bo = {'chinh': 'x', 'bo': {'nam_gia_o': {'ten': 'Nam Giả-Ở'}, 'nam_gia_nn': {'ten': 'Nam giả-NN'}, 'xa_moi': {'ten': 'Xã Mới'},
                               'bac_gia': {'ten': 'Bắc Giả'}, 'x': {'ten': 'Sau quy hoạch'}}}
    theo_bo = {'nam_gia_o': ['5'], 'nam_gia_nn': ['5', '6'], 'xa_moi': ['1', '15'], 'bac_gia': ['1', '40', 'A'], 'x': ['1']}
    hc = BD.two_level_sheets(bo, theo_bo, QUY_DOI_GIA)
    assert hc['25'] == [{'bo': 'nam_gia_o', 'to_cu': '5', 'xa_cu': 'Nam Giả'}, {'bo': 'nam_gia_nn', 'to_cu': '5', 'xa_cu': 'Nam Giả'}]
    assert hc['26'] == [{'bo': 'nam_gia_nn', 'to_cu': '6', 'xa_cu': 'Nam Giả'}] and hc['11'][0] == {'bo': 'bac_gia', 'to_cu': '1', 'xa_cu': 'Bắc Giả'}
    assert [n['bo'] for n in hc['1']] == ['xa_moi'] and [n['bo'] for n in hc['15']] == ['xa_moi']       # bộ không thuộc xã cũ không vào
    assert hc['40'][0]['to_cu'] == '40' and hc['A'][0]['bo'] == 'bac_gia'                               # ngoài khoảng / không phải số: giữ nguyên
    assert sorted(hc) == ['1', '11', '15', '25', '26', '40', 'A']
    assert BD.two_level_sheets(bo, theo_bo, None) == {} and BD.two_level_sheets(bo, theo_bo, {'mac_dinh': []}) == {}
    assert BD.sheet_parcel_pairs(QUY_DOI_GIA) == {'11', '12'} and BD.sheet_parcel_pairs(None) == set()

    # một xã cũ nhiều khoảng tờ (Minh Đức, Việt Yên — 14/12/2026): xét từng khoảng; xa_cu_cua_bo trả mục đầu tiên
    qd_md = {'xa_cu': [{'ten': 'Minh Đức', 'to_tu': 1, 'to_den': 95, 'cong': 230},
                       {'ten': 'Minh Đức', 'to_tu': 101, 'to_den': 106, 'cong': 225},
                       {'ten': 'Minh Đức', 'to_tu': 97, 'to_den': 97, 'cong': 0}]}
    bo_md = {'chinh': 'minh_duc', 'bo': {'minh_duc': {'ten': 'Minh Đức'}}}
    assert BD.old_commune_of_set(bo_md, qd_md)['minh_duc']['cong'] == 230
    hc = BD.two_level_sheets(bo_md, {'minh_duc': ['6', '97', '103', '50']}, qd_md)
    assert {t: n[0]['to_cu'] for t, n in hc.items()} == {'236': '6', '97': '97', '328': '103', '280': '50'}
    assert all(n[0]['xa_cu'] == 'Minh Đức' for n in hc.values())


def test_doi_bo_ghi_xa_cu(dia_ban_tam):
    from core import ban_do as BD
    BD.create_set('Bắc Giả')
    assert 'xa_cu' not in BD.map_sets()['bo']['bac_gia']
    assert BD.update_set('bac_gia', old_commune='')['bo']['bac_gia']['xa_cu'] == ''
    assert BD.update_set('bac_gia', old_commune='Nam Giả')['bo']['bac_gia']['xa_cu'] == 'Nam Giả'
    assert BD.update_set('bac_gia', name='Bộ khác')['bo']['bac_gia'] == {**BD.map_sets()['bo']['bac_gia'], 'ten': 'Bộ khác', 'xa_cu': 'Nam Giả'}
    BD.create_set('Thêm')                                    # lần ghi sau không làm rơi xa_cu
    assert BD.map_sets()['bo']['bac_gia']['xa_cu'] == 'Nam Giả'
