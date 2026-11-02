"""Log Bước 4 gọn và nút tải log (người dùng báo 31/10/2026). Một lần chạy thật (366 hồ sơ, 16 tiến trình, chế độ kho) in ~400 dòng
cảnh báo tiếp nhận (mỗi cặp file hai lần), một dòng ✗ cho mỗi trang lỗi (cắt ngang chữ ~90 ký tự), không câu chung nào khi gần mọi trang
lỗi HTTP 503 — mà 503 đó là tài khoản phía sau combo 9router mất đăng nhập (thân lỗi "[401] … invalidated oauth token"), không phải quá
tải; nút "⬇ Tải .log" chụp file lúc vẽ trang nên tải về file trắng. Dữ liệu bịa, OCR / 9router / Google giả."""

import json
import sys
from pathlib import Path

import pytest

import config
from conftest import load_script
from ocr import extract, ingest, llm_ocr

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
from streamlit.delta_generator import DeltaGenerator  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import logview  # noqa: E402

# Thân lỗi 9router ghi được trên máy thật (tài khoản thay bằng tên giả)
INNER = json.dumps({'error': {'message': 'Encountered invalidated oauth token for user, failing request', 'type': 'invalid_request_error',
                              'code': 'token_invalidated'}}, indent=1)
BODY_401 = json.dumps({'error': {'message': f'[codex/gpt-gia] [401]: {INNER}', 'type': 'upstream_error'}})
LOI_503 = 'LLM không đọc được: combo-9router: loi_may_chu HTTP 503: busy | combo-9router: loi_may_chu HTTP 503: busy'
LOI_TK = ('LLM không đọc được: combo-9router: tai_khoan_9router HTTP 503: tài khoản codex/gpt-gia trong 9router mất đăng nhập '
          '(Encountered invalidated oauth token for user, failing request) — mở dashboard 9router đăng nhập lại tài khoản đó')
LOI_GIO = 'LLM không đọc được: combo-9router: mạng ReadTimeout | combo-9router: mạng ReadTimeout (đã thử lại với ảnh nhỏ)'


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


class _R:
    def __init__(self, code, text):
        self.status_code, self.text, self.headers = code, text, {'content-type': 'application/json'}

    def json(self):
        return json.loads(self.text)


# ================================================================ Việc 1: nút tải log
def test_noi_dung_tai_doc_luc_bam_utf8_bom_va_ten_txt(tmp_path):
    """Nội dung lấy LÚC GỌI (ghi thêm sau vẫn ra bản mới), UTF-8 có BOM (Notepad đọc đúng dấu), log trong bộ nhớ dài hơn file (bộ đệm ghi
    đĩa của bộ chạy) thì lấy bộ nhớ; file mất → một dòng báo, không ném lỗi; tên tải về đuôi .txt."""
    f = tmp_path / '20261031_090000_4_ocr_processor.log'
    f.write_text('[0] Sắp xếp\n', encoding='utf-8')
    assert logview.noi_dung_tai(f) == '\ufeff[0] Sắp xếp\n'.encode('utf-8')
    with open(f, 'a', encoding='utf-8') as g:
        g.write('   ✗ HS1: 2/2 trang chưa OCR — hết giờ chờ / lỗi mạng\n')
    b = logview.noi_dung_tai(f)
    assert b.startswith(b'\xef\xbb\xbf') and b.decode('utf-8-sig').endswith('chưa OCR — hết giờ chờ / lỗi mạng\n')
    assert logview.noi_dung_tai(f, '[0] Sắp xếp\n   ✗ HS1\n[1] Đối chiếu').decode('utf-8-sig') == '[0] Sắp xếp\n   ✗ HS1\n[1] Đối chiếu\n'
    assert logview.noi_dung_tai(f, '[0] Sắp xếp').decode('utf-8-sig').count('\n') == 2            # file đủ hơn: giữ file
    f.unlink()
    assert 'không đọc được file log' in logview.noi_dung_tai(f).decode('utf-8-sig')
    assert logview.ten_tai(f) == '20261031_090000_4_ocr_processor.txt' and logview.ten_tai('', 'doc_ban_do.txt') == 'doc_ban_do.txt'


