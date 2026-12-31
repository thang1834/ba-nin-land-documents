"""`banin buoc-4 --don-vi` (OCR theo đơn vị hồ sơ GCN bằng Rust, chỉ Windows) so với scripts/4_ocr_processor.py trên cây dữ liệu giả, máy
LLM giả ở 127.0.0.1 (không gọi 9router). Ảnh trang là ô màu trơn: màu chọn câu trả lời (chữ GCN / thẻ, chữ NFD, trang xoay, lỗi HTTP) —
RapidOCR không thấy chữ nên khung trùng hệt. Hai bản chạy lần lượt ở CÙNG đường dẫn rồi so mã thoát, cây file, manifest / tong_ket (bỏ
giờ), JSON hồ sơ, bảng rà soát, chữ in. Ca: lượt đầu có trang lỗi LLM (chưa OCR xong) rồi lượt nối hồ sơ mới vào bảng đã có, nhiều hồ sơ
song song, ngừng nhận hồ sơ khi tài khoản 9router mất đăng nhập (--workers 1: hồ sơ kế tiếp thành dòng chờ, không OCR), và nhường bản
Python trước khi ghi gì (PDF có form, --workers > 61). Kiểm chéo #756 (27/11/2026).

Cần nhị phân banin (cargo build --release -p banin trong rust/, hay BANIN_LENH_RUST_TEP) và gói pypdfium2 (pdfium của nó)."""

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

import lenh_rust
from ocr import llm_ocr
from test_banin_lenh import nhi_phan

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
from trung_tam import so_xlsx  # noqa: E402

DB = 'bac_ninh/thu_xa'
DON_VI = 'Thôn Thử'
PHIEN = 'ocr_thon_thu'

try:
    import pypdfium2_raw  # noqa: F401
    CO_PDFIUM = True
except ImportError:
    CO_PDFIUM = False

pytestmark = [
    pytest.mark.skipif(os.name != 'nt', reason='OCR bản Rust chỉ có trên Windows (máy thợ)'),
    pytest.mark.skipif(nhi_phan() is None, reason='chưa dựng nhị phân banin (cargo build --release -p banin trong rust/)'),
    pytest.mark.skipif(not CO_PDFIUM, reason='thiếu pypdfium2'),
]

# màu trang → (câu trả lời đọc trang, góc hỏi hướng) | ('loi', mã HTTP, thân)
DO, XANH, LA, DEN, XAM = (200, 40, 40), (40, 40, 200), (40, 170, 40), (15, 15, 15), (128, 128, 128)
GCN = ('GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT\nCV 123456\n'
       'I. Người sử dụng đất, chủ sở hữu nhà ở và tài sản khác gắn liền với đất\nÔng: NGUYỄN VĂN THỬ, sinh năm 1960, CCCD số 024060009999\n'
       'Địa chỉ thường trú: Thôn Thử, xã Thử\nII. Thửa đất\na) Thửa đất số: 12; b) Tờ bản đồ số: 3;\nc) Địa chỉ: Thôn Thử\n'
       'd) Diện tích: 250,5 m²\ne) Hình thức sử dụng: riêng\ng) Mục đích sử dụng: Đất ở tại nông thôn 200 m², Đất trồng cây lâu năm 50,5 m²\n'
       'h) Thời hạn sử dụng: Lâu dài\ni) Nguồn gốc sử dụng: Công nhận QSDĐ như giao đất có thu tiền sử dụng đất\n'
       'Ngày 12 tháng 5 năm 2015\nSố vào sổ cấp GCN: CH 01234')
VIET_TAY = 'Ngày 12 tháng 5 năm 2015\nSố vào sổ cấp GCN: CH 01234'
GT = ('CĂN CƯỚC CÔNG DÂN\nSố / No.: 024060009999\nHọ và tên / Full name: NGUYỄN VĂN THỬ\nNgày sinh / Date of birth: 01/02/1960\n'
      'Giới tính / Sex: Nam  Quốc tịch / Nationality: Việt Nam\nQuê quán / Place of origin: Xã Thử, Bắc Ninh\n'
      'Nơi thường trú / Place of residence: Thôn Thử, Xã Thử, Bắc Ninh')
