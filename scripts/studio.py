"""Artist-session clock. Events use source-independent fractions of a drawing pass."""
from core import np, cv, math, image, read, dump, need, size, sheet, Image
from strokes import Replay
from scipy.interpolate import PchipInterpolator
from studio_history import History, make_trial
from studio_palette import draw_palette
from studio_view import view_matrix, transform
import human

def ease(x):
    v=min(1.,max(0.,float(x)))
    return v*v*(3.-2.*v)

def stage_events(i,schedule,p,log,colors,meta,parts,shape):
    spans,points,times=schedule
    if not len(spans):return
    opt=p['studio'];h,w=shape;fps=p['fps']
    start,end=p['cuts'][i:i+2];seconds=(end-start)*p['seconds']
    if colors is not None:
        previous=None;prev_end=0.
        for j,row in enumerate(spans):
            a,b,k,_,lo,hi=row;rgb=colors[j]
            if rgb!=previous:
                first=times[int(lo)]
                gap=first-prev_end
                log.append(dict(op='mix' if gap*fps*seconds>=1.8 else 'switch',stage=i,
                                start=float(prev_end),end=float(first),rgb=list(rgb),
                                region=parts[int(k)]['name'],material=parts[int(k)]['material']))
            prev_end=float(b);previous=rgb
    if i in (1,2) and seconds>=2.:
        # Place revisions at long meaningful strokes. Reserve pen-up time and slow the retry.
        count=opt['revisions']
        count=(1 if count>=2 else 0) if i==1 else count-int(count>=2)
        count=min(count,int(seconds/2.35))
        scores=[]
        for j,(a,b,k,_,lo,hi) in enumerate(spans):
            if a<.065 or b>.92 or hi-lo<8:continue
            path=points[int(lo):int(hi),:2]; extent=float(np.linalg.norm(np.ptp(path,axis=0)))
            if extent<min(w,h)*.085:continue
            if i==2 and parts[int(k)]['role']=='background':continue
            centre=path.mean(axis=0)/[w,h]
            if np.any((centre<.13)|(centre>.87)):continue
            if i==2 and parts[int(k)]['role'] not in ('body','contact'):continue
            centre_bias=1.-.85*float(np.linalg.norm(centre-.5))
            score=extent*centre_bias*(.65 if i==1 and j%2==0 else 1.)
            scores.append((score,j))
        picks=[]
        for score,j in sorted(scores,reverse=True):
            if len(picks)>=count:break
            if any(abs(spans[j,0]-spans[k,0])<min(.25,.55/count) for k in picks):continue
            picks.append(j)
        if picks:
            budget=min(.26,.94*len(picks)/seconds);slot=budget/len(picks);offset=0.
            for j,row in enumerate(spans):
                a,b,k,_,lo,hi=row;lo=int(lo);hi=int(hi)
                span=b-a;a=a*(1-budget)+offset;span*=1-budget
                if j in picks:
                    trial=make_trial(points[lo:hi],shape,p['seed']+i*10000+j)
                    centre=np.mean(trial[:,:2],axis=0).tolist()
                    log.append(dict(op='trial',stage=i,start=float(a),end=float(a+.72*slot),
                                    lift=float(a+.49*slot),undo=float(a+.61*slot),
                                    retry_end=float(a+slot+span),stroke=int(j),seed=p['seed']+i*10000+j,
                                    center=centre,lo=lo,hi=hi))
                    a+=.72*slot;span+=.28*slot;offset+=slot
                times[lo:hi]=a+(times[lo:hi]-row[0])*span/(b-row[0])
                row[0]=a;row[1]=a+span
    # Rotate in groups around a selected gesture, never on each dab.
    if opt['rotation'] and opt['angle_limit'] and seconds>2.6 and i in (2,3,4,7):
        candidates=[]
        for j,(a,b,k,_,lo,hi) in enumerate(spans):
            if a<.18 or b>.82 or hi-lo<3:continue
            path=points[int(lo):int(hi)]
            delta=path[-1,:2]-path[0,:2];length=float(np.linalg.norm(delta))
            if length<.05*min(w,h):continue
            deg=math.degrees(math.atan2(delta[1],delta[0]));desired=(64.-deg+90.)%180.-90.
            if abs(desired)<7:continue
            if i==2 and parts[int(k)]['role']=='background':continue
            if i in (3,4) and parts[int(k)]['role']=='background':continue
            center=path[:,:2].mean(axis=0)/[w,h]
            if np.any((center<.13)|(center>.87)):continue
            if any(e["op"]=="trial" and e["stage"]==i and abs((a+b)/2-e["start"])<.14 for e in log):continue
            if i==7 and parts[int(k)]["role"]=="background":continue
            score=length*(1.-.65*np.linalg.norm(center-.5))*(1.3 if meta and meta[j].get('tier') in ('contour','structure') else 1.)
            candidates.append((score,j,desired))
        if candidates:
            _,j,desired=max(candidates);row=spans[j];path=points[int(row[4]):int(row[5])]
            mid=float((row[0]+row[1])/2);half=min(.17,1.95/seconds)
            log.append(dict(op='rotate',stage=i,start=mid-half,end=mid+half,
                            angle=round(float(np.clip(.47*desired,-opt['angle_limit'],opt['angle_limit'])),2),
                            center=np.mean(path[:,:2],axis=0).tolist(),stroke=int(j)))

