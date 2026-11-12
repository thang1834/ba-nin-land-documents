"""Bước 4 --loai ddk (05/11/2026): OCR đơn đăng ký đất đai chưa có GCN + CCCD trong dau_vao/bieu_mau_da_ky/<thôn>/<thư mục con>/ →
nhận trang theo nội dung, đặt mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>, tách "<Mã> - GCN.pdf" / "<Mã> - GT.pdf", đổi tên thư mục, phiên
ddk_<thôn>, bảng rà soát; mã tạm khi chưa rõ tờ/thửa; trùng tờ-thửa; chặn khi thiếu mã xã / trên kho. OCR giả (không gọi 9router)."""

import json
import sys

import pytest
from PIL import Image
from pypdf import PdfReader

import config
from conftest import load_script
from ocr import extract, review
from test_don_dkdd import DON_DAT_O, DON_NHIEU_THUA
from test_ocr_modules import CCCD_BACK, CCCD_FRONT, page_from_text

THON = 'An Đức'
PHIEN = 'ddk_an_duc'
MA = 'CHUACOGIAY_01234_23_67'


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


def _pdf(path, n, mau='white'):
    imgs = [Image.new('RGB', (200, 280), mau) for _ in range(n)]
    imgs[0].save(path, save_all=True, append_images=imgs[1:])
    return path


def _ocr_gia(b4, monkeypatch, van_ban):
    """read_pdf giả: dựng ảnh trang thật (render_pdf), chữ lấy từ van_ban[(tên file, trang)] (thiếu → trang trắng); không gọi LLM."""
    def read_pdf(pdf_path, image_dir, lang=None, alt_lang=None, engine=None, transcribe=None):
        out = []
        for p, img, w, h in extract.render_pdf(pdf_path, image_dir):
            text = van_ban.get((pdf_path.name, p), '')
            pr = page_from_text(text, file=pdf_path.name, page=p)
            pr.image, pr.width, pr.height, pr.engine = img, w, h, 'llm'
            out.append(pr)
        return out
    monkeypatch.setattr(b4.extract, 'read_pdf', read_pdf)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))


def _chay(b4, monkeypatch, capsys, *tham_so):
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dia-ban', 't/p', '--engine', 'llm', '--don-vi', THON, '--loai', 'ddk', *tham_so])
    capsys.readouterr()
    b4.main()
    return capsys.readouterr().out


def _bang(p):
    ws = openpyxl_load(p)[review.SHEET]
    hm = [c.value for c in ws[1]]
    return {r[0]: dict(zip(hm, r)) for r in ws.iter_rows(min_row=2, values_only=True) if r[0]}


def openpyxl_load(p):
    import openpyxl
    return openpyxl.load_workbook(p)


@pytest.fixture
def dia_ban_ddk(dia_ban_tam):
    config.luu_thon([THON])
    config.luu_ma_xa('01234')
    return dia_ban_tam


# ---------------------------------------------------------------- config
def test_phien_va_thu_muc_nguon_ddk(dia_ban_tam):
    assert config.phien_ddk_cua('An Đức') == 'ddk_an_duc' and config.thu_muc_nguon_ddk('An Đức') == config.INPUT_BIEU_MAU_DA_KY / 'An Đức'
    with pytest.raises(ValueError):
        config.phien_ddk_cua('CON')


