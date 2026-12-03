from dataclasses import replace
from pathlib import Path

import pytest

from src.gtmce import core


def audio_task(path: Path, delta_seconds: float) -> core.AudioAdjustTask:
    return core.AudioAdjustTask(
        path=path,
        delta_seconds=delta_seconds,
        codec="ac3",
        bitrate="192k",
        sample_rate="48000",
        channel_layout="stereo",
        original_codec="ac3",
        original_bitrate="192k",
        original_sample_rate="48000",
        original_channel_layout="stereo",
    )


def test_positive_adjust_exposes_the_continuation_and_reuses_original_backup(tmp_path, monkeypatch):
    track = tmp_path / "tur.ac3"
    track.write_bytes(b"original audio")
    commands: list[list[str]] = []

    def fake_run(args, _log, **_kwargs):
        commands.append(args)
        Path(args[-1]).write_bytes(b"generated audio")

    monkeypatch.setattr(core, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(core, "run_cancellable_logged_process", fake_run)

    output = core.run_audio_adjust_task(audio_task(track, 5), lambda _message: None)

    backup = tmp_path / "tur.source.ac3"
    assert output == track
    assert backup.read_bytes() == b"original audio"
    assert track.read_bytes() == b"generated audio"
    assert "-filter_complex" not in commands[0]
    assert commands[0][commands[0].index("-f") + 1] == "lavfi"
    append = tmp_path / "tur.1.ac3"
    assert core.read_audio_adjust_delay_append_path(track) == append
    assert append.read_bytes() == backup.read_bytes()

    roots, append_paths, _append_names = core.discover_media_track_paths_with_appends(tmp_path)
    assert roots == [track]
    assert append_paths[track.name.lower()] == (append,)

    core.run_audio_adjust_task(audio_task(track, 4), lambda _message: None)

    assert backup.read_bytes() == b"original audio"
    assert track.read_bytes() == b"generated audio"
    assert len(commands) == 2


def test_conversion_followed_by_timing_changes_reuses_the_undelayed_audio(tmp_path, monkeypatch):
    original = tmp_path / "fr.dts"
    original.write_bytes(b"original DTS")
    commands = []

    def fake_run(args, _log, **_kwargs):
        commands.append(args)
        Path(args[-1]).write_bytes(b"generated AC3")

    monkeypatch.setattr(core, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(core, "run_cancellable_logged_process", fake_run)
    task = replace(audio_task(original, 0), original_codec="dts", speed_factor=25 / 24, volume_multiplier=1.4)
    log = lambda _message: None
    output = core.run_audio_adjust_task(task, log)
    assert output == tmp_path / "fr.ac3"
    cache = core.audio_adjust_undelayed_path(output)
    assert "atempo=" in " ".join(commands[0])
    assert len(commands) == 1

    for seconds in (-1, -0.5):
        core.run_audio_adjust_task(replace(task, path=output, delta_seconds=seconds), log)
        assert commands[-1][commands[-1].index("-i") + 1] == str(cache)
        assert commands[-1][commands[-1].index("-c:a") + 1] == "copy"
    assert len(commands) == 3
    assert core.audio_adjust_settings(output)["speed_factor"] == task.speed_factor
    assert core.audio_adjust_settings(output)["volume_multiplier"] == 1.4

    core.run_audio_adjust_task(replace(task, path=output, delta_seconds=1), log)
    assert len(commands) == 4
    assert core.read_audio_adjust_delay_append_path(output) == tmp_path / "fr.1.ac3"
    assert core.restore_audio_adjust_original(output) == original
    assert original.read_bytes() == b"original DTS"
    assert not cache.exists() and not (tmp_path / "fr.1.ac3").exists()


def test_positive_delay_preserves_user_numbered_parts_and_rolls_back_on_failure(tmp_path, monkeypatch):
    track = tmp_path / "en.eac3"
    parts = [tmp_path / f"en.{index}.eac3" for index in (1, 2)]
    for path in [track, *parts]:
        path.write_bytes(path.name.encode())
    monkeypatch.setattr(core, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(core, "run_cancellable_logged_process",
                        lambda args, _log, **_kwargs: Path(args[-1]).write_bytes(b"silence"))
    task = replace(audio_task(track, 1), codec="eac3", original_codec="eac3")
    core.run_audio_adjust_task(task, lambda _message: None)

    append = tmp_path / "en.3.eac3"
    roots, appends, _ = core.discover_media_track_paths_with_appends(tmp_path)
    assert roots == [track]
    assert appends[track.name] == (append, *parts)
    assert append.read_bytes() == b"en.eac3"

    def fail(*_args, **_kwargs):
        raise core.UserVisibleError("FFmpeg failed")

    monkeypatch.setattr(core, "run_cancellable_logged_process", fail)
    with pytest.raises(core.UserVisibleError, match="FFmpeg failed"):
        core.run_audio_adjust_task(replace(task, delta_seconds=-1), lambda _message: None)
    assert track.read_bytes() == b"silence"
    assert core.read_audio_adjust_delay_append_path(track) == append
    assert core.restore_audio_adjust_original(track) == track
    assert track.read_bytes() == b"en.eac3" and not append.exists()
    assert [path.read_bytes() for path in parts] == [path.name.encode() for path in parts]


def test_legacy_codec_change_migrates_before_copying_packets(tmp_path, monkeypatch):
    track = tmp_path / "fr.ac3"
    track.write_bytes(b"old AC3")
    original = tmp_path / "fr.source.dts"
    original.write_bytes(b"first DTS")
    commands = []

    def fake_run(args, _log, **_kwargs):
        commands.append(args)
        Path(args[-1]).write_bytes(b"new AC3")

    monkeypatch.setattr(core, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(core, "run_cancellable_logged_process", fake_run)
    monkeypatch.setattr(core, "audio_probe_defaults", lambda path: {
        "codec": "dts", "bitrate": "1536k", "sample_rate": "48000", "channel_layout": "stereo",
    })
    task = audio_task(track, -1)
    core.run_audio_adjust_task(task, lambda _message: None)
    core.run_audio_adjust_task(replace(task, delta_seconds=-0.5), lambda _message: None)
    assert [cmd[cmd.index("-c:a") + 1] for cmd in commands] == ["ac3", "copy", "copy"]
    assert commands[0][commands[0].index("-i") + 1] == str(original)
    restored = core.restore_audio_adjust_original(track)
    assert restored == tmp_path / "fr.dts" and restored.read_bytes() == b"first DTS"


def test_restore_original_discards_generated_version(tmp_path):
    track = tmp_path / "tur.ac3"
    backup = tmp_path / "tur.source.ac3"
    backup.write_bytes(b"original audio")
    track.write_bytes(b"generated audio")

    restored = core.restore_audio_adjust_original(track)

    assert restored == track
    assert track.read_bytes() == b"original audio"
    assert not backup.exists()


def test_restore_original_accepts_legacy_source_sidecar(tmp_path):
    track = tmp_path / "tur.ac3"
    legacy_backup = tmp_path / "tur.ac3.source"
    old_append = tmp_path / "tur.1.ac3"
    legacy_backup.write_bytes(b"original audio")
    track.write_bytes(b"generated audio")
    old_append.write_bytes(b"old generated append")

    restored = core.restore_audio_adjust_original(track)

    assert restored == track
    assert track.read_bytes() == b"original audio"
    assert not legacy_backup.exists()
    assert not old_append.exists()


def test_retained_audio_backup_is_not_discovered_as_a_mux_track(tmp_path):
    generated = tmp_path / "tur.ac3"
    backup = tmp_path / "tur.source.ac3"
    generated.write_bytes(b"generated audio")
    backup.write_bytes(b"original audio")

    assert core.discover_media_track_paths(tmp_path) == [generated]


def test_managed_delay_keeps_manual_numbered_audio_appends_in_order(tmp_path):
    base = tmp_path / "tur.ac3"
    source = tmp_path / "tur.source.ac3"
    append_one = tmp_path / "tur.1.ac3"
    append_two = tmp_path / "tur.2.ac3"
    for path in (base, source, append_one, append_two):
        path.write_bytes(path.name.encode())
    core.write_audio_adjust_delay_manifest(base, source, 9)

    roots, append_paths, _append_names = core.discover_media_track_paths_with_appends(tmp_path)

    assert roots == [base]
    assert append_paths[base.name.lower()] == (source, append_one, append_two)


def test_codec_choices_keep_source_value_and_snap_invalid_values():
    assert "317k" in core.audio_codec_bitrate_options("aac", "317k")
    assert "317k" not in core.audio_codec_bitrate_options("aac")
    assert core.snap_audio_bitrate("aac", "317k", "317k") == "317k"
    assert core.snap_audio_bitrate("opus", "640k") == "510k"
    assert core.snap_audio_bitrate("ac3", "") == "448k"
    assert core.snap_audio_bitrate("flac", "900k") == ""
    assert core.snap_audio_sample_rate("opus", "44100") == "48000"
    assert core.snap_audio_sample_rate("dts", "96000") == "48000"


def test_lossless_codec_ignores_bitrate_difference(tmp_path):
    task = audio_task(tmp_path / "tur.flac", 0)
    task.codec = task.original_codec = "flac"
    task.bitrate, task.original_bitrate = "", "900k"
    assert not core.audio_adjust_requires_reencode(task)
    assert "-b:a" not in core.ffmpeg_audio_output_args(task)
