# Helious MCP 服务器

[English](README.md)

> 本文是英文版 [README.md](README.md) 的中文翻译，依据 2026-12-08 的英文版本。如两者有出入，以英文版为准。链接所指向的页面均为英文。

**为 AI 助手提供美国宏观数据、美国国债收益率和国债拍卖数据。**

Helious 运行一个远程 [Model Context Protocol](https://modelcontextprotocol.io) 服务器。将 Claude、ChatGPT、Grok、Cursor 或任何 MCP 客户端指向同一个地址，您的助手就能直接读取美国市场数据：美国国债收益率和曲线形态、对照预测值评分的经济数据发布、国债拍卖结果（中期和长期国债附带尾部利差，即 tail）、经济日历、美联储加息和降息概率，以及 Helious 新闻快讯（news wire）。

```
https://api.helious.io/mcp
```

- 一个地址，28 个工具
- 基于 streamable HTTP 的远程服务器，无需安装或更新
- 无需密钥即可开始使用
- 每个回答都以一句通俗的话开头，注明 Helious，并链接到该数字所在的页面

![Helious 10 年期美国国债拍卖页面：中标收益率、尾部利差、投标倍数和间接投标人](assets/helious-10-year-treasury-auction.jpg)

*`get_auctions` 返回的数字，与 Helious 在 [helious.io/auctions](https://helious.io/auctions) 上展示的一致。*

本仓库包含文档、客户端配置和示例提示词。服务器本身由 Helious 托管。完整参考文档见 [helious.io/developers/mcp-server](https://helious.io/developers/mcp-server/)。

## 目录

- [连接](#连接)
- [可以问什么](#可以问什么)
- [28 个工具](#28-个工具)
- [身份验证](#身份验证)
- [手动调用](#手动调用)
- [套餐与积分](#套餐与积分)
- [为什么选择这个服务器](#为什么选择这个服务器)
- [链接](#链接)

## 连接

所有应用使用的地址都相同。

### Claude

Helious 已收录在 Claude 连接器目录中。打开 [claude.ai/directory/helious](https://claude.ai/directory/helious)，点击 **Connect**，登录 Helious 或创建免费账户，然后点击 **Allow**。添加一次即可用于网页版、桌面应用和 Claude Code。

手动添加：**Customize > Connectors > 加号 > Add custom connector**，粘贴 `https://api.helious.io/mcp`，身份验证栏留空。

### ChatGPT

Helious 已收录在 ChatGPT 插件目录中。打开 Helious 的页面，点击 **Install plugin**，登录并点击 **Allow**。在对话中，提出一个提到 Helious 的问题，或从加号菜单中选择它。

### Claude Code

```bash
claude mcp add --transport http helious https://api.helious.io/mcp
```

加上 `--scope user` 可在所有项目中使用。

### Cursor

`.cursor/mcp.json`（[示例](examples/cursor-mcp.json)）

```json
{
  "mcpServers": {
    "helious": {
      "url": "https://api.helious.io/mcp"
    }
  }
}
```

### VS Code with Copilot

`.vscode/mcp.json`（[示例](examples/vscode-mcp.json)）。键名是 `servers`，不是 `mcpServers`，并且必须填写 `type`。

```json
{
  "servers": {
    "helious": {
      "type": "http",
      "url": "https://api.helious.io/mcp"
    }
  }
}
```

### Codex CLI

`~/.codex/config.toml`（[示例](examples/codex-config.toml)）

```toml
[mcp_servers.helious]
url = "https://api.helious.io/mcp"
```

### Gemini CLI

```bash
gemini mcp add --transport http --scope user helious https://api.helious.io/mcp
```

### Windsurf

`~/.codeium/windsurf/mcp_config.json`（[示例](examples/windsurf-mcp_config.json)）

```json
{
  "mcpServers": {
    "helious": {
      "serverUrl": "https://api.helious.io/mcp"
    }
  }
}
```

### Zed

`settings.json`（[示例](examples/zed-settings.json)）

```json
{
  "context_servers": {
    "helious": {
      "url": "https://api.helious.io/mcp"
    }
  }
}
```

### Cline

将传输方式设为 Streamable HTTP（[示例](examples/cline-mcp.json)）。如果省略 `type` 一行，Cline 会退回到较旧的 SSE 传输方式，而本服务器不响应该方式。

```json
{
  "mcpServers": {
    "helious": {
      "type": "streamableHttp",
      "url": "https://api.helious.io/mcp"
    }
  }
}
```

### JetBrains AI Assistant

**Settings > Tools > AI Assistant > Model Context Protocol (MCP) > Add**（[示例](examples/jetbrains-mcp.json)）。Junie 读取 `~/.junie/mcp/mcp.json`，内容相同。

```json
{
  "mcpServers": {
    "helious": {
      "url": "https://api.helious.io/mcp"
    }
  }
}
```

### 添加到 Grok

Grok 可以通过地址添加远程 MCP 服务器，无需安装。

1. 打开 [grok.com/connectors](https://grok.com/connectors)。
2. 选择 **New Connector**，然后选择 **Custom**。
3. 粘贴 `https://api.helious.io/mcp`。

哪些套餐可以添加自定义连接器由 Grok 决定，并且可能变化，请以您自己的账户为准。在 Grok Business 和 Enterprise 中，需要先由团队管理员设置该连接器。以上步骤依据 [Grok 的连接器文档](https://docs.grok.com/grok/connectors)。

### Perplexity

**Account settings > Connectors > Custom connector > Remote**。粘贴 `https://api.helious.io/mcp`，传输方式选 **Streamable HTTP**，身份验证选 **None**。哪些套餐可以添加连接器由 Perplexity 决定。

各客户端的分步说明：[helious.io/ai](https://helious.io/ai/)。

## 可以问什么

连接后，用日常语言提问即可。更多示例见 [examples/prompts.md](examples/prompts.md)（英文）。

- 今天美国国债收益率曲线有什么变化？
- 上一次 10 年期国债拍卖是强还是弱？请给出尾部利差和投标倍数。
- 与自身历史相比，CPI 有多高？
- 本周有哪些数据发布，预测值是多少？
- 美联储在下次会议上降息的概率是多少？
- 今天收益率为什么波动？

## 28 个工具

| 工具 | 回答什么 |
|---|---|
| `get_market_context` | 市场为何波动：一次调用返回跨资产看板及其背后的数据发布 |
| `get_rates_and_curve` | 美国国债收益率、2s10s 等利差，以及曲线形态和形态转换的时间 |
| `get_treasury_curve` | 一次调用返回整条国债曲线，从 3 个月期国库券到 30 年期国债，附每日收盘值 |
| `get_curve_history` | 过去的曲线形态变化：每次转换后新形态维持满五分钟的记录，以及最新一次转换，附时间和转换前的形态 |
| `get_yield_closes` | 每个交易日纽约时间 17:00 的官方国债收益率收盘值 |
| `get_auctions` | 国债拍卖结果：中标收益率、中期和长期国债相对于预发行（when-issued）收益率的尾部利差、投标倍数与该期限最近十二次拍卖均值的对比、买方构成，以及强、符合预期或弱的判定 |
| `get_treasury_issuance` | 财政部每月借款的总额和净额，按国库券、中期国债和长期国债划分，以及现金余额和再融资时间表 |
| `get_economic_calendar` | 数据发布及其预测值、前值和实际值、以标准差表示的预期差、美联储官员讲话和拍卖时间 |
| `list_series` | Helious 跟踪的所有美国经济数据序列及其 slug。不消耗积分 |
| `get_series` | 单个经济数据序列的详情：最新值、预测值、预期差和历史 |
| `get_inflation` | 同一坐标轴上的所有美国通胀指标：整体和核心 CPI 与 PCE、超级核心、截尾均值、中位数 |
| `get_jobs` | 同一坐标轴上的所有美国就业指标：分行业非农就业、ADP、失业金申领、JOLTS |
| `get_rate_odds` | 剩余每次 FOMC 会议上美联储降息或加息的概率，由联邦基金期货定价得出 |
| `get_rate_path` | 市场隐含的未来最长四年的利率路径：SOFR 和联邦基金期货合约序列 |
| `get_fed_roster` | FOMC 成员、今年的投票委员、其政策倾向以及即将进行的讲话 |
| `get_document_digests` | 完整文件的摘要：FOMC 会议纪要、美联储和欧洲央行讲话，以及卖方研究报告 |
| `get_squawk_sessions` | Helious 在过去一周转写的现场活动，例如美联储新闻发布会 |
| `get_feed` | Helious 信息流，最新的在前：已评分的数据发布、拍卖结果、看板更新和新闻快讯 |
| `get_fx_board` | 外汇动量：七种主要货币相对于一篮子货币的评分 |
| `get_vol_board` | VIX 和其他波动率指标及其一年百分位 |
| `get_implied_move` | 波动率指数当前定价的单日波动：各期限美债收益率的 MOVE 基点区间，SPY 的 VIX，QQQ 的 VXN |
| `get_correlations` | 30 至 120 天窗口的跨资产相关性矩阵（股票、债券、美元、黄金、石油） |
| `get_nasdaq100` | NASDAQ-100 成分股当日表现从好到差的排名 |
| `get_market_imbalance` | NYSE 开盘和收盘竞价中待买入或卖出的净金额，涵盖整个 NYSE 市场和数据源中的 S&P 500 成分股，并列出买入和卖出方向失衡金额最大的各十只股票。传入股票代码可查询单只在 NYSE 上市的股票 |
| `get_earnings` | 超大市值公司的财报日期和每股收益 |
| `get_hormuz_transits` | 每天通过霍尔木兹海峡的船只数量，分为油轮和货船 |
| `get_access_info` | 已连接账户可以读取什么、一次调用的费用以及本月剩余额度。不消耗积分 |
| `get_build_plan` | 针对给定目标：应依次调用的工具、各自返回的内容及费用。不消耗积分 |

随时可以通过 `tools/list` 请求从服务器获取最新列表。见[手动调用](#手动调用)。

## 身份验证

身份验证是可选的。

- **无凭据。** 每个工具都以真实的数据结构作答，提供 1 天历史，新闻延迟一小时。市场价格以说明代替数字。这是免费体验：每月 50 个回答，由您所在网络的所有人共用，每个对话 5 个回答。用完后服务器会要求登录，可使用免费账户继续。
- **API 密钥。** 在 [helious.io](https://helious.io) 创建免费账户，打开 **My account > API keys**，点击 **Create key**。以请求头发送：`Authorization: Bearer hel_...`
- **OAuth 2.1。** 支持 PKCE 和动态客户端注册。您的客户端会自行注册，您通过浏览器登录。如需从一开始就要求登录，请使用 `https://api.helious.io/mcp/account`。

账户和密钥由人创建，绝不由智能体创建。智能体可以阅读简短的设置指南：[helious.io/auth.md](https://helious.io/auth.md)。

## 手动调用

服务器通过 streamable HTTP 使用 JSON-RPC，因此用 `curl` 就可以试用。

列出工具：

```bash
curl -s -X POST https://api.helious.io/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

调用一个工具。`get_access_info` 不消耗积分：

```bash
curl -s -X POST https://api.helious.io/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"get_access_info","arguments":{}}}'
```

使用密钥时，加上 `-H "Authorization: Bearer hel_..."`。

查询上一次 10 年期国债拍卖：

```bash
curl -s -X POST https://api.helious.io/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_auctions","arguments":{"tenor":"10-year-note"}}}'
```

可查询的历史取决于您的套餐。无密钥时只有 1 天，因此多数日子返回的是一条说明，列出其他套餐可查询多久以前的历史。

## 套餐与积分

所有套餐使用相同的地址，并获得相同的回答结构，因此基于免费层的设置在升级后仍可继续使用。一次数据工具调用消耗 1 个积分。`get_access_info`、`list_series` 和 `get_build_plan` 不消耗积分。

| 套餐 | 价格 | 新闻和价格 | 历史 | 每月积分 |
|---|---|---|---|---|
| 体验版（Sample），无密钥 | $0 | 新闻延迟 1 小时。无市场价格 | 1 天 | 50，由您所在网络的所有人共用；每个对话 5 个 |
| 免费账户 | $0 | 新闻和所有价格看板延迟 1 小时。带 `fresh: true` 的调用以 5 个积分返回实时结果 | 无 | 100 |
| Starter | $14.99/月 | 实时新闻。价格看板延迟 60 分钟，每次调用 5 个积分可获取实时结果 | 12 个月 | 1,500 |
| Pro | $39.99/月 | 全部实时，外加实时 WebSocket 流，每个密钥 2 个连接 | 24 个月 | 3,000 |
| Ultimate | $99/月 | 全部实时，实时 WebSocket 流每个密钥 5 个连接，并可在您自己的组织内部用于商业用途 | 10 年 | 无上限（合理使用，每分钟 300 次调用） |

按年付费时，Starter 为 $135，Pro 标价为 $360，Ultimate 为 $891。新账户可以享受 7 天 Pro 免费试用。试用需要绑定银行卡，除非您提前取消，否则将在试用结束当天收取第一个月的费用。

任何套餐都不包含再分发。向您自己的用户或客户展示数据，需要订阅 Ultimate，并与 Helious 另行签订书面协议。

当前价格和限制：[helious.io/pricing](https://helious.io/pricing)。如果本表与该页面不一致，以该页面为准。

## 为什么选择这个服务器

- **拍卖尾部利差。** 尾部利差是中标收益率与截标时预发行（when-issued）收益率之差。官方拍卖记录不包含预发行收益率，因此无法给出尾部利差。Helious 提供中期和长期国债的尾部利差。如果 Helious 没有某次拍卖的尾部利差数据，该字段为 null。
- **已评分的数据发布。** 对于有预测值的美国经济数据，只要 Helious 掌握该序列的波动率，就会附带以标准差衡量的预期差，因此智能体无需计算就能判断一个数字是否重要。
- **明确命名的曲线形态。** 牛陡、熊陡、牛平或熊平，并附形态转换的时间。
- **先给一句话结论。** 每个工具先以一句完整的话作答，然后是来源页面，最后是完整数据。

## 链接

- MCP 参考文档：[helious.io/developers/mcp-server](https://helious.io/developers/mcp-server/)
- 各助手的设置方法：[helious.io/ai](https://helious.io/ai/)
- REST API 文档：[helious.io/developers](https://helious.io/developers/)
- OpenAPI 规范：[helious.io/.well-known/openapi-public.json](https://helious.io/.well-known/openapi-public.json)
- 服务器卡片：[helious.io/.well-known/mcp/server-card.json](https://helious.io/.well-known/mcp/server-card.json)
- MCP registry 名称：`io.helious/market-intelligence`（见 [server.json](server.json)）
- 价格：[helious.io/pricing](https://helious.io/pricing)
- 咨询：[helious.io/contact](https://helious.io/contact)

Helious 由 TradeIQ Ltd（英国格拉斯哥）运营。

## 许可证

本仓库中的配置和示例以 [MIT License](LICENSE) 发布。服务器返回的数据受 [Helious 条款](https://helious.io/terms.html)约束。
