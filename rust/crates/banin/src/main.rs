//! `banin <lệnh> [tham số]`: các bước chạy bằng Rust, cùng tham số, nhật ký (UTF-8, từng dòng một) và mã thoát với script Python.
//! Mã thoát: như script; tham số sai 2; lỗi giữa chừng 1 kèm câu ở stderr (dòng cuối "TênLỗi: câu" như traceback của Python);
//! 75 (`nhuong::MA_NHUONG`): đầu vào bản Rust chưa chắc làm trùng, không in / để lại file gì — scripts/lenh_rust.py chạy script Python
//! (`thong-bao`: `thong_bao_kq.xuat` tự làm bằng Python trong cùng tiến trình).

use std::process::ExitCode;

use banin::tham_so::{GiaTri, Lenh, Thoat};
use banin::{
    bao_cao_ngay, buoc_0, buoc_1, buoc_2, buoc_4, buoc_5, doi_ten_bang_ra_soat, don_anh_trang, don_cu, kho_dang_nhap, thong_bao,
    tinh_trang, xuat_ban_do, xuat_dia_ban_app,
};
use cau_hinh::{CauHinh, Kq, Loi};

/// Một lệnh con.
struct Muc {
    ten: &'static str,
    /// Script Python cùng việc
    script: &'static str,
    lenh: fn() -> Lenh,
    /// Câu `parser.error` sau khi đọc tham số; '' là được
    kiem: fn(&GiaTri) -> String,
    chay: fn(&mut CauHinh, &GiaTri) -> Kq<u8>,
}

/// Thêm bước mới: thêm dòng ở đây và ở scripts/lenh_rust.py (LENH).
const BANG: [Muc; 14] = [
    Muc {
        ten: "buoc-0",
        script: "0_kiem_tra.py",
        lenh: buoc_0::lenh,
        kiem: buoc_0::kiem_tham_so,
        chay: buoc_0::chay,
    },
    Muc {
        ten: "buoc-1",
        script: "1_process_land_data.py",
        lenh: buoc_1::lenh,
        kiem: buoc_1::kiem_tham_so,
        chay: buoc_1::chay,
    },
    Muc {
        ten: "buoc-2",
        script: "2_gcn_tracker.py",
        lenh: buoc_2::lenh,
        kiem: |_| String::new(),
        chay: buoc_2::chay,
    },
    Muc {
        ten: "buoc-4",
        script: "4_ocr_processor.py",
        lenh: buoc_4::lenh,
        kiem: buoc_4::kiem_tham_so,
        chay: buoc_4::chay,
    },
    Muc {
        ten: "buoc-5",
        script: "5_export_ocr_report.py",
        lenh: buoc_5::lenh,
        kiem: buoc_5::kiem_tham_so,
        chay: buoc_5::chay,
    },
    Muc {
        ten: "bao-cao-ngay",
        script: "bao_cao_ngay.py",
        lenh: bao_cao_ngay::lenh,
        kiem: |_| String::new(),
        chay: bao_cao_ngay::chay,
    },
    Muc {
        ten: "tinh-trang",
        script: "tinh_trang.py",
        lenh: tinh_trang::lenh,
        kiem: |_| String::new(),
        chay: tinh_trang::chay,
    },
    Muc {
        ten: "thong-bao",
        script: "thong_bao_kq.py",
        lenh: thong_bao::lenh,
        kiem: thong_bao::kiem_tham_so,
        chay: thong_bao::chay,
    },
    Muc {
        ten: "xuat-ban-do",
        script: "xuat_ban_do.py",
        lenh: xuat_ban_do::lenh,
        kiem: |_| String::new(),
        chay: xuat_ban_do::chay,
    },
    Muc {
        ten: "doi-ten-bang-ra-soat",
        script: "doi_ten_bang_ra_soat.py",
        lenh: doi_ten_bang_ra_soat::lenh,
        kiem: |_| String::new(),
        chay: doi_ten_bang_ra_soat::chay,
    },
    Muc {
        ten: "don-anh-trang",
        script: "don_anh_trang.py",
        lenh: don_anh_trang::lenh,
        kiem: don_anh_trang::kiem_tham_so,
        chay: don_anh_trang::chay,
    },
    Muc {
        ten: "don-cu",
        script: "don_cu.py",
        lenh: don_cu::lenh,
        kiem: don_cu::kiem_tham_so,
        chay: don_cu::chay,
    },
    Muc {
        ten: "xuat-dia-ban-app",
        script: "xuat_dia_ban_app.py",
        lenh: xuat_dia_ban_app::lenh,
        kiem: |_| String::new(),
        chay: xuat_dia_ban_app::chay,
    },
    Muc {
        ten: "kho-dang-nhap",
        script: "kho_dang_nhap.py",
        lenh: kho_dang_nhap::lenh,
        kiem: |_| String::new(),
        chay: kho_dang_nhap::chay,
    },
];

