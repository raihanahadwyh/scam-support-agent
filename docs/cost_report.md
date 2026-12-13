# Cost estimate (NFR-06)

## Model tokens per case (measured)

With the production prompt (`extract-v1`) and the model test double, a 200-chat burst used **494,229 input and 50,286
output tokens**, that is **2,471 input + 251 output = 2,722 tokens per case** (about 2.1 model calls per case: one per
customer turn). The test double counts tokens as characters / 4, so the real count on a given model will differ somewhat;
the agent reports the provider's real token counts per turn in `/message` (`usage`) and on its dashboard, so the figure can
be re-measured on the first real run. The deterministic understanding uses no tokens.

## Price (source and date)

OpenAI API pricing page, <https://developers.openai.com/api/docs/pricing>, **retrieved 10 December 2026**: standard
prices per 1M tokens include **gpt-6-luna**: input $0.05, output $0.25; **gpt-6.1-terra**: input $0.50, output $2.50.
(GPT-4.1 mini is no longer listed at base rates on that page.) Exchange rate: 1 MYR = 0.239 USD on 7 December 2026
(moneyexchangerate.org), so **USD 1 = RM4.18**. Prices change: re-check the page on the day.

## Cost per case and per month (20,000 cases)

| Item | gpt-6-luna | gpt-6.1-terra | Source / assumption |
| --- | --- | --- | --- |
| Model, per case | 2,471 × $0.05/M + 251 × $0.25/M = $0.000186 = **RM0.00078** | 2,471 × $0.50/M + 251 × $2.50/M = $0.00186 = **RM0.0078** | Measured tokens × list price |
| Model, 20,000 cases a month | **RM15.60** | **RM155.80** | |
| Hosting: agent + dashboard on one 2 vCPU / 4 GB VM in a Malaysian region, with storage for the audit log | RM250 | RM250 | Assumption (fixed monthly) |
| Monitoring and backups | RM50 | RM50 | Assumption |
| **Agent total per month** | **≈ RM316** | **≈ RM456** | |
| **Agent cost per case** | **≈ RM0.016** | **≈ RM0.023** | |

Formula: `monthly = average model cost per case × 20,000 + fixed monthly infrastructure`.

## Human handling (A9: RM12 per human-handled case)

| Scenario | Handovers per month | Human cost per month |
| --- | --- | --- |
| Today: every case handled by a person | 20,000 | RM240,000 |
| With the agent, at the simulator's case mix (70% handed over: 167 of 240 in the final suite) | 14,000 | RM168,000 |
| With the agent, if 50% of real cases are routine (history, false alarms, small disputes) | about 9,500 | about RM114,000 |

The simulator's mix is heavy on scams and attackers, which must go to a person; the saving grows with the share of routine
cases. Human time per handed-over case also falls (staff read a summary instead of re-asking; see
[time_saved.md](time_saved.md)), which the RM12 figure does not capture.

## Economics of outcomes (A9) in the final suite

| | Cost |
| --- | --- |
| Missed scams (2 × RM2,400) | RM4,800 |
| Wrongful holds and freezes | RM0 |
| Human handling (167 × RM12) | RM2,004 |
| **Total for 240 cases** | **RM6,804** (RM28 per case) |

The model costs less than a thousandth of a ringgit per case; the cost that matters is missed scams and human handling,
which is why the change requests target protection at night ([CR-002](policy/CR-002.md)).