def finalize_events(folder,p,data,log,events,z):
    # Pick a real interior pixel from the previous pigment layer during longer mix windows.
    for i in (4,5,6):
        best=[e for e in log if e['op']=='mix' and e['stage']==i and (e['end']-e['start'])*(p['cuts'][i+1]-p['cuts'][i])*p['seconds']>=.24]
        if not best:continue
        spans=data['spans'+str(i)];points=data['points'+str(i)]
        for e in best[:2]:
            k=int(np.argmin(abs(spans[:,0]-e['end'])))
            x,y=np.rint(points[int(spans[k,4]),:2]).astype(int)
            e['pick']=[int(x),int(y)];e['sample']=data['field'+str(i)][y,x].tolist()
    log.append(dict(stage=1,op='dim_sketch',start=.81,end=.98,opacity=p['studio']['rough_opacity']))
    log.append(dict(stage=2,op='hide_sketch',start=.88,end=.965))
    # Verify trials on the actual pre-stroke canvas, including local restoration.
    for e in log:
        i=e['stage'];t0,t1=p['cuts'][i:i+2]
        for field in ('start','end','undo','lift','retry_end'):
            if field in e:e[field+'_s']=round((t0+e[field]*(t1-t0))*p['seconds'],6)
        if e['op']!='trial':
            events.append(dict(e,op='studio_'+e['op'],start=e['start_s'],end=e['end_s']))
            continue
        sched=tuple(data[k+str(i)] for k in ('spans','points','times'))
        r=Replay(i,sched,z);r.advance(e['start']);before=r.mask.copy()
        trial=make_trial(sched[1][e['lo']:e['hi']],z.shape,e['seed'])
        history=History(r.mask);history.begin(trial);history.draw(1.);changed=history.changed
        restored=history.undo()
        need(restored==changed and np.array_equal(before,r.mask),'trial undo mismatch')
        e['restored_pixels']=changed;history.discard()
        events.append(dict(op='try_stroke',stage=human.STAGES[i],start=e['start_s'],end=e['lift_s'],stroke=e['stroke']))
        events.append(dict(op='undo',stage=human.STAGES[i],start=e['undo_s'],end=e['end_s'],restored_pixels=changed))
    events.sort(key=lambda e:e.get('at',e.get('start',0)))
    dump(folder/'studio.json',dict(version=1,simulation=True,options=p['studio'],
         cuts=p['cuts'],events=sorted(log,key=lambda e:e['start_s'])))

