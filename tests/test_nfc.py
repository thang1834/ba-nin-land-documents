"""Chuẩn hóa Unicode NFC ở biên đọc dữ liệu (28/10/2026): ô Excel gõ dấu tổ hợp (NFD — 11 ô ở file Cẩm Lý), text OCR, tên file trên
kho, ô nhập trên giao diện đều về NFC ngay khi đọc nên mọi phép so chuỗi tiếng Việt về sau không lệch vì cách gõ dấu. Chỉ dữ liệu giả."""

import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import openpyxl
import pandas as pd
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

import config  # noqa: E402
from conftest import SCRIPTS, load_script  # noqa: E402

PAGES = ROOT / 'ui' / 'views'


def nfd(s):
    return unicodedata.normalize('NFD', s)


def la_nfc(s):
    return unicodedata.is_normalized('NFC', s)


# ---------------------------------------------------------------- config
def test_config_nfc_khong_dau_va_cau_hinh(tmp_path, monkeypatch):
    assert nfd('Phạm Văn Sắc') != 'Phạm Văn Sắc'
    assert config.nfc(nfd(' Phạm Văn Sắc ')) == 'Phạm Văn Sắc' and config.nfc(None) == '' and config.nfc(12) == '12'
    assert config.nfc_o(12.0) == 12.0 and config.nfc_o(None) is None and config.nfc_o(nfd('Đã')) == 'Đã'
    assert config.khong_dau(nfd('Phạm Văn Sắc')) == config.khong_dau('PHẠM VĂN SẮC') == 'pham van sac'
    assert config.khong_dau('Bích Động') == 'bich dong' and config.khong_dau(None) == ''
    assert config.chuan_tdp(nfd('TDP  Bích Động')) == 'tdp bích động'
    monkeypatch.setenv('GTDD_TDP', nfd(' Bích Động '))
    assert config.chon_tdp('t/p', root=tmp_path) == 'Bích Động'
    monkeypatch.delenv('GTDD_TDP')
    config.luu_tdp('t/p', nfd('Bích Động'), root=tmp_path)
    assert json.loads((tmp_path / 'data' / 'cau_hinh.json').read_text(encoding='utf-8'))['tdp']['t/p'] == 'Bích Động'
    assert config.chon_tdp('t/p', root=tmp_path) == 'Bích Động'
    assert config.thu_muc_dot(nfd(' phiên_1 '), tmp_path)['DOT'] == tmp_path / 'phiên_1'


