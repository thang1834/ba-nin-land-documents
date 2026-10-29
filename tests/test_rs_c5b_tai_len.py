"""Rà soát C5b — tải file từ trình duyệt lên kho (T9-204 bộ nhớ file tải lên, T7-105 tên chỉ khác hoa/thường). Drive + Sheets giả
(fixture kg của test_giao_dien_kho), không mạng."""

import gc
import inspect
import os
import glob
import re
import tracemalloc

import pytest

from conftest import ROOT
from test_giao_dien_kho import DB, kg  # noqa: F401 — fixture kg

from core import kho_ui  # noqa: E402  (test_giao_dien_kho đã thêm ui/ vào sys.path)

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
MB = 1024 * 1024


# ---------------------------------------------------------------- T9-204: file tải lên nằm trong RAM tới khi đóng tab
@pytest.fixture
def mgr_chung(monkeypatch):
    """Một MemoryUploadedFileManager cho mọi lượt chạy — như máy chủ Streamlit thật (một trình quản lý cả tiến trình, chỉ bỏ file khi
    trình duyệt gửi DELETE lúc bấm ✕ hoặc khi phiên đóng). AppTest mặc định tạo trình quản lý mới mỗi lượt nên không thấy file cũ còn
    nằm lại."""
    from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
    from streamlit.testing.v1 import local_script_runner as L
    m = MemoryUploadedFileManager('/mock/upload')
    monkeypatch.setattr(L, 'MemoryUploadedFileManager', lambda *a, **kw: m)
    return m


def _con_giu(m):
    return sum(len(f.data) for ds in m.file_storage.values() for f in ds.values())


def test_t9_204_tai_len_kho_xong_file_van_nam_trong_ram_tien_trinh(kg, mgr_chung):
    """T9-204 (tái lập phía máy chủ, tracemalloc). Trang Chạy bước Excel chế độ kho: chọn file 20 MB → '⬆ Tải lên kho'. _tai_len đổi
    key khung tải lên (tai_len_n + 1); bundle FileUploader của trình duyệt chỉ gọi DELETE khi bấm ✕ (không khi khung bị gỡ — xem
    test_control_t9_204_trinh_duyet_chi_xoa_file_khi_bam_x), nên bytes ở lại MemoryUploadedFileManager tới khi đóng tab. Người vận hành
    để tab mở cả ngày, tải 3–4 ZIP vài trăm MB → tiến trình Streamlit giữ vài GB. MONG ĐỢI: đẩy xong là bỏ file khỏi trình quản lý
    (như streamlit/elements/widgets/chat.py), RAM giữ lại không còn cỡ file."""
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    tracemalloc.start()
    try:
        truoc = tracemalloc.get_traced_memory()[0]
        at.get('file_uploader')[0].set_value(('TDP Bích Động.xlsx', bytes(20 * MB), 'application/octet-stream')).run()
        at.button(key='excel_tai_len_nut').click().run()
        assert not at.exception, at.exception
        assert any('TDP Bích Động.xlsx' in s.value and 'dau_vao/excel' in s.value for s in at.success), [s.value for s in at.success]
        at.run()                                                # lượt vẽ sau: khung tải lên mới (key khác), file cũ không còn ai dùng
        at.run()                                                # (Streamlit bỏ trạng thái của khung cũ sau một lượt không vẽ nó)
        gc.collect()
        giu = tracemalloc.get_traced_memory()[0] - truoc
    finally:
        tracemalloc.stop()
    print(f'\nsau khi tải lên xong: trình quản lý còn {_con_giu(mgr_chung) / MB:.1f} MB, tracemalloc giữ thêm {giu / MB:.1f} MB')
    assert _con_giu(mgr_chung) == 0, f'đẩy lên kho xong mà file vẫn nằm trong RAM tiến trình ({_con_giu(mgr_chung) / MB:.1f} MB)'
    # AppTest tự giữ một bản (khung tải lên giả của bộ test, ~20 MB); trước khi sửa trình quản lý của Streamlit giữ thêm một bản (~40 MB)
    assert giu < 30 * MB, f'RAM giữ thêm {giu / MB:.1f} MB sau khi tải lên xong'


