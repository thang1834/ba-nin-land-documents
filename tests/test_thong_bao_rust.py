"""`banin thong-bao` (rust/crates/banin/src/thong_bao.rs) thay scripts/thong_bao_kq.xuat (Bước 5 --thong-bao) qua công tắc
BANIN_LENH_RUST: chạy xuat() hai lần trên cùng một cây dữ liệu giả (lần đầu Python, lần sau bật bản Rust) rồi so dòng in, kết quả trả về,
file Word (từng phần XML chuẩn hóa — loi_rust_tep.number_docx), sổ số thông báo (từng byte, che giờ ghi) và mọi file khác.

Phần cần nhị phân bỏ qua khi chưa dựng (`cargo build --release -p banin` trong rust/)."""

import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

import openpyxl
import pytest

import lenh_rust
import loi_rust_tep as LT
import thong_bao_kq as TK
from test_banin_lenh import can_nhi_phan, nhi_phan

GOC = Path(__file__).resolve().parents[1]
DB = 'bac_ninh/gia'
BC = 'BaoCao_ThuThap_OCR_gia_05-11-2026.xlsx'
COT = ['STT', 'Mã tờ-thửa', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Tên chủ', 'Mã loại đất']
GIO = re.compile(r'"luc": "\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d"')
DAI = 'Nguyễn Thị Ánh Tuyết ' * 15
LA = 'A<&>"\'B 😀 \u200b\u00a0x\ty ² ½ Ⅳ Ⓐ ǅ ﬁ \u0301 ٣ ß İ'


def NFD(s):
    return unicodedata.normalize('NFD', s)

# chạy xuat() trong tiến trình riêng: config đọc GTDD_DATA_ROOT / GTDD_DIA_BAN lúc nạp
CHAY = r'''
import json, sys
from datetime import date, datetime
sys.path.insert(0, sys.argv[3])
import thong_bao_kq as TK

def giai(v):
    if isinstance(v, dict):
        if list(v) == ['$ngay']:
            return date.fromisoformat(v['$ngay'])
        if list(v) == ['$gio']:
            return datetime.fromisoformat(v['$gio'])
        return {k: giai(x) for k, x in v.items()}
    return [giai(x) for x in v] if isinstance(v, list) else v

a = json.load(open(sys.argv[1], encoding='utf-8'))
out, tom = TK.export(giai(a['rows']), a['bao_cao'], date.fromisoformat(a['ngay']) if a['ngay'] else None, a['so_dau'])
json.dump({'out': str(out) if out else None, 'tom': tom}, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False)
'''


def ghi(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1), encoding='utf-8')


