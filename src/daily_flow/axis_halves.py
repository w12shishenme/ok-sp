"""上下半场两套轴：换场检测。纯判断，只看左下角轮盘认出来的人，不问窗口、不发送输入。

上半场 -> 下半场，满足一条就换：
  1. 轮盘上认出的是下半场那队人：至少 2 位（只有 1 人的队伍 1 位）逐位对上、没有一位认成别人，连续够久；
  2. 上半场那队人已经确认在场过，之后轮盘看得见（角标在），却认不出上半场的人，或者认出的人里
     有和上半场队伍位置对不上的（长着别人的脸，就不可能是上半场），连续够久。
     下半场角色没有轮盘头像模板、认不出来时靠这一条；
  3. 两队有同位置的同一个人时（实机两队 2 号位都是汀思黎），下半场可能只认得出这一个人：没有冲突，
     却凑不出下半场那队人。上半场整队确认在场过（armed）之后，或者本场开场以来从没认过上半队，
     轮盘上只剩这种两队共用位置的脸、凑不出整队，持续更久（PARTIAL）也算换场；
  4. 实机两场战斗各自一队：第二场开场直接是下半队，没机会先见到上半队（armed 永远不成）。轮盘看得见、
     还没见过上半队时，认出的脸与上半场位置对不上、却对得上下半场（bad_up>0、bad_lo==0、ok_lo>0），
     持续 OPEN 也算本场就是下半场。
下半场 -> 上半场：又稳定认出上半场那队人满 BACK 秒才退回，免得一帧误读来回跳。

轮盘头像只能认出现有模板里有的角色（assets/chars/wheel 与 configs/char_wheel_cache），其余靠任务在
上半场开打时用 learn_wheel_from_frame 留模板。各阈值是起点，须按实机换场录像核对后再定。"""
from src.daily_flow.axis import EMPTY
from src.daily_flow.char_catalog import resolve_character

CONFIRM = .5     # 下半场那队人在轮盘上连续出现多久算换场
GONE = .8        # 上半场的人看不见、轮盘还在，持续多久算换场
PARTIAL = 2.      # 只剩两队共用位置的脸、没冲突也凑不出整队时，持续多久才算换场（比 GONE 保守得多）
OPEN = .8        # 开场还没见过上半队，认出的脸与上半场冲突却对得上下半场：持续多久算本场就是下半场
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
        self._lower, self._gone, self._partial, self._open, self._back = (
            _Run(), _Run(), _Run(), _Run(), _Run())

    def _reset(self):
        for run in (self._lower, self._gone, self._partial, self._open, self._back):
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
            # 上半场的人不在了：轮盘看得见（角标在），却认不出上半场的人（一个都没有），
            # 或者认出来的人里有和上半场队伍位置对不上的（bad_up>0：长着别人的脸就不可能是上半场）
            if visible and not upper_here and (ok_up == 0 or bad_up > 0):
                self._gone.hit(now)
            else:
                self._gone.clear()
            # 只认得出两队共用位置的那张脸（如 2 号位汀思黎）：没有冲突，却凑不出上半场整队，也凑不出下半场整队。
            # 上半场整队确认看到过（armed）之后，或本场开场以来从没见过上半队（第二场开场就是下半队）时，
            # 这种样子够久也算换场（PARTIAL 比 GONE/OPEN 保守）。
            if (visible and not upper_here and bad_up == 0
                    and ok_up > 0 and ok_lo > 0 and bad_lo == 0):
                self._partial.hit(now)
            elif members is None:
                self._partial.expired(now)
            else:
                self._partial.clear()
            # 开场就是下半队：还没见过上半队（未 armed），轮盘看得见，认出的脸和上半场位置对不上（bad_up>0）、
            # 却对得上下半场（bad_lo==0 且认出了下半队的人）。实机第二场开场只认得出 3 号位馨西亚二世时靠这一条。
            if (visible and not self.armed and not upper_here and bad_up > 0
                    and ok_lo > 0 and bad_lo == 0):
                self._open.hit(now)
            elif members is None:
                self._open.expired(now)
            else:
                self._open.clear()
            if (self._lower.long(now, CONFIRM)
                    or self._open.long(now, OPEN)
                    or (self.armed and self._gone.long(now, GONE))
                    or self._partial.long(now, PARTIAL)):
                return self._to(1)
            return None
        self._lower.clear()
        self._gone.clear()
        self._partial.clear()
        self._open.clear()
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
