//! Phía nhận phần `rust` của gói mã (trung_tam/goi_ma.py: `rust_<dấu>.zip` = `bin/*.exe` + bản kê `bin/SHA256.txt`): thay thư mục
//! `<gốc>/bin` mà không ghi đè tệp nào đang chạy — như app 0.6.x thay `scripts/` `ui/` `python/` (dời bản cũ sang `_cap_nhat/cu`
//! rồi đặt bản mới). Windows không cho ghi đè hay xóa một .exe đang chạy nhưng cho **đổi tên** nó: máy thợ đang chạy vẫn chạy tiếp bản
//! cũ (đã dời sang `_cap_nhat/cu`), lần kiểm mã kế tiếp thấy `banin-tho.exe` đổi (giờ / cỡ — `vong::dau_ma_nguon`) thì thoát mã 3 và vỏ
//! `giu-chay` chạy lại bản mới. Bản cũ còn chạy thì không xóa được: để lại trong `_cap_nhat/cu`, lần thay sau dọn.
//!
//! Chưa nối vào lệnh nào (app 0.7 không còn cập nhật thư mục Bá Nin; khóa thợ chưa gọi được tuyến gói mã): nơi gọi phải tự tải tệp,
//! kiểm sha256 và chữ ký minisign của CẢ tệp ZIP (như app 0.6.x làm với `ma_…` / `python_…`) trước khi gọi hàm này. Hàm này kiểm từng
//! nhị phân với bản kê trong ZIP trước khi đụng vào `bin/`; hỏng giữa chừng thì trả bản cũ về.

use std::collections::BTreeMap;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};

use sha2::{Digest, Sha256};

pub const THU_MUC: &str = "bin";
pub const TEN_KE: &str = "SHA256.txt";
const TAM: &str = "_cap_nhat";

// #1029: trần giải nén như tho.giai_nen / goi_ma.tach_goi (50.000 mục / 2 GiB / tỷ lệ 20×
// khi tổng vượt 50 MiB; tỉ lệ hạ 200→20 ngày 30/12/2026 theo tỉ lệ thật của gói <3×)
// — trước đây phần nhị phân đọc read_to_end không trần vào RAM.
#[derive(Clone, Copy)]
struct Tran {
    muc: usize,
    giai_nen: u64,
    ty_le: u64,
    ty_le_san: u64,
}

const TRAN_GOI: Tran = Tran {
    muc: 50000,
    giai_nen: 2 * 1024 * 1024 * 1024,
    ty_le: 20,
    ty_le_san: 50 * 1024 * 1024,
};

fn vuot_tran(tran: Tran, so_muc: usize, tong: u64, nen: u64) -> bool {
    so_muc > tran.muc
        || tong > tran.giai_nen
        || (tong > tran.ty_le_san && tong / nen.max(1) > tran.ty_le)
}

fn ten_hop_le(ten: &str) -> bool {
    let mut c = ten.chars();
    c.next().is_some_and(|d| d.is_ascii_alphanumeric())
        && c.all(|x| x.is_ascii_alphanumeric() || matches!(x, '.' | '_' | '-'))
        && ten.ends_with(".exe")
}

/// Bản kê `bin/SHA256.txt` (dòng `<sha256>  <tên>.exe`) → {tên: sha256}; dòng lạ / tên lặp (kể cả khác hoa/thường — ghi đè
/// nhau trên Windows, #1029) / trống → None.
pub fn doc_ke(chu: &str) -> Option<BTreeMap<String, String>> {
    let mut ke: BTreeMap<String, String> = BTreeMap::new();
    for dong in chu.lines() {
        let (sha, ten) = dong.split_once("  ")?;
        let sha_ok = sha.len() == 64 && sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b));
        if !sha_ok || !ten_hop_le(ten) || ke.keys().any(|t| t.eq_ignore_ascii_case(ten)) {
            return None;
        }
        if ke.insert(ten.to_string(), sha.to_string()).is_some() {
            return None;
        }
    }
    (!ke.is_empty()).then_some(ke)
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

