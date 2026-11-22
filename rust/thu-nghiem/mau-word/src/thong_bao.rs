//! THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI: dựng từ mẫu trắng (ui/core/don_dang_ky.tao_thong_bao) và gộp nhiều thông báo (thong_bao_kq.gop).
//! Nội dung là một mô hình nhỏ (Khoi) — ước chiều cao trên mô hình rồi mới ghi ra XML.

use crate::chu::*;
use crate::tai_lieu::*;
use crate::xml::{Kq, Nut, The};

/// (cỡ thân, cỡ bảng, giãn dòng, cách sau đoạn, cách trên / dưới tên thông báo)
const MUC: [(f64, f64, f64, f64, f64, f64); 4] = [
    (13.0, 11.0, 1.15, 3.0, 18.0, 12.0),
    (13.0, 10.0, 1.0, 2.0, 10.0, 6.0),
    (12.0, 9.0, 1.0, 1.0, 6.0, 4.0),
    (11.0, 8.0, 1.0, 0.0, 4.0, 3.0),
];
const CAO_TRANG_MM: f64 = 297.0 - 20.0 - 20.0;
const EM_MM: f64 = 25.4 / 72.0;
const CAU_MUC5: &str = "5. Thông báo này chỉ ghi nhận thông tin về hiện trạng sử dụng đất theo kê khai của người sử dụng đất, không làm \
    phát sinh, xác lập hoặc công nhận quyền sử dụng đất và không phải là căn cứ pháp lý để người sử dụng đất thực hiện các quyền của người sử dụng \
    đất theo quy định của pháp luật.";

#[derive(Clone)]
struct Manh {
    chu: String,
    dam: bool,
    nghieng: bool,
}

fn m(chu: impl Into<String>, dam: bool, nghieng: bool) -> Manh {
    Manh {
        chu: chu.into(),
        dam,
        nghieng,
    }
}

#[derive(Clone)]
struct Doan {
    manh: Vec<Manh>,
    canh: Option<&'static str>,
    thut: f64,
    truoc: f64,
    sau: f64,
    dong: f64,
    co: f64,
    giu: bool,
}

impl Doan {
    fn moi(manh: Vec<Manh>) -> Doan {
        Doan {
            manh,
            canh: None,
            thut: 0.0,
            truoc: 0.0,
            sau: 3.0,
            dong: 1.15,
            co: 13.0,
            giu: false,
        }
    }

    fn xml(&self) -> The {
        doan(
            &DoanPr {
                canh: self.canh,
                truoc: Some(twip(self.truoc * 12700.0)),
                sau: Some(twip(self.sau * 12700.0)),
                dong: Some((twip((self.dong * 152_400.0).trunc()), "auto")),
                dong_dau: (self.thut > 0.0).then(|| twip(mm(self.thut))),
                giu_voi_sau: self.giu.then_some(true),
                ..Default::default()
            },
            self.manh
                .iter()
                .map(|x| {
                    run(
                        &x.chu,
                        Kieu {
                            dam: x.dam,
                            nghieng: x.nghieng,
                            co: Some(self.co),
                        },
                    )
                })
                .collect(),
        )
    }

    /// _cao_doan, _so_dong.
    fn cao(&self, rong: f64) -> f64 {
        let co = self.co;
        let co_max = if self.manh.is_empty() { 13.0 } else { co };
        let thut = if self.thut > 0.0 {
            twip(mm(self.thut)) as f64 * 635.0 / 36000.0
        } else {
            0.0
        };
        let gian = twip((self.dong * 152_400.0).trunc()) as f64 * 635.0 / 152_400.0;
        f64::from(so_dong(&self.manh, co, rong, thut)) * co_max * 1.15 * gian * EM_MM
            + (self.truoc + self.sau) * EM_MM
    }
}

fn rong_ky_tu(c: char) -> f64 {
    if c == ' ' {
        0.25
    } else if c.is_numeric() {
        0.5
    } else if c.is_uppercase() {
        0.68
    } else if c.is_alphabetic() {
        0.46
    } else {
        0.33
    }
}

