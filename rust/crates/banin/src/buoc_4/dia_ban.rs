//! Phần địa bàn mà đọc trường một hồ sơ hỏi tới (`loi::dong::DiaBan`) khi chạy không có Python: `dia_chi.commune_code`, `dia_chi.two_levels` (cấu
//! hình địa chỉ 2 cấp của địa bàn, thôn / thôn cũ của thon.json, bảng tra Việt Yên đọc lười từ hai file xlsx mẫu như `dia_chi.lookup_table`),
//! bảng quy đổi tờ, thôn / tổ của phiên (`validate.set_unit`). Chỗ bản Python ném lỗi (thiếu file bảng tra, dòng lạ) → `KhongChac`.

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{LazyLock, OnceLock};

use cau_hinh::CauHinh;
use cau_hinh::json::J;
use loi::dia_chi::{self, BangTra, CauHinh as Cfg2Cap};
use loi::dong::{DiaBan, HaiCap};
use loi::quy_doi::Bang;
use loi::thon::Nhom;
use regex::Regex;
use xlsx::GiaTri;

/// Mọi thứ của địa bàn cho `build_rows` (đọc một lần mỗi lượt; dùng chung giữa các luồng).
pub struct DiaBanOcr {
    ma_xa: String,
    cfg: Option<Cfg2Cap>,
    thon: Vec<String>,
    thon_cu: Nhom,
    bang: Option<Bang>,
    don_vi: Option<String>,
    tdp_xlsx: PathBuf,
    dia_chi_xlsx: PathBuf,
    bang_tra: OnceLock<Option<BangTra>>,
}

fn chu(j: Option<&J>) -> Option<String> {
    j.and_then(J::chu).map(str::to_string)
}

/// `dia_chi._config()` → cấu hình của `loi::dia_chi` (như cầu `crates/py`); dạng lạ → None kèm cờ lạ
fn cau_hinh_2_cap(j: Option<J>) -> Result<Option<Cfg2Cap>, &'static str> {
    let Some(j) = j.filter(J::co) else { return Ok(None) };
    let (Some(xa_moi), Some(tinh_moi)) = (chu(j.lay("xa_moi")), chu(j.lay("tinh_moi"))) else {
        return Err("cấu hình địa chỉ 2 cấp thiếu xa_moi / tinh_moi");
    };
    let xa_cu = match j.lay("xa_cu") {
        None => Vec::new(),
        Some(J::Ds(d)) => d
            .iter()
            .map(|x| x.chu().map(str::to_string))
            .collect::<Option<_>>()
            .ok_or("xa_cu lạ")?,
        Some(_) => return Err("xa_cu lạ"),
    };
    let mut thon_doi = Nhom::new();
    if let Some(t) = j.lay("thon_doi") {
        let J::Tu(t) = t else { return Err("thon_doi lạ") };
        for (k, x) in &t.0 {
            let cac: Vec<String> = match x {
                J::Ds(d) => d
                    .iter()
                    .map(|x| x.chu().map(str::to_string))
                    .collect::<Option<_>>()
                    .ok_or("thon_doi lạ")?,
                J::Chu(s) => vec![s.clone()],
                _ => return Err("thon_doi lạ"),
            };
            thon_doi.push((k.clone(), cac.into_iter().filter(|c| !c.is_empty()).collect()));
        }
    }
    Ok(Some(Cfg2Cap {
        xa_moi,
        tinh_moi,
        xa_cu,
        thon_doi,
    }))
}

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static MOT_PHAN: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)\(\s*một\s*phần\s*\)").expect("mẫu"));

