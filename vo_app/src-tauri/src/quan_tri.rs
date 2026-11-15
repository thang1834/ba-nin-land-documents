//! Thẻ Quản trị của cửa sổ vỏ (docs/app-windows.md mục 5f): quản trị viên quản người dùng, quyền địa bàn, thiết bị và xem nhật ký của
//! máy chủ trung tâm (docs/may-chu-trung-tam.md mục 5b) ngay trong app — thay lệnh `banin-quan-tri` trên máy chủ.
//!
//! Một lệnh `quan_tri(may_chu, phuong_thuc, duong, than)` gọi máy chủ bằng phiên đã lưu (phiên không sang giao diện). Chỉ nhận đúng
//! các đường dưới (`duong_hop_le`) — giao diện không dùng lệnh này để gọi tuyến nào khác bằng phiên của người dùng. Máy chủ vẫn tự kiểm
//! vai quản trị ở mọi tuyến; app chỉ ẩn thẻ với nhân viên. Lệnh ghi mang `Idempotency-Key` mới mỗi lần bấm.
//!
//!   GET    /api/v1/quan-tri/nguoi-dung                       POST /api/v1/quan-tri/nguoi-dung
//!   PATCH  /api/v1/quan-tri/nguoi-dung/<id>
//!   PUT | DELETE /api/v1/quan-tri/nguoi-dung/<id>/quyen/<tỉnh>/<xã>
//!   GET    /api/v1/quan-tri/thiet-bi[?nguoi_dung_id=<id>]    POST /api/v1/quan-tri/thiet-bi/<id>/thu-hoi
//!   GET    /api/v1/nhat-ky[?…]                               GET  /api/v1/dia-ban

use serde_json::Value;

use crate::dang_nhap::{chuoi_ngau_nhien, khach, loi_may_chu, ma_ban, may_chu_hop_le};
use crate::phien;

const HET_PHIEN: &str = "Phiên đăng nhập đã hết — đăng nhập lại ở thẻ Tài khoản.";

fn la_so(s: &str) -> bool {
    !s.is_empty() && s.len() <= 18 && s.bytes().all(|b| b.is_ascii_digit())
}

/// Một phần của mã địa bàn (`bac_ninh`, `cam_ly`): chữ thường không dấu, số, gạch dưới.
fn la_ma(s: &str) -> bool {
    !s.is_empty() && s.len() <= 100 && s.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_')
}

/// Chuỗi hỏi `?a=1&b=x`: chỉ khóa / giá trị chữ, số và vài dấu an toàn (ngày ISO), không có ký tự lạ.
fn hoi_hop_le(hoi: &str) -> bool {
    hoi.len() <= 300
        && hoi.split('&').all(|cap| {
            let (k, v) = cap.split_once('=').unwrap_or((cap, ""));
            la_ma(k) && v.bytes().all(|b| b.is_ascii_alphanumeric() || b"_-:.+%".contains(&b))
        })
}

/// Đường được phép cho lệnh quan_tri (bảng ở đầu file).
pub fn duong_hop_le(phuong_thuc: &str, duong: &str) -> bool {
    let (goc, hoi) = duong.split_once('?').map_or((duong, None), |(g, h)| (g, Some(h)));
    if hoi.is_some_and(|h| !hoi_hop_le(h)) {
        return false;
    }
    let Some(con) = goc.strip_prefix("/api/v1/") else { return false };
    let p: Vec<&str> = con.split('/').collect();
    match (phuong_thuc, p.as_slice()) {
        ("GET", ["quan-tri", "nguoi-dung"]) | ("POST", ["quan-tri", "nguoi-dung"]) => hoi.is_none(),
        ("PATCH", ["quan-tri", "nguoi-dung", id]) => hoi.is_none() && la_so(id),
        ("PUT" | "DELETE", ["quan-tri", "nguoi-dung", id, "quyen", tinh, xa]) => hoi.is_none() && la_so(id) && la_ma(tinh) && la_ma(xa),
        ("GET", ["quan-tri", "thiet-bi"]) | ("GET", ["nhat-ky"]) => true,
        ("POST", ["quan-tri", "thiet-bi", id, "thu-hoi"]) => hoi.is_none() && la_so(id),
        ("GET", ["dia-ban"]) => hoi.is_none(),
        _ => false,
    }
}

