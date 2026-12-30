"""Lịch tự cập nhật Báo cáo ngày trên máy chủ trung tâm (20/11/2026, người dùng: "11h tối tự động cập nhật báo cáo ngày").

Mỗi ngày lúc 23:00 giờ Việt Nam, máy chủ làm đúng việc của nút ▶ Cập nhật hôm nay (routers/tien_do_bao_cao_ngay.cap_nhat) cho MỌI địa bàn
đã khai thôn / TDP: tạo file nếu chưa có, ghi số lũy kế của từng thôn, tóm tắt ghi "máy chủ trung tâm (tự động lúc 23:00)", nhật ký
`bao_cao_ngay` không người, rồi đưa bản mới lên Google Sheet của địa bàn (nếu máy chủ nối Drive).

- Chạy trong chính tiến trình API (một luồng nền, `python -m trung_tam` bật — trung_tam/__main__.py); app dựng trong test không bật. Nhiều
  tiến trình cùng bật thì chỉ tiến trình giữ khóa nền (app.state.nen, giữ suốt đời tiến trình) chạy. Từ KT-5 (28/11/2026) chạy được ngoài
  API: timer banin-bao-cao-ngay gọi `python -m trung_tam.lich_nen bao-cao-ngay` (trung_tam/lich_nen.py) — timer đã bật thì luồng này thôi.
- Mỗi lượt giữ khóa lượt KHOA_LUOT (chay_luot, khoa_chung.thu_giu — thử, không chờ): luồng trong API, timer bản Python và timer bản Rust
  (`banin-may-chu lich-nen bao-cao-ngay`) không chạy chồng nhau; khóa đang có tiến trình khác giữ thì bỏ lượt.
- Mỗi địa bàn một giao dịch riêng, dưới cùng khóa với nút (lệnh ghi của tab đang chạy thì chờ nhau); địa bàn không cập nhật được (chưa
  thôn nào có thửa Bước 1 hay hồ sơ, file hỏng) → bỏ qua, không tạo file, chỉ ghi log; địa bàn sau vẫn chạy.
- Máy chủ tắt đúng lúc 23:00 thì hôm đó không chạy bù (người vận hành bấm nút như trước).
- Bản Rust (mặc định tắt), hai cách: (1) `BANIN_LENH_RUST` có `lich-bao-cao-ngay` (`sudo banin-van-hanh rust bat lenh <các lệnh đang
  bật>,lich-bao-cao-ngay` rồi `systemctl restart banin-api`) — tới giờ, phần cập nhật từng địa bàn do `banin-may-chu lich-bao-cao-ngay` làm
  (chay_rust); giờ chạy, khóa, Google Sheet và địa bàn bản Rust nhường vẫn ở đây. (2) Cả lượt bằng Rust: timer banin-bao-cao-ngay đã bật +
  `BANIN_LICH_RUST=1` (`sudo banin-van-hanh rust bat lich`) — vỏ trung_tam/trien_khai/banin-lich-nen chạy `banin-may-chu lich-nen
  bao-cao-ngay` (rust/crates/may_chu/src/viec_nen/lich_nen.rs); địa bàn nó nhường thì nó gọi `python -m trung_tam.lich_nen bao-cao-ngay
  --dia-ban <id>` (mot_dia_ban). Cách bật / lùi: docs/quan-tri-may-chu.md mục 8."""

import json
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from trung_tam import khoa_chung as KC
from trung_tam import mo_hinh as M
from trung_tam import lich_nen, lich_su, nhat_ky
from trung_tam import so_sach as SS
from trung_tam.routers import tien_do_bao_cao_ngay as R

LOG = logging.getLogger(__name__)
GIO_CHAY = 23                                   # giờ Việt Nam
EMAIL = f'tự động lúc {GIO_CHAY}:00'           # chỗ Gmail người bấm trong tóm tắt: trang hiện "máy chủ trung tâm (tự động lúc 23:00)"
RUST_COMMAND = 'lich-bao-cao-ngay'                # tên trong BANIN_LENH_RUST và lệnh con của banin-may-chu
RUST_TIMEOUT_SECONDS = 30 * 60                              # giây cho cả lượt của bản Rust (thường vài giây); quá thì dừng nó, bản Python làm phần còn lại
KHOA_LUOT = 'lich_bao_cao_ngay'                 # khoa_chung: một lượt (bản Rust lich-nen dùng cùng tên)


