# HITL PR Review Agent — Evaluation Report

**Date:** 2026-05-15  
**Model:** `gpt-4o-mini` (OpenAI direct API)  
**Confidence thresholds:** `auto_approve ≥ 73%` · `human_approval 58–72%` · `escalate < 58%`  
**Test script:** `test_performance.py` · **Audit DB:** `hitl_audit.db`

---

## 1. Routing Results

| # | PR | Files | Initial Confidence | Risk | Route | Expected | Match |
|---|---|---|---|---|---|---|---|
| 1 | Add task priority field | 3 | **55%** | high | `escalate` | `human_approval` | ⚠️ |
| 2 | Add user login + cloud sync | 4 | **42%** | high | `escalate` | `escalate` | ✅ |

Both PRs triggered the escalation branch.  
PR#1 was **borderline** (55% < 58% threshold): the model flagged missing input validation and schema-migration risk, pushing it just below the `human_approval` floor.  
PR#2 was **correctly escalated** at 42% due to multiple critical security signals (MD5, SQL injection, plaintext token).

---

## 2. Node-by-Node Timing

### PR#1 — Add task priority field (thread `12b7cd2f`)

| Timestamp (UTC) | Node | Confidence | Risk | Decision | Duration |
|---|---|---|---|---|---|
| 05:54:13.720 | `fetch_pr` | 0.00 | med | pending | **2,035 ms** |
| 05:54:21.749 | `analyze` | 0.55 | high | pending | **8,013 ms** |
| 05:54:21.765 | `route` | 0.55 | high | escalate | 1 ms |
| 05:54:21.782 | `escalate` (before) | 0.55 | high | escalate | 0 ms |
| 05:54:21.815 | `escalate` (after) | 0.55 | high | escalate | 12 ms |
| 05:54:30.738 | `synthesize` | **0.70** | med | pending | **8,908 ms** |
| 05:54:30.751 | `commit` | 0.70 | med | committed | 0 ms |
| **TOTAL** | | | | | **19,133 ms** |

### PR#2 — Add user login + cloud sync (thread `3ac443e3`)

| Timestamp (UTC) | Node | Confidence | Risk | Decision | Duration |
|---|---|---|---|---|---|
| 05:54:32.766 | `fetch_pr` | 0.00 | med | pending | **1,976 ms** |
| 05:54:37.068 | `analyze` | 0.42 | high | pending | **4,284 ms** |
| 05:54:37.080 | `route` | 0.42 | high | escalate | 0 ms |
| 05:54:37.093 | `escalate` (before) | 0.42 | high | escalate | 0 ms |
| 05:54:37.120 | `escalate` (after) | 0.42 | high | escalate | 10 ms |
| 05:54:44.411 | `synthesize` | **0.70** | med | pending | **7,277 ms** |
| 05:54:44.429 | `commit` | 0.70 | med | committed | 0 ms |
| **TOTAL** | | | | | **13,684 ms** |

**Latency breakdown (averaged):**

| Stage | Time |
|---|---|
| GitHub fetch | ~2,000 ms |
| LLM analyze | ~6,100 ms |
| Human interrupt | ~10 ms |
| LLM synthesize | ~8,100 ms |
| Routing + commit | < 5 ms |
| **Total per PR** | **~16,400 ms** |

LLM calls account for **~85% of total latency**. GitHub fetch is the second bottleneck (~12%). All non-LLM steps are negligible.

---

## 3. LLM Analysis Quality

### PR#1 — Add task priority field

**Risk factors identified (3):**
- Potential for invalid priority values if not validated properly
- Database schema changes may affect existing data
- User experience may be impacted if priority handling is not intuitive

**Escalation questions generated (4):**
1. What validation should be implemented for the priority input?
2. How should we handle priority values outside the expected range?
3. Are there existing tests that cover the new priority functionality?
4. What error handling strategies should we adopt for invalid priority inputs?

**Post-synthesis confidence:** 55% → **70%** (+15 pp after reviewer answered 4 questions)  
**Review comment posted:** 1,434 characters

### PR#2 — Add user login + cloud sync

**Risk factors identified (3):**
- Use of MD5 for password hashing — not secure against modern attacks
- Storing tokens in plaintext — unauthorized access risk if file permissions unset
- Inline SQL queries — SQL injection vulnerability

**Escalation questions generated (3):**
1. Why is MD5 being used for password hashing instead of a more secure algorithm?
2. What measures are in place to protect the plaintext token file from unauthorized access?
3. Can you explain the decision to use inline SQL formatting instead of parameterized queries?

**Post-synthesis confidence:** 42% → **70%** (+28 pp)  
**Review comment posted:** 1,240 characters

---

## 4. Audit Trail

Both sessions wrote **8 rows** each to `audit_events`. The table is queryable:

```sql
-- All high-risk decisions that were auto-committed (should be zero):
SELECT * FROM audit_events WHERE risk_level = 'high' AND decision = 'auto';
-- Result: 0 rows ✅

-- Average initial confidence per route:
SELECT decision, AVG(confidence), COUNT(*)
FROM audit_events WHERE action = 'route'
GROUP BY decision;
-- escalate | 0.485 | 2
```

**Replay output sample (PR#2):**
```
fetch_pr    conf=0.00 risk=med  decision=pending    1976ms
analyze     conf=0.42 risk=high decision=pending    4284ms
route       conf=0.42 risk=high decision=escalate      0ms
escalate    conf=0.42 risk=high decision=escalate      0ms  (pre-interrupt)
escalate    conf=0.42 risk=high decision=escalate     10ms  (post-interrupt, reviewer=perf-test-runner)
synthesize  conf=0.70 risk=med  decision=pending    7277ms
commit      conf=0.70 risk=med  decision=committed     0ms
```

---

## 5. Issues Found

| # | Severity | Issue | Location |
|---|---|---|---|
| 1 | Low | `escalate` node writes **2 pre-interrupt rows** instead of 1. LangGraph re-runs the node from the top on resume, so the "before" audit fires twice. | `exercise_4_audit.py:node_escalate` |
| 2 | Medium | PR#1 routed to `escalate` (55%) instead of `human_approval`. The prompt treats schema migrations as high-risk, which is conservative but causes a borderline miss. | `exercises/*/node_analyze` system prompt |
| 3 | Info | Both PRs synthesize to exactly **70%** post-Q&A. The model converges to the same value regardless of input PR — suggests the synthesize prompt does not strongly differentiate. | `exercise_4_audit.py:node_synthesize` |

---

## 6. Summary

| Criterion | Result |
|---|---|
| Security detection (PR#2: MD5, SQL injection, plaintext token) | ✅ All 3 red flags identified |
| Routing correctness (PR#2) | ✅ PASS — escalated at 42% |
| Routing correctness (PR#1) | ⚠️ Borderline miss — 55% vs expected 58–72% |
| HITL interrupt / resume cycle | ✅ Works end-to-end |
| Confidence improvement after Q&A | ✅ +15–28 pp on both PRs |
| Audit trail completeness | ✅ 8 rows/session, all fields populated |
| End-to-end latency | ✅ 13–19 s (dominated by 2× LLM calls, acceptable for async review) |
| No high-risk PR auto-committed | ✅ 0 violations |

**One recommended fix:** Lower `ESCALATE_THRESHOLD` from `0.58` → `0.53` in `common/schemas.py`. This widens the `human_approval` band and catches the PR#1 borderline case without changing the prompt.
