# HyperLogLog: Büyük Veri Analitiğinde Olasılıksal Veri Yapıları
## Teknik Sunum Dokümanı

---

## BÖLÜM 1 — Problem Tanımı: Cardinality Estimation

### Soru
"Milyarlarca log kaydında kaç *benzersiz* kullanıcı var?"

### Naif Çözüm ve Sorunu
```python
unique_users = set()
for log_entry in all_logs:       # 10 milyar kayıt
    unique_users.add(log_entry.user_id)
len(unique_users)                 # Bellek: ~100 GB — İmkansız!
```

### HyperLogLog Çözümü
```python
hll = HyperLogLog(p=12)          # Sadece 2.5 KB bellek
for log_entry in all_logs:
    hll.add(log_entry.user_id)
hll.count()                       # ≈ %1.6 hatayla milyarlarca eleman
```

**Bellek karmaşıklığı:** `O(log log n)` — kardinaliteden bağımsız, sabit bellek

---

## BÖLÜM 2 — Algoritma Tasarımı

### 2.1 Hash Fonksiyonu: MurmurHash3

**Neden MurmurHash3?**
- SHA-256'ya kıyasla 10–20x hız avantajı
- Düşük çarpışma oranı (avalanche effect)
- 32-bit çıktı: `p ≤ 16` hassasiyet için yeterli bit uzayı

**Sıfırdan Bit Manipülasyonu:**
```python
# Rotasyon + finalizer (fmix32) ile çarpışma direnci
k1 = (k1 * C1) & 0xFFFFFFFF
k1 = ((k1 << 15) | (k1 >> 17)) & 0xFFFFFFFF  # rotl32
k1 = (k1 * C2) & 0xFFFFFFFF
```

### 2.2 Bucketing Mekanizması

```
hash(x) = [ b1 b2 b3 ... bp | bp+1 bp+2 ... b32 ]
                ↑                      ↑
         Kova indeksi j           w (kalan bitler)
         j ∈ [0, m-1]           ρ = baştaki sıfır + 1
```

**m = 2^p kova** → `p = 10` → `m = 1024` kova

### 2.3 Register Güncelleme

Her kova kendi içinde gözlenen **maksimum ρ** değerini saklar:

```python
registers[j] = max(registers[j], rho)
```

**Sezgi:** Eğer hiç büyük ρ değeri görülmediyse, veri seti küçüktür.
Büyük ρ değerleri nadir olaylar → büyük kardinalite göstergesi.

### 2.4 Harmonik Ortalama Tahmini

$$E = \alpha_m \cdot m^2 \cdot \left(\sum_{j=1}^{m} 2^{-M[j]}\right)^{-1}$$

**Harmonik ortalamanın üstünlüğü:**
Aritmetik ortalama tek bir uç `M[j]` değerine aşırı duyarlıdır.
Harmonik ortalama outlier dirençlidir → daha kararlı tahmin.

### 2.5 Düzeltme Faktörleri

#### α_m Sabitinin Rolü
Sistematik sapmayı gidermek için Flajolet et al. tarafından deneysel olarak belirlenen sabit:

| m | α_m |
|---|-----|
| 16 | 0.673 |
| 32 | 0.697 |
| 64 | 0.709 |
| ≥128 | 0.7213 / (1 + 1.079/m) |

#### Linear Counting (Küçük Aralık)
Koşul: `E < 2.5·m` ve sıfır register var

$$E_{corrected} = m \cdot \ln\left(\frac{m}{V}\right)$$

V = sıfır değerli register sayısı

**Neden?** Az eleman varsa kovalar dolmaz; sıfır kova oranı kardinaliteyi daha iyi yansıtır.

#### Büyük Aralık Düzeltmesi
Koşul: `E > 2^b / 30`

$$E_{corrected} = -2^b \cdot \ln\left(1 - \frac{E}{2^b}\right)$$

**Neden?** Hash çarpışmaları büyük kardinalitelerde örnekleme sapmasına neden olur.

### 2.6 Merge (Birleştirme) Özelliği

$$M_{union}[j] = \max(M_A[j], M_B[j]) \quad \forall j \in [0, m-1]$$

```python
merged.registers = [max(a, b) for a, b in zip(hll_a.registers, hll_b.registers)]
```

**Matematiksel Garanti:** `estimate(merge(A, B)) ≈ |A ∪ B|`

**Uygulama:** Redis'in `PFMERGE` komutu bu özelliği kullanır.

---

## BÖLÜM 3 — Teorik Hata Analizi

### 3.1 Standart Hata Sınırı

$$\sigma \approx \frac{1.04}{\sqrt{m}}$$

**Kanıt Sezgisi:**
- Her kova bağımsız bir tahmin üretir: `2^{M[j]}`
- m bağımsız tahminin ortalaması → merkezi limit teoremi
- Standart hata ∝ `1/√m`

### 3.2 m'nin Etkisi — Ampirik Doğrulama

| p | m | Teorik σ | Ampirik Ort. Hata | Oran |
|---|---|----------|-------------------|------|
| 4 | 16 | %26.00 | %20.52 | 0.79x |
| 6 | 64 | %13.00 | %8.03 | 0.62x |
| 8 | 256 | %6.50 | %3.71 | 0.57x |
| **10** | **1,024** | **%3.25** | **%2.39** | **0.74x** |
| 12 | 4,096 | %1.63 | %1.51 | 0.93x |
| 14 | 16,384 | %0.81 | %0.95 | 1.17x |
| 16 | 65,536 | %0.41 | %0.31 | 0.75x |

**Gözlem:** Ampirik hata genellikle teorik sınırın altında kalır.
Teorik σ bir **üst sınır** (upper bound) olarak yorumlanmalıdır.

