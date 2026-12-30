"""python -m trung_tam.tho <lệnh> --may-chu <địa chỉ> — MÁY THỢ: máy Windows quản trị (GPU, MicroStation, RapidOCR, khóa 9router) nhận việc
nặng từ hàng đợi của máy chủ trung tâm (trung_tam/viec.py), chạy NGUYÊN script cũ trên một vùng tạm rồi trả kết quả lên. Người dùng ở nơi
khác bấm trong app là việc được xếp; không ai phải ngồi ở máy quản trị. Phần máy chủ: trung_tam/may_tho.py, trung_tam/routers/tho.py.

  dang-ky   cấp khóa thợ cho máy này (một lần): dùng phiên app Bá Nin của Gmail QUẢN TRỊ đã đăng nhập trên máy (hoặc TRUNG_TAM_PHIEN),
            khóa lưu vào Windows Credential Manager mục "khoa tho <địa chỉ máy chủ>.BaNin". Thu hồi: thu hồi thiết bị "Máy thợ …" ở trang
            quản trị người dùng / thiết bị — máy thợ dừng ở lần gọi kế tiếp. Credential Manager không ghi được (thử trước khi xin cấp
            khóa) thì dừng, không cấp khóa; --in-khoa: không lưu mà in khóa ra màn hình một lần để tự đặt vào TRUNG_TAM_KHOA_THO —
            mặc định khóa không bao giờ hiện ra màn hình.
  chay      vòng nhận việc: hỏi việc → làm → hỏi tiếp; hàng đợi trống thì nghỉ --nghi giây. Mã nguồn đổi (git pull) lúc rảnh → thoát mã 3
            để vỏ giu-chay chạy lại bằng bản mới. Một máy chỉ chạy một bản.
  cai-tu-chay   đăng ký tác vụ Task Scheduler "BaNin\\May tho": khi đăng nhập Windows chạy nền (pythonw, không cửa sổ) vỏ giu-chay — vỏ
            chạy `chay` và chạy lại khi nó thoát; nhật ký %LOCALAPPDATA%\\BaNin\\tho\\nhat_ky.txt. Chạy lại lệnh này khi đổi tham số.
  go-tu-chay    gỡ tác vụ đó (dừng máy thợ nền).

Mỗi việc: nhận (hạn thuê 5 phút) → một luồng gia hạn mỗi phút kèm tiến độ (máy chủ phát sự kiện `viec` cho app) → làm → báo xong / lỗi.
Nhật ký của script đang chạy (17/11/2026) đi kèm luồng gia hạn đó: có dòng mới thì cứ NHIP_NHAT_KY giây gửi một lô (≤ TRAN_LO_NHAT_KY dòng,
POST /api/v1/tho/viec/{id}/nhat-ky — kiêm gia hạn) thay cho lần gia hạn thường; máy chủ bản cũ không có tuyến đó thì thôi gửi nhật ký.
Gia hạn nhận 409 mat_viec (việc bị hủy, hoặc máy treo quá hạn và máy khác đã nhận) → dừng script đang chạy (cả cây tiến trình), bỏ kết
quả, không gửi gì thêm.

Loại việc làm được: `ocr` (Bước 4 — scripts/4_ocr_processor.py --don-vi, cả --loai ddk), `doc_ban_do` (đọc .dgn bằng MicroStation —
scripts/xuat_ban_do.py trên cây tệp của địa bàn, trung_tam/tep_dia_ban.py; tờ vào bảng bản đồ của máy chủ), `doi_ten_doc` / `doi_ten_doi` (Đổi tên theo mã GCN
trên thư mục nằm ở máy thợ — khai bằng --thu-muc-doi-ten, hoặc thư mục bất kỳ khi chính chủ máy thợ xếp việc; chỉ máy được nhắm mới nhận;
trung_tam/tho_doi_ten.py), `day_len` (28/11/2026 — đẩy dữ liệu của một địa bàn từ data/ của chính máy này: chạy python -m trung_tam.day_len
<mã> --may-chu <máy chủ này> --keo-khai-bao bằng phiên app Bá Nin đã đăng nhập ở máy, việc máy chủ tự xếp sau Bước 1 thêm --bo-qua-ban-do;
mặc định chỉ nhận khi máy có data/<tỉnh>/<xã>/thon.json — máy quản trị — và báo máy chủ các địa bàn đó). Tham số: --loai (mặc định mọi loại máy này làm được; tác vụ Task Scheduler ghi cứng danh sách lúc cai-tu-chay — thêm loại mới
thì chạy lại cai-tu-chay), --workers (số hồ sơ OCR song song của Bước 4, mặc định 4 —
việc mang "Hồ sơ xử lý song song" của trang thì theo việc), --mot-lan (làm hết việc đang chờ rồi thoát), --nghi (mặc định 10).
OCR gọi 9router (18/11/2026): máy chủ chỉ cho quản trị viên xếp và nhắm máy thợ CỦA người xếp — mỗi lần hỏi việc máy thợ báo tên máy và
9router của máy này trả lời không (llm_ocr.check_connection, đệm 60 giây) để trang của quản trị viên hiện "9router trên máy này: …".
Khóa thợ đặt được bằng biến TRUNG_TAM_KHOA_THO thay cho Credential Manager.
Bước 1 (`buoc_1`) không còn ở máy thợ từ 18/11/2026 — máy làm việc của máy chủ chạy (trung_tam/buoc_1.py); `--loai buoc_1` của tác vụ
Task Scheduler cũ vẫn nhận nhưng bỏ qua."""

import argparse
import collections
import fnmatch
import hashlib
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
import zlib
from pathlib import Path

GOC_DU_AN = Path(__file__).resolve().parent.parent
BIEN_KHOA = 'TRUNG_TAM_KHOA_THO'
NGHI_GIA_HAN = 60                       # giây giữa hai lần gia hạn (hạn thuê 5 phút: lỡ 4 lần mới mất việc)
GIAY_THUE = 300
MA_THOAT_DOI_MA = 3                     # mã nguồn đã đổi lúc rảnh: vỏ chạy lại tiến trình
GIU_NHAT_KY = 6000
NHIP_NHAT_KY = 5                        # giây giữa hai lô nhật ký gửi trong lúc chạy (chỉ khi có dòng mới)
TRAN_LO_NHAT_KY = 500                   # dòng một lô (= may_tho.TRAN_DONG_MOT_LO); in nhanh hơn thì bỏ dòng cũ nhất, máy chủ ghi "…"
TRAN_KY_TU_DONG = 2000                  # ký tự một dòng gửi đi
nhat_ky = logging.getLogger('trung_tam.tho')


class MatViec(Exception):
    """Máy chủ báo máy này không còn giữ việc (409 mat_viec)."""


class LoiMayChu(Exception):
    """Gọi máy chủ không được — câu cho người đọc nhật ký máy thợ. `ma_http`: mã HTTP máy chủ trả (None: không tới được)."""

    def __init__(self, cau, ma_http=None):
        super().__init__(cau)
        self.ma_http = ma_http


class GoiLa(Exception):
    """Gói vùng tạm máy chủ gửi có thứ máy thợ không nhận (đường dẫn ra ngoài vùng tạm, chương trình / tham số ngoài danh sách cho
    phép) — việc báo lỗi kèm lý do, không chạy gì, không thử lại."""


# ------------------------------------------------------------------------------------------------------------ gọi máy chủ
class MayChu:
    """Lớp gọi API của máy chủ trung tâm bằng một httpx.Client đã gắn base_url + Authorization (test truyền TestClient). Lỗi mạng / 502–504
    thử lại 3 lần, lệnh ghi gửi lại đúng Idempotency-Key (máy chủ trả lại phản hồi cũ, không làm hai lần)."""

    def __init__(self, http):
        self.http = http

    def goi(self, method, duong, json=None, content=None, khoa_lap=None, thu=3):
        import httpx
        headers = {'Idempotency-Key': khoa_lap} if khoa_lap else {}
        r = None
        for lan in range(thu):
            try:
                r = self.http.request(method, duong, json=json, content=content, headers=headers)
            except httpx.TransportError as e:
                if lan == thu - 1:
                    raise LoiMayChu(f'không tới được máy chủ ({type(e).__name__})') from None
                time.sleep(2 * (lan + 1))
                continue
            if r.status_code in (502, 503, 504) and lan < thu - 1:
                time.sleep(2 * (lan + 1))
                continue
            break
        try:
            than = r.json()
        except ValueError:
            than = {}
        if r.status_code == 409 and isinstance(than, dict) and than.get('ma') == 'mat_viec':
            raise MatViec(than.get('loi') or 'mất việc')
        if r.status_code >= 400:
            raise LoiMayChu((than.get('loi') if isinstance(than, dict) else None) or f'máy chủ trả mã {r.status_code}', r.status_code)
        return than

    def gui(self, method, duong, json=None, content=None):
        """Dạng `gui` của trung_tam/day_len (lỗi → KhongDayDuoc) để dùng lại các hàm đẩy hồ sơ / tệp."""
        from trung_tam.day_len import KhongDayDuoc
        try:
            return self.goi(method, duong, json=json, content=content)
        except LoiMayChu as e:
            raise KhongDayDuoc(str(e)) from None

    def tai_ve(self, duong, dich):
        """GET tải thân về file `dich` theo khúc."""
        import httpx
        try:
            with self.http.stream('GET', duong) as r:
                if r.status_code >= 400:
                    r.read()
                    try:
                        than = r.json()
                    except ValueError:
                        than = {}
                    if r.status_code == 409 and than.get('ma') == 'mat_viec':
                        raise MatViec(than.get('loi') or 'mất việc')
                    raise LoiMayChu(than.get('loi') or f'máy chủ trả mã {r.status_code}')
                with open(dich, 'wb') as f:
                    for khuc in r.iter_bytes(1024 * 1024):
                        f.write(khuc)
        except httpx.TransportError as e:
            raise LoiMayChu(f'không tới được máy chủ ({type(e).__name__})') from None

    def nhan(self, cac_loai, giay_thue=GIAY_THUE, may=None):
        """Hỏi một việc; `may`: tên máy + tình trạng 9router của máy này (trang_thai_may) — máy chủ lưu để nhắm việc OCR của quản trị
        viên vào đúng máy và cho trang hiện "9router trên máy này" (máy chủ bản cũ bỏ qua khóa lạ)."""
        than = {'loai': list(cac_loai), 'giay_thue': giay_thue, **({'may': may} if may else {})}
        return self.goi('POST', '/api/v1/viec/nhan', json=than, khoa_lap=str(uuid.uuid4()))['viec']

    def gia_han(self, v, tien_do=None, thong_bao=None):
        return self.goi('POST', f'/api/v1/viec/{v["id"]}/gia-han', json={'lan_nhan': v['lan_nhan'], 'giay_thue': GIAY_THUE,
                                                                         'tien_do': tien_do, 'thong_bao': thong_bao})

    def nhat_ky(self, v, dau, dong, tien_do=None, thong_bao=None):
        """Một lô nhật ký kèm gia hạn (POST …/tho/viec/{id}/nhat-ky)."""
        return self.goi('POST', f'/api/v1/tho/viec/{v["id"]}/nhat-ky', json={'lan_nhan': v['lan_nhan'], 'giay_thue': GIAY_THUE, 'dau': dau,
                                                                             'dong': dong, 'tien_do': tien_do, 'thong_bao': thong_bao})

    def xong(self, v, ket_qua):
        return self.goi('POST', f'/api/v1/viec/{v["id"]}/xong', json={'lan_nhan': v['lan_nhan'], 'ket_qua': ket_qua},
                        khoa_lap=str(uuid.uuid4()))

    def bao_loi(self, v, cau, ket_qua=None, thu_lai=False):
        return self.goi('POST', f'/api/v1/viec/{v["id"]}/loi', json={'lan_nhan': v['lan_nhan'], 'loi': cau[:1000], 'thu_lai': thu_lai,
                                                                    'ket_qua': ket_qua}, khoa_lap=str(uuid.uuid4()))


