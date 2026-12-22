# 第三方组件

CP33 Watch 的项目代码使用 [MIT 许可](LICENSE)。外部组件沿用各自许可。浏览器由使用者自行安装。

| 组件 | 用途 | 项目与许可 |
| --- | --- | --- |
| CPython 3.13 与标准库 | 程序运行、SQLite、网络、桌面界面 | [Python](https://www.python.org/)，随包附 Python.txt 和 Tk 的许可 |
| Tcl/Tk 8.6 | 控制台、向导和提醒 | [Tcl/Tk](https://www.tcl.tk/)，随包附 tk8.6.txt |
| websocket-client 1.8.0 | 连接本机专用浏览器 | [项目](https://github.com/websocket-client/websocket-client)，随包附 Apache 2.0 许可 |
| OpenSSL 3 | CPython 自带的连接和摘要库 | [OpenSSL](https://github.com/openssl/openssl/blob/openssl-3.0.15/LICENSE.txt)，Apache 2.0，Copyright 1998–2024 The OpenSSL Project Authors |
| PyInstaller 6.11.0 与 pyinstaller-hooks-contrib 2024.9 | 生成 Windows 程序 | [PyInstaller](https://github.com/pyinstaller/pyinstaller)，[社区 hooks](https://github.com/pyinstaller/pyinstaller-hooks-contrib)，随包附原许可与例外条款 |

控制台的“开源许可”可打开随包文件。构建脚本从构建环境复制许可。Windows 发行包还带有 Python 所需的 Microsoft 运行库和 SQLite、libffi、zlib 等组件。项目未打包浏览器、售票 App、ChatGPT 或任何用户的浏览器配置。
