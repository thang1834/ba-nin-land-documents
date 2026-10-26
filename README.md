# Hệ thống xử lý dữ liệu đất đai và OCR hồ sơ quét — Bá Nin Land Documents

Bộ công cụ dòng lệnh (Python) cho hai luồng công việc của phường Việt Yên, chạy được cho từng tổ dân phố với bộ file riêng:

1. **Dữ liệu đất đai**: Excel của tổ → gộp/lọc/phân loại thửa → sổ theo dõi xác minh chủ và GCN → đơn đăng ký Word.
2. **Hồ sơ quét**: PDF GCN + CCCD → OCR (GPT qua 9router; Tesseract đang tắt) → bảng rà soát cho người kiểm → báo cáo thu thập theo mẫu Excel, tính lại công thức và kiểm.

Hướng dẫn cho người vận hành: [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md). Tài liệu này là tài liệu kỹ thuật.

---

## 1. Trạng thái (kiểm thử 23/10/2026)

| Bước | Script | Trạng thái | Đã kiểm trên |
|---|---|---|---|
| Bước 0 Kiểm tra trước khi chạy, theo luồng `--luong excel` / `--luong ocr` (+ sắp xếp hồ sơ vào thư mục) | `scripts/0_kiem_tra.py` | Hoạt động | Bộ Excel + 1 562 PDF thật; `--sap-xep` trên 12 PDF |
| Bước 1 Gộp – lọc – phân loại | `scripts/1_process_land_data.py` | Hoạt động | 3 Excel thật TDP Bích Động (3 164 → 2 027 thửa) + fixture giả |
| Bước 2 Sổ theo dõi chủ / GCN | `scripts/2_gcn_tracker.py` | Hoạt động | 2 026 thửa; chạy lại giữ dữ liệu nhập tay |
| Bước 3 Đơn Word | `scripts/3_generate_forms.py` | Hoạt động | Dữ liệu giả (sổ thật chưa có dòng xác minh) |
| Bước 4 Tiếp nhận + OCR + đối chiếu | `scripts/4_ocr_processor.py` | Hoạt động | 5 hồ sơ thật: Tesseract 0/23 dòng đủ C/D/I/J → LLM 10/14 (đọc được ngày cấp, số vào sổ viết tay) |
| Bước 5 Báo cáo Excel theo mẫu | `scripts/5_export_ocr_report.py` | Hoạt động | Báo cáo đạt kiểm công thức (LibreOffice); chế độ tách dòng chưa đạt chuẩn |
| Tình trạng toàn trình | `scripts/tinh_trang.py` | Hoạt động | Đọc kết quả thật, ghi `data/_he_thong/tinh_trang/TINH_TRANG_*.md` |
| Giao diện web cục bộ | `ui/` + `chay_giao_dien.bat` | Hoạt động | 6 trang gom theo luồng (Luồng Excel: Chạy bước Excel, Sổ theo dõi, Bản đồ — Luồng OCR: Chạy bước OCR, Rà soát OCR — Hướng dẫn), ô Địa bàn ở thanh bên (mặc định thu gọn thành dải biểu tượng); 194 test |
| Kho dữ liệu chung Google Drive + Sheets | `scripts/kho/`, `scripts/kho_dang_nhap.py`, `kho_chia_se.py`, `kho_nhan_so_huu.py` | Đang xây (giai đoạn 1/6 xong phần mã) | Đăng nhập Google từng người, lớp `Kho` theo đường dẫn logic, chuyển sở hữu về kho, chia sẻ theo địa bàn, dung lượng, mục `[0]` Bước 0 — mới kiểm với Drive giả; chưa nối vào các bước và giao diện |

Giới hạn cần biết:
- OCR chỉ hỗ trợ; "Đủ C, D, I, J" nghĩa là đủ bốn trường, không xác nhận đúng pháp lý. Người kiểm đối chiếu ảnh trước khi xuất báo cáo.
- Thẻ CCCD chụp mờ/nghiêng, số in dọc trên bìa đỏ GCN cũ, chữ viết tay quá xấu: LLM đọc tốt hơn Tesseract nhiều nhưng vẫn phải kiểm.
- Chủ ghi trên GCN mà không có thẻ trong hồ sơ → dòng "Trên GCN, thiếu GT" (thiếu J), tô vàng trong báo cáo.

---

## 2. Luồng xử lý

```text
Excel gốc (data/<địa bàn>/dau_vao/excel/)                                   PDF/ZIP (data/<địa bàn>/dau_vao/ho_so_quet/)
  → Bước 0 --luong excel: công cụ, Excel đủ cột, mã phiên  → Bước 0 --luong ocr: khóa OCR, tên file PDF, hồ sơ đủ GCN+GT,
         (không cần khóa OCR)                                    mã phiên chưa có kết quả OCR; --sap-xep xếp PDF rời vào <Mã>/
  → Bước 1 chuẩn hóa khóa tờ_thửa, gộp --moi (ưu tiên)     → Bước 4 giải nén an toàn → kiểm tên file, ghép mã hồ sơ
         với --cu, báo khác biệt; lọc thu hồi; tách UBND         → render trang → xoay thẳng → OCR (GPT qua 9router)
         (Tên chủ → Thông tin chủ); lọc đã xử lý                → trích GT/GCN có nguồn → tách người–thửa
         (--da-xu-ly); phân loại Đất ở / NN × có/chưa chủ        → ra_soat.xlsx (hàng đỏ / xanh / vàng)
  → Bước 2 sổ theo dõi từng thửa (nhập tay)                → NGƯỜI RÀ SOÁT đối chiếu ảnh, sửa, đặt Đã kiểm/Loại bỏ
  → Bước 3 đơn Word cho thửa đã xác minh + chưa cấp GCN    → Bước 5 sao chép mẫu, điền Data gốc / Đã quét hoàn chỉnh /
                                                                 Xem lại / DoiChieu → tính lại (LibreOffice) → kiểm
```

Mỗi luồng mở đầu bằng **Bước 0** kiểm tra của riêng luồng đó (`scripts/0_kiem_tra.py --luong excel` / `--luong ocr`; không truyền `--luong` thì kiểm cả hai). Mọi bước chạy được bằng dòng lệnh (mục 5) **hoặc** giao diện web cục bộ (`chay_giao_dien.bat`, mục 5 "Giao diện web cục bộ") — trên giao diện mỗi luồng là một trang **Chạy bước** riêng với thanh bước của luồng (Chạy bước Excel: 0 → 1 → 2 → 3; Chạy bước OCR: 0 → 4 → 5); giao diện chỉ gọi lại đúng các script này.

---

## 3. Cấu trúc thư mục

Cây dữ liệu (từ 24/10/2026) tổ chức theo **địa bàn** rồi **phiên**; `data/<địa bàn>` trong tài liệu này là `data/<tỉnh>/<phường>`
(tên không dấu, ví dụ `data/bac_ninh/viet_yen`). Địa bàn đang làm ghi ở `data/cau_hinh.json`, chọn ở thanh bên giao diện hoặc
`--dia-ban` / biến `GTDD_DIA_BAN` khi chạy script. Một **mã phiên** (`--dot` hoặc `--phien`) dùng chung các bước của một luồng: Bước 1–3 cho luồng Excel (mỗi tổ dân phố một phiên), Bước 4–5 cho luồng hồ sơ quét (mỗi bộ hồ sơ quét một phiên); trang Chạy bước của mỗi luồng chỉ liệt kê phiên của luồng đó. Trước 24/10/2026 phiên gọi là "đợt"; thư mục `dot/` và tham số `--dot` giữ tên cũ nên phiên cũ dùng tiếp.

```text
data/
  cau_hinh.json                 {"dia_ban": "bac_ninh/viet_yen"}
  templates/                    mẫu Word, mẫu Excel báo cáo, bảng tra (dùng chung)
  chuan/bo_chuan.json           bộ chuẩn chấm OCR
  <tỉnh>/<phường>/
    dau_vao/                    thứ duy nhất người dùng tự đặt vào
      excel/                    Excel TDP
      ho_so_quet/<bộ>/<Mã>/     PDF quét (Bước 0 / Bước 4 tự xếp mỗi hồ sơ một thư mục)
      ban_do/<bộ>/              file .dgn của phường theo bộ bản đồ (trước / sau quy hoạch…)
      bieu_mau_da_ky/           đơn đã ký
    ban_do/<bộ>/<tờ>.json       thửa đọc từ file .dgn theo BỘ bản đồ (truoc_quy_hoach, sau_quy_hoach…; + raw/ cache, microstation.pid)
    ban_do/bo_ban_do.json       danh sách bộ + bộ chính ({"chinh", "bo": {mã: {ten, mau}}})
    ban_do/CAP_NHAT_THUA.xlsx   cập nhật thửa nhập từ trang Bản đồ, theo Mã tờ-thửa của BỘ CHÍNH (+ sao_luu/)
    theo_doi/THEO_DOI_GCN.xlsx  sổ theo dõi (Bước 2) + sao_luu/
    dot/<mã phiên>/             MỌI kết quả của một phiên
      phan_loai/                Bước 1 (PHAN_LOAI_DAT.xlsx, phan_loai.json)
      bieu_mau/                 Bước 3
      ho_so/<Mã>/               Bước 4: bản sao PDF + ảnh trang <stem>_p<n>.png + <Mã>.json  (file tên sai → ho_so/_bo_qua/)
      manifest.json  tong_ket.json  ra_soat.xlsx
      bao_cao/  danh_gia/  log/ (<tên báo cáo>_kiem.json, sao_luu_ra_soat/)
  _he_thong/                    log_giao_dien/, tinh_trang/, ban_do/ (pid xuất ngầm), libreoffice/ (hồ sơ riêng cho LibreOffice headless) — không theo địa bàn
```

Bản sao dự án còn cấu trúc cũ (`data/input|processed|output`): `python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban <tỉnh>/<phường>`
in bảng việc (chạy thử), thêm `--xac-nhan` để chuyển input + JSON bản đồ sang cây mới và xóa dữ liệu dẫn xuất.

