"""Trang Tiếp nhận hồ sơ (ui/views/10_tiep_nhan.py), phần thuần: nói chuyện với máy chủ tiếp nhận trên chính máy này
(http://127.0.0.1:<config.MAY_CHU_CONG>, API /quan-tri/… chỉ nhận từ máy này) và đọc vùng chờ data/<địa bàn>/tiep_nhan/<ngày>/.

Một người ghi tại một thời điểm: máy chủ đang chạy thì sửa mã / chuyển qua API cục bộ (tiến trình máy chủ ghi); máy chủ tắt thì gọi
thẳng scripts/may_chu (kho_tam, chuyen) — không bao giờ hai tiến trình cùng ghi một ho_so.json. "Tắt" chỉ khi cổng TỪ CHỐI kết nối
(may_chu_tat_han, 10/11/2026): API không trả lời kịp mà cổng vẫn nhận kết nối là máy chủ đang bận — báo CAU_BAN, không ghi thẳng."""

import json
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from core import paths

cfg = paths.config
TIEU_DE = {'id': 'id', 'gio': 'Giờ', 'thon': 'Thôn', 'thiet_bi': 'Thiết bị', 'ma': 'Mã hồ sơ', 'ma_goi_y': 'Mã máy đọc',
           'can_kiem': 'Cần kiểm', 'GCN': 'GCN', 'GT': 'GT', 'trang_thai': 'Trạng thái', 'ghi_chu': 'Ghi chú'}


class MayChuTat(ConnectionError):
    """Không nối được máy chủ tiếp nhận trên máy này."""


def url_may_chu():
    return f'http://127.0.0.1:{cfg.MAY_CHU_CONG}'


def goi_may_chu(path, method='GET', body=None, timeout=2.0):
    """→ (mã HTTP, dict JSON). Không nối được → MayChuTat. Lỗi HTTP vẫn trả (mã, {'loi': …})."""
    du_lieu = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url_may_chu() + path, data=du_lieu, method=method,
                                 headers={'X-GTDD': '1', 'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8') or '{}')
        except ValueError:
            return e.code, {'loi': f'Máy chủ trả lỗi {e.code}'}
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise MayChuTat(str(e)) from None


CAU_BAN = 'Máy chủ tiếp nhận đang chạy nhưng chưa trả lời (đang bận) — chưa ghi gì; thử lại sau ít giây'


def may_chu_tat_han(timeout=5.0):
    """True khi cổng máy chủ tiếp nhận trên máy này TỪ CHỐI kết nối (không tiến trình nào nghe) — chỉ khi đó trang mới được ghi thẳng
    file. Kết nối được, hết giờ hay lỗi khác → False: máy chủ có thể đang chạy mà bận, ghi thẳng lúc đó là hai tiến trình cùng ghi
    ho_so.json. Windows: cổng đóng trên 127.0.0.1 mất ~2 giây mới báo từ chối, nên goi_may_chu (hết giờ 2 giây) không phân biệt được."""
    import socket
    try:
        socket.create_connection(('127.0.0.1', cfg.MAY_CHU_CONG), timeout=timeout).close()
    except ConnectionRefusedError:
        return True
    except OSError:
        return False
    return False


def suc_khoe():
    """dict /api/suc-khoe khi máy chủ chạy, None khi tắt."""
    try:
        ma, d = goi_may_chu('/api/suc-khoe')
    except MayChuTat:
        return None
    return d if ma == 200 and d.get('ok') else None


def tao_pin():
    return goi_may_chu('/quan-tri/pin', 'POST', {})[1]


def url_dien_thoai(pin):
    """Liên kết trang chụp hồ sơ cho điện thoại, kèm PIN — đúng nội dung của mã QR (để chép gửi máy không quét được mã)."""
    from may_chu import mang
    return mang.url_dien_thoai(ip_hien(), cfg.MAY_CHU_CONG, pin)


def qr_png(pin):
    """PNG mã QR của URL kèm PIN (vẽ tại chỗ bằng segno — không cần máy chủ)."""
    from may_chu import mang
    return mang.qr_png(url_dien_thoai(pin))


def ip_hien():
    sk = suc_khoe()
    if sk and sk.get('url'):
        return sk['url'].split('//')[1].split(':')[0]
    from may_chu import mang
    return mang.ip_lan()


def thiet_bi():
    return goi_may_chu('/quan-tri/thiet-bi')[1].get('thiet_bi', [])


