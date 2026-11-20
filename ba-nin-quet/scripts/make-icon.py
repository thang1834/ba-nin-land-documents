"""Vẽ logo Bá Nin Quét: chữ T trắng trong ô đen bo góc — cùng logo với giao diện web Bá Nin (favicon.svg ô 64, bo góc 14,
chữ T `M16 16h32v8H36v24h-8V24H16z`). Một bộ hình cho mọi nơi, nên đổi logo chỉ sửa ở đây rồi chạy lại:

    python3 scripts/make-icon.py            (từ thư mục ba-nin-quet/, cần Pillow)

Ghi đè:
- Mac: App/macOS/Assets.xcassets/AppIcon.appiconset/icon_{16…1024}.png — thân bo góc 824/1024 theo lưới icon macOS, có
  bóng; `scripts/windows/build.py` cũng lấy các file này dựng .ico cho bản phát hành Windows.
- iPhone: App/iOS/Assets.xcassets/AppIcon.appiconset/icon_1024{,_dark,_tinted}.png — tràn ô (iOS tự bo góc); bản tối và
  bản tô màu của màn hình chính iOS 18+ cùng hình (đen trắng sẵn).
- Windows: App/Windows/SmartDoc.App/Assets/SmartDoc.ico (16–256).
- Android: App/Android/app/src/main/res/drawable/ic_launcher_{fg,bg}.xml (adaptive icon, vector).
- Trang tải: site/assets/icon-128.png.

Dấu app vẽ tay trên thanh tiêu đề Windows (`MainWindow.xaml`) theo cùng hình.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
NEN = (13, 13, 13, 255)                       # #0D0D0D
CHU = (255, 255, 255, 255)
BO_GOC = 14 / 64                              # bán kính bo góc / cạnh ô
CHU_T = [(16, 16), (48, 16), (48, 24), (36, 24), (36, 48), (28, 48), (28, 24), (16, 24)]   # trong ô 64
SS = 8                                        # vẽ to rồi thu nhỏ cho mép mịn


def o_logo(d, x, y, canh, bo=True):
    """Ô đen + chữ T, góc trên-trái (x, y), cạnh `canh` (đơn vị điểm ảnh của ảnh đang vẽ)."""
    k = canh / 64
    d.rounded_rectangle((x, y, x + canh - 1, y + canh - 1), radius=round(BO_GOC * canh) if bo else 0, fill=NEN)
    d.polygon([(x + px * k, y + py * k) for px, py in CHU_T], fill=CHU)


def thu_nho(im, size):
    return im.resize((size, size), Image.LANCZOS)


def logo(size):
    """Ô tràn ảnh, bo góc như favicon: Windows, trang tải."""
    s = size * SS
    im = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    o_logo(ImageDraw.Draw(im), 0, 0, s)
    return thu_nho(im, size)


def ios_icon():
    """Tràn ô, không bo (iOS tự cắt góc)."""
    im = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))
    o_logo(ImageDraw.Draw(im), 0, 0, 1024, bo=False)
    return im.convert('RGB')


def mac_icon(size):
    """Thân 824/1024 ở giữa (lưới icon macOS), bóng nhẹ phía dưới."""
    s = 1024 * 2
    than, le = 824 * 2, 100 * 2
    bong = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(bong).rounded_rectangle((le, le + 20, le + than - 1, le + than + 19), radius=round(BO_GOC * than),
                                           fill=(0, 0, 0, 90))
    im = bong.filter(ImageFilter.GaussianBlur(20))
    o_logo(ImageDraw.Draw(im), le, le, than)
    return thu_nho(im, size)


def ico(sizes):
    lon = max(sizes)
    out = ROOT / 'App/Windows/SmartDoc.App/Assets/SmartDoc.ico'
    logo(lon).save(out, sizes=[(c, c) for c in sizes], append_images=[logo(c) for c in sizes])


def android_foreground():
    # Vùng thấy được của adaptive icon ~72dp giữa ô 108dp (18…90): chữ T chiếm nửa giữa như trên favicon.
    k, goc = 72 / 64, 18
    diem = [(goc + px * k, goc + py * k) for px, py in CHU_T]
    path = 'M' + ' L'.join(f'{x:.2f},{y:.2f}' for x, y in diem) + 'Z'
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- Sinh bởi scripts/make-icon.py: chữ T trắng (logo Bá Nin). -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp" android:height="108dp"
    android:viewportWidth="108" android:viewportHeight="108">
    <path android:fillColor="#FFFFFF" android:pathData="{path}"/>
</vector>
'''


def android_background():
    return '''<?xml version="1.0" encoding="utf-8"?>
<!-- Sinh bởi scripts/make-icon.py: nền đen (logo Bá Nin). -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp" android:height="108dp"
    android:viewportWidth="108" android:viewportHeight="108">
    <path android:fillColor="#0D0D0D" android:pathData="M0,0h108v108h-108z"/>
</vector>
'''


def main():
    mac = ROOT / 'App/macOS/Assets.xcassets/AppIcon.appiconset'
    for size in (16, 32, 64, 128, 256, 512, 1024):
        mac_icon(size).save(mac / f'icon_{size}.png')
    ios = ROOT / 'App/iOS/Assets.xcassets/AppIcon.appiconset'
    for ten in ('icon_1024.png', 'icon_1024_dark.png', 'icon_1024_tinted.png'):
        ios_icon().save(ios / ten)
    ico([16, 24, 32, 48, 64, 128, 256])
    res = ROOT / 'App/Android/app/src/main/res/drawable'
    (res / 'ic_launcher_fg.xml').write_text(android_foreground(), encoding='utf-8', newline='\n')
    (res / 'ic_launcher_bg.xml').write_text(android_background(), encoding='utf-8', newline='\n')
    logo(128).save(ROOT / 'site/assets/icon-128.png')


if __name__ == '__main__':
    main()
