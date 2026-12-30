"""config.py theo địa bàn: paths(root, dia_ban), batch_folder, chọn/đặt/liệt kê địa bàn, fixture dia_ban_tam."""

import json

import pytest

import config


def test_duong_dan_theo_dia_ban(tmp_path):
    d = config.paths(tmp_path, 'bac_ninh/viet_yen')
    db = tmp_path / 'data' / 'bac_ninh' / 'viet_yen'
    assert d['LOCALITY'] == 'bac_ninh/viet_yen' and d['LOCALITY_DIR'] == db
    assert d['INPUT_DOSSIER'] == db / 'dau_vao' / 'ho_so_quet' and d['INPUT_MAP'] == db / 'dau_vao' / 'ban_do'
    assert d['MAP_DIR'] == db / 'ban_do' and d['TRACKING_PATH'] == db / 'theo_doi' / config.TRACKING_FILE
    assert d['TRACKING_BACKUP'] == db / 'theo_doi' / 'sao_luu' and d['BATCH_DIR'] == db / 'dot'
    assert d['TEMPLATES_WORD'] == tmp_path / 'data' / 'templates' / 'word' and d['STANDARD_SET_JSON'].parent == tmp_path / 'data' / 'chuan'
    assert d['SYSTEM_LOG_UI'] == tmp_path / 'data' / '_he_thong' / 'log_giao_dien'
    # mẫu từ gốc khác (test dùng mẫu thật với dữ liệu tạm)
    d2 = config.paths(tmp_path, 'bac_ninh/viet_yen', root_template=config.PROJECT_ROOT)
    assert d2['EXCEL_OCR_TEMPLATE'] == config.PROJECT_ROOT / 'data' / 'templates' / 'excel' / 'BaoCao_ThuThap_OCR_mau_trang.xlsx'
    assert d2['STANDARD_SET_JSON'] == tmp_path / 'data' / 'chuan' / 'bo_chuan.json'      # bộ chuẩn là dữ liệu: theo root (vùng tạm kho)
    # chưa chọn địa bàn: khóa theo địa bàn là None
    d0 = config.paths(tmp_path)
    assert d0['LOCALITY'] is None and d0['INPUT_DOSSIER'] is None and d0['TEMPLATES_DIR'].exists() is False
    with pytest.raises(ValueError):
        config.paths(tmp_path, 'Bắc Ninh/Việt Yên')          # phải không dấu, chữ thường
    with pytest.raises(ValueError):
        config.paths(tmp_path, 'viet_yen')                    # thiếu cấp tỉnh


def test_thu_muc_dot_va_chuan_hoa_ten(tmp_path):
    t = config.batch_folder('dot1', tmp_path / 'dot')
    assert t['BATCH'] == tmp_path / 'dot' / 'dot1' and t['DOSSIER'] == t['BATCH'] / 'ho_so' and t['REVIEW'] == t['BATCH'] / 'ra_soat.xlsx'
    assert t['REVIEW_BACKUP'] == t['LOG'] / 'sao_luu_ra_soat' and t['CLASSIFICATION'].name == 'phan_loai'
    assert config.normalize_name('Việt Yên') == 'viet_yen' and config.normalize_name('TP. Bắc Ninh') == 'tp_bac_ninh'
    assert config.normalize_name('Đông Anh') == 'dong_anh'


def test_ten_co_dau_bang_ten_chuan(dia_ban_tam):
    """Địa bàn chưa nhớ tên có dấu (tạo bằng tên không dấu, data/ chép từ máy khác): giao diện hiện tên chuẩn (03/11/2026); tên gõ lúc
    tạo luôn ưu tiên; phần không có trong bảng giữ mã thư mục."""
    assert config.accented_name('bac_ninh/cam_ly', {}) == ('Bắc Ninh', 'Cẩm Lý')
    assert config.accented_name('bac_ninh/viet_yen', {}) == ('Bắc Ninh', 'Việt Yên')
    assert config.accented_name('ha_noi/xyz', {}) == ('Hà Nội', 'xyz') and config.accented_name('t/p', {}) == ('t', 'p')
    assert config.accented_name('bac_ninh/cam_ly', {'bac_ninh/cam_ly': ('Bắc Ninh', 'Xã Cẩm Lý')}) == ('Bắc Ninh', 'Xã Cẩm Lý')
    assert config.STANDARD_PROVINCE_NAME['ba_ria_vung_tau'] == 'Bà Rịa - Vũng Tàu' and config.STANDARD_PROVINCE_NAME['dak_lak'] == 'Đắk Lắk'


