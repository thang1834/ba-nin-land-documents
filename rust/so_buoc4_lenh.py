"""So `scripts/4_ocr_processor.py --don-vi` (Python) với `banin buoc-4 --don-vi` (Rust) trên hồ sơ quét THẬT, không gọi 9router.

Chép PDF của các hồ sơ đã OCR của một phiên ra cây dữ liệu tạm (nguồn của một đơn vị mới, chưa có phiên nào), dựng máy chủ LLM giả ở
127.0.0.1 trả lại đúng chữ đã lưu trong JSON hồ sơ (nhận trang theo dấu ảnh 16 × 16 của ảnh gửi đến; câu hỏi hướng trang trả góc đã lưu,
câu đọc lại dòng viết tay trả text_focus đã lưu, yêu cầu thử trả "OK"), chạy hai bản lần lượt ở CÙNG đường dẫn (đổi tên thư mục giữa hai
lượt) rồi so: mã thoát, cây file, manifest / tong_ket (bỏ giờ), JSON hồ sơ (khung RapidOCR so với dung sai), bảng rà soát (so_xlsx),
log (bỏ số giây). Chỉ in số tổng hợp, không in giá trị, tên, mã hồ sơ. Xóa bản chép khi xong.

  BANIN_LENH_RUST_TEP=<banin.exe> python -X utf8 rust/so_buoc4_lenh.py --data <data thật> --dia-ban bac_ninh/cam_ly --phien ocr_vu_xa
      --tam <thư mục tạm> [--so-ho-so 20] [--workers 1]
"""

import argparse
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC / 'scripts'))
sys.path.insert(1, str(GOC))
import pypdfium2 as pdfium  # noqa: E402
from PIL import Image  # noqa: E402

from ocr import extract, llm_ocr  # noqa: E402

DON_VI = 'Thử Rust'


def dau_anh(im):
    g = im.convert('L').resize((16, 16), Image.BILINEAR)
    return list(g.tobytes())


def khoang(a, b):
    return sum(abs(x - y) for x, y in zip(a, b))


class Bang:
    """Trang đã lưu: (dấu ảnh chưa xoay, góc, dấu ảnh đã xoay, chữ, chữ đọc lại)."""

    def __init__(self):
        self.trang = []

    def them(self, pdf, pages):
        doc = pdfium.PdfDocument(str(pdf))
        try:
            for i in range(len(doc)):
                pg = doc[i]
                w, h = pg.get_size()
                sc = min(extract.RENDER_SCALE, extract.MAX_RENDER_SIDE / max(w, h, 1.0))
                im = pg.render(scale=sc).to_pil().convert('RGB')
                p = pages[i]
                rot = int(p.get('rotation') or 0)
                xoay = im.rotate(rot, expand=True) if rot else im
                self.trang.append((dau_anh(im), rot, dau_anh(xoay), p.get('text') or '', p.get('text_focus') or ''))
        finally:
            doc.close()

    def tim(self, im, theo_xoay):
        d = dau_anh(im)
        return min(self.trang, key=lambda t: khoang(d, t[2] if theo_xoay else t[0]))


