# 實驗結論報告：RTK 對 GitHub Copilot 測試工作流程之 Token 壓縮成效

> **實驗期間**：2026-05-29
> **環境**：Windows 11 原生（非 WSL）、VS Code 1.122+、GitHub Copilot 0.50+
> **工作負載**：dotnet-testing-agent-orchestration v2.0.0，對 `TemperatureConverter` 建立單元測試
> **工具版本**：RTK (Rust Token Killer) 0.40.0

---

## 1. 結論摘要（TL;DR）

**RTK 對「.NET 測試 orchestration」這個工作流程的 token 節省量有限，未達官方宣稱的 60–90%。**

主要發現：

- **總輸入 token 幾乎無變化**（中位數 -0.1%），這是最關鍵的指標。
- 輸出 token、LLM 請求次數、回合耗時雖有下降（-19% ~ -24%），但**主要來自 agent 行為的隨機波動**，而非 RTK 過濾的直接效果。
- `rtk gain` 整場實驗只攔截到 **10 個指令、累計節省 107 tokens**，直接佐證 RTK 在此場景幾乎沒有施力點。
- 三輪實驗的輸入 token 變異（2.2M–3.68M）**大於** Stage A 與 Stage C 之間的中位數差異，代表在 n=3 的樣本下，RTK 效果在統計上不顯著。

**判定：在此特定工作流程中，RTK 不是有效的 token 優化手段。實驗就此收尾，不再增加輪數。**

