"""Chó canh flake pg_locks (issue #1156, Kiểm tổng #714): pg_locks là của cả cụm
PostgreSQL — câu đếm/chờ advisory lock trong tests/ không lọc đúng CSDL của worker
(_gw*) thì khóa của worker song song lọt vào, test tưởng phía kia đã tới chỗ chờ khóa
rồi thả phía còn lại ra đua, kết quả đảo phía ngẫu nhiên. Mọi chuỗi SQL chứa pg_locks
phải lọc `current_database()` (đúng CSDL này) hoặc `pg_backend_pid()` (đúng phiên này).
"""

import ast
import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def _chuoi_sql(nut):
    """Ghép mọi mảnh chuỗi hằng trong một biểu thức (cộng chuỗi, f-string): câu SQL
    viết nhiều dòng/nối mảnh vẫn xét như một câu, không sót mảnh lọc ở dòng sau."""
    if isinstance(nut, ast.Constant) and isinstance(nut.value, str):
        return nut.value
    if isinstance(nut, ast.BinOp) and isinstance(nut.op, ast.Add):
        return _chuoi_sql(nut.left) + _chuoi_sql(nut.right)
    if isinstance(nut, ast.JoinedStr):
        return ''.join(_chuoi_sql(v) for v in nut.values)
    if isinstance(nut, ast.FormattedValue):
        return ''
    return ''


def test_moi_pg_locks_deu_loc_dung_csdl_hoac_phien():
    sai, dem = [], 0
    for tep in TESTS.rglob('*.py'):
        if tep == Path(__file__):
            continue
        cay = ast.parse(tep.read_text('utf-8'))
        # Chỉ xét biểu thức chuỗi ngoài cùng: mảnh con của câu nối chuỗi không tự đứng riêng.
        con = {id(c) for nut in ast.walk(cay) if isinstance(nut, (ast.BinOp, ast.JoinedStr))
               for c in ast.iter_child_nodes(nut)}
        for nut in ast.walk(cay):
            if id(nut) in con or not isinstance(nut, (ast.Constant, ast.BinOp, ast.JoinedStr)):
                continue
            sql = _chuoi_sql(nut)
            # Chỉ câu SQL thật (docstring nhắc pg_locks không phải câu truy vấn).
            if not re.search(r'\b(?:FROM|JOIN)\s+pg_locks\b', sql, re.I):
                continue
            dem += 1
            if 'current_database()' not in sql and 'pg_backend_pid()' not in sql:
                sai.append(f'{tep.relative_to(TESTS)}:{nut.lineno}: {sql.strip()[:120]}')
    assert dem > 0, 'không quét được câu pg_locks nào — test xanh rỗng, kiểm tra lại mẫu quét'
    assert not sai, ('pg_locks phải lọc current_database()/pg_backend_pid() — không lọc thì khóa '
                     'của worker _gw* khác lọt vào (flake Kiểm #714, #1156):\n' + '\n'.join(sai))
