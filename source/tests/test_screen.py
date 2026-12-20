"""screen.py: does the screen look right after what a program prints?"""

import unittest

import helper  # noqa: F401  (finds the project)  pylint: disable=unused-import
from screen import Screen


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.codes = []
        self.screen = Screen(10, 3, lambda text: None,
                             lambda number, text: self.codes.append((number, text)))

    def rows(self):
        return ["".join(cell[0] for cell in row).rstrip() for row in self.screen.lines]

    def test_text_and_new_lines(self):
        self.screen.feed("one\r\ntwo")
        self.assertEqual(self.rows(), ["one", "two", ""])

    def test_long_line_goes_on_in_the_next_row(self):
        self.screen.feed("0123456789abc")
        self.assertEqual(self.rows(), ["0123456789", "abc", ""])

    def test_rows_that_leave_at_the_top_are_history(self):
        self.screen.feed("a\r\nb\r\nc\r\nd")
        self.assertEqual(self.rows(), ["b", "c", "d"])
        self.assertEqual(len(self.screen.history), 1)

    def test_moving_the_cursor(self):
        self.screen.feed("\x1b[2;4Hx")                # row 2, column 4
        self.assertEqual(self.rows(), ["", "   x", ""])

    def test_clearing(self):
        self.screen.feed("abc\x1b[2J")
        self.assertEqual(self.rows(), ["", "", ""])

    def test_code_cut_in_two(self):
        """Output arrives in pieces, which can end in the middle of a code."""
        self.screen.feed("a\x1b[3")
        self.screen.feed("1mb")
        self.assertEqual(self.rows()[0], "ab")

    def test_message_for_project8(self):
        self.screen.feed("\x1b]9;9;C:\\Users\x1b\\")
        self.assertEqual(self.codes, [("9", "9;C:\\Users")])
        self.assertEqual(self.rows(), ["", "", ""])


if __name__ == "__main__":
    unittest.main()
