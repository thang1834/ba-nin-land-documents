"""Ứng dụng FastAPI của máy chủ tiếp nhận: trang điện thoại (tĩnh, data/templates/may_chu/), API cho điện thoại (/api/…, cookie thiết
bị) và API quản trị chỉ nhận từ chính máy này (/quan-tri/…, cho máy chủ giao diện — trang Tiếp nhận / Nhập đơn gọi qua ui/api/cau_tiep_nhan.py). Mọi lỗi trả JSON {"loi": "<câu tiếng
Việt>"} — không lộ đường dẫn / traceback (quy ước thông báo 03/11/2026).

Ranh giới (middleware ranh_gioi): MỌI yêu cầu (kể cả GET) phải có header Host là địa chỉ của chính máy chủ này — localhost /
127.0.0.1 / IP LAN của máy, kèm đúng cổng (CauHinh.host_dung, 12/11/2026): khi máy chủ chạy HTTP, trang web lạ mở trên chính máy này
trỏ tên miền của nó về 127.0.0.1 (DNS rebinding) không gọi được phần quản trị. Yêu cầu không phải GET phải mang header X-GTDD: 1 và
Origin (nếu có) cùng host với Host — trang web khác trong điện thoại không gọi được API dù có cookie (CSRF); Content-Length tối đa
config.MAY_CHU_ANH_TOI_DA; phản hồi no-store. Lỗi không do dự án viết câu (ValueError của Python / thư viện) → câu cố định, chi tiết
in ra nhật ký máy chủ (cau_cua_du_an). Giải mã / nén ảnh và ghi trang chạy trong nhóm luồng để không chặn lượt chờ lệnh tripod.
Địa bàn: đọc lại mỗi yêu cầu (config.chon_dia_ban — thanh bên giao diện đổi địa bàn thì máy chủ theo ngay), trừ khi tạo với dia_ban cố
định (--dia-ban). Mã hồ sơ do RapidOCR đọc trong luồng nền sau khi lưu trang GCN đầu (goi_y_ma); dong_bo=True chạy ngay (test).

/api/don… (10/11/2026): điện thoại chụp CCCD hai mặt + ký cho ĐƠN ĐANG MỞ trên trang Nhập đơn đăng ký của máy này (may_chu/don.py —
theo máy, không theo địa bàn); xử lý ảnh (cắt thẻ, đọc QR / chữ) chạy trong threadpool để không chặn các yêu cầu khác.

Sửa hồ sơ từ trang Tiếp nhận (11/11/2026, bản 1.1): /quan-tri/ho-so/{id}/… thêm mo-lai (về Đang chụp + cờ mo_lai), hoan-tat, thon, thu-hoi,
trang (thay / thêm trang bằng JPEG đã chuẩn hóa gửi base64), DELETE trang, DELETE hồ sơ (hủy). Hồ sơ có cờ mo_lai thì điện thoại NÀO đã
ghép nối cũng mở được (ho_so_cua) và hiện trong danh sách hôm nay của nó — điện thoại chụp ban đầu có thể đã hết hạn ghép nối.

Ký bù đơn đã lưu (12/11/2026, bản 1.3): GET /api/ky-bu (đơn đã lưu ở trang Nhập đơn đăng ký chưa có chữ ký, mới trước) và POST
/api/ky-bu/{id} (ảnh chữ ký của khung ký) — điện thoại chọn đơn rồi ký, không cần bấm gì trên máy tính. Việc ghép chữ ký do ui/core/ky_bu
làm (cùng hàm với nút Ký bù của trang Nhập đơn): nạp lúc cần, đặt config về đúng địa bàn của yêu cầu (tao_don lấy Kính gửi / địa danh
theo config), từng yêu cầu một (dựng PDF bằng Edge 5–90 giây, chạy trong threadpool).

Chế độ tripod (12/11/2026, bản 1.2 — may_chu/tripod.py): /api/tripod/bat · tat · lenh (long-poll) · lenh/{id}/anh · lenh/{id}/loi cho điện
thoại; /quan-tri/tripod (trạng thái), /quan-tri/tripod/chup (máy tính ra lệnh chụp rồi chờ ảnh về), POST /quan-tri/ho-so (tạo hồ sơ mới
từ máy tính, gán cho điện thoại tripod). Máy chủ chạy HTTPS chứng chỉ tự ký (may_chu/tls.py; /ca.crt để điện thoại cài CA) vì trình duyệt
chỉ cho mở camera trong trang qua HTTPS; `tls=None` (thiếu cryptography / --khong-https) → HTTP như cũ, tripod không bật được.

Chụp bổ sung và nhãn chất lượng (13/11/2026, bản 1.4): GET /api/ho-so/bo-sung (hồ sơ hôm nay đã Hoàn tất chưa chuyển của mọi điện
thoại, kèm 'thieu') và POST /api/ho-so/{id}/mo-lai (điện thoại tự mở lại để chụp bổ sung); mỗi trang trả kèm 'canh_bao' (ANH.cham_anh:
ít điểm ảnh, mờ, tối) khi có, hồ sơ kèm 'thieu' (KT.thieu).

Sửa trang từ máy tính (13/11/2026, bản 1.5): POST /quan-tri/ho-so/{id}/trang/{trang}/sua (xoay, đổi GCN ↔ GT, dời trước / sau) và
/quan-tri/ho-so/{id}/doi-nhom (đổi cả nhóm GCN ↔ GT); bìa đổi thì đọc lại mã.
Dùng GT của hồ sơ khác (13/11/2026, bản 1.5): GET /api/ho-so/{id}/nguon-gt (hồ sơ cùng ngày, cùng địa bàn, chưa hủy, có GT) và POST
/api/ho-so/{id}/gt-tu/{id_khac} (KhoTam.chep_gt — chép trang GT thành file riêng, ghi 'gt_chep_tu'); hồ sơ kèm 'gt_chep_tu'.

Chỉnh 4 góc (14/11/2026, bản 1.6): POST /quan-tri/ho-so/{id}/trang/{trang}/nan {'goc': [[x, y] × 4] theo ảnh gốc | null, 'rev'} —
KhoTam.nan_trang ghi góc (ảnh gốc giữ nguyên, may_chu/nan.py nắn lúc xem / ghép PDF); trang bìa đổi hình thì đọc lại mã từ bìa đã nắn.
Đọc lại bìa (doc_lai_bia) dùng ảnh như trang hiện ra (đã nắn + xoay)."""

import asyncio
import ipaddress
import re
import sys
import threading
from contextlib import asynccontextmanager
from datetime import date, datetime
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

import config
from may_chu import anh as ANH
from may_chu import cccd, chuyen, goi_y_ma, mang, nan
from may_chu import don as DON
from may_chu import kho_tam as KT
from may_chu import tripod as TP
from may_chu.thiet_bi import SoThietBi, ngu_mot_chut

COOKIE = 'gtdd_tb'
HEADER = 'x-gtdd'
MAY_NAY = {'127.0.0.1', '::1', 'localhost', 'testclient'}
HOST_MAY_NAY = {'127.0.0.1', '::1', 'localhost'}       # tên máy trong header Host luôn nhận (cùng IP LAN của máy — CauHinh.host_dung)
PHIEN_BAN = '1.6'
CAU_SAI_HOST = 'Địa chỉ đang mở không phải địa chỉ của máy chủ tiếp nhận này — mở lại trang từ mã QR ở trang Tiếp nhận hồ sơ'
CAU_DU_LIEU_SAI = 'Dữ liệu gửi lên không hợp lệ — tải lại trang rồi làm lại'
_DUONG_DAN = re.compile(r'[A-Za-z]:[\\/]|\\\\|/(?:Users|home)/')      # đường dẫn tuyệt đối (ổ đĩa, UNC, thư mục nhà) lẫn trong câu lỗi


