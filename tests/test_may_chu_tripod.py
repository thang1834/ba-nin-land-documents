"""Lớp Tripod (scripts/may_chu/tripod.py) — máy chủ trung tâm dùng (trung_tam/routers/tripod.py; tuyến của nó test ở
tests/may_chu_trung_tam/). Các test qua máy chủ tiếp nhận 8510 đã bỏ cùng máy chủ đó (16/11/2026)."""

import pytest

from may_chu import tripod as TP


def test_san_sang_theo_luot_cho_lenh():
    """Sẵn sàng = đang giữ một lượt chờ lệnh, hoặc vừa hỏi trong ALIVE_SECONDS giây; quá hạn thì máy tính không ra lệnh được."""
    gio = {'v': 1000.0}
    tp = TP.Tripod(clock=lambda: gio['v'])
    assert tp.start({'id': 'a', 'ten': 'A'}, {'rong': 'x', 'cao': -5, 'kieu': 'la'}) == ''
    assert tp.ready() and tp.specs == {'rong': 0, 'cao': 0, 'kieu': 'khung'}  # thông số lạ không làm hỏng
    gio['v'] += TP.ALIVE_SECONDS + 1
    assert not tp.ready()
    with pytest.raises(TP.NotReady):
        tp.issue_command('ho_so', {}, 'x')
    tp.enter_poll()                                                                    # đang giữ lượt chờ: sẵn sàng dù lâu
    gio['v'] += 100
    assert tp.ready()
    l = tp.issue_command('ho_so', {'ho_so_id': 'h'}, 'nhãn')
    with pytest.raises(TP.Capturing):
        tp.issue_command('ho_so', {}, 'x')
    with pytest.raises(TP.Expired):
        tp.command_of(l['id'], 'may-khac')                                            # lệnh của điện thoại tripod, máy khác không gửi ảnh vào được
    assert tp.take_command('a') == {'id': l['id'], 'kieu': 'ho_so', 'nhan': 'nhãn'} and tp.take_command('a') is None
    tp.done(l['id'], result={'ok': 1})
    assert l['xong'] and l['ket_qua'] == {'ok': 1}
    with pytest.raises(TP.Expired):
        tp.command_of(l['id'], 'a')
