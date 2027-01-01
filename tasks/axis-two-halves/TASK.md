# 任务说明

- 需求方：用户（w12shishenme）
- 任务卡：无（对话需求）
- 目标：打轴页可以选择两套轴分别用于一场战斗的上半场和下半场；上半场按当前轴打完/换队后，检测到场上换成下半场那队人时自动切到下半场轴（只提醒与程序打都要）。
- 分支：`feat/axis-two-halves`（fork `w12shishenme/ok-sp`，基线 `dbd01ce`，不改 `main`）
- 执行者（负责 HANDOFF.md）：上一轮 agent
- 文件边界：`src/daily_flow/axis.py`、`src/daily_flow/axis_halves.py`（新增）、`src/daily_flow/axis_sender.py`、`src/axis_local.py`、`src/workshop_library.py`、`src/tasks/AxisTask.py`、`src/axis_overlay.py`、`src/axis_page.py`、`README.md`、`tests/test_axis_halves.py`（新增）、`tests/test_axis_task.py`、`tests/test_workshop_library.py`
- 约束与不做的事：不改 `.axis` 文本格式与单轴语义；不改工坊 `axis` 分享格式；不做双半场录制与组合分享；下半场为空时行为与旧版完全一致；不猜游戏机制/不造模板（阈值待实机录像校准）。
- 已有资料与缺口：仓库原有轮盘识别（`team_wheel`/`recognize_wheel`/`learn_wheel_from_frame`）；缺口：假想实验换场画面/换队触发方式/两队角色轮盘可识别性/换场时 `timed`、`layout` 是否变化，全未实机确认。
- 验收标准：界面可选下半场并保存/联动；只提醒与程序打都能在换队后切到下半场轴并重新核对队伍；提示条标出上半场/下半场；下半场轴坏了只打上半场并说明；新增单测与相关回归通过。
- 所需证据等级：代码已实现 / 合成测试（✓）；离屏界面测试（✓ 打轴页 4 项）；实机操作（部分：第一场上半场程序打已跑通；第二场开场即下半队已修复待复测）。
- 相关笔记：`HANDOFF.md`
- 交付物：`feat/axis-two-halves` 分支提交 `de2958c`、`83bafc1`、`d27e636`、`21ed8f4`（已推 fork），交接文档。
