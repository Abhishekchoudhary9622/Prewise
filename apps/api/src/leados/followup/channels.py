"""Pluggable outbound messaging channel adapters (Mock default, Resend optional)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class DeliveryReceipt:
    provider: str
    external_id: str
    status: str


class ChannelAdapter(Protocol):
    adapter_name: str

    async def send(
        self,
        *,
        channel: str,
        recipient: str | None,
        body: str,
        metadata: dict[str, Any],
    ) -> DeliveryReceipt: ...


class MockChannelAdapter:
    """Safe structured mock adapter recording deliveries without external side effects."""

    adapter_name = "mock"

    def __init__(self) -> None:
        self.sent_log: list[dict[str, Any]] = []

    async def send(
        self,
        *,
        channel: str,
        recipient: str | None,
        body: str,
        metadata: dict[str, Any],
    ) -> DeliveryReceipt:
        ext_id = f"mock_{channel}_{uuid.uuid4().hex[:12]}"
        self.sent_log.append(
            {
                "external_id": ext_id,
                "channel": channel,
                "recipient": recipient,
                "body": body,
                "metadata": metadata,
            }
        )
        return DeliveryReceipt(provider="mock", external_id=ext_id, status="sent")
