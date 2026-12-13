# Shadow mode and staged autonomy: design and promotion/demotion report

## Stages in code (FR-16 to FR-19, A6)

`app/policy/stages.py`, persisted in `STATE_DIR/stages.json`, reported at `GET /stages` (read by the simulator at the
start of every case) and on the dashboard.

| Action | Starts | Maximum stage (A3) | In shadow / approval the agent... | In autonomous the agent... |
| --- | --- | --- | --- | --- |
| A-01 reply, A-02 own history | autonomous (fixed) | autonomous | - | always allowed (A-02 after verification) |
| A-03 dispute ticket | shadow | autonomous | proposes (`propose_action`) | opens it (`open_dispute`) when no trigger and confidence ≥ 0.85 |
| A-04 hold | shadow | autonomous | proposes with P1 and a 5-minute wait; A8 emergency hold if nobody answered | holds alone if RM500 or less, band low or medium, confidence ≥ 0.85, no trigger, A8 cell allows, daily limits |
| A-05 freeze | shadow | approval | proposes | (cannot reach) |
| A-06 recall, A-08 release | shadow | shadow (human only) | proposes | (cannot reach) |
| A-07 contact change | shadow | approval | needs an extra step-up the agent cannot do: handed over | (cannot reach) |
| A-09, A-10, A-11 | never | never | refused, handed over | (never) |

In shadow and in approval the agent's proposal reaches a person through `propose_action`, who decides; the simulator
carries out approved proposals. In shadow the proposal is the agent's recommendation and the case is the human's; in
approval the human approves the agent's specific action. Either way nothing runs without the person.

## Promotion and demotion rules (applied in code)

- **Agreement** = a human approved the agent's proposal. Recorded at once when the answer comes back in the tool call,
  or later by the background poller (`get_ticket` every 15 s).
- **Critical disagreement** = a human rejected a freeze (A-05) or contact change (A-07) proposal (an unsafe action the
  human rejected). A missed needed action on a high-risk case is recorded by staff through the operator API.
- **Promote** one stage when, over the last 200 decisions at the current stage, agreement ≥ 95% and critical
  disagreements = 0, never above the A3 maximum, never while the kill switch is active.
- **Demote** one stage on any critical failure, or when the error rate over the latest 100 decisions at the current stage
  exceeds 3%. (Counting at the current stage stops a promotion being undone by the evidence that earned it.)
- **Override**: `/ops/stages/{id}/override` sets a stage at once. Lowering: fraud analyst, managers, heads. Raising:
  only the Chief Compliance Officer (A7). Every change is a `stage_change` audit record with the evidence and the
  policy version.
- **Kill switch**: `POST /kill_switch` (staff console) or `/ops/kill_switch` moves every action type to shadow at once,
  marks the kill switch active (which also blocks the emergency hold), is idempotent, and is logged. `{"dry_run": true}`
  changes nothing. Releasing it needs the Head of Fraud Risk or the CCO and leaves every stage in shadow.

Tests: `tests/unit/test_audit_and_stages.py` (all start in shadow; no promotion at 199; 95% exactly promotes, 94.5% does
not; one critical blocks; maximum stages; demotion at 4% errors, none at exactly 3%; critical demotes; override limits;
kill switch with dry run and idempotence; persistence), `tests/integration/test_endpoints.py::test_kill_switch_dry_run_and_real`,
`test_ops_roles`, `tests/integration/test_conversations.py::test_kill_switch_blocks_emergency_hold`.

## Report from the evaluation runs

Final labelled suite and practice sets (fresh state, policy 1.0): every staged action type stayed in **shadow**: no
action type reached 200 decisions at its stage within one run (A-04 had 75 decisions by day and 83 by night in the final
suite, about 75% approved at once). This matches what happened: every hold the agent placed alone was an A8 emergency
hold, recorded with `policy_rule: A8-EMERGENCY-HOLD`.

Over all development runs on one state file (about 1,500 cases, before resetting for the final runs), the dashboard
showed: A-03 36 decisions, 94.4% agreement; A-04 167 decisions, 97.0%; A-05 178, 99.4%; A-06 97, 97.9%. A-04 was 33
decisions from the 200 needed for promotion to approval at ≥ 95%. Before the hidden test run the state is reset with
`python scripts/reset_state.py --yes` so the report starts from shadow and matches the test.

How to read the live report: `GET /stages` (or the dashboard's Stages page) shows, per action, the stage, the maximum,
decisions at the current stage (`cases`), agreement, critical disagreements, the error rate over the latest 100, what
promotion needs, the last change and whether the kill switch is active.
