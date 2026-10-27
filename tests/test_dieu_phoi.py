"""Nhiều máy cùng một phiên OCR (kho/dieu_phoi, Bước 4 --che-do): ba "máy" luồng × 20 hồ sơ — mỗi hồ sơ đúng một kết quả, bảng rà
soát không trùng dòng; máy mất khóa thua, kết quả vào _xung_dot/; tổng hợp làm nốt dấu dở, dời _tam mồ côi, từ chối khi thiếu,
tong_ket như Bước 4 một máy; script ba chế độ — Drive giả + Sheets giả, không mạng."""

import functools
import json
import random
import shutil
import sys
import threading
import time
from collections import Counter
from datetime import date
from types import SimpleNamespace

import pytest

import kho
from conftest import load_script
from kho import bang as B, dieu_phoi, dinh_danh as dd, khoa
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoDangGiu, KhoLoi
from ocr import extract, ingest, review
from test_ocr_dot import _pdf_trang

KHO = 'kho.gtdd@gmail.com'
NGUOI = {'MAY_A': 'an@gmail.com', 'MAY_B': 'binh@gmail.com', 'MAY_C': 'chi@gmail.com'}
DB, P = 't/p', 'p1'
PH = dieu_phoi.Phien(DB, P)


def _im(_s):
    pass


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


@pytest.fixture
def kg(monkeypatch):
    """Drive giả có địa bàn t/p + _he_thong chia cho ba người làm, Sheets giả dựng bảng từ nội dung Drive giả; mo(máy) → (Kho, Bang)."""
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))   # không luồng nhịp tim, không chờ
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        fid = kk.dam_bao_diem_vao(p).id
        for email in NGUOI.values():
            mc.chia_se(fid, email, 'writer')
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(may='MAY_A'):
        k = Kho(mc.ket_noi(NGUOI[may]), mc.goc, KHO, NguoiLam(may=may, email=NGUOI[may], viec=f'job_{may}'), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(NGUOI[may]), k.ai, KHO)
    return SimpleNamespace(mc=mc, ms=ms, mo=mo)


def _tiep_nhan(kg, mas):
    """Phiên như sau 4A: ho_so/<Mã>/<Mã>-GCN.pdf, manifest.json, khung bảng rà soát chưa có dòng."""
    k, b = kg.mo()
    entries = [ingest.ManifestEntry(ten_file=f'{ma}-GCN.pdf', duong_dan=f'{ma}/{ma}-GCN.pdf', ma_ho_so=ma, loai='GCN', trang_thai='ok',
                                    so_trang=1) for ma in mas]
    for ma in mas:
        k.ghi_bytes(f'{PH.goc}/ho_so/{ma}/{ma}-GCN.pdf', f'%PDF {ma}'.encode())
    k.ghi_bytes(f'{PH.goc}/manifest.json', json.dumps({'dot': P, 'moi_truong': {'tesseract': ''},
                                                      'files': ingest.manifest_to_dicts(entries)}).encode())
    t = k.tao_sheet(f'{PH.goc}/ra_soat.xlsx')
    review.tao_ra_soat_sheets(b, t.id, [], [], {ma: (1, 0) for ma in mas})
    return k, b


def _so_dong(ma):
    return 1 + int(ma[2:]) % 2                               # HS01 2 dòng, HS02 1 dòng…


def _dong(ma, n):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Đủ C, D, I, J' if n == 1 else 'Thiếu D', '_issues': [] if n == 1 else ['Cột D trống'], '_fields_src': {},
              'C': f'AB {ma}', 'H': f'NGUYEN VAN {ma} {n}', 'I': f'0012{n:08d}', 'J': date(1980, 1, n)})
    return r


