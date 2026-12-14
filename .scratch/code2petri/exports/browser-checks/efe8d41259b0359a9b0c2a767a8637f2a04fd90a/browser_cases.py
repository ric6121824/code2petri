"""Static browser-check inputs for the walkthrough. Generate graphs without running this file."""
from builtins import len as size
import builtins as python_builtins


def create_board():
    return ['|'] + [' ' for _ in range(9)]


def catalog():
    return [range(2), len([]), str(1), int(), float(), bool(), list(), tuple(), dict(), set(), size([]), python_builtins.range(2)]


def uncertain(len):
    return [len([]), custom(range(2)), list(missing_items())]


def level0():
    return level1()


def level1():
    return level2()


def level2():
    return level3()


def level3():
    return level4()


def level4():
    return level5()


def level5():
    return level6()


def level6():
    return level7()


def level7():
    return level8()


def level8():
    return external_value()


def demo():
    marker_a = 1
    marker_b = 2
    marker_c = 3
    board = create_board()
    other_board = create_board()
    values = catalog()
    uncertain_result = uncertain(None)
    nested = level0()
    return board


demo()
