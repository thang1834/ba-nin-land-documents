//! Các tuyến đã chuyển. Thêm tuyến = thêm một dòng ở [`BANG`] và hàm của nó; yêu cầu nào không chắc trả lời trùng bản Python thì trả
//! [`Loi::Nhuong`], cửa chuyển sang Python.

pub(crate) mod ban_do;
mod ban_giao;
pub(crate) mod bao_cao_ngay;
pub(crate) mod buoc_1;
pub(crate) mod cau_hinh_app;
mod chia_gop;
mod chung;
mod dia_ban;
mod doi_chieu_chu;
pub(crate) mod don;
mod hoi_dap;
pub(crate) mod kiem_trung;
mod lich_su;
mod nguoi;
mod nhap;
mod nhap_don_mac_dinh;
pub(crate) mod nhat_ky;
pub(crate) mod ocr;
mod quan_tri;
mod quan_tri_thon;
mod ra_soat;
pub(crate) mod ra_soat_anh;
pub(crate) mod ra_soat_dong;
mod so_do;
mod so_sach;
pub(crate) mod so_theo_doi;
mod suc_khoe;
pub(crate) mod tho;
pub(crate) mod tien_do;
pub(crate) mod tiep_nhan;
pub(crate) mod tiep_nhan_lich_su;
mod tim;
mod tripod;
pub(crate) mod viec;
mod viec_ton;
mod web;

use std::pin::Pin;

use hyper::http::request::Parts;

use crate::UngDung;
use crate::csdl::KetNoi;
use crate::loi_api::{Kq, Loi};
use crate::xac_thuc::{self, Ai};

pub type KetQua<'a> = Pin<Box<dyn Future<Output = Kq<Vec<u8>>> + Send + 'a>>;

pub struct Tuyen {
    /// Mẫu đường dẫn; `{id}` chỉ khớp số nguyên không âm (đường dẫn khác → Python).
    pub duong: &'static str,
    /// Tên trong file công tắc.
    pub ten: &'static str,
    /// Thiết bị máy thợ được gọi (xac_thuc.TUYEN_CUA_THO).
    pub cho_tho: bool,
    /// Header thêm vào trả lời thành công (JSONResponse(…, headers=…) của bản Python).
    pub dau: &'static [(&'static str, &'static str)],
    pub lam: for<'a> fn(&'a YeuCau<'a>) -> KetQua<'a>,
}

macro_rules! tuyen {
    ($duong:literal, $lam:expr) => {
        tuyen!($duong, $lam, false)
    };
    ($duong:literal, $lam:expr, $cho_tho:literal) => {
        tuyen!($duong, $lam, $cho_tho, &[])
    };
    ($duong:literal, $lam:expr, $cho_tho:literal, $dau:expr) => {
        Tuyen {
            duong: $duong,
            ten: concat!("GET ", $duong),
            cho_tho: $cho_tho,
            dau: $dau,
            lam: |yc| Box::pin($lam(yc)),
        }
    };
}