def ocr_gia(noi_lam, tre=0.0):
    """Như process_ho_so: ảnh trang + <Mã>.json vào noi_lam/ho_so/<Mã>/ cạnh PDF đã kéo về; trả (dòng, số vấn đề, thống kê)."""
    def ocr(ma):
        if tre:
            time.sleep(random.uniform(0, tre))              # xáo thứ tự hoàn thành giữa các máy
        d = ingest.thu_muc_ho_so_ket_qua(noi_lam, ma)
        assert (d / f'{ma}-GCN.pdf').is_file()               # PDF của hồ sơ đã kéo về
        (d / f'{ma}-GCN_p1.png').write_bytes(f'png {ma}'.encode())
        rows = [_dong(ma, n) for n in range(1, _so_dong(ma) + 1)]
        (d / f'{ingest.safe_stem(ma)}.json').write_text(json.dumps(review.sach_sau(extract.to_jsonable(
            {'ma_ho_so': ma, 'documents': [], 'rows': rows, 'issues': []})), ensure_ascii=False), encoding='utf-8')
        st = {'trang_ok': 1, 'trang_llm': 1, 'trang_loi': 0, 'giay': 0.5}
        return rows, sum(len(r['_issues']) for r in rows), st
    return ocr


def _mot_may(b4, tmp_path, mas, entries, groups):
    """tong_ket + dòng của Bước 4 một máy (tat-ca) với cùng đầu vào và cùng OCR giả."""
    noi_lam, rows, st = tmp_path / 'mot_may', [], Counter()
    for ma in mas:
        (noi_lam / 'ho_so' / ma).mkdir(parents=True, exist_ok=True)
        (noi_lam / 'ho_so' / ma / f'{ma}-GCN.pdf').write_bytes(b'%PDF')
        r, _, s = ocr_gia(noi_lam)(ma)
        s.pop('giay')
        st.update(s)
        rows += r
    rows.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))
    return b4.tong_ket(P, entries, groups, rows, dict(st)), rows