# ---------------------------------------------------------------- Bước 0 / Bước 1
def test_buoc1_o_nfd_ra_nfc_gop_khong_bao_khac(tmp_path, stage1):
    """Ô "Thông tin chủ" / "Địa chỉ" gõ dấu tổ hợp → PHAN_LOAI_DAT ra NFC; cùng thửa ở file cũ gõ dấu gộp không còn bị ghi "Khác biệt";
    --tdp gõ dấu rời, thừa khoảng trắng → cột TDP và phan_loai.json chuẩn; sheet / tiêu đề file đã xử lý gõ dấu rời vẫn tìm thấy."""
    from test_stage1 import make_tdp
    chu, chu2, dc = 'Phạm Văn Sắc', 'Nguyễn Thị Hoa', 'Thôn Đông, TDP Bích Động'
    moi, cu = tmp_path / 'TDP Bích Động_1.xlsx', tmp_path / 'TDP Bích Động_2.xlsx'
    make_tdp(moi, [('1_1', 1, 1, 1, nfd(chu), nfd(f' {dc} '), 100, 'ODT', None), ('1_2', 2, 1, 2, nfd(chu2), dc, 50, 'ODT', None)])
    make_tdp(cu, [('1_1', 1, 1, 1, chu, dc, 100, 'ODT', None)])
    df = stage1.read_two_row_header_sheet(openpyxl.load_workbook(moi, data_only=True).active)
    assert df['Thông tin chủ'].tolist() == [chu, chu2] and df['Địa chỉ thửa đất chi tiết'].tolist() == [dc, dc]
    assert df['Diện tích'].tolist() == [100, 50]                                   # ô số giữ kiểu
    # file đã xử lý: tên sheet và tiêu đề cột gõ dấu rời, --da-xu-ly-sheet gõ dấu gộp
    q = tmp_path / 'dxl.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = nfd('BIỂU 01')
    ws.append(['Số TT', nfd('Số hiệu tờ trên bản đồ địa chính'), nfd('Số thứ tự thửa trên bản đồ địa chính'), nfd('Địa chỉ thửa đất')])
    ws.append([None] * 4)
    ws.append([None] * 4)
    ws.append([1, 1, 2, nfd('TDP Đông Lương')])
    wb.save(q)
    keys = stage1.read_processed_keys(q, {}, sheet='BIỂU 01')
    assert set(keys) == {'1_2'} and keys['1_2'][0]['dia_chi'] == 'TDP Đông Lương'
    kt, bao = load_script('0_kiem_tra.py'), []
    kt.check_excel(lambda muc, m: bao.append((muc, m)), 'Đã xử lý', q, required_sheet='BIỂU 01')
    assert bao[-1][0] == kt.OK, bao
    kt.check_excel(lambda muc, m: bao.append((muc, m)), 'TDP mới', moi)
    assert bao[-1][0] == kt.OK, bao
    out = tmp_path / 'out'
    cmd = [sys.executable, '-X', 'utf8', str(SCRIPTS / '1_process_land_data.py'), '--moi', str(moi), '--cu', str(cu), '--da-xu-ly', str(q),
           '--da-xu-ly-sheet', 'BIỂU 01', '--run-id', 'test', '--tdp', nfd('  Bích   Động '), '--out-dir', str(out), '--log-dir', str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
    assert proc.returncode == 0, proc.stdout + proc.stderr
    kb = pd.read_excel(out / 'PHAN_LOAI_DAT.xlsx', sheet_name='Khác biệt trùng khóa', header=1)
    assert kb['Khác biệt'].tolist() == ['Trùng hoàn toàn']                          # trước đây: "Thông tin chủ: … ≠ …" vì NFD ≠ NFC
    do = pd.read_excel(out / 'PHAN_LOAI_DAT.xlsx', sheet_name='Đất ở - Có chủ', header=1)
    assert do['Thông tin chủ'].tolist() == [chu] and do['TDP'].tolist() == ['Bích Động']   # 1_2 đã xử lý → loại
    assert all(la_nfc(v) for v in do['Địa chỉ thửa đất chi tiết'])
    assert json.loads((out / 'phan_loai.json').read_text(encoding='utf-8'))['tdp'] == 'Bích Động'


# ---------------------------------------------------------------- Bước 2
def _phan_loai_xlsx(path, dong):
    """PHAN_LOAI_DAT giả: sheet 'Đất ở - Có chủ' tiêu đề hai dòng, mỗi dict một thửa theo cột nguồn Bước 2."""
    cot = ['Mã tờ-thửa', 'TDP', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Mã loại đất', 'Tên loại đất', 'Diện tích', 'Tên chủ', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết']
    with pd.ExcelWriter(path) as w:
        pd.DataFrame([[''] * len(cot), cot] + [[d.get(c, '') for c in cot] for d in dong]).to_excel(w, sheet_name='Đất ở - Có chủ', index=False, header=False)


def test_buoc2_nguon_va_so_nfd(tmp_path):
    """read_source / read_existing trả chuỗi NFC (cột số giữ kiểu); merge so TDP bằng chuan_tdp nên dòng TDP khác gõ dấu rời không bị
    coi là mất nguồn; sổ sửa tay bằng dấu rời không sinh xung đột giả."""
    T = load_script('2_gcn_tracker.py')
    chu = 'Phạm Văn Sắc'
    src_p = tmp_path / 'PHAN_LOAI_DAT.xlsx'
    _phan_loai_xlsx(src_p, [{'Mã tờ-thửa': '1_1', 'TDP': nfd('Bích Động'), 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1, 'Mã loại đất': 'ODT',
                             'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 100.0, 'Thông tin chủ': nfd(chu),
                             'Địa chỉ thửa đất chi tiết': nfd(' Thôn Đông ')}])
    src = T.read_source(src_p)
    assert src.loc[0, 'Thông tin chủ'] == chu and src.loc[0, 'TDP'] == 'Bích Động' and src.loc[0, 'Địa chỉ thửa đất chi tiết'] == 'Thôn Đông'
    assert float(src.loc[0, 'Diện tích']) == 100.0
    so = tmp_path / 'THEO_DOI_GCN.xlsx'
    df, c, _, _ = T.merge(src, None)
    T.write_tracker(df, c, so)
    wb = openpyxl.load_workbook(so)
    ws = wb[T.TRACKER_SHEET]
    hm = {o.value: i for i, o in enumerate(ws[1], 1)}
    ws.cell(2, hm['Thông tin chủ'], nfd(chu))                    # người dùng sửa sổ trong Excel bằng dấu tổ hợp
    ws.cell(2, hm['TDP'], nfd('Bích Động'))
    ws.cell(2, hm['Xác minh chủ'], nfd('Đã xác minh'))
    dong = {k: None for k in T.ALL_COLUMNS}
    dong.update({'STT': 2, 'Mã tờ-thửa': '1_2', 'TDP': nfd('Dục Quang'), 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 2,
                 'Mã loại đất': 'ODT', 'Diện tích': 50, 'Thông tin chủ': 'B', 'Sheet nguồn': 'Đất ở - Có chủ'})
    ws.append([dong[k] for k in T.ALL_COLUMNS])                  # thửa của TDP khác
    wb.save(so)
    ex = T.read_existing(so)
    assert ex.loc[0, 'Thông tin chủ'] == chu and ex.loc[0, 'Xác minh chủ'] == 'Đã xác minh' and ex.loc[1, 'TDP'] == 'Dục Quang'
    df, c, n_moi, n_cu = T.merge(src, ex)
    assert c == [] and (n_moi, n_cu) == (0, 2)                   # không xung đột giả, 1_2 thuộc TDP khác không bị báo mất nguồn
    assert list(df['TDP']) == ['Bích Động', 'Dục Quang'] and df.loc[0, 'Xác minh chủ'] == 'Đã xác minh'


# ---------------------------------------------------------------- Bước 3
def test_buoc3_so_nfd_van_tao_don(tmp_path, monkeypatch):
    """Sổ gõ dropdown bằng dấu tổ hợp vẫn đủ điều kiện tạo đơn; tên file đơn dạng NFC; đơn cũ tên NFD (tạo trước 28/10/2026) được dời
    sang _cu_<giờ>/ một lần vì không trùng tên mới trên đĩa."""
    import kho
    from test_buoc3 import _chay, _don, _so
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    _so(so, {'Chủ sử dụng xác minh': nfd('Phạm Văn Sắc'), 'Xác minh chủ': nfd('Đã xác minh'), 'Tình trạng cấp GCN': nfd('Chưa cấp'),
             'Đồng sử dụng': nfd('Không'), 'Địa chỉ thường trú': nfd('TDP Bích Động')})
    (out / 'dat_o').mkdir(parents=True)
    (out / 'dat_o' / nfd('Don_Phạm_Văn_Sắc_To1_Thua1.docx')).write_bytes(b'cu')
    _chay(monkeypatch, so, out)
    assert _don(out / 'dat_o') == ['Don_Phạm_Văn_Sắc_To1_Thua1.docx'] and all(la_nfc(f.name) for f in (out / 'dat_o').glob('*.docx'))
    cu = list(out.glob('_cu_*'))
    assert len(cu) == 1 and _don(cu[0] / 'dat_o') == [nfd('Don_Phạm_Văn_Sắc_To1_Thua1.docx')]
    ly_do = list(out.glob('LY_DO_CHUA_TAO_*.xlsx'))
    assert len(ly_do) == 1 and len(pd.read_excel(ly_do[0])) == 0


# ---------------------------------------------------------------- OCR
def test_ocr_text_nfd_ve_nfc_o_bien(tmp_path):
    """fold() giữ độ dài để truy ngược nên không chuẩn hóa được: text NFD qua fold còn dấu rời, nhãn/regex không khớp → NFC phải ở biên
    (llm_page, _fill_words, text_layer, dia_chi._f)."""
    from ocr import dia_chi, extract
    from test_ocr_modules import CCCD_FRONT
    assert extract.fold('Họ và tên') == 'ho va ten' and extract.fold(nfd('Họ và tên')) != 'ho va ten'
    assert extract.OWNER_RE.search('Ông Nguyễn Văn A') and not extract.OWNER_RE.search(nfd('Ông Nguyễn Văn A'))
    img = tmp_path / 'X-GT_p1.png'
    Image.new('RGB', (60, 40), 'white').save(img)
    pr, why = extract.llm_page(img, 'X-GT.pdf', 1, transcribe=lambda p, **kw: (nfd(CCCD_FRONT), 'fake:model'))   # model chép dấu rời
    assert why == '' and pr.text == unicodedata.normalize('NFC', CCCD_FRONT) and la_nfc(pr.text)
    card = extract.parse_gt_page(pr)[0]
    assert card['ho_ten']['value'] == 'NGUYỄN VĂN GIẢ' and card['so_dinh_danh']['value'] == '012345678901'
    pr2 = extract.PageRead(file='f', page=1)
    tu = [nfd('Họ'), nfd('và'), nfd('tên'), 'NGUYỄN']
    extract._fill_words(pr2, {'text': tu, 'conf': ['90'] * 4, 'block_num': [1] * 4, 'par_num': [1] * 4, 'line_num': [1, 1, 1, 2],
                             'left': [0, 10, 20, 0], 'top': [0, 0, 0, 20], 'width': [8] * 4, 'height': [10] * 4})
    assert pr2.text == 'Họ và tên\nNGUYỄN' and all(pr2.text[s:e] == pr2.words[i].text for s, e, i in pr2.offsets)   # offset khớp sau NFC
    assert extract.fold(pr2.text).startswith('ho va ten')
    r = dia_chi.chuan_hoa(nfd('Thôn Đông, TT Bích Động, huyện Việt Yên, Tỉnh Bắc Giang'))
    assert r['ok'] and r['X'] == 'TDP Đông Lương, Phường Việt Yên, TP. Bắc Ninh'


def _dong_ra_soat(_id, ma, **kw):
    from ocr import review
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf', '_rel': 'Chủ trên GCN',
              '_so_trang': '1 / 1', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {}})
    r.update(kw)
    return r


