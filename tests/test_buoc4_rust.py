"""Bước 4 bằng Rust qua module `banin_loi` (rust/crates/loi buoc4 + toa_do), công tắc BANIN_BUOC4_RUST (scripts/buoc4_rust.py): tắt thì
nguyên bản Python; 1 thì bản Rust, nhường bản Python khi không chắc / lỗi kiểu; so thì trả bản Python và chỉ đếm lệch. Dữ liệu giả: trang
GCN / thẻ của bộ ca rust/crates/loi/ca/thu.json, khung dòng của ca/toa_do.json.

Phần cần module bỏ qua khi máy chưa dựng (`cargo build --release -p banin_loi_py` trong rust/); so trên hồ sơ thật: rust/so_buoc4.py."""

import copy
import importlib
import json
import os
import random
import sys
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]

import buoc4_rust as B  # noqa: E402
import loi_rust  # noqa: E402
from ocr import extract, toa_do  # noqa: E402

B4 = importlib.import_module('4_ocr_processor')
PY_DOC = getattr(B4._read_dossier, '__wrapped__', B4._read_dossier)
PY_GAN = getattr(toa_do._assign_cells, '__wrapped__', toa_do._assign_cells)


class KhongChac(Exception):
    pass


class PanicException(BaseException):
    pass


class Gia:
    """Module banin_loi giả: trả `tra` hoặc ném `nem`."""
    KhongChac = KhongChac
    PanicException = PanicException

    def __init__(self, tra=None, nem=None):
        self.tra, self.nem, self.goi = tra, nem, 0

    def __getattr__(self, ten):
        if not ten.startswith('buoc4_'):
            raise AttributeError(ten)

        def f(*a):
            self.goi += 1
            if self.nem:
                raise self.nem
            return self.tra
        return f


def _py(kq):
    dem = []

    def f(*a):
        dem.append(a)
        return kq
    f.dem = dem
    return f


KQ = ([{'so_dinh_danh': '1'}], [], {'trang': []}, [{'_id': 'A#1', 'H': 'X'}], [])


def test_tat_la_nguyen_ban_python():
    f = _py(KQ)
    assert B.wrap_read(f, m=Gia(), mode='0') is f
    assert B.wrap_assign_cells(f, m=Gia(), mode='') is f


def test_che_do_1_dung_rust_nhuong_khi_khong_chac():
    rs = ([], [], None, [{'_id': 'A#1', 'H': 'Y'}], ['v'])
    f = _py(KQ)
    assert B.wrap_read(f, m=Gia(tra=rs), mode='1')('A', [], {}, 1, True) == rs and not f.dem
    assert B.wrap_read(f, m=Gia(nem=KhongChac()), mode='1')('A', [], {}, 1, True) == KQ and len(f.dem) == 1
    assert B.wrap_read(f, m=Gia(nem=TypeError()), mode='1')('A', [], {}, 1, True) == KQ
    assert B.wrap_read(f, m=Gia(nem=PanicException()), mode='1')('A', [], {}, 1, True) == KQ
    rows = [{'H': 'x', '_fields_src': {}}, {'H': 'y'}]
    g = _py(None)
    hop = {'file': 'a', 'page': 1, 'bbox': [0, 0, 1, 1], 'conf': None, 'tu_khung': True}
    B.wrap_assign_cells(g, m=Gia(tra=[{'H': hop}, {}]), mode='1')(rows, {}, set())
    assert rows[0]['_fields_src'] == {'H': hop} and rows[1]['_fields_src'] == {} and not g.dem
    B.wrap_assign_cells(g, m=Gia(nem=KhongChac()), mode='1')(rows, {}, set())
    assert len(g.dem) == 1


def test_che_do_so_tra_python_chi_dem_lech():
    B.DIFFS.clear()
    f = _py(KQ)
    rs = (KQ[0], [], KQ[2], [{'_id': 'A#1', 'H': 'Y'}], [])
    assert B.wrap_read(f, m=Gia(tra=rs), mode='so')('A', [], {}, 1, True) is KQ
    assert B.DIFFS['ho_so'] == 1 and B.DIFFS['o:H'] == 1 and B.DIFFS['nguoi'] == 0
    assert B.wrap_read(f, m=Gia(tra=KQ), mode='so')('A', [], {}, 1, True) is KQ and B.DIFFS['ho_so'] == 1
    B.DIFFS.clear()

    def py_gan(rows, trang, cot_bo):
        for r in rows:
            r['_fields_src'] = {'C': 1}
    rows = [{'C': 'x'}]
    B.wrap_assign_cells(py_gan, m=Gia(tra=[{'C': 2}]), mode='so')(rows, {}, set())
    assert rows[0]['_fields_src'] == {'C': 1} and B.DIFFS['khung'] == 1
    B.DIFFS.clear()


# ---------------------------------------------------------------- module đã dựng
def _tep_module():
    ten = 'banin_loi.dll' if sys.platform == 'win32' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)] if os.environ.get(loi_rust.ENV_FILE) else []
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    return next((str(p) for p in ung if p and Path(p).is_file()), None)


