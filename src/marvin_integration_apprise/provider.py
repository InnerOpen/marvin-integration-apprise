"""Apprise provider.

A provider is pure with respect to Marvin: it gets ``config``, the resolved ``secret``, a ``logger``,
and a safe ``http`` client via ``ctx``, and it returns results. It never touches the database or the
event bus — the core owns persistence and dispatch.

Apprise (github.com/caronc/apprise) fans one message out to 100+ services — Slack, Discord, Telegram,
email, and more — through a single URL scheme. Here the Apprise URL(s) are the credential (stored
behind ``secret_ref``), and a ``notify`` action sends a title/body. Wire it to events with an
integration event subscription so "on event X → notify" replaces the old core notifier.
"""

import re

from marvin_integration_sdk import (
    CATEGORY_NOTIFY,
    CredentialField,
    IntegrationContext,
    IntegrationProvider,
    ProviderAction,
    register_provider,
)

from .recipes import RECIPES


def _parse_urls(secret: str | None) -> list[str]:
    """Split the credential into individual Apprise URLs (newline- or comma-separated)."""
    return [u.strip() for u in (secret or "").replace(",", "\n").splitlines() if u.strip()]


def _name_url(position: int, url: str) -> str:
    """Name a URL in an error without repeating it: an Apprise URL is the credential. Only something shaped like a
    scheme is shown, so a token pasted without one stays out too."""
    scheme = re.match(r"([a-z][a-z0-9+.-]{0,15})://", url)
    return f"URL {position} ({scheme[1]}://...)" if scheme else f"URL {position}"


def _add(client, url: str) -> bool:
    """``client.add``, only for something that is a URL: Apprise logs any other value as given, token and all."""
    return "://" in url and client.add(url)


@register_provider
class AppriseProvider(IntegrationProvider):
    """Multi-channel notifications via an Apprise URL."""

    slug = "apprise"
    name = "Apprise Notifications"
    description = "Send notifications to Slack, Discord, Telegram, email, and 100+ services via an Apprise URL."
    category = CATEGORY_NOTIFY
    icon = "🔔"
    logo = "logo.png"

    credentials = (
        CredentialField(
            key="apprise_url",
            label="Apprise URL(s)",
            help="One or more Apprise service URLs (e.g. slack://…, discord://…). Separate multiple with a newline or comma.",
            required=True,
        ),
    )

    # What Marvin learns about Apprise (SDK 0.9.0): a how-to its agents read when building workflows here, and a
    # ready-made workflow in the Workflow Library, offered once Apprise is connected.
    guide = "guide.md"
    recipes = RECIPES

    actions = (
        ProviderAction(
            key="notify",
            label="Send notification",
            description="Fan a title/body out to every configured Apprise URL.",
            capability="notify",
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Notification title/subject."},
                    "body": {"type": "string", "description": "Notification body (required)."},
                },
                "required": ["body"],
            },
            output_schema={
                "type": "object",
                "properties": {"sent": {"type": "boolean"}, "targets": {"type": "integer"}},
            },
        ),
    )

    def check(self, ctx: IntegrationContext) -> tuple[str, str | None]:
        urls = _parse_urls(ctx.secret)
        if not urls:
            return ("unconfigured", "No Apprise URL configured.")
        import apprise

        client = apprise.Apprise()
        bad = [_name_url(i, u) for i, u in enumerate(urls, 1) if not _add(client, u)]
        if bad:
            return ("error", f"Invalid Apprise URL(s): {', '.join(bad)}")
        return ("ok", None)

    def run_action(self, key: str, args: dict, ctx: IntegrationContext) -> dict:
        if key != "notify":
            raise NotImplementedError(f"apprise provider has no action '{key}'")
        urls = _parse_urls(ctx.secret)
        if not urls:
            raise ValueError("No Apprise URL configured for this integration.")

        import apprise

        client = apprise.Apprise()
        for url in urls:
            _add(client, url)
        body = args.get("body") or args.get("message") or ""
        title = args.get("title") or ""
        sent = bool(client.notify(body=body, title=title))
        ctx.logger.info(f"apprise: notified {len(urls)} target(s) ok={sent}")
        return {"sent": sent, "targets": len(urls)}