# ---------------------------------------------------------------- phiên nhận hồ sơ: tường lửa → máy chủ → PIN dùng chung (tối 09/11/2026)
def ten_luat_tuong_lua():
    return f'GTDD tiep nhan ho so ({cfg.MAY_CHU_CONG})'          # cùng tên trong mo_cong_tiep_nhan.ps1


def _powershell(*doi_so, timeout=20):
    import subprocess
    cf = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    return subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', *doi_so], capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=timeout, creationflags=cf)


def luat_tuong_lua_co():
    """True / False: luật mở cổng đã có trên tường lửa Windows chưa; None khi không hỏi được (không phải Windows, powershell lỗi)."""
    try:
        r = _powershell('-Command', f"if (Get-NetFirewallRule -DisplayName '{ten_luat_tuong_lua()}' -ErrorAction SilentlyContinue) {{ 'CO' }} else {{ 'KHONG' }}")
    except (OSError, ValueError) as e:
        return None
    if r.returncode != 0:
        return None
    return 'CO' in r.stdout


def mo_tuong_lua():
    """Chạy mo_cong_tiep_nhan.ps1 -TuDong (Windows hỏi quyền quản trị một lần, chờ xong) → (ok, câu)."""
    ps1 = paths.ROOT / 'mo_cong_tiep_nhan.ps1'
    if not ps1.is_file():
        return False, 'Thiếu file mo_cong_tiep_nhan.ps1 cạnh chay_giao_dien.bat'
    try:
        _powershell('-File', str(ps1), '-TuDong', timeout=120)
    except (OSError, ValueError) as e:
        return False, f'Không chạy được script mở cổng: {e}'
    co = luat_tuong_lua_co()
    if co:
        return True, f'Đã mở cổng {cfg.MAY_CHU_CONG} trên tường lửa cho máy cùng mạng'
    return False, 'Chưa mở được cổng trên tường lửa (hộp hỏi quyền quản trị bị từ chối?) — bấm lại, hoặc chạy mo_cong_tiep_nhan.ps1 bằng chuột phải'


def khoi_dong_may_chu(cho_giay=20):
    """Máy chủ chưa chạy → khởi động như chay_giao_dien.bat (tiến trình tách rời, nhật ký tiep_nhan.log) và chờ tới cho_giay giây → (ok, câu)."""
    import subprocess
    import sys
    import time
    if suc_khoe():
        return True, 'Máy chủ tiếp nhận đang chạy'
    log = Path(cfg.HE_THONG_LOG_UI) / 'tiep_nhan.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    cf = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        with open(log, 'ab') as f:
            subprocess.Popen([sys.executable, '-X', 'utf8', str(paths.SCRIPTS / 'may_chu_tiep_nhan.py')], cwd=str(paths.ROOT), stdout=f,
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=cf)
    except OSError as e:
        return False, f'Không khởi động được máy chủ tiếp nhận: {e}'
    for _ in range(int(cho_giay * 2)):
        time.sleep(0.5)
        if suc_khoe():
            return True, 'Đã khởi động máy chủ tiếp nhận'
    return False, 'Máy chủ tiếp nhận không lên sau khi khởi động — xem nhật ký tiep_nhan.log'


def phien():
    return goi_may_chu('/quan-tri/phien')[1]


def _quan_tri(path, method):
    ma, d = goi_may_chu(path, method, {} if method == 'POST' else None)
    if ma != 200:                                 # máy chủ bản cũ (chưa có /quan-tri/phien) hay lỗi khác: báo rõ thay vì dict thiếu khóa
        raise MayChuTat(d.get('loi') or f'Máy chủ trả lỗi {ma} — khởi động lại chay_giao_dien.bat để chạy bản máy chủ mới')
    return d


def mo_phien():
    return _quan_tri('/quan-tri/phien', 'POST')


def dong_phien():
    return _quan_tri('/quan-tri/phien', 'DELETE')


def bat_dau_nhan():
    """Nút Mở nhận hồ sơ: [(bước, ok, câu)] — tường lửa (bỏ qua nếu đã có luật hoặc không hỏi được), máy chủ, PIN phiên dùng chung."""
    kq = []
    co = luat_tuong_lua_co()
    if co is False:
        ok, cau = mo_tuong_lua()
        kq.append(('Tường lửa', ok, cau))
    elif co is None:
        kq.append(('Tường lửa', True, 'Không kiểm được tường lửa Windows — nếu điện thoại không vào được, chạy mo_cong_tiep_nhan.ps1'))
    ok, cau = khoi_dong_may_chu()
    kq.append(('Máy chủ', ok, cau))
    if not ok:
        return kq
    try:
        p = mo_phien()
        kq.append(('Phiên', True, f'Đang nhận hồ sơ — PIN {p.get("pin")}'))
    except MayChuTat as e:
        kq.append(('Phiên', False, f'Không mở được phiên: {e}'))
    return kq


