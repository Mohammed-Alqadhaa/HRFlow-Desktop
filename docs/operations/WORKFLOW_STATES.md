# HRFlow Operations — workflow states

## Case states

| State | Meaning | Resolved? |
|---|---|---|
| Open | Found by the checks; no decision yet | no |
| Under review | Someone asked for (further) review | no |
| Correction proposed | A replacement value / kept record / exclusion / punch time is proposed, not yet accepted | no |
| Confirmed correct | The source value was reviewed and is right; nothing changes | **yes** |
| Accepted for output | The proposed correction will be applied to the proposed output | **yes** |
| Deferred | Postponed with a reason; still outstanding | no |
| Correction rejected | The proposal was rejected; the source value stays; another decision is needed | no |
| Closed (no longer found) | Set by HRFlow when the finding disappears from the checked files | **yes** |

None of these states means *approved by the employer* or *paid*.

### Allowed transitions (enforced in `operations/model.py`)

| Action | From | To | Reason required |
|---|---|---|---|
| Request review | Open, Correction proposed, Deferred, Rejected | Under review | no |
| Propose correction | Open, Under review, Correction proposed (revise), Deferred, Rejected | Correction proposed | **yes** |
| Accept for output | Correction proposed | Accepted for output | no |
| Reject correction | Correction proposed | Correction rejected | **yes** |
| Confirm correct | Open, Under review, Deferred, Rejected | Confirmed correct | **yes for critical cases** |
| Defer | Open, Under review, Rejected | Deferred | **yes** |
| Reopen | Confirmed correct, Accepted for output | Under review | **yes** |
| Record exception | any outstanding state except Correction proposed — **non-critical cases only** | unchanged | **yes** |
| *(system)* close | any | Closed | — finding gone |
| *(system)* reopen | Closed | Open | — finding returned |
| *(system)* source changed | Correction proposed, Accepted, Confirmed | Under review | — reviewed value changed |

Corrections available per finding (selection): unexpected pay change, invalid / negative / over-precise
amount, total mismatch, overtime mismatch → *replacement value* (exact decimal, ≤ configured decimals);
missing field, status conflict → *replacement value*; missing employee ID → *replacement value* (must not
duplicate an existing ID); duplicate employee → *record to keep*; terminated employee paid → *leave this
record out*; missing check-out / check-in → *proposed time*. Lateness, early departure, overtime
candidates, absences and leave findings have no correction: confirm (with an explanation), request
review, defer, or record an exception — HRFlow never forgives lateness or infers leave approval.

**Batch actions** (several selected cases): confirm, request review, defer, record exception. Critical
cases are refused for confirm/defer/exception and must be decided one by one; proposals, acceptances and
exclusions are never batched.

## Closing gates

| Gate | Passes when |
|---|---|
| Mandatory files present | every required file role has a file |
| Import integrity | every registered file still matches its SHA-256 and size |
| Required column mappings verified | required columns chosen and present; payroll column check not blocked and confirmed when it asks |
| Processing completed on the current inputs | each engine of the operation ran on the current files, mappings and settings |
| Critical findings reviewed | no critical case is unresolved (deferred counts as unresolved) |
| Proposed corrections accepted or rejected | no case is left in *Correction proposed* |
| Outstanding issues recorded | every open non-critical case has a recorded reason (status *With recorded exceptions*) |
| No unexplained record loss | output records = source − accepted exclusions + accepted added punches, with no conflicts |
| Corrected output re-checked | no unresolved critical issue introduced by the corrections, and no accepted correction that leaves its own finding in place |
| Output schema validated | the destination conversion has no blocking problem and every money-role question is confirmed |
| *(after writing)* Export contents verified | the package's own verification (below) passes, otherwise the package is marked invalid |

Package verification re-opens the destination file and checks: columns, row count, every value against
the preview (amounts as exact decimals), employee IDs, amount totals, that the proposed output differs
from the source only where accepted cases say so, row counts of every package file, a readable PDF, and
the manifest checksums.

## Operation (closing) states

| State | Derived when |
|---|---|
| Draft | no file imported yet |
| In progress | files imported, checks not run |
| Review required | checks ran and at least one gate fails |
| Ready for HR review | all gates pass (evaluated with the files loaded) |
| Package prepared | the latest package is valid and matches the current dependency fingerprint |
| Reopened | a package exists but inputs, mappings, settings, decisions or the destination format changed since |

The state is always derived from recorded data; viewing a case changes nothing.