def may_chu(bang, dem, tre=0.0):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _tra(self, obj):
            b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self._tra({'data': [{'id': 'bat-lin'}]})

        def do_POST(self):
            if tre:
                time.sleep(tre)
            n = int(self.headers.get('Content-Length') or 0)
            body = json.loads(self.rfile.read(n).decode('utf-8'))
            content = body['messages'][0]['content']
            if isinstance(content, str):                      # yêu cầu thử
                return self._tra({'choices': [{'message': {'content': 'OK'}}]})
            prompt = content[0]['text']
            b64 = content[1]['image_url']['url'].split(',', 1)[1]
            im = Image.open(io.BytesIO(base64.b64decode(b64)))
            with dem['khoa']:
                dem['yeu_cau'] += 1
            if prompt == llm_ocr.CORNER_PROMPT:
                t = bang.tim(im, False)
                return self._tra({'choices': [{'message': {'content': str(t[1])}}]})
            t = bang.tim(im, True)
            chu = t[4] if prompt == llm_ocr.HANDWRITING_PROMPT else t[3]
            return self._tra({'choices': [{'message': {'content': chu}}]})

    s = ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def chep_cay(data, dia_ban, dich, ho_so):
    """Cây dữ liệu tạm: cấu hình địa bàn + mẫu + PDF của các hồ sơ ở nguồn đơn vị DON_VI."""
    data, d = Path(data), Path(dich) / 'data'
    nguon = data / Path(*dia_ban.split('/'))
    ra = d / Path(*dia_ban.split('/'))
    shutil.copytree(data / 'templates', d / 'templates')
    (d / 'cau_hinh.json').parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(data / 'cau_hinh.json', d / 'cau_hinh.json')
    ra.mkdir(parents=True, exist_ok=True)
    for t in ('dia_ban.json', 'thon.json'):
        if (nguon / t).is_file():
            shutil.copy2(nguon / t, ra / t)
    if (nguon / 'dau_vao' / 'excel').is_dir():
        shutil.copytree(nguon / 'dau_vao' / 'excel', ra / 'dau_vao' / 'excel')
    dv = ra / 'dau_vao' / 'ho_so_quet' / DON_VI
    for thu_muc, pdfs in ho_so:
        (dv / thu_muc).mkdir(parents=True, exist_ok=True)
        for p in pdfs:
            shutil.copy2(p, dv / thu_muc / p.name)
    tl = ra / 'thon.json'
    t = json.loads(tl.read_text(encoding='utf-8')) if tl.is_file() else {}
    t['thon'] = list(t.get('thon') or []) + [DON_VI]
    tl.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding='utf-8')


GIO = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}')


def bo_gio(j, khoa_bo=('thoi_gian', 'cap_nhat', 'ocr_bat_dau', 'ocr_ket_thuc', 'ocr_tong_giay')):
    if isinstance(j, dict):
        return {k: ('<giờ>' if k in khoa_bo else bo_gio(v)) for k, v in j.items()}
    if isinstance(j, list):
        return [bo_gio(x) for x in j]
    return j


def so_json(a, b, lech, duong='', dung_sai=0.002):
    """So hai JSON: khung / bbox (số thực) theo dung sai; khác → thêm loại lệch."""
    if isinstance(a, dict) and isinstance(b, dict):
        if list(a) != list(b):
            lech.append(f'{duong}: khóa khác')
        for k in a:
            if k in b:
                so_json(a[k], b[k], lech, f'{duong}.{k}', dung_sai)
        return
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            lech.append(f'{duong}: số phần tử khác')
            return
        for i, (x, y) in enumerate(zip(a, b)):
            so_json(x, y, lech, f'{duong}[]', dung_sai)
        return
    if isinstance(a, float) and isinstance(b, float) and ('khung' in duong or 'bbox' in duong):
        if abs(a - b) > (0.01 if duong.endswith('[]') and False else dung_sai):
            lech.append(f'{duong}: số lệch')
        return
    if duong.endswith('.image') and isinstance(a, str) and isinstance(b, str):    # ảnh trang tạm: thư mục tạm ngẫu nhiên, chỉ so tên
        a, b = Path(a).name, Path(b).name
    if a != b or type(a) is not type(b):
        lech.append(f'{duong}: giá trị khác')


SO_GIAY = re.compile(r'\[\d+/|tọa độ ô cho \d+ hồ sơ|\d+(?:[.,]\d+)?\s*(?:s|giây|phút|ms)\b|\d{2}:\d{2}:\d{2}|\d{2}:\d{2} \d{2}/\d{2}/\d{4}|\(\d+ s, tổng [\d.]+ phút\)')


