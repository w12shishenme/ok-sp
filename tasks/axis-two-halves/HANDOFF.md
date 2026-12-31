# 交接

- 记录时间：2027-01-01 07:57
- 分支与核对过的提交：`feat/axis-two-halves`，基于 `dbd01ce`（fork/上游 main 未动）；代码提交 `de2958c`、`83bafc1` 已推送到 `origin`（`w12shishenme/ok-sp`），本文件所在提交在其后
- 一行状态：功能已实现（存储/界面/换场检测/只提醒+程序打切换/提示条）；已按真实截图读数补齐换场检测缺口（冲突脸 + 共用位置兜底）；41 项新测试与相关回归通过；**管理员实机验证仍未做**
- 真实截图复核（07:48，用 `D:\ok-sp-test\.venv` 离线跑 `team_wheel._people().recognize_wheel(img, min_score=SURE)`，图 `D:\ok-sp-test\screenshots\error\2027-01-01_07-11-45-163_error_AxisTask_RuntimeError_original.png`）：`members=(None, None, 'susan', 'feys')`、confidence 0.9926、`active(img, 4)=2`；逐槽最高分：槽1 0.579、槽2（在场汀思黎）0.756 < SURE、槽3/4 0.993；上半轴 `compare=(2, 0)`、下半轴 `compare=(0, 2)`。规律：在场角色与带角标的 1 号位基本认不出，2~4 号位在后台时很准。
- 本次修复（提交 `83bafc1`）：
  - `src/daily_flow/axis_halves.py`：`upper_gone` 条件由 `ok_up == 0` 扩为 `ok_up == 0 or bad_up > 0`（认出的脸与上半场位置对不上就是冲突，不必等一个都认不出；覆盖下半场在场的是 1/4 号位、2 号位汀思黎与 3 号位馨西亚二世被认出时 `ok_up=1, bad_up=1` 的情形）。
  - 新增 `PARTIAL = 2.` 与 `_partial` 计数：上半场整队确认看到过（armed）之后，轮盘可见、无冲突、只认得出两队同位置共用位上的脸（`ok_up > 0 and ok_lo > 0 and bad_up == 0 and bad_lo == 0`）、凑不出任一队，持续 2 秒且 ≥3 帧才换场；覆盖下半场在场的是 3 号位馨西亚二世、只剩 2 号位汀思黎被认出的实机情形。`members is None` 按 `GAP` 保留/过期，上半场重现即清零；轮盘看不见不算。
  - `tests/test_axis_halves.py`：新增 8 项（冲突脸判定换场 / 未见过上半队不换 / 只共用位 2 秒换且换后不退回 / 未 armed 不触发 / 上半重现重置 / 需轮盘可见 / 单人上半队不走 partial / `HalfTaskTests` 共用位整场切换），测试总数 33 → 41。
- 已核实结论与证据路径：
  - `tests.test_axis_halves`：41 项全过。
  - 回归：`tests.test_axis`、`test_axis_task`、`test_axis_sender`、`test_axis_guard`、`test_axis_takeover`、`test_axis_record`、`test_workshop_axis`、`test_workshop_library`、`test_workshop_install`、`test_look_pages`、`test_architecture`、`test_architecture_entries`、`test_architecture_interfaces`、`test_import_cycles` 共 333 项，`errors=8`，全部是 `tests.test_axis_task.ClassicScreenTests.test_reminder_follows_the_player_at_every_size` 缺私有测试图片的基线 error，无新增失败。
  - Ruff（`src/daily_flow/axis_halves.py`、`tests/test_axis_halves.py`）：All checks passed。
- 下一步具体动作：
  1. 实机验证仍需用户手动：右键 `D:\ok-sp-test\run_admin.cmd` →「以管理员身份运行」（沙箱不能代提权；日志末段仍是 07:11 普通权限实例的 `RuntimeError: 游戏权限高于助手`，之后无新日志、无 ok-sp 残留进程）。测试副本 `D:/ok-sp-test` 在 `feat/axis-two-halves`（含 `83bafc1`），未跟踪的 `run_admin.cmd` 与 `configs/` 不在 git。
  2. 若暂时不能提权，先在「辅助 → 打轴」选「只提醒，我自己打」验证提示条上半场/下半场标签与换队切换（不发键、无需管理员）。
  3. 有实机日志/反馈后看 `D:\ok-sp-test\logs\ok-script.log` 的 AxisTask 状态行（`已换到下半场…`）与操作手感：没切/切晚/误切先拿「换队前 3 秒到换队后 3 秒」含轮盘与倒计时的录像/连续截图，再校准 `axis_halves.py` 的 `CONFIRM/GONE/PARTIAL/BACK/FRAMES/GAP/PROBE`；`PARTIAL=2.` 与 `GONE=.8` 仍是离线/理论起点。
- 阻塞或待维护者决定：
  - 实机换场机制未知（是否连续战斗、是否经过结算页、由什么触发换队、两队 8 人轮盘模板覆盖率、`timed/layout` 是否变化）。
  - 若换场经过结算页或非战斗画面超过 `FIGHT_LOST=8s`，`AxisAssist.watch` 会 `finish()` 归零，下一场从上半场重新开始（轮盘通常 ~0.5s 内再触发下半场，会闪一下上半场提示条）。
  - 若换场导致 `timed/layout` 变化，`run_combat` 可能在连续 `MODE_SWITCH_FRAMES` 帧后返回「战斗目标类型发生变化，停止当前场次」，程序打会中断本场，届时再补过渡适配。
  - 录制/工坊组合分享仍未支持双半场（两套轴各自独立分享）。
- 已做改动清单：
  - `src/daily_flow/axis_halves.py`（新）：`compare`、`HalfSwitch`（下半确认 / 上半确认过且轮盘可见却认不出上半或出现冲突 → 换场 / 上半确认过且只剩共用位脸持续 `PARTIAL` → 换场 / 稳定认出上半 1.2s 才退回）。
  - `src/daily_flow/axis.py`：`Store.LOWER='下半场.txt'`、`lower()`、`use_lower()`、`delete` 清绑定。
  - `src/axis_local.py`：`playing` 改集合；`rename` 跟随下半场绑定（失败回滚）。
  - `src/workshop_library.py`：运行中副本判断改 `in axis_local.playing`（两套都保护）。
  - `src/daily_flow/axis_sender.py`：`Timing.stage` 前缀；`Sender.switch(play)`。
  - `src/tasks/AxisTask.py`：`chosen_lower()`、`_stage/_upper/_lower/_detector/_probe_at/_learned/_half_problem`、`_start/_members/_visible/_learn_upper/_half/_switch_stage/_during`、`watch`/`engage` 接线、`finish` 归零、`view().part`、`_BoundAxisPlayer.options` 动态 `axis_handles_finish`。
  - `src/axis_overlay.py`：`View.part` 与「上半场/下半场」标签。
  - `src/axis_page.py`：「下半场」下拉与联动。
  - `README.md`、`tests/test_axis_task.py`、`tests/test_workshop_library.py`（`playing` 改集合）、`tests/test_axis_halves.py`。
- 值得保留的失败尝试：直接中文路径运行被 ok-script `install_path_isascii()` 拒绝；普通权限实例无法操作高权限游戏窗口；沙箱拦截 `Start-Process -Verb RunAs`，提权必须用户手动点。