def test_cap_don_vi_theo_dia_chi_2_cap(dia_ban_tam, monkeypatch):
    """Chữ cấp đơn vị cho thanh bên (11/11/2026): chữ đầu 'xa_moi' / 'tinh_moi' của ADDRESS_2_LEVEL — Cẩm Lý là Xã của Thành phố Bắc Ninh
    (người dùng: "Bắc Ninh giờ là thành phố rồi"); cấp tỉnh nhận cả mã tỉnh và địa bàn chưa cấu hình cùng tỉnh; không biết → ''."""
    assert config.ADDRESS_2_LEVEL['bac_ninh/cam_ly']['tinh_moi'] == 'Thành phố Bắc Ninh'
    assert (config.province_level_name('bac_ninh/cam_ly'), config.commune_level_name('bac_ninh/cam_ly')) == ('Thành phố', 'Xã')
    assert config.province_level_name('bac_ninh') == 'Thành phố' and config.province_level_name('bac_ninh/viet_yen') == 'Thành phố'
    assert config.commune_level_name('bac_ninh/viet_yen') == '' and config.commune_level_name('bac_ninh') == ''
    for la in ('t/p', 'ha_noi/x', '', None):
        assert (config.province_level_name(la), config.commune_level_name(la)) == ('', ''), la
    monkeypatch.setitem(config.ADDRESS_2_LEVEL, 't/p', {'xa_moi': 'phường  Thử', 'tinh_moi': 'Tỉnh Thử'})
    monkeypatch.setitem(config.ADDRESS_2_LEVEL, 't/q', {'xa_moi': 'Đặc khu Q', 'tinh_moi': 'Thử'})         # không có chữ cấp → theo t/p
    assert (config.province_level_name('t/p'), config.commune_level_name('t/p')) == ('Tỉnh', 'Phường')
    assert (config.province_level_name('t/q'), config.commune_level_name('t/q')) == ('Tỉnh', 'Đặc khu') and config.province_level_name('t/r') == 'Tỉnh'


def test_chon_dat_liet_ke_dia_ban(tmp_path, monkeypatch):
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    cu = (config.DATA_ROOT, config.TEMPLATE_ROOT, config.LOCALITY)
    try:
        assert config.choose_locality(tmp_path) is None and config.list_localities(tmp_path) == []
        assert config.create_locality('Bắc Ninh', 'Việt Yên', root=tmp_path) == 'bac_ninh/viet_yen'
        assert (tmp_path / 'data' / 'bac_ninh' / 'viet_yen' / 'dau_vao' / 'ho_so_quet').is_dir()
        assert config.locality_name(tmp_path) == {'bac_ninh/viet_yen': ('Bắc Ninh', 'Việt Yên')}     # tên có dấu cho giao diện
        config.create_locality('bac_ninh', 'viet_yen', root=tmp_path)                                # gõ lại không dấu: tên giữ nguyên
        assert config.locality_name(tmp_path) == {'bac_ninh/viet_yen': ('Bắc Ninh', 'Việt Yên')}
        (tmp_path / 'data' / 'templates').mkdir()                        # không phải địa bàn
        assert config.list_localities(tmp_path) == ['bac_ninh/viet_yen']
        config.set_locality('bac_ninh/viet_yen', root=tmp_path, save=True)
        assert config.LOCALITY == 'bac_ninh/viet_yen' and config.INPUT_EXCEL == tmp_path / 'data' / 'bac_ninh' / 'viet_yen' / 'dau_vao' / 'excel'
        assert json.loads((tmp_path / 'data' / 'cau_hinh.json').read_text(encoding='utf-8'))['dia_ban'] == 'bac_ninh/viet_yen'
        assert config.locality_name(tmp_path)['bac_ninh/viet_yen'] == ('Bắc Ninh', 'Việt Yên')        # ghi địa bàn giữ khóa khác
        assert config.choose_locality(tmp_path) == 'bac_ninh/viet_yen'
        monkeypatch.setenv('GTDD_DIA_BAN', 'x/y')
        assert config.choose_locality(tmp_path) == 'x/y'                      # biến môi trường ưu tiên
        config.set_locality(None, root=tmp_path)
        with pytest.raises(SystemExit):
            config.require_locality()                                          # chưa chọn: lỗi rõ ràng
    finally:
        config.set_locality(cu[2], root=cu[0], root_template=cu[1])


