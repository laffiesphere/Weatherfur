//! Two-layer quasi-geostrophic model, about the simplest model that grows
//! frontal waves. A baroclinic zone, the polar front with its jet, is held
//! across the middle of the domain; small waves on it grow by baroclinic
//! instability into lows and highs. Only the perturbation PV q' is stepped:
//!
//!   dq'_i/dt + J(psi'_i, q'_i) + U_i dq'_i/dx + dQ_i/dy dpsi'_i/dx = forcing
//!   q'_1 = lap psi'_1 + F (psi'_2 - psi'_1)      layer 1: upper troposphere
//!   q'_2 = lap psi'_2 + F (psi'_1 - psi'_2)      layer 2: lower, ~ surface
//!
//! Perturbations are periodic in x and y, with sponges at the north and south
//! edges so nothing wraps around there. Forcing is Ekman drag on the lower
//! layer, Newtonian relaxation of the temperature (psi_1 - psi_2) and a del^4
//! hyperviscosity. PV is inverted with FFTs, the Jacobian is Arakawa's and
//! time stepping is third-order Adams-Bashforth. Units are SI throughout.
//!
//! Two ways to start: a westerly regime (the full jet with small waves on it)
//! or an omega block over Germany. The block can't hold itself up in a model
//! this simple, so that start also nudges the PV around Germany toward the
//! block for three and a half days, and begins with a weaker jet that comes
//! back over a couple of days. Then the block breaks down and the westerlies
//! take over.
//!
//! Built for the browser with `cargo build --release --target
//! wasm32-unknown-unknown`; the qg_* functions at the bottom are the interface.

use std::f64::consts::PI;

const NX: usize = 128;
const NY: usize = 64;
const N: usize = NX * NY;
const D: f64 = 62.5e3; // grid spacing (m): 8000 x 4000 km
const D2: f64 = D * D;
const LON0: f64 = -30.0; // the domain on the map, equirectangular, true at 50°N
const LON1: f64 = 82.0;
const LAT0: f64 = 32.0;
const LAT1: f64 = 68.0;

const F0: f64 = 1.12e-4; // Coriolis parameter and its gradient at 50°N
const BETA: f64 = 1.5e-11;
const LD: f64 = 300e3; // Rossby radius of the baroclinic mode
const F: f64 = 1.0 / (2.0 * LD * LD);
const JET: f64 = 700e3; // jet: sech² half-width (m), peak winds (m/s)
const UTOP: f64 = 40.0;
const UBOT: f64 = 5.0;
const DT: f64 = 450.0; // time step (s), CFL-limited by the upper jet
const DRAG: f64 = 1.0 / (1.5 * 86400.0);
const RELAX: f64 = 1.0 / (8.0 * 86400.0);
const NU4: f64 = 1.5e13;
const SPONGE: f64 = 700e3;
const SPONGE_RATE: f64 = 1.0 / (6.0 * 3600.0);
const JET_FADE: f64 = 2.0 * 86400.0; // how fast a weakened jet comes back
const NUDGE_HOLD: f64 = 3.5 * 86400.0; // how long the nudging toward a block holds,
const NUDGE_OFF: f64 = 0.5 * 86400.0; // and how gently it lets go
const HPA: f64 = 1.2 * F0 / 100.0; // hPa per m²/s of lower-layer psi (rho f0 psi)
const KELVIN: f64 = F0 * 280.0 / (9.81 * 5000.0); // K per m²/s of psi_1 - psi_2 (thermal wind over 5 km)

/// Radix-2 complex FFT, in place
struct Fft {
	rev: Vec<usize>,
	cos: Vec<f64>,
	sin: Vec<f64>,
}

impl Fft {
	fn new(n: usize) -> Self {
		let bits = n.trailing_zeros();
		Fft {
			rev: (0..n).map(|i| i.reverse_bits() >> (usize::BITS - bits)).collect(),
			cos: (0..n / 2).map(|i| (2.0 * PI * i as f64 / n as f64).cos()).collect(),
			sin: (0..n / 2).map(|i| (2.0 * PI * i as f64 / n as f64).sin()).collect(),
		}
	}

