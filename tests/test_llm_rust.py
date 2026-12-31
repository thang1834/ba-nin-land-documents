"""OCR bằng LLM bản Rust (rust/crates/llm_ocr) qua module `banin_loi`, công tắc BANIN_LLM_RUST (scripts/llm_rust.py): tắt thì nguyên bản
Python; 1 thì bản Rust, nhường bản Python khi không chắc.

So hai bản trên phần quyết định bằng trả lời GHI SẴN: một máy chủ HTTP giả ở 127.0.0.1 (cổng ngẫu nhiên) phát lần lượt các phản hồi của
kịch bản; cùng kịch bản chạy bản Python (requests) rồi bản Rust (reqwest) — so kết quả, danh sách lý do (`log`), yêu cầu máy chủ nhận
(đường dẫn, Authorization, thân JSON), số giây ngủ thử lại, ảnh nào được gửi. Không gọi dịch vụ thật; khóa là chuỗi giả.

Phần cần module bỏ qua khi máy chưa dựng (`cargo build --release -p banin_loi_py` trong rust/)."""

import json
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]

import llm_rust as LR  # noqa: E402
import loi_rust  # noqa: E402
from ocr import llm_ocr as LO  # noqa: E402

# bản gốc (conftest thay llm_ocr.test_model bằng bản giả "đạt" ở mỗi test)
TR, THU, KIEM = LO._send_image, LO.test_model, LO.check_connection        # _gui_anh: phần gửi sau cổng loại ảnh (BM-10) — thứ chon() bọc
KHOA = 'khoa-gia-khong-that'


# ---------------------------------------------------------------- công tắc, với module giả
class KhongChac(Exception):
    pass


class Gia:
    """Module banin_loi giả: llm_* trả `tra` hoặc ném `nem`, ghi tham số."""
    KhongChac = KhongChac

    def __init__(self, tra=None, nem=None):
        self.tra, self.nem, self.goi = tra, nem, []

    def __getattr__(self, ten):
        if not ten.startswith('llm_'):
            raise AttributeError(ten)

        def f(*a):
            self.goi.append((ten, a))
            if self.nem:
                raise self.nem
            return self.tra
        return f


def nha(port=9, ten='thu', kind='openai', goc=None):
    return {'name': ten, 'kind': kind, 'base_url': goc or f'http://127.0.0.1:{port}/v1', 'key_env': ['BANIN_KHOA_GIA'], 'model': 'mo-hinh'}


@pytest.fixture
def khoa(monkeypatch):
    monkeypatch.setenv('BANIN_KHOA_GIA', KHOA)


@pytest.fixture
def anh(monkeypatch):
    """_image_payload giả: ghi (rotation, max_side), trả chuỗi đánh dấu cỡ."""
    goi = []

    def f(path, rotation=0, max_side=None):
        goi.append((rotation, max_side))
        return f'ANH{rotation}x{max_side}'
    monkeypatch.setattr(LO, '_image_payload', f)
    return goi


@pytest.fixture
def ngu(monkeypatch):
    """time của llm_ocr giả: sleep chỉ ghi số giây."""
    goi = []

    class T:
        @staticmethod
        def sleep(s):
            goi.append(s)
    monkeypatch.setattr(LO, 'time', T)
    return goi


def test_tat_la_nguyen_ham():
    m = Gia()
    assert LR.choose(TR, THU, KIEM, m=m, mode='') == (TR, THU, KIEM)
    assert LR.choose(TR, THU, KIEM, m=m, mode='so') == (TR, THU, KIEM)
    assert LR.choose(TR, THU, KIEM, m=object(), mode='1') == (TR, THU, KIEM)      # module cũ, chưa có llm_*
    assert m.goi == []


def test_bat_goi_rust_va_ghi_log(khoa, anh, ngu):
    m = Gia(tra=(None, 'thu: loi_khac HTTP 418', ['thu: loi_khac HTTP 418']))
    tr, _, _ = LR.choose(TR, THU, KIEM, m=m, mode='1')
    log = []
    assert tr('x.jpg', [nha()], log, 90, 'hỏi', 600) == (None, 'thu: loi_khac HTTP 418')
    assert log == [['thu: loi_khac HTTP 418']]
    ten, a = m.goi[0]
    assert ten == 'llm_doc_trang'
    assert a[0] == [('thu', 'openai', 'http://127.0.0.1:9/v1', 'mo-hinh', KHOA)]
    assert a[1](600) == 'ANH90x600' and anh == [(90, 600)]                 # ảnh do Pillow (_image_payload) dựng, gọi lại khi cần
    a[2](5)
    assert ngu == [5]
    assert a[3:] == ('hỏi', 600, LO._timeout(), 1400, [5, 15])
    m.tra = ('chữ', 'thu:mo-hinh', [])
    log = []
    assert tr('x.jpg', [nha()], log) == ('chữ', 'thu:mo-hinh') and log == []


