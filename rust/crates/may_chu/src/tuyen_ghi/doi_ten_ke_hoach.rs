//! POST /api/v1/viec/{id}/doi-ten/ke-hoach (routers/tho.ke_hoach_doi_ten → may_tho.ke_hoach_doi_ten): bảng kế hoạch đổi tên của một việc
//! đọc mã / đổi tên đã xong, tính lại theo ô sửa của trang bằng cùng quy tắc với scripts/doi_ten_gcn.py — `tinh_lai` (mã gõ tay, tick sẵn,
//! đã đúng tên), `_xu_ly_trung` (trùng tên mới / chuyển vào `_trung`), `tom_tat_ke_hoach`. Không ghi gì, không xếp việc.
//!
//! Nhường Python: `ket_qua` / dòng kế hoạch dạng làm bản Python lỗi hay đổi kiểu (str(số thực), lặp qua chuỗi), lỗi lồng / bool viết lạ
//! trong `sua`.

use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

use hyper::StatusCode;
use regex::Regex;
use serde::Serialize;
use serde_json::{Map, Value};
use sqlx::Row;

use super::{Ghi, TraLoi, tra};
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api, khong_co};

const LA: Loi = Loi::Nhuong("kế hoạch đổi tên dạng lạ");
/// doi_ten_gcn.NEN
const NEN: [&str; 11] = [
    "ten",
    "khoa",
    "tach",
    "cac_trang",
    "anh",
    "may_doc",
    "ma_may",
    "da_doc",
    "da_tach",
    "kiem",
    "ghi_chu_may",
];
/// doi_ten_gcn.DOI_DUOC
const DOI_DUOC: [&str; 4] = ["chac", "can_kiem", "sua_tay", "trung_chuyen"];
const THU_MUC_TRUNG: &str = "_trung";
const THU_MUC_GOC: &str = "_goc";

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static MA_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^([A-ZĐ]{1,2})\s*(\d{6}|\d{8})$").expect("mẫu viết sẵn"));

/// doi_ten_gcn.TEN_TINH_TRANG
fn ten_tinh_trang(t: &str) -> &'static str {
    match t {
        "chua_doc" => "Chưa đọc",
        "da_dung" => "Đã đúng tên",
        "chac" => "Chắc",
        "can_kiem" => "Cần kiểm",
        "khong_ma" => "Chưa có mã",
        "sua_tay" => "Sửa tay",
        "ma_sai" => "Mã gõ sai dạng",
        "trung" => "Trùng tên mới",
        "trung_chuyen" => "Trùng mã — chuyển vào _trung",
        _ => "Đã tách",
    }
}

/// doi_ten_gcn.chuan_ma: ' ci 540241 ' → 'CI 540241'; sai dạng → ''.
fn chuan_ma(s: &str) -> String {
    let s = loi::chu::nfc(s).to_uppercase();
    MA_RE.captures(&s).map_or_else(String::new, |m| format!("{} {}", &m[1], &m[2]))
}

/// doi_ten_gcn.ten_theo_ma
fn ten_theo_ma(ma: &str, gcn: bool) -> String {
    format!("{}{}", ma.replace(' ', ""), if gcn { "-GCN.pdf" } else { ".pdf" })
}

/// Một dòng kế hoạch: khóa NEN đọc từ ket_qua.ke_hoach + phần tinh_lai thêm.
struct Dong {
    ten: String,
    khoa: String,
    tach: bool,
    trang: String,
    anh: J,
    ma_may: String,
    da_doc: bool,
    da_tach: String,
    kiem: bool,
    ghi_chu_may: String,
    ma: String,
    ten_moi: String,
    tinh_trang: &'static str,
    ghi_chu: String,
    doi: bool,
    nguon: &'static str,
    chac: bool,
}

/// Chữ của một phần tử cac_trang như str() của Python: số nguyên hay chữ; dạng khác → nhường.
fn chu_trang(x: &J) -> Kq<String> {
    match x {
        J::So(s) if !s.contains(['.', 'e', 'E']) => Ok(s.clone()),
        J::Chu(s) => Ok(s.clone()),
        _ => Err(LA),
    }
}

