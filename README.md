<div align="center">

# ensp-labdesk

Gives an agent the ability to complete a network lab in eNSP on its own.

Lab flow: reference diagram → topology and addresses → start devices → push configuration → verify → one interactive HTML report.

[中文](README.zh-CN.md)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

</div>

---

## Contents

- [Lab flow](#lab-flow)
- [Requirements](#requirements)
- [Install](#install)
- [Connect an agent](#connect-an-agent)
- [Lab directory](#lab-directory)
- [Tools](#tools)
- [Device startup](#device-startup)
- [Task report](#task-report)
- [Development](#development)
- [License](#license)
- [Notice](#notice)

## Lab flow

```mermaid
flowchart LR
  A[Request] --> B[plan_reference]
  B --> C[Share the preview page, plan and assumptions]
  C --> R[plan_review]
  R --> U{User approves in browser}
  U -->|Revise| B
  U -->|Approve| D[plan_confirm]
  D --> E[Write topology and addresses]
  E --> F[ensp_reload_topo]
  F --> G[ensp_start_devices]
  G --> H[device_push_config]
  H --> I[lab_verify]
  I --> J[write_task_report]
  J --> K[Share reportLink]
```

### Browser preview and review

1. Send the complete non-sensitive request, summary and assumptions to `plan_reference`. Prefer `mermaid=""` with `expected.devices` and `expected.links` (see below). Match the supplied image's device centres (`x`, `y`) and ports, or omit coordinates for automatic layout. Reuse the reviewed layout and ports when constructing the project. Simple Mermaid graphs are still supported.
2. Share the full `previewMarkdown` (read-only page link, plan and assumptions), then call `plan_review` and stop. The default browser opens a temporary loopback page rendered from the same plan. Only the user can review and submit a decision there. Never click for the user or poll for approval. The standalone page at `previewHtml` cannot grant permission.
3. Once the user replies, check `task_status` for `reviewStatus=approved`. Use `plan_confirm(accepted=true)` for a new plan. For recovery after a restart, first use `task_status(refresh_preview=true)` to regenerate the page from the saved plan, repeat presentation and review, then use `task_resume(accepted=true)` for an already confirmed project. Refresh does not change the plan, project or authorization. `task_status` is read-only by default.
4. A decline, window closure, ten-minute expiry, revision or service restart requires fresh review. Ask for feedback before revising. Check the interactive desktop and default browser on `REVIEW_UNAVAILABLE`.

The fixed, self-contained template includes an annotated view, an eNSP-style device and port view, pan, zoom, inspection and printing. Red dots represent planned ports, not live status. Supply data for the actual request, not custom HTML. `drawing` is optional; for example, for the single R1–PC1 link below:

```json
{"title":"Office LAN", "notes":{"R1":"Gateway"},
 "zones":[{"name":"Office","members":["R1","PC1"],"subnet":"192.0.2.0/24"}],
 "linkLabels":[{"caption":"LAN","leftAddress":"192.0.2.1/24"}]}
```

When included, `linkLabels` must match `expected.links` in order and length. Use `{}` for an unlabelled cable. `leftAddress` and `rightAddress` refer to the declared endpoints, even if drawn in reverse. Captions, zones and notes are visual annotations, not configuration or acceptance criteria. Declare terminal settings in `expected.devices` and checks in `expected.checks` or `expected.manual`.

## Requirements

- Windows 8.1 or later (Python 3.10 no longer supports Windows 7)
- Python 3.10 or newer
- An installed copy of eNSP. The version used while developing and testing this MCP is **1.2.00.510**
- Router, wireless, and some firewall images also need a VirtualBox release that matches that eNSP version. The program looks up `VBoxManage.exe` from `VBOX_MANAGE`, the VirtualBox registry, or `Program Files`

eNSP, VirtualBox, and device images are not included with this repository.

## Install

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
cd ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .
```

After installing, run `.\.venv\Scripts\python -B -m ensp_labdesk` to confirm the server loads.

Use an agent working directory such as `D:\agent`. Keep `D:\agent\ensp-labdesk` and `D:\agent\labs` separate: neither directory may contain the other.

## Connect an agent

You can hand the MCP to the agent and let it configure itself, or configure it manually with the snippet below.

Add this to the agent client's MCP configuration:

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


| Variable | Role |
| --- | --- |
| `ENSP_HOME` | eNSP install directory. It should contain `eNSP_Client.exe` |
| `ENSP_WORKSPACE` | Absolute lab root recommended. Defaults to `labs` under the launch directory, or next to the repository when launched from inside it |
| `VBOX_MANAGE` | Optional. Full path to `VBoxManage.exe`. When unset, the registry is searched |

Reload the MCP server after saving. The server name is `ensp-labdesk`.

## Lab directory

For a new task, pass `office.topo` to create `labs\office\office.topo`. `plan_reference` returns `taskDir` and the absolute `topo` path. Use that path on subsequent calls. Explicit subfolders and existing flat projects keep their original locations. `ensp_status` returns the lab root as `workspace`.

**Keep every task artifact in `taskDir`**, including screenshots, cropped images, helper scripts, configurations, bridges, logs, temporary dependencies and caches. Use `labs\<name>\` for any image preprocessing before the first call. Never put task files in the MCP repository, `.tmp` or `.venv`, or install task dependencies in the MCP environment. Run helper commands from the task directory and use `python -B` to disable bytecode writes.

The server validates each output path, including temporary topology files and sidecars. It rejects paths outside the lab root and file links that redirect writes. External shell commands do not pass through the MCP server; agents and workspace rules must enforce the same policy there.

Each task directory contains the following files:


| File | Contents |
| --- | --- |
| `<name>.topo` | eNSP project |
| `<name>.preview.html` | Self-contained read-only topology preview |
| `<name>.plan.json` | Reference diagram and the user's confirmation |
| `<name>.journal.jsonl` | Start, configuration, command, and probe records |
| `<name>.report.html` | Single offline deliverable: interactive topology, device changes and verification |
| `ui-buttons.json` | Cached Start button position and window size for the window-message backend |

UI Automation needs no coordinates. The window-message backend reuses the cached position while the client size matches and measures it again when the size changes.

## Tools


| Tool | Role |
| --- | --- |
| `plan_reference` | Render the requested topology page and return `taskId`, `previewHtml` and `previewMarkdown`. |
| `plan_review` | Open or reuse the local browser review page for the current draft. |
| `plan_confirm` | Commit local approval, or revoke authorization with `accepted=false`. |
| `list_models` | List supported models, interface ranges (such as `GE0/0/1-24`), and whether each has a console |
| `ensp_status` | Install path, process, windows, and consoles already open on `2000–2099` |
| `topo_create` | Create an empty project |
| `topo_add_devices` | Add devices. PC, Server, Client and STA support `ip`, `mask` and `gateway`. A mask may be `255.255.255.0` or `24`. Configure router and switch interfaces with `device_push_config`. |
| `topo_connect` | Connect devices. An interface may be `GE0/0/0`, `GigabitEthernet0/0/0`, or `G0/0/0`; when omitted, a free interface is chosen. Serial and Ethernet ports cannot be linked to each other |
| `topo_set_terminal` | Update terminal settings. For both creation and updates, PC, Server and Client support `dns1`. Only PC supports `dns2` and `dhcp`. |
| `topo_inspect` | Read devices, console ports, free interfaces (as ranges), terminal address summaries, and links |
| `ensp_reload_topo` | End the current eNSP process without saving the old canvas, then open the project. `confirm_close` must be `true` |
| `ensp_start_devices` | Start devices without moving the mouse, wait for consoles, and handle failures and devices that stay loading |
| `device_exec` | Run read-only commands only in the current confirmed task; the current `taskId` is required |
| `device_push_config` | Enter system view and push commands one by one. Do not include `system-view` or `return` in the commands. On an error it stops and does not save |
| `device_probe` | `ping` any address, or use `checks` to view `interface`, `route`, `vlan`, and `arp` |
| `write_task_report` | Write one offline HTML page and return its absolute path `report` and shareable `reportLink`. Use `problems` to add notes. |

`device_probe` treats a ping as reachable only when the packet loss is `0.00%` or `0.0%`.

### Additional tools (35 total)

| Tools | Behavior |
| --- | --- |
| `task_status`, `task_resume` | Inspect the plan or resume it with fresh approval as described above. |
| `task_checkpoint`, `task_rollback`, `task_reset` | Save on-disk XML, restore a verified `checkpoint_id`, or create a blank project. Restore and reset require `confirm=true` and automatically back up the existing topology. They do not restore VM memory or live configuration. |
| `topo_update_device`, `topo_disconnect`, `topo_remove_device` | Rename, move, update terminal properties, disconnect a unique link (use `left_port` / `right_port` for parallel links), or remove a node and its links with `confirm=true`. |
| `topo_set_terminals` | Atomic batch of terminal patches. Omitted fields are preserved; an empty address clears it and `dhcp=false` disables DHCP. |
| `topo_validate`, `topo_diff` | Validate graph, ports, addresses and gateways; compare named devices and optionally links with `expected`. Only simple Mermaid node/edge diagrams can be parsed without a structured reference. |
| `topo_auto_layout`, `topo_add_label` | Layered layout or native `txttip` labels at `x,y` shown on the final map. Separate SVG export requires `export_svg=true`. |
| `device_status_batch`, `device_save_config` | Query readiness for current project devices or retry a save without replaying configuration. Batch reads run on at most four consoles concurrently. |
| `device_verify`, `lab_verify` | Verify a device or evaluate the declared topology, device assertions and manual evidence. |
| `lab_snapshot`, `report_preview` | Save JSON/SVG evidence, optionally capture only the bound eNSP window, or preview a report without changing stage or writing files. |

Example `expected` for `plan_reference`:

```json
{"devices":[{"name":"R1","model":"AR2220"},{"name":"PC1","model":"PC","ip":"192.0.2.2","mask":24}],
 "links":[{"left":"R1","right":"PC1","leftPort":"GE0/0/0"}],
 "checks":[{"target":"R1","ping":"192.0.2.2","expect":{"interface":"192.0.2.1/24"}}],
 "manual":["Check terminal UI"]}
```

- Task responses include `allowedActions`, `recommendedAction` and `requiresUserConfirmation`. Check `ok`, `errorCode` and `verification.passed` separately. `TASK_EXPIRED` requires reapproval; `TASK_BUSY` means another worker holds the task or desktop lock. Never blindly repeat an operation with unknown results.
- Validate before reloading. `confirm_close=true` discards unsaved changes. Only a single eNSP client and recognized clone names with matching project UUIDs are eligible. If the project is not in the title, inspect the canvas and pass `confirm_project=true` when starting. File edits invalidate live state.
- `device_exec` accepts only a single-line `display`, `dis` or `return` per command. Configuration changes invalidate verification. Correct mistakes and test again. Missing prompts and failed saves do not count as success. For `SAVE_FAILED` or `SAVE_UNCONFIRMED`, inspect the device and use `device_save_config` if appropriate.
- `expect` matches literal text in redacted `interface`, `route`, `vlan`, `arp` or `config` output. Ping is restricted to declared lab endpoints. A display-only probe is not acceptance. With `expected`, use `lab_verify` and provide `manual_results` for all named manual checks. When no checks are declared, use the keys returned in `manualRequired`. Terminal-only projects skip console polling and require manual evidence.
- `lab_verify(snapshot=true)` saves JSON/SVG automatically. Screenshots require `confirm_capture=true` and, for `lab_snapshot`, `screenshot=true`. Check the window first. **Raw topology backups and screen pixels are not redacted.** Text filtering is best effort; never use real secrets. Journals are task-scoped. A torn final record is recoverable; malformed interior lines block export.
- `write_task_report` normally requires passed verification. With explicit user consent `accept_incomplete=true` exports a clearly marked incomplete report without closing the task. Live addresses take precedence over the latest successful configuration, never rejected commands. Tests use temporary folders, real stdio processes and simulated devices, not live eNSP or VirtualBox.

## Device startup

`ensp_start_devices` does not move the mouse, maximize the window, or request foreground focus. Other windows may cover eNSP. Keep it unminimized and dismiss any blocking dialogs first. Retries target the same eNSP window and never fall back to desktop input.

Leave both `start_x` and `start_y` at `-1` for automatic selection:

1. `startMethod="uia"`: Windows PowerShell calls UI Automation's `InvokePattern`. No additional Python packages are needed.
2. `startMethod="win32"`: If the button is not exposed for invocation, as with the custom toolbar in the tested eNSP 1.2.00.510 installation, the server reads the toolbar from eNSP itself and sends non-client messages directly to its main window. Supplying both `start_x` and `start_y` or setting `ENSP_START_XY=x,y` selects this method directly. Coordinates are relative to the top-left of the current outer window frame.

A timeout or uncertain UIA result stops the operation rather than sending a duplicate request. The result and journal include `mouse=false` and the UIA outcome (`uia`). Check `ready` and `allReady` for actual console readiness.

- When a console does not open, only the VirtualBox log added after this start request is read. `Raw-mode is unavailable` caused by Hyper-V corresponds to the failure commonly shown in the UI as error code 40
- Switches do not use VirtualBox. When a console does not open, a common cause is that the WinPcap and Npcap capture drivers are both present
- When a router console stays on the loading screen and its virtual machine is still running, the server shuts down that device's own clone and requests another start. If there is still no prompt the second time, the result is written to the return value and the lab log

Template virtual machines such as `AR_Base` are not shut down.

## Task report

`write_task_report` writes just `<name>.report.html` inside `taskDir`. Share its `reportLink`; there is no separate Markdown report or diagram. The HTML includes the data, icons, styles and scripts. Open it offline without MCP or a review server. The current authorized session can retrieve the link from `task_status` while the delivered project is unchanged. `report_preview` returns HTML as text without writing a file or changing the stage.

1. **Overview.** Inspect verification, pending checks, recent connectivity, problems, requirements, plan and assumptions. Linked results open the device's checks.
2. **Map.** Inspect actual devices, interfaces, addresses, gateways, routing protocols, VLANs and project notes alongside planned zones and captions. Green pins mean physical and protocol status are both up, red indicates down, gray means unknown. Select a cable for both endpoints and their data sources. Zoom, pan or switch to the original eNSP coordinates.
3. **Devices.** Select a device to see before/after edits, commands, save results, configuration and checks. Blue badges count change records, not successful commands. Search by name, IP, VLAN or protocol. History retains removed devices and follows renames without transferring old commands to reused names.

Export defaults to `collect_live=true` for the bound project only. Interface summaries take precedence over running configuration, then successful commands. Terminal settings come from the project. Planned annotations and records predating topology edits are not current observations. Resets, rollbacks and external replacements start a new history.

The review preview, editable project, plan and journal remain in the task directory. Snapshots, screenshots and separate SVG exports are optional. The page indexes snapshot filenames without embedding raw screenshots.

## Development

```powershell
.\.venv\Scripts\python -B -m unittest discover -s tests -v
```

The tests cover whether the reference diagram requires user confirmation, whether topology links and interface numbering are correct, whether addresses and diagram nodes are accurate, whether probe results are judged correctly, whether console output pages through correctly, and whether error code 40 is recognized from a Hyper-V log.

## License

Copyright (c) 2026 BovidJang. Released under the [MIT License](LICENSE).

## Notice

ensp-labdesk is a community tool. It is not affiliated with or authorized by Huawei or the official eNSP product. Huawei, eNSP, VirtualBox, and related product names belong to their respective owners.

Obtain eNSP, VirtualBox, and device images from a legitimate source and follow their licenses.