def test_bang_ra_soat_doc_nfd_va_so_bao_cao(tmp_path):
    """Bảng rà soát sửa tay trong Excel bằng dấu tổ hợp (tiêu đề, trạng thái, tên) đọc ra NFC; Bước 5 không ghi "Người kiểm sửa" khi chỉ
    khác cách gõ dấu; chấm điểm so chuỗi sau NFC."""
    from ocr import review
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, [_dong_ra_soat('HS1#1', 'HS1', H='PHẠM VĂN SẮC'), _dong_ra_soat('HS2#1', 'HS2', H='B')], [], {'HS1': (1, 1), 'HS2': (1, 1)})
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    hm = review._header_map(ws)
    ws.cell(1, hm['Trạng thái rà soát'], nfd('Trạng thái rà soát'))
    ws.cell(2, hm['Trạng thái rà soát'], nfd('Đã kiểm'))
    ws.cell(2, hm['H · Họ và tên'], nfd('PHẠM VĂN SẮC'))
    ws.cell(3, hm['Trạng thái rà soát'], 'Lạ')
    wb.save(p)
    rows = review.read_review(p, full=True)
    assert rows[0]['_trang_thai'] == review.STATUS_DA and rows[0]['H'] == 'PHẠM VĂN SẮC' and rows[1]['_trang_thai'] == 'Lạ'
    assert review.update_review(p, {'HS1#1': {'_ghi_chu': nfd('đã xem')}}, backup_dir=tmp_path / 'bk') == (1, 0)
    assert review.read_review(p)[0]['_ghi_chu_kiem'] == 'đã xem'
    xuat = load_script('5_export_ocr_report.py')
    assert xuat._same('Phạm Văn Sắc', nfd('Phạm Văn Sắc')) and not xuat._same('Phạm Văn Sắc', 'Phạm Văn Sắt')
    dg = load_script('danh_gia_ocr.py')
    assert dg._s(nfd(' Thôn Đông ')) == 'Thôn Đông' and dg._eq('X', nfd('Thôn Đông'), 'Thôn Đông') and not dg._eq('X', 'Thôn Đông', 'Thôn Tây')