	fn run(&self, re: &mut [f64], im: &mut [f64], sign: f64) {
		let n = self.rev.len();
		for i in 0..n {
			let r = self.rev[i];
			if r > i {
				re.swap(i, r);
				im.swap(i, r);
			}
		}
		let mut size = 2;
		while size <= n {
			let (half, step) = (size / 2, n / size);
			for a0 in (0..n).step_by(size) {
				for k in 0..half {
					let (a, b) = (a0 + k, a0 + k + half);
					let (wr, wi) = (self.cos[k * step], sign * self.sin[k * step]);
					let tr = re[b] * wr - im[b] * wi;
					let ti = re[b] * wi + im[b] * wr;
					re[b] = re[a] - tr;
					im[b] = im[a] - ti;
					re[a] += tr;
					im[a] += ti;
				}
			}
			size *= 2;
		}
	}
}

/// Everything that doesn't change while the model runs
struct Grid {
	// basic state, one value per row
	u1: [f64; NY],
	u2: [f64; NY],
	q1y: [f64; NY],
	q2y: [f64; NY],
	psi1: [f64; NY],
	psi2: [f64; NY],
	sponge: [f64; NY],
	// neighbours on the periodic grid (row offsets for north/south)
	ie: [usize; NX],
	iw: [usize; NX],
	jn: [usize; NY],
	js: [usize; NY],
	// inversion: psi1 + i psi2 = a Z(k) + i b conj(Z(-k)) with Z = FFT(q1 + i q2)
	a: Vec<f64>,
	b: Vec<f64>,
	mirror: Vec<usize>,
	fx: Fft,
	fy: Fft,
}

impl Grid {
	fn new() -> Self {
		let mut g = Grid {
			u1: [0.0; NY],
			u2: [0.0; NY],
			q1y: [0.0; NY],
			q2y: [0.0; NY],
			psi1: [0.0; NY],
			psi2: [0.0; NY],
			sponge: [0.0; NY],
			ie: [0; NX],
			iw: [0; NX],
			jn: [0; NY],
			js: [0; NY],
			a: vec![0.0; N],
			b: vec![0.0; N],
			mirror: vec![0; N],
			fx: Fft::new(NX),
			fy: Fft::new(NY),
		};
		for j in 0..NY {
			let y = (j as f64 + 0.5) * D;
			let s = (y - NY as f64 * D / 2.0) / JET;
			let th = s.tanh();
			let sech2 = 1.0 - th * th;
			let curv = sech2 * (6.0 * th * th - 2.0) / (JET * JET); // d²/dy² of sech²
			g.u1[j] = UTOP * sech2;
			g.u2[j] = UBOT * sech2;
			g.psi1[j] = -UTOP * JET * th;
			g.psi2[j] = -UBOT * JET * th;
			g.q1y[j] = BETA - UTOP * curv + F * (g.u1[j] - g.u2[j]);
			g.q2y[j] = BETA - UBOT * curv - F * (g.u1[j] - g.u2[j]);
			let edge = (SPONGE - y.min(NY as f64 * D - y)).max(0.0) / SPONGE;
			g.sponge[j] = SPONGE_RATE * edge * edge;
			g.jn[j] = (j + 1) % NY * NX;
			g.js[j] = (j + NY - 1) % NY * NX;
		}
		for i in 0..NX {
			g.ie[i] = (i + 1) % NX;
			g.iw[i] = (i + NX - 1) % NX;
		}
		for j in 0..NY {
			for i in 0..NX {
				let sx = (PI * i as f64 / NX as f64).sin();
				let sy = (PI * j as f64 / NY as f64).sin();
				let k2 = (4.0 * sx * sx + 4.0 * sy * sy) / D2; // the discrete Laplacian's
				let k = j * NX + i;
				g.mirror[k] = (NY - j) % NY * NX + (NX - i) % NX;
				if k == 0 {
					g.a[0] = -1.0 / (4.0 * F);
					g.b[0] = 1.0 / (4.0 * F);
				} else {
					g.a[k] = -(1.0 / k2 + 1.0 / (k2 + 2.0 * F)) / 2.0;
					g.b[k] = -(1.0 / k2 - 1.0 / (k2 + 2.0 * F)) / 2.0;
				}
			}
		}
		g
	}

