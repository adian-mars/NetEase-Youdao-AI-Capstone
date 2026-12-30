from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
def make(name,paths):
    with ZipFile(name,"w",ZIP_DEFLATED) as out:
        for path in paths:
            p=Path(path)
            assert p.is_file() and not p.is_symlink()
            out.write(p,p.name)
    with ZipFile(name) as inp:
        assert inp.testzip() is None
        print(name,len(inp.namelist()),Path(name).stat().st_size)
make("GamePulse_Demo.zip",["GamePulse_Cases.html","GamePulse_Cross.html","GamePulse_Guest.html","GamePulse_Talk.html","GamePulse_Results.html","GamePulse_Report.md"])
files=[*Path(".").glob("*.py"),*Path(".").glob("*.cjs"),*Path(".").glob("*.cmd"),
       "GamePulse_Guide.md","GamePulse_Report.md","NEXT_STEPS.md","README.md","requirements.txt",
       "desk.html","annotate.html","blind_template.html","review.html","cases.html","template.html","backloggd_template.html","review_cases_template.html","GamePulse_Cases.html",
       "compose.yaml","GamePulse_Results.html",".gitignore","GamePulse_Talk.html","GamePulse_Cross.html","GamePulse_Guest.html"]
make("GamePulse_Source.zip",files)

make("GamePulse_LAN.zip",["lan_demo.py","Start_LAN.cmd","Stop_LAN.cmd","GamePulse_Static.zip","GamePulse_Guide.md"])
