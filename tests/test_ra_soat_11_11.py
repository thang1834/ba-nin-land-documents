"""Rà soát toàn dự án 11/11/2026 (đọc / ghi, đầu vào / đầu ra, GPU) — mỗi sửa đổi lõi một test nhỏ:
GPU lùi về CPU được phát hiện và báo; dọn sao lưu; tên thư mục hồ sơ an toàn trên Windows; file tạm của máy chủ tiếp nhận không
nằm lại; bộ đếm IP sai PIN không lớn dần; bộ nhớ đọc mã hỏng không bị coi là "chưa đọc". Không dữ liệu thật."""

import importlib
import importlib.util
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'ui'))

import config  # noqa: E402
from ocr import ingest, toa_do  # noqa: E402


def _toa_do_rieng():
    spec = importlib.util.spec_from_file_location('toa_do_thu_gpu_that', Path(toa_do.__file__))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.ma_nguon
def test_gpu_co_goi_nhung_phien_that_chay_cpu_thi_bao_va_lui_nhanh_cpu(monkeypatch, capsys):
    """Gói onnxruntime-gpu luôn liệt kê CUDAExecutionProvider dù thiếu DLL CUDA / cuDNN; phiên thật lùi về CPU mà RapidOCR và onnxruntime
    chỉ cảnh báo ở mức log đã tắt. Nay _lay_engine đọc provider thật: lùi CPU → co_gpu() False, tien_trinh_toi_da về nhánh CPU, một dòng ⚠
    mỗi tiến trình (kèm lỗi preload_dlls), không in lại ở engine sau; phiên thật chạy CUDA → không báo."""
    m = _toa_do_rieng()
    cfg = importlib.import_module('config')
    nha, provider = ['CUDAExecutionProvider', 'CPUExecutionProvider'], ['CPUExecutionProvider']

    class RapidGia:
        def __init__(self, params):
            self.text_det = SimpleNamespace(session=SimpleNamespace(session=SimpleNamespace(get_providers=lambda: list(provider))))

    def preload_hong():
        raise OSError('cudnn64_9.dll not found')
    monkeypatch.setitem(sys.modules, 'rapidocr', SimpleNamespace(RapidOCR=RapidGia))
    monkeypatch.setitem(sys.modules, 'onnxruntime', SimpleNamespace(get_available_providers=lambda: nha, preload_dlls=preload_hong,
                                                                    set_default_logger_severity=lambda n: None))
    monkeypatch.setattr(cfg, 'RAPIDOCR_GPU', True)
    monkeypatch.setattr(os, 'cpu_count', lambda: 16)
    assert m.co_gpu() and m.tien_trinh_toi_da() == 2                       # chưa dựng engine: theo gói
    m._lay_engine(4)
    ra = capsys.readouterr().out
    assert '⚠ RapidOCR: máy có gói GPU (CUDA) nhưng onnxruntime đang chạy CPU' in ra and 'cudnn64_9.dll' in ra and 'Đang đọc bằng CPU 4 luồng' in ra
    assert m._gpu_lui_cpu and not m.co_gpu() and m.tien_trinh_toi_da() == 8 and m.may_doc() == 'CPU 4 luồng'
    m._engine = None
    m._lay_engine(2)                                                       # engine sau: không in lại
    assert capsys.readouterr().out == ''
    provider[:] = ['CUDAExecutionProvider']                                # máy cài đủ DLL: phiên thật chạy CUDA
    m._engine, m._da_bao_cpu = None, False
    m._lay_engine()
    assert capsys.readouterr().out == '' and not m._gpu_lui_cpu and m.co_gpu() and m.may_doc() == 'GPU (CUDA)'


def test_don_sao_luu_giu_30_ban_moi_nhat(tmp_path):
    """Mỗi lần Lưu rà soát / ghi sổ chép nguyên file vài MB vào sao lưu, không ai dọn → vài GB/ngày. don_sao_luu giữ 30 bản mới nhất
    theo giờ sửa (tên không quyết định), bỏ file không đúng mẫu, thư mục không có → 0."""
    for i in range(35):
        f = tmp_path / f'ra_soat_{35 - i:03d}.xlsx'                       # tên ngược thứ tự với giờ sửa
        f.write_bytes(b'x')
        os.utime(f, (1_700_000_000 + i, 1_700_000_000 + i))
    (tmp_path / 'ghi_chu.txt').write_text('giữ', encoding='utf-8')
    assert config.don_sao_luu(tmp_path) == 5
    con = sorted(p.name for p in tmp_path.glob('*.xlsx'))
    assert len(con) == 30 and 'ra_soat_035.xlsx' not in con and 'ra_soat_001.xlsx' in con   # 5 file cũ nhất (giờ sửa nhỏ nhất) bị xóa
    assert (tmp_path / 'ghi_chu.txt').exists() and config.don_sao_luu(tmp_path / 'khong_co') == 0