# ---------------------------------------------------------------- kho Drive
def test_kho_nhan_file_tai_tay_ten_nfd_va_khoa():
    """File tải tay trên web (không có gp) mang tên gõ dấu tổ hợp: thong_tin / liet_ke nhận ra, đường dẫn logic trả về NFC — không tải lại
    thành bản trùng; tên khóa thuê băm sau NFC."""
    from kho import chia_se, dinh_danh as dd, khoa
    from kho.kho_gia import MayChuGia
    from test_kho import AN, DB, KHO, kho_cua
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    kho_cua(m, KHO).tao_thu_muc(DB)
    chia_se.cap_quyen(kho_cua(m, KHO), DB, AN)
    an = kho_cua(m, AN)
    cha = an.tao_thu_muc(f'{DB}/dau_vao/excel')
    f = an.dr.tao({'name': nfd('TDP Bích Động.xlsx'), 'parents': [cha.id], 'mimeType': dd.MIME_XLSX})
    p = f'{DB}/dau_vao/excel/TDP Bích Động.xlsx'
    t = an.thong_tin(p)
    assert t is not None and t.id == f['id'] and t.duong_dan == p and la_nfc(t.duong_dan)
    assert an.thong_tin(nfd(p)).id == f['id'] and an.trung == []
    assert [x.duong_dan for x in an.liet_ke(f'{DB}/dau_vao/excel')] == [p]
    assert khoa._gl(nfd('t/p:so_theo_doi')) == khoa._gl('t/p:so_theo_doi')


