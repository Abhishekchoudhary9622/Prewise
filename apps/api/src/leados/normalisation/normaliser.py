"""Inbound normalisation and canonical identity key extraction."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any

from leados.normalisation.schemas import (
    Channel,
    IdentityKey,
    NormalisedEvent,
    WebsiteFormSubmission,
)

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
WHITESPACE_RE = re.compile(r"\s+")
NON_DIGIT_PLUS_RE = re.compile(r"[^\d+]")
EMAIL_BASIC_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def sanitise_text(raw: str, max_length: int = 4000) -> str:
    cleaned = CONTROL_CHARS_RE.sub("", raw or "")
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n").strip()
    return cleaned[:max_length]


def normalise_email(raw: str | None) -> str | None:
    if not raw:
        return None
    val = raw.strip().lower()
    return val if EMAIL_BASIC_RE.match(val) else None


def normalise_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    stripped = NON_DIGIT_PLUS_RE.sub("", raw.strip())
    digits = stripped.lstrip("+")
    if len(digits) < 7 or len(digits) > 15:
        return None
    return f"+{digits}" if stripped.startswith("+") or len(digits) >= 11 else digits


def normalise_name(raw: str | None) -> str | None:
    if not raw:
        return None
    val = WHITESPACE_RE.sub(" ", raw.strip())
    return val[:140] if val else None


def compute_payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_identity_keys(
    *,
    channel: Channel,
    email: str | None = None,
    phone: str | None = None,
    instagram_id: str | None = None,
    external_id: str | None = None,
) -> list[IdentityKey]:
    keys: list[IdentityKey] = []
    seen: set[tuple[str, str]] = set()

    def _add(id_type: str, raw_val: str | None) -> None:
        if not raw_val:
            return
        val = raw_val.strip().lower()
        if not val or (id_type, val) in seen:
            return
        seen.add((id_type, val))
        keys.append(IdentityKey(identity_type=id_type, identity_value=val, channel=channel))

    _add("email", email)
    _add("phone", phone)
    _add("instagram_id", instagram_id)
    _add("external_id", external_id)
    return keys


def normalise_website_form(
    submission: WebsiteFormSubmission,
    *,
    header_idempotency_key: str | None = None,
) -> NormalisedEvent:
    raw_payload = submission.model_dump(mode="json")
    payload_hash = compute_payload_hash(raw_payload)
    email = normalise_email(submission.email)
    phone = normalise_phone(submission.phone)
    full_name = normalise_name(submission.full_name)
    company = normalise_name(submission.company_name)

    parts = [sanitise_text(submission.message)]
    if submission.role_title:
        parts.append(f"Role: {sanitise_text(submission.role_title, 120)}")
    if submission.budget_hint:
        parts.append(f"Budget: {sanitise_text(submission.budget_hint, 120)}")
    if submission.timeline_hint:
        parts.append(f"Timeline: {sanitise_text(submission.timeline_hint, 120)}")
    combined_message = "\n".join(p for p in parts if p)

    provider_event_id = submission.submission_id or None
    idempotency_key = (
        header_idempotency_key
        or (f"web_form:{provider_event_id}" if provider_event_id else f"web_form:{payload_hash}")
    )

    identities = build_identity_keys(
        channel=Channel.WEB_FORM,
        email=email,
        phone=phone,
    )

    return NormalisedEvent(
        channel=Channel.WEB_FORM,
        provider_event_id=provider_event_id,
        idempotency_key=idempotency_key,
        payload_hash=payload_hash,
        full_name=full_name,
        email=email,
        phone=phone,
        company_name=company,
        message_text=combined_message,
        raw_payload=raw_payload,
        identities=identities,
        received_at=datetime.now(UTC),
        metadata={
            "source_url": submission.source_url,
            "role_title": submission.role_title,
            "budget_hint": submission.budget_hint,
            "timeline_hint": submission.timeline_hint,
        },
    )


def normalise_instagram_webhook(
    payload: dict[str, Any],
    *,
    header_idempotency_key: str | None = None,
) -> list[NormalisedEvent]:
    """Parse Meta/Instagram-style messaging webhook into canonical NormalisedEvents.

    Supports both full Meta `entry[].messaging[]` envelopes and simplified
    single-event payloads for clean testing/simulation.
    """
    events: list[NormalisedEvent] = []

    if "entry" in payload and isinstance(payload["entry"], list):
        for entry in payload["entry"]:
            messaging_items = entry.get("messaging", []) if isinstance(entry, dict) else []
            for item in messaging_items:
                msg = item.get("message", {}) if isinstance(item, dict) else {}
                text = msg.get("text") or ""
                sender = item.get("sender", {}) if isinstance(item, dict) else {}
                sender_id = str(sender.get("id") or "").strip() or None
                mid = str(msg.get("mid") or "").strip() or None
                profile_name = item.get("sender_name") or item.get("username")
                profile_email = normalise_email(item.get("email"))
                profile_phone = normalise_phone(item.get("phone"))
                company = normalise_name(item.get("company_name"))
                raw_item = {"entry_id": entry.get("id"), "messaging": item}
                payload_hash = compute_payload_hash(raw_item)
                idemp = (
                    header_idempotency_key
                    or (f"ig:{mid}" if mid else f"ig:{payload_hash}")
                )
                events.append(
                    NormalisedEvent(
                        channel=Channel.INSTAGRAM,
                        provider_event_id=mid,
                        idempotency_key=idemp,
                        payload_hash=payload_hash,
                        full_name=normalise_name(profile_name),
                        email=profile_email,
                        phone=profile_phone,
                        company_name=company,
                        instagram_id=sender_id,
                        message_text=sanitise_text(text),
                        raw_payload=raw_item,
                        identities=build_identity_keys(
                            channel=Channel.INSTAGRAM,
                            email=profile_email,
                            phone=profile_phone,
                            instagram_id=sender_id,
                        ),
                        received_at=datetime.now(UTC),
                        metadata={"username": item.get("username")},
                    )
                )
        return events

    # Simplified IG-style event fallback
    sender_id = str(payload.get("sender_id") or payload.get("instagram_id") or "").strip() or None
    event_id = str(payload.get("event_id") or payload.get("mid") or "").strip() or None
    email = normalise_email(payload.get("email"))
    phone = normalise_phone(payload.get("phone"))
    payload_hash = compute_payload_hash(payload)
    idemp = (
        header_idempotency_key
        or (f"ig:{event_id}" if event_id else f"ig:{payload_hash}")
    )
    events.append(
        NormalisedEvent(
            channel=Channel.INSTAGRAM,
            provider_event_id=event_id,
            idempotency_key=idemp,
            payload_hash=payload_hash,
            full_name=normalise_name(payload.get("full_name") or payload.get("sender_name")),
            email=email,
            phone=phone,
            company_name=normalise_name(payload.get("company_name")),
            instagram_id=sender_id,
            message_text=sanitise_text(str(payload.get("text") or payload.get("message") or "")),
            raw_payload=payload,
            identities=build_identity_keys(
                channel=Channel.INSTAGRAM,
                email=email,
                phone=phone,
                instagram_id=sender_id,
            ),
            received_at=datetime.now(UTC),
            metadata={"username": payload.get("username")},
        )
    )
    return events
