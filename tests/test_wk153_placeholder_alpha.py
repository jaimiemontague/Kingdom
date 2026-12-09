"""Baked spider tints keep the pre-tint silhouette, colors and intentional dead line."""
import hashlib

import pygame
import pytest

from tools.generate_cc0_placeholders import _enemy_frames


@pytest.mark.parametrize("state,mask_hashes,centers", [
    ("hurt", ["07c25539dc586ff836fd8dd882cbbe805d36f17b44ea36d8d2350abd18ae5212",
              "1e21694bd82fa498cf8a5dadb030ad526f777d2d17bc6c54faa91684904358d1"] * 2,
     [(95, 52, 56, 255), (75, 32, 36, 255)] * 2),
    ("dead", ["0fd2d2455041119ec84be4c98db5ec27fff64763fc2c54c726552ad637f972a0"],
     [(28, 28, 31, 255)]),
])
def test_spider_tints_preserve_silhouette_and_opaque_color(state, mask_hashes, centers):
    # Hashes pin the opaque silhouette of the pre-fix shipped frames, excluding
    # their erroneous55/110-alpha canvas. Geometry/color must not be redesigned.
    frames = _enemy_frames("spider", state)
    assert len(frames) == len(mask_hashes)
    for frame, expected_mask, center in zip(frames, mask_hashes, centers):
        alpha = pygame.surfarray.array_alpha(frame)
        assert set(alpha.flatten()) == {0, 255}
        assert hashlib.sha256(bytes(alpha.flatten())).hexdigest() == expected_mask
        assert tuple(frame.get_at((16, 18))) == center
        assert all(frame.get_at(point).a == 0 for point in ((0, 0), (31, 0), (0, 31), (31, 31)))
        assert not frame.get_locked()
    if state == "dead":
        assert tuple(frames[0].get_at((10, 26))) == (10, 10, 12, 255)
