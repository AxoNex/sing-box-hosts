# sing-box-hosts

定时从 `rules.json` 中配置的 hosts 源自动抓取广告屏蔽规则，并转换成各平台的规则文件，输出到 `rules/block/`。

## 工作原理

- `rules.json` 的 `block` 字段：每个 key 是一条规则名，value 是该规则对应的源文件 URL。
- `rules.json` 的 `platforms` 字段：需要转换成的平台（服务类型）。
- GitHub Actions 每 24 小时（每天 00:00 UTC）运行一次 `generate.py`，抓取源文件 → 自动识别格式 → 解析域名 → 生成规则文件并提交推送。

### 源文件格式（自动识别）

`block` 中的 URL 支持两种格式，`generate.py` 会自动识别，无需手动配置：

| 格式 | 示例 | 说明 |
| --- | --- | --- |
| `hosts` | `0.0.0.0 example.com` | 传统 hosts 文件，每行可带多个域名 |
| `domain-list` | `example.com` | 纯域名表，每行一个域名 |

两种格式最终都会被解析成域名列表，转换逻辑完全一致。

## 输出命名

`rules/block/<规则名>-<服务类型>.<扩展名>`，例如规则 `秋风广告规则` 会生成：

- `rules/block/秋风广告规则-singbox.json`（sing-box rule-set 源格式：`{"version":3,"rules":[{"domain":[...]}]}`）
- `rules/block/秋风广告规则-singbox.srs`（sing-box 二进制 rule-set，由 `srs.py` 纯 Python 生成）
- `rules/block/秋风广告规则-hosts.txt`（每行 `0.0.0.0 <域名>`）

## 全量合并（all_in_one）

除了每条规则单独生成外，还会把 `block` 中**所有**源的域名取并集，合并生成一个全量规则，输出为：

- `rules/block/all_in_one-singbox.json`
- `rules/block/all_in_one-singbox.srs`
- `rules/block/all_in_one-hosts.txt`

方便需要「一份完整规则」的场景直接引用。

## 平台类型

| platforms 值 | 输出文件 | 格式 |
| --- | --- | --- |
| `sing-box` | `<规则名>-singbox.json` | sing-box rule-set 源格式 `{"version":3,"rules":[{"domain":[...]}]}` |
| `sing-box` | `<规则名>-singbox.srs` | 二进制 rule-set（`srs.py` 纯 Python 生成，无需外部二进制）|
| `hosts` | `<规则名>-hosts.txt` | 每行 `0.0.0.0 <域名>` |

新增平台时，只需在 `generate.py` 的 `PLATFORM_OUTPUT` 和 `CONVERTERS` 中补充对应映射与转换函数。

## 本地运行

```bash
python generate.py
```

只用 Python 标准库，无需安装任何第三方依赖。

`.srs` 二进制格式由仓库内的 `srs.py` **纯 Python** 生成（实现了 sing-box 的 rule-set 二进制格式：`SRS` 魔数 + 版本号 + zlib 压缩的 succinct-trie 域名匹配器），不需要安装 `sing-box` CLI，CI 也不下载任何二进制。

> 说明：`.srs` 使用二进制版本 2（仅含精确 `domain` 项时 sing-box 官方编译器的输出也正是版本 2），与 `.json` 的 `domain` 精确匹配语义一致。
