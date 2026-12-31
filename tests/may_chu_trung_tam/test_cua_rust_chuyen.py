"""POST /api/v1/dia-ban/{id}/tiep-nhan/chuyen qua cửa Rust
(rust/crates/may_chu/src/tuyen_ghi/tiep_nhan_chuyen.rs + tep/ghep_pdf.rs) đúng như bản Python
(trung_tam/tiep_nhan.py::chuyen + dung_pdf + jpeg_trang + scripts/ocr/ingest.py::_ghep_pdf).

Mỗi ca gieo lại CSDL + kho tệp (_gieo_nhap + _gieo_chuyen dưới đây: hồ sơ chờ chuyển của một ngày, trang ảnh JPEG
thật trong kho, việc OCR đang mở khi cần), gọi một lần thẳng Python rồi một lần qua cửa (`rust ghi *`).

Parity PDF so theo CẤU TRÚC (quyết định đã chốt, như nhóm A / goi): số trang, khổ trang, kích thước ảnh từng trang,
nội dung ảnh xấp xỉ (trung bình lệch điểm ảnh sau khi thu nhỏ về 32×24, ngưỡng 8) — KHÔNG đòi trùng sha256 byte
(PDF Rust nhúng nguyên byte JPEG gốc, PDF Python giải mã rồi tái mã hóa JPEG quality 90; ảnh làm rõ thẻ GT thì
Python mã hóa bằng OpenCV còn Rust bằng zune-jpeg — cùng quality 92 nhưng khác byte). Dữ liệu làm hai bản lệch
nhau được, bài học #989: mã / thôn / trạng thái / kích thước trang khác nhau giữa các hồ sơ; trang xoay 90°, trang
nắn góc, trang GT là thẻ (làm rõ + ghi cache) đều có mặt. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy
ở chế độ HTTP thật (fixture may_nhap)."""

import hashlib
import io
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select

from trung_tam import mo_hinh as M

from . import so_cua
from .test_cua_rust_ghi import _chuan, _so_tra_loi, sessionmaker_  # noqa: F401 — _so_tra_loi dùng ở các ca lỗi
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — may_nhap: fixture
from .test_cua_rust_chia_gop_a3a4 import _la_rust

NGAY = datetime.now(timezone(timedelta(hours=7))).date()
GOC_NAN = [[0.05, 0.05], [0.95, 0.05], [0.95, 0.95], [0.05, 0.95]]
TUYEN = {('POST', '/api/v1/dia-ban/{id}/tiep-nhan/chuyen')}      # test_cua_rust_ghi.py: tuyến này phủ ở file này — các ca dưới đây
                                                                 # gọi qua cửa và khẳng định x-banin-cua == 'rust' (_la_rust)


