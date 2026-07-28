#!/usr/bin/env python3
"""
金域医学沈阳 · 云端兜底版日报 (Plan B)
用于 GitHub Actions 定时运行，电脑关机时保证日报不中断
每天 10:00 (UTC+8) 触发，仅当 Plan A 未推送时才补发
通过企业微信 webhook 推送文本版日报
"""

import os
import re
import json
import time
import hashlib
import requests
import traceback
from datetime import datetime, timedelta
from bs4 import BeautifulSoup


# ===== 配置 =====
WEBHOOK_KEY = os.environ.get("WECOM_WEBHOOK_KEY", "")
WEBHOOK_URL = f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={WEBHOOK_KEY}"

# 常量
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 辽宁省 14 个地级市 + 赤峰
TARGET_CITIES = [
    "沈阳", "大连", "鞍山", "抚顺", "本溪", "丹东", "锦州",
    "营口", "阜新", "辽阳", "盘锦", "铁岭", "朝阳", "葫芦岛",
    "赤峰"
]


# ===== 数据抓取 =====

def fetch_yfbzb_tenders():
    """从乙方宝抓取辽宁检验相关招标"""
    tenders = []
    try:
        # 乙方宝辽宁医院招标专区
        url = "https://m.yfbzb.com/zbzt/56/17/"
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.encoding = "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        # 查找招标列表
        items = soup.select(".bid-list-item, .tender-item, .list-item, li")
        for item in items[:30]:
            text = item.get_text(strip=True)
            # 筛选检验/病理/试剂/医共体相关
            keywords = ["检验", "病理", "试剂", "医共体", "外送", "委托", "检测"]
            if any(kw in text for kw in keywords):
                link = item.find("a")
                href = link.get("href", "") if link else ""
                if href and not href.startswith("http"):
                    href = "https://m.yfbzb.com" + href
                tenders.append({
                    "title": text[:80],
                    "source": "乙方宝",
                    "url": href
                })
    except Exception as e:
        print(f"[乙方宝] 抓取失败: {e}")
    return tenders


def fetch_ccgp_tenders():
    """从中国政府采购网抓取辽宁检验相关招标"""
    tenders = []
    try:
        # 辽宁政府采购网 - 更正公告/中标公告/采购公告
        urls = [
            "http://www.ccgp-liaoning.gov.cn/portalindex.do?method=goIndex",
            "http://www.ccgp.gov.cn/cggg/dfgg/",
        ]
        for url in urls:
            try:
                resp = requests.get(url, headers=HEADERS, timeout=15)
                resp.encoding = "utf-8"
                soup = BeautifulSoup(resp.text, "html.parser")
                items = soup.select("a[title], .list-group-item, li a")
                for item in items[:20]:
                    text = item.get_text(strip=True)
                    keywords = ["检验", "病理", "试剂", "医共体", "外送", "委托", "检测",
                                 "医院", "医疗"]
                    # 必须在辽宁或赤峰
                    if any(kw in text for kw in keywords) and \
                       any(city in text for city in TARGET_CITIES):
                        link = item.get("href", "")
                        tenders.append({
                            "title": text[:80],
                            "source": "政府采购网",
                            "url": link
                        })
            except Exception as e:
                print(f"[政府采购网] {url} 抓取失败: {e}")
    except Exception as e:
        print(f"[政府采购网] 整体抓取失败: {e}")
    return tenders


def fetch_qianlima_tenders():
    """从千里马招标网抓取"""
    tenders = []
    try:
        url = "https://ln.qianlima.com/"
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.encoding = "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")
        items = soup.select("a[title], .zb-item, .list-item")
        for item in items[:15]:
            text = item.get_text(strip=True)
            keywords = ["检验", "病理", "试剂", "医共体", "外送", "检测", "医院"]
            if any(kw in text for kw in keywords):
                link = item.get("href", "")
                tenders.append({
                    "title": text[:80],
                    "source": "千里马",
                    "url": link
                })
    except Exception as e:
        print(f"[千里马] 抓取失败: {e}")
    return tenders


def search_tenders():
    """通过搜索引擎搜索辽宁检验招标（兜底方案）"""
    tenders = []
    search_queries = [
        "辽宁 检验外送 招标 2026",
        "辽宁 委托检验 采购 2026",
        "辽宁 医共体 检验 招标 2026",
        "赤峰 检验 招标 2026",
    ]
    for query in search_queries:
        try:
            # 使用 Bing 搜索（无需 API key）
            url = f"https://www.bing.com/search?q={requests.utils.quote(query)}&setlang=zh-cn"
            resp = requests.get(url, headers=HEADERS, timeout=10)
            soup = BeautifulSoup(resp.text, "html.parser")
            results = soup.select(".b_algo h2 a, #b_results .b_algo a")
            for r in results[:5]:
                text = r.get_text(strip=True)
                link = r.get("href", "")
                if text and "辽宁" in text:
                    tenders.append({
                        "title": text[:80],
                        "source": "搜索引擎",
                        "url": link
                    })
        except Exception as e:
            print(f"[搜索] '{query}' 失败: {e}")
    return tenders


def deduplicate_tenders(tenders):
    """去重"""
    seen = set()
    result = []
    for t in tenders:
        key = t["title"][:30]
        if key not in seen:
            seen.add(key)
            result.append(t)
    return result


# ===== 消息推送 =====

