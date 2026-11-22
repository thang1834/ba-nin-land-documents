//! tao_don: điền mẫu đơn ĐKĐĐ (ui/core/don_dang_ky.tao_don + scripts/don_word).

use crate::chu::*;
use crate::tai_lieu::*;
use crate::xml::{Kq, Nut, The};
use regex::Regex;

const KHOI_KY_THUT_MM: f64 = 72.0;

fn co_ky_tu(p: &The, dau: &str) -> bool {
    chu_doan(p).trim().starts_with(dau)
}

/// don_word._replace_in_paragraph.
fn thay_trong_doan(p: &mut The, dl: &[(String, String)]) {
    let con = |p: &The| {
        let s = chu_doan(p);
        dl.iter().any(|(k, _)| s.contains(k))
    };
    if !con(p) {
        return;
    }
    for r in cac_run_mut(p) {
        for (k, v) in dl {
            let s = chu_run(r);
            if s.contains(k) {
                dat_chu_run(r, &s.replace(k, v));
            }
        }
    }
    if !con(p) {
        return;
    }
    // ô {{…}} bị Word chia nhiều run: gom về run đầu
    let mut s = chu_doan(p);
    for (k, v) in dl {
        s = s.replace(k, v);
    }
    for (i, r) in cac_run_mut(p).into_iter().enumerate() {
        dat_chu_run(r, if i == 0 { &s } else { "" });
    }
}

/// Gọi `f` cho từng đoạn trong ô của các bảng trực tiếp ở thân.
fn doan_trong_bang(than: &mut The, f: &mut dyn FnMut(&mut The)) {
    for t in than.cac_mut().filter(|t| t.ten == "w:tbl") {
        for r in t.cac_mut().filter(|t| t.ten == "w:tr") {
            for c in r.cac_mut().filter(|t| t.ten == "w:tc") {
                c.cac_mut().filter(|t| t.ten == "w:p").for_each(&mut *f);
            }
        }
    }
}

fn thay_o(than: &mut The, dl: &[(String, String)]) {
    for p in than.cac_mut().filter(|t| t.ten == "w:p") {
        if !chu_doan(p).contains("{{TABLE_DANH_SACH}}") {
            thay_trong_doan(p, dl);
        }
    }
    doan_trong_bang(than, &mut |p| thay_trong_doan(p, dl));
}

fn dat_kinh_gui(than: &mut The, noi_nhan: &str) {
    let Some(p) = than
        .cac_mut()
        .filter(|t| t.ten == "w:p")
        .find(|p| co_ky_tu(p, "Kính gửi"))
    else {
        return;
    };
    thay_doan(p, "Kính gửi: ");
    let rpr = p
        .cac()
        .find(|t| t.ten == "w:r")
        .and_then(|r| r.con_dau("w:rPr"))
        .cloned();
    let mut r = run(noi_nhan, Kieu::default());
    if let Some(x) = rpr {
        r.con.insert(0, Nut::The(x));
    }
    dat_co(&mut r, "w:b", true);
    p.them(r);
}

fn dat_giay_to(than: &mut The, gt: &[String]) -> Kq<()> {
    let rx = Regex::new(r"^\s*\((\d)\)")?;
    let mut trong = false;
    for p in than.cac_mut().filter(|t| t.ten == "w:p") {
        if !trong {
            trong = co_ky_tu(p, "3. Những giấy tờ");
            continue;
        }
        let s = chu_doan(p);
        let Some(m) = rx.captures(&s) else { break };
        let k: usize = m[1].parse()?;
        let v = k
            .checked_sub(1)
            .and_then(|i| gt.get(i))
            .cloned()
            .unwrap_or_default();
        thay_doan(
            p,
            &if v.is_empty() {
                format!("({k}){}", dong_cham())
            } else {
                format!("({k}) {v}")
            },
        );
    }
    Ok(())
}

