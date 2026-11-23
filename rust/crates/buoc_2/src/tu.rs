//! Dict của Python: giữ thứ tự chèn, gán lại khóa đã có thì giữ vị trí cũ. Dict nhỏ (một dòng sổ ~30 cột) tìm tuần tự; quá
//! [`NGUONG`] khóa mới dựng bảng băm.

use std::collections::HashMap;

const NGUONG: usize = 48;

#[derive(Debug, Clone, PartialEq)]
pub struct Tu<V> {
    cap: Vec<(String, V)>,
    /// băm FNV-1a của từng khóa (cùng thứ tự với `cap`): tìm tuần tự so số trước khi so chữ
    bam: Vec<u64>,
    vi_tri: Option<HashMap<String, usize>>,
}

fn bam(k: &str) -> u64 {
    k.bytes()
        .fold(0xcbf2_9ce4_8422_2325, |h, b| (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3))
}

impl<V> Default for Tu<V> {
    fn default() -> Self {
        Tu {
            cap: Vec::new(),
            bam: Vec::new(),
            vi_tri: None,
        }
    }
}

impl<V> Tu<V> {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn with_capacity(n: usize) -> Self {
        if n > NGUONG {
            Tu {
                cap: Vec::with_capacity(n),
                bam: Vec::new(),
                vi_tri: Some(HashMap::with_capacity(n)),
            }
        } else {
            Tu {
                cap: Vec::with_capacity(n),
                bam: Vec::with_capacity(n),
                vi_tri: None,
            }
        }
    }

    fn tim(&self, k: &str) -> Option<usize> {
        match &self.vi_tri {
            Some(m) => m.get(k).copied(),
            None => {
                let h = bam(k);
                self.bam.iter().zip(&self.cap).position(|(b, x)| *b == h && x.0 == k)
            }
        }
    }

    pub fn dat(&mut self, k: String, v: V) {
        if let Some(i) = self.tim(&k) {
            if let Some(x) = self.cap.get_mut(i) {
                x.1 = v;
            }
            return;
        }
        if let Some(m) = &mut self.vi_tri {
            m.insert(k.clone(), self.cap.len());
        } else if self.cap.len() >= NGUONG {
            let mut m: HashMap<String, usize> = self.cap.iter().enumerate().map(|(i, x)| (x.0.clone(), i)).collect();
            m.insert(k.clone(), self.cap.len());
            self.vi_tri = Some(m);
            self.bam = Vec::new();
        }
        if self.vi_tri.is_none() {
            self.bam.push(bam(&k));
        }
        self.cap.push((k, v));
    }

    pub fn lay(&self, k: &str) -> Option<&V> {
        self.tim(k).and_then(|i| self.cap.get(i)).map(|x| &x.1)
    }

    pub fn lay_mut(&mut self, k: &str) -> Option<&mut V> {
        match self.tim(k) {
            Some(i) => self.cap.get_mut(i).map(|x| &mut x.1),
            None => None,
        }
    }

    pub fn co(&self, k: &str) -> bool {
        self.tim(k).is_some()
    }

    /// `d.setdefault(k, mac_dinh())` rồi sửa giá trị.
    pub fn sua(&mut self, k: &str, mac_dinh: impl FnOnce() -> V, f: impl FnOnce(&mut V)) {
        if !self.co(k) {
            self.dat(k.to_string(), mac_dinh());
        }
        if let Some(v) = self.lay_mut(k) {
            f(v);
        }
    }

    pub fn iter(&self) -> impl Iterator<Item = (&String, &V)> {
        self.cap.iter().map(|x| (&x.0, &x.1))
    }

    pub fn keys(&self) -> impl Iterator<Item = &String> {
        self.cap.iter().map(|x| &x.0)
    }

    pub fn len(&self) -> usize {
        self.cap.len()
    }

    pub fn is_empty(&self) -> bool {
        self.cap.is_empty()
    }
}

impl<V> FromIterator<(String, V)> for Tu<V> {
    fn from_iter<T: IntoIterator<Item = (String, V)>>(iter: T) -> Self {
        let iter = iter.into_iter();
        let mut t = Tu::with_capacity(iter.size_hint().0);
        for (k, v) in iter {
            t.dat(k, v);
        }
        t
    }
}

#[cfg(test)]
mod tests {
    use super::Tu;

    #[test]
    fn nhu_dict() {
        let mut t: Tu<i32> = Tu::new();
        for i in 0..100 {
            t.dat(format!("k{}", i % 60), i);
        }
        assert_eq!(t.len(), 60);
        assert_eq!(t.lay("k5"), Some(&65));
        assert_eq!(t.keys().next().map(String::as_str), Some("k0"));
        t.sua("moi", || 1, |v| *v += 1);
        assert_eq!(t.lay("moi"), Some(&2));
    }
}
