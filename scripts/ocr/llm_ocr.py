"""
OCR bằng mô hình đa phương thức qua API — chép lại nguyên văn từng trang ảnh.

Chính sách: người dùng xác nhận ngày 22/10/2026 cho phép gửi ảnh GCN/CCCD lên dịch vụ ngoài. Trước đó dự án
chỉ OCR cục bộ. Khóa API lấy từ biến môi trường, không ghi vào code/log.

Nhà cung cấp cấu hình trong config.LLM_PROVIDERS (danh sách dict, thứ tự ưu tiên). Hai kiểu endpoint:
- kind='openai': mọi endpoint tương thích OpenAI (/chat/completions) — 9router cục bộ, api.openai.com, ...
- kind='gemini': API Google generativelanguage trực tiếp.
Nhà cung cấp nào lỗi quota/hết hạn mức/5xx thì chuyển sang mục kế tiếp; tất cả lỗi → trả None để nơi gọi dùng Tesseract.

Cách dùng: transcribe(image_path) → (text, 'tên-nhà-cung-cấp:model') hoặc (None, lý do).
"""

import base64
import io
import json
import os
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
    để từ chối ngay thay vì nhận hồ sơ rồi ghi trang "chưa OCR" vào phiên chung."""
    provs = available_providers() if providers is None else providers           # providers: đã lọc (có khóa)
    if not provs:
        return False, 'chưa có khóa ' + ' / '.join(dict.fromkeys(e for p in config.LLM_PROVIDERS for e in p.get('key_env', [])))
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


def _classify_http(name, resp):
    code = resp.status_code
    body = resp.text[:300]
    if code in (401, 403):
        raise ProviderError(name, 'khong_duoc_phep', f'HTTP {code}: khóa API sai hoặc không có quyền')
    low = body.lower()
    if code == 429 or 'RESOURCE_EXHAUSTED' in body or 'insufficient_quota' in body or 'rate limit' in low \
            or 'reached the limit' in low or 'quota' in low:
        raise ProviderError(name, 'het_han_muc', f'HTTP {code}: {body[:120]}')
    if code >= 500:
        raise ProviderError(name, 'loi_may_chu', f'HTTP {code}')
    if code != 200:
        raise ProviderError(name, 'loi_khac', f'HTTP {code}: {body}')


def _call_gemini(prov, b64, key, prompt=None):
    url = f"{prov['base_url'].rstrip('/')}/models/{prov['model']}:generateContent"
    body = {'contents': [{'parts': [{'text': prompt or PROMPT}, {'inline_data': {'mime_type': 'image/jpeg', 'data': b64}}]}],
            'generationConfig': {'temperature': 0, 'maxOutputTokens': 4096}}
    resp = requests.post(url, params={'key': key}, json=body, timeout=_timeout())
    _classify_http(prov['name'], resp)
    data = resp.json()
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
    429/5xx: ngủ RETRY_WAIT rồi thử lại; hết giờ/lỗi mạng: thử lại đúng MỘT lần ngay với ảnh nhỏ hơn (config.LLM_RETRY_MAX_SIDE)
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
