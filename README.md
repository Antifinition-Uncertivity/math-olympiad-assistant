# 数鲸助手

面向数学竞赛生的本地 AI 助手：**分级提示、真题检索、原创命题**，内置定理/思想方法词表，自动调用 DeepSeek API。

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

![分级提示界面](docs/screenshot-hint.png)

## 功能

### 1. 分级提示

- 输入题目：**上传图片**（自动使用支持视觉的 `deepseek-flash`），或**手动输入文字**（支持 LaTeX）。
- 三个提示层级，可以**反复点击**：
  - **提示用到的定理**：给出最可能用到的定理/引理，并说明为什么可能用到；
  - **提示思路**：给出解题方向或关键切入点；
  - **提示答案**：给出最终答案和关键验证点。
- 同一按钮每点一次都会要求模型在已有提示基础上**更进一步**，并把之前的提示一起发给模型避免重复。
- 「用到的定理」会优先使用 `data/keywords.json` 词表中的标准名称，保证术语统一。
- 题目修改后再点提示，会自动清空旧提示，避免提示与题目不匹配。
- 可选「识别图片文字」：先把图片转成可编辑的文本，方便校对和修改。

### 2. 真题检索与原创

![检索与原创界面](docs/screenshot-original.png)

- 输入至多 **3 个定理**、**2 个数学思想**，例如「数学归纳法」「反证法」「构造法」。
- **检索真题**：从 `data/problems.json` 题库中，先按关键词/标签粗排候选，再交给 DeepSeek 做相关度精排，返回最相关的题目。
- **原创题**：让 DeepSeek 根据关键词原创一道题，难度可选「联赛简单 / 联赛中等 / 联赛压轴 / CMO简单 / CMO中等 / CMO压轴 / CTST中等 / CTST压轴」或自定义。
- 检索结果和原创题都会给出答案与解析（原创题还附带自检说明），答案默认折叠。

### 3. 关键词表

![关键词表界面](docs/screenshot-keywords.png)

- 内置 **38 个思想方法 + 187 个著名定理**，可按类型、分类筛选，支持中英文搜索。
- 「检索与原创」的定理/数学思想输入框会从词表自动补全。
- 点击任意词条的「填入」，自动跳到「检索与原创」并填入第一个空输入框。
- 分级提示会把整张词表作为标准名称参考发给模型；检索时用词表中的中文名/英文名扩展题库标签匹配。

## 界面截图说明

README 中部分截图使用本地 mock 数据生成，仅用于展示界面；实际使用时显示的是 DeepSeek 返回的内容。

## 快速开始

### 1. 准备

- Python **3.10 或更高版本**（后端只使用 Python 标准库，不需要 `pip install`）
- 一个 DeepSeek API Key：[platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys)

### 2. 获取代码

```bash
git clone https://github.com/<你的用户名>/math-olympiad-assistant.git
cd math-olympiad-assistant
```

### 3. 配置 API Key

有两种方式，任选其一：

**方式 A（推荐给其他使用者）：在页面里填写**

启动程序后，打开页面右上角的「设置」，把你的 Key 填进「你的 DeepSeek API Key」，点「保存 Key」。

- Key 只保存在当前浏览器的 `localStorage` 中；
- 每次请求通过 `X-DeepSeek-Key` 请求头发送给本地后端，后端再转发给 DeepSeek；
- 不会写入项目文件，也不会进入 Git 仓库；
- 页面里填写的 Key 优先于 `.env` 中的 Key。

**方式 B（本地 `.env`）：适合自己长期使用**

复制 `.env.example` 为 `.env`，填入你的 Key：

```bash
cp .env.example .env
```

```dotenv
DEEPSEEK_API_KEY=sk-你的密钥
```

> `.env` 已经被 `.gitignore` 忽略，**不要把 API Key 提交到 GitHub**，也不要把 Key 发给别人。

### 4. 启动

- **Windows**：双击 `start.bat`；
- **macOS / Linux**：`./start.sh`；
- 或者手动运行：

```bash
python server.py --open
```

然后浏览器会打开 <http://127.0.0.1:8000>（未自动打开时手动访问即可）。

> 启动脚本会优先使用 `py -3` / `python3`。如果提示找不到 Python，请先安装 Python 3.10+ 并勾选「Add to PATH」。

## 使用说明

### 分级提示

1. 粘贴题目文字，或上传题目图片；
2. 点击「提示用到的定理」「提示思路」「提示答案」中的任意一个；
3. 需要更多帮助就再点一次同一个按钮。

「提示答案」给的是**最终答案 + 关键验证点**，不是完整证明。如果希望答案层级直接给完整解答，可以修改 `prompts.py` 里对应的提示词。