def test_fixture_dia_ban_tam(dia_ban_tam, tmp_path):
    cfg = dia_ban_tam
    assert cfg.LOCALITY == 't/p' and cfg.INPUT_DOSSIER == tmp_path / 'data' / 't' / 'p' / 'dau_vao' / 'ho_so_quet'
    assert cfg.INPUT_DOSSIER.is_dir() and cfg.EXCEL_OCR_TEMPLATE.exists()          # mẫu thật
    assert cfg.batch_folder('d1')['BATCH'] == tmp_path / 'data' / 't' / 'p' / 'dot' / 'd1'


def test_tdp_tu_ten_file():
    f = config.tdp_from_filename
    assert f('TDP Bích Động 2026_2027_1.xlsx') == 'Bích Động'
    assert f('TDP Bích Động_1.xlsx') == 'Bích Động' and f('TDP Dục Quang (1).xlsx') == 'Dục Quang'
    assert f('Thôn Trung_2.xlsx') == 'Trung' and f('to_khac.xlsx') == 'to_khac'
    assert f('1.xlsx') == '' and f('') == ''
    # số cách bằng dấu cách là một phần tên TDP (chỉ cắt hậu tố bản sao _N / (N) / năm)
    assert f('TDP Hùng Lãm 1.xlsx') == 'Hùng Lãm 1' and f('TDP Hùng Lãm 2.xlsx') == 'Hùng Lãm 2'
    assert f('TDP số 5.xlsx') == 'số 5' and f('TDP 12.xlsx') == '12' and f('Tổ dân phố 12.xlsx') == '12'
    import unicodedata
    assert f(unicodedata.normalize('NFD', 'TDP Bích Động_1.xlsx')) == 'Bích Động'          # trả về NFC
    assert config.normalize_tdp('TDP BÍCH ĐỘNG') == config.normalize_tdp(unicodedata.normalize('NFD', ' tdp bích  động '))


def test_chon_luu_tdp(tmp_path, monkeypatch):
    monkeypatch.delenv('GTDD_TDP', raising=False)
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    assert config.choose_tdp('t/p', root=tmp_path) == ''
    config.save_locality('t/p', root=tmp_path)
    config.save_tdp('t/p', 'Bích Động', root=tmp_path)
    assert config.choose_tdp('t/p', root=tmp_path) == 'Bích Động' and config.choose_locality(root=tmp_path) == 't/p'   # giữ khóa khác
    config.save_tdp('t/p', '', root=tmp_path)
    assert config.choose_tdp('t/p', root=tmp_path) == ''
    monkeypatch.setenv('GTDD_TDP', 'Dục Quang')
    assert config.choose_tdp('t/p', root=tmp_path) == 'Dục Quang'


def test_ma_xa_doc_luu_loi(dia_ban_tam):
    """Mã ĐVHC cấp xã theo địa bàn (05/11/2026): data/<tỉnh>/<xã>/dia_ban.json "ma_xa" — 5 chữ số, giữ số 0 đầu; chưa có file thì
    dự phòng config.ADDRESS_2_LEVEL (Cẩm Lý 07519); mã sai → ValueError, không ghi; file giữ khóa khác."""
    cfg = dia_ban_tam
    assert cfg.LOCALITY_PATH == cfg.LOCALITY_DIR / 'dia_ban.json' and not cfg.LOCALITY_PATH.exists()
    assert cfg.read_commune_code() == ''                                   # 't/p' không có trong ADDRESS_2_LEVEL
    assert cfg.read_commune_code(locality='bac_ninh/cam_ly') == '07519'     # dự phòng hằng khi địa bàn chưa có file
    assert cfg.commune_code_error('') == 'Chưa có mã xã' and cfg.commune_code_error('7519') and cfg.commune_code_error('0751a') and cfg.commune_code_error('075190')
    assert cfg.commune_code_error('07519') == '' and cfg.commune_code_error(' 07519 ') == ''
    for sai in ('', '7519', 'abcde'):
        with pytest.raises(ValueError):
            cfg.save_commune_code(sai)
    assert not cfg.LOCALITY_PATH.exists()
    cfg.LOCALITY_PATH.write_text(json.dumps({'khac': 1}), encoding='utf-8')
    assert cfg.save_commune_code(' 07519 ') == '07519'
    assert json.loads(cfg.LOCALITY_PATH.read_text(encoding='utf-8')) == {'khac': 1, 'ma_xa': '07519'}
    assert cfg.read_commune_code() == '07519'
    cfg.LOCALITY_PATH.write_text(json.dumps({'ma_xa': 7519}), encoding='utf-8')   # file sai (số, mất 0 đầu) → coi như chưa có
    assert cfg.read_commune_code() == ''
    cfg.LOCALITY_PATH.write_text('hỏng', encoding='utf-8')
    assert cfg.read_commune_code() == ''
    # create_locality với mã: ghi luôn; mã sai: không tạo gì
    root = cfg.DATA_ROOT
    assert cfg.create_locality('t', 'q', root=root, commune_code='01234') == 't/q'
    assert json.loads(cfg.paths(root, 't/q')['LOCALITY_PATH'].read_text(encoding='utf-8')) == {'ma_xa': '01234'}
    with pytest.raises(ValueError):
        cfg.create_locality('t', 'r', root=root, commune_code='12')
    assert not cfg.paths(root, 't/r')['LOCALITY_DIR'].exists()


