//! Tham số dòng lệnh của `scripts/5_export_ocr_report.py`: khai báo (tên, kiểu, chữ trợ giúp như argparse — để lệnh `banin buoc-5`
//! dựng parser), giá trị đã đọc và các câu `parser.error` sau khi đọc.

use loi::ngay::Ngay;
use loi::py;

use crate::gia_tri::tu_iso;
use crate::ho_so::XUAT_HO_SO;

/// `ArgumentParser(description=…)`
pub const MO_TA: &str = "Bước 5: xuất báo cáo Excel theo mẫu và kiểm công thức; đánh dấu sổ theo dõi";

/// Kiểu tham số (cùng nghĩa `banin::tham_so::Kieu`)
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kieu {
    /// một giá trị
    Mot,
    /// store_true
    Co,
    /// choices=
    Chon(&'static [&'static str]),
    /// type=int
    SoNguyen,
    /// nargs='+', action='extend'
    Nhieu,
}

/// Một tham số
#[derive(Debug, Clone, Copy)]
pub struct KhaiBao {
    /// Các tên; tên đầu là khóa
    pub ten: &'static [&'static str],
    pub kieu: Kieu,
    /// metavar như argparse hiện trong trợ giúp
    pub gia_tri: &'static str,
    pub giup: &'static str,
    /// Nhóm loại trừ nhau ('' = không)
    pub nhom: &'static str,
}

const fn kb(ten: &'static [&'static str], kieu: Kieu, gia_tri: &'static str, giup: &'static str) -> KhaiBao {
    KhaiBao {
        ten,
        kieu,
        gia_tri,
        giup,
        nhom: "",
    }
}

