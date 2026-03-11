"""
hyperloglog.py
==============
HyperLogLog (HLL) Cardinality Estimation Algorithm
Sıfırdan, harici kütüphane bağımlılığı olmadan Python implementasyonu.

Referans:
    Flajolet, P., Fusy, É., Gandouet, O., & Meunier, F. (2007).
    HyperLogLog: the analysis of a near-optimal cardinality estimation algorithm.
    DMTCS Proceedings, AH, 137–156.

Yazar: HLL Ödev Projesi
"""

import math
import struct
import hashlib
from typing import Any, List, Optional


# ---------------------------------------------------------------------------
# Hash Katmanı
# ---------------------------------------------------------------------------

class MurmurHash3:
    """
    MurmurHash3 (32-bit) — Austin Appleby tarafından tasarlanmış,
    düşük çarpışma oranı ve hızlı dağılımıyla HLL için ideal hash fonksiyonu.

    Python'da sıfırdan bit-manipülasyon ile gerçeklenmiştir.
    """

    _SEED: int = 0x9747B28C   # sabit tohum, deterministik sonuç

    @staticmethod
    def _fmix32(h: int) -> int:
        """Finalizer — son avalanche karıştırma adımı."""
        h &= 0xFFFFFFFF
        h ^= h >> 16
        h = (h * 0x85EBCA6B) & 0xFFFFFFFF
        h ^= h >> 13
        h = (h * 0xC2B2AE35) & 0xFFFFFFFF
        h ^= h >> 16
        return h

    @classmethod
    def hash(cls, data: bytes, seed: int = _SEED) -> int:
        """
        Verilen byte dizisinin 32-bit MurmurHash3 değerini döndürür.

        Args:
            data:  Hash'lenecek ham byte verisi.
            seed:  Başlangıç seed değeri (varsayılan: 0x9747B28C).

        Returns:
            0 ile 2^32-1 arasında integer hash değeri.
        """
        length = len(data)
        nblocks = length // 4
        h1 = seed

        C1 = 0xCC9E2D51
        C2 = 0x1B873593

        # --- Blok işleme (4 byte'lık chunk'lar) ---
        for block_idx in range(nblocks):
            k1 = struct.unpack_from("<I", data, block_idx * 4)[0]
            k1 = (k1 * C1) & 0xFFFFFFFF
            k1 = ((k1 << 15) | (k1 >> 17)) & 0xFFFFFFFF  # rotl32(k1, 15)
            k1 = (k1 * C2) & 0xFFFFFFFF

            h1 ^= k1
            h1 = ((h1 << 13) | (h1 >> 19)) & 0xFFFFFFFF  # rotl32(h1, 13)
            h1 = ((h1 * 5) + 0xE6546B64) & 0xFFFFFFFF

        # --- Kalan byte'lar (tail) ---
        tail_offset = nblocks * 4
        remainder = length & 3
        k1 = 0

        if remainder == 3:
            k1 ^= data[tail_offset + 2] << 16
        if remainder >= 2:
            k1 ^= data[tail_offset + 1] << 8
        if remainder >= 1:
            k1 ^= data[tail_offset]
            k1 = (k1 * C1) & 0xFFFFFFFF
            k1 = ((k1 << 15) | (k1 >> 17)) & 0xFFFFFFFF
            k1 = (k1 * C2) & 0xFFFFFFFF
            h1 ^= k1

        # --- Finalizasyon ---
        h1 ^= length
        return cls._fmix32(h1)


def sha256_hash(data: bytes) -> int:
    """
    SHA-256 tabanlı alternatif hash fonksiyonu.
    64-bit çıktı üretir; büyük kardinalite değerleri için daha geniş bit uzayı sağlar.

    Returns:
        64-bit unsigned integer hash değeri.
    """
    digest = hashlib.sha256(data).digest()
    return int.from_bytes(digest[:8], byteorder="little", signed=False)


