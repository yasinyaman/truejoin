"""Random definitions and moves: does placed()/laid_out() crash, overlap, or move what had a place?"""
import random, itertools
from truejoin.domain.flows.layout import laid_out, placed, overlap, LAYER, LANE
random.seed(7)
crashes = overlaps = left = 0
runs = 0
for trial in range(20000):
    n = random.randint(1, 9)
    stages = [f"s{i}" for i in range(n)]
    moves = [(random.choice(stages), random.choice(stages)) for _ in range(random.randint(0, 14))]
    try:
        fresh = laid_out(stages, moves)
    except Exception as e:
        crashes += 1; print("laid_out", type(e).__name__, e, stages, moves); continue
    pairs = list(itertools.combinations(stages, 2))
    if any(overlap(fresh[a], fresh[b]) for a, b in pairs):
        overlaps += 1
    order = {s: i for i, s in enumerate(stages)}
    for a, b in moves:
        if order[a] < order[b] and not fresh[a][0] < fresh[b][0]:
            left += 1
    # some keep a place (maybe dragged anywhere), the others are placed
    kept = {s: fresh[s] for s in stages if random.random() < 0.6}
    if random.random() < 0.5:
        kept = {s: (random.uniform(-500, 1500), random.uniform(-300, 900)) for s in kept}
    try:
        out = placed(kept, stages, moves)
    except Exception as e:
        crashes += 1
        if crashes < 6: print("placed", type(e).__name__, e, kept, stages, moves)
        continue
    runs += 1
    assert all(out[s] == kept[s] for s in kept)
    new = [s for s in stages if s not in kept]
    for s in new:
        if any(overlap(out[s], out[o]) for o in stages if o != s):
            overlaps += 1
            if overlaps < 4: print("OVERLAP", s, out, kept, moves)
print("runs", runs, "crashes", crashes, "overlaps", overlaps, "forward moves not to the right (fresh)", left)
