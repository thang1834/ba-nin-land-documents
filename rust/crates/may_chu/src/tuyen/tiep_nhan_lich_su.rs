//! trung_tam/tiep_nhan_hoan_tac.py phần đọc — GET /api/v1/tiep-nhan/{id}/lich-su (CN-11): các dòng nhat_ky của hồ sơ gộp theo lượt, mới
//! nhất trước, kèm thao tác nút Hoàn tác sẽ trả hay lý do không được. Các hàm `pub(crate)` dùng chung với tuyến Hoàn tác
//! (tuyen_ghi/tiep_nhan_hoan_tac.rs): đọc các lượt, lượt gần nhất, lý do.
//!
//! Chữ của từng việc (`chi_tiet`) theo đúng f-string của bản Python (`str()` của giá trị JSON — số qua `json_py::chu_so`); giá trị dạng lạ
//! mà bản Python sẽ in khác / lỗi (dict, mảng, chữ khi phải là số…) thì nhường.

use std::collections::{HashMap, HashSet};

use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::chung::{ten_cac_nguoi, tra};
use crate::bang_py::{TEN_HANH_DONG, TN_TEN_TRANG_THAI};
use crate::json_py::{J, chu_so};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio_vn;
use crate::xac_thuc::{Ai, kiem_quyen};

const KHONG_CO: &str = "Không có hồ sơ tiếp nhận này (có thể đã bị xóa).";
/// tiep_nhan_hoan_tac.HOAN_TAC_DUOC
const HOAN_TAC_DUOC: [&str; 12] = [
    "them_trang",
    "xoa_trang",
    "xoay_trang",
    "sua_trang",
    "doi_nhom",
    "nan_trang",
    "sua_ma",
    "doi_thon",
    "chep_gt",
    "mo_lai",
    "hoan_tat",
    "huy",
];
/// tiep_nhan_hoan_tac.TU_DONG — việc nền của máy chủ.
pub(crate) const TU_DONG: [&str; 2] = ["tu_do_gt", "goi_y_ma"];
/// tiep_nhan_hoan_tac.KHONG_DUOC
const KHONG_DUOC: [(&str, &str); 3] = [
    ("them", "Tạo hồ sơ không hoàn tác được — bấm Hủy hồ sơ nếu không cần."),
    ("chuyen", "Lần Chuyển vào OCR không hoàn tác được."),
    ("thu_hoi", "Thu hồi không hoàn tác được — bấm Chuyển vào OCR để chuyển lại."),
];
const CAU_DA_CHUYEN: &str = "Hồ sơ đã chuyển vào OCR — không hoàn tác được (Thu hồi nếu cần sửa).";
const CAU_DA_DON: &str = "Ảnh của hồ sơ đã được dọn — không hoàn tác được.";
const CAU_CU: &str = "Thao tác này làm trước khi có Hoàn tác — không hoàn tác được.";
const CAU_CHUA_CO: &str = "Chưa có thao tác nào để hoàn tác.";
const CAU_HUY: &str = "Chỉ người gửi hồ sơ này hoặc quản trị viên mới hoàn tác lần hủy được.";
/// tiep_nhan_hoan_tac.VIEC_TRANG
const VIEC_TRANG: [(&str, &str); 3] = [("doi_loai", "đổi GCN ↔ GT"), ("len", "lên một chỗ"), ("xuong", "xuống một chỗ")];

/// tiep_nhan_hoan_tac.ten: 'them' là "Tạo hồ sơ", còn lại tên của trang Nhật ký (nhat_ky_xem.TEN_HANH_DONG), không có thì nguyên mã.
pub(crate) fn ten(hanh_dong: &str) -> String {
    if hanh_dong == "them" {
        return "Tạo hồ sơ".into();
    }
    tra(TEN_HANH_DONG, hanh_dong).unwrap_or(hanh_dong).to_string()
}

