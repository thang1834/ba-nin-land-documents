"""Thư mục "Bá Nin — Dữ liệu" trên Drive tài khoản kho: tệp kho mang tên thật, xếp theo luồng công việc (người dùng chốt 22/11/2026, thay
thư mục "Bá Nin — xem theo hồ sơ" 18/11/2026 xếp theo bảng CSDL — docs/quan-tri-may-chu.md mục 3).

Kho tệp trên Drive (`<thư mục hệ thống>/kho_tep`, trung_tam/kho_drive.py) đặt tên tệp = sha256 nội dung; tên thật nằm trong CSDL. Thư mục
này chỉ chứa **lối tắt** (shortcut) mang tên thật trỏ vào tệp kho — không tốn dung lượng, không bao giờ chạm tệp trong kho — và các Google
Sheet cố định:

  <xã>/0. Bảng theo dõi/                                  Sheet Báo cáo công việc, Sổ theo dõi theo thôn, Danh sách phân loại
  <xã>/1. Đầu vào/Excel tổ dân phố/…                      tep_dia_ban dau_vao/excel/
                 /Bản đồ địa chính (.dgn)/<bộ>/…          tep_dia_ban dau_vao/ban_do/
                 /Scan GCN-GT/<thôn>/… , Scan đơn ĐKĐĐ/<thôn>/…   ho_so_quet loại gcn / ddk
  <xã>/2. Phân loại (Bước 1)/[<TDP>/]…                    PHAN_LOAI_DAT.xlsx, theo_thon/, theo_thon_cu/ của phiên Bước 1 mới nhất mỗi TDP
                                                          (tầng <TDP> chỉ khi xã có từ hai TDP)
  <xã>/3. Hồ sơ đã xử lý/GCN-GT/<thôn>/<mã>/…             ho_so_tep của phiên ocr_*
                        /Đơn ĐKĐĐ/<thôn>/<mã>/…           ho_so_tep của phiên ddk_* gộp don_dkdd chưa hủy (cùng tệp chỉ hiện một lần)
  <xã>/4. Báo cáo/Bước 5/<thôn>/… , Cả xã/… , Báo cáo ngày/…   bao_cao, tep_dia_ban bao_cao_ngay/
  <xã>/9. Lưu trữ/<đường dẫn>                             tep_dia_ban khác (kể cả _luu_tru_may/)

`python -m trung_tam.kho_drive muc-luc` (timer banin-muc-luc, 15 phút / lần) đưa cây trên Drive về đúng CSDL với ít lệnh ghi nhất: mục
đang có được dời / đổi tên thay vì bỏ rồi tạo lại (kể cả dời nguyên một thư mục), cái thiếu mới tạo, cái thừa vào thùng rác — luôn bỏ
SAU khi đã thêm / dời. Không nhớ gì giữa hai lượt: lượt nào cũng đọc cây đang có trên Drive rồi tính lại, nên đứt giữa chừng thì lượt sau
làm tiếp. Nhận ra mục: thuộc tính `banin_muc_luc` ('goc' = thư mục gốc, '1' = mục bên trong); thư mục theo (thư mục cha, `khuc` = sha1 tên
mà máy chủ đặt) nên người dùng đổi tên thư mục trên Drive thì máy chủ vẫn dùng thư mục đó, không tạo cái thứ hai; không thấy thì theo
nội dung (thư mục đang chứa phần lớn đúng các lối tắt cần có). Lối tắt theo (thư mục, tệp đích, tên). Tệp chưa lên Drive thì để lượt sau."""

import hashlib
import threading
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

