"""dong_goi/dong_goi.py: phần biến đổi mã (trang → hàm ve(), vỏ script, kiểm vỏ). Không chạy Nuitka."""
import ast
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'dong_goi'))
import dong_goi as dg  # noqa: E402


def test_chon_file():
    ds = ['scripts/config.py', 'scripts/kho/kho.py', 'scripts/kho_thu_song.py', 'ui/app.py', 'tests/test_x.py', 'docs/a.md',
          'README.md', 'data/README.md', 'data/templates/word/Mẫu đất ở.docx', '.streamlit/config.toml', 'chay_giao_dien.bat',
          'HUONG_DAN_SU_DUNG.md', 'dong_goi/dong_goi.py', 'requirements.txt']
    assert dg.chon_file(ds) == ['.streamlit/config.toml', 'HUONG_DAN_SU_DUNG.md', 'chay_giao_dien.bat',
                                'data/templates/word/Mẫu đất ở.docx', 'scripts/config.py', 'scripts/kho/kho.py', 'ui/app.py']


def _chay_ve(ma):
    ns = {}
    exec(compile(ma, 'sinh', 'exec'), ns)
    ns['ve']()
    return ns


def test_trang_thanh_ham_tuong_duong_chay_ca_file():
    src = ('"""Trang thử."""\nimport math\nx = 1\n\n\ndef f():\n    return x + math.floor(1.5)\n\n\nfor i in range(3):\n'
           '    x += i\ny = f()\nwith open(__import__("os").devnull) as fh:\n    z = [k * 2 for k in range(2)]\n')
    goc = {}
    exec(src, goc)
    ns = _chay_ve(dg.trang_thanh_ham(src, 'ui/views/9_thu.py'))
    assert {k: ns[k] for k in ('x', 'y', 'z', 'i')} == {k: goc[k] for k in ('x', 'y', 'z', 'i')} == {'x': 4, 'y': 5, 'z': [0, 2], 'i': 2}
    assert ns['f']() == 5 and 'fh' in ns                               # hàm và tên gán trong with là biến toàn cục module
    ns['ve']()
    assert ns['x'] == 4                                               # chạy lại (lượt Streamlit sau) ra đúng như lần đầu


def test_trang_thanh_ham_giu_chuoi_nhieu_dong():
    src = "import streamlit as st\nst.markdown('''Dòng 1\n    - mục thụt lề\n''')\n"
    ma = dg.trang_thanh_ham(src, 'ui/views/9_thu.py')
    chuoi = [n.value for n in ast.walk(ast.parse(ma)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert 'Dòng 1\n    - mục thụt lề\n' in chuoi                         # không thụt lề lại nội dung chuỗi (markdown)


@pytest.mark.parametrize('src', [
    'x = 1\ndef f():\n    global x\n    x = 2\n',
    'from pathlib import Path\nP = Path(__file__)\n',
    'from __future__ import annotations\n',
    'from os import *\n',
    'x = 1\nx\n',                                                        # Streamlit magic in x ở trang nguồn
    'def f():\n    a = 1\n    a\n',
    "if True:\n    'chú thích bằng chuỗi'\n",
])
def test_trang_thanh_ham_tu_choi(src):
    with pytest.raises(dg.LoiDongGoi):
        dg.trang_thanh_ham(src, 'ui/views/9_thu.py')


def test_trang_thanh_ham_cho_phep_docstring_va_loi_goi():
    src = '"""Doc."""\nimport os\n\n\ndef f():\n    """Doc hàm."""\n    ...\n\n\nos.getcwd()\nclass A:\n    """Doc lớp."""\n'
    assert 'def ve():' in dg.trang_thanh_ham(src, 'ui/views/9_thu.py')


def test_trang_va_script_that_bien_doi_duoc():
    """Quy ước để đóng gói được (docs/bao-tri.md): mọi trang thật biến thành ve() và biên dịch được; mọi script có khối
    __main__ chỉ gọi main()."""
    for trang in [ROOT / 'ui' / 'app.py'] + sorted((ROOT / 'ui' / 'views').glob('*.py')):
        compile(dg.trang_thanh_ham(trang.read_text(encoding='utf-8'), trang.name), trang.name, 'exec')
    co_main = [f.name for f in sorted((ROOT / 'scripts').glob('*.py'))
               if dg.khoi_main(f.read_text(encoding='utf-8'), f.name)]
    assert '4_ocr_processor.py' in co_main and 'config.py' not in co_main


def test_khoi_main():
    assert dg.khoi_main("def main():\n    pass\n\n\nif __name__ == '__main__':\n    main()\n", 'a.py') == 'main()'
    assert dg.khoi_main("import sys\nif __name__ == '__main__':\n    sys.exit(main())\n", 'a.py') == 'sys.exit(main())'
    assert dg.khoi_main('X = 1\n', 'a.py') is None
    with pytest.raises(dg.LoiDongGoi):
        dg.khoi_main("if __name__ == '__main__':\n    main(1)\n", 'a.py')


def test_vo_script_chay_va_import(tmp_path):
    """Vỏ của script tên bắt đầu bằng số: chạy bằng đường dẫn thì gọi main() của _m_<tên>; import theo tên thì trả về
    chính module _m_<tên> (ở đây là .py thay cho .pyd đã biên dịch)."""
    (tmp_path / '_m_9_thu.py').write_text('X = 7\n\n\ndef main():\n    print("chay main")\n    return 3\n', encoding='utf-8')
    (tmp_path / '9_thu.py').write_text(dg.vo_script('9_thu', 'sys.exit(main())'), encoding='utf-8')
    r = subprocess.run([sys.executable, str(tmp_path / '9_thu.py')], capture_output=True, text=True)
    assert r.returncode == 3 and 'chay main' in r.stdout
    sys.path.insert(0, str(tmp_path))
    try:
        m = importlib.import_module('9_thu')
        assert m.__name__ == '_m_9_thu' and m.X == 7
    finally:
        sys.path.remove(str(tmp_path))
        sys.modules.pop('9_thu', None)
        sys.modules.pop('_m_9_thu', None)
    assert dg.ten_bien_dich('bao_cao_ngay') == 'bao_cao_ngay' and dg.ten_bien_dich('4_ocr_processor') == '_m_4_ocr_processor'
    assert "_m.main()\n" in dg.vo_script('xuat_ban_do', 'main()')


def test_kiem_vo(tmp_path):
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts' / 'a.py').write_text(dg.vo_script('a', 'main()'), encoding='utf-8')
    (tmp_path / 'trang.py').write_text(dg.vo_trang('1_x'), encoding='utf-8')
    (tmp_path / 'python' / 'Lib').mkdir(parents=True)
    (tmp_path / 'python' / 'Lib' / 'os.py').write_text('def f():\n    pass\n', encoding='utf-8')     # thư viện của Python: bỏ qua
    assert dg.kiem_vo(tmp_path) == []
    (tmp_path / 'scripts' / 'b.py').write_text('def lo():\n    return 1\n', encoding='utf-8')
    (tmp_path / 'c.py').write_text('x = 1\n' * 20, encoding='utf-8')
    assert dg.kiem_vo(tmp_path) == ['c.py', 'scripts/b.py']
