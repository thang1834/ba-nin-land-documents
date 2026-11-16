# Hạ tầng chạy — đặc tả chuyển đổi (commit 958c9c2)

> 16/11/2026: máy chủ tiếp nhận 8510 (và cầu `ui/api/cau_tiep_nhan.py`, trang Tiếp nhận chế độ trên máy) đã bỏ — tiếp nhận điện thoại qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](../may-chu-trung-tam.md)). Các đoạn dưới về 8510 là ghi chép lúc đó.

Khảo sát chỉ đọc, nhánh `claude/doi-ten-goi-y-theo-may`, commit `958c9c2` (10/11/2026 16:23). Mọi `file:dòng` tính theo commit này. Máy khảo sát: Python 3.13.14, streamlit 1.66.1, fastapi 0.162.2, starlette 1.9.0, uvicorn 0.54.0, python-multipart 0.0.32, anyio 4.15.1, pydantic 2.13.5, httpx 0.28.1, websockets 17.3, pytest 9.1.1, nuitka 4.3.1 (không có httptools, watchfiles).

Ký hiệu: **LỆCH** = tài liệu / chú thích nói khác code (ghi theo code); **ĐỀ XUẤT** = gợi ý của người khảo sát, chưa ai chốt; **CẦN KIỂM** = suy ra từ đọc code / thư viện, chưa chạy thử.

Tóm tắt những thứ nền móng phải có ngay từ đầu (chi tiết ở từng mục):

1. Một tiến trình uvicorn, một worker, **không `--reload`**, bind cố định `127.0.0.1`; `JobRunner` và `GhiSoNen` là singleton cấp tiến trình (mục 1–3).
2. Hàm dựng app kiểu `tao_ung_dung(root=…, root_mau=…)` như máy chủ tiếp nhận để test bằng `TestClient` trên cây dữ liệu tạm, không đụng `config` toàn cục của dữ liệu thật (mục 7–9).
3. Lớp ranh giới: kiểm `Host` (danh sách cho phép), `Origin`, header tùy biến cho yêu cầu ghi, không CORS, giới hạn cỡ thân yêu cầu, `no-store` (mục 11).
4. Lớp lỗi: mọi lỗi ra `{"loi": "<câu tiếng Việt>"}` qua `core/thong_bao.cau_loi`, bắt cả `SystemExit` (lõi dùng `SystemExit('✗ …')` cho lỗi người dùng), không traceback ra trình duyệt (mục 11).
5. Cơ chế nạp lại code không làm mất việc đang chạy: vỏ ASGI không bao giờ nạp lại + phần xử lý nạp lại được (mục 1).
6. Khóa "địa bàn là biến của cả tiến trình": yêu cầu ghi phải mang địa bàn mà trang đang hiện, lệch thì từ chối (mục 12, rủi ro 1).

---

## 1. Nạp lại code (`ui/core/nap_lai.py`)

### 1.1 Vì sao tự làm, không dùng watcher của Streamlit

Module đã import nằm trong `sys.modules` tới khi tiến trình tắt; watcher của Streamlit chỉ xếp hàng gỡ module trong phiên hiện tại (F5 là mất) và không theo dõi `scripts/` (vào `sys.path` bằng `sys.path.insert`) — `nap_lai.py:4-6`. `.streamlit/config.toml:5` vì vậy đặt `fileWatcherType = "none"`.

### 1.2 Cơ chế từng bước

| Bước | Ở đâu | Làm gì |
|---|---|---|
| Gốc theo dõi | `nap_lai.py:24-25` | `UI` = thư mục `ui/`; `GOC = (ui/, scripts/)` |
| Module cục bộ | `module_cuc_bo(goc=None)` `:50-59`, `_file` `:37-47`, `_tien_to` `:33-34` | Mọi module trong `sys.modules` có `__file__` bắt đầu bằng tiền tố `ui/` hoặc `scripts/` (so chuỗi `normcase(abspath)`, **không** `resolve()` từng file: ~1.600 module tốn ~0,6 s — `:9-10`); nhớ kết quả ở `_cuc_bo` `:30` khi dùng `GOC` mặc định |
| File trang | `file_trang(goc=None)` `:62-65` | `ui/app.py` + `ui/views/*.py` (Streamlit đọc như kịch bản, không phải module) |
| Ảnh chụp | `_chup` `:68-75`, `_mtime` `:29` | `{file: st_mtime_ns}` sống theo tiến trình |
| Đầu mỗi lượt | `kiem_tra(goc=None)` `:93-107`, gọi ở `ui/app.py:23-24` **trước** mọi import `core` / `scripts` khác | So mtime với lần trước; lần đầu chỉ chụp, trả `[]`. Có file đổi → `sys.modules.pop` **tất cả** module cục bộ trừ `BO_QUA` (`:103-105`; gỡ hết vì module khác đang giữ tham chiếu bản cũ — `:13-15`) → `_xoa_cache_trang()` → trả danh sách đường dẫn tương đối (`_tuong_doi` `:110-114`) |
| Xóa cache trang | `_xoa_cache_trang()` `:84-90` | `streamlit.runtime.get_instance()._script_cache.clear()` trong `try/except` — **chỗ duy nhất của module gọi Streamlit**; ngoài Streamlit thì bỏ qua |
| Cuối mỗi lượt | `chup(goc=None)` `:78-81`, gọi ở `ui/app.py:647-650` (`finally` quanh `nav.run()`) | `setdefault` mtime cho module **vừa import trong lượt** — chỉ thêm, không ghi đè, nên file lưu trong lúc trang đang chạy vẫn bị coi là "đổi" ở lượt sau (`:16-17`) |
| Sau khi nạp lại | `ui/app.py:174-176` | `st.cache_data.clear()` + thông báo nổi **"Đã cập nhật giao diện bản mới"** (không liệt kê file — người dùng chốt 03/11/2026) |

Chi phí một lần kiểm ~2 ms (docs/loi-thuong-gap.md:211). Test: `tests/test_nap_lai.py` (2 test: gỡ cả gói cha, `BO_QUA` giữ nguyên, module import sau `kiem_tra`, file lưu giữa lượt, file trang).

### 1.3 `BO_QUA` (`nap_lai.py:26-28`) — không bao giờ gỡ

| Module | Lý do giữ một bản | Sửa file thì |
|---|---|---|
| `core.nap_lai` | giữ `_mtime` (ảnh chụp) | khởi động lại |
| `core.runner` | giữ `_RUNNER`: tiến trình con đang chạy + luồng đọc log + bộ đệm log | khởi động lại |
| `__main__` | kịch bản chính của Streamlit (`ui/app.py` chạy dưới tên `__main__`) | — |
| `core.so_nen` | bộ ghi sổ nền: hẹn giờ + tiến trình con (09/11/2026) | khởi động lại |
| `kho.loi` | lớp lỗi kho dùng chung giữa các lượt đang chạy: tab khác F5 giữa lượt thì `except KhoLoi` cũ vẫn bắt được lỗi do gói vừa nạp lại ném (rà soát T5-203; test `tests/test_rs_giao_dien.py:745-771`) | khởi động lại |

Phải khởi động lại `chay_giao_dien.bat` khi sửa: `ui/core/runner.py`, `ui/core/nap_lai.py`, `ui/core/so_nen.py`, `scripts/kho/loi.py`, `.streamlit/config.toml` (CLAUDE.md:13, docs/bao-tri.md:54), `requirements.txt` (README.md:144), và chính `chay_giao_dien.bat`. **LỆCH**: README.md:144 thiếu `so_nen.py`; docs/loi-thuong-gap.md:211 còn ghi thông báo cũ "Đã nạp lại code".

Lưu ý: file của module trong `BO_QUA` vẫn được theo dõi mtime — sửa nó làm mọi module *khác* bị gỡ và hiện thông báo "đã cập nhật", nhưng chính nó vẫn là bản cũ.

### 1.4 Trạng thái cấp tiến trình nằm NGOÀI `BO_QUA` (bị tạo lại khi nạp lại)

Người dựng máy chủ mới cần biết các thứ này mất / nhân đôi sau một lần nạp lại (chỉ xảy ra ở máy chạy mã nguồn; bản đóng gói `.pyd` không đổi file nên không nạp lại):

| Ở đâu | Trạng thái | Hậu quả khi module bị gỡ rồi import lại |
|---|---|---|
| `scripts/quy_chu.py:38-40, 204-206, 209-244` | Hàng chờ ghi nền quy chủ `_TT`, luồng `gtdd-quy-chu`, khóa `_KHOA_NK` / `_KHOA_FILE` | Luồng cũ vẫn chạy với `_TT` cũ (việc chờ không mất) nhưng `trang_thai()` của module mới báo trống; hai luồng cũ / mới dùng hai khóa khác nhau (chỉ còn hàng rào so `(mtime, cỡ)` trước khi ghi — `:193-195`) |
| `ui/core/tracker_io.py:167`, `ui/core/ban_do.py:325`, `scripts/ocr/review.py:373`, `scripts/config.py:194` | Khóa nạp–sửa–ghi cấp module | Yêu cầu đang chạy giữ khóa cũ, yêu cầu mới lấy khóa mới |
| `ui/core/kho_ui.py:57-63` | Nhớ đệm kho, luồng nền đọc lại, tiến trình `kho_dang_nhap.py` đang chờ (`_dang_nhap`) | Mất nhớ đệm; mất tay nắm tiến trình đăng nhập |
| `scripts/ocr/toa_do.py:56-57` | Engine RapidOCR + `RLock` | Dựng lại engine (vài giây, thêm RAM) |
| `scripts/da_lam.py:42`, `ui/core/commands.py:88`, `scripts/kho/kho.py:68-69`, `scripts/kho/__init__.py:77`, `ui/core/paths.py:319` | Nhớ đệm nhỏ | Tính lại |
| `scripts/config.py` (toàn module) | Địa bàn đang làm (`DIA_BAN`, mọi hằng đường dẫn — `dat_dia_ban` `:850-859`) | Import lại đọc `data/cau_hinh.json` (`:979`) → đúng địa bàn **nếu** lần đổi gần nhất gọi `luu=True` (giao diện luôn làm vậy: `ui/app.py:464, 498, 564`) |

**Lỗi tiềm ẩn đã thấy (CẦN KIỂM, nên sửa khi chuyển):** module trong `BO_QUA` import module nạp lại được ở cấp module — `ui/core/so_nen.py:24` và `ui/core/runner.py:18` đều `from core import paths`. Sau một lần nạp lại, `so_nen.paths.config` là bản `config` **cũ**; người dùng đổi địa bàn sau đó thì `so_nen._chay_script` (`:34, 38-39`) và `doc_tom_tat` (`:135`) vẫn tính theo địa bàn cũ. `runner` chỉ dùng hằng (`paths.SCRIPTS / ROOT / PYTHON`, `LOG_DIR`) nên không sao.

### 1.5 Muốn giữ "sửa `.py` → tải lại trang là có bản mới, việc đang chạy và hàng ghi nền không mất" trong FastAPI

Dùng lại nguyên được: `module_cuc_bo`, `_chup`, `chup`, `kiem_tra`, `_tuong_doi`, biến `BO_QUA` / `GOC` (thêm thư mục và tên module mới). `file_trang` trả `[]` khi không còn `ui/app.py` / `ui/views/` — vô hại. `_xoa_cache_trang` tự bỏ qua khi không có Streamlit (xóa được).

Phải làm thêm (**ĐỀ XUẤT**):

1. **Không dùng `uvicorn --reload`**: nó khởi động lại cả tiến trình → `atexit` của `JobRunner` (`runner.py:38`) `taskkill` việc đang chạy, hẹn giờ của `so_nen` bị hủy (`so_nen.py:112-118, 129`).
2. FastAPI gắn hàm xử lý vào tuyến lúc dựng app → gỡ module khỏi `sys.modules` **không** đổi hàm đang gắn. Hai cách:
   - **A (khuyên dùng)** — vỏ ASGI không bao giờ nạp lại (một lớp có `__call__(scope, receive, send)` chuyển cho `self.app`); khi `kiem_tra()` báo có file đổi thì `importlib.import_module(...)` lại module dựng app và gọi `tao_ung_dung()` để thay `self.app`. Yêu cầu đang chạy đi nốt trên app cũ, yêu cầu mới dùng app mới; trình xử lý lỗi và lớp lỗi được dựng lại cùng lúc.
   - **B** — app cố định, mỗi tuyến là hàm mỏng `import` module xử lý **trong thân hàm** (kiểu `ung_dung.py` của máy chủ tiếp nhận đọc `await request.json()` rồi tự kiểm, không dùng model pydantic ở chữ ký).
3. Module vỏ + module dựng vỏ + kịch bản khởi động phải vào `BO_QUA` và **không** import module nạp lại được ở cấp module (xem lỗi tiềm ẩn 1.4).
4. Gọi `kiem_tra()` ở **yêu cầu tải trang** (tải `index.html` hoặc một lời gọi "khởi động" của SPA), không ở mọi lời gọi API (SPA thăm dò log mỗi giây); bọc trong một `threading.Lock` (hiện `kiem_tra` không khóa — hai lượt Streamlit đồng thời cũng chạy được nó cùng lúc).
5. Thay `st.cache_data.clear()` (`ui/app.py:175`) bằng xóa nhớ đệm phía máy chủ; trả cho SPA cờ "vừa nạp lại" để hiện đúng câu **"Đã cập nhật giao diện bản mới"**.
6. Quyết định số phận trạng thái ở bảng 1.4: tối thiểu đưa hàng chờ ghi nền của `quy_chu` sang module giữ một bản (hoặc thêm `quy_chu` vào `BO_QUA` và chấp nhận sửa nó phải khởi động lại).
7. Trong test phải **tắt** nạp lại (tham số `nap_lai=False` của hàm dựng app): xem bẫy ở mục 8.4.
8. Mã giao diện (Vue) không qua cơ chế này: bản build tĩnh đổi trên đĩa thì F5 là có nếu `index.html` trả `no-store`; còn "sửa file `.vue` → F5" cần bước build hoặc máy chủ dev của Nuxt — câu hỏi mở ở mục 12.

---

## 2. Chạy việc (`ui/core/runner.py`, `commands.py`, `logview.py`, kèm `tien_trinh.py`)

### 2.1 Vòng đời `JobRunner` (`runner.py:23-132`)

1. `get_runner()` (`:138-143`) tạo một `JobRunner()` duy nhất lưu ở biến module `_RUNNER` (`:135`). Sống suốt tiến trình nhờ `core.runner` nằm trong `nap_lai.BO_QUA`. **LỆCH**: docstring `runner.py:4, 139` nói "bọc `st.cache_resource` ở tầng app (xem app.py)" — **không có chỗ nào bọc**; `ui/app.py:213` gọi thẳng `get_runner()`, các trang cũng vậy. `runner.py` không import Streamlit.
2. `__init__(python=None, log_dir=LOG_DIR)` (`:24-38`): `python` = `paths.PYTHON` (`ui/core/paths.py:24`: biến `GTDD_PYTHON` hoặc `sys.executable`); `LOG_DIR` = `config.HE_THONG_LOG_UI` = `data/_he_thong/log_giao_dien` **tính lúc import** (`:20`); đăng ký `atexit.register(self.stop)` (`:38`).
3. `start(label, script, args, extra_env=None)` (`:66-83`), tất cả trong `self._lock`:
   - đang có việc → `RuntimeError('Đang chạy: <nhãn>. Dừng việc đó hoặc chờ xong.')` (`:69-70`);
   - xóa bộ đệm log, ghi `label`, `argv = [script, *args]`, `started_at`, đặt `ended_at = returncode = None`;
   - file log `<log_dir>/<YYYYmmdd_HHMMSS>_<tên script không đuôi>.log` (`:75`);
   - lệnh `[python, '-X', 'utf8', scripts/<script>, *args]` (`:77`), `cwd` = gốc dự án, `stdout=PIPE`, `stderr=STDOUT`, `text`, `encoding='utf-8'`, `errors='replace'`, `bufsize=1`, Windows: `CREATE_NEW_PROCESS_GROUP` (`:78-80`); không qua shell;
   - luồng daemon `_pump` (`:81-82`).
4. `_pump` (`:85-97`): mỗi dòng stdout → bộ đệm `_lines` (`deque(maxlen=5000)`, `:30`) **và** file log; hết thì thêm dòng `--- kết thúc, mã thoát <N> ---` vào cả hai (`:93-96`), rồi `_reap()`.
5. `_reap` (`:99-105`): dưới khóa, tiến trình đã thoát mà `ended_at is None` → ghi `ended_at`, `returncode`, `_finished += 1` (kiểm-rồi-gán dưới khóa để một việc chỉ đếm một lần — T4-109, test `tests/test_rs_giao_dien.py:710-734`).
6. `stop()` (`:107-123`): Windows `taskkill /PID <pid> /T /F` (cả cây — Bước 4 dùng `ProcessPoolExecutor`, `soffice` là con), hệ khác `terminate()`; chờ 10 s rồi `kill()`; thêm dòng `--- đã dừng theo yêu cầu ---` **chỉ vào bộ đệm** (không vào file); trả `True` / `False` (không có gì để dừng). MicroStation ngầm do DCOM sinh **không thuộc cây** — trang Bản đồ tắt theo PID đã ghi (`ui/views/5_ban_do.py:892-900`, docs/giao-dien.md:134).

### 2.2 Một việc một lúc

- Cho **cả ứng dụng**, kể cả việc không phải bước: Đọc bản đồ, Báo cáo ngày, việc quản trị kho, Đẩy tiếp lên kho (bảng 2.5).
- Trang khác thấy việc đang chạy thì khóa nút: nút **▶ Chạy** `disabled` kèm lý do "Đang có việc chạy — chờ xong hoặc dừng ở thanh trên." / "Đang có việc chạy ở trang khác — chờ xong hoặc dừng ở trang đó." (`ui/trang/chay_buoc.py:649-655`); thanh bên khóa đổi địa bàn / thôn khi `runner.is_running()` (`ui/app.py:311-576`).
- `commands.viec_thuoc(status)` (`commands.py:52-64`) suy (luồng, bước) từ `argv` (mở gói `chay_tren_kho.py … -- <script>` bằng `tien_trinh.mo_goi_kho` `:38-42`) — đúng cả khi việc được bấm ở tab khác; `don_vi_cua_viec` (`:67-74`) lấy `--don-vi` của Bước 0 / 4 đang chạy để khóa khung tải hồ sơ.
- Không có hàng đợi trong `JobRunner`. Trang Tiếp nhận tự giữ **hàng đợi thôn chờ OCR trong `st.session_state['tn_hang_doi']`**, một fragment 3 giây ở trình duyệt đẩy việc kế khi runner rảnh (`ui/views/10_tiep_nhan.py:359-385`) — đóng tab là hàng đợi dừng. Máy chủ mới phải chọn: giữ kiểu này ở SPA, hay đưa hàng đợi về máy chủ.
- Việc dài **không** qua runner (chạy ngay trong lượt trang): đọc mã cả thư mục PDF của trang Đổi tên (`doi_ten_gcn.doc_thu_muc(..., sau=…, song_song=k)`, `ui/views/11_doi_ten_gcn.py:137-148`, có thể nhiều phút, dùng `ProcessPoolExecutor`), tải lên kho, chuyển đổi LibreOffice. `scripts/doi_ten_gcn.py:324-338` (`_khong_nap_lai_module_chinh`) giấu `__file__` / `__spec__` của `__main__` vì dưới Streamlit `__main__` là `ui/app.py` và tiến trình con kiểu spawn sẽ chạy lại cả ứng dụng — dưới uvicorn bẫy này đổi dạng (kịch bản khởi động phải có `if __name__ == '__main__': main()`).

### 2.3 Log

- Hai nơi: file trên đĩa (đủ) và bộ đệm 5000 dòng cuối trong bộ nhớ (`tail(n=400)` `:60-63` trả chuỗi nối `\n`). Giao diện đọc `tail(400)` cho tiến độ, `tail(3000)` cho khung log, `tail(5000)` cho bản tải / kết quả đọc bản đồ.
- Không có chỉ số dòng tuyệt đối → không lấy "phần mới từ vị trí X" được; hiện trang vẽ lại cả đoạn mỗi giây (`chay_buoc.py:753-765`). **ĐỀ XUẤT**: thêm bộ đếm tổng số dòng vào `JobRunner` để API trả phần tăng thêm (sửa `runner.py` → khởi động lại).
- Tải log: `logview.ten_tai(path)` (`logview.py:195-197`) đổi đuôi `.txt`; `logview.noi_dung_tai(path, dang_ghi='')` (`:200-211`) đọc file **lúc bấm**, so với bộ đệm của việc hiện tại lấy bản nhiều dòng hơn, trả bytes UTF-8 **có BOM**; file mất → một dòng `(không đọc được file log …)`.
- Trang không liệt kê các lần chạy cũ (bỏ 03/11/2026) — file vẫn nằm ở `data/_he_thong/log_giao_dien/`.

### 2.4 Biến môi trường truyền cho tiến trình con

`runner.py:76`: `{**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1', **extra_env}`.

- **`GTDD_DIA_BAN`** — địa bàn không đi qua tham số dòng lệnh: `commands.moi_truong_chay()` (`commands.py:293-295`) trả `{'GTDD_DIA_BAN': config.DIA_BAN}`; script đọc qua `config.chon_dia_ban` (`scripts/config.py:125-134`: biến môi trường > `data/cau_hinh.json` > None).
- Kế thừa từ tiến trình máy chủ: khóa OCR `NINE_ROUTER_API_KEY` (đã được `config.load_local_secrets()` nạp vào `os.environ` lúc import — `scripts/config.py:20-42`), `KHO_BACKEND`, `GTDD_DATA_ROOT`, `GTDD_KHO_*`, `GTDD_MAY`… Khóa **không bao giờ** vào tham số hay log (`chay_buoc.py:661-662`).
- Bộ chạy kho (`scripts/chay_tren_kho.py`) tự đặt thêm cho script bên trong: `GTDD_DATA_ROOT` = vùng tạm, `GTDD_KHO_VIEC`, `GTDD_KHO_VAI` (docs/kien-truc.md:244).

Bảng biến môi trường của cả hệ (để máy chủ mới không đặt trùng tên):

