"""Chuyển dữ liệu (giai đoạn 6): data/ trên máy lên kho bằng tài khoản kho (kho_chuyen_len.py) và kéo về (kho_keo_ve.py) — Drive giả +
Sheets giả, không mạng. Cây trên máy có đủ loại file: file nhị phân, bảng máy sinh, bảng rà soát người kiểm đã sửa, sổ theo dõi, bảng
cập nhật thửa, báo cáo, bản lưu _cu_, file tạm phải bỏ qua, mẫu dùng chung."""

import json
import shutil
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest

import config
import kho_chuyen_len
import kho_keo_ve
from conftest import ROOT
from kho import bang as B, chia_se, chuyen, dinh_danh as dd
from kho.bang import BangRef
from kho.bang_gia import MayChuSheets
from kho.drive_rest import sha256_tep
from kho.kho import Kho, NguoiLam
from kho.kho_gia import DriveGia, MayChuGia
from kho.loi import KhoLoi
from ocr import review
from test_kho_bang import _phan_loai_gia

sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD  # noqa: E402

KHO, AN = 'kho.gtdd@gmail.com', 'an@gmail.com'
DB = 't/p'
P1 = f'{DB}/dot/p1'


def _xlsx(f, rows, tab='Data'):
    f.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.active.title = tab
    for r in rows:
        wb.active.append(r)
    wb.save(f)


def _dong(ma, n):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'C': f'AB {ma}', 'H': f'NGUYEN VAN {n}',
              'I': f'0012{n:08d}', 'J': date(1980, 1, n)})
    return r


