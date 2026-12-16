//! Lọc văn bản OCR một trang thành các mục chép được vào Excel (ui/core/loc_thong_tin.py).
//!
//! Mẫu chép từ bản Python; `[^\W\d_]` viết là `[\p{L}\p{Nl}\p{No}]`, `\W` viết là `[^\w]` (crate regex tính `\W` khác Python ở dấu rời).

use std::collections::HashSet;

use unicode_normalization::UnicodeNormalization;

use crate::gia::V;
use crate::loi::Kq;
use crate::mau::{Khop, Mau, Van, mau};
use crate::py::{self, cat, cat_chu, dai, gop_trang, la_chu_cai, la_dau_roi};

/// `loc_thong_tin.kd`: bỏ dấu + IN HOA, mỗi ký tự ra đúng một ký tự
pub fn kd(s: &str) -> String {
    s.chars()
        .map(|ch| {
            if ch.is_ascii() {
                return ch.to_ascii_uppercase();
            }
            if ch == 'Đ' || ch == 'đ' {
                return 'D';
            }
            let c = ch.nfd().next().unwrap_or(ch);
            if la_dau_roi(c) {
                return '*';
            }
            let mut hoa = c.to_uppercase();
            match (hoa.next(), hoa.next()) {
                (Some(u), None) => u,
                _ => c,
            }
        })
        .collect()
}

mau!(KDD, r"\[\s*không đọc được\s*\]", "i");
const VIEN: &str = " \t|:;,.-–—…";

fn gon(s: &str) -> Kq<String> {
    let t = gop_trang(&KDD.thay(s, " ")?);
    Ok(cat(cat_chu(&t, VIEN)).to_string())
}

fn co_chu_cai(s: &str) -> bool {
    s.chars().any(la_chu_cai)
}

/// `[^\W\d_]{2}` có trong s
fn co_hai_chu(s: &str) -> bool {
    s.chars().zip(s.chars().skip(1)).any(|(a, b)| la_chu_cai(a) && la_chu_cai(b))
}

fn chi_so(s: &str) -> String {
    s.chars().filter(|&c| py::la_d(c)).collect()
}

mau!(SO, r"\d[\d.,]*");

/// `loc_thong_tin._so`: số diện tích dạng nhập được vào ô; không có số → None
fn so(s: &str) -> Kq<Option<String>> {
    let v = Van::moi(s);
    let Some(m) = SO.tim(&v)? else { return Ok(None) };
    let t: Vec<char> = m.chu(0).trim_end_matches(['.', ',']).chars().collect();
    let dau = |c: &char| *c == '.' || *c == ',';
    let cac: Vec<usize> = t.iter().enumerate().filter(|x| dau(x.1)).map(|x| x.0).collect();
    let bo = |ds: &[char]| ds.iter().filter(|c| !dau(c)).collect::<String>();
    let (Some(&dau_i), Some(&cuoi)) = (cac.first(), cac.last()) else {
        return Ok(Some(t.into_iter().collect()));
    };
    let tach = |i: usize| {
        let (a, b) = (t.get(..i).unwrap_or(&[]), t.get(i + 1..).unwrap_or(&[]));
        (bo(a), b.iter().collect::<String>())
    };
    Ok(Some(if t.contains(&'.') && t.contains(&',') {
        let (a, b) = tach(cuoi);
        format!("{a}.{b}")
    } else if cac.len() == 1 {
        let (a, b) = tach(dau_i);
        if t.len() - dau_i - 1 == 3 && dau_i <= 3 && t.first() != Some(&'0') {
            format!("{a}{b}") // 1.410 = một nghìn bốn trăm mười
        } else {
            format!("{a}.{b}")
        }
    } else {
        bo(&t)
    }))
}

// ---------------------------------------------------------------- câu in sẵn, tiêu đề, chữ ký
mau!(
    BO,
    concat!(
        r"^CONG HOA XA HOI CHU NGHIA|^VIET NAM$|^DOC LAP.{0,4}TU DO.{0,4}HANH PHUC|SOCIALIST REPUBLIC|^INDEPENDENCE|",
        r"^GIAY CHUNG NHAN$|^QUYEN SU DUNG DAT|^QUYEN SO HUU|^CHUNG NHAN$|^HUYEN LUC NAM(\s*-\s*TINH BAC GIANG)?$|^TINH BAC GIANG$|",
        r"NGUOI DUOC CAP GIAY CHUNG NHAN|^SUNG BAT KY NOI DUNG|^HONG GIAY CHUNG NHAN|KHAI BAO NGAY VOI CO QUAN CAP|",
        r"^GIAY CHUNG NHAN; KHI BI MAT|SCANNED WITH|CAMSCANNER|DUOC QUET BANG|",
        r"XAC NHAN CUA CO QUAN|^CO THAM QUYEN$|^NOI DUNG THAY DOI VA CO SO PHAP LY|^NGAY,? ?THANG,? ?NAM \||",
        r"^BANG LIET KE TOA DO|^TOA DO DINH THUA|^DINH \| X \| Y|^\d+ \| \d{6,}[.,]\d+ \| \d{5,}[.,]\d+|",
        r"THONG TIN CHI TIET DUOC THE HIEN|^CAN CUOC( CONG DAN)?$|IDENTITY CARD|^CUC TRUONG|^QUAN LY HANH CHINH|",
        r"DIRECTOR GENERAL|FOR ADMINISTRATIVE|NGON TRO|INDEX FINGER|^DATE OF EXPIRY|^BO CONG AN|<<|",
        r"^GIAY CHUNG MINH NHAN DAN|^KHONG THOI HAN$|^VAO SO CAP GIAY CHUNG NHAN$|^\(?KY,? ?(GHI RO HO TEN|DONG DAU)|",
        r"^MA VACH|^\(?BANG CHU\b|^[A-Z ]{0,45}MET VUONG\)?[^\w]*$|CHUYEN TIEP TRANG BO SUNG|",
        r"^-?\s*(HLGT|HLAT|HLATGT|HL)\s*:|^SDC\b|THEO THU TU DOC|TRANG TRAI ROI TRANG PHAI|CHUA DUOC DO DAC CHINH XAC|THUOC HANH LANG|",
        r"^[A-Z ]{2,20},\s*NGAY[^\w]*THANG\b|^DUOC QUYEN SU DUNG[^\w]*$|^CHUNG THUC$|^BAN SAO DUNG VOI BAN CHINH|^QUYET DINH SO\b|^QD SO\b|",
        r"^(QUAN )?CO THAM QUYEN$|^XAC NHAN CUA CO$",
    )
);
mau!(
    SO_DO,
    concat!(
        r"^(TIM )?DUONG\b|^MUONG\b|^CHI GIOI\b|^GIAO THONG$|^HANH LANG\b|^NGO\b|^KENH\b|^RANH\b|^AO\b|^BO\b|^SONG\b|^SUOI\b|",
        r"^QL[^\w]|^TL[^\w]|^DT[^\w]|^[A-Z]{3}(\+[A-Z]{3})*$|^[A-Z]{3}(\+[A-Z]{3})*\s+\d",
    )
);
mau!(PHAN_HET, r"CAN CHU Y");
mau!(
    PHAN_BD,
    r"NHUNG THAY DOI SAU KHI CAP|NOI DUNG THAY DOI VA CO SO PHAP LY|^TRANG BO SUNG"
);
mau!(
    PHAN_NGUOI,
    r"NGUOI SU DUNG DAT, CHU SO HUU|TEN NGUOI SU DUNG DAT|^CONG HOA XA HOI|^GIAY CHUNG NHAN$|^CHUNG NHAN$"
);
mau!(
    PHAN_THUA,
    concat!(
        r"THUA DAT, NHA O VA TAI SAN|THONG TIN THUA DAT|THUA DAT DUOC QUYEN SU DUNG|",
        r"^(\d+|[IVX]+)\s*[.-]\s*THUA DAT\s*:?$|^THEO BANG LIET KE",
    )
);
mau!(PHAN_SO_DO, r"SO DO THUA DAT");
mau!(
    TIEU_DE,
    r"^(I|II|III|IV|V|VI|VII)\s*[-.]\s*\S|^\d\s*[.-]\s*(THONG TIN|SO DO|NHUNG THAY DOI|NGUOI SU DUNG)"
);
mau!(
    KY,
    concat!(
        r"^(TM|KT|K/T|K\.T|TUQ|TL)?[.\s]*(UY BAN NHAN DAN|UBND|CHU TICH|PHO CHU TICH|GIAM DOC|PHO GIAM DOC|",
        r"CHI NHANH( VAN PHONG)?|VAN PHONG( DANG KY)?|DANG KY DAT DAI|SO TAI NGUYEN|PHONG TAI NGUYEN)\b",
    )
);
mau!(SERI, r"^(?:SO\s*)?([A-Z]{1,2})\s?(\d{6,8})\s*\.?$");
mau!(NGAY_TD, r"^\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}$");