/// Giải nén + kiểm tệp ZIP phần rust vào `moi` → bản kê. Chưa đụng `bin/`.
fn giai_nen(zip_rust: &Path, moi: &Path) -> Result<BTreeMap<String, String>, String> {
    giai_nen_tran(zip_rust, moi, TRAN_GOI)
}

fn giai_nen_tran(zip_rust: &Path, moi: &Path, tran: Tran) -> Result<BTreeMap<String, String>, String> {
    let hong = |e: &dyn std::fmt::Display| format!("Phần nhị phân Rust tải về hỏng: {e}");
    let mut z = zip::ZipArchive::new(fs::File::open(zip_rust).map_err(|e| hong(&e))?).map_err(|e| hong(&e))?;
    let mut ten_muc = Vec::new();
    let mut da_thay = std::collections::HashSet::new();
    let (mut tong, mut nen) = (0u64, 0u64);
    for i in 0..z.len() {
        let f = z.by_index_raw(i).map_err(|e| hong(&e))?;
        // cộng bão hòa: header zip64 nói cỡ gần u64::MAX không được tràn vòng qua trần
        tong = tong.saturating_add(f.size());
        nen = nen.saturating_add(f.compressed_size());
        let ten = f.name().map_err(|e| hong(&e))?.to_string();
        // #1029: như tho.giai_nen — symlink (mode ở 16 bit cao external_attr) và tên trùng không
        // phân biệt hoa/thường (kể cả hai mục bin/SHA256.txt: bản kê đặt vào bin/ phải là bản đã
        // kiểm nhị phân) bị từ chối trước khi ghi tệp nào.
        if (f.external_attributes() >> 16) & 0o170000 == 0o120000 {
            return Err(hong(&format!("mục symlink {ten}")));
        }
        match ten.strip_prefix("bin/") {
            Some(t) if t == TEN_KE || ten_hop_le(t) => {
                if !da_thay.insert(t.to_lowercase()) {
                    return Err(hong(&format!("mục trùng tên (không phân biệt hoa thường) {ten}")));
                }
                ten_muc.push((i, t.to_string()))
            }
            _ => return Err(hong(&format!("mục lạ {ten}"))),
        }
    }
    // xét trần theo mục lục trước khi đọc/ghi tệp nào (header nói dối thì đếm byte thực ở dưới)
    if vuot_tran(tran, z.len(), tong, nen) {
        return Err(hong(&"gói quá lớn hoặc nghi zip bomb"));
    }
    let Some(&(i_ke, _)) = ten_muc.iter().find(|(_, t)| t == TEN_KE) else {
        return Err(hong(&"không có bin/SHA256.txt"));
    };
    // đọc một mục có trần: chỉ lấy tối đa phần trần còn lại + 1 byte để phát hiện vượt,
    // không read_to_end không giới hạn vào RAM
    let doc_tran = |z: &mut zip::ZipArchive<fs::File>, i: usize, da_ghi: u64| -> Result<Vec<u8>, String> {
        let con_lai = tran.giai_nen.saturating_sub(da_ghi);
        let mut f = z.by_index(i).map_err(|e| hong(&e))?;
        let mut b = Vec::new();
        Read::take(&mut f, con_lai.saturating_add(1))
            .read_to_end(&mut b)
            .map_err(|e| hong(&format!("gói hỏng hoặc khai cỡ sai: {e}")))?;
        if b.len() as u64 > con_lai {
            return Err(hong(&"gói giải nén vượt trần"));
        }
        Ok(b)
    };
    let ke_byte = doc_tran(&mut z, i_ke, 0)?;
    let chu = String::from_utf8(ke_byte.clone()).map_err(|e| hong(&e))?;
    let ke = doc_ke(&chu).ok_or_else(|| hong(&"bản kê bin/SHA256.txt lạ"))?;
    let co: Vec<&String> = ten_muc.iter().map(|(_, t)| t).filter(|t| *t != TEN_KE).collect();
    if co.len() != ke.len() || co.iter().any(|t| !ke.contains_key(*t)) {
        return Err(hong(&"nhị phân không khớp bản kê"));
    }
    let _ = fs::remove_dir_all(moi);
    fs::create_dir_all(moi).map_err(|e| hong(&e))?;
    let mut da_ghi = ke_byte.len() as u64;
    for (i, t) in &ten_muc {
        // bản kê ghi đúng byte đã kiểm ở trên, không đọc lại (đếm byte thực một lần)
        let b = if t == TEN_KE {
            ke_byte.clone()
        } else {
            let b = doc_tran(&mut z, *i, da_ghi)?;
            da_ghi += b.len() as u64;
            b
        };
        if t != TEN_KE && ke.get(t).map(String::as_str) != Some(hex(&Sha256::digest(&b)).as_str()) {
            return Err(hong(&format!("{t} sai mã kiểm")));
        }
        fs::write(moi.join(t), &b).map_err(|e| hong(&e))?;
    }
    Ok(ke)
}

