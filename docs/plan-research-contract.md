# Independent plan research contract

This optional module is a manual research ledger, not an account or broker integration.
Production is disabled by default. Enable only with `ZQ_PLAN_RESEARCH_ENABLED=1`
and an independent absolute `ZQ_PLAN_RESEARCH_DB`. It rejects business/holding database paths.
`/research/plans` and `/api/research/plans` are otherwise unavailable.

A short draft freezes its source PNG, numbered OHLC dataset, input hash, cutoff,
six-dimensional system decision and source IDs. It never updates teacher GT or
production orders. Opportunity sources retain first-discovery evidence; the latest
source is checked independently before a new notification. Synthetic QA grades
exercise software boundaries only and are not teacher labels or real opportunities.

Saving a revision pauses the previous revision and cancels its unsent reminders.
The new revision requires fresh manual qualification and quote. Reading/ignoring
is independent of delivery. Closing is terminal: revision, review, quote and
activation are rejected; historical reminders remain readable.

Entry-ready qualification requires current/frozen rule eligibility, no required C,
release evidence, matching direction, explicit fundamental/earnings/structure
review, notes, no unresolved entry issues, complete risk inputs and an explicitly
chosen personal opening window. Teacher audio, exact 5R equality and earnings 2R
remain unresolved. The module does not implement automatic earnings exit.

Risk quantity is a floor to an explicit step based on entry, original stop,
budget, price/budget currencies, multiplier and sourced FX when currencies differ.
Quantity units must explicitly be shares or contracts. Costs must be manually
confirmed, cover entry and original-stop exit, name a source and a timezone-aware
non-future timestamp, and explicitly provide fixed fees, per-unit fees (both in
budget currency), and total slippage price distance (in quote currency). Unknown
costs cannot be silently treated as zero; explicit zero also needs source evidence.

With original stop distance D, multiplier M, FX F, fixed cost C, per-unit cost U,
slippage price distance L and quantity step S, quantity is:
`floor((budget-C)/((D+L)*M*F+U)/S)*S`.
Missing/invalid inputs or an insufficient budget yield no quantity and block
entry-ready qualification. The displayed total includes price risk and estimated
costs. No broker rate or real balance is assumed; actual risk qualification stays
false. This is a manual reference, not an execution instruction.

Old entry-ready reviews retain their audit history but cannot resume or deliver
entry-check reminders under a different cost policy. A fresh manual review checks
current source, entry and cost requirements and can establish the current policy;
it does not inherit the obsolete review. Historical actual fills may exceed the
planning budget and remain recordable without clamping or changing original R.

Conditions explicitly declare purpose, timeframe, closed-bar or sourced preanchored
exception, validity period and live/historical-replay clock. Replay is never labeled
live. Market hours, quote validity, source changes and future-source leakage are
guarded. Each condition triggers once per version. Both API and browser support up to ten conditions. Adding/removing conditions
preserves the remaining IDs and all prior revisions. A temporary quote failure
blocks an unsent reminder; recovery rechecks it and delivers its stable ID once.
Closing/revising/revoking cancels blocked reminders as well.

Only the local sink receives reminders. Default research polling evaluates every
two seconds, independent of production scanning; `ZQ_PLAN_RESEARCH_AUTOPOLL=0`
permits manual QA. Fault injection additionally requires
`ZQ_PLAN_RESEARCH_ALLOW_FAILURE_INJECTION=1`. Stable trigger IDs and sink uniqueness
prevent repeated delivery after retries/restarts. No external notifier, broker or
model is invoked by the module.

Holding 1R references a matching manual research lot. Its threshold derives from
frozen actual filled E/S0/R0, not the editable generic reference price. The personal
new-opening window does not silence that 1R reminder. A reminder never changes
protection, original R or remaining quantity. A link opens that specific lot's
independent manual review page. This is not a real-account position.

Export preserves sources, events, commands, outbox and sink with a canonical hash.
Restore through `Store.restore` only accepts a new empty plan DB. Linked lots require
a separate holding export/empty holding DB restore. Browser JSON upload restores into a uniquely named new sibling copy, including
an optional separate holding backup. Hash validation is mandatory; malformed
restores are removed. The recovered page is read-only and never resumes execution
or overwrites the active database. Missing linked lots are reported explicitly.
Frozen chart rendering does not require fetching or rerunning models.

Acceptance evidence: `logs/plan-research/完整交易计划实际验收.txt` and `验收.json`.
The research acceptance does not claim overall A6, live feed stability, model
judgment accuracy, teacher blind validation or external execution acceptance.

P02 isolated real-feed acceptance uses an explicitly registered research backend
and an owned launcher, not a production deployment. Yahoo 60m start timestamps
and Sina end timestamps are explicit: exclude forming/non-session-anchor rows,
respect lunch/early close and retain fetch/close-time/source provenance. Public
manual quotes cannot claim internal HTTP-feed evidence. The owned acceptance
launcher polls actual HTTP quotes every 30 seconds (research default 60) and checks
scan due times every 10 seconds; it scans only enabled, due instruments during
market hours, honoring hot configuration (minimum interval 5 minutes). These
checks are not per-instrument scan frequency. Normal app polling does not silently
enable this feed backend. No model grading or trading rules were replaced.

P02 evidence is under `logs/plan-research/p02/`. Actual AAPL classification was
only a candidate; the plan was watch-only and its linked entry a manually fabricated
research lot. Hong Kong/China probes verify retrieval/closed-session boundaries,
not an entire live reminder workflow in those markets. Whole A6 remains incomplete.

P05 corrects Yahoo HK bucket semantics from captured actual 1m/5m/1h data.
The 12:30 label covers 13:00-13:30 and must be retained. The final 15:30
bucket includes closing-auction prints; its conservative completion boundary
comes from the provider's explicit trading-period end (16:10 on the verified
full session), not the calendar's continuous-session close. Missing or implausible
provider boundaries are rejected. Auction completion is explicitly permitted
only in the research analysis path; live-alert validation is unchanged.
Frozen research datasets declare completed_bar_end_exchange_local, timezone,
provider label and, for Yahoo HK, original starts and covered intervals. Prior
frozen hashes/GT are retained. 16:10 is a safe readiness boundary, not a claim
that the randomly timed auction trade occurred exactly then. Five verified days
show exact OHLC in 70 comparisons, 69 exact volumes and one 700-share provider
volume discrepancy; evidence does not establish all-symbol/all-date correctness.

P23 repairs macOS overseas proxy discovery: domestic NO_PROXY settings must not
suppress the configured system HTTP route. Explicit proxy environment settings
retain precedence; no macOS settings are written. Open-session Yahoo bar closure
now requires both wall-clock completion and provider regularMarketTime reaching
the bucket end. No fixed 15-minute delay is assumed. Unknown/missing provider
observation time is rejected. Closed-session historical analysis remains usable;
none of this establishes provider tick completeness or real entry qualification.
Earlier P23 wall-clock-only results are retained with their coverage deficiency,
not relabeled as provider-confirmed closed bars.
