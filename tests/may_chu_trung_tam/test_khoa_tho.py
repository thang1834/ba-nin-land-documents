"""Khóa máy thợ theo việc (BM-6 của docs/ke-hoach-cai-thien.md, 29/11/2026 — trung_tam/may_tho.py, routers/tho.py, xac_thuc.py):
- GET /tho/tep/{sha256} bằng khóa máy thợ chỉ trả tệp trong gói của việc máy đó ĐANG GIỮ (đang làm, chưa hết hạn thuê); tệp của việc
  khác, việc đã trả, việc hết hạn thuê, tệp không có trong kho → cùng một 403 (không lộ tệp / việc có hay không); quản trị viên như cũ;
- khóa máy thợ hạn 90 ngày tính từ lần dùng cuối: dùng thì gia hạn, khóa cũ hạn 10 năm rút về 90 ngày, quá hạn → 401; migration
  784e302166f0 rút hạn khóa đang có, downgrade trả về 10 năm;
- tên đơn vị bắt đầu bằng "-" (đi sau --don-vi của Bước 4) bị máy chủ từ chối từ lúc đưa hồ sơ quét / xếp việc."""

import io
import json
import zipfile
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, text, update

from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import xac_thuc

from .test_day_len import goc, kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import _day_nguon, _nhan, tho_khach  # noqa: F401 — fixture dùng chung

ROOT = Path(__file__).resolve().parents[2]


def _goi(kh, v):
    r = kh.get(f'/api/v1/tho/viec/{v["id"]}/goi', params={'lan_nhan': v['lan_nhan']})
    assert r.status_code == 200, r.text
    return json.loads(zipfile.ZipFile(io.BytesIO(r.content)).read(MT.FILE_WORKER))


def _cam(r):
    assert (r.status_code, r.json()['loi'], r.json()['ma']) == (403, MT.MESSAGE_FILE_NO_OF_JOB, 'khong_du_quyen'), r.text[:300]


def test_khoa_tho_chi_tai_tep_cua_viec_dang_giu(phien, may_khach, khach_moi, vao, goc, kho, tho_khach):  # noqa: F811
    admin, kh, tb_id = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (2, 'white'), 'HS2-GCN.pdf': (1, 'red')})
    sha = {t['duong']: t['sha256'] for t in may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', params={'don_vi': 'Thôn A'},
                                                          headers=admin).json()}
    moi, cu = sha['HS2-GCN.pdf'], sha['HS1/HS1-GCN.pdf']        # HS1 đã OCR: OCR hồ sơ mới không kéo nguồn của nó
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).status_code == 201
    v = _nhan(kh)
    _cam(kh.get(f'/api/v1/tho/tep/{moi}'))                       # đang giữ việc nhưng chưa tải gói: chưa có tệp nào
    tho = _goi(kh, v)
    assert {t['sha256'] for t in tho['tep']} == {moi}
    r = kh.get(f'/api/v1/tho/tep/{moi}')
    assert r.status_code == 200 and r.content[:4] == b'%PDF'
    for s in (cu, 'f' * 64, 'X'):                                # tệp trong kho ngoài gói, tệp không có, sha sai dạng: cùng một câu
        _cam(kh.get(f'/api/v1/tho/tep/{s}'))
    assert may_khach.get(f'/api/v1/tho/tep/{cu}', headers=admin).status_code == 200          # quản trị viên (phiên app / web) như cũ
    assert may_khach.get(f'/api/v1/tho/tep/{"f" * 64}', headers=admin).json()['ma'] == 'chua_co_tep'
    # máy thợ khác của cùng quản trị viên không tải được tệp của việc máy này giữ
    khoa2 = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ hai'}, headers=admin).json()['khoa']
    _cam(khach_moi({'Authorization': f'Bearer {khoa2}'}).get(f'/api/v1/tho/tep/{moi}'))
    # hết hạn thuê (máy mất việc, chưa ai nhận lại) → 403; gia hạn lại → tải được
    phien.execute(update(M.Job).where(M.Job.id == v['id']).values(han_thue=func.now() - timedelta(seconds=1)))
    phien.commit()
    _cam(kh.get(f'/api/v1/tho/tep/{moi}'))
    phien.execute(update(M.Job).where(M.Job.id == v['id']).values(han_thue=func.now() + timedelta(minutes=5)))
    phien.commit()
    assert kh.get(f'/api/v1/tho/tep/{moi}').status_code == 200
    # việc đã trả (hủy) → 403; việc mới phát gói thì danh sách của việc đã thôi được dọn
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=admin).status_code == 200
    _cam(kh.get(f'/api/v1/tho/tep/{moi}'))
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).status_code == 201
    v2 = _nhan(kh)
    _goi(kh, v2)
    phien.expire_all()
    assert phien.execute(select(M.JobFile.viec_id, M.JobFile.sha256)).all() == [(v2['id'], moi)]
    assert kh.get(f'/api/v1/tho/tep/{moi}').status_code == 200