#[derive(Clone, Copy, PartialEq, Eq)]
enum Phan {
    The,
    Nguoi,
    Thua,
    BienDong,
    SoDo,
    Het,
}

/// Dòng tiêu đề phần → phần đang đọc.
fn doi_phan(k: &str) -> Kq<Option<Phan>> {
    let ds: [(Phan, &Mau); 5] = [
        (Phan::Het, &PHAN_HET),
        (Phan::BienDong, &PHAN_BD),
        (Phan::Nguoi, &PHAN_NGUOI),
        (Phan::Thua, &PHAN_THUA),
        (Phan::SoDo, &PHAN_SO_DO),
    ];
    for (phan, m) in ds {
        if m.co(k)? {
            return Ok(Some(phan));
        }
    }
    Ok(None)
}

// ---------------------------------------------------------------- nhãn (tìm trên chuỗi bỏ dấu IN HOA)
macro_rules! b {
    () => {
        r"(?<![A-Z0-9])"
    };
}
macro_rules! s {
    () => {
        r"\s*[:|]*\s*(?:\|\s*)?"
    };
}
macro_rules! s1 {
    () => {
        r"\s*[:|]+\s*(?:\|\s*)?"
    };
}
mau!(N_TEN, concat!(b!(), r"(?:HO\s+)?(?:ONG|BA)(?:\s*\(\s*BA\s*\))?", s1!()));
mau!(N_TEN2, concat!(b!(), r"(?:HO\s+)?(?:ONG|BA)\s+(?=\S)"));
mau!(
    N_TEN3,
    concat!(
        r"HO,? CHU DEM VA TEN KHAI SINH\s*/\s*FULL NAME\s*:?\s*|HO VA TEN(?:\s*/\s*FULL NAME)?\s*:?\s*|",
        b!(),
        r"HO TEN\s*:\s*"
    )
);
mau!(
    N_SINH,
    concat!(
        b!(),
        r"(?:NGAY, THANG, NAM SINH|NGAY SINH|SINH NGAY|NAM SINH|SINH NAM)(?:\s*/\s*DATE OF BIRTH)?",
        s!()
    )
);
mau!(
    N_ID,
    r"SO DINH DANH CA NHAN\s*/\s*PERSONAL IDENTIFICATION NUMBER\s*:?\s*|SO\s*/\s*NO\b\.?\s*:?\s*"
);
mau!(
    N_ID2,
    concat!(
        b!(),
        r"(?:SO\s+)?(?:CAN CUOC CONG DAN|CAN CUOC|CCCD|CMTND|CMND|CHUNG MINH NHAN DAN)(?:\s+SO)?",
        s!()
    )
);
mau!(N_GIOI, concat!(b!(), r"GIOI TINH(?:\s*/\s*SEX)?\s*:?\s*"));
mau!(
    N_DC_TT,
    concat!(
        b!(),
        r"(?:DIA CHI THUONG TRU|DI CHI THUONG TRU|HO KHAU THUONG TRU|NOI DKHK THUONG TRU|NOI THUONG TRU|NOI CU TRU|",
        r"THUONG TRU TAI|DIA CHI TAI|TRU TAI)(?:\s*/\s*PLACE OF RESIDENCE)?",
        s!()
    )
);
mau!(N_DC_THUA, concat!(b!(), r"DIA CHI THUA DAT", s!()));
mau!(N_DC, concat!(b!(), r"DIA CHI", s1!()));
mau!(N_THUA, concat!(b!(), r"(?:THUA DAT SO|THUA SO|SO THUA)", s!()));
mau!(N_TO, concat!(b!(), r"(?:TO BAN DO SO|SO TO BAN DO)", s!()));
mau!(N_DT_TONG, concat!(b!(), r"TONG DIEN TICH\s*:?\s*"));
mau!(N_DT, concat!(b!(), r"DIEN TICH", s1!()));
mau!(N_QSD, r"DUOC QUYEN SU DUNG[\s.(]*(?=\d)");
mau!(N_MD, concat!(b!(), r"(?:MUC DICH SU DUNG(?: DAT)?|LOAI DAT)", s1!()));
mau!(N_TH, concat!(b!(), r"THOI HAN SU DUNG(?: DAT)?", s1!()));
mau!(N_NG, concat!(b!(), r"NGUON GOC SU DUNG(?: DAT)?", s1!()));
mau!(N_GC, concat!(b!(), r"GHI CHU\s*:?\s*"));
mau!(
    N_VS,
    concat!(
        b!(),
        r"(?:SO VAO SO(?: CAP)?(?: GIAY CHUNG NHAN(?: QUYEN SU DUNG DAT)?| GCN| GIAY)?|",
        r"VAO SO CAP GIAY CHUNG NHAN(?: QUYEN SU DUNG DAT)?\s*\.*\s*SO)\s*[:.]*\s*"
    )
);
mau!(N_PH, concat!(b!(), r"SO PHAT HANH(?: GCN)?\s*:?\s*"));
mau!(
    N_NGAY,
    concat!(
        b!(),
        r"NGAY\s*\.*\s*\d{1,2}\s*\.*\s*THANG\s*\.*\s*\d{1,2}\s*\.*\s*NAM\s*\.*\s*\d{4}"
    )
);
mau!(
    N_BO1,
    concat!(
        r"QUOC TICH(?:\s*/\s*NATIONALITY)?\s*:?\s*|QUE QUAN(?:\s*/\s*PLACE OF ORIGIN)?\s*:?\s*|",
        r"DAC DIEM NHAN DANG(?:\s*/\s*PERSONAL IDENTIFICATION)?\s*:?\s*|NOI DANG KY KHAI SINH(?:\s*/\s*PLACE OF BIRTH)?\s*:?\s*|",
        r"NGAY, THANG, NAM CAP(?:\s*/\s*DATE OF ISSUE)?\s*:?\s*|NGAY, THANG, NAM HET HAN(?:\s*/\s*DATE OF EXPIRY)?\s*:?\s*|",
        r"NGUYEN QUAN\s*:?\s*"
    )
);
mau!(
    N_BO,
    r"^[^\w]*(?:(?:\d+|[A-ZD])\s*[.)])?\s*(?:NHA O|CONG TRINH XAY DUNG KHAC|RUNG SAN XUAT LA RUNG TRONG|CAY LAU NAM)\s*:\s*"
);
mau!(
    N_BO2,
    concat!(
        r"CO GIA TRI DEN\s*:?\s*|NGAY, THANG, NAM\s*/\s*DATE, MONTH, YEAR\s*:?\s*|DAN TOC\s*:\s*|TON GIAO\s*:\s*|",
        b!(),
        r"CAP NGAY",
        s!(),
        "|",
        b!(),
        r"TAI\s*[:|]\s*(?:\|\s*)?|BANG CHU\s*:\s*|QUYET DINH SO\s*:?\s*|",
        b!(),
        r"QD SO\s*:?\s*|HINH THUC SU DUNG",
        s!(),
        r"|(?:^|[+\-–])\s*SU DUNG (?:RIENG|CHUNG)\s*:\s*|TONG SO THUA\s*:?\s*|",
        r"DIEN TICH XAY DUNG\s*:?\s*|DIEN TICH SAN\s*:?\s*|DIEN TICH CO RUNG\s*:?\s*|KET CAU(?: CHU YEU)?\s*:\s*|",
        r"CAP \(\s*HANG\s*\)\s*:?\s*|CAP CONG TRINH\s*:?\s*|HINH THUC SO HUU\s*:?\s*|SO TANG\s*:\s*|NAM HOAN THANH XAY DUNG\s*:?\s*|THOI HAN SO HUU\s*:?\s*|",
        r"TEN CONG TRINH\s*:?\s*|HANG MUC CONG TRINH\s*:?\s*|NGUON GOC TAO LAP\s*:?\s*|",
        r"THONG TIN TAI SAN GAN LIEN VOI DAT\s*:?\s*|TAI SAN GAN LIEN VOI DAT\s*:?\s*"
    )
);

