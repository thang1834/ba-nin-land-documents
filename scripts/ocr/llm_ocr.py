"""
OCR bằng mô hình đa phương thức qua API — chép lại nguyên văn từng trang ảnh.

Chính sách: người dùng xác nhận ngày 22/10/2026 cho phép gửi ảnh GCN/CCCD lên dịch vụ ngoài. Trước đó dự án
chỉ OCR cục bộ. Khóa API lấy từ biến môi trường, không ghi vào code/log.

Nhà cung cấp cấu hình trong config.LLM_PROVIDERS (danh sách dict, thứ tự ưu tiên). Hai kiểu endpoint:
- kind='openai': mọi endpoint tương thích OpenAI (/chat/completions) — 9router cục bộ, api.openai.com, ...
- kind='gemini': API Google generativelanguage trực tiếp.
Nhà cung cấp nào lỗi quota/hết hạn mức/5xx thì chuyển sang mục kế tiếp; tất cả lỗi → trả None để nơi gọi dùng Tesseract.
Lỗi HTTP đọc cả thông điệp trong thân (thong_diep_loi): thân cho thấy tài khoản phía sau combo 9router mất đăng nhập ('[401]',
'invalidated oauth token'… — 9router vẫn trả 503) là loại riêng 'tai_khoan_9router', không ngủ thử lại (31/10/2026).
kiem_ket_noi chỉ kiểm kết nối (GET /models — trang Chạy bước OCR khóa ▶ Chạy khi không gọi được); thu_model gửi một yêu cầu chữ rất
nhỏ — Bước 4 gọi trước khi chạy.

Cách dùng: transcribe(image_path, loai_anh='gcn') → (text, 'tên-nhà-cung-cấp:model') hoặc (None, lý do). loai_anh: loại ảnh gửi đi
(BM-10, 01/12/2026) — chỉ loại có trong config.LLM_SEND_ALLOWED mới gửi (bảng config.LLM_IMAGE_KIND, docs/bao-mat-luu-tru.md mục 7); thiếu
hay không được phép thì không gửi gì, ghi cảnh báo và trả (None, lý do).

Số đếm lời gọi (28/11/2026, chỉ đo): mỗi yêu cầu gửi tới model được ghi_goi ghi lại — số token lấy từ khối usage của câu trả lời
(doc_usage; không có thì "không rõ", không đoán), tên mô hình, thời gian, số ảnh — thành một dòng INFO (logger 'llm_ocr') và cộng vào
các sổ đang mở (with dem_goi() as so: Bước 4 mở một sổ cho mỗi hồ sơ). Không ghi câu lệnh, ảnh hay chữ trả lời; không quy ra tiền.

Giảm chi phí (PC-8 bước hai, 29/11/2026, tắt sẵn): config.LLM_CACHE_PROMPT đặt câu lệnh thành tin system ở đầu yêu cầu (_nho_dem);
transcribe(…, model=) đổi tên model cho mọi nhà cung cấp (config.LLM_SMALL_MODEL — extract dùng cho câu hỏi hướng trang, trang GT).

BANIN_LLM_RUST=1: transcribe / thu_model / kiem_ket_noi gửi và đọc trả lời bằng bản Rust (rust/crates/llm_ocr, scripts/llm_rust.py —
bọc ở cuối file); tắt (mặc định) thì nguyên các hàm dưới.
"""

import base64
import io
import json
import logging
import os
import re
import threading
import time
from contextlib import contextmanager
from time import monotonic as _dong_ho          # đồng hồ đo lời gọi — tách khỏi tên `time` (ngủ thử lại)

import requests
from PIL import Image, ImageOps

import config

PROMPT = (
    'Bạn là công cụ chép lại văn bản (OCR) cho giấy tờ hành chính Việt Nam. Hãy chép CHÍNH XÁC toàn bộ chữ trên ảnh '
    'theo thứ tự đọc tự nhiên (ảnh có thể bị xoay 90° hoặc 180°: đọc theo hướng của chữ). Mỗi dòng trên ảnh là một dòng kết quả; '
    'với BẢNG, mỗi hàng của bảng là một dòng, các ô cách nhau bằng " | ". Giữ nguyên dấu tiếng Việt, chữ hoa/thường, số, ngày tháng, '
    'dấu câu và các nhãn in sẵn (ví dụ "Số / No.:", "Thửa đất số:", "Tờ bản đồ:", "Số vào sổ cấp GCN:", "Việt Yên, ngày ... tháng ... năm ..."); '
    'KHÔNG dịch nhãn sang tiếng Anh, không thêm nhãn hay chữ không có trên ảnh. '
    'Chữ viết tay (ngày tháng, số vào sổ, tên người, số thửa) phải chép đúng từng ký tự; TUYỆT ĐỐI không đoán, không bịa: '
    'chỗ mờ hoặc không chắc ghi [không đọc được]. Nếu là thẻ căn cước: chép cả dòng MRZ ở mặt sau nguyên văn. '
    'Không tóm tắt, không giải thích, không dùng markdown.'
)