def _con_lai_ngay(phien, tb_id):
    phien.expire_all()
    return phien.execute(select(func.extract('epoch', M.LoginSession.het_han_luc - func.now()))
                         .where(M.LoginSession.thiet_bi_id == tb_id)).scalar_one() / 86400


def _dat_han(phien, tb_id, gan):
    phien.execute(text(f'UPDATE phien_dang_nhap SET het_han_luc = {gan} WHERE thiet_bi_id = :t'), {'t': tb_id})
    phien.commit()


def test_khoa_tho_han_90_ngay_gia_han_khi_dung(phien, tho_khach):  # noqa: F811
    _, kh, tb_id = tho_khach
    assert xac_thuc.WORKER_KEY_EXPIRY == timedelta(days=90)
    # 90 ngày lịch: timestamptz + interval '90 days' giữ giờ tường theo TimeZone của phiên CSDL, qua mốc DST
    # (vd phiên America/New_York, cấp tháng 12) thì epoch chỉ còn 89 ngày 23 giờ — dung sai 0,05 ngày (1,2 giờ)
    # vẫn bắt được hạn 10 năm / hạn sai hẳn. Kiểm #690 đỏ đúng 89,9583 ngày vì cơ chế này.
    assert 89.95 < _con_lai_ngay(phien, tb_id) <= 90.05                    # khóa mới cấp: 90 ngày, không còn 10 năm
    for gan, sau in (("now() + interval '3650 days'", 90),                   # khóa cũ (trước 29/11/2026): rút về 90 ngày ở lần dùng kế
                     ("now() + interval '1 day'", 90),                       # máy thợ bật lại sau một thời gian: gia hạn đủ 90 ngày
                     ("now() + interval '90 days' - interval '30 minutes'", 89.98)):    # vừa gia hạn trong giờ: không ghi lại
        _dat_han(phien, tb_id, gan)
        assert kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).status_code == 200
        assert sau - 0.05 < _con_lai_ngay(phien, tb_id) <= sau + 0.05, gan   # dung sai DST như trên
    _dat_han(phien, tb_id, "now() - interval '1 second'")                   # quá 90 ngày không dùng: hết hiệu lực, không tự sống lại
    assert kh.get('/api/v1/toi').status_code == 401
    assert _con_lai_ngay(phien, tb_id) < 0


def test_don_vi_bat_dau_bang_gach_bi_tu_choi(phien, may_khach, vao, goc, kho):  # noqa: F811
    admin = vao('admin@gmail.com', 'admin')
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (1, 'white')})
    sha = may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', params={'don_vi': 'Thôn A'}, headers=admin).json()[0]['sha256']
    cau = 'Tên đơn vị "-x" không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu'
    for r in (may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet', headers=admin, json={'don_vi': '-x', 'tep': [{'duong': 'a.pdf', 'sha256': sha}]}),
              may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ho-so-quet', headers=admin,
                            json={'don_vi': '-x', 'tep': [{'duong': 'a.pdf', 'sha256': sha}]}),
              may_khach.put(f'/api/v1/dia-ban/{db_id}/ho-so-quet/zip', params={'don_vi': '-x'}, headers=admin, content=b'PK'),
              may_khach.get(f'/api/v1/dia-ban/{db_id}/ocr/tinh-trang', params={'don_vi': '-x'}, headers=admin),
              may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': '-x'}, headers=admin)):
        assert (r.status_code, r.json()['loi'], r.json()['truong']) == (422, cau, 'don_vi'), r.text
    assert [d for (d,) in phien.execute(select(M.ScannedDossier.don_vi).distinct())] == ['Thôn A']