	fn laplacian(&self, a: &[f64], out: &mut [f64]) {
		for j in 0..NY {
			let r = j * NX;
			for i in 0..NX {
				out[r + i] = (a[r + self.ie[i]] + a[r + self.iw[i]] + a[self.jn[j] + i] + a[self.js[j] + i]
					- 4.0 * a[r + i])
					/ D2;
			}
		}
	}

	fn fft2(&self, re: &mut [f64], im: &mut [f64], col: &mut [f64], sign: f64) {
		for j in 0..NY {
			self.fx.run(&mut re[j * NX..(j + 1) * NX], &mut im[j * NX..(j + 1) * NX], sign);
		}
		let (cr, ci) = col.split_at_mut(NY);
		for i in 0..NX {
			for j in 0..NY {
				cr[j] = re[j * NX + i];
				ci[j] = im[j * NX + i];
			}
			self.fy.run(cr, ci, sign);
			for j in 0..NY {
				re[j * NX + i] = cr[j];
				im[j * NX + i] = ci[j];
			}
		}
	}
}

#[inline(always)]
fn jacobian(a: &[f64], b: &[f64], [e, w, n, s, ne, nw, se, sw]: [usize; 8]) -> f64 {
	((a[e] - a[w]) * (b[n] - b[s]) - (a[n] - a[s]) * (b[e] - b[w])
		+ a[e] * (b[ne] - b[se]) - a[w] * (b[nw] - b[sw]) - a[n] * (b[ne] - b[nw]) + a[s] * (b[se] - b[sw])
		+ b[n] * (a[ne] - a[nw]) - b[s] * (a[se] - a[sw]) - b[e] * (a[ne] - a[se]) + b[w] * (a[nw] - a[sw]))
		/ (12.0 * D2)
}

pub struct Sim {
	g: Grid,
	q1: Vec<f64>,
	q2: Vec<f64>,
	p1: Vec<f64>,
	p2: Vec<f64>,
	qt1: Vec<f64>, // PV the block start nudges toward, and where (0..1)
	qt2: Vec<f64>,
	mask: Vec<f64>,
	t1: [Vec<f64>; 3], // tendencies: newest, one and two steps back
	t2: [Vec<f64>; 3],
	re: Vec<f64>,
	im: Vec<f64>,
	wr: Vec<f64>,
	wi: Vec<f64>,
	col: Vec<f64>,
	l1: Vec<f64>,
	l2: Vec<f64>,
	out: Vec<f64>, // for the page: pressure, temperature, lower-layer u and v
	steps: u32,
	time: f64,
	jet0: f64,  // jet strength at the start, as a fraction of the full one
	nudge0: f64, // nudging rate while it holds (1/s)
	rng: u64,
}

impl Sim {
	fn new(seed: u32) -> Self {
		let z = || vec![0.0; N];
		Sim {
			g: Grid::new(),
			q1: z(),
			q2: z(),
			p1: z(),
			p2: z(),
			qt1: z(),
			qt2: z(),
			mask: z(),
			t1: [z(), z(), z()],
			t2: [z(), z(), z()],
			re: z(),
			im: z(),
			wr: z(),
			wi: z(),
			col: vec![0.0; 2 * NY],
			l1: z(),
			l2: z(),
			out: vec![0.0; 4 * N],
			steps: 0,
			time: 0.0,
			jet0: 1.0,
			nudge0: 0.0,
			rng: seed as u64 ^ 0x5DEECE66D,
		}
	}