/// Gọi một tuyến quản trị → thân trả lời (JSON). Lỗi là câu cho người dùng: câu `loi` của máy chủ nguyên văn (409 người khác vừa sửa,
/// 403 không phải quản trị…), 401 → nhắc đăng nhập lại.
pub fn goi(may_chu: &str, phien_luu: &str, phuong_thuc: &str, duong: &str, than: Option<&Value>) -> Result<Value, String> {
    if !duong_hop_le(phuong_thuc, duong) {
        return Err("Thao tác quản trị này không có trong app.".into());
    }
    let mut yc = khach()
        .request(phuong_thuc, &format!("{may_chu}{duong}"))
        .set("Authorization", &format!("Bearer {phien_luu}"))
        .set("X-BaNin-Ban", &ma_ban());
    if phuong_thuc != "GET" {
        yc = yc.set("Idempotency-Key", &chuoi_ngau_nhien(16));
    }
    let tra = match than {
        Some(t) => yc.set("Content-Type", "application/json").send_string(&t.to_string()),
        None => yc.call(),
    };
    match tra {
        Ok(r) => {
            let chu = r.into_string().unwrap_or_default();
            Ok(if chu.trim().is_empty() { Value::Null } else { serde_json::from_str(&chu).map_err(|_| "Máy chủ trung tâm trả lời không đọc được — thử lại sau.")? })
        }
        Err(e) => match loi_may_chu(e) {
            (Some(401), _, _) => Err(HET_PHIEN.into()),
            (_, _, cau) => Err(cau),
        },
    }
}

#[tauri::command(async)]
pub fn quan_tri(may_chu: String, phuong_thuc: String, duong: String, than: Option<Value>) -> Result<Value, String> {
    let may_chu = may_chu_hop_le(&may_chu)?;
    let Some(phien_luu) = phien::doc(&may_chu)? else { return Err(HET_PHIEN.into()) };
    goi(&may_chu, &phien_luu, &phuong_thuc.to_uppercase(), &duong, than.as_ref())
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn chi_nhan_dung_cac_duong_quan_tri() {
        for (pt, d) in [
            ("GET", "/api/v1/quan-tri/nguoi-dung"),
            ("POST", "/api/v1/quan-tri/nguoi-dung"),
            ("PATCH", "/api/v1/quan-tri/nguoi-dung/12"),
            ("PUT", "/api/v1/quan-tri/nguoi-dung/12/quyen/bac_ninh/cam_ly"),
            ("DELETE", "/api/v1/quan-tri/nguoi-dung/12/quyen/bac_ninh/cam_ly"),
            ("GET", "/api/v1/quan-tri/thiet-bi"),
            ("GET", "/api/v1/quan-tri/thiet-bi?nguoi_dung_id=3"),
            ("POST", "/api/v1/quan-tri/thiet-bi/9/thu-hoi"),
            ("GET", "/api/v1/nhat-ky?nguoi_dung_id=3&gioi_han=100&truoc_id=50"),
            ("GET", "/api/v1/nhat-ky?tu_luc=2026-11-15T00:00:00%2B07:00"),
            ("GET", "/api/v1/dia-ban"),
        ] {
            assert!(duong_hop_le(pt, d), "{pt} {d}");
        }
        for (pt, d) in [
            ("GET", "/api/v1/toi"),                                         // tuyến khác
            ("DELETE", "/api/v1/quan-tri/nguoi-dung"),                      // sai phương thức
            ("PATCH", "/api/v1/quan-tri/nguoi-dung/abc"),
            ("PATCH", "/api/v1/quan-tri/nguoi-dung/1/../../dang-xuat"),
            ("PUT", "/api/v1/quan-tri/nguoi-dung/1/quyen/bac_ninh"),
            ("PUT", "/api/v1/quan-tri/nguoi-dung/1/quyen/Bac Ninh/cam_ly"),
            ("GET", "/api/v1/nhat-ky?x=<script>"),
            ("GET", "/api/v1/nhat-ky?a=1&b=c d"),
            ("POST", "/api/v1/nhap/tep/thieu"),
            ("GET", "https://may-khac.example/api/v1/dia-ban"),
            ("GET", "/api/v1/dia-ban?x=1"),
        ] {
            assert!(!duong_hop_le(pt, d), "{pt} {d}");
        }
    }
}