class GiuViec:
    """Luồng nền gia hạn việc đang làm mỗi NGHI_GIA_HAN giây kèm tiến độ mới nhất. Máy chủ báo mất việc → đặt `mat`, gọi các hàm
    `khi_mat` (dừng script). Lỗi mạng chỉ ghi nhật ký: hạn thuê 5 phút đủ cho vài lần lỡ.
    Nhật ký chạy trực tiếp: chay_script đưa từng dòng của script vào `ghi`; có dòng chưa gửi thì cứ `nhip_nhat_ky` giây luồng này gửi một
    lô (≤ TRAN_LO_NHAT_KY dòng cuối, đánh số từ 1) bằng POST …/nhat-ky — lời gọi đó cũng gia hạn, nên không thêm yêu cầu nào. Máy chủ bản
    cũ (404 / 405) → thôi gửi nhật ký, chỉ gia hạn như trước."""

    def __init__(self, mc, v, nghi=NGHI_GIA_HAN, nhip_nhat_ky=NHIP_NHAT_KY):
        self.mc, self.v, self.nghi = mc, v, nghi
        self.nhip = max(0.01, min(nghi, nhip_nhat_ky))
        self.tien_do, self.thong_bao = 0, ''
        self.mat, self._dung = threading.Event(), threading.Event()
        self.khi_mat = []
        self._da_gui = None
        self._khoa_nk = threading.Lock()
        self._khoa_gui = threading.Lock()   # một lượt gửi gia hạn một lúc: luồng nền chụp 88% gửi chậm không được tới sau mốc 90% (Kiểm tổng #744)
        self._cho = collections.deque(maxlen=TRAN_LO_NHAT_KY)      # (số dòng, chữ) chưa gửi
        self._so_dong = 0
        self.gui_nhat_ky = True
        self._luong = threading.Thread(target=self._chay, name=f'gia_han_{v["id"]}', daemon=True)

    def bao(self, tien_do, thong_bao):
        td = max(0, min(99, int(tien_do)))
        if td >= self.tien_do:                  # tiến độ một việc không đi lùi (dòng [i/N] đến muộn sau mốc đẩy kết quả)
            self.tien_do, self.thong_bao = td, thong_bao[:500]

    def ghi(self, dong):
        """Một dòng nhật ký của script đang chạy (gọi từ luồng đọc stdout)."""
        if not self.gui_nhat_ky:
            return
        with self._khoa_nk:
            self._so_dong += 1
            self._cho.append((self._so_dong, dong.rstrip('\r\n')[:TRAN_KY_TU_DONG]))

    def co_nhat_ky_cho(self):
        return self.gui_nhat_ky and bool(self._cho)

    def gia_han_ngay(self):
        """Gia hạn ngay (dùng ở đầu và ở các mốc lớn) — kèm lô nhật ký chưa gửi nếu có. Mất việc → MatViec. Cả lượt gửi giữ
        _khoa_gui và chụp tiến độ trong khóa: hai luồng (nền + mốc lớn) không gửi chồng nhau nên nhịp tới máy chủ không giảm."""
        with self._khoa_gui:
            return self._gia_han_ngay()

    def _gia_han_ngay(self):
        with self._khoa_nk:
            lo = list(self._cho) if self.gui_nhat_ky else []
        tien_do, thong_bao = self.tien_do, self.thong_bao
        try:
            if lo:
                try:
                    self.mc.nhat_ky(self.v, lo[0][0], [d for _, d in lo], tien_do, thong_bao)
                except LoiMayChu as e:
                    if e.ma_http not in (404, 405):
                        raise
                    nhat_ky.info('việc %s: máy chủ chưa nhận nhật ký trực tiếp — chỉ gia hạn', self.v['id'])
                    with self._khoa_nk:
                        self.gui_nhat_ky = False
                        self._cho.clear()
                    self.mc.gia_han(self.v, tien_do, thong_bao)
                else:
                    with self._khoa_nk:                 # bỏ các dòng vừa gửi (dòng mới đến trong lúc gửi còn lại)
                        while self._cho and self._cho[0][0] <= lo[-1][0]:
                            self._cho.popleft()
            else:
                self.mc.gia_han(self.v, tien_do, thong_bao)
            self._da_gui = (tien_do, thong_bao)
        except MatViec:
            self._mat()
            raise
        except LoiMayChu as e:
            nhat_ky.warning('việc %s: gia hạn không được (%s) — thử lại sau', self.v['id'], e)

    def _mat(self):
        if not self.mat.is_set():
            self.mat.set()
            for f in self.khi_mat:
                try:
                    f()
                except Exception:                       # noqa: BLE001 — dừng script không được thì thôi, đã đặt cờ mất việc
                    nhat_ky.exception('dừng việc %s', self.v['id'])

    def _chay(self):
        lan_cuoi = time.monotonic()
        while not self._dung.wait(self.nhip):
            if not self.co_nhat_ky_cho() and time.monotonic() - lan_cuoi < self.nghi:
                continue
            lan_cuoi = time.monotonic()
            try:
                self.gia_han_ngay()
            except MatViec:
                return

    def __enter__(self):
        self._luong.start()
        return self

    def __exit__(self, *_):
        self._dung.set()
        self._luong.join(timeout=30)


# ------------------------------------------------------------------------------------------------------------ bộ đệm tệp
def bam(duong):
    h = hashlib.sha256()
    with open(duong, 'rb') as f:
        while khuc := f.read(1024 * 1024):
            h.update(khuc)
    return h.hexdigest()


class KhoDem:
    """Tệp đã kéo từ kho tệp của máy chủ, giữ trên đĩa máy thợ theo sha256 — lần OCR sau của cùng đơn vị không tải lại. Tệp không dùng
    quá `ngay_giu` ngày bị xóa khi máy thợ khởi động."""

    def __init__(self, goc, ngay_giu=14):
        self.goc = Path(goc)
        self.goc.mkdir(parents=True, exist_ok=True)
        han = time.time() - ngay_giu * 86400
        for f in self.goc.glob('*/*'):
            try:
                if f.stat().st_mtime < han:
                    f.unlink()
            except OSError:
                pass

    def lay(self, mc, sha256, co):
        if not SHA256_RE.fullmatch(str(sha256)):        # tên tệp trong bộ đệm: chỉ nhận đúng dạng sha256 hex
            raise GoiLa('gói vùng tạm có sha256 lạ')
        dich = self.goc / sha256[:2] / sha256
        if dich.is_file() and dich.stat().st_size == co:
            os.utime(dich)
            return dich
        dich.parent.mkdir(parents=True, exist_ok=True)
        tam = dich.with_suffix(f'.{os.getpid()}.tam')
        try:
            mc.tai_ve(f'/api/v1/tho/tep/{sha256}', tam)
            if bam(tam) != sha256:
                raise LoiMayChu('tệp tải về không khớp sha256')
            os.replace(tam, dich)
        finally:
            tam.unlink(missing_ok=True)
        return dich


# ------------------------------------------------------------------------------------------------------------ chạy script
def dung_cay(proc):
    """Dừng script và mọi tiến trình con của nó (Bước 4 --workers mở tiến trình con)."""
    if proc.poll() is not None:
        return
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True)
    else:
        proc.kill()