### 检索真题

1. 在「定理」和「数学思想」里输入关键词（分别最多 3 个、2 个）；
2. 选择检索数量；
3. 点击「检索真题」。

程序会把题库中文/英文关键词做标准化（忽略空白、大小写），先按标签和题干做粗排，再由 DeepSeek 从候选题目中挑选最相关的若干道。如果模型认为没有相关题目，会返回空结果，而不是强行凑数。

### 原创题

1. 输入关键词；
2. 选择难度（或自定义输入难度要求）；
3. 点击「生成原创题」。

原创题由 AI 生成，**并非题库中的真题**，也没有经过人工审核；题目条件或答案可能有误，请自行验算后再使用。

## 题库格式

题库文件是 `data/problems.json`，内容是一个 JSON 数组（也支持 `{"problems": [...]}` 形式）。每道题的结构如下：

```json
{
  "id": "imo-2024-p1",
  "title": "题目标题（可选）",
  "statement": "完整题目，支持 LaTeX",
  "answer": "最终答案（可选，但建议提供）",
  "solution": "解析（可选）",
  "source": "IMO 2024",
  "year": "2024",
  "difficulty": "联赛压轴",
  "theorems": ["数学归纳法"],
  "ideas": ["构造法"]
}
```

字段说明：

| 字段 | 是否必填 | 说明 |
| --- | --- | --- |
| `id` | 建议 | 题目唯一标识，不填会自动生成 |
| `statement` | **必填** | 题干（不含 `statement` 的条目会被忽略） |
| `title` | 可选 | 简短标题 |
| `answer` / `solution` | 可选 | 答案与解析，会显示在「查看答案与解析」中 |
| `source` / `year` / `difficulty` | 可选 | 来源、年份、难度，用于展示 |
| `theorems` | 可选 | 该题用到的定理标签，用于粗排 |
| `ideas` | 可选 | 该题用到的数学思想标签，用于粗排 |

注意：

- 项目自带 `data/problems.json` 里的 6 道题是**自编示例题**，只用于演示，不是真题；请替换成你自己的题库。
- 标签越准确，检索效果越好。`theorems` 和 `ideas` 会同时参与关键词匹配，模型也会阅读题干进行精排。
- 目前只支持 JSON 题库。如果你的题库是 Word / Excel / PDF，需要先转换成上述 JSON（转换脚本可以根据你提供的文件格式再补充）。

## 定理与思想方法词表

词表文件是 `data/keywords.json`，结构如下：

```json
{
  "methods": [
    { "name": "数学归纳法", "en": "Mathematical Induction" }
  ],
  "theorems": [
    {
      "name": "柯西不等式",
      "en": "Cauchy–Bunyakovsky–Schwarz Inequality",
      "category": "不等式",
      "year": "1821"
    }
  ]
}
```

- `methods`：数学思想/方法，界面里对应「数学思想」输入框；
- `theorems`：著名定理，界面里对应「定理」输入框；
- 当前共 **225 条**（思想方法 38 条、定理 187 条），分类包括思想方法、平面几何、不等式、多项式、数论、组合、图论、组合几何；
- 这是**数据文件**，不是模型权重：增删改后刷新页面即可生效，不需要训练，也不需要 GPU；
- 分级提示会把这份词表作为「标准名称词表」放进提示词，因此修改后会影响模型给出的定理名称；
- 词表由用户提供的截图整理而来。截图里没有展开「概率」分类的定理，如有需要可以按同样格式自行补充；发现笔误也可以直接改这个文件。

## 配置项

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 空 | 可选。服务端默认 Key；留空时让每个使用者在页面「设置」里填自己的 Key |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 默认模型，可在界面设置里切换 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | API 地址 |
| `DEEPSEEK_THINKING` | `1` | 默认是否开启深度思考；`0` 关闭 |
| `HOST` | `127.0.0.1` | 监听地址 |
| `PORT` | `8000` | 端口 |

模型选择：

- `deepseek-flash`：更快、更便宜，**支持图片输入**；
- `deepseek-v4-pro`：数学能力更强，**仅支持文本**。

图片题会自动切换到支持视觉的 `deepseek-flash`。费用按 DeepSeek 官方价格从你的 API Key 账户扣除；深度思考会消耗更多 token，界面里可以随时关闭。

> 如果 `.env` 里没有 Key，程序也能正常启动：使用者只需在页面「设置」里填写自己的 Key 即可。这样发布给别人使用时，不需要把你的 Key 发给对方。

> 模型名称来自 DeepSeek 当前官方文档；如果官方更新了模型名，可在 `config.py` 的 `MODELS` 中修改。

