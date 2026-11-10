"""Trang Đổi tên theo mã GCN (ui/views/11_doi_ten_gcn.py — thí điểm 10/11/2026) bằng AppTest: thư mục PDF giả, doc_ma_pdf giả (không
chạy RapidOCR), máy không gọi được model OCR. Module lấy bằng importlib trong fixture (core.nap_lai có thể đã gỡ bản import đầu file)."""

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas  # noqa: F401  # nạp trước: lần import pandas đầu của tiến trình có thể quá time-out của AppTest
import pytest

from conftest import pdf_gia

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
from streamlit.proto.WidgetStates_pb2 import WidgetStates  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
TRANG = ROOT / 'ui' / 'views' / '11_doi_ten_gcn.py'
MA = {'1.pdf': ('CI 116230', False, ''), '2.pdf': ('CI 116229', False, ''), '3.pdf': ('CI 116228', False, ''),
      '4.pdf': ('CL 116198', False, ''), '5.pdf': (None, True, 'khong_doc_duoc')}


@pytest.fixture
def m(dia_ban_tam, tmp_path, monkeypatch):
    DT = importlib.import_module('doi_ten_gcn')
    commands = importlib.import_module('core.commands')
    from ocr import toa_do
    tm = tmp_path / 'quet'
    for ten in MA:
        pdf_gia(tm / ten)
    da_doc = []
    def doc(p, luong=None):
        da_doc.append(p.name)
        ma, kiem, ly_do = MA[p.name]
        return {'ma': ma, 'can_kiem': kiem, 'ly_do': ly_do, 'ung_vien': [ma] if ma else [], 'trang': 1, 'khung': [0.5, 0.8, 0.7, 0.84] if ma else None,
                'phieu': {ma: {'phieu': 4, 'diem': 0.99, 'sach': True}} if ma else {}, 'anh': b'jpeg'}
    monkeypatch.setattr(DT, 'doc_ma_pdf', doc)
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (False, 'chưa có khóa'))
    paths = importlib.import_module('core.paths')
    monkeypatch.setattr(paths, 'chon_thu_muc', lambda *a, **k: pytest.fail('test không được mở hộp chọn thư mục thật'))
    import streamlit.env_util
    monkeypatch.setattr(streamlit.env_util, 'is_repl', lambda: False)        # như test_tiep_nhan_ui: tránh inspect.stack() chậm
    return SimpleNamespace(DT=DT, tm=tm, da_doc=da_doc, paths=paths, commands=commands)


def _run(at=None):
    at = at or AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _sua_o(at, edited_rows):
    """Giả lập sửa ô trên data_editor như trình duyệt (edited_rows: {vị trí dòng: {cột: giá trị}})."""
    ws = WidgetStates()
    w = ws.widgets.add()
    w.id = at.dataframe[0].proto.id
    w.string_value = json.dumps({'edited_rows': edited_rows, 'added_rows': [], 'deleted_rows': []})
    at._run(ws)
    assert not at.exception, at.exception
    return at


def test_trang_chua_co_thu_muc_va_thu_muc_sai(m):
    at = _run()
    assert at.text_input(key='dt_thu_muc').value == '' and [b.key for b in at.button] == ['dt_chon'] and not at.dataframe
    at.text_input(key='dt_thu_muc').set_value(str(m.tm / 'khong_co'))
    _run(at)
    assert [w.value for w in at.warning] == ['Không thấy thư mục này trên máy — kiểm tra lại đường dẫn.'] and not at.dataframe
    (m.tm / 'rong').mkdir()
    at.text_input(key='dt_thu_muc').set_value(f'"{m.tm / "rong"}"')         # dán đường dẫn kèm nháy kép (Copy as path) vẫn nhận
    _run(at)
    assert any('chưa có file PDF nào' in i.value for i in at.info)