fn so_dong(manh: &[Manh], co: f64, rong: f64, thut: f64) -> u32 {
    let mut tu: Vec<(f64, f64)> = vec![];
    for x in manh {
        let k = co * EM_MM * if x.dam { 1.08 } else { 1.0 };
        for (i, p) in x.chu.split(' ').enumerate() {
            if i > 0 {
                tu.push((0.0, 0.25 * k));
            }
            if !p.is_empty() {
                tu.push((p.chars().map(rong_ky_tu).sum::<f64>() * k, 0.0));
            }
        }
    }
    let (mut so, mut x, mut gioi, mut cho) = (1, 0.0, rong - thut, 0.0);
    for (w, cach) in tu {
        if cach != 0.0 {
            cho += cach;
            continue;
        }
        if x != 0.0 && x + cho + w > gioi {
            so += 1;
            x = w;
            gioi = rong;
        } else {
            x += cho + w;
        }
        cho = 0.0;
        while x > gioi {
            so += 1;
            x -= gioi;
            gioi = rong;
        }
    }
    so
}

enum Khoi {
    Doan(Doan),
    Bang {
        luoi: bool,
        rong: Vec<f64>,
        hang: Vec<(Option<&'static str>, Vec<Vec<Doan>>)>,
    },
}

impl Khoi {
    fn cao(&self, rong_trang: f64) -> f64 {
        match self {
            Khoi::Doan(d) => d.cao(rong_trang),
            Khoi::Bang { rong, hang, .. } => hang
                .iter()
                .map(|(_, o)| {
                    let cao = o
                        .iter()
                        .zip(rong)
                        .map(|(ds, w)| {
                            let r = (twip(mm(*w)) as f64 * 635.0 / 36000.0 - 3.8).max(5.0);
                            ds.iter().map(|d| d.cao(r)).sum::<f64>()
                        })
                        .fold(0.0, f64::max);
                    cao + 0.6
                })
                .sum(),
        }
    }