def test_ma_xa_cot_b_theo_dia_ban_json(dia_ban_tam):
    """ocr/dia_chi.commune_code (cột B): ưu tiên dia_ban.json, không có thì ADDRESS_2_LEVEL, không có nữa mới tra bảng Việt Yên."""
    from ocr import dia_chi
    cfg = dia_ban_tam
    cfg.save_commune_code('01234')
    assert dia_chi.commune_code('Thôn X, xã Y') == '01234'
    cfg.LOCALITY_PATH.unlink()
    assert dia_chi.commune_code('Bích Động, Việt Yên, Bắc Giang') == dia_chi.normalize('Bích Động, Việt Yên, Bắc Giang')['ma_xa']


def test_cau_hinh_dia_ban_trong_file_thay_bang_trong_code(dia_ban_tam, monkeypatch):
    """12/11/2026: quy đổi tờ, địa chỉ 2 cấp, tên có dấu khai trong dia_ban.json của địa bàn (trang Quản trị địa bàn) — khóa có trong
    file thay hẳn mục của SHEET_CONVERSION / ADDRESS_2_LEVEL; không có khóa, file hỏng → bảng trong code (Cẩm Lý, Việt Yên chạy như trước)."""
    cfg = dia_ban_tam
    assert cfg.convert_sheet() is None and cfg.two_level_address() is None                 # 't/p': chưa có file, không có trong code
    assert cfg.convert_sheet('bac_ninh/cam_ly') is cfg.SHEET_CONVERSION['bac_ninh/cam_ly']   # địa bàn khác, chưa có file → bảng trong code
    assert cfg.two_level_address('bac_ninh/cam_ly')['xa_moi'] == 'Xã Cẩm Lý'
    monkeypatch.setitem(cfg.SHEET_CONVERSION, 't/p', {'mac_dinh': [{'to_tu': 1, 'to_den': 9, 'cong': 1}]})
    monkeypatch.setitem(cfg.ADDRESS_2_LEVEL, 't/p', {'xa_moi': 'Xã Cũ', 'tinh_moi': 'Tỉnh Cũ'})
    assert cfg.convert_sheet()['mac_dinh'][0]['cong'] == 1 and cfg.commune_level_name('t/p') == 'Xã'
    bang = cfg.save_sheet_conversion({'xa_moi': ' Thử ', 'thon_xa_cu': {'An Đức': 'đan hội', '': 'x'}, 'xa_cu': [
        {'ten': 'Thử', 'to_tu': '1', 'to_den': 50, 'cong': 0},
        {'ten': 'Đan  Hội', 'to_tu': 1, 'to_den': 74, 'cong': '176', 'to_doi_thua': '226-228, 230'}]})
    assert bang == {'xa_moi': 'Thử', 'xa_cu': [
        {'ten': 'Thử', 'to_tu': 1, 'to_den': 50, 'cong': 0},
        {'ten': 'Đan Hội', 'to_tu': 1, 'to_den': 74, 'cong': 176, 'to_doi_thua': [226, 227, 228, 230]}], 'thon_xa_cu': {'An Đức': 'Đan Hội'}}
    assert cfg.convert_sheet() == bang and cfg.convert_sheet('t/p') == bang
    from ocr import validate
    assert validate.sheet_parcel_bddc('5', '9', 'Thôn Triệu, xã Đan Hội') == ('181', '9', '')     # Bước 4 đọc bảng của file
    hai = cfg.save_two_level_address({'xa_moi': 'phường  Mới', 'tinh_moi': 'Thành phố T', 'xa_cu': ['Thử', 'thử', ' Đan Hội '],
                                 'thon_doi': {'Triệu': 'An Đức', 'Bỏ': '', 'Tách': ['Vũ Xá', ' vũ  xá ', 'Hoàng Lạt', 3],
                                              'Một': ['An Đức'], 'Rỗng': []}})
    assert hai == {'xa_moi': 'phường Mới', 'tinh_moi': 'Thành phố T', 'xa_cu': ['thử', 'Đan Hội'],     # thôn cũ tách: danh sách thôn mới
                   'thon_doi': {'Triệu': 'An Đức', 'Tách': ['vũ xá', 'Hoàng Lạt'], 'Một': 'An Đức'}}
    assert cfg.two_level_address() == hai and (cfg.province_level_name('t/p'), cfg.commune_level_name('t/p')) == ('Thành phố', 'Phường')
    assert cfg.province_level_name('t/q') == 'Thành phố'                                       # địa bàn cùng tỉnh chưa cấu hình: theo t/p trong file
    assert cfg.save_name(' Tỉnh  T ', 'Phường Mới') == ('Tỉnh T', 'Phường Mới')
    assert cfg.accented_name('t/p', {'t/p': ('cũ', 'cũ')}) == ('Tỉnh T', 'Phường Mới')    # tên trong file đứng trước tên nhớ ở cau_hinh.json
    assert cfg.accented_name('t/p', {}, root=cfg.DATA_ROOT) == ('Tỉnh T', 'Phường Mới')
    cfg.save_commune_code('01234')                                                          # các khóa giữ nhau
    assert set(json.loads(cfg.LOCALITY_PATH.read_text(encoding='utf-8'))) == {'quy_doi_to', 'dia_chi_2_cap', 'ten', 'ma_xa'}
    assert cfg.save_sheet_conversion({}) == {} and cfg.convert_sheet() == {}                  # đã khai "không có bảng": không lùi về code
    assert validate.sheet_parcel_bddc('5', '9')[0] == ''
    assert cfg.save_sheet_conversion(None) is None and cfg.convert_sheet()['mac_dinh'][0]['cong'] == 1      # bỏ khóa → bảng trong code
    assert cfg.save_two_level_address(None) is None and cfg.two_level_address()['xa_moi'] == 'Xã Cũ'
    cfg.LOCALITY_PATH.write_text('hỏng', encoding='utf-8')                           # file hỏng: đọc lùi về code, ghi dừng không đè
    assert cfg.convert_sheet()['mac_dinh'] and cfg.accented_name('t/p', {}) == ('t', 'p')
    for ghi in (lambda: cfg.save_sheet_conversion({}), lambda: cfg.save_two_level_address(hai), lambda: cfg.save_name('A', 'B')):
        with pytest.raises(cfg.BrokenJson):
            ghi()
    assert cfg.LOCALITY_PATH.read_text(encoding='utf-8') == 'hỏng'


