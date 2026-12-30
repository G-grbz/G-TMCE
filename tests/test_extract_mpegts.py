"""MPEG-TS recordings: subtitle formats, broadcast audio and kept timing."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from src.gtmce import core


def ts_payload(*tracks):
    return {"tracks": [
        {"id": index, "type": kind, "codec": codec, "properties": {"language": "tur", "codec_id": codec.upper()}}
        for index, kind, codec in tracks
    ]}


@pytest.fixture
def ts_source(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(core, "ffprobe_video_fps_for_source", lambda source: ({}, []))
    source = tmp_path / "recording.ts"
    source.write_bytes((b"\x47" + b"\x00" * 187) * 3)
    return source


def test_mpegts_is_recognized_by_content_and_falls_back_to_the_name(tmp_path):
    packet = b"\x47" + b"\x00" * 187
    plain = tmp_path / "plain.bin"
    plain.write_bytes(packet * 2)
    m2ts = tmp_path / "bluray.bin"
    m2ts.write_bytes((b"\x00" * 4 + packet) * 2)
    cut = tmp_path / "cut.ts"
    cut.write_bytes(b"\x01" * 400)
    mp4 = tmp_path / "renamed.ts"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 400)
    assert [core.source_is_mpegts(path) for path in (plain, m2ts, cut, mp4)] == [True, True, True, False]


def test_dvb_and_teletext_subtitles_use_formats_ffmpeg_can_write(tmp_path, ts_source):
    items = core.build_extract_items(ts_payload(
        (0, "video", "h264"), (1, "audio", "mp2"),
        (3, "subtitles", "dvb_subtitle"), (5, "subtitles", "dvb_teletext"),
    ), ts_source)
    assert [item.extension for item in items] == ["h264", "mp2", "mks", "srt"]
    folder = tmp_path / "tracks"
    args = core.build_ffmpeg_extract_args(ts_source, folder, items)
    dvb = args.index(str(folder / items[2].output_name))
    assert args[dvb - 6:dvb] == ["-map", "0:3", "-c", "copy", "-f", "matroska"]
    # Teletext decoder options are input options for that stream alone.
    assert args.index("-txt_page:5") < args.index("-i")
    assert "microdvd" not in args and not any(str(arg).endswith(".sub") for arg in args)
    assert core.media_kind_from_path(Path(items[2].output_name)) == "subtitle"


def test_empty_subtitles_are_removed_and_reported(tmp_path, ts_source):
    items = core.build_extract_items(ts_payload(
        (1, "subtitles", "dvb_subtitle"), (2, "subtitles", "dvb_subtitle"), (3, "subtitles", "dvb_teletext"),
    ), ts_source)
    folder = tmp_path / "tracks"
    folder.mkdir()
    paths = [folder / item.output_name for item in items]
    paths[0].write_bytes(b"matroska header only")
    core.extracted_track_packets_path(paths[0]).write_text("#tb 0: 1/90000\n")
    paths[1].write_bytes(b"matroska with subtitles")
    core.extracted_track_packets_path(paths[1]).write_text("#tb 0: 1/90000\n0, 0, 0, 0, 5, 0x1\n")
    paths[2].write_bytes(b"")
    assert core.finish_ffmpeg_extract(ts_source, folder, items) == [paths[0].name, paths[2].name]
    assert list(folder.iterdir()) == [paths[1]]


def test_packet_timestamps_are_sorted_and_keep_one_entry_per_packet(tmp_path):
    packets = tmp_path / "packets.txt"
    packets.write_text(
        "#software: x\n#tb 0: 1/90000\n"
        "0, 0, 7200, 1800, 10, 0x1, S=1, MPEGTS Stream ID, 1, 0x1\n"
        "0, 1800, 3600, 1800, 10, 0x1\n"
        "0, NOPTS, NOPTS, 1800, 10, 0x1\n"
        "0, 5400, NOPTS, 1800, 10, 0x1\n"
    )
    assert core.read_packet_timestamps(packets) == [40, 60, 60, 80]


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("ffmpeg", "ffprobe", "mkvmerge")), reason="Media tools not installed",
)
def test_latm_recording_keeps_the_late_video_start(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "third_party_tool_path", lambda tool, **kwargs: shutil.which(tool))
    monkeypatch.setattr(core, "ffmpeg_path", lambda: shutil.which("ffmpeg"))
    monkeypatch.setattr(core, "ffprobe_path", lambda auto_install=False: shutil.which("ffprobe"))
    source = tmp_path / "recording.ts"
    subprocess.run([
        "ffmpeg", "-v", "error", "-itsoffset", "0.8", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=2",
        "-f", "lavfi", "-i", "sine=d=3:r=48000", "-map", "0", "-map", "1",
        "-c:v", "mpeg2video", "-c:a", "aac", "-mpegts_flags", "latm", str(source),
    ], check=True)
    folder = tmp_path / "tracks"
    items = core.build_extract_items(core.identify_extract_source(source), source)
    assert [item.codec for item in items] == ["mpeg2video", "aac_latm"]
    args, _, _ = core.build_extract_command(source, folder, items)
    subprocess.run(args, check=True, capture_output=True)
    assert core.finish_ffmpeg_extract(source, folder, items) == []

    paths = {core.media_kind_from_path(path): path for path in core.discover_media_track_paths(folder)}
    video, audio = (core.read_extracted_track_timing(paths[kind]) for kind in ("video", "audio"))
    assert float(video["first_timestamp_ms"] - audio["first_timestamp_ms"]) == pytest.approx(800, abs=60)
    assert not list(folder.rglob("*.packets.txt"))
    config = core.create_auto_template_config(folder)
    mux, _ = core.build_mkvmerge_args(config, folder, folder / "out.mkv", "", False, video_fps="25")
    assert mux.count("--timestamps") == 2
    assert subprocess.run(mux, cwd=folder, capture_output=True).returncode == 0


def write_timing(folder, name, times, kind="audio", fps=""):
    path = folder / name
    path.write_bytes(b"raw track")
    core.extracted_track_timestamps_path(path).write_text(
        "# timestamp format v2\n" + "".join(f"{value}\n" for value in times)
    )
    core.write_extracted_track_timing(folder, [core.ExtractItem(
        key="track:0", kind="track", item_id=0, label="track", output_name=name, track_type=kind, source_fps=fps,
    )])
    return path


@pytest.mark.parametrize(("times", "expected"), [
    ([0, 24, 48, 72, 96], None),
    ([0, 24, 96, 120, 144], (1, 48)),
    ([500, 524, 548, 572, 596], (0, 0)),  # Starts late.
    ([0, 0, 0, 72, 72, 72, 144, 144, 144], None),  # Laced blocks repeat times.
])
def test_audio_gaps_come_from_the_saved_timestamps(tmp_path, times, expected):
    gaps = core.audio_source_gaps(write_timing(tmp_path, "tur.mp2", times))
    assert (gaps and (gaps.count, gaps.missing_ms)) == expected


@pytest.mark.parametrize(("times", "fields"), [([0, 20, 40, 60, 80], {1}), ([0, 40, 80, 120, 160], set())])
def test_field_coded_video_drops_the_misleading_frame_statistics(tmp_path, monkeypatch, times, fields):
    monkeypatch.setattr(core, "third_party_tool_path", lambda tool, **kwargs: tool)
    write_timing(tmp_path, "und.25.h264", times, "video", "25")
    durations, separate = {}, set()
    core.build_mkvmerge_args(
        core.create_auto_template_config(tmp_path), tmp_path, tmp_path / "out.mkv", "", False, video_fps="25",
        source_video_durations=durations, separate_field_tracks=separate,
    )
    assert (durations, separate) == ({1: 40000000}, fields)
    args = core.build_mkvpropedit_video_duration_args(tmp_path / "out.mkv", durations, separate)
    assert ("track:v1:" in args) == bool(fields)


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("ffmpeg", "ffprobe", "mkvmerge")), reason="Media tools not installed",
)
def test_converting_audio_keeps_the_gaps_of_a_broken_recording(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "third_party_tool_path", lambda tool, **kwargs: shutil.which(tool))
    monkeypatch.setattr(core, "ffmpeg_path", lambda: shutil.which("ffmpeg"))
    track = tmp_path / "tur.mp2"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=2.4:r=48000", "-c:a", "mp2", "-b:a", "192k", str(track),
    ], check=True)
    frames = track.stat().st_size // 576
    data = track.read_bytes()
    write_timing(tmp_path, track.name, [index * 24 + (2000 if index >= 50 else 0) for index in range(frames)])
    track.write_bytes(data)
    core.write_extracted_track_timing(tmp_path, [core.ExtractItem(
        key="track:0", kind="track", item_id=0, label="track", output_name=track.name, track_type="audio",
    )])
    task = core.AudioAdjustTask(
        path=track, delta_seconds=0, codec="ac3", bitrate="192k", sample_rate="48000", channel_layout="stereo",
        original_codec="mp2", original_bitrate="192k", original_sample_rate="48000", original_channel_layout="mono",
    )
    output = core.run_audio_adjust_task(task, lambda _message: None)

    pcm = subprocess.run([
        "ffmpeg", "-v", "error", "-i", str(output), "-ac", "1", "-ar", "1000", "-f", "u8", "-",
    ], check=True, capture_output=True).stdout
    assert len(pcm) == pytest.approx(frames * 24 + 2000, abs=80)
    assert set(pcm[1300:3100]) == {128}  # The lost part is silence, in its place.
    assert len(set(pcm[3300:4300])) > 5

    done = core.replace(task, path=output)
    assert not core.audio_adjust_has_work(done)
    # Tracks converted before gaps were filled can be repaired as they are.
    manifest = core.audio_adjust_delay_manifest_path(output)
    manifest.write_text(manifest.read_text().replace('"gaps_filled": true', '"gaps_filled": false'))
    assert core.audio_adjust_has_work(done)
