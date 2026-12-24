"""AC-14 and stage registration: what makes a stage run again, what lets it be skipped, and what a failure does.

The interface these tests expect from ``common_studio.catalog``:

* ``StageRunner(catalog, version=None)``; ``version`` defaults to the project version.
* ``register(name, func, inputs=(), outputs=(), config=None, seed=None, assets=None)``: ``inputs`` and ``outputs``
  are file paths, ``config`` is a JSON-able mapping and ``assets`` maps an asset's name to its sha256. Stages run in
  the order registered. ``func(ctx)`` gets ``ctx.inputs``, ``ctx.outputs``, ``ctx.config`` and ``ctx.seed``, and
  fails by raising.
* ``run(recording_id, score_hash=None, waivers=())`` returns a result with ``passed``, ``stage`` (the stage that
  failed, else ``None``), ``ran`` and ``skipped`` (stage names).
"""

import tomllib
from pathlib import Path

import pytest

from common_studio import Waiver
from common_studio.catalog import Catalog, StageRunner

RID = "fixture-etude--plain"
NAMES = ("first", "second", "third")


class Pipeline:
    """Three chained stages. Every setting a test changes between runs is an attribute."""

    def __init__(self, folder):
        self.folder = folder
        self.source = folder / "source.txt"
        self.source.write_text("notes")
        self.outputs = [folder / f"{name}.out" for name in NAMES]
        self.catalogue = folder / "catalogue.sqlite"
        self.run_args = {"score_hash": "a" * 64, "waivers": ()}
        self.settings = {"config": {"gain": 1}, "seed": 7, "assets": {"reed-pipe": "b" * 64}}
        self.version = "1.0.0"
        self.broken = None

    def stage(self, name, ctx):
        if self.broken == name:
            raise RuntimeError("deliberate")
        # The output depends on the input file only, so re-running a stage rewrites the same bytes.
        Path(ctx.outputs[0]).write_bytes(Path(ctx.inputs[0]).read_bytes() + name.encode())

    def run(self):
        """Run with a freshly opened catalogue and runner. The settings belong to the second stage."""
        with Catalog(self.catalogue) as catalog:
            runner = StageRunner(catalog, version=self.version)
            previous = self.source
            for name, output in zip(NAMES, self.outputs):
                extra = self.settings if name == "second" else {}
                runner.register(name, lambda ctx, name=name: self.stage(name, ctx),
                                inputs=[previous], outputs=[output], **extra)
                previous = output
            return runner.run(RID, **self.run_args)

    def events(self):
        with Catalog(self.catalogue) as catalog:
            return catalog.events(RID)

    def hashes(self, stage):
        return [e.input_hash for e in self.events() if e.stage == stage]


@pytest.fixture
def pipeline(tmp_path):
    p = Pipeline(tmp_path)
    first = p.run()
    assert first.passed and first.stage is None
    assert tuple(first.ran) == NAMES and tuple(first.skipped) == ()
    return p


def assert_ran(result, ran):
    assert result.passed
    assert tuple(result.ran) == ran
    assert tuple(result.skipped) == NAMES[:len(NAMES) - len(ran)]


def test_nothing_changed_skips_every_stage(pipeline):
    assert_ran(pipeline.run(), ())
    assert len(pipeline.events()) == 3


def test_a_changed_input_file_runs_the_stages_again(pipeline):
    pipeline.source.write_text("other notes")
    assert_ran(pipeline.run(), NAMES)
    old, new = pipeline.hashes("first")
    assert old != new


def test_a_changed_upstream_output_changes_the_downstream_input_hash(pipeline):
    pipeline.source.write_text("other notes")
    pipeline.run()
    for name in ("second", "third"):
        old, new = pipeline.hashes(name)
        assert old != new


@pytest.mark.parametrize("key, value", [
    ("score_hash", "c" * 64),
    ("waivers", (Waiver("harmony-clash", "the clash is intended here", (1,)),)),
])
def test_a_changed_score_hash_or_waiver_runs_the_stages_again(pipeline, key, value):
    pipeline.run_args[key] = value
    assert_ran(pipeline.run(), NAMES)
    for name in NAMES:
        old, new = pipeline.hashes(name)
        assert old != new
    assert_ran(pipeline.run(), ())


def test_a_changed_waiver_reason_runs_the_stages_again(pipeline):
    pipeline.run_args["waivers"] = (Waiver("harmony-clash", "the clash is intended here"),)
    pipeline.run()
    pipeline.run_args["waivers"] = (Waiver("harmony-clash", "a different written reason"),)
    assert_ran(pipeline.run(), NAMES)


