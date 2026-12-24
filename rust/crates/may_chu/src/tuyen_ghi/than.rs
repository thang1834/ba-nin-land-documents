//! Thân JSON của tuyến ghi, đọc như FastAPI + pydantic 2 (chế độ lax) — và lỗi 422 cùng dạng `loi.gan_bo_bat_loi`:
//! `{"loi": "Dữ liệu gửi lên thiếu hoặc sai kiểu: a, b", "ma": "du_lieu_sai", "truong": ["a", "b"]}`, trường theo thứ tự khai của mô hình.
//!
//! Bản Rust chỉ tự trả lời chỗ chắc chắn trùng pydantic: thiếu trường bắt buộc, chữ sai độ dài / mẫu, chữ hay Literal gặp kiểu khác, null ở
//! trường không nhận null, danh sách / từ điển gặp kiểu khác hẳn. Còn lại — JSON không đọc được (FastAPI trả 422 kèm vị trí ký tự hay 400),
//! Content-Type lạ, thân rỗng, số pydantic tự đổi kiểu ("5", 5.0, true), lỗi lồng bên trong danh sách, chữ có NUL (PostgreSQL từ chối) —
//! đều nhường Python.

use std::fmt;
use std::sync::LazyLock;

use hyper::StatusCode;
use hyper::header;
use hyper::http::request::Parts;
use regex::Regex;
use serde::Deserializer;
use serde::de::{MapAccess, Visitor};
use serde_json::value::RawValue;

use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api};

/// Giá trị của một trường: không gửi, null, có giá trị, hay đã sai (đã ghi lỗi / đã đánh dấu nhường).
pub enum Co<T> {
    Thieu,
    Rong,
    Gt(T),
    Loi,
}

/// Ràng buộc của trường chữ (Field(min_length, max_length, pattern)): độ dài tính theo mã ký tự như len() của Python; mẫu theo crate regex
/// — cùng bộ máy pydantic-core dùng.
pub struct Chu {
    pub it: usize,
    pub nhieu: usize,
    pub mau: Option<&'static LazyLock<Option<Regex>>>,
}

pub const CHU_TU_DO: Chu = Chu {
    it: 0,
    nhieu: usize::MAX,
    mau: None,
};

pub struct Than {
    /// Trường theo thứ tự gửi lên (khóa lặp: giá trị sau, chỗ của lần đầu — dict của Python); tuyến `extra='forbid'` cần thứ tự này
    /// để báo trường lạ đúng thứ tự pydantic.
    truong: Vec<(String, Box<RawValue>)>,
    sai: Vec<String>,
    nhuong: Option<&'static str>,
}

/// Python đọc số nguyên quá 4300 chữ số là lỗi (sys.int_info) — FastAPI trả 400; serde_json đọc được. Dãy chữ số dài như vậy: nhường.
const DAY_SO_TOI_DA: usize = 4000;

impl Than {
    /// Tuyến không có thân (chỉ tham số truy vấn): nơi gom lỗi 422.
    pub fn rong() -> Self {
        Self {
            truong: Vec::new(),
            sai: Vec::new(),
            nhuong: None,
        }
    }

    pub fn doc(dau: &Parts, than: &[u8]) -> Kq<Self> {
        if !la_json(dau)? {
            return Err(Loi::Nhuong("Content-Type không phải JSON"));
        }
        if than.is_empty() {
            return Err(Loi::Nhuong("thân rỗng"));
        }
        if than.split(|b| !b.is_ascii_digit()).any(|d| d.len() > DAY_SO_TOI_DA) {
            return Err(Loi::Nhuong("dãy chữ số quá dài"));
        }
        // khóa lặp: giá trị sau thắng, chỗ của lần đầu, như dict của json.loads
        let cap: CapCoThuTu = serde_json::from_slice(than).map_err(|_| Loi::Nhuong("thân không phải đối tượng JSON đọc được"))?;
        Ok(Self {
            truong: gom_khoa(cap.0),
            sai: Vec::new(),
            nhuong: None,
        })
    }

