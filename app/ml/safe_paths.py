"""Filesystem boundaries for the ML entry points.

Roots are derived from installed code, never from CLI arguments.
Deploy the model and config directories as trusted, read-only mounts.
"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_ROOT = PROJECT_ROOT / "models"
DATA_ROOT = PROJECT_ROOT / "data"
CONFIG_ROOT = PROJECT_ROOT / "config"


def _root(directory):
    root = Path(directory).absolute()
    if root.resolve() != root:
        raise ValueError("Trusted root must not be a symlink")
    return root


def model_directory(requested, *, root=MODEL_ROOT):
    """Only the deployed model directory is permitted."""
    trusted = _root(root)
    if Path(requested).resolve() != trusted:
        raise ValueError("Model directory is outside the trusted location")
    return trusted


def approved_file(requested, *, root, suffix):
    """Validate the real path, including any symlink target, before reading."""
    trusted = _root(root)
    requested_path = Path(requested)
    if requested_path.suffix.lower() != suffix:
        raise ValueError("Unexpected file extension")
    candidate = requested_path.resolve(strict=False)
    if not candidate.is_relative_to(trusted):
        raise ValueError("File is outside the trusted location")
    if candidate.suffix.lower() != suffix:
        raise ValueError("Unexpected resolved file extension")

    # Use filesystem entries from the trusted tree as the actual read path.
    # User input is only used to compare against the existing entry names.
    selected = trusted
    for part in candidate.relative_to(trusted).parts:
        if not selected.is_dir():
            raise FileNotFoundError("Required ML file not found")
        selected = next(
            (entry for entry in selected.iterdir() if entry == selected / part),
            None,
        )
        if selected is None:
            raise FileNotFoundError("Required ML file not found")

    real = selected.resolve(strict=False)
    if real != candidate or not real.is_relative_to(trusted):
        raise ValueError("File location changed during validation")
    if not selected.is_file():
        raise FileNotFoundError("Required ML file not found")
    return selected


def model_file(root, filename):
    """Reject model symlinks, even if they point inside the model directory."""
    if filename not in {
        "isolation_forest.joblib", "priority_classifier.joblib",
        "detection_policy_v2.json", "priority_metadata.json",
    }:
        raise ValueError("Unexpected model filename")
    candidate = root / filename
    if candidate.is_symlink():
        raise ValueError("Model artifacts must not be symlinks")
    return approved_file(candidate, root=root, suffix=candidate.suffix)
