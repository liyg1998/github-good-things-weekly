#!/usr/bin/env python3
"""Fetch public GitHub candidates and prepare a readable weekly page dataset."""
import base64
import html
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen

OUT = os.environ.get('WEEKLY_DATA_FILE', os.path.join(os.path.dirname(__file__), 'data.json'))
TOKEN = os.environ.get('GITHUB_TOKEN', '')
SEARCHES = [
    ('AI 与 Agent', 'topic:agent OR topic:llm stars:>500 pushed:>=2025-12-01'),
    ('工作效率', 'topic:productivity stars:>300 pushed:>=2025-12-01'),
    ('Windows 工具', 'windows automation language:PowerShell stars:>100 pushed:>=2025-12-01'),
    ('文件与资料', 'OCR OR file-management stars:>300 pushed:>=2025-12-01'),
    ('自托管与生活', 'topic:self-hosted stars:>1000 pushed:>=2025-12-01'),
]
REASONS = {
    'AI 与 Agent': '关注 AI 助手、Agent 或大模型应用，可能对自动化与开发流程有参考价值；具体能力以项目文档为准。',
    '工作效率': '围绕任务、知识整理或流程效率，适合看看能否减少重复操作；先确认使用方式和数据保存位置。',
    'Windows 工具': '面向 Windows 自动化或桌面工作流；查看截图、运行要求和是否需要管理员权限。',
    '文件与资料': '涉及文件处理、资料检索或 OCR；可重点判断能否解决现有整理与搜索中的具体问题。',
    '自托管与生活': '可用于个人服务器、家庭服务或自托管；部署前需评估维护、备份、身份验证和公网暴露风险。',
}
CHECKS = {
    'AI 与 Agent': '确认支持的模型和 API、数据是否发送到第三方、运行成本及工具权限。',
    '工作效率': '确认功能是否覆盖你的实际流程、是否支持 Windows、数据导入导出和同步方式。',
    'Windows 工具': '确认 Windows 版本、管理员权限需求、安装来源和卸载方式。',
    '文件与资料': '确认支持的文件类型、批量限制、是否会覆盖原文件及数据是否上传。',
    '自托管与生活': '确认 Docker/运行时要求、备份恢复方式、认证配置、开放端口和维护频率。',
}
PURPOSE_ZH = {
    'fleschutz/PowerShell': '收集了 600 多个独立 PowerShell 脚本，涵盖命令行、SSH 远程管理、自动化任务和学习示例。使用前应逐个检查脚本的权限与副作用。',
    'Bananz0/GalaxyBookEnabler': '帮助非三星 Windows 电脑安装或启用部分 Galaxy Book 生态应用，例如 Quick Share 和 Samsung Notes；需先确认设备兼容性以及安装过程对系统设置的影响。',
    'EUCPilots/evergreen-module': '用于查询常见 Windows 应用的最新版本号和下载地址，方便自动构建系统镜像或维护 Intune、ConfigMgr 软件清单。',
    'affaan-m/ECC': '为 Claude Code、Codex、OpenCode、Cursor 等代码助手提供工程工作流配置，包括技能、记忆、安全规则和先研究再开发的流程。',
    'ohmyzsh/ohmyzsh': '管理 Zsh 终端配置的框架，提供主题和插件来扩展命令行体验；主要适合 macOS、Linux 或 WSL 用户。',
    'excalidraw/excalidraw': '手绘风格的在线白板，可绘制流程图、草图和线框图，支持协作；也能把编辑器嵌入其他应用。',
    'PaddlePaddle/PaddleOCR': '从图片和 PDF 识别文字并分析文档版面，可提取表格等结构化内容，输出 Markdown 或 JSON，支持多种语言。',
    'opendatalab/MinerU': '解析 PDF、扫描件和 Office 文档，提取文字、版面、表格与公式并输出 Markdown 或 JSON，便于检索和后续 AI 处理。',
    'tesseract-ocr/tesseract': '开源 OCR 引擎及命令行工具，可从图片中识别文字；需要另行准备所需语言的训练数据。',
    'awesome-selfhosted/awesome-selfhosted': '按类别整理可自行部署的免费软件目录，涵盖备份、笔记、媒体和网络服务等；它是项目索引，不是单一软件。',
    'n8n-io/n8n': '通过可视化流程连接不同服务，也能加入代码和 AI 步骤；可选择自托管或云端运行，适合自动化重复工作。',
    'Significant-Gravitas/AutoGPT': '提供面向研究、内容等任务的 AI 助手与工作流，可配置角色和连接服务；使用时需考虑模型费用、数据流向和工具权限。',
}
PURPOSE_FALLBACK_ZH = {
    'AI 与 Agent': '面向 AI 助手或 Agent 工作流，可进一步查看模型接入方式、自动执行能力、数据流向和 API 成本。',
    '工作效率': '围绕工作效率、知识整理或开发流程，可结合项目文档判断它能否解决具体的重复操作。',
    'Windows 工具': '面向 Windows 自动化或桌面管理；试用前应核实系统版本、权限要求和安装来源。',
    '文件与资料': '涉及文件处理、文档解析或 OCR；可重点查看支持的格式、批量能力和数据处理方式。',
    '自托管与生活': '适用于自托管、个人服务器或家庭服务场景；部署前应评估维护、备份、身份验证和公网暴露风险。',
}

