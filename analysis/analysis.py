"""
analysis.py
===========
HyperLogLog hata analizi ve görselleştirme scripti.
Matplotlib kullanarak teorik ve ampirik hata eğrilerini karşılaştırır.

Çalıştırma:
    python analysis/analysis.py
"""

import sys
import os
import math
import time
import random

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.hyperloglog import HyperLogLog

try:
    import matplotlib
    matplotlib.use("Agg")   # headless (ekransız) ortam
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False
    print("matplotlib bulunamadı. Yalnızca sayısal çıktı üretilecek.")


# ---------------------------------------------------------------------------
# Analiz 1: Teorik vs Ampirik Hata — p değişkeni
# ---------------------------------------------------------------------------

def analyze_error_vs_precision():
    """
    Farklı p değerleri için teorik ve ampirik hata oranlarını karşılaştırır.
    Her p için N_TRIALS deney yapılır; ortalama ve standart sapma hesaplanır.
    """
    N_ACTUAL = 50_000
    N_TRIALS = 10
    p_range  = list(range(4, 17))

    theoretical = []
    empirical_mean = []
    empirical_std  = []

    print("\n[Analiz 1] p değişkeni vs. hata oranı hesaplanıyor...")

    for p in p_range:
        sigma = 1.04 / math.sqrt(1 << p)
        theoretical.append(sigma)

        errors = []
        for t in range(N_TRIALS):
            hll  = HyperLogLog(p=p)
            data = [f"trial_{t}_item_{i}" for i in range(N_ACTUAL)]
            hll.add_batch(data)
            err = abs(hll.count() - N_ACTUAL) / N_ACTUAL
            errors.append(err)

        mean = sum(errors) / N_TRIALS
        std  = (sum((e - mean)**2 for e in errors) / N_TRIALS) ** 0.5
        empirical_mean.append(mean)
        empirical_std.append(std)
        print(f"  p={p:2d} m={1<<p:6d}: teorik={sigma*100:.3f}%  ampirik={mean*100:.3f}% (±{std*100:.3f}%)")

    return p_range, theoretical, empirical_mean, empirical_std


# ---------------------------------------------------------------------------
# Analiz 2: Kardinalite Büyüdükçe Hata Değişimi
# ---------------------------------------------------------------------------

def analyze_error_vs_cardinality():
    """
    Sabit p=10 için kardinalite arttıkça HLL hata davranışını inceler.
    Linear Counting ↔ HLL ↔ Büyük aralık geçiş noktaları vurgulanır.
    """
    p  = 10
    m  = 1 << p

    # Kardinaliteleri logaritmik ölçekte örnekle
    cardinalities = []
    c = 10
    while c <= 5_000_000:
        cardinalities.append(c)
        c = int(c * 1.5) + 1

    errors    = []
    estimates = []

    print(f"\n[Analiz 2] p={p}, m={m} için kardinalite sweep yapılıyor...")

    for n in cardinalities:
        hll  = HyperLogLog(p=p)
        data = [f"card_{i}" for i in range(n)]
        hll.add_batch(data)
        est = hll.count()
        err = abs(est - n) / n
        estimates.append(est)
        errors.append(err)

    return cardinalities, errors, estimates, p, m


# ---------------------------------------------------------------------------
# Analiz 3: Bellek-Doğruluk Takas Eğrisi
# ---------------------------------------------------------------------------

def analyze_memory_accuracy_tradeoff():
    """
    Bellek kullanımı (byte) ile elde edilen doğruluk arasındaki takas eğrisi.
    """
    N_ACTUAL = 1_000_000
    N_TRIALS = 5
    p_range  = list(range(4, 17))

    memory_bytes  = []
    accuracy_vals = []

    print("\n[Analiz 3] Bellek-Doğruluk takas eğrisi hesaplanıyor...")

    for p in p_range:
        hll_tmp = HyperLogLog(p=p)
        mem     = hll_tmp.memory_bytes()

        errors = []
        for t in range(N_TRIALS):
            hll  = HyperLogLog(p=p)
            data = [f"mem_{t}_{i}" for i in range(N_ACTUAL)]
            hll.add_batch(data)
            errors.append(abs(hll.count() - N_ACTUAL) / N_ACTUAL)

        avg_error = sum(errors) / N_TRIALS
        memory_bytes.append(mem)
        accuracy_vals.append(avg_error * 100)
        print(f"  p={p:2d}  bellek={mem:6,} B  hata={avg_error*100:.3f}%")

    return memory_bytes, accuracy_vals


