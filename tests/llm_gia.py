"""Máy chủ model OCR giả (endpoint tương thích OpenAI /v1/chat/completions trên 127.0.0.1, cổng ngẫu nhiên) cho test đọc phiếu kê thửa —
không gọi 9router / dịch vụ thật. Dùng: `from llm_gia import llm_gia, khong_llm  # noqa: F401` trong file test (fixture).

- khong_llm (autouse trong file test nhập nó): config.LLM_PROVIDERS = [] — máy dev có khóa NINE_ROUTER_API_KEY và 9router đang chạy thì
  mã đọc phiếu cũng không gửi ảnh giả lên đó.
- llm_gia: trỏ config.LLM_PROVIDERS vào máy chủ giả (khóa giả qua biến môi trường), bỏ ngủ chờ thử lại; .tra(chu) / .tra_loi(status)
  đặt trả lời cho các lần gọi sau; .lan: các thân yêu cầu đã nhận (dict); .them: khóa thêm vào thân trả lời đạt (khối 'usage' giả,
  'model' — số đếm token của llm_ocr.record_call)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

KHOA_ENV = 'BANIN_LLM_GIA_KHOA'


class MayChuLlmGia:
    def __init__(self):
        self.lan, self._tra, self.them = [], (200, '[]'), {}
        gia = self

        class XuLy(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                n = int(self.headers.get('Content-Length') or 0)
                gia.lan.append(json.loads(self.rfile.read(n) or b'{}'))
                status, chu = gia._tra
                than = json.dumps({'choices': [{'message': {'content': chu}}], **gia.them} if status == 200 else {'error': {'message': chu}})
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(than.encode('utf-8'))

            def log_message(self, *a):
                pass

        self.may = ThreadingHTTPServer(('127.0.0.1', 0), XuLy)
        self.url = f'http://127.0.0.1:{self.may.server_address[1]}/v1'
        threading.Thread(target=self.may.serve_forever, daemon=True).start()

    def tra(self, chu):
        self._tra = (200, chu)

    def tra_loi(self, status=401, chu='invalid_api_key'):
        self._tra = (status, chu)

    def dong(self):
        self.may.shutdown()
        self.may.server_close()


@pytest.fixture(autouse=True)
def khong_llm(monkeypatch):
    import config
    monkeypatch.setattr(config, 'LLM_PROVIDERS', [])


@pytest.fixture
def llm_gia(monkeypatch, khong_llm):
    import config
    from ocr import llm_ocr
    g = MayChuLlmGia()
    monkeypatch.setenv(KHOA_ENV, 'khoa-gia')
    monkeypatch.setattr(config, 'LLM_PROVIDERS', [{'name': 'gia', 'kind': 'openai', 'base_url': g.url, 'key_env': [KHOA_ENV], 'model': 'gia'}])
    monkeypatch.setattr(config, 'LLM_TIMEOUT', 10)
    monkeypatch.setattr(llm_ocr, 'RETRY_WAIT', ())
    yield g
    g.dong()