def test_nut_tai_log_chay_buoc_la_ham_doc_luc_bam(dia_ban_tam, monkeypatch, tmp_path):
    """Khối Log và Lịch sử chạy: download_button nhận HÀM (vẽ trang không đọc file), on_click='ignore', tên .txt; gọi hàm ra đúng nội dung
    file hiện tại — ghi thêm vào log sau khi vẽ trang vẫn ra bản mới (trước 31/10/2026: bấm ▶ Chạy xong tải ngay ra file trắng)."""
    from core.runner import get_runner
    d = dia_ban_tam.HE_THONG_LOG_UI
    d.mkdir(parents=True, exist_ok=True)
    cu = d / '20261030_080000_4_ocr_processor.log'
    cu.write_text('✓ xong lần trước\n--- kết thúc, mã thoát 0 ---\n', encoding='utf-8')
    f = d / '20261031_090000_4_ocr_processor.log'
    f.write_text('', encoding='utf-8')                                     # vừa bấm ▶ Chạy: log còn rỗng
    r = get_runner()
    monkeypatch.setattr(r, 'is_running', lambda: False)
    monkeypatch.setattr(r, 'tail', lambda n=400: '')
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 1 — Gộp, lọc, phân loại', 'elapsed': '0 phút 3 giây',
                                              'argv': ['1_process_land_data.py', '--dot', 'p1'], 'returncode': None, 'log_file': str(f)})
    nut, goc = [], DeltaGenerator.download_button
    monkeypatch.setattr(DeltaGenerator, 'download_button',
                        lambda self, label, data, **kw: nut.append((label, data, kw)) or goc(self, label, data, **kw))
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    log = [(data, kw) for label, data, kw in nut if label == '⬇ Tải log (.txt)']
    ls = {kw['file_name']: data for label, data, kw in nut if label == '⬇ Tải'}
    assert log and all(callable(x) and kw['on_click'] == 'ignore' for x, kw in log), nut
    assert {kw['file_name'] for _, kw in log} == {'20261031_090000_4_ocr_processor.txt'}
    assert set(ls) == {'20261030_080000_4_ocr_processor.txt', '20261031_090000_4_ocr_processor.txt'} and all(map(callable, ls.values()))
    f.write_text('[0] Sắp xếp và liệt kê hồ sơ của đơn vị\n   Nguồn có 3 hồ sơ (6 PDF)\n', encoding='utf-8')   # ghi sau khi vẽ
    assert log[-1][0]().decode('utf-8-sig') == '[0] Sắp xếp và liệt kê hồ sơ của đơn vị\n   Nguồn có 3 hồ sơ (6 PDF)\n'
    assert ls['20261030_080000_4_ocr_processor.txt']().decode('utf-8-sig').startswith('✓ xong lần trước')
    monkeypatch.setattr(r, 'tail', lambda n=400: '[0] Sắp xếp và liệt kê hồ sơ của đơn vị\n   Nguồn có 3 hồ sơ (6 PDF)\n[1] Đối chiếu')
    assert log[-1][0]().decode('utf-8-sig').endswith('[1] Đối chiếu\n')       # file chậm hơn bộ nhớ (bộ đệm ghi đĩa): lấy bộ nhớ