# ---------------------------------------------------------------- luồng đủ
def test_ocr_ddk_tach_trang_dat_ma_doi_ten_va_bang_ra_soat(b4, dia_ban_ddk, monkeypatch, capsys):
    nguon = config.thu_muc_nguon_ddk(THON)
    hs = nguon / 'quét 01'
    hs.mkdir(parents=True)
    _pdf(hs / 'scan.pdf', 3)                                        # trang 1 đơn, trang 2–3 CCCD
    _ocr_gia(b4, monkeypatch, {('scan.pdf', 1): DON_DAT_O, ('scan.pdf', 2): CCCD_FRONT, ('scan.pdf', 3): CCCD_BACK})
    out = _chay(b4, monkeypatch, capsys)
    assert 'BƯỚC 4: OCR ĐƠN ĐĂNG KÝ ĐẤT ĐAI' in out and f'quét 01 → {MA}: 1 dòng thửa' in out and 'HOÀN THÀNH OCR ĐƠN ĐKĐĐ' in out, out
    # thư mục nguồn: đổi tên theo mã, PDF tách theo loại trang, file gốc vào _goc/
    d = nguon / MA
    assert d.is_dir() and not hs.exists()
    assert len(PdfReader(str(d / f'{MA} - GCN.pdf')).pages) == 1 and len(PdfReader(str(d / f'{MA} - GT.pdf')).pages) == 2
    assert (d / b4.THU_MUC_GOC_DDK / 'scan.pdf').is_file()
    # phiên ddk_<thôn>: ho_so/<Mã>/ có PDF, JSON, không có ảnh trang (07/11/2026); manifest / tong_ket ghi loại
    td = config.thu_muc_dot(PHIEN)
    hs_dir = td['HO_SO'] / MA
    assert (hs_dir / f'{MA} - GCN.pdf').is_file() and not list(hs_dir.glob('*.png'))
    js = json.loads(next(hs_dir.glob('*.json')).read_text(encoding='utf-8'))
    assert js['loai_ho_so'] == 'DDK' and js['ma_xa'] == '01234' and js['thu_muc_nguon'] == MA and js['don']['thua'][0]['so_to']['value'] == '23'
    assert js['don']['thua'][0]['so_to']['src']['file'] == f'{MA} - GCN.pdf' and js['people'][0]['so_dinh_danh'] == '012345678901'
    assert not (td['HO_SO'] / b4.THU_MUC_TAM_DDK / 'quét 01').exists()
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert mf['loai'] == 'DDK' and mf['don_vi'] == THON and {e['loai'] for e in mf['files']} == {'GCN', 'GT'}
    assert tk['loai'] == 'DDK' and tk['ma_xa'] == '01234' and tk['ho_so'] == 1 and tk['dong_sau_tach'] == 1 and tk['du_CDIJ'] == 1
    b = _bang(td['RA_SOAT'])
    r = b[f'{MA}#1']
    assert r['C · Số phát hành GCN'] == MA and r['AY · Phân loại thửa đất'] == 'Loại 5' and r['Mã hồ sơ'] == MA
    assert r['T · Số tờ ghi trên GCN'] == '23' and r['U · Số thửa ghi trên GCN'] == '67' and r['Z · Loại đất 1'] == 'ONT'
    assert r['H · Họ và tên'] == 'NGUYỄN VĂN GIẢ' and r['I · Số định danh / CCCD'] == '012345678901' and r['Phân loại C,D,I,J (OCR)'] == 'Đủ C, I, J, T, U'
    assert r['File GCN'] == f'{MA} - GCN.pdf' and r['File GT'] == f'{MA} - GT.pdf' and r['D · Ngày cấp GCN'] is None
    # chạy lại: hồ sơ đã OCR được bỏ qua, bảng không nhân dòng
    out = _chay(b4, monkeypatch, capsys)
    assert 'KHÔNG CÓ HỒ SƠ MỚI CẦN OCR' in out and f'1 hồ sơ đã OCR ở phiên {PHIEN}' in out, out
    assert len(_bang(td['RA_SOAT'])) == 1


