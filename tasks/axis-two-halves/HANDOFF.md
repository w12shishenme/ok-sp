# 交接

- 记录时间：2027-01-01 21:00
- 分支与核对过的提交：`feat/axis-two-halves`，基于 `dbd01ce`（fork/上游 main 未动）；`de2958c`、`83bafc1`、`d27e636`、`21ed8f4` 已推送到 `origin`（`w12shishenme/ok-sp`），本文件所在提交在其后
- 一行状态：功能已实现；**实机已跑通「第一场＝上半场轴（程序打）」**；实机发现「第二场战斗开场直接是下半场队伍」导致不切轴，已修复（`21ed8f4`），**待用户重启助手后复测第二场**
- 实机记录（2027-01-01 20:42 起的 d27e636 管理员实例，日志 `D:\ok-sp-test\logs\ok-script.log`）：
  - 20:43:16 第一场正常触发：`状态 看到战斗，按「侦探汀思黎（秒蓄力焚决约27秒循环）」打轴，下半场自动换「灰姑娘队（示例）」`；程序打全程运行到 20:47:18 结算，计时报告出现 `上半场·循环36` 等前缀，说明单场行为、提示条、预警、QTE 均正常。
  - 20:47:33 第二场开打，20:47:34 报 `状态 3 号位是馨西亚二世，轴里写的是梭闪`（队不对，停手）。即**第二场战斗开场轮盘就是灰姑娘队**：在场 2 号位汀思黎认不出，只认出 3 号位馨西亚二世（`members=(None, None, 'cynthia-ii', None)`）。
  - 原 `HalfSwitch` 的两条兜底（`upper_gone`/`partial`）都要求 `armed`（本场内先确认过上半队），而第二场从没出现上半队 → `armed` 永远 False、`_lower` 又要求认出 2 位下半队（只认出 1 位）→ 卡在上半场轴不切，并且 `_compare` 先把下半队报成队不对。
- 本次修复（提交 `21ed8f4`）：
  - `src/daily_flow/axis_halves.py`：
    - 新增 `OPEN = .8` 与 `_open`：`stage==0` 且 `visible`、未 `armed`、非 `upper_here`、认出的脸与上半场冲突却与下半场一致（`bad_up > 0 and ok_lo > 0 and bad_lo == 0`），持续 `OPEN` 且 ≥3 帧 → 切下半场（实机第二场只认出馨西亚二世即走这条）。
    - `_partial` 去掉 `armed` 前置：轮盘只剩两队共用位的脸（`bad_up == 0 and ok_up > 0 and ok_lo > 0 and bad_lo == 0`）时，即使本场从未见过上半队，持续 `PARTIAL = 2.0` 也算下半场（覆盖第二场在场的是馨西亚二世、只认出共用位汀思黎的情形）。
    - `_gone` 仍要求 `armed`；`stage==1` 时清空 `_open`。
  - `src/tasks/AxisTask.py`：`watch()` 里当 `detector` 存在、`stage==0` 且 `detector.armed` 为假时跳过 `_compare`，避免第二场开场把下半队误报成队伍不符；换到下半场（重置 `_checks/_doubts/_reason`）后再按灰姑娘队核对。
  - `tests/test_axis_halves.py`：新增/改写 5 项（开场冲突脸 `OPEN` 后换场且换后不退回、需要轮盘可见、上半队出现即重置、上半在场只缺梭闪时不误判、`HalfTaskTests` 第二场开场即下半队整场切换且不报队不对），总数 41 → 46。
- 验证结果：
  - `tests.test_axis_halves`：46 项全过。
  - 回归：`test_axis`、`test_axis_task`、`test_axis_sender`、`test_axis_guard`、`test_axis_takeover`、`test_axis_record`、`test_workshop_library`、`test_look_pages`、`test_architecture*`、`test_import_cycles` 共 271 项，`errors=8`（全部为 `ClassicScreenTests.test_reminder_follows_the_player_at_every_size` 缺私有测试图片的基线），无新增失败。
  - Ruff（`src/daily_flow/axis_halves.py`、`src/tasks/AxisTask.py`、`tests/test_axis_halves.py`）：All checks passed。
- 下一步：
  1. **重启 `D:\ok-sp-test` 的 ok-sp 实例**（当前运行的 PID 37408/39020 仍是旧代码 d27e636，热拉取代码不会生效），用管理员身份重新运行 `run_admin.cmd`。
  2. 再打两场（第一场侦探队、第二场灰姑娘队）验证：第二场开场约 1 秒内日志应出现 `已换到下半场，按「灰姑娘队（示例）」打轴` 且提示条显示「下半场」、程序打按灰姑娘轴出手；若切晚了可调 `OPEN`（现 0.8s）/`PARTIAL`（2.0s）。
  3. 若第二场仍不切，记录 `D:\ok-sp-test\logs\ok-script.log` 中该场开头的所有 `AxisTask:info_set` 行与截图（重点看 `3 号位…` 之前/之后的状态）。
- 仍存在的未改范围：录制/工坊组合分享不支持双半场；换场若经结算/非战斗 >8s 或 `timed/layout` 变化时的过渡适配仍待实机确认。
