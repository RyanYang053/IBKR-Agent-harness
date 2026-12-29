<h1 align="center">IBKR Agent Harness</h1>

<p align="center">
  <b>给你的 AI 助手金融工具，而不是券商账户密码。</b><br>
  盈透证券（IBKR）持仓的收益、风险、税务和交易检查，全部在你自己的电脑上计算。
</p>

<p align="center">
  <a href="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml"><img src="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776ab" alt="Python 3.11 及以上">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT"></a>
  <img src="https://img.shields.io/badge/places%20orders-never-27845d" alt="从不下单">
</p>

<p align="center">
  <a href="#先试试">先试试</a> ·
  <a href="#接入-claude-或其他-ai-客户端">接入 Claude</a> ·
  <a href="#用你自己的账户">用自己的账户</a> ·
  <a href="docs/METHODS.md">计算方法（英文）</a> ·
  <a href="docs/FAQ.md">常见问题（英文）</a> ·
  <a href="README.md">English</a>
</p>

<img src="docs/assets/dashboard.webp" alt="合成演示组合的仪表盘：净值、相对 QQQ 的收益、超出的上限和持仓">

问聊天机器人你的组合表现如何，它可能把你存进去的钱算成利润，忘掉你的另一个账户，还答得很自信。这个项目把工作分开：经过测试的 Python 代码根据 IBKR 报表做计算；AI 客户端只拿到范围很窄的只读工具来查看结果；决定由你来做。

## 先试试

演示用的是虚构组合：两个账户、一年历史。不需要 IBKR 账户，也不需要任何密钥。用 [uv](https://docs.astral.sh/uv/)：

```bash
uvx --from git+https://github.com/RyanYang053/IBKR-Agent-harness ibkr-agent demo --dashboard
```

或者用 pip：

```bash
pip install git+https://github.com/RyanYang053/IBKR-Agent-harness
ibkr-agent demo --dashboard
```

喜欢终端的话，每个命令都可以加 `--demo`：

<img src="docs/assets/terminal.webp" width="760" alt="ibkr-agent policy 和 ibkr-agent acb 在演示组合上的输出">

## 它能回答什么

| 你的问题 | 命令 |
| --- | --- |
| 不算存进去的钱，我到底赚了多少？ | `ibkr-agent performance` |
| 风险主要来自哪只股票？ | `ibkr-agent factor-risk` |
| 我有没有超出自己定的上限？ | `ibkr-agent policy` |
| 哪些收益要交税，哪些亏损不能抵扣？🇨🇦 | `ibkr-agent acb` |
| 我的交易有没有帮助，还是不动更好？ | `ibkr-agent attribution` |
| 现在的股价已经假设了多高的增长？ | 在仪表盘里看，或者问你的 AI |
| 这个备兑看涨期权划算吗？ | `ibkr-agent options covered_call 100 105 30` |
| 新的 10-K 里风险因素改了什么？ | `ibkr-agent filing-delta MSFT --sync` |

[全部命令](docs/CLI.md)。输出接管道时是 JSON，方便写脚本。

## 接入 Claude 或其他 AI 客户端

```bash
ibkr-agent mcp install claude-desktop     # 或 claude-code、cursor、windsurf
```

它会把服务加进客户端的设置，其他内容保持不变。加上 `--demo` 就是用虚构组合试用。然后可以这样问：

- 给我今天的简报。
- 我想买 5000 的 MSFT，先说说反对的理由。
- 我今年哪些亏损属于 superficial loss，为什么？
- 我最近的交易，和什么都不做相比，是多赚了还是亏了？

在 Claude Code 里也可以作为插件安装：

```text
/plugin install ibkr-agent-harness --marketplace RyanYang053/IBKR-Agent-harness
```

默认只给客户端 [20 个工具](docs/MCP_TOOLS.md)，约 2800 token。`--toolset full` 再加 35 个。`--public-only` 只保留公开市场研究工具，适合不该看到你账户的云端模型。

AI 想提议一笔交易时，只能提交上来。你会看到反对它的理由，然后自己决定：

<img src="docs/assets/approval.webp" width="760" alt="一笔等待审批的提案，以及它会突破的上限">

## 用你自己的账户

1. 在 IBKR 客户端门户里新建一个 Activity Flex Query，下载 XML。[要勾选哪些选项](docs/FLEX_SETUP.md)，大约五分钟。
2. 导入。账户、币种和税务类型会自动填好：

```bash
ibkr-agent init --statement flex.xml
ibkr-agent market-sync       # 价格历史，风险工具需要
ibkr-agent dashboard
```

3. 你的上限写在配置旁边的 `investment_policy.json` 里，改成你自己的。
4. 哪里不对劲，运行 `ibkr-agent doctor`，它会说明缺什么、怎么补。

## 分享成绩，不暴露金额

`ibkr-agent tearsheet --hide-amounts` 生成一个只有百分比的 HTML 文件。没有跟踪代码，也不从网上加载任何东西。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/tearsheet-dark.webp">
  <img src="docs/assets/tearsheet-light.webp" width="640" alt="一页报告：相对 QQQ 的增长、回撤和月度收益">
</picture>

## 和其他方案比较

| | 本项目 | [IBKR 官方 Claude 连接器](https://claude.com/connectors/interactive-brokers) |
| --- | --- | --- |
| 数据 | 你多年的报表 | 实时账户和报价 |
| 剔除入金的收益、按持仓拆分风险 | ✓ | 未列出 |
| 加拿大 ACB 和 superficial loss | ✓ | 未列出 |
| 按你自己的上限检查交易想法 | ✓ | 未列出 |
| 能否向券商发送内容 | 从不 | 草稿，由你在 IBKR 批准 |
| 离线可用，不用 AI 也能用 | ✓ | 不能 |

要看实时价格或开交易单，官方连接器更合适。两者可以一起用。

## 隐私与安全

- **没有下单代码。** 一旦出现下单方法，测试就会失败。
- **数据存在你电脑上的 SQLite 文件里。** 只有你运行的命令和你设置的数据源会联网。
- **模型能看到什么由你决定。** 云端模型会读到你接入的工具返回的结果，包括金额。不想这样，就用 `--public-only` 或本地模型。
- **模型不能批准任何事。** 根本没有这个工具。
- **财报和网页里的文字都标记为不可信**，无法触发写入。
- **缺数据就停下。** 你会看到“这笔交易没有 USD/CAD 汇率”，而不是一个猜的数字。

## 数字可信吗？

可以自己核对。[METHODS.md](docs/METHODS.md) 说明了每个数字怎么算、没算什么。240 多个测试把代码结果与教科书数值、Excel 的 XIRR、NYSE 公布的休市日历、留存的 SEC 文件以及测试里写明过程的手工计算逐一比对，在 Linux、macOS 和 Windows 上运行，覆盖支持范围内最旧和最新的依赖版本。

没有自动测试的部分：真实的 TWS 会话、IBKR 的 Flex 下载服务和行情数据源，因为它们需要真实凭证。税务数字是供你核对的草稿，不能直接拿去报税。

## 接下来

- 发布到 PyPI
- 更多国家的税务模块（[加拿大模块](personal_agent/tax.py)很小，适合当模板）
- 更多真实报表形态：债券、期货、多币种现金

最有帮助的贡献，是一小段会让导入出错的虚构报表。见 [CONTRIBUTING.md](CONTRIBUTING.md)。如果它帮你省下了一个晚上的表格时间，点个 star 能让更多 IBKR 用户找到它。

---

仅供信息和学习用途，不构成投资、税务或法律建议。与 Interactive Brokers 无关联，也未获其认可。[MIT 许可](LICENSE)。