def test_model_nho_va_nho_dem_prompt(khoa, anh, ngu, monkeypatch):
    """PC-8 bước hai (cờ tắt sẵn): model= (config.LLM_SMALL_MODEL) đổi tên model gửi bản Rust; config.LLM_CACHE_PROMPT bật thì
    transcribe để bản Python làm (cầu chưa đưa cờ câu lệnh thành tin system)."""
    m = Gia(tra=('chữ', 'thu:nho', []))
    tr, _, _ = LR.choose(TR, THU, KIEM, m=m, mode='1')
    assert tr('x.jpg', [nha()], model='nho') == ('chữ', 'thu:nho')
    assert m.goi[0][1][0] == [('thu', 'openai', 'http://127.0.0.1:9/v1', 'nho', KHOA)]
    import config
    monkeypatch.setattr(config, 'LLM_CACHE_PROMPT', True)
    monkeypatch.setattr(LO, 'requests', None)       # bản Python gửi thì hỏng ngay ở requests.post — biết là đã nhường
    with pytest.raises(AttributeError):
        tr('x.jpg', [nha()])
    assert len(m.goi) == 1


@pytest.mark.parametrize('p', [nha(goc='https://api.openai.com/v1'), nha(kind='la'), {**nha(), 'name': 5}])
def test_nhuong_python_truoc_khi_goi(khoa, anh, ngu, monkeypatch, p):
    """https:// (bản Rust không có TLS), kind lạ, tên không phải chuỗi: bản Python làm cả lượt."""
    m = Gia(tra=('rust', 'x', []))
    tr, thu, kiem = LR.choose(TR, THU, KIEM, m=m, mode='1')
    monkeypatch.setattr(LO, 'requests', None)       # bản Python gửi thì hỏng ngay ở requests.post — biết là đã nhường
    for f, a in ((tr, ('x.jpg', [p])), (thu, ([p],)), (kiem, ([p],))):
        if f is not tr and p['kind'] == 'la' and isinstance(p['name'], str):
            continue                                # thu_model / kiem_ket_noi coi kind lạ là endpoint OpenAI như bản Python
        with pytest.raises(AttributeError):
            f(*a)
    assert m.goi == []


def test_khong_khoa_va_khong_chac(monkeypatch, anh, ngu):
    monkeypatch.delenv('BANIN_KHOA_GIA', raising=False)
    m = Gia(tra=('rust', 'x', []))
    tr, thu, kiem = LR.choose(TR, THU, KIEM, m=m, mode='1')
    assert tr('x.jpg', [nha()]) == TR('x.jpg', [nha()])
    assert thu([]) == (False, 'khong_khoa', 'chưa có khóa API')
    assert m.goi == []
    monkeypatch.setenv('BANIN_KHOA_GIA', KHOA)
    for nem in (KhongChac('x'), TypeError('x'), OverflowError('x')):
        m.nem = nem
        monkeypatch.setattr(LO, 'requests', None)
        with pytest.raises(AttributeError):         # nhường bản Python
            tr('x.jpg', [nha()])
        with pytest.raises(AttributeError):
            kiem([nha()])
    m.nem = RuntimeError('ảnh hỏng')                 # lỗi của hàm gọi lại (Pillow…) ném tiếp như bản Python
    with pytest.raises(RuntimeError):
        tr('x.jpg', [nha()])


