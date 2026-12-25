# Sahibin dört kararının denemesi

- `hand.yaml`: iki dünyanın verisinden elle çıkarılmış sayılar ve eşikler. Denemeden önce commit edildi (`c40f24c`).
- `trial.py`: aynı sayıları akış tanımlarından kurar, DuckDB'de çalıştırır, karşılaştırır.
- Çıktısı: `../../evidence/decisions-trial.txt` (47 sayının 47'si).

Koştuğu yer: commit `b99873b`, 2026-12-22, deponun kökünden `.venv/bin/python docs/plans/flows/spike/decisions/trial.py`.

Sonraki commit'lerde olduğu gibi koşmaz: yapım (A1.2b) tanım biçimini değiştirdi (`late.after` liste oldu). Yeniden koşmak için `git checkout b99873b`. Aynı sayıları bugün `tests/flows/adapters/test_flow_decisions.py` üreticinin SQL'inden okur.

Denemenin yanlış çıkan bir kuralı: çok yollu belgeyi "önce yolları arasında" bölüyordu; doğrusu yolların ayrıldığı kayıtta bölmek (`ANALIZ.md` §5.4).