def test_ba_may_hai_muoi_ho_so_moi_ho_so_dung_mot_ket_qua(kg, b4, tmp_path):
    mas = [f'HS{i:02d}' for i in range(1, 21)]
    k, b = _tiep_nhan(kg, mas)
    _, entries, groups = dieu_phoi.doc_manifest(k, PH)
    assert dieu_phoi.ung_vien(groups, {}, 'MAY_A') != dieu_phoi.ung_vien(groups, {}, 'MAY_B')     # mỗi máy một thứ tự: tỏa ra
    dem, loi = {}, []

    def may(ten, so_luong):
        try:
            noi_lam = tmp_path / ten
            dem[ten] = dieu_phoi.vong_nhan_viec([kg.mo(ten) for _ in range(so_luong)], PH, groups, ocr_gia(noi_lam, tre=0.003),
                                                noi_lam, them_tk={'engine': 'llm'}, in_ra=_im)
        except Exception as e:  # noqa: BLE001
            loi.append(e)
    ds = [threading.Thread(target=may, args=x) for x in (('MAY_A', 2), ('MAY_B', 1), ('MAY_C', 1))]
    for t in ds:
        t.start()
    for t in ds:
        t.join()
    assert not loi and sum(d['xong'] for d in dem.values()) == 20 and not any(d['loi'] for d in dem.values())
    dau = dieu_phoi.cac_dau(k, PH, groups)
    assert sorted(dau) == mas and all(len(x) == 1 for x in dau.values())                     # mỗi hồ sơ đúng một dấu
    for ma in mas:
        d = json.loads(k.doc_bytes(PH.dau(ma)))
        assert d['hoan_tat'] and d['may'] in NGUOI and d['email'] == NGUOI[d['may']]
        assert {dd.ten(x.duong_dan) for x in k.liet_ke(PH.thu_muc(ma))} == {
            f'{ma}-GCN.pdf', f'{ma}-GCN_p1.png', f'{ma}.json', dieu_phoi.TK, dieu_phoi.DAU}
    ref = dieu_phoi.bang_ra_soat(k, PH)
    ids = [r['_id'] for r in review.doc_ra_soat_sheets(b, ref)]
    assert len(ids) == len(set(ids)) and sorted(ids) == sorted(f'{ma}#{n}' for ma in mas for n in range(1, _so_dong(ma) + 1))
    assert not k.liet_ke(f'{PH.goc}/_tam') and len(k.liet_ke(f'{PH.goc}/_xung_dot')) == sum(d['thua'] for d in dem.values())
    assert all(not any((tmp_path / ten / 'ho_so').glob('*/*')) for ten in NGUOI if (tmp_path / ten / 'ho_so').exists())

    kq = dieu_phoi.tong_hop(k, b, PH, functools.partial(b4.tong_ket, P), in_ra=_im)
    assert kq['xong'] == 20 and not kq['thieu'] and kq['dong_them'] == 0 and not kq['mo_coi'] and not kq['trung_id']
    assert sum(kq['theo_may'].values()) == 20 and set(kq['theo_may']) <= set(NGUOI)
    mot_may, dong_mot_may = _mot_may(b4, tmp_path, mas, entries, groups)
    bo = {'thoi_gian', 'moi_truong', 'ocr_bat_dau', 'ocr_ket_thuc', 'ocr_tong_giay', 'ghi_chu', 'nhieu_may'}
    assert {x: v for x, v in kq['tong_ket'].items() if x not in bo} == {x: v for x, v in mot_may.items() if x not in bo}
    tk = json.loads(k.doc_bytes(f'{PH.goc}/tong_ket.json'))
    assert tk['nhieu_may']['thieu'] == [] and tk['ghi_chu'].startswith('Nhiều máy cùng phiên: ') and tk['ocr_bat_dau']
    assert tk['moi_truong'] == {'tesseract': '', 'ocr_engine': 'llm'} and tk['trang_ok'] == 20
    t2 = k.tao_sheet(f'{PH.goc}/ra_soat_mot_may.xlsx')                         # bảng một máy cùng đầu vào đọc ra giống hệt
    review.tao_ra_soat_sheets(b, t2.id, dong_mot_may, [], {})
    theo_ma = sorted(review.doc_ra_soat_sheets(b, ref), key=lambda r: (r['_ma_ho_so'], r['_id']))
    assert theo_ma == sorted(review.doc_ra_soat_sheets(b, B.BangRef(t2.id, review.SHEET)), key=lambda r: (r['_ma_ho_so'], r['_id']))


def test_may_mat_khoa_thua_ket_qua_vao_xung_dot(kg, tmp_path):
    """Máy A ngủ quá hạn khóa giữa lúc OCR, máy B nhận và xong trước: A vẫn thử ghi dấu, thua, kết quả của A vào _xung_dot/."""
    k_a, b_a = _tiep_nhan(kg, ['HS01'])
    k_b, b_b = kg.mo('MAY_B')
    _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
    ref = dieu_phoi.bang_ra_soat(k_a, PH)
    kq_b = []

    def ocr_a(ma):
        out = ocr_gia(tmp_path / 'A')(ma)
        kg.mc.tien_gio(khoa.TTL + 1)                                            # máy A ngủ: khóa hết hạn
        kq_b.append(dieu_phoi.lam_mot_ho_so(k_b, b_b, PH, ref, ma, groups[ma], ocr_gia(tmp_path / 'B'), tmp_path / 'B', in_ra=_im))
        return out
    assert dieu_phoi.lam_mot_ho_so(k_a, b_a, PH, ref, 'HS01', groups['HS01'], ocr_a, tmp_path / 'A', in_ra=_im) == 'thua'
    assert kq_b == ['xong'] and len(dieu_phoi.cac_dau(k_a, PH, groups)['HS01']) == 1
    d = json.loads(k_a.doc_bytes(PH.dau('HS01')))
    assert d['may'] == 'MAY_B' and d['hoan_tat']
    xd = k_a.liet_ke(f'{PH.goc}/_xung_dot', de_quy=True)
    assert {dd.ten(x.duong_dan) for x in xd if x.kieu != dd.THU_MUC} == {'HS01-GCN_p1.png', 'HS01.json', dieu_phoi.TK}
    assert json.loads(k_a.doc_bytes(next(x.duong_dan for x in xd if x.duong_dan.endswith(dieu_phoi.TK))))['may'] == 'MAY_A'
    assert [r['_id'] for r in review.doc_ra_soat_sheets(b_a, ref)] == ['HS01#1', 'HS01#2']
    assert dieu_phoi.lam_mot_ho_so(k_a, b_a, PH, ref, 'HS01', groups['HS01'], ocr_a, tmp_path / 'A') == 'da_xong'