def thu_hoi(tb_id):
    return goi_may_chu(f'/quan-tri/thiet-bi/{tb_id}', 'DELETE')


# ---------------------------------------------------------------- vùng chờ (đọc thẳng file)
def kho():
    """Vùng chờ của địa bàn đang chọn. Mỗi lần gọi một KhoTam mới nhưng chung khóa theo thư mục (kho_tam.KhoTam): hai luồng (hai tab)
    ghi thẳng cùng một ho_so.json không đè nhau."""
    from may_chu import kho_tam
    return kho_tam.KhoTam(cfg.can_dia_ban()['TIEP_NHAN_DIR'])


def dau_vet(ngay):
    """Khóa nhớ đệm: ngày + mtime lớn nhất của ho_so.json trong thư mục ngày."""
    d = kho().thu_muc_ngay(ngay)
    try:
        return (str(ngay), max((p.stat().st_mtime for p in d.glob('*/ho_so.json')), default=0))
    except OSError:
        return (str(ngay), 0)


def cac_ngay():
    return kho().cac_ngay()


def ho_so_ngay(ngay):
    """ho_so.json của một ngày, bỏ hồ sơ hủy; cần kiểm trước, rồi chờ chuyển, rồi mới nhất trước."""
    from may_chu import kho_tam as KT
    ds = [h for h in kho().liet_ke_ngay(ngay) if h.get('trang_thai') != KT.HUY]
    thu_tu = {KT.CHO_CHUYEN: 1, KT.TRUNG: 1, KT.LOI_CHUYEN: 1, KT.DANG_CHUP: 2, KT.DA_CHUYEN: 3}
    return sorted(ds, key=lambda h: (0 if h.get('can_kiem') and h.get('trang_thai') != KT.DA_CHUYEN else thu_tu.get(h.get('trang_thai'), 2),
                                     h.get('tao_luc', '')), reverse=False)


def bang(ds):
    """Dòng cho bảng data_editor của trang (tiêu đề TIEU_DE)."""
    from may_chu import kho_tam as KT
    out = []
    for h in ds:
        so = {l: sum(1 for t in h.get('trang', []) if t['loai'] == l) for l in KT.LOAI}
        ghi = (h.get('chuyen') or {}).get('ly_do') or ''
        if h.get('can_kiem') and h.get('trang_thai') != KT.DA_CHUYEN:
            from may_chu import goi_y_ma
            ly = goi_y_ma.TEN_LY_DO.get(h.get('ly_do_kiem') or '', '')
            ghi = (ly or ('Mã máy đọc chưa chắc — đối chiếu ảnh bìa rồi sửa' if h.get('ma_goi_y') else 'Không đọc được mã — gõ mã từ ảnh bìa')) + (f'; {ghi}' if ghi else '')
        out.append({'id': h['id'], 'gio': str(h.get('tao_luc', ''))[11:16], 'thon': h.get('thon', ''),
                    'thiet_bi': (h.get('thiet_bi') or {}).get('ten', ''), 'ma': h.get('ma') or '', 'ma_goi_y': h.get('ma_goi_y') or '',
                    'can_kiem': bool(h.get('can_kiem')) and h.get('trang_thai') != KT.DA_CHUYEN, 'GCN': so['GCN'], 'GT': so['GT'],
                    'trang_thai': KT.TEN_TRANG_THAI.get(h.get('trang_thai'), h.get('trang_thai', '')), 'ghi_chu': ghi})
    return out


def tom_tat(ds):
    from may_chu import kho_tam
    return kho_tam.tom_tat(ds)


