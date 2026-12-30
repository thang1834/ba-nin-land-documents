"""`doc_dgn.read_com` (`xuat_ban_do.py --cach com`: quét từng phần tử qua COM) trên cây phần tử MicroStation giả — không cần MicroStation.

Cây ở rust/crates/microstation/tests/quet_gia.json (`cay`), cùng kết quả bản Python (`ra`: dữ liệu thô + nhật ký) và lỗi vòng ngoài
(`cay_loi_ngoai`, `loi_ngoai`). Bản Rust (crate microstation, mô-đun `quet`) chạy cùng cây trong `cargo test -p microstation` và phải ra
đúng `ra`: test này giữ `ra` khớp bản Python. Phần tử giả trả lời như pywin32 gọi muộn: `IsXxxElement` theo `la`, `AsXxxElement()` trả
bản sao, `loi` = {thành viên: câu lỗi} ném ngoại lệ khi hỏi thành viên đó, `con_loi` = {tai: lượt MoveNext thứ mấy (từ 0), chu} cho
GetSubElements / lượt quét, `lap` = lặp phần tử ở danh sách. Trong `ra`, `doan` / `texts` gộp các mục liền nhau giống hệt thành
[số lần, mục] (`gon`)."""

import itertools
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC / 'scripts'))
from ban_do import doc_dgn  # noqa: E402

CAY = GOC / 'rust' / 'crates' / 'microstation' / 'tests' / 'quet_gia.json'


def mo_rong(ds):
    return [d for d in ds for _ in range(d.get('lap', 1))]


class DsGia:
    """ElementEnumerator giả"""

    def __init__(self, ds, loi=None):
        self.ds, self.i, self.loi = mo_rong(ds), -1, loi

    def MoveNext(self):
        self.i += 1
        if self.loi and self.i == self.loi['tai']:
            raise RuntimeError(self.loi['chu'])
        return self.i < len(self.ds)

    @property
    def Current(self):
        return PhanTuGia(self.ds[self.i])


class PhanTuGia:
    def __init__(self, d):
        self._d = d

    def _hong(self, ten):
        if ten in self._d.get('loi', {}):
            raise RuntimeError(self._d['loi'][ten])

    def __getattr__(self, ten):
        d = self._d
        if ten.startswith('Is') and ten.endswith('Element'):
            self._hong(ten)
            return d.get('la') == ten[2:-7]
        if ten.startswith('As') and ten.endswith('Element'):
            def ep():
                self._hong(ten)
                return PhanTuGia(d)
            return ep
        self._hong(ten)
        diem = lambda p: SimpleNamespace(X=p[0], Y=p[1])  # noqa: E731
        bang = {
            'Level': lambda: SimpleNamespace(Name=d['level']),
            'GetVertices': lambda: lambda: [diem(p) for p in d['dinh']],
            'GetSubElements': lambda: lambda: DsGia(d['con'], d.get('con_loi')),
            'Text': lambda: d['chu'],
            'Origin': lambda: diem(d['goc']),
            'TextLinesCount': lambda: len(d['dong']),
            'TextLine': lambda: lambda i: d['dong'][i - 1],
            'StartPoint': lambda: diem(d['dau']),
            'EndPoint': lambda: diem(d['cuoi']),
        }
        if ten not in bang:
            raise AttributeError(ten)
        return bang[ten]()


class MsGia:
    """PhienMicroStation đã mở: `mo`, `app.CreateObjectInMicroStation`, `dgn.DefaultModelReference.Scan`."""

    def __init__(self, cay):
        self.cay, self.loai = cay, []
        self.app = SimpleNamespace(CreateObjectInMicroStation=self._dk)
        self.dgn = None

    def _dk(self, ten):
        assert ten == 'MicroStationDGN.ElementScanCriteria'
        return SimpleNamespace(ExcludeAllTypes=lambda: self.loai.clear(), IncludeType=self.loai.append)

    def open(self, path):
        self.dgn = SimpleNamespace(DefaultModelReference=SimpleNamespace(Scan=lambda dk: DsGia(self.cay['con'], self.cay.get('con_loi'))))
        return self.dgn


def gon(ds):
    return [[len(list(g)), k] for k, g in itertools.groupby(ds)]


def doc(cay):
    log = []
    ms = MsGia(cay)
    raw = json.loads(json.dumps(doc_dgn.read_com(Path('x.dgn'), log=log.append, ms=ms), ensure_ascii=False))
    assert ms.loai == [2, 3, 4, 6, 7, 12, 14, 17]
    return {'raw': {k: gon(v) for k, v in raw.items()}, 'log': log}


def test_doc_com_cay_gia_trung_ket_qua_da_ghi():
    j = json.loads(CAY.read_text(encoding='utf-8'))
    ra = doc({'con': j['cay']})
    assert ra == j['ra']
    # cây phủ đủ nhánh: cell lớp 4 bỏ, hình phức rỗng, 7 phần tử lỗi (in 5), một dòng tiến độ
    assert ra['log'][0] == '  MicroStation đã mở file, đang quét phần tử…'
    assert ra['log'][-1].endswith(', bỏ qua 7 phần tử lỗi') and sum(d.startswith('  ! bỏ qua') for d in ra['log']) == 5
    assert sum(d.startswith('  …đã quét 2000 phần tử') for d in ra['log']) == 1
    doan = [s for _, s in ra['raw']['doan']]
    assert not any(s['level'] == 'Level 99' for s in doan) and any(s['pts'] == [] for s in doan)


def test_doc_com_loi_vong_ngoai_dung_ca_file():
    j = json.loads(CAY.read_text(encoding='utf-8'))
    with pytest.raises(RuntimeError, match=j['loi_ngoai']):
        doc(j['cay_loi_ngoai'])