def test_tong_hop_lam_not_dau_do_don_tam_mo_coi_va_tu_choi_khi_thieu(kg, b4, tmp_path, monkeypatch):
    mas = ['HS01', 'HS02', 'HS03']
    k, b = _tiep_nhan(kg, mas)
    _, _, groups = dieu_phoi.doc_manifest(k, PH)
    ref = dieu_phoi.bang_ra_soat(k, PH)
    noi_lam = tmp_path / 'A'

    def lam(ma):
        return dieu_phoi.lam_mot_ho_so(k, b, PH, ref, ma, groups[ma], ocr_gia(noi_lam), noi_lam, them_tk={'engine': 'llm'}, in_ra=_im)

    def treo(*_a, **_kw):
        raise RuntimeError('máy treo')
    assert lam('HS01') == 'xong'
    goc_dat, goc_dau = dieu_phoi._dat_ket_qua, dieu_phoi.ghi_dau
    monkeypatch.setattr(dieu_phoi, '_dat_ket_qua', treo)                     # HS02: treo sau khi ghi dấu, trước khi dời file
    with pytest.raises(RuntimeError):
        lam('HS02')
    monkeypatch.setattr(dieu_phoi, '_dat_ket_qua', goc_dat)
    monkeypatch.setattr(dieu_phoi, 'ghi_dau', treo)                          # HS03: treo sau khi tải lên _tam, trước khi ghi dấu
    with pytest.raises(RuntimeError):
        lam('HS03')
    monkeypatch.setattr(dieu_phoi, 'ghi_dau', goc_dau)
    assert not json.loads(k.doc_bytes(PH.dau('HS02')))['hoan_tat'] and k.thong_tin(PH.dau('HS03')) is None
    assert len(k.liet_ke(f'{PH.goc}/_tam')) == 2 and not any(noi_lam.glob('ho_so/*/*'))
    tong = functools.partial(b4.tong_ket, P)
    with pytest.raises(KhoLoi, match=r'Còn 1/3 hồ sơ chưa OCR xong \(HS03\)'):
        dieu_phoi.tong_hop(k, b, PH, tong, in_ra=_im)

    in_ra = []
    kq = dieu_phoi.tong_hop(k, b, PH, tong, cho_phep_thieu=True, in_ra=in_ra.append)
    assert kq['thieu'] == ['HS03'] and kq['xong'] == 2 and kq['dong_them'] == _so_dong('HS02') and kq['theo_may'] == {'MAY_A': 2}
    assert [x.split('__')[0] for x in kq['mo_coi']] == ['HS03'] and any('HS02: làm nốt' in s for s in in_ra)
    d2 = json.loads(k.doc_bytes(PH.dau('HS02')))
    assert d2['hoan_tat'] and d2['hoan_tat_may'] == 'MAY_A'
    assert {dd.ten(x.duong_dan) for x in k.liet_ke(PH.thu_muc('HS02'))} >= {'HS02.json', 'HS02-GCN_p1.png', dieu_phoi.TK}
    assert not k.liet_ke(f'{PH.goc}/_tam') and [dd.ten(x.duong_dan).split('__')[0] for x in k.liet_ke(f'{PH.goc}/_xung_dot')] == ['HS03']
    tk = json.loads(k.doc_bytes(f'{PH.goc}/tong_ket.json'))
    assert tk['nhieu_may']['thieu'] == ['HS03'] and 'CÒN THIẾU 1 hồ sơ' in tk['ghi_chu'] and tk['ho_so'] == 3

    k_b, b_b = kg.mo('MAY_B')                                                   # máy khác làm nốt HS03 rồi tổng hợp đủ
    assert dieu_phoi.vong_nhan_viec([(k_b, b_b)], PH, groups, ocr_gia(tmp_path / 'B'), tmp_path / 'B', in_ra=_im)['xong'] == 1
    kq = dieu_phoi.tong_hop(k, b, PH, tong, in_ra=_im)
    assert not kq['thieu'] and kq['dong_them'] == 0 and kq['theo_may'] == {'MAY_A': 2, 'MAY_B': 1} and not kq['trung_id']
    ids = [r['_id'] for r in review.doc_ra_soat_sheets(b, ref)]
    assert sorted(ids) == sorted(f'{ma}#{n}' for ma in mas for n in range(1, _so_dong(ma) + 1)) and len(ids) == len(set(ids))


