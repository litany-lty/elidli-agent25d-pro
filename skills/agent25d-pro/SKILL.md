---
name: agent25d-pro
description: Agent25D Pro 制片操作规程（SOP）— 基于 Blender 5.3 Eevee NPR 与保留的 v1 CPU 动态分镜后端进行结构化动漫短片制片、校验、渲染、质检与评审。
---

# Agent25D Pro 制片操作规程

## 1. 核心原则
- **CLI 是控制面，Blender 是执行面**：Agent 通过编辑结构化 `shot.json` 与 `project.json` 驱动生产，不直接替每个镜头编写未经审核的随机 Python。
- **资产先于工具，未批准资产禁止进最终渲染**：所有资产须注册 `manifest.json`（含 `sha256`、`license`、`status: "approved"`、`engine_compat`）。
- **禁止静默降级**：未知动作、未知特效、未批准资产或不支持的后端必须退出并标记 `manual_required`（退出码 `4`）。
- **禁止使用生成式视频模型**：全部画面由本地 Blender 5.3 Eevee NPR / Grease Pencil v3 / Compositor 与 Pillow/FFmpeg 确定性生成。
- **质量门槛不可跳过**：M1 Lookdev -> M2 灰模动作/接触 -> M3 特效合成 -> M4 工具链 -> M5/M6 成片；工程 QC（`inspect`）与人工审美确认分别独立验收。

## 2. 标准命令流程
1. **环境检查与版本锁定**：
   `python3 -m agent25d doctor --smoke --write-lock`
2. **资产目录核验**：
   `python3 -m agent25d catalog --verify-hashes`
3. **工程与镜头校验**：
   `python3 -m agent25d validate projects/benchmark/project.json --profile final`
4. **单镜头编译（支持 `--clay` 灰模）**：
   `python3 -m agent25d build --project projects/benchmark/project.json --shot s04_strike`
5. **抽帧预览或 v1 动态分镜**：
   `python3 -m agent25d preview --project projects/benchmark/project.json --shot s04_strike --frames 0,18,26,38`
   `python3 -m agent25d preview --animatic --project projects/animatic_v1_sample/project.json`
6. **可恢复批量帧渲染（540p `preview` / 1080p `final`）**：
   `python3 -m agent25d render --project projects/benchmark/project.json --shot s04_strike --profile final`
7. **硬性工程质检与 Contact Sheet 生成**：
   `python3 -m agent25d inspect --project projects/benchmark/project.json --shot s04_strike --profile final`
8. **全片音画组装与 `ffprobe` 核验**：
   `python3 -m agent25d assemble --project projects/benchmark/project.json --profile final`
9. **6 维加权视觉评审记录（≥85/100，单项 ≥3/5，0 阻断项）**：
   `python3 -m agent25d review --project projects/benchmark/project.json --shot s04_strike --drawing-line 4.4 ...`

## 3. Shot DSL 关键约束
- 严格采用 `schema_version: 2`（v1 CPU 动态分镜使用 `schema_version: 1`）。
- 全片帧数 `24 fps`，半开区间 `[start, end_exclusive)` 必须连续无重叠且总和等于 `total_frames`。
- 通过 `cadence`（`default_step: 1|2|3` 或分拍 `ranges`）与 `impact_hold` 控制角色抽帧节奏，同时保持摄影机与特效在 `on-ones` 下平滑运行。


## 4. 双角色 Lookdev / 表演重建（候选隔离）
- 先阅读 `reports/lookdev_v7/ART_DIRECTION.md`：风剑士「轻、快、斜向释放」，铁甲剑士「沉、稳、反冲滞后」；**禁止两人共用同一套演出人格**。
- 造型程序位于 `agent25d/backends/blender/assets/art_direction.py`，必须复用原有骨骼与装备锚点；动作细化位于 `performance_direction.py`，26–28 帧接触 hold 必须不变。
- 新增版本用 `AGENT25D_REBUILD_MOTIONS=1 bash scripts/rebuild_lookdev_candidate.sh lookdev_v8`，不能只复制正式 motion 库，否则新的表演不会进镜头。
- 运行 `python3 scripts/review_character_performance.py --candidate lookdev_v8` 检查出画、脚穿地、接触点及资源；运行 `python3 scripts/compare_lookdev.py --baseline lookdev_v5 --candidate lookdev_v8` 出对照表。
- 工程检查通过不等于美术批准；人设剪影、四角度、穿模、表情、打击节奏、视觉主体与完整成片需要独立人工审美验收。未获批准不得覆盖 `assets/` 或正式视频。
