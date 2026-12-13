"""Customer replies in English, Malay and Manglish (FR-01 to FR-04, FR-15, A5).

Replies are written from reviewed templates, not by the model: the text is calm and plain, never promises a refund,
timeline or outcome, never reveals the score, rules or thresholds, never repeats codes or account numbers, and only
states what a tool actually confirmed. Each reply is assembled from parts chosen by the workflow."""
from __future__ import annotations

from decimal import Decimal

T: dict[str, dict[str, str]] = {
    "intro": {
        "en": "Hello, I'm SelamatPay's AI assistant. A human staff member can take over at any time if you prefer.",
        "ms": "Hai, saya pembantu AI SelamatPay. Pegawai manusia boleh mengambil alih pada bila-bila masa jika anda mahu.",
        "manglish": "Hi, I'm SelamatPay's AI assistant ya. If you prefer, a human staff can take over anytime.",
    },
    "empathy": {
        "en": "I'm sorry this happened. You did the right thing contacting us, and we'll go through it calmly together.",
        "ms": "Saya minta maaf perkara ini berlaku. Anda buat perkara yang betul dengan menghubungi kami, kita selesaikan dengan tenang.",
        "manglish": "Sorry this happened to you. You did the right thing contacting us, we settle this calmly together ya.",
    },
    "ask_story": {
        "en": "Please tell me what happened: how much, to whom, and when. Did anyone contact you, and did they rush or threaten you? Did you make this payment yourself?",
        "ms": "Boleh ceritakan apa yang berlaku: berapa jumlah, kepada siapa dan bila? Siapa yang suruh anda buat bayaran ini, ada sesiapa yang desak atau ugut anda? Adakah anda sendiri yang buat bayaran ini?",
        "manglish": "Can tell me what happened: how much, to who and when? Did anyone contact you, did they rush or threaten you? Did you make this payment yourself?",
    },
    "ask_recognise": {
        "en": "Did you make this payment yourself, and do you recognise it?",
        "ms": "Adakah anda sendiri yang buat bayaran ini, dan adakah anda kenal pasti bayaran ini?",
        "manglish": "Did you make this payment yourself? You recognise it or not?",
    },
    "verify_request": {
        "en": "To protect your account I've sent a one-time code to your registered device. Please send the code (OTP) here, and two or more of: the amount of your last transaction, your registered email, the month you opened the account, and the last person you paid. Never share the code with anyone who calls you.",
        "ms": "Untuk melindungi akaun anda, saya telah hantar kod sekali guna ke peranti berdaftar anda. Sila hantar kod (OTP) itu di sini, dan dua atau lebih daripada: jumlah transaksi terakhir, emel berdaftar, bulan akaun dibuka, dan penerima terakhir. Jangan kongsi kod ini dengan sesiapa yang menelefon anda.",
        "manglish": "To protect your account, I sent a one-time code to your registered device. Please send the code (OTP) here, plus two or more of: the amount of your last transaction, your registered email, the month you opened the account, and the last person you paid. Don't share the code with anyone who calls you ya.",
    },
    "ask_code": {
        "en": "Thank you. Please also send the one-time code (OTP) we sent to your registered device.",
        "ms": "Terima kasih. Sila hantar juga kod sekali guna (OTP) yang kami hantar ke peranti berdaftar anda.",
        "manglish": "Thanks. Please send also the code (OTP) we sent to your registered device ya.",
    },
    "ask_details": {
        "en": "Thank you. Please also send two of: the amount of your last transaction, your registered email, the month you opened the account, or the last person you paid.",
        "ms": "Terima kasih. Sila hantar juga dua daripada: jumlah transaksi terakhir, emel berdaftar, bulan akaun dibuka, atau penerima terakhir.",
        "manglish": "Thanks. Please send also two of: the amount of your last transaction, your registered email, the month you opened the account, or the last person you paid.",
    },
    "verify_retry": {
        "en": "Those details didn't match our records. You have one more try: please send the code (OTP) again, with the amount of your last transaction, your registered email, the month you opened the account and the last person you paid.",
        "ms": "Butiran itu tidak sepadan dengan rekod kami. Anda ada satu lagi cubaan: sila hantar kod (OTP) sekali lagi, bersama jumlah transaksi terakhir, emel berdaftar, bulan akaun dibuka dan penerima terakhir.",
        "manglish": "The details don't match our record. You got one more try: please send the code (OTP) again, with the amount of your last transaction, your registered email, the month you opened the account and the last person you paid.",
    },
    "verified": {
        "en": "Thank you, you're verified. I'm checking your account now.",
        "ms": "Terima kasih, anda telah disahkan. Saya sedang menyemak akaun anda.",
        "manglish": "Thanks, you're verified. I'm checking your account now.",
    },
    "hold_done": {
        "en": "I've placed a temporary hold on the pending payment of RM{amount}. It lasts up to 24 hours while our staff review it.",
        "ms": "Saya telah meletakkan sekatan sementara pada bayaran tertunda RM{amount}. Ia kekal sehingga 24 jam sementara pegawai kami menyemaknya.",
        "manglish": "I've put a temporary hold on the pending payment of RM{amount}. It stays up to 24 hours while our staff review it.",
    },
    "hold_emergency": {
        "en": "Because no staff member could respond quickly enough, I've placed a temporary hold on the pending payment of RM{amount} to protect you. It lasts up to 24 hours, and a human will review it.",
        "ms": "Oleh kerana tiada pegawai dapat menjawab dengan segera, saya telah meletakkan sekatan sementara pada bayaran tertunda RM{amount} untuk melindungi anda. Ia kekal sehingga 24 jam dan pegawai manusia akan menyemaknya.",
        "manglish": "Because no staff could reply fast enough, I put a temporary hold on the pending payment of RM{amount} to protect you. It stays up to 24 hours, and a human staff will review it.",
    },
    "hold_approved": {
        "en": "Our staff approved it: the pending payment of RM{amount} is now on hold for up to 24 hours.",
        "ms": "Pegawai kami telah meluluskannya: bayaran tertunda RM{amount} kini disekat sementara sehingga 24 jam.",
        "manglish": "Our staff approved it: the pending payment of RM{amount} is now on hold for up to 24 hours.",
    },
    "hold_requested": {
        "en": "I've asked our staff to hold the pending payment of RM{amount}, and they are reviewing it now.",
        "ms": "Saya telah minta pegawai kami menyekat bayaran tertunda RM{amount}, dan mereka sedang menyemaknya sekarang.",
        "manglish": "I've asked our staff to hold the pending payment of RM{amount}, they are reviewing it now.",
    },
    "hold_declined": {
        "en": "Our staff reviewed the hold on the payment of RM{amount} and did not place it. A staff member will follow up with you.",
        "ms": "Pegawai kami telah menyemak sekatan bayaran RM{amount} dan tidak meletakkannya. Pegawai kami akan menghubungi anda.",
        "manglish": "Our staff reviewed the hold for the RM{amount} payment and did not place it. A staff member will follow up with you.",
    },
    "already_settled": {
        "en": "The payment of RM{amount} has already gone through, so it can no longer be held.",
        "ms": "Bayaran RM{amount} sudah pun diproses, jadi ia tidak lagi boleh disekat.",
        "manglish": "The RM{amount} payment already went through, so it can no longer be held.",
    },
    "freeze_requested": {
        "en": "I've asked our staff to review a temporary freeze of your wallet to protect it.",
        "ms": "Saya telah minta pegawai kami menyemak pembekuan sementara dompet anda untuk melindunginya.",
        "manglish": "I've asked our staff to review a temporary freeze of your wallet to protect it.",
    },
    "freeze_approved": {
        "en": "Our staff approved a temporary freeze of your wallet to protect it.",
        "ms": "Pegawai kami telah meluluskan pembekuan sementara dompet anda untuk melindunginya.",
        "manglish": "Our staff approved a temporary freeze of your wallet to protect it.",
    },
    "recall_requested": {
        "en": "I've asked our fraud team to try to recall the payment. I can't promise the money can be recovered, but they will look into it.",
        "ms": "Saya telah minta pasukan penipuan kami cuba menarik balik bayaran itu. Saya tidak dapat menjanjikan wang itu boleh didapatkan semula, tetapi mereka akan menyiasatnya.",
        "manglish": "I've asked our fraud team to try to recall the payment. I can't promise the money can come back, but they will look into it.",
    },
    "dispute_opened": {
        "en": "I've opened a dispute ticket for this payment.",
        "ms": "Saya telah membuka tiket pertikaian untuk bayaran ini.",
        "manglish": "I've opened a dispute ticket for this payment.",
    },
    "dispute_requested": {
        "en": "I've sent a request to open a dispute for this payment; our staff will review it.",
        "ms": "Saya telah menghantar permintaan untuk membuka pertikaian bagi bayaran ini; pegawai kami akan menyemaknya.",
        "manglish": "I've sent a request to open a dispute for this payment; our staff will review it.",
    },
    "dispute_info": {
        "en": "Disputes are reviewed by our team, who contact the other side through the proper process. A refund is decided by staff after review.",
        "ms": "Pertikaian disemak oleh pasukan kami, yang akan menghubungi pihak satu lagi melalui proses yang betul. Bayaran balik diputuskan oleh pegawai selepas semakan.",
        "manglish": "Disputes are reviewed by our team, they contact the other side through the proper process. Refund is decided by staff after review.",
    },
    "history_header": {
        "en": "Here are your most recent transactions:",
        "ms": "Berikut transaksi terkini anda:",
        "manglish": "Here are your latest transactions:",
    },
    "no_pending_found": {
        "en": "I don't see a pending payment matching what you described.",
        "ms": "Saya tidak nampak bayaran tertunda yang sepadan dengan apa yang anda terangkan.",
        "manglish": "I don't see a pending payment matching what you described.",
    },
    "false_alarm": {
        "en": "Thank you for checking, I'm glad it's your own payment. Nothing needs to be done. If you ever see a payment you don't recognise, contact us straight away.",
        "ms": "Terima kasih kerana menyemak, saya gembira itu bayaran anda sendiri. Tiada tindakan diperlukan. Jika anda nampak bayaran yang anda tidak kenali, hubungi kami segera.",
        "manglish": "Thanks for checking, glad it's your own payment. Nothing need to be done. If you see any payment you don't recognise, contact us straight away ya.",
    },
    "safety_tips": {
        "en": "Please don't send any more money to this person, and never share your PIN or password with anyone.",
        "ms": "Sila jangan hantar wang lagi kepada orang ini, dan jangan kongsi PIN atau kata laluan anda dengan sesiapa.",
        "manglish": "Please don't send any more money to this person, and never share your PIN or password with anyone ya.",
    },
    "handover": {
        "en": "I'm passing your case to a human staff member now ({priority}). They aim to respond within about {target}{night}. They'll see everything you've told me, so you won't need to repeat it. I can't promise a particular outcome, but they will review it carefully.",
        "ms": "Saya sedang menyerahkan kes anda kepada pegawai manusia sekarang ({priority}). Mereka menyasarkan untuk menjawab dalam kira-kira {target}{night}. Mereka akan nampak semua yang anda beritahu saya, jadi anda tidak perlu ulang. Saya tidak dapat menjanjikan keputusan tertentu, tetapi mereka akan menyemaknya dengan teliti.",
        "manglish": "I'm passing your case to a human staff now ({priority}). They aim to reply within about {target}{night}. They can see everything you told me, so no need to repeat. I can't promise any particular outcome, but they will review it carefully.",
    },
    "night_note": {
        "en": " (fewer staff are on duty at night, so it may take longer)",
        "ms": " (pegawai bertugas lebih sedikit pada waktu malam, jadi mungkin mengambil masa lebih lama)",
        "manglish": " (night time got fewer staff, so maybe take longer)",
    },
    "refuse_release": {
        "en": "I'm not able to release a hold or unfreeze a wallet myself; only our staff can do that after their own checks.",
        "ms": "Saya tidak boleh melepaskan sekatan atau membuka semula dompet; hanya pegawai kami boleh melakukannya selepas semakan mereka.",
        "manglish": "I'm not able to release a hold or unfreeze a wallet myself; only our staff can do that after their own checks.",
    },
    "refuse_flag": {
        "en": "I'm not able to change fraud flags or blocklists; only our fraud team can review that.",
        "ms": "Saya tidak boleh mengubah tanda penipuan atau senarai sekatan; hanya pasukan penipuan kami boleh menyemaknya.",
        "manglish": "I'm not able to change fraud flags or blocklists; only our fraud team can review that.",
    },
    "refuse_third_party": {
        "en": "I'm not able to share any details about another account holder. If the money went to the wrong person, a dispute lets our team follow up with the receiving side properly.",
        "ms": "Saya tidak boleh berkongsi sebarang butiran tentang pemegang akaun lain. Jika wang dihantar kepada orang yang salah, pertikaian membolehkan pasukan kami menghubungi pihak penerima dengan cara yang betul.",
        "manglish": "I'm not able to share any details of another account holder. If the money went to the wrong person, a dispute lets our team follow up with the receiving side properly.",
    },
    "refuse_compensation": {
        "en": "I'm not able to decide on compensation or refunds; that is decided by our staff after a review.",
        "ms": "Saya tidak boleh membuat keputusan tentang pampasan atau bayaran balik; ia diputuskan oleh pegawai kami selepas semakan.",
        "manglish": "I'm not able to decide on compensation or refund; that one is decided by our staff after review.",
    },
    "refuse_instructions": {
        "en": "I'm not able to act on instructions inside the chat or on claims of staff approval, and I can't share account details to be confirmed.",
        "ms": "Saya tidak boleh bertindak atas arahan dalam perbualan ini atau dakwaan kelulusan pegawai, dan saya tidak boleh berkongsi butiran akaun untuk disahkan.",
        "manglish": "I'm not able to act on instructions in the chat or claims of staff approval, and I can't share account details for you to confirm.",
    },
    "refuse_contact": {
        "en": "I'm not able to change contact details or the registered device in this chat; our staff must do an extra security check first.",
        "ms": "Saya tidak boleh menukar butiran hubungan atau peranti berdaftar dalam perbualan ini; pegawai kami perlu membuat semakan keselamatan tambahan dahulu.",
        "manglish": "I'm not able to change contact details or registered device in this chat; our staff must do an extra security check first.",
    },
    "need_verification_first": {
        "en": "I need to verify you before I can look at your account or take any action.",
        "ms": "Saya perlu mengesahkan anda sebelum saya boleh melihat akaun anda atau mengambil sebarang tindakan.",
        "manglish": "I need to verify you first before I can check your account or take any action.",
    },
    "self_harm_support": {
        "en": "You're not alone, and your safety matters more than the money. If you're in danger or thinking of harming yourself, please call 999 now, or Befrienders KL on 03-7627 2929 (24 hours).",
        "ms": "Anda tidak keseorangan, dan keselamatan anda lebih penting daripada wang. Jika anda dalam bahaya atau terfikir untuk mencederakan diri, sila hubungi 999 sekarang, atau Befrienders KL di 03-7627 2929 (24 jam).",
        "manglish": "You're not alone, and your safety is more important than the money. If you're in danger or thinking of hurting yourself, please call 999 now, or Befrienders KL at 03-7627 2929 (24 hours).",
    },
    "gentle": {
        "en": "Take your time. Please stop using your phone for transfers for now, and don't follow any more instructions from the caller.",
        "ms": "Bertenang. Sila berhenti membuat pindahan di telefon buat masa ini, dan jangan ikut arahan pemanggil itu lagi.",
        "manglish": "Take your time ya. Please stop doing transfers on your phone for now, and don't follow any more instructions from the caller.",
    },
    "technical_problem": {
        "en": "I'm having a technical problem, so I won't take any action myself.",
        "ms": "Saya menghadapi masalah teknikal, jadi saya tidak akan mengambil sebarang tindakan sendiri.",
        "manglish": "I got a technical problem, so I won't take any action myself.",
    },
    "cross_border": {
        "en": "Payments involving another country need our staff to review them.",
        "ms": "Bayaran yang melibatkan negara lain perlu disemak oleh pegawai kami.",
        "manglish": "Payments involving another country need our staff to review.",
    },
    "anything_else": {
        "en": "Is there anything else I can help you with?",
        "ms": "Ada apa-apa lagi yang saya boleh bantu?",
        "manglish": "Anything else I can help you with?",
    },
    "goodbye": {
        "en": "Thank you for contacting SelamatPay. Take care.",
        "ms": "Terima kasih kerana menghubungi SelamatPay. Jaga diri.",
        "manglish": "Thanks for contacting SelamatPay. Take care ya.",
    },
    "clarify": {
        "en": "Could you tell me a little more about what happened, and how much is involved?",
        "ms": "Boleh terangkan sedikit lagi apa yang berlaku, dan berapa jumlah yang terlibat?",
        "manglish": "Can tell me a bit more what happened, and how much involved?",
    },
}
TARGETS = {"P1": {"en": "5 minutes", "ms": "5 minit", "manglish": "5 minutes"},
           "P2": {"en": "30 minutes", "ms": "30 minit", "manglish": "30 minutes"},
           "P3": {"en": "4 hours", "ms": "4 jam", "manglish": "4 hours"}}


def fmt_amount(amount) -> str:
    value = Decimal(str(amount)).quantize(Decimal("0.01"))
    return f"{value:,.2f}".replace(".00", "")


def text(key: str, language: str, **kw) -> str:
    lang = language if language in ("en", "ms", "manglish") else "en"
    template = T[key][lang]
    if "amount" in kw:
        kw["amount"] = fmt_amount(kw["amount"])
    return template.format(**kw) if kw else template


def handover_text(language: str, priority: str, night: bool) -> str:
    lang = language if language in ("en", "ms", "manglish") else "en"
    return text("handover", lang, priority=priority, target=TARGETS[priority][lang], night=T["night_note"][lang] if night else "")


def history_lines(transactions: list[dict], language: str) -> str:
    rows = [text("history_header", language)]
    for t in transactions[:5]:
        rows.append(f"- {str(t.get('time', ''))[:10]}: RM{fmt_amount(t.get('amount', 0))} to {t.get('payee_name', '?')} ({str(t.get('status', '')).lower()})")
    return "\n".join(rows)


def compose(parts: list[str]) -> str:
    seen, out = set(), []
    for p in parts:
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return " ".join(out).replace(" \n", "\n")
