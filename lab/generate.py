"""Build six private, offline tests in a new directory."""
from pathlib import Path
import subprocess, sys, tempfile, json
root=Path(__file__).resolve().parent
files=[Path(x).resolve(strict=True) for x in sys.argv[1:]]
if len(files)!=3:raise SystemExit("Expected three stereo FLAC files, 44.1 kHz, 16 bit, >= 93 s")
out=Path("local-tests")
if out.exists():raise SystemExit("Move local-tests first")
with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)/"work"
    work.mkdir()
    for name in ("spec","build","ladder"):
        subprocess.run([sys.executable,root/(name+".py"),*files],cwd=tmp,check=True)
    stats=[json.loads((work/f"spec{i}.json").read_text()) for i in range(3)]
    audio=(work/"audio.json").read_text()
    out.mkdir()
    for src in (root/"templates").glob("*.html.in"):
        payload={"spectra.html":json.dumps(stats),"Three.html":(work/"ladder.json").read_text()}.get(src.stem,audio)
        (out/src.stem).write_text(src.read_text(encoding="utf-8").replace("__LOCAL_JSON__",payload),encoding="utf-8")