# Kéo dãn cột của trang Tiếp nhận hồ sơ phía trình duyệt (10/11/2026, người dùng: "thêm phần kéo dãn với cột bên cạnh"), cùng cách với
# ra_soat.BO_CUC_JS của trang Rà soát OCR — chạy bằng st.html(unsafe_allow_javascript=True), chạy lại mỗi lần vẽ (áp lại độ rộng đã nhớ),
# cài nghe sự kiện một lần cho cửa sổ: kéo khe giữa cột Theo ngày | cột hồ sơ đổi độ rộng cột ngày (biến CSS --tn-ngay), kéo khe giữa cột
# hồ sơ | khung chi tiết đổi độ rộng cột hồ sơ (--tn-giua); CSS của trang dùng hai biến làm flex-basis và tự chặn trong khoảng hợp lý
# (clamp), khung chi tiết lấy phần còn lại. Nhớ localStorage theo trình duyệt; nhấp đúp khe → về mặc định. Lúc kéo html có lớp tn-keo
# (tắt chọn chữ, con trỏ ↔). Script st.html qua DOMPurify: không viết dấu nhỏ hơn dính liền chữ / số (cả thẻ script sẽ bị xóa).
KEO_COT_JS = """<script>(function(){
 const KS=['gtdd_tn_ngay','gtdd_tn_giua'], VS=['--tn-ngay','--tn-giua'], R=document.documentElement;
 const dat=(i,p)=>{if(p) R.style.setProperty(VS[i],p+'px'); else R.style.removeProperty(VS[i]);};
 try{KS.forEach((k,i)=>{const p=parseFloat(localStorage.getItem(k)); if(p>0) dat(i,p);});}catch(e){}
 if(window.__gtddTnKeo) return; window.__gtddTnKeo=true;
 const khoi=t=>t&&t.matches&&t.matches('[data-testid=stHorizontalBlock]')
   &&t.querySelector(':scope > [data-testid=stColumn] .st-key-tn_chi_tiet')?t:null;
 const khe=(k,x)=>{const c=[...k.querySelectorAll(':scope > [data-testid=stColumn]')].map(o=>o.getBoundingClientRect());
   for(let i=0;i+1!==c.length;i++){if(x>=c[i].right-2&&c[i+1].left+2>=x) return {i:i,trai:c[i].left};} return null;};
 document.addEventListener('pointerdown',e=>{const k=khoi(e.target); if(!k||e.button!==0) return;
   const g=khe(k,e.clientX); if(!g||g.i>1) return; e.preventDefault(); R.classList.add('tn-keo');
   const di=ev=>dat(g.i,Math.max(120,Math.round(ev.clientX-g.trai-8)));
   const tha=()=>{R.classList.remove('tn-keo'); document.removeEventListener('pointermove',di); document.removeEventListener('pointerup',tha);
     try{const p=parseFloat(R.style.getPropertyValue(VS[g.i])); if(p) localStorage.setItem(KS[g.i],p);}catch(e){}};
   document.addEventListener('pointermove',di); document.addEventListener('pointerup',tha);},true);
 document.addEventListener('dblclick',e=>{const k=khoi(e.target); if(!k) return; const g=khe(k,e.clientX); if(!g||g.i>1) return;
   dat(g.i,null); try{localStorage.removeItem(KS[g.i])}catch(e){}},true);
})();</script>"""


# ---------------------------------------------------------------- bố cục ba cột kiểu SmartDoc Scanner (10/11/2026): ngày · hồ sơ · chi tiết
_NHO_NGAY = {}                # (gốc vùng chờ, ngày) → (dấu vết, danh sách hồ sơ): cột Theo ngày và ô tìm không đọc lại ngày không đổi


def nhan_ngay(ngay):
    """'2026-11-09' / date → '09.11.26' (nhãn ngày của cột Theo ngày và tiêu đề trang)."""
    s = ngay.isoformat() if isinstance(ngay, date) else str(ngay)
    return f'{s[8:10]}.{s[5:7]}.{s[2:4]}'


def _ds_ngay_nho(ngay):
    khoa = (str(kho().goc), str(ngay))
    vet = dau_vet(ngay)
    co = _NHO_NGAY.get(khoa)
    if not co or co[0] != vet:
        co = _NHO_NGAY[khoa] = (vet, ho_so_ngay(ngay))
    return co[1]


def dem_theo_ngay():
    """[(ngày ISO, số hồ sơ không tính hủy)] mới nhất trước; hôm nay luôn có mặt (kể cả 0 hồ sơ)."""
    ngay = set(cac_ngay()) | {hom_nay().isoformat()}
    return [(n, len(_ds_ngay_nho(n))) for n in sorted(ngay, reverse=True)]


def _khoa_tim(s):
    return ''.join(str(s or '').split()).casefold()


def tim_ho_so(tu):
    """Hồ sơ của mọi ngày có mã chứa `tu` (bỏ khoảng trắng, không phân biệt hoa thường) → [(ngày ISO, ho_so)], ngày mới trước."""
    khoa = _khoa_tim(tu)
    if not khoa:
        return []
    return [(n, h) for n, _ in dem_theo_ngay() for h in _ds_ngay_nho(n) if khoa in _khoa_tim(h.get('ma'))]


