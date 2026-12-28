"""Automatic accuracy tests (eval/accuracy.py): 50 sample people with results expected from the official rules.
Any wrong match (a widow offered a postdoc fellowship, a man offered a widow pension) fails CI."""
import json

from eval.accuracy import PEOPLE, run, sample_store


def test_every_expected_result_holds():
    with open(PEOPLE, encoding="utf-8") as fh:
        people = json.load(fh)
    assert len(people) >= 50
    res = run(sample_store(), people)
    assert res["skipped"] == 0, "every scheme in people.json must be in the offline sample"
    assert res["misses"] == [], res["misses"]
