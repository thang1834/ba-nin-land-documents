"""Phần còn lại của giai đoạn 4 trên Drive + Sheets giả: liệt kê cả cây theo tầng, sắp xếp hồ sơ quét ngay trên kho (Bước 0
--sap-xep, Bước 4), Bước 4 --ghi-de dời kết quả cũ trên Drive (từ chối khi máy khác đang OCR, dời ngược khi lỗi), bảng TRANG_THAI
(bộ chạy ghi sau mỗi bước, hai máy tạo cùng lúc), tinh_trang đọc từ kho ra đúng báo cáo như trên máy và dựng lại TRANG_THAI."""

import functools
import json
import re
import sys
from types import SimpleNamespace

import openpyxl
import pytest

import config
import kho
from conftest import load_script
from kho import bang as B, dieu_phoi, dinh_danh as dd, khoa, sap_xep as kho_sap_xep, trang_thai
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoLoi, KhoXungDot
from ocr import ingest, review
from test_dieu_phoi import _im, _tiep_nhan, ocr_gia
from test_ocr_dot import _pdf_trang
from test_review_roundtrip import _row

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'


@pytest.fixture
def kg(tmp_path, monkeypatch):
    """Drive giả có địa bàn t/p + _he_thong chia cho An và Bình, Sheets giả dựng bảng từ nội dung Drive giả; kho.mo_kho_bang → An."""
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))   # không luồng nhịp tim, không chờ
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        fid = kk.dam_bao_diem_vao(p).id
        for email in (AN, BINH):
            mc.chia_se(fid, email, 'writer')
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(may='MAY_A', email=AN):
        k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=f'job_{may}'), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo())
    return SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk)


def _ten(k, p, de_quy=False):
    return sorted(x.duong_dan[len(p) + 1:] for x in k.liet_ke(p, de_quy=de_quy) if not de_quy or x.kieu != dd.THU_MUC)


# ---------------------------------------------------------------- liệt kê, sắp xếp
def test_liet_ke_ca_cay_moi_tang_mot_truy_van(kg):
    k, _ = kg.mo()
    for i in range(45):
        k.ghi_bytes(f'{DB}/x/bo/HS{i:02d}/a.pdf', b'%PDF')
    k.ghi_bytes(f'{DB}/x/bo/le.pdf', b'%PDF')
    k.thong_tin(f'{DB}/x')                                                      # thư mục gốc đã biết ID
    goi, goc_list = [], k.dr.files_list
    k.dr.files_list = lambda q, *a, **kw: goi.append(q) or goc_list(q, *a, **kw)
    ds = [x.duong_dan[len(DB) + 3:] for x in k.liet_ke(f'{DB}/x', de_quy=True)]
    assert ds[:4] == ['bo', 'bo/HS00', 'bo/HS00/a.pdf', 'bo/HS01'] and ds[-1] == 'bo/le.pdf' and len(ds) == 1 + 45 * 2 + 1
    assert len(goi) == 4 and ' or ' in goi[2]                  # x, bo, 45 thư mục hồ sơ chia 40 + 5 — không phải 47 truy vấn


def test_sap_xep_tren_kho_giong_tren_may_giu_id(kg, tmp_path):
    k, _ = kg.mo()
    goc = f'{DB}/dau_vao/ho_so_quet'
    files = {'bo/N 1-GCN.pdf': b'%PDF a', 'bo/N 1-GT.pdf': b'%PDF b', 'P 2-GT.pdf': b'%PDF c', 'bo/ghi chu.pdf': b'x',
             'bo/N 760003/N 760003-GCN.pdf': b'%PDF d', 'bo/N 760003/N 760004-GT.pdf': b'%PDF e',      # N 760004 để nhầm thư mục
             'bo/N 9/N 9-GCN.pdf': b'%PDF f', 'bo/N 9-GCN.pdf': b'%PDF f',                            # đã có bản cùng nội dung
             'bo/Q 5/Q 5-GT.pdf': b'%PDF g', 'bo/Q 5-GT.pdf': b'%PDF khac'}                           # trùng tên khác nội dung
    may = tmp_path / 'may'
    for rel, nd in files.items():
        (may / rel).parent.mkdir(parents=True, exist_ok=True)
        (may / rel).write_bytes(nd)
        k.ghi_bytes(f'{goc}/{rel}', nd)
    id_n1 = k.thong_tin(f'{goc}/bo/N 1-GCN.pdf').id
    kq = kho_sap_xep.sap_xep_cay(k, goc)
    assert kq == ingest.sap_xep_cay(may)                                        # cùng kế hoạch, cùng ghi chú
    assert _ten(k, goc, de_quy=True) == sorted(p.relative_to(may).as_posix() for p in may.rglob('*') if p.is_file())
    kq = {r: (sub, note) for r, sub, note in kq}
    assert kq['bo/N 9-GCN.pdf'][1].startswith('đã có file cùng nội dung') and 'KHÁC nội dung' in kq['bo/Q 5-GT.pdf'][1]
    assert kq['bo/N 760003/N 760004-GT.pdf'] == ('bo/N 760004', '') and kq['bo/ghi chu.pdf'][0] is None
    assert k.thong_tin(f'{goc}/bo/N 1/N 1-GCN.pdf').id == id_n1                 # dời trên Drive, giữ ID, không tải lại
    assert [r for r in kho_sap_xep.sap_xep_cay(k, goc) if r[1] and not r[2]] == []          # chạy lại: không dời gì


