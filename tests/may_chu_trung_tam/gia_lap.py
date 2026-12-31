"""Phần giả của máy chủ thử — thứ ngoài tầm test: Google, trình duyệt in PDF, đọc thẻ CCCD, đọc mã bìa. Một bản cho cả hai chế độ chạy test
(conftest.py): trong tiến trình thì conftest cài bằng monkeypatch; HTTP thật thì máy chủ thử (may_chu_thu.py) cài lúc khởi động. Cả hai
đọc / ghi một thư mục, nên máy chủ viết bằng ngôn ngữ khác muốn chạy bộ test này chỉ cần làm đúng hợp đồng dưới ở bản dựng để thử.

HỢP ĐỒNG (chế độ HTTP thật)
- POST /api/v1/dang-nhap/google không gọi Google; id_token là `gia:<email>` (email đã xác minh, không kèm tên), `gia-ten:<email>` (kèm tên
  "Tên Google"), `chua-xac-minh:<email>` hay chuỗi khác (401 token_sai). Có biến BANIN_THU_ID_TOKEN_THAT thì giữ hàm kiểm thật
  (xac_thuc.check_google — chữ ký, aud, iss, hạn): test_cua_rust_dang_nhap.py ký ID token bằng khóa giả, khóa phát từ máy chủ Google giả
  (GOOGLE_GIA), không gọi Google thật.
- Thư mục BANIN_THU_GIA_LAP: `<hàm>.json` là kết quả phải trả của hàm đó, đọc lại ở MỖI lần gọi (test đổi giữa chừng). Không có tệp =
  hàm chạy thật; riêng read_code không có tệp = không đọc mã bìa. Mỗi lần gọi ghi thêm một tệp `goi/<hàm>/<số thứ tự 6 chữ số>.bin`, ghi
  xong mới đổi sang tên đó (test đọc ngay không thấy tệp dở).
      hàm              kết quả                                                         nội dung ghi
      find_browser     {"co": true | false}                                            (không ghi)
      pdf_from_html    {"pdf": base64} | {"loi": câu}                                  HTML (utf-8)
      split_pdf        {"don": base64, "gt": base64}                                   PDF nhận được
      scan_card        {"anh": base64, "cat", "canh_bao"} | {"loi": câu ảnh hỏng}      ảnh nhận được
      read_cccd        {các trường CCCD}                                               rỗng
      read_code        {"ma", "can_kiem", "ung_vien", "ly_do"}                         ảnh bìa
      read_code_region      {"ma", "ung_vien"}                                              vùng (JSON)
- Việc nền của một yêu cầu (chạy sau khi đã trả lời: dò thẻ GT, báo máy tính ảnh tripod…) xong rồi mới gửi nốt khúc cuối
  của trả lời — như TestClient: test hỏi tiếp là thấy kết quả. Đọc mã bìa là việc `doc_bia` trong hàng việc (máy làm việc của máy chủ
  làm — KT-5): khi có tệp read_code, máy chủ thử cũng tự làm hết các việc đó (lam_doc_bia) trước khi gửi khúc cuối.
- Không chạy lịch nền (Báo cáo ngày 23:00, đồng bộ Sheet), không nối Drive, không đọc .secrets/."""

import base64
import json
import os
import shutil
import time
from collections.abc import Sequence
from pathlib import Path

HAM = ('find_browser', 'pdf_from_html', 'split_pdf', 'scan_card', 'read_cccd', 'read_code', 'read_code_region')


def check_google(token, _ids):
    """Thay xac_thuc.check_google."""
    from trung_tam.loi import ApiError
    loai, _, email = token.partition(':')
    if loai in ('gia', 'gia-ten'):
        return {'email': email, 'email_verified': True, **({'name': 'Tên Google'} if loai == 'gia-ten' else {})}
    if loai == 'chua-xac-minh':
        raise ApiError(401, 'token_sai', 'Tài khoản Google chưa xác minh email — không dùng được.')
    raise ApiError(401, 'token_sai', 'Đăng nhập Google không hợp lệ hoặc đã hết hạn — đăng nhập lại.')


def b64(b):
    return base64.b64encode(b).decode('ascii')


class CacLan(Sequence):
    """Các lần gọi một hàm giả, theo thứ tự — đọc lại thư mục mỗi lần xem (như danh sách mà hàm giả thêm dần vào)."""

    def __init__(self, thu_muc, doc):
        self.thu_muc, self.doc = thu_muc, doc

    def _ds(self):
        return sorted(self.thu_muc.glob('*.bin'))

    def __len__(self):
        return len(self._ds())

    def __getitem__(self, i):
        return self.doc(self._ds()[i].read_bytes())

    def __eq__(self, khac):
        return list(self) == list(khac)


