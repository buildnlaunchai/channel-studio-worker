import numpy as np, soundfile as sf
SR=44100; T=601.7; N=int(T*SR)
rng=np.random.default_rng(3)
L=np.zeros(N); R=np.zeros(N)
def midi(n): return 440*2**((n-69)/12)
def add(sig, t, pan=0.0, gain=1.0):
    i=int(t*SR); j=min(N,i+len(sig))
    if i>=N: return
    s=sig[:j-i]*gain
    L[i:j]+=s*np.sqrt(0.5*(1-pan)); R[i:j]+=s*np.sqrt(0.5*(1+pan))
def pluck(n, dur=1.6, bright=1.0):
    t=np.arange(int(dur*SR))/SR; f=midi(n); s=np.zeros_like(t)
    for h in range(1,9):
        if f*h>9000: break
        s+= (1/h**1.3)*np.exp(-t*(1.8+h*h*0.55/bright))*np.sin(2*np.pi*f*h*t+rng.random()*6)
    att=np.minimum(1,t/0.004); return s*att*0.35
def piano(n, dur=3.0):
    t=np.arange(int(dur*SR))/SR; f=midi(n); s=np.zeros_like(t)
    for h in range(1,7):
        fh=f*h*np.sqrt(1+0.0004*h*h)
        s+= (1/h**1.6)*np.exp(-t*(0.9+h*0.7))*np.sin(2*np.pi*fh*t)
    s+=np.exp(-t*60)*rng.standard_normal(len(t))*0.02
    return s*np.minimum(1,t/0.003)*0.4
def pad(notes, dur, att=1.5):
    t=np.arange(int(dur*SR))/SR; s=np.zeros_like(t)
    for n in notes:
        for dt in (-0.07,0.07):
            s+=np.sin(2*np.pi*midi(n)*(1+dt/100)*t)
    env=np.minimum(1,t/att)*np.minimum(1,(dur-t)/att)
    return s*env*0.05
C=[48,55,60,64,67,72]; G=[43,50,55,59,62,67]; Am=[45,52,57,60,64,69]; F=[41,48,53,57,60,65]; Dm=[50,57,62,65,69]
def folk(t0,t1,bpm=92,prog=(C,G,Am,F),gain=1.0,bright=1.0,up=0):
    beat=60/bpm; bar=4*beat; t=t0; k=0
    pat=[0,2,3,4,2,3,5,4]
    while t<t1-0.05:
        ch=prog[k%len(prog)]
        add(pluck(ch[0]-12+up,2.4,bright),t,0,0.9*gain); add(pluck(ch[0]-12+up,2.0,bright),t+2*beat,0,0.6*gain)
        for i,p in enumerate(pat):
            tt=t+i*beat/2
            if tt<t1: add(pluck(ch[p]+up,1.4,bright),tt,(-0.4 if i%2 else 0.4),0.55*gain*(1.1 if i==0 else 1))
        t+=bar; k+=1
def keys(t0,t1,bpm=66,prog=(Am,F,C,G),gain=1.0):
    beat=60/bpm; bar=4*beat; t=t0; k=0
    mel=[69,67,64,0,65,64,60,0,64,62,60,0,62,59,55,0]
    while t<t1-0.05:
        ch=prog[k%len(prog)]
        add(piano(ch[0]-12,4),t,0,0.8*gain)
        for n in ch[2:5]: add(piano(n,3.5),t+0.02,0.2,0.35*gain)
        for n in ch[2:5]: add(piano(n,2.5),t+2*beat,-0.2,0.25*gain)
        m=mel[(k*4)%16:(k*4)%16+4]
        for i,n in enumerate(m):
            if n and t+i*beat<t1: add(piano(n+12,2.5),t+i*beat+beat*0.5,0.3,0.28*gain)
        t+=bar; k+=1
# ---- schedule ----
folk(6.75,40.6,bpm=92,gain=0.55,bright=0.8)
add(pad(C[1:5],3.5,0.4),40.4,0,1.6)                     # title swell
folk(44.0,140.9,bpm=92,gain=0.75)
keys(140.95,168.1,bpm=66,prog=(Am,F,C,G),gain=0.6)       # June / sandwiches - tender
folk(168.1,273.3,bpm=96,gain=0.7)                       # secret / weird / firing  (hard cut at 273.3)
add(pad([45,52,57,60],20,3),280.6,0,0.8)                # car: sad pad
folk(299.6,328.3,bpm=88,prog=(Am,F,C,G),gain=0.55)
keys(330.1,463.6,bpm=66,gain=0.75)                       # Dale's side piano
keys(467.3,523.3,bpm=66,prog=(F,C,G,Am),gain=0.7)
add(pad([45,52,57,64],14,2),523.3,0,0.9)                # tension before confrontation
folk(557.0,598.0,bpm=96,gain=0.85,bright=1.2)            # warm return
add(pluck(36,6),598.0,0,1.2); [add(pluck(n,6),598.0+i*0.05,0,0.7) for i,n in enumerate([48,55,60,64,67,72])]
mix=np.stack([L,R],1)
# hard cuts: silence windows
for a,b in [(273.3,280.6),(463.6,467.2),(539.5,557.0),(328.3,330.1)]:
    i,j=int(a*SR),int(b*SR); fade=int(0.03*SR)
    mix[i:j]*=0; mix[max(0,i-fade):i]*=np.linspace(1,0,fade)[:,None] if i-fade>0 else 1
mix/=np.abs(mix).max()+1e-9
sf.write('/home/claude/audio/music_raw.wav',mix*0.9,SR)
print('ok')
