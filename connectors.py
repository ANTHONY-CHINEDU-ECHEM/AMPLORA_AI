"""Concrete connectors for publishing, email, social, notifications and ad exports."""

from __future__ import annotations

import csv
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

from amplora.integrations.base import Connector, PlannedRequest, Receipt


# ============================================================================ CMS
class WordPressConnector(Connector):
    name: ClassVar[str] = "wordpress"
    label: ClassVar[str] = "WordPress"
    channels: ClassVar[tuple[str, ...]] = ("blog",)
    required: ClassVar[tuple[str, ...]] = (
        "wordpress_url",
        "wordpress_username",
        "wordpress_app_password",
    )
    docs_url: ClassVar[str] = "https://developer.wordpress.org/rest-api/reference/posts/"

    async def publish_post(
        self,
        *,
        title: str,
        html: str,
        excerpt: str = "",
        status: str = "draft",
        slug: str | None = None,
    ) -> Receipt:
        base = (self.settings.wordpress_url or "https://your-site.example").rstrip("/")
        body: dict[str, Any] = {
            "title": title,
            "content": html,
            "excerpt": excerpt,
            "status": status,
        }
        if slug:
            body["slug"] = slug
        request = PlannedRequest(
            method="POST",
            url=f"{base}/wp-json/wp/v2/posts",
            headers={"Content-Type": "application/json"},
            body=body,
        )
        if not self.ensure_live_or_dry():
            return self.dry_run_receipt("publish_post", [request])
        data = await self.send(
            request,
            auth=(self.settings.wordpress_username or "", self.secret("wordpress_app_password")),
        )
        return Receipt(
            connector=self.name,
            action="publish_post",
            status="sent",
            requests=[request],
            external_id=str(data.get("id")),
            url=data.get("link"),
            response={"status": data.get("status")},
        )


# ============================================================================ Email
class MailchimpConnector(Connector):
    name: ClassVar[str] = "mailchimp"
    label: ClassVar[str] = "Mailchimp"
    channels: ClassVar[tuple[str, ...]] = ("email",)
    required: ClassVar[tuple[str, ...]] = (
        "mailchimp_api_key",
        "mailchimp_list_id",
        "mailchimp_from_name",
        "mailchimp_reply_to",
    )
    docs_url: ClassVar[str] = "https://mailchimp.com/developer/marketing/api/campaigns/"

    def _base(self) -> str:
        key = self.secret("mailchimp_api_key")
        dc = key.rsplit("-", 1)[-1] if "-" in key else "usX"
        return f"https://{dc}.api.mailchimp.com/3.0"

    async def send_campaign(self, *, subject: str, preheader: str, html: str, send_now: bool = False) -> Receipt:
        base = self._base()
        headers = {"Authorization": f"Bearer {self.secret('mailchimp_api_key')}"}
        create = PlannedRequest(
            method="POST",
            url=f"{base}/campaigns",
            headers=headers,
            body={
                "type": "regular",
                "recipients": {"list_id": self.settings.mailchimp_list_id or "<list_id>"},
                "settings": {
                    "subject_line": subject,
                    "preview_text": preheader,
                    "title": f"Amplora: {subject}"[:100],
                    "from_name": self.settings.mailchimp_from_name or "<from_name>",
                    "reply_to": self.settings.mailchimp_reply_to or "<reply_to>",
                },
            },
        )
        content = PlannedRequest(
            method="PUT",
            url=f"{base}/campaigns/{{id}}/content",
            headers=headers,
            body={"html": html},
        )
        send = PlannedRequest(method="POST", url=f"{base}/campaigns/{{id}}/actions/send", headers=headers)
        plan = [create, content] + ([send] if send_now else [])
        if not self.ensure_live_or_dry():
            return self.dry_run_receipt("send_campaign", plan)
        created = await self.send(create)
        campaign_id = str(created.get("id"))
        await self.send(content.model_copy(update={"url": content.url.replace("{id}", campaign_id)}))
        if send_now:
            await self.send(send.model_copy(update={"url": send.url.replace("{id}", campaign_id)}))
        return Receipt(
            connector=self.name,
            action="send_campaign",
            status="sent",
            requests=plan,
            external_id=campaign_id,
            note="sent" if send_now else "created as draft in Mailchimp",
        )


