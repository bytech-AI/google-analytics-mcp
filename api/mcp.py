#!/usr/bin/env python3
"""
Vercel API endpoint for Google Analytics MCP Server.
Provides the MCP (Model Context Protocol) server over HTTP for remote access.
"""

import json
import logging
import os
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from analytics_mcp.tools.utils import _create_credentials

logger = logging.getLogger(__name__)

app = FastAPI(title="Google Analytics MCP Server", version="1.0.0")

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["POST", "GET"],
    allow_headers=["Authorization", "Content-Type", "MCP-Protocol-Version", "Mcp-Session-Id"],
)


def _is_authorized(request: Request) -> bool:
    expected_token = os.getenv("MCP_AUTH_TOKEN")
    if not expected_token:
        return os.getenv("ALLOW_UNAUTHENTICATED_MCP", "").lower() == "true"

    auth_header = request.headers.get("authorization", "")
    token = auth_header.removeprefix("Bearer ").strip()
    api_key = request.headers.get("x-api-key", "").strip()
    return token == expected_token or api_key == expected_token


def _origin_is_allowed(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return True
    return origin in ALLOWED_ORIGINS


def _jsonrpc_error(request_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def _tool_result(result: Any) -> Dict[str, Any]:
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(result, ensure_ascii=False),
            }
        ]
    }


# ------------------------------------------------------------------ #
# Tool implementations
# ------------------------------------------------------------------ #

from analytics_mcp.tools.admin.info import (
    get_account_summaries,
    list_google_ads_links,
    get_property_details,
    list_property_annotations,
)
from analytics_mcp.tools.reporting.core import run_report
from analytics_mcp.tools.reporting.realtime import run_realtime_report
from analytics_mcp.tools.reporting.metadata import get_custom_dimensions_and_metrics

# ------------------------------------------------------------------ #
# Tool registry for tools/list
# ------------------------------------------------------------------ #

_TOOLS = [
    {
        "name": "get_account_summaries",
        "description": "Retrieves information about the user's Google Analytics accounts and properties.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "list_google_ads_links",
        "description": "Returns a list of links to Google Ads accounts for a property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "The Google Analytics property ID (number or 'properties/<number>').",
                }
            },
            "required": ["property_id"],
        },
    },
    {
        "name": "get_property_details",
        "description": "Returns details about a Google Analytics property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "The Google Analytics property ID (number or 'properties/<number>').",
                }
            },
            "required": ["property_id"],
        },
    },
    {
        "name": "list_property_annotations",
        "description": (
            "Returns annotations for a property. "
            "Annotations are notes on GA4 for specific dates or periods, "
            "used to record releases, campaign launches, or traffic changes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "The Google Analytics property ID (number or 'properties/<number>').",
                }
            },
            "required": ["property_id"],
        },
    },
    {
        "name": "run_report",
        "description": (
            "Runs a Google Analytics Data API report. "
            "Field names must be in snake_case (protobuf format). "
            "Use get_custom_dimensions_and_metrics to find custom dimensions/metrics for a property."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "The Google Analytics property ID (number or 'properties/<number>').",
                },
                "date_ranges": {
                    "type": "array",
                    "description": "List of date ranges. e.g. [{\"start_date\": \"30daysAgo\", \"end_date\": \"today\"}]",
                    "items": {
                        "type": "object",
                        "properties": {
                            "start_date": {"type": "string"},
                            "end_date": {"type": "string"},
                            "name": {"type": "string"},
                        },
                        "required": ["start_date", "end_date"],
                    },
                },
                "dimensions": {
                    "type": "array",
                    "description": "List of dimension names (standard or custom).",
                    "items": {"type": "string"},
                },
                "metrics": {
                    "type": "array",
                    "description": "List of metric names (standard or custom).",
                    "items": {"type": "string"},
                },
                "dimension_filter": {
                    "type": "object",
                    "description": "FilterExpression to apply to dimensions.",
                },
                "metric_filter": {
                    "type": "object",
                    "description": "FilterExpression to apply to metrics.",
                },
                "order_bys": {
                    "type": "array",
                    "description": "List of OrderBy objects.",
                    "items": {"type": "object"},
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of rows to return (max 250,000).",
                },
                "offset": {
                    "type": "integer",
                    "description": "Row count of the start row (0-indexed).",
                },
                "currency_code": {
                    "type": "string",
                    "description": "ISO4217 currency code, e.g. 'JPY', 'USD'.",
                },
                "return_property_quota": {
                    "type": "boolean",
                    "description": "Whether to return property quota in the response.",
                },
            },
            "required": ["property_id", "date_ranges", "dimensions", "metrics"],
        },
    },
    {
        "name": "run_realtime_report",
        "description": (
            "Runs a Google Analytics Data API realtime report. "
            "Dimensions must be realtime dimensions; custom metrics are not supported."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "The Google Analytics property ID (number or 'properties/<number>').",
                },
                "dimensions": {
                    "type": "array",
                    "description": "List of realtime dimension names.",
                    "items": {"type": "string"},
                },
                "metrics": {
                    "type": "array",
                    "description": "List of realtime metric names.",
                    "items": {"type": "string"},
                },
                "dimension_filter": {
                    "type": "object",
                    "description": "FilterExpression to apply to dimensions.",
                },
                "metric_filter": {
                    "type": "object",
                    "description": "FilterExpression to apply to metrics.",
                },
                "order_bys": {
                    "type": "array",
                    "description": "List of OrderBy objects.",
                    "items": {"type": "object"},
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of rows to return.",
                },
                "offset": {
                    "type": "integer",
                    "description": "Row count of the start row (0-indexed).",
                },
                "return_property_quota": {
                    "type": "boolean",
                    "description": "Whether to return realtime property quota in the response.",
                },
            },
            "required": ["property_id", "dimensions", "metrics"],
        },
    },
    {
        "name": "get_custom_dimensions_and_metrics",
        "description": "Returns the custom dimensions and metrics for a specific Google Analytics property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "The Google Analytics property ID (number or 'properties/<number>').",
                }
            },
            "required": ["property_id"],
        },
    },
]

