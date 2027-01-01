<p align="center"><img src="docs/images/banner.png" alt="OpenGrade：AI 判两遍，有分歧的才找你；错在哪，就圈在哪" width="100%"></p>

<p align="center">
  <a href="https://github.com/fade2373/opengrade/actions/workflows/ci.yml"><img src="https://github.com/fade2373/opengrade/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-2B59E0" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/许可-非商用-D92D23" alt="PolyForm Noncommercial"></a>
  <img src="https://img.shields.io/badge/数据-只在本机-10734D" alt="数据只在本机">
</p>

<p align="center"><b>一位一线老师抛出来的砖，等大家一起打磨成玉。</b><br>扫描答题卡，AI 独立判两遍，有分歧的才来找你，最后把错处圈在每个人的卷子上。</p>

<p align="center"><a href="#一分钟看懂">看演示</a> · <a href="#安装和启动">安装</a> · <a href="#六步改完一场考试">怎么用</a> · <a href="https://github.com/fade2373/opengrade/releases/latest">介绍视频</a> · <a href="#一起打磨">参与共创</a> · <a href="README.en.md">English</a></p>

---

## 一分钟看懂

![演示：两阅有分歧的才需要老师定分](docs/images/demo.gif)

OpenGrade 里有两支笔：

- 🔵 **蓝笔是 AI 的建议。** 每道题独立判两遍，抄下学生写了什么，给出分数和理由。
- 🔴 **红笔是你的定分。** 你定的分永远优先，AI 再跑多少遍都改不动。

两遍一致的直接汇总。不一致的、看不清的、标准没写到的，才会排队等你看。看一眼图，按一个数字键，就到下一份。

## 安装和启动

