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

Cách dùng: transcribe(image_path) → (text, 'tên-nhà-cung-cấp:model') hoặc (None, lý do).

BANIN_LLM_RUST=1: transcribe / thu_model / kiem_ket_noi gửi và đọc trả lời bằng bản Rust (rust/crates/llm_ocr, scripts/llm_rust.py —
bọc ở cuối file); tắt (mặc định) thì nguyên các hàm dưới.
"""

import base64
import io
import json
import os
import re
import time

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
PROMPT_GOC = ('Ảnh này là một trang giấy tờ. Chữ trên ảnh đang nằm theo hướng nào? Trả lời đúng MỘT số: 0 nếu chữ đọc được '
              'bình thường, 90 nếu phải xoay ảnh 90 độ ngược chiều kim đồng hồ để đọc, 270 nếu phải xoay 90 độ theo chiều kim '
              'đồng hồ, 180 nếu ảnh lộn ngược. Chỉ trả lời số.')
# Lượt đọc lại dòng viết tay trên GCN (config.LLM_DOC_LAI_VIET_TAY): chỉ hai dòng, từng ký tự, không đoán
PROMPT_VIET_TAY = ('Ảnh là một trang Giấy chứng nhận quyền sử dụng đất. Chỉ chép lại đúng hai dòng sau nếu có trên ảnh, từng ký tự '
                   'kể cả phần viết tay, không đoán, không thêm gì khác: (1) dòng "<địa danh>, ngày ... tháng ... năm ..." (dòng ngày ký, '
                   'ngày/tháng/năm có thể viết tay); (2) dòng "Số vào sổ cấp GCN: ..." hoặc "Vào sổ cấp giấy chứng nhận ... Số ...". '
                   'Ký tự nào không chắc ghi [không đọc được]. Mỗi dòng một dòng kết quả, không có gì khác.')

RETRY_WAIT = (5, 15)            # giây, thử lại khi 429/5xx trước khi chuyển nhà cung cấp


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


def kiem_ket_noi(providers=None, timeout=3):
    """Máy này gọi được model OCR không: có khóa và endpoint trả lời GET <base_url>/models (9router liệt kê model) trong timeout giây,
    không gửi ảnh → (True, 'tên (model @ base_url)') hoặc (False, lý do). OCR chỉ chạy ở máy có 9router (28/10/2026): máy khác dùng
    để từ chối ngay thay vì nhận hồ sơ rồi ghi trang "chưa OCR" vào phiên chung. CHỈ là kiểm kết nối: 9router liệt kê model cả khi
    tài khoản phía sau combo mất đăng nhập — Bước 4 tự gửi một yêu cầu thử (thu_model) trước khi tiếp nhận / OCR."""
    provs = available_providers() if providers is None else providers           # providers: đã lọc (có khóa)
    if not provs:
        return False, 'chưa có khóa ' + ' / '.join(dict.fromkeys([e for p in config.LLM_PROVIDERS for e in p.get('key_env', [])]))
    ly_do = []
    for p in provs:
        url = f"{p['base_url'].rstrip('/')}/models"
        try:
            if p.get('kind') == 'gemini':
                r = requests.get(url, params={'key': api_key(p)}, timeout=timeout)
            else:
                r = requests.get(url, headers={'Authorization': f'Bearer {api_key(p)}'}, timeout=timeout)
        except requests.RequestException:
            ly_do.append(f'không kết nối được {p["base_url"]}')
            continue
        if r.status_code == 200:
            return True, f"{p['name']} ({p['model']} @ {p['base_url']})"
        ly_do.append(f'{p["base_url"]} trả HTTP {r.status_code}' + (' — khóa sai hoặc không có quyền' if r.status_code in (401, 403) else ''))
    return False, '; '.join(ly_do)


def is_quota_error(err):
    """Trang không OCR được vì nhà cung cấp LLM báo hết hạn mức (429/quota) — cần báo người vận hành."""
    return 'het_han_muc' in (err or '')


def is_timeout_error(err):
    """Trang không OCR được vì hết giờ chờ / lỗi mạng (đã thử lại một lần với ảnh nhỏ)."""
    return 'mạng' in (err or '')


# Nguyên nhân trang chưa OCR — log Bước 4 gom theo đó (dòng ✗ mỗi hồ sơ, cảnh báo lỗi dồn dập, câu tổng kết; 31/10/2026)
NGUYEN_NHAN = {'het_han_muc': '9router hết hạn mức', 'tai_khoan_9router': 'tài khoản trong 9router mất đăng nhập',
               'khoa_sai': 'khóa API sai / không có quyền', 'may_chu': '9router lỗi máy chủ (HTTP 5xx)',
               'het_gio': 'hết giờ chờ / lỗi mạng', 'khac': 'lỗi khác'}
QUA_TAI = ('may_chu', 'het_gio')                                       # họ lỗi "9router lỗi / quá tải"
LOI_DUNG_SOM = ('tai_khoan_9router', 'khong_duoc_phep', 'het_han_muc')  # yêu cầu thử (thu_model) gặp các loại này: Bước 4 không chạy


def nguyen_nhan(err):
    """Lỗi của một trang chưa OCR (chuỗi "LLM không đọc được: a | b …" ghép các lần thử) → khóa NGUYEN_NHAN. Ưu tiên hạn mức (như
    is_quota_error / thống kê trang_het_han_muc), rồi tài khoản 9router, khóa sai, máy chủ 5xx, hết giờ chờ; không khớp → 'khac'."""
    e = err or ''
    if is_quota_error(e):
        return 'het_han_muc'
    for khoa, dau in (('tai_khoan_9router', 'tai_khoan_9router'), ('khoa_sai', 'khong_duoc_phep'), ('may_chu', 'loi_may_chu')):
        if dau in e:
            return khoa
    return 'het_gio' if is_timeout_error(e) else 'khac'


def mo_ta_nguyen_nhan(khoa, loi=()):
    """Nhãn gọn của một nguyên nhân cho log, chi tiết lấy từ các chuỗi lỗi loi của trang loại đó: mã HTTP (máy chủ), tài khoản trong
    combo (9router), câu lỗi đầu (khác) — không cắt giữa chữ."""
    if khoa == 'may_chu':
        ma = sorted({m for e in loi for m in re.findall(r'loi_may_chu HTTP (\d{3})', e)})
        return f'9router lỗi máy chủ HTTP {"/".join(ma)}' if ma else NGUYEN_NHAN[khoa]
    if khoa == 'tai_khoan_9router':
        tk = next((m.group(1) for e in loi if (m := re.search(r'tài khoản (\S+/\S+) trong 9router', e))), '')
        return f'tài khoản {tk} trong 9router mất đăng nhập' if tk else NGUYEN_NHAN[khoa]
    if khoa == 'khac' and loi:
        dau = re.sub(r'^LLM không đọc được(, dùng Tesseract)?: ', '', loi[0]).split(' | ')[0]
        return f'lỗi khác: {_gon(dau, 70)}' if dau.strip() else NGUYEN_NHAN[khoa]
    return NGUYEN_NHAN.get(khoa, khoa)


PROMPT_THU = 'Trả lời đúng một chữ: OK'


def thu_model(providers=None, timeout=30):
    """Một yêu cầu thử RẤT NHỎ tới model OCR (chỉ chữ PROMPT_THU, không ảnh / dữ liệu cá nhân, max_tokens nhỏ, không ngủ thử lại) —
    Bước 4 gọi trước khi tiếp nhận / OCR hồ sơ nào: kiem_ket_noi chỉ GET /models nên 9router trả lời "đạt" cả khi tài khoản phía sau
    combo mất đăng nhập (31/10/2026: mọi trang HTTP 503 suốt phiên). Thử lần lượt các nhà cung cấp có khóa.
    → (True, '', tên nhà cung cấp trả lời được) hoặc (False, loại lỗi của nhà cung cấp đầu — 'tai_khoan_9router' | 'khong_duoc_phep' |
    'het_han_muc' | 'loi_may_chu' | 'loi_khac' | 'mang' | 'khong_khoa', lý do)."""
    provs = available_providers() if providers is None else providers
    if not provs:
        return False, 'khong_khoa', 'chưa có khóa API'
    dau = None
    for p in provs:
        try:
            if p.get('kind') == 'gemini':
                r = requests.post(f"{p['base_url'].rstrip('/')}/models/{p['model']}:generateContent", params={'key': api_key(p)},
                                  json={'contents': [{'parts': [{'text': PROMPT_THU}]}], 'generationConfig': {'maxOutputTokens': 16}},
                                  timeout=timeout)
            else:
                r = requests.post(f"{p['base_url'].rstrip('/')}/chat/completions", headers={'Authorization': f'Bearer {api_key(p)}'},
                                  json={'model': p['model'], 'max_tokens': 16, 'stream': False,
                                        'messages': [{'role': 'user', 'content': PROMPT_THU}]}, timeout=timeout)
            _classify_http(p['name'], r)
            return True, '', p['name']
        except ProviderError as e:
            dau = dau or (e.kind, str(e))
        except requests.RequestException as e:
            dau = dau or ('mang', f'{p["name"]}: mạng {type(e).__name__}')
    return (False, *dau)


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
RE_LOI_XAC_THUC = re.compile(r'\[40[13]\]|invalidated oauth token|unauthori[sz]ed|invalid_api_key|token (?:has )?expired|expired token'
                             r'|no active credentials',          # tài khoản bị gỡ khỏi 9router: "No active credentials for provider: codex"
                             re.IGNORECASE)
RE_MODEL_9ROUTER = re.compile(r'^\s*\[([^\]\s]+/[^\]\s]+)\]')         # "[codex/gpt-5.6-sol] …" — tài khoản/model trong combo
RE_THONG_DIEP = re.compile(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)"')


def _gon(s, n=160):
    """Gộp khoảng trắng, cắt ở ranh giới từ (không cắt giữa chữ) — câu lỗi vào log."""
    s = ' '.join(str(s or '').split())
    if len(s) <= n:
        return s
    return s[:n].rsplit(' ', 1)[0].rstrip(' ,;:.') + '…'


def thong_diep_loi(body):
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
    m = RE_MODEL_9ROUTER.match(msg)
    trong = RE_THONG_DIEP.findall(msg)
    if trong:
        try:
            msg = json.loads(f'"{trong[-1]}"')        # bỏ thoát \" \n của chuỗi JSON
        except ValueError:
            msg = trong[-1]
    return _gon(msg), (m.group(1) if m else '')


def _classify_http(name, resp):
    code = resp.status_code
    body = resp.text[:2000]
    if code in (401, 403):
        raise ProviderError(name, 'khong_duoc_phep', f'HTTP {code}: khóa API sai hoặc không có quyền')
    if code == 200:
        return
    msg, tk = thong_diep_loi(body)
    if RE_LOI_XAC_THUC.search(body):                 # trước hạn mức: không ngủ thử lại (transcribe chỉ thử lại het_han_muc / loi_may_chu)
        raise ProviderError(name, 'tai_khoan_9router', f'HTTP {code}: tài khoản {tk or "phía sau combo"} trong 9router mất đăng nhập'
                                                      f' ({_gon(msg, 90)}) — mở dashboard 9router đăng nhập lại tài khoản đó')
    low = body.lower()
    if code == 429 or 'RESOURCE_EXHAUSTED' in body or 'insufficient_quota' in body or 'rate limit' in low \
            or 'reached the limit' in low or 'quota' in low:
        raise ProviderError(name, 'het_han_muc', f'HTTP {code}: {body[:120]}')
    if code >= 500:
        raise ProviderError(name, 'loi_may_chu', f'HTTP {code}' + (f': {msg}' if msg else ''))
    raise ProviderError(name, 'loi_khac', f'HTTP {code}: {body[:300]}')


def _call_gemini(prov, b64, key, prompt=None):
    url = f"{prov['base_url'].rstrip('/')}/models/{prov['model']}:generateContent"
    body = {'contents': [{'parts': [{'text': prompt or PROMPT}, {'inline_data': {'mime_type': 'image/jpeg', 'data': b64}}]}],
            'generationConfig': {'temperature': 0, 'maxOutputTokens': 4096}}
    resp = requests.post(url, params={'key': key}, json=body, timeout=_timeout())
    _classify_http(prov['name'], resp)
    try:
        data = resp.json()
    except ValueError:                                  # thân không phải JSON: lỗi phản hồi, không phải lỗi mạng (11/11/2026)
        raise ProviderError(prov['name'], 'phan_hoi_la', resp.text[:200]) from None
    try:
        parts = data['candidates'][0]['content']['parts']
    except (KeyError, IndexError, TypeError):
        raise ProviderError(prov['name'], 'phan_hoi_la', str(data)[:200])
    return '\n'.join(p.get('text', '') for p in parts).strip()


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
    body = {'model': prov['model'], 'temperature': 0, 'max_tokens': 4096, 'stream': False,
            'messages': [{'role': 'user', 'content': [
                {'type': 'text', 'text': prompt or PROMPT},
                {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{b64}', 'detail': 'high'}}]}]}
    resp = requests.post(url, headers={'Authorization': f'Bearer {key}'}, json=body, timeout=_timeout())
    _classify_http(prov['name'], resp)
    raw = resp.text
    if raw.lstrip().startswith('data:') or 'text/event-stream' in resp.headers.get('content-type', ''):
        return _parse_sse(raw).strip()
    try:
        data = resp.json()
        return (data['choices'][0]['message']['content'] or '').strip()
    except (ValueError, KeyError, IndexError, TypeError):
        raise ProviderError(prov['name'], 'phan_hoi_la', raw[:200])


CALLERS = {'gemini': _call_gemini, 'openai': _call_openai}


def transcribe(image_path, providers=None, log=None, rotation=0, prompt=None, max_side=None):
    """→ (text, 'tên:model') hoặc (None, lý do). Thử lần lượt các nhà cung cấp có khóa.
    429/5xx: ngủ RETRY_WAIT rồi thử lại (tài khoản 9router mất đăng nhập — 'tai_khoan_9router' — thì không); hết giờ/lỗi mạng: thử lại đúng MỘT lần ngay với ảnh nhỏ hơn (config.LLM_RETRY_MAX_SIDE)
    rồi chuyển nhà cung cấp — không để một trang treo nhiều phút (đợt 22/10: 3 × 180 s + ngủ = 9,5 phút cho một trang).
    prompt: câu lệnh thay PROMPT (đọc lại dòng viết tay, hỏi hướng trang); max_side: cạnh dài ảnh gửi đi."""
    providers = available_providers(providers)
    reasons = []
    if not providers:
        return None, 'Không có khóa API (đặt NINE_ROUTER_API_KEY bằng setx hoặc trong .secrets/khoa_api.env)'
    b64 = _image_payload(image_path, rotation, max_side)
    small = None
    for prov in providers:
        name = prov['name']
        cur, attempt, net_retry = b64, 0, False
        while True:
            try:
                text = CALLERS[prov['kind']](prov, cur, api_key(prov), prompt)
                if not text:
                    raise ProviderError(name, 'phan_hoi_rong')
                return text, f"{name}:{prov['model']}"
            except ProviderError as e:
                reasons.append(str(e))
                if e.kind in ('het_han_muc', 'loi_may_chu') and attempt < len(RETRY_WAIT):
                    time.sleep(RETRY_WAIT[attempt])
                    attempt += 1
                    continue
                break                      # chuyển nhà cung cấp kế tiếp
            except requests.RequestException as e:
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
    transcribe, thu_model, kiem_ket_noi = _llm_rust.chon(transcribe, thu_model, kiem_ket_noi)
except ImportError:
    pass
