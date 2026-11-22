"""
Đọc một file DGN (V7/V8) bằng MicroStation V8i qua COM (pywin32) — file duy nhất trong gói chạm MicroStation.

Hai cách, cùng trả về {'doan': [{'level', 'kind', 'pts'}], 'texts': [{'level', 'lines', 'x', 'y'}]}:
- 'dxf' (mặc định, 23/10/2026): ra key-in `export dxf <tạm>` để MicroStation tự ghi DXF rồi đọc bằng ezdxf. Nhanh hơn
  ~50 lần (DC81: 3 giây thay vì 30; file tổng 12 MB vài phút thay vì hàng giờ) vì không hỏi từng phần tử qua COM.
  Level → layer cùng tên, cell → block (ezdxf tự đặt về đúng vị trí), text node → MTEXT, chữ TCVN3 giữ nguyên (codepage 1252).
- 'com': quét từng phần tử qua COM (cách cũ), dự phòng khi export DXF không chạy.
MicroStation chạy ngầm trong tiến trình riêng (DispatchEx), PID ghi vào <thư mục JSON>/microstation_<pid ustation>.pid (mỗi phiên
một file, kèm PID tiến trình mở phiên) để nút ⏹ Dừng trên giao diện tắt được (taskkill /T của runner không tới nó vì không phải tiến trình
con; Hủy chỉ tắt PID còn là ustation.exe). Đóng cửa sổ giao diện giữa lúc đọc thì không ai Hủy: lượt đọc sau trong cùng thư mục (chế
độ kho: lượt đọc sau bất kỳ, quét cả vùng tạm sót của bước Đọc bản đồ) tắt MicroStation mồ côi đó (tiến trình mở phiên đã chết,
ustation ra đời trước lúc ghi file) trước khi khởi động. V8i là COM đơn thể hiện: máy đang mở MicroStation (người
dùng, hay một lượt đọc khác) thì DispatchEx trả về đúng tiến trình đó — phiên từ chối (MicroStationDangMo — câu báo chỉ cách tắt:
đóng cửa sổ, hoặc bản ngầm còn sót thì ⏹ Dừng / Task Manager; người dùng chốt 29/10/2026 giữ chặn), không ẩn cửa sổ, không mở
file, không Quit nó. Đường dẫn phải tuyệt đối, dạng 8.3. DXF tạm (%TEMP%\\gtdd_<tờ>_<pid>*.dxf, gồm file model phụ) xóa ngay khi đọc
xong hay lỗi; file sót của lần bị Hủy (quá 1 giờ) dọn ở lần xuất sau.
"""

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CELL, LINE, LINESTRING, SHAPE, TEXTNODE, COMPLEXSTRING, COMPLEXSHAPE, TEXT = 2, 3, 4, 6, 7, 12, 14, 17
PID_FILE = 'microstation.pid'         # dạng cũ (trước 29/10/2026): mọi phiên ghi chung một file — Hủy / --dung vẫn dọn
PID_MAU = 'microstation*.pid'         # mọi file PID trong thư mục bộ (cũ và mỗi phiên một file, file_pid)
GIAY_DXF_SOT = 3600                   # DXF tạm cũ hơn từng này giây là sót của lần bị Hủy / --dung (không lượt đọc nào còn ghi)


def file_pid(pid_dir, pid):
    """File PID của một phiên: "<pid ustation>\\t<pid tiến trình mở phiên>". Mỗi phiên một file — hai phiên (--phien-ms ≥ 2) thoát cùng
    lúc không còn đọc-lọc-ghi chung một file (trước 29/10/2026 để lại PID ma / mất PID còn sống, rà soát T4-204)."""
    return Path(pid_dir) / f'microstation_{pid}.pid'


class LoiMicroStation(RuntimeError):
    pass


KHONG_WINDOWS = 'Máy này không phải Windows — đọc .dgn cần máy Windows có MicroStation V8i'
THIEU_PYWIN32 = 'Máy này thiếu thư viện pywin32 (cần để điều khiển MicroStation) — nhờ quản trị cài lại môi trường của app'