fn chu(x: &J) -> Kq<String> {
    x.chu().map(String::from).ok_or(LA)
}

/// Dòng NEN (dict có đủ khóa NEN) → Dong chưa tính.
fn doc_dong(n: &J) -> Kq<Dong> {
    let tach = match n.lay("tach") {
        J::Dung(b) => *b,
        _ => return Err(LA),
    };
    let J::Ds(cac) = n.lay("cac_trang") else { return Err(LA) };
    let trang = match cac.as_slice() {
        [] => String::new(),
        [x] => chu_trang(x)?,
        [x, .., y] => format!("{}–{}", chu_trang(x)?, chu_trang(y)?),
    };
    let da_tach = match n.lay("da_tach") {
        v if !v.dung() => String::new(),
        J::Chu(s) => s.clone(),
        _ => return Err(LA),
    };
    Ok(Dong {
        ten: chu(n.lay("ten"))?,
        khoa: chu(n.lay("khoa"))?,
        tach,
        trang,
        anh: n.lay("anh").clone(),
        ma_may: chu(n.lay("ma_may"))?,
        da_doc: n.lay("da_doc").dung(),
        da_tach,
        kiem: n.lay("kiem").dung(),
        ghi_chu_may: chu(n.lay("ghi_chu_may"))?,
        ma: String::new(),
        ten_moi: String::new(),
        tinh_trang: "chua_doc",
        ghi_chu: String::new(),
        doi: false,
        nguon: "Máy đọc",
        chac: false,
    })
}

/// Ô sửa của một dòng (SuaMa, exclude_none).
#[derive(Default)]
struct Sua {
    ma: Option<String>,
    doi: Option<bool>,
}

/// doi_ten_gcn.tinh_lai
fn tinh_lai(dong: &mut [Dong], sua: &HashMap<String, Sua>, gcn: bool, trung_da_co: &[String]) {
    let rong = Sua::default();
    for d in dong.iter_mut() {
        let s = sua.get(&d.khoa).unwrap_or(&rong);
        if !d.da_doc {
            continue;
        }
        if !d.da_tach.is_empty() {
            d.ma = d.ma_may.clone();
            d.tinh_trang = "da_tach";
            d.ghi_chu = format!("Đã tách thành {}", d.da_tach);
            continue;
        }
        let ma = d.ma_may.clone();
        d.ma = ma.clone();
        d.tinh_trang = if ma.is_empty() {
            "khong_ma"
        } else if d.kiem {
            "can_kiem"
        } else {
            "chac"
        };
        d.ghi_chu = d.ghi_chu_may.clone();
        let tick_san = !ma.is_empty() && !d.kiem && (d.tach || ten_theo_ma(&ma, gcn) != d.ten);
        let go = s.ma.as_ref().map_or_else(|| ma.clone(), |m| loi::chu::nfc(m));
        let da_sua = go.replace(' ', "").to_uppercase() != ma.replace(' ', "");
        if da_sua {
            let c = chuan_ma(&go);
            d.tinh_trang = if !c.is_empty() {
                "sua_tay"
            } else if !go.is_empty() {
                "ma_sai"
            } else {
                "khong_ma"
            };
            d.ghi_chu = if !c.is_empty() || go.is_empty() {
                String::new()
            } else {
                "Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241".into()
            };
            d.ma = c;
            d.nguon = "Sửa tay";
        }
        d.doi = if da_sua && !tick_san { true } else { s.doi.unwrap_or(tick_san) };
        d.chac = matches!(d.tinh_trang, "chac" | "sua_tay") || (d.tinh_trang == "can_kiem" && d.doi);
        if !d.ma.is_empty() {
            d.ten_moi = ten_theo_ma(&d.ma, gcn);
            if !d.tach && d.ten_moi == d.ten {
                d.tinh_trang = "da_dung";
                d.ghi_chu = String::new();
            }
        }
    }
    let mut da_co: HashSet<String> = trung_da_co.iter().map(|t| t.to_lowercase()).collect();
    xu_ly_trung(&mut da_co, dong);
    for d in dong.iter_mut() {
        if !DOI_DUOC.contains(&d.tinh_trang) {
            d.doi = false;
        }
    }
}