/// Các nhãn theo thứ tự của bản Python.
fn cac_nhan() -> [(&'static str, &'static Mau); 25] {
    [
        ("ten", &N_TEN),
        ("ten2", &N_TEN2),
        ("ten", &N_TEN3),
        ("sinh", &N_SINH),
        ("id", &N_ID),
        ("id", &N_ID2),
        ("gioi", &N_GIOI),
        ("dc_tt", &N_DC_TT),
        ("dc_thua", &N_DC_THUA),
        ("dc", &N_DC),
        ("thua", &N_THUA),
        ("to", &N_TO),
        ("dt_tong", &N_DT_TONG),
        ("dt", &N_DT),
        ("qsd", &N_QSD),
        ("md", &N_MD),
        ("th", &N_TH),
        ("ng", &N_NG),
        ("gc", &N_GC),
        ("vs", &N_VS),
        ("ph", &N_PH),
        ("ngay", &N_NGAY),
        ("bo1", &N_BO1),
        ("bo", &N_BO),
        ("bo", &N_BO2),
    ]
}

fn nhieu_dong(ma: &str) -> Option<i64> {
    Some(match ma {
        "dc_tt" | "dc_thua" | "dc" | "tai" | "md" | "th" => 2,
        "ng" | "gc" => 3,
        _ => return None,
    })
}

fn la_dia_chi(ma: &str) -> bool {
    matches!(ma, "dc_tt" | "dc" | "dc_thua" | "tai")
}

mau!(DON_VI, r"^(HUYEN|TINH|THANH PHO|THI XA|THI TRAN|XA|PHUONG)\b");
mau!(DAU_DC, r"^(THON|XOM|XA|KHU|TO|BAN|LANG|PHO|AP|DOI|SO NHA|THI TRAN|PHUONG)\b");
/// So chữ có dấu, viết thường.
const KHONG_TEN: [&str; 6] = ["cccd", "cmnd", "cmtnd", "số", "địa", "căn"];
const CAP_SINH: [(&str, &str); 4] = [("sinh", "năm"), ("sinh", "ngày"), ("năm", "sinh"), ("ngày", "sinh")];
mau!(CB_TO, r"TO BAN DO|SO TO");
mau!(CB_THUA, r"THUA");
mau!(CB_DT, r"DIEN TICH");
mau!(CB_HT, r"HINH THUC");
mau!(CB_MD, r"MUC DICH|LOAI DAT");
mau!(CB_TH, r"THOI HAN");
mau!(CB_NG, r"NGUON GOC");
mau!(CB_GT, r"GHI THEM|GHI CHU");

type CotBang = (&'static str, &'static str);

fn cot_bang(c: &str) -> Kq<CotBang> {
    let ds: [(CotBang, &Mau); 8] = [
        (("T", "Tờ"), &CB_TO),
        (("U", "Thửa"), &CB_THUA),
        (("AA", "Diện tích"), &CB_DT),
        (("", "Hình thức"), &CB_HT),
        (("Z", "Loại đất"), &CB_MD),
        (("", "Thời hạn"), &CB_TH),
        (("AB", "Nguồn gốc"), &CB_NG),
        (("", "Ghi thêm"), &CB_GT),
    ];
    for (cot, m) in ds {
        if m.co(c)? {
            return Ok(cot);
        }
    }
    Ok(("", ""))
}

mau!(
    BD_DAU,
    concat!(
        r"^[\s.\-]*(THE CHAP|XOA|GIAI CHAP|DANG KY|XAC NHAN|CHUYEN|TANG CHO|(DE )?THUA KE|NHAN |NOI DUNG|DINH CHINH|",
        r"NGUOI SU DUNG DAT|CHU SU DUNG|THAY DOI|CAP DOI|TACH|HOP THUA|THU HOI|GIA HAN|DA |DOI TEN|GOP VON)"
    )
);
mau!(
    BD_NGAY,
    r"^(?:[A-Z .]{2,20},\s*)?NGAY\s*\.*\s*(\d{1,2})\s*\.*\s*THANG\s*\.*\s*(\d{1,2})\s*\.*\s*NAM\s*\.*\s*(\d{4})[^\w]*$"
);
const BD_THE_CHAP: [&str; 3] = ["THE CHAP", "GIAI CHAP", "BAO LANH"];
const BD_CHUYEN_QUYEN: [&str; 7] = [
    "CHUYEN NHUONG",
    "TANG CHO",
    "THUA KE",
    "CHUYEN QUYEN",
    "DINH CHINH",
    "DOI TEN",
    "THAY DOI",
];
const CHUYEN: [&str; 4] = ["CHUYEN NHUONG", "TANG CHO", "THUA KE", "CHUYEN QUYEN"];
const LY_DO: [(&str, &str); 3] = [("CHUYEN NHUONG", "Chuyển nhượng"), ("TANG CHO", "Tặng cho"), ("THUA KE", "Thừa kế")];