def test_buoc0_sap_xep_trong_bo_chay_doi_tren_kho(kg, dia_ban_tam, monkeypatch):
    kt = load_script('0_kiem_tra.py')
    k, _ = kg.mo()
    src = dia_ban_tam.DIA_BAN_DIR / 'dau_vao' / 'ho_so_quet' / 'bo'                   # bản bộ chạy kéo về vùng tạm
    for ten in ('HS1-GCN.pdf', 'HS2-GT.pdf'):
        (src / ten).parent.mkdir(parents=True, exist_ok=True)
        (src / ten).write_bytes(f'%PDF {ten}'.encode())
        k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo/{ten}', f'%PDF {ten}'.encode())
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    out = []
    kt.sap_xep(lambda muc, s: out.append((muc, s)), str(src))
    assert ('✓', 'HS1-GCN.pdf → HS1/') in out and out[-1][1].endswith('dời ngay trên kho Drive (t/p/dau_vao/ho_so_quet/bo)')
    assert _ten(k, f'{DB}/dau_vao/ho_so_quet/bo', de_quy=True) == ['HS1/HS1-GCN.pdf', 'HS2/HS2-GT.pdf']
    assert (src / 'HS1' / 'HS1-GCN.pdf').exists()                                        # bản trên máy theo cùng kế hoạch
    (src / 'HS3-GCN.pdf').write_bytes(b'%PDF 3')
    k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo/HS3-GCN.pdf', b'%PDF 3')
    assert khoa.gianh_khoa(kg.mo('MAY_B', BINH)[0], f'{DB}:sap_xep_dau_vao/ho_so_quet/bo', cho=0) is not None
    out.clear()
    kt.sap_xep(lambda muc, s: out.append((muc, s)), str(src))                            # máy khác đang sắp cùng bộ
    assert out[0][0] == '✗' and 'Đang có người giữ' in out[0][1] and k.thong_tin(f'{DB}/dau_vao/ho_so_quet/bo/HS3-GCN.pdf')


def _tai_qua_web(kg, k, thu_muc, ten, nd):
    """Như tài khoản kho kéo thả cả thư mục <Mã>/ lên web Drive: thư mục + file không có thuộc tính của app."""
    web = kg.mc.ket_noi(KHO)
    d = web.tao_thu_muc(dd.ten(thu_muc), k.thong_tin(dd.cha(thu_muc)).id)
    web.tai_len(nd, {'name': ten, 'parents': [d['id']]})


