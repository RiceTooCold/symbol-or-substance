# symbol-or-substance

大家多半透過 coding agent 工作；人和 agent 照同一套規則。專案內容見 `README.md`。

- **範圍以 `DECISIONS.md` 為準**。要做裡面沒有的事、或改掉裡面的決定，先在 PR 裡改 `DECISIONS.md` 並寫理由。這份研究刻意收斂，多做的分析也要有人寫進報告、回答質疑。
- **PR**：開分支、開 PR，然後停下來給你的使用者看，由人決定要不要進 `main`。只有錯字、壞連結這種不改意思的修正可以直接進 `main`。
- **保持 `main` 乾淨**：agent 會照著看到的寫法做，權宜之計會擴散。不放一次性腳本，不寫死路徑、email 或 API key；工作從 repo 的 clone 執行。
- **資料不進 git**：放 Google Drive，本地 `data/` 與 Drive 結構一致。
- **花錢或跑很久的工作**（LLM 分類、大量 SEC 抓取）：先跑小樣本，附上成本或時間給人看，再跑全量。
- **任務**：在 GitHub 的 roadmap issue；開始做某項時開成 sub-issue，PR 用 `Closes #N` 關掉。issue 裡的討論是參考，不是規範。
- 文件用繁體中文，程式碼與識別字用英文。`codebook/` 例外，以英文為準：它同時是 LLM 的指令，年報原文也是英文。
