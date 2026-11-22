//! Địa chỉ 2 cấp / 3 cấp (scripts/ocr/dia_chi.py). Bảng tra đọc từ Excel ở nơi gọi rồi truyền vào.

use std::collections::{HashMap, HashSet};

use crate::chu::fold;
use crate::py::{self, cat, dau_la_tu, gop_trang, re};
use crate::thon::{Nhom, lay};

const TINH_MOI: &str = "TP. Bắc Ninh";
re!(PREFIX_TDP, r"^(?:tdp|to dan pho|to|thon|khu pho|khu|xom|lang|ap)~+");
re!(PREFIX_XA, r"^(?:xa|thi tran|tt|phuong|p)~*\.?~+");
re!(NGOAC, r"~*\([^)]*\)~*");
re!(TACH_PHAN, r"~*(?:,|~-~|~–~)~*");
re!(TEN_THON, r"^~*(?i:thôn|thon|xóm|xom|làng|lang|khu|tdp|tổ dân phố)~*[:.]?~*");
const DAU_THON: [&str; 6] = ["thon", "xom", "lang", "khu", "tdp", "to dan pho"];

/// `_f`: khóa tra
pub fn khoa(s: &str) -> String {
    py::cat_chu(&gop_trang(&fold(&py::nfc(s))), " .").to_string()
}

fn bo_xa(s: &str) -> &str {
    PREFIX_XA.find(s).and_then(|m| s.get(m.end()..)).unwrap_or(s)
}

/// Bỏ nhãn đầu "Địa chỉ thửa đất:" / "thường trú:" (dấu hai chấm trong 41 ký tự đầu).
fn bo_dau_nhan(s: &str) -> &str {
    let s = cat(s);
    if let Some((dau, sau)) = s.split_once(':')
        && py::dai(dau) <= 40
    {
        let k = khoa(dau);
        if k.contains("dia chi") || k.contains("thuong tru") {
            return sau.trim_start_matches(py::la_trang);
        }
    }
    s
}

/// `_bo_nhan`
pub fn bo_nhan(s: &str) -> String {
    let s = NGOAC.replace_all(bo_dau_nhan(s), " ");
    py::cat_chu(&gop_trang(&s), " .,;").to_string()
}

/// `goc`: địa chỉ như GCN
pub fn goc(s: &str) -> String {
    py::cat_chu(&gop_trang(bo_dau_nhan(s)), " .,;").to_string()
}