    /// Trường `ten` sai (một lỗi pydantic ở loc = (ten,)).
    pub fn sai(&mut self, ten: &'static str) {
        self.sai.push(ten.to_string());
    }

    /// Trường sai với loc dựng lúc chạy (`ban_ghi.0.ho_ten` — trường lạ / lỗi lồng của mô hình `extra='forbid'`).
    pub fn sai_dong(&mut self, ten: String) {
        self.sai.push(ten);
    }

    /// Khóa đã gửi, theo thứ tự gửi lên — tuyến `extra='forbid'` đối chiếu với danh sách trường của mô hình.
    pub fn khoa(&self) -> impl Iterator<Item = &str> {
        self.truong.iter().map(|(k, _)| k.as_str())
    }

    /// Nhường cả yêu cầu cho Python (trường tuyến không tự làm).
    pub fn nhuong_vi(&mut self, vi: &'static str) {
        self.nhuong.get_or_insert(vi);
    }

    fn nhuong<T>(&mut self, vi: &'static str) -> Co<T> {
        self.nhuong.get_or_insert(vi);
        Co::Loi
    }

    fn sai_co<T>(&mut self, ten: &'static str) -> Co<T> {
        self.sai(ten);
        Co::Loi
    }

    /// (chữ đầu, giá trị thô) của trường; None khi không gửi.
    fn tho(&self, ten: &str) -> Option<(u8, &RawValue)> {
        let v = self.tho_gt(ten)?;
        Some((v.get().trim_start().bytes().next().unwrap_or(b' '), v))
    }

    /// Giá trị thô của trường (mô hình lồng nhau tuyến tự đọc); None khi không gửi.
    pub fn tho_gt(&self, ten: &str) -> Option<&RawValue> {
        self.truong.iter().find(|(k, _)| k == ten).map(|(_, v)| &**v)
    }

    /// Chuỗi JSON → String; NUL hay surrogate lẻ → None (nhường).
    fn chuoi(v: &RawValue) -> Option<String> {
        serde_json::from_str::<String>(v.get()).ok().filter(|s| !s.contains('\0'))
    }