# ============================================================================ Social
class MetaPageConnector(Connector):
    name: ClassVar[str] = "meta"
    label: ClassVar[str] = "Facebook Page (Meta Graph API)"
    channels: ClassVar[tuple[str, ...]] = ("facebook",)
    required: ClassVar[tuple[str, ...]] = ("meta_page_id", "meta_page_access_token")
    docs_url: ClassVar[str] = "https://developers.facebook.com/docs/pages-api/posts"

    async def publish(self, *, text: str, link: str | None = None) -> Receipt:
        version = self.settings.meta_graph_version
        page = self.settings.meta_page_id or "<page_id>"
        body: dict[str, Any] = {
            "message": text,
            "access_token": self.secret("meta_page_access_token"),
        }
        if link:
            body["link"] = link
        request = PlannedRequest(method="POST", url=f"https://graph.facebook.com/{version}/{page}/feed", body=body)
        if not self.ensure_live_or_dry():
            masked = request.model_copy(update={"body": {**body, "access_token": "***"}})
            return self.dry_run_receipt("publish", [masked])
        data = await self.send(request)
        return Receipt(connector=self.name, action="publish", status="sent", external_id=data.get("id"))


class LinkedInConnector(Connector):
    name: ClassVar[str] = "linkedin"
    label: ClassVar[str] = "LinkedIn"
    channels: ClassVar[tuple[str, ...]] = ("linkedin",)
    required: ClassVar[tuple[str, ...]] = ("linkedin_access_token", "linkedin_author_urn")
    docs_url: ClassVar[str] = "https://learn.microsoft.com/linkedin/marketing/community-management/shares/posts-api"

    async def publish(self, *, text: str) -> Receipt:
        request = PlannedRequest(
            method="POST",
            url="https://api.linkedin.com/rest/posts",
            headers={
                "Authorization": f"Bearer {self.secret('linkedin_access_token')}",
                "LinkedIn-Version": self.settings.linkedin_api_version,
                "X-Restli-Protocol-Version": "2.0.0",
                "Content-Type": "application/json",
            },
            body={
                "author": self.settings.linkedin_author_urn or "urn:li:organization:<id>",
                "commentary": text,
                "visibility": "PUBLIC",
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": [],
                },
                "lifecycleState": "PUBLISHED",
                "isReshareDisabledByAuthor": False,
            },
        )
        if not self.ensure_live_or_dry():
            return self.dry_run_receipt("publish", [request])
        data = await self.send(request)
        return Receipt(
            connector=self.name,
            action="publish",
            status="sent",
            requests=[request],
            response=data,
        )


class XConnector(Connector):
    name: ClassVar[str] = "x"
    label: ClassVar[str] = "X (Twitter)"
    channels: ClassVar[tuple[str, ...]] = ("x",)
    required: ClassVar[tuple[str, ...]] = ("x_user_access_token",)
    docs_url: ClassVar[str] = "https://docs.x.com/x-api/posts/creation-of-a-post"

    async def publish(self, *, text: str) -> Receipt:
        request = PlannedRequest(
            method="POST",
            url="https://api.x.com/2/tweets",
            headers={
                "Authorization": f"Bearer {self.secret('x_user_access_token')}",
                "Content-Type": "application/json",
            },
            body={"text": text},
        )
        if not self.ensure_live_or_dry():
            return self.dry_run_receipt("publish", [request])
        data = await self.send(request)
        post_id = (data.get("data") or {}).get("id")
        return Receipt(
            connector=self.name,
            action="publish",
            status="sent",
            external_id=post_id,
            url=f"https://x.com/i/web/status/{post_id}" if post_id else None,
        )


# ============================================================================ Notifications
class SlackConnector(Connector):
    name: ClassVar[str] = "slack"
    label: ClassVar[str] = "Slack (incoming webhook)"
    channels: ClassVar[tuple[str, ...]] = ("slack",)
    required: ClassVar[tuple[str, ...]] = ("slack_webhook_url",)
    docs_url: ClassVar[str] = "https://api.slack.com/messaging/webhooks"

    async def notify(self, *, text: str) -> Receipt:
        request = PlannedRequest(
            method="POST",
            url=self.secret("slack_webhook_url") or "https://hooks.slack.com/services/<redacted>",
            body={"text": text},
        )
        if not self.ensure_live_or_dry():
            return self.dry_run_receipt(
                "notify",
                [request.model_copy(update={"url": "https://hooks.slack.com/services/***"})],
            )
        await self.send(request)
        return Receipt(connector=self.name, action="notify", status="sent")


