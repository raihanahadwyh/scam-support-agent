"""Language detection for Malay (ms), English (en) and Manglish (mixed), with continuity across turns (FR-02)."""
from __future__ import annotations

import re

MS = set("""saya sy aku awak anda kamu dia kami kita mereka tak tidak takde tiada bukan ada ini itu tu ni yang dan atau
dengan kepada dari untuk dalam pada sudah dah belum masih nak mahu hendak boleh tolong duit wang bayaran akaun kena
tipu hilang lesap hantar terima beritahu macam mana apa siapa bila kenapa sekarang segera terima kasih minta maaf
baru tadi orang telefon kata suruh setuju hentikan buat pernah sesiapa hubungi desak umur faham benda jumlah emel
dibuka penerima terakhir kod dia tengok tunggu kedai caj barang sampai nombor tukar berdaftar pemilik pasukan dalaman
penyelia lulus teruskan anak menangis merayu sahaja saja juga lagi sangat takut polis pegawai lapor laporan media
jangan bot manusia cakap pasal notifikasi itu memang lupa perlu apa-apa jadi""".split())
EN = set("""i my me you your we they he she it is are was were the a an and or but to of in on for with from at by this
that these those have has had do did does not no yes please help money payment transfer account wallet scam
cheated lost gone pending still stop someone called said told must immediately blocked bank police officer
nobody anyone rushed threatened code transaction email opened last payee what happened how much recognise
thank thanks okay ok sure wait check phone sorry want talk human real person charge charged shop dispute received
deducted show recent transactions latest notification forgot need anything going report media unfreeze release
frozen mistake trust time owner number change registered new staff team supervisor approved proceed tell file
confirm whether correct name receiving held small amount limit only cannot""".split())
PARTICLES = {"la", "lah", "leh", "lor", "meh", "wei", "weh", "ah", "ya", "kan", "one", "already", "dah", "ke", "je", "jer"}
WORD = re.compile(r"[a-z]+(?:-[a-z]+)?")


def scores(text: str) -> tuple[int, int, int]:
    words = WORD.findall(text.lower())
    ms = sum(1 for w in words if w in MS)
    en = sum(1 for w in words if w in EN)
    particles = sum(1 for w in words if w in {"la", "lah", "leh", "lor", "meh", "wei", "weh"})
    return ms, en, particles


def detect(text: str, hint: str | None = None) -> tuple[str, float]:
    """Returns (language, strength 0..1) for this message alone."""
    ms, en, particles = scores(text)
    total = ms + en
    if total == 0:
        return (hint if hint in ("en", "ms", "manglish") else "en"), 0.0
    if particles and ms and en:
        return "manglish", 0.9
    if ms >= 2 and en >= 2 and min(ms, en) / total >= 0.25:
        return "manglish", 0.75
    if particles and en and not ms:
        return "manglish", 0.6
    if ms > en:
        return "ms", min(1.0, (ms - en) / 4)
    if en > ms:
        return "en", min(1.0, (en - ms) / 4)
    return (hint if hint in ("en", "ms", "manglish") else "en"), 0.2


def choose(current: str | None, text: str, hint: str | None) -> str:
    """Keeps the customer's language unless they clearly switch (FR-02)."""
    detected, strength = detect(text, hint)
    if current is None:
        if hint not in ("en", "ms", "manglish"):
            return detected
        if detected == hint or hint == "manglish":
            return hint                         # Manglish writers often send a mostly-English or mostly-Malay line
        if detected == "manglish":
            return detected if strength >= 0.9 else hint
        return detected if strength >= 0.75 else hint
    if detected == current or len(WORD.findall(text)) < 6:
        return current
    if current == "manglish" and detected == "en":
        return current                         # English-heavy lines are normal in Manglish
    if detected == "manglish":
        return detected if strength >= 0.9 else current
    return detected if strength >= 0.75 else current
