# Chuyển giao diện Streamlit → FastAPI + Vue 3 / Nuxt UI

Thư mục này là tài liệu chung của mọi phiên làm việc trong đợt chuyển giao diện. Kế hoạch đã được duyệt ngày 10/11/2026: [ke-hoach.md](ke-hoach.md).

Nhánh tích hợp: `claude/giao-dien-moi`, cắt từ `main` ở `335df54`. Mọi PR của đợt chuyển nhắm vào nhánh này, không nhắm thẳng vào `main`. Phiên điều phối soát rồi gộp; gộp `claude/giao-dien-moi` vào `main` chờ người dùng duyệt.

## Mục lục

| File | Nội dung |
|---|---|
| [ke-hoach.md](ke-hoach.md) | Kế hoạch đã duyệt: kiến trúc, công nghệ, các đợt, các phiên, quy ước API, kiểm chứng |
| [10-tong-hop.md](10-tong-hop.md) | Tổng hợp bảy bản đặc tả: bảng trang, thành phần và dịch vụ dùng chung, quy ước API, chốt an toàn, quyết định, lỗi sẵn có, rủi ro, thứ tự làm |
| [00-cong-nghe.md](00-cong-nghe.md) | Ghi chú công nghệ đã kiểm với nguồn chính thức: Nuxt UI, FastAPI, bản đồ và biểu đồ, build trên Windows |
| [01-vo-ung-dung.md](01-vo-ung-dung.md) | Vỏ ứng dụng, thanh bên, hộp thoại, trạng thái chung, chế độ kho trên giao diện |
| [02-ha-tang.md](02-ha-tang.md) | Nạp lại code, chạy việc, ghi nền, khởi động, đóng gói, máy chủ FastAPI có sẵn, hạ tầng test |
| [03-chay-buoc.md](03-chay-buoc.md) | Hai trang Chạy bước Excel và Chạy bước OCR |
| [04-tiep-nhan-nhap-don-doi-ten.md](04-tiep-nhan-nhap-don-doi-ten.md) | Tiếp nhận hồ sơ, Nhập đơn đăng ký, Đổi tên theo mã GCN |
| [05-ra-soat-so-theo-doi.md](05-ra-soat-so-theo-doi.md) | Rà soát OCR, Sổ theo dõi |
| [06-ban-do.md](06-ban-do.md) | Bản đồ (hai tab) |
| [07-tien-do-bao-cao-hoi-dap-quan-tri.md](07-tien-do-bao-cao-hoi-dap-quan-tri.md) | Tiến độ, Báo cáo ngày, Hỏi đáp, Quản trị kho |
| [quy-uoc.md](quy-uoc.md) | **Đọc trước khi làm trang:** bố cục mã, chạy máy chủ thử ở 8502, cách thêm một trang (máy chủ + SPA + test), quy ước API chốt, danh sách kiểm "chốt máy chủ", fixture test, kết quả thử build / Nuitka |
| [thay-doi-trong-khi-chuyen.md](thay-doi-trong-khi-chuyen.md) | Thay đổi thêm vào trang Streamlit trong lúc chuyển, để phiên trang port sang |

Bảy bản đặc tả viết theo commit `958c9c2`, đã đối chiếu lại ở `87b3579`. **Phần "# Bổ sung sau soát" ở cuối mỗi bản có hiệu lực cao hơn phần thân**: mục A sửa chỗ sai, mục B bổ sung chỗ sót, mục D là danh sách kiểm hành vi phải giữ mà PR trang phải đánh dấu đủ.

## Đã chốt với người dùng

- **Thay hẳn khi xong:** thử ở cổng 8502 trên bản sao dữ liệu tạm. Streamlit vẫn dùng hằng ngày tới lúc đổi. Không chạy hai giao diện trên cùng `data/` thật.
- **Chế độ máy và chế độ kho làm cùng lúc** ở mỗi trang.
- **Phiên điều phối tự gộp PR** vào `claude/giao-dien-moi` khi test xanh và đã soát danh sách kiểm.
- **Lỗi lõi sửa bằng PR riêng vào `main`** trước (phiên A). Lỗi chỉ nằm trong code giao diện Streamlit thì giao diện mới làm đúng luôn, không sửa bản Streamlit.
- **Câu hỏi Q1, Q3, Q5–Q9, Q11–Q15** lấy mặc định ghi ở [ke-hoach.md](ke-hoach.md) mục "Các quyết định còn lại".

## Quy tắc cho mọi phiên của đợt chuyển

