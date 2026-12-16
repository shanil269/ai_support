# Runbook

This runbook grows with the project. Sections for the architecture diagram,
invite-code handling, emergency disable, rollback, and teardown are added when those
parts exist.

## Cost worksheet

Status: estimate only, before any AWS resource exists. Nothing is deployed and nothing
has been spent. Prices are AWS list prices for US East (N. Virginia) unless noted,
checked on 2026-12-14. Bedrock prices and the account's own plan, credits, and
allowances are still pending (see "Pending account checks").

Each part is estimated on its own, so any part can be left undeployed.

### 1. Static hosting (CloudFront + S3)

| Item | Design | Price facts (2026-12-14) | Estimate |
| --- | --- | --- | --- |
| CloudFront | Free flat-rate plan, if the account and origin qualify | USD 0/month plan: 1M requests, 100 GB transfer, 5 GB S3 storage included, no overage charges. Basic WAF only (5 rules); no logging, custom caching rules, or origin failover. Cannot be combined with other offers. | USD 0 |
| S3 | Private bucket, build under 50 MB, two releases kept | Covered by the plan's 5 GB included storage. S3 Standard list price per GB and per PUT: pending (not confirmed on the price page). GET: USD 0.0004 per 1,000. | About USD 0 (0.1 GB of 5 GB) |

Expected: USD 0/month. Open: Free plan eligibility and its limits on response
headers (the strict security headers must still work).

### 2. `data` stack (DynamoDB)

| Item | Design | Price facts (2026-12-14) | Estimate |
| --- | --- | --- | --- |
| DynamoDB | One on-demand table: counters, sessions, tickets, failed-attempt counters. No autoscaling, no streams. TTL cleanup. | On-demand: USD 0.625 per million writes, USD 0.125 per million reads, USD 0.25 per GB-month (first 25 GB of storage free). The always-free 25 WCU/RCU applies to provisioned capacity only. Re-confirm these request prices before deploying. | Under USD 0.01/month at demo volume |

Demo volume: 300 turns/month at worst about 10 writes and 10 reads each is
3,000 writes and 3,000 reads, about USD 0.002. Wrong-code attempts add one small write
each; even 10,000 junk attempts cost about USD 0.006. Storage stays far below 1 GB.

### 3. Public API (`api` stack: Lambda Function URL + SSM)

| Item | Design | Price facts (2026-12-14) | Estimate |
| --- | --- | --- | --- |
| Lambda | 512 MB, 35 s timeout, reserved concurrency 2, no provisioned concurrency | Free tier: 1M requests and 400,000 GB-seconds per month. Then USD 0.20 per 1M requests and USD 0.0000166667 per GB-second (x86). An arm64 rate was not confirmed. | USD 0 inside the free tier |
| SSM Parameter Store | Standard tier; one SecureString per invite plus the signing and hashing keys | Standard parameters: no storage charge; standard throughput API calls free. Higher throughput: USD 0.05 per 10,000 interactions (each returned parameter counts). Use standard throughput. | USD 0 |
| KMS (SecureString decrypt) | AWS-managed key; registry cached about 60 s | Pending: KMS request price and free allowance not yet rechecked. | Expected near USD 0 |
| CloudWatch Logs | Metadata only, 7-day retention | Pending: ingestion and storage prices not yet rechecked. | Expected near USD 0 |

Worst case for Lambda: a full live turn waits up to 35 s, which is 17.5 GB-seconds;
300 turns is 5,250 GB-seconds (1.3% of the free tier). Junk traffic: 100,000 rejected
requests at about 0.1 s each is 5,000 GB-seconds and 0.1M requests, still inside the
free tier. Outside the free tier the same junk costs about USD 0.10.

This stack is public, so it is deployed only after the owner accepts this non-model
cost exposure. The model budget does not cover it.

### 4. Model use (Bedrock)

| Item | Design | Price facts | Estimate |
| --- | --- | --- | --- |
| Chat model | Live mode starts switched off. The pick is the lowest-priced model that meets the development-set targets, with Nova as the choice when credits exclude Claude | Bedrock per-token prices: pending (not readable on the price page on 2026-12-14). Planning figure: Claude Haiku 5.5 Anthropic list price, USD 0.10 per million input and USD 0.50 per million output tokens; the Bedrock rate may differ. | See below |
| Embeddings | Titan Text Embeddings V2: passages are embedded again only after a content change and the vectors are stored in Git; each live turn embeds its question once | Pending | Included below |

Worst-case turn, thinking off, using the per-call bounds of 6,000 input and 500
output tokens:

- two full chat calls: 12,000 input tokens x USD 0.10/M = USD 0.0012, plus 1,000
  output tokens x USD 0.50/M = USD 0.0005, so USD 0.0017;
- one query embedding: under 500 tokens (one message of at most 800 characters);
  price pending, expected well under USD 0.0001.

