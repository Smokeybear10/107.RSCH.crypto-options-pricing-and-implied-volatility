import importlib.util, json, os, sys
cdir, work = sys.argv[1], sys.argv[2]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp_copy', os.path.join(cdir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec); spec.loader.exec_module(tp)
code = os.path.join(cdir, 'p008m.py')
frozen = json.load(open(os.path.join(cdir, tp.INPUTS))); plan = open(os.path.join(cdir, tp.PLAN), 'rb').read()
orig = tp.efts_bodies
def joined(w, mods):
    out = []
    for b in orig(w, mods):
        o = json.loads(b)
        for h in o['hits']['hits']:
            h['_source']['items'] = [','.join(h['_source']['items'])]     # e.g. ["1.01,3.02,9.01"] instead of ["1.01","3.02","9.01"]
        out.append(tp.jdump(o))
    return out
tp.efts_bodies = joined
w = tp.world('baseline')
root, cfg, cpath = tp.setup(work, 'items_joined', w, frozen, plan, {})
r1 = tp.run(code, 'plan2', root, cpath, os.path.join(work, 'items_joined', 'plan2-out'))
r2 = tp.run(code, 'metadata', root, cpath, os.path.join(work, 'items_joined', 'metadata-out'))
print({'plan2': r1['status'], 'metadata': r2['status'], 'primary_accessions': r2['enumeration']['primary_accessions'],
       'item_tokens': r2['enumeration']['item_tokens_per_accession'], 'problems': r2['problems']})
