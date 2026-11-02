"""OCR theo đơn vị (người dùng chốt 29/10/2026) trên máy và trên kho Drive giả: đơn vị = tổ dân phố / xóm ("(cả xã)" → phường/xã),
một chỗ chứa hồ sơ dau_vao/ho_so_quet/<đơn vị>/<Mã>/ và một phiên lâu dài dot/ocr_<đơn vị>; tải thêm bao nhiêu lần cũng vào đó, Bước 4
chỉ OCR hồ sơ chưa OCR (ở phiên này hay phiên cũ nào của địa bàn), nối dòng vào bảng rà soát đang có (giữ chỉnh sửa), file thay → bỏ
qua + cảnh báo, --ghi-de OCR lại cả đơn vị, lệnh cũ không --don-vi giữ hành vi cũ, Bước 5 xuất đủ. Tải lên: PDF rời / thư mục <Mã>/
(file chỉ tên loại) / lẫn lộn / ZIP. Trên kho: bộ chạy kéo manifest + tong_ket, chỉ kéo PDF của hồ sơ chưa OCR, nối dòng vào Google
Sheet. OCR giả, dữ liệu bịa, không gọi 9router hay Google thật."""

import io
import json
import sys
import zipfile
from datetime import date
from types import SimpleNamespace

import openpyxl
import pytest
from pypdf import PdfWriter

import config
from conftest import load_script
from ocr import extract, ingest, review

DV = 'Tổ A'
PHIEN = 'ocr_to_a'
DU = dict(C='AB 000001', D=date(2020, 1, 1), E='CN 1', H='NGUYEN VAN GIA', I='012345678901', J=date(1980, 2, 2), K='Nam', T='5',
          U='12', AA=86.3, AY='Loại 4')


def P(tag):
    """PDF một trang trắng, nội dung khác nhau theo tag (tiêu đề) — cùng độ dài khi tag cùng độ dài."""
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.add_metadata({'/Title': f'ho so {tag}'})
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _dong(ma, n=1):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update(DU)
    r.update({'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_file_gcn': f'{ma} - GCN.pdf', '_file_gt': f'{ma} - GT.pdf', '_rel': 'Chủ trên GCN',
              '_so_trang': '1 / 1', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {}})
    return r


def ocr_gia(b4, goi, hong=()):
    """Như process_ho_so: kiểm PDF đã tiếp nhận nằm trong ho_so/<Mã>/, ghi <Mã>.json (documents có sha256 như thật), trả (dòng, số vấn
    đề, thống kê). Mã trong `hong` ném lỗi (pdfium giả). Chữ ký như process_ho_so (OCR theo đơn vị truyền thêm id_dau, theo_don_vi)."""
    def ocr(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract', id_dau=1, theo_don_vi=False):
        goi.append(ma)
        if ma in hong:
            raise RuntimeError(f'pdfium: không đọc được {ma} (lỗi giả)')
        for loai in ('GCN', 'GT'):
            for e in docs[loai]:
                assert (ho_so_dir / e.duong_dan).is_file(), e.duong_dan
        d = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
        d.mkdir(parents=True, exist_ok=True)
        r = _dong(ma)
        hs = {'ma_ho_so': ma, 'rows': [r], 'issues': [], 'people': [], 'certificate': None,
              'documents': [{'file': e.ten_file, 'loai': loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
                             'pages': [{'page': 1, 'status': 'ok', 'engine': 'llm', 'text': 'giả'}]}
                            for loai in ('GCN', 'GT') for e in docs[loai]]}
        (d / f'{ingest.safe_stem(ma)}.json').write_text(json.dumps(review.sach_sau(extract.to_jsonable(hs)), ensure_ascii=False),
                                                         encoding='utf-8')
        st = {k: 0 for k in b4.TRANG_KEYS}
        st.update({'trang_ok': 2, 'trang_llm': 2, 'giay': 0.1})
        return [r], 0, st
    return ocr


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


def _chuan_bi(b4, monkeypatch, goi, hong=()):
    monkeypatch.setattr(b4, 'process_ho_so', ocr_gia(b4, goi, hong))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng


def _chay(b4, monkeypatch, capsys, *tham_so):
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dia-ban', 't/p', '--engine', 'llm', *tham_so])
    capsys.readouterr()
    b4.main()
    return capsys.readouterr().out


def _bang(p):
    """{ID dòng: dict theo tiêu đề} của tab Rà soát."""
    ws = openpyxl.load_workbook(p)[review.SHEET]
    hm = [c.value for c in ws[1]]
    return {r[0]: dict(zip(hm, r)) for r in ws.iter_rows(min_row=2, values_only=True) if r[0]}


def _ba_ho_so(nguon):
    """Ba hồ sơ: PDF rời đúng cú pháp (HS1), thư mục <Mã>/ chỉ tên loại kèm thư mục chọn khi tải cả thư mục (HS2), lẫn lộn (HS3)."""
    return ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')),
                               ('Đợt 1/HS2/GCN.pdf', P('2g')), ('Đợt 1/HS2/GT_1.pdf', P('2t')),
                               ('HS3 - GCN.pdf', P('3g')), ('HS3/GT.pdf', P('3t')),
                               ('ghi chu.pdf', b'x'), ('anh.jpg', b'x')], nguon)


