"""Hồ sơ quét chờ OCR trên máy chủ trung tâm (GĐ5, bảng ho_so_quet) — thay thư mục nguồn của Bước 4 trên máy:
dau_vao/ho_so_quet/<đơn vị>/ (hồ sơ GCN) và dau_vao/bieu_mau_da_ky/<thôn>/ (đơn ĐKĐĐ, `--loai ddk`). Mỗi dòng một file: đường dẫn
trong thư mục đơn vị (như trên máy) + tệp trong kho tệp (sha256).

- `day_len` (máy quản trị) và phần Tiếp nhận đưa file vào bằng `ghi` (thêm / thay theo đường dẫn).
- Máy thợ dựng lại thư mục đơn vị từ `doc` rồi chạy nguyên Bước 4. Bước 4 đổi thư mục nguồn (sắp hồ sơ vào thư mục <Mã>/, ghép ảnh
  thành PDF, dời ảnh đã ghép vào _anh_da_ghep/, đặt mã cho thư mục đơn) → máy thợ gửi phần khác nhau (bỏ / thêm), máy chủ áp bằng `ap_doi`:
  dòng bỏ chỉ xóa khi vẫn trỏ đúng tệp lúc máy thợ dựng (ai đó vừa thay file đó thì giữ), dòng thêm đã có thì thôi."""

from pathlib import PurePosixPath

from sqlalchemy import delete, select

from trung_tam import mo_hinh as M


def chuan_duong(duong):
    """Đường dẫn trong thư mục đơn vị → dạng chuẩn 'a/b.pdf'; đường dẫn tuyệt đối, có '..', rỗng → ValueError."""
    p = str(duong or '').replace('\\', '/').strip().strip('/')
    phan = [x for x in p.split('/') if x not in ('', '.')]
    if not phan or any(x == '..' or ':' in x for x in phan):
        raise ValueError(f'đường dẫn không hợp lệ: {duong!r}')
    return str(PurePosixPath(*phan))


def tep_id(phien, sha256, co):
    """id của tệp trong bảng `tep` (thêm dòng nếu chưa có) — tệp phải đã nằm trong kho tệp."""
    tid = phien.execute(select(M.Tep.id).where(M.Tep.sha256 == sha256)).scalar()
    if tid is None:
        t = M.Tep(sha256=sha256, co=co)
        phien.add(t)
        phien.flush()
        tid = t.id
    return tid


def doc(phien, dia_ban_id, loai, don_vi):
    """→ {đường dẫn: (sha256, số byte)} file của một đơn vị."""
    return {d: (s, c) for d, s, c in phien.execute(
        select(M.HoSoQuet.duong, M.Tep.sha256, M.Tep.co).join(M.Tep, M.Tep.id == M.HoSoQuet.tep_id)
        .where(M.HoSoQuet.dia_ban_id == dia_ban_id, M.HoSoQuet.loai == loai, M.HoSoQuet.don_vi == don_vi).order_by(M.HoSoQuet.duong))}


def cac_don_vi(phien, dia_ban_id):
    """→ [{loai, don_vi, so_tep, so_ho_so}] mọi đơn vị có file chờ của địa bàn."""
    dem = {}
    for loai, dv, duong in phien.execute(select(M.HoSoQuet.loai, M.HoSoQuet.don_vi, M.HoSoQuet.duong)
                                         .where(M.HoSoQuet.dia_ban_id == dia_ban_id)):
        d = dem.setdefault((loai, dv), {'so_tep': 0, 'ho_so': set()})
        d['so_tep'] += 1
        if '/' in duong:
            d['ho_so'].add(duong.split('/', 1)[0])
    return [{'loai': l, 'don_vi': dv, 'so_tep': d['so_tep'], 'so_ho_so': len(d['ho_so'])} for (l, dv), d in sorted(dem.items())]


