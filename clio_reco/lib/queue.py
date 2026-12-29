"""Vilka verk ska stå på tur att betygsättas? (ren Python)

Räkningen är deterministisk och använder ingen AI. Först egna lästa utan betyg,
sedan verk man inte har någon läsning på: sådant många andra läst och sådant där
gruppens betyg går isär.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import pvariance

ROUND_SIZE = 5
# Så många av fem platser går till verk där betygen går isär.
DIVISIVE_SHARE = 2
# Trösklarna hindrar att urvalet avslöjar vad en enskild person läst eller tyckt.
MIN_READERS = 2
MIN_RATINGS = 3


@dataclass(frozen=True)
class GroupWork:
    """Vad andra i mina smakgrupper har gjort med ett verk."""

    work: int
    readers: int = 0
    scores: tuple = ()


def _common(works):
    eligible = [w for w in works if w.readers >= MIN_READERS]
    return [w.work for w in sorted(eligible, key=lambda w: (-w.readers, w.work))]


def _divisive(works):
    spread = [(pvariance(w.scores), w) for w in works if len(w.scores) >= MIN_RATINGS]
    spread = [(value, w) for value, w in spread if value > 0]
    spread.sort(key=lambda pair: (-pair[0], -len(pair[1].scores), pair[1].work))
    return [w.work for _value, w in spread]


def _from_group(works, count):
    """Upp till `count` verk, sorterade på id så att platsen inte avslöjar urvalsgrund."""
    divisive_slots = (count * DIVISIVE_SHARE + 2) // ROUND_SIZE
    common, divisive = _common(works), _divisive(works)
    picked = common[:count - divisive_slots]
    picked += [w for w in divisive if w not in picked][:count - len(picked)]
    picked += [w for w in common if w not in picked][:count - len(picked)]
    return sorted(picked)


def eligible(own_unrated, group_works):
    """Alla verk som kön kan komma att visa, med samma trösklar som urvalet."""
    return set(own_unrated) | set(_common(group_works)) | set(_divisive(group_works))


def select(own_unrated, group_works, skip=frozenset(), count=ROUND_SIZE):
    """Id för nästa omgång.

    ``own_unrated`` är egna lästa utan betyg, i den ordning de ska visas.
    ``group_works`` får bara innehålla verk man själv inte har något på.
    ``skip`` har redan visats utan svar och kommer tillbaka först när inget
    annat finns kvar.
    """
    def pick(own, others):
        picked = list(own[:count])
        if len(picked) < count:
            picked += _from_group(others, count - len(picked))
        return picked

    fresh = pick([w for w in own_unrated if w not in skip],
                 [w for w in group_works if w.work not in skip])
    return fresh or pick(own_unrated, group_works)