# Câu hỏi hướng trang (extract.detect_rotation, ảnh nhỏ 600 px): model trả đúng một số
CORNER_PROMPT = ('Ảnh này là một trang giấy tờ. Chữ trên ảnh đang nằm theo hướng nào? Trả lời đúng MỘT số: 0 nếu chữ đọc được '
              'bình thường, 90 nếu phải xoay ảnh 90 độ ngược chiều kim đồng hồ để đọc, 270 nếu phải xoay 90 độ theo chiều kim '
              'đồng hồ, 180 nếu ảnh lộn ngược. Chỉ trả lời số.')
# Lượt đọc lại dòng viết tay trên GCN (config.LLM_REREAD_HANDWRITING): chỉ hai dòng, từng ký tự, không đoán
HANDWRITING_PROMPT = ('Ảnh là một trang Giấy chứng nhận quyền sử dụng đất. Chỉ chép lại đúng hai dòng sau nếu có trên ảnh, từng ký tự '
                   'kể cả phần viết tay, không đoán, không thêm gì khác: (1) dòng "<địa danh>, ngày ... tháng ... năm ..." (dòng ngày ký, '
                   'ngày/tháng/năm có thể viết tay); (2) dòng "Số vào sổ cấp GCN: ..." hoặc "Vào sổ cấp giấy chứng nhận ... Số ...". '
                   'Ký tự nào không chắc ghi [không đọc được]. Mỗi dòng một dòng kết quả, không có gì khác.')

RETRY_WAIT = (5, 15)            # giây, thử lại khi 429/5xx trước khi chuyển nhà cung cấp
RESPONSE_BODY_CAP = 16 * 1024 * 1024   # #1029: trần thân trả lời đọc vào RAM, như TRAN_THAN bản Rust (llm_ocr/gui.rs) — nhà cung cấp chỉ trả JSON kết quả OCR / danh sách model, vài chục KB


def _capped_request(send, url, **kwargs):
    """Gửi một yêu cầu (send: requests.get / requests.post) và đọc thân trả lời theo khúc, tối đa RESPONSE_BODY_CAP byte thực
    (#1029): đếm byte nhận được (đã giải nén), không xét Content-Length — khai nhỏ / chunked không khai vẫn bị chặn, dừng đọc
    ngay khi vượt trần. Vượt trần → ChunkedEncodingError như thân đứt giữa chừng (bản Rust LoiGui::Mang cùng tên): nơi gọi thử
    lại ảnh nhỏ một lần rồi chuyển nhà cung cấp, không nạp trọn thân phình vào RAM. Đọc xong thân nằm ở resp._content nên
    resp.text / resp.json() dùng như cũ."""
    resp = send(url, stream=True, **kwargs)
    try:
        chunks, total = [], 0
        for chunk in resp.iter_content(1024 * 1024):
            total += len(chunk)
            if total > RESPONSE_BODY_CAP:
                raise requests.exceptions.ChunkedEncodingError(
                    f'nhà cung cấp trả thân vượt trần {RESPONSE_BODY_CAP // 1024 // 1024} MiB (#1029)')
            chunks.append(chunk)
        resp._content = b''.join(chunks)
        return resp
    finally:
        resp.close()


def _timeout():
    return float(getattr(config, 'LLM_TIMEOUT', 75))


class ProviderError(Exception):
    def __init__(self, provider, kind, detail=''):
        super().__init__(f'{provider}: {kind} {detail}'.strip())
        self.provider, self.kind, self.detail = provider, kind, detail


def api_key(prov):
    for env in prov.get('key_env', []):
        v = os.environ.get(env)
        if v:
            return v
    return None


def available_providers(providers=None):
    return [p for p in (providers or config.LLM_PROVIDERS) if api_key(p)]


