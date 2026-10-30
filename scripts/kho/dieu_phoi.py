"""
Nhiều máy cùng một phiên OCR (Bước 4 ba pha — kế hoạch §7). Drive là sự thật: dấu hoàn tất ho_so/<Mã>/_xong.json quyết định mỗi
hồ sơ có đúng MỘT kết quả; khóa thuê theo hồ sơ (<địa bàn>:phien_<mã>_hs_<Mã>) chỉ để các máy đỡ làm trùng.

  4A tiếp nhận   một máy, khóa phiên OCR (4_ocr_processor --che-do tiep-nhan qua bộ chạy): ingest → ho_so/<Mã>/*.pdf +
                 manifest.json lên kho, khung bảng rà soát chưa có dòng
  4B nhận việc   mọi máy (vong_nhan_viec): hồ sơ chưa có dấu, thử theo thứ tự băm (máy, Mã) để các máy tỏa ra. Mỗi hồ sơ: giành
                 khóa → kéo PDF của hồ sơ → OCR → _tk.json (thống kê, giờ, máy, người, engine) → đẩy vào _tam/<Mã>__<mã ngẫu nhiên>/
                 (tên ngẫu nhiên nên tạo thẳng, không chờ chỉ mục, file không dò; kiểm sha256) → ghi dấu. Dấu sớm nhất thắng (tạo, chờ chỉ mục, liệt kê — như khóa): thắng thì dời file vào
                 ho_so/<Mã>/, thêm dòng <Mã>#… vào bảng rà soát (bỏ ID đã có), đánh dấu hoan_tat; thua thì dời _tam sang _xung_dot/
  4C tổng hợp    tất định, chỉ từ Drive (tong_hop, khóa phiên OCR): làm nốt dấu chưa hoan_tat, thêm dòng còn thiếu (một lượt ghi),
                 dời _tam mồ côi (không dấu nào trỏ tới, hồ sơ không còn khóa sống) sang _xung_dot/, dựng tong_ket.json từ các
                 _tk.json; còn hồ sơ chưa xong thì từ chối trừ khi cho_phep_thieu

Ngoài ba pha: tom_tat (tiến độ Bước 4 của phiên cho bảng TRANG_THAI, tinh_trang) và chuyen_ket_qua_cu (--ghi-de trên kho: dời kết
quả cũ vào _cu_<giờ>/ bằng di chuyển Drive, từ chối khi còn máy đang OCR hồ sơ của phiên).

Sự cố: máy treo khi OCR → khóa hết hạn sau 10 phút, máy khác nhận; treo sau khi tải lên mà chưa ghi dấu → _tam mồ côi, 4C dời đi;
treo sau khi ghi dấu → 4C làm nốt (lũy đẳng); mất khóa vì máy ngủ vẫn thử ghi dấu — dấu quyết định, kết quả thừa vào _xung_dot/,
không trộn, không mất. Không bảo đảm tuyệt đối khi hai máy cùng làm một hồ sơ (khóa hết hạn đúng lúc đó) VÀ chỉ mục tìm kiếm của
Drive chậm quá thời gian chờ — tong_hop báo ID dòng trùng trên bảng nếu có.
"""

import hashlib
import json
import secrets
import shutil
import threading
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from kho import dinh_danh as dd, dung_luong, khoa, kieu
from kho.bang import BangRef
from kho.drive_rest import sha256_tep
from kho.loi import KhoDangGiu, KhoKhongCo, KhoKhongCoQuyen, KhoLoi, KhoXungDot
from ocr import ingest, review

DAU = '_xong.json'          # dấu hoàn tất của một hồ sơ (commit)
TK = '_tk.json'             # thống kê OCR của hồ sơ (cộng lại thành tong_ket.json)
HT = 'ht'                   # thuộc tính của dấu khi đã hoan_tat ('1'): bảng điều phối biết qua truy vấn, khỏi tải nội dung dấu
CHO_HOAN_TAT = 24           # tổng hợp: số lượt chờ máy khác đang hoàn tất hồ sơ vừa OCR xong (dấu có, chưa hoan_tat, khóa còn sống)
NGHI_HOAN_TAT = 5           # giây mỗi lượt


