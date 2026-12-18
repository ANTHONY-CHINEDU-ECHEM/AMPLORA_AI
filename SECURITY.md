# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.x | Yes |

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub Security Advisories
(**Security > Report a vulnerability**) rather than opening a public issue. Include steps to
reproduce, affected versions and the impact you observed. You can expect an acknowledgement
within three working days.

## Security design

* **Secrets** are read from environment variables into `SecretStr` fields and are masked in
  every connector receipt and log line.
* **Two independent safety switches** protect live channels: publishing skills create
  approval requests (`AMPLORA_AUTO_APPROVE=false`), and connectors only describe the request
  they would send while `AMPLORA_DRY_RUN=true`.
* **PII redaction** removes emails, phone numbers, Luhn-valid card numbers, IBANs, UK National
  Insurance numbers and IP addresses before prompts leave the machine
  (`AMPLORA_REDACT_PII=true`).
* **API authentication**: set `AMPLORA_API_KEY` before exposing the server; every `/api/v1`
  route then requires the `X-API-Key` header, compared in constant time.
* **Web fetching** for audits can be disabled with `AMPLORA_ALLOW_WEB_FETCH=false`.
* The container runs as an unprivileged user with a health check.
