# Integrations

Connectors live in `src/amplora/integrations/`. They are **dry-run by default**: until
`AMPLORA_DRY_RUN=false` and the connector's credentials are set, they return a `Receipt`
containing the exact HTTP request they would send, with secrets masked. This makes every
publishing path reviewable and testable.

| Connector | Channel | Required settings | Live action |
|---|---|---|---|
| WordPress | `blog` | `WORDPRESS_URL`, `WORDPRESS_USERNAME`, `WORDPRESS_APP_PASSWORD` | Create a post (draft or publish) through the REST API |
| Mailchimp | `email` | `MAILCHIMP_API_KEY`, `MAILCHIMP_LIST_ID`, `MAILCHIMP_FROM_NAME`, `MAILCHIMP_REPLY_TO` | Create a campaign, set content, optionally send |
| Facebook Page | `facebook` | `META_PAGE_ID`, `META_PAGE_ACCESS_TOKEN` | Post to the page feed (Graph API version configurable) |
| LinkedIn | `linkedin` | `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_AUTHOR_URN` | Create a post through the Posts API (version header configurable) |
| X | `x` | `X_USER_ACCESS_TOKEN` (OAuth 2.0 user context) | Create a post |
| Slack | `slack` | `SLACK_WEBHOOK_URL` | Send a message to an incoming webhook |
| Webhook | `webhook` | `GENERIC_WEBHOOK_URL` | POST an event to Zapier, Make, n8n or your own service |
| Google Ads Editor | `google_ads` | none | Write bulk-import CSVs for responsive search ads and keywords |
| Meta Ads Manager | `meta_ads` | none | Write a bulk-import style CSV of ad variants |

All variables take the `AMPLORA_` prefix.

## Going live safely

1. Add credentials and run `amplora doctor`; the connector shows as configured.
2. Run the workflow in dry-run mode and inspect the receipts in **Approvals**.
3. Set `AMPLORA_DRY_RUN=false`. Keep `AMPLORA_AUTO_APPROVE=false` so each action still
   needs a human decision.
4. Publishing skills re-run the compliance checker at execution time and refuse content
   with blocking issues (for example a missing unsubscribe link or a financial promise).

Paid ad platforms (Google Ads, Meta Ads) are handled as exports because their management
APIs require app review, developer tokens and account-level OAuth. The CSV files import
directly into Google Ads Editor and can be mapped into Meta's bulk upload template.

## Adding a connector

Subclass `Connector`, declare `name`, `label`, `channels` and `required` settings, build a
`PlannedRequest`, return `self.dry_run_receipt(...)` when `ensure_live_or_dry()` is false and
call `self.send(...)` otherwise. Register it in `integrations/hub.py` and expose it through a
publishing skill with `side_effect=True`.