def co_the_doc():
    """(máy này đọc .dgn được không, lý do) — đọc .dgn cần Windows có MicroStation V8i, điều khiển qua COM (pywin32). Gọi trước khi đọc
    để báo một câu thay vì mỗi file một lỗi (03/11/2026: chạy trên macOS ra 25 dòng "Thiếu pywin32 (pip install pywin32)"); câu không
    có lệnh dòng lệnh. Có pywin32 chưa nói MicroStation đã cài — PhienMicroStation vẫn báo khi không khởi động được."""
    if sys.platform != 'win32':
        return False, KHONG_WINDOWS
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        return False, THIEU_PYWIN32
    return True, ''


class MicroStationDangMo(LoiMicroStation):
    """DispatchEx không sinh ustation.exe mới: V8i là COM đơn thể hiện nên đối tượng nhận được là MicroStation đang chạy của người
    dùng hoặc của một lượt đọc khác — không dùng, không ẩn, không Quit nó."""


def duong_dan_ansi(path):
    """MicroStation V8i không nhận đường dẫn có ký tự ngoài ANSI (thư mục có dấu) hay tương đối → tuyệt đối + tên ngắn 8.3."""
    s = str(Path(path).resolve())
    if all(ord(c) < 128 for c in s):
        return s
    try:
        import win32api
        return win32api.GetShortPathName(s)
    except Exception:
        return s


# ---------------------------------------------------------------- tiến trình MicroStation
def _pid_ustation():
    try:
        out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ustation.exe', '/FO', 'CSV', '/NH'],
                             capture_output=True, text=True, errors='replace').stdout
    except OSError:
        return set()
    pids = set()
    for ln in out.splitlines():
        parts = [p.strip('"') for p in ln.split('","')]
        if len(parts) >= 2 and parts[0].lower() == 'ustation.exe' and parts[1].isdigit():
            pids.add(int(parts[1]))
    return pids


def tat_microstation_da_ghi(pid_dir):
    """Giao diện gọi khi Hủy (và xuat_ban_do_ngam --dung): tắt các PID MicroStation ghi trong thư mục (mọi file PID_MAU) CÒN LÀ
    ustation.exe rồi xóa file. PID cũ sót lại (máy treo / mất điện / bị giết trước __exit__) mà Windows đã cấp cho chương trình khác
    (Excel, giao diện…) thì bỏ qua, không giết nhầm. Trả về số tiến trình đã tắt."""
    ds = sorted(Path(pid_dir).glob(PID_MAU))
    if not ds:
        return 0
    n, song = 0, _pid_ustation()
    for f in ds:
        try:
            so = f.read_text(encoding='utf-8').split()
        except OSError:
            continue
        # file cũ: mỗi dòng một PID ustation; file mỗi phiên: "<pid ustation>\t<pid tiến trình mở phiên>" → chỉ số đầu
        for ln in (so if f.name == PID_FILE else so[:1]):
            if ln.isdigit() and int(ln) in song:
                subprocess.run(['taskkill', '/PID', ln, '/F'], capture_output=True)
                n += 1
        f.unlink(missing_ok=True)
    return n


def _python_song(pid):
    out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, errors='replace').stdout
    return str(pid) in out and 'python' in out.lower()


def _tao_luc(pid):
    """Giờ tạo tiến trình pid (giây epoch, Windows GetProcessTimes); không hỏi được → None. Như xuat_ban_do_ngam._tao_luc."""
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(0x1000, False, int(pid))              # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        t = [wintypes.FILETIME() for _ in range(4)]
        if not k32.GetProcessTimes(wintypes.HANDLE(h), *(ctypes.byref(x) for x in t)):
            return None
        return ((t[0].dwHighDateTime << 32) | t[0].dwLowDateTime) / 1e7 - 11644473600
    finally:
        k32.CloseHandle(wintypes.HANDLE(h))


def _file_pid_vung_tam_khac(pid_dir):
    """Chế độ kho: mỗi lượt đọc chạy trong một vùng tạm mới (<gốc vùng tạm>\\<máy>\\<job>), file PID của lượt bị giết nằm ở vùng tạm
    CŨ mà lượt sau không nhìn tới (rà soát RV-1). pid_dir nằm trong một vùng tạm → file microstation_*.pid trong các vùng tạm sót khác
    của bước Đọc bản đồ trên máy này (bộ nào cũng được: MicroStation đơn thể hiện trên cả máy). Chế độ máy → []."""
    try:
        from kho import vung_tam
        goc, f = vung_tam.goc_vung_tam().resolve(), Path(pid_dir).resolve()
        if goc not in f.parents:
            return []
        from kho import ke_hoach
        return [p for v in vung_tam.con_sot() if v.goc.resolve() not in f.parents and v.trang_thai().get('buoc') == ke_hoach.BAN_DO
                for p in v.data.rglob('microstation_*.pid')]
    except (ImportError, OSError):
        return []


