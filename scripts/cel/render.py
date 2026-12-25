#!/usr/bin/env python3
"""Render the five Moon Courtyard shots from editable 2D actor cels and a painted plate."""
import argparse
import csv
import ctypes as C
import ctypes.util
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .actors import anchors, duel, fighter
from .closeup import shot_closeup

HERE = Path(__file__).resolve().parent
LENGTH = {'s01': 24, 's02': 30, 's03': 30, 's04': 60, 's05': 24}
W, H = 1280, 720


def ease(t):
    return t*t*(3-2*t)


def group(svg, x=0, y=0, scale=1):
    return f'<g transform="translate({x:.3f} {y:.3f}) scale({scale:.5f})">{svg}</g>'


@lru_cache(maxsize=1)
def run_travel():
    # Move the body by exactly the opposite of the supporting shoe's local travel.
    # The two airborne handoffs carry momentum into the next planted step.
    keys=[anchors(f,'dash') for f in range(30)]
    travel=[0.]
    for f in range(1,30):
        leg = ('kaze_foot' if 1<=f<=6 or 15<=f<=20 else
               'kaze_rear_foot' if 9<=f<=13 or 23<=f<=27 else None)
        advance=keys[f-1][leg][0]-keys[f][leg][0] if leg else (18. if f<27 else 0.)
        travel.append(travel[-1]+advance)
    return [x-travel[-1] for x in travel]


def camera(shot, f, clean):
    """Scale and centre in the common layout, shared by the ground and actor planes."""
    t=f/(LENGTH[shot]-1)
    if shot=='s01':
        return 1.00+.055*ease(t), 640+5*t, 360+7*t
    if shot=='s02':
        return 1+.022*ease(t), 640-4*t, 360-3*t
    if shot=='s03':
        return 1.38-.12*ease(t), 460+.82*run_travel()[f], 405
    if shot=='s04':
        if clean: return 1.22, 627, 381
        k=min(1, f/26)
        return 1.19+.12*ease(k)-.055*ease(max(0,(f-30)/29)), 617+12*ease(k), 390-11*ease(k)
    return 1.14-.12*ease(t), 631+6*t, 381-15*t


def local_layout(shot,f,variant,clean):
    """Tagged subject passes use the same stage positions as their contact shadows."""
    if shot=='s02':
        return shot_closeup(f),[]
    if shot=='s03':
        # Travel at first, ease out on the planted guard used at the next cut.
        travel=run_travel()[f]
        return group(fighter('kaze',f,'dash'),travel),[('kaze', f,'dash', travel)]
    if shot=='s01':
        # Two separated silhouettes in the wide. Kurogane watches as Kaze takes a breath.
        a=f//5
        return group(fighter('kaze',a),-38)+group(fighter('kurogane',0),28),[('kaze',a,'A',-38),('kurogane',0,'A',28)]
    if shot=='s05':
        # Start on the previous shot's exact endpoint, then lower the point and settle.
        return duel(f,'settle'),[('kaze',f,'settle',0),('kurogane',f,'settle',0)]
    return duel(f,variant,fx=not clean),[('kaze',f,variant,0),('kurogane',f,variant,0)]


def header(size):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size[0]}" height="{size[1]}" viewBox="0 0 1280 720">'


def content(shot,f,size,variant,clean):
    zoom,cx,cy=camera(shot,f,clean)
    ox=W/2-cx*zoom; oy=H/2-cy*zoom
    markup,shadows=local_layout(shot,f,variant,clean)
    return header(size)+group(markup,ox,oy,zoom)+'</svg>', shadows, (zoom,ox,oy)


@lru_cache(maxsize=1)
def renderer():
    """Use the system SVG engine without installing dependencies on the host."""
    if platform.system()=='Darwin':
        return None
    rname=ctypes.util.find_library('rsvg-2')
    if not rname: return None
    r=C.CDLL(rname); c=C.CDLL(ctypes.util.find_library('cairo')); g=C.CDLL(ctypes.util.find_library('gobject-2.0'))
    def bind(lib,name,ret,*args):
        f=getattr(lib,name); f.restype=ret; f.argtypes=list(args); return f
    vp=C.c_void_p; i=C.c_int
    return (bind(r,'rsvg_handle_new_from_data',vp,C.c_char_p,C.c_size_t,vp),
            bind(c,'cairo_image_surface_create',vp,i,i,i),bind(c,'cairo_create',vp,vp),
            bind(r,'rsvg_handle_render_cairo',i,vp,vp),bind(c,'cairo_image_surface_get_data',vp,vp),
            bind(c,'cairo_surface_flush',None,vp), bind(c,'cairo_destroy',None,vp),
            bind(c,'cairo_surface_destroy',None,vp),bind(g,'g_object_unref',None,vp))