def test_rv5_o_tai_dgn_ban_do_tai_len_kho_xong_bo_file_khoi_ram(kg, mgr_chung, monkeypatch):
    """RV-5 (rà soát bản sửa T9-204): ô tải .dgn trang Bản đồ (key cố định up_dgn, on_change=_bat_dau_doc) chưa gọi
    kho_ui.bo_file_tai_len — tải lên kho và bắt đầu đọc xong, bytes .dgn vẫn nằm trong MemoryUploadedFileManager tới khi đóng tab.
    MONG ĐỢI: tải lên kho xong là bỏ file khỏi trình quản lý; .dgn đã lên kho, lệnh đọc chạy qua bộ chạy kho."""
    import json
    from core import runner as R
    from test_giao_dien_kho import BO_FILE, _RunnerGia
    kg.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
    r = _RunnerGia()
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    kho_ui.lam_moi()
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    nd = bytes(5 * MB)
    next(f for f in at.get('file_uploader') if f.key == 'up_dgn').set_value(('DC81.dgn', nd, 'application/octet-stream')).run()
    assert not at.exception, at.exception
    print(f'\nsau khi tải .dgn lên kho: trình quản lý còn {_con_giu(mgr_chung) / MB:.1f} MB | lệnh: {r.goi}')
    assert kg.k.doc_bytes(f'{DB}/dau_vao/ban_do/sqh/DC81.dgn') == nd
    assert r.goi and r.goi[0][1] == 'chay_tren_kho.py' and 'kho:dau_vao/ban_do/sqh/DC81.dgn' in r.goi[0][2], r.goi
    assert _con_giu(mgr_chung) == 0, f'tải .dgn lên kho xong mà file vẫn nằm trong RAM tiến trình ({_con_giu(mgr_chung) / MB:.1f} MB)'


def test_control_t9_204_trinh_duyet_chi_xoa_file_khi_bam_x():
    """CONTROL (đọc mã Streamlit đang cài): MemoryUploadedFileManager chỉ bỏ file ở remove_file / remove_session_files; bundle
    FileUploader có đúng một lời gọi deleteFile (nút ✕ của người dùng) — không có đường dọn khi khung tải lên bị gỡ."""
    import streamlit
    from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager as M
    src = inspect.getsource(M)
    bo_file = sorted(re.findall(r'def (\w+)\(self[^)]*\)[^:]*:\s*(?:"""[\s\S]*?"""\s*)?(?:#[^\n]*\n\s*)*with self\._lock:[\s\S]*?\.pop\(', src))
    js = glob.glob(os.path.join(os.path.dirname(streamlit.__file__), 'static', 'static', 'js', 'FileUploader.*.js'))
    n_delete = sum(open(p, encoding='utf-8', errors='replace').read().count('deleteFile') for p in js)
    assert set(bo_file) <= {'remove_file', 'remove_session_files'} and js and n_delete == 1, (bo_file, js, n_delete)


def test_control_t9_tai_len_khong_sao_them_ban_trong_ram_va_don_tam(tmp_path, monkeypatch):
    """CONTROL (hunter T9b): phần mã của app khi tải lên: UploadedFile.getvalue() không sao chép, kho_ui._day ghi ra
    TemporaryDirectory gtdd_tai_len_* rồi dọn; Drive tải lên nối tiếp từng khối 8 MB → app không thêm bản thứ hai của file."""
    import tempfile
    from types import SimpleNamespace
    from streamlit.runtime.uploaded_file_manager import UploadedFile, UploadedFileRec
    tam = tmp_path / 'temp'
    tam.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(tam))
    nd = bytes(50 * MB)
    f = UploadedFile(UploadedFileRec(file_id='1', name='bo.zip', type='application/zip', data=nd),
                     SimpleNamespace(upload_url='', delete_url='', file_id='1'))
    da_gui = []

    class K:
        def tai_len(self, nguon, p, neu_phien_ban=None):
            with open(nguon, 'rb') as g:
                for khoi in iter(lambda: g.read(8 * MB), b''):
                    da_gui.append(len(khoi))
    tracemalloc.start()
    try:
        tep = [(f.name, f.getvalue()) for f in [f]]
        assert tep[0][1] is nd
        assert kho_ui._day(K(), 'bo.zip', tep[0][1], 't/p/dau_vao/ho_so_quet/bo.zip') == ''
        dinh = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert sum(da_gui) == len(nd)
    assert dinh < 20 * MB, f'đỉnh {dinh / MB:.1f} MB'
    assert list(tam.iterdir()) == []


