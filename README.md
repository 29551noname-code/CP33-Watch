# CP33 Watch

**[下载 Windows 单文件版](https://github.com/29551noname-code/CP33-Watch/releases/latest/download/CP33Watch-Windows-x64.exe)**　·　[备用 ZIP](https://github.com/29551noname-code/CP33-Watch/releases/latest/download/CP33Watch-Windows-x64.zip)　·　[全部文件和校验值](https://github.com/29551noname-code/CP33-Watch/releases/latest)　·　[首次使用](#第一次使用)　·　[Mac 使用攻略](#mac-guide)

上海 CP33，国家会展中心。监测 **2026 年 12 月 26 日和 27 日的 108 元普通票**。小芒可以自动选一天、核对预选人并尝试提交一张待付款订单。都有票时优先 26 日。付款由本人完成。其他平台只提醒。

**第一次用 GitHub？** 点上方“下载 Windows 单文件版”，双击下载好的 **CP33Watch-Windows-x64.exe**。下载公开文件无需注册。绿色 Code 菜单里的 Download ZIP 是源代码。使用旧版的朋友，请先停止旧版，核对小芒订单，再打开新版。保留本机数据和提交记录。

**[看中文视频，跟着安装和设置（2 分 14 秒）](https://github.com/29551noname-code/CP33-Watch/releases/download/v1.0.1/CP33Watch-Setup-zh-CN.mp4)**　·　[另存中文字幕](https://github.com/29551noname-code/CP33-Watch/releases/download/v1.0.1/CP33Watch-Setup-zh-CN.srt)　·　[反馈问题](https://github.com/29551noname-code/CP33-Watch/issues/new?template=bug.yml)

视频带中文合成旁白和字幕，点击后可下载播放。00:07 下载，00:30 自检，00:44 选模式，00:59 登录小芒，01:15 核对观演人，01:38 试听提醒，02:04 反馈问题。画面使用模拟数据，真实库存和订单请以平台为准。

<details>
<summary><strong>在这里看无声动图，跟着橙色箭头点</strong></summary>

![从下载、检查浏览器到设置提醒和反馈问题的逐步操作演示](docs/setup-preview.gif)

</details>

Windows 版下载后双击即可。无需安装 Codex、ChatGPT、Python、Node.js 或浏览器插件，无需 API 密钥。请准备一台联网的 64 位 Windows 电脑和桌面版 Edge 或 Chrome。程序使用独立浏览器窗口，日常浏览器里的登录不会自动带过来。

**自检通过只能说明本机跑通了模拟流程。** 小芒能否接单还取决于实时库存、登录状态和页面验证。程序不会自动付款。请遵守平台购票规则。

## 界面预览

实时面板上方显示小芒购票进度，下方列出各平台的票务状态和上次成功读取时间。**截图使用模拟数据**，实际余票和订单请以官方页面为准。点击图片可放大。

![实时余票监测面板，显示小芒购票进度、两天的票档状态和各平台更新时间](docs/screenshots/dashboard.png)

<details>
<summary><strong>展开查看 Windows 控制台和待付款界面</strong></summary>

在控制台点“打开实时面板”查看各平台状态。要改用手机或其他平台购票，先点“停止监测”，再核对小芒订单。

![Windows 控制台，显示小芒已就绪、打开实时面板和停止监测按钮](docs/screenshots/console.png)

下图模拟小芒订单列表已显示 **27 日普通票 1 张待付款**。程序切换为“只查单”，暂停其他渠道。点黄色提示栏里的“查看小芒订单”，核对后自行付款。

![模拟待付款界面，显示已选 27 日、合计 108 元，程序只查单并保留查看小芒订单入口](docs/screenshots/pending.png)

</details>

## 第一次使用

<details>
<summary><strong>展开四步向导截图，按图找到对应按钮</strong></summary>

| 1　选择浏览器，开始本机自检 | 2　登录小芒，检查订单 |
| :---: | :---: |
| ![向导第一步，选择浏览器后开始本机自检，也可以直接开始监测](docs/screenshots/start.png) | ![向导第二步，在专用浏览器登录后回到向导检查订单](docs/screenshots/login.png) |
| **3　保存一位观演人，重新核验** | **4　确认日期和金额，启用自动提交** |
| ![向导第三步，打开小芒预选页，保存一位观演人后重新核验](docs/screenshots/viewer.png) | ![向导第四步，确认两天共一张、合计 108 元后启用小芒自动提交](docs/screenshots/ready.png) |

</details>

1. **双击 EXE，点“开始本机自检”。** 自检会在临时浏览器中模拟两种库存，检查选票、提交、待付款和提醒。只想看票时可以直接选“只看余票，直接开始监测”。如果下载了 ZIP，先右键选“全部解压”，保留整个文件夹，双击里面的 **CP33Watch.exe**。
2. **点“继续设置小芒购票”。** 在向导中打开小芒订单页，自己完成登录。看到“全部”订单后回到向导，点“已登录，检查订单”。程序只有在全部订单明确为空时才允许新提交。有其他历史订单也会暂停。
3. **核对唯一预选观演人。** 按提示打开预选页，在小芒里保存一位观演人，回到向导复查。商品下架或预选尚未开放时，保留窗口等待。通过核验的步骤会自动跳过。
4. **看清日期、数量和金额，点“确认并启用小芒自动提交”。** 确认框里选“是”，检查控制台是否显示“小芒已就绪”。浏览器切回“CP33 · 实时余票监测”，可以最小化两个窗口。把商品页或订单页留在前台会暂停该页的自动操作。

### 听到提示音后做什么

| 你听到的声音 | 触发条件 | 接下来怎么做 |
| --- | --- | --- |
| 叮一声 | 出现目标日期、票档的可买提醒 | 看弹窗上的平台和日期。此时还不能认定锁票成功 |
| 连响两声 | 小芒订单列表已核实日期、108 元、1 张及待付款状态 | 立即点“查看小芒订单”，核实观演人、日期和付款倒计时，自己付款 |
| 保持安静 | 备货、开售预告、售罄、页面变化、登录或验证提示 | 看面板的“上次成功”和提示文字，必要时在官方页面处理 |

自动提交时可能直接收到待付款提醒。仅看到收银台或点过提交都不能证明锁票成功。请保持系统声音开启，检查音量合成器和耳机输出。自检会静默检查声音数据，想试听请播放上方视频的 01:38 和 01:48。

## 运行和排查

- 保持电脑唤醒、联网。使用“打开实时面板”查看更新时间和各平台上次结果。正文显示“备货中”“未开售”“待复核”或普通购买按钮时不会弹窗。遇到登录、验证码、限流或页面变化，先看控制台和面板。程序不会代解验证。
- 面板上的进程时间还在走，某个平台的“上次成功”却停住时，请按该平台的上次成功时间判断。小芒在正常监测中超过 90 秒没读到新商品页，面板会提示库存未知。检查专用浏览器有无提示，处理后切回面板。
- 小芒的固定“实名制观演”说明会挡住按钮。仅启用自动提交且预选人、空订单通过核验时，程序会对完全匹配的说明点一次“知道了”。内容变化、验证、选择条款等都留给本人处理。只监测时若遇到该说明，请手动查看。
- 默认在北京时间 **2026 年 12 月 25 日 23:59:59** 后停止本场监测。退出主程序、重启或关闭专用浏览器会中断运行。没有开机启动项。重新双击可启动，已有监测时会显示控制台。
- 每台电脑的同一个 Windows 用户只能运行一个任务。两天共用一次提交机会。程序在最后一次点击前写入提交标记。网络超时、结果不明或重启后只查单。不要删除标记后再试。不同电脑和账号之间无法防重。若想换平台、换设备或手动下单，请先点“停止监测”，再核实小芒订单。
- 小芒目标间隔为 1 秒，B 站会员购为 0.89 秒，白天和夜间相同。每个平台等上次读取结束再继续，页面加载、缓存和平台限制都会拉长实际间隔。小芒的同一个页面核对两天，不并发提交两笔订单。
- 浏览器找不到时，按向导从官网下载桌面版。自检失败可切换浏览器。若单位电脑禁用专用浏览器连接，请联系管理员。发行文件没有购买代码签名证书。只从本仓库的 Releases 下载并核对 SHA256SUMS.txt，若系统拦截，先查明原因，不要关闭系统保护。
- Windows 11 x64 上已用 Edge 和 Chrome 验证。Windows 10 x64 为兼容目标，未实机验证。未测试 Windows ARM、32 位系统和精简版系统。商品页面和登录状态随时可能变化，自检通过不保证平台接受真实订单。

## 支持哪些平台

| 平台 | Windows 程序读取的内容 | 用户需要做什么 |
| --- | --- | --- |
| [小芒](https://m.ecom.mgtv.com/good-detail/279514) | 商品状态、可选日期。启用后核对预选与订单，满足条件时提交一次 | 登录、实名预选、处理验证和付款 |
| [B 站会员购](https://show.bilibili.com/platform/detail.html?id=1008877) | 26、27 日对应普通票档的公开状态 | 看到提醒后到 App 复核 |
| [CPP 票页](https://cp.allcpp.cn/ticket/detail?event=7454) 与 [官方公告](https://www.allcpp.cn/allcpp/event/event.do?event=7454) | 票页和公告分别检查。公告不会触发有票提醒 | 票页可能要求登录。若提示只支持手机，请到 CPP 手机应用操作 |
| [奇谷米](https://web.qigumi.com/share/goodsDetails?goods_id=300083295) | 分享页和可见的分日票档 | 只有“立即购买”时，进 App 核对余票 |
| [携程](https://m.ctrip.com/webapp/trip-events/detail/v2/159309042) | 活动入口和可见的分日票档 | 网页只给 App 入口时，在 App 中复核 |

## 本机数据

控制台的“打开数据目录”指向 **%LOCALAPPDATA%\CP33Watch**。浏览器配置中可能含登录态，请勿打包分享。程序只用当次会话的比较值核对预选人和订单页，不把姓名、证件号和验证码写进状态文件。面板只监听本机，默认地址为 http://127.0.0.1:17333/ ，端口占用时自动换端口。请勿转发本机浏览器端口。

- **status.json** 和 **events.log** 用于本机排查。**self-test-edge.json** 和 **self-test-chrome.json** 是模拟自检结果。
- **order-attempt.lock** 记录已尝试的日期。保留它，先在小芒官方订单页核实结果。
- 给别人使用时只转发上方发布链接。不要发送任何本机数据、浏览器配置、手机号、证件、二维码或验证码。

## 怎么反馈问题

在 Windows 控制台点“反馈问题”，或打开 [GitHub 问题表单](https://github.com/29551noname-code/CP33-Watch/issues/new?template=bug.yml)。可以先查 [已有问题](https://github.com/29551noname-code/CP33-Watch/issues)。提交反馈需要登录 GitHub。写清程序版本、Windows 版本、浏览器、操作步骤和提示文字，方便复现。

**反馈公开可见。** 程序不会自动上传日志。截图先遮住姓名、手机号、证件、二维码、订单号和登录信息。已经点过提交时请先查官方订单，避免重复下单。

## 源码和复现

Windows 下用 64 位 Python 3.13，安装时保留 Tcl/Tk。在项目根目录打开 PowerShell。只想用程序可跳过本节。

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
$env:PYTHONPATH = (Resolve-Path .\src).Path
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
.\.venv\Scripts\python.exe -B tests\stock_check.py edge
.\.venv\Scripts\python.exe -B tests\stock_check.py chrome
.\.venv\Scripts\python.exe -B src\main.py --self-test --browser edge
.\.venv\Scripts\python.exe -B src\main.py
~~~

运行 **.\scripts\build.ps1** 生成 dist 下的单文件版和目录版。再次构建请用参数 **-Output .\dist-new** 指向新目录。构建脚本执行单元测试和两个程序的隐藏界面检查。更多说明见 [验证记录](VERIFICATION.md) 和 [第三方组件](THIRD_PARTY.md)。项目采用 [MIT 许可](LICENSE)。

命令行支持 **--read-only --background** 只读运行，**--stop** 停止，**--self-test** 只做本机模拟。熟悉流程后才使用 **--submit-unpaid --background**，该组合等同于直接授权一次小芒待付款提交，会跳过图形向导。可追加 **--browser edge** 或 **--browser chrome** 选浏览器。

<a id="mac-guide"></a>
## Mac 攻略 · 用 ChatGPT 的 Skydive 辅助查回流票

Mac 用户可以在官方 App 内用 Skydive 协助查看回流票和操作界面。Windows 的 EXE 无法在 macOS 上直接运行。下面是另一种需要 ChatGPT 的操作方法，本项目没有在 Mac 真机跑通 CP33 下单。请在场监督，保留本人接手的时间。

1. 确认系统为 **macOS 26 或更高版本**，账号具备 Skydive 使用权限。打开 [ChatGPT 桌面版](https://chatgpt.com/download/)，在左侧栏底部头像旁选 **Skydive**。找不到时先检查账号、工作区和应用更新。套餐、用量和地区条件见 [OpenAI 的 Skydive 说明](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)。
2. 按向导允许屏幕录制。需要它点击、输入时，再在“辅助功能”或“设备控制与数据访问”中启用 Skydive。可直接打字，不需要打开麦克风。结束后可在“系统设置 → 隐私与安全性”更改权限。
3. 从下表挑**一个**平台，先自行登录并预选一位观演人。打开 CP33 详情页。若 Windows 已启用自动提交，先停止并查单。正式开票前先让 Skydive 读一次页面，确认日期和总价正确。
4. 可以把下面两段依次发给 Skydive。只在第一段核对无误且你愿意下单时使用第二段。需要接手时点 **Stop**，在官方订单页查看结果并亲自付款。Skydive 有用量限制，不能保证一直在后台检查。

**先核对，不下单**

> 查看我当前打开的官方购票 App。请找上海国家会展中心 CP33，2026 年 12 月 26 日或 27 日的 108 元普通票。分别告诉我两天是否明确可买、能否看到预选状态、有没有待付款订单。只看，不点购买或提交，不复述姓名和证件信息。

**希望协助购票时**

> 在当前小芒窗口继续检查这两天的回流票。任一天有票就选那一天，两天都有优先 26 日。只用我已核对的唯一预选观演人，两天总共 1 张，合计必须为 108 元。只有确认无已有订单、日期和票种完全匹配时才可点一次“提交订单”。遇到平台要求本人确认、验证、金额不符或信息不清时立即停下叫我。提交后查订单，看到待付款就提醒我，结果不明也不要重试。绝不能点击支付或开通免密。

### Mac 上可尝试管理票务的 App

下表依据中国区 App Store 的“兼容性”栏。系统版本是各 App 自身的安装要求，使用 Skydive 还需要 macOS 26 或更高版本。能安装的 App 仍可能限制购票、实名验证或第三方辅助操作。能否使用请在本机逐项确认。

| 平台与商店链接 | Mac 安装条件 | 建议先让 Skydive 核对的内容 |
| --- | --- | --- |
| [小芒](https://apps.apple.com/cn/app/小芒/id1540247980) | Apple M1 或更新芯片，macOS 11+。商店标注未针对 macOS 验证 | 官方商品、预选状态、场次和待付款订单 |
| [哔哩哔哩](https://apps.apple.com/cn/app/哔哩哔哩-弹幕番剧直播高清视频/id736536022) | Apple M1 或更新芯片，macOS 12+ | 会员购入口、普通票分日状态 |
| [奇谷米](https://apps.apple.com/cn/app/奇谷米-一站式吃谷圣地/id6479290385) | Apple M1 或更新芯片，macOS 12+ | 活动商品、可选日期与票价 |
| [携程旅行](https://apps.apple.com/cn/app/携程旅行-订酒店机票火车票/id379395415) | Apple M1 或更新芯片，macOS 12+ | 演出详情、可售场次与订单状态 |
| [CPP 无差别同人](https://apps.apple.com/cn/app/id982817844) | 中国区兼容性列表未列 Mac | Mac 可查看公告。CP33 购票页要求使用 CPP 手机应用 |