def check_connection(providers=None, timeout=3):
    """Máy này gọi được model OCR không: có khóa và endpoint trả lời GET <base_url>/models (9router liệt kê model) trong timeout giây,
    không gửi ảnh → (True, 'tên (model @ base_url)') hoặc (False, lý do). OCR chỉ chạy ở máy có 9router (28/10/2026): máy khác dùng
    để từ chối ngay thay vì nhận hồ sơ rồi ghi trang "chưa OCR" vào phiên chung. CHỈ là kiểm kết nối: 9router liệt kê model cả khi
    tài khoản phía sau combo mất đăng nhập — Bước 4 tự gửi một yêu cầu thử (thu_model) trước khi tiếp nhận / OCR."""
    provs = available_providers() if providers is None else providers           # providers: đã lọc (có khóa)
    if not provs:
        return False, 'chưa có khóa ' + ' / '.join(dict.fromkeys([e for p in config.LLM_PROVIDERS for e in p.get('key_env', [])]))
    reason = []
    for p in provs:
        url = f"{p['base_url'].rstrip('/')}/models"
        try:
            if p.get('kind') == 'gemini':
                r = _capped_request(requests.get, url, params={'key': api_key(p)}, timeout=timeout)
            else:
                r = _capped_request(requests.get, url, headers={'Authorization': f'Bearer {api_key(p)}'}, timeout=timeout)
        except requests.RequestException:
            reason.append(f'không kết nối được {p["base_url"]}')
            continue
        if r.status_code == 200:
            return True, f"{p['name']} ({p['model']} @ {p['base_url']})"
        reason.append(f'{p["base_url"]} trả HTTP {r.status_code}' + (' — khóa sai hoặc không có quyền' if r.status_code in (401, 403) else ''))
    return False, '; '.join(reason)


def is_quota_error(err):
    """Trang không OCR được vì nhà cung cấp LLM báo hết hạn mức (429/quota) — cần báo người vận hành."""
    return 'het_han_muc' in (err or '')


def is_timeout_error(err):
    """Trang không OCR được vì hết giờ chờ / lỗi mạng (đã thử lại một lần với ảnh nhỏ)."""
    return 'mạng' in (err or '')


# Nguyên nhân trang chưa OCR — log Bước 4 gom theo đó (dòng ✗ mỗi hồ sơ, cảnh báo lỗi dồn dập, câu tổng kết; 31/10/2026)
CAUSE = {'het_han_muc': '9router hết hạn mức', 'tai_khoan_9router': 'tài khoản trong 9router mất đăng nhập',
               'khoa_sai': 'khóa API sai / không có quyền', 'may_chu': '9router lỗi máy chủ (HTTP 5xx)',
               'het_gio': 'hết giờ chờ / lỗi mạng', 'khac': 'lỗi khác'}
OVERLOADED = ('may_chu', 'het_gio')                                       # họ lỗi "9router lỗi / quá tải"
EARLY_STOP_ERROR = ('tai_khoan_9router', 'khong_duoc_phep', 'het_han_muc')  # yêu cầu thử (thu_model) gặp các loại này: Bước 4 không chạy


def cause(err):
    """Lỗi của một trang chưa OCR (chuỗi "LLM không đọc được: a | b …" ghép các lần thử) → khóa NGUYEN_NHAN. Ưu tiên hạn mức (như
    is_quota_error / thống kê trang_het_han_muc), rồi tài khoản 9router, khóa sai, máy chủ 5xx, hết giờ chờ; không khớp → 'khac'."""
    e = err or ''
    if is_quota_error(e):
        return 'het_han_muc'
    for key, first in (('tai_khoan_9router', 'tai_khoan_9router'), ('khoa_sai', 'khong_duoc_phep'), ('may_chu', 'loi_may_chu')):
        if first in e:
            return key
    return 'het_gio' if is_timeout_error(e) else 'khac'


def describe_cause(key, error=()):
    """Nhãn gọn của một nguyên nhân cho log, chi tiết lấy từ các chuỗi lỗi loi của trang loại đó: mã HTTP (máy chủ), tài khoản trong
    combo (9router), câu lỗi đầu (khác) — không cắt giữa chữ."""
    if key == 'may_chu':
        code = sorted({m for e in error for m in re.findall(r'loi_may_chu HTTP (\d{3})', e)})
        return f'9router lỗi máy chủ HTTP {"/".join(code)}' if code else CAUSE[key]
    if key == 'tai_khoan_9router':
        tk = next((m.group(1) for e in error if (m := re.search(r'tài khoản (\S+/\S+) trong 9router', e))), '')
        return f'tài khoản {tk} trong 9router mất đăng nhập' if tk else CAUSE[key]
    if key == 'khac' and error:
        first = re.sub(r'^LLM không đọc được(, dùng Tesseract)?: ', '', error[0]).split(' | ')[0]
        return f'lỗi khác: {_compact(first, 70)}' if first.strip() else CAUSE[key]
    return CAUSE.get(key, key)


TEST_PROMPT = 'Trả lời đúng một chữ: OK'


