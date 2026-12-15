<p align="center"><img src="docs/assets/banner.svg" width="100%" alt="IBKR Agent Harness"></p>

<h1 align="center">IBKR Agent Harness</h1>

<p align="center">
  <b>给你的 AI 助手金融工具，而不是券商账户密码。</b><br>
  面向 Interactive Brokers 的本地优先、只读研究工具：精确的账本计算、估值与风险工具、60+ 个 MCP 工具，以及关键操作的人工审批。
</p>

<p align="center">
  <a href="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml"><img src="https://github.com/RyanYang053/IBKR-Agent-harness/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/RyanYang053/IBKR-Agent-harness/releases/latest"><img src="https://img.shields.io/github/v/release/RyanYang053/IBKR-Agent-harness?sort=semver" alt="Latest release"></a>
  <a href="https://ryanyang053.github.io/IBKR-Agent-harness/"><img src="https://img.shields.io/badge/live%20demo-open-0969da" alt="Live demo"></a>
  <img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776ab" alt="Python">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT"></a>
  <img src="https://img.shields.io/badge/orders%20placed-never-27845d" alt="只读，不下单">
</p>

<p align="center"><a href="README.md">English</a> · <a href="docs/CLI.md">命令参考</a> · <a href="docs/MCP_TOOLS.md">MCP 工具目录</a> · <a href="FAQ.md">常见问题</a></p>

> **在线演示：** [https://ryanyang053.github.io/IBKR-Agent-harness/](https://ryanyang053.github.io/IBKR-Agent-harness/)。由真实计算引擎在合成数据上生成的静态页面（`scripts/build_pages_site.py`），无需账户、API Key 或服务器。

---

大模型擅长读财报、讨论投资逻辑，但不擅长对账、匹配出入金、给期权定价，也记不住你给自己定的仓位上限。更不该把券商密码交给它。本项目把工作拆开：

- **计算交给确定性代码**：持仓、净值、时间加权与资金加权收益、加拿大 ACB、VaR、因子风险、DCF、Black-Scholes，金额部分使用 `Decimal`，并用教科书参考值做测试。
- **AI 只拿到窄口径工具**：每个领域是独立的 MCP 服务；`--public-only` 模式会隐藏所有私有账本工具，云端模型只能看到公开研究数据。
- **决定权在你**：代码中没有任何下单逻辑；提案进入可断点恢复的工作流，等你执行 `approve` 才继续。

## 60 秒体验

无需 IBKR 账户、API Key 或网络。演示会生成一个合成的双账户组合（应税账户 + TFSA，加元计价，五只美股/ETF）并打开仪表盘。

```bash
git clone https://github.com/RyanYang053/IBKR-Agent-harness.git
cd IBKR-Agent-harness
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install -e .
ibkr-agent demo --dashboard
```

只想用命令行：先运行 `ibkr-agent demo`，再按输出提示尝试 `performance`、`policy`、`factor-risk`、`options covered_call 100 105 30`、`eval` 等命令。演示数据来自固定随机种子，不是真实行情或真实账户。

## 功能一览

| 领域 | 内容 | 命令 / MCP 工具 |
| --- | --- | --- |
| 账本 | 导入或同步 IBKR Flex XML，对账净值、持仓、交易、现金和公司行动 | `import-flex`、`sync-flex` |
| 收益 | 带出入金匹配的日度时间加权收益、XIRR、净值历史 | `performance` |
| 风险 | 回撤、历史 VaR、协方差风险、MCTR、Beta、相关性聚类、因子与汇率压力测试 | `factor-risk`、`get_risk` |
| 投资政策 | 把 IPS 写成代码：集中度、杠杆、现金、回撤预算；交易前检查 | `policy`、`evaluate_pre_trade_gate` |
| 估值 | Gordon、多阶段、反向 DCF；SEC 时点财务数据；10-K/10-Q 差异 | `value_dcf`、`pit-facts`、`filing-delta` |
| 期权 | Black-Scholes 价格、希腊值、隐含波动率与到期收益 | `options` |
| 加拿大税务 | 汇总 ACB 与已实现收益，TFSA 与应税账户分布 | `acb`、`get_tax_positions` |
| 工作流 | 可断点恢复、需要人工审批的多步流程 | `run-workflow`、`approve` |
| 仪表盘 | 基于同一份数据的 Streamlit 界面 | `dashboard` |
| 券商（只读） | 可选：从 TWS / IB Gateway 读取快照并与 Flex 对账 | `broker-live-sync` |

## 接入 Claude 或其他 MCP 客户端

```json
{
  "mcpServers": {
    "ibkr-investment": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "personal_agent.server", "investment"]
    },
    "ibkr-public-research": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "personal_agent.server", "investment", "--public-only"]
    }
  }
}
```

云端模型请使用 `--public-only`。它限制的是工具范围，无法保护你自己粘贴进对话的数据。

## 使用自己的 IBKR 数据

```bash
ibkr-agent init        # 生成配置文件并告诉你位置
ibkr-agent paths       # 查看当前使用的配置和数据目录
```

1. 在配置的 `finance.accounts` 中把 IBKR 账户号映射为别名，并设置 `finance.base_currency`。
2. 在 IBKR Client Portal 创建 XML 格式的 Activity Flex Query。
3. 运行 `ibkr-agent import-flex statement.xml`，或在环境变量中设置 `IBKR_FLEX_TOKEN` 和 `IBKR_FLEX_QUERY_ID`（见 [.env.example](.env.example)）后运行 `ibkr-agent sync-flex`。
4. 查看 `ibkr-agent portfolio`、`performance`、`policy`，或打开 `ibkr-agent dashboard`。

所有对账单、数据库和配置都保存在本机。

## 测试与验证

```bash
pip install -e '.[dev]'
pytest
ruff check .
python validation/release_gate.py --root .
```

单元测试用公开参考值校验金融计算（Hull 的 Black-Scholes 例题、看涨看跌平价、Excel XIRR 示例、手算的多阶段 DCF 和 ACB）。CI 在 Python 3.11 至 3.13 上运行，并在 Linux 和 Windows 上运行发布检查。实盘 TWS / IB Gateway、Flex Web Service 和外部数据源无法在 CI 中测试，请先用模拟账户验证。

## 相关项目

- [IBKR Portfolio Analyzer](https://github.com/RyanYang053/ibkr-portfolio-analyzer)
- [Atlas Investment OS](https://github.com/RyanYang053/50agent-invest-system)

这些仓库独立维护，并非已经完成端到端集成。

## 免责声明

仅供研究和教育用途，不构成投资、税务或法律建议，与 Interactive Brokers 无关联。税务数字为估算（例如 ACB 不会自动处理 superficial loss 调整）。采取行动前请自行核对。基于 [MIT 许可证](LICENSE) 发布。