def test_thu_va_kiem_tra_ve(khoa):
    m = Gia(tra=(False, 'het_han_muc', 'thu: het_han_muc HTTP 429: x'))
    _, thu, kiem = LR.choose(TR, THU, KIEM, m=m, mode='1')
    assert thu([nha()]) == (False, 'het_han_muc', 'thu: het_han_muc HTTP 429: x')
    m.tra = (True, '', 'thu')
    assert thu([nha()], 7) == (True, '', 'thu')
    assert m.goi[-1] == ('llm_thu_model', ([('thu', 'openai', 'http://127.0.0.1:9/v1', 'mo-hinh', KHOA)], 7))
    m.tra = (True, 'thu (mo-hinh @ http://127.0.0.1:9/v1)')
    assert kiem([{**nha(), 'kind': 'gemini'}]) == m.tra
    assert m.goi[-1][1][0][0][1] == 'gemini'


# ---------------------------------------------------------------- module thật
def _tep():
    ten = 'banin_loi.dll' if os.name == 'nt' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)]
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture(scope='module')
def m():
    if not (GOC / 'rust').is_dir():
        pytest.skip('bản đóng gói không có rust/')
    tep = _tep()
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'llm_doc_trang'):
        pytest.skip('chưa dựng module banin_loi có OCR bằng LLM (cargo build --release -p banin_loi_py trong rust/)')
    return mod


def test_hang_trung_python(m):
    import config
    h = m.llm_hang()
    for k, attr in (('PROMPT','PROMPT'), ('PROMPT_GOC','CORNER_PROMPT'), ('PROMPT_VIET_TAY','HANDWRITING_PROMPT'), ('PROMPT_THU','TEST_PROMPT')):
        assert h[k] == getattr(LO, attr), k
    assert dict(h['NGUYEN_NHAN']) == LO.CAUSE and [k for k, _ in h['NGUYEN_NHAN']] == list(LO.CAUSE)
    assert tuple(h['QUA_TAI']) == LO.OVERLOADED and tuple(h['LOI_DUNG_SOM']) == LO.EARLY_STOP_ERROR
    assert tuple(h['RETRY_WAIT']) == LO.RETRY_WAIT
    assert (h['LLM_TIMEOUT'], h['LLM_RETRY_MAX_SIDE'], h['LLM_MAX_SIDE']) == (config.LLM_TIMEOUT, config.LLM_RETRY_MAX_SIDE,
                                                                                config.LLM_MAX_SIDE)
    assert [dict(zip(('name', 'kind', 'base_url', 'key_env', 'model'), p)) for p in h['LLM_PROVIDERS']] == config.LLM_PROVIDERS
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(LO.config, 'LLM_PROVIDERS', [])
        assert TR('x.jpg')[1] == h['KHONG_KHOA']


THAN_LOI = [
    '', 'abc', '   ', '<html><body>502 Bad Gateway</body></html>',
    json.dumps({'error': {'message': '[codex/gpt-5.6-sol] [401]: {"error": {"message": "Encountered invalidated oauth token for user, '
                                     'please sign in again", "type": "invalid_request_error"}}'}}),
    json.dumps({'error': {'message': 'No active credentials for provider: codex'}}),
    json.dumps({'error': 'Lỗi máy chủ'}), json.dumps({'error': {'detail': 'chi tiết'}}),
    json.dumps({'error': {'code': 503, 'type': 'bận', 'x': [1.5, True, None, 1e20, 1e-7, 0.1, -0.0, 12345678901234567]}}, ensure_ascii=False),
    json.dumps({'message': 'ở trên cùng'}), '[1, "a", {"b": null}]', '"chuỗi"', '5', '5.0', 'null', 'true', '{"a": 1, "a": 2, "b": 3}',
    json.dumps({'error': {'message': '', 'detail': None, 'k': "nháy ' và \" \n\t\x01 é ​ ퟿"}}, ensure_ascii=False),
    json.dumps({'error': {'message': '  [a/b]   x  \n y '}}),
    json.dumps({'error': {'message': 'ngoài "message": "trong \\u0110\\u1ec7 \\" \\\\ \\/ \\n\\t" và "message": "sau"'}}),
    json.dumps({'error': {'message': '"message": "x\\qy"'}}), json.dumps({'error': {'message': '"message": "a\tb"'}}),
    json.dumps({'error': {'message': '"message": "\\ud83d\\ude00"'}}),
    json.dumps({'error': None}), json.dumps({'error': []}), json.dumps({'error': {}}), json.dumps({'error': 0.5}),
    '{"error": {"message": "x" ' + 'y' * 3000, 'từ ' * 200,
]