def panel_state(log,i,u):
    # Do not infer the next color from a future frame. Mixing happens in a reserved lift.
    prev=(41,34,52);recent=[];result=None
    for e in log:
        if e['op'] not in ('mix','switch'):continue
        if i<e['stage']:break
        rgb=e['rgb']
        if i>e['stage'] or u>=e['end']:
            result=(rgb,prev,1.,recent[-6:])
            recent.append(rgb);prev=rgb
        elif e['op']=='mix' and u>=e['start']:
            f=(u-e['start'])/(e['end']-e['start'])
            if 'pick' in e: return rgb,e['sample'],ease((f-.29)/.71),recent[-6:]
            return rgb,prev,ease(f),recent[-6:]
        else:break
    return result

def guide_alpha(i,u,base):
    if i==0:return .72,0.
    if i==1:return .20*(1-ease(u/.32)), .91-(.91-base)*ease((u-.81)/.17)
    # Rough remains faint while inking and disappears before the flats check.
    if i==2:return 0.,base*(1-.47*ease((u-.55)/.08))*(1-ease((u-.88)/.085))
    return 0.,0.

def loupe(dst,pt,rgb):
    x,y=pt;r=max(12,round(min(dst.shape[:2])*.033))
    cv.circle(dst,(x,y),r,(254,254,254),3,cv.LINE_AA)
    cv.circle(dst,(x,y),r,tuple(map(int,rgb)),max(3,r//4),cv.LINE_AA)
    cv.drawMarker(dst,(x,y),(115,115,115),cv.MARKER_CROSS,r//2,1,cv.LINE_AA)

def scene(folder,master,p):
    from human import PaintReplay,brush_index,human_plan,compose_ink,layers,INK,PAPER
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
    opts=p['studio'];log=read(folder/'studio.json')['events']
    hist=None;active_id=None
    def frame(t,preview=False,clean=False):
        nonlocal replay,prev,stage,hist,active_id
        i=min(8,max(0,int(np.searchsorted(cuts,t,side='right')-1)))
        u=1. if i==8 else (t-cuts[i])/(cuts[i+1]-cuts[i])
        if i==8:i=7
        if i!=stage or t<prev:
            replay=PaintReplay(brush_index(i),schedules[i],*coats[i]) if i in coats else Replay(brush_index(i),schedules[i],z)
            stage=i;active_id=None;hist=None
        prev=t; trial=None; angle=0.;weight=0.;anchor=None; retry=None
        for e in log:
            if e['stage']!=i:continue
            if e['op']=='trial':
                if e['start']<=u<e['undo']:trial=e
                if e['start']-.03<=u<e['retry_end']+.032:retry=e
            elif e['op']=='rotate' and e['start']<u<e['end'] and not clean:
                f=(u-e['start'])/(e['end']-e['start'])
                weight=ease(min(f,1-f)*3.65);angle=e['angle']*weight;anchor=e['center']
        # Cancel before advancing the accepted path. Scrubbing backwards rebuilds the mask.
        if hist is not None and active_id!=trial:
            hist.undo();hist.discard();hist=None;active_id=None
        tip=replay.advance(u)
        if trial is not None:
            if hist is None:
                q=schedules[i][1][trial['lo']:trial['hi']]
                hist=History(replay.mask);hist.begin(make_trial(q,z.shape,trial['seed']));active_id=trial
            tip=hist.draw(min(1.,(u-trial['start'])/(trial['lift']-trial['start'])))
        if i<3:
            g,s=guide_alpha(i,u,opts['rough_opacity'])
            page=paper.copy()
            if i==0:page=layers.blend(page,np.array(inks[0]),replay.mask.astype(np.float32)*(g/255))
            if i==1:
                if not clean and g>0:page=cv.subtract(page,cv.convertScaleAbs(diff[0],alpha=g/.89))
                page=layers.blend(page,np.array(inks[1]),replay.mask.astype(np.float32)*((1. if clean else s)/255))
            if i==2:
                if s>0 and not clean:
                    # Unfinished areas keep their underdrawing; the active ink conceals only local pencil.
                    mask=cv.dilate(replay.mask,np.ones((7,7),'uint8'))
                    f=(1.-mask.astype(np.float32)*.75/255)*s
                    page=cv.subtract(page,(diff[1]*f[...,None]).astype('uint8'))
                page=compose_ink(page,replay.mask)
        elif i in coats:page=compose_ink(replay.field,alpha)
        else:
            mask=replay.mask.astype('float32')/255
            page=cv.blendLinear(light,finish,1-mask,mask)
        if clean:return page
        zoom,x,y=cam(t)
        if anchor is not None:
            x+=weight*(anchor[0]/w-x)*.68;y+=weight*(anchor[1]/h-y)*.68
            zoom+=weight*(max(zoom,1.28)-zoom)
        if retry is not None:
            v=ease(min((u-retry['start']+.03)/.03,(retry['retry_end']+.032-u)/.032))
            x+=v*(retry['center'][0]/w-x);y+=v*(retry['center'][1]/h-y);zoom+=v*(max(zoom,1.75)-zoom)
        if retry is not None and not clean:
            # The trial, removal and replacement share the same camera anchor.
            angle*=1-v
        if t>=cuts[-2]:zoom=1.;angle=0.;tip=None
        matrix=view_matrix((h,w),out,zoom,x,y,angle)
        dst=transform(page,out,matrix)
        if p['cursor'] and tip is not None:
            x,y,r=tip;px,py=matrix@[x,y,1];r=max(3,round(r*np.hypot(*matrix[:,0])))
            q=(round(px),round(py));l=max(0,q[0]-r-3);v=max(0,q[1]-r-3)
            if -r<=px<out[0]+r and -r<=py<out[1]+r:
                roi=dst[v:q[1]+r+4,l:q[0]+r+4];buf=roi.copy();q=(q[0]-l,q[1]-v)
                cv.circle(buf,q,r+1,(255,255,255),1,cv.LINE_AA);cv.circle(buf,q,r,(49,47,77),1,cv.LINE_AA)
                cv.addWeighted(buf,.5,roi,.5,0,roi)
        if opts['palette'] and 3<=i<=6:
            sel=panel_state(log,i,u)
            if sel:
                for event in log:
                    if 'pick' not in event or event['stage']!=i:continue
                    lo,hi=event['start'],event['end']
                    if lo<=u<lo+.32*(hi-lo):
                        xx,yy=event['pick'];pt=tuple(np.rint(matrix@[xx,yy,1]).astype(int))
                        loupe(dst,pt,replay.field[yy,xx])
                col,old,mix,recent=sel;opacity=ease((t-cuts[3])*p['seconds']/.22)*ease((cuts[7]-t)*p['seconds']/.22)
                draw_palette(dst,col,old,mix,human.STAGES[i],recent,opacity,opts['side'])
        return dst
    return frame

def review(folder,p,frame):
    spec=read(folder/'studio.json');log=spec['events'];stamps=[]
    for kind in ('trial','rotate','mix'):
        choices=[e for e in log if e['op']==kind]
        if not choices:continue
        e=max(choices,key=lambda a:(a['stage']==2,a['end_s']-a['start_s']))
        start=e['start_s'];end=e['end_s']
        if kind=='trial':stamps+=[(start,'Before'),(e['lift_s'],'Trial'),((e['undo_s']+end)/2,'Undo'),(e['retry_end_s'],'Retry')]
        else:stamps.extend((start+(end-start)*x,kind) for x in (.01,.4,.68,.98))
    if not stamps:stamps=[(p['seconds']*t,'Layer') for t in (.10,.20,.31,.55)]
    arr=[];labels=[]
    for t,name in sorted(stamps):
        pic=frame(t/p['seconds']);arr.append(cv.resize(pic,size(pic.shape[1],pic.shape[0],380),interpolation=cv.INTER_AREA))
        labels.append(f'{name}  {t:.2f}s')
    sheet(folder/'studio-review.jpg',arr,labels)
