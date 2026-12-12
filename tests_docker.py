"""Real Docker integration; only synthetic input. Run in a disposable Linux CI VM."""
import numpy as np
from external_protocol import request,decode_result
from external_runner import backend,execute

def main():
    prefix,image=backend()
    a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,0]=255
    source="import numpy as np\ndef analyze(image, params):\n    m=(image[:,:,0]>100).astype(np.uint8)*255\n    return {'summary':{'area':int((m>0).sum())},'objects':[],'mask':m}\n"
    raw=execute(prefix,image,request(a,source,{}))
    s,_,m=decode_result(raw,a.shape,{"area":"px2"})
    assert s["area"]==16 and int((m>0).sum())==16
    # Probe from inside disposable CI container, bypassing static review only for tests.
    probe="import os,socket,numpy as np\ndef analyze(image, params):\n    assert os.getuid()==65532\n    assert not os.path.exists('/var/run/docker.sock')\n    try:\n        open('/opt/bioimage/test-write','w')\n    except OSError: pass\n    else: raise RuntimeError('writable root')\n    try:\n        socket.create_connection(('1.1.1.1',443),timeout=1)\n    except OSError: pass\n    else: raise RuntimeError('network accessible')\n    return {'summary':{'area':0},'objects':[],'mask':np.zeros(image.shape[:2],np.uint8)}\n"
    decode_result(execute(prefix,image,request(a,probe,{})),a.shape,{"area":"px2"})
    try:execute(prefix,image,request(a,"def analyze(image, params):\n    while True: pass\n",{}),timeout=5)
    except TimeoutError:pass
    else:raise AssertionError("timeout not enforced")
    print("Docker synthetic analysis, non-root, read-only root, no socket/network, timeout: passed")

    # Verify actual package import -> quarantine -> explicit review -> validated result.
    import tempfile,io,zipfile,json
    from pathlib import Path
    from PIL import Image
    from registry import Registry,digest
    from engine import sha
    from extension_review import import_external
    from external_runner import run_external
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);registry=Registry(root/"registry")
        manifest={"schema":1,"algorithm_id":"synthetic_red_mask","name":"Synthetic red mask",
                  "version":"0.1","input":"rgb8_array_v1","metrics":{"area":"px2"},
                  "dependencies":["numpy"],"scope":"synthetic only","source_sha256":digest(source.encode())}
        package=root/"algorithm.zip"
        with zipfile.ZipFile(package,"w") as z:
            z.writestr("manifest.json",json.dumps(manifest));z.writestr("algorithm.py",source);z.writestr("README.md","Synthetic fixture")
        report=import_external(registry,package)
        assert not report["flags"] and not report["execution_allowed"]
        path=root/"field.png";Image.fromarray(a).save(path)
        result,rows=run_external(registry,report["id"],[path],root/"out",{},"Synthetic CI fixture only")
        trial=json.loads((result/"trial.json").read_text(encoding="utf-8"))
        assert trial["status"]=="COMPLETE" and trial["expected_fields"]==1
        assert trial["manifest"]==manifest and trial["runner_image_id"]==image
        assert rows[0]["metric_area"]==16 and rows[0]["mask_sha256"]==sha(result/"001/mask.png")
        assert not registry.list()
        print("External package import, isolated execution, output integrity and no promotion: passed")
        from external_freeze import freeze_external,lock_external,run_frozen_external
        fid=freeze_external(registry,report["id"],result/"trial.json","Synthetic workflow only")
        project=root/"project";lock_external(registry,fid,project)
        out,again=run_frozen_external(registry,project,[path])
        assert again[0]["metric_area"]==16
        assert json.loads((out/"trial.json").read_text(encoding="utf-8"))["freeze_id"]==fid
        assert not registry.list()
        print("External freeze and locked container reuse: passed")


