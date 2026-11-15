"""Hồ sơ của phiên OCR trong CSDL (GĐ3): đưa thư mục ho_so/ của một phiên Bước 4 lên máy chủ (JSON máy đọc vào bảng ho_so, PDF vào kho
tệp), và dựng danh sách trang ảnh của một dòng rà soát như giao diện trên máy (ui/api/anh_ho_so.py): mọi trang GCN rồi GT, nhãn
`<loại> i/n`, góc xoay + văn bản OCR của trang lấy từ JSON hồ sơ, vị trí ô trên ảnh. Quy tắc dùng lại lõi: ui/core/image_viewer.py,
ui/core/images.py, ui/core/ra_soat.py."""

import json
from pathlib import Path

from sqlalchemy import delete, func, select

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS


def _loi_anh():
    RS.loi()                                   # thêm ui/ và scripts/ vào sys.path
    from core import image_viewer, images
    return image_viewer, images


# ------------------------------------------------------------------------------------------------------------ nhập hồ sơ của phiên
def nhap_ho_so_phien(phien, kho, dia_ban, ma_phien, thu_muc_dot):
    """Đưa mọi hồ sơ của dot/<mã phiên>/ho_so/ vào CSDL + kho tệp → {'them', 'sua', 'khong_doi', 'tep_moi', 'byte_moi', 'loi': [câu]}.
    Chạy lại được: hồ sơ không đổi thì không ghi gì, PDF đã có trong kho không chép lại; JSON đổi (OCR lại, tính thêm tọa độ ô) thì cập
    nhật và tăng phien_ban; file không còn trong thư mục thì gỡ khỏi hồ sơ. Hồ sơ chỉ có trên máy chủ (thư mục đã bị xóa) giữ nguyên.
    JSON hỏng / thiếu mã → ghi vào 'loi', các hồ sơ khác vẫn nhập. manifest.json + tong_ket.json của phiên (nếu có) vào phien_ocr."""
    _, review = RS.loi()
    _, images = _loi_anh()
    from ocr import ingest
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id, M.PhienOcr.ma == ma_phien)).scalar()
    if po is None:
        po = M.PhienOcr(dia_ban_id=dia_ban.id, ma=ma_phien)
        phien.add(po)
        phien.flush()
    for cot, ten in (('manifest', 'manifest.json'), ('tong_ket', 'tong_ket.json')):       # Bước 5 trên máy chủ cần hai file này của phiên
        try:
            noi_dung = review.sach_sau(json.loads((Path(thu_muc_dot) / ten).read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
        if isinstance(noi_dung, dict) and getattr(po, cot) != noi_dung:
            setattr(po, cot, noi_dung)
    co_san = {h.ma: h for h in phien.execute(select(M.HoSo).where(M.HoSo.phien_ocr_id == po.id)).scalars()}
    tep_theo_bam = {}
    kq = {'them': 0, 'sua': 0, 'khong_doi': 0, 'tep_moi': 0, 'byte_moi': 0, 'loi': []}
    da_gap = set()
    for jp in ingest.tim_json_ho_so(thu_muc_dot):
        try:
            noi_dung = json.loads(jp.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            kq['loi'].append(f'{jp.parent.name}: không đọc được {jp.name}')
            continue
        ma = str(noi_dung.get('ma_ho_so') or '').strip() if isinstance(noi_dung, dict) else ''
        if not ma or ma in da_gap:
            kq['loi'].append(f'{jp.parent.name}: {jp.name} ' + ('trùng mã hồ sơ với thư mục khác' if ma else 'không có mã hồ sơ'))
            continue
        da_gap.add(ma)
        noi_dung = review.sach_sau(noi_dung)                   # bỏ ký tự điều khiển (JSONB không nhận \u0000), như Bước 4 làm với bảng
        hs, doi = co_san.get(ma), False
        if hs is None:
            hs = M.HoSo(phien_ocr_id=po.id, ma=ma, ket_qua=noi_dung)
            phien.add(hs)
            phien.flush()
            kq['them'] += 1
            cu = {}
        else:
            if hs.ket_qua != noi_dung:
                hs.ket_qua, doi = noi_dung, True
            cu = {t.ten: t for t in phien.execute(select(M.HoSoTep).where(M.HoSoTep.ho_so_id == hs.id)).scalars()}
        for f in sorted(p for p in jp.parent.iterdir() if p.is_file() and p.suffix.lower() == '.pdf'):
            sha256, co, moi = kho.nhap(f)
            kq['tep_moi'] += moi
            kq['byte_moi'] += co if moi else 0
            tep_id = tep_theo_bam.get(sha256) or phien.execute(select(M.Tep.id).where(M.Tep.sha256 == sha256)).scalar()
            if tep_id is None:
                tep = M.Tep(sha256=sha256, co=co)
                phien.add(tep)
                phien.flush()
                tep_id = tep.id
            tep_theo_bam[sha256] = tep_id
            ht = cu.pop(f.name, None)
            if ht is None:
                phien.add(M.HoSoTep(ho_so_id=hs.id, ten=f.name, tep_id=tep_id, so_trang=images.so_trang(f)))
                doi = True
            elif ht.tep_id != tep_id:
                ht.tep_id, ht.so_trang, doi = tep_id, images.so_trang(f), True
        if cu:
            phien.execute(delete(M.HoSoTep).where(M.HoSoTep.id.in_([t.id for t in cu.values()])))
            doi = True
        if ma in co_san:
            if doi:
                hs.phien_ban, hs.sua_luc = hs.phien_ban + 1, func.now()
                kq['sua'] += 1
            else:
                kq['khong_doi'] += 1
    phien.flush()
    tom_tat = {'phien_ocr_id': po.id, 'phien': ma_phien, **{k: kq[k] for k in ('them', 'sua', 'khong_doi', 'tep_moi', 'byte_moi')},
               'so_loi': len(kq['loi'])}
    if kq['them'] or kq['sua']:
        nhat_ky.ghi(phien, None, 'nhap', 'ho_so_phien', po.id, sau=tom_tat, dia_ban_id=dia_ban.id)
        dong_bo.phat(phien, 'nhap', 'ho_so_phien', po.id, dia_ban.id, tom_tat)
    return kq


# ------------------------------------------------------------------------------------------------------------ trang ảnh của một dòng
def trang_dong(phien, bg, cung_ho_so):
    """Trang ảnh của dòng rà soát `bg` → (trang [{'kind', 'file', 'page', 'label', 'k', 'sha256', 'rotation', 'text', 'text_focus'}],
    nguon_o {cột: k}, khung_o {cột: {k, bbox}}). Tên file lấy từ ô File GCN / File GT của dòng (dòng tay thiếu → của dòng đầu cùng hồ sơ
    có ghi — ra_soat.file_anh), tra trong ho_so_tep của hồ sơ; file chưa đẩy lên máy chủ thì không có trang."""
    ra_soat, _ = RS.loi()
    image_viewer, images = _loi_anh()
    dong = RS.dong_tu_ban_ghi(bg)
    f_gcn, f_gt = ra_soat.file_anh(dong, [RS.dong_tu_ban_ghi(x) for x in cung_ho_so])
    hs = phien.execute(select(M.HoSo).where(M.HoSo.phien_ocr_id == bg.phien_ocr_id, M.HoSo.ma == bg.ma_ho_so)).scalar()
    if hs is None:
        return [], {}, {}
    tep = {ten: (so_trang, sha256) for ten, so_trang, sha256 in phien.execute(
        select(M.HoSoTep.ten, M.HoSoTep.so_trang, M.Tep.sha256).join(M.Tep, M.Tep.id == M.HoSoTep.tep_id).where(M.HoSoTep.ho_so_id == hs.id))}
    theo_trang = images.ho_so_pages(hs.ket_qua)
    trang = []
    for kind, gia_tri in (('gcn', f_gcn), ('gt', f_gt)):
        ds = [(f, n, tep[f][1]) for f in image_viewer.tach_file(gia_tri) if f in tep for n in range(1, tep[f][0] + 1)]
        ten = image_viewer.nhan_loai(dong, kind)
        for i, (f, n, sha256) in enumerate(ds, 1):
            t = theo_trang.get((f, n), {})
            trang.append({'kind': kind, 'file': f, 'page': n, 'label': f'{ten} {i}/{len(ds)}', 'k': f'{f}#{n}', 'sha256': sha256,
                          'rotation': t.get('rotation', 0), 'text': t.get('text', ''), 'text_focus': t.get('text_focus', '')})
    return trang, images.ho_so_nguon_o(hs.ket_qua).get(bg.ma_dong) or {}, images.ho_so_khung_o(hs.ket_qua).get(bg.ma_dong) or {}


def jpeg(kho, trang):
    """JPEG cạnh dài image_viewer.SIDE của một trang (mục của trang_dong), xoay sẵn theo góc của JSON hồ sơ. Nhớ trong tiến trình
    (images.jpeg_nho, 160 ảnh): tệp trong kho không bao giờ đổi nội dung nên khóa nhớ là đường dẫn theo sha256."""
    image_viewer, images = _loi_anh()
    return images.jpeg_nho(str(Path(kho.mo(trang['sha256']))), 0, trang['page'], trang['rotation'], image_viewer.SIDE)