impl DiaBanOcr {
    /// Đọc từ cấu hình của địa bàn đang chọn; `don_vi`: thôn / tổ của phiên (`args.don_vi or manifest 'don_vi'`).
    pub fn doc(c: &CauHinh, don_vi: Option<&str>) -> Result<DiaBanOcr, &'static str> {
        let dd = c.can_dia_ban().map_err(|_| "chưa chọn địa bàn")?;
        let thon = cau_hinh::khai_bao::doc_thon(&dd.thon);
        // dia_chi._locality_old_villages: khóa thôn cũ (bỏ "(một phần)") → các thôn mới
        let mut thon_cu = Nhom::new();
        for (moi, cac_cu) in cau_hinh::khai_bao::doc_thon_cu(&dd.thon) {
            for (cu, _) in cac_cu {
                let ten = MOT_PHAN.replace_all(&cu, "").trim().to_string();
                if ten.is_empty() {
                    continue;
                }
                let k = dia_chi::khoa(&ten);
                let i = match thon_cu.iter().position(|x| x.0 == k) {
                    Some(i) => i,
                    None => {
                        thon_cu.push((k, Vec::new()));
                        thon_cu.len() - 1
                    }
                };
                if let Some(x) = thon_cu.get_mut(i)
                    && !x.1.contains(&moi)
                {
                    x.1.push(moi.clone());
                }
            }
        }
        let bang = cau_hinh::khai_bao::bang_quy_doi(c.quy_doi_to(None, None).as_ref()).map_err(|_| "bảng quy đổi tờ lạ")?;
        let chung = c.duong_chung();
        Ok(DiaBanOcr {
            ma_xa: c.doc_ma_xa(None, None),
            cfg: cau_hinh_2_cap(c.dia_chi_2_cap(None, None))?,
            thon,
            thon_cu,
            bang,
            don_vi: don_vi.map(str::trim).filter(|d| !d.is_empty()).map(str::to_string),
            tdp_xlsx: chung.tdp_sap_nhap,
            dia_chi_xlsx: chung.dia_chi_2_cap,
            bang_tra: OnceLock::new(),
        })
    }

    fn bang_tra(&self) -> Option<&BangTra> {
        self.bang_tra
            .get_or_init(|| doc_bang_tra(&self.tdp_xlsx, &self.dia_chi_xlsx))
            .as_ref()
    }

    /// `dia_chi.commune_code`: mã đã khai, không thì tra phường trong địa chỉ (bảng Việt Yên); bảng không đọc được → ''.
    fn ma_xa(&self, dia_chi: &str) -> String {
        if !self.ma_xa.is_empty() {
            return self.ma_xa.clone();
        }
        self.bang_tra().map(|b| dia_chi::chuan_hoa(dia_chi, b).ma_xa).unwrap_or_default()
    }

    /// `dia_chi.two_levels`. Bảng tra nạp ở lần gọi đầu; không đọc được (bản Python chỉ ném lỗi khi phải tra bảng) → `KhongChac`.
    fn hai_cap(&self, dia_chi: &str) -> loi::Kq<HaiCap> {
        let b = self.bang_tra().ok_or(loi::Loi::KhongChac("không đọc được bảng địa chỉ 2 cấp"))?;
        let kq = dia_chi::hai_cap(dia_chi, self.cfg.as_ref(), &self.thon, &self.thon_cu, b);
        Ok(HaiCap {
            x: kq.x,
            ok: kq.ok,
            ly_do: kq.ly_do,
        })
    }

    /// Gọi `f` với `loi::dong::DiaBan` của địa bàn này.
    pub fn voi<R>(&self, f: impl FnOnce(&DiaBan) -> R) -> R {
        let ma_xa = |d: &str| Ok(self.ma_xa(d));
        let hai_cap = |d: &str| self.hai_cap(d);
        f(&DiaBan {
            ma_xa: &ma_xa,
            hai_cap: &hai_cap,
            bang: self.bang.as_ref(),
            don_vi: self.don_vi.as_deref(),
        })
    }
}

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static NGOAC_CU: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\(([^)]*)\)").expect("mẫu"));
#[allow(clippy::expect_used)]
static CU_CUOI: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\bcu$").expect("mẫu"));
#[allow(clippy::expect_used)]
static NGOAC_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\s*\([^)]*\)\s*").expect("mẫu"));
#[allow(clippy::expect_used)]
static PREFIX_TDP: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(?:tdp|to dan pho|to|thon|khu pho|khu|xom|lang|ap)\s+").expect("mẫu"));
#[allow(clippy::expect_used)]
static PREFIX_XA: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(?:xa|thi tran|tt|phuong|p)\s*\.?\s+").expect("mẫu"));
#[allow(clippy::expect_used)]
static PREFIX_BO: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(?:mot phan\s+)").expect("mẫu"));
#[allow(clippy::expect_used)]
static SO: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^[0-9]+$").expect("mẫu"));

