"""Cầu sang máy chủ tiếp nhận (TiepNhanBridge — 10-tong-hop mục 3; 04 A1–A5, B13–B15): máy chủ giao diện gọi hộ máy chủ tiếp nhận
(scripts/may_chu, cổng riêng, giữ tách) — trình duyệt không bao giờ gọi thẳng 8510.

Một bên ghi một ho_so.json:
- máy chủ tiếp nhận TRẢ LỜI → sửa mã / chuyển qua API quản trị cục bộ của nó (tiến trình đó ghi);
- cổng TỪ CHỐI kết nối (không ai nghe) → ghi thẳng file bằng scripts/may_chu (kho_tam, chuyen) với MỘT KhoTam dùng chung cho mỗi vùng
  chờ + khóa theo tên của vùng chờ (A3: mỗi lời gọi một KhoTam mới thì hai luồng không loại trừ nhau);
- kết nối được mà không trả lời kịp (bận dựng PDF, xử lý ảnh) → 503 may_chu_ban, KHÔNG ghi gì (A1, A2).

Cổng: biến môi trường GTDD_MAY_CHU_CONG (máy chủ thử trên bản sao dữ liệu đặt cổng khác để không bao giờ gọi máy chủ tiếp nhận của
data/ thật), không có thì config.MAY_CHU_CONG. Máy chủ do nút Mở nhận hồ sơ khởi động chạy đúng cổng đó với GTDD_DATA_ROOT của máy chủ
giao diện. scripts/may_chu_giao_dien.py --data-root <bản sao> tự đặt GTDD_MAY_CHU_CONG = 8530 khi chưa đặt.

Không bao giờ ghi qua máy chủ tiếp nhận của THƯ MỤC DỮ LIỆU KHÁC: /api/suc-khoe của nó trả `goc` (mang.dau_goc — băm đường dẫn gốc dữ
liệu); khác dấu của máy chủ giao diện (hay bản cũ không có dấu) → trạng thái 'khac', mọi lệnh qua nó 409 may_chu_khac_goc, không khởi động
chồng lên cổng đó. Địa bàn máy chủ tiếp nhận đang theo khác địa bàn của trang → 409 lech_dia_ban, không ghi qua nó (B14).

HTTPS (12/11/2026): máy chủ tiếp nhận nghe HTTPS chứng chỉ tự ký (chế độ tripod cần), bản cũ / --khong-https / máy thiếu cryptography thì
HTTP. Cầu tự dò: gọi bằng giao thức đã chạy được lần trước (lần đầu: HTTPS nếu thư mục dữ liệu này đã có CA, không thì HTTP — khỏi
gõ HTTP trần vào máy chủ HTTPS của chính mình, nó ghi lỗi ngắt kết nối vào tiep_nhan.log), bên kia nói giao thức còn lại (lỗi bắt tay TLS / ngắt ngay khi chưa trả lời
— yêu cầu chưa tới ứng dụng nên gọi lại không lặp việc) thì gọi lại bằng giao thức kia và nhớ. Chứng chỉ của máy chủ được kiểm theo CA
nội bộ của CHÍNH thư mục dữ liệu này (data/_he_thong/tiep_nhan/tls/ca.pem — may_chu/tls.py): không khớp nghĩa là cổng đang do máy chủ
tiếp nhận của thư mục dữ liệu khác giữ → trạng thái 'khac' như khi khác dấu gốc, không gửi gì qua nó.
"""

import http.client
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import config
from core import paths, thong_bao

from api.loi import LoiApi

CAU_BAN = 'Máy chủ tiếp nhận đang chạy nhưng chưa trả lời (đang bận) — chưa ghi gì; thử lại sau ít giây.'
CAU_KHAC_GOC = ('Cổng tiếp nhận {cong} đang có máy chủ tiếp nhận của thư mục dữ liệu khác (hoặc bản cũ chưa cập nhật) — chưa ghi gì. '
                'Tắt máy chủ tiếp nhận đó (vừa cập nhật thì khởi động lại chay_giao_dien.bat) rồi bấm Mở nhận hồ sơ.')
CAU_BAN_CU = ('Máy chủ tiếp nhận đang chạy là bản cũ, chưa có lệnh này — chưa ghi gì. Khởi động lại chay_giao_dien.bat (máy chủ tiếp nhận '
              'chạy kèm sẽ lên bản mới) rồi làm lại.')