# ---------------------------------------------------------------- config: đơn vị, phiên, nguồn
def test_don_vi_phien_va_thu_muc_nguon(dia_ban_tam):
    assert config.phien_ocr_cua('Bích Động') == 'ocr_bich_dong' and config.phien_ocr_cua('  Tổ   12 ') == 'ocr_to_12'
    assert config.phien_ocr_cua('Xóm Đồng') == config.phien_ocr_cua('xóm đồng')
    assert config.thu_muc_nguon_ocr('Bích  Động') == config.INPUT_HO_SO / 'Bích Động'
    assert not config.loi_ma_phien(config.phien_ocr_cua('Bích Động'))
    for sai in ('', '  ', 'a:b', 'a/b', '..', 'Tổ 1.', '!!!', 'CON', 'nul.txt'):
        assert config.loi_don_vi(sai), sai
        with pytest.raises(ValueError):
            config.phien_ocr_cua(sai)
    assert config.don_vi_ocr('  Bích Động ') == 'Bích Động'
    assert config.don_vi_ocr('') == 'p'                                   # (cả xã) → tên thư mục phường
    # RV-2: tên có dấu nhớ trong data/cau_hinh.json riêng từng máy — không dùng, mọi máy cùng một đơn vị "(cả xã)"
    config.luu_ten_dia_ban('t/p', 'Tỉnh T', 'Phường Cẩm Lý')
    assert config.don_vi_ocr('') == 'p' and config.phien_ocr_cua(config.don_vi_ocr('')) == 'ocr_p'
    assert config.don_vi_ocr('', tdp_ds=['Bích Động', ' P ']) == 'P'      # TDP trùng tên thư mục phường (xã 2 cấp) là đơn vị cả xã
    assert config.don_vi_ocr('', dia_ban='bac_ninh/cam_ly', tdp_ds=['Cẩm Lý']) == 'Cẩm Lý'
    assert config.don_vi_ocr('Tổ 3', tdp_ds=['P']) == 'Tổ 3'
    assert config.khoa_ma_ho_so('cv  318011') == config.khoa_ma_ho_so('CV 318011')


