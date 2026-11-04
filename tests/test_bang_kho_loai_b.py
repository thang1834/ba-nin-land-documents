"""Bảng loại B (PHAN_LOAI_DAT, LY_DO_CHUA_TAO) đẩy lên kho thành Google Sheet đã chuẩn hóa, báo cáo Bước 5 giữ xlsx + bản Sheet _xem,
bảng cập nhật thửa của trang Bản đồ (CAP_NHAT_THUA) trên Google Sheet — Drive giả + Sheets giả, không mạng."""

import dataclasses
import json
import sys
from types import SimpleNamespace

import openpyxl
import pytest

import config
import kho
from conftest import ROOT
from kho import bang as B, chia_se, dinh_danh as dd, dong_bo, khoa, vung_tam
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from test_kho_bang import _phan_loai_gia

sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD  # noqa: E402

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'
PL = f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'
ARGV1 = ['--buoc', '1', '--dot', 'p1', '--dia-ban', DB, '--', '1_process_land_data.py', '--moi', 'kho:dau_vao/excel/TDP.xlsx',
         '--dot', 'p1', '--tdp', 'X']


@pytest.fixture
def kg(tmp_path, monkeypatch):
    """Drive giả: địa bàn t/p và _he_thong chia cho An; Sheets giả dựng bảng từ nội dung Drive giả; kho.mo_kho_bang → An."""
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        chia_se.cap_quyen(kk, kk.dam_bao_diem_vao(p).duong_dan, AN)
    kk.ghi_bytes(f'{DB}/dau_vao/excel/TDP.xlsx', b'excel tdp')
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(vai=None, viec=None):
        k = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY01', email=AN, viec=viec), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(AN), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', mo)
    return SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk)


def _chay_buoc1(script, tham_so, vt, dia_ban):
    """Thay Bước 1: ghi PHAN_LOAI_DAT.xlsx có dropdown INDIRECT như bản thật + phan_loai.json."""
    f = vt.cuc_bo(f'{dia_ban}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    f.parent.mkdir(parents=True, exist_ok=True)
    _phan_loai_gia(f)
    (f.parent / 'phan_loai.json').write_text('{}', encoding='utf-8')
    return 0


def test_buoc1_day_phan_loai_thanh_sheet_da_chuan_hoa(kg, capsys):
    import chay_tren_kho
    k, _ = kg.mo()
    assert chay_tren_kho.main(ARGV1, kho=k, chay=_chay_buoc1, sr=kg.ms.ket_noi(AN)) == 0
    out = capsys.readouterr().out
    t = k.thong_tin(PL)
    assert t.kieu == dd.SHEET and 'PHAN_LOAI_DAT.xlsx → Google Sheet (đã chuẩn hóa)' in out
    assert t.ten_drive == 'p phân loại đất'           # '<phường/xã> phân loại đất': t/p không có trong bảng tra, phan_loai.json không TDP
    assert k.thong_tin(f'{DB}/dot/p1/phan_loai/phan_loai.json').kieu == dd.NHI_PHAN
    dv = kg.ms.o(t.id, "'Đất ở - Có chủ'!M3")['dv']
    assert dv['condition']['values'][0]['userEnteredValue'] == "='_DANH_MUC'!$A$2:$A$69"         # INDIRECT → vùng trực tiếp
    k2, _ = kg.mo()                                                       # chạy lại cùng phiên: ghi đè đúng Sheet cũ
    assert chay_tren_kho.main(ARGV1, kho=k2, chay=_chay_buoc1, sr=kg.ms.ket_noi(AN)) == 0
    assert k2.thong_tin(PL).id == t.id and not [x for x in k2.liet_ke(f'{DB}/dot/p1/phan_loai') if 'xung_dot' in x.duong_dan]


def test_bang_xlsx_day_truoc_day_doi_vao_xlsx_cu(kg, capsys):
    import chay_tren_kho
    cu = kg.kk.ghi_bytes(PL, b'xlsx do giai doan 2 day len')               # đã về kho (của tài khoản kho)
    k, _ = kg.mo()
    assert chay_tren_kho.main(ARGV1, kho=k, chay=_chay_buoc1, sr=kg.ms.ket_noi(AN)) == 0
    assert 'bản xlsx đẩy trước đây dời vào' in capsys.readouterr().out
    t = k.thong_tin(PL)
    assert t.kieu == dd.SHEET and t.id != cu.id
    assert [x.id for x in k.liet_ke(f'{DB}/dot/p1/phan_loai/_xlsx_cu')] == [cu.id]


def test_buoc3_ly_do_chua_tao_thanh_sheet(kg):
    import chay_tren_kho

    def chay(script, tham_so, vt, dia_ban):
        d = vt.cuc_bo(f'{dia_ban}/dot/p1/bieu_mau')
        (d / 'dat_o').mkdir(parents=True, exist_ok=True)
        (d / 'dat_o' / 'Don_A.docx').write_bytes(b'docx')
        wb = openpyxl.Workbook()
        wb.active.append(['Mã tờ-thửa', 'Lý do chưa tạo'])
        wb.save(d / 'LY_DO_CHUA_TAO_p1.xlsx')
        return 0
    k, _ = kg.mo()
    argv = ['--buoc', '3', '--dot', 'p1', '--dia-ban', DB, '--', '3_generate_forms.py', '--dot', 'p1']
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kg.ms.ket_noi(AN)) == 0
    assert k.thong_tin(f'{DB}/dot/p1/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx').kieu == dd.SHEET
    assert k.thong_tin(f'{DB}/dot/p1/bieu_mau/dat_o/Don_A.docx').kieu == dd.NHI_PHAN


