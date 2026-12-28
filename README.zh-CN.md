<div align="center">

# ensp-labdesk

**让 AI Agent 根据题目和参考图搭建 eNSP 网络，验证连通性并交付离线报告。**

[English](README.md) · **简体中文** · [Español](README.es.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Português (Brasil)](README.pt-BR.md)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

[快速开始](#快速开始) · [第一个实验](#第一个实验) · [实验流程](#实验流程) · [如何读报告](#如何读报告) · [工具参考](#工具参考) · [常见问题](#常见问题)

</div>

ensp-labdesk 是运行在 Windows 上的本地 MCP 服务。把实验题目或拓扑截图发给 Agent，它会先画出草图。**你在浏览器中核对设备、端口和地址并批准后，Agent 才能创建或修改工程。**

![交互式报告示例，左侧显示总部与分部的路由器、终端和接口地址，右侧列出拓扑比对和两次连通检查](docs/images/report-overview.png)

*报告界面使用项目自带模板和模拟数据。实际报告中，点击设备可以查看配置改动，点击链路可以核对两端地址和状态。*

## 快速开始

### 准备环境

- 在有交互式桌面和默认浏览器的 Windows 电脑上运行 MCP。项目要求 Windows 8.1 及以上、Python 3.10 及以上。下面的安装命令需要 Git。
- 安装 eNSP，确认能找到 `eNSP_Client.exe`。本项目开发和测试使用 **eNSP 1.2.00.510**。
- 双路由示例、无线设备及部分防火墙需要与 eNSP 匹配的 VirtualBox 和设备镜像。请自行安装，并先确认所需设备可以在 eNSP 中手动启动。

### 安装

在 PowerShell 中进入准备存放项目的目录（下文以 `D:\agent` 为例），运行以下命令。

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
Set-Location ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

将 Agent 的工作目录设为 `D:\agent`。让工具目录 `ensp-labdesk` 和实验目录 `labs` 并列存放，两者不能互相包含。

### 接入 Agent

在支持 stdio 的 MCP 客户端中添加服务。如果客户端使用 `mcpServers` 格式，将下面的服务条目合并到已有配置中。请按本机路径修改 `command`、`ENSP_HOME` 和 `ENSP_WORKSPACE`。其他客户端可在其 stdio 设置中填写相同的命令、参数和环境变量。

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

保存并重新加载 MCP，然后请 Agent 做一次只读检查。

> 调用 ensp_status 和 list_models，告诉我是否找到了 eNSP、实验目录在哪里，以及是否支持 AR2220。

确认 `installed=true`、`workspace` 指向预期的 `labs` 目录，且型号列表包含 `AR2220`。这一步无需启动 eNSP，`running=false` 也可以继续。

<details>
<summary>环境变量与手动启动检查</summary>

| 变量 | 设置方法 |
| --- | --- |
| `ENSP_HOME` | 指向包含 `eNSP_Client.exe` 的目录，查找和运行客户端时必需。 |
| `ENSP_WORKSPACE` | 建议填实验根目录的绝对路径。默认使用启动目录下的 `labs`，从源码目录启动时使用仓库旁的 `labs`。在名为 `labs` 的目录中启动时直接使用该目录。 |
| `VBOX_MANAGE` | 可选。指定 `VBoxManage.exe` 的完整路径。程序还会查找 VirtualBox 注册表项和 `Program Files` 下的默认位置。 |
| `ENSP_START_XY` | 可选。用 `x,y` 指定启动按钮相对窗口外框左上角的坐标。通常保留自动定位。 |

在仓库根目录运行 `.\.venv\Scripts\python.exe -B -m ensp_labdesk` 可以检查服务能否加载。stdio 服务启动后会等待客户端输入，终端可能一直没有输出。按 `Ctrl+C` 停止手动启动的进程，随后在客户端里验证连接。

</details>

## 第一个实验

复制这段话发给 Agent 即可。无需手写 JSON。

> 请在 eNSP 中创建名为 two-routers 的实验。用两台 AR2220 路由器 AR1、AR2，通过各自的 GE0/0/0 直连。
> 给 AR1 配置 10.0.0.1/30，给 AR2 配置 10.0.0.2/30。
> 先展示草图、方案和假设，打开审阅页等我确认。重载 eNSP 前提醒我保存旧工程并征得我的同意。
> 配置完成后，从 AR1 ping AR2，再从 AR2 ping AR1。核对实际拓扑与方案，给我一份包含两次检查结果的离线 HTML 报告。

![双路由示例的只读草图，AR1 与 AR2 通过 GE0/0/0 直连，右侧列出组网方案与验收条件](docs/images/topology-preview.png)

*上图用示例数据渲染。红点表示规划端口。对话里的草图链接供查看，只有自动打开的本机审阅页可以提交决定。*

1. **核对草图。** 检查两端接口和地址。若需调整，点击「退回修改」并告诉 Agent 修改意见。若无误，勾选「我已查看并核对本次拓扑草图」，点击「确认并允许继续」，然后回到对话告诉 Agent 已通过。
2. **保存旧工程。** 重载会强制关闭当前 eNSP 客户端，未保存的改动会丢失。保存后再同意重载。若窗口标题中没有工程名，还需核对画布。
3. **查看结果。** 在报告总览中核对拓扑静态检查、方案比对和两个方向的 ping。默认示例路径为 `D:\agent\labs\two-routers\two-routers.report.html`。跨电脑查看时请复制 HTML 文件，`reportLink` 只指向本机文件。

## 实验流程

```mermaid
flowchart LR
  A[提交需求] --> B[生成草图] --> C{本人审阅}
  C -->|退回修改| B
  C -->|批准| D[建图与校验] --> E[启动与配置] --> F[验收与报告]
```

### Agent 如何执行

1. **准备方案。** 新实验调用 `plan_reference`，传入 `<任务名>.topo`、完整的非敏感需求、摘要和假设。它只生成计划和只读草图。后续把返回的 `topo` 传给 `topo_path`，把 `taskId` 传给 `task_id`。
2. **等待审阅。** 在对话中完整展示 `previewMarkdown`，再调用 `plan_review` 打开本机临时审阅页并停下等待本人反馈。禁止代点、模拟审批或轮询。批准前不得建工程、启动设备、配置、验收或生成报告。
3. **确认当前版本。** 用户回复后用 `task_status` 核对 `reviewStatus=approved`。本次服务中新建的计划才调用 `plan_confirm(accepted=true)`。被退回时先询问修改意见，修改后重新提交并审阅。
4. **构建拓扑。** 新工程先 `topo_create`，已有工程直接编辑。沿用审阅过的坐标和端口，完成后调用 `topo_validate`，用 `topo_diff` 比对方案。编辑磁盘拓扑会使原窗口绑定和验收结果失效。
5. **启动与配置。** 用户同意关闭旧窗口后调用 `ensp_reload_topo(confirm_close=true)`。若 `requiresProjectConfirmation=true`，请用户核对画布后再向 `ensp_start_devices` 传 `confirm_project=true`。检查控制台就绪情况，再用 `device_push_config` 配置设备。
6. **验收与交付。** 有结构化计划时用 `lab_verify` 做整体验收，分别检查 `ok`、`errorCode` 和 `verification.passed`。失败后修正并重测。通过后用 `write_task_report` 生成报告，向用户发送 `reportLink`。

**接续旧计划时**，先用 `task_status(refresh_preview=true)` 取回计划并重建只读页面。完整展示后再打开审阅页，等待用户反馈并通过 `task_status` 核对 `reviewStatus=approved`。MCP 重启后，审批通过时用 `task_resume(accepted=true)` 获取新的 `taskId`，重新加载已有工程并验证。按 `allowedActions` 和 `recommendedAction` 判断下一步。

## 支持范围与限制

| 场景 | 自动化范围 | 需要人工处理的部分 |
| --- | --- | --- |
| 参考图与拓扑 | Agent 解读题目或图片，MCP 绘制草图、编辑工程、检查端口与地址。 | 核对推测的型号、接口和网段，在浏览器中审阅。 |
| 路由器与交换机 | 后台启动设备，不移动鼠标。通过 Console 下发配置、保存并检查回显。 | 保持 eNSP 窗口未最小化，处理阻塞弹窗。 |
| 终端与无线 | PC、Server、Client、STA 支持地址、掩码和网关。STA 为无线终端，不能接网线。 | 无 Console 的实验需要人工验证连通性。 |
| Cloud 与 Server | 可以添加设备，配置支持的拓扑属性。 | Cloud 绑定真实网卡，以及 Server 的 DNS、HTTP、FTP 服务设置需在 eNSP 界面完成。 |

具体型号、接口范围和 Console 支持情况以 `list_models` 为准。

## 实验目录

新任务传 `two-routers.topo`，服务会选用 `labs\two-routers\two-routers.topo`。显式子目录和旧版平铺工程保留原位置。以 `ensp_status.workspace` 为实验根目录，以 `plan_reference` 返回的 `taskDir` 和 `topo` 为实际路径。

| 文件 | 用途 |
| --- | --- |
| `<name>.preview.html` | 可缩放、平移和打印的离线只读草图 |
| `<name>.plan.json` | 需求、方案、假设和确认记录。重启服务后需要重新审阅 |
| `<name>.topo` | 审阅通过后创建的可编辑 eNSP 工程 |
| `<name>.journal.jsonl` | 拓扑变更、启动、配置、命令和检查记录 |
| `<name>.report.html` | 包含图标、样式、交互脚本和报告数据的独立网页 |
| `ui-buttons.json` | 窗口消息模式按需缓存的启动按钮位置和窗口尺寸 |

**所有实验文件都放进本任务的 `taskDir`。** 首次调用前处理参考图时，先用 `labs\<任务名>\`。截图、裁剪图、脚本、配置、桥接程序、日志、临时依赖和缓存也遵守此规则。辅助命令以任务目录为工作目录，使用 `python -B`。不要写入 MCP 仓库、`.tmp` 或 `.venv`，也不要把实验依赖安装进 MCP 环境。服务会校验输出路径并拒绝越界写入和重定向文件链接，Agent 自行执行的外部命令需遵守同一限制。

### 如何读报告

- **总览**显示已通过和待核对的检查、最近连通结果、问题和原始需求。可以从检查结果跳到对应设备。
- **拓扑**可在标注视图和 eNSP 原坐标视图之间切换。绿点表示物理和协议均为 UP，红点表示存在 DOWN，灰点表示状态未知。点击链路查看两端接口、地址、VLAN 和数据来源。
- **设备**支持按名称、IP、VLAN 或协议搜索。点击设备查看前后变化、命令、保存结果、当前配置和检查记录。蓝标统计改动记录条数，包含未成功的操作。

导出默认 `collect_live=true`，只回读当前绑定工程。接口地址依次取自实时接口摘要、运行配置和最近成功的命令。终端参数取自工程。方案标注和拓扑编辑前的历史记录不能充当本轮实测证据。已交付且工程未变时，当前授权会话可通过 `task_status` 找回报告链接。

## 工具参考

共 35 个工具。展开各组查看用途和关键参数。调用时遵守 `allowedActions`、`mustStop` 和 `requiresUserConfirmation`，具体参数以客户端列出的工具签名为准。

<details>
<summary>环境、审阅与任务恢复（10 个）</summary>

| 工具 | 用途 |
| --- | --- |
| `ensp_status` | 查看实验根目录、客户端路径、进程、窗口和已打开的 Console 端口（2000–2099）。 |
| `list_models` | 查询型号、接口编号范围和 Console 支持情况。 |
| `plan_reference` | 提交方案，返回 `taskId`、`topo`、`taskDir`、`previewHtml` 和 `previewMarkdown`。 |
| `plan_review` | 在默认浏览器打开或复用当前草图的临时本机审阅页。 |
| `plan_confirm` | 提交用户对当前版本的批准。`accepted=false` 撤回本轮授权。 |
| `task_status` | 默认只读。`refresh_preview=true` 仅重建草图页面，保留工程、计划和授权状态。 |
| `task_resume` | 服务重启并重新审阅后换取新任务 ID，清除旧窗口绑定和验收结果。 |
| `task_checkpoint` | 可传 `title`，保存磁盘工程和图注，返回 `checkpointId`。 |
| `task_rollback` | 用户同意后传 `confirm=true` 和 `checkpoint_id`，先自动备份再恢复。 |
| `task_reset` | 用户同意后传 `confirm=true`，备份当前工程并重建空拓扑，保留需求与检查点。 |

检查点只覆盖磁盘文件。回滚和重置不会恢复虚拟机内存或运行配置，之后须重新加载。普通编辑保留历史，改名后记录跟随原设备。回滚、重置和外部替换工程会开始新的记录。

</details>

<details>
<summary>创建、编辑与校验拓扑（13 个）</summary>

| 工具 | 用途 |
| --- | --- |
| `topo_create` | 创建空工程。工程已存在时继续编辑。 |
| `topo_add_devices` | 批量添加设备，每项必填 `name` 和 `model`，可指定中心坐标 `x`、`y`。 |
| `topo_connect` | 传 `left`、`right`，可指定 `leftPort`、`rightPort`。接受 `GE0/0/0`、`GigabitEthernet0/0/0` 或 `G0/0/0`，省略时选择空闲接口。串口与以太网不能互连。 |
| `topo_set_terminal` | 增量设置单台终端，掩码可用 `24` 或 `255.255.255.0`。 |
| `topo_set_terminals` | 用 `terminals` 批量修改，全部校验通过后一次写入。 |
| `topo_update_device` | 按 `name` 修改 `new_name`、坐标或 `terminal`，保留设备 ID 与连线。 |
| `topo_disconnect` | 断开唯一匹配的连线。平行链路用 `left_port` 和 `right_port` 区分。 |
| `topo_remove_device` | 确认后传 `name`、`confirm=true`，移除设备及关联连线。 |
| `topo_inspect` | 读取磁盘设备、端口范围、终端参数和连线。 |
| `topo_validate` | 检查设备、Console、端口占用、连线、地址和网关。 |
| `topo_diff` | 用传入的 `expected`、已保存的结构化计划或简单 Mermaid 图比对工程。 |
| `topo_auto_layout` | 按层排版，默认 `columns=4`。 |
| `topo_add_label` | 传 `text`、`x`、`y` 写入原生 `txttip` 图注。仅 `export_svg=true` 时另存 SVG。 |

PC、Server、Client、STA 可设置 `ip`、`mask` 和 `gateway`。前三种还支持 `dns1`，仅 PC 支持 `dns2` 和 `dhcp`。更新时保留未传字段，空字符串清除地址，`dhcp=false` 关闭自动获取。路由器和交换机接口地址通过 `device_push_config` 配置。

</details>

<details>
<summary>启动设备、查看状态与配置（6 个）</summary>

| 工具 | 用途 |
| --- | --- |
| `ensp_reload_topo` | 经用户同意后强制关闭当前客户端并重开工程。必须传 `confirm_close=true`。 |
| `ensp_start_devices` | 后台启动，默认等待 120 秒。检查 `ready`、`allReady`、`failures` 和 `restarts`。 |
| `device_status_batch` | 可传 `targets`，只查询当前工程。批量读取最多并发 4 路，同一端口串行。 |
| `device_exec` | 在已确认并启动的工程中按设备名或 Console 端口指定 `target`。每条命令仅允许单行 `display`、`dis` 或 `return`。 |
| `device_push_config` | 自动进入系统视图，逐条下发，默认保存。列表中不要加入 `system-view`、`return` 或 `save`。遇错停止，已执行的命令可能仍然生效。 |
| `device_save_config` | 只保存当前运行配置，不重放旧命令。 |

保留 `start_x=-1`、`start_y=-1` 时优先通过 Windows PowerShell 调用 UI Automation 的 `InvokePattern`。若按钮不支持调用，服务通过定向窗口消息操作 eNSP 自绘工具栏，按客户区尺寸复用或重新测量按钮位置。可同时指定两个坐标或设置 `ENSP_START_XY`。UIA 超时或结果不明时停止，避免重复启动。

`startMethod` 为 `uia` 或 `win32`，`mouse=false` 表示未移动鼠标。窗口可被遮挡，不能最小化。服务只处理单个 eNSP 客户端。清理克隆时同时匹配已知名称和工程设备 UUID，跳过 `AR_Base` 等模板。路由器长时间加载时，可针对匹配的克隆重试一次。

</details>

<details>
<summary>探测、验收与交付（6 个）</summary>

| 工具 | 用途 |
| --- | --- |
| `device_probe` | 探测一个实验内 IPv4 地址，或通过 `checks` 查询 `interface`、`route`、`vlan`、`arp`、`config`。 |
| `device_verify` | 对一台设备执行 `ping` 或 `expect` 断言，按脱敏后回显中的字面文本匹配。 |
| `lab_verify` | 汇总拓扑检查、方案比对、计划和本次补充的设备断言、`manual_results`。 |
| `lab_snapshot` | 保存状态 JSON 和标注 SVG。经用户确认后传 `screenshot=true`、`confirm_capture=true`，只截取绑定窗口。 |
| `report_preview` | 返回 HTML 正文，不写文件、不改变阶段。默认 `collect_live=false`。 |
| `write_task_report` | 返回报告绝对路径 `report` 和本地链接 `reportLink`。`problems` 可补充问题说明。 |

- ping 目标限当前终端、成功配置中记录的接口地址、已确认计划的 `expected.devices[].ip` 或 `expected.checks[].ping`。部分丢包会重试一次。最后一次回显正常且显示零丢包（如 `0.00%`）才判定可达。仅查看状态不能完成验收。
- `lab_verify(snapshot=true)` 同时保存 JSON 和 SVG，经用户确认并加上 `confirm_capture=true` 才截屏。报告只列出快照文件名。**截图和原始工程备份未经脱敏**，请先核对内容。文本过滤也有局限，勿使用生产凭据。
- 配置变化后重新验收。未通过时，仅在用户明确同意后才可用 `accept_incomplete=true` 导出注明未完成的报告，任务保持开放。

</details>

### 参数示例

<details>
<summary>双路由实验的完整 plan_reference 参数</summary>

```json
{
  "topo_path": "two-routers.topo",
  "mermaid": "",
  "task_requirements": "请在 eNSP 中创建名为 two-routers 的实验。用两台 AR2220 路由器 AR1、AR2，通过各自的 GE0/0/0 直连。给 AR1 配置 10.0.0.1/30，给 AR2 配置 10.0.0.2/30。先展示草图、方案和假设，打开审阅页等我确认。重载 eNSP 前提醒我保存旧工程并征得我的同意。配置完成后，从 AR1 ping AR2，再从 AR2 ping AR1。核对实际拓扑与方案，给我一份包含两次检查结果的离线 HTML 报告。",
  "summary": "AR1 与 AR2 通过 GE0/0/0 直连，分别使用 10.0.0.1/30 和 10.0.0.2/30。",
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
    "title": "双路由互联 · 示例",
    "notes": {"AR1": "总部", "AR2": "分部"},
    "zones": [{"name": "互联段", "members": ["AR1", "AR2"], "subnet": "10.0.0.0/30"}],
    "linkLabels": [
      {"caption": "点对点", "leftAddress": "10.0.0.1/30", "rightAddress": "10.0.0.2/30"}
    ]
  }
}
```

- 按实际需求填写参数。优先传 `mermaid=""` 并提供 `expected.devices` 和 `expected.links`。`x`、`y` 表示设备中心，可按参考图填写或省略以自动分层。若使用简单 Mermaid，传图表正文，节点 ID、连线和标注须与结构化数据一致。
- `drawing` 只控制展示。`linkLabels` 与 `expected.links` 同序等长，无标注的位置用 `{}`。`leftAddress` 和 `rightAddress` 跟随声明的端点。建图后还需配置接口，两个方向的检查分别写入 `checks`。

</details>

<details>
<summary>路由器连接 PC 时的 expected 与人工验收</summary>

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
  "manual": ["核对终端画面"]
}
```

