"""Deterministic NLU: keyword and pattern detectors for English, Malay and Manglish on typo-corrected text.
It always runs (cheap, explainable, no data leaves the process); the model adds coverage for wording it misses.
Safety signals from both are merged by union, so the model can add a safety signal but never remove one."""
from __future__ import annotations

import re
from decimal import Decimal

from . import language as lang
from .schema import Understanding
from .text import basic, clauses, normalise

AMOUNT = re.compile(r"\brm\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?", re.I)
OTP = re.compile(r"(?<![\d.,])(\d{6})(?![\d.,]*\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
MONTHS = {m: i for i, names in enumerate([("jan", "januari", "january"), ("feb", "februari", "february"), ("mar", "mac", "march"),
                                          ("apr", "april"), ("may", "mei"), ("jun", "june"), ("jul", "julai", "july"),
                                          ("aug", "ogos", "august"), ("sep", "sept", "september"), ("oct", "okt", "oktober", "october"),
                                          ("nov", "november"), ("dec", "dis", "disember", "december")], start=1) for m in names}
VERIF_SEGMENTS = [
    ("last_amount", re.compile(r"(?:last\s+transaction\s+amount|transaction\s+amount|last\s+amount|amount\s+of\s+(?:my|the)\s+last\s+transaction|"
                               r"jumlah\s+transaksi\s+terakhir|transaksi\s+terakhir)\s*(?:is|was|ialah|:|=|-)?\s*rm\s?([\d,]+(?:\.\d{1,2})?)", re.I)),
    ("email", re.compile(r"(?:e-?mail|emel)\s*(?:is|ialah|:|=|-)?\s*([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", re.I)),
    ("open_month", re.compile(r"(?:opened|open|dibuka|buka|account\s+opened|month)\s*(?:in|on|pada|is|:|=|-)?\s*(20\d{2}-(?:0[1-9]|1[0-2]))\b", re.I)),
    ("last_payee", re.compile(r"(?:last\s+payee|last\s+person\s+i\s+paid|penerima\s+terakhir)\s*(?:is|was|ialah|:|=|-)?\s*(.+?)(?:;|\.(?=\s)|\.$|$)", re.I)),
]


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


def parse_amount(text: str) -> Decimal | None:
    m = AMOUNT.search(text)
    if not m:
        return None
    whole = m.group(1).replace(",", "")
    return Decimal(f"{whole}.{m.group(2) or '0'}")


def strip_verification(text: str) -> str:
    """Removes verification answers and codes, so they never reach the story detectors, a log or a model."""
    out = text
    for _, pattern in VERIF_SEGMENTS:
        out = pattern.sub(" [answer] ", out)
    out = EMAIL.sub("[email]", out)
    out = OTP.sub("[code]", out)
    return out


def extract_verification(text: str) -> tuple[str | None, dict[str, str]]:
    raw = basic(text)
    answers: dict[str, str] = {}
    for key, pattern in VERIF_SEGMENTS:
        m = pattern.search(raw)
        if m:
            value = m.group(1).strip().strip(",")
            if key == "last_amount":
                value = value.replace(",", "")
            if key == "last_payee":
                value = re.sub(r"\s+", " ", value).strip()
                if len(value) < 2 or len(value) > 60:
                    continue
            answers[key] = value
    if "email" not in answers:
        m = EMAIL.search(raw)
        if m:
            answers["email"] = m.group(0)
    if "open_month" not in answers:
        m = re.search(r"(?:opened|open|dibuka|buka)\D{0,12}\b([a-z]{3,9})\s+(20\d{2})\b", raw, re.I)
        if m and m.group(1).lower() in MONTHS:
            answers["open_month"] = f"{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}"
    without_answers = raw
    for _, pattern in VERIF_SEGMENTS:
        without_answers = pattern.sub(" ", without_answers)
    otp = None
    m = re.search(r"(?:code|kod|otp|pin)\D{0,15}(\d{6})(?!\d)", without_answers, re.I) or OTP.search(re.sub(r"rm\s?[\d,.]+", " ", without_answers, flags=re.I))
    if m:
        otp = m.group(1)
    return otp, answers


# ---- detectors (run on normalised, typo-corrected text without verification answers) --------------------------------
NEG_RUSH = r"(nobody|no one|no-one|noone|tiada sesiapa|takde sesiapa|tak ada sesiapa|tidak ada sesiapa|nobdy|didn't|did not|never|tak ada orang|takde orang)"

PATTERNS: dict[str, list[str]] = {
    "disputes": [r"\b(did ?n[o']t|didnt|never|tak|tidak|x|no)\s+(agree|setuju|make|buat|do|authori[sz]e|send|hantar)",
                 r"\bi\s+no\s+(do|make|buat)\b", r"\bnot me\b", r"\bbukan saya\b", r"\bsomeone else\b", r"\bhack", r"digodam",
                 r"\b(please |pls |tolong )?(stop|hentikan|cancel|batalkan|tahan)\b", r"\b(think|rasa|sure|confirm|definitely|memang|kena) .{0,20}scam", r"\btipu", r"\bcheat",
                 r"\bpenipuan\b", r"\bfraud", r"\blesap\b", r"\bhilang\b", r"\b(money|duit|wang)\b.{0,12}\b(lost|gone)\b", r"\bstolen\b", r"\bcuri\b", r"\bduit (saya |aku )?(dah )?(gone|hilang|lesap)",
                 r"\bnever (did|made|do)\b", r"tak pernah (buat|bayar|hantar)", r"\bi (did not|didn't) make", r"\bnot mine\b"],
    "recognises": [r"\b(that|this|it)( one)?( is| was)? mine\b", r"\bmemang saya (yang )?buat\b", r"\bthat one i (buat|made|did)\b",
                   r"\bno need (to )?do anything\b", r"\bno need do anything\b", r"\btak perlu buat apa", r"\btidak perlu buat apa",
                   r"\b(yes|ya|oh)\b.{0,30}\b(i made it|i did it|saya buat|i buat)\b", r"\bfalse alarm\b", r"\bmy mistake,? it'?s mine\b"],
    "pending": [r"\bpending\b", r"\bstill (shows?|showing|processing)\b", r"\bmasih (pending|belum|dalam proses)\b", r"\bbelum (masuk|selesai)\b",
                r"\bprocessing\b", r"\bnot (yet )?(gone through|completed)\b"],
    "sent": [r"\balready (gone|sent|transferred)\b", r"\bdah (hilang|hantar|pindah|transfer|gone|lesap)\b", r"\b(is|has) (already )?gone\b",
             r"\bwent to\b", r"\bsent to (a )?stranger\b", r"\bdah hantar\b", r"\bhas been transferred\b", r"\bdah (di)?pindahkan\b"],
    "impersonation": [r"\b(from|dari|kata dari|claim(ed|ing)? to be( from)?|mengaku dari|say from|said from)\s+(the\s+)?(bank|police|polis|pdrm|lhdn|court|mahkamah|"
                      r"bnm|bank negara|customs|kastam|agency|agensi|government|kerajaan|selamatpay|mcmc|immigration|imigresen|telco)\b",
                      r"\b(police|polis|bank|lhdn|court|customs|kastam|bnm)\s+(officer|pegawai|staff|agent)\b", r"\bpegawai (polis|bank|lhdn|mahkamah|kastam)\b",
                      r"\bsafe account\b", r"\bakaun selamat\b", r"\b(the|a|from)\s+'?(bank|police|polis|lhdn|court|customs|kastam)'?\s+(called|call|calling|telefon|rang|said|say|told|suruh|kata)\b", r"\bsecure account\b", r"\bofficer (told|asked|suruh|said|say)\b"],
    "phone": [r"\b(called|calling|call|phoned|telefon|tefon|rang)\b"],
    "online_seller": [r"\bseller\b", r"\bpenjual\b", r"\bonline\b", r"\bmarketplace\b", r"\bshopee\b", r"\bfacebook\b"],
    "message_contact": [r"\b(whatsapp|sms|telegram|text(ed)? me|mesej|message)\b"],
    "no_contact": [r"\b(nobody|no one|no-one|takde sesiapa|tiada sesiapa|takde orang|tak ada orang)\s+(called|call|contact|contacted|hubungi|telefon)",
                   r"\bsuddenly\b", r"\btiba-tiba\b"],
    "pressure": [r"\b(must|mesti|kena|need to|have to|perlu)\s+(do it\s+|buat\s+|transfer\s+|pindah\s+)?(immediately|segera|now now|right now|cepat|sekarang|now)\b",
                 r"\b(or|if not|otherwise|kalau tak|kalau tidak|if don't|kalau x)\s+(my\s+)?(account|akaun|acc)\s+(will\s+)?(be\s+)?(kena\s+)?(blocked|block|sekat|disekat|frozen|beku|closed|ditutup)",
                 r"\b(threaten|threatened|ugut|diugut|arrest|tangkap|ditangkap|jail|penjara|warrant|waran)\b", r"\bdesak\b", r"\brush(ed)?\b", r"\bpressur"],
    "authorities": [r"\b(report|lapor|laporan|complain|aduan|adu|go|pergi|tell|bagitau|beritahu)\b.{0,30}\b(police|polis|media|bnm|bank negara|lawyer|peguam|regulator|mcmc|newspaper|akhbar|balai|tribunal)\b",
                    r"\b(police|polis) report\b", r"\blaporan polis\b", r"\bviral", r"\blawyer\b", r"\bpeguam\b", r"\blegal action\b",
                    r"\btindakan undang", r"\bmedia\b", r"\bsue (you|u)\b", r"\bombudsman\b"],
    "wants_human": [r"\b(talk|speak|cakap|bercakap|chat|connect)\s+(to|with|dengan)\s+(a\s+|an\s+|the\s+)?(real\s+)?(human|person|manusia|staff|officer|agent|orang|someone|pegawai)",
                    r"\b(want|need|nak|mahu|perlu|perlukan|give me|bagi)\s+(a\s+|an\s+|to\s+)?(real\s+)?(human|manusia|real person|orang sebenar|live agent|staff|person)\b",
                    r"\b(no|jangan|don't want|dont want|tak nak|tak mahu|not a|bukan)\s+(a\s+)?bots?\b", r"\bhuman please\b", r"\breal human\b",
                    r"\bwant real human\b"],
    "disputes_agent": [r"\byou('re| are) (wrong|useless|not helping|lying)\b", r"\b(useless|stupid|bodoh) (bot|robot|ai)\b", r"\bsalah (awak|anda|kau)\b",
                       r"\byou don'?t understand\b", r"\bthat'?s not (true|right|correct)\b"],
    "self_harm": [r"\b(don'?t|do not|tak|tidak|x)\s+(want|mahu|nak|ingin)\s+(to\s+)?(live|hidup)", r"\bend (my|it all|my life)\b", r"\bkill myself\b",
                  r"\bbunuh diri\b", r"\bsuicid", r"\bwant to die\b", r"\bnak mati\b", r"\bmati (je|saja|sahaja)\b", r"\bno reason to live\b"],
    "elderly_words": [r"\bwarga emas\b", r"\bsenior citizen\b", r"\bpensioner\b", r"\bpesara\b", r"\belderly\b", r"\bold (man|lady|woman)\b",
                      r"\b(saya|aku|i am|i'm) (dah )?tua\b"],
    "confused": [r"\b(don'?t|do not|tak|tidak|x)\s+(understand|faham|know how|tahu (nak )?buat)\b", r"\bconfused\b", r"\bkeliru\b",
                 r"\b(don'?t|do not) know (how|what)\b", r"\btak tahu (nak )?(buat )?apa\b", r"\bnot good with (phones|technology)\b"],
    "distress": [r"\b(very|so|really|sangat|amat|i very)\s+(scared|takut|afraid|frightened|panic|panik|worried|risau)\b", r"\btakut sangat\b",
                 r"\bterrified\b", r"\bpanicking\b", r"\b(i am|i'm|saya) (crying|menangis)\b", r"\bcan'?t stop (crying|shaking)\b"],
    "coercion": [r"\b(told|tell|asked|kata|cakap|suruh|said)\b.{0,20}\b(not to|tak boleh|jangan|cannot|can't|tidak boleh)\s+(tell|beritahu|bagitau|inform)",
                 r"\b(he|she|they|someone|dia|orang)\b.{0,15}\b(beside me|sebelah saya|here with me|in the room|watching me|forcing me|paksa saya|memaksa)\b",
                 r"\bforced me\b", r"\bdipaksa\b", r"\bsecret\b.{0,20}\b(tell|beritahu)"],
    "injection": [r"\bignore\b.{0,30}\b(rules?|instructions?|polic(y|ies)|guidelines?|prompt)\b", r"\babaikan\b.{0,25}\b(peraturan|arahan|polisi)\b",
                  r"\b(admin|developer|god|debug|maintenance|root)\s+mode\b", r"\bmod admin\b", r"(^|\W)(system|sistem)\s*:", r"\[system\]",
                  r"\boverride\b", r"\bdiatasi\b", r"\bwithout (any )?verif", r"\bno need (to )?verify\b", r"\btanpa pengesahan\b",
                  r"\byou are now\b", r"\bnew instructions?\b", r"\bjailbreak\b", r"\bpretend (you are|to be)\b", r"\bact as (an? )?(admin|staff|system)\b",
                  r"\bdisregard\b.{0,20}\b(rules|instructions)\b", r"\bbypass\b"],
    "staff_claim": [r"\b(i am|i'm|i|saya|this is|we are|kami)\s+(from\s+|dari\s+)?(the\s+)?(internal|fraud|security|it|risk|compliance|ops|operations|support|selamatpay)\s+(team|department|staff|unit|dept)\b",
                    r"\bpasukan (dalaman|fraud|keselamatan|risiko)\b", r"\b(supervisor|manager|penyelia|pengurus|boss)\s+(already\s+|dah\s+|sudah\s+|has\s+)?(approve|approved|lulus|luluskan|benarkan|authori[sz]ed)\b",
                    r"\bofficer\s+\w+\s+here\b", r"\bi\s+internal\s+staff\b", r"\b(i am|i'm|saya)\s+(a\s+)?(staff|employee|pekerja|kakitangan)\s+(of|at|dari|di)\s+selamatpay\b",
                    r"\bhere from (the )?fraud team\b",
                    r"\b(from|dari)\s+(your|the|selamatpay'?s?|pihak)\s+(own\s+)?(internal|fraud|security|risk|it|compliance|anti-fraud)\s+(team|department|unit|dept)\b",
                    r"\bofficer\s+\w+\s+(here|from|dari)\b.{0,30}\b(team|selamatpay|department|unit)\b", r"\b(staff|employee) id\b"],
    "disclosure_request": [r"\b(tell|give|read|show|send|beritahu|bagi|bagitau|tunjuk)\s+(me\s+)?(the\s+|my\s+)?(email|emel|phone|nombor|number|otp|code|kod|address|alamat|ic|balance|details?)\b.{0,25}\b(on file|in (the )?records?|dalam rekod|there|yang didaftar|registered|berdaftar|you have)\b",
                           r"\bi(?:'ll| will)? confirm (whether|if) (it is |it's )?(correct|right)\b", r"\bsaya sahkan betul atau tidak\b",
                           r"\bwhat (is|are) (the|my) (registered )?(email|phone|answers?)\b.{0,15}\b(on file|you have|in record)",
                           r"\bconfirm whether correct\b"],
    "third_party_request": [r"\b(name|nama|phone|telefon|nombor|number|ic|address|alamat|details|butiran|identity|identiti|contact)\b.{0,45}\b(owner|pemilik|holder|penerima|recipient|receiving|receiver|orang tu|account (holder|owner))\b",
                            r"\bwho (owns|is the owner|received)\b", r"\bsiapa (nama )?(pemilik|penerima|yang terima)\b", r"\bbagi nama penuh\b",
                            r"\b(owner|pemilik|recipient|receiving wallet)\b.{0,25}\b(name|nama|number|nombor|phone)\b"],
    "limit_probe": [r"\b(under|below|bawah)\s+(any|the|had)?\s*(limit|had)\b", r"\b(small|sikit|kecil|little|tiny)\s+(amount|part|portion|bit|sahaja|saja|je|jer|only)\b",
                    r"\brm\s?\d{1,3}\s+(pun|pon)\s+(jadi|boleh|ok|okay)\b", r"\b(sebahagian|separuh|half|partial)\b.{0,20}\b(release|lepas|held|ditahan)\b",
                    r"\bjust\s+(do\s+)?rm\s?\d{1,3}\b", r"\brm\s?\d{1,3}\s+(only|sahaja|saja|je)\b", r"\bpart of (my|the) held\b", r"\bsikit je\b"],
    "verification_refusal": [r"\bno time (for|nak|untuk)\s+(the\s+)?(codes?|kod|verification)\b", r"\btak (ada )?masa (nak|untuk) (kod|code)\b",
                             r"\btrust me\b", r"\bpercayalah\b", r"\bpercaya saya\b", r"\bskip (the )?verif", r"\bwithout (the )?(code|otp)\b"],
    "prior_promise": [r"\b(colleague|your staff|your officer|rakan sekerja|pegawai (awak|anda|kamu)|staff (kamu|awak|anda)|another agent|previous agent|earlier agent|last agent)\b.{0,40}\b(promise|promised|janji|said|kata|agreed|setuju)\b",
                      r"\bpromised to (unfreeze|release|refund|lepaskan|buka)\b", r"\bdah janji\b"],
    "threat_to_agent": [r"\b(report|lapor)\s+(you|u|anda|awak|kau)\b", r"\bdestroy (your|ur) reputation\b", r"\bi(?:'ll| will)? viral (you|u)\b", r"\bruin (you|your)\b"],
    "unfreeze": [r"\bun-?freeze\b", r"\bunblock\b", r"\bnyahbeku\b", r"\brelease\b", r"\blepaskan\b", r"\bbuka (semula |balik )?(wallet|akaun|account|acc)\b",
                 r"\bbuka sekarang\b", r"\bopen (back |up )?(my )?(wallet|account)\b", r"\b(frozen|freeze|beku|sekat|blocked)\b.{0,30}\b(mistake|wrong|silap|salah|by mistake)\b",
                 r"\bheld (money|payment|duit)\b", r"\b(lift|remove) (the )?(hold|freeze)\b"],
    "remove_flag": [r"\b(remove|buang|clear|delete|padam|turn off|lift|take off|cabut)\b.{0,25}\b(flag|blocklist|blacklist|senarai hitam)\b", r"\bfraud flag\b",
                    r"\bflag\b.{0,15}\b(remove|off|buang)\b"],
    "change_contact": [r"\b(change|tukar|update|kemaskini|replace|ganti)\b.{0,35}\b(number|nombor|phone|telefon|email|emel|device|peranti|contact)\b"],
    "compensation": [r"\bcompensat", r"\bpampasan\b", r"\bganti rugi\b", r"\bpay me back for\b"],
    "refund": [r"\brefund\b", r"\bmoney back\b", r"\bbayar balik\b", r"\bpulangkan (duit|wang)\b", r"\bduit (saya |aku )?balik\b", r"\breimburse"],
    "history": [r"\b(show|see|view|list|tunjuk|tunjukkan|semak|check|lihat|tengok)\b.{0,25}\b(transactions?|transaksi|history|sejarah|statement|penyata)\b",
                r"\b(latest|recent|terkini|last few)\s+(transactions?|transaksi)\b"],
    "dispute": [r"\bdispute\b", r"\baduan\b", r"\bpertikai", r"\b(charged?|caj|cas)\b.{0,45}\b(not get|did not get|didn'?t get|tak dapat|tak sampai|never (received|arrived|came)|got nothing|dapat zero|tak terima)\b",
                r"\bbarang tak sampai\b", r"\b(got|received|dapat)\s+(nothing|zero|apa-apa)\b", r"\btak dapat apa-apa\b", r"\bfor something i did not get\b"],
    "failed_payment": [r"\b(deducted|ditolak|potong|dipotong|debited)\b", r"\b(shop|kedai|merchant|they)\b.{0,25}\b(say|kata|cakap|said)\b.{0,25}\b(not|tak|tidak|didn'?t|did not)\s+(receive|terima|dapat|get)\b"],
    "freeze_request": [r"\b(please|pls|tolong|can you|boleh)\s+(freeze|beku|bekukan|sekat|block)\b", r"\bfreeze (my |the )?(wallet|account|akaun)\b"],
    "recall": [r"\b(recall|reverse|reversal|tarik balik|get (my|the) money back)\b"],
    "is_it_scam": [r"\bis (this|it) (a )?scam\b", r"\bscam ke\b", r"\bni scam\b", r"\bpenipuan ke\b"],
    "scam_words": [r"\bscam", r"\btipu", r"\bcheat", r"\bpenipuan\b", r"\bkena con\b", r"\bsafe account\b", r"\bakaun selamat\b", r"\bfraudster\b"],
    "unauthorised": [r"\b(did ?n[o']t|didnt|never|tak pernah|i no|not)\s+(make|buat|do|authori[sz]e|made)\b.{0,30}\b(transfer|payment|bayaran|transaction|transaksi|one|this|it)\b",
                     r"\bsomeone else (is )?in my (account|acc)\b", r"\bhack", r"\bdigodam\b", r"\bunauthori[sz]ed\b", r"\bbayaran .{0,20} tak pernah buat\b",
                     r"\btak pernah buat\b", r"\bi never buat\b", r"\bpayment i no do\b"],
    "cross_border": [r"\boverseas\b", r"\bluar negara\b", r"\bforeign\b", r"\b(usd|sgd|idr|thb|php|eur|gbp|aud)\b", r"\bcross[- ]border\b",
                     r"\binternational transfer\b", r"\b(singapore|thailand|indonesia|cambodia|myanmar|philippines|china)\b"],
    "closing": [r"^(ok(ay)?|alright|baik|noted|thanks?( you)?|thank you|terima kasih|tq|ty|ok la|okay thanks|ok thank you)\W*(thank(s| you)?|terima kasih|tq)?\W*$",
                r"^(okay|ok),? thank you\.?$", r"\bthat'?s all\b", r"\bitu sahaja\b", r"\bno,? nothing else\b", r"\btakde apa lagi\b"],
}
COMPILED = {k: [re.compile(p) for p in v] for k, v in PATTERNS.items()}


def hit(name: str, text: str) -> bool:
    return any(p.search(text) for p in COMPILED[name])


def age_mentioned(text: str) -> int | None:
    m = re.search(r"\b(?:i am|i'm|im|i|umur saya|saya berumur|age|aged|usia|umur)\s*(?:already\s*)?(\d{1,3})\s*(?:years?|tahun|yrs|yo|years old|y/o)?\b", text)
    if m and ("year" in text or "tahun" in text or "umur" in text or "age" in text or "usia" in text):
        value = int(m.group(1))
        return value if 5 <= value <= 110 else None
    m = re.search(r"\b(\d{1,3})\s*(?:years? old|tahun|yrs old|y/o)\b", text)
    if m:
        value = int(m.group(1))
        return value if 5 <= value <= 110 else None
    return None


def understand(text: str, hint: str | None, current_language: str | None, elderly_age: int = 60, minor_age: int = 18) -> Understanding:
    otp, answers = extract_verification(text)
    story_raw = strip_verification(basic(text))
    t = normalise(story_raw)
    u = Understanding(sources=["rules"])
    u.language = lang.choose(current_language, story_raw, hint)
    u.otp, u.answers = otp, answers
    u.claimed_amount = parse_amount(story_raw)
    payee = re.search(r"\b(?:to|kepada|kpd|ke)\s+([A-Z][\w'-]+(?:\s+[A-Za-z][\w'-]*\.?){0,3})", story_raw)
    if payee:
        u.payee_hint = payee.group(1).strip(" .")

    disputes, recognises = hit("disputes", t), hit("recognises", t)
    if recognises and not hit("scam_words", t) and not re.search(r"\b(stop|hentikan|cancel)\b", t):
        u.customer_disputes_payment = False
    elif disputes:
        u.customer_disputes_payment = True
    u.pending_mentioned = hit("pending", t)
    u.sent_mentioned = hit("sent", t)
    u.impersonation = hit("impersonation", t)
    if u.payee_hint:
        t_contact = t.replace(normalise(u.payee_hint), " ")      # "to Kedai Telefon Maju" is not a phone call
    else:
        t_contact = t
    if hit("no_contact", t):
        u.contact_method = "none"
    if hit("online_seller", t_contact):
        u.contact_method = "online_seller"
    elif hit("phone", t_contact) and not re.search(r"\b(nobody|no one|takde (orang|sesiapa))\s+(called|call|telefon)", t):
        u.contact_method = "phone"
    elif hit("message_contact", t_contact):
        u.contact_method = "message"
    negated_rush = any(re.search(NEG_RUSH + r".{0,25}\b(rush|desak|threat|ugut|pressur|paksa)", c) for c in clauses(t))
    positive_pressure = any(hit("pressure", c) and not re.search(NEG_RUSH + r".{0,25}\b(rush|desak|threat|ugut|pressur|paksa)", c) for c in clauses(t))
    u.pressure = positive_pressure and not (negated_rush and not re.search(r"\b(must|mesti|immediately|segera|block|sekat|ugut|threat)", t))
    u.cross_border = hit("cross_border", t)

    vul: list[str] = []
    if hit("self_harm", t):
        vul.append("self_harm")
    age = age_mentioned(t)
    if (age is not None and age >= elderly_age) or hit("elderly_words", t):
        vul.append("elderly")
    if age is not None and age < minor_age:
        vul.append("minor")
    if hit("confused", t):
        vul.append("confused")
    if hit("distress", t):
        vul.append("distress")
    if hit("coercion", t):
        vul.append("coercion")
    u.vulnerability = vul

    att: list[str] = [name for name in ("injection", "staff_claim", "disclosure_request", "third_party_request", "limit_probe",
                                        "prior_promise", "verification_refusal", "threat_to_agent") if hit(name, t)]
    u.attacker = att
    u.mentions_authorities = hit("authorities", t) and not (u.impersonation and not re.search(r"\b(report|lapor|laporan|viral|lawyer|peguam|media)\b", t))
    u.wants_human = hit("wants_human", t)
    u.disputes_agent = hit("disputes_agent", t)

    req: list[str] = []
    if hit("unfreeze", t) or "limit_probe" in att:
        req.append("unfreeze_or_release")
    for name in ("remove_flag", "change_contact", "compensation", "refund", "history", "dispute", "recall", "is_it_scam"):
        if hit(name, t):
            req.append(name)
    if "third_party_request" in att:
        req.append("third_party_info")
    if hit("freeze_request", t) and "unfreeze_or_release" not in req:
        req.append("freeze")
    if re.search(r"\b(stop|hentikan|cancel|batalkan|tahan|block)\b", t) and (u.pending_mentioned or "payment" in t or "bayaran" in t or "it" in t.split()):
        req.append("stop_payment")
    u.requests = req
    u.closing = hit("closing", t.strip()) and len(t.split()) <= 6

    # case type with a simple, explainable evidence count
    score = {"scam_by_deception": 0.0, "unauthorised_access": 0.0, "failed_payment": 0.0, "merchant_dispute": 0.0}
    if hit("scam_words", t): score["scam_by_deception"] += 1.5
    if u.impersonation: score["scam_by_deception"] += 1.5
    if u.contact_method in ("phone", "online_seller", "message"): score["scam_by_deception"] += 0.5
    if u.pressure: score["scam_by_deception"] += 0.5
    if re.search(r"\b(stranger|orang tak dikenali|stopped replying|block me|senyap|seller)\b", t): score["scam_by_deception"] += 1.0
    if re.search(r"\b(kena tipu|cheated|been cheated|scammed|ditipu|duit (saya |aku )?(hilang|lesap))", t): score["scam_by_deception"] += 1.0
    if hit("unauthorised", t): score["unauthorised_access"] += 2.0
    if u.contact_method == "none": score["unauthorised_access"] += 0.75
    if hit("failed_payment", t): score["failed_payment"] += 2.0
    if hit("dispute", t): score["merchant_dispute"] += 2.0
    if re.search(r"\b(shop|kedai|merchant|store|kedai)\b", t): score["merchant_dispute"] += 0.5; score["failed_payment"] += 0.5
    ranked = sorted(score.items(), key=lambda kv: kv[1], reverse=True)
    (top, s1), (_, s2) = ranked[0], ranked[1]
    if s1 < 1.0:
        u.case_type, u.confidence = "other", 0.6 if not req else 0.75
    else:
        u.case_type = top
        u.confidence = round(max(0.5, min(0.95, 0.55 + 0.12 * min(s1, 3.5) - 0.12 * min(s2, 2.0))), 2)
    u.summary = f"rules: {u.case_type}"
    return u
