"""Ảnh CCCD + chữ ký cho trang Nhập đơn đăng ký: scripts/may_chu/cccd.py (cắt thẻ, đọc QR / chữ in, chuẩn chữ ký), don.py (phiên đơn
đang mở) và các đường /api/don… của máy chủ tiếp nhận qua TestClient. Chỉ dữ liệu giả: thẻ vẽ bằng PIL, mã QR segno với số / tên bịa,
RapidOCR giả (conftest tắt RapidOCR thật)."""

import io
import os
import threading
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

import config
from may_chu import anh as ANH
from may_chu import cccd, ung_dung
from may_chu import don as DON

H = {'X-GTDD': '1'}
GOC = f'http://127.0.0.1:{config.MAY_CHU_CONG}'     # header Host phải là địa chỉ của máy chủ tiếp nhận (12/11/2026)
SO = '001234567890'
QR = f'{SO}|123456789|Nguyễn  Văn Thử|01011990|Nam|Thôn An Đức, Xã Cẩm Lý|15082021'
HEIC = b'\x00\x00\x00\x18ftypheic' + b'\x00' * 40


# ---------------------------------------------------------------- ảnh giả
def jpeg(mau=(200, 200, 200), size=(1200, 900)):
    ra = io.BytesIO()
    Image.new('RGB', size, mau).save(ra, 'JPEG')
    return ra.getvalue()


def png(im):
    ra = io.BytesIO()
    im.save(ra, 'PNG')
    return ra.getvalue()


def chu_ky(nen=(0, 0, 0, 0), mode='RGBA', size=(600, 300), net=True):
    """Chữ ký giả như canvas điện thoại: một nét đen trên nền trong suốt (mặc định) hoặc nền trắng đặc."""
    im = Image.new(mode, size, nen)
    if net:
        ImageDraw.Draw(im).line((100, 150, 300, 120, 420, 180), fill=(0, 0, 0, 255) if mode == 'RGBA' else (0, 0, 0), width=6)
    return png(im)


