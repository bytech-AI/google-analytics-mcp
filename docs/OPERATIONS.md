# Google Analytics MCP Server 運用・接続ガイド（社内向け）

このドキュメントは、Vercel にホスティングされている Google Analytics MCP Server を社内メンバーが Claude Desktop / Claude Code などの MCP クライアントから利用するための **接続手順** と、サーバー管理者向けの **運用手順（環境変数管理・トークンリフレッシュ・サービスアカウントキー管理）** をまとめたものです。

- 公開エンドポイント: `https://google-analytics-mcp-eight.vercel.app/mcp`
- ヘルスチェック: `https://google-analytics-mcp-eight.vercel.app/health`
- 認証方式: 静的 Bearer トークン（`Authorization: Bearer <MCP_AUTH_TOKEN>`）
- GA 認証: サービスアカウント JSON キー（サーバー側保持）

---

## 1. システム構成

```
[Claude Desktop / Claude Code] --(stdio)--> [mcp-remote (npx)] --(HTTPS + Bearer)--> [Vercel: /mcp]
                                                                                          |
                                                                                          v
                                                                            [Google Analytics Data / Admin API]
```

- Claude Desktop / Claude Code は HTTP MCP に直接対応していないため、`mcp-remote` で stdio ⇄ HTTP をブリッジします。
- サーバー側で `MCP_AUTH_TOKEN` を検証し（[api/mcp.py](../api/mcp.py)）、通過したリクエストのみサービスアカウント認証で GA API に到達します（[analytics_mcp/tools/utils.py](../analytics_mcp/tools/utils.py)）。
- 提供ツール: `get_account_summaries` / `list_google_ads_links` / `get_property_details` / `list_property_annotations` / `run_report` / `run_realtime_report` / `get_custom_dimensions_and_metrics`

---

## 2. 利用者向け：Claude からの接続手順

### 2.1 事前準備

サーバー管理者から以下を受け取ってください。

- **MCP 認証トークン**（`MCP_AUTH_TOKEN`、ランダム文字列）

> このトークンを持っていれば、サーバー経由で社内 GA4 の閲覧データに誰でもアクセスできるようになります。Slack DM / 1Password 共有ボルトなど漏洩しにくい経路で受領してください。

Node.js v18 以上が必要です（`npx mcp-remote` を使うため）。

### 2.2 Claude Desktop 設定ファイルを開く

| OS | パス |
|---|---|
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%AppData%\Claude\claude_desktop_config.json` |

ファイルが存在しない場合は新規作成します。

### 2.3 設定を追記

```json
{
  "mcpServers": {
    "ga4": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://google-analytics-mcp-eight.vercel.app/mcp",
        "--header",
        "Authorization: Bearer <ここにトークンを貼り付け>"
      ]
    }
  }
}
```

**注意**

- `<ここにトークンを貼り付け>` を実際の `MCP_AUTH_TOKEN` に置き換える
- 既に他の `mcpServers` 設定がある場合は `ga4` キーを追加するだけで OK
- Node.js（v18+）が PC にインストールされている必要あり（`npx` を使うため）

### 2.4 Claude Code から使う場合

ユーザースコープに登録：

```bash
claude mcp add --scope user ga4 \
  npx -y mcp-remote https://google-analytics-mcp-eight.vercel.app/mcp \
  --header "Authorization: Bearer <MCP_AUTH_TOKEN>"
```

確認: `claude mcp list`

### 2.5 Claude Desktop を再起動

- 設定ファイル保存後、Claude Desktop を **完全終了 → 再起動**
- ツールアイコン（🔌 / 🔨）に `ga4` が表示されれば接続成功

### 2.6 接続確認用サンプル質問

Claude で以下のように聞いてみてください。

- 「GA4 のアカウント一覧を取得して」（→ `get_account_summaries`）
- 「プロパティ XXXXX の直近30日のセッション数を国別に教えて」（→ `run_report`）
- 「現在のリアルタイムユーザー数を教えて」（→ `run_realtime_report`）

### 2.7 困ったら：切り分け手順

| 症状 | 原因の可能性 | 対処 |
|---|---|---|
| `ga4` がツール一覧に出ない | 設定 JSON の構文エラー | JSON Linter で検証、Claude を再起動 |
| `Unauthorized` / 401 エラー | トークンの値ズレ or ローテーションされた | 管理者に最新トークンを依頼 |
| `403 Origin not allowed` | `ALLOWED_ORIGINS` の設定ミス | 管理者に連絡（通常 Claude 経由なら未設定でOK） |
| `Tool execution failed` | サービスアカウントに対象プロパティの閲覧権限がない | GA4 管理画面でサービスアカウントの権限を確認 / 管理者に依頼 |
| `npx` でエラー | Node.js 未インストール | Node.js v18+ をインストール |
| `mcp-remote` が古いトークンをキャッシュ | `~/.mcp-auth/` の残骸 | `rm -rf ~/.mcp-auth/` → Claude 再起動 |

疎通だけ確かめたい場合は、ターミナルから以下を実行：

```bash
# 認証不要（GA 認証の生死だけ確認）
curl https://google-analytics-mcp-eight.vercel.app/health

