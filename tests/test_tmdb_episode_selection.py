import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

import mkv_creator_ui as ui
from src.gtmce import core


@pytest.mark.parametrize(("name", "title", "episode"), [
    ("Dizi.Adı.S02E05.1080p.WEB-DL_parçalar", "Dizi Adı", (2, 5)),
    ("Dizi.Adı.S02.E05.1080p_tracks", "Dizi Adı", (2, 5)),
    ("Dizi Adı 2x05", "Dizi Adı", (2, 5)),
    ("Dizi.Adı.S01E105", "Dizi Adı", (1, 105)),
    ("Dizi.Adı.S02E05E06", "Dizi Adı", (2, 5)),
    ("Dizi Adı 1. Sezon 3. Bölüm", "Dizi Adı", (1, 3)),
    ("Dizi.Adı.1.Sezon.3.Bölüm.1080p", "Dizi Adı", (1, 3)),
    ("Dizi Adı Sezon 1 Bölüm 3", "Dizi Adı", (1, 3)),
    ("Dizi Adı Sezon 2 3. Bölüm 720p", "Dizi Adı", (2, 3)),
    ("Dizi 2 Sezon 1 Bölüm 3", "Dizi 2", (1, 3)),
    ("Series Season 2 Episode 5", "Series", (2, 5)),
    ("NOW_HD_Dizi_Adı_2026-12-30_14-58-01", "Dizi Adı", None),
    ("Film Adı Bölüm 2", "Film Adı Bölüm 2", None),
])
def test_title_and_episode_are_read_from_common_names(name, title, episode):
    assert core.parse_release_name(name) == (title, "")
    expected = core.EpisodeRef(*episode) if episode else None
    assert core.parse_episode_ref_from_text(name) == expected


def test_recording_date_is_not_a_release_year(tmp_path):
    folder = tmp_path / "NOW_HD_Dizi_2026-12-30_14-58-01_parçalar"
    assert core.recording_date_from_path(folder) == "2026-12-30"
    assert core.recording_date_from_path(tmp_path / "Dizi.2026.S01E01") == ""


SERIES = {
    "/tv/7": {"id": 7, "name": "Dizi", "seasons": [
        {"season_number": 0, "name": "Özel Bölümler", "episode_count": 1, "air_date": "2026-01-01"},
        {"season_number": 1, "name": "Sezon 1", "episode_count": 2, "air_date": "2026-01-28"},
        {"season_number": 2, "name": "Sezon 2", "episode_count": 2, "air_date": "2026-10-07"},
        {"season_number": 3, "name": "Sezon 3", "episode_count": 0, "air_date": None},
    ]},
    "/tv/7/season/1": {"episodes": [
        {"episode_number": 1, "name": "Bir", "air_date": "2026-01-28"},
        {"episode_number": 2, "name": "İki", "air_date": "2026-02-04"},
    ]},
    "/tv/7/season/2": {"episodes": [
        {"episode_number": 1, "name": "Üç", "air_date": "2026-12-23"},
        {"episode_number": 2, "name": "Dört", "air_date": "2026-12-30"},
    ]},
    "/tv/7/season/1/episode/2": {"name": "İki"},
    "/tv/7/season/2/episode/2": {"name": "Dört"},
    "/tv/8": {"id": 8, "name": "Başka", "seasons": []},
}
RESULTS = [
    {"id": 7, "media_type": "tv", "name": "Dizi", "first_air_date": "2026-01-28"},
    {"id": 9, "media_type": "movie", "title": "Film", "release_date": "2020-01-01"},
]


@pytest.fixture(scope="session")
def qapp():
    application = QApplication.instance() or QApplication([])
    yield application
    application.processEvents()


@pytest.fixture
def app(monkeypatch, qapp):
    monkeypatch.setattr(ui, "load_saved_preferences", lambda: {"ui_language": "tr"})
    monkeypatch.setattr(ui.MkvCreatorApp, "save_preferences", lambda self: None)
    monkeypatch.setattr(ui.MkvCreatorApp, "sync_context_menu_on_startup", lambda self: None)
    monkeypatch.setattr(ui.MkvCreatorApp, "start_check_app_update", lambda self: None)
    monkeypatch.setattr(core.TMDBClient, "get_json", lambda self, path, params: SERIES[path])
    errors = []
    monkeypatch.setattr(ui.MkvCreatorApp, "show_error", lambda self, title, message: errors.append(message))
    window = ui.MkvCreatorApp()
    window.api_key_var.set("test-key")
    yield window
    assert errors == []
    window.close_tmdb_search_window()
    window.close()
    window.deleteLater()
    qapp.processEvents()
    core.set_active_ui_language("en")


def wait_until(condition):
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        QApplication.processEvents()
        time.sleep(0.01)


def search(app, folder):
    folder.mkdir(exist_ok=True)
    app.folder_var.set(str(folder))
    app.output_var.set(str(folder / "output.mkv"))
    app.open_tmdb_search_window()
    app.set_tmdb_search_results(RESULTS)
    wait_until(lambda: app.tmdb_episode_combo.isEnabled())


def picked(app):
    return app.tmdb_season_combo.currentData(), app.tmdb_episode_combo.currentData()


def test_recording_day_suggests_the_episode_and_names_the_output(app, tmp_path):
    folder = tmp_path / "NOW_HD_Dizi_2026-12-30_14-58-01_parçalar"
    search(app, folder)
    assert [app.tmdb_season_combo.itemData(i) for i in range(app.tmdb_season_combo.count())] == [1, 2, 0]
    assert picked(app) == (2, 2)
    app.use_selected_tmdb_search_result()
    wait_until(lambda: "S02E02" in app.output_var.get() and "S02E02" in app.title_var.get())
    assert app.output_var.get().endswith("Dizi - S02E02 - Dört.mkv")
    # Tags and artwork downloads use the same choice later.
    settings = app.collect_settings()
    assert core.episode_ref_from_settings(settings) == core.EpisodeRef(2, 2)


def test_manual_choice_overrides_the_folder_name_only_for_that_folder_and_series(app, tmp_path):
    folder = tmp_path / "Dizi.S02E02_parçalar"
    search(app, folder)
    assert picked(app) == (2, 2)
    app.tmdb_season_combo.setCurrentIndex(app.tmdb_season_combo.findData(1))
    wait_until(lambda: app.tmdb_episode_combo.isEnabled())
    app.tmdb_episode_combo.setCurrentIndex(app.tmdb_episode_combo.findData(2))
    app.use_selected_tmdb_search_result()
    wait_until(lambda: "S01E02" in app.output_var.get() and "S01E02" in app.title_var.get())
    assert app.collect_settings().episode_ref == core.EpisodeRef(1, 2)
    app.tmdb_id_var.set("8")
    assert app.collect_settings().episode_ref is None
    app.tmdb_id_var.set("7")
    other = tmp_path / "other"
    other.mkdir()
    app.folder_var.set(str(other))
    assert app.collect_settings().episode_ref is None


def test_episode_selection_is_shown_for_series_only(app, tmp_path):
    search(app, tmp_path / "Dizi_parçalar")
    assert picked(app) == (1, None)
    assert not app.tmdb_episode_panel.isHidden()
    app.tmdb_search_tree.selectRow(1)
    assert app.tmdb_episode_panel.isHidden()
    assert app._picked_tmdb_episode("7") == (False, None)
