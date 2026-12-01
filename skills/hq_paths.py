"""Locate an HQ checkout and the files that live in it.

Resolution order for chart files and charts/check.py:

1. $CHARTS_HOME (the charts folder itself, not an HQ root)
2. $HQ_ROOT/charts (TARGET_ROOT is accepted as an alias of HQ_ROOT)
3. Walk up from the current working directory to a folder that looks like an HQ checkout
4. A clear error that names HQ_ROOT

Scripts never walk up from their own file path. HQ_ROOT must be an HQ checkout:
a tree with a charts/ folder (and usually accounts/, machines/, and decisions.md).
This plugin does not ship house charts, account profiles, or machine profiles.

check.py and machines/check.py may also fall back to the copies vendored in this
plugin after the HQ lookup, so a skill can still load the checker when the
checkout has the data files but not those scripts.
"""
from __future__ import annotations

import os
from pathlib import Path

HQ_ROOT_HINT = (
    "set HQ_ROOT to an HQ checkout (a tree with a charts/ folder), "
    "or set CHARTS_HOME to the charts folder"
)


class HQPathError(ValueError):
    """An HQ checkout or charts folder could not be resolved."""


def _env_path(name):
    val = os.environ.get(name)
    if not val:
        return None
    return Path(val).expanduser().resolve()


def is_hq_root(path):
    """True when path looks like an HQ checkout."""
    path = Path(path)
    charts = path / "charts"
    if not charts.is_dir():
        return False
    return (
        (path / "accounts").is_dir()
        or (path / "machines").is_dir()
        or (charts / "registry.json").is_file()
        or any(charts.glob("*.chart.json"))
    )


def hq_root(*, cwd=None, required=True):
    """The HQ checkout: $HQ_ROOT or $TARGET_ROOT, else a walk up from cwd."""
    for name in ("HQ_ROOT", "TARGET_ROOT"):
        env = _env_path(name)
        if env is not None:
            if not env.is_dir():
                raise HQPathError("%s=%s is not a folder; %s" % (name, env, HQ_ROOT_HINT))
            return env
    start = Path(cwd or Path.cwd()).resolve()
    for folder in (start, *start.parents):
        if is_hq_root(folder):
            return folder
    if required:
        raise HQPathError("no HQ checkout found from %s; %s" % (start, HQ_ROOT_HINT))
    return None


def charts_dir(*, cwd=None):
    """The charts folder: $CHARTS_HOME, else <hq_root>/charts."""
    env = _env_path("CHARTS_HOME")
    if env is not None:
        if not env.is_dir():
            raise HQPathError("CHARTS_HOME=%s is not a folder; %s" % (env, HQ_ROOT_HINT))
        return env
    root = hq_root(cwd=cwd)
    path = root / "charts"
    if not path.is_dir():
        raise HQPathError("no charts/ folder under %s; %s" % (root, HQ_ROOT_HINT))
    return path


def charts_file(name, *, cwd=None):
    """A file in the charts folder, or HQPathError naming HQ_ROOT."""
    folder = charts_dir(cwd=cwd)
    path = folder / name
    if path.is_file():
        return path
    raise HQPathError("%s is not in %s; %s" % (name, folder, HQ_ROOT_HINT))


def hq_subdir(name, *, cwd=None):
    """A folder under the HQ checkout, such as accounts/ or machines/."""
    root = hq_root(cwd=cwd)
    path = root / name
    if path.is_dir():
        return path
    raise HQPathError("no %s/ folder under %s; %s" % (name, root, HQ_ROOT_HINT))


def hq_file(*parts, cwd=None):
    """A file under the HQ checkout, such as decisions.md."""
    root = hq_root(cwd=cwd)
    path = root.joinpath(*parts)
    if path.is_file():
        return path
    raise HQPathError("%s is not under %s; %s" % (Path(*parts), root, HQ_ROOT_HINT))


def hq_script(*parts, vendored=None, cwd=None):
    """An HQ script such as charts/check.py or machines/check.py.

    For a path under charts/, $CHARTS_HOME is tried first (the file lives
    directly in that folder). Then $HQ_ROOT / walk-up, then an optional
    vendored plugin copy, then an error naming HQ_ROOT.
    """
    if parts and parts[0] == "charts":
        home = _env_path("CHARTS_HOME")
        if home is not None:
            path = home.joinpath(*parts[1:]) if len(parts) > 1 else home
            if path.is_file():
                return path
    root = hq_root(cwd=cwd, required=False)
    if root is not None:
        path = root.joinpath(*parts)
        if path.is_file():
            return path
    if vendored is not None:
        path = Path(vendored)
        if path.is_file():
            return path
    raise HQPathError("%s not found; %s" % (Path(*parts).as_posix(), HQ_ROOT_HINT))


def vendored_charts_check():
    """This plugin's copy of charts/check.py, if the skill is installed."""
    return Path(__file__).resolve().parent / "draft-chart" / "check.py"


def vendored_machines_check():
    """This plugin's copy of machines/check.py, if the skill is installed."""
    return Path(__file__).resolve().parent / "claude-accounts" / "machines" / "check.py"