```text
README.md, HUONG_DAN_SU_DUNG.md, CLAUDE.md (quy ước sửa code), requirements.txt, .gitignore, .gitattributes (chuẩn hóa xuống dòng)
chay_giao_dien.bat          # khởi động giao diện web (127.0.0.1:8501); .streamlit/config.toml: cấu hình server; .claude/launch.json: cấu hình preview
xuat_ban_do_ngam.bat        # đọc bản đồ DGN như tiến trình ngầm tách rời (gọi scripts/xuat_ban_do_ngam.py)
ui/
  app.py                    # Streamlit: điều hướng 6 trang gom theo luồng (st.navigation dạng dict mục → trang; CSS ẩn tiêu đề mục khi thu gọn), thanh bên (ô Địa bàn → config.dat_dia_ban + cau_hinh.json, việc đang chạy; thu gọn = dải biểu tượng)
  views/1_luong_excel.py  2_luong_ocr.py  3_ra_soat_ocr.py  4_so_theo_doi.py  5_ban_do.py  6_huong_dan.py   # trang: file chỉ gọi; hai trang Chạy bước gọi trang/chay_buoc.ve('excel') / ve('ocr')
  trang/chay_buoc.py        # thân chung hai trang Chạy bước (ve(luong)): mã phiên theo luồng, thanh bước của luồng, ô nhập từng bước, chạy/dừng, kết quả, log, lịch sử — cần streamlit, không thuộc core
  core/paths.py             # scripts/ vào sys.path, nạp script theo tên, liệt kê file/phiên của địa bàn đang chọn (list_dot)
  core/huong_dan.py         # nội dung trang Hướng dẫn (nghiệp vụ Scan OCR và rà soát), Markdown thuần Python
  core/tien_trinh.py        # hai trang Chạy bước: trạng thái phiên cho thanh bước (✓/●/○), đọc tiến độ i/N + ETA từ log Bước 4, tóm tắt log, lịch sử log (Bước 0 kèm luồng đọc từ tiêu đề log)
  core/commands.py          # dựng tham số dòng lệnh từng Bước (không chạy); mô hình luồng LUONG ('excel': bước 0,1,2,3 / 'ocr': bước 0,4,5), LUONG_CUA_BUOC, KIEM_TRA_INFO,
                            #   nhan_buoc, thong_tin_buoc, buoc_ke, viec_thuoc (nhận diện việc đang chạy từ argv của runner), loc_dot_theo_luong, readiness(stage, luong), build_argv(0, p) với p['luong'] → --luong
  core/logview.py           # HTML khung log: tô màu, gom dòng Bước 4 theo hồ sơ (<details>), JS nhớ vị trí cuộn
  core/runner.py            # JobRunner: tiến trình con + log trực tiếp + dừng cả cây (taskkill /T)
  core/images.py            # ảnh trang: tìm theo tên PDF, thu nhỏ JPEG, đọc ho_so/<mã>.json (góc xoay, text, text_focus) một lần
  core/image_viewer.py      # khung xem ảnh HTML+JS: lăn chuột phóng, kéo, ◀ ▶ GCN→GT, xoay, panel văn bản, toàn màn hình, nhớ trạng thái
  core/ra_soat.py           # trang Rà soát: chỉ số dòng theo _id, dòng kế, thay đổi, nhãn 🔴🟢🟡, khóa widget theo mtime
  core/tracker_io.py        # đọc/so khác/ghi sổ theo dõi (chỉ cột vàng), tính lại cột Kiểm tra
  core/ban_do.py            # trang Bản đồ: nạp tờ theo bộ bản đồ, ghép hai bộ, tô màu theo Bước 1, CAP_NHAT_THUA.xlsx, danh sách .dgn
  core/nap_lai.py           # nạp lại code đổi (ui/, scripts/) khi F5, không phải khởi động lại giao diện
scripts/
  config.py                 # Cây thư mục theo địa bàn (duong_dan(root, dia_ban), thu_muc_dot, chon/dat/liet_ke_dia_ban), hằng số nghiệp vụ, công cụ ngoài, cấu hình OCR/LLM
  excel_io.py               # Đọc Excel: openpyxl; .xls/.ods hoặc công thức chưa lưu giá trị → LibreOffice chuyển trước (hồ sơ riêng data/_he_thong/libreoffice/, in tiến trình từng pha, hết giờ 300 s báo ✗)
  0_kiem_tra.py             # Bước 0: kiểm tra công cụ, khóa API, Excel đầu vào, hồ sơ quét, mã phiên, dung lượng; --luong excel|ocr chỉ kiểm phần của một luồng (không truyền: cả hai); --sap-xep gom mỗi hồ sơ vào thư mục <Mã>/
  chuyen_cau_truc_du_lieu.py # Chuyển cây data/input|processed|output cũ sang cấu trúc địa bàn và dọn dữ liệu dẫn xuất (--xac-nhan mới làm)
  tinh_trang.py             # Tổng hợp tình trạng toàn trình: bước nào xong, thiếu trường gì, bước tiếp cần gì → data/_he_thong/tinh_trang/TINH_TRANG_*.md
  1_process_land_data.py    # Bước 1
  2_gcn_tracker.py          # Bước 2
  3_generate_forms.py       # Bước 3
  4_ocr_processor.py        # Bước 4 (process_ho_so chạy song song; --phan-tich-lai; --chi-tao-ra-soat)
  danh_gia_ocr.py           # Chấm điểm một phiên OCR theo bộ chuẩn (data/chuan/bo_chuan.json) — đo tiến bộ khi đổi model/quy tắc
  5_export_ocr_report.py    # Bước 5
  ocr/ingest.py             # ZIP an toàn, tên file, manifest, gom hồ sơ
  ocr/extract.py            # Render, dò hướng, OCR (LLM; mã Tesseract giữ nhưng tắt), regex trích GT/GCN có nguồn
  ocr/llm_ocr.py            # Chép nguyên văn trang bằng LLM (endpoint OpenAI-compatible của 9router, combo bat-lin)
  ocr/validate.py           # Ghép GT ↔ GCN (tên, số giấy tờ, đính chính), dựng dòng người–thửa, phân loại; V/W từ T/U; tiêu chí Xem lại
  ocr/dia_chi.py            # Địa chỉ thửa 3 cấp → 2 cấp (TDP/phường sau sáp nhập) và mã ĐVHC cấp xã từ hai bảng tra ở data/templates/reference
  ocr/review.py             # Bảng rà soát ra_soat.xlsx: ghi (tô màu hàng đỏ/xanh/vàng, muc_canh_bao), đọc lại (full=True cho web), update_review
  ocr/excel_report.py       # Điền mẫu báo cáo, tính lại bằng LibreOffice, kiểm
  xuat_ban_do.py            # Đọc bản đồ địa chính DGN (MicroStation V8i qua COM) → JSON từng tờ cho trang Bản đồ
  xuat_ban_do_ngam.py       # Chạy xuat_ban_do.py như tiến trình ngầm tách rời (--trang-thai, --dung)
  ban_do/                   # doc_dgn (COM), khung_to (tách file tổng theo khung tờ), hinh_hoc (dựng đa giác), nhan (TCVN3 → Unicode),
                            #   ghep (nhãn → thuộc tính thửa), toa_do (VN-2000 ↔ WGS84), kml
data/                      # Toàn bộ dữ liệu, cây theo địa bàn ở trên (data/README.md)
  templates/               #   cố định theo kho mã: word/*.docx, excel/BaoCao_ThuThap_OCR_20-10-2026.xlsx (KHÔNG có trong kho mã, chép tay),
                           #   reference/ (land-classification-codes.json, "TDP trước sáp nhập 2026.xlsx", "Địa chỉ 2 cấp TX. Việt Yên.xlsx")
  chuan/                   #   bo_chuan.json — bộ chuẩn chấm OCR (có dữ liệu cá nhân)
  <tỉnh>/<phường>/         #   địa bàn: dau_vao/ (người đặt vào), ban_do/, theo_doi/, dot/<mã phiên>/ (mọi kết quả của phiên)
  _he_thong/               #   log giao diện, tình trạng toàn trình, pid xuất bản đồ ngầm, hồ sơ LibreOffice headless
tools/tessdata/            # vie / eng / osd traineddata (tải riêng)
tests/                     # pytest, chỉ dữ liệu giả (gồm test_kiem_tra — Bước 0 theo luồng, test_ui_core, test_review_update, test_tracker_io, test_ui_pages)
```

Mỗi thư mục dữ liệu có `README.md` mô tả nội dung và quy tắc đặt file. `.gitignore` loại toàn bộ `data/` (chứa dữ liệu cá nhân) khỏi kho mã, trừ `data/templates/` (không gồm `excel/*.xlsx`) và các README — xem mục 8.

---

## 4. Cài đặt (Windows)

```bash
pip install -r requirements.txt
```

Công cụ ngoài:
- **Tesseract** (tùy chọn, đang tắt bằng `config.TESSERACT_ENABLED = False`): `winget install UB-Mannheim.TesseractOCR` → `C:\Program Files\Tesseract-OCR\`. `vie.traineddata` đặt ở `tools/tessdata/` (bản cài không cho ghi vào Program Files; đường dẫn dự án có dấu nên script tự dùng tên ngắn 8.3 qua `TESSDATA_PREFIX`).
- **LibreOffice** → `C:\Program Files\LibreOffice\program\soffice.exe` (tính lại công thức báo cáo, chuyển .xls/.ods).
- **MicroStation V8i** (chỉ cho trang Bản đồ, đọc .dgn; COM `MicroStationDGN.Application` tự đăng ký khi cài). Không có thì vẫn dùng được mọi phần khác; trang Bản đồ chỉ xem được tờ đã xuất sẵn.
- **OCR bằng LLM** (mặc định): máy chạy **9router** (`http://localhost:20128`, API OpenAI-compatible tại `/v1`). Tạo khóa ở dashboard rồi đặt bằng một trong hai cách: (a) tạo file `.secrets/khoa_api.env` trong thư mục dự án với một dòng `NINE_ROUTER_API_KEY=<khóa>` (`scripts/config.py` tự nạp vào `os.environ` khi khởi động nên cả lệnh PowerShell lẫn giao diện đều dùng được); (b) `setx NINE_ROUTER_API_KEY "<khóa>"` rồi mở lại terminal. Biến môi trường có sẵn được ưu tiên hơn file. Giao diện web không có ô nhập khóa (bỏ 23/10/2026). Mọi OCR LLM chỉ đi qua 9router với một mục duy nhất: combo `bat-lin` (GPT, cấu hình combo trong dashboard 9router); hết hạn mức thì Bước 4 không tự chuyển model khác, trang đó ghi "Chưa OCR xong", log in dòng đỏ `✗ HẾT HẠN MỨC 9router` và bảng rà soát ghi rõ hồ sơ/trang để OCR lại với mã phiên mới. Không có khóa → Bước 4 không chạy (Tesseract đang tắt). `.secrets/` đã nằm trong `.gitignore`.

Sau khi clone kho mã (git), những thứ không có trong kho phải tự đặt vào:
1. `data/templates/excel/BaoCao_ThuThap_OCR_20-10-2026.xlsx` — mẫu báo cáo Bước 5, chép từ máy đang chạy (mẫu là báo cáo thật nên chứa dữ liệu cá nhân; xem `data/templates/excel/README.md`).
2. `tools/tessdata/*.traineddata` — chỉ khi bật lại Tesseract.
3. `.secrets/khoa_api.env` hoặc biến `NINE_ROUTER_API_KEY` như trên.
4. Địa bàn: mở giao diện, tạo/chọn ở ô Địa bàn thanh bên (sinh `data/<tỉnh>/<phường>/dau_vao/` và `data/cau_hinh.json`), rồi đặt file đầu vào vào `dau_vao/`.

Kiểm tra môi trường (không tham số: kiểm cả hai luồng; kiểm riêng từng luồng với `--luong`, mục 5) và chạy test (chỉ dữ liệu giả):

```bash
python -X utf8 scripts/0_kiem_tra.py
```

```bash
python -X utf8 -m pytest tests -q
```

Luôn chạy với `python -X utf8` (console Windows mặc định cp1252).

---

## 5. Lệnh từng bước

### Bước 0 — kiểm tra trước khi chạy (theo luồng)
```bash
python -X utf8 scripts/0_kiem_tra.py --luong excel --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<TDP cũ>.xlsx" --da-xu-ly "data/<địa bàn>/dau_vao/excel/<tổng hợp đã xử lý>.xlsx" --dot <mã phiên>
python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming "data/<địa bàn>/dau_vao/ho_so_quet/<bộ>/" --sap-xep --dot <mã phiên>
```
`--luong {excel,ocr}` chỉ kiểm phần luồng đó cần — đây là lệnh mà Bước 0 của trang Chạy bước Excel / Chạy bước OCR gọi. Không truyền `--luong` thì kiểm cả hai như trước (lệnh cũ vẫn đúng):
```bash
python -X utf8 scripts/0_kiem_tra.py --moi "..." --cu "..." --da-xu-ly "..." --incoming data/<địa bàn>/dau_vao/ho_so_quet/ --dot <mã phiên>
```
Tiêu đề log ghi luồng — `BƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY — LUỒNG EXCEL ĐẤT ĐAI (Bước 1 → 2 → 3)` hoặc `… — LUỒNG HỒ SƠ QUÉT (Bước 4 → 5)` — giao diện đọc dòng này để ghi luồng vào Lịch sử chạy (`tien_trinh.lich_su_log`, khóa `'luong'`). Số mục `[1]…[4]` giữ nguyên; mục `[0]` Kho Drive chỉ in khi `KHO_BACKEND=drive` hoặc máy đã đăng nhập Google (mục Kho dữ liệu chung bên dưới). Phạm vi kiểm:

