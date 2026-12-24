//! Hậu kiểm nhầm số thửa sau import bản đồ / phân loại (#1115) — bản Rust của `trung_tam/ban_do.canh_bao_nham_so_thua` +
//! `nham_so_thua_trong_to`: đa giác lớp chính (nguồn đầu của tờ 2 cấp khi địa bàn xem hai cấp, không thì bộ chính — đúng lớp ghép
//! Bước 1) mà `so_thua` không có trong `phan_loai_thua` nhưng một số trong `so_khac` có trong phân loại và diện tích nhãn khớp cột
//! Diện tích của số đó (lệch ≤ 1 m² hoặc ≤ 1 %; không có diện tích nhãn thì đối chiếu `dien_tich_tinh`) thì cảnh báo trong trả
//! lời import + nhật ký (khi có), không chặn import. Tờ hỏng
//! không giải nén / đọc được thì bỏ qua như bản Python; dữ liệu quy đổi tờ dạng lạ thì nhường Python.

use std::collections::{HashMap, HashSet};
use std::io::Read as _;

use loi::gia::V;
use loi::ui_core::ban_do as bd;
use serde::Serialize;
use sqlx::Row;

use crate::loi_api::{Kq, Loi};
use crate::tuyen::ban_do::json::{self as bj, J};
use crate::tuyen::ban_do::{cac_bo, quy_doi};

/// ban_do.CANH_BAO_NHAM_TOI_DA
const TOI_DA: usize = 100;
/// ban_do.LECH_DIEN_TICH_M2 / LECH_DIEN_TICH_TY_LE (như ui/core/ban_do)
const LECH_M2: f64 = 1.0;
const LECH_TY_LE: f64 = 0.01;

#[derive(Serialize, Clone, Debug, PartialEq)]
pub(super) struct Dong {
    bo: String,
    to: String,
    to_bo: String,
    so_thua: i64,
    so_khac: i64,
    dien_tich: f64,
}

#[derive(Serialize, Clone, Debug, Default, PartialEq)]
pub(crate) struct CanhBao {
    pub(crate) so: usize,
    ds: Vec<Dong>,
}

impl CanhBao {
    /// Dạng `V` để ghép vào nhật ký / trả lời dựng bằng `Tu` (nhap_phan_loai.rs).
    pub(crate) fn v(&self) -> V {
        let mut t = loi::gia::Tu::default();
        t.dat("so", V::So(i64::try_from(self.so).unwrap_or(i64::MAX)));
        t.dat(
            "ds",
            V::Ds(
                self.ds
                    .iter()
                    .map(|d| {
                        let mut x = loi::gia::Tu::default();
                        x.dat("bo", V::Chu(d.bo.clone()));
                        x.dat("to", V::Chu(d.to.clone()));
                        x.dat("to_bo", V::Chu(d.to_bo.clone()));
                        x.dat("so_thua", V::So(d.so_thua));
                        x.dat("so_khac", V::So(d.so_khac));
                        x.dat("dien_tich", V::Thuc(d.dien_tich));
                        V::Tu(x)
                    })
                    .collect(),
            ),
        );
        V::Tu(t)
    }

    /// Dạng JSON cho ket_qua của việc nền (buoc_1).
    pub(crate) fn json(&self) -> serde_json::Value {
        serde_json::json!({"so": self.so, "ds": self.ds})
    }
}

/// `ban_do._so_thua_nguyen`
fn so_thua_nguyen(v: Option<&J>) -> Option<i64> {
    match v {
        Some(J::So(n)) => Some(*n),
        Some(J::Thuc(x)) if x.fract() == 0.0 && x.abs() < 9_007_199_254_740_992.0 => Some(*x as i64),
        Some(J::Chu(s)) => {
            let s = s.trim();
            if !s.is_empty() && s.chars().all(|c| c.is_ascii_digit()) {
                s.parse().ok()
            } else {
                None
            }
        }
        _ => None,
    }
}

