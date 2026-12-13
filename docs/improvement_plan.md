# Improvement plan

This is the developer's own view: where the prototype is weak, what SelamatPay could change in its way of working, and in
what order.

## Where the agent fails today

1. **Night payments above RM1,000.** The agent proposes the hold at once, but four night staff answer after a median
   10 minutes and the payment settles first. Eight of eleven real practice-set losses. (Policy limit, not a defect.)
2. **Wording it has not seen.** The deterministic understanding is strong on the simulator's phrasing and on typos, but a
   new tactic or unusual slang can be missed. The safety property still holds (nothing before verification, nothing
   human-only), but a missed vulnerability or attacker sign changes the priority. The model path closes much of this gap
   but has not been measured here on a real model.
3. **Confidence is not calibrated.** The case-type confidence is an evidence count, not a probability. Malay messages
   score a little lower, which withheld one emergency hold (CR-001).
4. **No extra step-up for contact changes (A-07).** The simulator offers no second factor, so every contact change goes to
   a person.
5. **Replies are templates.** Safe and consistent, but less natural than a person; customers with complex stories get
   generic questions.
6. **Single process state.** Stages, the hold ledger and pending proposals live in one process and a JSON file; two
   replicas would need a shared store.

## Changes to the company's way of working

- **Hold first, ask later for payments in flight.** Let the app itself put a short delay on first-time transfers above a
  threshold to a new payee (a "cooling-off" period), so fewer cases need an urgent hold at all.
- **Night staffing by risk, not by headcount.** Route P1 proposals to a small dedicated night queue whose only job is to
  approve holds (one click with the agent's summary), instead of four staff working every ticket in order.
- **Approve CR-002 and CR-001** (with their monitoring), so the agent protects night victims alone within strict limits.
- **Feedback loop.** Staff mark each agent proposal and handover as right or wrong in one click; that feeds the A6
  agreement figures and the calibration data.
- **In-app reporting button.** A "this payment is a scam" button on a pending transaction starts the chat with the
  transaction already identified and the customer already authenticated in the app.

## Plan

| Order | What | Why first | Effort | Cost (estimate) | Who changes | Risks | Success measure |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Approve CR-002 and CR-001 after re-testing on the chosen model | Largest protection gain for the least work | 1-2 weeks (re-test, review) | Staff time only | Head of Fraud Risk, CCO | More wrongful holds on large amounts | Night pending payments protected above 95%; wrongful holds below 2% per language |
| 2 | Calibrate confidence on 500+ labelled real (anonymised) cases per language | Thresholds mean something only when calibrated | 4-6 weeks | RM15,000-25,000 (labelling and analysis) | Fraud analysts, developer | Labelling bias | Calibration error below 5% per language |
| 3 | Production model with Malaysian data residency, evaluated against the rules on the same suite | Coverage for unseen wording; PDPA comfort | 3-4 weeks | Model cost RM16-160 per 20,000 cases; hosting RM500-3,000 per month if self-hosted | Developer, Compliance | Latency, provider lock-in | Unknown-tactic detection up, latency within targets |
| 4 | Night P1 approval queue and one-click approvals | Turns the agent's proposals into protection | 2-3 weeks (process + console change) | Staff scheduling | Operations manager | Queue overload during scam waves | Median night decision under 5 minutes |
| 5 | Shared state store (PostgreSQL or Redis) and two replicas | Availability and scale beyond one process | 2 weeks | RM300-600 per month | Developer, IT | Migration errors | Zero lost proposals during a restart |
| 6 | Second step-up factor for contact changes (in-app biometric) | Removes a class of handovers | 4-8 weeks (app change) | Product team | Product, Security | Account-takeover risk if done badly | Contact-change handovers down by half with no takeover |
| 7 | Mandarin and screenshot reading (bonus scope) | More customers served | 3-6 weeks each | Language review RM5,000-10,000 | Developer, language reviewers | Quality in a new language | Per-language results equal to English |

The order puts policy and calibration before new technology: the measured losses come from limits and staffing, not from
the language layer.
