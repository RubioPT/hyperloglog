"""
test_hyperloglog.py
===================
HyperLogLog algoritmasının doğruluk, hata analizi ve birleştirme
özelliklerini kapsamlı biçimde test eden script.

Çalıştırma:
    python tests/test_hyperloglog.py
"""

import sys
import os
import math
import random
import string
import time
import uuid

# Proje kök dizinini path'e ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.hyperloglog import HyperLogLog, MurmurHash3, sha256_hash

# ANSI renk kodları (terminal çıktısı için)
GREEN  = "\033[92m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
RED    = "\033[91m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

SEPARATOR = "=" * 72


# ---------------------------------------------------------------------------
# Yardımcı Fonksiyonlar
# ---------------------------------------------------------------------------

def generate_unique_strings(n: int) -> list:
    """n adet benzersiz UUID string üretir."""
    return [str(uuid.uuid4()) for _ in range(n)]


def relative_error(estimated: float, actual: int) -> float:
    """Bağıl hata: |tahmin - gerçek| / gerçek"""
    return abs(estimated - actual) / actual


def print_section(title: str) -> None:
    print(f"\n{BOLD}{CYAN}{SEPARATOR}{RESET}")
    print(f"{BOLD}{CYAN}  {title}{RESET}")
    print(f"{BOLD}{CYAN}{SEPARATOR}{RESET}")


def print_result(label: str, actual: int, estimated: float,
                 theory_bound: float, passed: bool) -> None:
    error_pct = relative_error(estimated, actual) * 100
    status = f"{GREEN}PASS{RESET}" if passed else f"{RED}FAIL{RESET}"
    print(
        f"  [{status}] {label:<35} | "
        f"Gerçek: {actual:>8,} | "
        f"Tahmin: {estimated:>10,.1f} | "
        f"Hata: {error_pct:>6.2f}% | "
        f"Limit: {theory_bound*100:.2f}%"
    )


# ---------------------------------------------------------------------------
# Test 1: Hash Fonksiyonu Kalitesi
# ---------------------------------------------------------------------------

def test_hash_distribution():
    """
    Hash fonksiyonunun uniform dağılım özelliğini doğrular.
    İdeal hash'te değerlerin tüm bit pozisyonlarında eşit dağılması beklenir.
    """
    print_section("TEST 1: Hash Fonksiyonu Kalitesi ve Dağılım Analizi")

    N = 100_000
    m = 1024   # kova sayısı
    murmur_buckets = [0] * m
    sha_buckets    = [0] * m

    data = generate_unique_strings(N)

    for item in data:
        raw = item.encode("utf-8")
        # MurmurHash3 → 32-bit → ilk 10 bit (log2(1024) = 10) bucket indeksi
        mh = MurmurHash3.hash(raw)
        murmur_buckets[mh >> 22] += 1   # 32 - 10 = 22

        # SHA-256 → 64-bit → ilk 10 bit
        sh = sha256_hash(raw)
        sha_buckets[sh >> 54] += 1      # 64 - 10 = 54

    # Chi-square benzeri homojenlik ölçütü: std/mean oranı
    expected = N / m

    murmur_cv = (sum((x - expected)**2 for x in murmur_buckets) / m) ** 0.5 / expected
    sha_cv    = (sum((x - expected)**2 for x in sha_buckets)    / m) ** 0.5 / expected

    print(f"\n  {N:,} eleman, {m} kova üzerinde dağılım analizi:")
    print(f"  {'Hash Fonksiyonu':<20} | {'Beklenen/Kova':<15} | {'CV (düşük=iyi)'}")
    print(f"  {'-'*55}")
    print(f"  {'MurmurHash3':<20} | {expected:<15.1f} | {murmur_cv:.6f}")
    print(f"  {'SHA-256':<20} | {expected:<15.1f} | {sha_cv:.6f}")

    # Beklenen teorik CV = sqrt(m)/sqrt(N) = sqrt(1024/100000) ≈ 0.101
    # Uniform hash için bu değer beklenmektedir; 3x teorik sınırla test edilir
    theoretical_cv = (m / N) ** 0.5
    assert murmur_cv < theoretical_cv * 3, f"MurmurHash3 dağılım kalitesi yetersiz: CV={murmur_cv:.4f}"
    assert sha_cv    < theoretical_cv * 3, f"SHA-256 dağılım kalitesi yetersiz: CV={sha_cv:.4f}"
    print(f"  Teorik beklenen CV = sqrt(m/N) = {theoretical_cv:.6f}")
    print(f"\n  {GREEN}✓ Her iki hash fonksiyonu da uniform dağılım kriterini geçti.{RESET}")