/// `bang_tra()`: tên TDP cũ → [(xã cũ, TDP mới)], tên xã / phường cũ → {(phường mới, mã)}
#[derive(Debug, Clone, Default)]
pub struct BangTra {
    pub tdp: HashMap<String, Vec<(Option<String>, String)>>,
    pub phuong: HashMap<String, Vec<(String, String)>>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DiaChi2Cap {
    pub x: String,
    pub ma_xa: String,
    pub ok: bool,
    pub ly_do: String,
}

fn khong_doi(x: String, ma_xa: &str, ly_do: impl Into<String>) -> DiaChi2Cap {
    DiaChi2Cap {
        x,
        ma_xa: ma_xa.to_string(),
        ok: false,
        ly_do: ly_do.into(),
    }
}

/// `chuan_hoa` (bảng 2 cấp Việt Yên)
pub fn chuan_hoa(dia_chi: &str, bang: &BangTra) -> DiaChi2Cap {
    let goc = bo_nhan(dia_chi);
    if goc.is_empty() {
        return khong_doi(String::new(), "", "Không có địa chỉ thửa đất");
    }
    let mut parts: Vec<&str> = goc.split(',').map(cat).filter(|p| !p.is_empty()).collect();
    while let Some(k) = parts.last().map(|p| khoa(p)) {
        let tinh = k.contains("bac giang") || k.contains("bac ninh") || ["tinh", "tp", "thanh pho"].iter().any(|d| dau_la_tu(&k, d));
        if !tinh {
            break;
        }
        parts.pop();
    }
    while let Some(k) = parts.last().map(|p| khoa(p)) {
        let huyen = ["huyen", "thi xa", "tx", "quan"].iter().any(|d| dau_la_tu(&k, d));
        let viet_yen = || {
            let truoc = parts.len().checked_sub(2).and_then(|i| parts.get(i));
            k == "viet yen" && truoc.is_some_and(|p| bang.phuong.contains_key(bo_xa(&khoa(p))))
        };
        if !huyen && !viet_yen() {
            break;
        }
        parts.pop();
    }
    let Some(cuoi) = parts.last().copied() else {
        return khong_doi(goc, "", "Không nhận ra xã/thị trấn/phường trong địa chỉ");
    };
    let khoa_xa = khoa(cuoi);
    let ten_xa = bo_xa(&khoa_xa);
    let (phuong, ma_xa) = match bang.phuong.get(ten_xa).map(Vec::as_slice) {
        Some([(p, m)]) => (p, m),
        Some(cac) if !cac.is_empty() => {
            let mut ten: Vec<&str> = cac.iter().map(|(p, _)| p.as_str()).collect();
            ten.sort_unstable();
            let ly_do = format!("\"{cuoi}\" ứng với nhiều phường sau sáp nhập ({}): chọn tay", ten.join(", "));
            return khong_doi(goc, "", ly_do);
        }
        _ => return khong_doi(goc, "", "Không nhận ra xã/thị trấn/phường trong địa chỉ"),
    };
    parts.pop();
    for (i, p) in parts.iter().enumerate().rev() {
        let k = khoa(p);
        let ten = PREFIX_TDP.replace(&k, "");
        let cac = bang.tdp.get(ten.as_ref()).map_or(&[][..], Vec::as_slice);
        let mot = cac.first().filter(|d| cac.iter().all(|c| c.1 == d.1));
        let khop = cac.iter().find(|(q, _)| q.as_deref().is_none_or(|q| q == ten_xa)).or(mot);
        if let Some((_, tdp)) = khop {
            let mut x: Vec<&str> = parts.get(..i).unwrap_or(&[]).to_vec();
            x.extend([tdp.as_str(), phuong.as_str(), TINH_MOI]);
            return DiaChi2Cap {
                x: x.join(", "),
                ma_xa: ma_xa.clone(),
                ok: true,
                ly_do: String::new(),
            };
        }
    }
    let ly_do = if parts.is_empty() {
        "Địa chỉ không có tổ dân phố"
    } else {
        "Không nhận ra tổ dân phố trong địa chỉ"
    };
    khong_doi(goc, ma_xa, ly_do)
}

/// Cấu hình địa chỉ 2 cấp của địa bàn (`config.dia_chi_2_cap`).
#[derive(Debug, Clone, Default)]
pub struct CauHinh {
    pub xa_moi: String,
    pub tinh_moi: String,
    pub xa_cu: Vec<String>,
    /// thôn cũ → các thôn mới
    pub thon_doi: Nhom,
}

/// `hai_cap`. `thon`: danh sách thôn địa bàn; `thon_cu`: khóa thôn cũ (`khoa`) → các thôn mới. ma_xa của kết quả luôn rỗng.
pub fn hai_cap(dia_chi: &str, cfg: Option<&CauHinh>, thon: &[String], thon_cu: &Nhom, bang: &BangTra) -> DiaChi2Cap {
    let g = goc(dia_chi);
    if g.is_empty() {
        return khong_doi(String::new(), "", "Không có địa chỉ thường trú");
    }
    if let Some(kq) = cfg.and_then(|c| theo_cau_hinh(&g, c, thon, thon_cu)) {
        return kq;
    }
    let kq = chuan_hoa(&g, bang);
    if kq.ok {
        return DiaChi2Cap {
            ma_xa: String::new(),
            ..kq
        };
    }
    khong_doi(g, "", format!("{} — sửa tay theo 2 cấp mới (Thôn, Xã, Tỉnh)", kq.ly_do))
}

/// Phần theo cấu hình địa bàn; None = địa chỉ không thuộc xã cũ nào của cấu hình.
fn theo_cau_hinh(g: &str, cfg: &CauHinh, thon_ds: &[String], thon_cu: &Nhom) -> Option<DiaChi2Cap> {
    let parts: Vec<&str> = TACH_PHAN.split(g).filter(|p| !cat(p).is_empty()).collect();
    let mut xa: HashSet<String> = cfg.xa_cu.iter().map(|x| khoa(x)).collect();
    xa.insert(bo_xa(&khoa(&cfg.xa_moi)).to_string());
    let vt = parts.iter().position(|p| xa.contains(bo_xa(&khoa(p))))?;
    let truoc = parts.get(..vt).unwrap_or(&[]);
    let co_nhan = truoc.iter().find(|p| {
        let k = khoa(p);
        DAU_THON.iter().any(|d| k.starts_with(d))
    });
    let thon = cat(co_nhan.or(truoc.last()).copied().unwrap_or(""));
    let ten = cat(TEN_THON.find(thon).and_then(|m| thon.get(m.end()..)).unwrap_or(thon));
    let k = khoa(ten);
    let cuoi = |ds: &Nhom| {
        ds.iter()
            .rev()
            .find(|(t, _)| khoa(t) == k)
            .map(|(_, v)| v.clone())
            .filter(|v| !v.is_empty())
    };
    let cac = cuoi(&cfg.thon_doi)
        .or_else(|| lay(thon_cu, &k).cloned().filter(|v| !v.is_empty()))
        .or_else(|| {
            thon_ds
                .iter()
                .rev()
                .find(|x| khoa(x) == k)
                .filter(|x| !x.is_empty())
                .map(|x| vec![x.clone()])
        })
        .unwrap_or_default();
    Some(match &cac[..] {
        [mot] => DiaChi2Cap {
            x: format!("Thôn {mot}, {}, {}", cfg.xa_moi, cfg.tinh_moi),
            ma_xa: String::new(),
            ok: true,
            ly_do: String::new(),
        },
        [] if ten.is_empty() => khong_doi(g.to_string(), "", "địa chỉ không ghi thôn"),
        [] => khong_doi(
            g.to_string(),
            "",
            format!("thôn \"{ten}\" chưa có trong bảng đổi thôn hay danh sách thôn của địa bàn"),
        ),
        nhieu => khong_doi(
            g.to_string(),
            "",
            format!("thôn \"{ten}\" cũ đã tách về {} — chọn thôn mới bằng tay", nhieu.join(", ")),
        ),
    })
}