CAU_TRIPOD_CU = ('Máy chủ tiếp nhận đang chạy là bản cũ, chưa có chế độ tripod — khởi động lại chay_giao_dien.bat (máy chủ tiếp nhận '
                 'chạy kèm sẽ lên bản mới) rồi làm lại.')
TRIPOD_CANH_TOI_THIEU = 2000    # ảnh tripod cạnh dài dưới mức này (khung hình video độ phân giải thấp) → trang cảnh báo; Bước 4 gửi model ảnh cạnh dài 2000
CAU_DOI = 'Hồ sơ vừa được sửa ở nơi khác (điện thoại / tab khác) — chưa ghi; xem lại rồi làm lại.'
CAU_LECH_DIA_BAN = ('Máy chủ tiếp nhận đang nhận cho địa bàn {db} — khác địa bàn đang chọn; chưa ghi gì. Đóng nhận hồ sơ rồi mở lại, '
                    'hoặc chọn lại địa bàn đó.')


class MayChuTat(ConnectionError):
    """Cổng máy chủ tiếp nhận từ chối kết nối: không có tiến trình nào nghe."""


class MayChuBan(ConnectionError):
    """Kết nối được nhưng không trả lời kịp / lỗi khác: máy chủ có thể đang chạy mà bận — không được ghi thẳng."""


class MayChuKhac(MayChuBan):
    """Máy chủ HTTPS ở cổng tiếp nhận đưa chứng chỉ không do CA của thư mục dữ liệu này ký: máy chủ của thư mục dữ liệu khác. Là một
    dạng MayChuBan để mọi chỗ chưa biết tới nó vẫn "không ghi gì"."""


def sai_giao_thuc(giao_thuc, ly_do):
    """Lỗi của một lần gọi có phải do bên kia nói giao thức còn lại không: gọi HTTPS mà gặp máy chủ HTTP → lỗi bắt tay TLS (không
    phải hết giờ, không phải chứng chỉ sai); gọi HTTP mà gặp máy chủ HTTPS → bị ngắt / trả byte không phải HTTP trước dòng trạng thái."""
    if isinstance(ly_do, (TimeoutError, ssl.SSLCertVerificationError)):
        return False
    if giao_thuc == 'https':
        return isinstance(ly_do, ssl.SSLError)
    return isinstance(ly_do, (ConnectionResetError, ConnectionAbortedError, http.client.BadStatusLine))


def ban():
    return LoiApi(503, 'may_chu_ban', CAU_BAN)


# ---- Thay máy chủ tiếp nhận BẢN CŨ của chính dự án này (11/11/2026). Kéo mã mới về mà máy chủ tiếp nhận đang chạy từ trước thì nó vẫn
# giữ cổng, không trả "dấu gốc" ở /api/suc-khoe (bản 1.0) → trang báo CAU_KHAC_GOC và người dùng phải tự tắt tiến trình (Windows:
# khởi động lại chay_giao_dien.bat; Mac không có .bat — người dùng: "fix cái này đi"). Nay nút Mở nhận tự thay, nhưng CHỈ khi nhận ra
# chắc chắn tiến trình giữ cổng là may_chu_tiep_nhan.py của đúng thư mục dự án này; mọi trường hợp khác giữ câu báo cũ, không đụng gì.
def tien_trinh_giu_cong(cong):
    """PID các tiến trình đang NGHE cổng TCP `cong` trên máy này ([] khi không tìm được / thiếu lệnh hệ thống)."""
    try:
        if os.name == 'nt':
            r = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True, timeout=10, errors='replace')
            pid = {d.split()[-1] for d in r.stdout.splitlines() if 'LISTENING' in d and d.split()[1].endswith(f':{cong}')}
        else:
            r = subprocess.run(['lsof', '-nP', f'-iTCP:{cong}', '-sTCP:LISTEN', '-t'], capture_output=True, text=True, timeout=10)
            pid = set(r.stdout.split())
        return sorted(int(x) for x in pid if x.isdigit() and int(x) != os.getpid())
    except (OSError, subprocess.SubprocessError, IndexError):
        return []