# ================================================================ Việc 2a: gom cảnh báo sắp xếp / tiếp nhận
def test_gom_canh_bao_theo_loai_dem_mot_lan_moi_cap(b4):
    """Mỗi loại một dòng: số lượng + tối đa 5 ví dụ + (+N) + cách xử lý; cặp trùng nội dung (cảnh báo gắn vào CẢ HAI file) đếm một lần;
    'trùng nội dung khác mã' là ℹ (thường một người nhiều GCN); câu lạ gom theo đúng câu."""
    muc = [(f'HS{i} - GCN.pdf', 'thư mục hồ sơ đã có file cùng tên KHÁC nội dung, không ghi đè — kiểm tra tay') for i in range(8)]
    muc += [('A-GT.pdf', "Nội dung trùng (sha256) với ['B-GT.pdf']; khác mã hồ sơ, không loại"),
            ('B-GT.pdf', "Nội dung trùng (sha256) với ['A-GT.pdf']; khác mã hồ sơ, không loại"),
            ('C-GCN.pdf', 'Có 2 file cùng mã C loại GCN: [\'C-GCN.pdf\', \'C-GCN (2).pdf\']; giữ đủ, không ghi đè'),
            ('C-GCN (2).pdf', 'Có 2 file cùng mã C loại GCN: [\'C-GCN.pdf\', \'C-GCN (2).pdf\']; giữ đủ, không ghi đè'),
            ('C-GCN (2).pdf', 'Tên file có hậu tố ghi chú "(2)"; mã hồ sơ lấy là "C"'),
            ('D/x.jpg', 'Không phải PDF', 'bo_qua'),
            ('ghi chu.pdf', 'Sai cú pháp tên file (cần <Mã hồ sơ>-GCN.pdf hoặc <Mã hồ sơ>-GT.pdf)', 'bo_qua'),
            ('E-GCN.pdf', 'PDF có mật khẩu', 'loi')]
    dong = b4.gom_canh_bao(muc)
    assert dong[0] == ('   ⚠ 8 file trùng tên nhưng KHÁC nội dung với file đã có trong thư mục hồ sơ — không ghi đè, file nằm nguyên chỗ: '
                       'HS0 - GCN.pdf, HS1 - GCN.pdf, HS2 - GCN.pdf, HS3 - GCN.pdf, HS4 - GCN.pdf (+3) — kiểm tra tay: giữ bản đúng, '
                       'bản kia đổi tên (hậu tố ghi chú, ví dụ "_2") hoặc bỏ')
    assert '   ⚠ 1 file không phải PDF — bỏ qua: D/x.jpg — chỉ PDF (và ảnh JPG/PNG/TIF — tự ghép thành PDF) được OCR' in dong
    assert any(d.startswith('   ⚠ 1 hồ sơ có nhiều file cùng loại — giữ đủ, OCR cả: C (GCN) —') for d in dong), dong
    assert any(d.startswith('   ⚠ 1 file có hậu tố ghi chú sau tên loại') and d.count('C-GCN (2).pdf') == 1 for d in dong), dong
    assert ('   ℹ 1 nhóm file trùng nội dung ở các mã hồ sơ khác nhau — không loại (thường một người có nhiều GCN, bình thường): '
            'A-GT.pdf = B-GT.pdf') in dong
    assert '   ⚠ 1 file bỏ qua — Sai cú pháp tên file (cần <Mã hồ sơ>-GCN.pdf hoặc <Mã hồ sơ>-GT.pdf): ghi chu.pdf' in dong
    assert dong[-1] == '   ⚠ 1 file lỗi — PDF có mật khẩu: E-GCN.pdf' and len(dong) == 7
    for d in dong:                                                    # khung log: ⚠ là cảnh báo, ℹ là dòng thường (ẩn khi "Chỉ cảnh báo & lỗi")
        assert logview.classify(d) == ('' if d.strip().startswith('ℹ') else 'warn'), d
    assert b4.gom_canh_bao([]) == []


def test_tiep_nhan_that_khong_lap_cap_va_chi_tiet_o_tab(b4, tmp_path):
    """build_manifest thật: hai hồ sơ cùng một file GT (một người nhiều GCN) → một dòng ℹ cho cặp đó, không phải hai dòng ⚠."""
    d = tmp_path / 'ho_so'
    for ma in ('A 1', 'B 2'):
        (d / ma).mkdir(parents=True)
        (d / ma / f'{ma}-GT.pdf').write_bytes(b'%PDF-1.4 cung noi dung')
    dong = b4.gom_canh_bao(b4.muc_tiep_nhan(ingest.build_manifest(d)))
    assert [x for x in dong if 'trùng nội dung' in x] == [
        '   ℹ 1 nhóm file trùng nội dung ở các mã hồ sơ khác nhau — không loại (thường một người có nhiều GCN, bình thường): '
        'A 1-GT.pdf = B 2-GT.pdf'], dong


