"""Torch float32 patches for compatibility with nightly builds.
Import this ONCE at app startup before any TTS engine loads.
"""
import torch


def apply():
    _orig_from_numpy = torch.from_numpy
    def _from_numpy_f32(arr):
        t = _orig_from_numpy(arr)
        return t.float() if t.is_floating_point() else t
    torch.from_numpy = _from_numpy_f32

    _orig_stft = torch.stft
    def _stft_f32(input, *args, **kwargs):
        return _orig_stft(input.float(), *args, **kwargs)
    torch.stft = _stft_f32

    for _rnn_cls in (torch.nn.RNN, torch.nn.LSTM, torch.nn.GRU):
        _orig_fwd = _rnn_cls.forward
        def _make_patch(orig):
            def _fwd(self, input, *args, **kwargs):
                if isinstance(input, torch.Tensor) and input.dtype == torch.float64:
                    input = input.float()
                return orig(self, input, *args, **kwargs)
            return _fwd
        _rnn_cls.forward = _make_patch(_orig_fwd)
