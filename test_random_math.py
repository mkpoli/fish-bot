"""Tests for the CSPRNG random_draw and sandboxed AST calculate tools."""

import math
import secrets

import pytest

import fish_bot
from test_fish_bot import ROOM, FakeMatrix


def make_lookup(tmp_path):
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", memory=False)
    lookup.here, lookup.asked_in, lookup.caller = ROOM, "$e1", "@member:example"
    return lookup


# --- random_draw tests ---


def test_random_draw_uses_os_csprng_and_registered_in_specs(tmp_path):
    assert isinstance(fish_bot._SYSTEM_RANDOM, secrets.SystemRandom)
    lookup = make_lookup(tmp_path)
    names = {tool["name"] for tool in lookup.specs()}
    assert {"random_draw", "calculate"} <= names
    assert {"random_draw", "calculate"} <= fish_bot.DEEPSEEK_FREE_TOOLS
    assert {"random_draw", "calculate"} <= set(fish_bot.LOGGED_LOOKUPS)
    assert "random_draw" in fish_bot.PERSONA_PROMPT and "calculate" in fish_bot.PERSONA_PROMPT


def test_random_draw_int_range_and_distribution(tmp_path):
    lookup = make_lookup(tmp_path)
    # Single draw in [0, 50]
    res = lookup.run("random_draw", {"mode": "int", "low": 0, "high": 50})
    assert res["mode"] == "int" and 0 <= res["value"] <= 50 and res["values"] == [res["value"]]
    # Repeated draws across 60 samples should not stick to a single constant like 37
    samples = [lookup.run("random_draw", {"mode": "int", "low": 0, "high": 50})["value"] for _ in range(60)]
    assert len(set(samples)) >= 15

    # Unique draws
    uniq = lookup.run("random_draw", {"mode": "int", "low": 1, "high": 10, "count": 10, "unique": True})
    assert sorted(uniq["values"]) == list(range(1, 11))

    # Huge range unique sample (must not materialize full range)
    huge = lookup.run("random_draw", {"mode": "int", "low": 0, "high": 10**12, "count": 5, "unique": True})
    assert len(set(huge["values"])) == 5 and all(0 <= v <= 10**12 for v in huge["values"])


def test_random_draw_float_coin_choice_shuffle(tmp_path):
    lookup = make_lookup(tmp_path)
    fl = lookup.run("random_draw", {"mode": "float", "low": 1.5, "high": 2.5, "count": 4, "precision": 3})
    assert len(fl["values"]) == 4 and all(1.5 <= v <= 2.5 for v in fl["values"])

    coin = lookup.run("random_draw", {"mode": "coin", "count": 10})
    assert coin["heads"] + coin["tails"] == 10 and set(coin["values"]) <= {"heads", "tails"}

    choice = lookup.run("random_draw", {"mode": "choice", "items": ["甲", "乙", "丙", "丁"], "count": 3, "unique": True})
    assert len(set(choice["values"])) == 3 and set(choice["values"]) <= {"甲", "乙", "丙", "丁"}

    shuf = lookup.run("random_draw", {"mode": "shuffle", "items": ["A", "B", "C", "D"]})
    assert sorted(shuf["items"]) == ["A", "B", "C", "D"]


def test_random_draw_dice_notation_and_keep_drop():
    class FixedRng:
        def __init__(self, seq):
            self.seq = iter(seq)

        def randint(self, lo, hi):
            return next(self.seq)

    res = fish_bot.run_random_draw({"mode": "dice", "dice": "4d6kh3+2"}, rng=FixedRng([2, 6, 4, 5]))
    assert res["rolls"] == [2, 6, 4, 5]
    assert res["kept"] == [6, 4, 5] and res["dropped"] == [2]
    assert res["modifier"] == 2 and res["total"] == 17

    res2 = fish_bot.run_random_draw({"dice": "4d6dl1"}, rng=FixedRng([1, 5, 3, 4]))
    assert res2["kept"] == [5, 3, 4] and res2["dropped"] == [1] and res2["total"] == 12

    res3 = fish_bot.run_random_draw({"dice": "d20-3"}, rng=FixedRng([15]))
    assert res3["rolls"] == [15] and res3["total"] == 12


