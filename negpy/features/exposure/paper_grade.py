"""ISO-R contrast as the paper grade a darkroom printer names.

The ladder is a multigrade paper's: about R180 for grade 00, R160 for 0, R130 for 1, R110 for 2
(NegPy's normal print, PIPELINE.md), R90 for 3, R70 for 4 and R50 for 5. Between rungs the grade
runs linearly, and it reads to the nearest half grade, as filters come in half grades.
"""

# (ISO R, paper grade), softest first; grade 00 is -1.
_LADDER = ((180.0, -1.0), (160.0, 0.0), (130.0, 1.0), (110.0, 2.0), (90.0, 3.0), (70.0, 4.0), (50.0, 5.0))


def paper_grade(iso_r: float) -> float:
    """The paper grade of an ISO R value, unrounded: -1 is grade 00, clamped to 00 through 5."""
    if iso_r >= _LADDER[0][0]:
        return _LADDER[0][1]
    for (r_soft, g_soft), (r_hard, g_hard) in zip(_LADDER, _LADDER[1:]):
        if iso_r >= r_hard:
            return g_soft + (g_hard - g_soft) * (r_soft - iso_r) / (r_soft - r_hard)
    return _LADDER[-1][1]


def paper_grade_text(iso_r: float) -> str:
    """The grade to the nearest half: 00, 0, ½, 1, 1½ ... 5."""
    grade = paper_grade(iso_r)
    if grade < -0.25:
        return "00"
    halves = round(grade * 2)
    whole, half = divmod(halves, 2)
    if half and whole == 0:
        return "½"
    return f"{whole}½" if half else str(whole)
