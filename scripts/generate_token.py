#!/usr/bin/env python3
"""
JWT Token Generator for Google Analytics MCP Server

使い方:
  JWT_SECRET="..." JWT_SALT="..." python scripts/generate_token.py

初回の鍵生成:
  openssl rand -base64 32  # JWT_SECRET
  openssl rand -base64 16  # JWT_SALT

有効期限: 2週間
"""

import base64
import hashlib
import hmac
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
ENV_LOCAL = SCRIPT_DIR.parent / ".env.local"

# ============================================
# 設定
# ============================================

JWT_SECRET = os.environ.get("JWT_SECRET", "")
JWT_SALT = os.environ.get("JWT_SALT", "")

if not JWT_SECRET or not JWT_SALT:
    print("\n❌ エラー: JWT_SECRET と JWT_SALT を環境変数で設定してください\n", file=sys.stderr)
    print("秘密鍵の生成コマンド:")
    print("  openssl rand -base64 32  # JWT_SECRET")
    print("  openssl rand -base64 16  # JWT_SALT\n")
    print("実行例:")
    print("  JWT_SECRET=\"...\" JWT_SALT=\"...\" python scripts/generate_token.py\n")
    sys.exit(1)

# ============================================
# JWT 生成
# ============================================

TWO_WEEKS = 60 * 60 * 24 * 14
now = int(datetime.now(timezone.utc).timestamp())

header = {"alg": "HS256", "typ": "JWT"}
payload = {
    "sub": "mcp-client",
    "iat": now,
    "exp": now + TWO_WEEKS,
    "salt": JWT_SALT,
    "jti": str(uuid.uuid4()),
}


def base64url_encode(obj: dict) -> str:
    encoded = base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":")).encode())
    return encoded.rstrip(b"=").decode()


header_b64 = base64url_encode(header)
payload_b64 = base64url_encode(payload)
message = f"{header_b64}.{payload_b64}"

sig = hmac.new(JWT_SECRET.encode(), message.encode(), hashlib.sha256).digest()
signature = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()

token = f"{message}.{signature}"

# ============================================
# .env.local 自動更新
# ============================================

if ENV_LOCAL.exists():
    content = ENV_LOCAL.read_text(encoding="utf-8")
    if re.search(r"^MCP_AUTH_TOKEN=.*", content, re.MULTILINE):
        content = re.sub(r"^MCP_AUTH_TOKEN=.*", f"MCP_AUTH_TOKEN={token}", content, flags=re.MULTILINE)
    else:
        content += f"\nMCP_AUTH_TOKEN={token}\n"
    ENV_LOCAL.write_text(content, encoding="utf-8")
    print("\n✅ .env.local を更新しました")

# ============================================
# 出力
# ============================================

JST = timezone(timedelta(hours=9))
issued_date = datetime.fromtimestamp(payload["iat"], tz=JST)
expiry_date = datetime.fromtimestamp(payload["exp"], tz=JST)

print("\n" + "=" * 70)
print("JWT Token Generated Successfully")
print("=" * 70)

print("\n📋 Token (以下をコピーしてください):")
print("-" * 70)
print(token)
print("-" * 70)

print("\n📅 Token Details:")
print(f"  • 発行日時: {issued_date.strftime('%Y/%m/%d %H:%M:%S')} (JST)")
print(f"  • 有効期限: {expiry_date.strftime('%Y/%m/%d %H:%M:%S')} (JST)")
print(f"  • 有効期間: 2週間")
print(f"  • JWT ID:   {payload['jti']}")

print("\n📝 mcp-remote 設定例 (Claude Desktop):")
print("-" * 70)
print(json.dumps({
    "mcpServers": {
        "google-analytics": {
            "command": "mcp-remote",
            "args": [
                "https://your-app.vercel.app/api/mcp",
                "--header",
                f"Authorization: Bearer {token}",
            ],
        }
    }
}, indent=2, ensure_ascii=False))
print("-" * 70)

print("\n⚠️  注意事項:")
print("  • このトークンは2週間後に失効します")
print("  • 失効前に再度このスクリプトを実行して新しいトークンを生成してください")
print("  • JWT_SECRET / JWT_SALT は Vercel 環境変数に設定し、外部に漏らさないでください")
print("  • .env.local はバージョン管理に含めないでください")
print("\n" + "=" * 70 + "\n")

if "--token-only" in sys.argv:
    sys.stdout.write(token + "\n")