def _ra_soat_gia(f):
    """Bảng rà soát như Bước 4 ghi, rồi người kiểm sửa trong Excel: dòng 1 Đã kiểm + sửa tên, thêm một dòng tay để trống ID dòng."""
    review.write_review(f, [_dong('HS01', 1), _dong('HS01', 2)],
                        [{'ma_ho_so': 'HS02', 'ten_file': 'HS02.pdf', 'trang_thai': 'bo_qua', 'ly_do': 'sai tên', 'canh_bao': ''}], {'HS01': (1, 0)})
    wb = openpyxl.load_workbook(f)
    ws = wb[review.SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    ws.cell(2, hm['Trạng thái rà soát'], review.STATUS_DA)
    ws.cell(2, hm[review.data_header('H', 'Họ và tên')], 'NGUYEN VAN SUA')
    ws.cell(4, hm['Mã hồ sơ'], 'HS01')
    ws.cell(4, hm['Trạng thái rà soát'], review.STATUS_DA)
    ws.cell(4, hm[review.data_header('H', 'Họ và tên')], 'NGUOI THEM TAY')
    wb.save(f)


def _so_gia(f):
    t = chuyen._nap_script('2_gcn_tracker.py')
    cot = [c.ten for c in t.cot_sheets()][:6]
    _xlsx(f, [cot, [f'a{i}' for i in range(len(cot))], [f'b{i}' for i in range(len(cot))]], tab=t.TRACKER_SHEET)


def _cay_may(d):
    """data/t/p trên máy đủ các loại file."""
    (d / 'dau_vao' / 'excel' / 'TDP A.xlsx').write_bytes(b'tdp a')
    (d / 'dau_vao' / 'excel' / '~$TDP A.xlsx').write_bytes(b'file khoa cua Excel')
    (d / 'dau_vao' / 'ho_so_quet' / 'bo1' / 'HS01').mkdir(parents=True)
    (d / 'dau_vao' / 'ho_so_quet' / 'bo1' / 'HS01' / 'HS01-GCN.pdf').write_bytes(b'%PDF 1')
    p1 = d / 'dot' / 'p1'
    (p1 / 'phan_loai').mkdir(parents=True)
    _phan_loai_gia(p1 / 'phan_loai' / config.PHAN_LOAI_FILE)
    (p1 / 'phan_loai' / 'phan_loai.json').write_text('{"tdp": "A"}', encoding='utf-8')
    (p1 / 'ho_so' / 'HS01').mkdir(parents=True)
    (p1 / 'ho_so' / 'HS01' / 'HS01.json').write_text('{"ma": "HS01"}', encoding='utf-8')
    (p1 / 'ho_so' / 'HS01' / 'HS01_p1.png').write_bytes(b'png' * 1000)
    (p1 / 'manifest.json').write_text('{"files": []}', encoding='utf-8')
    _ra_soat_gia(p1 / 'ra_soat.xlsx')
    (p1 / '_cu_1').mkdir()
    shutil.copy(p1 / 'ra_soat.xlsx', p1 / '_cu_1' / 'ra_soat.xlsx')
    _xlsx(p1 / 'bao_cao' / 'BaoCao_ThuThap_OCR_p1.xlsx', [['Mã', 'Tên'], ['HS01', 'NGUYEN VAN SUA']])
    (p1 / 'log').mkdir()
    (p1 / 'log' / 'dang_ghi.tmp').write_bytes(b'')
    (d / 'theo_doi').mkdir()
    _so_gia(d / 'theo_doi' / config.THEO_DOI_FILE)
    BD.luu_cap_nhat(d / 'ban_do' / config.BAN_DO_CAP_NHAT_FILE, '1_2', 1, 2,
                    {'Chủ sử dụng xác minh': 'NGUYEN A', 'Xác minh chủ': 'Đã xác minh'}, backup_dir=d / 'ban_do' / 'sao_luu')
    (d / 'ban_do' / 'bo1').mkdir()
    (d / 'ban_do' / 'bo1' / '1.json').write_text('{"to": 1, "nguon": "DC1.dgn", "thong_ke": {"so_da_giac": 3}}', encoding='utf-8')
    return d


@pytest.fixture
def kc(dia_ban_tam, tmp_path, monkeypatch):
    """Kho giả có địa bàn t/p và các thư mục dùng chung (chia cho An), Sheets giả xuất được xlsx theo dữ liệu bảng; data/t/p trên máy
    đủ loại file; mẫu dùng chung (chuan/, templates/excel/) ở thư mục tạm thay cho mẫu thật của dự án."""
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
    mc.xuat_sheet = ms.xuat_xlsx

    def mo(email=KHO, viec=chuyen.VIEC):
        return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may='MAYQT', email=email, viec=viec), cho_chi_muc=0)
    kk = mo()
    for p in (DB, '_he_thong', 'templates', 'chuan'):
        chia_se.cap_quyen(kk, kk.dam_bao_diem_vao(p).duong_dan, AN)
    mau = tmp_path / 'mau'
    (mau / 'data' / 'chuan').mkdir(parents=True)
    (mau / 'data' / 'chuan' / 'bo_chuan.json').write_text('{"bo": 1}', encoding='utf-8')
    _xlsx(mau / 'data' / 'templates' / 'excel' / 'BaoCao_mau.xlsx', [['mẫu']])
    monkeypatch.setattr(config, 'MAU_ROOT', mau)
    return SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk, b=B.Bang(ms.ket_noi(KHO), kk.ai, KHO),
                           may=_cay_may(config.DATA_ROOT / 'data' / DB))


def _len(kc, *them):
    return kho_chuyen_len.main(['--dia-ban', DB, *them], kho=kc.mo(), bang=kc.b, tao_kho=kc.mo)


