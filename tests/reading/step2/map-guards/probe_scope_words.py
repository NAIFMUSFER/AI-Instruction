import sys,re,collections; sys.path.insert(0,'/home/user/wt/fx-out/r1/step2/map-guards')
import measure as M, guards as G, acs_brief_check as BC
NAME=re.compile(r"(?<!\w)[وفبل]?(?:ال|لل)?(ارضي|"+BC._ORDINALS+")(?!\w)")
def anywhere(low,scope):
    if scope in('flat','floor'): return any(m[2]==scope for m in G._marks(low,0,len(low)))
    n=int(scope.split(':')[1]); return any(G._order(m.group(1))==n for m in NAME.finditer(low))
true=collections.Counter(); none=collections.Counter(); ex=collections.defaultdict(list)
wide=collections.Counter(); caught=collections.Counter()
for r in M.TEXTS:
    low=G.said(r['text']).low
    for f in r['facts']:
        s=f.get('scope')
        if f['kind'] not in G.SCOPED: continue
        if s in (None,'building'):
            if G.needed(f):
                for t in ('flat','floor'):
                    wide[t]+=1; caught[t]+=not anywhere(low,t)
            continue
        if s in('basement','annex'): continue
        k=s if s in('flat','floor') else 'storey'
        true[k]+=1
        if not anywhere(low,s): none[k]+=1; ex[k].append((r['id'],s,f['quote']))
print('true scoped',dict(true),'no such word anywhere in his text',dict(none)); print('widened',dict(wide),'caught',dict(caught))
for k in ex:
    print(k); seen=collections.OrderedDict()
    for a,b,q in ex[k]: seen.setdefault(a,[]).append(b+' '+q.replace('\n','⏎'))
    for a,v in seen.items(): print('  ',a,len(v),v[0][:90])