def tach_host(host):
    """Header Host → (tên chữ thường, bỏ ngoặc vuông của IPv6; cổng dạng chuỗi hoặc '')."""
    host = (host or '').strip().lower()
    if host.startswith('['):                               # [::1]:8510
        ten, _, sau = host[1:].partition(']')
        return ten, sau[1:] if sau.startswith(':') else ''
    ten, _, cong = host.partition(':')
    return ten, cong


def _la_ip(ten):
    try:
        ipaddress.ip_address(ten)
    except ValueError:
        return False
    return True


def cau_cua_du_an(exc):
    """Câu trả cho điện thoại / trang Tiếp nhận từ một lỗi: câu do chính dự án viết (có chữ tiếng Việt có dấu, không kèm đường dẫn
    tuyệt đối) giữ nguyên; chữ của Python / thư viện / hệ điều hành ("invalid literal for int()…", "Expecting value…", đường dẫn có
    tên tài khoản Windows) → CAU_DU_LIEU_SAI, chi tiết in ra nhật ký máy chủ (tiep_nhan.log) — như ui/core/thong_bao.py của giao diện."""
    s = str(exc).strip()
    if any(c.isalpha() and ord(c) > 127 for c in s) and not _DUONG_DAN.search(s):
        return s
    print(f'[tiếp nhận] chi tiết lỗi: {exc!r}', file=sys.stderr)
    return CAU_DU_LIEU_SAI


class CauHinh:
    """Trạng thái tiến trình máy chủ: root dữ liệu, địa bàn cố định (hoặc None = theo cau_hinh.json), cổng/IP cho URL + QR."""

    def __init__(self, root=None, dia_ban=None, goi_y=True, ip=None, cong=None, dong_bo=False, root_mau=None, tls=None):
        self.root = root or config.DATA_ROOT
        self.root_mau = root_mau or config.MAU_ROOT
        self.dia_ban_co_dinh = dia_ban
        self.goi_y = goi_y
        self.ip = ip
        self.cong = cong or config.MAY_CHU_CONG
        self.dong_bo = dong_bo
        self.so = SoThietBi(config.duong_dan(self.root)['HE_THONG_TIEP_NHAN'] / 'thiet_bi.json')
        self.don = DON.KhoDon(config.duong_dan(self.root)['HE_THONG_TIEP_NHAN'])
        self.tls = tls                     # may_chu.tls.ChungChi khi tiến trình nghe HTTPS; None = HTTP
        self.tripod = TP.Tripod()
        self._ip_lan = None                # IP LAN dò được lần gần nhất (host_dung dò lại khi Host không khớp)
        self._kho = {}
        self._khoa = threading.Lock()

    def dia_ban(self):
        return self.dia_ban_co_dinh or config.chon_dia_ban(self.root)

    def host_dung(self, host, noi=''):
        """Header Host có đúng là địa chỉ của máy chủ này không: localhost / 127.0.0.1 / IP LAN của máy (--ip, hoặc mang.ip_lan — dò
        lại khi không khớp: máy vừa đổi mạng Wi-Fi) / chính địa chỉ IP mà kết nối đi tới (noi — máy nhiều card mạng), kèm đúng cổng.
        Tên miền lạ trỏ về máy này (DNS rebinding) không bao giờ khớp."""
        ten, cong = tach_host(host)
        if not ten or not (cong == str(self.cong) or (not cong and self.cong == (443 if self.tls is not None else 80))):
            return False
        if ten in HOST_MAY_NAY or ten in (self.ip, self._ip_lan) or (ten == noi and _la_ip(ten)):
            return True
        self._ip_lan = mang.ip_lan()
        return ten == self._ip_lan

    def dd(self):
        db = self.dia_ban()
        if not db:
            raise HTTPException(409, 'Máy chưa chọn địa bàn — chọn ở ô Địa bàn làm việc đầu trang của giao diện rồi tải lại trang')
        return config.duong_dan(self.root, db, root_mau=self.root_mau)

    def kho(self, dd):
        goc = dd['TIEP_NHAN_DIR']
        with self._khoa:
            if goc not in self._kho:
                self._kho[goc] = KT.KhoTam(goc)
            return self._kho[goc]

    def ten_dia_ban(self, db):
        t = config.ten_dia_ban(self.root).get(db)
        return f'{t[1]}, {t[0]}' if t else db

    def van_tay_ca(self):
        return self.tls.van_tay() if self.tls is not None else ''

    def url(self, pin=None):
        """Liên kết trang điện thoại. Kèm PIN (liên kết ghép nối, mã QR) thì kèm cả vân tay CA (`fp=`) để app kiểm CA trước khi gửi PIN."""
        ip = self.ip or mang.ip_lan()
        if self.tls is not None:
            self.tls.phu(ip)               # máy vừa đổi mạng Wi-Fi: cấp lại chứng chỉ có IP mới trước khi phát liên kết / mã QR
        return mang.url_dien_thoai(ip, self.cong, pin, https=self.tls is not None, van_tay=self.van_tay_ca() if pin else None)


def _loi(ma, cau):
    return JSONResponse({'loi': cau}, status_code=ma)