def test_model(providers=None, timeout=30):
    """Một yêu cầu thử RẤT NHỎ tới model OCR (chỉ chữ PROMPT_THU, không ảnh / dữ liệu cá nhân, max_tokens nhỏ, không ngủ thử lại) —
    Bước 4 gọi trước khi tiếp nhận / OCR hồ sơ nào: kiem_ket_noi chỉ GET /models nên 9router trả lời "đạt" cả khi tài khoản phía sau
    combo mất đăng nhập (31/10/2026: mọi trang HTTP 503 suốt phiên). Thử lần lượt các nhà cung cấp có khóa. Mỗi yêu cầu đã gửi — đạt
    hay hỏng (khóa sai, hết hạn mức, lỗi mạng…) — đều ghi_goi.
    → (True, '', tên nhà cung cấp trả lời được) hoặc (False, loại lỗi của nhà cung cấp đầu — 'tai_khoan_9router' | 'khong_duoc_phep' |
    'het_han_muc' | 'loi_may_chu' | 'loi_khac' | 'mang' | 'khong_khoa', lý do)."""
    provs = available_providers() if providers is None else providers
    if not provs:
        return False, 'khong_khoa', 'chưa có khóa API'
    first = None
    for p in provs:
        t0 = _dong_ho()
        try:
            if p.get('kind') == 'gemini':
                r = _capped_request(requests.post, f"{p['base_url'].rstrip('/')}/models/{p['model']}:generateContent", params={'key': api_key(p)},
                                  json={'contents': [{'parts': [{'text': TEST_PROMPT}]}], 'generationConfig': {'maxOutputTokens': 16}},
                                  timeout=timeout)
            else:
                r = _capped_request(requests.post, f"{p['base_url'].rstrip('/')}/chat/completions", headers={'Authorization': f'Bearer {api_key(p)}'},
                                  json={'model': p['model'], 'max_tokens': 16, 'stream': False,
                                        'messages': [{'role': 'user', 'content': TEST_PROMPT}]}, timeout=timeout)
            _classify_http(p['name'], r)
            record_call(p, _dong_ho() - t0, _counter_body(r.text), image=0)
            return True, '', p['name']
        except ProviderError as e:
            record_call(p, _dong_ho() - t0, error=_outcome(e), image=0)
            first = first or (e.kind, str(e))
        except requests.RequestException as e:
            record_call(p, _dong_ho() - t0, error=_outcome(e), image=0)
            first = first or ('mang', f'{p["name"]}: mạng {type(e).__name__}')
    return (False, *first)