# Hai câu UPDATE dữ liệu của migration 784e302166f0
# (trung_tam/migrations/versions/20261129_784e302166f0_khoa_tho_theo_viec.py, đã xóa trong đợt cắt Alembic→sqlx) —
# chép nguyên văn (câu nâng cấp + câu hạ cấp, kể cả mệnh đề WHERE PHIEN_THO); bỏ `SET LOCAL lock_timeout` (chỉ cần khi tạo
# bảng viec_tep kèm khóa FK — ở đây chỉ UPDATE dữ liệu) và phần tạo / xóa bảng viec_tep (bảng đã có sẵn ở head, test này
# chỉ assert het_han_luc, không chạm viec_tep).
RUT_HAN_90_NGAY = """UPDATE phien_dang_nhap p SET het_han_luc = least(p.het_han_luc, now() + interval '90 days') FROM thiet_bi t
                WHERE t.id = p.thiet_bi_id AND t.loai = 'tho' AND NOT p.chi_cai_may_tho
                  AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now()"""
TRA_HAN_10_NAM = """UPDATE phien_dang_nhap p SET het_han_luc = greatest(p.het_han_luc, p.tao_luc + interval '3650 days') FROM thiet_bi t
                WHERE t.id = p.thiet_bi_id AND t.loai = 'tho' AND NOT p.chi_cai_may_tho
                  AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now()"""


@pytest.mark.chi_python('chạy tay câu SQL nâng/hạ của migration 784e302166f0 trong giao dịch của test')
def test_migration_rut_han_khoa_tho_ve_90_ngay(ket_noi):
    """784e302166f0: khóa máy thợ còn hiệu lực hạn dài → 90 ngày kể từ lúc nâng; khóa đã hết hạn / đăng xuất, phiên của thiết bị khác giữ
    nguyên; downgrade trả khóa còn hiệu lực về 10 năm từ lúc cấp (bản cũ không gia hạn khóa thợ).

    Không còn downgrade/upgrade (sqlx không hạ cấp): CSDL thử đã ở head nên gieo thẳng 4 phiên bằng tay rồi chạy trực tiếp hai câu
    UPDATE nâng cấp / hạ cấp của migration (RUT_HAN_90_NGAY / TRA_HAN_10_NAM) — chỉ còn kiểm phần ĐỔI HẠN dữ liệu, không kiểm phần
    tạo / xóa bảng viec_tep của migration nữa (bảng đã có sẵn ở head)."""
    q = lambda c, **k: ket_noi.execute(text(c), k)     # noqa: E731
    nd = q("INSERT INTO nguoi_dung (email, vai) VALUES ('tho-cu@thu.vn', 'admin') RETURNING id").scalar()
    tho = q("INSERT INTO thiet_bi (nguoi_dung_id, ten, loai) VALUES (:n, 'Máy thợ', 'tho') RETURNING id", n=nd).scalar()
    may = q("INSERT INTO thiet_bi (nguoi_dung_id, ten, loai) VALUES (:n, 'Máy tính', 'windows') RETURNING id", n=nd).scalar()

    def pdn(t, bam, het, ket='NULL'):
        return q(f"INSERT INTO phien_dang_nhap (thiet_bi_id, bam, tao_luc, het_han_luc, ket_thuc_luc) VALUES (:t, :b, now() - interval '2 days', "
                 f"{het}, {ket}) RETURNING id", t=t, b=bam).scalar()
    khoa = pdn(tho, 'a' * 64, "now() - interval '2 days' + interval '3650 days'")
    het = pdn(tho, 'b' * 64, "now() - interval '1 day'")
    xuat = pdn(tho, 'c' * 64, "now() + interval '3000 days'", ket='now()')
    app = pdn(may, 'd' * 64, "now() + interval '300 days'")

    def han():
        return {r[0]: round(float(r[1]), 2) for r in q('SELECT id, extract(epoch FROM het_han_luc - now()) / 86400 FROM phien_dang_nhap')}
    truoc = han()
    q(RUT_HAN_90_NGAY)
    sau = han()
    assert abs(sau[khoa] - 90) <= 0.05 and [sau[x] for x in (het, xuat, app)] == [truoc[x] for x in (het, xuat, app)]  # ±1 giờ DST
    q(TRA_HAN_10_NAM)
    cuoi = han()
    assert {k: v for k, v in cuoi.items() if k != khoa} == {k: v for k, v in sau.items() if k != khoa} \
        and abs(cuoi[khoa] - 3648) <= 0.05   # 3650-2 ngày, ±1 giờ DST