def _tat_mo_coi(pid_dir):
    """MicroStation mồ côi của lượt đọc trước trong thư mục này (chế độ kho: cả các vùng tạm sót của bước Đọc bản đồ): tiến trình mở
    phiên đã chết mà ustation.exe còn chạy — đóng cửa sổ giao diện / tắt máy chủ giữa lúc đọc (atexit → runner.stop = taskkill /T,
    không tới ustation do DCOM sinh; rà soát T4-209). Tắt nó trước DispatchEx, không thì lượt đọc bám vào nó (COM đơn thể hiện) và báo
    'MicroStation đang mở' dù không có cửa sổ nào. Tiến trình mở phiên còn sống (lượt đọc khác đang chạy, T9-903) thì để yên; ustation
    ra đời SAU lúc ghi file là PID tái cấp (mất điện, rồi người dùng tự mở MicroStation đúng PID cũ — RV-2): chỉ xóa file, không tắt.
    Trả về số tiến trình đã tắt."""
    n, song = 0, None
    for f in sorted(Path(pid_dir).glob('microstation_*.pid')) + _file_pid_vung_tam_khac(pid_dir):
        try:
            so = f.read_text(encoding='utf-8').split()
            ghi_luc = f.stat().st_mtime
        except OSError:
            continue
        if len(so) < 2 or not all(x.isdigit() for x in so[:2]) or _python_song(int(so[1])):
            continue
        song = _pid_ustation() if song is None else song
        if int(so[0]) in song:
            tao = _tao_luc(int(so[0]))
            if tao is None or tao <= ghi_luc + 5:
                subprocess.run(['taskkill', '/PID', so[0], '/F'], capture_output=True)
                n += 1
        f.unlink(missing_ok=True)
    return n


class PhienMicroStation:
    """
    Một MicroStation ngầm dùng cho cả đợt: khởi động một lần (một lần nhấp nháy cửa sổ), `mo(path)` đổi file chỉ đọc bên trong,
    thoát khi `with` kết thúc (kể cả lỗi). Trước 23/10 tối mỗi file khởi động một MicroStation riêng → 112 file = 112 lần
    cửa sổ hiện lên, người dùng thấy "chạy lại liên tục".
    """

    def __init__(self, pid_dir=None, log=print):
        self.pid_dir, self.log = pid_dir, log
        self.app = self.dgn = None
        self.pid = None
        self.moi = False          # True = DispatchEx đã sinh tiến trình ustation.exe riêng; False = bám vào MicroStation đang chạy (COM đơn thể hiện)

    def mo(self, path):
        """Mở file chỉ đọc (đóng file đang mở nếu có)."""
        self.dong_file()
        try:
            self.dgn = self.app.OpenDesignFile(duong_dan_ansi(path), True)
        except Exception as e:
            raise LoiMicroStation(f'MicroStation không mở được {path}: {e}') from e
        return self.dgn

    def dong_file(self):
        try:
            if self.dgn is not None:
                self.dgn.Close()
        except Exception:
            pass
        self.dgn = None

    def __enter__(self):
        ok, ly_do = co_the_doc()
        if not ok:
            raise LoiMicroStation(ly_do)
        try:
            import win32com.client
        except ImportError as e:
            raise LoiMicroStation(THIEU_PYWIN32 if sys.platform == 'win32' else KHONG_WINDOWS) from e
        if self.pid_dir and _tat_mo_coi(self.pid_dir):
            self.log('  đã tắt MicroStation ngầm còn sót của lần đọc trước (giao diện bị đóng giữa lúc đọc)')
        truoc = _pid_ustation()
        self.log('  khởi động MicroStation (ngầm)…')
        try:
            self.app = win32com.client.DispatchEx('MicroStationDGN.Application')
        except Exception as e:
            raise LoiMicroStation(f'Không khởi động được MicroStation (chưa cài hoặc chưa đăng ký COM): {e}') from e
        moi = _pid_ustation() - truoc
        self.moi = bool(moi)
        if not moi:
            # Bám vào MicroStation đang chạy (COM đơn thể hiện): trước 29/10/2026 lượt đọc ẩn cửa sổ, đóng file người dùng đang mở rồi
            # Quit() tắt luôn MicroStation của họ (hoặc của lượt đọc ngầm đang chạy) — rà soát T9-901/T9-903. Bỏ tham chiếu, báo lỗi.
            self.app = None
            raise MicroStationDangMo('MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu, đóng '
                                     'MicroStation đang mở (hoặc chờ lượt đọc kia xong) rồi đọc lại; không thấy cửa sổ MicroStation nào '
                                     '(bản ngầm còn sót sau khi máy treo hoặc tắt giao diện giữa lúc đọc) thì bấm ⏹ Dừng ở trang Quản trị, mục Bộ bản đồ '
                                     '(khi còn hiện lượt đọc đang chạy) hoặc tắt ustation.exe trong Task Manager')
        if self.pid_dir:
            self.pid = max(moi)
            Path(self.pid_dir).mkdir(parents=True, exist_ok=True)
            file_pid(self.pid_dir, self.pid).write_text(f'{self.pid}\t{os.getpid()}\n', encoding='utf-8')
        try:
            self.app.Visible = False
        except Exception:
            pass
        return self

    def __exit__(self, *exc):
        self.dong_file()
        if self.moi:                      # chỉ tắt MicroStation do chính phiên này sinh ra
            try:
                self.app.Quit()
            except Exception:
                pass
        if self.pid_dir and self.pid:
            file_pid(self.pid_dir, self.pid).unlink(missing_ok=True)
        return False