@pytest.mark.parametrize("key, value", [
    ("config", {"gain": 2}),
    ("seed", 8),
    ("assets", {"reed-pipe": "d" * 64}),
])
def test_a_changed_stage_setting_runs_that_stage_and_those_after_it(pipeline, key, value):
    pipeline.settings[key] = value
    assert_ran(pipeline.run(), ("second", "third"))
    old, new = pipeline.hashes("second")
    assert old != new
    assert len(pipeline.hashes("first")) == 1
    assert_ran(pipeline.run(), ())


def test_a_changed_project_version_runs_the_stages_again(pipeline):
    pipeline.version = "1.0.1"
    assert_ran(pipeline.run(), NAMES)
    for name in NAMES:
        old, new = pipeline.hashes(name)
        assert old != new


def test_the_default_version_is_the_project_version(tmp_path):
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    declared = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]

    def run(**kwargs):
        with Catalog(tmp_path / "catalogue.sqlite") as catalog:
            runner = StageRunner(catalog, **kwargs)
            runner.register("only", lambda ctx: None)
            return runner.run(RID)

    assert tuple(run().ran) == ("only",)
    assert tuple(run(version=declared).skipped) == ("only",)
    assert tuple(run(version=declared + ".post1").ran) == ("only",)


@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("damage", ["missing", "altered"])
def test_an_output_that_no_longer_matches_runs_its_stage_and_those_after_it(pipeline, index, damage):
    output = pipeline.outputs[index]
    original = output.read_bytes()
    if damage == "missing":
        output.unlink()
    else:
        output.write_bytes(b"tampered")
    assert_ran(pipeline.run(), NAMES[index:])
    assert output.read_bytes() == original


def test_everything_after_a_rerun_stage_runs_again_even_with_no_shared_files(tmp_path):
    def run(seed):
        with Catalog(tmp_path / "catalogue.sqlite") as catalog:
            runner = StageRunner(catalog)
            runner.register("one", lambda ctx: None)
            runner.register("two", lambda ctx: None, seed=seed)
            runner.register("three", lambda ctx: None)
            return runner.run(RID)

    run(1)
    result = run(2)
    assert tuple(result.skipped) == ("one",)
    assert tuple(result.ran) == ("two", "three")


def test_a_failure_names_the_stage_and_stops_the_run(tmp_path):
    p = Pipeline(tmp_path)
    p.broken = "second"
    result = p.run()
    assert result.passed is False
    assert result.stage == "second"
    assert tuple(result.ran) == ("first", "second")
    assert [(e.stage, e.verdict) for e in p.events()] == [("first", "passed"), ("second", "failed")]
    assert not p.outputs[2].exists()


def test_a_failed_stage_runs_again_though_its_inputs_are_the_same(tmp_path):
    p = Pipeline(tmp_path)
    p.broken = "second"
    p.run()
    p.broken = None
    assert_ran(p.run(), ("second", "third"))
    old, new = p.hashes("second")
    assert old == new


def test_only_the_last_run_counts_toward_a_skip(pipeline):
    pipeline.settings["seed"] = 8
    pipeline.broken = "second"
    assert not pipeline.run().passed
    pipeline.settings["seed"] = 7  # the inputs of the earlier passing run, whose outputs are still there
    pipeline.broken = None
    assert_ran(pipeline.run(), ("second", "third"))


def test_a_stage_is_a_named_callable_with_declared_inputs_and_outputs(tmp_path):
    left, right = tmp_path / "left.txt", tmp_path / "right.txt"
    left.write_text("l")
    right.write_text("r")
    outputs = [tmp_path / "joined.txt", tmp_path / "size.txt"]
    seen = {}

    def join(ctx):
        seen.update(inputs=[Path(p) for p in ctx.inputs], outputs=[Path(p) for p in ctx.outputs],
                    config=ctx.config, seed=ctx.seed)
        text = "".join(Path(p).read_text() for p in ctx.inputs)
        Path(ctx.outputs[0]).write_text(text)
        Path(ctx.outputs[1]).write_text(str(len(text)))

    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        runner = StageRunner(catalog)
        runner.register("a-later-stage", join, inputs=[left, right], outputs=outputs,
                        config={"mode": "plain"}, seed=3)
        result = runner.run(RID)

    assert result.passed and tuple(result.ran) == ("a-later-stage",)
    assert seen == {"inputs": [left, right], "outputs": outputs, "config": {"mode": "plain"}, "seed": 3}
    assert outputs[0].read_text() == "lr"
