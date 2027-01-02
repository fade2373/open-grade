<p align="center"><img src="docs/images/banner.png" alt="OpenGrade：AI 判两遍，有分歧的才找你；错在哪，就圈在哪" width="100%"></p>

<p align="center">
  <a href="https://github.com/fade2373/open-grade/actions/workflows/ci.yml"><img src="https://github.com/fade2373/open-grade/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-2B59E0" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/许可-非商用-D92D23" alt="PolyForm Noncommercial"></a>
  <img src="https://img.shields.io/badge/数据-只在本机-10734D" alt="数据只在本机">
</p>

<p align="center"><b>一位一线老师抛出来的砖，等大家一起打磨成玉。</b><br>扫描答题卡，AI 独立判两遍，有分歧的才来找你，最后把错处圈在每个人的卷子上。</p>

<p align="center"><a href="https://teacherlab.cn/open-grade/"><b>网页试玩</b></a> · <a href="#一分钟看懂">看演示</a> · <a href="#安装和启动">安装</a> · <a href="#六步改完一场考试">怎么用</a> · <a href="https://teacherlab.cn/open-grade/#film">介绍视频</a> · <a href="#一起打磨">参与共创</a> · <a href="https://gitee.com/fade2373/open-grade">Gitee</a> · <a href="README.en.md">English</a></p>

---

<a href="https://teacherlab.cn/open-grade/#film"><img src="docs/images/film.jpg" alt="看 50 秒介绍视频" width="100%"></a>

## 一分钟看懂

![演示：两阅有分歧的才需要老师定分](docs/images/demo.gif)

OpenGrade 里有两支笔：

- 🔵 **蓝笔是 AI 的建议。** 每道题独立判两遍，抄下学生写了什么，给出分数和理由。
- 🔴 **红笔是你的定分。** 你定的分永远优先，AI 再跑多少遍都改不动。

两遍一致的直接汇总。不一致的、看不清的、标准没写到的，才会排队等你看。看一眼图，按一个数字键，就到下一份。

## 安装和启动