def specialist_trials():
    import tempfile,json
    from pathlib import Path
    from PIL import Image
    from registry import Registry
    from specialist_packages import build
    from extension_review import import_external
    from external_runner import run_external
    from external_freeze import freeze_external,lock_external,run_frozen_external
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);registry=Registry(root/"registry")
        a=np.zeros((64,64,3),np.uint8);a[5:10,5:10,1]=160;a[30:34,30:34,1]=200;a[0,0,1]=220
        p=root/"fluorescence.png";Image.fromarray(a).save(p)
        b=np.full((64,64,3),255,np.uint8);b[20:28,20:28]=[100,60,30]
        q=root/"ihc.png";Image.fromarray(b).save(q)
        for kind,source,params in (
            ("bodipy_droplets",p,{"threshold":100}),
            ("ihc_nuclear",q,{"dab_threshold":0}),
            ("ihc_dab_area",q,{"dab_threshold":0,"tissue_threshold":.1})):
            package=root/(kind+".zip");build(kind,package)
            report=import_external(registry,package)
            out,rows=run_external(registry,report["id"],[source],root/"out",params,"Analytic synthetic fixture only")
            assert rows[0]["status"]=="OK",rows[0]
            assert json.loads((out/"trial.json").read_text(encoding="utf-8"))["status"]=="COMPLETE"
            if kind=="bodipy_droplets":
                assert rows[0]["metric_droplet_count"]==2
                assert rows[0]["metric_positive_area_px2"]==41
                assert rows[0]["metric_integrated_intensity"]==7200
                fid=freeze_external(registry,report["id"],out/"trial.json","Synthetic technical reuse, not biological validation")
                project=root/"bodipy_project";lock_external(registry,fid,project)
                _,again=run_frozen_external(registry,project,[source])
                for key in ("metric_droplet_count","metric_positive_area_px2","metric_integrated_intensity"):
                    assert again[0][key]==rows[0][key]
            elif kind=="ihc_nuclear":
                assert rows[0]["metric_total_nuclei"]>0
                assert rows[0]["metric_positive_nuclei"]<=rows[0]["metric_total_nuclei"]
            else:
                assert rows[0]["metric_positive_area_px2"]==64
                assert rows[0]["metric_positive_percent_tissue"]==100
            print(kind+": real container synthetic fixture passed")
        assert not registry.list()


def fluorescence_trials():
    import tempfile
    from pathlib import Path
    from PIL import Image
    from registry import Registry
    from specialist_packages import build
    from extension_review import import_external
    from external_runner import run_external
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);reg=Registry(root/"db")
        a=np.zeros((8,8,3),np.uint8);a[1:5,1:5,1]=100;a[3:5,3:7,0]=80;a[:2,:,2]=60
        p=root/"field.png";Image.fromarray(a).save(p)
        for kind,params,key,value in (
            ("fluorescence_mfi",dict(channel=1,threshold=50,background=0),"metric_positive_area_px2",16),
            ("filipin",dict(channel=2,threshold=50,background=0),"metric_positive_area_px2",16),
            ("tissue_dual",dict(channel_a=1,channel_b=0,threshold_a=50,threshold_b=50,min_area_a=1,min_area_b=1,background_a=0,background_b=10),"metric_overlap_area_px2",4)):
            pkg=root/(kind+".zip");build(kind,pkg)
            report=import_external(reg,pkg)
            _,rows=run_external(reg,report["id"],[p],root/"out",params,"Synthetic fixture only")
            assert rows[0]["status"]=="OK",rows
            assert rows[0][key]==value,rows
            print(kind+": container fixture passed")


