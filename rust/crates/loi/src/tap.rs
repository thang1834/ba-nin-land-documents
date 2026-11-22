//! Thứ tự duyệt `set` của CPython cho khóa (int, int) — chỉ để `hinh_hoc::dung_da_giac` xếp các cạnh cùng góc y như bản Python.
//!
//! Trong bộ ca của bản đồ thật có đỉnh mang hai cạnh trùng hướng; `sorted` của Python ổn định nên giữ thứ tự duyệt của set, tức thứ tự băm.
//! Băm số nguyên và tuple của CPython không ngẫu nhiên (3.8 tới 3.13 như nhau) nên thứ tự này tái lập được. Khi bản Python bỏ đi thì thay
//! bằng thứ tự chèn và bỏ file này.

const P1: u64 = 11_400_714_785_074_694_791;
const P2: u64 = 14_029_467_366_897_019_727;
const P5: u64 = 2_870_177_450_012_600_261;

/// `hash(x)` của int
fn bam_so(x: i64) -> u64 {
    let du = x.unsigned_abs() % ((1 << 61) - 1);
    match (x < 0, du) {
        (true, 1) => u64::MAX - 1, // -1 báo lỗi trong CPython nên hash(-1) = -2
        (true, d) => d.wrapping_neg(),
        (false, d) => d,
    }
}

/// `hash((a, b))`
fn bam_cap((a, b): (i64, i64)) -> u64 {
    let mut acc = P5;
    for x in [a, b] {
        acc = acc.wrapping_add(bam_so(x).wrapping_mul(P2)).rotate_left(31).wrapping_mul(P1);
    }
    acc = acc.wrapping_add(2 ^ (P5 ^ 3_527_539));
    if acc == u64::MAX { 1_546_275_796 } else { acc }
}

const DO_LIEN: usize = 9;

/// Ô đầu tiên còn trống theo cách dò của set.
fn o_trong(bang: &[Option<(u64, usize)>], bam: u64) -> usize {
    let mat_na = bang.len() - 1;
    let vi_tri = |x: u64| usize::try_from(x & mat_na as u64).unwrap_or(0);
    let (mut i, mut xao) = (vi_tri(bam), bam);
    loop {
        let den = if i + DO_LIEN <= mat_na { i + DO_LIEN } else { i };
        if let Some(j) = (i..=den).find(|&j| bang.get(j).is_some_and(Option::is_none)) {
            return j;
        }
        xao >>= 5;
        i = vi_tri((i as u64).wrapping_mul(5).wrapping_add(1).wrapping_add(xao));
    }
}

/// Thứ tự duyệt của set sau khi lần lượt thêm các khóa khác nhau: trả các vị trí trong `khoa`.
pub fn thu_tu_duyet(khoa: &[(i64, i64)]) -> Vec<usize> {
    let mut bang: Vec<Option<(u64, usize)>> = vec![None; 8];
    for (i, &k) in khoa.iter().enumerate() {
        let bam = bam_cap(k);
        let o = o_trong(&bang, bam);
        bang[o] = Some((bam, i));
        let so = i + 1;
        if so * 5 >= (bang.len() - 1) * 3 {
            let can = if so > 50_000 { so * 2 } else { so * 4 };
            let mut co = 8;
            while co <= can {
                co *= 2;
            }
            let cu = std::mem::replace(&mut bang, vec![None; co]);
            for e in cu.into_iter().flatten() {
                let o = o_trong(&bang, e.0);
                bang[o] = Some(e);
            }
        }
    }
    bang.into_iter().flatten().map(|(_, i)| i).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bam_nhu_cpython() {
        // trên CPython 3.13
        assert_eq!(bam_cap((1, 2)) as i64, -3550055125485641917);
        assert_eq!(bam_cap((0, 0)) as i64, -8458139203682520985);
        assert_eq!(bam_cap((-1, 0)) as i64, 2575514064802888272);
        assert_eq!(bam_cap((-5, 1_000_000_000_000)) as i64, -2964700355519019223);
    }
}
