"""Chứng chỉ HTTPS tự ký của máy chủ tiếp nhận (12/11/2026 — chế độ tripod: trình duyệt điện thoại chỉ cho mở camera ngay trong trang
(getUserMedia) khi trang đi qua HTTPS; địa chỉ LAN qua HTTP thì không).

Thư mục data/_he_thong/tiep_nhan/tls/ (theo máy, không vào git, khóa riêng không rời máy):
  ca.pem, ca_khoa.pem            CA nội bộ của máy này (10 năm) — sinh một lần. Điện thoại cài ca.pem (tải ở /ca.crt) thì không còn cảnh
                                 báo chứng chỉ, kể cả khi máy đổi mạng Wi-Fi. CA mang ràng buộc tên (NameConstraints, critical): chỉ ký
                                 được cho localhost và các dải IP nội bộ (MANG_NOI_BO) — lỡ lộ ca_khoa.pem cũng không ký giả được tên
                                 miền nào khác cho điện thoại đã cài CA.
  may_chu.pem, may_chu_khoa.pem  chứng chỉ máy chủ do CA đó ký (397 ngày), SAN = localhost + mọi IP nội bộ của máy lúc cấp. Cấp lại khi
                                 thiếu IP đang dùng, còn dưới 30 ngày, hay không khớp CA.
Hai file khóa riêng ghi với quyền chỉ chủ sở hữu đọc (0600), thư mục 0700 (hệ POSIX; Windows theo quyền của thư mục data/).

Không có thư viện cryptography → co_the() False: máy chủ chạy HTTP như trước, chế độ tripod không dùng được (trang điện thoại báo).
"""

import hashlib
import ipaddress
import os
import socket
import ssl
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from may_chu import mang

THU_MUC = 'tls'
TEP = {'ca': 'ca.pem', 'ca_khoa': 'ca_khoa.pem', 'chung_chi': 'may_chu.pem', 'khoa': 'may_chu_khoa.pem'}
CA_NGAY = 3650
NGAY = 397                      # iOS chỉ nhận chứng chỉ máy chủ ≤ 825 ngày (CA người dùng tự cài); 397 là ngưỡng chặt nhất của các trình duyệt
CAP_LAI_TRUOC_NGAY = 30
TEN_CA = 'GTDD - CA nội bộ máy chủ tiếp nhận'
# Dải địa chỉ CA được phép ký: vòng lặp nội bộ, mạng riêng (RFC 1918), địa chỉ tự gán. IP khác (máy cắm thẳng IP công cộng) không vào
# chứng chỉ — điện thoại vào bằng IP đó vẫn bấm qua cảnh báo được, nhưng CA không xác nhận.
MANG_NOI_BO = tuple(ipaddress.ip_network(m) for m in ('127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16'))


def noi_bo(ip):
    try:
        dia_chi = ipaddress.ip_address(str(ip).strip())
    except ValueError:
        return False
    return any(dia_chi in m for m in MANG_NOI_BO)


def co_the():
    try:
        import cryptography  # noqa: F401
        return True
    except ImportError:
        return False


def ip_may(them=()):
    """Mọi IPv4 của máy này (127.0.0.1, IP ra mạng LAN, các card khác) + `them` — vào SAN của chứng chỉ máy chủ."""
    ips = {'127.0.0.1', mang.ip_lan()}
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    ra = set()
    for ip in [*ips, *them]:
        try:
            ra.add(str(ipaddress.ip_address(str(ip).strip())))
        except ValueError:
            pass
    return ra


def _tep(goc):
    goc = Path(goc)
    return {k: goc / v for k, v in TEP.items()}


def _ghi(f, du_lieu, rieng=False):
    """Ghi tạm rồi đổi tên. rieng=True (khóa riêng): file tạo ra chỉ chủ sở hữu đọc / ghi được."""
    tam = f.with_name(f'.{f.name}.tam')
    try:
        tam.unlink()
    except OSError:
        pass
    fd = os.open(tam, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if rieng else 0o644)
    with os.fdopen(fd, 'wb') as o:
        o.write(du_lieu)
    tam.replace(f)


def _nay():
    return datetime.now(timezone.utc)


def _tao_ca(t, nay):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    khoa = ec.generate_private_key(ec.SECP256R1())
    ten = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f'{TEN_CA} ({socket.gethostname()})')])
    cc = (x509.CertificateBuilder().subject_name(ten).issuer_name(ten).public_key(khoa.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(nay - timedelta(days=1)).not_valid_after(nay + timedelta(days=CA_NGAY))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
                                       key_encipherment=False, data_encipherment=False, key_agreement=False, encipher_only=False,
                                       decipher_only=False), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(khoa.public_key()), critical=False)
          .add_extension(x509.NameConstraints(permitted_subtrees=[x509.DNSName('localhost')] + [x509.IPAddress(m) for m in MANG_NOI_BO],
                                              excluded_subtrees=None), critical=True)
          .sign(khoa, hashes.SHA256()))
    _ghi(t['ca_khoa'], khoa.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()), rieng=True)
    _ghi(t['ca'], cc.public_bytes(serialization.Encoding.PEM))
    return cc, khoa


