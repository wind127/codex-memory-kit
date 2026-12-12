# 记忆修订的离线评测

会话主题识别、去重、日期和隐私检查见[会话统计评测](profile/README.md)与[分轮结果](profile/RESULTS.md)。

确认过的合法单行修订可离线预览，证据去重后保留各个关系，输入文件不应被修改。 每次运行固定 5 个正例、5 个反例。使用临时文件中的合成修订。来源真实性、人工采纳和长期记忆效果均不在本组评测范围内。

## 复跑

在仓库根目录使用 Python 3.10 或更新版本。无需额外安装评测依赖。

~~~sh
python -I -B -X utf8 evals/quality.py
~~~

[评测脚本](quality.py)输出 JSON。每个用例的 `expected` 是预先指定的判断，`actual` 是实际结果。误报指预期为假却返回真，漏报相反。异常记录为空值并计失败。全部通过时退出码为 0，有失败时为 1。若没有得到完整 JSON，请先处理环境或构建错误。

## 本轮结果

相同评测在 [原始代码](https://github.com/wind127/codex-memory-kit/commit/0a8292e00a04c7b6a0f9249711a92b7f9d8e8cbe) 上通过 8/10，误报 2，漏报 0。修复后通过 10/10，无新增退步。单行检查覆盖末尾的 Unicode 行和段落分隔符，防止它们先被去除再被接受。

| 用例 | 预期 | 原始结果 | 修复后 |
|---|---|---|---|
| `single` | 真 | 通过 | 通过 |
| `max-length` | 真 | 通过 | 通过 |
| `deduplicated` | 真 | 通过 | 通过 |
| `support-and-counter` | 真 | 通过 | 通过 |
| `context` | 真 | 通过 | 通过 |
| `trailing-line-separator` | 假 | 误报 | 通过 |
| `trailing-paragraph-separator` | 假 | 误报 | 通过 |
| `version-conflict` | 假 | 通过 | 通过 |
| `context-only` | 假 | 通过 | 通过 |
| `unexpected-field` | 假 | 通过 | 通过 |

表格记录本轮固定样例的结果。更换样例或判定条件时应重新采集基线。
