<div align="center">

# ensp-labdesk

**Build an eNSP lab from a prompt or diagram, test connectivity and get an offline report.**

**English** · [Simplified Chinese](README.zh-CN.md) · [Spanish](README.es.md) · [Japanese](README.ja.md) · [German](README.de.md) · [Portuguese (Brazil)](README.pt-BR.md)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

[Quick start](#quick-start) · [First lab](#first-lab) · [Lab workflow](#lab-workflow) · [Reading a report](#reading-a-report) · [Tool reference](#tool-reference) · [Troubleshooting](#troubleshooting)

</div>

ensp-labdesk is a local MCP server for Windows. Give your agent a lab description or a screenshot of a network diagram. It drafts the topology for you to inspect in your browser. **You approve the devices, ports and addresses before the agent can create or change the project.**

![Example report showing head office and branch networks on the left, with topology checks and two connectivity tests on the right](docs/images/report-overview-en.png)

*Both screenshots use sample data and English translations of the Chinese interface. In the offline report, select a device to see configuration changes or a link to inspect both endpoints.*

## Quick start

### Requirements

- Run the server on a Windows desktop with a default browser. The project requires Windows 8.1 or later and Python 3.10 or later. The install commands below use Git.
- Install eNSP and locate `eNSP_Client.exe`. The version used for development and testing is **1.2.00.510**.
- The two-router example, wireless devices and some firewalls require compatible VirtualBox and device images. Install these separately and check that you can start the devices in eNSP.

### Install

Open PowerShell in the parent directory for the project. The examples use `D:\agent`.

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
Set-Location ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Set the agent's working directory to `D:\agent`. Keep the server in `ensp-labdesk` and labs in a sibling directory named `labs`. Neither directory may contain the other.

### Connect an agent

For clients that use `mcpServers`, merge this entry into the existing configuration. Adjust `command`, `ENSP_HOME` and `ENSP_WORKSPACE` to match your machine. For other stdio clients, enter the same executable, arguments and environment variables in their server settings.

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

Reload the MCP server in your client. Ask the agent to check the connection without starting a lab.

> Call ensp_status and list_models. Tell me whether you found eNSP, where labs will be saved and whether AR2220 is available.

Check that `installed=true`, `workspace` points to the intended `labs` directory and the model list includes `AR2220`. The client can be closed at this point, so `running=false` is fine.

<details>
<summary>Environment variables and manual startup check</summary>

| Variable | Setting |
| --- | --- |
| `ENSP_HOME` | Directory containing `eNSP_Client.exe`. Required to locate and run the simulator. |
| `ENSP_WORKSPACE` | An absolute path is recommended. Defaults to `labs` under the launch directory, or beside the repository when launched from inside it. Launching in a directory named `labs` uses that directory directly. |
| `VBOX_MANAGE` | Optional full path to `VBoxManage.exe`. The server also checks the VirtualBox registry entries and the default location under `Program Files`. |
| `ENSP_START_XY` | Optional `x,y` coordinates of the Start button relative to the top-left of the outer window frame. Leave unset for automatic detection. |

Run `.\.venv\Scripts\python.exe -B -m ensp_labdesk` in the repository root to check that the server loads. A stdio server waits for client input and may appear idle. Press `Ctrl+C` to stop this manual process, then verify the connection in your client.

</details>

## First lab

Copy this prompt into your agent.

> Create an eNSP lab named two-routers. Connect two AR2220 routers, AR1 and AR2, using GE0/0/0 on both.
> Assign 10.0.0.1/30 to AR1 and 10.0.0.2/30 to AR2.
> Show me the draft, plan and assumptions, then open the review page and wait for my approval. Before reloading eNSP, remind me to save my work and ask permission to close the old window.
> Ping AR2 from AR1 and AR1 from AR2. Compare the actual topology with the plan and give me an offline HTML report with both results.

![Read-only preview of the example lab, with both GE0/0/0 interfaces, planned addresses and the two ping checks](docs/images/topology-preview-en.png)

*Red dots mark planned ports. The link in chat opens a read-only preview. Submit your decision on the separate review page that the agent opens in your browser.*

1. **Review the draft.** Check the ports and IP addresses at both ends. To request changes, select the left button at the bottom of the review page and describe your changes in chat. To approve, tick the checkbox and select the blue button on the right. Then tell the agent you approved.
2. **Save your current work.** Reloading forcibly closes eNSP and discards unsaved changes. Save before agreeing to the reload. If the title bar omits the project name, also check the canvas.
3. **Open the report.** Look for the static topology check, the comparison with the plan and both ping results. With the example paths, the file is `D:\agent\labs\two-routers\two-routers.report.html`. To share across computers, copy the HTML file. `reportLink` points to a local file.

## Lab workflow

```mermaid
flowchart LR
  A[Request] --> B[Draft] --> C{User review}
  C -->|Revise| B
  C -->|Approve| D[Build and validate] --> E[Start and configure] --> F[Verify and report]
```

### How the agent runs a lab

1. **Draft the plan.** Call `plan_reference` with `<name>.topo`, the complete non-sensitive request, a summary and assumptions. This creates just the plan and read-only preview. Pass the returned `topo` as `topo_path` and `taskId` as `task_id` on subsequent calls.
2. **Wait for review.** Share all of `previewMarkdown` in chat, call `plan_review` and stop until the user replies. Never click for the user, simulate approval or poll. Project creation, changes, device startup, configuration, verification and report generation must wait for approval.
3. **Check the version.** After the user replies, call `task_status` and check `reviewStatus=approved`. Use `plan_confirm(accepted=true)` for a draft created in the current server session. On rejection ask what to change, then resubmit the revised draft for review.
4. **Build the topology.** Use `topo_create` for a new project or edit the existing one. Reuse the reviewed coordinates and ports. Run `topo_validate` and compare against the plan with `topo_diff`. Disk edits invalidate the previous window binding and verification.
5. **Start and configure devices.** With permission to close the old window, call `ensp_reload_topo(confirm_close=true)`. If `requiresProjectConfirmation=true`, ask the user to check the canvas before passing `confirm_project=true` to `ensp_start_devices`. Check console readiness before calling `device_push_config`.
6. **Verify and deliver.** For a structured plan, run `lab_verify` and inspect `ok`, `errorCode` and `verification.passed` separately. Fix failures and retest. Once verified, call `write_task_report` and send the user its `reportLink`.

**To resume a saved plan**, call `task_status(refresh_preview=true)` to retrieve it and rebuild the read-only page. Share the full preview, open the review page again, wait for the user and check `reviewStatus=approved` with `task_status`. After a server restart, use `task_resume(accepted=true)` once approved. Keep the new `taskId`, reload any existing project and verify again. Follow `allowedActions` and `recommendedAction`.

## Capabilities and limits

| Area | What the agent and server do | What you do |
| --- | --- | --- |
| Reference diagram | The agent interprets the request or screenshot. The server draws the draft, edits the project and checks ports and addresses. | Review inferred models, interfaces and subnets in the browser. |
| Routers and switches | Start devices in the background without moving the mouse. Configure, save and read responses through the console. | Keep eNSP unminimized and dismiss blocking dialogs. |
| Terminals and wireless | Set addresses, masks and gateways on PC, Server, Client and STA. A wireless STA cannot take a wired link. | Verify connectivity manually in labs without consoles. |
| Cloud and Server | Add devices and set supported topology properties. | Bind Cloud to a physical adapter and configure Server DNS, HTTP and FTP services in eNSP. |

Use `list_models` to check the available models, interface ranges and console support.

## Lab directory

For a new task, pass `two-routers.topo` to select `labs\two-routers\two-routers.topo`. Explicit subfolders and existing flat projects keep their locations. Use `workspace` from `ensp_status` for the lab root and the absolute `taskDir` and `topo` from `plan_reference` for the current task.

| File | Purpose |
| --- | --- |
| `<name>.preview.html` | Read-only offline draft with zoom, pan and print controls |
| `<name>.plan.json` | Requirements, plan, assumptions and confirmation record. A restart requires fresh review |
| `<name>.topo` | Editable eNSP project created after approval |
| `<name>.journal.jsonl` | Topology edits, startup, configuration, commands and checks |
| `<name>.report.html` | Offline delivery with embedded icons, styles, scripts and report data |
| `ui-buttons.json` | Start button position and window size cached when needed for window messages |

**Keep every lab artifact inside its `taskDir`.** For image preprocessing before the first call, use `labs\<name>\`. This includes screenshots, crops, scripts, configurations, bridges, logs, temporary dependencies and caches. Run helpers from the task directory with `python -B`. Keep lab files out of the MCP repository, `.tmp` and `.venv`. Never install lab dependencies in the MCP environment. The server checks output paths and rejects writes outside the lab root or through redirecting file links. The agent must enforce the same rules for external commands.

### Reading a report

- **Overview** shows passed and pending checks, recent connectivity, problems and the original request. Follow a linked result to the device's checks.
- **Map** switches between annotations and the original eNSP coordinates. Green pins mean both physical and protocol states are up, red indicates a down state and gray means unknown. Select a cable for both interfaces, addresses, VLANs and data sources.
- **Devices** lets you search by name, IP, VLAN or protocol. Select a device for before and after values, commands, saves, current configuration and checks. Blue badges count change records, including unsuccessful attempts.

Export defaults to `collect_live=true` for the bound project only. Interface addresses come from live summaries first, then running configuration, then successful commands. Terminal values come from the project. Treat planned labels and records from before a topology edit as historical context. The current authorized session can recover the report link through `task_status` while the delivered project remains unchanged.

## Tool reference

Expand a group for details on the 35 tools. Follow `allowedActions`, `mustStop` and `requiresUserConfirmation`. The tool signatures in your client list the full arguments.

<details>
<summary>Environment, review and recovery (10 tools)</summary>

| Tool | Purpose |
| --- | --- |
| `ensp_status` | Show the lab root, client path, process, windows and open console ports in the 2000–2099 range. |
| `list_models` | List device models, interface ranges and console support. |
| `plan_reference` | Submit the plan and return `taskId`, `topo`, `taskDir`, `previewHtml` and `previewMarkdown`. |
| `plan_review` | Open or reuse the temporary local review page for the current draft in the default browser. |
| `plan_confirm` | Commit the user's approval of this revision. Pass `accepted=false` to revoke authorization. |
| `task_status` | Read-only by default. `refresh_preview=true` rebuilds only the preview, preserving the plan, project and authorization. |
| `task_resume` | After a restart and fresh review, issue a new task ID and discard the previous window binding and verification. |
| `task_checkpoint` | Save the on-disk topology and labels with an optional `title`. Returns `checkpointId`. |
| `task_rollback` | With user consent, pass `confirm=true` and `checkpoint_id` to back up the project and restore a checkpoint. |
| `task_reset` | With user consent, pass `confirm=true` to back up the project and create a blank topology, retaining requirements and checkpoints. |

Checkpoints cover disk files only. Rollback and reset leave VM memory and running configurations alone. Reload the project afterward. Regular edits preserve history across device renames. Rollbacks, resets and external project replacements start a new history.

</details>

<details>
<summary>Topology creation, editing and validation (13 tools)</summary>

| Tool | Purpose |
| --- | --- |
| `topo_create` | Create a blank project. If the project exists, continue editing it. |
| `topo_add_devices` | Add devices with `name`, `model` and optional center coordinates `x` and `y`. |
| `topo_connect` | Connect `left` and `right` with optional `leftPort` and `rightPort`. Use `GE0/0/0`, `GigabitEthernet0/0/0` or `G0/0/0`, or omit for a free port. Serial and Ethernet ports cannot connect to each other. |
| `topo_set_terminal` | Update one terminal. Masks accept `24` or `255.255.255.0`. |
| `topo_set_terminals` | Apply a `terminals` batch in one write after validating the entire batch. |
| `topo_update_device` | Select by `name` and update `new_name`, coordinates or `terminal` while preserving device ID and links. |
| `topo_disconnect` | Remove a uniquely matched link. Specify `left_port` and `right_port` to distinguish parallel links. |
| `topo_remove_device` | After confirmation, pass `name` and `confirm=true` to remove the device and its links. |
| `topo_inspect` | Read devices, console ports, free interface ranges, terminal settings and links from disk. |
| `topo_validate` | Check devices, consoles, port use, links, addresses and gateways. |
| `topo_diff` | Compare the project to supplied `expected` data, the saved structured plan or a simple Mermaid graph. |
| `topo_auto_layout` | Arrange devices in layers, defaulting to `columns=4`. |
| `topo_add_label` | Write a native `txttip` using `text`, `x` and `y`. A separate SVG requires `export_svg=true`. |

PC, Server, Client and STA support `ip`, `mask` and `gateway`. The first three also accept `dns1`. Only PC supports `dns2` and `dhcp`. Updates preserve omitted fields. An empty string clears an address and `dhcp=false` disables automatic addressing. Configure router and switch interfaces through `device_push_config`.

</details>

<details>
<summary>Device startup, inspection and configuration (6 tools)</summary>

| Tool | Purpose |
| --- | --- |
| `ensp_reload_topo` | With permission, force-close the existing client and open the project. Requires `confirm_close=true`. |
| `ensp_start_devices` | Start in the background with a default wait of 120 seconds. Inspect `ready`, `allReady`, `failures` and `restarts`. |
| `device_status_batch` | Query consoles in the current project, optionally limited to `targets`. Batch reads use at most four consoles at once and serialize work on each port. |
| `device_exec` | In a confirmed, started project, select `target` by device name or console port. Each command must be a single-line `display`, `dis` or `return`. |
| `device_push_config` | Enter system view, apply commands sequentially and save by default. Omit `system-view`, `return` and `save`. Stops on error. Earlier commands may still have taken effect. |
| `device_save_config` | Save the current running configuration without replaying commands. |

With `start_x=-1` and `start_y=-1`, Windows PowerShell first tries UI Automation's `InvokePattern`. When the custom toolbar has no invokable button, the server sends window messages directly to eNSP. It reuses or remeasures the position based on client size. Supply both coordinates or set `ENSP_START_XY` to select window messages. An uncertain UIA result or timeout stops the operation to avoid duplicate starts.

`startMethod` is `uia` or `win32`. `mouse=false` means no mouse movement. Other windows can cover eNSP. Keep one eNSP client open and unminimized during startup. Clone cleanup requires a recognized name and matching project device UUID, and skips templates such as `AR_Base`. A router stuck loading may get one retry using its own clone.

</details>

<details>
<summary>Probes, verification and delivery (6 tools)</summary>

| Tool | Purpose |
| --- | --- |
| `device_probe` | Ping one lab IPv4 address or use `checks` to read `interface`, `route`, `vlan`, `arp` or `config`. |
| `device_verify` | Check one device with `ping` or `expect`. Expected text is matched literally against redacted output. |
| `lab_verify` | Combine static validation, plan comparison, planned and extra device checks and `manual_results`. |
| `lab_snapshot` | Save JSON state and annotated SVG. With permission, pass `screenshot=true` and `confirm_capture=true` to capture only the bound window. |
| `report_preview` | Return the HTML without writing a file or changing stage. Defaults to `collect_live=false`. |
| `write_task_report` | Return the absolute `report` path and local `reportLink`. Add notes with `problems`. |

- Ping targets must come from current terminals, successful interface configurations, or the approved plan's `expected.devices[].ip` or `expected.checks[].ping`. Partial loss triggers one retry. The final response must be valid and show zero loss, such as `0.00%`. A display-only probe cannot complete verification.
- `lab_verify(snapshot=true)` also saves JSON and SVG. Add `confirm_capture=true` only after the user agrees to a screenshot. Reports index snapshot filenames. **Screenshots and raw project backups are unredacted.** Check the contents first. Text filtering has limits, so avoid production credentials.
- Verify again after changing configuration. Only with explicit user consent may `accept_incomplete=true` export a report marked incomplete. The task stays open.

</details>

### Argument examples

<details>
<summary>Complete plan_reference arguments for the two-router lab</summary>

```json
{
  "topo_path": "two-routers.topo",
  "mermaid": "",
  "task_requirements": "Create an eNSP lab named two-routers. Connect two AR2220 routers, AR1 and AR2, using GE0/0/0 on both. Assign 10.0.0.1/30 to AR1 and 10.0.0.2/30 to AR2. Show me the draft, plan and assumptions, then open the review page and wait for my approval. Before reloading eNSP, remind me to save my work and ask permission to close the old window. Ping AR2 from AR1 and AR1 from AR2. Compare the actual topology with the plan and give me an offline HTML report with both results.",
  "summary": "Connect GE0/0/0 on AR1 (10.0.0.1/30) to GE0/0/0 on AR2 (10.0.0.2/30).",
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
    "title": "Two routers · Example",
    "notes": {"AR1": "Head office", "AR2": "Branch"},
    "zones": [{"name": "Transit", "members": ["AR1", "AR2"], "subnet": "10.0.0.0/30"}],
    "linkLabels": [
      {"caption": "Point to point", "leftAddress": "10.0.0.1/30", "rightAddress": "10.0.0.2/30"}
    ]
  }
}
```

- Adapt the arguments to the actual request. Prefer `mermaid=""` with `expected.devices` and `expected.links`. Use the reference image's device centers for `x` and `y` or omit them for automatic layout. If using simple Mermaid, supply the graph body without code fences and keep node IDs, edges and captions consistent with the structured data.
- `drawing` controls annotations only. Keep `linkLabels` in the same order and length as `expected.links`. Use `{}` for an unlabeled link. `leftAddress` and `rightAddress` follow the declared endpoints. Configure the actual interfaces after building the graph and declare both ping directions in `checks`.

</details>

<details>
<summary>Expected topology and manual verification for a router and PC</summary>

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
  "manual": ["Check the terminal screen"]
}
```