    fn xml(&self, kieu_luoi: &str) -> The {
        match self {
            Khoi::Doan(d) => d.xml(),
            Khoi::Bang {
                luoi,
                rong,
                hang: hs,
            } => {
                let cot: Vec<i64> = rong.iter().map(|w| twip(mm(*w))).collect();
                let mut t = bang(luoi.then_some(kieu_luoi), true, &cot);
                for (pr, os) in hs {
                    t.them(hang(
                        *pr,
                        os.iter()
                            .zip(&cot)
                            .map(|(ds, w)| o(*w, vec![], ds.iter().map(Doan::xml).collect()))
                            .collect(),
                    ));
                }
                t
            }
        }
    }
}

fn dung(mau: &str, d: &Don, tb: &Don, muc: (f64, f64, f64, f64, f64, f64)) -> Kq<Vec<Khoi>> {
    let (co, co_bang, gian, cach, tren, duoi) = muc;
    let ngay = Ngay::cua(tb.get("ngay"))?;
    let dia_danh = hoac(gon(d.get("dia_danh")), cho_ngan());
    let (cq1, cq2) = co_quan_xa(&gon(d.get("kinh_gui")))?;
    let giua = |manh: Vec<Manh>, sau: f64, dong: f64, co: f64| Doan {
        canh: Some("center"),
        sau,
        dong,
        co,
        ..Doan::moi(manh)
    };
    let mut ra = vec![];

    let mut trai = vec![giua(vec![m(&cq1, true, false)], 0.0, 1.0, 13.0)];
    if !cq2.is_empty() {
        trai.push(giua(vec![m(&cq2, true, false)], 0.0, 1.0, 13.0));
    }
    trai.push(giua(vec![m("_".repeat(10), false, false)], 6.0, 0.6, 13.0));
    let so = gon(tb.get("so"));
    let so = if so.contains('/') {
        so
    } else {
        format!("{}/{SO_TB}", hoac(so, "      ".into()))
    };
    trai.push(giua(
        vec![m(format!("Số: {so}"), false, false)],
        0.0,
        1.0,
        13.0,
    ));
    let phai = vec![
        giua(
            vec![m("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", true, false)],
            0.0,
            1.0,
            12.0,
        ),
        giua(
            vec![m("Độc lập - Tự do - Hạnh phúc", true, false)],
            0.0,
            1.0,
            13.0,
        ),
        giua(vec![m("_".repeat(26), false, false)], 6.0, 0.6, 13.0),
        giua(
            vec![m(
                format!(
                    "{dia_danh}, ngày {} tháng {} năm {}",
                    ngay.so_ngay(),
                    ngay.so_thang(),
                    ngay.y
                ),
                false,
                true,
            )],
            0.0,
            1.0,
            13.0,
        ),
    ];
    ra.push(Khoi::Bang {
        luoi: false,
        rong: vec![70.0, 95.0],
        hang: vec![(None, vec![trai, phai])],
    });
    ra.push(Khoi::Doan(Doan {
        canh: Some("center"),
        truoc: tren,
        sau: duoi,
        co: 14.0,
        ..Doan::moi(vec![m("THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI", true, false)])
    }));

    let muc = |manh: Vec<Manh>, thut: f64| {
        Khoi::Doan(Doan {
            canh: Some("both"),
            thut,
            sau: cach,
            dong: gian,
            co,
            ..Doan::moi(manh)
        })
    };
    let n = |s: &str| m(s, false, false);
    let g = |s: String, cho: String| m(hoac(gon_s(&s), cho), true, false);
    let t = |k: &str| gon(d.get(k));
    ra.push(muc(
        vec![m(
            "1. Thông tin người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất (1):",
            true,
            false,
        )],
        10.0,
    ));
    ra.push(muc(vec![n("a) Tên: "), g(ten_in(d)?, cho_dai())], 10.0));
    let cc = t("cccd");
    ra.push(muc(
        vec![
            n("b) Giấy tờ nhân thân/pháp nhân: "),
            g(
                if cc.is_empty() {
                    cc
                } else {
                    format!("CCCD {cc}")
                },
                cho_cccd(),
            ),
        ],
        10.0,
    ));
    ra.push(muc(
        vec![n("c) Địa chỉ: "), g(t("dia_chi"), cho_dai())],
        10.0,
    ));
    ra.push(muc(
        vec![m("2. Thông tin về thửa đất đăng ký (2):", true, false)],
        10.0,
    ));
    if mau == "nnN" {
        let ds = cac_thua(d);
        let sl = if ds.is_empty() {
            String::new()
        } else {
            ds.len().to_string()
        };
        ra.push(muc(
            vec![
                n("Tổng số thửa đất: "),
                g(sl, cho_ngan()),
                n("; thông tin từng thửa như sau:"),
            ],
            10.0,
        ));
        ra.push(bang_thua(mau, &ds, co_bang)?);
        ra.push(Khoi::Doan(Doan::moi(vec![])));
    } else {
        let (chung, rieng) = chung_rieng(d.get("dien_tich"), d.get("dt_chung"));
        ra.push(muc(
            vec![
                n("a) Thửa đất số: "),
                g(t("thua"), cho_ngan()),
                n("; b) Tờ bản đồ số: "),
                g(t("to"), cho_ngan()),
            ],
            10.0,
        ));
        ra.push(muc(
            vec![n("c) Địa chỉ: "), g(t("dia_chi_thua"), cho_dai())],
            10.0,
        ));
        ra.push(muc(
            vec![
                n("d) Diện tích: "),
                g(dien_tich(d.get("dien_tich")), cho_hep()),
                n(" m²: sử dụng chung: "),
                g(chung, cho_hep()),
                n(" m²; sử dụng riêng: "),
                g(rieng, cho_hep()),
                n(" m²"),
            ],
            10.0,
        ));
        ra.push(muc(
            vec![
                n("Diện tích quản lý: "),
                g(String::new(), cho_hep()),
                n(" m²"),
            ],
            14.0,
        ));
        ra.push(muc(
            vec![
                n("đ) Đang sử dụng/quản lý vào mục đích: "),
                g(muc_dich(mau, d.get("loai_dat")), cho_hep()),
                n(", từ thời điểm: "),
                g(t("thoi_diem"), cho_hep()),
            ],
            10.0,
        ));
        ra.push(muc(
            vec![
                n("e) Thời hạn đề nghị được sử dụng đất (3): "),
                g(thoi_han(d.get("thoi_han"))?, cho_ngan()),
            ],
            10.0,
        ));
        ra.push(muc(
            vec![
                n("g) Nguồn gốc sử dụng đất (4): "),
                g(t("nguon_goc"), cho_dai()),
            ],
            10.0,
        ));
    }
    ra.push(muc(
        vec![m(
            "3. Giấy tờ người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất đã nộp (5):",
            true,
            false,
        )],
        10.0,
    ));
    let gt = giay_to_da_nop(d);
    if gt.is_empty() {
        ra.push(muc(vec![n(&dong_cham())], 10.0));
    }
    for x in gt {
        ra.push(muc(vec![n(&format!("- {x}"))], 10.0));
    }
    ra.push(muc(
        vec![m(
            "4. Nội dung xác nhận của Ủy ban nhân dân cấp xã (6):",
            true,
            false,
        )],
        10.0,
    ));
    let ngay_dk = hoac(gon(tb.get("ngay_dk")), ngay.dd_mm_yyyy());
    let mut xn = gon_dong(tb.get("xac_nhan"));
    if xn.is_empty() {
        xn = xac_nhan_mac_dinh(d, &ngay_dk);
    }
    for x in xn {
        ra.push(muc(vec![n(&x)], 10.0));
    }
    ra.push(Khoi::Doan(Doan {
        canh: Some("both"),
        thut: 10.0,
        sau: (cach * 3.0).max(6.0),
        dong: gian,
        co,
        giu: true,
        ..Doan::moi(vec![n(CAU_MUC5)])
    }));

    let trai_p = |manh: Vec<Manh>, co: f64| Doan {
        sau: 0.0,
        dong: 1.0,
        co,
        ..Doan::moi(manh)
    };
    let mut trai = vec![trai_p(vec![m("Nơi nhận:", true, true)], 12.0)];
    let mut nn = gon_dong(tb.get("noi_nhan"));
    if nn.is_empty() {
        nn = vec!["- Người sử dụng đất;".into(), "- Lưu: VT.".into()];
    }
    trai.extend(nn.iter().map(|x| trai_p(vec![n(x)], 11.0)));
    let cq = [cq1, cq2]
        .into_iter()
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>()
        .join(" ");
    let phai = vec![
        giua(vec![m(cq, true, false)], 0.0, 1.0, 13.0),
        giua(vec![m("(Ký tên, đóng dấu)", false, true)], 0.0, 1.0, 13.0),
    ];
    ra.push(Khoi::Bang {
        luoi: false,
        rong: vec![75.0, 90.0],
        hang: vec![(Some("w:cantSplit"), vec![trai, phai])],
    });
    Ok(ra)
}

fn bang_thua(mau: &str, ds: &[Don], co: f64) -> Kq<Khoi> {
    let o = |s: String, dam: bool, canh: Option<&'static str>| {
        vec![Doan {
            canh,
            sau: 0.0,
            dong: 1.0,
            co,
            ..Doan::moi(vec![m(s, dam, false)])
        }]
    };
    let giua = Some("center");
    let dau = [
        "STT",
        "Thửa đất số",
        "Tờ bản đồ số",
        "Địa chỉ thửa đất",
        "Diện tích (m²)",
        "Sử dụng vào mục đích",
        "Thời hạn đề nghị được sử dụng đất",
        "Nguồn gốc sử dụng đất",
    ];
    let mut hang = vec![(
        Some("w:tblHeader"),
        dau.iter()
            .map(|s| o((*s).to_string(), true, giua))
            .collect::<Vec<_>>(),
    )];
    for (i, th) in ds.iter().enumerate() {
        let t = |k: &str| gon(th.get(k));
        let cot = [
            (i + 1).to_string(),
            t("thua"),
            t("to"),
            t("dia_chi"),
            dien_tich(th.get("dien_tich")),
            muc_dich(mau, th.get("loai_dat")),
            thoi_han(th.get("thoi_han"))?,
            t("nguon_goc"),
        ];
        hang.push((
            None,
            cot.into_iter()
                .enumerate()
                .map(|(j, s)| o(s, false, if j == 3 || j == 7 { None } else { giua }))
                .collect(),
        ));
    }
    if ds.is_empty() {
        hang.push((
            None,
            (0..8).map(|_| o(String::new(), false, giua)).collect(),
        ));
    }
    Ok(Khoi::Bang {
        luoi: true,
        rong: vec![9.0, 13.0, 13.0, 27.0, 16.0, 18.0, 20.0, 49.0],
        hang,
    })
}

