# Pocket ID の初回導入とパスキー登録

**SearXNG と組み合わせる場合は先に [共通の構築手順](https://github.com/TakashiSasaki/searxng/blob/codex/local-enhancements/integrations/mcp/oauth/SETUP.md) で2つのホスト名を設定してください。** このページは新規の Linux ホストで、空の DB から最初の管理者を作る手順です。既存 DB の移行やパスキーの復旧には使いません。

## 1. 配備前の確認

Bash、Git、Python 3.12、curl、OpenSSL、GNU coreutils、systemd 255、システムの D-Bus と Caddy 2.8 以降を想定しています。管理権限のある通常ユーザーで実行します。Caddy が TLS を直接終端し、利用者のブラウザーから認証ホストを HTTPS で開ける必要があります。DNS、サーバーの時刻、証明書の取得経路、外向きの名前解決と `chatgpt.com:443` への接続を確認します。

[Ubuntu 24.04 標準の Caddy](https://packages.ubuntu.com/noble/caddy) は 2.6.2 系で、この設定の `log_skip` を解釈できません。[公式の導入方法](https://caddyserver.com/docs/install) などで 2.8 以上を用意します。Pocket ID 単独では Go と Python の追加パッケージは不要です。

### Pocket ID だけを導入する場合

共通ガイドで取得と設定が済んでいる場合は、[次の確認](#配備前のチェック) に進みます。単独で導入する場合は新しいコピーを用意します。

```bash
cd "$HOME"
git clone --single-branch --branch main https://github.com/TakashiSasaki/pocket-id-deploy.git
cd pocket-id-deploy
```

`pocket-id.env` の `APP_URL`、`auth.caddy` のサイト名、`initialize.py` の `HOST`、`pocket-id-login` の `ISSUER`、`pocket-id.service` の説明に同じホスト名を設定します。`APP_NAME` と [SVG のタイトル](branding/auth.svg) は任意の表示名に変更できます。`pocket-id.socket` の `SocketGroup` には信頼する Caddy 専用グループを指定します。差分を確認し、自分の環境用の変更をローカルにコミットします。**パスキー登録後にホスト名を変更すると、登録した認証器をそのまま使えなくなる場合があります。**

### 配備前のチェック

以下は `~/pocket-id-deploy` で実行します。後のステップも同じホストを使います。

```bash
cd "$HOME/pocket-id-deploy"
git status --short
grep -E '^(APP_URL|APP_NAME)=' pocket-id.env
grep '^SocketGroup=' pocket-id.socket
systemd --version
caddy version
systemctl show caddy.service -p User -p Group -p SupplementaryGroups
id "$(systemctl show caddy.service -p User --value)"
sudo systemd-run --wait --pipe --collect --quiet /usr/bin/true
python3 -IB -m unittest discover -s tests -v
```

`SocketGroup` は実際の Caddy プロセスが所属する専用グループと照合します。公式パッケージで実行ユーザーとグループが `caddy` なら、通常は `SocketGroup=caddy` にします。実例の `ubuntu` というグループが存在しても、Caddy が所属していないとソケットに接続できず `502` になります。別名のユニットを使う場合は読み替えてください。

`systemd-run` がバスに接続できない場合は `dbus.service` と `dbus.socket` を確認してください。テストには実アカウントも権限昇格も必要ありません。

## 2. 公式バイナリと設定の配置

[fetch-binary.sh](fetch-binary.sh) は Linux arm64 / amd64 を判定し、[upstream.json](upstream.json) で固定した公式の `checksums.txt` と、そこに記載された当該 CPU 用バイナリの SHA-256 を順に検証します。既存ファイルは上書きしません。ARM64 版は稼働例で使ったものです。別のリリースに替える場合は [上流リリース](https://github.com/pocket-id/pocket-id/releases) から検証し直してください。

以下のブロックは新規インストール専用です。`current`、配備先、ユーザー、同名のユニットがある場合は止めて既存環境を確認してください。`install` のモードは重要です。バイナリは専用ユーザーから実行でき、静的画像は Caddy から読めるようにします。

```bash
(
  set -euo pipefail
  test -z "$(git status --porcelain)"
  ! grep -Fxq 'APP_URL=https://auth.moukaeritai.work' pocket-id.env || exit 1
  proxy_group=$(sed -n 's/^SocketGroup=//p' pocket-id.socket)
  getent group "$proxy_group" >/dev/null
  prefix=/usr/local/lib/pocket-id
  release="$prefix/releases/$(git rev-parse HEAD)"
  sudo test ! -e "$prefix/current"
  sudo test ! -e "$release"
  units=(pocket-id{,-cimd}.{socket,service} pocket-id-bootstrap.service)
  for unit in "${units[@]}"; do sudo test ! -e "/etc/systemd/system/$unit"; done
  files=$(mktemp -d)
  trap 'rm -rf -- "$files"' EXIT
  bash fetch-binary.sh "$files"
  "$files/pocket-id" version

  sudo groupadd --system pocket-id
  sudo useradd --system --gid pocket-id --home-dir /var/lib/pocket-id \
    --no-create-home --shell /usr/sbin/nologin pocket-id
  sudo install -d -m 0755 "$release/branding/img"
  sudo install -m 0755 "$files/pocket-id" pocket-id-login prepare-credentials.sh "$release/"
  sudo install -m 0644 pocket-id.env check-state.py initialize.py cimd.hosts auth.caddy "$release/"
  sudo install -m 0644 branding/auth.svg "$release/branding/"
  sudo install -m 0644 branding/img/static-logo* "$release/branding/img/"
  sudo ln -sT "$release" "$prefix/current"
  sudo install -m 0644 "${units[@]}" /etc/systemd/system/
  sudo systemd-analyze verify "${units[@]/#//etc/systemd/system/}"
  sudo systemctl daemon-reload
)
```

## 3. 鍵と初回管理者を用意する

内容を確認した [prepare-credentials.sh](prepare-credentials.sh) の配備済みコピーを、管理者本人の端末で一度だけ実行します。ユーザー名とメールアドレスをプロンプトに入力します。英小文字の短いユーザー名から始めると照合が容易です。録画・画面共有・シェルのトレースを停止してください。

```bash
sudo /usr/local/lib/pocket-id/current/prepare-credentials.sh
```

| root 専用ファイル（0600） | 用途 |
| --- | --- |
| `/etc/credstore.encrypted/pocket-id-key` | 32 バイトの乱数を改行なしの 16 進文字列にし、`systemd-creds` でホストに結び付けて暗号化。初回、通常起動、コード発行で同じ鍵を使う |
| `/etc/pocket-id/owner` | 最初の管理者のユーザー名。後のコード発行でも使う |
| `/etc/pocket-id/bootstrap-email` | 初回専用。成功を確認後に削除できる |

コードを発行せずに `owner` の読み込みだけを試すには、内容を確認して配備した [pocket-id-login](pocket-id-login) の検査関数を使います。次のコマンドは管理者名を表示せず、成功時は出力なしで終了します。ファイルの所有者・権限と入力形式を検査します。DB にその利用者がいるかは検査しません。

```bash
sudo /usr/bin/python3 -IB -c 'import runpy; runpy.run_path("/usr/local/lib/pocket-id/current/pocket-id-login")["read_owner"]("/etc/pocket-id/owner")'
```

[ENCRYPTION_KEY_FILE](https://pocket-id.org/docs/configuration/environment-variables) は末尾の改行も含めて読みます。[systemd の暗号化資格情報](https://www.freedesktop.org/software/systemd/man/latest/systemd-creds.html) はこの例では `--with-key=host` を使用します。暗号化ファイルを別ホストへコピーするだけでは復旧できません。**平文の鍵を端末や一時ファイルに残さず**、信頼する復旧先の公開鍵などで別途暗号化して保管します。DB、アップロード、対応する鍵と版をそろえ、隔離環境での復元も試してください。既存の鍵は再生成しません。

## 4. 公開前に管理者を作る

```bash
sudo systemctl start pocket-id-bootstrap.service
sudo systemctl show pocket-id-bootstrap.service -p Result -p ExecMainStatus
```

[pocket-id-bootstrap.service](pocket-id-bootstrap.service) は自動起動に登録しません。`StateDirectory` と `CacheDirectory` が専用ユーザーのディレクトリを作ります。[initialize.py](initialize.py) がプライベートネットワークで一時ソケット（親 0700、ソケット 0600）を開き、準備完了を待ち、管理者を一度だけ作ります。初期セットアップの閉鎖と最初のセッションの失効を検証して一時プロセスを停止し、[check-state.py](check-state.py) が DB の管理者を確認します。

**`Result=success`、`ExecMainStatus=0` の両方を確認してから進みます。** 成功後に `inactive` となるのは正常です。失敗時は公開を止めたまま `sudo journalctl -u pocket-id-bootstrap.service -b` をローカルで確認します。DB や鍵を消して再試行しないでください。既存ソケット、既存 DB、空でないデータディレクトリでは初期化を拒否します。

## 5. 通常起動と HTTPS

```bash
sudo systemctl enable --now pocket-id.socket pocket-id.service
sudo systemctl is-active pocket-id.socket pocket-id.service pocket-id-cimd.socket
issuer=$(sed -n 's/^APP_URL=//p' pocket-id.env)
sudo curl --unix-socket /run/pocket-id.sock --retry 8 --retry-all-errors \
  --max-time 10 --retry-max-time 60 -fsS -o /dev/null -w '%{http_code}\n' \
  "http://${issuer#https://}/healthz"
```

最終応答は `204` です。初回の `503` は起動中の可能性があります。`pocket-id-cimd.service` は要求時に起動します。`cimd.hosts` はユニット内だけのファイルです。ホスト全体の `/etc/hosts` は変更しません。

Caddy の設定ファイル（例 `/etc/caddy/Caddyfile`）に、グローバルオプションの後、サイトブロックの外で次の行を追加します。既存の同名サイトがないことを先に確認します。

```caddyfile
import /usr/local/lib/pocket-id/current/auth.caddy
```

```bash
sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy
curl -fsS "$issuer/.well-known/oauth-authorization-server"
for path in /api/signup/setup /api/admin/mcp /healthz; do
  curl -sS -o /dev/null -w "$path %{http_code}\n" "$issuer$path"
done
```

サービスが実際に使う Caddy と設定ファイルのパスに合わせてください。認可サーバー文書の `issuer` が自分の HTTPS URL と完全一致し、外部向けの3パスはすべて `404` になります。ここまで確認できたら初回用のメールファイルだけを削除できます。`owner` と鍵は保持します。

## 6. 管理者本人が最初のパスキーを登録する

```bash
sudo /usr/local/lib/pocket-id/current/pocket-id-login
```

自分の認証ホストの `/login/alternative/code` で表示されたコードを一度だけ使用し、すぐにパスキーを登録します。コードをチャットやログに貼らないでください。別のブラウザーセッションからパスキーでサインインできることを確認し、予備の認証器も登録します。[公式 CLI の案内](https://pocket-id.org/docs/reference/cli)

SearXNG を使う場合は [共通ガイドの手順 5](https://github.com/TakashiSasaki/searxng/blob/codex/local-enhancements/integrations/mcp/oauth/SETUP.md#5-検索バックエンドと-mcp-の起動) に戻ります。検索バックエンドと MCP を起動し、ゲートウェイを配置してから API と権限を登録します。ゲートウェイの利用者一覧にはユーザー ID の UUID を使います。`owner` のユーザー名とは用途が違います。