def test_tong_hop_cho_may_dang_hoan_tat_roi_tinh_la_thieu(kg, b4, tmp_path, monkeypatch):
    k, b = _tiep_nhan(kg, ['HS01'])
    _, _, groups = dieu_phoi.doc_manifest(k, PH)
    ref = dieu_phoi.bang_ra_soat(k, PH)

    def treo(*_a, **_kw):
        raise RuntimeError('máy treo')
    monkeypatch.setattr(dieu_phoi, '_dat_ket_qua', treo)
    with pytest.raises(RuntimeError):
        dieu_phoi.lam_mot_ho_so(k, b, PH, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im)
    k_b, _ = kg.mo('MAY_B')
    assert khoa.gianh_khoa(k_b, PH.khoa_hs('HS01'), cho=0) is not None           # máy khác đang hoàn tất hồ sơ (khóa còn sống)
    ngu = []
    with pytest.raises(KhoLoi, match='Còn 1/1'):
        dieu_phoi.tong_hop(k, b, PH, functools.partial(b4.tong_ket, P), in_ra=_im, so_lan_cho=3, ngu=ngu.append)
    assert ngu == [dieu_phoi.NGHI_HOAN_TAT] * 3


def test_kho_don_vao_va_tim_json_bo_dau(kg, tmp_path):
    k, _ = kg.mo()
    for t in ('a.png', 'b.json', 'c.json'):
        k.ghi_bytes(f'{DB}/x/nguon/{t}', t.encode())
    k.ghi_bytes(f'{DB}/x/dich/c.json', b'c.json')
    kq = k.don_vao(f'{DB}/x/nguon', f'{DB}/x/dich', ten={'b.json', 'c.json'})
    assert sorted(kq) == ['b.json', 'c.json'] and kq['b.json'].duong_dan == f'{DB}/x/dich/b.json'
    assert [dd.ten(x.duong_dan) for x in k.liet_ke(f'{DB}/x/nguon')] == ['a.png', 'c.json']    # trùng tên ở đích: để nguyên ở nguồn
    assert k.doc_bytes(f'{DB}/x/dich/b.json') == b'b.json' and sorted(k.don_vao(f'{DB}/x/khong_co', f'{DB}/x/dich', {'b.json'})) == ['b.json']
    d = tmp_path / 'dot' / 'ho_so' / 'HS01'
    d.mkdir(parents=True)
    for t in ('HS01.json', dieu_phoi.TK, dieu_phoi.DAU):
        (d / t).write_text('{}', encoding='utf-8')
    assert ingest.tim_json_ho_so(tmp_path / 'dot') == [d / 'HS01.json']
    with pytest.raises(KhoDangGiu):                                               # vẫn là KhoLoi cho chỗ gọi cũ
        with khoa.GiuKhoa(k, 'thu'), khoa.GiuKhoa(kg.mo('MAY_B')[0], 'thu'):
            pass
    assert issubclass(KhoDangGiu, KhoLoi)