# ---------------------------------------------------------------- lớp core của giao diện
def test_tracker_io_so_nfd(tmp_path):
    from core import tracker_io
    from test_tracker_io import _tracker
    T = tracker_io.T
    p = _tracker(tmp_path)
    wb = openpyxl.load_workbook(p)
    ws = wb[T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    ws.cell(2, hm['Thông tin chủ'], nfd('Nguyễn Văn A'))
    ws.cell(2, hm['Tình trạng cấp GCN'], nfd('Chưa cấp'))
    ws.cell(1, hm['Ghi chú'], nfd('Ghi chú'))                       # cả tiêu đề gõ lại
    wb.save(p)
    rows, _ = tracker_io.load(p)
    assert rows[0]['Thông tin chủ'] == 'Nguyễn Văn A' and rows[0]['Tình trạng cấp GCN'] == 'Chưa cấp'
    assert rows[0]['Kiểm tra'].startswith('Chưa cấp GCN')             # quy tắc tính được trên giá trị gõ dấu tổ hợp
    assert tracker_io.check_rules({'Tình trạng cấp GCN': nfd('Chưa cấp'), 'Đã thu GCN': 'Chưa'}).startswith('Chưa cấp GCN')
    assert tracker_io.validate({'1_1': {'Đồng sử dụng': nfd('Không')}}) == []
    edited = [dict(r) for r in rows]
    edited[0]['Ghi chú'] = nfd('đã gọi')                             # giá trị mới gõ dấu rời → ghi dạng NFC
    edited[0]['Xác minh chủ'] = nfd('Chưa xác minh')                 # gõ lại y hệt bằng dấu rời: không phải thay đổi
    ch = tracker_io.diff(rows, edited)
    assert ch == {'1_1': {'Ghi chú': 'đã gọi'}}
    assert tracker_io.apply_changes(p, ch, backup_dir=tmp_path / 'bk') == 1
    assert openpyxl.load_workbook(p)[T.TRACKER_SHEET].cell(2, hm['Ghi chú']).value == 'đã gọi'
    assert tracker_io.khoa_tim(rows[0]) == '1_1 nguyen van a nguyen van a'
    assert config.khong_dau(nfd('văn A')) in tracker_io.khoa_tim(rows[0])


def test_ban_do_cap_nhat_tdp_bo_nfd(tmp_path, dia_ban_tam):
    from core import ban_do as BD
    p = tmp_path / 'CAP_NHAT_THUA.xlsx'
    BD.luu_cap_nhat(p, '81_1', 81, 1, {'Chủ sử dụng xác minh': nfd(' Phạm Văn Sắc '), 'Xác minh chủ': nfd('Đã xác minh')}, backup_dir=tmp_path / 'sl')
    d = BD.nap_cap_nhat(p)
    assert d['81_1']['Chủ sử dụng xác minh'] == 'Phạm Văn Sắc' and d['81_1']['Xác minh chủ'] == 'Đã xác minh'    # ghi NFC
    wb = openpyxl.load_workbook(p)
    ws = wb[BD.CAP_NHAT_SHEET]
    ws.cell(1, 5, nfd('Xác minh chủ'))                                  # sửa tay trong Excel bằng dấu rời, cả tiêu đề
    ws.cell(2, 5, nfd('Đã xác minh'))
    wb.save(p)
    d = BD.nap_cap_nhat(p)
    assert d['81_1']['Xác minh chủ'] == 'Đã xác minh' and BD.trang_thai({'Sheet nguồn': 'NN - Chưa có chủ'}, d['81_1']) == 'Đã xác minh'
    assert BD.trang_thai(None, {'Xác minh chủ': nfd('Đã xác minh')}) == 'Đã xác minh'
    assert BD.kiem_cap_nhat({'Xác minh chủ': nfd('Đã xác minh'), 'Chủ sử dụng xác minh': 'A'}) == []
    with pytest.raises(ValueError):
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Xác minh chủ': nfd('Đã xác minh'), 'Chủ sử dụng xác minh': ' '}, backup_dir=tmp_path / 'sl')
    # Bước 1 nhiều TDP: TDP đang chọn gõ dấu rời / khác hoa thường vẫn là TDP đó
    a = {'81_1': {'Mã tờ-thửa': '81_1', 'Số tờ bản đồ': '81', 'Số thứ tự thửa đất': '1', 'Tên chủ': 'A', 'Mã loại đất': 'ODT', 'Diện tích': '100'}}
    b = {'81_1': {**a['81_1'], 'Tên chủ': 'Bà B'}}

    def ghi(ten, recs):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Đất ở - Có chủ'
        ws.append([''] * len(BD.GD1_COT))
        ws.append(BD.GD1_COT)
        for r in recs.values():
            ws.append([r.get(c, '') for c in BD.GD1_COT])
        wb.save(tmp_path / ten)
        return tmp_path / ten
    cac = [('Bích Động', ghi('a.xlsx', a)), ('Dục Quang', ghi('b.xlsx', b))]
    g = BD.nap_gd1_theo_tdp(cac, nfd('dục quang'))
    assert g['81_1']['TDP'] == 'Dục Quang' and g['81_1']['Tên chủ'] == 'Bà B' and g['81_1']['Trùng TDP'] == 'Bích Động'
    assert not BD.ngoai_pham_vi(g['81_1'], nfd('DỤC QUANG')) and BD.ngoai_pham_vi(g['81_1'], 'Bích Động')
    # bộ bản đồ: tên lưu NFC gọn khoảng trắng, trùng tên xét không phân biệt cách gõ dấu / hoa thường
    ma, cfg = BD.tao_bo(nfd('Sau  quy hoạch'))
    assert cfg['bo'][ma]['ten'] == 'Sau quy hoạch'
    with pytest.raises(ValueError):
        BD.tao_bo(nfd('SAU QUY HOẠCH'))
    assert BD.doi_bo(ma, ten=nfd(' Sau quy  hoạch 2026 '))['bo'][ma]['ten'] == 'Sau quy hoạch 2026'
    assert BD._khac_nhau({'chu': nfd('Phạm Văn Sắc'), 'ma_loai_dat': 'ODT', 'dien_tich_tinh': 10.0},
                         {'chu': 'PHẠM VĂN  SẮC', 'ma_loai_dat': 'ODT', 'dien_tich_tinh': 10.0}) == []
    assert BD._khac_nhau({'chu': 'A', 'ma_loai_dat': 'ODT'}, {'chu': 'B', 'ma_loai_dat': 'ODT'}) == ['chủ "B" → "A"']


def test_ra_soat_core_va_commands_nfd(dia_ban_tam):
    from core import commands, ra_soat
    from ocr import review
    row = {c: '' for c, _ in review.DATA_COLUMNS}
    row.update({'_trang_thai': review.STATUS_CHUA, '_ghi_chu_kiem': 'xem', 'H': 'PHẠM VĂN SẮC'})
    assert ra_soat.tinh_thay_doi(row, {'H': nfd('PHẠM VĂN SẮC')}, review.STATUS_CHUA, nfd('xem')) == {}       # chỉ khác cách gõ dấu
    assert ra_soat.tinh_thay_doi(row, {'H': nfd('PHẠM VĂN SẮT')}, review.STATUS_DA, 'xem') == {'H': 'PHẠM VĂN SẮT', '_trang_thai': review.STATUS_DA}
    script, args, _ = commands._build_argv(1, {'moi': 'a.xlsx', 'run_id': nfd(' phiên_1 '), 'tdp': nfd('  bích   động ')})
    assert args[args.index('--dot') + 1] == 'phiên_1' and args[args.index('--tdp') + 1] == 'bích động'


# ---------------------------------------------------------------- trang Streamlit (AppTest)
def _app_test():
    return pytest.importorskip('streamlit.testing.v1').AppTest


def _gd1_xlsx(cfg, ma_dot='dot1'):
    """Kết quả Bước 1 giả cho trang Bản đồ: 81_1 có chủ, 81_2 NN chưa chủ (như test_ui_pages)."""
    td = cfg.thu_muc_dot(ma_dot)
    td['PHAN_LOAI'].mkdir(parents=True)
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
    with pd.ExcelWriter(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot, [1, '81_1', None, 'Anh A', 81, 1, 'A', '', 100.0, 'ODT', '']]).to_excel(
            w, sheet_name='Đất ở - Có chủ', index=False, header=False)
        pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', '']]).to_excel(
            w, sheet_name='NN - Chưa có chủ', index=False, header=False)
    return td


