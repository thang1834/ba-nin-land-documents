"""Rà soát C5f (T9-901b — người dùng chốt 29/10/2026 "giữ chặn khi có ustation.exe đang chạy, câu báo chỉ cách tắt (Hủy / Task
Manager)"): câu doc_dgn.MicroStationDangMo nói rõ đóng MicroStation đang mở rồi đọc lại; không thấy cửa sổ nào (bản ngầm còn sót sau khi
máy treo / tắt giao diện giữa lúc đọc) thì bấm Hủy ở trang Bản đồ hoặc tắt ustation.exe trong Task Manager — và trang Bản đồ hiện đủ câu
đó (ô đỏ) sau lượt đọc, không bắt mở Log. COM giả như test_rs_c5b_microstation (không có MicroStation thật), AppTest, không mạng."""

import pytest

from test_rs_c5b_microstation import TRANG_BAN_DO, AppTest, _bo_co_dgn, may  # noqa: F401 — fixture may (COM đơn thể hiện giả)


def _cau_dang_mo(may, tmp_path):
    from ban_do import doc_dgn
    may.mo_tay()                                                    # người dùng (hoặc bản ngầm còn sót) đang mở MicroStation
    with pytest.raises(doc_dgn.MicroStationDangMo) as e:
        with doc_dgn.PhienMicroStation(pid_dir=tmp_path):
            pass
    return str(e.value)


def test_t9_901b_cau_microstation_dang_mo_chi_cach_tat(may, tmp_path):
    """Câu báo: đóng MicroStation đang mở rồi đọc lại; không thấy cửa sổ (bản ngầm còn sót sau máy treo / tắt giao diện giữa lúc đọc)
    → bấm ⏹ Dừng ở trang Bản đồ (nút Hủy trước rà soát RV-3 của C4) hoặc tắt ustation.exe trong Task Manager. Vẫn chặn (MicroStationDangMo), không đụng phiên đang mở."""
    cau = _cau_dang_mo(may, tmp_path)
    assert cau.startswith('MicroStation đang mở trên máy này')
    for y in ('đóng MicroStation đang mở', 'rồi đọc lại', 'không thấy cửa sổ MicroStation nào', 'máy treo', 'tắt giao diện giữa lúc đọc',
              'bấm ⏹ Dừng ở trang Bản đồ', 'tắt ustation.exe trong Task Manager'):
        assert y in cau, (y, cau)
    assert all(not a.thoat and a.visible == [] and a.mo == [] for a in may.song.values())


class _RunnerXong:
    """JobRunner giả: lượt đọc bản đồ vừa xong (mã 1) với log của xuat_ban_do."""

    def __init__(self, log):
        self.log, self.label, self.started_at = log, 'Đọc bản đồ', None

    def status(self):
        return {'running': False, 'label': self.label, 'argv': [], 'elapsed': '0 phút 3 giây', 'returncode': 1, 'log_file': ''}

    def is_running(self):
        return False

    def finished_count(self):
        return 1

    def tail(self, n=400):
        return self.log

    def stop(self):
        return False


def test_t9_901b_trang_ban_do_hien_du_cau_microstation(may, dia_ban_tam, tmp_path, monkeypatch):
    """Trang Bản đồ sau lượt đọc bị từ chối vì MicroStation đang mở: khung kết quả hiện đủ câu (cách đóng, Hủy, Task Manager) — trước đây chỉ
    'Đọc dừng/lỗi (mã 1)', câu nằm trong Log thu gọn."""
    from core import runner as R
    cau = _cau_dang_mo(may, tmp_path)
    _bo_co_dgn(dia_ban_tam)
    log = f'GIAI ĐOẠN 1: đọc 1 file\n[1/1] [DC82.dgn] tờ 82\n  ✗ {cau}\nXONG: 0 tờ, 1 lỗi\n'
    monkeypatch.setattr(R, 'get_runner', lambda: _RunnerXong(log))
    at = AppTest.from_file(str(TRANG_BAN_DO), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    # khung kết quả (PR #33) liệt kê từng lỗi kèm lý do: câu đầy đủ hiện ngay, không kèm gợi ý chung 'kiểm MicroStation V8i…'
    dong = [m.value for m in at.markdown if cau in m.value]
    assert dong, [m.value[:120] for m in at.markdown]
    assert not any('cách xử lý' in d for d in dong), dong


def test_control_t9_901b_luot_doc_loi_khac_khong_hien_cau_microstation(dia_ban_tam, monkeypatch):
    """CONTROL: lượt đọc lỗi vì lý do khác (không phải MicroStation đang mở) → trang không thêm ô đỏ về MicroStation."""
    from core import runner as R
    _bo_co_dgn(dia_ban_tam)
    log = 'GIAI ĐOẠN 1: đọc 1 file\n[1/1] [DC82.dgn] tờ 82\n  ✗ MicroStation không mở được DC82.dgn: lỗi giả\nXONG: 0 tờ, 1 lỗi\n'
    monkeypatch.setattr(R, 'get_runner', lambda: _RunnerXong(log))
    at = AppTest.from_file(str(TRANG_BAN_DO), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert not [e.value for e in at.error if 'MicroStation' in e.value]
