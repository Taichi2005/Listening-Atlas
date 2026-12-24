"""Recreate the GitHub package's selected CPython 3.13.17 Windows AMD64 runtime.
No downloads, no personal files. Microsoft Visual C++ runtime must be installed
from Microsoft separately if absent. Do not redistribute separate VC runtime DLLs.
"""
import os,struct,sys,shutil,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
base=Path(sys.base_prefix)
dest=HERE.parent/"src"/"runtime"
if os.name!="nt" or sys.version_info[:3]!=(3,13,17) or struct.calcsize("P")!=8:raise SystemExit("Use official CPython 3.13.17 Windows x64.")
if dest.exists():raise SystemExit("Runtime already exists; use a fresh checkout/build directory.")
def names(file):
    v=(HERE/file).read_text(encoding="ascii").splitlines()
    if not v or any(not n or Path(n).is_absolute() or any(x in ("",".","..") for x in n.split("/")) or "\\" in n or ":" in n for n in v):raise ValueError("Invalid runtime manifest")
    return v
binary=names("runtime-files.txt");stdlib=names("stdlib-files.txt")
if any("vcruntime" in n.lower() for n in binary):raise ValueError("Microsoft VC runtime must be installed separately")
dest.mkdir()
for n in binary:
    src=base/n;out=dest/n
    if not src.is_file():raise FileNotFoundError(n)
    out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,out)
with zipfile.ZipFile(dest/"python313.zip","w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for n in stdlib:
        p=base/"Lib"/n
        if not p.is_file():raise FileNotFoundError(n)
        z.write(p,n)
(dest/"python313._pth").write_text("python313.zip\n.\nDLLs\n..\n",encoding="ascii")
print("Runtime prepared. Keep third-party-notices and THIRD_PARTY_NOTICES.md with the distribution.")

