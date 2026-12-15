"""Conservative raster ink and arc-paced strokes on the original time-map engine."""
import legacy
from core import cv, np, need, dump, save
from scipy.ndimage import gaussian_filter1d

def neutral_ink(rgb,p):
    paper=p['style']=='paper'
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    v=cv.bilateralFilter(gray,7,23 if paper else 15,3).astype('float32')
    v=legacy.blur(v,.48)
    gain=p['strength']*p['ink_detail']**.5
    # Opposing shoulders support genuine dark lines. Do not draw both banks of a wash.
    ridge=np.zeros_like(v)
    for dx,dy in ((2,0),(0,2),(2,2),(2,-2),(4,0),(0,4)):
        pad=cv.copyMakeBorder(v,4,4,4,4,cv.BORDER_REFLECT_101)
        h,w=v.shape
        a=pad[4+dy:4+dy+h,4+dx:4+dx+w]-v
        b=pad[4-dy:4-dy+h,4-dx:4-dx+w]-v
        ridge=np.maximum(ridge,.82*np.minimum(a,b)+.09*(a+b))
    alpha=np.clip((ridge*gain-5)/60,0,1)**.76
    # Thin single transitions for silhouettes without a dark stroke.
    s=legacy.blur(v,.92)
    grad=cv.magnitude(cv.Sobel(s,-1,1,0),cv.Sobel(s,-1,0,1))
    edge=cv.Canny(np.uint8(s),45/gain,108/gain,L2gradient=True).astype('float32')/255
    edge*=np.clip((grad-25)/115,0,1)*(1-cv.dilate(alpha,np.ones((5,5),'uint8')))
    alpha=np.maximum(alpha,edge*(.72 if p['style']=='soft' else .58))
    _,labels,stats,_=cv.connectedComponentsWithStats((alpha>.15).astype('uint8'),connectivity=8)
    keep=stats[:,4]>=max(6,round(14/gain));keep[0]=False
    support=cv.dilate(keep[labels].astype('uint8'),np.ones((3,3),'uint8'))
    return legacy.blur(alpha*support,.47)

def separate(rgb,p,folder,only_ink=False):
    return legacy.separate(rgb,p,folder,only_ink,ink_filter=neutral_ink)

def strokes_clock(paths,shape,rng,pencil=False):
    if pencil:return legacy.timeline(paths,shape,rng,True)
    h,w=shape;clock=.001;track=[];m=np.full(shape,2.,np.float32)
    weights=np.array([len(q)**.89 for q in paths])
    for q,dt in zip(paths,.994*weights/weights.sum()):
        xy=gaussian_filter1d(q.astype(float),1.3,axis=0)
        delta=np.diff(xy,axis=0);ds=np.linalg.norm(delta,axis=1)
        d=delta/np.maximum(ds[:,None],1e-5)
        t=np.r_[0,np.cumsum((ds+.01)*(1+.8*np.r_[0,1-(d[:-1]*d[1:]).sum(1)]))]
        t/=t[-1];ts=clock+.955*dt*(.68*t+.32*np.arccos(1-2*t)/np.pi)
        m[q[:,1],q[:,0]]=ts;track.append(np.column_stack((ts,xy)));clock+=dt
    iy,ix=legacy.distance_transform_edt(m>1,return_distances=False,return_indices=True)
    return None,m[iy,ix],np.concatenate(track).astype('float32')

def sweeps(z,order,before,after,rng,stage):
    # Keep every regional pass continuous. Allocate time by visible work, not bucket count.
    a=cv.absdiff(before,after).mean(2);m=np.zeros(z.shape,np.float32);pens=[]
    weight=np.sqrt(a+1.)
    unit=.992/weight.sum();t0=.001
    for key in order:
        y,x=np.nonzero(z==key)
        if not len(y):continue
        theta=.5*np.arctan2(2*np.mean((x-x.mean())*(y-y.mean())),x.var()-y.var())
        theta+=rng.uniform(-.19,.19)+stage*.27
        u=x*np.cos(theta)+y*np.sin(theta);v=-x*np.sin(theta)+y*np.cos(theta)
        width=max(4,min(max(z.shape)*[.042,.029,.036,.021][stage],np.ptp(v)/3))
        v+=width*(.18*np.sin(u*.019)+.06*np.sin(u*.035+key))
        band=np.floor((v-v.min())/width);fraction=(u-u.min())/(np.ptp(u)+1)
        # Fan around the tip to prevent a straight scanning front.
        phase=band+.83*np.where(band%2==0,fraction,1-fraction)+.145*((v-v.min())/width-band-.5)**2
        idx=np.argsort(phase);x=x[idx];y=y[idx]
        elapsed=np.cumsum(weight[y,x])*unit;duration=elapsed[-1]
        t=elapsed/duration;ts=t0+duration*(.88*t+.12*t*t*(3-2*t))
        m[y,x]=ts;step=max(1,len(x)//3000)
        pens.append(np.column_stack([ts[::step],x[::step],y[::step]]));t0+=duration
    need(m.min()>0 and m.max()<1,'uncovered region')
    return m,np.concatenate(pens).astype('float32')

def plan_motion(p,stages,ink,z,order,out):
    return legacy.plan_motion(p,stages,ink,z,order,out,clock_fn=strokes_clock,paint_fn=sweeps)
