"""Số đếm lời gọi model OCR (kế hoạch cải thiện PC-8 bước một, 28/11/2026 — chỉ đo): llm_ocr đọc khối usage của câu trả lời (thiếu thì
"không rõ"), ghi một dòng INFO mỗi lời gọi và cộng vào sổ đang mở; Bước 4 ghi số của từng hồ sơ vào JSON hồ sơ, tổng lượt vào
tong_ket.json / lan_chay và một dòng trong log — gộp đúng qua tiến trình con, hồ sơ ném lỗi giữa chừng vẫn được cộng. Model giả
(tests/llm_gia.py), PDF trắng, không gọi 9router thật."""

import concurrent.futures
import json
import logging
import pickle
from datetime import datetime

import pytest
from PIL import Image

import config
import llm_rust
from conftest import load_script
from llm_gia import KHOA_ENV, khong_llm, llm_gia  # noqa: F401 (fixture)
from ocr import ingest, llm_ocr
from test_ocr_ddk import PHIEN as PHIEN_DDK
from test_ocr_ddk import THON as THON_DDK
from test_ocr_ddk import _chay as _chay_ddk
from test_ocr_ddk import _pdf as _pdf_ddk
from test_ocr_ddk import dia_ban_ddk  # noqa: F401 (fixture)
from test_ocr_theo_don_vi import P

USAGE = {'prompt_tokens': 1000, 'completion_tokens': 200, 'total_tokens': 1200, 'prompt_tokens_details': {'cached_tokens': 300}}
MOT = {'goi': 1, 'loi': 0, 'khong_ro': 0, 'anh': 1, 'token_vao': 1000, 'token_ra': 200, 'token_tong': 1200, 'token_nho_dem': 300}


def _nhan(n, **khac):
    """Sổ mong đợi của n lời gọi có USAGE (trừ 'giay' / 'theo_model'), khác: khóa ghi đè."""
    return {**{k: v * n for k, v in MOT.items()}, **khac}


def _so_sanh(so, mong, model=None):
    assert {k: v for k, v in so.items() if k not in ('giay', 'theo_model')} == mong, so
    assert isinstance(so['giay'], (int, float)) and so['giay'] >= 0
    if model:
        assert list(so['theo_model']) == [model] and {k: v for k, v in so['theo_model'][model].items() if k != 'giay'} == mong, so


@pytest.fixture
def b4(monkeypatch):
    m = load_script('4_ocr_processor.py')
    monkeypatch.setattr(m.toa_do, 'has_rapidocr', lambda: False)        # không tính tọa độ ô (RapidOCR) trong test đếm token
    return m


@pytest.fixture
def anh(tmp_path):
    p = tmp_path / 'trang.png'
    Image.new('RGB', (40, 40), 'white').save(p)
    return p


def _docs(goc, ma):
    """Hồ sơ giả: <goc>/<ma>/<ma> - GCN.pdf + <ma> - GT.pdf, mỗi file một trang trắng (không lớp chữ → gửi model)."""
    (goc / ma).mkdir(parents=True, exist_ok=True)
    docs = {}
    for loai in ('GCN', 'GT'):
        ten = f'{ma} - {loai}.pdf'
        (goc / ma / ten).write_bytes(P(f'{ma}{loai}'))
        docs[loai] = [ingest.ManifestEntry(ten_file=ten, duong_dan=f'{ma}/{ten}', ma_ho_so=ma, loai=loai, trang_thai='ok', sha256='x', so_trang=1)]
    return docs


# ================================================================ lớp gọi chung (llm_ocr)
def test_doc_usage_theo_tung_nha_cung_cap():
    assert llm_ocr.read_usage({'usage': USAGE}) == {'token_vao': 1000, 'token_ra': 200, 'token_tong': 1200, 'token_nho_dem': 300}
    assert llm_ocr.read_usage({'usage': {'input_tokens': 7, 'output_tokens': 3, 'cache_read_input_tokens': 5}}) == {
        'token_vao': 7, 'token_ra': 3, 'token_tong': 10, 'token_nho_dem': 5}                        # kiểu Anthropic, không có total
    assert llm_ocr.read_usage({'usageMetadata': {'promptTokenCount': 9, 'candidatesTokenCount': 1, 'totalTokenCount': 12,
                                                'cachedContentTokenCount': 4}}) == {
        'token_vao': 9, 'token_ra': 1, 'token_tong': 12, 'token_nho_dem': 4}                        # Gemini
    assert llm_ocr.read_usage({'usage': {'prompt_tokens': 5, 'completion_tokens': 'x', 'prompt_tokens_details': None}}) == {
        'token_vao': 5, 'token_ra': 0, 'token_tong': 5, 'token_nho_dem': 0}                         # trường thiếu / kiểu lạ → 0
    for la in (None, [], 'x', {}, {'usage': None}, {'usage': 'x'}, {'usage': {}}, {'usage': {'prompt_tokens': 0, 'total_tokens': 0}},
               {'usage': {'prompt_tokens': -4, 'completion_tokens': True, 'total_tokens': 1.5}}):
        assert llm_ocr.read_usage(la) is None, la                                                    # không có số nào dùng được: "không rõ"


