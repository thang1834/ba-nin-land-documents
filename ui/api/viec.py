"""Chạy việc cho máy chủ giao diện (JobService — 10-tong-hop.md mục 3, 02-ha-tang.md mục 2 và D.3–D.4, D.20–D.24, D.75–D.83).

Bọc ĐÚNG MỘT JobRunner (ui/core/runner.py, get_runner()) — mỗi lúc một việc cho cả ứng dụng. Không sửa runner.py (phiên sửa lõi làm):
- log có số thứ tự: bộ đệm dòng của runner được thay bằng deque đếm tổng số dòng đã thêm (_DemDong) → SPA hỏi "phần sau dòng K";
- máy chủ tự dựng lệnh ở tuyến của trang, gọi JobService.chay(...): luôn truyền GTDD_DIA_BAN và GTDD_DATA_ROOT của app cho tiến trình
  con (test API không bao giờ chạy script trên data/ thật — 02 D.23); trạng thái KHÔNG lộ argv, đường dẫn log, mã thoát, pid
  (02 D.75), nhưng kèm dữ liệu việc (loại, địa bàn, phiên, đơn vị, bộ…) và đường dẫn kết quả do máy chủ giữ;
- "xong" tính khi luồng đọc log của runner kết thúc (đủ dòng cuối), không chỉ khi tiến trình thoát (10-tong-hop T21);
- dừng rẽ theo loại việc: trang đăng ký móc dừng (Đọc bản đồ tắt MicroStation, kho đang đẩy thì không dừng…), mặc định runner.stop().
"""

import secrets
import threading
from collections import deque
from datetime import datetime

from core import commands, logview, tien_trinh

from api.loi import DANG_CHAY_VIEC, LoiApi

DONG_TOI_DA = 2000                     # một lần hỏi log trả tối đa ngần này dòng


class _DemDong(deque):
    """deque của runner kèm `tong` = số dòng đã thêm từ đầu tiến trình (không giảm khi clear / khi dòng cũ bị đẩy ra)."""

    def __init__(self, it=(), maxlen=None):
        super().__init__(it, maxlen)
        self.tong = len(self)

    def append(self, x):
        super().append(x)
        self.tong += 1


def gio(t):
    return t.strftime('%d/%m/%Y %H:%M') if t else ''


def dong_log(so, chu):
    """Một dòng log cho SPA: số thứ tự, chữ, lớp màu (logview.classify); `an` = dòng nhiễu (UserWarning, site-packages… — logview.render
    hide_noise ẩn); `ma` + `nhom` khi dòng thuộc một hồ sơ Bước 4 (logview._ma_cua_dong: done / err / start / page / page_loi) để LogView
    gom khối theo hồ sơ như logview.nhom_ho_so; `err_tail` của dòng ✗ "K/N trang chưa OCR — nguyên nhân"."""
    lop = logview.classify(chu)
    d = {'so': so, 'chu': chu, 'lop': lop}
    if lop == 'dim' and chu.strip():
        d['an'] = True
        return d
    ma, nhom = logview._ma_cua_dong(chu)
    if ma:
        d['ma'], d['nhom'] = ma, nhom
        if nhom == 'err':
            m = logview.ERR_RE.match(chu)
            d['err_k'], d['err_tail'] = int(m.group('k')), f'{m.group("k")}/{m.group("n")} trang chưa OCR{m.group("tail").rstrip()}'
        elif nhom == 'start':
            d['tong'] = int(logview.START_RE.match(chu).group('n'))
    return d


def thoi_gian(giay):
    s = int(max(0, giay))
    return f'{s // 60} phút {s % 60} giây'


