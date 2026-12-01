# The held-out questions, on two schemas

Model for the SQL arms: `claude-opus-5-5`.

| Arm | banka (16) | perakende (64) | pooled (80) | Did not run |
|---|---|---|---|---|
| raw | 10/16 [39%, 82%] | 53/64 [72%, 90%] | 63/80 [69%, 86%] | 0 |
| catalog | 11/16 [44%, 86%] | 59/64 [83%, 97%] | 70/80 [78%, 93%] | 0 |
| terms | 12/16 [51%, 90%] | 32/64 [38%, 62%] | 44/80 [44%, 65%] | 9 |

## Paired over the 80 (McNemar exact)

| First | Second | Only first right | Only second right | p |
|---|---|---|---|---|
| raw | catalog | 1 | 8 | 0.039 |
| raw | terms | 27 | 8 | 0.002 |
| catalog | terms | 29 | 3 | 0.000 |
