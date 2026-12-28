"""Which label sums of storeys pass G2 as parts (ground, above), with the gaps closed."""
import sys; sys.path.insert(0,'/home/user/wt/fx-out/r1/step2/map-guards')
import measure as M, guards as G, gaps, causes as C
gaps.fill(G)
for r in M.TEXTS:
    for i,f in enumerate(r['facts']):
        if C.G2.get((r['id'],str(i)))==C.SUM:
            p=M.in_parts(f); print('ASKS ' if G.g2(p) else 'passes',r['id'],p.get('ground'),p.get('above',p.get('value')),f['quote'].replace('\n','⏎')[:90])
