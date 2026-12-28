// Water-only paths: A* over squares of open water (a quadtree in each 1-degree tile, smallest square 1/1024 degree), with a
// preference for staying off the shore, then pulled straight wherever the straight line stays on water. Every leg is tested exactly.
use crate::land::*;
use std::{collections::{BinaryHeap, HashMap, HashSet}, sync::OnceLock};
pub const R: usize = 1024;
const NX: i64 = 360 * R as i64;
pub const TOL: f64 = 50.0;   // a line may touch land for at most this many meters in a row (the coastline itself is good to about 40 m)

pub struct Nav { pub land: Land, tiles: Vec<OnceLock<Option<Box<[u8]>>>> }
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
struct Sq { x: i32, y: i32, l: u8 }
struct Q(f64, u32);
impl PartialEq for Q { fn eq(&self, o: &Q) -> bool { self.0 == o.0 } } impl Eq for Q {}
impl PartialOrd for Q { fn partial_cmp(&self, o: &Q) -> Option<std::cmp::Ordering> { Some(self.cmp(o)) } }
impl Ord for Q { fn cmp(&self, o: &Q) -> std::cmp::Ordering { o.0.partial_cmp(&self.0).unwrap() } }

impl Nav {
    pub fn new(land: Land) -> Nav { Nav { land, tiles: (0..360 * 180).map(|_| OnceLock::new()).collect() } }
    // level of the open square holding a pixel: 0..10 = log2 of its size, 255 = land
    fn tile(&self, tx: usize, ty: usize) -> Option<&[u8]> { self.tiles[ty * 360 + tx].get_or_init(|| {
        let (a, b) = (self.land.land.raster(tx, ty, R), self.land.lakes.raster(tx, ty, R));
        let mut v = vec![10u8; R * R].into_boxed_slice();
        if a.is_none() && b.is_none() { let p = [tx as f64 - 179.5, ty as f64 - 89.5]; if !self.land.at(p) { return None; } v.fill(255); return Some(v); }
        let base = |l: &Layer| l.at([tx as f64 - 179.5, ty as f64 - 89.5]);
        let (da, db) = (base(&self.land.land), base(&self.land.lakes));
        for i in 0..R * R { let la = a.as_ref().map_or(da, |a| a[i]); let lk = b.as_ref().map_or(db, |b| b[i]); v[i] = if la && !lk { 255 } else { 0 }; }
        let mut s = 1; let mut l = 1u8;
        while s < R { let d = s * 2; for y in (0..R).step_by(d) { for x in (0..R).step_by(d) { let ok = [(0, 0), (s, 0), (0, s), (s, s)].iter().all(|&(i, j)| v[(y + j) * R + x + i] == l - 1); if ok { for j in 0..d { v[(y + j) * R + x..(y + j) * R + x + d].fill(l); } } } } s = d; l += 1; }
        Some(v) }).as_deref() }
    fn lev(&self, x: i64, y: i64) -> u8 { if y < 0 || y >= 180 * R as i64 { return 255; } let x = x.rem_euclid(NX) as usize; let y = y as usize; match self.tile(x / R, y / R) { None => 10, Some(t) => t[(y % R) * R + x % R] } }
    fn sq(&self, x: i64, y: i64) -> Option<Sq> { let l = self.lev(x, y); if l == 255 { return None; } let x = x.rem_euclid(NX); Some(Sq { x: (x >> l << l) as i32, y: (y >> l << l) as i32, l }) }
    fn mid(s: Sq) -> P { let h = (1i64 << s.l) as f64 / 2.0; [(s.x as f64 + h) / R as f64 - 180.0, (s.y as f64 + h) / R as f64 - 90.0] }
    fn px(p: P) -> (i64, i64) { (((wrap(p[0]) + 180.0) * R as f64).floor() as i64, ((p[1] + 90.0) * R as f64).floor() as i64) }
    // open square a fix can sail from: its own, or a near one it reaches without crossing land
    fn anchors(&self, p: P) -> Vec<Sq> { let (x, y) = Self::px(p); if let Some(s) = self.sq(x, y) { if self.ok(&[p, Self::mid(s)]) { return vec![s]; } }
        let mut c: Vec<(f64, Sq)> = vec![]; let mut seen = HashSet::new();
        for j in -9..=9 { for i in -9..=9 { if let Some(s) = self.sq(x + i, y + j) { if s.l <= 4 && seen.insert(s) { c.push((dist(p, Self::mid(s)), s)); } } } }
        c.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap()); c.into_iter().take(60).map(|c| c.1).filter(|&s| self.ok(&[p, Self::mid(s)])).take(3).collect() }
    pub fn ok(&self, p: &[P]) -> bool { self.land.runs(p).max <= TOL }
    // smallest open square along a line (how close it comes to the shore)
    fn room(&self, a: P, b: P) -> u8 { let d = dist(a, b); let dl = wrap(b[0] - a[0]); let n = (d / 400.0).ceil().clamp(1.0, 20000.0) as usize; let mut m = 10; if dl.abs().max((b[1] - a[1]).abs()) < 0.5 { for k in 0..=n { let f = k as f64 / n as f64; let (x, y) = Self::px([a[0] + dl * f, a[1] + f * (b[1] - a[1])]); let l = self.lev(x, y); m = m.min(if l == 255 { 0 } else { l }); if m == 0 { break; } } }
        else { let mut v = vec![a]; dense(a, b, &mut v); for w in v.windows(2) { m = m.min(self.room([wrap(w[0][0]), w[0][1]], [wrap(w[0][0]) + w[1][0] - w[0][0], w[1][1]])); if m == 0 { break; } } } m }
    fn search(&self, a: P, b: P, lim: f64, ban: &HashSet<(Sq, Sq)>) -> Option<Vec<Sq>> {
        const F: [f64; 11] = [2.6, 2.4, 2.1, 1.7, 1.35, 1.15, 1.05, 1.0, 1.0, 1.0, 1.0];
        let (sa, sb) = (self.anchors(a), self.anchors(b)); if sa.is_empty() || sb.is_empty() { return None; } let goal: HashSet<Sq> = sb.into_iter().collect();
        let mut id: HashMap<Sq, u32> = HashMap::new(); let mut n: Vec<(Sq, f64, u32, bool, f64)> = vec![]; let mut h = BinaryHeap::new();   // square, cost, from, closed, meters
        for s in sa { let d = dist(a, Self::mid(s)); id.insert(s, n.len() as u32); h.push(Q(d + dist(Self::mid(s), b), n.len() as u32)); n.push((s, d, u32::MAX, false, d)); }
        let mut pops = 0; let mut nb: Vec<Sq> = vec![];
        while let Some(Q(_, k)) = h.pop() {
            let (s, g, _, cl, len) = n[k as usize]; if cl { continue; } n[k as usize].3 = true; pops += 1; if pops > 600_000 { return None; }
            if goal.contains(&s) { let mut v = vec![s]; let mut k = n[k as usize].2; while k != u32::MAX { v.push(n[k as usize].0); k = n[k as usize].2; } v.reverse(); return Some(v); }
            let z = 1i64 << s.l; let (x, y) = (s.x as i64, s.y as i64); nb.clear();
            for side in 0..4 { let mut t = 0; while t < z { let (i, j) = match side { 0 => (x + z, y + t), 1 => (x - 1, y + t), 2 => (x + t, y + z), _ => (x + t, y - 1) };
                if let Some(q) = self.sq(i, j) { nb.push(q); let e = 1i64 << q.l; t = if side < 2 { q.y as i64 + e - y } else { t + e - (i - (i >> q.l << q.l)) }; } else { t += 1; } } }
            let m = Self::mid(s);
            for &q in &nb { if ban.contains(&(s, q)) { continue; } let mq = Self::mid(q); let d = dist(m, mq); if len + d + dist(mq, b) > lim * 1.35 + 5000.0 { continue; }
                let c = g + d * (F[s.l as usize] + F[q.l as usize]) / 2.0;
                let i = *id.entry(q).or_insert_with(|| { n.push((q, f64::INFINITY, u32::MAX, false, 0.0)); n.len() as u32 - 1 });
                let o = &mut n[i as usize]; if !o.3 && c < o.1 { o.1 = c; o.2 = k; o.4 = len + d; h.push(Q(c + dist(mq, b), i)); } }
        }
        None }
    // points between a and b (both left out) of a water-only path no longer than lim meters
    pub fn path(&self, a: P, b: P, lim: f64) -> Option<Vec<P>> {
        let mut ban = HashSet::new();
        for _ in 0..80 {
            let v = self.search(a, b, lim, &ban)?; let mut bad = false;
            for w in v.windows(2) { if !self.ok(&[Self::mid(w[0]), Self::mid(w[1])]) { ban.insert((w[0], w[1])); ban.insert((w[1], w[0])); bad = true; } }
            if bad { continue; }
            let mut p = vec![a]; p.extend(v.iter().map(|&s| Self::mid(s))); p.push(b); let mut lv = vec![0u8; p.len()]; for (i, s) in v.iter().enumerate() { lv[i + 1] = s.l; }
            let q = self.pull(&p, &lv); let q = self.pull(&q, &vec![0; q.len()]);
            if self.ok(&q) { return Some(q[1..q.len() - 1].to_vec()); }
            if self.ok(&p) { return Some(p[1..p.len() - 1].to_vec()); } return None;
        }
        None }
    fn pull(&self, p: &[P], _lv: &[u8]) -> Vec<P> {   // skip points while the shortcut is on water and no closer to the shore than the path it replaces (within reason)
        let legs: Vec<u8> = p.windows(2).map(|w| self.room(w[0], w[1])).collect(); let mut o = vec![p[0]]; let mut i = 0; let n = p.len();
        let can = |i: usize, k: usize| -> bool { if k == i + 1 { return true; } let need = legs[i..k].iter().min().copied().unwrap().min(3); (need == 0 || self.room(p[i], p[k]) >= need) && self.ok(&[p[i], p[k]]) };
        while i < n - 1 { let mut k = i + 1; let mut st = 1; loop { let t = (k + st).min(n - 1); if t > k && can(i, t) { k = t; st *= 2; if k == n - 1 { break; } } else if st > 1 { st /= 2; } else { break; } } if k < n - 1 && can(i, n - 1) { k = n - 1; } o.push(p[k]); i = k; }
        o }
}
pub fn length(p: &[P]) -> f64 { p.windows(2).map(|w| dist(w[0], w[1])).sum() }
pub fn bearing(a: P, b: P) -> f64 { let (p, q, d) = (a[1] * RAD, b[1] * RAD, (b[0] - a[0]) * RAD); (d.sin() * q.cos()).atan2(p.cos() * q.sin() - p.sin() * q.cos() * d.cos()) / RAD }
pub fn turn(a: P, b: P, c: P) -> f64 { let mut d = bearing(b, c) - bearing(a, b); while d > 180.0 { d -= 360.0; } while d < -180.0 { d += 360.0; } d.abs() }