// ------------------------------------------------------------------------------------------------------------ các lượt
/// Một dòng nhat_ky của hồ sơ.
pub(crate) struct Dong {
    pub(crate) hanh_dong: String,
    pub(crate) nguoi: Option<i64>,
    truoc: J,
    sau: J,
    luc: String,
}

/// Một lượt: các dòng cũ → mới.
pub(crate) struct Nhom {
    pub(crate) luot: String,
    pub(crate) dong: Vec<Dong>,
}

impl Nhom {
    pub(crate) fn hanh_dong(&self) -> Vec<&str> {
        self.dong.iter().map(|d| d.hanh_dong.as_str()).collect()
    }
}

/// tiep_nhan_hoan_tac._nhom: 400 dòng nhật ký mới nhất của hồ sơ (bỏ lượt xem giấy tờ), gộp theo lượt, lượt mới nhất trước.
pub(crate) async fn doc_nhom(kn: &mut PgConnection, ho_so_id: i64) -> Kq<Vec<Nhom>> {
    let hang = sqlx::query(concat!(
        "SELECT luot, hanh_dong, nguoi_dung_id, truoc, sau, ",
        sql_gio_vn!("luc"),
        " AS luc FROM nhat_ky
          WHERE doi_tuong = 'tn_ho_so' AND doi_tuong_id = $1 AND hanh_dong NOT IN ('xem_giay_to')
          ORDER BY id DESC LIMIT 400"
    ))
    .bind(ho_so_id.to_string())
    .fetch_all(&mut *kn)
    .await?;
    let mut cac: Vec<Nhom> = Vec::new();
    for r in &hang {
        let luot: Option<String> = r.try_get("luot")?;
        let luot = luot.ok_or(Loi::Nhuong("dòng nhật ký không có lượt"))?;
        let luc: String = r.try_get("luc")?;
        let d = Dong {
            hanh_dong: r.try_get("hanh_dong")?,
            nguoi: r.try_get("nguoi_dung_id")?,
            truoc: J::cot(r.try_get::<Option<Box<RawValue>>, _>("truoc")?)?,
            sau: J::cot(r.try_get::<Option<Box<RawValue>>, _>("sau")?)?,
            luc: format!("{luc}+07:00"),
        };
        match cac.iter_mut().find(|n| n.luot == luot) {
            Some(n) => n.dong.insert(0, d),
            None => cac.push(Nhom { luot, dong: vec![d] }),
        }
    }
    Ok(cac)
}

/// tiep_nhan_hoan_tac._da_hoan_tac: lượt mà các dòng 'hoan_tac' đã trả (sau.luot).
fn da_hoan_tac(cac: &[Nhom]) -> HashSet<&str> {
    cac.iter()
        .flat_map(|n| &n.dong)
        .filter(|d| d.hanh_dong == "hoan_tac")
        .filter_map(|d| d.sau.lay("luot").chu())
        .collect()
}

/// tiep_nhan_hoan_tac._gan_nhat: chỉ số lượt nút Hoàn tác sẽ trả — mới nhất có người làm, không phải lần hoàn tác, chưa bị hoàn tác.
pub(crate) fn gan_nhat(cac: &[Nhom]) -> Option<usize> {
    let da = da_hoan_tac(cac);
    cac.iter().position(|n| {
        let hd = n.hanh_dong();
        !(hd.contains(&"hoan_tac")
            || da.contains(n.luot.as_str())
            || n.dong.iter().all(|d| d.nguoi.is_none())
            || hd.iter().all(|x| TU_DONG.contains(x)))
    })
}

/// Phần của tn_ho_so mà lý do cần.
pub(crate) struct HsLs {
    pub(crate) id: i64,
    pub(crate) dia_ban_id: i64,
    pub(crate) trang_thai: String,
    pub(crate) nguoi_dung_id: Option<i64>,
    chuyen: J,
}

