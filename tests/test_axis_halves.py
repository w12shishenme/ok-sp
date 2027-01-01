"""上下半场两套轴：绑定存储、换场检测、运行期切换（只提醒与程序打）。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src import axis_local, axis_overlay
from src.daily_flow import axis, axis_halves
from src.daily_flow.axis_halves import HalfSwitch
from src.daily_flow.axis_play import Play, Seen
from src.daily_flow.axis_sender import Replay, Timing

TEA = '名称: 上半场轴\n队伍: 灰姑娘, 库拉蒂\n1 技能, 普攻 1秒'
TEA_TEAM = ('cinderella', 'gratia')
LOWER = '名称: 下半场轴\n队伍: 汀思黎, 菲斯\n1 技能'
LOWER_TEAM = ('tinsley', 'feys')
# 和测试副本里用户实际用的两套轴一致：2 号位都是汀思黎，其余三人各不相同
REAL_UPPER = ('侦探', '汀思黎', '梭闪', '菲斯')
REAL_LOWER = ('灰姑娘', '汀思黎', '馨西亚二世', '库拉蒂')


def members(team, size=4):
    """轮盘认出来的四位 slug，没认出的位置补 None。"""
    return tuple(team) + (None,)*(size-len(team))


class HalfStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = axis.Store(Path(self.enterContext(TemporaryDirectory()))/'axes')
        self.first = self.store.save(axis.parse('名称: 甲\n队伍: 灰姑娘\n1 技能'))
        self.second = self.store.save(axis.parse(LOWER))
        self.store.use(self.first)

    def test_no_binding_is_single_axis_as_before(self):
        self.assertEqual(self.store.lower(), '')
        self.store.use_lower('')
        self.assertEqual(self.store.lower(), '')

    def test_lower_roundtrip_and_clearing(self):
        self.store.use_lower(self.second)
        self.assertEqual(self.store.lower(), self.second)
        self.store.use_lower('')
        self.assertEqual(self.store.lower(), '')

    def test_lower_ignores_missing_and_axis_already_playing(self):
        self.store.use_lower('没有这条轴')
        self.assertEqual(self.store.lower(), '')
        self.store.use_lower(self.first)  # 和正在用的是同一条
        self.assertEqual(self.store.lower(), '')

    def test_deleting_the_lower_axis_clears_the_binding(self):
        self.store.use_lower(self.second)
        self.store.delete(self.second)
        self.assertEqual(self.store.lower(), '')
        self.store.save(axis.parse(LOWER))  # 同名重建不会偷偷接上旧绑定
        self.assertEqual(self.store.lower(), '')

    def test_renaming_the_lower_axis_keeps_the_binding(self):
        self.store.use_lower(self.second)
        saved = axis_local.rename(self.store, self.store.load(self.second), '下半场改')
        self.assertEqual(saved, '下半场改')
        self.assertEqual((self.store.using(), self.store.lower()), (self.first, '下半场改'))
        self.assertEqual(self.store.load('下半场改').team, ('汀思黎', '菲斯'))

    def test_rename_failure_restores_the_old_lower_name(self):
        self.store.use_lower(self.second)
        with patch.object(self.store, 'delete', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                axis_local.rename(self.store, self.store.load(self.second), '下半场改')
        self.assertEqual(self.store.lower(), self.second)
        self.assertEqual(self.store.using(), self.first)
        self.assertIn(self.second, self.store.names())
        self.assertNotIn('下半场改', self.store.names())

    def test_two_workshop_copies_are_both_held_while_running(self):
        self.store.save(axis.parse(TEA))
        self.store.use('上半场轴')
        axis_local.mark(self.store.folder/('上半场轴.axis'), 'a'*32)
        axis_local.mark(self.store.folder/(self.second+'.axis'), 'b'*32)
        self.store.use_lower(self.second)
        from tests.test_axis_task import make
        from src.tasks.AssistTask import AxisTask
        task = make(AxisTask)
        with patch.object(axis, 'Store', return_value=self.store):
            task._start(1)
            self.assertEqual(axis_local.playing, {'a'*32, 'b'*32})
            task.finish()
        self.assertEqual(axis_local.playing, set())


class CompareTests(unittest.TestCase):
    def test_counts_matches_and_conflicts_only_for_recognized_slots(self):
        self.assertEqual(axis_halves.compare(members(LOWER_TEAM), ('汀思黎', '菲斯')), (2, 0))
        self.assertEqual(axis_halves.compare(('tinsley', None, None, None), ('汀思黎', '菲斯')), (1, 0))
        self.assertEqual(axis_halves.compare(('tinsley', 'cinderella'), ('汀思黎', '菲斯')), (1, 1))
        self.assertEqual(axis_halves.compare(None, ('汀思黎', '菲斯')), (0, 0))
        self.assertEqual(axis_halves.compare(members(TEA_TEAM), ('汀思黎', '菲斯')), (0, 2))

    def test_empty_slots_do_not_count_as_players(self):
        self.assertEqual(axis_halves.compare(('cinderella', 'gratia', None, None), ('灰姑娘', '空', '库拉蒂')), (1, 0))


class HalfSwitchTests(unittest.TestCase):
    def test_lower_team_needs_three_frames_and_half_a_second(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('汀思黎', '菲斯'))
        self.assertIsNone(detector.look(members(LOWER_TEAM), 0.))
        self.assertIsNone(detector.look(members(LOWER_TEAM), .2))
        self.assertIsNone(detector.look(members(LOWER_TEAM), .4))
        self.assertEqual(detector.look(members(LOWER_TEAM), .6), 1)
        self.assertEqual(detector.stage, 1)

    def test_one_conflicting_face_restarts_the_count(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('汀思黎', '菲斯'))
        self.assertIsNone(detector.look(members(LOWER_TEAM), 0.))
        self.assertIsNone(detector.look(members(LOWER_TEAM), .2))
        self.assertIsNone(detector.look(('tinsley', 'cinderella'), .4))  # 2 号位认成别人
        self.assertIsNone(detector.look(members(LOWER_TEAM), .6))
        self.assertIsNone(detector.look(members(LOWER_TEAM), .8))
        self.assertIsNone(detector.look(members(LOWER_TEAM), 1.0))      # 重新累计才 3 帧、0.4 秒
        self.assertEqual(detector.look(members(LOWER_TEAM), 1.2), 1)

    def test_glitch_frames_do_not_switch_and_an_unclear_frame_keeps_the_count(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('汀思黎', '菲斯'))
        self.assertIsNone(detector.look(members(TEA_TEAM), 0.))     # 上半场的人：没换
        self.assertIsNone(detector.look(members(LOWER_TEAM), .2))
        self.assertIsNone(detector.look(members(LOWER_TEAM), .4))
        self.assertIsNone(detector.look(None, .6))                  # 没认出：不算，也不清零
        self.assertEqual(detector.look(members(LOWER_TEAM), .8), 1)  # 3 帧、0.6 秒

    def test_gap_clears_earlier_frames(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('汀思黎', '菲斯'))
        self.assertIsNone(detector.look(members(LOWER_TEAM), 0.))
        self.assertIsNone(detector.look(members(LOWER_TEAM), .2))
        self.assertIsNone(detector.look(None, 1.0))                 # 超过 GAP，前面的累计清零
        self.assertIsNone(detector.look(members(LOWER_TEAM), 1.2))
        self.assertIsNone(detector.look(members(LOWER_TEAM), 1.4))
        self.assertIsNone(detector.look(members(LOWER_TEAM), 1.6))
        self.assertEqual(detector.look(members(LOWER_TEAM), 1.8), 1)

    def test_single_member_team_needs_one_face(self):
        detector = HalfSwitch(('灰姑娘',), ('汀思黎',))
        answer = None
        for now in (0., .2, .4, .6):
            answer = detector.look(('tinsley', None, None, None), now)
        self.assertEqual(answer, 1)

    def test_upper_gone_only_after_upper_was_seen_and_wheel_visible(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('阿芙', '尔阁'))
        # 还没见过上半场的人：轮盘看不清也不算换场
        for i in range(12):
            self.assertIsNone(detector.look(None, i*.2, visible=True))
        self.assertFalse(detector.armed)
        self.assertIsNone(detector.look(members(TEA_TEAM), 3.0, visible=True))
        self.assertTrue(detector.armed)
        # 轮盘看不见（演出里）：不算
        for i in range(8):
            self.assertIsNone(detector.look(None, 3.2+i*.2, visible=False))
        self.assertEqual(detector.stage, 0)
        # 轮盘看得见却认不出上半场的人：累计 0.8 秒、至少 3 帧才换
        for now in (4.0, 4.2, 4.4, 4.6):
            self.assertIsNone(detector.look(None, now, visible=True))
        self.assertEqual(detector.look(None, 4.8, visible=True), 1)

    def test_partial_upper_recognition_is_not_counted_as_gone(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('阿芙', '尔阁'))
        self.assertIsNone(detector.look(members(TEA_TEAM), 0., visible=True))
        for i in range(10):  # 只认出一个上半场的人：不算「不在了」
            self.assertIsNone(detector.look(('cinderella', None, None, None), .2+i*.2, visible=True))
        self.assertEqual(detector.stage, 0)

    def test_a_conflicting_face_proves_the_upper_team_is_gone(self):
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        self.assertIsNone(detector.look((None, None, 'susan', 'feys'), 0., visible=True))
        self.assertTrue(detector.armed)
        # 2 号位汀思黎对得上上半场，4 号位却长着别人的脸：有冲突就不是上半场，不必等一个都认不出
        faces = (None, 'tinsley', None, 'firtho')
        for now in (.2, .4, .6, .8):
            self.assertIsNone(detector.look(faces, now, visible=True))
        self.assertEqual(detector.look(faces, 1.0, visible=True), 1)

    def test_conflict_without_ever_seeing_the_upper_team_does_not_switch(self):
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        for i in range(1, 20):
            self.assertIsNone(detector.look((None, None, None, 'firtho'), i*.2, visible=True))
        self.assertFalse(detector.armed)
        self.assertEqual(detector.stage, 0)

    def test_only_the_shared_slot_showing_switches_after_a_longer_wait(self):
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        # 和真实战斗截图一样：在场的那位和有角标的 1 号位认不出，3、4 号位认出梭闪、菲斯
        self.assertIsNone(detector.look((None, None, 'susan', 'feys'), 0., visible=True))
        self.assertTrue(detector.armed)
        # 下半场在场的是 3 号位馨西亚二世，轮盘只认得出 2 号位两队共用的汀思黎
        faces = (None, 'tinsley', None, None)
        at = None
        for i in range(1, 40):
            if detector.look(faces, i*.2, visible=True) is not None:
                at = i*.2
                break
        self.assertAlmostEqual(at, .2 + axis_halves.PARTIAL)
        self.assertEqual(detector.stage, 1)
        # 换到下半场以后，只认得出汀思黎凑不出上半场整队，不会又退回上半场
        for i in range(1, 15):
            self.assertIsNone(detector.look(faces, 8+i*.2))
        self.assertEqual(detector.stage, 1)

    def test_shared_slot_at_battle_start_also_counts_as_lower_after_a_longer_wait(self):
        # 第二场战斗开场就是下半队，从没认出上半整队（armed 永远不成）：只认出共用位汀思黎，够久也算下半场
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        shared = (None, 'tinsley', None, None)
        at = None
        for i in range(1, 40):
            if detector.look(shared, i*.2, visible=True) is not None:
                at = i*.2
                break
        self.assertAlmostEqual(at, .2 + axis_halves.PARTIAL)
        self.assertEqual(detector.stage, 1)

    def test_opening_lower_face_conflicting_with_upper_switches_without_seeing_upper(self):
        # 实机第二场开场：在场 2 号位汀思黎认不出，只认出 3 号位馨西亚二世（与上半场 3 号位梭闪冲突、却对得上下半场）
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        faces = (None, None, 'cynthia-ii', None)
        at = None
        for i in range(1, 30):
            if detector.look(faces, i*.2, visible=True) is not None:
                at = i*.2
                break
        self.assertAlmostEqual(at, .2 + axis_halves.OPEN)
        self.assertEqual(detector.stage, 1)
        # 换到下半场后只认得出馨西亚二世，凑不出上半队，不会又退回上半场
        for i in range(1, 15):
            self.assertIsNone(detector.look(faces, 9+i*.2, visible=True))
        self.assertEqual(detector.stage, 1)

    def test_opening_lower_face_needs_the_wheel_to_be_visible(self):
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        faces = (None, None, 'cynthia-ii', None)
        for i in range(1, 30):
            self.assertIsNone(detector.look(faces, i*.2))
        self.assertEqual(detector.stage, 0)

    def test_opening_lower_face_resets_when_the_upper_team_shows_up(self):
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        faces = (None, None, 'cynthia-ii', None)
        for i in range(1, 4):  # 0.6 秒，还不到 OPEN
            self.assertIsNone(detector.look(faces, i*.2, visible=True))
        self.assertIsNone(detector.look((None, None, 'susan', 'feys'), .8, visible=True))
        for i in range(1, 4):  # 重新计时，再 0.6 秒仍不换
            self.assertIsNone(detector.look(faces, .8+i*.2, visible=True))
        self.assertEqual(detector.stage, 0)

    def test_an_upper_face_conflicting_with_lower_is_not_an_opening_lower_team(self):
        # 上半队在打、在场梭闪认不出：只认出 2 号位汀思黎和 4 号位菲斯；4 号位与下半场的库拉蒂冲突，不能算下半队
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        faces = (None, 'tinsley', None, 'feys')
        for i in range(1, 20):
            self.assertIsNone(detector.look(faces, i*.2, visible=True))
        self.assertEqual(detector.stage, 0)

    def test_partial_lower_resets_when_the_upper_team_shows_up_again(self):
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        self.assertIsNone(detector.look((None, None, 'susan', 'feys'), 0., visible=True))
        shared = (None, 'tinsley', None, None)
        for i in range(1, 9):   # 只认得出汀思黎 1.6 秒，还不到 PARTIAL
            self.assertIsNone(detector.look(shared, i*.2, visible=True))
        self.assertIsNone(detector.look((None, None, 'susan', 'feys'), 1.8, visible=True))
        for i in range(1, 6):   # 重新计时，再 1 秒仍不到 PARTIAL
            self.assertIsNone(detector.look(shared, 1.8+i*.2, visible=True))
        self.assertEqual(detector.stage, 0)

    def test_partial_lower_needs_the_wheel_to_be_visible(self):
        detector = HalfSwitch(REAL_UPPER, REAL_LOWER)
        self.assertIsNone(detector.look((None, None, 'susan', 'feys'), 0., visible=True))
        for i in range(1, 30):  # 轮盘看不见（演出里）：认出来也不算
            self.assertIsNone(detector.look((None, 'tinsley', None, None), i*.2))
        self.assertEqual(detector.stage, 0)

    def test_a_one_member_upper_team_counts_its_only_face_as_the_whole_team(self):
        detector = HalfSwitch(('汀思黎',), ('汀思黎', '菲斯'))
        for i in range(1, 30):  # 上半场只有一人时认出这一个人就是整队在场，不走「只剩半张脸」的兜底
            self.assertIsNone(detector.look(('tinsley', None, None, None), i*.2, visible=True))
        self.assertTrue(detector.armed)
        self.assertEqual(detector.stage, 0)

    def test_back_to_upper_needs_a_steady_run(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('汀思黎', '菲斯'))
        for now in (0., .2, .4, .6):
            detector.look(members(LOWER_TEAM), now)
        self.assertEqual(detector.stage, 1)
        # 下半场里看到下半场的人 / 看不清：不退回
        self.assertIsNone(detector.look(members(LOWER_TEAM), .8))
        self.assertIsNone(detector.look(None, 1.0))
        # 上半场的人连续出现 1.2 秒、至少 3 帧才退回
        for now in (.8, 1.0, 1.2, 1.4, 1.6, 1.8):
            self.assertIsNone(detector.look(members(TEA_TEAM), now+1.0))
        self.assertEqual(detector.look(members(TEA_TEAM), 3.0), 0)
        self.assertEqual(detector.stage, 0)

    def test_back_aborts_when_upper_faces_disappear_again(self):
        detector = HalfSwitch(('灰姑娘', '库拉蒂'), ('汀思黎', '菲斯'))
        for now in (0., .2, .4, .6):
            detector.look(members(LOWER_TEAM), now)
        for now in (.8, 1.0, 1.2, 1.4):
            self.assertIsNone(detector.look(members(TEA_TEAM), now))
        self.assertIsNone(detector.look(members(LOWER_TEAM), 1.6))
        for now in (1.8, 2.0, 2.2, 2.4):
            self.assertIsNone(detector.look(members(TEA_TEAM), now))
        self.assertEqual(detector.stage, 1)


try:
    from tests.test_axis_task import Case, module
except unittest.SkipTest:  # 没有 Windows / OK 运行库时，整场流程的用例不可用
    Case = None


if Case is not None:
    class HalfTaskTests(Case):
        """提醒模式下整场流程：开打、换场、再开一场。"""

        def setUp(self):
            super().setUp()
            self.upper = axis.parse(TEA)
            self.lower = axis.parse(LOWER)
            self.problem = ''
            self.found = self.upper, ''
            self.members, self.visible = None, False
            self.enterContext(patch.object(
                module, 'chosen_lower', lambda: (self.lower if not self.problem else None, self.problem)))
            self.enterContext(patch.object(module.axis_halves, 'PROBE', 0.))
            self.task._members = lambda frame: self.members
            self.task._visible = lambda frame: self.visible

        def half(self, seconds, team):
            self.members = members(team) if team else None
            self.frames(seconds)

        def test_lower_axis_bound_shows_upper_first_and_switches_on_team_change(self):
            self.half(.2, None)
            view = self.task.view()
            self.assertEqual((view.axis, view.part), (self.upper, 1))
            self.assertIn('下半场自动换「下半场轴」', self.task.info['状态'])

            self.half(.4, LOWER_TEAM)
            self.assertEqual(self.task._stage, 0)
            self.half(.2, LOWER_TEAM)
            self.assertEqual(self.task._stage, 1)
            self.assertIs(self.task._follow.axis, self.lower)
            self.assertIs(self.task._play.axis, self.lower)
            self.assertEqual(self.task._follow.track.n, 1)  # 下半场轴从自己的「启动」第 1 步开始（已经站在 1 号位）
            view = self.task.view()
            self.assertEqual((view.axis, view.n, view.part), (self.lower, 1, 2))
            self.assertEqual(self.task.info['状态'], '已换到下半场，按「下半场轴」打轴')
            self.assertIn('已换到下半场「下半场轴」', view.words)

        def test_upper_gone_switches_for_a_lower_team_without_templates(self):
            self.lower = axis.parse('名称: 下半场轴\n队伍: 阿芙, 尔阁\n1 技能')
            self.visible = True
            self.half(.2, TEA_TEAM)
            self.assertEqual(self.task._stage, 0)
            self.half(.7, None)    # 轮盘还在，却认不出上半场的人：还不够久
            self.assertEqual(self.task._stage, 0)
            self.half(.2, None)
            self.assertEqual(self.task._stage, 1)
            self.assertIs(self.task.view().axis, self.lower)

        def test_shared_slot_member_alone_switches_after_the_upper_team_was_seen(self):
            self.upper = axis.parse('名称: 上半\n队伍: 侦探, 汀思黎, 梭闪, 菲斯\n1 技能')
            self.lower = axis.parse('名称: 下半\n队伍: 灰姑娘, 汀思黎, 馨西亚二世, 库拉蒂\n1 技能')
            self.found = self.upper, ''
            self.visible = True
            self.members = (None, None, 'susan', 'feys')
            self.frames(.2)
            self.assertTrue(self.task._detector.armed)
            self.members = (None, 'tinsley', None, None)
            self.frames(1.0)   # 只剩 2 号位汀思黎，还不到 PARTIAL
            self.assertEqual(self.task._stage, 0)
            self.assertIs(self.task.view().axis, self.upper)
            self.frames(1.5)
            self.assertEqual(self.task._stage, 1)
            self.assertIs(self.task.view().axis, self.lower)
            self.assertEqual(self.task.info['状态'], '已换到下半场，按「下半」打轴')

        def test_a_battle_that_starts_with_the_lower_team_switches_without_false_mismatch(self):
            # 实机第二场：开场就是灰姑娘队，在场 2 号位汀思黎认不出，只认出 3 号位馨西亚二世
            self.upper = axis.parse('名称: 上半\n队伍: 侦探, 汀思黎, 梭闪, 菲斯\n1 技能')
            self.lower = axis.parse('名称: 下半\n队伍: 灰姑娘, 汀思黎, 馨西亚二世, 库拉蒂\n1 技能')
            self.found = self.upper, ''
            self.visible = True
            self.members = (None, None, 'cynthia-ii', None)
            self.reason = '3 号位是馨西亚二世，轴里写的是梭闪'
            self.frames(.6)
            self.assertEqual(self.task._stage, 0)
            self.assertEqual(self.task._reason, '')  # 定队前不把下半队报成队不对
            self.assertEqual(self.task.view().part, 1)
            self.reason = ''
            self.frames(.5)
            self.assertEqual(self.task._stage, 1)
            view = self.task.view()
            self.assertEqual((view.axis, view.part), (self.lower, 2))
            self.assertEqual(self.task.info['状态'], '已换到下半场，按「下半」打轴')

        def test_two_frames_of_lower_faces_do_not_switch(self):
            self.half(.2, None)
            self.half(.2, LOWER_TEAM)
            self.half(.5, TEA_TEAM)
            self.assertEqual(self.task._stage, 0)
            self.assertIs(self.task.view().axis, self.upper)

        def test_next_fight_starts_from_upper_again(self):
            self.half(.2, None)
            self.half(.8, LOWER_TEAM)
            self.assertEqual(self.task._stage, 1)
            self.frames(.1, page='settlement')
            self.assertIsNone(self.task.view())
            self.half(.2, None)
            view = self.task.view()
            self.assertEqual((view.axis, view.part), (self.upper, 1))
            self.assertEqual(self.task._stage, 0)

        def test_unreadable_lower_axis_keeps_upper_only_and_says_why(self):
            self.problem = '读不出下半场轴「坏轴」，本场只打上半场'
            self.half(.2, None)
            view = self.task.view()
            self.assertEqual((view.axis, view.part), (self.upper, 0))
            self.assertEqual(self.task.info['状态'], '看到战斗，按「上半场轴」打轴（读不出下半场轴「坏轴」，本场只打上半场）')
            self.assertIn('本场只打上半场', view.words)
            self.assertIsNone(self.task._detector)

        def test_changing_the_lower_binding_applies_from_the_next_fight(self):
            self.half(.2, None)
            self.assertEqual(self.task._lower.name, '下半场轴')
            other = axis.parse('名称: 换过的下半场\n队伍: 汀思黎, 菲斯\n1 技能')
            with patch.object(module, 'chosen_lower', lambda: (other, '')):
                self.half(.8, LOWER_TEAM)  # 本场还是原来那套
                self.assertEqual(self.task._lower.name, '下半场轴')
                self.assertEqual(self.task._stage, 1)
                self.frames(.1, page='settlement')
                self.half(.2, None)
                self.assertEqual(self.task._lower.name, '换过的下半场')

        def test_program_watch_hands_sender_and_hands_over_to_the_lower_axis(self):
            self.half(.2, None)
            task = self.task
            switched = []

            class FakeSender:
                def __init__(self, play):
                    self.play = play
                def switch(self, play):
                    switched.append(play)
                    self.play = play

            sender, timing = FakeSender(task._play), Timing()
            hands = SimpleNamespace(track=task._play.track)
            task._driving, task._sender, task._hands, task._timing = True, sender, hands, timing
            self.members = members(LOWER_TEAM)
            for _ in range(6):
                self.now += .1
                task._during({'page': 'combat', 'frame': None}, self.now)
            self.assertEqual(switched, [task._play])
            self.assertIs(sender.play, task._play)
            self.assertIs(task._play.axis, self.lower)
            self.assertIs(hands.track, task._play.track)
            self.assertEqual(timing.stage, '下半场')
            task._during({'page': 'settlement', 'frame': None}, self.now+.1)
            self.assertEqual(task._stage, 1)  # 结算页不换场
            task._driving = False

        def test_upper_team_without_wheel_templates_is_learned_when_wheel_shows(self):
            self.upper = axis.parse('名称: 上半场轴\n队伍: 灰姑娘, 阿芙\n1 技能')
            self.found = self.upper, ''
            self.task._upper = self.upper
            learned = []

            class FakeRecognizer:
                wheel_templates = {'cinderella': object()}  # 灰姑娘有内置模板，阿芙没有

                def learn_wheel_from_frame(self, frame, members):
                    learned.append((frame, members))

            self.task._visible = lambda frame: frame == '轮盘'
            with patch.object(module.team_wheel, '_people', lambda: FakeRecognizer()):
                self.assertFalse(self.task._learn_upper(None))
                self.assertFalse(self.task._learn_upper('演出里'))
                self.assertEqual(learned, [])
                self.assertTrue(self.task._learn_upper('轮盘'))
            self.assertEqual(learned, [('轮盘', (None, 'alf', None, None))])


class SenderSwitchTests(unittest.TestCase):
    def test_switch_releases_held_key_and_rebinds_the_new_play(self):
        first = Play(axis.parse('队伍: 灰姑娘\n1 普攻 1秒'))
        sender = Replay(first)
        self.addCleanup(sender.close)
        sender.clock.advance(.1)
        sender.fill(Seen(1), False, False)
        self.assertIn('left', sender.keys)
        second = Play(axis.parse(LOWER))
        sender.switch(second)
        self.assertEqual(sender.keys, {})
        self.assertIs(sender.play, second)
        self.assertIs(second.timing, sender.timing)
        self.assertEqual((sender.events[-1].key, sender.events[-1].down), ('left', False))
        sender.clock.advance(.3)
        sender.fill(Seen(1, skill=True), False, False)   # 新轴从自己的「启动」第 1 步重新排：已在 1 号位（汀思黎）
        self.assertEqual(second.track.n, 1)              # 轮到技能那一步
        sender.clock.advance(.5)
        events = sender.fill(Seen(1, skill=True), False, False)
        self.assertTrue(any(e.key == 'e' and e.down for e in events))


class TimingStageTests(unittest.TestCase):
    def test_stage_prefix_only_when_two_halves_are_bound(self):
        found = axis.parse('队伍: 灰姑娘\n[循环]\n灰姑娘 技能')
        one = Timing()
        one.late(found, 0, .3, '技能没亮')
        self.assertIn('循环1', one.report())
        self.assertNotIn('·', one.report())
        two = Timing()
        two.stage = '下半场'
        two.late(found, 0, .3, '技能没亮')
        self.assertIn('下半场·循环1', two.report())


try:
    from PySide6.QtGui import QImage, QPainter
except ImportError:
    QImage = None


if QImage is not None:
    class OverlayPartTests(unittest.TestCase):
        def test_strip_paints_all_three_parts(self):
            found = axis.parse(LOWER)
            for part in (0, 1, 2):
                image = QImage(845, 150, QImage.Format.Format_ARGB32)
                image.fill(0)
                painter = QPainter(image)
                axis_overlay.paint_strip(painter, 845, 120, axis_overlay.View(found, 0, part=part), now=1., old=None, slid=1.)
                painter.end()
            self.assertEqual(axis_overlay.View(found, 0, part=2).part, 2)
            self.assertEqual(axis_overlay.View(found).part, 0)


if __name__ == '__main__':
    unittest.main()


try:
    import os
    from importlib.util import find_spec
    DESKTOP = bool(find_spec('ok') and find_spec('PySide6'))
except Exception:
    DESKTOP = False

if DESKTOP:
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    from src import axis_page

    class HalfPageTests(unittest.TestCase):
        """打轴页：下半场的下拉、保存和改名/删除联动（离屏）。"""

        def setUp(self):
            self.app = QApplication.instance() or QApplication([])
            self.store = axis.Store(Path(self.enterContext(TemporaryDirectory()))/'轴')
            self.store.save(axis.parse('名称: 甲\n队伍: 灰姑娘\n1 技能'))
            self.store.save(axis.parse('名称: 乙\n队伍: 汀思黎, 菲斯\n1 技能'))
            self.store.use('甲')

        def page(self):
            widget = axis_page.build_page(self.store)
            self.addCleanup(widget.deleteLater)
            return widget

        def choose(self, page, text):
            page.lower.setCurrentText(text)
            page.set_lower()

        def test_lower_choice_is_saved_shown_and_cleared(self):
            page = self.page()
            self.assertEqual(page.lower.currentText(), axis_page.LOWER_NONE)
            self.assertEqual(page.mode.text(), '正在用')
            self.choose(page, '乙')
            self.assertEqual(self.store.lower(), '乙')
            self.assertEqual(page.mode.text(), '正在用')
            self.assertIn('下半场「乙」', page.status.text())
            page.open('乙', use=False)
            self.assertEqual(page.mode.text(), '下半场用')
            self.assertTrue(page.use_button.isHidden())  # 下半场那套不用再点「选用这套轴」
            self.choose(page, axis_page.LOWER_NONE)
            self.assertEqual(self.store.lower(), '')
            self.assertEqual(page.mode.text(), '查看中')

        def test_lower_cannot_be_the_axis_already_playing(self):
            page = self.page()
            self.choose(page, '甲')
            self.assertEqual(self.store.lower(), '')
            self.assertEqual(page.lower.currentText(), axis_page.LOWER_NONE)

        def test_deleting_the_lower_axis_clears_the_choice(self):
            page = self.page()
            self.choose(page, '乙')
            self.store.delete('乙')
            page.reload('甲')
            self.assertEqual(page.lower.currentText(), axis_page.LOWER_NONE)
            self.assertEqual(page.mode.text(), '正在用')

        def test_renaming_the_lower_axis_keeps_the_choice(self):
            page = self.page()
            self.choose(page, '乙')
            page.open('乙', use=False)
            self.assertEqual(page.mode.text(), '下半场用')
            page.title.setText('乙改')
            page.rename()
            self.assertEqual(self.store.lower(), '乙改')
            self.assertEqual(page.lower.currentText(), '乙改')
            self.assertEqual(page.mode.text(), '下半场用')