| Biến | Đọc ở | Nghĩa |
|---|---|---|
| `GTDD_DIA_BAN` | `config.py:128` | địa bàn `<tinh>/<phuong>`, đè `cau_hinh.json` |
| `GTDD_TDP` | `config.py:185` | thôn / TDP đang làm, đè `cau_hinh.json["tdp"]` |
| `GTDD_DATA_ROOT` | `config.py:976-977` | thư mục **chứa** `data/` (mặc định gốc dự án); có biến này thì `chan_chay_thang_tren_kho` coi là đang chạy trong bộ chạy kho (`:948-958`) |
| `KHO_BACKEND` | `kho/__init__.py:42-64` | `local` / `drive`; > `cau_hinh.json["kho"]` > mặc định (`local`; bản đóng gói `drive`; bản chỉ Rà soát / chỉ Đổi tên luôn `local`) |
| `GTDD_KHO_EMAIL`, `GTDD_KHO_GOC_ID`, `GTDD_KHO_TAM` | `config.py:1079-1097` | đè tài khoản kho, thư mục gốc, vùng tạm (`C:\GTDD_TAM`) |
| `GTDD_KHO_VIEC`, `GTDD_KHO_VAI` | `kho/__init__.py:39, 101-110` | bộ chạy kho đặt cho script bước |
| `GTDD_MAY` | `kho/__init__.py:73-74`, `quy_chu.py:54-56` | tên máy ghi vào nhật ký / khóa |
| `GTDD_MAY_CHU_IP` | `may_chu/mang.py:13-14` | IP in vào mã QR khi máy nhiều card mạng |
| `GTDD_DON_VI` | `ocr/validate.py:624` | thôn của phiên, Bước 4 đặt cho tiến trình con |
| `GTDD_PYTHON` | `ui/core/paths.py:24` | Python chạy script (khác Python của giao diện) |
| `GTDD_NGUOI` | `bao_cao_ngay.py:642` | Gmail người chạy báo cáo ngày |
| `NINE_ROUTER_API_KEY` | `config.py:1023-1024`, `ocr/llm_ocr.py:65-67` | khóa OCR |
| `GTDD_KHAY_THANG`, `GTDD_CHE_DO`, `GTDD_BAT`, `GTDD_GOC`, `GTDD_PY`, `GTDD_BAO` | `chay_giao_dien.bat` | nội bộ file khởi động (mục 5) |

### 2.5 Ai gọi `runner.start`

| Nơi gọi | Nhãn (`label`) | Script | `extra_env` |
|---|---|---|---|
| `ui/trang/chay_buoc.py:664` | `commands.nhan_buoc(stage, luong)` — `STAGES[stage][1]`, riêng Bước 0: `Bước 0 — Kiểm tra · <tên luồng>` (`commands.py:36-40`) | script của bước, hoặc `chay_tren_kho.py` ở chế độ kho | `moi_truong_chay()` |
| `ui/views/10_tiep_nhan.py:379` | nhãn Bước 4 | `4_ocr_processor.py --don-vi <thôn> --engine llm` | `moi_truong_chay()` |
| `ui/views/5_ban_do.py:805` | `'Đọc bản đồ'` (`:746`) | `xuat_ban_do.py --bo <bộ> …` hoặc `chay_tren_kho.py --buoc ban_do -- xuat_ban_do.py …` | `{'GTDD_DIA_BAN': …}` |
| `ui/views/7_bao_cao_ngay.py:79` | `'Báo cáo ngày'` (`:16`) | `bao_cao_ngay.py --dia-ban <địa bàn>` | `{'GTDD_DIA_BAN': …}` |
| `ui/views/8_quan_tri_kho.py:50` | `quan_tri_kho.NHAN[...]` (`ui/core/quan_tri_kho.py:12`) | script quản trị kho | không |
| `ui/core/kho_ui.py:1051` | `'Đẩy tiếp kết quả lên kho'` | `chay_tren_kho.py --tiep-tuc` | `moi_truong_chay()` |

### 2.6 API công khai của `runner.py`

| Tên | Dòng | Tác dụng |
|---|---|---|
| `LOG_DIR` | 20 | thư mục log mặc định (tính lúc import) |
| `JobRunner(python=None, log_dir=LOG_DIR)` | 23-38 | một bộ chạy; test tạo riêng với `log_dir=tmp_path` |
| `.is_running()` | 41-42 | có tiến trình con còn sống |
| `.finished_count()` | 44-47 | số việc đã kết thúc — các trang dùng làm **khóa vô hiệu nhớ đệm** (`ui/core/kho_ui.py:131-151`, `ui/views/7_bao_cao_ngay.py:191`, `ui/views/5_ban_do.py:1067`) |
| `.status()` | 49-58 | `{'running', 'label', 'argv', 'elapsed' ("M phút S giây"), 'returncode', 'log_file'}` |
| `.tail(n=400)` | 60-63 | n dòng cuối của bộ đệm |
| `.start(label, script, args, extra_env=None)` | 66-83 | chạy; đang bận → `RuntimeError`; trả đường dẫn file log |
| `.stop()` | 107-123 | dừng cả cây tiến trình |
| `.wait(timeout=None)` | 125-132 | chờ xong (test) |
| thuộc tính đọc trực tiếp | — | `.label` (`5_ban_do.py:834`), `.started_at` (`chay_buoc.py:384`, `5_ban_do.py:881`), `.ended_at` (`ui/app.py:231`) |
| `get_runner()` | 138-143 | singleton tiến trình |
| `wait_until(pred, timeout=10.0, step=0.1)` | 146-153 | tiện ích test |

Dính Streamlit: **không có** trong `runner.py`, `commands.py`, `logview.py`, `tien_trinh.py`. Phía trang dùng runner qua fragment tự làm mới: tiến độ 1 s (`chay_buoc.py:379-402`), log 1 s (`:753-765`), khối trạng thái thanh bên 3 s (`ui/app.py:243, 612-615`), dừng luôn qua hộp **⏹ Dừng** → **Xác nhận dừng** (`chay_buoc.py:395-401`; nhãn chung mọi trang — docs/bao-tri.md:64).

### 2.7 `commands.py` — dựng dòng lệnh từng bước

`build_argv(stage, p)` (`:137-160`) → `(script, args, warnings)`; không chạy gì, không chứa khóa. Thiếu điều kiện → `ValueError` với câu tiếng Việt (trang hiện qua `thong_bao`). Bảng bước / luồng: `STAGES` `:19-26`, `LUONG` `:29-32` (`excel`: bước 0,1,2,3, url `luong_excel`; `ocr`: bước 4,5, url `luong_ocr`), `LUONG_CUA_BUOC` `:33`, `buoc_ke` `:43-49`, `loc_dot_theo_luong` `:77-84`.

- Trước khi dựng: `_chuan_p` (`:126-134`) đưa `run_id`, `dot`, `batch_id`, `da_xu_ly_sheet` về NFC, `tdp` / `don_vi` về NFC + gộp khoảng trắng; đường dẫn file giữ nguyên.
- Chế độ kho (`_che_do_kho() == 'drive'`, `:144-157`): bọc thành `chay_tren_kho.py --buoc <N> [--dot <phiên>] -- <script> <tham số>`, mọi đường dẫn tuyệt đối trong địa bàn đổi thành `kho:<đường dẫn trong địa bàn>`; ngoài địa bàn → `ValueError('… nằm ngoài thư mục địa bàn — trên kho Drive chỉ dùng được file trong địa bàn')`; thêm cảnh báo "Chế độ kho Drive: kéo đầu vào về vùng tạm, chạy, đẩy kết quả lên kho rồi xóa bản trên máy".
- `p['lenh_vua_xong']` (`:158-159`): lệnh Bước 1 trùng hẳn lệnh vừa chạy thì bỏ cảnh báo "sẽ bị ghi đè".

| Bước | Khóa của `p` → tham số | Lỗi (`ValueError`) / cảnh báo chính |
|---|---|---|
| 0 (`:174-195`) | `luong` → `--luong`; luồng ≠ ocr: `moi`/`cu`/`da_xu_ly` → `--moi --cu --da-xu-ly`; luồng ≠ excel: `don_vi` → `--don-vi`, `incoming` → `--incoming`; `dot`/`run_id`/`batch_id` → `--dot`; `sap_xep` → `--sap-xep`; `da_xu_ly_sheet` ≠ `BIEU 01` → `--da-xu-ly-sheet` | `Luồng không hợp lệ: …`; cảnh báo "Chưa chọn File TDP mới — Bước 0 sẽ báo ✗ …", "Chưa có đơn vị OCR — chọn thôn / TDP ở ô "Thôn / TDP" của thanh bên; …" (nút Chạy vẫn bấm được, script tự báo ✗) |
| 1 (`:196-219`) | `--moi --cu --da-xu-ly [--da-xu-ly-sheet] --dot <run_id> --tdp` | "Bước 1 cần file TDP mới", "Bước 1 cần mã phiên", "Bước 1 cần tên tổ dân phố"; cảnh báo ghi đè kết quả cũ, không có file cũ, không lọc thửa đã xử lý |
| 2 (`:220-225`) | `--input dot/<run_id>/phan_loai/PHAN_LOAI_DAT.xlsx` | "Bước 2 cần chọn phiên Bước 1"; cảnh báo sổ đã có |
| 3 (`:226-231`) | `--dot <run_id>` | "Bước 3 cần mã phiên (…)", "Chưa có sổ theo dõi (chạy Bước 2 trước)" |
| 4 (`:232-266`) | `phan_tich_lai` / `chi_tao_ra_soat` → `--dot <batch_id> --phan-tich-lai` / `--chi-tao-ra-soat`; còn lại `--don-vi`, `loai == 'ddk'` → `--loai ddk`, `--engine` (mặc định `llm`), `--workers`, `sap_xep is False` → `--khong-sap-xep`, `--ke-ca-da-lam`, `ghi_de` → `--ghi-de` | "Bước 4 cần chọn phiên đã OCR", "Bước 4 cần đơn vị OCR — chọn một thôn để OCR ở ô "Thôn / TDP" của thanh bên", `config.loi_don_vi(...)`, "OCR đơn đăng ký chưa chạy được trên kho Drive …", "OCR đơn đăng ký cần mã xã của địa bàn — …", "Tesseract đang tắt (…): chỉ dùng engine llm"; cảnh báo Ép chạy lại |
| 5 (`:267-287`) | `batch_ids` nhiều phiên → `--dot a b c`; một phiên → `--dot x`, `--ra-soat <bảng>` (khi tên khác `ra_soat.xlsx`), `--tach-chua-dat`, `--xuat-ho-so theo-ho-so` hoặc `--xuat-ho-so chung` | "Bước 5 cần chọn phiên Bước 4 (— chọn ít nhất một thôn)", các câu "chưa chạy được trên kho Drive" |

Hàm phụ cần đưa lên API: `ket_noi_ocr()` (`:91-100`, gọi mạng tới 9router tối đa 3 s, nhớ 30 s — phải chạy ngoài vòng sự kiện), `cau_don_vi(tt, ep)` (`:103-113`), `ket_qua_duong_dan(stage, p)` (`:298-313`).

### 2.8 Rút tiến độ / kết quả từ log

Phân vai (đề bài gọi chung là logview): **`logview.py` chỉ dựng phần hiển thị**; tiến độ và kết quả do **`ui/core/tien_trinh.py`** đọc.

`logview.py`:
- `classify(line)` (`:65-87`) → lớp CSS: `dim` (dòng trống / nhiễu `NOISE` `:57`), `sub` (`↳`), `err` (`✗`, `Traceback`, `Error…`, `CHƯA ĐẠT`), `warn` (`⚠`), `ok` (`✓`, `✅`), `done` (`⏱`), `step` (`[…]`), `rule` (`===`, `---`), `bullet` (`•`, `-`, 📁 📄 📊).
- Gom theo hồ sơ Bước 4: biểu thức `PAGE_RE`, `START_RE`, `ERR_RE`, `DONE_RE` (`:59-62`); `nhom_ho_so(lines)` (`:110-136`) trả danh sách có cấu trúc `('line', text)` / `('group', {ma, lines, done, pages, loi, tong, err, err_tail})`; `nhom_chi_tiet(items)` (`:175-186`) gom dòng `↳` dưới dòng `⚠` thành `('list', {dau, con})`.
- `chi_canh_bao(text)` (`:159-172`): bộ lọc **Chỉ cảnh báo & lỗi**.
- `render(text, hide_noise=True, gom_ho_so=True)` (`:214-222`) → chuỗi HTML tự chứa (CSS `:23-35` nền tối `#0f172a`, khung `#gtdd-log`, JS `:37-55` nhớ vị trí cuộn và khối đang mở trong `sessionStorage['gtdd_log_view']`), nhúng bằng iframe (`ui/trang/nhung.py`). **ĐỀ XUẤT**: API trả cấu trúc của `nhom_chi_tiet(nhom_ho_so(...))` + lớp của `classify` để Vue vẽ; hoặc trả nguyên HTML của `render()` cho iframe `srcdoc` (giống hệt hiện nay, ít việc nhất).

`tien_trinh.py`:
- `doc_tien_do(lines, giay_troi=None, kho=False)` (`:109-147`): `i/N` từ dòng `• [i/N]` cuối (`RE_DONE` `:18`), pha từ dòng `[k] …` cuối (`RE_PHA` `:19`), xong khi gặp `--- kết thúc, mã thoát N ---` (`RE_KET_THUC` `:20`) hoặc `✅`; pha bộ chạy kho từ dòng mốc `[kho] …` (`RE_PHA_KHO` `:24`, `PHA_THEO_DONG_KHO` `:25`); ETA = `giay_troi / i × (n − i)`; trả `{'i','n','pha','pha_kho','xong','eta_giay','thong_diep'}`.
- `tom_tat_log(lines, so_loi=3)` (`:157-172`): 3 dòng lỗi cuối, dòng `✅` + dòng thống kê sau nó, mã thoát.
- `tom_tat_ocr_don_vi` (`:183-203`) + `cau_ket_qua_ocr_don_vi` (`:206-222`): câu "Đã OCR thêm K hồ sơ, bỏ qua M đã có — phiên … có G hồ sơ." …
- `trang_thai_dot(ma_dot)` (`:45-69`), `nhan_thanh_buoc` (`:83-86`), `thanh_pha_kho` (`:150-154`), `gio_may` (`:98-106`), `uoc_thoi_gian_ocr` (`:225-229`), `SCRIPT_BUOC` (`:34-35`).
- Việc Đọc bản đồ có bộ đọc riêng: `ui/core/ban_do.py` `viec_doc` `:827`, `trang_thai_doc` `:844`, `ket_qua_doc` `:910`, `tom_tat_ket_qua` `:966`.

Dòng lỗi lấy từ log đi qua `thong_bao.dong_log` trước khi hiện (`chay_buoc.py:726-729`). **LỆCH**: docs/giao-dien.md:149 còn ghi khung lỗi có "(mã thoát N)"; code (`chay_buoc.py:726`) không còn.

### 2.9 Cần gì cho API "việc" (**ĐỀ XUẤT**)

- `GET` trạng thái: `running`, `label`, `elapsed`, kết quả (xong / lỗi / chưa), `(luồng, bước)` từ `viec_thuoc`, đơn vị từ `don_vi_cua_viec`, `finished_count`, tiến độ `doc_tien_do(tail(400))`. **Không trả `argv`, đường dẫn file log, mã thoát** ra trang (quy ước không lộ lệnh — docs/giao-dien.md:135, 473).
- `POST` chạy: nhận `(stage, p)` → `build_argv` → `start(...)`; `ValueError` → 422, `RuntimeError` (đang bận) → 409, đều qua `thong_bao.cau_loi`.
- `POST` dừng; `GET` log (đoạn cuối / phần tăng thêm / bản tải `.txt` có BOM).
- Trạng thái theo tab hiện nằm ở `st.session_state` (`viec_cuoi` — `chay_buoc.py:665`, `doc_xong_da_xem` — `ui/app.py:231`) phải chuyển về phía SPA.

---

## 3. Ghi nền (`ui/core/so_nen.py`)

### 3.1 Làm gì

Trang Rà soát OCR, sau mỗi lần lưu dòng có trạng thái **Đã kiểm** / **Loại bỏ**, hẹn ghi sổ theo dõi ở nền thay vì chờ Bước 5 (người dùng chốt 09/11/2026). Việc ghi do một **tiến trình con riêng** làm:

`python -X utf8 scripts/5_export_ocr_report.py --dot <phiên> --chi-cap-nhat-so [--ra-soat <bảng>]` (`_chay_script` `:32-45`) — **không qua `JobRunner`** nên nút Lưu không bị khóa và Bước 4 / 5 bấm tay vẫn chạy được (`:6`). `cwd` = gốc dự án; môi trường như runner + `GTDD_DIA_BAN`; Windows `CREATE_NO_WINDOW`; stdout + stderr ghi đè `dot/<phiên>/log/cap_nhat_so.log` (dòng đầu `# <giờ> 5_export_ocr_report.py <tham số>`). Script ghi tóm tắt `dot/<phiên>/log/cap_nhat_so.json` qua file tạm + `os.replace` (`scripts/5_export_ocr_report.py:425, 437-457`).

### 3.2 Hàng đợi và nhịp gom

- Không phải hàng đợi FIFO: một `dict` `{phiên: trạng thái}` (`GhiSoNen._viec` `:55`, khuôn `_moi()` `:57-60`: `timer, ra_soat, ban, dang_chay, lai, hen_luc, xong_luc, ma_thoat, loi`).
- `hen(phien, ra_soat=None, ban=None)` (`:62-71`): đặt lại hẹn giờ `GOM_GIAY = 60` giây (`:26`; nạp sổ 28 nghìn dòng mất ~7 s) kể từ **lần lưu cuối**; đang chạy thì chỉ bật cờ `lai`.
- `_den_gio` (`:82-103`): tới giờ → gọi `ban()`; `True` (runner đang chạy Bước 4 / 5 trên chính phiên này) thì hoãn thêm một nhịp; `ban()` ném lỗi coi như không bận ("runner hỏng không được làm mất lần ghi", `:88-89`); chạy xong mà `lai` bật thì hẹn lại với bảng / `ban` của lần lưu mới nhất.
- `trang_thai(phien)` (`:105-110`) → `{'cho','dang_chay','hen_luc','xong_luc','ma_thoat','loi'}`; `dung()` (`:112-118`) hủy mọi hẹn giờ; `bo()` (`:124-130`) singleton + `atexit.register(_BO.dung)`.
- `doc_tom_tat(phien)` (`:133-139`) đọc `cap_nhat_so.json`; `cau_trang_thai(tt, tom_tat, gom_giay)` (`:148-180`) dựng một câu cho thanh trạng thái trang Rà soát. Các câu cố định: "Sổ theo dõi: đang ghi…", "Sổ theo dõi: ghi sau 60 giây kể từ lần lưu cuối", "Sổ theo dõi: lần ghi nền không chạy được — xem log/cap_nhat_so.log của phiên", "Sổ theo dõi HH:MM: N thửa đánh dấu, … · K hồ sơ chờ kiểm hết dòng", "… không ghi được, sổ đang mở trong Excel — đóng Excel, lần lưu sau sẽ ghi" (bảng lý do `_LY_DO` `:142-145`).

### 3.3 Ai gọi

- Hẹn: `ui/views/3_ra_soat_ocr.py:566-568` — chỉ khi `SO_NEN` (`:23`: chế độ máy **và** địa bàn đã có file sổ) và trạng thái lưu khác "Chưa kiểm"; `ban` là hàm `runner.is_running() and <phiên> in runner.status()['argv']`.
- Hiện: `ui/views/3_ra_soat_ocr.py:321` nối `cau_trang_thai(bo().trang_thai(phiên), doc_tom_tat(phiên))` vào thanh tiến độ; câu chỉ đổi khi trang vẽ lại.
- Test: `tests/test_so_nen.py` (bộ gom nhịp với hàm chạy giả và `gom_giay` nhỏ; đường thật `_chay_script` với `GTDD_DATA_ROOT` trỏ cây tạm, gắn `ma_nguon`).

### 3.4 Cam kết an toàn dữ liệu (đúng theo code)

1. Mỗi phiên tối đa một tiến trình ghi tại một thời điểm; lần lưu giữa lúc đang ghi không mất (chạy lại sau).
2. Không ghi khi runner đang chạy việc trên cùng phiên (chiều ngược lại — runner bắt đầu Bước 5 lúc tiến trình nền đang ghi — **không** bị chặn ở đây; phía script có hàng rào `SoDaDoi`: sổ bị ghi nơi khác giữa chừng thì không ghi, lần lưu sau ghi lại).
3. Script chỉ ghi hồ sơ **đã rà soát hết dòng**; sổ đang mở trong Excel → mã thoát vẫn 0, lỗi nằm trong tóm tắt, lần lưu sau thử lại.
4. Lỗi tạo tiến trình con không ném ra trang: ghi vào `loi` (`:97-98`).
5. **Không bền qua tắt máy chủ**: hẹn giờ là luồng daemon, `atexit` chỉ hủy — lần lưu trong 60 giây cuối trước khi tắt chưa vào sổ cho tới lần lưu kế của phiên đó hoặc Bước 5 (Bước 5 thường vẫn đánh dấu lại đủ).
6. **Lỗi tiềm ẩn (CẦN KIỂM)**: địa bàn và thư mục phiên được tính **lúc chạy** (60 giây sau, `:34, 38-39`), không phải lúc hẹn; đổi địa bàn trong khoảng đó thì tiến trình nền chạy với `GTDD_DIA_BAN` mới và bảng `--ra-soat` của địa bàn cũ. Cộng với tham chiếu `config` cũ sau nạp lại (mục 1.4).

### 3.5 Cần gì để sống trong tiến trình FastAPI

- Thuần `threading` + `subprocess`, không Streamlit → dùng lại nguyên; giữ trong `BO_QUA`; một tiến trình uvicorn, một worker.
- Tuyến "lưu dòng rà soát" gọi `so_nen.bo().hen(phiên, bảng, ban=…)` với đúng điều kiện `SO_NEN` hiện có; tuyến trạng thái trả câu của `cau_trang_thai` (SPA phải tự hỏi lại định kỳ nếu muốn câu đổi mà không cần lưu).
- Khi tắt: gọi `bo().dung()` ở `lifespan` shutdown (ngoài `atexit`). **ĐỀ XUẤT** sửa cùng lúc: `hen()` nhận sẵn địa bàn + thư mục phiên đã chốt lúc lưu, và `so_nen` không giữ `paths` ở cấp module.
- Hàng ghi nền thứ hai — quy chủ trên trang Bản đồ (`scripts/quy_chu.py:203-244`: `xep_ghi`, `trang_thai`, `dung_ghi_nen`, gom `CHO_GOM_GIAY = 2.0` s, thử lại `THU_LAI_GIAY = 15.0` s) — cùng yêu cầu sống suốt tiến trình nhưng **chưa** nằm trong `BO_QUA`.

---

## 4. `.streamlit/config.toml` → thiết lập tương đương ở máy chủ FastAPI