def trang_theo_loai(h):
    """{'GCN': [trang…], 'GT': [trang…]} theo số thứ tự — đúng thứ tự trang sẽ vào PDF."""
    from may_chu import kho_tam as KT
    return {l: sorted((t for t in h.get('trang', []) if t['loai'] == l), key=lambda t: t['stt']) for l in KT.LOAI}


def buoc_trang(loai, vi_tri, so_gcn, so_gt, buoc):
    """Lật liền cả hồ sơ: hết GCN là sang GT và ngược lại → (loại, vị trí) kế tiếp, None khi đã ở đầu / cuối hồ sơ."""
    day = [('GCN', i) for i in range(so_gcn)] + [('GT', i) for i in range(so_gt)]
    if (loai, vi_tri) not in day:
        return day[0] if day and buoc > 0 else None
    moi = day.index((loai, vi_tri)) + buoc
    return day[moi] if 0 <= moi < len(day) else None


def co_ma_that(h):
    """True khi hồ sơ có mã thật (không phải trống hay mã tạm CHUARO_…)."""
    from may_chu import kho_tam as KT
    ma = h.get('ma') or ''
    return bool(ma) and not ma.startswith(KT.CHUA_RO)


def dau_hieu(h):
    """Dấu trạng thái của một hồ sơ trên danh sách và khung chi tiết (như StatusBadge của SmartDoc):
    'da_chuyen' | 'loi' (trùng mã / lỗi chuyển) | 'cho_gcn' (chưa có trang GCN) | 'dang_doc' (đang chụp, máy chưa đọc xong mã) |
    'chua_co_ma' (không đọc được, mã CHUARO_…) | 'cho_xac_nhan' (máy đọc chưa chắc) | 'dang_chup' (có mã, điện thoại chưa Hoàn tất) |
    'co_ma' (đã có mã, chờ chuyển)."""
    from may_chu import kho_tam as KT
    tt = h.get('trang_thai')
    if tt == KT.DA_CHUYEN:
        return 'da_chuyen'
    if tt in (KT.TRUNG, KT.LOI_CHUYEN):
        return 'loi'
    if not any(t['loai'] == 'GCN' for t in h.get('trang', [])):
        return 'cho_gcn'
    if not co_ma_that(h):
        return 'dang_doc' if tt == KT.DANG_CHUP and not h.get('ly_do_kiem') else 'chua_co_ma'
    if h.get('can_kiem'):
        return 'cho_xac_nhan'
    return 'dang_chup' if tt == KT.DANG_CHUP else 'co_ma'


def cau_trang_thai(h):
    """Dòng trạng thái đầu khung chi tiết: vì sao hồ sơ ở trạng thái này và việc cần làm."""
    from may_chu import goi_y_ma
    from may_chu import kho_tam as KT
    dau = dau_hieu(h)
    ly_do = goi_y_ma.TEN_LY_DO.get(h.get('ly_do_kiem') or '', '')
    ch = h.get('chuyen') or {}
    if dau == 'da_chuyen':
        return f'Đã chuyển vào {ch.get("dich") or "thư mục quét"}' + (f' lúc {str(ch["luc"])[11:16]}.' if ch.get('luc') else '.')
    if dau == 'loi':
        cau = f'{KT.TEN_TRANG_THAI.get(h.get("trang_thai"), "Chưa chuyển được")}: {ch.get("ly_do") or "chưa chuyển được"}.'
        return cau + (' So ảnh bìa: máy đọc nhầm thì sửa mã rồi chuyển lại, chụp trùng thì để nguyên.' if h.get('trang_thai') == KT.TRUNG else '')
    if dau == 'cho_gcn':
        return 'Chờ GCN. Mã hồ sơ sẽ đọc từ trang bìa GCN.'
    if dau == 'dang_doc':
        return 'Đang chụp trên điện thoại. Máy đang đọc mã từ trang bìa GCN.'
    if dau == 'chua_co_ma':
        return f'{ly_do or "Không đọc được mã trên ảnh bìa"}. Hãy nhập tay theo ảnh bìa.'
    if dau == 'cho_xac_nhan':
        return f'{ly_do or "Mã máy đọc chưa chắc"}. Đối chiếu với ảnh bìa rồi xác nhận.'
    nguon = 'Đã xác nhận.' if str(h.get('ma_nguon') or '').startswith('tay_') else 'Tự đặt mã. Kiểm tra lại nếu cần.'
    return ('Đang chụp trên điện thoại, chưa bấm Hoàn tất. ' if dau == 'dang_chup' else '') + nguon