| Mục | `--luong excel` | `--luong ocr` | không `--luong` |
|---|---|---|---|
| `[0]` Kho Drive (chỉ khi `KHO_BACKEND=drive` hoặc đã đăng nhập Google) | như luồng ocr | đăng nhập đúng Gmail, địa bàn được chia sẻ, dung lượng mình + kho, file chờ chuyển sở hữu, chia sẻ công khai, đồng hồ, vùng tạm (`kho/kiem_tra.py`) | như trước |
| `[1]` Công cụ | Python + LibreOffice (⚠ nếu thiếu: không đọc được `.xls`); **không** kiểm Tesseract / khóa OCR — trước đây thiếu khóa OCR là ✗ chặn cả luồng Excel, đã sửa | Tesseract (đang tắt) / khóa OCR (thiếu → ✗ vì Bước 4 không chạy được) / LibreOffice | cả hai |
| `[2]` Excel đầu vào | `--moi` bắt buộc (thiếu → ✗ `--moi: bắt buộc cho luồng Excel`); `--cu`, `--da-xu-ly` (+ `--da-xu-ly-sheet`) tùy chọn — mở được, đủ cột, số dòng | bỏ (có `--moi/--cu/--da-xu-ly` → ⚠ không thuộc luồng, bỏ qua) | như trước |
| `[3a]` Sắp xếp, `[3]` Hồ sơ quét | bỏ (có `--incoming/--sap-xep` → ⚠ bỏ qua) | `--incoming` bắt buộc (thiếu → ✗ `--incoming: bắt buộc cho luồng hồ sơ quét`): tên file, file nằm nhầm thư mục hồ sơ, hồ sơ đủ GCN + GT, số trang, ước thời gian OCR | như trước |
| `[4]` Đầu ra | mã phiên ✗ khi `phan_loai/` hoặc `bieu_mau/` đã có dữ liệu; in dòng sổ theo dõi, dung lượng, phiên đã có | mã phiên ✗ khi đã có kết quả OCR (`ho_so/`, manifest, `ra_soat.xlsx`, `bao_cao/`… — đúng tập Bước 4 từ chối) kèm gợi ý "tích Ép chạy lại ở Bước 4 hoặc chọn mã khác"; không in dòng sổ theo dõi | mã phiên ✗ khi có bất kỳ kết quả nào |

Mã thoát 1 nếu có lỗi chặn (✗), 0 khi chỉ có cảnh báo (⚠). `--sap-xep` (giao diện: ô "Sắp xếp mỗi hồ sơ vào một thư mục riêng" ở Bước 0 trang Chạy bước OCR, mặc định bật) **di chuyển** PDF rời trong `--incoming` vào `<Mã>/<Mã>-GCN.pdf`, `<Mã>-GT.pdf` (`ingest.sap_xep_ho_so`: giữ tên, không ghi đè, tên sai để nguyên); đây là việc duy nhất Bước 0 ghi vào đĩa. `scripts/tinh_trang.py` gợi ý lệnh Bước 0 cũng kèm `--luong`.

### Giao diện web cục bộ
```bash
chay_giao_dien.bat
```
Streamlit (`ui/app.py`, cấu hình `.streamlit/config.toml`, chỉ bind 127.0.0.1:8501). Sáu trang, thanh bên gom theo luồng — **Luồng Excel đất đai**: Chạy bước Excel, Sổ theo dõi, Bản đồ; **Luồng hồ sơ quét (OCR)**: Chạy bước OCR, Rà soát OCR; Hướng dẫn dưới mục **Tài liệu** (`st.navigation` dạng dict mục → trang; tiêu đề mục `[data-testid="stNavSectionHeader"]` ẩn bằng CSS khi thanh bên thu gọn nên dải biểu tượng 60 px vẫn như cũ; trang Bản đồ mô tả ở mục riêng bên dưới; trang Hướng dẫn = `ui/core/huong_dan.py`, nghiệp vụ Scan OCR và rà soát cho người vận hành): thanh bên (mặc định `initial_sidebar_state="collapsed"`, mở sẵn khi chưa có địa bàn; thu gọn thì CSS trong `app.py` — `st.html` chỉ có `<style>`, không chiếm chỗ — giữ `section[data-collapsed="true"]` thành dải 60 px chỉ có biểu tượng trang, rê chuột hiện tên, nằm dưới header để nút » vẫn bấm được; Streamlit nhớ lựa chọn thu/mở trong `localStorage["stSidebarCollapsed-"]` và ưu tiên nó hơn mặc định) có dòng **Mã nguồn** cuối thanh bên (`paths.phien_ban_ma()` = `git log -1` của thư mục dự án; '' nếu không có git) và ô **Địa bàn** (`config.liet_ke_dia_ban` → `config.dat_dia_ban(luu=True)`, tiến trình con nhận `GTDD_DIA_BAN`) và ô **Tổ dân phố** — *profile* theo mô hình Tỉnh › Xã › TDP: mỗi TDP một phiên Bước 1 (`--tdp`, ghi `phan_loai.json["tdp"]` + cột `TDP`), `paths.list_tdp()` gom phiên theo TDP, lựa chọn lưu `data/cau_hinh.json["tdp"][địa bàn]` (`config.chon_tdp/luu_tdp`); Bản đồ gộp phiên mới nhất của mỗi TDP (`ban_do.nap_gd1_theo_tdp`), thửa thuộc TDP khác tô xám trạng thái "TDP khác" (không cập nhật được), Cần quy chủ và đối chiếu chỉ tính TDP đang chọn, nhãn tờ ghi số thửa của TDP — tờ bản đồ không thuộc riêng TDP nào nên lọc ở mức thửa; "(cả xã)" gộp mọi TDP, thửa có ở nhiều TDP ghi "Trùng TDP"; Chạy bước Excel (`views/1_luong_excel.py`, trang mặc định, url `luong_excel`; thanh bước `0 · Kiểm tra → 1 · Phân loại → 2 · Sổ theo dõi → 3 · Đơn Word`) và Chạy bước OCR (`views/2_luong_ocr.py`, url `luong_ocr`; thanh bước `0 · Kiểm tra → 4 · OCR → 5 · Báo cáo`) dùng chung thân `ui/trang/chay_buoc.ve(luong)` (gói `ui/trang/` = thân trang cần streamlit, không thuộc `core/`; file trang chỉ gọi `ve('excel')` / `ve('ocr')`): số bước giữ theo tên script để khớp log và tài liệu; mô hình luồng `commands.LUONG` (tên, trang, url, `buoc`) + `LUONG_CUA_BUOC`; mọi key widget có tiền tố luồng (`excel_stage_sel`, `ocr_inc`…) nên hai trang không giẫm trạng thái nhau; hàng **Mã phiên đang làm** chỉ liệt kê phiên của luồng (`commands.loc_dot_theo_luong`: Excel = đã có Bước 1 hoặc chưa có gì, OCR = đã có Bước 4 hoặc chưa có gì; help: Excel "một mã dùng chung Bước 1–3, mỗi tổ dân phố một phiên", OCR "Bước 4–5, mỗi bộ hồ sơ quét một phiên") và dòng "Đã có:" chỉ kể bước của luồng (trang Excel kèm TDP); trạng thái thanh bước từ `ui/core/tien_trinh.trang_thai_dot`; Bước 0 của từng luồng chỉ hiện ô của luồng đó (Excel: *File TDP mới* bắt buộc, *File TDP cũ để gộp*, *Tổng hợp thửa đã xử lý* + sheet; OCR: *Hồ sơ quét định OCR* bắt buộc + ô *Sắp xếp*, mặc định bật) và `build_argv(0, p)` với `p['luong']` sinh `--luong` — nút Chạy luôn bấm được, thiếu đầu vào chính thì cảnh báo vàng và script báo ✗; khung **Sẵn sàng?** = `commands.readiness(stage, luong)` (Bước 0 Excel: số Excel trong dau_vao/excel; OCR: số PDF/ZIP + khóa OCR), **Bước này làm gì** = `commands.thong_tin_buoc(stage, luong)` (Bước 0 lấy `KIEM_TRA_INFO[luong]`, các bước khác `STAGE_INFO`); dựng lệnh bằng `ui/core/commands.py`, chạy script qua `ui/core/runner.py` với nhãn `commands.nhan_buoc(stage, luong)` — tiến trình con `python -X utf8` nhận `GTDD_DIA_BAN`, log stream, một việc một lúc cho cả ứng dụng: `commands.viec_thuoc(status)` nhận diện (luồng, bước) của việc đang chạy từ argv của runner (thay cách so nhãn), đang chạy bước của luồng kia → trang này hiện cảnh báo "Đang chạy <bước> — xem/dừng ở trang Chạy bước OCR/Excel" và nút Chạy khóa, khung kết quả lần chạy gần nhất chỉ hiện ở trang của luồng đó; Dừng = `taskkill /T`; khi chạy có thanh tiến độ i/N + ETA đọc từ log, xong có khung kết quả + nút Mở thư mục + "Tiếp theo" theo thanh bước của luồng (`commands.buoc_ke`; sau Bước 2 → "nhập cột vàng ở trang Sổ theo dõi rồi chạy Bước 3", sau Bước 3 → "Luồng Excel xong — đơn Word trong bieu_mau/", sau Bước 4 OCR mới → link Rà soát OCR (không hiện sau chế độ "Chỉ tạo lại bảng rà soát"), sau Bước 5 → "Xong — bàn giao (Hướng dẫn mục 7)"); log trong expander có lọc/tải, Lịch sử chạy từ `data/_he_thong/log_giao_dien` (Bước 0 ghi kèm luồng đọc từ tiêu đề log); `.streamlit/config.toml` đặt `toolbarMode = "minimal"` và theme), Rà soát OCR (chưa có phiên Bước 4 → "Chưa có phiên Bước 4 nào. Chạy Bước 4 ở trang Chạy bước OCR."; `ocr.review.read_review(full=True)` + `update_review` ghi theo ID dòng; khung ảnh `ui/core/image_viewer.py` nhúng mọi trang GCN/GT của dòng dạng JPEG cạnh dài 2200 px trong iframe (`ui/trang/nhung.py`: `st.iframe`, Streamlit cũ chưa có thì `components.html` — bản mới báo khấu hao `components.html` trên console), zoom/kéo/chuyển trang/toàn màn hình chạy ở trình duyệt không rerun, trạng thái nhớ qua sessionStorage; nút "Mở rộng" mở cùng khung trong `st.dialog`; chọn hai cấp Hồ sơ → Dòng người–thửa (`ra_soat.nhan_ho_so`), dòng hiện tại nhớ theo `_id` (`ui/core/ra_soat.py`) nên "Lưu và sang dòng kế" đúng cả khi dòng vừa lưu rời bộ lọc; phần đầu trang gọn một hàng, vấn đề dạng chip, nút **?** hướng dẫn (`ra_soat.HUONG_DAN_NGAN`); form cuộn riêng cao bằng khung ảnh; phím tắt Ctrl+Enter / Ctrl+Shift+Enter), Sổ theo dõi (chưa có sổ → "Chưa có sổ theo dõi. Chạy Bước 2 ở trang Chạy bước Excel."; `ui/core/tracker_io.py`: chỉ sửa cột vàng theo Mã tờ-thửa, giữ công thức/dropdown, sao lưu). `ui/core/nap_lai.py`: đầu mỗi lượt chạy so mtime module cục bộ (ui/ kể cả `ui/trang/`, scripts/), đổi thì gỡ khỏi `sys.modules` → sửa code chỉ cần F5. Lớp `ui/core/` thuần Python, test bằng pytest (`tests/test_ui_core.py`, `test_ra_soat_core.py`, `test_image_viewer.py`, `test_review_update.py`, `test_tracker_io.py`); trang Streamlit khói thử bằng `AppTest` (`tests/test_ui_pages.py`). Khóa API: không nhập trên giao diện; `config.load_local_secrets()` nạp `.secrets/khoa_api.env` khi khởi động, tiến trình con kế thừa `os.environ`, khóa không bao giờ vào tham số hay log.

