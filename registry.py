"""Local immutable algorithm registry; imported code is quarantined."""
import argparse
import csv
import hashlib
import io
import json
import platform
import re
import sqlite3
import subprocess
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

SOURCE_FILES = ("engine.py", "algorithms/__init__.py", "algorithms/seed.py", "algorithms/ihc_legacy.py")
DEPS = ("numpy", "scipy", "scikit-image", "opencv-python-headless", "tifffile", "Pillow", "pandas")
LIMIT = 2 * 1024 * 1024
KINDS = ("migration", "invasion", "nc", "ihc")

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def stamp():
    return datetime.now(timezone.utc).isoformat()

def environment():
    return {"python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
            "dependencies": {name: version(name) for name in DEPS}}

def inspect_bundle(blob):
    if len(blob) > LIMIT:
        raise ValueError("算法包超过大小限制")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        infos = z.infolist()
        expected = {"manifest.json", *SOURCE_FILES}
        if len(infos) != len(expected) or {x.filename for x in infos} != expected:
            raise ValueError("算法包文件清单不符合规范")
        if sum(x.file_size for x in infos) > LIMIT:
            raise ValueError("解压大小超过限制")
        if any(x.flag_bits & 1 for x in infos):
            raise ValueError("不接受加密算法包")
        m = json.loads(z.read("manifest.json"))
        if not isinstance(m, dict) or set(m) != {"schema", "kind", "version", "name", "scope", "warning", "parameters", "environment", "files"}:
            raise ValueError("算法清单格式无效")
        if m["schema"] != 1 or m["kind"] not in KINDS or not isinstance(m["parameters"], dict):
            raise ValueError("不支持的算法包")
        for k in ("version", "name", "scope", "warning"):
            if not isinstance(m[k], str) or not m[k]:
                raise ValueError("算法清单缺少文本字段")
        if not isinstance(m["environment"], dict) or not isinstance(m["files"], dict) or set(m["files"]) != set(SOURCE_FILES):
            raise ValueError("运行环境或源码清单无效")
        contents = {name: z.read(name) for name in SOURCE_FILES}
        if any(digest(data) != m["files"][name] for name, data in contents.items()):
            raise ValueError("源码校验失败")
        return digest(canonical(m)), m, contents

