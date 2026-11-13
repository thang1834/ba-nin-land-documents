# Đối chiếu OCR với tên PDF hiện có

Codex chạy độc lập, snapshot `72fc204d744d581fbcd0dd1d2692f673fe659177`, thời gian 400 giây. Dùng đúng `SerialReader.read(files:)`; dữ liệu chỉ xử lý tại máy. Tên file hiện có là mốc đối chiếu. Đây là đo lại tập đã dùng chọn quy tắc, không phải lô mới hay camera iPhone.

| Phạm vi | GCN | Tự đặt | Tự đặt khớp | Tự đặt lệch | Gợi ý | Gợi ý khớp | Gợi ý lệch | Cần nhập tay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9 lô | 192 | 100 | 100 | 0 | 63 | 58 | 5 | 29 |
| File rời ở gốc | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| Tổng | 193 | 101 | 101 | 0 | 63 | 58 | 5 | 29 |

- Tự đặt khớp: 101/193 = 52,3%; 0 tên tự đặt lệch ở lượt thử này.
- Chấm gợi ý theo chính tên app hiển thị (`reading.suggestion`), không coi mã khớp nằm đâu đó trong danh sách ứng viên là gợi ý khớp.
- Đưa trang 2 lên đầu: 193/193 được nhận ra là trang nội dung; 0 tự đặt nhầm, 0 lỗi tải trang.
- Có 16/192 bìa trong các lô bị nhận nhầm là trang nội dung và chuyển sang nhập tay. Không mất bản quét, nhưng làm giảm tỷ lệ tự đặt.
- 63 GCN có tiền tố một chữ; 0 trường hợp nhóm này được tự đặt, đúng chính sách cần xác nhận.
- Kiểm tra cấu trúc: 384/384 PDF đọc được; 193 GCN + 191 GT. Trong 9 lô có 191 cặp theo mã tên file, 1 GCN thiếu GT, 0 GT thiếu GCN. File GCN rời ở gốc được thống kê riêng.
- Trong các lô: 191 GCN có 2 trang, 1 GCN có 3 trang; 100 GT có 2 trang và 91 GT có 4 trang. 182 tên chưa ở định dạng chuẩn hiện tại (gồm file gốc); đây là dạng tên cũ, không đồng nghĩa OCR sai.
- Không có lỗi biến thể OCR. Hash tổng hợp của đường dẫn và nội dung toàn bộ PDF trước/sau giống nhau; nguồn được giữ nguyên.

Số gợi ý/nhập tay chênh 1 so với lượt Claude ghi trong `docs/test-results.md` (62/30). Ghi riêng lượt độc lập 63/29, không gộp kết quả; số tự đặt và tự đặt sai giống nhau (100/0 trong 9 lô). Chưa xác định nguyên nhân chênh lệch, không suy đoán.

Báo cáo chỉ có số liệu tổng hợp; không lưu tên hồ sơ, seri, ảnh hay văn bản OCR thật. Dữ liệu JSON: `review-tests/ocr-cds-bn-results.json`. Log aggregate: `/tmp/scan-ai-codex-ocr-vcjzeb44/ocr-aggregate.log`.