def raster(svg,size):
    backend=renderer()
    if backend:
        make,surface_new,ctx_new,draw,data,flush,drop_ctx,drop_surface,unref=backend
        raw=svg.encode(); handle=make(raw,len(raw),None)
        if not handle: raise ValueError('Invalid actor SVG')
        surface=surface_new(0,*size); context=ctx_new(surface)
        try:
            if not draw(handle,context): raise RuntimeError('SVG paint failed')
            flush(surface)
            # Cairo's native ARGB32 on these little-endian hosts is premultiplied BGRA.
            raw=C.string_at(data(surface),size[0]*size[1]*4)
            return Image.frombytes('RGBa',size,raw,'raw','BGRa').convert('RGBA')
        finally:
            drop_ctx(context); drop_surface(surface); unref(handle)
    with tempfile.TemporaryDirectory(prefix='cel-raster-') as td:
        source=Path(td)/'drawing.svg'; out=Path(td)/'drawing.png'; source.write_text(svg,encoding='utf-8')
        cmd=['sips','-s','format','png',str(source),'--out',str(out)] if platform.system()=='Darwin' else ['inkscape',str(source),'-o',str(out)]
        subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
        with Image.open(out) as im: return im.convert('RGBA')


@lru_cache(maxsize=1)
def plate():
    with Image.open(HERE/'moon_courtyard.jpg') as im: return im.convert('RGB')


def camera_plate(shot,f,size,tr):
    src=plate(); z,ox,oy=tr
    if shot=='s02':
        z=2.0+.035*f/29; ox=-545; oy=-250
    elif shot=='s03':
        # The tracking shot traverses a wider portion of the courtyard. Register
        # the plate at the same ground depth as the feet throughout the pan.
        ox-=820*z
        oy-=.86*595*z
        z*=1.86
    # Clamp the whole viewport, retaining its aspect ratio at plate boundaries.
    sw,sh=src.size
    x=min(max(0,-ox/z),W-W/z); y=min(max(0,-oy/z),H-H/z)
    image=src.resize(size,Image.Resampling.BICUBIC,
        box=(x*sw/W,y*sh/H,min(sw,(x+W/z)*sw/W),min(sh,(y+H/z)*sh/H)))
    return image.filter(ImageFilter.GaussianBlur(max(.25,size[0]/680))) if shot=='s02' else image


@lru_cache(maxsize=4)
def night_mask(size):
    # Top-left facing planes keep their warm key. Lower/right surfaces fall into cool shade.
    small=Image.new('L',(96,54)); small.putdata([int(28+54*(x/95)+64*(y/53)) for y in range(54) for x in range(96)])
    return small.resize(size,Image.Resampling.BILINEAR)


def grade(actor):
    rgb=actor.convert('RGB')
    top=rgb.point([round(min(255,v*k+b)) for k,b in ((.94,1),(.99,3),(1.04,6)) for v in range(256)])
    bottom=rgb.point([round(min(255,v*k+b)) for k,b in ((.53,2),(.69,6),(.84,9)) for v in range(256)])
    return Image.composite(bottom,top,night_mask(actor.size))


def frame_image(shot,f,size,variant='A',clean=False,save_svg=None):
    svg,shadows,tr=content(shot,f,size,variant,clean)
    if save_svg:
        save_svg.write_text(svg,encoding='utf-8')
    fg=raster(svg,size)
    bg=camera_plate(shot,f,size,tr)
    if shadows:
        z,ox,oy=tr; s=size[0]/W
        shadow=Image.new('L',size); pen=ImageDraw.Draw(shadow)
        for who,frame,v,dx in shadows:
            pos=anchors(frame,v)
            for tag in ('_foot','_rear_foot'):
                x,y=pos[who+tag]
                x=((x+dx)*z+ox)*s; y=(y*z+oy)*s
                if y<(570*z+oy)*s: continue
                pen.ellipse((x-42*s*z,y-2*s*z,x+37*s*z,y+5*s*z),fill=97)
            x1,y1=pos[who+'_foot'];x2,y2=pos[who+'_rear_foot']
            x=(((x1+x2)*.5+dx)*z+ox)*s; y=(((y1+y2)*.5+7)*z+oy)*s
            pen.ellipse((x-115*s*z,y-3*s*z,x+106*s*z,y+8*s*z),fill=47)
        bg=Image.composite(Image.new('RGB',size,'#031522'),bg,shadow.filter(ImageFilter.GaussianBlur(s*3.2)))
    bg.paste(grade(fg),(0,0),fg.getchannel('A'))
    return bg