# 認証付きで tools/list
curl -X POST https://google-analytics-mcp-eight.vercel.app/mcp \
  -H "Authorization: Bearer <MCP_AUTH_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

`/health` が `"authentication_configured": true, "mcp_auth_configured": true` を返し、`tools/list` で 7 ツールが返れば接続経路は正常です。

---

## 3. 管理者向け：初期セットアップ

> 既にデプロイ済みであれば本セクションはスキップ可。

### 3.1 GCP / GA4 側の準備

1. GCP プロジェクトで **Google Analytics Data API** と **Google Analytics Admin API** を有効化
2. サービスアカウントを作成し、JSON キーをダウンロード
3. GA4 の対象プロパティ → **管理 → プロパティのアクセス管理** で、サービスアカウントのメール（`xxx@xxx.iam.gserviceaccount.com`）に **閲覧者** 以上を付与
4. 複数プロパティを参照させる場合は、各プロパティで同じ権限付与を行う

### 3.2 Vercel 環境変数

Vercel Dashboard → 該当プロジェクト → **Settings → Environment Variables** で、Production / Preview / Development の **すべての環境** に下記を登録します。

| 変数名 | 必須 | 用途 | 生成・取得方法 |
|---|---|---|---|
| `GOOGLE_CREDENTIALS` | ◎ | サービスアカウント JSON キー全文 | GCP コンソールで発行した JSON をそのまま貼り付け |
| `MCP_AUTH_TOKEN` | ◎ | クライアント認証用 Bearer トークン | `openssl rand -hex 32` |
| `ALLOWED_ORIGINS` | △ | CORS 許可オリジン（カンマ区切り）。Claude 経由のみなら未設定でOK | `https://example.com` |
| `ALLOW_UNAUTHENTICATED_MCP` | × | 設定しない（認証必須運用のため） | — |

> 環境変数を追加・変更したら **Redeploy が必須**（既存ビルドには反映されない）。

### 3.3 ローカル `.env`

ローカルで `python api/mcp.py` を起動して動作確認する場合、Vercel と同じ値を `.env` 等に保管します（推奨: 1Password などのシークレットマネージャ）。

リポジトリ直下に `.env` を作る場合の例：

```bash
# .env （絶対に git commit しない）
GOOGLE_CREDENTIALS='{"type":"service_account",...}'
MCP_AUTH_TOKEN=<openssl rand -hex 32 の値>
```

`.gitignore` に `.env` が含まれていることを必ず確認すること。

---

## 4. 管理者向け：認証トークンの発行・配布

### 4.1 発行手順

```bash
# ランダムな MCP_AUTH_TOKEN を生成
openssl rand -hex 32
```

出力された値を Vercel の `MCP_AUTH_TOKEN` に登録 → **Redeploy**。

> 本サーバーは静的 Bearer 方式のため、JWT のような有効期限はありません。失効・更新は管理者の手動ローテーションで運用します（5節）。

### 4.2 配布

現状の実装では **トークンによるユーザー識別はしていません**（同一トークンを全員で共有する運用が基本）。ただし、特定メンバーだけ即時失効させたいケースを考えると、将来的にメンバーごとに別トークンを発行・台帳管理する運用が望ましいです（その場合は `_is_authorized` を複数トークン許可へ拡張する改修が必要）。

最低限の配布チェックリスト：

- [ ] 配布先メンバーの氏名・配布日時を社内ドキュメント / 1Password 共有ボルトに記録
- [ ] Slack DM や 1Password 経由など、ログが残る&部外者から見えない経路で送付
- [ ] 「漏洩疑いがあれば即連絡」「個人で再配布しない」ルールを必ず添えて伝える

---

## 5. 管理者向け：トークンのリフレッシュ運用

### 5.1 通常リフレッシュ（推奨：3〜6か月ごと）

静的 Bearer のため、自動失効はありません。情報漏洩リスクを抑えるため定期ローテーションを推奨します。

1. カレンダーで定期リマインダーをセット（例：四半期ごと）
2. `openssl rand -hex 32` で新しい `MCP_AUTH_TOKEN` を生成
3. Vercel の `MCP_AUTH_TOKEN` を新値で更新 → **Redeploy**
4. 1Password 共有ボルトを更新
5. メンバーへ新トークンを配布
6. メンバーは `claude_desktop_config.json` の `Authorization: Bearer ...` 部分を差し替えて Claude を再起動

> 旧トークンと新トークンを並行運用する仕組みは現状ない。短時間のダウンタイムを許容するか、計画停止扱いで通知すること。

### 5.2 緊急ローテーション（漏洩疑い / 退職時）

退職・異動メンバーが出た場合や、トークンの漏洩疑いがある場合は **即時ローテーション** を実施します。

