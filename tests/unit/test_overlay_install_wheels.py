"""The auth-server overlay installs wheels without pip; the old dist-info must go so the new version is the only one."""

import importlib.util
import zipfile
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "docker" / "overlay_install_wheels.py"
_spec = importlib.util.spec_from_file_location("overlay_install_wheels", _SRC)
overlay = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(overlay)


def _wheel(directory: Path, name: str, version: str) -> Path:
    path = directory / f"{name}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{name}/__init__.py", f"VERSION = '{version}'\n")
        archive.writestr(
            f"{name}-{version}.dist-info/METADATA", f"Name: {name}\nVersion: {version}\n"
        )
    return path


def test_the_wheel_is_unpacked_into_purelib(tmp_path: Path):
    wheels, purelib = tmp_path / "wheels", tmp_path / "site"
    wheels.mkdir()
    purelib.mkdir()
    _wheel(wheels, "hvac", "2.4.0")
    assert overlay.install_wheels(str(wheels / "*.whl"), purelib) == ["hvac-2.4.0-py3-none-any.whl"]
    assert (purelib / "hvac" / "__init__.py").read_text() == "VERSION = '2.4.0'\n"
    assert (purelib / "hvac-2.4.0.dist-info" / "METADATA").is_file()


def test_the_older_dist_info_of_the_same_distribution_is_removed(tmp_path: Path):
    wheels, purelib = tmp_path / "wheels", tmp_path / "site"
    wheels.mkdir()
    (purelib / "dnspython-2.9.1.dist-info").mkdir(parents=True)
    (purelib / "dnspython-2.9.1.dist-info" / "METADATA").write_text("Version: 2.9.1\n")
    _wheel(wheels, "dnspython", "2.9.2")
    overlay.install_wheels(str(wheels / "*.whl"), purelib)
    assert sorted(p.name for p in purelib.glob("dnspython-*.dist-info")) == [
        "dnspython-2.9.2.dist-info"
    ]


def test_other_distributions_are_left_alone(tmp_path: Path):
    wheels, purelib = tmp_path / "wheels", tmp_path / "site"
    wheels.mkdir()
    (purelib / "pymongo-4.17.0.dist-info").mkdir(parents=True)
    _wheel(wheels, "dnspython", "2.9.2")
    overlay.install_wheels(str(wheels / "*.whl"), purelib)
    assert (purelib / "pymongo-4.17.0.dist-info").is_dir()


def test_no_wheels_installs_nothing(tmp_path: Path):
    assert overlay.install_wheels(str(tmp_path / "none" / "*.whl"), tmp_path) == []
