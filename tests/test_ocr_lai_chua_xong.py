"""Rà soát RV-4 (người dùng chốt 30/10/2026): hồ sơ có trang OCR hỏng (hết hạn mức 9router, hết giờ chờ, lỗi nhà cung cấp, thiếu engine —
trang status != 'ok') vẫn có JSON nên trước đây bị coi là đã OCR: "OCR mới" lần sau bỏ qua, chỉ còn Ép chạy lại cả đơn vị. Nay hồ sơ có
JSON ở CHÍNH phiên ocr_<đơn vị> mà còn trang lỗi là "chưa OCR xong" (tong_ket.json 'ho_so_chua_xong'): OCR mới tự OCR lại cả hồ sơ vào
cùng phiên — ho_so/<Mã>/ cũ dời vào _cu_<giờ>/ho_so/, dòng máy đọc mới đánh số tiếp, dòng cũ còn "Chưa kiểm" đặt Loại bỏ, dòng cũ đã rà
soát giữ nguyên + ⚠; vẫn lỗi thì lần sau thử lại (đếm số lần). Máy và kho Drive / Sheets giả, giao diện. OCR giả, dữ liệu bịa, không gọi
9router hay Google thật."""

import json
import sys

import pytest

import config
from conftest import load_script
from ocr import extract, ingest, review
from test_ocr_theo_don_vi import AN, DV, PHIEN, P, _bang, _bang_kho, _chay, _chay_trong, _dong, b4, kgu  # noqa: F401 (fixture)

HET = 'het_han_muc: 9router báo 429 (giả)'


def ocr_trang(b4, goi, het, so_dong=None, hong=()):
    """Như process_ho_so (chữ ký có id_dau, theo_don_vi): mã trong `het` có trang GT hết hạn mức (status 'loi'); dòng đánh số từ id_dau
    (so_dong {mã: số dòng}, mặc định 1); trang lỗi → _loi_note thật (phân loại "Chưa OCR xong"); mã trong `hong` ném lỗi (không có
    JSON). Ghi <Mã>.json như thật."""
    so_dong = so_dong or {}

    def ocr(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract', id_dau=1, theo_don_vi=False):
        goi.append(ma)
        if ma in hong:
            raise RuntimeError(f'pdfium: không đọc được {ma} (lỗi giả)')
        d = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
        d.mkdir(parents=True, exist_ok=True)
        documents = []
        for loai in ('GCN', 'GT'):
            for e in docs[loai]:
                assert (ho_so_dir / e.duong_dan).is_file(), e.duong_dan
                loi = ma in het and loai == 'GT'
                documents.append({'file': e.ten_file, 'loai': loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
                                  'pages': [{'page': 1, 'status': 'loi' if loi else 'ok', 'engine': 'llm', 'error': HET if loi else '',
                                             'text': '' if loi else 'giả'}]})
        rows = [_dong(ma, id_dau + i) for i in range(so_dong.get(ma, 1))]
        issues = []
        b4._loi_note(documents, rows, issues, theo_don_vi)
        hs = {'ma_ho_so': ma, 'rows': rows, 'issues': issues, 'people': [], 'certificate': None, 'documents': documents}
        if id_dau != 1:
            hs['id_dau'] = id_dau
        (d / f'{ingest.safe_stem(ma)}.json').write_text(json.dumps(review.sach_sau(extract.to_jsonable(hs)), ensure_ascii=False),
                                                         encoding='utf-8')
        n = sum(len(x['pages']) for x in documents)
        n_loi = sum(1 for x in documents for p in x['pages'] if p['status'] != 'ok')
        st = {k: 0 for k in b4.TRANG_KEYS}
        st.update({'trang_ok': n - n_loi, 'trang_llm': n - n_loi, 'trang_loi': n_loi, 'trang_het_han_muc': n_loi, 'trang_chua_ocr': n_loi,
                   'giay': 0.1})
        return rows, len(issues), st
    return ocr


def _chuan_bi(b4, monkeypatch, goi, het, so_dong=None, hong=()):
    monkeypatch.setattr(b4, 'process_ho_so', ocr_trang(b4, goi, het, so_dong, hong))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))


def _tk(td):
    return json.loads(td['TONG_KET'].read_text(encoding='utf-8'))


def _ui():
    if str(config.PROJECT_ROOT / 'ui') not in sys.path:
        sys.path.insert(0, str(config.PROJECT_ROOT / 'ui'))
    from core import commands, paths, tien_trinh
    return commands, paths, tien_trinh