def api(url):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'github-weekly-curator'}
    if TOKEN:
        headers['Authorization'] = 'Bearer ' + TOKEN
    with urlopen(Request(url, headers=headers), timeout=25) as res:
        return json.load(res)

def clean_markdown(text):
    lines=[]
    for line in text.splitlines():
        s=line.strip()
        if not s or s.startswith(('```','![','<','|','[!','<!--')):
            continue
        s=re.sub(r'^#{1,6}\s*','',s)
        s=re.sub(r'<[^>]*>', ' ', s)
        s=re.sub(r'\[([^]]+)\]\([^)]+\)',r'\1',s)
        s=re.sub(r'`([^`]+)`',r'\1',s)
        s=re.sub(r'[*_>#]','',s).strip()
        s=html.unescape(re.sub(r'\s+', ' ', s))
        if s and not s.startswith(('http://','https://')):
            lines.append(s)
        if len(' '.join(lines))>650:
            break
    return ' '.join(lines)[:700]

def readme_intro(full_name):
    try:
        data=api(f'https://api.github.com/repos/{full_name}/readme')
        raw=base64.b64decode(data.get('content','')).decode('utf-8','replace')
        return clean_markdown(raw)
    except Exception:
        return ''

def main():
    projects=[]; seen=set(); errors=[]
    for category, query in SEARCHES:
        try:
            data=api('https://api.github.com/search/repositories?q='+quote(query)+'&sort=stars&order=desc&per_page=10')
            accepted=0
            for r in data.get('items',[]):
                name=r['full_name']
                if name in seen or r.get('fork') or r.get('archived'):
                    continue
                seen.add(name); accepted+=1
                description=(r.get('description') or '').strip()
                intro=readme_intro(name)
                overview=description
                if intro and (not description or len(description)<60 or intro.lower() not in description.lower()):
                    overview=(description+' README 摘要：'+intro) if description else intro
                projects.append({
                    'category':category,'name':name,'url':r['html_url'],'description':description,
                    'overview':overview[:950],
                    'purposeZh':PURPOSE_ZH.get(name, PURPOSE_FALLBACK_ZH[category]),
                    'reason':REASONS[category],'checks':CHECKS[category],
                    'stars':r.get('stargazers_count',0),'updated':(r.get('pushed_at') or r.get('updated_at') or '')[:10],
                    'language':r.get('language') or '未注明','license':(r.get('license') or {}).get('spdx_id') or '未注明',
                    'topics':r.get('topics') or [],
                })
                if accepted>=3: break
        except Exception as e:
            errors.append(category+': '+type(e).__name__)
    projects.sort(key=lambda p:(p['category'], -p['stars']))
    payload={'updatedAt':datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),'projects':projects,'warnings':errors,
             'disclaimer':'候选由 GitHub 公共搜索结果生成，README 摘要用于快速了解，不代表安全审计或实际安装测试。'}
    with open(OUT,'w',encoding='utf-8') as f:
        json.dump(payload,f,ensure_ascii=False,indent=2)
    print(f"UPDATED projects={len(projects)} warnings={len(errors)}")
    if len(projects)<5:
        raise SystemExit('Not enough candidate projects; refusing to publish a thin digest.')

if __name__=='__main__':
    main()
