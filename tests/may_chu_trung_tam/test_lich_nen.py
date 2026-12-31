"""Việc nền theo lịch ra khỏi tiến trình API (KT-5, trung_tam/lich_nen.py): lệnh một lượt cho timer systemd, và công tắc chuyển — timer
đã bật thì luồng nền cùng việc trong API thôi, chưa bật thì chạy như cũ. Không cần CSDL, không chạm systemd thật (thư mục giả)."""

from types import SimpleNamespace

import pytest

from trung_tam import lich_bao_cao_ngay as LBN
from trung_tam import lich_nen
from trung_tam import phan_loai_sheet as PLS
from trung_tam import so_theo_doi_sheet as STS


class Thoi(BaseException):
    """Cắt vòng lặp vô tận của luồng nền sau vài nhịp."""


@pytest.fixture
def thu_muc_bat(tmp_path, monkeypatch):
    monkeypatch.setattr(lich_nen, 'ENABLED_DIR', tmp_path)
    return tmp_path


def _bat(thu_muc, viec):
    (thu_muc / f'{lich_nen.TIMER[viec]}.timer').write_text('', encoding='utf-8')


def test_da_bat_timer(thu_muc_bat):
    assert not any(lich_nen.timer_enabled(v) for v in lich_nen.TIMER)
    _bat(thu_muc_bat, 'so-theo-doi-sheet')
    assert [v for v in lich_nen.TIMER if lich_nen.timer_enabled(v)] == ['so-theo-doi-sheet']


def _chay_vong(mod, monkeypatch, nhip):
    """Chạy mod._loop tới nhịp ngủ thứ `nhip` (time.sleep giả) → số lượt nó đã làm."""
    lam, ngu = [], []

    def sleep(_giay):
        ngu.append(1)
        if len(ngu) >= nhip:
            raise Thoi()
    monkeypatch.setattr(mod.time, 'sleep', sleep)
    app = SimpleNamespace(state=SimpleNamespace(background_lock=SimpleNamespace(is_alone=lambda: True)))
    ten = 'run_pass' if mod is LBN else 'run_pass'
    monkeypatch.setattr(mod, ten, lambda a: lam.append(a))
    with pytest.raises(Thoi):
        (mod._loop if mod is STS else mod._loop)(app)
    return len(lam)


@pytest.mark.parametrize('mod, viec, nhip', [(STS, 'so-theo-doi-sheet', 3), (PLS, 'phan-loai-sheet', 3), (LBN, 'bao-cao-ngay', 3)])
def test_luong_nen_thoi_khi_timer_da_bat(thu_muc_bat, monkeypatch, mod, viec, nhip):
    assert _chay_vong(mod, monkeypatch, nhip) > 0                     # chưa bật timer: luồng trong API chạy như cũ
    _bat(thu_muc_bat, viec)
    assert _chay_vong(mod, monkeypatch, nhip) == 0                    # timer đã bật: lượt do timer chạy, không chạy hai lần


def test_luot_sheet_ban_rust_lam_duoc_thi_thoi(monkeypatch):
    for mod, ten_rust in ((STS, 'run_rust'), (PLS, 'run_rust')):
        lam = []
        monkeypatch.setattr(mod, 'run_one_pass', lambda a, lam=lam: lam.append(a))
        monkeypatch.setattr(mod, ten_rust, lambda: 0)
        mod.run_pass('app')
        monkeypatch.setattr(mod, ten_rust, lambda: None)                 # tắt / nhường → bản Python
        mod.run_pass('app')
        assert lam == ['app']


@pytest.mark.parametrize('viec, mod, ten', [('bao-cao-ngay', LBN, 'run_pass'), ('so-theo-doi-sheet', STS, 'run_pass'),
                                            ('phan-loai-sheet', PLS, 'run_pass')])
def test_lenh_mot_luot(monkeypatch, viec, mod, ten):
    from trung_tam import ung_dung
    dong, lam = [], []
    app = SimpleNamespace(state=SimpleNamespace(engine=SimpleNamespace(dispose=lambda: dong.append(1))))
    monkeypatch.setattr(ung_dung, 'create_app', lambda: app)
    monkeypatch.setattr(mod, ten, lambda a: lam.append(a))
    assert lich_nen.main([viec]) == 0
    assert lam == [app] and dong == [1]


def test_lenh_sai_viec():
    with pytest.raises(SystemExit) as e:
        lich_nen.main(['khong-co'])
    assert e.value.code == 2


@pytest.mark.parametrize('argv', [['so-theo-doi-sheet', '--dia-ban', '3'], ['phan-loai-sheet', '--sheet', '3'],
                                  ['bao-cao-ngay', '--dia-ban', '3', '--sheet', '3'], ['bao-cao-ngay', '--dia-ban', 'x']])
def test_lenh_phan_le_sai(argv):
    with pytest.raises(SystemExit) as e:
        lich_nen.main(argv)
    assert e.value.code == 2


def test_lenh_mot_dia_ban_cho_ban_rust(monkeypatch, capsys):
    """--dia-ban: một vòng của lượt (mot_dia_ban — cập nhật + Google Sheet), không lấy khóa lượt, một dòng JSON cho bản Rust đọc;
    --sheet: chỉ đưa lên Google Sheet khi máy chủ nối Drive."""
    from trung_tam import ung_dung
    from trung_tam.routers import tien_do_bao_cao_ngay as R
    app = SimpleNamespace(state=SimpleNamespace(engine=SimpleNamespace(dispose=lambda: None)))
    monkeypatch.setattr(ung_dung, 'create_app', lambda: app)
    monkeypatch.setattr(LBN, 'run_pass', lambda a: pytest.fail('không lấy khóa lượt'))
    for kq in (2, None):
        monkeypatch.setattr(LBN, 'one_locality', lambda a, i, kq=kq: kq if (a, i) == (app, 7) else pytest.fail('sai địa bàn'))
        assert lich_nen.main(['bao-cao-ngay', '--dia-ban', '7']) == 0
        assert capsys.readouterr().out == f'{{"dia_ban_id": 7, "so_thon": {"null" if kq is None else kq}}}\n'
    dua = []
    monkeypatch.setattr(R, 'dong_bo_nen', lambda a, i: dua.append(i))
    for co in (False, True):
        monkeypatch.setattr(R, '_has_drive', lambda a, co=co: co)
        assert lich_nen.main(['bao-cao-ngay', '--sheet', '5']) == 0
    assert dua == [5] and capsys.readouterr().out == ''


def test_mot_dia_ban_loi_chi_ghi_log(monkeypatch, caplog):
    def hong(app, id_):
        raise RuntimeError('x')
    monkeypatch.setattr(LBN, 'update_one', hong)
    assert LBN.one_locality('app', 3) is None and 'lỗi ở địa bàn id 3' in caplog.text
    monkeypatch.setattr(LBN, 'update_one', lambda app, id_: 4)
    assert LBN.one_locality('app', 3) == 4