def build_bundle(kind, item, source_root):
    if kind not in KINDS:
        raise ValueError("未知算法")
    source_root = Path(source_root)
    contents = {name: (source_root / name).read_bytes() for name in SOURCE_FILES}
    m = {"schema": 1, "kind": kind, "version": item["version"], "name": item["name"], "scope": item["scope"],
         "warning": item["warning"], "parameters": item["params"], "environment": environment(),
         "files": {name: digest(data) for name, data in contents.items()}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", canonical(m))
        for name, data in contents.items():
            z.writestr(name, data)
    return buf.getvalue()

class Registry:
    def __init__(self, root=None):
        self.root = Path(root or Path.home() / ".bioimage-adaptive-lab").resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "registry.sqlite3"
        with self.connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS packages (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, manifest TEXT NOT NULL, archive BLOB NOT NULL,
                    trusted INTEGER NOT NULL DEFAULT 0, frozen INTEGER NOT NULL DEFAULT 0,
                    evidence TEXT, created TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS active (
                    kind TEXT PRIMARY KEY, package_id TEXT NOT NULL REFERENCES packages(id)
                );
            """)

    @contextmanager
    def connect(self):
        c = sqlite3.connect(self.db, timeout=15)
        try:
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            with c:
                yield c
        finally:
            c.close()

    def _register(self, blob, trusted=False):
        pid, m, _ = inspect_bundle(blob)
        with self.connect() as c:
            c.execute("INSERT OR IGNORE INTO packages(id,kind,manifest,archive,trusted,created) VALUES(?,?,?,?,?,?)",
                      (pid, m["kind"], canonical(m).decode(), blob, int(trusted), stamp()))
            if trusted:
                # Only capture from the installed, reviewed application promotes a package.
                c.execute("UPDATE packages SET trusted=1,archive=? WHERE id=?", (blob, pid))
        return pid

    def capture(self, kind):
        from algorithms.seed import CATALOG
        return self._register(build_bundle(kind, CATALOG[kind], Path(__file__).resolve().parent), trusted=True)

    def import_bundle(self, path):
        path = Path(path)
        if path.stat().st_size > LIMIT:
            raise ValueError("算法包超过大小限制")
        return self._register(path.read_bytes(), trusted=False)

    def get(self, pid):
        if not isinstance(pid, str) or not re.fullmatch(r"[0-9a-f]{64}", pid):
            raise ValueError("需要完整算法包 ID")
        with self.connect() as c:
            row = c.execute("SELECT * FROM packages WHERE id=?", (pid,)).fetchone()
        if row is None:
            raise ValueError("算法包不存在")
        real_id, m, _ = inspect_bundle(row["archive"])
        if real_id != pid or canonical(m).decode() != row["manifest"] or m["kind"] != row["kind"]:
            raise ValueError("本地算法包完整性校验失败")
        return dict(row)

    def list(self):
        with self.connect() as c:
            rows = c.execute("SELECT p.id,p.kind,p.manifest,p.trusted,p.frozen,p.evidence,p.created,"
                             "CASE WHEN a.package_id=p.id THEN 1 ELSE 0 END AS active "
                             "FROM packages p LEFT JOIN active a ON a.kind=p.kind ORDER BY p.created DESC").fetchall()
        return [dict(r) for r in rows]

    def export(self, pid, path):
        row = self.get(pid)
        with Path(path).open("xb") as f:
            f.write(row["archive"])

    def freeze(self, pid, evidence, note):
        row = self.get(pid)
        if not row["trusted"]:
            raise ValueError("外部算法处于隔离区，不能直接冻结或执行")
        if not note.strip():
            raise ValueError("必须记录人工审核意见")
        evidence = Path(evidence)
        if not evidence.is_file() or not evidence.stat().st_size:
            raise ValueError("必须提供非空的本地审核记录")
        manifest=json.loads(row["manifest"])
        if manifest["version"].startswith("adaptive-"):
            from comparison import check_freeze_report
            check_freeze_report(self,pid,evidence)
        with evidence.open("rb") as f:
            h = hashlib.file_digest(f, "sha256").hexdigest()
        record = canonical({"note": note.strip(), "evidence_sha256": h, "evidence_name": evidence.name,
                            "reviewed_at": stamp(), "accuracy_certified": False}).decode()
        with self.connect() as c:
            # Frozen records are immutable; new content requires a new package ID.
            if not c.execute("UPDATE packages SET frozen=1,evidence=? WHERE id=? AND frozen=0 AND trusted=1",
                             (record,pid)).rowcount:
                raise ValueError("该版本已经冻结")

    def activate(self, pid):
        row = self.get(pid)
        if not row["trusted"] or not row["frozen"]:
            raise ValueError("仅可启用已冻结的本地可信算法")
        with self.connect() as c:
            c.execute("INSERT INTO active(kind,package_id) VALUES(?,?) ON CONFLICT(kind) DO UPDATE SET package_id=excluded.package_id",
                      (row["kind"],pid))

    def active(self, kind):
        with self.connect() as c:
            row = c.execute("SELECT package_id FROM active WHERE kind=?", (kind,)).fetchone()
        if not row:
            raise ValueError("该实验类型没有已启用的冻结算法")
        return row[0]

    def lock_project(self, project, kind, pid=None):
        project = Path(project).resolve()
        if any((project/f).exists() for f in ("external-lock.json","specialist-lock.json")):raise ValueError("目录已被外部算法占用")
        pid = pid or self.active(kind)
        row = self.get(pid)
        if row["kind"] != kind or not row["trusted"] or not row["frozen"]:
            raise ValueError("项目只能锁定同类型、可信且已冻结的算法")
        project.mkdir(parents=True, exist_ok=True)
        path = project / "algorithm-lock.json"
        lock = {"schema":1, "kind":kind, "package_id":pid, "created":stamp()}
        try:
            with path.open("x", encoding="utf-8") as f:
                json.dump(lock,f,ensure_ascii=False,indent=2)
        except FileExistsError:
            old = self.project_lock(project)
            if old["kind"] != kind or old["package_id"] != pid:
                raise ValueError("项目已锁定其他版本；新版本必须建立独立重分析项目")
            return old
        return lock

    def project_lock(self, project):
        if any((Path(project)/f).exists() for f in ("external-lock.json","specialist-lock.json")):raise ValueError("项目锁冲突")
        lock = json.loads((Path(project) / "algorithm-lock.json").read_text(encoding="utf-8"))
        if lock.get("schema") != 1 or lock.get("kind") not in KINDS:
            raise ValueError("项目锁定记录无效")
        row = self.get(lock["package_id"])
        if row["kind"] != lock["kind"] or not row["trusted"] or not row["frozen"]:
            raise ValueError("锁定算法不再可用")
        return lock

    def run_project(self, project, paths, progress=lambda *args:None):
        project = Path(project).resolve()
        lock = self.project_lock(project)
        dest = project / "runs" / uuid.uuid4().hex
        return self._run_snapshot(lock,paths,dest,progress)

    def run_trial(self,pid,paths,destination,progress=lambda *args:None):
        row=self.get(pid)
        if not row["trusted"]:raise ValueError("外部代码仍处于隔离区")
        lock={"schema":1,"kind":row["kind"],"package_id":pid,"created":stamp(),"purpose":"candidate_trial"}
        return self._run_snapshot(lock,paths,Path(destination)/uuid.uuid4().hex,progress)

    def _run_snapshot(self,lock,paths,dest,progress):
        row = self.get(lock["package_id"])
        if not row["trusted"]:raise ValueError("算法未获执行许可")
        pid,m,contents = inspect_bundle(row["archive"])
        if m["environment"] != environment():
            raise ValueError("当前Python/依赖/平台与冻结环境不一致；请恢复原环境后再运行")
        paths = [Path(p).resolve(strict=True) for p in paths]
        if not paths:
            raise ValueError("未选择图像")
        dest.mkdir(parents=True, exist_ok=False)
        (dest / "algorithm-lock.json").write_bytes(canonical(lock))
        (dest / "manifest.json").write_bytes(canonical(m))
        # This is process separation, NOT a security sandbox. Only trusted local snapshots are executable.
        with tempfile.TemporaryDirectory(prefix="bioimage-locked-") as tmp:
            tmp = Path(tmp)
            for name,data in contents.items():
                p=tmp/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(data)
            bootstrap = "import sys,runpy; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module('engine',run_name='__main__')"
            cmd = [sys.executable,"-I","-u","-c",bootstrap,str(tmp),lock["kind"],str(dest),*[str(p) for p in paths]]
            with (dest / "execution.log").open("w",encoding="utf-8") as log:
                with subprocess.Popen(cmd,cwd=tmp,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                      text=True,encoding="utf-8",errors="replace") as proc:
                    for line in proc.stdout:
                        log.write(line)
                        parts=line.split()
                        if len(parts)==3 and parts[0].isdigit() and parts[1].isdigit() and parts[2] in ("OK","ERROR"):
                            progress(int(parts[0]),int(parts[1]),{"status":parts[2]})
                    code=proc.wait()
        runs=list(dest.glob("run-*/summary.csv"))
        if code not in (0,1) or len(runs)!=1:
            raise RuntimeError("锁定算法运行失败，详见 "+str(dest/"execution.log"))
        with runs[0].open(encoding="utf-8-sig",newline="") as f:
            rows=list(csv.DictReader(f))
        if len(rows)!=len(paths):
            raise RuntimeError("分析未完整结束，禁止作为正式结果")
        return runs[0].parent,rows

def main():
    p=argparse.ArgumentParser(description="Local algorithm registry")
    p.add_argument("--registry",type=Path)
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("list")
    s=sub.add_parser("capture"); s.add_argument("kind",choices=KINDS)
    s=sub.add_parser("import"); s.add_argument("path",type=Path)
    s=sub.add_parser("export"); s.add_argument("id"); s.add_argument("path",type=Path)
    s=sub.add_parser("freeze"); s.add_argument("id"); s.add_argument("evidence",type=Path); s.add_argument("--note",required=True)
    s=sub.add_parser("activate"); s.add_argument("id")
    s=sub.add_parser("lock"); s.add_argument("project",type=Path); s.add_argument("kind",choices=KINDS); s.add_argument("--id")
    s=sub.add_parser("run"); s.add_argument("project",type=Path); s.add_argument("images",nargs="+",type=Path)
    a=p.parse_args(); r=Registry(a.registry)
    if a.cmd=="list": print(json.dumps(r.list(),ensure_ascii=False,indent=2))
    elif a.cmd=="capture": print(r.capture(a.kind))
    elif a.cmd=="import": print(r.import_bundle(a.path))
    elif a.cmd=="export": r.export(a.id,a.path)
    elif a.cmd=="freeze": r.freeze(a.id,a.evidence,a.note)
    elif a.cmd=="activate": r.activate(a.id)
    elif a.cmd=="lock": print(json.dumps(r.lock_project(a.project,a.kind,a.id),ensure_ascii=False))
    elif a.cmd=="run":
        root,rows=r.run_project(a.project,a.images,lambda i,n,row:print(i,n,row["status"]))
        print(root)
        return int(any(x["status"]!="OK" for x in rows))
    return 0

if __name__=="__main__":
    sys.exit(main())
