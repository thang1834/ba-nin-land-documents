"""Lớp Tripod (scripts/may_chu/tripod.py) — máy chủ trung tâm dùng (trung_tam/routers/tripod.py; tuyến của nó test ở
tests/may_chu_trung_tam/). Các test qua máy chủ tiếp nhận 8510 đã bỏ cùng máy chủ đó (16/11/2026)."""

import pytest

from may_chu import tripod as TP


def test_san_sang_theo_luot_cho_lenh():
    """Sẵn sàng = đang giữ một lượt chờ lệnh, hoặc vừa hỏi trong SONG giây; quá hạn thì máy tính không ra lệnh được."""
    gio = {'v': 1000.0}
    tp = TP.Tripod(dong_ho=lambda: gio['v'])
    assert tp.bat({'id': 'a', 'ten': 'A'}, {'rong': 'x', 'cao': -5, 'kieu': 'la'}) == ''
    assert tp.san_sang() and tp.thong_so == {'rong': 0, 'cao': 0, 'kieu': 'khung'}  # thông số lạ không làm hỏng
    gio['v'] += TP.SONG + 1
    assert not tp.san_sang()
    with pytest.raises(TP.ChuaSanSang):
        tp.ra_lenh('ho_so', {}, 'x')
    tp.vao_cho()                                                                    # đang giữ lượt chờ: sẵn sàng dù lâu
    gio['v'] += 100
    assert tp.san_sang()
    l = tp.ra_lenh('ho_so', {'ho_so_id': 'h'}, 'nhãn')
    with pytest.raises(TP.DangChup):
        tp.ra_lenh('ho_so', {}, 'x')
    with pytest.raises(TP.HetHan):
        tp.lenh_cua(l['id'], 'may-khac')                                            # lệnh của điện thoại tripod, máy khác không gửi ảnh vào được
    assert tp.nhan_lenh('a') == {'id': l['id'], 'kieu': 'ho_so', 'nhan': 'nhãn'} and tp.nhan_lenh('a') is None
    tp.xong(l['id'], ket_qua={'ok': 1})
    assert l['xong'] and l['ket_qua'] == {'ok': 1}
    with pytest.raises(TP.HetHan):
        tp.lenh_cua(l['id'], 'a')