def ghi(phien, dia_ban_id, loai, don_vi, cac_tep, nguoi_id=None, bo_khac=False):
    """Đưa file vào đơn vị: cac_tep [(đường dẫn, sha256, số byte)] — tệp đã nằm trong kho tệp. Cùng đường dẫn khác nội dung thì thay.
    bo_khac=True: đường dẫn đang có mà không nằm trong cac_tep thì gỡ (đẩy lại cả thư mục từ máy quản trị).
    → {'them', 'thay', 'giu', 'bo'}."""
    co = {h.duong: h for h in phien.execute(select(M.HoSoQuet).where(M.HoSoQuet.dia_ban_id == dia_ban_id, M.HoSoQuet.loai == loai,
                                                                    M.HoSoQuet.don_vi == don_vi)).scalars()}
    kq = {'them': 0, 'thay': 0, 'giu': 0, 'bo': 0}
    da = set()
    for duong, sha256, so_byte in cac_tep:
        duong = chuan_duong(duong)
        if duong in da:
            continue
        da.add(duong)
        tid = tep_id(phien, sha256, so_byte)
        h = co.get(duong)
        if h is None:
            phien.add(M.HoSoQuet(dia_ban_id=dia_ban_id, loai=loai, don_vi=don_vi, duong=duong, tep_id=tid, nguoi_tao_id=nguoi_id))
            kq['them'] += 1
        elif h.tep_id != tid:
            h.tep_id = tid
            kq['thay'] += 1
        else:
            kq['giu'] += 1
    if bo_khac:
        bo = [h.id for d, h in co.items() if d not in da]
        if bo:
            phien.execute(delete(M.HoSoQuet).where(M.HoSoQuet.id.in_(bo)))
            kq['bo'] = len(bo)
    phien.flush()
    return kq


def ap_doi(phien, dia_ban_id, loai, don_vi, bo, them, nguoi_id=None):
    """Áp thay đổi Bước 4 đã làm với thư mục nguồn trên máy thợ. bo: [(đường dẫn, sha256 lúc dựng)]; them: [(đường dẫn, sha256, số
    byte)] (tệp đã trong kho). Dòng bỏ chỉ xóa khi vẫn trỏ đúng tệp lúc dựng; đường dẫn thêm đã có (người khác vừa đưa lên) thì giữ bản
    đang có. → {'bo', 'them', 'giu_cua_nguoi_khac'}."""
    hien = {h.duong: h for h in phien.execute(
        select(M.HoSoQuet).where(M.HoSoQuet.dia_ban_id == dia_ban_id, M.HoSoQuet.loai == loai, M.HoSoQuet.don_vi == don_vi)
        .with_for_update()).scalars()}
    sha_cua = dict(phien.execute(select(M.Tep.id, M.Tep.sha256).where(M.Tep.id.in_([h.tep_id for h in hien.values()] or [0]))).all())
    kq = {'bo': 0, 'them': 0, 'giu_cua_nguoi_khac': 0}
    xoa = []
    for duong, sha256 in bo:
        h = hien.get(chuan_duong(duong))
        if h is None:
            continue
        if sha_cua.get(h.tep_id) == sha256:
            xoa.append(h.id)
            hien.pop(h.duong)
        else:
            kq['giu_cua_nguoi_khac'] += 1
    if xoa:
        phien.execute(delete(M.HoSoQuet).where(M.HoSoQuet.id.in_(xoa)))
        kq['bo'] = len(xoa)
    for duong, sha256, so_byte in them:
        duong = chuan_duong(duong)
        if duong in hien:
            if sha_cua.get(hien[duong].tep_id) != sha256:
                kq['giu_cua_nguoi_khac'] += 1
            continue
        h = M.HoSoQuet(dia_ban_id=dia_ban_id, loai=loai, don_vi=don_vi, duong=duong, tep_id=tep_id(phien, sha256, so_byte),
                       nguoi_tao_id=nguoi_id)
        phien.add(h)
        hien[duong] = h
        kq['them'] += 1
    phien.flush()
    return kq