@pytest.fixture(scope='module')
def M():
    tep = _tep_module()
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'buoc4_doc_ho_so'):
        pytest.skip('chưa dựng module banin_loi có Bước 4 (cargo build --release -p banin_loi_py)')
    return mod


def _ca():
    sys.path.insert(0, str(GOC / 'rust' / 'crates' / 'loi' / 'ca'))
    import ca
    thu = json.loads((GOC / 'rust' / 'crates' / 'loi' / 'ca' / 'thu.json').read_text(encoding='utf-8'))
    gcn = [ca.giai_ma(c[0])[0] for c in thu['parse_gcn_pages']]
    gt = [ca.giai_ma(c[0])[0] for c in thu['parse_gt_page']]
    return ca, gcn, gt


def test_doc_ho_so_trung_ban_python(M):
    ca, gcn, gt = _ca()
    r = random.Random(4)
    nhuong = 0
    for i in range(60):
        tl = []
        for k in range(r.choice([0, 1, 1, 1, 2])):
            tl.append(('GCN', f'G{k}.pdf', [ca.dict_thanh_trang(d) for d in r.choice(gcn)]))
        for k in range(r.choice([0, 1, 2])):
            tl.append(('GT', f'T{k}.pdf', [ca.dict_thanh_trang(r.choice(gt)) for _ in range(r.randint(1, 3))]))
        files = {'GCN': [x[1] for x in tl if x[0] == 'GCN'], 'GT': [x[1] for x in tl if x[0] == 'GT'],
                 '_gt_pages': sum(len(x[2]) for x in tl if x[0] == 'GT')}
        id_dau, bao_gop = r.choice([1, 3]), r.random() < 0.5
        kq = PY_DOC(f'MA{i}', copy.deepcopy(tl), files, id_dau, bao_gop)
        try:
            from ocr import dia_chi, validate
            rs = M.buoc4_doc_ho_so(f'MA{i}', [tuple(x) for x in tl], files, id_dau, bao_gop, dia_chi.commune_code, dia_chi.two_levels,
                                   validate.sheet_conversion_table(), os.environ.get(validate.UNIT_ENV))
        except M.KhongChac:
            nhuong += 1
            rs = PY_DOC(f'MA{i}', copy.deepcopy(tl), files, id_dau, bao_gop)
        assert not B.diff_record(kq, rs), i
        assert extract.to_jsonable(list(kq)) == extract.to_jsonable(list(rs))
    assert nhuong <= 6


def test_gan_o_trung_ban_python(M):
    ca = json.loads((GOC / 'rust' / 'crates' / 'loi' / 'ca' / 'toa_do.json').read_text(encoding='utf-8'))['gan_o']
    for rows, trang, cot_bo, mong in ca[:150]:
        if isinstance(mong, dict):
            continue
        tr = {tuple(k): tuple(v) for k, v in trang}
        a, b = copy.deepcopy(rows), copy.deepcopy(rows)
        PY_GAN(a, tr, set(cot_bo))
        B.wrap_assign_cells(PY_GAN, m=M, mode='1')(b, tr, set(cot_bo))
        assert json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False)


def test_tim_khung_qua_module(M):
    ca = json.loads((GOC / 'rust' / 'crates' / 'loi' / 'ca' / 'toa_do.json').read_text(encoding='utf-8'))['tim_khung']
    for cot, v, khung, mong in ca[:400]:
        if isinstance(mong, dict):
            with pytest.raises(M.KhongChac):
                M.buoc4_tim_khung(cot, v, khung)
        else:
            assert M.buoc4_tim_khung(cot, v, khung) == mong == toa_do.find_frame(cot, v, khung)


def test_ocr_rust_so_luong_theo_loi_goi_dau(monkeypatch):
    """Máy đọc Rust lấy số luồng của lời gọi đầu như toa_do._get_engine (--toa-do k tiến trình chia nhau luong_toi_da()), không quá trần."""
    import types

    import ocr_rust as OR
    goi = []

    class G:
        def ocr_nap(self, ort, mo_hinh, may, luong):
            goi.append((may, luong))
            return f'CPU {luong} luồng'
    monkeypatch.setitem(sys.modules, 'rapidocr', types.SimpleNamespace(__file__=str(GOC / 'x' / '__init__.py')))
    monkeypatch.setattr(OR, '_ort_library', lambda: 'onnxruntime.dll')
    td = {'gpu_type': lambda: '', 'max_threads': lambda: 8}
    for luong, mong in ((2, 2), (None, 8), (32, 8), (0, 8)):
        monkeypatch.setattr(OR, '_reader', {})
        assert OR._load_reader(G(), td, luong) and goi[-1] == ('cpu', mong)
    assert OR._load_reader(G(), td, 1) and len(goi) == 4                 # đã nạp: giữ máy đọc cũ suốt tiến trình