**先看演示，不需要密钥，也不花钱。** 装好 [uv](https://docs.astral.sh/uv/getting-started/installation/) 后运行一行命令：

```bash
uvx --from git+https://github.com/fade2373/opengrade opengrade --demo
```

浏览器会自动打开一场演示考试：12 份虚构答卷，两阅已经判好，可以直接上手复核。

<details>
<summary><b>不想用命令行</b></summary>

1. 安装 [Python 3.10 以上](https://www.python.org/downloads/)，Windows 安装时勾选 “Add to PATH”。
2. 在本页点绿色的 **Code → Download ZIP**，解压。
3. macOS 双击 `启动.command`，Windows 双击 `启动.bat`。第一次会自动装依赖，要等几分钟。

macOS 提示“无法验证开发者”时，右键点文件，选“打开”。
</details>

<details>
<summary><b>Docker</b></summary>

```bash
git clone https://github.com/fade2373/opengrade && cd opengrade
mkdir -p data && docker compose up -d && docker compose logs   # 日志里有带口令的访问地址
```

Linux 上如果提示没有写入权限，运行 `sudo chown 1000 data`。
</details>

## 六步改完一场考试

| | 你要做的 | OpenGrade 做的 |
|---|---|---|
| **1 评分标准** | 导入 Excel，或上传答案页让 AI 起草，再逐条核对 | 检查分值、分档、重复题号 |
| **2 答题卡** | 上传空白卡，给每道题拖一个框 | 之后所有试卷都按这个框切题 |
| **3 试卷** | 扫描成 PDF 丢进来，对上学生姓名 | 自动摆正歪斜、缩放、倒置的页面，对不准的标出来 |
| **4 AI 阅卷** | 先试判 5 份，满意再判全部 | 两阅独立判，可再加一轮仲裁；断了能接着判 |
| **5 复核** | 只看有分歧的，按数字键定分 | 写得一样的答案归在一起，可以一次定完 |
| **6 成绩** | 定稿，导出 | Excel 成绩表、题目分析，批注圈在每个人写错的地方 |

![复核台](docs/images/review.png)

<table><tr>
<td width="50%"><img src="docs/images/group.png" alt="同类作答"><br><b>同类作答</b>：写“凝结”的都在一起，一次定完，尺度也一致</td>
<td width="50%"><img src="docs/images/results.png" alt="成绩分析"><br><b>成绩分析</b>：得分率、分布、常见失分答案</td></tr><tr>
<td><img src="docs/images/sheet.png" alt="画框"><br><b>画一次框</b>：全班自动切题，姓名区发给 AI 前会涂掉</td>
<td><img src="docs/images/marked.jpg" alt="批注卷"><br><b>错在哪，就圈在哪</b>：圈出错处、打叉、写扣分，还能直接套印回原卷</td></tr></table>

## 分数是怎么定的

规则只有一套，写在 [`merge.py`](src/opengrade/merge.py) 里，自上而下取第一条符合的：

| 情况 | 结果 |
|---|---|
| 老师给过分 | 以老师为准 |
| 老师点了暂留 | 待定 |
| 作图题，或勾了“每份都过目”的题 | 待定，等老师看过 |
| 仲裁给出明确意见 | 采用仲裁建议 |
| 两阅同分，而且都没有疑问 | 采用这个分 |
| 两阅不同分、有疑问、看不清、没判成 | **待定，绝不当成零分** |

- **选择题由程序算分。** AI 只负责认字母，对错由标准答案决定。
- **改了标准，旧判读自动作废。** 只影响改动的那道题，老师定过的分保留。
- **每次给分都留痕。** 谁判的、什么时候、改过几次，随时能查。两个窗口同时改同一处，后保存的会被拦下。

## 批注怎么圈得准

每个学生写字的位置都不一样，按固定坐标打叉，题一多就乱了。OpenGrade 分三步：

1. **AI 指位置。** 判分的同时，指出这名学生的作答写在哪。
2. **本机贴笔迹。** 用扫描页减去空白答题卡，只留下学生的笔迹，把圈收紧到字上。
3. **找空白落笔。** 一分没得的，圈出来、打叉、写扣分；得了部分分的，圈出来写扣几分。红字会避开已有的字。

框里找不到笔迹时不会乱圈，扣分改写在题目旁边。圈得不对，在复核台按 <kbd>C</kbd> 拖一下就能改，不影响分数。

套印时只导出红字，把原卷放回打印机，批注直接印在原卷上。第一次请先用白纸试打，偏了几毫米可以在导出时调。

## 接哪些模型

在「模型设置」里选服务商、填密钥，点“测试看图”。程序会发一张随机数字图，认得出来才算能用。

- **内置地址**：通义千问、豆包、智谱、Kimi、硅基流动、OpenAI、Gemini、Claude、OpenRouter
- **本机模型**：Ollama 等，题图不出电脑
- **其他**：任何兼容 OpenAI 接口的服务

一阅和二阅用两家不同的模型，更容易互相查出错误。

**没有密钥也能用。** 导出任务包，交给 Claude Code、Codex 这类能看图的 Agent，判完再导回来。见 [外部 Agent 阅卷](docs/外部Agent阅卷.md)。

## 学生数据去了哪里

- 试卷、名单、成绩、密钥都存在你电脑的 `OpenGrade数据` 文件夹，没有我们的服务器，也没有统计上报。
- 用云端模型时，**题目区域的图片会发给你选的服务商**。画好姓名区，发送前会涂掉；写在别处的姓名涂不到，请留意。
- 默认只有本机能访问。用 `--host 0.0.0.0` 开放给局域网时，会强制启用访问口令。

正式使用前，请确认学校和当地对学生信息的规定。更多见 [数据与隐私](docs/数据与隐私.md)。

## 用之前要知道

- **AI 会判错，两遍一致也可能一起错。** 手写潦草、作图、开放题尤其要小心。先试判几份，和自己的判分对一对，再决定要不要用在这场考试上。
- **最终分数由老师负责。** 不建议在没有人工复核的情况下用于升学、评优等重要用途。
- 现在是 0.1 版。姓名要手动对应；作文能按评分点判，但没有专门优化；界面只有中文。
- 圈的位置取决于所选模型看图定位的能力，导出前先看几份预览。

## 一起打磨

OpenGrade 是一线老师做的一块砖，抛出来，是想引来更多的玉。每个学校的答题卡、每个学科的给分习惯都不一样，靠一个人做不全。

**不会写代码也能帮大忙：**

- 说说你平时怎么改卷、卡在哪一步 → [提建议](https://github.com/fade2373/opengrade/issues/new?template=feature.yml)
- 告诉我们哪种答题卡对不准、哪类题总判错 → [报告问题](https://github.com/fade2373/opengrade/issues/new?template=bug.yml)
- **请不要上传真实学生的答卷、姓名或成绩**

**会写代码，这些活等人来接：**

| 想做的 | 从哪里入手 | 难度 |
|---|---|---|
| 新的导出：成绩条、错题单、学校模板 | `exporters.py` 加一个函数，页面上自动出现 | ★ |
| 新的模型协议 | `providers.py` 照着写一个类 | ★ |
| 英文等其他语言的界面 | `static/` | ★★ |
| 填涂卡直接读，不花模型的钱 | `imaging.py`、`grading.py` | ★★ |
| 本机识别姓名，自动对名单 | `imaging.py`、`store.py` | ★★★ |
| 一场考试里的 A/B 卷、选做题 | `rubric.py`、`merge.py` | ★★★ |
| 判分准确率的公开评测集（合成或已授权数据） | `tools/` | ★★★ |

```bash
git clone https://github.com/fade2373/opengrade && cd opengrade
uv sync && uv run opengrade --demo      # 启动
uv run pytest && uv run ruff check      # 检查，用本机假模型，不花钱
```

后端是 Python + FastAPI，前端是原生 JavaScript，没有构建步骤，改完刷新就能看到。先看 [架构说明](docs/架构说明.md) 和 [参与指南](CONTRIBUTING.md)。

## 许可：不可商用

采用 [PolyForm Noncommercial 1.0.0](LICENSE)，源码公开，**禁止商业使用**。

- ✅ 老师个人使用，学校等教育机构使用，学习、研究、修改，在非商业前提下分享
- ❌ 拿去卖、做成收费服务、放进商业产品

需要商业授权请先通过 Issues 联系。以上是简要说明，以 LICENSE 原文为准。

演示卷的题目自编、学生虚构，手写字由开源字体 Long Cang、Zhi Mang Xing、Ma Shan Zheng（SIL OFL）合成。