def lan_toi(now):
    """Lần chạy kế tiếp (giờ Việt Nam, có múi) sau `now` (datetime có múi)."""
    vn = now.astimezone(SS.GIO_VN)
    slot = vn.replace(hour=GIO_CHAY, minute=0, second=0, microsecond=0)
    return slot if slot > vn else slot + timedelta(days=1)


def cap_nhat_mot(app, locality_id):
    """▶ Cập nhật hôm nay cho một địa bàn, không người bấm. → số thôn có số liệu; không cập nhật được → None (giao dịch bỏ, không tạo
    file)."""
    with app.state.nha_may_phien() as session:
        lich_su.dat(session, nguon='tu_dong')
        db = session.get(M.DiaBan, locality_id)
        source = R.DatabaseSource(session, db, app.state.kho_tep)
        R._lock_report(session, locality_id)
        lines = []
        try:
            _, result = source.BCN.run(source, date=R.TDR._hom_nay().date(), recalculate=False, email=EMAIL, print_out=lines.append)
        except R.READ_ERRORS:
            LOG.warning('Báo cáo ngày tự động: không đọc được file của địa bàn %s', db.ma, exc_info=True)
            session.rollback()
            return None
        if result is None:
            LOG.info('Báo cáo ngày tự động: bỏ qua địa bàn %s — %s', db.ma,
                     next((line for line in lines if line.startswith(source.BCN.ERR)), '').removeprefix(source.BCN.ERR).strip())
            session.rollback()
            return None
        nhat_ky.ghi(session, None, 'sua', 'bao_cao_ngay', locality_id, sau={'cap_nhat': result['ngay'], 'thon': sorted(result['tdp']), 'tu_dong': True},
                    dia_ban_id=locality_id)
        session.commit()
    if R._has_drive(app):
        R.dong_bo_nen(app, locality_id)
    return len(result['tdp'])


