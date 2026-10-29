"""Giao diện ở chế độ kho Drive (giai đoạn 5) trên Drive + Sheets giả: danh sách lấy từ kho (Excel, nguồn hồ sơ quét, phiên, bảng rà
soát) thành đường dẫn ảo mà commands.build_argv đổi ra kho:…, tải file lên kho, "Sẵn sàng?" trên kho, lệnh Bước 4 nhiều máy, bảng điều
phối, khối Kho Drive ở thanh bên và trang Chạy bước chế độ kho (AppTest: OCR chế độ Tham gia, tiến độ theo pha của bộ chạy, ⬇ Tải về
kết quả)."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
import kho
from kho import bang as B, dieu_phoi, dung_luong, khoa, xac_thuc
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoChuaDangNhap
from ocr import review

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import commands, kho_ui, paths, tien_trinh  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'
THANH_BEN = f'''
import sys
sys.path.insert(0, r"{ROOT / 'ui'}")
from core import kho_ui


class _Runner:
    def is_running(self):
        return False


kho_ui.ve_thanh_ben(_Runner())
'''


@pytest.fixture
def kg(dia_ban_tam, tmp_path, monkeypatch):
    """Chế độ kho trên địa bàn tạm t/p: Drive giả có t/p + _he_thong chia cho An, Bình; kho_ui.ket_noi → An (máy MAY_A)."""
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        fid = kk.dam_bao_diem_vao(p).id
        for email in (AN, BINH):
            mc.chia_se(fid, email, 'writer')
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(may='MAY_A', email=AN):
        k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec='giao_dien'), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
    kn = mo()
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: kn)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo())
    kho_ui.lam_moi()
    yield SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk, k=kn[0], b=kn[1])
    kho_ui.lam_moi()


def test_excel_tren_kho_tai_len_chon_va_lenh(kg):
    assert paths.list_raw_excel() == []
    kq = kho_ui.tai_len_excel([('TDP Bích Động.xlsx', b'excel 1'), ('TDP B.xlsx', b'excel 2')])
    assert [d for _, d, _ in kq] == [f'{DB}/dau_vao/excel/TDP Bích Động.xlsx', f'{DB}/dau_vao/excel/TDP B.xlsx']
    ds = paths.list_raw_excel()
    assert [p.name for p in ds] == ['TDP B.xlsx', 'TDP Bích Động.xlsx'] and not ds[0].exists()      # đường dẫn ảo trong data/
    assert kho_ui.tai_len_excel([('TDP B.xlsx', b'khac')])[0][2].startswith('đã có file cùng tên')
    assert kg.k.doc_bytes(f'{DB}/dau_vao/excel/TDP B.xlsx') == b'excel 2'                            # không đè
    script, args, _ = commands.build_argv(1, {'run_id': 'p1', 'moi': str(ds[1]), 'tdp': 'Bích Động'})
    assert script == 'chay_tren_kho.py' and 'kho:dau_vao/excel/TDP Bích Động.xlsx' in args


def test_trang_chay_buoc_excel_che_do_kho(kg):
    """Trang Chạy bước Excel chế độ kho: chưa có Excel → khung tải lên, nhắc tải lên kho (không chỉ thư mục trên máy); có rồi → ô chọn
    ghi đường dẫn trên kho."""
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any(w.value.startswith('Chưa có Excel trong `dau_vao/excel/` trên kho') for w in at.warning)
    assert any(e.label.startswith('⬆ Tải Excel TDP') for e in at.expander)
    kho_ui.tai_len_excel([('TDP A.xlsx', b'x')])
    at.run()
    assert not at.exception, at.exception
    assert not any('Chưa có Excel' in w.value for w in at.warning)
    assert any(c.value == '☁ `kho:dau_vao/excel/TDP A.xlsx`' for c in at.caption), [c.value for c in at.caption]


def test_ho_so_quet_tren_kho_tai_len_nguon_va_dem_pdf(kg):
    kq = {t: (d, g) for t, d, g in kho_ui.tai_len_ho_so('bo1', [
        ('HS1-GCN.pdf', b'%PDF 1'), ('HS1-GT.pdf', b'%PDF 2'), ('HS2-GCN.pdf', b'%PDF 3'), ('ghi chu.pdf', b'x'), ('hong.zip', b'PK'),
        ('a.txt', b'')])}
    assert kq['HS1-GCN.pdf'][0] == f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf'                 # vào thẳng <đơn vị>/<Mã>/
    assert kq['hong.zip'][0] is None and 'ZIP hỏng' in kq['hong.zip'][1] and kq['a.txt'] == (None, 'chỉ nhận PDF hoặc ZIP')
    assert kq['ghi chu.pdf'][0] is None and 'cú pháp' in kq['ghi chu.pdf'][1]
    kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo2.zip', b'PK')                                     # ZIP đặt thẳng trên kho (web)
    kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/HS9/HS9-GCN.pdf', b'%PDF 9')                         # thư mục của một hồ sơ: không phải bộ
    kho_ui.lam_moi()
    inc = paths.config.INPUT_HO_SO
    assert paths.list_incoming_sources() == [inc, inc / 'bo1', inc / 'bo2.zip']
    assert [paths.la_thu_muc(p) for p in paths.list_incoming_sources()] == [True, True, False]
    assert (tien_trinh.dem_pdf(inc / 'bo1'), tien_trinh.dem_pdf(inc), tien_trinh.dem_pdf(inc / 'bo2.zip')) == (3, 4, 0)
    with pytest.raises(ValueError):
        kho_ui.tai_len_ho_so('a:b', [('HS1-GCN.pdf', b'x')])


def test_phien_tren_kho_trang_thai_bang_ra_soat_it_truy_van(kg, monkeypatch):
    k, b, g = kg.k, kg.b, f'{DB}/dot'
    k.ghi_bytes(f'{g}/p1/phan_loai/PHAN_LOAI_DAT.xlsx', b'x')
    k.ghi_bytes(f'{g}/p1/phan_loai/phan_loai.json', json.dumps({'tdp': 'Bích Động'}).encode())
    k.ghi_bytes(f'{g}/p1/bieu_mau/dat_o/a.docx', b'docx')
    k.ghi_bytes(f'{g}/p2/manifest.json', b'{}')
    for p in ('manifest.json', 'tong_ket.json', 'bao_cao/BaoCao.xlsx'):
        k.ghi_bytes(f'{g}/p3/{p}', b'{}')
    review.tao_ra_soat_sheets(b, k.tao_sheet(f'{g}/p3/ra_soat.xlsx').id, [], [], {})
    kg.mc.tien_gio(5)
    review.tao_ra_soat_sheets(b, k.tao_sheet(f'{g}/p3/ra_soat_moi_20261027_090000.xlsx').id, [], [], {})
    k.ghi_bytes(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx', b'so')
    goi, goc = [], k.dr.files_list
    monkeypatch.setattr(k.dr, 'files_list', lambda q, *a, **kw: goi.append(q) or goc(q, *a, **kw))
    dot = dict(paths.list_dot())
    assert set(dot) == {'p1', 'p2', 'p3'} and dot['p1']['phan_loai'] and dot['p1']['tdp'] == 'Bích Động'
    assert (dot['p2']['ocr'], dot['p2']['ocr_xong'], dot['p3']['ocr_xong']) == (True, False, True)
    assert len(goi) <= 3                                  # dot/, mọi thư mục phiên, các thư mục con cần — không vài truy vấn mỗi phiên
    assert paths.list_tdp() == {'Bích Động': ['p1']} and dict(paths.list_batches()) == {'p2': False, 'p3': True}
    rs = paths.list_ra_soat('p3')
    assert [p.name for p in rs] == ['ra_soat_moi_20261027_090000.xlsx', 'ra_soat.xlsx'] and not rs[0].is_absolute()
    assert tien_trinh.trang_thai_dot('p1') == {0: None, 1: 'xong', 2: 'xong', 3: 'xong', 4: 'chua', 5: 'chua'}
    assert tien_trinh.trang_thai_dot('p2')[4] == 'dang'
    assert (tien_trinh.trang_thai_dot('p3')[4], tien_trinh.trang_thai_dot('p3')[5]) == ('xong', 'xong')
    _, args, _ = commands.build_argv(5, {'batch_id': 'p3', 'ra_soat': str(rs[0])})
    assert args[args.index('--ra-soat') + 1] == 'ra_soat_moi_20261027_090000.xlsx'           # Bước 5 đọc thẳng Google Sheet theo tên


def test_san_sang_tren_kho_va_loi_kho_khong_vo_trang(kg, monkeypatch):
    from ocr import llm_ocr
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda: [])
    r = commands.readiness(4, 'ocr')
    assert r[0] == (True, f'Kho Drive: đăng nhập {AN}') and any('Chưa có PDF/ZIP' in m for _, m in r) and any('không gọi được model OCR' in m for _, m in r)
    monkeypatch.setattr(paths.config, 'DIA_BAN', 'x/y')
    assert any('chưa được chia sẻ địa bàn x/y' in m for ok, m in commands.readiness(1, 'excel') if not ok)

    def hong():
        raise KhoChuaDangNhap('Máy này chưa đăng nhập Gmail của bạn')
    monkeypatch.setattr(kho_ui, 'ket_noi', hong)
    kho_ui.lam_moi()
    assert paths.list_dot() == [] and 'chưa đăng nhập' in kho_ui.loi_gan_nhat()
    assert commands.readiness(1, 'excel')[0][0] is False


def test_buoc1_tren_kho_canh_bao_ghi_de_phien_da_co(kg, monkeypatch):
    """Chế độ kho: phiên đã có kết quả Bước 1 trên kho → cảnh báo sẽ bị ghi đè (data/ trên máy trống, không kiểm ở đó được). Hỏi thẳng
    kho, không theo danh sách phiên đang nhớ: máy khác vừa chạy Bước 1 phiên đó thì cảnh báo vẫn hiện."""
    monkeypatch.setattr(kho_ui, 'NHO_NGAN_GIAY', 0)
    kho_ui.tai_len_excel([('TDP A.xlsx', b'x')])
    p = {'moi': str(paths.list_raw_excel()[0]), 'tdp': 'A'}

    def canh_bao(ma):
        return [w for w in commands.build_argv(1, {**p, 'run_id': ma})[2] if 'đã có kết quả Bước 1' in w]
    assert canh_bao('p1') == [] and 'p1' not in dict(paths.list_dot())            # danh sách phiên nhớ NHO_GIAY từ đây
    kg.mo('MAY_B', BINH)[0].ghi_bytes(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', b'x')    # máy khác vừa chạy Bước 1 phiên p1
    assert 'p1' not in dict(paths.list_dot())                                     # danh sách còn cũ…
    assert canh_bao('p1') == ['Mã phiên "p1" đã có kết quả Bước 1 trên kho — sẽ bị ghi đè; nên dùng mã mới']    # …cảnh báo vẫn có
    assert canh_bao('p2') == []


def test_lenh_buoc4_nhieu_may(kg):
    src = str(paths.config.INPUT_HO_SO / 'bo1')

    def trong(p):
        _, a, _ = commands.build_argv(4, p)
        return a[a.index('--') + 1:]
    assert trong({'batch_id': 'p1', 'source': src, 'che_do': 'tiep-nhan', 'sap_xep': True}) == [
        '4_ocr_processor.py', '--dot', 'p1', '--source', 'kho:dau_vao/ho_so_quet/bo1', '--che-do', 'tiep-nhan']
    assert trong({'batch_id': 'p1', 'che_do': 'ocr', 'workers': 3, 'engine': 'llm'}) == [
        '4_ocr_processor.py', '--dot', 'p1', '--tham-gia', '--engine', 'llm', '--workers', '3']
    assert trong({'batch_id': 'p1', 'che_do': 'tong-hop', 'cho_phep_thieu': True}) == [
        '4_ocr_processor.py', '--dot', 'p1', '--che-do', 'tong-hop', '--cho-phep-thieu']
    assert '--ghi-de' in trong({'batch_id': 'p1', 'source': src, 'che_do': 'tiep-nhan', 'ghi_de': True})


def _dua_bo_chuan_len(kg):
    """Quản trị đưa bộ chuẩn lên chuan/ (dùng chung cả kho); người làm (An) chỉ được xem."""
    kg.mc.chia_se(kg.kk.dam_bao_diem_vao('chuan').id, AN, 'reader')
    kg.kk.ghi_bytes('chuan/bo_chuan.json', b'{}')
    kho_ui.lam_moi()


def test_cham_diem_tren_kho_kiem_bo_chuan_tren_kho(kg):
    """Chế độ kho: chấm điểm kiểm bộ chuẩn chuan/bo_chuan.json trên kho — bộ chuẩn data/chuan/ trên máy không tính; lệnh bọc qua bộ
    chạy với --buoc danh_gia, kết quả mở trên Drive ở dot/<mã>/danh_gia."""
    p = {'batch_id': 'p1', 'cham_diem': True}
    tren_may = paths.config.BO_CHUAN_JSON
    tren_may.parent.mkdir(parents=True, exist_ok=True)
    tren_may.write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='chuan/bo_chuan.json trên kho'):
        commands.build_argv(4, p)
    assert (True, 'Chưa có bộ chuẩn chuan/bo_chuan.json trên kho (chỉ cần khi chấm điểm)') in commands.readiness(4, 'ocr')
    tren_may.unlink()
    _dua_bo_chuan_len(kg)
    script, args, _ = commands.build_argv(4, p)
    assert script == 'chay_tren_kho.py' and args == ['--buoc', 'danh_gia', '--dot', 'p1', '--', 'danh_gia_ocr.py', '--dot', 'p1']
    assert (True, 'Bộ chuẩn để chấm trên kho: chuan/bo_chuan.json') in commands.readiness(4, 'ocr')
    assert kho_ui.logic(paths.ROOT / commands.ket_qua_duong_dan(4, p)) == f'{DB}/dot/p1/danh_gia'


def test_bang_dieu_phoi(kg, tmp_path, monkeypatch):
    """Xong = dấu đã hoan_tat (thuộc tính ht, dấu cũ thì đọc nội dung một lần); dấu chưa hoan_tat (máy đang dời file / thêm dòng, hoặc
    treo sau khi ghi dấu) và khóa hồ sơ còn sống = đang làm."""
    from test_dieu_phoi import _im, _tiep_nhan, ocr_gia
    k, b = _tiep_nhan(kg, ['HS01', 'HS02', 'HS03', 'HS04', 'HS05'])
    ph = dieu_phoi.Phien(DB, 'p1')
    _, _, groups = dieu_phoi.doc_manifest(k, ph)
    assert dieu_phoi.lam_mot_ho_so(k, b, ph, dieu_phoi.bang_ra_soat(k, ph), 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'),
                                   tmp_path / 'A', in_ra=_im) == 'xong'
    kb = kg.mo('MAY_B', BINH)[0]
    assert khoa.gianh_khoa(kb, ph.khoa_hs('HS02'), cho=0) is not None
    assert dieu_phoi.ghi_dau(kb, ph, 'HS03', {'ma_ho_so': 'HS03', 'may': 'MAY_B', 'hoan_tat': False}, cho=0) is not None  # treo sau dấu
    k.ghi_bytes(ph.dau('HS04'), json.dumps({'ma_ho_so': 'HS04', 'hoan_tat': True}).encode())          # dấu hoàn tất ghi trước khi có ht
    assert [(r['ma'], r['trang_thai'], r['may']) for r in kho_ui.dieu_phoi('p1')] == [
        ('HS01', 'xong', 'MAY_A'), ('HS02', 'dang', 'MAY_B'), ('HS03', 'dang', 'MAY_B'), ('HS04', 'xong', 'MAY_A'), ('HS05', 'chua', '')]
    doc, goc = [], k.dr.doc_noi_dung
    monkeypatch.setattr(k.dr, 'doc_noi_dung', lambda fid, *a, **kw: doc.append(fid) or goc(fid, *a, **kw))
    biet_xong = set()
    for _ in range(2):
        dieu_phoi.bang_dieu_phoi(k, ph, groups, biet_xong)
    assert len(doc) == 3                     # HS01 có ht: không đọc; HS03 chưa hoan_tat: đọc mỗi lần; HS04 dấu cũ: đọc một lần rồi nhớ
    import calendar
    import time
    from trang.chay_buoc import _gio_may                                                             # cột Lúc: giờ máy, không UTC
    assert _gio_may('2026-10-27T01:15:30.000Z') == time.strftime('%H:%M', time.localtime(calendar.timegm((2026, 10, 27, 1, 15, 30))))
    assert _gio_may('') == _gio_may(None) == _gio_may('sai') == ''


def test_thanh_ben_kho(kg, monkeypatch):
    tt = kho_ui.tom_tat()
    assert (tt['email'], tt['kho'], tt['khoa'], tt['vung_tam']) == (AN, None, [], [])
    kg.k.ghi_bytes(f'{DB}/x.json', b'{}')                                                           # file của An chờ kho nhận
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=85, trong_drive=80, thung_rac=0))
    assert khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0) is not None
    kho_ui.lam_moi()
    tt = kho_ui.tom_tat()
    assert tt['kho'].da_dung == 85 and tt['cho_chuyen'] >= 1 and [x.ten for x in tt['khoa']] == [f'{DB}:theo_doi']
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any(AN in c.value for c in at.caption) and at.button(key='kho_dang_xuat').proto.icon == ':material/logout:'
    assert any('Kho đã dùng 85%' in w.value for w in at.warning) and any('chờ kho nhận sở hữu' in c.value for c in at.caption)
    next(b for b in at.button if b.label == 'Giải phóng khóa của máy này').click().run()
    assert not at.exception, at.exception
    assert not khoa.khoa_cua_may(kg.k)
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    at.run()
    assert any(b.label == 'Đăng nhập Google' for b in at.button) and any('chưa đăng nhập' in w.value for w in at.warning)


def test_trang_chay_buoc_ocr_che_do_kho_tham_gia(kg, monkeypatch):
    from ocr import llm_ocr
    from test_dieu_phoi import _tiep_nhan
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))                              # máy có 9router
    kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF')])
    _tiep_nhan(kg, ['HS01', 'HS02'])                                                                 # phiên p1 nhiều máy đã tiếp nhận
    kho_ui.lam_moi()
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '2_luong_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any(m.value == f'✅ Kho Drive: đăng nhập {AN}' for m in at.markdown)
    assert any(e.label.startswith('⬆ Tải hồ sơ quét') for e in at.expander)
    nguon = next(s for s in at.selectbox if s.label == 'Hồ sơ quét định OCR')
    assert 'bo1/' in nguon.options and any(c.value.startswith('☁ `kho:dau_vao/ho_so_quet') for c in at.caption)
    at.segmented_control(key='ocr_stage_sel').set_value(4).run()
    che_do = next(r for r in at.radio if r.label == 'Chế độ')
    assert 'Tham gia OCR phiên đang chạy' in che_do.options and 'Tiếp nhận cho nhiều máy' in che_do.options
    che_do.set_value('Tham gia OCR phiên đang chạy').run()
    assert not at.exception, at.exception
    assert any(s.label == 'Phiên nhiều máy đang OCR' and s.value == 'p1' for s in at.selectbox)
    assert any('--tham-gia' in c.value for c in at.caption)
    assert any(m.value.startswith('**Bảng điều phối**') for m in at.markdown) and at.dataframe


ARGV_B3 = ['chay_tren_kho.py', '--buoc', '3', '--dot', 'p1', '--', '3_generate_forms.py', '--run-id', 'p1']


def test_trang_chay_buoc_kho_tien_do_theo_pha(kg, monkeypatch):
    """Đang chạy một bước qua bộ chạy kho: khung tiến độ có dải pha Kéo về → Chạy → Đẩy lên → Kiểm và câu việc bộ chạy đang làm, đọc
    từ dòng mốc [kho] của log — trước đây lúc kéo / đẩy / kiểm trên kho vẫn chỉ hiện pha cuối của script."""
    from core.runner import get_runner
    r = get_runner()
    log = ['[kho] Chạy 3_generate_forms.py trên kho Drive — địa bàn t/p, phiên p1', '[kho] ✓ Giữ khóa: t/p:phien_p1_excel',
           '[kho] ✓ Kéo về 0 file', '[2] Tạo đơn Word cho 3 thửa', '✅ HOÀN THÀNH', '[kho] Script xong, mã thoát 0']
    monkeypatch.setattr(r, 'is_running', lambda: True)
    monkeypatch.setattr(r, 'status', lambda: {'running': True, 'label': 'Bước 3 — Đơn Word', 'argv': ARGV_B3, 'elapsed': '0 phút 9 giây',
                                              'returncode': None, 'log_file': ''})
    for n, cau, dai in ((2, 'kéo đầu vào từ kho về máy', '● Kéo về → ○ Chạy → ○ Đẩy lên → ○ Kiểm'),
                        (4, 'Tạo đơn Word cho 3 thửa', '✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm'),
                        (6, 'đẩy kết quả lên kho', '✓ Kéo về → ✓ Chạy → ● Đẩy lên → ○ Kiểm')):
        monkeypatch.setattr(r, 'tail', lambda so=400, n=n: '\n'.join(log[:n]))
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert [s.label for s in at.status] == [f'Đang chạy Bước 3 — Đơn Word — {cau} — 0 phút 9 giây']
        assert any(c.value == dai for c in at.caption), [c.value for c in at.caption]
        assert any(c.value == 'Tạo đơn Word cho 3 thửa' for c in at.caption) == (n == 4)      # pha của script chỉ hiện lúc đang Chạy
    # Bước 4: thanh i/N của script cũng chỉ vẽ lúc đang Chạy — sang đẩy / kiểm mà vẫn "2 / 2 hồ sơ" thì tưởng xong (góp ý PR #15)
    log4 = ['[kho] Chạy 4_ocr_processor.py trên kho Drive — địa bàn t/p, phiên p1', '[kho] ✓ Kéo về 1 file',
            '[2] Đọc và OCR 2 hồ sơ (2 tiến trình song song)...', '   • [1/2] HS1: GCN 1 file → 1 dòng', '   • [2/2] HS2: GCN 1 file → 1 dòng',
            '[kho] Script xong, mã thoát 0', '[kho] ✓ Đẩy lên: 9 tạo']
    monkeypatch.setattr(r, 'status', lambda: {'running': True, 'label': 'Bước 4 — OCR hồ sơ quét', 'elapsed': '0 phút 9 giây',
                                              'argv': ['chay_tren_kho.py', '--buoc', '4', '--dot', 'p1', '--', '4_ocr_processor.py', '--dot', 'p1'],
                                              'returncode': None, 'log_file': ''})
    for n, thanh in ((4, ['1 / 2 hồ sơ']), (5, ['2 / 2 hồ sơ']), (6, []), (7, [])):
        monkeypatch.setattr(r, 'tail', lambda so=400, n=n: '\n'.join(log4[:n]))
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '2_luong_ocr.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert [p.text for p in at.progress] == thanh, n
        assert ('đẩy kết quả lên kho' in at.status[0].label) == (n == 6) and ('kiểm kết quả trên kho' in at.status[0].label) == (n == 7)


def test_trang_chay_buoc_kho_tai_ve_ket_qua(kg, monkeypatch):
    """Bước 3 xong trên kho: cạnh Mở trên Drive có ⬇ Tải về — vẽ nút không đọc kho; bấm mới đọc, đơn Word của bieu_mau/ nén zip trong
    RAM (Kho.doc_bytes, không ghi đĩa), bỏ đơn cũ _cu_<giờ>/, Google Sheet LY_DO_CHUA_TAO xuất xlsx. Kết quả là một bảng (Bước 1) →
    tải đúng file đó; thư mục báo cáo Bước 5 bỏ bản xem Google Sheet _xem. Dòng kết quả dưới khung (log sau ✅) ghi đường dẫn trên
    kho thay cho thư mục trong vùng tạm đã xóa, giữ số đơn."""
    import io
    import zipfile
    from streamlit.delta_generator import DeltaGenerator
    from core.runner import get_runner
    from kho import vung_tam
    k, g = kg.k, f'{DB}/dot/p1'
    k.ghi_bytes(f'{g}/bieu_mau/dat_o/Nguyễn Văn A.docx', b'don A')
    k.ghi_bytes(f'{g}/bieu_mau/nong_nghiep_co_chu/B.docx', b'don B')
    k.ghi_bytes(f'{g}/bieu_mau/_cu_20261027_090000/dat_o/C.docx', b'don cu')
    k.tao_sheet(f'{g}/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx')
    kg.mc.xuat_sheet = lambda fid: b'xlsx xuat tu sheet'
    doc, goc_doc = [], k.doc_bytes
    monkeypatch.setattr(k, 'doc_bytes', lambda p, *a, **kw: doc.append(p) or goc_doc(p, *a, **kw))
    monkeypatch.setattr(k, 'tai_ve', lambda *a, **kw: pytest.fail('Tải về không được ghi file xuống đĩa'))
    r = get_runner()
    monkeypatch.setattr(r, 'is_running', lambda: False)
    bm = vung_tam.goc_vung_tam() / '20261027_101500_b3_ab12' / 'data' / 't' / 'p' / 'dot' / 'p1' / 'bieu_mau'   # như script in ra
    monkeypatch.setattr(r, 'tail', lambda n=400: f'✅ HOÀN THÀNH\n📁 Đất ở: {bm / "dat_o"} (1 đơn)\n'
                                                 f'📁 NN 1 chủ 1 thửa: {bm / "nong_nghiep_co_chu"} (1 đơn)\n'
                                                 '[kho] ✓ Kiểm trên kho: khớp\n--- kết thúc, mã thoát 0 ---')
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 3 — Đơn Word', 'argv': ARGV_B3, 'elapsed': '0 phút 9 giây',
                                              'returncode': 0, 'log_file': ''})
    nut, goc_nut = [], DeltaGenerator.download_button
    monkeypatch.setattr(DeltaGenerator, 'download_button',
                        lambda self, label, data, **kw: nut.append((label, data, kw)) or goc_nut(self, label, data, **kw))
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
    at.session_state['viec_cuoi'] = {'luong': 'excel', 'stage': 3, 'ket_qua': commands.ket_qua_duong_dan(3, {'run_id': 'p1'}),
                                     'chi_tao_ra_soat': False}
    at.run()
    assert not at.exception, at.exception
    assert any(s.value.endswith(f'Kết quả trên kho: `{g}/bieu_mau`') for s in at.success)
    assert [c.value for c in at.caption if c.value.startswith('📁')] == [f'📁 Đất ở: `{g}/bieu_mau/dat_o` (1 đơn)',
                                                                          f'📁 NN 1 chủ 1 thửa: `{g}/bieu_mau/nong_nghiep_co_chu` (1 đơn)']
    assert [b.proto.label for b in at.get('link_button')] == ['Mở trên Drive']
    (ten, ham), = [(kw['file_name'], data) for label, data, kw in nut if label == '⬇ Tải về']
    assert ten == 'p1_bieu_mau.zip' and doc == []                                          # vẽ trang chưa đọc gì từ kho
    z = zipfile.ZipFile(io.BytesIO(ham()))
    assert sorted(z.namelist()) == ['LY_DO_CHUA_TAO_p1.xlsx', 'dat_o/Nguyễn Văn A.docx', 'nong_nghiep_co_chu/B.docx']
    assert z.read('dat_o/Nguyễn Văn A.docx') == b'don A' and z.read('LY_DO_CHUA_TAO_p1.xlsx') == b'xlsx xuat tu sheet'
    k.tao_sheet(f'{g}/phan_loai/PHAN_LOAI_DAT.xlsx')
    ten, ham = kho_ui.tai_ve(kho_ui.logic(paths.ROOT / commands.ket_qua_duong_dan(1, {'run_id': 'p1'})))
    assert (ten, ham()) == ('PHAN_LOAI_DAT.xlsx', b'xlsx xuat tu sheet')
    k.ghi_bytes(f'{g}/bao_cao/BaoCao_ThuThap_OCR_27-10-2026_09h00.xlsx', b'bao cao')
    k.tao_sheet(f'{g}/bao_cao/BaoCao_ThuThap_OCR_27-10-2026_09h00_xem.xlsx')
    ten, ham = kho_ui.tai_ve(f'{g}/bao_cao')
    assert ten == 'p1_bao_cao.zip' and zipfile.ZipFile(io.BytesIO(ham())).namelist() == ['BaoCao_ThuThap_OCR_27-10-2026_09h00.xlsx']


def test_trang_chay_buoc_ocr_che_do_kho_cham_diem(kg):
    """Bước 4 chế độ "Chấm điểm theo bộ chuẩn" trên kho: chọn phiên đã OCR, lệnh chạy qua bộ chạy --buoc danh_gia, không báo lỗi."""
    from test_dieu_phoi import _tiep_nhan
    _tiep_nhan(kg, ['HS01'])
    _dua_bo_chuan_len(kg)
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '2_luong_ocr.py'), default_timeout=60)
    at.run()
    at.segmented_control(key='ocr_stage_sel').set_value(4).run()
    next(r for r in at.radio if r.label == 'Chế độ').set_value('Chấm điểm theo bộ chuẩn').run()
    assert not at.exception, at.exception
    assert any(s.label == 'Phiên cần chấm' and s.value == 'p1' for s in at.selectbox) and not at.error
    assert any('chay_tren_kho.py --buoc danh_gia --dot p1 -- danh_gia_ocr.py --dot p1' in c.value for c in at.caption)
    assert any(m.value == '✅ Bộ chuẩn để chấm trên kho: chuan/bo_chuan.json' for m in at.markdown)


def test_app_ban_phat_hanh_khong_co_quan_tri(kg, monkeypatch):
    """Bản đóng gói (config.BAN_PHAT_HANH), chế độ kho, kể cả máy có token kho: thanh bên không có mục Quản trị; hộp Thêm địa bàn là
    hộp của thành viên (nút Gửi yêu cầu cho quản trị, ghi tên địa bàn và Gmail) — không lệnh, không nút Tạo trên kho."""
    import streamlit as st
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
    muc, goc = [], st.navigation
    monkeypatch.setattr(st, 'navigation', lambda pages, **kw: muc.append(list(pages)) or goc(pages, **kw))
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert muc and 'Quản trị' not in muc[-1] and muc[-1][-1] == 'Tài liệu'
    at.button(key='dia_ban_them').click().run()
    at.text_input(key='dia_ban_tinh').set_value('Bắc Ninh')
    at.text_input(key='dia_ban_phuong').set_value('Cẩm Lý')
    at.button(key='dia_ban_them').click().run()
    assert not at.exception, at.exception
    assert any('"Bắc Ninh/Cẩm Lý"' in c.value and AN in c.value for c in at.caption)
    assert not at.code and not any(b.key == 'dia_ban_tao' for b in at.button) and any(b.key == 'dia_ban_gui' for b in at.button)


def test_app_kho_hop_them_dia_ban_gui_yeu_cau_quan_tri(kg, monkeypatch):
    """Chế độ kho, máy thành viên (không có token kho): thành viên không tạo được thư mục trên kho — nút ＋ cạnh ô Địa bàn mở hộp có nút
    Gửi yêu cầu cho quản trị (kho/yeu_cau.py loại 'dia_ban' vào _he_thong/yeu_cau/ trên kho, người gửi = chủ file), không tạo gì trên
    máy; mở lại thì báo đang chờ và khóa nút (không gửi thêm được); tên có ký tự lạ → lỗi, nút khóa; tên địa bàn đã có → chỉ nhắc
    chọn ở ô Địa bàn, không có nút."""
    from kho import yeu_cau
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'nguoi')
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key='dia_ban_chon').options == [DB]
    at.button(key='dia_ban_them').click().run()
    at.text_input(key='dia_ban_tinh').set_value('Bắc Ninh')
    at.text_input(key='dia_ban_phuong').set_value('Cẩm Lý')
    at.button(key='dia_ban_them').click().run()                        # AppTest chạy lại cả trang: bấm lại ＋ để hộp còn mở
    assert not at.exception, at.exception
    assert any('"Bắc Ninh/Cẩm Lý"' in c.value and AN in c.value for c in at.caption) and not at.code
    assert not any(b.key == 'dia_ban_tao' for b in at.button) and not at.button(key='dia_ban_gui').proto.disabled
    at.button(key='dia_ban_gui').click()
    at.button(key='dia_ban_them').click().run()
    assert not at.exception, at.exception
    assert any('Đã gửi quản trị yêu cầu tạo "Bắc Ninh/Cẩm Lý"' in s.value for s in at.success)
    [(t, d)] = yeu_cau.dang_cho(kg.kk, 'dia_ban')
    assert (d['tu'], d['ma'], d['dia_ban']) == (AN, 'bac_ninh/cam_ly', 'Bắc Ninh/Cẩm Lý') and kg.mc.files[t.id]['owner'] == AN
    assert not (config.DATA_ROOT / 'data' / 'bac_ninh').exists()
    at.button(key='dia_ban_them').click().run()                        # mở lại: đang chờ, nút khóa
    assert any('đang chờ quản trị' in i.value for i in at.info) and at.button(key='dia_ban_gui').proto.disabled
    assert len(yeu_cau.dang_cho(kg.kk, 'dia_ban')) == 1                 # AppTest cũng chặn bấm nút đã khóa: không gửi thêm được
    at.text_input(key='dia_ban_tinh').set_value('Bắc Ninh"; echo x; "')
    at.button(key='dia_ban_them').click().run()                        # tên có nháy / ; : báo lỗi, không gửi được
    assert any('chỉ gồm chữ, số' in e.value for e in at.error) and at.button(key='dia_ban_gui').proto.disabled
    at.text_input(key='dia_ban_tinh').set_value('T')
    at.text_input(key='dia_ban_phuong').set_value('P')
    at.button(key='dia_ban_them').click().run()
    assert any('đã có trong ô Địa bàn' in i.value for i in at.info) and not any(b.key == 'dia_ban_gui' for b in at.button)


@pytest.mark.ngoai_goi
def test_app_kho_may_quan_tri_tao_dia_ban_va_chia_se(kg, monkeypatch):
    """Máy quản trị (có token kho): hộp Thêm địa bàn tạo luôn trên kho bằng tài khoản kho — tên có dấu trên Drive, thuộc tính điểm vào
    như kho_chia_se.py --tao — rồi cấp trọn gói (như --them-nguoi) cho các Gmail trong ô Chia sẻ (mặc định Gmail đang đăng nhập),
    và chuyển sang địa bàn mới. Gmail sai thì báo, không tạo gì."""
    from kho import chia_se
    monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk if vai == 'kho' else kg.k)
    for p in ('templates', 'chuan'):
        kg.kk.dam_bao_diem_vao(p)
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    at.button(key='dia_ban_them').click().run()
    at.text_input(key='dia_ban_tinh').set_value('Bắc Ninh')
    at.text_input(key='dia_ban_phuong').set_value('Cẩm Lý')
    at.button(key='dia_ban_them').click().run()
    assert not at.exception, at.exception
    assert at.text_input(key='dia_ban_chia_se').value == AN and not any('--tao' in c.value for c in at.code)
    at.text_input(key='dia_ban_chia_se').set_value(f'{AN}, khong-phai-gmail')
    at.button(key='dia_ban_tao').click()
    at.button(key='dia_ban_them').click().run()
    assert any('khong-phai-gmail' in e.value for e in at.error) and kg.kk.thong_tin('bac_ninh/cam_ly') is None
    at.text_input(key='dia_ban_chia_se').set_value(f'{AN}, {BINH}')
    at.button(key='dia_ban_tao').click()
    at.button(key='dia_ban_them').click().run()
    assert not at.exception, at.exception
    t = kg.kk.thong_tin('bac_ninh/cam_ly')
    assert t is not None and t.ten_drive == 'Cẩm Lý'
    quyen = {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'bac_ninh/cam_ly')}
    assert quyen[AN] == quyen[BINH] == 'writer'
    assert {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'templates')}[BINH] == 'reader'
    assert config.DIA_BAN == 'bac_ninh/cam_ly' and at.selectbox(key='dia_ban_chon').value == 'bac_ninh/cam_ly'


def test_app_che_do_kho_chua_dang_nhap_chi_nhac_dang_nhap(kg, monkeypatch):
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any('đăng nhập Gmail của bạn ở thanh bên' in i.value for i in at.info)
    assert any(b.label == 'Đăng nhập Google' for b in at.sidebar.button)


# ---------------------------------------------------------------- trang Bản đồ: bộ, tải .dgn lên kho, đọc qua bộ chạy, Hủy
BO_FILE = f'{DB}/ban_do/bo_ban_do.json'


def test_bo_ban_do_tren_kho_sua_tu_ban_moi_nhat(kg):
    from core import ban_do as BD
    assert BD.cac_bo() == {'chinh': None, 'bo': {}}
    ma, cfg = BD.tao_bo('Trước quy hoạch')
    assert ma == 'truoc_quy_hoach' and cfg['chinh'] == ma and not (config.INPUT_BAN_DO / ma).exists()   # trên máy không tạo gì
    BD.tao_bo('Sau quy hoạch')
    assert BD.cac_bo()['chinh'] == 'sau_quy_hoach'                                              # bộ sau quy hoạch thành bộ chính
    kb = kg.mo('MAY_B', BINH)[0]                                                               # Bình đổi màu trong lúc máy An còn nhớ bản cũ
    d = json.loads(kb.doc_bytes(BO_FILE))
    d['bo']['truoc_quy_hoach']['mau'] = '#123456'
    kb.ghi_bytes(BO_FILE, json.dumps(d).encode(), neu_phien_ban=kb.thong_tin(BO_FILE).phien_ban)
    BD.doi_bo('sau_quy_hoach', ten='Sau QH')
    BD.dat_bo_chinh('truoc_quy_hoach')
    d = json.loads(kg.k.doc_bytes(BO_FILE))
    assert d['bo']['truoc_quy_hoach']['mau'] == '#123456' and d['bo']['sau_quy_hoach']['ten'] == 'Sau QH'   # không đè mất của Bình
    assert d['chinh'] == 'truoc_quy_hoach' == BD.cac_bo()['chinh']
    with pytest.raises(ValueError, match='quản trị'):
        BD.xoa_bo('sau_quy_hoach')


def test_tai_dgn_len_kho_cung_ten_thi_thay_file(kg):
    from kho import dinh_danh as dd
    td = []
    kq = kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'ban 1'), ('ghi chu.txt', b'x')], tien_do=lambda *a: td.append(a))
    assert [(t, p) for t, p, _ in kq] == [('DC81.dgn', f'{DB}/dau_vao/ban_do/sqh/DC81.dgn'), ('ghi chu.txt', None)]
    assert td == [(0, 2, 'DC81.dgn'), (1, 2, 'ghi chu.txt')]                                   # thanh tiến độ: trước mỗi file
    id1 = kg.k.thong_tin(kq[0][1]).id
    assert kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'ban 2')])[0][2] == ''                     # cùng tên: thay file cũ, như chế độ máy
    t = kg.k.thong_tin(kq[0][1])
    assert t.id == id1 and kg.k.doc_bytes(t.duong_dan) == b'ban 2'
    assert [dd.ten(x.duong_dan) for x in kho_ui.dgn_kho('sqh')] == ['DC81.dgn']


class _RunnerGia:
    """JobRunner giả cho trang Bản đồ: ghi lại lệnh start / stop; started_at như JobRunner (Hủy chỉ xét vùng tạm tạo từ lúc này)."""
    def __init__(self):
        self.goi, self.label, self.chay, self.started_at, self.argv = [], None, False, None, []

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': self.argv, 'elapsed': '1 phút 0 giây', 'returncode': None, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return 0

    def tail(self, n=400):
        return '[kho] ✓ Kéo về 1 file'

    def start(self, label, script, args, extra_env=None):
        from datetime import datetime
        self.goi.append((label, script, list(args)))
        self.label, self.chay, self.started_at, self.argv = label, True, datetime.now(), [script, *args]

    def stop(self):
        self.goi.append('stop')
        self.chay = False


def test_trang_ban_do_kho_doc_qua_bo_chay_va_huy_rieng_script(kg, monkeypatch):
    import subprocess
    from core import runner as R
    from kho import ke_hoach, vung_tam
    kg.k.ghi_bytes(f'{DB}/dau_vao/ban_do/sqh/DC81.dgn', b'dgn')
    kg.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
    r = _RunnerGia()
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    kho_ui.lam_moi()
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any('Chưa có tờ nào trên kho' in w.value for w in at.warning)
    at.button(key='btn_doc_can').click().run()                                                   # DC81.dgn chưa đọc
    assert r.goi == [('Đọc bản đồ', 'chay_tren_kho.py',
                      ['--buoc', 'ban_do', '--', 'xuat_ban_do.py', '--bo', 'sqh', '--dgn', 'kho:dau_vao/ban_do/sqh/DC81.dgn',
                       '--ghi-de', '--doc-lai'])]
    assert any(c.value == '✓ Kéo về → ● Đọc (MicroStation) → ○ Dựng thửa → ○ Lưu lên kho' for c in at.caption)   # dải pha
    assert any(i.value.startswith('Đang mở MicroStation ngầm') for i in at.info) and not at.get('progress')  # pha không đếm được: câu, không thanh
    assert any('Đang đọc bộ "Sau QH"**: 1 file — DC81.dgn' in m.value for m in at.markdown)      # lần này đọc gì
    assert list(at.dataframe[0].value['Trạng thái']) == ['Đang đọc…']
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)                                     # bộ chạy đang ở pha chạy script
    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    try:
        vt.ghi_trang_thai(pha='chay', pid_script=p.pid, dia_ban=DB, tham_so=['--bo', 'sqh'])
        at.button(key='btn_huy').click().run()
        assert p.wait(timeout=10) is not None and 'stop' not in r.goi        # chỉ tắt script: bộ chạy còn đẩy tờ đã đọc lên kho
    finally:
        p.kill()
    vt.ghi_trang_thai(pha='day')                                              # script đã xong, đang đẩy: để bộ chạy làm nốt
    at.button(key='btn_huy').click().run()
    assert 'stop' not in r.goi
    vt.ghi_trang_thai(pha='keo')                                              # còn đang kéo .dgn về: chưa có gì để đẩy, dừng hẳn
    at.button(key='btn_huy').click().run()
    assert r.goi[-1] == 'stop'
    from test_ban_do import LOG_DOC_KHO                                       # đọc xong: câu kết quả thay dòng "XONG … ghi vào <vùng tạm>"
    r.tail, r.status = (lambda n=400: LOG_DOC_KHO), (lambda: {**_RunnerGia.status(r), 'returncode': 0})
    at.run()
    assert [s.value for s in at.success] == ['Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo · đã lưu lên kho · 1 phút 0 giây']
    assert at.session_state['doc_xong_da_xem'] == 0                          # thanh bên thôi nhắc "Đọc bản đồ xong"


def test_trang_bao_cao_ngay_che_do_kho_tai_mau_va_so_lieu(kg, tmp_path):
    """Trang Báo cáo ngày chế độ kho: chưa có file → nhắc tải mẫu; tải mẫu lên kho (kho_ui.tai_len_bao_cao_ngay) → file trên kho, bảng số
    liệu tính thử từ Google Sheet Bước 1, nút Cập nhật; tải lại mẫu thay nội dung giữ ID."""
    from kho import dinh_danh as dd
    from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
    kg.mc.xuat_sheet = kg.ms.xuat_xlsx
    f = _phan_loai_gia(tmp_path / 'p1' / 'phan_loai', 'Bích Động', THUA)
    kg.k.tai_len(f, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
    kg.k.tai_len(f.parent / 'phan_loai.json', f'{DB}/dot/p1/phan_loai/phan_loai.json')
    trang = str(ROOT / 'ui' / 'views' / '7_bao_cao_ngay.py')
    at = AppTest.from_file(trang, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any('Chưa có file báo cáo ngày' in w.value for w in at.warning) and not at.button
    mau = tmp_path / 'mau.xlsx'
    _mau_gia(mau, ['Bích Động', 'Tự'])
    assert kho_ui.tai_len_bao_cao_ngay(mau.read_bytes()) == ''
    t1 = kg.k.thong_tin(f'{DB}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}')
    assert t1 is not None and t1.kieu == dd.NHI_PHAN
    at = AppTest.from_file(trang, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any(c.value.startswith('File báo cáo trên kho: `t/p/bao_cao_ngay/') for c in at.caption)
    assert any(b.label == '▶ Cập nhật hôm nay' for b in at.button) and any('Chưa cập nhật lần nào' in i.value for i in at.info)
    assert at.dataframe and 'Bích Động' in str(at.dataframe[0].value) and any('Chưa có Bước 1: Tự' in c.value for c in at.caption)
    assert kho_ui.tai_len_bao_cao_ngay(mau.read_bytes()) == '' and kg.k.thong_tin(f'{DB}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}').id == t1.id