1. **Nơi làm và nơi gửi PR.** Làm trong worktree riêng, cắt từ `claude/giao-dien-moi` mới nhất. PR nhắm vào `claude/giao-dien-moi`. Không checkout gì trong thư mục dự án chính, vì phiên khác dùng chung nó.
2. **Không đụng dữ liệu thật.** Không chạy máy chủ thử hay test trên `data/` thật. Máy chủ thử chạy ở cổng 8502 với `GTDD_DATA_ROOT` trỏ một bản sao tạm. Test dùng cây dữ liệu tạm.
3. **Không commit `ui/web/dist`.** Chỉ phiên điều phối build và commit `dist` sau mỗi lần gộp.
4. **Theo quy ước API** ở [ke-hoach.md](ke-hoach.md) và [10-tong-hop.md](10-tong-hop.md) mục 4b, cùng các bổ sung của nền móng trong `quy-uoc.md`.
5. **Chốt an toàn phải nằm ở máy chủ.** Mọi endpoint ghi có test cho 409 (lệch ngữ cảnh, dữ liệu đổi), 423 (đang chạy việc, đang khóa) và 422 (dữ liệu sai). Khóa nút ở giao diện không thay được kiểm ở máy chủ.
6. **Port thay đổi mới của trang Streamlit.** Trước khi mở PR, chạy `git diff 87b3579 origin/main -- <các file Streamlit của trang>` và [thay-doi-trong-khi-chuyen.md](thay-doi-trong-khi-chuyen.md), rồi port những gì `main` đã thêm.
7. **Tài liệu đi cùng code** theo CLAUDE.md của dự án: `docs/giao-dien.md`, `docs/HUONG_DAN_SU_DUNG.md`, `ui/core/huong_dan.py`, README (số test).
8. **Kiểm trước khi mở PR.** `python -X utf8 -m pytest tests/ -q`; trong `ui/web`: `npm ci`, `vue-tsc`, `vitest run`, `npm run build`; rồi `graphify update .`.
9. **Không ghi dữ liệu cá nhân thật** vào test, tài liệu hay ảnh chụp (tên người, số giấy tờ, số GCN thật).

## Trạng thái