# ---------------------------------------------------------------- cách 1: export DXF + ezdxf
from contextlib import contextmanager


@contextmanager
def _phien(ms, pid_dir, log):
    """Dùng phiên MicroStation có sẵn (không thoát khi xong) hoặc mở phiên tạm cho một file."""
    if ms is not None:
        yield ms
    else:
        with PhienMicroStation(pid_dir, log) as tam:
            yield tam


def ten_dxf_tam(path, pid=None):
    """Tên file DXF tạm CHỈ ASCII: tên .dgn có dấu ("dc117 (đông ).dgn") qua key-in MicroStation bị đổi ("dông") nên Python
    chờ mãi không thấy file (lỗi 24/10/2026: mỗi file như vậy treo tới hết 30 phút chờ)."""
    stem = re.sub(r'[^A-Za-z0-9_-]+', '_', Path(path).stem).strip('_') or 'dgn'
    return f'gtdd_{stem}_{pid if pid is not None else os.getpid()}.dxf'


def _xoa_dxf_tam(tmp):
    """Xóa DXF tạm của một lần xuất: file chính và file model phụ MicroStation ghi kèm (<tên>_<model>.dxf) — bản sao nội dung tờ (nhãn
    chủ sử dụng) không nằm lại %TEMP% (rà soát T9-201 / T9-902)."""
    for p in [tmp, *tmp.parent.glob(f'{tmp.stem}_*.dxf')]:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def _don_dxf_sot(thu_muc):
    """DXF tạm gtdd_*.dxf cũ hơn GIAY_DXF_SOT trong %TEMP%: sót của lần bị Hủy / --dung (taskkill /F giết tiến trình trước khi dọn)."""
    han = time.time() - GIAY_DXF_SOT
    for p in Path(thu_muc).glob('gtdd_*.dxf'):
        try:
            if p.stat().st_mtime < han:
                p.unlink()
        except OSError:
            pass


def xuat_dxf(path, pid_dir=None, log=print, cho_toi_da=1800, ms=None):
    """MicroStation ghi DXF ra thư mục tạm; chờ tới khi file kết thúc bằng 'EOF'. Trả về đường dẫn DXF (người gọi xóa bằng _xoa_dxf_tam;
    lỗi / hết giờ thì xóa ở đây). ms: phiên dùng chung."""
    tmp = Path(tempfile.gettempdir()) / ten_dxf_tam(path)
    _don_dxf_sot(tmp.parent)
    _xoa_dxf_tam(tmp)
    try:
        return _xuat_dxf(path, tmp, pid_dir, log, cho_toi_da, ms)
    except BaseException:
        _xoa_dxf_tam(tmp)
        raise