class JobService:
    def __init__(self, runner, root):
        self.runner = runner
        self.root = root
        self._khoa = threading.Lock()
        self._viec = {}                   # started_at của runner → {'loai', 'du_lieu', 'ket_qua_duong_dan', 'dung'}
        self._moc_dung = {}               # loai → hàm(job_service, viec) -> None (tự dừng) — ném LoiApi để từ chối
        with runner._lock:
            if not hasattr(runner._lines, 'tong'):      # đã bọc (cả bởi _DemDong của bản mã trước lần nạp lại): giữ bộ đếm
                runner._lines = _DemDong(runner._lines, maxlen=runner._lines.maxlen)
        if not hasattr(runner, 'ma_may_chu'):           # dấu của TIẾN TRÌNH máy chủ: runner sống suốt tiến trình (qua mọi lần nạp lại code),
            runner.ma_may_chu = secrets.token_hex(4)    # khởi động lại thì đổi — SPA nhận ra việc đang chạy đã bị ngắt (không lộ pid)

    # ---- đăng ký của trang
    def dang_ky_dung(self, loai, ham):
        """Trang có việc cần dừng đặc biệt (Đọc bản đồ: tắt MicroStation theo PID, bỏ raw dở; kho đang đẩy: từ chối) gọi khi import."""
        self._moc_dung[loai] = ham

    # ---- trạng thái
    def _pump_xong(self):
        t = self.runner._thread
        return t is None or not t.is_alive()

    def dang_chay(self):
        r = self.runner
        return r.is_running() or (r.started_at is not None and not self._pump_xong())

    def viec_hien_tai(self):
        """{'loai', 'du_lieu', …} của việc gần nhất nếu do JobService chạy; None nếu chưa chạy gì."""
        r = self.runner
        return self._viec.get(r.started_at) if r.started_at else None

    def nhan_dang_chay(self):
        return self.runner.label if self.dang_chay() else ''

    def can_ranh(self):
        """BusyGuard: đang có việc → 423 dang_chay_viec với đúng câu của runner.start (02 D.4)."""
        if self.dang_chay():
            raise LoiApi(423, DANG_CHAY_VIEC, f'Đang chạy: {self.runner.label}. Dừng việc đó hoặc chờ xong.')

    def trang_thai(self, dong=0):
        r = self.runner
        s = r.status()
        dang = self.dang_chay()
        v = self.viec_hien_tai() or {}
        ket_qua = None
        if r.started_at is not None and not dang:
            ket_qua = 'dung' if v.get('dung') else ('xong' if r.returncode == 0 else 'loi')
        with r._lock:
            dong_ds = list(r._lines)
            tong = r._lines.tong
        out = {
            'dang_chay': dang, 'nhan': r.label, 'ma_viec': r.started_at.isoformat() if r.started_at else '',
            'da_chay': s['elapsed'], 'ket_qua': ket_qua, 'so_viec_xong': r.finished_count(),
            'bat_dau_luc': gio(r.started_at), 'ket_thuc_luc': gio(r.ended_at),
            'loai': v.get('loai', ''), 'du_lieu': dict(v.get('du_lieu') or {}), 'tong_dong': tong, 'may_chu': r.ma_may_chu,
        }
        out['dau_vet'] = f'{out["ma_viec"]}|{tong}|{out["so_viec_xong"]}|{int(dang)}'
        # (luồng, bước, đơn vị OCR) của việc đọc từ argv (đúng cả việc do trang Tiếp nhận / tab khác bấm, cả khi bọc bộ chạy kho) — trang
        # Chạy bước nhận việc của luồng mình, khóa 📎 của đơn vị đang OCR; không lộ argv (02 D.75)
        vt = commands.viec_thuoc(s)
        out['buoc'] = ({'luong': vt[0], 'so': vt[1], 'don_vi': commands.don_vi_cua_viec({**s, 'running': dang})}
                       if vt is not None else None)
        if dang:
            giay = (datetime.now() - r.started_at).total_seconds() if r.started_at else None
            qua_kho = bool(v.get('du_lieu', {}).get('qua_kho')) or tien_trinh.mo_goi_kho(list(s.get('argv') or [])) != list(s.get('argv') or [])
            td = tien_trinh.doc_tien_do(dong_ds[-400:], giay_troi=giay, kho=qua_kho)
            td['thanh_pha'] = tien_trinh.thanh_pha_kho(td['pha_kho']) if td['pha_kho'] else ''     # ✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm
            out['tien_do'] = td
        if ket_qua in ('loi', 'dung'):
            from core import thong_bao
            out['dong_loi'] = [c for c in (thong_bao.dong_log(x) for x in tien_trinh.tom_tat_log(dong_ds)['loi']) if c]
        if dong:
            dau = tong - len(dong_ds) + 1
            n = min(int(dong), len(dong_ds))
            out['dong_cuoi'] = [dong_log(dau + i, x) for i, x in enumerate(dong_ds[len(dong_ds) - n:], len(dong_ds) - n)]
        return out

    def log(self, sau=0):
        """Dòng có số thứ tự > sau (tối đa DONG_TOI_DA dòng cuối). `mat` = có dòng sau `sau` đã trôi khỏi bộ đệm 5000 dòng."""
        r = self.runner
        with r._lock:
            ds = list(r._lines)
            tong = r._lines.tong
        dau = tong - len(ds) + 1
        tu = max(int(sau) + 1, dau, tong - DONG_TOI_DA + 1)
        return {'ma_viec': r.started_at.isoformat() if r.started_at else '', 'tong': tong, 'mat': int(sau) + 1 < tu and int(sau) < tong,
                'dong': [dong_log(i, ds[i - dau]) for i in range(tu, tong + 1)]}

    def tai_log(self):
        """(tên .txt, bytes UTF-8 có BOM) của log việc HIỆN TẠI — không nhận đường dẫn từ máy khách (02 D.80)."""
        r = self.runner
        if not r.log_file:
            raise LoiApi(404, 'khong_co', 'Chưa có việc nào chạy — chưa có log để tải.')
        return logview.ten_tai(r.log_file), logview.noi_dung_tai(r.log_file, dang_ghi=r.tail(5000))

    # ---- chạy / dừng
    def chay(self, loai, nhan, script, args, du_lieu=None, dia_ban=None, ket_qua_duong_dan=None, env_them=None):
        """Chạy scripts/<script> qua runner. dia_ban → GTDD_DIA_BAN của tiến trình con; luôn kèm GTDD_DATA_ROOT = gốc dữ liệu của app.
        Đang bận → 423 (câu của runner). → trạng thái."""
        env = {'GTDD_DATA_ROOT': str(self.root), **(env_them or {})}
        if dia_ban:
            env['GTDD_DIA_BAN'] = dia_ban
        with self._khoa:
            self.can_ranh()
            try:
                self.runner.start(nhan, script, list(args), extra_env=env)
            except RuntimeError as e:
                if self.dang_chay():                    # việc khác vừa chen vào
                    raise LoiApi(423, DANG_CHAY_VIEC, str(e)) from None
                raise LoiApi(503, 'khong_khoi_chay', str(e)) from None     # không tạo được tiến trình (Popen lỗi, PR #135): không phải "đang chạy"
            self._viec[self.runner.started_at] = {'loai': loai, 'du_lieu': dict(du_lieu or {}, **({'dia_ban': dia_ban} if dia_ban else {})),
                                                  'ket_qua_duong_dan': ket_qua_duong_dan, 'dung': False}
            for k in list(self._viec)[:-20]:
                self._viec.pop(k, None)
        return self.trang_thai()

    def dung(self):
        """⏹ Dừng (sau Xác nhận dừng ở trình duyệt): móc dừng theo loại nếu trang đăng ký, không thì runner.stop(). → đã dừng gì không."""
        with self._khoa:
            if not self.dang_chay():
                return False
            v = self.viec_hien_tai() or {}
            moc = self._moc_dung.get(v.get('loai'))
            try:
                if moc is not None:
                    moc(self, v)
                else:
                    self.runner.stop()
            finally:
                v['dung'] = True              # móc dừng ném lỗi (taskkill, file PID) thì khung việc vẫn hiện "đã dừng" (11/11/2026)
        return True
