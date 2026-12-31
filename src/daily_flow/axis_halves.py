"""上下半场两套轴：换场检测。纯判断，只看左下角轮盘认出来的人，不问窗口、不发送输入。

上半场 -> 下半场，满足一条就换：
  1. 轮盘上认出的是下半场那队人：至少 2 位（只有 1 人的队伍 1 位）逐位对上、没有一位认成别人，连续够久；
  2. 上半场那队人已经确认在场过，之后轮盘看得见（角标在），却一个上半场的人都没认出来，连续够久。
     下半场角色没有轮盘头像模板、认不出来时靠这一条。
下半场 -> 上半场：又稳定认出上半场那队人满 BACK 秒才退回，免得一帧误读来回跳。

轮盘头像只能认出现有模板里有的角色（assets/chars/wheel 与 configs/char_wheel_cache），其余靠任务在
上半场开打时用 learn_wheel_from_frame 留模板。各阈值是起点，须按实机换场录像核对后再定。"""
from src.daily_flow.axis import EMPTY
from src.daily_flow.char_catalog import resolve_character

CONFIRM = .5     # 下半场那队人在轮盘上连续出现多久算换场
GONE = .8        # 上半场的人看不见、轮盘还在，持续多久算换场
BACK = 1.2       # 下半场又稳定看到上半场那队人多久才退回上半场
FRAMES = 3       # 至少几帧
GAP = .6         # 两帧之间隔这么久，前面的累计作废
PROBE = .2       # 两次看轮盘至少隔这么久


def compare(members, team):
    """轮盘认出来的 slug 和轴里写的队伍逐位比：返回 (对的位数, 认成别人的位数)。没认出的位置不算。"""
    ok = bad = 0
    for slug, name in zip(members or (), team):
        if not slug or not name or name == EMPTY:
            continue
        wanted = resolve_character(name)
        if wanted is not None and wanted.slug == slug:
            ok += 1
        else:
            bad += 1
    return ok, bad


def _need(team):
    """至少要认出几个：两人及以上认两个，只有一人时认一个。"""
    return max(1, min(2, sum(1 for name in team if name and name != EMPTY)))


class _Run:
    """同一个信号连续出现的时间与帧数。"""

    def __init__(self):
        self.since = self.last = None
        self.frames = 0

    def clear(self):
        self.since = self.last = None
        self.frames = 0

    def hit(self, now):
        if self.since is None or now-self.last > GAP:
            self.since, self.frames = now, 0
        self.last, self.frames = now, self.frames+1

    def expired(self, now):
        if self.last is not None and now-self.last > GAP:
            self.clear()

    def long(self, now, seconds):
        return self.frames >= FRAMES and now-self.since >= seconds-1e-9


class HalfSwitch:
    """现在算上半场还是下半场。look() 换场时返回新的 stage，没换返回 None。"""

    def __init__(self, upper_team, lower_team, now=0.):
        self.upper, self.lower = tuple(upper_team), tuple(lower_team)
        self.stage = 0
        self.armed = False       # 上半场那队人已经在轮盘上确认看到过
        self._lower, self._gone, self._back = _Run(), _Run(), _Run()

    def _reset(self):
        for run in (self._lower, self._gone, self._back):
            run.clear()

    def look(self, members, now, *, visible=False):
        """喂一帧轮盘头像（recognize_wheel 的 members，None 表示没认出来）；visible 为轮盘角标是否看得见。"""
        if self.stage == 0:
            self._back.clear()
            ok_up, bad_up = compare(members, self.upper)
            upper_here = bool(members) and ok_up >= _need(self.upper) and not bad_up
            if upper_here:
                self.armed = True
            # 认出的就是下半场那队人
            ok_lo, bad_lo = compare(members, self.lower)
            if bool(members) and ok_lo >= _need(self.lower) and not bad_lo:
                self._lower.hit(now)
            elif members is not None:
                self._lower.clear()   # 轮盘看清了，但不是下半场的人
            else:
                self._lower.expired(now)
            # 上半场的人不在了：轮盘看得见（角标在），却一个上半场的人都没认出来
            if visible and not upper_here and ok_up == 0:
                self._gone.hit(now)
            else:
                self._gone.clear()
            if self._lower.long(now, CONFIRM) or (self.armed and self._gone.long(now, GONE)):
                return self._to(1)
            return None
        self._lower.clear()
        self._gone.clear()
        ok_up, bad_up = compare(members, self.upper)
        if members is not None and ok_up >= _need(self.upper) and not bad_up:
            self._back.hit(now)
        elif members is not None:
            self._back.clear()
        else:
            self._back.expired(now)
        if self._back.long(now, BACK):
            return self._to(0)
        return None

    def _to(self, stage):
        self.stage = stage
        self.armed = False
        self._reset()
        return stage