/// doi_ten_gcn.nhan_dong
fn nhan_dong(d: &Dong) -> String {
    if d.tach {
        format!("{} (trang {})", d.ten, d.trang)
    } else {
        d.ten.clone()
    }
}

/// doi_ten_gcn._xu_ly_trung
fn xu_ly_trung(da_co: &mut HashSet<String>, dong: &mut [Dong]) {
    // nhóm theo tên mới (chữ thường), giữ thứ tự gặp
    let mut nhom: Vec<(String, Vec<usize>)> = Vec::new();
    for (i, d) in dong.iter().enumerate() {
        if !d.ten_moi.is_empty() && d.tinh_trang != "da_tach" {
            let k = d.ten_moi.to_lowercase();
            match nhom.iter_mut().find(|(x, _)| *x == k) {
                Some((_, ds)) => ds.push(i),
                None => nhom.push((k, vec![i])),
            }
        }
    }
    // theo_ten: tên file (chữ thường) → dòng; dòng tách thì không phải một dòng (None); tên lặp: dòng sau thắng
    let mut theo_ten: HashMap<String, Option<usize>> = HashMap::new();
    for (i, d) in dong.iter().enumerate() {
        theo_ten.insert(d.ten.to_lowercase(), (!d.tach).then_some(i));
    }
    for (moi, ds) in nhom {
        let chu = theo_ten.get(&moi).copied();
        if let Some(c) = chu
            && c.is_none_or(|c| !ds.contains(&c))
        {
            // file đang mang đúng tên này đọc ra mã khác / chưa đọc (hay là file gộp): không ghi đè
            for &i in &ds {
                let d = &mut dong[i];
                d.tinh_trang = "trung";
                d.ghi_chu = format!("Thư mục đã có file {}", d.ten_moi);
            }
            continue;
        }
        if ds.len() == 1 {
            continue;
        }
        let chu = chu.flatten();
        let giu = chu.unwrap_or(ds[0]);
        if ds.iter().any(|&i| dong[i].tach) || !ds.iter().all(|&i| dong[i].chac) || (Some(giu) != chu && !dong[giu].doi) {
            for &i in &ds {
                if dong[i].tinh_trang != "da_dung" {
                    let khac: Vec<String> = ds.iter().filter(|&&x| x != i).map(|&x| nhan_dong(&dong[x])).collect();
                    dong[i].tinh_trang = "trung";
                    dong[i].ghi_chu = format!("Cùng mã với {}", khac.join(", "));
                }
            }
            continue;
        }
        let goc_ten = dong[giu]
            .ten_moi
            .strip_suffix(".pdf")
            .map(String::from)
            .unwrap_or_else(|| dong[giu].ten_moi.clone());
        let ten_giu = dong[giu].ten.clone();
        let mut so = 2;
        for &i in &ds {
            if i == giu {
                continue;
            }
            let ten = loop {
                let t = format!("{goc_ten} ({so}).pdf");
                if !da_co.contains(&t.to_lowercase()) {
                    break t;
                }
                so += 1;
            };
            da_co.insert(ten.to_lowercase());
            let d = &mut dong[i];
            d.tinh_trang = "trung_chuyen";
            d.ten_moi = format!("{THU_MUC_TRUNG}/{ten}");
            d.ghi_chu = format!("Cùng mã với {ten_giu} — chuyển vào {THU_MUC_TRUNG}");
        }
    }
}

#[derive(Serialize)]
struct DongBang<'a> {
    ten: &'a str,
    khoa: &'a str,
    tach: bool,
    trang: &'a str,
    ma_may: &'a str,
    anh: &'a J,
    doi: bool,
    ma: &'a str,
    ten_moi: &'a str,
    tinh_trang: &'static str,
    khoa_tt: &'static str,
    ghi_chu: &'a str,
    doi_duoc: bool,
}