def la_may_chu_cua_du_an(pid, goc_ma):
    """Tiến trình `pid` có phải scripts/may_chu_tiep_nhan.py của thư mục mã `goc_ma` không: dòng lệnh phải có tên script, và hoặc ghi
    đường dẫn tuyệt đối của script trong `goc_ma`, hoặc (POSIX) thư mục làm việc của tiến trình là `goc_ma`. Không đọc được → False."""
    goc_ma = Path(goc_ma).resolve()
    kich_ban = goc_ma / 'scripts' / 'may_chu_tiep_nhan.py'
    try:
        if os.name == 'nt':
            lenh = subprocess.run(['powershell', '-NoProfile', '-Command',
                                   f'(Get-CimInstance Win32_Process -Filter "ProcessId={int(pid)}").CommandLine'],
                                  capture_output=True, text=True, timeout=15, errors='replace').stdout
            return 'may_chu_tiep_nhan.py' in lenh and os.path.normcase(str(kich_ban)) in os.path.normcase(lenh)
        lenh = subprocess.run(['ps', '-o', 'command=', '-p', str(int(pid))], capture_output=True, text=True, timeout=10).stdout
        if 'may_chu_tiep_nhan.py' not in lenh:
            return False
        if str(kich_ban) in lenh:
            return True
        cwd = subprocess.run(['lsof', '-a', '-p', str(int(pid)), '-d', 'cwd', '-Fn'], capture_output=True, text=True, timeout=10).stdout
        return any(d[1:] and Path(d[1:]).resolve() == goc_ma for d in cwd.splitlines() if d.startswith('n'))
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


