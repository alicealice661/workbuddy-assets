# -*- coding: utf-8 -*-
"""禅道提单一键流水线（零 token 入口）。

不经 AI，直接在终端跑：
    python run_flow.py                     # 默认清单（config.default_csv）
    python run_flow.py --from 结果.json     # 自动化结果 / junit / 演练 md
    python run_flow.py --only ZH-SEC-05    # 只提指定编号
    python run_flow.py --end PC            # 临时覆盖端类型

流程：--verify 体检 → --dry-run 打印计划 → 终端人工确认(y) → --submit 提交
      → 自动回收新单 bugID → --check 逐单体检（deleted/status）→ 打印汇总。

人工在终端按 y 就等于 AI 流程里的「核对 dry-run + --confirmed」，全程不消耗 token。
"""
import csv
import glob
import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(BASE_DIR, "zentao_ui_submit.py")

PY = sys.executable
if os.name == "nt":
    _bundled = r"~/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
    if os.path.exists(_bundled):
        PY = _bundled


def run(args, capture=True):
    """跑主脚本，返回 (returncode, 输出文本)。"""
    cmd = [PY, MAIN] + args
    p = subprocess.run(cmd, capture_output=capture, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode, out


def parse_plan_codes(text):
    """从 dry-run 输出里粗提条目编号（形如 ZH-SEC-05 / AUTO-001 / MD-02）。"""
    import re
    return sorted(set(re.findall(r"\b((?:[A-Z]{2,}[A-Z0-9]*-)?[A-Z]{2,}-?\d{2,})\b", text)))


def newest_result_csv():
    files = glob.glob(os.path.join(BASE_DIR, "提报结果_*.csv"))
    return max(files, key=os.path.getmtime) if files else None


def collect_new_ids(csv_path):
    """读取提报结果 CSV，返回成功建单的 bugID 列表。"""
    ids = []
    with open(csv_path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            status = (row.get("状态") or "").strip()
            bid = (row.get("bugID") or "").strip()
            if status == "成功" and bid.isdigit():
                ids.append(bid)
    return ids


def main():
    passthrough = [a for a in sys.argv[1:]]
    from_file = None
    if "--from" in passthrough:
        from_file = passthrough[passthrough.index("--from") + 1]
    auto_source = bool(from_file) and from_file.lower().endswith((".json", ".xml", ".md"))

    print("=" * 60)
    print("[1/4] 配置体检 --verify")
    rc, out = run(["--verify"])
    print(out.strip() or ("退出码 %d" % rc))
    if rc != 0 or "[PASS]" not in out:
        print("\n[BLOCK] 体检未通过，终止。先跑 init_config.py 修配置。")
        sys.exit(1)

    print("\n" + "=" * 60)
    print("[2/4] 出计划 --dry-run（不开浏览器，只看标题与三段）")
    args = ["--dry-run"] + passthrough
    rc, out = run(args)
    print(out.strip() or ("退出码 %d" % rc))
    if rc != 0:
        print("\n[BLOCK] dry-run 失败，终止。")
        sys.exit(1)

    print("=" * 60)
    tip = "自动化来源(md/json/xml)确认后才会加 --confirmed 放行" if auto_source else "CSV 来源"
    try:
        ans = input(f"[3/4] 核对上面的计划无误后提交？（{tip}）输入 y 提交 / 其他取消: ").strip().lower()
    except EOFError:
        ans = ""
    if ans != "y":
        print("已取消，未提交任何单。")
        sys.exit(0)

    submit_args = ["--submit"] + passthrough
    if auto_source:
        submit_args.append("--confirmed")
    print("\n[4/4] 提交 --submit ...")
    rc, out = run(submit_args)
    print(out.strip() or ("退出码 %d" % rc))

    csv_path = newest_result_csv()
    if not csv_path:
        print("[WARN] 未找到提报结果 CSV，跳过自动体检。")
        sys.exit(0)
    ids = collect_new_ids(csv_path)
    if not ids:
        print("[INFO] 本批没有新建成功的单（可能全部被查重跳过），结果见：%s" % csv_path)
        sys.exit(0)

    print("\n" + "-" * 60)
    print("提交后体检 --check %s" % ",".join(ids))
    rc, out = run(["--check", ",".join(ids)])
    print(out.strip() or ("退出码 %d" % rc))

    print("=" * 60)
    print("完成。结果明细：%s" % csv_path)
    print("验收：上面体检应全部 deleted=false / status=active；打开详情页核对 7 项字段与附件。")


if __name__ == "__main__":
    main()
