"""Sổ điện thoại đã ghép nối với máy chủ tiếp nhận: data/_he_thong/tiep_nhan/thiet_bi.json (theo máy, không theo địa bàn).

Phiên nhận hồ sơ (người dùng chốt tối 09/11/2026: một nút Mở / Đóng thay vì mỗi điện thoại một PIN): trang Tiếp nhận bấm Mở nhận hồ sơ →
máy chủ sinh MỘT PIN phiên config.MAY_CHU_PIN_SO (4) chữ số dùng chung cho mọi điện thoại tới khi bấm Đóng (ghi thiet_bi.json khóa "phien" — sống qua khởi động
lại máy chủ); Đóng = thu hồi mọi thiết bị, PIN hết tác dụng. PIN một lần (tao_pin, sống config.MAY_CHU_PIN_PHUT phút, chỉ trong bộ nhớ)
vẫn còn cho trường hợp ghép một máy riêng. Điện thoại gửi PIN + tên thiết bị → nhận cookie gtdd_tb = "<id>.<token>"; sổ chỉ giữ
sha256(token). Cookie sống config.MAY_CHU_COOKIE_GIO giờ kể từ lần dùng cuối. Sai PIN quá 12 lần / 10 phút theo IP → chặn tạm (429).
Sai tổng cộng SAI_TONG_KHOA_GHEP lần (mọi IP cộng lại, kể từ lần mở phiên) → máy chủ NGỪNG nhận ghép máy mới: phiên chuyển sang đóng
(khoa_vi_sai_pin), PIN phiên và mọi PIN một lần hết tác dụng, tới khi người trên máy bấm Mở nhận hồ sơ lại (PIN mới). Điện thoại đã ghép
KHÔNG bị thu hồi, vẫn gửi hồ sơ. (11/11/2026: PIN 4 số chỉ 10 000 khả năng; chặn theo IP không đủ khi người trong mạng đổi được nhiều IP,
còn tự đổi PIN rồi nhận đoán tiếp — bản PR #160 — gần như không giảm số lần đoán cần; khóa hẳn thì mỗi lần mở lại chỉ cho tối đa
30 lần đoán ≈ 0,3 %.)"""

import hashlib
import json
import os
import secrets
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import config

SO_LAN_SAI_TOI_DA = 12
PHUT_KHOA = 10
SAI_TONG_KHOA_GHEP = 30     # sai PIN tổng cộng (mọi IP) → ngừng nhận ghép máy mới tới khi bấm Mở nhận hồ sơ lại


def _gio(luc=None):
    return (luc or datetime.now()).replace(microsecond=0).isoformat()


