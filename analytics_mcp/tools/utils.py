# Copyright 2025 Google LLC All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Common utilities used by the MCP server."""

import json
import os
from typing import Any, Dict

from google.analytics import admin_v1beta, data_v1beta, admin_v1alpha
from google.api_core.gapic_v1.client_info import ClientInfo
from importlib import metadata
import google.auth
import proto


def _get_package_version_with_fallback():
    """Returns the version of the package.

    Falls back to 'unknown' if the version can't be resolved.
    """
    try:
        return metadata.version("analytics-mcp")
    except Exception:
        return "unknown"


# Client information that adds a custom user agent to all API requests.
_CLIENT_INFO = ClientInfo(
    user_agent=f"analytics-mcp/{_get_package_version_with_fallback()}"
)

# Read-only scope for Analytics Admin API and Analytics Data API.
_READ_ONLY_ANALYTICS_SCOPE = (
    "https://www.googleapis.com/auth/analytics.readonly"
)


def _create_credentials() -> google.auth.credentials.Credentials:
    """Returns credentials with read-only scope.

    Priority order:
    1. GOOGLE_CREDENTIALS environment variable (JSON string)
    2. GOOGLE_SERVICE_ACCOUNT_KEY environment variable (JSON string)
    3. Application Default Credentials
    """
    for env_name in ("GOOGLE_CREDENTIALS", "GOOGLE_SERVICE_ACCOUNT_KEY"):
        credentials_json = os.getenv(env_name)
        if not credentials_json:
            continue
        try:
            from google.oauth2 import service_account

            credentials_json = credentials_json.strip()
            if not credentials_json.startswith("{"):
                raise ValueError(f"{env_name} must contain service account JSON")

            service_account_info = json.loads(credentials_json)
            return service_account.Credentials.from_service_account_info(
                service_account_info, scopes=[_READ_ONLY_ANALYTICS_SCOPE]
            )
        except Exception as e:
            print(f"Error loading credentials from {env_name}: {e}")

    try:
        credentials, _ = google.auth.default(scopes=[_READ_ONLY_ANALYTICS_SCOPE])
        return credentials
    except Exception as e:
        print(f"Error loading default credentials: {e}")
        raise RuntimeError(
            "Could not load Google Analytics credentials. "
            "Please ensure one of the following is available:\n"
            "- GOOGLE_CREDENTIALS environment variable with service account JSON\n"
            "- GOOGLE_SERVICE_ACCOUNT_KEY environment variable with service account JSON\n"
            "- Application Default Credentials (gcloud auth application-default login)"
        )


def create_admin_api_client() -> admin_v1beta.AnalyticsAdminServiceAsyncClient:
    """Returns a properly configured Google Analytics Admin API async client."""
    return admin_v1beta.AnalyticsAdminServiceAsyncClient(
        client_info=_CLIENT_INFO, credentials=_create_credentials()
    )


def create_data_api_client() -> data_v1beta.BetaAnalyticsDataAsyncClient:
    """Returns a properly configured Google Analytics Data API async client."""
    return data_v1beta.BetaAnalyticsDataAsyncClient(
        client_info=_CLIENT_INFO, credentials=_create_credentials()
    )


def create_admin_alpha_api_client() -> (
    admin_v1alpha.AnalyticsAdminServiceAsyncClient
):
    """Returns a properly configured Google Analytics Admin API (alpha) async client."""
    return admin_v1alpha.AnalyticsAdminServiceAsyncClient(
        client_info=_CLIENT_INFO, credentials=_create_credentials()
    )


def construct_property_rn(property_value: int | str) -> str:
    """Returns a property resource name in the format required by APIs."""
    property_num = None
    if isinstance(property_value, int):
        property_num = property_value
    elif isinstance(property_value, str):
        property_value = property_value.strip()
        if property_value.isdigit():
            property_num = int(property_value)
        elif property_value.startswith("properties/"):
            numeric_part = property_value.split("/")[-1]
            if numeric_part.isdigit():
                property_num = int(numeric_part)
    if property_num is None:
        raise ValueError(
            (
                f"Invalid property ID: {property_value}. "
                "A valid property value is either a number or a string starting "
                "with 'properties/' and followed by a number."
            )
        )

    return f"properties/{property_num}"


def proto_to_dict(obj: proto.Message) -> Dict[str, Any]:
    """Converts a proto message to a dictionary."""
    return type(obj).to_dict(
        obj, use_integers_for_enums=False, preserving_proto_field_name=True
    )


def proto_to_json(obj: proto.Message) -> str:
    """Converts a proto message to a JSON string."""
    return type(obj).to_json(obj, indent=None, preserving_proto_field_name=True)