def test_rv1_hai_don_vi_cung_ma_phien_bi_chan(b4, dia_ban_tam, monkeypatch, capsys):
    """RV-1: 'Xuân Đông' và 'Xuân Động' cùng ra ocr_xuan_dong nhưng là hai thư mục nguồn. Đơn vị OCR trước giữ phiên; đơn vị kia
    (kể cả Ép chạy lại) dừng trước mọi việc ghi — không dồn hồ sơ vào bảng của tổ kia, không dời kết quả của tổ kia vào _cu_; Bước 0
    báo ✗; giao diện thấy trùng (paths.don_vi_trung_phien)."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    a, b = 'Xuân Đông', 'Xuân Động'
    assert config.phien_ocr_cua(a) == config.phien_ocr_cua(b) == 'ocr_xuan_dong'
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g'))], dia_ban_tam.thu_muc_nguon_ocr(a))
    ingest.luu_tai_len([('HS9 - GCN.pdf', P('9g'))], dia_ban_tam.thu_muc_nguon_ocr(b))
    _chay(b4, monkeypatch, capsys, '--don-vi', a)
    td = dia_ban_tam.thu_muc_dot('ocr_xuan_dong')
    assert config.don_vi_khac_cua_phien(td, b) == a and config.don_vi_khac_cua_phien(td, ' xuân  ĐÔNG ') == ''
    for them in ((), ('--ghi-de',)):
        goi.clear()
        with pytest.raises(SystemExit, match=f'đang là phiên OCR của đơn vị "{a}"'):
            _chay(b4, monkeypatch, capsys, '--don-vi', b, *them)
        assert goi == [] and not list(td['DOT'].glob('_cu_*')) and set(_bang(td['RA_SOAT'])) == {'HS1#1'}
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda *x, **y: [])
    kt = load_script('0_kiem_tra.py')
    with pytest.raises(SystemExit):
        kt.main(['--don-vi', b, '--dia-ban', 't/p'])
    assert f'đang là phiên OCR của đơn vị "{a}"' in capsys.readouterr().out
    if str(config.PROJECT_ROOT / 'ui') not in sys.path:
        sys.path.insert(0, str(config.PROJECT_ROOT / 'ui'))
    from core import paths
    monkeypatch.setattr(paths, 'list_tdp', lambda ca_chua_gan=False: {a: ['p1'], b: ['p2'], 'Tổ 3': ['p3']})
    assert paths.don_vi_trung_phien(a) == [b] and paths.don_vi_trung_phien('Tổ 3') == []


# ---------------------------------------------------------------- ingest: tên ngắn, tải lên, sắp xếp
def test_ten_ngan_trong_thu_muc_ma():
    assert ingest.ten_day_du('GCN.pdf', 'CV 318011') == 'CV 318011 - GCN.pdf'
    assert ingest.ten_day_du('gt_2.PDF', 'CV 318011') == 'CV 318011 - gt_2.PDF'
    assert ingest.ten_day_du('GCN1.pdf', 'HS1') == 'HS1 - GCN 1.pdf'
    assert ingest.ten_day_du('GT (1).pdf', 'HS1') == 'HS1 - GT (1).pdf'
    assert ingest.ten_day_du('GTN.pdf', 'HS1') is None                    # loại khác, không phải GT
    assert ingest.ten_day_du('GCN.pdf', 'Bích Động') is None              # thư mục không có số: không phải mã
    assert ingest.ten_day_du('HS1 - GCN.pdf', 'HS1') is None              # đã đủ cú pháp
    assert ingest.ten_dich('HS2/GT.pdf') == 'HS2 - GT.pdf' and ingest.ten_dich('GT.pdf') == 'GT.pdf'
    assert ingest.dich_tai_len('HS1 - GCN_ghi chu.pdf') == ('HS1/HS1 - GCN_ghi chu.pdf', '')
    assert ingest.dich_tai_len('Hồ sơ mới/AA 001/GCN.pdf') == ('AA 001/AA 001 - GCN.pdf', '')
    assert ingest.dich_tai_len('AA 002/AA 001 - GT.pdf') == ('AA 001/AA 001 - GT.pdf', '')     # mã theo tên file đủ cú pháp
    assert ingest.dich_tai_len('Hồ sơ mới/GCN.pdf')[0] is None and 'không giống mã hồ sơ' in ingest.dich_tai_len('Hồ sơ mới/GCN.pdf')[1]
    assert ingest.dich_tai_len('a.docx') == (None, ingest.LOI_LOAI_TAI_LEN)
    assert ingest.dich_tai_len('../HS1 - GCN.pdf')[0] is None


def test_tai_len_zip_kiem_an_toan_va_giai_nen(tmp_path):
    def z(ten_trong):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as f:
            for t in ten_trong:
                f.writestr(t, P(t))
        return buf.getvalue()
    kq = {t: (str(d.relative_to(tmp_path)).replace('\\', '/') if d else None, g)
          for t, d, g in ingest.luu_tai_len([('bo.zip', z(['HS7 - GCN.pdf', 'thu muc/HS8/GT.pdf', 'doc.txt'])),
                                             ('hong.zip', b'PK khong phai zip'), ('tron.zip', z(['../HS9 - GCN.pdf']))], tmp_path)}
    assert kq['bo.zip/HS7 - GCN.pdf'] == ('HS7/HS7 - GCN.pdf', '') and kq['bo.zip/thu muc/HS8/GT.pdf'] == ('HS8/HS8 - GT.pdf', '')
    assert kq['bo.zip/doc.txt'] == (None, ingest.LOI_LOAI_TAI_LEN_ANH)
    assert kq['hong.zip'][0] is None and 'ZIP hỏng' in kq['hong.zip'][1]
    assert kq['tron.zip'][0] is None and 'Path traversal' in kq['tron.zip'][1]
    lai = ingest.luu_tai_len([('HS7 - GCN.pdf', P('HS7 - GCN.pdf')), ('HS7 - GCN.pdf', P('khac'))], tmp_path)   # không đè
    assert 'cùng nội dung' in lai[0][2] and 'KHÁC nội dung' in lai[1][2] and lai[0][1] is None is lai[1][1]


def test_sap_xep_doi_ten_file_chi_ten_loai_tai_cho(tmp_path):
    root = tmp_path / 'Tổ A'
    (root / 'HS2').mkdir(parents=True)
    (root / 'HS2' / 'GCN.pdf').write_bytes(P('2g'))
    (root / 'HS2' / 'GT_1.pdf').write_bytes(P('2t'))
    (root / 'HS1 - GCN.pdf').write_bytes(P('1g'))
    res = {r: (s, n) for r, s, n in ingest.sap_xep_cay(root)}
    assert res['HS2/GCN.pdf'] == ('HS2', '') and res['HS1 - GCN.pdf'] == ('HS1', '')
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob('*.pdf')) == ['HS1/HS1 - GCN.pdf', 'HS2/HS2 - GCN.pdf',
                                                                                   'HS2/HS2 - GT_1.pdf']
    assert [r for r in ingest.sap_xep_cay(root) if r[1]] == []
    ho_so, sai, zips = ingest.phan_tich_nguon(['HS1/HS1 - GCN.pdf', 'HS3/GT.pdf', 'x.pdf', 'a.zip', '_bo_qua/y.pdf', 'README.md'])
    assert ho_so == {'HS1': ['HS1/HS1 - GCN.pdf'], 'HS3': ['HS3/GT.pdf']} and [r for r, _ in sai] == ['x.pdf'] and zips == ['a.zip']


# ---------------------------------------------------------------- Bước 4 theo đơn vị
def test_tai_them_chi_ocr_ho_so_moi_giu_chinh_sua_va_buoc5_xuat_du(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    kq = _ba_ho_so(nguon)
    assert [t for t, d, _ in kq if d is None] == ['ghi chu.pdf', 'anh.jpg']
    assert (nguon / 'HS2' / 'HS2 - GCN.pdf').is_file() and (nguon / 'HS3' / 'HS3 - GT.pdf').is_file()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    assert sorted(goi) == ['HS1', 'HS2', 'HS3'] and 'Nguồn có 3 hồ sơ' in out and 'HOÀN THÀNH OCR ĐƠN VỊ' in out, out
    assert set(_bang(td['RA_SOAT'])) == {'HS1#1', 'HS2#1', 'HS3#1'}
    review.update_review(td['RA_SOAT'], {'HS1#1': {'_trang_thai': review.STATUS_DA, 'H': 'TRAN SUA TAY'},
                                         'HS2#1': {'_trang_thai': review.STATUS_DA}, 'HS3#1': {'_ghi_chu': 'đã xem ảnh'}})
    ingest.luu_tai_len([('HS4 - GCN.pdf', P('4g')), ('HS4 - GT.pdf', P('4t')), ('HS5/GCN.pdf', P('5g'))], nguon)
    (nguon / 'tai lieu.pdf').write_bytes(b'x')                                        # chép tay vào thư mục đơn vị, tên sai
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert sorted(goi) == ['HS4', 'HS5'], goi                                         # chỉ hồ sơ chưa OCR
    assert '⚠ 1 file bỏ qua — Sai cú pháp tên file' in out and 'GT.pdf): tai lieu.pdf' in out, out   # gom theo loại (31/10/2026)
    ct = list(dia_ban_tam.thu_muc_dot(PHIEN)['LOG'].glob('canh_bao_tiep_nhan_*.txt'))                # bản đầy đủ của [0]
    assert len(ct) == 1 and 'tai lieu.pdf: Sai cú pháp' in ct[0].read_text(encoding='utf-8-sig') and ct[0].name in out, out
    assert f'3 hồ sơ đã OCR ở phiên {PHIEN} — bỏ qua: HS1, HS2, HS3' in out, out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS2#1', 'HS3#1', 'HS4#1', 'HS5#1'}
    assert bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_DA and bang['HS1#1']['H · Họ và tên'] == 'TRAN SUA TAY'
    assert bang['HS3#1']['Ghi chú người kiểm'] == 'đã xem ảnh' and bang['HS4#1']['Trạng thái rà soát'] == review.STATUS_CHUA
    assert list(td['RA_SOAT_BACKUP'].glob('*.xlsx')), 'phải sao lưu bảng trước khi nối'
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert sorted(ingest.group_by_ho_so(b4._tu_dict(mf['files']))) == ['HS1', 'HS2', 'HS3', 'HS4', 'HS5'] and mf['don_vi'] == DV
    assert tk['ho_so'] == 5 and tk['dong_sau_tach'] == 5 and tk['trang_ok'] == 10 and len(tk['lan_chay']) == 2
    assert any(e['ten_file'] == 'tai lieu.pdf' and e['trang_thai'] == 'bo_qua' for e in mf['files'])
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)                              # không có gì mới: không OCR, bảng giữ nguyên
    assert goi == [] and len(_bang(td['RA_SOAT'])) == 5

    review.update_review(td['RA_SOAT'], {i: {'_trang_thai': review.STATUS_DA} for i in _bang(td['RA_SOAT'])})
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)                      # không gọi LibreOffice thật
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', PHIEN, '--dia-ban', 't/p'])
    capsys.readouterr()
    b5.main()
    out = capsys.readouterr().out
    assert 'Data gốc 5 dòng' in out, out[-1500:]
    assert list(td['BAO_CAO'].glob('BaoCao_ThuThap_OCR_to_a_*.xlsx')), list(td['BAO_CAO'].iterdir())


def test_ho_so_da_ocr_o_phien_cu_va_file_thay_bi_bo_qua(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    cu = dia_ban_tam.thu_muc_dot('phien_2026-10-28')['HO_SO'] / 'HS6'               # phiên theo ngày làm trước đây
    cu.mkdir(parents=True)
    (cu / 'HS6 - GCN.pdf').write_bytes(P('6g'))
    (cu / 'HS6.json').write_text('{"ma_ho_so": "HS6", "rows": []}', encoding='utf-8')
    _ba_ho_so(nguon)
    ingest.luu_tai_len([('HS6 - GCN.pdf', P('6g'))], nguon)
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert sorted(goi) == ['HS1', 'HS2', 'HS3'] and '1 hồ sơ đã OCR ở phiên phien_2026-10-28 — bỏ qua: HS6' in out, out
    assert not any(i.startswith('HS6') for i in _bang(dia_ban_tam.thu_muc_dot(PHIEN)['RA_SOAT']))
    (nguon / 'HS1' / 'HS1 - GT.pdf').write_bytes(P('1x'))                             # thay file cùng tên (cùng cỡ, khác nội dung)
    ingest.luu_tai_len([('HS2/GT_2.pdf', P('2moi'))], nguon)                          # thêm file cho hồ sơ đã OCR
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and f'⚠ HS1 đã OCR ở phiên {PHIEN} nhưng nguồn có PDF khác bản đã OCR (HS1/HS1 - GT.pdf)' in out, out
    assert '⚠ HS2 đã OCR' in out and 'HS2/HS2 - GT_2.pdf' in out and 'Ép chạy lại' in out
    mf = json.loads(dia_ban_tam.thu_muc_dot(PHIEN)['MANIFEST'].read_text(encoding='utf-8'))
    assert any(e['ten_file'] == 'HS2/HS2 - GT_2.pdf' and 'file khác bản đã OCR' in e['ly_do'] for e in mf['files'])
    assert not any('ghi_de' in x and x['ho_so_moi'] for x in mf['lan_chay'][1:])

    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV, '--ghi-de')                 # Ép chạy lại: OCR lại MỌI hồ sơ của đơn vị
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    assert sorted(goi) == ['HS1', 'HS2', 'HS3', 'HS6'] and list(td['DOT'].glob('_cu_*/ra_soat.xlsx')), out
    assert set(_bang(td['RA_SOAT'])) == {'HS1#1', 'HS2#1', 'HS3#1', 'HS6#1'}
    assert (dia_ban_tam.thu_muc_dot('phien_2026-10-28')['HO_SO'] / 'HS6' / 'HS6.json').is_file()   # phiên cũ để nguyên
    assert len(ingest.group_by_ho_so(b4._tu_dict(json.loads(td['MANIFEST'].read_text(encoding='utf-8'))['files']))['HS2']['GT']) == 2


def test_lenh_cu_khong_don_vi_giu_hanh_vi_cu(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    _ba_ho_so(nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    with pytest.raises(SystemExit, match=f'Đã có kết quả OCR cho phiên {PHIEN}'):
        _chay(b4, monkeypatch, capsys, '--dot', PHIEN, '--source', str(nguon))
    with pytest.raises(SystemExit):
        _chay(b4, monkeypatch, capsys, '--source', str(nguon))
    assert 'cần --dot <mã phiên> hoặc --don-vi' in capsys.readouterr().err
    with pytest.raises(SystemExit, match='chỉ chạy một máy'):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV, '--che-do', 'tong-hop')
    with pytest.raises(SystemExit, match='--don-vi'):
        _chay(b4, monkeypatch, capsys, '--don-vi', 'a:b')


def test_ho_so_loi_lan_sau_ocr_lai_dong_cho_dat_loai_bo(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi, hong={'HS2'})
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    _ba_ho_so(nguon)
    with pytest.raises(SystemExit, match='bấm OCR mới lần nữa'):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS2#0', 'HS3#1'} and bang['HS2#0']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong'
    assert list(json.loads(td['TONG_KET'].read_text(encoding='utf-8'))['ho_so_loi']) == ['HS2']
    goi.clear()
    _chuan_bi(b4, monkeypatch, goi)                                                   # lần sau HS2 đọc được
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == ['HS2'] and '1 dòng "Chưa OCR xong" cũ đặt Loại bỏ' in out, out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS2#0', 'HS2#1', 'HS3#1'}
    assert bang['HS2#0']['Trạng thái rà soát'] == review.STATUS_LOAI and 'Đã OCR lại' in bang['HS2#0']['Ghi chú người kiểm']
    tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert 'ho_so_loi' not in tk and tk['dong_sau_tach'] == 3 and tk['ho_so'] == 3


def test_rv8_ocr_lai_xong_ma_noi_bang_hong_lan_sau_van_dat_loai_bo(b4, dia_ban_tam, monkeypatch, capsys):
    """RV-8: HS2 lỗi lần 1 (dòng chờ HS2#0); lần 2 OCR lại được nhưng bảng đang mở trong Excel (PermissionError) — tong_ket đã bỏ HS2
    khỏi ho_so_loi. Lần 3: dòng máy đọc HS2#1 được bù từ JSON VÀ HS2#0 phải đặt Loại bỏ (trước đây chỉ xét ho_so_loi của tong_ket)."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi, hong={'HS2'})
    _ba_ho_so(dia_ban_tam.thu_muc_nguon_ocr(DV))
    with pytest.raises(SystemExit):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    _chuan_bi(b4, monkeypatch, goi)
    noi_that = review.noi_review

    def mo_trong_excel(*a, **k):
        raise PermissionError('ra_soat.xlsx đang mở (giả)')
    monkeypatch.setattr(review, 'noi_review', mo_trong_excel)
    with pytest.raises(SystemExit, match='Chưa nối được dòng'):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert 'ho_so_loi' not in json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    monkeypatch.setattr(review, 'noi_review', noi_that)
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and '1 dòng "Chưa OCR xong" cũ đặt Loại bỏ' in out, out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS2#0', 'HS2#1', 'HS3#1'} and bang['HS2#0']['Trạng thái rà soát'] == review.STATUS_LOAI


def test_rv6_bo_sung_file_cho_ho_so_da_ocr_bao_ro(b4, dia_ban_tam, monkeypatch, capsys):
    """RV-6: hồ sơ đã OCR chỉ với GCN, tải thêm GT → tinh_trang_don_vi có 'thay' (Sẵn sàng? báo trước); chạy OCR mới: không OCR, câu kết
    quả của giao diện nói rõ hồ sơ có PDF khác bị bỏ qua và cách OCR lại — cả khi phiên đã có (HOÀN THÀNH … 0 hồ sơ mới) lẫn khi
    phiên chưa có (KHÔNG CÓ HỒ SƠ MỚI)."""
    if str(config.PROJECT_ROOT / 'ui') not in sys.path:
        sys.path.insert(0, str(config.PROJECT_ROOT / 'ui'))
    from core import commands, paths, tien_trinh
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert config.tinh_trang_don_vi(DV)['thay'] == {}
    ingest.luu_tai_len([('HS1 - GT.pdf', P('1t'))], nguon)
    tt = config.tinh_trang_don_vi(DV)
    assert tt['thay'] == {'HS1': ['HS1/HS1 - GT.pdf']} and tt['chua_ocr'] == []
    monkeypatch.setattr(paths, 'tren_kho', lambda: False)
    dong = commands.dong_don_vi(DV)
    assert any(not ok and 'HS1 (HS1 - GT.pdf)' in m and 'Ép chạy lại' in m for ok, m in dong), dong
    assert not any('PDF mới' in m for _, m in commands.dong_don_vi(DV, ep=True))
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    cau = tien_trinh.cau_ket_qua_ocr_don_vi(tien_trinh.tom_tat_ocr_don_vi(out))
    assert goi == [] and cau.startswith('Không có hồ sơ mới cần OCR') and '1 hồ sơ đã OCR có PDF khác' in cau and 'Ép chạy lại' in cau, cau
    log = '\n'.join(['   • 1 hồ sơ đã OCR ở phiên phien_2026-10-28 — bỏ qua: HS1',
                     '✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị Tổ A; tải hồ sơ vào x rồi chạy lại); 1 hồ sơ đã OCR có PDF khác bản đã OCR bị '
                     'bỏ qua — muốn OCR lại: Ép chạy lại (--ghi-de)'])
    kq = tien_trinh.tom_tat_ocr_don_vi(log)
    assert kq == {'moi': 0, 'bo_qua': 1, 'thay': 1, 'phien': '', 'tong': None}
    assert 'Ép chạy lại' in tien_trinh.cau_ket_qua_ocr_don_vi(kq)


def test_rv5_ten_ngan_khong_kem_thu_muc_bao_dung_nguyen_nhan():
    """RV-5: kéo thả thư mục vào khung, Streamlit 1.66 chỉ gửi tên file ('GCN.pdf') — lý do từ chối phải nói đúng nguyên nhân và cách
    làm (chọn thư mục bằng nút Upload), không phải 'sai cú pháp' chung chung."""
    for ten in ('GCN.pdf', 'GT 2.pdf'):
        dich, ly_do = ingest.dich_tai_len(ten)
        assert dich is None and 'không có thư mục <Mã>/' in ly_do and 'nút Upload' in ly_do, ly_do
    dich, ly_do = ingest.dich_tai_len('Bích Động/GT.pdf')
    assert dich is None and 'không giống mã hồ sơ' in ly_do
    assert ingest.dich_tai_len('HS1/GCN.pdf') == ('HS1/HS1 - GCN.pdf', '')
    assert 'cú pháp' in ingest.dich_tai_len('scan_001.pdf')[1]


def test_rv10_bo_chay_tu_choi_dot_khac_phien_cua_don_vi(capsys):
    """RV-10: bộ chạy có --dot khác phiên script sẽ ghi (ocr_<đơn vị> hoặc --dot của script) → mã thoát 2 trước khi đụng kho (không giữ
    khóa / đẩy nhầm phiên, kết quả OCR trong vùng tạm không bị bỏ)."""
    import chay_tren_kho
    for dot, them in (('phien01', []), ('ocr_to_a', ['--dot', 'phien02'])):
        assert chay_tren_kho.main(['--buoc', '4', '--dot', dot, '--dia-ban', 't/p', '--', '4_ocr_processor.py', '--don-vi', DV, *them]) == 2
        out = capsys.readouterr().out
        assert f'--dot {dot} của bộ chạy khác phiên script ghi' in out, out


def test_json_co_ma_bang_va_manifest_thieu_thi_bu(b4, dia_ban_tam, monkeypatch, capsys):
    """Lần trước ngắt sau khi OCR (JSON đã ghi) mà chưa kịp ghi manifest / nối bảng: hồ sơ đó coi là đã OCR (không OCR lại) nhưng dòng
    và mục manifest được bù từ JSON."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    _ba_ho_so(nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    ingest.luu_tai_len([('HS9 - GCN.pdf', P('9g'))], nguon)
    (td['HO_SO'] / 'HS9').mkdir()
    (td['HO_SO'] / 'HS9' / 'HS9 - GCN.pdf').write_bytes(P('9g'))
    e = ingest.ManifestEntry(ten_file='HS9 - GCN.pdf', duong_dan='HS9/HS9 - GCN.pdf', ma_ho_so='HS9', loai='GCN', trang_thai='ok', sha256='x')
    ocr_gia(b4, [])('HS9', {'GCN': [e], 'GT': []}, td['HO_SO'], td['DOT'], False)  # JSON có, manifest / bảng chưa
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and 'bù từ JSON: HS9' in out and 'bù 1 hồ sơ có JSON mà bảng chưa có dòng' in out, out
    assert 'HS9#1' in _bang(td['RA_SOAT'])
    tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert tk['ho_so'] == 4 and tk['dong_sau_tach'] == 4


def test_buoc0_theo_don_vi_bao_so_ho_so_va_khong_loi_khi_phien_da_co(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    _ba_ho_so(nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    from ocr import llm_ocr
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    kt = load_script('0_kiem_tra.py')
    ingest.luu_tai_len([('HS4/GT.pdf', P('4t'))], nguon)
    kt.main(['--don-vi', DV, '--dia-ban', 't/p'])
    out = capsys.readouterr().out
    assert f'Đơn vị "{DV}" → phiên {PHIEN}: 4 hồ sơ trong nguồn; 1 hồ sơ chưa OCR' in out and '3 đã OCR' in out, out
    assert 'đã có kết quả — OCR mới chỉ làm hồ sơ chưa OCR' in out and 'Không có lỗi chặn' in out
    assert '4 mã hồ sơ' in out                                                        # "GT.pdf" trong HS4/ tính theo mã của thư mục


# ---------------------------------------------------------------- chế độ kho Drive (Drive + Sheets giả)
KHO, AN = 'kho.gtdd@gmail.com', 'an@gmail.com'


@pytest.fixture
def kgu(dia_ban_tam, tmp_path, monkeypatch):
    """Chế độ kho trên địa bàn tạm t/p: Drive giả có t/p + _he_thong chia cho An; kho_ui.ket_noi và kho.mo_kho_bang → An (máy MAY_A)."""
    import kho
    from kho import bang as B, khoa, xac_thuc
    from kho.bang_gia import MayChuSheets
    from kho.kho import Kho, NguoiLam
    from kho.kho_gia import MayChuGia
    if str(config.PROJECT_ROOT / 'ui') not in sys.path:
        sys.path.insert(0, str(config.PROJECT_ROOT / 'ui'))
    from core import kho_ui
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in ('t/p', '_he_thong'):
        mc.chia_se(kk.dam_bao_diem_vao(p).id, AN, 'writer')
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(viec='giao_dien'):
        k = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY_A', email=AN, viec=viec), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(AN), k.ai, KHO)
    kn = mo()
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: kn)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo('job'))
    kho_ui.lam_moi()
    yield SimpleNamespace(mc=mc, ms=ms, k=kn[0], b=kn[1], kho_ui=kho_ui, root=tmp_path)
    kho_ui.lam_moi()


def _chay_trong(b4, monkeypatch, root):
    """Thay subprocess của bộ chạy: chạy 4_ocr_processor trong tiến trình test, gốc data/ là vùng tạm (như GTDD_DATA_ROOT)."""
    import kho

    def chay(script, tham_so, vt, dia_ban):
        monkeypatch.setenv(config.DATA_ROOT_ENV, str(vt.goc))
        monkeypatch.setenv(kho.VIEC_ENV, vt.job)
        config.dat_dia_ban(dia_ban, root=vt.goc, root_mau=config.PROJECT_ROOT)
        monkeypatch.setattr(sys, 'argv', [script, *tham_so])
        try:
            b4.main()
            return 0
        except SystemExit as e:
            if not isinstance(e.code, int):
                print(e.code)
            return e.code if isinstance(e.code, int) else 1
        finally:
            monkeypatch.delenv(config.DATA_ROOT_ENV)
            monkeypatch.delenv(kho.VIEC_ENV)
            config.dat_dia_ban('t/p', root=root, root_mau=config.PROJECT_ROOT)
    return chay


def _bang_kho(k, b, dot=PHIEN, ten='ra_soat.xlsx'):
    from kho.bang import BangRef
    t = k.thong_tin(f't/p/dot/{dot}/{ten}')
    return {r['_id']: r for r in review.doc_ra_soat_sheets(b, BangRef(t.id, review.SHEET), full=True)}, t


def test_ke_hoach_buoc4_theo_don_vi():
    from kho import ke_hoach
    d = f't/p/dot/{PHIEN}'
    kh = ke_hoach.lap(4, 't/p', PHIEN, ['--don-vi', DV, '--engine', 'llm'])
    assert kh.khoa == (f't/p:phien_{PHIEN}_ocr',) and kh.keo_neu_co == (f'{d}/manifest.json', f'{d}/tong_ket.json')
    assert kh.day == (d,) and not kh.keo and not kh.keo_mau and not kh.goc_day          # không kéo ho_so/ cũ, không kéo nguồn
    assert ke_hoach.lap(4, 't/p', PHIEN, ['--don-vi', DV, '--chi-tao-ra-soat']).keo_mau == ((f'{d}/ho_so', '[!_]*.json'),)


def test_kho_tai_len_thu_muc_va_bo_chay_ocr_bo_sung(b4, kgu, monkeypatch, capsys):
    """Trên kho: tải lên PDF rời + thư mục <Mã>/ (đường dẫn tương đối của chế độ chọn thư mục) + ZIP vào <đơn vị>/<Mã>/; bộ chạy OCR
    3 hồ sơ (mã phiên tự suy từ --don-vi); tải thêm → chỉ hồ sơ mới được kéo PDF và OCR, dòng nối vào Google Sheet rà soát giữ chỉnh
    sửa, manifest / tong_ket cập nhật đúng file cũ; PDF rời đặt thẳng trên kho được sắp trên Drive; hồ sơ đã OCR ở phiên cũ theo ngày
    bỏ qua; file thay → cảnh báo; --ghi-de OCR lại cả đơn vị."""
    import chay_tren_kho
    from kho import dinh_danh as dd
    from kho.bang import BangRef
    from kho.kho import Kho
    k, b, kho_ui = kgu.k, kgu.b, kgu.kho_ui
    goi, keo = [], []
    _chuan_bi(b4, monkeypatch, goi)
    goc_tai_ve = Kho.tai_ve
    monkeypatch.setattr(Kho, 'tai_ve', lambda self, p, dich, t=None: keo.append(p) or goc_tai_ve(self, p, dich, t=t))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('HS3/GT.pdf', P('3t'))
    kq = kho_ui.tai_len_ho_so(DV, [('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')), ('Đợt 1/HS2/GCN.pdf', P('2g')),
                                   ('Đợt 1/HS2/GT_1.pdf', P('2t')), ('HS3 - GCN.pdf', P('3g')), ('bo.zip', buf.getvalue()),
                                   ('ghi chu.pdf', b'x')])
    nguon = f't/p/dau_vao/ho_so_quet/{DV}'
    assert [d for _, d, _ in kq] == [f'{nguon}/HS1/HS1 - GCN.pdf', f'{nguon}/HS1/HS1 - GT.pdf', f'{nguon}/HS2/HS2 - GCN.pdf',
                                     f'{nguon}/HS2/HS2 - GT_1.pdf', f'{nguon}/HS3/HS3 - GCN.pdf', f'{nguon}/HS3/HS3 - GT.pdf', None], kq
    assert 'cú pháp' in kq[-1][2]
    assert 'cùng nội dung' in kho_ui.tai_len_ho_so(DV, [('HS1 - GCN.pdf', P('1g'))])[0][2]
    assert 'KHÁC nội dung' in kho_ui.tai_len_ho_so(DV, [('HS1/GCN.pdf', P('1khac'))])[0][2]
    tt = kho_ui.tinh_trang_don_vi(DV)
    assert sorted(tt['chua_ocr']) == ['HS1', 'HS2', 'HS3'] and tt['phien'] == PHIEN and not tt['da_ocr']

    argv = ['--buoc', '4', '--dia-ban', 't/p', '--', '4_ocr_processor.py', '--don-vi', DV, '--dia-ban', 't/p', '--engine', 'llm']
    chay = _chay_trong(b4, monkeypatch, kgu.root)
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert sorted(goi) == ['HS1', 'HS2', 'HS3'] and f'Bảng TRANG_THAI: phiên {PHIEN}' in out, out
    bang, t = _bang_kho(k, b)
    assert set(bang) == {'HS1#1', 'HS2#1', 'HS3#1'}
    id_mf = k.thong_tin(f't/p/dot/{PHIEN}/manifest.json').id
    review.sua_ra_soat_sheets(b, BangRef(t.id, review.SHEET), {'HS1#1': {'_trang_thai': review.STATUS_DA, 'H': 'TRAN SUA TAY'}},
                              bang)

    k.ghi_bytes('t/p/dot/phien_2026-10-28/ho_so/HS6/HS6 - GCN.pdf', P('6g'))           # phiên theo ngày làm trước đây
    k.ghi_bytes('t/p/dot/phien_2026-10-28/ho_so/HS6/HS6.json', b'{"ma_ho_so": "HS6", "rows": []}')
    kho_ui.tai_len_ho_so(DV, [('HS4 - GCN.pdf', P('4g')), ('HS4 - GT.pdf', P('4t')), ('HS5/GCN.pdf', P('5g')),
                              ('HS6 - GCN.pdf', P('6g'))])
    k.ghi_bytes(f'{nguon}/HS7 - GT.pdf', P('7t'))                                          # PDF rời đặt thẳng trên kho: sắp trên Drive
    k.ghi_bytes(f'{nguon}/HS8/GT.pdf', P('8t'))                                            # chỉ tên loại: đổi tên trên Drive
    kho_ui.lam_moi()
    tt = kho_ui.tinh_trang_don_vi(DV)
    assert sorted(tt['chua_ocr']) == ['HS4', 'HS5', 'HS7', 'HS8'] and tt['da_ocr']['HS6'] == ['phien_2026-10-28'], tt
    goi.clear()
    keo.clear()
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0
    out = capsys.readouterr().out
    assert sorted(goi) == ['HS4', 'HS5', 'HS7', 'HS8'], out
    assert f'3 hồ sơ đã OCR ở phiên {PHIEN} — bỏ qua: HS1, HS2, HS3' in out, out
    assert '1 hồ sơ đã OCR ở phiên phien_2026-10-28 — bỏ qua: HS6' in out
    assert sorted(dd.ten(p) for p in keo if '/dau_vao/' in p) == ['HS4 - GCN.pdf', 'HS4 - GT.pdf', 'HS5 - GCN.pdf', 'HS7 - GT.pdf',
                                                                 'HS8 - GT.pdf']
    assert k.thong_tin(f'{nguon}/HS7/HS7 - GT.pdf') is not None and k.thong_tin(f'{nguon}/HS7 - GT.pdf') is None
    assert [dd.ten(x.duong_dan) for x in k.liet_ke(f'{nguon}/HS8')] == ['HS8 - GT.pdf']           # đổi tên tại chỗ, giữ ID
    bang, t2 = _bang_kho(k, b)
    assert t2.id == t.id and set(bang) == {'HS1#1', 'HS2#1', 'HS3#1', 'HS4#1', 'HS5#1', 'HS7#1', 'HS8#1'}
    assert bang['HS1#1']['_trang_thai'] == review.STATUS_DA and bang['HS1#1']['H'] == 'TRAN SUA TAY'
    t_mf = k.thong_tin(f't/p/dot/{PHIEN}/manifest.json')
    mf = json.loads(k.doc_bytes(t_mf.duong_dan))
    tk = json.loads(k.doc_bytes(f't/p/dot/{PHIEN}/tong_ket.json'))
    assert t_mf.id == id_mf and mf['don_vi'] == DV and len(mf['lan_chay']) == 2                    # ghi đè đúng file cũ
    assert sorted(ingest.group_by_ho_so(b4._tu_dict(mf['files']))) == ['HS1', 'HS2', 'HS3', 'HS4', 'HS5', 'HS7', 'HS8']
    assert tk['ho_so'] == 7 and tk['dong_sau_tach'] == 7
    assert not [x for x in k.liet_ke(f't/p/dot/{PHIEN}', de_quy=True) if 'xung_dot' in x.duong_dan]
    assert k.thong_tin(f't/p/dot/{PHIEN}/ho_so/HS5/HS5.json') is not None

    k.ghi_bytes(f'{nguon}/HS1/HS1 - GT.pdf', P('1x'))                                      # thay file của hồ sơ đã OCR
    goi.clear()
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0
    out = capsys.readouterr().out
    assert goi == [] and f'⚠ HS1 đã OCR ở phiên {PHIEN} nhưng nguồn có PDF khác bản đã OCR (HS1/HS1 - GT.pdf)' in out, out
    assert len(_bang_kho(k, b)[0]) == 7

    goi.clear()
    assert chay_tren_kho.main(argv + ['--ghi-de'], kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0
    out = capsys.readouterr().out
    assert sorted(goi) == ['HS1', 'HS2', 'HS3', 'HS4', 'HS5', 'HS6', 'HS7', 'HS8'] and '--ghi-de: kết quả OCR cũ trên kho' in out, out
    bang, t3 = _bang_kho(k, b)
    assert t3.id != t.id and len(bang) == 8 and bang['HS1#1']['_trang_thai'] == review.STATUS_CHUA
    assert [x for x in k.liet_ke(f't/p/dot/{PHIEN}') if dd.ten(x.duong_dan).startswith('_cu_')]
    assert k.thong_tin('t/p/dot/phien_2026-10-28/ho_so/HS6/HS6.json') is not None                 # phiên cũ để nguyên


def test_rv9_kho_ho_so_loi_thay_pdf_ocr_lai_khong_sinh_xung_dot(b4, kgu, monkeypatch, capsys):
    """RV-9: trên kho HS2 lỗi khi OCR — bộ chạy đã đẩy bản sao PDF lên ho_so/HS2/. Người dùng thay PDF hỏng trên Drive rồi OCR lại:
    thư mục dở dang được dời vào _cu_<giờ>/ho_so/ trước khi OCR, ho_so/HS2/ mới mang bản PDF vừa thay ở tên chuẩn, không bản xung_dot."""
    import chay_tren_kho
    k, kho_ui = kgu.k, kgu.kho_ui
    goi = []
    _chuan_bi(b4, monkeypatch, goi, hong={'HS2'})
    kho_ui.tai_len_ho_so(DV, [('HS1 - GCN.pdf', P('1g')), ('HS2 - GCN.pdf', P('2g')), ('HS2 - GT.pdf', P('2t'))])
    argv = ['--buoc', '4', '--dia-ban', 't/p', '--', '4_ocr_processor.py', '--don-vi', DV, '--dia-ban', 't/p', '--engine', 'llm']
    chay = _chay_trong(b4, monkeypatch, kgu.root)
    chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN))
    capsys.readouterr()
    hs2 = f't/p/dot/{PHIEN}/ho_so/HS2'
    assert k.thong_tin(f'{hs2}/HS2 - GT.pdf') is not None and k.thong_tin(f'{hs2}/HS2.json') is None     # bản sao dở đã lên kho
    k.ghi_bytes(f't/p/dau_vao/ho_so_quet/{DV}/HS2/HS2 - GT.pdf', P('2x'))                       # thay PDF hỏng ngay trên Drive
    goi.clear()
    _chuan_bi(b4, monkeypatch, goi)
    k.quen_thu_muc()                              # bộ chạy thật mỗi lần một tiến trình mới (sổ nhớ ID trống); test dùng chung một Kho
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert goi == ['HS2'] and 'lần trước lỗi khi OCR' in out, out
    assert k.doc_bytes(f'{hs2}/HS2 - GT.pdf') == P('2x') and k.thong_tin(f'{hs2}/HS2.json') is not None
    assert not [x for x in k.liet_ke(f't/p/dot/{PHIEN}', de_quy=True) if 'xung_dot' in x.duong_dan]
    cu = [x for x in k.liet_ke(f't/p/dot/{PHIEN}') if x.duong_dan.rsplit('/', 1)[-1].startswith('_cu_')]
    assert cu and k.doc_bytes(f'{cu[0].duong_dan}/ho_so/HS2/HS2 - GT.pdf') == P('2t')