# ================================================================ Việc 2b: một dòng ✗ mỗi hồ sơ, nguyên nhân gọn
def test_nguyen_nhan_va_dong_loi_ho_so(b4):
    assert [llm_ocr.nguyen_nhan(x) for x in (LOI_503, LOI_TK, LOI_GIO, 'LLM không đọc được: x: het_han_muc HTTP 429: quota',
                                               'LLM không đọc được: x: khong_duoc_phep HTTP 401', 'LLM không đọc được: x: phan_hoi_rong')] \
        == ['may_chu', 'tai_khoan_9router', 'het_gio', 'het_han_muc', 'khoa_sai', 'khac']
    assert b4.dong_loi_ho_so('HS1', [LOI_503] * 6, 8) == '   ✗ HS1: 6/8 trang chưa OCR — 9router lỗi máy chủ HTTP 503'
    assert b4.dong_loi_ho_so('HS2', [LOI_TK], 2) == '   ✗ HS2: 1/2 trang chưa OCR — tài khoản codex/gpt-gia trong 9router mất đăng nhập'
    assert b4.dong_loi_ho_so('HS3', [LOI_503, LOI_503, LOI_GIO], 4) == ('   ✗ HS3: 3/4 trang chưa OCR — 9router lỗi máy chủ HTTP 503 2, '
                                                                        'hết giờ chờ / lỗi mạng 1')
    dai = 'LLM không đọc được: x: phan_hoi_la ' + 'chữ_dài_không_cắt ' * 20
    d = b4.dong_loi_ho_so('HS4', [dai], 1)
    assert d.endswith('…') and d.split('— lỗi khác: ')[1][:-1].split(' ')[-1] in ('chữ_dài_không_cắt', 'phan_hoi_la'), d   # không cắt giữa chữ
    m = logview.ERR_RE.match(b4.dong_loi_ho_so('CV 318011', [LOI_503], 3))
    assert m and m.group('ma') == 'CV 318011' and m.group('k') == '1' and m.group('n') == '3'


def test_process_ho_so_mot_dong_loi_thay_moi_trang(b4, tmp_path, monkeypatch, capsys):
    """process_ho_so thật (read_pdf giả): trang lỗi không in dòng ✗ riêng; một dòng ✗ cho cả hồ sơ + dòng số trang cần đọc cho khung log;
    thống kê trang như cũ, thêm 'nguyen_nhan' (cha lấy ra trước khi cộng)."""
    def read_pdf(pdf, out, lang=None, alt_lang=None, engine=None):
        ten = Path(pdf).name
        return [extract.PageRead(file=ten, page=1, engine='combo-9router:m', status='ok', text='giả'),
                extract.PageRead(file=ten, page=2, engine='none', status='loi', error=LOI_503)]
    monkeypatch.setattr(b4.extract, 'read_pdf', read_pdf)
    docs = {'GCN': [ingest.ManifestEntry(ten_file='HS1-GCN.pdf', duong_dan='HS1/HS1-GCN.pdf', so_trang=2)],
            'GT': [ingest.ManifestEntry(ten_file='HS1-GT.pdf', duong_dan='HS1/HS1-GT.pdf', so_trang=2)]}
    capsys.readouterr()
    rows, _, st = b4.process_ho_so('HS1', docs, tmp_path / 'ho_so', tmp_path, False, 'llm')
    out = capsys.readouterr().out.splitlines()
    assert out == ['   · HS1: 4 trang cần đọc (1 file GCN, 1 file GT)', '   ✗ HS1: 2/4 trang chưa OCR — 9router lỗi máy chủ HTTP 503'], out
    assert st['trang_chua_ocr'] == 2 and st['trang_ok'] == 2 and st['nguyen_nhan'] == {'may_chu': 2}
    assert all(r['_phan_loai'] == 'Chưa OCR xong' for r in rows)