class GiaLap:
    """Kết quả đặt sẵn và các lần gọi, trong một thư mục."""

    def __init__(self, thu_muc):
        self.thu_muc = Path(thu_muc)
        (self.thu_muc / 'goi').mkdir(parents=True, exist_ok=True)

    # ---- phía test
    def dat(self, ham, **kq):
        assert ham in HAM
        tam = self.thu_muc / f'{ham}.tam'
        tam.write_text(json.dumps(kq, ensure_ascii=False), encoding='utf-8')
        os.replace(tam, self.thu_muc / f'{ham}.json')

    def cac_lan(self, ham, doc=bytes):
        return CacLan(self.thu_muc / 'goi' / ham, doc)

    def xoa(self):
        for f in self.thu_muc.iterdir():
            shutil.rmtree(f, ignore_errors=True) if f.is_dir() else f.unlink(missing_ok=True)
        (self.thu_muc / 'goi').mkdir(exist_ok=True)

    # ---- phía máy chủ
    def get(self, ham):
        f = self.thu_muc / f'{ham}.json'
        return json.loads(f.read_text(encoding='utf-8')) if f.is_file() else None

    def ghi(self, ham, du_lieu):
        tm = self.thu_muc / 'goi' / ham
        tm.mkdir(parents=True, exist_ok=True)
        tam = tm / f'{time.monotonic_ns()}.tam'
        tam.write_bytes(du_lieu)
        os.replace(tam, tm / f'{len(list(tm.glob("*.bin"))) + 1:06d}.bin')


def lam_doc_bia(app):
    """Máy làm việc của máy chủ làm hết việc đọc mã bìa đang chờ (trung_tam/lam_viec.py, chỉ loại doc_bia) — máy chủ thử (cả hai chế
    độ) gọi sau mỗi yêu cầu khi đang đọc mã bìa (app.state.read_cover_code), để test hỏi tiếp là thấy mã như khi còn đọc trong tiến trình API.
    app.state.auto_cover_read = False (test tự điều khiển máy làm việc) thì thôi."""
    if not hasattr(app, 'state'):                       # app bọc trong lớp đo của test (vd DemThan): lấy app bên trong
        app = getattr(app, 'app', None)
    if app is None or not (getattr(app.state, 'read_cover_code', False) and getattr(app.state, 'auto_cover_read', True)):
        return
    from trung_tam import lam_viec
    from trung_tam import tiep_nhan as TN
    while lam_viec.run_one_job(app.state.session_factory, app.state.file_store, all_kind=(TN.JOB_KIND_COVER,)) is not None:
        pass


def cai(gl, dat):
    """Cài các hàm giả: dat(đối tượng, tên, hàm mới) là monkeypatch.setattr (trong tiến trình) hay setattr (máy chủ thử)."""
    from trung_tam import tiep_nhan as TN
    from trung_tam import xac_thuc
    from trung_tam.routers import nhap_don as ND
    DD, cccd, goi_y_ma, anh = ND.error()[0], TN.mod('cccd'), TN.mod('goi_y_ma'), TN.mod('anh')
    b = base64.b64decode

    def gia(mod, ten, tra, ghi):
        that = getattr(mod, ten)

        def ham(*a, **k):
            kq = gl.get(ten)
            if kq is None:
                return that(*a, **k)
            if ghi is not None:
                gl.ghi(ten, ghi(*a, **k))
            return tra(kq)
        dat(mod, ten, ham)

    def pdf(kq):
        if 'loi' in kq:
            raise DD.PdfError(kq['loi'])
        return b(kq['pdf'])

    def the(kq):
        if 'loi' in kq:
            raise anh.BrokenImage(kq['loi'])
        return {**kq, 'anh': b(kq['anh'])}

    if not os.environ.get('BANIN_THU_ID_TOKEN_THAT'):
        dat(xac_thuc, 'check_google', check_google)
    gia(DD, 'find_browser', lambda kq: '/trinh/duyet' if kq['co'] else None, None)
    gia(DD, 'pdf_from_html', pdf, lambda h, *a, **k: h.encode('utf-8'))
    gia(DD, 'split_pdf', lambda kq: (b(kq['don']), b(kq['gt'])), lambda p, *a, **k: p)
    gia(cccd, 'scan_card', the, lambda jpeg, *a, **k: jpeg)
    gia(cccd, 'read_cccd', dict, lambda *a, **k: b'')
    gia(goi_y_ma, 'read_code', dict, lambda anh, *a, **k: anh)
    gia(goi_y_ma, 'read_code_region', dict, lambda anh, v, *a, **k: json.dumps(v).encode('utf-8'))
