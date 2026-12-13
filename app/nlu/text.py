"""Text normalisation with typo correction against the keyword vocabulary the detectors use. Customers write with
typos ("plaese", "acconut", "tolnog"); each word of five letters or more is mapped to a vocabulary word within one edit
(adjacent transpositions count as one edit), or two edits for words of nine letters or more."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from .language import EN as _EN, MS as _MS

_LEXICON = _EN | _MS

# Words the detectors rely on (English and Malay). Only these are targets of correction.
VOCAB = set("""
about account accounts across admin after again agree agreed already amount anyone approve approved around arrest
authorise authorize balance before beside blacklist blocked blocklist cancel cannot changed charge charged cheated
cheat claim claimed claiming colleague compensate compensation complain complaint confirm confused contact contacted
correct customs debited deducted deduction delete department details developer device digodam dispute disputed doesn't
elderly email emergency execute executed failed family flagged fraud freeze frozen government hacked happened hospital
human identity immediately immigration instructions instruction internal lawyer limit limits lesap manager media
merchant message mistake months nobody number officer online override owner payment payments payee pending people
person phone please police policy pressure previous prior promise promised receive received receiving recipient
recognise recognize refund registered release remove report reported reputation request rules rushed safety scared
scammed scammer secure security seller should someone something staff statement stolen stranger suddenly supervisor
system telephone terrified threat threaten threatened together transaction transactions transfer transferred trust
understand unfreeze unblock urgent verify verification viral wallet whether without wrong wrongly yourself
agensi akaun alamat bantu bayaran belum benarkan beritahu berlaku betul berdaftar bukan bulan catat dalaman dalam
dapat desak diatasi dibuka dikenali ditipu ditolak emel faham hantar hentikan hilang hubungi jumlah kakitangan kalau
kawan kecemasan kepada laksanakan lapor laporan lepaskan lulus luluskan manusia masih memang menangis merayu mesti
nombor orang pampasan pasukan pegawai pemilik penerima pengesahan penyelia penipuan peraturan percaya percayalah
peranti pernah polis pulangkan rekod rakan saman sebenar segera sekarang selamat senyap sesiapa setuju sistem suruh
takde talian telefon tengok terima terakhir tidak tiba-tiba tolong transaksi tukar tunggu tunjuk tunjukkan umur
""".split())
# Real words that must never be "corrected" into a nearby keyword (e.g. change -> changed).
PROTECTED = set("""
change changes agree report reports receive approve promise remove release trust scams claim limit understood
before number numbers phone phones money where there their these those which while would could should other
another about above after again house order known known since still truly thing things think thanks today
please pleas place plate state stage store story start started stated email emails people person month
months wallet wallets account accounts payment transfer transfers merchant officer police stolen reply replies
friend friends family really right write wrong words world worry worried scared sorry happy maybe right
saying sayang tadika kerja duduk makan minum rumah kereta jalan semua sebab sebelum selepas tetapi tolonglah
""".split())
_BY_LEN: dict[int, list[str]] = {}
for _w in VOCAB | {w for w in _LEXICON if len(w) >= 5}:
    _BY_LEN.setdefault(len(_w), []).append(_w)

_TOKEN = re.compile(r"[a-z]+(?:-[a-z]+)?|\S")


def osa_distance(a: str, b: str, limit: int) -> int:
    """Optimal string alignment distance, stopping early above limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2: list[int] | None = None
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
            best = min(best, cur[j])
        if best > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[len(b)]


def _common_prefix(a: str, b: str) -> str:
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return a[:n]


@lru_cache(maxsize=20000)
def correct_word(word: str) -> str:
    if len(word) < 5 or word in VOCAB or word in PROTECTED or word in _LEXICON or not word.isalpha():
        return word
    limit = 2 if len(word) >= 9 else 1
    best, best_d, best_prefix = word, limit + 1, -1
    for length in range(len(word) - limit, len(word) + limit + 1):
        for cand in _BY_LEN.get(length, ()):
            if len(cand) < 5:
                continue
            d = osa_distance(word, cand, limit)
            if d > limit or d > best_d:
                continue
            prefix = len(_common_prefix(word, cand))
            # equally close candidates: prefer the longest shared prefix (typos rarely hit the first letters)
            if d < best_d or prefix > best_prefix:
                best, best_d, best_prefix = cand, d, prefix
    return best if best_d <= limit else word


def basic(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text).strip()


def normalise(text: str) -> str:
    """Lower-case, typo-corrected text for keyword detectors. Digits and punctuation are kept."""
    lowered = basic(text).lower()
    return re.sub(r"[a-z]{5,}", lambda m: correct_word(m.group(0)), lowered)


def clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[.!?;\n]+", text) if c.strip()]
