// The land drawn by the viewer (coastline rings minus lakes) with exact tests: is a point on land, and how long are the
// stretches of a line that lie on land. Edges are kept in 0.1 degree buckets; each bucket knows whether its reference point is inside.
use std::fs;
pub const BW: usize = 3600;
pub const BH: usize = 1800;
const RX: f64 = 0.05123457;
const RY: f64 = 0.05234568;
pub const RAD: f64 = std::f64::consts::PI / 180.0;
pub type P = [f64; 2]; // lon, lat

pub struct Layer { e: Vec<[f64; 4]>, st: Vec<u32>, ix: Vec<u32>, inside: Vec<bool>, all: Vec<[f64; 4]> }

fn side(a: P, b: P, p: P) -> bool { (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) > 0.0 }

impl Layer {
    pub fn load(path: &str) -> Layer {
        let b = fs::read(path).unwrap(); let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap()) as usize; let f = |o: usize| f64::from_le_bytes(b[o..o + 8].try_into().unwrap());
        let n = u(0); let mut o = 4; let (mut all, mut e) = (vec![], vec![]);
        for _ in 0..n {
            let m = u(o); let sub = u(o + 4) as f64; o += 8;
            for k in 0..m { let k2 = (k + 1) % m; let g = [f(o + 16 * k), f(o + 16 * k + 8), f(o + 16 * k2), f(o + 16 * k2 + 8)]; all.push(g);
                let on = |v: f64| { let q = v / sub; (q - q.round()).abs() < 1e-7 };
                let cut = sub > 0.0 && ((g[0] == g[2] && on(g[0] + 180.0)) || (g[1] == g[3] && on(g[1] + 90.0)) || (g[1] < -84.9 && g[3] < -84.9));
                if !cut { e.push(g); } }
            o += 16 * m;
        }
        let bx = |v: f64| (((v + 180.0) * 10.0) as isize).clamp(0, BW as isize - 1) as usize; let by = |v: f64| (((v + 90.0) * 10.0) as isize).clamp(0, BH as isize - 1) as usize;
        let mut st = vec![0u32; BW * BH + 1]; let eps = 1e-9;
        let each = |g: &[f64; 4], h: &mut dyn FnMut(usize)| { for j in by(g[1].min(g[3]) - eps)..=by(g[1].max(g[3]) + eps) { for i in bx(g[0].min(g[2]) - eps)..=bx(g[0].max(g[2]) + eps) { h(j * BW + i); } } };
        for g in &e { each(g, &mut |c| st[c + 1] += 1); }
        for c in 0..BW * BH { st[c + 1] += st[c]; }
        let mut at = st.clone(); let mut ix = vec![0u32; st[BW * BH] as usize];
        for (k, g) in e.iter().enumerate() { each(g, &mut |c| { ix[at[c] as usize] = k as u32; at[c] += 1; }); }
        let mut l = Layer { e, st, ix, inside: vec![], all };
        l.inside = l.scan(BW, BH, 0.1, RX, RY, 1); l
    }
    // inside/outside at the points (-180 + i*s + rx, -90 + j*s + ry), by scanning each row through all ring edges
    pub fn scan(&self, w: usize, h: usize, s: f64, rx: f64, ry: f64, thr: usize) -> Vec<bool> {
        let mut rows: Vec<Vec<u32>> = vec![vec![]; h];
        for (k, g) in self.all.iter().enumerate() { let (a, b) = (g[1].min(g[3]), g[1].max(g[3])); if a == b { continue; }
            let j0 = (((a + 90.0 - ry) / s).floor() as isize).max(0) as usize; let j1 = (((b + 90.0 - ry) / s).ceil() as isize).min(h as isize - 1); let mut j = j0; while (j as isize) <= j1 { rows[j].push(k as u32); j += 1; } }
        let mut out = vec![false; w * h]; let per = h.div_ceil(thr);
        std::thread::scope(|sc| { for (t, ch) in out.chunks_mut(per * w).enumerate() { let rows = &rows; sc.spawn(move || { let mut xs: Vec<f64> = vec![];
            for (r, row) in ch.chunks_mut(w).enumerate() { let j = t * per + r; let y = -90.0 + j as f64 * s + ry; xs.clear();
                for &k in &rows[j] { let g = self.all[k as usize]; if (g[1] > y) != (g[3] > y) { xs.push(g[0] + (y - g[1]) / (g[3] - g[1]) * (g[2] - g[0])); } }
                xs.sort_by(|a, b| a.partial_cmp(b).unwrap());
                for c in xs.chunks_exact(2) { let a = ((c[0] + 180.0 - rx) / s).ceil().max(0.0) as usize; let b = ((c[1] + 180.0 - rx) / s).ceil().max(0.0) as usize; for v in &mut row[a.min(w)..b.min(w)] { *v = true; } } } }); } });
        out
    }
    // land or not at the pixel centers of a 1-degree tile; None if no coast runs through it
    pub fn raster(&self, tx: usize, ty: usize, r: usize) -> Option<Vec<bool>> {
        let mut ks: Vec<u32> = vec![]; for j in ty * 10..ty * 10 + 10 { let c = j * BW + tx * 10; ks.extend_from_slice(&self.ix[self.st[c] as usize..self.st[c + 10] as usize]); }
        if ks.is_empty() { return None; } ks.sort_unstable(); ks.dedup(); let (x0, y0) = (tx as f64 - 180.0, ty as f64 - 90.0); let q = r as f64; const E: f64 = 1.234e-7;
        let mut rows: Vec<Vec<f64>> = vec![vec![]; r];
        for &k in &ks { let g = &self.e[k as usize]; let (a, b) = (g[1].min(g[3]), g[1].max(g[3])); let j0 = (((a - y0) * q - 0.5).floor()).max(0.0) as usize; let j1 = ((b - y0) * q - 0.5).ceil();
            let mut j = j0; while j < r && j as f64 <= j1 { let y = y0 + (j as f64 + 0.5) / q + E; if (g[1] > y) != (g[3] > y) { rows[j].push(g[0] + (y - g[1]) / (g[3] - g[1]) * (g[2] - g[0])); } j += 1; } }
        let mut v = vec![false; r * r];
        for (j, xs) in rows.iter_mut().enumerate() { xs.sort_by(|a, b| a.partial_cmp(b).unwrap()); let y = y0 + (j as f64 + 0.5) / q + E; let mut s = self.at([x0 + 0.5 / q + E, y]); let mut i = 0; while i < xs.len() && xs[i] <= x0 + 0.5 / q + E { i += 1; }
            for p in 0..r { let x = x0 + (p as f64 + 0.5) / q + E; while i < xs.len() && xs[i] <= x { s = !s; i += 1; } v[j * r + p] = s; } }
        Some(v) }
    pub fn at(&self, p: P) -> bool {
        let i = (((p[0] + 180.0) * 10.0) as usize).min(BW - 1); let j = (((p[1] + 90.0) * 10.0).max(0.0) as usize).min(BH - 1); let c = j * BW + i;
        let r = [-180.0 + i as f64 * 0.1 + RX, -90.0 + j as f64 * 0.1 + RY]; let mut s = self.inside[c];
        for &k in &self.ix[self.st[c] as usize..self.st[c + 1] as usize] { let g = &self.e[k as usize]; let (a, b) = ([g[0], g[1]], [g[2], g[3]]); if side(p, r, a) != side(p, r, b) && side(a, b, p) != side(a, b, r) { s = !s; } }
        s
    }
    fn cuts(&self, a: P, b: P, out: &mut Vec<f64>) {   // where the short line a-b meets the coast, as fractions
        let (x0, x1, y0, y1) = (a[0].min(b[0]), a[0].max(b[0]), a[1].min(b[1]), a[1].max(b[1]));
        let ci = |v: f64, o: f64, m: usize| (((v + o) * 10.0).max(0.0) as usize).min(m - 1);
        for j in ci(y0, 90.0, BH)..=ci(y1, 90.0, BH) { for i in ci(x0, 180.0, BW)..=ci(x1, 180.0, BW) { let c = j * BW + i;
            for &k in &self.ix[self.st[c] as usize..self.st[c + 1] as usize] { let g = &self.e[k as usize];
                if g[0].max(g[2]) < x0 || g[0].min(g[2]) > x1 || g[1].max(g[3]) < y0 || g[1].min(g[3]) > y1 { continue; }
                let (dx, dy, ex, ey) = (b[0] - a[0], b[1] - a[1], g[2] - g[0], g[3] - g[1]); let d = dx * ey - dy * ex; if d == 0.0 { continue; }
                let (qx, qy) = (g[0] - a[0], g[1] - a[1]); let t = (qx * ey - qy * ex) / d; let u = (qx * dy - qy * dx) / d;
                if (0.0..=1.0).contains(&t) && (-1e-12..=1.0 + 1e-12).contains(&u) { out.push(t); } } } }
    }
}

