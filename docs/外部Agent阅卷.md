# 用外部 Agent 阅卷

最省事的办法是把 [`skills/open-grade`](../skills/open-grade/SKILL.md) 装给你的 Agent，它会自己操作全流程。下面是手动办法。

没有 API 密钥，但有 Claude Code、Codex 或其他能看图的 Agent，可以这样用。

## 在界面上操作

1. 准备好评分标准、答题卡画框和试卷。
2. 到「AI 判」，在右上角“⋯”里点“导出一阅任务包”，解压。
3. 让 Agent 打开这个文件夹，对它说：

   > 按 说明.md 完成阅卷，把结果写到 result.json。逐张看图，不要猜。

4. 在“⋯”里点“导入判读结果”，选择 `result.json`。先看预览，再确认。
5. 二阅重复一遍。**请开一个新会话**，不要让它看到一阅的结果，否则两遍就不独立了。

任务包里的题图已经涂掉姓名区。图片会进入 Agent 使用的模型服务，请先确认可以这样做。

## 让 Agent 直接调接口

OpenGrade 开着的时候，同一台电脑上的 Agent 可以自己取任务、交结果：

```bash
BASE=http://127.0.0.1:8765/api
curl -s $BASE/exams                                             # 找到考试 id
curl -s "$BASE/exams/$ID/tasks.zip?reader=A" -o tasks.zip       # 取一阅任务
curl -s $BASE/exams/$ID/reads -d @result.json                   # 预览
curl -s "$BASE/exams/$ID/reads?dry_run=false" -d @result.json   # 写入
```

## 结果格式

```json
{
  "schema": "opengrade-reads-v1",
  "exam": "考试 id",
  "reader": "A",
  "model": "模型名",
  "items": [{
    "paper": "P001", "id": "7.1", "fingerprint": "从 tasks.json 原样抄",
    "status": "ok", "text": "凝结", "score": 0, "reason": "没有写出液化", "doubt": "",
    "box": [180, 520, 290, 760]
  }]
}
```

| status | 含义 | score |
|---|---|---|
| `ok` | 可以判分 | 必须是给分档里的一个 |
| `blank` | 确实空白 | 0，`text` 留空 |
| `unclear` | 看不清 | `null` |
| `image` | 图片缺失、截断、切错 | `null` |
| `dispute` | 标准没覆盖这种答法 | `null` |

`box` 是作答在题图上的位置 `[左, 上, 右, 下]`，宽和高各算 1000，用来在卷面上圈画。要贴着学生的字，答错时只框错的那处；不知道就填 `null`，不影响判分。

后三种请在 `doubt` 里写清楚，老师会看到。`doubt` 不为空时，即使给了分，也会交给老师。

有错的行会被跳过并说明原因，其余照常导入。Agent 只能提交建议，不会改动老师的定分。请不要让 Agent 调用 `/decisions`，那是老师给分用的。
