---
name: open-grade
description: 操作本机的 OpenGrade 阅卷台，帮老师从答案和扫描件一路做到成绩。用户提到 OpenGrade、用 AI 改卷、阅卷、批改答题卡、判主观题、导出批注卷时使用。
---

# OpenGrade

OpenGrade 在老师电脑上运行，默认地址 `http://127.0.0.1:8765`。页面能做的，都能通过 REST 接口做，全部接口见 `/openapi.json`。

## 四条底线

1. **不替老师定分。** 你只能提交判读建议（`/reads`）。不要调用 `/decisions` 和 `/finalize`，除非老师当场明确要求改某一处。
2. **不确定就说不确定。** 看不清填 `unclear`，标准没覆盖填 `dispute`，不要猜。
3. **学生信息不外传。** 名单和姓名不写进对话总结、不发给别的服务。
4. **删除、替换前先问。** 包括删考试、删试卷、覆盖已有的评分标准。

## 开始

```bash
curl -s http://127.0.0.1:8765/api/health || open-grade --no-open &   # 没开就启动
BASE=http://127.0.0.1:8765/api
curl -s $BASE/exams                                                  # 已有的考试
```

出错时返回 `{"error": "中文说明"}`，按说明处理。返回 409 表示别处刚改过，重新读取再来。

## 一场考试的六步

做完一步，用 `GET /exams/$ID` 确认，再做下一步。每步都告诉老师结果和下一步。

**1. 建考试，录评分标准**

```bash
ID=$(curl -s $BASE/exams -H 'Content-Type: application/json' -d '{"title":"单元检测"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X PUT $BASE/exams/$ID/rubric -H 'Content-Type: application/json' -d @rubric.json
```

```json
{"rev": 0, "rubric": {"instruction": "", "questions": [
  {"id": "选择题", "type": "choice", "points": [{"id": "1", "max": 2, "answer": "B"}, {"id": "2", "max": 2, "levels": [0, 1, 2], "answer": "ACD"}]},
  {"id": "3", "type": "fill", "title": "物态变化", "points": [{"id": "3.1", "label": "(1)", "max": 2, "levels": [0, 2], "answer": "液化"}]},
  {"id": "4", "type": "open", "points": [{"id": "4", "max": 4, "answer": "20 m/s", "criterion": "公式 1 分，代入 2 分，结果带单位 1 分"}]}]}}
```

- `type`：`choice` 选择、`fill` 填空、`open` 解答、`drawing` 作图。评分点 `id` 全卷唯一。
- `levels` 是能给的分，省略就是每 1 分一档。“全对才给”写 `[0, 满分]`。
- 修改时 `rev` 填 `GET /exams/$ID` 里的 `rubric_rev`。**录完请老师核对答案和分值。**

**2. 放空白答题卡，给每道题画框**

```bash
curl -s $BASE/exams/$ID/template/pages -F files=@空白答题卡.pdf
curl -s $BASE/exams/$ID/template/0.jpg -o page0.jpg        # 打开看图，确定每道题的位置
curl -s -X PUT $BASE/exams/$ID/template -H 'Content-Type: application/json' -d @template.json
```

```json
{"rev": 1, "regions": {"选择题": [{"page": 0, "x": 0.07, "y": 0.35, "w": 0.86, "h": 0.09}]},
 "masks": [{"page": 0, "x": 0.07, "y": 0.10, "w": 0.6, "h": 0.04}], "total": null, "number": null}
```

- 可以先 `POST /exams/$ID/template/draft` 拿一份建议的框（要在设置里接了 AI），看过再保存。
- 坐标是占整页宽高的比例，0 到 1。框要包住题目和全部作答区域，宁大勿小。
- `masks` 是姓名区，一定要画，之后发图时会涂掉。
- `number` 是考号区，填涂写 `{"page":0,"x":…,"y":…,"w":…,"h":…,"kind":"bubble","digits":8}`。
- **画完请老师在页面上看一眼**：`http://127.0.0.1:8765/#/e/$ID/sheet`