@pytest.mark.parametrize('i', range(len(THAN_LOI)))
def test_thong_diep_loi_trung(m, i):
    b = THAN_LOI[i]
    assert m.llm_thong_diep_loi(b) == LO.error_message(b)


@pytest.mark.parametrize('b', ['{"error": {"message": 5}}', '{"error": {"detail": [1]}}', '[NaN]', '"\\ud800"'])
def test_thong_diep_loi_khong_chac(m, b):
    """Python ném lỗi không bắt (thông điệp không phải chuỗi) hay đọc được JSON mà serde_json không: bản Rust nhường."""
    with pytest.raises(m.KhongChac):
        m.llm_thong_diep_loi(b)


LOI_TRANG = [
    'LLM không đọc được: combo: het_han_muc HTTP 429: x', 'combo: tai_khoan_9router HTTP 503: tài khoản codex/gpt-5.6-sol trong 9router mất',
    'combo: khong_duoc_phep HTTP 401: khóa', 'a: loi_may_chu HTTP 503 | a: loi_may_chu HTTP 502: bận', 'a: mạng ReadTimeout',
    'LLM không đọc được, dùng Tesseract: a: loi_khac HTTP 418: ấm trà | b: x', 'LLM không đọc được:  | x', '', 'lạ', 'loi_may_chu HTTP ٥٠٣',
]


def test_nguyen_nhan_mo_ta_gon_trung(m):
    for e in LOI_TRANG:
        assert m.llm_nguyen_nhan(e) == LO.cause(e), e
    for k in list(LO.CAUSE) + ['la']:
        for loi in ([], LOI_TRANG, LOI_TRANG[::-1], [LOI_TRANG[6]]):
            assert m.llm_mo_ta_nguyen_nhan(k, loi) == LO.describe_cause(k, loi), (k, loi)
    for s in ['', 'a', '  một   hai  ', 'một hai, ba bốn; năm.', 'x' * 200, ('từ, ' * 60), 'a b\x1cc d', 'ắ' * 161]:
        for n in (1, 9, 70, 90, 160):
            assert m.llm_gon(s, n) == LO._compact(s, n), (s, n)


# ---------------------------------------------------------------- so hai bản qua máy chủ HTTP giả
class MayGia:
    """Máy chủ HTTP 127.0.0.1 phát lần lượt các phản hồi của kịch bản (hết thì lặp cái cuối), ghi yêu cầu nhận được.
    Phản hồi: ('tra', mã, Content-Type | None, thân bytes) | ('dong',) đóng kết nối không trả lời | ('cham', giây, phản hồi) trả lời
    sau giây | ('dut', mã, Content-Type, thân, độ dài khai) khai Content-Length dài hơn rồi đóng."""

    def __init__(self):
        self.kich_ban, self.nhan, self._i = [], [], 0
        may = self

        class X(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _xu_ly(self):
                n = int(self.headers.get('Content-Length') or 0)
                than = self.rfile.read(n) if n else b''
                may.nhan.append((self.command, self.path, self.headers.get('Authorization'),
                                 json.loads(than) if than else None, self.headers.get('Content-Type')))
                kb = may.kich_ban[min(may._i, len(may.kich_ban) - 1)]
                may._i += 1
                if kb[0] == 'cham':
                    time.sleep(kb[1])
                    kb = kb[2]
                try:
                    if kb[0] == 'dong':
                        self.close_connection = True
                        self.connection.shutdown(socket.SHUT_RDWR)
                        return
                    _, ma, loai, than = kb[:4]
                    self.send_response(ma)
                    if loai is not None:
                        self.send_header('Content-Type', loai)
                    self.send_header('Content-Length', str(kb[4] if kb[0] == 'dut' else len(than)))
                    self.end_headers()
                    self.wfile.write(than)
                    self.wfile.flush()
                    if kb[0] == 'dut':
                        self.close_connection = True
                        self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            do_GET = do_POST = _xu_ly

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), X)
        self.sv.daemon_threads = True
        self.sv.handle_error = lambda *a: None        # kết nối bị đóng / ngắt giữa chừng là chủ ý của kịch bản
        self.port = self.sv.server_address[1]
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()

    def dat(self, kich_ban):
        self.kich_ban, self.nhan, self._i = list(kich_ban), [], 0


@pytest.fixture(scope='module')
def may():
    sv = MayGia()
    yield sv
    sv.sv.shutdown()
    sv.sv.server_close()