@pytest.mark.parametrize("bad_args", [
    {"mode": "int", "low": 10, "high": 5},
    {"mode": "int", "low": 1, "high": 3, "count": 5, "unique": True},
    {"mode": "int", "low": 0, "high": 10, "count": 21},
    {"mode": "int", "low": True, "high": 10},
    {"mode": "float", "low": 10**400, "high": 10**400 + 1},
    {"mode": "float", "low": 0.14, "high": 0.14, "precision": 1},
    {"mode": "dice", "dice": "101d6"},
    {"mode": "dice", "dice": "1d6" + " " * 200 + "X"},
    {"mode": "dice", "dice": "2d1"},
    {"mode": "dice", "dice": "4d6dl4"},
    {"mode": "dice", "dice": "not-dice"},
    {"mode": "choice", "items": []},
    {"mode": "choice", "items": [True]},
    {"mode": "shuffle", "items": [float("inf")]},
    {"mode": "choice", "items": ["x" * 201]},
    {"mode": "choice", "items": ["a", "b"], "count": 3, "unique": True},
])
def test_random_draw_rejects_invalid_inputs(bad_args):
    with pytest.raises(ValueError):
        fish_bot.run_random_draw(bad_args)


# --- calculate tests ---


@pytest.mark.parametrize("expr, expected", [
    ("2 + 3 * 4", 14),
    ("(10 - 3) ** 2 // 5", 9),
    ("17 % 5", 2),
    ("-5 + +8", 3),
    ("sqrt(144)", 12.0),
    ("floor(3.9) + ceil(3.1)", 7),
    ("abs(-42)", 42),
    ("round(3.14159, 2)", 3.14),
    ("gcd(48, 18, 30)", 6),
    ("lcm(12, 18)", 36),
    ("comb(52, 5)", 2598960),
    ("perm(5, 3)", 60),
    ("factorial(10)", 3628800),
    ("degrees(pi)", 180.0),
    ("radians(180)", math.pi),
    ("log2(1024)", 10.0),
    ("log10(1000)", 3.0),
    ("log(8, 2)", 3.0),
    ("mean(10, 20, 30)", 20.0),
    ("mean([10, 20, 30])", 20.0),
    ("median(1, 9, 3, 7)", 5.0),
    ("sum(1, 2, 3, 4)", 10),
    ("min(5, -2, 9)", -2),
    ("max(5, -2, 9)", 9),
    ("hex(255)", "0xff"),
    ("bin(10)", "0b1010"),
    ("oct(64)", "0o100"),
])
def test_calculate_expressions(expr, expected):
    res = fish_bot.run_calculate({"expression": expr})
    if isinstance(expected, float):
        assert math.isclose(res["result"], expected, rel_tol=1e-9)
    else:
        assert res["result"] == expected


def test_calculate_base_conversion_and_trig(tmp_path, caplog):
    lookup = make_lookup(tmp_path)
    with caplog.at_level("INFO", logger="fish-bot"):
        res = lookup.run("calculate", {"expression": "255 + 1", "base": "hex"})
    assert res["result"] == 256 and res["formatted"] == "0x100"
    assert any("lookup calculate: 255 + 1" in rec.message for rec in caplog.records)

    trig = lookup.run("calculate", {"expression": "sin(pi/2) + cos(0) + atan2(1, 1)"})
    assert math.isclose(trig["result"], 2.0 + math.pi / 4, rel_tol=1e-9)


@pytest.mark.parametrize("bad_expr", [
    "",
    "9**9**9",
    "2**10000",
    "10**350",
    "factorial(100000)",
    "factorial(171)",
    "factorial(-1)",
    "exp(1000)",
    "(-1)**0.5",
    "1 / 0",
    "1 // 0",
    "1 % 0",
    "__import__('os').system('id')",
    "open('/etc/passwd')",
    "(lambda x: x)(1)",
    "[x for x in [1, 2]]",
    "pi.__class__",
    "1 << 1000000",
    "comb(1001, 5)",
    " + ".join(["1"] * 100),  # exceeds AST node cap
    "+" * 30 + "1",  # exceeds depth cap
    "abs(" * 30 + "1" + ")" * 30,  # exceeds depth cap
    "bin(2**500)",  # exceeds formatted size cap
])
def test_calculate_blocks_dos_and_unsafe_syntax(bad_expr):
    with pytest.raises(ValueError):
        fish_bot.run_calculate({"expression": bad_expr})


def test_calculate_base_output_enforces_size_cap():
    with pytest.raises(ValueError):
        fish_bot.run_calculate({"expression": "2**500", "base": "bin"})
