"""Chứng chỉ HTTPS tự ký của máy chủ tiếp nhận (scripts/may_chu/tls.py, 12/11/2026 — chế độ tripod cần HTTPS để mở camera trong trang).
Chỉ thư mục tạm; bắt tay TLS thật trên 127.0.0.1 để chắc chứng chỉ máy chủ được CA nội bộ xác nhận."""

import os
import socket
import ssl
import stat
import threading
from datetime import datetime, timedelta, timezone

import pytest

from may_chu import tls

pytest.importorskip('cryptography')
from cryptography import x509  # noqa: E402


def _san(f):
    cc = x509.load_pem_x509_certificate(f.read_bytes())
    san = cc.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return cc, {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}, san.get_values_for_type(x509.DNSName)


def test_sinh_mot_lan_cap_lai_khi_them_ip_hoac_sap_het_han(tmp_path):
    d = tmp_path / 'tls'
    k = tls.dam_bao(d, {'192.168.1.9'})
    assert k['moi'] and k['ca_moi'] and sorted(f.name for f in d.iterdir()) == ['ca.pem', 'ca_khoa.pem', 'may_chu.pem', 'may_chu_khoa.pem']
    cc, ips, ten = _san(k['chung_chi'])
    assert ips == {'127.0.0.1', '192.168.1.9'} and ten == ['localhost']            # 127.0.0.1 luôn có: cầu nối của giao diện gọi qua đó
    ca = x509.load_pem_x509_certificate(k['ca'].read_bytes())
    assert cc.issuer == ca.subject and ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    rb = ca.extensions.get_extension_for_class(x509.NameConstraints)               # CA chỉ ký được cho localhost + dải IP nội bộ
    assert rb.critical and rb.value.excluded_subtrees is None
    assert {str(x.value) for x in rb.value.permitted_subtrees} == {'localhost', *(str(m) for m in tls.MANG_NOI_BO)}
    if os.name != 'nt':                                                             # khóa riêng chỉ chủ sở hữu đọc được
        assert all(stat.S_IMODE((d / f).stat().st_mode) == 0o600 for f in ('ca_khoa.pem', 'may_chu_khoa.pem'))
        assert stat.S_IMODE(d.stat().st_mode) == 0o700
    assert not cc.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    assert (cc.not_valid_after_utc - cc.not_valid_before_utc).days <= 398          # trong ngưỡng các trình duyệt nhận
    so, ca_cu = cc.serial_number, k['ca'].read_bytes()

    k = tls.dam_bao(d, {'192.168.1.9'})                                             # còn dùng được: không đụng gì
    assert not k['moi'] and not k['ca_moi'] and _san(k['chung_chi'])[0].serial_number == so

    k = tls.dam_bao(d, {'192.168.1.9', '10.0.0.5'})                                 # máy sang mạng khác: cấp lại chứng chỉ máy chủ, GIỮ CA
    assert k['moi'] and not k['ca_moi'] and k['ca'].read_bytes() == ca_cu
    assert _san(k['chung_chi'])[1] == {'127.0.0.1', '192.168.1.9', '10.0.0.5'}
    so = _san(k['chung_chi'])[0].serial_number

    k = tls.dam_bao(d, {'192.168.1.9', '10.0.0.5', '8.8.8.8', 'khong-phai-ip'})     # IP công cộng / chuỗi lạ: không vào chứng chỉ, không cấp lại
    assert not k['moi'] and '8.8.8.8' not in _san(k['chung_chi'])[1]
    assert tls.noi_bo('172.20.10.2') and tls.noi_bo(' 169.254.3.4 ') and not tls.noi_bo('172.32.0.1') and not tls.noi_bo('100.64.0.1')

    sau = datetime.now(timezone.utc) + timedelta(days=tls.NGAY - 10)                # còn 10 ngày: cấp lại, CA vẫn giữ
    k = tls.dam_bao(d, {'192.168.1.9', '10.0.0.5'}, nay=sau)
    assert k['moi'] and not k['ca_moi'] and _san(k['chung_chi'])[0].serial_number != so