/// don_word.chuan_dong_ngay: dòng địa danh, ngày tháng năm nghiêng cả dòng, không đậm.
fn chuan_dong_ngay(than: &mut The) -> Kq<()> {
    let rx = Regex::new(r"^[^\n]+, ngày [^\n]+ tháng [^\n]+ năm ")?;
    doan_trong_bang(than, &mut |p| {
        if !rx.is_match(&chu_doan(p)) {
            return;
        }
        for r in cac_run_mut(p) {
            if chu_run(r).contains('\n') {
                break;
            }
            dat_co(r, "w:i", true);
            dat_co(r, "w:b", false);
        }
    });
    Ok(())
}

/// Đơn có chữ ký: bỏ tối đa 3 đoạn trống phía trên mục 1 (giữ đoạn trống đầu tiên).
fn bot_dong_trong(than: &mut The) {
    let mut bo = vec![];
    for (i, n) in than.con.iter().enumerate() {
        let Nut::The(p) = n else { continue };
        if p.ten != "w:p" {
            continue;
        }
        let s = chu_doan(p);
        if s.trim().starts_with("1.") {
            break;
        }
        let mut hinh = false;
        p.duyet(&mut |t| hinh |= t.ten == "w:drawing" || t.ten == "w:br");
        if s.trim().is_empty() && !hinh {
            bo.push(i);
        }
    }
    for i in bo.into_iter().skip(1).take(3).rev() {
        than.con.remove(i);
    }
}

fn bang_thua(tl: &mut TaiLieu, ds: &[Don], ngay: &Ngay, dia_danh: &str) -> Kq<()> {
    let kieu = tl.ma_kieu("Table Grid")?;
    let rong = twip((tl.rong_chu()? / 8) as f64);
    let than = tl.than_mut()?;
    let Some(p) = than
        .cac_mut()
        .filter(|t| t.ten == "w:p")
        .find(|p| chu_doan(p).contains("{{TABLE_DANH_SACH}}"))
    else {
        return Ok(());
    };
    p.con
        .retain(|n| matches!(n, Nut::The(t) if t.ten == "w:pPr"));

    let giua = DoanPr {
        canh: Some("center"),
        ..Default::default()
    };
    let o_giua = |doan: The| {
        o(
            rong,
            vec![The::voi("w:vAlign", &[("w:val", "center")])],
            vec![doan],
        )
    };
    let mut t = bang(Some(&kieu), false, &[rong; 8]);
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
        ..Default::default()
    };
    let k_so = Kieu {
        nghieng: true,
        co: Some(10.0),
        ..Default::default()
    };
    t.them(hang(
        None,
        dau.iter()
            .map(|s| o_giua(doan(&giua, vec![run(s, k_dau)])))
            .collect(),
    ));
    t.them(hang(
        None,
        (1..=8)
            .map(|i| o_giua(doan(&giua, vec![run(&format!("({i})"), k_so)])))
            .collect(),
    ));
    for (i, th) in ds.iter().enumerate() {
        let cot = [
            (i + 1).to_string(),
            gon(th.get("thua")),
            gon(th.get("to")),
            gon(th.get("dia_chi")),
            dien_tich(th.get("dien_tich")),
            ma(th.get("loai_dat")),
            thoi_han(th.get("thoi_han"))?,
            gon(th.get("nguon_goc")),
        ];
        t.them(hang(
            None,
            cot.iter()
                .enumerate()
                .map(|(j, s)| {
                    let pr = if j == 3 || j == 7 {
                        DoanPr::default()
                    } else {
                        giua.clone()
                    };
                    o_giua(doan(&pr, vec![run(s, Kieu::default())]))
                })
                .collect(),
        ));
    }
    let nghieng = Kieu {
        nghieng: true,
        ..Default::default()
    };
    let khoi_ky = doan(
        &DoanPr {
            canh: Some("center"),
            trai: Some(twip(mm(KHOI_KY_THUT_MM))),
            truoc: Some(240),
            ..Default::default()
        },
        vec![
            run(
                &format!(
                    "{dia_danh}, ngày {} tháng {} năm {}",
                    ngay.so_ngay(),
                    ngay.so_thang(),
                    ngay.y
                ),
                nghieng,
            ),
            run("\n", Kieu::default()),
            run(
                "Người kê khai",
                Kieu {
                    dam: true,
                    ..Default::default()
                },
            ),
            run("\n", Kieu::default()),
            run("(Người sử dụng đất/Người quản lý đất)", nghieng),
            run("\n", Kieu::default()),
            run("(Ký và ghi rõ họ tên)", nghieng),
        ],
    );
    let mut vien = The::moi("w:tcBorders");
    for c in ["w:left", "w:bottom", "w:right"] {
        vien.them(The::voi(c, &[("w:val", "nil")]));
    }
    t.them(hang(
        None,
        vec![o(
            rong * 8,
            vec![The::voi("w:gridSpan", &[("w:val", "8")]), vien],
            vec![khoi_ky],
        )],
    ));
    tl.them(t)
}