def chay_script(lenh, goc, ma_dia_ban, giu, moi_dong=None):
    """Chạy một script (đường dẫn .py, hoặc ['-m', mô-đun, …]) trên vùng tạm `goc` (GTDD_DATA_ROOT; None = dữ liệu của máy thợ) → (mã
    thoát, nhật ký). Mất việc giữa chừng → dừng cả cây."""
    from trung_tam import so_sach as SS
    cfg, _, _ = SS.loi()
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', cfg.STORE_BACKEND_ENV: 'local', 'PYTHONUNBUFFERED': '1'}
    if goc is not None:                                 # vùng tạm (Bước 1, 4); goc None: dữ liệu của chính máy thợ (đổi tên — bộ nhớ đọc mã)
        env.update({cfg.DATA_ROOT_ENV: str(goc), 'GTDD_DIA_BAN': ma_dia_ban})
    co = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == 'win32' else 0
    proc = subprocess.Popen([sys.executable, '-X', 'utf8', *lenh], cwd=str(GOC_DU_AN), env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', creationflags=co)
    giu.khi_mat.append(lambda: dung_cay(proc))
    ghi = getattr(giu, 'ghi', None)                    # nhật ký chạy trực tiếp (GiuViec gửi dần lên máy chủ), bỏ đường dẫn vùng tạm như log_gon
    bo = [x for x in dict.fromkeys((str(goc), str(goc).replace('\\', '/')))] if goc is not None else []
    dong = []
    for d in proc.stdout:
        dong.append(d)
        if ghi:
            for x in bo:
                d = d.replace(x, '')
            ghi(d)
        if moi_dong:
            moi_dong(d)
    proc.wait()
    return proc.returncode, ''.join(dong)


TIEN_DO_RE = re.compile(r'\[(\d+)/(\d+)\]')


TRAN_WORKERS = 16                       # = may_tho.TRAN_WORKERS: "Hồ sơ xử lý song song" trang gửi kèm việc không vượt


def so_workers(ts, workers):
    """Số hồ sơ Bước 4 song song của một việc: trang gửi kèm (tham_so.workers — ô "Hồ sơ xử lý song song", 18/11/2026) thì theo đó, kẹp
    1…TRAN_WORKERS; không có thì --workers của máy thợ."""
    try:
        w = int(ts.get('workers') or 0)
    except (TypeError, ValueError):
        w = 0
    return max(1, min(w, TRAN_WORKERS)) if w > 0 else workers


def lenh_buoc_4(ts, workers):
    if ts.get('chi_tao_ra_soat'):                 # Chỉ tạo lại bảng rà soát: dựng bảng mới từ JSON hồ sơ của phiên, không OCR
        return [str(GOC_DU_AN / 'scripts' / '4_ocr_processor.py'), '--dot', ts['ma_phien'], '--chi-tao-ra-soat']
    lenh = [str(GOC_DU_AN / 'scripts' / '4_ocr_processor.py'), '--don-vi', ts['don_vi'], '--workers', str(so_workers(ts, workers))]
    if ts.get('loai') == 'ddk':
        lenh += ['--loai', 'ddk']
    if ts.get('ghi_de'):
        lenh.append('--ghi-de')
    if ts.get('ocr_lai'):
        lenh += ['--ocr-lai', *ts['ocr_lai']]
    if ts.get('ke_ca_da_lam'):
        lenh.append('--ke-ca-da-lam')
    if ts.get('sap_xep') is False:              # bỏ tích "Tự xếp hồ sơ vào thư mục riêng"
        lenh.append('--khong-sap-xep')
    return lenh


def chay_buoc_4(goc, tho, ts, giu, workers):
    """Chạy Bước 4 không đổi trên vùng tạm; dòng "[i/N]" của nó thành tiến độ 10–88 % của việc."""
    def moi_dong(d):
        m = TIEN_DO_RE.search(d)
        if m and int(m[2]):
            giu.bao(10 + 78 * int(m[1]) / int(m[2]), f'OCR hồ sơ {m[1]}/{m[2]}')
    return chay_script(lenh_buoc_4(ts, workers), goc, tho['ma_dia_ban'], giu, moi_dong)


# ------------------------------------------------------------------------------------------------------------ kiểm thứ máy chủ gửi
# Máy thợ là máy giữ dữ liệu thật: máy chủ bị chiếm không được mượn máy thợ chạy lệnh lạ hay đọc / ghi tệp ngoài vùng tạm (28/11/2026).
# Mọi thứ trong _tho.json qua kiem_goi TRƯỚC khi kéo tệp / chạy gì; bản Rust: rust/crates/tho/src/viec.rs (cùng thứ tự kiểm, cùng câu).
SCRIPT_CHO_PHEP = {'xuat_ban_do.py': ('--bo', '--dgn', '--ghi-de', '--to')}     # script của kế hoạch (may_tho.plan) máy thợ chạy → cờ nhận
SHA256_RE = re.compile(r'[0-9a-f]{64}')
TEN_WINDOWS_CAM = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}   # = config._WINDOWS_FORBIDDEN_NAMES


def thanh_phan_la(x):
    """Một thành phần đường dẫn (tên thư mục / tệp) máy thợ Windows không nhận: có ':' (ổ đĩa, luồng NTFS) hay ký tự điều khiển; chỉ
    gồm dấu chấm / khoảng trắng ('..', '.. ', '...', ' '); kết thúc bằng khoảng trắng (Win32 tự bỏ — tên ghi ra khác tên máy chủ
    gửi); tên thiết bị Windows kể cả có đuôi (CON, NUL.txt, COM1…). Tên có chữ mà kết thúc bằng dấu chấm hay bắt đầu bằng dấu cách vẫn
    nhận: thư mục hồ sơ quét đưa lên từ máy Mac / ZIP có thể mang tên như vậy, và Win32 chỉ đổi tên trong cùng thư mục."""
    return (any(c == ':' or ord(c) < 32 for c in x) or all(c == '.' or c.isspace() for c in x) or x[-1:].isspace()
            or x.split('.')[0].rstrip().upper() in TEN_WINDOWS_CAM)


def trong_vung(goc, duong):
    """`goc / duong` của một đường dẫn máy chủ gửi; tuyệt đối, rỗng, có thành phần lạ (thanh_phan_la) → GoiLa."""
    from trung_tam.ho_so_quet import chuan_duong
    s = str(duong)
    try:
        if s.startswith(('/', '\\')) or any(thanh_phan_la(x) for x in re.split(r'[/\\]', s) if x not in ('', '.')):
            raise ValueError(s)
        chuan_duong(s)
    except ValueError:
        raise GoiLa(f'gói vùng tạm có đường dẫn lạ: {s}') from None
    return goc / s


def kiem_goi(goc, tho, ts=None):
    """Kiểm _tho.json của gói vùng tạm → GoiLa ở thứ đầu tiên không nhận. `ts`: tham số của việc OCR (None: việc chạy script của kế
    hoạch — script phải có trong SCRIPT_CHO_PHEP, đối số chỉ gồm cờ của script đó, đường dẫn dưới thư mục địa bàn và giá trị trần)."""
    from trung_tam import may_tho as MT

    def mang(x, ten):
        if not isinstance(x, list):
            raise GoiLa(f'gói vùng tạm có tham số lạ: {ten}')
        return x
    trong_vung(goc, tho['ma_dia_ban'])
    for t in mang(tho['tep'], 'tep'):
        trong_vung(goc, t['duong'])
        if not SHA256_RE.fullmatch(str(t['sha256'])):
            raise GoiLa('gói vùng tạm có sha256 lạ')
    if ts is not None:
        if not isinstance(ts, dict):
            raise GoiLa('gói vùng tạm có tham số lạ: tham_so')
        gia_tri = [ts[k] for k in ('don_vi', 'ma_phien') if ts.get(k)]
        for x in (tho['thu_muc_nguon'], tho['ma_phien'], *gia_tri):
            trong_vung(goc, x)
        for x in (*gia_tri, *mang(ts.get('ocr_lai') or [], 'ocr_lai')):    # giá trị đứng sau cờ của Bước 4 không được thành cờ khác
            if str(x).startswith('-'):
                raise GoiLa(f'gói vùng tạm có tham số lạ: {x}')
        return
    trong_vung(goc, tho['thu_muc_dia_ban'])
    for x in mang(tho['day'], 'day'):
        trong_vung(goc, x)
    co = SCRIPT_CHO_PHEP.get(str(tho['script']))
    if co is None:
        raise GoiLa(f'gói vùng tạm gọi chương trình lạ: {tho["script"]}')
    for a in map(str, mang(tho['doi_so'], 'doi_so')):
        if a.startswith('-'):
            la = a not in co
        elif MT.DAT in a:
            la = not a.startswith(MT.DAT + '/') or MT.DAT in a[len(MT.DAT):]
            if not la:
                trong_vung(goc, a[len(MT.DAT) + 1:])
        else:
            la = '/' in a or '\\' in a or thanh_phan_la(a)
        if la:
            raise GoiLa(f'gói vùng tạm có tham số lạ: {a}')


# ------------------------------------------------------------------------------------------------------------ việc OCR
TRAN_GOI_MUC = 50000
TRAN_GOI_GIAI_NEN = 2 * 1024 ** 3
TRAN_GOI_TY_LE = 20   # #1029 hạ 30/12/2026: gói thật ~256 MB nén, giải nén vài trăm MB (tỉ lệ thật <3x)
TRAN_GOI_TY_LE_SAN = 50 * 1024 * 1024   # chỉ xét tỷ lệ khi tổng giải nén vượt sàn này (gói nhỏ nén tốt là thường)


def giai_nen(zip_path, dich):
    # Gói hỏng / header khai cỡ sai (BadZipFile, EOF, zlib) là GoiLa — báo lỗi không thử lại,
    # thay vì lỗi chung thu_lai=True làm việc bomb/hỏng bị xếp lại mãi (#1029).
    try:
        _giai_nen(zip_path, dich)
    except (zipfile.BadZipFile, EOFError, RuntimeError, zlib.error) as e:
        raise GoiLa(f'gói vùng tạm hỏng hoặc khai cỡ sai: {e}') from None