1. `openssl rand -hex 32` で新トークンを生成
2. Vercel の `MCP_AUTH_TOKEN` を即座に新値で上書き → **Redeploy**
3. 旧トークンは Redeploy 完了時点で全ユーザー無効化
4. 残メンバーに新トークンを再配布
5. Vercel の Logs で旧トークン使用時の異常アクセスを確認

### 5.3 サービスアカウントキー（`GOOGLE_CREDENTIALS`）のリフレッシュ

GCP 側のアクセストークンは google-auth ライブラリが自動でリフレッシュするため、通常運用では手動操作不要です。ただし **JSON キー自体** は人間が管理する秘密情報のため、定期ローテーションを推奨します。

- 推奨周期: **6か月〜1年に1回**
- 漏洩時: 即時ローテーション

#### 手順

1. GCP コンソール → IAM & Admin → サービスアカウント → 対象アカウント → **キー** タブ
2. 「キーを追加」→ JSON で新キーを作成・ダウンロード
3. Vercel の `GOOGLE_CREDENTIALS` に新 JSON を貼り付け → **Redeploy**
4. `GET /health` で `authentication_configured: true` を確認
5. GCP コンソールで **旧キーを削除**
6. 1Password 共有ボルトを更新

`MCP_AUTH_TOKEN` 側は変更不要です（GA 認証と MCP 認証は独立）。

---

## 6. デプロイ・更新フロー

通常の Vercel フローに従います。

```bash
git switch main_vercel
git pull
# 変更を加える
git commit -m "fix: ..."
git push
```

`main_vercel` ブランチへの push で Vercel が自動デプロイします（プロジェクト設定による）。

upstream（Google 公式リポジトリ）追従の手順は [UPSTREAM_SYNC.md](../UPSTREAM_SYNC.md) を参照。

デプロイ後の疎通確認：

```bash
# 認証なし → 401 が返れば auth が効いている
curl -i -X POST https://google-analytics-mcp-eight.vercel.app/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# 有効なトークンで叩く
curl -i -X POST https://google-analytics-mcp-eight.vercel.app/mcp \
  -H "Authorization: Bearer <MCP_AUTH_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# GA 認証の生死
curl https://google-analytics-mcp-eight.vercel.app/health
```

---

## 7. セキュリティ運用ルール

- `GOOGLE_CREDENTIALS` / `MCP_AUTH_TOKEN` は **絶対にコミットしない**
- 認証トークンを Slack public channel / GitHub Issue / スクリーンショットに貼らない
- 退職・異動メンバーがいた場合は速やかに `MCP_AUTH_TOKEN` を緊急ローテーション（5.2）
- Vercel の Production 環境変数の閲覧権限は管理者のみに制限
- サービスアカウントには **閲覧者** 権限のみ付与し、編集者・管理者は与えない
- `.env` は `.gitignore` に必ず含める
- Vercel Logs を定期的に確認し、異常な認証失敗・呼び出しパターンを監視

### 既知の制限

- **Vercel Functions のタイムアウト**: 無料プランで 10秒、Pro プランで 60秒。`run_report` で大量行を取得すると超過する可能性あり → `limit` を絞る運用にすること
- **Lambda サイズ上限**: `vercel.json` で 15MB に設定済み。依存追加時は注意
- **Streaming レスポンス未対応**: `GET /mcp`（SSE）は 405 を返す。Claude 側は POST のみで動作するので問題なし

---

## 8. 主要ファイル参照

| ファイル | 役割 |
|---|---|
| [api/mcp.py](../api/mcp.py) | MCP HTTP エンドポイント。Bearer 認証 → JSON-RPC ディスパッチ |
| [analytics_mcp/tools/utils.py](../analytics_mcp/tools/utils.py) | サービスアカウント認証情報のロード |
| [analytics_mcp/tools/admin/info.py](../analytics_mcp/tools/admin/info.py) | アカウント・プロパティ系ツール |
| [analytics_mcp/tools/reporting/core.py](../analytics_mcp/tools/reporting/core.py) | `run_report` 実装 |
| [analytics_mcp/tools/reporting/realtime.py](../analytics_mcp/tools/reporting/realtime.py) | `run_realtime_report` 実装 |
| [analytics_mcp/tools/reporting/metadata.py](../analytics_mcp/tools/reporting/metadata.py) | カスタムディメンション/メトリクス取得 |
| [vercel.json](../vercel.json) | Vercel ビルド設定 |
| [UPSTREAM_SYNC.md](../UPSTREAM_SYNC.md) | upstream 追従手順 |

---

## 9. 連絡先 / オーナー

- サーバー管理者: <記入してください>
- Slack チャンネル: <記入してください>
- インシデント連絡先: <記入してください>
- Vercel プロジェクト URL: <記入してください>
- GCP プロジェクト ID: <記入してください>
- 1Password 共有ボルト: <記入してください>