# ---------------------------------------------------------------- T7-105: tên chỉ khác hoa/thường
def test_t7_105_tai_ho_so_ten_khac_hoa_thuong_thanh_hai_file_keo_ve_de_nhau(kg):
    """tai_len_ho_so hứa 'tên đã có trên kho thì không đè' và dinh_danh.khoa_so_sanh ghi 'hai đường dẫn cùng khóa (casefold) không
    được cùng tồn tại trong kho' — nhưng trước khi sửa không ai dùng khoa_so_sanh: tải 'HS1-GCN.pdf' rồi 'hs1-GCN.pdf' (quét lại, gõ
    tên thường) được nhận cả hai (thư mục HS1/ và hs1/ trên Drive). Bộ chạy kéo bộ về vùng tạm Windows (không phân biệt hoa/thường) →
    hai file đè lên nhau, Bước 4 chỉ còn một bản, không cảnh báo."""
    from kho import dinh_danh as dd, dong_bo, ke_hoach, vung_tam
    kq1 = kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF ban quet 1')])
    kq2 = kho_ui.tai_len_ho_so('bo1', [('hs1-GCN.pdf', b'%PDF ban quet 2')])
    tren_kho = [x.duong_dan for x in kg.k.liet_ke(f'{DB}/dau_vao/ho_so_quet/bo1', de_quy=True)
                if x.kieu != dd.THU_MUC and x.duong_dan.lower().endswith('.pdf')]
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    dong_bo.keo(kg.k, vt, [f'{DB}/dau_vao/ho_so_quet/bo1'])
    tren_may = sorted(str(f.relative_to(vt.cuc_bo(f'{DB}/dau_vao/ho_so_quet/bo1'))) for f in
                      vt.cuc_bo(f'{DB}/dau_vao/ho_so_quet/bo1').rglob('*.pdf'))
    noi_dung = sorted(f.read_bytes() for f in vt.cuc_bo(f'{DB}/dau_vao/ho_so_quet/bo1').rglob('*.pdf'))
    assert kq2[0][2] != '' or len(tren_may) == len(tren_kho), (
        f'lần 1: {kq1}; lần 2: {kq2} (không báo trùng); trên kho {len(tren_kho)} PDF {tren_kho}; kéo về vùng tạm còn '
        f'{len(tren_may)}: {tren_may} nội dung {noi_dung}')
    assert kq2[0][1] is None and 'chỉ khác hoa/thường' in kq2[0][2] and 'HS1-GCN.pdf' in kq2[0][2], kq2
    assert tren_kho == [f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf'] and noi_dung == [b'%PDF ban quet 1']


def test_t7_105_ho_so_moi_vao_thu_muc_ho_so_da_co_va_cung_lan_tai(kg):
    """T7-105: file khác của cùng hồ sơ gõ mã thường ('hs1-GT.pdf' khi đã có HS1/) vào đúng thư mục HS1/ đã có, không sinh hs1/; hai
    file chỉ khác hoa/thường trong CÙNG một lần tải thì file sau bị từ chối; Excel / .dgn cùng quy tắc."""
    from kho import dinh_danh as dd
    kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF 1')])
    kq = kho_ui.tai_len_ho_so('BO1', [('hs1-GT.pdf', b'%PDF 2'), ('HS2-GCN.pdf', b'%PDF 3'), ('hs2-gcn.pdf', b'%PDF 4')])
    assert [(t, p) for t, p, _ in kq] == [('hs1-GT.pdf', f'{DB}/dau_vao/ho_so_quet/bo1/HS1/hs1-GT.pdf'),
                                          ('HS2-GCN.pdf', f'{DB}/dau_vao/ho_so_quet/bo1/HS2/HS2-GCN.pdf'), ('hs2-gcn.pdf', None)], kq
    assert 'chỉ khác hoa/thường' in kq[2][2]
    tren_kho = sorted(x.duong_dan for x in kg.k.liet_ke(f'{DB}/dau_vao/ho_so_quet', de_quy=True) if x.kieu != dd.THU_MUC)
    assert tren_kho == sorted([f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf', f'{DB}/dau_vao/ho_so_quet/bo1/HS1/hs1-GT.pdf',
                               f'{DB}/dau_vao/ho_so_quet/bo1/HS2/HS2-GCN.pdf'])
    assert kho_ui.tai_len_excel([('TDP A.xlsx', b'x')])[0][2] == ''
    assert 'chỉ khác hoa/thường' in kho_ui.tai_len_excel([('tdp a.xlsx', b'y')])[0][2]
    assert kho_ui.tai_len_dgn('sau_quy_hoach', [('DC81.dgn', b'd')])[0][2] == ''
    assert kho_ui.tai_len_dgn('sau_quy_hoach', [('DC81.dgn', b'd2')])[0][2] == ''          # cùng tên đúng chữ: thay file cũ như trước
    assert 'chỉ khác hoa/thường' in kho_ui.tai_len_dgn('sau_quy_hoach', [('dc81.dgn', b'd3')])[0][2]


def test_t7_105_keo_ve_hai_duong_dan_chi_khac_hoa_thuong_bao_loi(kg):
    """T7-105 (dữ liệu đã lỡ có trên kho từ trước bản sửa, hoặc tải tay trên web): dong_bo.keo gặp hai đường dẫn chỉ khác hoa/thường
    → KhoLoi nêu cả hai, không âm thầm đè trên vùng tạm Windows."""
    from kho import dong_bo, ke_hoach, vung_tam
    from kho.loi import KhoLoi
    kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf', b'%PDF 1')
    kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo1/hs1/hs1-GCN.pdf', b'%PDF 2')
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    with pytest.raises(KhoLoi, match='chỉ khác hoa/thường'):
        dong_bo.keo(kg.k, vt, [f'{DB}/dau_vao/ho_so_quet/bo1'])