# ---------------------------------------------------------------- máy
def test_rv4_het_han_muc_lan_sau_ocr_moi_tu_ocr_lai(b4, dia_ban_tam, monkeypatch, capsys):
    """200 hồ sơ, hết hạn mức giữa chừng → hôm sau bấm OCR mới: hồ sơ có trang hết hạn mức được OCR lại (cả hồ sơ, PDF mới thay trong
    nguồn, không cảnh báo "PDF khác") cùng hồ sơ mới; dòng cũ "Chưa kiểm" đặt Loại bỏ, dòng mới đánh số tiếp (HS1#3, #4 sau #1, #2),
    JSON mới mang id_dau; hồ sơ tốt và dòng đã rà soát giữ nguyên; thư mục cũ dời vào _cu_ (không xóa); tong_ket bỏ hồ sơ khỏi
    'ho_so_chua_xong', trừ số dòng cũ; Bước 5 (mặc định: chỉ xuất khi mọi dòng đạt chuẩn) xuất dòng mới, không xuất dòng Loại bỏ."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het, so_dong={'HS1': 2})
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g')), ('HS3 - GCN.pdf', P('3g'))], nguon)
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    assert 'HẾT HẠN MỨC 9router: 1 trang' in out and 'bấm OCR mới lần nữa' in out, out
    assert 'chỉ hồ sơ chưa OCR xong được OCR lại' in out and 'KHÔNG --don-vi' not in out, out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS1#2', 'HS2#1', 'HS3#1'} and bang['HS1#1']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong'
    assert 'bấm OCR mới lần nữa' in bang['HS1#1']['Vấn đề tự phát hiện'] and 'mã phiên mới' not in bang['HS1#1']['Vấn đề tự phát hiện']
    assert _tk(td)['ho_so_chua_xong'] == {'HS1': 1}
    review.update_review(td['RA_SOAT'], {'HS2#1': {'_trang_thai': review.STATUS_DA, 'H': 'TRAN SUA TAY'}})

    het.clear()                                                                        # hôm sau: hạn mức mở lại
    (nguon / 'HS1' / 'HS1 - GT.pdf').write_bytes(P('1x'))                             # người dùng thay luôn GT của HS1
    ingest.luu_tai_len([('HS4 - GCN.pdf', P('4g'))], nguon)
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert sorted(goi) == ['HS1', 'HS4'], out
    assert 'nguồn có PDF khác' not in out and f'1 hồ sơ chưa OCR xong ở phiên {PHIEN}' in out, out
    assert 'OCR lại 1 hồ sơ chưa OCR xong: 1 xong hẳn' in out and '1 hồ sơ mới, 1 hồ sơ OCR lại' in out, out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS1#2', 'HS1#3', 'HS1#4', 'HS2#1', 'HS3#1', 'HS4#1'}, set(bang)
    for i in ('HS1#1', 'HS1#2'):
        assert bang[i]['Trạng thái rà soát'] == review.STATUS_LOAI and 'Đã OCR lại' in bang[i]['Ghi chú người kiểm'], bang[i]
    assert bang['HS1#3']['Trạng thái rà soát'] == review.STATUS_CHUA and bang['HS1#3']['Phân loại C,D,I,J (OCR)'] == 'Đủ C, D, I, J'
    assert bang['HS2#1']['Trạng thái rà soát'] == review.STATUS_DA and bang['HS2#1']['H · Họ và tên'] == 'TRAN SUA TAY'
    cu = list(td['DOT'].glob('_cu_*/ho_so/HS1'))
    assert len(cu) == 1 and (cu[0] / 'HS1.json').is_file() and (cu[0] / 'HS1 - GT.pdf').read_bytes() == P('1t')
    assert (td['HO_SO'] / 'HS1' / 'HS1 - GT.pdf').read_bytes() == P('1x')
    js = json.loads((td['HO_SO'] / 'HS1' / 'HS1.json').read_text(encoding='utf-8'))
    assert js['id_dau'] == 3 and [r['_id'] for r in js['rows']] == ['HS1#3', 'HS1#4']
    tk = _tk(td)
    assert 'ho_so_chua_xong' not in tk and tk['ocr_lai']['HS1']['lan'] == 1, tk
    assert tk['ho_so'] == 4 and tk['dong_sau_tach'] == 5 and tk['trang_chua_ocr'] == 0, tk
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    hs1 = ingest.group_by_ho_so(b4._tu_dict(mf['files']))['HS1']
    assert len(hs1['GCN']) == 1 and len(hs1['GT']) == 1
    commands, _, tien_trinh = _ui()
    cau = tien_trinh.cau_ket_qua_ocr_don_vi(tien_trinh.tom_tat_ocr_don_vi(out))
    assert cau.startswith('Đã OCR thêm 1 hồ sơ') and 'OCR lại 1 hồ sơ chưa OCR xong: 1 xong hẳn' in cau, cau

    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)                              # không còn gì: không OCR, bảng giữ nguyên
    assert goi == [] and len(_bang(td['RA_SOAT'])) == 7

    review.update_review(td['RA_SOAT'], {i: {'_trang_thai': review.STATUS_DA} for i, r in _bang(td['RA_SOAT']).items()
                                         if r['Trạng thái rà soát'] == review.STATUS_CHUA})
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', PHIEN, '--dia-ban', 't/p'])
    capsys.readouterr()
    b5.main()
    out = capsys.readouterr().out
    assert 'BIEU 01 5 dòng' in out and 'loại bỏ 2' in out and 'không thấy JSON' not in out, out[-1500:]

    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dia-ban', 't/p', '--dot', PHIEN, '--phan-tich-lai'])
    b4.main()                                                                          # phân tích lại giữ số dòng đã đánh tiếp
    moi = sorted(td['DOT'].glob('ra_soat_moi_*.xlsx'))
    assert moi and all(int(i.split('#')[1]) >= 3 for i in _bang(moi[-1]) if i.startswith('HS1#'))


def test_rv4_van_loi_thi_lan_sau_thu_lai_va_dem_so_lan(b4, dia_ban_tam, monkeypatch, capsys):
    """Trang vẫn lỗi (nhà cung cấp từ chối mãi): mỗi lần OCR mới thử lại hồ sơ đó (chấp nhận tốn hạn mức), log và câu kết quả nói rõ hồ
    sơ nào còn trang lỗi, đã OCR lại mấy lần, lần sau sẽ thử lại; dòng cũ Loại bỏ, dòng mới đánh số tiếp mỗi lần."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    commands, paths, tien_trinh = _ui()
    tt = config.tinh_trang_don_vi(DV)
    assert tt['chua_xong'] == {'HS1': 1} and tt['chua_ocr'] == [] and tt['thay'] == {}, tt
    assert commands.cau_don_vi(tt) == 'Đơn vị có 2 hồ sơ, 2 đã OCR (1 chưa OCR xong) — lần này OCR 0 hồ sơ chưa OCR + 1 hồ sơ OCR lại'
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)                 # Bước 0 cũng báo trước
    capsys.readouterr()
    load_script('0_kiem_tra.py').main(['--don-vi', DV, '--dia-ban', 't/p'])
    assert 'trừ 1 chưa OCR xong (còn trang lỗi): Bước 4 OCR lại' in capsys.readouterr().out
    for lan in (1, 2):
        goi.clear()
        out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
        assert goi == ['HS1'], out
        assert (f'OCR lại 1 hồ sơ chưa OCR xong: 0 xong hẳn, 1 vẫn còn trang chưa OCR được (HS1: 1 trang, đã OCR lại {lan} lần)' in out
                and 'lần sau bấm OCR mới sẽ thử lại' in out), out
        bang = _bang(td['RA_SOAT'])
        assert set(bang) == {'HS2#1'} | {f'HS1#{n}' for n in range(1, lan + 2)}, set(bang)
        assert all(bang[f'HS1#{n}']['Trạng thái rà soát'] == review.STATUS_LOAI for n in range(1, lan + 1))
        assert bang[f'HS1#{lan + 1}']['Trạng thái rà soát'] == review.STATUS_CHUA
        assert bang[f'HS1#{lan + 1}']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong'
        tk = _tk(td)
        assert tk['ho_so_chua_xong'] == {'HS1': 1} and tk['ocr_lai']['HS1']['lan'] == lan and tk['dong_sau_tach'] == 2, tk
        cau = tien_trinh.cau_ket_qua_ocr_don_vi(tien_trinh.tom_tat_ocr_don_vi(out))
        assert 'vẫn còn trang chưa OCR được (HS1: 1 trang, đã OCR lại' in cau and 'thử lại' in cau, cau
    assert len(list(td['DOT'].glob('_cu_*/ho_so/HS1/HS1.json'))) == 2