def test_ca_hong_hoac_mat_khoa_thi_sinh_lai_ca(tmp_path):
    d = tmp_path / 'tls'
    k = tls.dam_bao(d, {'10.0.0.5'})
    ca_cu = k['ca'].read_bytes()
    (d / 'ca_khoa.pem').unlink()                                                    # mất khóa CA: không ký tiếp được → CA mới
    k = tls.dam_bao(d, {'10.0.0.5'})
    assert k['ca_moi'] and k['moi'] and k['ca'].read_bytes() != ca_cu
    (d / 'may_chu.pem').write_text('không phải chứng chỉ', encoding='utf-8')
    k = tls.dam_bao(d, {'10.0.0.5'})
    assert k['moi'] and not k['ca_moi']
    # CA sinh bởi bản chưa có ràng buộc tên (hay ai đó chép CA khác vào): bị thay bằng CA có ràng buộc
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    khoa = ec.generate_private_key(ec.SECP256R1())
    ten = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'CA không ràng buộc')])
    nay = datetime.now(timezone.utc)
    tho = (x509.CertificateBuilder().subject_name(ten).issuer_name(ten).public_key(khoa.public_key()).serial_number(x509.random_serial_number())
           .not_valid_before(nay - timedelta(days=1)).not_valid_after(nay + timedelta(days=3650))
           .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True).sign(khoa, hashes.SHA256()))
    (d / 'ca.pem').write_bytes(tho.public_bytes(serialization.Encoding.PEM))
    (d / 'ca_khoa.pem').write_bytes(khoa.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    k = tls.dam_bao(d, {'10.0.0.5'})
    assert k['ca_moi'] and x509.load_pem_x509_certificate(k['ca'].read_bytes()).subject != ten


def test_bat_tay_tls_that_duoc_ca_noi_bo_xac_nhan(tmp_path):
    """Máy chủ TLS dùng chứng chỉ vừa sinh; máy khách chỉ tin ca.pem nối tới 127.0.0.1 → bắt tay xong, kiểm cả tên máy (IP trong SAN).
    Máy khách tin CA của thư mục KHÁC → từ chối (cầu nối của giao diện dựa vào đó để nhận ra máy chủ của thư mục dữ liệu khác)."""
    k = tls.dam_bao(tmp_path / 'a', {'127.0.0.1'})
    khac = tls.dam_bao(tmp_path / 'b', {'127.0.0.1'})
    may = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    may.load_cert_chain(str(k['chung_chi']), str(k['khoa']))
    nghe = socket.socket()
    nghe.bind(('127.0.0.1', 0))
    nghe.listen(4)
    cong = nghe.getsockname()[1]

    def phuc_vu():
        for _ in range(2):
            c, _dia_chi = nghe.accept()
            try:
                with may.wrap_socket(c, server_side=True) as s:
                    s.sendall(b'ok')
            except (ssl.SSLError, OSError):
                pass
    threading.Thread(target=phuc_vu, daemon=True).start()

    def noi(ca):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cafile=str(ca))
        with socket.create_connection(('127.0.0.1', cong), timeout=5) as c, ctx.wrap_socket(c, server_hostname='127.0.0.1') as s:
            return s.recv(2)
    try:
        assert noi(k['ca']) == b'ok'
        with pytest.raises(ssl.SSLCertVerificationError):
            noi(khac['ca'])
    finally:
        nghe.close()


def test_chung_chi_dang_chay_nap_lai_khi_may_doi_ip(tmp_path, monkeypatch):
    """ChungChi.phu(ip): IP chưa có trong chứng chỉ → cấp lại và nạp vào chính SSLContext đang nghe; IP đã có → không làm gì."""
    monkeypatch.setattr(tls.mang, 'ip_lan', lambda mac_dinh='127.0.0.1': '192.168.0.105')
    monkeypatch.setattr(tls.socket, 'gethostbyname_ex', lambda ten: (ten, [], ['192.168.0.105']))
    nap = []
    cc = tls.ChungChi(tmp_path / 'tls')
    cc.ngu_canh = type('NguCanh', (), {'load_cert_chain': lambda self, c, k: nap.append((c, k))})()
    assert cc.van_tay() == ''                                                       # chưa có CA: không có vân tay để đưa vào mã QR
    assert cc.dam_bao()['moi'] and len(nap) == 1 and cc.ips == {'127.0.0.1', '192.168.0.105'}
    from cryptography.hazmat.primitives import hashes
    vt = cc.van_tay()                                                               # SHA-256 của CA (DER), hex thường — như app Bá Nin Quét tính
    assert vt == x509.load_pem_x509_certificate(cc.ca_pem()).fingerprint(hashes.SHA256()).hex() and len(vt) == 64
    cc.phu('192.168.0.105')
    cc.phu('')
    assert len(nap) == 1
    cc.phu('192.168.100.103')                                                       # sang mạng Wi-Fi khác
    assert len(nap) == 2 and '192.168.100.103' in _san(tmp_path / 'tls' / 'may_chu.pem')[1]
    assert cc.van_tay() == vt                                                       # cấp lại chứng chỉ máy chủ: CA giữ nguyên, vân tay không đổi
    assert cc.ca_pem().startswith(b'-----BEGIN CERTIFICATE-----')
    assert tls.co_the() and '127.0.0.1' in tls.ip_may(['khong-phai-ip', ' 10.1.1.1 ']) and '10.1.1.1' in tls.ip_may([' 10.1.1.1 '])