/// Thông báo ở mức trình bày lớn nhất vừa một trang (không có thì vừa hai trang, không có nữa thì mức nhỏ nhất).
fn chon(mau: &str, d: &Don, tb: &Don) -> Kq<(Vec<Khoi>, f64)> {
    let tw = |x: f64| twip(mm(x)) as f64 * 635.0;
    let rong = (tw(210.0) - tw(30.0) - tw(15.0)) / 36000.0;
    let mut hai = None;
    let mut cuoi = None;
    for muc in MUC {
        let k = dung(mau, d, tb, muc)?;
        let trang = k.iter().map(|x| x.cao(rong)).sum::<f64>() / CAO_TRANG_MM;
        if trang <= 1.0 {
            return Ok((k, muc.0));
        }
        if hai.is_none() && trang <= 2.0 {
            hai = Some((k, muc.0));
        } else {
            cuoi = Some((k, muc.0));
        }
    }
    hai.or(cuoi).ok_or_else(|| "không có mức nào".into())
}

/// Mẫu trắng mặc định của python-docx (assets) + khổ A4, lề, kiểu Normal.
fn mau_trang(co: f64) -> Kq<TaiLieu> {
    let mut tl = TaiLieu::doc(include_bytes!("../mac_dinh.docx"))?;
    let s = tl
        .than_mut()?
        .con_dau_mut("w:sectPr")
        .ok_or("thiếu sectPr")?;
    let tw = |x: f64| twip(mm(x)).to_string();
    if let Some(p) = s.con_dau_mut("w:pgSz") {
        p.dat("w:w", &tw(210.0));
        p.dat("w:h", &tw(297.0));
    }
    if let Some(p) = s.con_dau_mut("w:pgMar") {
        for (k, v) in [
            ("w:top", 20.0),
            ("w:bottom", 20.0),
            ("w:left", 30.0),
            ("w:right", 15.0),
        ] {
            p.dat(k, &tw(v));
        }
    }
    let mut st = tl.goi.xml("word/styles.xml")?;
    let n = st
        .cac_mut()
        .find(|t| t.ten == "w:style" && t.lay("w:styleId") == Some("Normal"))
        .ok_or("mẫu trắng thiếu kiểu Normal")?;
    let mut pr = The::moi("w:rPr");
    pr.them(The::voi(
        "w:rFonts",
        &[
            ("w:ascii", "Times New Roman"),
            ("w:hAnsi", "Times New Roman"),
            ("w:eastAsia", "Times New Roman"),
        ],
    ));
    pr.them(The::voi(
        "w:sz",
        &[("w:val", ((co * 2.0) as i64).to_string().as_str())],
    ));
    n.them(pr);
    tl.goi.dat_xml("word/styles.xml", &st);
    Ok(tl)
}

