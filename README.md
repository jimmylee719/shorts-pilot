# shorts-pilot

在自己的 Mac 上自動經營 YouTube Shorts（主力）＋ Instagram Reels（附屬）的開源系統。從企劃、腳本、生圖、配音、配樂、剪接、字幕到發佈都會做，發佈前一定先傳到 Telegram 讓你按「發佈」。

> 開發中（P1：YouTube 上傳）。
> - **安裝與設定：** 從零開始照做，見 [docs/安裝與設定教學.md](docs/安裝與設定教學.md)。
> - **設計：** 見 [docs/設計方案.md](docs/設計方案.md)。

## 特色

- **本機優先、免費為主**：AI 影音生成用 [local-aI-generated](https://github.com/jimmylee719/local-aI-generated)（MIT，Apple 晶片 16GB 就能跑，只用 Apache-2.0／MIT 模型）。不夠用時才用有每日免費額度的雲端服務，而且只用條款查證過、可以商用的。
- **流程寫死，AI 只填空**：每一步都是固定格式的 JSON。換哪個模型當大腦（Claude Code、免費雲端模型、本機 Ollama）都不會打亂流程。
- **官方 API 發佈**：YouTube Data API v3、Instagram API（Instagram 登入，不用 Facebook 粉專）。不用非官方 API，不會被封帳號。
- **你按最後一下**：預覽、按鈕、發佈結果都由專用的 Telegram 審核 bot 傳給你。全自動模式要你自己打開。
- **版權可稽核**：每個素材都記下模型、授權、來源（`provenance.json`），不在授權白名單內的素材直接拒用。
- **自我更新**：每天同步社群經營技能、每週重查免費額度與授權條款，有變動早上通知你。

## 需求

- Apple 晶片 Mac、16GB 記憶體以上、macOS 26 以上
- 已安裝 [local-aI-generated](https://github.com/jimmylee719/local-aI-generated)（AI 工作室）
- Homebrew、`uv`、`ffmpeg-full`
- 選用：Claude Code（當大腦，品質最好）、OpenClaw（用 Telegram 遙控）

## 授權

MIT。用到的第三方程式與模型各有授權，見 [resources/registry.yaml](resources/registry.yaml)。

---

**English:** shorts-pilot is an open-source, local-first pipeline that plans, produces and publishes YouTube Shorts and Instagram Reels from a 16GB Apple Silicon Mac, using only commercially-usable open models and free-tier services, with a Telegram approval step before anything goes public.