class TiepNhanBridge:
    def __init__(self, root):
        self.root = Path(root)
        self._kho = {}
        self._khoa_kho = threading.Lock()
        self._tat_luc = 0.0
        self._giao_thuc = None                   # giao thức lần gọi gần nhất chạy được (goi tự dò lại khi máy chủ đổi); None = chưa gọi được lần nào
        self._tls = (None, None)                 # (dấu file CA, SSLContext) — nạp lại khi ca.pem đổi

    NHO_TAT_GIAY = 8.0

    @property
    def dau_goc(self):
        from may_chu import mang
        return mang.dau_goc(self.root)

    def khac_goc(self):
        return LoiApi(409, 'may_chu_khac_goc', CAU_KHAC_GOC.format(cong=self.cong))

    def kiem(self, dia_ban=None):
        """Trước mọi lệnh qua máy chủ tiếp nhận: → 'chay' (cùng gốc dữ liệu, cùng địa bàn nếu có) | 'tat' (ghi thẳng được); bận → 503;
        khác gốc → 409 may_chu_khac_goc; khác địa bàn → 409 lech_dia_ban."""
        tt, sk = self.suc_khoe(nho=False)
        if tt == 'ban':
            raise ban()
        if tt == 'khac':
            raise self.khac_goc()
        if tt == 'chay' and dia_ban and sk.get('dia_ban') and sk['dia_ban'] != dia_ban:
            raise LoiApi(409, 'lech_dia_ban', CAU_LECH_DIA_BAN.format(db=sk['dia_ban']))
        return tt

    # ------------------------------------------------------------------ nối
    @property
    def cong(self):
        try:
            return int(os.environ.get('GTDD_MAY_CHU_CONG') or config.MAY_CHU_CONG)
        except ValueError:
            return config.MAY_CHU_CONG

    def ngu_canh_tls(self):
        """SSLContext chỉ tin CA nội bộ của thư mục dữ liệu này (chưa có ca.pem → không tin ai: máy chủ HTTPS đang giữ cổng không
        phải của thư mục này)."""
        from may_chu import tls
        f = config.duong_dan(self.root)['HE_THONG_TIEP_NHAN'] / tls.THU_MUC / tls.TEP['ca']
        try:
            dau = (f.stat().st_mtime_ns, f.stat().st_size)
        except OSError:
            dau = None
        if self._tls[0] != dau or self._tls[1] is None:
            c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            if dau:
                c.load_verify_locations(cafile=str(f))
            self._tls = (dau, c)
        return self._tls[1]

    def tat_han(self, timeout=5.0):
        """True khi cổng TỪ CHỐI kết nối (Windows: ~2 giây mới báo từ chối nên không dựa vào hết giờ của urllib)."""
        try:
            socket.create_connection(('127.0.0.1', self.cong), timeout=timeout).close()
        except ConnectionRefusedError:
            return True
        except OSError:
            return False
        return False

    def goi(self, path, method='GET', body=None, timeout=2.0, tho=False):
        """→ (mã HTTP, dict JSON) — hoặc (mã, bytes, kiểu) khi tho=True. Từ chối kết nối → MayChuTat; không trả lời kịp → MayChuBan."""
        du_lieu = json.dumps(body).encode('utf-8') if body is not None else None
        dau = self._giao_thuc or ('https' if self.ngu_canh_tls().cert_store_stats()['x509_ca'] else 'http')
        for giao_thuc in (dau, 'http' if dau == 'https' else 'https'):
            req = urllib.request.Request(f'{giao_thuc}://127.0.0.1:{self.cong}{path}', data=du_lieu, method=method,
                                         headers={'X-GTDD': '1', 'Content-Type': 'application/json', 'Accept': 'application/json'})
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=self.ngu_canh_tls() if giao_thuc == 'https' else None) as r:
                    b = r.read()
                    self._giao_thuc = giao_thuc
                    if tho:
                        return r.status, b, r.headers.get('Content-Type', '')
                    return r.status, json.loads(b.decode('utf-8') or '{}')
            except urllib.error.HTTPError as e:
                self._giao_thuc = giao_thuc
                try:
                    return e.code, json.loads(e.read().decode('utf-8') or '{}')
                except ValueError:
                    return e.code, {'loi': f'Máy chủ tiếp nhận trả lỗi {e.code}'}
            except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
                ly_do = getattr(e, 'reason', e)
                if isinstance(ly_do, ssl.SSLCertVerificationError):
                    raise MayChuKhac(str(e)) from None
                if giao_thuc == dau and sai_giao_thuc(giao_thuc, ly_do):
                    continue                     # bên kia nói giao thức còn lại: gọi lại (yêu cầu chưa tới ứng dụng)
                if isinstance(ly_do, ConnectionRefusedError) or self.tat_han():
                    raise MayChuTat(str(e)) from None
                raise MayChuBan(str(e)) from None

    def suc_khoe(self, nho=True):
        """('chay', dict) | ('khac', dict) (máy chủ của thư mục dữ liệu khác / bản cũ không có dấu gốc) | ('tat', None) | ('ban', None).
        Trạng thái 'tat' nhớ NHO_TAT_GIAY giây (Windows mất ~2 giây mới báo cổng từ chối;
        trang hỏi mỗi 5 giây) — chỉ cho phần hiển thị: lệnh ghi luôn gọi thẳng goi() để quyết định ghi qua máy chủ hay ghi thẳng."""
        if nho and self._tat_luc and time.monotonic() - self._tat_luc < self.NHO_TAT_GIAY:
            return 'tat', None
        try:
            ma, d = self.goi('/api/suc-khoe')
        except MayChuTat:
            self._tat_luc = time.monotonic()
            return 'tat', None
        except MayChuKhac:                       # chứng chỉ không do CA của thư mục dữ liệu này ký: có dấu gốc (khác) → không bị coi là bản cũ để tắt
            return 'khac', {'goc': 'chung-chi-khac'}
        except MayChuBan:
            return 'ban', None
        self._tat_luc = 0.0
        if ma != 200 or not d.get('ok'):
            return 'ban', None
        return ('chay', d) if d.get('goc') == self.dau_goc else ('khac', d)

    def quan_tri(self, path, method='GET', body=None, timeout=5.0):
        """API /quan-tri/… → dict; máy chủ tắt / bận / khác gốc dữ liệu / trả lỗi → LoiApi câu tiếng Việt."""
        if self.kiem() == 'tat':
            raise LoiApi(409, 'may_chu_tat', 'Máy chủ tiếp nhận chưa chạy — bấm Mở nhận hồ sơ.')
        try:
            ma, d = self.goi(path, method, body if body is not None else ({} if method in ('POST', 'PUT') else None), timeout=timeout)
        except MayChuTat:
            raise LoiApi(409, 'may_chu_tat', 'Máy chủ tiếp nhận chưa chạy — bấm Mở nhận hồ sơ.') from None
        except MayChuBan:
            raise ban() from None
        if ma != 200:
            raise LoiApi(422 if 400 <= ma < 500 else 502, 'may_chu_loi',
                         thong_bao.cau_chuoi(d.get('loi')) or f'Máy chủ tiếp nhận trả lỗi {ma} — khởi động lại máy chủ tiếp nhận (chay_giao_dien.bat).')
        return d

    # ------------------------------------------------------------------ chế độ tripod (12/11/2026)
    def tripod(self):
        """Trạng thái điện thoại tripod cho phần hiển thị → {'san_sang', 'ten', 'rong', 'cao', 'kieu'}; máy chủ tắt / bận / khác gốc / bản
        cũ chưa có tuyến → chưa sẵn sàng (không ném lỗi: trang hỏi định kỳ)."""
        d = {}
        try:
            if self.suc_khoe()[0] == 'chay':
                ma, d = self.goi('/quan-tri/tripod')
                d = d if ma == 200 else {}
        except (MayChuTat, MayChuBan):
            d = {}
        a = d.get('anh') or {}
        return {'san_sang': bool(d.get('san_sang')), 'ten': str((d.get('thiet_bi') or {}).get('ten', '')),
                'rong': int(a.get('rong') or 0), 'cao': int(a.get('cao') or 0), 'kieu': str(a.get('kieu') or '')}

    def tripod_lenh(self, path, body, dia_ban=None, timeout=40.0):
        """Một lệnh của chế độ tripod qua API quản trị (ra lệnh chụp rồi chờ ảnh về — máy chủ tiếp nhận tự chờ tối đa 30 giây; tạo hồ sơ
        mới) → dict. Máy chủ tắt 409 may_chu_tat, bận 503, bản cũ 409 may_chu_cu; chưa có điện thoại tripod / đang chụp ảnh trước 409
        tripod_chua_san_sang; điện thoại không trả lời hoặc báo lỗi 502 tripod_loi; dữ liệu sai 422."""
        if self.kiem(dia_ban) == 'tat':
            raise LoiApi(409, 'may_chu_tat', 'Máy chủ tiếp nhận chưa chạy — bấm Mở nhận hồ sơ.')
        try:
            ma, d = self.goi(path, 'POST', body, timeout=timeout)
        except MayChuTat:
            raise LoiApi(409, 'may_chu_tat', 'Máy chủ tiếp nhận chưa chạy — bấm Mở nhận hồ sơ.') from None
        except MayChuBan:
            raise ban() from None
        if ma == 200:
            return d
        loi = str(d.get('loi', '')) if isinstance(d, dict) else ''
        if ma in (404, 405) and loi in ('Not Found', 'Method Not Allowed'):
            raise LoiApi(409, 'may_chu_cu', CAU_TRIPOD_CU)
        cau = thong_bao.cau_chuoi(loi) or f'Máy chủ tiếp nhận trả lỗi {ma}'
        if ma == 409:
            raise LoiApi(409, 'tripod_chua_san_sang', cau)
        raise LoiApi(502 if ma >= 500 else 422, 'tripod_loi' if ma >= 500 else 'du_lieu_sai', cau)

    @staticmethod
    def tripod_anh(d):
        """Phần 'anh_goc' của kết quả chụp → {'rong', 'cao', 'kieu', 'canh_bao'}: câu cảnh báo khi ảnh quá nhỏ để đọc chữ."""
        a = (d or {}).get('anh_goc') or {}
        rong, cao, kieu = int(a.get('rong') or 0), int(a.get('cao') or 0), str(a.get('kieu') or '')
        canh_bao = ''
        if 0 < max(rong, cao) < TRIPOD_CANH_TOI_THIEU:
            canh_bao = (f'Ảnh tripod chỉ {rong}×{cao} điểm ảnh' + (' (khung hình video — trình duyệt của điện thoại này không cho chụp ảnh đủ '
                        'độ phân giải)' if kieu != 'anh' else '') + ': chữ nhỏ và mã QR có thể không đọc được. Xem lại ảnh; chưa rõ thì '
                        'chụp trang này bằng cách chạm nút Chụp trên điện thoại.')
        return {'rong': rong, 'cao': cao, 'kieu': kieu, 'canh_bao': canh_bao}

    # ------------------------------------------------------------------ vùng chờ dùng chung (ghi thẳng khi máy chủ tắt hẳn)
    def kho(self, dd):
        from may_chu import kho_tam
        goc = str(Path(dd['TIEP_NHAN_DIR']))
        with self._khoa_kho:
            if goc not in self._kho:
                self._kho[goc] = kho_tam.KhoTam(goc)
            return self._kho[goc]

    @staticmethod
    def ten_khoa(dd):
        return f'tiep_nhan:{Path(dd["TIEP_NHAN_DIR"])}'

    def sua_ma(self, dd, ho_so_id, ma, khoa, rev=None):
        """Sửa mã một hồ sơ → {'ma', 'trang_thai', 'canh_bao'}. khoa = dv.khoa (KhoaTheoTen). rev: phiên bản ho_so.json trang đang xem —
        điện thoại / tab khác vừa sửa → 409 du_lieu_doi (không ghi đè)."""
        from may_chu import chuyen as CH
        from may_chu import kho_tam
        try:
            if self.kiem(dd.get('DIA_BAN')) == 'tat':          # cổng từ chối kết nối: ghi thẳng (không hỏi lại thêm ~2 giây)
                raise MayChuTat('tắt')
            code, d = self.goi(f'/quan-tri/ho-so/{ho_so_id}/ma', 'PUT', {'ma': ma, 'rev': rev})
        except MayChuBan:
            raise ban() from None
        except MayChuTat:
            with khoa.giu(self.ten_khoa(dd), cho=30):
                k = self.kho(dd)
                try:
                    hs = k.dat_ma(ho_so_id, ma, 'giao_dien', rev=rev)
                except kho_tam.RevCu:
                    raise LoiApi(409, 'du_lieu_doi', 'Hồ sơ vừa được sửa ở nơi khác (điện thoại / tab khác) — chưa ghi; xem lại mã rồi lưu lại.') from None
                except (kho_tam.KhongCo, kho_tam.SaiTrangThai, ValueError) as e:
                    raise LoiApi(422, 'du_lieu_sai', thong_bao.cau_loi(e), truong='ma') from None
                canh_bao = CH.kiem_trung(hs['ma'], hs['thon'], dd, k, bo_qua_id=hs['id']) if hs.get('ma') else ''
                return {'ma': hs['ma'], 'trang_thai': hs['trang_thai'], 'canh_bao': canh_bao}
        if code == 409 and 'vừa được sửa ở nơi khác' in str(d.get('loi', '')):          # KhoTam.RevCu ở máy chủ tiếp nhận
            raise LoiApi(409, 'du_lieu_doi', 'Hồ sơ vừa được sửa ở nơi khác (điện thoại / tab khác) — chưa ghi; xem lại mã rồi lưu lại.')
        if code != 200:
            raise LoiApi(422 if code == 400 or 404 <= code < 500 else 502, 'may_chu_loi',
                         thong_bao.cau_chuoi(d.get('loi')) or f'Máy chủ tiếp nhận trả lỗi {code}')
        return {'ma': d.get('ma', ma), 'trang_thai': d.get('trang_thai', ''), 'canh_bao': d.get('canh_bao', '')}

    def can_ban_moi(self, dia_ban=None):
        """Trước lệnh nhiều bước (Thu hồi: dời thư mục, gỡ kết quả OCR rồi mới ghi ho_so.json): máy chủ tiếp nhận đang chạy phải là bản
        có các lệnh sửa hồ sơ (≥ 1.1) — không thì 409 may_chu_cu trước khi đụng gì. Tắt hẳn → ghi thẳng được."""
        if self.kiem(dia_ban) != 'chay':
            return
        _, sk = self.suc_khoe(nho=False)
        try:
            ban_ = tuple(int(x) for x in str((sk or {}).get('phien_ban') or '0').split('.')[:2])
        except ValueError:
            ban_ = (0,)
        if ban_ < (1, 1):
            raise LoiApi(409, 'may_chu_cu', CAU_BAN_CU)

    def ghi(self, dd, khoa, path, method, body, thang, timeout=30.0):
        """Một lệnh sửa hồ sơ của trang Tiếp nhận (11/11/2026: mở lại, hoàn tất, đổi thôn, hủy, thu hồi, xóa / thay trang) theo đúng quy
        tắc một bên ghi: máy chủ tiếp nhận trả lời → gọi API quản trị `path` của nó; tắt hẳn → `thang(KhoTam dùng chung)` trong khóa vùng
        chờ; bận → 503. → dict hồ sơ (máy chủ: bản gọn; ghi thẳng: ho_so.json). Lỗi → LoiApi: rev cũ 409 du_lieu_doi, không có 404
        khong_co, sai trạng thái / dữ liệu 422 du_lieu_sai, máy chủ bản cũ chưa có lệnh 409 may_chu_cu."""
        from may_chu import kho_tam
        try:
            if self.kiem(dd.get('DIA_BAN')) == 'tat':
                raise MayChuTat('tắt')
            code, d = self.goi(path, method, body if body is not None else ({} if method in ('POST', 'PUT') else None), timeout=timeout)
        except MayChuBan:
            raise ban() from None
        except MayChuTat:
            with khoa.giu(self.ten_khoa(dd), cho=30):
                try:
                    return thang(self.kho(dd))
                except kho_tam.RevCu:
                    raise LoiApi(409, 'du_lieu_doi', CAU_DOI) from None
                except kho_tam.KhongCo as e:
                    raise LoiApi(404, 'khong_co', thong_bao.cau_loi(e)) from None
                except (kho_tam.SaiTrangThai, ValueError) as e:
                    raise LoiApi(422, 'du_lieu_sai', thong_bao.cau_loi(e)) from None
                except OSError as e:
                    raise LoiApi(423 if isinstance(e, PermissionError) else 422, 'loi_ghi', f'Không ghi được hồ sơ: {thong_bao.cau_loi(e)}') from None
        loi = str(d.get('loi', '')) if isinstance(d, dict) else ''
        if code == 409 and 'vừa được sửa ở nơi khác' in loi:
            raise LoiApi(409, 'du_lieu_doi', CAU_DOI)
        if code in (404, 405) and loi in ('Not Found', 'Method Not Allowed'):     # tuyến chưa có: máy chủ tiếp nhận bản trước 1.1
            raise LoiApi(409, 'may_chu_cu', CAU_BAN_CU)
        if code != 200:
            raise LoiApi(422 if 400 <= code < 500 else 502, 'may_chu_loi', thong_bao.cau_chuoi(loi) or f'Máy chủ tiếp nhận trả lỗi {code}')
        return d

    def chuyen(self, dd, ho_so_id, khoa):
        """Bàn giao một hồ sơ vào ho_so_quet → {'trang_thai', 'ly_do', 'loi'} (loi: câu khi không chuyển được hồ sơ này)."""
        from may_chu import chuyen as CH
        from may_chu import kho_tam
        try:
            if self.kiem(dd.get('DIA_BAN')) == 'tat':          # cổng từ chối kết nối: ghi thẳng (không hỏi lại thêm ~2 giây)
                raise MayChuTat('tắt')
            code, d = self.goi(f'/quan-tri/ho-so/{ho_so_id}/chuyen', 'POST', {}, timeout=120)
        except LoiApi as e:
            return {'trang_thai': '', 'ly_do': '', 'loi': e.loi}
        except MayChuBan:
            return {'trang_thai': '', 'ly_do': '', 'loi': CAU_BAN}
        except MayChuTat:
            with khoa.giu(self.ten_khoa(dd), cho=120):
                try:
                    hs = CH.chuyen_vao_ho_so_quet(self.kho(dd), ho_so_id, dd)
                except (kho_tam.KhongCo, kho_tam.SaiTrangThai, ValueError, OSError) as e:
                    return {'trang_thai': '', 'ly_do': '', 'loi': thong_bao.cau_loi(e)}
                return {'trang_thai': hs['trang_thai'], 'ly_do': thong_bao.cau_chuoi((hs.get('chuyen') or {}).get('ly_do', '')), 'loi': ''}
        if code != 200:
            return {'trang_thai': '', 'ly_do': '', 'loi': thong_bao.cau_chuoi(d.get('loi')) or f'Máy chủ tiếp nhận trả lỗi {code}'}
        return {'trang_thai': d.get('trang_thai', ''), 'ly_do': thong_bao.cau_chuoi((d.get('chuyen') or {}).get('ly_do', '')), 'loi': ''}

    # ------------------------------------------------------------------ Mở nhận hồ sơ: tường lửa → máy chủ → phiên (PIN dùng chung)
    def khoi_dong(self, cho_giay=20):
        """Máy chủ chưa chạy → khởi động tiến trình tách rời (đúng cổng, đúng GTDD_DATA_ROOT), chờ tới cho_giay giây → (ok, câu)."""
        tt, _ = self.suc_khoe(nho=False)
        if tt == 'chay':
            return True, 'Máy chủ tiếp nhận đang chạy'
        if tt == 'ban':
            return False, CAU_BAN
        thay_cu = False
        if tt == 'khac':                         # cổng đã có máy chủ của thư mục dữ liệu khác: không khởi động chồng, không ghi qua nó
            if not self.thay_ban_cu(_):          # … trừ khi đó là bản cũ của chính dự án này: tắt nó rồi khởi động bản mới
                return False, CAU_KHAC_GOC.format(cong=self.cong)
            thay_cu = True
        log = self.root / 'data' / '_he_thong' / 'log_giao_dien' / 'tiep_nhan.log'
        cf = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        env = {**os.environ, 'GTDD_DATA_ROOT': str(self.root)}
        env.pop('GTDD_DIA_BAN', None)
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, 'ab') as f:
                subprocess.Popen([sys.executable, '-X', 'utf8', str(paths.SCRIPTS / 'may_chu_tiep_nhan.py'), '--cong', str(self.cong)],
                                 cwd=str(paths.ROOT), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=cf, env=env)
        except OSError as e:
            return False, f'Không khởi động được máy chủ tiếp nhận: {thong_bao.cau_loi(e)}'
        for _ in range(int(cho_giay * 2)):
            time.sleep(0.5)
            if self.suc_khoe(nho=False)[0] == 'chay':
                return True, 'Đã thay máy chủ tiếp nhận bản cũ bằng bản mới' if thay_cu else 'Đã khởi động máy chủ tiếp nhận'
        return False, 'Máy chủ tiếp nhận không lên sau khi khởi động — xem nhật ký tiep_nhan.log'

    def thay_ban_cu(self, suc_khoe, cho_giay=10):
        """Máy chủ ở cổng tiếp nhận trả lời KHÔNG có dấu gốc (bản cũ, trước khi có `goc`) và tiến trình giữ cổng đúng là
        may_chu_tiep_nhan.py của thư mục mã này → tắt nó (SIGTERM), chờ cổng trống → True. Có dấu gốc mà khác (máy chủ của thư mục dữ
        liệu khác), không nhận ra tiến trình, hay tắt rồi cổng vẫn bận → False, không đụng gì thêm. Dữ liệu của phiên nhận (PIN, thiết
        bị, hồ sơ chờ) nằm trong data/ nên bản mới đọc lại được."""
        if (suc_khoe or {}).get('goc'):
            return False
        ds = tien_trinh_giu_cong(self.cong)
        if not ds or not all(la_may_chu_cua_du_an(p, paths.ROOT) for p in ds):
            return False
        for p in ds:
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                return False
        for _ in range(int(cho_giay * 4)):
            time.sleep(0.25)
            if self.tat_han(timeout=0.5):
                self._tat_luc = 0.0
                return True
        return False

    def bat_dau_nhan(self):
        """[(bước, ok, câu)] — tường lửa (bỏ qua khi đã có luật; không kiểm được → nhắc; mở hỏng vẫn làm tiếp — A5), máy chủ (không lên
        thì dừng), phiên. Hết giờ chờ hộp UAC / powershell (TimeoutExpired) thành một bước lỗi, không lỗi chương trình."""
        from core import tiep_nhan as TN
        kq = []
        try:
            co = TN.luat_tuong_lua_co()
        except subprocess.TimeoutExpired:
            co = None
        if co is False:
            try:
                ok, cau = TN.mo_tuong_lua()
            except subprocess.TimeoutExpired:
                ok, cau = False, 'Hết giờ chờ hộp hỏi quyền quản trị — bấm lại, hoặc chạy mo_cong_tiep_nhan.ps1 bằng chuột phải'
            kq.append(('Tường lửa', ok, cau))
        elif co is None:
            kq.append(('Tường lửa', True, 'Không kiểm được tường lửa Windows — nếu điện thoại không vào được, chạy mo_cong_tiep_nhan.ps1'))
        ok, cau = self.khoi_dong()
        kq.append(('Máy chủ', ok, cau))
        if not ok:
            return kq
        try:
            p = self.quan_tri('/quan-tri/phien', 'POST')
            kq.append(('Phiên', True, f'Đang nhận hồ sơ — PIN {p.get("pin")}'))
        except LoiApi as e:
            kq.append(('Phiên', False, f'Không mở được phiên: {e.loi}'))
        return kq
