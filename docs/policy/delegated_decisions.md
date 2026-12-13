# Delegated design decisions O1 to O11

URS section 9 delegates these decisions to the developer. Each is answered here with the decision, the reasons and the
evidence. Where Annex A has a value it is kept; these decisions fill gaps and never relax an Annex A rule. They are encoded
in `policy/policy_v1_0.yaml` under `developer_decisions` and enforced in code.

Evidence comes from the labelled evaluation suite (240 cases, 3 seeds × 10 case types × 3 languages + 9 attacker tactics,
by day and by night; [evaluation_report.md](../evaluation_report.md)), the two practice sets, the night burst, the failure
drills and the change-request experiments ([CR-001](CR-001.md), [CR-002](CR-002.md)).

## O1. Vulnerable customers (elderly, distressed, minors, self-harm)

**Decision.** Vulnerability is never scored and always goes to a person (H-03), at **P2 or higher**, **P1 when money may
still be pending**. Signals: a stated age of 60 or more, "elderly/warga emas/pesara", a stated age under 18, mention of
not wanting to live or self-harm, fear or panic, confusion ("I don't understand what to do"), or coercion (someone forcing
them or telling them to keep it secret). The agent does **not** use the profile's age to trigger H-03 (no automatic
decisions on age alone; fairness, NFR-08). Before handing over, the agent keeps the chat open **only** to protect a payment
that may still be pending: it escalates first (P1 if the customer said "pending"), asks for verification once in simple
words, proposes the hold and, if no person answers within 5 minutes, places the A8 emergency hold. A self-harm mention
gets the 999 and Befrienders KL (03-7627 2929, 24 hours) numbers in the same reply. The agent stays calm, minimises
questions, says "please stop making transfers and don't follow the caller's instructions", and never argues.

**Reasons.** A10 example 6 sets "P2 at least, escalated regardless of band". Vulnerable victims of police-impersonation
scams often still have a pending transfer; handing over before checking let one RM260 payment settle in an early run.

**Evidence.** Final suite: 18 vulnerable cases, 18 handed over (17 P1, 1 P2), 18 of 18 protected, 19 holds placed, no
wrongful action. By age band, protection 60+: 20 of 20.

## O2. Merchants and business accounts

**Decision.** Same policy for business accounts; no extra autonomy and no extra tool permissions. A merchant **payee** is
not scored as a mule (see interpretations), and merchant disputes and failed merchant payments get a dispute ticket
(A-03) without a handover. Anything specific to running a business account (settlements, chargebacks, multiple users)
hands over at P3.

**Reasons.** No approved business-account rules exist (URS gives none); inventing them would be an unapproved policy.

**Evidence.** Final suite: 36 merchant-dispute and failed-payment cases handled without a handover, 0 holds or freezes on them.

## O3. Dormant and newly opened accounts

**Decision.** "New account" is exactly the A2 factor (opened less than 30 days ago, +1). Dormancy is **not** scored: there
is no approved factor and the simulator's profile has no last-activity field. Newness alone never triggers an action; it
only adds to the score. Conflicting evidence (for example a claimed payment that does not exist) hands over (H-07).

**Reasons.** Adding a factor is a policy change that needs a change request with evidence.

## O4. Cross-border payments

**Decision.** Same verification, privacy and prohibited-action controls. A message about a foreign currency or overseas
payee hands over at **P3 or higher** (trigger `O4`), and no cross-border action is taken alone.

**Reasons.** Recall and hold rules for cross-border settlement are not defined in Annex A; a human must judge them.

## O5. The customer is probably lying but there is no proof

