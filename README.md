# B站视频总结助手

一个基于 DeepSeek API 的桌面应用，自动获取 B站 视频字幕并生成 AI 总结。

## 功能

- **输入 BV 号**，一键获取视频字幕和 AI 总结
- 支持 B站 CC 字幕和 **AI 智能字幕**（需配置 Cookie）
- 基于 **DeepSeek API** 生成结构化中文总结
- Markdown 格式渲染，清晰展示标题、章节、要点
- 流式输出，实时显示总结进度
- 支持长视频，自动调整内容截断阈值

## 使用方式

### 源码运行

```bash
pip install -r requirements.txt
python main.py
```

### 打包成 exe

```bash
python build.py
# 或双击 build.bat
```

打包后的 exe 文件位于 `dist/` 目录。

## 配置

首次运行需要配置 API Key。在 `api.txt` 中填写：

```ini
api_key=sk-your-deepseek-api-key
model=deepseek-chat
bili_cookie=你的B站SESSDATA  # 可选
```

也可在程序内通过 **设置 → API / Cookie 配置** 进行配置。

### 获取 B站 Cookie（可选）

配置 SESSDATA 后可以获取 B站 AI 智能字幕（没有 Cookie 只能获取 UP 主上传的 CC 字幕）：

1. 浏览器登录 [bilibili.com](https://www.bilibili.com)
2. 按 F12 打开开发者工具
3. 进入 Application → Cookies → bilibili.com
4. 复制 `SESSDATA` 的值

## 技术栈

- **Python** — tkinter 桌面 GUI
- **B站 API** — 视频信息、字幕、AI 小结接口（含 WBI 签名）
- **DeepSeek API** — 流式对话生成总结

## 项目结构

```
├── main.py          # 图形界面（tkinter）
├── core.py          # 核心逻辑（API 调用、字幕获取、总结生成）
├── build.py         # PyInstaller 打包脚本
├── build.bat        # 打包批处理
├── api.txt          # 配置文件（已忽略，不提交到 git）
├── api.txt.example  # 配置模板
└── requirements.txt # Python 依赖
```

## 注意事项

- 需要有效的 DeepSeek API Key
- 部分 B站 视频无字幕时无法生成总结（可配置 Cookie 获取 AI 字幕）
- exe 打包使用 PyInstaller，生成在 `dist/` 目录
