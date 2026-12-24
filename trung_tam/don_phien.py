"""Lưu vào hồ sơ đơn ĐKĐĐ trên máy chủ trung tâm (18/11/2026 — bản web làm được như hộp "Lưu vào hồ sơ đơn ĐKĐĐ" của trang Nhập đơn trên
máy): một đơn ĐÃ LƯU trên máy chủ (bảng don_dkdd, "<Mã> - GCN.pdf" + "<Mã> - GT.pdf" trong kho tệp) được ghi THẲNG vào phiên ddk_<thôn>
— không qua máy thợ / Bước 4, dòng Biểu 01 đặt "Đã kiểm" ngay (người dùng 11/11/2026: đơn gõ ở trang Nhập đơn đã chuẩn, "không cần rà
soát").

Không viết lại quy tắc: làm đúng những gì ui/core/don_phien.ghi_phien làm trên máy, chỉ khác chỗ ghi là CSDL thay thư mục phiên:
  - tiếp nhận hai PDF bằng ingest.ingest_bo_sung trong một thư mục tạm (tên file, mã, loại, sha256 như Bước 4 tiếp nhận);
  - JSON hồ sơ + dòng bằng core/don_phien.dung_ho_so (don_tu_form, nguoi_tu_cccd, don_dkdd.build_rows_don, doi_chieu_so với sổ theo
    dõi trong CSDL — theo_doi.dung_file chỉ các thửa của đơn), ID dòng đánh tiếp sau số lớn nhất phiên đã dùng cho mã đó;
  - manifest / tổng kết của phiên gộp bằng gop_manifest / gop_tong_ket của 4_ocr_processor (như Bước 4 và core/don_phien);
  - dòng bảng: review.write_review rồi read_review(full=True) — đúng dạng máy thợ gửi lên — nối vào các bảng rà soát của phiên bằng
    may_tho.ap_bang (cách máy chủ áp dòng mới của Bước 4), trạng thái "Đã kiểm" + ghi chú GHI_CHU_NHAP_DON;
  - hồ sơ (JSON + PDF) vào bảng ho_so bằng ho_so.ap_ho_so; hai PDF vào hồ sơ quét đơn ĐKĐĐ của thôn (ho_so_quet.ghi, '<Mã>/<tên>') như
    lúc máy thợ nhận việc của Chuyển vào OCR (may_tho.chuan_hoa_viec_ocr) — sửa / hủy / ký bù đơn sau đó gỡ / thay đúng như đơn đã
    chuyển (routers/don_dkdd._go_ocr, _thay_don_ocr);
  - hẹn ghi sổ theo dõi nền (so_nen.hen) như trang Rà soát sau mỗi lần lưu.
Kiểm trước khi ghi (như chuyen.kiem_trung ddk=True trên máy): mã đã OCR ở phiên nào của địa bàn, mã đã có trong hồ sơ quét đơn ĐKĐĐ
→ 409 trung_ma; máy thợ đang OCR phiên đó → 409 dang_ocr; phiên đang chờ Ép chạy lại → 423. Mọi thứ trong giao dịch của bên gọi.

Bản Rust (cửa máy chủ): rust/crates/may_chu/src/tuyen_ghi/nhap_don_ho_so.rs — cùng các bước, kiểm PDF / đếm trang bằng lopdf thay pdfium,
đối chiếu sổ đọc thẳng theo_doi_thua thay file sổ tạm; tong_ket.dia_ban (config.DIA_BAN) chỉ ghi null — tiến trình chọn địa bàn
(GTDD_DIA_BAN / data/cau_hinh.json) thì bản Rust nhường. Đổi ở đây thì đổi ở đó."""

import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import select, text

from trung_tam import dong_bo
from trung_tam import ho_so as HS
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_nen as SN
from trung_tam import theo_doi as TD
from trung_tam import tiep_nhan as TN
from trung_tam.loi import LoiApi

BANG_CHINH = 'ra_soat.xlsx'          # tên bảng chính của phiên trên máy chủ (config.khoa_bang)


