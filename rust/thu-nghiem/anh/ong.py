"""Ống nói chuyện với chương trình Rust (dùng chung cho kiem_phep.py, so_sanh.py): không ghi điểm ảnh ra đĩa."""

import json
import subprocess

import numpy as np


class Ong:
    def __init__(self, exe):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def goi(self, lenh, *mang, so=(), **them):
        """mang: mảng numpy / bytes gửi kèm; mảng numpy đầu tiên cho w, h, c. → dict trả lời, 'd' = mảng numpy (u8 / f4) hay bytes."""
        dau = {'lenh': lenh, 'so': [float(x) for x in so], 'n': [m.nbytes if isinstance(m, np.ndarray) else len(m) for m in mang], **them}
        if mang and isinstance(mang[0], np.ndarray):
            a = mang[0]
            dau.update(w=a.shape[1], h=a.shape[0], c=a.shape[2] if a.ndim == 3 else 1)
        self.p.stdin.write((json.dumps(dau) + '\n').encode())
        for m in mang:
            self.p.stdin.write(np.ascontiguousarray(m).tobytes() if isinstance(m, np.ndarray) else m)
        self.p.stdin.flush()
        tra = json.loads(self.p.stdout.readline())
        b = self.p.stdout.read(tra['n']) if tra['n'] else b''
        if 'loi' in tra:
            raise RuntimeError(f'{lenh}: {tra["loi"]}')
        if 'kieu' in tra:
            a = np.frombuffer(b, {"u8": np.uint8, "f4": np.float32}[tra["kieu"]])
            tra['d'] = a.reshape((tra['h'], tra['w'], tra['c']) if tra['c'] > 1 else (tra['h'], tra['w']))
        else:
            tra['d'] = b
        return tra

    def dong(self):
        self.p.stdin.close()
        self.p.wait()