def test_buoc5_bao_cao_giu_xlsx_them_ban_xem(kg, capsys):
    import chay_tren_kho

    def chay(script, tham_so, vt, dia_ban):
        d = vt.cuc_bo(f'{dia_ban}/dot/p1')
        for f in (d / 'bao_cao' / 'BaoCao_ThuThap_OCR_26-10-2026_20h02.xlsx', d / 'log' / 'BaoCao_ThuThap_OCR_26-10-2026_20h02_recalc_check.xlsx'):
            f.parent.mkdir(parents=True, exist_ok=True)
            wb = openpyxl.Workbook()
            wb.active['A1'] = 'Báo cáo'
            wb.save(f)
        return 0
    k, _ = kg.mo()
    for p in ('manifest.json', 'tong_ket.json'):
        k.ghi_bytes(f'{DB}/dot/p1/{p}', b'{}')
    argv = ['--buoc', '5', '--dot', 'p1', '--dia-ban', DB, '--', '5_export_ocr_report.py', '--dot', 'p1']
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kg.ms.ket_noi(AN)) == 0
    assert 'Bản xem Google Sheet' in capsys.readouterr().out
    kieu = {dd.ten(x.duong_dan): x.kieu for x in k.liet_ke(f'{DB}/dot/p1', de_quy=True) if x.kieu != dd.THU_MUC}
    assert kieu['BaoCao_ThuThap_OCR_26-10-2026_20h02.xlsx'] == dd.NHI_PHAN                       # file nộp giữ nguyên xlsx
    assert kieu['BaoCao_ThuThap_OCR_26-10-2026_20h02_xem.xlsx'] == dd.SHEET
    assert kieu['BaoCao_ThuThap_OCR_26-10-2026_20h02_recalc_check.xlsx'] == dd.NHI_PHAN and len(kieu) == 5