@pytest.mark.parametrize('bang, loi', [
    ('sai', 'không đúng dạng'),
    ({'mac_dinh': [{'to_tu': 1, 'to_den': 5}], 'xa_cu': [{'ten': 'A', 'to_tu': 1, 'to_den': 5}]}, 'Chọn một kiểu'),
    ({'mac_dinh': [{'to_tu': 0, 'to_den': 5}]}, 'Dòng 1: tờ từ phải từ 1'),
    ({'mac_dinh': [{'to_tu': 9, 'to_den': 5}]}, r'tờ đến \(5\) nhỏ hơn tờ từ \(9\)'),
    ({'mac_dinh': [{'to_tu': 1, 'to_den': 5, 'cong': 'x'}]}, 'số cộng "x" không phải số nguyên'),
    ({'xa_cu': [{'ten': ' ', 'to_tu': 1, 'to_den': 5}]}, 'Dòng 1: chưa có tên xã cũ'),
    ({'xa_cu': [{'ten': 'A', 'to_tu': 1, 'to_den': 5}, {'ten': 'a', 'to_tu': 1, 'to_den': 5}]}, 'khai hai lần'),
    ({'xa_cu': [{'ten': 'A', 'to_tu': 1, 'to_den': 10}, {'ten': 'A', 'to_tu': 10, 'to_den': 20}]}, 'khai hai lần'),
    ({'xa_cu': [{'ten': 'A', 'to_tu': 1, 'to_den': 5, 'to_doi_thua': 'x-y'}]}, 'không phải số tờ'),
    ({'xa_cu': [{'ten': 'A', 'to_tu': 1, 'to_den': 5}], 'thon_xa_cu': {'T': 'B'}}, 'xã cũ "B" không có trong bảng xã cũ'),
])
def test_quy_doi_to_khai_sai(dia_ban_tam, bang, loi):
    with pytest.raises(ValueError, match=loi):
        dia_ban_tam.save_sheet_conversion(bang)
    assert not dia_ban_tam.LOCALITY_PATH.exists()