	/// splitmix64, uniform in [0, 1)
	fn random(&mut self) -> f64 {
		self.rng = self.rng.wrapping_add(0x9E3779B97F4A7C15);
		let mut z = self.rng;
		z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
		z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
		((z ^ (z >> 31)) >> 11) as f64 / (1u64 << 53) as f64
	}

	/// Jet strength as a fraction of the full one: jet0 at the start, then back toward 1
	fn jet(&self) -> f64 {
		1.0 - (1.0 - self.jet0) * (-self.time / JET_FADE).exp()
	}

	fn invert(&mut self) {
		self.re.copy_from_slice(&self.q1);
		self.im.copy_from_slice(&self.q2);
		self.g.fft2(&mut self.re, &mut self.im, &mut self.col, -1.0);
		let g = &self.g;
		for k in 0..N {
			let m = g.mirror[k];
			self.wr[k] = g.a[k] * self.re[k] + g.b[k] * self.im[m];
			self.wi[k] = g.a[k] * self.im[k] + g.b[k] * self.re[m];
		}
		self.g.fft2(&mut self.wr, &mut self.wi, &mut self.col, 1.0);
		for k in 0..N {
			self.p1[k] = self.wr[k] / N as f64;
			self.p2[k] = self.wi[k] / N as f64;
		}
	}

	fn tendency(&mut self) {
		let (jet, nudge) = (self.jet(), self.nudge0 / (1.0 + ((self.time - NUDGE_HOLD) / NUDGE_OFF).exp()));
		let Sim { g, q1, q2, p1, p2, qt1, qt2, mask, t1, t2, l1, l2, .. } = self;
		g.laplacian(q1, l1);
		g.laplacian(q2, l2);
		let (o1, o2) = (&mut t1[0], &mut t2[0]);
		for j in 0..NY {
			let (r, jn, js) = (j * NX, g.jn[j], g.js[j]);
			let (u1, u2) = (jet * g.u1[j], jet * g.u2[j]);
			let (q1y, q2y) = (BETA + jet * (g.q1y[j] - BETA), BETA + jet * (g.q2y[j] - BETA));
			for i in 0..NX {
				let (ie, iw) = (g.ie[i], g.iw[i]);
				let k = r + i;
				let nb = [r + ie, r + iw, jn + i, js + i, jn + ie, jn + iw, js + ie, js + iw];
				let [e, w, n, s, ..] = nb;
				let relax = F * RELAX * (p1[k] - p2[k]);
				o1[k] = -jacobian(p1, q1, nb) - (u1 * (q1[e] - q1[w]) + q1y * (p1[e] - p1[w])) / (2.0 * D)
					+ relax - g.sponge[j] * q1[k] + nudge * mask[k] * (qt1[k] - q1[k])
					- NU4 * (l1[e] + l1[w] + l1[n] + l1[s] - 4.0 * l1[k]) / D2;
				o2[k] = -jacobian(p2, q2, nb) - (u2 * (q2[e] - q2[w]) + q2y * (p2[e] - p2[w])) / (2.0 * D)
					- relax - g.sponge[j] * q2[k] + nudge * mask[k] * (qt2[k] - q2[k])
					- NU4 * (l2[e] + l2[w] + l2[n] + l2[s] - 4.0 * l2[k]) / D2
					- DRAG * (p2[e] + p2[w] + p2[n] + p2[s] - 4.0 * p2[k]) / D2;
			}
		}
	}