@dataclass(frozen=True)
class Phien:
    """Đường dẫn và tên khóa của một phiên OCR trên kho."""
    dia_ban: str
    ma: str

    @property
    def goc(self):
        return f'{self.dia_ban}/dot/{self.ma}'

    @property
    def khoa_phien(self):
        return f'{self.dia_ban}:phien_{self.ma}_ocr'

    def thu_muc(self, ma_hs):
        return f'{self.goc}/ho_so/{ingest.ten_thu_muc_ho_so(ma_hs)}'

    def dau(self, ma_hs):
        return f'{self.thu_muc(ma_hs)}/{DAU}'

    def khoa_hs(self, ma_hs):
        return f'{self.dia_ban}:phien_{self.ma}_hs_{ma_hs}'


def _luc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _json(x):
    return json.dumps(x, ensure_ascii=False, indent=1, default=str).encode('utf-8')


def _doc_id(k, file_id):
    """JSON của file kho đã biết ID — một lời gọi, không dò lại đường dẫn."""
    return json.loads(k.dr.doc_noi_dung(file_id))


def _in(s):
    print(s, flush=True)


def _so_dong(r):
    """'HS1#12' → 12: sắp dòng theo (Mã, n) như Bước 4 một máy."""
    n = str(r.get('_id') or '').rsplit('#', 1)[-1]
    return int(n) if n.isdigit() else 0


def _entries(m):
    return [ingest.ManifestEntry(**{x: v for x, v in e.items() if x in ingest.ManifestEntry.__dataclass_fields__}) for e in m['files']]


def doc_manifest(k, ph):
    """manifest.json của phiên trên kho → (manifest, entries, groups). Phiên chưa tiếp nhận → KhoLoi."""
    p = f'{ph.goc}/manifest.json'
    if k.thong_tin(p) is None:
        raise KhoLoi(f'Phiên {ph.ma} chưa tiếp nhận trên kho (không có {p}) — chạy Bước 4 --che-do tiep-nhan trước')
    m = json.loads(k.doc_bytes(p))
    entries = _entries(m)
    return m, entries, ingest.group_by_ho_so(entries)


def bang_ra_soat(k, ph):
    """BangRef của bảng rà soát dot/<mã>/ra_soat (khung do 4A tạo)."""
    t = k.thong_tin(f'{ph.goc}/ra_soat.xlsx')
    if t is None or t.kieu != dd.SHEET:
        raise KhoLoi(f'Phiên {ph.ma} chưa có bảng rà soát Google Sheet trên kho — chạy Bước 4 --che-do tiep-nhan trước')
    return BangRef(t.id, review.SHEET)


def cac_dau(k, ph, groups):
    """{Mã: [file dấu xếp theo (createdTime, id)]} của phiên — một lượt liệt kê ho_so/ + một truy vấn thuộc tính (gn, gd)."""
    ten_ma = {dd.ten(ph.thu_muc(m)): m for m in groups}
    id_ma = {x.id: ten_ma[dd.ten(x.duong_dan)] for x in k.liet_ke(f'{ph.goc}/ho_so')
             if x.kieu == dd.THU_MUC and dd.ten(x.duong_dan) in ten_ma}
    if not id_ma:
        return {}
    q = (f"properties has {{ key='gn' and value='{DAU}' }} and properties has {{ key='gd' and value='{dd.thoat_truy_van(ph.ma)}' }}"
         ' and trashed = false')
    out = {}
    for f in k.dr.files_list(q):                           # dấu của phiên cùng mã ở địa bàn khác: cha không thuộc id_ma, bỏ
        ma = next((id_ma[p] for p in f.get('parents') or [] if p in id_ma), None)
        if ma is not None:
            out.setdefault(ma, []).append(f)
    return {m: sorted(ds, key=lambda f: (f.get('createdTime') or '', f['id'])) for m, ds in out.items()}


def ung_vien(groups, da_co, may):
    """Hồ sơ chưa có dấu, theo thứ tự băm (máy, Mã): mỗi máy đi một thứ tự riêng nên ít khi giành cùng hồ sơ."""
    return sorted((m for m in groups if m not in da_co), key=lambda m: hashlib.sha256(f'{may}|{m}'.encode('utf-8')).hexdigest())


