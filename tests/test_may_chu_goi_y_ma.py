"""Đọc mã GCN từ dòng chữ RapidOCR (scripts/may_chu/code_suggestion.py) — khung_dong giả, không chạy model. Đợt A (09/11/2026): bỏ phiếu đa
biến thể, mã chắc cần đúng một ứng viên + ≥ 2 phiếu + điểm ≥ CONFIDENT_SCORE + một lần đọc sạch; trang nội dung → không có mã."""

from may_chu import goi_y_ma as G


def dong(*cac):
    """[(text, y0, conf)] → dạng khung_dong: [text, x0, y0, x1, y1, conf]."""
    return [[t, 0.1, y, 0.9, y + 0.03, c] for t, y, c in cac]


BIA = dong(('GIẤY CHỨNG NHẬN', 0.1, 0.99), ('AA 00305474', 0.9, 0.95))


def test_hai_bien_the_cung_ma_thi_chac_mot_bien_the_thi_kiem():
    kq = G.read_code(b'', row={'toan': BIA, 'duoi': dong(('AA 00305474', 0.8, 0.93))})
    assert (kq['ma'], kq['can_kiem'], kq['ung_vien'], kq['ly_do']) == ('AA 00305474', False, ['AA 00305474'], '')
    assert kq['phieu']['AA 00305474'] == {'phieu': 2, 'diem': 0.95, 'sach': True}
    assert G.code_suggestion(b'', row={'toan': BIA, 'duoi': dong(('AA 00305474', 0.8, 0.93))}) == ('AA 00305474', False, ['AA 00305474'])
    kq = G.read_code(b'', row=BIA)                                        # một biến thể = một phiếu → chưa chắc
    assert (kq['ma'], kq['can_kiem'], kq['ly_do']) == ('AA 00305474', True, 'mot_phieu')
    # cùng một biến thể đọc ra mã hai lần vẫn chỉ một phiếu
    kq = G.read_code(b'', row=dong(('AA 00305474', 0.2, 0.9), ('AA 00305474', 0.9, 0.9)))
    assert kq['ly_do'] == 'mot_phieu' and kq['phieu']['AA 00305474']['phieu'] == 1


def test_nhieu_ung_vien_diem_thap_sua_chu_so_deu_can_kiem():
    kq = G.read_code(b'', row={'toan': dong(('AA 00305474', 0.9, 0.9)), 'duoi': dong(('AA 00305474', 0.9, 0.9), ('AA 00305475', 0.9, 0.85))})
    assert kq['ma'] == 'AA 00305474' and kq['can_kiem'] and kq['ung_vien'] == ['AA 00305474', 'AA 00305475'] and kq['ly_do'] == 'nhieu_ung_vien'
    kq = G.read_code(b'', row={'toan': dong(('AA 00305474', 0.9, 0.6)), 'duoi': dong(('AA 00305474', 0.9, 0.7))})
    assert kq['ma'] == 'AA 00305474' and kq['ly_do'] == 'diem_thap'
    # chỉ đọc được nhờ đoán O→0 → không bao giờ chắc; có một lần đọc sạch thì chắc
    kq = G.read_code(b'', row={'toan': dong(('Số: AA 0O305474', 0.9, 0.95)), 'duoi': dong(('AA 0O305474', 0.9, 0.95))})
    assert (kq['ma'], kq['ly_do'], kq['phieu']['AA 00305474']['sach']) == ('AA 00305474', 'sua_chu_so', False)
    kq = G.read_code(b'', row={'toan': dong(('Số: AA 0O305474', 0.9, 0.95)), 'duoi': dong(('AA 00305474', 0.9, 0.95))})
    assert (kq['ma'], kq['ly_do']) == ('AA 00305474', '')
    kq = G.read_code(b'', row={'toan': dong(('CV300012', 0.8, 0.9)), 'do': dong(('CV 300012', 0.8, 0.92))})
    assert (kq['ma'], kq['can_kiem']) == ('CV 300012', False)


def test_trang_noi_dung_khong_co_ma():
    noi_dung = dong(('II. Thửa đất, nhà ở và tài sản khác gắn liền với đất', 0.1, 0.99), ('1. Thửa đất số: 25; Tờ bản đồ số: 12', 0.2, 0.99),
                    ('Diện tích: 250 m2', 0.3, 0.99), ('Mục đích sử dụng: Đất ở', 0.4, 0.99), ('Số vào sổ cấp GCN: CH 012345', 0.9, 0.95))
    kq = G.read_code(b'', row={'toan': noi_dung, 'duoi': noi_dung})
    assert (kq['ma'], kq['can_kiem'], kq['ung_vien'], kq['ly_do']) == (None, True, [], 'trang_noi_dung')
    # bìa cũ có "Số vào sổ" + một từ khóa lạc không bị coi là trang nội dung
    bia = dong(('GIẤY CHỨNG NHẬN', 0.1, 0.99), ('Số vào sổ cấp GCN: CH 012345', 0.85, 0.95), ('AA 00305474', 0.9, 0.95))
    kq = G.read_code(b'', row={'toan': bia, 'duoi': bia})
    assert (kq['ma'], kq['ly_do'], kq['ung_vien']) == ('AA 00305474', '', ['AA 00305474'])      # dòng "vào sổ" bị bỏ, không thành ứng viên
    assert G.REASON_NAME['trang_noi_dung'].startswith('Trang GCN đầu là trang nội dung')


def test_bo_cccd_so_khong_va_khong_doc_duoc():
    assert G.code_suggestion(b'', row=dong(('Số CCCD 012345678901', 0.5, 0.99), ('AA 00000000', 0.9, 0.99))) == (None, True, [])
    assert G.read_code(b'', row=[])['ly_do'] == 'khong_doc_duoc'
    assert G.code_suggestion(b'', row=dong(('ABC 123456', 0.9, 0.99),)) == (None, True, [])        # 3 chữ cái: không phải mã GCN


