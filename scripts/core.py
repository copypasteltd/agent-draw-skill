"""Shared project format; no network access, no dynamic project code."""
import hashlib, json, math, os, sys
from pathlib import Path
import shutil, subprocess as sp

HERE = Path(__file__).resolve().parent
extra = Path(os.environ.get('AGENT_DRAW_DEPS', 'E:/env/speedpaint/py313'))
if extra.is_dir():
    sys.path.insert(0, str(extra.resolve()))
import numpy as np
import cv2 as cv
from PIL import Image, ImageOps, ImageDraw
cv.setNumThreads(4)

def need(value, message):
    if not value:
        raise ValueError(message)

def sha(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def dump(file, value):
    with file.open('x', encoding='utf8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)

def read(file):
    return json.loads(file.read_text(encoding='utf-8-sig'))

def image(file):
    with Image.open(file) as im:
        return np.array(im.convert('RGB'))

def save(file, a):
    Image.fromarray(np.clip(np.rint(a), 0, 255).astype('uint8')).save(file)

def size(width, height, edge):
    return tuple(max(2, 2*round(v*edge/max(width,height)/2)) for v in (width,height))

def new_run(project):
    runs = project/'runs'
    runs.mkdir(exist_ok=True)
    need(runs.resolve().parent == project, 'runs must be inside project')
    for i in range(1,10000):
        d = runs / f'r{i:04d}'
        try:
            d.mkdir()
            return d
        except FileExistsError:
            continue
    raise ValueError('start a fresh project')

def finite(vals):
    return all(type(x) in (float,int) and math.isfinite(x) for x in vals)

def validate(p):
    default=read(HERE.parent/'assets'/'plan.json')
    p.setdefault('humanize',False);p.setdefault('parts',[])
    p.setdefault('real_artist',False)
    opt=p.setdefault('studio',{})
    need(type(p['real_artist']) is bool and isinstance(opt,dict),'real_artist must be bool; studio must be object')
    need(set(opt)<=set(default['studio']),'unknown studio option')
    for name,value in default['studio'].items():opt.setdefault(name,value)
    need(all(type(opt[k]) is bool for k in ('rotation','palette')) and opt['side'] in ('left','right'),'invalid studio widgets')
    need(type(opt['revisions']) is int and 0<=opt['revisions']<=8,'studio.revisions: 0..8')
    need(finite([opt['rough_opacity'],opt['angle_limit']]) and .04<=opt['rough_opacity']<=.45 and 0<=opt['angle_limit']<=105,'studio rough_opacity 0.04..0.45, angle_limit 0..105')
    p.setdefault('mode','diffusion' if 'finish' in p else 'exact')
    need(p['mode'] in ('balanced','exact','diffusion'), 'unknown rendering mode')
    p.setdefault('finish','redraw' if p['mode']=='diffusion' else 'source')
    if p['mode']!='diffusion': p['finish']='source'
    p.setdefault('ink_detail',1)
    need(p['finish'] in ('source','redraw') and .5<=p['ink_detail']<=1.5,'invalid finish or ink_detail')
    need(set(p)==set(default) and p['schema']==1, 'missing/unknown plan keys or schema')
    for k,low,high in [('seconds',4,300),('fps',12,60),('long_edge',240,3840),('colors',5,48),('seed',0,2147483646)]:
        need(type(p[k]) is int and low<=p[k]<=high, f'{k}: require integer {low}..{high}')
    need(p['style'] in ('clean','paper','soft') and .3<=p['strength']<=2, 'invalid style or strength')
    need(p['audio'] in ('score','wav','silent') and type(p['cursor']) is bool, 'invalid audio or cursor')
    cuts=p['cuts']
    need(len(cuts)==9 and finite(cuts) and cuts[0]==0 and cuts[-1]==1 and min(np.diff(cuts))>=.02, 'cuts: 9 increasing fractions, at least .02 apart, from 0 to 1')
    basis=p['basis']
    need(len(basis)==2 and finite(basis) and min(basis)>0, 'basis must be [width,height]')
    names={'rest'}
    for r in p['regions']:
        shape,=set(r)-{'name'}
        name=r['name'];coords=r[shape]
        need(isinstance(name,str) and name.strip() and name not in names and len(names)<250, 'duplicate, empty or reserved region')
        names.add(name)
        need(finite(coords) and len(coords)%2==0 and all(0<=v<=basis[i%2] for i,v in enumerate(coords)), 'region outside basis: '+name)
        need((shape in ['box','ellipse'] and len(coords)==4 and coords[2]>coords[0] and coords[3]>coords[1]) or (shape=='poly' and len(coords)>=6), 'use box or ellipse bounds or poly vertices')
    need(set(p['order'])=={'ink','flat','finish'}, 'order: ink,flat,finish')
    for ids in p['order'].values():
        need(isinstance(ids,list) and len(set(ids))==len(ids) and set(ids)<=names, 'order contains unknown or duplicate name')
    from subjects import validate_parts
    validate_parts(p)
    t=0
    for key in p['camera']:
        need(len(key)==4 and finite(key),'camera: [fraction,zoom,x,y]')
        u,z,x,y=key
        need(t<u<cuts[-2] and 1<=z<=3 and 0<=x<=1 and 0<=y<=1,'camera keys must increase before hold, zoom 1..3, normalized centers')
        t=u
    for k in ['guides','loose']:
        need(isinstance(p[k],list) and all(isinstance(v,str) for v in p[k]), k+' must be path strings')

def init(args):
    root=args.project.resolve();src=args.source.resolve(strict=True)
    need(not root.exists(),'project exists; use a new name or preview the current project')
    p=read(HERE.parent/'assets'/'plan.json')
    for k in ('seconds','fps','long_edge','style','seed'):
        if getattr(args,k) is not None:p[k]=getattr(args,k)
    p['humanize']=getattr(args,'humanize',False)
    p['real_artist']=getattr(args,'real_artist',False)
    if args.mode:p['mode']=args.mode
    elif args.finish:p['mode']='diffusion' if args.finish=='redraw' else 'exact'
    if p['mode']=='diffusion':p['finish']=args.finish or 'redraw'
    else:need(args.finish!='redraw','--finish redraw requires --mode diffusion')
    if args.silent:p['audio']='silent'
    if args.audio:
        need(args.audio.is_file() and args.audio.suffix.lower()=='.wav','audio must be a local WAV')
        p['audio']='wav'
    with Image.open(src) as original:
        need(not getattr(original,'is_animated',False),'choose a single still')
        im=ImageOps.exif_transpose(original).convert('RGBA')
        need(min(im.size)>=64 and max(im.size)/min(im.size)<=6,'image too small or aspect ratio exceeds 6:1')
        master=Image.new('RGB',im.size,'white');master.paste(im,mask=im.getchannel('A'))
    p['basis']=list(master.size);validate(p)
    root.mkdir(parents=True,exist_ok=False)
    master.save(root/'master.png')
    if args.audio:shutil.copyfile(args.audio,root/'music.wav')
    dump(root/'source.json',dict(name=src.name,sha256=sha(src),master=sha(root/'master.png'),size=p['basis']))
    dump(root/'plan.json',p)
    print(root, 'master:',master.size, 'plan:',root/'plan.json')

def sheet(path, frames, labels, columns=4):
    h,w=frames[0].shape[:2]; a,b=size(w,h,330)
    out=Image.new('RGB',(a*columns,(b+22)*math.ceil(len(frames)/columns)), '#f2f0ed')
    pen=ImageDraw.Draw(out)
    for j,(frame,label) in enumerate(zip(frames,labels)):
        px=j%columns*a;py=j//columns*(b+22)
        out.paste(Image.fromarray(frame).resize((a,b),Image.Resampling.LANCZOS),(px,py))
        pen.text((px+7,py+b+4),label,fill='#273351')
    out.save(path,quality=94,subsampling=0)
