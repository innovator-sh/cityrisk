"""Split helpers that keep leakage out (§8.1, §8.2, §9.1; E3, D-014, D-024).

Three rules this module enforces, one per model:

* **HAI** -- fixed file roles: ``train1-3`` fit, ``test1-3`` LR calibration,
  ``test4-5`` held-out test. Never mixed (§8.1).
* **MSU** -- split *by file*. Rows are autocorrelated, so a random row split
  leaks; and the files used to calibrate the LR table must be disjoint from
  the files P5 replays (D-014).
* **CVE** -- a *time* split: train 2019-2022, validate 2023, test 2024. No
  k-fold (E3), and no post-publication feature (EPSS, KEV dates).

The predicates here are also what `scripts/verify_ml_artifacts.py` and
`tests/test_ml_splits.py` check against ``models/splits.json``, so a drop can
be verified in CI without ever shipping the datasets (D-024).
"""

from __future__ import annotations

from typing import Any

#: Fixed HAI file roles (§8.1).
HAI_ROLES: dict[str, tuple[str, ...]] = {
    "fit": ("train1", "train2", "train3"),
    "calib": ("test1", "test2", "test3"),
    "test": ("test4", "test5"),
}

#: Feature-name fragments that would leak the CVE label (§9.1, E7).
FORBIDDEN_CVE_FEATURE_SUBSTRINGS = ("epss", "kev")


def assert_disjoint(**groups: Any) -> None:
    """Raise ``ValueError`` if any two named groups share a member.

    ``assert_disjoint(fit=[...], calib=[...], test=[...])``
    """
    names = list(groups)
    for i, a in enumerate(names):
        set_a = set(groups[a])
        for b in names[i + 1:]:
            overlap = sorted(set_a & set(groups[b]))
            if overlap:
                raise ValueError(f"{a} and {b} share {len(overlap)} member(s): {overlap}")


def group_split_is_clean(train_groups: Any, test_groups: Any) -> bool:
    """True when no group (file) appears on both sides of a split."""
    return not (set(train_groups) & set(test_groups))


def check_hai_roles(splits: Any) -> None:
    """Validate the ``hai`` block of ``models/splits.json`` against §8.1."""
    for role, expected in HAI_ROLES.items():
        got = tuple(splits.get(role, ()))
        if got != expected:
            raise ValueError(f"hai.{role} must be {list(expected)}, got {list(got)}")
    assert_disjoint(**{r: splits[r] for r in HAI_ROLES})


def check_msu_group_split(train_files: Any, test_files: Any) -> None:
    """Validate that MSU train and held-out files do not overlap (§8.2, D-014)."""
    if not train_files or not test_files:
        raise ValueError("msu split needs at least one train file and one test file")
    assert_disjoint(train_files=train_files, test_files=test_files)


def check_cve_time_split(train_published_max: str, test_published_min: str) -> None:
    """Validate a strict time split: every train row predates every test row (E3)."""
    if not (train_published_max < test_published_min):
        raise ValueError(
            "cve time split leaks: train_published_max "
            f"({train_published_max}) must be < test_published_min ({test_published_min})"
        )


def check_cve_features(features: Any) -> None:
    """Reject any CVE feature name that smuggles in a post-publication signal."""
    bad = [
        f for f in features
        if any(token in str(f).lower() for token in FORBIDDEN_CVE_FEATURE_SUBSTRINGS)
    ]
    if bad:
        raise ValueError(f"cve features must not use post-publication signals: {bad}")


def time_split(
    frame: Any,
    date_column: str = "published",
    train_years: tuple[int, ...] = (2019, 2020, 2021, 2022),
    val_years: tuple[int, ...] = (2023,),
    test_years: tuple[int, ...] = (2024,),
) -> dict[str, Any]:
    """Split a CVE frame by publication year (§9.1, E3).

    Returns ``{"train", "val", "test"}`` frames. Rows outside the named years
    are dropped, and the result is asserted to carry no overlap in time.
    """
    import pandas as pd

    if date_column not in frame.columns:
        raise ValueError(f"frame has no {date_column!r} column")
    year = pd.to_datetime(frame[date_column]).dt.year
    parts = {
        "train": frame[year.isin(train_years)],
        "val": frame[year.isin(val_years)],
        "test": frame[year.isin(test_years)],
    }
    for name, part in parts.items():
        if part.empty:
            raise ValueError(f"cve {name} split is empty; check the year ranges")
    check_cve_time_split(
        str(pd.to_datetime(parts["train"][date_column]).max().date()),
        str(pd.to_datetime(parts["test"][date_column]).min().date()),
    )
    return parts


def stratified_group_folds(groups: Any, labels: Any, n_splits: int = 4, seed: int = 42) -> Any:
    """Yield ``(train_idx, test_idx)`` keeping every group on one side only.

    Thin wrapper over ``StratifiedGroupKFold`` so the import of scikit-learn
    stays inside collaborator-side code: our runtime must start without it
    (D-025).
    """
    from sklearn.model_selection import StratifiedGroupKFold

    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    return splitter.split(X=range(len(list(groups))), y=labels, groups=groups)
