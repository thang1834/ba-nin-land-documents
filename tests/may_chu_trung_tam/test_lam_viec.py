"""Máy làm việc của máy chủ (trung_tam/lam_viec.py), KT-4 28/11/2026: hai làn (việc ngắn không xếp sau Bước 5 dài), lượt quét định kỳ
trong vòng nhận việc, tiến trình con của làn ngắn tự mở lại. Dừng giữa một việc: test_bao_cao.py (SIGTERM giữa Bước 5); chạy cả tiến
trình thật + dừng: test_lam_viec_rust.py."""

import subprocess
import sys
import time

from sqlalchemy import text

from trung_tam import lam_viec
from trung_tam import mo_hinh as M
from trung_tam import viec as V


def _hang(phien):
    db = M.Locality(ma='tinh_t/xa_l', ten_tinh='Tỉnh T', ten_xa='Xã L')
    phien.add(db)
    phien.flush()
    dai = V.create(phien, None, db.id, 'bao_cao', {'xuat_ho_so': 'khong'})           # không gắn phiên: thân việc báo lỗi ngay
    ngan = V.create(phien, None, db.id, 'cap_nhat_so', {'bang': 'ra_soat.xlsx'}, key_central='so_nen:x')
    phien.commit()
    return dai.id, ngan.id


def test_hai_lan_chia_loai_viec(phien, app_thu):
    """Làn ngắn chỉ nhận Bước 2 / ghi sổ nền — việc ngắn xếp SAU một báo cáo Bước 5 vẫn được làm trước; làn dài chỉ nhận Bước 5 /
    Bước 1; hai làn phủ đúng mọi loại của máy chủ."""
    assert sorted(lam_viec.LONG_LANE + lam_viec.SHORT_LANE) == sorted(lam_viec.ALL_KIND)
    dai, ngan = _hang(phien)
    nm = app_thu.state.session_factory
    assert lam_viec.run_one_job(nm, None, all_kind=lam_viec.SHORT_LANE) == 'loi'
    assert lam_viec.run_one_job(nm, None, all_kind=lam_viec.SHORT_LANE) is None             # Bước 5 không sang làn ngắn
    phien.expire_all()
    assert (phien.get(M.Job, ngan).trang_thai, phien.get(M.Job, dai).trang_thai) == ('loi', 'cho')
    assert lam_viec.run_one_job(nm, None, all_kind=lam_viec.LONG_LANE) == 'loi'
    assert lam_viec.run_one_job(nm, None, all_kind=lam_viec.LONG_LANE) is None


def test_vong_quet_truoc_khi_nhan(phien, app_thu, monkeypatch):
    """KT-4 (a): vòng nhận việc quét hàng đợi ngay lượt đầu (rồi mỗi QUET_GIAY giây) — việc quá hạn lâu của MÁY THỢ (làn này không nhận)
    vẫn về hàng; quét hỏng thì vòng chạy tiếp."""
    db = M.Locality(ma='tinh_t/xa_q', ten_tinh='Tỉnh T', ten_xa='Xã Q')
    phien.add(db)
    phien.flush()
    v = M.Job(dia_ban_id=db.id, loai='ocr', trang_thai='dang_lam', so_lan_nhan=1,
               han_thue=text(f"now() - interval '{V.RETURN_AFTER_SECONDS + 60} seconds'"))
    phien.add(v)
    phien.commit()
    lam_viec.loop(app_thu.state.session_factory, None, lam_viec.SHORT_LANE, one_time=True)
    phien.expire_all()
    v = phien.get(M.Job, v.id)
    assert (v.trang_thai, v.thong_bao, v.han_thue) == ('cho', V.RETURN_TO_QUEUE_MESSAGE, None)

    def hong(_p):
        raise RuntimeError('CSDL bận')
    monkeypatch.setattr(lam_viec.V, 'return_overdue', hong)
    assert lam_viec.scan(app_thu.state.session_factory) == 0


def test_lan_ngan_tu_mo_lai_va_dung(monkeypatch):
    """Tiến trình con của làn ngắn chết (CSDL vừa khởi động lại…) thì mở lại — kể cả lúc làn dài đang bận; thoi() dừng nó và thôi mở lại."""
    monkeypatch.setattr(lam_viec.ShortLane, 'PAUSE_REOPEN', 0.1)
    mo = []
    goc = subprocess.Popen

    def dem(*a, **kw):
        mo.append(a[0])
        return goc(*a, **kw)
    monkeypatch.setattr(lam_viec.subprocess, 'Popen', dem)
    chet = lam_viec.ShortLane(5, command=[sys.executable, '-c', 'import sys; sys.exit(3)'])
    het = time.monotonic() + 20
    while len(mo) < 3 and time.monotonic() < het:
        time.sleep(0.05)
    chet.stop(wait_seconds=10)
    assert len(mo) >= 3
    da_mo = len(mo)
    time.sleep(0.5)
    assert len(mo) == da_mo                                                                    # dừng rồi: không mở lại nữa
    song = lam_viec.ShortLane(5, command=[sys.executable, '-c', 'import time; time.sleep(60)'])
    bat_dau = time.monotonic()
    song.stop(wait_seconds=10)
    assert song.remaining.poll() is not None and time.monotonic() - bat_dau < 15