@pytest.mark.chi_python('hai giao dịch thật song song trên CSDL thử')
def test_hai_may_phat_goi_cung_luc_khong_ket_cheo(engine_thu):
    """Hai máy phát gói cùng lúc (hai giao dịch) cùng dọn dòng viec_tep của các việc đã xong — khóa theo thứ tự cố định + SKIP LOCKED: không
    lượt nào lỗi (40P01 kẹt chéo / chờ khóa mãi), mỗi việc giữ đúng danh sách của nó, dòng việc cũ được dọn."""
    import threading

    from sqlalchemy.orm import Session
    with Session(engine_thu) as p:
        db = M.Locality(ma='tinh_k/xa_k', ten_tinh='K', ten_xa='K')
        p.add(db)
        p.flush()
        viec = [M.Job(dia_ban_id=db.id, loai='doc_ban_do', trang_thai=tt) for tt in ('dang_lam', 'dang_lam', 'xong', 'loi')]
        p.add_all(viec)
        p.commit()
        db_id, (v1, v2, *cu) = db.id, [v.id for v in viec]
    sha = [f'{i:064x}' for i in range(400)]
    loi, chan, VONG = [], threading.Barrier(3), 8      # hai luồng phát gói + luồng chính

    def lam(v, cac):
        try:
            for _ in range(VONG):
                chan.wait(timeout=60)
                with Session(engine_thu) as p:
                    p.execute(text("SET LOCAL lock_timeout = '20s'"))
                    MT.write_package_file(p, v, cac)
                    p.commit()
                chan.wait(timeout=60)
        except Exception as e:                  # noqa: BLE001 — báo ở luồng chính
            loi.append(repr(e))
            chan.abort()
    ts = [threading.Thread(target=lam, args=(v1, sha[:300])), threading.Thread(target=lam, args=(v2, sha[100:]))]
    for t in ts:
        t.start()
    try:
        for _ in range(VONG):
            with Session(engine_thu) as p:      # mỗi vòng: việc cũ lại có danh sách (thêm đảo thứ tự) để hai lượt cùng dọn
                p.execute(M.JobFile.__table__.insert(), [{'viec_id': c, 'sha256': s} for c in cu for s in reversed(sha)])
                p.commit()
            chan.wait(timeout=60)               # hai lượt chạy cùng lúc
            chan.wait(timeout=60)               # hai lượt xong
            with Session(engine_thu) as p:
                dem = dict(p.execute(text('SELECT viec_id, count(*) FROM viec_tep GROUP BY viec_id')).all())
            assert dem == {v1: 300, v2: 300}, dem
    except threading.BrokenBarrierError:
        pass
    finally:
        chan.abort()
        for t in ts:
            t.join(timeout=60)
        with Session(engine_thu) as p:
            p.execute(text('DELETE FROM dia_ban WHERE id = :i'), {'i': db_id})
            p.commit()
    assert not loi, loi
    """Số 90 ngày viết thẳng trong cửa Rust (xác thực, cấp khóa) và migration; câu 403 của cửa trùng bản Python."""
    src = ROOT / 'rust/crates/may_chu/src'
    xt, cap, kho_rs = ((src / t).read_text('utf-8') for t in ('xac_thuc.rs', 'tuyen_ghi/tho.rs', 'tep/kho.rs'))
    # (không đọc file migration 784e302166f0 nữa: file đã xóa trong đợt cắt Alembic→sqlx; số 90 ngày của migration nay kiểm bằng câu
    # UPDATE chạy tay ở test_migration_rut_han_khoa_tho_ve_90_ngay — RUT_HAN_90_NGAY chép nguyên văn từ file đó)
    assert xac_thuc.WORKER_KEY_EXPIRY == timedelta(days=90) and xac_thuc.LEASE_EXTEND_TOUCH == timedelta(hours=1)
    assert xt.count("interval '90 days'") == 5 and "now() + interval '90 days')\")" in cap
    assert f'const CAU_TEP_KHONG_CUA_VIEC: &str = "{MT.MESSAGE_FILE_NO_OF_JOB}";' in kho_rs