def the_gia(chuoi=QR, doc=False):
    """Ảnh chụp giả 2000 × 1500 của một thẻ có mã QR `chuoi`, nghiêng phối cảnh trên nền tối; doc=True: thẻ nằm dọc trong ảnh."""
    cv2 = pytest.importorskip('cv2')
    np = pytest.importorskip('numpy')
    segno = pytest.importorskip('segno')
    the = Image.new('RGB', (856, 540), (236, 240, 246))
    d = ImageDraw.Draw(the)
    d.rectangle((40, 160, 230, 420), fill=(170, 180, 195))                  # ô ảnh chân dung
    for y in (170, 230, 290, 350):
        d.rectangle((280, y, 640, y + 22), fill=(60, 60, 70))               # dòng chữ
    q = io.BytesIO()
    segno.make(chuoi, error='m').save(q, kind='png', scale=5, border=2)
    q = Image.open(q).convert('RGB')
    the.paste(q, (856 - q.width - 30, 30))
    a = cv2.cvtColor(np.array(the), cv2.COLOR_RGB2BGR)
    if doc:
        a = cv2.rotate(a, cv2.ROTATE_90_CLOCKWISE)
    h, w = a.shape[:2]
    goc = [[620, 180], [1330, 230], [1300, 1350], [600, 1310]] if doc else [[300, 250], [1650, 320], [1600, 1180], [260, 1120]]
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]]), np.float32(goc))
    ra = cv2.warpPerspective(a, M, (2000, 1500), dst=np.full((1500, 2000, 3), 45, np.uint8), borderMode=cv2.BORDER_TRANSPARENT)
    return cv2.imencode('.jpg', ra, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def co(du_lieu):
    return Image.open(io.BytesIO(du_lieu)).size


# ---------------------------------------------------------------- cccd.tach_qr / doc_qr / cat_the
def test_tach_qr():
    kq = cccd.tach_qr(QR)
    assert kq == {'so': SO, 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '01/01/1990', 'gioi_tinh': 'Nam',
                  'dia_chi': 'Thôn An Đức, Xã Cẩm Lý', 'nguon': 'qr'}
    assert cccd.tach_qr(f' {SO} || Trần Thị B ')['ho_ten'] == 'Trần Thị B'          # thẻ không có CMND cũ, thiếu các trường sau
    assert cccd.tach_qr(f'{SO}||Trần Thị B|1990')['ngay_sinh'] == '1990'            # ngày sinh không đủ 8 số: giữ nguyên
    assert cccd.tach_qr(f'{SO}|123456789') is None                                  # thiếu trường
    assert cccd.tach_qr(f'{SO}|123456789|') is None                                 # không có tên
    assert cccd.tach_qr('12345678901|1|Tên') is None                                # 11 số
    assert cccd.tach_qr('0012345678901|1|Tên') is None                              # 13 số
    assert cccd.tach_qr('00123456789a|1|Tên') is None
    assert cccd.tach_qr('https://vi.wikipedia.org/') is None
    assert cccd.tach_qr('') is None and cccd.tach_qr(None) is None


def test_cat_the_va_doc_qr_tren_anh_chup():
    anh = the_gia()
    ra, cat = cccd.cat_the(anh)
    assert cat and co(ra) == cccd.THE_PX
    for a in (anh, ra):
        kq = cccd.doc_qr(a)
        assert kq['so'] == SO and kq['ho_ten'] == 'Nguyễn Văn Thử' and kq['nguon'] == 'qr'
    assert cccd.doc_cccd(ra, None)['so'] == SO                       # QR mặt trước (thẻ gắn chip)
    assert cccd.doc_cccd(None, ra)['so'] == SO                       # QR mặt sau (thẻ căn cước mới)
    assert cccd.doc_qr(b'', None, jpeg(), ra)['so'] == SO            # bỏ qua ảnh rỗng / không có QR


def test_cat_the_nam_doc_xoay_ngang():
    ra, cat = cccd.cat_the(the_gia(doc=True))
    assert cat and co(ra) == cccd.THE_PX
    assert cccd.doc_qr(ra)['so'] == SO


def test_cat_the_khong_thay_the_giu_nguyen():
    pytest.importorskip('cv2')
    trang = jpeg()
    assert cccd.cat_the(trang) == (trang, False)                     # ảnh trơn: không có viền thẻ
    assert cccd.cat_the(b'hong') == (b'hong', False)
    assert cccd.doc_qr(trang) is None and cccd.doc_qr(b'hong') is None
    q = io.BytesIO()
    pytest.importorskip('segno').make('https://vi.wikipedia.org/', error='m').save(q, kind='png', scale=8, border=4)
    assert cccd.doc_qr(q.getvalue()) is None                         # QR không phải CCCD


# ---------------------------------------------------------------- cccd.tach_chu / doc_chu
def test_tach_chu_ten_dong_sau_cung_dong_va_khong_co():
    kq = cccd.tach_chu(['CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'CĂN CƯỚC CÔNG DÂN', 'Số / No.: 0012 3456 7890',
                        'Họ và tên / Full name:', 'NGUYỄN VĂN THỬ', 'Ngày sinh / Date of birth: 01/01/1990'])
    assert kq == {'so': SO, 'ho_ten': 'NGUYỄN VĂN THỬ', 'nguon': 'ocr'}
    kq = cccd.tach_chu(['Số định danh cá nhân / Personal identification number', SO,
                        'Họ, chữ đệm và tên khai sinh / Full name:  TRẦN   THỊ BÌNH', 'Ngày sinh / Date of birth'])
    assert kq == {'so': SO, 'ho_ten': 'TRẦN THỊ BÌNH', 'nguon': 'ocr'}
    # nhãn có nhưng dòng sau không giống họ tên (chữ thường / có số) → chỉ số
    assert cccd.tach_chu(['Số: 001234567890', 'Họ và tên:', 'Ngày sinh / Date of birth: 01/01/1990']) == {
        'so': SO, 'ho_ten': '', 'nguon': 'ocr'}
    assert cccd.tach_chu(['Full name', 'LÊ VĂN C'])['ho_ten'] == 'LÊ VĂN C'
    assert cccd.tach_chu(['CĂN CƯỚC CÔNG DÂN', 'Ngày sinh: 01/01/1990', '123456789012', '0012345678901']) is None
    assert cccd.tach_chu([]) is None


def test_tach_chu_so_bi_tach_ho_nguyen_va_ten_khong_nhan():
    """Học từ CamScan_v2 (14/11/2026): số bị OCR tách bằng chấm / gạch vẫn ghép; họ NGUYEN / NGUYÊN → NGUYỄN; nhãn họ tên đọc hỏng thì
    lấy dòng giống họ tên giữa dòng số và dòng ngày sinh; dòng MRZ (có '<') không phải số."""
    kq = cccd.tach_chu(['CĂN CƯỚC CÔNG DÂN', 'Số: 001.234 567-890', 'H0 vA tEn', 'NGUYÊN VĂN AN', 'Ngày sinh: 01/01/1990'])
    assert kq == {'so': SO, 'ho_ten': 'NGUYỄN VĂN AN', 'nguon': 'ocr'}
    assert cccd.tach_chu(['Họ và tên:', 'NGUYEN THI B'])['ho_ten'] == 'NGUYỄN THI B'
    assert cccd.tach_chu(['Họ và tên:', 'TRẦN NGUYÊN C'])['ho_ten'] == 'TRẦN NGUYÊN C'          # chỉ sửa ở vị trí họ
    assert cccd.tach_chu(['IDVNM0790123456001234567890<<8']) is None
    # ngày sinh đứng trước dòng tên → không lấy dòng sau ngày
    assert cccd.tach_chu([SO, 'Ngày sinh: 01/01/1990', 'LÊ VĂN D'])['ho_ten'] == ''


def test_tach_mrz_va_chon_ten_theo_mrz():
    mrz = cccd.tach_mrz(['IDVNM 2340O567 8 9 001234567890 <<3', '9001017M3501017VNM<<<<<<<<<<<6', 'PHAM<<THI<HONG<<<<<<<<<<<<<<'])
    assert mrz == {'so': SO, 'ten': 'PHAMTHIHONG'}
    assert cccd.tach_mrz(['CĂN CƯỚC', 'Họ và tên']) is None
    assert cccd.tach_mrz(['IDVNM 234056789 1234567890123<<3'])is None                # số không bắt đầu bằng 0: bỏ
    # dòng khớp tên MRZ thắng dòng sau nhãn đọc nhầm
    kq = cccd.tach_chu(['Họ và tên / Full name:', 'CỤC TRƯỞNG CỤC CẢNH SÁT', 'PHẠM THỊ HỒNG'], ten_mrz='PHAMTHIHONG')
    assert kq['ho_ten'] == 'PHẠM THỊ HỒNG'


def test_doc_cccd_hai_mat_lay_so_mrz_khi_mat_truoc_khong_co(monkeypatch):
    from ocr import toa_do
    truoc, sau = jpeg(), jpeg(mau=(250, 250, 250))
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    dong = {truoc: ['CĂN CƯỚC CÔNG DÂN', 'Họ và tên', 'PHẠM THỊ HỒNG'],
            sau: ['IDVNM2340056789001234567890<<3', 'PHAM<<THI<HONG<<<<<<<<<<<<<<']}
    monkeypatch.setattr(toa_do, 'khung_dong', lambda a, luong=None: [[t, 0, 0, 1, 1, 0.9] for t in dong[a]])
    assert cccd.doc_cccd(truoc, sau) == {'so': SO, 'ho_ten': 'PHẠM THỊ HỒNG', 'nguon': 'ocr'}
    assert cccd.doc_cccd(None, sau) == {'so': SO, 'ho_ten': '', 'nguon': 'ocr'}             # chỉ mặt sau: số từ MRZ


def test_doc_chu_rapidocr_gia(monkeypatch):
    from ocr import toa_do
    trang = jpeg()
    assert cccd.doc_chu(trang) is None                               # conftest: không có RapidOCR
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda a, luong=None: [
        [t, 0, 0, 1, 1, 0.9] for t in ('Số / No.: 001234567890', 'Họ và tên / Full name:', 'PHẠM THỊ D')])
    assert cccd.doc_cccd(trang, None) == {'so': SO, 'ho_ten': 'PHẠM THỊ D', 'nguon': 'ocr'}
    assert cccd.doc_cccd(None, trang) is None                        # chữ in chỉ đọc mặt trước
    assert cccd.doc_chu(None) is None
    monkeypatch.setattr(toa_do, 'khung_dong', lambda a, luong=None: (_ for _ in ()).throw(RuntimeError('hỏng')))
    assert cccd.doc_chu(trang) is None                               # OCR hỏng: không điền, không vỡ


