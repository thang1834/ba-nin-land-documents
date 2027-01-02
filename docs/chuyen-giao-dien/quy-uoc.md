# Quy ước của giao diện mới (nền móng đợt 1)

> 02/01/2027 (#1674): giao diện cục bộ cổng 8501/8502 (`scripts/may_chu_giao_dien.py`, `ui/api/**`, `tests/api/**`, `tests/co_dinh_api.py`), `dong_goi/` + `dong_goi.py` đã gỡ hẳn 24/11/2026 (Streamlit gỡ từ đợt 3, 11/11/2026); trang `huong_dan` + `ui/core/huong_dan.py` đã xoá 29/12/2026. Các mục tả những phần đó — mục 1 (phần máy chủ cục bộ), 2.2–2.4, 3.1, phần `tests/api` của 3.3, 4–5, 7.2, 7.4, 9–12 và các dòng máy chủ trong bảng mục 6 — là ghi chép của đợt chuyển giao diện 11/2026, **không làm theo nữa**. Còn hiện hành trong file này: 2.1 (cài/dựng/ESLint), 3.2–3.2a (trang Vue, thuật ngữ nút), 3.4 (tài liệu), phần thành phần Vue của mục 6, 7.1, 7.3, mục 8. Thêm một trang nay là: trang Vue ở `ui/web/src/pages/` + tuyến máy chủ trung tâm ở `trung_tam/routers/` (kèm cửa Rust nếu tuyến có bản Rust) + test; chạy thử bằng `python -m trung_tam` (cổng 8600) rồi `cd ui/web && npm run dev` ([bao-tri.md](../bao-tri.md) mục 4). Quy ước hiện hành đầy đủ ở `CLAUDE.md`, [giao-dien.md](../giao-dien.md) và [bao-tri.md](../bao-tri.md).

> 22/11/2026: chế độ kho Drive đã gỡ ([kho-drive.md](../kho-drive.md)). Mọi chỗ trong thư mục này nhắc chế độ kho (`KHO_BACKEND=drive`, `dv.kho`, `KhoFacade`, `/api/kho/*`, `kho_ui`, `can_kho`, cổng 401 / 403 của kho, trang Quản trị kho) là ghi chép của đợt chuyển, không còn trong mã.

> 16/11/2026: máy chủ tiếp nhận 8510 (và cầu `ui/api/cau_tiep_nhan.py`, trang Tiếp nhận chế độ trên máy) đã bỏ — tiếp nhận điện thoại qua máy chủ trung tâm ([docs/may-chu-trung-tam.md](../may-chu-trung-tam.md)). Các đoạn dưới về 8510 là ghi chép lúc đó.

Tài liệu cho các phiên trang (đợt 2: C1–C5) và phiên điều phối. Viết theo mã nền móng ở nhánh `claude/giao-dien-nen-mong` (10/11/2026). Chỗ nào khác `ke-hoach.md` (đã xoá 17/12/2026) hay `10-tong-hop.md` (đã xoá 17/12/2026) thì **tài liệu này thắng** (đã chốt khi dựng nền móng, lý do ghi ở mục 11).

Trang mẫu để chép: **Báo cáo ngày** (từ 11/11/2026 là một tab của trang Tiến độ) — máy chủ `ui/api/routers/tien_do_bao_cao_ngay.py`, giao diện `ui/web/src/components/tien_do/BaoCaoNgay.vue`, test `tests/api/test_api_bao_cao_ngay.py`.

---

## 1. Bố cục mã

```text
scripts/may_chu_giao_dien.py   # chạy máy chủ: một tiến trình, một worker, 127.0.0.1, không --reload; --cong (mặc định 8502), --data-root, --dev
ui/api/                         # máy chủ FastAPI (gói `api`, ui/ nằm trên sys.path như `core`)
  ung_dung.py                   #   tao_ung_dung(root, root_mau, *, web_dist, cong, nguon_them, runner) — root PHẢI bằng config.DATA_ROOT
  ranh_gioi.py                  #   RanhGioi (ASGI thuần): Host, X-GTDD / Sec-Fetch-Site / Origin cho yêu cầu ghi, giới hạn thân, header an toàn
  loi.py                        #   LoiApi, mã lỗi, phan_hoi(exc), BatLoi (ASGI thuần, bắt cả SystemExit)
  khoi_dong.py                  #   StartupChecks: biến môi trường cấm, một tiến trình, Streamlit trên cùng data/, khóa một bản, đã dựng web
  trang.py                      #   danh sách trang (máy chủ dựng), bản một trang, module router nào được import
  ngu_canh.py                   #   NguCanh: ba cổng, so header ngữ cảnh, đổi địa bàn / thôn; phụ thuộc nc_doc() / nc_ghi()
  khoa.py                       #   KhoaDocGhi (quanh ngữ cảnh), KhoaTheoTen (thao tác không lũy đẳng)
  dinh_danh.py                  #   kiểm định danh trước khi ghép đường dẫn
  viec.py                       #   JobService bọc đúng một JobRunner; log có số thứ tự; móc dừng theo loại
  kho.py                        #   KhoFacade (chế độ kho): trạng thái không chạm Drive, cổng đăng nhập / chia sẻ, lỗi theo từng yêu cầu
  cau_hinh.py                   #   ConfigStore: đổi địa bàn / thôn với root đúng, đọc JSON chặt (hỏng → lỗi), ghi nguyên tử
  dich_vu.py                    #   DichVu ở app.state.dv: root, viec, kho, ngu_canh, cau_hinh, khoa, khoa_nc, nho (nhớ đệm nhỏ), ma_ban()
  routers/                      #   TỰ PHÁT HIỆN: mỗi module có `router`; trang đặt tên module = mã trang (bao_cao_ngay.py, ra_soat_ocr.py, ra_soat_ocr_anh.py…)
ui/web/                         # SPA Vue 3 + Vite 8 + Nuxt UI v4 (bản ghim ở package.json; plugin @nuxt/ui/vite, không framework Nuxt)
  src/pages/<url cũ>.vue        #   định tuyến theo file (vue-router/vite): tien_do.vue → /tien_do; trang mặc định '/' = index.vue (phiên C2)
  src/pages/[...duong_dan].vue  #   trang chưa chuyển: câu "chưa chuyển sang giao diện mới" (đường dẫn cụ thể luôn thắng)
  src/api/                      #   client.ts (ApiClient), trang-thai.ts, viec.ts (bộ hỏi trạng thái việc), hanh-dong.ts, thong-bao.ts
  src/components/chung/         #   thành phần dùng chung (mục 6) — nhóm nào dựng thêm thì đặt ở đây
  src/bieu-tuong.ts             #   MỌI biểu tượng (đóng gói sẵn, chạy không mạng)
  tests/*.test.ts               #   Vitest (happy-dom)
tests/api/test_api_<trang>.py   # test API (TestClient, cây dữ liệu tạm); fixture ở tests/co_dinh_api.py
tests/quet_nhan_vue.py          # quét nhãn trong ui/web/src cho tests/test_tai_lieu_khop_ma.py
```

Không có `tests/api/conftest.py` (mục 7.4). Không đặt file `.py` nào dưới `ui/web/`.

---

## 2. Chạy

### 2.1 Cài và dựng giao diện (mỗi worktree tự làm, không dùng chung `node_modules`)

```bash
cd ui/web && npm ci && npm run build
```

Node 24.x, npm 11.x (`devEngines` chặn bản khác). `npm run check` = build + kiểm cỡ gói + `vue-tsc` + ESLint (`npm run lint`) + `vitest run`. Không chạy `npm audit fix --force`.

**ESLint** (29/11/2026, người dùng chốt có — câu hỏi 5 của `nang-nuxt-ui-4-13.md` (đã xoá 17/12/2026)): `cd ui/web && npm run lint` (cấu hình `ui/web/eslint.config.js`). Chỉ bắt lỗi thật (bộ khuyên dùng của ESLint, typescript-eslint, `eslint-plugin-vue` mức *essential*) và lớp Tailwind lệch chủ đề của cấu hình `@nuxt/ui/eslint` (màu bảng viết thẳng như `text-gray-500` → `text-muted`, lớp đá nhau như `flex grid`); không có quy tắc kiểu dáng / định dạng — đừng thêm, đừng định dạng lại hàng loạt. Cảnh báo (mức `warn`) cũng làm `npm run lint` đỏ (script `lint` đặt số cảnh báo tối đa là 0). Quy tắc tắt có chủ đích và chỗ tắt theo dòng phải kèm lý do ngay cạnh.

### 2.2 Máy chủ thử ở cổng 8502 — luôn trên BẢN SAO dữ liệu, không trên `data/` thật

Bản sao tạm: chép thư mục `data\` của máy thật (chỉ địa bàn cần thử) sang `.thu\goc\data\` trong thư mục dự án (`.thu/` nằm trong `.gitignore` nên không lên git; không để thư mục thử ở `C:\`), rồi chạy từ thư mục dự án:

```bash
python -X utf8 scripts/may_chu_giao_dien.py --cong 8502 --data-root .thu\goc
```

`--data-root` là thư mục **chứa** `data/` (như biến `GTDD_DATA_ROOT`). Trong ứng dụng desktop: cấu hình preview `giao-dien-moi-thu` của `.claude/launch.json` chạy đúng lệnh này. Máy chủ từ chối chạy khi: `GTDD_DIA_BAN` / `GTDD_TDP` đặt trong môi trường; đã có máy chủ giao diện khác trên cùng `data/` (khóa `data/_he_thong/may_chu_giao_dien.lock`); Streamlit đang chạy ở 8501–8503 **và** `--data-root` là một bản mã của dự án (có `ui/` + `scripts/config.py`, tức `data/` thật); chưa dựng `ui/web/dist`. Ảnh chụp, tài liệu, test không được có dữ liệu cá nhân thật — chụp ảnh trên dữ liệu giả (dựng bằng hàm giả của `tests/test_bao_cao_ngay.py`, `tests/conftest.py`).

### 2.3 Sửa giao diện có nạp nóng

Hai cửa sổ: máy chủ với `--dev` (nhận thêm Origin `http://127.0.0.1:5173`), và `cd ui/web && npm run dev` (Vite 5173, proxy `/api` sang `GTDD_API`, mặc định `http://127.0.0.1:8502`). Mở `http://127.0.0.1:5173/`. Bản phát hành không bao giờ có `--dev`.

### 2.4 Sửa `.py` của máy chủ

Từ đợt 3 (Q3): sửa `ui/api/**`, `ui/core/**`, `scripts/**` rồi **tải lại trang (F5)** là chạy bản mới — vỏ `ui/api/vo_nap_lai.py` (trong `core/nap_lai.BO_QUA`) gọi `nap_lai.kiem_tra()` ở mỗi yêu cầu tải trang (GET không phải `/api/*`, xin `text/html`), file đổi thì dựng lại app; dịch vụ của app mới dùng chung trạng thái của app cũ (`api/dich_vu.giu`: JobService, LocalTaskService, khóa, kho, cầu tiếp nhận, ConfigStore) nên việc đang chạy, việc nền, ghi sổ nền (`core.so_nen`) và quy chủ ghi nền (`quy_chu`, cũng trong `BO_QUA`) không mất; nhớ đệm `dv.nho` làm mới. Tab vừa F5 hiện "Đã cập nhật giao diện bản mới" (`/api/he-thong/khoi-dong` trả `nap_lai`). Mã sửa dở (lỗi cú pháp): giữ app cũ, in lỗi ra cửa sổ lệnh, thử lại ở lần F5 sau. Sửa file trong `BO_QUA` (`core/nap_lai.py`, `core/runner.py`, `core/so_nen.py`, `quy_chu.py`, `kho/loi.py`, `api/vo_nap_lai.py`) thì khởi động lại máy chủ. Bản đóng gói không nạp lại. Thêm dịch vụ có trạng thái vào `DichVu` thì bọc bằng `giu(ben, '<tên>', …)` — trừ dịch vụ giữ đối tượng của module nạp lại được (`TiepNhanBridge` nhớ `KhoTam` của `may_chu.kho_tam`: dựng mới mỗi lần, nếu không đối tượng cũ ném lớp lỗi mà router mới không bắt → 500). Đổi thuộc tính khởi tạo của dịch vụ được giữ (`JobService`, `LocalTaskService`, `KhoFacade`, `ConfigStore`, `KhoaDocGhi`, `KhoaTheoTen`) thì khởi động lại máy chủ: `__dict__` cũ được giữ nguyên. Không giữ qua nạp lại: trạng thái cấp module (nhớ đệm `core.kho_ui`, tiến trình đăng nhập Gmail đang chờ, engine RapidOCR). Dựng lỗi → `sys.modules` trả về bản cũ, `/api/he-thong/khoi-dong` trả `nap_lai_loi` (SPA hiện dải vàng); sửa file trong `BO_QUA` → `can_khoi_dong_lai` (SPA nhắc khởi động lại), không tính là bản mới. Sửa `.vue` / `.ts` thì `npm run build` rồi F5 (hoặc dùng 2.3).

---

## 3. Cách thêm một trang

### 3.1 Máy chủ — `ui/api/routers/<mã trang>.py`

Mã trang = url cũ trong `api/trang.py` (`luong_excel`, `luong_ocr`, `ra_soat_ocr`, `so_theo_doi`, `ban_do`, `bao_cao_ngay`, `huong_dan`, `tien_do`, `tiep_nhan`, `doi_ten_gcn`, `nhap_don`, `quan_tri_kho`; từ 11/11/2026 thêm `quan_tri_dia_ban` — trang Địa bàn làm việc, chỉ có file `.vue`, dùng tuyến của module dùng chung nên không có router mang tên này). Trang lớn chia nhiều module: `<mã trang>_<phần>.py`. Module tên khác mã trang là module dùng chung, luôn được gắn — đặt tên tránh trùng mã trang. **Không sửa danh sách nào ở `ung_dung.py`.**

```python
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from api.dich_vu import DichVu, dich_vu
from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi
from api import dinh_danh

router = APIRouter(prefix='/api/so-theo-doi', tags=['so-theo-doi'])     # nhóm kebab không dấu
GIOI_HAN_THAN = {'/api/so-theo-doi/tai-len': 1024 ** 3}                    # chỉ khi cần nới (mặc định 2 MB)


def khoi_tao(dv):            # tùy chọn: gọi một lần khi dựng app (đăng ký móc dừng việc…)
    dv.viec.dang_ky_dung('doc_ban_do', _dung_doc_ban_do)


class Luu(BaseModel):
    phien: str
    phien_ban: str
    sua: dict[str, str]


@router.get('/bang')
def bang(phien: str, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    phien = dinh_danh.ma_phien(phien, danh_sach=ds_phien(nc))      # định danh từ trình duyệt: luôn đối chiếu danh sách máy chủ tự liệt kê
    return {'dia_ban': nc.dia_ban, 'phien_ban': ..., 'dong': ...}


@router.post('/luu')
def luu(than: Luu, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    dv.viec.can_ranh()                                               # đang chạy việc → 423 dang_chay_viec
    with dv.khoa.giu(f'so:{dv.root}:{nc.dia_ban}'):                  # bấm lặp / hai tab → 423 dang_khoa
        ...                                                          # so phien_ban trong khóa → 409 du_lieu_doi
    return {...}


@router.post('/chay', status_code=202)
def chay(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    return dv.viec.chay('so_theo_doi', 'Bước 2 — Sổ theo dõi', '2_gcn_tracker.py', [...], du_lieu={'phien': ...}, dia_ban=nc.dia_ban)
```

Quy tắc:

1. **Handler `def` thường**, không `async def` gọi lõi (lõi chặn, chạy trong nhóm luồng).
2. **Ngữ cảnh:** tuyến đọc `Depends(nc_doc())`, tuyến ghi / chạy việc / xóa / tải lên `Depends(nc_ghi())`. Trang miễn cổng: `nc_doc(can_dia_ban=False)` (Đổi tên). `nc.dd` là bộ đường dẫn của địa bàn chụp lúc so (dict như `config.require_locality()`) — dùng nó, không đọc lại `config.*` giữa chừng. Phụ thuộc giữ khóa ĐỌC tới hết yêu cầu nên đổi địa bàn không chen giữa lúc "so" và "làm".
3. **Cổng riêng của trang** (chỉ chế độ máy, chỉ quản trị…): phụ thuộc ở cấp router `APIRouter(..., dependencies=[Depends(_cong)])` — chạy TRƯỚC cổng của vỏ, nên trang chỉ chế độ máy không chạm Drive. Mẫu: `_chi_che_do_may` ở trang mẫu (409 `chi_che_do_may`).
4. **Bận:** `dv.viec.can_ranh()` cho mọi lệnh ghi cấu hình / dữ liệu mà việc đang chạy có thể đụng; khóa theo tên `dv.khoa.giu(tên)` cho thao tác không lũy đẳng (Lưu, Chuyển, Đổi tên, Xóa); `cho=giây` nếu muốn xếp hàng ngắn thay vì từ chối ngay.
5. **Định danh:** `dinh_danh.dia_ban`, `ma_phien`, `thon`, `ten_an_toan`, `trong_danh_sach` — sai → 422 kèm `truong`. Định danh dòng / file để trong thân POST, không để đường dẫn thô trên URL.
6. **Lỗi:** chủ động thì `raise LoiApi(status, ma, câu, **chi_tiết)`; câu là câu cho người dùng (tiếng Việt, không lệnh, không đường dẫn .py). Lỗi của lõi lọt ra được `api/loi.py` đổi theo loại (`ValueError` → 422, `PermissionError` → 423 `file_dang_mo`, `BadZipFile` → 422 `file_hong`, `StoreError` → 502 / 401, `SystemExit` → 422 `loi_nghiep_vu`, còn lại 500 + câu chung) — nhưng tuyến nên tự bắt và nói câu có ngữ cảnh (mẫu: "Không đọc được file báo cáo (…) — …").
7. **Số liệu hiển thị tính ở máy chủ** (phần trăm làm tròn như Python `round`, dấu chấm ngăn nghìn, giờ `dd/mm/yyyy HH:MM` qua `tien_trinh.format_local_time`).
8. **Nhớ đệm:** `dv.nho` (dict); khóa luôn gồm gốc dữ liệu + địa bàn + dấu thay đổi (mtime_ns + cỡ, hoặc `dv.viec.runner.finished_count()`). Không nhớ ở biến module (nhân đôi giữa app trong test, rò số giữa hai cây). Handler `def` chạy song song ở nhiều luồng: code mới đi qua `ui/api/nho_dem.py` (`lay`, `dat`, `bo`, `lay_hoac_tao` — có khóa của app). Code cũ chưa chuyển (Báo cáo ngày, Bản đồ) thì ít nhất duyệt bằng `list(dv.nho)` (không `for k in dv.nho` — luồng khác thêm khóa thì `RuntimeError`), đọc bằng `.get`, và trả biến cục bộ chứ không trả `dv.nho[khoa]` (luồng khác vừa bỏ khóa thì `KeyError`).
9. **Việc nền:** `dv.viec.chay(loai, nhan, script, args, du_lieu=…, dia_ban=nc.dia_ban, ket_qua_duong_dan=…)` → 202; tiến trình con tự nhận `GTDD_DIA_BAN` + `GTDD_DATA_ROOT`. `ket_qua_duong_dan` là đường dẫn THẬT trên máy (`commands.ket_qua_duong_dan`); `paths.rel` chỉ để hiển thị — không ghép kết quả của nó với `paths.ROOT` để mở file (gốc dữ liệu có thể nằm ngoài thư mục dự án). Theo dõi, log, tải log, dừng là của `/api/viec/*` — trang không viết lại. Việc cần dừng đặc biệt: `dv.viec.dang_ky_dung(loai, ham)` trong `khoi_tao(dv)`.
10. **Tải file:** `Response(bytes, media_type=…, headers={'Content-Disposition': …})` (tên có dấu: `filename*=utf-8''…`), nội dung đọc lúc bấm; không nhận đường dẫn từ máy khách.
11. **GET không có tác dụng phụ** (không tạo file, không ghi mốc, không mở Explorer) — việc đó là POST do SPA gọi (mẫu: `POST /api/bao-cao-ngay/tao-file`, trả 409 `da_co` nếu tab khác vừa làm).
12. Không import phần quản trị ở cấp module của mã phát hành (`tests/test_dong_goi.py` canh).

### 3.2 Giao diện — `ui/web/src/pages/<mã trang>.vue`

- Tên file = url cũ (`so_theo_doi.vue`); trang mặc định `/` = `index.vue`. Trang nhiều phần: `src/components/<mã trang>/…`.
- Gọi máy chủ **chỉ qua** `api` của `src/api/client.ts` (`api.get/post/put/del/taiFile`): tự gắn header ngữ cảnh, xử lý 409 `ngu_canh_doi` (dải vàng, cập nhật ngữ cảnh, KHÔNG gửi lại), chống bấm đúp, nhắc tải lại khi mã bản đổi.
- Bản web: lời gọi máy chủ trung tâm đi qua `trungTam` của `src/api/trung-tam.ts` (`get/post/put/patch/del/…`). Lớp này **đã tự thử lại lệnh đọc** khi lỗi tạm thời (mất mạng, 502 / 503 / 504, tôn trọng `Retry-After` — [giao-dien.md](../giao-dien.md) mục 1) → trang **không tự viết vòng thử lại riêng** cho `GET`. Vòng hỏi theo nhịp cố định (lượt sau là lần thử lại) hay nơi đã có vòng riêng thì tắt: `trungTam.get(đường, tham, { thuLai: false })`; cần hủy lời gọi thì truyền `huy` (AbortSignal). Lệnh ghi không được tự thử lại ở lớp chung — nơi cần gửi lại phải có khóa chống trùng của riêng lời gọi đó (vd `op` của ảnh trang). Lỗi không nơi nào bắt đã có một chỗ báo (`src/api/loi-chua-bat.ts`): `catch` nuốt lỗi phải ghi một dòng lý do; lỗi người dùng cần biết thì `baoLoi(e)` hoặc `.catch(baoLoiChuaBat)`.
- Nút làm việc dùng `useHanhDong(fn)` (`src/api/hanh-dong.ts`): khóa nút trong lúc chờ (`:loading="x.dang.value"`), lỗi tự hiện thông báo nổi (trừ 409 ngữ cảnh — đã có dải vàng).
- Cổng: lần tải đầu của trang bắt `LoiApi`; `laCong(e)` → `<BlockedPageNotice :loi="e" />` thay thân trang.
- Nạp lại khi ngữ cảnh đổi: `watch(() => trangThai.lanDoiNguCanh, napLai, { immediate: true })`. Việc vừa xong: `useViec(() => napLai())`. Ô đang gõ / đệm chưa lưu KHÔNG được mất vì nạp lại do nguồn khác (05 mục 5 điểm 21) — trang có form tự giữ bản nháp.
- Việc của trang: nút ▶ của trang (khóa khi `viec.tt?.dang_chay`, câu lý do đúng chữ) + `<JobPanel nhan="<nhãn việc>" canh-bao-dung="…" />` (đang chạy: câu + log + ⏹ Dừng → Xác nhận dừng; xong: hộp kết quả + khối gập log). Câu riêng: prop `cau-dang-chay`, `cau-ket-qua`.
- **Thành phần: chỉ dùng component Nuxt UI v4** (28/11/2026, người dùng: "chúng ta dùng các component chuẩn nuxt 4 nhé không dùng nuxt 3 đâu"). Dự án dùng Nuxt UI v4 qua plugin Vite, không dùng framework Nuxt — "chuẩn Nuxt 4" = component / composable / API của Nuxt UI v4 bản đang ghim ở `ui/web/package.json` (4.13.1 từ khi PR N0 gộp — `nang-nuxt-ui-4-13.md` (đã xoá 17/12/2026)). Nút `UButton` (gợi ý `UTooltip`, phím `UKbd`), ô nhập `UInput` / `UInputNumber` / `UTextarea`, ô chọn `USelect` / `USelectMenu` / `UInputMenu`, nhãn ô `UFormField`, tích / gạt `UCheckbox` / `USwitch`, nhóm nút chọn một / nhiều `UToggleGroup` (từ 4.13) hoặc `URadioGroup` / `UCheckboxGroup`, gập mở `UCollapsible` / `UAccordion`, vạch `USeparator`, hộp `UModal` / `USlideover` / `UPopover` (hỏi lại = `useHoiRoiTrang` / `ConfirmPopover`), báo = thông báo nổi (`thongBao` / `baoLoi`) hoặc `HopThongBao` (`UAlert`), chờ `USkeleton` (`KhungCho`), trống `UEmpty`, chia trang `UPagination` (`Paginator`), tab `UTabs`, bảng = `BangDuLieu` (`UTable`). Không viết `<button>`, `<input>` (trừ `type="file"` ẩn mở bằng nút), `<select>`, `<textarea>`, `<details>`, `<hr>`, lớp phủ `role="dialog"` tự dựng, gợi ý bằng thuộc tính `title` ngoài ô lưới; không dùng tên / prop của Nuxt UI v2 / v3 (`UButtonGroup`, `UDivider`, `UFormGroup`, `options`, `value-attribute`, `prevent-close`, `timeout`, `color="gray"`…). Chỗ buộc phải tự dựng (lưới gõ như Excel, ô chọn gõ được `OChon`, phần tử nội dung như `iframe` / `canvas`) ghi vào danh sách ngoại lệ ở [giao-dien.md](../giao-dien.md) mục 1 kèm lý do trong cùng PR. Vitest `ui/web/tests/thanh-phan-chuan.test.ts` (29/11/2026, T1) quét phần template của `src/**/*.vue` và đỏ khi có thẻ thuần ở trên (trừ `<input type="file" class="hidden">`) ngoài danh sách `GIU_RIENG` của test — chỗ giữ riêng khai ở cả hai nơi.
- Hộp thông báo: `<HopThongBao muc="info|warning|error|success" cau="…" />` (markdown nhẹ an toàn). Dữ liệu người dùng (tên thôn, sheet, tên người gửi…) chỉ hiện dạng văn bản (`{{ }}`), không `v-html`, không ghép vào chuỗi markdown chưa thoát.
- Bảng: mọi bảng đi qua bảng dùng chung `components/chung/bang/BangDuLieu.vue` (13/11/2026 — cột STT, sắp xếp, tìm, lọc cột, ẩn / hiện cột, phân trang, tải CSV; [giao-dien.md](../giao-dien.md) mục 1), không viết `UTable` / `<table>` thẳng trong trang (test `mã nguồn giao diện: bảng` của `ui/web/tests/bang-du-lieu.test.ts` chặn; chỗ giữ riêng khai ở `GIU_RIENG` trong test kèm lý do). Bảng chỉ đọc: `<BangChiDoc :cot :dong ten-csv="…" :cao="400" />` (vỏ của BangDuLieu, Q12).
- Biểu tượng: thêm vào `src/bieu-tuong.ts` (khóa = tên Material như `ui/app.py ICON`, giá trị `material-symbols-light:<tên>`; kiểm tên có trong `node_modules/@iconify-json/material-symbols-light/icons.json`), dùng `bieuTuong('ten')`. Không ghép tên biểu tượng lúc chạy, không dùng bộ biểu tượng chưa cài (build lỗi là đúng).
- Nhãn: giữ nguyên văn nhãn của trang Streamlit (`▶ …`, `⏹ Dừng`, `Xác nhận dừng`, `⬇ Tải …`, `↻ Đọc lại`…) — nhãn nằm trong template / prop chữ / chuỗi ngắn để bộ quét nhãn thấy (mục 7.3).
- Kiểu: token ở `src/assets/main.css` (`--gtdd-*`); nút viên thuốc là mặc định của `UButton`; nút chính `color="primary"`, nút phụ `color="neutral" variant="outline"`; không màu nhấn khác.
- Khả năng truy cập (28/11/2026, test `ui/web/tests/kha-nang-truy-cap.test.ts`): chữ phụ dùng biến chung `gtdd-chu-phu` của `main.css` (hoặc lớp `text-muted` của Nuxt UI — cùng màu), không viết cứng mã xám cho chữ — màu chữ trên nền sáng phải đạt 4,5 : 1; chữ tối thiểu 12 px (trừ nhãn vẽ trên bản đồ); ô nhập dựng bằng HTML thuần phải có `aria-label` hoặc nằm trong `<label>`; ô nhập của trang điện thoại `components/chup/` cỡ chữ ≥ 16 px (đã đặt chung ở `TrangChup.vue`) và phần ghim / phủ kín màn hình phải đệm `env(safe-area-inset-*)` (`viewport-fit=cover` chỉ trang điện thoại tự bật lúc mở — `chup.ts` `batPhuVungAnToan`; không khai trong `index.html`).

### 3.2a Thuật ngữ nút (29/11/2026, UX-2 — người dùng chốt nút hủy là "Hủy")

Một việc một nhãn; Vitest `ui/web/tests/nhan-nut.test.ts` quét `src/` và chặn nhãn cũ.

| Việc của nút | Nhãn | Ghi chú |
|---|---|---|
| Bỏ thay đổi đang làm, rời hộp / form (Esc cũng vậy) | **Hủy** | Không dùng "Thôi", "Bỏ", "Đóng" cho việc này; hộp mà nút chính đã mang chữ "Hủy" (hủy một việc) thì nút lùi là **Không hủy** |
| Rời hộp chỉ xem, hoặc thao tác trong hộp đã lưu ngay | **Đóng** | Chỉ ở danh sách `GIU_DONG` của test, kèm lý do |
| Bỏ một dòng / quyền / thôn khỏi danh sách (xóa phần tử) | **Bỏ** | Không phải nút hủy |
| Đọc lại dữ liệu trang đang hiện | **Đọc lại** (`bao-tri.md` mục 4) | Nhãn nút chỉ có biểu tượng cũng là "Đọc lại" |
| Tải lại cả trang để dùng bản web mới | **Tải lại trang** | AppShell |
| Làm lại sau một lỗi | **Thử lại** | |
| Nhật ký chạy việc | **Nhật ký** | Không viết "Log" trên giao diện (tên hàm / tệp mã giữ nguyên) |

### 3.3 Test bắt buộc của một PR trang

- `tests/api/test_api_<mã trang>.py` (tiền tố `test_api_` để không trùng tên test cũ — pytest import theo tên file).
- **Mọi endpoint ghi** có test: 409 ngữ cảnh lệch (`may_khac` sau khi `may` đổi địa bàn), 423 khi đang chạy việc / đang khóa, 422 dữ liệu / định danh sai (kể cả `..`, đường dẫn tuyệt đối, giá trị ngoài danh sách), và kiểm KHÔNG có gì được ghi khi bị từ chối.
- Chế độ kho của trang: giả bằng `monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)` + giả `ds_dia_ban` / Drive giả (`kg` của `tests/test_giao_dien_kho.py`).
- Danh sách kiểm mục D của trang trong đặc tả: đánh dấu đủ trong mô tả PR, dòng nào có test thì ghi tên test.
- Thành phần Vue mới có logic: `ui/web/tests/<tên>.test.ts`.

### 3.4 Tài liệu (CLAUDE.md)

`docs/giao-dien.md` và `docs/HUONG_DAN_SU_DUNG.md` theo trang (trang Hướng dẫn/Hỏi đáp trong giao diện + `ui/core/huong_dan.py` đã xoá 29/12/2026 — hướng dẫn vận hành chỉ còn ở `HUONG_DAN_SU_DUNG.md`); `docs/kien-truc.md` mục 5 phải nêu tên mọi file `.py` mới dưới `ui/` (test canh); README số test.

---

## 4. Quy ước API (chốt)

1. **Đường dẫn** `/api/<nhóm-kebab-không-dấu>/<tài-nguyên>`; JSON và query snake_case không dấu. SPA giữ url cũ. `/api/*` không có thì 404 JSON (không rơi vào `index.html`), đường dẫn có mà sai phương thức thì 405.
2. **Nhóm dùng chung của nền móng:** `/api/he-thong/khoi-dong`, `/api/he-thong/suc-khoe`, `/api/ngu-canh`, `POST /api/ngu-canh/tu-chon`, `/api/dia-ban/danh-sach`, `PUT /api/dia-ban/dang-chon`, `/api/thon/danh-sach`, `PUT /api/thon/dang-chon`, `/api/viec/trang-thai?dong=N`, `/api/viec/log?sau=K`, `/api/viec/log/tai`, `POST /api/viec/dung`, `/api/kho/trang-thai`. Phiên C1 thêm `/api/dia-ban/*`, `/api/thon/*`, `/api/kho/*` còn lại theo 01 mục 12. Trang chỉ thêm POST khởi chạy riêng (`/api/<trang>/chay` hoặc tên nghiệp vụ như `/cap-nhat`).
3. **Thân lỗi** luôn `{"loi": "<câu>", "ma": "<mã>", ...chi_tiết}` — không có `detail`.
4. **Mã trạng thái** (phân biệt bằng `ma`):

| Tình huống | HTTP | `ma` |
|---|---|---|
| Tham số / giá trị / định danh sai, thiếu header ngữ cảnh ở lệnh ghi | 422 | `du_lieu_sai` (+ `truong`) |
| Lõi báo lỗi nghiệp vụ bằng `SystemExit('✗ …')` | 422 | `loi_nghiep_vu` |
| File Excel hỏng / không phải xlsx | 422 | `file_hong` |
| Chưa đăng nhập kho / đang chờ đăng nhập | 401 | `chua_dang_nhap_kho` |
| Host / Origin / thiếu `X-GTDD` | 403 | `ranh_gioi` |
| Gmail chưa được chia sẻ địa bàn; không phải quản trị | 403 | `dia_ban_chua_chia_se` / `khong_du_quyen` |
| Không có | 404 | `khong_co` (hoặc mã riêng của trang, ví dụ `chua_co_file`) |
| Sai phương thức | 405 | `sai_phuong_thuc` |
| Chưa chọn địa bàn | 409 | `chua_co_dia_ban` |
| Ngữ cảnh lệch | 409 | `ngu_canh_doi` (+ `loai`: `dia_ban` / `tdp`, `ngu_canh`: ngữ cảnh mới) |
| Dữ liệu đã đổi (phiên bản cũ, xung đột ô) | 409 | `du_lieu_doi` (+ xung đột) |
| Trang chỉ chạy ở chế độ máy / chỉ chế độ kho | 409 | `chi_che_do_may` / `chi_che_do_kho` |
| Đã có (tab khác vừa tạo) | 409 | `da_co` — SPA coi như xong |
| Thân quá lớn | 413 | `qua_lon` |
| Đang chạy việc / đang khóa / file đang mở | **423** | `dang_chay_viec` / `dang_khoa` / `file_dang_mo` |
| Lỗi Drive | 502 | `loi_kho` |
| Không khởi chạy được việc (máy không tạo được tiến trình) | 503 | `khong_khoi_chay` |
| Kho ≥ 95 % | 507 | `kho_gan_day` |
| Lỗi chưa lường | 500 | `loi_chuong_trinh` (câu chung `thong_bao.GENERIC_ERROR_MESSAGE` + "— mã lỗi ABC123", thân thêm `ma_loi`; khối traceback cùng mã ghi `data/_he_thong/log_giao_dien/loi_giao_dien.log` và ra cửa sổ đen / `khay.log`) |
| Đã nhận việc chạy nền | 202 | — (thân = trạng thái việc) |

Phía trình duyệt có thêm hai mã không do máy chủ trả: `dang_gui` (bấm đúp, lần hai bị bỏ), `mat_ket_noi`.

5. **Header:** mọi yêu cầu của SPA mang `X-GTDD: 1`, `X-GTDD-Dia-Ban` (mã ASCII, rỗng khi chưa có), `X-GTDD-TDP` (`encodeURIComponent`, rỗng = cả xã). Máy chủ so cả ở GET nếu có header (không trả dữ liệu địa bàn B dưới tiêu đề A); bắt buộc ở lệnh ghi. Không dùng `?dia_ban=` cho lệnh ghi. Phản hồi `/api/*` mang `X-GTDD-Ma-Ban`.
6. **Phiên bản:** dữ liệu = trường `phien_ban` (chuỗi mờ, so bằng tuyệt đối; máy: `mtime_ns:cỡ`, kho: phiên bản Drive). Bản giao diện = `ma_ban` (băm `index.html` của bản dựng).
7. **Thăm dò HTTP**, không WebSocket: `/api/viec/trang-thai` 1 s khi chạy, 3 s khi rảnh, 6 s khi tab ẩn — một bộ hỏi cho cả SPA (`src/api/viec.ts`), so `dau_vet`. Log tăng dần theo số thứ tự dòng (`/api/viec/log?sau=K`, `mat=true` khi phần giữa đã trôi khỏi bộ đệm 5000 dòng).
8. **Trạng thái việc** không có `argv`, đường dẫn log, mã thoát, pid; có `nhan`, `loai`, `du_lieu` (địa bàn, phiên, đơn vị, bộ… do tuyến khai lúc chạy), `ket_qua` (`xong` / `loi` / `dung`), `dong_loi` (≤ 3 dòng ✗ đã qua `thong_bao.message_from_log_line`), `tien_do` (i/N, ETA, pha kho), `so_viec_xong`. "Xong" chỉ khi luồng đọc log của runner đã kết thúc.

---

## 5. Danh sách kiểm "chốt máy chủ" khi soát PR

Phiên điều phối soát từng mục; PR trang tự đánh dấu trong mô tả.

**Ngữ cảnh và định danh**
- [ ] Mọi tuyến ghi / chạy / xóa / tải lên / dừng dùng `nc_ghi()`; tuyến đọc dùng `nc_doc()` (hoặc ghi rõ vì sao miễn cổng).
- [ ] Không đọc `config.LOCALITY` / `config.*_PATH` ngoài phụ thuộc ngữ cảnh — dùng `nc.dia_ban`, `nc.dd`.
- [ ] Mọi định danh từ trình duyệt qua `dinh_danh.*` và đối chiếu danh sách máy chủ tự liệt kê, TRƯỚC khi ghép đường dẫn; không `..`, `/`, `\`, ổ đĩa, tên bắt đầu bằng dấu chấm.
- [ ] Test: tab cũ (ngữ cảnh lệch) → 409 và không ghi gì; định danh sai → 422 và không tạo thư mục / file.

**Bận, khóa, ghi**
- [ ] Lệnh ghi mà việc đang chạy có thể đụng → `dv.viec.can_ranh()` (423); thao tác không lũy đẳng → `dv.khoa.giu(...)` (423) — test cả hai.
- [ ] Ghi file: khóa + file tạm tên riêng (pid + luồng) + `os.replace`; JSON hỏng thì báo lỗi, không đọc thành rỗng rồi ghi đè (`ConfigStore.doc_json`).
- [ ] Chỉ ghi ô thực sự đổi, so giá trị gốc / `phien_ban` ngay trong khóa ghi → 409 `du_lieu_doi`.
- [ ] Không đè: trùng tên → từ chối hoặc dời `_cu_<giờ>/`; xóa hẳn có xác nhận và chỉ ở chế độ máy.
- [ ] GET không có tác dụng phụ.

**Việc**
- [ ] Chạy qua `dv.viec.chay(...)`, không gọi `runner.start` trực tiếp; máy chủ tự dựng lệnh (`commands.build_argv`) và kiểm lại điều kiện lúc bấm (không tin cờ của trình duyệt).
- [ ] Dừng đặc biệt đăng ký `dang_ky_dung`; không thêm endpoint dừng riêng.
- [ ] Test có lệnh chạy đúng (giả `dv.viec.runner.start` và so tham số + `extra_env` có `GTDD_DATA_ROOT` cây tạm).

**An ninh, lỗi, hiển thị**
- [ ] Không `BaseHTTPMiddleware` / `@app.middleware('http')`; không `CORSMiddleware`; không mở `/docs`.
- [ ] Phản hồi không chứa traceback, đường dẫn `.py`, tên lớp lỗi, lệnh, argv, pid, mã thoát, khóa / token.
- [ ] Dữ liệu người dùng không qua `v-html`; markdown chỉ qua `MarkdownNhe` (đã thoát HTML).
- [ ] Biểu tượng mới có trong `src/bieu-tuong.ts`; `npm run build` không tải gì từ mạng; khi chạy, tab Network không gọi `api.iconify.design` (chuỗi đó còn trong `dist/` là mặc định của thư viện — `src/main.ts` đã đổi nguồn, xem mục 12).
- [ ] Thông báo dùng câu của đặc tả (nguyên văn), qua `thong_bao.message_from_error` khi từ lỗi.

**Kiểm**
- [ ] `python -X utf8 -m pytest tests/ -q`, `cd ui/web && npm ci && npm run check` xanh; README số test đã sửa.
- [ ] Đã port thay đổi của trang Streamlit sau `87b3579` (`git diff 87b3579 origin/main -- <file trang>`, `thay-doi-trong-khi-chuyen.md` (đã xoá 17/12/2026)).
- [ ] Danh sách kiểm mục D của trang đánh dấu đủ.
- [ ] Không commit `ui/web/dist`.

---

## 6. Thành phần và dịch vụ đã có

| Có ở nền móng | Ghi chú |
|---|---|
| `ApiClient` (`src/api/client.ts`), `useHanhDong`, `thongBao` / `baoLoi`, `trangThai` (khởi động, ngữ cảnh, `lanDoiNguCanh`, `banMoi`), `useViec` / `capNhatViec` | |
| `AppShell`, `ThanhBen` (dải 60 px, nhóm trang, ô Tỉnh / Phường / Thôn tối thiểu, dòng việc, dòng phiên bản), `ContextChangedBanner`, `BlockedPageNotice`, `HopThongBao`, `MarkdownNhe` | C1 dựng tiếp: nút Thêm + 4 hộp thoại, bánh răng Mã xã / Đã làm, nút Danh sách thôn, khối Kho Drive + đăng nhập, nhắc Đọc bản đồ xong |
| `JobPanel`, `LogView` (tô màu, lọc lỗi, bám đuôi, tải .txt), `ConfirmPopover` | C2 đã thêm — xem các dòng C2 dưới bảng |
| `BangChiDoc` (sắp xếp, tải CSV, cao tối đa; từ 13/11/2026 là vỏ của `bang/BangDuLieu.vue`: thêm cột STT, tìm, lọc cột, ẩn cột, phân trang) | C3 dựng `EditableGrid`, `Paginator` riêng |
| **Chart** = `BieuDo.vue` + `bieu-do.ts` (C5) | UChart (Nuxt UI ≥ 4.12) + `@tanstack/charts` 1.5.0 ghim chính xác; mọi kiểu đi qua prop `definition`: `kieu="cot-ngang"` (barX + stack — UChart tự không có), `"cot-doc"`, `"duong"` (+ `thoi-gian`: trục ngày ISO, nhãn dd/mm). Dữ liệu `{truc_nhom, truc_so, thu_tu, loai, mau, dong: [{nhom, loai, so}]}` — máy chủ xếp thứ tự (trục theo `thu_tu`, không xếp chữ cái) và tô màu; chú giải HTML dưới biểu đồ. Không cần Chart.js |
| **SafeMarkdown** = `SafeMarkdown.vue` + `safe-markdown.ts` (C5) | markdown-it 15.0.3: GFM (bảng bọc khung cuộn ngang, khối mã, danh sách), `html: false` (chữ `<…>` hiện nguyên), URL trần thành liên kết (tab mới), không ảnh, liên kết `[chữ](url_cũ)` chuyển trang bằng router. Chỉ cho nội dung của ứng dụng; dữ liệu người dùng vẫn `{{ }}` |
| **PrintFrame** = `PrintFrame.vue` (C5) | Khung `srcdoc` nguyên HTML máy chủ dựng (không ghép chuỗi), `sandbox="allow-scripts allow-same-origin allow-modals"`, tự đo chiều cao; `inKhung()` chờ khung nạp xong đúng HTML hiện tại rồi `print()`. Tải file từ thân POST: `api.taiFilePost(url, than, tên)` (`src/api/client.ts`) |
| **Ô chọn gõ-lọc** = `OChon.vue` + `chu.ts` (`khongDau`) (C5) | Mục trống "—" đầu, gõ không dấu để lọc, mục khớp đầu tô sẵn, Enter chọn (không tạo giá trị mới), ↑ ↓, Esc, một điểm dừng Tab; prop `khac` thêm mục "Khác — gõ tay…". Rà soát OCR có thể dùng lại |
| **LocalTaskService** = `ui/api/viec_noi_bo.py`, `dv.noi_bo` (C5) | `dv.noi_bo.chay(loai, nhan, khoa, ham, du_lieu)` chạy `ham(tv)` ở luồng riêng; cùng `khoa` đang chạy → 423 `dang_khoa`; `tv.cap_nhat(i, n, cau, **ket_qua)`, `tv.kiem_dung()` ném `Dung` (không phải OSError), `tv.cho(giay)`; `dung(id)`, `can_ranh(khoa)`, `lay(khoa)` → `to_dict()`. Máy chủ tắt thì `dung_het()`. Lỗi thành câu `thong_bao.message_from_error` |
| `EditableGrid` (`src/components/chung/EditableGrid.vue` — C3): UTable cuộn ảo, sửa theo khóa dòng (`khoa-dong`), cột `sua` / `luaChon` (ô chọn cho để trống) / `anSan` / `ghim` / `rieng` (ô do trang vẽ qua slot `#o-<khóa cột>`), menu ẩn / hiện cột nhớ ở `nho-cot`; phát `sua(khoa, cot, moi, dong)` | Đệm do trang giữ bằng `dem-sua.ts` (`datO`, `giaTriO`, `daSua`, `dongPhu`, `thanGui`): gốc là giá trị lúc LẦN ĐẦU sửa ô, sửa về gốc thì rời đệm; gửi máy chủ `{khóa: {cột: {goc, moi}}}` và máy chủ so `goc` trong khóa ghi |
| Máy chủ `ui/api/nho_dem.py` (C3): `lay`, `dat(…, bo_tien_to, giu)`, `bo`, `lay_hoac_tao` — truy cập `DichVu.nho` có khóa của app | Handler `def` chạy song song trong nhóm luồng: không duyệt / đọc lại `dv.nho` trần; việc nặng làm ngoài khóa, trả biến cục bộ |
| `Paginator` (C3): Trang đầu / trước / ô `Trang p / n` / sau / cuối (chỉ khi hơn một trang) + câu số dòng do máy chủ dựng | Phân trang ở máy chủ (trang vượt → trang cuối) |
| C1: `KhoiKhoDrive` + `src/api/kho.ts` (`kho`, `khoOk()`, `napKho`, `dangNhap`), `DiaBanPicker`, `ThonPicker`, `HopThemDiaBan`, `HopMaXa`, `HopDaLam`, `HopDanhSachThon` (+ `bang-thon.ts`), `NhacDocBanDo` (thôi nhắc khi mở `/ban_do` — trang Bản đồ không phải làm gì); `JobPanel` thêm prop `muc-dang-chay` (`warning` = hộp vàng như thanh bên); `MA_CONG` thêm `chi_che_do_kho`, `khong_du_quyen` | Ô chọn của Nuxt UI (Reka `SelectItem`) không nhận giá trị rỗng: "(cả xã)" dùng giá trị thay `__ca_xa__` rồi đổi lại `''` khi gửi |
| C1 máy chủ: `KhoFacade` thêm đăng nhập theo mã lượt (`dang_nhap`, `ket_qua`, `huy_dang_nhap`), `tom_tat`, `giai_phong_khoa`, `chay_do`, `sau_viec(runner)` (gọi `kho_ui.lam_moi_sau_viec` — đầu mọi lời đọc kho của vỏ và Quản trị kho); `api/routers/vo.py` | Mã mới: 409 `chi_che_do_kho` (tuyến chỉ chế độ kho), 403 `khong_du_quyen` (máy thành viên ở tuyến quản trị) |
| `ImageViewer` (C3): trang `{k, kind, label, w, h, text, text_focus, url}`, phóng / kéo / xoay / ◀ ▶ / Văn bản / ⤢ / ⛶, nhớ theo `khoa-nho` (sessionStorage), `toiO(cột)` với `vi-tri` `{cột: {k, y?, dong?, bbox?}}` | Ảnh qua URL; phím chỉ khi khung giữ tiêu điểm |
| `SplitPane` (C3): slot `#trai` / `#phai`, khe kéo 25–70 %, nhấp đúp về mặc định, `doiBen()`, nhớ `nho-trai` / `nho-doi`, cao vừa cửa sổ | Thứ tự Tab giữ khối trái trước khi đổi bên |
| Máy chủ `ui/api/anh_ho_so.py` (ImageService, C3): `cua(dv)` → `trang_dong` (trang của một dòng, máy / kho), `jpeg`, `tinh_toa_do_nen` (bản sao + so mtime + rào việc) | Tuyến ảnh chỉ nhận định danh dòng + thứ tự trang; `Cache-Control: private, max-age=…` do tuyến đặt được RanhGioi giữ |
| Máy chủ: `RanhGioi`, `BatLoi` + `LoiApi`, `NguCanh` + `nc_doc` / `nc_ghi`, `KhoaDocGhi`, `KhoaTheoTen`, `dinh_danh`, `JobService`, `KhoFacade` (trạng thái, cổng), `ConfigStore`, `DichVu.nho`, StartupChecks | Nạp lại F5 (đợt 3), ghi nền `so_nen` / quy chủ / tọa độ (C3, C4), UploadService (C2), LocalTaskService (C5), ImageService (C3) chưa có |
| `MapView` (`src/components/chung/MapView.vue` + `ban-do/ban-do-leaflet.ts`, `ban-do.css`) — C4 | Leaflet 1.9.4 một tờ, hai lớp bộ chính / phụ, chú giải, ô tìm, lớp, nền, gạt so sánh, phím tắt, toàn màn hình (lớp `bdk-full` trên `<html>`; cột phải của trang đặt lớp `bdk-cot-phai`). Sự kiện `chon-thua`, `doi-to`, `full`; lệnh qua ref `timKhiMo`, `vaThua`, `datCot`, `thoatFull`. Hàm thuần `esc`, `tachToThua`, `dangGo`, `spaceCuaPhanTu` xuất ra để trang khác / test dùng |
| `TheThua` (`src/components/chung/TheThua.vue`) — C4 | Thẻ thửa ba dạng + hai tab Thông tin / Quy chủ, tự lưu `PUT /api/ban-do/quy-chu` (409 `du_lieu_doi` mang `the` để nạp lại ô) |
| `api.taiLen(url, FormData)` (`src/api/client.ts`) — C4 | POST multipart qua ApiClient (header ngữ cảnh, 409, chống bấm đúp) cho tới khi C2 dựng `UploadService` / Uploader; máy chủ nới giới hạn thân bằng `GIOI_HAN_THAN` của router |
| Móc dừng `doc_ban_do` (`ui/api/routers/quan_tri_ban_do.py` — mục Bộ bản đồ của trang Quản trị; trước 13/11/2026 là `ban_do_quan_ly.py`) — C4 | `dv.viec.dang_ky_dung('doc_ban_do', …)` trong `khoi_tao`; dữ liệu việc mang `bo`, `file`, `to_du_kien`, `kho`, `dia_ban`. Trang khác nhận việc Đọc bản đồ theo nhãn `Đọc bản đồ` |


| Thêm ở C2 (Chạy bước) | Ghi chú |
|---|---|
| `UploadService` — `ui/api/tai_len.py` | `nhan(tep, duong_dan, duoi)`: multipart phần `tep` + trường `duong_dan` cùng thứ tự (đường dẫn tương đối khi chọn thư mục); ≤ 1 GB (`GIOI_HAN_BYTE`, router khai `GIOI_HAN_THAN`) và ≤ 400 file mỗi yêu cầu; tên NFC, `..` / ổ đĩa bị bỏ; `duoi=None` để lõi tự lọc. `cap_lazy` đọc từng file (chế độ máy không giữ cả lô trong RAM), `loi_luu` (câu "Không tải lên [kho ]được: …"; kho ≥ 95 % của `kho_ui` → 507 `kho_gan_day`, không file nào lên). Khóa `chay_buoc.khoa_tai_len(dv, địa bàn, đơn vị)` dùng chung giữa 📎 và ▶ Chạy Bước 4 (hai chiều, 423 `dang_khoa`). Không đè / `.part` + `os.replace` / hoa-thường trên kho nằm ở lõi (`ingest`, `kho_ui`) |
| `Uploader` — `src/components/chung/Uploader.vue` + `src/api/tai-len.ts` | kiểu `menu` (📎 → Chọn File / Chọn Thư mục, chọn xong là tải) hoặc `nut` (chọn rồi bấm `nhan-nut`); `accept` lọc ở trình duyệt; chia lô (`chiaLo`), tiến độ; `khoa` (lý do) tắt nút; sự kiện `xong(ketQua[], quaLon)` / `loi(LoiApi)`. Gửi qua `api.taiLen` (XHR có tiến độ, cùng header ngữ cảnh và cách đổi lỗi 409 như `api.*`) |
| `ThanhBuoc` (+ `thanh-buoc.ts`), `NhanTrangThai`, `Metric`, `OTruong` — `src/components/chung/` | thanh chọn một bước, không bỏ chọn (biểu tượng / màu / chữ từ `tien_trinh.STAGE_STATUS_STYLES` máy chủ trả); nhãn trạng thái (badge); ô số (st.metric border); nhãn ô + biểu tượng ? (help) |
| `JobPanel` thêm | prop `thuoc(tt)` (nhận việc theo hàm thay cho nhãn), `co-log` / `co-ket-qua` (trang tự vẽ log / kết quả); dải pha kho + thanh i/N (chỉ ở pha Chạy) từ `tien_do` |
| `LogView` + `nhom-log.ts` | gom theo hồ sơ Bước 4 (khối gập, tiêu đề dòng tổng kết hoặc "đang đọc… x/y trang"), danh sách `↳` dưới dòng chung, lọc *Chỉ cảnh báo & lỗi* như `logview.chi_canh_bao`, ẩn dòng nhiễu, giữ khối đang mở; nút **⬇ Tải log (.txt)** |
| `useLogViec(soDong, thuoc)` — `src/api/log-viec.ts` | log tăng dần theo `dau_vet` của bộ hỏi chung (không hẹn giờ riêng); JobPanel và khối Log của Chạy bước dùng chung |
| `kho_ui._loi` theo luồng (`_LoiTheoLuong`) | câu lỗi kho của lần đọc gần nhất mỗi luồng một bản — tuyến trang dùng `xoa_loi()` đầu yêu cầu / `loi_gan_nhat()` sau khi đọc (mẫu `chay_buoc.LoiKho`) mà không lẫn với yêu cầu song song |
| `JobService.trang_thai` / `log` thêm (`ui/api/viec.py`) | `buoc: {luong, so, don_vi}` đọc từ argv (`commands.viec_thuoc` / `don_vi_cua_viec`, cả việc bọc bộ chạy kho, cả việc do trang khác khởi chạy); `tien_do.thanh_pha`; mỗi dòng log thêm `an` (nhiễu), `ma` + `nhom` (+ `err_tail`, `tong`) cho gom theo hồ sơ |
| `HopGhepDienThoai` — `src/components/chung/HopGhepDienThoai.vue` (29/11/2026, UX-5) | Hộp mã QR ghép điện thoại một lần (`POST /api/v1/ma-ghep`): prop `dia-ban`, `trang` (`chup` của Nhập đơn / `ho_so` của Tiếp nhận), `tieu-de`, `cau`, `dem-nguoc` (đếm giờ, Chép liên kết, Tạo mã mới); mở bằng `mo()` qua ref; lỗi phát `loi`. Dùng ở `nhap_don/DonTrungTam.vue` và `tiep_nhan/TiepNhanTrungTam.vue` |

Thành phần dùng chung mới đặt ở `src/components/chung/` (Vue) và ghi thêm một dòng vào bảng này trong PR; mã máy chủ dùng chung nay ở `trung_tam/` / `ui/core/` (kèm tên trong `docs/kien-truc.md` mục 5), không còn `ui/api/` (gỡ 24/11/2026).

---

## 7. Test

### 7.1 Lệnh

```bash
python -X utf8 -m pytest tests/ -q
```

```bash
cd ui/web && npm run check
```

Test JS (Vitest) **không** nằm trong số test của README (README đếm `pytest --collect-only`); PR ghi riêng số test Vitest khi đổi.

### 7.2 Fixture (`tests/co_dinh_api.py`, nạp qua `pytest_plugins` của `tests/conftest.py`)

| Fixture | Cho gì |
|---|---|
| `app_api` | app trên cây tạm của `dia_ban_tam` (địa bàn `t/p`, đã ghi `cau_hinh.json`), dist giả, `JobRunner` riêng (log ở thư mục tạm), cổng 8502 |
| `may`, `may_khac` | hai "tab" (`TestClient` + ngữ cảnh đang hiển thị): `may.get/post/put/delete` gắn header như ApiClient; lệnh đổi trả ngữ cảnh thì tab tự cập nhật; `may.lay_nc()` = tab tải lại; `may.c` = TestClient trần (không header) |
| `dv` | `app.state.dv` |
| `kich_ban` | `kich_ban(tên, mã)` → đường dẫn script Python giả cho `dv.viec.chay` (không chạy script thật của dự án) |
| `web_gia`, `runner_tam` | dùng khi tự dựng app (bản một trang, cổng khác) |

Tuyến thử trong một test: `app.router.routes.insert(0, APIRoute(path, ham, methods=[...]))` (chèn trước tuyến bắt mọi `/api/*`).

### 7.3 Nhãn

`tests/test_tai_lieu_khop_ma.py` lấy nhãn từ `ui/**/*.py` và từ `ui/web/src` qua `tests/quet_nhan_vue.py`: chữ giữa thẻ, thuộc tính chữ (`label`, `title`, `placeholder`, `aria-label`, `description`, `text` và prop chữ của thành phần chung: `nhan-nut`, `xac-nhan`, `canh-bao…`, `cau…`, `tieu-de…`, `mo-ta`, `o-tich`, `trong`), chuỗi ngắn trong `<script>` / `.ts`. Nhãn ghép bằng biểu thức không quét được — đặt nhãn đầy đủ thành hằng chuỗi.

### 7.4 Bẫy

- **Không tạo `tests/api/conftest.py`** (hay `conftest.py` ở thư mục con nào): thư mục test không có `__init__.py`, conftest con mang cùng tên module `conftest` và đè conftest gốc trong `sys.modules` — các test cũ `from conftest import load_script` vỡ khi chạy cả bộ (chạy riêng `tests/api` vẫn xanh nên dễ sót). Fixture chung đặt ở `tests/co_dinh_api.py`.
- **Không tạo `tests/api/__init__.py`**: gói `api` của test sẽ tranh tên với gói `api` của máy chủ (`ui/api`).
- Tên file test trùng tên file test cũ (ví dụ `test_bao_cao_ngay.py`) → pytest báo "import file mismatch": luôn tiền tố `test_api_`.
- Test đọc mã nguồn (`.vue`, `.ts`, `.py`) gắn `@pytest.mark.ma_nguon` (bộ test còn chạy trên cây đã biên dịch).
- Không sửa `.py` dưới `ui/` / `scripts/` trong lúc pytest đang chạy (AppTest của Streamlit nạp lại code giữa chừng).
- `tao_ung_dung` từ chối `root` khác `config.DATA_ROOT`: test luôn dùng `dia_ban_tam` (hoặc fixture dựa trên nó).

---

## 8. Dựng, `dist`, phụ thuộc

- `ui/web/dist/` nằm trong `.gitignore` và **không còn trong kho** (#1676, 28/12/2026): workflow `.github/workflows/dung-dist.yml` dựng từ `main` sau mỗi lần gộp có đổi `ui/web/` và giữ artifact `banin-dist-<mã cây ui/web/>` 90 ngày; `dua_len.py` tải đúng bản đó khi đưa lên máy chủ ([bao-tri.md](../bao-tri.md) mục 3b).
- `npm run build` ghi `dist/dau_nguon.txt` (dấu nguồn — `ui/web/dau-nguon.mjs`, plugin `gtdd-dau-nguon` của `vite.config.ts`); máy chủ trung tâm dùng 12 ký tự đầu làm mã bản dựng để báo tab đang mở có bản mới ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5p). `dau_nguon.txt` nằm trong `dist` nên đi cùng artifact. (`dong_goi.py`/`tests/test_dong_goi.py` từng kiểm dấu này lúc đóng gói đã gỡ 24/11/2026.)
- Phụ thuộc ghim chính xác (`.npmrc` `save-exact=true`, `engine-strict=true`); script cài đã duyệt (`allowScripts`: esbuild, vue-demi) — thêm gói có script cài thì duyệt lại (`npm approve-scripts <gói>`) trong cùng PR. Chỉ PR có mục đích đổi phụ thuộc mới sửa `package.json` / `package-lock.json`; xung đột lockfile: sửa `package.json` tay rồi `npm install --package-lock-only`.
- Không thêm thư viện JS mà không ghi lý do trong PR. Biểu đồ: `UChart` / Chart.js (C5); bản đồ: Leaflet 1.9.4 (C4) — ghim chính xác.
- Python: máy chủ trung tâm dùng `fastapi`, `starlette`, `uvicorn`, `python-multipart` (khai ở `requirements.txt` gốc, thư viện riêng của trung tâm ở `trung_tam/requirements.txt`), `httpx` cho test.

---

## 9. Đóng gói Nuitka (thử ở nền móng)

Kết quả thử ở mục 12 (gói `api` và `core` biên dịch và chạy được). Cách làm cho đợt 3 (`dong_goi.py`):

1. Gói `ui/api` là gói Python dưới `ui/` → bước [4] hiện có tự biên dịch (`--module api --include-package=api --nofollow-imports`), cùng `ui/core`.
2. Kịch bản chạy `scripts/may_chu_giao_dien.py` có `main()` và khối `__main__` chỉ gọi `main()` → bước [5] tự làm vỏ.
3. `ui/web/dist/` không phải gói Python nên không bị bước [5] xóa, nhưng gói chỉ chép file **trong git** mà `dist` không còn trong kho (#1676) → `dong_goi.py` phải thêm bước chép tường minh từ bản dựng/artifact + kiểm `dist/index.html` khớp commit.
4. Bước [7] thêm một lần chạy máy chủ thật bằng Python của gói (cổng phụ → `GET /api/he-thong/suc-khoe` → `GET /` ra HTML → tắt).
5. `CHEP` bỏ `.streamlit/`; `requirements.txt` thêm `uvicorn`, `python-multipart`; gói không cần Node (dist đã dựng).

---

## 10. Việc để lại cho các phiên sau

- **C1:** xong ở nhánh `claude/gd-c1-vo-quan-tri-kho` (hộp thoại vỏ, khối Kho Drive + đăng nhập Gmail, `/api/kho/*`, Quản trị kho, thanh bên đẩy nội dung, nhắc "Đọc bản đồ xong", port #131 phần vỏ).
- **C2:** `UploadService` + Uploader, `index.vue` (Chạy bước Excel ở `/`), gom log theo hồ sơ.
- **C3:** `EditableGrid`, `ImageService`, ghi sổ nền (`so_nen` — phiên A đang sửa lõi), khóa theo phiên.
- **C4:** Leaflet, móc dừng Đọc bản đồ (`dang_ky_dung('doc_ban_do', …)`), đọc ngầm ngoài runner.
- **C5:** xong (Chart, SafeMarkdown, PrintFrame, OChon, LocalTaskService, TiepNhanBridge — mục 6). Phần từng để lại cho đợt 3 (gói chỉ Đổi tên `--chi-doi-ten` trên Streamlit, rà nội dung `ui/core/huong_dan.py`) đã hết: Streamlit gỡ 11/11/2026, `dong_goi/` gỡ 24/11/2026, `ui/core/huong_dan.py` xoá 29/12/2026.
- **Đợt 3:** xong 11/11/2026 — nạp lại F5 (`ui/api/vo_nap_lai.py`, PR #152), `.bat` / khay / `.command` chạy máy chủ ở 8501 (PR #153), gỡ Streamlit + `requirements.txt` + `dong_goi.py` ba bản (máy chủ của gói được chạy thật ở bước [7]) + tài liệu (PR D3). Từ đây giao diện mới là giao diện duy nhất: phần "đang chuyển", cổng 8502, `GTDD_DATA_ROOT` trong tài liệu này vẫn đúng cho việc thử khi sửa code.

---

## 11. Lệch kế hoạch / quyết định của nền móng

1. **Bận = 423** (theo bảng 10-tong-hop 4b, `10-tong-hop.md` đã xoá 17/12/2026), không giữ 409 cho bận.
2. **Thêm mã:** `loi_nghiep_vu` (SystemExit của lõi → 422), `file_hong`, `qua_lon` (413), `loi_kho` (502), `khong_co` / `sai_phuong_thuc`, `chi_che_do_may`, `da_co`.
3. **Chế độ kho, đọc danh sách địa bàn lỗi** ở cổng 2 → 502 `loi_kho` với câu lỗi kho (Streamlit gộp vào câu "đăng nhập Gmail"; tách để người dùng thấy đúng nguyên nhân).
4. **Header ngữ cảnh so cả ở GET** khi có (SPA luôn gửi), không chỉ ở lệnh ghi.
5. **Thiếu header ngữ cảnh ở lệnh ghi → 422** `du_lieu_sai` (`truong: ngu_canh`), không phải 400.
6. **Báo cáo ngày:** "Công thức lỗi sau khi điền" chỉ khi LibreOffice có chạy; LibreOffice không chạy được → cảnh báo vàng "Không tính thử được công thức …" (07 B.19). Câu `bao_cao_ngay.json` hỏng không còn tên lớp lỗi (07 A.1). Việc của trang nhận theo nhãn như cũ (Q15: hiện cả việc của địa bàn khác).
7. **Không sửa `ui/core/runner.py`**: số thứ tự dòng log làm bằng cách thay bộ đệm dòng của runner bằng deque đếm (`api/viec.py` `_DemDong`) — phiên sửa lõi có thể đưa bộ đếm vào runner sau.
8. **Fixture test ở `tests/co_dinh_api.py`** thay vì `tests/api/conftest.py` (mục 7.4).
9. **Router có thể khai `khoi_tao(dv)`** để đăng ký với dịch vụ khi dựng app.
10. **Bỏ `min-release-age`** khỏi `.npmrc`: Vite 8.3.7 (bản `00-cong-nghe.md` chọn, đã xoá 17/12/2026) mới phát hành 1 ngày.

---

## 12. Kết quả thử ở nền móng (10/11/2026)

- **Build trong đường dẫn có dấu và dấu cách** (`…\Desktop\Bá Nin Land Documents\.claude\worktrees\…\ui\web`): `npm ci`, `vite build`, `vue-tsc`, `vitest run` đều chạy — không cần worktree đường dẫn ASCII.
- **`npm audit`**: 6 lỗ hổng mức thấp / vừa trong cây phụ thuộc lúc dựng (không có mức cao).
- **Máy chủ thử** ở 8502 trên dữ liệu giả: trang Báo cáo ngày tự tạo file, ▶ Cập nhật hôm nay chạy script thật (log tăng dần, kết quả, ba khối đọc tự nạp lại), ⏹ Dừng mở hộp Xác nhận dừng; hai tab đổi địa bàn chéo → tab cũ nhận dải vàng 409, không chạy gì trên địa bàn mới. Ảnh chụp kèm PR.
- **Biểu tượng không mạng:** `dist/` còn chuỗi `api.iconify.design` (cấu hình mặc định của `@iconify/vue`), nhưng `src/main.ts` đặt nguồn Iconify về một địa chỉ `/api/…` cùng máy — tên biểu tượng lọt danh sách đóng gói chỉ hiện trống, không gọi ra ngoài.
- **Nuitka 4.3.1 (thử ở nền móng):** chép mã sang `C:\GTDD_THU\nuitka`, biên dịch đúng như `dong_goi.py` bước [4] (`--module <gói> --include-package=<gói> --nofollow-imports --python-flag=no_docstrings --no-pyi-file`, môi trường `vcvars64.bat`): gói `api` **đạt (36 s)**, gói `core` **đạt (93 s)**; xóa nguồn hai gói, chạy `scripts/may_chu_giao_dien.py` (nguồn) với `api.cp313-win_amd64.pyd` + `core.cp313-win_amd64.pyd` trên dữ liệu giả ở cổng 8598: `/api/he-thong/suc-khoe`, `khoi-dong`, `/api/ngu-canh`, `/api/bao-cao-ngay/trang-thai`, `tong-hop` 200; `/api/khong-co` 404 JSON; `/bao_cao_ngay` (Accept text/html) trả `index.html`; `POST /api/bao-cao-ngay/cap-nhat` 202 rồi việc xong (`ket_qua: xong`). Nghĩa là: `pkgutil.iter_modules` của router tự phát hiện chạy trên gói đã biên dịch, `APIRouter`, phụ thuộc có `yield`, model Pydantic ở chữ ký, `lifespan`, `app.frontend` đều chạy được dưới Nuitka module mode — rủi ro 10 của 10-tong-hop mục 8 đã dò. Chưa thử: Python của gói (bản `python\` kèm theo) và `--chi-ra-soat` / `--chi-doi-ten` (đợt 3). Bẫy lặp lại: ghép môi trường bằng `{**env_msvc(), **os.environ}` làm mất PATH của MSVC → Nuitka đòi tải Zig; dùng nguyên `env_msvc()` như `dong_goi.py`.
