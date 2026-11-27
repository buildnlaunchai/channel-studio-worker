import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt
SR=44100
vo,_=sf.read('/home/claude/vo/out/Fired_Best_Employee_VO_FINAL.wav')
if vo.ndim==1: vo=np.stack([vo,vo],1)
mus,_=sf.read('/home/claude/audio/music_raw.wav')
N=max(len(vo),len(mus)); 
def pad(a): 
    o=np.zeros((N,2)); o[:len(a)]=a[:N]; return o
vo=pad(vo); mus=pad(mus)
rng=np.random.default_rng(5)
sfx=np.zeros((N,2))
def put(sig,t,g=1.0,pan=0):
    i=int(t*SR); j=min(N,i+len(sig))
    sfx[i:j,0]+=sig[:j-i]*g*np.sqrt(0.5*(1-pan)); sfx[i:j,1]+=sig[:j-i]*g*np.sqrt(0.5*(1+pan))
def bp(x,lo,hi): return sosfilt(butter(4,[lo,hi],'band',fs=SR,output='sos'),x)
def lp(x,hi): return sosfilt(butter(4,hi,'low',fs=SR,output='sos'),x)
def t_(d): return np.arange(int(d*SR))/SR
def shaker(d):
    t=t_(d); n=rng.standard_normal(len(t)); am=0.6+0.4*np.sign(np.sin(2*np.pi*14*t))
    return bp(n,800,5000)*am*np.minimum(1,(d-t)/0.05)*0.25
def buzz(d):
    t=t_(d); on=((t%1.0)<0.45).astype(float)
    return (np.sign(np.sin(2*np.pi*150*t))*0.5+np.sin(2*np.pi*300*t)*0.3)*on*0.12
def stamp():
    t=t_(0.35); return (np.sin(2*np.pi*70*t)*np.exp(-t*18)+lp(rng.standard_normal(len(t)),1500)*np.exp(-t*40)*0.6)*0.9
def pop():
    t=t_(0.3); return bp(rng.standard_normal(len(t)),1500,6000)*np.exp(-t*30)*0.6
def click():
    t=t_(0.12); return bp(rng.standard_normal(len(t)),1000,4000)*np.exp(-t*80)*0.7
def rain(d):
    t=t_(d); n=bp(rng.standard_normal(len(t)),400,6000); env=np.minimum(1,t/1.5)*np.minimum(1,(d-t)/1.5)
    drops=(rng.random(len(t))<0.0008)*rng.random(len(t)); return (n*0.06+lp(drops,3000)*0.5)*env
def rewind(d):
    t=t_(d); f=300+2500*(t/d); ph=2*np.cumsum(np.pi*f/SR)
    return (np.sin(ph)*0.15+bp(rng.standard_normal(len(t)),2000,8000)*0.1)*np.minimum(1,(d-t)/0.1)
def beep(d):
    t=t_(d); on=((t%0.66)<0.33).astype(float); return np.sin(2*np.pi*1050*t)*on*0.12
def roll(d):
    t=t_(d); return lp(rng.standard_normal(len(t)),300)*0.5*np.minimum(1,t/0.3)
def step():
    t=t_(0.18); return lp(rng.standard_normal(len(t)),400)*np.exp(-t*30)*0.8
def whoosh(d=0.6):
    t=t_(d); n=bp(rng.standard_normal(len(t)),300,3000); return n*np.sin(np.pi*t/d)**2*0.2
put(shaker(0.85),0.0,1.0)
put(buzz(3.0),25.6,0.9,-0.3)
put(stamp(),73.65); put(stamp(),75.65)
put(stamp(),102.5)
put(pop(),137.4,0.8); put(pop(),137.5,0.6,0.4); put(pop(),137.6,0.6,-0.4)
put(stamp(),132.0)
put(stamp(),159.9)
put(click(),197.07,1.0)
put(rain(19.0),280.6,1.0)
put(buzz(2.2),304.5,0.8,0.4)
put(rewind(1.8),328.3,1.0)
put(roll(2.2),401.0,0.8); put(stamp(),403.4)
put(stamp(),471.9)
put(beep(4.0),515.8,1.0,-0.2); put(stamp(),519.8)
put(buzz(1.3),523.3,0.9)
for i in range(10): put(step(),535.5+i*0.42,0.9,(-0.5+i*0.1))
put(whoosh(),40.5,0.8); put(whoosh(),557.0,0.6)
# duck music under VO
env=np.abs(vo[:,0]); k=int(0.25*SR)
sm=np.convolve(env,np.ones(k)/k,'same'); act=np.clip(sm/0.02,0,1)
duck=1-0.55*act
mix=vo*1.0 + mus*duck[:,None]*0.28 + sfx*0.55
peak=np.abs(mix).max(); print('peak',peak)
if peak>0.98: mix*=0.98/peak
sf.write('/home/claude/audio/final_mix.wav',mix,SR,subtype='PCM_24')