def test_sap_xep_tren_kho_cho_khi_co_nguoi_dang_tai_len(kg):
    """29/10/2026: tài khoản kho tải cả cây <Mã>/ lên qua web đúng lúc Bước 0 sắp — file Bước 0 dời vào <Mã>/ và file họ tải rơi vào
    cùng thư mục thành hai bản cùng tên. Cây vừa có mục tạo ngoài app máy này → chưa sắp, nói rõ ai tải và chờ tới khi nào."""
    k, _ = kg.mo()
    goc = f'{DB}/dau_vao/ho_so_quet'
    k.ghi_bytes(f'{goc}/A 1-GCN.pdf', b'%PDF roi a')                              # app máy này vừa tải: không chặn
    k.ghi_bytes(f'{goc}/B 2-GCN.pdf', b'%PDF roi b')
    _tai_qua_web(kg, k, f'{goc}/A 1', 'A 1-GCN.pdf', b'%PDF web a')
    with pytest.raises(KhoXungDot, match=r'2 file/thư mục .* vừa được tải lên \(mới nhất A 1-GCN.pdf lúc .*kho.gtdd@gmail.com qua web'):
        kho_sap_xep.sap_xep_cay(k, goc)
    assert _ten(k, goc, de_quy=True) == ['A 1-GCN.pdf', 'A 1/A 1-GCN.pdf', 'B 2-GCN.pdf']        # chưa dời gì
    kg.mc.tien_gio(kho_sap_xep.VUA_TAI_LEN + 1)                                    # tải xong đã lâu
    kq = {r: (sub, note) for r, sub, note in kho_sap_xep.sap_xep_cay(k, goc)}
    assert 'KHÁC nội dung' in kq['A 1-GCN.pdf'][1] and kq['B 2-GCN.pdf'] == ('B 2', '')
    kg.mo('MAY_B', BINH)[0].ghi_bytes(f'{goc}/C 3-GCN.pdf', b'%PDF c')             # app máy khác vừa tải lên: cũng chờ
    with pytest.raises(KhoXungDot, match=r'mới nhất C 3-GCN.pdf lúc .*binh@gmail.com, máy MAY_B'):
        kho_sap_xep.sap_xep_cay(k, goc)


def test_sap_xep_tren_kho_dung_khi_dich_xuat_hien_giua_luc_doi(kg, monkeypatch):
    k, _ = kg.mo()
    goc = f'{DB}/dau_vao/ho_so_quet'
    for ten in ('A 1-GCN.pdf', 'B 2-GCN.pdf', 'C 3-GCN.pdf'):
        k.ghi_bytes(f'{goc}/{ten}', f'%PDF {ten}'.encode())
    goc_di_chuyen = k.di_chuyen

    def chen(cu, moi, **kw):                                                       # web tải đúng đích ngay trước lần dời thứ hai
        if dd.ten(moi) == 'B 2-GCN.pdf':
            _tai_qua_web(kg, k, dd.cha(moi), 'B 2-GCN.pdf', b'%PDF web b')
        return goc_di_chuyen(cu, moi, **kw)
    monkeypatch.setattr(k, 'di_chuyen', chen)
    with pytest.raises(KhoXungDot, match=r'Dừng sắp xếp sau 1/3 file đã dời: Đã có .*B 2/B 2-GCN.pdf trên kho'):
        kho_sap_xep.sap_xep_cay(k, goc)
    assert _ten(k, goc, de_quy=True) == ['A 1/A 1-GCN.pdf', 'B 2-GCN.pdf', 'B 2/B 2-GCN.pdf', 'C 3-GCN.pdf']   # C 3 chưa dời


def test_buoc0_bao_file_thu_muc_trung_ten_tren_kho(kg, dia_ban_tam, monkeypatch):
    """Drive cho trùng tên trong một thư mục, app chỉ đọc bản tạo sớm nhất (Kho.trung) — Bước 0 mục [3] trong bộ chạy báo ⚠, kể cả
    thư mục trùng tên (file trong bản tạo sau bị bỏ qua). 29/10/2026 sắp xếp đụng lượt tải lên web để lại 5 file như vậy."""
    kt = load_script('0_kiem_tra.py')
    k, _ = kg.mo()
    goc = f'{DB}/dau_vao/ho_so_quet/bo'
    src = dia_ban_tam.DIA_BAN_DIR / 'dau_vao' / 'ho_so_quet' / 'bo'                   # bản bộ chạy kéo về vùng tạm
    for rel in ('HS1/HS1-GCN.pdf', 'HS2/HS2-GT.pdf'):
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_bytes(b'%PDF')
        k.ghi_bytes(f'{goc}/{rel}', b'%PDF')
    web = kg.mc.ket_noi(KHO)
    web.tai_len(b'%PDF cu', {'name': 'HS1-GCN.pdf', 'parents': [k.thong_tin(f'{goc}/HS1').id]})
    web.tao_thu_muc('HS2', k.thong_tin(goc).id)
    out = []
    kt.check_incoming(lambda muc, s: out.append((muc, s)), str(src))                    # ngoài bộ chạy: không hỏi kho
    assert not [s for _, s in out if 'trùng tên' in s]
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    out.clear()
    kt.check_incoming(lambda muc, s: out.append((muc, s)), str(src))
    trung = [(muc, s) for muc, s in out if 'trùng tên' in s]
    assert len(trung) == 1 and trung[0][0] == '⚠' and trung[0][1].startswith('2 file/thư mục trùng tên trong cùng thư mục')
    assert trung[0][1].endswith(': HS1/HS1-GCN.pdf, HS2')

    def hong(*a, **kw):
        raise KhoLoi('Drive không phản hồi')
    monkeypatch.setattr(kho, 'mo_kho_bang', hong)
    out.clear()
    kt.check_incoming(lambda muc, s: out.append((muc, s)), str(src))                    # không kiểm được: chỉ ⚠, Bước 0 chạy tiếp
    assert ('⚠', 'Không kiểm được file trùng tên trên kho: Drive không phản hồi') in out


