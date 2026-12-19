"""Install the pure-Python wheels staged by build_auth.sh into the auth image's venv.

The image has no pip, so each wheel is unpacked the way pip would, after removing the older
dist-info of the same distribution so that scanners and `importlib.metadata` see only the new version.
"""

import glob
import shutil
import sysconfig
import zipfile
from pathlib import Path


def install_wheels(wheel_glob: str, purelib: Path) -> list[str]:
    """Unpack every wheel matching the glob into purelib; return the installed file names."""
    installed = []
    for wheel in sorted(glob.glob(wheel_glob)):
        with zipfile.ZipFile(wheel) as archive:
            tops = {name.split("/")[0] for name in archive.namelist()}
            for top in (t for t in tops if t.endswith(".dist-info")):
                distribution = top.removesuffix(".dist-info").rsplit("-", 1)[0]
                for old in purelib.glob(f"{distribution}-*.dist-info"):
                    shutil.rmtree(old)
            archive.extractall(purelib)
        installed.append(Path(wheel).name)
    return installed


if __name__ == "__main__":
    for name in install_wheels("/tmp/wheels/*.whl", Path(sysconfig.get_paths()["purelib"])):
        print(f"installed {name}")
