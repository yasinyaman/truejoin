# Günlük

Dal dal ne yapıldı, ne ölçüldü, ne açık kaldı. En yeni üstte.

| Dal | Görev | Durum |
|---|---|---|
| `feat/a0.3-flows-plan` | A0.3: plan, ADR 18 taslağı, deneme | PR açık |

## 2026-12-22 — A3.0: Superset Truejoin üzerinden okuyor (deneme)

Sahibin sorusu: Superset proje içine alınabilir mi, ve geçiş nasıl pürüzsüz olur. Kural 11 gereği önce denendi; ürün kodu değişmedi.

**Koşan:** Apache Superset 6.1.0 (kendi sanal ortamı, Python 3.11), Truejoin kaynaktan (`main` @ `d84e1a0`), PostgreSQL 16, `docker/smoke/init.sql`. Sürücü ve yapılandırma `spike/superset/`.

**Görülen** (kanıt `evidence/`, anlatım `ANALIZ.md` §3b): aynı kayıtlı grafik `ayse`'ye 350,00, `burak`'a 999,00 verdi; `tc_kimlik` maskeli geldi; anahtarı olmayan kullanıcı 401 aldı; Truejoin'in denetim kaydında her okuma soranın adıyla.

**Bulunan açık:** Superset'in sonuç önbelleği açıkken varsayılan ayarla `burak`, `ayse`'nin 350'sini önbellekten aldı. Yalnız `CACHE_IMPERSONATION` yetmedi; bağlantıda `impersonate_user` ile birlikte açılınca 999 geldi.

**Tek süreç olmaz:** Superset `sqlglot<29`, `pyarrow<19`; Truejoin `sqlglot>=30`, `pyarrow>=25`.

**Denenmedi:** kimliğin anahtar tablosu olmadan taşınması, gömülü panel, zaman dilimi ve tarih filtreleri, SQL Lab, raporlar, yük.

**Sonuç:** A3 bu yola göre yeniden yazıldı (A3.1–A3.8); G24–G27 eklendi; ADR taslağının 9. maddesi değişti. Platform yönü (Superset kurulumun parçası, her okuma Truejoin'den) sahibin kararı: `ANALIZ.md` §8.

## 2026-12-22 — A0.3: plan ve deneme (`feat/a0.3-flows-plan`)

Yalnız belge ve `spike/`; ürün kodu değişmedi.

**Ölçülen** (ayrıntı `ANALIZ.md` §3, ham sonuç `spike/results.jsonl`): konsolun CSP'si kopyalanmış bir sayfada beş kütüphane, SVG ve Canvas'ta hareket eden jeton, `fetch` ile olay akışı, başka kökenden iframe; ayrıca düz bir katmanlı yerleşimin ELK ile karşılaştırması. Ortam: headless Chrome 159, iki çekirdek, GPU yok.

**Karar önerileri** (ADR 18 taslağında, kabul edilmedi): ekran konsolda, Superset derinleşme için; yerleşim sunucuda ve tanımla saklanır; canlı değer süreç içi yayın ve `fetch` ile okunan olay akışı; jeton bir satır değil, bir sayı.

**Yolda bulunan:** PR #13 (`claude/nice-brown-ona86s`) `main`'e değil `feat/f5.7-unseen-result`'a birleşmiş, o dal PR #12 ile `main`'e girdikten dört dakika sonra. Konsoldan dashboard işi (sekiz commit, `86d39dc`) `main`'de yok. Bu dal `main`'den açıldı ve o işe dokunmuyor.

**Sahibin kararı (2026-12-22):** yalnız izin verici açık kaynak lisanslı bileşen. ELK (EPL-2.0 OR GPL-3.0-or-later) ürüne girmez; yerleşim kendi kodumuz, yedek dagre (MIT). `TODO.md` kural 8, `ANALIZ.md` G18, ADR taslağı madde 8.

**Denenmedi:** akış tanımı herhangi bir veride (geliştirme dünyalarında zincir yok: A1.0), Superset'te gömme (A3.0), kaynağa yük (A4.6).

**Sıradaki:** A1.0, zincirli iki dünya ve elle hesaplanmış sayılar.