pub(crate) async fn doc_hs(kn: &mut PgConnection, id: i64) -> Kq<Option<HsLs>> {
    sqlx::query("SELECT id, dia_ban_id, trang_thai, nguoi_dung_id, chuyen FROM tn_ho_so WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
        .map(|r| {
            Ok(HsLs {
                id: r.try_get("id")?,
                dia_ban_id: r.try_get("dia_ban_id")?,
                trang_thai: r.try_get("trang_thai")?,
                nguoi_dung_id: r.try_get("nguoi_dung_id")?,
                chuyen: J::cot(r.try_get::<Option<Box<RawValue>>, _>("chuyen")?)?,
            })
        })
        .transpose()
}

/// tiep_nhan_hoan_tac._ly_do: vì sao lượt `g` không hoàn tác được — rỗng khi được.
pub(crate) async fn ly_do(kn: &mut PgConnection, ai: &Ai, h: &HsLs, cac: &[Nhom], g: Option<usize>) -> Kq<String> {
    let Some(g) = g.map(|i| &cac[i]) else {
        return Ok(CAU_CHUA_CO.into());
    };
    if h.trang_thai == "da_chuyen" {
        return Ok(CAU_DA_CHUYEN.into());
    }
    if h.chuyen.dict_hay_trong().is_err() && h.chuyen.dung() {
        return Err(Loi::Nhuong("chuyen dạng lạ"));
    }
    if h.chuyen.lay("don_anh").dung() {
        return Ok(CAU_DA_DON.into());
    }
    for d in &g.dong {
        let hd = d.hanh_dong.as_str();
        if !HOAN_TAC_DUOC.contains(&hd) && !TU_DONG.contains(&hd) {
            return Ok(tra(&KHONG_DUOC, hd).map_or_else(|| format!("{} không hoàn tác được.", ten(hd)), str::to_string));
        }
    }
    let xoa_duoc = ai.la_admin() || h.nguoi_dung_id == Some(ai.nguoi_id);
    if g.dong.iter().any(|d| d.hanh_dong == "huy") && !xoa_duoc {
        return Ok(CAU_HUY.into());
    }
    let so: i64 = sqlx::query_scalar("SELECT count(*) FROM tn_lich_su WHERE ho_so_id = $1 AND luot = $2")
        .bind(h.id)
        .bind(&g.luot)
        .fetch_one(&mut *kn)
        .await?;
    Ok(if so == 0 { CAU_CU.into() } else { String::new() })
}

// ------------------------------------------------------------------------------------------------------------ chữ của việc
/// `str(v)` của Python với giá trị JSON đơn (None / bool / số / chữ); dict, mảng → nhường.
fn chu_py(v: &J) -> Kq<String> {
    Ok(match v {
        J::Trong => "None".into(),
        J::Dung(b) => if *b { "True" } else { "False" }.into(),
        J::So(s) => chu_so(s)?,
        J::Chu(s) => s.clone(),
        J::Ds(_) | J::Dict(_) => return Err(Loi::Nhuong("giá trị nhật ký dạng lạ")),
    })
}

/// `str(d.get(khoa, mac_dinh))` — d không phải dict coi như {}.
fn lay_chu(d: &J, khoa: &str, mac_dinh: &str) -> Kq<String> {
    if d.co(khoa) { chu_py(d.lay(khoa)) } else { Ok(mac_dinh.into()) }
}

/// `str(v or mac_dinh)`
fn hoac(v: &J, mac_dinh: &str) -> Kq<String> {
    if v.dung() { chu_py(v) } else { Ok(mac_dinh.into()) }
}

/// `v or ''` đưa thẳng vào JSON trả về: phải là chữ (giá trị khác thì bản Python trả nguyên kiểu → nhường).
fn chu_hoac_rong(v: &J) -> Kq<String> {
    if !v.dung() {
        return Ok(String::new());
    }
    v.chu().map(str::to_string).ok_or(Loi::Nhuong("giá trị nhật ký không phải chữ"))
}

/// `bang.get(v, '')` với khóa chữ: chữ → tra; trống / số / bool không khớp khóa nào → ''; dict, mảng (không băm được) → nhường.
fn tra_chu<'a>(bang: &[(&str, &'a str)], v: &J) -> Kq<&'a str> {
    match v {
        J::Chu(s) => Ok(tra(bang, s).unwrap_or("")),
        J::Ds(_) | J::Dict(_) => Err(Loi::Nhuong("khóa tra dạng lạ")),
        _ => Ok(""),
    }
}