class WebhookConnector(Connector):
    name: ClassVar[str] = "webhook"
    label: ClassVar[str] = "Generic webhook (Zapier, Make, n8n)"
    channels: ClassVar[tuple[str, ...]] = ("webhook",)
    required: ClassVar[tuple[str, ...]] = ("generic_webhook_url",)

    async def emit(self, *, event: str, payload: dict[str, Any]) -> Receipt:
        request = PlannedRequest(
            method="POST",
            url=self.settings.generic_webhook_url or "https://example.invalid/webhook",
            headers={"Content-Type": "application/json"},
            body={"event": event, "source": "amplora", "payload": payload},
        )
        if not self.ensure_live_or_dry():
            return self.dry_run_receipt("emit", [request])
        data = await self.send(request)
        return Receipt(connector=self.name, action="emit", status="sent", response=data)


# ============================================================================ Ad exports
def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:60] or "export"


class GoogleAdsEditorExporter(Connector):
    """Writes Google Ads Editor bulk-import CSVs (no API credentials needed)."""

    name: ClassVar[str] = "google_ads_editor"
    label: ClassVar[str] = "Google Ads Editor (CSV export)"
    channels: ClassVar[tuple[str, ...]] = ("google_ads",)
    docs_url: ClassVar[str] = "https://support.google.com/google-ads/editor/answer/56368"

    def export_responsive_search_ad(
        self,
        *,
        campaign: str,
        ad_group: str,
        final_url: str,
        headlines: list[str],
        descriptions: list[str],
        keywords: list[str],
        path1: str = "",
        path2: str = "",
        match_type: str = "Phrase",
    ) -> Receipt:
        out_dir = self.settings.export_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        stem = f"google_ads_{_safe_name(campaign)}_{stamp}"
        ads_path = out_dir / f"{stem}_ads.csv"
        kw_path = out_dir / f"{stem}_keywords.csv"

        ad_row: dict[str, str] = {
            "Campaign": campaign,
            "Ad group": ad_group,
            "Ad type": "Responsive search ad",
            "Final URL": final_url,
            "Path 1": path1[:15],
            "Path 2": path2[:15],
        }
        for i in range(15):
            ad_row[f"Headline {i + 1}"] = headlines[i][:30] if i < len(headlines) else ""
        for i in range(4):
            ad_row[f"Description {i + 1}"] = descriptions[i][:90] if i < len(descriptions) else ""
        _write_csv(ads_path, [ad_row])
        _write_csv(
            kw_path,
            [
                {
                    "Campaign": campaign,
                    "Ad group": ad_group,
                    "Keyword": k,
                    "Criterion Type": match_type,
                }
                for k in keywords
            ],
        )
        return Receipt(
            connector=self.name,
            action="export_responsive_search_ad",
            status="exported",
            file_paths=[str(ads_path), str(kw_path)],
            note="Import via Google Ads Editor: Account > Import > From file.",
        )


class MetaAdsExporter(Connector):
    """Writes a Meta Ads Manager bulk-import style CSV."""

    name: ClassVar[str] = "meta_ads_export"
    label: ClassVar[str] = "Meta Ads Manager (CSV export)"
    channels: ClassVar[tuple[str, ...]] = ("meta_ads",)
    docs_url: ClassVar[str] = "https://www.facebook.com/business/help/1564599797149011"

    def export_ads(self, *, campaign: str, ad_set: str, ads: list[dict[str, str]]) -> Receipt:
        out_dir = self.settings.export_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        path = out_dir / f"meta_ads_{_safe_name(campaign)}_{stamp}.csv"
        rows = [
            {
                "Campaign Name": campaign,
                "Ad Set Name": ad_set,
                "Ad Name": ad.get("name", f"Ad {i + 1}"),
                "Title": ad.get("headline", ""),
                "Body": ad.get("primary_text", ""),
                "Link Description": ad.get("description", ""),
                "Link": ad.get("url", ""),
                "Call to Action": ad.get("cta", "LEARN_MORE"),
            }
            for i, ad in enumerate(ads)
        ]
        _write_csv(path, rows)
        return Receipt(
            connector=self.name,
            action="export_ads",
            status="exported",
            file_paths=[str(path)],
            note="Review column names against your Ads Manager export template before import.",
        )


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
