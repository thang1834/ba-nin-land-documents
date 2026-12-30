"""Kiểm chéo OCR bằng LLM bản Rust (rust/crates/llm_ocr qua scripts/llm_rust.py) với bản Python `ocr/llm_ocr.py`, khác cách của
tests/test_llm_rust.py: máy chủ TCP thô ở 127.0.0.1 trả NGUYÊN BYTE HTTP dựng tay (header trùng, gzip không xin, chuyển hướng, HTTP/1.0
không độ dài, chunked, ngưng giữa thân…) và ảnh thật qua Pillow. Mỗi ca chạy bản Python rồi bản bọc (BANIN_LLM_RUST=1) trên cùng kịch
bản: kết quả / lớp lỗi, `log`, yêu cầu máy chủ nhận phải trùng; bản Rust không chắc thì nhường bản Python (gửi lại) — ca `RUST_TU_LAM`
đòi bản Rust tự làm (không gửi lại). Không gọi dịch vụ thật; khóa là chuỗi giả.

Cần module banin_loi có llm_* (cargo build --release -p banin_loi_py), không có thì bỏ qua."""

import gzip
import json
import os
import socket
import sys
import threading
import time
import unicodedata
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]

import llm_rust as LR  # noqa: E402
import loi_rust  # noqa: E402
from ocr import llm_ocr as LO  # noqa: E402

TR, THU, KIEM = LO._send_image, LO.test_model, LO.check_connection        # _gui_anh: phần gửi sau cổng loại ảnh (BM-10) — thứ chon() bọc
KHOA = 'khoa-kiem-cheo-gia'


def _tep():
    ten = 'banin_loi.dll' if os.name == 'nt' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)]
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture(scope='module')
def m():
    tep = _tep() if (GOC / 'rust').is_dir() else None
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'llm_doc_trang'):
        pytest.skip('chưa dựng module banin_loi có OCR bằng LLM')
    return mod