/// `nhan_trang.get(v, '')`: khóa là id trang (số nguyên); bool / số thực (bằng id khi băm) → nhường.
fn tra_trang<'a>(nhan: &'a HashMap<i64, String>, v: &J) -> Kq<&'a str> {
    match v {
        J::So(s) if !crate::json_py::la_thuc(s) => Ok(s.parse::<i64>().ok().and_then(|i| nhan.get(&i)).map_or("", String::as_str)),
        J::Chu(_) | J::Trong => Ok(""),
        _ => Err(Loi::Nhuong("id trang trong nhật ký dạng lạ")),
    }
}

fn noi(cac: &[&str], cach: &str) -> String {
    cac.iter().filter(|x| !x.is_empty()).copied().collect::<Vec<_>>().join(cach)
}

/// tiep_nhan_hoan_tac._chi_tiet
fn chi_tiet(d: &Dong, nhan: &HashMap<i64, String>) -> Kq<String> {
    let rong = J::Dict(Vec::new());
    let t = if d.truoc.la_dict() { &d.truoc } else { &rong };
    let s = if d.sau.la_dict() { &d.sau } else { &rong };
    let trang = || tra_trang(nhan, if s.co("trang") { s.lay("trang") } else { t.lay("trang") });
    let loai_stt =
        |x: &J| -> Kq<String> { Ok(loi::py::cat(&format!("{} {}", lay_chu(x, "loai", "")?, lay_chu(x, "stt", "")?)).to_string()) };
    Ok(match d.hanh_dong.as_str() {
        "them" => chu_hoac_rong(s.lay("thon"))?,
        "them_trang" => {
            let thay = if s.lay("thay").dung() { "(thay trang cũ)" } else { "" };
            let tep = if s.lay("may_tinh").dung() { "— từ file" } else { "" };
            let ls = loai_stt(s)?;
            noi(&[ls.as_str(), thay, tep], " ")
        }
        "xoa_trang" => loai_stt(t)?,
        "xoay_trang" => {
            let do_ = format!("{}°", lay_chu(s, "xoay", "0")?);
            noi(&[trang()?, do_.as_str()], " · ")
        }
        "sua_trang" => noi(&[trang()?, tra_chu(&VIEC_TRANG, s.lay("viec"))?], " · "),
        "nan_trang" => {
            let goc = if matches!(s.lay("goc"), J::Trong) {
                "lấy lại ảnh gốc"
            } else {
                ""
            };
            noi(&[trang()?, goc], " · ")
        }
        "sua_ma" => format!("{} → {}", hoac(t.lay("ma"), "(trống)")?, hoac(s.lay("ma"), "")?),
        "doi_thon" => format!("{} → {}", hoac(t.lay("thon"), "")?, hoac(s.lay("thon"), "")?),
        "chep_gt" => format!("{} trang GT", lay_chu(s, "so_trang", "0")?),
        "chuyen" => {
            if s.lay("ly_do").dung() {
                chu_hoac_rong(s.lay("ly_do"))?
            } else {
                tra_chu(TN_TEN_TRANG_THAI, s.lay("trang_thai"))?.to_string()
            }
        }
        "goi_y_ma" => chu_hoac_rong(s.lay("ma"))?,
        "hoan_tac" => match s.lay("viec") {
            v if !v.dung() => String::new(),
            J::Ds(ds) => ds
                .iter()
                .map(|x| x.chu().map(ten).ok_or(Loi::Nhuong("việc đã hoàn tác dạng lạ")))
                .collect::<Kq<Vec<_>>>()?
                .join(", "),
            _ => return Err(Loi::Nhuong("việc đã hoàn tác dạng lạ")),
        },
        _ => String::new(),
    })
}