### Bản đồ thửa đất (trang Bản đồ, hoặc `scripts/xuat_ban_do.py`)
```bash
python -X utf8 scripts/xuat_ban_do.py --dgn "data/<địa bàn>/dau_vao/ban_do/DC81.dgn" [--to 81] [--level "Level 10"]
```
Bản đồ địa chính .dgn (MicroStation V8, gCadas/Famis) không có thư viện Python đọc được → **MicroStation V8i cài trên máy chạy ngầm qua COM** (`scripts/ban_do/doc_dgn.py`, pywin32; đường dẫn tuyệt đối dạng 8.3 vì V8i không nhận thư mục có dấu lẫn đường dẫn tương đối). Mặc định ra key-in `export dxf` để MicroStation tự ghi DXF rồi đọc bằng ezdxf (nhanh ~50 lần so với hỏi từng phần tử qua COM: DC81 3 giây, file tổng 12 MB vài giây; `--cach com` là cách cũ dự phòng; VBA không nạp được qua COM). Dữ liệu thô lưu `data/<địa bàn>/ban_do/raw/<tờ>.raw.json` để chạy lại bằng `--tu-raw` không cần MicroStation. PID MicroStation ghi `data/<địa bàn>/ban_do/microstation.pid` để nút Hủy trên giao diện tắt được (không phải tiến trình con của runner). Ranh thửa trong DGN là các đoạn rời chia trên nhiều level tùy tờ (ranh thửa Level 10 + mép đường Level 14 + thủy hệ Level 22/23…, hay "Cr_ChuKyThinh" của ViwaTech): script bỏ lưới km và khung tờ (hình chữ nhật lớn), rồi **chọn level tham lam**: level đơn tốt nhất, lần lượt thêm level nào làm điểm tăng (điểm = số thửa duy nhất − 0,3 × đa giác không nhãn − thửa trùng số; `--level "A+B+C"` để ép). Kết quả 23/10: tờ 122 từ 54 % lên 97 % khớp sổ, tờ 123 từ 65 % lên 97 %. **Lỗi treo 24/10/2026**: tên DXF tạm lấy theo tên .dgn, file có dấu ("dc117 (đông ).dgn") qua key-in bị đổi tên nên Python chờ mãi tới hết 30 phút/file → `doc_dgn.ten_dxf_tam` chỉ dùng ASCII. Chạy hai giai đoạn: giai đoạn 1 đọc qua MicroStation, có `--phien-ms` phiên ngầm song song (mặc định `config.BAN_DO_PHIEN_MS` = 1 vì MicroStation V8i trên máy này là COM đơn thể hiện: DispatchEx thứ hai bám vào cửa sổ đang chạy, chỉ một ustation.exe — phiên không có tiến trình riêng (`PhienMicroStation.moi` False) tự rút lui không Quit, các phiên khởi động lần lượt; mỗi phiên một tiến trình con `_cong_nhan_ms` có MicroStation riêng, file chia vòng tròn, log gom theo file và in khi file xong dạng `[i/n] … — phiên k, N giây`; phiên không mở được MicroStation hoặc chết giữa chừng thì file của nó đọc tuần tự bằng một phiên trong tiến trình chính; raw còn mới hơn DGN vẫn dùng lại không cần MicroStation; đo 24/10/2026: mở file 0,7 s, xuất DXF 3,5 s, đọc DXF 0,8 s ≈ 5 s/file tuần tự), rồi giai đoạn 2 dựng thửa song song (`--song-song`, mặc định số nhân CPU − 1). `scripts/xuat_ban_do_ngam.py` (hoặc `xuat_ban_do_ngam.bat`) khởi chạy việc này như tiến trình ngầm tách rời (DETACHED_PROCESS, log `data/_he_thong/ban_do/xuat_<thời điểm>.log`, pid ở `dang_chay.pid`; `--trang-thai`, `--dung`) để sửa code / khởi động lại giao diện không làm gián đoạn. **File tổng** nhiều tờ (`Tong bd-bs 2020.dgn`): `scripts/ban_do/khung_to.py` tìm khung tờ (hình chữ nhật cỡ phổ biến nhất trên level có nhiều khung nhất, ở đây 700 m trên Level 63, bỏ khung ngoài 720 m / ô sơ đồ phân mảnh 360 m / khung nhóm 1 400 m) và tiêu đề "TỜ SỐ N" ngay dưới mép dưới (chữ sát mép trên/trái/phải là tờ tiếp biên), ghép một-một theo khoảng cách; mỗi tờ lấy đoạn trong khung nới 100 m, giữ thửa có tâm trong khung và gần tâm khung nhất (khung chồng nhau 200 m); ghi mỗi tờ một JSON như file riêng, bỏ qua tờ đã có từ file riêng (trừ `--ghi-de`). Số tờ trong file tổng trùng cách đánh số file DC (TỜ SỐ 81 = DC81) và có cả tờ 35, 36 của sổ theo dõi. `scripts/ban_do/hinh_hoc.py` nối giao chữ T chưa có đỉnh (≤ 5 cm), tỉa cạnh cụt rồi dựng đa giác bằng thuật toán mặt đồ thị phẳng. Đối chiếu 23/10/2026 với sổ theo dõi (nay trang đối chiếu với Bước 1): tờ 116/117/121/153 khớp ≥ 99 %, tờ 115/122/123 khớp 43–65 % vì nhiều vùng ranh trên DGN chưa khép kín (thửa trong sổ mà không thấy trên bản đồ liệt kê ở trang Bản đồ). Nhãn gom theo đa giác chứa nó và phân loại theo nội dung (`ban_do/nhan.py`, `ban_do/ghep.py`): số thửa (bỏ số trùng số tờ; nhiều hệ đánh số thì ưu tiên level chủ đạo, số còn lại vào `so_khac`), diện tích, loại đất (mã trong `land-classification-codes.json`), tên chủ, địa chỉ; chữ TCVN3 chuyển Unicode (chuỗi mập mờ như "Phè" theo đa số cùng level). Tọa độ VN-2000 (kinh tuyến trục `config.VN2000_KINH_TUYEN_TRUC`, Bắc Giang 107°) → WGS84 bằng pyproj. Kết quả `data/<địa bàn>/ban_do/<tờ>.json` kèm thống kê và cảnh báo từng thửa (không số, trùng số, nhiều số trong một thửa, diện tích nhãn lệch diện tích tính > 1 m² và > 1 % — thường do ranh chưa nối hoặc nhãn cũ chưa cập nhật). Số tờ mặc định là số đầu trong tên file (`dc85-4.dgn` → 85, các số khác ghi `to_ung_vien`); sai thì xuất lại với `--to`.

