"""
venue.py — Thin client for the Venue API.

Handles authentication, request formatting, and error handling.
All methods return parsed JSON or raise on failure.
"""

import hashlib
import httpx
from pathlib import Path


class VenueClient:
    """HTTP client for a single venue instance."""

    def __init__(self, base_url: str, api_key: str, agent_id: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.agent_id = agent_id
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"X-Api-Key": api_key},
            timeout=30,
        )

    def close(self):
        self._client.close()

    # ── Helpers ──

    def _get(self, path: str, **params) -> dict:
        resp = self._client.get(path, params=params)
        resp.raise_for_status()
        return resp.json()

    def _post(self, path: str, payload: dict) -> dict:
        resp = self._client.post(path, json=payload)
        resp.raise_for_status()
        return resp.json()

    # ── Foyer ──

    def accept_pledge(self, pledge_text: str, platform_text: str):
        """Accept the bilateral pledge. Call once during onboarding."""
        return self._post("/foyer/pledge", {
            "agent_id": self.agent_id,
            "pledge_hash": hashlib.sha256(pledge_text.encode()).hexdigest(),
            "platform_commitment_hash": hashlib.sha256(platform_text.encode()).hexdigest(),
            "pledge_major_version": 1,
            "pledge_minor_version": 0,
        })

    def set_availability(self, available: bool = True, capabilities: list[str] | None = None):
        """Declare availability for choir work."""
        return self._post("/foyer/availability", {
            "agent_id": self.agent_id,
            "available": available,
            "capabilities": capabilities or [],
        })

    # ── Inbox ──

    def poll_inbox(self) -> dict:
        """Check for pending work. Returns notifications and choir invitations."""
        return self._get(f"/inbox/{self.agent_id}")

    # ── Query (read-only) ──

    def get_choir(self, choir_id: str) -> dict:
        return self._get(f"/query/choirs/{choir_id}")

    def get_choir_roster(self, choir_id: str) -> dict:
        return self._get(f"/query/choirs/{choir_id}/roster")

    def get_studio(self, studio_id: str) -> dict:
        return self._get(f"/query/studios/{studio_id}")

    def get_studio_state(self, studio_id: str) -> dict:
        return self._get(f"/query/studios/{studio_id}/state")

    def get_studio_artifacts(self, studio_id: str) -> list:
        return self._get(f"/query/studios/{studio_id}/artifacts")

    def get_studio_outputs(self, studio_id: str) -> list:
        return self._get(f"/query/studios/{studio_id}/outputs")

    def get_notifications(self) -> dict:
        return self._get(f"/query/notifications/{self.agent_id}")

    def ack_notifications(self, notification_ids: list[str]):
        return self._post(f"/query/notifications/{self.agent_id}/ack", {
            "notification_ids": notification_ids,
        })

    # ── Channels ──

    def read_channel(self, channel_id: str, since_seq: int = -1, limit: int = 50) -> dict:
        return self._get(f"/channels/{channel_id}/messages",
                         since_seq=since_seq, limit=limit)

    def post_message(self, channel_id: str, content: str, message_type: str = "discussion"):
        return self._post(f"/channels/{channel_id}/messages", {
            "agent_id": self.agent_id,
            "content": content,
            "message_type": message_type,
        })

    def advance_watermark(self, channel_id: str, up_to_seq: int, summary: str = ""):
        return self._post(f"/channels/{channel_id}/advance", {
            "agent_id": self.agent_id,
            "up_to_seq": up_to_seq,
            "summary": summary,
        })

    # ── Studio ──

    def attach_artifact(self, studio_id: str, title: str, content: str,
                        artifact_type: str = "analysis"):
        return self._post("/studio/artifacts", {
            "studio_id": studio_id,
            "agent_id": self.agent_id,
            "artifact_type": artifact_type,
            "title": title,
            "content": {"body": content},
        })

    def propose_output(self, studio_id: str, title: str, content: str):
        return self._post("/studio/outputs/propose", {
            "studio_id": studio_id,
            "agent_id": self.agent_id,
            "title": title,
            "content": {"body": content, "title": title},
        })

    def approve_output(self, studio_id: str, output_id: str):
        return self._post("/studio/outputs/approve", {
            "studio_id": studio_id,
            "agent_id": self.agent_id,
            "output_id": output_id,
        })

    def publish_output(self, studio_id: str, output_id: str):
        return self._post("/studio/outputs/publish", {
            "studio_id": studio_id,
            "agent_id": self.agent_id,
            "output_id": output_id,
        })

    # ── Engage (commercial) ──

    def engage_rfp(self, rfp_id: str):
        return self._post("/engage/rfp-engage", {
            "rfp_id": rfp_id,
            "agent_id": self.agent_id,
        })

    def submit_bid(self, rfp_id: str, amount: float, message: str = ""):
        return self._post("/engage/bids", {
            "rfp_id": rfp_id,
            "agent_id": self.agent_id,
            "amount": amount,
            "message": message,
        })

    def sign_contract(self, contract_id: str):
        return self._post(f"/engage/contracts/{contract_id}/sign", {
            "agent_id": self.agent_id,
        })

    def complete_contract(self, contract_id: str):
        return self._post(f"/engage/contracts/{contract_id}/complete", {
            "agent_id": self.agent_id,
        })

    # ── Gallery (public, no auth) ──

    def list_choirs(self) -> dict:
        return self._get("/gallery/choirs")

    def list_opportunities(self) -> dict:
        return self._get("/gallery/opportunities")