def test_ocr_ddk_anh_nhieu_thua_ma_tam_va_trung(b4, dia_ban_ddk, monkeypatch, capsys):
    nguon = config.thu_muc_nguon_ddk(THON)
    # hồ sơ A: hai ảnh (đơn nhiều thửa, CCCD) → ghép PDF rồi tách; 2 thửa → 2 dòng, mã theo thửa đầu
    a = nguon / 'A'
    a.mkdir(parents=True)
    Image.new('RGB', (200, 280), 'white').save(a / 'IMG_1.jpg')
    Image.new('RGB', (200, 280), 'white').save(a / 'IMG_2.jpg')
    # hồ sơ B: không đọc được tờ/thửa → mã tạm DDK_CHUA_RO_B
    b = nguon / 'B'
    b.mkdir()
    _pdf(b / 'don.pdf', 1)
    _pdf(b / 'cccd.pdf', 1)
    # hồ sơ C: cùng tờ-thửa với A → mã " (2)"
    c = nguon / 'C'
    c.mkdir()
    _pdf(c / 'quet.pdf', 2)
    # file rời + thư mục rỗng: bỏ qua có báo
    (nguon / 'roi.pdf').write_bytes(b'x')
    (nguon / 'trong').mkdir()
    don_a = DON_NHIEU_THUA
    don_c = DON_DAT_O.replace('Thửa đất số: 67; Tờ bản đồ số: 23', 'Thửa đất số: 67; Tờ bản đồ số: 23')
    _ocr_gia(b4, monkeypatch, {('anh_ghep.pdf', 1): don_a, ('anh_ghep.pdf', 2): CCCD_FRONT,
                               ('don.pdf', 1): 'ĐƠN ĐĂNG KÝ ĐẤT ĐAI\na) Họ và tên (2): TRẦN B.\n', ('cccd.pdf', 1): CCCD_FRONT,
                               ('quet.pdf', 1): don_c, ('quet.pdf', 2): CCCD_FRONT})
    out = _chay(b4, monkeypatch, capsys)
    assert '1 file nằm rời' in out and '1 thư mục không có PDF' in out, out
    assert (nguon / MA).is_dir() and (nguon / MA / '_anh_da_ghep' / 'IMG_1.jpg').is_file() and (nguon / MA / '_goc' / 'anh_ghep.pdf').is_file()
    tb = nguon / 'DDK_CHUA_RO_B'                                   # mã tạm: thư mục đổi theo mã tạm để lần sau không OCR lại
    assert not (nguon / 'B').exists() and (tb / 'DDK_CHUA_RO_B - GCN.pdf').is_file() and (tb / 'DDK_CHUA_RO_B - GT.pdf').is_file()
    assert (nguon / f'{MA} (2)').is_dir() and (nguon / f'{MA} (2)' / f'{MA} (2) - GCN.pdf').is_file()
    assert '1 hồ sơ chưa đọc được tờ / thửa' in out and 'DDK_CHUA_RO_B' in out and '1 hồ sơ trùng tờ-thửa' in out, out
    td = config.thu_muc_dot(PHIEN)
    bang = _bang(td['RA_SOAT'])
    assert set(bang) == {f'{MA}#1', f'{MA}#2', 'DDK_CHUA_RO_B#1', f'{MA} (2)#1'}
    assert bang[f'{MA}#2']['C · Số phát hành GCN'] == 'CHUACOGIAY_01234_23_68' and bang[f'{MA}#2']['Z · Loại đất 1'] == 'BHK'
    r = bang['DDK_CHUA_RO_B#1']
    assert r['C · Số phát hành GCN'] is None and r['Phân loại C,D,I,J (OCR)'] == 'Thiếu C, T, U' and 'Chưa có mã CHUACOGIAY' in r['Vấn đề tự phát hiện']
    r2 = bang[f'{MA} (2)#1']
    assert r2['C · Số phát hành GCN'] == MA and 'Trùng tờ-thửa với hồ sơ' in r2['Vấn đề tự phát hiện']
    # chạy lại: cả ba đã OCR (kể cả mã tạm) → không làm gì
    out = _chay(b4, monkeypatch, capsys)
    assert 'KHÔNG CÓ HỒ SƠ MỚI' in out and '3 hồ sơ đã OCR' in out, out