    pub fn chu(&mut self, ten: &'static str, rb: &Chu) -> Co<String> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'"', v)) => {
                let Some(s) = Self::chuoi(v) else {
                    return self.nhuong("chữ có NUL hay surrogate lẻ");
                };
                let dai = s.chars().count();
                let khop = match rb.mau {
                    None => true,
                    Some(m) => match m.as_ref() {
                        Some(m) => m.is_match(&s),
                        None => return self.nhuong("mẫu regex không dịch được"),
                    },
                };
                if dai < rb.it || dai > rb.nhieu || !khop {
                    return self.sai_co(ten);
                }
                Co::Gt(s)
            }
            Some(_) => self.sai_co(ten), // string_type
        }
    }

    /// Literal[...]: chữ ngoài danh sách hay kiểu khác → literal_error.
    pub fn chon(&mut self, ten: &'static str, cac: &[&'static str]) -> Co<&'static str> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'"', v)) => match Self::chuoi(v) {
                None => self.nhuong("chữ có NUL hay surrogate lẻ"),
                Some(s) => match cac.iter().find(|c| **c == s) {
                    Some(c) => Co::Gt(c),
                    None => self.sai_co(ten),
                },
            },
            Some(_) => self.sai_co(ten),
        }
    }

    /// int vừa khoảng [nho, lon] (cột của CSDL). Chỉ nhận số nguyên viết thường; pydantic còn đổi "5", 5.0, true → nhường.
    pub fn so(&mut self, ten: &'static str, nho: i64, lon: i64) -> Co<i64> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((_, v)) => {
                let t = v.get().trim();
                let nguyen = !t.is_empty() && t.trim_start_matches('-').bytes().all(|b| b.is_ascii_digit());
                match t.parse::<i64>() {
                    Ok(s) if nguyen && (nho..=lon).contains(&s) => Co::Gt(s),
                    _ => self.nhuong("số pydantic tự đổi kiểu hay ngoài khoảng"),
                }
            }
        }
    }

    /// bool: chỉ true / false; pydantic còn nhận 0, 1, "yes"… → nhường.
    pub fn co_khong(&mut self, ten: &'static str) -> Co<bool> {
        match self.tho(ten).map(|(_, v)| v.get().trim()) {
            None => Co::Thieu,
            Some("null") => Co::Rong,
            Some("true") => Co::Gt(true),
            Some("false") => Co::Gt(false),
            Some(_) => self.nhuong("có / không viết lạ"),
        }
    }

    /// list[str]: không phải mảng → list_type; phần tử không phải chữ → lỗi lồng (nhường).
    pub fn ds_chu(&mut self, ten: &'static str) -> Co<Vec<String>> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'[', v)) => match mang_chu(v) {
                Some(ds) => Co::Gt(ds),
                None => self.nhuong("danh sách có phần tử không phải chữ"),
            },
            Some(_) => self.sai_co(ten),
        }
    }

    /// dict[str, list[str]] giữ thứ tự khóa (khóa lặp: giá trị sau, chỗ của lần đầu — dict của Python).
    pub fn tu_dien(&mut self, ten: &'static str) -> Co<Vec<(String, Vec<String>)>> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'{', v)) => {
                let cap = serde_json::from_str::<CapCoThuTu>(v.get()).ok().and_then(|c| {
                    let mut ra: Vec<(String, Vec<String>)> = Vec::with_capacity(c.0.len());
                    for (k, v) in c.0 {
                        if k.contains('\0') {
                            return None;
                        }
                        let ds = mang_chu(&v)?;
                        match ra.iter_mut().find(|x| x.0 == k) {
                            Some(x) => x.1 = ds,
                            None => ra.push((k, ds)),
                        }
                    }
                    Some(ra)
                });
                match cap {
                    Some(ra) => Co::Gt(ra),
                    None => self.nhuong("từ điển có giá trị không phải danh sách chữ"),
                }
            }
            Some(_) => self.sai_co(ten),
        }
    }

    /// `dict` (Any bên trong): đối tượng JSON → chữ JSON như `json.dumps` của dict Python đọc từ thân (số thực viết như Python, NUL /
    /// surrogate lẻ → nhường: PostgreSQL từ chối); kiểu khác → dict_type.
    pub fn dict_py(&mut self, ten: &'static str) -> Co<String> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'{', v)) => match J::doc(v.get()).and_then(|j| j.dumps()) {
                Ok(s) if !s.contains(r"\u0000") => Co::Gt(s),
                _ => self.nhuong("dict có chữ / số bản Rust không ghi trùng Python"),
            },
            Some(_) => self.sai_co(ten),
        }
    }

    /// Mô hình lồng (đối tượng JSON) → thân con để đọc các trường của nó; lỗi bên trong báo bằng [`Than::nhan_con`].
    pub fn con(&mut self, ten: &'static str) -> Co<Than> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'{', v)) => match Self::doi_tuong(v) {
                Some(c) => Co::Gt(c),
                None => self.nhuong("mô hình lồng đọc không được"),
            },
            Some(_) => self.nhuong("mô hình lồng gặp kiểu khác"),
        }
    }

    /// list[mô hình]: không phải mảng → list_type; phần tử không phải đối tượng → lỗi lồng (nhường).
    pub fn ds_con(&mut self, ten: &'static str) -> Co<Vec<Than>> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'[', v)) => {
                let ds = serde_json::from_str::<Vec<Box<RawValue>>>(v.get())
                    .ok()
                    .and_then(|ds| ds.iter().map(|x| Self::doi_tuong(x)).collect::<Option<Vec<_>>>());
                match ds {
                    Some(ds) => Co::Gt(ds),
                    None => self.nhuong("danh sách có phần tử không phải đối tượng"),
                }
            }
            Some(_) => self.sai_co(ten),
        }
    }

    /// dict[str, str] giữ thứ tự khóa (khóa lặp: giá trị sau, chỗ của lần đầu); `it_nhat` = Field(min_length) — ít hơn thì lỗi của trường.
    /// Giá trị không phải chữ → lỗi lồng (nhường).
    pub fn tu_dien_chu(&mut self, ten: &'static str, it_nhat: usize) -> Co<Vec<(String, String)>> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'{', v)) => {
                let cap = serde_json::from_str::<CapCoThuTu>(v.get()).ok().and_then(|c| {
                    let mut ra: Vec<(String, String)> = Vec::with_capacity(c.0.len());
                    for (k, v) in c.0 {
                        let gt = Self::chuoi(&v).filter(|_| v.get().trim_start().starts_with('"'))?;
                        if k.contains('\0') {
                            return None;
                        }
                        match ra.iter_mut().find(|x| x.0 == k) {
                            Some(x) => x.1 = gt,
                            None => ra.push((k, gt)),
                        }
                    }
                    Some(ra)
                });
                match cap {
                    Some(ra) if ra.len() < it_nhat => self.sai_co(ten),
                    Some(ra) => Co::Gt(ra),
                    None => self.nhuong("từ điển có giá trị không phải chữ"),
                }
            }
            Some(_) => self.sai_co(ten),
        }
    }

    /// Chữ JSON của một đối tượng (dict đã lưu trong CSDL) đọc như thân của mô hình pydantic; không phải đối tượng → None.
    pub fn tu_chu(s: &str) -> Option<Than> {
        Self::doi_tuong(&serde_json::from_str::<Box<RawValue>>(s).ok()?)
    }

    fn doi_tuong(v: &RawValue) -> Option<Than> {
        let cap: CapCoThuTu = serde_json::from_str(v.get()).ok()?;
        Some(Self {
            truong: gom_khoa(cap.0),
            sai: Vec::new(),
            nhuong: None,
        })
    }

    /// Đọc xong một thân con: lỗi bên trong (pydantic báo ở loc lồng) → nhường, bản Rust không viết lại dạng lỗi đó.
    pub fn nhan_con(&mut self, con: Than) {
        if con.nhuong.is_some() || !con.sai.is_empty() {
            self.nhuong.get_or_insert("lỗi lồng trong mô hình con");
        }
    }

    /// Như [`Than::nhan_con`] nhưng tuyến viết lại được loc lồng (`ban_ghi.0.tb`): lỗi của thân con thành lỗi của thân này
    /// với tiền tố `tien_to`, giữ thứ tự; chỗ thân con phải nhường thì cả yêu cầu nhường.
    pub fn nhan_con_tien_to(&mut self, con: Than, tien_to: &str) {
        if let Some(vi) = con.nhuong {
            self.nhuong.get_or_insert(vi);
        }
        for ten in con.sai {
            self.sai.push(format!("{tien_to}.{ten}"));
        }
    }

    /// Trường danh sách sai độ dài (Field(min_length, max_length) của list).
    pub fn kiem_dai<T>(&mut self, ten: &'static str, ds: &[T], it: usize, nhieu: usize) {
        if ds.len() < it || ds.len() > nhieu {
            self.sai(ten);
        }
    }

    /// `dict` (giá trị tự do): chữ JSON nguyên văn của đối tượng. Không phải đối tượng → dict_type; có NUL / khóa `_sa…` → nhường.
    pub fn tu_dien_tho(&mut self, ten: &'static str) -> Co<String> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'{', v)) if v.get().contains("\\u0000") || crate::csdl::co_chu_sa(v.get()) => self.nhuong("dict có NUL hay khóa _sa"),
            Some((b'{', v)) => Co::Gt(v.get().to_string()),
            Some(_) => self.sai_co(ten),
        }
    }

    /// Mô hình con có các trường `str | None` theo mẫu `mau` (TepDon, …): → giá trị từng trường theo thứ tự `cac`. Không phải đối tượng →
    /// lỗi của trường; trường con sai → lỗi lồng (nhường).
    pub fn mo_hinh_chu(&mut self, ten: &'static str, cac: &[&str], mau: &LazyLock<Option<Regex>>) -> Co<Vec<Option<String>>> {
        match self.tho(ten) {
            None => Co::Thieu,
            Some((b'n', _)) => Co::Rong,
            Some((b'{', v)) => {
                let Some(m) = mau.as_ref() else {
                    return self.nhuong("mẫu regex không dịch được");
                };
                let ra = serde_json::from_str::<CapCoThuTu>(v.get()).ok().and_then(|c| {
                    cac.iter()
                        .map(|k| match c.0.iter().rev().find(|(x, _)| x == k) {
                            None => Some(None),
                            Some((_, v)) if v.get().trim() == "null" => Some(None),
                            Some((_, v)) => Self::chuoi(v)
                                .filter(|s| v.get().trim_start().starts_with('"') && m.is_match(s))
                                .map(Some),
                        })
                        .collect::<Option<Vec<_>>>()
                });
                match ra {
                    Some(ra) => Co::Gt(ra),
                    None => self.nhuong("trường con sai: lỗi lồng của pydantic"),
                }
            }
            Some(_) => self.sai_co(ten),
        }
    }

    /// Trường bắt buộc không nhận null (str, int, Literal không Optional).
    pub fn bat_buoc<T: Default>(&mut self, ten: &'static str, co: Co<T>) -> T {
        match co {
            Co::Gt(v) => v,
            Co::Thieu | Co::Rong => {
                self.sai(ten);
                T::default()
            }
            Co::Loi => T::default(),
        }
    }

    /// Trường có mặc định, không nhận null.
    pub fn mac_dinh<T: Default>(&mut self, ten: &'static str, co: Co<T>, mac_dinh: T) -> T {
        match co {
            Co::Gt(v) => v,
            Co::Thieu => mac_dinh,
            Co::Rong => {
                self.sai(ten);
                T::default()
            }
            Co::Loi => T::default(),
        }
    }

    /// Trường `X | None`: None = không gửi, Some(None) = null (model_dump(exclude_unset=True) phân biệt hai trường hợp).
    pub fn hay_rong<T>(co: Co<T>) -> Option<Option<T>> {
        match co {
            Co::Thieu | Co::Loi => None,
            Co::Rong => Some(None),
            Co::Gt(v) => Some(Some(v)),
        }
    }

    /// Hết các trường: có chỗ phải nhường → Python; có lỗi → 422.
    pub fn xong(self) -> Kq<()> {
        if let Some(vi) = self.nhuong {
            return Err(Loi::Nhuong(vi));
        }
        if self.sai.is_empty() {
            return Ok(());
        }
        let cau = format!("Dữ liệu gửi lên thiếu hoặc sai kiểu: {}", self.sai.join(", "));
        Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &cau,
            Some(("truong", self.sai.into())),
        ))
    }
}

