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
| 3 | Phiên D: chuyển hẳn, đóng gói, gỡ Streamlit → PR vào `main` | `claude/gd-d*` | đang làm: D1 nạp lại F5 (PR #152) + D2 khởi động 8501 (PR #153) đã gộp; PR #155 vào `main` (Streamlit từ chối chạy khi giao diện mới giữ `data/`) chờ người dùng; còn D3 gỡ Streamlit + đóng gói, đo hiệu năng, so kết quả, PR cuối |