def buoc_1(p, sheets, tdp, gio):
    """dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx: dòng 1 tiêu đề, dòng 2 tên cột (như Bước 1); gio = mtime của file và thư mục phiên."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for ten, dong in sheets.items():
        ws = wb.create_sheet(ten)
        ws.append([f'DANH SÁCH {ten.upper()}'])
        ws.append(COT)
        for i, (khoa, loai) in enumerate(dong, 1):
            to_, _, thua = khoa.partition('_')
            ws.append([i, khoa, to_, thua, 'Chủ Giả', loai])
    f = p / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx'
    f.parent.mkdir(parents=True)
    wb.save(f)
    if tdp is not None:
        ghi(p / 'phan_loai' / 'phan_loai.json', tdp)
    os.utime(f, (gio, gio))
    os.utime(p, (gio, gio))


def don_luu(kho, i, ma, mau, du_lieu, **kw):
    ghi(kho / f'0{i % 9 + 1}.11' / str(i) / 'don.json',
        {'id': i, 'ma': ma, 'mau': mau, 'trang_thai': 'da_luu', 'tao_luc': f'2026-11-0{i % 9 + 1}T08:00:00', 'du_lieu': du_lieu, **kw})


def dung_cay(goc, so='co', b1=True, b1_la=False):
    """Cây dữ liệu giả của địa bàn bac_ninh/gia (chỉ dữ liệu giả)."""
    db = goc / 'data' / DB
    (db / 'dau_vao').mkdir(parents=True)
    ghi(db / 'dia_ban.json', {'ten': ['Bắc Ninh', 'Giả Mới'], 'dia_chi_2_cap': {'xa_moi': 'Xã Giả Mới', 'tinh_moi': 'Tỉnh Bắc Ninh'}})
    if so == 'co':
        ghi(db / 'thong_bao' / 'so_thong_bao.json', {'cap': [
            {'nam': 2026, 'so': 3, 'ma': 'CHUACOGIAY_1_2_5', 'ngay': '2026-10-01', 'phien': 'cu', 'tep': 'x.docx', 'luc': '2026-10-01T08:00:00'},
            {'nam': 2026, 'so': 4, 'ma': 'khac', 'ngay': '2026-10-02', 'them': [1.5, None, True]}, {'nam': 2025, 'so': 9, 'ma': 'Z'},
            {'so': 'x'}, 5]})
    elif so:
        ghi(db / 'thong_bao' / 'so_thong_bao.json', so)
    if b1:
        dot = db / 'dot'
        # TDP A: phiên mới (gio 2000) thắng phiên cũ; TDP B (chữ hoa / khoảng trắng khác vẫn là A) bỏ; TDP C sau A nên khóa trùng giữ của A
        buoc_1(dot / 'tdp_a_cu', {'NN - Có chủ': [('5_6', 'BHK')]}, {'tdp': 'TDP A'}, 1000)
        buoc_1(dot / 'tdp_a_moi', {'NN - Có chủ': [('5_6', 'LUC'), ('7_8', 'ONT'), ('5_6', 'CLN')],
                                   'Đất ở - Có chủ': [('9_1', 'NA'), ('9_2', ' odt+cln ')], 'Cần rà soát': [('1_1', '')]},
               {'tdp': 'TDP  A'}, 2000)
        buoc_1(dot / 'tdp_c', {'Đất khác': [('7_8', 'DGT'), ('11_12', 'NTS'), ('', 'X'), ('19_20', 7), ('21_22', None)],
                               'Lạ': [('13_14', 'SKC')]}, {'doc_file': [{'file': 'TDP C 2026_2027_1.xlsx'}]}, 1500)
        buoc_1(dot / 'tdp_a_rieng', {'NN - Có chủ': [('15_16', 'CLN')]}, {'tdp': 'tdp a'}, 500)
        (dot / 'chua_buoc_1' / 'phan_loai').mkdir(parents=True)
        if b1_la:
            buoc_1(dot / 'tdp_d', {'NN - Có chủ': [('17_18', '123')]}, {'tdp': 'D'}, 3000)
    kho = db / 'nhap_don'
    don_luu(kho, 1, 'CHUACOGIAY_1_2_3', 'nn1', {'ho_ten': 'Người Một', 'nam_sinh': '1971', 'thua': '6', 'to': '5', 'loai_dat': '',
                                                'dien_tich': '120,5', 'thoi_diem_ngay': '1993-10-15', 'nguon_goc': 'Ông cha để lại'},
            cap_nhat_luc='2026-11-03T08:00:00')
    don_luu(kho, 2, 'chuacogiay_1_2_3', 'nn1', {'ho_ten': 'cũ'})
    don_luu(kho, 3, 'CHUACOGIAY_1_2_4', 'nnN', {'ho_ten': 'Người Hai', 'cac_thua': [{'thua': '8', 'to': '7'}, {'thua': '12', 'to': '11'},
                                                                                     {'thua': '1', 'to': '99', 'loai_dat': 'LUC'}, {'thua': ''}]})
    don_luu(kho, 4, 'CHUACOGIAY_1_2_9', 'dat_o', {'ho_ten': 'Người Ba', 'thua': '2', 'to': '9', 'loai_dat': '', 'thoi_han': ''})
    don_luu(kho, 5, 'CHUACOGIAY_1_2_5', 'nn1', {'ho_ten': 'đã xóa'}, trang_thai='da_xoa')
    ghi(kho / '09.11' / '6' / 'don.json', '{hỏng')
    ghi(kho / '09.11' / '7' / 'don.json', '[]')


def dong(ma, **kw):
    return {'_ma_ho_so': ma, 'C': ma, '_phien': 'ddk_thu', 'H': 'Người Giả', 'I': '012345678901', 'J': {'$ngay': '1971-07-05'},
            'L': 'Thôn Giả', 'T': '5', 'U': '6', 'X': 'Xứ đồng', 'AA': 12.5, 'Z': '', 'AB': 'Khai hoang', '_file_gt': 'GT.pdf', **kw}


ROWS = [dong('CHUACOGIAY_1_2_3'), dong('GCN1', C='AA 123456', _file_gt=''), dong('CHUACOGIAY_1_2_4'), dong('CHUACOGIAY_1_2_9'),
        dong('CHUACOGIAY_1_2_5', Z='ONT', J='1980'), dong('CHUACOGIAY_1_2_6', T='9', U='1', V='7', W='8', I='Chết'),
        dong('CHUACOGIAY_1_2_6', T='11', U='12', J=None), dong('CHUACOGIAY_1_2_7', T='13', U='14', _thoi_han='Lâu dài'),
        dong('CHUACOGIAY_1_2_8', T='15', U='16', AA=7, _thoi_diem='1999'), dong('CHUACOGIAY_1_2_10', T='0', U='', H='Không thửa'),
        dong('CHUACOGIAY_1_2_13', T='19', U='20'), dong('CHUACOGIAY_1_2_13', T='21', U='22')]

CA = {
    'du': dict(rows=ROWS),
    'so_dau_ngay': dict(rows=ROWS, so_dau=2, ngay='2027-01-03'),
    'khong_don': dict(rows=[ROWS[1]]),
    'rong': dict(rows=[]),
    'so_hong': dict(rows=ROWS, so='{}'),
    'so_khong_dict': dict(rows=ROWS, so='[1]'),
    'chua_co_gi': dict(rows=ROWS, so=None, b1=False),
    'loi_het': dict(rows=[dong('CHUACOGIAY_1_2_7', H='a\x01b')]),
    'loi_mot': dict(rows=[*ROWS, dong('CHUACOGIAY_1_2_11', H='a\x01b')]),
    # bản Rust nhường: ô Bước 1 dạng số (pandas đổi kiểu), ngày giờ trong dòng (không đưa sang Rust)
    'b1_dang_so': dict(rows=ROWS, b1_la=True, nhuong=True),
    'ngay_gio': dict(rows=[*ROWS, dong('CHUACOGIAY_1_2_12', J={'$gio': '1971-07-05T00:00:00'})], nhuong=None),
    # kiểm chéo 23/11/2026: chữ NFD / rất dài / ký tự lạ (đổi mức trình bày cho vừa trang), nhiều chủ một mã, nhiều thửa, ô trống,
    # số thực, sổ có mục lạ (nhường — sổ vẫn y như bản Python ghi, không cấp số hai lần), số đầu 0 / âm
    'nfd_dai': dict(rows=[dong('CHUACOGIAY_1_3_1', H=NFD('Nguyễn Thị Ánh Tuyết'), L=NFD('Thôn Đông, xã Giả'), X=NFD('Đồng Ổ')),
                          dong('CHUACOGIAY_1_3_2', H=DAI, L=DAI * 3, X=DAI, AB=DAI * 2),
                          dong('CHUACOGIAY_1_3_3', H=NFD(DAI)), dong('CHUACOGIAY_1_3_3', H='Khác', T=NFD('Tờ'), U='7')]),
    'ky_tu_la': dict(rows=[dong('CHUACOGIAY_1_3_1', H=LA, L=LA, X=LA, AB=LA, I=LA, Z=' ont + cln '),
                           dong('CHUACOGIAY_1_3_2', H='x' * 400, L='', T=' 5 ', U=' 6 ', Z='odt'),
                           dong('CHUACOGIAY_1_3_4', H='Ａ全角', T='①', U='²', Z='lúc'), dong('CHUACOGIAY_1_3_5', H=' ', T=' 5', U='6 ')]),
    'nhieu_chu': dict(rows=[dong('CHUACOGIAY_1_3_1', H='Người A, Người B'), dong('CHUACOGIAY_1_3_1', H='Người C', I='999'),
                            dong('chuacogiay_1_3_1', H='chữ thường'), dong(' CHUACOGIAY_1_3_1', H='khoảng trắng'),
                            dong('CHUACOGIAY_1_2_3', H='đơn đã lưu thắng')]),
    'nhieu_thua': dict(rows=[dong('CHUACOGIAY_1_3_1', T=str(i), U=str(i + 1), AA=i * 10.5, Z='LUC' if i % 3 else '') for i in range(45)]),
    'o_trong': dict(rows=[{'_ma_ho_so': 'CHUACOGIAY_1_3_1', 'C': 'CHUACOGIAY_1_3_1'},
                          {'_ma_ho_so': 'CHUACOGIAY_1_3_2', **dict.fromkeys(['C', 'H', 'I', 'J', 'L', 'T', 'U', 'X', 'AA', 'Z', 'AB', '_phien'])},
                          {'_ma_ho_so': 'CHUACOGIAY_1_3_3', 'H': '', 'T': '', 'U': '', 'AA': '', '_phien': 5}]),
    'so_thuc': dict(rows=[dong('CHUACOGIAY_1_3_1', AA=0.1 + 0.2, J=1971.0, T=5.0, U=6.0), dong('CHUACOGIAY_1_3_2', AA=1e-7, U=-0.0),
                          dong('CHUACOGIAY_1_3_3', AA=123456789.125, _thoi_diem=1993.5, _thoi_han=50.0),
                          dong('CHUACOGIAY_1_3_3', AA=-3, T=True, U=False), dong('CHUACOGIAY_1_3_4', AA=1e16)], nhuong=None),
    'so_muc_la': dict(rows=ROWS, nhuong=True, so={'cap': [
        {'nam': 2026, 'so': True, 'ma': 'X1'}, {'nam': True, 'so': 2, 'ma': 'X2'}, {'nam': 2026, 'so': 3.0, 'ma': 'X3'},
        {'nam': 2026, 'so': 4, 'ma': 'CHUACOGIAY_1_2_3', 'ngay': None}, {'nam': 2026, 'so': 5, 'ma': 'chuacogiay_1_2_4 ', 'ngay': 123}]}),
    'so_dau_0': dict(rows=ROWS, so_dau=0),
    'so_dau_am': dict(rows=ROWS, so_dau=-3),
}


def _chay(goc, ca, bien):
    vao, ra = goc.parent / 'vao.json', goc.parent / 'ra.json'
    vao.write_text(json.dumps({'rows': ca['rows'], 'bao_cao': str(goc / 'bao_cao' / BC), 'ngay': ca.get('ngay', '2026-11-05'),
                               'so_dau': ca.get('so_dau')}, ensure_ascii=False), encoding='utf-8')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_', 'GTDD_'))}
    env.update({'GTDD_DATA_ROOT': str(goc), 'GTDD_DIA_BAN': DB, 'KHO_BACKEND': 'local', **bien})
    r = subprocess.run([sys.executable, '-X', 'utf8', '-c', CHAY, str(vao), str(ra), str(GOC / 'scripts')], env=env,
                       capture_output=True, text=True, encoding='utf-8', cwd=GOC)
    assert r.returncode == 0, r.stderr
    kq = json.loads(ra.read_text(encoding='utf-8'))
    cay = {p.relative_to(goc).as_posix(): p.read_bytes() for p in sorted(goc.rglob('*')) if p.is_file()}
    return r.stdout, r.stderr, kq, cay


def _so_cay(a, b):
    assert sorted(a) == sorted(b)
    for k in a:
        if k.endswith('.docx'):
            assert LT.number_docx(a[k], b[k]) == [], k
        elif k.endswith('so_thong_bao.json'):
            assert GIO.sub('"luc": ""', a[k].decode()) == GIO.sub('"luc": ""', b[k].decode()), k
        else:
            assert a[k] == b[k], k


def _che(tom):
    return json.loads(GIO.sub('"luc": ""', json.dumps(tom, ensure_ascii=False)))


@can_nhi_phan
@pytest.mark.parametrize('ten', list(CA))
def test_trung_ban_python(ten, tmp_path):
    ca = CA[ten]
    goc, mau = tmp_path / 'Gốc dữ liệu', tmp_path / 'mau'
    dung_cay(mau, **{k: ca[k] for k in ('so', 'b1', 'b1_la') if k in ca})
    (mau / 'bao_cao').mkdir()
    nhuong = tmp_path / 'nhuong.txt'
    ket = []
    for bien in ({}, {lenh_rust.ENV_NAME: 'thong-bao', lenh_rust.ENV_FILE: nhi_phan(), 'BANIN_LENH_NHUONG': str(nhuong)}):
        shutil.rmtree(goc, ignore_errors=True)
        shutil.copytree(mau, goc)                                       # cùng byte, cùng giờ sửa ở cả hai lượt
        ket.append(_chay(goc, ca, bien))
    (out_a, err_a, kq_a, cay_a), (out_b, err_b, kq_b, cay_b) = ket
    assert out_b == out_a
    assert 'chạy bản Python' not in err_b
    assert kq_b['out'] == kq_a['out'] and _che(kq_b['tom']) == _che(kq_a['tom'])
    assert list(kq_b['tom']) == list(kq_a['tom'])
    _so_cay(cay_a, cay_b)
    da_nhuong = nhuong.read_text(encoding='utf-8').splitlines() if nhuong.exists() else []
    if ca.get('nhuong') is True:
        assert da_nhuong and all(d.startswith('thong-bao\t') for d in da_nhuong)
    elif ca.get('nhuong', False) is False:
        assert da_nhuong == []                                          # bản Rust làm trọn


def test_ma_json():
    assert TK._json_value({'a': [date(2001, 2, 3), None, 1.5, True, 'x']}) == {'a': [{'$ngay': '2001-02-03'}, None, 1.5, True, 'x']}
    for la in (datetime(2001, 2, 3), (1,), {1: 'a'}, {'$ngay': 'x'}, b'x'):
        with pytest.raises(TypeError):
            TK._json_value({'a': la})


def test_tat_thi_khong_goi_rust(monkeypatch):
    monkeypatch.delenv(lenh_rust.ENV_NAME, raising=False)
    assert lenh_rust.second_part('thong-bao') is None
    assert TK._export_rust([], 'x.xlsx', None, None, None) is None


def test_chu_khong_ma_hoa_duoc_lam_bang_python(monkeypatch, tmp_path):
    """Nửa cặp surrogate trong ô: không ghi được file dòng UTF-8 → bản Python làm (trước đây UnicodeEncodeError làm hỏng Bước 5)."""
    tep = tmp_path / 'banin.exe'
    tep.write_bytes(b'')                                                # không được gọi tới
    monkeypatch.setenv(lenh_rust.ENV_NAME, 'thong-bao')
    monkeypatch.setenv(lenh_rust.ENV_FILE, str(tep))
    monkeypatch.setattr(TK.config, 'LOCALITY', DB)
    assert TK._export_rust([dong('CHUACOGIAY_1_2_3', H='a\ud800b')], tmp_path / BC, None, None, None) is None
