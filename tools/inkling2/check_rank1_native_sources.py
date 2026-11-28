from pathlib import Path
import os as _os, sys as _sys
_repo = Path(__file__).resolve().parents[2]
_sys.path.insert(0, str(_repo))
import subprocess,re,os
root=_repo
(root / "atomicchat-adapter").mkdir(exist_ok=True)
build=root/"build-rank1-sm89"
ninja=_os.environ.get("NINFER_RANK1_NINJA", "ninja")
for f in ("src/models/CMakeFiles/ninfer_model_runtime.dir/inkling2/executor.cpp.obj",
          "src/models/CMakeFiles/ninfer_model_loading.dir/inkling2/model.cpp.obj"):
    cmd=subprocess.check_output([ninja,"-C",str(build),"-t","commands",f],text=True).splitlines()[-1]
    cmd=re.sub(r" /Fo\S+| /Fd\S+| /FS| /showIncludes| -c ", " ",cmd)
    cmd=cmd.replace(" /nologo"," /nologo /Zs")
    print("SYNTAX",f,flush=True)
    subprocess.run(cmd,cwd=build,check=True)
    print("PASS",f,flush=True)
