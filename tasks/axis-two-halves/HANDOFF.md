# 交接

- 记录时间：2027-01-01 07:24
- 分支与核对过的提交：`feat/axis-two-halves`，基于 `dbd01ce`（fork/上游 main 未动）；代码提交 `de2958c` 已推送到 `origin`（`w12shishenme/ok-sp`），本文件所在提交在其后
- 一行状态：功能已实现（存储/界面/换场检测/只提醒+程序打切换/提示条），33 项新测试与相关回归通过；**未实机验证**
- 下一步具体动作：
  1. 让用户以管理员运行 `D:\ok-sp-test\run_admin.cmd`（测试副本，英文路径+独立 `.venv`；沙箱不能代提权）启动后，按工作区根目录 `HANDOFF.md` §6 的顺序做实机测试（先界面，再只提醒，再程序打）；
  2. 收反馈：没切/切晚/误切就录「换队前 3 秒到换队后 3 秒」含左下角轮盘+倒计时的录像/连续截图，校准 `src/daily_flow/axis_halves.py` 的 `CONFIRM/GONE/BACK/FRAMES/GAP/PROBE`；
  3. 若换场经结算页/非战斗超过 8 秒，或 `timed`/`layout` 变化使 `run_combat` 提前结束本场，再补过渡适配。
- 阻塞或待维护者决定：实机换场机制未知（是否连续战斗、是否经过结算页、由什么触发换队、两队 8 人轮盘模板覆盖率、`timed/layout` 是否变化）。实机前不要凭猜改阈值或加模板。
- 已做改动：
  - `src/daily_flow/axis_halves.py`（新）：`compare`、`HalfSwitch`（下半确认 / 上半确认过且轮盘可见却认不出上半→换场 / 稳定认出上半 1.2s 才退回）。
  - `src/daily_flow/axis.py`：`Store.LOWER='下半场.txt'`、`lower()`（不存在/同名正在用→空）、`use_lower()`、`delete` 清绑定。
  - `src/axis_local.py`：`playing` 改集合；`rename` 跟随下半场绑定（失败回滚）。
  - `src/workshop_library.py`：运行中副本判断改 `in axis_local.playing`（两套都保护）。
  - `src/daily_flow/axis_sender.py`：`Timing.stage` 前缀；`Sender.switch(play)`（pause 松键清队列后换绑新 Play，设 timing、released=None）。
  - `src/tasks/AxisTask.py`：`chosen_lower()`；`_stage/_upper/_lower/_detector/_probe_at/_learned/_half_problem`；`_start` 读两套轴；`_members/_visible/_learn_upper/_half/_switch_stage/_during`；`watch` 与 `engage(watch=self._during)` 接线；`finish` 归零；`view` 带 `part` 与提示词；`_BoundAxisPlayer.options` 动态 `axis_handles_finish`；`_learn_upper` 仅给缺模板的上半队角色学轮盘（写 `configs/char_wheel_cache`）。
  - `src/axis_overlay.py`：`View.part`（0/1/2），`paint_strip` 右上角画「上半场/下半场」，单轴不画。
  - `src/axis_page.py`：`LOWER_NONE` 与「下半场」下拉行、`set_lower()`、`reload/refresh` 联动（`下半场用`、状态文案、不能选正在用的轴）。
  - `README.md` 打轴条目补用法；`tests/test_axis_task.py`、`tests/test_workshop_library.py` 的 `playing` 断言改集合。
- 已核实结论与证据路径：新增 `tests/test_axis_halves.py`（33 项）；打轴页离屏交互 4 项；`tests.test_axis_halves` 全过。
- 跑过的检查与结果：`test_axis`、`test_axis_task`、`test_axis_sender`、`test_axis_guard`、`test_axis_takeover`、`test_axis_record`、`test_workshop_axis/library/install/cloud`、`test_look_pages`、`test_architecture*`、`test_import_cycles` 全过；`test_axis_task.ClassicScreenTests.test_reminder_follows_the_player_at_every_size` 8 个 error 与 `test_axis_record_entry` 1 个 error 是改动前就有的缺私有图片基线；改动文件 Ruff 无新告警。
- 待验证的假设：假想实验换队时左下角轮盘换成下半场队伍（或至少上半场队伍消失且轮盘可见）；换队为同一场战斗连续进行。
- 值得保留的失败尝试：直接从中文路径 `D:\工作空间\...\ok-sp` 运行被 ok-script `install_path_isascii()` 拒绝（弹「安装目录必须是英文目录」）；普通权限实例能开界面但无法操作高权限游戏；本会话沙箱拦截 `Start-Process -Verb RunAs`，需用户手动以管理员运行 `D:\ok-sp-test\run_admin.cmd`。
- 等待的实机反馈：用户管理员启动测试副本后的界面检查、只提醒/程序打换场切换表现（是否切、时机、误判、程序打是否中断）；以及是否经过结算页、`timed/layout` 是否变化。