TIM = (150, 40, 150)
# thẻ mẫu 2024: nhãn "Ngày, tháng, năm sinh" khớp mẫu dòng ngày ký — file GT vẫn không được đọc lại dòng viết tay (28/11/2026)
VANG = (200, 200, 40)
GT_2024 = GT.replace('Ngày sinh / Date of birth', 'Ngày, tháng, năm sinh / Date of birth')
TRA = {DO: (GCN, '0'), XANH: (GT, '0'), LA: (unicodedata.normalize('NFD', GCN), '90'), TIM: (GCN, '0'), VANG: (GT_2024, '0'),
       DEN: ('loi', 503, '{"error": {"message": "[cx/gpt-thu] invalidated oauth token"}}'),
       XAM: ('loi', 400, '{"error": {"message": "bad request"}}')}
# Số đếm lời gọi model (khóa 'llm' ở JSON hồ sơ / total_result.json / lan_chay, dòng "· Model OCR: …" — tests/test_llm_so_token.py): màu
# trang cũng chọn khối usage của câu trả lời — đỏ kiểu OpenAI có token nhớ đệm, lá kiểu Anthropic không có tổng, tím thêm tên mô
# hình thật ('model'), xanh KHÔNG có usage ("không rõ"); đen / xám là lời gọi hỏng. Hai bản phải ghi trùng (chỉ 'giay' bỏ so).
USAGE = {DO: {'usage': {'prompt_tokens': 1000, 'completion_tokens': 200, 'total_tokens': 1200, 'prompt_tokens_details': {'cached_tokens': 300}}},
         LA: {'usage': {'input_tokens': 700, 'output_tokens': 31, 'cache_read_input_tokens': 5}},
         TIM: {'usage': {'prompt_tokens': 900, 'completion_tokens': 100, 'total_tokens': 1000}, 'model': 'gpt-thu-that'}}


def mau(im):
    r, g, b = im.convert('RGB').resize((1, 1)).getpixel((0, 0))
    return min(TRA, key=lambda m: sum(abs(x - y) for x, y in zip(m, (r, g, b))))