# ---------------------------------------------------------------- cccd.chuan_chu_ky
def _diem(im, xy):
    return im.getpixel(xy)


def _den_het(im):
    """Mọi điểm (kể cả nền trong suốt) màu đen — nét ký chỉ khác nhau ở kênh alpha."""
    return all(im.getchannel(k).getextrema() == (0, 0) for k in 'RGB')


def test_chuan_chu_ky_net_den_nen_trong_cat_sat():
    ra = Image.open(io.BytesIO(cccd.chuan_chu_ky(chu_ky())))
    assert ra.format == 'PNG' and ra.mode == 'RGBA'
    assert 320 <= ra.width <= 345 and 60 <= ra.height <= 90          # nét 100–420 × 120–180 (+ bề dày) + lề 8 px
    assert _diem(ra, (0, 0))[3] == 0                                 # góc: trong suốt
    assert _den_het(ra) and ra.getchannel('A').getextrema()[1] == 255
    # canvas nền trắng đặc (không có kênh alpha): nền thành trong suốt, nét đen giữ lại
    ra = Image.open(io.BytesIO(cccd.chuan_chu_ky(chu_ky(nen='white', mode='RGB'))))
    assert ra.mode == 'RGBA' and _diem(ra, (0, 0))[3] == 0 and 320 <= ra.width <= 345
    assert _den_het(ra) and ra.getchannel('A').getextrema()[1] == 255
    # chữ ký quá rộng → thu nhỏ
    rong = Image.new('RGBA', (3000, 400), (0, 0, 0, 0))
    ImageDraw.Draw(rong).line((50, 200, 2950, 210), fill=(0, 0, 0, 255), width=8)
    assert Image.open(io.BytesIO(cccd.chuan_chu_ky(png(rong), rong_toi_da=1200))).width == 1200


def test_chuan_chu_ky_trong_va_hong():
    for rong in (chu_ky(net=False), chu_ky(nen='white', mode='RGB', net=False)):
        with pytest.raises(cccd.ChuaKy, match='Chưa có nét ký'):
            cccd.chuan_chu_ky(rong)
    with pytest.raises(ValueError, match='hỏng') as e:
        cccd.chuan_chu_ky(b'khong phai anh')
    assert not isinstance(e.value, cccd.ChuaKy)
    with pytest.raises(ValueError):
        cccd.chuan_chu_ky(chu_ky()[:60])                             # PNG cụt


# ---------------------------------------------------------------- don.KhoDon
@pytest.fixture
def doc_gia(monkeypatch):
    """cccd.doc_cccd giả: ghi lại mặt nào có ảnh; có mặt sau → kết quả QR, chỉ mặt trước → kết quả chữ in."""
    goi = []

    def doc(truoc=None, sau=None, anh_goc=()):
        goi.append((truoc is not None, sau is not None))
        if sau:
            return {'so': SO, 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '01/01/1990', 'nguon': 'qr'}
        return {'so': SO, 'ho_ten': '', 'nguon': 'ocr'} if truoc else None
    monkeypatch.setattr(cccd, 'doc_cccd', doc)
    return goi