# ------------------------------------------------------------------ #
# Endpoints
# ------------------------------------------------------------------ #

@app.get("/mcp")
async def mcp_stream_not_supported():
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail="SSE stream is not supported. Use POST with application/json.",
    )


@app.post("/mcp")
async def mcp_endpoint(request: Request):
    """MCP JSON-RPC endpoint compatible with Streamable HTTP transport."""
    request_id = None

    if not _origin_is_allowed(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")

    if not _is_authorized(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")

    try:
        data = await request.json()
        if not isinstance(data, dict):
            return _jsonrpc_error(None, -32600, "Invalid Request")

        method = data.get("method")
        params = data.get("params", {})
        request_id = data.get("id")
        logger.info("MCP method=%s id_present=%s", method, request_id is not None)

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {"listChanged": True}},
                    "serverInfo": {
                        "name": "Google Analytics MCP Server",
                        "version": "1.0.0",
                    },
                },
            }

        elif method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"tools": _TOOLS},
            }

        elif method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            if not isinstance(tool_args, dict):
                return _jsonrpc_error(request_id, -32602, "Tool arguments must be an object")

            try:
                if tool_name == "get_account_summaries":
                    result = await get_account_summaries()
                elif tool_name == "list_google_ads_links":
                    result = await list_google_ads_links(**tool_args)
                elif tool_name == "get_property_details":
                    result = await get_property_details(**tool_args)
                elif tool_name == "list_property_annotations":
                    result = await list_property_annotations(**tool_args)
                elif tool_name == "run_report":
                    result = await run_report(**tool_args)
                elif tool_name == "run_realtime_report":
                    result = await run_realtime_report(**tool_args)
                elif tool_name == "get_custom_dimensions_and_metrics":
                    result = await get_custom_dimensions_and_metrics(**tool_args)
                else:
                    return _jsonrpc_error(request_id, -32601, f"Unknown tool: {tool_name}")

                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": _tool_result(result),
                }

            except Exception:
                logger.exception("Tool execution failed: %s", tool_name)
                return _jsonrpc_error(request_id, -32603, "Tool execution failed")

        else:
            return _jsonrpc_error(request_id, -32601, f"Method '{method}' not found")

    except Exception:
        logger.exception("Error processing MCP request")
        return _jsonrpc_error(request_id, -32603, "Internal error")


@app.get("/")
async def root():
    return {
        "name": "Google Analytics MCP Server",
        "version": "1.0.0",
        "description": "Remote MCP server for Google Analytics Data API",
        "endpoints": {"mcp": "/mcp", "health": "/health"},
    }


@app.get("/health")
async def health_check():
    try:
        creds = _create_credentials()
        auth_ok = creds is not None
    except Exception:
        auth_ok = False

    return {
        "status": "healthy" if auth_ok else "unhealthy",
        "service": "Google Analytics MCP Server",
        "authentication_configured": auth_ok,
        "mcp_auth_configured": bool(os.getenv("MCP_AUTH_TOKEN")),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.mcp:app", host="0.0.0.0", port=8000, reload=True)