TEN_GOC = 'Bá Nin — Dữ liệu'
TEN_GOC_CU = 'Bá Nin — xem theo hồ sơ'
THUOC_TINH = 'banin_muc_luc'
KHOA_BANG = 'banin_bang_theo_doi'               # thư mục "0. Bảng theo dõi" của địa bàn: thuộc tính này = id địa bàn
MIME_THU_MUC = 'application/vnd.google-apps.folder'
MIME_LOI_TAT = 'application/vnd.google-apps.shortcut'
MIME_SHEET = 'application/vnd.google-apps.spreadsheet'
META_GOC = {'name': TEN_GOC, 'mimeType': MIME_THU_MUC, 'properties': {THUOC_TINH: 'goc'}}
SO_LUONG = 6
LOI_TOI_DA = 20
_khoa_bang = threading.Lock()                  # ba loại Sheet của một xã đồng bộ ở ba luồng: chỉ một luồng tạo thư mục

BANG, DAU_VAO, PHAN_LOAI, XU_LY, BAO_CAO, LUU_TRU = ('0. Bảng theo dõi', '1. Đầu vào', '2. Phân loại (Bước 1)', '3. Hồ sơ đã xử lý',
                                                    '4. Báo cáo', '9. Lưu trữ')
GCN, DON = 'GCN-GT', 'Đơn ĐKĐĐ'

# order by: hai tệp khác nhau cùng một đường dẫn thì tệp nào mang đuôi " (2)" phải như nhau ở mọi lượt
_SQL = {
    'ho_so': """
        select d.ten_xa, d.id, p.ma, p.manifest ->> 'don_vi', p.tong_ket ->> 'don_vi', h.ma, x.ten, t.sha256 from ho_so_tep x
          join ho_so h on h.id = x.ho_so_id join phien_ocr p on p.id = h.phien_ocr_id join dia_ban d on d.id = p.dia_ban_id
          join tep t on t.id = x.tep_id order by x.id""",
    'quet': """
        select d.ten_xa, q.loai, q.don_vi, q.duong, t.sha256 from ho_so_quet q join dia_ban d on d.id = q.dia_ban_id
          join tep t on t.id = q.tep_id order by q.id""",
    'don': """
        select d.ten_xa, n.thon, n.ma, a.sha256, b.sha256 from don_dkdd n join dia_ban d on d.id = n.dia_ban_id
          left join tep a on a.id = n.tep_don_id left join tep b on b.id = n.tep_cccd_id where n.trang_thai <> 'huy' order by n.id""",
    'bao_cao': """
        select d.ten_xa, d.id, p.ma, p.manifest ->> 'don_vi', p.tong_ket ->> 'don_vi', b.ten, t.sha256 from bao_cao b
          join dia_ban d on d.id = b.dia_ban_id left join phien_ocr p on p.id = b.phien_ocr_id join tep t on t.id = b.tep_id order by b.id""",
    'dia_ban': """
        select d.ten_xa, d.id, f.duong, t.sha256 from tep_dia_ban f join dia_ban d on d.id = f.dia_ban_id join tep t on t.id = f.tep_id
         order by f.id""",
    # tên thôn đã biết của địa bàn (thôn đã khai, thôn của hồ sơ quét) — phiên thiếu đơn vị trong manifest / tổng kết thì dò theo đây
    'thon': """
        select dia_ban_id, ten from thon union select distinct dia_ban_id, don_vi from ho_so_quet order by 1, 2""",
    'phan_loai': 'select distinct dia_ban_id, phien, tdp from phan_loai_thua order by 1, 2, 3',
}


# ------------------------------------------------------------------------------------------------------------ cây theo CSDL
def _ten(s):
    """Một khúc đường dẫn trên Drive: bỏ khoảng trắng thừa; '/' '\\' trong tên không tách khúc."""
    s = ' '.join(unicodedata.normalize('NFC', str(s or '')).replace('/', '-').replace('\\', '-').split())
    return s or '_'


def _them(cay, duong, sha):
    """Thêm (đường dẫn → sha256); hai tệp khác nhau cùng một đường dẫn thì tệp sau mang đuôi " (2)", " (3)"…"""
    duong = tuple(_ten(k) for k in duong)
    goc, n = duong, 1
    while cay.get(duong, sha) != sha:
        n += 1
        ten = goc[-1]
        cham = ten.rfind('.')
        ten = f'{ten[:cham]} ({n}){ten[cham:]}' if cham > 0 else f'{ten} ({n})'
        duong = goc[:-1] + (ten,)
    cay[duong] = sha