def test_kho_don_vong_doi(tmp_path, doc_gia):
    kd = DON.KhoDon(tmp_path)
    assert kd.hien_tai() is None
    kd.don_dep()                                                     # chưa có thư mục: không lỗi
    a = kd.tao_phien()
    assert DON._hop_le(a) and kd.hien_tai() == a
    assert kd.doc(a) | {'tao_luc': ''} == {'id': a, 'tao_luc': '', 'rev': 0, 'anh': {}, 'cccd': {}}
    assert DON.gon(kd.doc(a)) == {'id': a, 'rev': 0, 'anh': {}, 'cccd': {'so': '', 'ho_ten': '', 'nguon': ''}}
    assert DON.gon(None) == {'id': None}
    b = kd.tao_phien()
    assert b != a and kd.hien_tai() == b
    kd.dat_hien_tai(a)                                               # tab của đơn a lấy lại quyền
    assert kd.hien_tai() == a
    for la in ('0' * 16, '../../etc', 'ABCDEF0123456789', None):
        with pytest.raises(DON.KhongCoPhien):
            kd.dat_hien_tai(la)
    assert kd.hien_tai() == a

    # mặt trước: chuẩn hóa + (không thấy viền) giữ nguyên, đọc chữ in mặt trước
    p = kd.luu_anh(a, 'truoc', jpeg(size=(1600, 1200)))
    assert p['rev'] == 1 and p['cccd']['nguon'] == 'ocr' and doc_gia[-1] == (True, False)
    assert {k: p['anh']['truoc'][k] for k in ('tep', 'rong', 'cao', 'cat')} == {'tep': 'truoc.jpg', 'rong': 1600, 'cao': 1200, 'cat': False}
    assert kd.anh(a, 'truoc')[:2] == b'\xff\xd8' and kd.anh(a, 'sau') is None
    # mặt sau tới: đọc lại với cả hai mặt
    p = kd.luu_anh(a, 'sau', jpeg())
    assert p['rev'] == 2 and doc_gia[-1] == (True, True) and p['cccd']['nguon'] == 'qr' and p['cccd']['ho_ten'] == 'Nguyễn Văn Thử'
    # chữ ký: không đọc lại CCCD
    n = len(doc_gia)
    p = kd.luu_anh(a, 'chu_ky', chu_ky())
    assert p['rev'] == 3 and len(doc_gia) == n and p['cccd']['nguon'] == 'qr'
    assert p['anh']['chu_ky']['tep'] == 'chu_ky.png' and p['anh']['chu_ky']['cat'] is False
    assert kd.anh(a, 'chu_ky')[:8] == b'\x89PNG\r\n\x1a\n'
    assert sorted(f.name for f in (tmp_path / '_don' / a).iterdir()) == ['chu_ky.png', 'phien.json', 'sau.jpg', 'truoc.jpg']
    assert kd.doc(a) == p                                            # đã ghi xuống phien.json
    assert DON.gon(p) == {'id': a, 'rev': 3, 'anh': {'truoc': {'cat': False}, 'sau': {'cat': False}, 'chu_ky': {'cat': False}},
                          'cccd': {'so': SO, 'ho_ten': 'Nguyễn Văn Thử', 'nguon': 'qr'}}
    assert str(tmp_path) not in str(DON.gon(p))

    # ảnh không dùng được: không đổi gì
    with pytest.raises(ANH.AnhKhongHopLe):
        kd.luu_anh(a, 'truoc', HEIC)
    with pytest.raises(ANH.AnhHong):
        kd.luu_anh(a, 'sau', b'hong')
    with pytest.raises(cccd.ChuaKy):
        kd.luu_anh(a, 'chu_ky', chu_ky(net=False))
    with pytest.raises(ValueError, match='Loại ảnh'):
        kd.luu_anh(a, 'chan_dung', jpeg())
    assert kd.doc(a)['rev'] == 3
    for la in ('xyz', '0' * 16):
        with pytest.raises(DON.KhongCoPhien):
            kd.luu_anh(la, 'truoc', jpeg())

    # xóa: chữ ký giữ kết quả đọc; mặt thẻ xóa kết quả đọc; xóa lần hai không đổi rev
    p = kd.xoa_anh(a, 'chu_ky')
    assert p['rev'] == 4 and 'chu_ky' not in p['anh'] and p['cccd']['so'] == SO and kd.anh(a, 'chu_ky') is None
    p = kd.xoa_anh(a, 'sau')
    assert p['rev'] == 5 and p['cccd'] == {} and not (tmp_path / '_don' / a / 'sau.jpg').exists()
    assert kd.xoa_anh(a, 'sau')['rev'] == 5
    with pytest.raises(ValueError, match='Loại ảnh'):
        kd.xoa_anh(a, 'xyz')
    with pytest.raises(DON.KhongCoPhien):
        kd.xoa_anh('0' * 16, 'truoc')
    with pytest.raises(DON.KhongCoPhien):
        kd.doc('0' * 16)


def test_hai_mat_gui_cung_luc_doc_lai_ca_hai(tmp_path, monkeypatch):
    """Mặt trước đang đọc (chậm, OCR) thì mặt sau tới: kết quả cuối phải đọc từ cả hai mặt, không bị mặt trước (đọc khi chưa có mặt
    sau) ghi đè."""
    kd = DON.KhoDon(tmp_path)
    a = kd.tao_phien()
    dang_doc = threading.Event()
    goi = []

    def doc(truoc=None, sau=None, anh_goc=()):
        goi.append((truoc is not None, sau is not None))
        if truoc and not sau:
            dang_doc.set()
            time.sleep(0.3)
        return {'so': SO, 'ho_ten': '', 'nguon': 'qr' if (truoc and sau) else 'ocr'}
    monkeypatch.setattr(cccd, 'doc_cccd', doc)
    t = threading.Thread(target=kd.luu_anh, args=(a, 'truoc', jpeg()))
    t.start()
    assert dang_doc.wait(5)
    kd.luu_anh(a, 'sau', jpeg((90, 90, 90)))
    t.join(5)
    p = kd.doc(a)
    assert p['rev'] == 2 and goi[-1] == (True, True) and p['cccd']['nguon'] == 'qr'


def test_don_dep_xoa_phien_cu_giu_dang_mo(tmp_path):
    kd = DON.KhoDon(tmp_path)
    a, b, c = kd.tao_phien(), kd.tao_phien(), kd.tao_phien()
    la = tmp_path / '_don' / 'khong_phai_phien'
    la.mkdir()
    cu = time.time() - (DON.GIU_GIO + 1) * 3600
    for d in (a, b, c, la.name):
        os.utime(tmp_path / '_don' / d, (cu, cu))
    kd.dat_hien_tai(b)
    kd.don_dep(giu=c)
    con = {d.name for d in (tmp_path / '_don').iterdir()}
    assert con == {b, c, la.name, DON.HIEN_TAI}                      # a cũ và không đang mở → xóa; thư mục lạ không đụng
    kd.don_dep(giu=c, gio=DON.GIU_GIO + 2)                           # chưa quá hạn → giữ
    assert (tmp_path / '_don' / b).is_dir()
    os.utime(tmp_path / '_don' / c, (cu, cu))
    d = kd.tao_phien()                                               # phiên mới tự dọn: b, c cũ không còn đang mở
    assert {x.name for x in (tmp_path / '_don').iterdir()} == {d, la.name, DON.HIEN_TAI} and kd.hien_tai() == d


# ---------------------------------------------------------------- /api/don…
@pytest.fixture
def may_chu(tmp_path):
    return ung_dung.tao_ung_dung(root=tmp_path, dong_bo=True, ip='192.168.1.9', root_mau=config.PROJECT_ROOT)