/// FastAPI đọc thân bằng json.loads khi Content-Type là application/json, application/*+json. Không có Content-Type thì không đọc
/// (strict_content_type mặc định của FastAPI 0.162: thân thành bytes, pydantic báo 422 sau xác thực).
fn la_json(dau: &Parts) -> Kq<bool> {
    let Some(loai) = dau.headers.get(header::CONTENT_TYPE) else {
        return Ok(false);
    };
    let loai = loai.to_str().map_err(|_| Loi::Nhuong("Content-Type không phải ASCII"))?;
    let chinh = loai.split(';').next().unwrap_or_default().trim().to_ascii_lowercase();
    // email.message.Message.get_content_type: không đúng một dấu '/' → text/plain (FastAPI không đọc JSON)
    if chinh.matches('/').count() != 1 {
        return Ok(false);
    }
    Ok(chinh == "application/json" || (chinh.starts_with("application/") && chinh.ends_with("+json")))
}

/// Tuyến có tham số thân: FastAPI đọc JSON TRƯỚC mọi dependency (kể cả xác thực) — JSON hỏng thì 422 (kèm vị trí ký tự) hay 400 ngay, không
/// cần đăng nhập. Bản Rust không viết lại hai lỗi đó: thân FastAPI sẽ đọc mà không chắc đọc được → nhường trước khi xác thực.
pub fn json_hong_truoc_xac_thuc(dau: &Parts, than: &[u8]) -> Kq<()> {
    if than.is_empty() || !la_json(dau)? {
        return Ok(()); // FastAPI không đọc: lỗi (nếu có) ra sau xác thực, ở Than::doc
    }
    let hong = than.split(|b| !b.is_ascii_digit()).any(|d| d.len() > DAY_SO_TOI_DA)
        || serde_json::from_slice::<serde::de::IgnoredAny>(than).is_err();
    if hong {
        return Err(Loi::Nhuong("JSON hỏng: FastAPI báo trước khi xác thực"));
    }
    Ok(())
}