def may_llm():
    """Máy LLM giả kiểu OpenAI: GET /models, yêu cầu thử chỉ chữ → 'OK', ảnh → theo màu (TRA)."""
    dem = {'n': 0, 'ds': []}          # ds: (màu trang, loại prompt) mọi yêu cầu ảnh tới được handler — chẩn đoán khi số đếm lệch
    khoa = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _tra(self, ma, obj):
            b = (obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)).encode('utf-8')
            self.send_response(ma)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self._tra(200, {'data': [{'id': 'bat-lin'}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode('utf-8'))
            content = body['messages'][0]['content']
            if isinstance(content, str):
                return self._tra(200, {'choices': [{'message': {'content': 'OK'}}]})
            prompt, url = content[0]['text'], content[1]['image_url']['url']
            m = mau(Image.open(io.BytesIO(base64.b64decode(url.split(',', 1)[1]))))
            loai = 'goc' if prompt == llm_ocr.CORNER_PROMPT else 'viet_tay' if prompt == llm_ocr.HANDWRITING_PROMPT else 'doc'
            with khoa:
                dem['n'] += 1
                dem['ds'].append((m, loai))
            t = TRA[m]
            if t[0] == 'loi':
                return self._tra(t[1], t[2])
            if prompt == llm_ocr.HANDWRITING_PROMPT:
                with khoa:
                    dem[('viet_tay', m)] = dem.get(('viet_tay', m), 0) + 1
            chu = t[1] if prompt == llm_ocr.CORNER_PROMPT else VIET_TAY if prompt == llm_ocr.HANDWRITING_PROMPT else t[0]
            return self._tra(200, {'choices': [{'message': {'content': chu}}], **USAGE.get(m, {})})

    class May(ThreadingHTTPServer):
        # Kiểm #705 (#1068): hàng đợi accept mặc định của socketserver là 5, mỗi file gửi tới 4 trang song song trên runner
        # nặng → kết nối bị reset, một bên net-retry thừa đúng 1 gọi/1 lỗi (cùng trang, cùng token). Hàng đợi sâu để máy
        # giả không tự gây lỗi mạng; assert so số đếm hai bên giữ nguyên chặt.
        daemon_threads = True
        request_queue_size = 128

    s = May(('127.0.0.1', 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, dem


@pytest.fixture(scope='module')
def llm():
    s, dem = may_llm()
    yield f'http://127.0.0.1:{s.server_address[1]}/v1', dem
    s.shutdown()


def pdf(p, *mau_trang):
    p.parent.mkdir(parents=True, exist_ok=True)
    trang = [Image.new('RGB', (300, 420), m) for m in mau_trang]
    b = io.BytesIO()
    trang[0].save(b, 'PDF', save_all=True, append_images=trang[1:], resolution=72)
    # giờ tạo của PIL đổi thành giờ cố định cùng độ dài: hai bản nhận đúng cùng byte
    p.write_bytes(re.sub(rb'\(D:\d{14}Z\)', b'(D:20260101000000Z)', b.getvalue()))


def ho_so(root, ma, gcn=(DO,), gt=(XANH,)):
    d = root / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI / ma
    if gcn:
        pdf(d / f'{ma}-GCN.pdf', *gcn)
    if gt:
        pdf(d / f'{ma}-GT.pdf', *gt)


def cay(root):
    xa = root / 'data' / DB
    (xa / 'dau_vao' / 'ho_so_quet' / DON_VI).mkdir(parents=True)
    (xa / 'dia_ban.json').write_text(json.dumps({'ma_xa': '99999'}), encoding='utf-8')
    (xa / 'thon.json').write_text(json.dumps({'thon': [DON_VI]}, ensure_ascii=False), encoding='utf-8')


def da_ocr_o_phien_khac(root, ma, khac=False):
    """Hồ sơ đã OCR ở phiên khác của địa bàn (config.ocr_done_dossier chỉ xét tên / cỡ file): PDF nguồn chép giữ giờ sửa (cùng bản) hay
    PDF khác cỡ (nguồn có PDF khác bản đã OCR)."""
    d = root / 'data' / DB / 'dot' / 'ocr_khac' / 'ho_so' / ma
    d.mkdir(parents=True)
    (d / f'{ma.replace(" ", "_")}.json').write_text(json.dumps({'ma_ho_so': ma, 'rows': []}), encoding='utf-8')
    nguon = root / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI / ma
    for f in nguon.iterdir():
        if khac:
            pdf(d / f.name, DO, DO)
        else:
            shutil.copy2(f, d / f.name)


def moi_truong(root, goc_llm, vá):
    bo = ('GTDD_', 'BANIN_LENH_RUST', 'PYTHON', 'NINE_ROUTER', 'BANIN_LLM', 'BANIN_OCR_RUST', 'BANIN_BUOC4', 'BANIN_LOI_RUST')
    env = {k: v for k, v in os.environ.items() if not k.startswith(bo)}
    env.update({'GTDD_DATA_ROOT': str(root), 'GTDD_DIA_BAN': DB, 'PYTHONIOENCODING': 'utf-8', 'NINE_ROUTER_API_KEY': 'thu',
                'KHO_BACKEND': 'local', 'OMP_NUM_THREADS': '2', 'BANIN_LLM_GOC_THU': goc_llm, 'BANIN_PYTHON': sys.executable})
    return env


def va_llm(tmp, goc_llm):
    """Bản Python gọi máy giả: sitecustomize sửa config.LLM_PROVIDERS (cả tiến trình con của --workers)."""
    d = tmp / 'va_llm'
    d.mkdir(exist_ok=True)
    (d / 'sitecustomize.py').write_text(f'import sys\nsys.path.insert(0, {str(GOC / "scripts")!r})\nimport config\n'
                                        f'config.LLM_PROVIDERS[0]["base_url"] = {goc_llm!r}\n', encoding='utf-8')
    return d


GIO = re.compile(r'\d+(?:[.,]\d+)?\s*(?:s|giây|phút)\b|\d{2}:\d{2}:\d{2}|\d{2}:\d{2} \d{2}/\d{2}/\d{4}|\d{2}/\d{2}/\d{4} \d{2}:\d{2}|\d{8}_\d{6}(?:_\d+)?')


def chay(lam, argv, env, vá, ben):
    if ben == 'py':
        lenh = [sys.executable, '-X', 'utf8', str(GOC / 'scripts' / '4_ocr_processor.py'), *argv]
        env = dict(env, PYTHONPATH=str(vá))
    else:
        lenh = [nhi_phan(), 'buoc-4', *argv]
    r = subprocess.run(lenh, env=env, cwd=GOC, capture_output=True, timeout=600)
    ra = r.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
    loi = r.stderr.decode('utf-8', 'replace').replace('\r\n', '\n')
    return r.returncode, ra, loi


def lam_hai_ben(tmp, dung, argv, env, vá, sau=None):
    """dung(gốc) dựng cây; chạy bản Python ở tmp/lam rồi đổi thành tmp/py, bản Rust ở cùng đường dẫn rồi đổi thành tmp/rs. sau(gốc):
    sửa cây trước lượt thứ hai (None: một lượt). → {bên: [(mã, chữ in, stderr) mỗi lượt]}."""
    kq = {}
    lam, mau_cay = tmp / 'lam', tmp / 'mau'
    dung(mau_cay)                     # dựng một lần rồi chép giữ giờ sửa: PDF của PIL mang giờ tạo
    for ben in ('py', 'rs'):
        shutil.copytree(mau_cay, lam)
        kq[ben] = [chay(lam, argv, env, vá, ben)]
        if sau:
            sau(lam)
            kq[ben].append(chay(lam, argv, env, vá, ben))
        lam.rename(tmp / ben)
    return kq


def bo_gio(j):
    if isinstance(j, dict):
        # 'image': hai bản cùng ghi đường dẫn ảnh trang ở thư mục tạm ngẫu nhiên (certificate.trang[]) — chỉ so tên;
        # 'giay': thời gian chờ model trong khối 'llm' (số đếm lời gọi model — mọi khóa khác của khối đó so chặt)
        return {k: '<giờ>' if k in ('thoi_gian', 'cap_nhat', 'ocr_bat_dau', 'ocr_ket_thuc', 'ocr_tong_giay', 'giay')
                else Path(v).name if k == 'image' and isinstance(v, str) else bo_gio(v) for k, v in j.items()}
    return [bo_gio(x) for x in j] if isinstance(j, list) else j


def chi_khac_gio(fa, fb, lech):
    """Chỗ lệch 'Sheet!Ô: giá trị' mà hai ô chỉ khác giờ chạy (ghi chú 'Đã OCR lại lúc HH:MM dd/mm/yyyy' của dòng chờ đặt Loại bỏ)."""
    m = re.fullmatch(r'(.+)!([A-Z]+\d+): giá trị', lech)
    if not m:
        return False
    va, vb = (openpyxl.load_workbook(f)[m[1]][m[2]].value for f in (fa, fb))
    return isinstance(va, str) and isinstance(vb, str) and GIO.sub('<giờ>', va) == GIO.sub('<giờ>', vb)


def so_cay(a, b):
    """Chỗ lệch giữa hai cây kết quả (tên file có giờ đổi thành <giờ>)."""
    def ds(g):
        return {GIO.sub('<giờ>', p.relative_to(g).as_posix()): p for p in g.rglob('*') if p.is_file()}
    da, db = ds(a), ds(b)
    lech = [f'cây: chỉ bản Python có {sorted(da.keys() - db.keys())}, chỉ bản Rust có {sorted(db.keys() - da.keys())}'] \
        if da.keys() != db.keys() else []
    for k in sorted(da.keys() & db.keys()):
        fa, fb = da[k], db[k]
        if k.endswith('.json'):
            ja, jb = (bo_gio(json.loads(f.read_text(encoding='utf-8'))) for f in (fa, fb))
            if ja != jb:
                lech.append(f'{k}: JSON khác')
            elif json.dumps(ja, ensure_ascii=False) != json.dumps(jb, ensure_ascii=False):
                lech.append(f'{k}: thứ tự khóa khác')
        elif k.endswith('.xlsx'):
            lech += [f'{k}: {x}' for x in so_xlsx.number_of(fa, fb) if not chi_khac_gio(fa, fb, x)]
        elif k.endswith('.txt'):
            if GIO.sub('<giờ>', fa.read_text(encoding='utf-8-sig')) != GIO.sub('<giờ>', fb.read_text(encoding='utf-8-sig')):
                lech.append(f'{k}: chữ khác')
        elif fa.read_bytes() != fb.read_bytes():
            lech.append(f'{k}: byte khác')
    return lech


TRANG = re.compile(r'^   · .+ trang \d+: ')         # dòng từng trang: các trang của một file gửi LLM cùng lúc, thứ tự tùy lượt


def dong(ra, xep=False):
    d = [GIO.sub('<t>', x) for x in ra.splitlines() if 'Đang tính nốt tọa độ ô' not in x and 'Tọa độ ô:' not in x]
    d = [re.sub(r'\[\d+/', '[<i>/', x) for x in d] if xep else d
    if xep:
        return sorted(d)
    return [x for x in d if not TRANG.match(x)] + sorted(x for x in d if TRANG.match(x))


def so_hai_ben(tmp, kq, xep=False):
    lech = so_cay(tmp / 'py', tmp / 'rs')
    for n, ((ma_a, ra_a, loi_a), (ma_b, ra_b, loi_b)) in enumerate(zip(kq['py'], kq['rs']), 1):
        assert ma_b != lenh_rust.CODE_YIELD, f'lượt {n}: bản Rust nhường'
        if ma_a != ma_b:
            lech.append(f'lượt {n}: mã thoát {ma_a} ≠ {ma_b}')
        if dong(ra_a, xep) != dong(ra_b, xep):
            lech.append(f'lượt {n}: chữ in khác: {sorted(set(dong(ra_a, xep)) ^ set(dong(ra_b, xep)))[:6]}')
        if GIO.sub('<t>', loi_a.strip().splitlines()[-1] if loi_a.strip() else '') != GIO.sub('<t>', loi_b.strip()):
            lech.append(f'lượt {n}: stderr khác')
    return lech


ARGV = ['--don-vi', DON_VI, '--dia-ban', DB]


def test_lan_dau_roi_noi_them(tmp_path, llm):
    """Lượt đầu: hồ sơ đủ GCN + GT, chỉ GCN, chữ NFD + trang xoay 90°, một trang lỗi HTTP 400 (chưa OCR xong) và một trang tài khoản
    9router mất đăng nhập (dưới ngưỡng dồn dập); lượt sau thêm hai hồ sơ vào nguồn → nối vào bảng rà soát đang có, gộp manifest /
    tong_ket. Cùng cây file, cùng chữ in, cùng mã thoát."""
    goc, dem = llm
    vá = va_llm(tmp_path, goc)

    def dung(r):
        cay(r)
        ho_so(r, 'AA 00100001')
        ho_so(r, 'AA 00100002', gcn=(DO, LA), gt=None)
        ho_so(r, 'AA 00100003', gcn=(DO, XAM), gt=(XANH, DEN))
        ho_so(r, 'AD 00400001')
        da_ocr_o_phien_khac(r, 'AD 00400001', khac=True)
        ho_so(r, 'AD 00400002', gt=None)
        da_ocr_o_phien_khac(r, 'AD 00400002')
        (r / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI / 'ghi chu.txt').write_text('x', encoding='utf-8')

    def sau(r):                       # hồ sơ chưa OCR xong rời nguồn (còn thì bản Rust nhường: OCR lại chưa có bản Rust)
        shutil.rmtree(r / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI / 'AA 00100003')
        ho_so(r, 'AA 00100004', gcn=(LA,), gt=(XANH, XANH))
        ho_so(r, 'AB 00200001')
    kq = lam_hai_ben(tmp_path, dung, [*ARGV, '--workers', '1'], moi_truong(tmp_path / 'lam', goc, vá), vá, sau)   # workers 1: số lời gọi/thử lại OCR xác định (song song ở test_song_song)
    assert dem['n'] > 0
    assert kq['py'][0][0] == 0 and kq['py'][1][0] == 0
    assert list((tmp_path / 'py' / 'data' / DB / 'dot' / PHIEN).glob('*.xlsx'))
    assert so_hai_ben(tmp_path, kq) == []


def test_song_song(tmp_path, llm):
    """--workers 3 với 5 hồ sơ: hồ sơ xong trước in trước — so chữ in không theo thứ tự, file ra trùng hệt."""
    goc, _ = llm
    vá = va_llm(tmp_path, goc)

    def dung(r):
        cay(r)
        for i in range(1, 6):
            ho_so(r, f'AC 0030000{i}', gcn=(DO,) * (i % 3 + 1), gt=(XANH,) if i % 2 else None)
    kq = lam_hai_ben(tmp_path, dung, [*ARGV, '--workers', '3'], moi_truong(tmp_path / 'lam', goc, vá), vá)
    assert kq['py'][0][0] == 0
    assert so_hai_ben(tmp_path, kq, xep=True) == []


def test_gt_khong_doc_lai_viet_tay(tmp_path, llm):
    """Lượt đọc lại dòng viết tay chỉ cho file GCN (28/11/2026): thẻ mẫu 2024 có nhãn "Ngày, tháng, năm sinh" (khớp mẫu dòng ngày ký)
    mà cả hai bản không gửi lại trang GT với câu lệnh viết tay; trang GCN vẫn được đọc lại. Cùng cây file, cùng số đếm lời gọi."""
    goc, dem = llm
    vá = va_llm(tmp_path, goc)

    def dung(r):
        cay(r)
        ho_so(r, 'AE 00500001', gcn=(DO,), gt=(VANG, VANG))
    gt0, gcn0 = dem.get(('viet_tay', VANG), 0), dem.get(('viet_tay', DO), 0)
    kq = lam_hai_ben(tmp_path, dung, [*ARGV, '--workers', '1'], moi_truong(tmp_path / 'lam', goc, vá), vá)
    assert kq['py'][0][0] == 0
    assert dem.get(('viet_tay', VANG), 0) == gt0 and dem.get(('viet_tay', DO), 0) == gcn0 + 2      # mỗi bản một lượt cho trang GCN
    assert so_hai_ben(tmp_path, kq) == []


def test_so_token_model_ocr(tmp_path, llm):
    """Số đếm lời gọi model (28/11/2026): hai bản ghi trùng khóa 'llm' ở JSON hồ sơ, tong_ket.json (lượt hai cộng dồn với lượt đầu),
    từng mục lan_chay và cùng dòng "· Model OCR: …". Câu trả lời có usage kèm tên mô hình thật (trang tím), usage kiểu khác (lá, đỏ),
    KHÔNG có usage (xanh: "không rõ"), lời gọi hỏng (xám). --workers 1 và mỗi file một trang để thứ tự mô hình trong 'theo_model' cố
    định. Ngoài so hai bản còn khẳng định số của bản Python — không phải so rỗng với rỗng."""
    goc, _ = llm
    vá = va_llm(tmp_path, goc)

    def dung(r):
        cay(r)
        ho_so(r, 'AE 00500001', gcn=(TIM,), gt=(XANH,))
        ho_so(r, 'AE 00500002', gcn=(LA,), gt=None)
        ho_so(r, 'AE 00500009', gcn=(DO, XAM), gt=None)

    def sau(r):                       # hồ sơ chưa OCR xong rời nguồn (còn thì bản Rust nhường), thêm một hồ sơ mới
        shutil.rmtree(r / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI / 'AE 00500009')
        ho_so(r, 'AE 00500003', gcn=(DO,), gt=(XANH,))
    kq = lam_hai_ben(tmp_path, dung, [*ARGV, '--workers', '1'], moi_truong(tmp_path / 'lam', goc, vá), vá, sau)
    assert kq['py'][0][0] == 0 and kq['py'][1][0] == 0
    assert so_hai_ben(tmp_path, kq) == []
    for ben in ('py', 'rs'):
        dot = tmp_path / ben / 'data' / DB / 'dot' / PHIEN
        tk = json.loads((dot / 'tong_ket.json').read_text(encoding='utf-8'))
        mf = json.loads((dot / 'manifest.json').read_text(encoding='utf-8'))
        hs = json.loads((dot / 'ho_so' / 'AE 00500001' / 'AE_00500001.json').read_text(encoding='utf-8'))

        def so(d):
            return {k: v for k, v in d.items() if k not in ('giay', 'theo_model')}
        lan1 = {'goi': 13, 'loi': 2, 'khong_ro': 2, 'anh': 13, 'token_vao': 7800, 'token_ra': 993, 'token_tong': 8793, 'token_nho_dem': 915}
        lan2 = {'goi': 5, 'loi': 0, 'khong_ro': 2, 'anh': 5, 'token_vao': 3000, 'token_ra': 600, 'token_tong': 3600, 'token_nho_dem': 900}
        assert [so(x['llm']) for x in tk['lan_chay']] == [lan1, lan2] == [so(x['llm']) for x in mf['lan_chay']], (ben, tk['lan_chay'])
        assert so(tk['llm']) == {k: lan1[k] + lan2[k] for k in lan1} and list(tk)[list(tk).index('dong_co_van_de') + 1] == 'llm', (ben, tk)
        assert list(hs)[-1] == 'llm' and list(hs['llm']['theo_model']) == ['gpt-thu-that', 'bat-lin'], (ben, hs['llm'])
        assert so(hs['llm']) == {'goi': 5, 'loi': 0, 'khong_ro': 2, 'anh': 5, 'token_vao': 2700, 'token_ra': 300, 'token_tong': 3000, 'token_nho_dem': 0}
        assert so(hs['llm']['theo_model']['bat-lin']) == {'goi': 2, 'loi': 0, 'khong_ro': 2, 'anh': 2, 'token_vao': 0, 'token_ra': 0,
                                                           'token_tong': 0, 'token_nho_dem': 0}
        assert isinstance(tk['llm']['giay'], float) and list(tk['llm'])[-2:] == ['giay', 'theo_model']
        assert ('   · Model OCR: 13 lời gọi (2 lỗi) cho 4 trang LLM đọc được; token vào 7.800 (nhớ đệm 915), ra 993, tổng 8.793 — trung bình '
                '2.931 token/hồ sơ; 2 câu trả lời không kèm số token (usage) — tổng trên là mức tối thiểu') in kq[ben][0][1].splitlines(), kq[ben][0][1]
        assert ('   · Model OCR: 5 lời gọi cho 2 trang LLM đọc được; token vào 3.000 (nhớ đệm 900), ra 600, tổng 3.600 — trung bình 3.600 '
                'token/hồ sơ; 2 câu trả lời không kèm số token (usage) — tổng trên là mức tối thiểu') in kq[ben][1][1].splitlines(), kq[ben][1][1]


def test_ngung_som_khi_tai_khoan_mat_dang_nhap(tmp_path, llm):
    """Hồ sơ đầu 30 trang đều bị 9router từ chối xác thực → cảnh báo dồn dập, ngừng nhận hồ sơ mới: với --workers 1 bản Python không OCR
    hồ sơ nào sau đó (dòng chờ USE_EARLY, mã thoát 1). Trước kiểm chéo, luồng OCR bản Rust đã nhận hồ sơ kế tiếp trước khi luồng chính kịp
    cộng cảnh báo — hồ sơ đó được OCR (gửi thêm yêu cầu, có JSON) thay vì thành dòng chờ."""
    goc, _ = llm
    vá = va_llm(tmp_path, goc)

    def dung(r):
        cay(r)
        ho_so(r, 'AA 00100001', gcn=(DEN,) * 30, gt=None)
        ho_so(r, 'AA 00100002')
        ho_so(r, 'AA 00100003')
    def sau(r):                       # lần sau: hồ sơ chưa OCR xong rời nguồn, hai hồ sơ dòng chờ được OCR → dòng chờ '#0' đặt Loại bỏ
        shutil.rmtree(r / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI / 'AA 00100001')
        assert not (r / 'data' / DB / 'dot' / PHIEN / 'ho_so' / 'AA 00100002' / 'AA_00100002.json').exists()
    kq = lam_hai_ben(tmp_path, dung, [*ARGV, '--workers', '1'], moi_truong(tmp_path / 'lam', goc, vá), vá, sau)   # workers 1: số lời gọi/thử lại OCR xác định (song song ở test_song_song)
    assert kq['py'][0][0] == 1 and 'Ngừng nhận hồ sơ mới: 2 hồ sơ' in kq['py'][0][1] and kq['py'][1][0] == 0
    assert so_hai_ben(tmp_path, kq) == []


def test_khong_co_ho_so_moi(tmp_path, llm):
    """Mọi hồ sơ của nguồn đã OCR ở phiên khác (một bản giống, một bản PDF khác) + file tên sai, ZIP: phiên chưa có → 'KHÔNG CÓ HỒ SƠ
    MỚI', in đủ cảnh báo [0] (không tạo thư mục phiên), không kiểm 9router."""
    goc, _ = llm
    vá = va_llm(tmp_path, goc)

    def dung(r):
        cay(r)
        ho_so(r, 'AD 00400001')
        da_ocr_o_phien_khac(r, 'AD 00400001', khac=True)
        ho_so(r, 'AD 00400002', gt=None)
        da_ocr_o_phien_khac(r, 'AD 00400002')
        n = r / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI
        (n / 'ghi chu.txt').write_text('x', encoding='utf-8')
        (n / 'lo.zip').write_bytes(b'PK')
    kq = lam_hai_ben(tmp_path, dung, ARGV, moi_truong(tmp_path / 'lam', goc, vá), vá)
    assert kq['py'][0][0] == 0 and 'KHÔNG CÓ HỒ SƠ MỚI' in kq['py'][0][1]
    assert not (tmp_path / 'rs' / 'data' / DB / 'dot' / PHIEN).exists()
    assert so_hai_ben(tmp_path, kq) == []


def pdf_co_form(p):
    """PDF một trang đỏ có AcroForm một ô chữ (như PDF ký số / có trường điền)."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject, TextStringObject
    pdf(p, DO)
    w = PdfWriter(clone_from=PdfReader(p))
    o = DictionaryObject({NameObject('/Type'): NameObject('/Annot'), NameObject('/Subtype'): NameObject('/Widget'),
                          NameObject('/FT'): NameObject('/Tx'), NameObject('/T'): TextStringObject('o1'),
                          NameObject('/Rect'): ArrayObject([FloatObject(10), FloatObject(10), FloatObject(100), FloatObject(30)]),
                          NameObject('/F'): NumberObject(4)})
    ref = w._add_object(o)
    w.pages[0][NameObject('/Annots')] = ArrayObject([ref])
    w._root_object[NameObject('/AcroForm')] = DictionaryObject({NameObject('/Fields'): ArrayObject([ref])})
    with open(p, 'wb') as f:
        w.write(f)


@pytest.mark.parametrize('ca', ['form', 'workers'])
def test_nhuong_truoc_khi_ghi(tmp_path, llm, ca):
    """PDF có form (pdfium-render luôn khởi tạo form, pypdfium2 thì không — bản Python OCR bình thường) và --workers > 61 (bản Python
    báo ValueError của ProcessPoolExecutor sau khi tiếp nhận): bản Rust nhường mã 75, không ghi gì của phiên, không gửi yêu cầu nào."""
    goc, dem = llm
    vá = va_llm(tmp_path, goc)
    cay(tmp_path)
    ho_so(tmp_path, 'AA 00100001')
    if ca == 'form':
        pdf_co_form(tmp_path / 'data' / DB / 'dau_vao' / 'ho_so_quet' / DON_VI / 'AA 00100002' / 'AA 00100002-GCN.pdf')
    truoc = sorted(tmp_path.rglob('*'))
    n0 = dem['n']
    ma, ra, loi = chay(tmp_path, [*ARGV, *(['--workers', '62'] if ca == 'workers' else [])], moi_truong(tmp_path, goc, vá), vá, 'rs')
    assert (ma, ra, loi) == (lenh_rust.CODE_YIELD, '', '')
    assert sorted(tmp_path.rglob('*')) == truoc and dem['n'] == n0
    ma, ra, loi = chay(tmp_path, [*ARGV, *(['--workers', '62'] if ca == 'workers' else [])], moi_truong(tmp_path, goc, vá), vá, 'py')
    if ca == 'form':                  # bản Python đọc được PDF đó
        assert ma == 0 and '2 hồ sơ mới' in ra
    else:
        assert ma == 1 and 'max_workers must be <= 61' in loi


def test_nhuong_id_chu_so_ngoai_ascii(tmp_path, llm):
    """Bảng rà soát có ID '<Mã>#٣' (chữ số Ả Rập — str.isdigit / int() của bản Python đọc được, bản Rust thì không): lượt OCR hồ sơ mới
    nhường trước khi ghi gì."""
    goc, dem = llm
    vá = va_llm(tmp_path, goc)
    cay(tmp_path)
    ho_so(tmp_path, 'AA 00100001')
    env = moi_truong(tmp_path, goc, vá)
    assert chay(tmp_path, ARGV, env, vá, 'rs')[0] == 0
    bang = next((tmp_path / 'data' / DB / 'dot' / PHIEN).glob('*.xlsx'))
    wb = openpyxl.load_workbook(bang)
    ws = wb['Rà soát']
    ws.cell(ws.max_row + 1, 1, 'AA 00100002#٣')
    wb.save(bang)
    ho_so(tmp_path, 'AA 00100002')
    truoc = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob('*') if p.is_file())
    n0 = dem['n']
    assert chay(tmp_path, ARGV, env, vá, 'rs') == (lenh_rust.CODE_YIELD, '', '')
    assert sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob('*') if p.is_file()) == truoc and dem['n'] == n0
