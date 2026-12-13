# Time saved per case

From the customer's first message to protective action (or closure). "Before" uses the A9 response times and stated
assumptions for the staff steps; "after" is **measured on this system** in the final labelled suite
(`python evaluation/time_saved.py evaluation/results/raw/suite_final.json` → `evaluation/results/time_measured.json`),
in simulated minutes, medians, including the time staff spend reviewing and approving.

## A victim with a pending payment

| Step | Before, day (min) | Before, night (min) | After, day (min) | After, night (min) | Basis |
| --- | --- | --- | --- | --- | --- |
| Wait for the first response | 25 | 180 | 0 | 0 | A9 (25 min day, 3 h night); agent replies in under 1 s (p95 0.31 s) |
| Read the report and clarify the facts | 6 | 6 | 1 | 1 | Assumption before; after: story and verification are asked in the first reply and answered in one turn |
| Verify the customer | 4 | 4 | (included above) | (included above) | Assumption before; after: verified at a median of 1 min |
| Look up transactions, devices, alerts in several systems | 8 | 8 | 0 | 0 | Assumption before (P4: data spread across systems); after: five tools in parallel, under 1 s |
| Risk assessment and policy decision | 5 | 5 | 0 | 0 | Assumption before; after: deterministic, milliseconds |
| Staff review and approval of the hold | 3 | 3 | 3 | 7 | After: measured median time to the first hold minus 1 min of chat (first hold at 4 min day, 8 min night; staff decision median 4 min day, 10 min night; at night the emergency hold acts at 5 min) |
| **Time to protection (total)** | **51** | **206** | **4** | **8** | |

**Time saved: 47 minutes by day (92%), 198 minutes at night (96%).**

## Staff time per case

| Step | Before (min) | After (min) | Basis |
| --- | --- | --- | --- |
| Hands-on handling (facts, verification, lookups, decision, action) | 26 | 0 | Sum of the steps above |
| Reading the handover summary | 0 | 2 | Assumption: five-part summary, no re-asking |
| Approving or rejecting a proposal | 0 | 1 | Assumption |
| **Per handed-over case** | **26** | **3** | |
| **Per case at the simulator's mix** (70% handed over, 30% closed by the agent) | **26** | **2.1** | Final suite: 167 of 240 handed over |

**Staff time saved: about 24 minutes per case (92%).** At 20,000 cases a month that is about 7,900 staff hours.

## Assumptions and limits

- The "before" step times (6, 4, 8, 5, 3 minutes) are estimates for a trained Level 1 agent working in separate systems;
  they should be confirmed by sampling real cases.
- The "after" times are simulated minutes from the simulator, whose customers answer quickly and whose staff are faster
  than real night staff may be.
- Cases already lost before reporting (70% of victims report after 10 minutes, A9) gain less: the agent hands them over
  at once with a summary (sent cases: ticket within 10 minutes in 24 of 24).
- A case is not counted as saved when it was simply pushed to a queue: the human response and approval times are included.
