<div align="center">

# ensp-labdesk

**課題文や構成図から eNSP でネットワークを構築し、疎通を確認して、オフラインで読めるレポートを作成します。**

[English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · **日本語** · [Deutsch](README.de.md) · [Português (Brasil)](README.pt-BR.md)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

[クイックスタート](#クイックスタート) · [初めての実験](#初めての実験) · [実験の流れ](#実験の流れ) · [レポートの読み方](#レポートの読み方) · [ツール一覧](#ツール一覧) · [トラブルシューティング](#トラブルシューティング)

</div>

ensp-labdesk は Windows 上で動作するローカル MCP サーバーです。課題文や構成図のスクリーンショットをエージェントに渡すと、ブラウザーで確認できるトポロジー案が作成されます。**機器、ポート、アドレスを確認して承認すると、エージェントがプロジェクトの作成や変更に進みます。**

![本社と支社のネットワーク、トポロジーの検査結果、2件の疎通確認を表示したレポートの例](docs/images/report-overview-ja.png)

*2枚の画像は、サンプルデータを使い、中国語の画面を日本語に翻訳したものです。レポートで機器を選ぶと設定の変更内容を、リンクを選ぶと両端の情報を確認できます。*

## クイックスタート

### 動作環境

- 既定のブラウザーが設定された、対話操作が可能な Windows デスクトップを使います。Windows 8.1 以降と Python 3.10 以降が必要です。以下のインストール手順では Git も使います。
- eNSP をインストールし、`eNSP_Client.exe` の場所を確認します。開発とテストには **eNSP 1.2.00.510** を使用しました。
- ルーター2台の例、無線機器、一部のファイアウォールには、対応する VirtualBox と機器イメージが必要です。別途用意し、eNSP で対象機器を手動起動できることを確認してください。

### インストール

リポジトリの保存先となる親フォルダーで PowerShell を開きます。以下では `D:\agent` を使います。

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
Set-Location ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

エージェントの作業ディレクトリを `D:\agent` に設定します。`ensp-labdesk` と `labs` は同じ階層に置き、一方の中にもう一方を置かないでください。

### エージェントの接続

`mcpServers` 形式のクライアントでは、既存の設定に以下のサービスを追加します。`command`、`ENSP_HOME`、`ENSP_WORKSPACE` は環境に合わせて変更してください。他の stdio クライアントでも同じ実行ファイル、引数、環境変数を指定します。

```json
{
  "mcpServers": {
    "ensp-labdesk": {
      "command": "D:\\agent\\ensp-labdesk\\.venv\\Scripts\\python.exe",
      "args": ["-B", "-m", "ensp_labdesk"],
      "env": {
        "ENSP_HOME": "D:\\eNSP",
        "ENSP_WORKSPACE": "D:\\agent\\labs"
      }
    }
  }
}
```

クライアントで MCP サーバーを再読み込みし、実験を始める前に接続を確認します。次のようにエージェントに依頼してください。

> ensp_status と list_models を呼び出して、eNSP が見つかったか、実験の保存先はどこか、AR2220 が使えるかを教えてください。

`installed=true` で、`workspace` が目的の `labs` を指し、機種一覧に `AR2220` が含まれていれば準備完了です。eNSP を起動していない場合は `running=false` でも問題ありません。

<details>
<summary>環境変数と手動での起動確認</summary>

| 変数 | 設定方法 |
| --- | --- |
| `ENSP_HOME` | `eNSP_Client.exe` を含むディレクトリです。シミュレーターの検出と起動に必要です。 |
| `ENSP_WORKSPACE` | 実験のルートを絶対パスで指定することを推奨します。既定では起動ディレクトリの下の `labs`、リポジトリ内から起動した場合はリポジトリと同じ階層の `labs` を使います。起動ディレクトリが `labs` ならそのまま使います。 |
| `VBOX_MANAGE` | 必要に応じて `VBoxManage.exe` のフルパスを指定します。VirtualBox のレジストリと `Program Files` 配下の既定の場所も検索します。 |
| `ENSP_START_XY` | 起動ボタンの位置をウィンドウ外枠の左上からの相対座標 `x,y` で指定します。省略すると自動検出します。 |

リポジトリのルートで `.\.venv\Scripts\python.exe -B -m ensp_labdesk` を実行すると起動を確認できます。stdio サーバーはクライアントからの入力を待つため、何も表示されないことがあります。`Ctrl+C` で手動起動したプロセスを終了し、クライアントから接続を確認してください。

</details>

## 初めての実験

次の依頼文をエージェントに送ってください。

> eNSP で two-routers という実験を作成してください。AR2220 を2台用意し、AR1 と AR2 の GE0/0/0 同士を直結してください。
> AR1 に 10.0.0.1/30、AR2 に 10.0.0.2/30 を設定してください。
> まず構成図、計画、仮定を提示し、審査ページを開いて私の承認を待ってください。eNSP の再読み込み前に、作業中の内容を保存するよう私に伝え、ウィンドウを閉じる許可を取ってください。
> AR1 から AR2、AR2 から AR1 に ping を実行してください。実際のトポロジーを計画と照合し、両方向の結果を含むオフライン HTML レポートを渡してください。

![両端の GE0/0/0、予定アドレス、双方向の ping の検証項目を示す読み取り専用の構成図](docs/images/topology-preview-ja.png)

*赤い点は計画上のポートです。チャットのリンクは閲覧専用です。承認や差し戻しは、エージェントがブラウザーで別途開く審査ページで行います。*

1. **構成図を確認します。** 両端のポートと IP アドレスを確認します。修正が必要な場合は、ページ下部の左側のボタンを押し、チャットで変更点を伝えます。承認する場合は、チェックを入れて右側の青いボタンを押し、チャットで承認済みと伝えます。
2. **作業を保存します。** 再読み込みでは eNSP が強制終了し、未保存の変更は失われます。保存してから再読み込みを許可してください。タイトルにプロジェクト名がない場合は、キャンバスも確認します。
3. **レポートを開きます。** 静的検査、計画との照合、双方向の ping の結果を確認します。例の保存先は `D:\agent\labs\two-routers\two-routers.report.html` です。`reportLink` はローカルファイルを指すため、他のパソコンに渡す場合は HTML ファイルをコピーしてください。

## 実験の流れ

```mermaid
flowchart LR
  A[依頼] --> B[構成図の作成] --> C{本人の確認}
  C -->|差し戻し| B
  C -->|承認| D[構築と検査] --> E[起動と設定] --> F[検証と報告]
```

### エージェントの実行手順

1. **計画を作成する。** `plan_reference` に `<実験名>.topo`、機密情報を除いた依頼全文、概要、仮定を渡します。この段階で生成するのは計画と読み取り専用の構成図だけです。以降は返された `topo` を `topo_path`、`taskId` を `task_id` に指定します。
2. **審査を待つ。** チャットに `previewMarkdown` 全文を表示し、`plan_review` を呼び出して本人の返答を待ちます。代理操作、承認の模擬、ポーリングは禁止です。承認まではプロジェクトの作成や編集、機器の起動、設定、検証、レポート作成を行いません。
3. **対象の版を確認する。** 返答後に `task_status` で `reviewStatus=approved` を確認します。現在のサーバーセッションで作成した計画には `plan_confirm(accepted=true)` を使います。差し戻された場合は変更点を聞き、修正案を再提出します。
4. **トポロジーを構築する。** 新規なら `topo_create` を使い、既存ならそのまま編集します。承認済みの座標とポートを使い、`topo_validate` で検査し、`topo_diff` で計画と照合します。ファイルの編集で以前のウィンドウとの関連付けと検証結果は無効になります。
5. **機器を起動して設定する。** 旧ウィンドウを閉じる許可を得て `ensp_reload_topo(confirm_close=true)` を呼び出します。`requiresProjectConfirmation=true` なら、本人がキャンバスを確認した後で `ensp_start_devices` に `confirm_project=true` を渡します。コンソールの準備ができたら `device_push_config` を使います。
6. **検証して引き渡す。** 構造化された計画では `lab_verify` を使い、`ok`、`errorCode`、`verification.passed` を個別に確認します。不合格の項目は修正して再検証します。合格後に `write_task_report` を呼び出し、`reportLink` をユーザーに送ります。

**保存済みの計画を再開する場合**は、`task_status(refresh_preview=true)` で計画と構成図を取得します。全文を提示して審査ページを再度開き、返答後に `task_status` で `reviewStatus=approved` を確認します。サーバー再起動後は `task_resume(accepted=true)` で新しい `taskId` を取得し、既存のプロジェクトを読み込み直して再検証します。`allowedActions` と `recommendedAction` に従ってください。

## 対応範囲と制限

| 対象 | エージェントとサーバーの処理 | ユーザーの操作 |
| --- | --- | --- |
| 参考図 | 依頼文や画像を読み取り、構成図を作成し、プロジェクトを編集してポートとアドレスを検査します。 | 推定した機種、インターフェース、サブネットをブラウザーで確認します。 |
| ルーターとスイッチ | マウスを動かさずにバックグラウンドで起動し、コンソールから設定、保存、応答の確認を行います。 | eNSP を最小化せず、操作を妨げるダイアログを閉じます。 |
| 端末と無線 | PC、Server、Client、STA にアドレス、マスク、ゲートウェイを設定できます。STA に有線接続はできません。 | コンソールのない構成では手動で疎通を確認します。 |
| Cloud と Server | 機器を追加し、対応するトポロジーの属性を設定します。 | Cloud と物理アダプターの関連付け、Server の DNS、HTTP、FTP の設定は eNSP で行います。 |

対応機種、インターフェースの範囲、コンソールの有無は `list_models` で確認できます。

## 実験ディレクトリ

新規の `two-routers.topo` は `labs\two-routers\two-routers.topo` に配置されます。指定済みのサブフォルダーや旧形式の直下のプロジェクトは移動しません。実験ルートには `ensp_status` の `workspace`、各タスクには `plan_reference` が返す絶対パス `taskDir` と `topo` を使います。

| ファイル | 内容 |
| --- | --- |
| `<name>.preview.html` | 拡大、移動、印刷が可能なオフライン閲覧専用の構成図 |
| `<name>.plan.json` | 要件、計画、仮定、確認記録。サーバー再起動後は再審査が必要 |
| `<name>.topo` | 承認後に作成する編集可能な eNSP プロジェクト |
| `<name>.journal.jsonl` | 構成変更、起動、設定、コマンド、検査の記録 |
| `<name>.report.html` | アイコン、スタイル、スクリプト、データを内蔵した単独で閲覧可能なレポート |
| `ui-buttons.json` | ウィンドウメッセージ方式で使う起動ボタンの位置とウィンドウサイズのキャッシュ |

**実験のファイルはすべて該当する `taskDir` に保存します。** 初回呼び出し前の画像処理には `labs\<実験名>\` を使います。画面キャプチャ、切り抜き、補助スクリプト、設定、ブリッジ、ログ、一時的な依存パッケージ、キャッシュも対象です。補助処理はタスクディレクトリで `python -B` を使って実行します。MCP リポジトリ、`.tmp`、`.venv` には実験ファイルを置かず、MCP 環境に実験用の依存パッケージをインストールしないでください。サーバーは実験ルート外や書き込み先を変えるリンクへの出力を拒否します。外部コマンドにも同じ制約を適用してください。

### レポートの読み方

- **概要**では合格項目、未確認項目、直近の疎通、問題点、元の依頼を確認できます。結果のリンクから機器の検証記録に移動できます。
- **構成図**は注釈付き表示と eNSP の元の座標表示を切り替えられます。物理層とプロトコルがともに UP なら緑、どちらかが DOWN なら赤、不明なら灰色です。リンクを選ぶと両端のポート、アドレス、VLAN、情報源を確認できます。
- **機器一覧**では名前、IP、VLAN、プロトコルで検索できます。機器を選ぶと変更前後の値、コマンド、保存結果、現在の設定、検証記録を表示します。青い数字には失敗した操作の記録も含まれます。

出力時は既定で `collect_live=true` となり、関連付けられたプロジェクトだけを読み取ります。アドレスはインターフェースの実測概要、稼働中の設定、成功したコマンドの順で参照します。端末の設定はプロジェクトから取得します。計画の注釈と編集前の履歴は今回の検証結果に使えません。納品後に変更がなければ、承認済みのセッションで `task_status` からリンクを再取得できます。

## ツール一覧

各グループを開くと、全35個のツールの説明が表示されます。`allowedActions`、`mustStop`、`requiresUserConfirmation` に従い、引数の詳細はクライアントで確認してください。

<details>
<summary>環境、審査、タスクの復元（10個）</summary>

| ツール | 用途 |
| --- | --- |
| `ensp_status` | 実験ルート、クライアントのパス、プロセス、ウィンドウ、使用中のコンソールポート（2000～2099）を表示します。 |
| `list_models` | 機種、インターフェースの範囲、コンソールの有無を一覧表示します。 |
| `plan_reference` | 計画を登録し、`taskId`、`topo`、`taskDir`、`previewHtml`、`previewMarkdown` を返します。 |
| `plan_review` | 既定のブラウザーで現在の案のローカル審査ページを開くか、既存のページを再利用します。 |
| `plan_confirm` | 現在の版に対する本人の承認を確定します。`accepted=false` で許可を取り消します。 |
| `task_status` | 既定では読み取り専用です。`refresh_preview=true` は計画、プロジェクト、承認状態を維持し、プレビューだけを再生成します。 |
| `task_resume` | サーバー再起動と再審査後に新しいタスク ID を発行し、以前のウィンドウとの関連付けと検証結果を破棄します。 |
| `task_checkpoint` | ディスク上の構成と注釈を保存します。`title` は任意で、`checkpointId` を返します。 |
| `task_rollback` | 本人の同意後に `confirm=true` と `checkpoint_id` を渡すと、バックアップしてから指定の時点に戻します。 |
| `task_reset` | 本人の同意後に `confirm=true` を渡すと、バックアップを作成し、要件とチェックポイントを残して構成を空にします。 |

チェックポイントの対象はディスク上のファイルだけです。復元やリセットで仮想マシンのメモリや稼働中の設定は変わりません。操作後にプロジェクトを再読み込みしてください。通常の編集や名前変更では履歴を引き継ぎます。復元、リセット、外部でのファイルの置き換え後は新たに記録を開始します。

</details>

<details>
<summary>トポロジーの作成、編集、検査（13個）</summary>

| ツール | 用途 |
| --- | --- |
| `topo_create` | 空のプロジェクトを新規作成します。既存の場合は編集を続けます。 |
| `topo_add_devices` | `name`、`model` と任意の中心座標 `x`、`y` を指定して機器を追加します。 |
| `topo_connect` | `left` と `right` を接続します。`leftPort` と `rightPort` は `GE0/0/0`、`GigabitEthernet0/0/0`、`G0/0/0` などで指定でき、省略すると空きポートを選びます。シリアルと Ethernet は直結できません。 |
| `topo_set_terminal` | 端末1台の設定を更新します。マスクには `24` または `255.255.255.0` を指定できます。 |
| `topo_set_terminals` | `terminals` をすべて検査した後に一括で書き込みます。 |
| `topo_update_device` | `name` で機器を選び、ID と接続を保持したまま `new_name`、座標、`terminal` を更新します。 |
| `topo_disconnect` | 一致するリンクを1本切断します。並列リンクは `left_port` と `right_port` で区別します。 |
| `topo_remove_device` | 確認後に `name` と `confirm=true` を指定し、機器と関連リンクを削除します。 |
| `topo_inspect` | ファイルから機器、コンソール、空きポートの範囲、端末設定、リンクを読み取ります。 |
| `topo_validate` | 機器、コンソール、ポートの使用状況、接続、アドレス、ゲートウェイを検査します。 |
| `topo_diff` | 指定した `expected`、保存済みの構造化計画、または簡単な Mermaid 図と比較します。 |
| `topo_auto_layout` | 機器を階層ごとに配置します。既定値は `columns=4` です。 |
| `topo_add_label` | `text`、`x`、`y` で eNSP の `txttip` 注釈を追加します。個別の SVG 出力には `export_svg=true` が必要です。 |

PC、Server、Client、STA は `ip`、`mask`、`gateway` に対応します。最初の3機種は `dns1` にも対応します。`dns2` と `dhcp` は PC 専用です。指定しない項目は保持されます。空文字でアドレスを消去し、`dhcp=false` で自動取得を無効にします。ルーターとスイッチのインターフェースには `device_push_config` を使います。

</details>

<details>
<summary>機器の起動、状態確認、設定（6個）</summary>

| ツール | 用途 |
| --- | --- |
| `ensp_reload_topo` | 同意を得て既存のクライアントを強制終了し、プロジェクトを開きます。`confirm_close=true` が必要です。 |
| `ensp_start_devices` | バックグラウンドで起動します。既定の待ち時間は120秒です。`ready`、`allReady`、`failures`、`restarts` を確認します。 |
| `device_status_batch` | 現在のプロジェクトのコンソールを調べます。`targets` で対象を絞れます。最大4台を同時に読み取り、同一ポートでは順に処理します。 |
| `device_exec` | 承認して起動したプロジェクトで、`target` に機器名かコンソールポートを指定します。各コマンドは1行の `display`、`dis`、`return` に限ります。 |
| `device_push_config` | システムビューに入り、コマンドを順に実行して既定で保存します。`system-view`、`return`、`save` は含めません。エラー時に停止しますが、実行済みの変更は残る場合があります。 |
| `device_save_config` | コマンドを再実行せず、稼働中の設定だけを保存します。 |

`start_x=-1`、`start_y=-1` の場合、Windows PowerShell からまず UI Automation の `InvokePattern` を試します。ボタンを呼び出せない場合は eNSP に直接ウィンドウメッセージを送り、クライアント領域のサイズに応じて位置を再利用または再測定します。両座標か `ENSP_START_XY` で直接この方式を選べます。UIA のタイムアウト時や結果不明時は重複起動を防ぐため停止します。

`startMethod` は `uia` または `win32` です。`mouse=false` はマウスを動かしていないことを示します。eNSP は1つだけ開き、最小化しないでください。他のウィンドウと重なっても構いません。クローンの処理は既知の名前と対象機器の UUID が一致するものに限り、`AR_Base` などのテンプレートは対象外です。起動中に停止したルーターは自身のクローンで1回再試行できます。

</details>

<details>
<summary>疎通確認、検証、レポート出力（6個）</summary>

| ツール | 用途 |
| --- | --- |
| `device_probe` | 実験内の IPv4 アドレス1件に ping を送るか、`checks` で `interface`、`route`、`vlan`、`arp`、`config` を調べます。 |
| `device_verify` | 機器1台に `ping` または `expect` を実行します。機密情報をマスクした応答内で指定文字列を検索します。 |
| `lab_verify` | 静的検査、計画との照合、計画済みと追加の機器検証、`manual_results` を集約します。 |
| `lab_snapshot` | 状態の JSON と注釈付き SVG を保存します。同意後に `screenshot=true` と `confirm_capture=true` を指定すると対象ウィンドウだけを撮影します。 |
| `report_preview` | ファイルや進行状況を変更せず HTML を返します。既定値は `collect_live=false` です。 |
| `write_task_report` | 絶対パス `report` とローカルリンク `reportLink` を返します。`problems` に補足を書けます。 |

- ping の宛先は現在の端末、設定に成功したインターフェース、承認済み計画の `expected.devices[].ip` または `expected.checks[].ping` に限ります。一部損失時は1回再試行します。最終応答が正常で損失ゼロ（例 `0.00%`）のときだけ到達可能と判定します。状態の表示だけでは検証は完了しません。
- `lab_verify(snapshot=true)` は JSON と SVG も保存します。撮影許可を得てから `confirm_capture=true` を追加します。レポートにはスナップショットのファイル名だけを記載します。**画像と元のプロジェクトのバックアップはマスクされません。** 内容を確認し、本番用の認証情報は使わないでください。テキストのマスクにも限界があります。
- 設定変更後は再検証してください。未完了と明示したレポートを `accept_incomplete=true` で出力できるのは明示的な同意がある場合だけです。タスクは終了しません。

</details>

### 引数の例

<details>
<summary>ルーター2台の実験で使う plan_reference の全引数</summary>

```json
{
  "topo_path": "two-routers.topo",
  "mermaid": "",
  "task_requirements": "eNSP で two-routers という実験を作成してください。AR2220 を2台用意し、AR1 と AR2 の GE0/0/0 同士を直結してください。AR1 に 10.0.0.1/30、AR2 に 10.0.0.2/30 を設定してください。まず構成図、計画、仮定を提示し、審査ページを開いて私の承認を待ってください。eNSP の再読み込み前に、作業中の内容を保存するよう私に伝え、ウィンドウを閉じる許可を取ってください。AR1 から AR2、AR2 から AR1 に ping を実行してください。実際のトポロジーを計画と照合し、両方向の結果を含むオフライン HTML レポートを渡してください。",
  "summary": "AR1 の GE0/0/0（10.0.0.1/30）と AR2 の GE0/0/0（10.0.0.2/30）を直結します。",
  "assumptions": [],
  "expected": {
    "devices": [
      {"name": "AR1", "model": "AR2220", "x": 180, "y": 160},
      {"name": "AR2", "model": "AR2220", "x": 600, "y": 160}
    ],
    "links": [
      {"left": "AR1", "leftPort": "GE0/0/0", "right": "AR2", "rightPort": "GE0/0/0"}
    ],
    "checks": [
      {"target": "AR1", "ping": "10.0.0.2"},
      {"target": "AR2", "ping": "10.0.0.1"}
    ]
  },
  "drawing": {
    "title": "ルーター2台の接続例",
    "notes": {"AR1": "本社", "AR2": "支社"},
    "zones": [{"name": "中継セグメント", "members": ["AR1", "AR2"], "subnet": "10.0.0.0/30"}],
    "linkLabels": [
      {"caption": "ポイントツーポイント", "leftAddress": "10.0.0.1/30", "rightAddress": "10.0.0.2/30"}
    ]
  }
}
```

- 実際の課題に合わせて `mermaid=""` と `expected.devices`、`expected.links` を使います。`x` と `y` には参考図の機器の中心を指定し、自動配置の場合は省略します。簡単な Mermaid 図を使う場合はコードフェンスを付けず、ノード ID、接続、注釈を構造化データと一致させます。
- `drawing` は表示用です。`linkLabels` は `expected.links` と同じ順序と件数にし、注釈がない箇所には `{}` を入れます。`leftAddress` と `rightAddress` は宣言した両端に対応します。作成後に実際のインターフェースを設定し、両方向の ping を `checks` に記述します。

</details>

<details>
<summary>ルーターと PC の想定構成および手動検証</summary>

```json
{
  "devices": [
    {"name": "R1", "model": "AR2220"},
    {"name": "PC1", "model": "PC", "ip": "192.0.2.2", "mask": 24}
  ],
  "links": [{"left": "R1", "right": "PC1", "leftPort": "GE0/0/0"}],
  "checks": [
    {"target": "R1", "ping": "192.0.2.2", "expect": {"interface": "192.0.2.1/24"}}
  ],
  "manual": ["端末画面を確認"]
}
```

機器名は完全一致が必要です。明示した属性だけを比較します。`links` を省略すると接続の比較を省略し、`links=[]` はリンクがないことを要求します。端末画面を確認してから、実際の結果に応じた真偽値で `manual_results={"端末画面を確認":true}` を `lab_verify` に渡します。

機器の検証項目も手動項目もない場合は、端末のみなら疎通を、コンソールがあれば実験要件を確認します。`manualRequired` のキーは翻訳せずそのまま `manual_results` に使います。端末だけの場合はコンソールのポーリングを省略し、`allReady=false` が返ります。疎通は手動で確認してください。

</details>

## トラブルシューティング

| 症状またはエラー | 対処方法 |
| --- | --- |
| eNSP が見つからない、または保存先が違う | `command` が仮想環境の `python.exe` を指し、`ENSP_HOME` に `eNSP_Client.exe` があり、実験とリポジトリが別の場所にあることを確認します。MCP を再読み込みして `ensp_status` を実行します。 |
| `REVIEW_UNAVAILABLE` / `REVIEW_EXPIRED` | デスクトップと既定のブラウザーを確認します。審査ページの有効期間は10分です。期限切れや承認前に閉じた場合は構成図を再提示し、審査を依頼します。 |
| `PLAN_REQUIRED` / `PLAN_NOT_CONFIRMED` | パスを確認し、計画がなければ `plan_reference` から開始します。既存の計画は `task_status` で版と審査状況を確認します。 |
| `TASK_EXPIRED` / `TASK_BUSY` | ID が古い場合は `task_id` を省略して状態を確認し、再起動後なら再開手順に従います。使用中なら処理の完了を待ちます。 |
| `CONFIRMATION_REQUIRED` / `INVALID_STAGE` | `allowedActions` と `requiresUserConfirmation` を確認し、同意が必要な操作を特定して現在の段階に従います。 |
| `TOPO_ALREADY_EXISTS` / `INVALID_TOPOLOGY` | `topo_inspect` で既存のプロジェクトを調べ、再作成せずに `topo_validate` のエラーを修正します。 |
| `WINDOW_NOT_READY` / `DEVICE_TIMEOUT` | eNSP を1つだけ開き、最小化を解除してダイアログを閉じます。再試行の前に `failures` と機器の状態を確認します。 |
| eNSP エラー40、またはスイッチのコンソールが開かない | 起動後のログを確認します。`Raw-mode is unavailable` は Hyper-V との競合を示します。スイッチでは WinPcap と Npcap の競合を確認します。 |
| `CONFIG_FAILED` / `RESULT_UNKNOWN` | `device_exec` で適用済みのコマンドを確認します。自動で一括再実行しないでください。 |
| `SAVE_FAILED` / `SAVE_UNCONFIRMED` | `applied=true` かつ `saved=false` は設定送信済みで保存未確認です。実際の状態を確認し、必要なら `device_save_config` を使います。 |
| `VERIFY_FAILED` | `results` と `manualRequired` を確認し、不合格の原因を修正して手動結果を追加し、再検証します。 |
| レポート出力時にログ破損を検出 | ログはタスクと編集単位で区別されます。末尾の不完全な行は復旧可能です。途中の行が壊れていると出力が停止します。原本を保管し、該当行をバックアップと照合してください。 |

## 開発

リポジトリのルートからテストを実行します。

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

テストでは自動削除される一時ディレクトリを使い、stdio プロセス間の再開、審査、インターフェース番号、レポートのアドレスの対応、ping の再試行、ページ送り、起動診断を検査します。機器、仮想マシン、デスクトップ操作は模擬環境です。実際の互換性は対象の eNSP 環境で確認してください。

## ライセンスと免責事項

Copyright © 2026 BovidJang. [MIT ライセンス](LICENSE)で公開しています。

ensp-labdesk は独立したコミュニティプロジェクトです。Huawei および eNSP 公式との提携や公式認定はありません。製品名は各権利者に帰属します。eNSP、VirtualBox、機器イメージは正規の提供元から個別に入手し、各ライセンスに従ってください。
