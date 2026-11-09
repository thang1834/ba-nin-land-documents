"""Sổ điện thoại đã ghép nối với máy chủ tiếp nhận: data/_he_thong/tiep_nhan/thiet_bi.json (theo máy, không theo địa bàn).

Ghép nối: trang Tiếp nhận (Streamlit, cùng máy) xin một PIN 6 chữ số sống config.MAY_CHU_PIN_PHUT phút, dùng một lần (PIN chỉ nằm trong
bộ nhớ của tiến trình máy chủ); điện thoại gửi PIN + tên thiết bị → nhận cookie gtdd_tb = "<id>.<token>"; sổ chỉ giữ sha256(token).
Cookie sống config.MAY_CHU_COOKIE_GIO giờ kể từ lần dùng cuối. Sai PIN quá 12 lần / 10 phút theo IP → chặn tạm (429)."""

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


def _gio(luc=None):
    return (luc or datetime.now()).replace(microsecond=0).isoformat()


def _bam(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


class SoThietBi:
    def __init__(self, duong_dan):
        self.f = Path(duong_dan)
        self._khoa = threading.RLock()
        self._pin = {}            # pin → hết hạn (datetime)
        self._sai = {}            # ip → [thời điểm sai]
        self._so = None

    # ---------------------------------------------------------------- file
    def _doc(self):
        if self._so is None:
            try:
                self._so = json.loads(self.f.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                self._so = {'thiet_bi': {}}
            self._so.setdefault('thiet_bi', {})
        return self._so

    def _ghi(self):
        self.f.parent.mkdir(parents=True, exist_ok=True)
        tam = self.f.with_name(f'.{self.f.name}.{os.getpid()}.tmp')
        tam.write_text(json.dumps(self._so, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tam, self.f)

    # ---------------------------------------------------------------- PIN
    def tao_pin(self, luc=None):
        """→ (pin 6 chữ số, hết hạn ISO). PIN cũ chưa dùng vẫn sống tới hạn của nó."""
        luc = luc or datetime.now()
        with self._khoa:
            self._don_pin(luc)
            while True:
                pin = f'{secrets.randbelow(10 ** 6):06d}'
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
        self._sai[ip] = ds
        return len(ds) >= SO_LAN_SAI_TOI_DA

    def ghep_noi(self, pin, ten, ip, luc=None):
        """PIN đúng → (thiết bị {'id','ten'}, token thô để đặt cookie) và PIN bị tiêu; sai → None (ghi một lần sai cho ip)."""
        luc = luc or datetime.now()
        with self._khoa:
            self._don_pin(luc)
            if str(pin).strip() not in self._pin:
                self._sai.setdefault(ip, []).append(luc)
                return None
            del self._pin[str(pin).strip()]
            so = self._doc()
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