fn cach_dung() -> String {
    let mut cac: Vec<String> = BANG.iter().map(|m| format!("  {:<12} scripts/{}", m.ten, m.script)).collect();
    cac.push(format!("  {:<12} trung_tam/day_len.py", "day-len"));
    cac.push(format!("  {:<12} trung_tam/trien_khai/phat_hanh_goi.py", "phat-hanh-goi"));
    cac.push(format!("  {:<12} trung_tam/tho_doi_ten.py", "doi-ten-gcn"));
    cac.extend(banin::trien_khai::LENH.iter().map(|(ten, script)| format!("  {ten:<12} {script}")));
    format!("usage: banin <lệnh> [-h] [tham số]\n\nlệnh:\n{}", cac.join("\n"))
}

fn chay(m: &Muc, argv: &[String]) -> Result<u8, Thoat> {
    let dung = |e: Loi| {
        match e {
            Loi::Dung(cau) => eprintln!("{cau}"),
            e => eprintln!("{}: {e}", e.ten()),
        }
        Ok(1)
    };
    let mut c = match CauHinh::nap() {
        Ok(c) => c,
        Err(e) => return dung(e),
    };
    let lenh = (m.lenh)();
    let ts = lenh.doc(argv)?;
    let loi = (m.kiem)(&ts);
    if !loi.is_empty() {
        return Err(lenh.sai(&loi));
    }
    (m.chay)(&mut c, &ts).or_else(dung)
}

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args_os().skip(1).map(|a| a.to_string_lossy().into_owned()).collect();
    // day-len (trung_tam/day_len.py) có tham số vị trí: tự đọc tham số, không qua BANG
    if argv.first().is_some_and(|t| t == "day-len") {
        return ExitCode::from(banin::day_len::main(argv.get(1..).unwrap_or_default()));
    }
    // dua-len, phat-hanh-app, phat-hanh-android (trung_tam/trien_khai/*.py, máy quản trị): tham số vị trí, tự đọc
    if let Some(ten) = argv.first().filter(|t| banin::trien_khai::LENH.iter().any(|(l, _)| l == t)) {
        return ExitCode::from(banin::trien_khai::main(ten, argv.get(1..).unwrap_or_default()));
    }
    // doi-ten-gcn (trung_tam/tho_doi_ten.py, máy thợ): lệnh con doc / doi là tham số vị trí, tự đọc
    if argv.first().is_some_and(|t| t == "doi-ten-gcn") {
        return ExitCode::from(banin::doi_ten_gcn::main(argv.get(1..).unwrap_or_default()));
    }
    // phat-hanh-goi (trung_tam/trien_khai/phat_hanh_goi.py) cũng vậy
    if argv.first().is_some_and(|t| t == "phat-hanh-goi") {
        return ExitCode::from(banin::phat_hanh_goi::main(argv.get(1..).unwrap_or_default()));
    }
    let muc = argv.first().and_then(|ten| BANG.iter().find(|m| m.ten == ten));
    let kq = match (muc, argv.first()) {
        (Some(m), _) => chay(m, argv.get(1..).unwrap_or_default()),
        (_, Some(ten)) if ten == "-h" || ten == "--help" => Err(Thoat::GiupDo(cach_dung())),
        (_, Some(ten)) => Err(Thoat::Sai(format!("{}\nbanin: error: không có lệnh {ten}", cach_dung()))),
        (_, None) => Err(Thoat::Sai(cach_dung())),
    };
    match kq {
        Ok(ma) => ExitCode::from(ma),
        Err(Thoat::GiupDo(s)) => {
            println!("{s}");
            ExitCode::SUCCESS
        }
        Err(Thoat::Sai(s)) => {
            eprintln!("{s}");
            ExitCode::from(2)
        }
    }
}
