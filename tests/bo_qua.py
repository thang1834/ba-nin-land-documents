"""Bảng ca bỏ qua theo lý do ở cuối mỗi lượt pytest (PC-4, 28/11/2026 — tests/conftest.py gọi).

Ca bỏ qua vì THIẾU CSDL THỬ (TRUNG_TAM_DB_THU) hay THIẾU NHỊ PHÂN RUST ("chưa dựng …", "chưa có nhị phân …") đếm riêng: biến
BANIN_TRAN_BO_QUA=<số> đặt thì lượt pytest đỏ khi tổng hai loại đó vượt số này (kiem.yml đặt 0 khi kho có secret TRUNG_TAM_DB_THU);
không đặt (hay rỗng) thì chỉ in cảnh báo. Ca bỏ qua có chủ đích khác (Developer Mode Windows, chi_python ở chế độ HTTP thật, ca dài
SO_BUOC_DAI, máy không có LibreOffice / trình duyệt…) không tính."""

import os
import re
from collections import Counter

BIEN_TRAN = 'BANIN_TRAN_BO_QUA'
CSDL, NHI_PHAN, KHAC = 'thiếu CSDL thử', 'thiếu nhị phân Rust', 'khác'
_NHI_PHAN = re.compile(r'chưa (dựng|có) |cần Windows \+ nhị phân')


def phan_loai(ly_do):
    if 'TRUNG_TAM_DB_THU' in ly_do:
        return CSDL
    return NHI_PHAN if _NHI_PHAN.search(ly_do) else KHAC


def ly_do(bao):
    """Lý do của một báo cáo bỏ qua (TestReport / CollectReport), gọn một dòng."""
    lr = bao.longrepr
    s = lr[2] if isinstance(lr, tuple) and len(lr) == 3 else str(lr)
    s = ' '.join(s.split()).removeprefix('Skipped: ')
    return s if len(s) <= 160 else s[:157] + '…'


def tran():
    """Số ca được bỏ qua vì thiếu CSDL / nhị phân; None = chỉ cảnh báo."""
    s = os.environ.get(BIEN_TRAN, '').strip()
    return int(s) if s else None


def tong_hop(cac_bao, tran_cho_phep):
    """→ (Counter {(loại, lý do): số ca}, số ca thiếu CSDL / nhị phân, có vượt trần không)."""
    dem = Counter()
    for b in cac_bao:
        r = ly_do(b)
        dem[phan_loai(r), r] += 1
    thieu = sum(n for (loai, _), n in dem.items() if loai != KHAC)
    return dem, thieu, tran_cho_phep is not None and thieu > tran_cho_phep


def dong_bang(dem, thieu, tran_cho_phep, vuot):
    """Các dòng in ra: mỗi lý do một dòng (nhiều ca trước), rồi một dòng kết luận."""
    if not dem:
        return []
    rong = max(len(loai) for loai, _ in dem)
    dong = [f'{n:5d}  {loai:<{rong}}  {r}' for (loai, r), n in sorted(dem.items(), key=lambda x: (-x[1], x[0]))]
    theo = Counter()
    for (loai, _), n in dem.items():
        theo[loai] += n
    ket = f'{CSDL} {theo[CSDL]} · {NHI_PHAN} {theo[NHI_PHAN]} · {KHAC} {theo[KHAC]}'
    if tran_cho_phep is None:
        ket += f' — chưa đặt {BIEN_TRAN}: chỉ cảnh báo' if thieu else ''
    else:
        ket += f' — {BIEN_TRAN}={tran_cho_phep}: ' + (f'{thieu} ca thiếu CSDL / nhị phân vượt trần → lượt pytest ĐỎ' if vuot else 'trong trần')
    return dong + [ket]
