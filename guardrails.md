# Guardrails

Amplora is designed so that an autonomous agent can be trusted near real marketing channels.

## Human approval

Skills marked `side_effect=True` (`publish_social_post`, `schedule_social_post`,
`publish_blog_post`, `send_email_campaign`, `notify_team`) never run directly from the agent.
They create an approval request with validated arguments. Approve or reject in the dashboard,
with `amplora approve ID`, or through `POST /api/v1/actions/{id}/approve`.

## Dry run

Independently of approval, connectors do not contact external platforms while
`AMPLORA_DRY_RUN=true`. They return the request they would have sent.

## Compliance checker

`ComplianceChecker.check(text, channel)` returns a scored report with issues graded
`info`, `warning` or `blocker`. Rules include:

| Rule | Applies to | Severity |
|---|---|---|
| Unsubstantiated absolute claims ("the best", "#1", "guaranteed") without evidence | all | warning |
| Health and medical claims | all (blocker in the health sector) | warning |
| Financial promises ("risk free", "guaranteed returns") | all | blocker |
| Missing risk warning in the finance sector | all | blocker |
| Pressure urgency that must be genuine | all | info |
| "Free" without conditions | all | info |
| Paid or gifted content without an ad disclosure | all | blocker |
| Banned words and preferred terms from the brand kit | all | warning, info |
| Off-brand emoji, shouting, excessive exclamation marks | all | info, warning |
| Missing unsubscribe mechanism | email | blocker |
| Missing sender postal address | email | warning |
| Spam-filter trigger phrases | email | info |
| Missing opt-out ("Reply STOP") | sms | blocker |
| Missing brand-required disclaimers | ad, email, landing page | warning |
| Reading ease below the brand target | blog, email, landing page | info |

Blocking issues stop publishing skills at execution time. The checker flags risk for human
review; it is not legal advice.

## Readability

`analyse(text)` computes Flesch reading ease, Flesch-Kincaid grade, average sentence length,
long sentences and passive voice hits from first principles, with no external models.

## PII redaction

With `AMPLORA_REDACT_PII=true`, prompts are scrubbed of email addresses, phone numbers,
Luhn-valid payment card numbers, IBANs, UK National Insurance numbers and IP addresses before
they are sent to any provider. Order and reference numbers are deliberately left untouched.

## Honest numbers

Every metric (KPIs, budget allocation, statistics, attribution, forecasts, RFM scores) is
computed in Python from your data. The LLM is instructed never to invent statistics, quotes,
reviews or customer names and only narrates figures it is given.