**3. 放名单和扫描件，对上人**

```bash
curl -s -X PUT $BASE/exams/$ID/students -H 'Content-Type: application/json' -d '{"students":[{"id":"01","name":"张三","class_name":"一班"}]}'
curl -s $BASE/exams/$ID/scans -F files=@扫描件.pdf -F order=sequential    # 正反正反；先正后反用 stacked，反面倒序用 stacked-reverse
curl -s $BASE/exams/$ID/job                                              # 等 state 变成 done
curl -s $BASE/exams/$ID/identify -H 'Content-Type: application/json' -d '{"method":"bubble"}'   # 有填涂考号时
```

识别结果在 `job.result.found`，只是建议。`level` 为 `sure` 的列给老师确认后，用 `POST /exams/$ID/assign` 提交 `{"mapping": {"P001": "01"}}`。`maybe` 和 `none` 的请老师看。

**4. 判卷**

老师在设置里接了 AI：

```bash
curl -s $BASE/exams/$ID/runs -H 'Content-Type: application/json' -d '{"readers":["A","B","C"],"sample":5}'   # 先试 5 份
```

试判请老师看过再去掉 `sample` 判全部。会产生费用，先告诉老师请求次数（`POST /runs/plan`）。

- `C` 是三阅，只看前两遍谈不拢的。`plan` 返回 `third: false` 时去掉它，那说明只接了一家 AI，劝老师再接一家。
- 填涂选择题由程序直接读，不用 AI，`plan` 里的 `bubbles` 是题数。
- 判完看 `GET /exams/$ID/quality`，`weak` 的题 AI 判得不稳，建议老师整题自己判。

没接 AI，由你来判：

```bash
curl -s "$BASE/exams/$ID/tasks.zip?reader=A" -o a.zip && unzip -q a.zip -d a    # 按里面的 说明.md 判，写出 result.json
curl -s $BASE/exams/$ID/reads -d @a/result.json                                 # 预览
curl -s "$BASE/exams/$ID/reads?dry_run=false" -d @a/result.json                 # 写入
```

- **逐张打开图片看**，不要凭题目猜答案，不要批量套用。先抄下学生写的字，再对标准给分；看着答案认字，会把写错的看成对的。
- `box` 给出作答位置，批注才能圈在对的地方。
- 二阅（`reader=B`）要用全新的会话，不能看到一阅结果。同一个会话里冒充两遍，等于没有双阅。

**5. 请老师定分**

告诉老师还有几处要定，给出链接 `http://127.0.0.1:8765/#/e/$ID/review`。数目是 `cells` 里 `score` 为 `null` 的个数。**`null` 是待定，不是零分。**

**6. 导出**

老师定稿后：

```bash
curl -s $BASE/exams/$ID/export/scores.xlsx -o 成绩表.xlsx
curl -s $BASE/exams/$ID/export/marked.pdf -o 批注卷.pdf
curl -s $BASE/exams/$ID/export/lesson.html -o 课堂讲评.html          # 投屏用，不含姓名
```

想让讲评带上“错在哪、怎么讲”，由你来写，写好再导出：

```bash
curl -s $BASE/exams/$ID/lesson                                       # guide 是要求，material 是匿名汇总
curl -s -X PUT $BASE/exams/$ID/lesson -H 'Content-Type: application/json' -d '{"overall":"…","points":[{"id":"7.1","why":"…","teach":"…"}]}'
```

`lesson.html?names=true` 含姓名，只给老师自己看。

返回 409 说明还有没定的，告诉老师，不要加 `draft=true` 绕过去。

## 汇报时说什么

说清楚：判了几份、几处自动定了、几处等老师定、有没有失败或没对准的。没做完的如实说，不要把“AI 判完”说成“改完了”。
