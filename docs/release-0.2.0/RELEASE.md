# v0.2.0 正式發行草案與核准後清單

**送驗中，尚未發布。** 目前可用[固定來源安裝](../GETTING-STARTED.zh-TW.md#install)或在原資料夾[更新](../WINDOWS-UPDATE.md)。候選二進位只保存在隔離環境。先完成本頁最下方的發版核對。經核准且最終檔案複驗後，僅將兩個註解之間的文字貼入 GitHub Release，標題用 **BotMenagerie v0.2.0**。

<!-- RELEASE-BODY-BEGIN -->

## BotMenagerie v0.2.0

**Windows 使用者請選 `BotMenagerie-0.2.0-Windows.zip` 和 `SHA256SUMS`。** 需另裝受安全維護的 Python 3.11 以上、py 啟動器和 venv。視窗需要 Tcl/Tk。安裝時會下載 pip 與執行相依。這是 Python 安裝包，不含獨立執行檔、現成帳號或憑證。

- 繁體中文與英文設定視窗、英文終端精靈及命令列共用 80 欄。可設定伺服器、頻道與角色，預覽 Prompt，先檢視備份差異再回復。桌面無法載入時，提示會給出可用的終端指令。
- 保留同一篇文章的連號段落和文末更正，避免將不同文章的短摘混合。公開 HTTPS 靜態取文預設關閉，無法讀取時會說明限制。不要將敏感資料交給外部服務。
- 以 Windows PowerShell 在存放下載檔的資料夾核對發行頁上的 SHA-256、`SHA256SUMS` 與 ZIP。數值不符就停。解壓到全新的 `MenaKit` 資料夾，開啟 `START-HERE.txt`。資料夾內含安裝入口，需從**另一個資料夾**執行。

```powershell
Get-FileHash -LiteralPath .\SHA256SUMS -Algorithm SHA256
Get-FileHash -LiteralPath .\BotMenagerie-0.2.0-Windows.zip -Algorithm SHA256
Get-Content -LiteralPath .\SHA256SUMS
```

**新裝**用空白資料夾。**更新或重裝**先停止原程序，私下備份設定、角色、所有備份及 SQLite 目錄，在原有 `.env` 的資料夾操作。不要重新初始化。將 MenaKit 和設定資料夾放在同一層後，依情況只執行下表的一行。

| 用途 / Mode | Windows PowerShell | 環境 / Environment |
| --- | --- | --- |
| 新裝 / First install | `py -3.12 -I -B ..\MenaKit\install.py new` | `.venv-0.2.0` |
| 更新 / Upgrade | `py -3.12 -I -B ..\MenaKit\install.py upgrade` | `.venv-0.2.0` |
| 另裝同版 / Reinstall beside the first copy | `py -3.12 -I -B ..\MenaKit\install.py reinstall` | `.venv-0.2.0-b` |

安裝完成後依提示執行 `.\.venv-0.2.0\Scripts\python.exe -m botmenagerie.setup_wizard gui`。沒有桌面時把 `gui` 改成 `tui`。儲存、關閉，用 `.\.venv-0.2.0\Scripts\botmenagerie.exe check` 檢查。第二份環境記得替換目錄名。確認只有一份服務會連線、帳戶授權、費用與頻道權限都正確，才把 `check` 換成 `run`。要切回時先停新版，從同一資料夾用原本環境檢查再啟動。保留最新用量，勿覆蓋資料庫。

**驗收邊界**　Windows 11 x64、PowerShell 5.1、Python 3.12 的隔離安裝、精靈與切換已有實測。離線 Discord SDK 與模擬回覆只驗證本機流程。供應商資格、計費、真實連線及其他平台依版本化驗收紀錄為準。JavaScript 才載入的本文或須登入的頁面可能取不到。若系統 Tk 載入失敗，請改用 TUI 並檢查 Tcl/Tk。

### English

**On Windows, choose `BotMenagerie-0.2.0-Windows.zip` and `SHA256SUMS`.** Install a maintained Python 3.11+ with the py launcher, venv and Tcl/Tk for the GUI. The installer fetches pip and runtime packages separately. Examples use 3.12. The bilingual desktop and English terminal share 80 settings, server policies, persona editing and backup review. Static HTTPS reading defaults off. One article keeps its numbered paragraphs and corrections. Separate items remain separate. Login walls and script-rendered text may be unavailable.

Verify the checksum file and ZIP against the release digests with the commands above before extracting into a new MenaKit folder. Read START-HERE.txt. Use just one row in the table from a sibling data folder. Start fresh in an empty folder or stop the old process, back up all state including SQLite, and upgrade from the original directory without reinitializing. Run the printed wizard command, save, close and run the matching console command with `check`. Review permissions and billing before connecting one instance. Stop the new process before switching back to the previous environment. Keep recent data.

Offline coverage includes Windows 11 x64, Windows PowerShell 5.1 and Python 3.12. Discord SDK and provider simulations cover local behavior. Consult the versioned evidence for live tests and platform gaps. Use `tui` if Tk is unavailable. Python users can instead install the wheel or build from the source distribution. The generated GitHub source archives have different checksums.

**其他資產 / Other assets**　`botmenagerie-0.2.0-py3-none-any.whl` · `botmenagerie-0.2.0.tar.gz` · `LICENSE` (MIT) · `NOTICE.txt`. See the repository README for the [繁中教學](https://github.com/HaruLerrz/BotMenagerie/blob/main/docs/GETTING-STARTED.zh-TW.md) and [English quickstart](https://github.com/HaruLerrz/BotMenagerie/blob/main/docs/QUICKSTART.en.md).

<!-- RELEASE-BODY-END -->

## 核准後才執行的發布計畫

- [ ] 監工先複驗 [測試證據、門檻與已知限制](README.md)，總監逐項裁定真人測試與正式支援範圍。取得獨立合併、標籤與發行授權。任何一步未核准即停在該步之前。
- [ ] 記下複驗的 Draft head、tree 與[固定程式來源](README.md#sources)。確認 Actions 預算及手動工作流未改。核准合併後，以最終合併 SHA 比對已驗收的 PR tree。若有額外差異先列檔、評估並補驗，避免把其他功能帶入版本。
- [ ] 比對固定程式來源與最終來源中的套件檔、測試、`pyproject.toml`、README、授權、建置腳本及清單。文件提交也會改 README，因而可能更動套件 metadata。本頁候選雜湊不能自動當作發行雜湊。從最終 SHA 另取乾淨 ZIP，獨立核對 Git tree、所有 blob 與清單，僅在隔離建置副本重定來源 SHA、ZIP 和清單雜湊，重建兩次並複驗實際發行檔。把最終來源、六項大小、SHA-256 含校驗檔自身雜湊附到發行本文。若與送驗檔不同，審查差異、重做受影響的安裝及回歸，再取得發行核准。
- [ ] 把現行文件及安裝來源調整到經複驗的發行版本，保留日期化候選紀錄。核對不可變程式提交、實際教學下載及發行輸入的關係。文件後續若再進入發行 tree，重做前一項。切勿讓封存檔聲稱自己的雜湊。
- [ ] 確認 `v0.2.0` 尚未存在，核准後才建立指向最終來源的標籤，讀回解析到的 commit 和 tree。若已有同名 tag 或 Release，先停止，不移動既有標籤、不替換附件。
- [ ] 以 **GitHub 正式 Release** 發布六個已核准檔案，`draft=false`、`prerelease=false`，核對 Latest、標籤、資產名稱、大小及公開可見性。不能把 GitHub 自動附加的 Source code ZIP 或 tarball 當成手動建置的同名資產。
- [ ] 不帶帳號或權杖逐檔重下載，先核對校驗檔自身雜湊，再比五個檔案及頁面清單。從下載的 Windows ZIP、wheel 與 sdist 乾淨安裝，驗版本、實際載入位置、`pip check`、初始化、精靈與回復。另從公開首頁逐一打開繁中、英文、升級及排錯連結。記下匿名取得、命令與退出碼。失敗即停止推廣並交回決策，不自行刪改既有發行。
