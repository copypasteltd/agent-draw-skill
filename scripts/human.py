"""Opt-in painter workflow. Pigment coats never read the source RGB at playback."""

import math
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
from core import cv, np, Image, image, save, dump, need, size
import ink, layers, legacy, balanced, painting, subjects
from strokes import timing, path_points, Replay

STAGES = ('structure', 'sketch', 'ink', 'base', 'shadow', 'deep', 'light', 'texture')
INK = np.array([41,34,52],np.float32)
PAPER = (255,253,248)

def line_paths(rgb, p):
    if p['mode']=='diffusion':
        return ink.vectorize(rgb,p)
    # Keep exact/balanced contours on their own skeleton, without joining unrelated tips.
    clean=cv.bilateralFilter(rgb,9 if p['style']=='paper' else 5,34,4)
    if p['mode']=='balanced':
        alpha=balanced.neutral_ink(clean,p)
    else:
        v=legacy.blur(cv.cvtColor(clean,cv.COLOR_RGB2GRAY).astype('float32'),.42)
        trough=cv.morphologyEx(v,cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7)))
        ridge=.46*trough+.32*(legacy.blur(v,1.45)-v)+.22*(legacy.blur(v,3.25)-v)
        alpha=np.clip((ridge*p['strength']-5)/45,0,1)**.76
        edge=cv.Canny(v.astype('uint8'),37,95)/255.
        alpha=np.maximum(alpha,edge*.46*(1-legacy.blur(alpha,1.3)))
    chains=legacy.chains(alpha,np.zeros(alpha.shape,'uint8'),[0],whole=True)
    result=[]
    for q in chains:
        y,x=q[:,1],q[:,0]; power=alpha[y,x]
        if len(q)<(8 if p['mode']=='balanced' else 5) and power.mean()<.58:continue
        xy=gaussian_filter1d(q.astype(float),.88,axis=0,mode='nearest')
        width=.43+.62*gaussian_filter1d(power,1.7)
        if np.linalg.norm(q[0]-q[-1])>2:
            u=np.arange(len(q));width*=.42+.58*np.minimum(1,np.minimum(u,u[::-1])/min(7,len(q)*.3))
        result.append(np.column_stack((xy,width)).astype('float32'))
    return result

def regions_for(rgb,p,out):
    clean=cv.bilateralFilter(rgb,7,37,4)
    if p['regions']:
        labels=np.zeros(rgb.shape[:2],np.uint8)
    else:
        # Advisory first proof only. An unlabeled color island is not an identified object.
        labels=cv.medianBlur(np.array(Image.fromarray(clean).quantize(colors=p['colors'])),5)
    z,orders=layers.regions(clean,p,labels,out)
    return z,orders,subjects.resolve(p,z)

def pencil(p,paths,key,rng,shape):
    h,w=shape;items=[]
    curves=[path_points(s,p['basis'],(w-1,h-1)) for s in p[key]]
    if not curves:
        longest=sorted(paths,key=len,reverse=True)
        curves=[gaussian_filter1d(q[:,:2],2,axis=0) for q in longest[:24 if key=='guides' else 260]]
    for curve in curves:
        for echo in ([True,False] if len(curve)>25 else [False]):
            delta=gaussian_filter1d(rng.normal(size=curve.shape),2.3,axis=0)*(2.8 if echo else .82)
            xy=curve+delta+rng.normal(0,1.08 if echo else .21,(1,2))
            radius=(.23 if echo else .65)*(.48+.52*np.sin(np.linspace(0,np.pi,len(curve))))
            items.append(('ink',0,np.column_stack((xy,radius)),len(curve)**.72*(.45 if echo else 1)))
    return items,len(curves)

