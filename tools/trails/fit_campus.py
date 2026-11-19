"""Fits the trail plan's site line work (boardwalk, drives, overlooks) to the same features in the campus model, starting from
the terrain fit (georef.json). Writes campus_fit.json for build_geometry.py and an overlay image to check by eye."""
import json,numpy as np,pymupdf,cv2
from scipy.spatial import cKDTree
from scipy.optimize import least_squares
g=json.load(open('georef.json')); G=np.array(json.load(open('pdf2utm.json')))
c,s=np.cos(g['th']),np.sin(g['th'])
def model2pdf(X,Z):
    E=g['tE']+g['s']*(c*X-s*Z); N=g['tN']+g['s']*(-s*X-c*Z); return (E-G[0,2])/G[0,0], 1728-(N-G[1,2])/G[1,1]
page=pymupdf.open('/mnt/user-data/uploads/6bd7ebc5-Chord_Energy_Badlands_Gateway_Trails_Network.pdf')[0]
clip=pymupdf.Rect(380,540,1120,1200)
def bez(p0,p1,p2,p3,n=8):
    t=np.linspace(0,1,n)[:,None]; return (1-t)**3*p0+3*(1-t)**2*t*p1+3*(1-t)*t**2*p2+t**3*p3
pts=[]
for dr in page.get_drawings():
    col=tuple(round(x,2) for x in dr['color']) if dr.get('color') else None
    if dr['type']!='s' or col is None or dr.get('dashes') not in ('[] 0',None): continue
    if not (abs(col[0]-col[1])<0.03 and abs(col[1]-col[2])<0.03 and col[0]<0.7 and (dr['width'] or 0)<=1.0): continue
    if not dr['rect'].intersects(clip): continue
    for it in dr['items']:
        if it[0]=='l': a,b=np.array(it[1]),np.array(it[2]); n=max(2,int(abs(it[1]-it[2]))+1); seg=a+(b-a)*np.linspace(0,1,n)[:,None]
        elif it[0]=='c': seg=bez(*[np.array(p,float) for p in it[1:5]],n=max(4,int(abs(it[1]-it[4]))+1))
        else: continue
        pts.append(seg)
Q=np.vstack(pts); Q=Q[(Q[:,0]>clip.x0)&(Q[:,0]<clip.x1)&(Q[:,1]>clip.y0)&(Q[:,1]<clip.y1)]; print('pdf pts',len(Q))
tree=cKDTree(Q)
d=json.load(open('dump.json')); b=open('dump.bin','rb').read()
M=[]
for e in d:
    if e['node'] in('boardwalk-wood','parking_oval','Path 5','Path 20','round, big- floor','round, small- floor','picnic floor') and e.get('material')!='dark wood':
        v=np.frombuffer(b,np.float32,e['nv']*3,e['voff']).reshape(-1,3); i=np.frombuffer(b,np.uint32,e['ni'],e['ioff']).reshape(-1,3)
        # boundary edges only (outlines)
        ed=np.sort(np.vstack([i[:,[0,1]],i[:,[1,2]],i[:,[2,0]]]),axis=1); u,cnt=np.unique(ed,axis=0,return_counts=True); be=u[cnt==1]
        for a_,b_ in be:
            p0,p1=v[a_,[0,2]],v[b_,[0,2]]; n=max(2,int(np.hypot(*(p1-p0))/0.15)+1); M.append(p0+(p1-p0)*np.linspace(0,1,n)[:,None])
M=np.vstack(M); M=M[(M[:,0]<5)]; print('model pts',len(M))
x0,y0=model2pdf(M[:,0],M[:,1]); P0=np.c_[x0,y0]
# fit similarity on top of initial: p' = c0 + k*R(a)*(p-c0) + t
c0=P0.mean(0)
def app(q,P):
    k,a,tx,ty=q; R=np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]]); return c0+k*(P-c0)@R.T+[tx,ty]
best=None
for k0 in (1.0,1.04,1.075,1.11):
  for t0 in ((0,0),(-25,0),(-45,-10),(-25,-20)):
    q=np.array([k0,0,*t0],float)
    for it,cap in enumerate((25,15,10,6,4,3)):
        f=lambda q: np.minimum(tree.query(app(q,P0))[0],cap)
        q=least_squares(f,q,x_scale=[0.01,0.01,1,1]).x
    dd=tree.query(app(q,P0))[0]; sc=np.mean(dd<2.0)
    if best is None or sc>best[0]: best=(sc,q,np.median(dd))
print('best inlier share',best[0],'q',best[1],'median d pt',best[2])
q=best[1]; A=app(q,P0); core=cv2.convexHull(A[A[:,0]<1010].astype(np.float32)).reshape(-1,2)
json.dump({'c0':c0.tolist(),'q':q.tolist(),'core':core.tolist(),'scale_m_per_unit':g['s']*q[0]},open('campus_fit.json','w'))
z=2.0; pm=page.get_pixmap(matrix=pymupdf.Matrix(z,z),clip=clip); img=np.frombuffer(pm.samples,np.uint8).reshape(pm.h,pm.w,pm.n)[:,:,:3].copy()
for p in app(q,P0)[::2]: cv2.circle(img,(int((p[0]-clip.x0)*z),int((p[1]-clip.y0)*z)),1,(255,0,0),-1)
cv2.imwrite('overlay2.png',cv2.cvtColor(img,cv2.COLOR_RGB2BGR))