/// Chỉ tuyến GET, chỉ đọc. GET /api/v1/suc-khoe vào đây từ đợt cắt Alembic→sqlx (12/12/2026): trước đó nó cố ý ở lại Python
/// để cap_nhat.sh và tự kiểm biết máy chủ còn phục vụ được, nhưng cap_nhat.sh gọi thẳng Python ở 127.0.0.1:8600 nên việc đưa
/// tuyến này sang Rust không đổi đường kiểm đó; tự kiểm qua Caddy vẫn thấy CSDL qua cùng câu SQL.
pub const BANG: &[Tuyen] = &[
    tuyen!("/api/v1/web/ban", web::ban),
    tuyen!("/api/v1/web/cau-hinh", web::cau_hinh),
    tuyen!("/api/v1/suc-khoe", suc_khoe::suc_khoe),
    tuyen!("/api/v1/toi", nguoi::toi, true),
    tuyen!("/api/v1/quan-tri/nguoi-dung", nguoi::danh_sach),
    tuyen!("/api/v1/quan-tri/thiet-bi", nguoi::thiet_bi),
    tuyen!("/api/v1/quan-tri/so-do", so_do::so_do),
    tuyen!("/api/v1/nhat-ky", nhat_ky::nhat_ky),
    tuyen!("/api/v1/dia-ban", dia_ban::danh_sach),
    tuyen!("/api/v1/dia-ban/{id}/thon", dia_ban::thon),
    tuyen!("/api/v1/dia-ban/{id}/vbdlis/cau-hinh", dia_ban::cau_hinh_vbdlis),
    tuyen!("/api/v1/dia-ban/{id}/viec", viec::danh_sach),
    tuyen!("/api/v1/dia-ban/{id}/viec-ton", viec_ton::tinh),
    tuyen!("/api/v1/dia-ban/{id}/phien-ocr", ra_soat::danh_sach_phien),
    tuyen!("/api/v1/phien-ocr/{id}/ra-soat", ra_soat_dong::bang),
    tuyen!("/api/v1/phien-ocr/{id}/so-nen", ra_soat_dong::so_nen),
    tuyen!("/api/v1/phien-ocr/{id}/chia-gop", chia_gop::tong_quan),
    tuyen!("/api/v1/ra-soat-dong/{id}/trang-anh", ra_soat_anh::trang_anh),
    tuyen!("/api/v1/dia-ban/{id}/ban-giao/ho-so", so_sach::ho_so_ban_giao),
    tuyen!("/api/v1/viec/{id}", viec::xem),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/tong-quan", ban_do::tong_quan),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/to", ban_do::mot_to),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/nhieu-to", ban_do::nhieu_to),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/can-quy-chu", ban_do::can_quy_chu),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/tim-chu", ban_do::tim_chu),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/thua", ban_do::the_thua),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/dien-thoai", ban_do::dien_thoai),
    tuyen!("/api/v1/dia-ban/{id}/ban-do/dien-thoai/to", ban_do::dien_thoai_to),
    tuyen!("/api/v1/viec/{id}/nhat-ky-truc-tiep", tho::nhat_ky_truc_tiep),
    tuyen!("/api/v1/nhat-ky/loc", nhat_ky::o_loc),
    tuyen!("/api/v1/nhat-ky/{id}/chi-tiet", nhat_ky::chi_tiet),
    tuyen!("/api/v1/phien-ocr/{id}/lich-su", lich_su::cua_phien),
    tuyen!("/api/v1/phien-ocr/{id}/o-da-sua", lich_su::o_da_sua),
    tuyen!("/api/v1/phien-ocr/{id}/dong-da-xoa", lich_su::dong_da_xoa),
    tuyen!("/api/v1/dia-ban/{id}/lich-su", lich_su::cua_dia_ban),
    tuyen!("/api/v1/dia-ban/{id}/da-lam", so_sach::da_lam),
    tuyen!("/api/v1/dia-ban/{id}/ban-giao", so_sach::ban_giao),
    tuyen!("/api/v1/phien-ocr/{id}/bao-cao", so_sach::bao_cao_cua_phien),
    tuyen!("/api/v1/phien-ocr/{id}/ban-giao", ban_giao::cua_phien),
    tuyen!("/api/v1/dia-ban/{id}/bao-cao-gom", ban_giao::bao_cao_gom),
    tuyen!("/api/v1/dia-ban/{id}/ban-giao-drive", ban_giao::ban_giao_drive),
    tuyen!("/api/v1/dia-ban/{id}/so-theo-doi", so_theo_doi::danh_sach),
    tuyen!("/api/v1/so-theo-doi/{id}/ho-so", so_theo_doi::ho_so),
    tuyen!("/api/v1/dia-ban/{id}/tiep-nhan", tiep_nhan::danh_sach),
    tuyen!("/api/v1/dia-ban/{id}/tiep-nhan/tim", tiep_nhan::tim),
    tuyen!("/api/v1/dia-ban/{id}/tiep-nhan/bo-sung", tiep_nhan::bo_sung),
    tuyen!("/api/v1/tiep-nhan/{id}", tiep_nhan::mot),
    tuyen!("/api/v1/tiep-nhan/{id}/nguon-gt", tiep_nhan::nguon_gt),
    tuyen!("/api/v1/tiep-nhan/{id}/lich-su", tiep_nhan_lich_su::lich_su),
    tuyen!("/api/v1/dia-ban/{id}/don", don::danh_sach),
    tuyen!("/api/v1/dia-ban/{id}/don/tim", don::tim),
    tuyen!("/api/v1/dia-ban/{id}/don/chua-ky", don::chua_ky),
    tuyen!("/api/v1/don/{id}", don::mot),
    tuyen!("/api/v1/dia-ban/{id}/don-mo", don::dang_mo),
    tuyen!("/api/v1/don-mo/{id}", don::xem_mo),
    tuyen!("/api/v1/dia-ban/{id}/tim", tim::tim),
    tuyen!("/api/v1/dia-ban/{id}/kiem-trung", kiem_trung::kiem_trung),
    tuyen!("/api/v1/quan-tri/may-tho", tho::danh_sach),
    tuyen!("/api/v1/may-tho/doi-ten", tho::doi_ten),
    tuyen!("/api/v1/may-tho/cua-toi", tho::cua_toi),
    tuyen!("/api/v1/dia-ban/{id}/ho-so-quet", tho::ho_so_quet),
    tuyen!("/api/v1/dia-ban/{id}/tep", tho::cay_tep),
    tuyen!("/api/v1/dia-ban/{id}/buoc-1/ngu-canh", buoc_1::ngu_canh),
    tuyen!("/api/v1/dia-ban/{id}/ocr/tinh-trang", ocr::tinh_trang),
    tuyen!("/api/v1/quan-tri-dia-ban/tong-quan", quan_tri::tong_quan),
    tuyen!("/api/v1/quan-tri-dia-ban/quy-doi-to", quan_tri::quy_doi_to),
    tuyen!("/api/v1/dia-ban/{id}/quan-tri-ban-do/bo", quan_tri::so_dgn),
    tuyen!("/api/v1/dia-ban/{id}/quan-tri-ban-do/bo/file", quan_tri::bang_file),
    tuyen!("/api/v1/quan-tri/truy-van-cham", so_do::truy_van_cham),
    tuyen!("/api/v1/dia-ban/{id}/tien-do", tien_do::dia_ban),
    tuyen!("/api/v1/dia-ban/{id}/tien-do/theo-thoi-gian", tien_do::theo_thoi_gian_tuyen),
    tuyen!("/api/v1/tien-do/tong-quan", tien_do::tong_quan),
    tuyen!("/api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu", doi_chieu_chu::bang, false, KHONG_LUU),
    tuyen!("/api/v1/dia-ban/{id}/tripod", tripod::tom_tat),
    tuyen!("/api/v1/hoi-dap/cau-hoi", hoi_dap::cau_hoi),
    tuyen!("/api/v1/hoi-dap/huong-dan", hoi_dap::huong_dan),
    tuyen!("/api/v1/quan-tri-dia-ban/to", quan_tri_thon::bang_to),
    tuyen!("/api/v1/quan-tri-dia-ban/thon-moi-xa", quan_tri_thon::thon_moi_xa),
    tuyen!("/api/v1/dia-ban/{id}/cau-hinh-app", cau_hinh_app::cau_hinh_app),
    tuyen!("/api/v1/su-kien", crate::su_kien::khong_dung),
    tuyen!("/api/v1/nhap/dia-ban", nhap::khai_bao),
    tuyen!("/api/v1/nhap/dia-ban/{id}/ban-do/quy-chu-sua", nhap::quy_chu_sua),
    tuyen!("/api/v1/dia-ban/{id}/bao-cao-ngay/trang-thai", bao_cao_ngay::trang_thai),
    tuyen!("/api/v1/dia-ban/{id}/bao-cao-ngay/bao-cao", bao_cao_ngay::bao_cao),
    tuyen!(
        "/api/v1/dia-ban/{id}/nhap-don/mac-dinh",
        nhap_don_mac_dinh::mac_dinh,
        false,
        KHONG_LUU
    ),
];

