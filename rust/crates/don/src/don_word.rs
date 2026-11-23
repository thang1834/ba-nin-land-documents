//! Điền mẫu đơn Word (scripts/don_word.py): ô {{…}}, dòng Kính gửi, dòng ngày tháng, bảng Danh sách các thửa đất.

use std::collections::BTreeSet;
use std::sync::LazyLock;

use docx::bang::{self, bang, hang, o};
use docx::chu::{DoanPr, Kieu, cac_run, cac_run_mut, chu_doan, chu_run, dat_chu_run, dat_co, doan, run, thay_doan};
use docx::xml::{Nut, The};
use docx::{TaiLieu, khong_chac, mm, pt, twip};
use loi::ngay::Ngay;
use loi::{Kq, py};
use regex::Regex;

use crate::chu::dong_ngay;
use crate::so_dt::mau;

pub const KHOI_KY_THUT_MM: f64 = 72.0;
const KHOI_KY_CACH_PT: f64 = 12.0;
const O_BANG: &str = "{{TABLE_DANH_SACH}}";

/// Giá trị điền vào mẫu: (ô {{…}}, chữ), theo thứ tự thay.
pub type DuLieu = Vec<(String, String)>;

fn bat_dau(p: &The, dau: &str) -> bool {
    py::cat(&chu_doan(p)).starts_with(dau)
}

fn cac_doan_mut(than: &mut The) -> impl Iterator<Item = &mut The> {
    than.cac_mut().filter(|t| t.ten == "w:p")
}

/// Gọi `f` cho từng đoạn của mỗi ô `row.cells` (ô gộp: nhiều lần) trong các bảng trực tiếp ở thân.
fn doan_trong_bang(than: &mut The, f: &mut dyn FnMut(&mut The) -> Kq<()>) -> Kq<()> {
    for t in than.cac_mut().filter(|t| t.ten == "w:tbl") {
        for vi_tri in bang::cac_o(t)?.into_iter().flatten() {
            if let Some(c) = bang::o_tai_mut(t, vi_tri) {
                cac_doan_mut(c).try_for_each(&mut *f)?;
            }
        }
    }
    Ok(())
}

fn thay_trong_doan(p: &mut The, dl: &DuLieu) -> Kq<()> {
    let con = |p: &The| {
        let s = chu_doan(p);
        dl.iter().any(|(k, _)| s.contains(k.as_str()))
    };
    if !con(p) {
        return Ok(());
    }
    // thay trong từng run trước để giữ định dạng từng đoạn
    for r in cac_run_mut(p) {
        for (k, v) in dl {
            let s = chu_run(r);
            if s.contains(k.as_str()) {
                dat_chu_run(r, &s.replace(k.as_str(), v))?;
            }
        }
    }
    if !con(p) {
        return Ok(());
    }
    // ô bị Word chia nhiều run: gom về run đầu
    let mut s = chu_doan(p);
    for (k, v) in dl {
        s = s.replace(k.as_str(), v);
    }
    if cac_run(p).next().is_none() {
        return khong_chac("ô {{…}} nằm ngoài run");
    }
    thay_doan(p, &s)
}

/// `replace_placeholders(doc, data)`
pub fn thay_o(than: &mut The, dl: &DuLieu) -> Kq<()> {
    for p in cac_doan_mut(than) {
        if !chu_doan(p).contains(O_BANG) {
            thay_trong_doan(p, dl)?;
        }
    }
    doan_trong_bang(than, &mut |p| thay_trong_doan(p, dl))
}

/// `remaining_placeholders(doc)`
pub fn con_sot(than: &mut The) -> Kq<BTreeSet<String>> {
    static O: LazyLock<Regex> = LazyLock::new(|| mau(r"\{\{[A-Z_]+\}\}"));
    let mut ra = BTreeSet::new();
    let mut tim = |p: &The| ra.extend(O.find_iter(&chu_doan(p)).map(|m| m.as_str().to_string()));
    than.cac_ten("w:p").for_each(&mut tim);
    doan_trong_bang(than, &mut |p| {
        tim(p);
        Ok(())
    })?;
    Ok(ra)
}

/// `dat_kinh_gui(doc, noi_nhan)`
pub fn dat_kinh_gui(than: &mut The, noi_nhan: &str) -> Kq<()> {
    let Some(p) = cac_doan_mut(than).find(|p| bat_dau(p, "Kính gửi")) else {
        return Ok(());
    };
    thay_doan(p, "Kính gửi: ")?;
    let dinh_dang = cac_run(p).next().and_then(|r| r.con_dau("w:rPr")).cloned();
    let mut r = run(noi_nhan, Kieu::default())?;
    if let Some(x) = dinh_dang {
        r.con.insert(0, Nut::The(x));
    }
    dat_co(&mut r, "w:b", true);
    p.them(r);
    Ok(())
}

/// Chữ sau "Kính gửi:" của một mẫu (phần cuối của don_dang_ky.kinh_gui_mac_dinh).
pub fn kinh_gui_trong_mau(tl: &TaiLieu) -> Kq<String> {
    for p in tl.than()?.cac_ten("w:p") {
        if bat_dau(p, "Kính gửi") {
            let s = chu_doan(p);
            return Ok(py::cat(s.split_once(':').map_or(s.as_str(), |x| x.1)).to_string());
        }
    }
    Ok(String::new())
}