def morphology_trials():
    import tempfile
    from pathlib import Path
    from PIL import Image
    from registry import Registry
    from specialist_packages import build
    from extension_review import import_external
    from external_runner import run_external
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);reg=Registry(root/"db")
        a=np.zeros((32,32,3),np.uint8)
        a[3:6,3:6,0]=100;a[3:6,3:6,1]=100;a[10:13,10:13,0]=100
        b=np.zeros_like(a);b[5,3:9,0]=100;b[10:20,15,1]=100;b[15,10:21,1]=100
        p=root/"lc3.png";q=root/"morph.png";Image.fromarray(a).save(p);Image.fromarray(b).save(q)
        for kind,src,params,key,value in (
            ("tandem_lc3",p,dict(red_channel=0,green_channel=1,red_threshold=50,green_threshold=50,min_area=3,max_area=100,overlap_fraction=.5),"metric_dual_positive_puncta",1),
            ("mitochondria_network",q,dict(channel=0,threshold=50,min_area=1,smooth_sigma=0),"metric_skeleton_length_px",5),
            ("microglia_morphology",q,dict(channel=1,threshold=50,min_area=1),"metric_endpoints",4)):
            pkg=root/(kind+".zip");build(kind,pkg);report=import_external(reg,pkg)
            _,rows=run_external(reg,report["id"],[src],root/"out",params,"Synthetic fixture only")
            assert rows[0]["status"]=="OK" and rows[0][key]==value,rows
            print(kind+": container fixture passed")

