<div align="center">

# ensp-labdesk

让 Agent 在 eNSP 中独立完成网络实验

实验流程：提供参考图 → 编写拓扑与地址 → 启动设备 → 下发配置 → 验证结果 → 交付一个交互式拓扑网页。

[English](README.md)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

</div>

---

## 目录

- [实验流程](#实验流程)
- [环境要求](#环境要求)
- [安装](#安装)
- [接入 Agent](#接入-agent)
- [实验目录](#实验目录)
- [工具](#工具)
- [设备启动](#设备启动)
- [任务报告](#任务报告)
- [开发](#开发)
- [许可证](#许可证)
- [声明](#声明)

## 实验流程

```mermaid
flowchart LR
  A[提供需求] --> B[plan_reference]
  B --> C[分享网页链接、方案及假设]
  C --> R[plan_review 打开浏览器审阅页]
  R --> U{用户本人确认}
  U -->|退回修改| B
  U -->|同意| D[plan_confirm]
  D --> E[编写拓扑及地址]
  E --> F[ensp_reload_topo]
  F --> G[ensp_start_devices]
  G --> H[device_push_config]
  H --> I[lab_verify]
  I --> J[write_task_report]
  J --> K[分享 reportLink]
```

### 网页草图与审阅

1. Agent 按本次需求和参考图填写 `plan_reference`。优先传 `mermaid=""`，用 `expected.devices` 和 `expected.links` 描述设备和连线；`drawing` 只负责图上标注。不要自行生成 HTML、把网页放进 MCP 目录或用示例覆盖用户任务。
2. 在对话中完整展示 `previewMarkdown`（只读网页链接、组网方案、假设），再调用 `plan_review` 打开本机浏览器审阅页。Agent 停下等待，不代点、不轮询。独立网页和审阅页使用同一个模板；只有审阅页能提交决定。
3. 用户核对后勾选「我已查看并核对本次拓扑草图」，点击「确认并允许继续」，回到对话告知 Agent。用 `task_status` 核对 `reviewStatus=approved`，新计划才可 `plan_confirm(accepted=true)`。退回时先问修改意见；改图须重新提交。关闭、超时（10 分钟）、变更草图或服务重启均不能沿用原审批。
4. 接续旧工程时先用 `task_status(refresh_preview=true)` 从原计划重建网页（不改计划、工程或授权），重复展示与人工审阅。重启后已确认的工程用 `task_resume(accepted=true)` 换取新任务 ID。平时 `task_status` 默认只读。

#### Agent 填图示例

以下是一次 `plan_reference` 调用的参数，不是固定实验。按题目替换设备、坐标、端口、分区、验收条件与假设。`x/y` 为设备中心；按参考图排布，或留空由模板自动分层。建图时复用已审阅的坐标及端口。

```json
{
  "topo_path": "双路由互联.topo", "mermaid": "",
  "task_requirements": "使用两台 AR2220 建立点对点链路并验证连通性。",
  "summary": "AR1 和 AR2 使用 GE0/0/0 直连。", "assumptions": ["互联地址使用 10.0.0.0/30。"],
  "expected": {
    "devices": [{"name":"AR1","model":"AR2220","x":180,"y":160},{"name":"AR2","model":"AR2220","x":600,"y":160}],
    "links": [{"left":"AR1","leftPort":"GE0/0/0","right":"AR2","rightPort":"GE0/0/0"}],
    "checks": [{"target":"AR1","ping":"10.0.0.2"}]
  },
  "drawing": {
    "title": "总部与分部互联", "notes": {"AR1":"总部","AR2":"分部"},
    "zones": [{"name":"互联段","members":["AR1","AR2"],"subnet":"10.0.0.0/30"}],
    "linkLabels": [{"caption":"点对点","leftAddress":"10.0.0.1/30","rightAddress":"10.0.0.2/30"}]
  }
}
```

`drawing` 的字段均可选。`linkLabels` 与 `expected.links` 同序等长，无标注的位置填 `{}`；`leftAddress/rightAddress` 对应声明的左右端，`caption` 可写 Trunk、VLAN、OSPF 区域等。标注不是配置或验收条件。终端地址、掩码、网关放在 `expected.devices`，验证要求放在 `expected.checks/manual`。简单 Mermaid 仍可用；与结构化数据并用时，设备 ID、连线和标注不可冲突。

网页内置 SVG 图标和脚本，无需联网。标注视图显示分区、地址和说明，eNSP 视图只显示设备、连线与接口。红点表示规划端口，不表示现场状态。点击设备或连线可看详情，支持缩放、平移和打印。`previewHtml` 为只读网页绝对路径；审批页从当前计划独立渲染，仅通过本机回环地址临时提供。遇到 `REVIEW_UNAVAILABLE` 请检查交互式桌面和默认浏览器；无法绘制时请改用结构化数据。

## 环境要求

- Windows 8.1 及以上（Python 3.10 已不支持 Windows 7）
- Python 3.10 或更高版本
- 已安装的 eNSP，编写和测试时使用的版本为 **1.2.00.510**
- 路由器、无线设备及部分防火墙镜像还需要与 eNSP 版本匹配的 VirtualBox。程序会从 `VBOX_MANAGE`、VirtualBox 注册表或 `Program Files` 中查找 `VBoxManage.exe`

eNSP、VirtualBox 和设备镜像不随本仓库提供。

## 安装

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
cd ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .
```

安装完成后，可以用 `.\.venv\Scripts\python -B -m ensp_labdesk` 确认服务能否正常加载。

将 Agent 的工作目录设为项目和实验目录的上级目录，例如 `D:\agent`。MCP 放在 `D:\agent\ensp-labdesk`，任务文件只放在 `D:\agent\labs`。两者不能互相包含。

## 接入 Agent

你可以直接把 MCP 交给 Agent 自动配置，也可以按下面的示例手动配置。

在 Agent 客户端的 MCP 配置中加入：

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


| 变量             | 作用                                                        |
| ---------------- | ----------------------------------------------------------- |
| `ENSP_HOME`      | eNSP 安装目录，其中应有 `eNSP_Client.exe`                   |
| `ENSP_WORKSPACE` | 实验根目录，建议指定绝对路径。未指定时使用启动工作目录下的 `labs`；从仓库内启动时使用仓库旁的 `labs` |
| `VBOX_MANAGE`    | 可选。`VBoxManage.exe` 的完整路径。未设置时从注册表查找     |

保存配置后重新加载 MCP，服务名为 `ensp-labdesk`。

## 实验目录

新任务传 `office.topo`，服务会自动使用 `labs\office\office.topo`。`plan_reference` 返回 `taskDir`（本次任务目录）和 `topo`（工程绝对路径），后续调用直接使用 `topo`。已按子目录指定的路径和旧版平铺工程保留原位置，不自动搬迁。`ensp_status` 返回实验根目录 `workspace`。

**Agent 的所有实验文件都必须放在 `taskDir` 内。** 包括截图、参考图裁剪、辅助脚本、配置、桥接程序、日志、临时依赖和缓存。调用前需要处理图片时，使用 `labs\<任务名>\`。不可在 MCP 源码目录、`.tmp` 或 `.venv` 里写实验文件，也不可向 MCP 环境安装实验所需的依赖。运行辅助工具时应以任务目录为工作目录，并用 `python -B` 禁止写字节码。

服务会校验每个写入路径，包括拓扑临时文件、计划、日志、报告、结构图和按钮缓存，并拒绝越界路径和可重定向写入的文件链接。直接由 Agent 运行的外部命令不经过 MCP，需由 Agent 和工作区规则遵守同一限制。

每个任务目录中会留下下列文件：


| 文件                   | 内容                         |
| ---------------------- | ---------------------------- |
| `<name>.topo`          | eNSP 工程文件                |
| `<name>.preview.html` | 当前计划的离线只读拓扑网页 |
| `<name>.plan.json`     | 参考图与用户确认记录         |
| `<name>.journal.jsonl` | 设备和连线变更、启动、配置、命令和探测记录 |
| `<name>.report.html`   | 唯一的最终交付页：拓扑、设备改动和验收结果 |
| `ui-buttons.json`      | 使用窗口消息时缓存的启动按钮位置与窗口尺寸 |

UI Automation 直接调用按钮时不需要坐标文件。使用窗口消息时，服务按客户区尺寸复用坐标；尺寸不匹配时会重新测量。

## 工具


| 工具                 | 作用                                                                                              |
| -------------------- | ------------------------------------------------------------------------------------------------- |
| `plan_reference`     | 根据 `task_requirements`、`expected` 和 `drawing` 生成网页，返回 `taskId`、`previewHtml` 和 `previewMarkdown`                      |
| `plan_review` | 在本机浏览器中打开或复用当前版本的审阅页，等待用户操作。 |
| `plan_confirm` | 提交用户在本机窗口给出的批准，或用 `accepted=false` 撤回授权。 |
| `list_models`        | 列出支持的型号、接口范围（如 `GE0/0/1-24`）和是否有命令行                                        |
| `ensp_status`        | 查看安装路径、进程、窗口，以及 `2000–2099` 端口上已打开的命令行                                    |
| `topo_create`        | 新建空工程                                                                                        |
| `topo_add_devices`   | 添加设备。PC、Server、Client、STA 支持 `ip`、`mask`、`gateway`。掩码可写 `255.255.255.0` 或 `24`。路由器和交换机接口地址请用 `device_push_config`。 |
| `topo_connect`       | 连接两台设备。接口可写 `GE0/0/0`、`GigabitEthernet0/0/0` 或 `G0/0/0`，省略时自动选择空闲接口；串口与以太网口不能互连 |
| `topo_set_terminal`  | 修改终端参数。新增和修改时，PC、Server、Client 支持 `dns1`，仅 PC 支持 `dns2` 和 `dhcp`。 |
| `topo_inspect`       | 读取设备、命令行端口、空闲接口（范围写法）、终端地址摘要和连线                                    |
| `ensp_reload_topo`   | 结束当前 eNSP 进程（不保存旧画面）并重新打开工程，`confirm_close` 必须为 `true`                    |
| `ensp_start_devices` | 后台启动设备、等待命令行，并处理启动失败和长时间停留在加载中的设备，不移动真实鼠标 |
| `device_exec`        | 在已启动的设备上执行命令，`target` 可以是设备名或命令行端口号                                      |
| `device_push_config` | 进入系统视图逐条下发配置，命令中不要自带 `system-view` 和 `return`；遇到错误立即停止且不保存       |
| `device_probe`       | `ping` 指定地址，或用 `checks` 查看 `interface`、`route`、`vlan`、`arp`                            |
| `write_task_report`  | 写入一个离线 HTML，返回绝对路径 `report` 和分享链接 `reportLink`。`problems` 可补充问题说明。 |

`device_probe` 只有在丢包率为 `0.00%` 或 `0.0%` 时才判定为可达。

### 补充工具（共 35 个）

| 工具 | 参数与用途 |
| --- | --- |
| `task_status` / `task_resume` | 查看进度或接续工程，详见[网页草图与审阅](#网页草图与审阅)。 |
| `task_checkpoint` | 可选 `title`。保存磁盘 `.topo`（含标注），返回 `checkpointId`；不是虚拟机或运行配置快照。 |
| `task_rollback` / `task_reset` | `confirm=true`；先自动备份，再按 `checkpoint_id` 校验并恢复，或重建空拓扑。不会关闭设备；完成后必须重新加载。 |
| `topo_update_device` | `name`、可选 `new_name`、`x`、`y`、`terminal`。保留 ID 与连线。 |
| `topo_disconnect` / `topo_remove_device` | 断线传 `left/right` 和可选 `left_port/right_port`，多条并行线须唯一匹配。删除设备须 `name` 和 `confirm=true`，同时删除关联连线。 |
| `topo_set_terminals` | 批量 `terminals=[{name,ip,mask,gateway,dns1,dns2,dhcp}]`，全部校验后一次写入。单台和批量均保留未传字段；显式空字符串清除地址，布尔 `false` 关闭 DHCP。 |
| `topo_validate` / `topo_diff` | 校验端口、线缆、地址与网关。`topo_diff` 使用 `expected` 或计划中的结构化参考；仅能自动解析纯节点、简单连线的 Mermaid，复杂图请声明设备和连线。 |
| `topo_auto_layout` / `topo_add_label` | 分层排版 `columns=4`；传 `text,x,y` 写入工程图注，随拓扑显示在报告中。仅指定 `export_svg=true` 时另存 SVG。 |
| `device_status_batch` | 可选 `targets`，只看当前工程的 Console 状态。批量读取最多并发 4 路，同一端口串行。 |
| `device_save_config` | 只保存 `target` 当前运行配置，不重放旧命令。 |
| `device_verify` | 对指定设备执行 `ping` 或 `expect` 中声明的只读检查与文本匹配。 |
| `lab_verify` | 汇总静态检查、预期拓扑、计划和本次的设备断言、`manual_results`。明确要求的人工项不可省略。 |
| `lab_snapshot` | 写入当前状态 JSON 和带标注的 SVG。可选 `screenshot=true, confirm_capture=true`，只截当前绑定的 eNSP 窗口；未确认不截屏。 |
| `report_preview` | 返回完整 HTML 正文，不写文件、不改变阶段。默认只用工程和本轮记录；`collect_live=true` 额外采集运行配置。 |

### 结构化验收示例

`plan_reference` 的可选 `expected` 字段示例。`devices` 按名称精确比较，其他属性仅比较显式声明的字段；省略 `links` 不比较连线，空数组表示期望无连接。`checks` 只针对本工程的已确认设备，不会推测自然语言需求是否满足。

```json
{
  "devices": [{"name":"R1","model":"AR2220"},{"name":"PC1","model":"PC","ip":"192.0.2.2","mask":24}],
  "links": [{"left":"R1","right":"PC1","leftPort":"GE0/0/0"}],
  "checks": [{"target":"R1","ping":"192.0.2.2","expect":{"interface":"192.0.2.1/24"}}],
  "manual": ["核对终端画面"]
}
```

1. 编辑后先 `topo_validate`。重新打开工程需 `confirm_close=true`，会丢弃旧窗口未保存的改动。仅允许单个客户端；克隆清理要求已知名称和当前拓扑设备 UUID 同时匹配。清理失败不继续。若窗口不显示工程名，须人工核对画布，随后使用 `ensp_start_devices(confirm_project=true)`。
2. `device_push_config` 在无回显、进入视图失败、执行出错或保存未确认时不会返回整批成功。`applied=true,saved=false` 表示下发过但未确认保存；先检查实际状态，再按需单独保存。配置变化会清除上一轮验收，失败后可继续修改并重测。编辑磁盘拓扑会回到 `topology`，旧窗口不再有效。
3. `device_exec` 仅用于单行 `display`、`dis` 或 `return`。`device_probe` 仅查状态不算通过；单目标 ping 限本拓扑终端、成功配置地址或计划 `checks` 中的地址。`expect` 支持 `interface/route/vlan/arp/config`，按脱敏后的回显做文字匹配。有结构化计划时用 `lab_verify` 完成整体验收，不能只靠一次 ping。上例人工确认后传 `manual_results={"核对终端画面":true}`。没有 Console 时跳过轮询，`allReady=false` 不代表已通过；未声明人工项时使用「终端连通性」。既无设备断言也无人工验收项的可管理工程需确认「实验要求已核验」。
4. `lab_verify(snapshot=true)` 自动保存状态和图；另传 `confirm_capture=true` 才截屏。**截图像素及原始工程备份未自动脱敏**，必须先确认画面和工程不含敏感资料。文本脱敏仅为辅助，切勿使用生产凭据。任务日志按任务身份和编辑轮次隔离，接续保留同一任务历史；损坏的尾行可恢复，中间损坏会报错。
5. 失败时修正配置并重测。若用户明确同意，可 `write_task_report(accept_incomplete=true)` 导出带未通过标注的报告，不会结束任务。通过后正常生成报告。地址优先采用有效实时读数，缺失时才参考最近成功的配置；失败命令只作为历史记录。

常见错误码：`PLAN_REQUIRED`、`PLAN_NOT_CONFIRMED`、`TASK_EXPIRED`、`TASK_BUSY`、`CONFIRMATION_REQUIRED`、`TOPO_ALREADY_EXISTS`、`INVALID_STAGE`、`INVALID_TOPOLOGY`、`WINDOW_NOT_READY`、`DEVICE_TIMEOUT`、`CONFIG_FAILED`、`RESULT_UNKNOWN`、`SAVE_FAILED`、`SAVE_UNCONFIRMED`、`VERIFY_FAILED`。遇到未知执行结果不要自动重放；先用 `task_status` 及只读检查核实。

## 设备启动

`ensp_start_devices` 不移动鼠标、不强制最大化窗口，也不主动切换前台。eNSP 可以被其他窗口遮挡，但请保持窗口未最小化，并先处理阻塞主窗口的弹窗。初次启动和自动重试都使用同一个 eNSP 窗口，不会回退到真实鼠标操作。

默认保留 `start_x=-1`、`start_y=-1`，由服务选择启动方式：

1. `startMethod="uia"`：通过系统自带的 Windows PowerShell 调用 UI Automation 的 `InvokePattern`，无需额外安装 Python 包。
2. `startMethod="win32"`：没有可调用的控件时（如本机 eNSP 1.2.00.510 的自绘工具栏），后台读取 eNSP 自己绘制的工具栏，向主窗口发送非客户区消息。也可同时提供 `start_x`、`start_y`，或设置 `ENSP_START_XY=x,y`，用相对当前窗口外框左上角的坐标直接走此方式。

如果 UIA 调用超时或结果不明确，服务会报错，不会再发一次启动消息。返回值和实验日志中的 `mouse=false` 表示没有操作真实鼠标，`uia` 记录 UIA 调用结果。是否启动成功以 `ready` 和 `allReady` 为准。

- 命令行没有打开时，只读取本次启动之后新增的 VirtualBox 日志。日志中出现 `Raw-mode is unavailable` 说明是 Hyper-V 占用了虚拟化，对应界面上常见的错误代码 40
- 交换机不使用 VirtualBox。命令行没有打开时，常见原因是 WinPcap 与 Npcap 两套抓包驱动同时存在
- 路由器命令行一直停在加载、虚拟机仍在运行时，服务会关闭这台设备自己的克隆虚拟机并再次启动。第二次仍没有出现提示符时，结果会写入返回值和实验日志

`AR_Base` 等模板虚拟机不会被关闭。

## 任务报告

`write_task_report` 在本次 `taskDir` 中只写一个 `<name>.report.html`。向用户发送返回的 `reportLink` 即可，无需另写 Markdown 或导出结构图。单独复制 HTML 就能在浏览器离线查看，样式、交互、图标及报告数据都在文件内，不连接 MCP，也没有审图操作。已交付且工程未变时，当前授权会话也可通过 `task_status` 找回链接。

1. **报告总览**包含验收结果、待核对项、连通检查、问题、原始需求、方案及假设。选择带链接的检查可以直达设备记录。
2. **标注视图**显示实际设备型号、端口、地址、网关、路由协议、VLAN、工程图注，以及来自草图的分区和方案标注。绿点表示物理和协议均为 UP，红点表示有 DOWN，灰点表示未知。点击链路核对两端和数据来源。可缩放、平移或切换至按原坐标绘制的 eNSP 视图。
3. **点击设备**查看改动前后、配置命令及保存结果、当前配置与检查记录。蓝标是改动记录数，不表示成功次数。也可在设备清单按名称、IP、VLAN 或协议搜索。操作记录保留已移除设备的历史；改名不会把旧命令归给后来复用原名的设备。

默认 `collect_live=true`，仅从当前绑定的工程回读。接口地址优先采用有效的接口摘要，其次采用运行配置，无法回读时才用成功命令。终端参数来自工程；方案标注不是实测值。普通拓扑编辑前的命令仅作为历史，不作为当前配置或验收证据。重置、回滚或外部替换工程后会重新开始记录。

审阅用的只读草图、可继续编辑的工程、计划和日志仍保留在任务目录。只有显式请求的快照、截图或独立 SVG 才会额外导出；网页仅列出快照文件名，不嵌入原始截图。

## 开发

```powershell
.\.venv\Scripts\python -B -m unittest discover -s tests -v
```

测试使用自动清理的隔离目录，包含跨两个 MCP 进程的 STDIO 接续测试。设备、虚拟机和真实 UI 均为模拟，不替代真机验收。测试重点覆盖以下内容：参考图是否必须经用户确认、拓扑连线与接口编号是否正确、报告中的地址归属与结构图节点是否准确、探测结果判定是否可靠、命令回显翻页是否正常，以及能否根据 Hyper-V 日志识别错误代码 40。

## 许可证

本项目采用 [MIT 许可证](LICENSE)。Copyright (c) 2026 BovidJang。

## 声明

ensp-labdesk 是社区工具，与华为及 eNSP 官方没有隶属或授权关系。华为、eNSP、VirtualBox 及相关产品名称归各自权利人所有。

请从合法来源取得 eNSP、VirtualBox 和设备镜像，并遵守相应许可。
