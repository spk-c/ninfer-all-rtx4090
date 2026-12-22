import numpy as np
import pytest
import torch

from scripts.pods.replace_muse_dflash2 import bf16_words


def test_bf16_rounds_to_nearest_even():
    x = np.array([0., -0., 1., -1., 1.00390625, 1.01171875, 0.000123], dtype="<f4")
    expected = torch.from_numpy(x).bfloat16().view(torch.int16).numpy().view("<u2")
    np.testing.assert_array_equal(np.frombuffer(bf16_words(x), dtype="<u2"), expected)


def test_bf16_rejects_nonfinite_values():
    with pytest.raises(ValueError, match="nonfinite"):
        bf16_words(np.array([np.inf], dtype="<f4"))
