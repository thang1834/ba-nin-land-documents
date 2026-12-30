"""OCR theo đơn vị (người dùng chốt 29/10/2026): đơn vị = tổ dân phố / xóm ("(cả xã)" → phường/xã),
một chỗ chứa hồ sơ dau_vao/ho_so_quet/<đơn vị>/<Mã>/ và một phiên lâu dài dot/ocr_<đơn vị>; tải thêm bao nhiêu lần cũng vào đó, Bước 4
chỉ OCR hồ sơ chưa OCR (ở phiên này hay phiên cũ nào của địa bàn), nối dòng vào bảng rà soát đang có (giữ chỉnh sửa), file thay → bỏ
qua + cảnh báo, --ghi-de OCR lại cả đơn vị, lệnh cũ không --don-vi giữ hành vi cũ, Bước 5 xuất đủ. Tải lên: PDF rời / thư mục <Mã>/
(file chỉ tên loại) / lẫn lộn / ZIP. OCR giả, dữ liệu bịa, không gọi 9router thật."""

import io
import json
import sys
import zipfile
from datetime import date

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
        d = ingest.result_dossier_folder(out_dir, ma)
        d.mkdir(parents=True, exist_ok=True)
        r = _dong(ma)
        hs = {'ma_ho_so': ma, 'rows': [r], 'issues': [], 'people': [], 'certificate': None,
              'documents': [{'file': e.ten_file, 'loai': loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
                             'pages': [{'page': 1, 'status': 'ok', 'engine': 'llm', 'text': 'giả'}]}
                            for loai in ('GCN', 'GT') for e in docs[loai]]}
        (d / f'{ingest.safe_stem(ma)}.json').write_text(json.dumps(review.deep_clean(extract.to_jsonable(hs)), ensure_ascii=False),
                                                         encoding='utf-8')
        st = {k: 0 for k in b4.PAGE_KEYS}
        st.update({'trang_ok': 2, 'trang_llm': 2, 'giay': 0.1})
        return [r], 0, st
    return ocr


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


def _chuan_bi(b4, monkeypatch, goi, hong=()):
    monkeypatch.setattr(b4, 'process_dossier', ocr_gia(b4, goi, hong))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'check_connection', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng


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
    return ingest.save_upload([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')),
                               ('Đợt 1/HS2/GCN.pdf', P('2g')), ('Đợt 1/HS2/GT_1.pdf', P('2t')),
                               ('HS3 - GCN.pdf', P('3g')), ('HS3/GT.pdf', P('3t')),
                               ('ghi chu.pdf', b'x'), ('anh.jpg', b'x')], nguon)


# ---------------------------------------------------------------- config: đơn vị, phiên, nguồn
def test_don_vi_phien_va_thu_muc_nguon(dia_ban_tam):
    assert config.ocr_session_of('Bích Động') == 'ocr_bich_dong' and config.ocr_session_of('  Tổ   12 ') == 'ocr_to_12'
    assert config.ocr_session_of('Xóm Đồng') == config.ocr_session_of('xóm đồng')
    assert config.ocr_source_folder('Bích  Động') == config.INPUT_DOSSIER / 'Bích Động'
    assert not config.session_code_error(config.ocr_session_of('Bích Động'))
    for sai in ('', '  ', 'a:b', 'a/b', '..', 'Tổ 1.', '!!!', 'CON', 'nul.txt', '-x', ' --source'):   # '-…': cờ khác của Bước 4
        assert config.unit_error(sai), sai
        with pytest.raises(ValueError):
            config.ocr_session_of(sai)
    assert config.ocr_unit('  Bích Động ') == 'Bích Động'
    assert config.ocr_unit('') == 'p'                                   # (cả xã) → tên thư mục phường
    # RV-2: tên có dấu nhớ trong data/cau_hinh.json riêng từng máy — không dùng, mọi máy cùng một đơn vị "(cả xã)"
    config.save_locality_name('t/p', 'Tỉnh T', 'Phường Cẩm Lý')
    assert config.ocr_unit('') == 'p' and config.ocr_session_of(config.ocr_unit('')) == 'ocr_p'
    assert config.ocr_unit('', tdp_list=['Bích Động', ' P ']) == 'P'      # TDP trùng tên thư mục phường (xã 2 cấp) là đơn vị cả xã
    assert config.ocr_unit('', locality='bac_ninh/cam_ly', tdp_list=['Cẩm Lý']) == 'Cẩm Lý'
    assert config.ocr_unit('Tổ 3', tdp_list=['P']) == 'Tổ 3'
    assert config.dossier_code_key('cv  300012') == config.dossier_code_key('CV 300012')


