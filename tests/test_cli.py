import json
import sys

import pytest

from magnetic_arena.benchmark import evaluate, reference
from magnetic_arena.cli import main
from magnetic_arena.rules import RULES, contract


@pytest.mark.parametrize(
    "flag,expected", [("--rules", contract), ("--reference", reference)]
)
def test_exports(flag, expected, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["magnetic-arena", flag])
    main()
    assert json.loads(capsys.readouterr().out) == json.loads(json.dumps(expected()))


def test_recompute_export(tmp_path, monkeypatch, capsys):
    source = tmp_path / "solution.json"
    data = dict(
        actor="test", version=RULES.version, trial=1, score=0, candidate=reference()
    )
    source.write_text(json.dumps(data))
    monkeypatch.setattr(sys, "argv", ["magnetic-arena", str(source)])
    main()
    assert json.loads(capsys.readouterr().out) == evaluate(reference())
    source.write_text(json.dumps(data | {"version": "invalid"}))
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