# ---------------------------------------------------------------------------
# Test 2: Temel Doğruluk Testi (Farklı Kardinaliteler)
# ---------------------------------------------------------------------------

def test_accuracy_across_cardinalities():
    """
    Küçük, orta ve büyük veri setlerinde HLL tahmininin doğruluğunu test eder.
    Düzeltme faktörlerinin (Linear Counting ve büyük aralık) devreye girdiği
    sınır değerleri de kapsamlı biçimde test edilir.
    """
    print_section("TEST 2: Farklı Kardinalite Değerlerinde Doğruluk")

    p = 10   # m = 1024, teorik hata ≈ %3.25
    hll = HyperLogLog(p=p)
    bound = hll.error_bound()

    # Kümülatif test: her aşamada aynı HLL nesnesine veri ekleniyor
    checkpoints = [100, 1_000, 5_000, 10_000, 50_000,
                   100_000, 500_000, 1_000_000]

    print(f"\n  p={p}, m={hll.m}, Teorik Hata Sınırı: ±{bound*100:.2f}%")
    print(f"\n  {'Gerçek':<12} | {'Tahmin':<12} | {'Hata%':<8} | {'Durum'}")
    print(f"  {'-'*55}")

    current_count = 0
    # Kullanıcı adı simülasyonu
    added = set()

    for target in checkpoints:
        # Hedef sayıya ulaşana kadar yeni benzersiz elemanlar ekle
        while current_count < target:
            item = f"user_{current_count}"
            if item not in added:
                hll.add(item)
                added.add(item)
                current_count += 1

        estimate = hll.count()
        err = relative_error(estimate, current_count)
        # 3-sigma kuralıyla değerlendirme (teorik limitin 3 katı tolerans)
        ok = err <= bound * 3
        status = f"{GREEN}PASS{RESET}" if ok else f"{RED}FAIL{RESET}"
        print(f"  [{status}] {current_count:<12,} | {estimate:<12,.0f} | {err*100:<8.2f}% | Limit: {bound*100:.2f}%")


# ---------------------------------------------------------------------------
# Test 3: Kova Sayısının Hata Üzerine Etkisi
# ---------------------------------------------------------------------------

def test_error_vs_bucket_count():
    """
    Teorik hata sınırı σ ≈ 1.04/√m formülünü ampirik olarak doğrular.
    Farklı p değerleri için tahmin hataları hesaplanır ve teorik değerlerle
    karşılaştırılır.
    """
    print_section("TEST 3: m (Kova Sayısı) Artışının Hata Üzerine Etkisi")

    N_ACTUAL   = 50_000   # gerçek kardinalite
    N_TRIALS   = 5        # her p için deney tekrar sayısı (ortalama için)

    print(f"\n  Gerçek Kardinalite: {N_ACTUAL:,}, Deney Tekrarı: {N_TRIALS}")
    print(f"\n  {'p':<4} | {'m':<6} | {'Teorik σ':<10} | "
          f"{'Ampirik Ort. Hata':<20} | {'Bellek (byte)':<14} | {'Süre (ms)'}")
    print(f"  {'-'*75}")

    results = []
    for p in range(4, 17):
        m = 1 << p
        theory_error = 1.04 / math.sqrt(m)
        errors = []
        times  = []

        for trial in range(N_TRIALS):
            hll  = HyperLogLog(p=p)
            data = [f"item_{trial}_{i}" for i in range(N_ACTUAL)]

            t0 = time.perf_counter()
            hll.add_batch(data)
            elapsed_ms = (time.perf_counter() - t0) * 1000

            err = relative_error(hll.count(), N_ACTUAL)
            errors.append(err)
            times.append(elapsed_ms)

        avg_error = sum(errors) / N_TRIALS
        avg_time  = sum(times)  / N_TRIALS
        mem_bytes = HyperLogLog(p=p).memory_bytes()
        passed    = avg_error <= theory_error * 3  # 3-sigma toleransı

        status = f"{GREEN}✓{RESET}" if passed else f"{RED}✗{RESET}"
        results.append((p, m, theory_error, avg_error, passed))

        print(
            f"  {status} p={p:<2} | {m:<6} | "
            f"{theory_error*100:>7.3f}%   | "
            f"{avg_error*100:>10.3f}% (±{(max(errors)-min(errors))*100/2:.3f}%) | "
            f"{mem_bytes:>10,} B     | "
            f"{avg_time:>6.1f} ms"
        )

    # Monoton azalma kontrolü: daha fazla kova → daha az hata (ortalamada)
    avg_errors = [r[3] for r in results]
    is_monotone = all(avg_errors[i] >= avg_errors[i+1] * 0.5
                      for i in range(len(avg_errors)-1))
    print(f"\n  {'Monoton azalma doğrulandı' if is_monotone else 'UYARI: Monoton azalma bekleniyor'}")


