#!/usr/bin/env python3
"""Search the 818-skill cyber library and print the most relevant skill files.

Usage (from anywhere):
  python find_skills.py --query "memory dump credential theft" --top 3
  python find_skills.py --query "内存取证 凭据窃取" --top 3
  python find_skills.py --domain digital-forensics --framework ATT&CK --top 5
  python find_skills.py --show performing-memory-forensics-with-volatility3
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # <expert>/skills/cybersecurity-skill-router/scripts
INDEX = ROOT / "skills" / "cybersecurity-skill-router" / "references" / "skill-index.json"

# Chinese query terms -> English retrieval terms used in the upstream skill descriptions
ZH_MAP = {
    "内存取证": "memory volatility ram dump", "内存": "memory volatility",
    "凭据窃取": "credential dumping lsass", "凭据": "credential",
    "事件响应": "incident response", "应急响应": "incident response containment",
    "威胁狩猎": "threat hunting", "取证": "forensics dfir", "日志分析": "event logs evtx",
    "日志": "logs evtx syslog", "勒索": "ransomware", "钓鱼": "phishing bec",
    "恶意软件": "malware", "逆向": "reverse engineering", "流量分析": "network traffic pcap",
    "云安全": "cloud aws azure gcp", "容器": "container kubernetes",
    "漏洞": "vulnerability exploit cve", "渗透": "penetration testing",
    "红队": "red team adversary emulation", "加固": "hardening baseline",
    "身份": "identity iam entra", "合规": "compliance nist cis",
    "供应链": "supply chain sbom", "人工智能": "ai llm", "大模型": "llm prompt injection",
    "数据泄露": "data exfiltration dlp", "横向移动": "lateral movement",
    "持久化": "persistence", "检测": "detection siem", "狩猎": "hunting",
}
STOP = {"the", "and", "for", "with", "of", "to", "in", "on", "a", "an", "is", "use", "using", "how"}

def tokens(query):
    q = query.lower()
    for zh, en in ZH_MAP.items():
        if zh in q:
            q += " " + en
    return [t for t in re.split(r"[^a-z0-9.\-]+", q) if t and t not in STOP]

def score(skill, toks, domain, framework, member):
    if domain and domain.lower() != skill["subdomain"].lower():
        return -1
    if member and member.lower() != skill["member"].lower():
        return -1
    if framework and not any(framework.lower() in k.lower() or framework.lower() in str(v).lower()
                             for k, v in skill["frameworks"].items()):
        return -1
    if not toks:
        return 1
    name = skill["name"].lower()
    desc = skill["description"].lower()
    sub = skill["subdomain"].lower()
    tags = " ".join(str(t) for t in skill["tags"]).lower()
    s = 0
    for t in toks:
        if t in name:
            s += 8
        if t in tags:
            s += 5
        if t in sub:
            s += 4
        if t in desc:
            s += 2
        for part in t.split("-"):
            if len(part) >= 4 and part in desc:
                s += 1
    return s

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", action="append", default=[], help="keywords (English or Chinese), repeatable")
    ap.add_argument("--domain", help="exact subdomain filter")
    ap.add_argument("--framework", help="framework ID filter, e.g. T1003 or ATT&CK")
    ap.add_argument("--member", help="responsible member Agent ID")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--show", help="print the full SKILL.md of one named skill")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args()

    skills = json.loads(INDEX.read_text(encoding="utf-8"))
    if args.show:
        hit = next((s for s in skills if s["name"] == args.show), None)
        if not hit:
            print(f"Skill not found: {args.show}", file=sys.stderr)
            sys.exit(1)
        md = ROOT / hit["path"]
        print(f"# {hit['name']}  [{hit['subdomain']}]  member={hit['member']}  auth_required={hit['authorization_required']}")
        print(md.read_text(encoding="utf-8"))
        return

    toks = tokens(" ".join(args.query))
    ranked = []
    for s in skills:
        sc = score(s, toks, args.domain, args.framework, args.member)
        if sc > 0:
            ranked.append((sc, s))
    ranked.sort(key=lambda x: (-x[0], x[1]["name"]))
    ranked = ranked[:args.top]
    if args.json:
        print(json.dumps([{"score": sc, **s} for sc, s in ranked], ensure_ascii=False, indent=2))
        return
    if not ranked:
        print("No matching skills. Try broader keywords or --domain.")
        return
    print(f"Found {len(ranked)} top skills (index: 818 total):\n")
    for sc, s in ranked:
        flag = " [AUTH GATE]" if s["authorization_required"] else ""
        print(f"- {s['name']}  (score={sc}, domain={s['subdomain']}, member={s['member']}){flag}")
        print(f"  {s['description'][:220]}")
        print(f"  FILE: {s['path']}\n")

if __name__ == "__main__":
    main()
