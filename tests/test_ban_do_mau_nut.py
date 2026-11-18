"""Màu trạng thái bật của các nút nổi trên bản đồ (ui/web/src/components/chung/ban-do/ban-do.css — 18/11/2026, người dùng về nút cài đặt
cạnh ô tìm: "màu của button này khi active bị xấu, hãy đồng bộ"): cùng kiểu đen / trắng / xám của giao diện, không còn xanh lam ở nút bật
(nút tròn, cột nút trái), ô nền đang chọn, dòng tìm đang chọn. Đọc thẳng file CSS (Vitest của ui/web không nạp CSS)."""

import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / 'ui' / 'web' / 'src' / 'components' / 'chung' / 'ban-do' / 'ban-do.css'


def _quy_tac(css, chon):
    i = css.find(chon + ' {')
    assert i >= 0, chon
    return css[i:css.index('}', i)]


def test_nut_noi_khi_bat_mau_xam():
    css = CSS.read_text(encoding='utf-8')
    for chon in ('.gtdd-ban-do .bdk .nut-tron.bat', '.gtdd-ban-do .leaflet-bar a.bat', '.gtdd-ban-do .bdk .ds-ten .ds-dong.chon'):
        assert re.search(r'rgba\(0,0,0,\.\d+\)', _quy_tac(css, chon)), chon
    assert not re.search(r'26,\s*115,\s*232|#1a73e8', css, re.I)