def test_don_sao_luu_giu_moi_ngay_mot_ban_cua_14_ngay(tmp_path):
    """Rà soát 12/11/2026: 30 bản mới nhất chỉ phủ một quãng trong buổi làm (mỗi lần Lưu một bản) — bản của hôm trước / trước Bước 2 bị
    cuốn mất. Nay giữ thêm mỗi ngày một bản cho 14 ngày gần nhất có bản sao lưu: bản có giờ sửa muộn nhất của ngày (bản sao chép bằng
    copy2 giữ giờ sửa của sổ → đó là trạng thái cuối ngày, tức bản chép trước lần ghi đầu tiên của ngày làm việc kế); ngày cũ hơn thì bỏ."""
    from datetime import datetime
    for ngay in range(1, 21):                                             # 01–20/10, mỗi ngày ba bản 08:00, 12:00, 16:00
        for gio in (8, 12, 16):
            f = tmp_path / f'so_{ngay:02d}_{gio:02d}.xlsx'
            f.write_bytes(b'x')
            luc = datetime(2026, 10, ngay, gio).timestamp()
            os.utime(f, (luc, luc))
    assert config.don_sao_luu(tmp_path) == 26
    con = {p.name for p in tmp_path.glob('*.xlsx')}
    moi_nhat = {f'so_{n:02d}_{g:02d}.xlsx' for n in range(11, 21) for g in (8, 12, 16)}       # 30 bản mới nhất = 11–20/10
    cuoi_ngay = {f'so_{n:02d}_16.xlsx' for n in range(7, 11)}                                 # 14 ngày gần nhất = 07–20/10
    assert con == moi_nhat | cuoi_ngay
    assert config.don_sao_luu(tmp_path) == 0                              # gọi lại không xóa thêm
    assert config.don_sao_luu(tmp_path, giu=2, ngay=0) == 32 and {p.name for p in tmp_path.glob('*.xlsx')} == {'so_20_12.xlsx', 'so_20_16.xlsx'}


def test_ten_thu_muc_ho_so_an_toan_windows():
    """Mã hồ sơ → tên thư mục: bỏ ký tự điều khiển, dấu chấm cuối (Windows tự bỏ → đường dẫn lệch); tên thiết bị Windows (COM1 có chữ số)
    không được nhận làm mã từ tên thư mục; mã thường vẫn như cũ."""
    assert ingest.ten_thu_muc_ho_so('AA 00132493') == 'AA 00132493'
    assert ingest.ten_thu_muc_ho_so(' CV  318011. ') == 'CV 318011' and ingest.ten_thu_muc_ho_so('N\x07 760153') == 'N 760153'
    assert ingest.ma_tu_thu_muc('CV 318011') == 'CV 318011'
    assert ingest.ma_tu_thu_muc('COM1') == '' and ingest.ma_tu_thu_muc('LPT2.pdf') == '' and ingest.ma_tu_thu_muc('Bích Động') == ''


def test_kho_tam_ghi_json_khong_de_lai_file_tam(tmp_path, monkeypatch):
    """Máy chủ tiếp nhận: ghi ho_so.json qua tên tạm; 5 lần os.replace đều PermissionError → ném lỗi nhưng file tạm đã xóa, file cũ còn."""
    from may_chu import kho_tam
    monkeypatch.setattr(kho_tam.time, 'sleep', lambda s: None)
    f = tmp_path / 'ho_so.json'
    f.write_text('{"cu": 1}', encoding='utf-8')

    def hong(a, b):
        raise PermissionError('đang mở')
    monkeypatch.setattr(kho_tam.os, 'replace', hong)
    with pytest.raises(PermissionError):
        kho_tam._ghi_json(f, {'moi': 2})
    assert f.read_text(encoding='utf-8') == '{"cu": 1}' and [p.name for p in tmp_path.iterdir()] == ['ho_so.json']


def test_so_thiet_bi_bo_ip_khong_con_lan_sai(tmp_path):
    """Bộ đếm sai PIN theo IP: IP không còn lần sai trong 10 phút bị bỏ khỏi dict (máy chủ chạy nhiều ngày với DHCP không lớn dần)."""
    from datetime import datetime, timedelta
    from may_chu import thiet_bi
    so = thiet_bi.SoThietBi(tmp_path / 'thiet_bi.json')
    luc = datetime(2026, 11, 11, 8, 0)
    so._sai = {'10.0.0.5': [luc - timedelta(minutes=30)], '10.0.0.6': [luc - timedelta(minutes=1)]}
    assert not so.bi_khoa('10.0.0.5', luc) and '10.0.0.5' not in so._sai and so._sai['10.0.0.6'] == [luc - timedelta(minutes=1)]


def test_doc_kho_doi_ten_json_hong_bao_422_khong_tra_rong(tmp_path):
    """Trang Đổi tên: bộ nhớ đọc mã hỏng (JSON cụt) → 422 nêu tên file; trước đó trả {} nên trang tưởng chưa đọc gì rồi đọc lại và ghi đè
    mất mã đã sửa tay. Chưa có file → {} như cũ."""
    from api.loi import LoiApi
    from api.routers import doi_ten_gcn as R
    f = tmp_path / '.doi_ten_nho.json'
    dt = SimpleNamespace(tep_kho_nho=lambda p: f)
    assert R.doc_kho(dt, tmp_path) == {}
    f.write_text('{"a": 1', encoding='utf-8')
    with pytest.raises(LoiApi) as e:
        R.doc_kho(dt, tmp_path)
    assert e.value.status == 422 and f.name in e.value.loi and 'hỏng' in e.value.loi
    f.write_text('{"a": 1}', encoding='utf-8')
    assert R.doc_kho(dt, tmp_path) == {'a': 1}