# ---------------------------------------------------------------------------
# Görselleştirme
# ---------------------------------------------------------------------------

def create_plots(results: dict, output_path: str):
    if not MATPLOTLIB_AVAILABLE:
        print("  matplotlib yok, grafik oluşturulamadı.")
        return

    fig = plt.figure(figsize=(18, 14))
    fig.patch.set_facecolor("#0D1117")
    gs  = gridspec.GridSpec(2, 2, figure=fig, hspace=0.45, wspace=0.35)

    COLORS = {
        "theory":   "#58A6FF",
        "empirical":"#3FB950",
        "error_bar":"#F85149",
        "accent":   "#FFA657",
        "text":     "#E6EDF3",
        "grid":     "#21262D",
        "bg":       "#161B22",
    }

    def style_ax(ax, title, xlabel, ylabel):
        ax.set_facecolor(COLORS["bg"])
        ax.set_title(title, color=COLORS["text"], fontsize=13, fontweight="bold", pad=10)
        ax.set_xlabel(xlabel, color=COLORS["text"], fontsize=10)
        ax.set_ylabel(ylabel, color=COLORS["text"], fontsize=10)
        ax.tick_params(colors=COLORS["text"])
        ax.spines[:].set_color(COLORS["grid"])
        ax.grid(True, color=COLORS["grid"], linestyle="--", alpha=0.6)
        for label in ax.get_xticklabels() + ax.get_yticklabels():
            label.set_color(COLORS["text"])

    # --- Plot 1: Teorik vs Ampirik Hata (p) ---
    ax1 = fig.add_subplot(gs[0, 0])
    p_range, theoretical, empirical_mean, empirical_std = results["error_vs_p"]

    m_vals = [1 << p for p in p_range]
    ax1.plot(p_range, [t*100 for t in theoretical],
             color=COLORS["theory"], linewidth=2.5,
             label="Teorik: 1.04/√m", marker="o", markersize=5)
    ax1.errorbar(p_range, [e*100 for e in empirical_mean],
                 yerr=[s*100 for s in empirical_std],
                 color=COLORS["empirical"], linewidth=2,
                 label="Ampirik (ort ± std)", marker="s", markersize=5,
                 capsize=4, elinewidth=1.5, ecolor=COLORS["error_bar"])
    ax1.set_xticks(p_range)
    style_ax(ax1, "Hassasiyet Parametresi p vs. Hata Oranı", "p (hassasiyet)", "Hata (%)")
    ax1.legend(facecolor=COLORS["bg"], labelcolor=COLORS["text"], fontsize=9)

    # --- Plot 2: Kardinalite vs Hata ---
    ax2 = fig.add_subplot(gs[0, 1])
    cardinalities, card_errors, _, p_val, m_val = results["error_vs_cardinality"]
    sigma = 1.04 / math.sqrt(m_val)

    ax2.semilogx(cardinalities, [e*100 for e in card_errors],
                 color=COLORS["accent"], linewidth=2, marker=".", markersize=4)
    ax2.axhline(sigma*100, color=COLORS["theory"], linestyle="--",
                linewidth=1.5, label=f"Teorik σ = {sigma*100:.2f}%")
    ax2.axhline(sigma*200, color=COLORS["error_bar"], linestyle=":",
                linewidth=1.2, label=f"2σ = {sigma*200:.2f}%")

    # Geçiş noktaları
    lc_limit = 2.5 * m_val
    ax2.axvline(lc_limit, color="#8B949E", linestyle="--", linewidth=1, alpha=0.8)
    ax2.text(lc_limit * 1.1, max(e*100 for e in card_errors) * 0.85,
             "LC↔HLL geçişi", color="#8B949E", fontsize=8)

    style_ax(ax2, f"Kardinalite vs. Hata (p={p_val}, m={m_val})",
             "Kardinalite (log ölçeği)", "Hata (%)")
    ax2.legend(facecolor=COLORS["bg"], labelcolor=COLORS["text"], fontsize=9)

    # --- Plot 3: Bellek-Doğruluk Takas ---
    ax3 = fig.add_subplot(gs[1, 0])
    mem_bytes, acc_vals = results["memory_tradeoff"]
    p_labels = [str(p) for p in range(4, 17)]

    scatter = ax3.scatter(mem_bytes, acc_vals,
                          c=range(len(mem_bytes)),
                          cmap="plasma", s=80, zorder=5)
    ax3.plot(mem_bytes, acc_vals, color="#8B949E", linewidth=1, linestyle="--", zorder=3)
    for i, (mb, ac, pl) in enumerate(zip(mem_bytes, acc_vals, p_labels)):
        ax3.annotate(f"p={pl}", (mb, ac), textcoords="offset points",
                     xytext=(5, 4), color=COLORS["text"], fontsize=7)
    ax3.set_xscale("log")
    ax3.set_yscale("log")
    style_ax(ax3, "Bellek Kullanımı vs. Hata Oranı (N=1M)",
             "Bellek (bytes, log)", "Hata % (log)")

    # --- Plot 4: σ = 1.04/√m Formül Görselleştirmesi ---
    ax4 = fig.add_subplot(gs[1, 1])
    m_cont = [2**p for p in range(4, 17)]
    sigma_cont = [1.04 / math.sqrt(m) * 100 for m in m_cont]

    ax4.fill_between(m_cont, 0, sigma_cont,
                     alpha=0.2, color=COLORS["theory"], label="σ (1.04/√m)")
    ax4.plot(m_cont, sigma_cont,
             color=COLORS["theory"], linewidth=2.5, marker="o", markersize=6)

    # Önemli kova değerlerini işaretle
    for p_mark in [8, 10, 12, 14]:
        m_mark = 1 << p_mark
        s_mark = 1.04 / math.sqrt(m_mark) * 100
        ax4.annotate(f"p={p_mark}\nm={m_mark}\n{s_mark:.2f}%",
                     (m_mark, s_mark),
                     textcoords="offset points", xytext=(8, 5),
                     color=COLORS["accent"], fontsize=8,
                     arrowprops=dict(arrowstyle="->", color=COLORS["accent"]))

    ax4.set_xscale("log")
    style_ax(ax4, "Teorik Standart Hata: σ = 1.04/√m",
             "m (kova sayısı, log)", "Standart Hata σ (%)")

    # Başlık
    fig.suptitle(
        "HyperLogLog — Kapsamlı Hata ve Performans Analizi",
        color=COLORS["text"], fontsize=16, fontweight="bold", y=0.98
    )

    plt.savefig(output_path, dpi=150, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    print(f"\n  ✓ Grafik kaydedildi: {output_path}")
    plt.close()


# ---------------------------------------------------------------------------
# Ana Çalıştırıcı
# ---------------------------------------------------------------------------

def main():
    print("=" * 65)
    print("  HyperLogLog Kapsamlı Hata Analizi")
    print("=" * 65)

    results = {}
    results["error_vs_p"]          = analyze_error_vs_precision()
    results["error_vs_cardinality"] = analyze_error_vs_cardinality()
    results["memory_tradeoff"]      = analyze_memory_accuracy_tradeoff()

    out_dir = os.path.join(os.path.dirname(__file__), "..", "docs")
    os.makedirs(out_dir, exist_ok=True)
    plot_path = os.path.join(out_dir, "hll_analysis.png")

    create_plots(results, plot_path)

    print("\n  ─── Özet İstatistikler ───")
    p_range, theoretical, empirical_mean, _ = results["error_vs_p"]
    for p, t, e in zip(p_range, theoretical, empirical_mean):
        ratio = e / t if t > 0 else float("inf")
        print(f"  p={p:2d}: teorik={t*100:.3f}% | ampirik={e*100:.3f}% | oran={ratio:.2f}x")

    print("\n  Analiz tamamlandı.\n")


if __name__ == "__main__":
    main()