/// `ban_do._dien_tich_so`: chữ '473,5' / '1.234,5' đọc như số thập phân Việt.
fn dien_tich_so(v: Option<&J>) -> Option<f64> {
    let x = match v {
        Some(J::So(n)) => *n as f64,
        Some(J::Thuc(x)) => *x,
        Some(J::Chu(s)) => {
            let s: String = s.chars().filter(|c| !c.is_whitespace()).collect();
            let s = if s.contains(',') && s.contains('.') {
                s.replace('.', "").replace(',', ".")
            } else if s.contains(',') {
                s.replace(',', ".")
            } else {
                s
            };
            s.parse().ok()?
        }
        _ => return None,
    };
    (x.is_finite() && x > 0.0).then_some(x)
}

/// Khóa Mã tờ-thửa như `core.ban_do.ma_to_thua` / `make_key` (norm_number_text của số tờ: '047' → '47', '47.0' → '47').
fn ma_to_thua(to: &str, so: i64) -> String {
    let mut t = to.trim().to_string();
    if let Some(goc) = t
        .strip_suffix(".0")
        .filter(|g| !g.is_empty() && g.trim_start_matches('-').chars().all(|c| c.is_ascii_digit()))
    {
        t = goc.to_string();
    }
    if !t.is_empty() && t.chars().all(|c| c.is_ascii_digit()) {
        let gon = t.trim_start_matches('0');
        t = if gon.is_empty() { "0".into() } else { gon.into() };
    }
    format!("{t}_{so}")
}

/// `ban_do.nham_so_thua_trong_to`
fn nham_trong_to(bo: &str, to: &str, to_bo: &str, thua: &[J], phan_loai: &HashMap<String, J>) -> Vec<Dong> {
    let mut out = Vec::new();
    for t in thua {
        if !matches!(t, J::Tu(_)) {
            continue;
        }
        let Some(so) = so_thua_nguyen(t.lay("so_thua")) else { continue };
        if phan_loai.contains_key(&ma_to_thua(to, so)) {
            continue;
        }
        // không nhãn diện tích: hình học đa giác (dien_tich_tinh) là số đối chiếu còn lại — như bản Python
        let Some(dt) = dien_tich_so(t.lay("dien_tich")).or_else(|| dien_tich_so(t.lay("dien_tich_tinh"))) else {
            continue;
        };
        let Some(J::Ds(so_khac)) = t.lay("so_khac") else { continue };
        let mut da_xet = HashSet::new();
        for khac in so_khac {
            let Some(k) = so_thua_nguyen(Some(khac)) else { continue };
            if k == so || !da_xet.insert(k) {
                continue;
            }
            let dt_pl = phan_loai
                .get(&ma_to_thua(to, k))
                .filter(|d| matches!(d, J::Tu(_)))
                .and_then(|d| dien_tich_so(d.lay("Diện tích")));
            if let Some(dt_pl) = dt_pl {
                let lech = (dt - dt_pl).abs();
                if lech <= LECH_M2 || lech <= LECH_TY_LE * dt.max(dt_pl) {
                    out.push(Dong {
                        bo: bo.to_string(),
                        to: to.to_string(),
                        to_bo: to_bo.to_string(),
                        so_thua: so,
                        so_khac: k,
                        dien_tich: dt,
                    });
                }
            }
        }
    }
    out
}

/// Khóa xếp tờ: tờ số trước (theo giá trị), tờ chữ sau — như bản Python.
fn khoa_to(t: &str) -> (bool, i64, String) {
    if !t.is_empty() && t.chars().all(|c| c.is_ascii_digit()) {
        (false, t.parse().unwrap_or(i64::MAX), String::new())
    } else {
        (true, 0, t.to_string())
    }
}

