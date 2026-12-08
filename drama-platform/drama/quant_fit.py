import sys
from pathlib import Path

import torch

from .quantization import apply_output, fit_output


def fit(rows, method):
    x = torch.cat([low for _, low in rows]).float()
    y = torch.cat([base for base, _ in rows]).float()
    if method == "identity":
        return {"scale": torch.ones(x.shape[-1]), "bias": torch.zeros(x.shape[-1])}
    scale, bias = fit_output(x, y, ridge=.05)
    result = {"scale": scale, "bias": bias}
    if method == "residual":
        residual = y - (x * scale + bias)
        rank = min(16, *residual.shape)
        generator = torch.random.fork_rng(devices=[])
        with generator:
            torch.manual_seed(42)
            _, _, basis = torch.pca_lowrank(residual, q=rank, center=False, niter=3)
        center = x.mean(0)
        x = x - center
        gram = x @ x.T
        gram.diagonal().add_(gram.diagonal().mean().clamp_min(1e-8) * .1)
        coefficients = torch.linalg.solve(gram, residual @ basis)
        result.update(mean=center, features=x.T @ coefficients, residual_basis=basis.T.contiguous())
    return result


def main(encoder, output, *files):
    pairs = list(zip(files[::2], files[1::2], strict=True))
    rows = [tuple(torch.load(path, weights_only=True, map_location="cpu").flatten(0, -2) for path in pair)
            for pair in pairs]
    if len(rows) < 3 or any(low.shape != base.shape for base, low in rows):
        raise ValueError("Calibration needs at least three paired prompts with matching token layouts")
    scores = {}
    for method in ("identity", "affine", "residual"):
        errors = []
        for index, (base, low) in enumerate(rows):
            correction = fit(rows[:index] + rows[index+1:], method)
            error = (apply_output(low, correction).float() - base.float()).norm()
            errors.append((error / base.float().norm().clamp_min(1e-8)).item())
        scores[method] = errors
    best = min(scores, key=lambda name: sum(scores[name]) / len(rows))
    choice = fit(rows, best)
    destination = Path(output)
    temporary = destination.with_suffix(".pending")
    torch.save(dict(choice, encoder=encoder, method=best, heldout_errors=scores, pairs=len(rows)), temporary)
    temporary.replace(destination)
    print(f"{len(pairs)} calibration prompts, selected {best}, leave-one-prompt-out errors {scores}")


if __name__ == "__main__":
    main(*sys.argv[1:])