/// Mọi tham số, đúng thứ tự `add_argument` của script (`--template` mặc định `config.EXCEL_OCR_TEMPLATE`, người gọi điền).
pub const KHAI_BAO: [KhaiBao; 18] = [
    kb(
        &["--dot", "--phien", "--batch-id"],
        Kieu::Nhieu,
        "CAC_DOT",
        "Mã phiên Bước 4; nhiều phiên (--dot ocr_an_duc ocr_cho_sa) → một báo cáo gom ở bao_cao_ocr/<yyyy-mm-dd>/",
    ),
    kb(
        &["--ca-xa"],
        Kieu::Co,
        "",
        "Gom mọi phiên ocr_<thôn> của thon.json đã OCR xong (thôn chưa xong chỉ được liệt kê)",
    ),
    kb(
        &["--kem-ddk"],
        Kieu::Co,
        "",
        "Với --ca-xa: gom kèm phiên đơn ĐKĐĐ ddk_<thôn> đã xong của các thôn (dòng đơn: C CHUACOGIAY_…, AY Loại 5)",
    ),
    kb(
        &["--dia-ban"],
        Kieu::Mot,
        "TINH/PHUONG",
        "Địa bàn đang làm, ví dụ bac_ninh/viet_yen (mặc định: biến GTDD_DIA_BAN hoặc data/cau_hinh.json)",
    ),
    kb(&["--template"], Kieu::Mot, "TEMPLATE", ""),
    kb(&["--out-dir"], Kieu::Mot, "OUT_DIR", ""),
    kb(
        &["--ra-soat"],
        Kieu::Mot,
        "RA_SOAT",
        "Bảng rà soát (mặc định bảng chính của phiên: \"Rà soát <thôn>.xlsx\" / \"Đơn ĐKĐĐ <thôn>.xlsx\" hoặc ra_soat.xlsx) — chỉ với một \
         phiên; báo cáo gom dùng bảng chính của từng phiên",
    ),
    kb(
        &["--tach-chua-dat"],
        Kieu::Co,
        "",
        "Xuất dòng đạt chuẩn (Đã kiểm, đủ C/D/I/J) vào BIEU 01; dòng chưa đạt sang sheet \"Chưa đạt chuẩn\". Không có cờ này: còn dòng chưa \
         đạt thì dừng, không tạo báo cáo",
    ),
    kb(
        &["--khong-cap-nhat-so"],
        Kieu::Co,
        "",
        "Không đánh dấu \"Đã thu GCN\" / mã hồ sơ + phiên vào sổ theo dõi sau khi xuất",
    ),
    kb(
        &["--chi-cap-nhat-so"],
        Kieu::Co,
        "",
        "Chỉ đánh dấu sổ theo dõi từ bảng rà soát, không xuất báo cáo: dòng đạt chuẩn của hồ sơ đã rà soát hết dòng (không còn dòng Chưa kiểm); \
         tóm tắt ghi dot/<mã phiên>/log/cap_nhat_so.json. Trang Rà soát OCR tự chạy ở nền sau mỗi lần lưu Đã kiểm / Loại bỏ (ui/core/so_nen)",
    ),
    kb(
        &["--xuat-ho-so"],
        Kieu::Chon(&XUAT_HO_SO),
        "{theo-ho-so,chung}",
        "Chép kèm file GCN/GT của hồ sơ có dòng trong BIEU 01 vào thư mục <tên báo cáo>_ho_so/ cạnh báo cáo: theo-ho-so = mỗi hồ sơ một thư \
         mục con <Mã hồ sơ>/; chung = mọi file chung một thư mục, tên file mở đầu bằng mã hồ sơ. Chỉ chép, không đổi file gốc",
    ),
    kb(
        &["--thong-bao"],
        Kieu::Co,
        "",
        "Kèm Thông báo kết quả đăng ký đất đai cho mọi hồ sơ đơn ĐKĐĐ (chưa có GCN) trong BIEU 01: một file Word ThongBao_KetQua_<…>.docx cạnh \
         báo cáo, mỗi thông báo vừa một trang và bắt đầu ở trang lẻ (in hai mặt); số tự đánh, ghi sổ thong_bao/so_thong_bao.json",
    ),
    kb(
        &["--tb-so-dau"],
        Kieu::SoNguyen,
        "TB_SO_DAU",
        "Với --thong-bao: số thông báo bắt đầu (mặc định: tiếp sau số lớn nhất đã cấp trong năm); số đã cấp thì bỏ qua",
    ),
    kb(
        &["--tb-ngay"],
        Kieu::Mot,
        "TB_NGAY",
        "Với --thong-bao: ngày ký thông báo dd/mm/yyyy hoặc yyyy-mm-dd (mặc định hôm nay)",
    ),
    KhaiBao {
        nhom: "ban_giao",
        ..kb(
            &["--ke-ca-da-ban-giao"],
            Kieu::Co,
            "",
            "Xuất cả hồ sơ đã có trong sổ bàn giao (ban_giao/so_ban_giao.xlsx). Mặc định hồ sơ đã bàn giao không xuất lại",
        )
    },
    KhaiBao {
        nhom: "ban_giao",
        ..kb(
            &["--chi-sua-sau-ban-giao"],
            Kieu::Co,
            "",
            "Bản bổ sung: chỉ xuất hồ sơ đã bàn giao mà bảng rà soát đổi sau lần bàn giao đó",
        )
    },
    kb(
        &["--excel-dia-chinh"],
        Kieu::Mot,
        "EXCEL_DIA_CHINH",
        "Excel địa chính đối chiếu theo mã GCN (dò cột mã phát hành; điền V/W 2 cấp, báo CHENH_SO_THUA/CHENH_DIEN_TICH/MA_KHONG_KHOP)",
    ),
    kb(
        &["--ban-giao-hai-bo"],
        Kieu::Co,
        "",
        "Đóng gói thêm hai bộ ĐẠT/CHƯA CHUẨN cạnh báo cáo: Excel chỉ BIEU 01 + ZIP PDF khớp mã + lỗi .txt",
    ),
];

/// Giá trị đã đọc (`args`)
#[derive(Debug, Clone, Default)]
pub struct ThamSo {
    /// --dot (None = không truyền)
    pub cac_dot: Option<Vec<String>>,
    pub ca_xa: bool,
    pub kem_ddk: bool,
    pub dia_ban: Option<String>,
    /// --template (mặc định `config.EXCEL_OCR_TEMPLATE`)
    pub template: String,
    pub out_dir: Option<String>,
    pub ra_soat: Option<String>,
    pub tach_chua_dat: bool,
    pub khong_cap_nhat_so: bool,
    pub chi_cap_nhat_so: bool,
    pub xuat_ho_so: Option<String>,
    pub thong_bao: bool,
    pub tb_so_dau: Option<i64>,
    pub tb_ngay: Option<String>,
    pub ke_ca_da_ban_giao: bool,
    pub chi_sua_sau_ban_giao: bool,
    /// --excel-dia-chinh (chưa port logic: lệnh Rust nhường Python khi truyền)
    pub excel_dia_chinh: Option<String>,
    /// --ban-giao-hai-bo (chưa port logic: lệnh Rust nhường Python khi truyền)
    pub ban_giao_hai_bo: bool,
}

