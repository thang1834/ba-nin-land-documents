"""Hai sổ của địa bàn trong CSDL: danh sách hồ sơ ĐÃ LÀM (Biểu 1) và sổ BÀN GIAO báo cáo Bước 5 — thay hai file Excel trên máy quản trị
(dau_vao/excel/<Biểu 1>.xlsx khai ở dia_ban.json "da_lam"; ban_giao/handover_count.xlsx), để mọi người xem và đánh dấu bàn giao từ app.

Quy tắc không viết lại: khóa so mã (config.dossier_code_key), cách đọc file và tra cứu (scripts/da_lam.py — lớp DaLam), tóm tắt sổ bàn giao
theo báo cáo / theo hồ sơ (scripts/ban_giao.py — report_summaries, latest_by_record) đều gọi mã dùng chung với giao diện trên máy. Dòng sổ bàn giao
đưa ra ngoài ở đúng dạng dict của ban_giao.py (khóa ma, phien, thon, bao_cao, ngay, ghi_chu, dong, dau, luc, may) nên các hàm đó — và
ban_giao.ledger_bytes() khi Bước 5 trên máy chủ cần lại file xlsx — dùng thẳng được."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, insert, select, text

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS

GIO_VN = timezone(timedelta(hours=7))   # "Ghi lúc" của sổ là giờ Việt Nam không kèm múi (như file xlsx) — không theo múi giờ máy chủ / CSDL
KHOA_BAN_GIAO = 731_420_002          # khóa tư vấn (pg_advisory_xact_lock, kèm id địa bàn): ghi sổ bàn giao của một địa bàn đi lần lượt


def loi():
    """→ (config, ban_giao, da_lam) của scripts/."""
    RS.loi()
    import ban_giao
    import config
    import da_lam
    return config, ban_giao, da_lam


# ------------------------------------------------------------------------------------------------------------ danh sách đã làm
def nhap_da_lam(phien, dia_ban, dl, kho=None, ai=None):
    """Thay cả danh sách đã làm của địa bàn bằng `dl` (da_lam.DaLam vừa đọc từ file) → số dòng. kho (KhoTep) có thì giữ bản gốc của
    file trong kho tệp. Một dòng nhật ký + một sự kiện. `ai`: người lưu NGAY TRÊN MÁY CHỦ (ô Tổng hợp thửa đã xử lý của bản web —
    luu_da_lam_tu_tep); máy quản trị đẩy lên / lệnh nhap-da-lam thì không có (dòng nhật ký không người làm — nguoi_luu_da_lam)."""
    _, _, da_lam = loi()
    theo_dong = {}
    for nhom in (dl.ma, dl.sheet_parcel):
        for ds in nhom.values():
            for d in ds:
                theo_dong[d['dong']] = d
    cu = phien.execute(select(M.DaLamNguon).where(M.DaLamNguon.dia_ban_id == dia_ban.id)).scalar()
    truoc = None if cu is None else {'ten': cu.ten, 'sheet': cu.sheet, 'so_dong': cu.row_count}
    phien.execute(delete(M.DaLamDong).where(M.DaLamDong.dia_ban_id == dia_ban.id))
    phien.execute(delete(M.DaLamNguon).where(M.DaLamNguon.dia_ban_id == dia_ban.id))
    if theo_dong:
        phien.execute(insert(M.DaLamDong), [{'dia_ban_id': dia_ban.id, 'dong': d['dong'], 'ma': d['ma'] or '',
                                             'khoa_ma': da_lam.key_code(d['ma']) or None, 'to_thua': d['to_thua'] or None,
                                             'chu': d.get('chu'), 'dia_chi': d.get('dia_chi')}
                                            for _, d in sorted(theo_dong.items())])
    tep_id = None
    if kho is not None and dl.path.is_file():
        sha256, co, _ = kho.nhap(dl.path)
        tep_id = phien.execute(select(M.Tep.id).where(M.Tep.sha256 == sha256)).scalar()
        if tep_id is None:
            tep = M.Tep(sha256=sha256, co=co)
            phien.add(tep)
            phien.flush()
            tep_id = tep.id
    phien.add(M.DaLamNguon(dia_ban_id=dia_ban.id, ten=dl.ten, sheet=dl.sheet, tep_id=tep_id, so_dong=len(theo_dong)))
    phien.flush()
    sau = {'ten': dl.ten, 'sheet': dl.sheet, 'so_dong': len(theo_dong), 'so_ma': len(dl.ma), 'so_thua': len(dl.sheet_parcel)}
    nhat_ky.ghi(phien, ai, 'nhap', 'da_lam', dia_ban.id, truoc=truoc, sau=sau, dia_ban_id=dia_ban.id)
    dong_bo.phat(phien, 'nhap', 'da_lam', dia_ban.id, dia_ban.id, sau)
    return len(theo_dong)


# 17/11/2026: danh sách đã làm của địa bàn lưu được ở HAI nơi — file khai ở dia_ban.json của máy quản trị (day_len đẩy lên mỗi lượt) và ô
# Tổng hợp thửa đã xử lý của bản web (luu_da_lam_tu_tep). Lượt đẩy không được âm thầm thay bản người ta vừa lưu trên máy chủ: tuyến
# PUT /api/v1/nhap/dia-ban/{id}/da-lam hỏi hai hàm dưới — như khai báo địa bàn (quan_tri.nguoi_sua_khai_bao / khac_khai_bao).
def nguoi_luu_da_lam(phien, dia_ban_id):
    """Lần thay danh sách đã làm GẦN NHẤT của địa bàn là do một người lưu trên máy chủ → (email, lúc). Do máy quản trị đẩy lên / lệnh
    nhap-da-lam (dòng nhật ký 'nhap' không người làm) hoặc chưa nhập lần nào → None."""
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.dia_ban_id == dia_ban_id, M.NhatKy.doi_tuong == 'da_lam', M.NhatKy.hanh_dong == 'nhap')
                       .order_by(M.NhatKy.id.desc()).limit(1)).scalar()
    if nk is None or nk.nguoi_dung_id is None:
        return None
    nd = phien.get(M.NguoiDung, nk.nguoi_dung_id)
    return (nd.email if nd else ''), nk.luc


def da_lam_giong(phien, dia_ban_id, dl):
    """Danh sách `dl` (vừa đọc / vừa gửi lên) trùng danh sách đang có của địa bàn: cùng tên file, sheet và từng dòng."""
    hien, _ = doc_da_lam(phien, dia_ban_id)
    if hien is None:
        return False

    def dang(d):
        j = da_lam_ra_json(d)
        return j['ten'], j['sheet'], [(x['dong'], x['ma'] or '', x['to_thua'] or '', x.get('chu') or '', x.get('dia_chi') or '') for x in j['dong']]
    return dang(hien) == dang(dl)


def luu_da_lam_tu_tep(phien, kho, ai, dia_ban, duong, sheet=''):
    """Ô Tổng hợp thửa đã xử lý của bản web (như PUT /api/luong-excel/da-lam của giao diện trên máy — "chọn là lưu"): file Excel `duong`
    (dau_vao/excel/<tên> trong cây tệp của địa bàn) thành danh sách đã làm của địa bàn — đọc bằng da_lam.doc_file, ghi bằng nhap_da_lam
    (thay cả danh sách; dùng chung cho Bước 1, Bước 4, Bước 5, trang Rà soát OCR). → {'ten', 'sheet', 'row_count', 'so_ma', 'so_thua'}.
    Đường dẫn sai / file không có / không đọc được (thiếu sheet, thiếu cột tờ - thửa BĐĐC, file hỏng) → LoiApi 422, không ghi gì."""
    import shutil
    import tempfile
    import zipfile
    from pathlib import Path

    from trung_tam import tep_dia_ban as TDB
    from trung_tam.ho_so_quet import chuan_duong
    from trung_tam.loi import DU_LIEU_SAI, LoiApi
    cfg, _, da_lam = loi()
    try:
        duong = chuan_duong(duong)
    except ValueError:
        duong = ''
    if not duong.startswith('dau_vao/excel/'):
        raise LoiApi(422, DU_LIEU_SAI, 'Chọn một file Excel trong dau_vao/excel/ của địa bàn.', truong='tep')
    sheet = ' '.join(cfg.nfc(sheet or '').split()) or da_lam.DEFAULT_SHEET
    tep = TDB.mot(phien, dia_ban.id, duong)
    if tep is None:
        raise LoiApi(422, 'chua_co_tep', f'Máy chủ chưa có file {duong} của địa bàn — tải file lên trước.', truong='tep')
    with tempfile.TemporaryDirectory(prefix='banin_da_lam_') as tam:
        ban = Path(tam) / Path(duong).name               # chép ra đúng tên file: danh sách mang tên file, kho tệp không được phép đổi
        shutil.copyfile(kho.mo(tep[1]), ban)
        try:
            dl = da_lam.read_file(ban, sheet)
        except zipfile.BadZipFile:
            raise LoiApi(422, DU_LIEU_SAI, 'File Excel hỏng hoặc không phải file Excel (.xlsx) — mở thử bằng Excel; hỏng thì tải lại file.',
                         truong='tep') from None
        except (da_lam.DoneListError, ValueError, KeyError, OSError) as e:
            raise LoiApi(422, DU_LIEU_SAI, str(e).replace(str(ban), ban.name), truong='tep') from None
        n = nhap_da_lam(phien, dia_ban, dl, kho, ai)
    return {'ten': dl.ten, 'sheet': dl.sheet, 'so_dong': n, 'so_ma': len(dl.ma), 'so_thua': len(dl.sheet_parcel)}


def da_lam_ra_json(dl):
    """DaLam đọc từ file → {'ten', 'sheet', 'dong': [{dong, ma, sheet_parcel, chu, dia_chi}]} gửi được qua JSON (máy quản trị đẩy lên)."""
    theo_dong = {}
    for nhom in (dl.ma, dl.sheet_parcel):
        for ds in nhom.values():
            for d in ds:
                theo_dong[d['dong']] = d
    return {'ten': dl.ten, 'sheet': dl.sheet, 'dong': [theo_dong[k] for k in sorted(theo_dong)]}


def da_lam_tu_json(ten, sheet, dong):
    """Ngược của da_lam_ra_json → da_lam.DaLam (không có file trên máy chủ: nhap_da_lam không giữ bản gốc)."""
    _, _, da_lam = loi()
    dl = da_lam.DoneList(ten, sheet)
    for d in dong:
        d = {'dong': int(d['dong']), 'ma': d.get('ma') or '', 'to_thua': d.get('to_thua') or '', 'chu': d.get('chu'), 'dia_chi': d.get('dia_chi')}
        khoa = da_lam.key_code(d['ma'])
        if not khoa and not d['to_thua']:
            continue
        dl.row_count += 1
        if khoa:
            dl.ma.setdefault(khoa, []).append(d)
        if d['to_thua']:
            dl.row_count_has_key += 1
            dl.sheet_parcel.setdefault(d['to_thua'], []).append(d)
    return dl


def doc_da_lam(phien, dia_ban_id):
    """Danh sách đã làm của địa bàn → (da_lam.DaLam dựng từ CSDL, bản ghi nguồn), hoặc (None, None) khi chưa nhập. Cùng lớp với bản
    đọc từ file nên mọi chỗ tra cứu (row_of_code, by_sheet_parcel…) dùng chung."""
    _, _, da_lam = loi()
    ng = phien.execute(select(M.DaLamNguon).where(M.DaLamNguon.dia_ban_id == dia_ban_id)).scalar()
    if ng is None:
        return None, None
    dl = da_lam.DoneList(ng.ten, ng.sheet)
    cot = (M.DaLamDong.dong, M.DaLamDong.ma, M.DaLamDong.khoa_ma, M.DaLamDong.to_thua, M.DaLamDong.chu, M.DaLamDong.dia_chi)
    for dong, ma, khoa_ma, to_thua, chu, dia_chi in phien.execute(select(*cot).where(M.DaLamDong.dia_ban_id == dia_ban_id)
                                                                   .order_by(M.DaLamDong.dong)):
        d = {'dong': dong, 'ma': ma, 'to_thua': to_thua or '', 'chu': chu, 'dia_chi': dia_chi}
        dl.row_count += 1
        if khoa_ma:
            dl.ma.setdefault(khoa_ma, []).append(d)
        if to_thua:
            dl.row_count_has_key += 1
            dl.sheet_parcel.setdefault(to_thua, []).append(d)
    return dl, ng


# ------------------------------------------------------------------------------------------------------------ sổ bàn giao
def dong_so(b):
    """Bản ghi → dòng sổ dạng dict của scripts/ban_giao.py."""
    return {'ma': b.ma_ho_so, 'phien': b.phien, 'thon': b.thon, 'bao_cao': b.bao_cao, 'ngay': b.ngay.isoformat(), 'ghi_chu': b.ghi_chu,
            'dong': '' if b.row_count is None else str(b.row_count), 'dau': b.dau,
            'luc': b.tao_luc.astimezone(GIO_VN).replace(tzinfo=None).isoformat(timespec='seconds'), 'may': b.may}


def doc_so(phien, dia_ban_id, bao_cao=None):
    """Dòng sổ bàn giao của địa bàn (cũ trước), hoặc chỉ của một báo cáo."""
    cau = select(M.BanGiao).where(M.BanGiao.dia_ban_id == dia_ban_id).order_by(M.BanGiao.tao_luc, M.BanGiao.id)
    if bao_cao is not None:
        cau = cau.where(M.BanGiao.bao_cao == bao_cao)
    return phien.execute(cau).scalars().all()


def _khoa_so(phien, dia_ban_id):
    phien.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': KHOA_BAN_GIAO % 2_000_000_000, 'b': int(dia_ban_id) % 2_000_000_000})


def _bo(phien, dia_ban_id, bao_cao):
    cu = doc_so(phien, dia_ban_id, bao_cao)
    if cu:
        phien.execute(delete(M.BanGiao).where(M.BanGiao.id.in_([b.id for b in cu])))
    return cu


def danh_dau(phien, ai, dia_ban_id, bao_cao, ho_so, ngay, ghi_chu=''):
    """Đánh dấu báo cáo `bao_cao` đã bàn giao ngày `ngay`: mọi hồ sơ của nó (ho_so {mã: {'phien', 'thon', 'dong', 'dau'}}) vào sổ;
    báo cáo đã đánh dấu thì thay (đổi ngày / ghi chú / danh sách) → số hồ sơ. Hai mã chỉ khác cách viết (cùng khóa) tính là một."""
    config, _, _ = loi()
    _khoa_so(phien, dia_ban_id)
    cu = _bo(phien, dia_ban_id, bao_cao)
    ghi_chu = ' '.join(str(ghi_chu or '').split())
    da_co, moi = set(), []
    for ma, h in sorted(ho_so.items(), key=lambda x: x[0].casefold()):
        khoa = config.dossier_code_key(ma)
        if not khoa or khoa in da_co:
            continue
        da_co.add(khoa)
        moi.append(M.BanGiao(dia_ban_id=dia_ban_id, bao_cao=bao_cao, ma_ho_so=ma, khoa_ma=khoa, phien=h.get('phien') or '',
                             thon=h.get('thon') or '', ngay=ngay, ghi_chu=ghi_chu, so_dong=h.get('dong'), dau=h.get('dau') or '',
                             may=ai.thiet_bi.ten if ai else '', nguoi_dung_id=ai.nguoi.id if ai else None))
    phien.add_all(moi)
    phien.flush()
    tom_tat = {'bao_cao': bao_cao, 'ngay': ngay.isoformat(), 'ghi_chu': ghi_chu, 'so_ho_so': len(moi)}
    nhat_ky.ghi(phien, ai, 'danh_dau', 'ban_giao', truoc={'so_ho_so': len(cu)} if cu else None, sau=tom_tat, dia_ban_id=dia_ban_id)
    dong_bo.phat(phien, 'sua', 'ban_giao', None, dia_ban_id, {**tom_tat, 'da_ban_giao': True})
    return len(moi)


def bo_danh_dau(phien, ai, dia_ban_id, bao_cao):
    """Bỏ đánh dấu bàn giao của một báo cáo → số hồ sơ đã bỏ (0: báo cáo chưa từng đánh dấu). Dòng cũ giữ trong nhật ký."""
    _khoa_so(phien, dia_ban_id)
    cu = _bo(phien, dia_ban_id, bao_cao)
    if cu:
        nhat_ky.ghi(phien, ai, 'bo_danh_dau', 'ban_giao', truoc={'bao_cao': bao_cao, 'dong': [dong_so(b) for b in cu]}, dia_ban_id=dia_ban_id)
        dong_bo.phat(phien, 'sua', 'ban_giao', None, dia_ban_id, {'bao_cao': bao_cao, 'so_ho_so': len(cu), 'da_ban_giao': False})
    return len(cu)


def nhap_so(phien, dia_ban, dong, ghi_de=False):
    """Đưa sổ bàn giao đọc từ file xlsx (ban_giao.read_entries) vào CSDL → số dòng. Sổ trong CSDL đã có dòng: ghi_de=False → SystemExit;
    ghi_de=True → thay cả sổ. Giữ nguyên "Ghi lúc" và tên máy của từng dòng; cùng báo cáo + cùng hồ sơ lặp lại thì lấy dòng ghi sau."""
    config, _, _ = loi()
    _khoa_so(phien, dia_ban.id)
    co = phien.execute(select(func.count()).select_from(M.BanGiao).where(M.BanGiao.dia_ban_id == dia_ban.id)).scalar_one()
    if co and not ghi_de:
        raise SystemExit(f'Sổ bàn giao của {dia_ban.ma} trong CSDL đã có {co} dòng — không nhập đè. Muốn bỏ sổ trên máy chủ (kể cả phần '
                         'mọi người đã đánh dấu ở đó) và nhập lại từ file: thêm --ghi-de.')
    if co:
        phien.execute(delete(M.BanGiao).where(M.BanGiao.dia_ban_id == dia_ban.id))
    theo = {}
    for i, d in enumerate(sorted(dong, key=lambda d: d.get('luc') or ''), 1):
        khoa = config.dossier_code_key(d.get('ma') or '')
        if not khoa or not d.get('bao_cao'):
            continue
        try:
            ngay = date.fromisoformat(str(d.get('ngay') or '')[:10])
        except ValueError:
            raise SystemExit(f'Sổ bàn giao: hồ sơ {d.get("ma")} của báo cáo {d.get("bao_cao")} có "Ngày bàn giao" không đọc được '
                             f'("{d.get("ngay")}") — sửa trong file (yyyy-mm-dd) rồi nhập lại.') from None
        try:
            luc = datetime.fromisoformat(d['luc'])
            luc = luc.replace(tzinfo=GIO_VN) if luc.tzinfo is None else luc
        except (KeyError, ValueError):
            luc = None
        so_dong = int(d['dong']) if str(d.get('dong') or '').strip().isdigit() else None
        theo[(d['bao_cao'], khoa)] = {'dia_ban_id': dia_ban.id, 'bao_cao': d['bao_cao'], 'ma_ho_so': d['ma'], 'khoa_ma': khoa,
                                      'phien': d.get('phien') or '', 'thon': d.get('thon') or '', 'ngay': ngay,
                                      'ghi_chu': d.get('ghi_chu') or '', 'so_dong': so_dong, 'dau': d.get('dau') or '',
                                      'may': d.get('may') or '', **({'tao_luc': luc} if luc else {})}
    for gia_tri in theo.values():
        phien.add(M.BanGiao(**gia_tri))
    phien.flush()
    tom_tat = {'so_dong': len(theo), 'so_bao_cao': len({k[0] for k in theo}), 'ghi_de': bool(co)}
    nhat_ky.ghi(phien, None, 'nhap', 'ban_giao', truoc={'so_dong': co} if co else None, sau=tom_tat, dia_ban_id=dia_ban.id)
    dong_bo.phat(phien, 'nhap', 'ban_giao', None, dia_ban.id, tom_tat)
    return len(theo)
