"""
Nhật ký sự kiện chung trên kho: mỗi lần chạy (job) một file _he_thong/su_kien/<yyyy-mm-dd>/<máy>_<job>.jsonl, chỉ job đó ghi (ghi
đè cả file ở mốc mỗi pha) nên không có hai người ghi cùng một file. Mỗi dòng: lúc, máy, email, job, hành động, chi tiết. Bổ
sung cho lịch sử phiên bản của Drive (vốn đã ghi đúng email người sửa): biết job nào đã kéo/đẩy/kiểm gì, lỗi ở đâu.
"""

import json
from datetime import date, datetime, timedelta

THU_MUC = '_he_thong/su_kien'


class NhatKySuKien:
    def __init__(self, kho, job):
        self.kho, self.job = kho, job
        self.duong_dan = f'{THU_MUC}/{date.today():%Y-%m-%d}/{kho.ai.may}_{job}.jsonl'
        self.dong = []

    def ghi(self, hanh_dong, **chi_tiet):
        self.dong.append({'luc': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), 'may': self.kho.ai.may, 'email': self.kho.ai.email,
                          'job': self.job, 'hanh_dong': hanh_dong, **chi_tiet})

    def day(self):
        """Ghi cả nhật ký của job lên kho (gọi ở mốc mỗi pha)."""
        if self.dong:
            self.kho.ghi_bytes(self.duong_dan, ('\n'.join(json.dumps(d, ensure_ascii=False) for d in self.dong) + '\n')
                               .encode('utf-8'))


def doc_su_kien(kho, tu, den=None):
    """Mọi sự kiện từ ngày tu tới ngày den (date, mặc định = tu), xếp theo thời điểm."""
    den = den or tu
    out, ngay = [], tu
    while ngay <= den:
        for t in kho.liet_ke(f'{THU_MUC}/{ngay:%Y-%m-%d}'):
            if t.duong_dan.endswith('.jsonl'):
                out += [json.loads(x) for x in kho.doc_bytes(t.duong_dan).decode('utf-8').splitlines() if x.strip()]
        ngay += timedelta(days=1)
    return sorted(out, key=lambda d: d.get('luc', ''))