def ghi_dau(k, ph, ma, dau, cho=None, ngu=time.sleep):
    """Ghi dấu hoàn tất của hồ sơ → TepKho dấu nếu thắng, None nếu thua. Đã thấy dấu của máy khác → thua ngay; tạo được thì chờ chỉ
    mục rồi liệt kê: dấu sớm nhất thắng, thua thì bỏ dấu của mình vào thùng rác."""
    p = ph.dau(ma)
    try:
        t = k.ghi_bytes(p, _json(dau), neu_phien_ban='moi')
    except KhoXungDot:
        return None
    cho = khoa.CHO_CHI_MUC if cho is None else cho
    if cho:
        ngu(cho)
    ds = k.dr.files_list(dd.truy_van_theo_gp(k.thong_tin(ph.thu_muc(ma)).id, p))
    if t.id not in {f['id'] for f in ds}:                  # chỉ mục chưa kịp có dấu của mình: vẫn tính nó
        ds.append({'id': t.id, 'createdTime': t.tao_luc})
    if dd.chon_ban_chinh(ds)[0]['id'] == t.id:
        return t
    try:
        k.dr.vao_thung_rac(t.id)
    except KhoKhongCoQuyen:
        pass                                                # job khác cùng Gmail vừa đề nghị, kho đã nhận dấu thua: để nguyên
    return None


def _dat_ket_qua(k, ph, ma, dau):
    """Dời file của dấu thắng từ _tam vào ho_so/<Mã>/ — lũy đẳng: file đã ở đích thì thôi (máy khác vừa dời, lần trước bị ngắt giữa
    chừng); _tam bị tổng hợp dời sang _xung_dot/ (máy mất khóa vẫn ghi được dấu) thì lấy từ đó. Kiểm sha256 với dấu, bỏ _tam rỗng."""
    dich, can = ph.thu_muc(ma), set(dau['files'])
    co = {}
    for nguon in (dau['tam'], f'{ph.goc}/_xung_dot/{dd.ten(dau["tam"])}'):
        co.update(k.don_vao(nguon, dich, ten=can - set(co)))
        if len(co) == len(can):
            break
    lech = sorted(t for t, sha in dau['files'].items() if t not in co or (co[t].sha256 or '').lower() != str(sha).lower())
    if lech:
        raise KhoLoi(f'{dich}: {", ".join(lech[:5])} không có hoặc khác nội dung so với dấu hoàn tất — kiểm tay {dau["tam"]}')
    try:
        if not k.liet_ke(dau['tam']):
            k.vao_thung_rac(dau['tam'])
    except (KhoKhongCo, KhoKhongCoQuyen):
        pass                                                # đã dọn, hoặc _tam của người khác (tổng hợp làm nốt): để nguyên


def _danh_dau_xong(k, p, dau):
    """Ghi hoan_tat vào dấu ở p — lũy đẳng: máy nào làm nốt cũng ghi cùng nội dung (chỉ thêm hoan_tat). Không kiểm phiên bản: Drive
    tự tăng version vài giây sau khi tạo file dù không ai sửa (chạy thật 26/10/2026), kiểm thì báo trùng giả. → nội dung dấu."""
    if dau.get('hoan_tat'):
        return dau
    moi = {**dau, 'hoan_tat': True, 'hoan_tat_luc': _luc(), 'hoan_tat_may': k.ai.may}
    k.ghi_bytes(p, _json(moi), thuoc_tinh={HT: '1'})
    return moi


def doc_dong(hs, ma):
    """Dòng người–thửa từ JSON hồ sơ (ngày về date như lúc OCR, ID như Bước 4 một máy)."""
    rows = hs.get('rows') or []
    for n, r in enumerate(rows, 1):
        r.setdefault('_id', f'{ma}#{n}')
    return review.khoi_phuc_ngay(rows)