def test_llm_page_loi_mot_dong_trang_trong_khoi(monkeypatch, tmp_path, capsys):
    """Trang LLM không đọc được: một dòng '· <file> trang n: … ✗ LLM không đọc được — <nguyên nhân>' (gom vào khối của hồ sơ, logview
    đếm 'z trang lỗi')."""
    from PIL import Image
    img = tmp_path / 'p1.png'
    Image.new('RGB', (20, 20), 'white').save(img)
    monkeypatch.setattr(config, 'LLM_AUTO_ROTATE', False, raising=False)
    pr, why = extract.llm_page(img, 'HS1-GCN.pdf', 3, transcribe=lambda p, **kw: (None, 'combo-9router: loi_may_chu HTTP 503: busy'))
    ln = capsys.readouterr().out.strip()
    assert pr is None and '✗ LLM không đọc được — 9router lỗi máy chủ HTTP 503' in ln and logview._ma_cua_dong(ln) == ('HS1', 'page_loi')


# ================================================================ Việc 2c, g: lỗi dồn dập
def test_canh_bao_don_dap_mot_lan_trong_cua_so_va_nhac_lai(b4):
    c = b4.CanhBaoDonDap(theo_don_vi=True)
    ra = [c.them(i, 0, {'may_chu': 9, 'het_gio': 1}) for i in range(1, 41)]
    in_ra = [(i, x) for i, x in enumerate(ra, 1) if x]
    assert [i for i, _ in in_ra] == [3], in_ra                         # cửa sổ 30 trang đủ ở hồ sơ thứ 3, in đúng một lần
    assert in_ra[0][1].startswith('   ✗ 9router đang lỗi / quá tải: 30/30 trang gần nhất') and 'giảm "Hồ sơ xử lý song song"' in in_ra[0][1]
    assert 'bấm ⏹ Dừng' in in_ra[0][1] and 'OCR lại' in in_ra[0][1] and not c.dung        # quá tải: chỉ cảnh báo
    assert logview.classify(in_ra[0][1]) == 'err' and not logview.ERR_RE.match(in_ra[0][1])
    assert [i for i in range(41, 120) if c.them(i, 0, {'may_chu': 10})] == [53, 103]       # nhắc lại sau 50 hồ sơ
    k = b4.CanhBaoDonDap()
    assert not any(k.them(i, 3, {'may_chu': 7}) for i in range(1, 20))                      # 70 % < 80 %: không báo
    assert not any(k.them(i, 6, {'het_han_muc': 4}) for i in range(20, 40))                 # hết hạn mức có câu riêng cuối bước