def _loi():
    """→ (config, ingest, review, core.don_phien, ocr.don_dkdd) — mã dùng chung với giao diện trên máy."""
    config, ingest, _, _, _ = TN.loi()
    _, review = RS.loi()
    from core import don_phien
    from ocr import don_dkdd
    return config, ingest, review, don_phien, don_dkdd


def khoa_thua(mau, d):
    """Khóa (tờ, thửa) của các thửa trên đơn — như don_dkdd._khoa_so so sổ theo dõi."""
    _, _, _, _, don_dkdd = _loi()
    from core import don_dang_ky as DD
    ds = DD.cac_thua(d) if mau == 'nnN' else [{'to': d.get('to'), 'thua': d.get('thua')}]
    return {don_dkdd._khoa_so(t.get('to'), t.get('thua')) for t in ds}


def so_dong_lon_nhat(phien, po, khoa):
    """Số n lớn nhất của ID dòng '<Mã>#n' của mã (khóa config.khoa_ma_ho_so) trong mọi bảng của phiên — như go_phien.so_dong_lon_nhat."""
    config = TN.loi()[0]
    lon = 0
    for ma_dong, ma in phien.execute(select(M.RaSoatDong.ma_dong, M.RaSoatDong.ma_ho_so).where(M.RaSoatDong.phien_ocr_id == po.id)):
        n = str(ma_dong).rsplit('#', 1)[-1]
        if '#' in str(ma_dong) and n.isdigit() and config.khoa_ma_ho_so(ma) == khoa:
            lon = max(lon, int(n))
    return lon


def cac_bang_ghi(phien, po):
    """Bảng nhận dòng mới — như core/don_phien: mọi bảng rà soát đang dùng của phiên (bảng chính + bảng phụ ra_soat_moi_*; bảng đã cất
    `…_cu_…` thì không); phiên chưa có bảng → bảng chính."""
    config = TN.loi()[0]
    ds = [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, []) if '_cu_' not in b['ten'] and config.la_bang_ra_soat(b['ten'])]
    return ds or [BANG_CHINH]


def kiem_truoc(phien, dia_ban_id, ma, thon):
    """Kiểm trước khi ghi một hồ sơ đơn vào phiên ddk_<thôn> → (mã phiên, đơn vị). Khóa phiên (như may_tho xếp OCR) và giữ khóa việc OCR
    đang mở của phiên tới hết giao dịch — máy thợ nhận việc sau đó thì gói đã có hồ sơ này."""
    from trung_tam import may_tho as MT
    from trung_tam.routers.don_dkdd import cau_da_ocr, ma_da_ocr
    from trung_tam import cap_dia_ban
    config = TN.loi()[0]
    t = config.chu_thon(cap_dia_ban.cap_xa_id(phien, dia_ban_id))          # phường: TDP (28/11/2026)
    try:
        ma_phien, don_vi = config.phien_ddk_cua(thon), config.ten_don_vi(thon)
    except ValueError:
        raise LoiApi(422, 'du_lieu_sai', f'Tên {t} "{thon}" không dùng được làm phiên OCR đơn ĐKĐĐ — nhờ quản trị viên sửa tên {t}.',
                     truong='thon') from None
    phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{dia_ban_id}:{ma_phien}'})
    v = TN._viec_mo(phien, dia_ban_id, f'ocr:{ma_phien}', khoa_hang=True)
    if v is not None and v.trang_thai == 'dang_lam':
        raise LoiApi(409, 'dang_ocr', f'Máy thợ đang chạy OCR đơn ĐKĐĐ của {t} {thon} — chờ xong rồi lưu lại.', thon=[thon])
    khoa = config.khoa_ma_ho_so(ma)
    da_ocr = ma_da_ocr(phien, dia_ban_id, khoa)
    if da_ocr:
        raise LoiApi(409, 'trung_ma', cau_da_ocr(ma, da_ocr), phien=da_ocr)
    for dv, duong in phien.execute(select(M.HoSoQuet.don_vi, M.HoSoQuet.duong).where(M.HoSoQuet.dia_ban_id == dia_ban_id,
                                                                                       M.HoSoQuet.loai == 'ddk')):
        if '/' in duong and config.khoa_ma_ho_so(duong.split('/', 1)[0]) == khoa:
            raise LoiApi(409, 'trung_ma', f'Mã {ma} đã có trong hồ sơ đơn ĐKĐĐ chờ OCR của {t} {dv} — không lưu trùng.')
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban_id, M.PhienOcr.ma == ma_phien)).scalar()
    if po is not None:
        MT.chan_khi_ep_chay_lai(phien, po)
    return ma_phien, don_vi