def lam_mot_ho_so(k, b, ph, ref, ma, docs, ocr, noi_lam, them_tk=None, in_ra=_in, cho=None, ngu=time.sleep):
    """Một hồ sơ trên máy này → 'xong' | 'thua' (máy khác xong trước) | 'dang_giu' (máy khác đang làm) | 'da_xong'.
    ocr(ma) → (rows, số vấn đề, thống kê) ghi ảnh trang + <Mã>.json vào noi_lam/ho_so/<Mã>/ (process_ho_so của Bước 4);
    them_tk: thêm vào _tk.json (engine). Thư mục của hồ sơ trên máy bị xóa khi xong, kể cả khi lỗi."""
    if k.thong_tin(ph.dau(ma)) is not None:
        return 'da_xong'
    cho = khoa.CHO_CHI_MUC if cho is None else cho
    tm = ingest.thu_muc_ho_so_ket_qua(noi_lam, ma)
    try:
        with khoa.GiuKhoa(k, ph.khoa_hs(ma), cho=cho, ngu=ngu) as giu:
            if k.thong_tin(ph.dau(ma)) is not None:        # máy khác vừa ghi dấu trước khi mình giành được khóa
                return 'da_xong'
            shutil.rmtree(tm, ignore_errors=True)
            pdf = set()
            for e in docs['GCN'] + docs['GT']:
                dich = Path(noi_lam) / 'ho_so' / e.duong_dan
                k.tai_ve(f'{ph.goc}/ho_so/{e.duong_dan}', dich)
                pdf.add(dich.name)
            bat_dau = _luc()
            rows, so_van_de, tk = ocr(ma)
            (tm / TK).write_text(json.dumps({'ma_ho_so': ma, 'may': k.ai.may, 'email': k.ai.email, 'viec': k.ai.viec, **(them_tk or {}),
                                             'bat_dau': bat_dau, 'ket_thuc': _luc(), 'so_dong': len(rows), 'so_van_de': so_van_de,
                                             'thong_ke': tk}, ensure_ascii=False, indent=1), encoding='utf-8')
            tam = f'{ph.goc}/_tam/{tm.name}__{secrets.token_hex(4)}'
            k.tao_thu_muc(tam, ten_duy_nhat=True)           # tên ngẫu nhiên: không ai tạo đua — tạo thẳng, không chờ chỉ mục (29/10/2026)
            sha = {}
            for f in sorted(tm.iterdir()):
                if f.is_file() and f.name not in pdf:
                    sha[f.name] = sha256_tep(f)
                    k.tai_len(f, f'{tam}/{f.name}', biet_chua_co=True)   # thư mục vừa tạo, rỗng: khỏi dò; Kho kiểm sha256
            dau = {'ma_ho_so': ma, 'tam': tam, 'files': sha, 'may': k.ai.may, 'email': k.ai.email, 'viec': k.ai.viec, 'luc': _luc(),
                   'mat_khoa': giu.mat, 'hoan_tat': False}
            t_dau = ghi_dau(k, ph, ma, dau, cho, ngu)      # mất khóa (máy ngủ) vẫn thử: dấu quyết định
            if t_dau is None:
                k.di_chuyen(tam, f'{ph.goc}/_xung_dot/{dd.ten(tam)}')
                in_ra(f'   • {ma}: máy khác xong trước — kết quả của máy này vào _xung_dot/')
                return 'thua'
            _dat_ket_qua(k, ph, ma, dau)
            if rows:
                review.them_dong_ra_soat(b, ref, rows)
            _danh_dau_xong(k, t_dau.duong_dan, dau)
            in_ra(f'   • {ma}: {len(rows)} dòng người–thửa; vấn đề: {so_van_de}  ({tk.get("giay", 0):.0f} s, {k.ai.may})')
            return 'xong'
    except KhoDangGiu:
        return 'dang_giu'
    finally:
        shutil.rmtree(tm, ignore_errors=True)