def send_wecom_text(content):
    """发送企业微信文本消息"""
    data = {
        "msgtype": "text",
        "text": {
            "content": content
        }
    }
    try:
        resp = requests.post(WEBHOOK_URL, json=data, timeout=10)
        result = resp.json()
        if result.get("errcode") == 0:
            print(f"[推送成功] {content[:30]}...")
            return True
        else:
            print(f"[推送失败] {result}")
            return False
    except Exception as e:
        print(f"[推送异常] {e}")
        return False


def send_wecom_markdown(content):
    """发送企业微信 markdown 消息"""
    data = {
        "msgtype": "markdown",
        "markdown": {
            "content": content
        }
    }
    try:
        resp = requests.post(WEBHOOK_URL, json=data, timeout=10)
        result = resp.json()
        if result.get("errcode") == 0:
            print(f"[Markdown推送成功]")
            return True
        else:
            print(f"[Markdown推送失败] {result}")
            return False
    except Exception as e:
        print(f"[Markdown推送异常] {e}")
        return False


# ===== 日报生成 =====

def generate_report(tenders):
    """生成日报内容"""
    today = datetime.now().strftime("%Y年%m月%d日")
    weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][datetime.now().weekday()]

    lines = []
    lines.append(f"# 沈阳金域 · 每日情报日报")
    lines.append(f"## {today} {weekday}")
    lines.append(f"")
    lines.append(f"> ⚠️ **云端兜底版** — 电脑离线时由 GitHub Actions 自动生成")
    lines.append(f"> 数据来源：乙方宝 / 中国政府采购网 / 千里马招标网")
    lines.append(f"> 如需完整 AI 精编版（含政策+竞品+深度分析），请开机后联系小斗补发")
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # 招标信息汇总
    lines.append(f"## 📋 今日辽宁 · 检验相关招标动态")
    lines.append(f"")

    if tenders:
        lines.append(f"> 共抓取到 {len(tenders)} 条相关信息：")
        lines.append(f"")
        for i, t in enumerate(tenders[:15], 1):
            lines.append(f"{i}. **{t['title'][:60]}**")
            lines.append(f"   - 来源：{t['source']}")
            if t.get('url'):
                lines.append(f"   - [查看详情]({t['url']})")
            lines.append(f"")
    else:
        lines.append(f"> 今日未抓取到新的检验相关招标信息。")
        lines.append(f"> 可能原因：网站反爬/网络波动/今日无新公告。")
        lines.append(f"")

    lines.append(f"---")
    lines.append(f"")
    lines.append(f"## 💡 操作提示")
    lines.append(f"")
    lines.append(f"1. 以上为自动抓取的原始招标信息，可能存在遗漏或重复")
    lines.append(f"2. 请通过官方渠道（乙方宝/政府采购网）核实项目详情")
    lines.append(f"3. 对有投标意向的项目，建议登录乙方宝查看完整招标文件")
    lines.append(f"4. **开机后请手动触发「小斗」生成完整 AI 版日报**（含政策分析+竞品追踪+风险建议）")
    lines.append(f"")
    lines.append(f"> 金域医学沈阳 · 营销团队 · {today}")

    return "\n".join(lines)


# ===== 主流程 =====

def check_already_sent():
    """检查 Plan A 是否已经发送今日日报"""
    sent_file = "report_sent.txt"
    today = datetime.now().strftime("%Y-%m-%d")
    try:
        if os.path.exists(sent_file):
            with open(sent_file, "r") as f:
                sent_date = f.read().strip()
            if sent_date == today:
                print(f"[检查] Plan A 已在 {sent_date} 推送日报，跳过云端补发")
                return True
            else:
                print(f"[检查] 上次推送日期: {sent_date}，今日 {today} 未推送，继续执行")
        else:
            print(f"[检查] 未找到 report_sent.txt，继续执行")
    except Exception as e:
        print(f"[检查] 读取标记文件失败: {e}，继续执行（宁可重复不发不到）")
    return False


def main():
    print(f"\n{'='*60}")
    print(f"金域医学沈阳 · 云端日报脚本启动 (Plan B 兜底)")
    print(f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    if not WEBHOOK_KEY:
        print("[错误] 未设置 WECOM_WEBHOOK_KEY 环境变量！")
        return

    # Step 0: 检查 Plan A 是否已发送
    if check_already_sent():
        print("[跳过] 今日日报已由 Plan A 推送，Plan B 不执行")
        return

    # Step 1: 数据抓取
    print("[Step 1] 数据抓取...")
    all_tenders = []
    all_tenders.extend(fetch_yfbzb_tenders())
    all_tenders.extend(fetch_ccgp_tenders())
    all_tenders.extend(fetch_qianlima_tenders())
    all_tenders.extend(search_tenders())
    all_tenders = deduplicate_tenders(all_tenders)
    print(f"  >> 共抓取 {len(all_tenders)} 条招标信息（去重后）")

    # Step 2: 生成报告
    print("[Step 2] 生成报告...")
    report = generate_report(all_tenders)

    # Step 3: 推送
    print("[Step 3] 推送...")

    # 先尝试 Markdown 格式（更美观）
    # 如果 Markdown 发送失败（超长等），拆成文本消息
    success = send_wecom_markdown(report)
    if not success:
        print("  >> Markdown 推送失败，尝试分段文本推送...")
        # 分段发送
        max_len = 1800  # 留余量
        paragraphs = report.split("\n\n")
        chunk = ""
        for p in paragraphs:
            if len(chunk) + len(p) + 2 < max_len:
                chunk += p + "\n\n"
            else:
                send_wecom_text(chunk.strip())
                chunk = p + "\n\n"
                time.sleep(1)
        if chunk.strip():
            send_wecom_text(chunk.strip())

    print(f"\n{'='*60}")
    print(f"云端日报推送完成")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