def v2_trial():
    import tempfile,json,zipfile
    from pathlib import Path
    from PIL import Image
    from registry import Registry,digest
    from extension_review import import_external
    from external_runner import run_external
    from external_freeze import freeze_external,lock_external,run_frozen_external,verify_trial
    from external_workspace import export_results,export_review
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);reg=Registry(root/"db")
        a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,0]=100;a[8:11,8:11,1]=100
        p=root/"field.png";Image.fromarray(a).save(p)
        source="import numpy as np\ndef analyze(image, params):\n    a=(image[:,:,0]>50).astype(np.uint8)*255\n    b=(image[:,:,1]>50).astype(np.int32)\n    return dict(summary={'area':int((a>0).sum())},objects=[],mask=a,layers={'red':a,'green_cells':b})\n"
        m=dict(schema=2,algorithm_id="synthetic_v2",name="V2",version="1",input="rgb8_array_v1",metrics={"area":"px2"},dependencies=["numpy"],scope="synthetic",source_sha256=digest(source.encode()),layers={"red":{"type":"binary","description":"red"},"green_cells":{"type":"instances","description":"green object"}})
        pkg=root/"v2.zip"
        with zipfile.ZipFile(pkg,"w") as z:
            z.writestr("manifest.json",json.dumps(m));z.writestr("algorithm.py",source);z.writestr("README.md","synthetic")
        pid=import_external(reg,pkg)["id"]
        out,rows=run_external(reg,pid,[p],root/"out",{},"synthetic")
        assert rows[0]["status"]=="OK",rows
        assert np.load(out/"001/layer-green_cells.npy",allow_pickle=False).sum()==9
        fid=freeze_external(reg,pid,out/"trial.json","synthetic")
        project=root/"project";lock_external(reg,fid,project)
        run,rows=run_frozen_external(reg,project,[p])
        assert rows[0]["metric_area"]==16
        export_results(reg,project,run,{"001":p},root/"summary.csv")
        export_review(reg,project,run,{"001":p},"001",root/"review.zip","synthetic")
        with zipfile.ZipFile(root/"review.zip") as z:assert "layer-green_cells.npy" in z.namelist()
        from external_correction import ExternalCorrection
        rules=dict(schema=1,freeze_id=fid,source_sha256=m["source_sha256"],primary_layer="red",metrics={"area":{"op":"area_px2","layer":"red"}})
        session=ExternalCorrection(reg,project,run,{"001":p},"001",rules)
        assert session.brush("red",3,3,1,False)
        assert session.remeasure()[0]["area"]==11
        rev=session.save("Synthetic erase")
        assert (rev/"audit.json").is_file()
        assert np.load(run/"001/layer-red.npy",allow_pickle=False).sum()==16*255
        assert np.load(rev/"layer-red.npy",allow_pickle=False).sum()==11*255
        assert session.undo() and session.remeasure()[0]["area"]==16
        from external_selection import export_selected
        from review_bundle import read_rows
        export_selected(reg,project,run,{"001":p},{"001":rev.name},root/"selected.csv")
        selected=read_rows(root/"selected.csv")[0]
        assert float(selected["metric_area"])==11 and float(selected["automatic_metric_area"])==16
        assert selected["result_source"]=="MANUAL_CORRECTION"
        (rev/"summary.csv").write_bytes(b"bad")
        try:export_selected(reg,project,run,{"001":p},{"001":rev.name},root/"bad-selected.csv")
        except ValueError:pass
        else:raise AssertionError("tampered revision accepted")
        print("V2 manual selection export and tamper refusal passed")
        print("V2 trusted remeasurement and separate audit passed")
        from external_validation import template,score
        from validation import seal_reference
        from registry import canonical
        refs=root/"refs";refs.mkdir();(refs/"001").mkdir()
        try:template(reg,project,run,{"001":p},refs/"holdout.json")
        except ValueError:pass
        else:raise AssertionError("calibration image accepted as holdout")
        data=template(reg,project,run,{"001":p},refs/"draft.json","calibration")
        data.update(reviewer="Synthetic independent analytic reference",protocol="Fixed squares",independent_of_predictions=True,point_tolerance_px=1)
        (refs/"draft.json").write_bytes(canonical(data))
        red=np.zeros((16,16),np.uint8);red[2:6,2:6]=255
        green=np.zeros_like(red);green[8:11,8:11]=255
        Image.fromarray(red).save(refs/"001/red-mask.png")
        Image.fromarray(green).save(refs/"001/green_cells-mask.png")
        (refs/"001/green_cells-points.csv").write_text("x,y\n9,9\n",encoding="utf-8")
        sealed=seal_reference(refs/"draft.json",refs/"sealed.json")
        _,report=score(reg,project,run,{"001":p},sealed,root)
        assert report["means"]["red_mask_dice"]["mean"]==1 and report["means"]["green_cells_points_f1"]["mean"]==1
        print("V2 independent analytic reference scoring and holdout exclusion passed")
        from external_comparison import compare_external
        revised=source.replace(">50",">150",1)
        m2=dict(m,version="2",source_sha256=digest(revised.encode()))
        pkg2=root/"v2-candidate.zip"
        with zipfile.ZipFile(pkg2,"w") as z:
            z.writestr("manifest.json",json.dumps(m2));z.writestr("algorithm.py",revised);z.writestr("README.md","synthetic changed threshold")
        pid2=import_external(reg,pkg2)["id"]
        cr,comp,_,_=compare_external(reg,fid,pid2,[p],root,{},"Synthetic development comparison")
        assert comp[0]["old_area"]==16 and comp[0]["new_area"]==0 and comp[0]["delta_area"]==-16
        assert comp[0]["primary_mask_agreement_dice"]==0
        assert comp[0]["layer_green_cells_foreground_agreement_dice"]==1
        assert (cr/"comparison.json").is_file()
        print("V2 real container paired candidate comparison passed")
        from runtime_backup import backup,verify_backup,restore
        archive=backup(reg,fid,root/"backup")
        record,_=verify_backup(reg,archive)
        assert record["freeze_id"]==fid
        assert restore(reg,archive)["status"]=="already_present"
        print("Frozen image actual Docker save and verified existing-image restore path passed")
        (run/"001/layer-green_cells.npy").write_bytes(b"bad")
        try:verify_trial(reg,pid,run/"trial.json")
        except ValueError:pass
        else:raise AssertionError("tampered layer accepted")
        print("V2 real container, freeze, reuse, export and layer integrity passed")

if __name__=="__main__":
    main()
    specialist_trials()
    fluorescence_trials()
    morphology_trials()
    v2_trial()
