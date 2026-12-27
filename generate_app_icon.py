import math, struct, zlib
from pathlib import Path
out=Path(__file__).resolve().parent / "assets"
out.mkdir(exist_ok=True)
def rgb(h): return tuple(bytes.fromhex(h))
def mix(a,b,t): return tuple(round(x+(y-x)*max(0,min(1,t))) for x,y in zip(a,b))
def distline(x,y,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
    return math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)
def sdf(x,y,half,r):
    u,v=abs(x-128)-half+r,abs(y-128)-half+r
    return math.hypot(max(u,0),max(v,0))+min(max(u,v),0)-r
def pixel(x,y):
    d=sdf(x,y,117,29)
    if d>0:return (0,0,0,0)
    c=mix(rgb("213B4E"),rgb("0F0F1A"),y/256)
    if d>-3.2:c=mix(rgb("00B4D8"),rgb("315163"),y/256)
    dx,dy=x-128,y-160
    r=math.hypot(dx,dy)
    a=math.degrees(math.atan2(-dy,dx))
    if 10<=a<=170:
        if 75<=r<=96:
            # continuous green / amber / red sweep with crisp dark divisions
            v=(170-a)/160
            c=mix(rgb("30D981"),rgb("FFB84D"),v/0.60) if v<=0.60 else mix(rgb("FFB84D"),rgb("FF515D"),(v-0.60)/0.40)
            if any(abs(a-t)<1.2 for t in (50,90,130)):c=rgb("0F1C29")
        if 64<=r<=70 and any(abs(a-t)<1.5 for t in (10,50,90,130,170)):c=rgb("87B3CA")
    # White meter needle and cyan pivot, visually distinctive at taskbar size.
    if distline(x,y,(117,169),(173,100))<6:c=rgb("EDF8FF")
    if r<15:c=rgb("00B4D8")
    if r<6:c=rgb("E3EDF6")
    # Short RF underline, positioned clear of the gauge.
    if distline(x,y,(91,202),(165,202))<4:c=rgb("00B4D8")
    return (*c,255)
def png(n):
    rows=[]
    for j in range(n):
        row=bytearray([0])
        for i in range(n):
            k=4 if n<=128 else 2
            samples=[pixel((i+(a+.5)/k)*256/n,(j+(b+.5)/k)*256/n) for a in range(k) for b in range(k)]
            alpha=sum(z[3] for z in samples)
            row.extend([round(sum(z[c]*z[3] for z in samples)/alpha) if alpha else 0 for c in range(3)]+[round(alpha/len(samples))])
        rows.append(row)
    def chunk(t,d):return struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",n,n,8,6,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(rows),9))+chunk(b"IEND",b"")
sizes=[16,24,32,48,64,128,256]
images=[png(n) for n in sizes]
offset=6+16*len(sizes)
entries=[]
for n,p in zip(sizes,images):
    entries.append(struct.pack("<BBBBHHII",n%256,n%256,0,0,1,32,len(p),offset))
    offset+=len(p)
ico=struct.pack("<HHH",0,1,len(images))+b"".join(entries)+b"".join(images)
(out/"AmpSuite.ico").write_bytes(ico)
(out/"AmpSuite.png").write_bytes(images[-1])
for n,p in zip(sizes,images):
    if n in (16,32,48,64):
        (out/f"AmpSuite-{n}.png").write_bytes(p)
for n,p in zip(sizes,images):
    assert struct.unpack(">II",p[16:24])==(n,n)
print("ICO",len(ico),"PNG",len(images[-1]),"sizes",sizes)

