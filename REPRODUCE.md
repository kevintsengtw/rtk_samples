# RTK × Copilot 實驗 — 重現指南

> 本文件記錄從零重現本實驗的所有步驟、踩過的坑、與工具修補。
> 適用：native Windows 11、VS Code 1.122+、Copilot 0.50+。

## 0. 目標與架構

驗證 [RTK (Rust Token Killer)](https://github.com/sotayamashita/rtk) 對 GitHub Copilot 在 Windows 原生環境的 token 壓縮效益，以 [dotnet-testing-agent-orchestration v2.0.0](https://github.com/kevintsengtw/dotnet-testing-agent-orchestration) 為實際工作負載。

- **Stage A (baseline)**：RTK off，用 orchestrator 主 agent 跑 3 次相同任務
- **Stage C (with RTK)**：RTK on（RTK.md injection 模式），相同任務 3 次
- **比較指標**：總輸入 tokens、最大單次輸入、輸出 tokens、首字延遲 (TTFT)、工具呼叫數

---

## 1. 環境前置 (Phase 0)

| 工具 | 版本 / 來源 | 備註 |
|---|---|---|
| Windows | 11 | native（非 WSL） |
| VS Code | 1.122.0+ | 需支援 custom agents、subagents、autopilot |
| GitHub Copilot 擴充套件 | 0.50.0+ | 同上 |
| .NET SDK | 8.0.421 / 9.0.314 / 10.0.300 | 三版皆裝（驗證專案各需其一） |
| Python | 3.12.10 | 安裝 RTK、跑收集腳本 |
| Node.js | 26.1.0 | 安裝 `mcp-local-rag` |
| Git | 2.54+ | **未裝 git-lfs**，需 bypass（見下方） |

### 1.1 Clone 來源 repo（兩個 reference clone 到 `targets/`）

> repo 內含 LFS pointer 檔。本機未裝 git-lfs 時需要 bypass：

```pwsh
mkdir targets; cd targets
git -c filter.lfs.smudge= -c filter.lfs.required=false clone --depth 1 `
    https://github.com/kevintsengtw/dotnet-testing-agent-orchestration.git
git -c filter.lfs.smudge= -c filter.lfs.required=false clone --depth 1 `
    https://github.com/kevintsengtw/dotnet-testing-agent-skills.git
cd ..
```

⚠️ **Skills repo 結構已改版**：README 寫 skills 在 `.github/skills/`，但實際在 `<repo>/skills/`（含 29 個 `dotnet-testing-*` 目錄 + 1 個 `skill-creator-advanced`）。

### 1.2 把 orchestrator + skills 物化到 workspace root

VS Code Copilot Agent mode 只從 `${workspaceFolder}/.github/agents` 與 `${workspaceFolder}/.github/skills` 發現自訂內容；單純放在 `targets/` 不會被讀取。

```pwsh
$src = "targets\dotnet-testing-agent-orchestration"
$skillsSrc = "targets\dotnet-testing-agent-skills\skills"

New-Item -ItemType Directory -Force -Path .github\agents, .github\skills, .mcp, .orchestrator | Out-Null

# Orchestrator 本身的 agents + 自帶 skill + copilot-instructions + 驗證 samples
Copy-Item -Recurse -Force "$src\.github\agents\*" .github\agents\
Copy-Item -Recurse -Force "$src\.github\skills\*" .github\skills\
Copy-Item -Force "$src\.github\copilot-instructions.md" .github\copilot-instructions.md
Copy-Item -Recurse -Force "$src\samples" .\

# 29 個 dotnet-testing-* skills
Copy-Item -Recurse -Force "$skillsSrc\*" .github\skills\
```

複製完成後應有：
- `.github/agents/`：20 個 `.agent.md`（1 orchestrator + 4 subagents × 4 套）
- `.github/skills/`：30 個目錄（1 自帶 `dotnet-test` + 29 `dotnet-testing*` + 1 `skill-creator-advanced`）
- `samples/`：4 個驗證專案（practice、practice_aspire、practice_integration、practice_tunit），共 674 檔

### 1.3 VS Code 工作區設定

#### `.vscode/settings.json`（v2.0.0 必需）

```jsonc
{
  // v2.0.0 必要設定
  "chat.customAgentInSubagent.enabled": true,
  "github.copilot.chat.responsesApiReasoningEffort": "high",
  "chat.agentFilesLocations": { "${workspaceFolder}/.github/agents": true },
  "github.copilot.chat.agent.autopilot.enabled": true,

  // 量測用：JSONL debug log 必開
  "github.copilot.advanced": { "debug.overrideLogger": true },

  "chat.tools.terminal.autoApprove": { "dotnet list": true }

  // 注意：Stage A baseline 期間絕對不要開啟下面這段（會被 shim 攔截而失真）
  // "terminal.integrated.env.windows": {
  //   "PATH": "${workspaceFolder}\\shims;${env:PATH}"
  // }
}
```

#### `.vscode/mcp.json`（dotnet-testing-skills RAG）

```jsonc
{
  "servers": {
    "dotnet-testing-skills": {
      "command": "npx",
      "args": ["-y", "mcp-local-rag"],
      "env": {
        "BASE_DIR": "${workspaceFolder}/.github/skills",
        "DB_PATH": "${workspaceFolder}/.mcp/dotnet-testing-skills",
        "CACHE_DIR": "${workspaceFolder}/.mcp/cache",
        "RAG_HYBRID_WEIGHT": "0.7",
        "RAG_GROUPING": "similar"
      }
    }
  }
}
```

### 1.4 安裝 `mcp-local-rag` 並建索引

```pwsh
npm install -g mcp-local-rag

# 建索引（首次會自動下載 Xenova/all-MiniLM-L6-v2 embedding model，約 90 MB）
$skillsDir = "$PWD\.github\skills"
$dbPath    = "$PWD\.mcp\dotnet-testing-skills"
$cacheDir  = "$PWD\.mcp\cache"
New-Item -ItemType Directory -Force -Path $dbPath, $cacheDir | Out-Null

Get-ChildItem $skillsDir -Directory | Where-Object { $_.Name -like "dotnet-test*" } | ForEach-Object {
    mcp-local-rag --db-path $dbPath --cache-dir $cacheDir ingest $_.FullName --base-dir $skillsDir
}

mcp-local-rag --db-path $dbPath status
```

建好後 status 應顯示約 99 documents / 1758 chunks（隨 skill repo 版本變動）。

### 1.5 重載 VS Code

`Developer: Reload Window` → Copilot Chat → Agent dropdown 應看到 `dotnet-testing-orchestrator` 等 20 個 agents。Output panel → 「MCP」面板應看到 `dotnet-testing-skills` 已啟動。

---

## 2. 實驗用腳本

### 2.1 `scripts/collect-metrics.py`

解析 Copilot Chat debug JSONL，輸出單次 turn 的 token/latency 紀錄。

**關鍵特性**：
- `--since` / `--until` ISO timestamp 切窗（必填，避免抓到舊 turn）
- **自動聚合 `runSubagent-*.jsonl`**：v2.0.0 orchestrator 走 child session，子 agent 的 LLM 請求在兄弟 jsonl 檔，必須跨檔合併才能看到真實成本
- 毫秒級檔名避免同秒覆寫
- 順便抓 `rtk gain --all --format json` 快照（無 rtk 時為 null）

用法：
```pwsh
python scripts\collect-metrics.py --stage A `
    --since "2026-05-29T07:51:38" --until "2026-05-29T08:04:19" `
    --note "..."
```

⚠️ `--since/--until` 是 **UTC**。若 timing log 用本地時間，記得換算（台灣 +08:00）。

### 2.2 `scripts/compare.py`

讀 `results/stageA-*.json` 與 `results/stageC-*.json`，輸出 `results/comparison.md`。

### 2.3 Shim（Phase 3 fallback，非預設啟用）

- `shims/dotnet.cmd` + `shims/dotnet.py`：把 `dotnet test` 改寫成 `rtk test dotnet test`，其他 `dotnet ...` 變 `rtk dotnet ...`。
- 啟用方式：取消註解 `.vscode/settings.json` 內 `terminal.integrated.env.windows.PATH`，reload window。
- ⚠️ Stage A baseline 期間 **不可** 啟用。

---

## 3. 量測流程（每個 Stage 跑 3 次）

每次 run 的標準操作：

1. **重置 workspace**（保證每次條件一致）
   ```pwsh
   Remove-Item -Force samples\practice\tests\Practice.Core.Tests\TemperatureConverterTests.cs -ErrorAction SilentlyContinue
   Remove-Item -Recurse -Force .orchestrator\TemperatureConverter -ErrorAction SilentlyContinue
   Get-ChildItem samples\practice -Recurse -Directory -Include bin,obj | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
   New-Item -ItemType Directory -Force -Path .orchestrator\TemperatureConverter | Out-Null
   ```
2. **記下 UTC 開始時間** → 寫進 `orchestrator-timing.log`
   ```pwsh
   $start = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss")
   Add-Content -Path orchestrator-timing.log -Value "=== STAGE_A_RUN_N ==="
   Add-Content -Path orchestrator-timing.log -Value "WORKFLOW_START $start"
   ```
3. **在 Copilot Chat 用主 agent 觸發**（注意：不是手動跑 4 個 subagent；那樣量測會偏向手動 prompt）：

   選 agent：`dotnet-testing-orchestrator`，固定 prompt：
   ```
   測試專案: samples/practice/src/Practice.Core
   測試目標: samples/practice/src/Practice.Core/TemperatureConverter.cs
   建立 TemperatureConverter 類別的單元測試
   ```
4. **完成後記下 UTC 結束時間**
5. **收集**：
   ```pwsh
   python scripts\collect-metrics.py --stage A `
       --since "<UTC start>" --until "<UTC end + ~3min>" `
       --note "Run N; orchestrator main agent; RTK=off"
   ```

---

## 4. Stage A 基線實際數值（2026-05-29）

| 指標 | Run 1 | Run 2 | Run 3 | 中位數 |
|---|---:|---:|---:|---:|
| LLM 請求數 | 68 | 63 | 63 | **63** |
| 輸入 tokens 總計 | 3,038,030 | 2,450,216 | 2,440,098 | **2,450,216** |
| 最大單次輸入 | 112,536 | 120,004 | 123,372 | **120,004** |
| 輸出 tokens 總計 | 53,362 | 47,698 | 48,959 | **48,959** |
| TTFT (ms) | 1,737 | 2,032 | 2,312 | **2,032** |
| 工具呼叫數 | 86 | 81 | 83 | **83** |
| 工作流時長 | 16:59 | 14:55 | 13:11 | 14:55 |

- 三次跑高度一致（Run 2 / 3 input 差距 < 0.5%），baseline 信度高
- 結果檔：`results/stageA-*.json`

---

## 5. Stage C：啟用 RTK

### 5.1 安裝（native Windows）

⚠️ **不要用 `pip install rtk-cli`** — 那是另一個套件，PyPI 上沒有 RTK。

RTK 是 Rust 寫的，native Windows 用預編 zip：

```pwsh
# 從 https://github.com/TokenFleet-AI/rtk/releases 下載最新 Windows 版
$url  = "https://github.com/TokenFleet-AI/rtk/releases/download/v0.40.0/rtk-x86_64-pc-windows-msvc.zip"
$dest = "$env:USERPROFILE\.local\bin"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$zip = "$env:TEMP\rtk-windows.zip"
Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
Expand-Archive -Path $zip -DestinationPath $dest -Force

# 加到 user PATH（若還沒加）
$userPath = [Environment]::GetEnvironmentVariable('Path','User')
if ($userPath -notlike "*$dest*") {
    [Environment]::SetEnvironmentVariable('Path', "$userPath;$dest", 'User')
}
$env:Path = "$env:Path;$dest"

rtk --version   # 應顯示 rtk 0.40.0
```

替代方案（需 Rust toolchain）：`cargo install --git https://github.com/TokenFleet-AI/rtk`

### 5.2 為 Copilot 初始化

```pwsh
# 在 workspace 根目錄執行；-g 不會生效（因為 --copilot 是 project-scoped）
cd d:\Github\rtk_samples
rtk init -g --copilot
```

這會在 workspace 寫入 2 個檔案：

1. **`.github/hooks/rtk-rewrite.json`** — VS Code Copilot Chat PreToolUse hook config（讓 Copilot 在執行 shell 指令前 rewrite 成 `rtk` 等價指令）
2. **`.github/copilot-instructions.md`** 附加 `<!-- rtk-instructions v2 -->` ... `<!-- /rtk-instructions -->` 區塊（指示 Copilot 把 `git status` 等改成 `rtk git status`）

⚠️ 因為 RTK 修改了 `copilot-instructions.md`，Stage A baseline 用的版本與 Stage C 不同（多了 ~26 行 RTK 注入內容）。這是 RTK 設計上就會這樣，計入 token 增量並不公平 — 但這也是 RTK 在 Windows 的唯一啟用方式。在報告裡要把這 ~26 行的 prompt 增量計入分析。

### 5.3 命令列表（CLI 警告解讀）

安裝完成時 RTK 會印 `[rtk] /!\ No hook installed?? run \`rtk init -g\` for automatic token savings`。**這是針對 Bash 殼層的 PreToolUse hook**，native Windows 無 Unix shell 所以不會裝 — 但 VS Code Copilot Chat 的 hook 已經透過上面的 JSON 配置完成，不影響本實驗。

### 5.4 重啟 VS Code，確認 RTK 啟用

- `Developer: Reload Window`（讓 Copilot 重新讀 copilot-instructions.md + hook config）
- 在 Copilot Chat 隨便下 `@workspace 列出根目錄` 之類指令，看它有沒有用 `rtk ls` 而不是 `dir/Get-ChildItem`
- 或執行一次 `rtk gain` 查看是否有累積記錄

### 5.5 跑 3 次 Stage C（流程同 §3，把 stage 改 C）

```pwsh
python scripts\collect-metrics.py --stage C --since "..." --until "..." `
    --note "Run N; RTK=on; copilot-instructions includes RTK block"
```

---

## 6. 比較與報告

```pwsh
python scripts\compare.py
```

輸出 `results/comparison.md`，包含 Stage A vs C 的中位數、min/max、delta 表，以及每次 run 的詳細紀錄。

---

## 7. 已知陷阱

| # | 問題 | 解法 |
|---|---|---|
| 1 | git-lfs 未裝 → clone 失敗 | `git -c filter.lfs.smudge= -c filter.lfs.required=false clone` |
| 2 | Skills repo 路徑 README 過時 | 用 `<repo>/skills/`，不是 `.github/skills/` |
| 3 | orchestrator 放 `targets/` Copilot 看不到 | 必須複製到 workspace root `.github/agents` & `.github/skills` |
| 4 | `collect-metrics.py` 只抓 main.jsonl | 已修：自動聚合兄弟 `runSubagent-*.jsonl` |
| 5 | 同秒結果檔互相覆寫 | 已修：檔名加毫秒 `_%f`（截到 ms） |
| 6 | Copilot debug log 欄位是 `inputTokens` / `outputTokens` / `ttft`，不是 `promptTokens` | 已在 collector 寫死 |
| 7 | `--since` 是 UTC 但人類常記本地時間 | 寫時間時統一用 `(Get-Date).ToUniversalTime()` |
| 8 | Stage A 用手動觸發 4 個 subagent vs Stage A/C 用主 agent 自走，token 量級完全不同 | **必須** 用主 agent + 最小提示，三次都相同 |
| 9 | 第一個 smoke test run 用手動委派，與後續流程不一致 | 已隔離為 `results/smoketest-discarded-*.json`，不納入基線 |
| 10 | RTK 在 native Windows 無 auto-rewrite shell hook | 走 VS Code Copilot PreToolUse hook (`.github/hooks/rtk-rewrite.json`) + `copilot-instructions.md` injection 雙軌；CLI 警告 `No hook installed` 是針對 Bash 殼層，可忽略 |
| 11 | `pip install rtk-cli` 失敗 | PyPI 沒有此套件；RTK 是 Rust 二進位，從 GitHub Releases 下載 zip 或用 `cargo install --git` |
| 12 | RTK 會直接修改 workspace 的 `.github/copilot-instructions.md` | 預期行為，差異 ~26 行；做 Stage A vs C 比較時把這當作 RTK 自身代價 |

---

## 8. 目錄總覽

```
rtk_samples/
├── .github/
│   ├── agents/                       # 20 個 agent (從 targets 複製)
│   ├── skills/                       # 30 個 skill (從 targets 複製)
│   └── copilot-instructions.md       # 從 targets 複製
├── .vscode/
│   ├── settings.json                 # v2.0.0 必要設定 + debug logger
│   └── mcp.json                      # dotnet-testing-skills MCP
├── .mcp/                             # mcp-local-rag DB + cache (gitignore)
├── .orchestrator/                    # 每 run 的 analyzer/writer/executor 交接 JSON (gitignore)
├── samples/practice/                 # 驗證專案（從 targets 複製）
├── scripts/
│   ├── collect-metrics.py
│   └── compare.py
├── shims/                            # RTK fallback shim（Phase 3 才啟用）
│   ├── dotnet.cmd
│   └── dotnet.py
├── results/
│   ├── stageA-*.json                 # baseline 3 次
│   ├── stageC-*.json                 # RTK 3 次
│   └── comparison.md                 # compare.py 輸出
├── targets/                          # 兩個 reference clone (gitignore)
├── orchestrator-timing.log           # 每 run 的階段計時
├── rtk-experiment-plan.md            # 原始計畫
└── REPRODUCE.md                      # 本文件
```
