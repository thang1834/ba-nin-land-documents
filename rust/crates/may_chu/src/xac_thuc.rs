//! Phiên đăng nhập và quyền cho tuyến đọc (`trung_tam/xac_thuc.py`): cùng thứ tự kiểm, cùng câu lỗi, cùng hai lệnh ghi (lần dùng cuối của
//! thiết bị tối đa 5 phút một lần, đẩy hạn phiên web tối đa một giờ một lần, không quá trần 30 ngày từ lúc đăng nhập). Chuỗi phiên web vừa
//! bị đổi (`bam_cu`) còn dùng được 10 phút như Python; tới lượt ĐỔI chuỗi (`GET /api/v1/dia-ban` của phiên web bằng chuỗi đang dùng, đã
//! 24 giờ — `_xoay`, `TUYEN_XOAY`) thì nhường Python đổi và gắn header chuỗi mới (một lần mỗi ngày mỗi phiên); tuyến khác cửa tự trả lời.
//! Phiên điện thoại (cột `chi_dien_thoai`, BM-5): tuyến ngoài [`TUYEN_CUA_DIEN_THOAI`] → 403 cùng câu, hạn 72 giờ tính từ lần dùng cuối.
//! Phiên của mã cài máy thợ (cột `chi_cai_may_tho`): tuyến ngoài [`TUYEN_CUA_CAI_MAY_THO`] → 403 cùng câu (không gia hạn, như Python).
//! Khóa máy thợ (thiết bị `tho`, BM-6): hạn 90 ngày tính từ lần dùng cuối ([`GIA_HAN_THO`]), khóa cũ hạn dài hơn rút về 90 ngày.

use hyper::header::AUTHORIZATION;
use hyper::http::request::Parts;
use hyper::{Method, StatusCode};
use sqlx::{PgConnection, Row};

use crate::UngDung;
use crate::ban_web::bam_hex;
use crate::csdl::KetNoi;
use crate::loi_api::{CAN_CAP_NHAT, CHUA_DANG_NHAP, CHUA_DUOC_CAP, Kq, Loi, api, cam, khong_co};

pub struct Ai {
    pub nguoi_id: i64,
    pub email: String,
    pub ho_ten: String,
    pub vai: String,
    pub nguoi_phien_ban: i32,
    pub thiet_bi_id: i64,
}

impl Ai {
    pub fn la_admin(&self) -> bool {
        self.vai == "admin"
    }

    pub fn chi_admin(&self) -> Kq<()> {
        if self.la_admin() {
            Ok(())
        } else {
            Err(cam("Chỉ quản trị viên làm được việc này."))
        }
    }
}

const TIM_PHIEN: &str = "\
SELECT p.id AS phien_id, t.id AS thiet_bi_id, t.loai, n.id AS nguoi_id, n.email, n.ho_ten, n.vai, n.khoa, n.phien_ban, p.chi_dien_thoai,
       p.chi_cai_may_tho,
       t.dung_cuoi_luc < now() - interval '5 minutes' AS can_ghi,
       (t.loai = 'web' OR p.chi_dien_thoai) AND NOT p.chi_cai_may_tho AND p.het_han_luc
         < least(now() + make_interval(hours => CASE WHEN p.chi_dien_thoai THEN 72 ELSE $2 END), p.tao_luc + interval '30 days') - interval '1 hour'
         AS can_gia_han,
       t.loai = 'tho' AND NOT p.chi_cai_may_tho
         AND (p.het_han_luc < now() + interval '90 days' - interval '1 hour' OR p.het_han_luc > now() + interval '90 days') AS can_gia_han_tho,
       t.loai = 'web' AND p.bam = $1 AND coalesce(p.xoay_luc, p.tao_luc) < now() - interval '24 hours' AS can_xoay
  FROM phien_dang_nhap p JOIN thiet_bi t ON t.id = p.thiet_bi_id JOIN nguoi_dung n ON n.id = t.nguoi_dung_id
 WHERE (p.bam = $1 OR (p.bam_cu = $1 AND p.xoay_luc > now() - interval '10 minutes'))
   AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now() AND t.thu_hoi_luc IS NULL
   AND (t.loai <> 'web' OR p.tao_luc > now() - interval '30 days')";