## 项目结构

```text
math-olympiad-assistant/
├── server.py              # 本地 Web 服务（HTTP 接口 + 静态文件）
├── deepseek_client.py     # DeepSeek Chat Completions 客户端
├── prompts.py             # 所有提示词（分级提示/识别/检索/原创）
├── bank.py                # 题库读取、关键词打分、候选合并
├── keywords.py            # 定理/思想方法词表：读取、别名匹配、提示词参考
├── config.py              # 配置项与 .env 读取
├── web/
│   ├── index.html         # 页面
│   ├── app.js             # 前端逻辑（提示、图片、检索、原创、渲染）
│   ├── styles.css         # 样式
│   ├── favicon.ico        # 浏览器标签页图标
│   ├── assets/
│   │   └── logo.png       # 页头图标（数鲸助手）
│   └── vendor/katex/      # 本地 KaTeX（离线渲染公式，MIT License）
├── data/
│   ├── problems.json      # 题库（含 6 道自编示例题）
│   └── keywords.json      # 定理与思想方法词表（225 条）
├── tests/
│   └── test_app.py        # 用 mock DeepSeek 做的接口测试
├── docs/                  # 截图
├── .env.example           # 配置示例
├── start.bat / start.sh   # 启动脚本
└── README.md
```

## 测试

测试使用本地 mock 的 DeepSeek 服务，不需要真实 API Key：

```bash
python -m unittest discover -s tests -v
```

## 部署 / 分享给其他竞赛生

本项目是**本地 Web 应用**，不是纯静态网站：

- **GitHub Pages 不能直接运行它**：调用 DeepSeek 需要一个后端来保管 API Key，而且浏览器直接请求 DeepSeek API 会遇到跨域限制。
- 其他同学最简单的使用方式：`git clone` 仓库 → 运行 `python server.py` → 打开页面，在「设置」里填写自己的 Key。不需要修改 `.env`。
- 也可以让同学在自己的机器上填 `.env`，两者都支持；页面里填写的 Key 优先。
- 如果想部署到公网服务器：把项目放到支持 Python 的服务器/平台，把 `HOST` 设为 `0.0.0.0`。如果你希望每个访问者用自己的 Key，**不要**在服务器上设置 `DEEPSEEK_API_KEY`；如果希望所有人共用你的 Key，再设置环境变量，并自行评估费用和访问控制。
- 公网使用时建议通过 HTTPS 访问，并自行加上登录或访问控制；**不要**把 Key 写进代码或提交到仓库。
- 如果只是想让同学体验界面，本机运行后把页面截图给对方即可；真正的 API 调用仍然发生在每个人自己的电脑上。

## 隐私与安全

- 服务端 `.env` 中的 Key 只保存在本机，不会发送到前端页面，也不会写入日志。
- 页面「设置」中填写的 Key 保存在当前浏览器的 `localStorage` 中；每次请求通过 `X-DeepSeek-Key` 发送给本地后端，再由后端转发给 DeepSeek，不会被写入服务端文件或日志。
- 如果你把服务部署到公网，访问者的 Key 会经过你的服务器转发给 DeepSeek；请使用 HTTPS，并只在自己信任的部署环境中使用。
- 程序不包含任何第三方统计或遥测。
- 题目文字、图片会发送给 DeepSeek API 用于生成提示/检索/原创；请勿输入你无权提交的敏感内容。
- 提示历史只保存在当前浏览器页面内存中，刷新页面即清空。
- 若把服务暴露到公网，请增加登录或访问控制；默认只监听本机 `127.0.0.1`。

## 已知限制与后续计划

- 题库目前为 JSON 格式，暂未内置 Word/Excel/PDF 导入；需要的话可以后续补充转换脚本。
- 定理词表按用户提供的截图整理，未包含截图中未展开的「概率」分类；个别译名可能有笔误，请以 `data/keywords.json` 为准并自行修改。
- 暂未自动访问 AoPS 题库（AoPS 有人机验证，且题目版权归原赛事/AoPS 所有；建议使用你自备的题库）。
- 原创题未经人工审核，可能存在问题，请自行验算。
- 公式渲染使用项目内置的 KaTeX（`web/vendor/katex`），不依赖 CDN；断网时依然可以渲染公式。
- 界面中的「深度思考」由 DeepSeek 的 `thinking` 参数控制；思考过程不会显示在页面上。

## 许可证

[MIT](LICENSE)

## 免责声明

本工具仅供学习与教学辅助使用。AI 生成的分级提示、检索结果、原创题和解答可能存在错误或遗漏，使用前请自行验证。题目版权归原赛事或原作者所有，请遵守相应来源的使用条款。