def test_app_tdp_nfd_trong_log_khong_lap_va_luu_nfc(dia_ban_tam):
    """phan_loai.json cũ ghi TDP dạng NFD và cau_hinh.json cũng NFD: ô Tổ dân phố chỉ còn MỘT mục dạng NFC (trước đây hai mục trông
    giống nhau và chọn mục NFD là app rerun mãi), đổi chọn rồi chọn lại ghi cau_hinh.json dạng NFC."""
    AppTest = _app_test()
    cfg = dia_ban_tam
    td = cfg.thu_muc_dot('d1')
    td['PHAN_LOAI'].mkdir(parents=True)
    (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    (td['PHAN_LOAI'] / 'phan_loai.json').write_text(json.dumps({'tdp': nfd('Bích Động')}, ensure_ascii=False), encoding='utf-8')
    ch = cfg.DATA_ROOT / 'data' / 'cau_hinh.json'
    ch.write_text(json.dumps({'dia_ban': 't/p', 'tdp': {'t/p': nfd('Bích Động')}}, ensure_ascii=False), encoding='utf-8')
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    o = at.selectbox(key='tdp_chon')
    assert o.value == 'Bích Động' and o.options == ['(cả xã)', 'Bích Động'] and la_nfc(o.value)
    assert cfg.chon_tdp('t/p') == 'Bích Động'                                             # chon_tdp trả NFC dù file ghi NFD
    o.select('(cả xã)').run()
    assert not at.exception, at.exception
    at.selectbox(key='tdp_chon').select('Bích Động').run()
    assert not at.exception, at.exception
    tdp = json.loads(ch.read_text(encoding='utf-8'))['tdp']['t/p']
    assert tdp == 'Bích Động' and la_nfc(tdp) and at.selectbox(key='tdp_chon').value == 'Bích Động'


def test_map_card_cap_nhat_nfd_khong_vo_khong_tu_luu(dia_ban_tam):
    """CAP_NHAT_THUA.xlsx sửa tay: giá trị dropdown gõ dấu rời → thẻ thửa hiện đúng, mở thẻ không tự ghi file; giá trị ngoài danh mục →
    ô trống + cảnh báo thay vì ValueError vỡ trang, cũng không tự ghi."""
    AppTest = _app_test()
    from core import ban_do as BD
    from test_ui_pages import _thua, _to_json
    tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])), encoding='utf-8')
    _gd1_xlsx(dia_ban_tam)
    p = dia_ban_tam.BAN_DO_CAP_NHAT
    BD.luu_cap_nhat(p, '81_1', 81, 1, {'Chủ sử dụng xác minh': 'Phạm Văn Sắc', 'Xác minh chủ': 'Đã xác minh'})
    BD.luu_cap_nhat(p, '81_2', 81, 2, {'Chủ sử dụng xác minh': 'B', 'Xác minh chủ': 'Đã xác minh'})
    wb = openpyxl.load_workbook(p)
    ws = wb[BD.CAP_NHAT_SHEET]
    ws.cell(2, 4, nfd('Phạm Văn Sắc'))
    ws.cell(2, 5, nfd('Đã xác minh'))
    ws.cell(3, 5, 'Xác minh rồi')
    wb.save(p)
    truoc = p.read_bytes()
    at = AppTest.from_file(str(PAGES / '5_ban_do.py'), default_timeout=60)
    at.session_state['to_truoc'] = '81'
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_1'}
    at.run()
    assert not at.exception, at.exception
    xm = lambda: next(s for s in at.selectbox if s.label == 'Xác minh chủ')  # noqa: E731
    chu = lambda: next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh')  # noqa: E731
    assert xm().value == 'Đã xác minh' and chu().value == 'Phạm Văn Sắc' and not at.warning
    assert p.read_bytes() == truoc                                       # mở thẻ không tự lưu
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_2'}
    at.run()
    assert not at.exception, at.exception
    assert xm().value == '' and chu().value == 'B' and any('ngoài danh mục' in w.value for w in at.warning)
    assert p.read_bytes() == truoc