/// Hai lệnh ghi khi xác thực (xac_thuc._nguoi): dòng đang bị yêu cầu khác của cùng máy giữ thì bỏ qua (SKIP LOCKED), không chờ — chỉ là mốc
/// giờ. Câu con FOR NO KEY UPDATE SKIP LOCKED như with_for_update(key_share=True, skip_locked=True) của SQLAlchemy.
const GHI_DUNG_CUOI: &str = "UPDATE thiet_bi SET dung_cuoi_luc = now(), ban_app = coalesce($2, ban_app)
  WHERE id = (SELECT id FROM thiet_bi WHERE id = $1 AND dung_cuoi_luc < now() - interval '5 minutes' FOR NO KEY UPDATE SKIP LOCKED)";
/// Phiên điện thoại: hạn 72 giờ (xac_thuc.HAN_PHIEN_DIEN_THOAI) thay `TRUNG_TAM_HAN_PHIEN_WEB_GIO`.
const GIA_HAN_WEB: &str = "UPDATE phien_dang_nhap
   SET het_han_luc = least(now() + make_interval(hours => CASE WHEN chi_dien_thoai THEN 72 ELSE $2 END), tao_luc + interval '30 days')
  WHERE id = (SELECT id FROM phien_dang_nhap
               WHERE id = $1
                 AND het_han_luc < least(now() + make_interval(hours => CASE WHEN chi_dien_thoai THEN 72 ELSE $2 END),
                                         tao_luc + interval '30 days') - interval '1 hour'
              FOR NO KEY UPDATE SKIP LOCKED)";
/// Khóa máy thợ (BM-6): hạn 90 ngày tính từ lần dùng cuối (xac_thuc.HAN_KHOA_THO), đẩy ra tối đa mỗi giờ một lần; khóa cũ hạn dài hơn thì
/// rút về 90 ngày.
const GIA_HAN_THO: &str = "UPDATE phien_dang_nhap SET het_han_luc = now() + interval '90 days'
  WHERE id = (SELECT id FROM phien_dang_nhap
               WHERE id = $1
                 AND (het_han_luc < now() + interval '90 days' - interval '1 hour' OR het_han_luc > now() + interval '90 days')
              FOR NO KEY UPDATE SKIP LOCKED)";
/// xac_thuc.CAU_DIEN_THOAI
const CAU_DIEN_THOAI: &str = "Điện thoại ghép bằng mã chỉ dùng để chụp, gửi hồ sơ và ký — việc này làm trên máy tính.";
/// xac_thuc.TUYEN_CUA_DIEN_THOAI (phương thức, mẫu đường dẫn — `{}` là một đoạn bất kỳ không rỗng); test_phien_dien_thoai.py so với bảng
/// Python và kiểm mẫu không khớp nhầm tuyến khác. Phương thức viết bằng hằng `Method`: chuỗi "DELETE" đứng riêng thì bộ thu câu SQL của
/// test (tests/may_chu_trung_tam/cau_sql_rust.py) coi là câu SQL.
const TUYEN_CUA_DIEN_THOAI: &[(Method, &str)] = &[
    (Method::GET, "/api/v1/dia-ban"),
    (Method::GET, "/api/v1/dia-ban/{}/thon"),
    (Method::GET, "/api/v1/dia-ban/{}/cau-hinh-app"),
    (Method::POST, "/api/v1/dang-xuat"),
    (Method::GET, "/api/v1/dia-ban/{}/tiep-nhan"),
    (Method::POST, "/api/v1/dia-ban/{}/tiep-nhan"),
    (Method::GET, "/api/v1/dia-ban/{}/tiep-nhan/bo-sung"),
    (Method::GET, "/api/v1/tiep-nhan/{}"),
    (Method::DELETE, "/api/v1/tiep-nhan/{}"),
    (Method::POST, "/api/v1/tiep-nhan/{}/trang"),
    (Method::GET, "/api/v1/tiep-nhan/{}/trang/{}/anh"),
    (Method::DELETE, "/api/v1/tiep-nhan/{}/trang/{}"),
    (Method::PUT, "/api/v1/tiep-nhan/{}/ma"),
    (Method::PUT, "/api/v1/tiep-nhan/{}/thon"),
    (Method::POST, "/api/v1/tiep-nhan/{}/hoan-tat"),
    (Method::POST, "/api/v1/tiep-nhan/{}/mo-lai"),
    (Method::GET, "/api/v1/tiep-nhan/{}/nguon-gt"),
    (Method::POST, "/api/v1/tiep-nhan/{}/gt-tu/{}"),
    (Method::GET, "/api/v1/dia-ban/{}/don-mo"),
    (Method::POST, "/api/v1/don-mo/{}/anh"),
    (Method::POST, "/api/v1/dia-ban/{}/nhap-don/anh"),
    (Method::GET, "/api/v1/dia-ban/{}/don/chua-ky"),
    (Method::POST, "/api/v1/don/{}/chu-ky-cho"),
    (Method::POST, "/api/v1/dia-ban/{}/tep/thieu"),
    (Method::PUT, "/api/v1/dia-ban/{}/tep/{}"),
    (Method::POST, "/api/v1/dia-ban/{}/don"),
    (Method::POST, "/api/v1/dia-ban/{}/tripod/bat"),
    (Method::POST, "/api/v1/dia-ban/{}/tripod/tat"),
    (Method::GET, "/api/v1/dia-ban/{}/tripod/lenh"),
    (Method::POST, "/api/v1/tripod/lenh/{}/anh"),
    (Method::POST, "/api/v1/tripod/lenh/{}/loi"),
    (Method::GET, "/api/v1/dia-ban/{}/ban-do/dien-thoai"),
    (Method::GET, "/api/v1/dia-ban/{}/ban-do/dien-thoai/to"),
];