def vong_nhan_viec(ket_noi, ph, groups, ocr, noi_lam, cho_xong=False, nghi=30, them_tk=None, in_ra=_in, cho=None, ngu=time.sleep):
    """4B: mỗi kết nối (Kho, Bang) trong ket_noi một luồng (phiên HTTP không dùng chung giữa các luồng), nhận hồ sơ chưa có dấu tới
    khi hết. Hồ sơ còn lại đều đang có máy khác giữ: cho_xong=False thì dừng; True thì chờ nghi giây rồi xét lại (máy kia treo → khóa
    hết hạn → mình nhận) tới khi mọi hồ sơ có dấu. Hồ sơ lỗi chỉ bỏ qua trong lần chạy này (máy khác / lần sau làm). Mỗi vòng kiểm
    lại manifest.json: máy khác vừa tiếp nhận lại phiên (--ghi-de dời kết quả cũ vào _cu_/ lúc máy này ngủ, không giữ khóa) → KhoLoi,
    không ghi vào kết quả đã dời. Trước khi nhận hồ sơ mới kiểm dung lượng kho (dung_luong.chan_day — bộ chạy không đẩy gì cho chế độ
    này nên không chặn hộ): kho ≥ 95 % → KhoLoi, không nhận thêm (rà soát T3-106, chốt 29/10/2026). → Counter('xong', 'thua', 'loi', …)."""
    dem, khoa_luong, dang, hong, loi_luong = Counter(), threading.Lock(), set(), set(), []
    p_mf = f'{ph.goc}/manifest.json'
    t_mf = ket_noi[0][0].thong_tin(p_mf) if ket_noi else None

    def kiem_manifest(k):
        k.quen_thu_muc(ph.goc)                              # máy khác có thể vừa dời cây phiên: kiểm lại ID thư mục đã nhớ
        t = k.thong_tin(p_mf)
        if t_mf is not None and (t is None or t.id != t_mf.id):
            raise KhoLoi(f'Phiên {ph.ma} vừa được tiếp nhận lại trên kho (máy khác Ép chạy lại / --ghi-de, kết quả cũ đã dời vào '
                         '_cu_…/) — máy này dừng, không ghi vào kết quả cũ; chạy lại Bước 4 Tham gia để làm phiên mới')

    def kiem_dung_luong(k):
        chan = dung_luong.chan_day(k)
        if chan:
            raise KhoLoi(f'{chan}; máy này dừng, không nhận hồ sơ mới — hồ sơ đã xong vẫn ở trên kho, quản trị dọn xong thì chạy lại '
                         'Bước 4 Tham gia để làm tiếp')

    def nhan(m):
        with khoa_luong:
            if m in dang or m in hong:
                return False
            dang.add(m)
            return True

    def luong(k, b):
        try:
            ref = bang_ra_soat(k, ph)
            while True:
                kiem_manifest(k)
                con = ung_vien(groups, cac_dau(k, ph, groups), k.ai.may)
                if any(m not in hong for m in con):
                    kiem_dung_luong(k)
                tien = False
                for m in con:
                    if not nhan(m):
                        continue
                    try:
                        kq = lam_mot_ho_so(k, b, ph, ref, m, groups[m], ocr, noi_lam, them_tk, in_ra, cho, ngu)
                    except Exception as e:  # noqa: BLE001 — một hồ sơ lỗi không dừng cả vòng
                        kq = 'loi'
                        with khoa_luong:
                            hong.add(m)
                        in_ra(f'   ✗ {m}: {type(e).__name__}: {e}')
                    with khoa_luong:
                        dang.discard(m)
                        dem[kq] += 1
                    if kq in ('xong', 'thua'):
                        tien = True
                        break                               # xét lại danh sách: các máy khác cũng đang tiến
                if tien:
                    continue
                if cho_xong and any(m not in hong for m in con):
                    ngu(nghi)
                    continue
                return
        except Exception as e:  # noqa: BLE001 — báo lại ở luồng chính
            loi_luong.append(e)

    ds = [threading.Thread(target=luong, args=kn, daemon=True) for kn in ket_noi]
    for t in ds:
        t.start()
    for t in ds:
        t.join()
    if loi_luong:
        raise loi_luong[0]
    return dem


