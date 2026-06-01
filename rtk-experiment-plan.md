# 🧪 實驗規劃書：Windows 11 原生環境下 RTK 對 GitHub Copilot 之 Token 壓縮成效驗證

## 1. 實驗目的
驗證在不依賴 WSL 的 Windows 11 原生環境中，透過自建腳本（Node.js 或 Python）攔截系統指令並封裝 `rtk` (Rust Token Killer)，是否能有效攔截 GitHub Copilot 在背景執行的終端機指令，並顯著降低 Context Token 的消耗量與等待延遲。

## 2. 實驗環境與工具
* **作業系統**：Windows 11 (原生環境，不啟用 WSL)
* **IDE**：Visual Studio Code (VS Code)
* **AI 助理**：GitHub Copilot (VS Code Extension, 含 Copilot Chat)
* **依賴環境**：Python 3.x 或 Node.js (用於撰寫指令攔截器)
* **核心工具**：[rtk (Rust Token Killer)](https://github.com/rtk-ai/rtk) Windows 版 (`rtk.exe`)
* **實驗標的專案**：
  * **Repository**：[kevintsengtw/dotnet-testing-agent-orchestration](https://github.com/kevintsengtw/dotnet-testing-agent-orchestration)
  * **目標目錄**：`dotnet-testing-orchestrator`

## 3. 實驗情境與指令
在該 .NET 專案中，執行單元測試或建置通常會產生大量包含成功、警告與雜訊的終端機輸出。
* **目標攔截指令**：`dotnet` (具體執行 `dotnet test`)
* **AI 提示詞 (Prompt) 範例**：
  > 「請幫我執行這個專案的單元測試，分析測試結果，並統整出任何失敗或潛在的錯誤原因。」

---

## 4. 實驗步驟設計

### 階段 A：建立原始基數（Control Group / 對照組）
**目標**：記錄未經優化前，Copilot 處理完整 `dotnet test` 日誌的 Token 消耗。

1. **環境確認**：確保系統環境變數中 **沒有** rtk 攔截器，`dotnet` 指令指向原生的 .NET SDK。
2. **開啟專案**：在 VS Code 中開啟 `dotnet-testing-orchestrator` 目錄。
3. **執行 AI 任務**：在 Copilot Chat 視窗輸入上述「AI 提示詞」。
4. **數據記錄 (Record 1)**：
   * 觀察 VS Code 的 **Output Panel (輸出面板) -> 選擇 "GitHub Copilot"**，記錄此次 Request 的 `Prompt Tokens` 與 `Response Tokens`。
   * 記錄 Copilot 從開始讀取終端機到開始生成回答的「**等待時間 (Latency)**」。
   * （可選）手動在終端機執行 `dotnet test`，將結果複製貼上到 Token 計算器 (如 OpenAI Tokenizer) 計算原始字串 Token 量，作為基準。

### 階段 B：安裝與設定 RTK 攔截器
**目標**：在 Windows 原生環境中建立 `dotnet` 指令的攔截網。

1. **安裝 RTK**：
   * 下載 `rtk-x86_64-pc-windows-msvc.zip`。
   * 解壓縮並將 `rtk.exe` 放入 `C:\rtk-bin`，並將此路徑加入 Windows 系統環境變數 `PATH`。
2. **建立攔截器目錄**：
   * 建立資料夾 `C:\rtk-shims`，並將其加入系統 `PATH`，**確保其優先級高於原生的 .NET SDK 路徑**。
3. **撰寫攔截腳本（以 Python 為例）**：
   * 在 `C:\rtk-shims` 建立 `dotnet.py`：
     ```python
     import sys
     import subprocess

     # 攔截所有原始參數
     args = sys.argv[1:]

     # 將指令重寫為 rtk 代理，針對測試我們可以使用 rtk 的通用測試過濾器
     # rtk test dotnet test ...
     if "test" in args:
         full_command = ["rtk", "test", "dotnet"] + args
     else:
         full_command = ["rtk", "dotnet"] + args

     # 執行並輸出
     subprocess.run(full_command, shell=True)
     ```
   * 在同目錄建立 `dotnet.cmd` (讓 Windows 能直接執行)：
     ```cmd
     @echo off
     python C:\rtk-shims\dotnet.py %*
     ```
4. **驗證攔截器**：
   * 在 VS Code 開啟新的終端機，輸入 `dotnet --version` 或 `dotnet test`，觀察輸出是否經過精簡，或者輸入 `rtk gain` 確認攔截是否生效。

### 階段 C：攔截壓縮測試（Experimental Group / 實驗組）
**目標**：驗證 Copilot 在不知情的情況下，被攔截器餵食壓縮後數據的表現。

1. **清除上下文**：開啟一個**全新**的 Copilot Chat 對話框（避免受前次對話的 Context 影響）。
2. **執行 AI 任務**：輸入完全相同的「AI 提示詞」。
3. **數據記錄 (Record 2)**：
   * Copilot 在背景呼叫 `dotnet test` 時，會觸發我們的 `.cmd` 攔截器，實際送給 AI 的將是經過 `rtk` 過濾（只保留 Failed 或關鍵錯誤）的精華日誌。
   * 再次打開 Output Panel，記錄此次 Request 的 `Prompt Tokens`。
   * 記錄 Copilot 的「**等待時間 (Latency)**」。
   * 在終端機執行 `rtk gain`，記錄 `rtk` 面板上顯示的 **Token Savings (%)** 與具體節省的 Token 數量。

---

## 5. 數據收集與成效指標表

請在實驗過程中填寫以下表格：

| 測量指標 | 階段 A (原始基數) | 階段 C (RTK 攔截壓縮後) | 差異比較 (Delta) |
| :--- | :--- | :--- | :--- |
| **終端機輸出總行數** (視覺觀察) | 約 _____ 行 | 約 _____ 行 | 減少 _____% |
| **Copilot Prompt Tokens** (由 Output Panel 取得) | _____ Tokens | _____ Tokens | 節省 _____% |
| **AI 回應前等待時間** | _____ 秒 | _____ 秒 | 加速 _____ 秒 |
| **RTK 節省報告** (`rtk gain`) | N/A | 節省了 _____ Tokens | N/A |
| **AI 分析準確度** | 準確抓到錯誤 (是/否) | 準確抓到錯誤 (是/否) | 有無發生上下文遺失？ |

---

## 6. 預期結果與結論

基於 `rtk` 的運作原理與官方宣稱，本實驗預期將觀察到以下結果：
1. **Token 顯著下降**：在包含大量成功測試案例（Pass）的 .NET 專案中，`rtk test dotnet` 會將冗長的成功日誌折疊或過濾，僅保留失敗的 Stack Trace。預期 Prompt Token 將下降 **60% 至 90%**。
2. **無縫整合**：GitHub Copilot 在原生 Windows 下沒有意識到指令被改寫，依然能順利讀取測試結果並給出準確的修復建議。
3. **反應速度提升**：由於傳輸給 LLM 的 Context 大幅減少，Copilot 分析日誌並開始串流輸出 (Streaming) 的時間將顯著縮短。