def test_quy_doi_to_trung_ten_nhieu_khoang(dia_ban_tam):
    """Một xã cũ nhiều khoảng không giao nhau (Việt Yên: Minh Đức 1–95 cộng 230, 101–106 cộng 225, 97 giữ số): lưu được, tờ
    103 → 328, tờ 97 → 97, tờ 50 → 280; không rõ xã cũ mà các tên cho cùng một số thì vẫn tính được, khác số thì V trống."""
    from ocr import validate
    cfg = dia_ban_tam
    bang = cfg.save_sheet_conversion({'xa_moi': 'Việt Yên', 'xa_cu': [
        {'ten': 'Minh Đức', 'to_tu': 1, 'to_den': 95, 'cong': 230},
        {'ten': 'Minh Đức', 'to_tu': 101, 'to_den': 106, 'cong': 225},
        {'ten': 'Minh Đức', 'to_tu': 97, 'to_den': 97, 'cong': 0}]})
    assert bang == {'xa_moi': 'Việt Yên', 'xa_cu': [
        {'ten': 'Minh Đức', 'to_tu': 1, 'to_den': 95, 'cong': 230},
        {'ten': 'Minh Đức', 'to_tu': 101, 'to_den': 106, 'cong': 225},
        {'ten': 'Minh Đức', 'to_tu': 97, 'to_den': 97, 'cong': 0}]}
    assert cfg.convert_sheet() == bang
    for t, v in (('50', '280'), ('95', '325'), ('96', '96'), ('97', '97'), ('101', '326'), ('103', '328'), ('106', '331'), ('107', '107')):
        assert validate.sheet_parcel_bddc(t, '9', 'Thôn Ngân Xuân, xã Minh Đức') == (v, '9', ''), t
    assert validate.sheet_parcel_bddc('103', '9') == ('328', '9', '')                    # không rõ xã cũ: chỉ một tên → tính được
    cfg.save_sheet_conversion({'xa_cu': [
        {'ten': 'Minh Đức', 'to_tu': 1, 'to_den': 95, 'cong': 230},
        {'ten': 'Minh Đức', 'to_tu': 101, 'to_den': 106, 'cong': 225},
        {'ten': 'Bích Động', 'to_tu': 1, 'to_den': 155, 'cong': 0}]})
    assert validate.sheet_parcel_bddc('103', '9') == ('', '9', 'Không rõ xã cũ trong địa chỉ thửa trên GCN để quy đổi tờ 103 '
                                                        '(có thể là 103, 328): điền tay V theo bản đồ địa chính')
    with pytest.raises(ValueError, match='khai hai lần'):
        cfg.save_sheet_conversion({'xa_cu': [{'ten': 'Minh Đức', 'to_tu': 1, 'to_den': 95, 'cong': 230},
                                      {'ten': 'Minh Đức', 'to_tu': 95, 'to_den': 106, 'cong': 225}]})


def test_dia_chi_2_cap_va_ten_khai_sai(dia_ban_tam):
    cfg = dia_ban_tam
    for sai, loi in (({'xa_moi': 'Cẩm Lý', 'tinh_moi': 'Tỉnh T'}, 'phải bắt đầu bằng Xã, Phường, Đặc khu'),
                     ({'xa_moi': 'Xã A', 'tinh_moi': 'T'}, 'phải bắt đầu bằng Thành phố, Tỉnh'),
                     ({'xa_moi': 'Xã A', 'tinh_moi': 'Tỉnh T', 'xa_cu': 'A'}, 'không đúng dạng'), ([], 'không đúng dạng')):
        with pytest.raises(ValueError, match=loi):
            cfg.save_two_level_address(sai)
    with pytest.raises(ValueError, match='không được để trống'):
        cfg.save_name('Bắc Ninh', '  ')
    assert not cfg.LOCALITY_PATH.exists()


