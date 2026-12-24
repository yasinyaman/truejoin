"""Random flows, laid out by the server's own functions, for routes.mjs to draw.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/routes.py > flows.json

200 flows of 3 to 12 places with moves forward, skipping and back; every fourth has a place
that came later (``placed``) and so may stand between two layers.
"""

import json
import random

from truejoin.domain.flows.layout import laid_out, placed

random.seed(20261224)
flows = []
for number in range(200):
    names = [f"place_{n}" for n in range(random.randint(3, 12))]
    moves = {pair for pair in zip(names, names[1:], strict=False) if random.random() < 0.8}
    for _ in range(random.randint(0, len(names))):
        a, b = random.sample(names, 2)
        if names.index(a) < names.index(b) or random.random() < 0.3:
            moves.add((a, b))
    ordered = sorted(moves)
    if number % 4 == 3:
        late = random.choice(names)
        known = [n for n in names if n != late]
        before = laid_out(known, [m for m in ordered if late not in m])
        at = placed(before, names, ordered)
    else:
        at = laid_out(names, ordered)
    flows.append(
        {
            "names": names,
            "positions": {n: list(p) for n, p in at.items()},
            "moves": [[a, b, random.choice([1, 2, 3, 5, 9])] for a, b in ordered],
        }
    )
print(json.dumps(flows))