def test_loai_cua_va_chi_kho():
    assert chuyen.loai_cua(f'{P1}/phan_loai/PHAN_LOAI_DAT.xlsx') == chuyen.BANG_B
    assert chuyen.loai_cua(f'{P1}/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx') == chuyen.BANG_B
    assert chuyen.loai_cua(f'{P1}/ra_soat.xlsx') == chuyen.loai_cua(f'{P1}/ra_soat_moi_20261027.xlsx') == chuyen.RA_SOAT
    assert chuyen.loai_cua(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx') == chuyen.SO
    assert chuyen.loai_cua(f'{DB}/ban_do/CAP_NHAT_THUA.xlsx') == chuyen.CAP_NHAT
    for p in (f'{P1}/_cu_1/ra_soat.xlsx', f'{P1}/_cu_1/phan_loai/PHAN_LOAI_DAT.xlsx', f'{DB}/theo_doi/sao_luu/THEO_DOI_GCN.xlsx',
              f'{P1}/bao_cao/BaoCao_ThuThap_OCR_p1.xlsx', f'{DB}/dau_vao/excel/TDP.xlsx', 'chuan/bo_chuan.json'):
        assert chuyen.loai_cua(p) == chuyen.NHI_PHAN, p

    def tep(p, kieu=dd.NHI_PHAN):
        return SimpleNamespace(duong_dan=p, kieu=kieu)
    assert chuyen.chi_kho(tep(f'{P1}/phan_loai/_goc_xlsx/PHAN_LOAI_DAT.xlsx')) and chuyen.chi_kho(tep(f'{P1}/_tam/HS01__ab/x.png'))
    assert chuyen.chi_kho(tep(f'{P1}/bao_cao/BaoCao_ThuThap_OCR_p1_xem.xlsx', dd.SHEET))
    assert chuyen.chi_kho(tep(f'{DB}/TRANG_THAI.xlsx', dd.SHEET))
    assert not chuyen.chi_kho(tep(f'{P1}/ra_soat.xlsx', dd.SHEET)) and not chuyen.chi_kho(tep(f'{P1}/_cu_1/ra_soat.xlsx'))


def test_chuyen_len_chay_thu_lam_that_roi_chay_lai_khong_lam_gi(kc, capsys):
    assert _len(kc) == 0
    out = capsys.readouterr().out
    assert 'CHẠY THỬ' in out and 'Trên máy 16 file, 17 việc (thêm bản _xem của báo cáo)' in out
    assert 'tải lên: 12' in out and 'chuyển thành Google Sheet: 5' in out
    assert not [x for x in kc.kk.liet_ke(DB, de_quy=True) if x.kieu != dd.THU_MUC]                 # chạy thử không ghi gì
    assert list((config.HE_THONG_DIR / 'chuyen_kho').glob('BAO_CAO_*_chay_thu.md'))

    assert _len(kc, '--xac-nhan', '--luong', '2') == 0
    out = capsys.readouterr().out
    assert 'Khớp 100 %' in out and "GTDD_DIA_BAN='t/p'" in out and 'tinh_trang.py --dung-lai-chi-muc' in out
    k, may = kc.mo(), kc.may
    tren = {x.duong_dan: x for x in k.liet_ke(DB, de_quy=True)}
    t = tren[f'{DB}/dau_vao/excel/TDP A.xlsx']                         # file nhị phân: cùng nội dung, thuộc kho, mang job chuyển
    assert t.kieu == dd.NHI_PHAN and t.sha256 == sha256_tep(may / 'dau_vao/excel/TDP A.xlsx') and t.cua_kho
    assert t.thuoc_tinh['gj'] == chuyen.VIEC
    assert tren[f'{P1}/ho_so/HS01/HS01_p1.png'].sha256 == sha256_tep(may / 'dot/p1/ho_so/HS01/HS01_p1.png')
    assert f'{DB}/dau_vao/excel/~$TDP A.xlsx' not in tren and f'{P1}/log/dang_ghi.tmp' not in tren
    assert tren[f'{P1}/_cu_1/ra_soat.xlsx'].kieu == dd.NHI_PHAN                                    # bản lưu cũ giữ nguyên file
    to = tren[f'{DB}/ban_do/bo1/1.json'].thuoc_tinh                    # tờ bản đồ mang nguồn .dgn, số thửa như khi đọc trên kho
    assert (to['bn'], to['bt'], to['bl']) == ('DC1.dgn', '3', '0')

    pl = tren[f'{P1}/phan_loai/PHAN_LOAI_DAT.xlsx']                   # bảng máy sinh: Sheet đã chuẩn hóa + bản gốc
    assert pl.kieu == dd.SHEET and tren[f'{P1}/phan_loai/_goc_xlsx/PHAN_LOAI_DAT.xlsx'].sha256 == sha256_tep(
        may / 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    assert kc.ms.o(pl.id, "'Đất ở - Có chủ'!M3")['dv']['condition']['values'][0]['userEnteredValue'] == "='_DANH_MUC'!$A$2:$A$69"

    rs = tren[f'{P1}/ra_soat.xlsx']                                    # bảng rà soát: giữ phần người kiểm đã nhập
    assert rs.kieu == dd.SHEET and f'{P1}/_goc_xlsx/ra_soat.xlsx' in tren
    dong = {r['_id']: r for r in review.doc_ra_soat_sheets(kc.b, BangRef(rs.id, review.SHEET), full=True)}
    assert list(dong) == ['HS01#1', 'HS01#2', 'HS01#tay1']
    assert (dong['HS01#1']['_trang_thai'], dong['HS01#1']['H']) == (review.STATUS_DA, 'NGUYEN VAN SUA')
    assert (dong['HS01#tay1']['_trang_thai'], dong['HS01#tay1']['H']) == (review.STATUS_DA, 'NGUOI THEM TAY')
    assert dong['HS01#2']['J'] == date(1980, 1, 2) and dong['HS01#2']['I'] == '001200000002'
    assert dong['HS01#2']['_yellow'] == set(review.o_vang(_dong('HS01', 2))) and dong['HS01#2']['_goc'][review.COT_MUC] == 'do'
    assert kc.ms.gia_tri(rs.id, review.TAB_BO_QUA)[1][:2] == ['HS02', 'HS02.pdf']

    so = tren[f'{DB}/theo_doi/THEO_DOI_GCN.xlsx']                     # sổ theo dõi: Sheet + cấu trúc bảng cộng tác
    assert so.kieu == dd.SHEET and B.TAB_NHAT_KY in [x['properties']['title'] for x in kc.ms.lay(so.id)['tabs']]
    cn = tren[f'{DB}/ban_do/CAP_NHAT_THUA.xlsx']                      # bảng cập nhật thửa: đọc như trang Bản đồ chế độ kho
    assert BD.nap_cap_nhat_kho(kc.b, cn.id) == BD.nap_cap_nhat(may / 'ban_do' / config.BAN_DO_CAP_NHAT_FILE)
    bc = f'{P1}/bao_cao/BaoCao_ThuThap_OCR_p1'                         # báo cáo: giữ xlsx + bản _xem
    assert tren[f'{bc}.xlsx'].kieu == dd.NHI_PHAN and tren[f'{bc}_xem.xlsx'].kieu == dd.SHEET
    assert k.thong_tin('chuan/bo_chuan.json').kieu == dd.NHI_PHAN and k.thong_tin('templates/excel/BaoCao_mau.xlsx')

    bao_cao = json.loads(sorted((config.HE_THONG_DIR / 'chuyen_kho').glob('BAO_CAO_*[0-9].json'))[-1].read_text(encoding='utf-8'))
    assert bao_cao['khop_100'] and all(x['dong_kiem']['khop'] for x in bao_cao['bang'])

    assert _len(kc, '--xac-nhan') == 0                                  # chạy lại: không còn gì phải làm
    out = capsys.readouterr().out
    assert 'đã có, bỏ qua: ' in out and 'tải lên: ' not in out and 'Google Sheet: ' not in out and 'Khớp 100 %' in out


def test_chuyen_len_khong_ghi_de_tren_kho(kc, capsys):
    kc.kk.ghi_bytes(f'{P1}/manifest.json', b'{"khac": 1}')                                         # kho có bản khác
    kan = kc.mo(AN, 'job_buoc1')                                                                    # Bước 1 đã chạy trên kho
    pl = kan.tai_len(kc.may / 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', f'{P1}/phan_loai/PHAN_LOAI_DAT.xlsx', kieu=dd.SHEET)
    assert _len(kc, '--xac-nhan') == 1
    out = capsys.readouterr().out
    assert f'{P1}/manifest.json: khác nội dung bản trên kho — không ghi đè' in out
    assert 'các bước chạy trên kho tạo' in out and 'Chưa khớp 100 %' in out
    k = kc.mo()
    assert k.doc_bytes(f'{P1}/manifest.json') == b'{"khac": 1}'
    assert k.thong_tin(f'{P1}/phan_loai/PHAN_LOAI_DAT.xlsx').id == pl.id and not k.thong_tin(f'{P1}/phan_loai/_goc_xlsx/PHAN_LOAI_DAT.xlsx')
    assert k.thong_tin(f'{P1}/ra_soat.xlsx').kieu == dd.SHEET                                     # phần còn lại vẫn chuyển


def test_chuyen_len_bi_ngat_chay_lai_lam_tiep(kc, capsys, monkeypatch):
    goc_tai_len, goc_them_dong = Kho.tai_len, B.Bang.them_dong
    hong, hong_dong = {f'{DB}/dau_vao/ho_so_quet/bo1/HS01/HS01-GCN.pdf'}, [True]

    def tai_len_hong(self, nguon, p, **kw):                            # mất mạng ở một file nhị phân / ở chỗ được chỉ
        if p in hong:
            hong.discard(p)
            raise KhoLoi('mất kết nối')
        return goc_tai_len(self, nguon, p, **kw)

    def them_dong_hong(self, ref, cot, dong, **kw):                    # mất mạng ngay sau khi dựng cấu trúc bảng rà soát: chưa có dòng,
        if ref.tab == review.SHEET and hong_dong[0]:                   # chưa tô màu
            hong_dong[0] = False
            raise KhoLoi('mất kết nối')
        return goc_them_dong(self, ref, cot, dong, **kw)
    monkeypatch.setattr(Kho, 'tai_len', tai_len_hong)
    monkeypatch.setattr(B.Bang, 'them_dong', them_dong_hong)
    assert _len(kc, '--xac-nhan') == 1
    out = capsys.readouterr().out
    assert 'HS01-GCN.pdf: mất kết nối' in out and f'{P1}/ra_soat.xlsx: mất kết nối' in out and 'Chưa khớp 100 %' in out
    assert _len(kc) == 0                                                # chạy thử: còn đúng hai việc dở
    out = capsys.readouterr().out
    assert 'tải lên: 1' in out and 'dựng tiếp Google Sheet: 1' in out
    hong.add(f'{P1}/_goc_xlsx/ra_soat.xlsx')                           # lần hai: dựng tiếp xong, ngắt ngay trước khi lưu bản gốc
    assert _len(kc, '--xac-nhan') == 1
    assert _len(kc, '--xac-nhan') == 0 and 'Khớp 100 %' in capsys.readouterr().out
    rs = kc.mo().thong_tin(f'{P1}/ra_soat.xlsx')
    assert len(review.doc_ra_soat_sheets(kc.b, BangRef(rs.id, review.SHEET))) == 3                # dựng tiếp không nhân dòng
    tab = next(t for t in kc.ms.lay(rs.id)['tabs'] if t['properties']['title'] == review.SHEET)
    assert len(tab.get('dk', [])) == len(review.DATA_COLUMNS) + len(review.MAU_HANG)              # tô màu đủ, đúng một lần

    _xlsx(kc.may / 'dot/p1/ra_soat.xlsx', [['khác']], tab=review.SHEET)                            # bảng trên máy sửa sau khi chuyển
    assert _len(kc, '--xac-nhan') == 1
    assert 'bản trên máy đã đổi sau lần chuyển trước' in capsys.readouterr().out


def test_keo_ve_roi_chay_lai(kc, capsys, tmp_path):
    assert _len(kc, '--xac-nhan') == 0
    dich = tmp_path / 'keo'

    def ve(*them):
        return kho_keo_ve.main(['--dia-ban', DB, '--dich', str(dich), *them], kho=kc.mo(AN, 'keo_ve'), tao_kho=lambda: kc.mo(AN, 'keo_ve'))
    assert ve() == 0 and not (dich / DB).exists()                                                 # chạy thử
    capsys.readouterr()
    assert ve('--xac-nhan', '--luong', '2') == 0
    out = capsys.readouterr().out
    assert 'Đã có trên máy mọi file của kho' in out
    for rel in ('dau_vao/excel/TDP A.xlsx', 'dot/p1/ho_so/HS01/HS01_p1.png', 'dot/p1/manifest.json', 'dot/p1/_cu_1/ra_soat.xlsx'):
        assert sha256_tep(dich / DB / rel) == sha256_tep(kc.may / rel), rel
    assert (dich / 'chuan' / 'bo_chuan.json').read_text(encoding='utf-8') == '{"bo": 1}'
    assert not list(dich.rglob('_goc_xlsx')) and not list(dich.rglob('*_xem.xlsx'))                # phần chỉ kho dùng
    dong = {r['_id']: r for r in review.read_review(dich / DB / 'dot/p1/ra_soat.xlsx', full=True)}  # đọc được như bảng Bước 4
    assert (dong['HS01#1']['_trang_thai'], dong['HS01#1']['H']) == (review.STATUS_DA, 'NGUYEN VAN SUA')
    assert dong['HS01#2']['J'] == date(1980, 1, 2) and dong['HS01#2']['_yellow'] == set(review.o_vang(_dong('HS01', 2)))
    assert '_DANH_MUC' in openpyxl.load_workbook(dich / DB / 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx').sheetnames

    assert ve('--xac-nhan') == 0                                                                  # chạy lại: không tải gì
    out = capsys.readouterr().out
    assert 'tải về: ' not in out and 'khác bản kia' not in out
    kc.kk.tai_len(b'{"files": [1]}', f'{P1}/manifest.json')                                        # kho đổi, máy chưa sửa → tải lại
    kc.kk.tai_len(b'{"ma": "moi"}', f'{P1}/ho_so/HS01/HS01.json')                                  # kho đổi và máy cũng đã sửa → giữ
    (dich / DB / 'dot/p1/ho_so/HS01/HS01.json').write_text('{"sua": "tren may"}', encoding='utf-8')
    assert ve('--xac-nhan') == 0
    out = capsys.readouterr().out
    assert 'tải về: 1' in out and f'{P1}/ho_so/HS01/HS01.json: đã có trên máy, khác bản trên kho' in out
    assert (dich / DB / 'dot/p1/manifest.json').read_bytes() == b'{"files": [1]}'
    assert (dich / DB / 'dot/p1/ho_so/HS01/HS01.json').read_text(encoding='utf-8') == '{"sua": "tren may"}'


def test_keo_ve_giu_file_tren_may_vua_doi_trong_luc_keo(kc, capsys, tmp_path, monkeypatch):
    assert _len(kc, '--xac-nhan') == 0
    dich, goc_tai_ve = tmp_path / 'keo', DriveGia.tai_ve
    sua = dich / DB / 'dot/p1/manifest.json'

    def tai_ve_luc_nguoi_sua(self, file_id, f, **kw):                 # người dùng tạo đúng file đó khi nó đang tải
        kq = goc_tai_ve(self, file_id, f, **kw)
        if Path(f).name == 'manifest.json':
            sua.parent.mkdir(parents=True, exist_ok=True)
            sua.write_text('{"sua": "trong luc keo"}', encoding='utf-8')
        return kq
    monkeypatch.setattr(DriveGia, 'tai_ve', tai_ve_luc_nguoi_sua)
    assert kho_keo_ve.main(['--dia-ban', DB, '--dich', str(dich), '--xac-nhan'], kho=kc.mo(AN, 'keo_ve'),
                           tao_kho=lambda: kc.mo(AN, 'keo_ve')) == 0
    out = capsys.readouterr().out
    assert f'{P1}/manifest.json: file trên máy vừa đổi trong lúc kéo — giữ bản trên máy' in out and 'trừ 1 file' in out
    assert sua.read_text(encoding='utf-8') == '{"sua": "trong luc keo"}'
    assert f'{P1}/manifest.json' not in chuyen.doc_da_keo(dich) and (dich / DB / 'dot/p1/ho_so/HS01/HS01.json').exists()


def test_tao_thu_muc_theo_tang_cung_tang_song_song(kc):
    """Thư mục còn thiếu tạo từng tầng, cha trước con; thư mục cùng tầng tạo song song: ba thư mục hồ sơ cùng chờ Drive cập nhật tìm
    kiếm một lúc (rào ba luồng — tạo lần lượt thì rào không bao giờ đủ ba, hết hạn và vỡ)."""
    import threading
    rao = threading.Barrier(3, timeout=10)

    def tao_kho():
        return Kho(kc.mc.ket_noi(KHO), kc.mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO, viec=chuyen.VIEC), cho_chi_muc=1,
                   ngu=lambda _: rao.wait())
    k = kc.mo()
    k.liet_ke(DB, de_quy=True)                               # như lúc lập kế hoạch: nhớ ID các thư mục đã có
    hs = [f'{DB}/dot/moi/ho_so/HS{i}' for i in range(3)]
    in_ra = []
    chuyen.tao_thu_muc_theo_tang(k, tao_kho, 4, hs, in_ra.append)
    assert all(k.biet_thu_muc(d) for d in hs) and k.thong_tin(f'{DB}/dot/moi/ho_so').kieu == dd.THU_MUC
    assert len(in_ra) == 1 and in_ra[0].startswith('   … tạo ') and ' thư mục trên kho, ' in in_ra[0]
    in_ra.clear()
    chuyen.tao_thu_muc_theo_tang(k, tao_kho, 4, hs, in_ra.append)       # đã có hết: không tạo, không in
    assert in_ra == []
