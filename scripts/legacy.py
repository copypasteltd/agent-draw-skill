"""Original Agent Draw: ink separation, stage time maps and source-frame hold."""
from core import Image, cv, dump, finite, image, math, need, np, save, size
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import distance_transform_edt, gaussian_filter1d
from skimage.morphology import skeletonize
import skia

__all__ = ['separate', 'plan_motion', 'make_scene']


def _line_audit(folder, ink, stroke_count):
    # Use the same rounding as the saved ink-alpha.png.
    mask = (np.rint(ink * 255) >= 40).astype('uint8')
    _, _, stats, _ = cv.connectedComponentsWithStats(mask, connectivity=8)
    areas = stats[1:, cv.CC_STAT_AREA]
    tiny = (areas >= 1) & (areas <= 12)
    dump(folder / 'line-audit.json', dict(
        strokes=stroke_count, islands=len(areas), tiny=int(tiny.sum()),
        tiny_share=float(areas[tiny].sum() / max(1, areas.sum()))))


def blend(a,b,t):
    if isinstance(t,np.ndarray) and t.ndim==2: t=t[...,None]
    return np.clip(a*(1-t)+b*t+.5,0,255).astype('uint8')


def blur(x,s):
    return cv.GaussianBlur(x,(0,0),s)


def separate(rgb,p,folder,only_ink=False,ink_filter=None):
    h,w=rgb.shape[:2]
    paper=p['style']=='paper'
    clean=cv.bilateralFilter(rgb,9 if paper else 5,39 if paper else 20,4)
    v=blur(cv.cvtColor(clean,cv.COLOR_RGB2GRAY).astype(np.float32),.42)
    disk=cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7))
    trough=cv.morphologyEx(v,cv.MORPH_BLACKHAT,disk)
    ridge=.46*trough+.32*(blur(v,1.45)-v)+.22*(blur(v,3.25)-v)
    s=blur(v,1.12)
    slope=cv.magnitude(cv.Sobel(s,-1,1,0),cv.Sobel(s,-1,0,1))
    peak=slope/(cv.dilate(slope,disk)+.001)
    strength=p['strength']
    a=np.clip((ridge*strength-(6 if paper else 4.4))/(49 if paper else 43),0,1)**.76
    edge=np.clip((peak-.75)*4,0,1)*np.clip((slope*strength-24)/100,0,1)
    a=np.maximum(a,(.68 if p['style']=='soft' else .38)*edge*(1-blur(a,1.3)))
    _,labels,stats,_=cv.connectedComponentsWithStats((a>.085).astype('uint8'))
    ok=stats[:,4]>(4 if paper else 2);ok[0]=False
    a=blur(a*cv.dilate(ok[labels].astype('uint8'),disk[2:5,2:5].copy()),.35)
    if ink_filter is not None:a=ink_filter(clean,p)
    need((a>.15).sum()>25,'too little linework: inspect the image, increase strength or use soft')
    line=blend(255,np.array([41,34,52],np.float32),a)
    save(folder/'line.png',line);save(folder/'ink-alpha.png',a*255)
    if only_ink:
        # Region order only affects sorting. Count the same chains without a map.
        _line_audit(folder, a, len(chains(a, np.zeros((h, w), 'uint8'), [0])))
        return
    under=cv.inpaint(clean,(a>.29).astype('uint8'),3,cv.INPAINT_NS)
    under=cv.bilateralFilter(under,11,45,6)
    # Quantize a smoothed, inpainted field, not the ink. Preserve source hue.
    pal=Image.fromarray(under).quantize(colors=p['colors'],method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
    ids=cv.medianBlur(np.array(pal),5)
    colors=np.asarray(pal.getpalette(),np.float32).reshape(-1,3)
    field=blur(colors[ids],.7)
    flat=blend(field,np.array([50,39,62],np.float32),.94*a)
    luma=cv.cvtColor(under,cv.COLOR_RGB2GRAY).astype('float32')
    shadow=np.clip((blur(luma,10)-luma-1)/19,0,1)
    shape=blur((shadow>.25).astype(np.float32),.75)
    dark=blend(flat,under,.25+.32*shadow).astype('float32')-shape[...,None]*[12,12,6]
    dark=blend(dark,clean,.12+.52*a)
    light=blend(blend(dark,clean,.57),rgb,.09+.31*a)
    for name,img in [('flat',flat),('shadow',dark),('light',light)]:save(folder/(name+'.png'),img)
    return a,clean,ids,[line,flat,dark,light,rgb]


def path_points(s,basis,wh):
    tokens=s.split(); need(tokens and tokens[0]=='M' and tokens.count('M')==1, 'one initial M per stroke')
    path=skia.Path(); i=0
    scale=(wh[0]/basis[0],wh[1]/basis[1])
    while i<len(tokens):
        op=tokens[i]; n={'M':2,'L':2,'Q':4,'C':6}.get(op)
        need(n is not None and i+n<len(tokens),'bad path command: '+op)
        a=list(map(float,tokens[i+1:i+1+n]));i+=n+1
        need(finite(a) and all(0<=x<=basis[j%2] for j,x in enumerate(a)), 'path outside basis')
        getattr(path, {'M':'moveTo','L':'lineTo','Q':'quadTo','C':'cubicTo'}[op])(*[x*scale[j%2] for j,x in enumerate(a)])
    m=skia.PathMeasure(path,False,2);length=m.getLength()
    need(length>.3,'zero-length path')
    return np.array([tuple(m.getPosTan(float(v))[0]) for v in np.linspace(0,length,max(4,round(length/2)))])


def chains(ink,z,order,*,whole=False):
    h,w=z.shape; left=set(map(int,np.flatnonzero(skeletonize(ink>.154))))
    offsets=[1,-1,w,-w,w-1,w+1,-w-1,1-w]
    def neighbours(i):
        return [i+a for a in offsets if i+a in left and abs(i%w-(i+a)%w)<=1]
    paths=[];label=z.ravel();rank={k:i for i,k in enumerate(order)}
    tile=max(32,max(h,w)//11)
    for first in sorted(left,key=lambda i:(len(neighbours(i))>1,i)):
        if first not in left:continue
        i=first;seg=[]
        while True:
            left.remove(i);seg.append(i);ns=neighbours(i)
            if not ns:break
            if len(ns)==1 or len(seg)<2:i=ns[0];continue
            u=seg[-min(5,len(seg))];dx=i%w-u%w;dy=i//w-u//w
            def tangent(j):
                x=j%w-i%w;y=j//w-i//w
                return (dx*x+dy*y)/math.hypot(x,y)
            i=max(ns,key=tangent)
        stride=len(seg) if whole else 260
        for k in range(0,len(seg),stride):
            a=np.asarray(seg[k:k+stride]);n=len(a)
            if n<4:continue
            if a[-1]//w<a[0]//w-6:a=a[::-1]
            key=rank[int(np.bincount(label[a]).argmax())]
            u=int(a[n//2]);row=u//w//tile;col=(u%w)//tile
            paths.append(((key,row,-col if row%2 else col,-n//25),a))
    return [np.column_stack((a%w,a//w)) for _,a in sorted(paths,key=lambda pair:pair[0])]


def timeline(paths,shape,rng,pencil=False):
    h,w=shape;ink=np.zeros(shape,'uint8');m=np.full(shape,2.,np.float32)
    lengths=np.array([len(a)**.85*rng.uniform(.82,1.2) for a in paths]); cursor=[];clock=.001
    for q,duration in zip(paths,.976*lengths/lengths.sum()):
        t=np.linspace(0,1,len(q));ts=clock+duration*(.52*t+.42*t*t*(3-2*t))
        if pencil:
            for j in ([1,0] if len(q)>12 else [0]):
                q2=q+gaussian_filter1d(rng.normal(size=q.shape),2.4,axis=0)*(3.3 if j else 1.2)+rng.normal(0,1.4 if j else .36,(1,2))
                pts=np.rint(q2).astype('int32');smooth=np.rint(q2*16).astype('int32')
                cv.polylines(ink,[smooth],False,76 if j else int(rng.integers(168,234)),1,cv.LINE_AA,4)
                for k in range(1,len(q)):
                    cv.line(m,tuple(pts[k-1]),tuple(pts[k]),float(ts[k]),3)
        else:m[q[:,1],q[:,0]]=ts
        cursor.append(np.column_stack((ts,q)));clock+=duration
    if pencil:
        m=cv.erode(m,np.ones((3,3),np.uint8));ink[m>1]=0
    else:
        iy,ix=distance_transform_edt(m>1,return_distances=False,return_indices=True);m=m[iy,ix]
    return ink,m,np.concatenate(cursor).astype('float32')


def colors(z,order,before,after,rng,stage):
    change=cv.absdiff(after,before).mean(2).astype('float32');times=np.zeros(z.shape,np.float32)
    ys,xs=np.indices(z.shape,dtype='int32');groups=[];tracks=[]
    for k in order:
        mask=z==k;xx=xs[mask];yy=ys[mask]
        weight=len(xx)**.66*(6+change[mask].mean())**.36
        groups.append((xx,yy,weight))
    unit=.961/sum(g[2] for g in groups);start=.001
    for x,y,w in groups:
        duration=w*unit;theta=rng.uniform(-.98,.98)+stage*.41
        u=x*math.cos(theta)+y*math.sin(theta);v=y*math.cos(theta)-x*math.sin(theta)
        radius=max(3,min(np.ptp(u)/4,max(z.shape)*[.037,.025,.032,.017][stage]))
        u+=radius*(.17*np.sin(.018*v)+.09*np.sin(.046*v+.007*u))
        row=np.floor((u-u.min())/radius);v=(v-v.min())/(np.ptp(v)+1)
        pos=row+.94*np.where(row%2==0,v,1-v)+.035*(u/radius%1)
        if stage==3:pos+=1.4*(after[y,x].mean(1)>243)
        idx=np.argsort(pos);x=x[idx];y=y[idx]
        t=np.cumsum((change[y,x]+4)**.45,dtype=np.float64);t/=t[-1]
        ts=start+duration*(.01+.96*(.84*t+.16*t*t*(3-2*t)))
        times[y,x]=ts;step=max(1,len(x)//2300)
        tracks.append(np.column_stack((ts[::step],x[::step],y[::step])))
        start+=duration
    need(times.min()>0 and times.max()<1,'incomplete color map')
    return times,np.concatenate(tracks).astype('float32')


def plan_motion(p,stages,ink,z,order,out,clock_fn=timeline,paint_fn=colors):
    rng=np.random.default_rng(p['seed']);h,w=z.shape
    strokes=chains(ink,z,order['ink'])
    need(strokes, 'no connected ink: check source or line settings')
    _line_audit(out, ink, len(strokes))
    longest=sorted(strokes,key=len,reverse=True)
    masks=[];maps=[];tracks=[];counts={}
    for j,key in enumerate(('guides','loose')):
        arr=[path_points(s,p['basis'],(w-1,h-1)) for s in p[key]]
        if not arr:
            subset=longest[:min(24 if j==0 else 260, max(1,len(longest)//(8 if j==0 else 2)))]
            arr=[gaussian_filter1d(q.astype(float),4 if j==0 else 1.45,axis=0)[::2] for q in subset]
        counts[key]=len(arr)
        alpha,t,pen=clock_fn(arr,z.shape,rng,True)
        masks.append(alpha);maps.append(t);tracks.append(pen)
    _,t,pen=clock_fn(strokes,z.shape,rng);maps.append(t);tracks.append(pen)
    for i,stage in enumerate(['flat','flat','flat','finish']):
        t,pen=paint_fn(z,order[stage],stages[i],stages[i+1],rng,i)
        maps.append(t);tracks.append(pen)
    counts['chains']=len(strokes)
    np.savez(out/'motion.npz',masks=np.stack(masks),maps=np.stack(maps),**{f'pen{i}':q for i,q in enumerate(tracks)})
    dump(out / 'process.json', dict(
        replay=p.get('mode','exact'), variable_width_brush_audit=False, counts=counts,
        note='区域时间图回放，非变宽笔刷。'))
    return counts


def make_scene(folder, master, p):
    with np.load(folder/'motion.npz',allow_pickle=False) as data:
        masks=data['masks'];times=data['maps'];pens=[data['pen'+str(i)] for i in range(7)]
    targets=[image(folder/(s+'.png')) for s in ['line','flat','shadow','light']]
    h,w=targets[0].shape[:2];out=size(master.shape[1],master.shape[0],p['long_edge'])
    # Only the scene receives the original master. Do not rewrite reviewed assets.
    if not (folder / 'finish.png').exists():
        save(folder / 'finish.png', master)
    final=np.array(Image.fromarray(master).resize(out,Image.Resampling.BICUBIC))
    targets.append(cv.resize(master,(w,h),interpolation=cv.INTER_AREA))
    balanced=p.get('mode')=='balanced'
    cuts=p['cuts'];paper=np.full_like(targets[0],[255,253,248]);inks=[(176,94,66),(52,76,104)]
    drafts=[cv.convertScaleAbs((paper.astype('float32')-ink)*(a[...,None]/255.)) for a,ink in zip(masks,inks)]
    keys=np.array([[0,1,.5,.5],*p['camera'],[cuts[-2],1,.5,.5],[1,1,.5,.5]])
    cam=PchipInterpolator(keys[:,0],keys[:,1:],axis=0)
    def frame(t, preview=False, clean=False):
        i=min(7,max(0,int(np.searchsorted(cuts,t,side='right')-1)))
        if i==7:return final
        u=(t-cuts[i])/(cuts[i+1]-cuts[i]);m=times[i]
        if i<=2:
            a1=(1 if i==0 else (1-u)**2 if i==1 else 0)
            a2=(0 if i==0 else 1-.74*np.clip((u-.92)/.08,0,1) if i==1 else .26*(1-u))
            if clean and i==1:a1,a2=0.,1.
            page=paper.copy()
            for j,a in enumerate([a1,a2]):
                if a>0:
                    diff=cv.convertScaleAbs(drafts[j],alpha=float(a))
                    if j==i:cv.subtract(page,diff,page,mask=cv.compare(m,float(u),cv.CMP_LE))
                    else:cv.subtract(page,diff,page)
            if i==2:cv.copyTo(targets[0],cv.compare(m,float(u),cv.CMP_LE),page)
        else:
            if balanced:
                span=.004 if i==3 else .009
                mask=np.clip((u-m)/span+.5,0.,1.).astype('float32')
            else:
                mask=np.clip((u-m)/(.012 if i==3 else .028),0.,1.).astype('float32')
            page=cv.blendLinear(targets[i-3],targets[i-2],1-mask,mask)
        if clean:return page
        zoom,x,y=cam(t);sx=out[0]/w*zoom;sy=out[1]/h*zoom
        # The anchor is a requested center; keep the viewport inside the picture.
        left=np.clip(x*zoom-.5,0,zoom-1)*out[0];top=np.clip(y*zoom-.5,0,zoom-1)*out[1]
        matrix=np.array([[sx,0,-left+(sx-1)/2],[0,sy,-top+(sy-1)/2]])
        dst=cv.warpAffine(page,matrix,out,flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
        if p['cursor'] and .002<u<.962:
            track=pens[i];k=min(len(track)-1,np.searchsorted(track[:,0],u))
            if balanced and k and (np.linalg.norm(track[k,1:]-track[k-1,1:])>.075*max(h,w) or track[k,0]-u>.003):return dst
            x,y=track[k,1:];px,py=matrix@[x,y,1];r=int(np.clip(max(out)*(.004 if i<3 else .011),3,24))
            q=(round(px),round(py));l=max(0,q[0]-r-3);v=max(0,q[1]-r-3)
            if -r<=px<out[0]+r and -r<=py<out[1]+r:
                roi=dst[v:q[1]+r+4,l:q[0]+r+4];buf=roi.copy();q=(q[0]-l,q[1]-v)
                cv.circle(buf,q,r+1,(255,255,255),1,cv.LINE_AA);cv.circle(buf,q,r,(49,47,77),1,cv.LINE_AA)
                cv.addWeighted(buf,.5,roi,.5,0,roi)
        return dst
    return frame