	fn step(&mut self) {
		self.t1.rotate_right(1);
		self.t2.rotate_right(1);
		self.tendency();
		let (c0, c1, c2) = match self.steps {
			0 => (1.0, 0.0, 0.0),
			1 => (1.5, -0.5, 0.0),
			_ => (23.0 / 12.0, -16.0 / 12.0, 5.0 / 12.0),
		};
		let (t1, t2) = (&self.t1, &self.t2);
		for k in 0..N {
			self.q1[k] += DT * (c0 * t1[0][k] + c1 * t1[1][k] + c2 * t1[2][k]);
			self.q2[k] += DT * (c0 * t2[0][k] + c1 * t2[1][k] + c2 * t2[2][k]);
		}
		self.steps += 1;
		self.time += DT;
		self.invert();
	}

	/// q' from psi'
	fn set_psi(&mut self, a1: &[f64], a2: &[f64]) {
		self.g.laplacian(a1, &mut self.q1);
		self.g.laplacian(a2, &mut self.q2);
		for k in 0..N {
			self.q1[k] += F * (a2[k] - a1[k]);
			self.q2[k] += F * (a1[k] - a2[k]);
		}
		self.invert();
	}

	fn reset(&mut self, jet0: f64, nudge0: f64) {
		for v in [&mut self.q1, &mut self.q2, &mut self.qt1, &mut self.qt2, &mut self.mask] {
			v.fill(0.0);
		}
		self.steps = 0;
		self.time = 0.0;
		self.jet0 = jet0;
		self.nudge0 = nudge0;
	}

	/// Small waves on the front, the upper one a quarter wavelength west of the
	/// lower one, the way a growing baroclinic wave tilts
	fn waves(&mut self, amp: f64, a1: &mut [f64], a2: &mut [f64]) {
		for m in 3..=7 {
			let ph1 = 2.0 * PI * self.random();
			let ph2 = ph1 - PI / 2.0;
			let size = amp * (0.6 + 0.8 * self.random());
			for j in 0..NY {
				let env = size * (-((j as f64 + 0.5 - NY as f64 / 2.0) * D / JET).powi(2)).exp();
				for i in 0..NX {
					let x = 2.0 * PI * m as f64 * i as f64 / NX as f64;
					a1[j * NX + i] += env * (x + ph1).cos();
					a2[j * NX + i] += env * (x + ph2).cos();
				}
			}
		}
	}

	/// A Gaussian blob of psi' in both layers, placed by longitude and latitude
	fn blob(a1: &mut [f64], a2: &mut [f64], lon: f64, lat: f64, radius: f64, amp1: f64, amp2: f64) {
		let (cx, cy, r) = (grid_x(lon), grid_y(lat), radius / D);
		for j in 0..NY {
			for i in 0..NX {
				let dx = (i as f64 - cx + 1.5 * NX as f64).rem_euclid(NX as f64) - NX as f64 / 2.0;
				let dy = j as f64 - cy;
				let g = (-(dx * dx + dy * dy) / (2.0 * r * r)).exp();
				a1[j * NX + i] += amp1 * g;
				a2[j * NX + i] += amp2 * g;
			}
		}
	}

	fn westerly(&mut self) {
		self.reset(1.0, 0.0);
		let (mut a1, mut a2) = (vec![0.0; N], vec![0.0; N]);
		self.waves(1e6, &mut a1, &mut a2);
		self.set_psi(&a1, &a2);
	}

	/// A warm high over Germany with cut-off lows over Biscay and the Black Sea
	fn block(&mut self) {
		self.reset(0.6, 1.0 / (0.35 * 86400.0));
		let (mut a1, mut a2) = (vec![0.0; N], vec![0.0; N]);
		Sim::blob(&mut a1, &mut a2, 10.0, 54.0, 900e3, 4e7, 2e7);
		Sim::blob(&mut a1, &mut a2, -8.0, 44.0, 600e3, -2.5e7, -1.4e7);
		Sim::blob(&mut a1, &mut a2, 28.0, 44.0, 600e3, -2.5e7, -1.4e7);
		self.set_psi(&a1, &a2);
		self.qt1.copy_from_slice(&self.q1);
		self.qt2.copy_from_slice(&self.q2);
		// nudge only around the block, so waves elsewhere are free to grow
		let mut none = vec![0.0; N];
		Sim::blob(&mut self.mask, &mut none, 10.0, 50.0, 1500e3, 1.0, 0.0);
		// and small waves, for when the jet is back
		self.waves(1e6, &mut a1, &mut a2);
		self.set_psi(&a1, &a2);
	}

