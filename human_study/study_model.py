"""The few model and colour functions the pilot study needs to build and run a session.

Copies, unchanged, of functions from the lab's colour-shift software (the calibration and
compensation code, which is not needed to build or run a session):
  colorshift_core.py    _M_RGB2XYZ, _WHITE_D65, linear_to_srgb, xyz_to_lab, ciede2000
  nonlinear_model.py    g_apply
  a_continuous.py       tetra, predict, lab
  spatial_consistency.py viridis_rgb8 (table: viridis_data.py, matplotlib's Viridis, CC0)
A wall model (walls\\*.npz) holds, for every region of the wall, a small lattice of camera colours
(LAT: one entry per node of a cube of projector colours), the node positions (qL) and the
projector's response curve (g). predict() gives the camera colour for any projector colour."""
import numpy as np
from viridis_data import VIRIDIS_256

_M_RGB2XYZ = np.array([[0.4124564, 0.3575761, 0.1804375],
                       [0.2126729, 0.7151522, 0.0721750],
                       [0.0193339, 0.1191920, 0.9503041]])
_WHITE_D65 = np.array([0.95047, 1.0, 1.08883])


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def xyz_to_lab(xyz, white_Y=1.0):
    """CIE XYZ (D65-adapted) -> Lab, relative to a white of luminance white_Y."""
    w = _WHITE_D65 * float(white_Y)
    t = np.asarray(xyz) / w
    d = 6.0 / 29.0
    f = np.where(t > d ** 3, np.cbrt(t), t / (3 * d * d) + 4.0 / 29.0)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], -1)


def ciede2000(lab1, lab2):
    """CIEDE2000 colour difference (Sharma, Wu & Dalal 2005), vectorised."""
    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    Cb7 = ((C1 + C2) / 2.0) ** 7
    G = 0.5 * (1 - np.sqrt(Cb7 / (Cb7 + 25.0 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360.0
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360.0
    zero = (C1p * C2p) == 0
    dLp = L2 - L1
    dCp = C2p - C1p
    dhp = h2p - h1p
    dhp = np.where(dhp > 180, dhp - 360, np.where(dhp < -180, dhp + 360, dhp))
    dhp = np.where(zero, 0.0, dhp)
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dhp / 2))
    Lbp = (L1 + L2) / 2
    Cbp = (C1p + C2p) / 2
    hs = h1p + h2p
    hbp = np.where(np.abs(h1p - h2p) > 180,
                   np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2), hs / 2)
    hbp = np.where(zero, hs, hbp)
    T = (1 - 0.17 * np.cos(np.radians(hbp - 30)) + 0.24 * np.cos(np.radians(2 * hbp))
         + 0.32 * np.cos(np.radians(3 * hbp + 6)) - 0.20 * np.cos(np.radians(4 * hbp - 63)))
    dtheta = 30 * np.exp(-((hbp - 275) / 25) ** 2)
    Cbp7 = Cbp ** 7
    RC = 2 * np.sqrt(Cbp7 / (Cbp7 + 25.0 ** 7))
    SL = 1 + 0.015 * (Lbp - 50) ** 2 / np.sqrt(20 + (Lbp - 50) ** 2)
    SC = 1 + 0.045 * Cbp
    SH = 1 + 0.015 * Cbp * T
    RT = -np.sin(np.radians(2 * dtheta)) * RC
    return np.sqrt((dLp / SL) ** 2 + (dCp / SC) ** 2 + (dHp / SH) ** 2
                   + RT * (dCp / SC) * (dHp / SH))


def g_apply(g, p):
    """Straightened input q = g(p) (per channel, global response) for integer p."""
    p = np.clip(np.asarray(p, np.float64), 0, 255)
    lv = np.arange(256)
    return np.stack([np.interp(p[..., c], lv, g[:, c]) for c in range(3)], -1)


def tetra(cm, q, pix):
    """Tetrahedral interpolation of the lattice for rows (straightened colour q[i], region pix[i])."""
    LAT, qL = cm["LAT"], cm["qL"]
    nl = LAT.shape[0]
    u = np.stack([np.interp(q[:, ch], qL[:, ch], np.arange(nl)) for ch in range(3)], 1)
    i0 = np.minimum(np.floor(u).astype(int), nl - 2)
    t = u - i0
    order = np.argsort(-t, axis=1)
    ts = np.take_along_axis(t, order, 1)
    w = np.stack([1 - ts[:, 0], ts[:, 0] - ts[:, 1], ts[:, 1] - ts[:, 2], ts[:, 2]], 1)
    v = i0.copy()
    r = np.arange(len(q))
    out = w[:, :1] * LAT[v[:, 0], v[:, 1], v[:, 2], pix]
    for k in range(3):
        v[r, order[:, k]] += 1
        out = out + w[:, k + 1:k + 2] * LAT[v[:, 0], v[:, 1], v[:, 2], pix]
    return out.astype(np.float64)


def predict(cm, p, pix):
    """Camera colour (linear rgb) for projector colours p (n, 3; 0..255) in regions pix (n,)."""
    return tetra(cm, g_apply(cm["g"], p), pix)


def lab(lin, Y):
    """Camera linear rgb -> CIELAB, with a white of luminance Y."""
    return xyz_to_lab(np.clip(np.asarray(lin, np.float64), 0, None) @ _M_RGB2XYZ.T, Y)


_TAB = np.asarray(VIRIDIS_256, np.float64)            # (256, 3) sRGB 0..1


def viridis_rgb8(v):
    """Intended 8-bit sRGB of value v, exactly as matplotlib's viridis(v)
    (table entry floor(v * 256)) - the same colours as the Viridis test."""
    i = int(min(max(v, 0.0), 1.0) * 256)
    i = min(i, 255)
    return tuple(int(round(255 * c)) for c in _TAB[i])
