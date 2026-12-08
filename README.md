# Glowtail 🪲

**An AI-powered incident responder on AWS.** When something breaks, Glowtail catches the alarm, has Claude read the evidence, and emails you a plain-English summary of what went wrong and where to look first.

It catches trouble two ways: from **inside** (the code throws an error) and from **outside** (a Route 53 health check can't reach the app, the way a real user would notice).

> **Status:** ✅ Working end to end. Break the patient from the inside or the outside, and a scrubbed, Claude-written incident summary lands in my inbox within about two minutes. Measured cost: about a tenth of a cent per incident. See [Progress](#progress).

## Why Glowtail?

When an app breaks at 3am, the first ten minutes are the same every time: find the alarm, dig through logs, figure out what actually happened. Glowtail does that part for you. It's the smoke alarm that also hands you the fire report.

Glowtail grabs the tail of your logs and makes it glow in your inbox.

## How it works

1. **Something breaks.** A test Lambda (the "patient") throws an error, or its `/health` URL starts returning 500.
2. **Two watchers notice.**
    - **From inside:** a CloudWatch alarm trips as soon as the patient logs an error.
    - **From outside:** a Route 53 health check pings the patient's URL from locations around the world. When it fails, a second CloudWatch alarm trips.
3. **EventBridge reacts.** One rule catches either alarm and wakes up the responder.
4. **The responder investigates.** It figures out which alarm fired, then gathers the evidence: the patient's latest error logs, and for a health check failure, the reason Route 53 gave.
5. **Claude explains.** Logs are scrubbed of secrets, then Claude summarizes what broke, the likely cause, and where to look first.
6. **You get the email.** Summary on top, raw evidence below, usually within a couple of minutes.

If Claude is ever unavailable, Glowtail still sends the raw evidence. The responder should never be the thing that breaks.

## Tech stack

| Area | Tools |
| --- | --- |
| Infrastructure as Code | Terraform (remote state in S3 with locking) |
| CI/CD | GitHub Actions with OIDC (no stored AWS keys) |
| Compute | AWS Lambda (with a Function URL for the patient) |
| Monitoring | Amazon CloudWatch (metrics, alarms, logs) |
| DNS & health checks | Amazon Route 53 health checks |
| Events | Amazon EventBridge |
| Notifications | Amazon SNS |
| AI | Claude Haiku 4.5 on Amazon Bedrock (US cross-region inference profile) |
| Security | Least-privilege IAM, log scrubbing before AI |

## Demo

### From the inside: the patient throws an error

The patient crashes and leaks a (fake) AWS key and password into its logs. Two minutes later, this lands in my inbox:

<img src="docs/demo-claude-summary.png" alt="Glowtail alert email. Claude's summary on top says what broke, that the evidence is not enough to name a root cause, and to check handler.py line 16. Below it, the raw error log shows the leaked key and password replaced with REDACTED placeholders.">

- **Claude's summary on top:** what broke, the likely cause, and where to look first. When the evidence isn't enough, it says so instead of guessing.
- **The raw evidence below,** with the key and password replaced by `[REDACTED]` placeholders. The secrets never reached Claude or my inbox.

### From the outside: the health check fails

The patient's `/health` page starts returning 500 without ever throwing an error, so the error alarm stays quiet. Route 53 catches it from checkers around the world:

<img src="docs/demo-health-check.png" alt="Glowtail alert email for the Route 53 health check alarm, listing HTTP 500 failures reported by health checkers in us-west-1, ap-northeast-1, sa-east-1 and eu-west-1" width="420">

## Progress

**Phase 1: Foundation** ✅
- [x] Terraform remote state in S3 (versioned, encrypted, native S3 locking)
- [x] AWS Budget alert as a cost safety net
- [x] GitHub Actions pipeline with OIDC: pull requests run `terraform plan`, merges to `main` run `apply`
- [x] Trust policy scoped to this repo's `main` branch and pull requests only

**Phase 2: The patient and the alarm** ✅
- [x] Breakable "patient" Lambda (Python), deployed by the pipeline
- [x] CloudWatch alarm on the patient's errors, tested by breaking it on purpose
- [x] EventBridge rule that wakes the responder when the alarm goes into ALARM, locked down with a resource-based policy

**Phase 3: The responder** ✅
- [x] Responder reads the alarm event to find which function broke
- [x] Pulls that function's latest error logs from CloudWatch Logs
- [x] Emails them through SNS, with least-privilege access to one log group and one topic

**Phase 4: DNS health check** ✅
- [x] Patient gets a public `/health` URL (Lambda Function URL) with an on/off switch in Terraform
- [x] Route 53 health check + CloudWatch alarm on its `HealthCheckStatus` metric
- [x] Responder tells the two alarms apart and reports what each health checker saw

**Phase 5: Add Claude** ✅
- [x] Claude on Bedrock summarizes what broke, the likely cause, and where to look first
- [x] Secret scrubbing (AWS keys, passwords, tokens, emails) before anything leaves the responder
- [x] Short timeout with one retry, and a fallback to raw evidence if Bedrock fails
- [x] Pipeline runs queue instead of colliding on the state lock

**Phase 6: Cost** ✅
- [x] Measured real Bedrock token use from CloudWatch metrics and priced each incident

**Still to do**
- [ ] Record a short demo

## Repo layout

```
glowtail/
├── bootstrap/            # Built once from a laptop: state bucket, budget, GitHub OIDC role
├── infra/                # Built only by the pipeline
│   ├── main.tf           #   providers, S3 backend, default tags
│   ├── variables.tf      #   inputs: alert email, health switch, Claude model
│   ├── outputs.tf        #   the patient's /health URL
│   ├── patient.tf        #   patient Lambda, its role, log group, and public URL
│   ├── healthcheck.tf    #   Route 53 health check on /health
│   ├── alarms.tf         #   CloudWatch alarms: errors and health check
│   ├── events.tf         #   EventBridge rule, target, and invoke permission
│   ├── responder.tf      #   responder Lambda, its role, and its permissions
│   └── sns.tf            #   alert topic and email subscription
├── lambdas/
│   ├── patient/          # The function we break on purpose
│   └── responder/        # Reads the alarm, gathers evidence, scrubs it, asks Claude, sends the email
├── docs/                 # Screenshots
└── .github/workflows/    # Plan on pull request, apply on merge to main
```

## Design decisions

- **Terraform state lives in S3, not on a laptop.** One source of truth, versioned, locked so two runs can't collide.
- **No stored AWS keys.** Locally I sign in with `aws login` (short-lived credentials), and GitHub Actions signs in with OIDC. Nothing permanent to leak.
- **Check from inside and outside.** Error alarms catch what the code knows went wrong. A Route 53 health check catches what users would actually experience, even when the code never logs an error.
- **Event-driven.** Nothing runs until something breaks, so it costs almost nothing when things are healthy.
- **One responder, many alarms.** A single EventBridge rule feeds one responder, which reads the alarm and decides what evidence to gather. The responder finds the failing function from the alarm event itself, so nothing is hard-coded.
- **Decoupled alerts.** The responder only publishes to an SNS topic. Who gets notified (email today, maybe Slack later) is a subscription change, not a code change.
- **Bootstrap vs. infra.** The state bucket and the pipeline's own role can't be built by the pipeline (chicken and egg), so they live in `bootstrap/` and are applied once by hand. Everything else lives in `infra/` and only changes through a pull request.
- **Least privilege.** Each piece can only touch what it needs. The patient can only write its own logs. The responder can read one log group, read one health check's failure reason, call one Claude model, and publish to one topic, and only one EventBridge rule is allowed to invoke it.
- **Short log retention.** Log groups are created by Terraform with 7-day retention, instead of letting Lambda create them with logs kept forever.
- **Scrub before AI.** Logs can hold keys, tokens, and emails. Those get masked before anything is sent to Claude, and the email only ever contains the scrubbed version.
- **Grounded summaries.** The prompt tells Claude to use only the evidence and to say so when it can't tell, instead of inventing a cause.
- **Fail safe.** Claude gets a 10-second timeout and one retry. If it still fails, you get the raw evidence anyway. This fallback caught a real Bedrock failure during testing.
- **Swappable model.** The Claude model ID is a Terraform variable, so moving to a newer model is a one-line pull request.
- **Switches live in code.** The patient's health switch is a Terraform variable, flipped through a pull request, not the console. Changing it by hand would cause drift that the next pipeline run quietly undoes.
- **Runs wait in line.** A `concurrency` group in the workflow makes a second run wait for the first, instead of failing on the state lock.

## Cost

Measured, not guessed: Bedrock reports token use to CloudWatch (`AWS/Bedrock` `InputTokenCount` and `OutputTokenCount`), so I pulled the real numbers after testing.

All Claude calls during testing, including the incident summary and two test prompts, used 260 input and 180 output tokens in total. At $1 per million input tokens and $5 per million output tokens for Claude Haiku 4.5 (US profile), that is about **$0.0012**, so even a single incident's Claude call costs no more than about a tenth of a cent.

| Cost | Amount |
| --- | --- |
| Per incident (Claude, Lambda, EventBridge, SNS email) | about **$0.001** |
| 1,000 incidents | about **$1** |
| Fixed monthly: Route 53 health check | about $1.50 to $2.75 |
| Fixed monthly: two CloudWatch alarms | about $0.20 |

**The takeaway:** the AI step rounds to zero. The always-on Route 53 health check is the biggest cost, more than a thousand incidents would be. I keep it running because it is real monitoring at about $2 a month, well inside the account's $10 budget alert.

## What I learned

- **Terraform state and bootstrapping.** Why state belongs in S3 with locking, and how to build the bucket that holds Terraform's own state by applying locally first, then migrating.
- **OIDC beats access keys.** GitHub hands each run a short-lived signed token; AWS only accepts it from this repo's `main` branch or pull requests.
- **Debugging a real OIDC failure.** The first pipeline run was rejected with "Not authorized to perform sts:AssumeRoleWithWebIdentity." Comparing the role's trust policy with what GitHub actually sent showed that new GitHub repos now use immutable subject claims (owner and repo IDs added to the `sub`). Updating the trust policy fixed it.
- **Plan before apply.** Reading the plan in the pull request ("0 to destroy") before merging, every time.
- **Alarms and missing data.** `treat_missing_data = "notBreaching"` keeps an alarm in OK when the function simply isn't running, instead of stuck in "insufficient data."
- **Regional vs. global.** Lambda and CloudWatch are regional, so the CLI has to point at `us-east-1`. IAM is global.
- **Two sides of a permission.** An IAM role says what a function *can do*. A resource-based policy on the function says *who can call it*. EventBridge needs the second one.
- **Read the event.** The alarm event already says which function broke and why. The responder uses that instead of guessing.
- **A green PR isn't a finished deploy.** One apply failed after merging: the plan didn't know the new SNS topic's ARN yet, and the AWS provider errored mid-apply. The responder kept running old code. I caught it because the expected "Sent alert" log line was missing, found the failed run on `main`, and re-ran it once the topic existed. Now I always check the `main` run after merging.
- **Confirm the subscription.** SNS email subscriptions stay "PendingConfirmation" until you click the link, and alerts sent before that are dropped.
- **Inside vs. outside checks.** With the health switch off, the patient returned 500s without throwing an error. The error alarm stayed OK the whole time, and only the Route 53 health check caught it.
- **Public Lambda URLs need two permissions.** `lambda:InvokeFunctionUrl` to use the URL, and `lambda:InvokeFunction` limited to calls made through that URL.
- **The state lock works.** Merging while the PR's plan was still running started a second run, which failed to get the state lock. Nothing was harmed. I re-ran it, then added a `concurrency` group so runs queue instead.
- **Bedrock access has layers.** The newest Claude model was blocked at the account level ("not available for this account"), so I used Claude Haiku 4.5 instead. Haiku 4.5 then failed in the Lambda with "use case details have not been submitted," even though one laptop call had worked. `aws bedrock get-use-case-for-model-access` showed the account's one-time Anthropic form was never filed. After submitting it, calls worked intermittently for a few minutes while it spread across the regions the inference profile routes to.
- **Measure the cost.** CloudWatch already had Bedrock's token counts. The AI call turned out to be the cheapest part of the system; the always-on health check costs more than a thousand incidents.
- **Inference profiles need two IAM resources.** Calling `us.anthropic...` checks permission on the inference profile and on the foundation model in whichever US region it routes to.

## Author

**Jessica Paradise**

Aspiring Cloud Support Engineer · AWS Certified Solutions Architect – Associate · AWS Certified Developer – Associate

- Website: [jessicaparadise.com](https://jessicaparadise.com)
- GitHub: [@jessicaparadise](https://github.com/jessicaparadise)