def test_day_lai_sau_khi_ngat_cap_nhat_dung_sheet_cua_job(kg):
    k, _ = kg.mo()
    vt = vung_tam.tao(1, 'p1')
    k.ai = dataclasses.replace(k.ai, viec=vt.job)
    f = vt.cuc_bo(PL)
    f.parent.mkdir(parents=True)
    _phan_loai_gia(f)
    pv, mau = [f'{DB}/dot/p1/phan_loai'], ('*/phan_loai/PHAN_LOAI_DAT.xlsx',)
    kq = dong_bo.day(k, vt, pv, sheet=mau)
    assert (kq[PL]['hanh_dong'], kq[PL]['kieu']) == ('tao', dd.SHEET)
    vt.ghi_trang_thai(da_day={})                                           # máy treo sau khi tải lên, trước khi ghi kết quả
    kq2 = dong_bo.day(k, vt, pv, sheet=mau)
    assert kq2[PL]['hanh_dong'] == 'cap_nhat' and kq2[PL]['id'] == kq[PL]['id']
    dong_bo.kiem(k, vt)                                                     # Sheet không có sha256: kiểm còn trên kho là đủ
    vt.xoa()


def test_cap_nhat_thua_tren_sheet(kg, dia_ban_tam, tmp_path):
    k, b = kg.mo(viec='ban_do')
    gt = {'Chủ sử dụng xác minh': 'Nguyễn Văn Giả', 'Xác minh chủ': 'Đã xác minh', 'Tình trạng cấp GCN': '', 'Số điện thoại': '0912345678',
          'Ghi chú': ''}
    with pytest.raises(ValueError, match='trống chủ'):
        BD.luu_cap_nhat_kho(k, b, DB, '81_2', 81, 2, {'Xác minh chủ': 'Đã xác minh'}, {})
    assert k.thong_tin(BD.cap_nhat_tren_kho(DB)) is None                   # giá trị sai: chưa đụng tới kho
    _, kq = BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, gt, {})
    t = k.thong_tin(BD.cap_nhat_tren_kho(DB))
    assert t.kieu == dd.SHEET and t.duong_dan == 't/p/ban_do/CAP_NHAT_THUA.xlsx' and kq.them == ['81_1']
    cn = BD.nap_cap_nhat_kho(b, t.id)
    BD.luu_cap_nhat(dia_ban_tam.BAN_DO_CAP_NHAT, '81_1', 81, 1, gt, backup_dir=tmp_path / 'bk')    # cùng dạng với bảng xlsx
    xlsx = BD.nap_cap_nhat(dia_ban_tam.BAN_DO_CAP_NHAT)
    assert {c: v for c, v in cn['81_1'].items() if c != 'Cập nhật lúc'} == {c: v for c, v in xlsx['81_1'].items() if c != 'Cập nhật lúc'}
    assert cn['81_1']['Số điện thoại'] == '0912345678'
    # người khác sửa Ghi chú trên trình duyệt sau khi trang nạp → lưu của An không đè ô đó, ô khác vẫn lưu
    o = f"'{BD.CAP_NHAT_SHEET}'!{chr(65 + BD.CAP_NHAT_COT.index('Ghi chú'))}2"
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(t.id, o, [['Bình ghi']], 'USER_ENTERED')
    _, kq = BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, {**gt, 'Ghi chú': 'An ghi', 'Tình trạng cấp GCN': 'Chưa cấp'}, cn['81_1'])
    assert [x['cot'] for x in kq.xung_dot] == ['Ghi chú']
    cn2 = BD.nap_cap_nhat_kho(b, t.id)
    assert cn2['81_1']['Ghi chú'] == 'Bình ghi' and cn2['81_1']['Tình trạng cấp GCN'] == 'Chưa cấp'
    assert {(r[1], r[3]) for r in kg.ms.gia_tri(t.id, B.TAB_NHAT_KY)[1:]} == {(AN, 'ban_do')}


