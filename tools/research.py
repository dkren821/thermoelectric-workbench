"""Build an offline research workspace. No server, no scheduler, no edits to the research tree."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile
import webbrowser

# Use the same sibling package for direct invocation and python -m tools.research.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "tools"
from .research_lab.site import build, write_html


def main(argv=None):
    p = argparse.ArgumentParser(description="生成本地离线工作台。只读科研资料，不访问集群。")
    p.add_argument("--root", type=Path, help="显式指定已授权的本地研究根目录")
    p.add_argument("--data", type=Path, help="附加数据目录，读取受支持的 CSV、plots.json 或 BTE 表")
    p.add_argument("--standalone", action="store_true", help="只使用 --data 的文件，或打开空白工作台")
    p.add_argument("--out", type=Path, help="新建 .html 文件，默认写入独立临时目录")
    p.add_argument("--open", action="store_true", help="完成后在本机浏览器打开")
    p.add_argument("--jobs", type=Path, help="附加 snapshot 或 watch show 生成的只读 JSON 作业快照")
    args = p.parse_args(argv)
    if args.root and args.standalone:
        p.error("--root 与 --standalone 不能同时使用")
    root = args.root
    if not root and not args.standalone:
        p.error("未找到科研目录。请指定 --root 或用 --standalone 打开空白页。")
    try:
        dest = args.out or Path(tempfile.mkdtemp(prefix="research-view-")) / "index.html"
        dest = dest.resolve()
        if dest.suffix.lower() != ".html" or dest.exists():
            raise ValueError("输出须为不存在的 .html 文件，保留旧快照")
        for base in (root, args.data, Path(__file__).resolve().parents[1]):
            if base and dest.is_relative_to(base.resolve()):
                raise ValueError("请将离线快照存到科研数据、导入目录和插件以外")
        data = build(root, args.data)
        if args.jobs:
            from tools.teflow.config import read_json
            from tools import watch
            if args.jobs.stat().st_size > 32 * 1024 * 1024:
                raise ValueError("作业快照超过 32 MiB")
            snapshot = read_json(args.jobs)
            if not isinstance(snapshot, dict) or snapshot.get("format") not in ("teflow/jobs-1", watch.FORMAT):
                raise ValueError("需要 teflow/jobs-1 或 teflow/fleet-1 快照")
            if snapshot["format"] == watch.FORMAT:
                snapshot = watch.public_view(snapshot)
            data["jobSnapshot"] = snapshot
        write_html(dest, data)
        n = sum(len(t["runs"]) for t in data["tasks"])
        print(
            f"已生成离线工作台 · {len(data['tasks'])} 个任务 · {n} 份记录 · {len(data['issues'])} 条读取提示"
        )
        print(dest)
        if args.open and not webbrowser.open(dest.as_uri()):
            print("无法自动打开，请双击上面的 HTML 文件。", file=sys.stderr)
        return 0
    except (OSError, ValueError) as exc:
        print(f"未生成快照 · {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
