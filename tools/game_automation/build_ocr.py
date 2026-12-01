"""Build the local, image-only Windows OCR adapter with the installed SDK."""
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    metadata = Path(os.environ["ProgramFiles(x86)"]) / "Windows Kits/10/UnionMetadata"
    versions = [d for d in metadata.iterdir() if d.name[:1].isdigit()]
    sdk = max(versions, key=lambda d: tuple(map(int, d.name.split("."))))
    destination = Path(os.environ["LOCALAPPDATA"]) / "Temp/SnowRunnerGameAutomation/MenuOcr.exe"
    destination.parent.mkdir(exist_ok=True)
    source = Path(__file__).with_name("MenuOcr.cs").resolve()
    with tempfile.TemporaryDirectory(dir=destination.parent) as build:
        output = Path(build) / destination.name
        references = [sdk / "Windows.winmd", framework / "System.Runtime.WindowsRuntime.dll",
                      framework / "System.Runtime.dll", framework / "System.Web.Extensions.dll"]
        subprocess.run([str(framework / "csc.exe"), "/nologo", "/target:exe", f"/out:{output}",
                        *(f"/r:{ref}" for ref in references), str(source),
                        str(source.with_name("Foreground.cs"))], check=True)
        output.replace(destination)
    print(destination)


if __name__ == "__main__":
    main()