fn tai_lieu(mau: &str, d: &Don, tb: &Don) -> Kq<TaiLieu> {
    let (khoi, co) = chon(mau, d, tb)?;
    let mut tl = mau_trang(co)?;
    let luoi = tl.ma_kieu("Table Grid")?;
    for k in &khoi {
        tl.them(k.xml(&luoi))?;
    }
    Ok(tl)
}

pub fn tao(mau: &str, d: &Don, tb: &Don) -> Kq<Vec<u8>> {
    tai_lieu(mau, d, tb)?.ghi()
}

/// Gộp: mỗi thông báo một section bắt đầu ở trang lẻ. Kiểu Normal lấy của thông báo đầu (như thong_bao_kq.gop).
pub fn gop(ds: &[(String, Don, Don)]) -> Kq<Vec<u8>> {
    let (dau, sau) = ds.split_first().ok_or("không có thông báo nào")?;
    let mut tl = tai_lieu(&dau.0, &dau.1, &dau.2)?;
    let s = tl
        .than_mut()?
        .con_dau_mut("w:sectPr")
        .ok_or("thiếu sectPr")?;
    s.con
        .insert(0, Nut::The(The::voi("w:type", &[("w:val", "oddPage")])));
    let sect = s.clone();
    let luoi = tl.ma_kieu("Table Grid")?;
    for (mau, d, tb) in sau {
        let mut p = doan(
            &DoanPr {
                truoc: Some(0),
                sau: Some(0),
                dong: Some((20, "exact")),
                giu_voi_sau: Some(false),
                ..Default::default()
            },
            vec![],
        );
        if let Some(pr) = p.con_dau_mut("w:pPr") {
            pr.them(sect.clone());
        }
        tl.them(p)?;
        for k in chon(mau, d, tb)?.0 {
            tl.them(k.xml(&luoi))?;
        }
    }
    tl.ghi()
}
