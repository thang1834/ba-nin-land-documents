//! Lệnh của ống: từng phép tính (cho `kiem_phep.py`) và cả chuỗi (cho `so_sanh.py`).

use std::sync::OnceLock;
use std::sync::atomic::{AtomicUsize, Ordering};

use anyhow::{Context, Result, bail};
use serde_json::{Value, json};

use crate::Lenh;
use crate::anh::{self, M8, MF, Mat, Noi, Vien};
use crate::da_giac::{self, D2, Tu};
use crate::mat_na::{self, Bit, DiemN};
use crate::{giay, grabcut, hinh, lam_ro, lsd, pil, qr, the};

fn f32_tu(b: &[u8]) -> Vec<f32> {
    b.as_chunks::<4>().0.iter().map(|v| f32::from_le_bytes(*v)).collect()
}

fn f32_ra(v: &[f32]) -> Vec<u8> {
    v.iter().flat_map(|x| x.to_le_bytes()).collect()
}

fn diem(so: &[f64]) -> Vec<DiemN> {
    so.as_chunks::<2>().0.iter().map(|p| (p[0] as i32, p[1] as i32)).collect()
}

fn bon(so: &[f64]) -> Result<Tu> {
    if so.len() < 8 {
        bail!("cần 8 số");
    }
    Ok([0, 1, 2, 3].map(|i| [so[2 * i], so[2 * i + 1]]))
}

fn tra8(a: M8) -> (Value, Vec<u8>) {
    (json!({"w": a.w, "h": a.h, "c": a.c, "kieu": "u8"}), a.d)
}

fn traf(a: &MF) -> (Value, Vec<u8>) {
    (json!({"w": a.w, "h": a.h, "c": a.c, "kieu": "f4"}), f32_ra(&a.d))
}

/// Ma trận 3×3 nguồn → đích từ hai bộ bốn góc.
pub fn ma_tran(nguon: &Tu, dich: &Tu) -> Option<[f64; 9]> {
    let f = |q: &Tu| q.map(|p: D2| (p[0] as f32, p[1] as f32));
    hinh::ma_tran_phoi_canh(&f(nguon), &f(dich))
}

