"""The thresholds in one place are only useful if they still make sense.

Nothing else checks these numbers. A single mistyped threshold - a block set
below its warning, weights that no longer add up - does not crash anything; it
quietly makes the gate or the score wrong on every photo. That is worth a test.
"""
from __future__ import annotations

from docauth.config import Config


def test_weights_still_add_up():
    cfg = Config()
    total = cfg.weight_layout + cfg.weight_tamper + cfg.weight_fields
    assert abs(total - 1.0) < 1e-9


def test_every_weight_is_used():
    cfg = Config()
    assert cfg.weight_layout > 0
    assert cfg.weight_tamper > 0
    assert cfg.weight_fields > 0


def test_verdict_cutoffs_are_ordered():
    cfg = Config()
    assert 0.0 < cfg.yellow_min < cfg.green_min <= 1.0


def test_blur_blocks_before_it_warns():
    # blur is a variance: smaller is worse, so the block sits below the warning
    cfg = Config()
    assert 0.0 < cfg.blur_block < cfg.blur_warn


def test_glare_blocks_before_it_warns():
    # glare is a fraction of clipped pixels: larger is worse
    cfg = Config()
    assert cfg.glare_warn < cfg.glare_block < 1.0


def test_skew_blocks_before_it_warns():
    cfg = Config()
    assert 0.0 < cfg.skew_warn < cfg.skew_block


def test_resolution_warns_before_it_blocks():
    cfg = Config()
    assert 0 < cfg.min_side_px < cfg.warn_side_px


def test_brightness_band_is_the_right_way_round():
    cfg = Config()
    assert 0 < cfg.brightness_warn_low < cfg.brightness_warn_high < 255


def test_template_cutoffs_are_ordered():
    cfg = Config()
    assert 0.0 < cfg.template_low < cfg.template_match <= 1.0


def test_ocr_and_tamper_limits_stay_positive():
    cfg = Config()
    assert cfg.ocr_min_conf > 0
    assert cfg.ela_block > 0
    assert cfg.ela_hotspot_ratio > 1.0        # "hot" has to mean hotter than the page
    assert cfg.ela_hotspot_min_area >= 1
    assert 0.0 < cfg.font_size_tolerance < 1.0
    assert 0.0 < cfg.font_field_deviation < 1.0
    assert 0.0 < cfg.seal_duplicate_ssim < 1.0


def test_to_dict_is_json_ready():
    cfg = Config()
    as_dict = cfg.to_dict()
    assert isinstance(as_dict["template_dir"], str)
    assert as_dict["debug_dir"] is None
    assert as_dict["blur_block"] == cfg.blur_block
    assert as_dict["canvas"] == cfg.canvas