pub struct Land { pub land: Layer, pub lakes: Layer, pub canals: Vec<Vec<P>> }
#[derive(Default, Clone, Copy, Debug)]
pub struct Runs { pub max: f64, pub total: f64, pub first: f64, pub last: f64, pub len: f64, pub inner: f64 }

pub fn wrap(x: f64) -> f64 { let mut v = x; while v >= 180.0 { v -= 360.0; } while v < -180.0 { v += 360.0; } v }
pub fn dist(a: P, b: P) -> f64 { let (p, q) = (a[1] * RAD, b[1] * RAD); let h = ((q - p) / 2.0).sin().powi(2) + p.cos() * q.cos() * (((b[0] - a[0]) * RAD) / 2.0).sin().powi(2); 2.0 * 6371000.0 * h.sqrt().min(1.0).asin() }
// the viewer's own path between two points: straight in lon/lat when both differences are < 0.5 degree, else the great circle, in steps
pub fn dense(a: P, b: P, out: &mut Vec<P>) {
    let dl = wrap(b[0] - a[0]); let m = dl.abs().max((b[1] - a[1]).abs());
    if m < 0.5 { let n = if m > 0.25 { 2 } else { 1 }; for k in 1..=n { let f = k as f64 / n as f64; out.push([a[0] + dl * f, a[1] + (b[1] - a[1]) * f]); } return; }
    let v = |p: P| { let (o, l) = (p[0] * RAD, p[1] * RAD); [l.cos() * o.cos(), l.cos() * o.sin(), l.sin()] }; let (u, w) = (v(a), v(b));
    let om = (u[0] * w[0] + u[1] * w[1] + u[2] * w[2]).clamp(-1.0, 1.0).acos(); if om < 1e-9 { out.push(b); return; }
    let n = ((om / RAD).max(m.min(90.0)) / 0.25).ceil().max(1.0) as usize; let s = om.sin(); let mut px = a[0];
    for k in 1..=n { let f = k as f64 / n as f64; let (p, q) = (((1.0 - f) * om).sin() / s, (f * om).sin() / s); let r = [p * u[0] + q * w[0], p * u[1] + q * w[1], p * u[2] + q * w[2]];
        let lo = r[1].atan2(r[0]) / RAD; px += wrap(lo - px); out.push([px, r[2].atan2(r[0].hypot(r[1])) / RAD]); }
}