/// `datetime.strptime(s, '%d/%m/%Y').date()`: ngày 1–2 chữ số (hay ' 5'), tháng 1–2, năm đúng 4 chữ số; \d nhận chữ số Unicode
fn strptime_dmy(s: &str) -> Option<Ngay> {
    let c: Vec<char> = s.chars().collect();
    let so = |x: char| py::gia_tri_so(x).map(i64::from);
    let ascii = |x: char, a: char, b: char| (a..=b).contains(&x);
    // %d: 3[01]|[12]\d|0[1-9]|[1-9]| [1-9] (thử theo thứ tự, lùi khi phần sau không khớp)
    let mut cach_ngay: Vec<(i64, usize)> = Vec::new();
    let g = |i: usize| c.get(i).copied();
    if let (Some('3'), Some(b)) = (g(0), g(1))
        && ascii(b, '0', '1')
    {
        cach_ngay.push((30 + so(b)?, 2));
    }
    if let (Some(a), Some(b)) = (g(0), g(1))
        && ascii(a, '1', '2')
        && let Some(d) = py::gia_tri_so(b)
    {
        cach_ngay.push((so(a)? * 10 + i64::from(d), 2));
    }
    if let (Some('0'), Some(b)) = (g(0), g(1))
        && ascii(b, '1', '9')
    {
        cach_ngay.push((so(b)?, 2));
    }
    if let Some(a) = g(0)
        && ascii(a, '1', '9')
    {
        cach_ngay.push((so(a)?, 1));
    }
    if let (Some(' '), Some(b)) = (g(0), g(1))
        && ascii(b, '1', '9')
    {
        cach_ngay.push((so(b)?, 2));
    }
    for (ngay, i) in cach_ngay {
        if g(i) != Some('/') {
            continue;
        }
        let i = i + 1;
        // %m: 1[0-2]|0[1-9]|[1-9]
        let mut cach_thang: Vec<(i64, usize)> = Vec::new();
        if let (Some('1'), Some(b)) = (g(i), g(i + 1))
            && ascii(b, '0', '2')
        {
            cach_thang.push((10 + so(b)?, 2));
        }
        if let (Some('0'), Some(b)) = (g(i), g(i + 1))
            && ascii(b, '1', '9')
        {
            cach_thang.push((so(b)?, 2));
        }
        if let Some(a) = g(i)
            && ascii(a, '1', '9')
        {
            cach_thang.push((so(a)?, 1));
        }
        for (thang, j) in cach_thang {
            let j = i + j;
            if g(j) != Some('/') || c.len() != j + 5 {
                continue;
            }
            let mut nam = 0;
            let mut du = true;
            for k in j + 1..j + 5 {
                match g(k).and_then(py::gia_tri_so) {
                    Some(d) => nam = nam * 10 + i64::from(d),
                    None => du = false,
                }
            }
            if du {
                return Ngay::moi(nam, thang, ngay);
            }
        }
    }
    None
}

/// `re.fullmatch(r'\d{4}-\d{2}-\d{2}', s)` (chữ số Unicode)
fn dang_iso(s: &str) -> bool {
    let c: Vec<char> = s.chars().collect();
    c.len() == 10
        && c.iter()
            .enumerate()
            .all(|(i, &x)| if i == 4 || i == 7 { x == '-' } else { py::la_d(x) })
}

/// Các câu `parser.error` sau khi đọc tham số (mã thoát 2) → ngày ký thông báo đã đọc (`--tb-ngay`)
pub fn kiem_tham_so(ts: &ThamSo) -> Result<Option<Ngay>, String> {
    let co_dot = ts.cac_dot.as_ref().is_some_and(|d| !d.is_empty());
    if !co_dot && !ts.ca_xa {
        return Err("cần --dot <mã phiên> hoặc --ca-xa".to_string());
    }
    if ts.kem_ddk && !ts.ca_xa {
        return Err("--kem-ddk chỉ đi với --ca-xa (gom nhiều phiên thì liệt kê thẳng các phiên ddk_<thôn> ở --dot)".to_string());
    }
    let tb_ngay = ts.tb_ngay.as_deref().filter(|s| !s.is_empty());
    if (ts.tb_so_dau.is_some() || tb_ngay.is_some()) && !ts.thong_bao {
        return Err("--tb-so-dau / --tb-ngay chỉ đi với --thong-bao".to_string());
    }
    if ts.tb_so_dau.is_some_and(|n| n < 1) {
        return Err("--tb-so-dau: số thông báo bắt đầu phải từ 1".to_string());
    }
    let Some(s) = tb_ngay else { return Ok(None) };
    let ngay = if dang_iso(s) { tu_iso(s) } else { strptime_dmy(s) };
    ngay.map(Some)
        .ok_or_else(|| format!("--tb-ngay: ngày \"{s}\" không hợp lệ (dd/mm/yyyy)"))
}