def tong_hop(k, b, ph, dung_tong_ket, cho_phep_thieu=False, in_ra=_in, so_lan_cho=CHO_HOAN_TAT, nghi=NGHI_HOAN_TAT, ngu=time.sleep):
    """4C: làm nốt mọi dấu, thêm dòng còn thiếu (một lượt ghi), dời _tam mồ côi, ghi tong_ket.json từ các _tk.json.
    dung_tong_ket(entries, groups, rows, stats, env, t0, t1, ghi_chu) → dict (tong_ket của Bước 4). → tóm tắt dict."""
    k.quen_thu_muc(ph.goc)                                  # kết nối vừa nhận việc có thể còn nhớ ho_so/ đã bị --ghi-de dời đi
    m, entries, groups = doc_manifest(k, ph)
    ref = bang_ra_soat(k, ph)
    nd, dau, dang = {}, {}, []
    for lan in range(so_lan_cho + 1):
        dau = cac_dau(k, ph, groups)
        nd = {x: nd[x] if (nd.get(x) or {}).get('hoan_tat') else _doc_id(k, ds[0]['id']) for x, ds in dau.items()}
        dang = sorted(x for x, d in nd.items() if not d.get('hoan_tat') and khoa.xem_khoa(k, ph.khoa_hs(x)))
        if not dang or lan == so_lan_cho:
            break
        in_ra(f'   … {len(dang)} hồ sơ máy khác vừa OCR xong đang hoàn tất ({", ".join(dang[:5])}) — chờ {nghi} s')
        ngu(nghi)
    thieu = sorted((set(groups) - set(dau)) | set(dang))
    if thieu and not cho_phep_thieu:
        raise KhoLoi(f'Còn {len(thieu)}/{len(groups)} hồ sơ chưa OCR xong ({", ".join(thieu[:8])}{"…" if len(thieu) > 8 else ""}) — '
                     'cho thêm máy tham gia (--tham-gia) hoặc tổng hợp phần đã xong với --cho-phep-thieu')
    rows, stats, tks = [], Counter(), []
    for ma in sorted(set(dau) - set(dang)):
        d = nd[ma]
        if not d.get('hoan_tat'):                          # máy làm hồ sơ này treo / bị ngắt sau khi ghi dấu
            _dat_ket_qua(k, ph, ma, d)
            _danh_dau_xong(k, ph.dau(ma), d)
            in_ra(f'   • {ma}: làm nốt phần máy {d.get("may")} bỏ dở sau khi ghi dấu')
        tep = {dd.ten(x.duong_dan): x for x in k.liet_ke(ph.thu_muc(ma))}
        t_json = tep.get(f'{ingest.safe_stem(ma)}.json')
        if t_json is None:
            raise KhoLoi(f'{ph.thu_muc(ma)} có dấu hoàn tất nhưng thiếu {ingest.safe_stem(ma)}.json — kiểm tay')
        rows += doc_dong(_doc_id(k, t_json.id), ma)
        if TK in tep:
            tk = _doc_id(k, tep[TK].id)
            tks.append(tk)
            stats.update({x: v for x, v in (tk.get('thong_ke') or {}).items() if isinstance(v, (int, float)) and x != 'giay'})
    rows.sort(key=lambda r: (r['_ma_ho_so'], _so_dong(r)))
    kq_dong = review.them_dong_ra_soat(b, ref, rows) if rows else None
    tam_dung = {d['tam'] for d in nd.values()}
    ten_ma = {dd.ten(ph.thu_muc(x)): x for x in groups}
    mo_coi = []
    for x in k.liet_ke(f'{ph.goc}/_tam'):
        if x.kieu != dd.THU_MUC or x.duong_dan in tam_dung:
            continue
        ma_hs = ten_ma.get(dd.ten(x.duong_dan).rsplit('__', 1)[0])
        if ma_hs is not None and khoa.xem_khoa(k, ph.khoa_hs(ma_hs)):
            continue                                        # máy khác đang làm hồ sơ này: chưa phải mồ côi
        k.di_chuyen(x.duong_dan, f'{ph.goc}/_xung_dot/{dd.ten(x.duong_dan)}')
        mo_coi.append(dd.ten(x.duong_dan))

    def gio(s):                                             # UTC 'Z' → giờ máy, như datetime.now() của Bước 4 một máy
        return datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone().replace(tzinfo=None)
    t0 = min((gio(t['bat_dau']) for t in tks if t.get('bat_dau')), default=None)
    t1 = max((gio(t['ket_thuc']) for t in tks if t.get('ket_thuc')), default=None)
    theo_may = Counter(t.get('may') or '?' for t in tks)
    ghi_chu = 'Nhiều máy cùng phiên: ' + ', '.join(f'{x} {n} hồ sơ' for x, n in sorted(theo_may.items()))
    if thieu:
        ghi_chu += f'; CÒN THIẾU {len(thieu)} hồ sơ chưa OCR (tổng hợp với --cho-phep-thieu)'
    env = dict(m.get('moi_truong') or {})
    eng = sorted({t['engine'] for t in tks if t.get('engine')})
    if eng:
        env['ocr_engine'] = ', '.join(eng)
    tk = dung_tong_ket(entries, groups, rows, dict(stats), env, t0, t1, ghi_chu)
    tk['nhieu_may'] = {'theo_may': dict(sorted(theo_may.items())), 'thieu': thieu}
    k.ghi_bytes(f'{ph.goc}/tong_ket.json', _json(tk))
    ids = Counter(kieu.chuoi(x.get('ID dòng')) for x in b.doc(ref))
    return {'ho_so': len(groups), 'xong': len(dau) - len(dang), 'thieu': thieu, 'dong': len(rows),
            'dong_them': len(kq_dong.them) if kq_dong else 0, 'mo_coi': mo_coi, 'theo_may': dict(theo_may),
            'trung_id': sorted(x for x, n in ids.items() if x and n > 1), 'tong_ket': tk}