/// xac_thuc.CAU_CAI_MAY_THO
const CAU_CAI_MAY_THO: &str = "Mã cài máy thợ chỉ dùng để bộ cài banin-cai cấp khóa thợ.";
/// xac_thuc.TUYEN_CUA_CAI_MAY_THO — cùng cách viết mẫu với [`TUYEN_CUA_DIEN_THOAI`]; test_phien_dien_thoai.py so.
const TUYEN_CUA_CAI_MAY_THO: &[(Method, &str)] = &[
    (Method::POST, "/api/v1/quan-tri/may-tho"),
    (Method::POST, "/api/v1/quan-tri/thiet-bi/{}/thu-hoi"),
    (Method::POST, "/api/v1/dang-xuat"),
];

/// Yêu cầu nằm trong [`TUYEN_CUA_DIEN_THOAI`] (xac_thuc.tuyen_cua_dien_thoai).
fn tuyen_cua_dien_thoai(dau: &Parts) -> bool {
    trong_bang(TUYEN_CUA_DIEN_THOAI, dau)
}

fn trong_bang(bang: &[(Method, &str)], dau: &Parts) -> bool {
    bang.iter().any(|(pt, mau)| dau.method == pt && khop_mau(mau, dau.uri.path()))
}

/// Phiên điện thoại / phiên của mã cài máy thợ gọi tuyến ngoài nhóm của nó → 403 (xac_thuc._nguoi). Trong nhóm mà bản Python còn thu
/// phạm vi theo đối tượng thì nhường Python: hồ sơ Tiếp nhận của phiên điện thoại (chỉ của mình / hôm nay — tiep_nhan.thay_duoc), thu hồi
/// thiết bị của phiên bộ cài (chỉ máy thợ chính phiên đó vừa cấp — routers/quan_tri_nguoi.thu_hoi).
fn chan_phien_gioi_han(d: &Dong, dau: &Parts) -> Kq<()> {
    if d.chi_dien_thoai && !tuyen_cua_dien_thoai(dau) {
        return Err(cam(CAU_DIEN_THOAI));
    }
    if d.chi_dien_thoai && dau.uri.path().contains("/tiep-nhan") {
        return Err(Loi::Nhuong(NHUONG_DIEN_THOAI));
    }
    if d.chi_cai_may_tho && !trong_bang(TUYEN_CUA_CAI_MAY_THO, dau) {
        return Err(cam(CAU_CAI_MAY_THO));
    }
    if d.chi_cai_may_tho && dau.uri.path().ends_with("/thu-hoi") {
        return Err(Loi::Nhuong(NHUONG_CAI));
    }
    Ok(())
}
const NHUONG_DIEN_THOAI: &str = "phiên điện thoại: phạm vi hồ sơ Tiếp nhận ở Python";
const NHUONG_CAI: &str = "phiên mã cài máy thợ: thu hồi thiết bị ở Python";