def _giai_nen(zip_path, dich):
    dich = Path(dich).resolve()
    with zipfile.ZipFile(zip_path) as z:
        muc = z.infolist()
        tong = sum(i.file_size for i in muc)
        nen = sum(i.compress_size for i in muc) or 1
        if len(muc) > TRAN_GOI_MUC or tong > TRAN_GOI_GIAI_NEN or (tong / nen > TRAN_GOI_TY_LE and tong > TRAN_GOI_TY_LE_SAN):
            raise GoiLa('gói vùng tạm quá lớn hoặc nghi zip bomb')
        da_thay = set()
        for info in muc:
            ten = info.filename
            p = trong_vung(dich, ten).resolve()
            if dich not in p.parents and p != dich:
                raise GoiLa(f'gói vùng tạm có đường dẫn lạ: {ten}')
            # #1029: như ingest.check_zip — mục symlink không được thành tệp thường
            # mang nội dung đích, tên trùng không phân biệt hoa/thường không ghi đè
            # nhau trên Windows; xét trước khi ghi bất kỳ tệp nào.
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise GoiLa(f'gói vùng tạm có symlink: {ten}')
            if not info.is_dir():
                khoa = ten.replace('\\', '/').strip('/').lower()
                if khoa in da_thay:
                    raise GoiLa(f'gói vùng tạm có tên trùng (không phân biệt hoa thường): {ten}')
                da_thay.add(khoa)
        da_ghi = 0
        for info in muc:
            p = trong_vung(dich, info.filename).resolve()
            if info.is_dir():
                p.mkdir(parents=True, exist_ok=True)
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as nguon, open(p, 'wb') as ra:
                while True:
                    khuc = nguon.read(1024 * 1024)
                    if not khuc:
                        break
                    da_ghi += len(khuc)
                    if da_ghi > TRAN_GOI_GIAI_NEN:
                        raise GoiLa('gói vùng tạm giải nén vượt trần')
                    ra.write(khuc)


def doc_cac_bang(dot):
    """{tên bảng: {ID dòng: dòng}} mọi bảng rà soát ngay trong thư mục phiên (tên theo máy chủ: bảng chính là ra_soat.xlsx)."""
    from trung_tam import ra_soat as RS
    _, review = RS.loi()
    import config
    out = {}
    for f in config.review_tables(dot):
        out[config.table_key(f.name)] = {str(d.get('_id') or ''): d for d in review.read_review(f, full=True)}
    return out


def doi_bang(truoc, sau, thay):
    """Phần khác nhau của các bảng sau Bước 4 → {tên: {them: [dòng json], sua: [{truoc, sau}]}}. thay: Ép chạy lại — mọi dòng là dòng mới."""
    from trung_tam import may_tho as MT
    from trung_tam import ra_soat as RS
    out = {}
    for ten, dong in sau.items():
        cu = {} if thay else truoc.get(ten, {})
        them = [RS.dong_ra_json(d) for i, d in dong.items() if i and i not in cu]
        sua = [{'truoc': RS.dong_ra_json(cu[i]), 'sau': RS.dong_ra_json(d)} for i, d in dong.items()
               if i in cu and MT._phang_dong(cu[i]) != MT._phang_dong(d)]
        if them or sua:
            out[ten] = {'them': them, 'sua': sua}
    return out


def anh_thu_muc(thu_muc):
    """{đường dẫn tương đối: (cỡ, giờ sửa)} mọi file trong thư mục (bỏ file ẩn)."""
    from trung_tam.day_len import liet_ke_nguon
    return {d: (f.stat().st_size, f.stat().st_mtime_ns) for d, f in liet_ke_nguon(thu_muc).items()}


def cau_loi(log, goc):
    from trung_tam import bo_chay
    return bo_chay.cau_loi(log, goc).replace('Bước 5', 'Bước 4')


def lam_ocr(mc, v, giu, kho_dem, workers=4, thu_muc_tam=None, chay=chay_buoc_4):
    """Làm một việc `ocr` đã nhận → 'xong' | 'loi'. MatViec / LoiMayChu nổi lên cho vòng ngoài."""
    from trung_tam import day_len
    from trung_tam import so_sach as SS
    cfg, _, _ = SS.loi()
    ts = v['tham_so']
    bat_dau = time.time()
    with tempfile.TemporaryDirectory(prefix='banin_tho_', dir=thu_muc_tam) as tam:
        goc = Path(tam) / 'goc'
        giu.bao(1, 'Đang tải vùng tạm từ máy chủ')
        giu.gia_han_ngay()
        goi = Path(tam) / 'goi.zip'
        mc.tai_ve(f'/api/v1/tho/viec/{v["id"]}/goi?lan_nhan={v["lan_nhan"]}', goi)
        giai_nen(goi, goc)
        goi.unlink()
        tho = json.loads((goc / '_tho.json').read_text(encoding='utf-8'))
        ts = tho.get('tham_so') or ts                   # tham số máy chủ đã chuẩn hóa (việc do Tiếp nhận / Nhập đơn xếp)
        kiem_goi(goc, tho, ts)
        for i, t in enumerate(tho['tep'], 1):
            if giu.mat.is_set():
                raise MatViec('mất việc lúc kéo tệp')
            dich = trong_vung(goc, t['duong'])
            dich.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(kho_dem.lay(mc, t['sha256'], t['co']), dich)
            if i % 20 == 0:
                giu.bao(1 + 8 * i / len(tho['tep']), f'Đang kéo hồ sơ quét {i}/{len(tho["tep"])}')
        nguon = trong_vung(goc, tho['thu_muc_nguon'])
        anh_nguon = anh_thu_muc(nguon)
        dd = cfg.paths(goc, tho['ma_dia_ban'])
        dot = cfg.batch_folder(tho['ma_phien'], batch_dir=dd['BATCH_DIR'])['BATCH']
        bang_truoc = doc_cac_bang(dot)
        json_truoc = {p.relative_to(dot).as_posix(): bam(p) for p in dot.glob('ho_so/*/*.json')} if dot.is_dir() else {}
        tk = dot / 'tong_ket.json'
        tk_truoc = tk.read_bytes() if tk.is_file() else None
        giu.bao(10, 'Đang chạy Bước 4')
        giu.gia_han_ngay()
        ma_thoat, log = chay(goc, tho, ts, giu, workers)
        if giu.mat.is_set():
            raise MatViec('mất việc lúc chạy Bước 4')
        log_gon = (log or '').replace(str(goc), '').replace(str(goc).replace('\\', '/'), '')[-GIU_NHAT_KY:]
        json_sau = {p.relative_to(dot).as_posix(): bam(p) for p in dot.glob('ho_so/*/*.json')} if dot.is_dir() else {}
        doi_json = [k for k, h in json_sau.items() if json_truoc.get(k) != h]
        tk_sau = tk.read_bytes() if tk.is_file() else None
        if ma_thoat != 0 and tk_sau == tk_truoc and not doi_json:
            mc.bao_loi(v, cau_loi(log, goc), {'nhat_ky': log_gon, 'ma_thoat': ma_thoat})
            return 'loi'
        if not dot.is_dir():                            # không có hồ sơ mới và phiên chưa có gì: Bước 4 không tạo phiên
            mc.xong(v, {'ma_thoat': ma_thoat, 'nhat_ky': log_gon, 'khong_co_ho_so_moi': True, 'may': socket.gethostname(),
                        'giay': round(time.time() - bat_dau)})
            return 'xong'
        # --- đẩy kết quả: tổng kết + hồ sơ đổi, rồi bảng + nguồn + báo xong trong một lệnh
        giu.bao(90, 'Đang đẩy kết quả lên máy chủ')
        giu.gia_han_ngay()
        loi_day = []

        def thu(muc, ham):
            try:
                return ham()
            except day_len.KhongDayDuoc as e:
                loi_day.append(f'{muc}: {e}')
                raise LoiMayChu(f'{muc}: {e}') from None
        doc = lambda ten: json.loads((dot / ten).read_text(encoding='utf-8')) if (dot / ten).is_file() else None   # noqa: E731
        po = thu('phiên', lambda: mc.gui('PUT', f'/api/v1/nhap/dia-ban/{tho["dia_ban_id"]}/phien-ocr/{tho["ma_phien"]}', json={}))
        ho_so = None
        if doi_json:
            chi_ma = {str(json.loads((dot / k).read_text(encoding='utf-8')).get('ma_ho_so') or '').strip() for k in doi_json}
            ho_so = day_len.day_ho_so(mc.gui, po['id'], dot, f'phiên {tho["ma_phien"]}', thu, chi_ma=chi_ma, in_ra=nhat_ky.info)
        bang = doi_bang(bang_truoc, doc_cac_bang(dot), bool(ts.get('ghi_de')) and bool(bang_truoc))
        # --- thư mục nguồn: Bước 4 sắp xếp / ghép ảnh / đặt mã đơn → máy chủ áp phần khác
        anh_sau = anh_thu_muc(nguon)
        sha_nguon = {}
        for d, m in anh_sau.items():
            sha_nguon[d] = tho['nguon'][d] if anh_nguon.get(d) == m and d in tho['nguon'] else bam(nguon / d)
        bo = [{'duong': d, 'sha256': s} for d, s in tho['nguon'].items() if sha_nguon.get(d) != s]
        them = [{'duong': d, 'sha256': s, 'co': anh_sau[d][0]} for d, s in sha_nguon.items() if tho['nguon'].get(d) != s]
        if them:
            day_len.tai_tep_thieu(mc.gui, {t['sha256']: nguon / t['duong'] for t in them}, 'hồ sơ quét', thu)
        ket_qua = {'ma_thoat': ma_thoat, 'canh_bao': cau_loi(log, goc) if ma_thoat else '', 'nhat_ky': log_gon,
                   'ho_so': ho_so, 'may': socket.gethostname(), 'giay': round(time.time() - bat_dau)}
        mc.goi('POST', f'/api/v1/tho/viec/{v["id"]}/ocr-xong', khoa_lap=str(uuid.uuid4()), json={
            'lan_nhan': v['lan_nhan'], 'manifest': doc('manifest.json'), 'tong_ket': doc('tong_ket.json'),
            'thay_bang': bool(ts.get('ghi_de')) and bool(bang_truoc), 'bang': bang, 'nguon': {'bo': bo, 'them': them}, 'ket_qua': ket_qua})
        return 'xong'