def _bam(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()



def _pin_moi():
    """PIN ngẫu nhiên config.MAY_CHU_PIN_SO chữ số (giữ số 0 đầu). 4 số = 10 000 khả năng — đủ cho mạng nội bộ nhờ chặn 12 lần sai /
    10 phút theo IP; phiên mở từ trước (PIN 6 số) vẫn dùng PIN cũ tới khi Đóng."""
    n = int(config.MAY_CHU_PIN_SO)
    return f'{secrets.randbelow(10 ** n):0{n}d}'

class SoThietBi:
    def __init__(self, duong_dan):
        self.f = Path(duong_dan)
        self._khoa = threading.RLock()
        self._pin = {}            # pin → hết hạn (datetime)
        self._sai = {}            # ip → [thời điểm sai]
        self._sai_tong = 0        # số lần sai PIN mọi IP kể từ lần mở phiên
        self._so = None

    # ---------------------------------------------------------------- file
    def _doc(self):
        if self._so is None:
            try:
                self._so = json.loads(self.f.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                self._so = {'thiet_bi': {}}
            self._so.setdefault('thiet_bi', {})
            self._so.setdefault('phien', {'mo': False})
        return self._so

    def _ghi(self):
        self.f.parent.mkdir(parents=True, exist_ok=True)
        tam = self.f.with_name(f'.{self.f.name}.{os.getpid()}.tmp')
        tam.write_text(json.dumps(self._so, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tam, self.f)

    # ---------------------------------------------------------------- PIN
    def tao_pin(self, luc=None):
        """→ (pin config.MAY_CHU_PIN_SO chữ số, hết hạn ISO). PIN cũ chưa dùng vẫn sống tới hạn của nó."""
        luc = luc or datetime.now()
        with self._khoa:
            self._don_pin(luc)
            while True:
                pin = _pin_moi()
                if pin not in self._pin:
                    break
            het = luc + timedelta(minutes=config.MAY_CHU_PIN_PHUT)
            self._pin[pin] = het
            return pin, _gio(het)

    def _don_pin(self, luc):
        self._pin = {p: h for p, h in self._pin.items() if h > luc}

    def bi_khoa(self, ip, luc=None):
        luc = luc or datetime.now()
        moc = luc - timedelta(minutes=PHUT_KHOA)
        ds = [t for t in self._sai.get(ip, []) if t > moc]
        if ds:
            self._sai[ip] = ds
        else:
            self._sai.pop(ip, None)                   # IP không còn lần sai trong 10 phút: bỏ, dict không lớn dần theo DHCP (11/11/2026)
        return len(ds) >= SO_LAN_SAI_TOI_DA

    def _ghi_sai_tong(self, so, luc):
        """Một lần sai PIN (trong self._khoa): đủ SAI_TONG_KHOA_GHEP lần mọi IP cộng lại → ngừng nhận ghép: phiên đóng (khoa_vi_sai_pin,
        không thu hồi thiết bị đã ghép), bỏ mọi PIN một lần, đếm lại từ 0. Mở lại bằng mo_phien (PIN mới)."""
        self._sai_tong += 1
        if self._sai_tong < SAI_TONG_KHOA_GHEP:
            return
        self._sai_tong = 0
        self._pin = {}
        if so['phien'].get('mo') or not so['phien'].get('khoa_vi_sai_pin'):
            so['phien'] = {'mo': False, 'khoa_vi_sai_pin': True, 'khoa_luc': _gio(luc)}
            self._ghi()

    # ---------------------------------------------------------------- phiên nhận hồ sơ (PIN dùng chung)
    def phien(self, luc=None):
        """{'mo', 'pin' (khi mở), 'mo_luc' | 'dong_luc', 'so_thiet_bi' (còn hạn)}."""
        with self._khoa:
            p = dict(self._doc()['phien'])
        p['so_thiet_bi'] = sum(1 for t in self.danh_sach(luc) if t['con_han'])
        return p

    def mo_phien(self, luc=None):
        """Mở phiên nhận: PIN dùng chung mới (phiên đang mở thì giữ PIN cũ) → dict phien()."""
        luc = luc or datetime.now()
        with self._khoa:
            so = self._doc()
            if not so['phien'].get('mo'):
                so['phien'] = {'mo': True, 'pin': _pin_moi(), 'mo_luc': _gio(luc)}
                self._sai_tong = 0
                self._ghi()
        return self.phien(luc)

    def dong_phien(self, luc=None):
        """Đóng phiên: thu hồi mọi thiết bị còn hiệu lực, PIN phiên hết tác dụng → số thiết bị đã thu hồi."""
        luc = luc or datetime.now()
        with self._khoa:
            so = self._doc()
            n = 0
            for tb in so['thiet_bi'].values():
                if not tb.get('thu_hoi'):
                    tb['thu_hoi'] = True
                    n += 1
            so['phien'] = {'mo': False, 'dong_luc': _gio(luc)}
            self._pin = {}
            self._sai_tong = 0
            self._ghi()
            return n

    def ghep_noi(self, pin, ten, ip, luc=None):
        """PIN đúng → (thiết bị {'id','ten'}, token thô để đặt cookie); PIN một lần bị tiêu, PIN phiên (đang mở) dùng lại được;
        sai → None (ghi một lần sai cho ip)."""
        luc = luc or datetime.now()
        pin = str(pin).strip()
        with self._khoa:
            self._don_pin(luc)
            so = self._doc()
            phien = so['phien']
            if pin in self._pin:
                del self._pin[pin]
            elif not (phien.get('mo') and pin and secrets.compare_digest(str(phien.get('pin', '')), pin)):
                self._sai.setdefault(ip, []).append(luc)
                self._ghi_sai_tong(so, luc)
                return None
            tb_id = secrets.token_hex(4)
            while tb_id in so['thiet_bi']:
                tb_id = secrets.token_hex(4)
            token = secrets.token_urlsafe(32)
            ten = ' '.join(str(ten or '').split())[:60] or f'Điện thoại {tb_id[:4]}'
            so['thiet_bi'][tb_id] = {'ten': ten, 'bam_token': _bam(token), 'tao_luc': _gio(luc), 'lan_cuoi': _gio(luc), 'ip': ip,
                                     'thu_hoi': False}
            self._ghi()
            return {'id': tb_id, 'ten': ten}, token

    @staticmethod
    def cookie(tb_id, token):
        return f'{tb_id}.{token}'

    def xac_thuc(self, cookie, luc=None):
        """cookie "<id>.<token>" còn hạn → {'id','ten'} (và gia hạn lan_cuoi); ngược lại None."""
        if not cookie or '.' not in cookie:
            return None
        tb_id, token = cookie.split('.', 1)
        luc = luc or datetime.now()
        with self._khoa:
            tb = self._doc()['thiet_bi'].get(tb_id)
            if not tb or tb.get('thu_hoi') or not secrets.compare_digest(tb['bam_token'], _bam(token)):
                return None
            try:
                cuoi = datetime.fromisoformat(tb['lan_cuoi'])
            except (TypeError, ValueError):
                return None
            if luc - cuoi > timedelta(hours=config.MAY_CHU_COOKIE_GIO):
                return None
            if luc - cuoi > timedelta(minutes=1):       # gia hạn, không ghi file mỗi yêu cầu
                tb['lan_cuoi'] = _gio(luc)
                self._ghi()
            return {'id': tb_id, 'ten': tb['ten']}

    def thu_hoi(self, tb_id):
        with self._khoa:
            tb = self._doc()['thiet_bi'].get(tb_id)
            if not tb:
                return False
            tb['thu_hoi'] = True
            self._ghi()
            return True

    def danh_sach(self, luc=None):
        """[{'id','ten','tao_luc','lan_cuoi','ip','con_han','thu_hoi'}] mới dùng trước."""
        luc = luc or datetime.now()
        out = []
        with self._khoa:
            for tb_id, tb in self._doc()['thiet_bi'].items():
                try:
                    con = (luc - datetime.fromisoformat(tb['lan_cuoi'])) <= timedelta(hours=config.MAY_CHU_COOKIE_GIO)
                except (TypeError, ValueError):
                    con = False
                out.append({'id': tb_id, 'ten': tb.get('ten', ''), 'tao_luc': tb.get('tao_luc', ''), 'lan_cuoi': tb.get('lan_cuoi', ''),
                            'ip': tb.get('ip', ''), 'con_han': con and not tb.get('thu_hoi'), 'thu_hoi': bool(tb.get('thu_hoi'))})
        return sorted(out, key=lambda x: x['lan_cuoi'], reverse=True)

    def so_pin_con_hieu_luc(self, luc=None):
        with self._khoa:
            self._don_pin(luc or datetime.now())
            return len(self._pin)


def ngu_mot_chut():
    """Chậm lại khi PIN sai (chống dò): 0,3 s."""
    time.sleep(0.3)