def tao_ung_dung(root=None, dia_ban=None, goi_y=True, ip=None, cong=None, dong_bo=False, root_mau=None, tls=None):
    ch = CauHinh(root, dia_ban, goi_y, ip, cong, dong_bo, root_mau, tls)
    tp = ch.tripod
    @asynccontextmanager
    async def vong_doi(app):
        """Điện thoại rời Wi-Fi / đóng trang giữa lúc giữ lượt chờ lệnh tripod (hay giữa bắt tay TLS): vòng lặp asyncio trên Windows in
        nguyên traceback ConnectionResetError vào tiep_nhan.log cho mỗi lần. Không phải lỗi của máy chủ → bỏ qua; lỗi khác in như cũ."""
        loop = asyncio.get_running_loop()

        def xu_ly(loop, ngu_canh):
            if not isinstance(ngu_canh.get('exception'), ConnectionResetError):
                loop.default_exception_handler(ngu_canh)
        loop.set_exception_handler(xu_ly)
        yield

    app = FastAPI(title='Máy chủ tiếp nhận hồ sơ', version=PHIEN_BAN, docs_url=None, redoc_url=None, openapi_url=None, lifespan=vong_doi)
    app.state.cau_hinh = ch
    tinh = config.duong_dan(ch.root, root_mau=ch.root_mau)['TEMPLATES_DIR'] / 'may_chu'

    # ---------------------------------------------------------------- lỗi → {"loi": …}
    @app.exception_handler(HTTPException)
    async def _http(request, exc):
        return _loi(exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(request, exc):
        return _loi(422, 'Dữ liệu gửi lên thiếu hoặc sai kiểu')

    @app.exception_handler(KT.KhongCo)
    async def _khong_co(request, exc):
        return _loi(404, str(exc))

    @app.exception_handler(KT.RevCu)
    async def _rev(request, exc):
        return _loi(409, str(exc))

    @app.exception_handler(KT.SaiTrangThai)
    async def _trang_thai(request, exc):
        return _loi(409, str(exc))

    @app.exception_handler(DON.KhongCoPhien)
    async def _khong_co_don(request, exc):
        return _loi(404, str(exc))

    @app.exception_handler(ValueError)
    async def _gia_tri(request, exc):
        return _loi(422, cau_cua_du_an(exc))

    # ---------------------------------------------------------------- ranh giới
    @app.middleware('http')
    async def ranh_gioi(request: Request, call_next):
        if not ch.host_dung(request.headers.get('host'), str((request.scope.get('server') or ('',))[0] or '')):
            return _loi(403, CAU_SAI_HOST)
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            if request.headers.get(HEADER) != '1':
                return _loi(403, 'Thiếu dấu hiệu của trang chụp hồ sơ (X-GTDD) — mở lại trang từ mã QR')
            goc = request.headers.get('origin')
            if goc and urlsplit(goc).netloc.lower() != request.headers.get('host', '').lower():
                return _loi(403, 'Yêu cầu đến từ trang web khác, không nhận')
            try:
                dai = int(request.headers.get('content-length') or 0)
            except ValueError:
                dai = -1
            if dai < 0 or dai > config.MAY_CHU_ANH_TOI_DA + 256 * 1024:
                return _loi(413, f'Ảnh quá lớn (tối đa {config.MAY_CHU_ANH_TOI_DA // 1024 ** 2} MB)')
            if 'content-length' not in request.headers and request.headers.get('transfer-encoding'):   # chunked không có cỡ: không đọc trọn vào RAM (11/11/2026)
                return _loi(411, 'Thiếu kích thước nội dung (Content-Length) — gửi lại từ trang chụp hồ sơ')
        resp = await call_next(request)
        resp.headers['Cache-Control'] = 'no-store'
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        resp.headers['X-Frame-Options'] = 'DENY'
        resp.headers['Referrer-Policy'] = 'no-referrer'
        return resp

    # ---------------------------------------------------------------- xác thực
    def thiet_bi(request: Request):
        tb = ch.so.xac_thuc(request.cookies.get(COOKIE))
        if not tb:
            raise HTTPException(401, 'Điện thoại chưa ghép nối hoặc đã hết hạn — nhập PIN mới từ trang Tiếp nhận')
        return tb

    def may_nay(request: Request):
        if (request.client.host if request.client else '') not in MAY_NAY:
            raise HTTPException(403, 'Phần quản trị chỉ dùng được trên chính máy chủ')

    def ho_so_cua(kho, ho_so_id, tb):
        hs = kho.doc(ho_so_id)
        if hs.get('thiet_bi', {}).get('id') != tb['id'] and not (hs.get('mo_lai') and hs.get('trang_thai') == KT.DANG_CHUP):
            raise HTTPException(403, 'Hồ sơ này do điện thoại khác chụp')
        return hs

    def trang_gon(t):
        """Một trang cho điện thoại / trang Tiếp nhận: kèm lời nhắc chụp lại (ANH.cham_anh) khi có."""
        return {k: t[k] for k in ('id', 'loai', 'stt', 'rong', 'cao')} | ({'canh_bao': t['canh_bao']} if t.get('canh_bao') else {})

    def gon(hs):
        return {k: hs.get(k) for k in ('id', 'thon', 'ma', 'ma_goi_y', 'can_kiem', 'trang_thai', 'rev', 'tao_luc', 'cap_nhat_luc',
                                       'ma_ung_vien', 'ma_nguon', 'chuyen', 'gt_chep_tu')} | {
            'ly_do_kiem': goi_y_ma.TEN_LY_DO.get(hs.get('ly_do_kiem') or '', '') if hs.get('can_kiem') else '',
            'ten_trang_thai': KT.TEN_TRANG_THAI.get(hs.get('trang_thai'), ''), 'mo_lai': bool(hs.get('mo_lai')),
            'so_trang': {l: sum(1 for t in hs.get('trang', []) if t['loai'] == l) for l in KT.LOAI},
            'trang': [trang_gon(t) for t in hs.get('trang', [])], 'thieu': KT.thieu(hs)}

    def goi_y_nen(kho, ho_so_id, jpeg, bia_rev):
        """Đọc mã trang GCN 1 trong luồng nền; bia_rev là số bìa lúc gửi — bìa đổi trong lúc OCR chạy thì ghi_goi_y bỏ kết quả."""
        def chay():
            try:
                kq = goi_y_ma.doc_ma(jpeg)
                kho.ghi_goi_y(ho_so_id, kq['ma'], kq['can_kiem'], kq['ung_vien'], diem=kq.get('phieu'), ly_do=kq.get('ly_do', ''), bia_rev=bia_rev)
            except Exception:                         # không để luồng nền làm hỏng hồ sơ; mã sẽ là CHUARO khi Hoàn tất
                try:
                    kho.ghi_goi_y(ho_so_id, None, True, [], ly_do='bien_the_loi', bia_rev=bia_rev)
                except Exception:
                    pass
        if ch.dong_bo:
            chay()
        else:
            threading.Thread(target=chay, name=f'goi_y_ma {ho_so_id}', daemon=True).start()

    # ---------------------------------------------------------------- trang + sức khỏe
    @app.get('/')
    async def trang_chu():
        f = tinh / 'index.html'
        if not f.is_file():
            return Response('Trang chụp hồ sơ chưa được cài (thiếu data/templates/may_chu/index.html)', media_type='text/plain; charset=utf-8',
                            status_code=503)
        return FileResponse(f, media_type='text/html')

    if tinh.is_dir():
        app.mount('/tinh', StaticFiles(directory=str(tinh)), name='tinh')

    @app.get('/ca.crt')
    async def ca():
        """Chứng chỉ CA nội bộ (chỉ phần công khai) để điện thoại cài một lần — sau đó không còn cảnh báo chứng chỉ, kể cả khi máy đổi IP."""
        if ch.tls is None:
            raise HTTPException(404, 'Máy chủ đang chạy HTTP — không có chứng chỉ để cài')
        return Response(ch.tls.ca_pem(), media_type='application/x-x509-ca-cert', headers={'Content-Disposition': 'attachment; filename="gtdd-ca.crt"'})

    @app.get('/api/suc-khoe')
    async def suc_khoe():
        db = ch.dia_ban()
        return {'ok': True, 'phien_ban': PHIEN_BAN, 'dia_ban': db, 'ten': ch.ten_dia_ban(db) if db else '', 'gio': datetime.now().isoformat(timespec='seconds'),
                'goi_y_ma': bool(ch.goi_y and goi_y_ma.toa_do.co_rapidocr()), 'may_doc': goi_y_ma.toa_do.may_doc(), 'url': ch.url(), 'cong': ch.cong,
                'goc': mang.dau_goc(ch.root), 'https': ch.tls is not None, 'van_tay_ca': ch.van_tay_ca(),   # công khai như /ca.crt
                'phien': {k: v for k, v in ch.so.phien().items() if k in ('mo', 'so_thiet_bi', 'mo_luc', 'khoa_vi_sai_pin')}}   # công khai: KHÔNG lộ PIN (chỉ /quan-tri/phien)

    # ---------------------------------------------------------------- ghép nối
    @app.post('/api/ghep-noi')
    async def ghep_noi(request: Request):
        ip = request.client.host if request.client else ''
        if ch.so.bi_khoa(ip):
            raise HTTPException(429, 'Nhập sai PIN quá nhiều lần — chờ 10 phút rồi thử lại')
        body = await request.json()
        kq = ch.so.ghep_noi(str(body.get('pin', '')), body.get('ten', ''), ip)
        if not kq:
            ngu_mot_chut()
            p = ch.so.phien()
            raise HTTPException(401, 'PIN sai hoặc đã hết hạn — xem PIN đang hiện trên trang Tiếp nhận hồ sơ của máy chủ' if p.get('mo')
                                else 'Máy chủ tạm ngừng nhận ghép vì có nhiều lần nhập sai PIN — người trên máy bấm Mở nhận hồ sơ để tạo '
                                     'PIN mới rồi quét QR mới' if p.get('khoa_vi_sai_pin')
                                else 'Máy chủ chưa mở nhận hồ sơ — người trên máy bấm Mở nhận hồ sơ ở trang Tiếp nhận hồ sơ rồi quét QR mới')
        tb, token = kq
        resp = JSONResponse({'thiet_bi': tb})
        resp.set_cookie(COOKIE, SoThietBi.cookie(tb['id'], token), max_age=config.MAY_CHU_COOKIE_GIO * 3600, httponly=True, samesite='lax',
                        secure=ch.tls is not None)             # máy chủ chạy HTTPS: cookie thiết bị không bao giờ đi qua HTTP trần
        return resp

    @app.get('/api/toi')
    async def toi(tb=Depends(thiet_bi)):
        db = ch.dia_ban()
        return {'thiet_bi': tb, 'dia_ban': db, 'ten': ch.ten_dia_ban(db) if db else ''}

    @app.get('/api/thon')
    async def thon(tb=Depends(thiet_bi)):
        dd = ch.dd()
        ds = config.doc_thon(dd['THON_PATH'])
        if not ds:
            raise HTTPException(409, f'Địa bàn chưa khai thôn — {config.cau_khai_dia_ban("thon")} (trên giao diện máy tính)')
        return {'dia_ban': dd['DIA_BAN'], 'ten': ch.ten_dia_ban(dd['DIA_BAN']), 'thon': ds}

    @app.get('/api/dia-ban')
    async def dia_ban_app(tb=Depends(thiet_bi)):
        # cấu hình địa bàn đang chạy cho app Bá Nin Quét (tỉnh, xã, mã xã, xã cũ, thôn, thôn cũ, tờ bản đồ) — app thay bản đóng sẵn trong APK
        dd = ch.dd()
        return config.cau_hinh_app_tat_ca(ch.root, dia_ban=dd['DIA_BAN'])

    # ---------------------------------------------------------------- hồ sơ (điện thoại)
    @app.post('/api/ho-so')
    async def tao_ho_so(request: Request, tb=Depends(thiet_bi)):
        dd = ch.dd()
        body = await request.json()
        t = config.ten_don_vi(str(body.get('thon', '')))
        if t not in config.doc_thon(dd['THON_PATH']):
            raise HTTPException(409, f'Thôn "{t}" không có trong danh sách thôn của địa bàn')
        hs = ch.kho(dd).tao_ho_so(t, tb, dd['DIA_BAN'])
        return gon(hs)

    @app.get('/api/ho-so')
    async def ho_so_hom_nay(ngay: str = 'hom-nay', tb=Depends(thiet_bi)):
        dd = ch.dd()
        n = date.today() if ngay in ('', 'hom-nay') else date.fromisoformat(ngay)
        kho = ch.kho(dd)
        ds = [gon(h) for h in kho.liet_ke_ngay(n) if h.get('thiet_bi', {}).get('id') == tb['id'] and h.get('trang_thai') != KT.HUY]
        co = {h['id'] for h in ds}
        mo_lai = [gon(h) for h in kho.ds_mo_lai() if h['id'] not in co]      # máy tính mở lại để chụp: mọi điện thoại, mọi ngày — đứng đầu
        return {'ngay': n.isoformat(), 'ho_so': mo_lai + sorted(ds, key=lambda h: h['tao_luc'], reverse=True)}

    @app.get('/api/ho-so/bo-sung')
    async def ho_so_bo_sung(tb=Depends(thiet_bi)):
        """Hồ sơ hôm nay đã Hoàn tất mà chưa chuyển (chờ chuyển / trùng mã / lỗi chuyển) của MỌI điện thoại — để chụp bổ sung không cần
        người ở máy tính bấm Mở lại để chụp: hồ sơ còn thiếu (KT.thieu) đứng trước, rồi mới nhất trước. Khai trước /api/ho-so/{id}."""
        kho = ch.kho(ch.dd())
        ds = [gon(h) | {'thiet_bi': (h.get('thiet_bi') or {}).get('ten', ''), 'cua_toi': (h.get('thiet_bi') or {}).get('id') == tb['id']}
              for h in kho.liet_ke_ngay(date.today()) if h.get('trang_thai') in KT.CHO]
        ds.sort(key=lambda h: h['tao_luc'], reverse=True)
        return {'ngay': date.today().isoformat(), 'ho_so': sorted(ds, key=lambda h: not h['thieu'])}

    @app.get('/api/ho-so/{ho_so_id}')
    async def xem_ho_so(ho_so_id: str, tb=Depends(thiet_bi)):
        return gon(ho_so_cua(ch.kho(ch.dd()), ho_so_id, tb))

    @app.post('/api/ho-so/{ho_so_id}/mo-lai')
    async def mo_lai(ho_so_id: str, request: Request, tb=Depends(thiet_bi)):
        """Điện thoại mở lại một hồ sơ đã Hoàn tất chưa chuyển để chụp bổ sung (13/11/2026) — của máy nào cũng được, như nút Mở lại để
        chụp của trang Tiếp nhận: hồ sơ về Đang chụp + cờ mo_lai. Hồ sơ đang chụp của máy khác / đã chuyển / đã hủy → 409."""
        kho = ch.kho(ch.dd())
        if kho.doc(ho_so_id).get('trang_thai') not in KT.CHO:
            raise HTTPException(409, 'Chỉ mở lại được hồ sơ đã Hoàn tất mà chưa chuyển — hồ sơ đã chuyển thì nhờ người ở máy tính bấm Thu hồi')
        body = await request.json()
        return gon(kho.mo_lai(ho_so_id, rev=body.get('rev') if isinstance(body, dict) else None, boi=tb.get('ten') or tb['id']))

    @app.get('/api/ho-so/{ho_so_id}/nguon-gt')
    async def nguon_gt(ho_so_id: str, tb=Depends(thiet_bi)):
        """Hồ sơ lấy được GT cho hồ sơ đang chụp (KhoTam.nguon_gt: cùng ngày, cùng địa bàn, chưa hủy, có GT) của mọi điện thoại."""
        kho = ch.kho(ch.dd())
        ho_so_cua(kho, ho_so_id, tb)
        return {'ho_so': [{'id': h['id'], 'ma': h.get('ma'), 'thon': h.get('thon', ''), 'tao_luc': h.get('tao_luc', ''),
                           'so_gt': sum(1 for t in h.get('trang', []) if t['loai'] == 'GT'),
                           'thiet_bi': (h.get('thiet_bi') or {}).get('ten', ''), 'cua_toi': (h.get('thiet_bi') or {}).get('id') == tb['id']}
                          for h in kho.nguon_gt(ho_so_id)]}

    @app.post('/api/ho-so/{ho_so_id}/gt-tu/{nguon_id}')
    async def gt_tu(ho_so_id: str, nguon_id: str, request: Request, tb=Depends(thiet_bi)):
        """Dùng GT của hồ sơ khác (một chủ nhiều GCN cùng một CCCD, 13/11/2026): chép trang GT của nguon_id thành file riêng của hồ sơ
        đang chụp (KhoTam.chep_gt) — hồ sơ đã có GT / nguồn khác ngày, khác địa bàn, đã hủy, không có GT → 409."""
        kho = ch.kho(ch.dd())
        ho_so_cua(kho, ho_so_id, tb)
        body = await request.json()
        return gon(await run_in_threadpool(kho.chep_gt, ho_so_id, nguon_id, rev=body.get('rev') if isinstance(body, dict) else None))

    @app.post('/api/ho-so/{ho_so_id}/trang')
    async def tai_trang(ho_so_id: str, anh: UploadFile = File(...), loai: str = Form(...), op: str = Form(...), thay: str | None = Form(None),
                        tb=Depends(thiet_bi)):
        if len(op) < 12 or len(op) > 80:
            raise HTTPException(422, 'Khóa gửi ảnh (op) phải dài 12–80 ký tự')
        kho = ch.kho(ch.dd())
        hs = ho_so_cua(kho, ho_so_id, tb)
        if op in hs['op']:                                  # gửi lại: trả trang đã có, không xử lý ảnh
            return {'trang': trang_gon(KT.KhoTam.trang_cua(hs, hs['op'][op])), 'rev': hs['rev'], 'da_co': True}
        du_lieu = await anh.read()
        if len(du_lieu) > config.MAY_CHU_ANH_TOI_DA:
            raise HTTPException(413, f'Ảnh quá lớn (tối đa {config.MAY_CHU_ANH_TOI_DA // 1024 ** 2} MB)')
        try:
            jpeg, w, h = await run_in_threadpool(ANH.chuan_hoa_anh, du_lieu)
        except ANH.AnhQuaLon as e:
            raise HTTPException(413, str(e))
        except ANH.AnhKhongHopLe as e:
            raise HTTPException(415, str(e))
        except ANH.AnhHong as e:
            raise HTTPException(422, str(e))
        trang, hs, moi = await run_in_threadpool(kho.them_trang, ho_so_id, loai, jpeg, w, h, op, thay=thay or None)
        if moi and trang['loai'] == 'GCN' and trang['stt'] == 1 and ch.goi_y:
            goi_y_nen(kho, ho_so_id, jpeg, hs.get('bia_rev', 0))
        return {'trang': trang_gon(trang), 'rev': hs['rev'], 'da_co': not moi}

    @app.delete('/api/ho-so/{ho_so_id}/trang/{trang_id}')
    async def xoa_trang(ho_so_id: str, trang_id: str, tb=Depends(thiet_bi)):
        kho = ch.kho(ch.dd())
        bia_cu = ho_so_cua(kho, ho_so_id, tb).get('bia_rev', 0)
        hs = kho.xoa_trang(ho_so_id, trang_id)
        bia_moi = next((t for t in hs['trang'] if t['loai'] == 'GCN' and t['stt'] == 1), None)
        if hs.get('bia_rev', 0) != bia_cu and bia_moi and ch.goi_y:      # xóa trang GCN 1: trang kế thành bìa → đọc mã lại
            goi_y_nen(kho, ho_so_id, kho.duong_dan_anh(hs, bia_moi).read_bytes(), hs['bia_rev'])
        return {'rev': hs['rev']}

    @app.get('/api/ho-so/{ho_so_id}/trang/{trang_id}/thu-nho')
    async def thu_nho(ho_so_id: str, trang_id: str, tb=Depends(thiet_bi)):
        kho = ch.kho(ch.dd())
        hs = ho_so_cua(kho, ho_so_id, tb)
        f = kho.duong_dan_thu_nho(hs, KT.KhoTam.trang_cua(hs, trang_id))
        if not f.is_file():
            raise HTTPException(404, 'Chưa có ảnh nhỏ của trang này')
        return FileResponse(f, media_type='image/jpeg')

    @app.put('/api/ho-so/{ho_so_id}/ma')
    async def sua_ma(ho_so_id: str, request: Request, tb=Depends(thiet_bi)):
        dd = ch.dd()
        kho = ch.kho(dd)
        ho_so_cua(kho, ho_so_id, tb)
        body = await request.json()
        hs = kho.dat_ma(ho_so_id, str(body.get('ma', '')), 'dien_thoai', rev=body.get('rev'))
        return {'ma': hs['ma'], 'can_kiem': hs['can_kiem'], 'rev': hs['rev'], 'canh_bao': chuyen.kiem_trung(hs['ma'], hs['thon'], dd, kho, bo_qua_id=ho_so_id)}

    @app.post('/api/ho-so/{ho_so_id}/hoan-tat')
    async def hoan_tat(ho_so_id: str, request: Request, tb=Depends(thiet_bi)):
        kho = ch.kho(ch.dd())
        ho_so_cua(kho, ho_so_id, tb)
        body = await request.json()
        hs = kho.hoan_tat(ho_so_id, rev=body.get('rev'))
        return {'trang_thai': hs['trang_thai'], 'ma': hs['ma'], 'can_kiem': hs['can_kiem'], 'rev': hs['rev']}

    @app.delete('/api/ho-so/{ho_so_id}')
    async def huy(ho_so_id: str, tb=Depends(thiet_bi)):
        kho = ch.kho(ch.dd())
        ho_so_cua(kho, ho_so_id, tb)
        return {'trang_thai': kho.huy(ho_so_id)['trang_thai']}

    # ---------------------------------------------------------------- đơn đang mở trên trang Nhập đơn đăng ký (điện thoại)
    @app.get('/api/don')
    async def don_dang_mo(tb=Depends(thiet_bi)):
        id_ = ch.don.hien_tai()
        return DON.gon(ch.don.doc(id_)) if id_ else {'id': None}

    @app.post('/api/don/{don_id}/anh')
    async def don_gui_anh(don_id: str, anh: UploadFile = File(...), loai: str = Form(...), tb=Depends(thiet_bi)):
        du_lieu = await anh.read()
        if len(du_lieu) > config.MAY_CHU_ANH_TOI_DA:
            raise HTTPException(413, f'Ảnh quá lớn (tối đa {config.MAY_CHU_ANH_TOI_DA // 1024 ** 2} MB)')
        try:
            p = await run_in_threadpool(ch.don.luu_anh, don_id, loai, du_lieu)
        except ANH.AnhQuaLon as e:
            raise HTTPException(413, str(e))
        except ANH.AnhKhongHopLe as e:
            raise HTTPException(415, str(e))
        except (ANH.AnhHong, cccd.ChuaKy) as e:
            raise HTTPException(422, str(e))
        return DON.gon(p)

    @app.get('/api/don/{don_id}/anh/{loai}')
    async def don_xem_anh(don_id: str, loai: str, tb=Depends(thiet_bi)):
        f = ch.don.duong_dan(don_id, loai)
        if not f.is_file():
            raise HTTPException(404, f'Đơn chưa có ảnh {DON.TEN_LOAI.get(loai, loai).lower()}')
        return FileResponse(f, media_type='image/png' if loai == 'chu_ky' else 'image/jpeg')

    @app.delete('/api/don/{don_id}/anh/{loai}')
    async def don_xoa_anh(don_id: str, loai: str, tb=Depends(thiet_bi)):
        return DON.gon(ch.don.xoa_anh(don_id, loai))

    # ---------------------------------------------------------------- ký bù đơn đã lưu (điện thoại, 12/11/2026)
    khoa_ky_bu = threading.Lock()

    def loi_ky_bu():
        """(ui/core/ky_bu, ui/core/so_don) — máy chủ tiếp nhận không nạp ui/ lúc khởi động; chỉ mục ký bù cần phần lõi của trang Nhập đơn."""
        import sys
        from pathlib import Path
        ui = str(Path(config.__file__).resolve().parent.parent / 'ui')
        if ui not in sys.path:
            sys.path.insert(0, ui)
        from core import ky_bu, so_don
        return ky_bu, so_don

    def ds_ky_bu(dd):
        KB, SD = loi_ky_bu()
        return [{'id': r['id'], 'ho_ten': r.get('ho_ten') or '', 'ma': r.get('ma') or '', 'thon': r.get('thon') or '',
                 'so_thua': len(r.get('thua') or []), 'ngay': SD.nhan_ngay(n)} for n, r in KB.chua_ky(SD.SoDon(dd['NHAP_DON_DIR']))]

    def lam_ky_bu(db, dd, don_id, chu_ky, ten_may):
        KB, SD = loi_ky_bu()
        with khoa_ky_bu:
            config.dat_dia_ban(db, root=ch.root, root_mau=ch.root_mau)      # tao_don / Bước 3 đọc địa bàn từ config của tiến trình
            try:
                return KB.ky_bu(SD.SoDon(dd['NHAP_DON_DIR']), don_id, chu_ky, dd, nguon=f'điện thoại {ten_may}'.strip())
            except KB.LoiKyBu as e:
                raise HTTPException(e.http, e.cau) from None
            except PermissionError:
                raise HTTPException(423, 'File đơn của hồ sơ đang mở trên máy tính — nhờ người ở máy tính đóng file rồi gửi lại chữ ký') from None
            except OSError:
                raise HTTPException(422, 'Máy tính chưa ghi được đơn đã ký — thử gửi lại chữ ký') from None

    @app.get('/api/ky-bu')
    async def ky_bu_danh_sach(tb=Depends(thiet_bi)):
        return {'ds': await run_in_threadpool(ds_ky_bu, ch.dd())}

    @app.post('/api/ky-bu/{don_id}')
    async def ky_bu_gui(don_id: str, anh: UploadFile = File(...), tb=Depends(thiet_bi)):
        dd = ch.dd()
        du_lieu = await anh.read()
        if len(du_lieu) > config.MAY_CHU_ANH_TOI_DA:
            raise HTTPException(413, f'Ảnh quá lớn (tối đa {config.MAY_CHU_ANH_TOI_DA // 1024 ** 2} MB)')
        try:
            chu_ky = await run_in_threadpool(cccd.chuan_chu_ky, du_lieu)
        except ANH.AnhQuaLon as e:
            raise HTTPException(413, str(e))
        except (cccd.ChuaKy, ValueError) as e:
            raise HTTPException(422, cau_cua_du_an(e))
        kq = await run_in_threadpool(lam_ky_bu, dd['DIA_BAN'], dd, don_id, chu_ky, tb.get('ten') or '')
        return {k: kq[k] for k in ('ma', 'thon', 'ho_ten', 'ngay_don', 'loi_phien')}

    # ---------------------------------------------------------------- chế độ tripod (điện thoại)
    @app.post('/api/tripod/bat')
    async def tripod_bat(request: Request, tb=Depends(thiet_bi)):
        body = await request.json()
        return {'ok': True, 'thay': tp.bat(tb, body if isinstance(body, dict) else None)}

    @app.post('/api/tripod/tat')
    async def tripod_tat(tb=Depends(thiet_bi)):
        tp.tat(tb['id'])
        return {'ok': True}

    @app.get('/api/tripod/lenh')
    async def tripod_lenh(request: Request, tb=Depends(thiet_bi)):
        """Long-poll: giữ tới TP.CHO_LENH giây, trả ngay khi máy tính ra lệnh chụp → {'lenh': {'id', 'kieu', 'nhan'} | None}. Điện
        thoại khác đã bật tripod → 409 (máy này thoát chế độ tripod)."""
        if not tp.la(tb['id']):
            raise HTTPException(409, TP.CAU_BI_THAY)
        tp.vao_cho()
        try:
            await TP.cho(lambda: tp.co_lenh(tb['id']) or not tp.la(tb['id']), TP.CHO_LENH, ngat=request.is_disconnected)
        finally:
            tp.ra_cho()
        if not tp.la(tb['id']):
            raise HTTPException(409, TP.CAU_BI_THAY)
        return {'lenh': tp.nhan_lenh(tb['id'])}

    @app.post('/api/tripod/lenh/{lenh_id}/anh')
    async def tripod_anh(lenh_id: str, anh: UploadFile = File(...), kieu: str = Form('khung'), tb=Depends(thiet_bi)):
        """Ảnh của một lệnh chụp: ghi vào ĐÍCH ghi trong lệnh (hồ sơ + loại + trang cần thay, hoặc đơn + mặt thẻ) — không theo gì điện
        thoại gửi. Lệnh hết hạn → 409, ảnh bỏ. Ảnh không dùng được → lỗi về cả điện thoại lẫn máy tính đang chờ."""
        try:
            l = tp.lenh_cua(lenh_id, tb['id'])
        except TP.HetHan as e:
            raise HTTPException(409, str(e))
        du_lieu = await anh.read()
        try:
            if len(du_lieu) > config.MAY_CHU_ANH_TOI_DA:
                raise HTTPException(413, f'Ảnh quá lớn (tối đa {config.MAY_CHU_ANH_TOI_DA // 1024 ** 2} MB)')
            kq = {'anh_goc': {**ANH.kich_thuoc(du_lieu), 'kieu': 'anh' if kieu == 'anh' else 'khung', 'kb': len(du_lieu) // 1024}}
            d = l['dich']
            if l['kieu'] == 'don':
                p = await run_in_threadpool(ch.don.luu_anh, d['don_id'], d['loai'], du_lieu)
                kq['don'] = DON.gon(p)
            else:
                kho = ch.kho(ch.dd())
                jpeg, w, h = await run_in_threadpool(ANH.chuan_hoa_anh, du_lieu)
                trang, hs, moi = await run_in_threadpool(kho.them_trang, d['ho_so_id'], d['loai'], jpeg, w, h, f'tripod-{lenh_id}',
                                                         thay=d.get('thay') or None)
                if moi and trang['loai'] == 'GCN' and trang['stt'] == 1 and ch.goi_y:
                    goi_y_nen(kho, d['ho_so_id'], jpeg, hs.get('bia_rev', 0))
                kq['trang'] = trang_gon(trang)
                kq['rev'] = hs['rev']
        except HTTPException as e:
            tp.xong(lenh_id, loi=str(e.detail))
            raise
        except ANH.AnhQuaLon as e:
            tp.xong(lenh_id, loi=str(e))
            raise HTTPException(413, str(e))
        except ANH.AnhKhongHopLe as e:
            tp.xong(lenh_id, loi=str(e))
            raise HTTPException(415, str(e))
        except (ANH.AnhHong, cccd.ChuaKy, KT.KhongCo, KT.RevCu, KT.SaiTrangThai, DON.KhongCoPhien, ValueError) as e:
            cau = cau_cua_du_an(e)                 # ValueError không do dự án viết câu: câu cố định cho cả điện thoại lẫn máy tính đang chờ
            tp.xong(lenh_id, loi=cau)
            raise HTTPException(422, cau)
        tp.xong(lenh_id, ket_qua=kq)
        return {'ok': True, 'nhan': l['nhan'], 'anh_goc': kq['anh_goc']}

    @app.post('/api/tripod/lenh/{lenh_id}/loi')
    async def tripod_loi(lenh_id: str, request: Request, tb=Depends(thiet_bi)):
        """Điện thoại không chụp được (camera lỗi, trang vừa bị ẩn): báo ngay cho máy tính đang chờ thay vì để hết giờ."""
        try:
            tp.lenh_cua(lenh_id, tb['id'])
        except TP.HetHan as e:
            raise HTTPException(409, str(e))
        body = await request.json()
        tp.xong(lenh_id, loi='Điện thoại tripod không chụp được: ' + (str(body.get('loi') or 'không rõ lý do')[:200]))
        return {'ok': True}

    # ---------------------------------------------------------------- quản trị (chỉ máy này)
    @app.post('/quan-tri/pin', dependencies=[Depends(may_nay)])
    async def tao_pin():
        pin, het_han = ch.so.tao_pin()
        return {'pin': pin, 'het_han': het_han, 'url': ch.url(pin)}

    @app.get('/quan-tri/qr.png', dependencies=[Depends(may_nay)])
    async def qr(pin: str = ''):
        p = ch.so.phien()
        return Response(mang.qr_png(ch.url(pin or (p.get('pin') if p.get('mo') else None))), media_type='image/png')

    @app.get('/quan-tri/phien', dependencies=[Depends(may_nay)])
    async def phien():
        p = ch.so.phien()
        return {**p, 'url': ch.url(p.get('pin') if p.get('mo') else None)}

    @app.post('/quan-tri/phien', dependencies=[Depends(may_nay)])
    async def mo_phien():
        p = ch.so.mo_phien()
        return {**p, 'url': ch.url(p['pin'])}

    @app.delete('/quan-tri/phien', dependencies=[Depends(may_nay)])
    async def dong_phien():
        return {'da_thu_hoi': ch.so.dong_phien(), **ch.so.phien()}

    @app.get('/quan-tri/thiet-bi', dependencies=[Depends(may_nay)])
    async def thiet_bi_ds():
        return {'thiet_bi': ch.so.danh_sach()}

    @app.delete('/quan-tri/thiet-bi/{tb_id}', dependencies=[Depends(may_nay)])
    async def thu_hoi(tb_id: str):
        if not ch.so.thu_hoi(tb_id):
            raise HTTPException(404, 'Không có thiết bị này')
        return {'ok': True}

    @app.get('/quan-tri/ho-so', dependencies=[Depends(may_nay)])
    async def ho_so_ngay(ngay: str = ''):
        dd = ch.dd()
        n = date.today() if not ngay else date.fromisoformat(ngay)
        return {'ngay': n.isoformat(), 'ho_so': [gon(h) for h in ch.kho(dd).liet_ke_ngay(n)]}

    @app.put('/quan-tri/ho-so/{ho_so_id}/ma', dependencies=[Depends(may_nay)])
    async def qt_sua_ma(ho_so_id: str, request: Request):
        dd = ch.dd()
        kho = ch.kho(dd)
        body = await request.json()
        hs = kho.dat_ma(ho_so_id, str(body.get('ma', '')), 'giao_dien', rev=body.get('rev'))
        return {'ma': hs['ma'], 'can_kiem': hs['can_kiem'], 'rev': hs['rev'], 'trang_thai': hs['trang_thai'],
                'canh_bao': chuyen.kiem_trung(hs['ma'], hs['thon'], dd, kho, bo_qua_id=ho_so_id)}

    @app.post('/quan-tri/ho-so/{ho_so_id}/chuyen', dependencies=[Depends(may_nay)])
    async def qt_chuyen(ho_so_id: str):
        dd = ch.dd()
        hs = chuyen.chuyen_vao_ho_so_quet(ch.kho(dd), ho_so_id, dd)
        return gon(hs)

    # ---- sửa hồ sơ từ trang Tiếp nhận (11/11/2026): máy chủ này là bên ghi ho_so.json khi nó đang chạy
    @app.post('/quan-tri/ho-so/{ho_so_id}/mo-lai', dependencies=[Depends(may_nay)])
    async def qt_mo_lai(ho_so_id: str, request: Request):
        body = await request.json()
        return gon(ch.kho(ch.dd()).mo_lai(ho_so_id, rev=body.get('rev')))

    @app.post('/quan-tri/ho-so/{ho_so_id}/hoan-tat', dependencies=[Depends(may_nay)])
    async def qt_hoan_tat(ho_so_id: str, request: Request):
        body = await request.json()
        return gon(ch.kho(ch.dd()).hoan_tat(ho_so_id, rev=body.get('rev')))

    @app.put('/quan-tri/ho-so/{ho_so_id}/thon', dependencies=[Depends(may_nay)])
    async def qt_doi_thon(ho_so_id: str, request: Request):
        dd = ch.dd()
        body = await request.json()
        t = config.ten_don_vi(str(body.get('thon', '')))
        if t not in config.doc_thon(dd['THON_PATH']):
            raise HTTPException(409, f'Thôn "{t}" không có trong danh sách thôn của địa bàn')
        return gon(ch.kho(dd).doi_thon(ho_so_id, t, rev=body.get('rev')))

    @app.post('/quan-tri/ho-so/{ho_so_id}/thu-hoi', dependencies=[Depends(may_nay)])
    async def qt_thu_hoi(ho_so_id: str, request: Request):
        body = await request.json()
        return gon(ch.kho(ch.dd()).thu_hoi(ho_so_id, body.get('chi_tiet') if isinstance(body.get('chi_tiet'), dict) else None))

    @app.delete('/quan-tri/ho-so/{ho_so_id}', dependencies=[Depends(may_nay)])
    async def qt_huy(ho_so_id: str):
        return gon(ch.kho(ch.dd()).huy(ho_so_id, boi='giao_dien'))

    @app.post('/quan-tri/ho-so/{ho_so_id}/trang', dependencies=[Depends(may_nay)])
    async def qt_them_trang(ho_so_id: str, request: Request):
        """Thay / thêm một trang bằng JPEG máy chủ giao diện đã chuẩn hóa (ANH.chuan_hoa_anh) gửi base64 — không nén lại lần nữa."""
        import base64
        import binascii
        body = await request.json()
        try:
            jpeg = base64.b64decode(str(body.get('anh_b64') or ''), validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, 'Ảnh gửi lên không đọc được')
        if not jpeg or len(jpeg) > config.MAY_CHU_ANH_TOI_DA:
            raise HTTPException(422, 'Ảnh gửi lên trống hoặc quá lớn')
        op = str(body.get('op') or '')
        if len(op) < 12 or len(op) > 80:
            raise HTTPException(422, 'Khóa gửi ảnh (op) phải dài 12–80 ký tự')
        kho = ch.kho(ch.dd())
        trang, hs, moi = await run_in_threadpool(kho.them_trang, ho_so_id, str(body.get('loai') or ''), jpeg, int(body.get('rong') or 0),
                                                 int(body.get('cao') or 0), op, thay=body.get('thay') or None, giao_dien=True)
        if moi and trang['loai'] == 'GCN' and trang['stt'] == 1 and ch.goi_y:
            goi_y_nen(kho, ho_so_id, jpeg, hs.get('bia_rev', 0))
        return gon(hs)

    @app.delete('/quan-tri/ho-so/{ho_so_id}/trang/{trang_id}', dependencies=[Depends(may_nay)])
    async def qt_xoa_trang(ho_so_id: str, trang_id: str):
        kho = ch.kho(ch.dd())
        bia_cu = kho.doc(ho_so_id).get('bia_rev', 0)
        hs = kho.xoa_trang(ho_so_id, trang_id, giao_dien=True)
        bia_moi = next((t for t in hs['trang'] if t['loai'] == 'GCN' and t['stt'] == 1), None)
        if hs.get('bia_rev', 0) != bia_cu and bia_moi and ch.goi_y:
            goi_y_nen(kho, ho_so_id, kho.duong_dan_anh(hs, bia_moi).read_bytes(), hs['bia_rev'])
        return gon(hs)

    def doc_lai_bia(kho, hs, bia_cu):
        """Trang GCN 1 vừa đổi (sửa trang / đổi nhóm / xóa trang) → đọc lại mã từ bìa mới trong luồng nền."""
        bia_moi = next((t for t in hs['trang'] if t['loai'] == 'GCN' and t['stt'] == 1), None)
        if hs.get('bia_rev', 0) != bia_cu and bia_moi and ch.goi_y:
            goi_y_nen(kho, hs['id'], nan.anh_trang(kho.duong_dan_anh(hs, bia_moi).read_bytes(), bia_moi), hs['bia_rev'])

    @app.post('/quan-tri/ho-so/{ho_so_id}/trang/{trang_id}/sua', dependencies=[Depends(may_nay)])
    async def qt_sua_trang(ho_so_id: str, trang_id: str, request: Request):
        """Sửa trang từ trang Tiếp nhận (13/11/2026, bản 1.5): {'viec': xoay_trai | xoay_phai | doi_loai | len | xuong, 'rev'}."""
        body = await request.json()
        kho = ch.kho(ch.dd())
        bia_cu = kho.doc(ho_so_id).get('bia_rev', 0)
        hs = await run_in_threadpool(kho.sua_trang, ho_so_id, trang_id, str(body.get('viec') or ''), rev=body.get('rev'))
        doc_lai_bia(kho, hs, bia_cu)
        return gon(hs)

    @app.post('/quan-tri/ho-so/{ho_so_id}/trang/{trang_id}/nan', dependencies=[Depends(may_nay)])
    async def qt_nan_trang(ho_so_id: str, trang_id: str, request: Request):
        """Chỉnh 4 góc từ trang Tiếp nhận (14/11/2026, bản 1.6): {'goc': [[x, y] × 4] 0–1 theo ảnh gốc | null (bỏ nắn), 'rev'}."""
        body = await request.json()
        kho = ch.kho(ch.dd())
        bia_cu = kho.doc(ho_so_id).get('bia_rev', 0)
        hs = await run_in_threadpool(kho.nan_trang, ho_so_id, trang_id, body.get('goc'), rev=body.get('rev'))
        await run_in_threadpool(doc_lai_bia, kho, hs, bia_cu)
        return gon(hs)

    @app.post('/quan-tri/ho-so/{ho_so_id}/doi-nhom', dependencies=[Depends(may_nay)])
    async def qt_doi_nhom(ho_so_id: str, request: Request):
        body = await request.json()
        kho = ch.kho(ch.dd())
        bia_cu = kho.doc(ho_so_id).get('bia_rev', 0)
        hs = await run_in_threadpool(kho.doi_nhom, ho_so_id, rev=body.get('rev'))
        doc_lai_bia(kho, hs, bia_cu)
        return gon(hs)

    # ---- chế độ tripod (12/11/2026): máy tính ra lệnh chụp, tạo hồ sơ mới không cần chạm điện thoại
    @app.get('/quan-tri/tripod', dependencies=[Depends(may_nay)])
    async def qt_tripod():
        return tp.tom_tat()

    @app.post('/quan-tri/ho-so', dependencies=[Depends(may_nay)])
    async def qt_tao_ho_so(request: Request):
        """Hồ sơ mới (Đang chụp) từ trang Tiếp nhận, gán cho điện thoại tripod — nó cũng thấy hồ sơ trong danh sách của mình."""
        dd = ch.dd()
        body = await request.json()
        t = config.ten_don_vi(str(body.get('thon', '')))
        if t not in config.doc_thon(dd['THON_PATH']):
            raise HTTPException(409, f'Thôn "{t}" không có trong danh sách thôn của địa bàn')
        if not tp.tb:
            raise HTTPException(409, TP.CAU_CHUA_CO)
        return gon(ch.kho(dd).tao_ho_so(t, tp.tb, dd['DIA_BAN']))

    @app.post('/quan-tri/tripod/chup', dependencies=[Depends(may_nay)])
    async def qt_tripod_chup(request: Request):
        """Ra lệnh chụp rồi chờ ảnh về (tối đa TP.CHO_ANH giây). Thân: {'kieu': 'ho_so', 'ho_so_id', 'loai': GCN | GT, 'thay': id trang
        cần chụp lại (tùy)} hoặc {'kieu': 'don', 'don_id', 'loai': truoc | sau}. → {'anh_goc': {rong, cao, kieu, kb}, 'trang' + 'rev' |
        'don'}. Chưa có điện thoại tripod / đang chụp ảnh trước → 409; điện thoại không trả lời → 504; điện thoại / ảnh lỗi → 502."""
        body = await request.json()
        loai = str(body.get('loai') or '')
        if body.get('kieu') == 'don':
            don_id = str(body.get('don_id') or '')
            ch.don.doc(don_id)
            if loai not in ('truoc', 'sau'):
                raise HTTPException(422, 'Chế độ tripod chỉ chụp mặt trước hoặc mặt sau của thẻ')
            kieu, dich, nhan = 'don', {'don_id': don_id, 'loai': loai}, f'CCCD {DON.TEN_LOAI[loai].lower()}'
        else:
            ho_so_id, thay = str(body.get('ho_so_id') or ''), body.get('thay') or None
            hs = ch.kho(ch.dd()).doc(ho_so_id)
            loai = loai.upper()
            if loai not in KT.LOAI:
                raise HTTPException(422, 'Loại trang phải là GCN hoặc GT')
            if hs.get('trang_thai') != KT.DANG_CHUP:
                raise HTTPException(409, 'Hồ sơ không ở trạng thái Đang chụp — bấm Mở lại để chụp rồi chụp tiếp')
            if thay:
                viec = f'chụp lại {loai} trang {KT.KhoTam.trang_cua(hs, thay)["stt"]}'
            else:
                viec = f'{loai} trang {sum(1 for t in hs.get("trang", []) if t["loai"] == loai) + 1}'
            kieu, dich, nhan = 'ho_so', {'ho_so_id': ho_so_id, 'loai': loai, 'thay': thay}, f'{hs.get("ma") or "Hồ sơ chưa có mã"} · {viec}'
        try:
            l = tp.ra_lenh(kieu, dich, nhan)
        except (TP.ChuaSanSang, TP.DangChup) as e:
            raise HTTPException(409, str(e))
        try:
            if not await TP.cho(lambda: l['xong'], TP.CHO_ANH):
                raise HTTPException(504, TP.CAU_KHONG_TRA_LOI)
        finally:
            tp.bo(l['id'])
        if l['loi']:
            raise HTTPException(502, l['loi'])
        return {**l['ket_qua'], 'thiet_bi': (tp.tb or {}).get('ten', '')}

    return app