def _serialize(item: Any) -> bytes:
    """Herhangi bir Python nesnesini deterministik byte dizisine çevirir."""
    if isinstance(item, bytes):
        return item
    if isinstance(item, str):
        return item.encode("utf-8")
    if isinstance(item, int):
        # Negatif sayılar için işaretli 8 byte gösterimi
        return item.to_bytes(8, byteorder="little", signed=True)
    if isinstance(item, float):
        return struct.pack("<d", item)
    return str(item).encode("utf-8")


# ---------------------------------------------------------------------------
# HyperLogLog Çekirdeği
# ---------------------------------------------------------------------------

class HyperLogLog:
    """
    HyperLogLog Kardinalite Tahmincisi.

    Algoritma Özeti
    ---------------
    1. Her eleman hash'lenir → b-bit bir tam sayı üretilir.
    2. İlk p bit, eleman hangi kovaya (bucket) atanacağını belirler.
    3. Kalan (b-p) bit'te *sıfır olmayan en önemli bit'e kadar* öndeki sıfır
       sayısı (+1) hesaplanır → ρ (rho) değeri.
    4. Her kova kendi içindeki maksimum ρ değerini tutar → register[j].
    5. Nihai tahmin: E = α_m · m² · HarmonikOrtalama(2^M[j])⁻¹
    6. Küçük/büyük aralıklar için düzeltme faktörleri uygulanır.

    Args:
        p         : Hassasiyet parametresi (4 ≤ p ≤ 16).
                    m = 2^p kova sayısını belirler.
        use_sha256: True ise SHA-256, False ise MurmurHash3 kullanılır.
    """

    # Standart alpha_m sabit tablosu (Flajolet et al., 2007, Bölüm 4)
    _ALPHA = {
        16:  0.673,
        32:  0.697,
        64:  0.709,
    }
    _ALPHA_DEFAULT_LARGE = 0.7213  # m ≥ 128 için

    def __init__(self, p: int = 10, use_sha256: bool = False) -> None:
        if not (4 <= p <= 16):
            raise ValueError(f"Hassasiyet parametresi p, [4, 16] aralığında olmalıdır. Alınan: {p}")

        self.p: int = p
        self.m: int = 1 << p           # m = 2^p  (kova sayısı)
        self.use_sha256: bool = use_sha256
        self.b: int = 64 if use_sha256 else 32   # toplam bit genişliği

        # Register dizisi: m adet kova, her biri maksimum ρ değerini tutar
        self.registers: List[int] = [0] * self.m

        # α_m düzeltme katsayısı
        self._alpha: float = self._compute_alpha()

    # ------------------------------------------------------------------
    # Dahili Yardımcılar
    # ------------------------------------------------------------------

    def _compute_alpha(self) -> float:
        """α_m katsayısını kova sayısına göre döndürür."""
        if self.m in self._ALPHA:
            return self._ALPHA[self.m]
        if self.m >= 128:
            return self._ALPHA_DEFAULT_LARGE / (1.0 + 1.079 / self.m)
        # m < 128 ve m ∉ {16,32,64} için Flajolet formülü
        return 0.7213 / (1.0 + 1.079 / self.m)

    def _hash(self, item: Any) -> int:
        """Elemanı seçilen hash fonksiyonuyla integer'a dönüştürür."""
        raw = _serialize(item)
        if self.use_sha256:
            return sha256_hash(raw)
        return MurmurHash3.hash(raw)

    def _get_bucket_and_rho(self, hash_val: int):
        """
        Hash değerinden kova indeksi (j) ve ρ değerini çıkarır.

        j   : hash_val'in ilk p biti → [0, m-1] arası kova indeksi.
        rho : kalan (b-p) bitteki baştaki sıfır sayısı + 1.
              En az 1, en fazla (b - p + 1) değerini alır.
        """
        # İlk p bit → bucket index
        j = hash_val >> (self.b - self.p)

        # Kalan bitler (b - p adet)
        remaining_bits = self.b - self.p
        w = hash_val & ((1 << remaining_bits) - 1)  # alt (b-p) bit

        # ρ: w'nin binary gösterimindeki baştaki sıfır sayısı + 1
        if w == 0:
            rho = remaining_bits + 1   # tamamı sıfır → maksimum değer
        else:
            # Python'da bit_length() ile kolayca: msb pozisyonu
            rho = remaining_bits - w.bit_length() + 1

        return j, rho

    # ------------------------------------------------------------------
    # Genel API
    # ------------------------------------------------------------------

    def add(self, item: Any) -> None:
        """
        Veri kümesine bir eleman ekler.

        Args:
            item: Hash'lenebilir herhangi bir Python nesnesi.
        """
        h = self._hash(item)
        j, rho = self._get_bucket_and_rho(h)
        # Register güncelleme: yalnızca yeni değer daha büyükse yaz
        if rho > self.registers[j]:
            self.registers[j] = rho

    def add_batch(self, items) -> None:
        """Bir iterable'daki tüm elemanları toplu ekler."""
        for item in items:
            self.add(item)

    def count(self) -> float:
        """
        Kardinalite tahminini hesaplar.

        Algoritma Adımları
        ------------------
        1. Ham tahmin (E): α_m · m² · (Σ 2^{-M[j]})^{-1}
        2. E < 5m/2 ise ve sıfır register varsa → Linear Counting düzeltmesi
        3. E > 2^b/30 ise → Büyük aralık düzeltmesi
        """
        # Adım 1: Ham harmonik ortalama tahmini
        harmonic_sum = sum(2.0 ** (-r) for r in self.registers)
        E = self._alpha * (self.m ** 2) / harmonic_sum

        # Adım 2: Küçük aralık düzeltmesi — Linear Counting
        if E <= 2.5 * self.m:
            zero_count = self.registers.count(0)
            if zero_count > 0:
                # Linear Counting formülü: m * ln(m / zero_count)
                E = self.m * math.log(self.m / zero_count)

        # Adım 3: Büyük aralık düzeltmesi
        two_to_b = 1 << self.b  # 2^32 veya 2^64
        if E > two_to_b / 30.0:
            E = -two_to_b * math.log(1.0 - E / two_to_b)

        return E

    def merge(self, other: "HyperLogLog") -> "HyperLogLog":
        """
        İki HLL yapısını birleştirerek yeni bir HLL nesnesi döndürür.

        Birleştirme işlemi, her kova için element-wise maksimum alınarak
        gerçekleştirilir. Bu işlem, orijinal veri setlerine erişim
        gerektirmeden kesintisiz kardinalite tahmini sağlar.

        Args:
            other: Aynı p değerine sahip ikinci HLL nesnesi.

        Returns:
            Birleştirilmiş (A ∪ B) kardinalitesini tahmin eden HLL.

        Raises:
            ValueError: p değerleri eşleşmiyorsa.
        """
        if self.p != other.p:
            raise ValueError(
                f"Birleştirilecek HLL nesneleri aynı hassasiyet parametresine "
                f"sahip olmalıdır. Alınan: {self.p} ve {other.p}"
            )
        merged = HyperLogLog(p=self.p, use_sha256=self.use_sha256)
        merged.registers = [
            max(a, b) for a, b in zip(self.registers, other.registers)
        ]
        return merged

    def error_bound(self) -> float:
        """
        Teorik standart hata sınırını döndürür.

        Formül: σ ≈ 1.04 / √m

        Returns:
            Standart hata oranı (örn: 0.0326 → %3.26 hata)
        """
        return 1.04 / math.sqrt(self.m)

    def memory_bytes(self) -> int:
        """
        Register dizisinin teorik bellek kullanımını byte cinsinden döndürür.
        Her register için log2(b - p + 1) bit yeterlidir; burada b = 32 veya 64.
        Pratik Python gösterimi için 1 byte/register varsayımı kullanılır.
        """
        bits_per_register = math.ceil(math.log2(self.b - self.p + 1))
        return math.ceil(self.m * bits_per_register / 8)

    def __repr__(self) -> str:
        return (
            f"HyperLogLog(p={self.p}, m={self.m}, "
            f"estimated_count={self.count():.0f}, "
            f"std_error={self.error_bound():.4f})"
        )
