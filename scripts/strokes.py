"""Plan centerline and color motion in normalized stage time."""
from core import cv, np, need, finite, math
from scipy.ndimage import gaussian_filter1d
from core import dump
from ink import dab
from painting import apply, plan_pass
import skia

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


def route(strokes,z,order):
    # Keep whole lines. Visit principal contours first and minimize pen-up travel.
    h,w=z.shape; groups={i:[] for i in order}
    for q in strokes:
        x,y=np.rint(q[:,:2]).astype(int).T
        groups[int(np.bincount(z[y.clip(0,h-1),x.clip(0,w-1)]).argmax())].append(q)
    last=np.zeros(2)
    for region,group in groups.items():
        if not group:continue
        ends=np.array([q[[0,-1],:2] for q in group])
        length=np.array([np.linalg.norm(np.diff(q[:,:2],axis=0),axis=1).sum() for q in group])
        weight=np.sqrt(length)*1.4
        for _ in group:
            dist=np.linalg.norm(ends-last,axis=2)-weight[:,None]
            i,reverse=divmod(int(dist.argmin()),2)
            q=group[i][::-1] if reverse else group[i]
            yield 'ink',region,q,length[i]**.84+3
            last=q[-1,:2];weight[i]=-np.inf

def timing(actions):
    rows=[]; points=[];times=[];clock=0.;offset=0;prev=None
    for kind,region,q,weight in actions:
        q=np.asarray(q,dtype=np.float32)
        if prev is not None:
            gap=float(np.linalg.norm(prev-q[0,:2]))
            clock+=min(.24*weight, (.015+.008*math.sqrt(gap))*weight)
        start=clock
        if len(q)==1:
            t=np.array([.32])
        else:
            delta=np.diff(q[:,:2],axis=0);dist=np.linalg.norm(delta,axis=1)
            unit=delta/np.maximum(dist[:,None],1e-6)
            bend=np.r_[0,1-(unit[:-1]*unit[1:]).sum(1)]
            t=np.r_[0,np.cumsum(dist*(1+.8*bend)+.001)];t/=t[-1]
            t=.65*t+.35*np.arccos(np.clip(1-2*t,-1,1))/np.pi
        clock+=float(weight);times.append(start+t*weight);points.append(q)
        rows.append([start,clock,region,kind=='fill',offset,offset+len(q)])
        offset+=len(q);prev=q[-1,:2]
    if not rows:return np.empty((0,6)),np.empty((0,3)),np.empty(0)
    spans=np.array(rows);spans[:,:2]=.002+.974*spans[:,:2]/clock
    return spans,np.concatenate(points),.002+.974*np.concatenate(times)/clock

class Replay:
    """Incrementally apply all sampled contacts. No pixels are painted in flight."""
    def __init__(self,stage,schedule,z):
        self.i=stage;self.z=z;self.mask=np.zeros_like(z,dtype=np.uint8)
        self.spans,self.points,self.times=schedule;self.idx=0;self.offset=0

    def advance(self,u):
        while self.idx<len(self.spans):
            start,end,key,fill,lo,hi=self.spans[self.idx]
            if u<start:return None
            lo=int(lo);hi=int(hi)
            stop=hi if u>=end else lo+int(np.searchsorted(self.times[lo:hi],u,'right'))
            if stop>self.offset:
                q=self.points[max(lo,self.offset-1):stop]
                if self.i<=2:
                    if len(q)==1:dab(self.mask,q[0],q[0])
                    for a,b in zip(q,q[1:]):dab(self.mask,a,b)
                else:apply(self.mask,self.z,'fill' if fill else 'brush',int(key),q,self.i-3)
                self.offset=stop
            if u<end:return self.points[stop-1] if stop>lo and not fill else None
            self.idx+=1
        return None

def plan_motion(p,stages,ink,z,order,out):
    rng=np.random.default_rng(p['seed']);h,w=z.shape
    longest=sorted(ink,key=len,reverse=True);data={};counts={};checks=[]
    def record(i,actions):
        schedule=timing(actions)
        for k,v in zip(('spans','points','times'),schedule):data[k+str(i)]=v
        replay=Replay(i,schedule,z);replay.advance(1.)
        entry=dict(stage=i,actions=len(actions),bucket=sum(a[0]=='fill' for a in actions))
        if i==2:
            from core import image
            delta=cv.absdiff(replay.mask,image(out/'ink-alpha.png')[:,:,0])
            entry['ink_mismatch']=int(np.count_nonzero(delta))
            need(delta.max()==0,'line and replay disagree')
        if i>=3:
            changed=np.any(stages[i-3]!=stages[i-2],axis=2)
            entry['missed']=int((changed & (replay.mask<255)).sum())
            need(entry['missed']==0,'incomplete stroke coverage in pass '+str(i))
        checks.append(entry)
    for i,key in enumerate(('guides','loose')):
        curves=[path_points(s,p['basis'],(w-1,h-1)) for s in p[key]]
        if not curves:
            curves=[gaussian_filter1d(q[:,:2],4 if not i else 1.45,axis=0) for q in longest[:(24 if not i else 260)]]
        counts[key]=len(curves);actions=[]
        for q in curves:
            for echo in ([True,False] if len(q)>25 else [False]):
                noise=gaussian_filter1d(rng.normal(size=q.shape),2.3,axis=0)*(3.2 if echo else .95)
                pts=q+noise+rng.normal(0,1.05 if echo else .24,(1,2))
                tip=(.22 if echo else .62)*(.55+.45*np.sin(np.linspace(0,np.pi,len(q))))
                actions.append(('ink',0,np.column_stack((pts,tip)),len(q)**.72*(.52 if echo else 1)))
        record(i,actions)
    record(2,list(route(ink,z,order['ink'])));counts['chains']=len(ink)
    for i,phase in enumerate(['flat','flat','flat','finish']):
        record(3+i,plan_pass(z,order[phase],stages[i],stages[i+1],rng,i))
    np.savez(out/'motion.npz',**data)
    dump(out/'process.json',checks)
    return counts