def _jpeg(rong, cao, mau, net=None):
    """JPEG thật, một màu + đường chéo + hình chữ nhật để hai trang khác nhau nhìn là biết."""
    im = Image.new('RGB', (rong, cao), mau)
    px = im.load()
    for i in range(min(rong, cao)):
        px[i, i] = net or (255 - mau[0], 255 - mau[1], 255 - mau[2])
    for x in range(rong // 4, rong // 2):
        for y in range(cao // 4, cao // 2):
            px[x, y] = net or (0, 0, 0)
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=92)
    return buf.getvalue()


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _gieo_chuyen(m, cac_ho_so=(), viec_mo=()):
    """_gieo_nhap + hồ sơ chờ chuyển của NGAY. Mỗi hồ sơ: (thon, ma, trang_thai, nguoi, can_kiem,
    [(loai, rong, cao, xoay, goc, tuoi_trang_phut, co_tep)], ...). `co_tep=False` = có dòng Tep nhưng
    không có tệp trong kho (thiếu ảnh trang). Phần tử thứ 7 (không bắt buộc): ngày của hồ sơ, mặc định
    NGAY — để gieo hồ sơ đã chuyển ngày khác mà `_da_co_ma` vẫn thấy (trùng mã qua `da_co`), còn
    `batch_check` chỉ xét trùng mã trong cùng ngày. `viec_mo`: [(khoa_trung, trang_thai, tham_so)]."""
    c = _gieo_nhap(m)
    luc = datetime.now(timezone.utc)
    with sessionmaker_(m) as p:
        db0, admin, nv = c['db0'], c['id_admin'], c['id_nv']
        nguoi = {'nv': nv, 'admin': admin, None: None}
        c['ho_so'] = {}
        for i, hs in enumerate(cac_ho_so):
            thon, ma, tt, nd, ck, trang = hs[:6]
            ngay_hs = hs[6] if len(hs) > 6 else NGAY
            h = M.IntakeDossier(dia_ban_id=db0, ngay=ngay_hs, thon=thon, ma=ma,
                         khoa_ma=ma.lower() if ma else None, trang_thai=tt,
                         nguoi_dung_id=nguoi[nd], can_kiem=ck,
                         tao_luc=luc - timedelta(hours=1, minutes=i))
            p.add(h)
            p.flush()
            c['ho_so'][ma or f'khong-ma-{i}'] = h.id
            for j, (loai, rong, cao, xoay, goc, tuoi, co_tep) in enumerate(trang):
                jpeg = _jpeg(rong, cao, ((i * 70 + j * 40) % 200 + 20, (i * 30 + 90) % 200 + 20, 120))
                t = M.FileRecord(sha256=_sha(jpeg), co=len(jpeg))
                p.add(t)
                p.flush()
                if co_tep:
                    f = m.kho / t.sha256[:2] / t.sha256[2:4] / t.sha256
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_bytes(jpeg)
                p.add(M.IntakePage(ho_so_id=h.id, loai=loai, stt=j + 1, tep_id=t.id, rong=rong, cao=cao,
                                xoay=xoay, goc=goc, tao_luc=luc - timedelta(minutes=tuoi)))
        for khoa, tt, ts in viec_mo:
            # han_thue: bài học goi đợt 3 — việc không có han_thue làm mọi GET /tho/tep 403
            p.add(M.Job(dia_ban_id=db0, loai='ocr', khoa_trung=khoa, trang_thai=tt, tham_so=ts,
                         han_thue=luc + timedelta(hours=1)))
        p.commit()
    return c


def _tom_tat_pdf(b):
    """(số trang, title, [(khổ trang, (rộng, cao), ảnh xám 32×24)]) — để so cấu trúc + nội dung xấp xỉ."""
    r = PdfReader(io.BytesIO(b))
    trang = []
    for p in r.pages:
        im = p.images[0].image.convert('L').resize((32, 24))
        trang.append(([round(float(x), 1) for x in p.mediabox],
                      (p.images[0].image.width, p.images[0].image.height), im.tobytes()))
    return len(r.pages), (r.metadata.title if r.metadata else None), trang


def _gan(a, b, nguong=8.0):
    """Hai ảnh xám 32×24 lệch trung bình mỗi điểm < ngưỡng thì coi là cùng nội dung."""
    assert len(a) == len(b)
    lech = sum(abs(x - y) for x, y in zip(a, b)) / len(a)
    return lech, lech < nguong


def _so_pdf(a, b):
    """So hai bản PDF đã ghép của cùng một hồ sơ: số trang, title, khổ trang, cỡ ảnh, nội dung xấp xỉ."""
    na, ta, pa = _tom_tat_pdf(a)
    nb, tb, pb = _tom_tat_pdf(b)
    assert na == nb, (na, nb)
    assert ta == tb, (ta, tb)
    for i, (xa, xb) in enumerate(zip(pa, pb)):
        assert abs(xa[0][2] - xb[0][2]) < 1 and abs(xa[0][3] - xb[0][3]) < 1, (i, xa[0], xb[0])
        assert xa[1] == xb[1], (i, xa[1], xb[1])
        lech, ok = _gan(xa[2], xb[2])
        assert ok, f'trang {i + 1} lệch điểm ảnh trung bình {lech:.2f} (>= 8)'


def _doi(m, lam):
    """Chạy `lam` một lần thẳng Python rồi một lần qua cửa → (kết quả Python, kết quả cửa).
    Riêng cho chuyen: mỗi lượt tự gieo lại (không dùng _gieo_chia của nhóm A)."""
    return lam(None, m.py, 'python'), lam(None, m.rs, 'rust')


def _chuan_hoa_kq(body):
    """Trả lời chuyển mang id hồ sơ / id việc — dãy id không đặt lại khi TRUNCATE nên hai lượt gieo giống nhau
    vẫn khác id tuyệt đối; thứ tự theo id thì giống nhau nên thay id bằng số thứ tự rồi mới so."""
    body = json.loads(json.dumps(body))
    for i, k in enumerate(body.get('ket_qua', [])):
        k['id'] = i
    for i, v in enumerate(body.get('viec', [])):
        v['id'] = i
    return body


def _so_kq(ra, rb):
    """So hai trả lời chuyển: mã trạng thái + thân JSON (đã chuẩn hóa id) + thứ tự khóa."""
    assert ra.status_code == rb.status_code, (ra.status_code, rb.status_code, ra.text[:300], rb.text[:300])
    x, y = _chuan_hoa_kq(ra.json()), _chuan_hoa_kq(rb.json())
    lech = so_cua.cho_lech(_chuan(x), _chuan(y))
    assert not lech, lech
    assert json.dumps(_chuan(x)) == json.dumps(_chuan(y)), 'thứ tự khóa'


def _anh_chup(m, c):
    """Ảnh chụp CSDL + PDF đã ghép sau một lần chuyển: {(ma): (trạng thái, lý do, [tên PDF], [bytes PDF])},
    [(thôn, trạng thái, khóa, tham_số)] của các việc OCR, [tệp cache .lam_ro_gt]."""
    out, viec = {}, []
    with sessionmaker_(m) as p:
        for i, h in enumerate(p.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == c['db0'], M.IntakeDossier.ngay == NGAY)
                           .order_by(M.IntakeDossier.id)).scalars()):
            tep = (h.chuyen or {}).get('tep') or []
            pdf = []
            for t in tep:
                sha = t['sha256']
                f = m.kho / sha[:2] / sha[2:4] / sha
                assert f.is_file(), f'thiếu PDF đã ghép trong kho: {t["ten"]} {sha}'
                pdf.append((t['ten'], t.get('so_trang'), f.read_bytes()))
            # khóa (thứ tự, mã): hai hồ sơ trùng mã trong một lô vẫn phân biệt được, id tuyệt đối thì khác giữa hai lượt
            out[(i, h.ma or '')] = (h.trang_thai, (h.chuyen or {}).get('ly_do'), [t['ten'] for t in tep], pdf,
                               (h.chuyen or {}).get('viec_id'))
        for v in p.execute(select(M.Job).where(M.Job.dia_ban_id == c['db0'], M.Job.loai == 'ocr')
                           .order_by(M.Job.id)).scalars():
            ts = v.tham_so or {}
            viec.append((v.trang_thai, v.khoa_trung,
                         [(d['ma'], [t['ten'] for t in d.get('tep', [])]) for d in ts.get('ho_so', [])]))
    cache = sorted(f.relative_to(m.kho).as_posix() for f in (m.kho / '.lam_ro_gt').rglob('*.jpg')) \
        if (m.kho / '.lam_ro_gt').exists() else []
    return out, viec, cache