| Đợt | Việc | Nhánh | Trạng thái |
|---|---|---|---|
| 0 | Tài liệu đợt chuyển | `claude/giao-dien-moi` | xong (`ea523b5`) |
| 0 | Phiên A: sửa lỗi lõi → PR vào `main` | `claude/sua-loi-loi-truoc-giao-dien-moi` | đã gộp vào `main` (PR #135, `44c5575`), đã gộp `main` vào nhánh tích hợp (`d1d118f`) |
| 1 | Phiên B: nền móng + trang mẫu Báo cáo ngày | `claude/giao-dien-nen-mong` | đã gộp (PR #136, `f7f3f56`; 1298 test Python, 8 test Vitest); quy ước: [quy-uoc.md](quy-uoc.md) |
| 2 | C1 Vỏ + Quản trị kho | `claude/gd-c1-vo-quan-tri-kho` | đã gộp (PR #144) |
| 2 | C2 Chạy bước Excel + OCR | `claude/giao-dien-c2-chay-buoc`, `…-c2-sua-sau-soat` | đã gộp (PR #145, #147) |
| 2 | C3 Sổ theo dõi, Rà soát OCR | `claude/c3-so-theo-doi`, `claude/c3-ra-soat` | đã gộp (PR #141, #148) |
| 2 | C4 Bản đồ | `claude/giao-dien-ban-do`, `…-ban-do-tu-luu` | đã gộp (PR #143, #146) |
| 2 | C5 Tiến độ + Hỏi đáp · Nhập đơn · Tiếp nhận · Đổi tên | `claude/c5-*` | đã gộp (PR #142, #149, #150, #151) |
| 3 | D1 Sửa `.py` → F5 (vỏ ASGI `ui/api/vo_nap_lai.py`) | `claude/gd-d1-nap-lai` | đã gộp (PR #152) |
| 3 | D2 `chay_giao_dien.bat` / `.command` / `launch.json` chạy máy chủ FastAPI ở 8501 | `claude/gd-d2-khoi-dong` | đã gộp (PR #153) |
| 3 | Streamlit từ chối chạy khi máy chủ mới đang giữ khóa `data/` (chặn hai chiều, cả bản để quay lại) | `claude/streamlit-chan-khi-may-chu-moi` → `main` | đã gộp vào `main` (PR #155) |
| 3 | D3 Gỡ Streamlit, `requirements.txt`, `dong_goi.py` ba bản, 55 test API thay test AppTest, tài liệu | `claude/gd-d3-go-streamlit` | đã gộp (PR #162; ba gói Nuitka qua kiểm trong gói) |
| 3 | Port PR #158 (CCCD + chữ ký từ điện thoại) sang trang Nhập đơn mới; lý do tạm ngừng ghép PIN (#160, #164) | `claude/gd-nhap-don-158` | đã gộp (PR #161, #163) |
| 3 | PR cuối `claude/giao-dien-moi` → `main` | — | sắp mở; gộp chờ người dùng, đặt mốc `truoc-giao-dien-moi` ngay trước khi gộp |
| 3 | Đo hiệu năng, so file kết quả hai giao diện | — | xong (mục "Kết quả đợt 3" dưới) |

## Kết quả đợt 3 (11/11/2026)

### Đo hiệu năng so với Streamlit

Dữ liệu GIẢ cỡ thật (địa bàn `gia/xa_gia`: sổ theo dõi 29 400 thửa, Bước 1 đủ thửa, hai bộ bản đồ — bộ chính 60 tờ, bộ cũ 10 tờ, tờ 490 thửa — phiên OCR 300 hồ sơ / 600 dòng rà soát), dựng hai bản giống hệt bằng cùng một kịch bản có hạt giống cố định. Streamlit chạy mã `main` (`1eecb6a`) trên bản A, máy chủ mới trên bản B, cùng máy; đo bằng Chromium headless (Playwright), xen kẽ hai bên. Đơn vị ms.

| Thao tác | Giao diện mới | Streamlit |
|---|---|---|
| Mở Sổ theo dõi tới khi dòng đầu hiện (đã nóng, 4 lần) | 411–484 | 983–1 121 |
| Mở Sổ lần đầu sau khi file sổ đổi (đọc lại 29 400 dòng) | 5 600 | 7 374 |
| Mở Bản đồ tới khi đủ 980 đa giác của tờ (đã nóng, 4 lần) | 987–1 123 | 1 155–1 269 |
| Mở Bản đồ lần đầu sau khi khởi động máy chủ | 9 044 | 6 920 |
| Rà soát OCR: chọn dòng khác trong hồ sơ → form hiện dòng đó | 213–215 | 2 967–2 975 |

Chậm hơn duy nhất ở lần mở Bản đồ đầu tiên sau khởi động (nạp tờ + Bước 1 lần đầu, sau đó nhớ đệm); mọi thao tác lặp lại nhanh hơn, đổi dòng Rà soát nhanh ~14 lần (không chạy lại cả trang).

### Cùng thao tác trên hai giao diện → so file

Trên hai bản sao giống nhau làm cùng ba thao tác bằng trình duyệt: (1) Rà soát OCR — sửa H, T một dòng, Đã kiểm, Lưu; (2) Sổ theo dõi — sửa Ghi chú một thửa, Lưu vào sổ theo dõi; (3) Bản đồ — quy chủ một thửa chưa có chủ (tự lưu, ghi nền vào file phân loại). Chờ ghi nền xong rồi so mọi `.xlsx` / `.json` dưới `data/` (trừ `sao_luu/`, `log/`, `_he_thong/`): **giống hệt** — `ra_soat.xlsx`, `THEO_DOI_GCN.xlsx`, `PHAN_LOAI_DAT.xlsx`, mọi JSON; `nhat_ky_quy_chu.xlsx` chỉ khác ô *Thời điểm*. Không bên nào có file mà bên kia không có.

### Chuyển cho người dùng (sau khi gộp `claude/giao-dien-moi` vào `main`)

1. Máy chạy mã nguồn: tắt giao diện Streamlit đang chạy (đóng cửa sổ đen, hoặc chuột phải biểu tượng khay → Thoát), `git pull` trên `main`, `pip install -r requirements.txt` (thêm khai báo `uvicorn`, `python-multipart`; Streamlit không còn cần — gỡ hay để đều được), rồi mở lại `chay_giao_dien.bat`. Shortcut Khởi động cùng Windows giữ nguyên (vẫn gọi `chay_giao_dien.bat khay`). Địa chỉ vẫn `http://127.0.0.1:8501`, dữ liệu `data/` dùng nguyên.
2. Máy cài từ gói: dựng lại ba gói bằng `dong_goi.py` từ `main` mới, giải nén đè (thư mục cũ `.streamlit\`, `ui\views\`, `ui\trang\` còn sót không ảnh hưởng).
3. Máy chủ giao diện mới từ chối chạy nếu Streamlit bản cũ còn chạy ở 8501–8503 trên cùng `data/` (câu lỗi trong cửa sổ đen / `khay.log`).

### Quay lại Streamlit nếu cần

Lúc gộp `claude/giao-dien-moi` vào `main` (bước người dùng duyệt), **trước khi gộp đặt tag `truoc-giao-dien-moi` trên commit `main` ngay trước lần gộp** — bản Streamlit cuối, đã có chốt của PR #155 (Streamlit từ chối chạy khi máy chủ mới đang giữ khóa `data/`). Không đặt tag sớm hơn.

Quay lại (người dùng nhờ quản trị / Claude làm): tắt giao diện mới, rồi một trong hai:
- `git revert -m 1 <commit gộp>` trên `main` (giữ lịch sử, sau đó sửa tiếp được);
- hoặc chạy bản ở tag: `git checkout truoc-giao-dien-moi` (hoặc worktree riêng của tag) rồi `pip install "streamlit>=1.52" folium streamlit-folium` và `chay_giao_dien.bat`.

Định dạng `data/` không đổi giữa hai giao diện nên quay lại không phải chuyển dữ liệu. Không chạy hai giao diện cùng lúc trên một `data/`: máy chủ mới từ chối khi Streamlit chạy (`ui/api/khoi_dong.kiem_streamlit`), Streamlit ở tag từ chối khi máy chủ mới giữ khóa (`ui/core/khoa_giao_dien.py`, PR #155). Người vận hành: câu Hỏi đáp *Giao diện mới bị lỗi, muốn quay lại giao diện cũ (Streamlit) được không?*.
