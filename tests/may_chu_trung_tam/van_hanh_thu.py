"""Chạy trung_tam/trien_khai/van_hanh.py trên máy thử, cùng chỗ vá với chế độ thử của bản Rust (`BANIN_VAN_HANH_THU=<file JSON>`,
rust/crates/van_hanh/src/moi.rs) — để test_van_hanh_rust.py so hai bản trên cùng kịch bản:

- mọi đường dẫn tuyệt đối của máy chủ đặt dưới `goc`; gói cấu hình giữ tên trong gói như máy thật;
- gọi Google (https://www.googleapis.com, https://oauth2.googleapis.com) và API 127.0.0.1:8600 sang máy chủ giả;
- liên kết mềm ghi vào `<goc>/.lien_ket.json` khi `lien_ket_gia` (Windows không tạo được liên kết mềm);
- `os.geteuid() == 0`; `_la_root()` theo `root`; phần trăm đĩa qua `stat -f` (lệnh giả) như bản Rust.

Không phải test (pytest không gom). Dùng: python -X utf8 van_hanh_thu.py <tham số của banin-van-hanh>."""

import importlib.util
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = json.loads(Path(os.environ['BANIN_VAN_HANH_THU']).read_text(encoding='utf-8'))
GOC = Path(CFG['goc'])
sys.path.insert(0, str(ROOT / 'scripts'))           # kho.drive_rest (máy chủ: /opt/banin/app/scripts)


def g(p):
    return GOC.joinpath(*[x for x in str(p).replace('\\', '/').split('/') if x])


def nap():
    spec = importlib.util.spec_from_file_location('van_hanh', ROOT / 'trung_tam' / 'trien_khai' / 'van_hanh.py')
    vh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vh)
    doi = {}
    for ten in ('TEP_ENV', 'TEP_TOKEN', 'THU_MUC_TT', 'KHO_TEP', 'TEP_SO_DO', 'MA_SCRIPTS', 'TEP_ENV_TT', 'RUST_GOC', 'TEP_RUST_ENV', 'TEP_CUA_TUYEN', 'TEP_KHOA',
                'CADDYFILE', 'APP'):
        doi[id(getattr(vh, ten))] = g(getattr(vh, ten))
        setattr(vh, ten, doi[id(getattr(vh, ten))])
    # giá trị mặc định của hàm (doc_env(tep=TEP_ENV), tep_kho(goc=KHO_TEP), kiem_rust(ma=APP)…) gắn lúc định nghĩa: đổi theo
    for f in list(vars(vh).values()):
        if callable(f) and getattr(f, '__defaults__', None):
            f.__defaults__ = tuple(doi.get(id(x), x) for x in f.__defaults__)
    vh.PY_MAY = str(g(vh.PY_MAY))
    vh.CONG_API, vh.CONG_CUA = CFG['cong_api'], CFG['cong_cua']
    goi_cu = vh.GOI_HE_THONG

    def goi_he_thong(dich, cac_duong=goi_cu):
        with tarfile.open(dich, 'w:gz') as tar:
            for d in cac_duong:
                if g(d).exists():
                    tar.add(g(d), arcname=d.lstrip('/'))
    vh.goi_he_thong = goi_he_thong

    def phan_tram_dia(duong='/'):
        r = subprocess.run(['stat', '-f', '-c', '%b %f %S', duong], capture_output=True, text=True, check=True)
        b, f, s = map(int, r.stdout.split())
        return round((b - f) * s * 100 / (b * s), 1)
    vh.phan_tram_dia = phan_tram_dia
    vh.os.geteuid = lambda: 0
    vh._la_root = lambda: bool(CFG.get('root'))

    if CFG.get('lien_ket_gia'):
        tep = GOC / '.lien_ket.json'

        def bang():
            try:
                return json.loads(tep.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                return {}

        def khoa(p):
            return str(p).replace('\\', '/')

        def dat(p, dich):
            b = bang()
            b[khoa(p)] = dich
            tep.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding='utf-8')
        islink, lexists = os.path.islink, os.path.lexists
        vh._doc_lien_ket = lambda p: bang().get(khoa(p))
        vh._dat_lien_ket = dat
        os.path.islink = lambda p: khoa(p) in bang() or islink(p)
        os.path.lexists = lambda p: khoa(p) in bang() or lexists(p)

    import requests
    goc_req = requests.Session.request

    def request(self, method, url, *a, **kw):
        for cu in ('https://www.googleapis.com', 'https://oauth2.googleapis.com'):
            if url.startswith(cu):
                url = CFG['google'] + url[len(cu):]
        if url.startswith('http://127.0.0.1:8600'):
            url = f'http://127.0.0.1:{CFG["cong_api"]}' + url[len('http://127.0.0.1:8600'):]
        return goc_req(self, method, url, *a, **kw)
    requests.Session.request = request
    return vh


if __name__ == '__main__':
    nap().main(sys.argv[1:])
