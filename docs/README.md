# Mục lục tài liệu `docs/`

Mỗi file một dòng: nội dung và người đọc chính. Phần cốt lõi ở [README](../README.md) của kho.
Người đọc: **Vận hành** (người làm hồ sơ), **Quản trị** (quản trị viên, vận hành máy chủ), **Kỹ thuật** (nhà phát triển), **Nghiệp vụ** (BA, người mới vào dự án).

## Vận hành

| File | Nội dung | Người đọc |
|---|---|---|
| [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) | Hướng dẫn cho người vận hành (trang, nút, phím tắt, lỗi), mở đầu bằng *Bắt đầu nhanh* (năm việc của một ngày làm hồ sơ quét); mục 8 Hỏi đáp = tab Hỏi đáp của trang **Hỏi đáp** trên giao diện (`ui/core/huong_dan.py`), tab Hướng dẫn chi tiết của trang đó có mục lục bên trái | Vận hành |
| [loi-thuong-gap.md](loi-thuong-gap.md) | Thông báo lỗi, nguyên nhân và cách xử lý | Vận hành, Kỹ thuật |
| [ban-web.md](ban-web.md) | Bản web (GĐ9, từ 16/11/2026): trang đầu + tải app đã có; kế hoạch bản web đầy đủ trên máy chủ trung tâm (đăng nhập Google trên trình duyệt, giai đoạn, bảo mật, việc ở Google Cloud Console) | Vận hành, Quản trị |

## Quản trị máy chủ

| File | Nội dung | Người đọc |
|---|---|---|
| [quan-tri-may-chu.md](quan-tri-may-chu.md) | Quản trị máy chủ trung tâm thật (từ 15/11/2026): thêm người, quyền địa bàn, thu hồi thiết bị, chặn app cũ; sao lưu ra Drive + khôi phục; tự kiểm và báo (ntfy, Healthchecks); bảo mật của máy; việc cần xem trước khi đưa bản lên | Quản trị |
| [so-tay-su-co.md](so-tay-su-co.md) | Sổ tay sự cố một trang (28/11/2026): tám kịch bản — máy chủ chết, CSDL hỏng, token Drive chết, đĩa đầy, lộ phiên / mất thiết bị, lộ / mất khóa ký app, đưa bản lên hỏng, máy thợ treo — mỗi kịch bản Dấu hiệu → Kiểm nhanh → Xử lý → Xác nhận; bảng diễn tập mỗi quý | Quản trị |
| [app-windows.md](app-windows.md) | App Windows `vo_app/` (Tauri, từ 14/11/2026): app gồm gì, máy dựng cần gì, chạy thử và dựng bộ cài, lệnh của app và quyền gọi, tự cập nhật app + thư mục Bá Nin, phát hành bản mới, test, các bước | Quản trị, Kỹ thuật |

## Kỹ thuật