def test_than_dem_stream_sse_va_than_la():
    sse = ('data: {"choices": [{"delta": {"content": "chữ"}}], "model": "m-that"}\n\n'
           'data: {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 2, "total_tokens": 13}}\n\ndata: [DONE]\n')
    assert llm_ocr.read_usage(llm_ocr._counter_body(sse))['token_tong'] == 13 and llm_ocr._counter_body(sse)['model'] == 'm-that'
    assert llm_ocr._counter_body('không phải JSON') == {} and llm_ocr._counter_body('[1]') == {} and llm_ocr._counter_body('') == {}


def test_transcribe_cong_usage_vao_so_va_mot_dong_info(llm_gia, anh, caplog):
    caplog.set_level(logging.INFO, logger='llm_ocr')
    llm_gia.tra('HỌ TÊN GIẢ NGUYỄN VĂN A')
    llm_gia.them = {'usage': USAGE, 'model': 'mo-hinh-that'}
    with llm_ocr.call_counter() as so:
        assert llm_ocr.transcribe(anh, prompt='CÂU LỆNH RIÊNG', image_type='gcn') == ('HỌ TÊN GIẢ NGUYỄN VĂN A', 'gia:gia')
        assert llm_ocr.transcribe(anh, image_type='gcn')[0]
    _so_sanh(so, _nhan(2), 'mo-hinh-that')
    dong = [r.getMessage() for r in caplog.records if r.name == 'llm_ocr']
    assert len(dong) == 2 and all(r.levelno == logging.INFO for r in caplog.records if r.name == 'llm_ocr')
    assert 'gia mo-hinh-that: 1 ảnh' in dong[0] and 'token vào 1000 (nhớ đệm 300), ra 200, tổng 1200' in dong[0], dong
    assert not any(x in d for d in dong for x in ('NGUYỄN', 'CÂU LỆNH', 'khoa-gia', 'chép'))       # chỉ số đếm: không câu lệnh / chữ / khóa
    with llm_ocr.call_counter() as sau:                                                                   # sổ đã đóng không nhận lời gọi sau
        pass
    assert sau == {} and so['goi'] == 2


def test_nho_dem_prompt_tin_system(llm_gia, anh, monkeypatch):
    """PC-8 bước hai (29/11/2026, cờ tắt sẵn): config.LLM_CACHE_PROMPT — câu lệnh thành tin system đặt đầu yêu cầu, tin người dùng chỉ
    còn ảnh (9router gắn nhớ đệm vào khối system khi chuyển sang Claude); tắt → câu lệnh và ảnh chung một tin như cũ. model= đổi tên
    model trong yêu cầu (config.LLM_SMALL_MODEL). Cùng dạng với bản Rust (llm_ocr `nho_dem_cau_lenh_thanh_tin_system`)."""
    llm_gia.tra('chữ')
    assert llm_ocr.transcribe(anh, prompt='P', image_type='gcn')[0] == 'chữ'
    tin = llm_gia.lan[-1]['messages']
    assert [t['role'] for t in tin] == ['user'] and tin[0]['content'][0] == {'type': 'text', 'text': 'P'}
    monkeypatch.setattr(config, 'LLM_CACHE_PROMPT', True)
    assert llm_ocr.transcribe(anh, prompt='P', model='nho', image_type='gcn') == ('chữ', 'gia:nho')
    than = llm_gia.lan[-1]
    assert than['model'] == 'nho' and than['messages'][0] == {'role': 'system', 'content': 'P'}
    assert [t['role'] for t in than['messages']] == ['system', 'user'] and [c['type'] for c in than['messages'][1]['content']] == ['image_url']
    assert llm_ocr.transcribe(anh, image_type='gcn')[0] and llm_gia.lan[-1]['messages'][0]['content'] == llm_ocr.PROMPT
    # model= chỉ cho nhà cung cấp 9router (kind openai): Gemini gọi thẳng không nhận tên combo → bỏ qua, không gửi gì
    gem = {'name': 'g', 'kind': 'gemini', 'base_url': 'http://127.0.0.1:9/v1', 'key_env': [KHOA_ENV], 'model': 'gm'}
    n = len(llm_gia.lan)
    chu, ly_do = llm_ocr.transcribe(anh, providers=[gem], model='nho', image_type='gcn')
    assert chu is None and 'kind openai' in ly_do and len(llm_gia.lan) == n


