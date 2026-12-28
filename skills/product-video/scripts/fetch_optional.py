#!/usr/bin/env python3
"""Fetch allowlisted open-source optional skills and read-only reference catalogs on demand.

Safety guarantees:
- Only clones from a hardcoded HTTPS GitHub allowlist of open-source repositories.
- Never executes upstream install scripts (no npm/pip/shell execution).
- Never downloads or installs closed-source commercial tools (e.g. Jianying MCP) or GUI apps.
- Skips already-installed skills/catalogs unless --update is explicitly requested.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from catalog import source_root


SKILLS = {
    "hybrid-keynote-video": {
        "repo": "ethanguo312/video-director",
        "subpath": "skills/hybrid-keynote-video",
        "sparse": ["/skills/hybrid-keynote-video/**"],
        "license": "MIT",
        "bundled": True,
        "summary": "AI 定制镜头 + 商用实拍 2K 混剪工作流与动态水印/四宫格对比脚本",
    },
    "zh-keynote-voiceover": {
        "repo": "ethanguo312/video-director",
        "subpath": "skills/zh-keynote-voiceover",
        "sparse": ["/skills/zh-keynote-voiceover/**"],
        "license": "MIT",
        "bundled": True,
        "summary": "中文/中英发布会质感配音、弹性微音效与自动侧链闪避 BGM",
    },
    "video-shotcraft": {
        "repo": "Vincentwei1021/video-shotcraft",
        "subpath": ".",
        "sparse": [
            "/SKILL.md",
            "/LICENSE",
            "/README.md",
            "/package.json",
            "/agents/**",
            "/references/**",
            "/shot-polish/**",
            "/template/**",
            "/assets/audio/**",
            "/assets/brand/**",
            "/assets/lib/**",
            "/assets/scripts/**",
            "/jianying-export/**",
            "/publish/**",
        ],
        "license": "Upstream Open Source (see repo LICENSE)",
        "bundled": False,
        "summary": "网页/产品录屏宣传片、Ink Press 模板、单镜头卡与音效检索（与 video-talkcraft 互斥）",
    },
    "video-talkcraft": {
        "repo": "Vincentwei1021/video-talkcraft",
        "subpath": ".",
        "sparse": [
            "/SKILL.md",
            "/LICENSE",
            "/THIRD_PARTY_NOTICES.md",
            "/README.md",
            "/package.json",
            "/references/**",
            "/scripts/**",
            "/template/**",
            "/runtime/**",
            "/workbench/**",
            "/assets/**",
        ],
        "license": "PolyForm Noncommercial 1.0.0 (非商用免费，商业用途须经上游作者授权)",
        "bundled": False,
        "in_recommended": False,
        "summary": "口播/旁白驱动的解说与竖屏跟练教程（字级同步 + 108 套动效卡 + 反 PPT 运镜；按需单独拉取，与 video-shotcraft 互斥）",
    },
    "lemo-opuscar": {
        "repo": "lemomo-ai/lemo-opuscar",
        "subpath": "plugin/skills/lemo-opuscar",
        "sparse": ["/plugin/skills/lemo-opuscar/**"],
        "license": "Upstream Open Source (see repo LICENSE)",
        "bundled": False,
        "summary": "多画风代码短片引导技能（油画/水彩/浮世绘/蓝图/拆解等）",
    },
    "remotion-best-practices": {
        "repo": "remotion-dev/skills",
        "subpath": "skills/remotion-best-practices",
        "sparse": ["/skills/remotion-best-practices/**"],
        "license": "Upstream Open Source (see repo LICENSE)",
        "bundled": False,
        "summary": "Remotion 官方编码、动效与渲染最佳实践",
    },
    "screen-workflow-review": {
        "repo": "ethanguo312/workflow-replay-skills",
        "subpath": "skills/screen-workflow-review",
        "sparse": ["/skills/screen-workflow-review/**"],
        "license": "MIT",
        "bundled": False,
        "summary": "离线录屏操作步骤、耗时复核与回归验收",
    },
}

CATALOGS = {
    "lemo": {
        "repo": "lemomo-ai/lemo-opuscar",
        "folder": "lemo-opuscar",
        "sparse": ["/styles/*/style.json", "/styles/*/STYLE.md"],
        "summary": "Lemo-Opuscar 美术风格元数据与指南",
    },
    "mg": {
        "repo": "Vincentwei1021/mg-styles-15",
        "folder": "mg-styles-15",
        "sparse": ["/prompts/*.md"],
        "summary": "MG Styles 15 套动效实现参考",
    },
    "yihui": {
        "repo": "yihui-dev/awesome-opus5-5-videos",
        "folder": "awesome-opus5-5-videos",
        "sparse": ["/data/videos.json"],
        "summary": "社区视频案例索引（Awesome Opus）",
    },
    "atlas": {
        "repo": "athemeroy/awesome-claude-5-5-videos",
        "folder": "awesome-claude-5-5-videos",
        "sparse": ["/data/collection-index.csv"],
        "summary": "社区视频案例索引（Awesome Claude）",
    },
    "joe": {
        "repo": "joeseesun/opus-video-prompts",
        "folder": "opus-video-prompts",
        "sparse": ["/cases.json"],
        "summary": "提示词与分镜案例索引",
    },
    "tools": {
        "repo": "zhenbai123/GPT-code-video-skills",
        "folder": "GPT-code-video-skills",
        "sparse": ["/resources/skills_catalog.json", "/references/*.md"],
        "summary": "视频工具目录、安全评级与分类手册",
    },
}

MANUAL_ONLY = {
    "jianying-create": {
        "type": "closed-source-commercial-mcp",
        "auto_fetch": False,
        "reason": (
            "字节剪映官方闭源 MCP（@capcut/jianying-mcp）配套技能，非开源，绝不自动拉取或安装。"
            "启用需本机安装剪映桌面端 >= 11.9.1；提交制作/生成任务会将需求、必要素材与账号/设备信息"
            "上传至剪映服务端处理并消耗剪映积分，保密或隐私原片严禁启用。"
        ),
    },
    "openscreen": {
        "type": "desktop-gui-app",
        "auto_fetch": False,
        "url": "https://github.com/getopenscreen/openscreen",
        "reason": "桌面手动录屏 GUI 应用，由用户按需自行下载安装。",
    },
}


def _run_git(args: list[str], cwd: Path | None = None) -> str:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return proc.stdout.strip()


def _default_skills_dir() -> Path:
    sibling_root = Path(__file__).resolve().parent.parent.parent
    # Avoid polluting a git checkout of video-director/skills with third-party repositories.
    if (sibling_root.parent / ".git").exists() and sibling_root.name == "skills":
        return Path.home() / ".agents/skills"
    return sibling_root


def _discover_existing_skill(
    name: str,
    skills_dir: Path,
    project: Path | None,
    *,
    explicit_dir: bool = False,
) -> Path | None:
    if explicit_dir:
        candidate = skills_dir / name / "SKILL.md"
        return candidate if candidate.is_file() else None
    roots = [skills_dir]
    if project:
        roots.extend([project / ".agents/skills", project / ".claude/skills"])
    roots.extend([
        Path(__file__).resolve().parent.parent.parent,
        Path.home() / ".config/magpie/library/skills",
        Path.home() / ".agents/skills",
        Path.home() / ".claude/skills",
        Path.home() / ".codex/skills",
    ])
    for root in roots:
        for folder in (root, root / "magpie-skills/.skills"):
            candidate = folder / name / "SKILL.md"
            if candidate.is_file():
                return candidate
    return None


def fetch_skill(
    name: str,
    skills_dir: Path,
    *,
    project: Path | None = None,
    explicit_dir: bool = False,
    update: bool = False,
    dry_run: bool = False,
) -> dict:
    if name in MANUAL_ONLY:
        return {
            "name": name,
            "status": "manual_only",
            **MANUAL_ONLY[name],
        }
    if name not in SKILLS:
        raise ValueError(f"未知技能 '{name}'。可用值：{', '.join(SKILLS)}")

    spec = SKILLS[name]
    repo_url = f"https://github.com/{spec['repo']}.git"
    existing = _discover_existing_skill(name, skills_dir, project, explicit_dir=explicit_dir)
    target = skills_dir / name

    if existing and not update:
        return {
            "name": name,
            "status": "already_installed",
            "repo": spec["repo"],
            "skill_md": str(existing),
        }

    if dry_run:
        return {
            "name": name,
            "status": "would_update" if target.exists() else "would_fetch",
            "repo": spec["repo"],
            "url": repo_url,
            "subpath": spec["subpath"],
            "destination": str(target),
        }

    if not shutil.which("git"):
        raise RuntimeError("未检测到 git，无法自动拉取开源子技能")

    skills_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"vd-skill-{name}-") as tmp:
        clone_dir = Path(tmp) / "repo"
        _run_git([
            "clone",
            "--depth", "1",
            "--filter=blob:none",
            "--sparse",
            repo_url,
            str(clone_dir),
        ])
        _run_git(["sparse-checkout", "set", "--no-cone", *spec["sparse"]], cwd=clone_dir)
        commit = _run_git(["rev-parse", "HEAD"], cwd=clone_dir)

        src = clone_dir if spec["subpath"] == "." else clone_dir / spec["subpath"]
        if not (src / "SKILL.md").is_file():
            raise RuntimeError(f"拉取完成但未找到 {spec['subpath']}/SKILL.md（仓库 {spec['repo']} 结构可能已变更）")

        stage = skills_dir / f".{name}.tmp-{os.getpid()}"
        if stage.exists():
            shutil.rmtree(stage)
        shutil.copytree(src, stage, ignore=shutil.ignore_patterns(".git", ".github", "__pycache__"))
        provenance = {
            "name": name,
            "repo": spec["repo"],
            "url": f"https://github.com/{spec['repo']}",
            "subpath": spec["subpath"],
            "commit": commit,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
        (stage / ".video-director-source.json").write_text(
            json.dumps(provenance, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if target.exists():
            shutil.rmtree(target)
        stage.rename(target)

    return {
        "name": name,
        "status": "updated" if existing else "fetched",
        "repo": spec["repo"],
        "commit": commit,
        "skill_md": str(target / "SKILL.md"),
    }


def fetch_catalog(
    name: str,
    sources_dir: Path,
    *,
    update: bool = False,
    dry_run: bool = False,
) -> dict:
    if name not in CATALOGS:
        raise ValueError(f"未知参考库 '{name}'。可用值：{', '.join(CATALOGS)}")

    spec = CATALOGS[name]
    repo_url = f"https://github.com/{spec['repo']}.git"
    target = sources_dir / spec["folder"]

    if target.is_dir() and any(target.iterdir()) and not update:
        return {
            "name": name,
            "status": "already_installed",
            "repo": spec["repo"],
            "path": str(target),
        }

    if dry_run:
        return {
            "name": name,
            "status": "would_update" if target.exists() else "would_fetch",
            "repo": spec["repo"],
            "url": repo_url,
            "sparse": spec["sparse"],
            "destination": str(target),
        }

    if not shutil.which("git"):
        raise RuntimeError("未检测到 git，无法自动拉取参考库索引")

    sources_dir.mkdir(parents=True, exist_ok=True)
    if (target / ".git").exists():
        _run_git(["sparse-checkout", "set", "--no-cone", *spec["sparse"]], cwd=target)
        _run_git(["pull", "--ff-only", "--depth", "1"], cwd=target)
        commit = _run_git(["rev-parse", "HEAD"], cwd=target)
        return {
            "name": name,
            "status": "updated",
            "repo": spec["repo"],
            "commit": commit,
            "path": str(target),
        }

    if target.exists():
        shutil.rmtree(target)
    _run_git([
        "clone",
        "--depth", "1",
        "--filter=blob:none",
        "--sparse",
        repo_url,
        str(target),
    ])
    _run_git(["sparse-checkout", "set", "--no-cone", *spec["sparse"]], cwd=target)
    commit = _run_git(["rev-parse", "HEAD"], cwd=target)
    return {
        "name": name,
        "status": "fetched",
        "repo": spec["repo"],
        "commit": commit,
        "path": str(target),
    }


def expand_targets(raw: list[str], valid: dict[str, dict]) -> list[str]:
    result: list[str] = []
    for item in raw:
        for part in item.split(","):
            key = part.strip()
            if not key:
                continue
            if key == "all":
                for k in valid:
                    if k not in result:
                        result.append(k)
            elif key not in result:
                result.append(key)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="按需从白名单开源 GitHub 仓库拉取可选视频子技能或只读参考库索引（不执行上游安装脚本）"
    )
    parser.add_argument("--list", action="store_true", help="列出所有可拉取项与仅手工安装项")
    parser.add_argument("--skill", action="append", default=[], help="按需拉取可选开源子技能（可重复，或传 all）")
    parser.add_argument("--catalog", action="append", default=[], help="按需拉取只读参考库索引（可重复，或传 all）")
    parser.add_argument(
        "--preset",
        choices=("recommended", "skills", "catalog"),
        help="一键预设：recommended（全部开源子技能 + 6 个只读参考库）、skills、catalog",
    )
    parser.add_argument("--skills-dir", type=Path, default=None, help="子技能安装根目录")
    parser.add_argument("--sources-dir", type=Path, default=None, help="参考库根目录（默认读取 VIDEO_DIRECTOR_SOURCES）")
    parser.add_argument("--project", type=Path, default=None, help="当前项目目录（用于检测项目内已有子技能）")
    parser.add_argument("--update", action="store_true", help="已安装时强制更新到上游最新提交")
    parser.add_argument("--dry-run", action="store_true", help="仅展示拉取计划，不联网、不写文件")
    args = parser.parse_args()

    skills_dir = (args.skills_dir.expanduser().resolve() if args.skills_dir else _default_skills_dir())
    sources_dir = (args.sources_dir.expanduser().resolve() if args.sources_dir else source_root())

    if args.list:
        print(json.dumps({
            "default_skills_dir": str(skills_dir),
            "default_sources_dir": str(sources_dir),
            "skills": SKILLS,
            "catalogs": CATALOGS,
            "manual_only": MANUAL_ONLY,
        }, ensure_ascii=False, indent=2))
        return 0

    skill_targets = expand_targets(args.skill, SKILLS)
    catalog_targets = expand_targets(args.catalog, CATALOGS)
    if args.preset == "recommended":
        skill_targets = [k for k, v in SKILLS.items() if v.get("in_recommended", True)]
        catalog_targets = list(CATALOGS.keys())
    elif args.preset == "skills":
        skill_targets = [k for k, v in SKILLS.items() if v.get("in_recommended", True)]
    elif args.preset == "catalog":
        catalog_targets = list(CATALOGS.keys())

    if not skill_targets and not catalog_targets:
        parser.error("请指定 --list、--skill、--catalog 或 --preset")

    report: dict = {
        "skills_dir": str(skills_dir),
        "sources_dir": str(sources_dir),
        "dry_run": args.dry_run,
        "skills": [],
        "catalogs": [],
        "errors": [],
    }
    explicit_skills_dir = args.skills_dir is not None
    for name in skill_targets:
        try:
            report["skills"].append(
                fetch_skill(
                    name,
                    skills_dir,
                    project=args.project,
                    explicit_dir=explicit_skills_dir,
                    update=args.update,
                    dry_run=args.dry_run,
                )
            )
        except Exception as exc:
            report["errors"].append({"kind": "skill", "name": name, "error": str(exc)})

    for name in catalog_targets:
        try:
            report["catalogs"].append(
                fetch_catalog(name, sources_dir, update=args.update, dry_run=args.dry_run)
            )
        except Exception as exc:
            report["errors"].append({"kind": "catalog", "name": name, "error": str(exc)})

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