### 3.3 Bellek-Doğruluk Takas Analizi

```
p=10:  640 byte  → %3.25 hata  (üretim sistemi standardı)
p=12:  2.5 KB    → %1.63 hata  (yüksek hassasiyet)
p=14:  10 KB     → %0.81 hata  (kritik metrikler)

Karşılaştırma: 1M eleman HashSet ≈ 32 MB → kesin sayım
               1M eleman HLL p=10 ≈ 640 B  → %3.25 hata
               Bellek tasarrufu: ~50.000x
```

### 3.4 Kardinalite Geçiş Noktaları (p=10, m=1024)

```
N < 2.5 * m = 2,560  → Linear Counting aktif
2,560 ≤ N ≤ 134M    → Ham HLL tahmini
N > 2^32 / 30 = 143M → Büyük aralık düzeltmesi
```

---

## BÖLÜM 4 — Uygulama Detayları

### Proje Mimarisi

```
src/hyperloglog.py      ← Çekirdek algoritma (sınıflar ve fonksiyonlar)
tests/test_hyperloglog.py ← 7 kategori, ampirik doğrulama
analysis/analysis.py    ← Teorik vs ampirik karşılaştırma + grafik
docs/hll_analysis.png   ← 4 panel analiz görseli
README.md               ← GitHub standartlarına uygun dökümantasyon
```

### Agentic Kodlama Süreci

**Kullanılan Araç:** Claude (Anthropic) — claude.ai web arayüzü

**Süreç Akışı:**
1. Algoritmanın matematiksel çerçevesi belirlendi (Flajolet et al. 2007 referans)
2. `MurmurHash3` bit manipülasyonu sıfırdan yazıldı, dağılım testi yapıldı
3. `HyperLogLog` sınıfı modüler olarak geliştirildi
4. Test senaryoları ve kenar durumlar (edge cases) belirlendi
5. Analiz grafiklerinin görsel tasarımı yapıldı
6. README ve sunum dokümanı hazırlandı

---

## BÖLÜM 5 — Sonuçlar ve Değerlendirme

### Başarılar
- ✅ Tüm 7 test kategorisi başarıyla geçildi
- ✅ MurmurHash3 uniform dağılım doğrulandı (ampirik CV ≈ teorik CV)
- ✅ Merge özelliği 5 farklı çakışma senaryosunda %9.75 limitinin altında
- ✅ Belirleyicilik (determinism) 5 çalıştırmada özdeş sonuç
- ✅ Teorik hata formülü σ ≈ 1.04/√m ampirik olarak doğrulandı

### Üretim Sistemlerindeki Kullanım

| Sistem | Kullanım |
|--------|----------|
| Redis | `PFADD`, `PFCOUNT`, `PFMERGE` komutları |
| Google BigQuery | `APPROX_COUNT_DISTINCT()` fonksiyonu |
| Apache Flink | Akış işlemede benzersiz eleman sayımı |
| Elasticsearch | Kardinalite aggregation |
| Amazon Redshift | Yaklaşık sayım optimizasyonu |

### Öneriler
- **Üretim için:** p=10 (1 KB, %3.25 hata) çoğu kullanım durumu için yeterlidir
- **Yüksek hassasiyet:** p=14 (10 KB, %0.81 hata) kritik metrikler için
- **Dağıtık sistem:** Merge özelliği + map-reduce paradigması ideal kombinasyon

---

## Video Anlatım Rehberi

### Başlık 1: Hangi Dil Modeli, Hangi IDE Üzerinde Nasıl Kullanıldı?
- **Dil Modeli:** Claude Sonnet (Anthropic) — claude.ai web arayüzü
- **IDE:** VS Code (lokal geliştirme) / Terminal (test çalıştırma)
- **Agentic Kodlama Süreci:**
  - Algoritma adımları doğal dil ile tanımlandı
  - Claude her bileşeni iteratif olarak geliştirdi
  - Test hataları Claude'a beslenerek düzeltme döngüsü yapıldı
  - Kodun her bölümü için teknik yorum ve doğrulama istendi

### Başlık 2: HLL Tam Olarak Ne İşe Yarar?
- Milyarlarca elemanlı veri setinde **benzersiz eleman sayısını** tahmin eder
- Kesin sayım: `O(n)` bellek → HLL: `O(log log n)` bellek
- Redis örneği: `PFADD pageviews user1 user2` → `PFCOUNT pageviews`
- Hata-bellek dengesi: p arttır → hata azalır, bellek artar

### Başlık 3: Algoritma Analizi Hangi Yöntemle Yapıldı?
- **Teorik:** Flajolet et al. 2007 makalesi referans alındı, formüller türetildi
- **Ampirik:** 10 deney tekrarı, N=50,000, p=4..16 için hata ölçüldü
- **Karşılaştırma:** Teorik σ vs ampirik ortalama hata tablosu oluşturuldu
- **Görselleştirme:** 4 panel matplotlib grafiği (hata eğrisi, kardinalite sweep, bellek-doğruluk, formül görselleştirmesi)

### Kodda Gösterilmesi Gereken Teknik Noktalar
1. `MurmurHash3.hash()` — rotl32 ve fmix32 bit operasyonları
2. `_get_bucket_and_rho()` — bit maskeleme ve bit_length() kullanımı
3. `count()` — harmonik toplam ve üç aşamalı düzeltme
4. `merge()` — element-wise max ve matematiksel garantisi
5. Test çıktısı — tüm PASS, teorik sınır karşılaştırması
6. Analiz grafiği — teorik vs ampirik hata görselleştirmesi