def J(obj, ma=200, loai='application/json'):
    return ('tra', ma, loai, json.dumps(obj).encode())


def T(ma, than, loai='text/plain; charset=utf-8'):
    return ('tra', ma, loai, than.encode('utf-8') if isinstance(than, str) else than)


def OK(chu):
    return J({'choices': [{'message': {'role': 'assistant', 'content': chu}}]})


def SSE(*manh, loai='text/event-stream; charset=utf-8', them=''):
    dong = [f'data: {json.dumps({"choices": [{"delta": {"content": x}}]}, ensure_ascii=False)}' for x in manh]
    return ('tra', 200, loai, ('\n\n'.join(dong) + '\n\ndata: [DONE]\n' + them).encode('utf-8'))


TAI_KHOAN = json.dumps({'error': {'message': '[codex/gpt-5.6-sol] [401]: {"error": {"message": "Encountered invalidated oauth token '
                                             'for user, please sign in again"}}'}})
GEM_OK = J({'candidates': [{'content': {'parts': [{'text': 'Dòng 1'}, {'text': ' Dòng 2 '}, {}]}}]})

# tên: (kịch bản, nhà cung cấp ['o' openai | 'g' gemini | 't' cổng đóng], tham số transcribe, LLM_TIMEOUT)
KICH_BAN = {
    'doc_duoc': ([OK('  Số vào sổ: CS 01234 \n Ngày 5 ')], 'o', {}, 5),
    'sse_utf8': ([SSE('Xin ', 'chào ', 'Việt Nam')], 'o', {}, 5),
    'sse_khong_charset': ([SSE('Đất ', 'ở', loai='text/event-stream')], 'o', {}, 5),        # requests đọc text/* theo latin-1
    'data_khong_header': ([('tra', 200, 'application/json', b'  data: {"choices": [{"delta": {"content": "a"}}]}\r\ndata: [DONE]')], 'o', {}, 5),
    'sse_le': ([('tra', 200, 'text/event-stream', b'data: {x\nevent: y\ndata: {"id": 1}\ndata: {"choices": []}\n'
                                                  b'data:{"choices": [{"delta": {}, "message": {"content": "m"}}, {"delta": {"content": ""}}]}')],
               'o', {}, 5),
    'sse_rong': ([('tra', 200, 'text/event-stream', b'data: [DONE]\n')], 'o', {}, 5),
    'khong_json': ([T(200, '<html>lỗi</html>', 'text/html')], 'o', {}, 5),
    'thieu_choices': ([J({'id': 1, 'object': 'chat.completion'})], 'o', {}, 5),
    'choices_rong': ([J({'choices': []})], 'o', {}, 5),
    'choices_chuoi': ([J({'choices': 'abc'})], 'o', {}, 5),
    'content_null': ([J({'choices': [{'message': {'content': None}}]})], 'o', {}, 5),
    'content_rong': ([OK('  \n ')], 'o', {}, 5),
    'than_rong_200': ([T(200, b'', None)], 'o', {}, 5),
    'het_han_muc_roi_duoc': ([T(429, 'Too Many Requests'), T(400, '{"error": {"message": "Rate limit reached"}}', 'application/json'),
                              OK('được')], 'o', {}, 5),
    '5xx_het_lan': ([T(503, ''), T(502, '{"error": {"message": "upstream \\"bận\\""}}', 'application/json'), T(500, '<h1>x</h1>', 'text/html'),
                     OK('không tới')], 'o', {}, 5),
    'tai_khoan_9router': ([T(503, TAI_KHOAN, 'application/json')], 'o', {}, 5),
    'khong_active': ([T(500, '{"error": {"message": "No active credentials for provider: codex"}}', 'application/json')], 'o', {}, 5),
    'khoa_401': ([T(401, 'Unauthorized')], 'o', {}, 5),
    'khoa_403': ([T(403, '')], 'o', {}, 5),
    'quota_400': ([T(400, 'You exceeded your current quota'), T(400, 'RESOURCE_EXHAUSTED'), T(400, 'insufficient_quota')], 'o', {}, 5),
    'loi_khac_dai': ([T(404, 'x ' * 1500)], 'o', {}, 5),
    'error_chuoi': ([T(500, '{"error": "Lỗi máy chủ"}', 'application/json')], 'o', {}, 5),
    'error_dict': ([T(500, json.dumps({'error': {'code': 503, 'type': 'bận', 'x': [1.5, True, None, 1e20]}}), 'application/json')], 'o', {}, 5),
    'than_list': ([T(500, '[1, "a"]', 'application/json')], 'o', {}, 5),
    'loi_latin1': ([T(500, 'Lỗi tiếng Việt', 'text/plain')], 'o', {}, 5),
    # thân không Content-Type: requests đoán bảng mã (charset_normalizer) nên bản Rust nhường — tests/test_llm_rust_kiem_cheo.py
    'dong_roi_duoc': ([('dong',), OK('ảnh nhỏ')], 'o', {'max_side': 600, 'rotation': 90}, 5),
    'dong_hai_lan': ([('dong',), ('dong',)], 'o', {'prompt': LO.CORNER_PROMPT}, 5),
    'mang_roi_5xx': ([('dong',), T(503, ''), OK('x')], 'o', {}, 5),
    'cham': ([('cham', 1.2, OK('muộn')), OK('kịp')], 'o', {}, 0.4),
    'dut': ([('dut', 200, 'application/json', b'{"choices"', 500)], 'o', {}, 5),
    'hai_nha': ([T(401, ''), OK('nhà hai')], 'oo', {}, 5),
    'hai_nha_het': ([T(429, ''), T(429, ''), T(429, ''), T(418, 'ấm')], 'oo', {}, 5),
    'gemini_doc': ([GEM_OK], 'g', {'prompt': LO.HANDWRITING_PROMPT}, 5),
    'gemini_la': ([J({'candidates': []}), J({'candidates': [{'content': {}}]}), J([1, 'x'])], 'ggg', {}, 5),
    'gemini_khong_json': ([T(200, 'không phải json')], 'g', {}, 5),
    'gemini_parts_rong': ([J({'candidates': [{'content': {'parts': []}}]})], 'g', {}, 5),
    'gemini_het_han_muc': ([T(429, '{"error": {"status": "RESOURCE_EXHAUSTED"}}', 'application/json'), GEM_OK], 'g', {}, 5),
    'cong_dong': ([OK('x')], 'to', {}, 5),
}