def test_khong_co_rapidocr_va_bien_the(monkeypatch):
    assert G.read_code(b'anh')['ly_do'] == 'khong_rapidocr'                       # conftest tắt co_rapidocr
    assert G.code_suggestion(b'anh') == (None, True, [])
    monkeypatch.setattr(G.toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(G.toa_do, '_image', lambda anh: _AnhGia())
    monkeypatch.setattr(G.toa_do, 'row_frames', lambda anh, luong=None: (_ for _ in ()).throw(RuntimeError('model lỗi')))
    assert G.read_code(b'anh')['ly_do'] == 'bien_the_loi' and G.code_suggestion(b'anh') == (None, True, [])
    goi = []
    def khung(anh, luong=None):
        goi.append(anh.ten)
        return dong(('AA 00305474', 0.9, 0.95)) if anh.ten in ('toan', 'duoi') else []
    monkeypatch.setattr(G.toa_do, 'row_frames', khung)
    kq = G.read_code(b'anh')
    assert (kq['ma'], kq['can_kiem']) == ('AA 00305474', False)
    assert goi == ['toan', 'duoi', 'goc_phai', 'do', 'chan_trai']             # biến thể đứng ra mã → không xoay
    assert kq['khung'] == [0.1, 0.9, 0.9, 0.93]                               # vị trí dòng mã trên ảnh gốc (trang Đổi tên theo mã GCN cắt ảnh)
    goi.clear()
    def khung_xoay(anh, luong=None):
        goi.append(anh.ten)
        return dong(('AA 00305474', 0.9, 0.95)) if anh.ten.startswith('xoay') else []
    monkeypatch.setattr(G.toa_do, 'row_frames', khung_xoay)
    kq = G.read_code(b'anh')
    assert kq['ma'] == 'AA 00305474' and kq['ly_do'] == '' and goi[-2:] == ['xoay_trai', 'xoay_phai']      # không ra gì → thử xoay
    assert kq['khung'] is None                                                # chỉ ra mã ở biến thể xoay: không đổi khung về ảnh gốc


def test_khung_cua_ma_doi_ve_anh_goc():
    """Khung dòng trong biến thể cắt (0–1 theo ảnh cắt) → 0–1 theo ảnh gốc; lấy dòng điểm cao nhất đọc ra đúng mã đó."""
    cac = {'toan': dong(('AA 00305474', 0.9, 0.91)), 'goc_phai': dong(('Số: AA 00305474', 0.5, 0.99), ('AA 00305475', 0.2, 0.995))}
    assert G._frame_of_code('AA 00305474', cac) == [0.55, 0.775, 0.95, 0.7885]          # goc_phai = nửa phải, 45 % dưới
    assert G._frame_of_code('AA 00305474', {'toan': cac['toan']}) == [0.1, 0.9, 0.9, 0.93]
    assert G._frame_of_code('AA 00305474', {'xoay_trai': cac['toan']}) is None and G._frame_of_code('CV 300012', cac) is None


class _AnhGia:
    """Ảnh giả: mỗi phép cắt / kênh / xoay trả về ảnh mang tên biến thể (code_suggestion đặt tên qua _variants)."""
    size = (1000, 1400)
    ten = 'toan'

    def _moi(self, ten):
        a = _AnhGia()
        a.ten = ten
        return a

    def crop(self, hop):
        x0, y0, x1, y1 = hop
        if x0 == 0 and x1 == 1000 and y0 == 770:
            return self._moi('duoi')
        return self._moi('goc_phai' if x0 == 500 else 'chan_trai')

    def getchannel(self, _):
        return self._moi('do')

    def convert(self, _):
        return self

    def transpose(self, k):
        return self._moi('xoay_trai' if k == 2 else 'xoay_phai')


def test_tien_to_mot_chu_nhan_so_dinh_va_so_nham_chu_trong_tien_to():
    """Đo 40 bìa quét thật 09/11/2026: GCN cũ tiền tố một chữ ("Q 616685"), nhãn "Số" dính ("SOU 947134"), tiền tố "B0" đọc nhầm O→0."""
    hai = lambda *d: {'toan': dong(*d), 'duoi': dong(*d)}
    kq = G.read_code(b'', row=hai(('Q 616685', 0.7, 0.95)))
    assert (kq['ma'], kq['can_kiem'], kq['ly_do']) == ('Q 616685', True, 'tien_to_1_chu')      # tiền tố 1 chữ: không bao giờ chắc
    kq = G.read_code(b'', row=hai(('SOU 947134', 0.88, 0.94)))
    assert (kq['ma'], kq['ly_do']) == ('U 947134', 'tien_to_1_chu')
    kq = G.read_code(b'', row=hai(('Số: AA 00305474', 0.9, 0.95)))
    assert (kq['ma'], kq['ly_do']) == ('AA 00305474', '')
    kq = G.read_code(b'', row=hai(('SO 123456', 0.9, 0.95)))                                    # "SO" là tiền tố thật, không bị cắt
    assert (kq['ma'], kq['ly_do']) == ('SO 123456', '')
    kq = G.read_code(b'', row=hai(('B0 540157', 0.68, 0.99)))
    assert (kq['ma'], kq['ly_do'], kq['phieu']['BO 540157']['sach']) == ('BO 540157', 'sua_chu_so', False)
    assert G.read_code(b'', row=hai(('10 540157', 0.68, 0.99)))['ma'] is None                      # hai chữ số: không đoán cả tiền tố
    assert G.read_code(b'', row=hai(('1616685', 0.7, 0.89)))['ma'] is None                         # "Q" đọc thành "1" dính số: chịu
