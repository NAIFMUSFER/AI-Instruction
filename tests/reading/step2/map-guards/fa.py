import json,sys,collections
sys.path.insert(0,'/home/user/wt/fx-out/r1/step2/map-guards')
import guards as G
T=[json.loads(l) for f in ('home','flats','work') for l in open(f'/home/user/wt/fx-out/r1/texts/{f}.jsonl')]
which=sys.argv[1]
n=0
for r in T:
    t=r['text']; h=G.said(t)
    if which in ('G1','G2','G4L','G5','G6','G5w'):
        for f in r['facts']:
            if f['kind']=='unclear' and which!='G1': continue
            hit={'G1':lambda:G.g1(t,f),'G2':lambda:G.g2(f),'G4L':lambda:G.g4_line(f),'G5':lambda:G.g5(t,f),'G6':lambda:G.g6(t,f),'G5w':lambda:G.g5_wide(t,f)}[which]()
            if hit: n+=1; print(r['id'],{k:v for k,v in f.items() if k!='quote'},'«'+f['quote'].replace('\n','⏎')+'»')
    elif which=='G3':
        for a,b in G.g3(t,r['facts']):
            n+=1; nr=[x['quote'] for x in r['not_requests'] if any(p<b and a<q for p,q in G.places(t,x['quote']))]
            print(r['id'],'«'+h.words(a,b)+'»','|',h.low[max(0,a-35):b+30].replace('\n','⏎'),'| NR' if nr else '')
    elif which=='G4':
        for a,b in G.g4(t,r['facts']):
            n+=1; print(r['id'],'«'+h.words(a,b)+'»','|',h.low[max(0,a-25):b+45].replace('\n','⏎'))
print(which,n)