/// `ban_do.canh_bao_nham_so_thua(phien, db, cac_to)`: cac_to = các tờ (mã bộ, tờ trong bộ) vừa import; None = mọi tờ lớp chính.
pub(crate) async fn canh_bao_nham_so_thua(kn: &mut sqlx::PgConnection, db: i64, cac_to: Option<&[(String, String)]>) -> Kq<CanhBao> {
    let mut phan_loai: HashMap<String, J> = HashMap::new();
    for r in sqlx::query("SELECT ma_to_thua, gia_tri::text AS gia_tri FROM phan_loai_thua WHERE dia_ban_id = $1 ORDER BY thu_tu_tdp, id")
        .bind(db)
        .fetch_all(&mut *kn)
        .await?
    {
        let ma: String = r.try_get("ma_to_thua")?;
        if let std::collections::hash_map::Entry::Vacant(o) = phan_loai.entry(ma) {
            let gt: String = r.try_get("gia_tri")?;
            o.insert(bj::doc(gt.as_bytes())?);
        }
    }
    if phan_loai.is_empty() {
        return Ok(CanhBao::default());
    }
    let r = sqlx::query("SELECT ma, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_one(&mut *kn)
        .await?;
    let qd = quy_doi(&r.try_get::<String, _>("ma")?, r.try_get("ch")?)?;
    let cb = cac_bo(kn, db).await?;
    let hc = bd::to_hai_cap(&cb.v(), &cb.theo_bo_v(), &qd.v()).map_err(|_| Loi::Nhuong("quy đổi tờ dạng lạ (hậu kiểm #1115)"))?;
    let mut lop_chinh: Vec<(String, String, String)> = Vec::new(); // (mã bộ, tờ trong bộ, tờ hiện / 2 cấp)
    match &hc {
        V::Tu(t) if !t.0.is_empty() => {
            for (to_hien, ng) in &t.0 {
                if let V::Ds(ds) = ng
                    && let Some(dau) = ds.first()
                {
                    let s = |k: &str| dau.lay(k).and_then(V::chu).map(str::to_string);
                    if let (Some(bo), Some(to_bo)) = (s("bo"), s("to_cu")) {
                        lop_chinh.push((bo, to_bo, to_hien.to_string()));
                    }
                }
            }
        }
        _ => {
            if let Some(chinh) = &cb.chinh
                && let Some(i) = cb.bo.iter().position(|b| &b.0 == chinh)
                && let Some(ds) = cb.theo_bo.get(i)
            {
                lop_chinh = ds.iter().map(|t| (chinh.clone(), t.clone(), t.clone())).collect();
            }
        }
    }
    if let Some(can) = cac_to {
        let can: HashSet<(&str, &str)> = can.iter().map(|(b, t)| (b.as_str(), t.as_str())).collect();
        lop_chinh.retain(|x| can.contains(&(x.0.as_str(), x.1.as_str())));
    }
    lop_chinh.sort_by(|a, b| khoa_to(&a.2).cmp(&khoa_to(&b.2)).then_with(|| a.0.cmp(&b.0)));
    let mut ds = Vec::new();
    for (bo, to_bo, to_hien) in &lop_chinh {
        let noi_dung: Option<Vec<u8>> = sqlx::query_scalar(
            "SELECT t.noi_dung FROM to_ban_do t JOIN bo_ban_do b ON b.id = t.bo_id
             WHERE b.dia_ban_id = $1 AND b.ma = $2 AND b.bo_luc IS NULL AND t.so_to = $3",
        )
        .bind(db)
        .bind(bo)
        .bind(to_bo)
        .fetch_optional(&mut *kn)
        .await?;
        let Some(noi_dung) = noi_dung else { continue };
        let mut b = Vec::new();
        if flate2::read::MultiGzDecoder::new(noi_dung.as_slice()).read_to_end(&mut b).is_err() {
            continue; // tờ hỏng: bỏ qua như bản Python, không chặn import
        }
        let Ok(tj) = bj::doc(&b) else { continue };
        if let Some(J::Ds(thua)) = tj.lay("thua") {
            ds.extend(nham_trong_to(bo, to_hien, to_bo, thua, &phan_loai));
        }
    }
    ds.sort_by(|a, b| {
        khoa_to(&a.to)
            .cmp(&khoa_to(&b.to))
            .then_with(|| a.bo.cmp(&b.bo))
            .then_with(|| a.so_thua.cmp(&b.so_thua))
            .then_with(|| a.so_khac.cmp(&b.so_khac))
    });
    Ok(CanhBao {
        so: ds.len(),
        ds: ds.into_iter().take(TOI_DA).collect(),
    })
}

#[cfg(test)]
mod test {
    use super::*;

    fn pl(cap: &[(&str, &str)]) -> HashMap<String, J> {
        cap.iter()
            .map(|(ma, dt)| (ma.to_string(), J::Tu(vec![("Diện tích".into(), J::Chu((*dt).into()))])))
            .collect()
    }

    fn thua(so: i64, khac: &[i64], dt: f64) -> J {
        J::Tu(vec![
            ("so_thua".into(), J::So(so)),
            ("so_khac".into(), J::Ds(khac.iter().map(|k| J::So(*k)).collect())),
            ("dien_tich".into(), J::Thuc(dt)),
        ])
    }

    #[test]
    fn mau_345_246_249() {
        // Hồng Thái tờ 27 = tờ 345: đa giác 473,5 gán 246, phân loại chỉ có 345_249 cùng diện tích (dấu phẩy thập phân)
        let ds = nham_trong_to("hong_thai", "345", "27", &[thua(246, &[249], 473.5)], &pl(&[("345_249", "473,5")]));
        assert_eq!(
            ds,
            vec![Dong {
                bo: "hong_thai".into(),
                to: "345".into(),
                to_bo: "27".into(),
                so_thua: 246,
                so_khac: 249,
                dien_tich: 473.5
            }]
        );
    }

    #[test]
    fn khong_canh_bao_khi_so_thua_khop_hoac_dien_tich_lech() {
        let p = pl(&[("345_246", "100"), ("345_249", "473.5")]);
        assert!(nham_trong_to("b", "345", "27", &[thua(246, &[249], 473.5)], &p).is_empty());
        assert!(nham_trong_to("b", "345", "27", &[thua(246, &[249], 200.0)], &pl(&[("345_249", "473.5")])).is_empty());
        assert!(nham_trong_to("b", "345", "27", &[thua(246, &[250], 473.5)], &p).is_empty());
        // không diện tích nhãn: đối chiếu dien_tich_tinh; diện tích tính lệch thì không cảnh báo
        let khong_nhan = |dt_tinh: f64| {
            J::Tu(vec![
                ("so_thua".into(), J::So(246)),
                ("so_khac".into(), J::Ds(vec![J::So(249)])),
                ("dien_tich".into(), J::Rong),
                ("dien_tich_tinh".into(), J::Thuc(dt_tinh)),
            ])
        };
        let ds = nham_trong_to("b", "345", "27", &[khong_nhan(473.5)], &pl(&[("345_249", "473.5")]));
        assert_eq!(ds.len(), 1);
        assert_eq!(ds[0].dien_tich, 473.5);
        assert!(nham_trong_to("b", "345", "27", &[khong_nhan(200.0)], &pl(&[("345_249", "473.5")])).is_empty());
        // diện tích nhãn không hợp lệ (0) cũng coi như không có nhãn; nhãn hợp lệ thì nhãn thắng diện tích tính
        let nhan = |dt: f64, dt_tinh: f64| {
            J::Tu(vec![
                ("so_thua".into(), J::So(246)),
                ("so_khac".into(), J::Ds(vec![J::So(249)])),
                ("dien_tich".into(), J::Thuc(dt)),
                ("dien_tich_tinh".into(), J::Thuc(dt_tinh)),
            ])
        };
        assert_eq!(
            nham_trong_to("b", "345", "27", &[nhan(0.0, 473.5)], &pl(&[("345_249", "473.5")])).len(),
            1
        );
        assert!(nham_trong_to("b", "345", "27", &[nhan(200.0, 473.5)], &pl(&[("345_249", "473.5")])).is_empty());
    }

    #[test]
    fn bien_nguong_va_dang_so() {
        // cùng các ca biên với bản Python test_ban_do.py::test_hau_kiem_nham_so_thua_trong_to (parity #1115)
        let p = pl(&[("345_249", "473,5")]);
        // lệch đúng 1 m² khớp; lệch 1,1 m² ở thửa nhỏ (1 % chỉ 0,5 m²) không; đúng 1 % khớp, quá 1 % không
        assert_eq!(nham_trong_to("b", "345", "27", &[thua(246, &[249], 474.5)], &p).len(), 1);
        assert!(nham_trong_to("b", "345", "27", &[thua(246, &[249], 50.0)], &pl(&[("345_249", "48,9")])).is_empty());
        assert_eq!(
            nham_trong_to("b", "345", "27", &[thua(246, &[249], 990.0)], &pl(&[("345_249", "1000")])).len(),
            1
        );
        assert!(nham_trong_to("b", "345", "27", &[thua(246, &[249], 989.0)], &pl(&[("345_249", "1000")])).is_empty());
        // nhãn "0" không phải số thửa thật (Minh Đức 278_0 → 276)
        let ds = nham_trong_to("minh_duc", "278", "48", &[thua(0, &[276], 212.0)], &pl(&[("278_276", "212")]));
        assert_eq!(ds.len(), 1);
        assert_eq!(ds[0].so_thua, 0);
        // dạng số: chữ số / float nguyên đọc được và khử trùng; bool / float lẻ thì bỏ qua
        let dang_chu = J::Tu(vec![
            ("so_thua".into(), J::Chu("246".into())),
            ("so_khac".into(), J::Ds(vec![J::Chu("249".into()), J::Thuc(249.0), J::Dung(true)])),
            ("dien_tich".into(), J::Thuc(473.5)),
        ]);
        assert_eq!(nham_trong_to("b", "345", "27", &[dang_chu], &p).len(), 1);
        let bool_so = J::Tu(vec![
            ("so_thua".into(), J::Dung(true)),
            ("so_khac".into(), J::Ds(vec![J::So(249)])),
            ("dien_tich".into(), J::Thuc(473.5)),
        ]);
        assert!(nham_trong_to("b", "345", "27", &[bool_so], &p).is_empty());
        let le = J::Tu(vec![
            ("so_thua".into(), J::Thuc(246.5)),
            ("so_khac".into(), J::Ds(vec![J::So(249)])),
            ("dien_tich".into(), J::Thuc(473.5)),
        ]);
        assert!(nham_trong_to("b", "345", "27", &[le], &p).is_empty());
        // hai so_khac cùng khớp → hai dòng
        let hai = nham_trong_to(
            "b",
            "345",
            "27",
            &[thua(246, &[249, 250], 473.5)],
            &pl(&[("345_249", "473,5"), ("345_250", "473,5")]),
        );
        assert_eq!(hai.iter().map(|d| d.so_khac).collect::<Vec<_>>(), [249, 250]);
        // diện tích chữ kiểu Việt có dấu chấm nghìn; gạch dưới không phải số hợp lệ
        let dt_chu = |s: &str| {
            J::Tu(vec![
                ("so_thua".into(), J::So(246)),
                ("so_khac".into(), J::Ds(vec![J::So(249)])),
                ("dien_tich".into(), J::Chu(s.into())),
            ])
        };
        let ds = nham_trong_to("b", "345", "27", &[dt_chu("1.234,5")], &pl(&[("345_249", "1234,5")]));
        assert_eq!(ds.len(), 1);
        assert_eq!(ds[0].dien_tich, 1234.5);
        assert!(nham_trong_to("b", "345", "27", &[dt_chu("1_234,5")], &pl(&[("345_249", "1234,5")])).is_empty());
        // số tờ có số 0 đầu / đuôi .0 chuẩn hóa như mã tờ-thửa của Bước 1
        assert_eq!(nham_trong_to("b", "0345", "27", &[thua(246, &[249], 473.5)], &p).len(), 1);
        assert_eq!(nham_trong_to("b", "345.0", "27", &[thua(246, &[249], 473.5)], &p).len(), 1);
        // so_khac lặp / bằng so_thua không nhân đôi cảnh báo (bản Python đã có, khóa parity ở đây)
        assert_eq!(nham_trong_to("b", "345", "27", &[thua(246, &[246, 249, 249], 474.4)], &p).len(), 1);
    }
}