def ghi_phien(phien, kho, ai, db, don, mau, d, cccd, ma_xa):
    """Ghi đơn đã lưu `don` (DonDkdd, có tệp đơn) vào phiên ddk_<thôn> của địa bàn `db`. mau, d: ô nhập đã chuẩn hóa
    (nhap_don_form.chuan_bi); cccd: kết quả đọc thẻ của phiên đơn (so, ho_ten, ngay_sinh, gioi_tinh, dia_chi, nguon — {} khi không có).
    → {'phien', 'so_dong', 'bang': [tên], 'tep': [{ten, sha256}]}. Lỗi → LoiApi (chưa ghi gì — bên gọi bỏ giao dịch)."""
    config, ingest, review, DP, don_dkdd = _loi()
    from ocr import extract
    _, images = HS._image_core()
    b4 = TN._b4()
    ma, thon = don.ma, don.thon
    ma_phien, don_vi = kiem_truoc(phien, db.id, ma, thon)
    tep_don = [(f'{ma} - GCN.pdf', don.tep_don_id)] + ([(f'{ma} - GT.pdf', don.tep_cccd_id)] if don.tep_cccd_id else [])
    sha_cua = dict(phien.execute(select(M.Tep.id, M.Tep.sha256).where(M.Tep.id.in_([t for _, t in tep_don]))).all())
    po = HS.lay_phien_ocr(phien, db.id, ma_phien)
    khoa = config.khoa_ma_ho_so(ma)
    with tempfile.TemporaryDirectory(prefix='banin_luu_ho_so_') as tam:
        tam = Path(tam)
        nguon = tam / 'nguon'
        ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
        (nguon / ten).mkdir(parents=True)
        from trung_tam.kho_tep import KhongCoTep
        try:
            for ten_f, tid in tep_don:
                shutil.copyfile(kho.mo(sha_cua[tid]), nguon / ten / ten_f)
        except (KhongCoTep, KeyError):
            raise LoiApi(409, 'chua_co_tep', 'Tệp của đơn không còn trong kho tệp của máy chủ — lưu lại đơn rồi thử lại.') from None
        ho_so_dir = tam / 'ho_so'
        _, entries = ingest.ingest_bo_sung(nguon, ho_so_dir, [f'{ten}/{t}' for t, _ in tep_don])
        docs = ingest.group_by_ho_so(entries).get(ma)
        if not docs or not docs['GCN']:
            raise LoiApi(422, 'loi_pdf', 'Không tiếp nhận được PDF của đơn: '
                         + ('; '.join(f'{e.ten_file}: {e.ly_do}' for e in entries if e.ly_do) or 'không rõ lý do') + '.')
        files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': 0}
        so_path = tam / 'theo_doi.xlsx'
        kt = khoa_thua(mau, d)
        co_so = TD.dung_file(phien, db.id, so_path, loc=lambda g: don_dkdd._khoa_so(g.get('Số tờ bản đồ'), g.get('Số thứ tự thửa đất')) in kt)
        ho_so, rows = DP.dung_ho_so(ma, mau, d, cccd, ma_xa, files, so_path=so_path if co_so is not None else None,
                                    id_dau=so_dong_lon_nhat(phien, po, khoa) + 1)
        ho_so['documents'] = [{'file': e.ten_file, 'loai': e.loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten, 'pages': []}
                              for loai in ('GCN', 'GT') for e in docs[loai]]
        ket_qua = review.sach_sau(extract.to_jsonable(ho_so))
        cac_tep = []
        for e in docs['GCN'] + docs['GT']:
            f = ho_so_dir / e.duong_dan
            sha256, co, _ = kho.nhap(f)
            cac_tep.append((e.ten_file, sha256, co, images.so_trang(f)))
        kq_hs = {'them': 0, 'sua': 0, 'khong_doi': 0}
        kq_hs[HS.ap_ho_so(phien, po, None, ma, ket_qua, cac_tep)] += 1
        # manifest + tổng kết gộp như Bước 4 [3] (core/don_phien.ghi_phien)
        luc = datetime.now()
        lan = {'thoi_gian': luc.isoformat(timespec='seconds'), 'loai': don_dkdd.LOAI_HO_SO, 'ho_so_moi': 1, 'ho_so_loi': 0, 'da_ocr_bo_qua': 0,
               'ghi_de': False, 'nguon': DP.NGUON}
        mf_cu, tk_cu = po.manifest, po.tong_ket
        env = (mf_cu or {}).get('moi_truong') or {'nguon': DP.NGUON}
        nguon_ten = (mf_cu or {}).get('nguon') or f'dau_vao/bieu_mau_da_ky/{don_vi}'
        mf = b4.gop_manifest(mf_cu, entries, [], ma_phien, don_vi, nguon_ten, env, lan=lan)
        mf['loai'], mf['dia_ban'] = don_dkdd.LOAI_HO_SO, (mf_cu or {}).get('dia_ban') or db.ma
        entries_tat = b4._tu_dict(mf['files'])
        groups_tat = ingest.group_by_ho_so(entries_tat)
        stats = {'ho_so': 1, **{k: 0 for k in b4.TRANG_KEYS}}
        tk = b4.gop_tong_ket(tk_cu, ma_phien, entries_tat, groups_tat, rows, stats, env, luc, luc, {}, {ma}, lan,
                             {'don_vi': don_vi, 'loai': don_dkdd.LOAI_HO_SO, 'ma_xa': ma_xa})
        HS.lay_phien_ocr(phien, db.id, ma_phien, mf, tk)
        # dòng bảng đúng dạng máy thợ đọc từ bảng xlsx Bước 4 ghi (read_review full) → Đã kiểm ngay
        skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                    'canh_bao': ' | '.join(e.canh_bao)} for e in entries if e.trang_thai != 'ok' or e.canh_bao]
        tam_bang = tam / BANG_CHINH
        review.write_review(tam_bang, rows, skipped, {ma: (len(docs['GCN']), len(docs['GT']))})
        dong = review.read_review(tam_bang, full=True)
    for x in dong:
        x['_trang_thai'], x['_ghi_chu_kiem'] = review.STATUS_DA, DP.GHI_CHU_NHAP_DON
    from trung_tam import may_tho as MT
    cac_bang = cac_bang_ghi(phien, po)
    ap = {b: MT.ap_bang(phien, po, b, [RS.dong_tu_json(RS.dong_ra_json(x)) for x in dong], []) for b in cac_bang}
    # hai PDF vào hồ sơ quét đơn ĐKĐĐ của thôn — như máy thợ nhận việc của Chuyển vào OCR (may_tho.chuan_hoa_viec_ocr)
    co_tep = dict(phien.execute(select(M.Tep.id, M.Tep.co).where(M.Tep.id.in_([t for _, t in tep_don]))).all())
    quet = HQ.ghi(phien, db.id, 'ddk', don_vi, [(f'{ma}/{t}', sha_cua[tid], co_tep.get(tid, 0)) for t, tid in tep_don], ai.nguoi.id)
    HS.ghi_tom_tat(phien, po, {**kq_hs, 'tep_moi': 0, 'byte_moi': 0, 'loi': []})
    dong_bo.phat(phien, 'sua', 'ho_so_quet', db.id, db.id, {'loai': 'ddk', 'don_vi': don_vi, **quet})
    dong_bo.phat(phien, 'nhap', 'ra_soat_bang', po.id, db.id, {'phien_ocr_id': po.id, 'phien': po.ma, 'bang': ap, 'nhap_don': ma})
    SN.hen(phien, ai, po, cac_bang[0])
    phien.flush()
    return {'phien': ma_phien, 'so_dong': len(dong), 'bang': cac_bang,
            'tep': [{'ten': t, 'sha256': sha_cua[tid]} for t, tid in tep_don]}
