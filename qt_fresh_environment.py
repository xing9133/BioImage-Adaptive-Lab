"""CI-only clean Qt Essentials environment, independent of full Qt install."""
import os,sys,subprocess,venv
from pathlib import Path

def main():
    root=Path(".qt-essentials-ci").resolve()
    if root.exists():raise RuntimeError("Expected fresh virtual environment")
    venv.EnvBuilder(with_pip=True,system_site_packages=False).create(root)
    python=root/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    env=dict(os.environ,QT_QPA_PLATFORM="offscreen",PYTHONNOUSERSITE="1")
    for k in ("PYTHONPATH","PYTHONHOME","QT_PLUGIN_PATH","QT_QPA_PLATFORM_PLUGIN_PATH"):
        env.pop(k,None)
    def run(*args):subprocess.run([str(python),*args],env=env,check=True)
    run("-m","pip","install","-r","requirements-essentials.txt")
    run("-m","pip","check")
    run("qt_footprint.py","qt-essentials.json")
    run("-c","from importlib.metadata import distribution,PackageNotFoundError; from PySide6 import QtCore,QtGui,QtWidgets; import PySide6; print(PySide6.__file__,QtCore.qVersion()); assert all(str(__import__('pathlib').Path(m.__file__).resolve()).startswith(str(__import__('pathlib').Path(__import__('sys').prefix).resolve())) for m in (QtCore,QtGui,QtWidgets))")
    with Path("qt-essentials-environment.txt").open("w",encoding="utf-8") as f:subprocess.run([str(python),"-m","pip","freeze"],stdout=f,env=env,check=True)
    run("-m","unittest","discover","-s","tests","-v")
    run("workspace_layout_check.py","qt-essentials-layout")
if __name__=="__main__":main()
