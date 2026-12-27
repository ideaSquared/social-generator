"""Swearing is bleeped and starred by default, in every gaming video. mask(word) for subtitles, bleep(sound, spans) for the voice"""
import re,numpy as np
SWEAR=re.compile(r"^(mother|bull|horse|dip|dumb|jack|god)?-?(fuck|fuk|shit|cunt|bitch|bastard|wank|twat|bollock|arse|asshole|piss|dickhead|bellend|slut|whore)|^(ass|asses|dick|dicks|cock|cocks|prick|pricks|knobhead|tits)$",re.I)
bare=lambda w: re.sub(r"[^a-z-]","",w.lower().replace("'s",""))
def swears(w): return bool(SWEAR.search(bare(w)))
def mask(w):
    """FUCKING -> F***ING, SHIT -> S**T"""
    if not swears(w): return w
    m=re.match(r"(\W*)([\w-]+)(.*)",w); a,b,c=m.groups(); t=3 if b.lower().endswith('ing') and len(b)>5 else 1; return a+b[0]+'*'*(len(b)-1-t)+b[-t:]+c
def spans(words,least=.5):
    """[(from, until)] of the swears in [[start, end, word]]. The time of a word often stops before the word does, so a swear is covered for `least` seconds, or until the next word"""
    W=sorted(words,key=lambda w: w[0]); return [(w[0],max(w[1],min(w[0]+least,n[0]-.05 if n else 1e9))) for w,n in zip(W,[*W[1:],None]) if swears(w[2])]
def bleep(a,sr,spans,pad=(.05,.03),db=-23):
    """a = [samples, channels]; spans = [(from, until)] in seconds. The word goes, a 1 kHz tone takes its place"""
    a=a.copy()
    for s,e in spans:
        i,j=max(0,int((s-pad[0])*sr)),min(len(a),int((e+pad[1])*sr)); n=j-i
        if n<=0: continue
        k=min(n//2,int(.006*sr)); r=np.ones(n); r[:k]=np.linspace(0,1,k); r[-k:]=np.linspace(1,0,k); a[i:j]=a[i:j]*(1-r[:,None])+(np.sin(2*np.pi*1000*np.arange(n)/sr)*r*10**(db/20)*2**.5)[:,None]
    return a.astype(np.float32)
if __name__=='__main__':
    for w in "fucking Fuck shit, bullshit motherfuckers pissed arsehole ass".split(): assert swears(w),w; print(w,mask(w))
    for w in "sucks class assets shot pass cocktail grass bridge Prickle Dickens hello scunthorpe count titsup".split(): assert not swears(w),w