def _xuat_dxf(path, tmp, pid_dir, log, cho_toi_da, ms):
    with _phien(ms, pid_dir, log) as ms:
        ms.mo(path)
        log('  MicroStation đã mở file, đang xuất DXF…')
        ms.app.CadInputQueue.SendKeyin(f'export dxf {duong_dan_ansi(tmp.parent)}\\{tmp.name}')
        t0 = time.time()
        kich_truoc, lan_in = -1, 0
        while time.time() - t0 < cho_toi_da:
            time.sleep(1)
            if tmp.exists():
                kich = tmp.stat().st_size
                if kich > 0 and kich == kich_truoc:
                    with open(tmp, 'rb') as f:
                        f.seek(max(0, kich - 64))
                        if b'EOF' in f.read():
                            break
                kich_truoc = kich
                if int(time.time() - t0) // 10 > lan_in:
                    lan_in = int(time.time() - t0) // 10
                    log(f'  …đang ghi DXF: {kich / 1e6:.1f} MB')
        else:
            raise LoiMicroStation(f'MicroStation không xuất xong DXF sau {cho_toi_da} giây')
    log(f'  DXF {tmp.stat().st_size / 1e6:.1f} MB sau {time.time() - t0:.0f} giây')
    return tmp


def _diem_text(e):
    """Điểm gốc chữ, tọa độ bản vẽ: TEXT căn khác trái-dưới dùng align_point; TEXT ghi trong hệ của phần tử (OCS — cell lật gương thì x đổi
    dấu) nên đổi ra, MTEXT đã là tọa độ bản vẽ."""
    try:
        if e.dxftype() == 'TEXT' and (e.dxf.halign or e.dxf.valign) and e.dxf.hasattr('align_point'):
            p = e.dxf.align_point
        else:
            p = e.dxf.insert
    except Exception:
        p = e.dxf.insert
    if e.dxftype() == 'TEXT':
        p = e.ocs().to_wcs(p)
    return float(p[0]), float(p[1])


def doc_dxf(dxf_path, log=print):
    """Đọc DXF do MicroStation xuất → cùng cấu trúc với doc_com. Block (cell) được trải về tọa độ thật."""
    try:
        import ezdxf
    except ImportError as e:
        raise LoiMicroStation('Thiếu ezdxf (pip install ezdxf)') from e
    doc = ezdxf.readfile(str(dxf_path))
    doan, texts = [], []
    loi = [0]

    def xet(e, sau=0):
        t = e.dxftype()
        lv = e.dxf.layer
        try:
            if t == 'INSERT':
                if sau < 3:
                    for s in e.virtual_entities():
                        xet(s, sau + 1)
            elif t == 'LINE':
                doan.append({'level': lv, 'kind': 'line',
                             'pts': [(float(e.dxf.start[0]), float(e.dxf.start[1])), (float(e.dxf.end[0]), float(e.dxf.end[1]))]})
            elif t == 'LWPOLYLINE':
                pts = [(float(p[0]), float(p[1])) for p in e.vertices_in_wcs()]
                if len(pts) >= 2:
                    doan.append({'level': lv, 'kind': 'shape' if e.closed else 'line', 'pts': pts})
            elif t == 'POLYLINE':
                cac = [v.dxf.location for v in e.vertices]
                pts = [(float(p[0]), float(p[1])) for p in (e.ocs().points_to_wcs(cac) if e.is_2d_polyline else cac)]
                if len(pts) >= 2:
                    doan.append({'level': lv, 'kind': 'shape' if e.is_closed else 'line', 'pts': pts})
            elif t == 'TEXT':
                x, y = _diem_text(e)
                texts.append({'level': lv, 'lines': [e.plain_text()], 'x': x, 'y': y})
            elif t == 'MTEXT':
                x, y = _diem_text(e)
                texts.append({'level': lv, 'lines': e.plain_text(split=True), 'x': x, 'y': y})
        except Exception as ex:
            loi[0] += 1
            if loi[0] <= 5:
                log(f'  ! bỏ qua phần tử lỗi: {ex}')

    for e in doc.modelspace():
        xet(e)
    log(f'  đọc {len(doan)} đoạn/đa giác, {len(texts)} nhãn' + (f', bỏ qua {loi[0]} phần tử lỗi' if loi[0] else ''))
    return {'doan': doan, 'texts': texts}