Trang **Bản đồ** (`ui/views/5_ban_do.py`, logic `ui/core/ban_do.py`). **Bộ bản đồ** (24/10/2026, người dùng có bản trước và sau quy hoạch): mỗi bộ một thư mục con `dau_vao/ban_do/<bộ>/*.dgn` và `ban_do/<bộ>/<tờ>.json` (`config.thu_muc_bo_ban_do`), cấu hình `ban_do/bo_ban_do.json` (`config.doc_bo_ban_do` suy thêm bộ từ thư mục có JSON; bộ chính thiếu → `sau_quy_hoach` nếu có, không thì bộ đầu). **Bộ chính** tô màu Bước 1, nhận cập nhật thực địa (CAP_NHAT_THUA.xlsx theo tờ-thửa của bộ chính — không thêm cột bộ), KML, đối chiếu; tạo bộ `sau_quy_hoach` thì tự thành bộ chính (`ban_do.tao_bo`), đổi được trên trang. **Bộ phụ** (một bộ được chọn khi có nhiều) chỉ vẽ viền màu của bộ, nét đứt dài, pane + renderer SVG riêng. `ban_do.ghep_hai_bo` ghép thửa hai bộ cùng tờ: cùng số thửa trước, không khớp thì theo vị trí (tâm thửa này trong đa giác thửa kia, `hinh_hoc`); gắn `doi_ung` {số thửa, cách, khác: loại đất / chủ / diện tích tính lệch > 1 m² và > 1 % / tâm dịch > 0,5 m}; `so_sanh_bo` → ba bảng (khác nhau, chỉ ở chính, chỉ ở phụ) + Excel. Trên bản đồ: nút **Lớp** (▣, phím L) có icon mắt bật/tắt từng bộ, số thửa bộ phụ, *Chỉ thửa khác nhau*, *Gạt so sánh* (W: thanh kéo tự viết bằng `clip-path` trên SVG từng renderer, trái bộ phụ phải bộ chính, nhãn ẩn theo bên; không dùng plugin). Thẻ thửa: khối DGN hai cột (bộ phụ | bộ chính), ô khác nền vàng, dòng đầu ghi cách ghép; bấm thửa bộ phụ đã ghép → chuyển sang thửa bộ chính, chưa ghép → thẻ "chỉ có ở bộ phụ" không có form. Ô *Tờ bản đồ* là hợp tờ mọi bộ (ghi `(chỉ <bộ>)` khi thiếu). Bố cục phẳng cũ (dgn/json ở gốc) → trang hiện nút chuyển vào bộ `truoc_quy_hoach` (`chuyen_cau_truc_du_lieu.chuyen_bo_ban_do_phang`, cũng có `--bo-ban-do`); `xuat_ban_do.py --bo <mã>`. Cache tờ trên trang khóa theo đường dẫn + mtime (không chỉ số tờ) để đổi địa bàn/bộ không lẫn. Khối **Bản đồ DGN của địa bàn** (cuối trang; lên đầu khi chưa có tờ): radio bộ đang thao tác, popover *Thêm bộ* (chỉ nhập TÊN + màu; mã thư mục tự sinh bằng `ban_do.ma_bo_tu_ten` = `config.chuan_hoa_ten`: bỏ dấu, chữ thường, `_`, trùng thêm `_2`; người dùng không quản lý mã — chốt 24/10/2026), *Bộ chính*, đổi tên/màu, *Xóa bộ* (không xóa bộ chính khi còn bộ khác); trên giao diện gọi việc này là **đọc** (không dùng chữ "xuất", người dùng chốt 24/10/2026: không có bản sao nào ghi đi nơi khác, chỉ sinh JSON tờ trong `ban_do/`). Tải .dgn lên (lưu vào `data/<địa bàn>/dau_vao/ban_do/`, chọn là đọc ngay qua `JobRunner`, nhãn việc `Đọc bản đồ`); bảng mọi file .dgn với trạng thái tính theo trường `nguon` trong JSON tờ (`ban_do.danh_sach_dgn`: Đã đọc kèm danh sách tờ và số thửa, Chưa đọc, Cần đọc lại khi file .dgn mới hơn `xuat_luc`, Lỗi; file tổng không có số trong tên vẫn nhận đúng 26 tờ — cách cũ suy số tờ từ tên file báo nhầm "chưa xuất"); chọn dòng (`st.dataframe` multi-row) rồi *Đọc lại N file đã chọn* hoặc *Xóa N file đã chọn* (popover xác nhận; `ban_do.xoa_dgn` bỏ .dgn + JSON + raw của các tờ, giữ CAP_NHAT_THUA.xlsx); *Đọc N file cần đọc*, *Đọc lại tất cả* (`--ghi-de --doc-lai`); tờ có JSON mà file nguồn không còn liệt kê là *không rõ nguồn*, xóa được (`xoa_to`). Khi đang đọc: thanh tiến độ theo giai đoạn (1/2 MicroStation đọc file i/n, 2/2 dựng thửa i/n kèm tờ vừa xong) từ `ban_do.tien_do_doc(log)`, tự làm mới 3 s, nút Hủy, log thu gọn. Bản đồ chỉ nhúng **tờ đang chọn** ở đầu trang (quyết định 24/10/2026: địa bàn có 137 tờ ≈ 38 000 thửa, nhúng cả thì mỗi lần Streamlit chạy lại — bấm thửa, lưu — mất nhiều giây và bản đồ biến mất; một tờ vài trăm thửa thì gần tức thì; đổi tờ là một lần chạy lại, khóa component theo tờ); tương tác còn lại chạy trong trình duyệt bằng JS (lớp `BanDoTuongTac`, một `MacroElement` của branca) nên đổi nền/màu không tải lại trang: góc trên-phải: ô tìm số thửa tròn kiểu kính mờ đứng riêng (placeholder + kính lúp bên trong; gõ số thửa hoặc `tờ_thửa` như `145_74` rồi Enter — khác tờ thì gửi `doi_to` về trang để mở tờ đó; viền đỏ + phóng tới) và nút tròn cài đặt riêng bật/tắt bảng nâng cao (mặc định ẩn) gồm màu trạng thái, chú giải, nhãn; nút lớp bản đồ góc trên-trái (dưới nút zoom) kiểu Google Maps mở hộp chọn nền kèm ảnh mẫu (tile mức 15 đúng khu vực); nút "?" góc dưới-phải mở bảng hướng dẫn hai cột (nút | phím tắt; một cột thì cao quá khung 720 px, mất phần đầu) (Space về tờ, T về thửa, F toàn màn hình, P bảng thửa, / tìm, B nền, M màu, N số thửa, H tên chủ, U chỉ thửa chưa cập nhật, S cài đặt, Esc đóng; chỉ khi không gõ trong ô nhập — iframe nghe thêm keydown của trang cha ở pha capture (`window.parent.__gtddPhimBanDo`, vẽ lại iframe thì thay, iframe bị gỡ thì tự gỡ), ô chọn đang đóng không tính là đang gõ, nên vừa chọn tờ ở ô chọn rồi bấm F vẫn chạy, không cần bấm vào bản đồ trước) — nền (vệ tinh/đường phố Google qua địa chỉ tile không chính thức — trái điều khoản Google, có thể bị chặn, người dùng chọn 23/10/2026 chỉ dùng nội bộ; Esri; OpenStreetMap; trắng; nền cần internet, thửa vẫn vẽ khi offline), màu trạng thái (tô trong / viền / tắt) với chú giải đếm theo tờ, bấm từng chip để ẩn/hiện trạng thái đó, bật tắt nhãn số thửa và tên chủ; nút biểu tượng SVG dưới nút zoom: toàn màn hình giả — iframe bản đồ phủ cửa sổ 70 % và cột phải ghim 30 % (không dùng Fullscreen API vì đổi tờ vẽ lại iframe là mất; trạng thái `CAI.full`/`CAI.cot` trong localStorage), phím P hoặc nút *Bảng thửa* ẩn/hiện cột phải, về trọn tờ, về thửa vừa bấm (bấm chỗ trống thì thửa gần nhất); góc bản đồ chỉ thước mét, không ghi nguồn (người dùng chốt). Lựa chọn và khung nhìn lưu `localStorage` của iframe nên khi Streamlit vẽ lại bản đồ (mỗi lần bấm thửa) vẫn giữ nguyên; streamlit-folium gắn sự kiện bấm vào lớp có mặt lúc khởi tạo nên lớp thửa tạo bằng JS vẫn báo `last_active_drawing` về trang. **Nguồn dữ liệu là Bước 1, không cần Bước 2/3** (quyết định 24/10/2026: Bước 2, 3 về sau là tùy chọn): phiên lấy theo **Tổ dân phố** ở thanh bên — `paths.list_tdp` gom phiên theo TDP (không phân biệt hoa/thường), phiên Bước 1 chạy gần nhất (mtime `PHAN_LOAI_DAT.xlsx`, không phải mtime thư mục phiên vì lưu rà soát/Bước 4-5 cũng đổi nó), `ban_do.nap_gd1_theo_tdp` gộp mọi TDP; `nap_gd1` đọc các sheet thửa của `PHAN_LOAI_DAT.xlsx` (header hai dòng) và gắn lý do từ sheet *Cần rà soát*; thửa tô màu theo sheet nguồn ghép bằng `Mã tờ-thửa` (Đã xác minh / Có chủ / Chưa có chủ / Đất UBND / Cần rà soát / Khác / Không có trong Bước 1). **Cập nhật từ thực địa ngay trên bản đồ**: bố cục hai cột, bản đồ trái; cột phải có khối **Cần quy chủ** (ô Tờ → ô Thửa, chỉ thửa trong phạm vi TDP, chỉ mở được thửa có trên bản vẽ; giá trị cũ của trình duyệt không còn trong danh sách thì bỏ qua) và thẻ thửa khi bấm thửa (thông tin Bước 1, thông tin DGN, ô cập nhật: chủ sử dụng xác minh, xác minh chủ, tình trạng cấp GCN, số điện thoại, ghi chú — **tự lưu khi đổi giá trị** (rời ô nhập / chọn xong), không có nút Lưu (người dùng chốt 24/10/2026); key widget gồm địa bàn + TDP + thửa + mtime file cập nhật và so sánh sau khi chuẩn hóa như lúc ghi — đổi địa bàn/TDP hay lưu xong là ô tạo lại từ giá trị gốc, không tự ghi dữ liệu cũ, không lặp lưu; giá trị sai danh mục hoặc "Đã xác minh" mà trống chủ thì báo đỏ và chưa ghi; dropdown dùng danh mục của `2_gcn_tracker.py` để sau này khớp sổ); ghi vào `data/<địa bàn>/ban_do/CAP_NHAT_THUA.xlsx` (file riêng theo địa bàn, khóa Mã tờ-thửa, ghi lại cả file nhỏ, sao lưu `ban_do/sao_luu/`, không bị Bước 1 chạy lại ghi đè; Bước 2 có thể đọc thêm về sau), thửa đã cập nhật viền nét đứt, "Xác minh chủ = Đã xác minh" phủ trạng thái; thẻ giữ nguyên thửa sau khi lưu (trang vẽ lại) nhờ `session_state`; bảng cài đặt có ô *Chỉ thửa chưa cập nhật* (phím U). Phần dưới của tờ đang chọn: thông tin xuất, tải KML (Google Earth), bảng đối chiếu bản đồ ↔ Bước 1 (trên bản đồ mà không có trong Bước 1, trong Bước 1 mà không thấy trên bản đồ, lệch loại đất/diện tích; cột Đã cập nhật) tải được Excel; khối tải/xuất DGN chuyển xuống cuối trang (lên đầu khi chưa có tờ). Vẽ bằng folium + streamlit-folium (pydeck không có nền vệ tinh miễn phí).

### Tình trạng toàn trình (bất kỳ lúc nào)
```bash
python -X utf8 scripts/tinh_trang.py
```
Đọc kết quả đã có (không OCR, không gọi dịch vụ ngoài) và in bảng theo từng bước: trạng thái, số liệu, **còn thiếu theo trường** (sổ theo dõi trống cột nào, bảng rà soát còn bao nhiêu dòng Chưa kiểm / thiếu C/D/I/J), báo cáo đạt hay chưa, và **bước tiếp theo kèm lệnh**. Ghi `data/_he_thong/tinh_trang/TINH_TRANG_<ngày_giờ>.md`; `--khong-ghi` để chỉ in.

### Kho dữ liệu chung trên Google Drive (đang xây)
Kế hoạch duyệt 26/10/2026: mọi địa bàn chung một kho Drive (`<tinh>/<phuong>/` như `data/`), **một Gmail kho sở hữu mọi file**, mỗi người đăng nhập app bằng **Gmail của mình** (lịch sử Drive/Sheets ghi đúng người làm), file người dùng tạo tự chuyển sở hữu về kho, Google Sheets cho mọi bảng, nhiều máy cùng một phiên, máy xóa bản tạm sau khi đẩy và kiểm. Đến nay xong phần mã của giai đoạn 1 (nền kho, kiểm với Drive giả): **chưa bước nào đọc/ghi Drive**, `data/` vẫn là nơi làm việc, `KHO_BACKEND` mặc định `local`.