/// Cache-Control của trả lời mang dữ liệu cá nhân (KHONG_LUU của routers/doi_chieu_chu.py, nhap_don.py).
const KHONG_LUU: &[(&str, &str)] = &[("cache-control", "private, no-store")];

/// Tuyến khớp đường dẫn (nguyên văn, chưa giải mã %) kèm các số ở chỗ `{id}`.
pub fn tim(duong: &str) -> Option<(usize, Vec<i64>)> {
    BANG.iter().enumerate().find_map(|(i, t)| Some((i, khop(t.duong, duong)?)))
}

fn khop(mau: &str, duong: &str) -> Option<Vec<i64>> {
    let mut so = Vec::new();
    let (mut a, mut b) = (mau.split('/'), duong.split('/'));
    loop {
        match (a.next(), b.next()) {
            (None, None) => return Some(so),
            (Some("{id}"), Some(x)) => so.push(so_thuan(x)?),
            (Some(m), Some(x)) if m == x => {}
            _ => return None,
        }
    }
}

/// Số viết bằng chữ số thường và vừa bigint — dạng khác (dấu, khoảng trắng, "1_000", "5.0"…) pydantic tự hiểu, để Python đọc.
fn so_thuan(s: &str) -> Option<i64> {
    (!s.is_empty() && s.len() <= 18 && s.bytes().all(|b| b.is_ascii_digit()))
        .then(|| s.parse().ok())
        .flatten()
}

pub struct YeuCau<'a> {
    pub app: &'a UngDung,
    pub dau: &'a Parts,
    so: Vec<i64>,
    cho_tho: bool,
    chi_doc: bool,
}

