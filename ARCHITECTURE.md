# OfferCheck release architecture

## Render application

The public Python web service uses `offercheck.hosted:create`. It mounts the
existing dashboard, extraction and streaming analysis routes under the same
Render origin. The browser sends redacted text to the server, including during
autofill. The server uses deterministic extraction, the built-in organization
directory and the rules engine. Responses disable caching. No application
database or access logs are used for hosted analysis. The platform may record
operational metadata. Hosted requests cannot select provider or fixture modes.

## Local workspace

The live workspace is a single-worker loopback service for a trusted user. The public showcase is a separate static build of fictional cases.

## Local investigation flow

1. The dashboard posts text to the local FastAPI service. Optional macOS helpers handle OCR, text PDFs and on-device suggestions. The portable rules extract claims, pay, workload and dates. An explicit educational scope overrides incidental hiring language and conflicting title or employment suggestions.
2. The user reviews public terms. The backend independently reconstructs them before admission. The original message, private files, sender and reference remain local. A public program location requires an explicit label and approval.
3. SQLite reserves capacity under the lower of session and installation availability. Discovery and execution each get their own row. Execution consumes a reservation before network dispatch. One unresolved execution per provider per case is allowed. Identical unresolved requests are blocked across cases.
4. The agent chooses fixed Produck templates, validates discovered routes and access modes, and uses verified TLS. Independent work can overlap. Follow-ups use distinct queries within time and request limits. Only independently discovered eligible pages can reach Firecrawl. Remote crawler enforcement is outside the local transport.
5. Provider adapters validate response envelopes before evidence comparison. Organization records, organizer disclosures, independent statements, contradictions and unverified leads have separate roles. Text risk and verification coverage remain separate. Neither a registry record nor program existence authenticates a sender.
6. The event stream carries per-investigation attempt numbers. Each expandable card follows one investigation step, which can fail before an execution is dispatched. Only the ledger counts actual dispatch attempts. A failed follow-up preserves earlier evidence. The dashboard and exports include the conclusion, gaps and actions.

## Case and evidence decisions

The opportunity profile is established before field extraction. Entity offsets keep
the sender, recruiter, employer, organizer, platform and claimed relationships
separate. Model suggestions must be literal excerpts compatible with their field.
A job reference requires a job-specific label or an explicit reviewed entry.
The dashboard keeps corrected fields during extraction. The preview, admission
check and workflow use ReviewedCase to normalize the same reviewed values.
Invalid optional fields are omitted, with local notes in the report. A valid
subject without an organization can support discovery only.

The planner uses fixed topic lists in the consent preview. It selects follow-ups
from remaining gaps, inspects an eligible independently discovered publication,
then checks the remaining objectives again. Course checks skip corporate directory
and LEI lookups. A reviewed site in a message can scope a search but cannot trigger
a crawl of the supplied URL. An unknown publisher stays a lead. For a separate program domain, an explicit
application direction on a reviewed organizer page can support an exact matching
route after independent discovery of the same named application page. This
does not authorize a new crawl host. The citation points to the organizer.

The local parser masks signatures and salutations while preserving source offsets.
It distinguishes contributor programs, scholarships, mentorships and fellowships
from employment. A supported program heading or label supplies the reviewed
research subject. Employment fields are omitted for non-employment cases.

The evidence comparison uses bounded page text and source-linked excerpts.
Repeated claim and publication pairs or matching substantive excerpts are marked.
Coverage counts distinct objectives, so repetitions cannot raise it. The brief
uses the scored rules and supported objectives without rescoring. The original
message excerpts stay in the local inspector and are omitted from exports.

## Release boundary

The static builder reads fictional samples, applies the synthetic gateway and writes HTML and CSS. It has no live endpoint, model, upload control or client-side credentials. See [operations](DEPLOYMENT.md) for hosting and the requirements for any future hosted research service.

## Static fallback and local research

The public Pages directory contains HTML and CSS. Native disclosure controls
reveal precomputed results, local evidence passages and scoring details.
There is no live execution timeline in the public demo.

For live research, reviewed program pages rank by publisher, exact subject and
claim cues. The planner checks discovered pages before spending more searches
on remaining objectives. Aadhaar, PAN and bank information labels share a
single identity-risk weight. The interface explains exhausted capacity
separately from completed searches that returned insufficient evidence.