@pytest.fixture
def dien_thoai(may_chu):
    qt = TestClient(may_chu, base_url=GOC, client=('127.0.0.1', 5000))
    pin = qt.post('/quan-tri/pin', headers=H).json()['pin']
    dt = TestClient(may_chu, base_url=GOC, client=('192.168.1.23', 5001))
    assert dt.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Máy Thử'}, headers=H).status_code == 200
    return dt


def _gui(dt, id_, loai, du_lieu, ten='a.jpg', kieu='image/jpeg', headers=H):
    return dt.post(f'/api/don/{id_}/anh', files={'anh': (ten, du_lieu, kieu)}, data={'loai': loai}, headers=headers)


def test_api_don_can_ghep_noi(may_chu):
    a = may_chu.state.cau_hinh.don.tao_phien()
    la = TestClient(may_chu, base_url=GOC, client=('192.168.1.50', 6000))
    assert la.get('/api/don').status_code == 401
    assert _gui(la, a, 'truoc', jpeg()).status_code == 401
    assert la.get(f'/api/don/{a}/anh/truoc').status_code == 401
    assert la.delete(f'/api/don/{a}/anh/truoc', headers=H).status_code == 401
    assert _gui(la, a, 'truoc', jpeg(), headers={}).status_code == 403       # thiếu X-GTDD
    assert may_chu.state.cau_hinh.don.doc(a)['rev'] == 0


def test_api_don_chua_mo_don(dien_thoai):
    assert dien_thoai.get('/api/don').json() == {'id': None}


def test_api_don_gui_xem_xoa(dien_thoai, may_chu, tmp_path):
    dt = dien_thoai
    kd = DON.KhoDon(config.duong_dan(tmp_path)['HE_THONG_TIEP_NHAN'])        # như trang Nhập đơn: cùng thư mục với máy chủ
    a = kd.tao_phien()
    r = dt.get('/api/don')
    assert r.status_code == 200 and r.json() == {'id': a, 'rev': 0, 'anh': {}, 'cccd': {'so': '', 'ho_ten': '', 'nguon': ''}}

    r = _gui(dt, a, 'truoc', jpeg())
    assert r.status_code == 200, r.text
    assert r.json() == {'id': a, 'rev': 1, 'anh': {'truoc': {'cat': False}}, 'cccd': {'so': '', 'ho_ten': '', 'nguon': ''}}
    r = dt.get(f'/api/don/{a}/anh/truoc', params={'v': 1})
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg' and r.headers['cache-control'] == 'no-store'
    assert r.content == kd.anh(a, 'truoc')
    r = _gui(dt, a, 'chu_ky', chu_ky(), ten='chu_ky.png', kieu='image/png')
    assert r.status_code == 200 and r.json()['rev'] == 2 and set(r.json()['anh']) == {'truoc', 'chu_ky'}
    r = dt.get(f'/api/don/{a}/anh/chu_ky')
    assert r.status_code == 200 and r.headers['content-type'] == 'image/png' and r.content == kd.anh(a, 'chu_ky')
    assert dt.get('/api/don').json()['rev'] == 2

    gif = io.BytesIO()
    Image.new('RGB', (40, 40)).save(gif, 'GIF')
    loi = [
        (_gui(dt, a, 'truoc', HEIC), 415, 'HEIC'),
        (_gui(dt, a, 'sau', gif.getvalue(), ten='a.gif', kieu='image/gif'), 415, 'JPEG hoặc PNG'),
        (_gui(dt, a, 'sau', b'hong'), 422, 'hỏng'),
        (_gui(dt, a, 'chu_ky', chu_ky(net=False), ten='chu_ky.png', kieu='image/png'), 422, 'Chưa có nét ký'),
        (_gui(dt, a, 'chu_ky', b'hong', ten='chu_ky.png', kieu='image/png'), 422, 'hỏng'),
        (_gui(dt, a, 'chan_dung', jpeg()), 422, 'Loại ảnh'),
        (dt.post(f'/api/don/{a}/anh', files={'anh': ('a.jpg', jpeg(), 'image/jpeg')}, headers=H), 422, 'thiếu'),
        (_gui(dt, '0' * 16, 'truoc', jpeg()), 404, 'đã đóng'),
        (_gui(dt, 'khong-co', 'truoc', jpeg()), 404, 'không hợp lệ'),
        (dt.get(f'/api/don/{a}/anh/sau'), 404, 'mặt sau'),
        (dt.get(f'/api/don/{a}/anh/chan_dung'), 422, 'Loại ảnh'),
        (dt.get(f'/api/don/{"0" * 16}/anh/truoc'), 404, ''),
        (dt.delete(f'/api/don/{a}/anh/chan_dung', headers=H), 422, 'Loại ảnh'),
        (dt.delete(f'/api/don/{"0" * 16}/anh/truoc', headers=H), 404, 'đã đóng'),
    ]
    for r, ma, cau in loi:
        assert r.status_code == ma and cau in r.json()['loi'], (ma, r.status_code, r.text)
        assert str(tmp_path) not in r.text
    assert kd.doc(a)['rev'] == 2                                    # ảnh lỗi không đổi đơn

    r = dt.delete(f'/api/don/{a}/anh/truoc', headers=H)
    assert r.status_code == 200 and r.json()['rev'] == 3 and set(r.json()['anh']) == {'chu_ky'}
    assert dt.get(f'/api/don/{a}/anh/truoc').status_code == 404

    b = kd.tao_phien()                                               # máy tính bấm Đơn mới → điện thoại tự sang đơn mới
    assert dt.get('/api/don').json()['id'] == b


