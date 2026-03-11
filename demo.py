"""
demo.py — Video Sunumu için Hızlı Demonstrasyon Scripti
========================================================
Temel HLL özelliklerini adım adım gösterir.

Çalıştırma:
    python demo.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from src.hyperloglog import HyperLogLog

BOLD  = "\033[1m"
GREEN = "\033[92m"
CYAN  = "\033[96m"
YELLOW= "\033[93m"
RESET = "\033[0m"

def demo():
    print(f"\n{BOLD}{'='*60}")
    print("  HyperLogLog — Canlı Demonstrasyon")
    print(f"{'='*60}{RESET}")

    # ─── DEMO 1: Temel Kullanım ───────────────────────────────────
    print(f"\n{CYAN}{BOLD}[DEMO 1] Temel Kullanım — 1 Milyon Benzersiz Eleman{RESET}")
    hll = HyperLogLog(p=10)  # 1024 kova, ~640 byte bellek
    print(f"  Hassasiyet: p={hll.p}, Kova sayısı: m={hll.m}")
    print(f"  Teorik hata sınırı: ±{hll.error_bound()*100:.2f}%")
    print(f"  Bellek kullanımı: {hll.memory_bytes()} byte\n")

    N = 1_000_000
    print(f"  {N:,} benzersiz eleman ekleniyor...", end=" ", flush=True)
    for i in range(N):
        hll.add(f"kullanici_{i}")
    estimate = hll.count()
    error = abs(estimate - N) / N * 100
    print(f"Tamamlandı.")
    print(f"  {YELLOW}Gerçek     : {N:>10,}{RESET}")
    print(f"  {GREEN}Tahmin     : {estimate:>10,.0f}{RESET}")
    print(f"  Bağıl Hata : %{error:.2f} (limit: %{hll.error_bound()*100:.2f})")

    # ─── DEMO 2: Merge Özelliği ───────────────────────────────────
    print(f"\n{CYAN}{BOLD}[DEMO 2] Merge (Birleştirme) Özelliği{RESET}")
    hll_a = HyperLogLog(p=10)
    hll_b = HyperLogLog(p=10)

    # A: 0–49999 arası kullanıcılar
    hll_a.add_batch([f"user_{i}" for i in range(50_000)])
    # B: 30000–79999 arası (20K çakışma)
    hll_b.add_batch([f"user_{i}" for i in range(30_000, 80_000)])

    actual_union = 80_000   # 0–79999 → 80,000 benzersiz
    merged = hll_a.merge(hll_b)
    est_union = merged.count()
    err_union = abs(est_union - actual_union) / actual_union * 100

    print(f"  HLL_A: user_0 → user_49999  (50,000 eleman)")
    print(f"  HLL_B: user_30000 → user_79999  (50,000 eleman, 20,000 çakışma)")
    print(f"  Gerçek |A ∪ B|  : {actual_union:>10,}")
    print(f"  {GREEN}Tahmin |A ∪ B|  : {est_union:>10,.0f}  (hata: %{err_union:.2f}){RESET}")
    print(f"  → Orijinal veriye erişim GEREKMEDİ.")

    # ─── DEMO 3: p Karşılaştırması ────────────────────────────────
    print(f"\n{CYAN}{BOLD}[DEMO 3] p Parametresi Karşılaştırması (N=100,000){RESET}")
    N2 = 100_000
    data = [f"item_{i}" for i in range(N2)]

    print(f"  {'p':<4} {'m':<7} {'Tahmin':<12} {'Hata%':<8} {'Bellek'}")
    print(f"  {'-'*50}")
    for p in [6, 8, 10, 12, 14]:
        h = HyperLogLog(p=p)
        h.add_batch(data)
        est = h.count()
        err = abs(est - N2) / N2 * 100
        mem = h.memory_bytes()
        print(f"  p={p:<2} m={1<<p:<6,} {est:<12,.0f} %{err:<7.2f} {mem} B")

    # ─── DEMO 4: repr ─────────────────────────────────────────────
    print(f"\n{CYAN}{BOLD}[DEMO 4] HLL Nesne Özeti{RESET}")
    hll_summary = HyperLogLog(p=10)
    hll_summary.add_batch([str(i) for i in range(50_000)])
    print(f"  {hll_summary}")

    print(f"\n{BOLD}{GREEN}{'='*60}")
    print("  Demonstrasyon tamamlandı!")
    print(f"{'='*60}{RESET}\n")

if __name__ == "__main__":
    demo()