def test_bo_ban_do_tu():
    """Cấu hình bộ bản đồ từ bo_ban_do.json + thư mục có tờ — dùng chung cho cây trên máy và trên kho."""
    cfg = config.bo_ban_do_tu({'chinh': 'khong_con', 'bo': {'a': {'ten': 'Bộ A'}}}, ['a', 'sau_quy_hoach', 'raw', 'sao_luu', '_goc_xlsx'])
    assert list(cfg['bo']) == ['a', 'sau_quy_hoach'] and cfg['chinh'] == 'sau_quy_hoach'
    assert cfg['bo']['a']['ten'] == 'Bộ A' and cfg['bo']['sau_quy_hoach']['ten'] == config.BAN_DO_BO_TEN['sau_quy_hoach']
    assert config.bo_ban_do_tu([], []) == {'chinh': None, 'bo': {}}                 # bo_ban_do.json hỏng: như chưa có


def _gd1_gia(f):
    """PHAN_LOAI_DAT tối thiểu cho trang Bản đồ: sheet 'Đất ở - Có chủ', tiêu đề hai dòng, một thửa 81_1."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = BD.GD1_SHEETS[0]
    ws.append(['ĐẤT Ở - CÓ CHỦ'])
    ws.append(BD.GD1_COT)
    ws.append(['81_1', '81', '1', 'NGUYEN VAN A', '', '', '100', 'ODT', 'Đất ở'])
    wb.save(f)


def test_trang_ban_do_che_do_kho_doc_tu_kho(kg, dia_ban_tam, monkeypatch, tmp_path):
    """Chế độ kho: bộ (bo_ban_do.json + thư mục có tờ), tờ, kết quả Bước 1 (Google Sheet PHAN_LOAI_DAT) và bảng cập nhật thửa đều đọc
    từ kho — data/ trên máy không có gì; khối file .dgn tải lên / đọc qua bộ chạy kho, không có nút xóa."""
    st_testing = pytest.importorskip('streamlit.testing.v1')
    import streamlit as st
    from core import kho_ui
    from test_ui_pages import _thua, _to_json
    k, b = kg.mo(viec='ban_do')
    k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/81.json', json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])).encode())
    k.ghi_bytes(f'{DB}/ban_do/truoc_quy_hoach/81.json', json.dumps(_to_json(81, [_thua(1, 0)])).encode())
    k.ghi_bytes(f'{DB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
    _gd1_gia(tmp_path / config.PHAN_LOAI_FILE)
    k.tai_len(tmp_path / config.PHAN_LOAI_FILE, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
    k.ghi_bytes(f'{DB}/dot/p1/phan_loai/phan_loai.json', json.dumps({'tdp': 'A'}).encode())
    BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, {'Chủ sử dụng xác minh': 'A', 'Xác minh chủ': 'Đã xác minh'}, {})
    assert not list(dia_ban_tam.BAN_DO_DIR.glob('**/*.json')) and not list(dia_ban_tam.DOT_DIR.glob('*'))   # trên máy không có gì
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(BD, 'ket_noi_kho', lambda: kg.mo(viec='ban_do'))
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: kg.mo(viec='giao_dien'))
    kho_ui.lam_moi()
    st.cache_resource.clear()
    st.cache_data.clear()
    at = st_testing.AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    # dòng số liệu tờ ("Tờ 81 · Sau QH: 2 thửa, 1 có trong Bước 1, 1 đã cập nhật …") bỏ 03/11/2026: tờ, Bước 1 và bảng cập nhật đọc từ kho
    # thấy qua ô Tờ (cả hai bộ) và khối Cần quy chủ
    assert next(sb for sb in at.selectbox if sb.label == 'Tờ bản đồ').options[0].startswith('81')
    assert any(m.value.startswith('**Cần quy chủ** · ') for m in at.markdown), [m.value for m in at.markdown]
    assert any(c.value == 'File bản đồ (.dgn) trên kho — 2 bộ, 2 tờ đã đọc' for c in at.caption)     # tab Quản lý bản đồ (04/11/2026)
    assert not any('kéo .dgn về vùng tạm trên máy này' in c.value for c in at.caption)     # nút ? giải thích bỏ 04/11/2026
    assert not [b.key for b in at.button if (b.key or '').startswith('btn_xoa')]                # thành viên không xóa được file của kho
    kho_ui.lam_moi()
    st.cache_resource.clear()