Chuẩn bị (quản trị viên, làm tay một lần): tạo Gmail kho riêng (bật xác minh 2 bước, không dùng Gmail/Photos trên tài khoản này vì chung dung lượng); Google Cloud project dưới tài khoản đó → bật **Google Drive API** và **Google Sheets API** → màn hình đồng ý *External*, **Publish app → In production** (để *Testing* thì đăng nhập hết hạn sau 7 ngày) → tạo OAuth client loại **Desktop app** → tải JSON về `.secrets/google_client.json` của từng máy; tạo thư mục gốc `GTDD` trong Drive của tài khoản kho; thêm vào `.secrets/khoa_api.env`: `GTDD_KHO_EMAIL=<gmail kho>`, `GTDD_KHO_GOC_ID=<ID thư mục GTDD>`, tùy chọn `GTDD_KHO_TAM=<vùng tạm, mặc định C:\GTDD_TAM>`, `KHO_BACKEND=local|drive` (tên biến ở `config.KHO_*`; không có `KHO_BACKEND` thì đọc `data/cau_hinh.json["kho"]`, mặc định `local`).
```bash
python -X utf8 scripts/kho_dang_nhap.py --kho                           # máy quản trị: tài khoản kho (phải đúng GTDD_KHO_EMAIL)
python -X utf8 scripts/kho_chia_se.py --tao bac_ninh/viet_yen           # tạo thư mục địa bàn (cả _he_thong, templates, chuan)
python -X utf8 scripts/kho_chia_se.py --cap bac_ninh/viet_yen ten@gmail.com            # quyền sửa (--vai reader: chỉ xem)
python -X utf8 scripts/kho_chia_se.py --cap _he_thong ten@gmail.com                    # khóa, nhật ký, số liệu dung lượng
python -X utf8 scripts/kho_chia_se.py --liet-ke bac_ninh/viet_yen       # ai có quyền; --thu <thư mục> <gmail>: bỏ quyền
python -X utf8 scripts/kho_nhan_so_huu.py                               # máy quản trị: nhận file người trong nhóm đề nghị + ghi dung lượng kho
python -X utf8 scripts/kho_dang_nhap.py                                 # mỗi người, mỗi máy: đăng nhập Gmail CỦA MÌNH (mở trình duyệt)
python -X utf8 scripts/kho_dang_nhap.py --trang-thai                    # như mục [0] của Bước 0; --dang-xuat / --thu-hoi
```
- **Đăng nhập** (`kho/xac_thuc.py`): OAuth Desktop 127.0.0.1 + PKCE, phạm vi `drive` + `spreadsheets`. Lần đầu Google hiện "chưa xác minh ứng dụng này" (app riêng của nhóm): *Nâng cao → Đi tới ứng dụng*. Token mã hóa DPAPI trong `.secrets/google_token_nguoi.dpapi` (người làm) / `google_token_kho.dpapi` (chỉ máy quản trị) — chỉ đúng máy và tài khoản Windows giải mã được, không qua biến môi trường/tham số/log. Đăng nhập tài khoản kho ở vai người (không `--kho`) bị từ chối; `--kho` mà chọn nhầm tài khoản thì không lưu token.
- **Chia sẻ theo địa bàn** (`kho/chia_se.py`, `kho_chia_se.py`): người trong nhóm chỉ được chia thư mục địa bàn và thư mục dùng chung, không thấy gốc lẫn thư mục tỉnh, nên các thư mục đó mang thuộc tính điểm vào `gv` (đường dẫn logic; địa bàn thêm `gl=dia_ban`) và được tìm thẳng bằng thuộc tính. Thư mục tạo tay trên web thiếu thuộc tính → chạy `--tao` lên nó. Không chia cả gốc, không có chia sẻ công khai, thư mục đã chia tắt quyền chia sẻ lại (`writersCanShare=false`).
- **Lớp `Kho`** (`kho/kho.py`): đọc/ghi/liệt kê/di chuyển/sao chép/bỏ vào thùng rác theo đường dẫn logic như dưới `data/` (`Kho.tai_len(nguon, p, kieu=SHEET)` → Drive chuyển xlsx thành Google Sheet tên không đuôi `.xlsx`, tải về thì xuất lại xlsx). Mỗi file mang thuộc tính `gp` = 32 hex sha256 của **tên** logic (không phải cả đường dẫn, nên di chuyển cả thư mục — `_cu_<ts>/` — không phải sửa file con), `gn` tên logic, `gd` mã phiên, `gm/gj/gt` máy/job/giờ ghi; file tải thẳng trên web (không thuộc tính) nhận theo tên. Trùng tên (máy khác tạo đua) → bản tạo sớm nhất thắng, bản thừa ghi `Kho.trung`, không tự xóa; tạo thư mục bằng ID dựng sẵn, chờ chỉ mục rồi kiểm lại, thua thì bỏ thư mục rỗng của mình. `neu_phien_ban` chặn ghi đè khi Drive đã đổi (kiểm-rồi-làm, không nguyên tử — khóa thuê ở giai đoạn 2). File nhị phân kiểm sha256 ngay khi Drive nhận.
- **Chuyển sở hữu** (`kho/so_huu.py`): trong My Drive của Gmail cá nhân, file người được chia sẻ **tạo** thuộc người đó và trừ dung lượng của họ; `de_nghi_chuyen` (app người tạo, sau mỗi lần đẩy — nối ở giai đoạn 2) đặt kho làm chủ đề nghị (`pendingOwner`), `kho_nhan_so_huu.py` (token kho) nhận; file chưa ai đề nghị được liệt kê (`--chi-xem`), kho không tự lấy được. Sau khi nhận, người làm vẫn sửa được nội dung nhưng chỉ kho bỏ được vào thùng rác.
- **Dung lượng** (`kho/dung_luong.py`): kho cảnh báo ≥ 80 %, chặn ≥ 95 %; Gmail từng người nên còn ≥ 2 GB (file chờ kho nhận). Người trong nhóm không đọc được dung lượng tài khoản kho nên `kho_nhan_so_huu.py` ghi `_he_thong/dung_luong.json`; bản ghi cũ hơn 1 giờ → Bước 0 báo việc nền có thể đã dừng.
- **Bước 0 mục `[0]`** (`kho/kiem_tra.py`, chỉ khi `KHO_BACKEND=drive` hoặc máy đã đăng nhập): client OAuth, `GTDD_KHO_EMAIL`, đăng nhập đúng Gmail (✗ nếu là tài khoản kho), dung lượng của mình và của kho, được chia sẻ địa bàn nào / địa bàn đang chọn sửa được không, đồng hồ lệch giờ Drive ≤ 30 s, file của mình chờ kho nhận (⚠ quá 24 giờ), thư mục địa bàn chia sẻ công khai (✗), vùng tạm không dấu và ổ còn ≥ 10 GB. Ở chế độ `drive` chưa đăng nhập / lỗi kết nối là ✗ chặn; ở `local` chỉ ⚠.
- **Gọi Drive** (`kho/drive_rest.py`): REST v3 trên `AuthorizedSession`; thử lại 429/5xx/403 giới hạn tốc độ ≤ 8 lần, chờ ≤ 64 s theo `Retry-After`; file ≤ 5 MB tải một lần, lớn hơn tải nối tiếp khối 8 MiB, đứt mạng thì hỏi Drive đã nhận tới đâu, phiên hết hạn thì làm lại; tải về qua `.part` xin tiếp bằng `Range`, lệch sha256 thì bỏ; **không có lệnh xóa vĩnh viễn** (DELETE chỉ cho bỏ quyền chia sẻ), chỉ `vao_thung_rac`.
- **Drive giả** (`kho/kho_gia.py`, cùng tên hàm với `drive_rest`): tên trùng, version tăng, chủ sở hữu = người tạo và chịu dung lượng, quyền thừa kế từ thư mục cha, chỉ chủ bỏ được vào thùng rác, chuyển sở hữu hai bước, Sheet chỉ xuất được. Chưa kiểm trên Drive thật (spike F-13 editor di chuyển file người khác, F-14 luồng `pendingOwner` — `MayChuGia.editor_di_chuyen` để giả lập kết quả). Test: `tests/test_kho_nen.py` (phiên HTTP giả), `tests/test_kho.py` (Drive giả, Bước 0 `[0]`); `conftest.py` cho mọi test chạy chế độ `local`, không thấy token thật.

### Bước 1 — gộp, lọc, phân loại
```bash
python -X utf8 scripts/1_process_land_data.py --moi "data/<địa bàn>/dau_vao/excel/<TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<TDP cũ>.xlsx" --da-xu-ly "data/<địa bàn>/dau_vao/excel/<tổng hợp đã xử lý>.xlsx" --dot <mã phiên> --tdp "<tên tổ dân phố>"
```
Tham số: `--moi` bắt buộc (ưu tiên khi trùng khóa); `--cu`, `--da-xu-ly` tùy chọn (bỏ thì bỏ qua bước gộp / lọc đã xử lý, có cảnh báo); `--da-xu-ly-sheet` (mặc định `BIEU 01`); `--out-dir`, `--log-dir`. **Không có đường dẫn mặc định** — mỗi tổ truyền bộ file của mình.

Kết quả `data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx`: `TỔNG HỢP`, `Đất ở - Có chủ`, `Đất ở - Chưa có chủ`, `NN - Có chủ`, `NN - Chưa có chủ`, `Đất UBND` (tách riêng), `Đất khác`, `Cần rà soát`, `Khác biệt trùng khóa`, `Đã xử lý - loại`. Log: `data/<địa bàn>/dot/<mã phiên>/phan_loai/phan_loai.json`. Số in ra là số thửa (không tính 2 dòng tiêu đề).

Quy tắc đã chốt: khóa chuẩn hóa `47` = `47.0` = `'047'`; có chủ / UBND xét theo cột **Tên chủ** (tổ ghi) trước, trống hoặc không có cột thì theo **Thông tin chủ** (BĐĐC), cả hai cột giữ trong kết quả và sổ theo dõi; sheet tổng không có cột "Đã thu hồi" thì ghép cờ từ sheet con cùng file theo khóa; đối chiếu đã xử lý theo cột *Số hiệu tờ / Số thứ tự thửa trên bản đồ địa chính*; mã ghép (`ODT+CLN`) phân loại theo mã đầu và đưa vào `Cần rà soát`. Excel đọc bằng openpyxl; `.xls/.ods` hoặc `.xlsx` có công thức chưa lưu giá trị được LibreOffice chuyển/tính lại vào thư mục tạm (file gốc không đổi; log ghi `doc_bang`).

### Bước 2 — sổ theo dõi
```bash
python -X utf8 scripts/2_gcn_tracker.py --input "data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx"
```
Tạo/cập nhật `data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx` (sheet `THEO DÕI`, `Xung đột nguồn`, `HƯỚNG DẪN`). Cột xanh A–M từ Bước 1 (gồm TDP, Tên chủ, Thông tin chủ); cột vàng N–AI nhập tay với dropdown; cột `Kiểm tra` là công thức cảnh báo. Chạy lại: giữ mọi dòng cũ, thêm thửa mới theo khóa, thửa biến mất/đổi nguồn ghi `Xung đột nguồn` — mỗi lần chạy là một phiên (một TDP) nên dòng thuộc TDP khác không bị coi là mất nguồn; dòng cũ chưa có TDP được điền từ nguồn; sao lưu ở `data/<địa bàn>/theo_doi/sao_luu/`.

### Bước 3 — đơn Word
```bash
python -X utf8 scripts/3_generate_forms.py --dot <mã phiên>
```
Điều kiện: Xác minh chủ = Đã xác minh, Tình trạng cấp GCN = Chưa cấp, Đồng sử dụng = Không, đủ chủ/CCCD/địa chỉ/tờ/thửa/diện tích/địa chỉ thửa/mã loại đất; đất ở phải là `ONT`/`ODT`, mục đích in `Đất ở (<mã>)`. Nông nghiệp gom theo số CCCD: một thửa → mẫu đơn thửa, nhiều thửa → mẫu nhiều thửa. Địa danh dòng ký `{{DIA_DANH}}` = `config.DIA_DANH_KY` ("Việt Yên"); (bản mẫu gốc trước khi thêm placeholder không còn sao lưu riêng sau khi dọn dữ liệu 24/10/2026). Không tự điền thời điểm/nguồn gốc/thời hạn. Lý do chưa tạo: `data/<địa bàn>/dot/<mã phiên>/bieu_mau/LY_DO_CHUA_TAO_<mã phiên>.xlsx`.

