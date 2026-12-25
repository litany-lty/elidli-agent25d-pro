"""Check visible default cels, grip continuity and the decoded motion excerpts."""
from __future__ import annotations

import hashlib
import io
import json
import math
import subprocess
import zipfile
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image

from . import concept_motion as motion
from . import concept_stills as art

REPORT = art.ROOT / "reports/cel_duel_concept_v2"
SIZE = motion.SIZE


def decoded(path, frame_count):
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams",
                                               "-of","json",str(path)]))["streams"]
    assert len(info) == 1
    stream = info[0]
    assert (stream["width"],stream["height"]) == SIZE
    assert stream["avg_frame_rate"] == "24/1" and int(stream["nb_frames"]) == frame_count
    n = SIZE[0]*SIZE[1]*3
    with subprocess.Popen(["ffmpeg","-v","error","-i",str(path),"-f","rawvideo",
                           "-pix_fmt","rgb24","pipe:1"], stdout=subprocess.PIPE) as ff:
        for _ in range(frame_count):
            raw = ff.stdout.read(n)
            assert len(raw) == n
            yield np.frombuffer(raw, dtype=np.uint8).reshape(SIZE[1],SIZE[0],3)
        assert not ff.stdout.read(1) and ff.wait() == 0


def default_canvas(who):
    path = motion.OUT / (who + "_with_sword.ora")
    with zipfile.ZipFile(path) as z:
        assert z.namelist()[0] == "mimetype" and z.read("mimetype") == b"image/openraster"
        assert z.testzip() is None
        root = ET.fromstring(z.read("stack.xml"))
        stack = root.findall("stack/layer")
        assert [s.attrib["src"] for s in stack] == ["data/body.png","data/blade.png"]
        size = (int(root.get("w")),int(root.get("h")))
        assembled = Image.new("RGBA",size)
        only_body = np.zeros((size[1],size[0]), dtype=np.uint8)
        for s in reversed(stack):
            assert s.get("visibility") == "visible" and s.get("opacity") == "1.0"
            layer = Image.open(io.BytesIO(z.read(s.get("src")))).convert("RGBA")
            offset = tuple(int(s.get(k)) for k in ("x","y"))
            assembled.alpha_composite(layer,offset)
            if s.get("src") == "data/body.png":
                x,y = offset
                only_body[y:y+layer.height,x:x+layer.width] = np.asarray(layer)[:,:,3]
        merged = np.asarray(assembled)
        assert np.array_equal(merged, np.asarray(Image.open(io.BytesIO(z.read("mergedimage.png")))))
        assert np.array_equal(merged, np.asarray(Image.open(motion.OUT/(who+"_with_sword.png"))))
        added = int(((merged[:,:,3]>100)&(only_body<15)).sum())
        assert added > 1000
        return {"size":size,"added_opaque_prop_pixels":added,"default_visible_layers":2}


def samples(array, points):
    xy = np.rint(points).astype(int)
    return array[xy[...,1],xy[...,0]]


def psnr(plain, encoded):
    d = plain.astype(np.float32) - encoded
    return 10*math.log10(255**2 / max(1e-10,np.mean(d*d)))


def difference(a, b):
    return np.max(np.abs(a.astype(np.int16)-b),axis=2)