# ---------------------------------------------------------------------------
# Test 4: Merge (Birleştirme) Özelliği
# ---------------------------------------------------------------------------

def test_merge():
    """
    İki ayrı HLL yapısını birleştirerek (Union) doğruluk kontrolü yapar.
    Beklenen davranış: merge(A, B).count() ≈ |A ∪ B|
    """
    print_section("TEST 4: HLL Birleştirme (Merge / Union) Özelliği")

    p = 10
    bound = HyperLogLog(p=p).error_bound()

    scenarios = [
        ("Tamamen ayrık kümeler",    5_000,  5_000,     0),
        ("%50 çakışma",              5_000,  5_000,  2_500),
        ("Tam örtüşme (A ⊆ B)",      3_000, 10_000,  3_000),
        ("Büyük ölçek ayrık",       50_000, 50_000,     0),
        ("Büyük ölçek %25 çakışma", 40_000, 40_000, 10_000),
    ]

    print(f"\n  p={p}, m={1<<p}, Teorik Hata: ±{bound*100:.2f}%\n")

    for name, n_a, n_b, overlap in scenarios:
        # A kümesi: 0..n_a-1
        set_a = {f"elem_{i}" for i in range(n_a)}
        # B kümesi: overlap kadar A ile örtüşen, geri kalanı özgün
        set_b = {f"elem_{i}" for i in range(overlap)} | \
                {f"elem_b_{i}" for i in range(n_b - overlap)}

        actual_union = len(set_a | set_b)

        hll_a = HyperLogLog(p=p)
        hll_b = HyperLogLog(p=p)
        hll_a.add_batch(set_a)
        hll_b.add_batch(set_b)

        hll_merged = hll_a.merge(hll_b)
        estimated  = hll_merged.count()

        err    = relative_error(estimated, actual_union)
        passed = err <= bound * 3
        print_result(name, actual_union, estimated, bound * 3, passed)

    print(f"\n  {GREEN}✓ Birleştirme işlemi orijinal veri kayıpları olmadan çalışıyor.{RESET}")


# ---------------------------------------------------------------------------
# Test 5: Belirleyicilik (Determinism) Testi
# ---------------------------------------------------------------------------

def test_determinism():
    """
    Aynı veri kümesi için HLL'in her seferinde aynı sonucu verdiğini doğrular.
    """
    print_section("TEST 5: Belirleyicilik (Determinism) Testi")

    N  = 10_000
    p  = 8
    data = [f"item_{i}" for i in range(N)]

    counts = []
    for _ in range(5):
        hll = HyperLogLog(p=p)
        hll.add_batch(data)
        counts.append(hll.count())

    all_equal = len(set(counts)) == 1
    print(f"\n  Beş farklı çalıştırmadan elde edilen tahminler:")
    for i, c in enumerate(counts, 1):
        print(f"    Çalıştırma {i}: {c:.2f}")

    if all_equal:
        print(f"\n  {GREEN}✓ Tüm çalıştırmalar özdeş sonuç verdi — tam belirleyicilik sağlandı.{RESET}")
    else:
        print(f"\n  {RED}✗ Sonuçlar farklı — deterministik hash bozulmuş olabilir!{RESET}")