impl Land {
    pub fn load(dir: &str) -> Land { Land { land: Layer::load(&format!("{dir}/land.bin")), lakes: Layer::load(&format!("{dir}/lakes.bin")), canals: vec![] } }
    pub fn at(&self, p: P) -> bool { let p = [wrap(p[0]), p[1]]; self.land.at(p) && !self.lakes.at(p) }
    pub fn runs(&self, pts: &[P]) -> Runs {   // stretches of a line on land, in meters; first/last: the ones touching its ends; inner: longest of the rest
        let mut path = vec![pts[0]]; for w in pts.windows(2) { let l = *path.last().unwrap(); let b = [l[0] + wrap(w[1][0] - l[0]), w[1][1]]; dense(l, b, &mut path); }
        let mut r = Runs::default(); let (mut cur, mut open) = (0.0, true); let mut ts = vec![];
        for w in path.windows(2) {
            let (a, b) = (w[0], w[1]); let (mut segs, mut n) = ([(a, b); 2], 1);
            for m in [-540.0f64, -180.0, 180.0, 540.0] { if (a[0] - m) * (b[0] - m) < 0.0 { let f = (m - a[0]) / (b[0] - a[0]); let y = a[1] + f * (b[1] - a[1]); segs = [(a, [m, y]), ([m, y], b)]; n = 2; } }
            for &(a, b) in &segs[..n] {
                let sh = wrap((a[0] + b[0]) / 2.0) - (a[0] + b[0]) / 2.0; let (a, b) = ([a[0] + sh, a[1]], [b[0] + sh, b[1]]); let d = dist(a, b); r.len += d;
                ts.clear(); ts.push(0.0); self.land.cuts(a, b, &mut ts); self.lakes.cuts(a, b, &mut ts); ts.push(1.0); ts.sort_by(|x, y| x.partial_cmp(y).unwrap());
                for t in ts.windows(2) { let l = (t[1] - t[0]) * d; if l < 0.01 && ts.len() > 2 { continue; } let f = (t[0] + t[1]) / 2.0;
                    if self.at([a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])]) { cur += l; r.total += l; }
                    else { if open { r.first = cur; open = false; } else { r.inner = r.inner.max(cur); } r.max = r.max.max(cur); cur = 0.0; } }
            }
        }
        r.max = r.max.max(cur); r.last = cur; if open { r.first = cur; } r
    }
}
