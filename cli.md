# Command line

Every command is a single word. Run `amplora` with no arguments for help, or
`amplora COMMAND --help` for options.

| Command | Purpose |
|---|---|
| `amplora init [DIR]` | Create a starter `.env` and `brand.yaml` |
| `amplora doctor` | Check providers, integrations, storage and safety switches |
| `amplora providers` | Provider readiness |
| `amplora run "GOAL"` | Run the agent with a live trace (`--provider`, `--session`, `--max-steps`, `--json`) |
| `amplora skills [CATEGORY]` | List skills |
| `amplora describe SKILL` | Show a skill's JSON Schema and example arguments |
| `amplora invoke SKILL [ARGS_FILE]` | Run one skill; arguments from JSON or YAML and `-a key=value` |
| `amplora campaign BRIEF` | Campaign autopilot from a YAML or JSON brief (`-o plan.json`) |
| `amplora audit URL_OR_FILE` | SEO and conversion audit (`-k keyword`) |
| `amplora analyse CSV` | Performance analysis (`--report` writes HTML and Markdown) |
| `amplora approvals` | Pending publishing actions (`--all` for history) |
| `amplora approve ID` | Approve and execute an action |
| `amplora reject ID` | Reject an action (`--reason`) |
| `amplora schedule` | Scheduled posts |
| `amplora publish` | Publish posts that are due |
| `amplora serve` | REST API and dashboard (`--host`, `--port`, `--reload`) |
| `amplora version` | Installed version |

## Examples

```bash
amplora run "Plan a two week Instagram launch for our vegan menu with a budget split"
amplora run "Now turn week one into posts" --session menu-launch
amplora invoke allocate_budget examples/params/allocate_budget.json
amplora invoke seo_meta_tags -a page_topic="Payroll for charities" -a keyword="charity payroll"
amplora campaign examples/campaign_brief.yaml -o plan.json
amplora audit https://example.com -k "project management software"
amplora analyse examples/sample_campaign_data.csv --report
```

`invoke` prints machine-readable JSON, so it composes with tools such as `jq`:

```bash
amplora invoke ab_test_significance examples/params/ab_test.json | jq -r .data.verdict
```

Exit codes: `0` success, `1` the operation failed, `2` configuration error.
