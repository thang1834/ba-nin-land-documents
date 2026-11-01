"""Rà soát C1b — T10-104: tài liệu nói "Không xóa. File trong dau_vao/ không bị sửa", còn trang Bản đồ (chế độ máy) xóa vĩnh viễn file .dgn
trong dau_vao/ban_do/<bộ>/ (nút Xóa hẳn / Xóa hẳn bộ). Chốt 29/10/2026: hai nút đổi thành dời .dgn sang dau_vao/ban_do/_cu_<giờ>/,
tài liệu "không xóa" giữ nguyên. Chép từ test_rs_t10_huong_dan_ui.py (giữ ID), đổi phần mã theo phương án đã chốt; control là
tests/test_ui_pages.py::test_map_page_with_two_sets. Dữ liệu giả."""

import json
import sys
from pathlib import Path

import pytest

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import ban_do as BD, huong_dan  # noqa: E402


def _tra_loi(cau):
    return next(a for _, q, a in huong_dan.HOI_DAP if q == cau)


def _bo_co_dgn(cfg, ma='sau_quy_hoach'):
    tm = cfg.thu_muc_bo_ban_do(ma)
    tm['DGN'].mkdir(parents=True)
    tm['JSON'].mkdir(parents=True)
    (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
    (tm['JSON'] / '81.json').write_text(json.dumps({'to': 81, 'nguon': 'DC81.dgn', 'xuat_luc': '2099-01-01T00:00:00', 'thua': []}),
                                        encoding='utf-8')
    return tm


def test_t10_104_khong_xoa_trai_xoa_dgn_ban_do(dia_ban_tam):
    """T10-104: nút 'Xóa N file đã chọn' → 'Xóa hẳn' gọi BD.xoa_dgn → unlink file .dgn người dùng đặt trong dau_vao/, trái câu Hỏi đáp
    'Không xóa. File trong dau_vao/ không bị sửa'. ĐÚNG (chốt): file .dgn dời sang dau_vao/ban_do/_cu_<giờ>/<bộ>/, tờ đã đọc (JSON)
    bỏ khỏi bộ; câu Hỏi đáp giữ nguyên."""
    cfg = dia_ban_tam
    tm = _bo_co_dgn(cfg)
    assert BD.xoa_dgn('DC81.dgn', ma_bo='sau_quy_hoach') == ['81']
    assert not (tm['DGN'] / 'DC81.dgn').exists() and not (tm['JSON'] / '81.json').exists()
    cu = sorted(cfg.INPUT_BAN_DO.glob('_cu_*/sau_quy_hoach/DC81.dgn'))
    assert len(cu) == 1 and cu[0].read_bytes() == b'gia', 'file .dgn bị xóa vĩnh viễn, không có bản ở dau_vao/ban_do/_cu_<giờ>/'
    tl = _tra_loi('Chương trình có xóa hay ghi đè dữ liệu không?')
    assert tl.startswith('Không xóa. File trong `dau_vao/` không bị sửa (trừ *Tự xếp hồ sơ* và ghép ảnh'), tl[:90]


def test_t10_104_xoa_bo_doi_dgn_sang_cu(dia_ban_tam):
    """T10-104: 'Xóa hẳn bộ' gọi BD.xoa_bo → rmtree cả thư mục .dgn của bộ. ĐÚNG (chốt): thư mục .dgn của bộ dời nguyên sang
    dau_vao/ban_do/_cu_<giờ>/<bộ>/, tờ đã đọc bỏ, bộ biến mất khỏi danh sách."""
    cfg = dia_ban_tam
    BD.tao_bo('Sau quy hoạch')
    ma, _ = BD.tao_bo('Thử nghiệm')
    tm = cfg.thu_muc_bo_ban_do(ma)
    (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
    cfg_moi = BD.xoa_bo(ma)
    assert ma not in cfg_moi['bo'] and not tm['DGN'].exists() and not tm['JSON'].exists()
    cu = sorted(cfg.INPUT_BAN_DO.glob(f'_cu_*/{ma}/DC81.dgn'))
    assert len(cu) == 1 and cu[0].read_bytes() == b'gia', 'thư mục .dgn của bộ bị xóa vĩnh viễn'
    assert ma not in cfg.doc_bo_ban_do()['bo']                       # thư mục _cu_ không thành bộ mới khi quét


def test_t10_104_nut_tren_trang_khong_con_xoa_han(dia_ban_tam):
    """T10-104: nhãn nút và hộp xác nhận nói đúng việc dời sang _cu_ (không còn 'Xóa hẳn' / 'Không hoàn tác được')."""
    from test_ui_pages import _thua, _to_json
    tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['DGN'].mkdir(parents=True)
    tm['JSON'].mkdir(parents=True)
    (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0)])), encoding='utf-8')
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    nhan = [b.label for b in at.button if (b.key or '').startswith('btn_xoa')]
    assert nhan and not any('Xóa hẳn' in n for n in nhan), nhan
    chu = ' '.join(m.value for m in at.markdown)
    assert 'Không hoàn tác được' not in chu and '_cu_' in chu
