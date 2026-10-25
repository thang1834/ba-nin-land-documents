"""core/nap_lai: file module cục bộ đổi → gỡ khỏi sys.modules để import lại bản mới; module trong BO_QUA giữ nguyên."""
import importlib
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ui'))
from core import nap_lai  # noqa: E402


@pytest.fixture
def thu_muc_goi(tmp_path, monkeypatch):
    g = tmp_path / 'goi_tam'
    g.mkdir()
    (g / '__init__.py').write_text('', encoding='utf-8')
    (g / 'mod.py').write_text('X = 1\n', encoding='utf-8')
    (g / 'giu.py').write_text('Y = 1\n', encoding='utf-8')
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(nap_lai, '_mtime', {})
    monkeypatch.setattr(nap_lai, 'BO_QUA', {'goi_tam.giu'})
    yield g
    for k in [k for k in sys.modules if k.startswith('goi_tam')]:
        sys.modules.pop(k, None)


def _sua(f, noi_dung):
    f.write_text(noi_dung, encoding='utf-8')
    t = time.time() + 2                        # đẩy mtime để chắc khác lần trước (FAT/NTFS làm tròn)
    os.utime(f, (t, t))


def test_nap_lai_khi_file_doi(thu_muc_goi):
    import goi_tam.mod, goi_tam.giu  # noqa: E401
    assert goi_tam.mod.X == 1
    goc = [thu_muc_goi.parent]
    assert nap_lai.kiem_tra(goc) == []                                   # lần đầu: chỉ chụp
    assert nap_lai.kiem_tra(goc) == []                                   # chưa đổi gì
    _sua(thu_muc_goi / 'mod.py', 'X = 2\n')
    doi = nap_lai.kiem_tra(goc)
    assert doi and doi[0].endswith('mod.py')
    assert 'goi_tam.mod' not in sys.modules and 'goi_tam' not in sys.modules   # gỡ cả gói cha
    assert 'goi_tam.giu' in sys.modules                                  # BO_QUA giữ nguyên
    importlib.invalidate_caches()
    import goi_tam.mod as m2
    assert m2.X == 2
    assert nap_lai.kiem_tra(goc) == []                                   # ảnh chụp đã cập nhật
    # module import SAU kiem_tra (như trang import trong lượt chạy) → chup() cuối lượt ghi nhận; sửa rồi kiem_tra vẫn thấy
    (thu_muc_goi / 'moi.py').write_text('Z = 1\n', encoding='utf-8')
    importlib.invalidate_caches()
    import goi_tam.moi  # noqa: F401
    nap_lai.chup(goc)
    _sua(thu_muc_goi / 'moi.py', 'Z = 2\n')
    assert any(f.endswith('moi.py') for f in nap_lai.kiem_tra(goc)) and 'goi_tam.moi' not in sys.modules
    # file lưu TRONG lượt chạy (giữa kiem_tra và chup): chup chỉ thêm, không ghi đè → lượt sau vẫn thấy đổi
    importlib.invalidate_caches()
    import goi_tam.mod  # noqa: F401
    assert nap_lai.kiem_tra(goc) == []
    _sua(thu_muc_goi / 'mod.py', 'X = 3\n')
    nap_lai.chup(goc)
    assert any(f.endswith('mod.py') for f in nap_lai.kiem_tra(goc))


def test_nap_lai_theo_doi_file_trang(thu_muc_goi, tmp_path):
    """app.py / views/*.py không là module: đổi mtime vẫn được báo (để xóa cache bytecode trang của Streamlit)."""
    goc = [tmp_path]
    (tmp_path / 'views').mkdir()
    (tmp_path / 'app.py').write_text('# app\n', encoding='utf-8')
    (tmp_path / 'views' / 'trang.py').write_text('# trang\n', encoding='utf-8')
    assert nap_lai.kiem_tra(goc) == []
    _sua(tmp_path / 'views' / 'trang.py', '# trang 2\n')
    assert any(f.endswith('trang.py') for f in nap_lai.kiem_tra(goc))
