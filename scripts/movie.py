"""Render reviewed stroke schedules in the original frame, then audit encoded bytes."""
from core import cv, Image, np, need, save, sheet, image, size, sp
from scipy.interpolate import PchipInterpolator
import wave

from strokes import Replay
from layers import blend

def make_scene(folder, master, p):
    if p.get('real_artist'):
        from studio import scene
        return scene(folder,master,p)
    if p.get('humanize'):
        from human import scene
        return scene(folder,master,p)
    if p['mode']!='diffusion':
        from legacy import make_scene as mapped
        return mapped(folder,master,p)
    with np.load(folder/'motion.npz',allow_pickle=False) as data:
        schedules=[tuple(data[k+str(i)] for k in ('spans','points','times')) for i in range(7)]
    z=image(folder/'regions.png')[:,:,0].copy()
    targets=[image(folder/(s+'.png')) for s in ['line','flat','shadow','light']]
    h,w=targets[0].shape[:2];out=size(master.shape[1],master.shape[0],p['long_edge'])
    targets.append(image(folder/'finish.png'))
    cuts=p['cuts'];paper=np.full_like(targets[0],[255,253,248]);inks=[(176,94,66),(52,76,104)]
    keys=np.array([[0,1,.5,.5],*p['camera'],[cuts[-2],1,.5,.5],[1,1,.5,.5]])
    cam=PchipInterpolator(keys[:,0],keys[:,1:],axis=0)
    replay=None;prev=-1
    guide=Replay(0,schedules[0],z);guide.advance(1.)
    diff=[np.rint((paper.astype('float32')-inks[0])*guide.mask[...,None]*(.89/255)).astype('uint8')]
    rough=Replay(1,schedules[1],z);rough.advance(1.)
    diff.append(np.rint((paper.astype('float32')-inks[1])*rough.mask[...,None]/255).astype('uint8'))
    def frame(t, preview=False, clean=False):
        nonlocal replay,prev
        i=min(7,max(0,int(np.searchsorted(cuts,t,side='right')-1)))
        if i==7:i=6;u=1.
        else:u=(t-cuts[i])/(cuts[i+1]-cuts[i])
        if replay is None or replay.i!=i or t<prev:replay=Replay(i,schedules[i],z)
        prev=t;tip=replay.advance(u)
        if i<3:
            page=paper.copy()
            if i==1 and not clean:page=cv.subtract(page,cv.convertScaleAbs(diff[0],alpha=(1-u)**2))
            if i==2:page=cv.subtract(page,cv.convertScaleAbs(diff[1],alpha=.26*(1-u)))
            if i==2:page=blend(page,np.array([41,34,52],np.float32),replay.mask.astype('float32')/255)
            else:
                a=.89 if i==0 else (1 if clean else 1-.74*np.clip((u-.92)/.08,0,1))
                page=blend(page,np.array(inks[i],np.float32),replay.mask.astype('float32')*(a/255))
        else:
            mask=replay.mask.astype('float32')/255
            page=cv.blendLinear(targets[i-3],targets[i-2],1-mask,mask)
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

def proof(folder,master,p):
    frame=make_scene(folder,master,p);cuts=p['cuts'];arr=[];labels=[]
    for i in range(8):
        for a in (.39,.993):
            t=cuts[i]+a*(cuts[i+1]-cuts[i]);pic=frame(t)
            arr.append(cv.resize(pic,size(pic.shape[1],pic.shape[0],360),interpolation=cv.INTER_AREA))
            labels.append(f'{t*p["seconds"]:.2f}s')
            if i<2 and a>.9:
                name=['structure','sketch'][i]
                # Full-strength blue pencil before lowering its opacity.
                save(folder/(name+'.png'),frame(t,clean=True))
    sheet(folder/'preview.jpg',arr,labels)
    if p.get('real_artist'):
        from studio import review
        review(folder,p,frame)

def encode(folder,root,master,p):
    frame=make_scene(folder,master,p);fps=p['fps'];sec=p['seconds'];w,h=size(master.shape[1],master.shape[0],p['long_edge'])
    args=['ffmpeg','-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-framerate',str(fps),'-i','pipe:0']
    if p['audio']!='silent':
        audio=root/'music.wav'
        if p['audio']=='score':
            from score import make_score
            audio=folder/'score.wav';make_score(audio,sec,p['seed'],p['cuts'])
        with wave.open(str(audio),'rb') as wf:
            need(wf.getnframes()==sec*wf.getframerate(),'WAV must match seconds exactly')
        args+=['-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:a','aac','-b:a','224k','-ac','2','-ar','48000']
    movie=folder/'drawing.mp4'
    args+=['-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=yuv420p,setsar=1',
           '-c:v','libx264','-preset','veryfast','-threads','6','-crf','13','-tune','grain' if p['style']=='paper' else 'animation',
           '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-g',str(fps*2),'-movflags','+faststart',str(movie)]
    total=fps*sec;proc=sp.Popen(args,stdin=sp.PIPE)
    try:
        for n in range(total):
            proc.stdin.write(memoryview(frame(n/total)))
            if n%(fps*15)==0:print(n,total,flush=True)
    finally:
        try:proc.stdin.close()
        finally:code=proc.wait()
    need(code==0,'FFmpeg encoding failed')
    return movie