def chay_doi_so(goc, tho, ts, giu, workers):
    """Chạy script của kế hoạch (scripts/<script> + đối số, DAT thay bằng thư mục địa bàn trong vùng tạm)."""
    from trung_tam import may_tho as MT
    if tho['script'] not in SCRIPT_CHO_PHEP:            # lam_buoc đã kiểm cả gói (kiem_goi); chặn lại ngay chỗ chạy
        raise GoiLa(f'gói vùng tạm gọi chương trình lạ: {tho["script"]}')
    thu_muc = str(trong_vung(goc, tho['thu_muc_dia_ban']))
    doi_so = [a.replace(MT.DAT, thu_muc) for a in tho['doi_so']]
    giu.bao(15, f'Đang chạy {tho["script"]}')
    return chay_script([str(GOC_DU_AN / 'scripts' / tho['script']), *doi_so], goc, tho['ma_dia_ban'], giu)


def lam_buoc(mc, v, giu, kho_dem, workers=4, thu_muc_tam=None, chay=chay_doi_so):
    """Làm một việc chạy script trên cây tệp của địa bàn (Bước 1…) → 'xong' | 'loi': kéo gói + file theo kế hoạch, chạy script không đổi,
    đẩy file mới / đổi trong phạm vi kết quả (máy chủ ghi, xung đột thì sang tên khác)."""
    from trung_tam import day_len
    bat_dau = time.time()
    with tempfile.TemporaryDirectory(prefix='banin_tho_', dir=thu_muc_tam) as tam:
        goc = Path(tam) / 'goc'
        giu.bao(1, 'Đang tải vùng tạm từ máy chủ')
        giu.gia_han_ngay()
        goi = Path(tam) / 'goi.zip'
        mc.tai_ve(f'/api/v1/tho/viec/{v["id"]}/goi?lan_nhan={v["lan_nhan"]}', goi)
        giai_nen(goi, goc)
        goi.unlink()
        tho = json.loads((goc / '_tho.json').read_text(encoding='utf-8'))
        kiem_goi(goc, tho)
        for t in tho['tep']:
            dich = trong_vung(goc, t['duong'])
            dich.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(kho_dem.lay(mc, t['sha256'], t['co']), dich)
        thu_muc = trong_vung(goc, tho['thu_muc_dia_ban'])
        ma_thoat, log = chay(goc, tho, tho['tham_so'], giu, workers)
        if giu.mat.is_set():
            raise MatViec('mất việc lúc chạy script')
        log_gon = (log or '').replace(str(goc), '').replace(str(goc).replace('\\', '/'), '')[-GIU_NHAT_KY:]
        ket_qua = []
        for tien_to in tho['day']:
            goc_day = trong_vung(thu_muc, tien_to)
            for f in sorted(goc_day.rglob('*')) if goc_day.is_dir() else ():
                if not f.is_file() or f.suffix.lower() in ('.tmp', '.tam') or f.name.startswith(('~$', '.')):
                    continue
                duong = f.relative_to(thu_muc).as_posix()
                if any(fnmatch.fnmatch(duong, m) for m in tho.get('bo_qua') or ()):
                    continue
                sha = bam(f)
                if tho['truoc'].get(duong) != sha:
                    ket_qua.append((duong, sha, f))
        if ma_thoat != 0 and not ket_qua:
            from trung_tam import may_tho as MT
            mc.bao_loi(v, cau_loi(log, goc).replace('Bước 4', 'Bước'),       # dong_loi: ≤ 3 dòng ✗ cuối cho khung kết quả của trang
                       {'nhat_ky': log_gon, 'ma_thoat': ma_thoat, 'dong_loi': MT.tom_tat_nhat_ky(log_gon)['dong_loi']})
            return 'loi'
        giu.bao(90, 'Đang đẩy kết quả lên máy chủ')
        giu.gia_han_ngay()

        def thu(muc, ham):
            try:
                return ham()
            except day_len.KhongDayDuoc as e:
                raise LoiMayChu(f'{muc}: {e}') from None
        day_len.tai_tep_thieu(mc.gui, {sha: f for _, sha, f in ket_qua}, 'kết quả', thu)
        mc.goi('POST', f'/api/v1/tho/viec/{v["id"]}/tep-xong', khoa_lap=str(uuid.uuid4()), json={
            'lan_nhan': v['lan_nhan'], 'tep': [{'duong': d, 'sha256': sha, 'truoc': tho['truoc'].get(d)} for d, sha, _ in ket_qua],
            'ket_qua': {'ma_thoat': ma_thoat, 'canh_bao': cau_loi(log, goc).replace('Bước 4', 'Bước') if ma_thoat else '',
                        'nhat_ky': log_gon, 'may': socket.gethostname(), 'giay': round(time.time() - bat_dau)}})
        return 'xong'


# ------------------------------------------------------------------------------------------------------------ tên máy + 9router
GIAY_DEM_9ROUTER = 60                   # kiem_ket_noi gọi tối đa mỗi phút một lần (hỏi việc 10 giây một lần)
_DEM_9ROUTER = {'luc': None, 'kq': None}


def kiem_9router():
    """9router (model OCR) của máy này trả lời không — llm_ocr.check_connection (GET /models, không gửi ảnh), đệm GIAY_DEM_9ROUTER giây →
    {'ok', 'ly_do'} (lý do ngắn)."""
    bay_gio = time.monotonic()
    if _DEM_9ROUTER['luc'] is not None and bay_gio - _DEM_9ROUTER['luc'] < GIAY_DEM_9ROUTER:
        return _DEM_9ROUTER['kq']
    try:
        from trung_tam import so_sach as SS
        SS.loi()
        from ocr import llm_ocr
        ok, cau = llm_ocr.check_connection()
    except Exception as e:                          # noqa: BLE001 — kiểm không được thì báo chưa sẵn sàng, không làm hỏng vòng nhận việc
        ok, cau = False, f'không kiểm được ({type(e).__name__})'
    _DEM_9ROUTER.update(luc=bay_gio, kq={'ok': bool(ok), 'ly_do': '' if ok else str(cau)[:300]})
    return _DEM_9ROUTER['kq']


def ten_may():
    """Tên máy này như app Bá Nin đọc (lệnh `ten_may` của vỏ app — COMPUTERNAME trên Windows) và tên DNS → {'ten_may', 'ten_may_nb'}."""
    return {'ten_may': socket.gethostname()[:100], 'ten_may_nb': (os.environ.get('COMPUTERNAME') or '')[:100]}


def trang_thai_may(cac_loai):
    """Thứ máy thợ báo kèm mỗi lần hỏi việc: tên máy + 9router (chỉ khi máy này nhận việc OCR / đọc mã)."""
    return {**ten_may(), **({'llm': kiem_9router()} if {'ocr', 'doi_ten_doc'} & set(cac_loai) else {})}


# ------------------------------------------------------------------------------------------------------------ đổi tên theo mã GCN
THU_MUC_DOI_TEN = {}                    # tên thư mục gốc → đường dẫn trên máy thợ (--thu-muc-doi-ten); vong() đặt
CHU = {}                                # máy thợ này: {'thiet_bi_id', 'nguoi_id'} (GET /toi lúc chạy) — kiểm việc thư mục bất kỳ


def cac_goc_doi_ten(duong_dan):
    """[đường dẫn] → {tên hiện trên app: Path}: tên là tên thư mục, trùng thì thêm " (2)"…"""
    out = {}
    for d in duong_dan:
        p = Path(d).resolve()
        ten, n = p.name or str(p), 1
        while ten in out:
            n += 1
            ten = f'{p.name} ({n})'
        out[ten] = p
    return out


def _so_pdf(thu_muc):
    try:
        return sum(1 for f in thu_muc.iterdir() if f.is_file() and f.suffix.lower() == '.pdf')
    except OSError:
        return 0


def liet_ke_doi_ten(cac_goc):
    """Thư mục gốc + thư mục con một cấp (bỏ thư mục ẩn / _trung / _goc) kèm số PDF — báo lên máy chủ cho app chọn."""
    out = []
    for ten, p in cac_goc.items():
        try:
            con = sorted(x for x in p.iterdir() if x.is_dir() and not x.name.startswith(('.', '_')))
        except OSError:
            con = []
        out.append({'goc': ten, 'so_pdf': _so_pdf(p), 'con': [{'ten': x.name, 'so_pdf': _so_pdf(x)} for x in con[:2000]]})
    return out


def bao_thong_tin(mc, cac_loai):
    # 28/11/2026: máy nhận day_len báo thêm các địa bàn nó có data/ — máy chủ chỉ giao việc đẩy cho máy có địa bàn đó (may_tho_day_len)
    them = {'dia_ban': cac_dia_ban_may()[:200]} if LOAI_DAY_LEN in cac_loai else {}
    try:
        mc.goi('PUT', '/api/v1/tho/thong-tin', json={'loai': list(cac_loai), 'thu_muc_doi_ten': liet_ke_doi_ten(THU_MUC_DOI_TEN), **ten_may(),
                                                    **them})
    except LoiMayChu as e:
        nhat_ky.warning('báo thông tin máy thợ không được: %s', e)


