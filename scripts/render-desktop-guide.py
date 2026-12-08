"""Render the self-contained desktop help (authoring dependency: markdown-it-py 4)."""
from pathlib import Path
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = MarkdownIt('commonmark').enable('table')
    sections = []
    for lang, name in [('en', 'desktop-runtime-setup.md'), ('zh', 'desktop-runtime-setup.zh-CN.md')]:
        content = (ROOT / 'docs' / name).read_text(encoding='utf-8')
        # Relative documentation links remain useful when copied into a portable package.
        for target in ('desktop-runtime-setup.md', 'desktop-runtime-setup.zh-CN.md', 'desktop-standalone.md'):
            content = content.replace('](' + target + ')', '](https://github.com/ChenGrogu/BioPack/blob/v0.8.5-dev.20/docs/' + target + ')')
        sections.append('<section id="' + lang + '"' + (' hidden' if lang == 'zh' else '') + '>' + parser.render(content) + '</section>')
    html = '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>BioPack Desktop — Setup guide</title>
<style>body{font:17px/1.65 Arial,"Microsoft YaHei",sans-serif;color:#233632;max-width:1000px;margin:32px auto;padding:0 24px}h1{font-size:30px;line-height:1.25}h2{font-size:24px;margin-top:36px}pre{padding:18px;background:#f3f6f5;overflow:auto;border-radius:5px;font-size:15px;line-height:1.5}code{overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:15px}td,th{border:1px solid #d5dfdc;padding:10px;text-align:left;vertical-align:top}a{color:#126c58}nav{display:flex;gap:10px;justify-content:space-between;align-items:center;border-bottom:1px solid #dde5e2;padding-bottom:18px}button{font:inherit;padding:7px 16px;background:white;color:#126c58;border:1px solid #126c58;border-radius:4px;cursor:pointer}button[aria-pressed=true]{background:#126c58;color:white}[hidden]{display:none}</style>
<nav><strong>BioPack Desktop</strong><div><button id="btn-en" aria-pressed="true" onclick="language('en')">English</button> <button id="btn-zh" aria-pressed="false" onclick="language('zh')">中文</button></div></nav>
<p id="intro-en">Extract the full portable ZIP and open <strong>BioPack.exe</strong>. The workbench runs in its own window. Closing the window keeps submitted jobs running. Use <strong>BioPack → Stop local service and exit</strong> to stop an idle service.</p>
<p id="intro-zh" hidden>完整解压 ZIP，双击 <strong>BioPack.exe</strong>。工作台在独立窗口中使用，关闭窗口后已提交的任务继续运行。停止空闲后台请使用 <strong>BioPack → Stop local service and exit</strong>。</p>
''' + '\n'.join(sections) + '''
<script>function language(lang){for(const key of ['en','zh']){document.getElementById(key).hidden=key!==lang;document.getElementById('intro-'+key).hidden=key!==lang;document.getElementById('btn-'+key).setAttribute('aria-pressed',String(key===lang))}document.documentElement.lang=lang==='zh'?'zh-CN':'en'}</script></html>'''
    (ROOT / 'docs/desktop-standalone.html').write_text(html, encoding='utf-8')


if __name__ == '__main__':
    main()