class MayTho:
    """Mỗi kết nối: đọc một yêu cầu, ghi lại, trả phản hồi thứ i (hết thì lặp cái cuối) rồi đóng. Phản hồi là bytes, hoặc hàm
    f(sock, máy) tự ghi (ngưng giữa chừng…)."""

    def __init__(self):
        self.s = socket.socket()
        self.s.bind(('127.0.0.1', 0))
        self.s.listen(16)
        self.port = self.s.getsockname()[1]
        self.tra, self.nhan, self.i = [], [], 0
        threading.Thread(target=self._nghe, daemon=True).start()

    def dat(self, tra):
        self.tra, self.nhan, self.i = list(tra), [], 0

    def _nghe(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            threading.Thread(target=self._xu_ly, args=(c,), daemon=True).start()

    def _xu_ly(self, c):
        try:
            c.settimeout(10)
            buf = b''
            while b'\r\n\r\n' not in buf:
                k = c.recv(65536)
                if not k:
                    return
                buf += k
            dau, than = buf.split(b'\r\n\r\n', 1)
            dong = dau.decode('latin-1').split('\r\n')
            hd = {}
            for d in dong[1:]:
                k, _, v = d.partition(':')
                hd.setdefault(k.strip().lower(), []).append(v.strip())
            n = int(hd.get('content-length', ['0'])[0])
            while len(than) < n:
                k = c.recv(65536)
                if not k:
                    break
                than += k
            phuong, duong = dong[0].split(' ')[:2]
            self.nhan.append((phuong, duong, tuple(hd.get('authorization', [])), json.loads(than) if than else None))
            tra = self.tra[min(self.i, len(self.tra) - 1)]
            self.i += 1
            if callable(tra):
                tra(c, self)
            else:
                c.sendall(tra)
            c.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        finally:
            c.close()


@pytest.fixture(scope='module')
def may():
    sv = MayTho()
    yield sv
    sv.s.close()


def H(ma, than=b'', loai=None, them=(), dai=True, ban='HTTP/1.1'):
    """Phản hồi HTTP thô: than str → UTF-8; loai None → không có Content-Type; them: các dòng header thêm."""
    than = than.encode('utf-8') if isinstance(than, str) else than
    dong = [f'{ban} {ma} X']
    if loai is not None:
        dong.append(f'Content-Type: {loai}')
    dong += list(them)
    if dai:
        dong.append(f'Content-Length: {len(than)}')
    dong.append('Connection: close')
    return ('\r\n'.join(dong) + '\r\n\r\n').encode('latin-1') + than


def JS(obj, ma=200, loai='application/json', **k):
    return H(ma, json.dumps(obj, ensure_ascii=False), loai, **k)


def OK(chu):
    return JS({'choices': [{'message': {'content': chu}}]})


def NGUNG_THAN(c, may):
    """Khai Content-Length 100, gửi 10 byte rồi im — hết giờ đọc giữa thân."""
    c.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n{"choices"')
    time.sleep(1.5)


def NGUNG_DAU(c, may):
    time.sleep(1.5)


def _gzip(obj):
    return gzip.compress(json.dumps(obj).encode())


VIET_NFD = unicodedata.normalize('NFD', 'Thửa đất số 12, Nguyễn Văn Ễ')

# tên: (phản hồi, nhà cung cấp 'o' openai / 'g' gemini, tham số transcribe, LLM_TIMEOUT)
CA = {
    # requests không Content-Type (hay loại lạ không charset) thì đoán bảng mã bằng charset_normalizer: chữ UTF-8 / cả ASCII có '~'
    # bị đọc thành CP949 / shift_jis… — bản Rust không đoán được như vậy
    'khong_loai_viet': ([H(500, 'Đấấ\t\n')], 'o', {}, 5),
    'khong_loai_viet_2': ([H(503, 'ể\n€ờ')], 'o', {}, 5),
    'problem_json_ascii': ([H(400, 'z3hX8BM$~~"}', 'application/problem+json')], 'o', {}, 5),
    'TEXT_hoa_khong_charset': ([H(500, '{"error": "Lỗi ở trên"}', 'TEXT/PLAIN')], 'o', {}, 5),
    'khong_loai_200_viet': ([H(200, json.dumps({'choices': [{'message': {'content': 'Đấấ'}}]}, ensure_ascii=False))], 'o', {}, 5),
    # số nguyên JSON ngoài i64 / -0: Python giữ nguyên int, serde_json đọc thành f64
    'gemini_so_lon': ([JS({'candidates': {'n': 123456789012345678901234567890}})], 'g', {}, 5),
    'gemini_am_khong': ([H(200, '{"candidates": [], "n": -0}', 'application/json')], 'g', {}, 5),
    'loi_so_lon': ([H(500, '{"error": {"code": 99999999999999999999, "x": -9223372036854775809}}', 'application/json')], 'o', {}, 5),
    'loi_am_khong': ([H(502, '{"error": [-0, 0, -0.0]}', 'application/json')], 'o', {}, 5),
    # gzip máy chủ tự nén (không xin): requests giải nén
    'gzip_khong_xin': ([H(200, _gzip({'choices': [{'message': {'content': 'nén'}}]}), 'application/json',
                          ['Content-Encoding: gzip'])], 'o', {}, 5),
    # chuyển hướng: requests đi theo (POST 302 → GET, 307 giữ POST)
    'chuyen_307': ([H(307, '', them=['Location: /v1/khac']), OK('sau chuyển')], 'o', {}, 5),
    'chuyen_302': ([H(302, '', them=['Location: /v1/khac']), OK('sau chuyển')], 'o', {}, 5),
    'chuyen_khong_location': ([H(302, 'đi đâu', 'text/plain; charset=utf-8')], 'o', {}, 5),
    'chunked': ([b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n'
                 + b''.join(b'%x\r\n%s\r\n' % (len(k), k) for k in
                            [x.encode() for x in ('{"choices"', ': [{"message": {"content": ', '"khú', 'c"}}]}')]) + b'0\r\n\r\n'],
                'o', {}, 5),
    'http10_khong_do_dai': ([H(200, json.dumps({'choices': [{'message': {'content': 'cũ'}}]}), 'application/json', dai=False,
                               ban='HTTP/1.0')], 'o', {}, 5),
    'content_type_trung': ([H(500, 'Lỗi', 'text/plain', ['Content-Type: application/json; charset=utf-8'])], 'o', {}, 5),
    'charset_sau_thang': ([H(500, '{"error": "Lỗi"}', 'application/json; charset=ascii; charset=utf-8')], 'o', {}, 5),
    'charset_latin1_json': ([H(200, json.dumps({'choices': [{'message': {'content': 'ấm'}}]}, ensure_ascii=False),
                               'application/json; charset=ISO-8859-1')], 'o', {}, 5),
    'charset_rong': ([H(500, 'Lỗi \xff'.encode('utf-8') + b'\xff', 'text/plain; charset=""')], 'o', {}, 5),
    'utf8_hong': ([H(500, b'L\xe1\xbb\x97i \xf0\x9f\x98 \xed\xa0\x80 x', 'text/plain; charset=utf-8')], 'o', {}, 5),
    'nfd': ([OK(VIET_NFD)], 'o', {}, 5),
    'sse_latin1_e': ([H(200, 'data: {"choices": [{"delta": {"content": "Nguyễn "}}]}\ndata: {"choices": [{"delta": {"content": "A"}}]}\n',
                        'text/event-stream')], 'o', {}, 5),
    'sse_ngat_la': ([H(200, 'data: {"choices": [{"delta": {"content": "a"}}]}\x1cdata: {"choices": [{"delta": {"content": "b"}}]}'
                           ' data: {"choices": [{"delta": {"content": "c"}}]}\x0bdata: [DONE]', 'text/event-stream; charset=utf-8')],
                    'o', {}, 5),
    # delta đúng thì không xét message (kể cả message lạ); delta rỗng / 0 thì lấy message
    'sse_delta_truoc_message': ([H(200, 'data: {"choices": [{"delta": {"content": "D"}, "message": {"content": "M"}}, '
                                        '{"delta": {"content": "E"}, "message": 5}, {"delta": {"content": 0}, "message": {"content": "N"}}]}',
                                   'text/event-stream; charset=utf-8')], 'o', {}, 5),
    'chuyen_vong': ([H(302, '', them=['Location: /v1/vong'])], 'o', {}, 5),               # requests 30 lần rồi TooManyRedirects
    'chuyen_https': ([H(307, '', them=['Location: https://127.0.0.1:9/v1/x'])], 'o', {}, 5),
    'sse_dau_trang_la':([H(200, '\x1f　data: {"choices": [{"delta": {"content": "x"}}]}', 'application/json')], 'o', {}, 5),
    'content_0': ([JS({'choices': [{'message': {'content': 0}}]})], 'o', {}, 5),
    'content_false_dict': ([JS({'choices': [{'message': {'content': {}}}]}), JS({'choices': [{'message': {'content': False}}]})], 'oo', {}, 5),
    'message_chuoi': ([JS({'choices': [{'message': 'abc'}]})], 'o', {}, 5),
    'choices_dict': ([JS({'choices': {'0': {'message': {'content': 'x'}}}})], 'o', {}, 5),
    'du_lieu_la_so': ([H(200, '12', 'application/json')], 'g', {}, 5),
    'long_sau': ([H(200, '[' * 300 + ']' * 300, 'application/json')], 'o', {}, 5),
    'long_sau_gemini': ([H(200, '{"a": ' + '[' * 200 + ']' * 200 + '}', 'application/json')], 'g', {}, 5),
    'bom_json': ([H(200, '﻿' + json.dumps({'choices': [{'message': {'content': 'bom'}}]}), 'application/json')], 'o', {}, 5),
    'bom_khong_loai': ([H(200, '﻿' + json.dumps({'choices': [{'message': {'content': 'bom'}}]}))], 'o', {}, 5),
    'rong_gemini': ([H(200, b'', 'application/json')], 'g', {}, 5),
    'rat_dai': ([OK('dòng chữ ' * 120000)], 'o', {}, 5),
    'loi_qua_2000': ([H(500, json.dumps({'pad': 'x' * 1990, 'error': {'message': 'sau mốc'}}), 'application/json')], 'o', {}, 5),
    'ma_204': ([H(204, b'', dai=False)], 'o', {}, 5),
    'ma_599': ([H(599, '{"error": {"message": "lạ"}}', 'application/json')], 'o', {}, 5),
    'json_nan_200': ([H(200, '{"choices": [{"message": {"content": NaN}}]}', 'application/json')], 'o', {}, 5),
    'gemini_float': ([JS({'candidates': [{'x': [1e-7, 1e16, 1e22, 0.1, 5e-324, 1.7976931348623157e308, 123456.789]}]})], 'g', {}, 5),
    'gemini_repr_chuoi': ([JS({'candidates': {"k'": "a'b", 'k"': 'a"b\'c', 'u': '\x7f\x85\xa0­​ \U0001f600'
                                                                                      '\U000e0001 é\\'}})], 'g', {}, 5),
    'het_gio_giua_than': ([NGUNG_THAN], 'o', {}, 0.5),
    'het_gio_dau': ([NGUNG_DAU, OK('lần hai')], 'o', {}, 0.5),
}

# bản Rust phải tự làm (không nhường bản Python): dạng 9router trả thường ngày
RUST_TU_LAM = {'chuyen_khong_location', 'chunked', 'http10_khong_do_dai', 'content_type_trung', 'charset_sau_thang',
               'charset_latin1_json', 'charset_rong', 'utf8_hong', 'nfd', 'sse_latin1_e', 'sse_ngat_la', 'sse_dau_trang_la', 'content_0',
               'content_false_dict', 'sse_delta_truoc_message', 'message_chuoi', 'choices_dict', 'du_lieu_la_so', 'bom_json', 'rong_gemini', 'rat_dai', 'loi_qua_2000',
               'ma_204', 'ma_599', 'gemini_float', 'gemini_repr_chuoi', 'het_gio_giua_than', 'het_gio_dau'}


@pytest.fixture
def so(m, may, monkeypatch):
    """Chạy goi(transcribe, thu_model, kiem_ket_noi) bằng bản Python rồi bản bọc trên cùng kịch bản → {bản: (kết quả, yêu cầu)}."""
    monkeypatch.setenv('BANIN_KHOA_KIEM_CHEO', KHOA)
    ngu = []

    class T:
        @staticmethod
        def sleep(s):
            ngu.append(s)
    monkeypatch.setattr(LO, 'time', T)
    tr, thu, kiem = LR.choose(TR, THU, KIEM, m=m, mode='1')

    def chay(tra, goi, cho=5):
        monkeypatch.setattr(LO.config, 'LLM_TIMEOUT', cho)
        ra = {}
        for ten, fs in (('py', (TR, THU, KIEM)), ('rust', (tr, thu, kiem))):
            may.dat(tra)
            ngu.clear()
            try:
                kq = ('tra', goi(*fs))
            except Exception as e:  # noqa: BLE001 — so lớp lỗi
                kq = ('loi', type(e).__name__)
            ra[ten] = (kq, list(may.nhan), list(ngu))
        return ra
    return chay


def nha(may, i=0, kind='openai', goc=None, model='mo-hinh'):
    return {'name': f'n{i}', 'kind': kind, 'base_url': goc or f'http://127.0.0.1:{may.port}/v1', 'key_env': ['BANIN_KHOA_KIEM_CHEO'],
            'model': model}


@pytest.fixture
def anh_gia(monkeypatch):
    monkeypatch.setattr(LO, '_image_payload', lambda p, rotation=0, max_side=None: f'A{rotation}-{max_side}')


@pytest.mark.parametrize('ten', list(CA))
def test_transcribe_tho(so, may, anh_gia, ten):
    tra, ma, tham, cho = CA[ten]
    ds = [nha(may, i, 'gemini' if c == 'g' else 'openai') for i, c in enumerate(ma)]

    def goi(tr, *_):
        log = []
        return tr('trang.jpg', ds, log, **tham), log
    ra = so(tra, goi, cho)
    assert ra['rust'][0] == ra['py'][0]
    n_py = len(ra['py'][1])
    assert ra['rust'][1][-n_py:] == ra['py'][1]                   # lượt cuối (bản Rust, hay bản Python sau khi nhường) gửi y hệt
    if ten in RUST_TU_LAM:
        assert len(ra['rust'][1]) == n_py, 'bản Rust nhường bản Python ở dạng thường ngày'


def _anh(tmp_path, ten, rong, cao):
    from PIL import Image
    p = tmp_path / ten
    Image.new('RGB', (rong, cao), (250, 250, 240)).save(p)
    return str(p)


def test_anh_that_qua_pillow(so, may, tmp_path):
    """Ảnh thật (Pillow ở cả hai bản): ảnh dài 5000 px thu về LLM_MAX_SIDE, thử lại sau lỗi mạng dùng ảnh nhỏ; ảnh hỏng / thiếu file
    ném cùng lớp lỗi và không gửi gì; max_side lạ (số rất lớn, âm, số thực) bản Rust nhường."""
    dai = _anh(tmp_path, 'dai.png', 5000, 40)
    hong = tmp_path / 'hong.jpg'
    hong.write_bytes(b'\xff\xd8\xff\xe0 khong phai anh')
    ds = [nha(may)]
    for tra, a, k in (([OK('ảnh')], dai, {}), ([H(200, b'', dai=False, ban='HTTP/1.1')[:5], OK('nhỏ')], dai, {'rotation': 90}),
                      ([OK('x')], str(hong), {}), ([OK('x')], str(tmp_path / 'khong_co.png'), {}),
                      ([OK('x')], dai, {'max_side': 2 ** 40}), ([OK('x')], dai, {'max_side': -1}), ([OK('x')], dai, {'max_side': 300.7}),
                      ([OK('x')], dai, {'max_side': 0}), ([OK('x')], dai, {'prompt': ''})):
        ra = so(tra, lambda tr, *_: tr(a, ds, None, **k))
        assert ra['rust'][0] == ra['py'][0], (a, k)
        assert ra['rust'][1][-len(ra['py'][1]):] == ra['py'][1] if ra['py'][1] else ra['rust'][1] == []


@pytest.mark.parametrize('cho', [0, -1, float('nan'), None, 1e300])
def test_thoi_han_la(so, may, cho):
    """timeout 0 / âm / NaN / None / quá lớn: requests báo lỗi (hay chờ mãi) — bản Rust không được tự gửi với thời hạn khác."""
    ra = so([JS({'data': []})], lambda tr, thu, kiem: (kiem([nha(may)], cho), thu([nha(may)], cho)))
    assert ra['rust'][0] == ra['py'][0]


CA_THU = {
    'dat_khong_loai_viet': [H(200, 'Đấấ ể€ờ')],                     # bản Python không đọc thân khi 200: bản Rust cũng không cần
    'loi_khong_loai_viet': [H(500, 'Đấấ\t\n')],
    'chuyen_307': [H(307, '', them=['Location: /v1/khac']), JS({'ok': 1})],
    'gzip': [H(500, gzip.compress(b'{"error": "nen"}'), 'application/json', ['Content-Encoding: gzip'])],
}


@pytest.mark.parametrize('ten', list(CA_THU))
def test_thu_model_tho(so, may, ten):
    ra = so(CA_THU[ten], lambda tr, thu, kiem: thu([nha(may), nha(may, 1, 'gemini')], 5))
    assert ra['rust'][0] == ra['py'][0]
    if ten == 'dat_khong_loai_viet':
        assert len(ra['rust'][1]) == len(ra['py'][1])


def test_kiem_ket_noi_chuyen_huong(so, may):
    for tra in ([H(301, '', them=['Location: /v1/models2']), JS({})], [H(308, '', them=['Location: /khac']), H(404, '')]):
        ra = so(tra, lambda tr, thu, kiem: kiem([nha(may)], 5))
        assert ra['rust'][0] == ra['py'][0]


@pytest.mark.parametrize('goc,model', [
    ('http://u:mat-khau@127.0.0.1:{p}/v1', 'mo-hinh'),          # requests thay Bearer bằng Basic lấy từ URL
    ('http://127.0.0.1:{p}/v1/%41', 'mo-hinh'),                 # requests bỏ mã hóa ký tự không dành riêng
    ('http://127.0.0.1:{p}/v1', 'a|b^c'),                       # requests mã hóa | ^, url của Rust thì không
    ('http://127.0.0.1:{p}/v1/../v2', 'mo-hinh'),
    ('HTTP://127.0.0.1:{p}/v1', 'mo hinh'),
])
def test_url_la(so, may, anh_gia, goc, model):
    for kind in ('openai', 'gemini'):
        ds = [nha(may, kind=kind, goc=goc.format(p=may.port), model=model)]
        ra = so([OK('x') if kind == 'openai' else JS({'candidates': [{'content': {'parts': [{'text': 'x'}]}}]})],
                lambda tr, *_: tr('t.jpg', ds))
        assert ra['rust'][0] == ra['py'][0], kind
        assert ra['rust'][1][-len(ra['py'][1]):] == ra['py'][1], kind


def test_repr_moi_ky_tu(m):
    """str(list) của bản Rust (phan_hoi_la Gemini, thong_diep_loi) với từng ký tự Unicode: in được / thoát như repr của Python này
    (bảng Unicode của Python có thể cũ hơn của crate)."""
    sai = []
    for c in range(0x80, 0x110000):
        if 0xd800 <= c <= 0xdfff:
            continue
        b = json.dumps({'error': [chr(c)]})
        try:
            r = m.llm_thong_diep_loi(b)
        except m.KhongChac:
            continue
        if r != LO.error_message(b):
            sai.append(hex(c))
    assert not sai, f'{len(sai)} ký tự: {sai[:20]}'