def draw_one(job):
    shot,f,size,folder,variant,clean,export=job
    path=folder/f'frame_{f:04d}.png'
    svg=folder.parent/'cels'/f'frame_{f:04d}.svg' if export else None
    out=frame_image(shot,f,size,variant,clean,svg)
    temp=path.with_suffix('.tmp.png'); out.save(temp,compress_level=2); os.replace(temp,path)


def encode(folder,out):
    temp=out.with_suffix('.tmp.mp4')
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-framerate','24','-start_number','0','-i',str(folder/'frame_%04d.png'),
                    '-frames:v',str(LENGTH[out.stem]),'-an','-c:v','libx264','-crf','15','-threads','4','-preset','fast',
                    '-pix_fmt','yuv420p','-movflags','+faststart',str(temp)],check=True)
    os.replace(temp,out)


def contact(frame,variant):
    a=anchors(frame,variant)
    (x,y),(u,v)=a['kaze_blade']; (p,q),(r,s)=a['kurogane_blade']
    dx=u-x; dy=v-y; ex=r-p; ey=s-q
    cross=dx*ey-dy*ex
    if abs(cross)<1e-8: return None
    t=((p-x)*ey-(q-y)*ex)/cross
    h=((p-x)*dy-(q-y)*dx)/cross
    if not (0<=t<=1 and 0<=h<=1): return None
    return [round(x+t*dx,2),round(y+t*dy,2)]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--shots',nargs='+',choices=LENGTH,default=list(LENGTH))
    ap.add_argument('--width',type=int,default=1920)
    ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--variant',choices=['A','B'],default='A')
    ap.add_argument('--assemble',action='store_true',help='Mux the five completed 1080p shots with the original benchmark audio on this project')
    ap.add_argument('--clean',action='store_true',help='Use a locked S04 camera without sparks')
    ap.add_argument('--svg',action='store_true',help='Export editable actor cels alongside rendered PNG sequences')
    args=ap.parse_args()
    if args.width<=0 or args.width%32: ap.error('width must be a positive multiple of 32 for a 16:9 H.264 picture')
    if args.workers<1: ap.error('workers must be positive')
    if args.assemble and (args.width!=1920 or set(args.shots)!=set(LENGTH) or args.clean):
        ap.error('--assemble takes all five final shots at 1920px width')
    size=(args.width,args.width*9//16);args.out.mkdir(parents=True,exist_ok=True)
    first=next((f for f in range(60) if contact(f,args.variant) is not None),None)
    if 's04' in args.shots and (first!=26 or any(contact(f,args.variant) is None for f in (26,27,28))):
        raise ValueError('Contact exposure changed')
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for shot in args.shots:
            folder=args.out/shot/'frames';folder.mkdir(parents=True,exist_ok=True)
            if args.svg: (folder.parent/'cels').mkdir(exist_ok=True)
            jobs=[(shot,f,size,folder,args.variant,args.clean,args.svg) for f in range(LENGTH[shot])]
            for _ in pool.map(draw_one,jobs): pass
            encode(folder,args.out/(shot+'.mp4'))
            print(f'{shot}: {len(jobs)} frames',flush=True)
    if 's04' in args.shots:
        report=args.out/'s04'/'exposure.csv'
        with report.open('w',newline='',encoding='utf-8') as dst:
            sheet=csv.writer(dst);sheet.writerow(['s04','master','seconds','kaze_drawing','kurogane_drawing','blade_intersection','variant'])
            for f in range(60):
                keys=[hashlib.sha256(fighter(who,f,args.variant).encode()).hexdigest()[:16] for who in ('kaze','kurogane')]
                sheet.writerow([f,84+f,f'{(84+f)/24:.6f}',*keys,contact(f,args.variant),args.variant])
    if args.assemble:
        script=HERE.parent/'assemble_cel_candidate.py'
        shots=[arg for key in LENGTH for arg in ('--'+key,str((args.out/(key+'.mp4')).resolve()))]
        subprocess.run([sys.executable,str(script),'--out',str((args.out/'final').resolve()),
                        '--require-all',*shots],cwd=HERE.parent.parent,check=True)
    print(json.dumps({'shots':args.shots,'size':size,'fps':24,'first_contact':first,'variant':args.variant}))


if __name__=='__main__': main()
