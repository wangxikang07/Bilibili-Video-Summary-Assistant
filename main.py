"""
B站视频总结助手 - 图形界面
基于 tkinter 的桌面应用，支持 Markdown 渲染
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import threading
import re
import sys
import os

# 确保能导入同级模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import load_config, save_config, summarize


# =============================================================================
# Markdown 渲染器（tkinter Text 控件原生渲染）
# =============================================================================

class MarkdownRenderer:
    """在 tkinter.Text 中渲染 Markdown 文本"""

    # 行级正则
    RE_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
    RE_BULLET = re.compile(r"^[-*]\s+(.+)$")
    RE_NUMBERED = re.compile(r"^(\d+)[.、]\s+(.+)$")
    RE_QUOTE = re.compile(r"^>\s+(.+)$")
    RE_HR = re.compile(r"^-{3,}$")
    # 行内正则
    RE_BOLD = re.compile(r"\*\*(.+?)\*\*")
    RE_ITALIC = re.compile(r"\*(.+?)\*")

    def __init__(self, text_widget):
        self.widget = text_widget
        self._setup_tags()

    def _setup_tags(self):
        w = self.widget

        w.tag_config("h1", font=("微软雅黑", 14, "bold"), spacing1=8, spacing3=6)
        w.tag_config("h2", font=("微软雅黑", 12, "bold"), spacing1=6, spacing3=4)
        w.tag_config("h3", font=("微软雅黑", 11, "bold"), spacing1=4, spacing3=3)
        w.tag_config("h4", font=("微软雅黑", 10, "bold"), spacing1=3, spacing3=2)
        w.tag_config("h5", font=("微软雅黑", 10, "bold"), spacing1=2, spacing3=1)
        w.tag_config("h6", font=("微软雅黑", 10, "bold"), spacing1=2, spacing3=1)

        w.tag_config("bold", font=("微软雅黑", 10, "bold"))
        w.tag_config("italic", font=("微软雅黑", 10, "italic"))

        w.tag_config("body", font=("微软雅黑", 10), spacing1=2, spacing2=1)
        w.tag_config("list_item", font=("微软雅黑", 10), lmargin1=20, lmargin2=30, spacing1=1)
        w.tag_config("quote", font=("微软雅黑", 10, "italic"), foreground="#666",
                     lmargin1=16, lmargin2=16, spacing1=2)
        w.tag_config("hr", foreground="#ccc", font=("微软雅黑", 8))
        w.tag_config("title", font=("微软雅黑", 16, "bold"), spacing1=4, spacing3=12,
                     foreground="#1a1a1a")
        w.tag_config("code", font=("Consolas", 9), background="#f5f5f5",
                     lmargin1=12, lmargin2=12, spacing1=1)

    def render(self, markdown_text, title_prefix=""):
        """清空并渲染整个 markdown 文本"""
        w = self.widget
        w.delete("1.0", tk.END)

        if title_prefix:
            w.insert("end", title_prefix, "title")
            w.insert("end", "\n")

        lines = markdown_text.split("\n")
        for i, line in enumerate(lines):
            self._render_line(line)
            # 段落间距（空行不加多余换行）
            if i < len(lines) - 1:
                pass  # _render_line 内部处理了换行

    def _render_line(self, line):
        w = self.widget
        stripped = line.strip()

        if not stripped:
            w.insert("end", "\n")
            return

        # ---- 标题 ----
        m = self.RE_HEADING.match(stripped)
        if m:
            level = len(m.group(1))
            tag = {1: "h1", 2: "h2", 3: "h3", 4: "h4", 5: "h5", 6: "h6"}.get(level, "h6")
            w.insert("end", m.group(2) + "\n", tag)
            return

        # ---- 分割线 ----
        if self.RE_HR.match(stripped):
            w.insert("end", "─" * 50 + "\n", "hr")
            return

        # ---- 引用 ----
        m = self.RE_QUOTE.match(stripped)
        if m:
            self._insert_inline(m.group(1), "quote")
            w.insert("end", "\n")
            return

        # ---- 无序列表 ----
        m = self.RE_BULLET.match(stripped)
        if m:
            self._insert_inline("• " + m.group(1), "list_item")
            w.insert("end", "\n")
            return

        # ---- 有序列表 ----
        m = self.RE_NUMBERED.match(stripped)
        if m:
            self._insert_inline(m.group(1) + ". " + m.group(2), "list_item")
            w.insert("end", "\n")
            return

        # ---- 普通段落（带行内格式） ----
        if stripped.startswith("```"):
            return  # 忽略代码块标记行
        self._insert_inline(line, "body")
        w.insert("end", "\n")

    def _insert_inline(self, text, base_tag):
        """插入一段文本，处理行内的 **加粗** 和 *斜体*"""
        w = self.widget

        # 用分隔法处理：将文本按 ** 和 * 分割，交替判断
        # 先处理 **bold**，再处理 *italic*
        parts = self._split_inline(text)
        for segment, style in parts:
            if style == "bold":
                w.insert("end", segment, "bold")
            elif style == "italic":
                w.insert("end", segment, "italic")
            else:
                w.insert("end", segment, base_tag)

    def _split_inline(self, text):
        """将文本分割为 [(text, style), ...] 列表"""
        result = []
        # 第一步：提取 **bold**
        parts = re.split(r"(\*\*.*?\*\*)", text)
        for part in parts:
            if part.startswith("**") and part.endswith("**"):
                result.append((part[2:-2], "bold"))
            else:
                # 第二步：在非粗体部分提取 *italic*
                sub_parts = re.split(r"(\*.*?\*)", part)
                for sub in sub_parts:
                    if sub.startswith("*") and sub.endswith("*"):
                        result.append((sub[1:-1], "italic"))
                    else:
                        result.append((sub, "normal"))
        return result


# =============================================================================
# 设置对话框
# =============================================================================

class SettingsDialog:
    """配置对话框（API 配置 + B站 Cookie）"""

    def __init__(self, parent):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("配置")
        self.dialog.geometry("560x380")
        self.dialog.minsize(560, 380)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.dialog.resizable(False, False)

        config = load_config()

        # ============ 区域 1: API 配置 ============
        api_frame = ttk.LabelFrame(self.dialog, text="DeepSeek API 配置", padding=10)
        api_frame.pack(fill="x", padx=14, pady=(14, 6))

        tk.Label(api_frame, text="API Key:", font=("", 10)).pack(anchor="w")
        self.key_entry = tk.Entry(api_frame, width=65)
        self.key_entry.pack(fill="x", pady=(2, 8))
        self.key_entry.insert(0, config.get("api_key", ""))
        self.key_entry.config(show="*")

        tk.Label(api_frame, text="模型名称:", font=("", 10)).pack(anchor="w")
        self.model_entry = tk.Entry(api_frame, width=65)
        self.model_entry.pack(fill="x", pady=(2, 0))
        self.model_entry.insert(0, config.get("model", "deepseek-chat"))

        # ============ 区域 2: B站 Cookie ============
        bili_frame = ttk.LabelFrame(self.dialog, text="B站 Cookie 配置（可选）", padding=10)
        bili_frame.pack(fill="x", padx=14, pady=(8, 4))

        tk.Label(bili_frame, text="SESSDATA:", font=("", 10)).pack(anchor="w")
        self.cookie_entry = tk.Entry(bili_frame, width=65)
        self.cookie_entry.pack(fill="x", pady=(2, 4))
        self.cookie_entry.insert(0, config.get("bili_cookie", ""))

        help_text = (
            "配置后可以获取 B 站 AI 智能字幕，让总结更准确。\n"
            "获取方法：浏览器登录 bilibili.com → F12 → Application → Cookies\n"
            "→ bilibili.com → 复制 SESSDATA 的值"
        )
        help_label = tk.Label(
            bili_frame,
            text=help_text,
            font=("", 9),
            fg="#666",
            justify="left",
            anchor="w",
        )
        help_label.pack(fill="x")

        # ============ 按钮 ============
        btn_frame = tk.Frame(self.dialog)
        btn_frame.pack(pady=(12, 0))
        tk.Button(btn_frame, text="保存", width=10, command=self.save).pack(
            side="left", padx=6
        )
        tk.Button(btn_frame, text="取消", width=10, command=self.dialog.destroy).pack(
            side="left", padx=6
        )

        # 居中
        self.dialog.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_x(), parent.winfo_y()
        dw, dh = self.dialog.winfo_width(), self.dialog.winfo_height()
        x = px + (pw - dw) // 2
        y = py + (ph - dh) // 2
        self.dialog.geometry(f"+{x}+{y}")

    def save(self):
        key = self.key_entry.get().strip()
        model = self.model_entry.get().strip()
        cookie = self.cookie_entry.get().strip()

        if not key:
            messagebox.showwarning("警告", "API Key 不能为空", parent=self.dialog)
            return
        if not model:
            messagebox.showwarning("警告", "模型名称不能为空", parent=self.dialog)
            return

        save_config(key, model, cookie)
        messagebox.showinfo("成功", "配置已保存", parent=self.dialog)
        self.dialog.destroy()


# =============================================================================
# 主窗口
# =============================================================================

class MainApplication:
    """主窗口"""

    def __init__(self, root):
        self.root = root
        self.root.title("B站视频总结助手")
        self.root.geometry("860x680")
        self.root.minsize(600, 450)

        # 加载配置
        self.config = load_config()

        # 累积的原始 Markdown 文本（用于最终渲染）
        self._raw_markdown = ""

        # 菜单栏
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        settings_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="设置", menu=settings_menu)
        settings_menu.add_command(label="API / Cookie 配置", command=self.open_settings)
        settings_menu.add_separator()
        settings_menu.add_command(label="退出", command=self.root.quit)

        # 主区域
        main_frame = ttk.Frame(self.root, padding=14)
        main_frame.pack(fill="both", expand=True)

        # ---- 输入区域 ----
        input_frame = ttk.LabelFrame(main_frame, text="视频信息", padding=10)
        input_frame.pack(fill="x", pady=(0, 10))

        row1 = ttk.Frame(input_frame)
        row1.pack(fill="x")

        ttk.Label(row1, text="BV号:", font=("", 10)).pack(side="left")
        self.bv_entry = ttk.Entry(row1, width=28, font=("", 10))
        self.bv_entry.pack(side="left", padx=(6, 10))
        self.bv_entry.bind("<Return>", lambda e: self.start_summarize())

        self.summarize_btn = ttk.Button(
            row1, text="开始总结", command=self.start_summarize, width=12
        )
        self.summarize_btn.pack(side="left")

        cookie_status = "已配置" if self.config.get("bili_cookie") else "未配置"
        ttk.Label(
            row1,
            text=f"  B站Cookie: {cookie_status}",
            foreground="#888" if not self.config.get("bili_cookie") else "#2a2",
            font=("", 9),
        ).pack(side="left", padx=(10, 0))

        # ---- 状态栏 ----
        self.status_var = tk.StringVar(value="就绪 - 输入BV号后点击「开始总结」")
        status_bar = ttk.Label(
            main_frame, textvariable=self.status_var, relief="sunken", anchor="w"
        )
        status_bar.pack(fill="x", pady=(0, 6))

        # ---- 结果显示区 ----
        result_frame = ttk.LabelFrame(main_frame, text="总结结果", padding=6)
        result_frame.pack(fill="both", expand=True)

        self.result_text = scrolledtext.ScrolledText(
            result_frame,
            wrap="word",
            font=("微软雅黑", 10),
            relief="flat",
            borderwidth=0,
            padx=10,
            pady=8,
        )
        self.result_text.pack(fill="both", expand=True)

        # Markdown 渲染器
        self.md = MarkdownRenderer(self.result_text)

        # 右键菜单
        self._create_context_menu()

        # 初始检查 API 配置
        if not self.config.get("api_key"):
            self.root.after(500, self._warn_no_api_key)

    def _create_context_menu(self):
        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="复制", command=self._copy_selection)
        self.context_menu.add_command(label="全选", command=self._select_all)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="清空结果", command=self._clear_result)
        self.result_text.bind("<Button-3>", self._show_context_menu)

    def _show_context_menu(self, event):
        self.context_menu.tk_popup(event.x_root, event.y_root)

    def _copy_selection(self):
        try:
            text = self.result_text.selection_get()
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            pass

    def _select_all(self):
        self.result_text.tag_add("sel", "1.0", tk.END)

    def _clear_result(self):
        self.result_text.delete("1.0", tk.END)

    def _warn_no_api_key(self):
        result = messagebox.askyesno(
            "API 配置", "还未配置 API Key！\n是否现在进行配置？"
        )
        if result:
            self.open_settings()
            self.config = load_config()

    def open_settings(self):
        SettingsDialog(self.root)
        self.config = load_config()

        cookie_status = "已配置" if self.config.get("bili_cookie") else "未配置"
        color = "#2a2" if self.config.get("bili_cookie") else "#888"
        for child in self.summarize_btn.master.winfo_children():
            if isinstance(child, ttk.Label) and "Cookie" in child.cget("text"):
                child.config(text=f"  B站Cookie: {cookie_status}", foreground=color)

    def start_summarize(self):
        bvid = self.bv_entry.get().strip()
        if not bvid:
            messagebox.showwarning("警告", "请输入BV号")
            return

        if not self.config.get("api_key"):
            messagebox.showwarning(
                "警告", "请先在 「设置 → API / Cookie 配置」 中填写 API Key"
            )
            return

        self.summarize_btn.config(state="disabled")
        self.result_text.delete("1.0", tk.END)
        self._raw_markdown = ""
        self.status_var.set("准备中...")

        thread = threading.Thread(
            target=self._do_summarize, args=(bvid,), daemon=True
        )
        thread.start()

    def _do_summarize(self, bvid):
        """在线程中执行总结流程"""
        try:
            def on_status(msg):
                self.root.after(0, lambda: self.status_var.set(msg))

            def on_chunk(chunk):
                """流式写入：先存到缓冲区，同时追加原始文本到界面"""
                self._raw_markdown += chunk
                # 流式阶段插入原始文本（不解析，避免闪烁）
                self.root.after(0, lambda: self.result_text.insert(
                    tk.END, chunk, "body"
                ))
                self.root.after(0, lambda: self.result_text.see(tk.END))

            title, summary = summarize(
                bvid,
                self.config["api_key"],
                self.config["model"],
                bili_cookie=self.config.get("bili_cookie", ""),
                on_status=on_status,
                on_chunk=on_chunk,
            )

            # 完成后重新渲染为 Markdown
            def final_render():
                self.result_text.delete("1.0", tk.END)
                title_line = f"视频标题：{title}"
                self.md.render(self._raw_markdown, title_prefix=title_line)
                self.status_var.set("总结完成")

            self.root.after(0, final_render)

        except Exception as e:
            error_msg = str(e)

            def show_error():
                self.status_var.set("出错了")
                self.result_text.insert(tk.END, f"[错误] {error_msg}\n")
                messagebox.showerror(
                    "总结失败",
                    f"执行过程中出现错误：\n{error_msg}\n\n"
                    "可能的原因：\n"
                    "1. BV号格式不正确\n"
                    "2. 网络连接异常\n"
                    "3. 该视频无字幕且无简介（可配置B站Cookie获取AI字幕）\n"
                    "4. API Key 或模型名称配置有误",
                )

            self.root.after(0, show_error)
        finally:
            self.root.after(0, lambda: self.summarize_btn.config(state="normal"))


def main():
    root = tk.Tk()
    icon_file = os.path.join(os.path.dirname(__file__), "icon.ico")
    if os.path.exists(icon_file):
        try:
            root.iconbitmap(icon_file)
        except Exception:
            pass
    app = MainApplication(root)
    root.mainloop()


if __name__ == "__main__":
    main()