按设备名精确比对，只比较显式声明的属性。省略 `links` 跳过连线比对，`links=[]` 表示预期没有连线。人工核对后向 `lab_verify` 提交 `manual_results={"核对终端画面":true}`，按实际结果填写布尔值。

既未声明设备断言也未声明人工项时，按返回的 `manualRequired` 补充结果。纯终端实验默认为「终端连通性」，有 Console 的实验默认为「实验要求已核验」。纯终端启动会跳过 Console 轮询，此时 `allReady=false`，需要人工核验。

</details>

## 常见问题

| 现象或错误码 | 处理方法 |
| --- | --- |
| 找不到 eNSP 或实验目录不对 | 检查 `command` 是否指向虚拟环境中的 `python.exe`，确认 `ENSP_HOME` 下有 `eNSP_Client.exe`，`ENSP_WORKSPACE` 与仓库互不包含。重载 MCP 后重新查询 `ensp_status`。 |
| `REVIEW_UNAVAILABLE` / `REVIEW_EXPIRED` | 检查交互式桌面和默认浏览器。审阅页有效期 10 分钟，超时或未批准就关闭页面时，重新展示草图并申请审阅。 |
| `PLAN_REQUIRED` / `PLAN_NOT_CONFIRMED` | 核对工程路径。缺计划时从 `plan_reference` 开始，已有计划时先用 `task_status` 确认当前版本和审阅状态。 |
| `TASK_EXPIRED` / `TASK_BUSY` | ID 过期时省略旧 `task_id` 查询状态，服务重启后走接续流程。忙碌时等待占用任务或桌面的操作完成。 |
| `CONFIRMATION_REQUIRED` / `INVALID_STAGE` | 查看 `allowedActions` 和 `requiresUserConfirmation`。确认需要用户同意的具体操作，按当前阶段继续。 |
| `TOPO_ALREADY_EXISTS` / `INVALID_TOPOLOGY` | 用 `topo_inspect` 查看已有工程，根据 `topo_validate` 的错误修正拓扑，避免重复创建。 |
| `WINDOW_NOT_READY` / `DEVICE_TIMEOUT` | 保留一个未最小化的 eNSP 主窗口，处理弹窗。查看 `failures` 和设备状态，核实上一步结果再决定是否重试。 |
| eNSP 错误 40，或交换机无 Console | 查看本次启动新增的日志。`Raw-mode is unavailable` 指向 Hyper-V 虚拟化冲突。交换机请排查 WinPcap 与 Npcap 驱动冲突。 |
| `CONFIG_FAILED` / `RESULT_UNKNOWN` | 先用 `device_exec` 核实已生效的命令，避免自动重放整批配置。 |
| `SAVE_FAILED` / `SAVE_UNCONFIRMED` | `applied=true`、`saved=false` 表示已下发但未确认保存。检查实际状态后按需调用 `device_save_config`。 |
| `VERIFY_FAILED` | 查看 `results` 和 `manualRequired`，修正失败项、补充人工结果后重新验收。 |
| 报告导出提示日志损坏 | 日志按任务和编辑轮次隔离。末尾中断的记录可恢复，中间行损坏会阻止导出。保留原件，按错误中的行号核对备份。 |

## 开发

在仓库目录中运行测试。

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

测试在自动清理的隔离目录中运行，覆盖跨进程 stdio 接续、人工审阅流程、接口编号、报告地址归属、丢包重试、命令翻页和启动诊断。设备、虚拟机和桌面操作使用模拟对象，实际兼容性需在目标 eNSP 环境中验证。

## 许可证与声明

Copyright © 2026 BovidJang。采用 [MIT 许可证](LICENSE)。

ensp-labdesk 是社区工具，与华为及 eNSP 官方没有隶属或授权关系。相关产品名称归各自权利人所有。本仓库不提供 eNSP、VirtualBox 或设备镜像，请从合法来源获取并遵守相应许可。
