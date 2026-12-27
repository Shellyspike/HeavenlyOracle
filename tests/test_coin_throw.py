"""Tests of ordered coin throws without a dependency on Qt."""

from itertools import product

import pytest

from heavenly_oracle import divination


@pytest.mark.parametrize("coins", list(product((2, 3), repeat=3)))
def test_ordered_throw(monkeypatch, coins):
    sequence = iter(coins)
    calls = []

    def fixed_choice(options):
        calls.append(options)
        return next(sequence)

    monkeypatch.setattr(divination, "choice", fixed_choice)

    actual, value = divination.throw_three_coins()

    assert actual == coins
    assert value == sum(coins)
    assert calls == [(2, 3)] * 3


def test_generate_line_values_uses_shared_throw(monkeypatch):
    values = [6, 7, 8, 9, 8, 7]
    sequence = iter(values)
    calls = []

    def fixed_throw():
        value = next(sequence)
        calls.append(value)
        coins = {
            6: (2, 2, 2),
            7: (3, 2, 2),
            8: (3, 3, 2),
            9: (3, 3, 3),
        }
        return coins[value], value

    monkeypatch.setattr(divination, "throw_three_coins", fixed_throw)

    assert divination.generate_line_values() == values
    assert calls == values
