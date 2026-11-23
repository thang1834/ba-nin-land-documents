//! THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI: dựng từ mẫu trắng của python-docx (don_dang_ky.tao_thong_bao), gộp nhiều thông báo
//! (thong_bao_kq.gop). Nội dung là một mô hình nhỏ ([`Khoi`]): ước chiều cao trên mô hình để chọn mức trình bày, rồi mới ghi ra XML.

use std::sync::LazyLock;

use docx::bang::{bang, hang, o};
use docx::chu::{DoanPr, Kieu, doan, nua_diem, run};
use docx::xml::{Nut, The};
use docx::{TaiLieu, khong_chac, mm, pt, twip};
use loi::gia::Tu;
use loi::{Kq, Loi, py};
use unicode_properties::{GeneralCategoryGroup, UnicodeGeneralCategory};

use crate::MacDinh;
use crate::chu::{
    self, CHO_CCCD, CHO_DAI, CHO_HEP, CHO_NGAN, SO_TB, cac_thua, cham, chung_rieng, dien_tich, dong_cham, dong_ngay, giay_to_da_nop,
    gon_dong, hoac, muc_dich, o_hoac, ten_in, thoi_diem, thoi_han,
};

/// Một mức trình bày: cỡ thân, cỡ bảng, giãn dòng, cách sau đoạn, cách trên / dưới tên thông báo.
#[derive(Clone, Copy)]
struct Muc {
    co: f64,
    co_bang: f64,
    gian: f64,
    cach: f64,
    tren: f64,
    duoi: f64,
}

const fn muc(co: f64, co_bang: f64, gian: f64, cach: f64, tren: f64, duoi: f64) -> Muc {
    Muc {
        co,
        co_bang,
        gian,
        cach,
        tren,
        duoi,
    }
}

const MUC: [Muc; 4] = [
    muc(13.0, 11.0, 1.15, 3.0, 18.0, 12.0),
    muc(13.0, 10.0, 1.0, 2.0, 10.0, 6.0),
    muc(12.0, 9.0, 1.0, 1.0, 6.0, 4.0),
    muc(11.0, 8.0, 1.0, 0.0, 4.0, 3.0),
];
const CO_TB: f64 = 13.0;
const CAO_TRANG_MM: f64 = 297.0 - 20.0 - 20.0;
const EM_MM: f64 = 25.4 / 72.0;
const EMU_MM: f64 = 36000.0;
const CAU_MUC5: &str = "5. Thông báo này chỉ ghi nhận thông tin về hiện trạng sử dụng đất theo kê khai của người sử dụng đất, không làm \
    phát sinh, xác lập hoặc công nhận quyền sử dụng đất và không phải là căn cứ pháp lý để người sử dụng đất thực hiện các quyền của \
    người sử dụng đất theo quy định của pháp luật.";

/// Độ dài (mm) sau khi ghi vào file theo twip rồi đọc lại.
#[allow(clippy::cast_precision_loss)]
fn qua_twip(x: f64) -> f64 {
    (twip(mm(x)) * 635) as f64 / EMU_MM
}

/// `sum()` số thực của Python ≥ 3.12 (cộng có bù).
fn tong(ds: impl Iterator<Item = f64>) -> f64 {
    let (mut tong, mut bu) = (0.0_f64, 0.0);
    for x in ds {
        let t = tong + x;
        bu += if tong.abs() >= x.abs() { (tong - t) + x } else { (x - t) + tong };
        tong = t;
    }
    if bu != 0.0 && bu.is_finite() { tong + bu } else { tong }
}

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
    /// thụt dòng đầu (mm)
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
            co: CO_TB,
            giu: false,
        }
    }

    /// Giãn dòng theo w:line (240 = một dòng).
    #[allow(clippy::cast_possible_truncation)]
    fn line(&self) -> i64 {
        twip((self.dong * 152_400.0) as i64)
    }

    fn xml(&self) -> Kq<The> {
        let pr = DoanPr {
            canh: self.canh,
            truoc: Some(twip(pt(self.truoc))),
            sau: Some(twip(pt(self.sau))),
            dong: Some((self.line(), "auto")),
            dong_dau: (self.thut > 0.0).then(|| twip(mm(self.thut))),
            giu_voi_sau: self.giu.then_some(true),
            ..DoanPr::default()
        };
        let mot = |x: &Manh| {
            let k = Kieu {
                dam: x.dam,
                nghieng: x.nghieng,
                co: Some(self.co),
                mau: None,
            };
            run(&x.chu, k)
        };
        Ok(doan(&pr, self.manh.iter().map(mot).collect::<Kq<_>>()?))
    }

    /// `_cao_doan`
    #[allow(clippy::cast_precision_loss)]
    fn cao(&self, rong: f64) -> f64 {
        let co = if self.manh.is_empty() { CO_TB } else { self.co };
        let thut = if self.thut > 0.0 { qua_twip(self.thut) } else { 0.0 };
        let gian = (self.line() * 635) as f64 / 152_400.0;
        f64::from(so_dong(&self.manh, self.co, rong, thut)) * co * 1.15 * gian * EM_MM + (self.truoc + self.sau) * EM_MM
    }
}