def test_ocr_cac_ho_so_tai_khoan_9router_ngung_nhan_ho_so_moi(b4, tmp_path, capsys, monkeypatch):
    """Lỗi dồn dập do tài khoản 9router mất đăng nhập: ngừng nhận hồ sơ mới; hồ sơ chưa làm thành dòng chờ "Chưa OCR xong" (DUNG_SOM,
    lần OCR mới sau làm); câu tổng kết nêu số trang theo nguyên nhân. Quá tải: chạy hết, chỉ cảnh báo."""
    goi = []

    def ocr(ma, docs, *a, **kw):
        goi.append(ma)
        return [], 0, {**{k: 0 for k in b4.TRANG_KEYS}, 'trang_loi': 10, 'trang_chua_ocr': 10, 'giay': 0.1, 'nguyen_nhan': {nn: 10}}
    monkeypatch.setattr(b4, 'process_ho_so', ocr)
    groups = {f'HS{i:02d}': {'GCN': [ingest.ManifestEntry(ten_file=f'HS{i:02d}-GCN.pdf', duong_dan='x')], 'GT': []} for i in range(10)}
    nn = 'tai_khoan_9router'
    capsys.readouterr()
    rows, stats, loi, *_ = b4.ocr_cac_ho_so(groups, tmp_path, tmp_path, False, 'llm', 1, theo_don_vi=True)
    out = capsys.readouterr().out
    assert goi == ['HS00', 'HS01', 'HS02'] and set(loi) == {f'HS{i:02d}' for i in range(3, 10)}
    assert all(v == b4.DUNG_SOM for v in loi.values()) and len(rows) == 7 and all(r['_id'].endswith('#0') for r in rows)
    assert out.count('✗ Tài khoản trong 9router mất đăng nhập') == 1 and '✗ Ngừng nhận hồ sơ mới: 7 hồ sơ chưa OCR' in out, out
    assert '30 trang chưa OCR được — tài khoản trong 9router mất đăng nhập 30' in out and 'đăng nhập lại tài khoản đó' in out, out
    assert stats['nguyen_nhan'] == {'tai_khoan_9router': 30} and 'đăng nhập lại' in rows[0]['_issues'][0]
    goi.clear()
    nn = 'may_chu'
    rows, stats, loi, *_ = b4.ocr_cac_ho_so(groups, tmp_path, tmp_path, False, 'llm', 1, theo_don_vi=True)
    out = capsys.readouterr().out
    assert len(goi) == 10 and not loi and out.count('✗ 9router đang lỗi / quá tải') == 1, out
    assert '100 trang chưa OCR được — 9router lỗi máy chủ (HTTP 5xx) 100' in out and 'giảm "Hồ sơ xử lý song song"' in out


# ================================================================ Việc 2f, g, h: lỗi tài khoản 9router
def test_classify_http_tai_khoan_9router_khong_thu_lai(tmp_path, monkeypatch):
    """HTTP 503 mà thân là lỗi xác thực của tài khoản phía sau combo → 'tai_khoan_9router' + câu dễ hiểu, KHÔNG ngủ thử lại; 503 khác giữ
    'loi_may_chu' kèm thông điệp gọn của 9router."""
    with pytest.raises(llm_ocr.ProviderError) as e:
        llm_ocr._classify_http('combo-9router', _R(503, BODY_401))
    assert e.value.kind == 'tai_khoan_9router' and str(e.value) == (
        'combo-9router: tai_khoan_9router HTTP 503: tài khoản codex/gpt-gia trong 9router mất đăng nhập (Encountered invalidated oauth '
        'token for user, failing request) — mở dashboard 9router đăng nhập lại tài khoản đó')
    with pytest.raises(llm_ocr.ProviderError) as e:                 # tài khoản bị gỡ khỏi 9router (máy thật 31/10/2026)
        llm_ocr._classify_http('combo-9router', _R(503, '{"error":{"message":"No active credentials for provider: codex"}}'))
    assert e.value.kind == 'tai_khoan_9router'
    with pytest.raises(llm_ocr.ProviderError) as e:
        llm_ocr._classify_http('combo-9router', _R(503, '{"error": {"message": "all upstream accounts busy, retry later"}}'))
    assert e.value.kind == 'loi_may_chu' and str(e.value) == 'combo-9router: loi_may_chu HTTP 503: all upstream accounts busy, retry later'
    p = {'name': 'combo-9router', 'kind': 'openai', 'base_url': 'http://127.0.0.1:20128/v1', 'key_env': ['NINE_ROUTER_API_KEY'], 'model': 'm'}
    monkeypatch.setattr(config, 'LLM_PROVIDERS', [p])
    monkeypatch.setenv('NINE_ROUTER_API_KEY', 'k')
    ngu, goi = [], []
    monkeypatch.setattr(llm_ocr.time, 'sleep', ngu.append)
    monkeypatch.setattr(llm_ocr.requests, 'post', lambda url, **kw: goi.append(url) or _R(503, BODY_401))
    from PIL import Image
    img = tmp_path / 'p.png'
    Image.new('RGB', (20, 20), 'white').save(img)
    text, why = llm_ocr.transcribe(img)
    assert text is None and ngu == [] and len(goi) == 1 and llm_ocr.nguyen_nhan(why) == 'tai_khoan_9router', (ngu, goi, why)