def test_rv1_hai_don_vi_cung_ma_phien_bi_chan(b4, dia_ban_tam, monkeypatch, capsys):
    """RV-1: 'Xuân Đông' và 'Xuân Động' cùng ra ocr_xuan_dong nhưng là hai thư mục nguồn. Đơn vị OCR trước giữ phiên; đơn vị kia
    (kể cả Ép chạy lại) dừng trước mọi việc ghi — không dồn hồ sơ vào bảng của tổ kia, không dời kết quả của tổ kia vào _cu_; Bước 0
    báo ✗; giao diện thấy trùng (paths.units_sharing_session)."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    a, b = 'Xuân Đông', 'Xuân Động'
    assert config.ocr_session_of(a) == config.ocr_session_of(b) == 'ocr_xuan_dong'
    ingest.save_upload([('HS1 - GCN.pdf', P('1g'))], dia_ban_tam.ocr_source_folder(a))
    ingest.save_upload([('HS9 - GCN.pdf', P('9g'))], dia_ban_tam.ocr_source_folder(b))
    _chay(b4, monkeypatch, capsys, '--don-vi', a)
    td = dia_ban_tam.batch_folder('ocr_xuan_dong')
    assert config.other_unit_of_session(td, b) == a and config.other_unit_of_session(td, ' xuân  ĐÔNG ') == ''
    for them in ((), ('--ghi-de',)):
        goi.clear()
        with pytest.raises(SystemExit, match=f'đang là phiên OCR của đơn vị "{a}"'):
            _chay(b4, monkeypatch, capsys, '--don-vi', b, *them)
        assert goi == [] and not list(td['BATCH'].glob('_cu_*')) and set(_bang(td['REVIEW'])) == {'HS1#1'}
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda *x, **y: [])
    kt = load_script('0_kiem_tra.py')
    with pytest.raises(SystemExit):
        kt.main(['--don-vi', b, '--dia-ban', 't/p'])
    assert f'đang là phiên OCR của đơn vị "{a}"' in capsys.readouterr().out
    if str(config.PROJECT_ROOT / 'ui') not in sys.path:
        sys.path.insert(0, str(config.PROJECT_ROOT / 'ui'))
    from core import paths
    monkeypatch.setattr(paths, 'list_tdp', lambda include_unassigned=False: {a: ['p1'], b: ['p2'], 'Tổ 3': ['p3']})
    assert paths.units_sharing_session(a) == [b] and paths.units_sharing_session('Tổ 3') == []


# ---------------------------------------------------------------- ingest: tên ngắn, tải lên, sắp xếp
def test_ten_ngan_trong_thu_muc_ma():
    assert ingest.full_name('GCN.pdf', 'CV 300012') == 'CV 300012 - GCN.pdf'
    assert ingest.full_name('gt_2.PDF', 'CV 300012') == 'CV 300012 - gt_2.PDF'
    assert ingest.full_name('GCN1.pdf', 'HS1') == 'HS1 - GCN 1.pdf'
    assert ingest.full_name('GT (1).pdf', 'HS1') == 'HS1 - GT (1).pdf'
    assert ingest.full_name('GTN.pdf', 'HS1') is None                    # loại khác, không phải GT
    assert ingest.full_name('GCN.pdf', 'Bích Động') is None              # thư mục không có số: không phải mã
    assert ingest.full_name('HS1 - GCN.pdf', 'HS1') is None              # đã đủ cú pháp
    assert ingest.destination_name('HS2/GT.pdf') == 'HS2 - GT.pdf' and ingest.destination_name('GT.pdf') == 'GT.pdf'
    assert ingest.upload_destination('HS1 - GCN_ghi chu.pdf') == ('HS1/HS1 - GCN_ghi chu.pdf', '')
    assert ingest.upload_destination('Hồ sơ mới/AA 001/GCN.pdf') == ('AA 001/AA 001 - GCN.pdf', '')
    assert ingest.upload_destination('AA 002/AA 001 - GT.pdf') == ('AA 001/AA 001 - GT.pdf', '')     # mã theo tên file đủ cú pháp
    assert ingest.upload_destination('Hồ sơ mới/GCN.pdf')[0] is None and 'không giống mã hồ sơ' in ingest.upload_destination('Hồ sơ mới/GCN.pdf')[1]
    assert ingest.upload_destination('a.docx') == (None, ingest.UPLOAD_TYPE_ERROR)
    assert ingest.upload_destination('../HS1 - GCN.pdf')[0] is None


def test_tai_len_zip_kiem_an_toan_va_giai_nen(tmp_path):
    def z(ten_trong):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as f:
            for t in ten_trong:
                f.writestr(t, P(t))
        return buf.getvalue()
    kq = {t: (str(d.relative_to(tmp_path)).replace('\\', '/') if d else None, g)
          for t, d, g in ingest.save_upload([('bo.zip', z(['HS7 - GCN.pdf', 'thu muc/HS8/GT.pdf', 'doc.txt'])),
                                             ('hong.zip', b'PK khong phai zip'), ('tron.zip', z(['../HS9 - GCN.pdf']))], tmp_path)}
    assert kq['bo.zip/HS7 - GCN.pdf'] == ('HS7/HS7 - GCN.pdf', '') and kq['bo.zip/thu muc/HS8/GT.pdf'] == ('HS8/HS8 - GT.pdf', '')
    assert kq['bo.zip/doc.txt'] == (None, ingest.UPLOAD_IMAGE_TYPE_ERROR)
    assert kq['hong.zip'][0] is None and 'ZIP hỏng' in kq['hong.zip'][1]
    assert kq['tron.zip'][0] is None and 'Path traversal' in kq['tron.zip'][1]
    lai = ingest.save_upload([('HS7 - GCN.pdf', P('HS7 - GCN.pdf')), ('HS7 - GCN.pdf', P('khac'))], tmp_path)   # không đè
    assert 'cùng nội dung' in lai[0][2] and 'KHÁC nội dung' in lai[1][2] and lai[0][1] is None is lai[1][1]


def test_sap_xep_doi_ten_file_chi_ten_loai_tai_cho(tmp_path):
    root = tmp_path / 'Tổ A'
    (root / 'HS2').mkdir(parents=True)
    (root / 'HS2' / 'GCN.pdf').write_bytes(P('2g'))
    (root / 'HS2' / 'GT_1.pdf').write_bytes(P('2t'))
    (root / 'HS1 - GCN.pdf').write_bytes(P('1g'))
    res = {r: (s, n) for r, s, n in ingest.sort_tree(root)}
    assert res['HS2/GCN.pdf'] == ('HS2', '') and res['HS1 - GCN.pdf'] == ('HS1', '')
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob('*.pdf')) == ['HS1/HS1 - GCN.pdf', 'HS2/HS2 - GCN.pdf',
                                                                                   'HS2/HS2 - GT_1.pdf']
    assert [r for r in ingest.sort_tree(root) if r[1]] == []
    ho_so, sai, zips = ingest.analyze_source(['HS1/HS1 - GCN.pdf', 'HS3/GT.pdf', 'x.pdf', 'a.zip', '_bo_qua/y.pdf', 'README.md'])
    assert ho_so == {'HS1': ['HS1/HS1 - GCN.pdf'], 'HS3': ['HS3/GT.pdf']} and [r for r, _ in sai] == ['x.pdf'] and zips == ['a.zip']


# ---------------------------------------------------------------- Bước 4 theo đơn vị
def test_tai_them_chi_ocr_ho_so_moi_giu_chinh_sua_va_buoc5_xuat_du(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.ocr_source_folder(DV)
    kq = _ba_ho_so(nguon)
    assert [t for t, d, _ in kq if d is None] == ['ghi chu.pdf', 'anh.jpg']
    assert (nguon / 'HS2' / 'HS2 - GCN.pdf').is_file() and (nguon / 'HS3' / 'HS3 - GT.pdf').is_file()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.batch_folder(PHIEN)
    assert sorted(goi) == ['HS1', 'HS2', 'HS3'] and 'Nguồn có 3 hồ sơ' in out and 'HOÀN THÀNH OCR ĐƠN VỊ' in out, out
    assert set(_bang(td['REVIEW'])) == {'HS1#1', 'HS2#1', 'HS3#1'}
    review.update_review(td['REVIEW'], {'HS1#1': {'_trang_thai': review.STATUS_DONE, 'H': 'TRAN SUA TAY'},
                                         'HS2#1': {'_trang_thai': review.STATUS_DONE}, 'HS3#1': {'_ghi_chu': 'đã xem ảnh'}})
    ingest.save_upload([('HS4 - GCN.pdf', P('4g')), ('HS4 - GT.pdf', P('4t')), ('HS5/GCN.pdf', P('5g'))], nguon)
    (nguon / 'tai lieu.pdf').write_bytes(b'x')                                        # chép tay vào thư mục đơn vị, tên sai
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert sorted(goi) == ['HS4', 'HS5'], goi                                         # chỉ hồ sơ chưa OCR
    assert '⚠ 1 file bỏ qua — Sai cú pháp tên file' in out and 'GT.pdf): tai lieu.pdf' in out, out   # gom theo loại (31/10/2026)
    ct = list(dia_ban_tam.batch_folder(PHIEN)['LOG'].glob('canh_bao_tiep_nhan_*.txt'))                # bản đầy đủ của [0]
    assert len(ct) == 1 and 'tai lieu.pdf: Sai cú pháp' in ct[0].read_text(encoding='utf-8-sig') and ct[0].name in out, out
    assert f'3 hồ sơ đã OCR ở phiên {PHIEN} — bỏ qua: HS1, HS2, HS3' in out, out
    bang = _bang(td['REVIEW'])
    assert set(bang) == {'HS1#1', 'HS2#1', 'HS3#1', 'HS4#1', 'HS5#1'}
    assert bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_DONE and bang['HS1#1']['H · Họ và tên'] == 'TRAN SUA TAY'
    assert bang['HS3#1']['Ghi chú người kiểm'] == 'đã xem ảnh' and bang['HS4#1']['Trạng thái rà soát'] == review.STATUS_PENDING
    assert list(td['REVIEW_BACKUP'].glob('*.xlsx')), 'phải sao lưu bảng trước khi nối'
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    tk = json.loads(td['SUMMARY'].read_text(encoding='utf-8'))
    assert sorted(ingest.group_by_dossier(b4._from_dict(mf['files']))) == ['HS1', 'HS2', 'HS3', 'HS4', 'HS5'] and mf['don_vi'] == DV
    assert tk['ho_so'] == 5 and tk['dong_sau_tach'] == 5 and tk['trang_ok'] == 10 and len(tk['lan_chay']) == 2
    assert any(e['ten_file'] == 'tai lieu.pdf' and e['trang_thai'] == 'bo_qua' for e in mf['files'])
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)                              # không có gì mới: không OCR, bảng giữ nguyên
    assert goi == [] and len(_bang(td['REVIEW'])) == 5

    review.update_review(td['REVIEW'], {i: {'_trang_thai': review.STATUS_DONE} for i in _bang(td['REVIEW'])})
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)                      # không gọi LibreOffice thật
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', PHIEN, '--dia-ban', 't/p'])
    capsys.readouterr()
    b5.main()
    out = capsys.readouterr().out
    assert 'BIEU 01 5 dòng' in out, out[-1500:]
    assert list(td['REPORT'].glob('BaoCao_ThuThap_OCR_to_a_*.xlsx')), list(td['REPORT'].iterdir())


def test_ho_so_da_ocr_o_phien_cu_va_file_thay_bi_bo_qua(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.ocr_source_folder(DV)
    cu = dia_ban_tam.batch_folder('phien_2026-10-28')['DOSSIER'] / 'HS6'               # phiên theo ngày làm trước đây
    cu.mkdir(parents=True)
    (cu / 'HS6 - GCN.pdf').write_bytes(P('6g'))
    (cu / 'HS6.json').write_text('{"ma_ho_so": "HS6", "rows": []}', encoding='utf-8')
    _ba_ho_so(nguon)
    ingest.save_upload([('HS6 - GCN.pdf', P('6g'))], nguon)
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert sorted(goi) == ['HS1', 'HS2', 'HS3'] and '1 hồ sơ đã OCR ở phiên phien_2026-10-28 — bỏ qua: HS6' in out, out
    assert not any(i.startswith('HS6') for i in _bang(dia_ban_tam.batch_folder(PHIEN)['REVIEW']))
    (nguon / 'HS1' / 'HS1 - GT.pdf').write_bytes(P('1x'))                             # thay file cùng tên (cùng cỡ, khác nội dung)
    ingest.save_upload([('HS2/GT_2.pdf', P('2moi'))], nguon)                          # thêm file cho hồ sơ đã OCR
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and f'⚠ HS1 đã OCR ở phiên {PHIEN} nhưng nguồn có PDF khác bản đã OCR (HS1/HS1 - GT.pdf)' in out, out
    assert '⚠ HS2 đã OCR' in out and 'HS2/HS2 - GT_2.pdf' in out and 'Ép chạy lại' in out
    mf = json.loads(dia_ban_tam.batch_folder(PHIEN)['MANIFEST'].read_text(encoding='utf-8'))
    assert any(e['ten_file'] == 'HS2/HS2 - GT_2.pdf' and 'file khác bản đã OCR' in e['ly_do'] for e in mf['files'])
    assert not any('ghi_de' in x and x['ho_so_moi'] for x in mf['lan_chay'][1:])

    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV, '--ghi-de')                 # Ép chạy lại: OCR lại MỌI hồ sơ của đơn vị
    td = dia_ban_tam.batch_folder(PHIEN)
    assert sorted(goi) == ['HS1', 'HS2', 'HS3', 'HS6'] and list(td['BATCH'].glob('_cu_*/*.xlsx')), out
    assert set(_bang(td['REVIEW'])) == {'HS1#1', 'HS2#1', 'HS3#1', 'HS6#1'}
    assert (dia_ban_tam.batch_folder('phien_2026-10-28')['DOSSIER'] / 'HS6' / 'HS6.json').is_file()   # phiên cũ để nguyên
    assert len(ingest.group_by_dossier(b4._from_dict(json.loads(td['MANIFEST'].read_text(encoding='utf-8'))['files']))['HS2']['GT']) == 2


def test_lenh_cu_khong_don_vi_giu_hanh_vi_cu(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.ocr_source_folder(DV)
    _ba_ho_so(nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    with pytest.raises(SystemExit, match=f'Đã có kết quả OCR cho phiên {PHIEN}'):
        _chay(b4, monkeypatch, capsys, '--dot', PHIEN, '--source', str(nguon))
    with pytest.raises(SystemExit):
        _chay(b4, monkeypatch, capsys, '--source', str(nguon))
    assert 'cần --dot <mã phiên> hoặc --don-vi' in capsys.readouterr().err
    with pytest.raises(SystemExit, match='--don-vi'):
        _chay(b4, monkeypatch, capsys, '--don-vi', 'a:b')


def test_ho_so_loi_lan_sau_ocr_lai_dong_cho_dat_loai_bo(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi, hong={'HS2'})
    nguon = dia_ban_tam.ocr_source_folder(DV)
    _ba_ho_so(nguon)
    with pytest.raises(SystemExit, match='bấm OCR mới lần nữa'):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.batch_folder(PHIEN)
    bang = _bang(td['REVIEW'])
    assert set(bang) == {'HS1#1', 'HS2#0', 'HS3#1'} and bang['HS2#0']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong'
    assert list(json.loads(td['SUMMARY'].read_text(encoding='utf-8'))['ho_so_loi']) == ['HS2']
    goi.clear()
    _chuan_bi(b4, monkeypatch, goi)                                                   # lần sau HS2 đọc được
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == ['HS2'] and '1 dòng "Chưa OCR xong" cũ đặt Loại bỏ' in out, out
    bang = _bang(td['REVIEW'])
    assert set(bang) == {'HS1#1', 'HS2#0', 'HS2#1', 'HS3#1'}
    assert bang['HS2#0']['Trạng thái rà soát'] == review.STATUS_REJECTED and 'Đã OCR lại' in bang['HS2#0']['Ghi chú người kiểm']
    tk = json.loads(td['SUMMARY'].read_text(encoding='utf-8'))
    assert 'ho_so_loi' not in tk and tk['dong_sau_tach'] == 3 and tk['ho_so'] == 3


def test_rv8_ocr_lai_xong_ma_noi_bang_hong_lan_sau_van_dat_loai_bo(b4, dia_ban_tam, monkeypatch, capsys):
    """RV-8: HS2 lỗi lần 1 (dòng chờ HS2#0); lần 2 OCR lại được nhưng bảng đang mở trong Excel (PermissionError) — tong_ket đã bỏ HS2
    khỏi ho_so_loi. Lần 3: dòng máy đọc HS2#1 được bù từ JSON VÀ HS2#0 phải đặt Loại bỏ (trước đây chỉ xét ho_so_loi của tong_ket)."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi, hong={'HS2'})
    _ba_ho_so(dia_ban_tam.ocr_source_folder(DV))
    with pytest.raises(SystemExit):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.batch_folder(PHIEN)
    _chuan_bi(b4, monkeypatch, goi)
    noi_that = review.append_review

    def mo_trong_excel(*a, **k):
        raise PermissionError('ra_soat.xlsx đang mở (giả)')
    monkeypatch.setattr(review, 'append_review', mo_trong_excel)
    with pytest.raises(SystemExit, match='Chưa nối được dòng'):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert 'ho_so_loi' not in json.loads(td['SUMMARY'].read_text(encoding='utf-8'))
    monkeypatch.setattr(review, 'append_review', noi_that)
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and '1 dòng "Chưa OCR xong" cũ đặt Loại bỏ' in out, out
    bang = _bang(td['REVIEW'])
    assert set(bang) == {'HS1#1', 'HS2#0', 'HS2#1', 'HS3#1'} and bang['HS2#0']['Trạng thái rà soát'] == review.STATUS_REJECTED


def test_rv6_bo_sung_file_cho_ho_so_da_ocr_bao_ro(b4, dia_ban_tam, monkeypatch, capsys):
    """RV-6: hồ sơ đã OCR chỉ với GCN, tải thêm GT → unit_status có 'thay'; chạy OCR mới: không OCR, câu kết
    quả của giao diện nói rõ hồ sơ có PDF khác bị bỏ qua và cách OCR lại — cả khi phiên đã có (HOÀN THÀNH … 0 hồ sơ mới) lẫn khi
    phiên chưa có (KHÔNG CÓ HỒ SƠ MỚI)."""
    if str(config.PROJECT_ROOT / 'ui') not in sys.path:
        sys.path.insert(0, str(config.PROJECT_ROOT / 'ui'))
    from core import tien_trinh
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.ocr_source_folder(DV)
    ingest.save_upload([('HS1 - GCN.pdf', P('1g'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert config.unit_status(DV)['thay'] == {}
    ingest.save_upload([('HS1 - GT.pdf', P('1t'))], nguon)
    tt = config.unit_status(DV)
    assert tt['thay'] == {'HS1': ['HS1/HS1 - GT.pdf']} and tt['chua_ocr'] == []
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    cau = tien_trinh.unit_ocr_result_message(tien_trinh.summarize_unit_ocr_log(out))
    assert goi == [] and cau.startswith('Không có hồ sơ mới cần OCR') and '1 hồ sơ đã OCR có PDF khác' in cau and 'Ép chạy lại' in cau, cau
    log = '\n'.join(['   • 1 hồ sơ đã OCR ở phiên phien_2026-10-28 — bỏ qua: HS1',
                     '✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị Tổ A; tải hồ sơ vào x rồi chạy lại); 1 hồ sơ đã OCR có PDF khác bản đã OCR bị '
                     'bỏ qua — muốn OCR lại: Ép chạy lại (--ghi-de)'])
    kq = tien_trinh.summarize_unit_ocr_log(log)
    assert kq == {'moi': 0, 'bo_qua': 1, 'thay': 1, 'phien': '', 'tong': None}
    assert 'Ép chạy lại' in tien_trinh.unit_ocr_result_message(kq)


def test_rv5_ten_ngan_khong_kem_thu_muc_bao_dung_nguyen_nhan():
    """RV-5: kéo thả thư mục vào khung, Streamlit 1.66 chỉ gửi tên file ('GCN.pdf') — lý do từ chối phải nói đúng nguyên nhân và cách
    làm (chọn cả thư mục bằng nút 📎 → Chọn Thư mục — 03 B.18), không phải 'sai cú pháp' chung chung."""
    for ten in ('GCN.pdf', 'GT 2.pdf'):
        dich, ly_do = ingest.upload_destination(ten)
        assert dich is None and 'không có thư mục <Mã>/' in ly_do and 'Chọn Thư mục' in ly_do, ly_do
    dich, ly_do = ingest.upload_destination('Bích Động/GT.pdf')
    assert dich is None and 'không giống mã hồ sơ' in ly_do
    assert ingest.upload_destination('HS1/GCN.pdf') == ('HS1/HS1 - GCN.pdf', '')
    assert 'cú pháp' in ingest.upload_destination('scan_001.pdf')[1]


def test_json_co_ma_bang_va_manifest_thieu_thi_bu(b4, dia_ban_tam, monkeypatch, capsys):
    """Lần trước ngắt sau khi OCR (JSON đã ghi) mà chưa kịp ghi manifest / nối bảng: hồ sơ đó coi là đã OCR (không OCR lại) nhưng dòng
    và mục manifest được bù từ JSON."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.ocr_source_folder(DV)
    _ba_ho_so(nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.batch_folder(PHIEN)
    ingest.save_upload([('HS9 - GCN.pdf', P('9g'))], nguon)
    (td['DOSSIER'] / 'HS9').mkdir()
    (td['DOSSIER'] / 'HS9' / 'HS9 - GCN.pdf').write_bytes(P('9g'))
    e = ingest.ManifestEntry(ten_file='HS9 - GCN.pdf', duong_dan='HS9/HS9 - GCN.pdf', ma_ho_so='HS9', loai='GCN', trang_thai='ok', sha256='x')
    ocr_gia(b4, [])('HS9', {'GCN': [e], 'GT': []}, td['DOSSIER'], td['BATCH'], False)  # JSON có, manifest / bảng chưa
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and 'bù từ JSON: HS9' in out and 'bù 1 hồ sơ có JSON mà bảng chưa có dòng' in out, out
    assert 'HS9#1' in _bang(td['REVIEW'])
    tk = json.loads(td['SUMMARY'].read_text(encoding='utf-8'))
    assert tk['ho_so'] == 4 and tk['dong_sau_tach'] == 4


def test_buoc0_theo_don_vi_bao_so_ho_so_va_khong_loi_khi_phien_da_co(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.ocr_source_folder(DV)
    _ba_ho_so(nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    from ocr import llm_ocr
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    kt = load_script('0_kiem_tra.py')
    ingest.save_upload([('HS4/GT.pdf', P('4t'))], nguon)
    kt.main(['--don-vi', DV, '--dia-ban', 't/p'])
    out = capsys.readouterr().out
    assert f'Đơn vị "{DV}" → phiên {PHIEN}: 4 hồ sơ trong nguồn; 1 hồ sơ chưa OCR' in out and '3 đã OCR' in out, out
    assert 'đã có kết quả — OCR mới chỉ làm hồ sơ chưa OCR' in out and 'Không có lỗi chặn' in out
    assert '4 mã hồ sơ' in out                                                        # "GT.pdf" trong HS4/ tính theo mã của thư mục