fn nhan_cot(cot: &str) -> &'static str {
    match cot {
        "H" => "Họ tên",
        "O" => "Người SD mới",
        "J" => "Năm sinh",
        "I" => "CCCD",
        "AZ" => "CMND",
        "P" => "CCCD người mới",
        "K" => "Giới tính",
        "L" => "Thường trú",
        "Q" => "Địa chỉ người mới",
        "X" => "Địa chỉ thửa",
        "U" => "Thửa",
        "T" => "Tờ",
        "AA" => "Diện tích",
        "C" => "Số phát hành",
        "D" => "Ngày cấp",
        "E" => "Số vào sổ",
        "Z" => "Loại đất",
        "AB" => "Nguồn gốc",
        "R" => "Lý do",
        _ => "",
    }
}

/// Một mục của bảng Văn bản.
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub enum Muc {
    /// cột Excel (hoặc trống), nhãn, giá trị, sao
    O(&'static str, String, String, i64),
    /// dòng bảng: (nhãn ô, giá trị)
    Bang(Vec<(String, String)>),
    /// câu không nhận ra nhãn
    Cau(&'static str, String),
}

impl Muc {
    pub fn v(&self) -> V {
        let chu = |s: &str| V::from(s);
        V::Ds(match self {
            Muc::O(cot, nhan, gt, sao) => vec![chu("o"), chu(cot), chu(nhan), chu(gt), V::So(*sao)],
            Muc::Bang(ds) => {
                let o = ds.iter().map(|(a, b)| V::Ds(vec![chu(a), chu(b)])).collect();
                vec![chu("b"), V::Ds(o)]
            }
            Muc::Cau(nhan, gt) => vec![chu("k"), chu(nhan), chu(gt)],
        })
    }
}

/// Nhãn trên dòng: [đầu, hết) theo ký tự và mã nhãn.
type Nhan = (usize, usize, &'static str);

/// `loc_thong_tin._tim_nhan`
fn tim_nhan(k: &Van) -> Kq<Vec<Nhan>> {
    let mut ds = Vec::new();
    for (ma, m) in cac_nhan() {
        for x in m.moi_cho(k)? {
            let (a, b) = (x.dau(0), x.het(0));
            if b > a {
                ds.push((a, std::cmp::Reverse(b - a), b, ma));
            }
        }
    }
    ds.sort_unstable();
    let (mut ra, mut het) = (Vec::new(), 0);
    for (a, _, b, ma) in ds {
        if a >= het {
            ra.push((a, b, ma));
            het = b;
        }
    }
    Ok(ra)
}

fn la_ong_ba(w: &str) -> bool {
    matches!(w.to_lowercase().as_str(), "ông" | "bà")
}

/// `_ten2_ok`
fn ten2_ok(s: &Van, a: usize, b: usize) -> bool {
    py::cac_tu(s.cat(a, b)).last().is_some_and(la_ong_ba) && s.cat(b, b + 1).chars().next().is_some_and(char::is_uppercase)
}

mau!(SINH_KEP, r"(?:NAM|NGAY)\s+SINH\s+(?:NAM|NGAY)\b\s*:?\s*");
mau!(BO_CAP_TAI, r"\s*(CAP NGAY|TAI)\b");

/// `_nhan_dong`: nhãn trên một dòng, đã bỏ các chỗ khớp nhầm
fn nhan_dong(s: &Van, k: &Van) -> Kq<Vec<Nhan>> {
    let (mut ra, mut co_id) = (Vec::new(), false);
    for (mut a, mut b, ma) in tim_nhan(k)? {
        if ma == "ten2" && !ten2_ok(s, a, b) {
            continue;
        }
        if ma == "sinh" {
            // "… Văn Năm sinh năm 1960": chữ "Năm" đầu là tên, nhãn là "sinh năm"
            let con = Van::moi(k.tu(a));
            if let Some(m) = SINH_KEP.dau_tu(&con, 0)? {
                b = a + m.het(0);
                a += con.vi_tri("SINH", 0).unwrap_or(0);
            }
        }
        if ma == "bo" {
            let doan = Van::moi(k.cat(a, b));
            let tai_dau = a == 0 && cat_trai(doan.str()).starts_with("TAI");
            if BO_CAP_TAI.dau_tu(&doan, 0)?.is_some() && !(co_id || tai_dau) {
                continue;
            }
        }
        co_id = co_id || ma == "id";
        ra.push((a, b, ma));
        if ma == "gc" {
            break;
        }
    }
    Ok(ra)
}

/// `s.lstrip()`
fn cat_trai(s: &str) -> &str {
    s.trim_start_matches(py::la_trang)
}

/// `_ten_tu`: họ tên ở đầu s (2–6 chữ viết hoa liền nhau) hoặc ''
fn ten_tu(s: &str) -> String {
    let t = s.trim_start_matches(|c| py::la_trang(c) || c == ':' || c == '|');
    let mut t = t;
    for dau in ["ông", "bà", "Ông", "Bà", "ÔNG", "BÀ"] {
        if let Some(sau) = t.strip_prefix(dau) {
            let con = cat_trai(sau);
            if con.len() < sau.len() {
                t = con;
            }
            break;
        }
    }
    // các cụm `(\s*)(chữ cái+)`: (liền cụm trước, chữ)
    let mut tu: Vec<(bool, &str)> = Vec::new();
    let mut con = t;
    let mut lien = true;
    while !con.is_empty() {
        let sau = cat_trai(con);
        let het = sau.find(|c| !la_chu_cai(c)).unwrap_or(sau.len());
        let (w, tiep) = sau.split_at(het);
        if w.is_empty() {
            lien = false;
            let bo = sau.chars().next().map_or(0, char::len_utf8);
            con = sau.get(bo..).unwrap_or("");
            continue;
        }
        tu.push((lien, w));
        lien = true;
        con = tiep;
    }
    let sau_i = |i: usize| tu.get(i).filter(|x| x.0).map_or(String::new(), |x| x.1.to_lowercase());
    let mut ra: Vec<&str> = Vec::new();
    for (i, (lien, w)) in tu.iter().enumerate() {
        let thuong = w.to_lowercase();
        if !lien || !w.starts_with(char::is_uppercase) || KHONG_TEN.contains(&thuong.as_str()) {
            break;
        }
        let sau = sau_i(i + 1);
        let sau2 = sau_i(i + 2);
        let nam_ngay = |x: &str| x == "năm" || x == "ngày";
        if CAP_SINH.contains(&(thuong.as_str(), sau.as_str())) && !(nam_ngay(&thuong) && nam_ngay(&sau2)) {
            break; // "… Bảng Sinh năm: 1963": tên dừng trước chữ "Sinh"
        }
        ra.push(w);
        if ra.len() == 6 {
            break;
        }
    }
    if ra.len() >= 2 { ra.join(" ") } else { String::new() }
}

/// `_la_ten`: dòng chỉ gồm 2–5 chữ viết hoa đầu
fn la_ten(v: &str) -> bool {
    let tu: Vec<&str> = v.split(' ').collect();
    (2..=5).contains(&tu.len()) && tu.iter().all(|w| w.starts_with(char::is_uppercase) && w.chars().all(la_chu_cai))
}

mau!(NGAY_DU, r"(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})");
mau!(NAM_TRON, r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)");

/// `'%02d/%02d/%s'` của ba nhóm số
fn ngay_thang(d: &str, m: &str, y: &str) -> String {
    let so = |s: &str| py::so_nguyen(s).unwrap_or(0);
    format!("{:02}/{:02}/{y}", so(d), so(m))
}

/// `_ngay_tu`
fn ngay_tu(s: &str) -> Kq<String> {
    let v = Van::moi(s);
    if let Some(m) = NGAY_DU.tim(&v)? {
        return Ok(ngay_thang(m.chu(1), m.chu(2), m.chu(3)));
    }
    Ok(NAM_TRON.tim(&v)?.map_or(String::new(), |m| m.chu(1).to_string()))
}

mau!(
    HET_DIA_CHI,
    r"\s*(?:theo (?:mã )?hồ sơ|theo mã|theo hợp đồng|theo HĐ|theo quyết định|theo văn bản|do sáp nhập|[;|])",
    "i"
);

/// `_dia_chi`
fn dia_chi(s: &str, bd: bool) -> Kq<String> {
    let s = KDD.thay(s, " ")?;
    if !bd {
        return gon(&s);
    }
    let v = Van::moi(s.as_str());
    let het = HET_DIA_CHI.tim(&v)?.map_or(v.dai(), |m| m.dau(0));
    gon(v.cat(0, het))
}

mau!(TACH_DAT, r"[;|]|,\s*-\s+|\s+-\s+(?=[ĐD])|(?<=\S)\s+(?=Đất\s)");
mau!(DT_M2, r"(\d[\d.,]*\d|\d)\s*m\s*[2²]?(?![\p{L}\p{Nl}\p{No}])", "i");
mau!(DT_CUOI, r"[:\s](\d[\d.,]*)\s*$");

/// `_doan_dat` → [(tên loại đất, diện tích hoặc '')]
fn doan_dat(s: &str) -> Kq<Vec<(String, String)>> {
    let mut ra = Vec::new();
    let t = KDD.thay(s, " ")?;
    let v = Van::moi(t.as_str());
    let mut doan = Vec::new();
    let mut tu = 0;
    for m in TACH_DAT.moi_cho(&v)? {
        doan.push(v.cat(tu, m.dau(0)));
        tu = m.het(0);
    }
    doan.push(v.tu(tu));
    for d in doan {
        let d = Van::moi(d);
        let mut cuoi = 0;
        for m in DT_M2.moi_cho(&d)? {
            let ten = gon(d.cat(cuoi, m.dau(0)))?;
            cuoi = m.het(0);
            if co_chu_cai(&ten) {
                ra.push((ten, so(m.chu(1))?.unwrap_or_default()));
            }
        }
        let ten = gon(d.tu(cuoi))?;
        if co_hai_chu(&ten) {
            let v = Van::moi(ten.as_str());
            ra.push(match DT_CUOI.tim(&v)? {
                Some(m) => (gon(v.cat(0, m.dau(0)))?, so(m.chu(1))?.unwrap_or_default()),
                None => (ten.clone(), String::new()),
            });
        }
    }
    Ok(ra)
}

mau!(MA_NGOAC, r#"["“(]\s*([A-Z]{3})\s*["”)]"#);
mau!(BO_MA_NGOAC, r#"\s*["“(]\s*[A-Z]{3}\s*["”)]"#);
mau!(BO_DT_CUOI, r"\s*\d[\d.,]*\s*m\s*[2²]?\s*[.,]?\s*$", "i");

/// `_phat`: giá trị thô sau nhãn → các mục
fn phat(ma: &str, s: &str, phan: Phan) -> Kq<Vec<Muc>> {
    let bd = phan == Phan::BienDong;
    let mut ra = Vec::new();
    match ma {
        _ if la_dia_chi(ma) => {
            let v = dia_chi(s, bd)?;
            if dai(&v) < 3 || !co_hai_chu(&v) {
                return Ok(ra);
            }
            let cot = match ma {
                "dc_tt" if bd => "Q",
                "dc_tt" => "L",
                "dc" if bd => "Q",
                "dc" if matches!(phan, Phan::Nguoi | Phan::The) => "L",
                _ => "X",
            };
            ra.push(Muc::O(cot, nhan_cot(cot).to_string(), v, 0));
        }
        "md" => {
            let (mut n_dt, mut n_ld) = (0, 0);
            for (ten, dt) in doan_dat(s)? {
                if !dt.is_empty() {
                    let nhan = BO_MA_NGOAC.thay(&ten, "")?;
                    let nhan = cat_chu(&nhan, " :");
                    let nhan = if nhan.is_empty() { "Diện tích" } else { nhan };
                    let cot = ["AA", "AF", "AK"].get(n_dt).copied().unwrap_or("");
                    ra.push(Muc::O(cot, nhan.to_string(), dt, 0));
                    n_dt += 1;
                } else if dai(&ten) >= 2 {
                    let v = Van::moi(ten.as_str());
                    let gt = MA_NGOAC.tim(&v)?.map_or(ten.clone(), |m| m.chu(1).to_string());
                    let cot = ["Z", "AE", "AJ"].get(n_ld).copied().unwrap_or("");
                    ra.push(Muc::O(cot, "Loại đất".to_string(), gt, 0));
                    n_ld += 1;
                }
            }
        }
        "ng" => {
            for d in KDD.thay(s, " ")?.split(';') {
                let d = gon(&BO_DT_CUOI.thay(&gon(d)?, "")?)?;
                if dai(&d) >= 6
                    && let Some(cot) = ["AB", "AG", "AL"].get(ra.len())
                {
                    ra.push(Muc::O(cot, "Nguồn gốc".to_string(), d, 0));
                }
            }
        }
        "th" => {
            let v = gon(s)?;
            if dai(&v) >= 3 {
                ra.push(Muc::O("", "Thời hạn".to_string(), v, 0));
            }
        }
        "gc" => {
            let v = gon(s)?;
            if dai(&v) >= 6 && !matches!(kd(&v).as_str(), "KHONG" | "KHONG CO") {
                ra.push(Muc::O("", "Ghi chú".to_string(), v, 0));
            }
        }
        _ => {}
    }
    Ok(ra)
}

// ---------------------------------------------------------------- đọc trang
mau!(SO_ID, r"\d(?:[ .]?\d){8,11}");
mau!(BD_DIA_CHI, concat!(b!(), r"DIA CHI\s+(?=\S)"));
mau!(GIOI, r"(?<![A-Z])(NAM|NU)(?![A-Z])");
mau!(SO_TO_THUA, r"[\s.:|]*(\d{1,5})(?![\d.,]*\d\s*m)");
mau!(BANG_CHU, r"\(\s*bằng chữ", "i");
mau!(DAU_SO, r"[\s.:|(]*\d");
mau!(VAO_SO, r"[\s.:]*([A-Z]{1,3})?[\s.]*(\d{3,6})(?!\d)");
mau!(VAO_SO2, r"(?<!\d)(\d{4,6})(?!\d)");
mau!(PHAT_HANH, r"[\s.:]*([A-Z]{1,2})\s?(\d{6,8})");
mau!(CHO_VAO_SO, r"^VAO SO CAP GIAY CHUNG NHAN\D*$");
mau!(CHAM_GIUA, r"(?<=\d)\.(?=\d)");
mau!(SO_VAO_SO, r"^SO[^\w]*(\d{3,6})(?!\d)");
mau!(TIEU_DE_BANG, r"TO BAN DO|SO TO|THUA|DIEN TICH|MUC DICH|THOI HAN");
mau!(SO_THE, r"^SO\s*:?\s*\d{9,12}\b");
mau!(DAU_MUC, r"^\(?[a-zđ\d]{1,2}[).]\s");
mau!(HET_TINH, r"TINH [A-Z]+ [A-Z]+[^\w]*$|THANH PHO [A-Z]+ [A-Z]+[^\w]*$");
mau!(BON_SO, r"\d{4}");
mau!(BA_SO, r"\d{3}");
mau!(HAI_CUM, r"[\p{L}\p{Nl}\p{No}]{2,}\s+[\p{L}\p{Nl}\p{No}]{2,}");
mau!(CAC_SO, r"\d+");
mau!(DAU_DIA_CHI, r"^[^\w]*(?:[A-ZD]\s*[).]|\d+\s*[.)]|[-+])\s*$");

/// `re.match(m, s)` với chuỗi đã có Van.
fn khop_dau<'v>(m: &Mau, v: &'v Van<'v>) -> Kq<Option<Khop<'v>>> {
    m.dau_tu(v, 0)
}

/// Số giấy tờ trong đoạn (bỏ dấu cách, dấu chấm).
fn so_id(s: &str) -> Kq<String> {
    let v = Van::moi(s);
    Ok(SO_ID.tim(&v)?.map_or(String::new(), |m| chi_so(m.chu(0))))
}

/// Mục nhiều dòng đang mở.
struct Mo {
    ma: &'static str,
    parts: Vec<String>,
    at: usize,
    n: usize,
    con: i64,
}

struct Doc {
    gcn: bool,
    kq: Vec<Muc>,
    phan: Phan,
    mo: Option<Mo>,
    /// số lần `mo` được đặt mới
    lan_mo: usize,
    bd: Option<Vec<String>>,
}

fn o_muc(cot: &'static str, gt: String, sao: i64) -> Muc {
    Muc::O(cot, nhan_cot(cot).to_string(), gt, sao)
}

impl Doc {
    fn mo_moi(&mut self, mo: Option<Mo>) {
        self.mo = mo;
        self.lan_mo += 1;
    }

    fn them(&mut self, cot: &'static str, nhan: Option<&str>, gt: String) {
        if !gt.is_empty() {
            let nhan = nhan.unwrap_or(nhan_cot(cot)).to_string();
            self.kq.push(Muc::O(cot, nhan, gt, 0));
        }
    }

    /// Đóng mục biến động đang gom.
    fn xong_bd(&mut self) -> Kq<()> {
        let Some(parts) = self.bd.take().filter(|p| !p.is_empty()) else {
            return Ok(());
        };
        let v = gon(&parts.join(" "))?;
        let k = kd(&v);
        let co = |ds: &[&str]| ds.iter().any(|x| k.contains(x));
        if dai(&v) < 12 || (co(&BD_THE_CHAP) && !co(&BD_CHUYEN_QUYEN)) {
            return Ok(()); // thế chấp / xóa thế chấp: Excel không có cột
        }
        let chuyen = co(&CHUYEN);
        let ly_do = LY_DO.iter().find(|x| k.contains(x.0));
        let (vv, kv) = (Van::moi(v.as_str()), Van::moi(k.as_str()));
        self.kq.push(Muc::Cau("Biến động", v.clone()));
        if let Some((_, l)) = ly_do {
            self.kq.push(o_muc("R", (*l).to_string(), 2));
        }
        let mut ds = nhan_dong(&vv, &kv)?;
        for m in BD_DIA_CHI.moi_cho(&kv)? {
            if !ds.iter().any(|&(a, b, _)| a <= m.dau(0) && m.dau(0) < b) {
                ds.push((m.dau(0), m.het(0), "dc"));
            }
        }
        ds.sort_unstable();
        for (i, &(_, b, ma)) in ds.iter().enumerate() {
            let c = ds.get(i + 1).map_or(vv.dai(), |x| x.0);
            let doan = if c > b { vv.cat(b, c) } else { "" };
            match ma {
                "ten" | "ten2" => {
                    let t = ten_tu(doan);
                    if !t.is_empty() {
                        self.kq.push(o_muc(if chuyen { "O" } else { "H" }, t, 2));
                    }
                }
                "id" => {
                    let g = so_id(doan)?;
                    if !g.is_empty() {
                        let cot = match (chuyen, dai(&g)) {
                            (true, _) => "P",
                            (false, 12) => "I",
                            _ => "AZ",
                        };
                        self.kq.push(o_muc(cot, g, 2));
                    }
                }
                "sinh" => {
                    let g = ngay_tu(doan)?;
                    if !g.is_empty() {
                        self.kq.push(Muc::O("", "Năm sinh".to_string(), g, 2));
                    }
                }
                "dc_tt" | "dc" => {
                    let g = dia_chi(doan, true)?;
                    if dai(&g) >= 6 {
                        self.kq.push(o_muc(if chuyen { "Q" } else { "L" }, g, 2));
                    }
                }
                _ => {}
            }
        }
        Ok(())
    }

    /// Một nhãn và phần chữ sau nó → nhãn còn chờ giá trị ở dòng sau?
    fn mot_nhan(&mut self, ma: &'static str, raw: &str, k_raw: &str) -> Kq<bool> {
        let bd = self.phan == Phan::BienDong;
        let (r, k) = (Van::moi(raw), Van::moi(k_raw));
        match ma {
            "ten" | "ten2" => {
                let t = ten_tu(raw);
                let cho = t.is_empty() && ma == "ten" && gon(raw)?.is_empty();
                self.them(if bd { "O" } else { "H" }, None, t);
                return Ok(cho);
            }
            "sinh" => {
                let v = ngay_tu(raw)?;
                let cho = v.is_empty() && !raw.chars().any(py::la_d);
                let nhan = if v.contains('/') { "Ngày sinh" } else { "Năm sinh" };
                self.them(if bd { "" } else { "J" }, Some(nhan), v);
                return Ok(cho);
            }
            "id" => {
                let v = so_id(raw)?;
                let cho = v.is_empty() && gon(raw)?.is_empty();
                let cot = if bd {
                    "P"
                } else if !self.gcn || dai(&v) == 12 {
                    "I"
                } else {
                    "AZ"
                };
                self.them(cot, None, v);
                return Ok(cho);
            }
            "gioi" => {
                let Some(m) = GIOI.tim(&k)? else { return Ok(true) };
                self.them("K", None, if m.chu(1) == "NAM" { "Nam" } else { "Nữ" }.to_string());
            }
            "thua" | "to" => {
                if let Some(m) = khop_dau(&SO_TO_THUA, &r)? {
                    self.them(if ma == "thua" { "U" } else { "T" }, None, m.chu(1).to_string());
                }
            }
            "dt" | "dt_tong" | "qsd" => {
                let het = BANG_CHU.tim(&r)?.map_or(r.dai(), |m| m.dau(0));
                if let Some(v) = so(r.cat(0, het.min(40)))?
                    && khop_dau(&DAU_SO, &r)?.is_some()
                {
                    let nhan = if ma == "dt_tong" {
                        "Tổng diện tích"
                    } else {
                        "Diện tích thửa"
                    };
                    self.them("", Some(nhan), v);
                }
            }
            "vs" => {
                let t = kd(&KDD.thay(raw, " ")?);
                let t = Van::moi(t);
                let v = match khop_dau(&VAO_SO, &t)? {
                    Some(m) if m.khoang(1).is_some() => Some(format!("{} {}", m.chu(1), m.chu(2))),
                    Some(m) => Some(m.chu(2).to_string()),
                    None => VAO_SO2.tim(&t)?.map(|m| m.chu(1).to_string()),
                };
                self.them("E", None, v.unwrap_or_default());
            }
            "ph" => {
                if let Some(m) = khop_dau(&PHAT_HANH, &k)? {
                    self.them("C", None, format!("{} {}", m.chu(1), m.chu(2)));
                }
            }
            "bo" => {}
            "bo1" => return Ok(gon(raw)?.is_empty()),
            _ => {
                let Some(con) = nhieu_dong(ma) else { return Ok(false) };
                let ds = phat(ma, raw, self.phan)?;
                let mo = Mo {
                    ma,
                    parts: vec![raw.to_string()],
                    at: self.kq.len(),
                    n: ds.len(),
                    con: if self.gcn { con } else { 1 },
                };
                self.mo_moi(Some(mo));
                self.kq.extend(ds);
                return Ok(matches!(ma, "dc_tt" | "dc" | "dc_thua" | "gc") && gon(raw)?.is_empty());
            }
        }
        Ok(false)
    }

    /// Dòng nối tiếp mục nhiều dòng đang mở; false = không nối được.
    fn noi(&mut self, s: &Van, k: &Van) -> Kq<bool> {
        let (gcn, phan) = (self.gcn, self.phan);
        let Some(mo) = &mut self.mo else { return Ok(false) };
        if mo.con <= 0
            || !co_hai_chu(s.str())
            || (s.str().contains('|') && gcn && phan != Phan::BienDong)
            || khop_dau(&DAU_MUC, s)?.is_some()
            || khop_dau(&NGAY_TD, s)?.is_some()
            || (la_dia_chi(mo.ma) && gcn && HET_TINH.co(&kd(&mo.parts.join(" ")))?)
        {
            return Ok(false);
        }
        mo.con -= 1;
        let cuoi = mo.parts.last().map_or("", |p| p.trim_end_matches(py::la_trang));
        let phay =
            !gon(cuoi)?.is_empty() && !cuoi.ends_with([',', '-', '–']) && (!gcn || (la_dia_chi(mo.ma) && khop_dau(&DON_VI, k)?.is_some()));
        mo.parts.push(format!("{}{}", if phay { ", " } else { " " }, s.str()));
        let moi = phat(mo.ma, &mo.parts.concat(), phan)?;
        let (a, b) = (mo.at.min(self.kq.len()), (mo.at + mo.n).min(self.kq.len()));
        mo.n = moi.len();
        self.kq.splice(a..b, moi);
        Ok(true)
    }
}

/// `_doc`
#[allow(clippy::too_many_lines)]
fn doc(text: &str, gcn: bool, chi_nhan_ra: bool) -> Kq<Vec<Muc>> {
    let mut d = Doc {
        gcn,
        kq: Vec::new(),
        phan: if gcn { Phan::Nguoi } else { Phan::The },
        mo: None,
        lan_mo: 0,
        bd: None,
    };
    let mut cho: Vec<&'static str> = Vec::new();
    let (mut sau_ky, mut cho_vs, mut sau_nguoi) = (0, 0, false);
    let mut dau_bang: Option<Vec<CotBang>> = None;
    for dong in text.split('\n') {
        let nfc = py::nfc(dong);
        let s = cat(&nfc);
        if s.is_empty() {
            continue;
        }
        let ks = kd(s);
        let (vs, vk) = (Van::moi(s), Van::moi(ks.as_str()));
        if gcn && let Some(doi) = doi_phan(&ks)? {
            d.xong_bd()?;
            d.phan = doi;
            cho.clear();
            d.mo = None;
            dau_bang = None;
            continue;
        }
        if d.phan == Phan::Het {
            continue;
        }
        if gcn && CHO_VAO_SO.co(&ks)? {
            cho_vs = 3;
            d.mo = None;
            cho.clear();
            continue;
        }
        if cho_vs > 0 {
            cho_vs -= 1;
            let t = Van::moi(CHAM_GIUA.thay(&ks, "")?);
            if let Some(m) = khop_dau(&SO_VAO_SO, &t)? {
                cho_vs = 0;
                d.them("E", None, m.chu(1).to_string());
                continue;
            }
        }
        let dai_k = vk.dai();
        let noi_dc = match &d.mo {
            Some(mo) => la_dia_chi(mo.ma) && mo.con > 0 && khop_dau(&DON_VI, &vk)?.is_some() && dai_k < 40,
            None => false,
        };
        if !noi_dc {
            let so_do = SO_DO.co(&ks)?;
            if BO.co(&ks)? || TIEU_DE.co(&ks)? || (dai_k <= 40 && !ks.contains(':') && so_do) {
                if !so_do {
                    d.xong_bd()?;
                }
                d.mo = None;
                cho.clear();
                continue;
            }
        }
        if KY.co(&ks)? && dai_k < 70 && !BA_SO.co(&ks)? {
            sau_ky = 2;
            d.mo = None;
            cho.clear();
            continue;
        }
        if sau_ky > 0 {
            sau_ky -= 1;
            if la_ten(&gon(s)?) {
                continue; // tên người ký
            }
            sau_ky = 0;
        }
        if gcn && let Some(m) = khop_dau(&SERI, &vk)? {
            d.mo = None;
            cho.clear();
            d.them("C", None, format!("{} {}", m.chu(1), m.chu(2)));
            continue;
        }
        if d.phan == Phan::BienDong && !chi_nhan_ra {
            let cap: Vec<Nhan> = nhan_dong(&vs, &vk)?.into_iter().filter(|x| matches!(x.2, "vs" | "ph")).collect();
            if !cap.is_empty() {
                for (_, b, ma) in cap {
                    d.mot_nhan(ma, vs.tu(b), vk.tu(b))?; // dòng cấp giấy lạc vào phần này
                }
                continue;
            }
            if let Some(m) = khop_dau(&BD_NGAY, &vk)? {
                let g = ngay_thang(m.chu(1), m.chu(2), m.chu(3));
                d.kq.push(Muc::O("", "Ngày".to_string(), g, 0));
                continue;
            }
            let o: Vec<&str> = s.split('|').map(cat).collect();
            let la_ngay = |t: &str| NGAY_TD.co(t);
            let co_ngay = o.len() >= 3 && la_ngay(&gon(o.first().copied().unwrap_or(""))?)?;
            let nd = o.get(usize::from(co_ngay)).copied().unwrap_or("");
            let g = gon(nd)?;
            if g.is_empty() || la_ngay(&g)? {
                continue; // dòng chỉ có ô bên phải (ngày xác nhận, chữ ký)
            }
            if co_ngay || BD_DAU.co(&kd(&g))? {
                d.xong_bd()?;
                d.bd = Some(vec![nd.to_string()]);
            } else if let Some(bd) = &mut d.bd {
                bd.push(nd.to_string());
            } else if dai(&g) >= 25 && py::cac_tu(&g).count() >= 5 {
                d.bd = Some(vec![nd.to_string()]);
            }
            continue;
        }
        if s.contains('|') && gcn && d.phan != Phan::BienDong {
            let ko: Vec<String> = s.split('|').map(kd).collect();
            let mut n = 0;
            for c in &ko {
                n += usize::from(TIEU_DE_BANG.co(c)?);
            }
            if n >= 3 {
                dau_bang = Some(ko.iter().map(|c| cot_bang(c)).collect::<Kq<_>>()?);
                d.phan = Phan::Thua;
                d.mo = None;
                cho.clear();
                continue;
            }
        }
        let mut ds = nhan_dong(&vs, &vk)?;
        if !gcn && ds.is_empty() && SO_THE.co(&ks)? {
            ds = vec![(0, 2, "id")];
        }
        if ds.is_empty() {
            if !cho.is_empty() {
                for ma in std::mem::take(&mut cho) {
                    d.mot_nhan(ma, s, &ks)?; // giá trị của nhãn ở dòng trên
                }
                continue;
            }
            if d.noi(&vs, &vk)? {
                continue;
            }
            let mo_giu = d.mo.take();
            if chi_nhan_ra {
                continue;
            }
            if s.contains('|') && d.phan == Phan::Thua {
                let o: Vec<&str> = s.split('|').map(cat).collect();
                let mut hang = Vec::new();
                for (i, c) in o.iter().enumerate() {
                    let mut c = gon(c)?;
                    if c.is_empty() {
                        continue;
                    }
                    let bang = dau_bang.as_ref().filter(|b| b.len().abs_diff(o.len()) <= 1);
                    let (cot, ten) = bang.and_then(|b| b.get(i)).copied().unwrap_or(("", ""));
                    if cot == "AA" {
                        c = so(&c)?.unwrap_or(c);
                    }
                    let nhan = if cot.is_empty() {
                        ten.to_string()
                    } else {
                        format!("{cot} · {ten}")
                    };
                    hang.push((nhan, c));
                }
                if !hang.is_empty() {
                    d.kq.push(Muc::Bang(hang));
                }
                continue;
            }
            if matches!(d.phan, Phan::SoDo | Phan::The) {
                continue;
            }
            let v = gon(s)?;
            let co_nguoi = std::mem::take(&mut sau_nguoi);
            if co_nguoi
                && d.phan == Phan::Nguoi
                && dai(&v) >= 8
                && (khop_dau(&DAU_DC, &vk)?.is_some() || v.matches(',').count() >= 2)
                && !BON_SO.co(&v)?
            {
                d.them("L", None, v);
                let at = d.kq.len().saturating_sub(1);
                d.mo = Some(Mo {
                    ma: "dc_tt",
                    parts: vec![s.to_string()],
                    at,
                    n: 1,
                    con: 1,
                });
                continue;
            }
            let chi_so_do = |c: char| matches!(c, 'I' | 'l' | '1' | '|' | '.' | ',' | '-') || py::la_trang(c) || py::la_d(c);
            if dai(&v) < 12 || py::cac_tu(&v).count() < 3 || !HAI_CUM.co(&v)? || la_ten(&v) || v.chars().all(chi_so_do) {
                d.mo = mo_giu; // số đo trên sơ đồ, mã lưu trữ, chữ rời, tên người ký
                continue;
            }
            d.kq.push(Muc::Cau("", v));
            continue;
        }
        // dòng có nhãn
        d.mo = None;
        cho.clear();
        let mut mo_i = None;
        let co_ma = |ds: &[Nhan], cac: &[&str]| ds.iter().any(|x| cac.contains(&x.2));
        sau_nguoi = co_ma(&ds, &["ten", "ten2", "sinh", "id"]) && !ds.iter().any(|x| la_dia_chi(x.2));
        if d.phan == Phan::Nguoi && co_ma(&ds, &["thua", "to", "md", "ng", "th", "dt", "dc_thua"]) {
            d.phan = Phan::Thua;
        }
        for (i, &(a, b, ma)) in ds.iter().enumerate() {
            let c = ds.get(i + 1).map_or(vs.dai(), |x| x.0);
            let mut ma = ma;
            if ma == "ngay" {
                if d.phan != Phan::BienDong && gcn {
                    let doan = Van::moi(vk.cat(a, b));
                    let g: Vec<String> = CAC_SO.moi_cho(&doan)?.iter().map(|m| m.chu(0).to_string()).collect();
                    if let [x, y, z, ..] = g.as_slice() {
                        d.them("D", None, ngay_thang(x, y, z));
                    }
                }
                continue;
            }
            if ma == "dc" {
                let truoc = vk.cat(0, a);
                if DAU_DIA_CHI.co(if truoc.is_empty() { "x" } else { truoc })? {
                    ma = "dc_thua"; // "b) Địa chỉ:", "e. Địa chỉ:", "- Địa chỉ:" = địa chỉ thửa đất
                }
            }
            if ma == "bo" && cat_trai(vk.cat(a, b)).starts_with("TAI") && a == 0 && d.phan != Phan::The {
                ma = "tai"; // "Tại: Thôn Triệu - Xã Đan Hội" (giấy mẫu cũ) = nơi có đất
            }
            let truoc = d.lan_mo;
            let (raw, k_raw) = if c > b { (vs.cat(b, c), vk.cat(b, c)) } else { ("", "") };
            if d.mot_nhan(ma, raw, k_raw)? {
                cho.push(ma);
            }
            if d.lan_mo != truoc {
                mo_i = Some(i);
            }
        }
        if mo_i != Some(ds.len() - 1) {
            d.mo = None;
        }
    }
    d.xong_bd()?;
    Ok(d.kq)
}

/// `loc_thong_tin.loc`
pub fn loc(text: &str, focus: Option<&str>, gcn: bool) -> Kq<Vec<Muc>> {
    let mut kq = doc(text, gcn, false)?;
    if let Some(f) = focus.filter(|f| gcn && !f.is_empty()) {
        let co: HashSet<(&str, String)> = kq
            .iter()
            .filter_map(|x| match x {
                Muc::O(cot, _, gt, _) => Some((*cot, gt.clone())),
                _ => None,
            })
            .collect();
        let mut them: Vec<Muc> = doc(f, gcn, true)?
            .into_iter()
            .filter_map(|x| match x {
                Muc::O(cot @ ("C" | "D" | "E"), nhan, gt, _) if !co.contains(&(cot, gt.clone())) => Some(Muc::O(cot, nhan, gt, 1)),
                _ => None,
            })
            .collect();
        them.append(&mut kq);
        kq = them;
    }
    let ngay_cap: HashSet<String> = kq
        .iter()
        .filter_map(|x| match x {
            Muc::O("D", _, gt, _) => Some(gt.clone()),
            _ => None,
        })
        .collect();
    let mut co = HashSet::new();
    kq.retain(|x| {
        let khoa = match x {
            Muc::O("", nhan, gt, _) if nhan == "Ngày" && ngay_cap.contains(gt) => return false,
            // mục của câu biến động tính riêng; nhãn không tính
            Muc::O(cot, _, gt, sao) => Muc::O(cot, String::new(), gt.clone(), i64::from(*sao == 2)),
            x => x.clone(),
        };
        co.insert(khoa)
    });
    Ok(kq)
}