**先看演示，不需要密钥，也不花钱。** 装好 [uv](https://docs.astral.sh/uv/getting-started/installation/) 后运行一行命令：

```bash
uvx --from git+https://github.com/fade2373/open-grade open-grade --demo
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
git clone https://github.com/fade2373/open-grade && cd open-grade
mkdir -p data && docker compose up -d && docker compose logs   # 日志里有带口令的访问地址
```

Linux 上如果提示没有写入权限，运行 `sudo chown 1000 data`。
</details>

## 六步改完一场考试

| | 你要做的 | OpenGrade 做的 |
|---|---|---|
| **1 标准** | 把答案（Word、PDF 或照片）传上来，AI 整理好，你过一遍；也可以自己点着填 | 选择题并成一张答题卡，分数和答案对不上的标出来 |
| **2 答题卡** | 放一张空白卡，点“让 AI 圈”，看一眼有没有圈漏 | 位置由程序从卡上量出来，之后所有试卷都按这个框切题 |
| **3 卷子** | 扫描成 PDF 丢进来，选一种办法对应学生 | 自动摆正歪斜、缩放、倒置的页面，对不准的标出来 |
| **4 AI 判** | 先试判 5 份，满意再判全部 | 填涂题程序直接读；其余三遍独立判，谈不拢的才找你；断了能接着判 |
| **5 你来定** | 只看有分歧的，按个数字就到下一份 | 写得一样的答案归在一起，可以一次定完 |
| **6 成绩** | 定稿，导出 | Excel 成绩表、批注卷，还有能直接投屏的课堂讲评 |

![复核台](docs/images/review.png)

<table><tr>
<td width="50%"><img src="docs/images/group.png" alt="同类作答"><br><b>同类作答</b>：写“凝结”的都在一起，一次定完，尺度也一致</td>
<td width="50%"><img src="docs/images/results.png" alt="成绩分析"><br><b>成绩分析</b>：得分率、分布、常见失分答案</td></tr><tr>
<td><img src="docs/images/grade.png" alt="全班进度"><br><b>进度一目了然</b>：一行一个学生，橙色的才要你看，点一下就到那一处</td>
<td><img src="docs/images/rubric.png" alt="评分标准"><br><b>标准点着填</b>：选择题就是一张答题卡</td></tr><tr>
<td><img src="docs/images/sheet.png" alt="画框"><br><b>画一次框</b>：全班自动切题，姓名区发给 AI 前会涂掉</td>
<td><img src="docs/images/marked.jpg" alt="批注卷"><br><b>错在哪，就圈在哪</b>：圈出错处、打叉、写扣分，还能直接套印回原卷</td></tr></table>

## 改完就能讲

成绩页点“课堂讲评”，得到一个网页文件。拷到教室电脑，不联网也能打开。

![课堂讲评](docs/images/lesson.png)

- **挑好了要讲的题**：得分率低于 80% 的，按卷面顺序一题一页。
- **先看错法，再揭晓答案**：错误答案用学生自己的笔迹展示，按一下方向键才出答案。
- **讲法可以让 AI 写**：错在哪、课堂上怎么讲。只发汇总，不发姓名。数字和图表都由程序算，不用 AI 也能导出。
- **两个版本**：给全班看的不出现姓名和名次；老师自己看的有谁错了哪题。笔迹可能被同学认出来，不想放就去掉那个勾。
- **随手能改**：在网页上点“改文字”，改完存一份。

## 分数是怎么定的

规则只有一套，写在 [`merge.py`](src/opengrade/merge.py) 里，自上而下取第一条符合的：

| 情况 | 结果 |
|---|---|
| 老师给过分 | 以老师为准 |
| 老师点了暂留 | 待定 |
| 老师说“这题我来判” | 待定，每份都等老师看过 |
| 一阅二阅同分，而且都没有疑问（选择题还要认成同一个字母） | 采用这个分 |
| 一阅二阅谈不拢，三阅两家一致、又和前面的一遍对得上 | 采用这个分 |
| 同一个空写得一字不差，分数却不一样 | **待定**，一定有一个不对 |
| 其余：谈不拢、有疑问、看不清、没判成 | **待定，绝不当成零分** |

- **三遍的看法故意不一样。** 一阅对着答案判，潦草的字也认得出，但容易把写错的看成对的；二阅先盲抄再对答案，不会被带偏，但容易冤枉字丑的；三阅把谈不拢的那一个空单独放大，两家各看一眼。
- **最好接两家 AI。** 清空上下文再问一遍，同一个模型还是会错在同一个地方：有个“右”字，它连看五次都说是“左”，换一家一眼就认对了。
- **不按题型一刀切。** 作图题 AI 判得好就让它判；哪道题 AI 判得不稳，进度页会标出来，点一下就整题由你接手。
- **写得一样的一起定。** 你给“穿厚衣服”定了分，全班写“穿厚衣服”的都跟着定。
- **选择题由程序算分。** AI 只负责认字母，对错由标准答案决定。
- **改了标准，旧判读自动作废。** 只影响改动的那道题，老师定过的分保留。
- **每次给分都留痕。** 谁判的、什么时候、改过几次，随时能查。两个窗口同时改同一处，后保存的会被拦下。

## 批注怎么圈得准

每个学生写字的位置都不一样，按固定坐标打叉，题一多就乱了。OpenGrade 分三步：

1. **程序数位置。** 第几个空就是空白卡上第几条横线、第几个答案格。解答题和作图题没有固定的空，才听 AI 指的。
2. **本机贴笔迹。** 用扫描页减去空白答题卡，只留下学生的笔迹，把圈收紧到字上。
3. **找空白落笔。** 一分没得的，圈出来、打叉、写扣分；得了部分分的，圈出来写扣几分。红字会避开已有的字。

框里找不到笔迹时不会乱圈，扣分改写在题目旁边。圈得不对，在复核台按 <kbd>C</kbd> 拖一下就能改，不影响分数。

套印时只导出红字，把原卷放回打印机，批注直接印在原卷上。第一次请先用白纸试打，偏了几毫米可以在导出时调。

## 填涂卡也认

选择题是涂黑格子的，程序直接读，不用 AI，不花 token，没接 AI 也能判。

- **不用录模板。** 放一张空白卡，程序自己找出每个格子，把“1A、1B……”标在卡上给你核对。横排、竖排、方框、椭圆、中括号都行，题比卡上印的少也行。
- **卡太怪就换 AI。** 读之前先拿两份和 AI 对一遍，对不上就整组改用 AI。
- **只有涂得清清楚楚的才算数。** 太浅、没擦净、涂了两个、灰纹太重，都交给你看。
- **和主观题在一起。** 结果走同一套复核、成绩、批注和讲评，不用再到另一个软件里对。

## 接哪些模型

在「设置」里选一家、填密钥，点“接上”。程序会发一张随机数字图，认得出来才算接上。

- **选好就能用**：常用型号已经列好，粘贴密钥就行，旁边有链接告诉你去哪拿。有 DeepSeek、通义千问、豆包、智谱、Kimi、硅基流动、OpenAI、Gemini、Claude、OpenRouter
- **本机模型**：Ollama 等，题图不出电脑
- **其他**：任何兼容 OpenAI 接口的服务

一阅和二阅用两家不同的模型，才能互相查出错误，也才有三阅。

**没有密钥也能用。** 让 Claude Code、Codex 这类能看图的 Agent 来判。把 [`skills/open-grade`](skills/open-grade/SKILL.md) 装给它，说一句“用 OpenGrade 改这叠卷子”，它就知道每一步怎么做，最后把要定的交给你。也可以手动 [导出任务包](docs/外部Agent阅卷.md)。

## 怎么知道哪份卷子是谁的

几种办法都备好了，按你的答题卡和隐私要求挑一种，也可以都不用、自己填：

| 办法 | 联网吗 | 适合 |
|---|---|---|
| 按名单顺序 | 🟢 不联网 | 试卷按学号排好再扫的 |
| 读填涂考号 | 🟢 不联网 | 答题卡上有填涂考号的，首选 |
| AI 认手写考号 | 🟡 只发考号小图 | 不想发姓名的 |
| AI 认手写姓名 | 🟡 只发姓名小图 | 只有姓名，并已获准的 |

**名单永远留在本机比对。** 认出来的只是建议，老师对着卷面确认后才保存。已经对好的，也能再用它核对一遍有没有串。

## 学生数据去了哪里

- 试卷、名单、成绩、密钥都存在你电脑的 `OpenGrade数据` 文件夹，没有我们的服务器，也没有统计上报。
- 用云端模型时，**题目区域的图片会发给你选的服务商**。画好姓名区，发送前会涂掉；写在别处的姓名涂不到，请留意。
- 默认只有本机能访问。用 `--host 0.0.0.0` 开放给局域网时，会强制启用访问口令。

正式使用前，请确认学校和当地对学生信息的规定。更多见 [数据与隐私](docs/数据与隐私.md)。

## 用之前要知道

- **AI 会判错，两遍一致也可能一起错。** 手写潦草、作图、开放题尤其要小心。先试判几份，和自己的判分对一对，再决定要不要用在这场考试上。
- **最终分数由老师负责。** 不建议在没有人工复核的情况下用于升学、评优等重要用途。
- **目前只拿一次真实考试试过。** 初中物理 8 份，624 个空，DeepSeek 加千问：97% 自动定完，只剩 19 处交给老师。自动定的和这场考试原来的成绩 97% 一致；不一致的逐个核过，多半是给分宽严，真正判错的大约 5 处。样本很小，换了学科和字迹会不一样。
- **填涂识别只用两张真实扫描和模拟卡试过。** 其他模型、真实打印机套印、Docker 和 Windows 双击启动还没实测，欢迎反馈。
- 作文能按评分点判，但没有专门优化。
- 解答题和作图题圈的位置要靠模型看图，导出前先看几份预览。

## 一起打磨

OpenGrade 是一线老师做的一块砖，抛出来，是想引来更多的玉。每个学校的答题卡、每个学科的给分习惯都不一样，靠一个人做不全。

**不会写代码也能帮大忙：**

- 说说你平时怎么改卷、卡在哪一步 → [提建议](https://github.com/fade2373/open-grade/issues/new?template=feature.yml)
- 告诉我们哪种答题卡对不准、哪类题总判错 → [报告问题](https://github.com/fade2373/open-grade/issues/new?template=bug.yml)
- **请不要上传真实学生的答卷、姓名或成绩**

**会写代码，先写个插件：**

OpenGrade 自带的导出、模型协议、认学生的办法，和你写的插件走同一个注册表。你可以加新的，也可以替换自带的，不用改本仓库，也不用等合并。

```python
PLUGIN = {"name": "成绩条", "version": "1.0", "api": 1}

def setup(og):
    @og.exporter("slips.csv", "成绩条", "text/csv")          # 成绩页自动多一个按钮
    def slips(ctx):
        return "\n".join(f"{r['name']},{r['low'] if not r['pending'] else '未定'}" for r in ctx.results()["rows"])
```

`open-grade plugin new 名字` 生成模板，`open-grade plugin check 文件` 自检。写好后给仓库加上 [`open-grade-plugin`](https://github.com/topics/open-grade-plugin) 标签，大家就能搜到。详见 [插件开发](docs/插件开发.md)。

**这些活也等人来接：**

| 想做的 | 从哪里入手 | 难度 |
|---|---|---|
| 错题单、学校成绩单模板、更多模型协议 | 写插件 | ★ |
| 扫二维码或条形码认学生 | 写插件，`og.identifier` | ★★ |
| 英文等其他语言的界面 | `static/` | ★★ |
| 填涂选择题直接读，不花模型的钱 | 写插件，`og.judge` | ★★ |
| 本机小模型认手写，数据完全不出电脑 | 写插件，`og.judge` 或 `og.identifier` | ★★★ |
| 一场考试里的 A/B 卷、选做题 | `rubric.py`、`merge.py` | ★★★ |
| 判分准确率的公开评测集（合成或已授权数据） | `tools/` | ★★★ |

```bash
git clone https://github.com/fade2373/open-grade && cd open-grade
uv sync && uv run open-grade --demo      # 启动
uv run pytest && uv run ruff check      # 检查，用本机假模型，不花钱
```

后端是 Python + FastAPI，前端是原生 JavaScript，没有构建步骤，改完刷新就能看到。改界面先看 [界面规范](docs/界面规范.md)。先看 [架构说明](docs/架构说明.md) 和 [参与指南](CONTRIBUTING.md)，用 AI 编程助手的让它读 [AGENTS.md](AGENTS.md)。

## 许可：不可商用

采用 [PolyForm Noncommercial 1.0.0](LICENSE)，源码公开，**禁止商业使用**。

- ✅ 老师个人使用，学校等教育机构使用，学习、研究、修改，在非商业前提下分享
- ❌ 拿去卖、做成收费服务、放进商业产品

需要商业授权请先通过 Issues 联系。以上是简要说明，以 LICENSE 原文为准。

演示卷的题目自编、学生虚构，手写字由开源字体 Long Cang、Zhi Mang Xing、Ma Shan Zheng（SIL OFL）合成。