def bang_dieu_phoi(k, ph, groups, biet_xong=None):
    """Tiến độ phiên nhiều máy (bảng điều phối; giao diện đã gỡ bảng này 29/10/2026 — OCR theo đơn vị, hàm giữ cho dòng lệnh và test)
    → [{'ma', 'trang_thai': 'xong' | 'dang' | 'chua', 'may', 'luc'}]
    theo Mã — một lượt liệt kê ho_so/ + một truy vấn dấu + một lượt liệt kê khóa (nhẹ để làm mới vài giây một lần); máy lấy từ thuộc
    tính gm của dấu (máy ghi cuối) / của khóa hồ sơ (máy đang làm). Dấu chưa hoan_tat (máy ghi dấu đang dời file, thêm dòng — hoặc
    treo, chờ tổng hợp làm nốt) tính là đang làm: kết quả chưa dùng được. hoan_tat đọc từ thuộc tính HT; dấu ghi trước khi có thuộc
    tính đó thì đọc nội dung — biet_xong (set ID dấu đã biết hoan_tat, bên gọi giữ giữa các lần làm mới) để mỗi dấu chỉ đọc một lần."""
    biet_xong = set() if biet_xong is None else biet_xong
    dau = cac_dau(k, ph, groups)
    tien_to = f'{ph.dia_ban}:phien_{ph.ma}_hs_'
    dang = {x.ten[len(tien_to):]: x for x in khoa.xem_khoa_tien_to(k, tien_to)}
    out = []
    for ma in sorted(groups):
        if ma in dau:
            f = dau[ma][0]
            tt = f.get('properties') or {}
            xong = tt.get(HT) == '1' or f['id'] in biet_xong or bool(_doc_id(k, f['id']).get('hoan_tat'))
            if xong:
                biet_xong.add(f['id'])
            out.append({'ma': ma, 'trang_thai': 'xong' if xong else 'dang', 'may': tt.get('gm', ''), 'luc': f.get('createdTime') or ''})
        elif ma in dang:
            out.append({'ma': ma, 'trang_thai': 'dang', 'may': dang[ma].may, 'luc': dang[ma].tao_luc})
        else:
            out.append({'ma': ma, 'trang_thai': 'chua', 'may': '', 'luc': ''})
    return out