/// `_rong_ky_tu`
fn rong_ky_tu(c: char) -> f64 {
    let mut b = [0; 4];
    if c == ' ' {
        0.25
    } else if py::isdigit(c.encode_utf8(&mut b)) {
        0.5
    } else if c.is_uppercase() {
        0.68
    } else if c.general_category_group() == GeneralCategoryGroup::Letter {
        0.46
    } else {
        0.33
    }
}

/// `_so_dong`
fn so_dong(manh: &[Manh], co: f64, rong: f64, thut: f64) -> u32 {
    let mut tu: Vec<(f64, f64)> = vec![];
    for x in manh {
        let k = co * EM_MM * if x.dam { 1.08 } else { 1.0 };
        for (i, p) in x.chu.split(' ').enumerate() {
            if i > 0 {
                tu.push((0.0, 0.25 * k));
            }
            if !p.is_empty() {
                tu.push((tong(p.chars().map(rong_ky_tu)) * k, 0.0));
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

/// Các đoạn của một ô.
type OBang = Vec<Doan>;

enum Khoi {
    Doan(Doan),
    Bang {
        luoi: bool,
        /// mm
        rong: &'static [f64],
        /// (thẻ trong w:trPr, các ô)
        hang: Vec<(Option<&'static str>, Vec<OBang>)>,
    },
}

impl Khoi {
    /// `_cao_uoc_mm`: cộng thêm vào `cao` theo đúng thứ tự cộng của bản Python.
    fn cong_cao(&self, cao: &mut f64, rong_trang: f64) {
        match self {
            Khoi::Doan(d) => *cao += d.cao(rong_trang),
            Khoi::Bang { rong, hang, .. } => {
                for (_, cac_o) in hang {
                    let cao_o = |(ds, w): (&OBang, &f64)| {
                        let r = (qua_twip(*w) - 3.8).max(5.0);
                        tong(ds.iter().map(|d| d.cao(r)))
                    };
                    *cao += cac_o.iter().zip(*rong).map(cao_o).fold(0.0, f64::max) + 0.6;
                }
            }
        }
    }

    fn xml(&self, kieu_luoi: Option<&str>) -> Kq<The> {
        match self {
            Khoi::Doan(d) => d.xml(),
            Khoi::Bang { luoi, rong, hang: hs } => {
                let cot: Vec<i64> = rong.iter().map(|w| twip(mm(*w))).collect();
                let mut t = bang(if *luoi { kieu_luoi } else { None }, true, &cot);
                for (pr, cac_o) in hs {
                    let mot = |(ds, w): (&OBang, &i64)| Ok(o(*w, vec![], ds.iter().map(Doan::xml).collect::<Kq<_>>()?));
                    t.them(hang(*pr, cac_o.iter().zip(&cot).map(mot).collect::<Kq<_>>()?));
                }
                Ok(t)
            }
        }
    }
}

/// `_tao_thong_bao` ở một mức trình bày.
fn dung(mau: &str, d: &Tu, tb: &Tu, md: &MacDinh, muc_tb: Muc) -> Kq<Vec<Khoi>> {
    let Muc { co, gian, cach, .. } = muc_tb;
    let ngay = chu::ngay_hoac(tb.lay("ngay"), md.hom_nay)?;
    let dia_danh = hoac(o_hoac(d, "dia_danh", &md.dia_danh)?, CHO_NGAN);
    let (cq1, cq2) = chu::co_quan_xa(&o_hoac(d, "kinh_gui", &md.kinh_gui)?);
    let giua = |manh: Manh, sau: f64, dong: f64, co: f64| Doan {
        canh: Some("center"),
        sau,
        dong,
        co,
        ..Doan::moi(vec![manh])
    };
    let mut ra = vec![];

    // đầu văn bản: tên cơ quan + số (trái), quốc hiệu + địa danh, ngày (phải)
    let mut trai = vec![giua(m(&cq1, true, false), 0.0, 1.0, 13.0)];
    if !cq2.is_empty() {
        trai.push(giua(m(&cq2, true, false), 0.0, 1.0, 13.0));
    }
    trai.push(giua(m("_".repeat(10), false, false), 6.0, 0.6, 13.0));
    let mut so = chu::o(tb, "so")?;
    if !so.contains('/') {
        so = format!("{}/{SO_TB}", if so.is_empty() { "      " } else { &so });
    }
    trai.push(giua(m(format!("Số: {so}"), false, false), 0.0, 1.0, 13.0));
    let phai = vec![
        giua(m("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", true, false), 0.0, 1.0, 12.0),
        giua(m("Độc lập - Tự do - Hạnh phúc", true, false), 0.0, 1.0, 13.0),
        giua(m("_".repeat(26), false, false), 6.0, 0.6, 13.0),
        giua(m(dong_ngay(&dia_danh, ngay), false, true), 0.0, 1.0, 13.0),
    ];
    ra.push(Khoi::Bang {
        luoi: false,
        rong: &[70.0, 95.0],
        hang: vec![(None, vec![trai, phai])],
    });
    ra.push(Khoi::Doan(Doan {
        truoc: muc_tb.tren,
        ..giua(m("THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI", true, false), muc_tb.duoi, 1.15, 14.0)
    }));

    let dong = |manh: Vec<Manh>, thut: f64| Doan {
        canh: Some("both"),
        thut,
        sau: cach,
        dong: gian,
        co,
        ..Doan::moi(manh)
    };
    let mut them = |manh: Vec<Manh>| ra.push(Khoi::Doan(dong(manh, 10.0)));
    let n = |s: &str| m(s, false, false);
    let tieu_de = |s: &str| vec![m(s, true, false)];
    let g = |s: String, cho: usize| m(hoac(chu::gon_s(&s), cho), true, false);
    let t = |k: &str| chu::o(d, k);
    them(tieu_de(
        "1. Thông tin người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất (1):",
    ));
    them(vec![n("a) Tên: "), g(ten_in(d)?, CHO_DAI)]);
    let mut giay = t("cccd")?;
    if !giay.is_empty() {
        giay = format!("CCCD {giay}");
    }
    them(vec![n("b) Giấy tờ nhân thân/pháp nhân: "), g(giay, CHO_CCCD)]);
    them(vec![n("c) Địa chỉ: "), g(t("dia_chi")?, CHO_DAI)]);
    them(tieu_de("2. Thông tin về thửa đất đăng ký (2):"));
    if mau == "nnN" {
        let ds = cac_thua(d)?;
        let so_thua = if ds.is_empty() { String::new() } else { ds.len().to_string() };
        them(vec![
            n("Tổng số thửa đất: "),
            g(so_thua, CHO_NGAN),
            n("; thông tin từng thửa như sau:"),
        ]);
        ra.push(bang_thua(mau, &ds, muc_tb.co_bang)?);
        ra.push(Khoi::Doan(Doan::moi(vec![])));
    } else {
        let (chung, rieng) = chung_rieng(d.lay("dien_tich"), d.lay("dt_chung"))?;
        them(vec![
            n("a) Thửa đất số: "),
            g(t("thua")?, CHO_NGAN),
            n("; b) Tờ bản đồ số: "),
            g(t("to")?, CHO_NGAN),
        ]);
        them(vec![n("c) Địa chỉ: "), g(t("dia_chi_thua")?, CHO_DAI)]);
        them(vec![
            n("d) Diện tích: "),
            g(dien_tich(d.lay("dien_tich"))?, CHO_HEP),
            n(" m²: sử dụng chung: "),
            g(chung, CHO_HEP),
            n(" m²; sử dụng riêng: "),
            g(rieng, CHO_HEP),
            n(" m²"),
        ]);
        ra.push(Khoi::Doan(dong(
            vec![n("Diện tích quản lý: "), m(cham(CHO_HEP), true, false), n(" m²")],
            14.0,
        )));
        let mut them = |manh: Vec<Manh>| ra.push(Khoi::Doan(dong(manh, 10.0)));
        them(vec![
            n("đ) Đang sử dụng/quản lý vào mục đích: "),
            g(muc_dich(mau, d.lay("loai_dat"))?, CHO_HEP),
            n(", từ thời điểm: "),
            g(thoi_diem(d.lay("thoi_diem"))?, CHO_HEP),
        ]);
        them(vec![
            n("e) Thời hạn đề nghị được sử dụng đất (3): "),
            g(thoi_han(d.lay("thoi_han"))?, CHO_NGAN),
        ]);
        them(vec![n("g) Nguồn gốc sử dụng đất (4): "), g(t("nguon_goc")?, CHO_DAI)]);
    }
    let mut them = |manh: Vec<Manh>| ra.push(Khoi::Doan(dong(manh, 10.0)));
    them(tieu_de(
        "3. Giấy tờ người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất đã nộp (5):",
    ));
    let gt = giay_to_da_nop(d)?;
    if gt.is_empty() {
        them(vec![n(&dong_cham())]);
    }
    for x in gt {
        // "- " + dòng chấm: bản Python coi dòng chấm là ô trống
        them(vec![n(&if x == dong_cham() { x } else { format!("- {x}") })]);
    }
    them(tieu_de("4. Nội dung xác nhận của Ủy ban nhân dân cấp xã (6):"));
    let mut ngay_dk = chu::o(tb, "ngay_dk")?;
    if ngay_dk.is_empty() {
        ngay_dk = chu::ngay_chu(ngay)?;
    }
    let mut xn = gon_dong(tb.lay("xac_nhan"))?;
    if xn.is_empty() {
        // như str.split('\n') trên nội dung mặc định
        xn = chu::xac_nhan_mac_dinh(d, &ngay_dk)?;
    }
    for x in xn {
        them(vec![n(&x)]);
    }
    ra.push(Khoi::Doan(Doan {
        sau: (cach * 3.0).max(6.0),
        giu: true,
        ..dong(vec![n(CAU_MUC5)], 10.0)
    }));

    // nơi nhận (trái) + cơ quan ký (phải)
    let dong_trai = |manh: Manh, co: f64| Doan {
        sau: 0.0,
        dong: 1.0,
        co,
        ..Doan::moi(vec![manh])
    };
    let mut trai = vec![dong_trai(m("Nơi nhận:", true, true), 12.0)];
    let mut nn = gon_dong(tb.lay("noi_nhan"))?;
    if nn.is_empty() {
        nn = vec!["- Người sử dụng đất;".to_string(), "- Lưu: VT.".to_string()];
    }
    trai.extend(nn.iter().map(|x| dong_trai(n(x), 11.0)));
    let cq: Vec<String> = [cq1, cq2].into_iter().filter(|s| !s.is_empty()).collect();
    let phai = vec![
        giua(m(cq.join(" "), true, false), 0.0, 1.0, 13.0),
        giua(m("(Ký tên, đóng dấu)", false, true), 0.0, 1.0, 13.0),
    ];
    ra.push(Khoi::Bang {
        luoi: false,
        rong: &[75.0, 90.0],
        hang: vec![(Some("w:cantSplit"), vec![trai, phai])],
    });
    Ok(ra)
}

/// `_bang_thua_tb`
fn bang_thua(mau: &str, ds: &[&Tu], co: f64) -> Kq<Khoi> {
    let giua = Some("center");
    let o = |s: String, dam: bool, canh: Option<&'static str>| {
        vec![Doan {
            canh,
            sau: 0.0,
            dong: 1.0,
            co,
            ..Doan::moi(vec![m(s, dam, false)])
        }]
    };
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
    let dau = dau.iter().map(|s| o((*s).to_string(), true, giua)).collect();
    let mut hang: Vec<(_, Vec<OBang>)> = vec![(Some("w:tblHeader"), dau)];
    for (i, th) in ds.iter().enumerate() {
        let cot = [
            (i + 1).to_string(),
            chu::o(th, "thua")?,
            chu::o(th, "to")?,
            chu::o(th, "dia_chi")?,
            dien_tich(th.lay("dien_tich"))?,
            muc_dich(mau, th.lay("loai_dat"))?,
            thoi_han(th.lay("thoi_han"))?,
            chu::o(th, "nguon_goc")?,
        ];
        let mot = |(j, s)| o(s, false, if matches!(j, 3 | 7) { None } else { giua });
        hang.push((None, cot.into_iter().enumerate().map(mot).collect()));
    }
    if ds.is_empty() {
        hang.push((None, (0..8).map(|_| o(String::new(), false, giua)).collect()));
    }
    Ok(Khoi::Bang {
        luoi: true,
        rong: &[9.0, 13.0, 13.0, 27.0, 16.0, 18.0, 20.0, 49.0],
        hang,
    })
}

/// Mức trình bày lớn nhất vừa một trang (không có thì vừa hai trang, không có nữa thì mức nhỏ nhất) → (nội dung, mức).
fn chon(mau: &str, d: &Tu, tb: &Tu, md: &MacDinh) -> Kq<(Vec<Khoi>, usize)> {
    #[allow(clippy::cast_precision_loss)]
    let rong = ((twip(mm(210.0)) - twip(mm(30.0)) - twip(mm(15.0))) * 635) as f64 / EMU_MM;
    let (mut hai, mut cuoi) = (None, None);
    for (i, muc) in MUC.into_iter().enumerate() {
        let k = dung(mau, d, tb, md, muc)?;
        let mut cao = 0.0;
        for x in &k {
            x.cong_cao(&mut cao, rong);
        }
        let trang = cao / CAO_TRANG_MM;
        if trang <= 1.0 {
            return Ok((k, i));
        }
        if hai.is_none() && trang <= 2.0 {
            hai = Some((k, i));
        } else {
            cuoi = Some((k, i));
        }
    }
    hai.or(cuoi).ok_or(Loi::KhongChac("không có mức trình bày"))
}

/// (mẫu trắng, mã kiểu bảng kẻ ô)
type MauTrang = (TaiLieu, Option<String>);

/// Mẫu trắng mặc định của python-docx + khổ A4, lề, kiểu Normal theo cỡ chữ; dựng một lần mỗi mức.
static MAU_TRANG: LazyLock<Vec<Kq<MauTrang>>> = LazyLock::new(|| MUC.iter().map(|m| mau_trang(m.co)).collect());

fn mau_trang(co: f64) -> Kq<MauTrang> {
    let mut tl = TaiLieu::doc(include_bytes!("mac_dinh.docx"))?;
    let hong = Loi::KhongChac("mẫu trắng hỏng");
    let s = tl.than_mut()?.con_dau_mut("w:sectPr").ok_or(hong.clone())?;
    let tw = |x: f64| twip(mm(x)).to_string();
    if let Some(p) = s.con_dau_mut("w:pgSz") {
        p.dat("w:w", &tw(210.0));
        p.dat("w:h", &tw(297.0));
    }
    if let Some(p) = s.con_dau_mut("w:pgMar") {
        for (k, v) in [("w:top", 20.0), ("w:bottom", 20.0), ("w:left", 30.0), ("w:right", 15.0)] {
            p.dat(k, &tw(v));
        }
    }
    let phan = tl.ten_phan_kieu()?;
    let mut st = tl.goi.xml(&phan)?;
    let n = st
        .cac_mut()
        .find(|t| t.ten == "w:style" && t.lay("w:styleId") == Some("Normal"))
        .ok_or(hong)?;
    let phong = "Times New Roman";
    n.them(The::gom(
        "w:rPr",
        vec![
            The::voi("w:rFonts", &[("w:ascii", phong), ("w:hAnsi", phong), ("w:eastAsia", phong)]),
            The::voi("w:sz", &[("w:val", &nua_diem(co))]),
        ],
    ));
    tl.goi.dat_xml(&phan, &st);
    // nén một lần: các thông báo sau chép nguyên phần kiểu chữ
    let tl = TaiLieu::doc(&tl.ghi()?)?;
    let luoi = tl.ma_kieu_bang("Table Grid")?;
    Ok((tl, luoi))
}

/// `tao_thong_bao(mau, d, tb)`
pub fn tao_thong_bao(mau: &str, d: &Tu, tb: &Tu, md: &MacDinh) -> Kq<TaiLieu> {
    let (khoi, muc) = chon(mau, d, tb, md)?;
    let (mut tl, luoi) = MAU_TRANG.get(muc).cloned().unwrap_or(khong_chac("không có mức trình bày"))?;
    for k in &khoi {
        tl.them(k.xml(luoi.as_deref())?)?;
    }
    Ok(tl)
}

/// `gop(docs)`: mỗi thông báo một section bắt đầu ở trang lẻ; kiểu chữ, quan hệ lấy của thông báo đầu.
pub fn gop(ds: &[&TaiLieu]) -> Kq<TaiLieu> {
    let (dau, sau) = ds.split_first().ok_or(Loi::KhongChac("không có thông báo nào"))?;
    let mut tl = (*dau).clone();
    let than = tl.than_mut()?;
    let cho = than.vi_tri("w:sectPr").ok_or(Loi::KhongChac("thiếu sectPr"))?;
    let cuoi = than.con.split_off(cho);
    let mut cuoi = cuoi.into_iter();
    let Some(Nut::The(mut sect)) = cuoi.next() else {
        return khong_chac("thiếu sectPr");
    };
    match sect.con_dau_mut("w:type") {
        Some(t) => t.dat("w:val", "oddPage"),
        None => sect.con.insert(0, Nut::The(The::voi("w:type", &[("w:val", "oddPage")]))),
    }
    for d in sau {
        let mut p = doan(
            &DoanPr {
                truoc: Some(0),
                sau: Some(0),
                dong: Some((twip(pt(1.0)), "exact")),
                giu_voi_sau: Some(false),
                ..DoanPr::default()
            },
            vec![],
        );
        if let Some(pr) = p.con_dau_mut("w:pPr") {
            pr.them(sect.clone());
        }
        than.them(p);
        let con = d.than()?.con.iter();
        than.con
            .extend(con.filter(|n| !matches!(n, Nut::The(t) if t.ten == "w:sectPr")).cloned());
    }
    than.them(sect);
    than.con.extend(cuoi);
    Ok(tl)
}

#[cfg(test)]
mod tests {
    use super::*;
    use loi::ngay::Ngay;

    fn md() -> MacDinh {
        MacDinh {
            kinh_gui: "Ủy ban nhân dân xã Giả".into(),
            dia_danh: "Giả".into(),
            hom_nay: Ngay::moi(2026, 2, 5).unwrap(),
        }
    }

    #[test]
    fn nhieu_thua_thi_co_chu() {
        let don = |n: usize| {
            let t = |i: usize| {
                loi::gia::V::Tu(Tu(vec![
                    ("thua".into(), (i as i64).into()),
                    ("nguon_goc".into(), "Nhận chuyển nhượng".into()),
                ]))
            };
            Tu(vec![("cac_thua".into(), (0..n).map(t).collect::<Vec<_>>().into())])
        };
        let co = |n| chon("nnN", &don(n), &Tu::default(), &md()).unwrap().1;
        assert_eq!(co(0), 0);
        assert!(co(12) > co(2));
    }

    #[test]
    fn tong_co_bu() {
        assert_eq!(tong([0.1; 10].into_iter()), 1.0);
        assert_eq!(tong([1e16, 1.0, -1e16].into_iter()), 1.0);
    }

    #[test]
    fn gop_trang_le() {
        let t = tao_thong_bao("nn1", &Tu::default(), &Tu::default(), &md()).unwrap();
        let g = gop(&[&t, &t, &t]).unwrap();
        let mut le = 0;
        g.goc
            .duyet(&mut |x| le += usize::from(x.ten == "w:type" && x.lay("w:val") == Some("oddPage")));
        assert_eq!(le, 3);
        assert_eq!(g.than().unwrap().cac().last().unwrap().ten, "w:sectPr");
        assert!(TaiLieu::doc(&g.ghi().unwrap()).is_ok());
    }
}
