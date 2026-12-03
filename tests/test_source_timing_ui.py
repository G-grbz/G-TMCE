import os
from decimal import Decimal

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLineEdit

import mkv_creator_ui as ui
from src.gtmce import core


def save_track(folder, name, start, *, fps="", codec_delay=0):
    path = folder / name
    path.write_bytes(b"untouched raw track")
    core.extracted_track_timestamps_path(path).write_text(f"# timestamp format v2\n{start}\n{start + 32}\n")
    core.write_extracted_track_timing(folder, [core.ExtractItem(
        key=name, kind="track", item_id=0, label=name, output_name=name,
        track_type="video" if fps else "audio", source_fps=fps, codec_delay_ns=codec_delay,
    )])
    return path


@pytest.fixture
def app(monkeypatch, tmp_path, qapp):
    monkeypatch.setattr(ui, "load_saved_preferences", lambda: {"ui_language": "tr"})
    monkeypatch.setattr(ui.MkvCreatorApp, "save_preferences", lambda self: None)
    monkeypatch.setattr(ui.MkvCreatorApp, "sync_context_menu_on_startup", lambda self: None)
    monkeypatch.setattr(ui.MkvCreatorApp, "start_check_app_update", lambda self: None)
    monkeypatch.setattr(core, "third_party_tool_path", lambda tool, **kwargs: tool)
    monkeypatch.setattr(core, "detect_video_fps_from_media_path", lambda path: "25" if path.suffix == ".h264" else "")
    monkeypatch.setattr(ui, "audio_probe_defaults", lambda path: {
        "codec": "ac3", "bitrate": "192k", "sample_rate": "48000", "channel_layout": "stereo",
    })
    window = ui.MkvCreatorApp()
    window.folder_var.set(str(tmp_path))
    window.output_var.set(str(tmp_path / "output.mkv"))
    yield window
    window.close_mux_tracks_window()
    window.close_audio_adjust_window()
    window.close()
    window.deleteLater()
    qapp.processEvents()
    core.set_active_ui_language("en")


@pytest.fixture(scope="session")
def qapp():
    application = QApplication.instance() or QApplication([])
    yield application
    application.processEvents()


def mux_row(app, path):
    return app._mux_row_index(core.path_identity_key(path))


def test_mux_shows_original_pts_and_keeps_delay_extra_after_reorder(app, tmp_path):
    video = save_track(tmp_path, "und.25.h264", 80, fps="25")
    audio = save_track(tmp_path, "tur.ac3", 0, codec_delay=5333333)
    app.open_mux_tracks_window()
    table = app.mux_tracks_tree
    row = mux_row(app, audio)
    assert table.item(row, 6).text() == "00:00:00.000"
    assert table.item(row, 7).text() == "-80"
    assert "5.333333" in table.item(row, 6).toolTip()
    assert not table.item(row, 6).flags() & Qt.ItemIsEditable
    editor = table.cellWidget(row, 3).findChild(QLineEdit)
    assert editor.text() == ""
    editor.setText("125")
    editor.editingFinished.emit()
    app._rebuild_mux_table_from_models(core.path_identity_key(audio))
    row = mux_row(app, audio)
    assert table.cellWidget(row, 3).findChild(QLineEdit).text() == "125"
    assert table.item(row, 7).text() == "-80"
    assert table.item(mux_row(app, video), 6).text() == "00:00:00.080"
    app._mux_row_inclusion_changed(core.path_identity_key(video), False)
    assert table.item(row, 7).text() == "—"


def test_audio_adjust_shows_source_and_retains_reference_after_codec_change(app, tmp_path):
    save_track(tmp_path, "und.25.h264", 80, fps="25")
    audio = save_track(tmp_path, "tur.ac3", 0, codec_delay=5333333)
    app.open_audio_adjust_window()
    row = app.audio_adjust_rows[0]
    source_text = row["source_timing_label"].text()
    assert "00:00:00.000" in source_text and "-80" in source_text
    assert row["delta"].get() == ""
    row["delta"].set("+125")
    assert row["source_timing_label"].text() == source_text
    audio.rename(core.audio_adjust_backup_path(audio))
    output = tmp_path / "tur.eac3"
    output.write_bytes(b"edited audio")
    app.mark_audio_adjust_done(audio, output)
    assert row["source_timing_label"].text() == source_text
    assert core.read_extracted_track_timing(output) is None
    assert core.audio_adjust_source_timing(output)["first_timestamp_ms"] == Decimal(0)
    app.close_audio_adjust_window()
    app.open_audio_adjust_window()
    assert app.audio_adjust_rows[0]["source_timing_label"].text() == source_text


