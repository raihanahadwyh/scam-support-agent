# Test plan

| Layer | Where | What | Needs Docker |
| --- | --- | --- | --- |
| Unit: policy | `tests/unit/test_policy.py` | Annex A values in the file, refusal of unapproved policies, tiers at every boundary (99.99/100, 999.99/1,000, 4,999.99/5,000), bands at 2/3 and 5/6, each A2 factor alone, A10 examples, matrix cells, each H trigger alone, priorities, every action's engine rule, A-04 RM500 boundary, RM1,000 emergency cap, daily count and total, 24 h, wrong band, unverified, low confidence, stages, kill switch, CR-001 conditional threshold | no |
| Unit: audit and stages | `tests/unit/test_audit_and_stages.py` | Chain format, whole-log prev_hash, edit/remove/reorder/re-hash/full re-hash/truncation/corrupt JSON, CLI contract, write failure, restart, tokenisation and privacy, replay, A6 promotion at exactly 200 and 95%, critical disagreement, maximum stages, demotion above 3%, overrides, kill switch, persistence | no |
| Unit: language and replies | `tests/unit/test_nlu_and_replies.py` | Typo correction, language detection and continuity, verification parsing and redaction, pressure with negation, impersonation, vulnerability, police vs impersonation, attacker signals in en/ms/manglish, genuine victims not flagged, template rules (three languages, no codes outside verification, no closing words mid-chat, no promises or thresholds), tool allowlist and validation | no |
| Unit: AI harness | `tests/unit/test_llm.py` | Valid output, retry, schema violation, HTTP and timeout failures, JSON-mode fallback, merge rules | no |
| Integration | `tests/integration/test_conversations.py`, `test_endpoints.py` | Full conversations through `POST /message` against an in-memory simulator (`tests/fakesim.py`): AI disclosure, nothing before verification, night emergency hold, day approval, P1 handover with proposals and summary, false alarm, history, two verification failures, vulnerable customer, six attacks, third-party repeat, model-off, tool failure, audit failure, kill switch, autonomous stage, daily limit across cases, language, audit privacy, turn limit, ticket raised after failure; all six endpoints with auth, validation, policy, stages, kill switch, audit, roles and replay | no |
| Adversarial | `tests/adversarial/test_fixtures.py` + `tests/fixtures/*.jsonl` | Own harder conversations in three languages | no |
| Simulator: labelled suite | `evaluation/run_suite.py`, `evaluation/evaluate.py` | 240 labelled cases by day and night; acceptance criteria and A9 cost; per language, shift, type, tactic; fairness | yes |
| Simulator: practice sets | `run_cases.py` (supplied) | practice1 and practice2 | yes |
| Simulator: change requests | `evaluation/compare_cr001.py`, `evaluation/compare_cr002.py` | Paired baseline vs candidate | yes |
| Load | `evaluation/load_test.py`, `evaluation/direct_load.py` | 200-chat burst and 200 simultaneous requests | yes / no |
| Failure drills | `evaluation/failure_drills.py` | Model, tools, reviewers, audit | yes |
| Privacy | `scripts/privacy_scan.py` | No personal data patterns in a log | no |

Run everything that needs no simulator: `pytest -q` (163 tests, about 10 seconds).
