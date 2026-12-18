"""Màu trạng thái bật của các nút nổi trên bản đồ (ui/web/src/components/chung/ban-do/ban-do.css — 18/11/2026, người dùng về nút cài đặt
cạnh ô tìm: "màu của button này khi active bị xấu, hãy đồng bộ"): cùng kiểu đen / trắng / xám của giao diện, không còn xanh lam ở nút bật
(nút tròn, cột nút trái), ô nền đang chọn, dòng tìm đang chọn. Đọc thẳng file CSS (Vitest của ui/web không nạp CSS)."""

import re
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
CSS = GOC / 'ui' / 'web' / 'src' / 'components' / 'chung' / 'ban-do' / 'ban-do.css'
MAIN_CSS = GOC / 'ui' / 'web' / 'src' / 'assets' / 'main.css'


def _quy_tac(css, chon):
    i = css.find(chon + ' {')
    assert i >= 0, chon
    return css[i:css.index('}', i)]


def _gia_tri(css, quy_tac):
    # UI đợt 2 token hoá màu: var(--gtdd-...) tra định nghĩa ở main.css rồi mới kiểm giá trị thật
    chinh = MAIN_CSS.read_text(encoding='utf-8')
    return re.sub(r'var\((--gtdd-[\w-]+)\)',
                  lambda m: re.search(re.escape(m.group(1)) + r':\s*([^;]+);', chinh).group(1), quy_tac)


def test_nut_noi_khi_bat_mau_xam():
    css = CSS.read_text(encoding='utf-8')
    for chon in ('.gtdd-ban-do .bdk .nut-tron.bat', '.gtdd-ban-do .leaflet-bar a.bat', '.gtdd-ban-do .bdk .ds-ten .ds-dong.chon'):
        assert re.search(r'rgba\(0,0,0,\.\d+\)', _gia_tri(css, _quy_tac(css, chon))), chon
    assert not re.search(r'26,\s*115,\s*232|#1a73e8', css, re.I)


def test_nen_kinh_du_dac_doc_tren_anh_ve_tinh():
    # 14/12/2026 Walter: tên trong dropdown tìm kiếm mờ khó đọc trên ảnh vệ tinh (nền kính .55)
    css = CSS.read_text(encoding='utf-8')
    for chon in ('.gtdd-ban-do .kinh', '.gtdd-ban-do .leaflet-bar'):
        m = re.search(r'rgba\(255,255,255,\.(\d+)\)', _gia_tri(css, _quy_tac(css, chon)))
        assert m and int(m.group(1)) >= 85, chon
    # danh sách tên đặc hơn kính thường: token --gtdd-nen-kinh-dac .98 (chế độ tối bản đồ từng gộp vào --gtdd-nen-kinh .88)
    m = re.search(r'rgba\(255,255,255,\.(\d+)\)', _gia_tri(css, _quy_tac(css, '.gtdd-ban-do .bdk .ds-ten')))
    assert m and int(m.group(1)) >= 98