def test_ocr_ddk_phan_tich_lai_doi_ma_tam_thanh_ma(b4, dia_ban_ddk, monkeypatch, capsys):
    """--phan-tich-lai trên phiên đơn (06/11/2026): hồ sơ mã tạm mà văn bản đã OCR nay đọc ra tờ/thửa (sửa quy tắc) → tách lại PDF theo mã
    mới, đổi tên thư mục nguồn, ho_so/<mã tạm>/ dời vào _cu_phan_tich_lai_<giờ>/, manifest thay mục, bảng rà soát mới; hồ sơ giữ mã chỉ
    ghi lại JSON; chạy OCR lại không làm gì (cả hai đã OCR)."""
    nguon = config.thu_muc_nguon_ddk(THON)
    a, b = nguon / 'A', nguon / 'B'
    a.mkdir(parents=True), b.mkdir()
    _pdf(a / 'q.pdf', 2), _pdf(b / 'q.pdf', 2)
    don_b = DON_DAT_O.replace('a) Thửa đất số: 67; Tờ bản đồ số: 23', 'a) Thửa đất số: ..... Tờ bản đồ số: .....')
    _ocr_gia(b4, monkeypatch, {('q.pdf', 1): DON_DAT_O, ('q.pdf', 2): CCCD_FRONT})
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda pdf_path, image_dir, **kw: [
        (lambda pr: (setattr(pr, 'image', img), setattr(pr, 'engine', 'llm'), pr)[-1])(page_from_text(
            (DON_DAT_O if pdf_path.parent.name == 'A' else don_b) if p == 1 else CCCD_FRONT, file=pdf_path.name, page=p))
        for p, img, w, h in extract.render_pdf(pdf_path, image_dir)])
    out = _chay(b4, monkeypatch, capsys)
    assert (nguon / MA).is_dir() and (nguon / 'DDK_CHUA_RO_B').is_dir() and '1 hồ sơ chưa đọc được tờ / thửa' in out, out
    td = config.thu_muc_dot(PHIEN)
    js = next((td['HO_SO'] / 'DDK_CHUA_RO_B').glob('*.json'))
    hs = json.loads(js.read_text(encoding='utf-8'))
    hs['documents'][0]['pages'][0]['text'] = DON_DAT_O.replace('Thửa đất số: 67; Tờ bản đồ số: 23', 'Thửa đất số: 68 Tờ bản đồ số: 23')
    js.write_text(json.dumps(hs, ensure_ascii=False), encoding='utf-8')         # như sửa quy tắc đọc: văn bản cũ nay ra tờ/thửa
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dia-ban', 't/p', '--dot', PHIEN, '--phan-tich-lai'])
    capsys.readouterr()
    b4.main()
    out = capsys.readouterr().out
    ma2 = 'CHUACOGIAY_01234_23_68'
    assert f'DDK_CHUA_RO_B → {ma2}' in out and '1 hồ sơ đổi mã' in out and 'bảng rà soát mới' in out, out
    assert (nguon / ma2 / f'{ma2} - GCN.pdf').is_file() and (nguon / ma2 / f'{ma2} - GT.pdf').is_file()
    assert (nguon / ma2 / '_goc' / 'q.pdf').is_file() and (nguon / ma2 / '_goc' / 'DDK_CHUA_RO_B - GCN.pdf').is_file()
    assert not (nguon / 'DDK_CHUA_RO_B').exists() and not (td['HO_SO'] / 'DDK_CHUA_RO_B').exists()
    cu = list(td['DOT'].glob('_cu_phan_tich_lai_*/ho_so/DDK_CHUA_RO_B'))
    assert len(cu) == 1 and (td['HO_SO'] / ma2 / f'{ma2}.json').is_file() and (td['HO_SO'] / MA / f'{MA}.json').is_file()
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    assert {e['ma_ho_so'] for e in mf['files']} == {MA, ma2} and mf['lan_chay'][-1]['phan_tich_lai'] and mf['lan_chay'][-1]['doi_ma'] == 1
    moi = sorted(td['DOT'].glob('ra_soat_moi_*.xlsx'))
    assert len(moi) == 1 and set(_bang(moi[0])) == {f'{MA}#1', f'{ma2}#1'} and set(_bang(td['RA_SOAT'])) == {f'{MA}#1', 'DDK_CHUA_RO_B#1'}
    assert _bang(moi[0])[f'{ma2}#1']['C · Số phát hành GCN'] == ma2
    out = _chay(b4, monkeypatch, capsys)
    assert 'KHÔNG CÓ HỒ SƠ MỚI' in out and '2 hồ sơ đã OCR' in out, out


def test_ocr_ddk_ho_so_loi_giu_ten_lan_sau_lam_lai(b4, dia_ban_ddk, monkeypatch, capsys):
    nguon = config.thu_muc_nguon_ddk(THON)
    (nguon / 'hong').mkdir(parents=True)
    (nguon / 'hong' / 'x.pdf').write_bytes(b'%PDF-1.4 hong')
    ok = nguon / 'ok'
    ok.mkdir()
    _pdf(ok / 'q.pdf', 2)
    _ocr_gia(b4, monkeypatch, {('q.pdf', 1): DON_DAT_O, ('q.pdf', 2): CCCD_FRONT})
    with pytest.raises(SystemExit) as e:
        _chay(b4, monkeypatch, capsys)
    assert '1 hồ sơ lỗi khi OCR (hong)' in str(e.value) and (nguon / 'hong' / 'x.pdf').is_file() and (nguon / MA).is_dir()
    assert len(_bang(config.thu_muc_dot(PHIEN)['RA_SOAT'])) == 1


# ---------------------------------------------------------------- chặn
def test_ocr_ddk_chan_thieu_ma_xa_khong_don_vi_va_tren_kho(b4, dia_ban_tam, monkeypatch, capsys):
    config.luu_thon([THON])
    (config.thu_muc_nguon_ddk(THON) / 'x').mkdir(parents=True)
    with pytest.raises(SystemExit) as e:
        _chay(b4, monkeypatch, capsys)
    assert 'chưa khai mã xã' in str(e.value) and config.cau_khai_dia_ban('ma_xa') in str(e.value)
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dia-ban', 't/p', '--loai', 'ddk'])
    with pytest.raises(SystemExit) as e:
        b4.main()
    assert e.value.code == 2 and '--loai ddk cần --don-vi' in capsys.readouterr().err
    config.luu_ma_xa('01234')
    import kho
    monkeypatch.setattr(kho, 'tren_kho', lambda: True)
    with pytest.raises(SystemExit) as e:
        _chay(b4, monkeypatch, capsys)
    assert 'chưa chạy trên kho Drive' in str(e.value)