def test_audio_adjust_reopens_with_saved_settings_and_restores_original(app, tmp_path, monkeypatch):
    original = tmp_path / "fr.dts"
    original.write_bytes(b"DTS original")
    monkeypatch.setattr(core, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(core, "run_cancellable_logged_process",
                        lambda args, _log, **_kwargs: (tmp_path / args[-1]).write_bytes(b"AC3 adjusted"))
    monkeypatch.setattr(ui, "audio_probe_defaults", lambda path: {
        "codec": path.suffix[1:], "bitrate": "448k", "sample_rate": "48000", "channel_layout": "stereo",
    })
    task = core.AudioAdjustTask(original, 1, "ac3", "448k", "48000", "stereo",
                                volume_multiplier=1.4, speed_factor=core.AUDIO_SPEED_FACTORS["24000_25000"],
                                original_codec="dts", original_bitrate="1536k",
                                original_sample_rate="48000", original_channel_layout="stereo")
    output = core.run_audio_adjust_task(task, lambda _message: None)
    for _ in range(2):
        app.open_audio_adjust_window()
        row = app.audio_adjust_rows[0]
        assert row["path"] == output
        assert row["delta"].get() == "1000"
        assert row["speed"].get() == app.tr("speed_factor_24000_25000")
        assert row["volume_slider"].value() == 14
        app.close_audio_adjust_window()

    app.open_audio_adjust_window()
    row = app.audio_adjust_rows[0]
    row["selected"].set(True)
    row["delta"].set("-1000")
    adjustment, = app.collect_audio_adjust_tasks()
    assert adjustment.delta_seconds == -1 and adjustment.speed_factor == task.speed_factor
    app.restore_selected_audio_originals()
    assert row["path"] == original and original.read_bytes() == b"DTS original"
    assert row["delta"].get() == "" and row["speed"].get() == app.tr("speed_factor_auto")
    assert row["volume_slider"].value() == 10 and not output.exists()


def test_unknown_or_stale_timing_is_never_displayed_as_zero(app, tmp_path):
    audio = save_track(tmp_path, "tur.ac3", 160)
    audio.write_bytes(b"edited media")
    assert core.read_extracted_track_timing(audio) is None
    app.open_mux_tracks_window()
    row = mux_row(app, audio)
    assert app.mux_tracks_tree.item(row, 6).text() == "—"
    assert app.mux_tracks_tree.item(row, 7).text() == "—"
    app.open_audio_adjust_window()
    label = app.audio_adjust_rows[0]["source_timing_label"]
    assert label.text().count("—") == 2
    assert "yeniden ayır" in label.toolTip()


def test_manual_tracks_and_language_switch_keep_source_fields(app, tmp_path):
    save_track(tmp_path, "und.25.h264", 80, fps="25")
    save_track(tmp_path, "tur.ac3", 0)
    app.open_mux_tracks_window()
    extra_folder = tmp_path / "extra"
    extra_folder.mkdir()
    audio = save_track(extra_folder, "eng.ac3", 120)
    app.add_mux_track_paths([audio])
    app._rebuild_mux_table_from_models()
    row = mux_row(app, audio)
    assert app.mux_tracks_tree.item(row, 6).text() == "00:00:00.120"
    assert app.mux_tracks_tree.item(row, 7).text() == "+40"
    app.open_audio_adjust_window()
    core.set_active_ui_language("en")
    app.refresh_localized_text()
    assert app.mux_tracks_tree.horizontalHeaderItem(6).text() == "Source start (PTS)"
    assert "Source PTS" in app.audio_adjust_rows[0]["source_timing_label"].text()


def test_audio_adjust_bitrate_and_rate_choices_follow_codec(app, tmp_path):
    save_track(tmp_path, "tur.ac3", 0)
    app.open_audio_adjust_window()
    row = app.audio_adjust_rows[0]
    bitrate_combo, rate_combo = row["bitrate_combo"], row["rate_combo"]
    items = lambda combo: [combo.itemText(i) for i in range(combo.count())]

    assert items(bitrate_combo) == [f"{v}k" for v in core.AUDIO_CODEC_BITRATES["ac3"]]
    assert bitrate_combo.currentText() == "192k" and rate_combo.currentText() == "48000"

    rate_combo.setCurrentText("44100")
    assert row["sample_rate"].get() == "44100"
    row["codec"].set("opus")
    assert items(rate_combo) == [str(v) for v in core.AUDIO_CODEC_SAMPLE_RATES["opus"]]
    assert row["sample_rate"].get() == "48000" and rate_combo.currentText() == "48000"

    row["codec"].set("dts")
    assert row["bitrate"].get() == "768k" and bitrate_combo.currentText() == "768k"

    row["codec"].set("flac")
    assert not bitrate_combo.isEnabled() and row["bitrate"].get() == ""

    # Returning to the source codec restores the source bitrate.
    row["codec"].set("ac3")
    assert bitrate_combo.isEnabled() and row["bitrate"].get() == "192k"
    bitrate_combo.setCurrentText("640k")
    assert row["bitrate"].get() == "640k"