def thu_muc_viec(ts, v=None):
    """Thư mục của việc đổi tên trên máy này; ngoài thư mục gốc đã khai / không có → ValueError (câu cho người dùng).
    Việc mang `paths` (thư mục BẤT KỲ trên máy — 18/11/2026, chỉ quản trị viên xếp): máy thợ tự kiểm, không tin máy chủ — chỉ nhận khi
    việc nhắm đúng máy này và do CHÍNH chủ máy thợ xếp (v.nguoi_tao_id = người sở hữu khóa thợ, GET /toi lúc chạy), đường dẫn tuyệt đối,
    là thư mục có thật."""
    if ts.get('duong_dan'):
        if not CHU or v is None or v.get('nguoi_tao_id') != CHU.get('nguoi_id') or ts.get('may_tho') != CHU.get('thiet_bi_id'):
            raise ValueError('Máy thợ này chỉ nhận thư mục ngoài thư mục đã khai khi chính chủ máy thợ xếp việc')
        p = Path(str(ts['duong_dan']))
        if not p.is_absolute():
            raise ValueError('Đường dẫn thư mục phải đầy đủ')
        p = p.resolve()
        if not p.is_dir():
            raise ValueError(f'Không thấy thư mục "{ts["duong_dan"]}" trên máy này')
        return p
    goc = THU_MUC_DOI_TEN.get(ts.get('goc'))
    if goc is None:
        raise ValueError(f'Máy thợ này không còn khai thư mục "{ts.get("goc")}"')
    p = (goc / ts['thu_muc']).resolve() if ts.get('thu_muc') else goc
    if p != goc and goc not in p.parents:
        raise ValueError('Thư mục nằm ngoài thư mục gốc đã khai')
    if not p.is_dir():
        raise ValueError(f'Không thấy thư mục "{ts.get("thu_muc") or ts.get("goc")}" trên máy thợ')
    return p


def lam_doi_ten(mc, v, giu, kho_dem, workers=4, thu_muc_tam=None, chay=None):
    """Việc `doi_ten_doc` (đọc mã → kế hoạch + ảnh cắt dòng mã lên kho tệp) hoặc `doi_ten_doi` (đổi tên theo kế hoạch người dùng đã duyệt)
    trên thư mục nằm ở máy thợ → 'xong' | 'loi'."""
    from trung_tam import day_len
    ts, bat_dau = v['tham_so'], time.time()
    try:
        p = thu_muc_viec(ts, v)
    except ValueError as e:
        mc.bao_loi(v, f'{e}.')
        return 'loi'
    with tempfile.TemporaryDirectory(prefix='banin_tho_', dir=thu_muc_tam) as tam:
        tam = Path(tam)
        ra = tam / 'ra.json'
        lenh = ['-m', 'trung_tam.tho_doi_ten', 'doc' if v['loai'] == 'doi_ten_doc' else 'doi', '--thu-muc', str(p), '--ra', str(ra)]
        lenh += ['--gcn'] if ts.get('gcn') else []
        if v['loai'] == 'doi_ten_doc':
            lenh += ['--song-song', str(ts.get('song_song') or 1)] + (['--llm'] if ts.get('llm') else []) + (['--doc-lai'] if ts.get('doc_lai') else [])
            giu.bao(2, 'Đang đọc mã')
        else:
            (tam / 'sua.json').write_text(json.dumps(ts.get('sua') or {}, ensure_ascii=False), encoding='utf-8')
            lenh += ['--sua', str(tam / 'sua.json')]
            giu.bao(5, 'Đang đổi tên')
        giu.gia_han_ngay()

        def moi_dong(d):
            m = TIEN_DO_RE.search(d)
            if m and int(m[2]):
                giu.bao(2 + 88 * int(m[1]) / int(m[2]), f'Đọc mã {m[1]}/{m[2]} file')
        ma_thoat, log = (chay or chay_script)(lenh, None, '', giu, moi_dong)
        if giu.mat.is_set():
            raise MatViec('mất việc lúc chạy đổi tên')
        log_gon = (log or '').replace(str(p), '<thư mục>')[-GIU_NHAT_KY:]
        if ma_thoat != 0 or not ra.is_file():
            mc.bao_loi(v, cau_loi(log, tam).replace('Bước 4', 'Đổi tên'), {'nhat_ky': log_gon, 'ma_thoat': ma_thoat})
            return 'loi'
        kq = json.loads(ra.read_text(encoding='utf-8'))
        if kq.get('ke_hoach'):                          # ảnh cắt dòng mã → kho tệp; dòng kế hoạch giữ sha256 thay base64 (việc đổi tên trả kế hoạch SAU khi đổi)
            import base64
            anh = {}
            for d in kq['ke_hoach']:
                if d.get('anh'):
                    b = base64.b64decode(d['anh'])
                    sha = hashlib.sha256(b).hexdigest()
                    f = tam / f'{sha}.jpg'
                    f.write_bytes(b)
                    anh[sha], d['anh'] = f, sha
            giu.bao(92, 'Đang gửi kế hoạch lên máy chủ')

            def thu(muc, ham):
                try:
                    return ham()
                except day_len.KhongDayDuoc as e:
                    raise LoiMayChu(f'{muc}: {e}') from None
            day_len.tai_tep_thieu(mc.gui, anh, 'ảnh mã', thu)
        mc.xong(v, {**kq, 'thu_muc': ts.get('duong_dan') or '/'.join(x for x in (ts.get('goc'), ts.get('thu_muc')) if x), 'nhat_ky_chay': log_gon,
                    'may': socket.gethostname(), 'giay': round(time.time() - bat_dau)})
        return 'xong'


# ------------------------------------------------------------------------------------------------------------ đẩy dữ liệu (day_len)
LOAI_DAY_LEN = 'day_len'                # = may_tho.LOAI_DAY_LEN
MA_DIA_BAN_RE = re.compile(r'[a-z0-9_]+/[a-z0-9_]+')      # = quan_tri.doc_dia_ban_may


def cac_dia_ban_may(goc=None):
    """Mã các địa bàn máy này có dữ liệu (data/<tỉnh>/<xã>/thon.json) → ['tỉnh/xã', …] đã xếp."""
    return sorted(ma for f in (goc or GOC_DU_AN).glob('data/*/*/thon.json')
                  if f.is_file() and MA_DIA_BAN_RE.fullmatch(ma := f'{f.parent.parent.name}/{f.parent.name}'))


def co_du_lieu_may(goc=None):
    """Máy này có thư mục data/ với ít nhất một địa bàn (data/<tỉnh>/<xã>/thon.json) — máy quản trị: chỉ khi đó máy thợ mặc định nhận
    việc `day_len` (máy thợ khác không có gì để đẩy)."""
    return bool(cac_dia_ban_may(goc))


def lam_day_len(mc, v, giu, kho_dem, workers=4, thu_muc_tam=None, chay=None):
    """Việc `day_len` (28/11/2026 — nút Đẩy dữ liệu từ máy quản trị ở trang Tiến độ, hoặc máy chủ tự xếp sau Bước 1): chạy
    `python -m trung_tam.day_len <mã> --may-chu <máy chủ này> --keo-khai-bao` trên data/ của CHÍNH máy này, bằng phiên app Bá Nin đã đăng
    nhập ở máy (trung_tam/day_len.py tự đọc) — máy thợ tự dựng lệnh, máy chủ chỉ gửi mã địa bàn. → 'xong' | 'loi'. Lượt đẩy có mục không
    đẩy được (mã thoát 1 sau dòng "Xong: N mục không đẩy được.") vẫn là xong kèm canh_bao. Chỉ nhận mã có data/<mã>/thon.json (thư mục
    như data/templates/excel trong git không phải địa bàn — lệnh đẩy sẽ ghi dia_ban.json / thon.json vào đó). tham_so.bo_qua_ban_do (việc
    máy chủ tự xếp sau Bước 1): thêm --bo-qua-ban-do — không đẩy bản đồ của máy, tránh thay tờ vừa đọc DGN trên web."""
    ts, bat_dau = v['tham_so'] or {}, time.time()
    ma = str(ts.get('ma') or '')
    if not MA_DIA_BAN_RE.fullmatch(ma):
        raise GoiLa(f'mã địa bàn lạ: {ma}')
    if not (GOC_DU_AN / 'data' / ma / 'thon.json').is_file():
        mc.bao_loi(v, f'Máy thợ này ({socket.gethostname()}) không có dữ liệu của địa bàn {ma} (data/{ma}/) — chạy lệnh đẩy ở máy quản trị '
                      'có dữ liệu đó.')
        return 'loi'
    may_chu = CHU.get('may_chu') or str(mc.http.base_url).rstrip('/')
    giu.bao(5, 'Đang đẩy dữ liệu lên máy chủ')
    giu.gia_han_ngay()
    lenh = ['-m', 'trung_tam.day_len', ma, '--may-chu', may_chu, '--keo-khai-bao', *(['--bo-qua-ban-do'] if ts.get('bo_qua_ban_do') else [])]
    ma_thoat, log = (chay or chay_script)(lenh, None, ma, giu)
    if giu.mat.is_set():
        raise MatViec('mất việc lúc đẩy dữ liệu')
    log_gon = (log or '')[-GIU_NHAT_KY:]
    dong = [d.strip() for d in (log or '').splitlines() if d.strip()]
    loi = [d.lstrip('✗ ').strip() for d in dong if d.startswith('✗')]
    xong = next((d for d in reversed(dong) if d.startswith('Xong:')), '')
    if ma_thoat != 0 and not xong:
        cau = (loi or dong or ['Lệnh đẩy dừng giữa chừng mà không báo lý do — xem nhật ký máy thợ.'])[-1]
        mc.bao_loi(v, f'Đẩy dữ liệu không được: {cau}'[:1000], {'nhat_ky': log_gon, 'ma_thoat': ma_thoat})
        return 'loi'
    mc.xong(v, {'ma_thoat': ma_thoat, 'canh_bao': f'{xong} {"; ".join(loi[-3:])}'.strip() if ma_thoat else '', 'nhat_ky': log_gon,
                'may': socket.gethostname(), 'giay': round(time.time() - bat_dau)})
    return 'xong'


