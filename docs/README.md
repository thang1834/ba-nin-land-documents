# Mục lục tài liệu `docs/`

Mỗi file một dòng: nội dung và người đọc chính. Phần cốt lõi ở [README](../README.md) của kho.
Người đọc: **Vận hành** (người làm hồ sơ), **Quản trị** (quản trị viên, vận hành máy chủ), **Kỹ thuật** (nhà phát triển), **Nghiệp vụ** (BA, người mới vào dự án).

## Vận hành

| File | Nội dung | Người đọc |
|---|---|---|
| [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) | Hướng dẫn cho người vận hành (trang, nút, phím tắt, lỗi), mở đầu bằng *Bắt đầu nhanh* (năm việc của một ngày làm hồ sơ quét), mục 5 ý 13 *Chỉ in CCCD* + một nút **Chụp CCCD** hai mặt không chờ xử lý mặt trước; mục 8 Hỏi đáp = tab Hỏi đáp của trang **Hỏi đáp** trên giao diện (`ui/core/huong_dan.py`), tab Hướng dẫn chi tiết của trang đó có mục lục bên trái | Vận hành |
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
| [quy-uoc-ten-tieng-anh.md](quy-uoc-ten-tieng-anh.md) | Quy ước tên biến/hàm/comment tiếng Anh cho mã mới + công cụ kiểm tra tên mới, lộ trình đổi tên theo đợt — issue #1045, đợt 198–199 và 201–204 đã gộp (29/12/2026; đợt 200 và 205 chưa gộp) | Kỹ thuật |
| [vbdlis-xuat-du-lieu.md](vbdlis-xuat-du-lieu.md) | Exporter VBDLIS Giai đoạn 2 (07/12/2026): xuất CSV 19 cột nạp extension Điền Nhanh từ danh sách TB + cấu hình địa bàn; bảng ánh xạ từng cột, quy tắc thiếu dữ liệu, số biên nhận, chia phần; VBDLIS để sau theo chốt của Walter 28/12/2026, exporter chưa nối CSDL/API tải file | Kỹ thuật |
| [bao-mat-luu-tru.md](bao-mat-luu-tru.md) | Dữ liệu cá nhân, kho mã, OCR bằng LLM, khóa API | Kỹ thuật, Quản trị |
| [bao-tri.md](bao-tri.md) | Quy ước sửa code và giao diện, thay mẫu, CI, mốc quyết định nghiệp vụ (từ 21/11/2026; mốc cũ hơn ở [luu-tru/](luu-tru/moc-quyet-dinh-2026-10-11.md)) | Kỹ thuật |
| [nhat-ky-thay-doi.md](nhat-ky-thay-doi.md) | Nhật ký thay đổi theo đợt làm việc (22/10/2026 tới nay): mỗi đợt vài gạch nhìn từ phía người dùng / vận hành, số PR, rút từ bảng mốc | Quản trị, Kỹ thuật, Nghiệp vụ |
| [dong-bo-trang-thai-don-sheet.md](dong-bo-trang-thai-don-sheet.md) | Đồng bộ hai chiều CSDL ↔ sheet TDP Việt Yên (D2, deploy 18/12/2026, DB thắng; Mỏ Thổ gỡ ánh xạ 26/12/2026, chờ file riêng hệ thống #1675): lõi dry-run `scripts/dong_bo_trang_thai_don.py`, ánh xạ TDP → file, luật xung đột/mốc | Kỹ thuật, Quản trị |
| [nhap-tdp-thiet-son.md](nhap-tdp-thiet-son.md) | TDP Thiết Sơn (#1079, 20/12/2026): kiểm tra khô sheet trước import/ánh xạ Drive (`scripts/kiem_tra_sheet_tdp.py`), kết quả trên file 227 thửa tờ 328–331, checklist import thật còn chờ duyệt | Kỹ thuật, Quản trị |
| [kiem-nham-so-thua-1115.md](kiem-nham-so-thua-1115.md) | Checklist đọc lại .dgn nhầm số thửa Việt Yên (#1115, 20/12/2026): quy trình dry-run `day_len --kiem-nham-so-thua [--xuat-csv <file>]` chỉ đọc máy quản trị + xuất checklist CSV đọc lại theo tờ, 48 mẫu trên 21 tờ + Bích Động tờ 100, không sửa tay CSDL | Quản trị, Kỹ thuật |
| [doi-chieu-lech-tdp.md](doi-chieu-lech-tdp.md) | Đối chiếu lệch Chi tiết ↔ sheet phụ Đất ở/Đất NN (#1079, 20/12/2026): dry-run `scripts/doi_chieu_lech_tdp.py` chỉ báo, không tự sửa, cho TDP cột cố định kiểu Mỏ Thổ; phân loại theo cột/sheet nguồn, CSV/JSON, mã thoát, cảnh báo chủ tĩnh + công thức chưa có giá trị lưu | Kỹ thuật, Quản trị |
| [kho-drive.md](kho-drive.md) | Chế độ kho Drive đã gỡ 22/11/2026: dữ liệu ở đâu, lấy lại thế nào, phần `scripts/kho/` còn dùng | Kỹ thuật |
| [phan-tich-level-ban-do.md](phan-tich-level-ban-do.md) | Bản đồ DGN các bộ Cẩm Lý: từng level dùng làm gì (ranh, thủy hệ, nhà, đồng mức, ký hiệu, nhãn, khung / bảng) và app dùng hay bỏ level đó | Kỹ thuật |
| [de-xuat-don-repo.md](de-xuat-don-repo.md) | Rà soát cấu trúc kho 17/12/2026: hiện trạng, nhóm file/nhánh đã duyệt xoá 17/12/2026, phần không nên xoá | Kỹ thuật |
| [benchmark-tim-chu.md](benchmark-tim-chu.md) | Benchmark baseline tìm chủ trên bản đồ (#1340): số đo sau chỉ mục tên bỏ dấu + nhớ thân đóng gói, dữ liệu tổng hợp | Kỹ thuật |
| [ci-nhanh-vh6.md](ci-nhanh-vh6.md) | CI nhanh VH-6 (14/12/2026): Kiểm nhanh mỗi PR chỉ test phần thay đổi, Kiểm tổng chạy tay trước deploy | Kỹ thuật |
| [kt1-so-rust.md](kt1-so-rust.md) | KT-1 so Rust có kiểm soát (#1073): bộ đếm bền `kt1_so_ngay`, gate ≥20 lượt so/≥3 ngày/0 lệch/0 lỗi 5xx, 4 tuyến đọc còn giữ so | Kỹ thuật, Quản trị |
| [phan-tich-level-ban-do-viet-yen.md](phan-tich-level-ban-do-viet-yen.md) | Phân tích level bản đồ 4 bộ Việt Yên (xứ đồng), nối phương pháp của phan-tich-level-ban-do.md | Kỹ thuật |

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
| [ke-hoach-rust.md](ke-hoach-rust.md) | Kế hoạch chuyển toàn bộ sang Rust (duyệt 22/11/2026; trạng thái 29/12/2026 tại `main` `f4127647` (VPS vẫn `be39821` chưa deploy đợt sau): 293/297 tuyến Python có bản Rust, 81/85 tuyến đọc đã mở production, `BANIN_LENH_RUST=buoc-1,buoc-2`, bỏ chờ 30 ngày khi rút Python) | Kỹ thuật |
| [ke-hoach-tich-hop-vbdlis.md](ke-hoach-tich-hop-vbdlis.md) | Kế hoạch tích hợp VBDLIS Cẩm Lý cho nhiều xã/phường: exporter, tiến độ máy chủ, cấu hình địa bàn; trạng thái 28/12/2026 để sau theo chốt của Walter | Kỹ thuật, Quản trị |

## Lưu trữ (`luu-tru/`)

Tài liệu đã đóng, giữ nguyên văn để tra; không sửa, mốc mới ghi ở `bao-tri.md`.

| File | Nội dung | Người đọc |
|---|---|---|
| [luu-tru/moc-quyet-dinh-2026-10-11.md](luu-tru/moc-quyet-dinh-2026-10-11.md) | Bảng mốc quyết định 22/10 – 20/11/2026 (334 dòng) chuyển từ [bao-tri.md](bao-tri.md) mục 7 ngày 28/11/2026 | Kỹ thuật, Nghiệp vụ |

## Chuyển giao diện (`chuyen-giao-dien/`)

Đợt chuyển giao diện Streamlit → FastAPI + Vue 3 / Nuxt UI (xong 11/2026). Ghi chép lịch sử của đợt chuyển đã xoá 17/12/2026 (git còn giữ); riêng `quy-uoc.md` còn dùng.

| File | Nội dung | Người đọc |
|---|---|---|
| [chuyen-giao-dien/quy-uoc.md](chuyen-giao-dien/quy-uoc.md) | **Quy ước của giao diện**: chạy thử ở cổng 8502 trên bản sao dữ liệu, thêm một trang, quy ước API, dựng `dist` | Kỹ thuật |

## Ngoài `docs/`

| File | Nội dung | Người đọc |
|---|---|---|
| `data/README.md`, `data/chuan/README.md`, `data/templates/excel/README.md` | Nội dung thư mục dữ liệu dùng chung (bộ chuẩn, mẫu báo cáo); quy tắc đặt file vào `dau_vao/` của địa bàn ở HUONG_DAN_SU_DUNG.md mục 8 | Kỹ thuật, Vận hành |
| [rust/README.md](../rust/README.md) | Workspace Rust: từng crate, quy tắc, dựng và kiểm, cửa máy chủ | Kỹ thuật |
| [ba-nin-quet/README.md](../ba-nin-quet/README.md) | App Bá Nin Quét riêng (Mac / iPhone / Android / Windows) | Kỹ thuật |