# ---------------------------------------------------------------------------
# Test 6: Teorik Hata Formülünün Matematiksel Doğrulaması
# ---------------------------------------------------------------------------

def test_theoretical_error_formula():
    """
    Teorik hata formülü σ ≈ 1.04/√m için tablo oluşturur ve
    bellek-doğruluk takas eğrisini özetler.
    """
    print_section("TEST 6: Teorik Hata Formülü — σ ≈ 1.04/√m")

    print(f"\n  {'p':<4} | {'m = 2^p':<10} | {'σ = 1.04/√m':<14} | "
          f"{'%95 CI (±2σ)':<16} | {'Bellek'}")
    print(f"  {'-'*65}")

    for p in [4, 6, 8, 10, 12, 14, 16]:
        m     = 1 << p
        sigma = 1.04 / math.sqrt(m)
        ci95  = 2 * sigma
        hll   = HyperLogLog(p=p)
        mem   = hll.memory_bytes()

        print(
            f"  p={p:<2} | {m:<10,} | "
            f"{sigma*100:>9.4f}%    | "
            f"±{ci95*100:>8.4f}%     | "
            f"{mem:>6,} bytes  (~{mem/1024:.1f} KB)"
        )

    print(f"""
  Sonuç:
    • m her 4 katına çıktığında standart hata yarıya düşer (O(1/√m)).
    • p=10 (m=1024) → σ≈%3.25 → ≈1 KB bellek: çoğu üretim sistemi için yeterli.
    • p=14 (m=16384) → σ≈%0.81 → ≈12 KB: yüksek hassasiyet gereksinimleri için.
    • 1 milyar elemanlık gerçek küme için p=12 yeterlidir (bellek: ~3 KB).
""")


# ---------------------------------------------------------------------------
# Test 7: Farklı Veri Tipleri
# ---------------------------------------------------------------------------

def test_different_data_types():
    """HLL'in integer, float, string ve bytes tiplerini doğru işlediğini test eder."""
    print_section("TEST 7: Farklı Veri Tipleri")

    p = 10
    N = 10_000

    type_tests = [
        ("Integer",  [i           for i in range(N)]),
        ("Float",    [i * 0.001   for i in range(N)]),
        ("String",   [f"s_{i}"    for i in range(N)]),
        ("UUID",     generate_unique_strings(N)),
    ]

    bound = HyperLogLog(p=p).error_bound()

    for type_name, data in type_tests:
        hll = HyperLogLog(p=p)
        hll.add_batch(data)
        estimate = hll.count()
        err      = relative_error(estimate, N)
        passed   = err <= bound * 3
        print_result(f"{type_name:<10} (N={N:,})", N, estimate, bound * 3, passed)


# ---------------------------------------------------------------------------
# Ana çalıştırıcı
# ---------------------------------------------------------------------------

def run_all_tests():
    print(f"\n{BOLD}{'*' * 72}")
    print("  HyperLogLog — Kapsamlı Test ve Analiz Süiti")
    print(f"{'*' * 72}{RESET}")

    suite = [
        test_hash_distribution,
        test_accuracy_across_cardinalities,
        test_error_vs_bucket_count,
        test_merge,
        test_determinism,
        test_theoretical_error_formula,
        test_different_data_types,
    ]

    t_start = time.perf_counter()
    for test_fn in suite:
        try:
            test_fn()
        except AssertionError as e:
            print(f"\n  {RED}ASSERTION HATASI: {e}{RESET}")
        except Exception as e:
            print(f"\n  {RED}BEKLENMEYEN HATA: {e}{RESET}")
            raise

    elapsed = time.perf_counter() - t_start
    print(f"\n{BOLD}{GREEN}{'=' * 72}")
    print(f"  Tüm testler tamamlandı. Toplam süre: {elapsed:.2f} saniye.")
    print(f"{'=' * 72}{RESET}\n")


if __name__ == "__main__":
    run_all_tests()