# ---------------------------------------------------------------- --ghi-de trên kho
def _phien_cu(k, b, ma='p1'):
    """Phiên đã OCR một máy trên kho: ho_so, manifest, tong_ket, bảng rà soát + bảng mới, báo cáo, log; phan_loai của Bước 1."""
    g = f'{DB}/dot/{ma}'
    for p, nd in {'ho_so/HS1/HS1-GCN.pdf': b'%PDF', 'ho_so/HS1/HS1.json': b'{}', 'manifest.json': b'{"files": []}',
                  'tong_ket.json': b'{}', 'bao_cao/BaoCao.xlsx': b'xlsx', 'log/x.json': b'{}', 'phan_loai/phan_loai.json': b'{}'}.items():
        k.ghi_bytes(f'{g}/{p}', nd)
    for ten in ('ra_soat.xlsx', 'ra_soat_moi_20261026_100000.xlsx'):
        review.tao_ra_soat_sheets(b, k.tao_sheet(f'{g}/{ten}').id, [], [], {})


def test_ghi_de_tren_kho_doi_ket_qua_cu_giu_id(kg):
    k, b = kg.mo()
    _phien_cu(k, b)
    truoc = {dd.ten(x.duong_dan): x.id for x in k.liet_ke(f'{DB}/dot/p1')}
    cu_dir, da = dieu_phoi.chuyen_ket_qua_cu(k, dieu_phoi.Phien(DB, 'p1'), luc='20261026_230000')
    assert cu_dir == f'{DB}/dot/p1/_cu_20261026_230000' and sorted(da) == [
        'bao_cao', 'ho_so', 'log', 'manifest.json', 'ra_soat.xlsx', 'ra_soat_moi_20261026_100000.xlsx', 'tong_ket.json']
    assert _ten(k, f'{DB}/dot/p1') == ['_cu_20261026_230000', 'phan_loai']             # Bước 1 không đụng
    cu = {dd.ten(x.duong_dan): x for x in k.liet_ke(cu_dir)}
    rs = cu['ra_soat (cũ 20261026_230000).xlsx']
    assert rs.id == truoc['ra_soat.xlsx'] and rs.ten_drive == 'ra_soat (cũ 20261026_230000)' and cu['ho_so'].id == truoc['ho_so']
    assert k.thong_tin(f'{cu_dir}/ho_so/HS1/HS1.json') is not None and 'bao_cao' in cu
    assert dieu_phoi.chuyen_ket_qua_cu(k, dieu_phoi.Phien(DB, 'p1'))[1] == []           # không còn gì để dời


def test_ghi_de_tu_choi_khi_may_khac_dang_ocr_va_doi_nguoc_khi_loi(kg, monkeypatch):
    k, b = kg.mo()
    _phien_cu(k, b)
    ph = dieu_phoi.Phien(DB, 'p1')
    kb = kg.mo('MAY_B', BINH)[0]
    giu = khoa.gianh_khoa(kb, ph.khoa_hs('HS1'), cho=0)
    with pytest.raises(KhoLoi, match='HS1 — MAY_B'):
        dieu_phoi.chuyen_ket_qua_cu(k, ph)
    khoa.tra_khoa(kb, giu)
    truoc = _ten(k, ph.goc)
    goc_di_chuyen, dem = k.di_chuyen, []

    def hong(cu, moi, **kw):
        dem.append(moi)
        if len(dem) == 3:
            raise KhoLoi('Drive 500')
        return goc_di_chuyen(cu, moi, **kw)
    monkeypatch.setattr(k, 'di_chuyen', hong)
    with pytest.raises(KhoLoi, match='đã dời 2 mục kia về chỗ cũ'):
        dieu_phoi.chuyen_ket_qua_cu(k, ph, luc='20261026_230000')
    assert [x for x in _ten(k, ph.goc) if not x.startswith('_cu_')] == truoc and not k.liet_ke(f'{ph.goc}/_cu_20261026_230000')


