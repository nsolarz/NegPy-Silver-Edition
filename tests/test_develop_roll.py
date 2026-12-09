"""Develop Roll: a new roll opens cropped, straightened and matched, and doubtful crops are selected."""

from unittest.mock import MagicMock, patch

from negpy.desktop.controller import _autocrop_fingerprint
from negpy.desktop.workers.render import BatchAutoCropResult
from negpy.domain.models import WorkspaceConfig

from tests.test_batch_autocrop_controller import TestBatchAutoCropController as _Harness

_FILES = [{"name": f"f{i}.tif", "path": f"/roll/f{i}.tif", "hash": f"h{i}"} for i in range(4)]


class TestDevelopRoll:
    teardown_method = _Harness.teardown_method

    def setup_method(self) -> None:
        _Harness.setup_method(self)
        self.controller.state.uploaded_files = list(_FILES)
        self.controller.state.current_file_hash = "h0"
        self.controller.state.selected_file_idx = 0
        self.controller.state.config = WorkspaceConfig()
        self.controller.state.active_roll_id = "roll"
        self.controller._developed_rolls = set()
        self.session.asset_model.visible_actual_indices_ordered.return_value = [0, 1, 2, 3]
        self.session.config_for_asset.side_effect = lambda asset: WorkspaceConfig()
        self.session.repo.load_file_settings.return_value = None
        self.session.repo.get_global_setting.side_effect = lambda key, default=None: default
        self.controller._roll_analysis_frames = lambda: list(_FILES)
        self.controller._request_normalization = MagicMock()

    def test_a_new_roll_is_cropped_then_analyzed_without_asking(self) -> None:
        with patch("negpy.desktop.controller.bw_only", return_value=True):
            self.controller.maybe_develop_roll()

        assert len(self.tasks) == 1
        assert [f.file_info["hash"] for f in self.tasks[0].frames] == ["h0", "h1", "h2", "h3"]
        self.controller._request_normalization.assert_not_called()
        self.controller._analysis_after_crop()
        self.controller._request_normalization.assert_called_once_with(None, cropped=True, confirm=False)
        self.controller._on_batch_autocrop_cancelled()

    def test_a_roll_with_any_saved_edit_is_left_alone(self) -> None:
        self.session.repo.load_file_settings.side_effect = lambda h: WorkspaceConfig() if h == "h2" else None
        with patch("negpy.desktop.controller.bw_only", return_value=True):
            self.controller.maybe_develop_roll()
        assert self.tasks == []
        self.controller._request_normalization.assert_not_called()

    def test_off_in_preferences_does_nothing(self) -> None:
        self.session.repo.get_global_setting.side_effect = lambda key, default=None: False if key == "develop_new_rolls" else default
        self.controller.maybe_develop_roll()
        assert self.tasks == []

    def test_doubtful_and_missing_crops_are_selected_for_a_look(self) -> None:
        with patch("negpy.desktop.controller.bw_only", return_value=True):
            self.controller.maybe_develop_roll()
        fingerprint = _autocrop_fingerprint(WorkspaceConfig(), self.controller.state.workspace_color_space)

        def result(i: int, confidence: float) -> BatchAutoCropResult:
            return BatchAutoCropResult(_FILES[i], fingerprint, (0.1, 0.1, 0.9, 0.9), 0.0, confidence, False)

        # h3 never came back: the roll could not place it.
        with patch.object(self.controller, "_config_for_batch_asset", side_effect=lambda asset: WorkspaceConfig()):
            self.controller._on_batch_autocrop_finished([result(0, 0.8), result(1, 0.3), result(2, 0.7)])

        self.session.select_file.assert_called_once_with(1, selection_override=[1, 3])
        assert "2 frames" in self.controller._develop_review_note
        self.controller._request_normalization.assert_called_once_with(None, cropped=True, confirm=False)

    def test_a_clean_roll_selects_nothing(self) -> None:
        with patch("negpy.desktop.controller.bw_only", return_value=True):
            self.controller.maybe_develop_roll()
        fingerprint = _autocrop_fingerprint(WorkspaceConfig(), self.controller.state.workspace_color_space)
        results = [BatchAutoCropResult(f, fingerprint, (0.1, 0.1, 0.9, 0.9), 0.0, 0.8, False) for f in _FILES]
        with patch.object(self.controller, "_config_for_batch_asset", side_effect=lambda asset: WorkspaceConfig()):
            self.controller._on_batch_autocrop_finished(results)
        self.session.select_file.assert_not_called()
        self.session.update_selection.assert_not_called()
        assert self.controller._develop_review_note == ""