/// Mảng JSON toàn chữ (không NUL) → Vec.
fn mang_chu(v: &RawValue) -> Option<Vec<String>> {
    serde_json::from_str::<Vec<Box<RawValue>>>(v.get())
        .ok()?
        .iter()
        .map(|x| x.get().starts_with('"').then(|| Than::chuoi(x)).flatten())
        .collect()
}

/// Khóa lặp: giá trị sau thắng, chỗ của lần đầu (dict của Python).
fn gom_khoa(cap: Vec<(String, Box<RawValue>)>) -> Vec<(String, Box<RawValue>)> {
    let mut ra: Vec<(String, Box<RawValue>)> = Vec::with_capacity(cap.len());
    for (k, v) in cap {
        match ra.iter_mut().find(|(x, _)| *x == k) {
            Some(x) => x.1 = v,
            None => ra.push((k, v)),
        }
    }
    ra
}

/// Đối tượng JSON → các cặp đúng thứ tự trong văn bản (kể cả khóa lặp).
struct CapCoThuTu(Vec<(String, Box<RawValue>)>);

impl<'de> serde::Deserialize<'de> for CapCoThuTu {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct V;
        impl<'de> Visitor<'de> for V {
            type Value = CapCoThuTu;
            fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                f.write_str("đối tượng JSON")
            }
            fn visit_map<A: MapAccess<'de>>(self, mut m: A) -> Result<CapCoThuTu, A::Error> {
                let mut ra = Vec::new();
                while let Some(cap) = m.next_entry::<String, Box<RawValue>>()? {
                    ra.push(cap);
                }
                Ok(CapCoThuTu(ra))
            }
        }
        d.deserialize_map(V)
    }
}