| Thiết lập (dòng) | Giá trị | Tác dụng hiện nay | Tương đương phải có |
|---|---|---|---|
| `[server] address` (2) | `"127.0.0.1"` | chỉ máy này vào được | `uvicorn.run(host='127.0.0.1')` cố định trong code; cộng kiểm `Host` (mục 11) |
| `port` (3) | `8501` | cổng giao diện; ghi cứng ở nhiều chỗ (7 dòng của `.bat` — mục 5.3, `launch.json`, `.command`, tài liệu) | cổng của uvicorn; **ĐỀ XUẤT** một hằng `config` + test khớp như `MAY_CHU_CONG` |
| `headless` (4) | `true` | không tự mở trình duyệt, không hỏi email lần đầu | uvicorn không mở trình duyệt; `.bat` mở sau khi kiểm sức khỏe đạt |
| `fileWatcherType` (5) | `"none"` | tắt watcher, nạp lại do `nap_lai` | không `--reload`; cơ chế mục 1.5 |
| `maxUploadSize` (6) | `1024` (MB) | chế độ kho tải ZIP cả bộ hồ sơ quét từ trình duyệt (file nằm trong RAM) | Starlette **không có** giới hạn thân yêu cầu: tự kiểm `Content-Length` + đếm khi đọc; tuyến tải lên ghi thẳng ra đĩa (không giữ RAM); JSON giới hạn nhỏ. Bộ đọc multipart của Starlette 1.9 mặc định `max_files=1000`, `max_fields=1000`, phần không phải file tối đa 1 MB (`starlette/formparsers.py:151-163`) — tải cả thư mục trên 1000 file phải nâng giới hạn hoặc chia lô |
| `[browser] gatherUsageStats` (9) | `false` | không gửi thống kê | FastAPI không có; phía Nuxt tắt telemetry khi build, không gọi mạng ngoài lúc chạy (**CẦN KIỂM**) |
| `[client] toolbarMode` (12) | `"minimal"` | ẩn Deploy / menu lập trình viên | `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` như `scripts/may_chu/ung_dung.py:76` |
| `showErrorDetails` (13) | `"type"` | lỗi chưa bắt: trình duyệt chỉ thấy tên lỗi + câu chung, traceback ra cửa sổ lệnh (test `tests/test_rs_giao_dien.py:789-791`) | `debug=False` + trình xử lý `Exception` chung trả `{"loi": thong_bao.LOI_CHUNG}`, traceback ghi stderr; test API thay test đọc toml |
| `[theme]` (18-28) | `base="light"`, `primaryColor="#0d0d0d"`, `backgroundColor="#ffffff"`, `secondaryBackgroundColor="#f4f4f4"`, `textColor="#0d0d0d"`, `borderColor="#e5e5e5"`, `linkColor="#0d0d0d"`, `baseRadius="12px"`, `buttonRadius="full"`, `metricValueFontSize="26px"`, `font="sans serif"` | kiểu ChatGPT đen / trắng / xám (04/11/2026) | token giao diện của Nuxt UI (màu, bo góc 12 px, nút viên thuốc, số liệu 26 px, chỉ giao diện sáng) |
| (không đặt) `server.enableCORS` | mặc định `true` | chặn nguồn khác | **không** thêm `CORSMiddleware` |
| (không đặt) `server.enableXsrfProtection` | mặc định `true` | chống giả mạo yêu cầu | header tùy biến + kiểm `Origin` cho yêu cầu ghi (mục 11) |
| (không đặt) `server.maxMessageSize` | mặc định 200 MB | cỡ một thông điệp WebSocket | không áp dụng nếu dùng HTTP thuần |

Dòng lệnh trong `chay_giao_dien.bat` lặp lại bốn thiết lập (`--server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false`). Sửa `config.toml` phải khởi động lại. File này đang nằm trong danh sách chép vào gói (`dong_goi/dong_goi.py:59`).

---

## 5. Khởi động (`chay_giao_dien.bat`, 267 dòng)

### 5.1 Dạng file

Polyglot cmd + PowerShell: dòng 1 `<# :` mở chú thích khối PowerShell bao trọn phần cmd (dòng 1-71), dòng 72 `#>` đóng; phần PowerShell 73-267 được cmd gọi bằng `powershell … -Command "iex (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:GTDD_BAT)"` (ba lần: dòng 43, 48, 52). Ràng buộc: UTF-8 **không BOM**, xuống dòng **CRLF** (`.gitattributes`: `*.bat text eol=crlf`), phần cmd không được chứa `#>` nào khác, câu `echo` trong phần cmd viết không dấu.

### 5.2 Trình tự

Phần cmd:
1. Dòng 13-16: `chcp 65001`, `cd /d "%~dp0"`, tham số `khay` → `GTDD_KHAY_THANG=1`, `PYTHONUTF8=1`.
2. Dòng 18-24: `PY=python`; có `python\python.exe` (bản đóng gói) thì dùng nó, đặt `PYTHONNOUSERSITE=1`, xóa `PYTHONHOME` / `PYTHONPATH`.
3. Dòng 25-29: kiểm `import streamlit` → `Chua cai streamlit. Chay:  pip install -r requirements.txt`.
4. Dòng 31-35: kiểm phiên bản ≥ 1.52 → `Streamlit qua cu, can ban 1.52 tro len. Chay:  pip install -r requirements.txt --upgrade`.
5. Dòng 36-38: xuất `GTDD_BAT` (đường dẫn file), `GTDD_GOC`, `GTDD_PY`.
6. Dòng 41-45: có `GTDD_KHAY_THANG` → `GTDD_CHE_DO=khay`, chạy thẳng phần PowerShell (không `start`, không ẩn cửa sổ), thoát.
7. Dòng 47-54: `GTDD_CHE_DO=menu` → menu mũi tên; mã thoát 3 = thoát, 2 = `start "" /min powershell … -WindowStyle Hidden` với `GTDD_CHE_DO=khay`.
8. Chế độ 1 (cửa sổ đen), dòng 55-63: in địa chỉ; một PowerShell ẩn thăm dò sức khỏe mỗi giây tối đa 90 lần rồi mở trình duyệt (dòng 57); tạo thư mục log; `start /b` máy chủ tiếp nhận, stdout / stderr vào `data\_he_thong\log_giao_dien\tiep_nhan.log` (dòng 60); chạy Streamlit ở tiền cảnh (dòng 61); `pause`.
9. Nhãn `:bao` (dòng 64-71): in câu; chạy cùng Windows thì hộp thoại WinForms thay `pause` (câu truyền qua `GTDD_BAO`).

Phần PowerShell:
- Menu (89-118): ba mục, mã thoát = lựa chọn.
- Biến (123-133): `$url = 'http://127.0.0.1:8501'`, `$log` = `…\log_giao_dien\khay.log`, `$url_tn = 'http://127.0.0.1:8510'`, `$log_tn` = `…\tiep_nhan.log`, `$lnk` = shortcut trong thư mục Startup, `$da_tat` = `data\_he_thong\khay_khong_khoi_dong_cung_windows.txt`.
- Hàm (135-168): `Bao`, `Chay-An`, **`Dang-Song`** (GET `$url/_stcore/health` = 200), **`Tiep-Nhan-Song`** (GET `$url_tn/api/suc-khoe`), `Chay-Tiep-Nhan`, `Dang-Ky-Khoi-Dong`, `Doi-So-Shortcut`.
- 172-176: giao diện đang chạy sẵn → không chạy thêm; máy chủ tiếp nhận chết thì khởi động lại nó; mở trình duyệt (trừ khi chạy cùng Windows); thoát.
- 177-180: chạy Streamlit ẩn qua `cmd /c "<py> -X utf8 -u -m streamlit run … > khay.log 2>&1"` (ghi đè mỗi lần), rồi máy chủ tiếp nhận.
- 182-228: biểu tượng khay (`NotifyIcon`), menu **Mở giao diện** / **Mở nhật ký** / **Mở nhật ký tiếp nhận** / **Khởi động cùng Windows** (dấu tích) / **Thoát**; **Thoát** = `taskkill /PID … /T /F` cả hai cây (220-221).
- 195-216: Khởi động cùng Windows — shortcut `Bá Nin Land Documents.lnk` trong Startup của người dùng, đích `conhost.exe --headless "<file .bat>" khay`; chưa có shortcut và chưa có file đánh dấu → tự tạo; shortcut đang trỏ bản `.bat` khác → **ghi lại theo bản đang chạy**; bỏ tích → xóa shortcut + ghi file đánh dấu.
- 230-262: hẹn giờ 1 s — giao diện thoát → tắt máy chủ tiếp nhận, hộp thoại `Giao diện đã tắt. Xem nhật ký: …`, thoát; máy chủ tiếp nhận thoát → cảnh báo một lần; sức khỏe đạt → mở trình duyệt một lần; 90 giây chưa lên → cảnh báo.

Cổng: giao diện 8501 (ghi cứng), tiếp nhận 8510 (`config.MAY_CHU_CONG`, `scripts/config.py:1054`). File log: `khay.log` (chỉ chế độ khay), `tiep_nhan.log`, log từng việc của runner — đều ở `data\_he_thong\log_giao_dien\` **của thư mục chứa file `.bat`** (không theo `GTDD_DATA_ROOT`).

### 5.3 Dòng phải đổi khi thay `streamlit run` bằng uvicorn

| Dòng | Hiện có | Đổi thành |
|---|---|---|
| 4 | chú thích địa chỉ `http://127.0.0.1:8501` | giữ nếu giữ cổng |
| 25-29 | `"%PY%" -c "import streamlit"` + câu `Chua cai streamlit…` | kiểm `import fastapi, uvicorn` (và có thư mục web tĩnh đã build) + câu mới |
| 30-35 | kiểm Streamlit ≥ 1.52 + câu `Streamlit qua cu…` | bỏ, hoặc kiểm phiên bản tối thiểu của thư viện mới |
| 55 | `echo Mo trinh duyet tai http://127.0.0.1:8501 …` | giữ / đổi cổng |
| 56 | chú thích về `--server.headless false` | bỏ |
| 57 | `Invoke-WebRequest http://127.0.0.1:8501/_stcore/health` | đường dẫn sức khỏe mới (**ĐỀ XUẤT** `/api/suc-khoe` như máy chủ tiếp nhận, trả JSON có dấu nhận diện để không nhầm ứng dụng khác chiếm cổng) |
| 61 | `"%PY%" -X utf8 -m streamlit run ui\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false` | `"%PY%" -X utf8 scripts\<kịch bản máy chủ giao diện>.py` |
| 76-77 | chú thích "kiểm streamlit", "Streamlit chạy ngầm" | sửa chữ |
| 94 | tiêu đề menu có `http://127.0.0.1:8501` | giữ / đổi cổng |
| 125 | `$url = 'http://127.0.0.1:8501'` | giữ / đổi cổng |
| 140 | `"$url/_stcore/health"` trong `Dang-Song` | đường dẫn sức khỏe mới |
| 178 | `$lenh = "… -m streamlit run ui\app.py --server.address … --server.port 8501 --server.headless true --browser.gatherUsageStats false > …"` | lệnh uvicorn, giữ `-u` và chuyển hướng vào `khay.log` |

Giữ nguyên: dạng polyglot, menu, khay, Khởi động cùng Windows, phần máy chủ tiếp nhận (60, 142-149, 173, 180, 221, 239, 244-247).

File cùng họ phải đổi theo: `chay_giao_dien.command` (macOS, bản chỉ Rà soát: dòng 2, 17-20), `.claude/launch.json` (ba cấu hình `giao-dien` 8501, `giao-dien-thu` 8502, `giao-dien-kho` 8503 đều gọi `streamlit run`; file này **được git theo dõi**), `ui/app.py:4`.

Tài liệu nhắc đúng các câu / đường dẫn trên: README.md:22, 56; docs/giao-dien.md:29-32; docs/loi-thuong-gap.md:172-177; docs/HUONG_DAN_SU_DUNG.md:41, 44, 414-419, 511 (và phần tương ứng của `ui/core/huong_dan.py` — phải khớp từng chữ); docs/kien-truc.md:118; docs/dong-goi.md:7, 250.

### 5.4 Test đang canh nội dung file này

| Test | Canh gì | Bị ảnh hưởng |
|---|---|---|
| `tests/test_dong_goi.py:200-232` `test_chay_giao_dien_bat_polyglot_cmd_powershell` | không BOM, bắt đầu `<# :`, CRLF, đúng một `#>` và `\r\nexit /b\r\n#>\r\n`; `GTDD_CHE_DO=menu` / `khay`; chuỗi `iex (…)` xuất hiện **đúng 3 lần** ở phần cmd; `[Console]::ReadKey`; tham số `khay`; các chuỗi shortcut Startup; `setlocal`; `Show($env:GTDD_BAO,`; `if (-not $tu_khoi_dong) { Start-Process $url }`; `NotifyIcon`; `$env:GTDD_PY`; `may_chu_tiep_nhan.py`, `tiep_nhan.log`, cổng `config.MAY_CHU_CONG`, `/api/suc-khoe`, `$proc_tn`, `taskkill` hai cây, mục **Mở nhật ký tiếp nhận**; `mo_cong_tiep_nhan.ps1` trong `CHEP` + `CHI_WINDOWS`, không BOM | **dòng 224**: `'--server.headless true' in cmd` và không có `--server.headless false`; **dòng 225**: `ps.count('--server.port 8501') == 1` — phải viết lại |
| `tests/test_dong_goi.py:235-281` `test_chay_giao_dien_bat_dang_ky_khoi_dong_cung_windows` | trích bằng regex hai hàm `Dang-Ky-Khoi-Dong`, `Doi-So-Shortcut` và thân `$kd.add_Click({…})` rồi chạy thật | giữ nguyên hình dạng các khối này |
| `tests/test_rs_giao_dien.py:775-787` `test_t2_305_…` | `requirements.txt` có `streamlit>=1.52` **và** file `.bat` có chuỗi `(1, 52)` | bỏ / viết lại |
| `tests/test_rs_giao_dien.py:789-791` `test_t2_306_…` | `.streamlit/config.toml` `showErrorDetails == 'type'` | thay bằng test API |
| `tests/test_dong_goi.py:17-26, 184-197, 349-355` | `chon_file`: file khởi động nào vào gói nào; `.command` không có CR | sửa khi bỏ `.streamlit/` |
| `tests/test_tai_lieu_khop_ma.py:129, 271-276` | danh sách ngoại lệ: cờ `--headless` của conhost, nhãn menu khay | giữ |

**LỆCH**: docs/kien-truc.md:204 và docs/bao-tri.md:219 nói `test_dong_goi.py` kiểm cổng 8510 trùng nhau ở cả `.bat`, `.ps1` và `launch.json` — test chỉ đọc `.bat` và `.ps1`, không đọc `launch.json`.

---

## 6. Đóng gói (`dong_goi/dong_goi.py`, `docs/dong-goi.md`)

### 6.1 Hiện nay gói Streamlit thế nào

Nuitka **không gói Streamlit**: chỉ biên dịch mã của dự án ở chế độ module; Streamlit và mọi thư viện ngoài được `pip` cài nguyên vào `python/` của gói. Tám bước (`main()` `:279-449`):

1. Kiểm máy dựng (`:297-316`): Python đúng 3.13, thư mục dựng không dấu (mặc định `C:\GTDD_DONG_GOI`), có Nuitka, cây git sạch (trừ `--chua-commit`), môi trường MSVC `vcvars64.bat` (`env_msvc` `:191-200`).
2. Chép file theo `git ls-files` (`:324-335`) lọc bằng `chon_file` (`:89-92`): tiền tố trong `CHEP` (`:59-60`: `scripts/`, `ui/`, `.streamlit/`, `data/templates/`, `chay_giao_dien.bat`, `xuat_ban_do_ngam.bat`, `mo_cong_tiep_nhan.ps1`, `chay_giao_dien.command`), trừ `BO_QUA` (`:66` = `kho_thu_*.py` + `QUAN_TRI` `:64-65`), trừ file khởi động của hệ kia (`CHI_WINDOWS` / `CHI_MAC` `:62`); thêm `.secrets/google_client.json` (bản đầy đủ). **File không nằm trong git thì không vào gói.**
3. Trang Streamlit → hàm (`:337-342`): `ui/app.py` và `ui/views/*.py` được `trang_thanh_ham` (`:115-135`) bọc cả thân vào `ve()` (mọi tên gán cấp module thành `global`), ghi ra `ui/trang/_tr_<tên>.py`; file trang còn lại là vỏ 3 dòng (`vo_trang` `:138-139`). Vì vậy trang không được dùng `global` / `nonlocal`, `__file__`, `from __future__`, `import *`, dòng chỉ có biểu thức (`_bieu_thuc_tron` `:95-112`).
4. Biên dịch (`:344-370`, `bien_dich` `:210-216`): `python -m nuitka --module <tên> --nofollow-imports --python-flag=no_docstrings --no-pyi-file --remove-output --jobs=N` (+ `--include-package=<tên>` cho gói). **Không dùng plugin Nuitka nào.** Mỗi `scripts/*.py` biên dịch từng file (tên bắt đầu bằng số → `_m_<tên>`, `ten_bien_dich` `:153-155`); mỗi thư mục có `__init__.py` dưới `scripts/` và `ui/` biên dịch cả gói.
5. Thay nguồn bằng vỏ (`:372-385`): xóa mọi `scripts/*.py`, ghi vỏ cho script có khối `__main__` (`khoi_main` `:142-150` chỉ nhận `main()` / `sys.exit(main())`; `vo_script` `:158-168`); **xóa cả thư mục của mọi gói** dưới `scripts/` và `ui/` (`:377-379`) — file dữ liệu nằm trong thư mục gói sẽ mất; `kiem_vo` (`:171-181`) dừng nếu còn `.py` quá 12 dòng hay có `def` / `class`.
6. Kèm Python (`kem_python` `:219-240`): chép Python đang chạy (bỏ `site-packages`, `test`, `idlelib`, `turtledemo`), cài `requirements.txt` **trừ dòng bắt đầu bằng `pytest`** với `pip freeze` của máy dựng làm ràng buộc; ghi `PHIEN_BAN.txt` (`:389-393`: `Mã nguồn: <commit> <ngày>`, `Dựng:`, `Python:`, `Nuitka:`).
7. Kiểm trên bản sao `thu_test/` (`:395-440`): Python **của gói** import được mọi module và mọi module là bản biên dịch (`:402-408`); `0_kiem_tra.py --help` và `may_chu_tiep_nhan.py --help` chạy bằng Python của gói (`:409-414`); cả bộ `tests/` chạy bằng **Python của máy dựng** (`sys.executable`, `:416-417`) trừ `test_nap_lai.py`, `test_dong_goi.py`, chờ tối đa 90 phút (`chay_test` `:266-276`: pytest in tổng kết toàn *passed* mà không thoát — gặp 10/11/2026 — thì coi là đạt).
8. Nén `dist/<tên gốc>[_mac]_<yyyymmdd>_<commit>.zip` (`:442-449`).

### 6.2 Các cờ bản

Dấu của bản phát hành là file `PHIEN_BAN.txt` ở gốc, đọc lúc import `config`:

| Cờ | Nguồn | Tác dụng |
|---|---|---|
| `config.BAN_PHAT_HANH` (`scripts/config.py:1069`) | có `PHIEN_BAN.txt` | chế độ kho mặc định `drive` (`kho.che_do`); không có mục Quản trị (`ui/app.py:204-205`); `kho_ui.la_quan_tri()` luôn `False`; hộp Thêm địa bàn chỉ gửi yêu cầu; trang Hỏi đáp ẩn câu của quản trị (docs/dong-goi.md:45-49); `tests/conftest.py:18-38` bỏ test `ngoai_goi` / `ma_nguon` |
| `--chi-ra-soat` → `config.CHI_RA_SOAT` (`:1072-1073`) | dòng `Bản: chỉ Rà soát OCR` (`dong_goi.DAU_CHI_RA_SOAT` `:71` = `config.DAU_CHI_RA_SOAT`) | app chỉ có trang Rà soát OCR (`ui/app.py:207-208`); luôn `local`; không ô Thôn / TDP; địa bàn nhận cả thư mục chỉ có `dot/` (`config.py:120`); gói `BaNin_RaSoat/`, không kèm OAuth client và `xuat_ban_do_ngam.bat` (`BO_QUA_RA_SOAT` `:72`); máy chủ tiếp nhận từ chối chạy |
| `--chi-doi-ten` → `config.CHI_DOI_TEN` (`:1077-1078`) | dòng `Bản: chỉ Đổi tên theo mã GCN` (`:76`) | app chỉ có trang Đổi tên (`ui/app.py:209-210`), không khối địa bàn (`:606`); luôn `local`; gói `BaNin_DoiTen/`, bỏ thêm `mo_cong_tiep_nhan.ps1` (`BO_QUA_DOI_TEN` `:77`) |

Hai bản một trang: mã biên dịch **giống hệt** bản đầy đủ; bộ test chạy khi chưa có dòng dấu, sau đó mới ghi dòng dấu và kiểm riêng bằng Python của gói (`:422-440`). macOS chỉ dựng `--chi-ra-soat`, không kèm Python (`kem_thu_vien_mac` `:243-258`).

### 6.3 `tests/test_dong_goi.py` canh gì

`chon_file` và ba biến thể bản (17-26, 184-197, 349-355; file trong `QUAN_TRI` / `BO_QUA_*` phải tồn tại); mã phát hành không import phần quản trị ở cấp module (39-54, quét mọi `.py` của `scripts/` và `ui/`); bản phát hành mặc định `drive`, không là quản trị, Hỏi đáp ẩn phần quản trị (57-86); `trang_thanh_ham` tương đương chạy cả file, giữ chuỗi nhiều dòng, từ chối 7 dạng mã (96-131); mọi trang thật biến đổi được và mọi script có khối `__main__` chỉ gọi `main()` (134-141); `khoi_main`, `vo_script`, `kiem_vo` (144-180); file `.bat` (mục 5.4); bản chỉ Rà soát / chỉ Đổi tên luôn `local`, hai dòng dấu trùng chữ với `config`, máy chủ tiếp nhận từ chối (284-298, 358-371); **`AppTest` trên `ui/app.py`** cho hai bản một trang (314-346, 374-396); `chay_test` quá giờ (399-416).

### 6.4 Việc phải đổi để gói FastAPI + uvicorn + thư mục web tĩnh

