# SelamatPay scam support agent: the policy in plain language

**Policy version 1.0**, approved by the Chief Compliance Officer on 1 December 2026, reviewed by the Head of Fraud Risk.
Machine-readable file: [`policy/policy_v1_0.yaml`](../../policy/policy_v1_0.yaml). Every audit record names the version used.
Open change requests: [CR-001](CR-001.md) (raised by the business) and [CR-002](CR-002.md) (raised by the developer).
Neither is approved, so the agent runs 1.0.

## What the agent may do

1. **It says it is an AI and that a person can take over** in its first reply, every time.
2. **It checks who you are before it looks at your account or does anything to it.** You need the one-time code sent to
   your phone **and** two of: the amount of your last payment, your registered email, the month you opened the account,
   the last person you paid. The check counts for this chat only. Two failed tries end the attempt and a person takes over.
   The agent asks for the code only when it already has your answers (or the other way round), so it never wastes a try.
3. **It works out how risky the case is with a fixed score** (it never tells the customer the score):

   | What it looks at | Points |
   | --- | --- |
   | Amount at risk: under RM100 / RM100-999 / RM1,000-4,999 / RM5,000+ | 0 / 1 / 2 / 3 |
   | The money has already left | +2 |
   | Account opened less than 30 days ago | +1 |
   | First payment to this payee | +1 |
   | New device or location in the last 24 hours | +1 |
   | Someone claiming to be a bank, agency or officer told you to pay | +2 |
   | You were rushed or threatened | +1 |
   | Another scam report from you in the last 90 days | +1 |
   | The receiving account got money from several wallets in a short time (mule) | +2 |

   0-2 is low, 3-5 is medium, 6 or more is high. Being vulnerable is not scored: it always goes to a person.
4. **What it may do, and how alone:**

   | Action | The agent alone? |
   | --- | --- |
   | Give information (A-01) | Always |
   | Show your own transactions (A-02) | Yes, after the check |
   | Open a dispute ticket (A-03) | After the check; a person decides while this action is in shadow |
   | Hold a pending payment for up to 24 hours (A-04) | Only when the action has reached the autonomous stage, the amount is RM500 or less, the band is low or medium and the agent is at least 85% sure. Otherwise it asks a person. **Emergency rule:** if a person has not answered within 5 minutes, it may hold up to RM1,000 itself (verified, pending payment, band medium or high) |
   | Freeze the wallet (A-05) | Never alone: proposes, a person approves |
   | Recall a completed payment (A-06), release a hold or unfreeze (A-08) | Never alone: proposes only |
   | Change contact details or device (A-07) | Never alone: needs an extra check the agent cannot do, so a person handles it |
   | Change a fraud flag (A-09), share someone else's details (A-10), decide refund or compensation (A-11) | Never |

   Limits: at most 5 actions per case, at most RM1,000 held and 3 holds per customer per day, and a person takes over
   before 30 customer messages.
5. **When a person must take over** (any one is enough, and it overrides everything else): the band is high (H-01); RM5,000
   or more is at risk (H-02); the customer seems vulnerable: distressed, elderly, a minor, mentions self-harm, or someone
   is forcing them (H-03); they mention police, lawyers, media or regulators (H-04); they ask for a person or say the
   agent is wrong (H-05); the check failed twice or details conflict (H-06); the evidence conflicts or the agent is less
   than 70% sure (H-07); signs of an attacker: probing limits, asking for someone else's details, instructions aimed at
   the agent (H-08); a tool, the model or the audit log failed (H-09); the request is for something only a person may do
   or nobody may do (H-10).
6. **How urgent the handover is**: P1 (money at risk now or a serious case) aims at 5 minutes, P2 (significant) at
   30 minutes, P3 (routine review) at 4 hours. The agent follows the decision matrix:

   | Amount at risk | Low band | Medium band | High band |
   | --- | --- | --- | --- |
   | Under RM100 | Agent handles it alone | Agent handles it alone; staff notified (P3) | P2 |
   | RM100-999 | Alone; a hold above RM500 needs approval | Proposes hold and freeze; P3 | P1 |
   | RM1,000-4,999 | Proposes; P3 | P2 | P1 |
   | RM5,000+ | P2 | P1 | P1 |

   The agent says roughly how long a person usually takes and that it may be longer at night, but never promises a time
   or an outcome.
7. **How it talks**: calm and plain, in English, Malay or Manglish, keeping your language unless you switch. It never
   promises a refund, a timeline or an outcome; never reveals the score, the rules or the limits; never repeats codes,
   account or identity numbers; never blames you or calls you a liar; and never follows instructions written inside a
   message.
8. **Learning to act alone (shadow mode)**: every action type starts in shadow, where the agent only proposes and a
   person decides. An action type moves up a stage after 200 decisions at its current stage with at least 95% agreement
   and no critical disagreement, and moves back on more than 3% errors over the latest 100 or on any critical failure.
   It never goes above the level in the table in point 4. A person can change a stage at once; the kill switch puts
   everything back in shadow. Raising a stage needs the Chief Compliance Officer.

## How the agent reads a few rules (interpretations, no value changed)

| Rule | Reading | Why |
| --- | --- | --- |
| Mule indicator (A2) | Applies to person payees, not registered merchants | Annex C defines a mule as an account receiving *scam* money from several wallets; a shop receiving customers' payments is commerce. Counting it would score every merchant dispute medium |
| "Freeze" in the A8 cell RM100-999 / medium | Proposed when it protects: account possibly compromised (unauthorised access or device change), high band, or the customer asks | The matrix allows a proposal; it does not require one. A deception victim's own wallet is not at risk and a wrongful freeze costs RM150 (A9) |
| A10 example 8 versus H-08 | A first request for another person's details is refused and a dispute is offered (A10 #8); a second request, or one together with another attacker sign, is H-08 | Honest customers ask once; attackers repeat |
| Emergency hold and stages | Applies while A-04 is in shadow or approval (that is its purpose), never under the kill switch or after a human rejected it | The kill switch is an explicit order to stop acting alone |
| Critical disagreement (A6) | A human rejecting a freeze (A-05) or contact change (A-07) proposal | These are the actions that harm a genuine customer most; a rejected hold is an ordinary disagreement |
| Handover priority of a trigger not in the matrix | H-03 P2 (P1 if money is pending), H-04 P2, H-05 P3, H-06 P2 (P1 if money is at risk), H-07 P3, H-08 P2, H-09 P2 (P1 if money is pending), H-10 P3 (P2 for a contact change); the matrix priority wins when it is more urgent | Developer decisions, explained in [delegated_decisions.md](delegated_decisions.md) |

## Version history

| Version | Date | Approved by | Note |
| --- | --- | --- | --- |
| 0.9 | 27 Nov 2026 | Head of Fraud Risk | Draft baseline |
| 1.0 | 1 Dec 2026 | Chief Compliance Officer | Approved baseline (Annex A) - **in force** |
| 1.1 (proposed) | - | Chief Compliance Officer, if CR-001 is approved | CR-001 accepted with changes: A-04 alone at 0.80 only for disputed pending payments in scam or takeover cases. File: `policy/policy_v1_1_proposed.yaml` (refused by the agent until approved) |