def _image_payload(image_path, rotation=0, max_side=None):
    """Ảnh JPEG thu nhỏ (cạnh dài ≤ max_side, mặc định config.LLM_MAX_SIDE) để gửi: đủ nét cho chữ in/viết tay, nhẹ hơn PNG 300 dpi.
    rotation: góc PIL (ngược chiều kim đồng hồ) để dựng trang thẳng trước khi gửi (extract.detect_rotation)."""
    limit = int(max_side or config.LLM_MAX_SIDE)
    img = ImageOps.exif_transpose(Image.open(image_path)).convert('RGB')
    if rotation:
        img = img.rotate(rotation, expand=True)
    side = max(img.size)
    if side > limit:
        r = limit / side
        img = img.resize((int(img.width * r), int(img.height * r)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=88)
    return base64.b64encode(buf.getvalue()).decode('ascii')


# Thân lỗi cho thấy TÀI KHOẢN phía sau combo 9router mất đăng nhập (31/10/2026: 9router trả HTTP 503, body
# {"error": {"message": "[codex/gpt-5.6-sol] [401]: {... \"message\": \"Encountered invalidated oauth token for user, …\"}"}}) —
# không phải quá tải: thử lại vô ích, phải đăng nhập lại tài khoản đó trong dashboard 9router
AUTH_ERROR_RE = re.compile(r'\[40[13]\]|invalidated oauth token|unauthori[sz]ed|invalid_api_key|token (?:has )?expired|expired token'
                             r'|no active credentials',          # tài khoản bị gỡ khỏi 9router: "No active credentials for provider: codex"
                             re.IGNORECASE)
MODEL_9ROUTER_RE = re.compile(r'^\s*\[([^\]\s]+/[^\]\s]+)\]')         # "[codex/gpt-5.6-sol] …" — tài khoản/model trong combo
MESSAGE_RE = re.compile(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)"')


def _compact(s, n=160):
    """Gộp khoảng trắng, cắt ở ranh giới từ (không cắt giữa chữ) — câu lỗi vào log."""
    s = ' '.join(str(s or '').split())
    if len(s) <= n:
        return s
    return s[:n].rsplit(' ', 1)[0].rstrip(' ,;:.') + '…'


def error_message(body):
    """Thông điệp lỗi trong thân phản hồi → (thông điệp gọn, tài khoản/model "[a/b]" nếu có). JSON {"error": {"message": …}} (dạng
    OpenAI / 9router) hay {"error": "…"}; thông điệp bọc JSON của nhà cung cấp phía sau thì lấy "message" trong cùng. Không phải JSON
    → chính thân (gọn)."""
    msg = body or ''
    try:
        d = json.loads(body)
        e = d.get('error', d) if isinstance(d, dict) else d
        msg = (e.get('message') or e.get('detail') or json.dumps(e, ensure_ascii=False)) if isinstance(e, dict) else str(e)
    except (ValueError, TypeError, AttributeError):
        pass
    m = MODEL_9ROUTER_RE.match(msg)
    empty = MESSAGE_RE.findall(msg)
    if empty:
        try:
            msg = json.loads(f'"{empty[-1]}"')        # bỏ thoát \" \n của chuỗi JSON
        except ValueError:
            msg = empty[-1]
    return _compact(msg), (m.group(1) if m else '')


def _classify_http(name, resp):
    code = resp.status_code
    body = resp.text[:2000]
    if code in (401, 403):
        raise ProviderError(name, 'khong_duoc_phep', f'HTTP {code}: khóa API sai hoặc không có quyền')
    if code == 200:
        return
    msg, tk = error_message(body)
    if AUTH_ERROR_RE.search(body):                 # trước hạn mức: không ngủ thử lại (transcribe chỉ thử lại het_han_muc / loi_may_chu)
        raise ProviderError(name, 'tai_khoan_9router', f'HTTP {code}: tài khoản {tk or "phía sau combo"} trong 9router mất đăng nhập'
                                                      f' ({_compact(msg, 90)}) — mở dashboard 9router đăng nhập lại tài khoản đó')
    low = body.lower()
    if code == 429 or 'RESOURCE_EXHAUSTED' in body or 'insufficient_quota' in body or 'rate limit' in low \
            or 'reached the limit' in low or 'quota' in low:
        raise ProviderError(name, 'het_han_muc', f'HTTP {code}: {body[:120]}')
    if code >= 500:
        raise ProviderError(name, 'loi_may_chu', f'HTTP {code}' + (f': {msg}' if msg else ''))
    raise ProviderError(name, 'loi_khac', f'HTTP {code}: {body[:300]}')


# ------------------------------------------------------------------------------------------- số đếm lời gọi model (28/11/2026)
# Chỉ ĐO: mỗi yêu cầu HTTP gửi tới model (kể cả lần thử lại, lần lỗi) là một lời gọi. Token lấy từ khối usage của câu trả lời; câu trả
# lời không có usage → 'khong_ro' (không đoán). Không ghi câu lệnh, ảnh hay chữ trả lời (dữ liệu cá nhân); không quy ra tiền.
TOKEN_KEY = ('token_vao', 'token_ra', 'token_tong', 'token_nho_dem')
_log = logging.getLogger('llm_ocr')
_open_number, _register_key = [], threading.Lock()          # các sổ đang mở (dem_goi) của tiến trình này


def _count(d, *key):
    """Số nguyên không âm đầu tiên có trong d theo các tên khóa (tên trường tùy nhà cung cấp); thiếu / kiểu lạ → 0."""
    for k in key:
        v = d.get(k)
        if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            return v
    return 0


def read_usage(data):
    """Khối đếm token của một câu trả lời (dict) → {'token_vao', 'token_ra', 'token_tong', 'token_nho_dem'}; không có / toàn số 0 /
    kiểu lạ → None ("không rõ"). Tên trường: OpenAI usage.prompt_tokens / completion_tokens / total_tokens + prompt_tokens_details.
    cached_tokens; kiểu Anthropic input_tokens / output_tokens / cache_read_input_tokens; Gemini usageMetadata.promptTokenCount /
    candidatesTokenCount / totalTokenCount / cachedContentTokenCount. token_nho_dem: phần token vào đã nhớ đệm như nhà cung cấp báo
    (thiếu → 0)."""
    u = (data.get('usage') or data.get('usageMetadata')) if isinstance(data, dict) else None
    if not isinstance(u, dict):
        return None
    entry = _count(u, 'prompt_tokens', 'input_tokens', 'promptTokenCount')
    output = _count(u, 'completion_tokens', 'output_tokens', 'candidatesTokenCount')
    total = _count(u, 'total_tokens', 'totalTokenCount') or entry + output
    if not total:
        return None
    ct = next((x for x in (u.get('prompt_tokens_details'), u.get('input_tokens_details')) if isinstance(x, dict)), {})
    return {'token_vao': entry, 'token_ra': output, 'token_tong': total,
            'token_nho_dem': _count(ct, 'cached_tokens') or _count(u, 'cache_read_input_tokens', 'cachedContentTokenCount', 'cached_tokens')}


def _counter_body(raw):
    """Thân một câu trả lời (JSON thường, hoặc stream SSE — khối usage thường ở mẩu cuối) → dict chỉ gồm khối usage và tên mô hình nếu
    có, cho ghi_goi; không đọc được → {} (có câu trả lời, không rõ số token). Không bao giờ ném lỗi: thân lạ (không phải JSON — ValueError;
    lồng quá sâu — RecursionError; không phải chuỗi…) cũng chỉ là "không rõ", việc đếm không được làm hỏng lời gọi đã có câu trả lời."""
    out = {}
    try:
        for segment in [x.strip()[5:] for x in raw.splitlines() if x.strip().startswith('data:')] or [raw]:
            try:
                d = json.loads(segment)
            except Exception:  # noqa: BLE001 — xem docstring
                continue
            if isinstance(d, dict):
                out.update({k: d[k] for k in ('usage', 'usageMetadata', 'model', 'modelVersion') if d.get(k)})
    except Exception:  # noqa: BLE001 — xem docstring
        return {}
    return out


def add_counters(a, b):
    """a += b cho số đếm lời gọi (sổ của dem_goi; 'llm' trong JSON hồ sơ / tong_ket.json): số cộng số, 'theo_model' cộng theo từng mô
    hình; b không phải dict thì bỏ qua. Phần hỏng kiểu (tong_ket.json cũ sửa tay: 'theo_model' là số, 'goi' là chữ…) bỏ qua như bản
    Rust (buoc_4_chung::cong_dem) — số đếm không được làm hỏng một lượt OCR. → a."""
    def number(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    for k, v in (b.items() if isinstance(b, dict) else ()):
        if isinstance(v, dict):
            if isinstance(a.setdefault(k, {}), dict):
                add_counters(a[k], v)
        elif number(v) and number(a.get(k, 0)):
            a[k] = round(a.get(k, 0) + v, 1)
    return a


@contextmanager
def call_counter():
    """with dem_goi() as so: mọi lời gọi model trong khối, ở mọi luồng của tiến trình này (các trang của một hồ sơ gửi song song), cộng
    vào dict `so` — {} khi không có lời gọi nào; có thì {'goi' số lời gọi, 'loi' lời gọi không có câu trả lời dùng được, 'khong_ro' câu
    trả lời không có usage, 'anh' số ảnh đã gửi, token_vao / token_ra / token_tong / token_nho_dem, 'giay' tổng thời gian chờ,
    'theo_model': {mô hình: cùng các khóa}}. Sổ lồng nhau cùng nhận."""
    number = {}
    with _register_key:
        _open_number.append(number)
    try:
        yield number
    finally:
        with _register_key:
            _open_number[:] = [x for x in _open_number if x is not number]


def _outcome(e):
    """Kết cục của một lời gọi hỏng cho dòng INFO của ghi_goi: 'HTTP <mã> <loại lỗi>' (nhà cung cấp trả lời không đạt), '<loại lỗi>'
    (phản hồi lạ) hoặc 'mạng <tên lớp lỗi>' — không thân trả lời, không khóa."""
    if not isinstance(e, ProviderError):
        return f'mạng {type(e).__name__}'
    m = None if e.kind == 'phan_hoi_la' else re.match(r'HTTP (\d{3})', e.detail or '')       # phan_hoi_la: detail là thân trả lời
    return (f'HTTP {m[1]} ' if m else '') + e.kind


def record_call(prov, seconds, data=None, error='', image=1):
    """Ghi MỘT lời gọi model vừa xong: cộng vào các sổ đang mở (dem_goi) và một dòng INFO — chỉ tên nhà cung cấp, mô hình, số đếm.
    data: câu trả lời đã đọc (dict; None khi không có câu trả lời); loi: kết cục của lời gọi hỏng ('' = đạt; _ket_cuc) — lời gọi hỏng
    đếm riêng ở 'loi', dòng INFO ghi "hỏng — <kết cục>, token không rõ". Mô hình lấy tên câu trả lời ghi (9router: mô hình thật phía
    sau combo), không có thì tên trong cấu hình. Không ném lỗi: số đếm chỉ để đo, không được làm mất câu trả lời."""
    try:
        u = read_usage(data)
        model = (data.get('model') or data.get('modelVersion')) if isinstance(data, dict) else None
        model = model[:80] if isinstance(model, str) and model else str(prov.get('model'))
        row = {'goi': 1, 'loi': int(bool(error)), 'khong_ro': int(data is not None and u is None), 'anh': image,
                **(u or dict.fromkeys(TOKEN_KEY, 0)), 'giay': round(seconds, 1)}
        with _register_key:
            for number in _open_number:
                add_counters(number, {**row, 'theo_model': {model: row}})
        token = (f"token vào {u['token_vao']} (nhớ đệm {u['token_nho_dem']}), ra {u['token_ra']}, tổng {u['token_tong']}" if u
                 else 'token không rõ' + ('' if error else ' (câu trả lời không có usage)'))
        _log.info('%s %s: %d ảnh, %.1f s, %s%s', prov.get('name'), model, image, seconds, f'hỏng — {error}, ' if error else '', token)
    except Exception as e:  # noqa: BLE001
        _log.warning('không ghi được số đếm lời gọi model: %s', type(e).__name__)


def _remember_counter():
    """config.LLM_CACHE_PROMPT (PC-8 bước hai, tắt sẵn): câu lệnh cố định thành tin system đặt đầu yêu cầu, tin người dùng chỉ còn
    ảnh — phần đầu giống nhau ở mọi lời gọi cùng câu lệnh nên nhớ đệm được (9router → Claude: cache_control 1 giờ ở khối system cuối;
    OpenAI: tự nhớ đệm phần đầu ≥ 1.024 token). Tắt: câu lệnh và ảnh chung một tin người dùng như cũ."""
    return bool(getattr(config, 'LLM_CACHE_PROMPT', False))


def _call_gemini(prov, b64, key, prompt=None):
    url = f"{prov['base_url'].rstrip('/')}/models/{prov['model']}:generateContent"
    image = {'inline_data': {'mime_type': 'image/jpeg', 'data': b64}}
    if _remember_counter():
        body = {'systemInstruction': {'parts': [{'text': prompt or PROMPT}]}, 'contents': [{'parts': [image]}]}
    else:
        body = {'contents': [{'parts': [{'text': prompt or PROMPT}, image]}]}
    body['generationConfig'] = {'temperature': 0, 'maxOutputTokens': 4096}
    resp = _capped_request(requests.post, url, params={'key': key}, json=body, timeout=_timeout())
    _classify_http(prov['name'], resp)
    try:
        data = resp.json()
    except ValueError:                                  # thân không phải JSON: lỗi phản hồi, không phải lỗi mạng (11/11/2026)
        raise ProviderError(prov['name'], 'phan_hoi_la', resp.text[:200]) from None
    try:
        parts = data['candidates'][0]['content']['parts']
    except (KeyError, IndexError, TypeError):
        raise ProviderError(prov['name'], 'phan_hoi_la', str(data)[:200])
    return '\n'.join(p.get('text', '') for p in parts).strip(), data


def _parse_sse(text):
    """Một số endpoint (9router với model Gemini) trả stream SSE dù không yêu cầu: ghép các delta content lại."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if payload in ('', '[DONE]'):
            continue
        try:
            d = json.loads(payload)
        except ValueError:
            continue
        for ch in d.get('choices', []):
            piece = (ch.get('delta') or {}).get('content') or (ch.get('message') or {}).get('content') or ''
            out.append(piece)
    return ''.join(out)


def _call_openai(prov, b64, key, prompt=None):
    url = f"{prov['base_url'].rstrip('/')}/chat/completions"
    image = {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{b64}', 'detail': 'high'}}
    if _remember_counter():
        tin = [{'role': 'system', 'content': prompt or PROMPT}, {'role': 'user', 'content': [image]}]
    else:
        tin = [{'role': 'user', 'content': [{'type': 'text', 'text': prompt or PROMPT}, image]}]
    body = {'model': prov['model'], 'temperature': 0, 'max_tokens': 4096, 'stream': False, 'messages': tin}
    resp = _capped_request(requests.post, url, headers={'Authorization': f'Bearer {key}'}, json=body, timeout=_timeout())
    _classify_http(prov['name'], resp)
    raw = resp.text
    if raw.lstrip().startswith('data:') or 'text/event-stream' in resp.headers.get('content-type', ''):
        return _parse_sse(raw).strip(), _counter_body(raw)
    try:
        data = resp.json()
        return (data['choices'][0]['message']['content'] or '').strip(), data
    except (ValueError, KeyError, IndexError, TypeError):
        raise ProviderError(prov['name'], 'phan_hoi_la', raw[:200])


CALLERS = {'gemini': _call_gemini, 'openai': _call_openai}


def _send_image(image_path, providers=None, log=None, rotation=0, prompt=None, max_side=None, model=None):
    """Phần gửi của transcribe (chỉ gọi qua transcribe — cổng loại ảnh LLM_SEND_ALLOWED ở cuối file).
    → (text, 'tên:model') hoặc (None, lý do). Thử lần lượt các nhà cung cấp có khóa.
    429/5xx: ngủ RETRY_WAIT rồi thử lại (tài khoản 9router mất đăng nhập — 'tai_khoan_9router' — thì không); hết giờ/lỗi mạng: thử lại đúng MỘT lần ngay với ảnh nhỏ hơn (config.LLM_RETRY_MAX_SIDE)
    rồi chuyển nhà cung cấp — không để một trang treo nhiều phút (đợt 22/10: 3 × 180 s + ngủ = 9,5 phút cho một trang).
    prompt: câu lệnh thay PROMPT (đọc lại dòng viết tay, hỏi hướng trang); max_side: cạnh dài ảnh gửi đi; model: tên model / combo
    9router thay tên trong cấu hình (config.LLM_SMALL_MODEL — model nhỏ cho việc dễ, PC-8 bước hai) — chỉ các nhà cung cấp kind 'openai'
    (9router); nhà cung cấp khác (Gemini gọi thẳng) bị bỏ qua ở lượt này, không còn nhà cung cấp nào → (None, lý do), nơi gọi dùng
    model chính."""
    providers = available_providers(providers)
    if model:
        providers = [{**p, 'model': model} for p in providers if p.get('kind') == 'openai']
        if not providers:
            return None, f'không có nhà cung cấp 9router (kind openai) cho model {model}'
    reasons = []
    if not providers:
        return None, 'Không có khóa API (đặt NINE_ROUTER_API_KEY bằng setx hoặc trong .secrets/khoa_api.env)'
    b64 = _image_payload(image_path, rotation, max_side)
    small = None
    for prov in providers:
        name = prov['name']
        cur, attempt, net_retry = b64, 0, False
        while True:
            t0 = _dong_ho()
            try:
                text, data = CALLERS[prov['kind']](prov, cur, api_key(prov), prompt)
                record_call(prov, _dong_ho() - t0, data, '' if text else 'phan_hoi_rong')
                if not text:
                    raise ProviderError(name, 'phan_hoi_rong')
                return text, f"{name}:{prov['model']}"
            except ProviderError as e:
                if e.kind != 'phan_hoi_rong':          # phản hồi rỗng đã ghi ở trên (kèm số token nếu có)
                    record_call(prov, _dong_ho() - t0, error=_outcome(e))
                reasons.append(str(e))
                if e.kind in ('het_han_muc', 'loi_may_chu') and attempt < len(RETRY_WAIT):
                    time.sleep(RETRY_WAIT[attempt])
                    attempt += 1
                    continue
                break                      # chuyển nhà cung cấp kế tiếp
            except requests.RequestException as e:
                record_call(prov, _dong_ho() - t0, error=_outcome(e))
                reasons.append(f'{name}: mạng {type(e).__name__}' + (' (đã thử lại với ảnh nhỏ)' if net_retry else ''))
                if not net_retry:
                    net_retry = True
                    side = min(int(getattr(config, 'LLM_RETRY_MAX_SIDE', 1400)), int(max_side or 10 ** 6))
                    small = small or _image_payload(image_path, rotation, side)
                    cur = small
                    continue
                break
    if log is not None:
        log.append(reasons)
    return None, ' | '.join(reasons)


try:                                              # BANIN_LLM_RUST=1: gửi / đọc trả lời bằng Rust (scripts/llm_rust.py); tắt (mặc định) thì nguyên hàm
    import llm_rust as _llm_rust
    _send_image, test_model, check_connection = _llm_rust.choose(_send_image, test_model, check_connection)
except ImportError:
    pass


def block_reason(image_type):
    """Cổng loại ảnh (BM-10): '' khi loai_anh có trong config.LLM_SEND_ALLOWED, không thì câu lý do (không ghi loại / loại không được phép)."""
    ok = tuple(getattr(config, 'LLM_SEND_ALLOWED', ()))
    if not image_type:
        return 'chặn gửi model: lời gọi không ghi loại ảnh (loai_anh=)'
    if image_type not in ok:
        return f"chặn gửi model: loại ảnh '{image_type}' không có trong config.LLM_SEND_ALLOWED"
    return ''


def record_block(reason, log=None):
    """Ghi một lần chặn của cổng loại ảnh: cảnh báo logger 'llm_ocr' (chỉ lý do — loại ảnh, không tên tệp / chữ), và vào log nếu có."""
    _log.warning(reason)
    if log is not None:
        log.append([reason])


def transcribe(image_path, providers=None, log=None, rotation=0, prompt=None, max_side=None, model=None, *, image_type=None):
    """→ (text, 'tên:model') hoặc (None, lý do). Như _gui_anh (bản Python hay cầu Rust), nhưng chỉ gửi khi loai_anh — loại ảnh, khóa của
    config.LLM_IMAGE_KIND ('gcn', 'gt', 'don', 'phieu_ke_thua') — có trong config.LLM_SEND_ALLOWED. Không ghi loai_anh hay loại không được phép:
    không gửi gì, ghi một cảnh báo (logger 'llm_ocr': chỉ loại ảnh và lý do, không tên tệp / chữ) rồi trả (None, lý do) như khi model
    không đọc được. Bước 4 kiểm trước ở extract.read_pdf: file loại bị chặn không gọi tới đây, trang ghi trạng thái 'chan' (không tính là
    chưa OCR, OCR mới không gửi lại). Mọi nơi gọi trong mã nguồn ghi loai_anh= (test_llm_duoc_gui)."""
    reason = block_reason(image_type)
    if reason:
        record_block(reason, log)
        return None, reason
    return _send_image(image_path, providers, log, rotation, prompt, max_side, model)
