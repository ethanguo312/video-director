#!/usr/bin/env python3
"""Unit tests for zh-keynote-voiceover Chinese polyphone, acoustic trap & WordBoundary guardrails."""

import unittest

from synthesize_keynote_voice import (
    SentenceSpec,
    SceneSpec,
    SubtitleSpec,
    audit_word_boundaries,
    lint_sentence_text,
    validate_script_chunks,
)


class PronunciationGuardrailTests(unittest.TestCase):
    def test_catches_unprotected_polyphone_chong(self):
        warns = lint_sentence_text("act1", 0, "手写记账易漏重，传统桌面软件字段写死。")
        codes = {(w["code"], w.get("char")) for w in warns}
        self.assertIn(("POLYPHONE_RISK", "重"), codes)
        self.assertTrue(any(w["severity"] == "high" for w in warns))

    def test_clean_disambiguated_rewrite_passes(self):
        warns = lint_sentence_text(
            "act1",
            0,
            "手写记账容易漏记、重复记，传统桌面软件字段写死、调价难查，也接不进 AI。",
        )
        highs = [w for w in warns if w["severity"] == "high"]
        self.assertEqual(highs, [])

    def test_catches_acoustic_blur_traps(self):
        w1 = lint_sentence_text("act3", 1, "扫票、勾工序、点记上，当场看到今日六十件。")
        self.assertTrue(any(w["code"] == "ACOUSTIC_TRAP" and w["span"] == "点记" for w in w1))

        w2 = lint_sentence_text("act4", 1, "一键汇总计件、计数与加扣项，先出草稿。")
        self.assertTrue(any(w["code"] == "ACOUSTIC_TRAP" for w in w2))

        w3 = lint_sentence_text("act1", 0, "帮团队把重复活省下来。")
        self.assertTrue(any(w["code"] == "ACOUSTIC_TRAP" and w["span"] == "重复活" for w in w3))

    def test_catches_runtime_word_boundary_gluing(self):
        # Simulated edge-tts mis-segmentation of "已进工资单锁定不可改"
        wb = [
            ("已", 0.0, 0.1),
            ("进", 0.1, 0.2),
            ("工资", 0.2, 0.4),
            ("单锁", 0.4, 0.65),
            ("定", 0.65, 0.8),
            ("不可", 0.8, 1.0),
            ("改", 1.0, 1.15),
        ]
        warns = audit_word_boundaries("act4", 1, "已进工资单锁定不可改", wb, 0.0, 10.0)
        self.assertTrue(any(w["code"] == "BOUNDARY_SPLIT" and w["token"] == "单锁" for w in warns))

    def test_dual_track_spoken_and_display_text_validation(self):
        scene = SceneSpec(
            id="act4",
            title="Act 4",
            audio_delay_frames=4,
            tail_pad_sec=0.12,
            outro_extra_frames=0,
            sentences=[
                SentenceSpec(
                    text="先出草稿、人审发放，已进工资单锁定不可改。",
                    spoken_text="先出草稿、人审发放，已进工资单，锁定不可改。",
                    rate="+13%",
                    pitch="+0Hz",
                    pause_after_ms=220,
                    chunks=[
                        SubtitleSpec(
                            text="先出草稿、人审发放，已进工资单，锁定不可改。",
                            display_text="先出草稿、人审发放，已进工资单锁定不可改。",
                            highlight="锁定不可改",
                        )
                    ],
                )
            ],
        )
        validate_script_chunks([scene])


if __name__ == "__main__":
    unittest.main()