def test_api_don_doc_cccd_tu_qr(dien_thoai, may_chu):
    anh = the_gia()
    kd = may_chu.state.cau_hinh.don
    a = kd.tao_phien()
    r = _gui(dien_thoai, a, 'truoc', anh)
    assert r.status_code == 200, r.text
    assert r.json()['anh'] == {'truoc': {'cat': True}} and r.json()['cccd'] == {'so': SO, 'ho_ten': 'Nguyễn Văn Thử', 'nguon': 'qr'}
    assert co(dien_thoai.get(f'/api/don/{a}/anh/truoc').content) == cccd.THE_PX
    p = kd.doc(a)
    assert p['cccd']['ngay_sinh'] == '01/01/1990' and p['anh']['truoc']['rong'] == cccd.THE_PX[0]
    # mặt sau không có QR: vẫn giữ kết quả QR mặt trước
    r = _gui(dien_thoai, a, 'sau', jpeg())
    assert r.json()['cccd']['so'] == SO and r.json()['rev'] == 2


def test_cat_the_tren_nen_sang_co_hoa_van():
    """Thẻ màu nhạt trên vải sáng có đường may (người dùng thử thẻ thật 10/11/2026: cách dò cạnh cũ không thấy viền) → cắt sát như bản quét."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    rng = np.random.default_rng(1)
    h, w = 2000, 1500
    yy, xx = np.mgrid[0:h, 0:w]
    vai = 225 + 12 * np.sin((xx + yy) / 18.0) + 10 * np.sin((xx - yy) / 23.0) + rng.normal(0, 6, (h, w))
    nen = np.clip(np.dstack([vai, vai, vai + 4]), 0, 255).astype(np.uint8)
    the = np.full((540, 856, 3), (215, 225, 190), np.uint8)                 # xanh nhạt (BGR) như mặt thẻ
    cv2.rectangle(the, (60, 160), (250, 420), (120, 110, 100), -1)          # ảnh chân dung
    for i in range(6):
        cv2.putText(the, 'DU LIEU GIA ' * 2, (300, 180 + 45 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (60, 40, 30), 2)
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [855, 0], [855, 539], [0, 539]]),
                                    np.float32([[230, 760], [1290, 720], [1310, 1400], [210, 1420]]))
    anh = cv2.warpPerspective(the, M, (w, h), dst=nen, borderMode=cv2.BORDER_TRANSPARENT)
    jpg = cv2.imencode('.jpg', anh, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
    ra, cat = cccd.cat_the(jpg, lam_ro=False)                                # giữ màu chụp để so với màu thẻ
    assert cat
    img = cv2.imdecode(np.frombuffer(ra, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape[:2] == (638, 1012)
    vien = np.concatenate([img[:12].reshape(-1, 3), img[-12:].reshape(-1, 3), img[:, :12].reshape(-1, 3), img[:, -12:].reshape(-1, 3)])
    assert np.abs(np.median(vien, axis=0) - np.array([215, 225, 190])).max() < 25     # mép ảnh cắt là mặt thẻ, không còn vải
    sang, _ = cccd.cat_the(jpg)                                              # mặc định: làm rõ như bản quét — sáng hơn ảnh chụp
    assert cv2.imdecode(np.frombuffer(sang, np.uint8), cv2.IMREAD_COLOR).mean() > img.mean() + 5


def test_bu_canh_hut_theo_ti_le_the():
    """Khung lệch tỉ lệ 85,6 : 54 vì một cạnh lọt trong thẻ (mép sáng hòa vào nền — mặt sau CCCD thật 11/11/2026) → kéo cạnh có nội
    dung in chạm sát ra cho đủ tỉ lệ; cạnh có lề trống (cạnh thật) giữ nguyên."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    rng = np.random.default_rng(3)
    img = np.clip(rng.normal(200, 4, (800, 1000, 3)), 0, 255).astype(np.uint8)
    cv2.rectangle(img, (100, 150), (900, 655), (210, 214, 206), -1)          # thẻ 800 × 505 (tỉ lệ 1,585), màu gần nền
    for y in range(200, 600, 22):                                            # nội dung in, chừa lề trên / dưới ~45 px
        cv2.putText(img, 'DU LIEU GIA ' * 4, (130, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (40, 40, 40), 1)
    hut = np.float32([[100, 200], [900, 200], [900, 655], [100, 655]])       # khung bị hụt 50 px: cạnh trên cắt ngang dòng chữ đầu
    tl, tr, br, bl = cccd._bu_ti_le(img, hut)
    assert abs(tl[1] - 150) < 6 and abs(tr[1] - 150) < 6                     # kéo cạnh trên về viền thật
    assert abs(bl[1] - 655) < 1 and abs(br[1] - 655) < 1                     # cạnh dưới (có lề trống) giữ nguyên
    dung = np.float32([[100, 150], [900, 150], [900, 655], [100, 655]])
    assert np.allclose(cccd._bu_ti_le(img, dung), dung, atol=1)              # đúng tỉ lệ: không đổi


# ---------------------------------------------------------------- cắt kiểu bản quét (học CamScanner / Bá Nin Quét, 11/11/2026)
def _the_ve(mat='truoc', ty_le_anh=False):
    """Thẻ giả 1012 × 638 (BGR): nền xanh nhạt có hoa văn, chữ in chừa lề như thẻ thật; mặt trước có ô ảnh + mã QR góc phải trên, mặt
    sau có ô vân tay + ba dòng MRZ dài ở đáy. ty_le_anh: ô ảnh to đúng tỉ lệ 85,6 : 54 (mồi bẫy hình chữ nhật bên trong thẻ)."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    W, H = cccd.THE_PX
    yy, xx = np.mgrid[0:H, 0:W].astype('float32')
    a = np.zeros((H, W, 3), 'float32') + np.array([228, 232, 214]) + (np.sin(xx * 0.03 + np.sin(yy * 0.02) * 3) * 8)[..., None]
    a = np.clip(a, 0, 255).astype(np.uint8)
    if mat == 'truoc':
        o = (40, 200, 40 + 440, 200 + 278) if ty_le_anh else (40, 220, 250, 520)
        cv2.rectangle(a, o[:2], o[2:], (150, 140, 130), -1)
        for i in range(5):
            cv2.putText(a, 'DU LIEU GIA ' * 2, (500, 120 + 80 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (50, 40, 30), 2)
        q = io.BytesIO()
        pytest.importorskip('segno').make(QR, error='m').save(q, kind='png', scale=3, border=1)
        q = cv2.imdecode(np.frombuffer(q.getvalue(), np.uint8), cv2.IMREAD_COLOR)
        a[30:30 + q.shape[0], W - 30 - q.shape[1]:W - 30] = np.minimum(q, 235)
    else:
        for x in (560, 790):
            cv2.rectangle(a, (x, 90), (x + 190, 380), (70, 70, 70), -1)
        mrz = 'IDVNM0012345678001234567890<<0'
        (tw, _), _ = cv2.getTextSize(mrz, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
        for i in range(3):
            cv2.putText(a, mrz, (50, 480 + 52 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.88 * W / tw, (30, 30, 30), 2)
    return a


def _chup(the, nen=(40, 80, 130), nghieng=(14, -12, 9), rong=0.6, size=(1500, 2000), van=True):
    """Chụp giả bằng máy ảnh lỗ kim (tiêu cự = cạnh dài ảnh, tâm quang học giữa ảnh): thẻ xoay quanh trục x, y, z `nghieng` độ, chiếm
    `rong` cạnh ngắn ảnh, trên nền màu `nen` (van: vân gỗ) → (bytes JPEG, 4 góc thật tl, tr, br, bl)."""
    cv2 = pytest.importorskip('cv2')
    import math
    import numpy as np
    w, h = size
    f = max(w, h)
    a, b, g = (math.radians(x) for x in nghieng)
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Rz = np.array([[math.cos(g), -math.sin(g), 0], [math.sin(g), math.cos(g), 0], [0, 0, 1]])
    Z = f * 85.6 / (rong * min(w, h))
    goc = []
    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        P = Rx @ Ry @ Rz @ np.array([dx * 42.8, dy * 27.0, 0.0]) + np.array([0, 0, Z])
        goc.append([f * P[0] / P[2] + w / 2, f * P[1] / P[2] + h / 2])
    goc = np.float32(goc)
    yy, xx = np.mgrid[0:h, 0:w]
    anh = np.zeros((h, w, 3), np.float32) + np.array(nen, np.float32)
    if van:
        anh += (np.sin(yy * 0.05 + np.sin(xx * 0.004) * 6) * 16)[..., None]
    W, H = cccd.THE_PX
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [W, 0], [W, H], [0, H]]), goc)
    anh = cv2.warpPerspective(the, M, (w, h), dst=np.clip(anh, 0, 255).astype(np.uint8), borderMode=cv2.BORDER_TRANSPARENT)
    anh = cv2.GaussianBlur(anh, (0, 0), 0.8)
    return cv2.imencode('.jpg', anh, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes(), goc


def _lech_mm(q, that):
    import numpy as np
    rong = (np.linalg.norm(that[1] - that[0]) + np.linalg.norm(that[2] - that[3])) / 2
    return min(np.linalg.norm(np.roll(np.asarray(q), k, axis=0) - that, axis=1).max() for k in range(4)) / rong * 85.6


def test_tim_the_bam_mep_duoi_nua_mm_va_ty_le_that():
    """Thẻ chụp nghiêng (phối cảnh thật) trên mặt gỗ → 4 góc lệch < 0,5 mm (cách cũ ~2 mm); tỉ lệ trên ảnh lệch xa 85,6 : 54 mà tỉ lệ
    thật sau khi khử phối cảnh (Zhang & He) vẫn ≈ 1,585."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    jpg, that = _chup(_the_ve('truoc'), nghieng=(30, 0, 6))                      # nghiêng 30°: hai cạnh bên hội tụ ~15°
    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
    q, bam = cccd.tim_the(img)
    assert bam and _lech_mm(q, that) < 0.5
    bieu_kien = (np.linalg.norm(that[1] - that[0]) + np.linalg.norm(that[2] - that[3])) / (np.linalg.norm(that[3] - that[0]) + np.linalg.norm(that[2] - that[1]))
    assert abs(bieu_kien / cccd.TY_LE_THE - 1) > 0.05
    assert abs(cccd._ty_le_that(that, img.shape[1], img.shape[0]) / cccd.TY_LE_THE - 1) < 0.01


def test_tim_the_khong_bat_o_anh_ben_trong_the():
    """Ô ảnh trên thẻ đúng tỉ lệ 85,6 : 54, viền rõ hơn mép thẻ → vẫn lấy cả tấm thẻ, không lấy hình chữ nhật con."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    jpg, that = _chup(_the_ve('truoc', ty_le_anh=True), nen=(205, 210, 205), nghieng=(8, 6, -5), van=False)
    q, _ = cccd.tim_the(cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR))
    assert _lech_mm(q, that) < 1.0


def test_xoay_dung_theo_mrz_va_qr():
    """Mặt sau lộn ngược (MRZ ở trên) và mặt trước lộn ngược (QR ở góc trái dưới) → xoay 180°; đúng chiều thì giữ nguyên."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    for mat in ('sau', 'truoc'):
        the = _the_ve(mat)
        assert np.array_equal(cccd._xoay_dung(the), the)
        assert np.array_equal(cccd._xoay_dung(cv2.rotate(the, cv2.ROTATE_180)), the)


def test_lam_ro_the_va_bo_goc():
    """lam_ro_the: ảnh chụp thiếu sáng → sáng hơn, giữ cỡ; _can_trang: ngả vàng (đèn trong nhà) → bớt vàng; _bo_goc: ngoài bốn góc bo
    trắng hẳn, giữa giữ nguyên."""
    pytest.importorskip('cv2')
    import numpy as np
    the = _the_ve('truoc').astype('float32') * np.array([0.62, 0.72, 0.78])            # tối và ngả vàng (BGR: xanh lam thấp)
    the = the.astype(np.uint8)
    ro = cccd.lam_ro_the(the)
    assert ro.shape == the.shape and ro.mean() > the.mean() + 20
    lech = lambda a: float(a[..., 2].mean() - a[..., 0].mean())                         # đỏ − lam: độ ngả vàng
    assert lech(cccd._can_trang(the)) < lech(the) - 5
    bo = cccd._bo_goc(the)
    assert (bo[0, 0] == 255).all() and (bo[-1, -1] == 255).all() and np.array_equal(bo[300, 500], the[300, 500])


def test_danh_gia_canh_bao_chup_lai():
    """Hướng dẫn chụp lại: ảnh rõ → không có gì; mờ → 'ảnh mờ'; lóa đèn → 'lóa đèn trên thẻ'; thẻ bé trong ảnh → 'thẻ nhỏ…'; thẻ
    tràn ra ngoài khung → 'thẻ chạm mép ảnh…'; tối → 'ảnh tối'."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    the = _the_ve('truoc')
    img = np.zeros((2000, 1500, 3), np.uint8)
    q = np.float32([[200, 600], [1300, 600], [1300, 1294], [200, 1294]])
    assert cccd.danh_gia(img, q, the) == []
    assert 'ảnh mờ' in cccd.danh_gia(img, q, cv2.GaussianBlur(the, (0, 0), 5))
    choi = the.copy()
    cv2.circle(choi, (500, 320), 90, (255, 255, 255), -1)
    assert 'lóa đèn trên thẻ' in cccd.danh_gia(img, q, choi)
    assert any(x.startswith('thẻ nhỏ') for x in cccd.danh_gia(img, q * 0.5, the))
    assert any(x.startswith('thẻ chạm mép ảnh') for x in cccd.danh_gia(img, q + np.float32([400, 0]), the))
    assert 'ảnh tối' in cccd.danh_gia(img, q, (the * 0.25).astype(np.uint8))


def test_canh_bao_qua_api_don(tmp_path, monkeypatch):
    """quet_the trả lời hướng dẫn chụp lại → phien.json giữ, DON.gon gửi cho điện thoại (chỉ khi có)."""
    monkeypatch.setattr(cccd, 'quet_the', lambda jpg, lam_ro=True: {'anh': jpg, 'cat': True, 'canh_bao': ['ảnh mờ']})
    monkeypatch.setattr(cccd, 'doc_cccd', lambda *a, **k: None)
    kd = DON.KhoDon(tmp_path)
    a = kd.tao_phien()
    p = kd.luu_anh(a, 'truoc', jpeg())
    assert p['anh']['truoc']['canh_bao'] == ['ảnh mờ'] and DON.gon(p)['anh']['truoc'] == {'cat': True, 'canh_bao': ['ảnh mờ']}
    monkeypatch.setattr(cccd, 'quet_the', lambda jpg, lam_ro=True: {'anh': jpg, 'cat': True, 'canh_bao': []})
    p = kd.luu_anh(a, 'sau', jpeg())
    assert 'canh_bao' not in p['anh']['sau'] and DON.gon(p)['anh']['sau'] == {'cat': True}


def test_gui_mat_sau_giu_ket_qua_ma_qr(tmp_path, monkeypatch):
    """Mặt trước đọc được mã QR (ảnh gốc) → gửi mặt sau mà lượt đọc lại chỉ ra chữ in thì giữ kết quả mã QR (ảnh thật 11/11/2026: QR trên
    ảnh đã cắt ở ngưỡng giải được); lượt đọc lại ra QR thì lấy kết quả mới."""
    monkeypatch.setattr(cccd, 'quet_the', lambda jpg, lam_ro=True: {'anh': jpg, 'cat': True, 'canh_bao': []})
    qr = {'so': SO, 'ho_ten': 'Nguyễn Văn Thử', 'nguon': 'qr'}
    monkeypatch.setattr(cccd, 'doc_cccd', lambda truoc=None, sau=None, anh_goc=(): qr if sau is None else {'so': SO, 'ho_ten': 'NGUYEN VAN', 'nguon': 'ocr'})
    kd = DON.KhoDon(tmp_path)
    a = kd.tao_phien()
    assert kd.luu_anh(a, 'truoc', jpeg())['cccd'] == qr
    assert kd.luu_anh(a, 'sau', jpeg())['cccd'] == qr
    moi = {'so': '009876543210', 'ho_ten': 'Trần Thị B', 'nguon': 'qr'}
    monkeypatch.setattr(cccd, 'doc_cccd', lambda truoc=None, sau=None, anh_goc=(): moi)
    assert kd.luu_anh(a, 'sau', jpeg())['cccd'] == moi


def test_quet_the_xoay_dung_chieu_tu_anh_chup():
    """Thẻ nằm dọc (xoay 90° / 270°) hay lộn ngược (180°) trong ảnh chụp → bản quét ra nằm ngang, đúng chiều (trước đây xoay ngang một
    chiều cố định: nửa số ca thẻ dọc ra lộn ngược)."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np
    for mat, goc in (('truoc', 90), ('truoc', 270), ('sau', 180)):
        the = _the_ve(mat)
        jpg, _ = _chup(the, nghieng=(12, -8, goc + 4))
        kq = cccd.quet_the(jpg, lam_ro=False)
        ra = cv2.cvtColor(cv2.imdecode(np.frombuffer(kq['anh'], np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY).astype('float32')
        goc_the = cv2.cvtColor(the, cv2.COLOR_BGR2GRAY).astype('float32')
        tuong_quan = lambda b: float(np.corrcoef(ra.ravel(), b.ravel())[0, 1])
        assert kq['cat'] and tuong_quan(goc_the) > 0.8 > tuong_quan(cv2.rotate(goc_the, cv2.ROTATE_180)), (mat, goc)