def chay(lenh, env, cwd):
    t = time.time()
    r = subprocess.run(lenh, env=env, cwd=cwd, capture_output=True)
    return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace'), time.time() - t


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--data', required=True)
    p.add_argument('--dia-ban', required=True)
    p.add_argument('--phien', required=True)
    p.add_argument('--tam', required=True)
    p.add_argument('--so-ho-so', type=int, default=20)
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--tre', type=float, default=0.0, help='giây máy LLM giả chờ trước mỗi trả lời (như 9router thật)')
    a = p.parse_args(argv)
    exe = os.environ.get('BANIN_LENH_RUST_TEP')
    if not exe:
        raise SystemExit('Chưa đặt BANIN_LENH_RUST_TEP')
    data = Path(a.data)
    phien = data / Path(*a.dia_ban.split('/')) / 'dot' / a.phien
    bang, ho_so = Bang(), []
    for jp in sorted((phien / 'ho_so').glob('*/*.json')):
        if len(ho_so) >= a.so_ho_so:
            break
        hs = json.loads(jp.read_text(encoding='utf-8'))
        docs = hs.get('documents') or []
        pdfs = [jp.parent / d['file'] for d in docs]
        # chỉ hồ sơ đọc trọn bằng LLM (trang lỗi: bộ giả không phát lại lỗi)
        if not docs or not all(x.is_file() for x in pdfs) or any(
                pg.get('status') != 'ok' for d in docs for pg in d.get('pages') or []):
            continue
        for d, pdf in zip(docs, pdfs):
            bang.them(pdf, d['pages'])
        ho_so.append((jp.parent.name, pdfs))
    dem = {'yeu_cau': 0, 'khoa': threading.Lock()}
    sv = may_chu(bang, dem, a.tre)
    goc_api = f'http://127.0.0.1:{sv.server_address[1]}/v1'
    tam = Path(a.tam)
    if tam.exists():
        shutil.rmtree(tam)
    tam.mkdir(parents=True)
    mau = tam / 'mau'
    chep_cay(data, a.dia_ban, mau, ho_so)
    env = {k: v for k, v in os.environ.items() if not k.startswith(('GTDD_', 'BANIN_LENH_RUST', 'PYTHON'))}
    env.update({'NINE_ROUTER_API_KEY': 'thu', 'KHO_BACKEND': 'local', 'PYTHONIOENCODING': 'utf-8', 'OMP_NUM_THREADS': '2',
                'BANIN_LLM_GOC_THU': goc_api, 'BANIN_PYTHON': sys.executable})
    # bản vá địa chỉ LLM qua sitecustomize: áp cả trong tiến trình con của --workers (spawn nạp lại config) — không bao giờ tới 9router thật
    vá = tam / 'va_llm'
    vá.mkdir()
    (vá / 'sitecustomize.py').write_text(f'import sys\nsys.path.insert(0, {str(GOC / "scripts")!r})\nimport config\n'
                                         f'config.LLM_PROVIDERS[0]["base_url"] = {goc_api!r}\n', encoding='utf-8')
    boc = tam / 'boc_py.py'
    boc.write_text('import runpy, sys\nsys.path.insert(0, sys.argv[1])\nimport config\n'
                   f'config.LLM_PROVIDERS[0]["base_url"] = {goc_api!r}\n'
                   'sys.argv = sys.argv[2:]\nrunpy.run_path(sys.argv[0], run_name="__main__")\n', encoding='utf-8')
    ts = ['--don-vi', DON_VI, '--workers', str(a.workers), '--dia-ban', a.dia_ban, '--ke-ca-da-lam']
    lam = tam / 'lam'
    kq = {}
    for ben, lenh in (('py', [sys.executable, '-X', 'utf8', str(boc), str(GOC / 'scripts'), str(GOC / 'scripts' / '4_ocr_processor.py'), *ts]),
                      ('rs', [exe, 'buoc-4', *ts])):
        if lam.exists():
            shutil.rmtree(lam)
        shutil.copytree(mau, lam)
        e = dict(env, GTDD_DATA_ROOT=str(lam))
        if ben == 'py':
            e['PYTHONPATH'] = str(vá)
        if ben == 'py' and os.environ.get('BANIN_LOI_RUST_TEP'):     # RapidOCR bản Rust trong bản Python: khung so trùng hệt
            e['BANIN_OCR_RUST'] = '1'
        dem['yeu_cau'] = 0
        ma, out, err, giay = chay(lenh, e, GOC)
        kq[ben] = (ma, out, err, giay, dem['yeu_cau'])
        (tam / f'{ben}.log').write_text(out + '\n---\n' + err, encoding='utf-8')
        lam.rename(tam / ben)
    sv.shutdown()
    lech = []
    (ma_a, out_a, _err_a, g_a, y_a), (ma_b, out_b, _err_b, g_b, y_b) = kq['py'], kq['rs']
    if ma_a != ma_b:
        lech.append(f'mã thoát {ma_a} ≠ {ma_b}')
    if ma_b == 75:
        lech.append('bản Rust nhường')
    ca = {p.relative_to(tam / 'py').as_posix() for p in (tam / 'py').rglob('*') if p.is_file()}
    cb = {p.relative_to(tam / 'rs').as_posix() for p in (tam / 'rs').rglob('*') if p.is_file()}
    bo = re.compile(r'(ra_soat_moi|canh_bao_tiep_nhan)_\d{8}_\d{6}')
    ca2, cb2 = {bo.sub(r'\1_<giờ>', x) for x in ca}, {bo.sub(r'\1_<giờ>', x) for x in cb}
    if ca2 != cb2:
        lech.append(f'cây: thiếu {len(ca2 - cb2)}, thừa {len(cb2 - ca2)}')
    import trung_tam.so_xlsx as SX  # noqa: E402
    n_json = n_xlsx = 0
    for r in sorted(ca & cb):
        fa, fb = tam / 'py' / r, tam / 'rs' / r
        if r.endswith('.json'):
            n_json += 1
            ja, jb = json.loads(fa.read_text(encoding='utf-8')), json.loads(fb.read_text(encoding='utf-8'))
            l2 = []
            so_json(bo_gio(ja), bo_gio(jb), l2)
            lech += [f'{Path(r).name if "/ho_so/" not in r else "ho_so/*.json"} {x}' for x in sorted(set(l2))]
        elif r.endswith('.xlsx'):
            n_xlsx += 1
            l2 = SX.number_of(fa, fb) if hasattr(SX, 'number_of') else []
            lech += [f'xlsx {x}' for x in l2]
        elif fa.read_bytes() != fb.read_bytes() and not r.endswith(('.txt',)):
            lech.append(f'byte khác: {Path(r).suffix}')
    tuy = 'Đang tính nốt tọa độ ô'                     # có hay không tùy luồng nền xong trước hay sau vòng OCR
    if os.environ.get('BANIN_LOI_RUST_TEP'):          # bản Python dùng máy đọc Rust qua module: may_doc() rỗng → 'trên máy này'
        out_a = re.sub(r'RapidOCR chạy .*', 'RapidOCR chạy <máy>', out_a)
        out_b = re.sub(r'RapidOCR chạy .*', 'RapidOCR chạy <máy>', out_b)
    la = sorted(SO_GIAY.sub('<t>', x) for x in out_a.splitlines() if tuy not in x)
    lb = sorted(SO_GIAY.sub('<t>', x) for x in out_b.splitlines() if tuy not in x)
    if la != lb:
        lech.append(f'log: {len(set(la) ^ set(lb))} dòng khác')
        for x in sorted(set(la) ^ set(lb))[:0]:
            print('  ', x)
    print(f'{len(ho_so)} hồ sơ, {len(bang.trang)} trang; mã thoát py {ma_a} rs {ma_b}; yêu cầu LLM py {y_a} rs {y_b}; '
          f'{n_json} JSON, {n_xlsx} xlsx so; py {g_a:.1f} s, rs {g_b:.1f} s; {len(lech)} lệch')
    for x in lech[:40]:
        print('  ✗', x)
    if os.environ.get('SO_GIU') != '1':
        shutil.rmtree(tam, ignore_errors=True)
    return 1 if lech else 0


if __name__ == '__main__':
    sys.exit(main())