impl<'a> YeuCau<'a> {
    pub fn moi(app: &'a UngDung, dau: &'a Parts, tuyen: &Tuyen, so: Vec<i64>, chi_doc: bool) -> Self {
        Self {
            app,
            dau,
            so,
            cho_tho: tuyen.cho_tho,
            chi_doc,
        }
    }

    /// Đăng nhập → kết nối CSDL của yêu cầu và người gọi.
    async fn vao(&self) -> Kq<(KetNoi, Ai)> {
        xac_thuc::vao(self.app, self.dau, self.cho_tho, self.chi_doc).await
    }

    fn id(&self) -> Kq<i64> {
        self.so.first().copied().ok_or(Loi::Nhuong("thiếu id"))
    }

    /// Có đang chạy ở chế độ `so` (chạy kèm để so với Python) không — tuyến `so-do` dùng để bỏ qua lần tự ghi số đo trước khi đọc.
    pub fn chi_doc(&self) -> bool {
        self.chi_doc
    }

    fn truy_van(&self) -> TruyVan {
        TruyVan::cua(self.dau)
    }
}

/// Tham số truy vấn; giá trị lạ hay tham số lặp → nhường Python (nó trả 422 hay hiểu theo cách của pydantic).
pub(crate) struct TruyVan(Vec<(String, String)>);

impl TruyVan {
    pub(crate) fn cua(dau: &Parts) -> Self {
        TruyVan(
            form_urlencoded::parse(dau.uri.query().unwrap_or_default().as_bytes())
                .into_owned()
                .collect(),
        )
    }

    pub(crate) fn chu(&self, ten: &str) -> Kq<Option<&str>> {
        let mut co = self.0.iter().filter(|(k, _)| k == ten);
        let gt = co.next().map(|(_, v)| v.as_str());
        if co.next().is_some() {
            Err(Loi::Nhuong("tham số lặp"))
        } else {
            Ok(gt)
        }
    }

    /// `ten in request.query_params` (kể cả `?ten` không có giá trị).
    pub(crate) fn co(&self, ten: &str) -> bool {
        self.0.iter().any(|(k, _)| k == ten)
    }

    pub(crate) fn so(&self, ten: &str) -> Kq<Option<i64>> {
        self.chu(ten)?
            .map(|v| so_thuan(v).ok_or(Loi::Nhuong("tham số không phải số thường")))
            .transpose()
    }

    fn co_khong(&self, ten: &str) -> Kq<bool> {
        match self.chu(ten)? {
            None | Some("false" | "0") => Ok(false),
            Some("true" | "1") => Ok(true),
            Some(_) => Err(Loi::Nhuong("tham số có / không viết lạ")),
        }
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn khop_duong_dan() {
        let tim = |d| tim(d).map(|(i, so)| (BANG[i].ten, so));
        assert_eq!(tim("/api/v1/toi"), Some(("GET /api/v1/toi", vec![])));
        assert_eq!(tim("/api/v1/suc-khoe"), Some(("GET /api/v1/suc-khoe", vec![])));
        assert_eq!(tim("/api/v1/dia-ban/12/viec"), Some(("GET /api/v1/dia-ban/{id}/viec", vec![12])));
        for d in [
            "/api/v1/toi/",
            "/api/v1/dia-ban/a/viec",
            "/api/v1/dia-ban/-1/viec",
            "/api/v1/dia-ban/1%32/viec",
            "/api/v1/viec/nhan",
        ] {
            assert_eq!(tim(d), None, "{d}");
        }
        for d in [
            "/api/v1/viec/9999999999999999999",
            "/api/v1/viec/",
            "/api/v1/viec/5/huy",
            "/api/v1/nhat-ky/xuat",
            "/api/v1/dia-ban/1/don/in",
            "/api/v1/tiep-nhan/1/trang/2/anh",
            "//api/v1/toi",
            "/",
        ] {
            assert_eq!(tim(d), None, "{d}");
        }
    }

    #[test]
    fn tham_so() {
        let tv = TruyVan(form_urlencoded::parse(b"a=1&b=x%20y&c=&d=1&d=2&e=true&f=-1").into_owned().collect());
        assert_eq!(tv.so("a").unwrap(), Some(1));
        assert_eq!(tv.so("khong").unwrap(), None);
        assert_eq!(tv.chu("b").unwrap(), Some("x y"));
        assert!(tv.co_khong("e").unwrap());
        for ten in ["c", "d", "f"] {
            assert!(tv.so(ten).is_err(), "{ten}");
        }
    }
}