# ---------------------------------------------------------------- cách 2: quét từng phần tử qua COM (dự phòng)
def _cast(el, name):
    """Phần tử trả về qua COM đôi khi đã là kiểu cụ thể (không có AsXxxElement) → dùng trực tiếp."""
    try:
        return getattr(el, name)()
    except Exception:
        return el


def _dinh(el, name):
    return [(p.X, p.Y) for p in _cast(el, name).GetVertices()]


def _phuc_hop(el, name):
    pts = []
    sub = _cast(el, name).GetSubElements()
    while sub.MoveNext():
        s = sub.Current
        if s.IsLineElement:
            pts += _dinh(s, 'AsLineElement')
        elif s.IsArcElement:
            a = _cast(s, 'AsArcElement')
            pts += [(a.StartPoint.X, a.StartPoint.Y), (a.EndPoint.X, a.EndPoint.Y)]   # cung tròn: chỉ lấy 2 đầu
    return pts


def doc_com(path, pid_dir=None, log=print, ms=None):
    with _phien(ms, pid_dir, log) as ms:
        ms.mo(path)
        app, dgn = ms.app, ms.dgn
        model = dgn.DefaultModelReference
        esc = app.CreateObjectInMicroStation('MicroStationDGN.ElementScanCriteria')
        esc.ExcludeAllTypes()
        for t in (CELL, LINE, LINESTRING, SHAPE, TEXTNODE, COMPLEXSTRING, COMPLEXSHAPE, TEXT):
            esc.IncludeType(t)
        log('  MicroStation đã mở file, đang quét phần tử…')
        ee = model.Scan(esc)
        doan, texts = [], []
        dem, loi_pt = [0], [0]

        def xet(el, sau=0):
            dem[0] += 1
            if dem[0] % 2000 == 0:
                log(f'  …đã quét {dem[0]} phần tử ({len(doan)} đoạn, {len(texts)} nhãn)')
            try:
                _xet(el, sau)
            except Exception as e:                      # "Bad element" (phần tử hỏng trong file) → bỏ qua, không dừng cả tờ
                loi_pt[0] += 1
                if loi_pt[0] <= 5:
                    log(f'  ! bỏ qua phần tử lỗi: {e}')

        def _xet(el, sau):
            try:
                lv = el.Level.Name
            except Exception:
                lv = ''
            if el.IsCellElement and sau < 3:
                sub = _cast(el, 'AsCellElement').GetSubElements()
                while sub.MoveNext():
                    xet(sub.Current, sau + 1)
            elif el.IsTextElement:
                t = _cast(el, 'AsTextElement')
                texts.append({'level': lv, 'lines': [t.Text], 'x': t.Origin.X, 'y': t.Origin.Y})
            elif el.IsTextNodeElement:
                tn = _cast(el, 'AsTextNodeElement')
                texts.append({'level': lv, 'lines': [tn.TextLine(i + 1) for i in range(tn.TextLinesCount)],
                              'x': tn.Origin.X, 'y': tn.Origin.Y})
            elif el.IsLineElement:
                doan.append({'level': lv, 'kind': 'line', 'pts': _dinh(el, 'AsLineElement')})
            elif el.IsShapeElement:
                doan.append({'level': lv, 'kind': 'shape', 'pts': _dinh(el, 'AsShapeElement')})
            elif el.IsComplexShapeElement:
                doan.append({'level': lv, 'kind': 'shape', 'pts': _phuc_hop(el, 'AsComplexShapeElement')})
            elif el.IsComplexStringElement:
                doan.append({'level': lv, 'kind': 'line', 'pts': _phuc_hop(el, 'AsComplexStringElement')})

        while ee.MoveNext():
            xet(ee.Current)
        log(f'  đọc {len(doan)} đoạn/đa giác, {len(texts)} nhãn' + (f', bỏ qua {loi_pt[0]} phần tử lỗi' if loi_pt[0] else ''))
        return {'doan': doan, 'texts': texts}


def doc(path, log=print, cach='dxf', pid_dir=None, ms=None):
    """→ {'doan', 'texts'}; ném LoiMicroStation nếu không đọc được. cach: 'dxf' (nhanh) hoặc 'com'. ms: PhienMicroStation dùng chung."""
    if cach == 'com':
        return doc_com(path, pid_dir, log, ms)
    dxf = xuat_dxf(path, pid_dir, log, ms=ms)
    try:
        return doc_dxf(dxf, log)
    finally:
        _xoa_dxf_tam(dxf)