def _lam(m, cac_ho_so, viec_mo, than, **them):
    """Một lượt _doi: gieo, gọi chuyển, trả (trả lời, ảnh chụp)."""
    def lam(c, kh, ben):
        c = _gieo_chuyen(m, cac_ho_so, viec_mo)
        r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/tiep-nhan/chuyen',
                    headers={**c['h']['admin'], 'Idempotency-Key': f'chuyen-{ben}-{than}'},
                    json={'ngay': NGAY.isoformat(), **them})
        if ben == 'rust' and r.status_code < 500:
            _la_rust(r, ben)
        return r, _anh_chup(m, c)
    return _doi(m, lam)


def _so_anh(a, b):
    """So ảnh chụp hai lượt: trạng thái + lý do + tên PDF từng hồ sơ, việc OCR, cache GT; PDF so cấu trúc."""
    aa, va, ca = a
    ab, vb, cb = b
    assert set(aa) == set(ab)
    for ma in aa:
        tta, lda, tena, pdfa, va_ = aa[ma]
        ttb, ldb, tenb, pdfb, vb_ = ab[ma]
        assert (tta, lda, tena) == (ttb, ldb, tenb), (ma, (tta, lda, tena), (ttb, ldb, tenb))
        assert (va_ is None) == (vb_ is None), (ma, va_, vb_)
        assert len(pdfa) == len(pdfb), (ma, len(pdfa), len(pdfb))
        for (ta, sa, ba), (tb, sb, bb) in zip(pdfa, pdfb):
            assert ta == tb and sa == sb, (ma, ta, sa, tb, sb)
            _so_pdf(ba, bb)
    assert va == vb, (va, vb)
    assert ca == cb, (ca, cb)


