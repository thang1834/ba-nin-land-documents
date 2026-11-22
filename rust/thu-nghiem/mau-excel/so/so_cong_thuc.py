"""
So bộ dời công thức của Rust với openpyxl Translator trên 3.000 công thức ngẫu nhiên + công thức dòng 5 của mẫu.

  python -X utf8 so_cong_thuc.py <mau-excel.exe> <mẫu.xlsx> <thư mục tạm>
"""

import json
import random
import subprocess
import sys

import openpyxl
from openpyxl.formula.translate import Translator

exe, mau, thu = sys.argv[1:4]
r = random.Random(1)


def ref():
    return r.choice(['', '$']) + r.choice(['A', 'BC', 'XFD', 'z', 'LOG', 'TT']) + r.choice(['', '$']) + str(r.randint(1, 349000))


AT = [ref, lambda: ref() + ':' + ref(), lambda: "'Tờ A1''x'!" + ref(), lambda: 'Sheet1!' + ref(), lambda: '"A5 ""B6"" \'C7"',
      lambda: 'LOG10(' + ref() + ')', lambda: '5:7', lambda: '$5:9', lambda: 'A:C', lambda: 'ten_A5', lambda: '#REF!', lambda: '#DIV/0!',
      lambda: '1.5E+3', lambda: '12.5%', lambda: 'TRUE', lambda: '{1,2;3,4}', lambda: 'Bảng1[Cột A5]']
ct = ['=' + ''.join(r.choice(AT)() + r.choice('+-*/&=,') for _ in range(r.randint(1, 5))) + 'A1' for _ in range(3000)]
ct += [c.value for c in openpyxl.load_workbook(mau)['BIEU 01'][5] if c.value]
tep = f'{thu}/ct.json'
with open(tep, 'w', encoding='utf-8') as f:
    json.dump([x[1:] for x in ct], f)
xau = 0
for lech in (1, 7, 9995):
    ra = json.loads(subprocess.run([exe, 'dich', tep, str(lech)], capture_output=True, encoding='utf-8', check=True).stdout)
    k = [(x, p, q) for x, p, q in ((x, Translator(x, origin='A5').translate_formula(f'A{5 + lech}')[1:], q) for x, q in zip(ct, ra)) if p != q]
    print(f'lệch {lech}: {len(ct)} công thức, khác {len(k)}')
    for x in k[:5]:
        print(*x, sep='\n   ')
    xau += len(k)
raise SystemExit(bool(xau))
