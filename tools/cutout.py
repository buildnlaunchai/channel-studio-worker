#!/usr/bin/env python3
"""A picture's background removed the best way this machine can (5 Dec 2026).

    python3 tools/cutout.py <in.png|jpg|webp> <out.png>      # -> {"by": "birefnet" | "grabcut", "width", "height"}

1. BiRefNet_lite (Peng Zheng et al., MIT; the ONNX export onnx-community/BiRefNet_lite-ONNX) on the CPU with
   onnxruntime: clean edges, hair and fingers, any background. `setup.sh full` installs onnxruntime and caches the
   model in /opt/hf-cache; else the first use downloads it from huggingface.co (about 220 MB).
2. When onnxruntime or the model cannot be had: OpenCV GrabCut inside the picture (the old way), a soft edge.
The person's review files use it through tools/review_media.py (`cut it out, remove the background`).
"""
import json
import os
import sys

MODEL_REPO = "onnx-community/BiRefNet_lite-ONNX"
MODEL_FILE = "onnx/model.onnx"
SIZE = 1024
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
_SESSION = {}


def session():
    """The BiRefNet onnxruntime session, made once; None when it cannot be (no onnxruntime, no model, no network)."""
    if "s" in _SESSION:
        return _SESSION["s"]
    s = None
    try:
        try:
            import onnxruntime  # noqa: F401
        except ImportError:                          # an environment set up before 5 Dec: install it once, quietly
            import subprocess
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "onnxruntime",
                            "huggingface_hub[hf_xet]"], capture_output=True, timeout=300)
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        os.environ.setdefault("HF_HOME", "/opt/hf-cache" if os.path.isdir("/opt/hf-cache") else os.path.expanduser("~/.cache/huggingface"))
        path = hf_hub_download(MODEL_REPO, MODEL_FILE)
        s = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    except Exception as e:  # noqa: BLE001 - any failure means: use GrabCut
        print(f"cutout: BiRefNet is not available here ({type(e).__name__}: {e}); using GrabCut", file=sys.stderr)
    _SESSION["s"] = s
    return s


def birefnet_alpha(bgr, sess=None):
    """BGR uint8 HxWx3 -> the foreground's alpha (uint8 HxW), or None when BiRefNet is not available."""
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
    """BGRA uint8 -> (BGRA with the background transparent, "birefnet" | "grabcut")."""
    import numpy as np
    bgr = img[..., :3].copy()
    a = None
    try:
        a = birefnet_alpha(bgr, sess)
    except Exception as e:  # noqa: BLE001 - a model that fails on this picture: GrabCut
        print(f"cutout: BiRefNet failed on this picture ({e}); using GrabCut", file=sys.stderr)
    by = "birefnet" if a is not None else "grabcut"
    if a is None:
        a = grabcut_alpha(bgr)
    out = img.copy()
    out[..., 3] = np.minimum(out[..., 3], a)
    return out, by


def main(argv=None):
    import cv2
    argv = argv if argv is not None else sys.argv[1:]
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
