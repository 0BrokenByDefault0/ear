"""Local audio measurements and optional paired StemFX inference."""
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np
import soundfile as sf
from scipy import signal

MODELS = {
    "model.pt": ("https://huggingface.co/barry-mir/stemfx-bsfilm/resolve/main/best_checkpoint.pt",
                 "4a1a9879f8e4605679431733af92eb921090afc6ac7d6bffce51cdd6cb69e40f"),
    "sep.ckpt": ("https://github.com/ZFTurbo/Music-Source-Separation-Training/releases/download/v1.0.17/model_scnet_masked_ep_111_sdr_9.8286.ckpt",
                 "b4675b0269809de27172a050e8767a857077635eda1738db0874d63a79f2b6dd"),
}


def weights(name):
    root = Path(os.getenv("EAR_CACHE", Path.home()/".cache"/"ear-studio"))
    root.mkdir(parents=True, exist_ok=True)
    dest = root/name
    url, digest = MODELS[name]
    with TemporaryDirectory(dir=root) as tmp:
        path = dest if dest.exists() else Path(tmp)/name
        if path != dest:
            print("Downloading", name, flush=True)
            urlretrieve(url, path)
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected checkpoint. Check {path} before retrying.")
        if path != dest:
            path.replace(dest)
    return str(dest)


def excerpt(path, start):
    with sf.SoundFile(path) as f:
        if f.channels > 2 or start < 0 or (start+10)*f.samplerate > len(f):
            raise ValueError("Select ten complete seconds of mono or stereo audio.")
        f.seek(round(start*f.samplerate))
        x = f.read(10*f.samplerate, always_2d=True, dtype="float32")
        if f.samplerate != 44100:
            x = signal.resample_poly(x, 44100, f.samplerate, axis=0)
    if not np.isfinite(x).all() or np.max(abs(x)) < 1e-6:
        raise ValueError("Choose an excerpt with audible signal.")
    return np.broadcast_to(x, (441000, 2))


def predict(paths, offsets, details=None):
    import stemfx
    import torch
    torch.set_num_threads(min(4, torch.get_num_threads()))
    from stemfx.separator import SCNetSeparator
    model = stemfx.load(device="cpu", checkpoint=weights("model.pt"))
    separator = SCNetSeparator(model_path=weights("sep.ckpt"), device="cpu")
    # Each 10 s excerpt fits one 11 s SCNet window. Avoid three padded passes.
    if len(paths) == 1:
        separator.config.inference.num_overlap = 1
    embeddings = []
    for path, start in zip(paths, offsets, strict=True):
        print("Separating and encoding", Path(path).name, start, flush=True)
        stems = separator.separate(excerpt(path, start).T.copy())
        embeddings.append(model.embed(stems))
        if details is not None:
            details.append(stem_features(stems, start))
    if len(embeddings) == 1:
        return {}
    if len(embeddings) != 2 or not all(e.isfinite().all() for e in embeddings):
        raise ValueError("Expected two valid embeddings")
    return model.transfer(*embeddings)

BANDS = ("20–120 Hz", "120–500 Hz", "500 Hz–2 kHz", "2–6 kHz", "6–16 kHz")


def db(power):
    return 10*np.log10(np.maximum(power, 1e-12))


def measure(path):
    """Stream one second at a time. Keep equal-length feature vectors only."""
    timeline = []
    totals = np.zeros((5, 2))
    lr = np.zeros((2, 2))
    with sf.SoundFile(path) as f:
        sr = f.samplerate
        if f.channels > 2 or sr < 32000 or len(f) < sr:
            raise ValueError("Use mono/stereo audio at 32 kHz or above, at least one second.")
        edges = np.searchsorted(np.fft.rfftfreq(4096, 1/sr), [20,120,500,2000,6000,16000])
        for x in f.blocks(blocksize=sr, always_2d=True):
            if not np.isfinite(x).all():
                raise ValueError("Non-finite input samples")
            x = np.broadcast_to(x, (len(x), 2))
            lr += x.T @ x
            ms = x @ np.array([[.5,.5],[.5,-.5]])
            _, psd = signal.welch(np.pad(ms, ((0,max(0,4096-len(x))),(0,0))),
                                  fs=sr, nperseg=4096, axis=0)
            bands = np.array([psd[i:j].sum(0) for i,j in zip(edges,edges[1:])])
            totals += bands*len(x)
            timeline.append([np.mean(x*x), *bands.sum(1)])
    if totals.sum() < 1e-10:
        raise ValueError("No measurable signal in the analysis bands")
    features = np.array(timeline)
    duration = len(f)/sr
    # Compare three seconds either side, suppress nearby duplicate markers.
    scores = []
    for i in range(3, int(duration)-2):
        before, after = features[i-3:i].mean(0), features[i:i+3].mean(0)
        delta = db(after)-db(before)
        scores.append((float(np.mean(abs(delta))), i, float(delta[0])))
    changes = []
    for score, i, delta in sorted(scores, reverse=True):
        if score >= 3 and all(abs(i-c["second"]) >= 6 for c in changes):
            changes.append(dict(second=i, rms_change_db=round(delta,1)))
            if len(changes) == 8:
                break
    windows = np.convolve(features[:int(duration),0], np.ones(10), 'valid')
    start = int(np.argmax(windows)) if duration >= 10 else None
    den = np.sqrt(lr[0,0]*lr[1,1])
    return dict(name=Path(path).name, duration=round(duration,3),
                correlation=round(float(lr[0,1]/den),3) if den else None,
                side_percent=round(float(100*totals[:,1].sum()/totals.sum()),2),
                bands=dict(zip(BANDS, np.round(100*totals.sum(1)/totals.sum(),3).tolist())),
                rms_dbfs=np.round(db(features[:,0]),1).tolist(),
                changes=sorted(changes,key=lambda c:c['second']), excerpt_start=start)


def stem_features(stems, start):
    result = {}
    for name, tensor in stems.items():
        x = tensor.numpy()
        power = float(np.mean(x*x))
        side = float(np.mean(((x[0]-x[1])/2)**2))
        item = dict(rms_dbfs=round(float(db(power)), 1),
                    side_percent=round(100*side/max(power, 1e-12), 1))
        if name == 'drums':
            envelope = db(np.mean(x.reshape(2,1000,441)**2, axis=(0,2)))
            hits, _ = signal.find_peaks(envelope, prominence=6, distance=6,
                                        height=max(-65, envelope.max()-24))
            item['accents_seconds'] = [round(start+i/100, 2) for i in hits.tolist()]
        result[name] = item
    return result
