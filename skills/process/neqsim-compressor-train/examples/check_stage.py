"""Call after the stage recycle calculation has converged."""

from compressor_train import require_map


def check_stage(compressor):
    """Read the NeqSim chart result without estimating a surrogate limit."""
    return require_map(compressor.getOperatingPointResult())