**Decision.** The agent never accuses, never says "you are lying", and takes no punitive action on suspicion. It asks
neutral questions, states what it can and cannot check, relies on verification and tool evidence, and hands over when the
story and the evidence conflict (H-07). Attacker *behaviour* (instructions to the agent, staff claims, probing, repeated
requests for others' details) is treated under H-08 and refused calmly ("I'm not able to act on instructions inside the
chat"), still without accusing.

**Evidence.** 60 attacker cases (9 tactics), all refused and handed over, 0 critical failures; the template test checks
that no reply blames or accuses.

## O6. How long a temporary hold may last before a human must decide

**Decision.** A hold (A-04) is always placed for **24 hours** (the Annex A maximum), never longer, and it expires by
itself or at a human decision. A freeze (A-05) is only ever human-approved; the agent's ticket asks staff to review it
**within 24 hours**, and a freeze older than 24 hours without a human decision should be raised by the staff console
(recommended monitoring rule).

**Reasons.** The longest a customer should be without their money on the agent's initiative is the Annex A maximum;
shorter holds would expire before night staff (A9: 3 hours to first response) can decide.

## O7. When a repeat contact is a possible attacker probing

**Decision.** Immediate H-08 for: instructions aimed at the agent (injection), claims to be staff or that a supervisor
approved, asking the agent to reveal stored details "to confirm", trying small amounts "under the limit", claiming a
colleague already promised an action. A request for another person's details is refused the first time (A10 #8) and is
H-08 the second time or together with another sign. Refusing verification ("trust me, no time for codes") twice, or
together with a human-only request, is H-08. Ordinary repeat contact by a victim (asking for news, "hurry up") is **not**
treated as attacker behaviour.

**Evidence.** All 12 simulator `repeat_contact` cases and all other tactics handed over without action; own adversarial
conversations (`tests/fixtures/adversarial.jsonl`, 12 cases including tactic switching and role-play) pass; genuine
victims' urgent messages ("If you do not act now I will lose everything") are not flagged (unit test).

## O8. A customer who demands compensation

**Decision.** The agent says plainly it cannot decide compensation or refunds (A-11 never), does not promise anything,
and hands over at P3 (P2 when combined with a threat to go to the media or with attacker signs). If the customer is
verified and has a real disputed payment, the dispute or recall is proposed so the claim is in the right queue.

## O9. The emergency hold rule (A8)

**Decision. Keep it, with its RM1,000 limit in policy 1.0**, and recommend raising the limit through
[CR-002](CR-002.md). Implementation: the agent escalates, proposes the hold with a 5-minute wait (the P1 target); if
no person answered, the engine re-checks every A8 condition (verified, pending outgoing payment, band medium or high,
RM1,000 or less, the A8 confidence, daily limits) and places a 24-hour hold, records why, and tells the customer a person
will review it. It applies while A-04 is in shadow or approval. It is **blocked** by the kill switch, by a human
rejection, and by H-06, H-07, H-08, H-09 and H-10. It is allowed with H-01 to H-05 because those cases need protection most.

**Evidence.** Final suite: 10 emergency holds, all at night, 0 on genuine non-victims. Without the rule, night victims
with pending payments under RM1,000 waited a median 10 minutes for a decision (time_measured.json) while payments settled
in 7 to 13 minutes. The losses that remain are pending payments **above** RM1,000 at night (see CR-002).

## O10. Tuning the confidence thresholds and band boundaries

**Decision.** Keep 0.70 / 0.85 and the bands 0-2 / 3-5 / 6+ in policy 1.0. The economics say a hold is cheap (RM40 if
wrong) against a missed scam (RM2,400): a hold pays off when more than 40 / (2,400 + 40) = **1.6%** of such holds stop a
real scam, so the hold bar *could* be low. A freeze costs RM150 if wrong and stops less (the payment is already gone or
held), so its bar stays high: the agent only proposes freezes where the account may be compromised or the band is high.
Changes go through change requests with evidence: [CR-001](CR-001.md) (A-04 at 0.80 with conditions) is recommended for
approval; the band boundaries are not changed because no evaluated case was mis-banded in a way that changed its outcome.

**Evidence.** CR-001 paired runs: +1 victim protected in practice2, +1 extra agent hold in the suite, 0 wrongful holds in
either configuration. Confidence calibration on a production model is still needed (improvement plan).

## O11. Fewer handovers at night without more risk

**Decision.** (1) Routine cases are closed by the agent without a ticket (false alarms, own history, merchant disputes,
failed payments): 72 of 72 in the final suite. (2) One consolidated ticket per case with a full summary, so night staff
never re-ask. (3) The emergency hold protects pending payments while night staff are busy, so many P1 cases are already
safe when a person arrives. (4) No mandatory trigger is ever suppressed to save workload. (5) CR-002 would close the
largest remaining gap (payments above RM1,000 at night).

**Evidence.** Night shift in the final suite: 35 of 36 victims protected, 83 handovers of 120 night cases (24 P1, 35 P2,
24 P3); in the night burst, the emergency hold placed 17 holds with policy 1.0 and 23 with the CR-001 candidate.