def tom_tat(k, ph):
    """Bước 4 của phiên đọc từ kho (bảng TRANG_THAI, tinh_trang): {'tiep_nhan': đã có manifest, 'so_ho_so', 'ho_so_xong', 'thieu',
    'tong_ket': dict | None, 'ra_soat': TepKho bảng rà soát | None} — một lượt liệt kê thư mục phiên + đọc manifest / tong_ket
    (+ đếm dấu hoàn tất khi chưa tổng hợp)."""
    tep = {dd.ten(x.duong_dan): x for x in k.liet_ke(ph.goc)}
    out = {'tiep_nhan': 'manifest.json' in tep, 'so_ho_so': 0, 'ho_so_xong': 0, 'thieu': [], 'ra_soat': tep.get('ra_soat.xlsx'),
           'tong_ket': _doc_id(k, tep['tong_ket.json'].id) if 'tong_ket.json' in tep else None}
    if not out['tiep_nhan']:
        return out
    groups = ingest.group_by_ho_so(_entries(_doc_id(k, tep['manifest.json'].id)))
    out['so_ho_so'] = len(groups)
    if out['tong_ket'] is not None:                        # tổng hợp xong (hoặc Bước 4 một máy xong): phần thiếu ghi trong tong_ket
        out['thieu'] = list((out['tong_ket'].get('nhieu_may') or {}).get('thieu') or [])
        out['ho_so_xong'] = len(groups) - len(out['thieu'])
    else:
        out['ho_so_xong'] = len(cac_dau(k, ph, groups))
    return out


KET_QUA_CU = ('ho_so', 'manifest.json', 'tong_ket.json', 'bao_cao', 'danh_gia', 'log', '_tam', '_xung_dot')   # + bảng ra_soat*


def chuyen_ket_qua_cu(k, ph, luc=None):
    """Bước 4 --ghi-de trên kho: dời kết quả OCR cũ của phiên (ho_so/, manifest, tong_ket, bảng rà soát ra_soat*, bao_cao/, danh_gia/,
    log/, _tam/, _xung_dot/) vào dot/<mã>/_cu_<giờ>/ bằng di chuyển Drive — giữ ID, quyền, lịch sử; không xóa, không tải; bảng rà
    soát Google Sheet đổi tên '<tên> (cũ <giờ>)' cho khỏi lẫn trên web. Không đụng phan_loai/ (Bước 1), bieu_mau/ (Bước 3), _cu_* cũ.
    Còn máy đang OCR hồ sơ của phiên (khóa _hs_ còn hạn) → từ chối; lỗi giữa chừng → dời ngược phần đã dời rồi báo lỗi.
    → (thư mục _cu_ trên kho, [tên đã dời]) — phiên chưa có gì thì danh sách rỗng."""
    dang = khoa.xem_khoa_tien_to(k, f'{ph.dia_ban}:phien_{ph.ma}_hs_')
    if dang:
        raise KhoLoi(f'Còn {len(dang)} hồ sơ của phiên {ph.ma} đang OCR trên máy khác ('
                     + ', '.join(f'{x.ten.rsplit("_hs_", 1)[-1]} — {x.may}' for x in dang[:5]) + ') — chờ xong hoặc khóa hết hạn')
    luc = luc or datetime.now().strftime('%Y%m%d_%H%M%S')
    cu_dir, viec = f'{ph.goc}/_cu_{luc}', []
    for x in k.liet_ke(ph.goc):
        ten = dd.ten(x.duong_dan)
        if ten in KET_QUA_CU:
            viec.append((x.duong_dan, f'{cu_dir}/{ten}'))
        elif ten.startswith('ra_soat') and ten.lower().endswith('.xlsx'):
            viec.append((x.duong_dan, f'{cu_dir}/' + (f'{Path(ten).stem} (cũ {luc}).xlsx' if x.kieu == dd.SHEET else ten)))
    da = []
    try:
        for cu, moi in viec:
            k.di_chuyen(cu, moi)
            da.append((cu, moi))
    except KhoLoi as e:
        hong = []
        for cu, moi in reversed(da):
            try:
                k.di_chuyen(moi, cu)
            except KhoLoi as e2:
                hong.append(f'{dd.ten(cu)} ({e2})')
        raise KhoLoi(f'không dời được {dd.ten(viec[len(da)][0])} vào {cu_dir}/: {e} — '
                     + (f'đã dời {len(da)} mục kia về chỗ cũ, kết quả cũ còn nguyên' if not hong
                        else 'KHÔNG dời lại được ' + '; '.join(hong) + ' — kiểm tay trên Drive')) from e
    return cu_dir, [dd.ten(c) for c, _ in da]