def test_buoc4_ghi_de_va_sap_xep_nguon_tren_kho_qua_script(kg, dia_ban_tam, monkeypatch, capsys):
    b4 = load_script('4_ocr_processor.py')
    k, b = kg.mo()
    _phien_cu(k, b)
    _phien_cu(k, b, 'p2')
    td = dia_ban_tam.thu_muc_dot('p1')
    td['DOT'].mkdir(parents=True)
    (td['DOT'] / 'manifest.json').write_text('{"files": []}', encoding='utf-8')            # bộ chạy đã kéo manifest về
    src = dia_ban_tam.DIA_BAN_DIR / 'dau_vao' / 'ho_so_quet' / 'bo'
    src.mkdir(parents=True)
    _pdf_trang(src / 'HS9-GCN.pdf')
    k.tai_len(src / 'HS9-GCN.pdf', f'{DB}/dau_vao/ho_so_quet/bo/HS9-GCN.pdf')
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    monkeypatch.setattr(b4, 'process_ho_so', lambda ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract': ocr_gia(out_dir)(ma))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng
    ra_soat_cu = k.thong_tin(f'{DB}/dot/p1/ra_soat.xlsx').id

    def chay(dot, *tham_so):
        monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', dot, '--dia-ban', DB, '--engine', 'llm', *tham_so])
        b4.main()
        return capsys.readouterr().out
    with pytest.raises(SystemExit, match='Đã có kết quả OCR'):
        chay('p1', '--source', str(src))
    out = chay('p1', '--source', str(src), '--ghi-de')
    assert '--ghi-de: kết quả OCR cũ trên kho (' in out and 'HOÀN THÀNH OCR' in out and '(dời ngay trên kho Drive' in out
    assert _ten(k, f'{DB}/dau_vao/ho_so_quet/bo', de_quy=True) == ['HS9/HS9-GCN.pdf']        # nguồn sắp ngay trên kho
    assert [x for x in _ten(k, f'{DB}/dot/p1') if x.startswith('_cu_')] and k.thong_tin(f'{DB}/dot/p1/ra_soat.xlsx').id != ra_soat_cu
    assert json.loads((td['DOT'] / 'manifest.json').read_text(encoding='utf-8'))['files'][0]['ma_ho_so'] == 'HS9'
    with pytest.raises(SystemExit, match='chỉ tiep-nhan dọn được kết quả cũ'):
        chay('p2', '--che-do', 'ocr', '--ghi-de')
    out = chay('p2', '--che-do', 'tiep-nhan', '--source', str(src), '--ghi-de')         # tiếp nhận lại phiên nhiều máy từ đầu
    assert 'ĐÃ TIẾP NHẬN 1 hồ sơ' in out and [x for x in _ten(k, f'{DB}/dot/p2') if x.startswith('_cu_')]


# ---------------------------------------------------------------- bảng TRANG_THAI
def test_trang_thai_bo_chay_ghi_sau_moi_buoc(kg, capsys):
    import chay_tren_kho
    k, b = kg.mo()
    k.ghi_bytes(f'{DB}/dau_vao/excel/TDP.xlsx', b'excel')

    def buoc1(script, tham_so, vt, dia_ban):
        f = vt.cuc_bo(f'{dia_ban}/dot/p1/phan_loai/phan_loai.json')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('{}', encoding='utf-8')
        return 0
    argv = ['--buoc', '1', '--dot', 'p1', '--dia-ban', DB, '--', '1_process_land_data.py', '--moi', 'kho:dau_vao/excel/TDP.xlsx',
            '--dot', 'p1', '--tdp', 'Bích Động']
    assert chay_tren_kho.main(argv, kho=k, chay=buoc1, sr=kg.ms.ket_noi(AN)) == 0
    assert 'Bảng TRANG_THAI: phiên p1, Bước 1' in capsys.readouterr().out
    dong = trang_thai.doc(k, b, DB)['p1']
    assert dong['TDP'] == 'Bích Động' and dong['Bước 1'].startswith('xong ') and (dong['Máy'], dong['Người']) == ('MAY_A', AN)
    argv2 = ['--buoc', '2', '--dia-ban', DB, '--', '2_gcn_tracker.py', '--input', 'kho:dot/p1/phan_loai/phan_loai.json']   # không --dot
    assert chay_tren_kho.main(argv2, kho=k, chay=lambda *a: 3, sr=kg.ms.ket_noi(AN)) == 3
    dong = trang_thai.doc(k, b, DB)['p1']
    assert dong['Bước 2'].startswith('lỗi (mã 3) ') and dong['Bước 1'].startswith('xong ') and dong['TDP'] == 'Bích Động'
    t = k.thong_tin(trang_thai.duong_dan(DB))
    assert t.kieu == dd.SHEET and t.ten_drive == 'TRANG_THAI' and kg.ms.gia_tri(t.id, trang_thai.TAB)[0][:3] == ['Mã phiên', 'TDP', 'Bước 1']


def test_trang_thai_buoc4_theo_tien_do_tren_kho(kg, b4, tmp_path):
    k, b = _tiep_nhan(kg, ['HS01', 'HS02', 'HS03'])
    ph = dieu_phoi.Phien(DB, 'p1')
    trang_thai.sau_buoc(k, b, DB, 'p1', 4, 0)
    dong = trang_thai.doc(k, b, DB)['p1']
    assert dong['Bước 4'].startswith('đã tiếp nhận ') and (dong['Số hồ sơ'], dong['Hồ sơ xong']) == (3, 0)
    assert dong['Bảng rà soát'] == f'https://docs.google.com/spreadsheets/d/{dieu_phoi.bang_ra_soat(k, ph).file_id}/edit'
    _, _, groups = dieu_phoi.doc_manifest(k, ph)
    ref = dieu_phoi.bang_ra_soat(k, ph)
    assert dieu_phoi.lam_mot_ho_so(k, b, ph, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im) == 'xong'
    trang_thai.sau_buoc(k, b, DB, 'p1', 4, 1)
    dong = trang_thai.doc(k, b, DB)['p1']
    assert dong['Bước 4'].startswith('OCR 1/3, lần chạy cuối lỗi (mã 1) ') and dong['Hồ sơ xong'] == 1
    dieu_phoi.vong_nhan_viec([(k, b)], ph, groups, ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im)
    dieu_phoi.tong_hop(k, b, ph, functools.partial(b4.tong_ket, 'p1'), in_ra=_im)
    trang_thai.sau_buoc(k, b, DB, 'p1', 4, 0)
    dong = trang_thai.doc(k, b, DB)
    assert list(dong) == ['p1'] and dong['p1']['Bước 4'].startswith('xong ') and dong['p1']['Hồ sơ xong'] == 3


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


def test_trang_thai_hai_may_tao_cung_luc_mot_bang(kg):
    ka, ba = kg.mo()
    kb, bb = kg.mo('MAY_B', BINH)
    kg.mc.tre_chi_muc = True                                  # tìm kiếm chậm: máy A chưa thấy bảng máy B vừa tạo
    ref_b = trang_thai.mo(kb, bb, DB, cho=0)
    ref_a = trang_thai.mo(ka, ba, DB, cho=1, ngu=lambda _s: kg.mc.lap_chi_muc())
    assert ref_a == ref_b
    ten = [f for f in kg.mc.files.values() if f['name'] == 'TRANG_THAI']
    assert len([f for f in ten if not f['trashed']]) == 1 and len(ten) == 2           # bản thua của A vào thùng rác
    assert trang_thai.phien_tu_tham_so(['--input', 'kho:dot/p 7/phan_loai/x.xlsx']) == 'p 7' and not trang_thai.phien_tu_tham_so(['-x'])


# ---------------------------------------------------------------- tinh_trang đọc từ kho
def _du_lieu(root):
    """Cây địa bàn t/p trên máy: Excel, hồ sơ quét, phiên Excel dot1 (Bước 1–3), phiên OCR p9 đã có báo cáo đạt."""
    config.tao_dia_ban('t', 'p', root=root)
    d = config.duong_dan(root, 't/p')
    (d['INPUT_EXCEL'] / 'to_a.xlsx').write_bytes(b'')
    (d['INPUT_HO_SO'] / 'bo' / 'HS1').mkdir(parents=True)
    (d['INPUT_HO_SO'] / 'bo' / 'HS1' / 'HS1-GCN.pdf').write_bytes(b'%PDF')
    (d['INPUT_HO_SO'] / 'bo' / 'x.zip').write_bytes(b'PK')
    t1 = config.thu_muc_dot('dot1', d['DOT_DIR'])
    t1['PHAN_LOAI'].mkdir(parents=True)
    openpyxl.Workbook().save(t1['PHAN_LOAI'] / 'PHAN_LOAI_DAT.xlsx')
    (t1['PHAN_LOAI'] / 'phan_loai.json').write_text(json.dumps({
        'buoc': {'gop': {'sau_gop': 10}, 'thu_hoi': {'loai': 1}, 'ubnd': {'tach': 2}, 'da_xu_ly': {'loai': 3},
                 'phan_loai': {'Đất ở': {'tong': 4, 'co_chu': 3, 'chua_co_chu': 1}}},
        'ket_qua': {'tong_hop': 4, 'can_ra_soat': 0}}), encoding='utf-8')
    (t1['BIEU_MAU'] / 'dat_o').mkdir(parents=True)
    (t1['BIEU_MAU'] / 'dat_o' / 'a.docx').write_bytes(b'docx')
    (t1['BIEU_MAU'] / '_xlsx_cu').mkdir()                                     # bảng xlsx cũ dời ra khi đẩy thành Sheet
    (t1['BIEU_MAU'] / '_xlsx_cu' / 'LY_DO_CHUA_TAO_dot1_20261026.xlsx').write_bytes(b'xlsx')
    wb = openpyxl.Workbook()
    wb.active.append(['Mã tờ-thửa', 'Lý do chưa tạo'])
    wb.active.append(['1_1', 'Thiếu CCCD: chủ A'])
    wb.save(t1['BIEU_MAU'] / 'LY_DO_CHUA_TAO_dot1.xlsx')
    d['THEO_DOI_DIR'].mkdir(parents=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    ws.append(['STT', 'Mã tờ-thửa', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Đồng sử dụng', 'Chủ sử dụng xác minh', 'Số CCCD', 'Địa chỉ thường trú'])
    ws.append([1, '1_1', 'Chưa xác minh', 'Chưa xác minh', 'Chưa rõ', None, None, None])
    ws.append([2, '1_2', 'Đã xác minh', 'Chưa cấp', 'Không', 'Nguyễn Văn A', '012345678901', 'Thôn X'])
    wb.create_sheet('Xung đột nguồn').append(['Mã tờ-thửa'])
    wb.save(d['THEO_DOI_DIR'] / 'THEO_DOI_GCN.xlsx')
    t9 = config.thu_muc_dot('p9', d['DOT_DIR'])
    t9['DOT'].mkdir(parents=True)
    t9['TONG_KET'].write_text(json.dumps({'ho_so': 2, 'trang_ok': 3, 'dong_sau_tach': 2, 'du_CDIJ': 1}), encoding='utf-8')
    t9['MANIFEST'].write_text(json.dumps({'files': ingest.manifest_to_dicts(
        [ingest.ManifestEntry(ten_file=f'{m}-GCN.pdf', duong_dan=f'{m}/{m}-GCN.pdf', ma_ho_so=m, loai='GCN', trang_thai='ok') for m in ('HS1', 'HS2')]
        + [ingest.ManifestEntry(ten_file='x.txt', duong_dan='_bo_qua/x.txt', trang_thai='bo_qua')])}), encoding='utf-8')
    review.write_review(t9['RA_SOAT'], [_row('HS1#1', 'HS1', C='AB 1', H='A'), _row('HS2#1', 'HS2', H='B')], [], {})
    t9['BAO_CAO'].mkdir(parents=True)
    (t9['BAO_CAO'] / 'BaoCao_ThuThap_OCR_x.xlsx').write_bytes(b'xlsx')
    t9['LOG'].mkdir(parents=True)
    (t9['LOG'] / 'BaoCao_ThuThap_OCR_x_kiem.json').write_text(json.dumps({'dong': 2, 'kiem_cong_thuc': {'dat': True, 'loi': []}}),
                                                               encoding='utf-8')
    return d


def _day_cay(k, root):
    """Như các bước đẩy lên kho: bảng thành Google Sheet, còn lại là file."""
    for f in sorted((root / 'data' / 't' / 'p').rglob('*')):
        if f.is_file():
            bang = f.name in ('THEO_DOI_GCN.xlsx', 'PHAN_LOAI_DAT.xlsx') or f.name.startswith(('ra_soat', 'LY_DO_CHUA_TAO'))
            k.tai_len(f, f.relative_to(root / 'data').as_posix(), kieu=dd.SHEET if bang else dd.NHI_PHAN)


def test_tinh_trang_tren_kho_giong_tren_may_va_dung_lai_trang_thai(kg, tmp_path, monkeypatch, capsys):
    tt = load_script('tinh_trang.py')
    root = tmp_path / 'may'
    _du_lieu(root)
    k, b = kg.mo()
    _day_cay(k, root)
    k.tai_len(root / 'data' / 't' / 'p' / 'dot' / 'p9' / 'bao_cao' / 'BaoCao_ThuThap_OCR_x.xlsx',
              f'{DB}/dot/p9/bao_cao/BaoCao_ThuThap_OCR_x_xem.xlsx', kieu=dd.SHEET)          # bản xem không phải báo cáo
    ng = tt.NguonKho(k, b, root, DB)

    def than(s):                                       # bỏ dòng tiêu đề, dòng nguồn (+ ghi chú chế độ kho), giờ
        dong = [x for x in s.split('\n')[2:] if not x.startswith('_Chế độ kho Drive')]
        return re.sub(r'\d\d/\d\d/\d{4} \d\d:\d\d', '<giờ>', '\n'.join(dong))
    tren_may, tren_kho = tt.build(root, DB), tt.build(root, DB, ng)
    assert than(tren_kho) == than(tren_may) and 'Kho Drive (Gmail `an@gmail.com`) — địa bàn `t/p`' in tren_kho
    assert 'TỔNG HỢP **4**' in tren_kho and 'đủ điều kiện làm đơn **1**' in tren_kho and '1 PDF, 1 ZIP' in tren_kho
    assert '`BaoCao_ThuThap_OCR_x.xlsx` (<giờ>): **ĐẠT**' in than(tren_kho) and 'Đơn: dat_o 1;' in tren_kho

    kg_ph = _tiep_nhan(kg, ['HS01', 'HS02'])[0]                                # phiên nhiều máy p1 đang OCR: 1/2 hồ sơ xong
    ph = dieu_phoi.Phien(DB, 'p1')
    _, _, groups = dieu_phoi.doc_manifest(kg_ph, ph)
    dieu_phoi.lam_mot_ho_so(k, b, ph, dieu_phoi.bang_ra_soat(k, ph), 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'),
                            tmp_path / 'A', in_ra=_im)
    kq = {}
    text = tt.build(root, DB, tt.NguonKho(k, b, root, DB), kq)
    assert 'đang OCR nhiều máy: 1/2 hồ sơ xong (chưa tổng hợp)' in text and '`p1`: đang OCR nhiều máy (1/2 hồ sơ xong)' in text
    dong = tt.chi_muc(tt.NguonKho(k, b, root, DB), kq)
    assert dong['dot1']['Bước 1'].startswith('xong ') and dong['dot1']['Bước 3'].startswith('xong ')
    assert dong['p9']['Bước 5'].startswith('đạt ') and dong['p9']['Bước 4'].startswith('xong ') and dong['p9']['Số hồ sơ'] == 2
    assert dong['p1']['Bước 4'].startswith('OCR 1/2 ') and dong['p1']['Hồ sơ xong'] == 1

    monkeypatch.setattr(kho, 'che_do', lambda: 'drive')                        # main(): chế độ kho, dựng lại TRANG_THAI, ghi báo cáo lên kho
    monkeypatch.setattr(sys, 'argv', ['tinh_trang.py', '--root', str(root), '--dia-ban', DB, '--dung-lai-chi-muc'])
    tt.main()
    out = capsys.readouterr().out
    assert 'Đã dựng lại bảng TRANG_THAI của t/p: 3 phiên' in out and 'Đã ghi lên kho: _he_thong/tinh_trang/TINH_TRANG_' in out
    assert sorted(trang_thai.doc(k, b, DB)) == ['dot1', 'p1', 'p9']
    assert [dd.ten(x.duong_dan)[:12] for x in k.liet_ke('_he_thong/tinh_trang')] == ['TINH_TRANG_2']
    monkeypatch.setattr(kho, 'che_do', lambda: 'local')
    monkeypatch.setattr(sys, 'argv', ['tinh_trang.py', '--root', str(root), '--dia-ban', DB, '--dung-lai-chi-muc'])
    with pytest.raises(SystemExit, match='chỉ dùng ở chế độ kho Drive'):
        tt.main()