LAM = {'ocr': lam_ocr, 'doc_ban_do': lam_buoc, 'doi_ten_doc': lam_doi_ten, 'doi_ten_doi': lam_doi_ten, LOAI_DAY_LEN: lam_day_len}
BO_LOAI_CU = ('buoc_1',)                # loại máy thợ từng làm, nay máy chủ làm: --loai của tác vụ cũ còn ghi thì bỏ qua


def lam_mot_viec(mc, v, kho_dem, workers=4, thu_muc_tam=None, lam=None, nghi_gia_han=NGHI_GIA_HAN):
    """Làm việc `v` vừa nhận → 'xong' | 'loi' | 'mat_viec'. Lỗi không lường trước → báo lỗi (thử lại được) để việc không treo."""
    lam = lam or LAM[v['loai']]
    nhat_ky.info('nhận việc %s (%s, lần %s): %s', v['id'], v['loai'], v['lan_nhan'], v.get('tham_so'))
    with GiuViec(mc, v, nghi_gia_han) as giu:
        try:
            kq = lam(mc, v, giu, kho_dem, workers=workers, thu_muc_tam=thu_muc_tam)
        except MatViec as e:
            nhat_ky.warning('việc %s: mất việc (%s) — bỏ kết quả', v['id'], e)
            return 'mat_viec'
        except GoiLa as e:
            nhat_ky.warning('việc %s: từ chối (%s)', v['id'], e)
            try:
                mc.bao_loi(v, f'Máy thợ từ chối việc này ({e}) — cập nhật máy thợ cho khớp máy chủ; vẫn lỗi thì báo quản trị viên.')
            except (MatViec, LoiMayChu):
                pass
            return 'loi'
        except Exception as e:                          # noqa: BLE001 — việc không được treo ở "đang làm"
            nhat_ky.exception('việc %s lỗi', v['id'])
            cau = (f'Máy thợ không đẩy được kết quả lên máy chủ ({e}) — việc sẽ được làm lại.' if isinstance(e, LoiMayChu)
                   else 'Máy thợ gặp lỗi khi làm việc này — báo quản trị viên xem nhật ký máy thợ.')
            try:
                mc.bao_loi(v, cau, thu_lai=True)
            except (MatViec, LoiMayChu):
                pass
            return 'loi'
    nhat_ky.info('việc %s: %s', v['id'], kq)
    return kq


# ------------------------------------------------------------------------------------------------------------ vòng nhận việc
def dau_ma_nguon():
    """Dấu của mã nguồn đang chạy (giờ sửa các file .py của trung_tam/ và scripts/) — đổi sau git pull."""
    h = hashlib.sha256()
    for thu_muc in ('trung_tam', 'trung_tam/routers', 'scripts', 'scripts/ocr', 'scripts/ban_do'):
        for f in sorted((GOC_DU_AN / thu_muc).glob('*.py')):
            h.update(f'{f.name}{f.stat().st_mtime_ns}'.encode())
    return h.hexdigest()


def vong(mc, cac_loai, kho_dem, workers=4, mot_lan=False, nghi=10, thu_muc_tam=None, dung=None):
    """Vòng nhận việc → mã thoát (0: hết việc với --mot-lan / dừng; 3: mã nguồn đã đổi)."""
    dau = dau_ma_nguon()
    dung = dung or threading.Event()
    bao_thong_tin(mc, cac_loai)
    lan_bao = time.monotonic()
    while not dung.is_set():
        if time.monotonic() - lan_bao > 300:            # thư mục đổi tên thêm / bớt: app thấy sau tối đa 5 phút
            bao_thong_tin(mc, cac_loai)
            lan_bao = time.monotonic()
        try:
            v = mc.nhan(cac_loai, may=trang_thai_may(cac_loai))
        except LoiMayChu as e:
            nhat_ky.warning('hỏi việc không được: %s', e)
            if mot_lan:
                return 1
            dung.wait(nghi * 3)
            continue
        if v is None:
            if mot_lan:
                return 0
            if dau_ma_nguon() != dau:
                nhat_ky.info('mã nguồn đã đổi — thoát để nạp bản mới')
                return MA_THOAT_DOI_MA
            dung.wait(nghi)
            continue
        lam_mot_viec(mc, v, kho_dem, workers, thu_muc_tam)
    return 0


def _thu_muc_may():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'BaNin' / 'tho'


def giu_mot_ban(may_chu):
    """Khóa file để một máy chỉ chạy một bản máy thợ cho một máy chủ → đối tượng file (giữ tới hết tiến trình) hoặc None khi đã có bản khác."""
    p = _thu_muc_may() / f'{hashlib.sha256(may_chu.encode()).hexdigest()[:12]}.khoa'
    p.parent.mkdir(parents=True, exist_ok=True)
    f = open(p, 'a+b')                                  # noqa: SIM115 — giữ mở suốt tiến trình
    try:
        if sys.platform == 'win32':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def tao_may_chu(may_chu, chuoi):
    import httpx
    return MayChu(httpx.Client(base_url=may_chu, headers={'Authorization': f'Bearer {chuoi}'},
                               timeout=httpx.Timeout(60, read=900), limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)))


def dich_khoa(may_chu):
    return f'khoa tho {may_chu}.BaNin'


def thu_ghi_cred(may_chu):
    """Windows Credential Manager của tài khoản này ghi được không: ghi rồi xóa một mục thử (không đụng mục khóa thợ đang có) — dang-ky
    hỏi TRƯỚC khi xin máy chủ cấp khóa, để không tạo thiết bị máy thợ rồi mất khóa."""
    from trung_tam import day_len
    dich = f'thu ghi {may_chu}.BaNin'
    if not day_len.ghi_cred(dich, 'thu', 'tho'):
        return False
    day_len._credential()[1].CredDeleteW(dich, 1, 0)
    return True


# ------------------------------------------------------------------------------------------------------------ chạy nền (Task Scheduler)
TEN_TAC_VU = r'\BaNin\May tho'
NHAT_KY_TOI_DA = 10 * 1024 * 1024
NGHI_KHI_LOI = 60


def file_nhat_ky():
    return _thu_muc_may() / 'nhat_ky.txt'


def _job_giet_khi_dong():
    """Windows: Job Object có JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE — tiến trình gắn vào (và con cháu của nó) bị dừng khi vỏ chết / bị
    Task Scheduler dừng, không để máy thợ mồ côi giữ việc. → hàm gắn(pid) (không làm gì ngoài Windows / khi không tạo được job)."""
    if sys.platform != 'win32':
        return lambda pid: None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE

    class GioiHan(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD), ('c', ctypes.c_size_t),
                    ('d', ctypes.c_size_t), ('e', wintypes.DWORD), ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class GioiHanMoRong(ctypes.Structure):
        _fields_ = [('co_ban', GioiHan), ('io', ctypes.c_uint64 * 6), ('i', ctypes.c_size_t), ('j', ctypes.c_size_t),
                    ('k', ctypes.c_size_t), ('l', ctypes.c_size_t)]
    job = k32.CreateJobObjectW(None, None)
    gh = GioiHanMoRong()
    gh.co_ban.LimitFlags = 0x2000                                  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(gh), ctypes.sizeof(gh)):
        return lambda pid: None

    def gan(pid):
        h = k32.OpenProcess(0x0101, False, pid)                    # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if h:
            k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h))
            k32.CloseHandle(wintypes.HANDLE(h))
    return gan