def _doc_ca(t, nay):
    """(chứng chỉ CA, khóa) đang dùng được, hoặc None khi thiếu / hỏng / sắp hết hạn."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    try:
        cc = x509.load_pem_x509_certificate(t['ca'].read_bytes())
        khoa = serialization.load_pem_private_key(t['ca_khoa'].read_bytes(), None)
    except (OSError, ValueError, TypeError):
        return None
    if cc.not_valid_after_utc - nay < timedelta(days=NGAY + CAP_LAI_TRUOC_NGAY) or cc.public_key().public_numbers() != khoa.public_key().public_numbers():
        return None
    try:
        cc.extensions.get_extension_for_class(x509.NameConstraints)
    except x509.ExtensionNotFound:              # CA không có ràng buộc tên: sinh lại
        return None
    return cc, khoa


def _con_dung(t, ca, ips, nay):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    try:
        cc = x509.load_pem_x509_certificate(t['chung_chi'].read_bytes())
        khoa = serialization.load_pem_private_key(t['khoa'].read_bytes(), None)
        san = cc.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except (OSError, ValueError, TypeError, x509.ExtensionNotFound):
        return False
    co = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
    return (cc.issuer == ca.subject and cc.not_valid_after_utc - nay > timedelta(days=CAP_LAI_TRUOC_NGAY) and ips <= co
            and cc.public_key().public_numbers() == khoa.public_key().public_numbers())


def _tao_may_chu(t, ca, ca_khoa, ips, nay):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    khoa = ec.generate_private_key(ec.SECP256R1())
    san = [x509.DNSName('localhost')] + [x509.IPAddress(ipaddress.ip_address(ip)) for ip in sorted(ips)]
    cc = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'GTDD - máy chủ tiếp nhận')]))
          .issuer_name(ca.subject).public_key(khoa.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(nay - timedelta(days=1)).not_valid_after(nay + timedelta(days=NGAY))
          .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
          .add_extension(x509.SubjectAlternativeName(san), critical=False)
          .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=False, crl_sign=False, content_commitment=False,
                                       key_encipherment=False, data_encipherment=False, key_agreement=False, encipher_only=False,
                                       decipher_only=False), critical=True)
          .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key()), critical=False)
          .sign(ca_khoa, hashes.SHA256()))
    _ghi(t['khoa'], khoa.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()), rieng=True)
    _ghi(t['chung_chi'], cc.public_bytes(serialization.Encoding.PEM))


def dam_bao(goc, ips=None, nay=None):
    """Có sẵn CA + chứng chỉ máy chủ phủ mọi IP NỘI BỘ trong `ips` (mặc định ip_may(); IP ngoài MANG_NOI_BO bỏ qua — CA không được
    ký cho nó) → {'ca', 'chung_chi', 'khoa': Path, 'moi': bool vừa cấp lại chứng chỉ máy chủ, 'ca_moi': bool vừa sinh CA (điện thoại
    đã cài CA cũ phải cài lại)}. Cần thư viện cryptography."""
    goc = Path(goc)
    goc.mkdir(parents=True, exist_ok=True, mode=0o700)
    t = _tep(goc)
    nay = nay or _nay()
    ips = {str(ipaddress.ip_address(str(ip).strip())) for ip in (ips if ips is not None else ip_may()) if noi_bo(ip)} | {'127.0.0.1'}
    ca = _doc_ca(t, nay)
    ca_moi = ca is None
    if ca_moi:
        ca = _tao_ca(t, nay)
    moi = ca_moi or not _con_dung(t, ca[0], ips, nay)
    if moi:
        _tao_may_chu(t, ca[0], ca[1], ips, nay)
    return {'ca': t['ca'], 'chung_chi': t['chung_chi'], 'khoa': t['khoa'], 'moi': moi, 'ca_moi': ca_moi}


class ChungChi:
    """Chứng chỉ của một tiến trình máy chủ đang chạy: máy đổi mạng Wi-Fi (IP mới chưa có trong SAN) thì cấp lại và nạp vào chính
    SSLContext đang nghe (`ngu_canh` — kết nối mới dùng chứng chỉ mới, không phải khởi động lại)."""

    def __init__(self, goc):
        self.goc = Path(goc)
        self.ngu_canh = None
        self.ips = set()
        self._khoa = threading.Lock()

    def dam_bao(self, them=()):
        with self._khoa:
            ips = ip_may(them)
            kq = dam_bao(self.goc, ips)
            if kq['moi'] and self.ngu_canh is not None:
                self.ngu_canh.load_cert_chain(str(kq['chung_chi']), str(kq['khoa']))
            self.ips = ips
            return kq

    def phu(self, ip):
        """Gọi mỗi lần dựng liên kết / mã QR: IP chưa có trong chứng chỉ → cấp lại. Lỗi cấp lại không làm hỏng yêu cầu đang phục vụ."""
        if ip and ip not in self.ips:
            try:
                self.dam_bao([ip])
            except (OSError, ValueError):
                pass

    def ca_pem(self):
        return _tep(self.goc)['ca'].read_bytes()

    def van_tay(self):
        """Vân tay SHA-256 của CA (bản DER; 64 chữ số hex thường) — đi kèm liên kết / mã QR ghép nối (`fp=`): app Bá Nin Quét tải CA
        ở /ca.crt qua kết nối chưa kiểm được, so vân tay này rồi mới gửi PIN. Không đọc được ca.pem → ''."""
        try:
            return hashlib.sha256(ssl.PEM_cert_to_DER_cert(self.ca_pem().decode('ascii'))).hexdigest()
        except (OSError, ValueError):
            return ''