/// `str(ô)` của openpyxl data_only cho chữ / số nguyên; ô khác → None (không làm như bản Python)
fn str_o(g: &GiaTri) -> Result<Option<String>, ()> {
    match g {
        GiaTri::Rong => Ok(None),
        GiaTri::Chu(s) => Ok(Some(s.clone())),
        GiaTri::Nguyen(n) => Ok(Some(n.to_string())),
        _ => Err(()),
    }
}

/// `dia_chi.lookup_table()`; file thiếu / hỏng / ô lạ → None
fn doc_bang_tra(tdp_xlsx: &std::path::Path, dia_chi_xlsx: &std::path::Path) -> Option<BangTra> {
    let dong = |p: &std::path::Path| -> Option<Vec<Vec<GiaTri>>> {
        let b = std::fs::read(p).ok()?;
        let mut so = xlsx::So::mo(b).ok()?;
        so.dong_ro(0, 2, true).ok()
    };
    let mut tdp: HashMap<String, Vec<(Option<String>, String)>> = HashMap::new();
    for r in dong(tdp_xlsx)? {
        // for cu, moi in iter_rows(...): dòng phải đúng hai ô
        let [cu, moi] = r.as_slice() else { return None };
        let (Some(cu), Some(moi)) = (str_o(cu).ok()?, str_o(moi).ok()?) else {
            continue;
        };
        if cu.is_empty() || moi.is_empty() {
            continue;
        }
        let xa_cu = NGOAC_CU
            .captures(&cu)
            .and_then(|m| m.get(1))
            .map(|g| dia_chi::khoa(&CU_CUOI.replace(&dia_chi::khoa(g.as_str()), "")));
        let ten = PREFIX_TDP.replace(&dia_chi::khoa(&NGOAC_RE.replace_all(&cu, " ")), "").to_string();
        let moi = loi::py::cat(&moi).to_string();
        tdp.entry(ten).or_default().push((xa_cu, moi.clone()));
        tdp.entry(PREFIX_TDP.replace(&dia_chi::khoa(&moi), "").to_string())
            .or_default()
            .push((None, moi));
    }
    let mut phuong: HashMap<String, Vec<(String, String)>> = HashMap::new();
    for r in dong(dia_chi_xlsx)? {
        let mut o: Vec<Option<String>> = Vec::new();
        for i in 0..5 {
            o.push(match r.get(i) {
                Some(g) => str_o(g).ok()?,
                None => None,
            });
        }
        let (Some(ma), Some(moi)) = (o.first().cloned().flatten(), o.get(4).cloned().flatten()) else {
            continue;
        };
        let ma = loi::py::cat(&ma).to_string();
        if !SO.is_match(&ma) || moi.is_empty() {
            continue;
        }
        let moi = loi::py::cat(&moi).to_string();
        for ten in o.get(1..4).unwrap_or_default().iter().flatten().chain(std::iter::once(&moi)) {
            if ten.is_empty() {
                continue;
            }
            let dau = ten.split('—').next().unwrap_or_default().split('-').next().unwrap_or_default();
            let k = PREFIX_XA.replace(&PREFIX_BO.replace(&dia_chi::khoa(dau), ""), "").to_string();
            if !k.is_empty() {
                let v = phuong.entry(k).or_default();
                if !v.contains(&(moi.clone(), ma.clone())) {
                    v.push((moi.clone(), ma.clone()));
                }
            }
        }
    }
    Some(BangTra { tdp, phuong })
}