fn khop_mau(mau: &str, duong: &str) -> bool {
    let (mut a, mut b) = (mau.split('/'), duong.split('/'));
    loop {
        match (a.next(), b.next()) {
            (None, None) => return true,
            (Some("{}"), Some(x)) if !x.is_empty() => {}
            (Some(m), Some(x)) if m == x => {}
            _ => return false,
        }
    }
}
const NHUONG_XOAY: &str = "tới lượt đổi chuỗi phiên web (Python đổi, gắn header chuỗi mới)";
/// xac_thuc.TUYEN_XOAY — tuyến GET duy nhất đổi chuỗi phiên web (test_cua_rust_phien_web.py so).
const TUYEN_XOAY: &str = "/api/v1/dia-ban";

/// Tới lượt đổi chuỗi ở yêu cầu này (xac_thuc._xoay) → cửa nhường Python.
fn toi_luot_xoay(d: &Dong, dau: &Parts) -> bool {
    d.can_xoay && dau.method == Method::GET && dau.uri.path() == TUYEN_XOAY
}

/// Dòng của TIM_PHIEN.
struct Dong {
    phien_id: i64,
    loai: String,
    khoa: bool,
    chi_dien_thoai: bool,
    chi_cai_may_tho: bool,
    can_ghi: bool,
    can_gia_han: bool,
    can_gia_han_tho: bool,
    can_xoay: bool,
    ai: Ai,
}

async fn tim(kn: &mut PgConnection, bam: &str, han_web_gio: i32) -> Kq<Dong> {
    let Some(r) = sqlx::query(TIM_PHIEN).bind(bam).bind(han_web_gio).fetch_optional(kn).await? else {
        return Err(api(
            StatusCode::UNAUTHORIZED,
            CHUA_DANG_NHAP,
            "Phiên đăng nhập đã hết hạn hoặc thiết bị đã bị thu hồi — đăng nhập lại.",
            None,
        ));
    };
    Ok(Dong {
        phien_id: r.try_get("phien_id")?,
        loai: r.try_get("loai")?,
        khoa: r.try_get("khoa")?,
        chi_dien_thoai: r.try_get("chi_dien_thoai")?,
        chi_cai_may_tho: r.try_get("chi_cai_may_tho")?,
        can_ghi: r.try_get("can_ghi")?,
        can_gia_han: r.try_get("can_gia_han")?,
        can_gia_han_tho: r.try_get("can_gia_han_tho")?,
        can_xoay: r.try_get("can_xoay")?,
        ai: Ai {
            nguoi_id: r.try_get("nguoi_id")?,
            email: r.try_get("email")?,
            ho_ten: r.try_get("ho_ten")?,
            vai: r.try_get("vai")?,
            nguoi_phien_ban: r.try_get("phien_ban")?,
            thiet_bi_id: r.try_get("thiet_bi_id")?,
        },
    })
}

/// xac_thuc.nguoi_hien_tai. `cho_tho`: tuyến nằm trong TUYEN_CUA_THO. `chi_doc`: không ghi gì (chạy kèm để so).
pub async fn vao(app: &UngDung, dau: &Parts, cho_tho: bool, chi_doc: bool) -> Kq<(KetNoi, Ai)> {
    let ban = kiem_ban_app(dau, app.cau_hinh.ban_toi_thieu)?;
    vao_voi_ban(app, dau, ban, cho_tho, chi_doc).await
}

/// xac_thuc.nguoi_moi_ban: như [`vao`] nhưng không chặn app cũ (426) — tuyến app dùng để tự cập nhật (gói mã).
pub async fn vao_moi_ban(app: &UngDung, dau: &Parts, cho_tho: bool) -> Kq<(KetNoi, Ai)> {
    let ban = kiem_ban_app(dau, 0)?;
    vao_voi_ban(app, dau, ban, cho_tho, false).await
}

