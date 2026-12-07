# 门禁：什么情况下才允许说"完成"

门禁是一条命令，不是一句"我看了一下没问题"：

```bash
python scripts/workflow_guide.py --kind full --stage finish --out . --gate
```

退出码 `0` 通过、`1` 不通过；不带 `--gate` 时只输出报告不判定，给人看。

## 检查项

| id | 查什么 | 不过的后果 |
| --- | --- | --- |
| `artifact.exists` | 目录里存在名字含「平台版」的 HTML | 硬失败，不交付 |
| `html.no-anchor` | 正文里 `<a>` 数量为 0 | 硬失败：超链接必须剥成纯文本 |
| `html.no-local-src` | 没有 `src="pictures/` 残留 | 硬失败：本地路径在平台上必然裂图 |
| `html.cdn-only` | 有图，且每个 `<img>` 都能对上 CDN 地址 | 硬失败：说明映射没覆盖全 |
| `cdn.probe` | 抽前 3 个 CDN 地址实际 GET 一次，全 200 | 硬失败：地址写了但取不到 |

`--no-probe` 可跳过联网探活（离线复查时用），此时 `probe` 字段为 `skipped`，
结论里必须注明"未探活"，不能当作已验证。

## 交付话术

通过：给出产物路径、图片张数（上传 / 跳过）、门禁结论"通过"。
不通过：把 `checks[]` 里 ok=false 的 `id` 与 `detail` 原样转述，不要归纳成"基本没问题"。
