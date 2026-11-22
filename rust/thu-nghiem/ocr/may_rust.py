"""Gọi chương trình Rust `thu-nghiem-ocr` qua ống (ảnh và chữ không ghi ra đĩa)."""
import json
import os
import subprocess
import sys
from pathlib import Path

GOI = Path(sys.prefix) / 'Lib' / 'site-packages'
MO_HINH = GOI / 'rapidocr' / 'models'
ORT = GOI / 'onnxruntime' / 'capi' / 'onnxruntime.dll'


class MayRust:
    def __init__(self, exe, ort=ORT):
        self.p = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={**os.environ, 'ORT_DYLIB_PATH': str(ort)})

    def goi(self, lenh, du=b'', **kw):
        """→ (dict trả lời, bytes kèm)."""
        self.p.stdin.write(json.dumps({'lenh': lenh, 'n': len(du), **kw}).encode() + b'\n')
        self.p.stdin.write(du)
        self.p.stdin.flush()
        dong = self.p.stdout.readline()
        if not dong:
            raise RuntimeError(f'chương trình Rust dừng, mã {self.p.wait()}')
        j = json.loads(dong)
        if 'loi' in j:
            raise RuntimeError(j['loi'])
        return j, self.p.stdout.read(j['n'])

    def nap(self, may='cpu', luong=8):
        return self.goi('nap', may=may, luong=luong, mo_hinh=str(MO_HINH), cuda=str(GOI / 'nvidia' / 'cu13' / 'bin' / 'x86_64'),
                        cudnn=str(GOI / 'nvidia' / 'cudnn' / 'bin'))[0]

    def dong(self):
        self.p.stdin.close()
        self.p.wait()