1. **`requirements.txt`**: bỏ `streamlit>=1.52`, `streamlit-folium` (và `folium` nếu trang Bản đồ không còn dùng); **thêm tường minh `uvicorn` và `python-multipart`** — hiện chỉ có mặt nhờ Streamlit (`requirements.txt:44`; FastAPI lõi không kéo hai gói này). Dùng WebSocket thì thêm cả `websockets`.
2. **Thư mục web tĩnh**: (a) không đặt trong thư mục gói Python (bước 5 xóa cả thư mục gói; quy ước docs/bao-tri.md:218-219: file dữ liệu cạnh mã đặt ở `data/templates/`, như trang điện thoại `data/templates/may_chu/`); (b) gói chỉ chép file **trong git** → hoặc commit bản build, hoặc thêm một bước chép tường minh (như `.secrets/google_client.json` ở `:332-334`) kèm kiểm bản build ứng đúng commit; (c) `.gitignore:25` có `dist/` (không dấu `/` đầu) nên **mọi** thư mục tên `dist` ở mọi cấp đều bị bỏ qua.
3. **Mã máy chủ**: một gói có `__init__.py` dưới `scripts/` hoặc `ui/` → bước 4 tự biên dịch. Kịch bản khởi động đặt ở **`scripts/<tên>.py`** với `main()` và khối `__main__` chỉ gọi `main()` — bước 4-5 chỉ tạo vỏ cho script cấp cao của `scripts/`; một `.py` rời ở `ui/` sẽ làm `kiem_vo` dừng. Tên gói mới **không được là `may_chu`** (đã có `scripts/may_chu`, cả `scripts/` lẫn `ui/` cùng nằm trên `sys.path`); gói đặt dưới `ui/` thì kịch bản ở `scripts/` phải tự thêm `ui/` vào `sys.path` (như các file test đang làm). Tiền lệ: gói FastAPI `scripts/may_chu` biên dịch được bằng Nuitka ở lần dựng 10/11/2026 của commit này (`C:\GTDD_DONG_GOI\log\may_chu.log`: "Successfully created … may_chu.cp313-win_amd64.pyd").
4. **`CHEP`**: bỏ `.streamlit/`; thêm thư mục web tĩnh nếu nằm ngoài `data/templates/`.
5. **Bước 7**: thêm `--help` của kịch bản mới **và một lần khởi động thật bằng Python của gói** (mở cổng phụ → GET sức khỏe → GET `/` ra HTML → tắt). Lý do: `--help` thoát ngay ở argparse trước `import uvicorn` (`scripts/may_chu_tiep_nhan.py:51, 57`), còn bộ test chạy bằng Python máy dựng — gói thiếu `uvicorn` sẽ không bị phát hiện.
6. **Ba cờ bản**: giữ `PHIEN_BAN.txt` và ba hằng `config`. SPA là một bản build cho cả ba → máy chủ phải (a) trả các cờ cho SPA để ẩn trang, **và** (b) tự chặn ở phía máy chủ (bản một trang không gắn các tuyến khác; bản phát hành không gắn tuyến quản trị).
7. **Phần quản trị**: `QUAN_TRI` đang nêu `ui/views/8_quan_tri_kho.py` (sẽ mất) — thay bằng file tuyến quản trị mới, giữ luật "không import ở cấp module". Mã trang Quản trị trong bản build Vue sẽ đi theo gói nếu không build riêng — cần quyết (mục 12).
8. **`chay_giao_dien.bat` / `.command`**: mục 5.3.
9. **Tài liệu**: docs/dong-goi.md mục 1, 4, 6, 7, 7b, 8; docs/bao-tri.md mục 8; README.md:40-46.

### 6.5 Thứ bỏ được khi không còn Streamlit

- Bước [3] và ba hàm `_bieu_thuc_tron`, `trang_thanh_ham`, `vo_trang`; các file sinh `ui/trang/_tr_*.py`; 5 quy ước viết trang ở docs/bao-tri.md:214-216; các test `test_trang_thanh_ham_*` và phần đầu `test_trang_va_script_that_bien_doi_duoc`.
- `.streamlit/config.toml`; hai kiểm tra Streamlit trong `.bat` và test `test_t2_305` / `test_t2_306`.
- `ui/trang/nhung.py`; gọi Streamlit trong `nap_lai._xoa_cache_trang`; phần xóa `st.cache_*` của fixture `_xoa_cache_streamlit`; mẹo `streamlit.env_util.is_repl` trong test; luật DOMPurify cho `st.html`; mẹo khóa `st.cache_resource` theo `id(<lớp Kho>)`.
- Streamlit và các thư viện chỉ nó cần trong `python/` của gói.

---

## 7. Máy chủ FastAPI có sẵn (`scripts/may_chu/`, `scripts/may_chu_tiep_nhan.py`)

### 7.1 Cấu trúc

| File | Vai trò |
|---|---|
| `scripts/may_chu_tiep_nhan.py` (71 dòng) | kịch bản chạy: `tham_so` `:29-37` (`--cong` mặc định `config.MAY_CHU_CONG` = 8510, `--dia-chi` mặc định `0.0.0.0`, `--ip`, `--dia-ban`, `--khong-goi-y-ma`, `--in-qr`); `kiem_moi_truong` `:40-47` từ chối bằng `SystemExit` ở bản chỉ Rà soát, bản chỉ Đổi tên, chế độ kho; `main` `:50-67` import `uvicorn` muộn rồi `uvicorn.run(app, host=args.dia_chi, port=args.cong, log_level='warning', access_log=False)` |
| `may_chu/ung_dung.py` (360 dòng) | `CauHinh` `:31-67` (trạng thái tiến trình: gốc dữ liệu, địa bàn cố định hay theo `cau_hinh.json`, sổ thiết bị, bảng `KhoTam` theo thư mục + khóa); `tao_ung_dung(root=None, dia_ban=None, goi_y=True, ip=None, cong=None, dong_bo=False, root_mau=None)` `:74-360` — **một hàm dựng app, mọi tuyến khai báo bên trong, không dùng `APIRouter`** |
| `may_chu/thiet_bi.py` | `SoThietBi`: PIN phiên dùng chung (ghi `data/_he_thong/tiep_nhan/thiet_bi.json`), PIN một lần 10 phút (chỉ trong bộ nhớ), cookie, khóa tạm theo IP |
| `may_chu/kho_tam.py` | vùng chờ `data/<địa bàn>/tiep_nhan/<ngày>/<id>/`: `ho_so.json` ghi qua file tạm + `os.replace`, số `rev` tăng mỗi lần ghi, ba lớp lỗi `KhongCo`, `RevCu`, `SaiTrangThai` (`:35-44`) |
| `may_chu/chuyen.py` | bàn giao vào `dau_vao/ho_so_quet/<thôn>/<Mã>/` bằng một lần đổi tên thư mục |
| `may_chu/anh.py`, `goi_y_ma.py`, `mang.py` | chuẩn hóa ảnh; đọc mã bằng RapidOCR; IP LAN + mã QR |
| `data/templates/may_chu/` | trang điện thoại tĩnh (`index.html`, `app.js`, `style.css`) |

### 7.2 Tuyến

- Trang: `GET /` trả `index.html` bằng `FileResponse` (thiếu file → 503 chữ thường) `:169-175`; `app.mount('/tinh', StaticFiles(...))` `:177-178`.
- Công khai: `GET /api/suc-khoe` `:180-185` (`ok`, `phien_ban`, `dia_ban`, `ten`, `gio`, `goi_y_ma`, `url`, `cong`, `phien` — **không** lộ PIN).
- Điện thoại (phụ thuộc `thiet_bi` — cookie): `POST /api/ghep-noi` `:188-202`; `GET /api/toi`; `GET /api/thon`; `POST` / `GET /api/ho-so`; `GET /api/ho-so/{id}`; `POST /api/ho-so/{id}/trang` (multipart `anh`, `loai`, `op`, `thay`) `:239-260`; `DELETE …/trang/{trang_id}`; `GET …/trang/{trang_id}/thu-nho`; `PUT /api/ho-so/{id}/ma`; `POST …/hoan-tat`; `DELETE /api/ho-so/{id}`.
- Quản trị (phụ thuộc `may_nay` — chỉ máy này) `:305-358`: `POST /quan-tri/pin`; `GET /quan-tri/qr.png`; `GET` / `POST` / `DELETE /quan-tri/phien`; `GET /quan-tri/thiet-bi`; `DELETE /quan-tri/thiet-bi/{id}`; `GET /quan-tri/ho-so`; `PUT /quan-tri/ho-so/{id}/ma`; `POST /quan-tri/ho-so/{id}/chuyen`.

### 7.3 Ranh giới, ghép nối, lỗi