def test_nap_cau_hinh_goi(dia_ban_tam, tmp_path):
    """12/11/2026: bản đóng gói không có trang Quản trị địa bàn — cấu hình địa bàn đi kèm gói (<gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/),
    máy chủ giao diện của gói chép vào data/ lúc khởi động: máy mới có ngay địa bàn + thư mục dau_vao, file khác bản của gói thì ghi đè,
    giống rồi thì không ghi; không đụng file khác của địa bàn. Cùng bản gói mà máy đã sửa (quản trị viên, 16/11/2026) thì giữ."""
    cfg = dia_ban_tam
    goi = tmp_path / 'goi'
    assert cfg.load_package_config(goi) == []                                          # gói không kèm cấu hình
    moi = goi / cfg.PACKAGE_CONFIG_DIR / 'bac_ninh' / 'cam_ly'
    moi.mkdir(parents=True)
    (moi / 'dia_ban.json').write_text('{"ma_xa": "07519", "ten": ["Bắc Ninh", "Cẩm Lý"]}', encoding='utf-8')
    (moi / 'thon.json').write_text('{"thon": ["An Đức", "Chợ Sa"], "to_ban_do": {"An Đức": ["193"]}}', encoding='utf-8')
    co = goi / cfg.PACKAGE_CONFIG_DIR / 't' / 'p'                                      # địa bàn đã có trên máy, chỉ kèm thon.json
    co.mkdir(parents=True)
    (co / 'thon.json').write_text('{"thon": ["Mới"]}', encoding='utf-8')
    (goi / cfg.PACKAGE_CONFIG_DIR / 'Sai Tên' / 'x').mkdir(parents=True)               # tên không hợp lệ: bỏ qua
    cfg.save_villages(['Cũ'])
    cfg.save_commune_code('01234')
    (cfg.INPUT_DOSSIER / 'Cũ' / 'HS1').mkdir(parents=True)
    assert cfg.load_package_config(goi) == [('bac_ninh/cam_ly', ['dia_ban.json', 'thon.json']), ('t/p', ['thon.json'])]
    assert cfg.list_localities(cfg.DATA_ROOT) == ['bac_ninh/cam_ly', 't/p']
    dd = cfg.paths(cfg.DATA_ROOT, 'bac_ninh/cam_ly')
    assert all((dd['INPUT_DIR'] / t).is_dir() for t in cfg.INPUT_FOLDER) and (dd['INPUT_DOSSIER'] / 'Chợ Sa').is_dir()
    assert cfg.read_commune_code(dd['LOCALITY_PATH'], 'bac_ninh/cam_ly') == '07519' and cfg.read_sheet_villages(dd['VILLAGE_PATH']) == {'An Đức': ['193']}
    assert cfg.accented_name('bac_ninh/cam_ly', {}) == ('Bắc Ninh', 'Cẩm Lý')
    assert cfg.read_villages() == ['Mới'] and cfg.read_commune_code() == '01234'                  # t/p: thôn theo gói, dia_ban.json không kèm thì giữ
    assert (cfg.INPUT_DOSSIER / 'Cũ' / 'HS1').is_dir() and (cfg.INPUT_DOSSIER / 'Mới').is_dir()
    assert cfg.load_package_config(goi) == [('bac_ninh/cam_ly', []), ('t/p', [])]       # lần sau: giống rồi, không ghi
    # 16/11/2026: gói có trang Quản trị cho quản trị viên — cùng bản gói thì giữ chỗ đã sửa trên máy; gói có cấu hình khác thì gói thắng
    cfg.save_villages(['Sửa Tay'])
    assert cfg.load_package_config(goi) == [('bac_ninh/cam_ly', []), ('t/p', [])] and cfg.read_villages() == ['Sửa Tay']
    (co / 'thon.json').write_text('{"thon": ["Gói Mới"]}', encoding='utf-8')
    assert cfg.load_package_config(goi) == [('bac_ninh/cam_ly', []), ('t/p', ['thon.json'])] and cfg.read_villages() == ['Gói Mới']
    assert not list(cfg.LOCALITY_DIR.glob('*.tmp'))