/// Thay `<goc>/bin` bằng nội dung `zip_rust` → tên các tệp đã đặt. Lỗi → `<goc>/bin` như trước khi gọi.
pub fn thay_bin(goc: &Path, zip_rust: &Path) -> Result<Vec<String>, String> {
    let tam = goc.join(TAM);
    let moi = tam.join("bin_moi");
    let cu = tam.join("cu");
    let bin = goc.join(THU_MUC);
    let ke = giai_nen(zip_rust, &moi).inspect_err(|_| {
        let _ = fs::remove_dir_all(&moi);
    })?;
    let loi = |e: std::io::Error| format!("Không thay được thư mục bin: {e}");
    fs::create_dir_all(&cu).map_err(loi)?;
    fs::create_dir_all(&bin).map_err(loi)?;
    let dau = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    // dời mọi tệp cũ của bin/ (cả tệp bản mới không còn) sang _cap_nhat/cu — đổi tên được cả .exe đang chạy
    let mut da_doi: Vec<(PathBuf, PathBuf)> = Vec::new();
    let mut da_dat: Vec<PathBuf> = Vec::new();
    let mut lam = || -> std::io::Result<()> {
        let ds: Vec<PathBuf> = fs::read_dir(&bin)?.map(|f| f.map(|f| f.path())).collect::<std::io::Result<_>>()?;
        for p in ds {
            if p.is_file() {
                let dich = cu.join(format!("{}.{dau}", p.file_name().map(|x| x.to_string_lossy()).unwrap_or_default()));
                fs::rename(&p, &dich)?;
                da_doi.push((p, dich));
            }
        }
        // nhị phân trước, bản kê sau cùng: hỏng giữa chừng thì không có bản kê mới khớp
        for t in ke.keys().map(String::as_str).chain([TEN_KE]) {
            fs::rename(moi.join(t), bin.join(t))?;
            da_dat.push(bin.join(t));
        }
        Ok(())
    };
    if let Err(e) = lam() {
        for p in da_dat.iter().rev() {
            let _ = fs::remove_file(p);
        }
        for (goc_cu, dich) in da_doi.iter().rev() {
            let _ = fs::rename(dich, goc_cu);
        }
        let _ = fs::remove_dir_all(&moi);
        return Err(loi(e));
    }
    let _ = fs::remove_dir_all(&moi);
    // bản cũ không còn chạy thì xóa được; đang chạy thì để lần sau
    if let Ok(ds) = fs::read_dir(&cu) {
        for f in ds.flatten() {
            let _ = fs::remove_file(f.path());
        }
    }
    let _ = fs::remove_dir(&cu);
    let _ = fs::remove_dir(&tam);
    Ok(ke.into_keys().collect())
}

#[cfg(test)]
mod kiem {
    use super::*;
    use std::io::Write;

    fn zip(duong: &Path, tep: &[(&str, &[u8])]) {
        let mut w = zip::ZipWriter::new(fs::File::create(duong).unwrap());
        for (t, b) in tep {
            w.start_file(*t, zip::write::SimpleFileOptions::default()).unwrap();
            w.write_all(b).unwrap();
        }
        w.finish().unwrap();
    }