async fn vao_voi_ban(app: &UngDung, dau: &Parts, ban: Option<i32>, cho_tho: bool, chi_doc: bool) -> Kq<(KetNoi, Ai)> {
    let chuoi = chuoi_phien(dau)?;
    if chuoi.is_empty() {
        return Err(api(StatusCode::UNAUTHORIZED, CHUA_DANG_NHAP, "Chưa đăng nhập.", None));
    }
    let bam = bam_hex(chuoi.as_bytes());
    let han = app.cau_hinh.han_phien_web_gio;
    let mut kn = KetNoi::Thuong(app.be.acquire().await?);
    let mut d = tim(&mut kn, &bam, han).await?;
    if (d.can_ghi || d.can_gia_han || d.can_gia_han_tho) && !d.khoa && !chi_doc {
        // phải ghi (vài phút một lần): đọc lại trong giao dịch, ghi cùng câu điều kiện như bản Python
        drop(kn);
        kn = KetNoi::GiaoDich(app.be.begin().await?);
        d = tim(&mut kn, &bam, han).await?;
    }
    if d.khoa {
        return Err(api(
            StatusCode::FORBIDDEN,
            CHUA_DUOC_CAP,
            "Tài khoản đã bị khóa — liên hệ quản trị.",
            None,
        ));
    }
    if d.loai == "tho" && !cho_tho {
        return Err(cam("Khóa máy thợ chỉ dùng để nhận và làm việc trong hàng đợi."));
    }
    chan_phien_gioi_han(&d, dau)?;
    if toi_luot_xoay(&d, dau) {
        return Err(Loi::Nhuong(NHUONG_XOAY));
    }
    if let KetNoi::GiaoDich(gd) = &mut kn {
        sqlx::query(GHI_DUNG_CUOI)
            .bind(d.ai.thiet_bi_id)
            .bind(ban)
            .execute(&mut **gd)
            .await?;
        if (d.loai == "web" || d.chi_dien_thoai) && !d.chi_cai_may_tho {
            sqlx::query(GIA_HAN_WEB).bind(d.phien_id).bind(han).execute(&mut **gd).await?;
        } else if d.loai == "tho" && !d.chi_cai_may_tho {
            sqlx::query(GIA_HAN_THO).bind(d.phien_id).execute(&mut **gd).await?;
        }
    }
    Ok((kn, d.ai))
}

/// Địa bàn có không (404) và người này được xem không (403) — phien.get(DiaBan) rồi xac_thuc.kiem_quyen(…, 'xem'). → được sửa không.
pub async fn dia_ban_duoc_xem(kn: &mut PgConnection, ai: &Ai, dia_ban_id: i64) -> Kq<bool> {
    dia_ban(kn, ai, dia_ban_id, false).await
}

/// Như [`dia_ban_duoc_xem`] với quyền sửa.
pub async fn dia_ban_duoc_sua(kn: &mut PgConnection, ai: &Ai, dia_ban_id: i64) -> Kq<bool> {
    dia_ban(kn, ai, dia_ban_id, true).await
}

async fn dia_ban(kn: &mut PgConnection, ai: &Ai, dia_ban_id: i64, can_sua: bool) -> Kq<bool> {
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(dia_ban_id)
        .fetch_one(&mut *kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    kiem_quyen(kn, ai, dia_ban_id, can_sua).await
}

/// xac_thuc.kiem_quyen: không được → 403. → được sửa không.
pub async fn kiem_quyen(kn: &mut PgConnection, ai: &Ai, dia_ban_id: i64, can_sua: bool) -> Kq<bool> {
    if ai.la_admin() {
        return Ok(true);
    }
    let vai: Option<String> = sqlx::query_scalar("SELECT vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
        .bind(ai.nguoi_id)
        .bind(dia_ban_id)
        .fetch_optional(kn)
        .await?;
    let sua = vai.as_deref() == Some("sua");
    match vai {
        _ if can_sua && !sua => Err(cam("Bạn không có quyền sửa ở địa bàn này.")),
        None => Err(cam("Bạn không có quyền xem ở địa bàn này.")),
        Some(_) => Ok(sua),
    }
}

/// Giá trị header chữ ASCII; ký tự khác thì để Python đọc.
fn chu<'a>(dau: &'a Parts, ten: &str) -> Kq<Option<&'a str>> {
    dau.headers
        .get(ten)
        .map(|v| v.to_str().map_err(|_| Loi::Nhuong("header không phải ASCII")))
        .transpose()
}

