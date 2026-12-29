# Pocket ID を使った MCP の認可サーバー

`auth.moukaeritai.work` で使っている [Pocket ID](https://github.com/pocket-id/pocket-id) の配備例です。少人数でパスキーを使い、ChatGPT から [SearXNG MCP の OAuth エンドポイント](https://github.com/TakashiSasaki/searxng/tree/codex/local-enhancements/integrations/mcp/oauth) に接続しています。ここには Caddy、systemd、Pocket ID の設定と初期化用プログラムを収録しています。Pocket ID 本体は公式リリースから取得します。

**実在するドメインの例です。** 手元で再現するときは `auth.moukaeritai.work` を自分の管理するホスト名に置き換え、パスキーの登録前に公開 URL を決めてください。管理者と利用者は運用者が登録します。公開サイトからの新規登録は無効です。

## 公開している情報

| 確認先 | 用途 |
| --- | --- |
| [OAuth 認可サーバーのメタデータ](https://auth.moukaeritai.work/.well-known/oauth-authorization-server) | issuer、認可 URL、トークン URL、PKCE、CIMD 対応 |
| [OpenID Connect Discovery](https://auth.moukaeritai.work/.well-known/openid-configuration) | UserInfo、OIDC スコープ、公開鍵の取得先 |
| [JWKS](https://auth.moukaeritai.work/.well-known/jwks.json) | 署名の検証に使う現在の公開鍵 |
| [SearXNG の保護リソース情報](https://searxng.moukaeritai.work/.well-known/oauth-protected-resource/oauth/mcp) | MCP のリソース識別子、認可サーバー、`searxng:read` |
| [ChatGPT の CIMD](https://chatgpt.com/oauth/client.json) | OpenAI が管理するクライアント情報とコールバック URL |

[取得時の JSON と ChatGPT の設定例](https://github.com/TakashiSasaki/searxng/blob/codex/local-enhancements/integrations/mcp/oauth/README.md) も参照できます。秘密鍵や管理者の初回ログイン情報を配布する必要はありません。

## 2026 年 12 月 29 日の稼働構成

- [upstream.json](upstream.json) に Linux arm64 用 [Pocket ID v3.5.0](https://github.com/pocket-id/pocket-id/releases/tag/v3.5.0) の取得元と検証用のハッシュを記録しました。実稼働で照合した版です。新規導入時は [上流の更新情報](https://github.com/pocket-id/pocket-id/releases) も確認してください。
- [auth.caddy](auth.caddy) が TLS を終端し、[pocket-id.socket](pocket-id.socket) の Unix ソケットに転送します。`X-Real-IP` は Caddy が実際の接続元で置換します。設定例のソケットグループ `ubuntu` はこのホストで Caddy を動かすグループです。接続を許すのは信頼するプロキシに限ります。公開側では初期セットアップ、管理用 MCP、内部ヘルスチェックへのアクセスとアクセスログを無効にしています。
- [pocket-id.service](pocket-id.service) は専用の `pocket-id` ユーザーで起動します。[pocket-id.env](pocket-id.env) は公開可能な設定だけを収録しています。暗号化鍵は systemd の `LoadCredentialEncrypted` と `ENCRYPTION_KEY_FILE` で渡します。DB とアップロードは `/var/lib/pocket-id/data`、キャッシュは `/var/cache/pocket-id` にあります。
- [pocket-id-cimd.socket](pocket-id-cimd.socket) のネットワーク名前空間に Pocket ID が参加します。[cimd.hosts](cimd.hosts) はこのサービス内だけに適用します。[pocket-id-cimd.service](pocket-id-cimd.service) が `127.0.0.2:443` への接続を `chatgpt.com:443` に中継します。TLS は Pocket ID が検証します。ホスト全体の `/etc/hosts` は変更しません。
- `CIMD_URL_ALLOWLIST` で ChatGPT の共有文書とコールバック別の文書を許可しています。新しいクライアントを許可する場合は、リダイレクト先、ドメイン、専用の名前解決、中継先、CIMD に許可した各 API の権限を確認します。

配備設定と初期化処理、ブランド画像は稼働版の元コミット `be674441af25d083933a5bc059b406bb526c4a14` と照合しました。公開用の [pocket-id-login](pocket-id-login) では、管理者名を固定する箇所だけを Git 管理外のファイルからの読み込みと検査に変更しています。ホストの稼働版にはこの変更を適用していません。

## 表示名とアイコン

<img src="branding/auth.svg" alt="ノート PC の錠前とフード姿の人物" width="96" height="96">

表示名は `moukaeritai.work Auth` です。[親サイトのアイコン](https://github.com/TakashiSasaki/moukaeritai.work/blob/3171a8589fb3181886db325d0735f07db9f4d871/pictgram/64x64.png/slate_teal.png) のフード姿と三日月をもとに、PC に錠前を描いた [認証用 SVG](branding/auth.svg) を作りました。ライト表示、ダーク表示、ファビコンで同じ SVG を使います。

- [pocket-id.env](pocket-id.env) の `APP_NAME` は画面と新規パスキー登録時の表示名です。パスキーを照合する RP ID は `auth.moukaeritai.work`、WebAuthn の origin と OAuth の issuer は `https://auth.moukaeritai.work` です。見た目だけを変更するときは `APP_URL` を維持します。
- `APPEARANCE` ではボタンなどの基本色を指定しています。環境変数が優先されるため、配色やレイアウトを管理画面から編集するには、設定ファイルから `APPEARANCE` を外してサービスを再起動します。表示名と各画像も対応する環境変数で個別に管理します。[公式の外観設定](https://pocket-id.org/docs/configuration/appearance)
- `branding/auth.svg` を変更したら `branding/render.sh` を実行し、生成した `branding/img/` の3ファイルも一緒にコミットします。生成には `rsvg-convert`（Ubuntu の `librsvg2-bin`、検証版 2.58.0）を使います。配備先には SVG と生成済みの画像を置くだけです。メール用は角丸の PNG を使います。
- Pocket ID v3.5.0 の Web アプリマニフェストと Apple 用アイコンは画像のパスが固定されています。[auth.caddy](auth.caddy) でその3パスだけを配信します。更新後は `/app.webmanifest` と画像の参照先を確認してください。ブラウザーに以前のアイコンが残ることがあります。

## 再現する手順

1. ホスト名、証明書と DNS を用意します。`pocket-id.env` の `APP_URL`、`auth.caddy`、`initialize.py` の `HOST`、`pocket-id-login` の URL と正規表現、MCP 側の issuer を同じ認可サーバーに合わせます。検証済みの公式バイナリとこの設定一式を root 所有の `/usr/local/lib/pocket-id/releases/<commit>/` に置き、`/usr/local/lib/pocket-id/current` から参照します。
2. 専用ユーザーとグループ `pocket-id`、その所有する状態ディレクトリとキャッシュディレクトリを用意します。権限は `0700` とします。[Pocket ID の環境変数](https://pocket-id.org/docs/configuration/environment-variables) に従って新規の暗号化鍵を生成し、`systemd-creds` で名前 `pocket-id-key` の暗号化済み資格情報として `/etc/credstore.encrypted/pocket-id-key` に保管します。復旧用の鍵と DB は暗号化して別途保管し、復元できることを確認します。既存の DB に新しい鍵を上書きしないでください。
3. 初回だけ、公開用ソケットを起動する前に、同じユーザー・設定・鍵で Pocket ID を非公開で起動します。`SYSTEMD_SOCKET` を設定せず、`UNIX_SOCKET` に専用ディレクトリ内の絶対パス、`UNIX_SOCKET_MODE` に `0600` を指定します。親ディレクトリは `pocket-id` 所有の `0700` とします。同じユーザーで `python3 -IB initialize.py <socket> <username> <email>` を実行します。[initialize.py](initialize.py) は管理者を作成し、初期セットアップの閉鎖と初回セッションの失効を確認します。完了後は一時プロセスを停止します。
4. 公開版の補助コマンドを使う場合は、初期管理者のユーザー名を 1 行だけ `/etc/pocket-id/owner` に置きます。親ディレクトリは root 所有で `0700`、ファイルは root 所有で `0600` とします。このファイルは Git 管理外です。
5. 2 組の `.socket` と `.service` を `/etc/systemd/system/` に配置して `systemd-analyze verify` で検証します。`systemctl daemon-reload` の後、`pocket-id.socket` と `pocket-id.service` を有効化して起動します。CIMD 用のユニットは依存関係から起動します。[check-state.py](check-state.py) は管理者がいない DB での公開起動を拒否します。
6. Caddyfile に `import /usr/local/lib/pocket-id/current/auth.caddy` を追加し、設定の検証後に再読み込みします。下記の確認を行ってから、管理者本人がサーバー上の専用端末で `sudo /usr/local/lib/pocket-id/current/pocket-id-login` を実行します。自分のホストのログイン画面で表示されたコードを一度だけ使い、すぐにパスキーを追加します。予備の認証器も登録します。
7. [SearXNG の登録例](https://github.com/TakashiSasaki/searxng/blob/codex/local-enhancements/integrations/mcp/oauth/deploy/registration.json) に合わせて API と権限を設定します。MCP のゲートウェイでも許可する利用者を限定します。[ChatGPT での接続手順](https://github.com/TakashiSasaki/searxng/blob/codex/local-enhancements/integrations/mcp/oauth/ChatGPT.md) を参照してください。

## 確認と運用

```sh
# リポジトリのルートで実行。実アカウントも稼働中の DB も使用しません。
python3 -IB -m unittest discover -s tests -v

# 配備後のサーバーで実行。ローカルのみで受け付けるヘルスチェックは 204。
curl --unix-socket /run/pocket-id.sock -sS -o /dev/null -w '%{http_code}\n' http://auth.moukaeritai.work/healthz
curl -fsS https://auth.moukaeritai.work/.well-known/oauth-authorization-server
```

- 外部から `/api/signup/setup`、`/api/admin/mcp`、`/healthz` が 404 になることと、別のブラウザーセッションからパスキーでログインできることを確認します。
- [Pocket ID の CLI](https://pocket-id.org/docs/reference/cli) が出力するワンタイムリンクやコード、認可コード、トークン、Cookie、鍵、利用者情報、DB、ログはリポジトリに入れません。実際の秘密値は追跡中の `pocket-id.env` に追記しないでください。
- `VERSION_CHECK_DISABLED=true` のため更新は別途確認します。撤去時は Caddy の import を外して検証・再読み込みし、本体のソケットとサービスを停止します。鍵と DB を保持します。DB 移行後に古いバイナリへ戻す場合は、対応するバックアップから復元します。

このリポジトリの設定と補助コードは [MIT ライセンス](LICENSE) です。Pocket ID 本体は[上流のライセンス](https://github.com/pocket-id/pocket-id/blob/v3.5.0/LICENSE)に従います。[API 権限](https://pocket-id.org/docs/guides/apis) と [CIMD](https://pocket-id.org/docs/guides/client-id-metadata-documents) については公式ガイドも参照してください。