| File | Nội dung | Người đọc |
|---|---|---|
| [kien-truc.md](kien-truc.md) | Luồng xử lý, mô hình địa bàn / phiên / TDP, cây dữ liệu và mã nguồn đầy đủ, cấu hình `config.py`, bảng thành phần và trạng thái | Kỹ thuật |
| [trang-thai.md](trang-thai.md) | Trạng thái từng phần đầy đủ (đã kiểm trên gì, số đo, chỗ chưa thử), bảng các phần của hệ thống, ghi chú cài đặt, dòng lệnh, cây thư mục — chuyển từ README 28/11/2026 | Kỹ thuật, Quản trị |
| [cai-dat.md](cai-dat.md) | Cài đặt đầy đủ: công cụ ngoài, 9router và khóa API, việc phải làm sau khi clone | Kỹ thuật |
| [cac-buoc.md](cac-buoc.md) | Bước 0, 1, 2, 4, 5 chi tiết (tham số, quy tắc đã chốt; Bước 3 đã gỡ), rà soát OCR, tình trạng toàn trình, báo cáo ngày, chấm điểm OCR, đọc bản đồ DGN | Kỹ thuật |
| [giao-dien.md](giao-dien.md) | Giao diện (SPA trên máy chủ trung tâm): khởi động, thanh bên, từng trang | Kỹ thuật |
| [may-chu-trung-tam.md](may-chu-trung-tam.md) | Máy chủ trung tâm `trung_tam/` (API + PostgreSQL cho app Windows / Mac / Android / iPhone, từ 14/11/2026): chạy trên máy dev, cấu hình, bảng nền, dạng lỗi, đăng nhập, đồng bộ, bảng rà soát OCR trong CSDL (GĐ3), tiếp nhận hồ sơ quét + đơn ĐKĐĐ (GĐ6–7), máy thợ nhận việc OCR (GĐ5), Alembic, test, các giai đoạn, dựng và cập nhật máy chủ thật | Kỹ thuật, Quản trị |
| [quy-uoc-ten-file.md](quy-uoc-ten-file.md) | Quy ước đặt tên file trong repo và file xuất (ngày ISO, header UTF-8 RFC 5987, làm sạch tên đợt VBDLIS) — issue #1041 | Kỹ thuật |
| [quy-uoc-ten-tieng-anh.md](quy-uoc-ten-tieng-anh.md) | Quy ước tên biến/hàm/comment tiếng Anh cho mã mới + công cụ kiểm tra tên mới, lộ trình đổi tên theo đợt — issue #1045 giai đoạn 1 | Kỹ thuật |
| [vbdlis-xuat-du-lieu.md](vbdlis-xuat-du-lieu.md) | Exporter VBDLIS Giai đoạn 2 (07/12/2026): xuất CSV 19 cột nạp extension Điền Nhanh từ danh sách TB + cấu hình địa bàn; bảng ánh xạ từng cột, quy tắc thiếu dữ liệu, số biên nhận, chia phần | Kỹ thuật |
| [bao-mat-luu-tru.md](bao-mat-luu-tru.md) | Dữ liệu cá nhân, kho mã, OCR bằng LLM, khóa API | Kỹ thuật, Quản trị |
| [bao-tri.md](bao-tri.md) | Quy ước sửa code và giao diện, thay mẫu, CI, mốc quyết định nghiệp vụ (từ 21/11/2026; mốc cũ hơn ở [luu-tru/](luu-tru/moc-quyet-dinh-2026-10-11.md)) | Kỹ thuật |
| [nhat-ky-thay-doi.md](nhat-ky-thay-doi.md) | Nhật ký thay đổi theo đợt làm việc (22/10/2026 tới nay): mỗi đợt vài gạch nhìn từ phía người dùng / vận hành, số PR, rút từ bảng mốc | Quản trị, Kỹ thuật, Nghiệp vụ |
| [dong-bo-trang-thai-don-sheet.md](dong-bo-trang-thai-don-sheet.md) | Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2, 15/12/2026): lõi dry-run `scripts/dong_bo_trang_thai_don.py`, ánh xạ TDP → file, luật xung đột/mốc, bước ghi thật còn chờ duyệt | Kỹ thuật, Quản trị |
| [kho-drive.md](kho-drive.md) | Chế độ kho Drive đã gỡ 22/11/2026: dữ liệu ở đâu, lấy lại thế nào, phần `scripts/kho/` còn dùng | Kỹ thuật |
| [phan-tich-level-ban-do.md](phan-tich-level-ban-do.md) | Bản đồ DGN các bộ Cẩm Lý: từng level dùng làm gì (ranh, thủy hệ, nhà, đồng mức, ký hiệu, nhãn, khung / bảng) và app dùng hay bỏ level đó | Kỹ thuật |
| [de-xuat-don-repo.md](de-xuat-don-repo.md) | Rà soát cấu trúc kho 17/12/2026: hiện trạng, nhóm file/nhánh đề xuất xoá chờ duyệt từng nhóm, phần không nên xoá | Kỹ thuật |
| [dong-goi.md](dong-goi.md) | Đóng gói Nuitka phát máy khác — **đã gỡ 24/11/2026** cùng giao diện cục bộ 8501 (ghi lại lý do, phần còn lại liên quan) | Kỹ thuật |

## Nghiệp vụ

| File | Nội dung | Người đọc |
|---|---|---|
| [nghiep-vu/](nghiep-vu/README.md) | Tài liệu nghiệp vụ (BA): tổng quan dự án, thuật ngữ, vai trò, quy trình, quy tắc nghiệp vụ… | Nghiệp vụ |

## Kế hoạch

| File | Nội dung | Người đọc |
|---|---|---|
| [bang-viec.md](bang-viec.md) | Bảng việc chung (29/11/2026): một danh sách đánh dấu gộp trạng thái 65 mục của kế hoạch cải thiện và phần còn lại của lộ trình Rust, việc cần người dùng chốt / làm tay, nhịp đưa lên máy chủ thật — PR xong mục nào thì đánh dấu mục đó | Kỹ thuật, Quản trị |
| [ke-hoach-cai-thien.md](ke-hoach-cai-thien.md) | Kế hoạch cải thiện toàn dự án (duyệt 28/11/2026; trạng thái từng mục ở [bang-viec.md](bang-viec.md)): kiến trúc, chức năng, phi chức năng, UI/UX, bảo mật và kiểm thử bảo mật, vận hành; lộ trình theo đợt hai tuần, việc cần người dùng chốt, nguồn tra cứu 30 ngày | Kỹ thuật, Quản trị |
| [rust-idiomatic.md](rust-idiomatic.md) | Quy tắc Rust idiomatic + lint clippy (tham khảo BeautifulRust) | Kỹ thuật |
| [ke-hoach-rust.md](ke-hoach-rust.md) | Kế hoạch chuyển toàn bộ sang Rust (duyệt 22/11/2026): các giai đoạn, thử nghiệm, số đo, đợt đang làm | Kỹ thuật |
| [ke-hoach-tiep-nhan-giai-doan-2.md](ke-hoach-tiep-nhan-giai-doan-2.md) | Kế hoạch cải tiến tiếp nhận hồ sơ từ điện thoại (đọc mã chắc hơn, kiểm lô trước khi chuyển, luồng chụp, cắt ảnh) đối chiếu app Bá Nin Quét (khi đó tên SmartDoc Scanner) — ghi chép lịch sử: viết cho máy chủ tiếp nhận 8510, đã bỏ 16/11/2026 | Kỹ thuật |

