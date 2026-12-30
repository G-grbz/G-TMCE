import pytest

import src.gtmce.transcription as tr

OOM = "CUDA failed with error out of memory"
STALE = "parallel_for failed: cudaErrorInvalidDevice: invalid device ordinal"


class Engine:
    """Echoes its input; fails above `capacity` items like a full GPU."""

    def __init__(self, capacity=99, stale=False, error=OOM):
        self.capacity, self.stale, self.error = capacity, stale, error
        self.pending_stale = False
        self.calls = []

    def _call(self, items):
        self.calls.append(len(items))
        if self.pending_stale:
            self.pending_stale = False
            raise RuntimeError(STALE)
        if len(items) > self.capacity:
            self.pending_stale = self.stale
            raise RuntimeError(self.error)
        return [item[0] for item in items]

    def translate_batch(self, source, **kwargs):
        return self._call(source)

    def score_batch(self, source, target, **kwargs):
        return self._call(target)


def make(gpu, cpu=None):
    logs = []

    def load_cpu():
        assert cpu is not None, "CPU must not be needed"
        return cpu

    return tr._MemorySafeTranslator(gpu, load_cpu, logs.append), logs


def rows(count, length=4):
    return [[f"s{i}"] + ["x"] * (length - 1) for i in range(count)]


@pytest.mark.parametrize("stale", [False, True])
def test_oom_splits_batch_keeps_order_and_remembers_limit(stale):
    gpu = Engine(capacity=2, stale=stale)
    safe, _logs = make(gpu)
    expected = [f"s{i}" for i in range(8)]
    assert safe.translate_batch(rows(8), beam_size=3, max_decoding_length=20) == expected
    gpu.calls.clear()
    assert safe.translate_batch(rows(8), beam_size=3, max_decoding_length=20) == expected
    assert gpu.calls == [2, 2, 2, 2]


def test_single_item_that_never_fits_uses_cpu_and_skips_gpu_next_time():
    gpu, cpu = Engine(capacity=0, stale=True), Engine()
    safe, logs = make(gpu, cpu)
    assert safe.translate_batch(rows(2), beam_size=8, max_decoding_length=20) == ["s0", "s1"]
    attempts = len(gpu.calls)
    assert safe.translate_batch(rows(1), beam_size=8, max_decoding_length=20) == ["s0"]
    assert len(gpu.calls) == attempts
    assert cpu.calls == [1, 1, 1]
    assert sum("loading multilingual model on cpu" in line for line in logs) == 1


def test_scoring_is_bounded_by_length_not_only_by_item_count():
    gpu = Engine()
    safe, _logs = make(gpu)
    long_rows = rows(8, length=100)
    assert safe.score_batch(long_rows, long_rows, max_batch_size=8) == [f"s{i}" for i in range(8)]
    assert gpu.calls == [2, 2, 2, 2]
    gpu.calls.clear()
    short_rows = rows(20, length=4)
    safe.score_batch(short_rows, short_rows, max_batch_size=8)
    assert gpu.calls == [8, 8, 4]


@pytest.mark.parametrize("error", ["unrelated failure", STALE])
def test_errors_that_do_not_follow_an_oom_are_raised(error):
    safe, _logs = make(Engine(capacity=0, error=error))
    with pytest.raises(RuntimeError, match=error.split(":")[0]):
        safe.translate_batch(rows(1), beam_size=2, max_decoding_length=20)