pub fn chay(l: &Lenh, mut mang: Vec<Vec<u8>>) -> Result<(Value, Vec<u8>)> {
    let so = &l.so;
    let s = |i: usize| so.get(i).copied().unwrap_or(0.0);
    let u = |i: usize| s(i) as usize;
    let mut a8 = || Mat {
        w: l.w,
        h: l.h,
        c: l.c,
        d: std::mem::take(&mut mang[0]),
    };
    Ok(match l.lenh.as_str() {
        "xam" => tra8(anh::xam(&a8())),
        "lab" => traf(&anh::lab(&a8())),
        "sv" => {
            let a = a8();
            let d =
                a.d.as_chunks::<3>()
                    .0
                    .iter()
                    .flat_map(|p| {
                        let (s, v) = anh::sv(p);
                        [s, v]
                    })
                    .collect();
            tra8(Mat { c: 2, d, ..a })
        }
        "gauss" => tra8(anh::gauss(&a8(), u(0), s(1))),
        "gauss_sigma" => tra8(anh::gauss_sigma(&a8(), s(0))),
        "resize_area" => tra8(anh::resize_area(&a8(), u(0), u(1), so.get(2).copied())),
        "resize_gan" => tra8(anh::resize_gan(&a8(), u(0), u(1))),
        "resize_chinh_xac" => tra8(anh::resize_chinh_xac(&a8(), s(0))),
        "resize_bac_ba" => tra8(anh::resize_bac_ba(&a8(), s(0))),
        "resize_f32" | "blur_lap" | "blur_guong" => {
            let a = MF {
                w: l.w,
                h: l.h,
                c: 1,
                d: f32_tu(&mang[0]),
            };
            traf(&match l.lenh.as_str() {
                "resize_f32" => anh::resize_f32(&a, u(0), u(1)),
                "blur_lap" => anh::blur_f32(&a, u(0), Vien::Lap),
                _ => anh::blur_f32(&a, u(0), Vien::Guong),
            })
        }
        "laplacian" => traf(&anh::laplacian(&a8())),
        "warp" => {
            let m = ma_tran(&bon(so)?, &bon(&so[8..])?).context("ma trận suy biến")?;
            let noi = if s(18) > 0.0 { Noi::BacBaLap } else { Noi::TuyenTinhDen };
            tra8(anh::warp(&a8(), &m, u(16), u(17), noi).context("không nghịch đảo được")?)
        }
        "remap" => {
            let a = MF {
                w: l.w,
                h: l.h,
                c: 3,
                d: f32_tu(&mang[0]),
            };
            let (x, y) = (f32_tu(&mang[1]), f32_tu(&mang[2]));
            let d: Vec<f32> = x.iter().zip(&y).flat_map(|(x, y)| anh::lay_tuyen_tinh(&a, *x, *y)).collect();
            traf(&Mat { w: x.len(), h: 1, c: 3, d })
        }
        "otsu" => (json!({"v": mat_na::otsu(&a8().d)}), vec![]),
        "canny" => tra8(mat_na::canny(&a8(), s(0) as i32, s(1) as i32)),
        "hinh_thai" => {
            let m = Bit::tu_u8(&a8());
            let nhan = if s(1) > 0.0 {
                mat_na::nhan_elip(u(0))
            } else {
                mat_na::nhan_chu_nhat(u(0), if s(3) > 0.0 { u(3) } else { u(0) })
            };
            tra8(
                match u(2) {
                    0 => m.gian(&nhan),
                    1 => m.co(&nhan),
                    2 => m.mo(&nhan),
                    _ => m.dong(&nhan),
                }
                .ra_u8(),
            )
        }
        "nguong_tb" => tra8(mat_na::nguong_tb(&a8(), u(0), s(1) as i32, s(2) > 0.0).ra_u8()),
        "nguong_gauss" => tra8(mat_na::nguong_gauss(&a8(), u(0), s(1) as i32)),
        "vien" => (json!({"v": mat_na::vien_ngoai(&a8())}), vec![]),
        "vung" => (json!({"v": mat_na::vung_lien(&a8())}), vec![]),
        "xap_xi" => (json!({"v": da_giac::xap_xi(&diem(&so[1..]), s(0))}), vec![]),
        "da_giac" => {
            let p = diem(so);
            let f = da_giac::ra_f64(&p);
            let hcn = hinh::min_area_rect(&p).context("rỗng")?;
            let v = json!({"dt": da_giac::dien_tich(&f), "cv": da_giac::chu_vi(&p), "tinh_loi": da_giac::loi(&f), "bao": hinh::bao_loi(&p),
                "goc": hinh::bon_goc(&hcn), "co": [hcn.w, hcn.h]});
            (v, vec![])
        }
        "giao" => (json!({"v": da_giac::giao_loi(&bon(so)?, &bon(&so[8..])?)}), vec![]),
        "lsd" => {
            let d = lsd::do_doan(&a8());
            (json!({"so": d.len()}), f32_ra(d.as_flattened()))
        }
        "grabcut" => {
            let a = a8();
            let mut m = std::mem::take(&mut mang[1]);
            let ok = grabcut::grab_cut(&a, &mut m, u(0), u(1) as u64);
            (json!({"ok": ok, "w": a.w, "h": a.h, "c": 1, "kieu": "u8"}), m)
        }
        "pil_resize" => {
            let loc = if s(2) > 0.0 { pil::Loc::Lanczos } else { pil::Loc::Bicubic };
            tra8(pil::resize(&a8(), u(0), u(1), loc))
        }
        "pil_thumbnail" => tra8(pil::thumbnail(&a8(), u(0))),
        "pil_nan" => tra8(pil::nan(&a8(), &bon(so)?).context("vùng chọn quá hẹp")?),
        "pil_xam" => tra8(pil::xam_l(&a8())),
        "do_anh" => (json!({"v": pil::do_anh(&a8())}), vec![]),
        "mo" => tra8(pil::mo(&mang[0])?),
        "mo_jd" => tra8(pil::mo_jpeg_decoder(&mang[0])?),
        "jpeg" => (json!({}), pil::jpeg(&a8(), u(0) as u8)?),
        "lam_ro" => tra8(lam_ro::lam_ro(&a8())),
        "goc_the" | "tim_the" | "tim_gcn" | "goc_gt" | "goc_gcn" | "kin_khung" | "xoay_the" | "qr" | "vi_tri_qr" => {
            (viec(&l.lenh, &a8()), vec![])
        }
        // mỗi mảng một ảnh JPEG: giải nén rồi làm `viec` bằng `luong` luồng, trả kết quả theo thứ tự
        "loat" => {
            let ke = AtomicUsize::new(0);
            let ra: Vec<OnceLock<Value>> = mang.iter().map(|_| OnceLock::new()).collect();
            std::thread::scope(|sc| {
                for _ in 0..l.luong.max(1) {
                    sc.spawn(|| {
                        loop {
                            let i = ke.fetch_add(1, Ordering::Relaxed);
                            let (Some(b), Some(o)) = (mang.get(i), ra.get(i)) else {
                                return;
                            };
                            let _ = o.set(match pil::mo(b) {
                                Ok(a) => viec(&l.viec, &pil::dao_kenh(a)),
                                Err(e) => json!({"loi_anh": e.to_string()}),
                            });
                        }
                    });
                }
            });
            (json!({"v": ra.into_iter().map(OnceLock::into_inner).collect::<Vec<_>>()}), vec![])
        }
        _ => bail!("không có lệnh {}", l.lenh),
    })
}

/// Một việc trên một ảnh BGR.
fn viec(ten: &str, a: &M8) -> Value {
    match ten {
        "goc_the" => json!({"v": the::goc_the(a)}),
        "tim_the" => the::tim_the(a).map_or(json!({"v": null}), |t| json!({"v": t.goc, "bam": t.bam})),
        "tim_gcn" => json!({"v": giay::tim_gcn(a)}),
        "goc_gt" => json!({"v": giay::goc_tu_do(a, true)}),
        "goc_gcn" => json!({"v": giay::goc_tu_do(a, false)}),
        "kin_khung" => json!({"v": giay::the_kin_khung(a)}),
        "xoay_the" => json!({"v": the::xoay_the(a)}),
        // nội dung QR chỉ để bên gọi so bằng băm, không in ra
        "qr" => json!({"v": qr::doc_qr(a)}),
        "vi_tri_qr" => json!({"v": qr::vi_tri(&anh::xam(a))}),
        "lam_ro" => json!({"v": lam_ro::lam_ro(a).d.len()}),
        _ => json!({"loi_anh": "không có việc này"}),
    }
}