	/// An upper-level trough: a blob of cyclonic PV, mostly aloft (gx, gy in grid units)
	fn trough(&mut self, gx: f64, gy: f64) {
		let r = 300e3 / D;
		for j in 0..NY {
			for i in 0..NX {
				let dx = (i as f64 - gx + 1.5 * NX as f64).rem_euclid(NX as f64) - NX as f64 / 2.0;
				let dy = j as f64 - gy;
				let g = (-(dx * dx + dy * dy) / (2.0 * r * r)).exp();
				self.q1[j * NX + i] += 6e-5 * g;
				self.q2[j * NX + i] += 2e-5 * g;
			}
		}
		self.invert();
	}

	/// Lower-layer pressure (hPa), temperature anomaly (K), lower-layer wind (m/s)
	fn fields(&mut self) {
		let jet = self.jet();
		let g = &self.g;
		let (p, rest) = self.out.split_at_mut(N);
		let (t, rest) = rest.split_at_mut(N);
		let (u, v) = rest.split_at_mut(N);
		for j in 0..NY {
			for i in 0..NX {
				let k = j * NX + i;
				p[k] = 1013.0 + HPA * (jet * g.psi2[j] + self.p2[k]);
				t[k] = KELVIN * (jet * (g.psi1[j] - g.psi2[j]) + self.p1[k] - self.p2[k]);
				u[k] = jet * g.u2[j] - (self.p2[g.jn[j] + i] - self.p2[g.js[j] + i]) / (2.0 * D);
				v[k] = (self.p2[j * NX + g.ie[i]] - self.p2[j * NX + g.iw[i]]) / (2.0 * D);
			}
		}
	}
}

fn grid_x(lon: f64) -> f64 {
	(lon - LON0) / (LON1 - LON0) * NX as f64
}

fn grid_y(lat: f64) -> f64 {
	(lat - LAT0) / (LAT1 - LAT0) * NY as f64 - 0.5
}

// The interface for JavaScript. Memory is only allocated in qg_new and the
// two scenario starts, so views on it stay valid while the model runs.

#[unsafe(no_mangle)]
pub extern "C" fn qg_new(seed: u32) -> *mut Sim {
	Box::into_raw(Box::new(Sim::new(seed)))
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn qg_westerly(s: *mut Sim) {
	unsafe { (*s).westerly() }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn qg_block(s: *mut Sim) {
	unsafe { (*s).block() }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn qg_step(s: *mut Sim, n: u32) {
	for _ in 0..n {
		unsafe { (*s).step() }
	}
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn qg_trough(s: *mut Sim, gx: f64, gy: f64) {
	unsafe { (*s).trough(gx, gy) }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn qg_time(s: *mut Sim) -> f64 {
	unsafe { (*s).time }
}

/// Fills the four output fields and returns where they start (4 x NX*NY f64)
#[unsafe(no_mangle)]
pub unsafe extern "C" fn qg_fields(s: *mut Sim) -> *const f64 {
	unsafe {
		(*s).fields();
		(*s).out.as_ptr()
	}
}

#[unsafe(no_mangle)]
pub extern "C" fn qg_nx() -> u32 {
	NX as u32
}

#[unsafe(no_mangle)]
pub extern "C" fn qg_ny() -> u32 {
	NY as u32
}

#[unsafe(no_mangle)]
pub extern "C" fn qg_dx() -> f64 {
	D
}

#[unsafe(no_mangle)]
pub extern "C" fn qg_dt() -> f64 {
	DT
}
