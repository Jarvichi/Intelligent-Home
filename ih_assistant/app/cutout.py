"""Cut the background out of a persona's newly made picture (task 783). Runs on the house: the isnet model is in the image, nothing is uploaded.
apply() is used by main.py; the model itself runs in a short child process (this file as a script), so its memory is freed afterwards and a
crash cannot stop the add-on. apply() never raises: on any problem the caller keeps the original picture."""
import os, subprocess, sys, tempfile, threading

MODEL = '/models/isnet.onnx'
TIMEOUT_S = 90
SIZE = 1024                   # the input size of the model
MIN_KEPT = 0.08               # less than this share of solid pixels = the cut-out removed nearly everything
MIN_FREE_MB = 1200            # do not start with less memory free than this (measured peak on a Pi 5: about 750 MB, 10 s)
EMPTY = 3                     # exit code of the child: nearly nothing was left
_one = threading.Lock()       # one model in memory at a time


def free_mb(path='/proc/meminfo'):
    """-> MB of memory available, or None when it cannot be read."""
    try:
        with open(path) as f:
            for line in f:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def apply(data, max_bytes, run=None):
    """-> (png bytes, '') or (None, why). why: 'not_installed', 'low_memory', 'timeout', 'empty', 'too_big' or 'failed'."""
    if run is None:
        if not os.path.isfile(os.environ.get('IHP_CUTOUT_MODEL', MODEL)):
            return None, 'not_installed'
        run = subprocess.run
    try:
        with _one, tempfile.TemporaryDirectory() as d:
            src, dst = os.path.join(d, 'in'), os.path.join(d, 'out.png')
            with open(src, 'wb') as f:
                f.write(data)
            free = free_mb()
            if free is not None and free < MIN_FREE_MB:
                return None, 'low_memory'
            p = run([sys.executable, os.path.abspath(__file__), src, dst], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TIMEOUT_S)
            if p.returncode:
                return None, 'empty' if p.returncode == EMPTY else 'failed'
            with open(dst, 'rb') as f:
                out = f.read(max_bytes + 1)
    except subprocess.TimeoutExpired:
        return None, 'timeout'
    except Exception:
        return None, 'failed'
    if out[:8] != b'\x89PNG\r\n\x1a\n':
        return None, 'failed'
    return (None, 'too_big') if len(out) > max_bytes else (out, '')


def cut(src, dst, model):
    """The child process: write src as a PNG with a transparent background. -> exit code."""
    import numpy as np
    import onnxruntime as ort
    from PIL import Image
    img = Image.open(src).convert('RGB')
    a = np.asarray(img.resize((SIZE, SIZE), Image.LANCZOS), dtype=np.float32)
    x = (a / max(float(a.max()), 1e-6) - 0.5).transpose(2, 0, 1)[None]
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2          # leave cores for the rest of the house
    so.enable_cpu_mem_arena = False      # lower peak memory
    s = ort.InferenceSession(model, so, providers=['CPUExecutionProvider'])
    pred = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    lo, hi = float(pred.min()), float(pred.max())
    if hi - lo < 1e-6:
        return EMPTY
    mask = Image.fromarray(((pred - lo) / (hi - lo) * 255).astype(np.uint8)).resize(img.size, Image.LANCZOS)
    m = np.asarray(mask)
    if float((m >= 128).mean()) < MIN_KEPT:
        return EMPTY
    rgba = np.dstack([np.asarray(img), m])
    rgba[m < 8] = 0                      # fully clear pixels carry no colour: a much smaller file
    Image.fromarray(rgba).save(dst, 'PNG', optimize=True)
    return 0


if __name__ == '__main__':
    try:                                  # if memory runs out the system should stop this process first, not the house
        with open('/proc/self/oom_score_adj', 'w') as f:
            f.write('1000')
    except OSError:
        pass
    sys.exit(cut(sys.argv[1], sys.argv[2], os.environ.get('IHP_CUTOUT_MODEL', MODEL)))