# bản Python ném lỗi không bắt → bản Rust KhongChac → cầu gọi lại bản Python (gửi lại): chỉ so lớp lỗi
KICH_BAN_NHUONG = {
    'message_so': [T(500, '{"error": {"message": 5}}', 'application/json')],
    'content_list': [J({'choices': [{'message': {'content': [{'type': 'text', 'text': 'a'}]}}]})],
    'sse_choices_so': [('tra', 200, 'text/event-stream', b'data: {"choices": 5}')],
}


def _cong_dong():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def hai_ban(m, may, khoa, anh, ngu, monkeypatch):
    """Chạy cùng một lời gọi bằng bản Python rồi bản Rust trên cùng kịch bản → kết quả + dấu vết của từng bản."""
    tr, thu, kiem = LR.choose(TR, THU, KIEM, m=m, mode='1')
    ban = {'py': (TR, THU, KIEM), 'rust': (tr, thu, kiem)}

    def chay(kich_ban, goi, cho=5):
        monkeypatch.setattr(LO.config, 'LLM_TIMEOUT', cho)
        ra = {}
        for ten, fs in ban.items():
            may.dat(kich_ban)
            anh.clear()
            ngu.clear()
            try:
                kq = ('tra', goi(*fs))
            except Exception as e:  # noqa: BLE001 — so lớp lỗi hai bản
                kq = ('loi', type(e).__name__)
            ra[ten] = {'kq': kq, 'nhan': [x[:4] for x in may.nhan], 'loai_than': {x[4] for x in may.nhan if x[3] is not None},
                       'ngu': list(ngu), 'anh': list(anh)}
        return ra
    return chay


def _nha_kb(may, ma):
    cong = _cong_dong()
    return [nha(cong if c == 't' else may.port, ten=f'nha{i}', kind='gemini' if c == 'g' else 'openai') for i, c in enumerate(ma)]


