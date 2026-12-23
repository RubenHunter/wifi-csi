from csi.gesture import GestureEngine


def test_classify_still_wave_bend_only():
    eng = GestureEngine(thr=dict(
        act_floor=1e-3, act_mult=4.0, act_max=5e-2,
        calib_act=1e-2, wave_act=0.1, jump_motion=0.85))
    still, _ = eng.classify(dict(s1=0, s2=0, s3=0, s4=0, motion_std=0.01))
    wave, _ = eng.classify(dict(s1=0.05, s2=0.05, s3=0.05, s4=0.05, motion_std=0.4))
    bend, _ = eng.classify(dict(s1=0.08, s2=0.08, s3=0.08, s4=0.08, motion_std=0.96))
    assert still == "still"
    assert wave == "wave"
    assert bend == "bend"
    assert "crouch" not in (still, wave, bend)
    assert "jump" not in (still, wave, bend)