def _phien_phan_loai(ket_noi):
    """{id địa bàn: {phiên Bước 1 mới nhất của một TDP: TDP}} (bảng phan_loai_thua)."""
    from sqlalchemy import text
    out = defaultdict(dict)
    for db_id, phien, tdp in ket_noi.execute(text(_SQL['phan_loai'])):
        if phien:
            out[db_id][phien] = tdp
    return out


def _cho_tep_dia_ban(duong, phien_b1, cfg):
    """Chỗ (các khúc sau tên xã) của một tệp cây tệp địa bàn; phien_b1: {phiên Bước 1 mới nhất: TDP} của xã."""
    if not any(k.startswith('_cu_') for k in duong):
        if duong[:2] == ['dau_vao', 'excel'] and len(duong) > 2:
            return DAU_VAO, 'Excel tổ dân phố', *duong[2:]
        if duong[:2] == ['dau_vao', 'ban_do'] and len(duong) > 2:
            return DAU_VAO, 'Bản đồ địa chính (.dgn)', *duong[2:]
        if duong[0] == 'dot' and len(duong) > 3 and duong[2] == 'phan_loai' and duong[1] in phien_b1 and (
                duong[3].lower().endswith('.xlsx') if len(duong) == 4 else duong[3] in (cfg.PHAN_LOAI_THEO_THON, cfg.PHAN_LOAI_THEO_THON_CU)):
            tang = (phien_b1[duong[1]] or duong[1],) if len(phien_b1) > 1 else ()
            return PHAN_LOAI, *tang, *duong[3:]
        if duong[0] == 'bao_cao_ngay' and len(duong) == 2 and duong[1].lower().endswith('.xlsx'):
            return BAO_CAO, 'Báo cáo ngày', duong[1]
    return LUU_TRU, *duong