def test_co_tat_than_yeu_cau_nhu_cu(anh, monkeypatch):
    """Ba cờ PC-8 bước hai tắt (mặc định): thân yêu cầu gửi model trùng TỪNG BYTE (json.dumps như requests) với cách dựng trước PC-8 bước
    hai — OpenAI lẫn Gemini (mỗi nhà cung cấp: lần đầu ảnh đủ cỡ, lần thử lại sau lỗi mạng ảnh nhỏ)."""
    assert (config.LLM_CACHE_PROMPT, config.LLM_SMALL_MODEL, config.LLM_CROP_HANDWRITING_REGION) == (False, '', False)
    gui = []

    def post(url, **kw):
        gui.append(json.dumps(kw['json']).encode('utf-8'))
        raise llm_ocr.requests.ConnectionError('không gửi')
    monkeypatch.setattr(llm_ocr.requests, 'post', post)
    monkeypatch.setenv(KHOA_ENV, 'k')
    b64 = llm_ocr._image_payload(anh)
    oa = {'name': 'o', 'kind': 'openai', 'base_url': 'http://127.0.0.1:9/v1', 'key_env': [KHOA_ENV], 'model': 'm'}
    gem = {**oa, 'name': 'g', 'kind': 'gemini'}
    llm_ocr.transcribe(anh, providers=[oa, gem], prompt='P', image_type='gcn')
    cu_oa = {'model': 'm', 'temperature': 0, 'max_tokens': 4096, 'stream': False,
             'messages': [{'role': 'user', 'content': [
                 {'type': 'text', 'text': 'P'},
                 {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{b64}', 'detail': 'high'}}]}]}
    cu_gem = {'contents': [{'parts': [{'text': 'P'}, {'inline_data': {'mime_type': 'image/jpeg', 'data': b64}}]}],
              'generationConfig': {'temperature': 0, 'maxOutputTokens': 4096}}
    assert len(gui) == 4 and gui[0] == json.dumps(cu_oa).encode('utf-8') and gui[2] == json.dumps(cu_gem).encode('utf-8')


def test_cau_tra_loi_thieu_usage_ghi_khong_ro(llm_gia, anh, caplog):
    caplog.set_level(logging.INFO, logger='llm_ocr')
    llm_gia.tra('chữ')
    with llm_ocr.call_counter() as so:
        assert llm_ocr.transcribe(anh, image_type='gcn')[0] == 'chữ'                                                   # thiếu usage không làm hỏng lời gọi
        llm_gia.them = {'usage': {'prompt_tokens': 'nhiều'}, 'model': 7}                             # usage / model kiểu lạ
        assert llm_ocr.transcribe(anh, image_type='gcn')[0] == 'chữ'
    _so_sanh(so, _nhan(0, goi=2, khong_ro=2, anh=2), 'gia')                                       # không đoán: token 0, đánh dấu không rõ
    assert all('token không rõ' in r.getMessage() for r in caplog.records if r.name == 'llm_ocr')
    with llm_ocr.call_counter() as so:
        llm_ocr.record_call(None, None, object())                                                        # đầu vào hỏng: không ném lỗi, không cộng
    assert so == {} and caplog.records[-1].levelno == logging.WARNING


def _mang_hong(*a, **k):
    raise llm_ocr.requests.ConnectTimeout('không nối được (giả)')


def test_loi_goi_va_phan_hoi_rong_van_dem(llm_gia, anh, caplog, monkeypatch):
    """Lời gọi hỏng (HTTP 429 / 401, lỗi mạng, trả lời rỗng) vẫn là một lời gọi: đếm riêng ở 'loi', dòng INFO ghi kết cục (mã HTTP /
    loại lỗi mạng) và "token không rõ" — không thân trả lời, không khóa."""
    caplog.set_level(logging.INFO, logger='llm_ocr')
    llm_gia.tra_loi(429, 'quota exceeded THÂN-BÍ-MẬT')
    with llm_ocr.call_counter() as so:
        text, why = llm_ocr.transcribe(anh, image_type='gcn')
        assert text is None and llm_ocr.is_quota_error(why)
        llm_gia.tra_loi(401, 'sai khóa THÂN-BÍ-MẬT')
        assert llm_ocr.transcribe(anh, image_type='gcn')[0] is None
    _so_sanh(so, _nhan(0, goi=2, loi=2, anh=2), 'gia')
    dong = [r.getMessage() for r in caplog.records if r.name == 'llm_ocr']
    assert dong[0].endswith('hỏng — HTTP 429 het_han_muc, token không rõ') and dong[1].endswith('hỏng — HTTP 401 khong_duoc_phep, token không rõ')
    with monkeypatch.context() as mp, llm_ocr.call_counter() as so:                                       # lỗi mạng: thử lại một lần với ảnh nhỏ
        mp.setattr(llm_ocr.requests, 'post', _mang_hong)
        text, why = llm_ocr.transcribe(anh, image_type='gcn')
    assert text is None and llm_ocr.is_timeout_error(why)
    _so_sanh(so, _nhan(0, goi=2, loi=2, anh=2), 'gia')
    assert caplog.records[-1].getMessage().endswith('hỏng — mạng ConnectTimeout, token không rõ')
    assert not any(x in r.getMessage() for r in caplog.records for x in ('BÍ-MẬT', 'khoa-gia', 'không nối được'))
    llm_gia.tra('')                                                                                  # trả lời rỗng nhưng có usage: token vẫn tính
    llm_gia.them = {'usage': USAGE}
    with llm_ocr.call_counter() as so:
        assert llm_ocr.transcribe(anh, image_type='gcn')[0] is None
    _so_sanh(so, _nhan(1, loi=1), 'gia')
    assert 'hỏng — phan_hoi_rong, token vào 1000' in caplog.records[-1].getMessage()


@pytest.mark.thu_model_that
def test_thu_model_ghi_mot_loi_goi_khong_anh(llm_gia):
    llm_gia.tra('OK')
    llm_gia.them = {'usage': {'prompt_tokens': 8, 'completion_tokens': 1, 'total_tokens': 9}}
    with llm_ocr.call_counter() as so:
        assert llm_ocr.test_model() == (True, '', 'gia')
    assert (so['goi'], so['anh'], so['token_tong'], so['khong_ro']) == (1, 0, 9, 0)


@pytest.mark.thu_model_that
def test_thu_model_hong_van_ghi_mot_dong_va_dem_rieng(llm_gia, monkeypatch, caplog):
    """Yêu cầu thử bị từ chối (401 khóa sai, 429 hết hạn mức) hay lỗi mạng: vẫn một dòng INFO có tên model + kết cục và một lời gọi
    hỏng trong sổ — trước đó lần thử hỏng (đúng lúc Bước 4 dừng trước khi OCR) không để lại dấu nào."""
    caplog.set_level(logging.INFO, logger='llm_ocr')
    with llm_ocr.call_counter() as so:
        llm_gia.tra_loi(401, 'sai khóa THÂN-BÍ-MẬT')
        assert llm_ocr.test_model()[:2] == (False, 'khong_duoc_phep')
        llm_gia.tra_loi(429, 'quota exceeded THÂN-BÍ-MẬT')
        assert llm_ocr.test_model()[:2] == (False, 'het_han_muc')
        monkeypatch.setattr(llm_ocr.requests, 'post', _mang_hong)
        assert llm_ocr.test_model()[:2] == (False, 'mang')
    _so_sanh(so, _nhan(0, goi=3, loi=3, anh=0), 'gia')
    dong = [r.getMessage() for r in caplog.records if r.name == 'llm_ocr']
    assert [d.split(', ', 2)[2] for d in dong] == ['hỏng — HTTP 401 khong_duoc_phep, token không rõ', 'hỏng — HTTP 429 het_han_muc, token không rõ',
                                                   'hỏng — mạng ConnectTimeout, token không rõ'], dong
    assert all(d.startswith('gia gia: 0 ảnh, ') for d in dong) and not any(x in d for d in dong for x in ('BÍ-MẬT', 'khoa-gia', 'không nối được'))


def test_phieu_ke_thua_qua_cung_ham_co_dong_info(llm_gia, caplog):
    from core import phieu_ke_thua
    caplog.set_level(logging.INFO, logger='llm_ocr')
    llm_gia.tra('{"to": 5, "thua": 12}')
    llm_gia.them = {'usage': USAGE}
    assert phieu_ke_thua._call_llm(Image.new('RGB', (60, 30), 'white'), 'CÂU LỆNH PHIẾU') == ('{"to": 5, "thua": 12}', True)
    dong = [r.getMessage() for r in caplog.records if r.name == 'llm_ocr']
    assert len(dong) == 1 and 'tổng 1200' in dong[0] and 'PHIẾU' not in dong[0] and 'thua' not in dong[0]


def test_ban_rust_khong_tra_usage_ghi_khong_ro(monkeypatch, anh):
    """BANIN_LLM_RUST=1: bản Rust chưa trả khối usage → mỗi lượt đọc một lời gọi "không rõ" (hoặc lỗi), không đoán."""
    class Gia:
        KhongChac = type('KhongChac', (Exception,), {})
        tra = ('chữ', 'thu:mo-hinh', [])

        def llm_doc_trang(self, *a):
            return self.tra
    monkeypatch.setenv(KHOA_ENV, 'khoa-gia')
    p = {'name': 'thu', 'kind': 'openai', 'base_url': 'http://127.0.0.1:9/v1', 'key_env': [KHOA_ENV], 'model': 'mo-hinh'}
    goc = [getattr(f, '__wrapped__', f) for f in (llm_ocr.transcribe, llm_ocr.test_model, llm_ocr.check_connection)]
    m = Gia()
    tr, _, _ = llm_rust.choose(*goc, m=m, mode='1')
    with llm_ocr.call_counter() as so:
        assert tr(anh, [p]) == ('chữ', 'thu:mo-hinh')
        m.tra = (None, 'thu: loi_khac HTTP 418', ['thu: loi_khac HTTP 418'])
        assert tr(anh, [p]) == (None, 'thu: loi_khac HTTP 418')
    _so_sanh(so, _nhan(0, goi=2, loi=1, khong_ro=1, anh=2), 'mo-hinh')


# ================================================================ Bước 4: theo hồ sơ, theo lượt
def test_process_ho_so_ghi_so_token_vao_json_va_thong_ke(b4, llm_gia, tmp_path):
    llm_gia.tra('chữ giả')
    llm_gia.them = {'usage': USAGE, 'model': 'mo-hinh-that'}
    rows, _, st = b4.process_dossier('HS1', _docs(tmp_path / 'nguon', 'HS1'), tmp_path / 'nguon', tmp_path / 'ra', False, 'llm')
    goi = len(llm_gia.lan)                                             # mỗi trang: hỏi hướng + đọc (config.LLM_AUTO_ROTATE)
    assert goi >= 2 and st['trang_llm'] == 2
    _so_sanh(st['llm'], _nhan(goi), 'mo-hinh-that')
    js = json.loads((tmp_path / 'ra' / 'ho_so' / 'HS1' / 'HS1.json').read_text(encoding='utf-8'))
    assert js['llm'] == st['llm'] and list(js)[-1] == 'llm'            # trường thêm ở cuối, trường cũ nguyên
    assert set(js['llm']) == {'goi', 'loi', 'khong_ro', 'anh', *llm_ocr.TOKEN_KEY, 'giay', 'theo_model'}
    assert llm_ocr.PROMPT[:30] not in json.dumps(js['llm'], ensure_ascii=False)


def test_process_ho_so_het_han_muc_giua_chung_van_co_so_dem(b4, llm_gia, tmp_path):
    llm_gia.tra_loi(429, 'quota exceeded')
    rows, _, st = b4.process_dossier('HS1', _docs(tmp_path / 'nguon', 'HS1'), tmp_path / 'nguon', tmp_path / 'ra', False, 'llm')
    goi = len(llm_gia.lan)
    assert st['trang_het_han_muc'] == 2 and goi >= 2
    _so_sanh(st['llm'], _nhan(0, goi=goi, loi=goi, anh=goi), 'gia')
    assert json.loads((tmp_path / 'ra' / 'ho_so' / 'HS1' / 'HS1.json').read_text(encoding='utf-8'))['llm']['loi'] == goi
    assert b4.row_total_llm(st['llm'], 1, 0) == f'   · Model OCR: {goi} lời gọi ({goi} lỗi) cho 0 trang LLM đọc được; không có số token'


def test_khong_goi_model_thi_khong_them_truong(b4, tmp_path):
    rows, _, st = b4.process_dossier('HS1', _docs(tmp_path / 'nguon', 'HS1'), tmp_path / 'nguon', tmp_path / 'ra', True, 'llm')   # --skip-ocr
    assert 'llm' not in st and 'llm' not in json.loads((tmp_path / 'ra' / 'ho_so' / 'HS1' / 'HS1.json').read_text(encoding='utf-8'))
    assert 'llm' not in b4.total_result('p', [], {}, [], st)


def test_tong_luot_gom_ho_so_loi_giua_chung_va_ho_so_thieu_usage(b4, llm_gia, tmp_path, monkeypatch, capsys):
    """Một lượt ba hồ sơ: HS1 đủ usage; HS2 ném lỗi SAU khi đã gọi model (số token đi theo lỗi); HS3 model không trả usage."""
    llm_gia.tra('chữ giả')
    llm_gia.them = {'usage': USAGE}
    goc_doc, goc_ocr = b4._read_dossier, b4.process_dossier

    def doc(ma, *a, **k):
        if ma == 'HS2':
            raise ValueError('hồ sơ hỏng (giả)')
        return goc_doc(ma, *a, **k)

    def ocr(ma, *a, **k):
        if ma == 'HS3':
            llm_gia.them = {}
        return goc_ocr(ma, *a, **k)
    monkeypatch.setattr(b4, '_read_dossier', doc)
    monkeypatch.setattr(b4, 'process_dossier', ocr)
    groups = {ma: _docs(tmp_path / 'nguon', ma) for ma in ('HS1', 'HS2', 'HS3')}
    capsys.readouterr()
    rows, stats, loi, t0, t1 = b4.ocr_dossiers(groups, tmp_path / 'nguon', tmp_path / 'ra', False, 'llm', 1)
    out = capsys.readouterr().out
    n = len(llm_gia.lan) // 3                                          # lời gọi mỗi hồ sơ (2 trang × (hỏi hướng + đọc))
    assert set(loi) == {'HS2'} and stats['trang_llm'] == 4 and len(llm_gia.lan) == 3 * n
    _so_sanh(stats['llm'], _nhan(2 * n, goi=3 * n, anh=3 * n, khong_ro=n), 'gia')
    def c(x):
        return f'{x:,}'.replace(',', '.')
    assert (f'   · Model OCR: {3 * n} lời gọi cho 4 trang LLM đọc được; token vào {c(2000 * n)} (nhớ đệm {c(600 * n)}), ra {c(400 * n)}, '
            f'tổng {c(2400 * n)} — trung bình {c(800 * n)} token/hồ sơ; {n} câu trả lời không kèm số token (usage) — tổng trên là mức '
            'tối thiểu') in out.splitlines(), out
    tk = b4.total_result('p', [], groups, rows, stats, None, t0, t1, dossier_error=loi)
    assert tk['llm'] == stats['llm'] and tk['trang_llm'] == 4
    co = {ma: 'llm' in json.loads(p.read_text(encoding='utf-8')) for ma in groups
          if (p := tmp_path / 'ra' / 'ho_so' / ma / f'{ma}.json').exists()}
    assert co == {'HS1': True, 'HS3': True}                            # HS2 không có JSON: số của nó chỉ còn trong tổng lượt


def test_nhieu_tien_trinh_so_dem_ve_cha_ca_khi_ho_so_loi(b4, tmp_path, monkeypatch, capsys):
    """--workers > 1: số đếm của tiến trình con về cha trong thống kê trả về; hồ sơ ném lỗi thì đi theo lỗi (e.llm — sống qua pickle)."""
    p = {'name': 'gia', 'model': 'gia'}

    @b4._count_llm
    def hong(ma, llm_counter=None):
        llm_ocr.record_call(p, 0.5, {'usage': USAGE})
        raise ValueError(f'{ma} hỏng')
    with pytest.raises(ValueError) as e:
        hong('HS2')
    qua = pickle.loads(pickle.dumps(e.value))                          # như lỗi của tiến trình con đi qua ProcessPoolExecutor
    _so_sanh(qua.llm, _nhan(1), 'gia')

    def ocr(ma, docs, *a, **kw):
        if ma == 'HS2':
            raise qua
        return [], 0, {**{k: 0 for k in b4.PAGE_KEYS}, 'trang_ok': 1, 'trang_llm': 1, 'giay': 0.1, 'llm': {**MOT, 'giay': 0.5}}
    monkeypatch.setattr(b4, 'process_dossier', ocr)
    monkeypatch.setattr(b4, 'ProcessPoolExecutor', concurrent.futures.ThreadPoolExecutor)   # hàm giả chạy trong luồng, vẫn qua fut.result()
    groups = {f'HS{i}': {'GCN': [ingest.ManifestEntry(ten_file=f'HS{i}-GCN.pdf', duong_dan='x')], 'GT': []} for i in range(1, 5)}
    rows, stats, loi, *_ = b4.ocr_dossiers(groups, tmp_path, tmp_path, False, 'llm', 2)
    assert set(loi) == {'HS2'} and stats['trang_llm'] == 3
    assert {k: v for k, v in stats['llm'].items() if k != 'theo_model'} == {**_nhan(4), 'giay': 2.0}
    assert 'Model OCR: 4 lời gọi cho 3 trang LLM đọc được; token vào 4.000 (nhớ đệm 1.200), ra 800, tổng 4.800 — trung bình 1.200 token/hồ sơ' \
        in capsys.readouterr().out


def test_gop_tong_ket_cong_don_ca_phien(b4):
    """tong_ket.json của phiên theo đơn vị: 'llm' = lần trước + lần này (không trừ khi hồ sơ OCR lại — token đã dùng); không lần nào có
    thì không thêm khóa."""
    t = datetime(2026, 11, 28, 10, 0, 0)
    cu = {'llm': {**MOT, 'giay': 1.5, 'theo_model': {'a': {**MOT, 'giay': 1.5}}}}
    moi = {**MOT, 'giay': 2.0, 'theo_model': {'b': {**MOT, 'giay': 2.0}}}
    tk = b4.merge_total_result(cu, 'p', [], {}, [], {'llm': moi}, {}, t, t, {}, set(), run_info={'thoi_gian': 'x', 'llm': moi})
    assert {k: v for k, v in tk['llm'].items() if k != 'theo_model'} == {**_nhan(2), 'giay': 3.5}
    assert set(tk['llm']['theo_model']) == {'a', 'b'} and tk['lan_chay'][-1]['llm'] == moi and cu['llm']['goi'] == 1
    assert b4.merge_total_result(cu, 'p', [], {}, [], {}, {}, t, t, {}, set())['llm'] == cu['llm']         # lần chạy không gọi model: giữ số cũ
    assert 'llm' not in b4.merge_total_result({}, 'p', [], {}, [], {}, {}, t, t, {}, set())


# ================================================================ việc đếm không được làm hỏng lời gọi / lượt OCR (kiểm chéo 28/11/2026)
class _TraLoi:
    """Câu trả lời HTTP giả cho requests.post: thân thô tùy ý."""
    def __init__(self, text, code=200):
        self.status_code, self.text, self.headers = code, text, {'content-type': 'application/json'}

    def iter_content(self, chunk_size=1):       # llm_ocr._capped_request đọc thân theo khúc có trần (#1029)
        yield self.text.encode('utf-8')

    def close(self):
        pass

    def json(self):
        return json.loads(self.text)


LONG_SAU = '[' * 5000                                                   # json.loads ném RecursionError (không phải ValueError)


@pytest.mark.thu_model_that
def test_than_long_sau_hay_khong_lo_khong_lam_hong_loi_goi(llm_gia, anh, monkeypatch):
    """Thân trả lời HTTP 200 lồng rất sâu (RecursionError khi đọc để đếm), khổng lồ, không phải JSON: yêu cầu thử vẫn đạt như trước khi
    có số đếm — chỉ là "không rõ"; lời gọi OCR có thân khổng lồ vẫn đọc được chữ và số token."""
    assert llm_ocr._counter_body(LONG_SAU) == {} and llm_ocr._counter_body('data: ' + LONG_SAU) == {} and llm_ocr._counter_body(None) == {}
    than = iter([LONG_SAU, '{"a": "' + 'x' * 3_000_000 + '"}', 'không phải JSON'])
    monkeypatch.setattr(llm_ocr.requests, 'post', lambda *a, **k: _TraLoi(next(than)))
    with llm_ocr.call_counter() as so:
        for _ in range(3):
            assert llm_ocr.test_model() == (True, '', 'gia')
    _so_sanh(so, _nhan(0, goi=3, khong_ro=3, anh=0), 'gia')
    lon = json.dumps({'choices': [{'message': {'content': 'chữ'}}], 'usage': USAGE, 'rac': 'x' * 3_000_000})
    monkeypatch.setattr(llm_ocr.requests, 'post', lambda *a, **k: _TraLoi(lon))
    with llm_ocr.call_counter() as so:
        assert llm_ocr.transcribe(anh, image_type='gcn')[0] == 'chữ'
    _so_sanh(so, _nhan(1), 'gia')


def test_cong_dem_bo_qua_phan_hong_kieu(b4):
    """tong_ket.json cũ hỏng kiểu ('theo_model' là số, 'goi' là chữ): bỏ qua đúng phần đó như bản Rust, không ném lỗi giữa lượt OCR."""
    a = {'theo_model': 5, 'goi': 'x', 'loi': 1}
    assert llm_ocr.add_counters(a, {'theo_model': {'m': {'goi': 1}}, 'goi': 2, 'loi': 2, 'anh': True, 'la': None}) is a
    assert a == {'theo_model': 5, 'goi': 'x', 'loi': 3}
    t = datetime(2026, 11, 28, 10, 0, 0)
    moi = {**MOT, 'giay': 2.0, 'theo_model': {'b': {**MOT, 'giay': 2.0}}}
    tk = b4.merge_total_result({'llm': {'goi': 4, 'theo_model': 3, 'giay': 'lâu'}}, 'p', [], {}, [], {'llm': moi}, {}, t, t, {}, set())
    assert tk['llm']['goi'] == 5 and tk['llm']['theo_model'] == 3 and tk['llm']['giay'] == 2.0 and tk['llm']['token_tong'] == 1200
    assert b4.merge_total_result({'llm': 'hỏng'}, 'p', [], {}, [], {}, {}, t, t, {}, set())['llm'] == {}


def test_gop_ba_chieu_may_chu_lam_tron_giay():
    """Máy chủ gộp tong_ket của hai lô máy thợ (trung_tam/may_tho.gop_ba_chieu): 'giay' cộng xong vẫn 1 chữ số lẻ, số đếm nguyên."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # gốc dự án cho gói trung_tam (như tests/test_banin_buoc4_ocr.py)
    from trung_tam import may_tho
    goc = {'llm': {'goi': 2, 'giay': 5.3, 'theo_model': {'m': {'goi': 2, 'giay': 5.3}}}}
    lo = {'llm': {'goi': 5, 'giay': 11.1, 'theo_model': {'m': {'goi': 5, 'giay': 11.1}}}}
    hien = {'llm': {'goi': 6, 'giay': 12.1, 'theo_model': {'m': {'goi': 6, 'giay': 12.1}}}}
    assert may_tho.merge_three_way(goc, lo, hien) == {'llm': {'goi': 9, 'giay': 17.9, 'theo_model': {'m': {'goi': 9, 'giay': 17.9}}}}


@pytest.mark.parametrize('goi_model', [True, False])
def test_ddk_moi_ho_so_loi_van_ghi_lan_chay_khi_da_goi_model(b4, dia_ban_ddk, monkeypatch, capsys, goi_model):
    """Lượt đơn ĐKĐĐ mà mọi hồ sơ đều lỗi SAU khi đã gọi model: tong_ket 'llm' cộng và CÓ mục lan_chay mang 'llm' (cộng theo ngày từ
    lan_chay không thiếu); không gọi model thì như cũ — không thêm mục lan_chay."""
    d = config.dkdd_source_folder(THON_DDK) / 'hs1'
    d.mkdir(parents=True)
    _pdf_ddk(d / 'q.pdf', 1)

    def read_pdf(pdf_path, image_dir, lang=None, alt_lang=None, engine=None, transcribe=None, image_type=None):
        if goi_model:
            llm_ocr.record_call({'name': 'gia', 'model': 'gia'}, 0.2, {'usage': USAGE})
        return [b4.extract.PageRead(file=pdf_path.name, page=1, image='', engine='gia:gia', status='ok', text='x')]

    def hong(*a, **k):
        raise ValueError('tách PDF hỏng (giả)')
    monkeypatch.setattr(b4.extract, 'read_pdf', read_pdf)
    monkeypatch.setattr(b4, '_complete_dossier_dkdd', hong)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'check_connection', lambda provs=None, timeout=3: (True, 'giả'))
    with pytest.raises(SystemExit) as e:
        _chay_ddk(b4, monkeypatch, capsys)
    assert '1 hồ sơ lỗi khi OCR (hs1)' in str(e.value)
    td = config.batch_folder(PHIEN_DDK)
    tk, mf = (json.loads(td[k].read_text(encoding='utf-8')) for k in ('SUMMARY', 'MANIFEST'))
    if not goi_model:
        assert 'llm' not in tk and tk['lan_chay'] == [] and mf['lan_chay'] == []
        return
    assert {k: v for k, v in tk['llm'].items() if k not in ('giay', 'theo_model')} == _nhan(1)
    assert len(tk['lan_chay']) == 1 == len(mf['lan_chay']) and tk['lan_chay'][0]['llm'] == tk['llm'] == mf['lan_chay'][0]['llm']
    assert (tk['lan_chay'][0]['ho_so_moi'], tk['lan_chay'][0]['ho_so_loi']) == (0, 1)
