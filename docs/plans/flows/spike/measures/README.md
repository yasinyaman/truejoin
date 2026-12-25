# Sayma kurallarının denemesi (A1.2'den önce)

- `trial.py`: her sayıyı akış tanımından dört kuralla kurar, `expected.yaml` ile karşılaştırır. `without_a_rule.py`: kuralları tek tek çıkarır.
- Çıktıları: `../../evidence/measures-trial.txt`, `../../evidence/measures-trial-without-a-rule.txt`.

Koştuğu yer: commit `749286b`, 2026-12-22, deponun kökünden `.venv/bin/python docs/plans/flows/spike/measures/trial.py`.

A1.2b tanım biçimini değiştirdi (`late.after` liste, yeni ölçü); deneme sonraki commit'lerde olduğu gibi koşmaz. Yeniden koşmak için `git checkout 749286b`. Aynı sayıları bugün `tests/flows/adapters/test_sqlglot_flow.py` üreticinin SQL'inden okur.
