# Eşikler: izinli listenin atlatılması ve onarımı (denemeden önce yazıldı, 2026-12-22)

A1 fazının güvenlik denetimi (kural 12) şunu buldu ve ben de yeniden ürettim: `ExpressionChecker`
bir ifadenin **ağacına** bakıyor, ama ağaçtan üretilen **metin** aynı şey olmayabiliyor. Tırnak
içinde yazılmış bir `EXTRACT` birimi ya da `CAST` türü tek bir düğüm olarak kabul ediliyor, sqlglot
onu hedef lehçede tırnaksız yazıyor ve içindeki her şey SQL olarak çalışıyor (alt sorgu dahil).

Denenecek onarımlar:

- **G0** bugünkü denetim.
- **G1** yeniden okuma: kabul edilen ağaç hedef lehçede yazılır, yazılan metin yeniden ayrıştırılır;
  tek ifade değilse, yeni ağacın bir düğümü izinli değilse ya da yeni ağaç yeniden yazılınca aynı
  metni vermiyorsa reddedilir.
- **G2** G1 ve ayrıca: tırnaklı ad yalnız bir kolonun adı olabilir; `CAST` türü yerleşik bir tür
  olmalı, parametreleri sayı olmalı.

Eşikler (hangisi seçilecekse onun için):

1. Saldırı girdileri (`payloads.py`: denetçinin kırk girdisi, dört lehçe; işaret metni üretilen SQL'de
   tırnaksız bir belirteç olarak çıkıyorsa "ham"): **ham çıkan 0**.
2. Gerçekten çalışan saldırı (alt sorgu, `EXTRACT` birimiyle) dört lehçede **reddedilir**.
3. Bugün testlerde kabul edilen 338 ayrı ifade (`asked.jsonl`: dashboards, flows ve bench testleri
   koşarken izinli listeye sorulan her ifade): **reddedilen 0**.
4. G0'da ham çıkan en az 1 (deneme yanlışı görebiliyor).

Tutmayan eşik tutmadı diye yazılır.