/// xac_thuc.kiem_ban_app
pub(crate) fn kiem_ban_app(dau: &Parts, toi_thieu: i64) -> Kq<Option<i32>> {
    let Some(v) = chu(dau, "x-banin-ban")? else { return Ok(None) };
    let v = v.trim();
    let ban = if v.is_empty() || !v.bytes().all(|b| b.is_ascii_digit()) {
        None
    } else {
        Some(v.parse::<i32>().map_err(|_| Loi::Nhuong("mã bản app quá lớn"))?)
    };
    if toi_thieu != 0 && ban.is_none_or(|b| i64::from(b) < toi_thieu) {
        let cau = "App đã cũ — cập nhật bản mới rồi mở lại.";
        return Err(api(
            StatusCode::UPGRADE_REQUIRED,
            CAN_CAP_NHAT,
            cau,
            Some(("ban_toi_thieu", toi_thieu.into())),
        ));
    }
    Ok(ban)
}

/// xac_thuc.chuoi_phien: chuỗi sau "Bearer " → "" khi không có.
fn chuoi_phien(dau: &Parts) -> Kq<&str> {
    let v = chu(dau, AUTHORIZATION.as_str())?.unwrap_or_default();
    Ok(match v.split_once(' ') {
        Some((loai, con)) if loai.eq_ignore_ascii_case("bearer") => con.trim(),
        _ => "",
    })
}

/// xac_thuc.nguoi_hien_tai cho tuyến ghi (tuyen_ghi.rs): mọi thứ trên kết nối của giao dịch yêu cầu — lỗi ở bước sau thì hủy cả hai lệnh ghi
/// lần dùng cuối / gia hạn như bản Python. `cho_tho`: tuyến nằm trong TUYEN_CUA_THO. → (người gọi, id phiên đăng nhập, là thiết bị máy thợ).
pub async fn vao_ghi(app: &UngDung, dau: &Parts, kn: &mut PgConnection, cho_tho: bool) -> Kq<(Ai, i64, bool)> {
    let ban = kiem_ban_app(dau, app.cau_hinh.ban_toi_thieu)?;
    let chuoi = chuoi_phien(dau)?;
    if chuoi.is_empty() {
        return Err(api(StatusCode::UNAUTHORIZED, CHUA_DANG_NHAP, "Chưa đăng nhập.", None));
    }
    let han = app.cau_hinh.han_phien_web_gio;
    let d = tim(&mut *kn, &bam_hex(chuoi.as_bytes()), han).await?;
    if d.khoa {
        return Err(api(
            StatusCode::FORBIDDEN,
            CHUA_DUOC_CAP,
            "Tài khoản đã bị khóa — liên hệ quản trị.",
            None,
        ));
    }
    let tho = d.loai == "tho";
    if tho && !cho_tho {
        return Err(cam("Khóa máy thợ chỉ dùng để nhận và làm việc trong hàng đợi."));
    }
    chan_phien_gioi_han(&d, dau)?;
    if toi_luot_xoay(&d, dau) {
        return Err(Loi::Nhuong(NHUONG_XOAY));
    }
    sqlx::query(GHI_DUNG_CUOI)
        .bind(d.ai.thiet_bi_id)
        .bind(ban)
        .execute(&mut *kn)
        .await?;
    if (d.loai == "web" || d.chi_dien_thoai) && !d.chi_cai_may_tho {
        sqlx::query(GIA_HAN_WEB).bind(d.phien_id).bind(han).execute(&mut *kn).await?;
    } else if tho && !d.chi_cai_may_tho {
        sqlx::query(GIA_HAN_THO).bind(d.phien_id).execute(&mut *kn).await?;
    }
    Ok((d.ai, d.phien_id, tho))
}

#[cfg(test)]
mod test {
    use hyper::Request;

    use super::*;