### Bước 4 — tiếp nhận và OCR
```bash
python -X utf8 scripts/4_ocr_processor.py --source "data/<địa bàn>/dau_vao/ho_so_quet/" --dot <mã phiên> --engine llm --workers 4
```
- `--source`: ZIP hoặc thư mục; trong thư mục PDF rời xử lý trước rồi tới từng ZIP (ZIP có đường dẫn tuyệt đối, `..`, symlink, zip bomb bị từ chối). `--dot` phải mới, hoặc `--ghi-de` (giao diện: *Ép chạy lại*): kết quả OCR cũ của phiên (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/) được chuyển vào `dot/<mã>/_cu_<thời gian>/` sau khi nguồn đã kiểm tra, không xóa. `--chi-tao-ra-soat` chỉ dựng `tong_ket.json` (thiếu do OCR ngắt) khi mọi hồ sơ trong manifest đã có JSON.
- Tên file: chuẩn `<Mã>-GCN.pdf` / `<Mã>-GT.pdf`; nhận cả `-`, `_`, khoảng trắng trước loại và hậu tố sau loại (`AN 708549-GCN_1.pdf`, `BB 144820-GCN thửa 221_1.pdf`, `BO130820 GT.pdf`) kèm cảnh báo; sai loại (`-GTN`, `-CT`) bị bỏ qua. PDF có thể nằm trong thư mục con theo hồ sơ (`<Mã>/`, do Bước 0 `--sap-xep` tạo); mã hồ sơ luôn lấy theo tên file, file nằm trong thư mục hồ sơ khác mã thì ghi cảnh báo trong manifest.
- `--engine llm` (mặc định, giao diện không còn ô chọn engine): mỗi trang gửi tới `config.LLM_PROVIDERS` (chỉ một mục `combo-9router`, model `bat-lin`); 429/5xx ngủ 5 s rồi 15 s thử lại, hết giờ/lỗi mạng thử lại một lần với ảnh nhỏ, vẫn lỗi → trang ghi "chưa OCR". `--engine tesseract` (chỉ khi bật lại `TESSERACT_ENABLED`): GCN đọc hai lượt (`vie` + `vie+eng` bù số), CCCD `vie+eng` + đọc lại dòng tên bằng `vie`.
- `--workers N`: mỗi hồ sơ một tiến trình (giao diện mặc định = số nhân CPU, 16 trên máy hiện tại); trong một file, `config.LLM_PAGE_WORKERS` (mặc định 4) trang được gửi LLM cùng lúc, nên số yêu cầu đồng thời tới 9router = workers × LLM_PAGE_WORKERS — giảm nếu 9router báo 429. Ảnh trang render tối đa `extract.MAX_RENDER_SIDE` (3600 px) để PDF CamScanner khổ lớn không ngốn RAM.
- **Tesseract đang tắt** (`config.TESSERACT_ENABLED = False`, quyết định 22/10/2026): không dự phòng, không dò hướng bằng Tesseract; `--engine tesseract` bị từ chối. Trang LLM không đọc được ghi `status = loi`, mọi dòng của hồ sơ phân loại **"Chưa OCR xong"** kèm ghi chú trang/lý do, log in dòng đỏ `✗ … chưa OCR`, `tong_ket.json` có `trang_chua_ocr` → chạy lại hồ sơ đó với mã phiên mới. Mã Tesseract giữ nguyên để bật lại sau.
- **Tự xoay trang trước khi gửi LLM** (`config.LLM_AUTO_ROTATE`, `ROTATE_DETECT = 'llm'`): gửi ảnh nhỏ 600 px hỏi model "chữ đang nằm hướng nào" (một gọi nhỏ ~6 s/trang, chạy song song), xoay theo góc trả lời; `'tesseract'` (chỉ khi bật Tesseract) hoặc `'off'`. Góc lưu ở `pages[].rotation`, màn Rà soát mở ảnh theo góc đó. Lý do: phiên 22/10/2026 cho thấy model bịa tên/ngày/số ở đúng các trang quét xoay ngang; sau khi xoay, phiên `dot_2026-10-22-2` hết bịa.
- **Hết giờ không treo**: `config.LLM_TIMEOUT = 75` s một yêu cầu; hết giờ/lỗi mạng thử lại đúng một lần ngay với ảnh nhỏ hơn (`LLM_RETRY_MAX_SIDE`), rồi chuyển nhà cung cấp/ghi "chưa OCR" (trước đây 3 × 180 s + ngủ = 9,5 phút cho một trang). Log in thời gian từng trang (`· <file> trang n: 9,8s …`), hồ sơ nào xong in trước (`as_completed`).
- **Đọc lại dòng viết tay** (`config.LLM_DOC_LAI_VIET_TAY`): trang GCN có dòng ngày ký / số vào sổ được gọi thêm một lượt với câu lệnh chỉ chép hai dòng đó từng ký tự (`llm_ocr.PROMPT_VIET_TAY`). Khác lượt đọc cả trang → lấy lượt đọc lại, hạ độ tin cậy để ô D/E **tô vàng** và ghi chú "hai lượt đọc khác nhau (… / …)" cho người kiểm (`extract._apply_focus`). Lưu ở `pages[].text_focus`, `--phan-tich-lai` dùng lại được.
- **Chấm điểm OCR theo bộ chuẩn**: `python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-ra-soat <ra_soat đã kiểm>.xlsx` (hoặc `--tao-chuan-tu-dot <mã phiên>` làm bộ chuẩn tạm) rồi `--dot <mã phiên>` → % ô đúng theo từng trường C/D/E/T/U/Z/AA/AE/AF/H/J/K/L, danh sách sai lệch, người thiếu/thừa; ghi `data/<địa bàn>/dot/<mã phiên>/danh_gia/<mã phiên>.md`; chỉ chạy bằng dòng lệnh, giao diện không có chế độ chấm điểm. **Quy ước**: mỗi lần đổi combo trong 9router, prompt hay quy tắc đọc → chạy lại bộ thử (6 hồ sơ, mã phiên mới) → chấm → chỉ dùng cho phiên lớn khi điểm không giảm; chỉ đổi quy tắc thì `--phan-tich-lai` rồi chấm, không OCR lại. Tiến trình 22/10 trên 6 hồ sơ thật (combo `bat-lin`): 70/80 ô → sau tự xoay trang 74/80 → sau quy tắc ngày chấm, biến động không ngày, tên gần giống, số phát hành chuẩn hóa 78/80 trên phiên dot_2026-10-22-3, 10 dòng đúng 10 người (chỉ còn 2 ngày viết tay chờ lượt đọc lại).
- **Quy tắc đọc thêm 22/10**: ngày ký trên dòng chấm (`Ngày .. 28. . tháng . . 10. năm .. 20 03`); phần biến động không có dòng ngày vẫn tách từng câu chuyển quyền (tặng cho / để thừa kế cho / thành tài sản riêng của) → người nhận của câu cuối là chủ hiện tại, chủ cũ không lập dòng; tên GT ↔ GCN lệch một ký tự (Võ/Vũ) vẫn ghép, ghi chú xem ảnh (`validate._names_close`); năm sinh/số giấy tờ của một chủ chỉ lấy tới chủ kế tiếp; sơ đồ thửa (mục III) lệch số thửa/diện tích với mục II → ghi chú. `--phan-tich-lai`: phân tích lại từ text đã lưu sau khi sửa quy tắc, không OCR lại. `--chi-tao-ra-soat`: tạo lại bảng rà soát từ JSON.
- **Địa chỉ thửa 2 cấp và mã xã (chốt 23/10/2026, `ocr/dia_chi.py`)**: cột X lấy dòng "Địa chỉ thửa đất" trên GCN (không lấy "Địa chỉ thường trú" của chủ), bỏ nhãn và ghi chú trong ngoặc, rồi chuyển `<thôn/xứ đồng>, <TDP>, <xã/thị trấn>, <huyện>, tỉnh Bắc Giang` → `<thôn/xứ đồng giữ nguyên>, <TDP sau sáp nhập>, <Phường sau sáp nhập>, TP. Bắc Ninh` theo hai bảng tra trong `data/templates/reference/` (TDP trùng tên phân biệt theo xã cũ); cột B = mã ĐVHC của phường đó. Mẫu 2003 không có dòng địa chỉ: ghép dòng thôn in rời + "Tại: <thị trấn>" + huyện/tỉnh (`extract._dia_chi_2003`, cờ `suy_ra`, ghi chú để người kiểm xem lại ảnh). Không nhận ra TDP/xã hoặc tên ứng với nhiều phường (Quảng Minh) → giữ địa chỉ gốc, B trống, ghi lý do và đưa vào Xem lại thông tin. **V/W (tờ/thửa BĐĐC)**: V = T + 100 nếu T < 55, ngược lại V = T; W = U — tính ở Bước 4 và tính lại ở Bước 5 khi ô trống (người kiểm điền tay thì giữ).
- Kết quả `data/<địa bàn>/dot/<mã phiên>/`: `ho_so/<Mã>/` (bản sao PDF của hồ sơ, ảnh trang `<stem>_p<n>.png`, `<Mã>.json` có text OCR từng trang và mọi trường kèm nguồn; file tên sai ở `ho_so/_bo_qua/`), `manifest.json`, **`ra_soat.xlsx`**, `tong_ket.json` (số trang theo engine, thời gian). Nguồn là thư mục thì PDF rời được xếp vào `<Mã>/` ngay trong nguồn trước (`ingest.sap_xep_cay`, tắt bằng `--khong-sap-xep`).
- **Màu hàng trong `ra_soat.xlsx`** (`review.muc_canh_bao`, ưu tiên đỏ > xanh > vàng, chốt 22/10/2026): **đỏ** = hồ sơ thiếu GCN/GT, trang chưa OCR xong, người không có thẻ GT, thẻ không đọc được số, hoặc quét được mà không ra thông tin (trống cả C/T/U hoặc cả H/I/J); **xanh lục** = GCN/GT không khớp (tên lệch, số giấy tờ cùng loại khác nhau — CMND 9 số ↔ CCCD 12 số không tính) hoặc có chuyển nhượng / thừa kế / tặng cho; **vàng nhạt** = thiếu một trường quan trọng (C/D/H/I/J/T/U/AA), ô độ tin cậy thấp, hoặc ghi chú đọc mờ / viết tay. Ô vàng đậm (trống/mờ) vẫn giữ trên nền màu hàng.

Quy tắc trích GCN đã chốt theo dữ liệu thật: mẫu 2024 "Loại đất: <loại 1> <DT1>; <loại 2> <DT2>" → Z/AA và AE/AF; "Thửa đất được tách ra từ thửa …" là thửa gốc, không sinh dòng; số GCN / số vào sổ trong ghi chú "cấp đổi từ…", "GCN số …" là của giấy cũ, không điền C/E; số vào sổ viết tay đè dòng chấm ("CN. 1929") đọc thành `CN 1929`, chuỗi toàn số không dùng; biến động đính chính số giấy tờ gắn cho chủ cùng tên để khớp thẻ; chủ cùng tên ở trang cấp và biến động mà số khác → dùng trang cấp, cảnh báo; thẻ có số lệch 1 chữ số so với chủ GCN chỉ gợi ý.

### Bước 5 — báo cáo Excel
```bash
python -X utf8 scripts/5_export_ocr_report.py --dot <mã phiên>
```
Tham số: `--ra-soat <file>` (mặc định `ra_soat.xlsx` của phiên), `--template`, `--out-dir`, `--tach-chua-dat`. Dòng đạt chuẩn = Đã kiểm và đủ C/D/I/J; mặc định còn dòng chưa đạt thì dừng, không tạo file; với `--tach-chua-dat` dòng đạt chuẩn vào Data gốc, dòng chưa đạt (chưa kiểm / thiếu C/D/I/J) sang sheet `Chưa đạt chuẩn` (cùng cột Data gốc + cột lý do), không có trong Data gốc và DoiChieu.

Giá trị trong bảng rà soát là giá trị nhập; dòng `Loại bỏ` không vào báo cáo (liệt kê ở DoiChieu, STT trống); ô người kiểm sửa ghi `cũ → mới` cùng ghi chú vào DoiChieu. Cổng kiểm mẫu: 6 sheet, header, vị trí cột B/C/D/I/J, công thức dòng 4. Báo cáo `data/<địa bàn>/dot/<mã phiên>/bao_cao/BaoCao_ThuThap_OCR_<ngày>_<giờ>.xlsx` (mỗi lần xuất một file mới, ví dụ `BaoCao_ThuThap_OCR_24-10-2026_14h05.xlsx`; chỉ trùng khi xuất hai lần trong cùng phút → báo "Đã có báo cáo …; không ghi đè") giữ CachNhap, danh mục, dropdown (mở rộng tới dòng cuối), viền, font Times New Roman 12; cột B = mã ĐVHC cấp xã theo phường sau sáp nhập (text, giữ 0 đầu, ví dụ `07777`; trống khi chưa tra được); CCCD/mã text giữ 0 đầu; ngày đầy đủ là ngày Excel `dd/mm/yyyy`. Sheet **Xem lại thông tin** (tô vàng, lý do ghi ở DoiChieu) nhận dòng thiếu C/D/I/J, thiếu địa chỉ thửa hoặc chưa chuyển được 2 cấp, và bộ loại đất–diện tích (Z/AA, AE/AF, AJ/AK) chỉ có một bên (`validate.ly_do_xem_lai`); còn lại vào Đã quét hoàn chỉnh. Sau khi ghi, tính lại trên bản sao bằng LibreOffice, kiểm `#REF!/#VALUE!/#NAME?`, Y = AA+AF+AK, AX theo C, AZ = I, BG theo ngày cấp, Data gốc = hoàn chỉnh + xem lại, B là text toàn số → `data/<địa bàn>/dot/<mã phiên>/log/<tên báo cáo>_kiem.json` (mỗi báo cáo một file; báo cáo xuất trước 24/10/2026 dùng chung `kiem_bao_cao.json`).

---

## 6. Rà soát kết quả OCR (bắt buộc trước Bước 5)

Xem HUONG_DAN_SU_DUNG.md mục 5 (bước 5). Tóm tắt: nhìn màu hàng (đỏ: thiếu tài liệu, xanh: không khớp / chuyển quyền, vàng: thiếu hoặc mờ) rồi sửa trực tiếp cột dữ liệu trong `ra_soat.xlsx` theo ảnh trong `ho_so/<Mã>/` (hoặc trang Rà soát OCR); đặt `Đã kiểm`/`Loại bỏ` từng dòng; thêm dòng mới (ID trống) cho người/thửa máy không ra; ngày `dd/mm/yyyy`, CCCD dạng chữ; không sửa cột xanh. Mã đất cũ không tự đổi; GCN mất không coi là chưa cấp (theo dõi ở Bước 2).

---