fn dat_chu_ky(tl: &mut TaiLieu, png: &[u8], ten: &str) -> Kq<()> {
    // các ô cần ký: (bảng, hàng, ô) theo thứ tự trong thân
    let mut cho = vec![];
    for (i, t) in tl.than()?.con.iter().enumerate() {
        let Nut::The(t) = t else { continue };
        if t.ten != "w:tbl" {
            continue;
        }
        'bang: for (j, r) in t.con.iter().enumerate() {
            let Nut::The(r) = r else { continue };
            for (k, c) in r.con.iter().enumerate() {
                let Nut::The(c) = c else { continue };
                let mut hinh = false;
                c.duyet(&mut |t| hinh |= t.ten == "w:drawing");
                if c.ten == "w:tc" && chu_o(c).contains("ghi rõ họ tên") && !hinh {
                    cho.push((i, j, k));
                    break 'bang;
                }
            }
        }
    }
    for (i, j, k) in cho {
        let r = tl.run_anh(png, None, Some(mm(15.0)))?;
        let than = tl.than_mut()?;
        let Some(Nut::The(t)) = than.con.get_mut(i) else {
            continue;
        };
        let Some(Nut::The(h)) = t.con.get_mut(j) else {
            continue;
        };
        let Some(Nut::The(c)) = h.con.get_mut(k) else {
            continue;
        };
        let trai = c
            .con_dau("w:p")
            .and_then(|p| p.con_dau("w:pPr"))
            .and_then(|p| p.con_dau("w:ind"))
            .and_then(|i| i.lay("w:left"))
            .and_then(|v| v.parse().ok());
        c.them(doan(
            &DoanPr {
                canh: Some("center"),
                truoc: Some(twip(mm(1.0))),
                sau: Some(0),
                trai,
                ..Default::default()
            },
            vec![r],
        ));
        if !ten.is_empty() {
            c.them(doan(
                &DoanPr {
                    canh: Some("center"),
                    sau: Some(0),
                    trai,
                    ..Default::default()
                },
                vec![run(
                    ten,
                    Kieu {
                        dam: true,
                        ..Default::default()
                    },
                )],
            ));
        }
    }
    Ok(())
}

fn trang_cccd(tl: &mut TaiLieu, anh: &[Vec<u8>]) -> Kq<()> {
    let mut r = The::moi("w:r");
    r.them(The::voi("w:br", &[("w:type", "page")]));
    tl.them(doan(&DoanPr::default(), vec![r]))?;
    for (i, a) in anh.iter().enumerate() {
        let r = tl.run_anh(a, Some(mm(85.6)), None)?;
        let pr = DoanPr {
            canh: Some("center"),
            truoc: Some(twip(mm(if i > 0 { 12.0 } else { 6.0 }))),
            sau: Some(0),
            ..Default::default()
        };
        tl.them(doan(&pr, vec![r]))?;
    }
    Ok(())
}