def test_review_page_trang_thai_nfd_va_la(dia_ban_tam):
    """Trang Rà soát OCR: trạng thái gõ dấu tổ hợp trong Excel đọc thành "Đã kiểm" (lọc, thống kê đúng); trạng thái ngoài danh mục
    không vỡ trang — ô radio về Chưa kiểm."""
    AppTest = _app_test()
    from ocr import review
    td = dia_ban_tam.thu_muc_dot('dot1')
    b = td['DOT']
    for ma in ('HS1', 'HS2'):
        (b / 'ho_so' / ma).mkdir(parents=True)
        for loai in ('GCN', 'GT'):
            Image.new('RGB', (60, 40), 'white').save(b / 'ho_so' / ma / f'{ma}-{loai}_p1.png')
    (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
    p = b / 'ra_soat.xlsx'
    review.write_review(p, [_dong_ra_soat('HS1#1', 'HS1', H='A'), _dong_ra_soat('HS2#1', 'HS2', H='B')], [], {'HS1': (1, 1), 'HS2': (1, 1)})
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    hm = review._header_map(ws)
    ws.cell(2, hm['Trạng thái rà soát'], nfd('Đã kiểm'))
    ws.cell(3, hm['Trạng thái rà soát'], 'Lạ')
    wb.save(p)
    at = AppTest.from_file(str(PAGES / '3_ra_soat_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any('Không có dòng khớp bộ lọc' in i.value for i in at.info)          # mặc định chỉ Chưa kiểm: không dòng nào
    at.multiselect(key='ra_soat_f_status').set_value([]).run()
    assert not at.exception, at.exception
    # thanh trạng thái (03/11/2026): NFD đọc thành Đã kiểm; trạng thái lạ tính Chưa kiểm
    assert any('Đã xong 1/2' in m.value and '✔ 1</em> đã kiểm' in m.value and '○ 1</em> chưa kiểm' in m.value for m in at.markdown)
    tt = lambda: next(r for r in at.radio if r.label == 'Trạng thái rà soát')    # noqa: E731 (form có thêm radio K · Giới tính)
    assert tt().value == review.STATUS_DA                                         # NFD trong file → NFC
    next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').select_index(1).run()
    assert not at.exception, at.exception
    assert at.session_state['cur_dot1_ra_soat.xlsx'] == 'HS2#1' and tt().value == review.STATUS_CHUA   # "Lạ" → Chưa kiểm


def test_so_theo_doi_tim_khong_dau_nfd(dia_ban_tam):
    """Ô Tìm của trang Sổ theo dõi gấp dấu hai phía: gõ có dấu (NFC hay NFD) hay không dấu đều tìm thấy."""
    AppTest = _app_test()
    from core import paths
    T = paths.load_script('2_gcn_tracker.py')
    src = pd.DataFrame([{'Mã tờ-thửa': '1_1', 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1, 'Mã loại đất': 'ODT',
                         'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 100.0, 'Tên chủ': '', 'Thông tin chủ': 'Phạm Văn Sắc',
                         'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'},
                        {'Mã tờ-thửa': '1_2', 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 2, 'Mã loại đất': 'ODT',
                         'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 50.0, 'Tên chủ': 'Nguyễn Thị Hoa', 'Thông tin chủ': '',
                         'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'}])
    df, c, _, _ = T.merge(src, None)
    dia_ban_tam.THEO_DOI_DIR.mkdir(parents=True)
    T.write_tracker(df, c, dia_ban_tam.THEO_DOI_PATH)
    at = AppTest.from_file(str(PAGES / '4_so_theo_doi.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception

    def khoa():
        v = at.dataframe[0].value                         # st.data_editor hiện ra như Dataframe; không dòng khớp → bảng rỗng không cột
        return v['Mã tờ-thửa'].tolist() if 'Mã tờ-thửa' in v.columns else []
    o = next(t for t in at.text_input if t.label.startswith('Tìm Mã tờ-thửa'))
    assert khoa() == ['1_1', '1_2']
    for go, mong in ((nfd('sắc'), ['1_1']), ('pham van', ['1_1']), ('Sắc', ['1_1']), ('NGUYEN thi', ['1_2']), ('1_2', ['1_2']), ('xyz', [])):
        o.set_value(go).run()
        assert not at.exception, at.exception
        assert khoa() == mong, go
