"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/llm_ocr) cho OCR bằng LLM — `ocr/llm_ocr.py`: `transcribe`,
`thu_model`, `kiem_ket_noi` (dựng yêu cầu, gửi, đọc trả lời JSON / SSE, phân loại lỗi, thử lại, chuyển nhà cung cấp) — docs/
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

BIEN = 'BANIN_LLM_RUST'
CHE_DO = os.environ.get(BIEN, '').strip().lower()
_log = logging.getLogger('loi_rust')


def _nha(ds, ns, doc):
    """Nhà cung cấp → bộ (name, kind, base_url, model, khóa) cho bản Rust; None khi để bản Python. doc: transcribe (kind phải là
    'openai' / 'gemini' — bản Python KeyError ở CALLERS); thu_model / kiem_ket_noi coi kind khác 'gemini' là endpoint OpenAI."""
    ra = []
    for p in ds:
        if not isinstance(p, dict):
            return None
        ten, kind, goc, model = p.get('name'), p.get('kind'), p.get('base_url'), p.get('model')
        if not all(isinstance(x, str) for x in (ten, goc, model)) or not goc.lower().startswith('http://'):
            return None
        if doc and kind not in ('openai', 'gemini'):
            return None
        khoa = ns['api_key'](p)
        if khoa is not None and not isinstance(khoa, str):
            return None
        ra.append((ten, kind if doc else ('gemini' if kind == 'gemini' else 'openai'), goc, model, khoa))
    return ra


def chon(transcribe, thu_model, kiem_ket_noi, m=None, che_do=None):
    """Bọc ba hàm của llm_ocr. Chế độ 0 / không có module: trả nguyên hàm. Tên trong module llm_ocr (available_providers, api_key,
    _image_payload, config, RETRY_WAIT, time…) tra lúc gọi nên thấy cả chỗ vá của test."""
    che_do = che_do or CHE_DO
    if che_do != '1':
        return transcribe, thu_model, kiem_ket_noi
    m = m or loi_rust.nap()
    if m is None or not hasattr(m, 'llm_doc_trang'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có OCR bằng LLM: dùng bản Python')
        return transcribe, thu_model, kiem_ket_noi
    ns = transcribe.__globals__
    # TypeError / OverflowError: tham số bản Rust không nhận (max_side số thực / âm…) — bản Python làm (và báo lỗi của nó nếu có)
    nhuong = (m.KhongChac, TypeError, OverflowError)

    def bao(ten, e):
        _log.warning('%s bản Rust không chắc, dùng bản Python: %s', ten, type(e).__name__)

    @wraps(transcribe)
    def tr(image_path, providers=None, log=None, rotation=0, prompt=None, max_side=None, model=None):
        ds = ns['available_providers'](providers)
        if model:                                   # config.LLM_MODEL_NHO: như transcribe, chỉ nhà cung cấp kind 'openai' (9router), đổi tên model
            ds = [{**p, 'model': model} for p in ds if isinstance(p, dict) and p.get('kind') == 'openai']
        # config.LLM_NHO_DEM_PROMPT (câu lệnh thành tin system): cầu Rust chưa đưa cờ này → bản Python làm
        nha = _nha(ds, ns, True) if ds and not getattr(ns['config'], 'LLM_NHO_DEM_PROMPT', False) else None
        if not nha:
            return transcribe(image_path, providers, log, rotation, prompt, max_side, model)
        t0 = monotonic()
        try:
            chu, ly_do, cac = m.llm_doc_trang(
                nha, lambda canh: ns['_image_payload'](image_path, rotation, canh), lambda s: ns['time'].sleep(s), prompt, max_side,
                ns['_timeout'](), int(getattr(ns['config'], 'LLM_RETRY_MAX_SIDE', 1400)), list(ns['RETRY_WAIT']))
        except nhuong as e:
            bao('transcribe', e)
            return transcribe(image_path, providers, log, rotation, prompt, max_side, model)
        # Số đếm lời gọi (llm_ocr.ghi_goi): bản Rust chưa trả khối usage và số lần thử lại → mỗi lượt đọc ghi MỘT lời gọi, số token
        # "không rõ" (đọc được) hoặc lỗi — không đoán
        p = next((x for x in ds if f"{x['name']}:{x['model']}" == ly_do), ds[0])
        ns['ghi_goi'](p, monotonic() - t0, None if chu is None else {}, 'khong_doc_duoc' if chu is None else '')
        if chu is not None:
            return chu, ly_do
        if log is not None:
            log.append(cac)
        return None, ly_do

    @wraps(thu_model)
    def thu(providers=None, timeout=30):
        provs = ns['available_providers']() if providers is None else providers
        nha = _nha(provs, ns, False) if provs else None
        if not nha:
            return thu_model(providers, timeout)
        try:
            dat, loai, ly_do = m.llm_thu_model(nha, timeout)
        except nhuong as e:
            bao('thu_model', e)
            return thu_model(providers, timeout)
        return (True, '', ly_do) if dat else (False, loai, ly_do)

    @wraps(kiem_ket_noi)
    def kiem(providers=None, timeout=3):
        provs = ns['available_providers']() if providers is None else providers
        nha = _nha(provs, ns, False) if provs else None
        if not nha:
            return kiem_ket_noi(providers, timeout)
        try:
            return m.llm_kiem_ket_noi(nha, timeout)
        except nhuong as e:
            bao('kiem_ket_noi', e)
            return kiem_ket_noi(providers, timeout)

    return tr, thu, kiem