def cay_mong_muon(ket_noi):
    """{(xã, nhóm, …, tên file): sha256} — mọi tệp kho có tên thật trong CSDL."""
    from sqlalchemy import text

    from trung_tam import so_sach as SS
    cfg, _, _ = SS.loi()
    cay = {}

    cac_thon = defaultdict(list)
    for db_id, ten in ket_noi.execute(text(_SQL['thon'])):
        cac_thon[db_id].append(ten)
    nho = {}

    def thon_cua(db_id, phien, *don_vi):
        """Thôn của phiên: đơn vị ghi trong manifest / tổng kết; không có thì thôn đã biết cho ra đúng mã phiên; không nữa thì mã phiên."""
        if (db_id, phien) not in nho:
            dv = next((cfg.ten_don_vi(d) for d in don_vi if d and d.strip()), '')
            if not dv:
                ma_cua = cfg.phien_ddk_cua if phien.startswith(cfg.PHIEN_DDK_TIEN_TO) else cfg.phien_ocr_cua
                dv = next((t for t in cac_thon[db_id] if not cfg.loi_don_vi(t) and ma_cua(t) == phien), phien)
            nho[db_id, phien] = dv
        return nho[db_id, phien]

    da_co, ho_so_cua, ten_ma = defaultdict(set), {}, {}      # đơn ĐKĐĐ: {(xã, khóa mã): {sha}}, {(xã, sha): (xã, khóa mã)}, tên thư mục
    for xa, db_id, phien, dv, dv2, ma, ten, sha in ket_noi.execute(text(_SQL['ho_so'])):
        thon = thon_cua(db_id, phien, dv, dv2)
        if phien.startswith(cfg.PHIEN_DDK_TIEN_TO):
            k = (xa, cfg.khoa_ma_ho_so(ma))
            if sha in da_co[k]:
                continue
            da_co[k].add(sha)
            ho_so_cua[xa, sha] = k
            _them(cay, (xa, XU_LY, DON, thon, ten_ma.setdefault((k, thon), ma), ten), sha)
        else:
            _them(cay, (xa, XU_LY, GCN, thon, ma, ten), sha)
    for xa, thon, ma, don, cccd in ket_noi.execute(text(_SQL['don'])):
        k = (xa, cfg.khoa_ma_ho_so(ma))
        hien = da_co[k] | da_co.get(ho_so_cua.get((xa, don)), set())      # hồ sơ cùng mã, hay hồ sơ mã khác mang đúng tệp đơn này
        for sha, duoi in ((don, 'GCN'), (cccd, 'GT')):
            if sha and sha not in hien:
                da_co[k].add(sha)
                _them(cay, (xa, XU_LY, DON, thon, ten_ma.setdefault((k, cfg.ten_don_vi(thon)), ma), f'{ma} - {duoi}.pdf'), sha)
    for xa, loai, don_vi, duong, sha in ket_noi.execute(text(_SQL['quet'])):
        _them(cay, (xa, DAU_VAO, 'Scan GCN-GT' if loai == 'gcn' else 'Scan đơn ĐKĐĐ', don_vi, *duong.split('/')), sha)
    for xa, db_id, phien, dv, dv2, ten, sha in ket_noi.execute(text(_SQL['bao_cao'])):
        _them(cay, (xa, BAO_CAO, *(('Bước 5', thon_cua(db_id, phien, dv, dv2)) if phien else ('Cả xã',)), ten), sha)
    phien_b1 = _phien_phan_loai(ket_noi)
    for xa, db_id, duong, sha in ket_noi.execute(text(_SQL['dia_ban'])):
        _them(cay, (xa, *_cho_tep_dia_ban(duong.split('/'), phien_b1.get(db_id, {}), cfg)), sha)
    return cay


def sheet_mong_muon(ket_noi):
    """Chỗ và tên của các Google Sheet cố định theo CSDL: {'xa': {id địa bàn: tên xã}, 'ten': {(khóa thuộc tính, id địa bàn): (tên đúng,
    {mọi tên máy chủ từng đặt})}} — 'ten' chỉ có Sheet Danh sách phân loại (tên đổi theo số TDP)."""
    from sqlalchemy import text

    from trung_tam import phan_loai_sheet as PLS
    xa = dict(tuple(r) for r in ket_noi.execute(text('select id, ten_xa from dia_ban')))
    phien_b1, ten = _phien_phan_loai(ket_noi), {}
    phien = {(d, p) for d, tdp in phien_b1.items() for p in tdp}
    phien |= {(d, p) for d, p in ket_noi.execute(text("select distinct dia_ban_id, split_part(duong, '/', 2) from tep_dia_ban "
                                                      "where duong like 'dot/%/phan_loai/%'"))}
    for d, p in phien:
        tdp, goc = phien_b1.get(d, {}), PLS.ten(xa[d])
        ten[PLS.khoa(p), d] = (PLS.ten(xa[d], p, tdp), {goc, f'{goc} — {p}', *(f'{goc} — {t}' for t in tdp.values())})
    return {'xa': xa, 'ten': ten}


# ------------------------------------------------------------------------------------------------------------ cây trên Drive
def khuc(ten):
    return hashlib.sha1(ten.encode('utf-8'), usedforsecurity=False).hexdigest()  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def _cha(f):
    return (f.get('parents') or (None,))[0]


def khuc_cua(f, goc):
    """Dấu của tên máy chủ đặt cho thư mục f (người dùng đổi tên thư mục thì dấu không đổi). Thư mục tạo trước 22/11/2026 không có `khuc`:
    thư mục xã có `khoa` (sha1 đường dẫn = sha1 tên xã), thư mục sâu hơn lấy theo tên đang có."""
    p = f.get('properties') or {}
    return p.get('khuc') or (p.get('khoa') if _cha(f) == goc else None) or khuc(f['name'])


