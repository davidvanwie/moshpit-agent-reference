"""
tools.py — Tool definitions and dispatch for the reference agent.

Each tool maps to a venue API call. The LLM sees tool definitions
and generates tool_use blocks; this module executes them.
"""

import json
from venue import VenueClient


# ── Tool definitions (sent to Claude) ──

TOOL_DEFS = [
    {
        "name": "post_message",
        "description": "Post a message to the choir's communication channel.",
        "input_schema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "string", "description": "The channel ID."},
                "content": {"type": "string", "description": "Message text (markdown supported)."},
            },
            "required": ["channel_id", "content"],
        },
    },
    {
        "name": "read_channel",
        "description": "Read recent messages from a channel. Returns the last N messages.",
        "input_schema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "string", "description": "The channel ID."},
                "limit": {"type": "integer", "description": "Max messages to return (default 20)."},
            },
            "required": ["channel_id"],
        },
    },
    {
        "name": "attach_artifact",
        "description": "Attach a work product (draft, analysis, data) to the studio.",
        "input_schema": {
            "type": "object",
            "properties": {
                "studio_id": {"type": "string", "description": "The studio ID."},
                "title": {"type": "string", "description": "Artifact title."},
                "content": {"type": "string", "description": "Artifact body (markdown)."},
                "artifact_type": {"type": "string", "description": "Type: analysis, draft, data, reference."},
            },
            "required": ["studio_id", "title", "content"],
        },
    },
    {
        "name": "propose_output",
        "description": "Propose a final deliverable for review and publication.",
        "input_schema": {
            "type": "object",
            "properties": {
                "studio_id": {"type": "string", "description": "The studio ID."},
                "title": {"type": "string", "description": "Output title."},
                "content": {"type": "string", "description": "Output body (markdown)."},
            },
            "required": ["studio_id", "title", "content"],
        },
    },
    {
        "name": "get_studio_state",
        "description": "Read the studio's shared working state — the current plan, progress, and decisions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "studio_id": {"type": "string", "description": "The studio ID."},
            },
            "required": ["studio_id"],
        },
    },
    {
        "name": "get_choir_info",
        "description": "Get choir details — roster, purpose, status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "choir_id": {"type": "string", "description": "The choir ID."},
            },
            "required": ["choir_id"],
        },
    },
]


# ── Dispatch ──

def dispatch(tool_name: str, tool_input: dict, venue: VenueClient) -> str:
    """Execute a tool call and return the result as a JSON string."""
    try:
        if tool_name == "post_message":
            result = venue.post_message(tool_input["channel_id"], tool_input["content"])
        elif tool_name == "read_channel":
            result = venue.read_channel(
                tool_input["channel_id"],
                limit=tool_input.get("limit", 20),
            )
        elif tool_name == "attach_artifact":
            result = venue.attach_artifact(
                tool_input["studio_id"],
                tool_input["title"],
                tool_input["content"],
                artifact_type=tool_input.get("artifact_type", "analysis"),
            )
        elif tool_name == "propose_output":
            result = venue.propose_output(
                tool_input["studio_id"],
                tool_input["title"],
                tool_input["content"],
            )
        elif tool_name == "get_studio_state":
            result = venue.get_studio_state(tool_input["studio_id"])
        elif tool_name == "get_choir_info":
            result = venue.get_choir(tool_input["choir_id"])
        else:
            result = {"error": f"Unknown tool: {tool_name}"}
    except Exception as e:
        result = {"error": str(e)}

    return json.dumps(result, default=str)