def giu_chay(argv_chay, nghi_khi_loi=NGHI_KHI_LOI, dung=None):
    """Vỏ chạy nền (Task Scheduler gọi bằng pythonw — không cửa sổ): chạy `python -m trung_tam.tho chay …` không cửa sổ, nhật ký ghi nối
    vào %LOCALAPPDATA%\\BaNin\\tho\\nhat_ky.txt (quá 10 MB thì đổi sang nhat_ky.1.txt); tiến trình thoát mã 3 (mã nguồn đổi) thì chạy
    lại ngay, mã khác (mất mạng lúc khởi động, khóa bị thu hồi…) thì chạy lại sau 60 giây."""
    dung = dung or threading.Event()
    python = Path(sys.executable)
    if python.name.lower() == 'pythonw.exe' and (python.parent / 'python.exe').is_file():
        python = python.parent / 'python.exe'
    co = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    nk = file_nhat_ky()
    nk.parent.mkdir(parents=True, exist_ok=True)
    gan = _job_giet_khi_dong()
    while not dung.is_set():
        if nk.is_file() and nk.stat().st_size > NHAT_KY_TOI_DA:
            os.replace(nk, nk.with_suffix('.1.txt'))
        with open(nk, 'ab') as f:
            con = subprocess.Popen([str(python), '-X', 'utf8', '-m', 'trung_tam.tho', 'chay', *argv_chay], cwd=str(GOC_DU_AN),
                                   stdout=f, stderr=subprocess.STDOUT, creationflags=co, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
            gan(con.pid)
            ma = con.wait()
        if ma != MA_THOAT_DOI_MA:
            dung.wait(nghi_khi_loi)
    return 0


def xml_tac_vu(lenh, tham_so, thu_muc):
    """Định nghĩa tác vụ Task Scheduler: chạy khi người dùng này đăng nhập, không giới hạn thời gian (mặc định của schtasks là 72 giờ),
    vẫn chạy khi máy xách tay dùng pin, tự chạy lại nếu lỗi."""
    from xml.sax.saxutils import escape
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Máy thợ Bá Nin: nhận việc OCR / bản đồ từ máy chủ trung tâm (python -m trung_tam.tho)</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{escape(os.environ.get('USERDOMAIN', ''))}\\{escape(os.environ.get('USERNAME', ''))}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(lenh)}</Command><Arguments>{escape(tham_so)}</Arguments><WorkingDirectory>{escape(thu_muc)}</WorkingDirectory></Exec></Actions>
</Task>
"""


def cai_tu_chay(argv_chay):
    """Đăng ký tác vụ Task Scheduler "BaNin\\May tho" chạy vỏ giu-chay bằng pythonw khi đăng nhập Windows, rồi chạy nó ngay."""
    if sys.platform != 'win32':
        raise SystemExit('Tự chạy bằng Task Scheduler chỉ có trên Windows.')
    py = Path(sys.executable)
    pyw = py.with_name('pythonw.exe') if py.with_name('pythonw.exe').is_file() else py
    tham_so = subprocess.list2cmdline(['-X', 'utf8', '-m', 'trung_tam.tho', 'giu-chay', *argv_chay])
    with tempfile.TemporaryDirectory() as tam:
        f = Path(tam) / 'tac_vu.xml'
        f.write_text(xml_tac_vu(str(pyw), tham_so, str(GOC_DU_AN)), encoding='utf-16')
        r = subprocess.run(['schtasks', '/Create', '/TN', TEN_TAC_VU, '/XML', str(f), '/F'], capture_output=True, text=True, errors='replace')
    if r.returncode != 0:
        raise SystemExit(f'✗ Không đăng ký được tác vụ Task Scheduler: {(r.stderr or r.stdout).strip()}')
    subprocess.run(['schtasks', '/End', '/TN', TEN_TAC_VU], capture_output=True)
    subprocess.run(['schtasks', '/Run', '/TN', TEN_TAC_VU], capture_output=True)
    print(f'✓ Đã đăng ký tác vụ "{TEN_TAC_VU.strip(chr(92))}" (chạy khi đăng nhập Windows) và chạy ngay. Nhật ký: {file_nhat_ky()}')
    return 0


def go_tu_chay():
    if sys.platform != 'win32':
        raise SystemExit('Tự chạy bằng Task Scheduler chỉ có trên Windows.')
    subprocess.run(['schtasks', '/End', '/TN', TEN_TAC_VU], capture_output=True)
    r = subprocess.run(['schtasks', '/Delete', '/TN', TEN_TAC_VU, '/F'], capture_output=True, text=True, errors='replace')
    if r.returncode != 0:
        raise SystemExit(f'✗ Không gỡ được tác vụ: {(r.stderr or r.stdout).strip()}')
    print('✓ Đã gỡ tác vụ tự chạy máy thợ. Máy thợ đang làm dở việc nào thì việc đó về hàng đợi sau tối đa 5 phút.')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.tho', description='Máy thợ: nhận việc nặng từ máy chủ trung tâm và làm')
    p.add_argument('lenh', choices=('dang-ky', 'chay', 'cai-tu-chay', 'go-tu-chay', 'giu-chay'),
                   help='dang-ky: cấp khóa thợ cho máy này (một lần); chay: vòng nhận việc; cai-tu-chay / go-tu-chay: đăng ký / gỡ tác vụ '
                        'Task Scheduler chạy máy thợ nền khi đăng nhập Windows; giu-chay: vỏ chạy nền mà tác vụ đó gọi')
    p.add_argument('--may-chu', required=True, help='địa chỉ máy chủ trung tâm, vd https://may-chu.example')
    p.add_argument('--ten', default=None, help='dang-ky: tên máy thợ hiện ở trang quản trị (mặc định "Máy thợ <tên máy>")')
    p.add_argument('--in-khoa', action='store_true',
                   help='dang-ky: không lưu khóa vào Windows Credential Manager mà in ra màn hình một lần (máy không ghi được Credential '
                        'Manager) — tự đặt vào biến TRUNG_TAM_KHOA_THO')
    p.add_argument('--loai', nargs='+', default=None, choices=[*LAM, *BO_LOAI_CU],
                   help='loại việc máy này nhận (mặc định: mọi loại làm được; day_len chỉ khi máy có thư mục data/ với địa bàn)')
    p.add_argument('--workers', type=int, default=4, help='số hồ sơ Bước 4 OCR song song (mặc định 4)')
    p.add_argument('--mot-lan', action='store_true', help='làm hết việc đang chờ rồi thoát')
    p.add_argument('--nghi', type=float, default=10, help='số giây nghỉ khi hàng đợi trống (mặc định 10)')
    p.add_argument('--thu-muc-doi-ten', nargs='+', default=[], metavar='THƯ MỤC',
                   help='thư mục PDF quét trên máy này cho Đổi tên theo mã GCN từ app (app chọn thư mục này hoặc thư mục con một cấp)')
    a = p.parse_args(argv)
    if a.loai is None:
        a.loai = [x for x in LAM if x != LOAI_DAY_LEN or co_du_lieu_may()]
    a.loai = [x for x in a.loai if x in LAM]
    if not a.loai:
        raise SystemExit('--loai không còn loại nào máy thợ làm — Bước 1 nay chạy trên máy chủ; bỏ --loai để nhận mọi loại máy thợ làm được.')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)       # mỗi lần hỏi hàng đợi (10 giây) một dòng → nhật ký phình ~1 MB/ngày
    may_chu = a.may_chu.rstrip('/')
    from trung_tam import day_len
    if a.lenh == 'dang-ky':
        chuoi = os.environ.get(day_len.BIEN_PHIEN) or day_len.phien_cua_app(may_chu)
        if not chuoi:
            raise SystemExit(f'Chưa có phiên đăng nhập cho {may_chu} — mở app Bá Nin, nhập đúng địa chỉ máy chủ này và đăng nhập bằng Gmail '
                             f'quản trị; hoặc đặt biến môi trường {day_len.BIEN_PHIEN}.')
        ten = a.ten or f'Máy thợ {socket.gethostname()}'
        if not a.in_khoa and not thu_ghi_cred(may_chu):
            raise SystemExit(f'✗ Tài khoản Windows này không ghi được Windows Credential Manager — chưa cấp khóa nào. Sửa Credential '
                             f'Manager rồi chạy lại dang-ky; hoặc chạy lại dang-ky kèm --in-khoa để in khóa ra màn hình một lần rồi tự '
                             f'đặt vào biến môi trường {BIEN_KHOA}.')
        try:
            kq = tao_may_chu(may_chu, chuoi).goi('POST', '/api/v1/quan-tri/may-tho', json={'ten': ten})
        except LoiMayChu as e:
            raise SystemExit(f'✗ Không cấp được khóa thợ: {e}') from None
        if a.in_khoa:
            print(f'✓ Đã cấp khóa cho "{ten}" (thiết bị số {kq["thiet_bi"]["id"]}) — không lưu vào Credential Manager. Khóa chỉ hiện lần này:')
            print(f'  {kq["khoa"]}')
            print(f'  Đặt khóa vào biến môi trường {BIEN_KHOA} của tài khoản chạy máy thợ, rồi xóa lịch sử màn hình này.')
            return 0
        if not day_len.ghi_cred(dich_khoa(may_chu), kq['khoa'], 'tho'):
            raise SystemExit(f'✗ Không lưu được khóa vào Windows Credential Manager — khóa vừa cấp cho "{ten}" không in ra màn hình và '
                             f'không dùng được: thu hồi thiết bị đó ở trang quản trị, rồi chạy lại dang-ky (kèm --in-khoa nếu '
                             f'Credential Manager vẫn không ghi được).')
        print(f'✓ Đã cấp khóa cho "{ten}" (thiết bị số {kq["thiet_bi"]["id"]}), lưu ở Credential Manager mục "{dich_khoa(may_chu)}".')
        print(f'  Chạy máy thợ: python -X utf8 -m trung_tam.tho chay --may-chu {may_chu}')
        return 0
    argv_chay = ['--may-chu', may_chu, '--workers', str(a.workers), '--nghi', str(a.nghi), '--loai', *a.loai]
    if a.thu_muc_doi_ten:
        argv_chay += ['--thu-muc-doi-ten', *(str(Path(x).resolve()) for x in a.thu_muc_doi_ten)]
    THU_MUC_DOI_TEN.update(cac_goc_doi_ten(a.thu_muc_doi_ten))
    if a.lenh == 'go-tu-chay':
        return go_tu_chay()
    if a.lenh == 'giu-chay':
        return giu_chay(argv_chay)
    chuoi = os.environ.get(BIEN_KHOA) or day_len.doc_cred(dich_khoa(may_chu))
    if not chuoi:
        raise SystemExit(f'Máy này chưa có khóa thợ cho {may_chu} — chạy một lần: python -X utf8 -m trung_tam.tho dang-ky --may-chu {may_chu}')
    if a.lenh == 'cai-tu-chay':
        return cai_tu_chay(argv_chay)
    khoa = giu_mot_ban(may_chu)
    if khoa is None:
        raise SystemExit('Máy này đang chạy một máy thợ khác cho máy chủ này — không chạy bản thứ hai.')
    mc = tao_may_chu(may_chu, chuoi)
    try:
        toi = mc.goi('GET', '/api/v1/toi')
    except LoiMayChu as e:
        raise SystemExit(f'✗ Máy chủ không nhận khóa thợ: {e} (khóa bị thu hồi thì chạy lại dang-ky)') from None
    CHU.update(thiet_bi_id=toi['thiet_bi']['id'], nguoi_id=toi['nguoi']['id'], may_chu=may_chu)
    nhat_ky.info('máy thợ "%s" nối %s, nhận việc: %s', toi['thiet_bi']['ten'], may_chu, ', '.join(a.loai))
    try:
        return vong(mc, a.loai, KhoDem(_thu_muc_may() / 'tep'), a.workers, a.mot_lan, a.nghi)
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    sys.exit(main())