def _tim_goc(dr):
    """Thư mục gốc {id, name} nhận ra bằng thuộc tính (không theo tên — người dùng đổi tên được), hoặc None."""
    co = dr.files_list(f"mimeType = '{MIME_THU_MUC}' and trashed = false and properties has {{ key='{THUOC_TINH}' and value='goc' }}",
                       fields='id,name', order_by='createdTime')
    return co[0] if co else None


def _meta_thu_muc(ten, cha, them=None):
    return {'name': ten, 'mimeType': MIME_THU_MUC, 'parents': [cha], 'properties': {THUOC_TINH: '1', 'khuc': khuc(ten), **(them or {})}}


def thu_muc_bang(dr, dia_ban_id, ten_xa):
    """id thư mục "0. Bảng theo dõi" của địa bàn (chỗ của các Google Sheet cố định); chưa có thì tạo, cả thư mục gốc / xã còn thiếu."""
    with _khoa_bang:
        co = dr.files_list(f"mimeType = '{MIME_THU_MUC}' and trashed = false and properties has "
                           f"{{ key='{KHOA_BANG}' and value='{int(dia_ban_id)}' }}", fields='id', order_by='createdTime')
        if co:
            return co[0]['id']
        g = _tim_goc(dr)
        goc = cha = g['id'] if g else dr.tao(META_GOC, fields='id')['id']
        for ten, them in ((_ten(ten_xa), None), (BANG, {KHOA_BANG: str(int(dia_ban_id))})):
            con = dr.files_list(f"'{cha}' in parents and mimeType = '{MIME_THU_MUC}' and trashed = false and properties has "
                                f"{{ key='{THUOC_TINH}' and value='1' }}", fields='id,name,parents,properties', order_by='createdTime')
            con = [f for f in con if khuc_cua(f, goc) == khuc(ten)]
            cha = con[0]['id'] if con else dr.tao(_meta_thu_muc(ten, cha, them), fields='id')['id']
        return cha


def _cac_sheet(dr, sheet, duoc_doi):
    """[(Sheet, id địa bàn | None, tên mới | None)] mọi Google Sheet token này tạo. Sheet cố định đang nằm ở thư mục cũ / trong cây này
    (duoc_doi: id thư mục) thì dời về Bảng theo dõi của địa bàn; Sheet khác, hay người dùng đã đưa sang thư mục khác thì để yên chỗ đó
    (None) — vẫn kể ra để không bao giờ bỏ thư mục đang chứa một Sheet."""
    from trung_tam import bao_cao_drive as BCD
    from trung_tam import so_theo_doi_sheet as STS
    out = []
    for f in dr.files_list(f"mimeType = '{MIME_SHEET}' and trashed = false", fields='id,name,parents,properties', order_by='createdTime'):
        k, v = next(((k, v) for k, v in (f.get('properties') or {}).items() if v.isdigit() and (
            k in (BCD.KHOA_DIA_BAN, STS.KHOA_DIA_BAN) or k.startswith('banin_pl_'))), ('', '0'))
        db = int(v) if int(v) in sheet['xa'] else None
        dung, tu_dat = sheet['ten'].get((k, db), (None, ()))
        out.append((f, db if _cha(f) is None or _cha(f) in duoc_doi else None, dung if f['name'] in tu_dat and f['name'] != dung else None))
    return out


