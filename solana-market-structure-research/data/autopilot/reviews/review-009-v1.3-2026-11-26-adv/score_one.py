"""Score one mutant with the frozen mutate_p009.score(). usage: python3 -B -I score_one.py WORK NAME OLD NEW"""
import importlib.util, json, os, sys
COPY = '/home/claude/work/review009v13/copy'
spec = importlib.util.spec_from_file_location('mutate_frozen', os.path.join(COPY, 'mutate_p009.py'))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
os.makedirs(sys.argv[1])
print(json.dumps(M.score((COPY, sys.argv[1], 'p009', sys.argv[2], sys.argv[3], sys.argv[4], 'p009.py'))))