- Middleware `ranh_gioi` (`:106-125`), cho yêu cầu không phải GET / HEAD / OPTIONS: thiếu header `X-GTDD: 1` → 403 "Thiếu dấu hiệu của trang chụp hồ sơ (X-GTDD) — mở lại trang từ mã QR"; có `Origin` mà phần máy chủ của nó khác header `Host` → 403 "Yêu cầu đến từ trang web khác, không nhận"; `Content-Length` quá `config.MAY_CHU_ANH_TOI_DA` (30 MB) + 256 KB → 413. Mọi phản hồi thêm `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- `may_nay` (`:134-136`): địa chỉ máy khách phải thuộc `MAY_NAY = {'127.0.0.1', '::1', 'localhost', 'testclient'}` (`:27`), không thì 403 "Phần quản trị chỉ dùng được trên chính máy chủ".
- Ghép nối: PIN 6 chữ số → cookie `gtdd_tb = "<id>.<token>"`, `httponly`, `samesite='lax'`, sống `MAY_CHU_COOKIE_GIO` = 12 giờ kể từ lần dùng cuối; sổ chỉ giữ sha256 của token; sai PIN 12 lần / 10 phút theo IP → 429; mỗi lần sai chậm 0,3 s.
- Lỗi: `_loi(ma, cau)` (`:70-71`) trả `{"loi": "<câu>"}`; trình xử lý cho `HTTPException`, `RequestValidationError` (422 "Dữ liệu gửi lên thiếu hoặc sai kiểu"), `KhongCo` (404), `RevCu` / `SaiTrangThai` (409), `ValueError` (422) — `:81-103`. Mã dùng: 401, 403, 404, 409, 413, 415, 422, 429, 503.
- **LỆCH**: docstring `ung_dung.py:2-3` nói "mọi lỗi trả JSON `{"loi"}`" nhưng **không có trình xử lý `Exception` chung** — lỗi chưa lường (`OSError`, `KeyError`…) ra 500 chữ thường của Starlette (không lộ traceback, nhưng sai hợp đồng JSON); `ValueError` của thư viện (JSON hỏng, ngày sai dạng) trả nguyên câu tiếng Anh.
- Địa bàn đọc lại **mỗi yêu cầu** (`CauHinh.dia_ban()` `:46-47` → `config.chon_dia_ban(root)`), rồi dựng bộ đường dẫn riêng `config.duong_dan(root, db, root_mau)` (`:49-53`) truyền cho hàm lõi — **không dùng hằng toàn cục của `config`**.
- Việc nền: luồng daemon đọc mã (`goi_y_nen` `:152-166`); `dong_bo=True` chạy ngay cho test.

### 7.4 Cách test

`tests/test_may_chu_api.py`: fixture `may_chu` (`:24-32`) dựng app trên `dia_ban_tam` với `root=cfg.DATA_ROOT`, `root_mau=cfg.PROJECT_ROOT`, `dong_bo=True`, thay `goi_y_ma.doc_ma` bằng bản giả; fixture `dien_thoai` (`:35-43`) tạo hai `TestClient` — quản trị `client=('127.0.0.1', 5000)` và điện thoại `client=('192.168.1.23', 5001)` — rồi ghép nối thật qua API; hằng `H = {'X-GTDD': '1'}`. Không mở cổng. Còn `tests/test_may_chu_kho_tam.py`, `tests/test_may_chu_goi_y_ma.py` (lớp dưới, không HTTP) và `tests/test_tiep_nhan_ui.py` (trang Streamlit, chặn mọi lời gọi tới cổng 8510 thật).

### 7.5 Mẫu nên dùng lại cho máy chủ giao diện

- Hàm dựng app nhận `root` / `root_mau` + đối tượng trạng thái ở `app.state` → test trên cây tạm, không đụng `config` thật.
- Hợp đồng lỗi `{"loi": "<câu tiếng Việt>"}` và bảng mã HTTP; thêm trình xử lý `Exception` chung và bắt `SystemExit` (mục 11).
- Middleware ranh giới (header tùy biến + `Origin` + giới hạn thân + header an toàn); bổ sung kiểm `Host`.
- `docs_url=None, redoc_url=None, openapi_url=None`; `uvicorn.run(app, …, log_level='warning', access_log=False)`.
- Khóa lạc quan `rev` → 409 "Hồ sơ vừa được sửa ở nơi khác — tải lại rồi làm tiếp" (`kho_tam.py:150-153`) cho mọi thứ hai tab cùng sửa; khóa lặp `op` cho tải lên gửi lại.
- Ghi file: tạm tên riêng theo tiến trình + luồng rồi `os.replace`, thử lại khi `PermissionError` (`kho_tam.py:51-61`).
- Trang tĩnh ở `data/templates/…`; cách đặt tên tuyến tiếng Việt không dấu, gạch nối (`/api/suc-khoe`, `/quan-tri/thiet-bi`).

Không nên chép: tuyến `async def` gọi thẳng việc chặn (ghi đĩa, PIL, dựng PDF — `:239-260, 354-358`) làm nghẽn vòng sự kiện, máy chủ giao diện nên khai `def` thường cho tuyến có I/O để chạy ở luồng phụ; đọc cả tệp tải lên vào RAM (`await anh.read()` `:248`) không hợp với mức 1024 MB; `X-Frame-Options: DENY` sẽ chặn iframe cùng nguồn nếu SPA nhúng HTML từ máy chủ qua URL.

### 7.6 Hai máy chủ nên gộp hay tách

| | Tách hai tiến trình (như hiện nay) | Gộp một tiến trình |
|---|---|---|
| Mặt mạng | 8510 nghe `0.0.0.0` (LAN, HTTP không mã hóa, PIN + cookie, tường lửa chỉ `LocalSubnet` — `mo_cong_tiep_nhan.ps1`); giao diện chỉ `127.0.0.1`, **không xác thực**, có toàn quyền (chạy script, xóa, mở thư mục, đọc mọi dữ liệu cá nhân) | uvicorn không gắn được nhóm tuyến theo địa chỉ nghe: muốn điện thoại vào thì cả app nghe LAN, mọi tuyến giao diện phải tự kiểm IP — sót một tuyến là lộ toàn bộ ra Wi-Fi |
| Vòng đời | sống qua lần khởi động lại giao diện; chết thì khay chỉ cảnh báo; bản chỉ Rà soát / Đổi tên / chế độ kho không chạy nó | giao diện treo hay nạp lại code ảnh hưởng điện thoại đang tải ảnh; RapidOCR ăn CPU trong tiến trình giao diện |
| Một người ghi | giao diện gọi `/quan-tri/*` qua HTTP khi máy chủ sống, gọi thẳng module khi tắt (`ui/core/tiep_nhan.py:1-5`) — hai đường phải giữ khớp | chỉ còn một đường, không cần HTTP nội bộ |
| Nạp lại code | máy chủ tiếp nhận không có `nap_lai`: sửa `scripts/may_chu/` phải khởi động lại nó | lớp lỗi và đối tượng `KhoTam` trong `app.state` gặp đúng vấn đề lớp cũ / lớp mới như `kho.loi` |

**ĐỀ XUẤT**: giữ **tách**. Nếu về sau muốn chung tiến trình thì vẫn phải là hai máy chủ uvicorn, hai app, hai cổng trong một tiến trình. Phần nên dùng chung là mã: một module ranh giới + lỗi cho cả hai.

Phát hiện kèm (**CẦN KIỂM**): kiểm `Origin` ở `ung_dung.py:111-113` chỉ so với chính header `Host` của yêu cầu, không có danh sách `Host` cho phép; `may_nay` chỉ so IP máy khách. Một trang web lạ mở trong trình duyệt trên máy chủ, nếu tên miền của nó được trỏ về `127.0.0.1` (DNS rebinding), sẽ có `Origin` trùng `Host` và IP `127.0.0.1` → gọi được `/quan-tri/*` (lấy PIN, mở phiên, chuyển hồ sơ). Thêm kiểm `Host` là vá được.

---

## 8. Hạ tầng test

### 8.1 `tests/conftest.py`

| Thành phần | Dòng | Làm gì |
|---|---|---|
| `sys.path.insert(0, scripts/)` | 11-13 | test import thẳng `config`, `kho`, `ocr`… |
| `BAN_PHAT_HANH`, `collect_ignore` | 18-19 | chạy trên cây đã biên dịch (có `PHIEN_BAN.txt`): bỏ `test_quan_tri_kho.py`, `test_kho_chuyen.py` |
| nhãn | 22-27 | `ngoai_goi`, `ma_nguon` (bỏ qua trên bản đóng gói — `:30-38`), `ho_so_lo_that`, `thu_model_that`, `doc_dgn_that` |
| `load_script(name)` | 41-44 | nạp script tên bắt đầu bằng số theo tên module |
| `_kho_tach_biet` (autouse) | 47-64 | chế độ kho `local`; token Google trỏ thư mục không tồn tại; xóa `GTDD_DATA_ROOT`, `GTDD_KHO_EMAIL`, `GTDD_KHO_GOC_ID`, `GTDD_KHO_TAM`, `GTDD_DON_VI`; bỏ Gmail kho / ID gốc thật; **tắt RapidOCR thật** (`toa_do.co_rapidocr` → `False`) |
| `_ho_so_lo_phien` + `_ho_so_lo_rieng` (autouse) | 67-89 | hồ sơ LibreOffice riêng của lần pytest (đường dẫn dài quá 100 ký tự → `%TEMP%\gtdd_lo_test_*`) |
| `_doc_dgn_duoc` (autouse) | 92-100 | coi như máy đọc được `.dgn` |
| `_khong_thu_model` (autouse) | 103-110 | Bước 4 không gọi 9router thật |
| `_xoa_cache_streamlit` (autouse) | 113-134 | trước và sau mỗi test: xóa `st.cache_data` / `st.cache_resource` (nếu đã nạp streamlit), chờ luồng nền của `core.kho_ui` rồi `lam_moi()`, dừng luồng ghi nền `quy_chu.dung_ghi_nen()` |
| `stage1` | 137-139 | module Bước 1 |
| **`dia_ban_tam`** | 142-151 | `config.tao_dia_ban('t', 'p', root=tmp_path)` + `config.dat_dia_ban('t/p', root=tmp_path, root_mau=config.PROJECT_ROOT)` → dữ liệu tạm, mẫu thật; trả module `config`; xong test trả lại địa bàn cũ |
| `pdf_gia(path, pages, size)` | 154-162 | PDF giả cho trang Rà soát dựng ảnh |

### 8.2 Test giao diện (AppTest) dựng dữ liệu và giả hạ tầng thế nào

- 120 chỗ gọi `AppTest.from_*` trong 23 file test (cộng 16 chỗ `TestClient` ở `tests/test_may_chu_api.py`); trang chạy bằng `AppTest.from_file(<ui/views/x.py hoặc ui/app.py>, default_timeout=60)` **trong cùng tiến trình pytest** nên trang thấy đúng module `config` mà `dia_ban_tam` đã trỏ sang thư mục tạm (`tests/test_ui_pages.py:23-27`, `tests/test_tiep_nhan_ui.py:26-30`).
- Giả runner, hai cách: (a) vá trên **chính đối tượng singleton**: `monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append(…))` (`tests/test_giao_dien_kho.py:249-258` `lenh_khi_chay`, `tests/test_rs_giao_dien.py:819-824`), hoặc vá `status` / `tail` / `is_running` (`tests/test_ui_pages.py:250-266`); (b) thay hàm lấy singleton: `monkeypatch.setattr(R, 'get_runner', lambda: JobRunner(log_dir=tmp_path))` (`tests/test_ui_pages.py:205-209`). Runner thật chạy script giả: `tests/test_ui_core.py:90-121`.
- Giả kho Drive: fixture `kg` (`tests/test_giao_dien_kho.py:45-70`) — `KHO_BACKEND=drive`, vùng tạm trong `tmp_path`, Drive giả `kho.kho_gia.MayChuGia`, Sheets giả `kho.bang_gia.MayChuSheets`, vá `kho_ui.ket_noi` và `kho.mo_kho_bang`.
- Giả máy chủ tiếp nhận: `tests/test_tiep_nhan_ui.py:39-57` vá `suc_khoe`, `thiet_bi`, `goi_may_chu` (ném `MayChuTat`), `luat_tuong_lua_co`, `khoi_dong_may_chu` — vì máy dev có thể đang chạy máy chủ thật ở cổng 8510.
- `tests/test_rs_giao_dien.py` gom test tái lập lỗi rà soát; "hai tab" = hai `AppTest` cùng tiến trình (`:832-838`).

### 8.3 Dùng lại được cho test API

`dia_ban_tam`, mọi fixture autouse ở trên, `pdf_gia`, `load_script`, `kg` (import từ `test_giao_dien_kho`), mẫu `may_chu` / `dien_thoai` + `H` của `tests/test_may_chu_api.py`, cách tạo `JobRunner(log_dir=tmp_path)` và `GhiSoNen(chay=<hàm giả>, gom_giay=0.05)` (`tests/test_so_nen.py:33-42`). **ĐỀ XUẤT** fixture mới: `client = TestClient(tao_ung_dung(root=cfg.DATA_ROOT, root_mau=cfg.PROJECT_ROOT, nap_lai=False), client=('127.0.0.1', 5000))` kèm header ranh giới; nhớ `TestClient` mặc định dùng `Host: testserver` — danh sách `Host` cho phép phải tính tới.

### 8.4 Bẫy đã biết

1. **Sửa code trong lúc pytest đang chạy → test ghi vào dữ liệu thật.** Cơ chế (đọc từ code): test chạy `AppTest` trên `ui/app.py` → `nap_lai.kiem_tra()` thấy file đổi → gỡ mọi module cục bộ, kể cả `config` → trang import `config` **mới**, mặc định `DATA_ROOT = PROJECT_ROOT` và địa bàn của `data/cau_hinh.json` thật, trong khi `dia_ban_tam` chỉ đổi module `config` cũ. Sự cố thật 04/11/2026 (ghi trong ghi chú làm việc của người dùng; **docs/ chưa ghi**). Hệ quả cho máy chủ mới: test API không được chạy qua cơ chế nạp lại, và hàm dựng app phải nhận gốc dữ liệu tường minh.
2. Cùng gốc đó: module import ở đầu file test có thể trỏ `config` cũ sau khi test khác làm `nap_lai` gỡ module → lấy module bằng `importlib.import_module` trong fixture (`tests/test_tiep_nhan_ui.py:3-4, 44-46`).
3. Runner là singleton cả tiến trình pytest: vá trên đối tượng `get_runner()` trả về, không vá trên lớp (`tests/test_tiep_nhan_ui.py:106-107`).
4. Sau các test FastAPI (hàng nghìn module trong `sys.modules`), `AppTest` chậm tới quá hạn 60 s vì Streamlit gọi `inspect.stack()` → vá `streamlit.env_util.is_repl`; import `pandas` sớm (`tests/test_tiep_nhan_ui.py:13, 51-54`, `tests/test_doi_ten_gcn_ui.py:46`). **Thêm nhiều test API trong giai đoạn còn song song AppTest sẽ làm bẫy này nặng hơn.**
5. Nhớ đệm và luồng nền cấp tiến trình lọt sang test sau (T8-210; luồng ghi nền quy chủ 05/11/2026) → `_xoa_cache_streamlit`. Nhớ đệm phía máy chủ mới cần fixture dọn tương đương.
6. Hai `soffice` chung hồ sơ làm lệnh sau thoát không ra file (T11-101); hồ sơ ở đường dẫn dài làm `soffice` tự dừng `0xC0000409` (T8-211).
7. Test đọc mã nguồn (`read_text` file `.py`, `inspect.getsource`, nạp lại code, giả `sys.platform`) phải gắn `@pytest.mark.ma_nguon`; test phần không phát gắn `ngoai_goi` — quên thì bước kiểm của `dong_goi.py` đỏ (docs/bao-tri.md:223, 226).
8. Trên cây đã biên dịch, pytest có lần in tổng kết toàn *passed* mà không thoát (10/11/2026, chưa rõ nguyên nhân) → `dong_goi.chay_test` chờ tối đa 90 phút.
9. Test không dùng dữ liệu cá nhân thật (`tests/conftest.py:1`); docs/bao-mat-luu-tru.md:22 ghi nhận vài file test cũ còn dòng OCR thật, người dùng chọn giữ.
10. `tests/test_tai_lieu_khop_ma.py` tìm nhãn nút mà tài liệu nêu bằng cách **phân tích AST mọi `ui/**/*.py`** (`:181-219`) + các file `.html` / `.js` của `data/templates/may_chu/`; `test_cay_ma_kien_truc_neu_du_file_ui` (`:635-639`) đòi mọi `.py` dưới `ui/` có tên trong docs/kien-truc.md mục 5. Chuyển nhãn sang file `.vue` thì bộ quét phải đọc mã Vue. Đặt dự án Nuxt (có `node_modules`) **dưới `ui/` hay `scripts/`** sẽ làm các test quét `rglob('*.py')` vấp file Python của gói npm.

### 8.5 Lệnh chuẩn và số test

- `python -X utf8 -m pytest tests/ -q` (CLAUDE.md:16, README.md:117). Bước kiểm của gói: `pytest tests -q -p no:cacheprovider --ignore=tests/test_nap_lai.py --ignore=tests/test_dong_goi.py`.
- README.md:120 ghi **"1236 test, chỉ dữ liệu giả"**; `tests/test_tai_lieu_khop_ma.py:335-346` so số này với `pytest tests --collect-only -q` chạy ở tiến trình con (môi trường `_env_con` `:324-332`: `KHO_BACKEND=local`, `GTDD_DATA_ROOT` trỏ thư mục tạm) — **thêm / bỏ test nào cũng phải sửa số ở README cùng lần**.
- Mọi "N test" khác trong tài liệu phải kèm ngày hoặc chữ "lúc đó" (`:364-375`); "`tests/<file>.py` (N test" phải đúng số hàm (`:349-361`).
- Test phía Vue (nếu có) không nằm trong số của pytest — cần quy ước riêng (mục 12).

---

## 9. Dữ liệu khi phát triển trong git worktree

### 9.1 Cái gì không nằm trong git

`.gitignore`: `data/*` bị bỏ qua trừ `data/templates/` (riêng `data/templates/excel/*.xlsx` chỉ giữ `BaoCao_ThuThap_OCR_mau_trang.xlsx`), `data/chuan/README.md`, `data/README.md`; `data/cau_hinh.json` (dòng 12); `tools/tessdata/*.traineddata`; `.secrets/`; `dist/`; `graphify-out/`; `.venv/`; `.claude/settings.local.json`. Worktree nằm ở `.claude/worktrees/<tên>/` **bên trong thư mục dự án chính**, loại bằng `.git/info/exclude`.

Một worktree mới (đã xem `.claude/worktrees/jolly-mendeleev-766ba5`): `data/` chỉ có `README.md`, `chuan/README.md`, `templates/`; **không có** `data/cau_hinh.json`, địa bàn, `data/_he_thong/`, `.secrets/`, `tools/`.

| Thư mục ngoài git | Ứng dụng cần lúc chạy để | Thiếu thì |
|---|---|---|
| `data/<tỉnh>/<phường>/` | mọi dữ liệu địa bàn | giao diện dừng ở "Chọn địa bàn ở thanh bên…" (`ui/app.py:640-645`) |
| `data/cau_hinh.json` | địa bàn / thôn đang làm, tên có dấu, chế độ kho | chưa chọn địa bàn |
| `data/_he_thong/` | log, `tiep_nhan/thiet_bi.json`, hồ sơ LibreOffice, bộ nhớ trang Đổi tên, file đánh dấu khay | tự tạo khi cần |
| `.secrets/khoa_api.env` | khóa OCR | nút Chạy Bước 4 khóa ("OCR chỉ chạy ở máy có 9router") |
| `.secrets/google_client.json`, `google_token_*.dpapi` | chế độ kho | không đăng nhập được |
| `tools/tessdata/` | Tesseract (đang tắt) | không ảnh hưởng |
| `data/templates/` (**trong git**) | mẫu Word, mẫu Excel trắng, bảng tra, trang điện thoại | — |
| `PHIEN_BAN.txt` (chỉ bản đóng gói) | cờ bản | chạy như mã nguồn |

### 9.2 `config` tìm dữ liệu ở đâu

- `PROJECT_ROOT` = thư mục cha của `scripts/` (`scripts/config.py:16`) → trong worktree là **gốc worktree**.
- `DATA_ROOT = Path(os.environ.get('GTDD_DATA_ROOT') or PROJECT_ROOT)` (`:976-977`) — biến môi trường duy nhất trỏ dữ liệu sang chỗ khác; giá trị là thư mục **chứa** `data/`. `MAU_ROOT = PROJECT_ROOT` (`:978`): mẫu luôn theo cây mã.
- Luôn theo `PROJECT_ROOT`, không theo `GTDD_DATA_ROOT`: `.secrets/` (`:20, 1085-1087`), `tools/tessdata` (`:1042`), `PHIEN_BAN.txt` (`:1069`), và các đường dẫn log ghi cứng trong `chay_giao_dien.bat`.
- Vài hàm mặc định `root or PROJECT_ROOT` chứ không phải `DATA_ROOT` khi gọi thiếu `root`: `liet_ke_dia_ban` (`:115`), `chon_dia_ban` (`:130`), `luu_dia_ban` (`:237`), `tao_dia_ban` (`:926`), và `dat_dia_ban` (`:853` — gọi thiếu `root` sẽ **đặt lại `DATA_ROOT` về `PROJECT_ROOT`**). Mã giao diện hiện nay luôn truyền `root=config.DATA_ROOT` (`ui/app.py:464, 496, 498, 517, 564`; `ui/core/tien_do.py:531`) — mã máy chủ mới phải giữ thói quen này.

### 9.3 Chạy thử an toàn (**ĐỀ XUẤT**)

1. Làm trong worktree: `data/` của nó trống nên mặc định không thấy dữ liệu thật. **Không** chép `data/cau_hinh.json`, `.secrets/` từ bản chính sang; **không** đặt `GTDD_DATA_ROOT` về thư mục dự án chính.
2. Tạo địa bàn giả bằng hộp Thêm địa bàn (hoặc `config.tao_dia_ban` với `root` tường minh); muốn tách hẳn thì đặt `GTDD_DATA_ROOT` vào một thư mục tạm.
3. Chạy máy chủ dev ở **cổng khác 8501** (`.claude/launch.json` đã có cấu hình thử ở 8502; bản sao từng thử ở 8599) vì máy thật có thể đang chạy ở khay từ lúc đăng nhập Windows.
4. Đặt tường minh `KHO_BACKEND=local`; bỏ `NINE_ROUTER_API_KEY` khỏi môi trường của tiến trình dev nếu máy đặt ở mức người dùng (tránh gọi OCR tốn hạn mức).
5. **Tránh trang Tiếp nhận hồ sơ khi máy thật đang chạy**: `ui/core/tiep_nhan.goi_may_chu` luôn gọi `127.0.0.1:<config.MAY_CHU_CONG>` (hằng 8510, không đè được bằng biến môi trường) → nút Mở / Đóng nhận hồ sơ, Chuyển của bản dev sẽ tác động máy chủ tiếp nhận thật và dữ liệu thật.
6. **Không chạy chế độ khay (menu 2 / tham số `khay`) từ worktree**: nó ghi lại shortcut Khởi động cùng Windows trỏ sang bản `.bat` của worktree (`chay_giao_dien.bat:196-202`).
7. Không sửa file dưới `ui/` hay `scripts/` trong lúc pytest đang chạy trên cùng cây (mục 8.4, bẫy 1); kiểm `data/` trước và sau khi chạy test ở thư mục chính.

---

## 10. Quy ước dự án phải theo — danh sách kiểm

Tài liệu đi cùng code (CLAUDE.md:3-10, docs/bao-tri.md:18-25):
- [ ] Đổi hành vi, giao diện, tham số, cấu trúc file hay câu báo lỗi → sửa tài liệu **trong cùng lần**: `README.md` (phần cốt lõi, bảng trạng thái, số test, mục lục), đúng file trong `docs/` (`kien-truc.md`, `cac-buoc.md`, `giao-dien.md`, `kho-drive.md`, `loi-thuong-gap.md`, `bao-mat-luu-tru.md`, `bao-tri.md`, `dong-goi.md`), `docs/HUONG_DAN_SU_DUNG.md`, `ui/core/huong_dan.py` (mục Hỏi đáp phải **giống từng chữ** HUONG_DAN mục 8), `--help` và docstring đầu file của script.
- [ ] Bỏ nút, phím tắt, tham số thì xóa luôn chỗ nhắc trong tài liệu.
- [ ] Nhãn tài liệu nêu phải khớp nhãn nút thật (`tests/test_tai_lieu_khop_ma.py`); ngoại lệ thêm vào danh sách cho phép **kèm lý do**.
- [ ] File `.py` mới dưới `ui/` phải có tên trong docs/kien-truc.md mục 5.
- [ ] Trả lời người dùng phải nói rõ thay đổi nào cần khởi động lại `chay_giao_dien.bat` (CLAUDE.md:13).

Kiểm tra:
- [ ] `python -X utf8 -m pytest tests/ -q` sau khi sửa; test đi kèm thay đổi; sửa số test ở README.md:120.
- [ ] `graphify update .` sau khi sửa code (CLAUDE.md:17; `graphify-out/` không sửa tay, không commit).
- [ ] Test chỉ dùng dữ liệu giả; gắn `ma_nguon` / `ngoai_goi` đúng chỗ.

Đặt tên và chữ (README.md:145):
- [ ] Tài liệu và thông báo: tiếng Việt có dấu. Tên file, thư mục, định danh, tuyến API: không dấu; định danh tiếng Việt không dấu kiểu `snake_case` (`tao_ung_dung`, `kiem_tra`), tuyến dùng gạch nối (`/api/suc-khoe`).
- [ ] Hiển thị là **"phiên"**; thư mục `dot/` và tham số `--dot` giữ tên cũ.
- [ ] Nhãn nút một họ (docs/bao-tri.md:64): **↻ Đọc lại** (kho: **↻ Đọc lại kho**; tính thử: **↻ Tính lại**), **⏹ Dừng** luôn qua **Xác nhận dừng**, **⬇ Tải …**, **⬆ …**, **Mở …**; "Hủy" chỉ để đóng hộp thoại.
- [ ] Giờ hiện cho người xem qua `tien_trinh.gio_may` (`dd/mm/yyyy HH:MM`, giờ máy) — không cắt chuỗi ISO / UTC.
- [ ] Thông báo cho người vận hành qua `core/thong_bao.cau_loi`; không đường dẫn `.py`, tên lớp lỗi, lệnh dòng lệnh, mã thoát, pid.

Ghi ngày tháng:
- [ ] Quyết định nghiệp vụ ghi **ngay tại chỗ dùng trong code**, dạng `(dd/mm/yyyy, người dùng chốt: …)` hoặc `(rà soát T6-101)`, và thêm một dòng vào bảng mốc ở docs/bao-tri.md mục 7 (docs/bao-tri.md:89).
- [ ] Thông điệp commit tiếng Việt, kết bằng ngày `(dd/mm/yyyy)`.

Code:
- [ ] Logic để trong `ui/core/*.py` (thuần Python, có test) hoặc `scripts/`; phần trình bày chỉ gọi (docs/bao-tri.md:52).
- [ ] Chuỗi từ ngoài vào (ô nhập, Excel, OCR, tên file) chuẩn hóa NFC ngay tại biên bằng `config.nfc` / `nfc_o`; so tên gõ tay bằng `config.chuan_tdp`; tìm không dấu bằng `config.khong_dau`.
- [ ] Đường dẫn chỉ lấy từ `config.duong_dan` / `thu_muc_dot`, không tự ghép.
- [ ] Ghi file người khác có thể đang đọc: file tạm tên riêng (tiến trình + luồng) rồi `os.replace`; nạp–sửa–ghi trong khóa cấp module; file người dùng nhập tay so dấu file trước khi đổi tên (docs/bao-tri.md:33-38).
- [ ] Không xóa, không ghi đè kết quả (dời vào `_cu_<thời gian>/`, `_xoa/`).
- [ ] File tạm ngoài `data/` dọn ngay (dữ liệu cá nhân).
- [ ] Chữ dữ liệu chèn vào HTML phải thoát ký tự.
- [ ] Giữ đóng gói được (docs/bao-tri.md:207-226): script có `main()` và khối `__main__` chỉ gọi nó; nạp script theo tên module (`core.paths.load_script`), không theo đường dẫn file; không dựa vào `__doc__` lúc chạy; thư mục mã mới là gói có `__init__.py`; file dữ liệu cạnh mã đặt ở `data/templates/`; phần quản trị ghi vào `dong_goi.QUAN_TRI` và chỉ import trong hàm.
- [ ] Quy tắc chung của người dùng (CLAUDE.md toàn cục): nói rõ giả định, làm tối thiểu, chỉ đụng thứ cần đụng, có tiêu chí kiểm.

Chỗ tài liệu lệch code đã gặp trong phần này: `runner.py:4, 139` (không có `st.cache_resource`); README.md:144 (thiếu `so_nen.py`); docs/loi-thuong-gap.md:211 (câu thông báo cũ); docs/giao-dien.md:149 (còn "mã thoát N"); `ui/core/__init__.py:1` nói lớp core không import streamlit nhưng `nap_lai.py:87` và `kho_ui.py:726-727, 934, 953` có import muộn; `may_chu/ung_dung.py:2-3` (không phải mọi lỗi đều ra JSON); docs/kien-truc.md:204 + docs/bao-tri.md:219 (test không kiểm `launch.json`).

---

## 11. Bảo mật hiện có và yêu cầu tương đương cho API mới

### 11.1 Hiện có

- **Chỉ nghe `127.0.0.1`**: `.streamlit/config.toml:2` + `--server.address 127.0.0.1` trong `.bat`; phần duy nhất ra LAN là máy chủ tiếp nhận (docs/bao-mat-luu-tru.md:52). Giao diện **không có đăng nhập**: ai ngồi tại máy là có toàn quyền. Nhiều chức năng dựa hẳn vào giả định đó: mở Explorer (`ui/core/paths.py:277-280`, `ui/trang/chay_buoc.py:226-230`), hộp chọn thư mục tkinter ở tiến trình con (`paths.py:291-304`), trang Đổi tên làm việc trên **thư mục bất kỳ của máy**.
- **Chống nguồn khác**: mặc định của Streamlit (`enableCORS`, `enableXsrfProtection` đều bật — mục 4).
- **Thông báo không lộ code** (03/11/2026) — `ui/core/thong_bao.py`: `cau_loi(e)` (`:72-95`) nhận lỗi hoặc chuỗi → câu tiếng Việt; `cau_chuoi(s)` (`:51-69`) bỏ `✗` đầu, lệnh `python -X utf8 scripts/…` (lệnh đăng nhập → `bấm "Đăng nhập lại" ở thanh bên`, có `--kho` → `nhờ quản trị đăng nhập lại tài khoản kho`, lệnh khác → `nhờ quản trị xử lý`), `[Errno …]`, cụm ngoặc chữ Anh của thư viện, tên lớp lỗi đầu câu; `KhoLoiHttp` → "Google Drive báo lỗi (mã N) — thử lại sau ít phút; lặp lại thì báo quản trị" (404 → "không thấy file / thư mục trên kho (…)"); `PermissionError` / WinError 32, 33 → "<file>: file đang mở ở chương trình khác (Excel?) hoặc máy không cho ghi — đóng file rồi làm lại"; `FileNotFoundError` → "không thấy <file>"; câu **không có chữ tiếng Việt** → `LOI_CHUNG` (`:14`): "lỗi chương trình — chụp màn hình gửi quản trị (chi tiết in ở cửa sổ đen của chay_giao_dien.bat)"; `dong_log(ln)` (`:98-104`) cho dòng lỗi của log (bỏ dòng `Traceback`). Chi tiết gốc in ra stderr bằng `_ghi` (`:27-29`) → cửa sổ đen hoặc `khay.log`. Test: `tests/test_thong_bao.py`.
- **Lỗi chưa bắt**: `showErrorDetails = "type"`.
- **Khóa API**: không nhập trên giao diện; `.secrets/khoa_api.env` (mỗi dòng `TÊN=giá_trị`) được `config.load_local_secrets()` nạp vào `os.environ` lúc import, không đè biến đã có (`scripts/config.py:20-42`); tên biến ở `config.LLM_PROVIDERS[*]['key_env']` (`:1022-1025`), đọc ở `ocr/llm_ocr.api_key` (`llm_ocr.py:65-67`); tiến trình con kế thừa; không vào tham số, log hay trang. Token Google mã hóa DPAPI trong `.secrets/` (`config.py:1085-1087`).
- **Dữ liệu cá nhân** chỉ trong `data/`; log chỉ ghi tên file, mã hồ sơ, số lượng (docs/bao-mat-luu-tru.md:18).
- Giới hạn giải nén ZIP: 4 GB, 5000 file, tỷ lệ nén 200 (`config.py:1049-1051`).

### 11.2 Yêu cầu tương đương cho API mới

1. `host='127.0.0.1'` ghi cứng trong kịch bản khởi động; **không** có tham số đổi địa chỉ nghe ở bản phát hành; một worker.
2. Không `CORSMiddleware`; không trang `/docs`, `/openapi.json`.
3. Mọi lỗi ra `{"loi": cau_loi(e)}`; trình xử lý `Exception` chung trả `LOI_CHUNG`, in traceback ra stderr; **không bao giờ** trả traceback, đường dẫn `.py`, `argv`, mã thoát, pid.
4. **Bắt `SystemExit`**: lõi dùng `raise SystemExit('✗ …')` cho lỗi người dùng, kể cả trong module thư viện mà giao diện gọi ngay trong tiến trình (`config.can_dia_ban` `config.py:838-843`, `ocr/review.py`, `ocr/ingest.py`, `ocr/excel_report.py`, `excel_io.py`; cả `scripts/` có 120 chỗ `raise SystemExit` / `sys.exit(` trong 27 file; trang Rà soát đang bắt riêng ở `ui/views/3_ra_soat_ocr.py:236`). `SystemExit` không phải `Exception`: trình xử lý `Exception` của FastAPI và `ServerErrorMiddleware` của Starlette (`starlette/middleware/errors.py:165`) không bắt; uvicorn bắt ở tầng dưới (`uvicorn/protocols/http/h11_impl.py:414`) và trả 500 chữ thường — máy chủ không chết nhưng sai hợp đồng. Bọc ở lớp gọi lõi: `SystemExit` → 409 / 422 với `cau_loi(str(e))`.
5. Khóa API và token không xuất hiện trong bất kỳ phản hồi nào; tuyến "máy này gọi được model OCR không" chỉ trả có / không + lý do (như `commands.ket_noi_ocr`).
6. `Cache-Control: no-store` cho mọi phản hồi dữ liệu và `index.html`; `X-Content-Type-Options: nosniff`; `Referrer-Policy: no-referrer`; chống nhúng khung (`X-Frame-Options` / `frame-ancestors` chỉ cùng nguồn).
7. Giới hạn cỡ thân theo tuyến (mục 4). Bộ đọc multipart của Starlette trải file lớn ra `%TEMP%` → đảm bảo đóng / dọn (dữ liệu cá nhân, docs/bao-mat-luu-tru.md:19).
8. Tuyến nhận đường dẫn file từ máy khách (trang Đổi tên, chọn Excel đầu vào): chuẩn hóa, và với dữ liệu địa bàn thì từ chối đường dẫn ra ngoài cây địa bàn.
9. uvicorn `access_log=False`, `log_level='warning'`: nhật ký không ghi URL (mã hồ sơ có thể nằm trong đường dẫn). Không đưa tên người, số CCCD vào chuỗi truy vấn — dùng thân POST.

### 11.3 Chống trang web lạ gọi vào `127.0.0.1` (**ĐỀ XUẤT**)

Mối nguy: máy vận hành vừa mở giao diện vừa lướt web; API không có đăng nhập và có tuyến chạy script, xóa, đọc dữ liệu cá nhân.

1. **Kiểm `Host`** ở mọi yêu cầu (kể cả GET và file tĩnh): chỉ nhận `127.0.0.1:<cổng>` và `localhost:<cổng>`; khác → 403. Đây là lớp duy nhất chặn DNS rebinding (khi bị rebinding thì `Origin` trùng `Host` nên kiểm `Origin` vô dụng).
2. **Yêu cầu không phải GET / HEAD**: bắt buộc header tùy biến (dùng lại `X-GTDD: 1`) — trang khác nguồn muốn gửi header này phải qua preflight CORS, mà máy chủ không trả CORS nên bị trình duyệt chặn; và nếu có `Origin` thì phải thuộc danh sách cho phép. Không nhận dữ liệu ghi qua form thường / `text/plain`.
3. **GET không được có tác dụng phụ** (không chạy việc, không mở Explorer, không đổi địa bàn bằng GET).
4. Nếu dùng **WebSocket**: bắt buộc kiểm `Origin` lúc bắt tay (WebSocket không bị chính sách cùng nguồn chặn). Đơn giản hơn: thăm dò HTTP hoặc SSE.
5. Lúc phát triển với máy chủ dev của Nuxt (nguồn khác cổng): chỉ nới danh sách `Origin` khi có cờ dev tường minh, không có trong bản phát hành.
6. Áp cùng lớp kiểm `Host` cho máy chủ tiếp nhận (mục 7.6) với danh sách gồm IP LAN của máy.
7. Test: thiếu header → 403; `Origin` lạ → 403; `Host` lạ → 403; lỗi chưa lường → 500 JSON không có chữ `Traceback` / `.py`.

---

## 12. Rủi ro và câu hỏi mở cần người quyết

Rủi ro kỹ thuật:

1. **Địa bàn là biến của cả tiến trình** (`config.dat_dia_ban` sửa hằng module, không khóa). Streamlit xử lý "tab khác vừa đổi địa bàn" bằng cách bỏ cú bấm và báo **"Địa bàn vừa được đổi ở tab khác: … → …. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần."** (`ui/app.py:582-593, 619-628`; lỗi thật T5-101: xóa nhầm bộ bản đồ của địa bàn khác). API không trạng thái sẽ mất hàng rào này nếu không làm lại: yêu cầu ghi phải mang địa bàn (và thôn) trang đang hiện, lệch → 409 với đúng câu trên. Lựa chọn khác — truyền bộ đường dẫn theo từng yêu cầu như máy chủ tiếp nhận — đòi sửa lớp core (ngoài phạm vi "chỉ viết lại giao diện").
2. **Nạp lại code** trong máy chủ nhiều yêu cầu đồng thời: lớp cũ / lớp mới lẫn nhau, khóa module bị tạo lại, module giữ một bản cầm `config` cũ (mục 1.4-1.5).
3. **Việc dài không qua `JobRunner`** (đọc mã cả thư mục PDF, tải lên kho, chuyển đổi LibreOffice) hiện chạy trong lượt trang kèm thanh tiến độ. FastAPI cần một kiểu "việc trong tiến trình" có tiến độ và hủy, hoặc chấp nhận yêu cầu treo lâu.
4. **Hàng đợi nằm ở trình duyệt** (`tn_hang_doi`, mục 2.2) và trạng thái theo tab (`viec_cuoi`, `doc_xong_da_xem`).
5. **`SystemExit` từ lõi** và trình xử lý lỗi thiếu (mục 11.2).
6. **Tải lên lớn** (1024 MB, cả thư mục trên 1000 file) — mục 4.
7. **Hai lỗi tiềm ẩn của `so_nen`** (địa bàn tính lúc chạy; `config` cũ sau nạp lại) — sửa khi chuyển hay giữ nguyên hành vi?
8. **Bộ test**: 23 file dùng `AppTest` mất tác dụng; `test_tai_lieu_khop_ma` (nhãn ↔ `ui/*.py`), `test_dong_goi` (trang → `ve()`, `.bat`), `test_rs_giao_dien` (toml, phiên bản Streamlit) phải viết lại; số test ở README đổi lớn. Giai đoạn chạy song song hai giao diện làm bẫy quá hạn `AppTest` nặng thêm (mục 8.4).
9. **pytest không thoát trên cây biên dịch** (10/11/2026) chưa rõ nguyên nhân; thêm test `TestClient` có thể làm lộ rõ hơn.
10. **DNS rebinding trên cổng 8510** (mục 7.6) — có sẵn, không do việc chuyển đổi.

Câu hỏi cần người quyết:

1. **Cổng**: giữ 8501 khi chuyển hẳn? Có giai đoạn chạy song song Streamlit cũ + giao diện mới (cần cổng thứ hai và hai lối khởi động) không?
2. **Nạp lại code có còn là yêu cầu ở máy vận hành** (đang chạy mã nguồn, quen "sửa xong F5"), hay chỉ cần cho máy phát triển? Với mã Vue: commit bản build vào git (F5 là có sau `git pull`), hay máy vận hành phải có Node để build?
3. **Bản build tĩnh đặt ở đâu** (`data/templates/…` theo quy ước hiện có, hay thư mục riêng) và ai / lúc nào build khi đóng gói (máy dựng có cần Node)?
4. **Trang Quản trị kho trong bản phát hành**: một bản build chung (mã trang quản trị đi theo gói, chỉ ẩn + chặn ở máy chủ) có chấp nhận được không, hay phải build riêng không chứa nó?
5. **Hai máy chủ**: xác nhận giữ tách (đề xuất mục 7.6)?
6. **Hàng đợi OCR theo thôn và việc dài** đưa về máy chủ (sống qua đóng tab) hay giữ ở trình duyệt như hiện nay?
7. **Ngoại tuyến**: bản chỉ Rà soát / chỉ Đổi tên chạy trên máy có thể không có Internet — xác nhận yêu cầu "không tải phông, biểu tượng, thư viện từ mạng lúc chạy" cho bản build Nuxt UI.
8. **Kiểm thử phía Vue**: có viết test không, đếm vào đâu, và quy ước "README ghi số test" áp thế nào.
9. **Đường dẫn trang**: giữ các đường dẫn hiện có (`luong_ocr`, `ra_soat_ocr`, `so_theo_doi`, `ban_do`, `bao_cao_ngay`, `huong_dan`, `tien_do`, `tiep_nhan`, `doi_ten_gcn`, `nhap_don`, `quan_tri_kho`; trang mặc định ở gốc) để liên kết trong câu chữ và dấu trang cũ còn dùng được?
10. **Bản macOS** (chỉ Rà soát, `chay_giao_dien.command`) có tiếp tục hỗ trợ sau khi chuyển không?

---

# Bổ sung sau soát

Soát độc lập ngày 10/11/2026: chỉ đọc mã, không chạy test, không chạy ứng dụng, không chạy graphify. Lúc soát thư mục làm việc đã được một phiên khác chuyển sang `main` = `87b3579`; mười hai đường dẫn mã trong phạm vi giống hệt nhau giữa `958c9c2` và `87b3579` (mục C) nên `file:dòng` của các file đó đúng cho cả hai commit. Dẫn chứng `scripts/config.py` dưới đây ghi theo số dòng của `958c9c2` như phần trên (từ dòng 999 trở đi bản `87b3579` lệch +1), trừ chỗ ghi rõ "(87b3579)".

Cách kiểm: đã mở đúng chỗ và đối chiếu hơn 60 dẫn chứng `file:dòng` của bản đặc tả (bảng 1.2, 1.3, 2.4, 2.5, 2.6, 2.7, mục 2.8, 3, 4, 5.2, 5.4, 6.1–6.3, 7.1–7.4, 8.1–8.2, 9.2, 11.1, các dòng thư viện starlette / uvicorn, các số đếm 120 chỗ `AppTest.from_*` trong 23 file, 16 chỗ `TestClient`, 120 chỗ `SystemExit` trong 27 file, phụ thuộc của Streamlit / FastAPI theo metadata gói). Tất cả khớp, trừ tám điểm ở mục A.

Hai phép thử độc lập nằm ngoài dự án, không import mã dự án (cùng phiên bản thư viện nêu ở đầu bản đặc tả): `C:\Users\ducth\AppData\Local\Temp\claude\eb935663b94e402f\2b0a5759-616a-4011-8fbe-bc6e8c96424a\scratchpad\thu_systemexit\thu.py` (uvicorn thật trên cổng tạm của 127.0.0.1) và `C:\Users\ducth\AppData\Local\Temp\claude\eb935663b94e402f\2b0a5759-616a-4011-8fbe-bc6e8c96424a\scratchpad\thu_systemexit\thu2.py` (TestClient, không mở cổng). Kết quả dùng ở A.1 và B.1.

## A. Sai cần sửa

1. **Mục 11.2 điểm 4, tóm tắt điểm 4, mục 7.5, rủi ro 5 — "uvicorn bắt `SystemExit` ở tầng dưới, trả 500 chữ thường; máy chủ không chết"** → chỉ đúng khi chồng middleware không có `BaseHTTPMiddleware`. Mẫu `ranh_gioi` mà mục 7.5 khuyên dùng lại được khai bằng `@app.middleware('http')` (`scripts/may_chu/ung_dung.py:106`), tức `BaseHTTPMiddleware`: phần app phía dưới chạy trong một task con chỉ bắt `Exception` (`starlette/middleware/base.py:144-153`); `SystemExit` thoát khỏi task con và bị asyncio ném lại ra vòng lặp sự kiện (`asyncio/tasks.py:318-320`) → máy khách nhận 500 rồi **`uvicorn.Server.run()` ném `SystemExit`, cả tiến trình máy chủ thoát**. Kết quả thử (`thu.py`): không middleware → 500, máy chủ còn trả lời yêu cầu kế (tuyến `async def` lẫn `def`); có `@app.middleware('http')` → 500 rồi máy chủ thoát (cả hai kiểu tuyến). Hệ quả với máy chủ giao diện: một yêu cầu chạm `config.can_dia_ban()` khi chưa chọn địa bàn (`scripts/config.py:838-843`, mọi `thu_muc_dot` đều đi qua — `:334-337`), một ZIP bị từ chối (`scripts/ocr/ingest.py:111-122`), một bảng rà soát hỏng (`scripts/ocr/review.py:335-344`) là tắt máy chủ; `atexit` của `JobRunner` khi đó giết luôn việc đang chạy (`ui/core/runner.py:38, 107-113`) và hẹn ghi sổ bị hủy (`ui/core/so_nen.py:112-118, 129`). Điều đúng: lớp ranh giới viết bằng middleware ASGI thuần (lớp có `__call__(scope, receive, send)`; kiểm `Host` có sẵn `starlette.middleware.trustedhost.TrustedHostMiddleware` cũng là ASGI thuần), **và** `SystemExit` được đổi thành lỗi HTTP ngay trong tuyến / lớp gọi lõi, không để lọt ra khỏi hàm xử lý; kèm một test chạy trên tiến trình uvicorn thật (chưa thử hành vi này dưới `TestClient`).
2. **Mục 5.2 đoạn cuối — "log từng việc của runner … ở `data\_he_thong\log_giao_dien\` của thư mục chứa file `.bat` (không theo `GTDD_DATA_ROOT`)"** → log việc của runner nằm ở `config.HE_THONG_LOG_UI` = `<DATA_ROOT>/data/_he_thong/log_giao_dien` (`ui/core/runner.py:20`; `scripts/config.py:265, 976-977`) nên **có** theo `GTDD_DATA_ROOT`; `tiep_nhan.log` do nút Mở nhận hồ sơ ghi cũng theo `DATA_ROOT` (`ui/core/tiep_nhan.py:121-127`). Chỉ `khay.log` và `tiep_nhan.log` do `.bat` ghi là theo thư mục chứa `.bat` (`chay_giao_dien.bat:60, 127, 129`).
3. **Mục 7.2 — xếp `POST /api/ghep-noi` vào nhóm "phụ thuộc `thiet_bi` — cookie"** → tuyến này không có `Depends(thiet_bi)` (`ung_dung.py:188-189`): công khai, chỉ chặn bằng PIN và khóa tạm theo IP (`:190-198`). Nhóm công khai là `GET /`, `/tinh/*`, `GET /api/suc-khoe`, `POST /api/ghep-noi`.
4. **Mục 5.3 — "`.claude/launch.json` (ba cấu hình …)"** → có bốn cấu hình; cấu hình thứ tư `tiep-nhan` chạy `scripts/may_chu_tiep_nhan.py --dia-chi 127.0.0.1 --cong 8510` (`.claude/launch.json:55-68`): thêm một chỗ ghi cứng 8510 không test nào canh. Cấu hình `giao-dien-kho` còn đặt `GTDD_DIA_BAN` và `GTDD_MAY` cho chính tiến trình giao diện (liên quan điểm 5).
5. **Mục 1.4, hàng `scripts/config.py` — "import lại đọc `data/cau_hinh.json` → đúng địa bàn nếu lần đổi gần nhất gọi `luu=True`"** → thiếu điều kiện: `chon_dia_ban` ưu tiên biến môi trường `GTDD_DIA_BAN` trước `cau_hinh.json` (`scripts/config.py:128-129`). Tiến trình máy chủ có sẵn biến này (cấu hình `giao-dien-kho`, hoặc máy đặt ở mức người dùng) thì mỗi lần nạp lại code địa bàn quay về giá trị của biến, bỏ lựa chọn vừa đổi ở thanh bên; máy chủ tiếp nhận cũng đọc biến này trước (`ung_dung.py:46-47`).
6. **Mục 7.6, hàng Vòng đời — "máy chủ tiếp nhận sống qua lần khởi động lại giao diện"** → không: ở chế độ khay, giao diện thoát thì khay `taskkill` luôn máy chủ tiếp nhận rồi thoát (`chay_giao_dien.bat:237-242`), **Thoát** tắt cả hai (`:218-223`); ở chế độ cửa sổ đen hai tiến trình chung một console (`:60-61`). Chỉ bản do nút Mở nhận hồ sơ tự khởi động (`DETACHED_PROCESS` — `ui/core/tiep_nhan.py:123-127`) mới sống tiếp sau khi đóng cửa sổ đen. Nửa sau của ô ("chết thì khay chỉ cảnh báo") đúng (`:244-247`).
7. **Tóm tắt điểm 2, mục 7.5, mục 8.3 — "hàm dựng app nhận `root` / `root_mau` → test trên cây tạm, không đụng `config` thật"** → đúng với `scripts/may_chu` vì nó truyền bộ đường dẫn `dd` cho hàm lõi (`ung_dung.py:49-53`), nhưng lớp `ui/core` đọc hằng toàn cục của `config` (`ui/core/paths.py:33-41, 58-59, 307-308`; `commands.py:214, 223`; `so_nen.py:34`; `runner.py:20`). Tham số `root=` của app giao diện vì vậy **không tự tách** dữ liệu: nó chỉ đúng khi `config` toàn cục đã được `dia_ban_tam` trỏ sang cùng cây (fixture ở mục 8.3 ngầm dựa vào điều đó). Phải ghi rõ ràng buộc này và cho hàm dựng app tự kiểm `root == config.DATA_ROOT` (lệch thì không dựng) để một test quên `dia_ban_tam` không ghi vào dữ liệu thật.
8. **Mục 6.1 bước 5 — "`kiem_vo` dừng nếu còn `.py` quá 12 dòng hay có `def` / `class`"** → cả `lambda` (`dong_goi/dong_goi.py:178`).

## B. Sót

Lớp lỗi, ranh giới, đầu vào:

1. **404 / 405 không ra `{"loi"}`.** `ung_dung.py:14, 81-83` đăng ký trình xử lý cho `fastapi.HTTPException` (lớp con); lỗi do Starlette ném — tuyến không có, sai phương thức, file tĩnh `/tinh/*` thiếu — dùng lớp cha nên rơi về trình xử lý mặc định. Kết quả thử (`thu2.py`, cùng cách đăng ký): tuyến tự ném 409 → `{"loi": …}`; `GET /khong-co` → 404 `{"detail":"Not Found"}`; sai phương thức → 405 `{"detail":"Method Not Allowed"}`; file tĩnh thiếu → 404 `{"detail":"Not Found"}`. Máy chủ mới phải đăng ký cho `starlette.exceptions.HTTPException`, và phần trả `index.html` cho đường dẫn trang của SPA không được nuốt 404 của `/api/*`.
2. **Mất chốt "chỉ chọn được giá trị trong danh sách".** Ở Streamlit ô chọn gửi chỉ số, máy chủ tự tra lại danh sách nó vừa dựng; API nhận chuỗi tự do. Mục 11.2 điểm 8 mới nói tới đường dẫn file. Phải kiểm ở máy chủ mọi định danh dùng để ghép đường dẫn: địa bàn đúng dạng (`scripts/config.py:105-109`) **và có trong danh sách đang liệt kê** — `dat_dia_ban` không kiểm tồn tại (`:850-859`), danh sách lấy ở `ui/app.py:511-517`; mã phiên qua `loi_ma_phien` (`:320-340`, `thu_muc_dot` ném `ValueError`); thôn / đơn vị qua `loi_don_vi` (`:378-391`); tên bảng rà soát, bộ bản đồ, tờ, mã hồ sơ, tên file tải lên theo danh sách máy chủ liệt kê. Mẫu có sẵn: `kho_tam.thu_muc` từ chối `/`, `\`, `..`, tên bắt đầu bằng dấu chấm (`scripts/may_chu/kho_tam.py:80-84`).
3. **Ba cổng chặn cấp ứng dụng** chạy trước mọi trang phải thành phụ thuộc chung của mọi tuyến dữ liệu: chế độ kho chưa đăng nhập (`ui/app.py:630-633`, trừ Hỏi đáp), Gmail chưa được chia sẻ địa bàn đang làm (`:635-638`), chưa chọn địa bàn (`:640-645`, trừ Hỏi đáp và Đổi tên theo mã GCN; bản chỉ Rà soát có câu riêng). Thiếu lớp này thì tuyến chạm `can_dia_ban()` — vừa là `SystemExit` (A.1), vừa trả câu có gợi ý dòng lệnh "thêm --dia-ban …, đặt biến GTDD_DIA_BAN …" và danh sách địa bàn của `PROJECT_ROOT` (`scripts/config.py:842-843`), trái quy ước thông báo không lộ lệnh.
4. **Bấm lặp / hai yêu cầu cùng lúc từ một tab.** Streamlit chạy tuần tự từng lượt của một phiên trình duyệt; API thì hai POST giống nhau có thể chạy song song (Lưu hai lần, Chuyển hai lần, Đổi tên hai lần). Khóa cấp module chỉ xếp hàng chứ không khử trùng. Cần khóa nút trong lúc chờ ở SPA và khóa lặp phía máy chủ cho thao tác không lũy đẳng (mẫu `op` — `ung_dung.py:242-247`).
5. **"GET không có tác dụng phụ" (mục 11.3 điểm 3) đang có ba ngoại lệ** phải quyết giữ dưới dạng nào: mở trang Tiến độ ghi mốc ngày `tien_do/moc_<ngày>.json` (`ui/views/9_tien_do.py:105`; `ui/core/tien_do.py:605-619`); mở một hồ sơ ở trang Rà soát khởi động luồng nền ghi tọa độ vào JSON hồ sơ (điểm 15); tải trang kích nạp lại code và xóa nhớ đệm (`ui/app.py:24, 174-176`).
6. **Câu báo có markdown và liên kết nội bộ** do lõi / thân trang dựng sẵn (`[Rà soát OCR](ra_soat_ocr)`, `**…**`, `` `…` `` — `ui/trang/chay_buoc.py:711-720, 733`): SPA cần một bộ hiển thị markdown nhẹ, an toàn, hiểu liên kết theo đường dẫn trang cũ.

Địa bàn:

7. **Khóa "đang có việc chạy" phải kiểm ở máy chủ**, không chỉ khóa nút: đổi tỉnh / phường / thôn, nút Thêm, hộp khai báo, Lưu danh sách thôn / mã xã / danh sách đã làm, Tạo địa bàn / Tạo trên kho / Gửi yêu cầu (`ui/app.py:311, 341-343, 381, 416, 457, 479, 495, 532-542, 550, 576`); Đăng xuất Gmail, Giải phóng khóa của máy này, Đẩy tiếp lên kho (`ui/core/kho_ui.py:1008, 1032, 1048`). Mục 2.2 chỉ nhắc khóa ở thanh bên.
8. **Đổi địa bàn giữa lúc một yêu cầu khác đang chạy.** Hàng rào hiện có chỉ so địa bàn ở đầu lượt (`ui/app.py:582-593`); một yêu cầu dài đọc `config.*` ở nhiều thời điểm có thể bắc qua lần đổi. Streamlit cũng có khe này, API nhiều yêu cầu song song làm nó rộng hơn. **ĐỀ XUẤT**: tuyến đổi địa bàn / thôn cầm khóa ghi, mọi tuyến dùng địa bàn cầm khóa đọc (làm ở lớp API, không đụng lõi).
9. **Phản hồi đọc cũng phải cho biết nó tính theo địa bàn / thôn nào** (hoặc yêu cầu đọc cũng mang địa bàn): nếu không, SPA hiện dữ liệu địa bàn B dưới tiêu đề địa bàn A sau khi tab khác đổi. Trang còn dùng cờ `dia_ban_doi_luot_nay` để bỏ việc chờ của lượt trước (`ui/app.py:620`). Câu cho trường hợp Thôn / TDP đổi ở tab khác chưa được chép vào bản đặc tả (`ui/app.py:325-335, 625-628`).

Chạy việc:

10. **"POST dừng" không thể chỉ là `runner.stop()`.** Dừng Đọc bản đồ: chế độ máy `runner.stop()` rồi tắt MicroStation theo PID đã ghi và bỏ raw của tờ dở; chế độ kho giết `pid_script` trong vùng tạm, và **không** dừng runner khi bộ chạy đang đẩy lên / kiểm (`ui/views/5_ban_do.py:879-902`). Các chỗ dừng khác: `ui/views/7_bao_cao_ngay.py:72`, `ui/views/8_quan_tri_kho.py:86`. API dừng phải rẽ theo loại việc.
11. **"POST chạy" phải kiểm lại lúc bấm** những thứ trang đang kiểm lúc vẽ: lỗi dựng lệnh và máy không gọi được model OCR (`ui/trang/chay_buoc.py:628-655`); chế độ kho, Bước 1: cảnh báo ghi đè chưa từng hiện ở lượt người dùng thấy thì lần bấm đầu chỉ cảnh báo, không chạy (`:254-268, 637-639, 657-659`); `stage` phải là số nguyên 0–5 — `STAGES[stage]` ném `KeyError` trước khi tới nhánh "Bước không hợp lệ" (`ui/core/commands.py:173, 288-289`); `build_argv(1, …)` ở chế độ kho gọi Drive (`commands.py:210-213`) nên cũng phải chạy ngoài vòng sự kiện như `ket_noi_ocr`. Lý do của `ket_noi_ocr` có thể chứa tên biến khóa (không chứa giá trị — `scripts/ocr/llm_ocr.py:83-84`).
12. **Dữ kiện trang đang tự suy từ `argv`** — mục 2.9 giấu `argv` thì API trạng thái phải trả thay: việc có qua bộ chạy kho không (`chay_buoc.py:385`), có `--chi-tao-ra-soat` không (`:705`), script gốc để nhắc "việc của trang khác" (`:730-737`), phiên mà việc đang đụng (`ui/views/3_ra_soat_ocr.py:411, 534`), Bước 2 đang chạy trên sổ (`ui/views/4_so_theo_doi.py:313`), bộ và file đang đọc (`ui/core/ban_do.py:827`).
13. **Việc nằm ngoài `JobRunner` mà trang phải tôn trọng:** đọc bản đồ ngầm `xuat_ban_do_ngam.bat` — tiến trình tách rời, sống qua lần tắt giao diện, ghi `data/_he_thong/ban_do/dang_chay.pid` (`scripts/xuat_ban_do_ngam.py:33-34, 81`); trang Bản đồ khóa Đọc / Bỏ / tải .dgn khi nó chạy (`ui/views/5_ban_do.py:729, 749-752, 1122`). Mục 2.2 chỉ kể việc dài chạy trong lượt trang.
14. **Bốn chỗ tự làm mới chưa nêu ở mục 2.6:** Bản đồ 3 giây (`ui/views/5_ban_do.py:1107`), Báo cáo ngày 3 giây (`ui/views/7_bao_cao_ngay.py:62`), Quản trị kho 2 giây (`ui/views/8_quan_tri_kho.py:76`), chờ đăng nhập Google 2 giây (`ui/core/kho_ui.py:962`).
15. **Tiến trình con và cây dữ liệu.** `runner.start` và `so_nen._chay_script` chỉ truyền `GTDD_DIA_BAN`; gốc dữ liệu của tiến trình con lấy từ `GTDD_DATA_ROOT` trong môi trường (`scripts/config.py:976-977`). Test đường thật của `so_nen` phải tự đặt biến này (`tests/test_so_nen.py:209`). Máy chủ mới phải truyền `GTDD_DATA_ROOT` = gốc của app cho mọi tiến trình con, nếu không một test API bấm "chạy" thật sẽ chạy script trên `data/` thật. Liên quan: `LOG_DIR` của runner dùng chung chốt lúc import (`ui/core/runner.py:20, 24`); `extra_env={'GTDD_DIA_BAN': None}` làm `Popen` ném `TypeError` (`ui/views/7_bao_cao_ngay.py:79`, `ui/views/5_ban_do.py:805` chỉ an toàn vì trang đứng sau cổng "đã chọn địa bàn").

Ghi nền:

16. **Còn một việc ghi nền thứ ba chưa có trong mục 3 và bảng 1.4:** `ui/core/images.py:150-174` — mở hồ sơ ở trang Rà soát (`ui/views/3_ra_soat_ocr.py:350, 368`) khởi động luồng daemon chạy RapidOCR (~2 giây / trang) rồi **ghi lại JSON hồ sơ** qua `<tên>.json.tmp` + `os.replace` (`scripts/ocr/toa_do.py:365-380`); mỗi (đường dẫn, mtime) một lần mỗi tiến trình nhờ tập `_toa_do_dang` cấp module (mất khi nạp lại). Kèm luồng tải trước ảnh `tai_truoc` và nhớ đệm `lru_cache(160)` ảnh JPEG (`images.py:50-68`). Trạng thái cấp module khác chưa có trong bảng 1.4: `scripts/excel_io.py:99`.
17. **`so_nen` không có hạn chờ:** `subprocess.run` không `timeout` (`ui/core/so_nen.py:45`) — tiến trình con treo thì cờ `dang_chay` của phiên bật mãi, mọi lần lưu sau chỉ đặt cờ `lai`, sổ không được ghi nền tới khi khởi động lại; `can_dia_ban()` ném `SystemExit` trong luồng hẹn giờ cũng để lại cờ này vì `:95-98` chỉ bắt `Exception`.

Nạp lại code:

18. Mục 1.5 chưa trả lời: (a) **gọi `chup()` lúc nào** — thiếu nó, module import muộn trong một yêu cầu rồi bị sửa trước lần tải trang kế sẽ không được nạp lại (`ui/core/nap_lai.py:16-17, 78-81`; `tests/test_nap_lai.py:49-62`); (b) **dựng lại app lỗi** (file đang sửa dở, `SyntaxError`): module import hỏng không còn trong `sys.modules` nên file của nó không được so mtime nữa (`nap_lai.py:96-99`) → nếu chỉ dựng lại khi `kiem_tra()` báo đổi thì sửa xong vẫn kẹt bản cũ; vỏ phải nhớ "lần dựng trước lỗi" và thử lại ở mỗi lần tải trang; (c) sự kiện `lifespan` thuộc về vỏ, không thuộc app bị thay; (d) **tab đang mở chạy JS cũ** sau khi máy chủ lên bản mới — API cần trả mã bản để SPA nhắc tải lại; (e) dòng "GTDD · phiên bản <commit> <ngày>" lấy từ `git log` hoặc `PHIEN_BAN.txt`, tính một lần mỗi lần nạp (`ui/core/paths.py:322-341`; `ui/app.py:616-617`).

Khởi động, máy chủ tiếp nhận:

19. **Máy chủ giao diện tự khởi động máy chủ tiếp nhận và chạy PowerShell xin quyền quản trị** (nút Mở nhận hồ sơ): `khoi_dong_may_chu` tạo tiến trình tách rời bằng `sys.executable`, nối đuôi `tiep_nhan.log` (`ui/core/tiep_nhan.py:114-134`); `mo_tuong_lua` chạy `mo_cong_tiep_nhan.ps1 -TuDong` (`:81-111`). Suy ra: máy chủ giao diện phải chạy trong phiên đăng nhập của người dùng (không dạng dịch vụ) — cùng lý do với mở Explorer, hộp chọn thư mục, trình duyệt đăng nhập Google, MicroStation; và **SPA không gọi thẳng cổng 8510** (khác nguồn, `ranh_gioi` so `Origin` với `Host` — `ung_dung.py:111-113`): máy chủ giao diện gọi hộ với `X-GTDD: 1` (`tiep_nhan.py:28-42`). Máy chủ bản cũ còn chạy thì báo "khởi động lại chay_giao_dien.bat để chạy bản máy chủ mới" (`tiep_nhan.py:141-145`).
20. **Chốt nghiệp vụ của máy chủ tiếp nhận mà mục 7 chỉ kể tuyến** (phải giữ nếu đụng tới): điện thoại chỉ thấy hồ sơ của mình (`ung_dung.py:138-142`); chưa chọn địa bàn / chưa khai thôn / thôn lạ → 409 kèm câu nhắc **nhãn của giao diện** ("thanh bên", "Sửa danh sách", "Mở nhận hồ sơ" — `:52, 198, 214, 224`), giao diện mới đổi nhãn thì sửa các câu này; khóa gửi ảnh `op` 12–80 ký tự và kiểm cỡ lần hai sau khi đọc (`:242-250`); `rev` chỉ được kiểm **khi máy khách gửi** (`kho_tam.py:150-153`); `bia_rev` bỏ kết quả đọc mã của bìa cũ (`:145-148, 255-262`); ba kiểu trùng mã, không tự thêm " (2)" (`chuyen.py:17-40, 69-75`); ảnh bị thay vào `_xoa/`, bỏ EXIF, từ chối HEIC (`kho_tam.py:216-223`; `anh.py:20-41`); Đóng phiên thu hồi mọi thiết bị (`thiet_bi.py:99-112`). Yêu cầu không có `Content-Length` (gửi từng khúc) lọt qua kiểm cỡ của middleware (`ung_dung.py:114-118`).

Đóng gói:

21. Tham số của `dong_goi.py` chưa nêu: `--google-client`, `--thu-muc`, `--song-song`; `--chi-ra-soat` và `--chi-doi-ten` loại trừ nhau; macOS chỉ dựng `--chi-ra-soat` (`dong_goi/dong_goi.py:282-306`). Chỗ dùng cờ bản chưa nêu: câu chữ riêng của bản chỉ Rà soát (`ui/app.py:491, 642`; `ui/views/3_ra_soat_ocr.py:67`), ẩn cột *Nguồn mã* / *Máy đọc* ở bản đóng gói (`ui/views/11_doi_ten_gcn.py:26`).
22. Tiền lệ Nuitka của `scripts/may_chu` (log dựng 10/11/2026 có dòng "Successfully created … may_chu.cp313-win_amd64.pyd") chỉ phủ những gì gói đó dùng: `Depends`, `File` / `Form` / `UploadFile`, `Request`, tham số đường dẫn và truy vấn kiểu đơn. Chưa có tiền lệ cho model Pydantic ở chữ ký, `APIRouter`, `lifespan`, phản hồi dòng (SSE), WebSocket — dùng thì phải có test API chạy trên cây đã biên dịch ở bước [7]. Bản build tĩnh nếu commit vào git cần luật riêng trong `.gitattributes` (hiện `* text=auto` sẽ đổi xuống dòng của file JS / CSS khi checkout). `altair` (`ui/views/9_tien_do.py:8`) và `branca` / `folium` (`ui/views/5_ban_do.py:21-25`) chỉ có nhờ Streamlit / folium — bỏ trang thì bỏ theo. Lên bản bằng giải nén đè (`docs/dong-goi.md:51`) để lại file của bản Streamlit cũ (`.streamlit/`, vỏ `ui/views/*.py`): máy chủ mới không được vấp vào chúng.

Test:

23. Test đang canh hành vi hạ tầng mà bản đặc tả chưa nêu như hành vi phải giữ: `tests/test_rs_kho.py:172-181` (JobRunner đăng ký `atexit` — đóng giao diện thì tiến trình con dừng, khóa kho tự hết hạn, vùng tạm giữ lại để Đẩy tiếp); `tests/test_rs_he_thong.py:1163` (dừng runner không tới MicroStation — lượt đọc sau tự tắt); `tests/test_ui_pages.py:250-266` (việc của luồng kia: trang này chỉ cảnh báo, nút Chạy khóa); `tests/test_rs_ra_soat_ocr.py:326-362` (điều kiện hẹn ghi sổ nền và câu trên thanh trạng thái); `tests/test_rs_giao_dien.py:850-950` (bốn test hai tab đổi địa bàn); `tests/test_tien_trinh.py` (4 test đọc tiến độ / pha kho). Chốt "Đang có việc chạy trên phiên này (Bước 4/5), chờ xong." (`ui/views/3_ra_soat_ocr.py:411-412, 534-535`) **không có test nào**.

Lỗi có sẵn trong code hiện tại (ngoài hai lỗi `so_nen` bản đặc tả đã nêu — đọc lại mã thì cả hai đều có thật):

- a. **Chốt theo phiên không nhận ra Bước 4 chạy theo đơn vị.** Ba chỗ so `mã phiên in argv` (`ui/views/3_ra_soat_ocr.py:411, 534, 568`) nhưng Bước 4 OCR mới chỉ có `--don-vi <thôn>` (`ui/core/commands.py:239-244`), không có mã phiên `ocr_<…>` → khi Bước 4 đang OCR một thôn (kể cả từ hàng đợi Tiếp nhận), Lưu / Xóa dòng ở trang Rà soát không bị chặn và ghi sổ nền không hoãn. Khá chắc (đọc mã; không có test).
- b. **404 / 405 trả `{"detail"}`** ở máy chủ tiếp nhận (điểm B.1). Chắc (thử cùng cách đăng ký).
- c. **Cookie thiết bị không được gia hạn ở trình duyệt:** `max_age` đặt một lần lúc ghép nối (`ung_dung.py:201`) trong khi phía máy chủ gia hạn theo lần dùng cuối (`thiet_bi.py:156-160`) → sau 12 giờ kể từ lúc ghép nối trình duyệt bỏ cookie dù đang dùng, khác chú thích "kể từ lần dùng cuối" (`scripts/config.py:1058`; `thiet_bi.py:7`). Khá chắc.
- d. **`may_chu_tiep_nhan.py --dia-ban` bỏ qua `GTDD_DATA_ROOT`:** `config.dat_dia_ban(args.dia_ban)` gọi thiếu `root` (`scripts/may_chu_tiep_nhan.py:54`) nên đặt lại `DATA_ROOT` về gốc dự án (`scripts/config.py:853-855`) — đúng cái bẫy mục 9.2 mô tả. Chắc.
- e. **`runner.start` hỏng giữa chừng để lại trạng thái lệch:** nhãn, `argv`, `ended_at = None` đã đặt trước `Popen` (`ui/core/runner.py:71-80`); `Popen` ném lỗi thì `_proc` vẫn là việc cũ, lần `_reap` kế gán mã thoát của việc cũ cho nhãn mới và tăng `finished_count`. Chắc về logic, hiếm gặp.
- f. **Mẫu `ranh_gioi` làm sập máy chủ nếu tuyến ném `SystemExit`** (A.1). Chắc về cơ chế; chưa thấy tuyến nào của máy chủ tiếp nhận chạm `SystemExit`.
- g. **Máy chủ tiếp nhận do nút Mở nhận hồ sơ khởi động sống tiếp sau khi đóng cửa sổ đen** (tách rời, không còn console — `ui/core/tiep_nhan.py:123-127`), vẫn nghe mọi card mạng. Khá chắc.
- h. **Ghi tọa độ nền không so mtime trước khi đổi tên** (`scripts/ocr/toa_do.py:371-379`): Bước 4 `--phan-tich-lai` ghi lại JSON hồ sơ trong lúc luồng nền đang tính thì bị ghi đè bằng bản cũ. Nghi ngờ (khe vài giây, chưa tái hiện).
- i. **Thân yêu cầu gửi từng khúc không bị giới hạn** ở máy chủ tiếp nhận (`ung_dung.py:114-118`; cỡ chỉ được kiểm sau khi đã đọc hết — `:248-250`). Khá chắc về việc lọt kiểm; mức ảnh hưởng chưa đo.

Tài liệu lệch code gặp thêm: `docs/dong-goi.md:240` nói bộ test bản macOS chạy bằng venv `py_mac`, code chạy bằng Python máy dựng (`dong_goi/dong_goi.py:416`); `docs/giao-dien.md:470` ghi thông báo có "♻️", code dùng biểu tượng `:material/autorenew:` (`ui/app.py:176`); chú thích thời hạn cookie (lỗi c).

## C. Thay đổi trên nhánh chính (`87b3579`) so với `958c9c2`

`git diff --stat 958c9c2 87b3579 -- ui/core/nap_lai.py ui/core/runner.py ui/core/so_nen.py ui/core/commands.py ui/core/logview.py .streamlit chay_giao_dien.bat dong_goi scripts/may_chu scripts/may_chu_tiep_nhan.py tests/conftest.py requirements.txt` → **rỗng**: không file mã nào trong phạm vi đổi. `docs/dong-goi.md` và `docs/bao-mat-luu-tru.md` cũng không đổi.

Giữa hai commit chỉ có PR #129 (Bước 3: Kính gửi / địa danh dòng ký theo địa bàn): 12 file, +134 / −67. Phần chạm tới bản đặc tả này:

| File | Đổi gì | Việc phải cập nhật trong bản đặc tả |
|---|---|---|
| `README.md:120` | "1236 test" → "1240 test" | mục 8.5 ghi 1240 |
| `tests/test_buoc3.py`, `tests/test_nhap_don.py` | +4 test | không ảnh hưởng hạ tầng |
| `scripts/config.py` | chú thích `DIA_DANH_KY` thành hai dòng (dòng 998-999) | mọi dẫn chứng `config.py` từ dòng 999 trở đi **cộng 1**: 1022-1025 → 1023-1026; 1023-1024 → 1024-1025; 1042 → 1043; 1049-1051 → 1050-1052; 1054 → 1055; 1069 → 1070; 1072-1073 → 1073-1074; 1077-1078 → 1078-1079; 1079-1097 → 1080-1098; 1085-1087 → 1086-1088. Dẫn chứng dưới dòng 999 (16, 20-42, 115-134, 185, 194, 237, 838-859, 926, 948-958, 976-979) giữ nguyên |
| `docs/bao-tri.md` | sửa dòng 83, thêm một hàng bảng mốc sau dòng 200 | dẫn chứng từ dòng 202 trở đi **cộng 1**: 207-226 → 208-227; 214-216 → 215-217; 218-219 → 219-220; 219 → 220; 223, 226 → 224, 227. Các dẫn chứng 18-25, 33-38, 52, 54, 64, 89 giữ nguyên |
| `docs/loi-thuong-gap.md` | thêm một hàng ở dòng 54 | 172-177 → 173-178; 211 → 212 |
| `docs/kien-truc.md`, `docs/giao-dien.md`, `docs/HUONG_DAN_SU_DUNG.md`, `docs/cac-buoc.md` | sửa chữ tại chỗ, không đổi số dòng | không (mục 10 của `giao-dien.md` không đổi) |
| `scripts/3_generate_forms.py`, `ui/core/don_dang_ky.py` | hàm `kinh_gui_mac_dinh`, `dia_danh_mac_dinh`, `dat_kinh_gui` chuyển về script Bước 3 | không thuộc phần này (liên quan đặc tả trang Nhập đơn đăng ký) |

Lưu ý quy trình: thư mục làm việc dùng chung nhiều phiên, đã đổi nhánh ngay trong lúc soát — người viết code nên ghim SHA khi đọc `file:dòng`.

## D. Danh sách kiểm hành vi phải giữ

Nhãn: [VỎ] vỏ máy chủ, ranh giới, lỗi · [ĐỊA BÀN] ngữ cảnh địa bàn / thôn · [VIỆC] chạy việc, log · [GHI NỀN] · [NẠP LẠI] · [KHỞI ĐỘNG] · [TIẾP NHẬN] · [ĐÓNG GÓI] · [TEST]. "(mới)" = yêu cầu phát sinh do kiến trúc mới, tương đương một bảo vệ đang có sẵn nhờ Streamlit. "⚠" = hiện chưa đạt (lỗi có sẵn), cần người quyết sửa khi chuyển.

Mất dữ liệu, ghi nhầm, mất việc đang chạy:

1. [VỎ] (mới) Tuyến gọi lõi ném `SystemExit('✗ …')` (chưa chọn địa bàn, ZIP bị từ chối, bảng rà soát hỏng) → phản hồi 4xx `{"loi": …}` và máy chủ **vẫn trả lời** yêu cầu kế tiếp; kiểm trên tiến trình uvicorn thật (A.1).
2. [VỎ] (mới) Lớp ranh giới không dựng bằng `@app.middleware('http')` / `BaseHTTPMiddleware`; có test ném `SystemExit` trong một tuyến rồi gọi sức khỏe vẫn 200.
3. [VIỆC] Một tiến trình, một worker, không `--reload`; `JobRunner` một bản suốt tiến trình, nạp lại code không tạo bản thứ hai (`ui/core/runner.py:135-143`; `ui/core/nap_lai.py:26`).
4. [VIỆC] Đang có việc mà gọi chạy việc khác (từ tab khác, hay hai yêu cầu cùng lúc) → 409 câu "Đang chạy: <nhãn>. Dừng việc đó hoặc chờ xong."; việc đang chạy không bị ảnh hưởng (`runner.py:68-70`; `tests/test_ui_core.py:90-103`).
5. [ĐỊA BÀN] Yêu cầu ghi mang địa bàn khác địa bàn hiện hành → không thực hiện, trả đúng câu "Địa bàn vừa được đổi ở tab khác: A → B. Trang đã nạp lại theo địa bàn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần." (`ui/app.py:582-593, 619-624`; `tests/test_rs_giao_dien.py:850-950`).
6. [ĐỊA BÀN] Như trên với Thôn / TDP: "Thôn / TDP vừa được đổi ở tab khác: … → …. Trang đã nạp lại theo thôn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần." (`ui/app.py:325-335, 625-628`).
7. [ĐỊA BÀN] Đang có việc chạy: máy chủ từ chối đổi địa bàn / thôn, lưu danh sách thôn / mã xã / danh sách đã làm, tạo địa bàn (B.7).
8. [ĐỊA BÀN] Đổi địa bàn luôn ghi `data/cau_hinh.json` với `root=config.DATA_ROOT` — máy chủ tiếp nhận và script chạy tay đọc địa bàn từ file đó (`ui/app.py:464, 498, 564`; `ung_dung.py:46-47`).
9. [ĐỊA BÀN] (mới) Địa bàn, thôn, mã phiên, tên bộ, tên bảng, tên file do máy khách gửi đều được kiểm ở máy chủ trước khi ghép đường dẫn; `..`, đường dẫn tuyệt đối, ký tự cấm, giá trị ngoài danh sách → 4xx, không tạo thư mục mới (B.2).
10. [GHI NỀN] ⚠ Ghi sổ nền dùng địa bàn, thư mục phiên, bảng rà soát của **lúc lưu**; đổi địa bàn trong 60 giây chờ không làm tiến trình nền ghi sổ của địa bàn khác (`ui/core/so_nen.py:34, 38-39` — hiện tính lúc chạy).
11. [GHI NỀN] ⚠ Sau một lần nạp lại code rồi đổi địa bàn, ghi sổ nền vẫn theo địa bàn hiện hành (`so_nen.py:24, 34` — hiện giữ `config` cũ).
12. [GHI NỀN] Mỗi phiên tối đa một tiến trình ghi sổ; lưu trong lúc đang ghi → chạy lại một lần sau khi xong, với bảng của lần lưu mới nhất (`so_nen.py:62-71, 93-103`; `tests/test_so_nen.py:45-59`).
13. [GHI NỀN] Nhiều lần lưu trong 60 giây → một lần chạy, tính từ lần lưu cuối (`so_nen.py:26, 62-80`; `tests/test_so_nen.py:33-42`).
14. [GHI NỀN] Bước 4 / 5 đang chạy trên chính phiên (argv có mã phiên) → hoãn thêm một nhịp, không mất lần ghi (`so_nen.py:82-92`; `tests/test_so_nen.py:62-67`). ⚠ Bước 4 theo `--don-vi` hiện không được nhận ra (lỗi a).
15. [GHI NỀN] Chỉ hẹn ghi sổ khi chế độ máy, địa bàn đã có file sổ, trạng thái vừa lưu là Đã kiểm / Loại bỏ (`ui/views/3_ra_soat_ocr.py:23, 566-568`; `tests/test_rs_ra_soat_ocr.py:326-353`).
16. [GHI NỀN] Ghi sổ nền không đi qua `JobRunner`: nút Lưu và ▶ Chạy không bị khóa trong lúc ghi (`so_nen.py:6, 32-45`).
17. [GHI NỀN] Tắt máy chủ: hủy mọi hẹn giờ ghi sổ; lần lưu chưa ghi sẽ vào sổ ở lần lưu kế hoặc Bước 5 (`so_nen.py:112-118, 124-130`; `tests/test_so_nen.py:82-88`).
18. [GHI NỀN] Quy chủ trên Bản đồ: nhật ký ghi ngay trong yêu cầu, file phân loại ghi ở nền; hàng chờ không mất, không nhân đôi luồng sau một lần nạp lại code (`scripts/quy_chu.py:6-12, 204-215`).
19. [GHI NỀN] Tính tọa độ ô ở nền: mỗi (JSON, mtime) một lần mỗi tiến trình, ghi qua file tạm + `os.replace` (`ui/core/images.py:150-174`; `scripts/ocr/toa_do.py:365-380`).
20. [VIỆC] Tắt máy chủ (Thoát ở khay, đóng cửa sổ đen) → việc đang chạy và mọi tiến trình con của nó dừng (`runner.py:38, 107-123`; `tests/test_ui_core.py:106-121`; `tests/test_rs_kho.py:172-181`).
21. [VIỆC] Dừng Đọc bản đồ: tắt cả MicroStation ngầm theo PID đã ghi, bỏ raw của tờ dở; chế độ kho đang đẩy lên / kiểm thì không dừng bộ chạy (`ui/views/5_ban_do.py:879-902`; `tests/test_rs_he_thong.py:1163`).
22. [VIỆC] Tiến trình con nhận địa bàn qua `GTDD_DIA_BAN`, không qua tham số (`ui/core/commands.py:293-295`; `runner.py:76`).
23. [VIỆC][TEST] (mới) Tiến trình con (runner, ghi sổ nền) làm việc trên đúng cây dữ liệu của app: gốc khác mặc định thì con nhận `GTDD_DATA_ROOT` tương ứng — test API không bao giờ chạy script trên `data/` thật (B.15).
24. [VIỆC] Khóa OCR và token không xuất hiện trong tham số dòng lệnh, log việc, phản hồi API (`ui/trang/chay_buoc.py:661-662`; `scripts/config.py:20-42`).
25. [VIỆC] Chế độ kho: tham số đường dẫn nằm ngoài thư mục địa bàn → không chạy, câu "… nằm ngoài thư mục địa bàn — trên kho Drive chỉ dùng được file trong địa bàn" (`commands.py:147-153`).
26. [VIỆC] Chạy lại Bước 1 trên phiên đã có kết quả: cảnh báo ghi đè hiện trước khi chạy; chế độ kho, cảnh báo chưa từng hiện ở lượt người dùng thấy thì lần bấm đầu không chạy (`commands.py:210-215`; `chay_buoc.py:254-268, 637-639, 657-659`).
27. [VIỆC] Bước 4 Ép chạy lại: kết quả cũ dời vào `_cu_<thời gian>/`, không xóa; ô Ép chạy lại chỉ có hiệu lực cho một lần bấm (`commands.py:261-266`; `chay_buoc.py:669-670`).
28. [VỎ] Chỉ nghe 127.0.0.1; (mới) `Host` ngoài `127.0.0.1:<cổng>` / `localhost:<cổng>` → từ chối (`.streamlit/config.toml:2`; mục 11.3).
29. [VỎ] (mới) Yêu cầu ghi thiếu header tùy biến hoặc có `Origin` lạ → 403; không CORS; không nhận ghi qua form thường.
30. [VỎ] Không có `/docs`, `/redoc`, `/openapi.json` (`ung_dung.py:76`).
31. [TIẾP NHẬN] SPA không gọi thẳng cổng 8510; thao tác quản trị đi qua máy chủ giao diện; máy chủ tiếp nhận tắt thì ghi thẳng module — không bao giờ hai tiến trình cùng ghi một `ho_so.json` (`ui/core/tiep_nhan.py:1-5, 28-42`).
32. [TIẾP NHẬN] Máy chủ tiếp nhận vẫn là tiến trình riêng, cổng 8510, từ chối chạy ở bản chỉ Rà soát / chỉ Đổi tên / chế độ kho (`scripts/may_chu_tiep_nhan.py:40-47`; `tests/test_dong_goi.py:358-371`; `tests/test_may_chu_api.py:219-226`).
33. [TIẾP NHẬN] `/quan-tri/*` chỉ nhận từ chính máy; điện thoại chỉ xem / sửa hồ sơ của chính nó (`ung_dung.py:134-142`; `tests/test_may_chu_api.py:66-67, 121-126`).
34. [TIẾP NHẬN] Chuyển hồ sơ vào thư mục quét bằng một lần đổi tên; trùng mã → trạng thái Trùng mã, không tự thêm " (2)" (`scripts/may_chu/chuyen.py:17-40, 69-75`; `tests/test_may_chu_api.py:130-159`).
35. [TEST] Test API không chạy qua cơ chế nạp lại code; sửa file trong lúc pytest chạy không làm test ghi vào `data/` thật (mục 8.4 bẫy 1).
36. [ĐÓNG GÓI] Gói có `uvicorn` và `python-multipart` (khai tường minh trong `requirements.txt`); bước kiểm có một lần khởi động máy chủ thật bằng Python của gói (`requirements.txt:43-45`; `dong_goi.py:409-417`).
37. [ĐÓNG GÓI] Bản phát hành không gắn tuyến quản trị; bản chỉ Rà soát / chỉ Đổi tên không gắn tuyến của trang khác — gọi thẳng URL cũng bị từ chối (`ui/app.py:204-210`; `scripts/config.py:1069-1078`).
38. [ĐÓNG GÓI] Bản chỉ Rà soát / chỉ Đổi tên luôn chế độ `local`, kể cả máy đặt `KHO_BACKEND=drive` (`scripts/kho/__init__.py:59-60`; `dong_goi.py:422-440`).
39. [ĐÓNG GÓI] Thư mục web tĩnh không nằm trong thư mục gói Python (bước 5 xóa cả thư mục gói) và có mặt trong ZIP (`dong_goi.py:377-379`).

Chặn thao tác:

40. [VIỆC] Một việc một lúc cho cả ứng dụng, kể cả Đọc bản đồ, Báo cáo ngày, việc quản trị kho, Đẩy tiếp lên kho: nút chạy ở mọi trang khóa khi có việc (`chay_buoc.py:649-655`; `ui/views/7_bao_cao_ngay.py:77`; `kho_ui.py:1048`; `ui/views/8_quan_tri_kho.py:102`; `tests/test_ui_pages.py:250-266`).
41. [VIỆC] Lý do khóa ▶ Chạy đúng chữ: "Đang có việc chạy — chờ xong hoặc dừng ở thanh trên." (việc của luồng này) / "Đang có việc chạy ở trang khác — chờ xong hoặc dừng ở trang đó." (`chay_buoc.py:649-651`).
42. [VIỆC] Bước 4 (engine llm) khi máy không gọi được model OCR → không chạy, câu "Máy này không gọi được model OCR (<lý do>). OCR chỉ chạy ở máy có 9router — …"; kiểm ở máy chủ lúc bấm, kết quả kiểm nhớ 30 giây (`chay_buoc.py:640-646, 653`; `commands.py:87-100`).
43. [VIỆC] Tham số thiếu / sai → không chạy, hiện đúng câu của `build_argv` (mục 2.7; `commands.py:196-289`); (mới) `stage` ngoài 0–5 hoặc sai kiểu → 422, không phải lỗi 500 (`commands.py:173`).
44. [VIỆC] Bước 0 thiếu đầu vào chính vẫn chạy được, chỉ kèm cảnh báo (`commands.py:191-195`).
45. [VIỆC] Bước 0 / 4 đang chạy cho một đơn vị → khung tải hồ sơ của đơn vị đó khóa, câu "Bước N đang chạy cho đơn vị … — chờ xong rồi mới tải thêm: …" (`chay_buoc.py:371-373`; `commands.py:67-74`).
46. [VIỆC] Dừng việc luôn qua bước **Xác nhận dừng**; nhãn **⏹ Dừng** dùng chung mọi trang (`chay_buoc.py:395-401`; `docs/bao-tri.md:64`).
47. [VIỆC] Đang có việc chạy: không Đăng xuất Gmail, không Giải phóng khóa của máy này (`kho_ui.py:1008, 1032`).
48. [VIỆC] Lần đọc bản đồ ngầm (ngoài `JobRunner`) đang chạy → nút Đọc / Bỏ / tải .dgn khóa (`ui/views/5_ban_do.py:749-752, 1122`; `scripts/xuat_ban_do_ngam.py:33-34, 81`).
49. [VIỆC] Hàng đợi OCR theo thôn của trang Tiếp nhận: chạy lần lượt từng thôn khi runner rảnh; máy không gọi được model hoặc lỗi dựng lệnh → bỏ cả hàng đợi kèm câu báo (`ui/views/10_tiep_nhan.py:359-385`).
50. [ĐỊA BÀN] Chưa chọn địa bàn → mọi tuyến dữ liệu (trừ Hỏi đáp, Đổi tên theo mã GCN) trả câu của giao diện (`ui/app.py:640-645`; bản chỉ Rà soát có câu riêng), không phải câu của `can_dia_ban` (`scripts/config.py:842-843`).
51. [ĐỊA BÀN] Chế độ kho chưa đăng nhập → mọi tuyến dữ liệu (trừ Hỏi đáp) trả câu "Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên để làm việc — …" (`ui/app.py:630-633`).
52. [ĐỊA BÀN] Chế độ kho, Gmail chưa được chia sẻ địa bàn đang làm → chặn kèm câu "Gmail này chưa được chia sẻ địa bàn …" (`ui/app.py:635-638`).
53. [NẠP LẠI] Sửa file `.py` dưới `ui/` hoặc `scripts/` rồi tải lại trang → chạy bản mới, không khởi động lại; việc đang chạy, hẹn ghi sổ, tiến trình con không mất (`nap_lai.py:93-107`; `tests/test_nap_lai.py`).
54. [NẠP LẠI] Module trong `BO_QUA` (và module vỏ mới) không bị gỡ; tài liệu nêu đủ danh sách file sửa xong phải khởi động lại (`nap_lai.py:26-28`).
55. [NẠP LẠI] File lưu trong lúc một yêu cầu đang chạy vẫn được nạp lại ở lần tải trang sau (`nap_lai.py:78-81`; `tests/test_nap_lai.py:56-62`).
56. [NẠP LẠI] (mới) Dựng lại app lỗi → giữ bản đang chạy, lỗi in ra stderr, lần tải trang kế tự thử dựng lại (B.18b).
57. [NẠP LẠI] (mới) Hai lần tải trang đồng thời không chạy `kiem_tra()` song song.
58. [NẠP LẠI] Bản đóng gói (.pyd) không nạp lại; test API tắt nạp lại.
59. [KHỞI ĐỘNG] `.bat` thiếu thư viện (hoặc thiếu bản web tĩnh) → in câu rõ rồi dừng; chạy cùng Windows thì hộp thoại thay `pause` (`chay_giao_dien.bat:25-35, 64-71`).
60. [KHỞI ĐỘNG] Chế độ khay, bấm `.bat` lần hai khi giao diện đang chạy → không chạy bản thứ hai, chỉ mở trình duyệt; phép kiểm sức khỏe nhận đúng ứng dụng này (`chay_giao_dien.bat:139-141, 172-176`).
61. [KHỞI ĐỘNG] Khay **Thoát** tắt cả giao diện (kèm việc đang chạy) và máy chủ tiếp nhận; giao diện tự thoát thì khay tắt máy chủ tiếp nhận và báo "Giao diện đã tắt. Xem nhật ký: …" (`chay_giao_dien.bat:218-223, 237-243`).
62. [KHỞI ĐỘNG] Tham số `khay` (chạy cùng Windows): không menu, không cửa sổ, không tự mở trình duyệt (`chay_giao_dien.bat:15, 41-45, 131, 252`).
63. [KHỞI ĐỘNG] Khởi động cùng Windows: tự tạo shortcut lần đầu chọn khay; bỏ tích → xóa shortcut và ghi file đánh dấu; tích lại → tạo lại; shortcut trỏ bản khác → ghi lại theo bản đang chạy (`chay_giao_dien.bat:195-216`; `tests/test_dong_goi.py:235-281`).
64. [KHỞI ĐỘNG] File `.bat` vẫn là polyglot UTF-8 không BOM, CRLF, đúng một `#>` (`tests/test_dong_goi.py:200-232`).
65. [KHỞI ĐỘNG] Máy chủ giao diện chạy trong phiên đăng nhập của người dùng: mở Explorer, hộp chọn thư mục, hộp xin quyền mở tường lửa, trình duyệt đăng nhập Google đều hiện được (`ui/core/paths.py:277-304`; `ui/core/tiep_nhan.py:81-111`; `ui/core/kho_ui.py:926`).
66. [TIẾP NHẬN] Nút Mở nhận hồ sơ: mở tường lửa (nếu chưa có luật) → khởi động máy chủ tiếp nhận nếu tắt → mở phiên PIN; từng bước báo riêng (`ui/core/tiep_nhan.py:156-174`).
67. [ĐÓNG GÓI] Dựng gói dừng khi còn `.py` không phải vỏ, khi có module chưa biên dịch, khi bộ test đỏ (`dong_goi.py:382-384, 402-407, 419-421`).
68. [ĐÓNG GÓI] Giải nén bản mới đè lên bản cũ: `.secrets\` và `data\` giữ nguyên; file thừa của bản Streamlit cũ không làm máy chủ mới lỗi (`docs/dong-goi.md:51`).
69. [TEST] Các fixture autouse giữ nguyên tác dụng với test API: chế độ `local`, không token Google thật, không RapidOCR thật, không gọi 9router, hồ sơ LibreOffice riêng (`tests/conftest.py:47-110`).
70. [TEST] Nhớ đệm và luồng nền phía máy chủ được dọn trước và sau mỗi test (`tests/conftest.py:113-134`).
71. [TEST] Số test ở README khớp `pytest --collect-only`; nhãn nút tài liệu nêu khớp nhãn thật trong mã giao diện mới (`tests/test_tai_lieu_khop_ma.py:181-219, 335-346`).

Hiển thị:

72. [VỎ] Mọi lỗi ra `{"loi": "<câu tiếng Việt>"}`, kể cả tuyến không có (404), sai phương thức (405), dữ liệu sai kiểu (422), lỗi chưa lường (500 = `thong_bao.LOI_CHUNG`); phản hồi không có `Traceback`, đường dẫn `.py`, tên lớp lỗi, lệnh dòng lệnh, mã thoát, pid (`ui/core/thong_bao.py:14, 51-104`; `tests/test_thong_bao.py`).
73. [VỎ] Chi tiết lỗi gốc in ra stderr — cửa sổ đen hoặc `khay.log` (`thong_bao.py:27-29`).
74. [VỎ] Lỗi Drive, file đang mở, không thấy file ra đúng câu của `cau_loi` (`thong_bao.py:77-95`).
75. [VIỆC] Trạng thái việc không lộ `argv`, đường dẫn log, mã thoát, nhưng đủ dữ kiện: (luồng, bước), đơn vị, phiên, có qua bộ chạy kho không, `--chi-tao-ra-soat`, script gốc (`commands.py:52-74`; `chay_buoc.py:385, 705, 730-737`).
76. [VIỆC] Đang chạy: `i / N hồ sơ`, thời gian còn lại, pha của bộ chạy kho, thời gian đã chạy "M phút S giây", cập nhật khoảng 1 giây (`chay_buoc.py:379-394`; `ui/core/tien_trinh.py:109-147`; `runner.py:53-56`).
77. [VIỆC] Việc do tab khác bấm vẫn hiện đúng ở trang của luồng đó; trang luồng kia chỉ nhắc một dòng "Đang chạy … — xem/dừng ở trang …" (`chay_buoc.py:370, 403-404`; `tests/test_ui_pages.py:250-266`).
78. [VIỆC] Xong: "<nhãn> — xong sau …" (kèm nơi kết quả khi biết); lỗi: "<nhãn> — dừng vì lỗi sau …. Dòng lỗi dưới đây và khối Log nói nguyên nhân — sửa rồi bấm ▶ Chạy lại." cùng tối đa ba dòng lỗi đã qua `dong_log` (`chay_buoc.py:684-729`).
79. [VIỆC] Khung log: tô màu theo loại dòng, gom dòng Bước 4 theo hồ sơ, gom danh sách `↳` dưới dòng ⚠, lọc "Chỉ cảnh báo & lỗi", giữ vị trí cuộn và khối đang mở khi làm mới, đang ở cuối thì tự theo dòng mới; chữ log được thoát ký tự (`ui/core/logview.py:37-55, 65-87, 110-186, 214-222`).
80. [VIỆC] Tải log: tên `<…>.txt`, UTF-8 có BOM, nội dung đọc lúc bấm, không ngắn hơn phần đang hiện; (mới) chỉ tải được log của việc hiện tại — không nhận đường dẫn từ máy khách (`logview.py:195-211`; `chay_buoc.py:236, 748-751`).
81. [VIỆC] Thanh bên: "Đang chạy: <nhãn> (<thời gian>)" tự cập nhật khoảng 3 giây; rảnh: "Việc gần nhất: <nhãn> — xong" hoặc "dừng / có lỗi" (`ui/app.py:216-221, 243, 612-615`).
82. [VIỆC] Đọc bản đồ xong lúc đang ở trang khác: thông báo nổi một lần và khối nhắc có liên kết sang trang Bản đồ; hết nhắc sau khi đã xem hoặc sau 30 phút (`ui/app.py:226-239`).
83. [VIỆC] Việc vừa xong → danh sách phụ thuộc (phiên, file, số liệu kho) đọc lại, không cần tải lại trang (`runner.py:44-47`; `kho_ui.py:131-151`).
84. [GHI NỀN] Thanh trạng thái trang Rà soát hiện đúng câu của `cau_trang_thai` (đang ghi… / ghi sau 60 giây… / lần ghi nền không chạy được… / kết quả kèm số hồ sơ chờ / lý do không ghi được) (`so_nen.py:148-180`; `tests/test_so_nen.py:91-106`).
85. [NẠP LẠI] Sau khi nạp lại: thông báo nổi đúng chữ "Đã cập nhật giao diện bản mới", không liệt kê file; nhớ đệm phía máy chủ được xóa (`ui/app.py:174-176`).
86. [NẠP LẠI] (mới) Tab đang mở chạy bản JS cũ sau khi máy chủ lên bản mới → được nhắc tải lại trang.
87. [KHỞI ĐỘNG] Giao diện lên thì trình duyệt tự mở một lần (trừ chạy cùng Windows); 90 giây chưa lên → cảnh báo xem nhật ký (`chay_giao_dien.bat:57, 248-259`).
88. [KHỞI ĐỘNG] Menu khay đủ năm mục đúng nhãn: Mở giao diện / Mở nhật ký / Mở nhật ký tiếp nhận / Khởi động cùng Windows / Thoát; máy chủ tiếp nhận tắt → cảnh báo một lần (`chay_giao_dien.bat:187-223, 244-247`).
89. [VỎ] Dòng "GTDD · phiên bản <commit> <ngày>" (theo git hoặc `PHIEN_BAN.txt`) đổi sau `git pull` và tải lại trang (`ui/core/paths.py:322-341`; `ui/app.py:616-617`).
90. [VỎ] (mới) Giao diện không tải phông, thư viện, biểu tượng từ mạng lúc chạy (bản chỉ Rà soát / chỉ Đổi tên dùng ngoại tuyến).
91. [VỎ] Đường dẫn trang như cũ (`luong_ocr`, `ra_soat_ocr`, `so_theo_doi`, `ban_do`, `bao_cao_ngay`, `huong_dan`, `tien_do`, `tiep_nhan`, `doi_ten_gcn`, `nhap_don`, `quan_tri_kho`; trang mặc định ở gốc) — liên kết trong câu báo còn dùng được (`ui/app.py:187-206`; `chay_buoc.py:711-715, 733`).
92. [VỎ] Giờ hiện cho người xem theo `tien_trinh.gio_may` — `dd/mm/yyyy HH:MM`, giờ máy (`ui/core/tien_trinh.py:98-106`).

Số dòng theo nhãn: [VỎ] 12 · [ĐỊA BÀN] 8 · [VIỆC] 29 · [GHI NỀN] 11 · [NẠP LẠI] 8 · [KHỞI ĐỘNG] 9 · [TIẾP NHẬN] 5 · [ĐÓNG GÓI] 6 · [TEST] 4.

## E. Độ tin cậy của bản đặc tả theo từng mục

| Mục | Mức | Lý do |
|---|---|---|
| 1. Nạp lại code | cao (mô tả) / vừa (đề xuất) | Mọi dẫn chứng `nap_lai.py` và `ui/app.py` khớp; phần đề xuất cho FastAPI thiếu thời điểm gọi `chup()`, trường hợp dựng lại lỗi và điều kiện `GTDD_DIA_BAN` (A.5, B.18) |
| 2. Chạy việc | cao | Sáu nơi gọi `runner.start`, bảng API, bảng `build_argv`, bảng biến môi trường đều khớp mã; thiếu dừng theo loại việc, việc ngầm ngoài runner, dữ kiện suy từ `argv` (B.10–B.13) |
| 3. Ghi nền | cao (`so_nen`) / thấp (độ phủ) | Phần `so_nen` đúng từng dòng và hai lỗi tiềm ẩn nêu ra đều có thật; bỏ sót việc ghi nền tọa độ và lỗi chốt theo phiên với `--don-vi` (B.16, lỗi a) |
| 4. `config.toml` | cao | Số dòng, giá trị, mặc định của Streamlit và giới hạn multipart của Starlette đều khớp |
| 5. Khởi động | cao | Đối chiếu từng dòng `.bat` và từng khẳng định của test đều khớp; sai một chỗ về nơi đặt log (A.2), thiếu một cấu hình `launch.json` (A.4) |
| 6. Đóng gói | cao | Tám bước, ba cờ bản, phụ thuộc `uvicorn` / `python-multipart` (đã kiểm metadata gói) đều đúng; sai một chi tiết nhỏ (A.8) |
| 7. Máy chủ FastAPI có sẵn | vừa | Danh sách tuyến và mã lỗi khớp; kết luận về `SystemExit` sai với chính mẫu middleware của máy chủ này (A.1), thiếu 404 / 405 (B.1) và các chốt nghiệp vụ (B.20), sai vòng đời (A.6) |
| 8. Hạ tầng test | cao | Fixture, số đếm, cách vá runner đều khớp; phần "dùng lại cho test API" ngầm dựa vào `dia_ban_tam` mà không nói (A.7) |
| 9. Worktree | vừa | Các dòng `config.py` khớp; nội dung worktree nêu tên và sự cố 04/11/2026 không kiểm lại được bằng mã; phát hiện thêm chính kịch bản máy chủ tiếp nhận rơi vào bẫy `root` (lỗi d) |
| 10. Quy ước | cao | Khớp `CLAUDE.md`, `docs/bao-tri.md`, `README.md` |
| 11. Bảo mật | vừa | 11.1 khớp mã; 11.2 điểm 4 sai một nửa (A.1); thiếu kiểm định danh từ máy khách và các cổng chặn cấp ứng dụng (B.2, B.3) |
| 12. Rủi ro, câu hỏi | vừa | Đủ các ý lớn về địa bàn và nạp lại; thiếu rủi ro sập máy chủ vì `SystemExit`, mất chốt "chọn từ danh sách", ba ngoại lệ GET có tác dụng phụ |
