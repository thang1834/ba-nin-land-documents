"""Chó canh treo test (issue #1155): dump stack ở ngưỡng mềm, thoát worker ở trần cứng.

Kiểm #717/#718/#719 treo gần 2 giờ mỗi lượt vì watchdog chỉ in stack, không giết test —
lượt kiểm chỉ kết thúc khi hết timeout-minutes của job. Trần cứng mặc định 1200 giây:
quá hạn thì in stack ra fd 2 rồi os._exit(3), xdist ghi test lỗi và thay worker.
"""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    'conftest_cho_canh', Path(__file__).with_name('conftest.py'))
_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_conftest)


def test_cho_canh_treo_tran_cung(monkeypatch):
    # Đọc ngưỡng: giá trị hỏng về mặc định, 0 = tắt.
    monkeypatch.setenv('BANIN_TEST_TREO_CUNG_GIAY', 'hỏng')
    assert _conftest._doc_giay('BANIN_TEST_TREO_CUNG_GIAY', 1200) == 1200
    monkeypatch.setenv('BANIN_TEST_TREO_CUNG_GIAY', '0')
    assert _conftest._hen_giet('tests/x.py::test_treo', 0) is None
    # 'nan'/'inf' qua được float() nhưng giết chó canh lặng lẽ (Timer(inf) OverflowError,
    # dump nan không bao giờ bắn) — phải về mặc định như giá trị hỏng.
    for xau in ('nan', 'inf', '-inf'):
        monkeypatch.setenv('BANIN_TEST_TREO_CUNG_GIAY', xau)
        assert _conftest._doc_giay('BANIN_TEST_TREO_CUNG_GIAY', 1200) == 1200, xau
    assert _conftest._hen_giet('tests/x.py::test_treo', float('inf')) is None

    # Hẹn giờ: đúng hạn, đúng nodeid, daemon để không giữ tiến trình.
    da_hen = {}

    class HenGia:
        def __init__(self, giay, ham, args=(), kwargs=None):
            da_hen.update(giay=giay, ham=ham, args=args, kwargs=kwargs)
            self.daemon = False

        def start(self):
            da_hen['chay'] = True

        def cancel(self):
            da_hen['huy'] = True

    ma_thoat_hen = []
    t = _conftest._hen_giet('tests/x.py::test_treo', 1200, hen=HenGia, thoat=ma_thoat_hen.append)
    assert da_hen['giay'] == 1200 and da_hen['args'] == ('tests/x.py::test_treo', 1200)
    assert da_hen['chay'] and t.daemon
    t.cancel()
    assert da_hen['huy']
    # Race hủy/bắn: callback đã bắt đầu chạy trước cancel() (Timer.cancel không rút lại
    # được) mà test đã xong thì không được giết worker oan ở test kế tiếp.
    da_hen['ham'](*da_hen['args'], **da_hen['kwargs'])
    assert ma_thoat_hen == []
    # Chưa hủy mà tới trần thì vẫn giết đúng mã 3.
    t2 = _conftest._hen_giet('tests/x.py::test_treo', 1200, hen=HenGia, thoat=ma_thoat_hen.append)
    da_hen['ham'](*da_hen['args'], **da_hen['kwargs'])
    assert ma_thoat_hen == [3]
    t2.cancel()

    # Tới trần: thoát mã 3 (không nuốt lỗi, không trả về chạy tiếp).
    ma_thoat = []
    _conftest._giet_treo('tests/x.py::test_treo', 1200, thoat=ma_thoat.append)
    assert ma_thoat == [3]
