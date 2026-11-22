"""Sinh bộ ảnh GIẢ (chữ in bịa, không có dữ liệu thật) cho thử nghiệm OCR vào thư mục `anh/`.

    python -X utf8 sinh_anh.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

RA = Path(__file__).parent / 'anh'
PHONG = Path(r'C:\Windows\Fonts')
rng = np.random.default_rng(20261122)
TRANG_GCN = ['I. Người sử dụng đất, chủ sở hữu nhà ở', 'Ông: NGUYỄN VĂN THỬ', 'CCCD số: 001099000123', 'Địa chỉ: thôn Giả Định, xã Thử Nghiệm',
             'II. Thửa đất', 'Thửa đất số: 123', 'Tờ bản đồ số: 45', 'Diện tích: 234,5 m²', 'Hình thức sử dụng: riêng 234,5 m²',
             'Mục đích sử dụng: đất ở tại nông thôn 100,0 m²', 'đất trồng cây lâu năm 134,5 m²', 'Thời hạn sử dụng: lâu dài',
             'Nguồn gốc sử dụng: Công nhận QSDĐ như giao đất có thu tiền', 'Số vào sổ cấp GCN: CH 00123', 'Ngày 12 tháng 11 năm 2015']


def chu(co, ten='times.ttf'):
    return ImageFont.truetype(str(PHONG / ten), co)


def nhieu(im, do_lech):
    a = np.asarray(im).astype(np.int16) + rng.normal(0, do_lech, (im.height, im.width, 3))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def trang(w, h, nen=(250, 248, 240)):
    im = Image.new('RGB', (w, h), nen)
    return im, ImageDraw.Draw(im)


def bia(ma, w=2000, h=1414, mau=(150, 20, 30), nen=(250, 225, 222)):
    im, d = trang(w, h, nen)
    d.rectangle((w // 2 + 60, 80, w - 60, h - 80), outline=mau, width=6)
    g = (w // 2 + w) // 2
    for i, (t, c) in enumerate((('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 34), ('Độc lập - Tự do - Hạnh phúc', 30), ('GIẤY CHỨNG NHẬN', 64),
                                ('QUYỀN SỬ DỤNG ĐẤT', 44), ('QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC', 32))):
        d.text((g, 160 + i * 110), t, font=chu(c, 'timesbd.ttf'), fill=mau, anchor='mm')
    d.text((g, h - 180), ma, font=chu(52, 'arial.ttf'), fill=(30, 30, 30), anchor='mm')
    return im


def noi_dung(w=1414, h=2000, co=38, dong=TRANG_GCN, ten='times.ttf'):
    im, d = trang(w, h)
    for i, t in enumerate(dong):
        d.text((110, 120 + i * int(co * 2.2)), t, font=chu(co, ten), fill=(25, 25, 35))
    return im


def the(w=1400, h=880):
    im, d = trang(w, h, (222, 236, 232))
    for x, y, c, t in ((420, 60, 40, 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM'), (520, 130, 34, 'SOCIALIST REPUBLIC OF VIET NAM'), (560, 210, 54, 'CĂN CƯỚC CÔNG DÂN'),
                       (480, 340, 34, 'Số / No.: 001099000123'), (480, 420, 30, 'Họ và tên / Full name:'), (480, 470, 44, 'TRẦN THỊ GIẢ'),
                       (480, 560, 30, 'Ngày sinh / Date of birth: 01/02/1990'), (480, 630, 30, 'Giới tính / Sex: Nữ'), (480, 700, 30, 'Nơi thường trú: thôn Mẫu, xã Ví Dụ')):
        d.text((x, y), t, font=chu(c, 'arial.ttf'), fill=(20, 20, 40))
    return im


def mrz():
    im, d = trang(1400, 880, (228, 230, 236))
    for i, t in enumerate(('IDVNM0990001234001099000123<<2', '9002014F3002016VNM<<<<<<<<<<<4', 'TRAN<<THI<GIA<<<<<<<<<<<<<<<<<')):
        d.text((60, 560 + i * 90), t, font=chu(60, 'consola.ttf'), fill=(20, 20, 20))
    return im


def bang_so(w=1800, h=1300):
    im, d = trang(w, h, (255, 255, 255))
    for i in range(16):
        for j in range(7):
            x, y = 60 + j * 240, 60 + i * 72
            d.rectangle((x, y, x + 240, y + 72), outline=(90, 90, 90), width=2)
            d.text((x + 12, y + 18), f'{rng.integers(0, 99999) / 10:,.1f}' if j else f'AA {rng.integers(10**7, 10**8):08d}', font=chu(30, 'arial.ttf'), fill=0)
    return im


def nghieng(im, goc, nen=(90, 90, 95)):
    return im.rotate(goc, Image.Resampling.BICUBIC, expand=True, fillcolor=nen)


def phoi_canh(im):
    w, h = im.size
    he = np.linalg.solve(np.array([[x, y, 1, 0, 0, 0, -X * x, -X * y] for (x, y), (X, Y) in zip(((60, 40), (w - 120, 90), (w - 30, h - 60), (20, h - 10)),
                                                                                                 ((0, 0), (w, 0), (w, h), (0, h)))]
                                  + [[0, 0, 0, x, y, 1, -Y * x, -Y * y] for (x, y), (X, Y) in zip(((60, 40), (w - 120, 90), (w - 30, h - 60), (20, h - 10)),
                                                                                                  ((0, 0), (w, 0), (w, h), (0, h)))], float),
                         np.array([0, w, w, 0, 0, 0, h, h], float))
    return im.transform(im.size, Image.Transform.PERSPECTIVE, he, Image.Resampling.BICUBIC, fillcolor=(80, 80, 80))


def co_chu():
    im, d = trang(1400, 1300, (255, 255, 255))
    y = 30
    for c in (10, 12, 14, 18, 24, 32, 44, 60, 84, 120):
        d.text((40, y), f'Cỡ {c}: CV 300012 — 0123456789', font=chu(c, 'arial.ttf'), fill=0)
        y += int(c * 1.5) + 14
    return im


CAC_ANH = {
    'bia_ro': lambda: bia('CV 300012'),
    'bia_ma_8_so': lambda: nhieu(bia('AA 00305474', nen=(246, 214, 214)), 9),
    'bia_nghieng': lambda: nghieng(bia('BG 845201'), 3.5),
    'noi_dung': lambda: noi_dung(),
    'noi_dung_nhieu': lambda: nhieu(noi_dung(ten='arial.ttf').filter(ImageFilter.GaussianBlur(1.2)), 16),
    'noi_dung_mo_nho': lambda: noi_dung(1000, 1414, 22).filter(ImageFilter.GaussianBlur(0.9)),
    'noi_dung_nguoc': lambda: noi_dung(co=34).rotate(180),
    'noi_dung_xoay_90': lambda: noi_dung(co=34).rotate(90, expand=True),
    'phoi_canh': lambda: nhieu(phoi_canh(noi_dung(co=36)), 5),
    'the_truoc': the,
    'the_nghieng': lambda: nhieu(nghieng(the(), -8), 6),
    'mrz': lambda: nhieu(mrz(), 4),
    'bang_so': bang_so,
    'co_chu': co_chu,
    'dai_ngang': lambda: noi_dung(1500, 120, 40, ['Một dòng dài trên ảnh dẹt: CI 540198 — 12/11/2015']),
    'nho_xiu': lambda: noi_dung(140, 24, 14, ['CV 300012']),
    'trang_trang': lambda: nhieu(trang(1000, 1400)[0], 3),
}

if __name__ == '__main__':
    RA.mkdir(exist_ok=True)
    for ten, ham in CAC_ANH.items():
        im = ham()
        im.save(RA / f'{ten}.jpg', quality=70)
    tong = sum(p.stat().st_size for p in RA.glob('*.jpg'))
    print(f'{len(CAC_ANH)} ảnh, {tong / 1e6:.2f} MB → {RA}')
