公网演示　http://43.138.219.33/
2026 年 12 月 29 日部署时五个页面均通过公网验证。页面回放历史样本，不执行实时采集或在线推理。

# GamePulse 源码与部署

## 本地复现
建议 Windows、Python 3.12。在解压后的源码目录打开 PowerShell。直接打开 GamePulse_Guest.html 可回放历史样本，GamePulse_Cases.html 可进行审核演练。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py demo
.\.venv\Scripts\python.exe -m unittest discover -q
~~~

demo 在 demo.db 中运行合成数据和规则基线，可看到话题和草稿。历史评测见提交包中的报告，合成测试不复现历史指标。若安装了 Node.js，可执行 node test_cases.cjs、node test_backloggd.cjs、node check_ui.cjs --guest。

## 本机数据库与工作台
启动 Docker Desktop，再运行 .\.venv\Scripts\python.exe start_db.py。PostgreSQL 16 和 pgvector 仅绑定到 127.0.0.1:55432，保管好生成的 .env.gamepulse。双击 GamePulse.cmd 打开 http://127.0.0.1:8786 。新库没有历史样本，需另备获准导入的数据。SQLite 采集库与工作台的 PostgreSQL 独立。BGE-M3 语义分析另需模型权重。Windows 下可用 .\.venv\Scripts\python.exe deepseek_key.py setup 保存个人密钥，仅在获准发送材料且接受计费时启用真实生成。静态演示不需要这些步骤。

## 增量采集
以下步骤需要网络与数据源授权。请在虚拟环境内执行，或把 python 换为 .\.venv\Scripts\python.exe 。用 Ctrl+C 停止轮询。

**独立采集库**　更新机制见 README.md。为保护原有历史库，用 python main.py worker --db evidence.db 运行独立采集，默认每半小时检查一次。至少两轮后用 python sync_audit.py evidence.db 输出各渠道状态。实际是否有新帖取决于来源。审计报告在 exports/sync_audit.json。省略参数时只读检查本机 PostgreSQL。只有连续记录中后续成功批次首次入库、发布时间在前次成功截止至本次截止之间的帖子才计 fresh，编辑通道、重复和历史补录不算新增。旧批次没记录细分数据时标为未知。审计证明曾有新增，不代表持续服务可用率。

Backloggd 采用人工导入的补充样本，不参与实时轮询。静态页面不会随后台更新。提交包根目录 LAN 提供单独的局域网启动器，Web 目录提供五个静态文件。请勿把源码或数据库放到静态站点。

## 公网部署
腾讯云 Linux 主机由 systemd 管理 gamepulse-static.service，Python 标准库仅提供五个静态页面。迁移时可直接将完整交付包的 Web 目录作为静态站点根目录。首页为 index.html。只部署此目录。
