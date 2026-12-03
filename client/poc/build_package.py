"""Build a versioned Windows player kit using the pinned upstream x64 ASI loader."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "0.2.12"
LOADER = "0fe291f24e3a15ea942fab8756e1fa89b4a8860ace1db604cfbfad5401a51e05"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--loader", type=Path, required=True)
    p.add_argument("--cmake", default="cmake")
    p.add_argument("--out", type=Path, default=ROOT / "dist")
    a = p.parse_args()
    if sha(a.loader) != LOADER:
        p.error("Expected the upstream Ultimate ASI Loader v10.0.5 x64 dinput8.dll.")
    if importlib.metadata.version("pyinstaller") != "6.16.0":
        p.error("Install PyInstaller 6.16.0 in the build environment.")
    build = ROOT / "build/poc-client"
    a.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        package = workspace / "kit"
        payload = package / "payload"
        licenses = package / "licenses"
        payload.mkdir(parents=True)
        licenses.mkdir()
        subprocess.run([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
            "--onefile", "--console", "--name", "SnowRunnerClient", "--paths", str(HERE.parent),
            "--paths", str(ROOT / "tools"),
            "--distpath", str(package), "--workpath", str(workspace / "work"),
            "--specpath", str(workspace), str(HERE / "manager.py")], check=True)
        helper_hash = sha(package / "SnowRunnerClient.exe")
        subprocess.run([a.cmake, "-S", str(HERE), "-B", str(build), "-A", "x64",
                        f"-DPICKUP_WITNESS_SHA256={helper_hash}"], check=True)
        subprocess.run([a.cmake, "--build", str(build), "--config", "Release"], check=True)
        shutil.copyfile(a.loader, payload / "dinput8.dll")
        shutil.copyfile(build / "Release/DedicatedLink.asi", payload / "DedicatedLink.asi")
        files = {f.name: sha(f) for f in payload.iterdir()}
        files["PickupWitness.exe"] = helper_hash
        (payload / "files.json").write_text(json.dumps(files, indent=2))
        shutil.copyfile(HERE / "README.md", package / "README.md")
        shutil.copyfile(HERE / "Setup.cmd", package / "Setup.cmd")
        shutil.copyfile(HERE / "Connect.cmd", package / "Connect.cmd")
        shutil.copyfile(HERE / "UAL-LICENSE.txt", licenses / "Ultimate-ASI-Loader.txt")
        shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
        dist = importlib.metadata.distribution("pyinstaller")
        license_file = next(f for f in dist.files if f.name.lower() == "copying.txt")
        shutil.copyfile(dist.locate_file(license_file), licenses / "PyInstaller.txt")
        output = a.out / f"SnowRunner-Dedicated-Client-{VERSION}-win64.zip"
        staged = workspace / "release.zip"
        with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(package.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(package).as_posix())
        shutil.copyfile(staged, output)
        print(f"{output}\nSHA256 {sha(output)}")


if __name__ == "__main__":
    main()
