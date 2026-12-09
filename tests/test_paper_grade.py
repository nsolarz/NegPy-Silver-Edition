import pytest

from negpy.features.exposure.paper_grade import paper_grade, paper_grade_text


@pytest.mark.parametrize(
    ("iso_r", "text"),
    [
        (180, "00"),
        (175, "00"),
        (160, "0"),
        (145, "½"),
        (130, "1"),
        (120, "1½"),
        (115, "2"),
        (110, "2"),
        (90, "3"),
        (70, "4"),
        (55, "5"),
        (50, "5"),
    ],
)
def test_iso_r_reads_as_the_nearest_half_grade(iso_r, text):
    assert paper_grade_text(iso_r) == text


def test_the_grade_clamps_at_the_ends_of_the_ladder():
    assert paper_grade(250) == -1.0
    assert paper_grade(20) == 5.0


def test_a_harder_paper_has_a_higher_grade():
    grades = [paper_grade(r) for r in range(180, 49, -5)]
    assert grades == sorted(grades)