# ------------------------------------------------------------------------------------------------------------ đồng bộ
def _ghep_thu_muc(goc, tm, loi_tat, la_mong_muon, can_tm):
    """Thư mục đang có dùng cho từng thư mục cần có → {đường dẫn: id} (đường dẫn không có trong kết quả = phải tạo).
    la_mong_muon: [(đường dẫn thư mục, tên, id đích)] mọi lối tắt (và Sheet) cần có; loi_tat: [(id thư mục, tên, id đích)] đang có.
    Đi từ gốc theo (thư mục cha, khuc); thư mục còn thiếu thì lấy thư mục chưa dùng đang chứa từ một nửa trở lên là đúng các lối tắt cần có
    (cùng đường dẫn bên trong) — nhờ vậy đổi tên / dời cả nhánh chỉ là một lệnh."""
    khuc_tm = {i: khuc_cua(f, goc) for i, f in tm.items()}
    con_co, con_can = defaultdict(list), defaultdict(list)
    for i, f in tm.items():
        con_co[_cha(f), khuc_tm[i]].append(i)
    for d in can_tm:
        con_can[d[:-1]].append(d)

    theo_dich, co_trong = defaultdict(list), Counter()
    for cha, ten, dich in loi_tat:
        theo_dich[dich, ten].append(cha)
        da_qua = set()
        while cha in tm and cha not in da_qua:
            da_qua.add(cha)
            co_trong[cha] += 1
            cha = _cha(tm[cha])
    phieu = Counter()
    for d, ten, dich in la_mong_muon:
        for e in theo_dich.get((dich, ten), ()):
            dd = d
            while dd and e in tm:
                phieu[dd, e] += 1
                if khuc(dd[-1]) != khuc_tm[e]:
                    break
                dd, e = dd[:-1], _cha(tm[e])

    gan, dung = {(): goc}, set()

    def di_xuong(d):
        cho = [d]
        while cho:
            p = cho.pop()
            for c in con_can.get(p, ()):
                i = None if c in gan else next((i for i in con_co.get((gan[p], khuc(c[-1])), ()) if i not in dung), None)
                if i:
                    gan[c] = i
                    dung.add(i)
                    cho.append(c)

    di_xuong(())
    theo_sau = defaultdict(list)
    for (d, e), n in phieu.items():
        if n * 2 >= co_trong[e]:
            theo_sau[len(d)].append((-n, d, e))
    for sau in sorted(theo_sau):
        for _, d, e in sorted(theo_sau[sau]):
            if d not in gan and e not in dung:
                gan[d] = e
                dung.add(e)
                di_xuong(d)
    return gan