## Lưu trữ (`luu-tru/`)

Tài liệu đã đóng, giữ nguyên văn để tra; không sửa, mốc mới ghi ở `bao-tri.md`.

| File | Nội dung | Người đọc |
|---|---|---|
| [luu-tru/moc-quyet-dinh-2026-10-11.md](luu-tru/moc-quyet-dinh-2026-10-11.md) | Bảng mốc quyết định 22/10 – 20/11/2026 (334 dòng) chuyển từ [bao-tri.md](bao-tri.md) mục 7 ngày 28/11/2026 | Kỹ thuật, Nghiệp vụ |

## Chuyển giao diện (`chuyen-giao-dien/`)

Đợt chuyển giao diện Streamlit → FastAPI + Vue 3 / Nuxt UI (xong 11/2026). Phần lớn là ghi chép lịch sử; riêng `quy-uoc.md` còn dùng.

| File | Nội dung | Người đọc |
|---|---|---|
| [chuyen-giao-dien/README.md](chuyen-giao-dien/README.md) | Mục lục của đợt chuyển: kế hoạch, đặc tả từng trang, đo hiệu năng và so kết quả với Streamlit | Kỹ thuật |
| [chuyen-giao-dien/quy-uoc.md](chuyen-giao-dien/quy-uoc.md) | **Quy ước của giao diện**: chạy thử ở cổng 8502 trên bản sao dữ liệu, thêm một trang, quy ước API, dựng `dist` | Kỹ thuật |
| [chuyen-giao-dien/ke-hoach.md](chuyen-giao-dien/ke-hoach.md) | Kế hoạch chuyển giao diện Streamlit → FastAPI + Vue 3 / Nuxt UI | Kỹ thuật |
| [chuyen-giao-dien/00-cong-nghe.md](chuyen-giao-dien/00-cong-nghe.md) | Ghi chú công nghệ cho giao diện mới (FastAPI + Vue + Nuxt UI) | Kỹ thuật |
| [chuyen-giao-dien/01-vo-ung-dung.md](chuyen-giao-dien/01-vo-ung-dung.md) | Đặc tả: vỏ ứng dụng, thanh bên, trạng thái chung | Kỹ thuật |
| [chuyen-giao-dien/02-ha-tang.md](chuyen-giao-dien/02-ha-tang.md) | Đặc tả: hạ tầng chạy | Kỹ thuật |
| [chuyen-giao-dien/03-chay-buoc.md](chuyen-giao-dien/03-chay-buoc.md) | Đặc tả: Chạy bước Excel / Chạy bước OCR | Kỹ thuật |
| [chuyen-giao-dien/04-tiep-nhan-nhap-don-doi-ten.md](chuyen-giao-dien/04-tiep-nhan-nhap-don-doi-ten.md) | Đặc tả: Tiếp nhận hồ sơ, Nhập đơn đăng ký, Đổi tên theo mã GCN | Kỹ thuật |
| [chuyen-giao-dien/05-ra-soat-so-theo-doi.md](chuyen-giao-dien/05-ra-soat-so-theo-doi.md) | Đặc tả: Rà soát OCR, Sổ theo dõi | Kỹ thuật |
| [chuyen-giao-dien/06-ban-do.md](chuyen-giao-dien/06-ban-do.md) | Đặc tả: Bản đồ | Kỹ thuật |
| [chuyen-giao-dien/07-tien-do-bao-cao-hoi-dap-quan-tri.md](chuyen-giao-dien/07-tien-do-bao-cao-hoi-dap-quan-tri.md) | Đặc tả: Tiến độ, Báo cáo ngày, Hỏi đáp, Quản trị kho | Kỹ thuật |
| [chuyen-giao-dien/10-tong-hop.md](chuyen-giao-dien/10-tong-hop.md) | Tổng hợp bảy bản đặc tả | Kỹ thuật |
| [chuyen-giao-dien/thay-doi-trong-khi-chuyen.md](chuyen-giao-dien/thay-doi-trong-khi-chuyen.md) | Thay đổi thêm vào giao diện Streamlit trong lúc chuyển | Kỹ thuật |

## Ngoài `docs/`

| File | Nội dung | Người đọc |
|---|---|---|
| `data/README.md`, `data/chuan/README.md`, `data/templates/excel/README.md` | Nội dung thư mục dữ liệu dùng chung (bộ chuẩn, mẫu báo cáo); quy tắc đặt file vào `dau_vao/` của địa bàn ở HUONG_DAN_SU_DUNG.md mục 8 | Kỹ thuật, Vận hành |
| [rust/README.md](../rust/README.md) | Workspace Rust: từng crate, quy tắc, dựng và kiểm, cửa máy chủ | Kỹ thuật |
| [ba-nin-quet/README.md](../ba-nin-quet/README.md) | App Bá Nin Quét riêng (Mac / iPhone / Android / Windows) | Kỹ thuật |