    fn goi(duong: &Path, nhi_phan: &[(&str, &[u8])]) {
        let ke: String = nhi_phan
            .iter()
            .map(|(t, b)| format!("{}  {t}\n", hex(&Sha256::digest(b))))
            .collect();
        let mut tep: Vec<(String, &[u8])> = nhi_phan.iter().map(|(t, b)| (format!("bin/{t}"), *b)).collect();
        tep.push(("bin/SHA256.txt".into(), ke.as_bytes()));
        let tep: Vec<(&str, &[u8])> = tep.iter().map(|(t, b)| (t.as_str(), *b)).collect();
        zip(duong, &tep);
    }

    fn thu_muc(ten: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("banin_thay_bin_{ten}_{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(d.join("bin")).unwrap();
        d
    }

    #[test]
    fn thay_ca_thu_muc_bo_tep_thua() {
        let g = thu_muc("thuong");
        fs::write(g.join("bin").join("banin.exe"), b"cu").unwrap();
        fs::write(g.join("bin").join("bo.exe"), b"cu").unwrap();
        goi(&g.join("r.zip"), &[("banin.exe", b"moi"), ("banin-tho.exe", b"tho moi")]);
        assert_eq!(thay_bin(&g, &g.join("r.zip")).unwrap(), ["banin-tho.exe", "banin.exe"]);
        let mut co: Vec<String> = fs::read_dir(g.join("bin"))
            .unwrap()
            .map(|f| f.unwrap().file_name().to_string_lossy().into())
            .collect();
        co.sort();
        assert_eq!(co, ["SHA256.txt", "banin-tho.exe", "banin.exe"]);
        assert_eq!(fs::read(g.join("bin").join("banin.exe")).unwrap(), b"moi");
        assert!(!g.join(TAM).exists());
        let _ = fs::remove_dir_all(&g);
    }

    #[test]
    fn sai_ma_kiem_khong_dung_bin() {
        let g = thu_muc("sai");
        fs::write(g.join("bin").join("banin.exe"), b"cu").unwrap();
        let ke = format!("{}  banin.exe\n", hex(&Sha256::digest(b"khac")));
        zip(&g.join("r.zip"), &[("bin/banin.exe", b"moi"), ("bin/SHA256.txt", ke.as_bytes())]);
        assert!(thay_bin(&g, &g.join("r.zip")).unwrap_err().contains("banin.exe sai mã kiểm"));
        for (tep, cau) in [
            (vec![("bin/banin.exe", &b"moi"[..])], "không có bin/SHA256.txt"),
            (vec![("bin/SHA256.txt", &b"x  banin.exe\n"[..])], "bản kê"),
            (vec![("../banin.exe", &b"x"[..])], "mục lạ"),
        ] {
            zip(&g.join("r.zip"), &tep);
            assert!(thay_bin(&g, &g.join("r.zip")).unwrap_err().contains(cau), "{cau}");
        }
        fs::write(g.join("r.zip"), b"khong phai zip").unwrap();
        assert!(thay_bin(&g, &g.join("r.zip")).is_err());
        assert_eq!(fs::read(g.join("bin").join("banin.exe")).unwrap(), b"cu");
        assert_eq!(fs::read_dir(g.join("bin")).unwrap().count(), 1);
        let _ = fs::remove_dir_all(&g);
    }

    /// #1029: hai mục bin/SHA256.txt (bản kê đặt vào bin/ phải là bản đã kiểm), tên trùng khác hoa/thường, mục symlink
    /// và bản kê trùng tên khác hoa/thường đều bị từ chối, bin/ không bị đụng.
    #[test]
    fn trung_ten_va_symlink_khong_dung_bin() {
        let g = thu_muc("trung");
        fs::write(g.join("bin").join("banin.exe"), b"cu").unwrap();
        let ke = format!("{}  banin.exe\n", hex(&Sha256::digest(b"moi")));
        let ke_khac = format!("{}  banin.exe\n", hex(&Sha256::digest(b"khac")));
        // ZipWriter từ chối tên lặp: ghi tên giả cùng độ dài rồi sửa byte tên trong tệp
        zip(
            &g.join("r.zip"),
            &[
                ("bin/banin.exe", b"moi"),
                ("bin/SHA256.txt", ke.as_bytes()),
                ("bin/SHA256.txu", ke_khac.as_bytes()),
            ],
        );
        let mut byte = fs::read(g.join("r.zip")).unwrap();
        let mut i = 0;
        while i + 10 <= byte.len() {
            if &byte[i..i + 10] == b"SHA256.txu" {
                byte[i + 9] = b't';
                i += 10;
            } else {
                i += 1;
            }
        }
        fs::write(g.join("r.zip"), byte).unwrap();
        // crate zip gộp mục trùng tên nguyên văn (bản kê sau thắng) nên nhị phân lệch mã kiểm của bản kê còn lại;
        // guard trùng tên là lớp thứ hai — dù đường nào cũng phải từ chối, không đặt bản kê chưa kiểm vào bin/
        assert!(thay_bin(&g, &g.join("r.zip")).is_err(), "hai bản kê");
        zip(
            &g.join("r.zip"),
            &[
                ("bin/banin.exe", b"moi"),
                ("bin/Banin.exe", b"moi"),
                ("bin/SHA256.txt", ke.as_bytes()),
            ],
        );
        assert!(
            thay_bin(&g, &g.join("r.zip")).unwrap_err().contains("trùng tên"),
            "trùng khác hoa/thường"
        );
        let ke_trung = format!("{ke}{}  Banin.exe\n", hex(&Sha256::digest(b"moi")));
        zip(
            &g.join("r.zip"),
            &[("bin/banin.exe", b"moi"), ("bin/SHA256.txt", ke_trung.as_bytes())],
        );
        assert!(
            thay_bin(&g, &g.join("r.zip")).unwrap_err().contains("bản kê"),
            "bản kê trùng khác hoa/thường"
        );
        // mục symlink: mode 0o120777 ở 16 bit cao external_attr
        {
            let mut w = zip::ZipWriter::new(fs::File::create(g.join("r.zip")).unwrap());
            let tuy = zip::write::SimpleFileOptions::default().external_attributes(0o120777 << 16);
            w.start_file("bin/banin.exe", tuy).unwrap();
            w.write_all(b"/etc/passwd").unwrap();
            w.start_file("bin/SHA256.txt", zip::write::SimpleFileOptions::default()).unwrap();
            w.write_all(ke.as_bytes()).unwrap();
            w.finish().unwrap();
        }
        assert!(thay_bin(&g, &g.join("r.zip")).unwrap_err().contains("symlink"), "symlink");
        assert_eq!(fs::read(g.join("bin").join("banin.exe")).unwrap(), b"cu");
        assert_eq!(fs::read_dir(g.join("bin")).unwrap().count(), 1);
        let _ = fs::remove_dir_all(&g);
    }

    /// #1029: trần giải nén phần nhị phân — biên trần, số mục, tổng header, tỷ lệ nén và
    /// header nói dối (byte thực vượt trần) đều bị từ chối, bin/ không bị đụng.
    #[test]
    fn tran_giai_nen_zip_bomb() {
        // biên: đúng trần thì qua, vượt một đơn vị thì chặn; tỷ lệ chỉ xét trên sàn
        assert!(!vuot_tran(TRAN_GOI, TRAN_GOI.muc, TRAN_GOI.giai_nen, TRAN_GOI.giai_nen));
        assert!(vuot_tran(TRAN_GOI, TRAN_GOI.muc + 1, 0, 1));
        assert!(vuot_tran(TRAN_GOI, 1, TRAN_GOI.giai_nen + 1, TRAN_GOI.giai_nen));
        assert!(!vuot_tran(TRAN_GOI, 1, TRAN_GOI.ty_le_san, 1));
        assert!(vuot_tran(TRAN_GOI, 1, TRAN_GOI.ty_le_san + 1, 1));
        assert!(!vuot_tran(TRAN_GOI, 1, TRAN_GOI.ty_le_san + 1, (TRAN_GOI.ty_le_san + 1) / TRAN_GOI.ty_le));

        let g = thu_muc("tran");
        fs::write(g.join("bin").join("banin.exe"), b"cu").unwrap();
        let moi = g.join("moi");
        let tran = |muc, giai_nen, ty_le, ty_le_san| Tran { muc, giai_nen, ty_le, ty_le_san };

        // số mục: 2 nhị phân + bản kê = 3 mục > trần 2
        goi(&g.join("r.zip"), &[("a.exe", b"a"), ("b.exe", b"b")]);
        let loi = giai_nen_tran(&g.join("r.zip"), &moi, tran(2, u64::MAX, u64::MAX, u64::MAX)).unwrap_err();
        assert!(loi.contains("zip bomb"), "{loi}");
        assert!(!moi.exists(), "chặn theo mục lục trước khi tạo thư mục đích");

        // tổng giải nén theo header vượt trần
        goi(&g.join("r.zip"), &[("banin.exe", &vec![b'x'; 2000])]);
        let loi = giai_nen_tran(&g.join("r.zip"), &moi, tran(usize::MAX, 1000, u64::MAX, u64::MAX)).unwrap_err();
        assert!(loi.contains("zip bomb"), "{loi}");

        // tỷ lệ nén: 10.000 byte 0 nén deflate còn rất nhỏ, tổng trên sàn
        {
            let nhi_phan = vec![0u8; 10000];
            let ke = format!("{}  banin.exe\n", hex(&Sha256::digest(&nhi_phan)));
            let mut w = zip::ZipWriter::new(fs::File::create(g.join("r.zip")).unwrap());
            let tuy = zip::write::SimpleFileOptions::default()
                .compression_method(zip::CompressionMethod::Deflated);
            w.start_file("bin/banin.exe", tuy).unwrap();
            w.write_all(&nhi_phan).unwrap();
            w.start_file("bin/SHA256.txt", tuy).unwrap();
            w.write_all(ke.as_bytes()).unwrap();
            w.finish().unwrap();
        }
        let loi = giai_nen_tran(&g.join("r.zip"), &moi, tran(usize::MAX, u64::MAX, 2, 100)).unwrap_err();
        assert!(loi.contains("zip bomb"), "{loi}");
        // cùng gói, trần tỷ lệ rộng thì qua (gói thường không bị chặn oan)
        assert!(giai_nen_tran(&g.join("r.zip"), &moi, tran(usize::MAX, u64::MAX, u64::MAX, 100)).is_ok());

        // header nói dối: mục lục khai 10 byte, byte thực 2.000 — đếm thực chặn ở trần 1.000
        goi(&g.join("r.zip"), &[("banin.exe", &vec![b'x'; 2000])]);
        let mut byte = fs::read(g.join("r.zip")).unwrap();
        for (dau, lech) in [(b"PK\x01\x02".as_slice(), 24usize), (b"PK\x03\x04".as_slice(), 22)] {
            let i = byte.windows(4).position(|w| w == dau).unwrap();
            byte[i + lech..i + lech + 4].copy_from_slice(&10u32.to_le_bytes());
        }
        fs::write(g.join("r.zip"), byte).unwrap();
        let loi = giai_nen_tran(&g.join("r.zip"), &moi, tran(usize::MAX, 1000, u64::MAX, u64::MAX)).unwrap_err();
        assert!(loi.contains("vượt trần") || loi.contains("khai cỡ sai"), "{loi}");
        assert!(!moi.join("banin.exe").exists(), "nhị phân vượt trần không được ghi");
        assert_eq!(fs::read(g.join("bin").join("banin.exe")).unwrap(), b"cu");
        let _ = fs::remove_dir_all(&g);
    }

    fn noi_dung(bin: &Path) -> Vec<(String, Option<Vec<u8>>)> {
        let mut co: Vec<(String, Option<Vec<u8>>)> = fs::read_dir(bin)
            .unwrap()
            .map(|f| {
                let p = f.unwrap().path();
                (p.file_name().unwrap().to_string_lossy().into(), fs::read(&p).ok())
            })
            .collect();
        co.sort();
        co
    }

    /// Đặt bản mới hỏng giữa chừng (đích là thư mục): nhị phân mới đã đặt bị gỡ, bản cũ trả về y nguyên (kiểm chéo 24/11/2026).
    #[test]
    fn dat_moi_hong_giua_chung_tra_ban_cu() {
        let g = thu_muc("dat_hong");
        fs::write(g.join("bin").join("banin.exe"), b"cu").unwrap();
        fs::write(g.join("bin").join("SHA256.txt"), b"ke cu").unwrap();
        fs::create_dir(g.join("bin").join("banin-tho.exe")).unwrap(); // chặn chỗ đặt nhị phân thứ hai
        let truoc = noi_dung(&g.join("bin"));
        goi(&g.join("r.zip"), &[("a.exe", b"moi a"), ("banin-tho.exe", b"moi tho")]);
        assert!(thay_bin(&g, &g.join("r.zip")).unwrap_err().contains("Không thay được thư mục bin"));
        assert_eq!(noi_dung(&g.join("bin")), truoc);
        assert!(!g.join(TAM).join("bin_moi").exists());
        let _ = fs::remove_dir_all(&g);
    }

    /// Dời bản cũ hỏng giữa chừng (một tệp bị khóa không cho đổi tên): các tệp đã dời trả về chỗ cũ (kiểm chéo 24/11/2026).
    #[cfg(windows)]
    #[test]
    fn doi_cu_hong_giua_chung_tra_ban_cu() {
        use std::os::windows::fs::OpenOptionsExt;
        let g = thu_muc("doi_hong");
        for t in ["a.exe", "b.exe", "c.exe"] {
            fs::write(g.join("bin").join(t), t.as_bytes()).unwrap();
        }
        let truoc = noi_dung(&g.join("bin"));
        let khoa = fs::OpenOptions::new()
            .read(true)
            .share_mode(0)
            .open(g.join("bin").join("b.exe"))
            .unwrap();
        goi(&g.join("r.zip"), &[("a.exe", b"moi")]);
        assert!(thay_bin(&g, &g.join("r.zip")).is_err());
        drop(khoa);
        assert_eq!(noi_dung(&g.join("bin")), truoc);
        let _ = fs::remove_dir_all(&g);
    }

    /// Máy thợ đang chạy từ bin/: ghi đè thẳng bị Windows từ chối; thay_bin vẫn đặt được bản mới, tiến trình đang chạy không bị ảnh hưởng,
    /// bản cũ nằm lại _cap_nhat/cu tới khi tiến trình thoát.
    #[cfg(windows)]
    #[test]
    fn exe_dang_chay_khong_bi_ghi_de() {
        let g = thu_muc("dang_chay");
        let exe = g.join("bin").join("banin-tho.exe");
        let he = std::env::var_os("SystemRoot")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(r"C:\Windows"));
        fs::copy(he.join("System32").join("PING.EXE"), &exe).unwrap();
        let mut con = std::process::Command::new(&exe)
            .args(["-n", "30", "127.0.0.1"])
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        std::thread::sleep(std::time::Duration::from_millis(300));
        assert!(fs::write(&exe, b"ghi de").is_err(), "Windows phải chặn ghi đè exe đang chạy");
        goi(&g.join("r.zip"), &[("banin-tho.exe", b"ban moi")]);
        assert_eq!(thay_bin(&g, &g.join("r.zip")).unwrap(), ["banin-tho.exe"]);
        assert_eq!(fs::read(&exe).unwrap(), b"ban moi");
        assert!(con.try_wait().unwrap().is_none(), "tiến trình đang chạy không bị dừng");
        let con_lai: Vec<_> = fs::read_dir(g.join(TAM).join("cu")).unwrap().collect();
        assert_eq!(con_lai.len(), 1, "bản cũ đang chạy nằm lại _cap_nhat/cu");
        let _ = con.kill();
        let _ = con.wait();
        // lần thay sau dọn được bản cũ
        goi(&g.join("r.zip"), &[("banin-tho.exe", b"ban moi 2")]);
        thay_bin(&g, &g.join("r.zip")).unwrap();
        assert!(!g.join(TAM).exists());
        let _ = fs::remove_dir_all(&g);
    }
}
