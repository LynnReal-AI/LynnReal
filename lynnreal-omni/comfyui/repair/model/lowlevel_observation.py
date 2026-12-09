"""Estimate noise and spatial blur from the observed video alone."""
import cv2
import numpy as np


def noise_level(frame):
    rgb = frame[:frame.shape[0] // 2 * 2, :frame.shape[1] // 2 * 2]
    ycc = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb).astype(np.float32)
    hh = (ycc[:-1:2, :-1:2] - ycc[1::2, :-1:2] - ycc[:-1:2, 1::2] + ycc[1::2, 1::2]) * .5
    low = cv2.GaussianBlur(ycc[..., 0], (0, 0), 2)
    direction = cv2.magnitude(cv2.Sobel(low, cv2.CV_32F, 1, 0), cv2.Sobel(low, cv2.CV_32F, 0, 1))[::2, ::2]
    tone = low[::2, ::2]
    flat = (direction <= np.quantile(direction, .35)) & (tone > 20) & (tone < 235)
    scores = hh[..., 0][flat] if flat.sum() > 64 else hh[..., 0].ravel()
    luma_noise = np.median(np.abs(scores)) / .67449

    # At the pixel grid, 4:2:0 upsampling correlates adjacent chroma values.
    # Measure the original chroma scale before taking the high-pass residual.
    reduced = cv2.resize(ycc, (rgb.shape[1] // 2, rgb.shape[0] // 2), interpolation=cv2.INTER_AREA)
    reduced = reduced[:reduced.shape[0] // 2 * 2, :reduced.shape[1] // 2 * 2]
    uv = reduced[..., 1:]
    uv_hh = (uv[:-1:2, :-1:2] - uv[1::2, :-1:2] - uv[:-1:2, 1::2] + uv[1::2, 1::2]) * .5
    smooth = cv2.GaussianBlur(reduced[..., 0], (0, 0), 1.4)
    gradient = cv2.magnitude(cv2.Sobel(smooth, cv2.CV_32F, 1, 0), cv2.Sobel(smooth, cv2.CV_32F, 0, 1))[::2, ::2]
    patches = uv_hh[gradient <= np.quantile(gradient, .45)]
    chroma_noise = np.median(np.abs(patches), axis=0) / .67449
    return np.r_[luma_noise, chroma_noise]


def denoise(frame, noise):
    if max(noise) < 2:
        return frame
    rgb = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
    strength = float(np.clip(1.25 * noise[0], 2, 34))
    color = float(np.clip(1.50 * np.mean(noise[1:]), 2, 30))
    result = cv2.fastNlMeansDenoisingColored(rgb, None, strength, color, 7, 13)
    return cv2.cvtColor(result, cv2.COLOR_BGR2RGB)


def edge_widths(frame):
    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gray = cv2.GaussianBlur(gray, (0, 0), .5)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1)
    grad = cv2.magnitude(gx, gy)
    y, x = np.nonzero(grad > max(10, np.quantile(grad, .93)))
    if not len(x):
        return (0., 0.)
    step = max(1, len(x) // 14000)
    x, y = x[::step], y[::step]
    peak = grad[y, x]
    dx, dy = gx[y, x] / peak, gy[y, x] / peak

    def along(distance):
        px = (x + distance * dx).astype(np.float32)[None]
        py = (y + distance * dy).astype(np.float32)[None]
        return cv2.remap(grad, px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0]

    centered = peak >= np.maximum(along(-1), along(1))
    ratio = np.clip((along(-3) + along(3)) * .5 / peak, .02, .80)
    width = 3 / np.sqrt(-2 * np.log(ratio))
    values = []
    for axis in (dx, dy):
        selected = centered & (np.abs(axis) > .82)
        values.append(np.clip(np.median(width[selected]) - .65, 0, 3.6) if selected.sum() >= 40 else 0.)
    return tuple(map(float, values))


def align(observation, result, indices):
    estimates = []
    size = (480, max(16, round(480 * observation.shape[1] / observation.shape[2])))
    for i in indices:
        a, b = (cv2.cvtColor(cv2.resize(array[i], size, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
                for array in (observation, result))
        try:
            match, warp = cv2.findTransformECC(a, b, np.eye(2, 3, dtype=np.float32), cv2.MOTION_AFFINE,
                (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 70, 1e-5), None, 11)
        except cv2.error:
            continue
        if match > .80 and np.max(np.abs(warp[:, 2])) < 12 and np.max(np.abs(warp[:, :2] - np.eye(2))) < .04:
            estimates.append(warp)
    matrix = np.median(estimates, axis=0).astype(np.float32) if len(estimates) >= 2 else np.eye(2, 3, dtype=np.float32)
    output_height, output_width = result.shape[1:3]
    scale = np.array([output_width / size[0], output_height / size[1]], dtype=np.float32)
    matrix[:, :2] *= scale[:, None] / scale[None, :]
    matrix[:, 2] *= scale
    return matrix


def inverse_blur(width, height, sx, sy, noise):
    fx = np.fft.rfftfreq(width + 48)[None, :]
    fy = np.fft.fftfreq(height + 48)[:, None]
    kernel = np.exp(-2 * np.pi**2 * ((fx * sx)**2 + (fy * sy)**2))
    # Highly directional estimates do not follow a Gaussian PSF closely.
    # Stronger regularization on that continuum suppresses inverse-filter halos.
    anisotropy = max(sx, sy) / max(.65, min(sx, sy))
    regularization = .016 + .09 * np.clip((anisotropy - 1.35) / .90, 0, 1)
    numerator = kernel / (kernel**2 + regularization + (float(noise[0]) / 140)**2 + .06 * (fx**2 + fy**2))
    return numerator / numerator[0, 0]



def restore(task, input_frame, model_frame, matrix, inverse):
    high_size = (model_frame.shape[1], model_frame.shape[0])
    low_size = (input_frame.shape[1], input_frame.shape[0])
    observed = input_frame.astype(np.float32)
    base = cv2.resize(observed, high_size, interpolation=cv2.INTER_LANCZOS4)
    model = cv2.warpAffine(model_frame, matrix, high_size,
                         flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    difference = model - base
    smooth = cv2.GaussianBlur(difference, (0, 0), 1.65)
    mismatch = np.max(np.abs(smooth), axis=2, keepdims=True)
    gate = np.clip((27 - mismatch) / 24, 0, 1)
    gain = .14 if task == "denoise" else .22
    candidate = base + gain * gate * np.clip(difference - smooth, -22, 22)
    if task == "denoise":
        return np.clip(np.rint(candidate), 0, 255).astype(np.uint8)
    if inverse is not None:
        padded = cv2.copyMakeBorder(observed, 24, 24, 24, 24, cv2.BORDER_REFLECT_101)
        inverted = np.fft.irfft2(np.fft.rfft2(padded, axes=(0, 1)) * inverse[..., None],
                                 s=padded.shape[:2], axes=(0, 1)).real[24:-24, 24:-24]
        correction = np.clip(inverted - observed, -32, 32).astype(np.float32)
        candidate += cv2.resize(correction, high_size, interpolation=cv2.INTER_CUBIC)
    else:
        for _ in range(2):
            projected = cv2.resize(candidate, low_size, interpolation=cv2.INTER_AREA)
            candidate += .7 * cv2.resize(observed - projected, high_size, interpolation=cv2.INTER_CUBIC)
    return np.clip(np.rint(candidate), 0, 255).astype(np.uint8)