def check_contact(f, encoded):
    ground, layers, pos = motion.shot_layers(f)
    expected = ground.copy()
    for part in (1,0):
        for who in motion.CAST:
            expected.alpha_composite(layers[who][part])
    actual = np.asarray(Image.open(motion.OUT/"s04"/f"f{f:03}.png").convert("RGB"))
    assert np.array_equal(np.asarray(expected)[:,:,:3], actual)
    quality = psnr(actual,encoded)
    assert quality > 33
    camera = motion.cam("s04",f)
    record = {"shot_frame":f,"master_frame":84+f,"decoded_psnr_db":round(quality,2)}
    for who in motion.CAST:
        other = next(name for name in motion.CAST if name != who)
        omitted = ground.copy()
        omitted.alpha_composite(layers[other][1])
        for name in motion.CAST:
            omitted.alpha_composite(layers[name][0])
        without = np.asarray(omitted)[:,:,:3]
        base, tip = pos[who]
        ray = tip-base
        unit = ray/np.linalg.norm(ray)
        normal = [-unit[1],unit[0]]
        checks = base + np.linspace(.055,.96,130)[:,None]*ray
        corridor = checks[:,None,:] + np.arange(-2,3)[None,:,None]*np.asarray(normal)
        actual_prop = samples(difference(actual,without),corridor).max(axis=1)>18
        encoded_prop = samples(difference(encoded,without),corridor).max(axis=1)>18
        assert actual_prop.mean() > .90 and encoded_prop.mean() > .90
        assert actual_prop[:5].all() and actual_prop[-5:].all()

        body, blade = [np.asarray(im)[:,:,3] for im in layers[who]]
        attached = base + np.arange(-5,23)[:,None]*unit
        assert samples(body,base) > 130
        assert min(samples(np.maximum(body,blade),attached)) > 95
        assert samples(blade,tip-3*unit)>64
        margin = min(tip[0],tip[1],SIZE[0]-1-tip[0],SIZE[1]-1-tip[1])
        assert margin > 12

        rig = motion.rig(who)
        transformed = rig.deformed(f,rig.guard[None,:])[0]
        guard_world = rig.base_pose[4] + (transformed-rig.guard)*rig.scale
        shift = float(np.linalg.norm(motion.project(guard_world,camera,SIZE)-base))
        assert shift < .05
        mesh = rig.deformed(f,rig.vertices)[rig.tri]
        a,b = mesh[:,1]-mesh[:,0],mesh[:,2]-mesh[:,0]
        area_ratio = (a[:,0]*b[:,1]-a[:,1]*b[:,0])/24**2
        assert area_ratio.min() > .10
        # Independent locations within the native face and both original grip drawings.
        markers = [[433,209],[498,227],[504,289]] if who=="kaze" else [[376,116],[440,119],[411,182]]
        grip = [[705,400],[687,410],[663,422]] if who=="kaze" else [[177,307],[211,331],[267,350]]
        for points in (markers,grip):
            p = np.asarray(points); q = rig.deformed(f,p)
            src = np.linalg.norm(p-p[[1,2,0]],axis=1)
            dst = np.linalg.norm(q-q[[1,2,0]],axis=1)
            assert np.max(np.abs(dst/src-1)) < .025
        record[who] = {"visible_centerline_samples":round(float(encoded_prop.mean()),4),
                       "guard_registration_error_px":round(shift,5),"tip_margin_px":round(float(margin),2),
                       "mesh_min_signed_area_ratio":round(float(area_ratio.min()),4),
                       "projected_blade_px":round(float(np.linalg.norm(ray)),2)}
    return record


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    qa = {"status":"awaiting_visual_review", "canvas":{}, "shots":{}}
    for who in motion.CAST:
        qa["canvas"][who] = default_canvas(who)
    start, end = motion.RIG["first"], motion.RIG["last"]
    records = [check_contact(start+i,frame) for i,frame in enumerate(
               decoded(motion.OUT/"s04.mp4", end-start+1))]
    qa["shots"]["s04"] = {"master_start":84+start,"master_end":84+end,"fps":24,"frames":records,
                            "authored_contact_master_frame":110,"audio":False,"sparks":False}
    face_stats = []
    for i,frame in enumerate(decoded(motion.OUT/"s02.mp4",30)):
        raw = np.asarray(Image.open(motion.OUT/"s02"/f"f{i:03}.png"))
        assert np.array_equal(raw,np.asarray(motion.reaction_frame(i)))
        quality = psnr(raw,frame)
        assert quality > 33
        face_stats.append(round(quality,2))
    match = np.array_equal(np.asarray(Image.open(motion.OUT/"s02/f018.png")),
                           np.asarray(Image.open(art.OUTPUT/"s02_f018.png")))
    assert match
    qa["shots"]["s02"] = {"frames":30,"master_start":24,"master_end":53,"fps":24,"audio":False,
                            "original_expression_starts":[0,6,13,18],"v1_keyframe_pixel_identical":bool(match),
                            "min_decoded_psnr_db":min(face_stats)}
    sha = hashlib.file_digest
    for name in ("s02","s04"):
        with (motion.OUT/(name+".mp4")).open("rb") as stream:
            qa["shots"][name]["sha256"] = sha(stream,"sha256").hexdigest()
    (REPORT/"continuity.json").write_text(json.dumps(qa,indent=2)+"\n")
    for who in motion.CAST:
        print(who,qa["canvas"][who], "worst decoded line coverage",
              min(r[who]["visible_centerline_samples"] for r in records))
    print("S04",len(records),"S02",len(face_stats),"S02 keyframe unchanged",match)


if __name__ == "__main__":
    main()
