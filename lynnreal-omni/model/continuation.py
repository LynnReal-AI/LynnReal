"""Local AV continuation across an H3 block boundary, no frozen output frames."""
import torch


def predict_head(history, cells):
    """Predict phases 2,3,4 from the immediately preceding 0,1.

    Fit a small shared channel map on the two complete 17-frame blocks.
    No spatial coordinates, opening image or network parameters are used.
    """
    z = history.float().reshape(12, cells, 24, 4).permute(0, 1, 3, 2).reshape(12, -1, 24)
    pair = lambda a: torch.cat((z[a], z[a+1]), dim=-1)
    x = torch.cat((pair(0), pair(5)))
    y = torch.cat((z[2:5], z[7:10]), dim=1).transpose(0,1).reshape(len(x),72)
    xm, ym = x.mean(0), y.mean(0)
    x = x - xm
    cov = x.T @ x / len(x)
    ridge = .025 * cov.diag().mean().clamp_min(1.e-4)
    A = torch.linalg.solve(cov + torch.eye(48, device=x.device)*ridge, (x.T @ (y-ym))/len(x))
    estimate = (pair(10)-xm) @ A + ym
    return estimate.view(cells,4,3,24).permute(2,0,3,1).reshape(-1,96)


def initialize(x, history, cells):
    """Use a weak partial noise schedule, with one shared clock for all future grids.

    Use only the recent block for composition. The five positions are distinct
    phases of the H3 codec. Suppress the high-frequency component of the prior
    so the denoiser is free to synthesize fine texture.
    """
    n, remainder = divmod(len(x), cells)
    assert n % 5 == 0 and remainder == 0
    head = predict_head(history, cells)
    prior = torch.cat((head, history[-2*cells:])).reshape(5,cells,24,4)
    prior = torch.lerp(prior.mean(-1, keepdim=True), prior, .28)
    # Preserve synchronous denoising of every video grid in a window.
    # The initial signal uses only 3.5 percent of the recent phase estimate.
    start = x.new_full((len(x),1), .035)
    x.lerp_(prior.reshape(-1,96).repeat(n//5,1), start)
    return start