    fn dau(ten: &str, gt: &[u8]) -> Parts {
        Request::builder().header(ten, gt).body(()).unwrap().into_parts().0
    }

    #[test]
    fn chuoi_phien_nhu_python() {
        for (gt, ra) in [
            ("Bearer abc", "abc"),
            ("bEaReR   abc ", "abc"),
            ("Basic abc", ""),
            ("Bearer", ""),
            ("", ""),
            ("Bearer a b", "a b"),
        ] {
            assert_eq!(chuoi_phien(&dau("authorization", gt.as_bytes())).unwrap(), ra, "{gt:?}");
        }
        assert!(matches!(chuoi_phien(&dau("authorization", b"Bearer \xe1")), Err(Loi::Nhuong(_))));
    }

    #[test]
    fn ban_app() {
        let ban = |gt: &str, toi_thieu| kiem_ban_app(&dau("x-banin-ban", gt.as_bytes()), toi_thieu);
        assert_eq!(ban(" 12 ", 0).unwrap(), Some(12));
        assert_eq!(ban("x", 0).unwrap(), None);
        assert_eq!(ban("12", 12).unwrap(), Some(12));
        for (gt, toi_thieu) in [("11", 12), ("x", 12), ("", 12)] {
            assert!(matches!(
                ban(gt, toi_thieu),
                Err(Loi::Api {
                    status: StatusCode::UPGRADE_REQUIRED,
                    ..
                })
            ));
        }
        assert!(matches!(ban("99999999999", 0), Err(Loi::Nhuong(_))));
        assert_eq!(kiem_ban_app(&dau("khac", b"1"), 12).unwrap(), None);
    }

    #[test]
    fn tuyen_dien_thoai_khop_dung_mau() {
        let yc = |pt: &str, duong: &str| Request::builder().method(pt).uri(duong).body(()).unwrap().into_parts().0;
        for (pt, duong) in [
            ("GET", "/api/v1/dia-ban"),
            ("GET", "/api/v1/dia-ban/7/tiep-nhan?cua_toi=1"),
            ("PUT", "/api/v1/dia-ban/7/tep/abc"),
            ("GET", "/api/v1/tiep-nhan/3/trang/9/anh?canh=320"),
            ("POST", "/api/v1/tripod/lenh/lenh-1/anh"),
        ] {
            assert!(tuyen_cua_dien_thoai(&yc(pt, duong)), "{pt} {duong}");
        }
        for (pt, duong) in [
            ("GET", "/api/v1/toi"),
            ("POST", "/api/v1/dia-ban"),
            ("GET", "/api/v1/dia-ban/7/tiep-nhan/tim"),
            ("GET", "/api/v1/dia-ban//tiep-nhan"),
            ("GET", "/api/v1/dia-ban/7"),
            ("GET", "/api/v1/tiep-nhan/3/trang/9/anh/x"),
            ("POST", "/api/v1/quan-tri/may-tho"),
            ("GET", "/api/v1/su-kien"),
        ] {
            assert!(!tuyen_cua_dien_thoai(&yc(pt, duong)), "{pt} {duong}");
        }
    }

    #[test]
    fn tuyen_cai_may_tho_chi_dung_ba_tuyen() {
        let yc = |pt: &str, duong: &str| Request::builder().method(pt).uri(duong).body(()).unwrap().into_parts().0;
        let co = |pt: &str, duong: &str| trong_bang(TUYEN_CUA_CAI_MAY_THO, &yc(pt, duong));
        assert!(
            co("POST", "/api/v1/quan-tri/may-tho") && co("POST", "/api/v1/quan-tri/thiet-bi/11/thu-hoi") && co("POST", "/api/v1/dang-xuat")
        );
        for (pt, duong) in [
            ("GET", "/api/v1/quan-tri/may-tho"),
            ("GET", "/api/v1/quan-tri/thiet-bi"),
            ("POST", "/api/v1/quan-tri/nguoi-dung"),
            ("GET", "/api/v1/toi"),
            ("GET", "/api/v1/dia-ban"),
            ("POST", "/api/v1/ma-ghep"),
        ] {
            assert!(!co(pt, duong), "{pt} {duong}");
        }
    }
}
