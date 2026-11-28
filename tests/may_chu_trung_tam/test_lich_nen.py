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
    monkeypatch.setattr(lich_nen, 'THU_MUC_BAT', tmp_path)
    return tmp_path


def _bat(thu_muc, viec):
    (thu_muc / f'{lich_nen.TIMER[viec]}.timer').write_text('', encoding='utf-8')


def test_da_bat_timer(thu_muc_bat):
    assert not any(lich_nen.da_bat_timer(v) for v in lich_nen.TIMER)
    _bat(thu_muc_bat, 'so-theo-doi-sheet')
    assert [v for v in lich_nen.TIMER if lich_nen.da_bat_timer(v)] == ['so-theo-doi-sheet']


def _chay_vong(mod, monkeypatch, nhip):
    """Chạy mod._vong tới nhịp ngủ thứ `nhip` (time.sleep giả) → số lượt nó đã làm."""
    lam, ngu = [], []

    def sleep(_giay):
        ngu.append(1)
        if len(ngu) >= nhip:
            raise Thoi()
    monkeypatch.setattr(mod.time, 'sleep', sleep)
    app = SimpleNamespace(state=SimpleNamespace(nen=SimpleNamespace(la_minh=lambda: True)))
    ten = 'chay_mot_luot' if mod is LBN else 'luot'
    monkeypatch.setattr(mod, ten, lambda a: lam.append(a))
    with pytest.raises(Thoi):
        mod._vong(app)
    return len(lam)


@pytest.mark.parametrize('mod, viec, nhip', [(STS, 'so-theo-doi-sheet', 3), (PLS, 'phan-loai-sheet', 3), (LBN, 'bao-cao-ngay', 3)])
def test_luong_nen_thoi_khi_timer_da_bat(thu_muc_bat, monkeypatch, mod, viec, nhip):
    assert _chay_vong(mod, monkeypatch, nhip) > 0                     # chưa bật timer: luồng trong API chạy như cũ
    _bat(thu_muc_bat, viec)
    assert _chay_vong(mod, monkeypatch, nhip) == 0                    # timer đã bật: lượt do timer chạy, không chạy hai lần


def test_luot_sheet_ban_rust_lam_duoc_thi_thoi(monkeypatch):
    for mod in (STS, PLS):
        lam = []
        monkeypatch.setattr(mod, 'chay_mot_luot', lambda a, lam=lam: lam.append(a))
        monkeypatch.setattr(mod, 'chay_rust', lambda: 0)
        mod.luot('app')
        monkeypatch.setattr(mod, 'chay_rust', lambda: None)               # tắt / nhường → bản Python
        mod.luot('app')
        assert lam == ['app']


@pytest.mark.parametrize('viec, mod, ten', [('bao-cao-ngay', LBN, 'chay_mot_luot'), ('so-theo-doi-sheet', STS, 'luot'),
                                            ('phan-loai-sheet', PLS, 'luot')])
def test_lenh_mot_luot(monkeypatch, viec, mod, ten):
    from trung_tam import ung_dung
    dong, lam = [], []
    app = SimpleNamespace(state=SimpleNamespace(engine=SimpleNamespace(dispose=lambda: dong.append(1))))
    monkeypatch.setattr(ung_dung, 'tao_ung_dung', lambda: app)
    monkeypatch.setattr(mod, ten, lambda a: lam.append(a))
    assert lich_nen.main([viec]) == 0
    assert lam == [app] and dong == [1]


def test_lenh_sai_viec():
    with pytest.raises(SystemExit) as e:
        lich_nen.main(['khong-co'])
    assert e.value.code == 2
