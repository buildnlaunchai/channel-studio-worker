"""A picture's background removed the best way this machine can (5 Dec 2026; 6 Dec 2026: ISNet from GitHub).

    python3 tools/cutout.py <in.png|jpg|webp> <out.png>      # -> {"by": "isnet" | "grabcut", "width", "height"}

1. ISNet general-use (DIS, Xuebin Qin et al., Apache-2.0; the ONNX export that rembg, MIT, publishes as a GitHub
   release asset) on the CPU with onnxruntime: clean edges and hair on any background, about 3 s and 1.1 GB.
   From GitHub because the cloud runs cannot reach Hugging Face (its xet storage is refused), and not BiRefNet,
   which needs more than the runs' 8 GB of memory. `setup.sh full` caches it in /opt/models, else the first use
   downloads it (179 MB, checked by sha256) into ~/.cache/ytch-models.
2. When onnxruntime or the model cannot be had: OpenCV GrabCut inside the picture (the old way), a soft edge.
The person's review files use it through tools/review_media.py (`cut it out, remove the background`).
"""
import json
import os
import sys

MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
MODEL_SHA256 = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"
MODEL_NAME = "isnet-general-use.onnx"
MODEL_DIRS = ("/opt/models", os.path.expanduser("~/.cache/ytch-models"))
SIZE = 1024
MEAN = (0.5, 0.5, 0.5)
STD = (1.0, 1.0, 1.0)
_SESSION = {}


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def model_path(fetch=True):
    """The ISNet model on this machine: a cached copy, else downloaded from GitHub (curl, through the proxy),
    checked by sha256. -> path or None."""
    import subprocess
    for d in MODEL_DIRS:
        p = os.path.join(d, MODEL_NAME)
        if os.path.isfile(p) and os.path.getsize(p) > 100_000_000:
            return p
    if not fetch:
        return None
    for d in MODEL_DIRS:
        try:
            os.makedirs(d, exist_ok=True)
            tmp = os.path.join(d, MODEL_NAME + ".part")
            r = subprocess.run(["curl", "-sfL", "--retry", "3", "-o", tmp, MODEL_URL], capture_output=True, timeout=900)
            if r.returncode == 0 and _sha256(tmp) == MODEL_SHA256:
                os.replace(tmp, os.path.join(d, MODEL_NAME))
                return os.path.join(d, MODEL_NAME)
            if os.path.exists(tmp):
                os.remove(tmp)
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def session():
    """The ISNet onnxruntime session, made once; None when it cannot be (no onnxruntime, no model, no network)."""
    if "s" in _SESSION:
        return _SESSION["s"]
    s = None
    try:
        try:
            import onnxruntime  # noqa: F401
        except ImportError:                          # an environment set up before 5 Dec: install it once, quietly
            import subprocess
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "onnxruntime"],
                           capture_output=True, timeout=300)
        import onnxruntime as ort
        path = model_path()
        if path is None:
            raise FileNotFoundError("the ISNet model could not be downloaded from GitHub")
        s = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    except Exception as e:  # noqa: BLE001 - any failure means: use GrabCut
        print(f"cutout: ISNet is not available here ({type(e).__name__}: {e}); using GrabCut", file=sys.stderr)
    _SESSION["s"] = s
    return s


def model_alpha(bgr, sess=None):
    """BGR uint8 HxWx3 -> the foreground's alpha (uint8 HxW), or None when the model is not available."""
    import cv2
    import numpy as np
    sess = sess or session()
    if sess is None:
        return None
    h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    x = cv2.resize(rgb, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
    x = (x - np.array(MEAN, np.float32)) / np.array(STD, np.float32)
    x = np.ascontiguousarray(x.transpose(2, 0, 1)[None])
    out = sess.run(None, {sess.get_inputs()[0].name: x})[-1]
    m = np.asarray(out, np.float32).squeeze()
    while m.ndim > 2:
        m = m[0]
    if m.min() < 0 or m.max() > 1:                    # logits -> a probability
        m = 1.0 / (1.0 + np.exp(-m))
    lo, hi = float(m.min()), float(m.max())
    if hi - lo > 1e-6:                                # ISNet's map is stretched to 0-1 (as rembg does)
        m = (m - lo) / (hi - lo)
    m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(m * 255.0, 0, 255).astype(np.uint8)


def grabcut_alpha(bgr):
    """The old cut-out: GrabCut inside the picture, opened, a soft edge."""
    import cv2
    import numpy as np
    h, w = bgr.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    m = max(2, int(min(w, h) * 0.03))
    rect = (m, m, w - 2 * m, h - 2 * m)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(bgr.copy(), mask, rect, bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return cv2.GaussianBlur(fg, (5, 5), 0)


def cut(img, sess=None):
    """BGRA uint8 -> (BGRA with the background transparent, "isnet" | "grabcut")."""
    import numpy as np
    bgr = img[..., :3].copy()
    a = None
    try:
        a = model_alpha(bgr, sess)
    except Exception as e:  # noqa: BLE001 - a model that fails on this picture: GrabCut
        print(f"cutout: ISNet failed on this picture ({e}); using GrabCut", file=sys.stderr)
    by = "isnet" if a is not None else "grabcut"
    if a is None:
        a = grabcut_alpha(bgr)
    out = img.copy()
    out[..., 3] = np.minimum(out[..., 3], a)
    return out, by


def main(argv=None):
    import cv2
    argv = argv if argv is not None else sys.argv[1:]
    if argv == ["--fetch"]:                           # setup.sh: cache the model now
        p = model_path()
        print(json.dumps({"ok": bool(p), "model": p}))
        return 0 if p else 1
    if len(argv) != 2:
        print(__doc__)
        return 2
    img = cv2.imread(argv[0], cv2.IMREAD_UNCHANGED)
    if img is None:
        print(json.dumps({"ok": False, "error": f"{argv[0]} is not a picture"}))
        return 1
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    out, by = cut(img)
    cv2.imwrite(argv[1], out)
    print(json.dumps({"ok": True, "by": by, "width": int(out.shape[1]), "height": int(out.shape[0])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