def test_chuyen_thuong(may_nhap):
    """Ca thường: 2 hồ sơ Alpha + 1 Beta, có trang xoay 90° và trang nắn góc; dang_chup cũ vẫn chuyển được."""
    m = may_nhap
    ho_so = (
        ('Alpha', 'AA 111111', 'cho_chuyen', 'nv', False, (
            ('GCN', 1200, 1600, 0, None, 200, True), ('GCN', 1000, 1500, 90, None, 200, True),
            ('GT', 1200, 1600, 0, GOC_NAN, 200, True), ('GT', 1000, 1500, 0, None, 200, True))),
        ('Alpha', 'AA 222222', 'cho_chuyen', 'nv', False, (('GCN', 800, 1100, 0, None, 200, True),)),
        ('Beta', 'BB 333333', 'cho_chuyen', 'admin', False, (
            ('GCN', 1200, 1600, 180, None, 200, True), ('GCN', 900, 1200, 0, None, 200, True),)),
        ('Alpha', 'AA 444444', 'dang_chup', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
    )
    (ra, aa), (rb, ab) = _lam(m, ho_so, (), 'thuong')
    _so_kq(ra, rb)
    assert ra.status_code == 200
    assert [k['ket_qua'] for k in ra.json()['ket_qua']] == ['da_chuyen'] * 4
    assert [(v['thon'], v['so_ho_so']) for v in ra.json()['viec']] == [('Alpha', 3), ('Beta', 1)]
    _so_anh(aa, ab)


def test_chuyen_the_gt_thieu_cache(may_nhap):
    """Trang GT là thẻ (856×540 đúng tỉ lệ 85,6:54) mà chưa có cache .lam_ro_gt: hai bên cùng dựng + ghi cache."""
    m = may_nhap
    ho_so = (('Alpha', 'CC 444444', 'cho_chuyen', 'nv', False, (
        ('GCN', 1200, 1600, 0, None, 200, True), ('GT', 856, 540, 0, None, 200, True))),)
    (ra, aa), (rb, ab) = _lam(m, ho_so, (), 'the-gt')
    _so_kq(ra, rb)
    assert ra.status_code == 200
    assert len(aa[2]) == 1 and aa[2][0].startswith('.lam_ro_gt/'), aa[2]
    _so_anh(aa, ab)


def test_chuyen_rong(may_nhap):
    """Không có hồ sơ chuyển được → 409 khong_co_ho_so."""
    m = may_nhap
    (ra, aa), (rb, ab) = _lam(m, (), (), 'rong')
    _so_tra_loi(ra, rb, ())
    assert ra.status_code == 409 and ra.json()['ma'] == 'khong_co_ho_so'


def test_chuyen_dang_ocr(may_nhap):
    """Thôn Alpha đang chạy OCR (việc dang_lam, không gộp được) → 409 dang_ocr, không hồ sơ nào chuyển."""
    m = may_nhap
    ho_so = (('Alpha', 'DD 555555', 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),)
    viec = (('ocr:ocr_alpha', 'dang_lam', {'loai_ho_so': 'gcn', 'thon': 'Alpha', 'ho_so': []}),)
    (ra, aa), (rb, ab) = _lam(m, ho_so, viec, 'dang-ocr')
    _so_tra_loi(ra, rb, ())
    assert ra.status_code == 409 and ra.json()['ma'] == 'dang_ocr'
    assert ra.json()['thon'] == ['Alpha']


def test_chuyen_loc_ids_va_nguoi(may_nhap):
    """Lọc ids chỉ chuyển đúng hồ sơ được chọn; lọc nguoi chỉ chuyển hồ sơ của người đó."""
    m = may_nhap
    ho_so = (
        ('Alpha', 'EE 111111', 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
        ('Alpha', 'EE 222222', 'cho_chuyen', 'admin', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
        ('Beta', 'EE 333333', 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
    )

    def lam_ids(c, kh, ben):
        c = _gieo_chuyen(m, ho_so, ())
        r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/tiep-nhan/chuyen',
                    headers={**c['h']['admin'], 'Idempotency-Key': f'chuyen-ids-{ben}'},
                    json={'ngay': NGAY.isoformat(), 'ids': [c['ho_so']['EE 222222']]})
        if ben == 'rust':
            _la_rust(r, ben)
        return r, _anh_chup(m, c)

    (ra, aa), (rb, ab) = _doi(m, lam_ids)
    _so_kq(ra, rb)
    assert [k['ma'] for k in ra.json()['ket_qua']] == ['EE 222222']

    def lam_nguoi(c, kh, ben):
        c = _gieo_chuyen(m, ho_so, ())
        r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/tiep-nhan/chuyen',
                    headers={**c['h']['admin'], 'Idempotency-Key': f'chuyen-nguoi-{ben}'},
                    json={'ngay': NGAY.isoformat(), 'nguoi': c['id_nv']})
        if ben == 'rust':
            _la_rust(r, ben)
        return r, _anh_chup(m, c)

    (ra, aa), (rb, ab) = _doi(m, lam_nguoi)
    _so_kq(ra, rb)
    assert sorted(k['ma'] for k in ra.json()['ket_qua']) == ['EE 111111', 'EE 333333']
    _so_anh(aa, ab)


def test_chuyen_trung_ma_va_thieu_ma(may_nhap):
    """Trùng mã qua `_da_co_ma` → trung; trùng mã CÙNG NGÀY thì `batch_check` đã loại ở mức LOI nên hồ sơ
    ở lại, không có trong `ket_qua` (cả hai hồ sơ trùng nhau trong lô cũng vậy); chưa có mã → loi_chuyen.
    Hành vi thật của Python (`scripts/may_chu/batch_check.py`, `tiep_nhan._da_co_ma`): nhánh `da_co` trong
    `chuyen` chỉ bắt được mã đã chuyển NGÀY KHÁC (hoặc đã OCR ở phiên khác) — mã trùng cùng ngày thì
    `batch_check` chặn trước, không tới được nhánh đó."""
    m = may_nhap
    hom_qua = NGAY - timedelta(days=1)
    ho_so = (
        ('Alpha', 'FF 111111', 'da_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),), hom_qua),
        ('Alpha', 'FF 111111', 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
        ('Beta', None, 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
        ('Alpha', 'FF 222222', 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
        ('Beta', 'FF 222222', 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, True),)),
    )
    (ra, aa), (rb, ab) = _lam(m, ho_so, (), 'trung-ma')
    _so_kq(ra, rb)
    assert ra.status_code == 200
    kq = ra.json()['ket_qua']
    # trùng mã đã chuyển ngày khác → trung qua da_co
    assert [k['ket_qua'] for k in kq if k['ma'] == 'FF 111111'] == ['trung']
    assert [k for k in kq if k['ma'] == 'FF 111111'][0]['ghi_chu'] == \
        f"Trùng mã với hồ sơ đã chuyển ngày {hom_qua.strftime('%d/%m/%Y')}"
    assert [k for k in kq if k['ma'] == ''][0]['ket_qua'] == 'loi_chuyen'
    assert [k for k in kq if k['ma'] == ''][0]['ghi_chu'] == 'Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại'
    # trùng mã cùng ngày trong lô: cả hai đều ERROR ở batch_check → ở lại, không có trong ket_qua
    assert [k for k in kq if k['ma'] == 'FF 222222'] == []
    # không hồ sơ nào chuyển thật nên không xếp việc OCR
    assert ra.json()['viec'] == []
    _so_anh(aa, ab)


def test_chuyen_can_kiem(may_nhap):
    """Hồ sơ can_kiem: không có ca_chua_kiem thì bị bỏ qua (rỗng → 409); có ca_chua_kiem thì chuyển."""
    m = may_nhap
    ho_so = (('Alpha', 'GG 666666', 'cho_chuyen', 'nv', True, (('GCN', 1000, 1400, 0, None, 200, True),)),)
    (ra, aa), (rb, ab) = _lam(m, ho_so, (), 'can-kiem-khong')
    _so_tra_loi(ra, rb, ())
    assert ra.status_code == 409 and ra.json()['ma'] == 'khong_co_ho_so'
    (ra, aa), (rb, ab) = _lam(m, ho_so, (), 'can-kiem-co', ca_chua_kiem=True)
    _so_kq(ra, rb)
    assert ra.status_code == 200 and ra.json()['ket_qua'][0]['ket_qua'] == 'da_chuyen'
    _so_anh(aa, ab)


def test_chuyen_dang_chup_moi(may_nhap):
    """Hồ sơ dang_chup mà có trang mới trong 120 giây → chưa chuyển (rỗng → 409)."""
    m = may_nhap
    ho_so = (('Alpha', 'HH 777777', 'dang_chup', 'nv', False, (('GCN', 1000, 1400, 0, None, 0, True),)),)
    (ra, aa), (rb, ab) = _lam(m, ho_so, (), 'dang-chup-moi')
    _so_tra_loi(ra, rb, ())
    assert ra.status_code == 409 and ra.json()['ma'] == 'khong_co_ho_so'


def test_chuyen_thieu_anh_trang(may_nhap):
    """Trang có dòng Tep nhưng tệp không có trong kho → loi_chuyen, câu báo đúng như Python."""
    m = may_nhap
    ho_so = (('Alpha', 'II 888888', 'cho_chuyen', 'nv', False, (('GCN', 1000, 1400, 0, None, 200, False),)),)
    (ra, aa), (rb, ab) = _lam(m, ho_so, (), 'thieu-anh')
    _so_kq(ra, rb)
    assert ra.status_code == 200
    assert ra.json()['ket_qua'][0]['ket_qua'] == 'loi_chuyen'
    assert ra.json()['ket_qua'][0]['ghi_chu'] == 'Không dựng được hồ sơ: thiếu ảnh trang trong kho tệp'
    _so_anh(aa, ab)