def chay_rust():
    """BANIN_LENH_RUST có lich-bao-cao-ngay và có nhị phân `banin-may-chu` cạnh `banin` (BANIN_LENH_RUST_TEP): chạy
    `banin-may-chu lich-bao-cao-ngay` (cập nhật từng địa bàn như cap_nhat_mot, trừ đưa lên Google Sheet; mỗi địa bàn một dòng JSON ngay khi
    xong — rust/crates/may_chu/src/viec_nen/lich.rs) → {id địa bàn: số thôn | None} các địa bàn bản Rust đã làm (địa bàn nó nhường hay
    chưa kịp báo thì không có). None khi tắt, thiếu nhị phân, không chạy được hay bản Rust nhường cả lượt (mã 75, chưa ghi gì). Thoát mã
    khác 0, chết giữa chừng hay chạy quá RUST_TIMEOUT_SECONDS giây (dừng tiến trình): vẫn lấy các dòng đã in — dòng chỉ in sau khi commit."""
    scripts = str(Path(__file__).resolve().parent.parent / 'scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import lenh_rust
    binary = lenh_rust.second_part(RUST_COMMAND)
    if not binary:
        return None
    server_binary = Path(binary).with_name('banin-may-chu' + ('.exe' if os.name == 'nt' else ''))
    if not server_binary.is_file():
        LOG.warning('BANIN_LENH_RUST bật %s nhưng không có %s — chạy bản Python', RUST_COMMAND, server_binary)
        return None
    try:
        completed = subprocess.run([str(server_binary), RUST_COMMAND], stdout=subprocess.PIPE, timeout=RUST_TIMEOUT_SECONDS)
        exit_code, output = completed.returncode, completed.stdout
    except subprocess.TimeoutExpired as error:      # treo (CSDL không trả lời…): run() đã dừng tiến trình; dòng đã in vẫn là địa bàn đã xong
        LOG.warning('Báo cáo ngày tự động: bản Rust chạy quá %s giây, đã dừng — bản Python làm các địa bàn nó chưa báo', RUST_TIMEOUT_SECONDS)
        exit_code, output = None, error.stdout or b''
    except OSError as error:
        LOG.warning('không chạy được %s (%s) — chạy bản Python', server_binary, type(error).__name__)
        return None
    done = {}
    for line in output.decode('utf-8', 'replace').splitlines():
        try:
            entry = json.loads(line)
        except ValueError:                      # dòng cuối in dở (tiến trình chết giữa chừng)
            continue
        if isinstance(entry, dict) and type(entry.get('dia_ban_id')) is int and 'so_thon' in entry:     # type is int: True == 1 không phải id
            done[entry['dia_ban_id']] = entry['so_thon']
    if exit_code == lenh_rust.CODE_YIELD and not done:
        return None
    if exit_code:
        LOG.warning('Báo cáo ngày tự động: bản Rust thoát mã %s — bản Python làm các địa bàn nó chưa báo', exit_code)
    return done


def chay_mot_luot(app):
    """Cập nhật mọi địa bàn đã khai thôn / TDP (theo id). Lỗi của một địa bàn không chặn địa bàn sau. → {id địa bàn: số thôn | None}.
    Bản Rust bật (chay_rust): địa bàn nó đã làm chỉ còn đưa lên Google Sheet; địa bàn khác làm như khi tắt."""
    if app.state.kho_tep is None:
        LOG.warning('Báo cáo ngày tự động: máy chủ chưa đặt kho tệp — bỏ qua')
        return {}
    try:
        rust = chay_rust() or {}
    except Exception:                           # phần gọi bản Rust hỏng kiểu nào cũng không được làm mất lượt 23:00 của bản Python
        LOG.exception('Báo cáo ngày tự động: không gọi được bản Rust — chạy bản Python')
        rust = {}
    with app.state.nha_may_phien() as session:
        locality_ids = session.execute(select(M.Thon.dia_ban_id).distinct().order_by(M.Thon.dia_ban_id)).scalars().all()
    results = {}
    for locality_id in locality_ids:
        if locality_id in rust:
            results[locality_id] = rust[locality_id]
            if results[locality_id] is not None and R._has_drive(app):
                R.dong_bo_nen(app, locality_id)
            continue
        results[locality_id] = mot_dia_ban(app, locality_id)
    LOG.info('Báo cáo ngày tự động: xong %d/%d địa bàn', sum(v is not None for v in results.values()), len(results))
    return results


def mot_dia_ban(app, locality_id):
    """Một địa bàn của lượt (cập nhật + đưa lên Google Sheet trong cap_nhat_mot); lỗi kiểu nào cũng chỉ ghi log → None. Bản Rust lich-nen
    gọi qua `lich_nen bao-cao-ngay --dia-ban <id>` cho địa bàn nó nhường."""
    try:
        return cap_nhat_mot(app, locality_id)
    except Exception:
        LOG.exception('Báo cáo ngày tự động: lỗi ở địa bàn id %s', locality_id)
        return None


def chay_luot(app):
    """chay_mot_luot dưới khóa lượt KHOA_LUOT (thử, không chờ; giữ tới hết lượt) → kết quả của nó; tiến trình khác đang chạy lượt → None."""
    with KC.thu_giu(app.state.engine, KHOA_LUOT) as acquired:
        if not acquired:
            LOG.warning('Báo cáo ngày tự động: lượt đang chạy ở tiến trình khác — bỏ lượt này')
            return None
        return chay_mot_luot(app)


def _loop(app):
    while True:
        wait_seconds = (lan_toi(datetime.now(SS.GIO_VN)) - datetime.now(SS.GIO_VN)).total_seconds()
        time.sleep(max(wait_seconds, 1))
        try:
            if app.state.nen.la_minh() and not lich_nen.da_bat_timer('bao-cao-ngay'):     # timer đã bật: lượt do nó chạy
                chay_luot(app)
        except Exception:                       # CSDL mất kết nối…: lượt sau thử lại, luồng không chết
            LOG.exception('Báo cáo ngày tự động: lượt hỏng')
        time.sleep(60)                          # qua hẳn phút 23:00 rồi mới tính lần tới


def bat_dau(app):
    """Bật luồng nền của lịch (daemon: tắt theo tiến trình)."""
    threading.Thread(target=_loop, args=(app,), name='bao_cao_ngay_23h', daemon=True).start()
