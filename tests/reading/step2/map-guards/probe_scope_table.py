import sys; sys.path.insert(0,'/home/user/wt/fx-out/r1/step2/map-guards')
import measure as M, guards as G, gaps
for on in (False,True):
    gaps.fill(G,each_=on)
    fa=[(r['id'],f['quote']) for r in M.TEXTS for f in r['facts'] if f['kind']!='unclear' and G.g5(r['text'],f)]
    t=n=0
    for r in M.TEXTS:
        for f in r['facts']:
            if f['kind'] in('rooms','flats','parking','element') and f.get('scope') in('flat','floor') and G.needed(f):
                n+=1; t+=G.g5(r['text'],{**f,'scope':'building'})
    print(on,'false',len(fa),'lost scope caught',t,'of',n,round(t/n,3))
    if on: [print('  ',a,q.replace('\n','⏎')[:80]) for a,q in fa]
