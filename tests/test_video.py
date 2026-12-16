from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from pb_src import video


class TestVideoCommandBuilding(unittest.TestCase):
    def test_build_video_encoder_args_variants(self) -> None:
        nvenc = video.build_video_encoder_args("h264_nvenc", "h264", "mp4", "high")
        self.assertIn("h264_nvenc", nvenc)
        self.assertIn("-cq", nvenc)
        self.assertIn("+faststart", nvenc)

        hevc_mp4 = video.build_video_encoder_args("hevc_nvenc", "hevc", "mp4", "medium")
        self.assertIn("hvc1", hevc_mp4)
        self.assertIn("+faststart", hevc_mp4)

        hevc_mkv = video.build_video_encoder_args("hevc_nvenc", "hevc", "mkv", "medium")
        self.assertNotIn("hvc1", hevc_mkv)
        self.assertNotIn("+faststart", hevc_mkv)

        av1_cpu = video.build_video_encoder_args("libaom-av1", "av1", "mkv", "low")
        self.assertEqual(
            av1_cpu,
            ["-c:v", "libaom-av1", "-crf", "40", "-b:v", "0", "-cpu-used", "6"],
        )

        mf = video.build_video_encoder_args("h264_mf", "h264", "mp4", "high")
        self.assertIn("-rate_control", mf)
        self.assertIn("90", mf)

    def test_build_pipe_command_handles_dx11_pitch_and_opengl_vflip(self) -> None:
        ffmpeg = Path("C:/tools/ffmpeg.exe")
        out = Path("C:/out/test.mp4")

        # Exact pitch + DX11 (no vflip, no crop needed)
        cmd_exact = video.build_pipe_command(
            ffmpeg=ffmpeg,
            width=1920,
            height=1080,
            row_pitch=1920 * 4,
            fps=24.0,
            output_path=out,
            encoder="h264_nvenc",
        )
        self.assertIn("1920x1080", cmd_exact)
        self.assertNotIn("-vf", cmd_exact)

        # Odd viewport width 2941 with DX11 256-byte pitch alignment (11776 = 2944 * 4) + OpenGL vflip
        cmd_padded = video.build_pipe_command(
            ffmpeg=ffmpeg,
            width=2941,
            height=1604,
            row_pitch=11776,
            fps=60.0,
            output_path=out,
            encoder="h264_nvenc",
            vflip=True,
        )
        self.assertIn("2944x1604", cmd_padded)
        vf_index = cmd_padded.index("-vf")
        self.assertEqual(cmd_padded[vf_index + 1], "vflip,crop=2940:1604:0:0")

    def test_build_pipe_command_validates_pitch_and_suffix(self) -> None:
        with self.assertRaises(ValueError):
            video.build_pipe_command(
                ffmpeg=Path("ffmpeg"),
                width=1920,
                height=1080,
                row_pitch=1920 * 4 - 4,
                fps=24.0,
                output_path=Path("out.mp4"),
                encoder="libx264",
            )
        with self.assertRaises(ValueError):
            video.build_pipe_command(
                ffmpeg=Path("ffmpeg"),
                width=1920,
                height=1080,
                row_pitch=1920 * 4,
                fps=24.0,
                output_path=Path("out.mkv"),
                container="mp4",
                encoder="libx264",
            )

    def test_build_audio_args_alignment_and_clamping(self) -> None:
        audio = Path("C:/audio/dialogue.wav")

        # 1. Audio starts 1s after playblast start (0..4s) -> delay 1000ms, len 3s
        inp, out = video.build_audio_args(
            audio, audio_start=1.0, audio_end=None, start_time=0.0, frame_count=96, fps=24.0
        )
        self.assertEqual(inp, ["-t", "3", "-i", audio.as_posix()])
        self.assertEqual(out, ["-c:a", "aac", "-b:a", "192k", "-af", "adelay=1000:all=1"])

        # 2. Audio starts before playblast (0s..2.5s) while playblast is 2s..5s -> skip 2s, clamp to 0.5s
        inp2, out2 = video.build_audio_args(
            audio, audio_start=0.0, audio_end=2.5, start_time=2.0, frame_count=72, fps=24.0
        )
        self.assertEqual(inp2, ["-ss", "2", "-t", "0.5", "-i", audio.as_posix()])
        self.assertEqual(out2, ["-c:a", "aac", "-b:a", "192k"])

        # 3. Audio ended before playblast range -> skipped cleanly
        inp3, out3 = video.build_audio_args(
            audio, audio_start=0.0, audio_end=1.0, start_time=2.0, frame_count=48, fps=24.0
        )
        self.assertEqual((inp3, out3), ([], []))


class TestEncoderResolution(unittest.TestCase):
    def test_hardware_false_returns_software_encoder(self) -> None:
        self.assertEqual(
            video.resolve_video_encoder("av1", Path("ffmpeg"), hardware=False),
            "libaom-av1",
        )

    def test_fallback_chain_skips_failed_nvenc_and_picks_working_encoder(self) -> None:
        available = frozenset({"h264_nvenc", "h264_qsv", "libx264"})
        with (
            mock.patch.object(video, "list_available_encoders", return_value=available),
            mock.patch.object(
                video,
                "probe_encoder",
                side_effect=lambda _ff, enc, _codec: enc == "h264_qsv",
            ),
        ):
            chosen = video.resolve_video_encoder("h264", Path("ffmpeg"), hardware=True)
        self.assertEqual(chosen, "h264_qsv")

    def test_fallback_to_cpu_when_all_hardware_probes_fail(self) -> None:
        available = frozenset({"hevc_nvenc", "hevc_amf", "libx265"})
        with (
            mock.patch.object(video, "list_available_encoders", return_value=available),
            mock.patch.object(video, "probe_encoder", return_value=False),
        ):
            chosen = video.resolve_video_encoder("hevc", Path("ffmpeg"), hardware=True)
        self.assertEqual(chosen, "libx265")

    def test_get_ffmpeg_exe_finds_bundled_binary_and_respects_env_override(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=True):
            bundled = video.get_ffmpeg_exe()
            self.assertEqual(bundled.name.lower(), "ffmpeg.exe")
            self.assertTrue(bundled.is_file())

        custom = Path("C:/custom/ffmpeg.exe")
        with mock.patch.dict("os.environ", {"PLAYBLAST_FFMPEG_EXE": str(custom)}, clear=True):
            self.assertEqual(video.get_ffmpeg_exe(), custom)


if __name__ == "__main__":
    unittest.main()