def test_nut_chon_thu_muc_dien_vao_o_va_model_ocr_tat_san(m, monkeypatch):
    """Nút Chọn thư mục (người dùng 10/11/2026: không copy đường dẫn thủ công) mở hộp chọn thư mục của máy rồi điền vào ô; bấm Hủy giữ
    nguyên; máy không mở được hộp thoại → nhắc dán đường dẫn. Công tắc đối chiếu model OCR tắt sẵn dù máy gọi được model (RapidOCR là
    máy đọc chính)."""
    monkeypatch.setattr(m.commands, 'ket_noi_ocr', lambda: (True, 'combo'))
    goi = []
    monkeypatch.setattr(m.paths, 'chon_thu_muc', lambda tieu_de, bat_dau='': (goi.append((tieu_de, bat_dau)), str(m.tm))[1])
    at = _run()
    nut = at.button(key='dt_chon')
    assert nut.label == 'Chọn thư mục' and nut.proto.type == 'primary'       # ô còn trống: nút là việc chính của trang
    nut.click()
    _run(at)
    assert goi == [('Chọn thư mục chứa PDF hồ sơ quét', '')] and at.text_input(key='dt_thu_muc').value == str(m.tm)
    assert at.button(key='dt_doc').label == 'Đọc mã 5 file' and at.button(key='dt_chon').proto.type == 'secondary'
    tg = at.toggle(key='dt_llm')
    assert not tg.disabled and not tg.value                                  # bật được nhưng tắt sẵn
    monkeypatch.setattr(m.paths, 'chon_thu_muc', lambda tieu_de, bat_dau='': (goi.append((tieu_de, bat_dau)), '')[1])
    at.button(key='dt_chon').click()
    _run(at)
    assert goi[-1][1] == str(m.tm) and at.text_input(key='dt_thu_muc').value == str(m.tm) and not at.warning      # Hủy: giữ thư mục cũ
    monkeypatch.setattr(m.paths, 'chon_thu_muc', lambda tieu_de, bat_dau='': None)
    at.button(key='dt_chon').click()
    _run(at)
    assert [w.value for w in at.warning] == ['Máy này không mở được hộp chọn thư mục — dán đường dẫn thư mục vào ô Thư mục chứa PDF.']


def test_chon_thu_muc_chay_tien_trinh_con_utf8(monkeypatch):
    """paths.chon_thu_muc: hộp thoại ở tiến trình con Python (-X utf8), kết quả UTF-8 → đường dẫn tiếng Việt nguyên vẹn; Hủy → '';
    tiến trình con lỗi / không chạy được → None."""
    import os
    import subprocess
    paths = importlib.import_module('core.paths')
    goi = []
    def chay(argv, **kw):
        goi.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, stdout='D:/Hồ sơ quét/Cẩm Lý — đợt 1'.encode('utf-8'), stderr=b'')
    monkeypatch.setattr(paths.subprocess, 'run', chay)
    assert paths.chon_thu_muc('Chọn thư mục', r'D:\Hồ sơ quét') == os.path.normpath('D:/Hồ sơ quét/Cẩm Lý — đợt 1')
    argv, kw = goi[0]
    assert argv[:4] == [paths.PYTHON, '-X', 'utf8', '-c'] and argv[5:] == ['Chọn thư mục', r'D:\Hồ sơ quét'] and kw['capture_output']
    assert 'askdirectory' in argv[4] and '-topmost' in argv[4] and 'encode("utf-8")' in argv[4]
    compile(argv[4], 'hop_chon', 'exec')                                     # mã của tiến trình con đúng cú pháp
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout=b'', stderr=b''))
    assert paths.chon_thu_muc('Chọn thư mục') == ''
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: subprocess.CompletedProcess(argv, 1, stdout=b'', stderr=b'No module named tkinter'))
    assert paths.chon_thu_muc('Chọn thư mục') is None
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: (_ for _ in ()).throw(OSError('không chạy được')))
    assert paths.chon_thu_muc('Chọn thư mục') is None