/// Các ô {{…}} còn sót.
fn con_sot(than: &The) -> Kq<Vec<String>> {
    let rx = Regex::new(r"\{\{[A-Z_]+\}\}")?;
    let mut ra = vec![];
    than.duyet(&mut |t| {
        if t.ten == "w:p" {
            for m in rx.find_iter(&chu_doan(t)) {
                ra.push(m.as_str().to_string());
            }
        }
    });
    Ok(ra)
}

pub fn tao_don(
    mau_tep: &[u8],
    mau: &str,
    d: &Don,
    chu_ky: Option<&[u8]>,
    cccd: &[Vec<u8>],
) -> Kq<Vec<u8>> {
    let mut tl = TaiLieu::doc(mau_tep)?;
    let ngay = Ngay::cua(d.get("ngay"))?;
    let o_ = |k: &str, cho: String| hoac(gon(d.get(k)), cho);
    let dia_danh = o_("dia_danh", cho_ngan());
    let mut dl: Vec<(String, String)> = vec![];
    let mut dat = |k: &str, v: String| dl.push((format!("{{{{{k}}}}}"), v));
    dat("HO_TEN", o_("ho_ten", cham(16)).to_uppercase());
    dat("NAM_SINH", hoac(nam_sinh(d.get("nam_sinh"))?, cham(6)));
    dat("SO_CCCD", o_("cccd", cho_cccd()));
    dat("DIA_CHI_CHU", o_("dia_chi", cho_dai()));
    dat("DIEN_THOAI", o_("dien_thoai", cham(8)));
    dat("EMAIL", o_("email", cham(9)));
    dat("DIA_DANH", dia_danh.clone());
    dat("NGAY", ngay.so_ngay());
    dat("THANG", ngay.so_thang());
    dat("NAM", ngay.y.to_string());
    let ds = if mau == "nnN" { cac_thua(d) } else { vec![] };
    if mau == "nnN" {
        dat(
            "SO_LUONG_THUA",
            if ds.is_empty() {
                cho_ngan()
            } else {
                ds.len().to_string()
            },
        );
    } else {
        let (chung, rieng) = chung_rieng(d.get("dien_tich"), d.get("dt_chung"));
        dat("SO_THUA", o_("thua", cho_ngan()));
        dat("SO_TO", o_("to", cho_ngan()));
        dat("DIA_CHI_THUA", o_("dia_chi_thua", cho_dai()));
        dat("DIEN_TICH", hoac(dien_tich(d.get("dien_tich")), cho_hep()));
        dat("DT_CHUNG", chung);
        dat("DT_RIENG", rieng);
        dat("DT_QUAN_LY", cho_hep());
        dat("LOAI_DAT", hoac(ma(d.get("loai_dat")), cho_hep()));
        dat("THOI_DIEM", o_("thoi_diem", cho_hep()));
        dat("THOI_HAN", hoac(thoi_han(d.get("thoi_han"))?, cho_ngan()));
        dat("NGUON_GOC", o_("nguon_goc", cho_dai()));
    }
    let than = tl.than_mut()?;
    if chu_ky.is_some() {
        bot_dong_trong(than);
    }
    dat_kinh_gui(than, &o_("kinh_gui", cho_dai()));
    dat_giay_to(than, &danh_sach(d.get("giay_to")))?;
    thay_o(than, &dl);
    chuan_dong_ngay(than)?;
    if mau == "nnN" {
        bang_thua(&mut tl, &ds, &ngay, &dia_danh)?;
    }
    let sot = con_sot(tl.than()?)?;
    if !sot.is_empty() {
        return Err(format!("mẫu còn ô chưa điền được: {}", sot.join(", ")).into());
    }
    if let Some(k) = chu_ky {
        dat_chu_ky(&mut tl, k, &gon(d.get("ho_ten")).to_uppercase())?;
    }
    if !cccd.is_empty() {
        trang_cccd(&mut tl, cccd)?;
    }
    tl.ghi()
}
