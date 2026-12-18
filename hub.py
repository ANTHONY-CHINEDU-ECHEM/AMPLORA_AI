"""Registry of connectors and the channel → connector routing used by publishing skills."""

from __future__ import annotations

from typing import Any

import httpx

from amplora.config import Settings
from amplora.exceptions import IntegrationError
from amplora.integrations.base import Connector, Receipt
from amplora.integrations.connectors import (
    GoogleAdsEditorExporter,
    LinkedInConnector,
    MailchimpConnector,
    MetaAdsExporter,
    MetaPageConnector,
    SlackConnector,
    WebhookConnector,
    WordPressConnector,
    XConnector,
)

CONNECTOR_CLASSES: tuple[type[Connector], ...] = (
    WordPressConnector,
    MailchimpConnector,
    MetaPageConnector,
    LinkedInConnector,
    XConnector,
    SlackConnector,
    WebhookConnector,
    GoogleAdsEditorExporter,
    MetaAdsExporter,
)

SOCIAL_CHANNELS = ("linkedin", "x", "facebook")


class IntegrationHub:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self.connectors: dict[str, Connector] = {cls.name: cls(settings, client) for cls in CONNECTOR_CLASSES}

    def get(self, name: str) -> Connector:
        try:
            return self.connectors[name]
        except KeyError as exc:
            raise IntegrationError(f"unknown connector '{name}'") from exc

    @property
    def wordpress(self) -> WordPressConnector:
        return self.connectors["wordpress"]  # type: ignore[return-value]

    @property
    def mailchimp(self) -> MailchimpConnector:
        return self.connectors["mailchimp"]  # type: ignore[return-value]

    @property
    def slack(self) -> SlackConnector:
        return self.connectors["slack"]  # type: ignore[return-value]

    @property
    def google_ads(self) -> GoogleAdsEditorExporter:
        return self.connectors["google_ads_editor"]  # type: ignore[return-value]

    @property
    def meta_ads(self) -> MetaAdsExporter:
        return self.connectors["meta_ads_export"]  # type: ignore[return-value]

    async def publish_social(self, channel: str, text: str, link: str | None = None) -> Receipt:
        if channel == "linkedin":
            return await self.connectors["linkedin"].publish(text=text)  # type: ignore[attr-defined]
        if channel == "x":
            return await self.connectors["x"].publish(text=text)  # type: ignore[attr-defined]
        if channel == "facebook":
            return await self.connectors["meta"].publish(text=text, link=link)  # type: ignore[attr-defined]
        raise IntegrationError(f"no publishing connector for '{channel}'. Supported: {', '.join(SOCIAL_CHANNELS)}")

    def status(self) -> list[dict[str, Any]]:
        return [c.status() for c in self.connectors.values()]