def test_doc_ma_sua_ma_doi_ten_va_nhat_ky(m):
    at = _run()
    at.text_input(key='dt_thu_muc').set_value(str(m.tm))
    _run(at)
    assert at.button(key='dt_doc').label == 'Đọc mã 5 file' and not at.dataframe
    tg = at.toggle(key='dt_llm')
    assert tg.disabled and not tg.value                                      # máy không gọi được model OCR: không đối chiếu
    at.button(key='dt_doc').click()
    _run(at)
    assert m.da_doc == list(MA) and m.DT.thu_muc_gan_nhat() == str(m.tm)
    bang = at.dataframe[0].value
    # dòng cần xem xếp trên: không ra mã, "CL" lẻ giữa các "CI"; dòng chắc tick sẵn
    assert list(bang['Tên hiện tại']) == ['4.pdf', '5.pdf', '1.pdf', '2.pdf', '3.pdf']
    assert list(bang['Tình trạng']) == ['Cần kiểm', 'Chưa có mã', 'Chắc', 'Chắc', 'Chắc'] and list(bang['Đổi']) == [False, False, True, True, True]
    assert bang['Ghi chú'][0] == m.DT.TEN_LY_DO['tien_to_le'] and bang['Ảnh mã'][0].startswith('data:image/jpeg;base64,')
    assert at.button(key='dt_doi').label == 'Đổi tên 3 file'
    assert any(x.value.startswith('Sẽ đổi tên **3** file · 1 dòng Cần kiểm chưa tick · 1 chưa có mã') for x in at.markdown)
    # sửa "CL" thành "CI" (= đồng ý đổi), bỏ tick 3.pdf, gõ mã sai dạng cho 5.pdf
    _sua_o(at, {'0': {'Mã GCN': 'ci 116198'}, '4': {'Đổi': False}, '1': {'Mã GCN': 'CI 1162'}})
    assert at.button(key='dt_doi').label == 'Đổi tên 3 file'
    assert any(c.value.startswith('5.pdf: Mã gồm 1–2 chữ cái') for c in at.caption)
    at.button(key='dt_doi').click()
    _run(at)
    assert sorted(p.name for p in m.tm.iterdir() if p.is_file()) == ['3.pdf', '5.pdf', 'CI116198-GCN.pdf', 'CI116229-GCN.pdf', 'CI116230-GCN.pdf',
                                                                     m.DT.TEN_NHAT_KY]
    assert [s.value for s in at.success] == ['Đã đổi tên 3 file — xem Nhật ký đổi tên bên dưới.'] and not at.error
    nk = m.DT.doc_nhat_ky(m.tm)
    assert {(r['Tên cũ'], r['Tên mới'], r['Nguồn mã']) for r in nk} == {('4.pdf', 'CI116198-GCN.pdf', 'Sửa tay'), ('1.pdf', 'CI116230-GCN.pdf', 'Máy đọc'),
                                                                       ('2.pdf', 'CI116229-GCN.pdf', 'Máy đọc')}
    assert any(e.label.startswith('Nhật ký đổi tên (3 dòng') for e in at.expander)
    # bảng mới sau khi đổi: file đã đổi thành Đã đúng tên (không đọc lại), ô đã sửa của lần trước không còn
    bang = at.dataframe[0].value
    assert dict(zip(bang['Tên hiện tại'], bang['Tình trạng'])) == {'5.pdf': 'Chưa có mã', '3.pdf': 'Chắc', 'CI116198-GCN.pdf': 'Đã đúng tên',
                                                                  'CI116229-GCN.pdf': 'Đã đúng tên', 'CI116230-GCN.pdf': 'Đã đúng tên'}
    assert m.da_doc == list(MA) and at.button(key='dt_doi').label == 'Đổi tên 1 file' and not [b for b in at.button if b.key == 'dt_doc']


def test_nhat_ky_dang_mo_bao_ro_va_khong_doi(m, monkeypatch):
    at = _run()
    at.text_input(key='dt_thu_muc').set_value(str(m.tm))
    _run(at)
    at.button(key='dt_doc').click()
    _run(at)
    monkeypatch.setattr(m.DT, 'doi_ten', lambda tm, kh: (_ for _ in ()).throw(PermissionError(13, 'Permission denied')))
    at.button(key='dt_doi').click()
    _run(at)
    assert [e.value for e in at.error] == [f'{m.DT.TEN_NHAT_KY} đang mở trong Excel — đóng file đó rồi bấm lại. Chưa file nào bị đổi tên.']
    assert (m.tm / '1.pdf').is_file()