def audit_order(actions,meta,parts):
    need(len(actions)==len(meta),'missing line metadata')
    owners=[int(a[1]) for a in actions]; groups=[parts[i]['subject'] for i in owners]
    starts={};ends={};seen=set();prev=None
    for n,k in enumerate(owners):
        if groups[n]!=prev:
            need(groups[n] not in seen,'subject interleaving: '+groups[n])
            seen.add(groups[n]);prev=groups[n]
        starts.setdefault(k,n);ends[k]=n
    for k,t in starts.items():
        for dep in parts[k]['after'] :
            need(ends.get(dep,-1)<t,'ink dependency order violated')
    return len(seen)

def human_plan(p):
    # First cast shadow, then deep accents on its clipped surface.
    start,end=p['cuts'][4:6]
    return dict(p,cuts=[*p['cuts'][:5],start+.64*(end-start),*p['cuts'][5:]])

def brush_index(stage):
    return (0,1,2,3,4,4,5,6)[stage]

def frame_batches(actions,colors,n,origin=0.,pick=None):
    """Allocate disjoint frame windows to neighboring single-color batches."""
    spans,pts,times=timing(actions)
    if not actions:return (spans,pts,times),0
    starts=[0]+[i for i in range(1,len(actions)) if colors[i]!=colors[i-1]]+[len(actions)]
    count=len(starts)-1
    available=math.ceil(origin+n)-math.ceil(origin)-1
    need(available>=count, f'need more frames for {count} color batches: increase duration/fps or merge materials')
    work=np.array([sum(x[3] for x in actions[a:b]) for a,b in zip(starts,starts[1:])])
    holds=np.zeros(count,dtype=int)
    if pick is not None:
        # Fund real pen-up frames from the existing stage budget, never by skipping paint samples.
        budget=min(int(.19*available),max(0,available-count*2))
        for j in [0,*sorted(range(1,count),key=lambda j:-work[j])]:
            slots=min(budget, max(1,round(pick['fps']*(.44 if not j else .25))))
            if slots<2:break
            holds[j]=slots;budget-=slots
    available-=int(holds.sum())
    minimum=max(1,min(3,available//count))
    extra=(available-count*minimum)*work/work.sum();frames=minimum+np.floor(extra).astype(int)
    for j in np.argsort(-(extra%1))[:available-frames.sum()]:frames[j]+=1
    k=math.ceil(origin)-origin
    for a,b,f,hold in zip(starts,starts[1:],frames,holds):
        k+=hold
        first,last=spans[a,0],spans[b-1,1];scale=(f-.16)/n/(last-first)
        def warp(v):return (v-first)*scale+(k+.08)/n
        i,j=int(spans[a,4]),int(spans[b-1,5]);times[i:j]=warp(times[i:j]);spans[a:b,:2]=warp(spans[a:b,:2])
        k+=f
    touched={}
    for i,(_,_,_,_,lo,hi) in enumerate(spans):
        for f in np.ceil(origin+times[int(lo):int(hi)]*n).astype(int):
            need(touched.setdefault(int(f),colors[i])==colors[i],'different pigments in the same frame')
    return (spans,pts,times),count

def compose_ink(field,alpha):
    return layers.blend(field,INK,alpha.astype(np.float32)/255)

def schedule_log(stage,actions,schedule,parts,p,events,colors=None,metadata=None):
    spans,_,_=schedule
    t0,t1=p['cuts'][stage:stage+2]; last=0.;current=None
    for j,(row,act) in enumerate(zip(spans,actions)):
        start,end,key,_,lo,hi=row; key=int(key); part=parts.get(key,{}) if stage>=2 else {}
        def clock(v):return round((t0+v*(t1-t0))*p['seconds'],7)
        if start>last:events.append(dict(op='lift',start=clock(last),end=clock(start)))
        color=colors[j] if colors is not None else None
        if color and color!=current:
            events.append(dict(op='select_color',rgb=color,at=clock(start)));current=color
        op=dict(op=act[0],stage=STAGES[stage],region=part.get('name'),subject=part.get('subject'),
                material=part.get('material'),rgb=color,start=clock(start),end=clock(end),samples=[int(lo),int(hi)])
        if metadata is not None:op.update(metadata[j])
        events.append(op);last=end

def prepare(original,p,folder,only_ink=False):
    import pen_order, pigments
    p=human_plan(p)
    h,w=original.shape[:2];rgb=original
    if not only_ink and max(h,w)>1800:rgb=cv.resize(rgb,size(w,h,1800),interpolation=cv.INTER_AREA)
    paths=line_paths(rgb,p);need(paths,'no connected outlines; check style or strength')
    z,orders,parts=regions_for(rgb,p,folder)
    lines,meta=pen_order.arrange(paths,z,orders['ink'],parts)
    need(lines,'no meaningful ink strokes');ns=audit_order(lines,meta,parts)
    alpha=ink.rasterize([x[2] for x in lines],z.shape)
    line=compose_ink(np.full_like(rgb,PAPER),alpha)
    save(folder/'ink-alpha.png',alpha);save(folder/'line.png',line)
    legacy._line_audit(folder,alpha.astype('float32')/255,len(lines))
    if only_ink:return
    masks,palette=pigments.build(rgb,z,parts,alpha,p)
    dump(folder/'palette.json',{parts[k]['name']:dict(part=parts[k],colors=v) for k,v in palette.items()})
    rng=np.random.default_rng(p['seed']);data={};events=[];checks=[];counts={}
    studio_log=[]
    def record(i,actions,clip,colors=None,metadata=None):
        total=p['seconds']*p['fps']
        origin=p['cuts'][i]*total; duration=p['cuts'][i+1]*total-origin
        if i in (3,4,5,6):schedule,batches=frame_batches(actions,colors,duration,origin,p if p.get('real_artist') else None)
        else:schedule,batches=timing(actions),0
        if p.get('real_artist'):
            from studio import stage_events
            stage_events(i,schedule,p,studio_log,colors,metadata,parts,z.shape)
        for tag,arr in zip(('spans','points','times'),schedule):data[tag+str(i)]=arr
        schedule_log(i,actions,schedule,parts,p,events,colors,metadata)
        replay=Replay(brush_index(i),schedule,clip);replay.advance(1.)
        result=dict(stage=STAGES[i],actions=len(actions),batches=batches)
        checks.append(result);return replay.mask,result
    for i,key in enumerate(('guides','loose')):
        actions,counts[key]=pencil(p,paths,key,rng,z.shape);record(i,actions,z)
    counts['chains']=len(lines)
    actual,stat=record(2,lines,z,metadata=meta)
    stat.update(subjects=ns,ink_mismatch=int((actual!=alpha).sum()))
    need(stat['ink_mismatch']==0,'ink replay mismatch')
    previous=np.full_like(rgb,PAPER)
    for stage,layer in enumerate(subjects.PASSES,3):
        # Each zone is one component in one coat. A deep accent never supplies the flat hue.
        clip=np.full(z.shape,-1,'int32');keys=[];swatches={};regions={};coats={}
        preferred=orders['flat'] if stage==3 else orders['finish'] if stage==6 else list(parts)
        for k in subjects.ordered(parts,preferred,palette,layer):
            where=(z==k)&masks[layer]
            if not where.any():continue
            clip[where]=k;keys.append(k);regions[k]=k;coats[k]=layer
            swatches[k]=tuple(map(int,palette[k][layer]))
        target=previous.copy()
        for k in keys:target[clip==k]=swatches[k]
        # Contrast is used to budget time. Only the selected color is deposited.
        stage_runs=painting.plan_pass(clip,keys,previous,target,rng,brush_index(stage)-3,bucket_cap=.005 if p.get('real_artist') else 0)
        colors=[swatches[int(item[1])] for item in stage_runs]
        extra=[dict(region=parts[regions[x[1]]]['name'],subject=parts[regions[x[1]]]['subject'],
                    material=parts[regions[x[1]]]['material'],coat=coats[x[1]]) for x in stage_runs]
        data['clip'+str(stage)]=clip;data['colors'+str(stage)]=np.array(colors,dtype='uint8').reshape(-1,3)
        actual,stat=record(stage,stage_runs,clip,colors,extra)
        replay=PaintReplay(brush_index(stage),tuple(data[n+str(stage)] for n in ('spans','points','times')),clip,data['colors'+str(stage)],previous)
        for u in (.09,.46,.91,1.):replay.advance(u)
        stat['color_errors']=int(np.count_nonzero(np.any(replay.field!=target,axis=2)))
        need(not stat['color_errors'],'single-pigment replay diverged from palette')
        inked=(target!=previous).any(2)
        stat.update(missed=int(np.sum(inked&(actual<255))),outside=int(np.sum((clip<0)&(actual>0))))
        need(not stat['missed'] and not stat['outside'],'pigment coverage mismatch')
        if stage==3:save(folder/'underpaint.png',target)
        stat['mixed_frames']=0  # frame_batches raises before this point on conflicting pigment samples
        data['field'+str(stage)]=previous
        previous=target
        save(folder/({3:'flat',4:'shadow',5:'deep',6:'light'}[stage]+'.png'),compose_ink(target,alpha))
    before=compose_ink(previous,alpha)
    finish=layers.blend(layers.blend(rgb,previous,.23),INK,alpha.astype(np.float32)/300) if p['finish']=='redraw' else rgb
    save(folder/'finish.png',finish)
    actions=painting.plan_pass(z,orders['finish'],before,finish,rng,3)
    mask,stat=record(7,actions,z)
    stat['missed']=int(np.sum((before!=finish).any(2)&(mask<255)))
    need(not stat['missed'],'incomplete detail pass')
    if p.get('real_artist'):
        from studio import finalize_events
        finalize_events(folder,p,data,studio_log,events,z)
    dump(folder/'events.json',events);dump(folder/'process.json',checks)
    np.savez_compressed(folder/'motion.npz',**data)
    return counts

class PaintReplay:
    """Only the active region's selected pigment can affect the canvas."""
    def __init__(self,stage,schedule,clip,colors,under):
        self.replay=Replay(stage,schedule,clip)
        self.field=under.copy()
        self.under=under
        self.colors=colors
        self.table={}
        for span,col in zip(schedule[0],colors):
            key=int(span[2]);tone=tuple(int(v) for v in col)
            need(self.table.setdefault(key,tone)==tone,'multiple foreground colors in one coat')
        self.clip=clip
        self.last=0

    def advance(self,u):
        r=self.replay; first=r.idx; tip=r.advance(u)
        last=min(len(r.spans),r.idx+1)
        # Repaint only the affected local brush rectangles. No target-image lookup.
        for j in range(first,last):
            _,_,key,fill,lo,hi=r.spans[j];lo=int(lo);hi=int(hi)
            begin=max(lo,self.last-1);stop=min(hi,r.offset)
            if begin>=stop:continue
            q=r.points[begin:stop];margin=int(np.ceil(q[:,2].max()))+2
            x,y=np.maximum(0,np.floor(q[:,:2].min(0)).astype(int)-margin)
            X,Y=np.ceil(q[:,:2].max(0)).astype(int)+margin+1
            box=np.s_[:,:] if fill else np.s_[y:Y,x:X]
            inside=self.clip[box]==key
            opacity=(r.mask[box].astype(np.float32)/255.)[...,None]
            tone=self.colors[j].astype(np.float32)
            dst=self.field[box]
            pixels=np.rint(self.under[box]*(1-opacity)+tone*opacity).astype('uint8')
            np.copyto(dst,pixels,where=inside[...,None])
        self.last=r.offset
        return tip

def scene(folder,master,p):
    p=human_plan(p)
    with np.load(folder/'motion.npz',allow_pickle=False) as data:
        schedules=[tuple(data[k+str(i)] for k in ('spans','points','times')) for i in range(8)]
        coats={i:tuple(data[k+str(i)] for k in ('clip','colors','field')) for i in (3,4,5,6)}
    z=image(folder/'regions.png')[:,:,0].copy()
    h,w=z.shape;out=size(master.shape[1],master.shape[0],p['long_edge'])
    alpha=image(folder/'ink-alpha.png')[:,:,0]
    light=image(folder/'light.png');finish=image(folder/'finish.png')
    paper=np.full_like(light,PAPER);inks=[(176,94,66),(52,76,104)];cuts=p['cuts']
    keys=np.array([[0,1,.5,.5],*p['camera'],[cuts[-2],1,.5,.5],[1,1,.5,.5]])
    cam=PchipInterpolator(keys[:,0],keys[:,1:],axis=0)
    replay=None;prev=-1;stage=-1;diff=[]
    for i,opacity in enumerate((.89,1.)):
        pencil_pass=Replay(i,schedules[i],z);pencil_pass.advance(1.)
        diff.append(np.rint((paper.astype('float32')-inks[i])*pencil_pass.mask[...,None]*(opacity/255)).astype('uint8'))
    def frame(t,preview=False,clean=False):
        nonlocal replay,prev,stage
        i=min(8,max(0,int(np.searchsorted(cuts,t,side='right')-1)))
        u=1. if i==8 else (t-cuts[i])/(cuts[i+1]-cuts[i])
        if i==8:i=7
        if i!=stage or t<prev:
            replay=PaintReplay(brush_index(i),schedules[i],*coats[i]) if i in coats else Replay(brush_index(i),schedules[i],z)
            stage=i
        prev=t;tip=replay.advance(u)
        if i<3:
            page=paper.copy()
            if i==1 and not clean:page=cv.subtract(page,cv.convertScaleAbs(diff[0],alpha=(1-u)**2))
            if i==2:page=cv.subtract(page,cv.convertScaleAbs(diff[1],alpha=.26*(1-u)))
            if i==2:page=compose_ink(page,replay.mask)
            else:
                a=.89 if i==0 else (1 if clean else 1-.74*np.clip((u-.92)/.08,0,1))
                page=layers.blend(page,np.array(inks[i],np.float32),replay.mask.astype('float32')*(a/255))
        elif i in coats:page=compose_ink(replay.field,alpha)
        else:
            # A separate, declared texture pass restores the chosen finish.
            mask=replay.mask.astype('float32')/255
            page=cv.blendLinear(light,finish,1-mask,mask)
        if clean:return page
        zoom,x,y=cam(t);sx=out[0]/w*zoom;sy=out[1]/h*zoom
        # The anchor is a requested center; keep the viewport inside the picture.
        left=np.clip(x*zoom-.5,0,zoom-1)*out[0];top=np.clip(y*zoom-.5,0,zoom-1)*out[1]
        matrix=np.array([[sx,0,-left+(sx-1)/2],[0,sy,-top+(sy-1)/2]])
        if abs(zoom-1)<1.e-6:dst=np.array(Image.fromarray(page).resize(out,Image.Resampling.BICUBIC))
        else:dst=cv.warpAffine(page,matrix,out,flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
        if p['cursor'] and tip is not None:
            x,y,r=tip;px,py=matrix@[x,y,1];r=max(3,round(r*sx))
            q=(round(px),round(py));l=max(0,q[0]-r-3);v=max(0,q[1]-r-3)
            if -r<=px<out[0]+r and -r<=py<out[1]+r:
                roi=dst[v:q[1]+r+4,l:q[0]+r+4];buf=roi.copy();q=(q[0]-l,q[1]-v)
                cv.circle(buf,q,r+1,(255,255,255),1,cv.LINE_AA);cv.circle(buf,q,r,(49,47,77),1,cv.LINE_AA)
                cv.addWeighted(buf,.5,roi,.5,0,roi)
        return dst
    return frame