def tong_ket(ds):
    """Thanh đáy danh sách: {'ho_so', 'trang', 'can_kiem', 'dang_chup', 'cho_chuyen', 'da_chuyen'} (ds đã bỏ hồ sơ hủy)."""
    from may_chu import kho_tam as KT
    tt = tom_tat(ds)
    dem = tt['trang_thai']
    return {'ho_so': tt['tong'], 'trang': tt['trang']['GCN'] + tt['trang']['GT'], 'can_kiem': tt['can_kiem'],
            'dang_chup': dem.get(KT.DANG_CHUP, 0), 'da_chuyen': dem.get(KT.DA_CHUYEN, 0),
            'cho_chuyen': dem.get(KT.CHO_CHUYEN, 0) + dem.get(KT.TRUNG, 0) + dem.get(KT.LOI_CHUYEN, 0)}


def anh_bia(h):
    """Đường dẫn ảnh nhỏ trang GCN 1 (None nếu chưa có)."""
    k = kho()
    for t in h.get('trang', []):
        if t['loai'] == 'GCN' and t['stt'] == 1:
            p = k.duong_dan_thu_nho(h, t)
            return p if p.is_file() else None
    return None


# ---------------------------------------------------------------- ghi: qua máy chủ khi sống, thẳng file khi tắt
def sua_ma(ho_so_id, ma):
    """→ (câu lỗi | '', ho_so/dict trả về). Qua API cục bộ khi máy chủ chạy, ghi thẳng khi máy chủ tắt hẳn (may_chu_tat_han); máy chủ
    chạy mà không trả lời kịp → (CAU_BAN, {})."""
    try:
        code, d = goi_may_chu(f'/quan-tri/ho-so/{ho_so_id}/ma', 'PUT', {'ma': ma})
        return ('' if code == 200 else d.get('loi', f'Máy chủ trả lỗi {code}')), d
    except MayChuTat:
        if not may_chu_tat_han():
            return CAU_BAN, {}
        from may_chu import kho_tam
        try:
            hs = kho().dat_ma(ho_so_id, ma, 'giao_dien')
        except (kho_tam.KhongCo, kho_tam.SaiTrangThai, ValueError) as e:
            return str(e), {}
        return '', {'ma': hs['ma'], 'trang_thai': hs['trang_thai'], 'canh_bao': canh_bao_trung(hs)}


def canh_bao_trung(hs):
    from may_chu import chuyen
    return chuyen.kiem_trung(hs['ma'], hs['thon'], cfg.can_dia_ban(), kho(), bo_qua_id=hs['id']) if hs.get('ma') else ''


def chuyen(ho_so_id):
    """Bàn giao một hồ sơ vào ho_so_quet → (câu lỗi | '', trạng thái sau, lý do). Máy chủ chạy mà không trả lời kịp → câu CAU_BAN, không
    dựng gói chuyển song song với máy chủ."""
    try:
        code, d = goi_may_chu(f'/quan-tri/ho-so/{ho_so_id}/chuyen', 'POST', {}, timeout=60)
        if code != 200:
            return d.get('loi', f'Máy chủ trả lỗi {code}'), '', ''
        return '', d.get('trang_thai', ''), (d.get('chuyen') or {}).get('ly_do', '')
    except MayChuTat:
        if not may_chu_tat_han():
            return CAU_BAN, '', ''
        from may_chu import chuyen as CH
        from may_chu import kho_tam
        try:
            hs = CH.chuyen_vao_ho_so_quet(kho(), ho_so_id, cfg.can_dia_ban())
        except (kho_tam.KhongCo, kho_tam.SaiTrangThai, ValueError) as e:
            return str(e), '', ''
        return '', hs['trang_thai'], (hs.get('chuyen') or {}).get('ly_do', '')


def thon_can_ocr(ds):
    """Thôn có hồ sơ đã chuyển hôm nay (chạy Bước 4 cho các thôn này), theo thứ tự xuất hiện."""
    from may_chu import kho_tam as KT
    out = []
    for h in ds:
        if h.get('trang_thai') == KT.DA_CHUYEN and h.get('thon') and h['thon'] not in out:
            out.append(h['thon'])
    return out


def hom_nay():
    return date.today()