> **補充（針對「用 RTK 省 Copilot 點數」的目標）**：在 6/1 後的 **usage-based billing（依 token 計費）**下，花費 = token 量 × 模型單價。RTK 雖然是壓縮 token 的工具，但本實驗證明它在此工作流程可壓縮的 token 佔比極低（僅 107 tokens / 數百萬）；真正有效的省錢手段是 **prompt caching**（cached input 僅 1/10 價）。詳見 [§6 計費換算分析](#6-copilot-計費usage-based換算延伸分析)。

---

## 2. 實驗設計

| 階段 | RTK 狀態 | 執行方式 | 輪數 |
|---|---|---|---:|
| **Stage A**（對照組） | Off | orchestrator 主 agent，固定 prompt | 3 |
| **Stage C**（實驗組） | On（注入模式） | 同上，相同 prompt | 3 |

**固定 prompt**：
```
測試專案: samples/practice/src/Practice.Core
測試目標: samples/practice/src/Practice.Core/TemperatureConverter.cs
建立 TemperatureConverter 類別的單元測試
```

**每輪流程**：重置 workspace（刪除測試檔、`.orchestrator/`、`bin`/`obj`）→ Analyzer → Writer → Executor → Reviewer 四階段 → 收集 metrics。

**量測來源**：VS Code Copilot 的 JSONL debug log（主 agent + 所有 `runSubagent-*.jsonl` 子代理流量合併後依時間切窗）。

---

## 3. 量測結果

### 3.1 Stage A vs Stage C 中位數比較

| 指標 | A 中位數 (min–max) | C 中位數 (min–max) | Δ (C vs A) |
|---|---:|---:|---:|
| 總輸入 token | 2,450,216 (2,440,098–3,038,030) | 2,448,379 (2,202,012–3,679,653) | **-0.1%** |
| 最大單次輸入 token | 120,004 (112,536–123,372) | 114,357 (57,793–125,865) | -4.7% |
| 總輸出 token | 48,959 (47,698–53,362) | 38,576 (38,221–58,190) | -21.2% |
| LLM 請求次數 | 63 (63–68) | 51 (49–66) | -19.0% |
| 工具呼叫數 | 83 (81–86) | 78 (66–90) | -6.0% |
| 首字延遲 TTFT (ms) | 2,032 (1,737–2,312) | 2,066 (437–2,557) | +1.7% |
| 回合耗時 (ms) | 966,319 (843,682–1,155,674) | 736,474 (675,349–1,018,075) | -23.8% |

### 3.2 Stage C 三輪明細

| Run | LLM | 輸入 token | 輸出 token | 最大輸入 | TTFT (ms) | 工具呼叫 | 測試數 | 審查 | 耗時 |
|---|---:|---:|---:|---:|---:|---:|---:|:--|---:|
| 1 | 51 | 2,202,012 | 38,576 | 57,793 | 437 | 66 | 9 | B+ | 12m36s |
| 2 | 49 | 2,448,379 | 38,221 | 114,357 | 2,066 | 78 | 31 | A+ | 11m11s |
| 3 | 66 | 3,679,653 | 58,190 | 125,865 | 2,557 | 90 | 15 | B+ | 16m59s |

### 3.3 RTK 自身節省報告（`rtk gain`）

| 項目 | 數值 |
|---|---:|
| 攔截指令數 | 10 |
| 輸入 token | 190 |
| 輸出 token | 83 |
| 節省 token | 107 |
| 平均節省率 | 56.3% |

> 節省率 56.3% 雖看似可觀，但**基數極小（僅 190 tokens）**，相對於整場數百萬 token 的工作量，影響可忽略。

---

## 4. 為何 RTK 在此場景槓桿很小

1. **核心輸出已自行壓低**：測試流程主要走 `dotnet build` / `dotnet test`，且 Executor 階段已使用 `WarningLevel=0 /clp:ErrorsOnly` 與 `--no-build` 壓掉雜訊，RTK 沒有多少可再過濾的內容。

2. **大宗 token 不經 RTK**：實際 token 消耗來自 **skill RAG 檢索內容**與 **agent prompt / 交接 JSON**，這些都在 LLM context 層流動，不經過 RTK 的 shell 輸出過濾層。

3. **Windows 原生無 auto-rewrite hook**：native Windows 沒有 Unix shell，RTK 的自動改寫 hook 無法運作，退回 `copilot-instructions.md` 注入模式（僅「建議」agent 使用 `rtk`），`git`/`ls`/`cat` 等指令不會被自動轉成 `rtk` 等價指令。

4. **agent 隨機性主導差異**：Stage C 輸入 token 範圍 2.2M–3.68M（差距 67%），其中 Run 3 甚至高於 Stage A 任何一輪。agent 自身的非確定性遠大於 RTK 帶來的差異，使得 n=3 的中位數比較不具統計意義。

---

## 5. 與原始預期的落差

| 原始預期（實驗計畫書 §6） | 實際結果 |
|---|---|
| Prompt token 下降 60–90% | 總輸入 token -0.1%（幾乎無變化） |
| 無縫整合、agent 不知情 | ✅ 成立（注入模式運作正常，測試品質未受損） |
| 反應速度顯著提升 | TTFT +1.7%（中位數無改善）；回合耗時 -23.8% 但歸因於 agent 變異 |

落差主因：原始計畫假設 RTK 會攔截 `dotnet test` 的冗長日誌，但實際工作流程中該日誌已被建置參數壓低，且 orchestration 的 token 大宗在 RAG 與 prompt，非 shell 輸出。

---

## 6. Copilot 計費（usage-based）換算（延伸分析）

> 本節以 **2026-06-01 後的 usage-based billing（依 token 計費 + GitHub AI Credits）**為準，回答「跑這個工作流程要花多少 AI Credits、固定預算能跑幾次」。
> **計費規則**：花費 = token 量 × 模型單價，換算成 **GitHub AI Credits**（1 credit = $0.01 USD）。「點數」在新制即 AI Credits。

### 6.1 模型單價（GPT-5.3-Codex，usage-based）

依 [GitHub 官方定價文件](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing)，`GPT-5.3-Codex` 每百萬 token 單價：

| 類型 | 單價 / 1M tokens | 備註 |
|---|---:|---|
| Input（輸入） | $1.75 | |
| Cached input（快取輸入） | $0.175 | 僅 input 的 **1/10** |
| Output（輸出） | $14.00 | |

### 6.2 單次執行成本（無快取，最壞值）

以實驗 token 數換算（$ × 100 = credits）：

| 來源輪次 | Input | Output | 成本計算 | AI Credits |
|---|---:|---:|---|---:|
| Run 3（最重） | 3,679,653 | 58,190 | $6.44 + $0.81 = $7.25 | **725** |
| Stage C 中位（Run 2） | 2,448,379 | 38,221 | $4.28 + $0.54 = $4.82 | **482** |

> 計算式（Run 3）：`3,679,653 ÷ 1e6 × 1.75 = $6.44`；`58,190 ÷ 1e6 × 14 = $0.81`。

### 6.3 固定點數預算可執行次數（usage-based，無快取最壞值）

| 點數預算 | 以 Run 3（725 credits/次） | 以 Stage C 中位（482 credits/次） |
|---:|---:|---:|
| 1,000 | **1 次** | **2 次** |
| 1,900 | **2 次** | **3 次** |
| 3,900 | **5 次** | **8 次** |

### 6.4 Cache 才是此工作流程最有效的省錢手段

新制下 **cached input 只要 1/10 價**。本工作流程的 ~245 萬 input token 大宗是每次重帶的静態前綴（system prompt、skill、指令檔），命中快取後成本大幅下降。

以 Run 3、假設 **80% input 命中快取** 估算：

| 項目 | 計算 | 成本 |
|---|---|---:|
| Cached input（80%） | 2,943,722 ÷ 1e6 × 0.175 | $0.52 |
| Full input（20%） | 735,931 ÷ 1e6 × 1.75 | $1.29 |
| Output | 58,190 ÷ 1e6 × 14 | $0.81 |
| **合計** | | **$2.62 → 262 credits** |

→ 單次從 725 credits 降到 ~262 credits（**省約 64%**），1,900 點可執行次數從 2 次拉到 **7 次**。

### 6.5 對「省點數」目標的結論

- **usage-based 新制下，省錢的關鍵是「prompt caching」而非 RTK**：cached input 直接降到 1/10 價，是本工作流程最有效的手段。RTK 只能壓縮 shell 輸出（本實驗僅 107 tokens），效益遠不及 caching。
- 次佳手段是**減少 output token 與 LLM 請求次數**（output 單價 $14 是 input 的 8 倍），例如精簡 orchestration 階段、減少 Executor 修正迷圈。

> ⚠️ 本實驗 metrics 未分離 cached / non-cached token，§6.4 快取情境為示意。要取得精確數字，需在 `scripts/collect-metrics.py` 解析 log 的 `cached_tokens` 欄位實測命中率。

### 6.6 附註：request-based billing（舊制，不適用於 6/1 後新用戶）

若為 **Copilot Pro / Pro+ 年費方案且 6/1 後仍選擇留在 request-based billing** 的舊用戶，則仍依「請求數 × 模型倍率」計費（`GPT-5.3-Codex` 倍率 6/1 前 1×、6/1 後 6×）。此模式下 token 量不影響點數，RTK 與 caching 都無法省點數——唯一方向是減少請求次數。因本實驗以 usage-based 新制為準，此模式僅作對照。

---

## 7. 建議

- **本工作流程**：不建議導入 RTK 作為 token 優化手段，效益不成比例。
- **若要驗證 RTK 真實價值**：應改用 **shell 指令密集**的場景（大量 `git log`、`grep`、`docker logs`、`cat` 大型檔案），這類輸出才是 RTK 設計的目標，60–90% 的壓縮率才可能顯現。
- **若要得出統計顯著結論**：需將每組樣本提升至 8–10 輪，並改用 median + IQR 或 Mann-Whitney U 檢定壓過 agent 隨機性。

---

## 8. 產出檔案

| 檔案 | 內容 |
|---|---|
| `results/stageA-*.json`（×3） | Stage A 三輪原始 metrics |
| `results/stageC-*.json`（×3） | Stage C 三輪原始 metrics |
| `results/comparison.md` | A vs C 自動產生對照表 |
| `results/experiment-conclusion.md` | 本報告 |
| `REPRODUCE.md` | 從零重現指南（含 RTK Windows 安裝步驟） |
| `orchestrator-timing.log` | 各階段與各輪計時事件 |

---

*報告產生日期：2026-05-30*
