# sing-box-hosts

定时从 `rules.json` 中配置的源自动抓取规则，并转换成各平台的规则文件，按字段分别输出到 `rules/block/` 与 `rules/rule/`。

## 工作原理

- `rules.json` 的 `block` 字段：每个 key 是一条规则名，value 是该规则对应的源文件 URL，输出到 `rules/block/`。
- `rules.json` 的 `rule` 字段：结构同 `block`，同样自动识别格式，但输出到 `rules/rule/`，且**永不生成 hosts 文件**（即使 `platforms` 中含 `hosts` 也会跳过）。
- `rules.json` 的 `platforms` 字段：需要转换成的平台（服务类型）。
- GitHub Actions 每 24 小时（每天 00:00 UTC）运行一次 `generate.py`，抓取源文件 → 自动识别格式 → 解析域名 → 生成规则文件并提交推送。

### 源文件格式（自动识别）

`block` / `rule` 中的 URL 支持两种格式，`generate.py` 会自动识别，无需手动配置：

| 格式 | 示例 | 说明 |
| --- | --- | --- |
| `hosts` | `0.0.0.0 example.com` | 传统 hosts 文件，每行可带多个域名 |
| `domain-list` | `example.com` | 纯域名表，每行一个域名 |

两种格式最终都会被解析成域名列表，转换逻辑完全一致。

## 输出命名

`rules/<block|rule>/<规则名>-<服务类型>.<扩展名>`。`block` 与 `rule` 各自独立生成到对应文件夹，例如 `block` 中的规则 `秋风广告规则` 会生成：

- `rules/block/秋风广告规则-singbox.json`（sing-box rule-set 源格式：`{"version":3,"rules":[{"domain":[...]}]}`）
- `rules/block/秋风广告规则-singbox.srs`（sing-box 二进制 rule-set，由 `srs.py` 纯 Python 生成）
- `rules/block/秋风广告规则-hosts.txt`（每行 `0.0.0.0 <域名>`）

## 全量合并（all_in_one）

`block` 与 `rule` 两个字段**各自独立**地把该字段中所有源的域名取并集，合并生成一个全量规则：

- `block` → `rules/block/all_in_one-*`（`singbox.json` / `singbox.srs` / `hosts.txt`）
- `rule`  → `rules/rule/all_in_one-*`（仅 `singbox.json` / `singbox.srs`，无 hosts）

方便需要「一份完整规则」的场景直接引用。

## 平台类型

| platforms 值 | 输出文件 | 格式 |
| --- | --- | --- |
| `sing-box` | `<规则名>-singbox.json` | sing-box rule-set 源格式 `{"version":3,"rules":[{"domain":[...]}]}` |
| `sing-box` | `<规则名>-singbox.srs` | 二进制 rule-set（`srs.py` 纯 Python 生成，无需外部二进制）|
| `hosts` | `<规则名>-hosts.txt` | 每行 `0.0.0.0 <域名>` |

> `hosts` 平台只对 `block` 生效；`rule` 字段不会生成 hosts 文件。

新增平台时，只需在 `generate.py` 的 `PLATFORM_OUTPUT` 和 `CONVERTERS` 中补充对应映射与转换函数。

## 本地运行

```bash
python generate.py
```

只用 Python 标准库，无需安装任何第三方依赖。

`.srs` 二进制格式由仓库内的 `srs.py` **纯 Python** 生成（实现了 sing-box 的 rule-set 二进制格式：`SRS` 魔数 + 版本号 + zlib 压缩的 succinct-trie 域名匹配器），不需要安装 `sing-box` CLI，CI 也不下载任何二进制。

> 说明：`.srs` 使用二进制版本 2（仅含精确 `domain` 项时 sing-box 官方编译器的输出也正是版本 2），与 `.json` 的 `domain` 精确匹配语义一致。