/// `chuan_dong_ngay(doc)`: dòng địa danh, ngày tháng năm nghiêng cả dòng, không đậm.
pub fn chuan_dong_ngay(than: &mut The) -> Kq<()> {
    static DONG: LazyLock<Regex> = LazyLock::new(|| mau(r"^[^\n]+, ngày [^\n]+ tháng [^\n]+ năm "));
    doan_trong_bang(than, &mut |p| {
        if DONG.is_match(&chu_doan(p)) {
            for r in cac_run_mut(p) {
                if chu_run(r).contains('\n') {
                    break;
                }
                dat_co(r, "w:i", true);
                dat_co(r, "w:b", false);
            }
        }
        Ok(())
    })
}

/// Một dòng của bảng Danh sách các thửa đất, chữ đã chuẩn hóa.
pub struct Thua {
    pub so_thua: String,
    pub so_to: String,
    pub dia_chi: String,
    pub dien_tich: String,
    pub loai_dat: String,
    pub thoi_han: String,
    pub nguon_goc: String,
}

/// `create_land_table(doc, land_list, ngày, dia_danh, mau_dia_chi)`; mau_dia_chi: RRGGBB (None = màu chữ thường).
pub fn bang_thua(tl: &mut TaiLieu, ds: &[Thua], ngay: Ngay, dia_danh: &str, mau_dia_chi: Option<&str>) -> Kq<()> {
    let Some(p) = cac_doan_mut(tl.than_mut()?).find(|p| chu_doan(p).contains(O_BANG)) else {
        return Ok(());
    };
    p.bo_tru("w:pPr");
    let rong = twip(tl.rong_chu()? / 8);
    let kieu = tl.ma_kieu_bang("Table Grid")?;

    let trai = DoanPr::default();
    let giua = DoanPr {
        canh: Some("center"),
        ..DoanPr::default()
    };
    let thuong = Kieu::default();
    let o_giua = |pr: &DoanPr, s: &str, k: Kieu| {
        let giua_doc = The::voi("w:vAlign", &[("w:val", "center")]);
        Ok::<_, loi::Loi>(o(rong, vec![giua_doc], vec![doan(pr, vec![run(s, k)?])]))
    };
    let mut t = bang(kieu.as_deref(), false, &[rong; 8]);
    let dau = [
        "Số\nthứ\ntự",
        "Thửa\nđất số\n(nếu có)",
        "Tờ bản\nđồ số\n(nếu có)",
        "Địa chỉ thửa đất",
        "Diện tích\n(m²)",
        "Sử\ndụng\nvào\nmục\nđích",
        "Thời hạn\nđề nghị được sử\ndụng đất",
        "Nguồn gốc sử\ndụng đất",
    ];
    let k_dau = Kieu {
        dam: true,
        co: Some(11.0),
        ..thuong
    };
    let k_so = Kieu {
        nghieng: true,
        co: Some(10.0),
        ..thuong
    };
    t.them(hang(None, dau.iter().map(|s| o_giua(&giua, s, k_dau)).collect::<Kq<_>>()?));
    let so = (1..=8).map(|i| o_giua(&giua, &format!("({i})"), k_so)).collect::<Kq<_>>()?;
    t.them(hang(None, so));
    for (i, th) in ds.iter().enumerate() {
        let stt = (i + 1).to_string();
        let cot = [
            &stt,
            &th.so_thua,
            &th.so_to,
            &th.dia_chi,
            &th.dien_tich,
            &th.loai_dat,
            &th.thoi_han,
            &th.nguon_goc,
        ];
        let mot = |(j, s): (usize, &&String)| {
            let kieu = Kieu {
                mau: if j == 3 { mau_dia_chi } else { None },
                ..thuong
            };
            o_giua(if matches!(j, 3 | 7) { &trai } else { &giua }, s, kieu)
        };
        t.them(hang(None, cot.iter().enumerate().map(mot).collect::<Kq<_>>()?));
    }
    let nghieng = Kieu { nghieng: true, ..thuong };
    let dam = Kieu { dam: true, ..thuong };
    let khoi_ky = doan(
        &DoanPr {
            trai: Some(twip(mm(KHOI_KY_THUT_MM))),
            truoc: Some(twip(pt(KHOI_KY_CACH_PT))),
            ..giua.clone()
        },
        vec![
            run(&dong_ngay(dia_danh, ngay), nghieng)?,
            run("\n", thuong)?,
            run("Người kê khai", dam)?,
            run("\n", thuong)?,
            run("(Người sử dụng đất/Người quản lý đất)", nghieng)?,
            run("\n", thuong)?,
            run("(Ký và ghi rõ họ tên)", nghieng)?,
        ],
    );
    let khong = |c: &str| The::voi(c, &[("w:val", "nil")]);
    let vien = The::gom("w:tcBorders", vec![khong("w:left"), khong("w:bottom"), khong("w:right")]);
    let gop = The::voi("w:gridSpan", &[("w:val", "8")]);
    t.them(hang(None, vec![o(rong * 8, vec![gop, vien], vec![khoi_ky])]));
    tl.them(t)
}