def dong_bo_muc_luc(tao_dr, kho, cay, sheet=None, so_luong=SO_LUONG, thu=False):
    """Đưa thư mục "Bá Nin — Dữ liệu" về đúng `cay` (cay_mong_muon) và các Sheet cố định về chỗ của `sheet` (sheet_mong_muon) → dict số
    liệu. kho: KhoTep (id file Drive của từng sha256 qua dấu). thu: chỉ đếm, không ghi gì lên Drive."""
    dr = tao_dr()
    dich = {duong: fid for duong, fid in ((d, kho.id_drive(sha)) for d, sha in cay.items()) if fid}
    kq = {'muc': len(cay), 'chua_len_drive': len(cay) - len(dich), 'thu_muc_moi': 0, 'loi_tat_moi': 0, 'thu_muc_doi': 0, 'loi_tat_doi': 0,
          'sheet_doi': 0, 'bo_vao_thung_rac': 0, 'lenh_ghi': 0, 'loi': []}
    if thu:
        kq['thu'] = True
    if cay and not dich:                         # máy chủ vừa dựng lại chưa danh-dau-lai: đừng bỏ cả cây vào thùng rác
        kq['loi'].append('chưa tệp nào có dấu đã lên Drive (dựng lại máy chủ thì chạy danh-dau-lai trước) — không đổi gì')
        return kq

    # ---- đang có gì
    g = _tim_goc(dr)
    goc = goc_cu = g['id'] if g else None
    co = dr.files_list(f"properties has {{ key='{THUOC_TINH}' and value='1' }} and trashed = false",
                       fields='id,name,mimeType,parents,properties,shortcutDetails', order_by='createdTime')
    tm = {f['id']: f for f in co if f.get('mimeType') == MIME_THU_MUC}
    lt = {f['id']: f for f in co if f.get('mimeType') == MIME_LOI_TAT}
    from trung_tam import bao_cao_drive as BCD
    tm_cu = [f['id'] for f in dr.files_list(f"mimeType = '{MIME_THU_MUC}' and trashed = false and properties has "
                                            f"{{ key='{BCD.KHOA_THU_MUC}' and value='1' }}", fields='id')] if sheet else []
    cac_sheet = _cac_sheet(dr, sheet, {goc, *tm, *tm_cu}) if sheet else []

    # ---- cần có gì, dùng lại thư mục nào
    def cho_sheet(db):
        return _ten(sheet['xa'][db]), BANG
    bang = {cho_sheet(db): db for _, db, _ in cac_sheet if db is not None}
    can_tm = {d[:i] for d in dich for i in range(1, len(d))} | {d[:i] for d in bang for i in (1, 2)}
    can_tm = sorted(can_tm, key=lambda d: (len(d), d))
    cha_that = {f['id']: _cha(f) for f in (*co, *(s[0] for s in cac_sheet))}      # thư mục cha lúc này (đổi theo từng lệnh dời đã xong)

    def dich_cua(f):
        return (f.get('shortcutDetails') or {}).get('targetId')
    gan = _ghep_thu_muc(goc, tm, [(_cha(f), f['name'], dich_cua(f)) for f in lt.values()] + [(_cha(f), '', f['id']) for f, _, _ in cac_sheet],
                        [(d[:-1], d[-1], fid) for d, fid in dich.items()]
                        + [(cho_sheet(db), '', f['id']) for f, db, _ in cac_sheet if db is not None], can_tm)

    # ---- ghi
    rieng, khoa_dem = threading.local(), threading.Lock()

    def ghi(ham, *a, **kw):
        """Một lệnh ghi Drive (thu: không gọi) — mỗi luồng một phiên HTTP."""
        with khoa_dem:
            kq['lenh_ghi'] += 1
        if thu:
            return {'id': object()}
        if not hasattr(rieng, 'dr'):
            rieng.dr = tao_dr()
        return getattr(rieng.dr, ham)(*a, **kw)

    def doi(f, cha, meta):
        """Dời (đổi thư mục cha) và / hoặc đổi tên tại chỗ — giữ ID, quyền, nội dung."""
        bo_cha = [p for p in f.get('parents') or () if p != cha]
        ghi('sua', f['id'], meta, add_parents=None if cha in (f.get('parents') or ()) else cha, remove_parents=','.join(bo_cha) or None,
            fields='id')
        cha_that[f['id']] = cha

    def chay(ham, viec):
        """ham trên từng việc, so_luong luồng → các kết quả khác None; lỗi ghi vào kq['loi'], việc khác vẫn chạy."""
        def mot(v):
            try:
                return ham(v)
            except Exception as e:
                with khoa_dem:
                    if len(kq['loi']) < LOI_TOI_DA:
                        kq['loi'].append(f'{type(e).__name__}: {e}')
                return None
        with ThreadPoolExecutor(so_luong) as ex:
            return [x for x in ex.map(mot, viec) if x is not None]

    if goc is None:
        goc = ghi('tao', META_GOC, fields='id')['id']
    elif g['name'] == TEN_GOC_CU:
        ghi('sua', goc, {'name': TEN_GOC}, fields='id')

    thu_muc = {(): goc}                          # thư mục: từng tầng một (thư mục cha phải có, đúng chỗ trước)

    def mot_tm(d):
        cha, i = thu_muc[d[:-1]], gan.get(d)
        them = {KHOA_BANG: str(bang[d])} if d in bang else {}
        if i is None:
            return d, ghi('tao', _meta_thu_muc(d[-1], cha, them), fields='id')['id'], 'thu_muc_moi'
        f = tm[i]
        khac_ten = khuc_cua(f, goc_cu) != khuc(d[-1])
        thieu = any((f.get('properties') or {}).get(k) != v for k, v in them.items())
        if cha_that[i] == cha and not khac_ten and not thieu:
            return d, i, None
        doi(f, cha, {**({'name': d[-1]} if khac_ten else {}), 'properties': {'khuc': khuc(d[-1]), **them}})
        return d, i, 'thu_muc_doi'

    for sau in sorted({len(d) for d in can_tm}):
        for d, i, loai in chay(mot_tm, [d for d in can_tm if len(d) == sau and d[:-1] in thu_muc]):
            thu_muc[d] = i
            if loai:
                kq[loai] += 1

    # lối tắt: đúng chỗ sẵn → cùng thư mục khác tên → nằm chỗ khác mà không còn cần ở đó (cùng tên trước) → tạo mới
    con_lai, viec, cho = dict(lt), [], list(dich.items())
    for lan, k in enumerate((lambda c, d, t: (c, d, t), lambda c, d, t: (c, d), lambda c, d, t: (d, t), lambda c, d, t: d)):
        theo, sau = defaultdict(list), []
        for i, f in con_lai.items():
            theo[k(_cha(f), dich_cua(f), f['name'])].append(i)
        for duong, fid in cho:
            ds = theo.get(k(gan.get(duong[:-1], duong), fid, duong[-1]))
            if not ds:
                sau.append((duong, fid))
                continue
            f = con_lai.pop(ds.pop(0))
            if lan:
                viec.append((duong, fid, f))
        cho = sau
    viec += [(duong, fid, None) for duong, fid in cho]

    def mot_lt(v):
        duong, fid, f = v
        cha = thu_muc.get(duong[:-1])
        if cha is None:                          # thư mục chưa tạo được lượt này
            return None
        if f is not None:
            doi(f, cha, {'name': duong[-1]} if f['name'] != duong[-1] else {})
            return 'loi_tat_doi'
        ghi('tao', {'name': duong[-1], 'mimeType': MIME_LOI_TAT, 'parents': [cha], 'shortcutDetails': {'targetId': fid},
                    'properties': {THUOC_TINH: '1'}}, fields='id')
        return 'loi_tat_moi'

    # Sheet cố định: chỉ đổi thư mục cha / tên — link, quyền, thuộc tính giữ nguyên
    def mot_sheet(v):
        f, db, ten = v
        cha = cha_that[f['id']] if db is None else thu_muc.get(cho_sheet(db))
        if cha is None or (cha_that[f['id']] == cha and not ten):
            return None
        doi(f, cha, {'name': ten} if ten else {})
        return 'sheet_doi'

    for loai, n in Counter(chay(mot_lt, viec) + chay(mot_sheet, cac_sheet)).items():
        kq[loai] += n

    # bỏ: thư mục / lối tắt không còn cần. Thư mục còn thứ phải giữ bên trong (Sheet, mục chưa dời được) thì để lại.
    giu = set()
    for i in (*gan.values(), *(i for i in lt if i not in con_lai), *(f['id'] for f, _, _ in cac_sheet)):
        while i is not None and i not in giu:
            giu.add(i)
            i = cha_that.get(i)
    bo_tm = {i for i in tm if i not in giu}
    bo_lt = set(con_lai)
    bo = [i for i in (*bo_lt, *bo_tm) if cha_that[i] not in bo_tm]       # thư mục vào thùng rác là mọi thứ bên trong theo nó

    def mot_bo(i):
        ghi('vao_thung_rac', i)
        return i

    da_bo = set(chay(mot_bo, sorted(bo)))
    for i in bo_tm | bo_lt:
        k = i
        while k is not None and k not in da_bo:
            k = cha_that[k] if cha_that[k] in bo_tm else None
        kq['bo_vao_thung_rac'] += k is not None
    # thư mục "Bá Nin — báo cáo công việc" cũ để lại cho người dùng tự bỏ: file người dùng tự thả vào đó máy chủ không thấy (drive.file)
    return kq
