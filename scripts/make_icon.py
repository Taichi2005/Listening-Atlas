"""Original, vector-geometry artwork for the Listening Atlas Windows icon.
No external assets, no logo reference, no third-party package. Rasterized at 4x per icon size.
"""
import math,struct,zlib
from pathlib import Path
HERE=Path(__file__).resolve().parent.parent/"src"
SIZES=(16,20,24,32,40,48,64,128,256)
# Palette: ink green, field green, warm white, acid-lime accents.
def rr(x,y,l,t,r,b,rad):
    qx=max(l+rad-x,0,x-(r-rad));qy=max(t+rad-y,0,y-(b-rad))
    return (l<=x<=r and t<=y<=b and qx*qx+qy*qy<=rad*rad)
def sample(x,y):
    if not rr(x,y,4,4,124,124,25):return (0,0,0,0)
    if not rr(x,y,7,7,121,121,22):return (32,77,57,255)
    field=(19,49,40,255)
    if rr(x,y,10,10,118,118,19):field=(20,55,44,255)
    d=math.hypot(x-64,y-64)
    # Vinyl/compass ring with a deliberate lower-left opening.
    theta=math.degrees(math.atan2(y-64,x-64))%360
    if 39<=d<=47 and not (112<=theta<=160):return (191,239,138,255)
    if 31<=d<=33 and not (20<=theta<=74):return (86,140,102,255)
    if d<=29:field=(27,69,51,255)
    # Three vertical equalizer columns: distinct from Spotify's curved line logo.
    if rr(x,y,44,59,56,83,4):return (249,253,224,255)
    if rr(x,y,59,42,71,83,4):return (191,239,138,255)
    if rr(x,y,74,51,86,83,4):return (249,253,224,255)
    # The compass marker sits in the ring opening.
    if (x-30)**2+(y-91)**2<=6.7**2:return (255,183,122,255)
    return field
def render(n):
    out=[];ss=4
    for y in range(n):
      for x in range(n):
        samples=[sample(128*(x+(a+0.5)/ss)/n,128*(y+(b+0.5)/ss)/n) for a in range(ss) for b in range(ss)]
        al=sum(p[3] for p in samples)
        if al:out.extend([round(sum(p[k]*p[3] for p in samples)/al) for k in range(3)]+[round(al/(ss*ss))])
        else:out.extend((0,0,0,0))
    return bytes(out)
def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v)&0xffffffff)
def png(n,pixels):
    raw=b''.join(b'\0'+pixels[i*n*4:(i+1)*n*4] for i in range(n))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',n,n,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b'')
def dib(n,pixels):
    body=bytearray()
    for y in reversed(range(n)):
      for x in range(n):
        r,g,b,a=pixels[(y*n+x)*4:(y*n+x+1)*4];body.extend((b,g,r,a))
    mask=bytearray()
    for y in reversed(range(n)):
      row=bytearray(((n+31)//32)*4)
      for x in range(n):
        if pixels[(y*n+x)*4+3]<128:row[x//8]|=1<<(7-x%8)
      mask.extend(row)
    return struct.pack('<IiiHHIIiiII',40,n,n*2,1,32,0,len(body),0,0,0,0)+body+mask
def build():
    entries=[]
    for n in SIZES:
      px=render(n)
      if n==256:(HERE/'atlas-icon.png').write_bytes(png(n,px))
      entries.append((n,png(n,px) if n==256 else dib(n,px)))
    off=6+16*len(entries);head=bytearray(struct.pack('<HHH',0,1,len(entries)))
    for n,b in entries:head.extend(struct.pack('<BBBBHHII',n%256,n%256,0,0,1,32,len(b),off));off+=len(b)
    (HERE/'atlas.ico').write_bytes(head+b''.join(b for n,b in entries))
if __name__=='__main__':build()

