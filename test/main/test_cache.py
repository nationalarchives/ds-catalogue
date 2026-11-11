from django.test import SimpleTestCase

from app.main.cache import department_name


class DepartmentNameTests(SimpleTestCase):
    """Tests the department name is derived from the department title."""

    def test_department_name(self):
        for title, expected in (
            ("Records of the Alienation Office", "Records of the Alienation Office"),
            (
                '<span class="title">Inquiry into the Death of Stephen Lawrence</span>',
                "Inquiry into the Death of Stephen Lawrence",
            ),
            (" Records of the Litvinenko Inquiry", "Records of the Litvinenko Inquiry"),
        ):
            with self.subTest(title=title):
                self.assertEqual(department_name(title), expected)