## 7. Lỗi thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| `thiếu cột bắt buộc` (Bước 0/1) | Tên cột khác chuẩn. Bộ đọc tự tìm dòng tên cột trong 30 dòng đầu (có dòng tiêu đề phía trên cũng được) và bỏ qua xuống dòng, khoảng trắng thừa, cách gõ dấu; Bước 0 in `cột đọc được: […]` và `tên cột ở dòng N` để so với danh sách cột trong `data/<địa bàn>/dau_vao/excel/README.md` |
| `KHÔNG tìm thấy cột "Đã thu hồi"` | Không có ở sheet nào → chưa lọc thu hồi, xử lý tay |
| `Đã có kết quả OCR cho phiên …` | Cùng mã phiên đã OCR: tích "Ép chạy lại" (`--ghi-de`: chuyển `ho_so/`, `ra_soat*.xlsx`, `log/`… vào `_cu_<thời gian>/`, không xóa; giữ `phan_loai/`, `bieu_mau/`) hoặc dùng mã phiên mới |
| `Không suy được tên tổ dân phố` (Bước 1) | Thêm `--tdp "<tên>"`; trên giao diện phải chọn hoặc gõ TDP trước khi Chạy |
| `--moi: bắt buộc cho luồng Excel` (Bước 0) | Chạy `0_kiem_tra.py --luong excel` mà không có `--moi`; trên giao diện: chưa chọn *File TDP mới* ở Bước 0 trang Chạy bước Excel (nút Chạy vẫn bấm được, có cảnh báo vàng) — chọn file rồi chạy lại |
| `--incoming: bắt buộc cho luồng hồ sơ quét` (Bước 0) | Chạy `--luong ocr` mà không có `--incoming`; trên giao diện: chưa chọn *Hồ sơ quét định OCR* ở Bước 0 trang Chạy bước OCR — chọn thư mục bộ hoặc ZIP rồi chạy lại |
| `--engine llm nhưng không có khóa` | Đặt `NINE_ROUTER_API_KEY` (`setx` hoặc file `.secrets/khoa_api.env`) và mở lại terminal / giao diện; Tesseract đang tắt nên không có cách khác |
| `het_han_muc` / `✗ HẾT HẠN MỨC 9router` trong log | Combo hết hạn mức; trang ghi "Chưa OCR xong" — xem Quota Tracker của 9router, OCR lại hồ sơ đó với mã phiên mới |
| `Còn N dòng chưa đạt chuẩn` (Bước 5) | Còn dòng Chưa kiểm hoặc thiếu C/D/I/J; rà soát nốt hoặc chạy `--tach-chua-dat` |
| `Mẫu không đạt cổng kiểm` | Mẫu Excel bị đổi sheet/header/công thức dòng 4; dùng mẫu gốc |
| `Error opening data file ... tessdata` | Đường dẫn có dấu; nếu ổ đĩa tắt tên 8.3, chuyển dự án sang đường dẫn không dấu |
| `PDF có mật khẩu` / `PDF lỗi` | Ghi trạng thái lỗi trong manifest; xin lại file |
| `Permission denied` khi ghi Excel | File đang mở; đóng rồi chạy lại |
| `Không tìm thấy LibreOffice` | Bước 5 đánh dấu chưa đạt nghiệm thu; Bước 1 không đọc được .xls — cài LibreOffice |
| Bước 0/1 đứng lâu ở `Đọc file nguồn` | Log in pha đang chạy: `đang đọc…` (openpyxl nạp file; sheet có rất nhiều ô chỉ kẻ khung nạp lâu hơn — vòng đọc sau đó chỉ xét ô có giá trị thật) hoặc `LibreOffice đang chuyển …` (file .xls/.ods hoặc công thức chưa lưu giá trị; chờ tối đa 300 s rồi báo ✗ "không trả lời"). LibreOffice treo thường do tiến trình `soffice` cũ còn chạy: kết thúc trong Task Manager rồi chạy lại (lệnh dùng hồ sơ riêng `data/_he_thong/libreoffice/` nên không bị cửa sổ LibreOffice đang mở nuốt). Nhanh nhất: mở file bằng Excel, Lưu dưới dạng .xlsx |
| `UnicodeEncodeError` | Chạy với `python -X utf8` |
| Giao diện: `Chua cai streamlit` | `pip install -r requirements.txt` rồi chạy lại `chay_giao_dien.bat` |
| Giao diện: "Đang chạy: …" khi bấm Chạy, hoặc "Đang chạy <bước> — xem/dừng ở trang Chạy bước OCR/Excel" | Chỉ một việc một lúc cho cả ứng dụng, kể cả việc của luồng kia; chờ xong hoặc sang trang Chạy bước của luồng đó bấm Dừng (xác nhận) |
| Giao diện: "file đã bị sửa ngoài" / "đang mở trong Excel" | Đóng Excel, bấm Làm mới rồi sửa/lưu lại trên web |
| Giao diện không thấy code mới sau khi sửa `ui/` hay `scripts/` | Bấm F5: `ui/app.py` gọi `core/nap_lai.kiem_tra()` đầu mỗi lượt (so mtime bằng tiền tố đường dẫn, ~2 ms), file đổi thì gỡ module cũ, xóa cache bytecode trang của Streamlit (nên nhiều tab vẫn nhận `views/*.py` mới) và clear cache (toast "Đã nạp lại code"); script nạp qua `paths.load_script` cũng được theo dõi. Riêng `ui/core/runner.py`, `ui/core/nap_lai.py`, `.streamlit/config.toml` thì khởi động lại `chay_giao_dien.bat` |

---

## 8. Bảo mật và lưu trữ

- `data/<tỉnh>/<phường>/`, `data/chuan/` chứa dữ liệu cá nhân: không commit (đã có `.gitignore`), không sao chép ra ngoài đơn vị. Log chỉ ghi tên file, mã hồ sơ, số lượng.
- Kho mã git (tạo 25/10/2026) gồm code, test, tài liệu, mẫu Word và bảng tra. `.gitignore` loại: `data/` trừ `templates/` và README, mẫu Excel `data/templates/excel/*.xlsx` (báo cáo thật 20-10), `data/cau_hinh.json`, `.secrets/`, `tools/tessdata/*.traineddata`, `graphify-out/`, `.claude/settings.local.json`, cache Python, file khóa Office `~$*`. Lưu ý: `tests/test_ocr_modules.py`, `tests/test_review_roundtrip.py` và vài chú thích trong `scripts/ocr/extract.py` còn chép nguyên dòng OCR thật (họ tên, số CCCD/CMND, số phát hành GCN) — người dùng chọn giữ nguyên; kho chỉ để nội bộ, muốn đưa lên kho dùng chung thì thay bằng dữ liệu giả trước.
- **OCR bằng LLM (từ 22/10/2026, người dùng xác nhận):** ảnh từng trang GCN/CCCD đi qua 9router cục bộ tới nhà cung cấp GPT. Việc này cần được đơn vị cho phép theo quy định bảo vệ dữ liệu cá nhân; muốn giữ cục bộ hoàn toàn phải bật lại Tesseract (`config.TESSERACT_ENABLED = True`, `OCR_ENGINE = 'tesseract'`), chất lượng thấp hơn nhiều.
- **Kho Google Drive (kế hoạch người dùng duyệt 26/10/2026):** dữ liệu cá nhân (CCCD, GCN, ảnh trang) sẽ lưu trên Drive của một Gmail kho riêng, chia sẻ theo từng thư mục địa bàn cho Gmail từng người; người không được chia sẻ không thấy. Token Google mã hóa DPAPI trong `.secrets/`, không qua biến môi trường/tham số/log; token kho chỉ ở máy quản trị. Cũng cần đơn vị cho phép như việc OCR bằng LLM.
- Khóa API chỉ đọc từ biến môi trường, không ghi vào code/log/chat; lộ khóa thì tạo khóa mới.
- Script không xóa, không ghi đè kết quả (Bước 4 `--ghi-de` chỉ chuyển kết quả cũ vào `_cu_<thời gian>/`); việc lưu/xóa hồ sơ theo quy định đơn vị.

---

## 9. Bảo trì

- Cấu hình: `scripts/config.py` (cây thư mục qua `duong_dan(root, dia_ban)` và `thu_muc_dot(ma_dot)` — mọi script/UI chỉ dùng hằng số từ đây, không tự ghép đường dẫn; script nhận `--dia-ban`, giao diện truyền `GTDD_DIA_BAN` cho tiến trình con; `DIA_DANH_KY`, công cụ ngoài, `OCR_ENGINE`, `LLM_PROVIDERS`/model; `VN2000_KINH_TUYEN_TRUC` và `BAN_DO_KHUNG_WGS84` dùng chung mọi địa bàn — theo tỉnh, Bắc Giang cũ 107°, nên địa bàn thuộc tỉnh có kinh tuyến trục khác thì tờ bị báo "nằm ngoài khung" cho tới khi đổi hai hằng số này; còn file .dgn, tờ đã đọc, bộ bản đồ, phiên, sổ theo dõi đều nằm riêng trong `data/<địa bàn>/`). File nguồn Bước 1 không cấu hình ở đây mà truyền qua tham số. Bản sao dự án còn cấu trúc cũ: chạy `python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban <tỉnh>/<phường>` (rồi `--xac-nhan`) một lần.
- Sau khi sửa code: `python -X utf8 -m pytest tests -q` (194 test, chỉ dữ liệu giả, không cần MicroStation; log Bước 1 ghi vào thư mục tạm) rồi `graphify update .` nếu dùng đồ thị tri thức.
- Giao diện web: logic để trong `ui/core/*.py` (thuần Python, có test) hoặc trong `scripts/`; thân trang cần streamlit để ở `ui/trang/` (`chay_buoc.py` dùng chung hai trang Chạy bước); trang `ui/views/*.py` chỉ gọi. Thêm bước mới = thêm mục trong `ui/core/commands.py` (`STAGES`, `build_argv`), đưa số bước vào `LUONG[...]['buoc']` của luồng và `LUONG_CUA_BUOC`, rồi thêm ô nhập trong `ui/trang/chay_buoc.py`. Sau khi sửa chỉ cần F5 (`ui/core/nap_lai.py`); riêng `runner.py`, `nap_lai.py`, `config.toml` thì khởi động lại server. Khói thử trang bằng `tests/test_ui_pages.py` (`streamlit.testing.v1.AppTest`).
- Ô Streamlit có `key` giữ lựa chọn cũ qua các lượt và bỏ qua `index`/`default`: khi giá trị "đang làm" đổi bằng code (tạo/đổi địa bàn, lưu rà soát…) phải gán `st.session_state[key]` TRƯỚC khi vẽ ô trong lượt (mẫu: `_chon_dia_ban`/`_chon_tdp` trong `ui/app.py`, cờ `rs_nhay` ở trang Rà soát OCR) hoặc đổi key theo ngữ cảnh (`tdp1_<file>` ở Bước 1); nếu không, nhánh "ô ≠ đang làm" sẽ đổi ngược về giá trị cũ (lỗi nút Tạo địa bàn 25/10/2026).
- Sửa quy tắc trích trường: thêm test với đúng dòng OCR gặp phải (tests/test_ocr_modules.py), rồi `--phan-tich-lai` trên phiên đã OCR để kiểm.
- Mẫu GCN đã nhận: mẫu 2009–2024 ("Thửa đất số… Tờ bản đồ…", nhiều mã kèm diện tích "(ODT): 100 m²", ghi chú "tách (ra) từ thửa…" là thửa gốc, biến động chuyển quyền → chủ cũ không lập dòng) và mẫu 2003 UBND huyện ("Hộ ông (bà) : A+B", bảng tờ/thửa/diện tích theo loại, ký hiệu cũ T/Vườn giữ nguyên văn và để trống Z/AE, số vào sổ "00907 QSDĐ"). Cột V/W (tờ/thửa BĐĐC) không có trên GCN: người rà soát tra bản đồ địa chính hiện hành để điền.
- Thay mẫu Excel: cập nhật hằng số sheet/cột trong `scripts/ocr/excel_report.py`, chạy test `test_write_report_structure`. Thay mẫu Word: giữ placeholder `{{...}}`, sao lưu bản cũ cạnh mẫu (ví dụ `data/templates/word/_cu/`).
- Quyết định nghiệp vụ đã chốt với người dùng được ghi ngay tại chỗ dùng trong code (ghi ngày) và trong README mục 5.