@pytest.mark.thu_model_that
def test_thu_model_mot_yeu_cau_chu_nho(monkeypatch):
    p = {'name': 'combo-9router', 'kind': 'openai', 'base_url': 'http://127.0.0.1:20128/v1', 'key_env': ['NINE_ROUTER_API_KEY'], 'model': 'm'}
    monkeypatch.setenv('NINE_ROUTER_API_KEY', 'k')
    gui = []

    def post(url, **kw):
        gui.append((url, kw))
        return dap
    monkeypatch.setattr(llm_ocr.requests, 'post', post)
    dap = _R(503, BODY_401)
    ok, loai, ly_do = llm_ocr.thu_model([p])
    assert (ok, loai) == (False, 'tai_khoan_9router') and 'codex/gpt-gia' in ly_do and loai in llm_ocr.LOI_DUNG_SOM
    url, kw = gui[-1]
    assert url.endswith('/chat/completions') and kw['json']['max_tokens'] <= 32 and 'image' not in json.dumps(kw['json'])
    dap = _R(200, '{"choices": [{"message": {"content": "OK"}}]}')
    assert llm_ocr.thu_model([p]) == (True, '', 'combo-9router')
    dap = _R(503, '{"error": {"message": "busy"}}')
    assert llm_ocr.thu_model([p])[:2] == (False, 'loi_may_chu')
    assert llm_ocr.thu_model([])[:2] == (False, 'khong_khoa')


def test_buoc4_yeu_cau_thu_loi_tai_khoan_dung_truoc_khi_tiep_nhan(b4, dia_ban_tam, monkeypatch, capsys):
    """Yêu cầu thử trước khi chạy bị từ chối vì tài khoản 9router mất đăng nhập → ✗ rõ nguyên nhân + cách xử lý, mã thoát ≠ 0, chưa tiếp
    nhận / OCR hồ sơ nào (phiên chưa có ho_so/, manifest). Quá tải lúc thử: chỉ ⚠, vẫn chạy."""
    from test_ocr_theo_don_vi import DV, PHIEN, P, _chay, _chuan_bi
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    ingest.luu_tai_len([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t'))], dia_ban_tam.thu_muc_nguon_ocr(DV))
    monkeypatch.setattr(b4.llm_ocr, 'thu_model', lambda providers=None, timeout=30: (
        False, 'tai_khoan_9router', 'combo-9router: tai_khoan_9router HTTP 503: tài khoản codex/gpt-gia trong 9router mất đăng nhập (x) '
                                    '— mở dashboard 9router đăng nhập lại tài khoản đó'))
    with pytest.raises(SystemExit) as e:
        _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.thu_muc_dot(PHIEN)
    assert str(e.value).startswith('✗ Model OCR chưa dùng được — yêu cầu thử (chỉ chữ, không gửi ảnh) bị từ chối: ') and 'codex/gpt-gia' in str(e.value)
    assert 'Đăng nhập lại tài khoản đó trong dashboard 9router' in str(e.value) and 'Chưa tiếp nhận / OCR hồ sơ nào' in str(e.value)
    assert goi == [] and not td['HO_SO'].exists() and not td['MANIFEST'].exists()
    monkeypatch.setattr(b4.llm_ocr, 'thu_model', lambda providers=None, timeout=30: (False, 'loi_may_chu', 'combo-9router: loi_may_chu HTTP 503'))
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert '⚠ Yêu cầu thử tới model OCR chưa được trả lời (combo-9router: loi_may_chu HTTP 503) — vẫn chạy' in out and goi == ['HS1'], out