// ------------------------------------------------------------------------------------------------------------ tuyến
#[derive(Serialize)]
struct Viec {
    hanh_dong: String,
    ten: String,
    chi_tiet: String,
}

#[derive(Serialize)]
struct ThaoTac {
    luot: String,
    luc: String,
    ai: String,
    tu_dong: bool,
    viec: Vec<Viec>,
    da_hoan_tac: bool,
    hoan_tac_duoc: bool,
}

#[derive(Serialize)]
struct HoanTac {
    luot: String,
    ten: String,
}

#[derive(Serialize)]
struct Ra {
    thao_tac: Vec<ThaoTac>,
    hoan_tac: Option<HoanTac>,
    ly_do: String,
}

/// GET /api/v1/tiep-nhan/{id}/lich-su — quyền xem (routers/tiep_nhan.lich_su_ho_so → tiep_nhan_hoan_tac.lich_su_ho_so).
pub async fn lich_su(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let h = doc_hs(&mut kn, id).await?.ok_or_else(|| khong_co(KHONG_CO))?;
    kiem_quyen(&mut kn, &ai, h.dia_ban_id, false).await?;
    let cac = doc_nhom(&mut kn, id).await?;
    let g = gan_nhat(&cac);
    let ly_do = ly_do(&mut kn, &ai, &h, &cac, g).await?;
    let da: HashSet<String> = da_hoan_tac(&cac).into_iter().map(str::to_string).collect();
    let nhan: HashMap<i64, String> = sqlx::query("SELECT id, loai, stt FROM tn_trang WHERE ho_so_id = $1")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(|r| {
            Ok((
                r.try_get("id")?,
                format!("{} {}", r.try_get::<String, _>("loai")?, r.try_get::<i32, _>("stt")?),
            ))
        })
        .collect::<Kq<_>>()?;
    let mut ids: Vec<i64> = cac.iter().flat_map(|n| &n.dong).filter_map(|d| d.nguoi).collect();
    ids.sort_unstable();
    ids.dedup();
    let ten_nd = ten_cac_nguoi(&mut kn, &ids).await?;
    let duoc = g.is_some() && ly_do.is_empty();
    let mut thao_tac = Vec::with_capacity(cac.len());
    for (i, n) in cac.iter().enumerate() {
        let nguoi = n.dong.iter().find_map(|d| d.nguoi);
        let viec = n
            .dong
            .iter()
            .map(|d| {
                Ok(Viec {
                    hanh_dong: d.hanh_dong.clone(),
                    ten: ten(&d.hanh_dong),
                    chi_tiet: chi_tiet(d, &nhan)?,
                })
            })
            .collect::<Kq<Vec<_>>>()?;
        thao_tac.push(ThaoTac {
            luot: n.luot.clone(),
            luc: n.dong.last().map(|d| d.luc.clone()).unwrap_or_default(),
            ai: nguoi
                .and_then(|x| ten_nd.iter().find(|(k, _)| *k == x).map(|(_, v)| v.clone()))
                .unwrap_or_default(),
            tu_dong: nguoi.is_none(),
            viec,
            da_hoan_tac: da.contains(&n.luot),
            hoan_tac_duoc: duoc && g == Some(i),
        });
    }
    let hoan_tac = g.filter(|_| duoc).map(|i| HoanTac {
        luot: cac[i].luot.clone(),
        ten: cac[i].dong.iter().map(|d| ten(&d.hanh_dong)).collect::<Vec<_>>().join(", "),
    });
    kn.tra(&Ra {
        thao_tac,
        hoan_tac,
        ly_do: if duoc { String::new() } else { ly_do },
    })
    .await
}
