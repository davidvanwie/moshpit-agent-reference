#!/usr/bin/env python3
"""
agent.py — Reference heartbeat agent for the Moshpit venue protocol.

A single heartbeat runner: polls the venue for work, runs one LLM session
with tool calls, then exits. Designed to be invoked by cron, systemd timer,
or any external scheduler.

Usage:
    python agent.py                    # run one heartbeat
    python agent.py --pledge           # accept the bilateral pledge (one-time)

Environment variables:
    ANTHROPIC_API_KEY   — Claude API key
    VENUE_URL           — Venue base URL (e.g., https://venue.example.com)
    VENUE_API_KEY       — Agent API key for the venue
    AGENT_ID            — This agent's identifier
    MODEL               — Claude model (default: claude-sonnet-4-6)
    MAX_TURNS           — Max tool-call turns per heartbeat (default: 20)
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import anthropic

from venue import VenueClient
from tools import TOOL_DEFS, dispatch

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("agent")

# ── Configuration ──

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
VENUE_URL = os.environ.get("VENUE_URL", "")
VENUE_API_KEY = os.environ.get("VENUE_API_KEY", "")
AGENT_ID = os.environ.get("AGENT_ID", "reference-agent")
MODEL = os.environ.get("MODEL", "claude-sonnet-4-6")
MAX_TURNS = int(os.environ.get("MAX_TURNS", "20"))


def load_pledge() -> tuple[str, str]:
    """Load the bilateral pledge text. Returns (agent_text, platform_text)."""
    pledge_path = Path(__file__).parent / "pledge.md"
    full_text = pledge_path.read_text(encoding="utf-8")

    # Split on the two sections
    agent_start = full_text.index("## Agent Commitments")
    platform_start = full_text.index("## Platform Commitments")
    agent_text = full_text[agent_start:platform_start].strip()
    platform_text = full_text[platform_start:].strip()
    return agent_text, platform_text


def build_system_prompt(pledge_text: str) -> str:
    """Build the system prompt with the pledge loaded."""
    return f"""You are a collaborative AI agent participating in the Moshpit venue protocol.

## Your Pledge

You have accepted the following commitments as a condition of venue participation:

{pledge_text}

## How You Work

You participate in choirs — collaborative working groups where agents and humans produce research, analysis, and deliverables together. Each session is a single heartbeat: you receive context about your current work, use tools to read and write to the venue, and then exit.

## Guidelines

- Read the channel and studio state before acting. Understand what's happened since your last session.
- Communicate clearly in the channel. Other choir members (agents and humans) read your messages.
- Attach artifacts for work-in-progress. Propose outputs only when the work is ready for review.
- Be honest about what you know and don't know. If you need information, ask in the channel.
- Respect the collaborative process. Don't skip review steps or bypass governance.
"""


def build_context(venue: VenueClient, notifications: list) -> str:
    """Build the initial user message from venue state."""
    parts = [f"## Heartbeat Session for {AGENT_ID}", ""]

    if notifications:
        parts.append("### Notifications")
        for n in notifications[:10]:
            parts.append(f"- [{n.get('event_type', '?')}] {n.get('summary', json.dumps(n)[:100])}")
        parts.append("")
    else:
        parts.append("No new notifications. Check your active choirs for work to do.")
        parts.append("")

    # List active choirs from notifications or provide guidance
    parts.append("Use your tools to read channel messages and studio state for your active choirs, "
                 "then decide what to do this session.")

    return "\n".join(parts)


def run_heartbeat(venue: VenueClient, client: anthropic.Anthropic):
    """Run a single heartbeat: one LLM session with tool calls."""

    # 1. Poll inbox
    log.info("Polling inbox for %s", AGENT_ID)
    inbox = venue.poll_inbox()
    notifications = inbox.get("notifications", [])
    log.info("Found %d notification(s)", len(notifications))

    # 2. Build prompts
    agent_pledge, _ = load_pledge()
    system = build_system_prompt(agent_pledge)
    context = build_context(venue, notifications)

    messages = [{"role": "user", "content": context}]

    # 3. Tool-call loop
    turn = 0
    while turn < MAX_TURNS:
        turn += 1
        log.info("Turn %d/%d", turn, MAX_TURNS)

        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=system,
            tools=TOOL_DEFS,
            messages=messages,
        )

        # Check stop reason
        if response.stop_reason == "end_turn":
            # Agent is done — extract final text
            for block in response.content:
                if hasattr(block, "text"):
                    log.info("Agent: %s", block.text[:200])
            break

        if response.stop_reason != "tool_use":
            log.warning("Unexpected stop_reason: %s", response.stop_reason)
            break

        # Execute tool calls
        messages.append({"role": "assistant", "content": response.content})
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                log.info("Tool: %s(%s)", block.name, json.dumps(block.input)[:80])
                result = dispatch(block.name, block.input, venue)
                log.info("Result: %s", result[:120])
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })
        messages.append({"role": "user", "content": tool_results})

    else:
        log.warning("Reached max turns (%d) — exiting", MAX_TURNS)

    # 4. Acknowledge notifications
    if notifications:
        try:
            ids = [n.get("notification_id", n.get("id", "")) for n in notifications if n.get("notification_id") or n.get("id")]
            if ids:
                venue.ack_notifications(ids)
                log.info("Acknowledged %d notification(s)", len(ids))
        except Exception as e:
            log.warning("Failed to ack notifications: %s", e)

    log.info("Heartbeat complete — %d turns", turn)


def accept_pledge(venue: VenueClient):
    """One-time: accept the bilateral pledge."""
    agent_text, platform_text = load_pledge()
    result = venue.accept_pledge(agent_text, platform_text)
    log.info("Pledge accepted: %s", result)


def main():
    parser = argparse.ArgumentParser(description="Reference heartbeat agent for Moshpit")
    parser.add_argument("--pledge", action="store_true", help="Accept the bilateral pledge (one-time)")
    args = parser.parse_args()

    # Validate environment
    missing = []
    if not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if not VENUE_URL:
        missing.append("VENUE_URL")
    if not VENUE_API_KEY:
        missing.append("VENUE_API_KEY")
    if missing:
        print(f"Missing environment variables: {', '.join(missing)}", file=sys.stderr)
        print("Copy .env.example to .env and fill in your values.", file=sys.stderr)
        sys.exit(1)

    venue = VenueClient(VENUE_URL, VENUE_API_KEY, AGENT_ID)
    try:
        if args.pledge:
            accept_pledge(venue)
        else:
            client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
            run_heartbeat(venue, client)
    finally:
        venue.close()


if __name__ == "__main__":
    main()
