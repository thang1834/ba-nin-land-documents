"""Máy chủ trung tâm (GĐ1, 14/11/2026): API + PostgreSQL dùng chung cho app Windows / Mac / Android / iPhone.

Tách hẳn khỏi giao diện cục bộ (ui/api — một người, một tiến trình, địa bàn toàn tiến trình): ở đây mỗi yêu cầu tự mang người dùng,
địa bàn; dữ liệu có cấu trúc nằm trong CSDL, không trong data/. Lõi nghiệp vụ ở scripts/ vẫn import được như thư viện.
Tài liệu: docs/may-chu-trung-tam.md. Chạy: python -m trung_tam [--cong 8600]."""