@pytest.mark.parametrize('ten', list(KICH_BAN))
def test_transcribe_trung(hai_ban, may, ten):
    kich_ban, ma, tham, cho = KICH_BAN[ten]
    ds = _nha_kb(may, ma)

    def goi(tr, *_):
        log = []
        return tr('trang.jpg', ds, log, **tham), log
    ra = hai_ban(kich_ban, goi, cho)
    assert ra['rust']['kq'] == ra['py']['kq']
    assert ra['rust']['nhan'] == ra['py']['nhan']            # đường dẫn (cả ?key= của Gemini), Authorization, thân JSON
    assert ra['rust']['ngu'] == ra['py']['ngu'] and ra['rust']['anh'] == ra['py']['anh']
    assert ra['py']['loai_than'] <= {'application/json'} and ra['rust']['loai_than'] <= {'application/json'}
    assert ra['py']['kq'][0] == 'tra'


@pytest.mark.parametrize('ten', list(KICH_BAN_NHUONG))
def test_transcribe_nhuong(hai_ban, may, ten):
    ds = _nha_kb(may, 'o')
    ra = hai_ban(KICH_BAN_NHUONG[ten], lambda tr, *_: tr('trang.jpg', ds))
    assert ra['py']['kq'][0] == 'loi' and ra['rust']['kq'] == ra['py']['kq']
    assert len(ra['rust']['nhan']) == 2 * len(ra['py']['nhan'])     # bản Rust gửi một lần rồi nhường, bản Python gửi lại


KICH_BAN_THU = {
    'dat': ([OK('OK')], 'o'), 'het_han_muc': ([T(429, 'x')], 'o'), 'tai_khoan': ([T(503, TAI_KHOAN, 'application/json')], 'o'),
    'khoa': ([T(401, '')], 'o'), 'mang': ([('dong',)], 'o'), 'mang_roi_dat': ([('dong',), OK('OK')], 'oo'),
    'khac_roi_khoa': ([T(418, 'ấm'), T(401, '')], 'oo'), 'gemini': ([GEM_OK], 'g'), 'gemini_5xx': ([T(500, '')], 'g'),
    'cong_dong': ([OK('OK')], 'to'),
    # thân HTTP 200 lồng rất sâu / không phải JSON: việc đọc thân để đếm token (28/11/2026) không được làm hỏng yêu cầu thử
    'long_sau': ([T(200, '[' * 5000, 'application/json')], 'o'), 'khong_json': ([T(200, 'xin chào', 'application/json')], 'o'),
}


@pytest.mark.parametrize('ten', list(KICH_BAN_THU))
def test_thu_model_trung(hai_ban, may, ten):
    kich_ban, ma = KICH_BAN_THU[ten]
    ds = _nha_kb(may, ma)
    ra = hai_ban(kich_ban, lambda tr, thu, kiem: thu(ds, 5))
    assert ra['rust']['kq'] == ra['py']['kq'] and ra['rust']['nhan'] == ra['py']['nhan']


KICH_BAN_KIEM = {
    'dat': ([J({'data': []})], 'o'), 'khoa': ([T(401, '')], 'o'), 'cam': ([T(403, '')], 'o'), 'loi': ([T(500, '')], 'o'),
    'mang': ([('dong',)], 'o'), 'hai': ([T(404, ''), J({})], 'oo'), 'gemini': ([J({})], 'g'), 'cong_dong': ([J({})], 't'),
    'cham': ([('cham', 1.2, J({}))], 'o'),
}


@pytest.mark.parametrize('ten', list(KICH_BAN_KIEM))
def test_kiem_ket_noi_trung(hai_ban, may, ten):
    kich_ban, ma = KICH_BAN_KIEM[ten]
    ds = _nha_kb(may, ma)
    ra = hai_ban(kich_ban, lambda tr, thu, kiem: kiem(ds, 0.5 if ten == 'cham' else 5))
    assert ra['rust']['kq'] == ra['py']['kq'] and ra['rust']['nhan'] == ra['py']['nhan']


def test_kiem_ket_noi_khoa_none(hai_ban, may):
    """Danh sách chưa lọc (khóa None): bản Python gửi "Bearer None" — bản Rust cũng vậy."""
    p = {**nha(may.port), 'key_env': ['BANIN_KHONG_CO_BIEN_NAY']}
    ra = hai_ban([J({})], lambda tr, thu, kiem: (kiem([p], 5), thu([p], 5)))
    assert ra['rust'] == ra['py'] and ra['py']['nhan'][0][2] == 'Bearer None'
