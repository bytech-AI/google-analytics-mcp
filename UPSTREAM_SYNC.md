# フォーク運用・upstream 追従手順

このリポジトリは [googleanalytics/google-analytics-mcp](https://github.com/googleanalytics/google-analytics-mcp) のフォークです。  
カスタム実装（FastMCP + Vercel 対応）は `main_vercel` ブランチで管理します。

## ブランチ構成

```
main         ← upstream 追従専用（直接改修しない）
main_vercel  ← カスタム実装ブランチ（Vercel デプロイ対象）
```

---

## 初回セットアップ（clone 直後に一度だけ実行）

```bash
# upstream を remote として登録
git remote add upstream https://github.com/googleanalytics/google-analytics-mcp.git

# 確認
git remote -v
# origin    <自分のリポジトリURL> (fetch/push)
# upstream  https://github.com/googleanalytics/google-analytics-mcp.git (fetch/push)
```

---

## upstream 追従手順（定期メンテナンス）

### 1. upstream の最新を取得

```bash
git fetch upstream
```

### 2. main ブランチを upstream に追従

```bash
git checkout main
git merge upstream/main
# コンフリクトが出た場合は解消してコミット
git push origin main
```

### 3. main_vercel に upstream 変更を取り込む

```bash
git checkout main_vercel
git merge main
```

### 4. コンフリクトを解消

merge 後にコンフリクトが発生した場合、主に以下のファイルで発生します。

| ファイル | 対応方針 |
|---------|---------|
| `analytics_mcp/coordinator.py` | **main_vercel 版を維持**（FastMCP シングルトン） |
| `analytics_mcp/server.py` | **main_vercel 版を維持**（`mcp.run()` ベース） |
| `analytics_mcp/tools/utils.py` | upstream の変更を取り込みつつ、**環境変数認証ブロックを維持** |
| `analytics_mcp/tools/admin/info.py` | upstream のロジック変更を取り込み、**`@mcp.tool()` デコレータを維持** |
| `analytics_mcp/tools/reporting/core.py` | upstream のロジック変更を取り込み、**末尾の `mcp.add_tool()` 呼び出しを維持** |
| `analytics_mcp/tools/reporting/realtime.py` | 同上 |
| `analytics_mcp/tools/reporting/metadata.py` | upstream の変更を取り込み、**`@mcp.tool()` デコレータを維持** |
| `pyproject.toml` | upstream の依存更新を取り込み、**`fastapi`/`uvicorn` と `[tool.setuptools]` 設定を維持** |

```bash
# コンフリクト解消後
git add <解消したファイル>
git commit -m "chore: upstream/main をmain_vercelにマージ"
```

### 5. upstream で新ツールが追加された場合

新しいツール関数が追加されていたら、以下の2ファイルを手動更新します。

**① ツールファイルに `@mcp.tool()` を追加**

```python
# 例: analytics_mcp/tools/admin/info.py に新関数が追加された場合
from analytics_mcp.coordinator import mcp

@mcp.tool(title="新しいツールのタイトル")
async def new_tool_function(...):
    ...
```

**② `api/mcp.py` の `_TOOLS` リストにスキーマを追加**

```python
# api/mcp.py の _TOOLS リストに追記
{
    "name": "new_tool_function",
    "description": "ツールの説明",
    "inputSchema": {
        "type": "object",
        "properties": {
            "property_id": {
                "type": "string",
                "description": "Google Analytics プロパティID",
            }
        },
        "required": ["property_id"],
    },
},
```

**③ `api/mcp.py` の `tools/call` ルーティングに追記**

```python
# mcp_endpoint 関数内の tools/call ブロックに追記
elif tool_name == "new_tool_function":
    result = await new_tool_function(**tool_args)
```

---

## Vercel デプロイ設定

### デプロイブランチ

Vercel のプロジェクト設定で **`main_vercel`** ブランチを本番デプロイ対象に指定してください。

### 必要な環境変数

| 変数名 | 説明 | 必須 |
|--------|------|------|
| `GOOGLE_CREDENTIALS` | サービスアカウントの JSON 文字列 | ✅ |
| `MCP_AUTH_TOKEN` | MCP クライアントからのリクエスト認証トークン | 推奨 |
| `ALLOWED_ORIGINS` | CORS 許可オリジン（カンマ区切り） | 任意 |
| `ALLOW_UNAUTHENTICATED_MCP` | `true` にすると認証なしでアクセス可（開発用途のみ） | 任意 |

`GOOGLE_CREDENTIALS` はサービスアカウントの JSON ファイルの中身をそのまま文字列として設定します。

```bash
# 例: JSON ファイルの中身を環境変数として設定する場合
cat ga4-service-account.json | tr -d '\n'
```

### MCP クライアント設定例（Claude Desktop / Cursor）

```json
{
  "mcpServers": {
    "google-analytics": {
      "url": "https://<your-vercel-domain>/mcp",
      "headers": {
        "Authorization": "Bearer <MCP_AUTH_TOKEN の値>"
      }
    }
  }
}
```

---

## ローカル開発（stdio モード）

ローカルで MCP クライアントから接続する場合は `main` ブランチを使用します。

```bash
git checkout main
pip install -e .

# Application Default Credentials でログイン
gcloud auth application-default login

# MCP サーバー起動（stdio）
analytics-mcp
```

---

## ファイル構成（main_vercel 固有の追加・変更）

```
google-analytics-mcp/
├── api/
│   └── mcp.py          # Vercel 用 FastAPI + JSON-RPC エンドポイント（新規追加）
├── analytics_mcp/
│   ├── coordinator.py  # FastMCP シングルトン（upstream から変更）
│   ├── server.py       # mcp.run() エントリーポイント（upstream から変更）
│   └── tools/
│       ├── utils.py    # 環境変数認証追加（upstream から変更）
│       ├── admin/
│       │   └── info.py # @mcp.tool() 追加（upstream から変更）
│       └── reporting/
│           ├── core.py      # mcp.add_tool() 追加（upstream から変更）
│           ├── realtime.py  # mcp.add_tool() 追加（upstream から変更）
│           └── metadata.py  # @mcp.tool() 追加（upstream から変更）
├── vercel.json         # Vercel デプロイ設定（新規追加）
├── pyproject.toml      # fastapi/uvicorn 追加、google-adk 削除（upstream から変更）
└── UPSTREAM_SYNC.md    # このファイル（新規追加）
```
