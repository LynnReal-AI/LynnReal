from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from drama.dialogue_anchor import prepare_projection as prepare_dialogue_projection, request_window
from drama.set_anchor import camera_boundaries, prepare_projection, project, request_files

try:
    import torch
except ImportError:
    torch = None


class SetAnchorTests(unittest.TestCase):
    def test_dialogue_recording_matches_its_own_video_window(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            with wave.open(str(folder / "speech.wav"), "wb") as clip:
                clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                clip.writeframes(bytes(32000))
            references = [{"kind": "image", "name": "picture.png"}, {"kind": "audio", "name": "speech.wav"}]
            spec = {"start_frame": 48, "frames": 24}
            self.assertEqual(request_window(folder, spec, 96, "ref2v", references), (48, 24))
            with self.assertRaisesRegex(ValueError, "same duration"):
                request_window(folder, {**spec, "frames": 20}, 96, "ref2v", references)

    @unittest.skipIf(torch is None, "PyTorch is required for the latent projection")
    def test_dialogue_anchor_aligns_both_channels_without_changing_other_frames(self):
        audio = torch.arange(24, dtype=torch.float32).reshape(12, 2)
        recorded = torch.full((4, 2), 42.)
        placement = prepare_dialogue_projection(audio, recorded, 2, 2, torch)
        output = audio.clone()
        project(output, placement, 1.)
        self.assertEqual(placement.rows.tolist(), [2, 3, 8, 9])
        torch.testing.assert_close(output[[2, 3, 8, 9]], recorded)
        untouched = [0, 1, 4, 5, 6, 7, 10, 11]
        torch.testing.assert_close(output[untouched], audio[untouched])

    def test_camera_changes_use_distinct_visible_vae_chunks(self):
        shots = [{"frame": frame} for frame in (0, 96, 192)]
        spans, cuts = camera_boundaries(shots, 288, 87, 17, 5)
        self.assertEqual(spans, [0, 30, 55, 87])
        self.assertEqual(cuts, [102, 187])
        with self.assertRaisesRegex(ValueError, "distinct visible"):
            camera_boundaries([{"frame": 0}, {"frame": 2}], 96, 32, 17, 5)

    def test_unconstrained_camera_interval_is_preserved(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "plate.png").touch()
            (folder / "mask.png").touch()
            spec = request_files(folder, {"strength": .8, "shots": [
                {"frame": 0, "plate": "plate.png", "mask": "mask.png"}, {"frame": 96},
            ]}, 192)
            self.assertEqual(spec["shots"][1], {"frame": 96})

    def test_reference_cannot_escape_the_shot_folder(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            shot = root / "shot"
            shot.mkdir()
            (root / "foreign.png").touch()
            (shot / "plate.png").touch()
            (shot / "mask.png").symlink_to(root / "foreign.png")
            with self.assertRaisesRegex(ValueError, "current shot"):
                request_files(shot, {"plate": "plate.png", "mask": "mask.png", "strength": .9})

    @unittest.skipIf(torch is None, "PyTorch is required for the latent projection")
    def test_native_noise_path_updates_only_the_selected_set_rows(self):
        video = torch.arange(12, dtype=torch.float32).reshape(6, 2)
        # The first temporal group is an opening keyframe. The middle spatial patch is free.
        plate = torch.tensor([[[10., 20.], [11., 21.], [12., 22.]]])
        mask = torch.tensor([1., 0., .5])
        anchor = prepare_projection(video, plate, mask, 2, 1, 1., torch)
        later = video + 20
        project(later, anchor, 1.)
        torch.testing.assert_close(later[:3], video[:3] + 20)
        torch.testing.assert_close(later[4], video[4] + 20)
        torch.testing.assert_close(later[3], plate[0, 0])
        torch.testing.assert_close(later[5], torch.lerp(video[5] + 20, plate[0, 2], .5))
        at_noisy_endpoint = video.clone()
        project(at_noisy_endpoint, anchor, 0.)
        torch.testing.assert_close(at_noisy_endpoint, video)

    @unittest.skipIf(torch is None, "PyTorch is required for the latent projection")
    def test_plate_only_updates_its_own_camera_interval(self):
        video = torch.zeros(12, 2)
        plate = torch.ones(1, 3, 2)
        mask = torch.tensor([1., 0., 0.])
        anchor = prepare_projection(video, plate, mask, 4, 0, 1., torch, start=2, stop=3)
        project(video, anchor, 1.)
        self.assertEqual(anchor.rows.tolist(), [6])
        self.assertEqual(int(torch.count_nonzero(video)), 2)