/// Mẫu regex dịch một lần; mẫu hỏng (không thể với mẫu viết sẵn) → None → nhường.
macro_rules! mau {
    ($ten:ident, $mau:literal) => {
        pub static $ten: std::sync::LazyLock<Option<regex::Regex>> = std::sync::LazyLock::new(|| regex::Regex::new($mau).ok());
    };
}
pub(crate) use mau;

#[cfg(test)]
mod test {
    use hyper::Request;

    use super::*;

    mau!(MAU_5_SO, r"^\d{5}$");

    fn doc(than: &str) -> Kq<Than> {
        let dau = Request::post("/")
            .header("content-type", "application/json")
            .body(())
            .unwrap()
            .into_parts()
            .0;
        Than::doc(&dau, than.as_bytes())
    }

    fn loi(kq: Kq<()>) -> Option<serde_json::Value> {
        match kq {
            Err(Loi::Api { than, .. }) => Some(than),
            Err(Loi::Nhuong(_)) => Some("nhuong".into()),
            _ => None,
        }
    }

    #[test]
    fn loi_422_theo_thu_tu_truong() {
        let mut t = doc(r#"{"b": 5, "c": "123456", "d": "x", "e": null}"#).unwrap();
        let ma = Chu {
            it: 1,
            nhieu: 10,
            mau: Some(&MAU_5_SO),
        };
        let a = t.chu("a", &CHU_TU_DO);
        assert_eq!(t.bat_buoc("a", a), "");
        let b = t.chu("b", &CHU_TU_DO);
        t.mac_dinh("b", b, String::new());
        let c = t.chu("c", &ma);
        assert!(Than::hay_rong(c).is_none());
        let d = t.chon("d", &["x", "y"]);
        assert_eq!(t.bat_buoc("d", d), "x");
        let e = t.so("e", 0, 10);
        t.bat_buoc("e", e);
        assert_eq!(
            loi(t.xong()),
            Some(
                serde_json::json!({"loi": "Dữ liệu gửi lên thiếu hoặc sai kiểu: a, b, c, e", "ma": "du_lieu_sai", "truong": ["a", "b", "c", "e"]})
            )
        );
    }

    #[test]
    fn khoa_giu_thu_tu_gui_va_loi_long_co_tien_to() {
        // extra='forbid': trường lạ báo theo thứ tự gửi lên; khóa lặp giá trị sau thắng, chỗ của lần đầu
        let mut t = doc(r#"{"z_la": 1, "a": "x", "m_la": 2, "a": "y"}"#).unwrap();
        assert_eq!(t.khoa().collect::<Vec<_>>(), ["z_la", "a", "m_la"]);
        let a = t.chu("a", &CHU_TU_DO);
        assert_eq!(t.bat_buoc("a", a), "y");
        for k in t.khoa().filter(|k| *k != "a").map(str::to_string).collect::<Vec<_>>() {
            t.sai_dong(k);
        }
        let mut con = doc(r#"{"tb": "TB1"}"#).unwrap();
        let tb = con.chu(
            "tb",
            &Chu {
                it: 0,
                nhieu: usize::MAX,
                mau: Some(&MAU_5_SO),
            },
        );
        con.bat_buoc("tb", tb);
        t.nhan_con_tien_to(con, "ban_ghi.0");
        assert_eq!(
            loi(t.xong()),
            Some(
                serde_json::json!({"loi": "Dữ liệu gửi lên thiếu hoặc sai kiểu: z_la, m_la, ban_ghi.0.tb", "ma": "du_lieu_sai", "truong": ["z_la", "m_la", "ban_ghi.0.tb"]})
            )
        );
    }

    #[test]
    fn nhuong_cho_pydantic_tu_doi_kieu() {
        for (than, ten) in [
            (r#"{"x": "5"}"#, "so"),
            (r#"{"x": 5.0}"#, "so"),
            (r#"{"x": true}"#, "so"),
            (r#"{"x": 99999999999}"#, "so"),
            (r#"{"x": 1}"#, "co"),
            (r#"{"x": ["a", 1]}"#, "ds"),
            (r#"{"x": {"a": [1]}}"#, "td"),
            (r#"{"x": "a\u0000"}"#, "chu"),
            (r#"{"x": "\ud800"}"#, "chu"),
        ] {
            let mut t = doc(than).unwrap();
            match ten {
                "so" => drop(t.so("x", 0, i64::from(i32::MAX))),
                "co" => drop(t.co_khong("x")),
                "ds" => drop(t.ds_chu("x")),
                "td" => drop(t.tu_dien("x")),
                _ => drop(t.chu("x", &CHU_TU_DO)),
            }
            assert_eq!(loi(t.xong()), Some("nhuong".into()), "{than}");
        }
        for than in ["", "[1]", "{", r#"{"a": NaN}"#, "\u{feff}{}"] {
            assert!(matches!(doc(than), Err(Loi::Nhuong(_))), "{than:?}");
        }
        let dau = Request::post("/")
            .header("content-type", "text/plain")
            .body(())
            .unwrap()
            .into_parts()
            .0;
        assert!(matches!(Than::doc(&dau, b"{}"), Err(Loi::Nhuong(_))));
        let dau = Request::post("/").body(()).unwrap().into_parts().0;
        assert!(matches!(Than::doc(&dau, b"{}"), Err(Loi::Nhuong(_))));
        assert!(json_hong_truoc_xac_thuc(&dau, b"{").is_ok()); // FastAPI không đọc thân không Content-Type
        let dau = Request::post("/")
            .header("content-type", "Application/Problem+JSON; charset=utf-8")
            .body(())
            .unwrap()
            .into_parts()
            .0;
        assert!(json_hong_truoc_xac_thuc(&dau, b"{").is_err());
        assert!(json_hong_truoc_xac_thuc(&dau, b"").is_ok());
        assert!(Than::doc(&dau, b"{}").is_ok());
        // hai dấu '/': email.message coi là text/plain → FastAPI không đọc JSON
        let dau = Request::post("/")
            .header("content-type", "application/a/b+json")
            .body(())
            .unwrap()
            .into_parts()
            .0;
        assert!(json_hong_truoc_xac_thuc(&dau, b"{").is_ok());
        assert!(matches!(Than::doc(&dau, b"{}"), Err(Loi::Nhuong(_))));
        let dai = format!(r#"{{"a": "{}"}}"#, "1".repeat(DAY_SO_TOI_DA + 1));
        assert!(matches!(doc(&dai), Err(Loi::Nhuong(_))));
    }

    #[test]
    fn tu_dien_giu_thu_tu_va_khoa_lap() {
        let mut t = doc(r#"{"x": {"B": ["1"], "A": [], "B": ["2"]}, "x2": [], "y": ["a", "b"], "z": "chữ"}"#).unwrap();
        let Co::Gt(td) = t.tu_dien("x") else { panic!() };
        assert_eq!(td, [("B".to_string(), vec!["2".to_string()]), ("A".to_string(), vec![])]);
        assert!(matches!(t.tu_dien("x2"), Co::Loi)); // dict_type
        let Co::Gt(ds) = t.ds_chu("y") else { panic!() };
        assert_eq!(ds, ["a", "b"]);
        assert!(matches!(t.ds_chu("z"), Co::Loi)); // list_type
        let Co::Gt(z) = t.chu(
            "z",
            &Chu {
                it: 3,
                nhieu: 3,
                mau: None,
            },
        ) else {
            panic!()
        };
        assert_eq!(z, "chữ");
        assert_eq!(loi(t.xong()).unwrap()["truong"], serde_json::json!(["x2", "z"]));
    }

    #[test]
    fn tu_dien_va_mo_hinh_con() {
        mau!(SHA, r"^[0-9a-f]{2}$");
        let mut t = doc(r#"{"a": {"x": "1", "y": "2", "x": "3"}, "b": {}, "c": [], "d": {"k": 5}, "e": {"don": "ab", "cccd": null, "x": 1}, "f": {"a": 1.0}}"#)
            .unwrap();
        let a = t.tu_dien_chu("a", 1);
        assert_eq!(t.bat_buoc("a", a), vec![("x".into(), "3".into()), ("y".into(), "2".into())]);
        let b = t.tu_dien_chu("b", 1);
        t.bat_buoc("b", b);
        let c = t.tu_dien_chu("c", 0);
        t.bat_buoc("c", c);
        let e = t.mo_hinh_chu("e", &["don", "cccd", "sau"], &SHA);
        assert_eq!(t.bat_buoc("e", e), vec![Some("ab".into()), None, None]);
        let f = t.tu_dien_tho("f");
        assert_eq!(t.bat_buoc("f", f), r#"{"a": 1.0}"#);
        assert_eq!(
            loi(t.xong()),
            Some(serde_json::json!({"loi": "Dữ liệu gửi lên thiếu hoặc sai kiểu: b, c", "ma": "du_lieu_sai", "truong": ["b", "c"]}))
        );
        for (than, ten) in [
            (r#"{"d": {"k": 5}}"#, "d"),
            (r#"{"e": {"don": "AB"}}"#, "e"),
            (r#"{"g": {"_sa": 1}}"#, "g"),
        ] {
            let mut t = doc(than).unwrap();
            match ten {
                "d" => {
                    let _ = t.tu_dien_chu("d", 0);
                }
                "e" => {
                    let _ = t.mo_hinh_chu("e", &["don"], &SHA);
                }
                _ => {
                    let _ = t.tu_dien_tho("g");
                }
            }
            assert_eq!(loi(t.xong()), Some("nhuong".into()), "{ten}");
        }
    }
}