About USD 0.0017 per turn, so 300 turns/month is about USD 0.51. Recalculate with
the official Bedrock rates for the chosen model IDs before the first call.

Caps (approved 2026-11-18): 20 turns/day overall, 10 turns/day per invite, 300
turns/month, 8 turns per session, and USD 1/month of model spend, which also covers
evaluation, smoke tests, and embedding builds. Whichever limit is reached first wins.
Evaluation and embedding scripts keep at least USD 0.50 of each month's budget free
for client turns. If the measured Bedrock worst case comes out above this estimate,
reduce the caps, or release the site with prepared samples only.

### 5. Other

| Item | Design | Estimate |
| --- | --- | --- |
| Domain/DNS | Default AWS address; no domain purchase | USD 0 (a hosted zone would add a monthly charge) |
| CI | Local checks first, few CI runs on GitHub | USD 0 within the free minutes |
| AWS Budgets | A USD 1/month budget on the whole account that warns at half and at the full amount of real spend, together with free-tier usage alerts. Warnings may arrive late and never stop spending by themselves. | USD 0 |

### Total

- Sample-only release (static hosting): about USD 0/month.
- With the `data` and `api` stacks at demo volume: USD 0 for Lambda inside its free
  tier, plus about USD 0.002 for DynamoDB. Worst case with no Lambda free tier left:
  about USD 0.09/month (5,250 GB-seconds x USD 0.0000166667 = USD 0.0875, plus
  DynamoDB). Adding the 100,000-request junk-traffic case from section 3 (about
  USD 0.10) gives a combined ceiling of about USD 0.20/month. These figures exclude
  KMS and CloudWatch Logs, whose prices are pending.
- Live model use: capped at USD 1/month; expected about USD 0.51 at the full 300 turns.

### Pending account checks

| Check | Needed before |
| --- | --- |
| Account plan (Free or Paid), credits, and remaining allowances. New-account credits are up to USD 200 and the Free plan lasts up to 6 months; the Free plan limits which services can be used. | Milestone 05 (`data` stack) |
| Acceptance of small storage and request charges | Milestone 05 |
| Region and Bedrock model access (chat and embeddings) | Milestones 05 and 06 |
| Official Bedrock prices for the exact model IDs in that region | Milestone 06 (before the first model call) |
| Whether credits cover Claude on Bedrock (Claude usage can be charged as a Marketplace purchase, which credits might exclude); if not, use Nova and Titan | Milestone 06 |
| KMS and CloudWatch Logs prices and free allowances | Milestone 05 |
| DynamoDB on-demand request prices, re-confirmed on the live price page | Milestone 05 |
| Lambda arm64 price, if arm64 is chosen at scaffolding | Milestone 05 |
| S3 Standard storage and PUT prices (only matter if the CloudFront Free plan does not apply) | Milestone 08 |
| Owner acceptance of the `api` stack's non-model cost | Milestone 08 (before its step that deploys the `api` stack) |
| CloudFront Free plan eligibility and header support | Milestone 08 |

## Emergency disable

Use this when live AI must stop at once: unexpected spend, abuse, or a bad answer.
The sample site stays up in every step. Run the commands in your own terminal with
short-lived SSO credentials, after checking the account ID and region.

1. Turn the live flag off. Running functions read it again within 60 seconds; new
   sessions, chat, order lookup, and tickets then answer `live_disabled`, and no model
   call is made.

   ```sh
   cd apps/api
   AWS_PROFILE=<profile> AWS_REGION=<region> uv run python ../../scripts/setup_ssm.py --live off
   ```

2. If requests must stop before the 60 seconds pass, or the function itself is the
   problem, set its reserved concurrency to 0. Every API request is then refused by
   Lambda before any code runs.

   ```sh
   aws lambda put-function-concurrency --function-name support-desk-api \
     --reserved-concurrent-executions 0 --profile <profile> --region <region>
   ```

3. If one invite is the cause, revoke only that invite instead
   (`scripts/invite.py revoke <invite-id>`); its sessions stop within 60 seconds.

To restore: set reserved concurrency back to 2
(`aws lambda put-function-concurrency ... --reserved-concurrent-executions 2`), then
`setup_ssm.py --live on`. Check the cost counters first: a reached cap stays reached
until 00:00 Japan time (daily) or the 1st of the month (monthly).

## Cost guard

Every live turn reserves the worst-case cost of a full turn (two chat calls at the
input and output bounds plus one query embedding) before any model call, in one
DynamoDB transaction over the session item and the per-invite daily, global daily, and
global monthly counters. Reservations are never settled or refunded. If the table
cannot be reached, the request fails closed. Paid scripts (evaluation, embedding
builds) reserve on the same monthly counter and are refused when less than USD 0.50
would be left for clients that month.