def test_rv4_dong_cu_da_ra_soat_thi_giu_va_canh_bao(b4, dia_ban_tam, monkeypatch, capsys):
    """Dòng cũ của hồ sơ OCR lại mà người kiểm đã đổi trạng thái / sửa giá trị / ghi chú → giữ nguyên, log ⚠ nêu ID để xem cả dòng cũ
    lẫn dòng mới; dòng cũ chưa đụng tới đặt Loại bỏ."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het, so_dong={'HS1': 4})
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t'))], dia_ban_tam.thu_muc_nguon_ocr(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    review.update_review(td['RA_SOAT'], {'HS1#1': {'_trang_thai': review.STATUS_DA}, 'HS1#2': {'H': 'SUA TAY'},
                                         'HS1#3': {'_ghi_chu': 'đã xem ảnh'}})
    het.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {f'HS1#{n}' for n in range(1, 9)}, set(bang)
    assert bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_DA
    assert bang['HS1#2']['Trạng thái rà soát'] == review.STATUS_CHUA and bang['HS1#2']['H · Họ và tên'] == 'SUA TAY'
    assert bang['HS1#3']['Trạng thái rà soát'] == review.STATUS_CHUA and bang['HS1#3']['Ghi chú người kiểm'] == 'đã xem ảnh'
    assert bang['HS1#4']['Trạng thái rà soát'] == review.STATUS_LOAI
    assert '⚠' in out and 'giữ nguyên: HS1#1, HS1#2, HS1#3' in out, out
    review.update_review(td['RA_SOAT'], {i: {'_trang_thai': review.STATUS_DA} for i, r in bang.items()
                                         if r['Trạng thái rà soát'] == review.STATUS_CHUA})
    b5 = load_script('5_export_ocr_report.py')                                       # Bước 5 nhắc dòng cũ giữ lại sẽ xuất trùng
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', PHIEN, '--dia-ban', 't/p'])
    capsys.readouterr()
    b5.main()
    out = capsys.readouterr().out
    assert '3 dòng của lần OCR trước của hồ sơ đã OCR lại vẫn được xuất' in out and all(f'↳ HS1#{i}' in out for i in (1, 2, 3)) and 'không thấy JSON' not in out, out
    assert 'BIEU 01 7 dòng' in out, out[-800:]


def test_rv4_ocr_lai_xong_ma_noi_bang_hong_lan_sau_bu_dong_moi_giu_dong_cu(b4, dia_ban_tam, monkeypatch, capsys):
    """Như RV-8 cho hồ sơ OCR lại: lần OCR lại xong (tong_ket đã bỏ hồ sơ khỏi 'ho_so_chua_xong') mà bảng đang mở trong Excel → lần sau
    không OCR gì nhưng vẫn bù dòng mới HS1#3, #4 từ JSON (bảng chỉ có dòng cũ). Dòng cũ khi đó không còn giá trị máy đọc để so (JSON cũ
    đọc ở lượt trước, đã dời vào _cu_) → giữ nguyên + ⚠, kể cả dòng người kiểm đã gõ tay giá trị mà vẫn "Chưa kiểm" (R4-1: trước đây đặt
    Loại bỏ — Bước 5 không xuất giá trị người kiểm đã sửa)."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het, so_dong={'HS1': 2})
    ingest.luu_tai_len([('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))], dia_ban_tam.thu_muc_nguon_ocr(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    review.update_review(td['RA_SOAT'], {'HS1#1': {'H': 'GO TAY TU ANH'}})
    het.clear()
    noi_that = review.noi_review

    def mo_trong_excel(*a, **k):
        raise PermissionError('ra_soat.xlsx đang mở (giả)')
    monkeypatch.setattr(review, 'noi_review', mo_trong_excel)
    with pytest.raises(SystemExit, match='Chưa nối được dòng'):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert 'ho_so_chua_xong' not in _tk(td) and set(_bang(td['RA_SOAT'])) == {'HS1#1', 'HS1#2', 'HS2#1'}
    monkeypatch.setattr(review, 'noi_review', noi_that)
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and 'bù 1 hồ sơ có JSON mà bảng chưa có dòng' in out and 'cũ đặt Loại bỏ' not in out, out
    assert 'không còn giá trị máy đọc cũ để so — giữ nguyên: HS1#1, HS1#2' in out, out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS1#2', 'HS1#3', 'HS1#4', 'HS2#1'}, set(bang)
    assert all(bang[i]['Trạng thái rà soát'] == review.STATUS_CHUA for i in ('HS1#1', 'HS1#2', 'HS1#3', 'HS1#4'))
    assert bang['HS1#1']['H · Họ và tên'] == 'GO TAY TU ANH'


def test_dong_moi_cua_ho_so_ocr_lai_da_xoa_khong_song_lai(b4, dia_ban_tam, monkeypatch, capsys):
    """22/11/2026 (Cẩm Lý): hồ sơ OCR lại, người kiểm giữ dòng cũ đã kiểm và xóa hết dòng mới #3, #4 → lần OCR mới sau (hồ sơ khác) không
    thêm lại: tong_ket 'ocr_lai' ghi 'da_noi'. OCR lại lần nữa thì dòng của lần đó vẫn vào bảng; bảng không còn dòng nào của hồ sơ thì vẫn
    bù cả hồ sơ."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het, so_dong={'HS1': 2})
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    ingest.luu_tai_len([('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    review.update_review(td['RA_SOAT'], {i: {'_trang_thai': review.STATUS_DA} for i in ('HS1#1', 'HS1#2')})
    het.clear()
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)                                    # OCR lại xong hẳn → HS1#3, #4
    assert _tk(td)['ocr_lai']['HS1'] == {'lan': 1, 'id_dau': 3, 'id_cuoi': 4, 'da_noi': True}
    for i in ('HS1#3', 'HS1#4'):
        review.xoa_dong_review(td['RA_SOAT'], i)
    goi.clear()
    ingest.luu_tai_len([('HS3 - GCN.pdf', P('3g'))], nguon)
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == ['HS3'] and '(bù' not in out and 'giữ nguyên:' not in out, out
    assert set(_bang(td['RA_SOAT'])) == {'HS1#1', 'HS1#2', 'HS2#1', 'HS3#1'}
    assert _tk(td)['ocr_lai']['HS1']['da_noi'] is True

    _chay(b4, monkeypatch, capsys, '--don-vi', DV, '--ocr-lai', 'HS1')                 # OCR lại lần hai: dòng mới #5, #6 vào bảng
    assert set(_bang(td['RA_SOAT'])) == {'HS1#1', 'HS1#2', 'HS1#5', 'HS1#6', 'HS2#1', 'HS3#1'}
    assert _tk(td)['ocr_lai']['HS1'] == {'lan': 2, 'id_dau': 5, 'id_cuoi': 6, 'da_noi': True}

    for i in ('HS1#1', 'HS1#2', 'HS1#5', 'HS1#6'):                                     # bảng không còn dòng nào của HS1: bù cả hồ sơ
        review.xoa_dong_review(td['RA_SOAT'], i)
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert '(bù 1 hồ sơ có JSON mà bảng chưa có dòng)' in out, out
    assert set(_bang(td['RA_SOAT'])) == {'HS1#5', 'HS1#6', 'HS2#1', 'HS3#1'}


def test_rv4_ocr_lai_ma_loi_han_lan_sau_danh_so_sau_dong_cu(b4, dia_ban_tam, monkeypatch, capsys):
    """Lần OCR lại hồ sơ chưa OCR xong mà hồ sơ ném lỗi hẳn (không còn JSON — thư mục cũ đã dời vào _cu_): hồ sơ thành "lỗi khi OCR" (dòng
    chờ #0), dòng cũ HS1#1 giữ; lần sau OCR được thì dòng mới đánh số sau dòng cũ (HS1#2, không trùng HS1#1), dòng chờ HS1#0 đặt Loại bỏ;
    HS1#1 không còn giá trị máy đọc để so (JSON cũ đã dời ở lần trước) → giữ nguyên + ⚠ (R4-1)."""
    goi, het, hong = [], {'HS1'}, set()
    _chuan_bi(b4, monkeypatch, goi, het, hong=hong)
    ingest.luu_tai_len([('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))], dia_ban_tam.thu_muc_nguon_ocr(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    hong.add('HS1')
    with pytest.raises(SystemExit, match='1 hồ sơ lỗi khi OCR'):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    tk = _tk(td)
    assert 'ho_so_chua_xong' not in tk and list(tk['ho_so_loi']) == ['HS1'] and tk['ocr_lai']['HS1']['id_cuoi'] == 1, tk
    assert set(_bang(td['RA_SOAT'])) == {'HS1#0', 'HS1#1', 'HS2#1'}
    hong.clear()
    het.clear()
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    bang = _bang(td['RA_SOAT'])
    assert goi == ['HS1'] and set(bang) == {'HS1#0', 'HS1#1', 'HS1#2', 'HS2#1'}, set(bang)
    assert bang['HS1#0']['Trạng thái rà soát'] == review.STATUS_LOAI and bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_CHUA
    assert 'giữ nguyên: HS1#1' in out, out
    assert bang['HS1#2']['Trạng thái rà soát'] == review.STATUS_CHUA and _tk(td)['ocr_lai']['HS1']['lan'] == 2


def test_rv4_chi_tao_lai_bang_tinh_lai_chua_xong_tu_json(b4, dia_ban_tam, monkeypatch, capsys):
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het)
    ingest.luu_tai_len([('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))], dia_ban_tam.thu_muc_nguon_ocr(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    tk = _tk(td)
    del tk['ho_so_chua_xong']
    td['TONG_KET'].write_text(json.dumps(tk), encoding='utf-8')
    _chay(b4, monkeypatch, capsys, '--dot', PHIEN, '--chi-tao-ra-soat')
    assert _tk(td)['ho_so_chua_xong'] == {'HS1': 1}


def test_r41_lan_ocr_lai_thu_hai_giu_dong_cu_nguoi_kiem_da_sua_gia_tri(b4, dia_ban_tam, monkeypatch, capsys):
    """R4-1: hết hạn mức hai lần. Lần 1 HS1#1, #2; người kiểm gõ tay H vào HS1#1 (vẫn "Chưa kiểm"). Lần 2 vẫn hết hạn mức: HS1#1 giữ (⚠),
    HS1#2 chưa ai đụng → Loại bỏ, dòng mới #3, #4. Lần 3 OCR được: JSON cũ đọc lần này chỉ có #3, #4 — HS1#1 không còn giá trị máy đọc
    để so → giữ nguyên + ⚠ (trước đây đặt Loại bỏ vì chỉ xét trạng thái + ghi chú), #3, #4 chưa ai đụng → Loại bỏ."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het, so_dong={'HS1': 2})
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t'))], dia_ban_tam.thu_muc_nguon_ocr(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    review.update_review(td['RA_SOAT'], {'HS1#1': {'H': 'GO TAY TU ANH'}})
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)                              # lần 2: vẫn hết hạn mức
    bang = _bang(td['RA_SOAT'])
    assert bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_CHUA and 'giữ nguyên: HS1#1;' in out, out
    assert bang['HS1#2']['Trạng thái rà soát'] == review.STATUS_LOAI and set(bang) == {f'HS1#{n}' for n in range(1, 5)}
    het.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)                              # lần 3: OCR được
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {f'HS1#{n}' for n in range(1, 7)}, set(bang)
    assert bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_CHUA and bang['HS1#1']['H · Họ và tên'] == 'GO TAY TU ANH'
    assert [bang[f'HS1#{n}']['Trạng thái rà soát'] for n in range(2, 7)] == [review.STATUS_LOAI] * 3 + [review.STATUS_CHUA] * 2
    assert '2 dòng "Chưa OCR xong" cũ đặt Loại bỏ' in out and 'giữ nguyên: HS1#1;' in out, out


def test_r42_dung_sau_khi_doi_cu_lan_sau_noi_dong_moi_khong_trung_id(b4, dia_ban_tam, monkeypatch, capsys):
    """R4-2: lần 2 OCR lại HS1 — ho_so/HS1/ cũ đã dời vào _cu_, bấm Dừng trước khi HS1 ghi JSON (tong_ket chưa ghi id_dau). Lần 3 HS1
    thành "chưa OCR" (không còn JSON ở phiên) nhưng vẫn đánh số sau ID máy đọc đang có trong bảng (#3, #4 — trước đây #1, #2 trùng dòng
    cũ, hàm nối bỏ hết, bảng giữ dòng "Chưa OCR xong"); dòng cũ không còn giá trị máy đọc để so → giữ + ⚠ (R4-1); tong_ket xong hẳn."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het, so_dong={'HS1': 2})
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))],
                       dia_ban_tam.thu_muc_nguon_ocr(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    het.clear()
    that = ocr_trang(b4, goi, het, so_dong={'HS1': 2})

    def bi_dung(ma, *a, **k):
        raise KeyboardInterrupt('Dừng (giả)')
    monkeypatch.setattr(b4, 'process_ho_so', bi_dung)
    with pytest.raises(KeyboardInterrupt):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert list(td['DOT'].glob('_cu_*/ho_so/HS1/HS1.json')) and not (td['HO_SO'] / 'HS1' / 'HS1.json').exists()
    assert _tk(td)['ho_so_chua_xong'] == {'HS1': 1} and 'ocr_lai' not in _tk(td)
    monkeypatch.setattr(b4, 'process_ho_so', that)
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == ['HS1'] and '.xlsx: thêm 2 dòng' in out and 'giữ nguyên: HS1#1, HS1#2;' in out, out
    js = json.loads((td['HO_SO'] / 'HS1' / 'HS1.json').read_text(encoding='utf-8'))
    assert js['id_dau'] == 3 and [r['_id'] for r in js['rows']] == ['HS1#3', 'HS1#4']
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS1#2', 'HS1#3', 'HS1#4', 'HS2#1'}, set(bang)
    assert all(bang[f'HS1#{n}']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong' for n in (1, 2))
    assert all(bang[f'HS1#{n}']['Phân loại C,D,I,J (OCR)'] == 'Đủ C, D, I, J' for n in (3, 4))
    assert all(r['Trạng thái rà soát'] == review.STATUS_CHUA for r in bang.values())
    tk = _tk(td)
    assert 'ho_so_chua_xong' not in tk and tk['ocr_lai']['HS1'] == {'lan': 1, 'id_dau': 3, 'id_cuoi': 4, 'da_noi': True}, tk
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)                              # không còn gì: không OCR, không nối thêm
    assert goi == [] and len(_bang(td['RA_SOAT'])) == 5 and 'giữ nguyên:' not in out, out


def test_r42_ho_so_tam_ra_khoi_manifest_giu_ocr_lai_va_khong_trung_id(b4, dia_ban_tam, monkeypatch, capsys):
    """R4-2: hồ sơ chưa OCR xong đã OCR lại một lần (ocr_lai id_cuoi 2); lần sau mọi PDF của nó bị thay bằng file hỏng → kết quả cũ dời
    _cu_, hồ sơ tạm ra khỏi manifest (không OCR) — tong_ket vẫn giữ mục 'ocr_lai' (trước đây bị lọc mất); thay lại PDF tốt → dòng mới
    đánh số sau mọi dòng cũ (#3), không trùng."""
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het)
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    ingest.luu_tai_len([('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)                                    # OCR lại lần 1: vẫn hết hạn mức → HS1#2
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    assert _tk(td)['ocr_lai']['HS1'] == {'lan': 1, 'id_dau': 2, 'id_cuoi': 2, 'da_noi': True}
    (nguon / 'HS1' / 'HS1 - GT.pdf').write_bytes(b'khong phai pdf')                  # thay bằng file hỏng
    goi.clear()
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    tk = _tk(td)
    assert goi == [] and tk['ocr_lai']['HS1']['id_cuoi'] == 2 and 'ho_so_chua_xong' not in tk, tk
    (nguon / 'HS1' / 'HS1 - GT.pdf').write_bytes(P('1x'))                             # thay lại bản tốt, hạn mức đã mở
    het.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    bang = _bang(td['RA_SOAT'])
    assert goi == ['HS1'] and set(bang) == {'HS1#1', 'HS1#2', 'HS1#3', 'HS2#1'}, (set(bang), out)
    assert bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_LOAI and bang['HS1#2']['Trạng thái rà soát'] == review.STATUS_CHUA
    assert bang['HS1#3']['Phân loại C,D,I,J (OCR)'] == 'Đủ C, D, I, J' and 'giữ nguyên: HS1#2;' in out, out
    assert _tk(td)['ocr_lai']['HS1'] == {'lan': 2, 'id_dau': 3, 'id_cuoi': 3, 'da_noi': True}


def test_r43_dung_sau_khi_ocr_lai_xong_lan_sau_khong_ocr_lai(b4, dia_ban_tam, monkeypatch, capsys):
    """R4-3: lần 2 HS1 OCR lại xong (JSON mới toàn trang ok, id_dau 2) rồi bấm Dừng khi đang OCR HS3 (trước khi ghi tong_ket). Lần 3:
    tong_ket cũ vẫn ghi HS1 chưa OCR xong nhưng JSON hiện có đã đủ trang → không OCR lại (không tốn hạn mức), bỏ khỏi 'ho_so_chua_xong',
    dòng HS1#2 bù từ JSON; dòng cũ HS1#1 không còn giá trị máy đọc để so → giữ + ⚠."""
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het)
    ingest.luu_tai_len([('HS1 - GT.pdf', P('1t'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    het.clear()
    ingest.luu_tai_len([('HS3 - GCN.pdf', P('3g'))], nguon)
    that = ocr_trang(b4, goi, het)

    def ocr(ma, *a, **k):
        if ma == 'HS3':
            raise KeyboardInterrupt('Dừng (giả)')
        return that(ma, *a, **k)
    monkeypatch.setattr(b4, 'process_ho_so', ocr)
    with pytest.raises(KeyboardInterrupt):
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert _tk(td)['ho_so_chua_xong'] == {'HS1': 1}
    monkeypatch.setattr(b4, 'process_ho_so', that)
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == ['HS3'] and '1 hồ sơ đã OCR lại xong ở lần chạy trước (dừng trước khi ghi tổng kết) — không OCR lại: HS1' in out, out
    assert 'bù 1 hồ sơ có JSON mà bảng chưa có dòng' in out and 'giữ nguyên: HS1#1;' in out, out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS1#2', 'HS3#1'} and bang['HS1#2']['Phân loại C,D,I,J (OCR)'] == 'Đủ C, D, I, J', set(bang)
    tk = _tk(td)
    assert 'ho_so_chua_xong' not in tk and tk['ocr_lai']['HS1'] == {'lan': 1, 'id_dau': 2, 'id_cuoi': 2, 'da_noi': True}, tk
    assert config.tinh_trang_don_vi(DV)['chua_xong'] == {}


def test_rv4_process_ho_so_danh_so_tiep_va_ghi_chu_theo_phien(b4, tmp_path, monkeypatch):
    """process_ho_so thật (đọc PDF giả): id_dau đánh số dòng tiếp và ghi vào JSON; ghi chú "Chưa OCR xong" ở phiên theo đơn vị bảo bấm
    OCR mới lần nữa, phiên theo ngày giữ lời cũ (mã phiên mới)."""
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda pdf, d, lang=None, alt_lang=None, engine=None: [
        extract.PageRead(file=pdf.name, page=1, engine='llm', status='loi', error=HET)])
    (tmp_path / 'nguon' / 'HS1').mkdir(parents=True)
    (tmp_path / 'nguon' / 'HS1' / 'HS1 - GCN.pdf').write_bytes(P('1g'))
    e = ingest.ManifestEntry(ten_file='HS1 - GCN.pdf', duong_dan='HS1/HS1 - GCN.pdf', ma_ho_so='HS1', loai='GCN', trang_thai='ok', sha256='x')
    rows, _, st = b4.process_ho_so('HS1', {'GCN': [e], 'GT': []}, tmp_path / 'nguon', tmp_path / 'a', False, 'llm', 4, True)
    assert rows and [r['_id'] for r in rows] == [f'HS1#{4 + i}' for i in range(len(rows))] and st['trang_het_han_muc'] == 1
    assert 'bấm OCR mới lần nữa' in rows[0]['_issues'][-1] and 'mã phiên mới' not in rows[0]['_issues'][-1]
    js = json.loads((tmp_path / 'a' / 'ho_so' / 'HS1' / 'HS1.json').read_text(encoding='utf-8'))
    assert js['id_dau'] == 4 and js['rows'][0]['_id'] == 'HS1#4'
    rows, _, _ = b4.process_ho_so('HS1', {'GCN': [e], 'GT': []}, tmp_path / 'nguon', tmp_path / 'b', False, 'llm')
    assert rows[0]['_id'] == 'HS1#1' and 'mã phiên mới' in rows[0]['_issues'][-1]
    assert 'id_dau' not in json.loads((tmp_path / 'b' / 'ho_so' / 'HS1' / 'HS1.json').read_text(encoding='utf-8'))


# ---------------------------------------------------------------- kho Drive / Sheets giả
def test_rv4_kho_ocr_lai_ho_so_chua_xong_khong_xung_dot(b4, kgu, monkeypatch, capsys):
    """Trên kho: tinh_trang_don_vi biết hồ sơ chưa OCR xong qua tong_ket (không tải JSON); bộ chạy kéo PDF nguồn của hồ sơ OCR lại (bản vừa thay
    trên Drive), dời ho_so/<Mã>/ cũ trên Drive vào _cu_<giờ>/ho_so/, không sinh bản xung_dot; Sheet: dòng cũ Loại bỏ, dòng mới đánh số
    tiếp, dòng đã rà soát giữ chỉnh sửa; tong_ket trên kho bỏ hồ sơ khỏi 'ho_so_chua_xong'."""
    import chay_tren_kho
    from kho import dinh_danh as dd
    from kho.bang import BangRef
    from kho.kho import Kho
    k, b, kho_ui = kgu.k, kgu.b, kgu.kho_ui
    goi, het, keo = [], {'HS1'}, []
    _chuan_bi(b4, monkeypatch, goi, het)
    goc_tai_ve = Kho.tai_ve
    monkeypatch.setattr(Kho, 'tai_ve', lambda self, p, dich, t=None: keo.append(p) or goc_tai_ve(self, p, dich, t=t))
    kho_ui.tai_len_ho_so(DV, [('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g'))])
    argv = ['--buoc', '4', '--dia-ban', 't/p', '--', '4_ocr_processor.py', '--don-vi', DV, '--dia-ban', 't/p', '--engine', 'llm']
    chay = _chay_trong(b4, monkeypatch, kgu.root)
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0, capsys.readouterr().out
    capsys.readouterr()
    goc = f't/p/dot/{PHIEN}'
    assert json.loads(k.doc_bytes(f'{goc}/tong_ket.json'))['ho_so_chua_xong'] == {'HS1': 1}
    bang, t = _bang_kho(k, b)
    assert set(bang) == {'HS1#1', 'HS2#1'}
    review.sua_ra_soat_sheets(b, BangRef(t.id, review.SHEET), {'HS2#1': {'_trang_thai': review.STATUS_DA, 'H': 'TRAN SUA TAY'}}, bang)
    kho_ui.lam_moi()
    tt = kho_ui.tinh_trang_don_vi(DV)
    assert tt['chua_xong'] == {'HS1': 1} and tt['chua_ocr'] == [] and not tt['thay'], tt

    k.ghi_bytes(f't/p/dau_vao/ho_so_quet/{DV}/HS1/HS1 - GT.pdf', P('1x'))              # thay GT ngay trên Drive
    het.clear()
    goi.clear()
    keo.clear()
    k.quen_thu_muc()
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert goi == ['HS1'] and 'OCR lại 1 hồ sơ chưa OCR xong: 1 xong hẳn' in out, out
    assert sorted(dd.ten(p) for p in keo if '/dau_vao/' in p) == ['HS1 - GCN.pdf', 'HS1 - GT.pdf']
    assert k.doc_bytes(f'{goc}/ho_so/HS1/HS1 - GT.pdf') == P('1x')
    assert json.loads(k.doc_bytes(f'{goc}/ho_so/HS1/HS1.json'))['id_dau'] == 2
    cu = [x for x in k.liet_ke(goc) if dd.ten(x.duong_dan).startswith('_cu_')]
    assert len(cu) == 1 and k.doc_bytes(f'{cu[0].duong_dan}/ho_so/HS1/HS1 - GT.pdf') == P('1t')
    assert k.thong_tin(f'{cu[0].duong_dan}/ho_so/HS1/HS1.json') is not None
    assert not [x for x in k.liet_ke(goc, de_quy=True) if 'xung_dot' in x.duong_dan]
    bang, t2 = _bang_kho(k, b)
    assert t2.id == t.id and set(bang) == {'HS1#1', 'HS1#2', 'HS2#1'}, set(bang)
    assert bang['HS1#1']['_trang_thai'] == review.STATUS_LOAI and 'Đã OCR lại' in bang['HS1#1']['_ghi_chu_kiem']
    assert bang['HS1#2']['_trang_thai'] == review.STATUS_CHUA
    assert bang['HS2#1']['_trang_thai'] == review.STATUS_DA and bang['HS2#1']['H'] == 'TRAN SUA TAY'
    tk = json.loads(k.doc_bytes(f'{goc}/tong_ket.json'))
    assert 'ho_so_chua_xong' not in tk and tk['ocr_lai']['HS1']['lan'] == 1 and tk['dong_sau_tach'] == 2, tk
    kho_ui.lam_moi()
    assert kho_ui.tinh_trang_don_vi(DV)['chua_xong'] == {}


def test_r44_kho_dong_cu_sua_tren_trinh_duyet_khong_bi_loai_bo(b4, kgu, monkeypatch, capsys):
    """Sheet: dòng cũ người kiểm đã gõ tay giá trị (vẫn "Chưa kiểm") trước khi bấm OCR mới thì giữ; dòng cũ khác bị người kiểm sửa ô trên
    trình duyệt ĐÚNG lúc bộ chạy đã đọc bảng mà chưa ghi (R4-4: trước đây kỳ vọng chỉ cột trạng thái + ghi chú nên vẫn đặt Loại bỏ) thì
    cũng giữ (kỳ vọng cả dòng — upsert_theo_khoa(ky_vong_ca_dong=True)) và báo ⚠; dòng chưa ai đụng → Loại bỏ."""
    import chay_tren_kho
    from kho import bang as B
    from kho.bang import BangRef
    k, b, kho_ui = kgu.k, kgu.b, kgu.kho_ui
    goi, het = [], {'HS1'}
    _chuan_bi(b4, monkeypatch, goi, het, so_dong={'HS1': 3})
    kho_ui.tai_len_ho_so(DV, [('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t'))])
    argv = ['--buoc', '4', '--dia-ban', 't/p', '--', '4_ocr_processor.py', '--don-vi', DV, '--dia-ban', 't/p', '--engine', 'llm']
    chay = _chay_trong(b4, monkeypatch, kgu.root)
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0
    bang, t = _bang_kho(k, b)
    review.sua_ra_soat_sheets(b, BangRef(t.id, review.SHEET), {'HS1#1': {'H': 'GO TAY'}}, bang)
    goc_upsert = B.Bang.upsert_theo_khoa

    def sua_giua_chung(self, ref, cot, khoa, dong, **kw):
        if any(d.get('ID dòng') == 'HS1#2' and d.get('Trạng thái rà soát') == review.STATUS_LOAI for d in dong):
            hien, _ = _bang_kho(k, b)                                                  # người kiểm sửa ô trên trình duyệt lúc này
            review.sua_ra_soat_sheets(b, ref, {'HS1#2': {'I': '001122334455'}}, hien)
        return goc_upsert(self, ref, cot, khoa, dong, **kw)
    monkeypatch.setattr(B.Bang, 'upsert_theo_khoa', sua_giua_chung)
    het.clear()
    k.quen_thu_muc()
    capsys.readouterr()
    assert chay_tren_kho.main(argv, kho=k, chay=chay, sr=kgu.ms.ket_noi(AN)) == 0
    out = capsys.readouterr().out
    bang, _ = _bang_kho(k, b)
    assert set(bang) == {f'HS1#{n}' for n in range(1, 7)}, set(bang)
    assert bang['HS1#1']['_trang_thai'] == review.STATUS_CHUA and bang['HS1#1']['H'] == 'GO TAY'
    assert bang['HS1#2']['_trang_thai'] == review.STATUS_CHUA and bang['HS1#2']['I'] == '001122334455'
    assert bang['HS1#3']['_trang_thai'] == review.STATUS_LOAI and 'Đã OCR lại' in bang['HS1#3']['_ghi_chu_kiem']
    assert '1 dòng "Chưa OCR xong" cũ đặt Loại bỏ' in out and 'giữ nguyên: HS1#1, HS1#2;' in out, out[-2500:]
    assert json.loads(k.doc_bytes(f't/p/dot/{PHIEN}/ho_so/HS1/HS1.json'))['id_dau'] == 4


# ---------------------------------------------------------------- giao diện
def test_rv4_cau_ket_qua_ocr_lai_chua_xong():
    """Câu kết quả Bước 4 (tien_trinh.cau_ket_qua_ocr_don_vi — trang Chạy bước OCR hiện qua API): nói số hồ sơ OCR lại, bao nhiêu xong
    hẳn, bao nhiêu còn trang lỗi (đã OCR lại mấy lần, lần sau thử lại). Chú thích Bước 4 đếm hồ sơ chưa OCR xong: tests/api/test_api_luong_ocr.py."""
    _, _, tien_trinh = _ui()
    log4 = ('[1] Đối chiếu với hồ sơ đã OCR của địa bàn (mọi phiên)\n'
            '✅ HOÀN THÀNH OCR ĐƠN VỊ BÍCH ĐỘNG: 1 hồ sơ mới, 2 hồ sơ OCR lại (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)\n'
            '   OCR lại 2 hồ sơ chưa OCR xong: 1 xong hẳn, 1 vẫn còn trang chưa OCR được (HS2: 2 trang, đã OCR lại 3 lần) — lần sau bấm '
            'OCR mới sẽ thử lại\n'
            '   Bỏ qua 1 hồ sơ đã OCR; phiên ocr_bich_dong có 4 hồ sơ, 6 dòng người–thửa\n--- kết thúc, mã thoát 0 ---')
    kq = tien_trinh.cau_ket_qua_ocr_don_vi(tien_trinh.tom_tat_ocr_don_vi(log4))
    assert kq.startswith('Đã OCR thêm'), kq
    assert 'OCR lại 2 hồ sơ chưa OCR xong: 1 xong hẳn, 1 vẫn còn trang chưa OCR được (HS2: 2 trang, đã OCR lại 3 lần)' in kq, kq
    assert 'lần sau bấm ▶ Chạy (OCR mới) sẽ thử lại' in kq, kq
    log0 = log4.replace('1 hồ sơ mới, 2 hồ sơ OCR lại', '0 hồ sơ mới, 2 hồ sơ OCR lại')
    kq0 = tien_trinh.cau_ket_qua_ocr_don_vi(tien_trinh.tom_tat_ocr_don_vi(log0))
    assert kq0.startswith('Không có hồ sơ mới') and 'OCR lại 2 hồ sơ chưa OCR xong' in kq0, kq0


def test_ocr_lai_ho_so_chon(b4, dia_ban_tam, monkeypatch, capsys):
    """--ocr-lai (14/11/2026, "OCR lại hồ sơ chọn" thay Ép chạy lại cả đơn vị): chỉ hồ sơ chọn được OCR lại vào cùng phiên — kết quả cũ vào
    _cu_, dòng cũ chưa rà soát → Loại bỏ, dòng đã rà soát giữ, dòng mới đánh số tiếp; hồ sơ khác không đụng; mã không có trong nguồn / đã
    OCR ở phiên khác chỉ báo; lần sau không OCR lại nữa. Không đi cùng --ghi-de."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi, set(), so_dong={'HS1': 2})
    nguon = dia_ban_tam.thu_muc_nguon_ocr(DV)
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS2 - GCN.pdf', P('2g'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    review.update_review(td['RA_SOAT'], {'HS1#1': {'_trang_thai': review.STATUS_DA}})
    cu = dia_ban_tam.thu_muc_dot('phien_cu')['HO_SO'] / 'HS3'                     # HS3 đã OCR ở phiên khác
    cu.mkdir(parents=True)
    (cu / 'HS3.json').write_text('{}', encoding='utf-8')
    ingest.luu_tai_len([('HS3 - GCN.pdf', P('3g'))], nguon)
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV, '--ocr-lai', 'hs1', 'HS9', 'HS3')
    assert goi == ['HS1'], (goi, out)
    assert '1 hồ sơ chọn OCR lại (--ocr-lai) — OCR lại cả hồ sơ với PDF hiện có trong nguồn: HS1' in out, out
    assert '⚠ --ocr-lai: 1 hồ sơ không có trong thư mục nguồn của đơn vị: HS9' in out, out
    assert '⚠ --ocr-lai: 1 hồ sơ đã OCR ở phiên khác — không OCR lại vào phiên này' in out and 'HS3 (đã OCR ở phiên phien_cu)' in out, out
    assert 'chưa OCR xong' not in out.split('[2]')[0], out
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {'HS1#1', 'HS1#2', 'HS1#3', 'HS1#4', 'HS2#1'}, set(bang)
    assert bang['HS1#1']['Trạng thái rà soát'] == review.STATUS_DA and bang['HS1#2']['Trạng thái rà soát'] == review.STATUS_LOAI
    assert bang['HS2#1']['Trạng thái rà soát'] == review.STATUS_CHUA
    assert any(td['DOT'].glob('_cu_*/ho_so/HS1'))
    goi.clear()
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == []
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dia-ban', 't/p', '--don-vi', DV, '--ghi-de', '--ocr-lai', 'HS1'])
    with pytest.raises(SystemExit):
        b4.main()
    commands, _, _ = _ui()
    _, a, _ = commands.build_argv(4, {'don_vi': DV, 'ocr_lai': ['HS1', 'AA 123']})
    assert a[a.index('--ocr-lai'):a.index('--ocr-lai') + 3] == ['--ocr-lai', 'HS1', 'AA 123']
    _, a, _ = commands.build_argv(4, {'don_vi': DV, 'ocr_lai': ['HS1'], 'ghi_de': True})
    assert '--ocr-lai' not in a
