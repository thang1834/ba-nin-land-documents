"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/llm_ocr) cho OCR bằng LLM — `ocr/llm_ocr.py`: `transcribe`,
`test_model`, `check_connection` (dựng yêu cầu, gửi, đọc trả lời JSON / SSE, phân loại lỗi, thử lại, chuyển nhà cung cấp) — docs/
ke-hoach-rust.md GĐ5.

Biến môi trường BANIN_LLM_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust. Bản Python làm khi: không có module / module cũ; không nhà cung cấp nào có khóa; config.LLM_NHO_DEM_PROMPT
                  bật (transcribe — cầu chưa đưa cờ câu lệnh thành tin system); base_url không phải http://
                  (bản Rust không có TLS — 9router ở http://127.0.0.1); kind / tên / tham số lạ; bản Rust báo KhongChac (phản hồi dạng
                  bản Python ném lỗi không bắt, bảng mã lạ / thân không Content-Type, thân nén, JSON có NaN… — yêu cầu khi đó được gửi
                  lại bằng bản Python)
Không có chế độ so: mỗi lượt là một yêu cầu thật tới 9router (tốn hạn mức). Hai bản so trên trả lời ghi sẵn: tests/test_llm_rust.py.

Ảnh gửi đi vẫn do Pillow dựng (`_image_payload`, bản Rust gọi lại khi cần — ảnh nhỏ chỉ dựng khi thử lại sau lỗi mạng), khóa vẫn đọc
bằng `api_key` (biến môi trường; .secrets/khoa_api.env nạp ở config.py), ngủ thử lại qua `time.sleep` của llm_ocr. Log chỉ ghi tên
lớp lỗi — không khóa, không ảnh, không chữ.
"""

import logging
import os
from functools import wraps
from time import monotonic

import loi_rust

ENV_NAME = 'BANIN_LLM_RUST'
MODE = os.environ.get(ENV_NAME, '').strip().lower()
_log = logging.getLogger('loi_rust')


def _rust_providers(provider_list, namespace, for_transcribe):
    """Nhà cung cấp → bộ (name, kind, base_url, model, khóa) cho bản Rust; None khi để bản Python. doc: transcribe (kind phải là
    'openai' / 'gemini' — bản Python KeyError ở CALLERS); thu_model / kiem_ket_noi coi kind khác 'gemini' là endpoint OpenAI."""
    rows = []
    for p in provider_list:
        if not isinstance(p, dict):
            return None
        name, kind, base_url, model = p.get('name'), p.get('kind'), p.get('base_url'), p.get('model')
        if not all(isinstance(x, str) for x in (name, base_url, model)) or not base_url.lower().startswith('http://'):
            return None
        if for_transcribe and kind not in ('openai', 'gemini'):
            return None
        api_key_value = namespace['api_key'](p)
        if api_key_value is not None and not isinstance(api_key_value, str):
            return None
        rows.append((name, kind if for_transcribe else ('gemini' if kind == 'gemini' else 'openai'), base_url, model, api_key_value))
    return rows


def chon(transcribe, test_model, check_connection, m=None, mode=None):
    """Bọc ba hàm của llm_ocr. Chế độ 0 / không có module: trả nguyên hàm. Tên trong module llm_ocr (available_providers, api_key,
    _image_payload, config, RETRY_WAIT, time…) tra lúc gọi nên thấy cả chỗ vá của test."""
    mode = mode or MODE
    if mode != '1':
        return transcribe, test_model, check_connection
    m = m or loi_rust.nap()
    if m is None or not hasattr(m, 'llm_doc_trang'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có OCR bằng LLM: dùng bản Python')
        return transcribe, test_model, check_connection
    namespace = transcribe.__globals__
    # TypeError / OverflowError: tham số bản Rust không nhận (max_side số thực / âm…) — bản Python làm (và báo lỗi của nó nếu có)
    fallback_errors = (m.KhongChac, TypeError, OverflowError)

    def _warn_fallback(name, e):
        _log.warning('%s bản Rust không chắc, dùng bản Python: %s', name, type(e).__name__)

    @wraps(transcribe)
    def wrapped_transcribe(image_path, providers=None, log=None, rotation=0, prompt=None, max_side=None, model=None):
        provider_list = namespace['available_providers'](providers)
        if model:                                   # config.LLM_MODEL_NHO: như transcribe, chỉ nhà cung cấp kind 'openai' (9router), đổi tên model
            provider_list = [{**p, 'model': model} for p in provider_list if isinstance(p, dict) and p.get('kind') == 'openai']
        # config.LLM_NHO_DEM_PROMPT (câu lệnh thành tin system): cầu Rust chưa đưa cờ này → bản Python làm
        rust_providers = _rust_providers(provider_list, namespace, True) if provider_list and not getattr(namespace['config'], 'LLM_NHO_DEM_PROMPT', False) else None
        if not rust_providers:
            return transcribe(image_path, providers, log, rotation, prompt, max_side, model)
        t0 = monotonic()
        try:
            text, reason, detail = m.llm_doc_trang(
                rust_providers, lambda side: namespace['_image_payload'](image_path, rotation, side), lambda s: namespace['time'].sleep(s), prompt, max_side,
                namespace['_timeout'](), int(getattr(namespace['config'], 'LLM_RETRY_MAX_SIDE', 1400)), list(namespace['RETRY_WAIT']))
        except fallback_errors as e:
            _warn_fallback('transcribe', e)
            return transcribe(image_path, providers, log, rotation, prompt, max_side, model)
        # Số đếm lời gọi (llm_ocr.record_call): bản Rust chưa trả khối usage và số lần thử lại → mỗi lượt đọc ghi MỘT lời gọi, số token
        # "không rõ" (đọc được) hoặc lỗi — không đoán
        p = next((x for x in provider_list if f"{x['name']}:{x['model']}" == reason), provider_list[0])
        namespace['record_call'](p, monotonic() - t0, None if text is None else {}, 'khong_doc_duoc' if text is None else '')
        if text is not None:
            return text, reason
        if log is not None:
            log.append(detail)
        return None, reason

    @wraps(test_model)
    def wrapped_test_model(providers=None, timeout=30):
        provider_list = namespace['available_providers']() if providers is None else providers
        rust_providers = _rust_providers(provider_list, namespace, False) if provider_list else None
        if not rust_providers:
            return test_model(providers, timeout)
        try:
            ok, error_kind, reason = m.llm_thu_model(rust_providers, timeout)
        except fallback_errors as e:
            _warn_fallback('thu_model', e)
            return test_model(providers, timeout)
        return (True, '', reason) if ok else (False, error_kind, reason)

    @wraps(check_connection)
    def wrapped_check_connection(providers=None, timeout=3):
        provider_list = namespace['available_providers']() if providers is None else providers
        rust_providers = _rust_providers(provider_list, namespace, False) if provider_list else None
        if not rust_providers:
            return check_connection(providers, timeout)
        try:
            return m.llm_kiem_ket_noi(rust_providers, timeout)
        except fallback_errors as e:
            _warn_fallback('kiem_ket_noi', e)
            return check_connection(providers, timeout)

    return wrapped_transcribe, wrapped_test_model, wrapped_check_connection