#[derive(Serialize)]
struct ChuThich {
    ten: String,
    ghi_chu: String,
}

#[derive(Serialize)]
struct XemTruoc<'a> {
    ten: String,
    ten_moi: &'a str,
    nguon: &'static str,
}

#[derive(Serialize)]
struct Ra<'a> {
    bang: Vec<DongBang<'a>>,
    tom_tat: String,
    se_doi: usize,
    so_tach: usize,
    chu_thich: Vec<ChuThich>,
    xem_truoc: Vec<XemTruoc<'a>>,
}

/// doi_ten_gcn.tom_tat_ke_hoach + bảng của may_tho.ke_hoach_doi_ten.
fn ra(kh: &[Dong]) -> Ra<'_> {
    let se_doi: Vec<&Dong> = kh.iter().filter(|d| d.doi).collect();
    let so_tach = se_doi.iter().filter(|d| d.tach).count();
    let dem = |k: &str| kh.iter().filter(|d| d.tinh_trang == k).count();
    let chua_tick = kh.iter().filter(|d| d.tinh_trang == "can_kiem" && !d.doi).count();
    let so_chuyen = se_doi.iter().filter(|d| d.tinh_trang == "trung_chuyen").count();
    let mut phan = vec![format!("Sẽ đổi tên **{}** file", se_doi.len() - so_chuyen - so_tach)];
    if so_tach > 0 {
        phan.push(format!(
            "tách **{so_tach}** GCN ra file riêng (file gốc tách đủ mọi GCN thì chuyển vào thư mục {THU_MUC_GOC})"
        ));
    }
    if so_chuyen > 0 {
        phan.push(format!("chuyển **{so_chuyen}** file trùng mã vào thư mục {THU_MUC_TRUNG}"));
    }
    if chua_tick > 0 {
        phan.push(format!("{chua_tick} dòng Cần kiểm chưa tick"));
    }
    for (k, cau) in [
        ("khong_ma", "chưa có mã"),
        ("ma_sai", "mã gõ sai dạng"),
        ("trung", "trùng tên mới"),
        ("da_dung", "đã đúng tên"),
        ("da_tach", "GCN đã tách"),
        ("chua_doc", "chưa đọc"),
    ] {
        if dem(k) > 0 {
            phan.push(format!("{} {cau}", dem(k)));
        }
    }
    Ra {
        bang: kh
            .iter()
            .map(|d| DongBang {
                ten: &d.ten,
                khoa: &d.khoa,
                tach: d.tach,
                trang: &d.trang,
                ma_may: &d.ma_may,
                anh: &d.anh,
                doi: d.doi,
                ma: &d.ma,
                ten_moi: &d.ten_moi,
                tinh_trang: ten_tinh_trang(d.tinh_trang),
                khoa_tt: d.tinh_trang,
                ghi_chu: &d.ghi_chu,
                doi_duoc: DOI_DUOC.contains(&d.tinh_trang),
            })
            .collect(),
        tom_tat: phan.join(" · "),
        se_doi: se_doi.len(),
        so_tach,
        chu_thich: kh
            .iter()
            .filter(|d| matches!(d.tinh_trang, "ma_sai" | "trung"))
            .map(|d| ChuThich {
                ten: nhan_dong(d),
                ghi_chu: d.ghi_chu.clone(),
            })
            .collect(),
        xem_truoc: se_doi
            .iter()
            .map(|d| XemTruoc {
                ten: nhan_dong(d),
                ten_moi: &d.ten_moi,
                nguon: d.nguon,
            })
            .collect(),
    }
}

