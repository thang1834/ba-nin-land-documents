"""Độ phủ dòng và nhánh của mã Python khi chạy mọi ca (không cần gói coverage: sys.monitoring của Python 3.12+).

python -X utf8 tests/so_buoc/do_phu.py [--buoc 1 2 5 ngay] [--ca chữ…] [--nhanh] [--in-het] [--ghi <thư mục>]

Chạy bản Python của từng ca một lượt, gộp lại, in % từng file và các dòng / nhánh chưa tới. Nhánh = mỗi lệnh rẽ có điều kiện hai phía."""

import argparse
import atexit
import dis
import json
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
TEP = ('scripts/1_process_land_data.py', 'scripts/2_gcn_tracker.py', 'scripts/5_export_ocr_report.py', 'scripts/bao_cao_ngay.py',
       'scripts/excel_io.py', 'scripts/da_lam.py', 'scripts/ban_giao.py', 'scripts/quy_chu.py', 'scripts/thong_bao_kq.py',
       'scripts/ocr/excel_report.py', 'scripts/ocr/review.py', 'scripts/ocr/validate.py', 'scripts/ocr/don_dkdd.py', 'scripts/ocr/dia_chi.py',
       'ui/core/tien_do.py', 'ui/core/don_dang_ky.py', 'scripts/config.py')
RE_COT = ('POP_JUMP_IF_FALSE', 'POP_JUMP_IF_TRUE', 'POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE', 'FOR_ITER')


def bat(goc, ra):
    """Ghi (file, dòng) và (file, hàm, lệnh rẽ, phía) tới khi tiến trình thoát."""
    goc = str(Path(goc).resolve())
    m = sys.monitoring
    dong, nhanh = defaultdict(set), defaultdict(set)
    nho = {}

    def ten(code):
        f = nho.get(code.co_filename)
        if f is None:
            p = os.path.abspath(code.co_filename)
            f = nho[code.co_filename] = os.path.relpath(p, goc).replace('\\', '/') if p.startswith(goc + os.sep) else ''
        return f

    def line(code, so):
        if f := ten(code):
            dong[f].add(so)
        return m.DISABLE

    def re_nhanh(code, tu, den):
        f = ten(code)
        if not f:
            return m.DISABLE
        nhanh[f].add((code.co_qualname, code.co_firstlineno, tu, den))
        return None
    m.use_tool_id(m.COVERAGE_ID, 'so_buoc')
    m.register_callback(m.COVERAGE_ID, m.events.LINE, line)
    su_kien = m.events.LINE
    for t in ('BRANCH_LEFT', 'BRANCH_RIGHT') if hasattr(m.events, 'BRANCH_LEFT') else ('BRANCH',):
        e = getattr(m.events, t)
        m.register_callback(m.COVERAGE_ID, e, re_nhanh)
        su_kien |= e
    m.set_events(m.COVERAGE_ID, su_kien)

    def ghi():
        m.set_events(m.COVERAGE_ID, 0)
        ra.mkdir(parents=True, exist_ok=True)
        (ra / f'{os.getpid()}_{os.urandom(3).hex()}.json').write_text(
            json.dumps({'dong': {f: sorted(s) for f, s in dong.items()}, 'nhanh': {f: sorted(s) for f, s in nhanh.items()}}), encoding='utf-8')
    atexit.register(ghi)


def _cac_code(code):
    yield code
    for c in code.co_consts:
        if hasattr(c, 'co_code'):
            yield from _cac_code(c)


def mong_doi(tep):
    """(dòng chạy được, {(hàm, dòng đầu, lệnh rẽ): dòng của lệnh}) của một file nguồn."""
    code = compile(Path(tep).read_text(encoding='utf-8'), str(tep), 'exec')
    dong, re_ = set(), {}
    for c in _cac_code(code):
        dong |= {ln for _, _, ln in c.co_lines() if ln and not (ln == c.co_firstlineno and c.co_name != '<module>')}
        for i in dis.get_instructions(c):
            if i.opname in RE_COT:
                re_[(c.co_qualname, c.co_firstlineno, i.offset)] = i.positions.lineno
    return dong, re_


def doc(thu_muc):
    dong, nhanh = defaultdict(set), defaultdict(lambda: defaultdict(set))
    for f in Path(thu_muc).glob('*.json'):
        d = json.loads(f.read_text(encoding='utf-8'))
        for t, ds in d['dong'].items():
            dong[t] |= set(ds)
        for t, ds in d['nhanh'].items():
            for ham, dau, tu, den in ds:
                nhanh[t][(ham, dau, tu)].add(den)
    return dong, nhanh


def day(ds):
    out = []
    for n in sorted(ds):
        if out and n <= out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ', '.join(str(a) if a == b else f'{a}-{b}' for a, b in out)


def bao_cao(thu_muc, in_het=False, tep=TEP):
    dong, nhanh = doc(thu_muc)
    kq = []
    for t in tep:
        co, re_ = mong_doi(GOC / t)
        tb = dong.get(t, set()) & co
        nb = nhanh.get(t, {})
        hai = sum(len(nb.get(k, ())) for k in re_)
        mot_phia = defaultdict(int)
        for k, ln in re_.items():
            if len(nb.get(k, ())) == 1:
                mot_phia[ln] += 1
        kq.append((t, len(tb), len(co), hai, 2 * len(re_), co - tb, dict(mot_phia)))
    for t, a, b, c, d, thieu, mot in kq:
        print(f'{t}: dòng {a}/{b} = {a / b:.1%}; nhánh {min(c, d)}/{d} = {min(c, d) / max(d, 1):.1%}')
        if in_het or t in TEP[:4]:
            print(f'   dòng chưa tới: {day(thieu) or "không"}')
            print(f'   lệnh rẽ mới đi một phía (dòng): {day(mot) or "không"}')
    return kq


def main():
    import ca_buoc
    import so_hai_lenh as S
    p = argparse.ArgumentParser(description='Độ phủ dòng / nhánh của bản Python khi chạy các ca của bộ so')
    p.add_argument('--buoc', nargs='*', default=None, choices=ca_buoc.BUOC)
    p.add_argument('--ca', nargs='*', default=None, help='chỉ ca có tên chứa một trong các chữ này')
    p.add_argument('--nhanh', action='store_true', help='chỉ ca nhanh (không LibreOffice thật)')
    p.add_argument('--in-het', action='store_true', help='in dòng chưa tới của mọi file')
    p.add_argument('--thu-muc', default=None, help='đã có số đo ở thư mục này: chỉ in lại')
    p.add_argument('--ghi', default=None, help='giữ số đo ở thư mục này (chạy nhiều lượt thì cộng dồn)')
    a = p.parse_args()
    if a.thu_muc:
        bao_cao(a.thu_muc, a.in_het)
        return 0
    with tempfile.TemporaryDirectory(prefix='sb_phu_') as t:
        ds = ca_buoc.chon(a.buoc, a.ca, nhanh=a.nhanh)
        t = Path(a.ghi or t)
        with S.BoSo(ca_buoc.dung) as bo:
            for i, ca in enumerate(ds, 1):
                kq = bo.chay_mot(ca, S.lenh_py, phu=t)
                cau = kq.loi.decode('utf-8', 'replace').strip().splitlines()[-1:] if any(kq.ma) else ''
                print(f'[{i}/{len(ds)}] {ca.ten}: mã {kq.ma}, {kq.giay:.1f} s {cau}', flush=True)
        bao_cao(t, a.in_het)
    return 0


if __name__ == '__main__':
    sys.exit(main())