Device names must match exactly. Only specified properties are compared. Omit `links` to skip link comparison or use `links=[]` to require no links. After checking the screen, pass `manual_results={"Check the terminal screen":true}` to `lab_verify`, using the actual Boolean result.

If the plan has no device assertions or manual checks, the server asks you to verify terminal connectivity for a terminal-only lab or confirm the lab requirements for a lab with consoles. Copy each key from `manualRequired` into `manual_results` exactly as returned, preserving the original language. Terminal-only startup skips console polling and returns `allReady=false`. Verify connectivity manually.

</details>

## Troubleshooting

| Symptom or error | What to do |
| --- | --- |
| eNSP missing or wrong lab directory | Check that `command` points at the virtual environment's `python.exe`, `ENSP_HOME` contains `eNSP_Client.exe` and the workspace and repository are separate. Reload MCP and call `ensp_status`. |
| `REVIEW_UNAVAILABLE` / `REVIEW_EXPIRED` | Check the interactive desktop and default browser. The review page lasts ten minutes. After expiry or closing it without approval, share the preview again and request a new review. |
| `PLAN_REQUIRED` / `PLAN_NOT_CONFIRMED` | Check the path. Start with `plan_reference` if the plan is missing. Otherwise use `task_status` to check the revision and review state. |
| `TASK_EXPIRED` / `TASK_BUSY` | For an expired ID, query status without the stale `task_id` and follow the restart procedure if needed. For a busy task or desktop, wait for the other operation to finish. |
| `CONFIRMATION_REQUIRED` / `INVALID_STAGE` | Check `allowedActions` and `requiresUserConfirmation`. Identify the operation that needs consent and follow the current stage. |
| `TOPO_ALREADY_EXISTS` / `INVALID_TOPOLOGY` | Inspect the existing project with `topo_inspect` and fix errors from `topo_validate`. Avoid creating it again. |
| `WINDOW_NOT_READY` / `DEVICE_TIMEOUT` | Keep one unminimized eNSP main window and dismiss dialogs. Inspect `failures` and device status before deciding whether to retry. |
| eNSP error 40 or missing switch console | Check log entries added since startup. `Raw-mode is unavailable` points to a Hyper-V conflict. For switches, check for conflicting WinPcap and Npcap drivers. |
| `CONFIG_FAILED` / `RESULT_UNKNOWN` | Use `device_exec` to check which commands took effect. Avoid replaying the batch automatically. |
| `SAVE_FAILED` / `SAVE_UNCONFIRMED` | `applied=true` with `saved=false` means changes were sent and saving is unconfirmed. Inspect the device and use `device_save_config` if appropriate. |
| `VERIFY_FAILED` | Read `results` and `manualRequired`, correct failed checks, provide missing manual results and run verification again. |
| Report export flags a damaged journal | The journal separates tasks and editing sessions. A torn final record is recoverable. A malformed interior line blocks export. Preserve the original and compare the indicated line with a backup. |

## Development

Run the tests from the repository directory.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

The suite uses automatically cleaned temporary directories. It covers stdio recovery across processes, review gates, interface numbering, address attribution in reports, packet loss retries, console pagination and startup diagnostics. Devices, VMs and desktop interactions are simulated. Check compatibility on your target eNSP installation.

## License and notice

Copyright © 2026 BovidJang. Released under the [MIT License](LICENSE).

ensp-labdesk is an independent community project with no affiliation with or authorization from Huawei or the official eNSP product. Product names belong to their respective owners. Obtain eNSP, VirtualBox and device images separately from lawful sources and follow their licenses.