/// `sua: dict[str, SuaMa]` (max_length=20000; SuaMa {ma: str|None ≤ 60, doi: bool|None}) → ô sửa (exclude_none).
fn doc_sua(t: &mut super::Than) -> HashMap<String, Sua> {
    let Some(tho) = t.tho_gt("sua").map(|v| v.get().to_string()) else {
        return HashMap::new();
    };
    if !tho.trim_start().starts_with('{') {
        t.sai("sua");
        return HashMap::new();
    }
    let Ok(ds) = serde_json::from_str::<Map<String, Value>>(&tho) else {
        t.nhuong_vi("sua đọc không được");
        return HashMap::new();
    };
    if ds.len() > 20000 {
        t.sai("sua");
        return HashMap::new();
    }
    let mut ra = HashMap::new();
    for (k, v) in ds {
        let Value::Object(o) = v else {
            t.nhuong_vi("sua có giá trị không phải dict");
            return HashMap::new();
        };
        let ma = match o.get("ma") {
            None | Some(Value::Null) => None,
            Some(Value::String(s)) if s.chars().count() <= 60 && !s.contains('\0') => Some(s.clone()),
            _ => {
                t.nhuong_vi("sua.ma lạ");
                return HashMap::new();
            }
        };
        let doi = match o.get("doi") {
            None | Some(Value::Null) => None,
            Some(Value::Bool(b)) => Some(*b),
            _ => {
                t.nhuong_vi("sua.doi lạ");
                return HashMap::new();
            }
        };
        ra.insert(k, Sua { ma, doi });
    }
    ra
}

/// POST /api/v1/viec/{id}/doi-ten/ke-hoach {gcn?, sua?} — quyền xem địa bàn của việc.
pub async fn ke_hoach(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let gcn = t.co_khong("gcn");
    let gcn = t.mac_dinh("gcn", gcn, false);
    let sua = doc_sua(&mut t);
    t.xong()?;
    let Some(r) = sqlx::query("SELECT dia_ban_id, loai, trang_thai, ket_qua FROM viec WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?
    else {
        return Err(khong_co("Không có việc này."));
    };
    g.kiem_quyen(r.try_get("dia_ban_id")?, false).await?;
    let kq = J::cot(json(&r, "ket_qua")?)?;
    let kq = match kq {
        v if !v.dung() => J::Dict(Vec::new()),
        v @ J::Dict(_) => v,
        _ => return Err(LA),
    };
    let loai: String = r.try_get("loai")?;
    let trang_thai: String = r.try_get("trang_thai")?;
    let J::Ds(nen) = kq.lay("ke_hoach") else {
        return Err(chua_co());
    };
    if !matches!(loai.as_str(), "doi_ten_doc" | "doi_ten_doi") || trang_thai != "xong" {
        return Err(chua_co());
    }
    if nen.iter().any(|d| !d.la_dict() || NEN.iter().any(|k| !d.co(k))) {
        return Err(api(
            StatusCode::CONFLICT,
            "may_tho_cu",
            "Kế hoạch này do máy thợ bản cũ lập nên chưa kiểm được trùng tên mới — báo quản trị viên cập nhật máy thợ rồi bấm Đọc mã lại.",
            None,
        ));
    }
    let mut dong = nen.iter().map(doc_dong).collect::<Kq<Vec<_>>>()?;
    // {k: s for k, s in sua.items() if k in khoa}
    let khoa: HashSet<&str> = dong.iter().map(|d| d.khoa.as_str()).collect();
    let sua: HashMap<String, Sua> = sua.into_iter().filter(|(k, _)| khoa.contains(k.as_str())).collect();
    let trung: Vec<String> = match kq.lay("trung_da_co") {
        v if !v.dung() => Vec::new(),
        J::Ds(ds) => ds.iter().map(chu).collect::<Kq<_>>()?,
        _ => return Err(LA),
    };
    tinh_lai(&mut dong, &sua, gcn, &trung);
    tra(StatusCode::OK, &ra(&dong))
}

fn chua_co() -> Loi {
    api(
        StatusCode::CONFLICT,
        "chua_co_ke_hoach",
        "Việc này chưa có kế hoạch đổi tên — bấm Đọc mã.",
        None,
    )
}