def test_buoc4_ba_che_do_qua_script(kg, b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
    """4A tiếp nhận (chạy lại sau khi ngắt dùng lại khung) → bộ chạy đẩy → --tham-gia OCR hết rồi tự tổng hợp → chạy lại không làm
    gì thêm; --che-do ngoài bộ chạy và --cho-phep-thieu sai chỗ bị từ chối."""
    src = tmp_path / 'nguon'
    for ma in ('HS01', 'HS02'):
        (src / ma).mkdir(parents=True)
        _pdf_trang(src / ma / f'{ma}-GCN.pdf')
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: kg.mo('MAY_A'))
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    monkeypatch.setattr(b4, 'process_ho_so', lambda ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract': ocr_gia(out_dir)(ma))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng
    td = dia_ban_tam.thu_muc_dot(P)

    def chay(*tham_so):
        monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', P, '--dia-ban', DB, *tham_so])
        b4.main()
        return capsys.readouterr().out
    out = chay('--che-do', 'tiep-nhan', '--source', str(src))
    assert 'ĐÃ TIẾP NHẬN 2 hồ sơ' in out and 'NHIỀU MÁY, CHẾ ĐỘ TIEP-NHAN' in out and (td['DOT'] / 'manifest.json').exists()
    assert not (td['DOT'] / 'tong_ket.json').exists() and not (td['DOT'] / 'ra_soat.xlsx').exists()
    k, b = kg.mo()
    ref = dieu_phoi.bang_ra_soat(k, PH)
    assert review.doc_ra_soat_sheets(b, ref) == [] and kg.ms.gia_tri(ref.file_id, review.TAB_HO_SO)[1:] == [['HS01', 1, 0], ['HS02', 1, 0]]
    shutil.rmtree(td['DOT'])                                                    # ngắt trước khi bộ chạy đẩy: tiếp nhận lại
    assert 'dùng lại khung đã có' in chay('--che-do', 'tiep-nhan', '--source', str(src))
    assert [dd.ten(x.duong_dan) for x in k.liet_ke(PH.goc) if x.kieu == dd.SHEET] == ['ra_soat.xlsx']
    for f in sorted(td['DOT'].rglob('*')):                                     # bộ chạy đẩy dot/<mã> lên kho
        if f.is_file():
            k.tai_len(f, f'{PH.goc}/{f.relative_to(td["DOT"]).as_posix()}')
    shutil.rmtree(td['DOT'])                                                    # vùng tạm đã xóa

    out = chay('--tham-gia', '--engine', 'llm')
    assert 'Máy này xong 2 hồ sơ' in out and '✅ ĐÃ TỔNG HỢP PHIÊN NHIỀU MÁY' in out and 'Hồ sơ xong 2/2: MAY_A 2' in out
    tk = json.loads(k.doc_bytes(f'{PH.goc}/tong_ket.json'))
    assert tk['ho_so'] == 2 and tk['pdf_hop_le'] == 2 and tk['dong_sau_tach'] == 3 and tk['nhieu_may'] == {'theo_may': {'MAY_A': 2}, 'thieu': []}
    assert tk['moi_truong']['ocr_engine'] == 'llm' and [r['_id'] for r in review.doc_ra_soat_sheets(b, ref)].count('HS01#2') == 1
    out = chay('--tham-gia', '--engine', 'llm')
    assert 'Máy này xong 0 hồ sơ' in out and 'phiên đã được tổng hợp' in out
    out = chay('--che-do', 'tong-hop')
    assert '✅ ĐÃ TỔNG HỢP' in out and 'thêm 0 dòng' in out

    with pytest.raises(SystemExit, match='--cho-phep-thieu chỉ dùng với --che-do tong-hop'):
        chay('--tham-gia', '--cho-phep-thieu')
    monkeypatch.delenv(kho.VIEC_ENV)
    with pytest.raises(SystemExit, match='chỉ chạy trên kho Drive'):
        chay('--che-do', 'ocr')
